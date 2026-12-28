"""Coder 101: R2-305 (3 pm scalp on the call's own 2:58 candle), R2-306 (5-minute Standard Error Bands, back to the mean on the 1-minute EMAs), R2-307 (base after a
one-way fall out of the opening range), R2-308-1, -2, -3 (sweep of yesterday's high, low, open or close with the 10 EMA: at once, after the retest, on the change of character)."""
import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, buy_stop_intent


def _order(out): return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-305
@strat("R2-305", "3 pm scalp: Rs 160 call above its own 2:58 candle on a falling day", "buy",
       P=dict(strike="sig", maxn=1, prem=160.0, sl=20.0, tp=22.0, until="15:05"),
       notes="A single small trade just before 3 pm: when NIFTY has been falling all day, a bounce of five to seven minutes is expected at 3 pm. At 2:57 the call of this week whose price is "
             "nearest to Rs 160 is chosen, and its price must first dip a little at 2:57 or 2:58. It is then bought as soon as it trades above the high of its own 2:58 candle. Stop 20 rupees "
             "under the price paid, target 22 rupees, and what is still held is sold at 15:15. On other days nothing is done.",
       filled="The captions only call the stop small: the 20 rupees stand in the channel's written description. The goal is spoken as 20 to 22 rupees and shown as 150 to 174: 22 is used. The "
              "option is to cost Rs 150 to 170: the strike nearest to 160 is taken even when none lies inside that band. 'The market has only been going down' is read as NIFTY below today's "
              "open and in the lower half of the day's range at 2:57. After a day that has been rising the trader expects a fall instead, but says this case can be ignored, and shows no entry "
              "for it: no puts. The dip of 2 to 4 rupees is asked for without a size. No exit after the five to seven minutes is taught: the order waits until 3:05 and the exit at 15:15 is "
              "ours. One price a minute is recorded, so the option's candle is made of the prices at its start and end.")
def _(D, Q):
    a, b, m = T("14:56"), T("14:57"), T("14:58"); x = float(D.Cf[b])
    hi, lo = P.so_far(D, b)
    if not (x < D.open and x < (hi + lo) / 2): return []
    K = D.by_premium(1, b, Q["prem"], 0); o = D.opt(1, K, 0) if K is not None else None
    if o is None or not np.isfinite(o["h"][m]): return []
    if not min(o["cf"][b], o["cf"][m]) < o["cf"][a]: return []                # the small dip before the bounce
    return [buy_stop_intent(1, m, K, 0, round(float(o["h"][m]) + .05, 2), Q["until"], pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag="call above its 2:58 candle")]


# ------------------------------------------------------------------------------------------------------ R2-306
def _se_bands(H, n, k, avg=3):
    """Standard Error Bands as the chart programs draw them: the end of the regression line through the last n closes, k standard errors of that line to each side, both
    averaged over 3 candles -> (lower, upper)"""
    key = ("s101seb", n, k, avg)
    if key not in H._c:
        ok = np.isfinite(H.c); y = H.c[ok]; lo, up = np.full(len(y), np.nan), np.full(len(y), np.nan)
        if len(y) >= n:
            W = np.lib.stride_tricks.sliding_window_view(y, n); mean = W.mean(1); Z = W - mean[:, None]; x = np.arange(n) - (n - 1) / 2; sx = float((x * x).sum())
            b = Z @ x / sx; end = mean + b * (n - 1) / 2; se = np.sqrt(np.maximum((Z * Z).sum(1) - b * b * sx, 0) / (n - 2))
            lo[n - 1:], up[n - 1:] = end - k * se, end + k * se; lo, up = E.sma(lo, avg), E.sma(up, avg)
        H._c[key] = tuple(E._spread(ok, z, len(H.c)) for z in (lo, up))
    return H._c[key]


def _ema_exit(D, f, w, s):
    """exit array [375] of a trade on side s: the fast average f has crossed the slow one w against the trade and the candle of that cross is then broken (its low for a call, its
    high for a put) while the averages still stand that way"""
    ex = np.zeros(375, bool); lv = None; X = D.L if s > 0 else D.H
    for q in range(1, 375):
        if not (np.isfinite(D.C[q]) and np.isfinite(f[q])): continue
        if lv is not None and s * (X[q] - lv) < 0: ex[q] = True
        if s * (f[q] - w[q]) >= 0: lv = None
        elif s * (f[q - 1] - w[q - 1]) >= 0: lv = float(X[q])
    return ex


@strat("R2-306", "5-minute candle outside the Standard Error Bands, 1-minute EMA scalp back", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", n=50, k=2.0, wick=2.0, tp=22.5),
       notes="A scalp back towards the mean. A 5-minute NIFTY candle that stands completely above the upper Standard Error Band (50 candles, 2 errors) allows only puts for the rest of the day, "
             "one completely below the lower band only calls. The entry comes from the 1-minute chart with the 5, 15 and 50 EMA: the candle on which they fall into order, 5 under 15 under 50, "
             "is marked, and the ATM put is bought when NIFTY falls through its low (mirror for the call). Sold at 22.5 NIFTY points of profit; the stop is the 5 EMA going back over the 50 "
             "EMA, once the high of that candle is broken too. Up to three trades a day.",
       filled="The video names no option: the ATM option of this week is bought. The 1-minute entry is only pointed at on the chart: the three averages coming into order is our reading, chosen "
              "because it is the one that fits the times and points told for 27 May and 30 June 2026. That the candle's low must break comes from one remark, that its high must break for the "
              "stop from another. There is no fixed stop in points, as taught (losses of 8 to 20 points are expected). The target is spoken as 20 to 25 points: the middle; leaving earlier on a "
              "reversal candle, offered as a choice, is left out. A wick of up to 2 points inside the band is allowed, as in the trader's own examples ('99.9% of the candle'). The last candle "
              "of the day is not used, as the trader says; the signal holds until a candle leaves the other band. The bands are averaged over 3 candles, the usual setting. Entries 9:20 to "
              "14:45, three trades and the exit at 15:15 are ours.")
def _(D, Q):
    H, M1 = P.hist(D, 5, 2), P.hist(D, 1, 1); lo, up = _se_bands(H, Q["n"], Q["k"]); side = np.zeros(375, int); out = []
    for i in H.today("09:15", "15:14"):                                       # the side the last candle outside the bands allows
        if H.l[i] > up[i] - Q["wick"]: side[int(H.m[i]):] = -1
        elif H.h[i] < lo[i] + Q["wick"]: side[int(H.m[i]):] = 1
    if not side.any() or M1.off < 1: return []
    a = M1.off; e5, e15, e50 = (M1.ind("ema", n)[a - 1:] for n in (5, 15, 50))                 # one candle of yesterday in front: minute q is at q + 1
    for s in (1, -1):
        if not (side == s).any(): continue
        with np.errstate(invalid="ignore"): far = (s * (e5 - e15) > 0) & (s * (e15 - e50) > 0)       # the three in order
        ex = _ema_exit(D, e5[1:], e50[1:], s); X = D.H if s > 0 else D.L; lv = None
        for q in range(0, T("14:45") + 1):
            if not np.isfinite(D.C[q]): continue
            if lv is not None and side[q] == s and s * (X[q] - lv) > 0:       # the signal candle is broken
                out.append(I(D, s, q, pts=Q["tp"], sig=ex, tag="back up from under the lower band" if s > 0 else "back down from above the upper band")); lv = None
            if not far[q + 1] or side[q] != s: lv = None
            elif not far[q]: lv = float(X[q])
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-307
def _began(h, l, u0, t, back):
    """where the one-way fall to the low of candle t began: the highest candle from u0 on after which the price never rose again by more than the share `back` of the whole
    way down -> index or None"""
    x, y = h[u0:t + 1], l[u0:t + 1]
    if len(x) < 2: return None
    with np.errstate(invalid="ignore"):
        later = np.fmax.accumulate(x[::-1])[::-1][1:]; rise = np.fmax.accumulate((later - y[:-1])[::-1])[::-1]; inside = np.append(rise[1:], -np.inf)
        f = np.flatnonzero((x[:-1] >= later) & (inside <= back * (x[:-1] - y[-1])))
    return u0 + int(f[np.argmax(x[f])]) if len(f) else None


@strat("R2-307", "Base and trend line broken after a one-way fall, booked at the broken support", "buy",
       P=dict(strike="otm1", maxn=3, t0="09:31", t1="14:45", fall=.25, look=90, back=1 / 3, age=60, zone=.25),
       notes="1-minute NIFTY: after the first 15 minutes the price falls one way through the low of that range, by at least a quarter of an average day's range. The first green candles are "
             "left alone; near the low a base must form with two separate lows and six narrow candles. When NIFTY breaks above that stretch and above the falling line over the last two lower "
             "highs, two lots of the call one strike out of the money are bought, with the stop just under the base. One lot is sold at the support that had been broken, the other where the "
             "fall began, or once NIFTY gives back half the risk from its best price after the first target. A one-way rise is played upside down with the put; one trade a fall, three a day at "
             "most.",
       filled="Shown on one live trade and found by eye, so the numbers are ours, chosen so that the rule finds that trade (18 December 2025, 10:06, target the 25,800 zone): a fall of at most "
              "90 minutes without a pull-back of more than a third, the base in its lower half and at most an hour after the low, six candles within 2.5 average candles. The broken support is "
              "the low of the first 15 minutes, or half-way to the final target when that is nearer than the risk. The trader sold five sixths at the first target, then moved the stop close "
              "(107 after an entry at 98) and under each closed candle: here one of two lots, and a trailing stop of half the risk. Only taken when the final target is at least twice the risk "
              "away. The strike is not spoken: at the Rs 98 named only the call one step above NIFTY fits. The safer stop at the day's low is not used, the put side is not shown. Entries 9:31 "
              "to 14:45 and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); a = H.off; orh, orl = P.first_range(D, 15); need = Q["fall"] * P.adr(D, 10); out = []
    if not np.isfinite(orh) or not need > 0: return []
    idx = H.today("09:31", "14:45")
    for s in (1, -1):                                                         # s -1: the same upside down, after a one-way rise
        h, l, c = (H.h, H.l, H.c) if s > 0 else (-H.l, -H.h, -H.c); broken = orl if s > 0 else -orh; done, start = set(), {}
        for i in idx:
            if i - a < 8 or not h[i] > h[i - 6:i].max(): continue
            t = a + int(np.nanargmin(l[a:i]))
            if i - t > Q["age"]: continue
            if t not in start: start[t] = _began(h, l, max(a, t - Q["look"]), t, Q["back"])
            u = start[t]
            if u is None or u in done: continue
            b = P.box(H, i)                                                   # the six candles before are a narrow stretch, and the price goes past it
            if b is None: continue
            bh, bl = b if s > 0 else (-b[1], -b[0]); low, top = float(l[t]), float(h[u]); fall = top - low
            if fall < need or not low < broken < top or bh > low + fall / 2: continue           # a large fall through the opening range's low, the base in its lower half
            if sum(x > u and s * p <= low + Q["zone"] * fall for x, p in P.last_swings(H, i - 1, -s, 6, 2, True)) < 2: continue        # a W: two lows near the bottom
            S = [(x, s * p) for x, p in P.last_swings(H, i - 1, s, 8, 2, True) if x > u] + [(u, top)]
            x1, y1 = S[0]; x0, y0 = next(((x, y) for x, y in S[1:] if y > y1), (u, top))
            if x1 > x0 and not h[i] > y1 + (y1 - y0) / (x1 - x0) * (i - x1): continue           # the falling line over the last two lower highs is broken too
            m = int(H.m[i]); st = P.stop_by(D, s, m, s * bl); px = float(D.Cf[m]); R = abs(px - st); far = top - c[i]
            if far < 2 * R: continue                                          # "the reward looks good against the risk"
            d1 = broken - c[i] if broken - c[i] >= R else far / 2; done.add(u)                   # one trade a fall
            out.append(I(D, s, m, st, tgt=px + s * d1, itgt2=px + s * far, itrail=(d1, R / 2), tag="base broken upwards after a fall" if s > 0 else "base broken downwards after a rise"))
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-308: sweeps of yesterday's prices
def _sweeps(D, H, last=10):
    """yesterday's open, high, low and close: a support when today opened above it, a resistance when below. Every time the price of the candles H goes through one of them and a
    candle closes back on the first side within `last` candles -> [(that candle, side of the trade, level, furthest price beyond it, first candle beyond it)] by time"""
    key = ("s101swp", last)
    if key not in H._c:
        idx, best = H.today("09:15", "15:14"), {}
        for v in (D.PO, D.PH, D.PL, D.PC):
            if not np.isfinite(v) or v == D.open: continue
            s = 1 if v < D.open else -1; X = H.l if s > 0 else H.h; j0 = None
            for i in idx:
                x = float(X[i])
                if j0 is None:
                    if not s * (x - v) < 0: continue
                    j0, ext = i, x
                elif s * (x - ext) < 0: ext = x
                if s * (H.c[i] - v) > 0:
                    if i - j0 < last and ((i, s) not in best or s * (ext - best[i, s][3]) < 0): best[i, s] = (i, s, float(v), ext, j0)
                    j0 = None
        H._c[key] = sorted(best.values())
    return H._c[key]


@strat("R2-308-1", "Sweep of yesterday's high, low, open or close with the 10 EMA, 1:3", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", last=10, wait=3, most=50.0, reward=3.0),
       notes="Yesterday's open, high, low and close are the only levels: a support when today opened above it, a resistance when below. On the 3-minute NIFTY chart the price goes through a "
             "level and a candle closes back on the first side within half an hour: a liquidity sweep. After a swept support the ATM call is bought when the high of that candle breaks within "
             "the next three candles, but only while the 10 EMA rises. After a swept resistance the put is bought under the low of the candle, with the EMA falling. Stop just beyond the end of "
             "the sweep, target three times the risk.",
       filled="The captions swallow the figure of the target: 1:3 fits the sum given (three winners in ten trades still pay), the channel's text says 1:2 or better. The chart may be 1 or 3 "
              "minutes: 3, as in the examples. Ours are: at most half an hour beyond the level, three candles for the break, a stop of 10 to 50 NIFTY points (in place of a 91-point stop the "
              "trader takes 50 or 40). The expiry is not spoken: this week's ATM option ('at the money or slightly out of it'). A sideways day inside the levels sweeps nothing and so brings no "
              "trade. Entries 9:20 to 14:45 (a signal at 2:57 pm is waved off in the video), two trades a day and the exit at 15:15 are ours. The trader expects only two to five trades a month; "
              "this reading finds more.")
def _(D, Q):
    H = P.hist(D, 3, 2); e = H.ind("ema", 10); out = {}
    for i, s, v, ext, j0 in _sweeps(D, H, Q["last"]):
        m0 = int(H.m[i]); lv = float(H.h[i] if s > 0 else H.l[i]); X, Y = (D.H, D.L) if s > 0 else (D.L, D.H)
        for q in range(m0 + 1, min(m0 + 1 + 3 * Q["wait"], 375)):
            if s * (Y[q] - ext) < 0: break                                    # the end of the sweep is passed first
            if s * (X[q] - lv) > 0:                                           # the candle that closed back is broken: only with the slope of the average
                k = P.at(H, q)
                if s * (e[k] - e[k - 1]) > 0: out.setdefault((q, s), I(D, s, q, P.stop_by(D, s, q, ext, 10, Q["most"]), rr=Q["reward"], tag="sweep under a level, back above" if s > 0 else "sweep over a level, back under"))
                break
    return _order(out.values())


# ------------------------------------------------------------------------------------------------------ R2-308-2
@strat("R2-308-2", "Sweep of yesterday's levels, retest, then the break with the 10 EMA", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", last=10, look=20, away=.001, tol=.0005, most=50.0, reward=3.0),
       notes="The second, more patient way into the sweep of yesterday's open, high, low or close. After a 3-minute candle has closed back above a swept support, the call is not bought at "
             "once. NIFTY must move away from the level by at least 0.1%, come back to it without a candle closing underneath (the retest), and then break the high made in between while the 10 "
             "EMA rises: then the ATM call is bought. Stop just under the low of the retest, target three times the risk. The mirror at a swept resistance buys the put.",
       filled="This second way is only sketched, without an example day. Ours are: 0.1% away, back to within 0.05% of the level (about 12 points), all within an hour after the sweep. The stop "
              "is only shown on the screen ('the stop will be here'): put under the low of the retest, 10 to 50 NIFTY points away. The figure of the target is swallowed by the captions: 1:3 "
              "fits the sum given, the channel's text says 1:2 or better. The 3-minute chart is that of the examples; this week's ATM option, entries 9:20 to 14:45, two trades a day and the "
              "exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 3, 2); e = H.ind("ema", 10); idx = H.today("09:15", "15:14"); out = {}
    for i, s, v, ext, j0 in _sweeps(D, H, Q["last"]):
        h, l, c = (H.h, H.l, H.c) if s > 0 else (-H.l, -H.h, -H.c); X, Y = (D.H, D.L) if s > 0 else (-D.L, -D.H); w = s * v; top, low = float(h[i]), None
        for j in (x for x in idx if i < x <= i + Q["look"]):                  # away from the level and back to it
            if c[j] < w: break
            if top - w >= Q["away"] * v and l[j] <= w + Q["tol"] * v: low = float(l[j]); break
            top = max(top, float(h[j]))
        if low is None: continue
        for q in range(int(H.m[j]) + 1, min(int(H.m[i]) + 1 + 3 * Q["look"], 375)):
            if not np.isfinite(D.C[q]): continue
            low = min(low, float(Y[q])); k = P.at(H, q)
            if X[q] > top:                                                    # the high made before the retest is broken
                if s * (e[k] - e[k - 1]) > 0: out.setdefault((q, s), I(D, s, q, P.stop_by(D, s, q, s * low, 10, Q["most"]), rr=Q["reward"], tag="retest held, high broken" if s > 0 else "retest held, low broken"))
                break
            if H.m[k] == q and c[k] < w: break                                # a candle closes through the level again
    return _order(out.values())


# ------------------------------------------------------------------------------------------------------ R2-308-3
@strat("R2-308-3", "Sweep against the 10 EMA, entry on the change of character with RSI", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", last=10, look=40, rsi=60.0, most=50.0, reward=3.0),
       notes="For a sweep of yesterday's open, high, low or close that comes while the 10 EMA on 3 minutes still runs against the trade. After a swept support the first break upwards is then "
             "left alone. The ATM call is bought only at the change of character: within two hours a 3-minute candle closes above the high that lies between the last low and the low it had "
             "broken, with the RSI 14 above 60. Stop under that candle, at most 50 NIFTY points and never under the whole swing; target three times the risk. The mirror after a swept "
             "resistance buys the put, with the RSI below 40.",
       filled="Taken from one example, 3 June 2026 (a swing of 91 points, a stop of 40 to 50 instead): the rule finds it, at 12:32. That the high between the last two lows counts, each the "
              "lowest of its last hour, is read from that chart. The RSI stood at 71 there; 'above 60 is the highway' sets the limit, its length of 14 is ours. The trader enters as soon as the "
              "high breaks: here at the close of the candle, since the RSI is read there. The stop named is 50 points, or 40 a little under the middle of a candle: here under the candle that "
              "broke the high, 10 to 50 points. The put side is not shown. The target (1:3) is swallowed by the captions as in the first way. Two hours at most after the sweep, entries 9:20 to "
              "14:45, two trades a day and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 3, 2); e, r = H.ind("ema", 10), H.ind("rsi", 14); idx = H.today("09:15", "14:45"); out = {}; z = H.off
    for i, s, v, ext, j0 in _sweeps(D, H, Q["last"]):
        if not s * (e[i] - e[i - 1]) < 0: continue                            # only when the average still runs against the trade
        h, l, c = (H.h, H.l, H.c) if s > 0 else (-H.l, -H.h, -H.c); new = lambda x: l[x] <= l[max(z, x - 20):x + 1].min()           # the lowest of the last hour
        for j in (x for x in idx if i < x <= i + Q["look"]):
            t = j0 + int(np.argmin(l[j0:j]))                                  # the last low, not broken any more, and the low before it, which it had broken
            p = next((x for x, _p in P.last_swings(H, t, -s, 12, 2, True) if x < t and l[t] < l[x] and new(x)), None) if new(t) else None
            if p is None: continue
            lv = float(h[p:t + 1].max())                                      # the high between the two: the change of character
            if c[j] > lv and l[j] >= l[t] and not (c[t:j] > lv).any():
                m = int(H.m[j]); rs = r[j] if s > 0 else 100 - r[j]
                if rs >= Q["rsi"]: out.setdefault((m, s), I(D, s, m, P.stop_by(D, s, m, s * l[j], 10, Q["most"]), rr=Q["reward"], tag="high broken after lower lows" if s > 0 else "low broken after higher highs"))
    return _order(out.values())
