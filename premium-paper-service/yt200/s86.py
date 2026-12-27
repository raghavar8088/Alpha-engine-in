"""Coder 86: R2-301-1 (break of the option's own 9:20-9:25 candle), R2-301-2 (far option bought after a 20% rise on the day after the expiry), R2-302-1 (pullback to a broken
level at the 1-minute 20 EMA), R2-302-2 (second try at the last high fails), R2-302-3 (triangle breaks the wrong way, shooting star), R2-302-4 (false breakdown, held candle by
candle), R2-303 (CPR touched on the side of the open), R2-304 (RSI and averages with a limit on the stop and a midday pause)."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I, buy_stop_intent, pivots, sig_from, touch_after


# ------------------------------------------------------------------------------------------------------ R2-301-1 and R2-301-2
def _steps(D, Q, pos, m):
    """the stop goes up by `lift` of the buying price for every `step` of it that the option has gained; sold when a minute ends at or under the raised stop"""
    x, p = pos.legs[0], pos.price(0, m)
    if p != p: return None
    k = int((max(x["hi"], p) / x["in"] - 1) / Q["step"] + 1e-9)
    return "trailing stop" if k > 0 and p <= x["in"] * (1 - Q["sl"] + Q["lift"] * k) else None


@strat("R2-301-1", "Break of the option's own 9:20-9:25 candle, stop raised 3% for every 4%", "buy",
       P=dict(strike="sig", maxn=2, sl=.20, step=.04, lift=.03, deep=150), manage=_steps,
       notes="The chart is the option's own price, not NIFTY. At 9:20 the strikes are fixed: the call and the put at the money, on the expiry day three strikes (150 points) in the money, because the option at "
             "the money loses its time value fastest then. The high of each option's candle from 9:20 to 9:25 is marked, and the option is bought when it trades above that high, up to 14:45. Call and put are "
             "two separate trades, at most one of each a day. The stop is 20% under the price paid; for every 4% of that price that the option gains, the stop goes up by 3% of it. What is left is sold at "
             "15:15. There is no trade on the day before the expiry; the first day of the option week has its own rule in the same video.",
       filled="The trader names Monday, Tuesday and Thursday for this rule and Friday for the other one; the expiry was on a Thursday then. It is on a Tuesday now, so the rule goes by the days to the expiry: "
              "the expiry day itself and the days two or more sessions before it, except the first of the week. The session before the expiry (their Wednesday) is not named and not traded. The exit time is "
              "not said: 15:15, no new entry after 14:45, and a stopped option is not bought again. One price a minute is recorded here, so the option's candle is made of the minute prices, and the raised stop "
              "is looked at once a minute; the first stop works at its price. Their hint to use a limit order against slippage is left out.")
def _(D, Q):
    if (D.before_exp and not D.is_exp) or P.new_week(D): return []
    m = T("09:25") - 1; K0 = D.atm(T("09:20") - 1); out = []
    for s in (1, -1):
        K = K0 - s * Q["deep"] if D.is_exp else K0; o = D.opt(s, K, 0)
        if o is None: continue
        x = o["h"][T("09:20"):m + 1]
        if np.isfinite(x).any():
            out.append(buy_stop_intent(s, m, K, 0, round(float(np.nanmax(x)) + .05, 2), "14:45", pstop_x=Q["sl"], overlap=True, tag="high of its 9:20 to 9:25 candle passed"))
    return out


@strat("R2-301-2", "Day after the expiry: far option at 10:20, bought after a 20% rise", "buy",
       P=dict(strike="sig", maxn=2, sl=.20, step=.05, lift=.01, far=250, rise=.20), manage=_steps,
       notes="Only on the first day of a new option week, when premiums are high: to risk no more than on the other days a cheap option is used. At 10:20 the call 250 points above NIFTY and the put 250 points "
             "below it (five strikes out of the money) are chosen and their prices noted. An option is bought only when it trades 20% above its 10:20 price, up to 14:45; otherwise nothing is done. Call and put "
             "are two separate trades. The stop is 20% under the price paid and goes up by 1% of that price for every 5% the option gains. What is left is sold at 15:15. One day a week by nature.",
       filled="The trader's day is Friday, the day after the Thursday expiry of that time; now it is the first session after the Tuesday expiry. Strike, 10:20, the 20% rise, the stop and its steps are all "
              "stated. The exit time and a last entry are not: 15:15 and 14:45. The price at 10:20 is the last trade before it. The option's price is seen once a minute, so the raised stop is looked at at "
              "the end of each minute; the first stop works at its price.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("10:20") - 1; K0 = D.atm(m) if np.isfinite(D.Cf[m]) else None; out = []
    for s in (1, -1) if K0 else ():
        o = D.opt(s, K0 + s * Q["far"], 0)
        if o is None or not np.isfinite(o["cf"][m]): continue
        out.append(buy_stop_intent(s, m, K0 + s * Q["far"], 0, round(float(o["cf"][m]) * (1 + Q["rise"]), 2), "14:45", pstop_x=Q["sl"], overlap=True, tag="20% above its 10:20 price"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-302-1
@strat("R2-302-1", "Pullback to a broken level that meets the 1-minute 20 EMA, small scalp", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", near=.0005, wait=120, book=.11),
       notes="The levels are marked before the open. When a 5-minute NIFTY candle closes below one of them, the break itself is not traded. NIFTY must first move away and then come back up to the level, and the "
             "20 EMA of the 1-minute chart must lie at the same price: two reasons in one place, where the stop is small. The ATM put is bought right there, at the touch, without waiting for a red candle or "
             "the break of its low. It is a scalp: sold as soon as the premium is up 11%, with no trailing. The stop lies just beyond the level and the average. The mirror, a pullback to a "
             "level broken upwards, buys the ATM call.",
       filled="No stop is stated: just beyond the level and the average, 10 to 40 NIFTY points. The trader left when the fall paused, which is a matter of the eye; the 11% is the middle of the 10 to 12% they give for "
              "scalps in such a market (their 20 to 30 points belong to Bank Nifty's dearer options). The levels were drawn by hand: yesterday's high, low and close, 15-minute turning points of the last four "
              "days and the round hundreds; the trend line that also ran there that day is left out. Moved away means one average 5-minute candle; level and average count as one place within 0.05% of NIFTY (about 12 "
              "points); the pullback must come within two hours and before a minute closes back through the level. Only the put is shown, the call is the mirror. Strike (ATM of this week), 9:20 to 14:45 and "
              "three trades a day are ours.")
def _(D, Q):
    if not np.isfinite(D.Cf[0]): return []
    H, M1 = P.hist(D, 5, 4), P.hist(D, 1, 2); e = M1.ind("ema", 20)[M1.off:]; tol = Q["near"] * D.open; idx = H.today("09:19", "14:39"); out = []
    for lv in P.sr(D, 0, own=False):
        for i in idx:
            a, b = H.c[i - 1], H.c[i]; s = 1 if b > lv >= a else -1 if b < lv <= a else 0
            if not s: continue
            m0, far, away = int(H.m[i]), H.atr(i), False
            for m in range(m0 + 1, min(m0 + Q["wait"], T("14:45")) + 1):
                c = D.C[m]
                if not np.isfinite(c): continue
                if s * (c - lv) < 0: break                                      # back through the level: the break has failed
                if away and s * ((D.L[m] if s > 0 else D.H[m]) - lv) <= tol and abs(e[m] - lv) <= tol:
                    out.append(I(D, s, m, P.stop_by(D, s, m, min(lv, e[m]) if s > 0 else max(lv, e[m])), ptgt_x=Q["book"], tag=f"back at the broken level {lv:.0f} and the 20 EMA")); break
                away = away or s * (c - lv) >= far
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-302-2
@strat("R2-302-2", "Pullback fails at the last high again, put towards the day's low", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", near=.0005),
       notes="On a day when NIFTY is negative only puts are looked for. NIFTY falls, comes back up to its last turning high of the day and cannot break it again: a 5-minute candle reaches that high and closes red "
             "below it. The ATM put is bought. The stop is just above the high, the target is the day's low, which must be at least as far away as the stop. Once NIFTY has gone 1 x the risk in the right "
             "direction the stop goes to cost: the trader too was out at about cost when the day's low did not come. The mirror on a positive day, a second failure at the last low, buys the ATM call towards "
             "the day's high.",
       filled="No stop is stated: just beyond the high, 10 to 40 NIFTY points. 'Negative' is read as NIFTY under yesterday's close and under its 15-minute 20 EMA. The high is a turning point with two lower "
              "5-minute candles on each side that has not been passed since; it counts as reached from 0.05% (about 12 points) away, after NIFTY had fallen at least one average candle from it. When the "
              "stop goes to cost is not said: at 1 x the risk. Only the put is shown, the call is the mirror. The chart (5 minutes), the strike (ATM of this week), 9:20 to 14:45, 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); tol = Q["near"] * D.open; out = []; used = set()
    for i in H.today("09:35", "14:45"):
        m = int(H.m[i]); c = float(D.Cf[m]); s = P.view(D, m)
        if not s or s * (c - D.PC) <= 0 or P.color(H, i) != s: continue
        L = P.last_swings(H, i, -s, 1, 2, today=True)
        if not L or (L[0][0], s) in used: continue
        x, lv = L[0]; w = slice(x + 1, i); near, back = (H.l[w].min(), H.h[w].max()) if s > 0 else (H.h[w].max(), H.l[w].min())
        if s * (near - lv) < 0 or s * (back - lv) < H.atr(x) or not P.rejection(H, i, lv, s, tol): continue          # already passed, or never left
        hi, lo = P.so_far(D, m); end = hi if s > 0 else lo; st = P.stop_by(D, s, m, min(lv, H.l[i]) if s > 0 else max(lv, H.h[i]))
        if s * (end - c) >= abs(c - st): used.add((x, s)); out.append(I(D, s, m, st, tgt=end, ibe=1.0, tag="last high not passed again" if s < 0 else "last low held again"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-302-3
def _star(H, i, s):
    """a shooting star (s -1: red, its upper wick at least as long as its body and longer than the lower one) or its mirror, a green hammer (s 1)"""
    b = P.body(H, i); up, dn = H.h[i] - max(H.o[i], H.c[i]), min(H.o[i], H.c[i]) - H.l[i]; a, z = (dn, up) if s > 0 else (up, dn)
    return P.color(H, i) == s and a >= b and a > z


@strat("R2-302-3", "Triangle breaks out the wrong way, entry past the shooting star", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", hour=12, late=3, wait=15),
       notes="The trader takes a symmetrical triangle as a pause in the trend. After a fall, NIFTY's 5-minute highs come down and its lows go up. A green candle then closes above the triangle: that breakout goes "
             "against the trend and is not bought, it traps the buyers. When a red shooting star forms there and its low is broken, the ATM put is bought at once. The stop is above the shooting star, "
             "the target the next level below, and the stop goes to cost once NIFTY has gone 1 x the risk in the right direction. The mirror after a rise (false break downwards, green hammer, its high "
             "passed) buys the ATM call. The whole chain comes together on about one day in five.",
       filled="The triangle was drawn by hand: here its lines run through the last two turning highs and lows (two candles on each side), one falling and one rising. The trend before it: NIFTY stood higher (lower) "
              "an hour before the triangle's first turning point. The shooting star must come within three candles of the false break and trade above the upper line; its upper wick is at least as "
              "long as its body; its low must break within 15 minutes. 'Our target below' is the next level (yesterday's high, low, close, 15-minute turning points, round hundreds) at least 1 x the risk "
              "away. When the stop goes to cost is not said: at 1 x the risk; their usual trailing stop was not used in this trade. Only the put is shown. The stop is 10 to 40 NIFTY points; the 5-minute chart, the ATM strike "
              "of this week, 9:20 to 14:45, 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5, 3); out = []; idx = H.today("09:19", "14:44"); traps = []                       # traps: (side of the trade, line at the break, slope, candle)
    for i in idx:
        hi, lo = P.trendline(H, i - 1, 1, 2, rise=False), P.trendline(H, i - 1, -1, 2, rise=True)
        if hi is not None and lo is not None and hi[0] > lo[0]:
            x0 = min(P.last_swings(H, i - 1, z, 2, 2)[1][0] for z in (1, -1)); a = max(x0 - Q["hour"], 0)
            for s, (v, g) in ((-1, hi), (1, lo)):
                if s * (H.c[i] - v - g) < 0 <= s * (H.c[i - 1] - v) and P.color(H, i) == -s and s * (H.c[x0] - H.c[a]) > 0: traps.append((s, v + g, g, i))
        for t in list(traps):
            s, v, g, q = t
            if i - q > Q["late"]: traps.remove(t); continue
            if i == q or not _star(H, i, s) or s * ((H.l[i] if s > 0 else H.h[i]) - v - g * (i - q)) >= 0: continue
            traps.remove(t); m = touch_after(D, float(H.h[i] if s > 0 else H.l[i]), s, int(H.m[i]), int(H.m[i]) + Q["wait"])
            if m is None or m > T("14:45"): continue
            c = float(D.Cf[m]); st = P.stop_by(D, s, m, float(H.l[i] if s > 0 else H.h[i])); r = abs(c - st); L = [x for x in P.sr(D, m) if s * (x - c) >= r]
            out.append(I(D, s, m, st, tgt=(min(L) if s > 0 else max(L)) if L else c + 2 * s * r, ibe=1.0, tag="shooting star after a false breakout" if s < 0 else "hammer after a false breakdown"))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-302-4
@strat("R2-302-4", "False breakdown bought, held until a candle closes below the last low", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", back=2),
       notes="The trader's usual momentum trade: NIFTY closes below a support, but within a few candles a green 5-minute candle closes above it again: the breakdown was false and the ATM call is bought. A hammer that "
             "dips below the support and closes above it buys the call too. The trade is held as long as the momentum is intact: as long as no 5-minute candle closes below the low of the candle before it. There is no target. The stop is just under the low of the false breakdown. The mirror, a false breakout above a "
             "resistance, buys the ATM put. It is not played in a quiet market: while India VIX stands in the lowest quarter of its closes of the last 100 sessions the candles do not follow each other.",
       filled="The video trades Bank Nifty: played on NIFTY. The support is not explained: yesterday's high, low and close, today's open and first 15 minutes, 15-minute turning points of the last four days and the round "
              "hundreds. The candle back above it must come within two candles after the close below; a hammer has a lower wick of at least twice its body. No stop is stated: "
              "the low of the dip, 10 to 40 NIFTY points away. 'India VIX is low' has no number: the lowest quarter of the last 100 sessions. Only the call is shown, the put is the mirror. The 5-minute "
              "chart, the ATM strike of this week, 9:20 to 14:45, 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5, 4); a = H.off; out = []; have = {}
    v = D.vx.daily_series(100)[:, 3] if D.vx is not None else np.array([]); quiet = float(np.nanquantile(v, .25)) if np.isfinite(v).any() else P.NAN
    with np.errstate(invalid="ignore"): lost = {1: sig_from(D, 5, H.c[a:] < H.l[a - 1:-1]), -1: sig_from(D, 5, H.c[a:] > H.h[a - 1:-1])}
    for i in H.today("09:19", "14:45"):
        m = int(H.m[i]); c = float(H.c[i]); s = P.color(H, i)
        if not s or D.vix[m] < quiet: continue
        k = ((m + 1) // 15, round(c / 100))                                     # the levels only change with a new 15-minute candle or the next round hundred
        if k not in have: have[k] = P.sr(D, m)
        for lv in have[k]:
            if s * (c - lv) <= 0: continue
            q = i
            while i - q < Q["back"] and s * (H.c[q - 1] - lv) <= 0: q -= 1       # the first candle that closed through the level (the candle itself: none did)
            far = float(H.l[q:i + 1].min() if s > 0 else H.h[q:i + 1].max())
            if s * (H.c[q - 1] - lv) > 0 and s * (far - lv) < 0 and (q < i or P.pin(H, i) == s):
                out.append(I(D, s, m, P.stop_by(D, s, m, far), sig=lost[s], tag="false breakdown" if s > 0 else "false breakout")); break
    return out


# ------------------------------------------------------------------------------------------------------ R2-303
@strat("R2-303", "CPR touched on the side of the open, 5-minute turn, at least 1:2", "buy",
       P=dict(maxn=2, t0="09:24", t1="14:45", least=2.0),
       notes="One indicator on 5-minute NIFTY: the central pivot range (CPR), three lines worked out from yesterday's high, low and close. When NIFTY opens above it, one waits until the price comes down, "
             "touches it and a green candle closes above it again: the ATM call is bought. When NIFTY opens below it, a touch from below and a red candle buy the ATM put. An open inside the CPR means no trade "
             "that day. The stop is just beyond the candle that turned at the CPR. The target is the next pivot line (R1 for the call, S1 for the put), and it must be at least twice as far away as the "
             "stop, otherwise the trade is left out, as the trader does. Once a candle has closed through the whole CPR there is no more trade that day.",
       filled="The captions are garbled where stop and target are named. The stop is 'below' something that can be the candle or the CPR line: beyond the candle that touched the CPR is played, at least 10 NIFTY "
              "points away (behind the whole CPR the trader's own 1:2 would hardly ever be there, while they trade most of the days they show). Of the target only 'risk 2, get 4' is clear: the first pivot line R1 or S1 of the "
              "same calculation, with that ratio as the least. 'Wait for some time after the open' is met by leaving out the day's first candle. The strike (ATM of this week), 9:25 to 14:45, 15:15 and two trades a "
              "day are ours, and so is giving the CPR up after a close through it.")
def _(D, Q):
    v = pivots(D); lo, hi = v["BC"], v["TC"]; s = 1 if D.open > hi else -1 if D.open < lo else 0; out = []
    if not s: return []
    near, far, goal = (hi, lo, v["R1"]) if s > 0 else (lo, hi, v["S1"]); H = P.hist(D, 5)
    for i in H.today("09:19", "14:45"):
        if s * (H.c[i] - far) < 0: break                                        # closed through the CPR
        m = int(H.m[i])
        if m < T("09:24") or P.color(H, i) != s or not P.rejection(H, i, near, s): continue
        c = float(D.Cf[m]); st = P.stop_by(D, s, m, float(H.l[i] if s > 0 else H.h[i]), most=300)
        if s * (goal - c) >= Q["least"] * abs(c - st): out.append(I(D, s, m, st, tgt=goal, tag="CPR held as support" if s > 0 else "CPR held as resistance"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-304
@strat("R2-304", "RSI 60/40 candle break, stop within 2.3 x ATR, no entries from 11 to 1", "buy",
       P=dict(maxn=4, t0="09:20", t1="14:45", tx="15:00", limit=2.3),
       notes="The modified version of an algo whose basic rules the channel teaches in an earlier video. 5-minute NIFTY: a green candle that brings RSI 7 above 60 and closes above the 10, 20 and 50 averages is the signal; "
             "the ATM call is bought when its high is passed in the next candle. The stop is the lowest low of that candle and the one before. New here: the trade is left out when the stop is 2.3 x ATR 14 or more away from the "
             "entry, and nothing is bought between 11:00 and 13:00, because most trades of those hours ended in a loss in their eleven days. At 1:1 half is sold and the stop goes to cost; the rest is sold when a candle closes back "
             "below the 10 average, or at 15:00. The mirror (RSI under 40, a red candle below the averages) buys the ATM put. At most four trades a day.",
       filled="The video trades Bank Nifty: played on NIFTY (the limit goes by ATR, so no number had to be scaled). This video takes the basic rules as known; the RSI length, the three simple averages, half at 1:1, the end of new trades at 14:45, the close at "
              "15:00 and four trades a day come from the earlier video. The pause is given as '11 to 12:30 or 1 o'clock': 13:00 is used. How long the marked high stays valid is not said: for the next candle, as in the trades shown. "
              "ATR 14 is their setting in the earlier video. Left out: the hint to stop by hand after a day's profit of 2 to 6% of the capital, as the capital is not named, and the earlier version's limit of two trades on each side.")
def _(D, Q):
    H = P.hist(D, 5, 4); a = H.off; r, w = H.ind("rsi", 7), H.ind("atr", 14); A = np.stack([H.ind("sma", n) for n in (10, 20, 50)]); out = []; ok = {}
    with np.errstate(invalid="ignore"):
        ok[1] = (r > 60) & (H.c > A.max(0)) & (H.c > H.o); ok[-1] = (r < 40) & (H.c < A.min(0)) & (H.c < H.o)
        back = {1: sig_from(D, 5, H.c[a:] < A[0][a:]), -1: sig_from(D, 5, H.c[a:] > A[0][a:])}
        state = {1: (r > 60) & (H.c > A.max(0)), -1: (r < 40) & (H.c < A.min(0))}
    for i in H.today("09:19", "14:44"):
        s = 1 if ok[1][i] else -1 if ok[-1][i] else 0
        if not s or state[s][i - 1]: continue                                   # only the candle that completes the picture
        lv, st = (float(H.h[i]), float(min(H.l[i], H.l[i - 1]))) if s > 0 else (float(H.l[i]), float(max(H.h[i], H.h[i - 1])))
        if not abs(lv - st) < Q["limit"] * w[i]: continue
        m = touch_after(D, lv, s, int(H.m[i]), int(H.m[i]) + 5)
        if m is None or T("11:00") <= m < T("13:00") or m > T("14:45"): continue
        out.append(I(D, s, m, st - s, ref=lv, tgt=lv + s * abs(lv - st), itgt2=None, ibe=1.0, sig=back[s], tag="RSI above 60 and all averages" if s > 0 else "RSI below 40 and all averages"))
    return out
