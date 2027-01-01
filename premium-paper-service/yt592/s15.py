"""Batch C: 60 rows built on paid or hidden tools, moving averages and VWAP, completed (26 Dec 2026)."""
import math

import numpy as np
from yt592 import eng as E, pats as P
from yt592.kit import (strat, T, I, opt_intent, legs_intent, buy_stop_intent, sig_from, touch_after, candle, pivots, vwap_arr, opt_vwap, daily_ind, NAN)


# ------------------------------------------------------------------------------------------------------ helpers of this file
def _by_time(out): return sorted(out, key=lambda x: x["m"])


def _hit(x, lv, s, a, b):
    """first minute a .. b at which the minute series x (highs for s 1, lows for s -1) goes beyond lv, or None"""
    a = max(int(a), 0); w = x[a:min(int(b), 374) + 1]
    with np.errstate(invalid="ignore"): f = np.flatnonzero(w > lv if s > 0 else w < lv)
    return a + int(f[0]) if len(f) else None


def _atms(D, t0, t1):
    """the strikes that were at the money at some minute between two times"""
    c = D.Cf[T(t0):T(t1) + 1]; c = c[np.isfinite(c)]; return [int(x) * 50 for x in np.unique(np.floor(c / 50 + .5))]


def _when(D, K, t0="09:20", t1="14:45"):
    """the minutes between two times at which strike K was at the money"""
    if "c15atm" not in D._oc: D._oc["c15atm"] = np.floor(np.nan_to_num(D.Cf) / 50 + .5) * 50
    a = T(t0); return [int(x) for x in a + np.flatnonzero(D._oc["c15atm"][a:T(t1) + 1] == K)]


def _gann(px, deg, s):
    """the price `deg` degrees above (s 1) or below (s -1) px on the Square of Nine"""
    return (math.sqrt(px) + s * deg / 180.0) ** 2


def _next(D, s, m, st, k=1.0, L=None):
    """the next support or resistance in the trade's direction at least k x the risk away; twice the risk if there is none"""
    c = float(D.Cf[m]); r = abs(c - st); t = P.around(P.sr(D, m) if L is None else L, c, k * r)[0 if s > 0 else 1]
    return t if t == t else c + s * 2 * r


def _oi(D):
    """open contracts of this week's strikes at the end of each minute: (strikes, calls [strikes, 375], puts)"""
    if "c15oi" not in D._oc:
        ks = D.strikes(); X = {s: np.full((len(ks), 375), np.nan) for s in (1, -1)}
        for s in (1, -1):
            for j, K in enumerate(ks):
                a = D.tape.q.get((D.near, float(K), "C" if s > 0 else "P"))
                if a is not None: X[s][j] = a[1:376, 3]
            if D.cut is not None: X[s][:, D.cut + 1:] = np.nan
            at = np.maximum.accumulate(np.where(np.isfinite(X[s]), np.arange(375), 0), axis=1); X[s] = np.take_along_axis(X[s], at, 1)
        D._oc["c15oi"] = (np.array(ks), X[1], X[-1])
    return D._oc["c15oi"]


def _flow(D, m, back=None, width=3):
    """contracts added since the open (or in the last `back` minutes) at the money +- width strikes -> (calls, puts): P.oi_flow, only faster"""
    ks, C, U = _oi(D); w = abs(ks - D.atm(m)) <= 50 * width; r = []
    for X in (C[w], U[w]):
        if back is None: ok = np.isfinite(X); base = np.where(ok.any(1), X[np.arange(len(X)), np.argmax(ok, 1)], np.nan)
        else: base = X[:, max(m - back, 0)]
        r.append(float(np.nansum(X[:, m] - base)))
    return r[0], r[1]


def _pcr(D, m, width=10):
    """open puts per open call at the money +- width strikes"""
    ks, C, U = _oi(D); w = abs(ks - D.atm(m)) <= 50 * width; c, p = np.nansum(C[w, m]), np.nansum(U[w, m]); return float(p / c) if c > 0 else NAN


def _new_pcr(D, m, width=3):
    """puts added per call added since the open (99 when only puts grew, 0 when only calls grew); NaN when neither did"""
    c, p = _flow(D, m, None, width); return NAN if c <= 0 and p <= 0 else 99.0 if c <= 0 else max(p, 0.0) / c


def _ready(H, e, hi, lo, wait, tol=.0004):
    """The 21 EMA script as the trader's later video shows it: a candle closes across the average (the arrow), a later one comes back to it and closes
    on the new side again (READY), and within `wait` candles the price passes that candle's end. hi, lo: minute highs and lows of the same chart ->
    [(minute, side, the end that was passed, the candle's other end)], one entry an arrow"""
    out = []; side = 0; armed = False; pend = None
    for i in range(1, len(H.c)):
        if pend is not None and i >= H.off:
            q = _hit(hi if side > 0 else lo, pend[0], side, H.t0[i], H.m[i])
            if q is not None: out.append((q, side, pend[0], pend[1])); pend, armed = None, False
            elif i >= pend[2]: pend = None
        c, v = H.c[i], e[i]
        if not (np.isfinite(c) and np.isfinite(v)): continue
        z = 1 if c > v else -1 if c < v else side
        if z != side: side, armed, pend = z, True, None; continue
        if armed and i >= H.off and (H.l[i] <= v * (1 + tol) if side > 0 else H.h[i] >= v * (1 - tol)):
            pend = (float(H.h[i]), float(H.l[i]), i + wait) if side > 0 else (float(H.l[i]), float(H.h[i]), i + wait)
    return out


# ------------------------------------------------------------------------------------------------------ part 1
@strat("V34-1", "21 EMA breakout script on NIFTY (HOLD with Priyank)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", wait=3, goal=1.5),
       notes="5-minute NIFTY. A candle closes across the 21 EMA, a later candle comes back to the average and closes on the new side again, and within the "
             "next three candles the price passes that candle's high: the ATM call is bought. The mirror under the average buys the put. Stop just beyond "
             "the retest candle (10 to 40 NIFTY points); everything is booked at 1.5 times the risk. One entry for each cross.",
       filled="The script is hidden. Its steps are taken from the same trader's later video (V433), where the labels of the indicator can be read: cross, "
              "retest, break. The stop it draws was not spoken: the other end of the retest candle is used. Ours are the chart (5 minutes; the trader rules "
              "out 15), the three candles allowed for the break, the ATM strike, the hours and two trades a day. The second look at the call's own chart, "
              "which the trader calls optional, is not used.")
def _(D, Q):
    H = P.hist(D, 5)
    return [I(D, s, q, P.stop_by(D, s, q, far), rr=Q["goal"], tag="21 EMA retest broken") for q, s, trig, far in _ready(H, H.ind("ema", 21), D.H, D.L, Q["wait"])]


@strat("V34-2", "21 EMA script on the option chart, to sell (HOLD with Priyank)", "sell",
       P=dict(maxn=2, t0="09:20", t1="14:45", wait=3, goal=1.5, least=3.0),
       notes="The 21 EMA script on the 5-minute chart of the option that is at the money, call and put, and only its sell signals. The premium closes under "
             "its 21 EMA, a later candle comes back up to the average and closes under it again, and within three candles the premium falls below that "
             "candle's low: that option is sold. Bought back above that candle's high (at least 3 points away) or at a profit of 1.5 times that risk.",
       filled="The script is hidden; its steps come from the same trader's later video (V433). Stop, strike and expiry were not spoken: the other end of "
              "the signal candle and the ATM option of this week. The bought hedge (credit spread) is only mentioned as a way to save margin, so the option "
              "is sold alone. Hours and two trades a day are ours.")
def _(D, Q):
    out = []
    for cp in (1, -1):
        for K in _atms(D, "09:20", "14:45"):
            C = P.opt_chart(D, cp, K, 0, 5)
            if C is None: continue
            o = D.opt(cp, K, 0)
            for q, s, trig, far in _ready(C, C.ind("ema", 21), o["h"], o["l"], Q["wait"], .01):
                if s < 0 and K == D.atm(q):
                    r = max(far - trig, Q["least"]); out.append(legs_intent(q, [(cp, K, -1, 0)], dir=-cp, lstops=[round(trig + r, 2)], ltgt_pts=[Q["goal"] * r], tag="sell signal on the premium"))
    return _by_time(out)


def _v59(D, Q, pos, m):
    return "5 points down at the close of a minute" if pos.price(0, m) <= pos.legs[0]["in"] - Q["sl"] else None


@strat("V59", "Sniper Nifty robot on Algo Rooms (Theta Gainers)", "buy",
       P=dict(maxn=8, t0="09:20", t1="12:44", tx="12:45", big=1.5, push=.5, sl=5.0, tp=20.0), manage=_v59,
       notes="1-minute NIFTY, 9:20 to 12:45. A strong candle (body 60% of its range, range 1.5 times the average) closes beyond the three candles before it, "
             "and in the same minute the ATM option gains at least half of NIFTY's move: buy the call at that close, the mirror buys the put. Target 20 "
             "points of premium. The stop of 5 points counts only at the close of a minute, as taught, so a short spike does not take the trade out. At "
             "most eight tries a day.",
       filled="The template is paid and hidden. Its 'momentum candle' and 'delta push' are built from what they are said to do: a strong candle that follows "
              "through, and the option moving with at least its own delta. Of the target of 20 to 25 points the lower number is used. The trader allows four or "
              "five tries on each side; here it is eight in all. The ATM strike stands in for the template's own choice by delta.")
def _(D, Q):
    H = P.hist(D, 1, 2); out = []
    for i in H.today("09:20", "12:44"):
        s = P.strong(H, i, .6, Q["big"]); m = int(H.m[i])
        if not s or not (H.c[i] > np.nanmax(H.h[i - 3:i]) if s > 0 else H.c[i] < np.nanmin(H.l[i - 3:i])): continue
        o = D.opt(s, D.atm(m), 0)
        if o is not None and o["cf"][m] - o["cf"][m - 1] >= Q["push"] * abs(D.Cf[m] - D.Cf[m - 1]) > 0: out.append(I(D, s, m, ptgt_pts=Q["tp"], tag="momentum candle with delta push"))
    return out


def _v69(D, Q, pos, m):
    g, x = pos.legs[0], pos.x; p = pos.price(0, m)
    if p >= 2 * g["in"] - g["stop"]: x["be"] = 1                                  # 1:1 reached
    if not x.get("be"): return None
    if p <= g["in"]: return "back at cost"
    H = P.hist(D, 5); i = P.at(H, m); return "5-minute close across the 9 EMA" if H.m[i] == m and pos.s * (H.c[i] - H.ind("ema", 9)[i]) < 0 else None


@strat("V69", "9 EMA pullback with the index agreeing (The Chartistt)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", deg=45, fib=.6, wide=25.0), manage=_v69,
       notes="The last 5-minute NIFTY candle must have closed beyond the 45-degree line, beyond the 9 EMA, outside the day's first 5-minute candle and in the "
             "outer 40% of the day's range. When NIFTY then comes back to its 9 EMA, the first 1-minute candle of the ATM option that closes green back above "
             "the option's own 9 EMA is bought. Stop under the low of that pullback on the option; no trade if it is more than 25 points away. At 1:1 the "
             "stop goes to cost, then the trade runs until a 5-minute candle closes back across the 9 EMA. After a stop the next pullback is taken.",
       filled="The 45-degree line is the trader's own indicator and is not explained. The open tool with the same degrees is the Square of Nine: 45 degrees is "
              "about 80 NIFTY points, counted here from the close of the first 5-minute candle, up for calls and down for puts. Fibonacci 0.6 is stated for "
              "puts; calls mirror it. Taught mostly on Sensex options, played on NIFTY's. The very small positions taken without full agreement, and the "
              "'mathematical levels' whose method is not taught, are left out.")
def _(D, Q):
    B = D.bars(5)
    if not np.isfinite(B.c[0]): return []
    H = P.hist(D, 5); e = H.ind("ema", 9); base = float(B.c[0]); out = []; line = {s: _gann(base, Q["deg"], s) for s in (1, -1)}
    for m in range(T("09:21"), T("14:45") + 1):
        i = P.at(H, m)
        if i < H.off or not np.isfinite(D.C[m]) or not np.isfinite(e[i]): continue
        c = H.c[i]; s = 1 if c > e[i] else -1; lv = max(line[1], B.h[0]) if s > 0 else min(line[-1], B.l[0])
        if s * (c - lv) <= 0 or s * (D.C[m] - lv) <= 0: continue
        w = slice(max(m - 4, 0), m + 1)
        if not (np.nanmin(D.L[w]) <= e[i] * 1.0003 if s > 0 else np.nanmax(D.H[w]) >= e[i] * .9997): continue
        hi, lo = P.so_far(D, m)
        if not s * (D.C[m] - (lo + Q["fib"] * (hi - lo) if s > 0 else hi - Q["fib"] * (hi - lo))) > 0: continue
        K = D.atm(m); C = P.opt_chart(D, s, K, 0, 1)
        if C is None: continue
        j = C.off + m; v = C.ind("ema", 9)
        if not (np.isfinite(v[j]) and C.c[j] > v[j] and C.c[j - 1] <= v[j - 1] and C.c[j] > C.o[j]): continue
        r = max(C.c[j] - np.nanmin(C.l[j - 4:j + 1]) + .5, 3.0)
        if r <= Q["wide"]: out.append(opt_intent(s, m, K, 0, stop=float(C.c[j] - r), tag="pullback to the 9 EMA"))
    return out


def _v91(D, Q, pos, m):
    g = pos.legs; p, a = pos.price(0, m), g[0]["in"]
    if not g[0]["open"] or g[0].get("why"): return "with the first lots"
    if not pos.x.get("add") and p >= a + Q["add"]: pos.x["add"] = 1; return [("open", pos.s, g[0]["K"], 1, 0, 1)]
    return "given up at cost" if not pos.x.get("add") and m - pos.m0 > Q["wait"] and a <= p <= a + 2 else None


@strat("V91", "1-minute momentum scalps near the 20 MA (Pivot Call)", "buy",
       P=dict(maxn=10, t0="09:16", t1="12:10", tx="12:14", huge=2.0, tp=10.0, add=5.0, wait=10), manage=_v91,
       notes="1-minute NIFTY from the open to 12:14, the price above a rising 20-period average on the 1-minute and the 5-minute chart. A candle that dips to "
             "the average and closes green above it, or one that closes above a marked level (the last swing high or the high of the day's fifth candle), "
             "buys two lots of the ATM call; the mirror buys the put. Out at 10 points of premium or at the next marked level, stop beyond the candle and the "
             "average. One more lot is added at +5 points; a trade that goes nowhere for ten minutes is given up at cost. Very large candles are skipped.",
       filled="No entry candle, stop or strike is stated: the touch or break candle, a stop 10 to 40 NIFTY points behind it and the ATM strike are ours. The "
              "levels drawn by eye are the last swing points and the fifth candle. All ten trades shown were calls; the method works both ways, so puts "
              "mirror it. Of the 5 to 10 points the higher number is used, and the ten trades of the video are the day's limit.")
def _(D, Q):
    H, G = P.hist(D, 1, 2), P.hist(D, 5); a, b = H.ind("sma", 20), G.ind("sma", 20); out = []; f = H.off + 4
    for i in H.today("09:16", "12:10"):
        m = int(H.m[i]); g = P.at(G, m); s = 1 if H.c[i] > a[i] else -1
        if g < 2 or not (s * (a[i] - a[i - 5]) > 0 and s * (b[g] - b[g - 1]) > 0 and s * (H.c[i] - b[g]) > 0) or P.color(H, i) != s or P.rng(H, i) > Q["huge"] * H.atr(i - 1): continue
        five = (H.h[f] if s > 0 else H.l[f]) if i > f else NAN; near = P.pullback(H, i, a, s); brk = P.bos(H, i, s) is not None or (s * (H.c[i] - five) > 0 and s * (H.c[i - 1] - five) <= 0)
        if not near and not brk: continue
        L = [x[1] for x in P.last_swings(H, i, s, 4)] + [five, P.so_far(D, m)[0 if s > 0 else 1]]; t = P.around([x for x in L if x == x], float(D.Cf[m]), 8)[0 if s > 0 else 1]
        out.append(I(D, s, m, P.stop_by(D, s, m, min(H.l[i], a[i]) if s > 0 else max(H.h[i], a[i])), tgt=t, ptgt_pts=Q["tp"], lots=2, tag="held the 20 MA" if near else "level broken"))
    return out


def _v93(D, Q, pos, m):
    p, a, x = pos.price(0, m), pos.legs[0]["in"], pos.x
    if p > a: x["up"] = 1
    if x.get("up") and p <= a - Q["safe"]: return "safety stop"
    return "option below its buying price" if (m + 1) % 3 == 0 and p < a else None


@strat("V93", "Smart-money pullback scalp (Pro Trader Aakash)", "buy",
       P=dict(strike="sig", maxn=1, t0="09:20", t1="14:45", hold=12, ptgt=.15, more=1.5, safe=3.8), manage=_v93,
       notes="3-minute NIFTY. Since the open at least 1.5 times as many puts as calls were added near the money (or calls were closed), IT shares are up and "
             "more NIFTY shares rise than fall: then a pullback to the 20 EMA that closes green buys the call, one strike in the money on the expiry day and "
             "ATM on other days. Everything mirrored buys the put. Target 15% of the premium, out after four 3-minute candles. No stop order at first, as "
             "taught: closed when a 3-minute candle ends with the option below its buying price, and after a profit at 3.8 points below it. One trade a day.",
       filled="The paid tool shows sellers leaving and buyers building: the change in open puts and calls since the morning stands in, and the count of rising "
              "and falling NIFTY shares for the sentiment dial. The entry candle was not given: a touch of the 20 EMA on the 3-minute chart. The stop after a "
              "profit, Rs 20,000 on 80 lots, is 3.8 points; of the 10 to 20% target the middle is used (the trade shown made 15%). Shown on an expiry day, "
              "played every day.")
def _(D, Q):
    H = P.hist(D, 3); e = H.ind("ema", 20); out = []
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            if not P.pullback(H, i, e, s): continue
            m = int(H.m[i]); c, p = _flow(D, m); a, b = (c, p) if s > 0 else (p, c); up, dn = D.breadth(m)
            if not (b > 0 and b >= Q["more"] * a and s * D.sectors(m).get("it", 0) > 0 and s * (up - dn) > 0): continue
            out.append({"s": s, "m": m, "K": D.atm(m) - (50 * s if D.is_exp else 0), "e": 0, "tag": "pullback with the smart money"})
    return out


@strat("V106", "5-minute futures VWAP break at a marked zone (Prajwaltrades01)", "buy",
       P=dict(maxn=2, t0="09:19", t1="10:30", near=.0015),
       notes="Before the open the 30-minute chart gives the trend (yesterday's last close against the 20 EMA) and the zones: the trend line, the 60% pullback "
             "of the last move, old highs and lows and round hundreds. If NIFTY opens within 0.15% of one of them, the first 5-minute candle, up to 10:30, "
             "that closes through the day's average price in the trend's direction buys the ATM call (uptrend) or put (downtrend). Stop just beyond that "
             "candle, target the next marked level.",
       filled="NIFTY futures and their VWAP are not recorded: NIFTY's own average price of the day stands in. No first stop is given in any of the four videos: "
              "ours is 10 to 40 NIFTY points beyond the signal candle. The target level was drawn, not named: the next support or resistance at least as far "
              "away as the stop. The zones were drawn by hand; how they are found here is named in the rule. Strike ATM.")
def _(D, Q):
    A = P.hist(D, 30, 10); a = A.off - 1; e = A.ind("ema", 20)
    if a < 30 or not np.isfinite(e[a]) or not np.isfinite(D.open): return []
    s = 1 if A.c[a] > e[a] else -1; L = P.sr(D, 0, own=False); t = P.trendline(A, a, -s, 2, rise=s > 0); hi, lo = P.last_swings(A, a, 1, 1), P.last_swings(A, a, -1, 1)
    if t: L.append(t[0])
    if hi and lo: L.append(P.fib(lo[0][1], hi[0][1], .6) if s > 0 else P.fib(hi[0][1], lo[0][1], .6))
    if min(abs(D.open - x) for x in L) > Q["near"] * D.open: return []
    H = P.hist(D, 5); vw = vwap_arr(D); out = []
    for i in H.today("09:19", "10:30"):
        m = int(H.m[i])
        if s * (H.c[i] - vw[m]) > 0 and P.color(H, i) == s and (i == H.off or s * (H.c[i - 1] - vw[H.m[i - 1]]) <= 0):
            st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); out.append(I(D, s, m, st, tgt=_next(D, s, m, st), tag="VWAP break in the zone"))
    return out


@strat("V124", "'Blue line' breakout and retest (Way2trade)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", sl=25.0, tp=30.0, tol=.01),
       notes="At the open the call and the put nearest to NIFTY's opening price are put on the screen with their line. When a 5-minute candle of one of them "
             "closes above its line, that option is bought in the next candle as soon as the premium comes back to the line and holds it. If it does not come "
             "back, the next higher strike is watched too. Stop 25 points of premium; half is booked at 30 points, the rest trails 25 points under its best "
             "price. The first winning trade ends the day. With both options under their lines there is nothing to buy.",
       filled="How the blue line is computed is not told, only that it comes from a break-even tool: the option's VWAP stands in, the average price the day's "
              "buyers paid. The chart (5 minutes), the hours, the trail and the limit of three tries are ours. On one trade a day or more the video "
              "contradicts itself: tries go on after a loss and stop after a profit.")
def _(D, Q):
    if not np.isfinite(D.open): return []
    K0 = D.atm(0, D.open); out = []
    for s in (1, -1):
        ran = None                                                               # the first break that never came back
        for K in (K0, K0 + 50):
            C = P.opt_chart(D, s, K, 0, 5); o = D.opt(s, K, 0)
            if C is None or (K != K0 and ran is None): break
            v, w = C.ind("vwap"), opt_vwap(o)
            for i in range(C.off + 1, C.off + C.n):
                if not (np.isfinite(C.c[i]) and C.c[i] > v[i] and C.c[i - 1] <= v[i - 1]): continue
                a = int(C.m[i])
                if K != K0 and a <= ran: continue
                q = next((q for q in range(a + 1, min(a + 6, 375)) if o["l"][q] <= w[q - 1] * (1 + Q["tol"]) and o["c"][q] >= w[q - 1] * (1 - Q["tol"])), None)
                if q is not None: out.append(opt_intent(s, q, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], ptgt2=None, trail_pts=(Q["tp"], Q["sl"]), max_wins=1, tag="retest of the line"))
                elif K == K0 and ran is None and a + 5 <= D.upto: ran = a + 5
    return _by_time(out)


@strat("V128", "Break of the presenter's own setup candle (The Scalping Master Gyan)", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", wait=3, sl=13.8, tp=30.8),
       notes="5-minute NIFTY. In the direction of the market (15-minute 20 EMA and yesterday's close) a strong candle closes, body at least 60% of its range; "
             "when the price passes its high within the next three candles the ATM call is bought, the mirror buys the put. Stop 13.8 points of premium "
             "(Rs 900 a lot), target 30.8 points (Rs 2,000 a lot). From a profit of 1:1 on the stop follows 13.8 points behind the best price. One trade a "
             "day, no second try after a stop.",
       filled="The setup is never described: a strong candle in the market's direction is the simplest one that fits 'our setup forms, wait for the close, buy "
              "above its high'. The rupee amounts are divided by one lot of 65, as no quantity is named. Only a call was shown; puts mirror it. Shown in the "
              "Diwali evening session, played on normal days. Chart, strike and hours are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        s, m = P.strong(H, i), int(H.m[i])
        if not s or s != P.view(D, m): continue
        q = touch_after(D, H.h[i] if s > 0 else H.l[i], s, m, m + 5 * Q["wait"])
        if q is not None: out.append(I(D, s, q, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], trail_pts=(Q["sl"], Q["sl"]), tag="setup candle broken"))
    return _by_time(out)


@strat("V140-1", "App trend button with OI checks (Sagar Sinha)", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", pstop=.275, ptgt=.55, trail=(.275, .2157), hi=1.05, lo=.95, strong=25.0),
       notes="5-minute NIFTY. The trend is up, RSI is above 50, MACD above its signal line and ADX above 25; there are more open puts than calls (ratio above "
             "1.05), and since the open more puts than calls were added: the first candle at which all of this is true buys the ATM call. Everything "
             "mirrored (ratio under 0.95) buys the put; with a ratio near 1 there is no trade. Stop 27.5% under the price paid, target twice that. Once the "
             "option is up 27.5% the stop is at cost and follows 21.6% under the best price.",
       filled="The app's trend button is its own: Supertrend (10, 3) stands in. The middle of the taught stop of 25 to 30% is used, on the premium as in the "
              "worked example. 'PCR about 1' was not given in numbers: 0.95 to 1.05 is taken as sideways. The entry is the first candle at which all "
              "checks agree. The ATR tab ('less volatile') has no rule and is not used. ATM of this week; up to three trades a day.")
def _(D, Q):
    H = P.hist(D, 5); dr = H.ind("st", 10, 3.0)[1]; r = H.ind("rsi", 14); a, b, _h = H.ind("macd", 12, 26, 9); ax = H.ind("adx", 14)[0]; out = []; was = 0
    for i in H.today("09:20", "14:45"):
        s = int(dr[i]) if np.isfinite(dr[i]) else 0; m = int(H.m[i]); ok = s and s * (r[i] - 50) > 0 and s * (a[i] - b[i]) > 0 and ax[i] > Q["strong"]
        if ok: c, p = _flow(D, m, None, 10); x = _pcr(D, m); ok = s * (p - c) > 0 and (p if s > 0 else c) > 0 and (x > Q["hi"] if s > 0 else x < Q["lo"])
        if ok and was != s: out.append(I(D, s, m, tag="trend, OI and PCR agree"))
        was = s if ok else 0
    return out


_MARKS = {}
E._ON_SETUP.append(lambda: _MARKS.clear() if len(_MARKS) > 80 else None)


def _marks_of(D):
    """_yday_marks, worked out once a day (yesterday does not change any more)"""
    if D.d not in _MARKS:
        L = _yday_marks(D)
        if D.prev(1) is None: return L
        _MARKS[D.d] = L
    return _MARKS[D.d]


def _yday_marks(D, step=5.0, va=.7):
    """support and resistance as marked the evening before: the strikes with the most open puts and calls and the busiest price and the borders of
    yesterday's market profile (70% of the time)"""
    Y = D.prev(1); L = []
    if Y is not None and Y.near == D.near: ks, C, U = _oi(Y); w = abs(ks - Y.atm(374)) <= 500; L += [int(ks[w][np.nanargmax(X[w, 374])]) for X in (C, U) if np.isfinite(X[w, 374]).any()]
    elif Y is not None: L += [k for k in P.walls(Y, 374, 1) if k is not None]
    X = D.prev_minutes(1); X = X[np.isfinite(X[:, 3])]
    if len(X) < 30: return L
    lo = float(X[:, 2].min()); a, b = ((X[:, 2] - lo) // step).astype(int), ((X[:, 1] - lo) // step).astype(int); n = int(b.max()) + 1
    p = np.cumsum(np.bincount(a, minlength=n + 1) - np.bincount(b + 1, minlength=n + 1))[:n].astype(float); i0 = i1 = c = int(np.argmax(p)); acc = p[c]
    while acc < va * p.sum() and (i0 > 0 or i1 < n - 1):
        u, d = p[i1 + 1] if i1 < n - 1 else -1, p[i0 - 1] if i0 > 0 else -1
        if u >= d: i1 += 1; acc += u
        else: i0 -= 1; acc += d
    return L + [lo + i0 * step, lo + (c + .5) * step, lo + (i1 + 1) * step]


@strat("V143-2", "GTI levels with pin bars (Abhishek Kar)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", tol=.0008, look=10, vol=1.5, rr_t=2.0),
       notes="The levels are marked from the day before: the strikes with the most open puts and calls, and the busiest price and the two borders of "
             "yesterday's market profile. On 3-minute NIFTY candles, when two pin bars or dojis have formed at such a level from above within ten candles, "
             "at least one with 1.5 times the usual volume, the ATM call is bought; the mirror under a level buys the put. Stop behind those candles "
             "(10 to 40 NIFTY points), target twice the risk.",
       filled="No entry, stop or target is taught. 'Keeps printing pin bars' is read as two of them. The GTI zones and the whale and shark volumes are the "
              "tool's own: the marks of the evening before and the volume of the near options stand in. The wave count has no rule and is left out. Strike, "
              "hours and two trades a day are ours.")
def _(D, Q):
    L = _marks_of(D); H = P.hist(D, 3); v = P.vol_bars(D, 3); out = []; used = set()
    for i in H.today("09:20", "14:45"):
        k = i - H.off
        if k < 3: continue
        for s in (1, -1):
            for lv in L:
                z = [j for j in range(max(i - Q["look"] + 1, H.off + 1), i + 1) if (P.pin(H, j) == s or P.doji(H, j)) and abs((H.l[j] if s > 0 else H.h[j]) - lv) <= Q["tol"] * lv and s * (H.c[j] - lv) >= 0]
                if len(z) < 2 or z[-1] != i or (s, lv, z[-2]) in used: continue
                if not any(v[j - H.off] >= Q["vol"] * np.mean(v[max(j - H.off - 14, 0):j - H.off]) for j in z): continue
                used.add((s, lv, i)); m = int(H.m[i]); far = min(H.l[j] for j in z) if s > 0 else max(H.h[j] for j in z)
                out.append(I(D, s, m, P.stop_by(D, s, m, min(far, lv) if s > 0 else max(far, lv)), rr=Q["rr_t"], tag=f"pin bars at {lv:.0f}")); break
    return out


@strat("V153-2", "Option premium base, flip to the other side (SAHI)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", n=12, swings=3, tp=25.0, be=.10),
       notes="5-minute charts of the ATM call and put with their own VWAP. When the premium of one side has crossed its VWAP at least three times in the last "
             "hour and a candle then closes below the lowest price of that base, the other side is bought. Stop just under the low of the bought option's "
             "last three candles, target 25 points of premium; the stop goes to cost once the option is up 10%.",
       filled="What counts as a swing and as a break was shown, not said: three crossings of the VWAP in an hour, and a close below the base. 'Half the delta' is "
              "read as in the first part of this video (V153-1): 25 points for an option of delta 50. The chart time, the hours and the 10% before the stop "
              "goes to cost are ours. The small scalps inside the range are left out. Bank Nifty is played on NIFTY.")
def _(D, Q):
    n = Q["n"]; out = []
    for K in _atms(D, "09:20", "14:45"):
        ch = {x: P.opt_chart(D, x, K, 0, 5) for x in (1, -1)}
        if ch[1] is None or ch[-1] is None: continue
        for x in (1, -1):
            C, B = ch[x], ch[-x]; v = C.ind("vwap")
            for i in range(C.off + n, C.off + C.n):
                m = int(C.m[i])
                if not np.isfinite(C.c[i]) or K != D.atm(m) or not C.c[i] < (lo := np.nanmin(C.l[i - n:i])) or not C.c[i - 1] >= lo: continue
                g = np.sign(C.c[i - n:i] - v[i - n:i]); g = g[np.isfinite(g) & (g != 0)]; j = P.at(B, m)
                if (np.diff(g) != 0).sum() < Q["swings"] or not np.isfinite(B.c[j]): continue
                st = min(float(np.nanmin(B.l[j - 2:j + 1])) - .5, float(B.c[j]) - 3); out.append(opt_intent(-x, m, K, 0, stop=max(st, .05), ptgt_pts=Q["tp"], tag=f"the {'call' if x > 0 else 'put'}'s base broke"))
    return _by_time(out)


# ------------------------------------------------------------------------------------------------------ part 2
def _trending(D, m):
    """the 'trending OI' reading: (puts - calls added since the open) / (both together), and the strength dots: one for the day, one more when the last
    30 minutes point the same way -> (difference -1 .. 1, dots)"""
    c, p = _flow(D, m); t = abs(c) + abs(p); d = (p - c) / t if t > 0 else 0.0; a, b = _flow(D, m, 30); return d, 1 + ((b - a) * d > 0)


def _avg(pos): return sum(g["in"] * g["lots"] for g in pos.legs) / sum(g["lots"] for g in pos.legs)


def _open(pos): return [i for i, g in enumerate(pos.legs) if g["open"] and not g.get("why")]


def _v162(D, Q, pos, m):
    s, x = pos.s, pos.x; o = _open(pos); vw = vwap_arr(D)[m]; c = D.Cf[m]
    if s * (c - vw) < -Q["beyond"]: return "NIFTY beyond its VWAP"
    if not o: return None
    p = pos.price(o[0], m)
    if x.get("best"):
        x["best"] = max(x["best"], p); return "trailing stop on the last lots" if p <= x["best"] * (1 - Q["give"]) else None
    if p >= pos.legs[0]["in"] * (1 + Q["book"]): x["best"] = p; return [("close", i, "first lots booked") for i in o[:max(len(o) // 2, 1)]]
    H = P.hist(D, 5); st = H.ind("st", 10, 3.0)[0][P.at(H, m)]; lo = D.L[m] if s > 0 else D.H[m]; K = pos.legs[0]["K"]
    for name, lv in (("a", st), ("b", vw + s * 3)):
        if not x.get(name) and s * (lo - lv) <= 0: x[name] = 1; return [("open", s, K, 1, 0, 1)] * 2
    return None


@strat("V162-2", "Supertrend pullback with the trending-OI tool, in three steps (Options Scalping)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", diff=.4, part=.6, beyond=5.0, book=.08, give=.05), manage=_v162,
       notes="5-minute NIFTY with Supertrend (10, 3) and VWAP. Since the open the puts added near the money outweigh the calls added by at least 40% of the "
             "total, and the last half hour points the same way (two dots). When NIFTY is above both lines and has come back part of the way to Supertrend, "
             "two lots of the ATM call are bought; two more at Supertrend, two more at VWAP. All out when NIFTY is 5 points beyond VWAP. Once the premium is 8% "
             "above the first price, half the lots are sold and the rest trails 5% under its best price. Puts mirror it.",
       filled="The paid tool's own sums are hidden: open contracts added at the money and three strikes each side stand in, and the two strength dots are the "
              "day and the last 30 minutes agreeing. Supertrend settings, chart and strike are ours (10, 3; 5 minutes; ATM). The 8% and 5% are the trade "
              "shown: bought at 260, sold from 280, stop 270 under 284. The put side follows the same trader's other video (V303). Sensex on its expiry day "
              "is played on NIFTY every day, because Sensex has no data here.")
def _(D, Q):
    H = P.hist(D, 5); ln, dr = H.ind("st", 10, 3.0); vw = vwap_arr(D); out = []
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i]); s = int(dr[i]) if np.isfinite(dr[i]) else 0; c = H.c[i]
        if not s or s * (c - vw[m]) <= 0: continue
        far = np.nanmax(H.h[i - 9:i + 1]) if s > 0 else np.nanmin(H.l[i - 9:i + 1])
        if not 0 < s * (c - ln[i]) <= Q["part"] * s * (far - ln[i]): continue
        d, dots = _trending(D, m)
        if s * d >= Q["diff"] and dots == 2: K = D.atm(m); out.append(legs_intent(m, [(s, K, 1, 0, 1)] * 2, dir=s, tag="pullback with 40% more OI on its side"))
    return out


def _bricks(x, size):
    """Renko bricks of a price series -> [(index, direction, bottom, top)], in order"""
    out = []; top = bot = None
    for i in np.flatnonzero(np.isfinite(x)):
        v = float(x[i])
        if top is None: top = bot = math.floor(v / size) * size
        while True:
            if v >= top + size: bot, top = top, top + size; out.append((int(i), 1, bot, top))
            elif v <= bot - size: bot, top = bot - size, bot; out.append((int(i), -1, bot, top))
            else: break
    return out


def _nifty_bricks(D, size=15.0, nd=3):
    """(NIFTY's bricks, index of the last one of the days before, off): the brick's index minus off is today's minute"""
    k = ("c15bricks", size, nd)
    if k not in D._oc: H = P.hist(D, 1, nd); D._oc[k] = (_bricks(H.c, size), H.off)
    return D._oc[k]


@strat("V164-3", "Renko trend with its own Supertrend (Trade With Dr Devendra)", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", size=15.0, factor=2.1),
       notes="NIFTY in Renko bricks of 15 points. A Supertrend drawn on the bricks (length 1, factor 2.1) turns up: buy the ATM call; it turns down: buy the ATM "
             "put. So calls are only bought while the Renko trend is up and puts only while it is down. The position is closed when the Renko Supertrend "
             "turns against it; the first stop is the lowest (highest) price of the last three bricks, 10 to 40 NIFTY points away.",
       filled="The paid engine's buy and sell signals are hidden: the turns of the Renko Supertrend stand in for them. The brick size and the Supertrend's "
              "length 1 and factor 2.1 come from the same trader's other video (V278). Stop, exit and "
              "strike are not stated: those written in the rule are ours. The captions about the put side are garbled; the sensible reading is used.")
def _(D, Q):
    B, off = _nifty_bricks(D, Q["size"]); out = []
    if len(B) < 20: return []
    c = np.array([b[3] if b[1] > 0 else b[2] for b in B], float); h, l = np.array([b[3] for b in B], float), np.array([b[2] for b in B], float); dr = E.supertrend(h, l, c, 1, Q["factor"])[1]
    turn = [(B[j][0] - off, int(dr[j]), j) for j in range(1, len(B)) if B[j][0] >= off and np.isfinite(dr[j]) and np.isfinite(dr[j - 1]) and dr[j] != dr[j - 1]]
    for m, s, j in turn:
        g = np.zeros(375, bool)
        for q, z, _j in turn:
            if q > m and z == -s: g[q] = True
        if D.atm(m) and B[j][1] == s and m < 374: out.append(I(D, s, m, P.stop_by(D, s, m, l[j - 2:j + 1].min() if s > 0 else h[j - 2:j + 1].max()), sig=g, tag="Renko trend turned"))
    return out


@strat("V167", "Free-hit 1-minute candle on the ITM call and put, EMA 9/15 (Trade with Sanchit)", "buy",
       P=dict(strike="sig", maxn=5, t0="09:30", t1="14:45", least=3.0, most=7.0, goal=5.0, fresh=5, wait=3),
       notes="At the open the call 100 points in the money and the put 100 points in the money are put on 1-minute charts with EMA 9 and 15. After 9:30, when EMA 9 "
             "has crossed above EMA 15 within the last five candles and a green candle closes above both, that option is bought as soon as it passes the "
             "candle's high, within three minutes. Stop at the candle's low, 3 to 7 points away (a larger one is skipped), target five times the "
             "risk. At most five trades a day.",
       filled="The names of the three candle types cannot be read in the captions: any green candle that closes above both averages counts. Of the target of 1:4 to "
              "1:6 the middle is used. The three minutes for the entry and the five candles for a 'fresh' cross are ours. A stop nearer than 3 points is set "
              "at 3. Our option quotes come once a minute, so a candle's low is the lower of its two ends.")
def _(D, Q):
    if not np.isfinite(D.open): return []
    out = []
    for s in (1, -1):
        K = D.atm(0, D.open) - 100 * s; C = P.opt_chart(D, s, K, 0, 1)
        if C is None: continue
        a, b = C.ind("ema", 9), C.ind("ema", 15); up = E.cross_up(a, b)
        for i in C.today("09:30", "14:45"):
            if not (C.c[i] > C.o[i] and C.c[i] > a[i] and C.c[i] > b[i] and a[i] > b[i] and up[i - Q["fresh"] + 1:i + 1].any()): continue
            h, r = float(C.h[i]), max(float(C.h[i] - C.l[i]), Q["least"])
            if r <= Q["most"] and h - r > 1: out.append(buy_stop_intent(s, C.m[i], K, 0, h + .05, int(C.m[i]) + Q["wait"], stop=h - r, tgt=h + Q["goal"] * r, tag="free-hit candle"))
    return _by_time(out)


@strat("V177-3", "Red and green line: break or scalp in between (Vijay Thakkar)", "buy",
       P=dict(maxn=3, t0="09:29", t1="14:45", n=20, tol=.0006),
       notes="15-minute NIFTY with a green line (highest price of the last 20 candles) and a red line (lowest price of the last 20 candles). A candle that closes above "
             "green buys the ATM call, below red the ATM put, with 14 lots: half is booked at 3 times, half at 5 times the risk. Between the lines a candle that "
             "touches green and closes back red buys a put, one that touches red and closes back green a call, with only 2 lots: half at 1:1, half "
             "at 1:2. Stop 10 to 40 NIFTY points, beyond the line or the candle.",
       filled="How the paid platform draws its two lines is hidden: the high and low of the last 20 candles stand in. The stop and the trigger inside the zone "
              "are not stated: a candle that touches the line and closes back. 900 pieces for breakouts and 100 to 150 for scalps become 14 and 2 lots of 65. "
              "VWAP and the index movers are only shown on the platform, without a rule, and are not used.")
def _(D, Q):
    H = P.hist(D, 15); up, dn = H.ind("donch", Q["n"]); out = []
    for i in H.today("09:29", "14:45"):
        m = int(H.m[i])
        for s, lv, op in ((1, up[i], dn[i]), (-1, dn[i], up[i])):
            if not (np.isfinite(lv) and np.isfinite(op)): continue
            if s * (H.c[i] - lv) > 0:
                st = P.stop_by(D, s, m, lv); r = abs(D.Cf[m] - st); out.append(I(D, s, m, st, rr=3, itgt2=float(D.Cf[m] + s * 5 * r), lots=7, tag="closed beyond the line")); break
            if P.rejection(H, i, op, s, Q["tol"] * op):
                st = P.stop_by(D, s, m, min(op, H.l[i]) if s > 0 else max(op, H.h[i])); r = abs(D.Cf[m] - st); out.append(I(D, s, m, st, rr=1, itgt2=float(D.Cf[m] + s * 2 * r), lots=1, tag="scalp from the line")); break
    return out


def _st_dir(C, n, k):
    """an option chart's Supertrend direction (+1 / -1, NaN at first): E.supertrend without its slow loop"""
    key = ("c15st", n, k)
    if key not in C._c:
        ok = np.isfinite(C.c); h, l, c = C.h[ok], C.l[ok], C.c[ok]; a = E.atr(h, l, c, n); mid = (h + l) / 2; U, W, c, r = (mid - k * a).tolist(), (mid + k * a).tolist(), c.tolist(), [NAN] * len(c); up = dn = None; d = 1
        for i in range(len(c)):
            u, w = U[i], W[i]
            if u != u: continue
            if up is not None:
                if c[i - 1] > up: u = max(u, up)
                if c[i - 1] < dn: w = min(w, dn)
                if d < 0 and c[i] > dn: d = 1
                elif d > 0 and c[i] < up: d = -1
            up, dn = u, w; r[i] = d
        x = np.full(len(C.c), np.nan); x[ok] = r; C._c[key] = x
    return C._c[key]


def _flip(n, k):
    def f(D, Q, pos, m):
        g = pos.legs[0]; C = P.opt_chart(D, pos.s, g["K"], 0, 1, 0); return "the option's signal turned" if C is not None and E.last_val(_st_dir(C, n, k), C.off + m) < 0 else None
    return f


@strat("V181", "Index Sniper V1 on the premium charts (Dil Se Traders)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", be=.056, t1x=.056, t2x=.144), manage=_flip(11, 3.0),
       notes="1-minute charts of the ATM call and the ATM put, each with a Supertrend (11, 3). When one side shows buying and the other selling, and NIFTY's own "
             "Supertrend agrees, the buying side is bought on a small dip (a falling minute above its line). Half is booked at 5.6% (125 to 132), the rest at "
             "14.4% (143). After the first target the stop is at cost. If the option's own signal turns to selling, everything is sold. When both "
             "sides show buying there is no trade.",
       filled="The paid Index Sniper and the second index signal are hidden: Supertrend (11, 3) on the premiums and (10, 3) on 5-minute NIFTY stand in, the premiums' lines starting anew each morning. No stop is "
              "stated: the turn of the signal is the way out. The two targets are the first two of the example, in percent. Hours, ATM strike and three "
              "trades a day are ours. The overnight example is left out.")
def _(D, Q):
    H = P.hist(D, 5); ix = H.ind("st", 10, 3.0)[1]; out = []
    for K in _atms(D, "09:20", "14:45"):
        ch = {s: P.opt_chart(D, s, K, 0, 1, 0) for s in (1, -1)}
        if ch[1] is None or ch[-1] is None: continue
        d = {s: _st_dir(ch[s], 11, 3.0) for s in ch}
        for m in _when(D, K):
            if not np.isfinite(ix[q := P.at(H, m)]): continue
            s = int(ix[q])
            C, j = ch[s], ch[s].off + m
            if d[s][j] == 1 and d[-s][ch[-s].off + m] == -1 and C.c[j] < C.c[j - 1]: out.append(opt_intent(s, m, K, 0, ptgt_x=Q["t1x"], ptgt2=float(C.c[j] * (1 + Q["t2x"])), tag="this side buying, the other selling"))
    return _by_time(out)


@strat("V182-1", "Calls only above the 5-minute 50 EMA, close then retest (Grow Up Traders)", "buy",
       P=dict(side="call", maxn=2, t0="09:20", t1="14:45", wait=8),
       notes="Calls only. A green 5-minute NIFTY candle closes above the 50 EMA and above the round hundred it had to clear. Then one red candle or a touch of the "
             "level must follow while the price stays above the 50 EMA. When the ATM call's premium then closes above the highest price of its last three "
             "candles, the call is bought. Stop just under the low of the retest candle, target the next round 50 (600 to 650) at least as far as the risk.",
       filled="The trader's own stop is not stated: the low of the last candle, which they name for others who hold calls, is used (10 to 40 NIFTY points). "
              "The 'base' of the premium is its last three 5-minute candles, and the entry may come up to eight candles after the first close. Strike and "
              "hours are not stated: ATM, 9:20 to 14:45. The 15-minute and hourly charts were looked at but gave no rule.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 50); out = []; g = r = None; R = 0.0
    for i in H.today("09:15", "14:45"):
        c = H.c[i]; m = int(H.m[i])
        if not np.isfinite(e[i]) or c <= e[i]: g = r = None; continue
        lv = math.floor(c / 100) * 100
        if P.green(H, i) and (H.c[i - 1] <= e[i - 1] or H.c[i - 1] <= lv): g, r, R = i, None, max(lv, float(e[i])); continue
        if g is None or i - g > Q["wait"]: continue
        if r is None:
            if P.red(H, i) or H.l[i] <= R * 1.0004: r = i
            else: continue
        if i == r and P.red(H, i): continue
        C = P.opt_chart(D, 1, D.atm(m), 0, 5)
        if C is None: continue
        j = P.at(C, m)
        if j < C.off + 1 or not C.c[j] > np.nanmax(C.h[max(j - 3, 0):j]): continue
        st = P.stop_by(D, 1, m, float(np.nanmin(H.l[r:i + 1]))); k = float(D.Cf[m]); out.append(I(D, 1, m, st, tgt=math.ceil((k + max(k - st, 10)) / 50) * 50, tag="retest held, premium broke its base")); g = r = None
    return out


def _under(n):
    """manage: once the first half is out, the rest leaves when a 5-minute candle of the option closes under the low of the n candles before"""
    def f(D, Q, pos, m):
        if (m + 1) % 5 or pos.legs[0]["open"]: return None
        g = pos.legs[-1]; C = P.opt_chart(D, pos.s, g["K"], g["e"], 5); j = P.at(C, m) if C is not None else 0; return "under the last swing of the premium" if j > n and C.c[j] < np.nanmin(C.l[j - n:j]) else None
    return f


@strat("V190", "9 EMA, VWAP and trend line, entry on the premium (The Chartistt)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:30", t1="14:45", wide=25.0, deg=22.5, max=2), manage=_under(3),
       notes="Plan on 5-minute NIFTY, entry on the ATM option's 5-minute chart. Put: NIFTY closes through its rising trend line and under the 9 EMA; or, with NIFTY "
             "under its 9 EMA, the put's premium dips under its own 9 EMA and under the candle before and closes back above. Call: NIFTY closes above the 9 EMA, "
             "VWAP and its falling trend line or the 22-degree level, the call's premium breaks its last three candles, and three of HDFC Bank, ICICI Bank, SBI "
             "and Reliance are up. Stop under the premium's swing (skipped beyond 25 points); half at 1:2, the rest trails under the swings. Double size after 10:00.",
       filled="The marked zones and angles are drawn by hand; the 22-degree level is taken from the Square of Nine above the first candle's close. Trend lines join the "
              "last two swing points. 'Too big' a stop is more than 25 points of premium, the 'swing' three candles; both are ours. The first half hour is left "
              "out (the trader waits through the open). At most two trades a day, as they say; the day also ends after two losses.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 9); vw = vwap_arr(D); out = []; B = D.bars(5); lv = _gann(float(B.c[0]), Q["deg"], 1) if np.isfinite(B.c[0]) else NAN
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i]); c = H.c[i]; s = 1 if c > e[i] else -1; C = P.opt_chart(D, s, D.atm(m), 0, 5)
        if C is None: continue
        j = P.at(C, m); v = C.ind("ema", 9)
        if j < C.off + 3 or not np.isfinite(v[j]): continue
        lowest = float(np.nanmin(C.l[j - 2:j + 1]))
        if s < 0:
            if P.line_break(H, i, -1): tag = "trend line and 9 EMA broken"
            elif C.l[j] < v[j] < C.c[j] and C.l[j] < C.l[j - 1] and C.c[j] > C.o[j]: tag = "premium took the stops and came back"
            else: continue
        else:
            t = P.trendline(H, i, 1, 3, rise=False)
            if not (c > vw[m] and ((t is not None and c > t[0]) or c > lv) and C.c[j] > np.nanmax(C.h[j - 3:j]) >= C.c[j - 1]): continue
            mv = D.moves(m)
            if sum(mv.get(n, 0) > 0 for n in ("HDFCBANK", "ICICIBANK", "SBIN", "RELIANCE")) < 3: continue
            tag = "premium breakout with the heavy shares"
        p = float(C.c[j]); r = max(p - lowest + .5, 3.0)
        if r <= Q["wide"] and p - r > 0: out.append(opt_intent(s, m, D.atm(m), 0, stop=p - r, tgt=p + 2 * r, ptgt2=None, lots=1 if m < T("10:00") else 2, max_losses=Q["max"], tag=tag))
    return out


def _v193(D, Q, pos, m):
    C = P.opt_chart(D, pos.s, pos.legs[0]["K"], 0, 1); j = C.off + m if C is not None else 0; return "closed under the line" if C is not None and C.c[j] < C.ind("ema", Q["n"])[j] else None


@strat("V193", "Blue line scalp on the 1-minute premium (TRADDER VVIPUL)", "buy",
       P=dict(strike="sig", maxn=5, t0="09:20", t1="14:45", n=11, hug=.02, sl=10.0), manage=_v193,
       notes="1-minute charts of the ATM call and put with their 11-period average. One side is 'blue' when its price is above a rising line; the other must be under its "
             "own. The blue side is bought when the premium has come back to within 2% of the line and turns up again; with a big gap to the line "
             "the trader waits. Stop 10 points, half is booked at 5 points and half at 10. A minute that closes under the line ends the trade. No trade when both sides "
             "are under their lines.",
       filled="The indicator is hidden; the trader says it is a moving average and names 11 periods as an example. The 10-second chart is not recorded, so the next "
              "rising minute stands in for its blue signal. The 2% for 'hugging the line' and five trades a day are ours. The tool's plotted levels are "
              "not used. With this exit most trades are short.")
def _(D, Q):
    out = []
    for K in _atms(D, "09:20", "14:45"):
        ch = {s: P.opt_chart(D, s, K, 0, 1) for s in (1, -1)}
        if ch[1] is None or ch[-1] is None: continue
        e = {s: ch[s].ind("ema", Q["n"]) for s in ch}
        for m in _when(D, K):
            for s in (1, -1):
                C, X, v = ch[s], ch[-s], e[s]; j, k = C.off + m, X.off + m
                if C.c[j] > v[j] > v[j - 2] and min(C.l[j], C.c[j - 1]) <= v[j] * (1 + Q["hug"]) and C.c[j] > C.c[j - 1] and X.c[k] < e[-s][k]:
                    p = float(C.c[j]); out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=5.0, ptgt2=p + 10, tag="blue, back at the line"))
    return _by_time(out)


def _v194(D, Q, pos, m):
    if (m + 1) % 5: return None
    g = pos.legs[0]; C = P.opt_chart(D, pos.s, g["K"], 0, 5); j = P.at(C, m) if C is not None else 0
    return "tight trail: under the candle before" if j > C.off and C.c[j] > g["in"] and C.c[j] < C.l[j - 1] else None


@strat("V194-1", "Follow the big players' side all day (THE INDIAN MARKET)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:30", t1="14:45", tx="15:25"), manage=_v194,
       notes="At 9:30 the side of the day is fixed once: more calls than puts written near the money since yesterday means bearish, only puts are bought; "
             "more puts written means bullish, only calls. The ATM option of that side is bought when its 5-minute premium closes above its last swing high. "
             "Stop under its last swing low. In profit it is trailed tightly: out when a 5-minute candle closes under the low of the candle before. "
             "Otherwise held until 15:25. Never averaged, no trade against the side of the day.",
       filled="The 'FII-Pro' reading comes from the trader's Telegram channel and is not explained: heavy call or put writing, their second reason, stands in "
              "(change in open contracts since yesterday, or since the open when yesterday is missing). Entry, stop and trail are not given in "
              "numbers. Strike ATM, two trades a day. Sensex is not played.")
def _(D, Q):
    b = T("09:29")
    if D.upto < b: return []
    c, p = P.oi_since_yesterday(D, b)
    if c != c or p == c: c, p = _flow(D, b)
    if p == c: return []
    s = 1 if p > c else -1; out = []
    for K in _atms(D, "09:30", "14:45"):
        C = P.opt_chart(D, s, K, 0, 5)
        if C is None: continue
        for i in C.today("09:30", "14:45"):
            m = int(C.m[i])
            if K != D.atm(m) or P.bos(C, i, 1) is None: continue
            lo = P.last_swings(C, i, -1, 1); q = float(C.c[i]); st = min(lo[0][1] if lo else NAN, q - 3) if lo else float(np.nanmin(C.l[max(i - 3, 0):i + 1])) - .5
            out.append(opt_intent(s, m, K, 0, stop=max(min(st, q - 3), .05), tag="premium broke its swing high"))
    return _by_time(out)


def _toi(D, n=6):
    """open puts minus open calls at the opening ATM strike and n strikes each side, at the end of each 5-minute candle (yesterday's first when it is
    the same expiry) -> (line, number of candles of yesterday)"""
    K0 = D.atm(0, D.open); x = []; e = np.arange(4, 375, 5); Y = D.prev(1); off = 0
    for Z in ((Y,) if Y is not None and Y.near == D.near else ()) + (D,):
        ks, C, U = _oi(Z); w = abs(ks - K0) <= 50 * n; v = np.nansum(U[w][:, e], 0) - np.nansum(C[w][:, e], 0); v = np.where(np.isfinite(C[w][:, e]).any(0), v, np.nan)
        if Z is not D: off = len(v)
        else: v[e > D.upto] = np.nan
        x.append(v)
    return np.concatenate(x), off


def _v204(D, Q, pos, m): return "back at cost after the first target" if not pos.legs[0]["open"] and pos.price(1, m) <= pos.legs[1]["in"] else None


@strat("V204", "TOI line and Renko breakout on the ATM option (Mukta Dhamankar)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", box=.03), manage=_v204,
       notes="The TOI line is open puts minus open calls at the money and six strikes each side, every 5 minutes, with EMA 10 and 30. While it rises with EMA 10 "
             "above EMA 30 the ATM call is watched, while it falls with EMA 10 below, the put. On the option's 3% Renko chart from 1-minute prices, with "
             "its averages of 5, 10 and 20 bricks in rising order, the option is bought when a third rising brick or a later one clears the last swing high. "
             "Stop under the swing low; half at the option's next Camarilla pivot, half at the one after, stop to cost after the first.",
       filled="The three averages' lengths are not stated: 5, 10 and 20 bricks. 'One brick, two bricks, the third breaks out' is taken word for word. The software's "
              "total-OI line is rebuilt from the recorded open contracts. Where the option trades above all its pivots, or has no price of yesterday, 12% "
              "and 24% stand in (the example: 177 to 197). Hours and two trades a day are ours.")
def _(D, Q):
    if not np.isfinite(D.open): return []
    x, off = _toi(D); a, b = E.ema(x, 10), E.ema(x, 30); st = math.log(1 + Q["box"]); out = []
    for s in (1, -1):
        for K in _atms(D, "09:20", "14:45"):
            C = P.opt_chart(D, s, K, 0, 1)
            if C is None: continue
            B = _bricks(np.log(np.maximum(C.c, .05)), st); c = np.array([z[3] if z[1] > 0 else z[2] for z in B]); run = 0; Y = D.opt_prev(s, K, 0); piv = []
            if len(B) < 21: continue
            if Y is not None and np.isfinite(Y["c"]).any():
                h, l, z = float(np.nanmax(Y["h"])), float(np.nanmin(Y["l"])), float(Y["cf"][374]); piv = [z + k * (h - l) * 1.1 for k in (-1 / 2, -1 / 4, -1 / 6, -1 / 12, 1 / 12, 1 / 6, 1 / 4, 1 / 2)]
            for j, (i, z, lo, hi) in enumerate(B):
                run = run + 1 if j and B[j - 1][1] == z else 1; m = i - C.off
                if z < 0 or run < 3 or j < 20 or not T("09:20") <= m <= T("14:45") or K != D.atm(m): continue
                w = B[max(j - run - 19, 0):j - run + 1]; top = max(q[3] for q in w)
                if not hi > top + 1e-9 or B[j - 1][3] > top + 1e-9 and run > 3: continue
                if not c[j - 4:j + 1].mean() > c[j - 9:j + 1].mean() > c[j - 19:j + 1].mean(): continue
                t = off + (m + 1) // 5 - 1
                if t < 1 or not (s * (a[t] - b[t]) > 0 and s * (x[t] - x[t - 1]) > 0): continue
                p = float(C.c[i]); L = [q for q in piv if q > p * (1 + Q["box"])]; g = (L + [p * 1.12, p * 1.24])[:2] if len(L) != 1 else [L[0], L[0] * 1.12]
                out.append(opt_intent(s, m, K, 0, stop=min(math.exp(B[j - run + 1][2]) * .995, p - 1), tgt=g[0], ptgt2=g[1], tag="third brick broke out"))
    return _by_time(out)


def _push(o, a, b):
    """volume of the rising minutes minus volume of the falling ones, minutes a .. b of an option: stands in for order-flow delta"""
    d = np.sign(np.diff(o["cf"][max(a - 1, 0):b + 1])); v = np.nan_to_num(o["v"][max(a - 1, 0) + 1:b + 1]); return float(np.nansum(d * v))


@strat("V207", "VWAP close on NIFTY and option with positive delta (Dhan Tamil)", "buy",
       P=dict(maxn=2, t0="09:49", t1="14:45", chop=4, wick=.5),
       notes="From 9:50. A 5-minute NIFTY candle closes above VWAP and the next one closes above it again; in both the ATM call also closes above its own VWAP and more of "
             "its volume trades in rising minutes than in falling ones. The call is bought at the start of the next candle. A second candle with a large "
             "wick is skipped and the next clean one taken. Puts mirror it under VWAP. Stop 35 NIFTY points, target 70. No trade when NIFTY has crossed "
             "VWAP four times or more in the last hour.",
       filled="The order-flow delta is not recorded: the option's volume in rising minutes minus falling minutes stands in. The stop and the target are left to the "
              "viewer; the trader's own example is used (70 points expected, stop 35). 'Chops around VWAP' and 'a large wick' (half the candle) are given numbers by "
              "us. Of ATM and ITM the ATM strike is used.")
def _(D, Q):
    H = P.hist(D, 5); vw = vwap_arr(D); out = []; z = {i: np.sign(H.c[i] - vw[H.m[i]]) for i in H.today()}; ks = sorted(z); taken = 0
    for n, i in enumerate(ks):
        m = int(H.m[i]); s = int(z[i])
        if n < 2 or m < T("09:49") or not s or z[ks[n - 1]] != s: taken = taken if z[i] == taken else 0; continue
        if taken == s: continue
        r = [z[k] for k in ks[max(n - 12, 0):n + 1]]
        if sum(a != b for a, b in zip(r, r[1:])) >= Q["chop"]: continue
        w = (H.h[i] - max(H.o[i], H.c[i])) if s > 0 else (min(H.o[i], H.c[i]) - H.l[i])
        if w > Q["wick"] * P.rng(H, i): continue
        K = D.atm(m); o = D.opt(s, K, 0)
        if o is None: continue
        v = opt_vwap(o)
        if not (o["cf"][m] > v[m] and o["cf"][m - 5] > v[m - 5] and _push(o, m - 9, m) > 0): continue
        taken = s; out.append(I(D, s, m, D.Cf[m] - s * 35, pts=70, tag="second close beyond VWAP"))
    return out


def _v230(D, Q, pos, m):
    x = pos.x; o = _open(pos); K = pos.legs[0]["K"]
    if not o: return None
    p, a = pos.price(o[0], m), _avg(pos); n = len(pos.legs)
    if x.get("part"):
        if p <= a + 9: return "stop on the rest"
        if pos.pnl(m) >= Q["mtm"]: return "money target of the rest"
        c = D.Cf[m]
        if x["part"] == 1 and (m + 1) % 5 == 0 and pos.s * (c - vwap_arr(D)[m]) > 0 and len(o) > 1: x["part"] = 2; return [("close", i, "beyond VWAP") for i in o[:min(3, len(o) - 1)]]
        return None
    if p <= a - Q["sl"]: return "stop behind the last averaging level"
    if p >= a + 12: x["part"] = 1; return [("close", i, "away from break-even") for i in o[:min(2, len(o) - 1)]]
    last = x.get("last", pos.legs[0]["in"])
    if n < Q["lots"] and p <= last - Q["step"] and pos.s * _trending(D, m)[0] >= Q["diff"]: x["last"] = p; return [("open", pos.s, K, 1, 0, 1)]
    return None


@strat("V230", "Averaged option buying at a round number with trending OI (Shiva, Options Scalping)", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", diff=.4, step=12.5, lots=9, sl=21.0, near=60.0, mtm=126.0), manage=_v230,
       notes="NIFTY opens and trades within 60 points under a round hundred and is falling, and since the open 40% more calls than puts were added near the money "
             "with both strength dots: two lots of the ATM put are bought. One lot is added for every 12.5 points the premium falls, as long as the 40% is still "
             "there, up to nine lots. All out 21 points under the average price. At 12 points over the average two lots are sold, three more when NIFTY is below "
             "VWAP; the rest has its stop 9 points over the average and ends at a day's profit of Rs 8,200. Calls mirror it above a round hundred.",
       filled="The paid OI tool is rebuilt from contracts added at the money and three strikes each side. Stop and steps are the trade shown: average 136, stop 115, "
              "later 145, a lot for every 10 or 15 points. 'Below 24,000' becomes any round hundred within 60 points; how far over break-even the first lots "
              "leave is ours (12 points). One such position a day, as the trader does not trade again to lift the profit. Supertrend is shown but has no "
              "rule. The strike is ATM. The call side is our mirror.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    if not np.isfinite(D.open): return []
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); c = H.c[i]; s = 1 if c > D.open else -1; R = math.floor(D.open / 100) * 100 if s > 0 else math.ceil(D.open / 100) * 100
        if not (abs(D.open - R) <= Q["near"] and 0 < s * (c - R)) or P.color(H, i) != s: continue
        d, dots = _trending(D, m)
        if s * d >= Q["diff"] and dots == 2: K = D.atm(m); out.append(legs_intent(m, [(s, K, 1, 0, 1)] * 2, dir=s, tag="round number and trending OI"))
    return out


# ------------------------------------------------------------------------------------------------------ part 3
def _v262(D, Q, pos, m):
    g = pos.legs[0]; o = D.opt(pos.s, g["K"], 0); return "under the option's VWAP" if o is not None and pos.price(0, m) <= opt_vwap(o)[m] - Q["below"] else None


@strat("V262", "The option's VWAP as the buyer's stop line (Learning Markets With Manish)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", below=7.0), manage=_v262,
       notes="1-minute charts of the ATM call and put with their own VWAP. When an option that was under its VWAP has closed above it three minutes in a row, it is "
             "bought. It is held as long as it trades above its VWAP and sold when it is 7 points below. When it is back above, it is bought again, at "
             "most three times a day. No target: it is out at 15:15 at the latest.",
       filled="The buyer's side is played; the seller's stop line is only the other half of the same idea. No trigger is given beyond 'keeps closing above': three "
              "closes in a row. The stop of 10 to 20 points was named for Bank Nifty options; the middle, 15, is 7 points for NIFTY options, "
              "which cost about half as much. ATM strike and hours are ours.")
def _(D, Q):
    out = []
    for K in _atms(D, "09:20", "14:45"):
        for s in (1, -1):
            o = D.opt(s, K, 0)
            if o is None: continue
            with np.errstate(invalid="ignore"): up = o["cf"] > opt_vwap(o)
            for m in _when(D, K):
                if up[m - 2:m + 1].all() and not up[m - 3]: out.append(opt_intent(s, m, K, 0, tag="three closes above its VWAP"))
    return _by_time(out)


def _crossings(D, m, back=60):
    """how often NIFTY changed the side of its VWAP in the last `back` minutes, at the ends of its 5-minute candles"""
    vw = vwap_arr(D); q = np.arange(max((m - back) // 5 * 5 + 4, 4), m + 1, 5); z = np.sign(D.Cf[q] - vw[q]); return int((z[1:] != z[:-1]).sum())


@strat("V267", "VWAP pullback with data checklist and rejection candle (Nitin Murarka)", "buy",
       P=dict(maxn=2, t0="10:15", t1="14:45", rr_t=2.0, tol=.0004, chop=3),
       notes="From 10:15. NIFTY is above a rising VWAP, there are more open puts than calls, more NIFTY shares rise than fall, banks, IT and oil are all up and the "
             "ATM call is above its own VWAP. NIFTY then comes back to VWAP and a 5-minute candle closes away from it again: buy the call. The mirror buys the "
             "put. Stop behind the swing at VWAP (10 to 40 points), target twice the risk; also out when two 5-minute candles in a row close on "
             "the wrong side of VWAP. No trade when NIFTY has crossed VWAP three times in the last hour.",
       filled="Futures and their VWAP are not recorded: NIFTY's own average price of the day stands in, and NIFTY's 50 shares for the market's breadth. The trader names "
              "1.5 and 1 for the put-call ratio; 1 is used for both sides. No target is stated, and what counts as crossing 'repeatedly' neither: both are "
              "ours. The moving average has no length and is left out. At most two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); vw = vwap_arr(D); out = []; z = np.array([H.c[i] - vw[H.m[i]] for i in range(H.off, H.off + H.n)])
    for i in H.today("10:14", "14:45"):
        m = int(H.m[i]); v = vw[m]; s = 1 if H.c[i] > v else -1
        if s * (v - vw[m - 15]) <= 0 or not P.rejection(H, i, v, s, Q["tol"] * v) or _crossings(D, m) >= Q["chop"]: continue
        up, dn = D.breadth(m); sec = D.sectors(m); o = D.opt(s, D.atm(m), 0)
        if s * (up - dn) <= 0 or any(s * sec.get(k, 0) <= 0 for k in ("bank", "it", "oil")) or o is None or not o["cf"][m] > opt_vwap(o)[m] or not s * (_pcr(D, m) - 1) > 0: continue
        with np.errstate(invalid="ignore"): w = s * z < 0
        w[1:] = w[1:] & w[:-1]; st = P.stop_by(D, s, m, float(np.nanmin(H.l[i - 2:i + 1]) if s > 0 else np.nanmax(H.h[i - 2:i + 1]))); w[:i - H.off + 2] = False
        out.append(I(D, s, m, st, rr=Q["rr_t"], sig=sig_from(D, 5, w), tag="rejection at VWAP"))
    return out


@strat("V278", "Renko box colour with the 10/30 EMA (Trade With Dr Devendra)", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", size=15.0),
       notes="NIFTY in Renko boxes of 15 points, one tenth of the 150-point daily box. When the box turns green and EMA 10 is above EMA 30 on the 5-minute chart, the "
             "ATM call is bought; red with EMA 10 below, the ATM put. If the colour turned first, the entry comes when the averages follow. The option is "
             "held until the box changes colour or the averages cross back. First stop behind the last boxes, 10 to 40 NIFTY points.",
       filled="The paid engine is hidden; its boxes and its 10/30 cross are built as described. The averages are drawn on 5-minute candles (1 to 5 minutes were named). "
              "No stop is given: the one behind the last three boxes is ours, as are the ATM strike, the hours and three trades a day. The free "
              "Supertrend shown next to it is played in V164-3.")
def _(D, Q):
    d, run, turn = P.renko(D, Q["size"]); H = P.hist(D, 5); a, b = H.ind("ema", 10), H.ind("ema", 30); g = np.zeros(375, int); B, off = _nifty_bricks(D, Q["size"]); out = []
    for i in range(H.off - 1, H.off + H.n):
        if np.isfinite(a[i]) and np.isfinite(b[i]): g[max(H.m[i], 0):] = int(np.sign(a[i] - b[i]))
    ok = np.where(d == g, d, 0); ok[max(D.upto, 0) + 1:] = 0; k = 0
    for m in range(T("09:20"), min(T("14:45"), D.upto) + 1):
        s = int(ok[m])
        if not s or ok[m - 1] == s: continue
        x = [q for q in B[-400:] if q[0] - off <= m][-3:]; lv = min(q[2] for q in x) if s > 0 else max(q[3] for q in x); sg = ok != s; sg[:m + 1] = False
        out.append(I(D, s, m, P.stop_by(D, s, m, lv), sig=sg, tag="box colour and averages agree"))
    return out


def _flips(D, tf=5):
    """turns of Supertrend (10, 3) today: [(index, side)] and the line"""
    H = P.hist(D, tf); ln, dr = H.ind("st", 10, 3.0); return H, ln, [(i, int(dr[i])) for i in H.today() if np.isfinite(dr[i - 1]) and dr[i] != dr[i - 1]]


@strat("V280-3", "Fake buy or sell signal, entry on the retracement (Parthasarathy R S)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", back=75, rr_t=2.0),
       notes="Supertrend (10, 3) on 5-minute NIFTY gives the buy and sell signals. When no later candle closes below a sell signal's candle and one then closes above its "
             "high, the signal was fake and marks a bottom. When the price comes back to that high and a candle closes green above it, the ATM call is bought. "
             "A fake buy signal, mirrored, buys the put. Stop just beyond that border (10 to 40 NIFTY points), target twice the risk.",
       filled="Fortune Signals is paid and its rule hidden: Supertrend stands in. The trader shows the hourly chart but says any time works; 5 minutes is "
              "used so that it is a day trade. A signal is watched for one session's length. Stop and target were not given: ours. Two trades a day at most.")
def _(D, Q):
    H = P.hist(D, 5); dr = H.ind("st", 10, 3.0)[1]; out = []
    for q in range(max(H.off - Q["back"], 1), H.off + H.n):
        if not (np.isfinite(dr[q]) and np.isfinite(dr[q - 1])) or dr[q] == dr[q - 1]: continue
        s = -int(dr[q]); lv, far = (H.h[q], H.l[q]) if s > 0 else (H.l[q], H.h[q])
        b = next((i for i in range(q + 1, min(q + Q["back"], len(H.c))) if s * (H.c[i] - lv) > 0 or s * (H.c[i] - far) < 0), None)
        if b is None or not s * (H.c[b] - lv) > 0: continue
        r = P.retest_at(H, float(lv), s, b)
        if r is not None and r >= H.off: m = int(H.m[r]); out.append(I(D, s, m, P.stop_by(D, s, m, float(lv)), rr=Q["rr_t"], tag="fake signal, back at its border"))
    return _by_time(out)


@strat("V301-2", "Low-VIX trap: two closes through the opening zone (Saransh)", "buy",
       P=dict(maxn=3, vix_max=15.0, t0="09:23", t1="10:30", n=3),
       notes="Only with India VIX up to 15, on 3-minute NIFTY until 10:30. After a gap up the first three candles are the zone where buyers sit; without a gap it is a supply "
             "zone from the days before into which a strong green candle has run. When two candles in a row close below the zone, the buyers are trapped: buy the ATM "
             "put. Stop at the top of the zone, target the next level below. The mirror at the bottom buys the call. One trade a day, up to "
             "three on the expiry day.",
       filled="The zones and the trap mark come from an invite-only indicator: the opening candles after a gap, and small-candle zones left by a strong move, stand in; "
              "'major buying' is a strong candle into the zone. The stop is held between 10 and 80 NIFTY points. How the lower zone is drawn is not told: the "
              "next support at least as far away as the stop. It rests whenever VIX is above 15.")
def _(D, Q):
    H = P.hist(D, 3); g = P.gap_kind(D); o = H.off; Z = []; out = []
    if D.upto < 8: return []
    if g: Z.append((-g, float(np.nanmin(H.l[o:o + Q["n"]])), float(np.nanmax(H.h[o:o + Q["n"]])), o + Q["n"], False))
    else:
        for s in (1, -1): Z += [(s, lo, hi, o, True) for lo, hi, q in P.zones(H, o - 1, s)[:4]]
    for s, lo, hi, a, need in Z:
        ran = not need; edge, top = (hi, lo) if s > 0 else (lo, hi)
        for i in H.today("09:17", "10:30"):
            if not ran and P.strong(H, i) == -s and H.h[i] >= lo and H.l[i] <= hi: ran = True
            if i < a + 1 or not ran: continue
            if s * (H.c[i] - edge) > 0 and s * (H.c[i - 1] - edge) > 0 and s * (H.c[i - 2] - edge) <= 0:
                m = int(H.m[i]); st = P.stop_by(D, s, m, top, most=80); out.append(I(D, s, m, st, tgt=_next(D, s, m, st), tag="two closes through the zone"))
    out = _by_time([x for x in out if D.vix[x["m"]] <= 15 and T("09:23") <= x["m"] <= T("10:30")]); return out if D.is_exp else out[:1]


def _v303(D, Q, pos, m):
    s, x = pos.s, pos.x; o = _open(pos); vw = vwap_arr(D)[m]; c = D.Cf[m]
    if (m + 1) % 5 == 0 and s * (c - vw) < -Q["beyond"]: return "closed beyond VWAP"
    if not o: return None
    p, a = pos.price(o[0], m), _avg(pos); K = pos.legs[0]["K"]; k = x.get("sold", 0); x["best"] = max(x.get("best", 0), p)
    if k and len(o) == 1: return "trailing stop on the last lot" if p <= x["best"] * (1 - Q["give"]) else None
    if p >= a * (1 + Q["book"] * (k + 1)):
        x["sold"] = k + 1; return [("close", o[0], "one lot booked")] if len(o) > 1 else None
    if not k and not x.get("even") and m - pos.m0 >= Q["slow"] and p >= a: x["even"] = 1; return [("close", i, "no momentum, part out at cost") for i in o[:len(o) // 2]] if len(o) > 1 else "no momentum, out at cost"
    if k or x.get("even") or not x.get("st"):
        if not x.get("st"): x["st"] = float(P.hist(D, 5).ind("st", 10, 3.0)[0][P.at(P.hist(D, 5), m)])
        return None
    lo = D.L[m] if s > 0 else D.H[m]
    for name, lv, n in (("mid", (x["st"] + vw) / 2, 1), ("low", vw + s * 3, 2)):
        if not x.get(name) and s * (lo - lv) <= 0: x[name] = 1; return [("open", s, K, 1, 0, 1)] * n
    return None


@strat("V303", "Supertrend and VWAP pullback with trending OI, averaged (Shiva)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:29", diff=.4, move=1.5, beyond=5.0, book=.08, give=.05, slow=50), manage=_v303,
       notes="5-minute NIFTY above its VWAP with Supertrend (10, 3) up; since the open 40% more puts than calls were added and the last half hour agrees (two dots). After a "
             "strong move the price falls back to Supertrend: one lot of the ATM call at once, one more half-way to VWAP, two more at VWAP. With a weaker OI "
             "lead a call is bought only after a strong or engulfing green candle at VWAP. Out when a candle closes 5 points beyond VWAP. Lots are sold one by one for every 8% gained, the last "
             "trails 5%; after 50 slow minutes half leaves at cost. Puts mirror it.",
       filled="The OI tool is rebuilt from the contracts added at the money and three strikes each side. Supertrend's settings, the chart, the ATM strike, 'a strong move' "
              "(1.5 average candles away from Supertrend) and the 8% and 5% steps, taken from the same trader's V162-2, are ours. The four lots are those of the "
              "trade shown. No new trade from 14:30.")
def _(D, Q):
    H = P.hist(D, 5); ln, dr = H.ind("st", 10, 3.0); vw = vwap_arr(D); out = []
    for m in range(T("09:30"), min(T("14:29"), D.upto) + 1):
        i = P.at(H, m); s = int(dr[i]) if np.isfinite(dr[i]) else 0
        if not s or not np.isfinite(D.L[m]) or s * (D.C[m] - vw[m]) <= 0: continue
        far = np.nanmax(H.h[i - 11:i + 1]) if s > 0 else np.nanmin(H.l[i - 11:i + 1]); K = D.atm(m); tag = None
        if s * ((D.L[m] if s > 0 else D.H[m]) - ln[i]) <= 3 and s * (ln[i] - vw[m]) > 0 and s * (far - ln[i]) >= Q["move"] * H.atr(i):
            d, dots = _trending(D, m); tag = "at Supertrend with 40% OI" if s * d >= Q["diff"] and dots == 2 else None
        elif H.m[i] == m and (P.strong(H, i) == s or P.engulf(H, i) == s) and P.rejection(H, i, vw[m], s, 3) and 0 < s * _trending(D, m)[0] < Q["diff"]: tag = "strong rejection at VWAP"
        if tag: out.append(legs_intent(m, [(s, K, 1, 0, 1)], dir=s, tag=tag))
    return out


def _v305(D, Q, pos, m):
    if (m + 1) % 5: return None
    C = P.opt_chart(D, pos.s, pos.legs[0]["K"], 0, 5); return "the option's RSI above 75" if C is not None and C.ind("rsi", 14)[P.at(C, m)] > Q["hot"] else None


def _beyond_vwap(S, j, s):
    """a stock's price stands beyond its own VWAP on side s at the end of 5-minute candle j"""
    if S is None or not np.isfinite(S["c"][j]): return False
    v = np.nan_to_num(S["v"][:j + 1]); tp = np.nan_to_num((S["h"] + S["l"] + S["c"])[:j + 1] / 3); return bool(v.sum() > 0 and s * (S["c"][j] - (tp * v).sum() / v.sum()) > 0)


@strat("V305", "Top-down: PCR, strongest sector, VWAP and RSI (Kshitij Gandhi)", "buy",
       P=dict(days="no_exp", maxn=2, t0="10:30", t1="14:45", ratio=1.5, lo=50.0, hi=70.0, hot=75.0), manage=_v305,
       notes="Not on expiry day, not before 10:30. Since the open at least 1.5 puts were added near the money for every call. The three best NIFTY shares of the strongest "
             "sector trade above their VWAP, and so does NIFTY; the ATM call trades above its own VWAP and its RSI is between 50 and 70: buy the call. "
             "The mirror with the weakest sector buys the put. Out when the option's RSI goes above 75; stop just beyond NIFTY's VWAP, 10 to 40 "
             "points away.",
       filled="Share options are not recorded: the sector and its shares are the condition, NIFTY's option is bought. The paid ranking is replaced by the average change "
              "of each sector's NIFTY shares today. The ratio of all open contracts almost never reaches 1.5, so the contracts added since the open are "
              "compared. Stop, 5-minute chart for RSI and two trades a day are ours. The big-strike check has no rule and is left out.")
def _(D, Q):
    H = P.hist(D, 5); vw = vwap_arr(D); out = []
    for i in H.today("10:30", "14:45"):
        m = int(H.m[i]); s = 1 if H.c[i] > vw[m] else -1; K = D.atm(m); C = P.opt_chart(D, s, K, 0, 5)
        if C is None: continue
        j = P.at(C, m); r = C.ind("rsi", 14)[j]
        if not (Q["lo"] <= r <= Q["hi"] and C.c[j] > C.ind("vwap")[j]): continue
        x = _new_pcr(D, m)
        if not (x >= Q["ratio"] if s > 0 else x <= 1 / Q["ratio"]): continue
        sec = {k: v for k, v in D.sectors(m).items() if k != "other"}
        if not sec: continue
        k = (max if s > 0 else min)(sec, key=sec.get); mv = D.moves(m); top = sorted((n for n in E.SECTORS[k] if n in mv), key=lambda n: -s * mv[n])[:3]
        if s * sec[k] <= 0 or not all(_beyond_vwap(D.stk(n), (m + 1) // 5 - 1, s) for n in top): continue
        out.append(I(D, s, m, P.stop_by(D, s, m, vw[m]), tag=f"strongest sector {k}" if s > 0 else f"weakest sector {k}"))
    return out


def _v313(D, Q, pos, m):
    g = pos.legs; x = pos.x
    if x.get("safe") or not g[0]["open"]: return None
    debit = -pos.credit
    if debit <= 0 or pos.pnl(m) < Q["lock"] * debit: return None
    p0 = pos.price(0, m); Ks = list(range(g[0]["K"] + 50 * pos.s, g[1]["K"], 50 * pos.s)); best = None
    for K in Ks:
        p = P.prem(D, pos.s, K, m, g[0]["e"])
        if p == p and D.quoted(pos.s, K, m, g[0]["e"]):
            best = K
            if debit - p0 + p <= 0: break
    if best is None: return None
    x["safe"] = 1; return [("close", 0, "bought leg moved closer"), ("open", pos.s, best, 1, g[0]["e"], 1)]


@strat("V313-1", "Hourly 21 EMA and three-candle break, debit spread (PaisaToBanega)", "hedged",
       P=dict(maxn=1, t0="09:20", t1="15:00", width=200, ratio=.27, lock=.28), manage=_v313,
       notes="Hourly NIFTY. After a candle has closed across the 21 EMA, three more candles form. When the price passes their highest high while still above the average, "
             "the ATM call is bought and the call 200 points higher sold; under the average the break of their low does the same with puts. If the spread costs "
             "more than about a quarter of its width, both strikes move further out. No stop: the price paid is the risk. When the profit reaches 28% of it, the bought leg is moved closer to the sold "
             "one so that hardly anything can be lost, and the rest is held: five sessions, or to the expiry.",
       filled="The expiry '5 to 6 days out' is this week's with four or more sessions left, else next week's. The profit to lock at, 2 to 2.5% of the capital with 8% at risk, "
              "is 28% of the price paid. The entry fires when the price passes the border, not at a candle's close. The optional exit at a 4% loss is not used. It "
              "does not trade every week.")
def _(D, Q):
    H = P.hist(D, 60, 12); e = H.ind("ema", 21); n = len(H.c); z = np.where(np.isfinite(H.c) & np.isfinite(e), np.sign(H.c - e), 0); out = []; X = [i for i in range(1, n) if z[i] and z[i - 1] and z[i] != z[i - 1]]
    for k, x in enumerate(X):
        nx = X[k + 1] if k + 1 < len(X) else n; s = int(z[x])
        if nx <= x + 3 or x + 3 >= n or not np.isfinite(H.c[x + 1:x + 4]).all() or nx < H.off: continue
        lv = float(H.h[x + 1:x + 4].max() if s > 0 else H.l[x + 1:x + 4].min()); old = slice(x + 4, max(H.off, x + 4))
        if (H.h[old] > lv).any() if s > 0 else (H.l[old] < lv).any(): continue
        m = _hit(D.H if s > 0 else D.L, lv, s, H.m[x + 3] + 1 if x + 3 >= H.off else 0, H.m[nx] if nx < n else T("15:00"))
        if m is None: continue
        ex = 0 if D.dte >= 4 else 1; pick = None
        for a in (0, 50, 100, 150):
            K1 = D.atm(m) + s * a; K2 = K1 + s * Q["width"]
            if not (D.quoted(s, K1, m, ex) and D.quoted(s, K2, m, ex)): continue
            pick = (K1, K2)
            if P.prem(D, s, K1, m, ex) - P.prem(D, s, K2, m, ex) <= Q["ratio"] * Q["width"]: break
        if pick: out.append(legs_intent(m, [(s, pick[0], 1, ex), (s, pick[1], -1, ex)], dir=s, carry=5, tag="three-candle break"))
    return _by_time(out)


@strat("V313-2", "An instalment at every 5.5% fall or at the 21 EMA (PaisaToBanega)", "buy",
       P=dict(expiry="next", maxn=1, t0="09:20", t1="15:00", step=.055, look=250, quiet=5),
       notes="An instalment, one lot of next week's ATM call, is bought each time NIFTY has fallen another 5.5% from its top of the last year, and also when it touches its "
             "daily 21 EMA from above for the first time in five sessions. There is no stop and no sale rule: each instalment is held to its option's expiry. "
             "Instalments may stand next to each other. This is a rare trade: some weeks have none.",
       filled="Taught for buying and keeping ETFs, which are not recorded here: a NIFTY call stands in, so an instalment ends with its expiry instead of being kept "
              "for years. The middle of 5 to 6% is used. Pledging the units for margin has no counterpart. Only NIFTY is played, not the three to five ETFs. "
              "The chart of the average is taken as daily.")
def _(D, Q):
    d = D.daily_series(Q["look"])
    if len(d) < 60 or not np.isfinite(D.open): return []
    t = int(np.nanargmax(d[:, 1])); top = float(d[t, 1]); low = float(np.nanmin(d[t:, 2])); out = []
    for k in range(1, 8):
        lv = top * (1 - Q["step"] * k)
        if low > lv:
            m = _hit(D.L, lv, -1, 0, T("15:00"))
            if m is not None: out.append(I(D, 1, max(m, T("09:20")), overlap=True, carry="expiry", tag=f"{5.5 * k:.1f}% under the top"))
            break
    e = E.ema(d[:, 3], 21)
    if (d[-Q["quiet"]:, 2] > e[-Q["quiet"]:]).all():
        m = _hit(D.L, float(e[-1]), -1, 0, T("15:00"))
        if m is not None: out.append(I(D, 1, max(m, T("09:20")), overlap=True, carry="expiry", tag="first touch of the 21 EMA"))
    return _by_time(out)


@strat("V330", "Two levels agree after 11:30, with divergence (Learn With Mishan)", "buy",
       P=dict(maxn=1, t0="11:30", t1="14:45", near=12.0, run=50.0, taps=8, sl=10.0, tp=25.0),
       notes="Only after 11:30, on 3-minute NIFTY. The day has made a fall of at least 50 points and pulls back: where 0.5 or 0.7 of that fall lies within 12 points of a round "
             "hundred or an old swing level, a candle that touches the zone and closes back down buys two lots of the ATM put, if NIFTY is at least as high as at an earlier high "
             "of that pullback while RSI is lower or the put has not become cheaper. The mirror after a rise buys the call. Stop 10, target 25 points of premium. "
             "A level touched eight times is skipped. One trade a day.",
       filled="The paid level indicator is hidden: Fibonacci plus round or swing levels, both named in the video, stand in. RSI 14, 3-minute candles and the ATM strike are ours. "
              "'The option is straight while the index is crooked' is read as: the option does not confirm the index's new extreme. Only a put trade was shown; the call side "
              "mirrors it.")
def _(D, Q):
    H = P.hist(D, 3); r = H.ind("rsi", 14); out = []; a = H.off
    for i in H.today("11:30", "14:45"):
        m = int(H.m[i])
        for s in (1, -1):
            x = H.h[a:i + 1] if s > 0 else -H.l[a:i + 1]; t = a + int(np.nanargmax(x)); base = float(np.nanmin(H.l[a:t + 1]) if s > 0 else np.nanmax(H.h[a:t + 1])); top = float(H.h[t] if s > 0 else H.l[t])
            if i - t < 3 or abs(top - base) < Q["run"] or P.color(H, i) != s: continue
            W = [w for w in P.last_swings(H, i, -s, 3, 2, True) if w[0] >= t]; far = H.l[i] if s > 0 else H.h[i]; o = D.opt(s, D.atm(m), 0)
            if not any(s * (far - px) < 3 and (s * (r[i] - r[q]) > 0 or (o is not None and o["cf"][m] >= o["cf"][int(H.m[q])])) for q, px in W): continue
            F = [P.fib(base, top, f) for f in (.5, .7)]; L = [q for q in P.sr(D, m, own=False) if min(abs(q - f) for f in F) <= Q["near"]]
            lv = next((q for q in L if P.rejection(H, i, q, s, 3) and sum((H.l[j] <= q <= H.h[j]) and not (H.l[j - 1] <= q <= H.h[j - 1]) for j in range(a + 1, i + 1)) < Q["taps"]), None)
            if lv is None: continue
            out.append(I(D, s, m, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], lots=2, tag=f"levels agree at {lv:.0f}")); break
    return out


def _v340(D, Q, pos, m):
    if m != T("15:14"): return None
    e = daily_ind(D, "ema", 50); c = D.Cf[m]; e += (c - e) * 2 / 51; return "the day closed across the 50 EMA" if pos.s * (c - e) < 0 else None


@strat("V340-2", "Golden and death cross, held until a day closes across the 50 EMA (Learning Markets With Manish)", "buy",
       P=dict(expiry="next", maxn=1, t0="09:20", t1="09:45"), manage=_v340,
       notes="Daily NIFTY. While EMA 50 is above EMA 200 (golden cross) and the last day closed above EMA 50, the trader is long: next week's ATM call is bought at 9:20 and "
             "held to its expiry, then the next one is bought. While EMA 50 is under EMA 200 and the last day closed under EMA 50, the same with puts. It is sold "
             "when a day closes on the wrong side of EMA 50. No other stop, no target.",
       filled="Taught for futures and shares over months: options of next week's expiry, bought again after each expiry, stand in. No rule for the first entry is given: the "
              "morning after a close on the right side. When the two averages and the price disagree nothing is held, which can last for weeks. The hourly chart and the "
              "20-day average of the short seller are only mentioned.")
def _(D, Q):
    if D.ix < 201 or not np.isfinite(D.open): return []
    a, b = daily_ind(D, "ema", 50), daily_ind(D, "ema", 200); s = 1 if a > b else -1
    return [I(D, s, T("09:20"), carry="expiry", tag="golden cross phase" if s > 0 else "death cross phase")] if s * (D.PC - a) > 0 else []


def _vwap_break(H, vw, i, s):
    """5-minute candle i closes through the day's average price in direction s and in its own colour"""
    return P.color(H, i) == s and s * (H.c[i] - vw[H.m[i]]) > 0 and i > H.off and s * (H.c[i - 1] - vw[H.m[i - 1]]) <= 0


def _line_zone(D, m, side, tfs=(15,)):
    """trend lines of the swing highs (side 1, falling) or lows (side -1, rising) on some charts, read at minute m"""
    out = []
    for tf in tfs:
        H = P.hist(D, tf, 6); t = P.trendline(H, P.at(H, m), side, 2, rise=side < 0)
        if t: out.append(t[0])
    return out


@strat("V345", "Call on a VWAP break at trend-line support (Prajwaltrades01)", "buy",
       P=dict(side="call", maxn=2, t0="09:20", t1="14:45", near=.001, back=6),
       notes="Calls only. The daily and the weekly trend are up. On the 15-minute chart there is a rising trend line under the swing lows, or a support. When NIFTY has "
             "been within 0.1% of it during the last half hour and a 5-minute candle then closes up through the day's average price, the ATM call is bought at that "
             "close. Stop under the zone or the candle, 10 to 40 NIFTY points; target the next level above.",
       filled="NIFTY futures and their VWAP are not recorded: NIFTY's own average price of the day stands in. The line was drawn by hand: the last two swing lows, or the marked "
              "supports. Stop and target were not stated. 'Daily up' is yesterday's close above its 20-day average, 'weekly up' above last week's close. "
              "The put side is played in V476.")
def _(D, Q):
    if P.day_view(D) != 1 or not D.PC > P.week_ohlc(D, 2 if D.wd == 0 else 1)[3]: return []
    H = P.hist(D, 5); vw = vwap_arr(D); out = []
    for i in H.today("09:20", "14:45"):
        if not _vwap_break(H, vw, i, 1): continue
        m = int(H.m[i]); lo = float(np.nanmin(H.l[max(i - Q["back"] + 1, H.off):i + 1])); L = [x for x in _line_zone(D, m, -1) + P.sr(D, m, rounds=False) if x < H.c[i] and abs(lo - x) <= Q["near"] * x]
        if L: st = P.stop_by(D, 1, m, min(lo, min(L))); out.append(I(D, 1, m, st, tgt=_next(D, 1, m, st), tag="VWAP break at support"))
    return out


def _v347(D, Q, pos, m): return "sideways, out with the profit" if m - pos.m0 >= Q["wait"] and pos.pnl(m) > 0 else None


@strat("V347", "Sell the call at the top or the put at the bottom, one a day (Being Trader)", "sell",
       P=dict(maxn=2, t0="09:20", t1="14:45", goal=55.0, wait=95), manage=_v347,
       notes="In a falling market, when a 5-minute candle touches a marked resistance and closes back down, the ATM call is sold; in a rising market the ATM put at a support. "
             "Target 55 NIFTY points, stop 10 to 40 points beyond the level. If the trade is still in profit after 95 minutes without reaching the target, it is closed. One "
             "trade a day; only after a stop there is one recovery trade with twice the target.",
       filled="The entry rule and the levels are only shown, not told: yesterday's levels, swing points and round hundreds with a rejection candle stand in, and the 15-minute "
              "average with yesterday's close gives the view. The stop is ours. 55 is the middle of '50 to 60 points', 95 minutes the time in the trade shown "
              "(9:22 to 11:00). Its tighter trailing is not described.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); s = P.view(D, m)
        if not s or P.color(H, i) != s: continue
        lv = next((x for x in P.sr(D, m) if P.rejection(H, i, x, s)), None)
        if lv is None: continue
        c = float(D.Cf[m]); st = P.stop_by(D, s, m, min(lv, H.l[i]) if s > 0 else max(lv, H.h[i])); L = [(-s, D.atm(m), -1, 0)]
        for k, more in ((2, {"after": "stop"}), (1, {})): out.append(legs_intent(m, L, dir=s, ref=c, istop=st, itgt=c + s * k * Q["goal"], max_wins=1, tag="recovery trade" if k > 1 else "rejected at the level", **more))
    return out


@strat("V353", "VWAP break above a resistance (Prajwaltrades01)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45"),
       notes="The 30-minute and the hourly chart are in an uptrend. The last swing high of the 15-minute chart before today is the resistance. Once NIFTY opens above it "
             "or a 15-minute candle closes above it, the first 5-minute candle from 9:30 on that closes up through the day's average price buys the ATM call. Stop under "
             "that candle, 10 to 40 NIFTY points, target the next level. The mirror under a support in a downtrend buys the put.",
       filled="NIFTY futures and their VWAP are not recorded: NIFTY's own average price of the day stands in. Uptrend means above the 20-period average on both charts; the shrinking "
              "swings are judged by eye and left out. Stop, target and strike were not stated. The put side is not mentioned; the method works both ways, so it "
              "is mirrored.")
def _(D, Q):
    A, H = P.hist(D, 15, 6), P.hist(D, 5); vw = vwap_arr(D); out = []
    if not np.isfinite(D.open): return []
    for s in (1, -1):
        L = P.last_swings(A, A.off - 1, s, 1, 3)
        if not L: continue
        lv = L[0][1]; ok = 0 if s * (D.open - lv) > 0 else next((int(A.m[i]) for i in A.today() if s * (A.c[i] - lv) > 0), None)
        if ok is None: continue
        for i in H.today("09:30", "14:45"):
            m = int(H.m[i])
            if m <= ok or not _vwap_break(H, vw, i, s) or not all(s * (H.c[i] - (h := P.hist(D, tf, 12)).ind("ema", 20)[P.at(h, m)]) > 0 for tf in (30, 60)): continue
            st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); out.append(I(D, s, m, st, tgt=_next(D, s, m, st), tag="level and VWAP broken"))
    return _by_time(out)


def _v360(D, Q, pos, m):
    r = abs(pos.ref - pos.x.setdefault("st", pos._p["it"]["istop"])); h = D.H[m] if pos.s > 0 else D.L[m]
    return [("close", k, f"target {k + 1}") for k in _open(pos) if pos.s * (h - pos.ref) >= (k + 1) * r] or None


@strat("V360", "Nifty Sniper scalp signal with TP1 to TP3 (Trading Charts)", "buy",
       P=dict(maxn=3, t0="09:19", t1="14:45"), manage=_v360,
       notes="5-minute NIFTY. When Supertrend (10, 3) turns up, three lots of the ATM call are bought at the start of the next candle; when it turns down, three lots of the "
             "ATM put. The stop is the Supertrend line at the signal. One lot is sold at one, one at two and one at three times that distance. If the opposite "
             "signal comes first, the position is closed and turned round.",
       filled="How the paid Nifty Sniper finds its signals, its stop and its three targets is not told: Supertrend's turns and its line stand in, and the targets are 1, 2 and 3 "
              "times the risk. A third at each target is ours. VWAP bands, opening range and zones are on the chart but have no rule. Three "
              "trades a day at most.")
def _(D, Q):
    H, ln, F = _flips(D); out = []
    for i, s in F:
        m = int(H.m[i]); g = np.zeros(375, bool); c = float(D.Cf[m])
        for q, z in F:
            if q > i and z == -s: g[int(H.m[q])] = True
        if s * (c - ln[i]) >= 5: out.append(legs_intent(m, [(s, D.atm(m), 1, 0, 1)] * 3, dir=s, ref=c, istop=float(ln[i]), sig=g, tag="scalp buy" if s > 0 else "scalp sell"))
    return out


@strat("V451", "Theta Gainers' intraday indicator (Theta Gainers)", "buy",
       P=dict(maxn=3, t0="09:19", t1="14:45"),
       notes="5-minute NIFTY. When Supertrend (10, 3) turns up, the ATM call is bought; when it turns down, the ATM put. The position is held until the opposite signal or "
             "15:15. A first stop stands 10 to 40 NIFTY points beyond the signal candle. At most three trades a day. This is a placeholder: the video gives "
             "no rule at all.",
       filled="Nothing is spoken about entry, stop, exit, strike or chart: the signal comes from the trader's own indicator. By our house rule for hidden buy and sell signals, "
              "Supertrend (10, 3) on 5 minutes stands in, with our usual stop and hours. The results say nothing about the trader's own system. Sensex has "
              "no data here.")
def _(D, Q):
    H, ln, F = _flips(D); out = []
    for i, s in F:
        m = int(H.m[i]); g = np.zeros(375, bool)
        for q, z in F:
            if q > i and z == -s: g[int(H.m[q])] = True
        out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), sig=g, tag="buy signal" if s > 0 else "sell signal"))
    return out


@strat("V476", "Put on a VWAP breakdown at a falling trend line (Prajwaltrades01)", "buy",
       P=dict(side="put", maxn=2, t0="09:20", t1="14:45", near=.001, back=6, early=5.0),
       notes="Puts only. Falling trend lines over the last two swing highs are drawn on the 5-minute, 15-minute and hourly charts. When NIFTY opens at or touches one of them "
             "(within 0.1%, during the last half hour) and a 5-minute candle then closes down through the day's average price, the ATM put is bought. Stop above the zone or the "
             "candle, 10 to 40 NIFTY points. Target 5 points before the next support.",
       filled="The lines were drawn by hand: the last two swing highs of each chart stand in. The VWAP break is read as a candle close; futures volume is not recorded, so it is "
              "NIFTY's average price of the day. No stop is given: ours. The head and shoulders, the gap and the trapped buyers are only described and are "
              "not used.")
def _(D, Q):
    H = P.hist(D, 5); vw = vwap_arr(D); out = []
    for i in H.today("09:20", "14:45"):
        if not _vwap_break(H, vw, i, -1): continue
        m = int(H.m[i]); hi = float(np.nanmax(H.h[max(i - Q["back"] + 1, H.off):i + 1])); L = [x for x in _line_zone(D, m, 1, (5, 15, 60)) if x > H.c[i] and hi >= x * (1 - Q["near"]) and hi <= x * (1 + 2 * Q["near"])]
        if L: st = P.stop_by(D, -1, m, max(hi, max(L))); out.append(I(D, -1, m, st, tgt=_next(D, -1, m, st) + Q["early"], tag="VWAP lost at the falling line"))
    return out


# ------------------------------------------------------------------------------------------------------ part 4
@strat("V378", "Lemonn app signals, entry near the line (Saroj Luhura)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", near=2.0, wait=5, sl=12.0, tp=20.0),
       notes="1-minute charts of the ATM call and put with EMA 20 and EMA 50. When EMA 20 crosses above EMA 50 on one of them, the price of that minute is the entry line. The "
             "option is bought in the next five minutes, but only while its price is within 2 points of the line and above both averages; otherwise the "
             "signal is skipped. Stop 12 points, target 20 points of premium. At most three trades a day.",
       filled="The app does not explain its rules; the crossing of the two averages it shows on the NIFTY put is built. Its Sensex trade had a stop of 39 and a target of about 66 "
              "points; Sensex moves about 3.3 times as many points as NIFTY, so 12 and 20. 'Near the line' is 2 points and five minutes. The app's win "
              "rates and its choice of strategies cannot be rebuilt.")
def _(D, Q):
    out = []
    for K in _atms(D, "09:15", "14:45"):
        for s in (1, -1):
            C = P.opt_chart(D, s, K, 0, 1)
            if C is None: continue
            a, b = C.ind("ema", 20), C.ind("ema", 50)
            for j in np.flatnonzero(E.cross_up(a, b)):
                if j < C.off or K != D.atm(int(C.m[j])): continue
                q = next((q for q in range(j, min(j + Q["wait"], len(C.c))) if abs(C.c[q] - C.c[j]) <= Q["near"] and C.c[q] > max(a[q], b[q])), None)
                if q is not None: out.append(opt_intent(s, C.m[q], K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag="EMA 20 over 50, at the line"))
    return _by_time(out)


def _channels(D):
    """15-minute Heikin Ashi closes with the 20 and 34 averages of the Heikin Ashi highs and lows -> (H, close, hi20, lo20, hi34, lo34)"""
    if "c15ch" not in D._oc: H = P.hist(D, 15, 6); o, h, l, c = H.ind("ha"); D._oc["c15ch"] = (H, c, E.sma(h, 20), E.sma(l, 20), E.sma(h, 34), E.sma(l, 34))
    return D._oc["c15ch"]


def _channel_signal(D, i):
    """+1 / -1: Heikin Ashi candle i is the first to close above / below the 20 channel"""
    H, c, a, b, *_x = _channels(D)
    if i < 1 or not (np.isfinite(c[i]) and np.isfinite(a[i - 1])): return 0
    return 1 if c[i] > a[i] and c[i - 1] <= a[i - 1] else -1 if c[i] < b[i] and c[i - 1] >= b[i - 1] else 0


def _v405(D, Q, pos, m):
    H, c, a, b, A, B = _channels(D); i = P.at(H, m); s = pos.s; far = B[i] if s > 0 else A[i]
    if (D.L[m] <= far if s > 0 else D.H[m] >= far): return "the 34 channel was touched"
    if H.m[i] == m and _channel_signal(D, i) == -s: return "opposite signal"
    o = _open(pos)
    if not o or m < 5 or m > T("15:00"): return None
    g = pos.legs[o[0]]; e = 1 if D.dte <= 1 else 0
    if not pos.price(o[0], m) <= Q["cheap"]: return None
    K = P.strike(D, -s, m, 0, e, px=float(b[i] if s > 0 else a[i]))
    if K is None or (K, e) == (g["K"], g["e"]) or not P.prem(D, -s, K, m, e) > 2 * Q["cheap"]: return None
    return [("close", o[0], "almost worthless, moved to a new strike"), ("open", -s, K, -1, e, 1)]


@strat("V405", "Sold option on a close beyond the 20 channel, stop at the 34 channel (Definedge)", "sell",
       P=dict(maxn=2, t0="09:29", t1="15:00", cheap=15.0), manage=_v405,
       notes="15-minute Heikin Ashi NIFTY with a channel of the 20-period averages of its highs and lows. The first candle that closes below the channel sells the call at the "
             "strike nearest the channel's high; the first one above sells the put nearest its low. Held for days, without a target, until NIFTY touches the far line of "
             "the 34-period channel (at once if it opens beyond). The opposite signal turns the position round. When the option is worth 15 or less, "
             "a new strike at the channel is sold instead. Out at the latest on the expiry day.",
       filled="The bare sold option is played, not the credit spread. Simple averages are used for the channel. This week's expiry, and next week's when one session or less "
              "is left. 'Rs 10 to 20' is 15. The switch to the next strike when the option is deep in the money is optional in the video and left out. At most two "
              "new positions a day; no entry after 15:00.")
def _(D, Q):
    H, c, a, b, A, B = _channels(D); out = []; e = 1 if D.dte <= 1 else 0
    for i in H.today("09:29", "15:00"):
        s = _channel_signal(D, i); m = int(H.m[i])
        if not s or not s * (D.Cf[m] - (B[i] if s > 0 else A[i])) > 2: continue
        K = P.strike(D, -s, m, 0, e, px=float(b[i] if s > 0 else a[i]))
        if K is not None: out.append(legs_intent(m, [(-s, K, -1, e)], dir=s, carry="expiry", tag="closed beyond the 20 channel"))
    return out


def _v433(D, Q, pos, m):
    if pos.legs[0]["open"] or (m + 1) % 5: return None
    H = P.hist(D, 5); i = P.at(H, m); return "closed back across the 21 EMA" if pos.s * (H.c[i] - H.ind("ema", 21)[i]) < 0 else None


@strat("V433", "21 EMA break and retest with the READY candle (HOLD with Priyank)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", wait=3, goal=1.5), manage=_v433,
       notes="5-minute NIFTY. A candle closes across the 21 EMA, a later one comes back to the average and closes on the new side again (READY). When the price passes the READY "
             "candle's high within three candles, the ATM call is bought; the mirror under the average buys the put. Stop at the other end of that candle (10 to 40 "
             "points). Half is booked at 1.5 times the risk, the stop then goes to the entry, and the rest is held until a 5-minute candle closes back across "
             "the 21 EMA. READY without the break is no trade.",
       filled="The number of candles allowed for the break is hidden in the indicator: three, as in V34-1. The trader books about 60% at the first target; two equal halves "
              "stand in. The optional time filter is not used. ATM option of this week, two trades a day. Sensex and shares are not played.")
def _(D, Q):
    H = P.hist(D, 5)
    return [I(D, s, q, P.stop_by(D, s, q, far), rr=Q["goal"], itgt2=None, ibe=Q["goal"], tag="READY candle broken") for q, s, trig, far in _ready(H, H.ind("ema", 21), D.H, D.L, Q["wait"])]


@strat("V455-2", "Buy only above the daily 50 EMA, on a pullback to it (Pushkar Raj Thakur)", "buy",
       P=dict(side="call", expiry="next", maxn=1, t0="09:20", t1="09:45", near=.01), manage=_v340,
       notes="Daily NIFTY with its 50 EMA, calls only. When yesterday's low came within 1% of the 50 EMA and the day closed above it and higher than it opened, the average has "
             "held: next week's ATM call is bought at 9:20 and held for days, at most to its expiry. It is sold when a day closes below the 50 EMA. Nothing is bought "
             "while the price is below the average, so it can rest for weeks.",
       filled="Taught for shares held for a long time; a NIFTY call of next week's expiry stands in. No stop or target is given beyond the close below the average. What counts as a "
              "pullback that found support is ours: within 1% of the average and a rising day.")
def _(D, Q):
    if D.ix < 60 or not np.isfinite(D.open): return []
    e = daily_ind(D, "ema", 50); o, h, l, c = D.daily(1); return [I(D, 1, T("09:20"), carry="expiry", tag="the 50 EMA held")] if e < c and l <= e * (1 + Q["near"]) and c > o else []


@strat("V457-2", "Heavyweights against their 3:00 to 3:15 VWAP (Samriti Grover)", "buy",
       P=dict(maxn=1, t0="15:19", t1="15:22", tx="15:29", share=.7),
       notes="At 15:20 the ten heaviest NIFTY shares are compared with their own average price of 15:00 to 15:15. If at least 70% are above it, and NIFTY and Bank Nifty are not "
             "on the other side of theirs, the ATM call is bought; if at least 70% are below, the ATM put. In between the close is taken to be flat and there is no trade. "
             "Out at 15:29, before the market shuts.",
       filled="The video trades the auction up to 15:40. Our quotes end with the normal session, so only its last nine minutes are played. No stop or target is stated and "
              "none is used in this short time. The day's trend until 3 pm (a falling day often bounces) is called a probability only and does not decide. Sensex "
              "is not recorded. Strike ATM.")
def _(D, Q):
    m = T("15:19"); top = ("HDFCBANK", "ICICIBANK", "RELIANCE", "INFY", "BHARTIARTL", "LT", "ITC", "TCS", "AXISBANK", "SBIN"); z = []
    if D.upto < m: return []
    for n in top:
        S = D.stk(n)
        if S is None or not np.isfinite(S["c"][72]): continue
        v = np.nan_to_num(S["v"][69:72]); tp = (S["h"] + S["l"] + S["c"])[69:72] / 3
        if v.sum() > 0 and np.isfinite(tp).all(): z.append(np.sign(S["c"][72] - (tp * v).sum() / v.sum()))
    if len(z) < 7: return []
    up, dn = np.mean(np.array(z) > 0), np.mean(np.array(z) < 0); s = 1 if up >= Q["share"] else -1 if dn >= Q["share"] else 0
    for X, now in ((D, D.C[m] if np.isfinite(D.C[m]) else D.tape.spot[m + 1]),) + (((D.bn, D.bn.C[m]),) if D.bn is not None else ()):
        w = X.C[T("15:00"):T("15:15")]
        if s and np.isfinite(now) and np.isfinite(w).any() and s * (now - np.nanmean(w)) < 0: return []
    return [I(D, s, m, tag="heavyweights on one side")] if s else []


@strat("V465", "Strongest sector and first-candle break, five checks (Nitesh Agarwal)", "buy",
       P=dict(maxn=1, t0="09:44", t1="11:15", vol=2.0, back=20),
       notes="15-minute charts. Yesterday's close gives the direction (above or below the 20-day average); the hourly and the 15-minute chart must agree. In the sector with "
             "the largest rise since today's open at least one NIFTY share must have closed above the high of its first candle with twice its usual volume. When NIFTY's own candle "
             "closes above its first candle's high and that candle's high is then passed, the ATM call is bought. Half leaves at the next level, half at the one "
             "after; the stop follows the 5-minute Supertrend. Everything mirrored buys the put.",
       filled="Taught for the share itself: its option is not recorded, so the share is the condition and NIFTY is traded. The paid trend, sentiment and stop lines are replaced by "
              "20-period averages and Supertrend (10, 3); R1 to R3 by the next supports and resistances. Usual volume is the average of the same quarter hour over 20 "
              "days. The first stop is 10 to 40 NIFTY points, and entries end at 11:15: both ours.")
def _(D, Q):
    s = P.day_view(D); H = P.hist(D, 15, 6); h1 = P.hist(D, 60, 12); f = H.off; out = []; F = P.hist(D, 5); ln, dr = F.ind("st", 10, 3.0); S_ = E.STOCKS
    if hasattr(S_, "_get"): S_ = S_._get()                                         # the live desk reads its stock candles only when asked
    if not s or S_ is None or D.d not in S_.di: return []
    a, a1 = H.ind("ema", 20), h1.ind("ema", 20); t = S_.di[D.d]
    with np.errstate(invalid="ignore"): sg = sig_from(D, 5, dr[F.off:] == -s)
    def share_ok(n, j):
        X = D.stk(n)
        if X is None or not np.isfinite(X["c"][j]) or not np.isfinite(X["h"][:3]).any(): return False
        if not s * (X["c"][j] - (np.nanmax(X["h"][:3]) if s > 0 else np.nanmin(X["l"][:3]))) > 0: return False
        old = np.nansum(S_.a["v"][S_.ni[n], max(t - Q["back"], 0):t, j - 2:j + 1], 1); old = old[old > 0]; return len(old) > 0 and np.nansum(X["v"][j - 2:j + 1]) >= Q["vol"] * old.mean()
    for i in H.today("09:44", "11:00"):
        m = int(H.m[i])
        if not (s * (H.c[i] - (H.h[f] if s > 0 else H.l[f])) > 0 and s * (H.c[i] - a[i]) > 0 and s * (H.c[i] - a1[P.at(h1, m)]) > 0): continue
        q = _hit(D.H if s > 0 else D.L, H.h[i] if s > 0 else H.l[i], s, m + 1, min(m + 30, T("11:15")))
        if q is None: continue
        j = (m + 1) // 5 - 1; sec = {}
        for k, names in E.SECTORS.items():
            v = [X["c"][j] / X["o"][0] - 1 for X in map(D.stk, names) if X is not None and np.isfinite(X["c"][j]) and np.isfinite(X["o"][0])]
            if v and k != "other": sec[k] = s * float(np.mean(v))
        if not sec: continue
        k = max(sec, key=sec.get)
        if sec[k] <= 0 or not any(share_ok(n, j) for n in E.SECTORS[k]): continue
        st = P.stop_by(D, s, q, ln[P.at(F, q)]); t1 = _next(D, s, q, st); c = float(D.Cf[q]); t2 = P.around(P.sr(D, q), t1, 10)[0 if s > 0 else 1]; g = sg.copy(); g[:q + 1] = False
        out.append(I(D, s, q, st, tgt=t1, itgt2=float(t2 if t2 == t2 else c + s * 2 * abs(t1 - c)), sig=g, tag=f"sector {k}, first candle broken"))
    return _by_time(out)


def _v468(D, Q, pos, m):
    if (m + 1) % 5: return None
    H = P.hist(D, 5); i = P.at(H, m); s = pos.s
    return "trailed behind the last candles" if s * (H.c[i] - pos.ref) > Q["free"] and s * (H.c[i] - (np.nanmin(H.l[i - 2:i]) if s > 0 else np.nanmax(H.h[i - 2:i]))) < 0 else None


@strat("V468", "50 MA, 5-minute confirmation, 3-minute Heikin Ashi entry (Alice Blue Tamil)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", share=.5, wait=30, wide=100.0, free=10.0), manage=_v468,
       notes="5-minute NIFTY with its 50-period average. The first green candle that closes across it with at least half of its body above is the confirmation; its high is the "
             "line. The first 3-minute Heikin Ashi candle after it, within half an hour, that stays completely above the line buys the ATM call. The stop is the line. The target is the next "
             "open, high, low or close of the last two days; in profit, the trade also ends when a 5-minute candle closes under the lows of the last two. Puts mirror it. If the "
             "first 15 minutes cover 100 points or more, there is no trade before 12:00.",
       filled="How the stop is trailed and which level is the target are not told: the last two candles, and the nearest marked price at least 20 points away, are ours. The signal "
              "is read on NIFTY, not on the option. The stop can be only 3 points away, as in the trader's example, and is at most 40. The half hour for the "
              "entry and two trades a day are ours.")
def _(D, Q):
    H, G = P.hist(D, 5), P.hist(D, 3); e = H.ind("sma", 50); o3, h3, l3, c3 = G.ind("ha"); out = []; hi, lo = P.first_range(D, 15)
    if D.upto < 14: return []
    t0 = T("12:00") if hi - lo >= Q["wide"] else T("09:30"); L = [x for k in (1, 2) for x in D.daily(k)]; last = 0
    for i in H.today("09:15", "14:45"):
        s = P.color(H, i)
        if not s or not np.isfinite(e[i]): continue
        inner = s * (H.c[i] - (max(H.o[i], e[i]) if s > 0 else min(H.o[i], e[i])))
        if inner < Q["share"] * P.body(H, i) or s * (H.o[i] - e[i]) > 0 and s * (H.c[i - 1] - e[i - 1]) > 0: continue
        a = int(H.m[i]); lv = float(H.h[i] if s > 0 else H.l[i])
        for j in G.today(E.hm(min(a + 1, 374)), E.hm(min(a + Q["wait"], 374))):
            m = int(G.m[j]); k = P.at(H, m)
            if s * (H.c[k] - e[k]) < 0: break
            if G.t0[j] <= a or not (l3[j] > lv if s > 0 else h3[j] < lv): continue
            if m >= t0 and s * (D.Cf[m] - lv) > 2:
                t = P.around(L, float(D.Cf[m]), 20)[0 if s > 0 else 1]; out.append(I(D, s, m, P.stop_by(D, s, m, lv, least=3), tgt=t, tag="Heikin Ashi clear of the line"))
            break
    return _by_time(out)


@strat("V483", "Level crossing in a range, 10 against 25 points (Learn With Mishan)", "buy",
       P=dict(strike="sig", maxn=1, t0="09:45", t1="14:45", n=9, wide=4.0, sl=10.0, tp=25.0),
       notes="NIFTY moves sideways: its last nine 5-minute candles fit into four average candles. In the direction of the market (15-minute 20 EMA and yesterday's close) the "
             "ATM option of that side is watched. When its premium closes above the highest price of those candles, it is bought at once, without waiting for a retest; when it "
             "touches their lowest price and closes green above, it is a pullback entry. Two lots, stop 10 points, target 25. On the expiry day from 11:30, on "
             "other days from 9:45. One trade a day.",
       filled="The paid indicator and its levels 112 and 58/62 are not explained: the top and the bottom of the option's own range stand in for the upper and the lower one. "
              "Chart, strike, the earlier start on other days and the width of a range are ours. The trader took a call with an upward view; with a downward view "
              "puts mirror it. Shown on a monthly expiry, played on every day.")
def _(D, Q):
    H = P.hist(D, 5); out = []; n = Q["n"]
    for i in H.today("11:30" if D.is_exp else "09:45", "14:45"):
        if P.box(H, i, n, Q["wide"]) is None: continue
        m = int(H.m[i]); s = P.view(D, m)
        if not s: continue
        C = P.opt_chart(D, s, D.atm(m), 0, 5)
        if C is None: continue
        j = P.at(C, m)
        if j < n or not np.isfinite(C.c[j]): continue
        hi, lo = np.nanmax(C.h[j - n:j]), np.nanmin(C.l[j - n:j]); tag = "upper level crossed" if C.c[j] > hi else "lower level held" if C.l[j] <= lo < C.c[j] and C.c[j] > C.o[j] else None
        if tag: out.append(opt_intent(s, m, D.atm(m), 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], lots=2, tag=tag))
    return out


def _v500(D, Q, pos, m):
    s, x = pos.s, pos.x; r = x.setdefault("r", abs(pos.ref - pos._p["it"]["istop"])) * .5; h, l = (D.H[m], D.L[m]) if s > 0 else (D.L[m], D.H[m]); k = x.get("k", 0)
    if k >= 2 and s * (l - (pos.ref + s * (k - 2) * r)) <= 0: return "trailing stop"
    n = int(min(max(s * (h - pos.ref) // r, 0), 6)) if np.isfinite(h) else k
    if n <= k: return None
    x["k"] = n; return [("close", i, f"target {i + 1}") for i in range(k, n)]


@strat("V500", "Prahar indicator with six targets (Himanshu Arora)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", need=10), manage=_v500,
       notes="5-minute NIFTY. Sixteen simple checks are counted for each side: averages (9, 21, 50), MACD, ADX and its direction, the candle, the speed of the price, ATR, India VIX, "
             "Supertrend and yesterday's close. When at least ten speak for one side for the first time, six lots of the ATM option of that side are bought. Stop behind the last "
             "three candles, 10 to 40 NIFTY points. One lot is sold at each of six targets, half a risk apart; from the second target on the stop follows two targets "
             "behind.",
       filled="The indicator is paid; only its ingredients (VIX, ATR, ADX, averages, MACD, speed) and '10 of about 16 conditions' are told. The sixteen checks are the plainest ones for "
              "each. Stop, targets and trailing distance are not given in points: ours, so that the sixth target is three times the risk. Of ATM and its "
              "neighbours the ATM strike is used; two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); c, o = H.c, H.o; e9, e21, e50 = (H.ind("ema", n) for n in (9, 21, 50)); a, b, h = H.ind("macd", 12, 26, 9); ax, pl, mi = H.ind("adx", 14); dr = H.ind("st", 10, 3.0)[1]; out = []; was = 0
    for i in H.today("09:15", "14:45"):
        m = int(H.m[i]); t = H.atr(i); v = D.vix[m] - D.vix[max(m - 30, 0)]; n = {}
        for s in (1, -1):
            n[s] = sum(bool(x) for x in (s * (c[i] - e9[i]) > 0, s * (e9[i] - e21[i]) > 0, s * (c[i] - e50[i]) > 0, s * (e21[i] - e21[i - 3]) > 0, s * (a[i] - b[i]) > 0, s * a[i] > 0, s * (h[i] - h[i - 1]) > 0,
                                        ax[i] > 20, s * (pl[i] - mi[i]) > 0, ax[i] > ax[i - 1], s * (c[i] - c[i - 3]) >= t, s * (c[i] - o[i]) > 0, t > H.atr(i - 10), s * v < 0, s * dr[i] > 0, s * (c[i] - D.PC) > 0))
        s = 1 if n[1] > n[-1] else -1
        if n[s] < Q["need"]: was = 0; continue
        if was != s and m >= T("09:20"):
            st = P.stop_by(D, s, m, float(np.nanmin(H.l[i - 2:i + 1]) if s > 0 else np.nanmax(H.h[i - 2:i + 1]))); out.append(legs_intent(m, [(s, D.atm(m), 1, 0, 1)] * 6, dir=s, ref=float(D.Cf[m]), istop=st, tag=f"{n[s]} of 16 checks"))
        was = s
    return out


@strat("V504", "Trap at a top or bottom, tiny stop (Being Trader)", "sell",
       P=dict(maxn=3, t0="09:30", t1="12:00", sl=12.5),
       notes="In the morning, after the first 15 minutes, on 3-minute NIFTY. The price breaks the last swing low of the day and closes back above it: the sellers are trapped, and the "
             "ATM put is sold. At a broken swing high the ATM call is sold. Stop 12.5 NIFTY points; target the other end of the day so far, but at least three and at most five times "
             "the stop. Once the trade has gained the size of the stop, the stop is at cost. Up to three trades a day.",
       filled="The entry candles and levels belong to a paid course and are not told: a swing point that is broken and won back is the simplest form of 'one side gets trapped'. The "
              "stop is the middle of the 10 to 15 points named. Chart, morning hours (9:30 to 12:00) and today's swing points are ours. Of selling and buying options, "
              "selling is played here; V533 buys.")
def _(D, Q):
    H = P.hist(D, 3); out = []
    for i in H.today("09:30", "12:00"):
        for s in (1, -1):
            if P.sweep(H, i, s, 2, True) is None: continue
            m = int(H.m[i]); c = float(D.Cf[m]); hi, lo = P.so_far(D, m); r = Q["sl"]; d = min(max(s * ((hi if s > 0 else lo) - c), 3 * r), 5 * r)
            out.append(legs_intent(m, [(-s, D.atm(m), -1, 0)], dir=s, ref=c, istop=c - s * r, itgt=c + s * d, ibe=1.0, tag="one side trapped")); break
    return out


def _v508(D, Q, pos, m):
    if (m + 1) % 5: return None
    s, x = pos.s, pos.x; H = P.hist(D, 5); i = P.at(H, m); r = abs(pos.ref - pos._p["it"]["istop"]); C = P.opt_chart(D, s, pos.legs[0]["K"], 0, 5)
    if s * (H.c[i] - pos.ref) >= r: x["free"] = 1
    if x.get("free") and s * (H.c[i] - H.ind("ema", 9)[i]) < 0: return "trailed along the 9 EMA"
    if C is None or x.get("add"): return None
    j = P.at(C, m); a = P.at(C, pos.m0)
    if j > a and C.c[j] > np.nanmax(C.h[a:j]): x["add"] = 1; return [("open", s, pos.legs[0]["K"], 1, 0, 2)]
    return None


@strat("V508-1", "9 EMA setup, small first lot, more on the breakout (The Chartistt)", "buy",
       P=dict(maxn=3, t0="09:30", t1="14:45", goal=3.0), manage=_v508,
       notes="5-minute NIFTY after the first 15 minutes. NIFTY dips to or under the 9 EMA or VWAP and a candle closes back above both, and the ATM call's premium closes above its last "
             "three candles: one lot is bought. Two more lots follow when the premium closes at a new high after that. Stop under the entry candle, 10 to 40 NIFTY points, target three "
             "times the risk. Once the trade has gained its risk, it is trailed along the 9 EMA. Puts mirror it, but need a strong candle. After a stop the next such "
             "candle is taken again.",
       filled="Stop distance, breakout and 'reaction of the premium' are judged by eye: the entry candle and the last three candles of the premium stand in. One lot of four, then two "
              "more, is the trader's 10 to 25% and later about half. The parts of the video differ on the target; 1:3 is used. The paid 45-degree tool is not used here "
              "(see V508-2). The premium is read on 5 minutes, not on 1.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 9); vw = vwap_arr(D); out = []
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i]); c = H.c[i]; s = P.color(H, i)
        if not s or not (s * (c - e[i]) > 0 and s * (c - vw[m]) > 0): continue
        near = max(e[i], vw[m]) if s > 0 else min(e[i], vw[m])
        if not (H.l[i] <= near * 1.0002 if s > 0 else H.h[i] >= near * .9998) and not s * (H.c[i - 1] - near) <= 0: continue
        if s < 0 and P.strong(H, i) != -1: continue
        K = D.atm(m); C = P.opt_chart(D, s, K, 0, 5)
        if C is None: continue
        j = P.at(C, m)
        if j < C.off + 3 or not C.c[j] > np.nanmax(C.h[j - 3:j]): continue
        k = float(D.Cf[m]); st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); out.append(legs_intent(m, [(s, K, 1, 0, 1)], dir=s, ref=k, istop=st, itgt=k + s * Q["goal"] * abs(k - st), tag="back over 9 EMA and VWAP"))
    return out


@strat("V508-2", "45 and 90 degree levels (The Chartistt)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45"),
       notes="After the first 15-minute candle the 45 and 90 degree levels are counted from its close, up and down: about 80 and 155 NIFTY points. The first 5-minute candle that "
             "closes below the lower 45-degree level, with NIFTY under VWAP and the 9 EMA, buys the ATM put; the target is the 90-degree level. Above the upper level the call is bought the same "
             "way. Stop back beyond the level, 10 to 40 points. While NIFTY is between the levels nothing is done.",
       filled="How the trader's own tool computes its levels is not told. The open tool with the same degrees is the Square of Nine: the root of the price plus or minus a quarter for 45 degrees, "
              "a half for 90. The starting price, the first 15-minute close, is ours. The stop is not given as a rule. Bank Nifty's 180 degrees and the "
              "open contracts on Sensex are not used. ATM strike.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 9); vw = vwap_arr(D); out = []
    if D.upto < 14 or not np.isfinite(D.Cf[14]): return []
    b = float(D.Cf[14])
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i])
        for s in (1, -1):
            lv, t = _gann(b, 45, s), _gann(b, 90, s)
            if s * (H.c[i] - lv) > 0 and s * (H.c[i - 1] - lv) <= 0 and s * (H.c[i] - vw[m]) > 0 and s * (H.c[i] - e[i]) > 0 and s * (t - D.Cf[m]) > 10: out.append(I(D, s, m, P.stop_by(D, s, m, lv), tgt=t, tag="45-degree level broken"))
    return out


@strat("V510-1", "VWAP and 12 SMA pullback on 10 minutes with data checks (Nitin Murarka)", "buy",
       P=dict(maxn=2, t0="10:59", t1="14:00", ratio=1.5, tol=.0008, rr_t=2.0),
       notes="10-minute NIFTY from 11:00 to 14:00. NIFTY stands above VWAP and the 12-period average, at least 1.5 puts were added near the money for every call since the open, more NIFTY "
             "shares and more sectors rise than fall, and the swings do not point down. When the price comes back to VWAP (within 0.08%) and a candle closes green above it, the ATM call "
             "is bought. The mirror buys the put. Stop behind that candle, 10 to 40 NIFTY points, target twice the risk. No trade against the data.",
       filled="No stop, target or trigger candle is given: ours. Of the start times named (10:30, 11:00, 11:15) 11:00 is used. The ratio of all open contracts almost never reaches 1.5, so the "
              "contracts added since the open are compared; for puts it is 1 to 1.5 the other way. The strike 'from the Greeks' is ATM. The market's breadth is counted on "
              "NIFTY's 50 shares. It waits for all checks, so it often has no trade.")
def _(D, Q):
    H = P.hist(D, 10); e = H.ind("sma", 12); vw = vwap_arr(D); out = []
    for i in H.today("10:59", "14:00"):
        m = int(H.m[i]); v = vw[m]; s = 1 if H.c[i] > v else -1
        if s * (H.c[i] - e[i]) <= 0 or not P.rejection(H, i, v, s, Q["tol"] * v) or P.structure(H, i, 1) == -s: continue
        up, dn = D.breadth(m); z = list(D.sectors(m).values()); x = _new_pcr(D, m)
        if s * (up - dn) <= 0 or s * sum(np.sign(z)) <= 0 or not (x >= Q["ratio"] if s > 0 else x <= 1 / Q["ratio"]): continue
        out.append(I(D, s, m, P.stop_by(D, s, m, min(v, H.l[i]) if s > 0 else max(v, H.h[i])), rr=Q["rr_t"], tag="bounce at VWAP with the data"))
    return out


def _zone_target(Z, D, s, m, st):
    """the near edge of the next zone in the trade's direction (its lower border above the price, its upper one below), else the next level"""
    c = float(D.Cf[m]); e = [lo if s > 0 else hi for lo, hi in Z if s * ((lo if s > 0 else hi) - c) > 5]; return float(min(e) if s > 0 else max(e)) if e else _next(D, s, m, st)


@strat("V519", "Zones fixed at 9:20, doji break or engulfing candle (Tanisha Garg)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", wait=3),
       notes="5-minute NIFTY. The demand and supply zones are fixed at 9:20 and hold all day. At a demand zone only calls: after a doji or a hammer the ATM call is bought as soon as the price passes that "
             "candle's high within three candles; after an engulfing or a strong green candle it is bought at the close. At a supply zone the mirror buys puts. The stop counts only when a "
             "5-minute candle closes beyond the zone's far line. Target is the near edge of the next zone, or the next level when there is none. Away from the zones "
             "there is no trade.",
       filled="The paid indicator is hidden: a zone here is one to four small candles left by a strong one, not yet closed through. The 'sash' candle is read as a strong candle in the trade's "
              "direction. The three candles for the break, the ATM strike and two trades a day are ours. The trader watches until 3:30; new trades end here at 14:45.")
def _(D, Q):
    H = P.hist(D, 5); f = H.off; out = []
    if D.upto < 4 or not np.isfinite(H.c[f]): return []
    Z = {s: [(lo, hi) for lo, hi, q in P.zones(H, f, s, look=300)[:6]] for s in (1, -1)}; al = Z[1] + Z[-1]; B = D.bars(5)
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            for lo, hi in Z[s]:
                far = lo if s > 0 else hi
                if not (H.l[i] <= hi and H.h[i] >= lo) or s * (H.c[i] - far) <= 0: continue
                m = int(H.m[i])
                if P.pin(H, i) == s or P.doji(H, i): m = _hit(D.H if s > 0 else D.L, H.h[i] if s > 0 else H.l[i], s, m + 1, min(m + 5 * Q["wait"], T("14:45"))); tag = "doji or pin bar broken"
                elif P.engulf(H, i) == s or P.strong(H, i) == s: tag = "engulfing candle at the zone"
                else: continue
                if m is None or s * (D.Cf[m] - far) <= 0: continue
                with np.errstate(invalid="ignore"): g = sig_from(D, 5, s * (B.c - far) < 0)
                g[:m + 1] = False; out.append(I(D, s, m, tgt=_zone_target([z for z in al if z != (lo, hi)], D, s, m, P.stop_by(D, s, m, far)), sig=g, tag=tag)); break
    return _by_time(out)


def _v533(D, Q, pos, m):
    if pos.legs[0]["open"] or (m + 1) % 3: return None
    H = P.hist(D, 3); i = P.at(H, m); return "trailed behind the last candles" if pos.s * (H.c[i] - (np.nanmin(H.l[i - 2:i]) if pos.s > 0 else np.nanmax(H.h[i - 2:i]))) < 0 else None


@strat("V533", "Sell at the red line, buy at the green line, tiny stop (Being Trader)", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", sl=11.0, gap=15.0), manage=_v533,
       notes="At the open a red line (the next resistance) and a green line (the next support) are fixed for the day. On 3-minute NIFTY, a candle that touches the red line and closes back down buys "
             "the ATM put; one that touches the green line, or a new low of the day beyond it, and closes back up buys the ATM call. Stop 11 NIFTY points. Half is booked at 33 points, three "
             "times the stop, and the stop goes to cost; the rest is trailed behind the last two candles. Up to three trades a day.",
       filled="The trader's levels tool is not shown: the nearest marked level at least 15 points above and below the open stands in (yesterday's levels, swing points, round hundreds). The entry candle is "
              "ours: a rejection. Of the stops named, 10 to 11 and once 20 points, the first is used. The 1 lot and later 9 lots are played as one size. The "
              "strike is ATM.")
def _(D, Q):
    H = P.hist(D, 3); out = []
    if not np.isfinite(D.open): return []
    red, green = P.around(P.sr(D, 0, own=False), D.open, Q["gap"])
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); hi, lo = (float(np.nanmax(H.h[H.off:i])), float(np.nanmin(H.l[H.off:i]))) if i > H.off else (NAN, NAN)
        for s, lv, ext in ((-1, red, hi), (1, green, lo)):
            if any(x == x and s * (x - lv) <= 0 and P.rejection(H, i, x, s) for x in (lv, ext)): out.append(I(D, s, m, D.Cf[m] - s * Q["sl"], rr=3, itgt2=None, ibe=3.0, tag="red line" if s < 0 else "green line")); break
    return out


@strat("V565-1", "Index Sniper V1, fresh buy signal on the premium (Dil Se Traders)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:27", t1="14:45", trail=(.056, .05)), manage=_flip(11, 3.0),
       notes="1-minute charts of the ATM call and put with a Supertrend of length 11. When one of them turns to buy while the other shows selling, that option is bought in the next minute and held until its own signal "
             "turns to sell. Once it is up 5.6% (the first target) the stop follows 5% under its best price. No new trades from 10:15 to 11:15, when the trader "
             "pauses. The other side is not touched until its own signal turns.",
       filled="The paid indicator is hidden; its length 11 is kept in a Supertrend with factor 3, started anew each morning (first signals from about 9:27). The first target is read off the screen in the video; the same "
              "trader's 125 to 132 (V181) gives the 5.6%. The trailing distance of 5% and three trades a day are ours. Holding both sides at once when both show buying "
              "is optional and left out.")
def _(D, Q):
    out = []
    for K in _atms(D, "09:20", "14:45"):
        ch = {s: P.opt_chart(D, s, K, 0, 1, 0) for s in (1, -1)}
        if ch[1] is None or ch[-1] is None: continue
        d = {s: _st_dir(ch[s], 11, 3.0) for s in ch}
        for s in (1, -1):
            for m in np.flatnonzero((d[s][1:] == 1) & (d[s][:-1] == -1)) + 1:
                m = int(m)
                if K == D.atm(m) and d[-s][m] == -1 and not T("10:15") <= m < T("11:15"): out.append(opt_intent(s, m, K, 0, tag="turned to buy"))
    return _by_time(out)


@strat("V568-1", "Call plus put above their VWAPs, RSI 21 for the side (Tanisha Garg)", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", n=21),
       notes="5-minute NIFTY with RSI 21. The prices of the ATM call and put are added, and so are their two VWAPs. While the sum of the prices is above the sum of the VWAPs the market is moving: with RSI above "
             "50 the ATM call is bought, below 50 the ATM put, at the first candle at which both fit. The trade ends when RSI crosses 50 again. Stop 10 to 40 "
             "NIFTY points behind the candle. When the sum is lower there is no trade.",
       filled="No entry candle, stop or target is given for this part: the first candle at which both conditions hold, our usual stop, and the return of RSI through 50 as the exit. The chart time is not "
              "stated: 5 minutes. ATM strike, hours and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); r = H.ind("rsi", Q["n"]); out = []; was = 0; w = r[H.off:]
    with np.errstate(invalid="ignore"): ex = {s: sig_from(D, 5, s * (w - 50) < 0) for s in (1, -1)}
    for i in H.today("09:15", "14:45"):
        m = int(H.m[i]); K = D.atm(m); a, b = D.opt(1, K, 0), D.opt(-1, K, 0); s = 1 if r[i] > 50 else -1 if r[i] < 50 else 0
        if a is None or b is None or not a["cf"][m] + b["cf"][m] > opt_vwap(a)[m] + opt_vwap(b)[m]: was = 0; continue
        if s and s != was: g = ex[s].copy(); g[:m + 1] = False; out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), sig=g, tag="sum above its VWAP, RSI side"))
        was = s
    return out


@strat("V568-2", "Close out of a zone, target the next zone (Tanisha Garg)", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45"),
       notes="5-minute NIFTY with green support and orange resistance zones. A candle that has touched a support zone and closes above it buys the ATM call; one that has touched a resistance zone and "
             "closes below it buys the ATM put. Stop just beyond the zone's far line, 10 to 40 NIFTY points; target the near edge of the next zone, or the next level when there "
             "is none. Up to three trades a day.",
       filled="The Elephant Edge tool is hidden: small candles left by a strong move, not yet closed through, stand in for its zones, and new ones may appear during the day. Selling at resistance is "
              "played as buying the put. Chart, strike, stop in points and hours are ours. The range-bound market, handled 'differently', is not explained and not filtered.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            z = next(((lo, hi) for lo, hi, q in P.zones(H, i, s)[:6] if q < i and P.rejection(H, i, hi if s > 0 else lo, s)), None)
            if z is None: continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, z[0] if s > 0 else z[1]); al = [(lo, hi) for k in (1, -1) for lo, hi, q in P.zones(H, i, k)[:6] if (lo, hi) != z]
            out.append(I(D, s, m, st, tgt=_zone_target(al, D, s, m, st), tag="closed out of the zone")); break
    return out


@strat("V575", "Time candle and buffer line (Mursid Ali)", "buy",
       P=dict(maxn=2, t0="11:34", t1="15:00", tx="15:10", buf=.0001, rr_t=2.0),
       notes="The 5-minute NIFTY candles of 11:30 and 14:15 are the day's two time candles. The first green candle that closes above a time candle's high is the signal candle; when the price passes its high by 0.01%, "
             "the ATM call is bought. A red close below the low, mirrored, buys the put. Stop at the lowest low of the last 12 candles, or at a swing low (two red, then two green "
             "candles) formed in that hour. Target twice the risk. The 11:30 trade ends at 14:15 at the latest, the second at 15:10. One trade a slot.",
       filled="How the paid indicator finds the day's time slots is not told: the two times of its example are used every day. A new signal candle on the other side replaces an old one whose line was not "
              "passed. The optional trailing mode is not used. The entry on a retracement is only mentioned.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for t, end in (("11:30", "14:15"), ("14:15", "15:10")):
        i0 = H.off + T(t) // 5; last = min(T(end) - 1, T("15:00"))
        if i0 >= len(H.c) or not np.isfinite(H.c[i0]): continue
        S = []
        for i in H.today(E.hm(T(t) + 9), E.hm(last)):
            s = 1 if P.green(H, i) and H.c[i] > H.h[i0] else -1 if P.red(H, i) and H.c[i] < H.l[i0] else 0
            if s and (not S or S[-1][1] != s): S.append((i, s))
        for n, (i, s) in enumerate(S):
            lv = H.h[i] * (1 + Q["buf"]) if s > 0 else H.l[i] * (1 - Q["buf"]); b = min(int(H.m[S[n + 1][0]]) if n + 1 < len(S) else 374, last); q = _hit(D.H if s > 0 else D.L, lv, s, int(H.m[i]) + 1, b)
            if q is None: continue
            st = float(np.nanmin(H.l[i - 12:i + 1]) if s > 0 else np.nanmax(H.h[i - 12:i + 1])); col = [P.color(H, k) for k in range(i - 12, i + 1)]
            for k in range(len(col) - 4, -1, -1):
                if col[k:k + 4] == [-s, -s, s, s]: w = slice(i - 12 + k, i - 8 + k); st = float(np.nanmin(H.l[w]) if s > 0 else np.nanmax(H.h[w])); break
            if s * (D.Cf[q] - st) < 5: st = float(D.Cf[q] - s * 10)
            out.append(I(D, s, q, st, rr=Q["rr_t"], tx=end, oco=t, tag=f"time candle {t}")); break
    return _by_time(out)
