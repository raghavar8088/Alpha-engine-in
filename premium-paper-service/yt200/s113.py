"""Coder 113: R2-353-1, -2 (expiry day near 3 pm: break of the 2:55 candle; call and put bought together at about Rs 4 each), R2-354-1, -2, -3 (2-minute averages of 20
and 50 candles with the Camarilla levels: pullback, break out of the squeeze, failed gap up), R2-355 (1-minute Stochastic cross), R2-356 (reversal candle at the edge of the
SuperTrend channel)."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I, hl, first_break, opt_intent, legs_intent, pivots, sig_from


# ------------------------------------------------------------------------------------------------------ R2-353
def _side_strike(c, s):
    """the first strike at or above NIFTY for the call, at or below it for the put"""
    return int(np.ceil(c / 50 - 1e-9)) * 50 if s > 0 else int(np.floor(c / 50 + 1e-9)) * 50


@strat("R2-353-1", "Expiry day 3 pm: break of the 2:55 candle, sold at double and triple", "buy",
       P=dict(strike="sig", days="exp_only", maxn=1, t0="15:00", t1="15:14", tx="15:25"),
       notes="Only on NIFTY's weekly expiry day. The two options are chosen at 2:30 pm: the call of the first strike at or above NIFTY and the put of the first strike at or below it. The high and low of the "
             "five-minute candle from 2:55 to 3:00 pm are marked. The first 1-minute candle that closes above them buys two lots of the call, the first that closes below them two lots of the put. One lot is "
             "sold when the premium has doubled, the other when it has tripled. There is no stop, the small premium is the risk; what is left is sold at 3:25 pm.",
       filled="No stop is given: a wrong option may go to zero. The move is taken as soon as the 2:55 candle breaks, which is read as a 1-minute close beyond it. 'Sell where the premium has doubled or "
              "tripled' is played as one lot each, since the trader works with two lots. At the money or 50 points away is allowed for the strike; the pair of the example, a 24,000 put and a 24,050 call around "
              "NIFTY, gives the rule. If NIFTY has moved more than 50 points away from the chosen strike by then, the strike next to it is taken. The last entry (3:14 pm) and the selling time (3:25 pm) are ours. "
              "Left out: the levels and the trend line drawn at 2:30, which only served the trader's own early put at 2:40, bought into a false break upwards, and the target read from the option's own chart, "
              "Rs 17 after a purchase at Rs 5, which is about the triple. The rule is meant for Bank Nifty and Sensex expiries too; only NIFTY's options are recorded.")
def _(D, Q):
    hi, lo = hl(D, "14:55", "15:00"); b = first_break(D, hi, lo, "15:00", "15:14"); c0 = D.Cf[T("14:30") - 1]
    if b is None or not np.isfinite(c0): return []
    s, m = b; c = float(D.Cf[m]); K = _side_strike(c0, s); K = K if abs(K - c) <= 50 else _side_strike(c, s); px = P.prem(D, s, K, m)
    return [opt_intent(s, m, K, 0, ptgt_x=1.0, ptgt2=round(3 * px, 2), tag=f"2:55 candle broken {'upwards' if s > 0 else 'downwards'}")] if np.isfinite(px) else []


@strat("R2-353-2", "Expiry day: call and put at about Rs 4 each by 2:55 pm, double and triple", "buy",
       P=dict(days="exp_only", maxn=1, tx="15:25", px=4.0, lo=3.0, hi=6.0),
       notes="Only on NIFTY's weekly expiry day. From 2:40 to 2:55 pm the prices of two options are watched: the call at the money or one strike above, the put at the money or one strike below. In the first minute "
             "in which both cost about Rs 4, two lots of each are bought together. On either side one lot is sold when its price has doubled and one when it has tripled; the side that goes wrong may fall to zero, "
             "so there is no stop. What is left is sold at 3:25 pm. On nervous expiry days options this close to NIFTY stay dearer and there is no trade: it comes at most once a week.",
       filled="'Four rupees each' is read as Rs 3 to 6, since the put of the example stood at Rs 4.50 to 5; if several strikes fit, the pair nearest to Rs 4 is taken. 'Double or triple' is played as one lot each, "
              "as the trader buys two lots of each option. That the break of the 2:55 candle then shows which side will run changes nothing in this purchase; the break is traded on its own in R2-353-1. The target "
              "read from the option's own chart (Rs 17 after Rs 5) is about the triple. No stop and no time for leaving are given: 3:25 pm is ours. Bank Nifty and Sensex expiries are left out, their options are not "
              "recorded.")
def _(D, Q):
    for m in range(T("14:40") - 1, min(T("14:55") - 1, D.upto) + 1):
        if not np.isfinite(D.Cf[m]): continue
        a = D.atm(m); best = None
        for kc in (a, a + 50):
            for kp in (a, a - 50):
                x, y = P.prem(D, 1, kc, m), P.prem(D, -1, kp, m)
                if Q["lo"] <= min(x, y) and max(x, y) <= Q["hi"]:
                    w = abs(x - Q["px"]) + abs(y - Q["px"]); best = (w, kc, kp, x, y) if best is None or w < best[0] else best
        if best is not None:
            _, kc, kp, x, y = best
            return [legs_intent(m, [(1, kc, 1), (-1, kp, 1)] * 2, ltgt_pts=[x, y, 2 * x, 2 * y], tag=f"call at Rs {x:.1f}, put at Rs {y:.1f}")]
    return []


# ------------------------------------------------------------------------------------------------------ R2-354
def _camarilla(D):
    """the Camarilla levels this trader keeps, from yesterday's prices: R3 to R6 and S3 to S6 (R5 = high / low x close, R6 one step of 1.168 further, as the common scripts have them)"""
    v = pivots(D, "camarilla"); r5 = D.PH / D.PL * D.PC; r6 = r5 + 1.168 * (r5 - v["R4"])
    return {"R3": v["R3"], "R4": v["R4"], "R5": r5, "R6": r6, "S3": v["S3"], "S4": v["S4"], "S5": 2 * D.PC - r5, "S6": 2 * D.PC - r6}


def _averages(D):
    """2-minute candles with their simple averages of 20 and 50, and per side the minutes at which a candle has closed back across the 20"""
    H = P.hist(D, 2, 2); a, b = H.ind("sma", 20), H.ind("sma", 50); t = slice(H.off, None)
    with np.errstate(invalid="ignore"): return H, a, b, {s: sig_from(D, 2, s * (H.c[t] - a[t]) < 0) for s in (1, -1)}


def _goal(D, s, m, st, lv):
    """1:2, or the next Camarilla level when that comes first; a level nearer than the risk does not count"""
    c = float(D.Cf[m]); r = abs(c - st); return c + s * min([s * (x - c) for x in lv.values() if s * (x - c) >= r] + [2 * r])


@strat("R2-354-1", "2-minute pullback to the 20 average beyond Camarilla R3 or S3", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", tol=.0004, back=5),
       notes="2-minute NIFTY with the simple averages of 20 and 50 candles and the Camarilla levels of yesterday's prices. NIFTY is above R3, the 20 average is above the 50 and both rise: an uptrend. When NIFTY has "
             "stood clear above the 20 average and comes back to it, the first green candle that closes above it buys the ATM call of this week; it may have closed below the 20 in between as long as the 50 held. "
             "The mirror below S3 buys the ATM put. The stop is just beyond the 20 average, 10 to 40 NIFTY points away, and the option is sold too when a 2-minute candle closes on the wrong side of that average. "
             "The target is 1:2, or the next Camarilla level if NIFTY gets there first. At most three trades a day.",
       filled="'Closer to the 20' is read as within 0.04% of it, about 10 points; 'running in parallel' as both averages being higher than ten minutes before. The trader wants trades with the trend only and shows the "
              "call side; the put is the mirror, taken below S3, since between R3 and S3 they expect a sideways market and leave this trade out. A spot is skipped, as in the video, when a shooting star or an evening star "
              "(for the put their mirror) stands among the last three candles; the hanging man also named there has the shape of a hammer and is not used. A next level closer than the risk is not counted as a target. R5 and R6 (S5, S6) follow the usual formula, high / low x close and one step further, as the video gives none. Left out: the shift of today's levels against yesterday's, which is told as "
              "background, and 1:4, named once for Bank Nifty. The video speaks of NIFTY and Bank Nifty options without a strike: ATM. The hours (9:20 to 14:45, out at 15:15) and three trades a day are ours.")
def _(D, Q):
    H, a, b, ex = _averages(D); lv = _camarilla(D); k = Q["back"]; out = []
    if not np.isfinite(lv["R3"]): return []
    for s in (1, -1):
        edge = lv["R3"] if s > 0 else lv["S3"]; near = H.l if s > 0 else H.h; armed = False
        for i in H.today("09:15", "14:45"):
            if not (np.isfinite(b[i - k]) and np.isfinite(b[i])): continue
            if s * (near[i] - a[i] * (1 + s * Q["tol"])) > 0: armed = True; continue                       # the whole candle clear of the 20
            if s * (H.c[i] - b[i]) < 0: armed = False; continue                                            # the 50 did not hold
            if not armed or not P.pullback(H, i, a, s, Q["tol"]): continue
            if s * (H.c[i] - edge) <= 0 or s * (a[i] - b[i]) <= 0 or min(s * (a[i] - a[i - k]), s * (b[i] - b[i - k])) <= 0: continue
            if any(P.pin(H, j) == -s or P.star(H, j) == -s for j in range(i - 2, i + 1)): continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, a[i]); armed = False
            out.append(I(D, s, m, st, tgt=_goal(D, s, m, st, lv), sig=ex[s], tag=f"back at the 20 average {'above R3' if s > 0 else 'below S3'}"))
    return sorted(out, key=lambda x: x["m"])


@strat("R2-354-2", "2-minute break of the close 20 and 50 averages, Camarilla side", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", near=1.0, body=.6, size=1.0),
       notes="2-minute NIFTY with the simple averages of 20 and 50 candles and the Camarilla levels of yesterday's prices. The two averages have come very close together; then a strong candle closes beyond both of them. "
             "Above them the ATM call of this week is bought, unless NIFTY is below S3; below them the ATM put, if NIFTY is below R3. Between R3 and S3, where the market mostly moves sideways, this is the only trade the "
             "trader takes, on both sides. The stop is just beyond the 20 average, 10 to 40 NIFTY points away, and the option is sold too when a 2-minute candle closes back across that average. The target is 1:2, or the next "
             "Camarilla level if NIFTY gets there first. At most three trades a day.",
       filled="'Very close' is read as no more than one average candle (ATR 14) apart just before the break. A strong or big candle has a body of at least 60% of its height and is at least as tall as the average of the 14 "
              "before it. The pivot rule is the trader's: above R3 is buying, below R3 is selling; that calls are not bought below S3 is its mirror. For the sell below R3 they name S3 as the target: it is used when it comes before "
              "1:2, as everywhere 'one is to two or the next pivot' is read as whichever comes first; a level closer than the risk does not count. The other entry named, the 20 average crossing the 50, comes later in the same "
              "move and is left out, since a strong candle through both is said to be enough. R5 and R6 (S5, S6) follow the usual formula, as the video gives none. Not used: the view that a level gives way at the third or fourth attack. The video speaks of NIFTY and Bank Nifty "
              "options without a strike: ATM. The hours (9:20 to 14:45, out at 15:15) and three trades a day are ours.")
def _(D, Q):
    H, a, b, ex = _averages(D); lv = _camarilla(D); atr = H.ind("atr", 14); out = []
    if not np.isfinite(lv["R3"]): return []
    for i in H.today("09:20", "14:45"):
        if not (np.isfinite(b[i - 1]) and abs(a[i - 1] - b[i - 1]) <= Q["near"] * atr[i - 1]): continue
        s = P.strong(H, i, Q["body"], Q["size"])
        if not s: continue
        f = max if s > 0 else min
        if s * (H.c[i] - f(a[i], b[i])) <= 0 or s * (H.c[i - 1] - f(a[i - 1], b[i - 1])) > 0: continue
        if s * (H.c[i] - (lv["S3"] if s > 0 else lv["R3"])) <= 0: continue
        m = int(H.m[i]); st = P.stop_by(D, s, m, a[i])
        out.append(I(D, s, m, st, tgt=_goal(D, s, m, st, lv), sig=ex[s], tag=f"closed {'above' if s > 0 else 'below'} both averages"))
    return out


@strat("R2-354-3", "Big gap up fails: put as the 2-minute averages close in", "buy",
       P=dict(maxn=1, t0="09:30", t1="14:45", side="put", gap=.3, quiet=10, body=.5, size=.8, look=5, back=5),
       notes="A day that opens with a big gap up, above the Camarilla level R4. The breakout fails: NIFTY makes no new high for 20 minutes and falls back below its opening price. On 2-minute candles the averages of 20 and 50 come "
             "closer together, two red candles of a decent size have closed, and the second one ends below the 20 average: the ATM put of this week is bought. The stop is just above the 20 average, 10 to 40 NIFTY points away. "
             "Half is sold at the next Camarilla level below, the rest stays as long as the 2-minute candles close below the 20 average. One trade a day, and only on days with such a gap: it is a rare trade.",
       filled="How big the gap is, is only told as 'way too high': the day must open above R4 and at least 0.3% (about 75 points) higher. 'Failed breakout', 'closer' and 'decent size' are left to the eye: here no new high of the day "
              "for ten candles and a price below the open; an average distance smaller than ten minutes before; two red candles within the last five with a body of half their height and at least 0.8 of an average candle. "
              "No stop is named for this trade: the rule of the whole video, beyond the 20 average, is used. The first target in the example is R5 (worked out by the usual formula, high / low x close); here it is the next level at least the risk away, and half is sold there, because the trader "
              "goes on below it along the 20 average. The mirror after a gap down is not mentioned and not played, as this setup has a direction of its own. The day shown is one of Bank Nifty: played on NIFTY, no number had to be scaled. No strike is named: ATM. Hours: 9:30 to 14:45, out at 15:15.")
def _(D, Q):
    lv = _camarilla(D)
    if not (np.isfinite(lv["R4"]) and D.open > lv["R4"] and D.gap >= Q["gap"]): return []
    H, a, b, ex = _averages(D); q = H.off; k = Q["back"]
    big = lambda i: P.color(H, i) < 0 and P.body(H, i) >= Q["body"] * P.rng(H, i) and P.rng(H, i) >= Q["size"] * H.atr(i - 1)
    for i in H.today("09:30", "14:45"):
        if i - q < Q["quiet"] or not np.isfinite(b[i - k]) or not (H.c[i] < min(a[i], D.open) and big(i)): continue
        if i - (q + int(np.nanargmax(H.h[q:i + 1]))) < Q["quiet"] or abs(a[i] - b[i]) >= abs(a[i - k] - b[i - k]): continue
        if not any(big(j) for j in range(max(i - Q["look"] + 1, q), i)): continue
        m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, -1, m, a[i]); goal = [x for x in lv.values() if c - x >= st - c]
        return [I(D, -1, m, st, tgt=max(goal) if goal else c - 2 * (st - c), itgt2=None, sig=ex[-1], tag="gap up has failed")]
    return []


# ------------------------------------------------------------------------------------------------------ R2-355
def _step_stop(D, Q, pos, m):
    """the 20% stop goes up by 10% of the price paid each time the option has gained another 10%"""
    px, now = float(pos.legs[0]["in"]), pos.price(0, m)
    if not now == now: return None
    best = pos.x["best"] = max(float(pos.x.get("best", px)), float(now)); k = int((best / px - 1) / Q["step"] + 1e-9)
    return "trailing stop" if k > 0 and now <= px * (1 - Q["sl"] + Q["step"] * k) else None


@strat("R2-355", "1-minute Stochastic cross near 20 or 80, stop 20%, target 30%, trail 10%", "buy", manage=_step_stop,
       P=dict(maxn=3, t0="09:20", t1="14:45", zone=25.0, sl=.20, tp=.30, step=.10),
       notes="1-minute NIFTY with the Stochastic at its default settings (14, 3, 3). When the fast line crosses above the slow one while both are near the 20 line, the market is oversold and the ATM call of this week is bought; when it "
             "crosses below while both are near the 80 line, the ATM put is bought. The stop is 20% of the premium, the target 30%, and the stop is pulled up in steps of 10%. The option is also sold as soon as the two lines cross "
             "back the other way, which mostly happens within minutes. At most three trades a day.",
       filled="The video trades Bank Nifty: played on NIFTY; stop, target and trailing are percentages of the premium, so nothing had to be scaled. The captions are garbled where the rule is typed in: the target reads '350' once and '30' in "
              "the summary, 30% is used. 'Near' the lines is read as both at 25 or lower, 75 or higher; the trader explains this zone, but in the tested version only the cross itself can be read, so that one may have "
              "traded far more often. The test shown buys calls only; the sell signal at the top line, explained on the chart, buys the put here. How the 10% trails is not explained: each time the option has gained "
              "another 10%, the stop goes up by 10% of the price paid. The test runs on two calls, at the money and one strike above: only the first is bought. The hours (9:20 to 14:45, out at 15:15) and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); k, d = H.ind("stoch", 14, 3, 3); t = slice(H.off, None); x, y = k[t], d[t]; out = []
    with np.errstate(invalid="ignore"): turn = {s: np.concatenate([[False], (s * (x[1:] - y[1:]) < 0) & (s * (x[:-1] - y[:-1]) >= 0)]) for s in (1, -1)}
    ex = {s: sig_from(D, 1, turn[s]) for s in (1, -1)}
    for i in H.today("09:20", "14:45"):
        s = P.cross(k, d, i)
        if (s > 0 and max(k[i], d[i]) <= Q["zone"]) or (s < 0 and min(k[i], d[i]) >= 100 - Q["zone"]):
            out.append(I(D, s, int(H.m[i]), pstop_x=Q["sl"], ptgt_x=Q["tp"], sig=ex[s], tag=f"Stochastic turns {'up near 20' if s > 0 else 'down near 80'}"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-356
def _channel(H, n, mult):
    """LuxAlgo's free SuperTrend Channels on these candles -> (upper line, lower line): in an uptrend the highest close since it began and the Supertrend line below it, in a
    downtrend the Supertrend line above and the lowest close"""
    key = ("stch", n, mult)
    if key not in H._c:
        N = len(H.c); U, L = np.full(N, np.nan), np.full(N, np.nan); up = lo = top = bot = pc = None; d = 1
        for i, (x, y, w) in enumerate(zip(H.c.tolist(), ((H.h + H.l) / 2).tolist(), (mult * H.ind("atr", n)).tolist())):
            if not (x == x and w == w): continue
            if pc is None: up, lo, top, bot = y + w, y - w, x, x
            else:
                up = min(y + w, up) if pc < up else y + w; lo = max(y - w, lo) if pc > lo else y - w; e = 1 if x > up else -1 if x < lo else d
                if e != d: top, bot = max(top, x), min(bot, x)
                elif e > 0: top, bot = max(top, x), max(bot, lo)
                else: top, bot = min(top, up), min(bot, x)
                d = e
            pc = x; U[i], L[i] = top, bot
        H._c[key] = U, L
    return H._c[key]


def _spinning(H, i):
    """a spinning top or indecision candle: a small body in the middle, wicks of about the same length on both sides"""
    r = P.rng(H, i); u, w = H.h[i] - max(H.o[i], H.c[i]), min(H.o[i], H.c[i]) - H.l[i]
    return r > 0 and P.body(H, i) <= r / 3 and min(u, w) >= .25 * r and max(u, w) <= 2 * min(u, w)


@strat("R2-356", "1-minute reversal candle at the edge of the SuperTrend channel, 1:2 and 1:3", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", n=18, mult=5.0, edge=.1, least=9.0, r1=2.0, r2=3.0),
       notes="1-minute NIFTY with the free indicator SuperTrend Channels set to 18 and 5. When NIFTY is at the very top of the channel and a shooting star, a spinning top (small body in the middle, two equal wicks) or a bearish engulfing "
             "candle forms there, green or red, two lots of the ATM put of this week are bought at once. The stop is that candle's high, at least 9 NIFTY points away. One lot is sold at 1:2, or at the channel's middle line if NIFTY gets there first; the other runs "
             "to 1:3 and is sold at the entry price if the market turns back. A hammer, spinning top or bullish engulfing candle at the bottom of the channel buys the call. At most three trades a day.",
       filled="The video trades Bank Nifty: played on NIFTY. The trader's worked example is a stop of 20 Bank Nifty points with 40 and 60 as targets, which is 9, 18 and 27 points of NIFTY: 9 is the nearest stop used here (12 Bank Nifty points are shown once, but with one price a minute a nearer stop cannot be followed), 40 the farthest. Only the put at the top is taught; the call at the bottom "
              "is the mirror, as the channel has the same two edges. 'At the top, not in the middle or a little above it': the candle's high must come within a tenth of the channel's height of the upper line or pass it. The indicator is "
              "rebuilt from what is known of its open script (in a rise the highest close on top and the Supertrend line below, in a fall the Supertrend line on top and the lowest close below); it was not "
              "compared with the original chart. A middle line closer than the risk is not counted as a target. 'If the market goes against you, book that too' is read as: once the first lot is sold, the second goes when NIFTY is back at "
              "the entry. The trader prefers an option at or in the money: ATM. The hours (9:20 to 14:45, out at 15:15) and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 1, 3); U, L = _channel(H, Q["n"], Q["mult"]); out = []
    for i in H.today("09:20", "14:45"):
        u, w = U[i - 1], L[i - 1]
        if not (np.isfinite(u) and u > w): continue
        z = Q["edge"] * (u - w); spin = None
        for s in (1, -1):
            if not (H.l[i] <= w + z if s > 0 else H.h[i] >= u - z): continue
            if spin is None: spin = _spinning(H, i)
            if not (spin or P.pin(H, i) == s or P.engulf(H, i) == s): continue
            m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i], Q["least"]); r = abs(c - st); mid = s * ((U[i] + L[i]) / 2 - c)
            first = min(mid, Q["r1"] * r) if mid >= r else Q["r1"] * r
            out.append(I(D, s, m, st, pts=first, itgt2=c + s * Q["r2"] * r, ibe=first / r, tag=f"{'spinning top' if spin else 'reversal candle'} at the channel's {'bottom' if s > 0 else 'top'}")); break
    return out
