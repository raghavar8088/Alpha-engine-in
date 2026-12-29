"""Registry and helpers for writing a strategy once for the long side and mirroring it for the short side."""
from lib import *
REG = OrderedDict()
# changes every strategy may get when its 500 versions are made: key -> (words, choices)
COMMON = {
    "rr1": ("target (x stop)", [1.0, 1.5, 2.0, 2.5, 3.0, 4.0, 6.0]), "slm": ("stop distance x", [1.0, 1.5, 2.0, 3.0]),
    "slf": ("smallest stop %", [0.0, .004, .007, .01, .015]), "ber": ("stop to entry at (x stop)", [nan, 1.0, 1.5]),
    "trk": ("trail (x stop)", [nan, 1.0, 1.5, 2.5]), "mh": ("longest hold (min)", [inf, 240., 720., 1440., 4320.]),
    "trend": ("trend filter", [0, 1, 2, 3, 4, 5, 6, 7]), "sess": ("hours", [0, 1, 2, 3]), "wk": ("days", [0, 1]), "vol": ("market", [0, 1, 2]),
    "dirn": ("side", [0, 1, 2])}
WORDS = {"trend": {0: "no trend filter", 1: "with 1h EMA200", 2: "with 4h EMA50", 3: "with 4h EMA200", 4: "with daily EMA20", 5: "with daily EMA50", 6: "against 4h EMA50", 7: "against daily EMA20"},
         "sess": {0: "all hours", 1: "5:30 pm-1:30 am India", 2: "12:30 pm-1:30 am India", 3: "5:30 am-12:30 pm India", 4: "6:30-10:30 pm India"},
         "wk": {0: "all days", 1: "Mon-Fri only", 2: "weekend only"}, "vol": {0: "any volatility", 1: "calm market only", 2: "active market only"},
         "dirn": {0: "buys and sells", 1: "buys only", 2: "sells only"}}
def reg(sid, P, A, note, drop=(), kind="perp", minutes=False):
    def deco(fn):
        assert sid not in REG, sid
        alt = {k: v for k, v in COMMON.items() if k not in drop}; alt.update(A)
        REG[sid] = dict(sid=sid, P=P, A=alt, fn=fn, note=note, kind=kind, minutes=minutes); return fn
    return deco
def rsum(x, n):
    s = np.cumsum(np.r_[0, np.asarray(x, np.float64)]); i = np.arange(1, len(s)); return s[i] - s[np.maximum(i - n, 0)]
def lag(x, k=1, fill=nan):
    y = np.full(len(x), fill, dtype=x.dtype if not (isinstance(fill, float) and x.dtype.kind in "iub") else np.float64); y[k:] = x[:len(x) - k]; return y
def xup(a, b):
    r = np.zeros(len(a), bool); r[1:] = (a[1:] > b[1:]) & (a[:-1] <= b[:-1]); return r
def merge(ods):
    od = np.concatenate([x for x in ods if len(x)]) if any(len(x) for x in ods) else np.zeros((0, NC))
    return od[np.argsort(od[:, 0], kind="stable")]
def mk(V, L, sl=nan, tp1=nan, tp2=nan, typ=0, px=nan, bars=1, cdn=nan, cup=nan, tx=inf, bep=nan):
    """Orders of one side from a true/false array over the candles (prices in the view's own sign)."""
    i = np.flatnonzero(L[:V.n]); od = np.empty((len(i), NC)); g = lambda x: x[i] if isinstance(x, np.ndarray) else x
    od[:, 0] = V.e[i]; od[:, 1] = 1; od[:, 2] = typ; od[:, 3] = g(px); od[:, 4] = V.e[i] + bars * V.tf
    for j, x in zip((5, 6, 7, 8, 9, 10, 11), (cdn, cup, sl, tp1, tp2, tx, bep)): od[:, j] = g(x)
    return od
class View:
    """The market seen from the buy side (sg = 1) or upside down for sells (sg = -1): the same code serves both."""
    def __init__(s, D, tf, sg):
        s.D, s.tf, s.sg = D, tf, sg; B = D.b(tf); s.B = B; s.v, s.e, s.n = B.v, B.e, B.n
        if sg > 0: s.o, s.h, s.l, s.c = B.o, B.h, B.l, B.c
        else: s.o, s.h, s.l, s.c = D.memo(("neg", tf), lambda: (-B.o, -B.l, -B.h, -B.c))
    def ema(s, n): return s.sg * s.D.ema(s.tf, n) if s.sg < 0 else s.D.ema(s.tf, n)
    def sma(s, n): return s.sg * s.D.sma(s.tf, n)
    def atr(s, n=14): return s.D.atr(s.tf, n)
    def piv(s, L, R=None, tf=None, close=False):
        p = s.D.piv(tf or s.tf, L, R, close)
        return p if s.sg > 0 else s.D.memo(("npiv", tf or s.tf, L, R, close), lambda: (-p[4], p[5], -p[6], p[7], -p[0], p[1], -p[2], p[3]))
    def struct(s, L, R=None, tf=None):
        q = s.D.struct(tf or s.tf, L, R); return q if s.sg > 0 else s.D.memo(("nstr", tf or s.tf, L, R), lambda: (-q[0], -q[1], q[2]))
    def htf(s, x, tf, off=0): return s.D.htf(s.tf, x, tf, off)
    def hi(s, n): return s.D.hh(s.tf, n) if s.sg > 0 else -s.D.ll(s.tf, n)      # highest high (in the view) of n candles
    def lo(s, n): return s.D.ll(s.tf, n) if s.sg > 0 else -s.D.hh(s.tf, n)
    def hview(s, tf): return View(s.D, tf, s.sg)
def flipback(od, sg):
    if sg > 0 or not len(od): return od
    q = od.copy(); q[:, 1] = -1; q[:, 3] = -od[:, 3]; q[:, 5] = -od[:, 6]; q[:, 6] = -od[:, 5]
    for j in (7, 8, 9, 11): q[:, j] = -od[:, j]
    return q
def sides(D, p, f, tf=None):
    d = p.get("dirn", 0); r = []
    for sg in ((1,) if d == 1 else (-1,) if d == 2 else (1, -1)): r.append(flipback(f(View(D, tf or p["tf"], sg)), sg))
    return merge(r)
def K(kern, V, *a):
    """Runs a compiled buy-side kernel over a view's candles and returns its orders."""
    out = room(V.n); k = kern(V.o, V.h, V.l, V.c, V.e, *a, out)
    if k >= len(out): raise RuntimeError('order buffer full')
    return out[:k].copy()
@njit(cache=True, nogil=True, inline="always")
def pin(o, h, l, c, i, wr): r = h[i] - l[i]; return r > 0 and min(o[i], c[i]) - l[i] >= wr * r
@njit(cache=True, nogil=True, inline="always")
def engulf(o, h, l, c, i): return i > 0 and c[i] > o[i] and c[i - 1] < o[i - 1] and c[i] >= o[i - 1] and o[i] <= c[i - 1] + 0.05 * (o[i - 1] - c[i - 1]) and c[i] - o[i] > 0
def bpin(V, wr): r = V.h - V.l; return (r > 0) & (np.minimum(V.o, V.c) - V.l >= wr * r)
def bengulf(V):
    o, c = V.o, V.c; o1, c1 = lag(o), lag(c); return (c > o) & (c1 < o1) & (c >= o1) & (o <= c1 + 0.05 * (o1 - c1))
def tod(V, a, b):
    """Candle closes between a and b minutes after 5:30 am India time (= 00:00 UTC)."""
    x = V.e % 1440; return (x >= a) & (x < b) if a <= b else (x >= a) | (x < b)
TF = "chart (min)"
