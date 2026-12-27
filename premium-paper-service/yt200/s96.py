"""Coder 96: R2-283-1 and R2-283-2 (last week's high and low: the sweep and the opposing level, the way back into the fair value gap), R2-285-1 (put at the extension
of resistance, call at the extension of support, rebuilt from the option chain), R2-286-1 to R2-286-4 (Bollinger Bands: wide and flat, wide and sloping, narrow, breaking out)."""
from datetime import date

import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I

NAN = float("nan")


# ------------------------------------------------------------------------------------------------------ R2-283: last week's high and low
def _week(D, H):
    """(index of this week's first candle, last week's high, last week's low)"""
    w = lambda d: date.fromisoformat(d).isocalendar()[:2]; k = 0
    while k < 5 and D.ix > k and w(D.IX.dates[D.ix - k - 1]) == w(D.d): k += 1
    _, hi, lo, _ = P.week_ohlc(D); return int(np.argmax(H.day <= k)), hi, lo


def _opposing(H, e, s):
    """the level the last fall (s 1; rise for s -1) into candle e started from: the open of the first candle of the unbroken run of red (green) candles that made it"""
    j = e
    while j > 0 and not s * (H.c[j] - H.o[j]) < 0: j -= 1
    a = j
    while a > 0 and s * (H.c[a - 1] - H.o[a - 1]) < 0: a -= 1
    return float(s * np.max(s * H.o[a:j + 1]))


def _visits(H, i0, s, lv, tol, held):
    """NIFTY at last week's low (s 1) or high (s -1), candle by candle from this week's first one i0 -> three arrays, each as it stands after the candle: e, the candle with the farthest price of
    the running visit (-1: none), the opposing level, and b, the candle that closed beyond that level and inside last week's range (-1: not yet). A visit begins when the price comes from inside to
    within tol of the level; a new one after the break. It is void once more than `held` candles in a row have closed beyond the level: the market has settled there."""
    n = len(H.c); E_, L_, B_ = np.full(n, -1), np.full(n, NAN), np.full(n, -1); x, c, o = H.l if s > 0 else H.h, H.c, H.o; e = b = -1; lvl = NAN; out = 0
    for i in range(max(i0, 1), n):
        if not np.isfinite(c[i]): break
        out = out + 1 if s * (c[i] - lv) < 0 else 0
        if out > held: e = b = -1
        elif s * (x[i] - lv) <= tol and (s * (x[i] - x[e]) < 0 if e >= 0 and b < 0 else s * (c[i - 1] - lv) > 0 or s * (o[i] - lv) > 0): e, b, lvl = i, -1, _opposing(H, i, s)
        if e >= 0 and b < 0 and s * (c[i] - lvl) > 0 and s * (c[i] - lv) > 0: b = i
        E_[i], L_[i], B_[i] = e, lvl, b
    return E_, L_, B_


@strat("R2-283-1", "Last week's high or low swept, back inside, opposing level breaks", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=1.0, held=12),
       notes="Two levels are marked: last week's high and low. The one NIFTY takes first gives the direction for the rest of the week: after the high only puts are bought, after the low only calls. The sweep itself "
             "is never traded. NIFTY must fail beyond the level and come back into last week's range with a strong 5-minute candle; the ATM put (at the low the ATM call) is bought when a candle "
             "closes beyond the opposing level, the price from which the last push through the level had started. Stop just beyond the sweep, target 1:1, out at 15:15. It needs NIFTY beyond last week's high or low and "
             "back again, so it trades on only about one day in six.",
       filled="The video teaches it on higher timeframes and holds for days: here it is played inside one day, with the levels of last week, signals on 5-minute candles (1 hour, 15 and 5 minutes are offered) and "
              "everything sold the same day. It names no option and no market: the ATM option of this week on NIFTY. The opposing level (CISD) is only drawn: here it is the open of the first candle of the unbroken run of "
              "green (red) candles that made the sweep. How strong the push back must be is not said: one candle with a body of 60% of its range and at least the average size. A break that holds makes the setup void: "
              "here more than twelve closes in a row (one hour) beyond the level, until NIFTY sweeps it anew from inside. The stop is kept between 10 and 40 NIFTY points. Of the two targets the 1:1 is used, as the other "
              "side of last week's range is rarely within one day's reach. Left out: that a level on an older turning point is better, which is a preference, and the trader's own indicator. Hours 9:20 to 14:45 and "
              "two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); i0, hi, lo = _week(D, H); out = []
    if not np.isfinite(hi - lo): return []
    with np.errstate(invalid="ignore"): up, dn = np.flatnonzero(H.h[i0:] > hi), np.flatnonzero(H.l[i0:] < lo)
    if not len(up) and not len(dn): return []
    s = -1 if len(up) and (not len(dn) or up[0] < dn[0]) else 1                # the side taken first this week
    e, _l, b = _visits(H, i0, s, lo if s > 0 else hi, 0.0, Q["held"])
    for i in H.today("09:20", "14:45"):
        if b[i] != i or not any(P.strong(H, j) == s for j in range(e[i], i + 1)): continue
        m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, float(H.l[e[i]] if s > 0 else H.h[e[i]])), rr=Q["rr_t"], tag=f"last week's {'low' if s > 0 else 'high'} swept, opposing level broken"))
    return out


def _next_pool(H, i, s, c, least, other):
    """the nearest turning high above c (low below it for s -1) of the last days that is at least `least` points away; without one, the other end of last week's range"""
    L = [p for _, p in P.last_swings(H, i, s, 60) if s * (p - c) >= least] + [other]
    return float(min(L, key=lambda p: s * (p - c)))


@strat("R2-283-2", "Turn at last week's high or low, entry back in the fair value gap", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", near=.0005, held=12, look=60, way=24),
       notes="5-minute NIFTY at last week's high and low; a touch is enough, a sweep is not needed. At the high: when a candle has closed under the opposing level, the price from which the last rise to the high had "
             "started, and that fall has left a fair value gap, nothing is done until NIFTY comes back up; the ATM put is bought in the minute it touches the gap. A second entry is the inversion: a candle that closes "
             "right through the gap the rise had left on its way to the high. The low mirrors both and buys the ATM call. Stop just beyond the turning point at the level; target the next earlier low (high) that is at "
             "least as far away as the stop, else the other end of last week's range; out at 15:15.",
       filled="The video teaches it on the 1-hour chart and holds for days: here it is played inside one day, with the levels of last week, signals on 5-minute candles (15 and 5 minutes are allowed too) and everything "
              "sold the same day. It names no option and no market: the ATM option of this week on NIFTY. 'At the level' is within 0.05% (about 12 points). The opposing level is only drawn: the open of the first candle "
              "of the unbroken run that led to the level. The gap must have been left by the move that broke it; of several the newest. How deep into the gap is not said: its near edge, and only the first way back after each break counts. How "
              "long it lives neither: until it is filled, NIFTY is back at the level or 60 candles have passed. For the inversion the gap is at most two hours older than the turn. More than twelve closes in a row (one "
              "hour) beyond the level mean that the break holds: no trade. The stop is kept between 10 and 40 NIFTY points. That the side swept first gives the week's direction belongs to the entry on the break, a "
              "strategy of its own; here both sides are played, as in the examples. The two entries may be two positions there; here one at a time. Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); i0, hi, lo = _week(D, H); out = []
    if not np.isfinite(hi - lo): return []
    for s, lv, other in ((1, lo, hi), (-1, hi, lo)):
        e, _l, b = _visits(H, i0, s, lv, Q["near"] * lv, Q["held"]); x = H.l if s > 0 else H.h; X = D.L if s > 0 else D.H; spent = -1
        def add(m, k, ext, tag):
            c = float(D.Cf[m]); st = P.stop_by(D, s, m, ext)
            if s * (c - ext) > 0: out.append(I(D, s, m, st, tgt=_next_pool(H, k, s, c, abs(c - st), other), tag=f"last week's {'low' if s > 0 else 'high'}, {tag}"))
        for i in range(max(i0, 1), H.off + H.n):
            k = i - 1                                                           # the last candle known while candle i runs
            if b[k] >= 0 and b[k] != spent:                                     # the opposing level is broken: wait for the first way back into the gap which that move has left
                g = next((z for z in P.gaps(H, k, s, Q["look"]) if e[k] < z[2] <= b[k] + 1), None)
                if g is not None:
                    edge = g[1] if s > 0 else g[0]
                    if i < H.off: spent = b[k] if s * (x[i] - edge) <= 0 else spent
                    else:
                        a = int(H.t0[i])
                        with np.errstate(invalid="ignore"): f = np.flatnonzero(s * (X[a:a + H.tf] - edge) <= 0)
                        if len(f): spent = b[k]; add(a + int(f[0]), k, float(x[e[k]]), "back in the gap")
            if i < H.off: continue
            if not np.isfinite(H.c[i]): break
            if e[i] >= 0 and s * (H.c[i] - lv) > 0:                             # the inversion: the first close right through the gap made on the way to the level
                g = next((z for z in P.gaps(H, k, -s, Q["look"], False) if e[i] - Q["way"] <= z[2] <= e[i] + 1), None)
                if g is not None:
                    far = g[1] if s > 0 else g[0]
                    if s * (H.c[i] - far) > 0 and not (s * (H.c[g[2]:i] - far) > 0).any(): add(int(H.m[i]), i, float(x[e[i]]), "gap closed through")
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-285-1: the lines of the option chain
def _chain(D):
    """minute by minute, from this week's option chain -> per side (1: calls, the resistance; -1: puts, the support): K, the strike whose options were traded most today; ok, that strike also has the
    most open contracts; ext, the strike moved outwards by the time value left in its own option; back, moved inwards by the time value of its other option. None without a chain"""
    if "s96 chain" not in D._oc:
        ks = np.array(D.strikes(), float); n = len(ks); t = np.arange(375); X, r = {}, {}
        for s in (1, -1) if n else ():
            v, q, c = np.zeros((n, 375)), np.zeros((n, 375)), np.full((n, 375), NAN)
            for j in range(n):
                o = D.opt(s, ks[j], 0)
                if o is not None: v[j], q[j], c[j] = np.nancumsum(o["v"]), np.nan_to_num(E.ffill(o["oi"])), o["cf"]
            a = np.argmax(v, 0); X[s] = c; r[s] = a, (a == np.argmax(q, 0)) & (q.max(0) > 0)
        def left(s, a): return np.maximum(X[s][a, t] - np.maximum(s * (D.Cf - ks[a]), 0), 0)                    # time value of the option of side s at each minute's strike a
        D._oc["s96 chain"] = {s: (ks[a], ok, ks[a] + s * left(s, a), ks[a] - s * left(-s, a)) for s, (a, ok) in r.items()} or None
    return D._oc["s96 chain"]


@strat("R2-285-1", "Put at the extension of resistance, call at the extension of support", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:30", beyond=25.0, room=10.0),
       notes="The option chain gives the two walls of the day: resistance is the strike with the most calls, support the strike with the most puts, traded today and open. While both are strong NIFTY is taken as caught "
             "between them, and nothing is done until it runs a little past one of them, to the wall's extension. At the extension of resistance the ATM put is bought at once, at the extension of support the ATM "
             "call. The target is the wall's inner line, about as far inside the strike as the extension lies outside. The lines are worked out anew every minute. If the wall moves on to the next strike during "
             "a trade, the option is sold. No new trade after 14:30, out at 15:15. Both walls are seldom strong with an extension within reach: it trades on about one day in five, mostly the expiry day and the day before.",
       filled="The lines come from a paid tool, the LTP Calculator, and the video does not say how. Rebuilt here: a strike plus or minus the time value left in its own option (for the inner line: in the other option of that "
              "strike). The video's lines lay 26 to 35 points from the strikes with NIFTY near 17,750; ours are mostly 25 to 50 points out when it trades, but they are not the tool's own. Strong is not explained either: here the strike with the most traded "
              "contracts must also have the most open ones, on both sides, as the trader calls a wall shifting while the two disagree. The recorded chain reaches ten strikes each way. No stop is given: 25 NIFTY points beyond the "
              "line, half the way to the next strike's line. The target is only read off for the put (17,767 under 17,800); the call has the mirror. A target nearer than 10 points is not played. That the option is sold when the wall has moved is our reading of 'if a wall weakens, the market goes that way'. Left out: "
              "trading from the inner line and averaging at the extension, which is for bolder traders. Strike (ATM of this week), start at 9:20 and two trades a day are ours.")
def _(D, Q):
    w = _chain(D); out = []
    if w is None: return []
    (R, a, ext, _x), (S, b, low, _y) = w[1], w[-1]; ok = a & b & (S <= R)
    for g, s, wall in ((D.H, -1, 1), (D.L, 1, -1)):                             # g: what reaches the line; a put at the resistance, a call at the support
        K, own, line, back = w[wall]
        with np.errstate(invalid="ignore"): f = np.flatnonzero(ok[:-1] & (wall * (D.Cf[:-1] - line[:-1]) < 0) & (wall * (g[1:] - line[:-1]) >= 0)) + 1
        for m in f[(f >= T("09:20")) & (f <= T("14:30"))].tolist():
            x, tgt = float(line[m - 1]), float(back[m - 1])
            if s * (tgt - D.Cf[m]) < Q["room"]: continue
            out.append(I(D, s, m, P.stop_by(D, s, m, x - s * Q["beyond"]), tgt=tgt, sig=own & (wall * (K - K[m - 1]) > 0), tag=f"extension of {'resistance' if s < 0 else 'support'} {K[m - 1]:.0f}"))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-286: Bollinger Bands, wide, narrow and opening
def _bands(D, tf, nd):
    """Bollinger Bands (20, 2) on tf-minute candles -> (candles, lower, middle, upper line, width, the width as a share of its average over the 50 candles before)"""
    k = ("s96 bands", tf)
    if k not in D._oc:
        H = P.hist(D, tf, nd); lo, mid, up = H.ind("bb", 20, 2.0); w = up - lo; D._oc[k] = H, lo, mid, up, w, w / np.concatenate([[NAN], E.sma(w, 50)[:-1]])
    return D._oc[k]


def _moved(z, w, i, k=6):
    """how far line z has moved over the last k candles, as a share of the bands' width"""
    return (z[i] - z[i - k]) / w[i]


OURS = ("The video names no option: the ATM option of this week is bought. Bands 20 and 2: only the middle line's 20 is said. How narrow and how wide the bands must be is only shown: narrow is up to 75% of their average "
        "width over the last 50 candles, everything above counts as wide, as the trader knows only these two states. ")
FIVE = "The chart is not stated; the trader speaks of 5 or 15 minutes and of one to three trades a day: 5 minutes and at most three. "


@strat("R2-286-1", "Wide, flat Bollinger Bands: trade from one outer line to the other", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", tight=.75, flat=.2),
       notes="5-minute NIFTY with Bollinger Bands. While the bands are wide and both outer lines run straight, NIFTY is expected to swing from one line to the other. A candle that touches the lower line and closes back "
             "above it, green or as a hammer, buys the ATM call; the mirror at the upper line buys the ATM put. The target is the other outer line, the stop lies just beyond the signal candle. When the lines slope "
             "nothing is done here, as the market then goes one way.",
       filled=OURS + "Straight has no number: neither outer line has moved more than 20% of the bands' width in the last half hour, judged on the candle before the touch. The entry is drawn as a bounce from the line: hence the "
              "close back inside. No stop is given: 10 to 40 NIFTY points, beyond the signal candle. The target is the other line as it stands at the entry. " + FIVE + "Hours 9:20 to 14:45, out at 15:15.")
def _(D, Q):
    H, lo, _mid, up, w, r = _bands(D, 5, 5); out = []
    for i in H.today("09:20", "14:45"):
        if not r[i - 1] > Q["tight"] or not max(abs(_moved(z, w, i - 1)) for z in (up, lo)) <= Q["flat"]: continue
        for s, near, far in ((1, lo[i], up[i]), (-1, up[i], lo[i])):
            if P.rejection(H, i, near, s):
                m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, float(H.l[i] if s > 0 else H.h[i])), tgt=float(far), tag=f"bounce from the {'lower' if s > 0 else 'upper'} line of flat bands"))
    return out


@strat("R2-286-2", "Wide Bollinger Bands with all three lines sloping: go with the slope", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", tight=.75, slope=.2, rr_t=2.0),
       notes="5-minute NIFTY with Bollinger Bands. When the bands are wide and the upper, the middle and the lower line all point down, the market is expected to keep falling, red candle after red candle; when all three "
             "point up, to keep rising. The first red candle of such a phase buys the ATM put, the first green one of a rising phase the ATM call. Only that direction is traded, once in each phase. Stop just "
             "beyond that candle, target 2 x the risk, out at 15:15.",
       filled=OURS + "How steep the lines must be is not said: each of the three has moved more than 20% of the bands' width in the last half hour, all to the same side; less than that counts as straight. No entry point, stop or "
              "target is given: the first candle in the direction of the slope, 10 to 40 NIFTY points beyond it, 2 x the risk. That volume and volatility are on that side is said as a consequence and not asked for. " + FIVE + "Hours 9:20 to 14:45.")
def _(D, Q):
    H, lo, mid, up, w, r = _bands(D, 5, 5); out = []; was = 0; done = False
    for i in H.today("09:15", "14:45"):
        g = [_moved(z, w, i) for z in (up, mid, lo)]; s = 0 if not r[i] > Q["tight"] else 1 if min(g) > Q["slope"] else -1 if max(g) < -Q["slope"] else 0
        if s != was: was, done = s, False
        m = int(H.m[i])
        if not s or done or P.color(H, i) != s or m < T("09:20"): continue
        done = True; out.append(I(D, s, m, P.stop_by(D, s, m, float(H.l[i] if s > 0 else H.h[i])), rr=Q["rr_t"], tag=f"all three lines point {'up' if s > 0 else 'down'}"))
    return out


@strat("R2-286-3", "Narrow Bollinger range scalp, 2 to 5 points between the lines", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", tight=.75, scalp=5.0),
       notes="1-minute NIFTY with Bollinger Bands. When the bands have become narrow, NIFTY is stuck in a small range and still turns at the outer lines. A candle that touches the lower line and closes back above it buys "
             "the ATM call, the mirror at the upper line the ATM put, for a scalp of 5 NIFTY points, the most the trader names (2 to 5). Stop just beyond the candle, at least 10 points. Options can hardly follow so small a "
             "move: 5 NIFTY points are about Rs 2.50 on an ATM option, and more than half of that goes on charges and on the gap between buying and selling price. It is played as taught all the same; most trades last a minute or two.",
       filled=OURS + "The chart is not stated: 1 minute, as a scalp of 2 to 5 points fits no larger one. Whether the points are NIFTY's or the option's is not said: NIFTY's, as they are the room between the lines of its chart. No stop is "
              "given: 10 to 40 NIFTY points, beyond the signal candle. Narrow is judged on the candle before the touch. Low volume and small candles are named as what comes with narrow bands and are not asked for apart. "
              "Three trades a day, 9:20 to 14:45, out at 15:15.")
def _(D, Q):
    H, lo, _mid, up, _w, r = _bands(D, 1, 1); out = []
    for i in H.today("09:20", "14:45"):
        if not r[i - 1] <= Q["tight"]: continue
        for s, near in ((1, lo[i]), (-1, up[i])):
            if P.rejection(H, i, near, s):
                m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, float(H.l[i] if s > 0 else H.h[i])), pts=Q["scalp"], tag=f"{'lower' if s > 0 else 'upper'} line of narrow bands"))
    return out


@strat("R2-286-4", "Narrow Bollinger range breaks, trade the side the bands open to", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", tight=.75, grow=1.1, least=12, shut=.9),
       notes="5-minute NIFTY with Bollinger Bands. The market is stuck in a range and the bands are narrow. When a candle closes outside that range, with more volume than usual, and the bands open wide, one side has lost and a big "
             "move is expected: a close above the range buys the ATM call, a close below it the ATM put. There is no target: the move lasts as long as the bands stay wide, so the option is sold when "
             "they begin to close again, at the latest at 15:15. The stop lies just beyond the candle that broke out.",
       filled=OURS + "The range is the high and low of the narrow stretch, at least of the last twelve candles (one hour). Bands open when they are 10% wider than one candle before; they close when their width has fallen 10% from "
              "its widest since the entry. NIFTY has no volume: contracts traded in this week's options near the money stand in, above the average of today's candles before it (at most 20). No stop is given: 10 to 40 NIFTY "
              "points, beyond the signal candle. " + FIVE + "Hours 9:20 to 14:45.")
def _(D, Q):
    H, _lo, _mid, _up, w, r = _bands(D, 5, 5); v = P.vol_bars(D, 5); out = []; end = H.off + H.n
    for i in H.today("09:20", "14:45"):
        if not (r[i - 1] <= Q["tight"] and w[i] >= Q["grow"] * w[i - 1]): continue
        n = 1
        while n < 60 and r[i - 1 - n] <= Q["tight"]: n += 1
        n = max(n, Q["least"]); s = 1 if H.c[i] > H.h[i - n:i].max() else -1 if H.c[i] < H.l[i - n:i].min() else 0; j = i - H.off
        if not s or not v[j] > np.mean(v[max(j - 20, 0):j]): continue
        m = int(H.m[i]); ex = np.zeros(375, bool)
        with np.errstate(invalid="ignore"): shut = np.flatnonzero(w[i:end] <= Q["shut"] * np.maximum.accumulate(w[i:end])) + i
        ex[H.m[shut]] = True
        out.append(I(D, s, m, P.stop_by(D, s, m, float(H.l[i] if s > 0 else H.h[i])), sig=ex, tag=f"narrow range broken {'upwards' if s > 0 else 'downwards'}, bands open"))
    return out
