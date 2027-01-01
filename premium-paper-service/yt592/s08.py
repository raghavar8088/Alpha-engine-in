"""Batch M: 11 rows of different kinds, completed as worked examples (V3 V10 V25 V108-1 V220 V280-1 V319 V325 V356 V418-2 V537)."""
import numpy as np
from yt592 import eng as E, pats as P
from yt592.kit import strat, T, I, legs_intent, opt_intent, buy_stop_intent, opt_bars, sig_from, pivots, vwap_arr, oi_change


@strat("V3", "Astra indicator with the 5/8 EMA band (Upsurge Club)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr1=1.5, rr2=3.0, big=1.8),
       notes="5-minute NIFTY. Momentum above zero, the green line under the price and the 5 EMA above the 8 EMA: a candle that opens inside or under "
             "that band and closes above it buys the ATM call; the mirror buys the put. Stop: that candle's low. Half leaves at 1:1.5 and the stop then "
             "goes to cost, half runs to 1:3 or until the momentum falls back through zero. Very big candles are skipped, as the trader says.",
       filled="The Astra indicator is paid and hidden. Its momentum is replaced by NIFTY's own move over 5 and 10 candles (the two lengths the trader "
              "names), its green and red dots by Supertrend (10, 3), its candle colours by the band rule itself. Chart (5 minutes), strike (ATM), time "
              "window (9:20 to 14:45) and two trades a day are ours; so is 'very big': over 1.8 times the average candle.")
def _(D, Q):
    H = P.hist(D, 5); e5, e8 = H.ind("ema", 5), H.ind("ema", 8); dr = H.ind("st", 10, 3.0)[1]; out = []
    mom = np.full(len(H.c), np.nan); mom[10:] = ((H.c[10:] - H.c[5:-5]) + (H.c[10:] - H.c[:-10])) / 2; t = mom[H.off:]
    with np.errstate(invalid="ignore"): ex = {s: sig_from(D, 5, s * t < 0) for s in (1, -1)}
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            lo, hi = min(e5[i], e8[i]), max(e5[i], e8[i]); edge, far = (hi, lo) if s > 0 else (lo, hi)
            if not (s * mom[i] > 0 and dr[i] == s and s * (e5[i] - e8[i]) > 0): continue
            if s * (H.o[i] - edge) > 0 or not (s * (H.c[i] - edge) > 0 and P.color(H, i) == s) or P.rng(H, i) > Q["big"] * H.atr(i - 1): continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i], least=5); r = abs(D.Cf[m] - st)
            out.append(I(D, s, m, st, pts=Q["rr1"] * r, itgt2=float(D.Cf[m] + s * Q["rr2"] * r), ibe=Q["rr1"], sig=ex[s], tag="band candle"))
    return out


@strat("V10", "Hourly gap-down trap (Upsurge Club; stock rule on NIFTY)", "buy",
       P=dict(strike="otm1", maxn=1, tx="15:00", gap=0.4),
       notes="NIFTY opens at least 0.4% lower and its first hourly candle (9:15 to 10:15) is red. If the second one closes green, buy the call one strike "
             "out at its close; if it is red but still closes above the first one's low, buy when its high is passed. No trade if it closes below that low. "
             "Out on an hourly close under the first candle's low, at the next pivot above, or at 3 pm. The mirror after a gap up buys the put.",
       filled="Taught on single F&O stocks that gap 1% or more; their options are not recorded, so it runs on NIFTY with a gap of 0.4%, as an index "
              "moves about half as much as a stock. Of the four stops offered the hourly close below the first candle's low is used. Pivots: classic daily "
              "ones. This week's expiry.")
def _(D, Q):
    s = 1 if D.gap <= -Q["gap"] else -1 if D.gap >= Q["gap"] else 0; B = D.bars(60)
    if not s or not np.isfinite(B.c[1]) or s * (B.c[0] - B.o[0]) >= 0: return []
    lv = B.l[0] if s > 0 else B.h[0]
    if s * (B.c[1] - lv) <= 0: return []
    e = int(B.e[1]); m = e
    if s * (B.c[1] - B.o[1]) <= 0:
        x = D.H[e + 1:T("14:00")] if s > 0 else -D.L[e + 1:T("14:00")]
        with np.errstate(invalid="ignore"): f = np.flatnonzero(x > (B.h[1] if s > 0 else -B.l[1]))
        if not len(f): return []
        m = e + 1 + int(f[0])
    c = float(D.Cf[m]); L = [v for v in pivots(D).values() if s * (v - c) > 15]; tgt = (min(L) if s > 0 else max(L)) if L else None
    with np.errstate(invalid="ignore"): ex = sig_from(D, 60, s * (B.c - lv) < 0)
    return [I(D, s, m, tgt=tgt, sig=ex, tag="gap trap")]


@strat("V25", "First candle of the open, option's own high break, 10% (Rajesh Jain; stock rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=1, tx="09:30"),
       notes="The colour of NIFTY's first 1-minute candle sets the side: green the ATM call, red the ATM put (strike of that close). Bought when the "
             "option trades above the high of its own first candle, stop at that candle's low, target 10% of the premium, out by 9:30.",
       filled="Taught on 30-second candles of liquid stocks; the trader says not to use it on index options. Only NIFTY options are recorded, once a "
              "minute, so it runs on NIFTY with the first full minute: this account shows the index version, not the taught stock trade.")
def _(D, Q):
    if not np.isfinite(D.C[0]) or D.C[0] == D.O[0]: return []
    s = 1 if D.C[0] > D.O[0] else -1; K = D.atm(0); o = D.opt(s, K, 0)
    if o is None or not np.isfinite(o["h"][0]): return []
    hi, lo = float(o["h"][0]), float(o["l"][0])
    return [buy_stop_intent(s, 0, K, 0, hi + .05, "09:29", lo if lo < hi - .5 else hi * .95, (hi + .05) * 1.10, tag="first candle")]


@strat("V108-1", "PCR, breadth and sectors agree, buy at VWAP (Nitin Murarka)", "buy",
       P=dict(strike="sig", maxn=1, t0="10:15", t1="14:00", hold=150, tol=.0005),
       notes="From 10:15: more puts than calls were added since the open over ATM +-4 strikes and at the ATM strike itself, at least 6 of the ten "
             "heaviest NIFTY stocks are up, more NIFTY stocks rise than fall and banks, oil, IT and FMCG are up on average. Then the first 5-minute candle that "
             "comes back to NIFTY's day average and closes green above it buys the ATM call; everything mirrored buys the put. Stop 2 rupees under the "
             "option's low of the day, target twice that risk, out after 2.5 hours or when the open interest turns against the trade.",
       filled="NIFTY futures' VWAP is not recorded: NIFTY's own average price of the day stands in. The whole market's advance / decline count is replaced "
              "by the 50 NIFTY stocks. Chart (5 minutes) and the bounce candle are ours; of the three ways to book, the plain 1:2 target is used.")
def _(D, Q):
    H = P.hist(D, 5); vw = vwap_arr(D); out = []; top = ("HDFCBANK", "ICICIBANK", "RELIANCE", "INFY", "BHARTIARTL", "LT", "ITC", "TCS", "AXISBANK", "SBIN")
    def side(m):
        a, b = oi_change(D, m, D.atm(m), 4), oi_change(D, m, D.atm(m), 0); mv = D.moves(m); up, dn = D.breadth(m); sec = D.sectors(m); key = [sec[k] for k in ("bank", "oil", "it", "fmcg") if k in sec]
        if not mv or not key: return 0
        t = sum(mv.get(n, 0) > 0 for n in top); f = sum(mv.get(n, 0) < 0 for n in top)
        return 1 if a[1] > a[0] and b[1] > b[0] and t >= 6 and up > dn and np.mean(key) > 0 else -1 if a[1] < a[0] and b[1] < b[0] and f >= 6 and up < dn and np.mean(key) < 0 else 0
    for i in H.today("10:15", "14:00"):
        m = int(H.m[i]); v = vw[m]; s = 1 if H.c[i] > v else -1
        if not (P.color(H, i) == s and (H.l[i] <= v * (1 + Q["tol"]) if s > 0 else H.h[i] >= v * (1 - Q["tol"]))) or side(m) != s: continue
        K = D.atm(m); o = D.opt(s, K, 0)
        if o is None: continue
        c = float(o["cf"][m]); st = max(float(np.nanmin(o["l"][:m + 1])) - 2, .05); ex = np.zeros(375, bool); ex[m + 15::15] = [q <= D.upto and side(q) == -s for q in range(m + 15, 375, 15)]
        out.append(opt_intent(s, m, K, 0, stop=st, tgt=c + 2 * (c - st), sig=ex, tag="VWAP bounce")); break
    return out


@strat("V220", "RSI 20-point run, Fibonacci and round level together (Learn With Mishan)", "buy",
       P=dict(maxn=1, t0="09:45", t1="14:45", run=20.0, near=12.0, sl=15.0, tp=30.0),
       notes="3-minute NIFTY from 9:45. The day has made a move up and RSI has since given back 20 points; the price stands at 0.5 or 0.7 of that move "
             "and a round 50 level is close by. A candle that crosses the level and closes back above it buys the ATM call; the mirror after a fall buys "
             "the put. Stop 15 NIFTY points, target 30, one trade a day.",
       filled="The zone was judged by eye: here the RSI run, the Fibonacci level and the round level must lie within 12 points. RSI period 14, 3-minute "
              "candles, ATM strike and the target (twice the stop; the captions cut off before it) are ours. Of the two stops spoken, 10 and 15 points, 15 "
              "is used.")
def _(D, Q):
    H = P.hist(D, 3); r = H.ind("rsi", 14); out = []; a = H.off
    for i in H.today("09:45", "14:45"):
        for s in (1, -1):
            x = H.h[a:i + 1] if s > 0 else -H.l[a:i + 1]; t = a + int(np.nanargmax(x)); y = H.l[a:t + 1] if s > 0 else H.h[a:t + 1]
            top = H.h[t] if s > 0 else H.l[t]; base = float(np.nanmin(y) if s > 0 else np.nanmax(y))
            if i - t < 2 or abs(top - base) < 30 or s * (np.nanmax(s * r[max(t - 1, a):t + 2]) * s - r[i]) < Q["run"]: continue
            lv = round(H.c[i] / 50) * 50.0
            if min(abs(P.fib(base, top, f) - lv) for f in (.5, .7)) <= Q["near"] and P.rejection(H, i, lv, s):
                m = int(H.m[i]); out.append(I(D, s, m, D.Cf[m] - s * Q["sl"], pts=Q["tp"], tag=f"level {lv:.0f}"))
    return out


@strat("V280-1", "Marked-day candle break and retracement, held for days (Parthasarathy R S)", "buy",
       P=dict(expiry="next", maxn=1, t0="09:30", t1="15:00", tx="15:15", tol=.0015),
       notes="The high and low of the first session of the month are marked. Once a day has closed beyond them and the price comes back to that border, a "
             "15-minute candle closing in the direction of the break buys next week's ATM option on that side. Stop: the highest high (lowest low) of the "
             "last three days; target 7.5% of NIFTY; held at most 5 sessions, out at 3:15 pm.",
       filled="The trader's 'book dates' come from their own published list, which we do not have: the first trading day of each month stands in. Taught on "
              "Bitcoin and shares for moves of weeks; here a NIFTY option of next week's expiry is held up to 5 sessions. The retracement candle (15 "
              "minutes, within 0.15% of the border) is ours. It is a rare trade: a few a month.")
def _(D, Q):
    if P.new_month(D): return []
    k = next((k for k in range(1, 24) if D.ix > k and D.IX.dates[D.ix - k][:7] != D.IX.dates[D.ix - k - 1][:7]), None)
    if k is None or k < 2: return []
    o, h, l, c = D.daily(k); y = D.daily(1)[3]; s = 1 if y > h else -1 if y < l else 0
    if not s: return []
    lv = h if s > 0 else l; H = P.hist(D, 15); dd = D.daily_series(3); st = float(dd[:, 2].min() if s > 0 else dd[:, 1].max())
    for i in H.today("09:30", "15:00"):
        if P.rejection(H, i, lv, s, Q["tol"] * lv):
            m = int(H.m[i]); st = st if s * (D.Cf[m] - st) >= 40 else D.Cf[m] - s * 60
            return [I(D, s, m, st, tgt=float(D.Cf[m] * (1 + s * .075)), carry=5, tag="break and retracement")]
    return []


# ------------------------------------------------------------------------------------------------------ positions held for days
def _fly(D, Q, pos, m):
    """past a break-even the far-side wing is moved in by one strike or to the last recorded one, once a side"""
    x = pos.x; K = x.setdefault("K", pos.legs[0]["K"]); cr = x.setdefault("cr", pos.credit); c = D.Cf[m]
    for s, i in ((-1, 2), (1, 3)):                                            # below: the bought call; above: the bought put
        if s * (c - K) > cr and not x.get(f"moved{s}"):
            w = pos.legs[i]; e = w["e"]; n = P.strike(D, w["cp"], m, 0, e, px=w["K"] + s * 50); x[f"moved{s}"] = 1
            if n is not None and n != w["K"] and w["cp"] * (n - K) > 0: return [("close", i, "wing moved in"), ("open", w["cp"], n, 1, e, 1)]
    return None


@strat("V319", "Iron fly at 50 delta from the start of the cycle, wings moved in (The Option School)", "hedged",
       P=dict(expiry="next", maxn=1, wing=400, book=.14), manage=_fly,
       notes="On the first morning of a new weekly cycle at 9:30 the call and put of next week's 50-delta strike are sold and a call and put 400 points "
             "away are bought. Nothing is done until NIFTY passes a break-even; then the wing on the far side is sold and bought again closer, once a side. "
             "Booked at 14% of the net premium, else on the expiry day at 3:15 pm. No stop, as taught: the wings cap the loss.",
       filled="Taught on the monthly series, which is not recorded: next week's options (about 9 sessions) stand in, and the 550-point wings shrink with "
              "the time to 400. The profit goal of Rs 25,000 to 35,000 on 8 lots is 14% of the net premium received there. The full adjustment rules are "
              "in a paid course; only the taught wing move is played. One lot; a position is held about nine sessions, so a new one starts about every second week.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; K = P.strike(D, 1, m, 0, 1, px=_forward(D, m)); c, p = P.strike(D, 1, m, 0, 1, px=(K or 0) + Q["wing"]), P.strike(D, -1, m, 0, 1, px=(K or 0) - Q["wing"])
    if K is None or c is None or p is None or not p < K < c: return []
    return [legs_intent(m, [(1, K, -1), (-1, K, -1), (1, c, 1), (-1, p, 1)], comb_tgt=Q["book"], carry="expiry", tag="iron fly")]


def _forward(D, m, e=1):
    """the strike level at which next week's call and put cost the same (50 delta)"""
    a = D.atm(m); c, p = P.prem(D, 1, a, m, e), P.prem(D, -1, a, m, e); return a + c - p if np.isfinite(c + p) else float(D.Cf[m])


def _ratio(D, Q, pos, m):
    x, L, c = pos.x, pos.legs, D.Cf[m]
    if not x.get("cap") and c >= L[1]["K"] - 50:                              # near the sold strike: three calls bought above it
        n = P.strike(D, 1, m, 0, L[1]["e"], px=max(L[1]["K"] + 50, c + 100)); x["cap"] = 1
        if n is not None and n > L[1]["K"]: return [("open", 1, n, 1, L[1]["e"], 3)]
    if not x.get("roll") and pos.price(0, m) >= 2 * L[0]["in"]:               # the long call has doubled: sold, a higher one bought
        n = P.strike(D, 1, m, 0, L[0]["e"], px=L[0]["K"] + 100); x["roll"] = 1
        if n is not None and L[0]["K"] < n < L[1]["K"]: return [("close", 0, "rolled up"), ("open", 1, n, 1, L[0]["e"], 1)]
    return None


@strat("V325", "One call bought, four sold higher, adjusted to lock the profit (The Option School Hindi)", "hedged",
       P=dict(expiry="next", maxn=1, out_=250, share=.33, goal=.4), manage=_ratio,
       notes="On the first morning of a new weekly cycle at 9:30 one of next week's calls 250 points above NIFTY is bought and four calls are sold at the "
             "strike that costs about a third of it, so that the money paid is nearly nil. When NIFTY comes within 50 points of the sold strike, three "
             "calls are bought above it to cap the loss; when the bought call has doubled it is sold and one 100 points higher is bought. Booked at a "
             "profit of 40% of the bought call's price, else on the expiry day at 3:15 pm.",
       filled="Taught on the monthly series (1,000 and 1,800 points out); the recorder has next week's options up to 500 points out, so the distances "
              "are scaled to that and the sold strike follows the taught price ratio (Rs 70 against Rs 215). The goal of 2 to 3% of the margin is 40% of "
              "the bought call's price. The triggers of the adjustments were shown, not stated: ours are named in the rule.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; K = P.strike(D, 1, m, Q["out_"], 1); a = P.prem(D, 1, K, m, 1) if K else np.nan
    if not np.isfinite(a): return []
    c = [(abs(P.prem(D, 1, k, m, 1) - Q["share"] * a), k) for k in range(K + 100, K + 600, 50) if D.quoted(1, k, m, 1)]
    return [legs_intent(m, [(1, K, 1), (1, min(c)[1], -1, 1, 4)], ctgt_pts=Q["goal"] * a, carry="expiry", tag="1 : 4 calls")] if c else []


@strat("V418-2", "Expiry day: calls sold at the wall, puts sold when support is touched (Jabalpur Share Bazar)", "sell",
       P=dict(days="exp_only", maxn=2, tx="15:15", leg_stop=1.0, beyond=30.0),
       notes="On the expiry day at 9:30 the call with the most open contracts above the price is sold. When NIFTY touches the nearest support below, "
             "the put of that strike is sold too. Each is bought back when its price has doubled, the put also when a 5-minute candle closes 30 points "
             "under the support; else out at 3:15 pm.",
       filled="A plan for one monthly expiry (support 23,800, calls already sold). Every weekly expiry stands in. Support: the nearest level below the "
              "9:30 price among yesterday's high, low and close, swing points and round hundreds. Strikes, stop and exit were not given: the call wall, "
              "the support's own strike, the premium doubling.")
def _(D, Q):
    m = T("09:30") - 1; c = float(D.Cf[m]); out = []; a = P.walls(D, m)[0]; H = P.hist(D, 5)
    a = a if a is not None and a > c + 25 else P.strike(D, 1, m, 150)
    if a is not None: out.append(legs_intent(m, [(1, a, -1)], s=-1, overlap=True, tag="calls at the wall"))
    lv = P.around(P.sr(D, m), c, 15)[1]
    if not np.isfinite(lv): return out
    with np.errstate(invalid="ignore"): f = np.flatnonzero(D.L[m + 1:T("14:45")] <= lv); ex = sig_from(D, 5, D.bars(5).c < lv - Q["beyond"])
    if len(f):
        q = m + 1 + int(f[0]); K = P.strike(D, -1, q, 0, px=lv)
        if K is not None: out.append(legs_intent(q, [(-1, K, -1)], s=1, sig=ex, overlap=True, tag=f"puts at support {lv:.0f}"))
    return out


def _calendar(D, Q, pos, m):
    if not pos.x.get("half") and pos.pnl(m) >= Q["book"] * abs(pos.credit): pos.x["half"] = 1; return [("close", i, "half booked") for i in range(4)]
    c = D.Cf[m]; return "break-even passed" if c > pos.legs[0]["K"] + Q["beyond"] or c < pos.legs[1]["K"] - Q["beyond"] else None


@strat("V537", "Double calendar: this week sold, next week bought, half booked early (The Option School)", "hedged",
       P=dict(maxn=1, far=250, book=.17, beyond=100.0), manage=_calendar,
       notes="On the first morning of a new weekly cycle at 9:30 this week's call and put 250 points away from NIFTY are sold and the same strikes of next "
             "week are bought, two lots each. One lot of all four is closed at a profit of 17% of the money paid, the other is held to 3:15 pm of the "
             "expiry day. Everything is closed when NIFTY goes 100 points beyond a sold strike (about the break-even).",
       filled="Taught with this month's and next month's options, 500 points out; only two weekly expiries are recorded, so the weekly pair stands in and "
              "the distance is halved with the time. Half was booked at Rs 26,000 on 8 lots: 17% of the money paid there. What the trader does at a "
              "break-even is in a paid course: here the position is closed.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; c, p = P.strike(D, 1, m, Q["far"]), P.strike(D, -1, m, Q["far"])
    if c is None or p is None or not (D.quoted(1, c, m, 1) and D.quoted(-1, p, m, 1)): return []
    one = [(1, c, -1, 0), (-1, p, -1, 0), (1, c, 1, 1), (-1, p, 1, 1)]; it = legs_intent(m, one + one, carry="expiry", tag="double calendar"); return [it]


@strat("V356", "Pullback into two overlapping Fibonacci levels after a gap down (Learn With Mishan)", "buy",
       P=dict(maxn=2, gap=0.3, near=12.0, tp=25.0, sl=10.0),
       notes="NIFTY opens at least 0.3% lower and bounces. The day's bounce and its last smaller swing are measured: where 0.5 or 0.38 of the one and of "
             "the other lie within 12 points of each other is the zone. The first touch of it buys the ATM call: stop 10 NIFTY points under the zone, "
             "target 25 points. After a losing trade nothing more that day.",
       filled="The two swings were picked by eye: here the bounce from the day's low to its high so far, and the last confirmed swing up on 5-minute "
              "candles. The gap size, the 12 points and the ATM strike are ours. Stop and target are taken as NIFTY points. Only the call side is taught.")
def _(D, Q):
    if not D.gap <= -Q["gap"]: return []
    H = P.hist(D, 5); out = []; a = H.off
    for i in H.today("09:35", "14:45"):
        lo = a + int(np.nanargmin(H.l[a:i + 1])); hi = lo + int(np.nanargmax(H.h[lo:i + 1])); g = P.leg(H, i, 2)
        if hi - lo < 2 or i <= hi or H.h[hi] - H.l[lo] < 40 or g is None or g[2] < 0 or g[3] < a or abs(g[0] - H.l[lo]) < 1: continue
        z = [(x + y) / 2 for x in (P.fib(H.l[lo], H.h[hi], .5), P.fib(H.l[lo], H.h[hi], .38)) for y in (P.fib(g[0], g[1], .5), P.fib(g[0], g[1], .38)) if abs(x - y) <= Q["near"]]
        if not z: continue
        lv = max(z); end = min(int(H.m[i]) + 5, 330)
        for m in range(int(H.m[i]) + 1, end + 1):
            if D.L[m] <= lv < D.O[m] + 2:
                if D.Cf[m] > lv - Q["sl"] + 2: out.append(I(D, 1, m, lv - Q["sl"], pts=Q["tp"], ref=lv, max_losses=1, tag=f"zone {lv:.0f}"))
                break
    return out
