"""Coder 78: R1-120-1 and -2 (big candle through the day's high or low, EMA pullback), R1-123 (breakout bought with a hedge), R1-128 (structure and fractal trail),
R1-139-2 (1-minute trend line), R1-141-2 (fake breakout), R1-143 (the option's own volume profile), R1-151-2 (Trend Craft), R1-153 (a level that does not hold)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, opt_intent, legs_intent, sig_from, by_delta, opt_delta, opt_bars, vol_profile


def _next(D, s, m, c, r, L=None):
    """the next level on side s at least r away from c; twice r where there is none"""
    z = P.around(P.sr(D, m) if L is None else L, c, r)[0 if s > 0 else 1]; return float(z if z == z else c + s * 2 * r)


# ------------------------------------------------------------------------------------------------------ R1-120-1
def _bank_agrees(D, m, s, tf=5):
    """Bank Nifty's own candle that ends at minute m goes the same way (no data: not confirmed)"""
    if D.bn is None: return False
    B = D.bn.bars(tf); j = B.at(m); return j >= 0 and bool(s * (B.c[j] - B.o[j]) > 0)


def _idle(D, Q, pos, m):
    """sold when the premium has not risen by the end of the next 5-minute candle"""
    return "the premium does not move" if m == pos.m0 + Q["idle"] and pos.price(0, m) <= pos.legs[0]["in"] else None


@strat("R1-120-1", "Big 5-minute candle through the day's high or low, Bank Nifty agreeing", "buy",
       P=dict(strike="itm1", maxn=3, t0="09:20", t1="14:45", old=3, back=6, idle=5), manage=_idle,
       notes="The day's high and low so far are marked on 5-minute NIFTY. When a big candle closes above the high and Bank Nifty's candle of the same five minutes is green too, the call one strike "
             "in the money is bought at that close (no trade on a doji, on a candle with long wicks or without Bank Nifty); so too when a big candle made the high, one to five candles pull back a "
             "little and a full candle then closes above it. The mirror at the day's low buys the put; up to three trades a day. The stop lies just beyond the signal candle, the target is the "
             "next marked level. It is sold early when the premium has not risen after five minutes, when a candle closes back inside, or when one with a long wick against the trade shows a rejection.",
       filled="No stop is given for this entry: just beyond the signal candle, 10 to 40 NIFTY points. Big: a body of at least 60% of the candle and at least the average size of the 14 before. "
              "The day's high or low must be at least three candles old, or made by a big candle, to count as marked. The target level was drawn by hand: the next one of yesterday's high, low and "
              "close, 15-minute turning points, today's first 15 minutes and round hundreds at least one risk away. Bank Nifty's 'support' is read as a candle in the same direction; the levels on its own chart, "
              "and the look at the premium's chart, have no rule and are left out. 'In the money' is one strike, this week's. The trader stopped at about 11:00 that day because big news was "
              "ahead; no end is taught: signals until 14:45. One lot instead of 3 to 4 (1 when late).")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; out = []; pins = np.array([P.pin(H, q) for q in range(a, a + H.n)])
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            x = H.h[a:i] if s > 0 else -H.l[a:i]
            if not np.isfinite(x).any(): continue
            j = a + int(np.nanargmax(x)); top = float(H.h[j] if s > 0 else H.l[j]); m = int(H.m[i])      # the day's high before this candle, made by candle j
            if not s * (H.c[i] - top) > 0: continue
            if i - j >= Q["old"] and P.strong(H, i) == s: tag = "big candle through the day's "
            elif 2 <= i - j <= Q["back"] and P.strong(H, j) == s and P.strong(H, i, .6, 0) == s and (s * (H.c[j + 1:i] - (H.l[j] if s > 0 else H.h[j])) > 0).all(): tag = "small pullback, then through the day's "
            else: continue
            if not _bank_agrees(D, m, s): continue
            c = float(D.Cf[m]); st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i])
            with np.errstate(invalid="ignore"): ex = sig_from(D, 5, (s * (H.c[a:] - top) < 0) | (pins == -s))
            out.append(I(D, s, m, st, tgt=_next(D, s, m, c, abs(c - st)), sig=ex, tag=tag + ("high" if s > 0 else "low")))
    return out


# ------------------------------------------------------------------------------------------------------ R1-120-2
def _step_up(D, Q, pos, m):
    """once the trade is `ahead` points in front, the stop follows behind every 1-minute candle that closes at a new best price"""
    s, x = pos.s, pos.x; lo, hi, c = (D.L[m], D.H[m], D.C[m]) if s > 0 else (-D.H[m], -D.L[m], -D.C[m]); ref = s * pos.ref
    if not np.isfinite(c): return None
    if "st" in x and lo <= x["st"]: return "stop raised under the last candle"
    if c > x.get("top", ref):
        x["top"] = float(c)
        if hi - ref >= Q["ahead"]: x["st"] = float(max(lo, x.get("st", lo)))
    return None


@strat("R1-120-2", "Big 1-minute candle, small pullback to the EMA, green rejection candle", "buy", manage=_step_up,
       P=dict(strike="itm1", maxn=3, t0="09:20", t1="14:45", big=1.5, back=12, tol=.0001, ahead=10.0),
       notes="On 1-minute NIFTY a big candle shows who is in charge; then a small pullback to the 20 EMA is waited for, and nothing is bought while the price runs. The first candle that touches the "
             "EMA and closes green above it buys the call one strike in the money; if it closes red there is no trade. The mirror (a big red candle, a small rise to the EMA, a red candle) buys the put; "
             "up to three trades a day. The stop is that candle's low, the target the next marked level. It is sold before the stop when a big red candle or a red one with a long upper wick forms, and "
             "once the trade is ahead the stop follows under the last candle.",
       filled="The EMA's length is only seen on the screen: 20. The chart is not stated, 5 minutes and 1 minute are both spoken of: 1 minute, as for a scalp. Big: a body of at least 60% and 1.5 "
              "times the average candle, at most 12 minutes back; the pullback may not close beyond its far end. The stop is the signal candle's own low, 10 to 40 NIFTY points away (the "
              "trade shown risked 7 to 8 points of premium). The target was a level on the screen: the next one of yesterday's high, low and close, 15-minute turning points, today's first 15 minutes and round "
              "hundreds at least one risk away. The stop starts to follow at 10 points of gain, which is ours. The put side was told after the trade and is played as the mirror. Bank Nifty is not asked: the trader "
              "bought although it was falling. Adding a lot on a good candle is left out. Hours (9:20 to 14:45) and three trades a day are ours; the trader stopped at 11:00 that day because of news ahead.")
def _(D, Q):
    H = P.hist(D, 1, 2); e = H.ind("ema", 20); a = H.off; out = []; n = H.n
    bad = np.array([-P.strong(H, q, .6, Q["big"]) or -P.pin(H, q) * (P.color(H, q) == P.pin(H, q)) for q in range(a, a + n)])      # the side a bad candle hurts: big or rejecting, against it
    big = {s: [q for q in range(a, a + n) if P.strong(H, q, .6, Q["big"]) == s] for s in (1, -1)}
    for i in H.today("09:20", "14:45"):
        s = P.color(H, i)
        if not s or not P.pullback(H, i, e, s, Q["tol"]): continue
        b = [q for q in big[s] if i - Q["back"] <= q <= i - 2]
        if not b: continue
        b = b[-1]; far = float(H.l[b] if s > 0 else H.h[b])
        if not s * (H.c[b] - e[b]) > 0 or not (s * (H.c[b + 1:i + 1] - far) > 0).all(): continue             # the pullback went through the whole candle
        m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i])
        out.append(I(D, s, m, st, tgt=_next(D, s, m, c, abs(c - st)), sig=bad == s, tag="back at the EMA after a big candle"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-123
@strat("R1-123", "Breakout bought in the money, hedged with a cheap opposite option", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", n=6, back=30, main=.75, hedge=.25, lose=30.0, win=50.0),
       notes="Two options are bought together when NIFTY breaks out while volatility rises. A 5-minute candle must close above a resistance under which NIFTY has stood for half an hour, and "
             "above everything it traded in that half hour; India VIX must be higher than 30 minutes before. Then a call with a delta of 0.70 to 0.80 is bought and, as a hedge, a put with a "
             "delta of 0.20 to 0.30. A break below a support buys the put in the money and hedges it with the cheap call. Both are sold together when the pair has lost 30 points of "
             "premium or gained 50, else at 3:15 pm; one trade a day at most, and none inside a range.",
       filled="No stop or exit is taught, only what the hedge does: 100 NIFTY points in favour make about 50 points of premium, 100 against cost about 30, which the trader calls almost 1:2. "
              "These two numbers are used as target and stop of the pair. The resistance is drawn by hand: yesterday's high, low and close, 15-minute turning points, today's first 15 minutes and round hundreds. 'Rising IV' is India VIX. In "
              "the first half hour yesterday's last candles count for the range and the day's first value for the VIX. "
              "A gap over the level is no breakout here: the candle must open on its near side. Chart (5 minutes), this week's expiry and the hours are ours; one trade a day because the trader says it is not "
              "for every day. Deltas are worked out from each option's own price, and the strikes nearest to 0.75 and 0.25 are taken. Left out: the other version, a NIFTY future hedged with a put, and the "
              "credit spread for sideways markets, which is only announced.")
def _(D, Q):
    H = P.hist(D, 5); n = Q["n"]
    for i in H.today("09:20", "14:45"):
        s = P.color(H, i); w = slice(i - n, i)
        if not s or i < n or not s * (H.c[i] - (np.nanmax(H.h[w]) if s > 0 else np.nanmin(H.l[w]))) > 0: continue       # still inside the last half hour's range
        m = int(H.m[i]); L = [x for x in P.sr(D, m) if s * (H.c[i] - x) > 0 >= s * (H.o[i] - x) and (s * (H.c[w] - x) <= 0).all()]
        if not L or not D.vix[m] > D.vix[max(m - Q["back"], 0)]: continue
        a, b = by_delta(D, s, m, Q["main"], 0, False), by_delta(D, -s, m, Q["hedge"], 0)
        if a is None or b is None: continue
        return [legs_intent(m, [(s, a, 1), (-s, b, 1)], dir=s, ref=float(D.Cf[m]), cstop_pts=Q["lose"], ctgt_pts=Q["win"], tag=f"breakout over {max(L):.0f}, hedged" if s > 0 else f"breakdown under {min(L):.0f}, hedged")]
    return []


# ------------------------------------------------------------------------------------------------------ R1-128
def _fractals(D, Q, pos, m):
    """the stop moves up under each fractal low made after the entry and, once the trade is ahead by its risk, under a big candle that closes at a new best price"""
    s, x = pos.s, pos.x
    if "st" in x and (D.L[m] <= x["st"] if s > 0 else D.H[m] >= x["st"]): return "stop moved behind the last fractal"
    if m % 5 < 4: return None
    H = P.hist(D, 5); a, i = P.at(H, pos.m0), P.at(H, m); far = H.l if s > 0 else H.h; risk = abs(pos.ref - P.stop_by(D, s, pos.m0, far[a]))
    L = [p for q, p in P.last_swings(H, i, -s, 3, 2) if q > a]
    if i > a and P.strong(H, i) == s and s * (H.c[i] - pos.ref) >= risk and (s * (H.c[i] - H.c[a:i]) > 0).all(): L.append(far[i])
    if L: st = max(s * p for p in L) - 1.0; x["st"] = float(s * max(st, s * x.get("st", s * st)))
    return None


@strat("R1-128", "Second push of a strong gap morning, stop trailed under each fractal", "buy", P=dict(maxn=2, t0="09:20", t1="14:45", close=1 / 3), manage=_fractals,
       notes="The first 5-minute candle gives the day's direction: NIFTY opens above yesterday's close and that candle is green with a strong close; nothing is bought on it. Then a pullback is waited "
             "for, and the first green candle that closes above the day's high completes the structure: the at-the-money call is bought at its close, with the stop at that candle's low. There is no "
             "entry while yesterday's high or an older turning point still lies ahead at less than the risk. There is no fixed target: the stop moves up under each new fractal low and, once "
             "the trade is ahead by its risk, under a big candle that closes at a new best price. A gap down with a red first candle that closes near its low is the mirror and buys the put; most days have no such morning.",
       filled="The full setup is not explained, only this trade is shown, so what completes a 'structure' is our reading of it: pullback, then a close above the high before it. The chart is not named: 5 minutes. "
              "A strong close: in the outer third of the candle. The put side is not stated: the mirror. Old resistances are yesterday's high, low and close and the 15-minute turning points of "
              "the last four days. The candle's low as a stop is kept between 10 and 40 NIFTY points away (8 points of premium in the trade shown). A target of one risk is spoken of first, but the trader "
              "let the trade run because the space above was open; so is it here. A fractal is a low with two higher lows on each side. The day is dropped once a candle closes beyond the other end of the first "
              "one. Two trades a day and the hours are ours. Left out: the two other kinds of entry, which are only mentioned.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; out = []
    s = 1 if D.open > D.PC else -1
    if not H.n or P.color(H, a) != s or not abs(H.c[a] - (H.h[a] if s > 0 else H.l[a])) <= Q["close"] * P.rng(H, a): return out      # a strong close in the gap's direction
    hi, lo = (H.h, H.l) if s > 0 else (-H.l, -H.h); top, low, back = hi[a], lo[a], False
    for i in H.today("09:20", "14:45"):
        c = s * H.c[i]
        if c < low: break                                                       # the other end of the first candle is lost
        if back and P.color(H, i) == s and c > top:
            m = int(H.m[i]); st = P.stop_by(D, s, m, s * lo[i]); px = float(D.Cf[m]); wall = P.around(P.sr(D, m, rounds=False, own=False), px)[0 if s > 0 else 1]
            if not s * (wall - px) < abs(px - st): out.append(I(D, s, m, st, tag="pullback done, new high" if s > 0 else "pullback done, new low")); back = False      # else wait until it is crossed
        elif i > a and (P.color(H, i) == -s or lo[i] < lo[i - 1]): back = True
        top = max(top, hi[i])
    return out


# ------------------------------------------------------------------------------------------------------ R1-139-2
def _turns(x, k):
    """turning points of a row of lows (or of highs with a minus sign): below the k before and not above the k after, so known k candles later -> indices"""
    w = np.lib.stride_tricks.sliding_window_view(x, 2 * k + 1); z = x[k:-k]
    with np.errstate(invalid="ignore"): return np.flatnonzero((z < w[:, :k].min(1)) & (z <= w[:, k + 1:].min(1))) + k


@strat("R1-139-2", "1-minute trend line, big candle off the support, scalp in the money", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", k=3, big=1.5, tol=.0001, most=10.0, rr_t=2.0, least=10.0),
       notes="On 1-minute NIFTY a rising support line is drawn through the day's last two turning lows. When the price comes back to this line and a big green candle forms there, the call one strike in "
             "the money is bought at that candle's close. The stop is the low of the option's own candle of that minute, and if that is more than 10 rupees away the trade is left. The target is twice "
             "the risk and at least 10 rupees. The mirror at a falling line of highs buys the put; up to three trades a day.",
       filled="How the line is drawn is not said, only 'dot to dot': through the last two confirmed lows of the day (three candles on each side), rising, because the trader never goes against the trend, "
              "and not yet closed through. 'Comes to support': the big candle or the one before it reaches the line within 0.01%. Big ('mother candle'): a body of at least 60% and 1.5 times the average "
              "candle. The put side is not stated: the mirror. No target is given for this entry; the same lesson's general one is used (1:2, 10 to 15 points). The largest stop is not a number in the "
              "video: 10 rupees. Hours and three trades a day are ours. Left out: jumping on after two or three running candles, which the trader calls riskier. An option's candle is made of one recorded "
              "price a minute here, so its low, and with it the stop, is often only a few rupees away.")
def _(D, Q):
    H = P.hist(D, 1, 2); f = H.off; k = Q["k"]; out = []
    X = {s: (H.l[f:] if s > 0 else -H.h[f:], s * H.c[f:]) for s in (1, -1)}; W = {s: _turns(X[s][0], k) for s in (1, -1)}
    for i in H.today("09:20", "14:45"):
        s = P.strong(H, i, .6, Q["big"])
        if not s: continue
        lo, c = X[s]; j = i - f; w = W[s]; n = int(np.searchsorted(w, j - 1 - k, side="right"))       # turning points known before the big candle
        if n < 2: continue
        a, b = int(w[n - 2]), int(w[n - 1]); g = (lo[b] - lo[a]) / (b - a); line = lo[a] + g * np.arange(j + 1 - a)
        if not g > 0 or not (c[a:j + 1] > line).all() or not (lo[j - 1:j + 1] - line[-2:]).min() <= Q["tol"] * H.c[i]: continue
        m = int(H.m[i]); K = D.atm(m) - s * 50; o = D.opt(s, K, 0)
        if o is None: continue
        p, low = float(o["c"][m]), float(o["l"][m]); r = p - low
        if 0 < r <= Q["most"]: out.append(opt_intent(s, m, K, 0, stop=low, tgt=p + max(Q["rr_t"] * r, Q["least"]), tag="big candle off the trend line"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-141-2
@strat("R1-141-2", "Fake breakout of a sideways zone after a strong move, trade the reversal", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", n=6, wide=2.5, lead=12, life=30, back=10),
       notes="After an impulsive move NIFTY goes sideways, and the first way out of that zone is mostly a fake one. The zone is six 5-minute candles in a narrow range after a rise at least as tall as "
             "the zone. When the price then trades above it and within ten minutes a 1-minute candle closes back inside, the at-the-money put is bought. The stop is just beyond the high of the fake "
             "breakout; half is sold at the middle of the day's first 5-minute candle, the rest at the day's low. The mirror after a fall (a fake break below the zone) buys the call and aims at "
             "the same middle and the day's high.",
       filled="How the zone is drawn, what triggers the entry and the chart are not said: the narrow range is at most 2.5 times the average candle, the move before it is looked for in the hour before, a "
              "zone counts for 30 minutes and once, and a price that stays outside for more than ten minutes is a real breakout: no trade. The stop at the swing is about 15 points in the example; here "
              "10 to 40 points, by the swing. The target is 'at least the 50% level or the day's low': if one of the two is behind the price or nearer than the risk, only the other one is used, "
              "and with none left there is no trade. The '50%' is the middle of the first 5-minute candle, as in the rest of the video. The call side is not spelled out: the mirror. Strike (at the "
              "money), hours and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); a, n = H.off, Q["n"]; out = []; free = -1; mid = (H.h[a] + H.l[a]) / 2 if H.n else np.nan
    for i in H.today("09:45", "14:40"):
        b = i - n + 1; e = int(H.m[i])                                          # the zone would be candles b .. i, known at minute e
        if b <= a or H.t0[b] <= free: continue
        z = P.box(H, i + 1, n, Q["wide"])
        if z is None: continue
        hi, lo = z; w = slice(max(b - Q["lead"], a), b); up, dn = lo - np.nanmin(H.l[w]), np.nanmax(H.h[w]) - hi
        if not max(up, dn) >= hi - lo: continue
        s0 = 1 if up >= dn else -1; edge, floor = (hi, lo) if s0 > 0 else (-lo, -hi); t = ext = None; free = e + Q["life"]
        for m in range(e + 1, min(e + Q["life"], T("14:45")) + 1):
            c = s0 * D.C[m]; h = D.H[m] if s0 > 0 else -D.L[m]
            if t is None and h > edge: t = m
            if t is not None: ext = h if ext is None else max(ext, h)
            if c < floor or (t is not None and m - t >= Q["back"] and c >= edge): free = m; break          # out on the other side, or a real breakout
            if t is None or not c < edge: continue
            s = -s0; px = float(D.Cf[m]); st = P.stop_by(D, s, m, s0 * ext); far = np.nanmin(D.L[:m + 1]) if s < 0 else np.nanmax(D.H[:m + 1]); free = m
            g = [float(x) for x in (mid, far) if s * (x - px) >= abs(px - st)]
            if g: out.append(I(D, s, m, st, tgt=g[0], tag="fake breakout up" if s < 0 else "fake breakout down", **({"itgt2": g[1]} if len(g) > 1 and s * (g[1] - g[0]) > 1 else {})))
            break
    return out


# ------------------------------------------------------------------------------------------------------ R1-143
def _profile(D, s, K):
    """the contract's volume profile of yesterday, between that day's high and low -> (point of control, top, bottom of the value area) or None"""
    k = ("c78vp", s, K)
    if k not in D._oc:
        p = D.opt_prev(s, K, 0, 1); r = None
        if p is not None and np.isfinite(p["h"]).any():
            a, b = sorted((int(np.nanargmax(p["h"])), int(np.nanargmin(p["l"])))); r = vol_profile(p, *((a, b + 1) if b - a >= 30 else (0, 375)))
        D._oc[k] = r
    return D._oc[k]


@strat("R1-143", "Yesterday's volume profile on the option's own chart, bought at its levels", "buy",
       P=dict(strike="sig", maxn=2, t0="09:19", t1="14:45", near=.02, least=5.0, most=20.0, rr_t=2.0, dmin=.45, dmax=.75),
       notes="The option's own 5-minute chart is traded. A volume profile of yesterday, drawn between that day's high and low, gives the premium with the most volume (the point of control) and the "
             "top and bottom of the area that holds 70% of it. An option that has closed above its point of control and comes back to it is bought when a green candle closes above it again; one "
             "that opened below it is bought when it falls to the bottom of the area and a green candle holds there. The stop is the bottom of the area (or just under that candle), the target twice "
             "the risk, or the point of control for the second entry; once a candle closes below the area the contract is finished for the day. The strike is the round hundred "
             "next to the day's low or high so far, whichever has a delta of about 0.5 to 0.7.",
       filled="No trigger, stop or target is taught; a setup on the index is promised for a second video. The entries follow the charts shown: close above the level, exact retest; and an option that "
              "opened under it, bought near the bottom of the area (at 98). The trader says to trade only at the point of control, yet bought there: both are played, nothing above the top of the "
              "area. The stop comes from their word that the price is finished below it, kept between 5 and 20 rupees; twice the risk is ours. At a level: within 2% of it. The chart shown has 15-minute "
              "candles, 5 minutes is called very good: 5. If yesterday's high and low are under 30 minutes apart, the whole day is used. Deltas come from the option's own price; 0.45 to 0.75 is taken because "
              "0.46 and 0.7 are accepted in the video, and if both strikes fit, the first signal counts. Volume is that of the recorded minutes. The entry "
              "at the bottom is rare: an option seldom opens between the two levels and then holds the lower one. Two trades a day and the hours are ours: from the close of the first candle (9:20) to 14:45.")
def _(D, Q):
    end = 374 if D.cut is None else min(D.cut, 374); hi, lo = np.fmax.accumulate(D.H[:end + 1]), np.fmin.accumulate(D.L[:end + 1]); out = []
    if not (len(hi) and np.isfinite(hi[-1])): return out
    rnd = lambda x: int(np.floor(x / 100 + .5)) * 100
    for s in (1, -1):
        for K in range(rnd(lo[-1]), rnd(hi[-1]) + 1, 100):
            z, o = _profile(D, s, K), D.opt(s, K, 0)
            if z is None or o is None: continue
            poc, _, val = z; b = opt_bars(o, 5); op, l, c = b["o"], b["l"], b["c"]; start = above = None
            for j in range(b["n"]):
                m = int(b["e"][j])
                if m > end or m > T("14:45"): break
                if not np.isfinite(c[j]): continue
                if start is None: start = float(op[j]); above = bool(start > poc)
                if min(start, c[j]) < val: break                                 # below the area: finished for the day
                up = c[j] > op[j]; a = above and up and c[j] > poc and l[j] <= poc * (1 + Q["near"]); v = start < poc and up and above is False and l[j] <= val * (1 + Q["near"])
                above = True if c[j] > poc else None if above else above         # None: it has been above and is back under
                if not (v or (a and m >= T("09:20"))): continue                  # the first candle has no close above before it
                if K not in (rnd(lo[m]), rnd(hi[m])) or not Q["dmin"] <= abs(opt_delta(D, s, K, m)) <= Q["dmax"]: continue
                p = float(c[j]); r = min(max(p - (val if a else min(val, float(l[j]) - .5)), Q["least"]), Q["most"])
                if p - r > .5: out.append(opt_intent(s, m, K, 0, stop=p - r, tgt=poc if v and poc - p >= r else p + Q["rr_t"] * r, tag="back at yesterday's point of control" if a else "at the bottom of yesterday's area"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-151-2
@strat("R1-151-2", "Trend Craft buy and sell signals on 15 minutes, held until the opposite one", "buy", P=dict(maxn=2, t0="09:20", t1="14:45", n=48, osc=9, top=84.0),
       notes="Trend Craft is the trader's own indicator; here it is a channel made of the 48-candle average of the highs and the 48-candle average of the lows on 15-minute NIFTY. The first candle that "
             "closes above both lines after a sell signal is the buy signal and buys the at-the-money call; the first that closes below both after a buy signal is the sell signal and buys the "
             "at-the-money put. A signal stays valid until the opposite one, which closes the trade (else 3:15 pm); the stop lies just beyond the signal candle. A buy signal with the Hilega Milega oscillator "
             "already at 84 or higher (16 or lower for a put) is left out: never enter at the top. Many days have no new signal.",
       filled="The video names no option: the ATM option is bought. The indicator's rules are not explained here; it is called 'our 48', and in another video the same trader describes the 48 EMA channel of "
              "highs and lows used here, so the real script's signals may differ. Its signal is shown on 5 minutes, and 3, 10 and 15 are said to work too: 15 is taken, the trader's chart for intraday trades. "
              "No stop and no target are given: 10 to 40 NIFTY points beyond the signal candle, and no target. Hilega Milega is hidden too: RSI 9, on which it is built, with the 84 to 86 the "
              "trader points at as the top. 'Do nothing at the end of the session': no entry after 14:45, out at 15:15. Two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 15, 8); up, dn, r = H.ind("ema", Q["n"], "h"), H.ind("ema", Q["n"], "l"), H.ind("rsi", Q["osc"]); sg = np.zeros(len(H.c), int); last = 0
    for q in range(len(sg)):
        c = 1 if H.c[q] > up[q] else -1 if H.c[q] < dn[q] else 0
        if c and c != last: sg[q] = c if last else 0; last = c                  # buy and sell signals take turns
    return [I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), sig=sig_from(D, 15, sg[H.off:] == -s), tag="buy signal" if s > 0 else "sell signal")
            for i in H.today("09:20", "14:45") for s, m in [(int(sg[i]), int(H.m[i]))] if s and s * (r[i] - 50) < Q["top"] - 50]


# ------------------------------------------------------------------------------------------------------ R1-153
def _book(D, Q, pos, m):
    """looked at after every 5-minute candle: a W against a put (an M against a call) ends the trade; when it is not behind, three small candles or half an hour without a move do too"""
    if m % 5 < 4: return None
    H = P.hist(D, 5); s = pos.s; a, i = P.at(H, pos.m0), P.at(H, m)
    if i <= a: return None
    if P.double(H, i, -s): return "a W forms" if s < 0 else "an M forms"
    if i - a < 3 or not pos.price(0, m) >= pos.legs[0]["in"]: return None
    if all(P.rng(H, q) < H.atr(i - 3) for q in (i - 2, i - 1, i)): return "three small candles"
    far = np.nanmax(H.h[a + 1:i + 1]) - pos.ref if s > 0 else pos.ref - np.nanmin(H.l[a + 1:i + 1])
    return "stuck, out at cost" if i - a >= Q["stuck"] and far < 2 * H.atr(a) else None


@strat("R1-153", "Price cannot hold beyond a level drawn the night before, buyers trapped", "buy", P=dict(maxn=3, t0="09:20", t1="14:45", tries=2, trap=3, wait=12, stuck=6), manage=_book,
       notes="The levels are drawn before the day begins. On 5-minute NIFTY the at-the-money put is bought when a red candle closes back under a level that the price has now failed to hold for the second "
             "time today, or when strong green candles had closed above it and a full red candle falls back through it: the buyers are trapped. If the day's low or another level is just below, "
             "the entry waits until a candle closes beyond that too. The target is the next level or the day's low, the stop lies beyond the high of the failed attempt; the trade is booked early on "
             "three small candles in a row or when a W forms, and left at cost when it is stuck. The mirror at a level that holds from below, or a finished W (double bottom), buys the call; up "
             "to three trades a day.",
       filled="The video trades Bank Nifty: played on NIFTY, whose chart is also shown; no number had to be scaled. The levels were drawn by hand: yesterday's high, low and close, the 15-minute "
              "turning points of the last four days and the round hundreds near the opening. 'Just below' means nearer than the risk; the wait ends after an hour or when a candle closes back above the "
              "level. No stop is stated: beyond the attempt's extreme, 10 to 40 points. Stuck: half an hour without a move of two average candles; small: under the average candle. The call side was only "
              "planned (at a touch of a drawn line) or left at cost (the W): the mirror, and the W only with room to the next level. Strike (at the money) and hours are ours; three trades were taken that "
              "day. Left out: adding lots when the price comes back to the level, and head-and-shoulders and cup patterns, which are only named or refused.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; e = a + H.n; day = H.today("09:20", "14:45"); out = []
    if not day: return out
    L = P.sr(D, 0, own=False); body = np.array([P.strong(H, q, .6, 0) for q in range(a, e)]); big = np.array([P.strong(H, q) for q in range(a, e)]); pins = np.array([P.pin(H, q) for q in range(a, e)])
    first, last = day[0] - a, day[-1] - a

    def entry(s, j, ext, tag):
        """the trade at candle j -> the intent, and the nearest thing in its way (a level or the day's extreme before candle j) if that is nearer than the risk"""
        m = int(H.m[a + j]); px = float(D.Cf[m]); st = P.stop_by(D, s, m, ext); r = abs(px - st); old = float(np.nanmin(H.l[a:a + j]) if s < 0 else np.nanmax(H.h[a:a + j])); Z = sorted(L + [old])
        near = P.around(Z, px)[0 if s > 0 else 1]; return I(D, s, m, st, tgt=_next(D, s, m, px, r, Z), tag=tag), near if s * (near - px) < r else None

    for s in (-1, 1):
        hi, cl, op = (H.h[a:e], H.c[a:e], H.o[a:e]) if s < 0 else (-H.l[a:e], -H.c[a:e], -H.o[a:e])     # for calls the chart is upside down: the level is always a ceiling
        for x in L:
            X = -s * x; n = 0; p = None
            with np.errstate(invalid="ignore"): F = np.flatnonzero((hi >= X) & (cl < X) & ((cl < op) | (pins == s)))
            for j in F:
                j = int(j)
                if p is None or (hi[p + 1:j + 1] < X).any() or (cl[p + 1:j] > X).any(): n += 1          # a new attempt: it had left the level in between
                p = j; k = slice(max(j - Q["trap"], 0), j); trap = body[j] == s and ((big[k] == -s) & (cl[k] > X)).any()
                if j < first or j > last or not (trap or n >= Q["tries"]): continue
                ext = -s * float(np.nanmax(hi[k.start:j + 1])); it, near = entry(s, j, ext, f"{x:.0f}: " + ("trap" if trap else f"attempt {n} fails"))
                q = j
                while near is not None and q < min(j + Q["wait"], last):                                 # something is just ahead: wait until a candle closes beyond it
                    q += 1
                    if cl[q] > X: break
                    if cl[q] < -s * near: it, near = entry(s, q, ext, it["tag"].split(",")[0] + ", support gone" if s < 0 else it["tag"].split(",")[0] + ", resistance gone")
                if near is None: out.append(it)
    for i in day:
        z = P.double(H, i, 1)
        if z:
            it, near = entry(1, i - a, z[1], "double bottom")
            if near is None: out.append(it)
    out.sort(key=lambda t: t["m"]); return [t for q, t in enumerate(out) if not any(u["m"] == t["m"] and u["s"] == t["s"] for u in out[:q])]
