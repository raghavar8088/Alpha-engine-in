"""Coder 112 (batch R2-B69): R2-349 (candle crossing the 21 Hull moving average, 21 EMA beside it, 15 minutes), R2-350 (first 5-minute candle broken against its colour),
R2-352 (the 2:30 pm candle at a level the price had to come to first). R2-351 sells a put on a US fund and is left out."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, skip, T, I, sig_from


# ------------------------------------------------------------------------------------------------------ R2-349
@strat("R2-349", "Candle cross of the 21 Hull average, the 21 EMA as trend, 15-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", n=21, rr_t=2.0),
       notes="15-minute NIFTY with a 21-period Hull moving average, which turns early, and the slower 21 EMA. When a candle closes above the Hull line and the one before it had not, the ATM call is bought; when a candle "
             "closes below it and the one before had not, the ATM put. A mere touch of the line changes nothing. If the cross goes against the trend, that is while the candle still closes on the other side of the 21 EMA, it is only taken on a good "
             "strong candle in its direction: the crossing candle itself or a later one, or once a candle closes beyond the EMA too. The stop is just beyond the signal candle, the target twice the risk, and the option is "
             "sold earlier when a candle closes back across the Hull line, or at 15:15; at most two trades a day.",
       filled="The video names no option: the ATM option of this week is bought. It says nothing about a stop, a target or an exit: the stop (10 to 40 NIFTY points away) and the target are ours, and so is the exit on the "
              "cross back, which follows the trader's reading that this cross shows where the price turns. The trend is only called negative on the chart: here it is the side of the 21 EMA on which the candle closes. 'A good "
              "candle' has no number: its body is at least 60% of its range and the range at least the average of the 14 candles before. The 15-minute chart is the one shown, where three candles are called 45 minutes; "
              "the title speaks of scalping, but no faster chart is taught. The trader leaves the length 21 open to change: it is kept. Only crosses of today count, the first candle being compared with yesterday's last. "
              "Hours (9:20 to 14:45, out at 15:15) and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 15); h, e = H.ind("hma", Q["n"]), H.ind("ema", Q["n"]); a = H.off; out = []; wait = 0
    with np.errstate(invalid="ignore"): ex = {s: sig_from(D, 15, s * (H.c[a:] - h[a:]) < 0) for s in (1, -1)}
    for i in H.today("09:20", "14:45"):
        x = P.cross(H.c, h, i); s = wait = x or wait                          # wait: the side of today's last cross while it has given no trade yet
        if not s: continue
        trend = s * (H.c[i] - e[i]) > 0
        if not trend and P.strong(H, i) != s: continue
        m = int(H.m[i]); wait = 0
        out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], sig=ex[s],
                     tag="Hull cross " + ("up" if s > 0 else "down") + (" with the trend" if trend else ", strong candle against the trend")))
    return out


# ------------------------------------------------------------------------------------------------------ R2-350
@strat("R2-350", "First 5-minute candle broken against its colour: green low, red high", "buy",
       P=dict(maxn=2, t0="09:24", t1="12:00", rr_t=2.0, room=4.0),
       notes="The first 5-minute candle of the day (9:15 to 9:20) is left to close. If it is green, only its low is marked, and a later 5-minute candle that closes below that line buys the ATM put; if it is red, only its high "
             "is marked, and a candle that closes above it buys the ATM call. A break without a close beyond the line is not enough, and the other side of the candle is never traded. The stop is just beyond the candle that "
             "closed through the line, with a little space, the target is twice the risk, and what is left at 15:15 is sold. There is no trade when the first candle is an indecision candle, no entry after 12:00, and at most two trades a day.",
       filled="The captions keep only the first number of the trader's ratio rule: 1:2 is used. The other exit named, a pivot point, is explained in another video and is not played. The video speaks of a short entry and a "
              "long one, its title of options: the ATM put and call of this week are bought. Which candle the stop belongs to is only pointed at on the chart: here, as in the trader's example, the one that closed through "
              "the line. 'A little space' is 5 NIFTY points and the stop is at least 10 points away, as it should not be tight; for a big candle the trader does not want it at the candle's end but names no other place: it is "
              "never more than 40 points away. The indecision candle, which needs another method that is not explained, is here a first candle whose body is at most 15% of its height. The trader says that the setup "
              "mostly comes in the morning and that nobody has to wait longer: no entry after 12:00. The second trade, a new close through the line after the price had been back inside, and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off
    if not H.today("09:15", "09:20") or P.doji(H, a): return []
    s = -P.color(H, a); lv = float(H.h[a] if s > 0 else H.l[a]); out = []      # green: only the put under its low, red: only the call over its high
    if not s: return []
    for i in H.today("09:24", "12:00"):
        if not (s * (H.c[i] - lv) > 0 and s * (H.c[i - 1] - lv) <= 0): continue
        m = int(H.m[i]); st = P.stop_by(D, s, m, H.l[i] - Q["room"] if s > 0 else H.h[i] + Q["room"])
        out.append(I(D, s, m, st, rr=Q["rr_t"], tag="close " + ("above the red first candle" if s > 0 else "below the green first candle")))
    return out


# ------------------------------------------------------------------------------------------------------ R2-352
@strat("R2-352", "2:30 pm candle at a marked level after the price has come to it", "buy",
       P=dict(maxn=1, t0="14:14", t1="14:45", mark="14:00", far=20.0, near=10.0),
       notes="Nothing is traded all day until the price comes to a level marked beforehand. At 2 pm the levels at least 20 NIFTY points above and below the price are marked; then one waits. When NIFTY has risen to such a level "
             "around 2:30 pm and a 5-minute candle that closes between 2:15 and 2:45 turns back there, closing under the level, the ATM put is bought; the mirror, a fall to a level and a close back above it, buys the ATM "
             "call. The stop is just beyond the level and the candle, 10 to 40 points away; the exit is the next marked level on the way, else 15:15, as the close is near. If the price does not come to a level there is no "
             "trade that day, and there is never more than one.",
       filled="The video is a live trade: the exact rules of this 2:30 pm method are said to be in another video, so only what is spoken here is played. How the level was found is not said: yesterday's high, low and close, the "
              "15-minute turning points of the last days, today's open and first 15 minutes and the round hundreds stand in, marked at 2 pm and at least 20 points away, so that the price really has to come to them. 'Near about' the level is within 10 points. The trader waits to see what kind of candle forms "
              "but does not say which one: here it closes back from the level in its own colour or with a long wick. The stop is only called a bit large, and the line for the exit was only shown: the next marked level at least as "
              "far away as the stop is used, else twice the risk. Only the put is shown; the call at a level below is the mirror. The trader would take the same situation at 12 or 1 o'clock too; as the method is named after "
              "2:30 pm, only the half hour around it is played. The put bought had the strike nearest to the price: ATM; its expiry is not said: this week's. The limits of the stop (10 to 40 points) and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); idx = H.today("14:14", "14:45"); m0 = T(Q["mark"]) - 1
    if not idx or not np.isfinite(D.Cf[m0]): return []
    c0 = float(D.Cf[m0]); L = P.sr(D, m0); out = []
    for i in idx:
        for s in (1, -1):
            tip = float(H.l[i] if s > 0 else H.h[i]); R = [x for x in L if s * (c0 - x) >= Q["far"] and P.rejection(H, i, x, s, Q["near"])]
            if not R: continue
            lv = min(R, key=lambda x: abs(x - tip)); m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, min(tip, lv) if s > 0 else max(tip, lv))
            up, dn = P.around(L, c, abs(c - st)); g = up if s > 0 else dn
            out.append(I(D, s, m, st, tgt=g if g == g else c + 2 * (c - st), tag=f"{'down' if s > 0 else 'up'} to {lv:.0f} and back"))
    return out


skip("R2-351", "It sells a same-day put on a US fund (QQQ) at 9:45 New York time: no option is bought, and there is no rule for buying one.")
