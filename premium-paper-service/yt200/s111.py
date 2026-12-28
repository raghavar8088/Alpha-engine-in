"""Coder 111: R2-345 (one option under its balance point, the other above its own), R2-346 (3-minute candle break, then inside bars), R2-347 (line break of a free breakout
indicator), R2-348-1..4 (first support after a small fall; higher low after a large one; back in the busiest zone of the volume profile; that zone broken and tested)."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I, opt_intent, opt_bars


# ------------------------------------------------------------------------------------------------------ R2-345
def _balance(D, s, K):
    """the contract's level for today: half-way between its high and low of the session before; NaN if that was not recorded"""
    p = D.opt_prev(s, K, 0, 1)
    return (float(np.nanmax(p["h"])) + float(np.nanmin(p["l"]))) / 2 if p is not None and np.isfinite(p["h"]).any() else float("nan")


@strat("R2-345", "One option closes under its balance point, the other holds above its own", "buy",
       P=dict(strike="sig", maxn=1, t0="09:20", t1="14:45", tf=3, tp=68.0, least=5.0, most=20.0),
       notes="The call and the put of the strike nearest to NIFTY's opening price each get a balance point for the whole day: the half-way price between that contract's own high and low of the session before. "
             "Their 3-minute charts are watched. When the call closes below its balance point while the put has closed above its own ever since the open, the put is bought; the mirror buys the call. The stop is the "
             "balance point of the option bought, at least 5 and at most 20 rupees away; the target is 68 rupees. One trade a day, out at 15:15.",
       filled="The video trades Bank Nifty: played on NIFTY. How the balance point is worked out is kept back (a 'Gann' level handed out each morning, fixed for the day): here the half-way point of a range, the "
              "level Gann's method gives most weight to, is taken from each contract's high and low of the day before (one price a minute is recorded). Only a put trade is shown: the call side is the mirror. The chart time is not said; the signal "
              "candle shown is the one of 9:54, which exists on 3 minutes and not on 5. No stop is given: below its own balance point the option bought is no longer the strong one. The 150 to 200 Bank Nifty points "
              "a day that they call enough for one trade become 150 / 2.2 = 68 rupees. The strike (at the money at the open), this week's expiry and the hours 9:20 to 14:45 are ours. The further levels they say "
              "they can work out are not shown.")
def _(D, Q):
    if not np.isfinite(D.open): return []
    K = D.atm(0, D.open); o = {s: D.opt(s, K, 0) for s in (1, -1)}; b = {s: _balance(D, s, K) for s in (1, -1)}; out = []
    if o[1] is None or o[-1] is None or not np.isfinite(b[1] + b[-1]): return []
    B = {s: opt_bars(o[s], Q["tf"]) for s in (1, -1)}; c = {s: B[s]["c"] for s in (1, -1)}
    for j in range(B[1]["n"]):
        m = int(B[1]["e"][j])
        if not T("09:20") <= m <= T("14:45"): continue
        for s in (1, -1):
            x = c[s][:j + 1]; x = x[np.isfinite(x)]
            if np.isfinite(c[s][j]) and c[-s][j] < b[-s] and len(x) and x.min() > b[s]:
                p = float(c[s][j]); r = min(max(p - b[s], Q["least"]), Q["most"])
                if p - r > .5: out.append(opt_intent(s, m, K, 0, stop=p - r, ptgt_pts=Q["tp"], tag=f"{'put' if s > 0 else 'call'} under its balance point {b[-s]:.0f}, {'call' if s > 0 else 'put'} above {b[s]:.0f}"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-346
def _breaks(D, H):
    """the first minute from 9:20 on that closes outside the day's first 3-minute candle, then every first close outside a candle that holds an inside bar formed after that ->
    [(minute, side, the marked candle's other end, what broke)]"""
    a, out = H.off, []; L = H.today("09:15", "14:45")
    if not L or L[0] != a: return out
    box = (float(H.h[a]), float(H.l[a]), "first candle"); new = [(int(H.m[i]), float(H.h[i - 1]), float(H.l[i - 1])) for i in L if i > a and P.inside(H, i)]; k = 0
    for m in range(T("09:20"), T("14:45") + 1):
        while k < len(new) and new[k][0] < m:
            if out and new[k][0] >= out[0][0]: box = (new[k][1], new[k][2], "inside bar")
            k += 1
        c = D.C[m]; s = 0 if box is None else 1 if c > box[0] else -1 if c < box[1] else 0
        if s: out.append((m, s, box[1] if s > 0 else box[0], box[2])); box = None
    return out


def _rest(D, Q, pos, m):
    """once the first half is booked the rest leaves when a minute closes beyond the last finished 3-minute candle"""
    x = pos.legs
    if len(x) < 2 or x[0]["open"] or not x[1]["open"]: return None
    H = P.hist(D, 3); i = P.at(H, m - 1)
    return "beyond the last 3-minute candle" if i >= H.off and (D.C[m] < H.l[i] if pos.s > 0 else D.C[m] > H.h[i]) else None


@strat("R2-346", "3-minute candle broken on 1 minute, then inside bars, targets 0.18% and 0.36%", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", t1_pc=.18, t2_pc=.36, risk_pc=.2), manage=_rest,
       notes="NIFTY's first 3-minute candle is marked: the first minute from 9:20 on that closes above its high buys the call, below its low the put. After that every new trade needs an inside bar on the "
             "3-minute chart, a candle that stays within the one before it: the first minute that closes outside that earlier candle is the entry, in either direction. The stop is the other end of the marked "
             "candle, at least 10 points and at most 0.2% of NIFTY away. Half is sold after a move of 0.18%, the rest after 0.36% or as soon as a minute closes beyond the last finished 3-minute candle; a break "
             "to the other side closes the trade at once. Up to three trades a day, out at 15:15.",
       filled="The video trades NIFTY futures and names no option: the ATM option is bought, on NIFTY's own chart. The captions miss most of the speech. Which 3-minute candle is marked is only shown on the screen: "
              "here the first of the day. Heard are the 0.36% of the larger target, the 0.09% of one stop and '0.5 0.2' for the risk to be measured: 0.2% is taken as the most to risk. The size of the first target is "
              "not heard: half of 0.36%. The stop belongs on the 3-minute chart: taken as the other end of the marked candle, and for the second half as the last candle's low (high for a put), as they say for a market "
              "that keeps running. A 3-minute close as a further confirmation is shown once and not asked for here. A second trigger, perhaps engulfing candles, is not clear enough to play. Three trades a day and the "
              "hours are ours.")
def _(D, Q):
    H = P.hist(D, 3); L = _breaks(D, H); out = []; ex = {s: np.zeros(375, bool) for s in (1, -1)}
    for m, s, _, _ in L: ex[-s][m] = True
    for m, s, end, what in L:
        c = float(D.C[m]); r = min(max(s * (c - end) + 1, 10.0), Q["risk_pc"] / 100 * c)
        out.append(I(D, s, m, c - s * r, pts=Q["t1_pc"] / 100 * c, itgt2=c * (1 + s * Q["t2_pc"] / 100), sig=ex[s], tag=f"break of the {'first 3-minute candle' if what == 'first candle' else 'candle that holds an inside bar'}"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-347
def _turns(H, left, right):
    """the chart's turning points: a high above the `left` candles before it and the `right` after it, a low below them -> {1 | -1: [(index it is known at, its index, price)]}"""
    k = ("c111t", left, right)
    if k not in H._c:
        w = left + right + 1; H._c[k] = out = {1: [], -1: []}
        for s, x in ((1, H.h), (-1, -H.l)):
            if len(x) < w: continue
            v = np.lib.stride_tricks.sliding_window_view(x, w); c = v[:, left]
            with np.errstate(invalid="ignore"): ok = np.isfinite(v).all(1) & (c > v[:, :left].max(1)) & (c >= v[:, left + 1:].max(1))
            out[s] = [(int(q) + w - 1, int(q) + left, float(s * c[q])) for q in np.flatnonzero(ok)]
    return H._c[k]


@strat("R2-347", "Free breakout indicator with period 11: its line breaks on 1-minute NIFTY", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", left=11, right=5, rr_t=2.0),
       notes="On 1-minute NIFTY a falling line is drawn through the last two turning highs: the first minute that closes above it buys the call. A rising line is drawn through the last two turning lows: the "
             "first minute that closes below it buys the put. A turning high lies above the 11 minutes before it and the 5 after it, a turning low below them. The stop lies behind the line and the signal "
             "candle, 10 to 40 NIFTY points away, the target is twice that risk. At most two trades a day, out at 15:15.",
       filled="The free TradingView indicator (its name is spoken as TBT Chart Premium) cannot run here and its formula is not explained. The video shows what it does: a resistance line over a falling market, a support "
              "line under a rising one, an arrow when one breaks. Trend lines do the same here, with the period 11 that the trader sets instead of 10 for the turning points; the 5 minutes after a turning point are "
              "ours, and the arrows can differ from the indicator's. The 'possible target area' it marks is not explained: 2 x the risk. No stop is given: behind the line. Fake breakouts are to be avoided with price "
              "action, which is kept for a next video: not filtered. The NIFTY chart shown has 1-minute candles; 3 and 5 are said to work too. The option is not named beyond 'put side': the ATM option of this week. "
              "Two trades a day and the hours 9:20 to 14:45 are ours.")
def _(D, Q):
    H = P.hist(D, 1, 2); tp = _turns(H, Q["left"], Q["right"]); out = []
    for s in (1, -1):
        X = tp[s]; k = 0; last = None
        for i in H.today("09:20", "14:45"):
            while k < len(X) and X[k][0] < i: k += 1                          # turning points known before this minute
            if k < 2 or (X[k - 2][1], X[k - 1][1]) == last: continue
            (_, x1, y1), (_, x2, y2) = X[k - 2], X[k - 1]; g = (y2 - y1) / (x2 - x1)
            if s * g >= 0: continue                                           # calls: only a falling line of highs; puts: only a rising line of lows
            now, was = y2 + g * (i - x2), y2 + g * (i - 1 - x2)
            if s * (H.c[i] - now) > 0 and s * (H.c[i - 1] - was) <= 0:
                last = (x1, x2); m = int(H.m[i]); st = P.stop_by(D, s, m, min(now, H.l[i]) if s > 0 else max(now, H.h[i]))
                out.append(I(D, s, m, st, rr=Q["rr_t"], tag="resistance line broken" if s > 0 else "support line broken"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-348: the size of the first move, and its volume profile
def _candle_break(D, H, i, s, guard):
    """the first minute of the next candle that closes beyond candle i in direction s; None if there is none, or if the price passes `guard` first"""
    lv = H.h[i] if s > 0 else H.l[i]
    for m in range(int(H.m[i]) + 1, min(int(H.m[i]) + H.tf, 374) + 1):
        if D.L[m] < guard if s > 0 else D.H[m] > guard: return None
        if s * (D.C[m] - lv) > 0: return m
    return None


def _fast(H):
    """+1 / -1 for each of today's candles that moves fast (big body, at least the average range), else 0"""
    if "c111f" not in H._c: H._c["c111f"] = np.array([0] * H.off + [P.strong(H, i) for i in range(H.off, H.off + H.n)])
    return H._c["c111f"]


def _first_trades(D, lim):
    """the trader's first trades of the day, 5-minute NIFTY -> [(minute, side, stop level, index the new move starts from, True after a move of more than `lim` %)]. Side 1: the day's
    low came after its high. Up to `lim` % the first candle that has stopped falling fast near that low is enough, beyond it a pullback must hold above the low"""
    k = ("c111a", lim)
    if k in D._oc: return D._oc[k]
    H = P.hist(D, 5); a, f = H.off, _fast(H); out, done = [], set()
    for i in H.today("09:44", "14:44"):
        t, b = int(np.nanargmax(H.h[a:i + 1])), int(np.nanargmin(H.l[a:i + 1]))
        if t == b: continue
        s = 1 if b > t else -1; e, z = a + max(t, b), a + min(t, b); x = H.l if s > 0 else H.h; y = H.h if s > 0 else H.l
        if e in done or f[i] == -s: continue                                  # traded already, or still running fast
        big = abs(y[z] - x[e]) / y[z] * 100 > lim; q = e + int(np.nanargmax(s * y[e:i + 1])); half = (y[q] + x[e]) / 2      # q: the far end of the bounce
        if not big:
            if not (f[z:e + 1] == -s).any() or s * (x[i] - half) > 0: continue      # no fast candle in the move, or the price has already run off
            lv, z0 = float(x[e]), e
        else:
            if not e < q < i: continue
            p = q + 1 + int(np.nanargmin(s * x[q + 1:i + 1])); lv, z0 = float(x[p]), p
            if s * (lv - half) > 0 or s * (lv - x[e]) <= 0: continue           # not given back half of the bounce, or no higher low
        m = _candle_break(D, H, i, s, lv)
        if m is not None: done.add(e); out.append((m, s, lv, z0, big))
    D._oc[k] = out; return out


def _by_size(D, Q, big):
    out = []
    for m, s, lv, _, g in _first_trades(D, Q["lim"]):
        if g == big: out.append(I(D, s, m, P.stop_by(D, s, m, lv, 5, 400), rr=Q["rr_t"], tag=("higher low" if s > 0 else "lower high") if big else "first support" if s > 0 else "first resistance"))
    return out


_NO_OPTION = "The video names no option: the ATM option is bought. "
_HOURS = "The trader first says no trade before 9:40, then that entries count only after the 9:45 candle: the first entry is at 9:45 here. "
_FAST = "A fast candle has a body of at least 60% of its range and is not smaller than the average of the 14 before it. "


@strat("R2-348-1", "First support after a fall of up to 0.65%, break of the slow-down candle", "buy", P=dict(maxn=1, t0="09:45", t1="14:45", lim=.65, rr_t=3.0),
       notes="On 5-minute NIFTY from 9:45: when the low of the day so far came after its high, the whole fall between them is measured. If it is at most 0.65% and holds a fast red candle, the trade waits near "
             "the low for a candle that no longer falls fast, and the first minute that closes above that candle's high buys the call; if the price has already bounced, it must first have given back half of the "
             "bounce. The stop is just under the low, the target three times the risk. After a rise of up to 0.65% the mirror buys the put at the first resistance. One trade a day, out at 15:15.",
       filled=_NO_OPTION + _HOURS + _FAST + "The slowing down is read by eye in the video: here it is the first candle near the low that is not such a fast red one, long lower wick or not. The candle is broken when a "
              "1-minute candle closes beyond it. An uptrend is mentioned once for buying but not checked in any example: left out. So is the advice to look at 1, 5 and 15 minutes together, as no rule goes with it. One "
              "trade a day follows from 'the day's first entry'; the last entry at 14:45 is ours.")
def _(D, Q): return _by_size(D, Q, False)


@strat("R2-348-2", "Higher low after a fall of more than 0.65%, stop under it, target 1:3", "buy", P=dict(maxn=1, t0="09:45", t1="14:45", lim=.65, rr_t=3.0),
       notes="On 5-minute NIFTY from 9:45: when the low of the day so far came after its high and the fall between them is more than 0.65%, that low is only marked. The price must bounce from it and fall back "
             "by at least half of the bounce without breaking the low: the higher low. The first minute that closes above the high of the last pullback candle, once it no longer falls fast, buys the call, with "
             "the stop just under the higher low and a target of three times the risk. After a rise of more than 0.65% the mirror at a lower high buys the put. One trade a day, out at 15:15.",
       filled=_NO_OPTION + _HOURS + "How deep the pullback must be is not said for this case: at least half of the bounce, as the trader asks when the price has run away from a low. Which candle's break is the entry is "
              "not said either: the last candle of the pullback, broken by a 1-minute close, as in the trader's other entries. " + _FAST + "Higher lows after a smaller fall are valid too, but there the first support is "
              "enough: played as a method of its own. One trade a day and the last entry at 14:45 are ours. On days that move less than 0.65% there is no trade.")
def _(D, Q): return _by_size(D, Q, True)


def _busy(D, m0, m1, rows, share):
    """the volume profile of NIFTY's minutes m0 .. m1 in `rows` price rows (each minute counts with the options traded in it, spread over its high-low range) -> [(low, high)] of the
    stretches in which every row has at least `share` of the busiest row's volume, the busiest stretch first"""
    k = ("c111v", m0, m1, rows, share)
    if k not in D._oc:
        h, l, v = D.H[m0:m1 + 1], D.L[m0:m1 + 1], P.volume(D)[m0:m1 + 1]; ok = np.isfinite(h) & np.isfinite(l); h, l, v = h[ok], l[ok], v[ok]; out = []
        if len(h) >= 10 and h.max() > l.min():
            if (v > 0).mean() < .5: v = np.ones(len(h))                       # the options' volume was not recorded: every minute counts the same
            lo = float(l.min()); step = float(h.max() - lo) / rows; i0, i1 = (np.clip(((z - lo) / step).astype(int), 0, rows - 1) for z in (l, h)); per = v / (i1 - i0 + 1)
            d = np.zeros(rows + 1); np.add.at(d, i0, per); np.add.at(d, i1 + 1, -per); p = np.cumsum(d)[:rows]; full = p >= share * p.max(); r = 0
            while r < rows:
                if full[r]:
                    q = r
                    while q + 1 < rows and full[q + 1]: q += 1
                    out.append((-float(p[r:q + 1].max()), lo + r * step, lo + (q + 1) * step)); r = q
                r += 1
        D._oc[k] = [(x, y) for _, x, y in sorted(out)]
    return D._oc[k]


_PROFILE = ("NIFTY has no volume of its own: each minute counts with the contracts traded in this week's options near the money. The profile has the 50 rows the trader sets. The volume zone is marked by eye in "
            "the video, never as one line: here it is a stretch of rows with at least half the volume of the busiest row. The edges of the 70% value area count only where there is volume around them: such "
            "places are zones here anyway. A move counts from 0.3% and four candles on: the smallest one measured in the video is 0.31%, and the volume has to build up first. ")


def _back_in_zone(D, H, Q, first):
    """after one of the first trades: the price has run on and comes back into a busy zone of that move, where a candle is broken in the trade's direction -> (minute, side, the
    pullback's far end) or None"""
    m1, s, lv, z0, _ = first; f = _fast(H); x, y = (H.l, H.h) if s > 0 else (H.h, H.l)
    for i in H.today("09:49", "14:44"):
        if H.t0[i] <= m1: continue
        if s * (x[i] - lv) < 0: return None                                   # the marked low is broken: the move is over
        q = z0 + int(np.nanargmax(s * y[z0:i + 1]))                           # the move's far end so far
        if q == i or q - z0 < 3 or abs(y[q] - x[z0]) / x[z0] * 100 < Q["leg"] or f[i] == -s: continue
        for lo, hi in _busy(D, int(H.t0[z0]), int(H.m[q]), Q["rows"], Q["share"]):
            near, far = (hi, lo) if s > 0 else (lo, hi)
            if s * (x[i] - near) > 0 or s * (H.c[i] - far) < 0 or not (s * (x[z0 + 1:i] - near) > 0).any(): continue       # not in the zone, through it, or never away from it
            p = float(np.nanmin(H.l[q + 1:i + 1]) if s > 0 else np.nanmax(H.h[q + 1:i + 1])); m = _candle_break(D, H, i, s, p)
            if m is not None: return m, s, p
            break
    return None


@strat("R2-348-3", "Second trade: back in the busiest price zone of the move, volume profile", "buy",
       P=dict(maxn=1, t0="09:50", t1="14:45", lim=.65, leg=.3, rows=50, share=.5, rr_t=3.0),
       notes="The day's second trade on 5-minute NIFTY: it only comes after a first one, the first support after a fall of up to 0.65% or the higher low after a larger fall (that first trade is not taken here). "
             "Once the price has risen from there by at least 0.3%, a volume profile is drawn from that low to the top. When the price has left a zone with much volume and falls back into it, the first minute "
             "that closes above the high of a candle there buys the call; the stop is just under the pullback's low, the target three times the risk. The mirror after a first trade on the sell side buys the "
             "put. One trade a day, out at 15:15.",
       filled=_NO_OPTION + _PROFILE + "What 'strength' in the zone means is not said on the buy side: a candle that does not fall fast and is then broken by a 1-minute close, as the trader does on the sell side. For a put "
              "the price may also come up into a gap with little volume below the zone; that is not played apart. A target of 1:2 is accepted too: 1:3 is used. The pullback counts only while the first low holds. One "
              "trade a day follows from 'the second trade of the day'; the last entry at 14:45 is ours.")
def _(D, Q):
    H = P.hist(D, 5); hit = [z for z in (_back_in_zone(D, H, Q, x) for x in _first_trades(D, Q["lim"])) if z]
    return [I(D, s, m, P.stop_by(D, s, m, p, 5, 400), rr=Q["rr_t"], tag="back in the volume zone of the " + ("rise" if s > 0 else "fall")) for m, s, p in sorted(set(hit))]


@strat("R2-348-4", "Busiest price zone broken, tested from the other side, next candle broken", "buy",
       P=dict(maxn=1, t0="09:50", t1="14:45", leg=.3, rows=50, share=.5, last=12, tol=.0005, still=2.0, rr_t=3.0),
       notes="On 5-minute NIFTY a volume profile is drawn over the day's move so far, from its low to its high or the other way round, and its busiest zone is marked. When a candle closes below that zone, the "
             "price must test it within the next hour: a candle comes back up to the zone's lower edge, or three candles go sideways under it. The first minute that then closes below the low of the last candle "
             "buys the put, with the stop just above the highest price of that test and a target of three times the risk. The mirror, a close above the zone and a test from above, buys the call; a close back "
             "through the whole zone ends the setup. One trade a day, out at 15:15.",
       filled=_NO_OPTION + _PROFILE + "How long the test may take and how flat a sideways pause must be is not said: up to 12 candles, and three candles that together cover at most twice an average one; 'back at the zone' "
              "is within 0.05% of its edge. In one example the trader sells the first candle broken after the zone gave way, in the other the zone is tested again and the price pauses under it: a test is asked for here. "
              "The trader calls it the third trade of a day and still advises one or two at most: one is taken. Nothing is traded before 9:40 in the video; here the first entry can come at 9:50. The last entry at 14:45 "
              "is ours.")
def _(D, Q):
    H = P.hist(D, 5); a, f = H.off, _fast(H); out = []
    for j in H.today("09:44", "14:39"):
        if j - a < 4 or not np.isfinite(H.c[a:j]).any(): continue
        t, b = a + int(np.nanargmax(H.h[a:j])), a + int(np.nanargmin(H.l[a:j])); z, e = min(t, b), max(t, b)
        if e - z < 3 or (H.h[t] - H.l[b]) / H.l[b] * 100 < Q["leg"]: continue
        zs = _busy(D, int(H.t0[z]), int(H.m[e]), Q["rows"], Q["share"])
        if not zs: continue
        lo, hi = zs[0]; s = 1 if H.c[j] > hi >= H.c[j - 1] else -1 if H.c[j] < lo <= H.c[j - 1] else 0
        if not s: continue
        edge, back = (hi, lo) if s > 0 else (lo, hi); tested = False
        for i in range(j + 1, min(j + 1 + Q["last"], len(H.c))):
            if not np.isfinite(H.c[i]) or H.m[i] >= T("14:45") or s * (H.c[i] - back) < 0: break
            tested = tested or (H.l[i] <= edge * (1 + Q["tol"]) if s > 0 else H.h[i] >= edge * (1 - Q["tol"])) or \
                (i - j >= 3 and np.nanmax(H.h[i - 2:i + 1]) - np.nanmin(H.l[i - 2:i + 1]) <= Q["still"] * H.atr(i))
            if not tested or f[i] == -s: continue
            p = float(np.nanmin(H.l[j + 1:i + 1]) if s > 0 else np.nanmax(H.h[j + 1:i + 1])); m = _candle_break(D, H, i, s, p)
            if m is not None: out.append((m, s, p)); break
    return [I(D, s, m, P.stop_by(D, s, m, p, 5, 400), rr=Q["rr_t"], tag="volume zone broken and tested") for m, s, p in sorted(set(out))]
