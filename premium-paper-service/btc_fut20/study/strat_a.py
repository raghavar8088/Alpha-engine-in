"""Indicator strategies: moving averages, Supertrend, Ichimoku, VWAP, Bollinger, RSI, MACD."""
from base import *
RR = COMMON["rr1"]

# ---- moving-average crosses
def _cross(D, p, a, b, side_ok=None, sl=None):
    tf = p["tf"]; up = a > b; dn = a < b
    def f(V):
        x = xup(V.sg * a, V.sg * b)
        if side_ok is not None: x &= side_ok(V)
        return mk(V, x, sl(V) if sl else nan)
    return dict(od=sides(D, p, f), tf=tf, xl=dn, xs=up)
@reg("A004-1", dict(tf=5, n1=9, n2=20, days=5, tol=.0015, near=12, sln=5, rr1=1.5), {
    "tf": (TF, [3, 5, 15]), "n1": ("fast EMA", [5, 9, 13]), "n2": ("slow EMA", [20, 26, 34]), "days": ("levels from last days", [2, 3, 5, 10]),
    "tol": ("distance to level", [.001, .0015, .003]), "near": ("candles after touch", [6, 12, 24]), "sln": ("stop behind last candles", [2, 5, 10, 20])},
    "Support and resistance = 1-hour swing points (3 candles each side) of the last 5 days, touched within 0.15% in the last 12 candles; stop behind the last 5 candles; whole trade out at 1:1.5.")
def a004(D, p):
    def f(V):
        x = xup(V.ema(p["n1"]), V.ema(p["n2"])); q = V.piv(3, 3, 60); m = _levels(V.l, V.e, np.flatnonzero(x), q[4], q[5], 60, p["days"] * 1440, p["tol"], p["near"])
        y = np.zeros(V.n, bool); y[np.flatnonzero(x)[m]] = True; return mk(V, y, V.lo(p["sln"]))
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _levels(l, e, idx, pl, pli, htf, look, tol, near):
    """For each signal candle: did one of the last `near` lows come within tol of a confirmed higher-chart swing low of the last `look` minutes?"""
    r = np.zeros(len(idx), np.bool_)
    for q in range(len(idx)):
        i = idx[q]; b = e[i] // htf - 1
        if b < 0: continue
        lo = 1e18
        for j in range(max(0, i - near + 1), i + 1): lo = min(lo, l[j])
        k = b; last = -1
        while k >= 0 and (b - k) * htf < look:
            if pli[k] >= 0 and pli[k] != last:
                last = pli[k]
                if (b - last) * htf < look and abs(lo - pl[k]) <= tol * abs(lo): r[q] = True; break
                k = last
            else: k -= 1
    return r
@reg("A037-3", dict(tf=60, n1=7, n2=30, sln=10, box=1), {"tf": (TF, [5, 15, 30, 60, 240]), "n1": ("fast average", [5, 7, 10, 14]), "n2": ("slow average", [20, 30, 50, 100]),
    "sln": ("stop behind last candles", [5, 10, 20, 40]), "box": ("skip the range after 3 losses", [0, 1])},
    "1-hour chart, simple averages; stop behind the last 10 candles; after three losing crosses in a row, trade again only when price closes outside that range.")
def a037_3(D, p):
    tf = p["tf"]; a, b = D.sma(tf, p["n1"]), D.sma(tf, p["n2"]); B = D.b(tf); ok = _box3(a, b, B.h, B.l, B.c) if p["box"] else np.ones(B.n, bool)
    return _cross(D, p, a, b, lambda V: ok, lambda V: V.lo(p["sln"]))
@njit(cache=True, nogil=True)
def _box3(a, b, h, l, c):
    n = len(c); ok = np.ones(n, np.bool_); s = 0; px = 0.0; st = [0, 0, 0]; lose = 0; hi = lo = np.nan; inbox = False; starts = [0, 0, 0]
    for i in range(1, n):
        if inbox and (c[i] > hi or c[i] < lo): inbox = False; lose = 0
        x = 1 if (a[i] > b[i] and a[i - 1] <= b[i - 1]) else -1 if (a[i] < b[i] and a[i - 1] >= b[i - 1]) else 0
        if x:
            if s != 0:
                if s * (c[i] - px) < 0: lose += 1
                else: lose = 0
                starts[0], starts[1], starts[2] = starts[1], starts[2], st[2]
                if lose >= 3 and not inbox:
                    hi = -1e18; lo = 1e18
                    for j in range(starts[0], i + 1): hi = max(hi, h[j]); lo = min(lo, l[j])
                    inbox = True
            s = x; px = c[i]; st[2] = i
        ok[i] = not inbox
    return ok
@reg("A053-1", dict(tf=15, n1=9, n2=20, ht=60, hn=50), {"tf": (TF, [5, 15, 30, 60]), "n1": ("fast EMA", [5, 9, 13]), "n2": ("slow EMA", [20, 26, 34, 50]), "ht": ("trend chart (min)", [60, 240]),
    "hn": ("trend EMA", [20, 50, 100, 200]), "hs": ("stop %", [nan, .005, .01, .02])}, "15-minute chart; the 1-hour trend = price above or below its 50 EMA; no stop, out on the opposite cross.", drop=("trend", "slm", "slf", "ber", "trk", "rr1"))
def a053(D, p):
    tf = p["tf"]; t = D.htf(tf, D.b(p["ht"]).c - D.ema(p["ht"], p["hn"]), p["ht"]); return _cross(D, p, D.ema(tf, p["n1"]), D.ema(tf, p["n2"]), lambda V: V.sg * t > 0)
@reg("B089-1", dict(tf=3, n1=9, n2=21), {"tf": (TF, [3, 5, 15, 30, 60]), "n1": ("fast EMA", [5, 9, 12, 20]), "n2": ("slow EMA", [21, 34, 50, 100, 200]), "hs": ("stop %", [nan, .005, .01, .02])},
    "The speaker hides the lengths: 9 and 21 EMA used; always out on the opposite cross; tested on Bitcoin, not on the altcoin of the video.", drop=("slm", "slf", "ber", "trk", "rr1"))
def b089(D, p): return _cross(D, p, D.ema(p["tf"], p["n1"]), D.ema(p["tf"], p["n2"]))
@reg("A014-1", dict(tf=60, a=15, b=21, cc=55, d=100, body=.7, look=100, minrr=1.0), {"tf": (TF, [15, 30, 60, 240]), "a": ("EMA 1", [10, 15, 20]), "b": ("EMA 2", [21, 26, 34]), "cc": ("EMA 3", [50, 55, 89]),
    "d": ("EMA 4", [100, 144, 200]), "body": ("strong candle: body share", [.5, .6, .7, .8]), "look": ("target: high of last candles", [50, 100, 200]), "minrr": ("smallest reward", [0., 1., 1.5])},
    "1-hour chart; crossover complete = both fast EMAs beyond both slow ones; strong candle = body at least 70% of its range that touches the fast EMAs; stop behind that candle; target = highest price of the last 100 candles, skipped below 1:1.")
def a014(D, p):
    def f(V):
        a, b, c1, d = V.ema(p["a"]), V.ema(p["b"]), V.ema(p["cc"]), V.ema(p["d"]); bull = np.minimum(a, b) > np.maximum(c1, d)
        r = V.h - V.l; L = bull & (V.c > V.o) & (V.c - V.o >= p["body"] * r) & (V.l <= np.maximum(a, b)) & (V.c > np.minimum(a, b))
        return mk(V, L, V.l - .0002 * np.abs(V.c), V.hi(p["look"]))
    return dict(od=sides(D, p, f))
@reg("A033-1", dict(tf=15, a=30, b=50, cc=100, tight=.0015, look=30, pv=5, rr1=2.0), {"tf": (TF, [5, 15, 60, 240]), "a": ("EMA 1", [20, 30]), "b": ("EMA 2", [50, 60]), "cc": ("EMA 3", [100, 150, 200]),
    "tight": ("EMAs count as together within", [.001, .0015, .003, .005]), "look": ("candles since together", [20, 30, 60]), "pv": ("swing size", [3, 5, 10])},
    "EMAs together = within 0.15% of price during the last 30 candles; then in order, and a close above the last swing high (5 candles each side); stop behind the lower of the last swing low and the 100 EMA; target 1:2.")
def a033(D, p):
    def f(V):
        a, b, d = V.ema(p["a"]), V.ema(p["b"]), V.ema(p["cc"]); w = np.maximum(np.maximum(a, b), d) - np.minimum(np.minimum(a, b), d)
        was = rsum(w < p["tight"] * np.abs(V.c), p["look"]) > 0; q = V.piv(p["pv"]); L = was & (a > b) & (b > d) & (V.c > q[0]) & (lag(V.c) <= q[0])
        return mk(V, L, np.minimum(q[4], d) - .0002 * np.abs(V.c))
    return dict(od=sides(D, p, f))
@reg("A035-1", dict(tf=15, n=200, rn=14, mid=50, k=2.0, rr1=2.0, dirn=1), {"tf": (TF, [5, 15, 60, 240]), "n": ("long EMA", [100, 200]), "rn": ("RSI length", [9, 14, 21]), "mid": ("RSI above", [50, 55, 60]), "k": ("stop: candle length x", [1., 1.5, 2., 3.])},
    "15-minute chart; engulfing candle that has closed; stop = two times the candle's high-to-low length below the entry; buys only.")
def a035(D, p):
    r = D.rsi(p["tf"], p["rn"])
    def f(V):
        rr = r if V.sg > 0 else 100 - r; L = (V.c > V.ema(p["n"])) & (rr > p["mid"]) & bengulf(V); return mk(V, L, V.c - p["k"] * (V.h - V.l))
    return dict(od=sides(D, p, f))

# ---- EMA pullbacks
@reg("A011-1", dict(tf=15, n1=9, n2=20, sw=5, maxx=4, val=3, rr1=2.0), {"tf": (TF, [5, 15, 60, 240]), "n1": ("fast EMA", [9, 13, 20]), "n2": ("slow EMA", [20, 34, 50]), "sw": ("stop behind last candles", [1, 5, 10]),
    "maxx": ("range filter: most EMA crossings in 30 candles", [2, 4, 6, 30]), "val": ("candles to trigger", [1, 3, 6])},
    "15-minute chart; pullback touches the EMAs in the last 3 candles without a close beyond them, then a candle back in the trend: order at the break of that candle, good for 3 candles; stop behind the last 5 candles; target 1:2; skipped when price crossed the 20 EMA more than 4 times in 30 candles.")
def a011(D, p):
    def f(V):
        a, b = V.ema(p["n1"]), V.ema(p["n2"]); lo, hi = np.minimum(a, b), np.maximum(a, b); s = V.c > b; x = rsum(np.r_[False, s[1:] != s[:-1]], 30)
        L = (V.c > hi) & (V.lo(3) <= hi) & (rsum(V.c < lo, 3) == 0) & (V.c > V.o) & (x <= p["maxx"])
        return mk(V, L, V.lo(p["sw"]) - .0002 * np.abs(V.c), typ=1, px=V.h, bars=p["val"])
    return dict(od=sides(D, p, f))
def _pull(D, p, hours=None, chsw=0):
    tf = p["tf"]; B = D.b(tf)
    def f(V):
        a, b = V.ema(p["n1"]), V.ema(p["n2"]); hi = np.maximum(a, b)
        L = (a > b) & (V.c > hi) & (V.l <= hi) & (rsum(V.c < b, 3) == 0) & (V.c > V.o)
        if hours: L &= tod(V, *hours)
        return mk(V, L, V.lo(p["sw"]) - .0002 * np.abs(V.c))
    return sides(D, p, f)
_PULL = {"n1": ("fast EMA", [5, 9, 13, 20]), "n2": ("slow EMA", [20, 26, 34, 50]), "sw": ("stop behind last candles", [3, 5, 10, 20])}
@reg("A055-1", dict(tf=15, n1=9, n2=20, sw=10, win=1, ride=1), {**_PULL, "tf": (TF, [5, 15, 30, 60]), "win": ("only 6 pm-midnight India", [0, 1]), "ride": ("out on a close beyond the slow EMA", [0, 1])},
    "15-minute chart, 6 pm to midnight India time; entry at the close of the bounce candle; stop behind the last 10 candles; held until a candle closes beyond the 20 EMA (the speaker's second exit).")
def a055_1(D, p):
    od = _pull(D, p, (750, 1110) if p["win"] else None); c = D.b(p["tf"]).c; e = D.ema(p["tf"], p["n2"])
    return dict(od=od, tf=p["tf"], xl=c < e, xs=c > e) if p["ride"] else dict(od=od)
@reg("A055-2", dict(tf=240, n1=9, n2=20, sw=10, pv=3, tlm=1), {**_PULL, "tf": (TF, [60, 120, 240, 480, 1440]), "pv": ("swing size for the exit", [2, 3, 5]), "tlm": ("exit when structure changes", [0, 1])},
    "4-hour chart; stop behind the last 10 candles, then moved up behind each new swing (3 candles each side): out when the last swing breaks.")
def a055_2(D, p):
    q = D.piv(p["tf"], p["pv"]); return dict(od=_pull(D, p), tf=p["tf"], tl=q[4], ts=q[0])
@reg("B006-1", dict(tf=5, n1=50, n2=200, ht=60, buf=.0002, val=6, rr1=1.5, rr2=2.0, f1=.5), {"tf": (TF, [3, 5, 15]), "n1": ("pullback EMA", [20, 34, 50]), "n2": ("long EMA", [100, 200]), "ht": ("trend chart (min)", [60, 240]),
    "val": ("candles from touch to entry", [3, 6, 12]), "rr2": ("second target", [2., 3., 4.]), "f1": ("part closed at target 1", [.5, 1.]), "bea": ("stop to entry after target 1", [0, 1])},
    "Pullback = the wick touches the 50 EMA within the last 6 candles and no candle closes beyond it; then a candle breaks and closes beyond the previous candle; stop just behind the pullback; half out at 1:1.5, half at 1:2.")
def b006(D, p):
    tf, ht = p["tf"], p["ht"]; H = D.b(ht); a, b = D.htf(tf, H.c - D.ema(ht, 50), ht), D.htf(tf, H.c - D.ema(ht, 200), ht)
    def f(V):
        x, y = V.ema(p["n1"]), V.ema(p["n2"]); k = p["val"]; touch = rsum(V.l <= x, k) > 0
        L = (V.sg * a > 0) & (V.sg * b > 0) & (x > y) & touch & (rsum(V.c < x, k) == 0) & (V.c > V.o) & (V.c > lag(V.h)) & (V.h > lag(V.h))
        return mk(V, L, V.lo(k) - p["buf"] * np.abs(V.c))
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _ha(o, h, l, c):
    n = len(c); ho, hc = np.empty(n), np.empty(n); ho[0] = (o[0] + c[0]) / 2
    for i in range(n):
        hc[i] = (o[i] + h[i] + l[i] + c[i]) / 4
        if i: ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    return ho, hc
@reg("B113-1", dict(tf=1, ht=5, n=21, big=2.0, val=5, sw=1, rr1=2.0), {"tf": (TF, [1, 3, 5]), "ht": ("trend chart (min)", [5, 15, 30]), "n": ("EMA length", [13, 21, 34, 50]), "big": ("skip candles above (x ATR)", [1.5, 2., 3.]),
    "val": ("candles to trigger", [2, 5, 10]), "sw": ("stop behind last candles", [1, 5, 10])},
    "Bitcoin instead of NIFTY, all hours; the 1-minute candle's body must be clear of the 21 EMA and be no bigger than 2 ATR; order at the break of its high, good for 5 candles; stop behind that candle; target 1:2.", minutes=True)
def b113(D, p):
    tf, ht = p["tf"], p["ht"]; H = D.b(ht); ho, hc = D.memo(("ha", ht), lambda: _ha(H.o, H.h, H.l, H.c)); m = D.ema(ht, p["n"])
    s = np.where(np.minimum(ho, hc) > m, 1.0, np.where(np.maximum(ho, hc) < m, -1.0, 0.0)); t = D.htf(tf, s, ht)
    def f(V):
        x = V.ema(p["n"]); L = (V.sg * t > 0) & (np.minimum(V.o, V.c) > x) & (V.c > V.o) & (V.h - V.l <= p["big"] * V.atr())
        return mk(V, L, V.lo(p["sw"]), typ=1, px=V.h, bars=p["val"])
    return dict(od=sides(D, p, f))
@reg("A047-1", dict(tf=15, n=200, away=10, look=20, rr1=2.0, ber=1.0, sun=1), {"tf": (TF, [5, 15, 30, 60]), "n": ("EMA length", [100, 200]), "away": ("candles on the other side first", [5, 10, 30]), "look": ("candles to the retest", [10, 20, 40]),
    "sun": ("no Sunday trades", [0, 1])}, "Break = first close beyond the 200 EMA after 10 closes on the other side; retest within 20 candles that touches the EMA and closes back; stop behind the lowest price since the break; target 1:2 (none is given); stop to entry at 1:1; no Sunday.")
def a047(D, p):
    def f(V):
        od = K(_brk_ema, V, V.ema(p["n"]), p["away"], p["look"])
        if p["sun"] and len(od): od = od[(od[:, 0] // 1440 + 2) % 7 != 6]
        return od
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _brk_ema(o, h, l, c, e, m, away, look, out):
    k = 0; below = 0; t = -1; lo = 0.0
    for i in range(1, len(c)):
        if not m[i] == m[i]: continue
        if c[i] < m[i]: below += 1; t = -1; continue
        if below >= away: t = i; lo = l[i]
        elif t >= 0:
            lo = min(lo, l[i])
            if i - t > look: t = -1
            elif l[i] <= m[i] and c[i] > o[i]:
                k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, lo - .0002 * abs(c[i]), np.nan, np.nan, np.inf, np.nan); t = -1
        below = 0
    return k

# ---- Supertrend, Ichimoku, MACD, RSI
@reg("A010-1", dict(tf=240, n=10, m=3.0, tp=.10, re=1), {"tf": (TF, [60, 120, 240, 480, 1440]), "n": ("ATR length", [7, 10, 14, 20]), "m": ("Supertrend factor", [2., 2.5, 3., 4., 5.]), "tp": ("target %", [.03, .05, .1, .15, .2, nan]),
    "re": ("enter again after the target", [0, 1]), "hs": ("stop %", [nan, .02, .03, .05, .08])}, "Supertrend 10 / 3 (usual setting); no stop: a losing trade ends when the Supertrend turns; after the 10% target a new trade opens at the next 4-hour candle.", drop=("rr1", "slm", "slf", "ber", "trk"))
def a010(D, p):
    tf = p["tf"]; d = D.st(tf, p["n"], p["m"])[1]
    def f(V):
        x = d == V.sg; L = x if p["re"] else x & (lag(d, 1, 0) != V.sg); return mk(V, L, nan, V.c + p["tp"] * np.abs(V.c))
    return dict(od=sides(D, p, f), tf=tf, xl=d < 0, xs=d > 0)
@reg("A037-2", dict(tf=5, n=10, m=3.0, near=12, sw=10, old=12, trl=1, tlm=1), {"tf": (TF, [3, 5, 15]), "n": ("ATR length", [7, 10, 14]), "m": ("Supertrend factor", [2., 3., 4.]), "near": ("candles after the touch", [6, 12, 24]),
    "sw": ("stop behind last candles", [5, 10, 20]), "old": ("day must be this many candles old", [6, 12, 36]), "trl": ("out when Supertrend turns", [0, 1]), "tlm": ("trail on the line", [0, 1])},
    "5-minute chart, Supertrend 10 / 3; the level = the day's high or low so far (day starts 5:30 am India), touched within the last 12 candles; stop behind the last 10 candles, then trailed on the Supertrend line.")
def a037_2(D, p):
    tf = p["tf"]; line, d = D.st(tf, p["n"], p["m"]); B = D.b(tf); per = 1440 // tf
    def f(V):
        nl = D.memo(("newlow", tf, V.sg, p["old"]), lambda: _day_low_touch(V.l, per, p["old"])); L = (V.sg * d > 0) & (V.sg * lag(d, 1, 0) < 0) & (rsum(nl, p["near"]) > 0); return mk(V, L, V.lo(p["sw"]))
    x = p["trl"]; return dict(od=sides(D, p, f), tf=tf, xl=d < 0 if x else E0b, xs=d > 0 if x else E0b, tl=np.where(d > 0, line, nan), ts=np.where(d < 0, line, nan))
@njit(cache=True, nogil=True)
def _day_low_touch(l, per, old):
    r = np.zeros(len(l), np.bool_); lo = 0.0
    for i in range(len(l)):
        q = i % per
        if q == 0: lo = l[i]; continue
        if q >= old and l[i] <= lo: r[i] = True
        lo = min(lo, l[i])
    return r
@reg("A040-1", dict(tf=1440, a=9, b=26, cc=52, dirn=1), {"tf": (TF, [240, 480, 1440]), "a": ("conversion length", [7, 9, 12]), "b": ("base length", [22, 26, 34]), "cc": ("lead 2 length", [44, 52, 68]), "hs": ("stop %", [nan, .05, .08, .12])},
    "Daily chart, Ichimoku 9 / 26 / 52 with displacement 1 (no shift); a green candle that closes above the cloud with lead 1 above lead 2; no stop: out when a red candle closes below lead 1.", drop=("rr1", "slm", "slf", "ber", "trk", "sess", "wk", "mh"))
def a040_1(D, p):
    tf = p["tf"]; B = D.b(tf); mid = lambda n: (D.hh(tf, n) + D.ll(tf, n)) / 2; l1 = (mid(p["a"]) + mid(p["b"])) / 2; l2 = mid(p["cc"])
    f = lambda V: mk(V, (V.c > V.o) & (V.sg * l1 > V.sg * l2) & (V.c > V.sg * l1) & (np.arange(V.n) >= p["cc"]))
    return dict(od=sides(D, p, f), tf=tf, xl=(B.c < B.o) & (B.c < l1), xs=(B.c > B.o) & (B.c > l1))
@reg("A057-1", dict(tf=60, a=9, b=26, cc=52, wait=2), {"tf": (TF, [15, 30, 60, 240, 1440]), "a": ("conversion length", [7, 9, 12, 20]), "b": ("base length", [22, 26, 34, 60]), "cc": ("lead 2 length", [44, 52, 120]), "wait": ("candles to wait for the confirmations", [0, 2, 5, 10])},
    "1-hour chart, Ichimoku 9 / 26 / 52 / 26; the two confirmations may come up to 2 candles after the cross; stop behind the cross candle; out on the opposite cross.")
def a057(D, p):
    tf = p["tf"]; B = D.b(tf); mid = lambda n: (D.hh(tf, n) + D.ll(tf, n)) / 2; t, k = mid(p["a"]), mid(p["b"]); l1, l2 = (t + k) / 2, mid(p["cc"]); s = p["b"]
    def f(V):
        x = xup(V.sg * t, V.sg * k); past = lag(V.h, s); conf = (V.c > past) & (V.sg * l1 > V.sg * l2) & (V.sg * t > V.sg * k); L = np.zeros(V.n, bool); sl = np.full(V.n, nan)
        for w in range(p["wait"], -1, -1):
            y = lag(x, w, False).astype(bool) & conf
            for u in range(w): y &= ~lag(conf, u + 1, False).astype(bool)
            L |= y; sl[y] = lag(V.l, w)[y]
        return mk(V, L & (np.arange(V.n) > 80), sl)
    return dict(od=sides(D, p, f), tf=tf, xl=t < k, xs=t > k)
@reg("A031-1", dict(a=12, b=26, s=9, second=1, dirn=1), {"a": ("MACD fast", [6, 8, 10, 12, 15]), "b": ("MACD slow", [17, 21, 26, 34, 39]), "s": ("signal", [5, 7, 9, 12]), "second": ("skip the first cross below zero", [0, 1]), "tf": ("chart (days)", [7, 3, 2, 1]), "hs": ("stop %", [nan, .05, .08, .1, .15, .2, .3])},
    "Weekly chart (week from Monday 5:30 am India); buy the second upward MACD cross below zero, sell on the opposite cross.", drop=("rr1", "slm", "slf", "ber", "trk", "sess", "wk", "mh", "dirn"))
def a031(D, p):
    tf = p.get("tf", 7) * 1440; off = 5 * 1440 if tf == 10080 else 0; B = D.b(tf, off); m, s = D.macd(tf, p["a"], p["b"], p["s"], off); up = xup(m, s); dn = xup(s, m); L = np.zeros(B.n, bool); cnt = 0
    for i in range(B.n):
        if m[i] > 0: cnt = 0
        if up[i]:
            if m[i] < 0: cnt += 1; L[i] = cnt >= 2 or not p["second"]
            else: L[i] = not p["second"]
    od = np.full((int(L.sum()), NC), nan); od[:, 0] = B.e[L]; od[:, 1] = 1; od[:, 2] = 0; od[:, 10] = inf
    return dict(od=od, tf=tf, off=off, xl=dn, xs=up)
@njit(cache=True, nogil=True)
def _cmf(h, l, c, v, n):
    out = np.full(len(c), np.nan); a = np.zeros(len(c))
    for i in range(len(c)):
        r = h[i] - l[i]; a[i] = 0.0 if r <= 0 else ((c[i] - l[i]) - (h[i] - c[i])) / r * v[i]
    s = q = 0.0
    for i in range(len(c)):
        s += a[i]; q += v[i]
        if i >= n: s -= a[i - n]; q -= v[i - n]
        if i >= n - 1 and q > 0: out[i] = s / q
    return out
@reg("A040-2", dict(tf=15, n=20, a=12, b=26, s=9, sw=10, rr1=1.5), {"tf": (TF, [5, 15, 30, 60, 240]), "n": ("money-flow length", [14, 20, 30]), "a": ("MACD fast", [8, 12, 19]), "b": ("MACD slow", [21, 26, 39]), "sw": ("stop behind last candles", [5, 10, 20])},
    "Chaikin money flow 20 and MACD 12 / 26 / 9 (usual settings); stop behind the lowest price of the last 10 candles.")
def a040_2(D, p):
    tf = p["tf"]; B = D.b(tf); m, s = D.macd(tf, p["a"], p["b"], p["s"]); q = D.memo(("cmf", tf, p["n"]), lambda: _cmf(B.h, B.l, B.c, B.v, p["n"]))
    return dict(od=sides(D, p, lambda V: mk(V, xup(V.sg * m, V.sg * s) & (V.sg * q > 0), V.lo(p["sw"]))))
@reg("A364-1", dict(tf=15, n=14, lo=30, m=9, w=10, bexit=1), {"tf": (TF, [5, 15, 60, 240]), "n": ("RSI length", [10, 11, 14, 21]), "lo": ("RSI level", [20, 25, 30, 35]), "m": ("EMA length", [9, 20, 50, 80]), "w": ("candles between the two conditions", [3, 10, 20]),
    "bexit": ("out on a close back across the EMA", [0, 1]), "hs": ("stop %", [nan, .005, .01, .02])}, "15-minute chart (as explained); the two conditions within 10 candles of each other; stop below the candle before the entry candle; out when a candle closes back across the 9 EMA (as tested in the video).")
def a364(D, p):
    tf = p["tf"]; B = D.b(tf); r = D.rsi(tf, p["n"]); m = D.ema(tf, p["m"])
    def f(V):
        q = r if V.sg > 0 else 100 - r; a = xup(q, np.full(len(q), float(p["lo"]))); b = xup(V.c, V.sg * m); up = V.c > V.sg * m; w = p["w"]
        A, Bb = rsum(a, w) > 0, rsum(b, w) > 0; L = (a & Bb & up) | (b & A) ; return mk(V, L, np.minimum(lag(V.l), V.l))
    x = p["bexit"]; return dict(od=sides(D, p, f), tf=tf, xl=B.c < m if x else E0b, xs=B.c > m if x else E0b)
@reg("A462-1", dict(tf=5, n1=20, n2=50, w=5, val=3, rr1=1.0), {"tf": (TF, [1, 5, 15, 60]), "n1": ("average 1", [9, 20, 34]), "n2": ("average 2", [21, 50, 100]), "w": ("candles since the MACD cross", [2, 5, 10]), "val": ("candles to trigger", [1, 3, 6])},
    "The lengths are kept for the speaker's course: 20 and 50 EMA and MACD 12 / 26 / 9 used, 5-minute chart; MACD cross within the last 5 candles; order at the break of the closing candle, good for 3 candles; stop at the far average; target 1:1.")
def a462(D, p):
    tf = p["tf"]; m, s = D.macd(tf)
    def f(V):
        a, b = V.ema(p["n1"]), V.ema(p["n2"]); hi, lo = np.maximum(a, b), np.minimum(a, b); L = (V.c > hi) & (lag(V.c) <= lag(hi)) & (V.sg * m > V.sg * s) & (rsum(xup(V.sg * m, V.sg * s), p["w"]) > 0)
        return mk(V, L, lo, typ=1, px=V.h, bars=p["val"])
    return dict(od=sides(D, p, f))

# ---- VWAP, Bollinger
@reg("A019-1", dict(tf=1, k=1.0, rr1=1.5), {"tf": (TF, [1, 3, 5, 15]), "k": ("band width (x deviation)", [1., 1.5, 2., 2.5])}, "TradingView's session VWAP restarted at 5:30 am India with bands at 1 deviation; the signal candle must lie wholly inside the band; stop behind the highest price of that move outside the band.", minutes=True)
def a019(D, p):
    def f(V): w, s = D.vwap(p["tf"]); return K(_band_rej, V, V.sg * w - p["k"] * s, 1440)
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _band_rej(o, h, l, c, e, lb, step, out):
    k = 0; ext = False; lo = 0.0; day = -1
    for i in range(len(c)):
        d = (e[i] - 1) // step
        if d != day: day = d; ext = False
        if c[i] < lb[i]:
            if not ext: ext = True; lo = l[i]
        if ext:
            lo = min(lo, l[i])
            if c[i] > o[i] and l[i] > lb[i]: k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, lo - .0001 * abs(c[i]), np.nan, np.nan, np.inf, np.nan); ext = False
    return k
@reg("A023-1", dict(tf=5, n=20, m=2.0, piv=2, two=2, far=.5, maxb=60, rr1=1.0, f1=.55, bea=1), {"tf": (TF, [1, 5, 15, 60]), "n": ("band length", [14, 20, 30]), "m": ("band width", [1.5, 2., 2.5]), "piv": ("swing size", [1, 2, 3]), "two": ("closes beyond the neckline", [1, 2]),
    "far": ("skip if this far past the neckline (x height)", [.25, .5, 1.]), "maxb": ("longest pattern (candles)", [30, 60, 120]), "f1": ("part closed at target 1", [.5, .55, 1.])},
    "Swing = lowest of 2 candles each side and outside the band; false break = a wick or one close past it that closes back within a candle; entry after two closes above the neckline, skipped when price is already half the pattern's height away; stop below the second low; 55% out at 1:1, stop to entry, rest at the start of the earlier move (at least 1:2).")
def a023(D, p):
    tf = p["tf"]; mid, sd = D.sma(tf, p["n"]), D.sd(tf, p["n"])
    def f(V): return K(_wm, V, V.sg * mid - p["m"] * sd, V.sg * mid + p["m"] * sd, V.piv(5)[0], p["piv"], p["two"], p["far"], p["maxb"])
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _wm(o, h, l, c, e, lb, ub, bigph, R, two, far, maxb, out):
    k = 0; s = 0; L1 = nl = lo2 = start = 0.0; i1 = 0; cnt = 0; und = False
    for i in range(2 * R + 1, len(c)):
        if s > 0:
            if i - i1 > maxb: s = 0
            elif s < 3 and h[i] >= ub[i]: s = 0                       # touched the other band between the two lows
        if s == 0 or s == 1:
            j = i - R; ok = l[j] < lb[j]
            if ok:
                for q in range(j - R, j + R + 1):
                    if q != j and l[q] <= l[j] and not (q < j and l[q] == l[j]): ok = False; break
            if ok: s = 1; L1 = l[j]; i1 = j; start = bigph[j]; nl = -1e18; und = False; lo2 = 1e18
        if s == 1:
            nl = -1e18
            for q in range(i1, i + 1): nl = max(nl, h[q])
            if i - i1 >= R + 1 and l[i] < L1:
                lo2 = min(lo2, l[i])
                if c[i] > L1: s = 3
                elif und: s = 0
                else: und = True
                if s == 3: cnt = 0
                continue
            elif und:
                if c[i] > L1: s = 3; cnt = 0; lo2 = min(lo2, l[i]); continue
                und = False
        if s == 3:
            lo2 = min(lo2, l[i])
            if c[i] < L1: s = 0; continue
            cnt = cnt + 1 if c[i] > nl else 0
            if cnt >= two:
                H = nl - lo2
                if c[i] - nl <= far * H:
                    sl = lo2 - .0002 * abs(c[i]); r = c[i] - sl; t2 = start if start == start and start > c[i] + 1.2 * r else c[i] + 2 * r
                    k = put(out, k, e[i], 1, 0, np.nan, 0, np.nan, np.nan, sl, np.nan, t2, np.inf, np.nan)
                s = 0
    return k
@reg("A392-1", dict(tf=10, n=12, tol=.001, pb=6, from_=120, buf=.002, rr1=2.0), {"tf": (TF, [5, 10, 15, 30]), "n": ("average length", [12, 20, 34]), "tol": ("near VWAP within", [.0005, .001, .002]), "from_": ("minutes after 5:30 am India", [60, 120, 240, 480]), "buf": ("stop beyond VWAP", [.001, .002, .004])},
    "10-minute chart, day from 5:30 am India, no trade in its first 2 hours; no put-call ratio or other market data exists for Bitcoin, so only price rules; entry when a pullback touches VWAP and the candle closes back; stop 0.2% beyond VWAP; target 1:2; closed at the day's end.")
def a392_1(D, p):
    w = D.vwap(p["tf"])[0]
    def f(V):
        q = V.sg * w; m = V.sma(p["n"]); L = (lag(V.c) > lag(q)) & (lag(V.c) > lag(m)) & (V.l <= q + p["tol"] * np.abs(q)) & (V.c > q) & (V.c > V.o) & (V.e % 1440 >= p["from_"])
        return mk(V, L, np.minimum(V.l, q - p["buf"] * np.abs(q)), tx=(V.e // 1440 + 1) * 1440.0 - 1)
    return dict(od=sides(D, p, f))
@reg("A392-2", dict(tf=10, n=15, m=2.0, sn=12, pct=.2, look=100, rec=5, from_=120, rr1=1.0), {"tf": (TF, [5, 10, 15, 30, 60]), "n": ("band length", [15, 20, 30]), "m": ("band width", [1.5, 2., 2.5]), "pct": ("squeeze: narrowest share", [.1, .2, .3]), "look": ("compared with last candles", [50, 100, 200]),
    "rec": ("candles since the squeeze", [3, 5, 10]), "from_": ("minutes after 5:30 am India", [0, 120, 480])},
    "Bands 15 / 2; squeeze = band width among the narrowest 20% of the last 100 candles within the last 5; entry on a close outside the band on the VWAP and 12-average side; stop at the middle band; quick target 1:1; closed at the day's end.")
def a392_2(D, p):
    tf = p["tf"]; mid, sd = D.sma(tf, p["n"]), D.sd(tf, p["n"]); w = D.vwap(tf)[0]; wd = sd / D.b(tf).c; rk = D.memo(("prank", tf, p["n"], p["look"]), lambda: _prank(wd, p["look"]))
    def f(V):
        sq = lag(rsum(rk <= p["pct"], p["rec"])) > 0; L = sq & (V.c > V.sg * mid + p["m"] * sd) & (V.c > V.sg * w) & (V.c > V.sma(p["sn"])) & (V.e % 1440 >= p["from_"])
        return mk(V, L, V.sg * mid, tx=(V.e // 1440 + 1) * 1440.0 - 1)
    return dict(od=sides(D, p, f))
@njit(cache=True, nogil=True)
def _prank(x, n):
    out = np.full(len(x), np.nan)
    for i in range(n, len(x)):
        s = 0
        for j in range(i - n, i): s += x[j] < x[i]
        out[i] = s / n
    return out
@reg("A017-2", dict(dd=.309, dirn=1), {"dd": ("line below the all-time high", [.15, .175, .2, .225, .25, .275, .309, .33, .35, .375, .4, .45, .5]), "tf": ("chart (min)", [240, 480, 720, 1440, 10080]), "conf": ("closes above the line", [1, 2, 3, 5]), "hs": ("stop %", [nan, .03, .05, .08, .1, .15])},
    "Daily closes: buy when price closes back above the line 30.9% below the all-time high, sell when it closes below the line again.", drop=("rr1", "slm", "slf", "ber", "trk", "sess", "wk", "dirn"))
def a017_2(D, p):
    tf = p.get("tf", 1440); off = 5 * 1440 if tf == 10080 else 0; B = D.b(tf, off); ath = np.maximum.accumulate(np.maximum(B.h, D.ath0)); line = ath * (1 - p["dd"]); up = B.c > line; L = rsum(up, p.get("conf", 1)) >= p.get("conf", 1)
    L = L & (np.arange(B.n) >= p.get("conf", 1)); od = np.full((int(L.sum()), NC), nan); od[:, 0] = B.e[L]; od[:, 1] = 1; od[:, 2] = 0; od[:, 10] = inf
    return dict(od=od, tf=tf, off=off, xl=~up, xs=E0b if False else np.zeros(B.n, bool))
