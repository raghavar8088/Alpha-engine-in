"""R1-186 R1-188 R1-263 R2-025 R2-089 R2-146 R2-232 R2-240 R2-241: Bank Nifty option-buying rules played on NIFTY (expiry-day break of the day's high, morning VWAP
cross, pivot lines, average pullbacks, first 15-minute candle, RSI lines)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, opt_intent, sig_from, pivots, vwap_arr


# ------------------------------------------------------------------------------------------------------ R1-186
def _candle_by_candle(D, Q, pos, m):
    """once the premium has gained the share `gain`, the stop follows under the low of every finished 5-minute candle of the option itself"""
    x, K, px = pos.x, pos.legs[0]["K"], pos.legs[0]["in"]; c = pos.price(0, m)
    if not np.isfinite(c): return None
    if x.get("low") is not None and c < x["low"]: return "under the last candle's low"
    x["on"] = bool(x.get("on")) or c >= px * (1 + Q["gain"])
    if x["on"] and m % 5 == 4 and m - 4 > pos.m0:
        o = D.opt(pos.s, K, 0); lo = o["l"][m - 4:m + 1] if o is not None else np.array([np.nan])
        if np.isfinite(lo).any(): x["low"] = max(float(np.nanmin(lo)), x.get("low") or 0.0)
    return None


@strat("R1-186", "Expiry day: cheap option on the break of the day's high, trailed by candles", "buy",
       P=dict(strike="sig", days="exp_only", maxn=1, t0="09:20", t1="14:45", prem=23.0, lo=12.0, hi=40.0, sl=.40, be=.65, gain=.65, rest=2), manage=_candle_by_candle,
       notes="Only on NIFTY's expiry day, one trade: when a 5-minute candle closes above the high the day has made so far, the sellers who sat at that high are "
             "trapped, and a cheap call of about Rs 23 is bought. The stop is 40% under the price paid. Half is sold when the premium has doubled, half when it has "
             "tripled. Once the premium is up by 65% the stop goes to cost, and from then on it follows under the low of each finished 5-minute candle of the "
             "option. The mirror at the day's low buys the put; what is left is sold at 3:15 pm.",
       filled="The video trades Bank Nifty: played on NIFTY. Its captions are Gujarati written down as Hindi and badly garbled, so the numbers are the best reading "
              "of them: an option of about Rs 50 (23 on NIFTY, divided by 2.2), a stop of around Rs 20 on it (40%), a target of 100 and then 150 (double and triple), "
              "and the stop to cost after 30 to 35 points (65%). '40 points', spoken next to the stop, cannot be placed and is not used. Only the high is explained "
              "in full, but the trader says that sellers sit at the day's low too: the put is the mirror. A high counts as the day's high once two candles have "
              "stayed below it. The chart (5 minutes), the hours (9:20 to 14:45) and the limits for the option's price (Rs 12 to 40) are ours. One trade, because the "
              "trader speaks of one momentum trade a day; their advice to keep the quantity small is met with the least that can be sold in halves, two lots. An option "
              "candle on this desk is made of one recorded price a minute.")
def _(D, Q):
    H = P.hist(D, 5, 2); a = H.off; out = []
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            x = H.h[a:i] if s > 0 else -H.l[a:i]
            if len(x) < 1 + Q["rest"] or not np.isfinite(x).any(): continue
            t = int(np.nanargmax(x)); top = float(x[t])
            if len(x) - 1 - t < Q["rest"] or not s * H.c[i] > top: continue
            m = int(H.m[i]); K = D.by_premium(s, m, Q["prem"], 0, Q["lo"], Q["hi"])
            if K is None: continue
            c = float(D.opt(s, K, 0)["cf"][m])
            out.append(opt_intent(s, m, K, 0, pstop_x=Q["sl"], ptgt_x=1.0, ptgt2=3 * c, tag="day's high broken" if s > 0 else "day's low broken"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-188
@strat("R1-188", "Morning 5-minute VWAP cross, then the break of the candle that crossed", "buy",
       P=dict(maxn=6, t0="09:30", t1="10:45", big=45.0, tp=45.0),
       notes="5-minute NIFTY with its VWAP; only the candles from 9:25 on count, the first two of the day are left out. When a candle's body crosses VWAP from below "
             "and closes above it, whatever its colour, the ATM call is bought as soon as the price passes that candle's high; the mirror under VWAP buys the put. "
             "There is no trade if the high is not passed before a candle closes back across VWAP, or after 10:45. The stop is the candle's other end, or its middle "
             "if the candle is very large; the target is 45 NIFTY points. After a stop the next cross is taken, after a target the day is over.",
       filled="The video trades Bank Nifty: played on NIFTY. The target of 80 to 120 Bank Nifty points becomes 36 to 55 on NIFTY (divided by 2.2), and the middle, "
              "45, is used; that the trader now and then waits for more has no rule. 'Very large' has no number: here it is a candle longer than the target itself, "
              "45 points (one that is halved in the video had about 150 Bank Nifty points, 68 on NIFTY). The chart is that of the futures; NIFTY has no volume, so the average of (high + low + close) / 3 since the open "
              "stands in for VWAP. How long the break may take is not said: until a candle closes back across VWAP. If the opposite candle has already been broken "
              "when the old trade is stopped, the opposite option is bought at once, as in the examples. Strike and expiry are not stated: ATM of this week. A trade "
              "still open at 3:15 pm is closed, and there are at most six trades a morning: both are ours.")
def _(D, Q):
    H = P.hist(D, 5, 1); v = vwap_arr(D); new = {}; out = []
    for i in H.today("09:29", "10:44"):                                       # the candle that starts at 9:25 is known at the end of 9:29
        m = int(H.m[i]); s = 1 if H.c[i] > v[m] else -1
        if not (s * (H.o[i] - v[m]) < 0 or s * (H.c[i - 1] - v[m - 5]) < 0) or H.c[i] == v[m]: continue
        lv, far = (float(H.h[i]), float(H.l[i])) if s > 0 else (float(H.l[i]), float(H.h[i]))
        new[m] = (s, lv, (lv + far) / 2 if abs(lv - far) > Q["big"] else far)
    wait = pos = None
    for q in range(T("09:29"), min(D.upto, T("10:45")) + 1):
        h, l = D.H[q], D.L[q]
        if pos is not None:
            s, st, tg = pos
            if (l <= st if s > 0 else h >= st): pos = None                    # stopped: the next cross may be taken
            elif (h >= tg if s > 0 else l <= tg): break                       # target reached: done for the day
        if pos is None and wait is not None and (h > wait[1] if wait[0] > 0 else l < wait[1]):
            s, lv, st = wait; tg = lv + s * Q["tp"]; c = float(D.Cf[q])
            if s * (c - st) >= 2 and s * (tg - c) >= 1:
                out.append(I(D, s, q, st, tgt=tg, ref=lv, end_on_tgt=True, tag="VWAP cross candle broken")); pos = (s, st, tg)
            wait = None
        if q in new: wait = new[q]
    return out


# ------------------------------------------------------------------------------------------------------ R1-263
@strat("R1-263", "1-minute break of a Fibonacci pivot line on its side of the 9 EMA, done by 10:30", "buy",
       P=dict(maxn=1, tx="10:30", t0="09:16", t1="10:15", sl=23.0, tp=45.0),
       notes="1-minute NIFTY with the 9 EMA and the day's Fibonacci pivot lines (the pivot, and 38.2%, 61.8% and 100% of yesterday's range on each side of it). A "
             "candle that breaks one of the lines upwards and closes above it and above the 9 EMA buys the ATM call; the mirror below buys the put. A break by the "
             "day's very first candle is not taken, the next one is waited for. The stop is 23 NIFTY points away, the target 45. One trade a day, bought by 10:15 "
             "and closed by 10:30.",
       filled="The video trades Bank Nifty: played on NIFTY, although the trader finds the method less exact there. Two stops are offered, under the signal candle or "
              "50 points; the second is used, because with the 'at least 100 points' as the target it makes the 1:2 that is asked for: 23 and 45 on NIFTY (divided by "
              "2.2). The indicator's own setting gives a 1-minute chart daily lines from yesterday's high, low and close. If a candle closes beyond a line but still "
              "on the wrong side of the 9 EMA, the first later one that is beyond both is taken, unless the price has closed back through the line. The entry is at "
              "the candle's close, as in the trader's first example. They want the trade finished by 10:30; the last entry at 10:15 is ours. The strike is not "
              "stated: ATM of this week.")
def _(D, Q):
    H = P.hist(D, 1, 1); e = H.ind("ema", 9); L = pivots(D, "fib"); wait = {}; out = []
    for i in H.today("09:16", "10:15"):                                       # from the second candle on
        c, b = float(H.c[i]), float(H.c[i - 1]); hit = None
        for n, z in L.items():
            s = 1 if c > z >= b else -1 if c < z <= b else 0
            if s: wait[n] = s
            if n in wait and wait[n] * (c - z) <= 0: del wait[n]              # closed back through the line
            if n in wait and wait[n] * (c - e[i]) > 0: hit = (wait.pop(n), n)
        if hit is None: continue
        s, n = hit; m = int(H.m[i]); out.append(I(D, s, m, c - s * Q["sl"], pts=Q["tp"], tag="Fibonacci pivot line " + n + " broken"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-025
@strat("R2-025", "1-minute 9/21 EMA cross, bought on the pullback's red-green pair, 1:3", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=3.0, wide=.5, tol=2.0),
       notes="1-minute NIFTY: after the 9 EMA has crossed above the 21 EMA and a first candle has closed above both, nothing is bought yet, the price must first "
             "come back to the 21 EMA. A red candle there followed at once by a green one that closes above both averages buys the ATM call. The mirror under the "
             "averages, a green candle up to the 21 EMA and then a red one that closes below both, buys the put. The stop is just beyond that pair of candles and "
             "goes to cost once the trade is ahead by as much as was risked; the target is three times the risk. One trade for a cross, at most three a day.",
       filled="The video trades Bank Nifty: played on NIFTY; it has no points to convert. The stop is never stated, only the 1:3: here it is one point beyond the "
              "red-green pair, 10 to 40 NIFTY points away. Coming back to the 21 EMA is read as within 2 points of it. The trader says it works better when the two "
              "averages stand well apart, without a number: since the cross they must have been apart by at least half an average 1-minute candle. 'Trail, so that a "
              "turn only costs the entry price' is the stop to cost after 1 x the risk. The advice to book at once when buying options is met by closing the whole "
              "trade at 1:3. The trader expects two or three trades a day: three. ATM strike of this week and the hours (9:20 to 14:45, out at 15:15) are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); f, g = H.ind("ema", 9), H.ind("ema", 21); out = []; side = 0; seen = False; gap = 0.0
    for i in H.today("09:15", "14:45"):
        s = 1 if f[i] > g[i] else -1 if f[i] < g[i] else side
        if s != side: side, seen, gap = s, False, 0.0                         # a new cross (or the day's first candle): wait for the first breakout
        if not s: continue
        hi, lo = max(f[i], g[i]), min(f[i], g[i]); gap = max(gap, hi - lo); beyond = s * (H.c[i] - (hi if s > 0 else lo)) > 0
        if seen and beyond and i > H.off and P.color(H, i) == s and P.color(H, i - 1) == -s and gap >= Q["wide"] * H.atr(i):
            far = min(H.l[i], H.l[i - 1]) if s > 0 else max(H.h[i], H.h[i - 1])
            if s * (far - g[i]) <= Q["tol"]:
                m = int(H.m[i]); seen = None                                  # this cross has had its trade
                if m >= T("09:20"): out.append(I(D, s, m, P.stop_by(D, s, m, far), rr=Q["rr_t"], ibe=1.0, tag="pullback to the 21 EMA"))
        elif beyond and seen is False: seen = True
    return out


# ------------------------------------------------------------------------------------------------------ R2-089
@strat("R2-089", "Colour of the first 15-minute candle, its break clear of the 11 EMA", "buy",
       P=dict(maxn=1, t0="09:44", t1="14:45", sl=23.0, tp=45.0, tries=2),
       notes="15-minute NIFTY with the 11 EMA. The colour of the day's first candle (9:15 to 9:30) sets the only side for the day: after a green one a candle that "
             "closes above its high buys the ATM call, after a red one a candle that closes below its low buys the ATM put, never the other way round. The candle "
             "that breaks out must not touch the 11 EMA. If it does, the next one is waited for; when a second candle beyond the level touches the line as well, the "
             "day is given up as a sideways one. Stop 23 NIFTY points, target 45, one trade a day.",
       filled="The video trades Bank Nifty: played on NIFTY, although the trader warns that the stop is hit more often there. The target of 100 points with a stop of "
              "50 becomes 45 and 23 on NIFTY (divided by 2.2). Two other stops are offered and not used: the candle before, and 100 points for beginners, who start "
              "at 1:1. The trader allows the break to be timed on a 5-minute chart; here the 15-minute candle has to close, because only then is it known whether it "
              "touched the line. The level is the end of the wick, the trader's choice for less risk, not that of the body. A first candle without a colour gives no "
              "trade. The trader counts about one trade a day (20 in 20 days): one. ATM strike of this week, the last entry at 14:45 and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 15, 5); a, e = H.off, H.ind("ema", 11); day = H.today("09:29", "14:45")
    if not day or day[0] != a or not P.color(H, a): return []
    s = P.color(H, a); lv = float(H.h[a] if s > 0 else H.l[a]); n = 0
    for i in day[1:]:
        if not s * (H.c[i] - lv) > 0: continue
        if s * ((H.l[i] if s > 0 else H.h[i]) - e[i]) > 0:
            m = int(H.m[i]); return [I(D, s, m, float(D.Cf[m]) - s * Q["sl"], pts=Q["tp"], tag="first candle's " + ("high" if s > 0 else "low") + " broken")]
        n += 1
        if n >= Q["tries"]: break                                             # a second break that touches the line: a sideways day
    return []


# ------------------------------------------------------------------------------------------------------ R2-146
@strat("R2-146", "8/16 EMA cross on the option's own 1-minute chart, bought back at the two lines", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", sl=8.0, tp=16.0, far=3.2, tol=.5),
       notes="The 1-minute charts of the ATM call and the ATM put are watched, each with its own 8 and 16 EMA; NIFTY's chart is not used. When the 8 EMA of an "
             "option crosses above its 16 EMA, that option is not bought at once: its price must first move up clear of both lines and then come back to them. It is "
             "bought when it is at the 8 EMA, the 16 EMA or between them, without waiting for a green candle; if the lines have by then been more than Rs 3.2 apart, "
             "the cross is given up. Stop 8 rupees, target 16; it is sold earlier if the 8 EMA falls back under the 16 EMA. One trade for a cross, at most three a "
             "day.",
       filled="The video trades Bank Nifty: played on NIFTY. The option of about Rs 600 to 800 shown there, the 48,700 call, was at the money: ATM of this week, the "
              "strike of the minute in which the lines cross. The stop is chosen by eye, 10 to 25 points in the examples: the middle, 17.5, is 8 rupees on NIFTY "
              "(divided by 2.2), and 1:2, the least the trader asks for, makes the target 16; how larger moves are ridden is kept for another video. 'Too far apart' "
              "was shown at 680 against 687: 7 rupees, 3.2 on NIFTY. The trader leaves a limit order at the lines; here prices are recorded once a minute, so the "
              "option is bought when a minute ends with its price there, within half a rupee. 'Get out when it turns down' is read as the lines crossing back. The "
              "hours (9:20 to 14:45, out at 15:15) and three trades a day are ours.")
def _(D, Q):
    a, b = T("09:15"), min(D.upto, T("14:45")); q = np.arange(a, b + 1); q = q[np.isfinite(D.Cf[q])]; out = []
    atm = dict(zip(q.tolist(), (np.floor(D.Cf[q] / 50 + .5) * 50).astype(int).tolist()))
    for s in (1, -1):
        for K in sorted(set(atm.values())):
            C = P.opt_chart(D, s, K, 0, 1)
            if C is None: continue
            x0 = max(C.off - 75, 0); n = C.off - x0; cc = C.c[x0:]; u, w = E.ema(cc, 8), E.ema(cc, 16)               # 75 minutes of yesterday to run in
            f, g, c, l = u.tolist(), w.tolist(), cc.tolist(), C.l[x0:].tolist(); ex = None; up = clear = False; last = None
            for j in range(max(n - 1, 0), n + b + 1):
                if not (f[j] == f[j] and g[j] == g[j]): continue
                m = j - n
                if last is not None and f[j] > g[j] and not last: up, clear = atm.get(m) == K, False      # the cross: the contract is fixed here
                elif not f[j] > g[j] or f[j] - g[j] > Q["far"]: up = False    # crossed back, or too far apart
                elif up and not clear: clear = l[j] > f[j]                    # the whole minute above both lines
                elif up and g[j] - Q["tol"] <= c[j] <= f[j] + Q["tol"]:
                    if ex is None:
                        ex = np.zeros(375, bool)
                        with np.errstate(invalid="ignore"): ex[:] = (u < w)[n:]
                    out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], sig=ex, tag="back at the 8 and 16 EMA")); up = False
                last = f[j] > g[j]
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-232
@strat("R2-232", "1-minute widening channel, candle beyond its midline, RSI across its own average", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", n=20, k=2.0, rsi=14, avg=14),
       notes="1-minute NIFTY with a channel around the price and RSI with its own moving average. While the channel is widening, a green candle that closes above "
             "the channel's midline with RSI above its average buys the ATM call; a red candle under the midline with RSI below its average buys the put. While the "
             "channel is narrow nothing is bought. There is no price stop and no target, as in the video: the option is sold when a candle closes with RSI back on "
             "the other side of its average. One trade each time RSI crosses its average, at most three a day.",
       filled="The video trades Bank Nifty: played on NIFTY; it has no points to convert. The channel is a free indicator by LuxAlgo whose name cannot be made out "
              "from the captions; the trader compares it to Bollinger Bands, so these stand in (20 candles, 2 deviations), and the 'red line' to be crossed is taken "
              "as the midline that is named later. 'Widening' has no number: the bands must be further apart than on average over the last 20 candles. Neither RSI "
              "length is stated: RSI 14 with its 14-candle simple average, the usual setting. Selling options in a narrow channel, which the trader suggests, is left "
              "out. ATM strike of this week, the hours (9:20 to 14:45, out at 15:15) and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); a = H.off; r = H.ind("rsi", Q["rsi"]); v = E.sma(r, Q["avg"]); lo, mid, hi = H.ind("bb", Q["n"], Q["k"]); w = hi - lo; wide = E.sma(w, Q["n"]); out = []; side = 0; done = True
    with np.errstate(invalid="ignore"): ex = {s: sig_from(D, 1, s * (r - v)[a:] < 0) for s in (1, -1)}
    for i in H.today("09:15", "14:45"):
        s = 1 if r[i] > v[i] else -1 if r[i] < v[i] else 0
        if s and s != side: done = side == 0 and s == np.sign(r[i - 1] - v[i - 1]); side = s     # RSI has crossed its average (a cross of yesterday does not count)
        m = int(H.m[i])
        if done or s != side or m < T("09:20") or P.color(H, i) != s or not s * (H.c[i] - mid[i]) > 0 or not w[i] > wide[i]: continue
        out.append(I(D, s, m, sig=ex[s], tag="RSI across its average, channel widening")); done = True
    return out


# ------------------------------------------------------------------------------------------------------ R2-240
@strat("R2-240", "RSI through 60 on NIFTY and on the ATM option together, 15-minute charts", "buy",
       P=dict(strike="sig", maxn=2, t0="09:29", t1="14:45", up=60.0, dn=40.0, rsi=14, sl=.20, tp=.43),
       notes="15-minute charts of NIFTY, the ATM call and the ATM put, each with RSI. When a candle closes with RSI above 60 both on NIFTY and on the call, and the "
             "candle before did not have both, the call is bought; when NIFTY's RSI is below 40 and the put's own RSI above 60, the put. While RSI stays between 40 "
             "and 60 it is a sideways day and nothing is done. The stop is 20% under the price paid, the target 43% above it, and what is still open is sold at 3:15 "
             "pm. At most two trades a day.",
       filled="The video trades Bank Nifty and a share: played on NIFTY, whose own chart stands in for the future. Exact entry, exit and stop are kept for the "
              "trader's paid class; only an example is given: bought at 1,500, a stop at 1,400 or 1,200, sold at 2,100 to 2,200. In per cent that is a stop of 7% or "
              "20% and a gain of 40% to 47%: the wider stop is used, because a weekly option moves more than the one shown, and the middle of the gain, 43%. For puts "
              "the trader only says to buy them when the market falls: the levels are the mirror. That the other option's RSI is then below 40 is told as what "
              "follows and is no condition here. The setup is called an expiry special, but the days shown are ordinary ones, weeks before those options expire: it "
              "is played every day. RSI 14, this week's expiry, the hours (first candle to 14:45) and two trades a day are ours. An option candle on this desk is made of one "
              "recorded price a minute.")
def _(D, Q):
    H = P.hist(D, 15, 5); r = H.ind("rsi", Q["rsi"]); out = []
    side = lambda i: 1 if r[i] > Q["up"] else -1 if r[i] < Q["dn"] else 0
    for i in H.today("09:29", "14:45"):
        s = side(i)
        if not s: continue
        m = int(H.m[i]); K = D.atm(m); C = P.opt_chart(D, s, K, 0, 15, 3)
        if C is None: continue
        q = C.ind("rsi", Q["rsi"]); j = C.off + i - H.off
        if j < 1 or not q[j] > Q["up"] or (side(i - 1) == s and q[j - 1] > Q["up"]): continue
        out.append(opt_intent(s, m, K, 0, pstop_x=Q["sl"], ptgt_x=Q["tp"], tag="RSI through " + ("60" if s > 0 else "40") + " on NIFTY, 60 on the option"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-241
@strat("R2-241", "RSI turning back at the 60 and 40 lines, held until it reaches the other one", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", up=60.0, dn=40.0, rsi=14),
       notes="5-minute NIFTY with RSI and lines at 60, 50 and 40. When RSI has been above the 60 line and a candle closes with it back at or under 60, the ATM put "
             "is bought; when RSI has been below the 40 line and a candle closes with it back at 40 or above, the ATM call. The put is held until RSI has gone below "
             "40, the call until it has gone above 60. The stop is just beyond the highest (for calls the lowest) price made while RSI was out there. At most two "
             "trades a day, out at 3:15 pm.",
       filled="The video trades Bank Nifty: played on NIFTY; it has no points to convert. Its captions are badly broken, so the rule is put together from the parts "
              "that can be read and the chapter titles: a call 'below the forty point' and on a 'breakout above key levels', a put above the red 60 line, 'from where "
              "the movement comes back', and a position held until RSI is 'below green'. Green is read as the 40 line, and the exit of the call as the mirror of the "
              "put's; a candle that carries RSI past both lines at once is left out, because the trade would be over as it begins. The 50 line has no job that can be "
              "made out and is not used. No stop is stated: beyond the turning point, 10 to 40 NIFTY points away. RSI 14, "
              "the 5-minute chart, ATM strike of this week, the hours (9:20 to 14:45) and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); r = H.ind("rsi", Q["rsi"]); a = H.off; out = []
    with np.errstate(invalid="ignore"): ex = {1: sig_from(D, 5, r[a:] > Q["up"]), -1: sig_from(D, 5, r[a:] < Q["dn"])}
    for i in H.today("09:20", "14:45"):
        s = 1 if r[i - 1] < Q["dn"] <= r[i] else -1 if r[i - 1] > Q["up"] >= r[i] else 0
        if not s or (r[i] > Q["up"] if s > 0 else r[i] < Q["dn"]): continue   # it has jumped to the other line at once: nothing left to hold for
        k = i - 1; lv = Q["dn"] if s > 0 else Q["up"]
        while k > 0 and s * (lv - r[k - 1]) > 0: k -= 1                       # the candles during which RSI was beyond its line
        m = int(H.m[i]); far = float(np.nanmin(H.l[k:i + 1]) if s > 0 else np.nanmax(H.h[k:i + 1]))
        out.append(I(D, s, m, P.stop_by(D, s, m, far), sig=ex[s], tag="RSI back " + ("above 40" if s > 0 else "under 60")))
    return out
