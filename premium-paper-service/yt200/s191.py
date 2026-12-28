"""Coder 191: R1-014 (back at yesterday's max pain), R1-028 (15-minute range break, 1-minute pullback to the middle Bollinger Band), R1-045 (gap-up trap),
R1-055 (first 15 minutes hold yesterday's low), R1-086-1 (against a fast opening run), R1-096 (morning momentum with open interest), R1-124-3 (30-minute
opening range, stop at its far side), R1-129 (stop hunt beyond yesterday's high), R1-261 (RSI divergence at the Bollinger Band, 1-minute)."""
import math

import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I, first_break, sig_from, strike_round


# ------------------------------------------------------------------------------------------------------ R1-014: yesterday's max pain
def _pain(D):
    """max pain at yesterday's close, for the expiry that is traded today; None if it was not recorded"""
    if "s191_pain" not in D._oc:
        Y = D.prev(1); e = None if Y is None else 0 if Y.near == D.near else 1 if Y.next == D.near else None
        D._oc["s191_pain"] = None if e is None else P.max_pain(Y, 374, e)
    return D._oc["s191_pain"]


@strat("R1-014", "Return to yesterday's max pain after a line around it breaks, 50 points", "buy",
       P=dict(strike="sig", maxn=1, t0="09:15", t1="14:45", pts=50.0),
       notes="Yesterday's max pain is marked on NIFTY with two lines: the highest and the lowest price of yesterday after NIFTY had first touched that level; today "
             "must open between them. If the lower line breaks and the next strike below it is reached too, the put is bought as soon as NIFTY is back at max pain; "
             "if that strike holds, the call is bought once a minute closes above max pain again (mirror at the upper line). The option struck at max pain is bought, "
             "with stop and target 50 NIFTY points on either side of max pain. A day that touches max pain before it breaks a line is left alone. One trade a day, "
             "out at 15:15; such days come once or twice a month.",
       filled="The trader reads max pain from a website after 4 pm; here it is worked out from the open interest at yesterday's close (about ten strikes on each side "
              "of the price) for the expiry traded today. Only the break of the lower line is explained, but both lines and both strikes are marked: the upper line is "
              "played as the mirror. 'Back at' max pain is a touch, 'back above' it a 1-minute close. Leaving a day that touches max pain first is called a bonus rule "
              "in the video; here it always counts. Hours are not stated (the title speaks of 9:30, but the days shown trade within the first minutes): entries from "
              "the first minute to 14:45. Expiry not stated: this week's option.")
def _(D, Q):
    mp = _pain(D)
    if mp is None: return []
    X = D.prev_minutes(1); h, l = X[:, 1], X[:, 2]
    with np.errstate(invalid="ignore"): f = np.flatnonzero((l <= mp) & (h >= mp))
    if not len(f): return []                                                  # yesterday did not touch it
    lo, hi = float(np.nanmin(l[f[0]:])), float(np.nanmax(h[f[0]:]))
    if not lo < D.open < hi or D.open == mp: return []
    b = -1 if D.open < mp else 1                                              # the side of max pain the day opens on: that line has to break first
    lv, K1 = (lo, (math.ceil(lo / 50) - 1) * 50) if b < 0 else (hi, (math.floor(hi / 50) + 1) * 50)
    A, Z = (D.L, D.H) if b < 0 else (D.H, D.L); gone = through = False
    def trade(s, m, tag):
        c, stop, tgt = D.Cf[m], mp - s * Q["pts"], mp + s * Q["pts"]          # nothing is bought when the minute has already run to the stop or the target
        return [I(D, s, m, stop, tgt=tgt, ref=mp, K=int(mp), e=0, tag=tag)] if s * (c - stop) >= 2 and s * (tgt - c) >= 2 and D.quoted(s, mp, m) else []
    for m in range(T("14:45") + 1):
        if not np.isfinite(D.C[m]): continue
        first = b * (D.C[m] - D.O[m]) < 0                                     # a minute that reaches both the line and max pain: its colour tells which came first
        back, line, strike = b * (Z[m] - mp) <= 0, b * (A[m] - lv) > 0, b * (A[m] - K1) >= 0
        if not gone:
            if back and not (line and first): return []                       # max pain came first
            gone = line
            if not line: continue
        if first or not back: through = through or strike
        if back and through: return trade(b, m, "back at max pain, the next strike was broken")
        if back and b * (D.C[m] - mp) < 0: return trade(-b, m, "back through max pain, the next strike held")
        through = through or strike
    return []


# ------------------------------------------------------------------------------------------------------ R1-028: 15-minute range, 1-minute pullback
def _pullback(D, H, mid, s, i, edge, Q):
    """after the 15-minute close beyond `edge` (candle i): the 1-minute pullback from the extreme that touches the middle band and holds it, then a close beyond that extreme"""
    X, Y = (D.H, D.L) if s > 0 else (D.L, D.H); a, m0 = int(H.t0[i]), int(H.m[i])
    k = a + int(np.nanargmax(s * X[a:m0 + 1])); ext = float(X[k]); low = None; lost = False
    for m in range(k + 1, T("14:45") + 1):
        c, v = D.C[m], mid[m]
        if not (np.isfinite(c) and np.isfinite(v)): continue
        if s * (c - v) < -Q["near"]: lost, low = True, None                   # closed through the band: this pullback has failed
        if not lost:
            if low is not None: low = s * min(s * low, s * Y[m])
            elif s * (Y[m] - v) <= Q["near"]: low = Y[m]
            if m > m0 and low is not None and s * (c - ext) > 0 and s * (c - D.O[m]) > 0:
                return I(D, s, m, P.stop_by(D, s, m, float(low)), rr=Q["rr_t"], tag="pullback to the middle band, " + ("high" if s > 0 else "low") + " broken")
        if s * (X[m] - ext) > 0 and (lost or low is None): ext, lost = float(X[m]), False
        if m > m0 and m % 15 == 14 and s * (c - edge) < 0: return None        # a 15-minute close back inside the range: a false breakout
    return None


@strat("R1-028", "15-minute range breakout, 1-minute pullback to the Bollinger middle band", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", n=6, width=2.5, big=2.0, near=5.0, rr_t=1.0),
       notes="On 15-minute NIFTY a sideways range must be left by a candle that opens inside it and closes outside, in the direction of the trend. After an upward "
             "break the 1-minute chart has to come back to the middle Bollinger Band (20) and hold it; when a green 1-minute candle then closes above the high made "
             "before that pullback, the ATM call is bought (the mirror buys the ATM put). The stop is just beyond the pullback and the target as far away as the stop "
             "(1:1). Without a pullback to the band, or after a very large breakout candle, there is no trade. At most three trades a day, entries until 14:45, out at "
             "15:15.",
       filled="Ranges are drawn by hand in the video: here six 15-minute candles (yesterday's last ones may be among them) that together are no taller than 2.5 average "
              "candles. The trend is not defined: the 20 EMA on 15 minutes must have moved in the direction of the break since the range began. 'Almost touching' the "
              "band is within 5 NIFTY points; it is lost when a minute closes more than 5 points beyond it, and then a new high (low) and a new pullback are needed. "
              "'Very large' is over twice the average candle. A 15-minute close back inside the range ends the set-up. A candle that opens outside the range (a gap) "
              "does not count, as in the video; 'not near the close' is read as 14:45. The band is optional in the video and always used here. They allow up to 1:1.5 "
              "or the size of the last move as target: their standard 1:1 is played. The strike (ATM of this week) and three trades a day are ours.")
def _(D, Q):
    H, M = P.hist(D, 15, 6), P.hist(D, 1, 1); e, mid = H.ind("ema", 20), M.ind("sma", 20)[M.off:]; n = Q["n"]; out = []
    for i in H.today("09:15", "14:30"):
        b = P.box(H, i, n, Q["width"])
        if b is None: continue
        hi, lo = b; s = 1 if H.c[i] > hi else -1 if H.c[i] < lo else 0
        if not s or not lo <= H.o[i] <= hi or P.rng(H, i) > Q["big"] * H.atr(i - 1) or not s * (e[i - 1] - e[i - 1 - n]) > 0: continue
        it = _pullback(D, H, mid, s, i, hi if s > 0 else lo, Q)
        if it is not None and all(it["m"] != x["m"] for x in out): out.append(it)
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R1-045: gap-up trap
def _two_lots(D, Q, pos, m):
    """one of the two lots is sold at 10:30 (or half an hour after a later entry); from then on the stop of the other follows NIFTY's best price at the distance of the first risk"""
    if pos.m0 < 0 or m < max(T("10:30") - 1, pos.m0 + 30): return None
    if pos.legs[0]["open"]: return [("close", 0, "first lot booked")]
    x = D.L[pos.m0 + 1:m]
    if not np.isfinite(x).any(): return None
    return "trailing stop" if D.H[m] >= float(np.nanmin(x)) + float(D.bars(5).h[0] - D.bars(5).l[0]) else None


@strat("R1-045", "Gap-up trap: put under the low of a red first 5-minute candle", "buy",
       P=dict(side="put", maxn=1, t0="09:20", t1="10:45", gap=0.4), manage=_two_lots,
       notes="NIFTY must have risen in the last half hour of yesterday, open today with a gap up of at least 0.4% and make a red first 5-minute candle (9:15 to 9:20): "
             "those who bought the good news are trapped. The ATM put is bought when NIFTY falls below the low of that candle, until 10:45 at the latest; the stop is "
             "its high. Of two lots one is sold at 10:30, the other is held until 15:15 with a trailing stop. One trade a day, no calls. All this seldom comes together "
             "on an index: less than one trade a month is to be expected.",
       filled="The video trades shares (F&O shares that gap up by at least 1.8 to 2%, picked with a scanner): played on NIFTY. An index moves about half as much as a "
              "share, and the trader would take a gap of 1% too when the open is the day's high: 0.4% of NIFTY stands for that; 2% of a share would be 0.7 to 0.8%, "
              "which hardly ever comes together with the other conditions. 'A good rally' in the last half hour is any rise. How to trail is not said: once the first "
              "lot is sold, the stop follows NIFTY's best price at the distance of the first risk. The last entry at 10:45 is ours (the trader calls it a set-up for "
              "the first one to one and a half hours); after an entry later than 10:00 the first lot is sold half an hour after it. An open equal to the high is called "
              "stronger, not required. The expiry is ours: this week.")
def _(D, Q):
    B = D.bars(5); y = D.prev_minutes(1)[:, 3]; y = y[np.isfinite(y)]
    if not (D.gap >= Q["gap"] and B.c[0] < B.o[0] and len(y) > 30 and y[-1] > y[-31]): return []
    hi, lo = float(B.h[0]), float(B.l[0])
    for m in range(5, T("10:45") + 1):
        if D.L[m] < lo: return [I(D, -1, m, hi, ref=lo, itgt2=None, tag="low of the red first candle broken")]
    return []


# ------------------------------------------------------------------------------------------------------ R1-055: the first 15 minutes hold yesterday's low
@strat("R1-055", "First 15 minutes hold at yesterday's low, call before the breakout", "buy",
       P=dict(maxn=2, t0="09:40", t1="11:15", near=.001, held=2, start=10.0, rr_t=7.0),
       notes="NIFTY opens near yesterday's close, falls in the first 15 minutes to yesterday's low and is held there. When at least two more 5-minute candles have moved "
             "in a narrow zone without breaking that low, the ATM call is bought as soon as the next green candle begins to form, without waiting for a breakout; a "
             "second lot is added when a 5-minute candle closes above the zone. The stop is just under the candle of the entry, the target seven times the risk. The "
             "mirror at yesterday's high buys the ATM put. Entries until 11:15, out at 15:15; this set-up is rare, about two days a month.",
       filled="Only the call side is shown, on one day (26 October 2026); yesterday's high is named as a key level too, so the put side is its mirror. The two lows lie at "
              "the same place when they are within 0.1% (about 25 points) of each other; 'near yesterday's close' is a gap of at most 0.15%. The zone is narrow when it "
              "is no taller than the first 15 minutes. A green candle 'begins to form' when a minute closes at least 10 points above the open of the running 5-minute "
              "candle (the trader was in at about 25). The stop is that candle's low so far, 10 to 40 points away (20 to 25 in the video). The target is left open "
              "(1:7 or 1:8 by appetite for risk): 1:7 is played. The second lot has its own candle's low as stop and is left out when the first lot has been stopped. "
              "The strike is not stated: ATM of this week. The trader speaks of the first two hours: last entry 11:15. Yesterday's open and close, their two other key "
              "levels, are left out: no trade at them is shown.")
def _(D, Q):
    hi, lo = P.first_range(D, 15); out = []
    if not np.isfinite(hi) or P.gap_kind(D): return out
    for s, lv, edge in ((1, D.PL, lo), (-1, D.PH, hi)):
        if not (abs(edge - lv) <= Q["near"] * lv and s * (D.open - lv) > 0): continue
        X, Y = (D.H, D.L) if s > 0 else (D.L, D.H); stop = top = None
        for m in range(15, T("11:15") + 1):
            if not np.isfinite(D.C[m]): continue
            if s * (Y[m] - edge) < 0: break                                   # the low of the first 15 minutes is broken
            a = m - m % 5                                                     # start of the running 5-minute candle
            if a < 15 + 5 * Q["held"]: continue
            low = float(s * np.nanmin(s * Y[a:m + 1]))
            if stop is None:
                t = float(s * np.nanmax(s * X[15:a])); o = D.O[a:m + 1]; o = o[np.isfinite(o)]
                if s * (t - s * np.nanmin(s * Y[15:m + 1])) <= hi - lo and len(o) and s * (D.C[m] - o[0]) >= Q["start"]:
                    top, stop = t, P.stop_by(D, s, m, low); out.append(I(D, s, m, stop, rr=Q["rr_t"], tag=("low" if s > 0 else "high") + " of the first 15 minutes holds"))
                continue
            if s * (Y[m] - stop) <= 0: break
            if m % 5 == 4 and s * (D.C[m] - top) > 0: out.append(I(D, s, m, P.stop_by(D, s, m, low), rr=Q["rr_t"], overlap=True, tag="second lot, zone broken")); break
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R1-086-1: against a fast opening run
@strat("R1-086-1", "Against a fast run from the open once the structure has broken twice", "buy",
       P=dict(maxn=2, t0="09:20", t1="11:30", tf=3, run=.3, far=1.0, clean=.25, rr_t=2.0),
       notes="NIFTY opens, flat or with a gap, and runs fast in one direction; that run is never followed, the trade goes against it after a 'double price action'. After "
             "a fast rise: a low forms, NIFTY bounces, a 3-minute candle closes below that low (no trade yet), NIFTY bounces again, and when a candle closes below the "
             "new low the ATM put is bought. After a fast fall the mirror buys the ATM call. The stop is beyond the last bounce, the target twice the risk. Entries "
             "until 11:30, at most two trades a day, out at 15:15; it comes on about four days a month.",
       filled="The video names no option: the ATM option is bought. No chart is named: 3-minute candles, because the run, two lows and two breaks have to fit into the "
              "morning. A 'fast, continuous' run is here: the day's extreme was made in the first hour, at least 0.3 of an average day's range away from the open, with at "
              "most a quarter of that distance given to the other side first. Runs that went too far are left alone, without a number in the video: more than one average "
              "day's range. A low (high) counts once the next candle has not gone beyond it; breaks count on a close only, as in the video. Stop and target are not given, "
              "only that morning stops are a little larger: the stop may be up to 60 points away, the target is 2 x the risk. A false breakout or a stop hunt is named as "
              "another reason for the same trade, but without a rule: left out. The video's other case, the break of an opening range, is another rule and not part of this "
              "one.")
def _(D, Q):
    H = P.hist(D, Q["tf"]); w = P.adr(D); o = H.off; out = []; last = T("10:15"); done = set()
    if not (np.isfinite(D.open) and w > 0): return out
    for i in H.today("09:20", "11:30"):
        if i < o + 5: continue
        for r in (1, -1):                                                     # r: the direction of the run; the trade goes the other way
            X, Y = (H.h, H.l) if r > 0 else (H.l, H.h); k = o + int(np.nanargmax(r * X[o:i + 1])); run = r * (X[k] - D.open)
            if not Q["run"] * w <= run <= Q["far"] * w or H.m[k] >= last or -r * (r * np.nanmin(r * Y[o:k + 1]) - D.open) > Q["clean"] * run: continue
            L = P.last_swings(H, i, -r, 2, 1, True)
            if len(L) < 2 or L[1][0] <= k or (r, k) in done: continue
            (b, pb), (a, pa) = L
            if not r * (pa - pb) > 0 or not (r * (pa - H.c[a + 1:b + 1]) > 0).any(): continue
            if r * (pb - H.c[i]) > 0 and r * (pb - H.c[i - 1]) <= 0 and not (r * (pb - H.c[b:i]) > 0).any():
                m = int(H.m[i]); bounce = float(r * np.nanmax(r * X[b:i + 1])); done.add((r, k))
                out.append(I(D, -r, m, P.stop_by(D, -r, m, bounce, most=60.0), rr=Q["rr_t"], tag="second " + ("low" if r > 0 else "high") + " broken after the run"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-096: morning momentum with open interest
@strat("R1-096", "Morning momentum: first candle holds, past yesterday's high, open interest up", "buy",
       P=dict(maxn=2, t0="09:34", t1="12:00", big=1.25, rest=1),
       notes="On 5-minute NIFTY the low of the first candle must still be the day's low, the candles clearly larger than yesterday's and the green ones larger than the red "
             "ones, and yesterday's high must have been crossed in the first half hour. The ATM call is bought when a strong green candle (large body, small wicks) closes "
             "above the day's high after a pause while the open interest in the calls rises; the mirror below yesterday's low buys the ATM put. The stop is below the "
             "breakout candle and then follows the price; two strong red candles in a row end the trade too, there is no fixed target. One or two trades a day, entries "
             "from 9:35 to 12:00, out at 15:15; on an index such days come about twice a month.",
       filled="The video trades shares, picked with a paid tool: played on NIFTY. 'Clearly larger' candles: today's average range is at least 1.25 times yesterday's (an "
              "index moves less than a share). The 'simple or consolidation breakout' is a close beyond a day's high with at least one candle of pause after it. The open "
              "interest is that of seven call strikes around the price since the open (put strikes for the put). The first stop is not stated: under the breakout candle, "
              "10 to 40 points away; nor is how to trail: the stop follows the best price at the distance of the first risk. 'Big red candles' are two strong ones in a "
              "row, as in the trade shown. The trader gives three starting times (after 9:30, 10:15 or 10:30): the earliest, used in the trade shown, is played; the "
              "momentum lasts until 11 or 12: last entry at 12:00. Leaving at once when 'the data' looks weak is left out, no rule is given. The strike is not stated: ATM "
              "of this week.")
def _(D, Q):
    H = P.hist(D, 5); o = H.off; r, bd = H.h - H.l, H.c - H.o; y = H.day == 1; out = []
    if not (y.any() and np.isfinite(H.c[o]) and np.isfinite(D.PH + D.PL)): return out
    big = Q["big"] * float(np.nanmean(r[y])); st = np.array([P.strong(H, i) if np.isfinite(H.c[i]) else 0 for i in range(o, o + H.n)])
    for s, lv in ((1, D.PH), (-1, D.PL)):
        X, Y = (H.h, H.l) if s > 0 else (H.l, H.h); crossed = False
        red = sig_from(D, 5, np.concatenate([[False], (st[1:] == -s) & (st[:-1] == -s)]))
        for i in H.today("09:15", "12:00"):
            m = int(H.m[i])
            if i > o and s * (Y[i] - Y[o]) < 0: break                          # the first candle's low is no longer the low of the day
            crossed = crossed or s * (H.c[i] - lv) > 0
            if m >= T("09:45") - 1 and not crossed: break                      # yesterday's high was not crossed in the first half hour
            if m < T("09:34") or st[i - o] != s or not s * (H.c[i] - lv) > 0 or np.nanmean(r[o:i + 1]) < big: continue
            top = s * np.nanmax(s * X[o:i]); k = o + int(np.nanargmax(s * X[o:i])); z = s * bd[o:i + 1]
            if not s * (H.c[i] - top) > 0 or i - k <= Q["rest"]: continue
            if (z < 0).any() and not z[z > 0].mean() > -z[z < 0].mean(): continue
            if P.oi_flow(D, m, None, 3)[0 if s > 0 else 1] > 0:
                stop = P.stop_by(D, s, m, float(Y[i])); d = abs(float(D.Cf[m]) - stop)
                out.append(I(D, s, m, stop, itrail=(d, d), sig=red, tag="day's " + ("high" if s > 0 else "low") + " broken, open interest rising"))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R1-124-3: 30-minute opening range
@strat("R1-124-3", "30-minute opening range breakout, stop at the far side of the range", "buy",
       P=dict(maxn=1, t0="09:45", t1="14:45", rr_t=2.0),
       notes="The high and low of NIFTY's first 30 minutes (9:15 to 9:45) are the range. When a 5-minute candle closes above it the ATM call is bought, when one closes "
             "below it the ATM put. The stop is the opposite end of the range, the target twice that distance. One trade a day, the first break only; what is still open "
             "is sold at 15:15.",
       filled="The rule is taught on NIFTY futures. The video names no option: the ATM option is bought (this week's), the call for a long and the put for a short trade. "
              "It uses a range of 15 or of 30 minutes: the 30-minute one is played, as other strategies of this desk play 15 minutes. No target and no exit time are given: "
              "2 x the risk and 15:15; after a wide range that target is seldom reached. The number of trades a day is not said: the first break only.")
def _(D, Q):
    hi, lo = P.first_range(D, 30); r = first_break(D, hi, lo, "09:45", "14:45", tf=5)
    if r is None: return []
    s, m = r; return [I(D, s, m, lo if s > 0 else hi, rr=Q["rr_t"], tag="closed " + ("above" if s > 0 else "below") + " the first 30 minutes")]


# ------------------------------------------------------------------------------------------------------ R1-129: stop hunt beyond yesterday's high
def _to_cost(D, Q, pos, m):
    """when NIFTY passes the day's extreme known at the signal, the option's stop goes to the price paid (before 13:00 only 5 points up)"""
    if pos.m0 < 0: return None
    X = D.H if pos.s > 0 else D.L; top = pos.s * float(np.nanmax(pos.s * X[:pos.m0 + 1]))
    if pos.s * (X[m] - top) > 0: pos.x["broke"] = 1
    if not pos.x.get("broke"): return None
    late = m >= T("13:00"); return ("stop at cost" if late else "raised stop") if pos.price(0, m) <= pos.legs[0]["in"] - (0.0 if late else 4.0) else None


@strat("R1-129", "Stop hunt beyond yesterday's high: option 100 points in the money, 9-point stop", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="13:30", tx="14:00", back=3, itm=100.0), manage=_to_cost,
       notes="On 5-minute NIFTY the price is above yesterday's high and the averages are rising (EMA 9 above EMA 21). It dips under the last low, takes the stops there and "
             "comes back: when a green candle closes above that low and above EMA 9 again, the call about 100 points in the money is bought (mirror below yesterday's low: "
             "the put). The stop is 9 rupees under the price paid, a sell order waits 59 rupees above it. When NIFTY passes the day's high, the stop goes up to the price "
             "paid, before 13:00 only by 5 rupees. Last entry 13:30, everything sold by 14:00, at most two trades a day.",
       filled="One live trade is shown (21 September 2026), without fixed rules. The chart is not named: 5 minutes; nor are the averages: EMA 9 and 21. A 'stop hunt' is here "
              "a trade beyond the last turning point of the day within the last four candles. The strike is not spoken: a round hundred about 100 points in the money fits "
              "the 141 rupees paid that day. The stop is said to lie under the candle and was 9 rupees: the 9 rupees are played. The order at 200 stood 59 rupees above cost. "
              "For the put no rule is given: mirror. The trader had to leave at 2 pm that day: 14:00 is kept, the last entry at 13:30 is ours. Left out: buying in parts "
              "while the candle still forms, and the small raise of the stop half-way up the candle, which was taken back minutes later.")
def _(D, Q):
    H = P.hist(D, 5); a, b = H.ind("ema", 9), H.ind("ema", 21); out = []; used = set()
    for i in H.today("09:20", "13:30"):
        for s, lv in ((1, D.PH), (-1, D.PL)):
            c, Y = H.c[i], H.l if s > 0 else H.h
            if P.color(H, i) != s or not (s * (c - lv) > 0 and s * (c - a[i]) > 0 and s * (a[i] - b[i]) > 0 and s * (b[i] - b[i - 1]) > 0): continue
            for q in range(i, max(i - Q["back"], H.off) - 1, -1):              # the candle that went beyond the last low known before it
                L = P.last_swings(H, q - 1, -s, 1, 2, True)
                if not L or (s, L[0][0]) in used or not s * (Y[q] - L[0][1]) < 0 or not s * (c - L[0][1]) > 0: continue
                m = int(H.m[i]); K = strike_round(D.Cf[m] - s * Q["itm"], 100)
                if D.quoted(s, K, m): used.add((s, L[0][0])); out.append(I(D, s, m, K=K, e=0, pstop_pts=9.0, ptgt_pts=59.0, tag="stops beyond the last " + ("low" if s > 0 else "high") + " taken, price back"))
                break
    return out


# ------------------------------------------------------------------------------------------------------ R1-261: divergence at the Bollinger Band
def _to_band(X, far, s, j, ref, risk, Q):
    """exit array: the opposite band is reached, or 1:2 was reached and five minutes brought no better price"""
    e = np.zeros(375, bool); o = len(X) - 375; best, at = -1e9, j
    for q in range(j + 1, len(X)):
        if not np.isfinite(X[q]): continue
        if s * X[q] > best: best, at = s * X[q], q
        e[q - o] = s * (X[q] - far[q]) >= 0 or (best - s * ref >= Q["rr_min"] * risk and q - at >= 5)
    return e


@strat("R1-261", "RSI divergence at the Bollinger Band, 1-minute scalp to the other band", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", look=40, tol=1.0, wait=5, rr_min=2.0),
       notes="1-minute NIFTY with Bollinger Bands (20, 2) and RSI 14: the price makes a new low, or the same low again, at the lower band while the RSI makes a higher low. The "
             "next green candle is the signal: the ATM call is bought when NIFTY trades above its high within five minutes; if its low breaks first, there is no trade. The stop "
             "is just under that candle, the target is the upper band as it moves; when that band is nearer than twice the risk, the trade is left out. The mirror at the upper "
             "band buys the ATM put. At most three trades a day, out at 15:15.",
       filled="The video trades shares: played on NIFTY. The video names no option: the ATM option is bought (this week's). Bands and RSI have their usual settings. How lows are "
              "compared is not said: the new low against the last turning point of the day (two candles on each side) up to 40 minutes back, and the lowest RSI beside each of "
              "them; the same low is within 1 point. The green candle (no doji) comes within five candles of the low; the stop is at least 5 points away. The trader also leaves "
              "when the price stalls just short of the band after about 1:2: here when 1:2 was reached and five minutes brought no better price. Hours are not stated: 9:20 to "
              "14:45, three trades a day.")
def _(D, Q):
    H = P.hist(D, 1, 1); o = H.off; lo, _mid, hi = H.ind("bb", 20, 2.0); rsi = H.ind("rsi", 14); out = []; used = set()
    for g in H.today("09:20", "14:45"):
        s = P.color(H, g)
        if not s or P.doji(H, g): continue
        X, Y, near, far = (H.h, H.l, lo, hi) if s > 0 else (H.l, H.h, hi, lo); w = Y[max(g - 4, o):g + 1]
        if not np.isfinite(w).all(): continue
        q = max(g - 4, o) + int(np.argmin(s * w))                              # the new low, among this candle and the four before it
        if not s * (Y[q] - near[q]) <= 0: continue
        L = P.last_swings(H, q - 1, -s, 1, 2, True)
        if not L or q - L[0][0] > Q["look"] or (s, q) in used: continue
        a, pa = L[0]; r = s * rsi                                              # RSI: its own low near each of the two price lows
        if not (s * (Y[q] - pa) <= Q["tol"] and r[max(q - 2, o):g + 1].min() > r[max(a - 2, o):a + 3].min()): continue
        for j in range(g + 1, min(g + 1 + Q["wait"], o + 375)):
            if not np.isfinite(H.c[j]) or s * (Y[j] - Y[g]) < 0: break         # the candle's low goes first: no trade
            if not s * (X[j] - X[g]) > 0: continue
            m = int(H.m[j]); stop = P.stop_by(D, s, m, float(Y[g]), least=5.0); ref = float(X[g]); risk = s * (ref - stop); used.add((s, q))
            if risk > 0 and s * (far[j] - ref) >= Q["rr_min"] * risk and s * (far[j] - X[j]) > 0:
                out.append(I(D, s, m, stop, ref=ref, sig=_to_band(X, far, s, j, ref, risk, Q), tag="RSI divergence at the " + ("lower" if s > 0 else "upper") + " band"))
            break
    return sorted(out, key=lambda z: z["m"])
