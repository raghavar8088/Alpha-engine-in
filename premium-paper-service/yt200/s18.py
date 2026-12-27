"""Coder 18: R1-173 (48 EMA high / low channel), R1-196 (option's own lower Bollinger Band, 1-minute Heikin Ashi), R1-202 (2-minute 9/20 EMA gap), R1-215
(call and put of equal premium, the winning leg shifted), R1-231 (average ribbon and Supertrend outside the Bollinger Band), R1-252 (Heikin Ashi reversal off
the Bollinger Band), R1-268 (call above the 38.2% line on a heavy down day)."""
from datetime import date

import numpy as np
from yt200 import book as B, eng as E, pats as P
from yt200.kit import strat, T, I, legs_intent, buy_stop_intent, sig_from, touch_after


# ------------------------------------------------------------------------------------------------------ R1-173
@strat("R1-173", "48 EMA high and low channel, first 5-minute close outside it", "buy",
       P=dict(maxn=2, t0="09:19", t1="14:45", n=48, osc=9, soon=80.0, late=85.0),
       notes="5-minute NIFTY with the 48 EMA of the highs and the 48 EMA of the lows as a channel. Inside it there is no trade. The first candle that closes above both "
             "lines buys the ATM call, the first that closes below both buys the ATM put, with the stop just beyond that candle. The trade is left as soon as a candle "
             "closes back through the channel's far line, which moves on with every candle; if the signal comes again, it is taken again. A trade that began "
             "with the oscillator at 60 or lower (40 or higher for the put) is booked when it reaches 80 (20); any other one when it reaches 85 (15).",
       filled="How the trader's script colours the channel is not shown; it is played as they describe it: green above both lines, blue inside, red below. The stop is "
              "'this candle's own': 1 point beyond its low or high, 10 to 40 NIFTY points (32 in the example). Their changed Hilega Milega indicator is hidden: RSI 9, "
              "on which the usual one is built, gives the exit levels, and its own buy and sell marks are left out. Of 3 and 5 minutes, 5 is used, as they call it the "
              "more reliable. They like selling a put better than buying the call: only the buying is played. Ours: this week's ATM option, signals from the first candle's "
              "close (9:20) to 14:45, two trades a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); up, dn, r = H.ind("ema", Q["n"], "h"), H.ind("ema", Q["n"], "l"), H.ind("rsi", Q["osc"]); a = H.off; out = []
    with np.errstate(invalid="ignore"): col = np.where(H.c > up, 1, np.where(H.c < dn, -1, 0))
    for i in H.today("09:19", "14:45"):
        s = int(col[i])
        if not s or col[i - 1] == s: continue
        m = int(H.m[i]); y = 50 + s * (r - 50); lim = Q["soon"] if y[i] <= 60 else Q["late"]
        with np.errstate(invalid="ignore"): ex = sig_from(D, 5, (s * (H.c - (dn if s > 0 else up)) < 0)[a:] | ((y >= lim) & (np.roll(y, 1) < lim))[a:])
        out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), sig=ex, tag="close outside the 48 EMA channel"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-196
def _preopen(D):
    """the side the pre-open list favours: the 50 NIFTY shares by their opening price against yesterday's close (+1 more risers, -1 more fallers)"""
    n = 0
    for x in E.NIFTY50:
        b = D.stk(x)
        if b is not None and np.isfinite(b["o"][0]) and np.isfinite(b["pc"]): n += int(np.sign(b["o"][0] - b["pc"]))
    return 1 if n > 0 or (n == 0 and D.gap >= 0) else -1


@strat("R1-196", "Option's lower Bollinger Band touched, green Heikin Ashi candle broken, 1-minute", "buy",
       P=dict(strike="sig", maxn=1, t0="09:20", t1="12:20", buf=1.0, book=.05),
       notes="The strike nearest NIFTY's opening price is fixed for the day. If more NIFTY shares open below yesterday's close than above it, the put's chart is watched, "
             "otherwise the call's: 1-minute Heikin Ashi candles with Bollinger Bands (20, 2). After the premium has touched the lower band, the first green candle is "
             "waited for, and the option is bought if the very next candle breaks its high; if not, a new touch is needed. Stop just under the low of that dip, "
             "booked at 5% of the premium, one trade a day, in the first half of the session only.",
       filled="No exact exit is given: 'leave once Rs 2,000 to 3,000 is made' on a capital of Rs 50,000 is about 5% of the premium. The NSE pre-open list of risers and "
              "fallers is not recorded: the opening prices of the 50 NIFTY shares stand in. The swing low is the lowest price since the premium was last above its middle band, "
              "and the small buffer is Rs 1. A doji or hammer only makes the trader alert, so it is not a condition. The other option's chart, which they allow when "
              "the first one gives nothing, is left out, because beginners are told to stay with the favoured side. Only one price a minute is recorded: the highs and lows between them, for "
              "the break and for the stop, are estimated from NIFTY's own candle. Ours: this week's expiry, start at 9:20, 'first half' until 12:20, out at 15:15.")
def _(D, Q):
    s = _preopen(D); K = D.atm(0, D.open); H = P.opt_chart(D, s, K, 0, 1); out = []; armed = False
    if H is None: return out
    o, h, l, c = E.heikin(H.o, H.h, H.l, H.c); lo, mid, _u = E.bollinger(c, 20, 2.0); z = i0 = max(H.off - 60, 0); X = B.px_of(D); x = {"cp": s, "K": K, "exp": D.near}
    for i in range(i0, H.off + H.n):
        if not (np.isfinite(c[i]) and np.isfinite(lo[i])): continue
        if c[i] > mid[i]: z = i + 1                                            # the dip starts after the last close above the middle band
        armed = armed or l[i] <= lo[i]; m = int(H.m[i])
        if not armed or not c[i] > o[i]: continue
        armed = False
        if not T("09:20") <= m <= T("12:20"): continue
        r = [X.reach(x, q) for q in range(max(m - max(i - z, 0), 0), m + 1)]; low = min([float(l[min(z, i):i + 1].min())] + [y[1] for y in r if y]); top = max(float(h[i]), r[-1][2] if r[-1] else 0.0)
        out.append(buy_stop_intent(s, m, K, 0, round(top + .05, 2), m + 2, max(low - Q["buf"], .05), ptgt_x=Q["book"], tag="lower band, green candle broken"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-202
@strat("R1-202", "2-minute 9/20 EMA cross, bought back in the gap, stop at the last swing, 1:1", "buy",
       P=dict(strike="itm1", maxn=3, t0="09:20", t1="14:45", rr_t=1.0),
       notes="2-minute NIFTY with the 9 and 20 EMA. After the 9 has crossed above the 20 and the price has moved away, the first candle that comes back into the gap between "
             "the two lines and closes above the 20 buys a call one strike in the money; the mirror after a cross down buys the put. Stop at the previous swing low (high "
             "for the put), target the same distance, both placed with the order and left alone. After a new move away the next return is bought too.",
       filled="This video only recaps the setup in one sentence. The exact entry, the first return into the gap and not the cross itself, comes from the same channel's "
              "earlier video (our V299); unlike there, the stop is the swing low and not 15 points, and ADX is not named, so it is not used. The swing low is the last one with "
              "two higher lows on each side (or the lowest price since), held between 10 and 40 NIFTY points (30 in the demo). The option they buy has a delta of 0.5 to 0.6; "
              "the demo's put was one strike in the money, so that is used. That NIFTY had turned from higher highs to lower lows in the demo is not an extra "
              "condition here. Ours: this week's expiry, 9:20 to 14:45, three trades a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 2, 1); a, b = H.ind("ema", 9), H.ind("ema", 20); out = []; d = 0; away = False
    for i in range(len(H.c)):
        if not (np.isfinite(H.c[i]) and np.isfinite(b[i])): continue
        s = 1 if a[i] > b[i] else -1; clear = H.l[i] > a[i] if s > 0 else H.h[i] < a[i]
        if s != d: d, away = s, bool(clear); continue                          # the cross itself is not bought
        if clear: away = True
        elif away and s * (H.c[i] - b[i]) > 0:
            away = False; m = int(H.m[i]); L = P.last_swings(H, i, -s, 1, 2) if T("09:20") <= m <= T("14:45") else None
            if L: x = L[0][0]; out.append(I(D, s, m, P.stop_by(D, s, m, float(H.l[x:i + 1].min() if s > 0 else H.h[x:i + 1].max())), rr=Q["rr_t"], tag="back in the 9/20 gap"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-215
def _match(D, s, m, px, e):
    """the strike in steps of 100 whose option (side s) costs nearest px at minute m"""
    L = [(abs(P.prem(D, s, K, m, e) - px), K) for K in D.strikes(m, e) if K % 100 == 0]; L = [x for x in L if x[0] == x[0]]; return min(L)[1] if L else None


def _pair(D, m, e):
    """the call nearest NIFTY's price in steps of 100, and the put that costs about the same"""
    K = int(D.Cf[m] / 100 + .5) * 100; px = P.prem(D, 1, K, m, e) if D.quoted(1, K, m, e) else np.nan; p = _match(D, -1, m, px, e) if px == px else None
    return None if p is None else (K, p)


def _shift(D, Q, pos, m):
    """once a day at 9:30: the leg in profit is sold and its side bought again at the other leg's price"""
    if pos.m0 >= 0 or m < T("09:30") - 1 or pos.x.get("day") == D.d: return None
    pos.x["day"] = D.d; L = pos.legs; g = [(pos.price(i, m) / x["in"] - 1, i) for i, x in enumerate(L) if x["open"]]
    if len(g) != 2 or L[g[0][1]]["exp"] <= D.d or not np.isfinite(g[0][0] + g[1][0]) or max(g)[0] < Q["least"]: return None
    i, j = max(g)[1], min(g)[1]; s, e = L[i]["cp"], L[i]["e"]; K = _match(D, s, m, pos.price(j, m), e)
    if K is not None and s * (K - D.Cf[m]) <= Q["far"]: return None if K == L[i]["K"] else [("close", i, "profit booked, leg shifted"), ("open", s, K, 1, e, 1)]
    q = _pair(D, m, e); new = {} if q is None else {1: q[0], -1: q[1]}; go = [k for k in (i, j) if new.get(L[k]["cp"], L[k]["K"]) != L[k]["K"]]     # the same strike is kept
    return [("close", k, "both legs renewed") for k in go] + [("open", L[k]["cp"], new[L[k]["cp"]], 1, e, 1) for k in go] or None


@strat("R1-215", "Call and put of equal premium, the winning leg booked and bought again daily", "buy",
       P=dict(strike="sig", expiry="next", maxn=1, tx="15:15", least=.05, far=200.0), manage=_shift,
       notes="On the first session of a week at 9:30 the call nearest NIFTY's price (strikes in steps of 100) and the put that costs about the same are bought together. Every "
             "following day at 9:30: if one leg is in profit, it is sold and the same side is bought again at the strike that costs what the losing leg costs now; the loser "
             "is kept. If that strike would lie more than 200 points out of the money, both legs are sold and a new pair near the money is bought. If both lose, nothing is "
             "done. All out at 3 pm on the expiry day. There is no stop: the premium paid is the risk.",
       filled="Taught on monthly options from the month's first Monday to the monthly expiry. Those are not recorded: next week's options stand in, bought on a Monday (or the week's "
              "first session) and held to their expiry, about seven sessions, so a new pair starts every second week. No figure is given for 'a good profit' and only "
              "'very small' ones are to be skipped: 5% of the leg's price is the least here, as the trader booked 16 points on 320 and left 10 points alone. 'Too far out' "
              "was 300 to 500 points on monthly options: 200 on these. The daily look may be at any time; 9:30 is their simulator's. Open interest is not checked, "
              "only the liquid strikes in steps of 100 are used. A leg that would be sold and bought again at the same strike is simply kept. Nothing is shifted on the expiry day. One lot a side instead of two.")
def _(D, Q):
    w = lambda x: date.fromisoformat(x).isocalendar()[:2]
    if D.ix < 1 or w(D.IX.dates[D.ix - 1]) == w(D.d): return []
    m = T("09:30") - 1; q = _pair(D, m, 1) if np.isfinite(D.Cf[m]) else None
    return [] if q is None else [legs_intent(m, [(1, q[0], 1, 1), (-1, q[1], 1, 1)], carry="expiry", x_next="15:00", tag="call and put of equal price")]


# ------------------------------------------------------------------------------------------------------ R1-231
def _ribbon(H, Q):
    """the 7 average, and where the 7 / 10 ribbon stands: +1 green and above the band, -1 red and below it, else 0"""
    a, b = H.ind("ema", 7), H.ind("ema", 10); lo, _m, up = H.ind("bb", Q["bb"], Q["dev"])
    with np.errstate(invalid="ignore"): return a, np.where((a > b) & (a > up), 1, np.where((a < b) & (a < lo), -1, 0))


@strat("R1-231", "7/10 average ribbon outside the Bollinger Band with Supertrend beyond it, 5-minute", "buy",
       P=dict(strike="itm1", expiry="next", maxn=3, t0="09:19", t1="14:45", bb=15, dev=1.0, st=1.0, gap=2.0),
       notes="5-minute NIFTY with a ribbon of the 7 and 10 EMA, Bollinger Bands and Supertrend. The first candle at which the ribbon is green and above the band and a "
             "bullish Supertrend stands above the ribbon buys a call one strike in the money; the mirror below the band buys the put. No calls while the ribbon is below the band "
             "on the hourly chart, no puts while it is above it. The stop lies 2 points beyond the Supertrend line and moves with it; the trade is held until that "
             "line is broken or Supertrend turns. If the picture comes again, it is taken again.",
       filled="The settings of the band and of Supertrend are not spoken; only 15 is named as the band's average. With the usual 2 deviations the ribbon never left the band on any "
              "of 490 sessions, and with the usual Supertrend 10, 3 the line never stood outside the ribbon then. So the settings that can show the taught picture are used: band 15 "
              "with 1 deviation, Supertrend 10 with factor 1, which also turns near the last candle's high or low, as they describe. The averages are EMAs. That "
              "the band should widen from a narrow phase is not checked apart. The wish for at least 1:3 cannot be known before a trade without a target: left out. "
              "Their own oscillator belongs to a paid course: left out. Monthly options are preferred: next week's, the farthest recorded, stand in. Ours: 2 points of "
              "margin, 9:20 to 14:45, three trades a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); a, rib = _ribbon(H, Q); L, d = H.ind("st", 10, Q["st"]); Z = P.hist(D, 60, 6); big = _ribbon(Z, Q)[1]; o = H.off; out = []; line = np.full(375, np.nan)
    for j in range(o, o + H.n):
        if np.isfinite(L[j]): line[H.m[j] + 1:H.m[j] + 6] = L[j]                # the line of the last finished candle, minute by minute
    with np.errstate(invalid="ignore"):
        ok = np.where((rib == 1) & (d == 1) & (L > a), 1, np.where((rib == -1) & (d == -1) & (L < a), -1, 0))
        ex = {1: sig_from(D, 5, d[o:] < 0) | (D.L <= line - Q["gap"]), -1: sig_from(D, 5, d[o:] > 0) | (D.H >= line + Q["gap"])}
    for i in H.today("09:19", "14:45"):
        s = int(ok[i]); m = int(H.m[i])
        if not s or ok[i - 1] == s or big[P.at(Z, m)] == -s: continue
        st = float(L[i]) - s * Q["gap"]
        if s * (D.Cf[m] - st) > 2: out.append(I(D, s, m, st, sig=ex[s], tag="ribbon and Supertrend outside the band"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-252
def _gone(D, s, m, sl, tp, end):
    """the snapshot at which this week's ATM option bought after minute m leaves by its stop, target or the clock, by the book's own arithmetic; None while it is open"""
    X = B.px_of(D); x = {"cp": s, "K": D.atm(m), "exp": D.near}; k = B.key_of(x)
    u = next((u for u in range(m + 1, min(m + 1 + B.WAIT, D.upto + 2)) if X.quote(k, u)), None)
    if u is None: return m + 1 if D.upto >= m + B.WAIT else None
    px = round(X.quote(k, u)[1], 2); lo, hi = round(px * (1 - sl), 2), round(px + tp, 2)
    for q in range(u, min(D.upto, end - 1) + 1):
        r = X.reach(x, q)
        if r is not None and (r[1] <= lo or r[2] >= hi + .05): return q + 1
    return end if D.upto >= end - 1 else None


@strat("R1-252", "Heikin Ashi candle back inside the Bollinger Band, its high broken, 5-minute", "buy",
       P=dict(maxn=10, t0="09:20", t1="14:47", tx="15:09", tp=23.0, sl=(.48, .43, .37, .31, .24)),
       notes="5-minute Heikin Ashi candles of NIFTY with Bollinger Bands (20, 2). When one of the last five candles has dipped under the lower band and the last one is green and "
             "closes above that band, the ATM call is bought as soon as the next candle breaks its high. The mirror at the upper band, a red candle whose low is broken, buys "
             "the put. Target 23 points of premium; stop 24% to 48% of the premium, wider the nearer the expiry; all out at 3:09. After a target or stop the same side "
             "waits for the next full hour; a call and a put may run side by side.",
       filled="Shown on Bank Nifty: its target of 50 points of premium becomes 23 on NIFTY (Bank Nifty stands about 2.2 times as high). The stops by weekday are Monday 31%, "
              "Tuesday 37%, Wednesday 43%, Thursday 48% and Friday 24%; in one place the captions give Tuesday 43%, but 24, 31, 37, 43 and 48 is one row that grows "
              "towards the Thursday expiry of that time. NIFTY now expires on Tuesday, so the row follows the days to the expiry: 48% on the expiry day, 43% the day before, "
              "down to 24% with four or more days left. The last entry time is garbled ('3 4 7'): read as 2:47. The number of trades is not limited in the video; ten a day is "
              "the ceiling here. A day's loss limit and trailing on the 20 line are only suggested and not in their code: left out.")
def _(D, Q):
    H = P.hist(D, 5); o, h, l, c = E.heikin(H.o, H.h, H.l, H.c); lo, _m, up = E.bollinger(c, 20, 2.0); sl = Q["sl"][min(D.dte, 4)]; out = []
    with np.errstate(invalid="ignore"): hit = {1: l < lo, -1: h > up}
    for s in (1, -1):
        free = 0                                                               # the first minute at which this side may be bought again
        for i in H.today("09:19", "14:46"):
            if not (s * (c[i] - o[i]) > 0 and s * (c[i] - (lo if s > 0 else up)[i]) > 0 and hit[s][max(i - 4, 0):i + 1].any()): continue
            e = int(H.m[i]); m = touch_after(D, float(h[i] if s > 0 else l[i]), s, max(e, free - 1), min(e + 5, T("14:47")))
            if m is None: continue
            out.append(I(D, s, m, pstop_x=sl, ptgt_pts=Q["tp"], overlap=True, tag="back inside the Bollinger Band")); u = _gone(D, s, m, sl, Q["tp"], T("15:09"))
            if u is None: break
            free = ((u + 555) // 60 + 1) * 60 - 555
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-268
@strat("R1-268", "Call on a heavy down day only after NIFTY holds above the 38.2% line", "buy",
       P=dict(side="call", maxn=2, t0="09:20", t1="14:45", fall=1.0, rr_t=2.0),
       notes="Only on a day on which NIFTY has fallen at least 1% from its high. The Fibonacci retracement is drawn from the day's high to its low; no call is looked at until a "
             "green 5-minute candle has closed above the 38.2% line. Then the price must hold above the line, pull back a little and close above the high it had made "
             "there, like the right side of a W: that candle buys the ATM call. Stop just under the low of the pullback, target twice the risk. It is a rare trade: such "
             "a fall comes on about one day in five, and the line is taken back on about one day in fifteen.",
       filled="The fall of 2 to 2.5% is Bank Nifty's, on a day on which NIFTY lost about half as much; on NIFTY 2% comes only every few months, so 1% is used, and the trader "
              "says the method can be watched on other days too. The pattern is left to the viewer ('a W or whatever you follow'): here a pullback of at least "
              "one candle that stays above the line, then a close above the earlier high. No stop, target, chart, strike or hours are given: stop under the "
              "pullback (10 to 40 points), 1:2, 5 minutes, this week's ATM call, 9:20 to 14:45, two trades a day, out at 15:15. Only calls are taught, so there is no put side.")
def _(D, Q):
    H = P.hist(D, 5, 1); a = H.off; out = []; i0 = None
    for i in H.today("09:15", "14:45"):
        t, b = int(np.argmax(H.h[a:i + 1])), int(np.argmin(H.l[a:i + 1])); hi, lo = float(H.h[a + t]), float(H.l[a + b])
        if b < t or 100 * (hi - lo) / hi < Q["fall"] or H.c[i] <= P.fib(hi, lo, .382): i0 = None; continue
        if i0 is None: i0 = i if P.green(H, i) else None; continue
        x = i0 + int(np.argmax(H.h[i0:i]))                                     # the high made above the line so far
        if i - x >= 2 and P.green(H, i) and H.c[i] > H.h[x]:
            m = int(H.m[i]); out.append(I(D, 1, m, P.stop_by(D, 1, m, float(H.l[x + 1:i + 1].min())), rr=Q["rr_t"], tag="held above the 38.2% line")); i0 = i
    return out
