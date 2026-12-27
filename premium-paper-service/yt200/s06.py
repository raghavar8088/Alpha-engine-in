"""Coder 6: R1-178 R1-197-1 R1-224 R1-247 R2-077-1 R2-220 R2-230-1 R2-230-2 R2-263 (averages, MACD, put-call ratio, a Rs 200 call rolled through a
series, expiry day, overnight pairs, and the option's own chart)."""
from datetime import date

import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, candle, legs_intent, opt_intent, sig_from, touch_after


def _stop(ref, s, level, least=10.0, most=40.0):
    """P.stop_by measured from the entry level: a stop 1 point beyond `level`, at least `least` and at most `most` points from ref"""
    return ref - s * min(max(s * (ref - level) + 1.0, least), most)


def _room(D, it, level=None):
    """when the signal is known NIFTY is not yet past the stop (or `level`, where the taught stop lies) nor at the target"""
    s, c = it["s"], float(D.Cf[it["m"]]); return s * (c - it["istop"]) >= 2 and s * (it["itgt"] - c) >= 1 and (level is None or s * (c - level) > 0)


def _back_at(D, s, m, goal, line):
    """exit array: NIFTY comes back to the line (its value at each minute) after it has traded through `goal` since minute m"""
    with np.errstate(invalid="ignore"):
        x = s * (D.H if s > 0 else D.L); x[:m + 1] = np.nan
        done = np.fmax.accumulate(x) >= s * goal; at = (D.L <= line) if s > 0 else (D.H >= line)
    ex = np.zeros(375, bool); ex[1:] = done[:-1] & at[1:]; return ex


@strat("R1-178", "Pullback to the 21 EMA in a 21/50 EMA trend, 1-minute scalp", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", clear=3, gap=1.0, tol=.0001),
       notes="1-minute NIFTY with the 21 and 50 EMA. The 21 line is above the 50 with a clear gap and the price has moved away from it: when it comes back to "
             "the 21 line without closing through it, the first green candle there is the signal, and the ATM call is bought when NIFTY passes that "
             "candle's high. In a downtrend (21 under 50) the ATM put is bought at the close of the red candle that is rejected at the 21 line. Stop beyond "
             "the signal candle, at least 10 NIFTY points. Half is booked at 1:1 and the stop goes to cost; the rest is sold when the price comes back to the 21 line.",
       filled="How far the lines must be apart is not stated: at least one average 1-minute candle (ATR 14). 'Moved away' is three whole candles clear of the 21 "
              "line, and 'exactly at the 21' a touch to within 0.01%. Half the position is our share for 'book some profit at 1:1'; the 10 points are the low "
              "end of the trader's own '10 to 20 points'. The trades off the 50 line are kept for experienced traders in the video and are left out. The ATM "
              "strike of this week, 9:20 to 14:45 and three trades a day are ours.")
def _(D, Q):
    v, w, a = D.ind("ema", 1, 21), D.ind("ema", 1, 50), D.ind("atr", 1, 14); out = []; end = T("14:45") + 1
    with np.errstate(invalid="ignore"): wide = {s: (s * (v - w) >= Q["gap"] * a).tolist() for s in (1, -1)}
    ok = np.isfinite(D.C[:end] + v[:end] + w[:end]).tolist(); O, H, L, C, V, W = (x[:end].tolist() for x in (D.O, D.H, D.L, D.C, v, w))
    for s in (1, -1):
        free = 0; back = False; sig = None                                    # candles clear of the line in a row; the price is back at it; the signal candle
        for m in range(end):
            if not ok[m]: continue
            if sig is not None and H[m] > sig[0]:                              # only the call waits for a break
                st = _stop(sig[0], 1, sig[1]); goal = 2 * sig[0] - st
                it = I(D, 1, m, st, rr=1.0, ref=sig[0], itgt2=None, ibe=1.0, sig=_back_at(D, 1, m, goal, v), tag="green candle at the 21 EMA broken")
                if _room(D, it, sig[1]): out.append(it)
                free, back, sig = 0, False, None; continue
            if s * (V[m] - W[m]) <= 0 or s * (C[m] - V[m]) < 0: free, back, sig = 0, False, None; continue      # no trend, or closed through the line
            if L[m] <= V[m] * (1 + Q["tol"]) if s > 0 else H[m] >= V[m] * (1 - Q["tol"]): back = back or free >= Q["clear"]; free = 0
            else:
                free += 1
                if free >= Q["clear"]: back, sig = False, None
            if not back or s * (C[m] - O[m]) <= 0 or not wide[s][m]: continue
            if s > 0: sig = (H[m], L[m]); continue
            st = _stop(C[m], -1, H[m])
            out.append(I(D, -1, m, st, rr=1.0, itgt2=None, ibe=1.0, sig=_back_at(D, -1, m, 2 * C[m] - st, v), tag="red candle rejected at the 21 EMA")); free, back = 0, False
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ a call rolled through a series
def _series(D):
    """every second weekly expiry plays a month: the slot (0 this week's, 1 next week's) of the one that is running"""
    odd = lambda d: (date.fromisoformat(d).toordinal() - 1) // 7 % 2
    return 0 if odd(D.near) else 1 if odd(D.next) else None


def _cost(D, s, e, rs):
    """minute by minute the strike whose option costs nearest to rs rupees (D.by_premium for the whole day at once) -> [375], 0 without one"""
    ks, far = [], []; q = np.arange(375)
    for K in D.strikes():
        o = D.opt(s, K, e)
        if o is None: continue
        seen = np.maximum.accumulate(np.where(np.isfinite(o["c"]), q, -99)); ks.append(K); far.append(np.where(q - seen <= E.STALE, abs(o["cf"] - rs), np.inf))
    if not ks: return np.zeros(375, int)
    A = np.array(far); return np.where(np.isfinite(A.min(0)), np.array(ks)[A.argmin(0)], 0)


@strat("R1-197-1", "Rs 200 call bought every series, booked at double and rolled", "buy",
       P=dict(strike="sig", side="call", maxn=10, rs=200.0, first=1.0, later=.5),
       notes="At the start of every series, without any condition, the call that costs about Rs 200 (near the money) is bought at 9:30. When its price has "
             "doubled it is sold and a fresh call of about Rs 200 of the same expiry is bought at once. From the second booking on, a call is booked at 1.5 "
             "times its price and replaced in the same way, so that profit is locked in. There is no stop: the premium paid is the risk. A call that has "
             "not reached its price is sold on the expiry day at 3:15 pm. Only calls. A new series starts every second week, so new trades are few.",
       filled="Taught on the monthly series from the 1st of the month. Monthly options are not recorded: every second weekly expiry stands in for the month, "
              "bought as next week's option on the first morning after the last one ran out (about nine sessions). The 9:30 entry is ours. The rule of 1.5 "
              "times is shown on a put in this video, as the rule for every later booking; the call's own lesson is an earlier video. What is done on the expiry day is "
              "not stated: held to 3:15 pm, and no fresh call that day. One lot instead of the trader's two.")
def _(D, Q):
    e = _series(D); out = []; a = 0; kw = dict(carry="expiry", x_next="15:15")
    if e is None or (e == 0 and D.is_exp): return out
    K = _cost(D, 1, e, Q["rs"])
    if e == 1 and P.new_week(D):
        a = T("09:30") - 1
        if K[a]: out.append(opt_intent(1, a, K[a], e, ptgt_x=Q["first"], tag="first Rs 200 call of the series", **kw))
    return out + [opt_intent(1, m, K[m], e, ptgt_x=Q["later"], after="target", tag="fresh Rs 200 call after a booking", **kw) for m in range(a + 1, T("15:14")) if K[m]]


# ------------------------------------------------------------------------------------------------------ averages and MACD on 5 minutes
@strat("R1-224", "21 EMA rejection candle broken, 5-minute, 1:2", "buy",
       P=dict(maxn=20, t0="09:20", t1="14:45", rr_t=2.0, near=.0004, swing=5, big=40.0, wait=3),
       notes="5-minute NIFTY with the 21 EMA. A candle that closes across the line only shows the side. Above the line, a red candle that comes near it without "
             "closing below is marked, and the ATM call is bought when the next candle passes its high. The put mirrors it with a green candle near the line "
             "whose low is broken; it must be one of the three candles after the close under the line. Stop at the swing low (high), target 1:2, and out "
             "early when a red (green) candle closes back across the line. As many trades a day as come up.",
       filled="The video names no option: the ATM option is bought. 'Near the line' is within 0.04% of it (about 10 points), the swing low is the lowest of the "
              "last five candles, and a stop of more than 40 points counts as 'too large' and is skipped. The break must come in the very next candle, because "
              "the trader waits for a new red one once a green candle has formed without it. The limit of three candles is spoken only for the sell side "
              "and is used only there. Hours 9:20 to 14:45 are ours.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 21); B, x = D.bars(5), e[H.off:]; out = []
    with np.errstate(invalid="ignore"): ex = {s: sig_from(D, 5, (s * (B.c - x) < 0) & (s * (B.c - B.o) < 0)) for s in (1, -1)}
    for i in H.today("09:15", "14:45"):
        s = 1 if H.c[i] > e[i] else -1
        if P.color(H, i) != -s or not (H.l[i] <= e[i] * (1 + Q["near"]) if s > 0 else H.h[i] >= e[i] * (1 - Q["near"])): continue
        n = 1
        while i - n > 0 and s * (H.c[i - n] - e[i - n]) > 0: n += 1            # closes in a row on this side, the first of them came across the line
        if n < 2 or (s < 0 and n - 1 > Q["wait"]): continue
        lv, m0 = float(H.h[i] if s > 0 else H.l[i]), int(H.m[i]); m = touch_after(D, lv, s, m0, m0 + 5)
        if m is None: continue
        z = np.concatenate([H.l[i - Q["swing"] + 1:i + 1], D.L[m0 + 1:m + 1]]) if s > 0 else -np.concatenate([H.h[i - Q["swing"] + 1:i + 1], D.H[m0 + 1:m + 1]])
        far = s * float(np.nanmin(z))
        if s * (lv - far) + 1 > Q["big"]: continue
        it = I(D, s, m, _stop(lv, s, far), rr=Q["rr_t"], ref=lv, sig=ex[s], tag="red candle at the 21 EMA broken" if s > 0 else "green candle under the 21 EMA broken")
        if _room(D, it, far): out.append(it)
    return out


@strat("R1-247", "MACD cross in the direction of the 200 EMA, 5-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="5-minute NIFTY with MACD and the 200 EMA. Above the 200 EMA only buys count: when the MACD line crosses up through its signal line below zero, at the "
             "end of a pullback, the ATM call is bought at that candle's close. Under the 200 EMA only the cross down above the zero line counts and buys the "
             "ATM put. Signals against the trend are ignored. Stop just beyond the low (high) of the pullback, target twice the risk.",
       filled="The video names no option: the ATM option is bought. It allows any timeframe: 5 minutes here. MACD has the usual lengths 12, 26 and 9. The "
              "pullback is counted from the candle at which MACD went to the other side of its signal line. Of the two targets offered, 1:1 and 1:2, the "
              "second is used. The other stop, by ATR, is explained in another video and is left out. Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); a, b, _h = H.ind("macd", 12, 26, 9); e = H.ind("ema", 200); out = []
    for i in H.today("09:20", "14:45"):
        s = P.cross(a, b, i)
        if not s or not s * (H.c[i] - e[i]) > 0 or not s * a[i] < 0: continue
        j = i
        while j > 1 and s * (a[j - 1] - b[j - 1]) <= 0: j -= 1                 # the pullback
        m = int(H.m[i]); lv = float(np.nanmin(H.l[j:i + 1]) if s > 0 else np.nanmax(H.h[j:i + 1]))
        out.append(I(D, s, m, P.stop_by(D, s, m, lv, most=300), rr=Q["rr_t"], tag="MACD cross with the 200 EMA"))
    return out


# ------------------------------------------------------------------------------------------------------ price and put-call ratio
def _pcr(D):
    """open puts per open call of this week's options at the end of each minute [375], over the same strikes all day: those recorded by 9:20"""
    if "s06pcr" not in D._oc:
        c, p = np.zeros(375), np.zeros(375)
        for K in D.strikes():
            o, q = D.opt(1, K, 0), D.opt(-1, K, 0)
            if o is None or q is None: continue
            x, y = E.ffill(o["oi"]), E.ffill(q["oi"])
            if np.isfinite(x[4] + y[4]): c += x; p += y
        with np.errstate(invalid="ignore", divide="ignore"): r = np.where(c > 0, p / c, np.nan)
        r[D.upto + 1:] = np.nan; D._oc["s06pcr"] = r
    return D._oc["s06pcr"]


@strat("R2-077-1", "NIFTY and its put-call ratio rising or falling together", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_c=2.0, pts_p=60.0),
       notes="NIFTY's price and the put-call ratio of this week's options (open puts divided by open calls) are read as two lines. When both have risen in each of "
             "the last two quarter hours, the ATM call is bought; when both have fallen, the ATM put. Stop just beyond the previous swing low (high) of the day, "
             "or the day's low (high) if there is none yet. Target: twice the risk for the call, 60 NIFTY points for the put.",
       filled="How much of a rise makes a direction is not stated: two quarter hours in a row, on 5-minute closes, is ours, so the first trade can come at 9:50. "
              "The ratio is built from the strikes recorded at the open (about ten each side), the same ones all day, not from the whole chain. For the "
              "falling side the trader only says 'sell': here the ATM put is bought. Of the taught targets (two to four times the stop or 30 to 40 "
              "points for the buy, 50 to 70 points for the sell) the double and the middle of the second are used. Hours to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); r = _pcr(D); out = []; was = 0
    for i in H.today("09:50", "14:45") if H.n else []:
        m = int(H.m[i]); both = ((H.c[i], H.c[i - 3], H.c[i - 6]), (r[m], r[m - 15], r[m - 30]))
        s = next((z for z in (1, -1) if all(z * (x - y) > 0 and z * (y - w) > 0 for x, y, w in both)), 0)
        if s and s != was:
            c = float(D.Cf[m]); L = P.last_swings(H, i, -s, 1, today=True); hi, lo = P.so_far(D, m)
            lv = L[0][1] if L and s * (c - L[0][1]) > 0 else lo if s > 0 else hi; st = P.stop_by(D, s, m, lv, most=300)
            out.append(I(D, s, m, st, rr=Q["rr_c"], tag="price and PCR rising") if s > 0 else I(D, s, m, st, pts=Q["pts_p"], tag="price and PCR falling"))
        was = s
    return out


# ------------------------------------------------------------------------------------------------------ expiry day, overnight, the option's own chart
@strat("R2-220", "Expiry-day 2:15 candle against the 9 EMA, Rs 10 option", "buy",
       P=dict(strike="p10", days="exp_only", maxn=1, tx="15:00"),
       notes="Only on the weekly expiry day. The 5-minute NIFTY candle that starts at 2:15 pm is compared with the 9 EMA when it closes at 2:20: above it a call, "
             "below it a put is bought in the next candle, a cheap option of about Rs 10. Out when a later 5-minute candle closes beyond the other end of the "
             "2:15 candle (its low for the call, its high for the put), at the latest at 3:00 pm. There is no target: whatever the move gives.",
       filled="The strike is not stated. The trader speaks of options of Rs 1 to 10 that run into the money and of Rs 500 for a trade: the option that costs "
              "nearest to Rs 10 is bought. The candle is red in the put examples, but its colour is not made a rule and is not asked for. SENSEX, which the "
              "trader finds livelier for this, is not recorded.")
def _(D, Q):
    k = candle(D, "14:15", 5)
    if k is None: return []
    v = D.ind("ema", 5, 9)[k["j"]]; s = 1 if k["c"] > v else -1 if k["c"] < v else 0; B = D.bars(5)
    with np.errstate(invalid="ignore"): ex = sig_from(D, 5, B.c < k["l"] if s > 0 else B.c > k["h"])
    return [I(D, s, k["e"], sig=ex, tag="2:15 candle " + ("above" if s > 0 else "below") + " the 9 EMA")] if s else []


def _overnight(D, out, tag):
    """the call and the put `out` points out of the money, bought together at 3:10 pm and sold the next morning at 9:30"""
    m = T("15:10") - 1; e = 1 if D.is_exp else 0
    if D.upto < m: return []
    a = D.atm(m); c, p = a + out, a - out
    return [legs_intent(m, [(1, c, 1, e), (-1, p, 1, e)], carry=1, x_next="09:30", tag=tag)] if D.quoted(1, c, m, e) and D.quoted(-1, p, m, e) else []


@strat("R2-230-1", "Overnight straddle: ATM call and put at 3:10 pm, sold next morning", "buy",
       P=dict(expiry="next_exp", maxn=1, out=0),
       notes="Every day at 3:10 pm the call and the put at the money are bought together, and both are sold the next morning at 9:30. The trade needs a gap up or "
             "down: the side that goes into the money gains more than the other loses. After a flat open both lose time value, as the trader warns.",
       filled="The selling time is ours, inside the taught 9:15 to 10:30. The expiry is not stated: this week's options, next week's on the expiry day. No stop "
              "is given and none is used: the premium paid is the limit. Which days to trade is not stated ('only after research'), so no day is skipped; "
              "before a weekend or a holiday the pair is sold on the next trading day. One lot of each.")
def _(D, Q): return _overnight(D, Q["out"], "overnight straddle")


@strat("R2-230-2", "Overnight strangle: call and put 200 points out, sold next morning", "buy",
       P=dict(expiry="next_exp", maxn=1, out=200),
       notes="Every day at 3:10 pm a call 200 points above and a put 200 points below the at-the-money strike are bought together, and both are sold the next "
             "morning at 9:30. It is the overnight straddle with cheaper options further away, so it needs a bigger gap up or down. After a flat open both "
             "lose time value, as the trader warns.",
       filled="The selling time is ours, inside the taught 9:15 to 10:30. The expiry is not stated: this week's options, next week's on the expiry day. No stop "
              "is given and none is used: the premium paid is the limit. Which days to trade is not stated ('only after research'), so no day is skipped; "
              "before a weekend or a holiday the pair is sold on the next trading day. One lot of each.")
def _(D, Q): return _overnight(D, Q["out"], "overnight strangle")


def _paid(D, Q, pos, m):
    """the first half is sold at its target: the rest goes when the option is back at its cost"""
    a, b = pos.legs; return "back at cost" if not a["open"] and pos.price(1, m) <= b["in"] else None


@strat("R2-263", "Hammer on the option's own chart, confirmed by the next close", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", full=.6, under=1.0), manage=_paid,
       notes="5-minute chart of the option itself, the call and the put at the money. A hammer is a small green candle with a long lower wick. When the next candle "
             "closes above its high and is a full one with little wick, that option is bought at the close. If the next candle is not good enough, the one "
             "after it may do it, but then it must also close above the high of the candle in between. Stop 1 rupee under the hammer's low. Half is sold at "
             "1:2, the rest at 1:3; from the first target on the stop stands at cost and follows the price.",
       filled="Chart time and strike are not stated: 5 minutes, and the option that is at the money when the hammer closes. Only a put's chart is shown; calls are "
              "read the same way on their own. The lower wick is at least twice the body and twice the upper wick. 'Little wick' is a body of more than 60% "
              "of the candle, as the trader turns down one with 40% wick. The signal is dropped if the price goes under the stop first. The third target has "
              "no number and is left out; how the stop follows is ours. One price a minute is recorded, so the wicks are those of the minute prices. Hours "
              "9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:15", "14:45"):
        K, j = D.atm(int(H.m[i])), i - H.off
        for s in (1, -1):
            C = P.opt_chart(D, s, K, 0, 5, 0)
            if C is None or P.pin(C, j) != 1 or not C.c[j] > C.o[j]: continue
            top, low = float(C.h[j]), float(C.l[j]) - Q["under"]
            for q in range(j + 1, min(j + 3, C.n)):
                if not np.isfinite(C.c[q]): break
                if C.c[q] > top and C.c[q] > C.o[q] and P.body(C, q) > Q["full"] * P.rng(C, q):
                    c = float(C.c[q]); r = c - max(low, .05)
                    out.append(opt_intent(s, C.m[q], K, 0, stop=c - r, ptgt_pts=2 * r, ptgt2=c + 3 * r, trail_pts=(2 * r, 2 * r), tag="hammer on the option's chart")); break
                if C.l[q] <= low: break                                        # the stop was reached first
                top = max(top, float(C.h[q]))                                  # not good enough: the next one must close above this candle too
    return sorted(out, key=lambda x: x["m"])
