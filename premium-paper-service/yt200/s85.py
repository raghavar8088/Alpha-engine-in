"""Coder 85: R2-297 (1-minute dip through the 50 EMA, close back over the 20 EMA channel), R2-298 (break of the 9:45 candle, premium stop raised in steps),
R2-299 (9:20 option near Rs 50, bought once it has risen), R2-300 (RSI 7 and three simple averages, half booked at 1:1)."""
import math

import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I, buy_stop_intent, candle, touch_after


# ------------------------------------------------------------------------------------------------------ R2-297
def _channel_lost(D, Q, pos, m):
    """once a 1-minute candle has closed back through the whole 20 EMA channel, the stop stands at that candle's low (its high for puts)"""
    s, x = pos.s, pos.x; far = float(D.L[m] if s > 0 else D.H[m])
    if "st" in x and s * (far - x["st"]) <= 0: return "stop moved to the candle that closed back through the channel"
    if s * (D.C[m] - D.ind("ema", 1, 20, "l" if s > 0 else "h")[m]) < 0 and s * (far - x.get("st", -s * math.inf)) > 0: x["st"] = far
    return None


@strat("R2-297", "1-minute dip through the 50 EMA, close back over the 20 EMA channel", "buy", manage=_channel_lost,
       P=dict(maxn=8, t0="09:20", t1="14:59", rr_t=2.0),
       notes="On 1-minute NIFTY two 20 EMAs, one of the highs and one of the lows, form a channel beside the 50 EMA. When a candle has dipped to or under the 50 EMA and a green candle then closes above the "
             "whole channel, while at least the channel's upper line is above the 50 EMA, the ATM call is bought as soon as that candle's high is passed. The stop is the channel's lower line or the 50 EMA, "
             "whichever is higher, and the target 2 x the risk; if a candle closes back under the channel first, the stop moves to that candle's low. The mirror (a rise to the 50 EMA, a red close under the "
             "channel, the break of its low) buys the put, with the stop at the channel's upper line or the 50 EMA, whichever is higher. Every trade needs a new touch of the 50 EMA; nothing is bought after 3 pm.",
       filled="The strike is not stated: the ATM option of this week. How long the break may take is not said: the order waits until a candle closes on the other side of the channel. A green close above the "
              "channel uses up the dip even when it comes too early (the whole channel still under the 50 EMA), as in the examples. The lines are read at the signal candle, and the risk runs from its high to the "
              "stop. The signal candle's own low, named as another possible stop, is not used. The trader takes every setup and names no limit; eight were taken on one of the days shown: at most eight a day. The "
              "start at 9:20 and the exit at 15:15 are ours. The break is seen when its minute ends, so the option is bought up to a minute after it; there is no trade if NIFTY is then already past the target or back at the stop.")
def _(D, Q):
    H = P.hist(D, 1, 1); o, h, l, c, top, bot, e = (z.tolist() for z in (H.o, H.h, H.l, H.c, H.ind("ema", 20, "h"), H.ind("ema", 20, "l"), H.ind("ema", 50))); out = []
    dip = {1: False, -1: False}; wait = None                                  # wait: the signal candle whose high (low) has not been passed yet: (side, level, stop)
    for i in range(len(c)):
        if not math.isfinite(c[i] + top[i] + bot[i] + e[i]): continue
        if wait is not None and wait[0] * ((h[i] if wait[0] > 0 else l[i]) - wait[1]) > 0:
            s, lv, st = wait; wait = None; m = int(H.m[i])
            if m >= T("09:20") and s * (c[i] - st) >= 2 and s * (lv - c[i]) + 2 * abs(lv - st) >= 1:       # not back at the stop, nor past the target, when the minute ends
                out.append(I(D, s, m, st, rr=Q["rr_t"], ref=lv, tag="dip to the 50 EMA, high broken" if s > 0 else "rise to the 50 EMA, low broken"))
        if l[i] <= e[i]: dip[1] = True
        if h[i] >= e[i]: dip[-1] = True
        s = 1 if c[i] > top[i] else -1 if c[i] < bot[i] else 0                # the candle closed above / below the whole channel
        if s and wait is not None and wait[0] == -s: wait = None
        if s and s * (c[i] - o[i]) > 0:
            if dip[s] and (top[i] > e[i] if s > 0 else bot[i] < e[i]): wait = (s, h[i], max(bot[i], e[i])) if s > 0 else (s, l[i], max(top[i], e[i]))
            dip[s] = False
    return out


# ------------------------------------------------------------------------------------------------------ R2-298
def _raised(D, Q, pos, m):
    """the stop goes up by `up` points for every `gain` points the option has made; once it was `lock` points ahead, that profit is not given back"""
    x, px = pos.x, pos.legs[0]["in"]; p = pos.price(0, m)
    if not np.isfinite(p): return None
    x["best"] = max(float(p), x.get("best", px)); won = x["best"] - px
    if won >= Q["lock"] and p <= px + Q["lock"]: return "locked profit kept"
    n = int(won // Q["gain"]); return "trailing stop" if n and p <= px * (1 - Q["sl"]) + n * Q["up"] else None


@strat("R2-298", "Break of the 9:45 candle (15 minutes), 25% stop raised in steps", "buy", manage=_raised,
       P=dict(maxn=2, t0="10:00", t1="14:45", tx="15:00", pstop=.25, sl=.25, gain=23.0, up=4.5, lock=31.0),
       notes="The high and low of NIFTY's 15-minute candle from 9:45 to 9:59 are marked. From 10:00 on the first price above the high buys the ATM call and the first price below the low the ATM put, without "
             "waiting for a candle to close; each side can trade once a day, on every day of the week. The stop is 25% under the price paid and goes up by 4.5 points for every 23 points the option gains. Once a "
             "trade has been 31 points ahead it is sold when it comes back to that profit. What is still open is sold at 3 pm; there is no other target.",
       filled="The video trades Bank Nifty: played on NIFTY. The trailing stop of 50 and 10 points becomes 23 and 4.5 (divided by 2.2). It is taken as points of the option, because it is set beside the option's own "
              "stop, although the trader says 'the market'. The amount of the simulator's setting 'lock minimum profit' is garbled in the captions (2000000): it is read as Rs 2,000 for one lot, 31 points at 65 "
              "units a lot. Whether the second side is still bought after the first is not said: both legs are set up in the simulator, so each trades once, with its own stop. The first price beyond the line "
              "counts, as the simulator buys by itself when the range breaks. The strike is ATM as taught; this week's expiry and the last entry at 14:45 are ours.")
def _(D, Q):
    B = candle(D, "09:45", 15); out = []
    if B is None: return out
    for s, lv in ((1, B["h"]), (-1, B["l"])):
        m = touch_after(D, lv, s, B["e"], "14:45")
        if m is not None: out.append(I(D, s, m, ref=lv, overlap=True, tag="above the 9:45 candle" if s > 0 else "below the 9:45 candle"))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-299
@strat("R2-299", "9:20 option near Rs 50, bought after a 15% rise", "buy",
       P=dict(strike="sig", maxn=2, prem=50.0, lo=25.0, hi=75.0, rise=.15, sl=.25, tp=.25),
       notes="At 9:20, when the swings of the first five minutes have settled, the NIFTY call and the NIFTY put that cost nearest Rs 50 are chosen. As soon as one of them has risen 15% above its 9:20 price it is "
             "bought: the call when the market goes up, the put when it goes down. The stop is 25% under the price paid and goes up one point for every point gained; the target is 25%. It trades only on the "
             "expiry day, on the session before it and on the first session after an expiry (four sessions to go), as the trader says it does not work on the other days.",
       filled="The video gives ranges: a rise of 10 to 20%, a stop and a target of 20 to 30% each. The middle of each is used. The strike is said to be chosen a little differently on the three days, without saying "
              "how: Rs 50 on all of them. Whether the other option may still be bought after the first is not said: each side can trade once a day, with its own stop. This week's expiry, the last entry at 14:45 "
              "and the exit at 15:15 are ours. Only ten strikes on each side of the money are recorded: when none of them costs Rs 25 to 75 at 9:20, as on very nervous days, that side is not traded. The days are "
              "counted in sessions to the expiry, not by their names, so they shift in a week with a holiday.")
def _(D, Q):
    m = T("09:20") - 1; out = []
    if D.dte not in (0, 1, 4): return out
    for s in (1, -1):
        K = D.by_premium(s, m, Q["prem"], 0, Q["lo"], Q["hi"])
        if K is None: continue
        lv = float(D.opt(s, K, 0)["cf"][m]) * (1 + Q["rise"])
        out.append(buy_stop_intent(s, m, K, 0, lv, "14:45", pstop_x=Q["sl"], ptgt_x=Q["tp"], trail_pts=(1.0, Q["sl"] * lv), overlap=True, tag=f"{'call' if s > 0 else 'put'} up 15% from its 9:20 price"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-300
def _two_lots(D, Q, pos, m):
    """the second lot leaves when a 5-minute candle closes back across SMA 10; once one lot is out, the other is sold when it is back at its cost or below"""
    first, second = (x["open"] for x in pos.legs); out = []
    if second and m % 5 == 4 and pos.s * (D.bars(5).c[m // 5] - D.ind("sma", 5, 10)[m // 5]) < 0: out.append(("close", 1, "closed back across SMA 10")); second = False
    if first != second and pos.price(0, m) <= pos.legs[0]["in"]: out.append(("close", 0 if first else 1, "one lot out, the other back at cost"))
    return out


@strat("R2-300", "RSI 7 beyond 60 or 40 and a close past three averages, candle break", "buy", manage=_two_lots,
       P=dict(maxn=4, t0="09:20", t1="14:45", tx="15:00", hi=60.0, far=2.5, side_max=2),
       notes="5-minute NIFTY with RSI 7 and the simple averages of 10, 20 and 50 candles. When RSI is above 60 and a green candle closes above all three averages, its high is marked, and two lots of the ATM call are "
             "bought as soon as NIFTY passes it; the mirror (RSI under 40, a red close below all three, the break of its low) buys the put. The stop lies under the candle on which RSI crossed 60 and the one before "
             "it, whichever low is lower. One lot is sold at 1:1; the other leaves when a candle closes back across the average of 10, and once one lot is out the other is sold when it is back at its cost or "
             "below. At most two trades on each side, none after 2:45 pm, all out at 3 pm.",
       filled="The video trades Bank Nifty: played on NIFTY; no number had to be scaled. Two stops are given, the low of the candle before the entry and the two-candle low of the running code: the second one, used in "
              "all the examples, is taken. How long the mark counts is not said: until a candle closes that no longer meets the conditions; before the next trade on that side they must have failed and be met again. The "
              "advice to avoid very big candles is followed as the trader puts it at the end: no trade when the marked price and the stop are more than 2.5 x ATR 14 apart (they say 2 or 3 times). Cost is the "
              "price paid for the option. This week's expiry is ours.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; c, r, atr = H.c, H.ind("rsi", 7), H.ind("atr", 14); A = np.array([H.ind("sma", n) for n in (10, 20, 50)]); out = []
    for s in (1, -1):
        with np.errstate(invalid="ignore"): over = s * (r - 50) > Q["hi"] - 50; ok = over & (c > A.max(0) if s > 0 else c < A.min(0))
        x, near, far = (D.H, H.h, H.l) if s > 0 else (D.L, H.l, H.h); done = a > 0 and bool(ok[a - 1]); mark = None
        for i in range(a, a + H.n):
            if mark is not None:
                with np.errstate(invalid="ignore"): f = np.flatnonzero(s * (x[H.t0[i]:H.m[i] + 1] - mark[0]) > 0)
                if len(f):
                    m = int(H.t0[i]) + int(f[0]); lv, st = mark; mark = None; px = float(D.Cf[m])
                    if T("09:20") <= m <= T("14:45") and s * (px - st) >= 2 and s * (lv - px) + abs(lv - st) >= 1:
                        out += [I(D, s, m, st, rr=1.0, ref=lv, itgt2=None, oco=f"{'call' if s > 0 else 'put'} {n}", tag="RSI over 60, candle high broken" if s > 0 else "RSI under 40, candle low broken")
                                for n in range(1, Q["side_max"] + 1)]           # each name counts once a day: two trades a side
            if not ok[i]: mark, done = None, False; continue
            if done or P.color(H, i) != s: continue
            done = True; k = i                                                  # the first candle of its colour that meets every condition
            while k > 1 and over[k - 1]: k -= 1                                 # back to the candle on which RSI crossed the line
            st = float(min(far[k - 1:k + 1]) if s > 0 else max(far[k - 1:k + 1])) - s
            if abs(near[i] - st) <= Q["far"] * atr[i]: mark = (float(near[i]), st)
    return sorted(out, key=lambda z: z["m"])
