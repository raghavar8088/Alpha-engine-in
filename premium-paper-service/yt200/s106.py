"""Coder 106: R2-325 (expiry-afternoon gamma blast at a turning place), R2-326-1, -2, -3 (5-minute triangle break; both sides of a sideways channel; sell on rise),
R2-327 (15-minute Supertrend 7/1 cross), R2-328-1, -2 (pin bars at the end of a move; hammer on a cheap option's own chart on the expiry afternoon)."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I, opt_intent, sig_from


# ------------------------------------------------------------------------------------------------------ R2-325
@strat("R2-325", "Expiry afternoon gamma blast: Rs 2 to 10 option where the price turns", "buy",
       P=dict(strike="sig", days="exp_only", maxn=1, t0="14:10", t1="15:00", prem=5.0, lo=2.0, hi=10.0, tp=10.0),
       notes="Only on NIFTY's own expiry day, from 2:10 pm, when the premiums have melted. A 5-minute NIFTY candle touches a known support and closes back above it: the call that costs nearest to Rs 5 (Rs 2 to 10) "
             "is bought; the mirror at a resistance buys the put. There is no stop, as taught: the money put in may go to zero. The option is sold as soon as it has gained 10 rupees, else at 15:15. One trade on an "
             "expiry day at most, none if the price comes to no such place.",
       filled="The trader calls the setup location trading, where the price should reverse, and never explains it: here the places are yesterday's high, low and close, 15-minute turning points of the last days, round "
              "hundreds, today's open and first 15 minutes, and the turn is a 5-minute candle that touches one and closes back. Call or put is not said: it follows the turn. The strike bought live is only on the "
              "screen; the premiums named are Rs 2 to 10. No target is taught, only to leave fast once the sudden profit is there, as little time is left: the trader booked about Rs 2,000 on three lots (195 "
              "options), which is 10 rupees an option. A 50% return and Rs 4 that become Rs 100 are named too, as examples: not used. The last entry at 3 pm and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("14:10", "15:00"):
        m = int(H.m[i]); s = P.pin(H, i) or P.color(H, i)
        lv = next((x for x in P.sr(D, m) if s and P.rejection(H, i, x, s)), None)
        K = D.by_premium(s, m, Q["prem"], 0, Q["lo"], Q["hi"]) if lv is not None else None
        if K is not None: out.append(opt_intent(s, m, K, 0, ptgt_pts=Q["tp"], tag=f"turn at {lv:.0f}"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-326-1
def _level(L, tol):
    """how many of the newest turning points in a row lie on one flat line (all within tol points of each other)"""
    n = 1
    while n < len(L) and max(p for _, p in L[:n + 1]) - min(p for _, p in L[:n + 1]) <= tol: n += 1
    return n


def _triangle(H, i, tol, need):
    """the triangle drawn by the turning points known before candle i -> (kind, the price above which it is broken upwards, the one below which it is broken downwards, its key) or
    None. kind 1: a flat top with at least `need` highs on it over rising lows, -1: a flat bottom with at least `need` lows on it under falling highs, 0: both sides close in. The
    sloping side of kinds 1 and -1 counts as broken beyond its last turning point, not at the line that runs into the price"""
    h, l = P.last_swings(H, i - 1, 1, 4), P.last_swings(H, i - 1, -1, 4)
    if len(h) < 2 or len(l) < 2: return None
    t = tol * l[0][1]; line = lambda L: L[0][1] + (L[0][1] - L[1][1]) / (L[0][0] - L[1][0]) * (i - L[0][0]); down, up = h[1][1] - h[0][1] > t, l[0][1] - l[1][1] > t
    nh, nl = _level(h, t), _level(l, t)
    if up and nh >= need: kind, top, bot = 1, max(p for _, p in h[:nh]), l[0][1]
    elif down and nl >= need: kind, top, bot = -1, h[0][1], min(p for _, p in l[:nl])
    elif up and down: kind, top, bot = 0, line(h), line(l)
    else: return None
    return (kind, top, bot, (h[0][0], l[0][0])) if top > bot else None


@strat("R2-326-1", "5-minute triangle break after repeated tests of its flat side", "buy",
       P=dict(strike="itm1", maxn=3, t0="09:20", t1="14:45", tol=.0008, need=2, tp=80.0, tp_small=34.0),
       notes="5-minute NIFTY. A triangle: a flat resistance that has turned the price back at least twice while the lows rise, a flat support that has held at least twice while the highs fall, or both sides closing "
             "in. When a candle closes above the flat top (or the upper line) the call one strike in the money is bought, when it closes below the flat bottom (or the lower line) the put, with a target of 80 NIFTY "
             "points. The trader also takes the break to the other side, beyond the last rising low or falling high, but expects less of it: there the option is sold after a gain of 34 rupees. Stop behind the "
             "breakout candle, 10 to 40 points away; one trade a triangle, up to three a day.",
       filled="The video trades Bank Nifty: played on NIFTY. The target of 150 to 200 Bank Nifty points becomes 80 NIFTY points, the 70 to 80 points on an in-the-money option become 34 rupees (divided by 2.2). The "
              "lines are drawn by hand: here they rest on the last turning points of the 5-minute chart (a high or low beyond the two candles on each side), and a side is flat when its points lie within 0.08% of each "
              "other. The trader counts once, twice, three, four touches up to the break: two turning points are asked for, so that the third touch can be the one that breaks. No stop is given: behind the breakout "
              "candle. That a candle must close outside is ours too, like the hours 9:20 to 14:45 and the exit at 15:15. The larger moves shown on the charts (250 to 300 points) are not used as a target. Three "
              "trades a day come from the remark that the pattern forms one to three times a day, in the money is the trader's own advice.")
def _(D, Q):
    H = P.hist(D, 5); out = []; done = set()
    for i in H.today("09:20", "14:45"):
        x = _triangle(H, i, Q["tol"], Q["need"])
        if x is None or x[3] in done: continue
        kind, top, bot, key = x; c, b = float(H.c[i]), float(H.c[i - 1]); s = 1 if c > top >= b else -1 if c < bot <= b else 0
        if not s: continue
        done.add(key); m = int(H.m[i]); st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); word = {1: "flat top", -1: "flat bottom", 0: "both sides closing in"}[kind]
        if kind == -s: out.append(I(D, s, m, st, ptgt_pts=Q["tp_small"], tag=f"triangle with a {word} breaks the other way"))
        else: out.append(I(D, s, m, st, pts=Q["tp"], tag=f"triangle broken, {word}"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-326-2
@strat("R2-326-2", "Sideways channel: call at the support line, put at the resistance line", "buy",
       P=dict(strike="itm1", maxn=4, t0="09:20", t1="14:45", tol=.0008),
       notes="5-minute NIFTY moves sideways between two level lines: the last two highs lie at one price and the last two lows at another. A candle that touches the lower line and closes back above it buys the call one "
             "strike in the money, with the upper line as target; a candle that touches the upper line and closes back under it buys the put, with the lower line as target. So it goes from line to line as long as "
             "the channel holds, up to four trades a day. Stop behind the touched line, 10 to 40 points away.",
       filled="The video trades Bank Nifty: played on NIFTY. The channel is drawn by hand: here each line lies on the last two turning points of the 5-minute chart when they are within 0.08% of each other, and no "
              "candle has closed outside since. How to enter at the line is not said: a candle must touch it and close back. No stop is given: behind the line. A trade is left out when the other line is nearer than "
              "the stop. The trader goes on all day; four trades is our limit, as are the hours 9:20 to 14:45 and the exit at 15:15. The strike is not named for this method: in the money, as the trader advises in "
              "general.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        h, l = P.last_swings(H, i - 1, 1, 2), P.last_swings(H, i - 1, -1, 2)
        if len(h) < 2 or len(l) < 2: continue
        t = Q["tol"] * l[0][1]; hi, lo = (h[0][1] + h[1][1]) / 2, (l[0][1] + l[1][1]) / 2; a = max(min(h[1][0], l[1][0]), 0)
        if abs(h[0][1] - h[1][1]) > t or abs(l[0][1] - l[1][1]) > t or not hi > lo or np.nanmax(H.c[a:i]) > hi + t / 2 or np.nanmin(H.c[a:i]) < lo - t / 2: continue
        for s, lv, far, end in ((1, lo, min(l[0][1], l[1][1]), hi), (-1, hi, max(h[0][1], h[1][1]), lo)):
            if not P.rejection(H, i, lv, s, t / 4): continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, min(far, H.l[i]) if s > 0 else max(far, H.h[i])); c = float(D.Cf[m])
            if s * (end - c) >= abs(c - st): out.append(I(D, s, m, st, tgt=end, tag="support line of the channel" if s > 0 else "resistance line of the channel")); break
    return out


# ------------------------------------------------------------------------------------------------------ R2-326-3
@strat("R2-326-3", "Sell on rise: put bought after each small bounce of a falling market", "buy",
       P=dict(side="put", maxn=3, t0="09:20", t1="14:45", rr_t=2.0),
       notes="Only for a market that has turned down: on the 5-minute NIFTY chart the last two highs and the last two lows both fall. Every time the price climbs a little from its last low, stays under the last high and "
             "gets nowhere, the trader sells again. Here the ATM put is bought when, after at least two candles up from the low, a red candle closes under the candle before it. Stop above the top of that small rise, "
             "10 to 40 points away, target 2 x the risk. One trade for each rise, up to three a day; no calls.",
       filled="The video trades Bank Nifty: played on NIFTY. The trader only says to sell on every rise, and the captions do not make clear with what: a put is bought. What confirms the falling market is not said: "
              "lower highs and lower lows. The moment of the entry (a red candle that closes under the one before), the stop and the target are not given either. In the example three rises are sold: three trades a "
              "day. The method is made for a falling market, so there is no call side. ATM strike, hours 9:20 to 14:45 and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; done = set()
    for i in H.today("09:20", "14:45"):
        if P.color(H, i) != -1 or not H.c[i] < H.l[i - 1] or P.structure(H, i) != -1: continue
        a, low = P.last_swings(H, i, -1, 1)[0]; before = [x for x in P.last_swings(H, i, 1, 4) if x[0] < a]
        if a in done or not before or i - a < 3: continue
        top = float(np.nanmax(H.h[a + 1:i + 1])); k = a + 1 + int(np.nanargmax(H.h[a + 1:i + 1]))
        if k < a + 2 or not top < before[0][1] or not H.c[i] > low: continue
        m = int(H.m[i]); done.add(a); out.append(I(D, -1, m, P.stop_by(D, -1, m, top), rr=Q["rr_t"], tag="small rise sold"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-327
@strat("R2-327", "15-minute Supertrend 7/1 cross: call above the line, put below it", "buy",
       P=dict(maxn=12, t0="09:29", t1="15:00", tx="15:20", n=7, k=1.0, lim=150.0),
       notes="15-minute NIFTY with Supertrend (period 7, multiplier 1). When a candle closes above the Supertrend line and the candle before it had closed below, the ATM call of this week is bought at the start of the "
             "next candle; a close below the line after one above it buys the ATM put. It is held until a candle closes on the other side of the line again, which also opens the opposite trade, or until 3:20 pm. "
             "Every cross from 9:30 on is traded, one position at a time. A gain or loss of 150 rupees an option also ends a trade, but is seldom reached; there is no nearer stop.",
       filled="The video builds this in an algo tool on Bank Nifty and says NIFTY can be chosen as well: played on NIFTY. The trader leaves the stop to another video and offers two exits: the next cross the other way, "
              "which is used, or a rupee limit of 1,000, 2,000 or 5,000 on one lot. The limit of the example, Rs 5,000 on 15 Bank Nifty options, is 333 rupees an option and about 150 on NIFTY: it is set as the "
              "profit limit, and as the loss limit when the option costs more than that. The put side is only described as the exact opposite. The trader names no limit of trades a day: "
              "none is set in practice. Entries end at 3 pm, as the next 15-minute candle closes at the taught end of 3:15 pm; the exit is shown as 3:20 pm and once spoken as 3:15: 3:20 is used.")
def _(D, Q):
    H = P.hist(D, 15); side = np.sign(H.c - H.ind("st", int(Q["n"]), Q["k"])[0]); out = []
    with np.errstate(invalid="ignore"): back = {s: sig_from(D, 15, side[H.off:] == -s) for s in (1, -1)}
    for i in H.today("09:29", "15:00"):
        s = int(side[i]) if np.isfinite(side[i]) else 0
        if not s or side[i - 1] != -s: continue
        m = int(H.m[i]); o = D.opt(s, D.atm(m), 0); dear = {"pstop_pts": Q["lim"]} if o is not None and o["cf"][m] > Q["lim"] else {}
        out.append(I(D, s, m, sig=back[s], ptgt_pts=Q["lim"], tag="Supertrend crossed upwards" if s > 0 else "Supertrend crossed downwards", **dear))
    return out


# ------------------------------------------------------------------------------------------------------ R2-328-1
@strat("R2-328-1", "5-minute pin bar: hammers at the end of a fall, shooting stars on top", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, wick=2.0, n=12, move=3.0),
       notes="5-minute NIFTY. After a fall, a candle with one long wick, at least twice its body, and little wick on the other side forms at the bottom or at a support (a hammer or an inverted hammer): the ATM call is "
             "bought at its close. After a rise the same candle at the top or at a resistance (a shooting star or a hanging man) buys the ATM put. The candle's colour does not matter, and in a sideways stretch nothing "
             "is done. Stop just beyond the candle, 10 to 40 NIFTY points away, target 2 x the risk, two trades a day at most.",
       filled="The video names no option for these candles: the ATM option is bought. How big the fall or rise before must be is not said: at least three average candles within the last hour, and it must not be over yet. "
              "The bottom is the lowest price of that hour; supports and resistances are yesterday's high, low and close, 15-minute turning points, round hundreds and today's opening range. Sideways is when the six "
              "candles before fit into 2.5 average candles. Buying at the close, the stop and the target are not given; the trader only shows that no later candle closed below the hammer. Hours 9:20 to 14:45, two "
              "trades a day and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); n = int(Q["n"]); out = []
    for i in H.today("09:20", "14:45"):
        if not P.pin(H, i, Q["wick"]) or P.box(H, i) is not None: continue
        m = int(H.m[i]); w = H.atr(i - 1); L = P.sr(D, m)
        for s in (1, -1):                                                     # s -1: the same upside down
            h, l, c = (H.h, H.l, H.c) if s > 0 else (-H.l, -H.h, -H.c); t = i - n + int(np.nanargmax(h[i - n:i])); low = float(np.nanmin(l[t:i]))
            if h[t] - l[i] < Q["move"] * w or l[i] > low + w: continue        # no fall before it, or the fall was over already
            if l[i] <= float(np.nanmin(l[i - n:i])): place = "at the bottom" if s > 0 else "at the top"
            else:
                lv = next((x for x in L if l[i] <= s * x < c[i]), None)
                if lv is None: continue
                place = f"at the {'support' if s > 0 else 'resistance'} {lv:.0f}"
            long_below = P.pin(H, i, Q["wick"]) > 0; word = ("hammer" if long_below else "inverted hammer") if s > 0 else ("hanging man" if long_below else "shooting star")
            out.append(I(D, s, m, P.stop_by(D, s, m, s * l[i]), rr=Q["rr_t"], tag=f"{word} {place}")); break
    return out


# ------------------------------------------------------------------------------------------------------ R2-328-2
@strat("R2-328-2", "Expiry afternoon: hammer on a cheap option's own chart, with the trend", "buy",
       P=dict(strike="sig", days="exp_only", maxn=2, t0="13:30", t1="15:00", prem=10.0, lo=3.0, hi=35.0, wick=2.0, n=6, big=1.5, tp=2.0),
       notes="Hero-zero, only on NIFTY's own expiry day and only from 1:30 to 3 pm. The market must have a direction and trade on big volume: calls only in an up trend, puts only in a down trend, nothing in a sideways "
             "market, where both go to zero. Then the 5-minute charts of the cheap options (Rs 3 to 35) are read: when a hammer or an inverted hammer forms at the bottom of an option's own chart, that option is bought "
             "at the candle's close, the one nearest to Rs 10 if there are several. There is no stop, it becomes a hero or a zero: sold when it has gained twice what it cost, else at 15:15. Two trades a day at most; it "
             "finds one on about every second expiry day.",
       filled="The words expiry day are never said, but one-rupee options that become 300 exist only then. Up trend is read as the last two highs and lows of NIFTY's 15-minute chart both rising, down trend as both "
              "falling, anything else as sideways. Premiums named are Rs 1 and 3, the screenshots start at 10 (twice), 14, 35, 62, 80 and 130: Rs 3 to 35, nearest to 10. Volume should show that big players are in "
              "the market that day: 1.5 x the day's average so far, counted in this week's options near the money, as NIFTY has none. Open interest is only named, not what it should show: left out. No stop and no "
              "exit are given: the premium is the risk and the target twice that risk. The bottom is the lowest price of the last half hour. An option candle is made of one recorded price a minute. The 5 minutes come "
              "from the lesson before; the last entry at 3 pm is ours, as the trader has seen most of these moves at 2:45.")
def _(D, Q):
    H, G, V = P.hist(D, 5), P.hist(D, 15, 6), P.vol_bars(D, 5); n = int(Q["n"]); out = []
    for i in H.today("13:30", "15:00"):
        m = int(H.m[i]); j = i - H.off; s = P.structure(G, P.at(G, m)); best = None
        if not s or not V[j] >= Q["big"] * V[:j].mean(): continue
        for K in D.strikes(m):
            o = D.opt(s, K, 0); c = float(o["cf"][m]) if o is not None else np.nan
            if not Q["lo"] <= c <= Q["hi"]: continue
            C = P.opt_chart(D, s, K, 0, 5, 0); shape = P.pin(C, j, Q["wick"]); b = C.l[j - n:j]
            if not shape or not np.isfinite(b).any() or not C.l[j] <= np.nanmin(b): continue
            if best is None or abs(c - Q["prem"]) < best[0]: best = (abs(c - Q["prem"]), K, "hammer" if shape > 0 else "inverted hammer")
        if best: out.append(opt_intent(s, m, best[1], 0, ptgt_x=Q["tp"], tag=f"{best[2]} on the {'call' if s > 0 else 'put'}'s own chart"))
    return out
