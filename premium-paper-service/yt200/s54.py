"""R1-062 R1-089 R1-102 R1-106-2 R1-117-1 R1-117-2 R1-117-3: three MACD histograms, the first five minutes with a fair value gap, MACD divergence, doji breaks,
and the 1-minute double bottom, range break and shrinking MACD bars of one video."""
import math

import numpy as np

from yt200.kit import strat, T, I, hl, touch_after

NAN = float("nan")
_fin = math.isfinite


def _piv(x, k, low):
    """bool [n]: x[j] is the lowest (low=True) / highest of x[j-k .. j+k] (the window cut at the day's start; the first of equal
    values wins). A pivot at j is known only at the close of minute j+k - callers use it from then on."""
    x = np.asarray(x, float); n = len(x); fill = np.inf if low else -np.inf
    v = np.where(np.isfinite(x), x, fill); pad = np.concatenate([np.full(k, fill), v, np.full(k, fill)])
    W = np.lib.stride_tricks.sliding_window_view(pad, 2 * k + 1)
    idx = np.argmin(W, 1) if low else np.argmax(W, 1)
    return (idx == k) & np.isfinite(x)


def _room(D, it):
    """False when the signal's minute ended at the stop or the target: nothing is left to trade for"""
    s, c = it["s"], float(D.Cf[it["m"]]); return s * (c - it["istop"]) >= 2 and s * (it["itgt"] - c) >= 1


# ------------------------------------------------------------------------------------------------------------- R1-062
def _r062(D, Q):
    """1-minute NIFTY: three MACD histograms. Long side (34/144 green): a light-green (shrinking) 13/21 bar, then the first red 5/8
    bar, then the first dark-green (growing) 13/21 bar -> long at the next candle's open. If the 13/21 turns red first, the first
    dark-green 34/144 bar is the entry instead. Shorts mirror it."""
    _, _, a1 = D.ind("macd", 1, Q["f1"], Q["s1"], Q["sig_n"])
    _, _, a2 = D.ind("macd", 1, Q["f2"], Q["s2"], Q["sig_n"])
    _, _, a3 = D.ind("macd", 1, Q["f3"], Q["s3"], Q["sig_n"])
    h1, h2, h3 = a1.tolist(), a2.tolist(), a3.tolist(); Hs, Ls, Cs = D.H.tolist(), D.L.tolist(), D.C.tolist()
    t0, t1 = T(Q["t_from"]), T(Q["t_to"]); out = []
    for s in (1, -1):
        st = 0; j0 = 0
        for j in range(1, min(t1, 374) + 1):
            x1, x2, x3, p1, p2 = s * h1[j], s * h2[j], s * h3[j], s * h1[j - 1], s * h2[j - 1]
            if not (_fin(x1) and _fin(x2) and _fin(x3) and _fin(p1) and _fin(p2)): continue
            if x1 <= 0: st = 0; continue                                   # the long-term histogram is not on this side
            fire = False
            if st == 0:
                if x2 > 0 and x2 < p2: st = 1; j0 = j                      # shorter, light bar on the 13/21: momentum weakening
            elif st == 1:
                if x3 < 0: st = 2                                          # first opposite bar on the 5/8
            elif st == 2:
                if x2 < 0: st = 3                                          # the 13/21 turned too: a deeper pullback
                elif x2 > p2: fire = True                                  # first dark (growing) 13/21 bar
            elif st == 3:
                if x1 > p1: fire = True                                    # first dark (growing) 34/144 bar
            if not fire: continue
            st = 0
            if j < t0 or not _fin(Cs[j]): continue
            a = j0 if Q["sw_n"] <= 0 else max(0, j - Q["sw_n"] + 1)
            if s > 0:
                v = [y for y in Ls[a: j + 1] if _fin(y)]; stop = min(v) - Q["buf"] if v else NAN
            else:
                v = [y for y in Hs[a: j + 1] if _fin(y)]; stop = max(v) + Q["buf"] if v else NAN
            if not _fin(stop) or s * (Cs[j] - stop) <= 0: continue
            out.append(I(D, s, j, stop, rr=Q["rr_t"]))
    return sorted(out, key=lambda x: x["m"])


@strat("R1-062", "Three MACD histograms (34/144, 13/21, 5/8) pullback scalp", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", f1=34, s1=144, f2=13, s2=21, f3=5, s3=8, sig_n=9, sw_n=0, buf=0.0,
              rr_t=2.0, t_from="09:20", t_to="14:30"),
       notes="1-minute NIFTY with three MACD histograms: long-term (34/144), medium-term (13/21) and short-term (5/8). While the long-term one is above zero, a "
             "pullback is awaited: the medium-term histogram prints a smaller bar, then the short-term one goes below zero, and at the next growing bar of the "
             "medium-term one the ATM call is bought. If the medium-term histogram has gone below zero too, the first growing bar of the long-term one is the "
             "entry instead. The mirror, with the long-term histogram below zero, buys the ATM put. Stop at the swing low of the pullback (for puts: the swing "
             "high), target twice that distance; one trade a day.",
       filled="The video names no option: the ATM option of this week is bought. The method is shown on EURUSD and said to work on any liquid market. The signal "
              "line is not mentioned: the usual 9 candles. The swing low is read as the lowest low since the first smaller bar of the medium-term histogram. The "
              "warning about flat markets, in which the long-term histogram keeps changing colour, comes without a rule and is left out. Ours: signals from 9:20 "
              "to 14:30, one trade a day, out at 15:15.")
def _(D, Q): return _r062(D, Q)


# ------------------------------------------------------------------------------------------------------------- R1-089
def _r089(D, Q):
    """first 5-minute candle's range; a 1-minute close beyond it is a break; the break must leave a fair value gap (3-candle gap)
    whose middle candle is the break candle or one of the next fvg_w; that gap is the point of interest. When price comes back to
    tap it and a candle closes beyond it in the break direction (green above it for up, red below it for down) -> entry."""
    a = Q["rng_min"]; hi, lo = hl(D, 0, a)
    if not (_fin(hi) and _fin(lo)): return []
    O, H, L, C = D.O.tolist(), D.H.tolist(), D.L.tolist(), D.C.tolist()
    t0, t1 = T(Q["t_from"]), T(Q["t_to"]); w = Q["fvg_w"]; out = []
    prev = NAN
    for q in range(a - 1, -1, -1):
        if _fin(C[q]): prev = C[q]; break
    pend = []; pois = []                                        # pend: [s, break minute]; pois: [s, ready, bottom, top, tapped, alive]
    for q in range(a, min(t1, 374) + 1):
        c = C[q]
        if not _fin(c): continue
        for p in pois:                                          # 1. watch the points of interest formed before this candle
            if not p[5] or p[1] >= q: continue
            s, _, bot, top = p[0], p[1], p[2], p[3]
            if s > 0:
                if c < bot: p[5] = False; continue              # straight through: the zone failed
                if L[q] <= top: p[4] = True
                if p[4] and c > O[q] and c > top:
                    p[5] = False
                    if q >= t0:
                        stop = bot if c - bot <= Q["cap"] else c - Q["cap"]
                        if c - stop > 0: out.append(I(D, 1, q, stop, rr=Q["rr_t"]))
            else:
                if c > top: p[5] = False; continue
                if H[q] >= bot: p[4] = True
                if p[4] and c < O[q] and c < bot:
                    p[5] = False
                    if q >= t0:
                        stop = top if top - c <= Q["cap"] else c + Q["cap"]
                        if stop - c > 0: out.append(I(D, -1, q, stop, rr=Q["rr_t"]))
        for s, lv in ((1, hi), (-1, lo)):                       # 2. a fresh close beyond the range
            if s * (c - lv) > 0 and not (_fin(prev) and s * (prev - lv) > 0): pend.append([s, q])
        prev = c
        keep = []
        for s, k in pend:                                       # 3. a fair value gap completed by this candle (middle = q-1)
            mid = q - 1
            if mid < k: keep.append([s, k]); continue
            if mid > k + w: continue
            h0, l0 = H[mid - 1], L[mid - 1]
            if s > 0 and _fin(h0) and _fin(L[q]) and L[q] > h0: pois.append([1, q, h0, L[q], False, True]); continue
            if s < 0 and _fin(l0) and _fin(H[q]) and H[q] < l0: pois.append([-1, q, H[q], l0, False, True]); continue
            keep.append([s, k])
        pend = keep
    return sorted(out, key=lambda x: x["m"])


@strat("R1-089", "First 5-minute range break, then a retest of its fair value gap", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", rng_min=5, fvg_w=1, cap=15.0, rr_t=2.0, t_from="09:20", t_to="14:30"),
       notes="The high and low of NIFTY's first 5-minute candle (9:15 to 9:20) are marked. On the 1-minute chart a candle must close outside them and leave a fair "
             "value gap: three candles in a row of which the first and the third do not overlap. When NIFTY comes back into that gap and a green candle then "
             "closes above it, the ATM call is bought; after a break downwards, a red candle that closes below its gap buys the ATM put. A close through the far "
             "side of the gap ends the set-up, and the next break is awaited. Stop at the far side of the gap, at most 15 NIFTY points away; target twice the "
             "stop; one trade a day.",
       filled="The trader marks a 'point of interest', which can be a fair value gap or an order block: here it is always the gap, since a break without one is not "
              "valid in the video either. The middle candle of the gap is the breakout candle or the one after it. The stop is taught as 10 to 15 points at most: "
              "15; the target as 1:2 or 1:2.5: 1:2. Strike, expiry and hours are not stated: the ATM option of this week, signals from 9:20 to 14:30, out at "
              "15:15.")
def _(D, Q): return _r089(D, Q)


# ------------------------------------------------------------------------------------------------------------- R1-102
def _r102(D, Q):
    """1-minute MACD (fast 20, slow 26, signal 9): at a bullish MACD / signal cross, the last two confirmed swing lows show a lower
    low while the histogram at those two points is higher -> call at the next candle; stop just under the second swing low, target
    1:2. Puts mirror it. An opposite signal closes the trade (rev)."""
    k = Q["pv"]; H, L, C = D.H, D.L, D.C
    mc, sg, hs = D.ind("macd", 1, Q["fast"], Q["slow"], Q["sig_n"])
    cu = np.zeros(375, bool); cd = np.zeros(375, bool)
    with np.errstate(invalid="ignore"):
        cu[1:] = (mc[1:] > sg[1:]) & (mc[:-1] <= sg[:-1]); cd[1:] = (mc[1:] < sg[1:]) & (mc[:-1] >= sg[:-1])
    PL = np.flatnonzero(_piv(L, k, True)); PH = np.flatnonzero(_piv(H, k, False))
    t0, t1 = T(Q["t_from"]), T(Q["t_to"]); used = set(); sigs = []
    for t in np.flatnonzero(cu | cd).tolist():
        if not _fin(C[t]): continue
        for s, P_, X, cr in ((1, PL, L, cu), (-1, PH, H, cd)):
            if not cr[t]: continue
            conf = P_[P_ + k <= t]
            if len(conf) < 2: continue
            j1, j2 = int(conf[-2]), int(conf[-1])
            if (s, j2) in used or not (_fin(hs[j1]) and _fin(hs[j2])): continue
            if not (s * (X[j2] - X[j1]) < 0 and s * (hs[j2] - hs[j1]) > 0): continue   # price lower low, histogram higher low
            used.add((s, j2)); stop = float(X[j2]) - s * Q["buf"]
            if s * (C[t] - stop) > 0: sigs.append((t, s, stop))
    exc = np.zeros(375, bool); exp_ = np.zeros(375, bool)
    for t, s, _ in sigs: (exp_ if s > 0 else exc)[t] = True        # a call signal closes a put, a put signal closes a call
    out = []
    for t, s, stop in sigs:
        if t0 <= t <= t1:
            kw = {"sig": exc if s > 0 else exp_} if Q["rev"] else {}
            it = I(D, s, t, stop, rr=Q["rr_t"], **kw)
            if _room(D, it): out.append(it)
    return out


@strat("R1-102", "1-minute MACD (20, 26) divergence, enter on the crossover", "buy",
       P=dict(strike="atm", expiry="near", maxn=10, tx="15:15", fast=20, slow=26, sig_n=9, pv=3, buf=2.0, rr_t=2.0, rev=True,
              t_from="09:15", t_to="14:30"),
       notes="1-minute NIFTY with MACD (20, 26, 9). When the price makes a lower low than at the swing low before, while the MACD histogram stands higher at the "
             "second low than at the first, the next bullish crossover of the MACD line over its signal line buys the ATM call. A higher high with a lower "
             "histogram, followed by a bearish crossover, buys the ATM put. Stop 2 NIFTY points beyond the second low (for puts: the second high), target twice "
             "that distance. An opposite signal closes the open trade and opens the other side; up to ten trades a day.",
       filled="The swing points are connected by eye in the video. Here a swing low (high) lies beyond the three candles on each side of it, so it is known three "
              "minutes later; the last two are compared, and a pair gives one entry. 'Slightly below the swing point' is 2 points, and a crossover that ends within 2 "
              "points of the stop is not traded. The trader books strictly at 1:2 while learning, as here; trailing the stop up to 1:3 or 1:4 after some practice "
              "has no rule and is left out. They speak of 8 to 10 trades a day: ten at most. Strike, expiry and a last entry time are not stated: the ATM option "
              "of this week, signals from 9:15 to 14:30, out at 15:15.")
def _(D, Q): return _r102(D, Q)


# ------------------------------------------------------------------------------------------------------------- R1-106-2
def _r106b(D, Q):
    """a doji (body <= body_max of its range); the first of the next `wait` candles that closes above its high -> call, below its
    low -> put. Stop: the breaking candle's low (high). Exit: for a call, a red candle closing below the low of the last green
    candle; for a put, a green candle closing above the high of the last red candle."""
    tf = Q["tf"]; B = D.bars(tf); o, h, l, c = B.o, B.h, B.l, B.c; t0, t1 = T(Q["t_from"]), T(Q["t_to"])
    with np.errstate(invalid="ignore"):
        r = h - l; doji = (r > 0) & (np.abs(c - o) <= Q["body_max"] * r) & (h - np.maximum(o, c) >= Q["tail"] * r) & (np.minimum(o, c) - l >= Q["tail"] * r); gr = c > o; rd = c < o
    exc = np.zeros(375, bool); exp_ = np.zeros(375, bool); lg = lr = NAN
    for j in range(B.n):
        if not np.isfinite(c[j]): continue
        if rd[j] and _fin(lg) and c[j] < lg: exc[int(B.e[j])] = True
        if gr[j] and _fin(lr) and c[j] > lr: exp_[int(B.e[j])] = True
        if gr[j]: lg = float(l[j])
        if rd[j]: lr = float(h[j])
    out = []; seen = set()
    for j in range(B.n):
        if not doji[j]: continue
        for k in range(j + 1, min(B.n, j + 1 + Q["wait"])):
            if not np.isfinite(c[k]): break
            if c[k] > h[j]: s = 1
            elif c[k] < l[j]: s = -1
            else: continue
            e = int(B.e[k])
            if t0 <= e <= t1 and (s, e) not in seen:
                seen.add((s, e))
                if Q["stop_at"] == "brk": stop = float(l[k] if s > 0 else h[k])
                else: stop = float(l[j] if s > 0 else h[j])
                if s * (c[k] - stop) > 0: out.append(I(D, s, e, stop, sig=exc if s > 0 else exp_))
            break
    return sorted(out, key=lambda x: x["m"])


@strat("R1-106-2", "Break of a doji candle's high or low, 5-minute", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", tf=5, body_max=0.1, tail=0.1, wait=3, stop_at="brk", t_from="09:20", t_to="14:30"),
       notes="5-minute NIFTY. A doji, a candle with hardly any body and a tail on both sides, is not traded itself. If one of the next three candles closes above "
             "its high, the ATM call is bought; if one closes below its low, the ATM put. Stop at the low of the candle that broke out (for puts: at its high). "
             "The call is left when a red candle closes below the low of the last green candle, the put when a green candle closes above the high of the last red "
             "one; one trade a day.",
       filled="The chart time is not stated: 5 minutes. A doji is read as a candle whose body is at most 10% of it, with a tail of at least 10% on each side. The "
              "video gives this set-up no stop of its own: the trader's general rule, the low of the candle before the entry candle, is used, and so is their "
              "general exit; for puts both are mirrored. Left out: a second put entry, a long upper wick at a resistance marked by hand, and the doji's high "
              "volume, as NIFTY itself has none. ATM is the trader's word; this week's expiry, signals from 9:20 to 14:30, out at 15:15 and one trade a day are "
              "ours.")
def _(D, Q): return _r106b(D, Q)


# ------------------------------------------------------------------------------------------------------------- R1-117
def _r117a(D, Q):
    """1-minute double bottom: every swing high stays a neckline until a candle closes above it. At that close the first bottom (the
    last swing low before the neckline) and the second bottom (the lowest low after it) must be within tol points, the neckline at
    least `depth` above them, all inside `span` minutes -> call; stop just under the breakout candle; target 2x the stop.
    Double top mirrors it, stop just above the second top."""
    k = Q["pv"]; H, L, C = D.H.tolist(), D.L.tolist(), D.C.tolist()
    ph = _piv(D.H, k, False); pl = _piv(D.L, k, True)
    t0, t1 = T(Q["t_from"]), T(Q["t_to"]); out = []
    PH, PL, aH, aL = [], [], [], []
    for t in range(k, min(t1, 374) + 1):
        j = t - k
        if ph[j]: PH.append(j); aH.append(j)
        if pl[j]: PL.append(j); aL.append(j)
        c = C[t]
        if not _fin(c): continue
        for s, act, other, X, Y in ((1, aH, PL, H, L), (-1, aL, PH, L, H)):
            brk = [jn for jn in act if s * (c - X[jn]) > 0]
            if not brk: continue
            act[:] = [jn for jn in act if jn not in brk]
            if t < t0: continue
            for jn in sorted(brk, reverse=True):
                N = X[jn]; prv = [x for x in other if x < jn]
                if not prv or t - prv[-1] > Q["span"]: continue
                b1 = Y[prv[-1]]; seg = [y for y in Y[jn + 1: t] if _fin(y)]
                if not seg: continue
                b2 = min(seg) if s > 0 else max(seg)
                if abs(b2 - b1) > Q["tol"] or s * (N - (max(b1, b2) if s > 0 else min(b1, b2))) < Q["depth"]: continue
                stop = (L[t] - Q["buf"]) if s > 0 else (b2 + Q["buf"])
                if _fin(stop) and s * (c - stop) > 0: out.append(I(D, s, t, stop, rr=Q["rr_t"]))
                break
    return sorted(out, key=lambda x: x["m"])


@strat("R1-117-1", "1-minute double bottom / top neckline break, 1:2 target", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", pv=3, tol=5.0, depth=10.0, span=60, buf=2.0, rr_t=2.0,
              t_from="09:20", t_to="14:30"),
       notes="1-minute NIFTY. A double bottom is two lows at about the same level with a swing high, the neckline, between them. When a candle closes above the "
             "neckline, the ATM call is bought, with the stop 2 points under that breakout candle. The double top is the mirror: a candle that closes below the "
             "low between two equal highs buys the ATM put, with the stop 2 points above the second high. The target is twice the stop; one trade a day.",
       filled="The video gives the pattern no measures. Here the two lows (highs) lie within 5 points of each other and the neckline at least 10 points away from "
              "both, the breakout comes within 60 minutes of the first one, and a swing point lies beyond the three candles on each side of it. The trader finds "
              "the pattern best at a support while the higher time frame is bullish; neither comes with a rule, so this is left out. So are the earlier entries "
              "shown: near the second low of a very large pattern, and at the break of a small range under the second high. Strike, expiry and hours are not "
              "stated: the ATM option of this week, signals from 9:20 to 14:30, one trade a day, out at 15:15.")
def _(D, Q): return _r117a(D, Q)


def _box(D, Q, cond=None):
    """1-minute box of the last n candles no wider than `width`; a candle closing beyond it is the breakout candle; entry when NIFTY
    trades beyond that candle's high (low) within `wait` minutes; stop beyond its other end; target rr x that risk."""
    n = Q["n"]; H, L, C = D.H, D.L, D.C
    Hv = np.where(np.isfinite(H), H, -np.inf); Lv = np.where(np.isfinite(L), L, np.inf)
    bh = np.lib.stride_tricks.sliding_window_view(Hv, n).max(1); bl = np.lib.stride_tricks.sliding_window_view(Lv, n).min(1)
    t0, t1 = T(Q["t_from"]), T(Q["t_to"]); out = []
    for t in range(max(n, t0), min(t1, 373) + 1):
        c = C[t]; hi, lo = bh[t - n], bl[t - n]
        if not (np.isfinite(c) and np.isfinite(hi) and np.isfinite(lo)) or hi - lo > Q["width"]: continue
        s = 1 if c > hi else (-1 if c < lo else 0)
        if not s or (cond is not None and not cond(s, t - n, t)): continue
        trig = float(H[t] if s > 0 else L[t]); m = touch_after(D, trig, s, t, t + Q["wait"])
        if m is None: continue
        stop = float(L[t] - Q["buf"] if s > 0 else H[t] + Q["buf"])
        it = I(D, s, m, stop, rr=Q["rr_t"], ref=trig)
        if _room(D, it): out.append(it)
    return sorted(out, key=lambda x: x["m"])


@strat("R1-117-2", "1-minute range breakout, stop beyond the breakout candle", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", n=20, width=20.0, wait=3, buf=0.0, rr_t=2.0, t_from="09:20",
              t_to="14:30"),
       notes="1-minute NIFTY. A range is 20 candles in a row that all lie within 20 NIFTY points. A candle that closes outside it is the breakout candle: the ATM "
             "call is bought when NIFTY then trades above the high of a breakout candle that closed above the range, the ATM put when it trades below the low of "
             "one that closed under it, within three minutes. Stop at the other end of the breakout candle, target twice that distance; one trade a day.",
       filled="How long and how tight a range must be is not said: 20 candles within 20 points. No target is named: twice the risk. That the breakout candle's high "
              "or low must be passed within three minutes is ours; there is no trade when the minute in which that happens ends within 2 points of the stop or 1 "
              "point of the target. Left out: ranges along a sloping trend line, which are drawn by hand, and the advice to fit the stop to the size of the "
              "candles, which has no measure. Strike, expiry and hours are not stated: the ATM option of this week, signals from 9:20 to 14:30, one trade a day, "
              "out at 15:15.")
def _(D, Q): return _box(D, Q)


def _r117c(D, Q):
    hs = D.ind("macd", 1, Q["fast"], Q["slow"], Q["sig_n"])[2]
    pv = np.concatenate([[np.nan], hs[:-1]])
    with np.errstate(invalid="ignore"):
        pr = (hs < 0) & (hs > pv); pg = (hs > 0) & (hs < pv)            # pale red: red bars shrinking; pale green: green bars shrinking
    def run(b):
        r = np.zeros(375, int); c = 0
        for i, x in enumerate(b.tolist()): c = c + 1 if x else 0; r[i] = c
        return r
    rr_, rg_ = run(pr), run(pg); f = Q["fade"]
    def cond(s, a, b): return bool(((rr_ if s > 0 else rg_)[a:b] >= f).any())
    return _box(D, Q, cond)


@strat("R1-117-3", "Shrinking MACD histogram, then enter on the range break", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", fast=12, slow=26, sig_n=9, fade=3, n=20, width=20.0, wait=3, buf=0.0,
              rr_t=2.0, t_from="09:20", t_to="14:30"),
       notes="1-minute NIFTY with the MACD histogram. The price stalls in a range, 20 candles in a row within 20 NIFTY points, and inside it the red bars of the "
             "histogram shrink for at least three candles in a row: the sellers are tiring. When a candle then closes above the range and NIFTY trades above that "
             "candle's high within three minutes, the ATM call is bought. The mirror, shrinking green bars and a break downwards, buys the ATM put. Stop at the "
             "other end of the breakout candle, target twice that distance; one trade a day.",
       filled="The video gives no numbers here: MACD is the usual 12, 26, 9; the size of the range, the three shrinking bars and the three minutes are ours. The "
              "sharp move that comes before the range has no measure either; the bars stand for it, red after a fall and green after a rise. Of the stop the "
              "trader only says that it is small: the stop of the range breakout in the same video is used. No target is named: twice the risk. For puts they only "
              "say to plan the reversal: the mirror is played. There is no trade when the minute in which NIFTY passes the breakout candle's high or low ends within "
              "2 points of the stop or 1 point of the target. Strike, expiry and hours are not stated: the ATM option of this week, signals from 9:20 to 14:30, one "
              "trade a day, out at 15:15.")
def _(D, Q): return _r117c(D, Q)
