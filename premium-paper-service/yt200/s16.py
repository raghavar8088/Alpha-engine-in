"""Coder 16: R1-201 R1-212 R1-216 R1-225 R1-230 R1-240 R1-262 (levels and zones the traders draw by eye, made mechanical; all option buying)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, NAN, legs_intent, opt_intent, opt_vwap, pivots, touch_after


def _order(out): return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-201
@strat("R1-201", "Rejection candles at gap, Fibonacci and pivot levels, 200 EMA side", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", nd=5, rr_t=2.0),
       notes="5-minute NIFTY with the 200 EMA and a few lines: the middle of the opening gap, yesterday's high and low, pivots S1 and R1, and the 0% and 23.6% "
             "Fibonacci lines of the last five sessions. A yellow candle (a rise turned back at one of the lines) buys the ATM put, a pink candle (a fall "
             "turned back) the ATM call. Under the 200 EMA a call is only bought once NIFTY stands above the gap line, yesterday's low and the 23.6% line; "
             "on a gap-down day the first candle that closes above all three buys the call too. Above the 200 EMA everything is mirrored. Up to three "
             "trades a day, so a missed or finished trade is followed by the next coloured candle.",
       filled="The trader's own gap calculation and the candle colours are not explained: the middle of the gap stands in for the first (gaps above 0.15%), a "
              "candle that comes to a line from its near side and closes back from it (red or green, or with a long wick) for the second. Which move the Fibonacci lines belong to "
              "is not said: the last five sessions, 0% at the low under the 200 EMA and at the high above it. No stop or target is given: just beyond the "
              "candle, 10 to 40 NIFTY points, and 2 x the risk. Chart (5 minutes), strike (ATM, this week) and hours (9:20 to 14:45) are ours. The 20 EMA, VWAP "
              "and the 'range line' are on the chart without a rule and are left out, as is the remark on Sensex expiry afternoons.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 200); g = P.gap_kind(D); dd = D.daily_series(Q["nd"]); hh, ll = float(dd[:, 1].max()), float(dd[:, 2].min()); r = .236 * (hh - ll); pv = pivots(D)
    mid = (D.open + D.PC) / 2 if g else NAN; fib = {-1: (ll, ll + r), 1: (hh, hh - r)}; out = []; seen = False
    far = {1: max(x for x in (mid if g < 0 else NAN, D.PL, fib[-1][1]) if x == x), -1: min(x for x in (mid if g > 0 else NAN, D.PH, fib[1][1]) if x == x)}      # what must be broken first
    for i in H.today("09:20", "14:45"):
        if not np.isfinite(e[i]): continue
        m = int(H.m[i]); c = float(H.c[i]); t = 1 if c > e[i] else -1; L = [x for x in (mid, D.PH, D.PL, pv["S1"], pv["R1"], *fib[t]) if x == x]
        for s in (1, -1):
            ext = H.l[i] if s > 0 else H.h[i]; tag = None
            if s == -g and not seen and s * (c - far[s]) > 0 >= s * (H.c[i - 1] - far[s]): seen = True; tag = "gap line, yesterday's level and 23.6% broken"
            elif (s == t or s * (c - far[s]) > 0) and any(s * (H.o[i] - x) >= 0 and P.rejection(H, i, x, s) for x in L): tag = "pink candle at a line" if s > 0 else "yellow candle at a line"
            if tag: out.append(I(D, s, m, P.stop_by(D, s, m, ext), rr=Q["rr_t"], tag=tag)); break
    return out


# ------------------------------------------------------------------------------------------------------ R1-212
def _open_zones(D, need=100.0):
    """yesterday's opening zone after a gap: {-1: (open, high of its first 15 minutes)} when NIFTY fell `need` points from there before passing it again, {1: (low, open)} for a rise"""
    X = D.prev_minutes(1); f = np.flatnonzero(np.isfinite(X[:, 0])); pc = D.daily(2)[3]; out = {}
    if len(f) < 60 or not abs(X[f[0], 0] - pc) > .0015 * pc: return out
    o = float(X[f[0], 0]); a = f[0] + 15; first = lambda w: int(np.flatnonzero(w)[0]) if w.any() else 10 ** 6
    with np.errstate(invalid="ignore"):
        hi, lo = float(np.nanmax(X[f[0]:a, 1])), float(np.nanmin(X[f[0]:a, 2])); h, l = X[f[0]:, 1], X[f[0]:, 2]
        if first(l <= hi - need) < first(np.where(np.arange(len(h)) >= 15, h, NAN) > hi): out[-1] = (o, hi)
        if first(h >= lo + need) < first(np.where(np.arange(len(l)) >= 15, l, NAN) < lo): out[1] = (lo, o)
    return out


@strat("R1-212", "Zone rejection on NIFTY, small-stop entry at a gap in the option chart", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", px=(125.0, 100.0, 250.0), least=8.0, most=16.0, back=3),
       notes="Before the open the selling zones are marked: where yesterday opened after a gap and fell at least 100 points, yesterday's high, and the next turning "
             "high beyond it. When NIFTY goes into a zone and a 5-minute candle is thrown back out of it red, the put of Rs 100 to 150 is looked at: its own price must "
             "have come back to an earlier gap in its chart and be bought there. Then the put is bought near its low, with the stop just under that low, at most Rs 16 away. "
             "Limit orders wait at two earlier selling points of the put: half leaves at the first, half at the second. The mirror (yesterday's low, a "
             "rising open) buys the call.",
       filled="Only the put trade is shown; the call side is the mirror. The zones were drawn by eye: the opening zone (after a gap above 0.15%) runs from yesterday's opening price to "
              "the high of its first 15 minutes, and yesterday's range must be over 100 points. Chart: 5 minutes for both. 'Gap in the option chart' is a gap between "
              "three 5-minute candles of yesterday or today, at least Re 1 wide, an overnight gap included; no gap, no trade (the trader wants two "
              "confirmations). The stop is Rs 2 under the option's low of the last three candles, 8 to 16 rupees away. Selling points are turning highs of the option's chart at least one risk apart; where there is none, 2 and 6 times the risk (the "
              "trader speaks of 1:6). If no option costs Rs 100 to 150, up to Rs 250 is allowed, as said. This week's expiry; two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); F = P.hist(D, 15); y = D.daily(1); z = _open_zones(D); out = []; Z = {}
    for s in (1, -1):
        edge = y[1] if s < 0 else y[2]; Z[s] = [z[s]] if s in z else []
        if y[1] - y[2] >= 100:
            Z[s].append((edge, edge)); w = [p for a, p, q, kn in P.swings(F, 3) if q == -s and kn < F.off and s * (edge - p) > 5]
            if w: Z[s].append((max(w),) * 2 if s > 0 else (min(w),) * 2)
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            if not any(P.rejection(H, i, hi if s > 0 else lo, s) for lo, hi in Z[s]): continue
            m = int(H.m[i]); K = D.by_premium(s, m, *Q["px"][:1], 0, *Q["px"][1:]); O = P.opt_chart(D, s, K, 0, 5) if K else None
            if O is None: continue
            j = P.at(O, m); a = j - Q["back"] + 1
            if a < 3 or not np.isfinite(O.c[j]) or not O.c[j] > O.o[j]: continue
            low, c = float(np.nanmin(O.l[a:j + 1])), float(O.c[j])
            if not any(g < a and gh - gl >= 1 and low <= gh and c > gl for gl, gh, g in P.gaps(O, j, 1, 150)): continue
            r = min(max(c - low + 2, Q["least"]), Q["most"]); L = sorted(p for _, p in P.last_swings(O, j, 1, 40) if p >= c + r); t1 = L[0] if L else c + 2 * r
            t2 = next((p for p in L if p >= t1 + r), max(c + 6 * r, t1 + r)); out.append(opt_intent(s, m, K, 0, c - r, t1, ptgt2=t2, tag="zone rejected, option back at its gap")); break
    return out


# ------------------------------------------------------------------------------------------------------ R1-216
def _next3(D, s, m, far):
    """the next three levels at or beyond `far` in direction s, as drawn before the day (50 points further where fewer are known)"""
    L = sorted((x for x in P.sr(D, m, own=False) if s * (x - far) >= 0), key=lambda x: s * x)[:3]
    while len(L) < 3: L.append((L[-1] if L else far) + s * 50)
    return L


def _thirds(D, Q, pos, m):
    """one of the three lots leaves at the first level, one at the second (they stand in the tag); the third one's target is in the order itself"""
    L = [float(x) for x in pos.tag.split("targets ")[1].split(" / ")]; x = D.H[m] if pos.s > 0 else D.L[m]
    return [("close", k, f"NIFTY target {k + 1}") for k in (0, 1) if pos.legs[k]["open"] and pos.s * (x - L[k]) >= 0] or None


@strat("R1-216", "Expiry day: break of the zone NIFTY held yesterday, three level targets", "buy",
       P=dict(days="exp_only", maxn=2, t0="09:20", t1="14:45", big=60.0), manage=_thirds,
       notes="Expiry days only. The zone is the range NIFTY held yesterday from 11:00 to the close. If NIFTY opens inside it, the ATM call is bought as soon as the price goes "
             "above its top. After an opening above the zone the first 15-minute candle must close above it; after a gap up of 60 points or more NIFTY has to hold there for "
             "half an hour first. After a gap down below the zone a green first 15-minute candle buys the call with the stop at that candle's low. Three lots: one leaves at each "
             "of the next three levels above. The mirror at the bottom of the zone buys the put.",
       filled="The levels (18180, 18222, 18266, 18322) belong to that day: the break level is the edge of yesterday's zone, the targets are the next three support or resistance "
              "levels at least one risk away (yesterday's high, low and close, 15-minute turning points, round hundreds). Except after a gap down no stop is given: the extreme of "
              "the last 15 minutes, 10 to 40 NIFTY points. The put side is only hinted at: it is the mirror of the zone break; the gap-down candle has no mirror. The "
              "title says hero-zero, but no strike is named: ATM of the day's expiry. Yesterday's trend line and the call writing at 18200 are the trader's reasons, not "
              "conditions, and are left out, like the remark that half an hour above the first target promises a strong move. One lot at each target, the hours and two trades a day are ours.")
def _(D, Q):
    X = D.prev_minutes(1)[T("11:00"):]; out = []; H = P.hist(D, 15, 1); a = H.off; C = H.c[a:]; ok = np.isfinite(C)
    if not np.isfinite(X[:, 3]).any() or not np.isfinite(D.open): return []
    hi, lo = float(np.nanmax(X[:, 1])), float(np.nanmin(X[:, 2])); wait = 2 if abs(D.open - D.PC) >= Q["big"] else 1; end = T("14:45")
    def buy(s, m, stop, tag):
        K = D.atm(m); c = float(D.Cf[m]); L = [round(x) for x in _next3(D, s, m, c + s * abs(c - stop))]
        out.append(legs_intent(m, [(s, K, 1)] * 3, dir=s, ref=c, istop=stop, itgt=float(L[2]), tag=f"{tag}, targets " + " / ".join(f"{x:.0f}" for x in L)))
    def near(s, m): w = slice(max(m - 14, 0), m + 1); return P.stop_by(D, s, m, float(np.nanmin(D.L[w]) if s > 0 else np.nanmax(D.H[w])))
    for s, lv in ((1, hi), (-1, lo)):
        if s * (D.open - lv) <= 0:                                            # opened on the near side of this edge: the break itself
            m = touch_after(D, lv, s, T("09:19"), end)
            if m is not None: buy(s, m, near(s, m), "zone left")
        else:                                                                 # opened beyond it: one candle, or half an hour, must stay there
            j = next((j for j in range(wait - 1, len(C)) if ok[j - wait + 1:j + 1].all() and (s * (C[j - wait + 1:j + 1] - lv) > 0).all()), None)
            if j is not None and H.m[a + j] <= end: m = int(H.m[a + j]); buy(s, m, near(s, m), "held beyond the zone")
    if D.open < lo and len(C) and ok[0] and C[0] > H.o[a]: buy(1, int(H.m[a]), P.stop_by(D, 1, int(H.m[a]), float(H.l[a]), least=5, most=500), "green candle after the gap down")
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R1-225
def _tighter(D, Q, pos, m):
    """the 15-point stop of the entry is drawn in to 10 points after the first minutes"""
    return "10-point stop" if m - pos.m0 >= Q["soft"] and pos.price(0, m) <= pos.legs[0]["in"] - 10 else None


@strat("R1-225", "Put at the 50% pullback of a big morning fall, round level and VWAP", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", move=150.0, near=15.0, tol=.05, soft=3), manage=_tighter,
       notes="NIFTY has fallen at least 150 points in one go before 11:30. The pullback is measured from the day's high to its low: when the price first touches the 50% "
             "line, the ATM put is bought at once; if that one lacks its confirmations, the 70% line is the second chance. Before 11:30 two confirmations are needed: "
             "a round 50 level within 15 points of the line, and the put's price at its own VWAP; after 11:30 one of them is enough. Stop 15 points of premium just after "
             "the entry, then 10; target 25 points; nothing in between. One trade a day. The mirror after a big morning rise buys the call. A move of 150 points "
             "before 11:30 does not come every day.",
       filled="Only the put side is shown: the call is the mirror. The size of the fall is the smallest of the three the trader names (150, 184 and 250 points). The trader's indicator "
              "level on the premium is hidden (free only with a broker account): the option's VWAP, which stood at the same price, is used alone, within 5%. The stop is "
              "drawn in to 10 points after three minutes, the time is ours. Target 25 as 'every time', not the 30 set that day; the same stop and target on NIFTY's chart (above the round level, 50 points) are not used. ATM strike of this week. The size (two lots before "
              "11:30, three after) is left out: one lot is traded. Moving the stop to cost at the first target is not used, as in the trader's challenge.")
def _(D, Q):
    out = []; a, b, noon = T("09:20"), T("14:45"), T("11:30")
    for s in (-1, 1):                                                         # -1: a fall, the put on the way back; +1 the same upside down
        U, L = (D.H, D.L) if s < 0 else (-D.L, -D.H); top, bot, start, t = -np.inf, np.inf, NAN, 0; used = set()
        for m in range(b + 1):
            if not np.isfinite(L[m]): continue
            if L[m] < bot: bot, t, start = float(L[m]), m, max(top, float(U[m])); used = set()
            elif start - bot >= Q["move"] and t <= noon and m >= a:
                for f in (.5, .7):
                    y = bot + f * (start - bot)
                    if f in used or U[m] < y: continue
                    used.add(f); lv = -s * y; K = D.atm(m); o = D.opt(s, K, 0)
                    if o is None: continue
                    p, v = float(o["cf"][m]), float(opt_vwap(o)[m]); n = (abs(lv - round(lv / 50) * 50) <= Q["near"]) + bool(abs(p - v) <= Q["tol"] * p)
                    if n >= (2 if m < noon else 1): out.append(I(D, s, m, pstop_pts=15.0, ptgt_pts=25.0, tag=f"{100 * f:.0f}% pullback of {start - bot:.0f} points"))
            top = max(top, float(U[m]))
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R1-230
@strat("R1-230", "Expiry scalp: level break, option above Rs 40 covers its red candle", "buy",
       P=dict(strike="sig", days="exp_only", maxn=3, t0="09:20", t1="14:45", px=(40.0, 50.0), tp=10.0, back=5),
       notes="Expiry days only, a scalp on 3-minute candles. NIFTY has just closed through a support (put) or a resistance (call). The option on that side that stands just "
             "above Rs 40 is bought when one of its candles closes above the high of its last red candle and so covers it. Stop under that red candle, 4 to 5 points, target 10 "
             "points. Up to three trades a day; most last only a few minutes, like the one in the video.",
       filled="How the trader picks the levels is not said: yesterday's high, low and close, 15-minute turning points, today's first 15 minutes and round hundreds, broken within "
              "the last three candles. The chart is not named: 3 minutes. The strike shown is a put 50 points out of the money at about Rs 40: the option is chosen by that "
              "price, Rs 40 to 50, whatever its strike. The red candle may be up to five candles old; when it reaches lower than 5 points, the stop stays at 5. Selling half at 5 points is meant for very large quantities only and is left "
              "out, as are the 26% of the example (10 points of Rs 40). Hours and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 3); out = []; cl = H.c
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); L = P.sr(D, m)
        for s in (1, -1):
            if not any(s * (cl[i] - x) > 0 and any(s * (cl[j - 1] - x) <= 0 < s * (cl[j] - x) for j in (i, i - 1, i - 2)) for x in L): continue
            K = D.by_premium(s, m, Q["px"][0], 0, *Q["px"]); O = P.opt_chart(D, s, K, 0, 3) if K else None
            if O is None: continue
            j = P.at(O, m); r = next((q for q in range(j - 1, max(j - 1 - Q["back"], 0), -1) if P.red(O, q)), None)
            if r is None or not P.green(O, j) or not O.c[j] > O.h[r] or np.nanmax(O.c[r:j]) > O.h[r]: continue
            out.append(opt_intent(s, m, K, 0, pstop_pts=float(min(max(O.c[j] - O.l[r] + .5, 4.0), 5.0)), ptgt_pts=Q["tp"], tag="level broken, red candle covered"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-240
@strat("R1-240", "Three-drive reversal with Fibonacci, one strike out of the money", "buy",
       P=dict(strike="otm1", maxn=2, t0="09:20", t1="14:45", ext=(1.13, 1.75), size=15.0),
       notes="5-minute NIFTY. Three drives down: each new low goes about 1.272 times (up to 1.618) the pullback before it. The Fibonacci tool lies on the last pullback. Once the third "
             "drive has ended there, a candle that closes back above the tool's 0.5 line, or above an inside bar at the low, buys the call one strike out of the money. "
             "The stop is just under the third low, the target is the 2.618 line; from the 1.618 line on, an inside bar that breaks down books the profit earlier. "
             "Three drives up are the mirror and buy the put.",
       filled="The captions are barely readable, and this is what can be made out: three drives, 1.272, the 0.5 line that shows the change, the inside bar, a very small risk, the "
              "2.618 target and out-of-the-money options. How to measure is ours: turning points of 5-minute candles, each drive 1.13 to 1.75 times the pullback, the pullback at least 15 "
              "points. Stop 10 to 40 NIFTY points, one strike out, this week's expiry, hours and two trades a day are ours too. The talk about intrinsic value and "
              "'undervalued' options could not be followed and is left out. The index is not named; the 18600 level spoken of is NIFTY's.")
def _(D, Q):
    H = P.hist(D, 5, 3); out = []; used = set(); lo_, hi_ = Q["ext"]
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            A, V = P.last_swings(H, i, s, 6), P.last_swings(H, i, -s, 6)      # for drives down: highs and lows, newest first
            if not A: continue
            h2 = A[0]; l2 = next((x for x in V if x[0] < h2[0]), None); h1 = next((x for x in A if l2 and x[0] < l2[0]), None); l1 = next((x for x in V if h1 and x[0] < h1[0]), None)
            if l1 is None or (s, h2[0]) in used: continue
            w = H.l[h2[0] + 1:i + 1] if s > 0 else H.h[h2[0] + 1:i + 1]; l3 = float(np.nanmin(w) if s > 0 else np.nanmax(w)); q = h2[0] + 1 + int(np.nanargmin(s * w)); leg = s * (h2[1] - l2[1])
            a, b = s * (h1[1] - l1[1]), s * (h1[1] - l2[1])
            if not (leg >= Q["size"] and a > 0 and s * (h1[1] - h2[1]) > 0 and lo_ <= b / a <= hi_ and lo_ <= s * (h2[1] - l3) / leg <= hi_): continue
            half = l2[1] + s * leg / 2; c = float(H.c[i]); up = s * (c - half) > 0 and s * (np.nanmax(s * H.c[q:i]) * s - half) <= 0 if i > q else False
            bar = i - 1 > q - 1 and i >= 2 and P.inside(H, i - 1) and s * (c - (H.h[i - 2] if s > 0 else H.l[i - 2])) > 0
            if not (up or bar) or i == q: continue
            m = int(H.m[i]); tgt = l2[1] + s * 2.618 * leg; z = l2[1] + s * 1.618 * leg
            if s * (tgt - c) < 10: continue
            ex = np.zeros(375, bool); far = False
            for k in range(i + 1, len(H.c)):
                if not np.isfinite(H.c[k]): break
                far = far or s * ((H.h[k] if s > 0 else H.l[k]) - z) >= 0
                if far and P.inside(H, k - 1) and s * (H.c[k] - (H.l[k - 1] if s > 0 else H.h[k - 1])) < 0: ex[H.m[k]] = True
            used.add((s, h2[0])); out.append(I(D, s, m, P.stop_by(D, s, m, l3), tgt=float(tgt), sig=ex, tag="third drive over, " + ("0.5 line" if up else "inside bar broken")))
    return out


# ------------------------------------------------------------------------------------------------------ R1-262
def _year_lines(D):
    """turning highs and lows of the daily chart since the start of the year (at least 60 sessions), two days on each side"""
    n = max(sum(d[:4] == D.d[:4] for d in D.IX.dates[max(D.ix - 260, 0):D.ix]), 60); x = D.daily_series(n); h, l = x[:, 1], x[:, 2]
    return [float(h[q]) for q in range(2, len(x) - 2) if h[q] >= h[q - 2:q + 3].max()] + [float(l[q]) for q in range(2, len(x) - 2) if l[q] <= l[q - 2:q + 3].min()]


def _merge(L, tol=.0006):
    out = []
    for x in sorted(L):
        if out and x - out[-1][-1] <= tol * x: out[-1].append(x)
        else: out.append([x])
    return [sum(g) / len(g) for g in out]


@strat("R1-262", "Flat open, deep in-the-money option at drawn support or resistance", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", flat=.15, deep=300),
       notes="The evening before, lines are drawn where NIFTY turned: on the daily chart since the start of the year and on the 15-minute chart of the last days; a broken "
             "support counts as resistance and the other way round. If NIFTY opens flat, a 15-minute candle that reaches a line from below and closes back under it buys a put deep in "
             "the money. The stop is small, just above the line; the target is the next line below. The mirror at a support buys the call. No trade on days with an "
             "opening gap.",
       filled="No trigger is given for the entry: the closed 15-minute candle at the line is ours, and the touch may come at any time of the day. Flat means a gap of at most 0.15%; the "
              "candle may open up to 10 points past the line. The "
              "call side is not spelled out: it is the mirror. The stop is 1 point beyond the line, but 10 to 40 NIFTY points away; the next line must be at least one risk away, "
              "without one it is 2 x the risk. Deep in the money: 300 points, or the deepest recorded strike under that; the option explained in the video has about 430 "
              "points of own value, but the recorder reaches only 500 points and a good trade would leave it. Open interest, PCR and CPR are named as further tools without a rule for this trade "
              "and are left out. Two trades a day are ours.")
def _(D, Q):
    if not abs(D.gap) <= Q["flat"]: return []
    H = P.hist(D, 15); Y = _year_lines(D); out = []
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); c = float(D.Cf[m]); L = _merge([x for x in Y if abs(x - c) < 800] + P.sr(D, m, rounds=False, own=False))
        for s in (1, -1):
            hit = [x for x in L if s * (H.o[i] - x) >= -10 and P.rejection(H, i, x, s)]
            if not hit: continue
            lv = max(hit) if s < 0 else min(hit); st = P.stop_by(D, s, m, lv); r = abs(c - st); nx = [x for x in L if s * (x - c) >= r]; K = D.atm(m) - s * Q["deep"]
            while abs(K - D.atm(m)) > 50 and not D.quoted(s, K, m): K += s * 50
            out.append(I(D, s, m, st, tgt=(min(nx) if s > 0 else max(nx)) if nx else c + s * 2 * r, K=K, e=0, tag=f"turned back at the line {lv:.0f}")); break
    return out
