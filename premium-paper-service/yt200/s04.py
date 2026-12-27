"""Coder 4: R2-006 (Fibonacci -40% on 1 minute), R2-021 (yesterday's high / low, 5-minute close), R2-024-2 (Supertrend on two option charts),
R2-026 (VWAP cross), R2-034 (1-minute pullback to EMA 20), R2-046 (5 EMA and Bollinger Band), R2-059 (range break with SMA 9 / 20), R2-061 (Heikin Ashi off
the lower band on the option's chart), R2-067 (RSI 30 on next week's call)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, opt_intent, buy_stop_intent, sig_from, vwap_arr, touch_after


# ------------------------------------------------------------------------------------------------------ helpers of this file
def _turns(h, l, k=2):
    """confirmed turning points of one day's candles: [(index known at, index, price, +1 high / -1 low)], in the order they become known; a high stands
    above the k candles on each side (a tie counts for the earlier one), as P.swings"""
    n = len(h); up, dn = np.ones(n, bool), np.ones(n, bool)
    for z in (up, dn): z[:k] = z[n - k:] = False
    with np.errstate(invalid="ignore"):
        for j in range(1, k + 1):
            up[j:] &= h[j:] > h[:-j]; up[:-j] &= h[:-j] >= h[j:]; dn[j:] &= l[j:] < l[:-j]; dn[:-j] &= l[:-j] <= l[j:]
    return sorted([(int(i) + k, int(i), float(h[i]), 1) for i in np.flatnonzero(up)] + [(int(i) + k, int(i), float(l[i]), -1) for i in np.flatnonzero(dn)])


def _priced(D, s, m, step, lo, hi):
    """the strike `step` steps out of the money at minute m; nearer to the money while it costs less than lo, further out while it costs more than hi
    -> (strike, premium) or None"""
    K = D.atm(m) + s * 50 * step; p = P.prem(D, s, K, m); d = -s if p != p or p < lo else s if p > hi else 0
    while d and not lo <= p <= hi:
        K += 50 * d; q = P.prem(D, s, K, m)
        if abs(K - D.atm(m)) > 500 or (q == q and (q > hi if d == -s else q < lo)): return None
        p = q
    return (K, p) if D.quoted(s, K, m) else None


# ------------------------------------------------------------------------------------------------------ R2-006
@strat("R2-006", "Fibonacci -40% extension touch on 1 minute, 3 to 10 points", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", levels=(.4, .7, 1.2), end=1.7, size=2.0, otm=2),
       notes="1-minute NIFTY. The Fibonacci tool lies on the latest swing, from its high to its low or from its low to its high. When the price breaks the "
             "swing's low and goes on by 40% of the swing, a candle that touches this level and closes back above it buys a call; 70% and 120% below the low "
             "are the second and third entry. The same distances above the swing's high (the 140, 170 and 220 levels) buy a put. The option is out of the "
             "money and small: bought at 20 to 40 rupees the target is 3 points, at 40 to 70 it is 5, at 70 to 100 it is 10, and the trade closes at once "
             "when it is reached.",
       filled="No stop is given: it stands on NIFTY behind the candle that touched the level, 10 to 40 points away. Which swing to draw on is left open: the last "
              "1-minute turn that made a new high or low, two candles on each side, the swing at least twice the average candle; it is drawn again when the "
              "price turns beyond it. This gives the trader's own entry of 9:54 on 26 Dec 2025. 'Touches and climbs' is read as a candle that closes back over the "
              "level. The strike follows the example (two steps out, near 30 rupees), nearer or further only to stay within 20 to 100 rupees. The put side is "
              "only named ('sell at 140, 170, 220'), it mirrors the call. The trader wants the first two levels in a sideways market and the third with momentum: "
              "a price that gets to the third has it, so all three are watched. Time window 9:20 to 14:45, three trades a day and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); off, c = H.off, D.C; turns = _turns(D.H, D.L); hi = lo = None; used, out, q = set(), [], 0; seen = {1: [], -1: []}; LV = Q["levels"]; EN = LV[1:] + (Q["end"],)
    a, b = T("09:20"), T("14:45")
    for m in range(b + 1):
        if not np.isfinite(c[m]): continue
        if hi is not None:
            r = hi - lo
            for s in (1, -1):
                for n, x in enumerate(LV):
                    if (s, n) in used: continue
                    lv, end = (lo - x * r, lo - EN[n] * r) if s > 0 else (hi + x * r, hi + EN[n] * r)
                    if s * (c[m] - end) < 0: used.add((s, n)); continue                     # closed beyond the next level: this one is over
                    if not P.rejection(H, off + m, lv, s): continue
                    used |= {(s, j) for j, y in enumerate(LV) if (D.L[m] <= lo - y * r if s > 0 else D.H[m] >= hi + y * r)}
                    k = _priced(D, s, m, Q["otm"], 20, 100) if m >= a else None
                    if k is not None:
                        far = min(D.L[m], lv) if s > 0 else max(D.H[m], lv)
                        out.append(I(D, s, m, P.stop_by(D, s, m, far), K=k[0], e=0, ptgt_pts=3.0 if k[1] < 40 else 5.0 if k[1] < 70 else 10.0, tag=f"{100 * x:.0f}% beyond the swing"))
                    break
        while q < len(turns) and turns[q][0] <= m:
            _k, i, p, side = turns[q]; q += 1
            if hi is None or (p > hi if side > 0 else p < lo):                              # a turn beyond the swing: the tool is drawn again
                z = next((y for j, y in reversed(seen[-side]) if side * (p - y) >= Q["size"] * H.atr(off + m)), None)
                if z is not None: hi, lo, used = max(p, z), min(p, z), set()
            seen[side].append((i, p))
    return out


# ------------------------------------------------------------------------------------------------------ R2-021
@strat("R2-021", "Yesterday's high or low broken on a 5-minute close, gapped levels skipped", "buy",
       P=dict(maxn=2, t0="09:19", t1="14:45", rr_t=2.0),
       notes="Lines at yesterday's high and low on 5-minute NIFTY. The first candle that closes above the high (a wick is not enough) buys the ATM call at "
             "its close; the first that closes below the low buys the put. The stop is the other end of that candle, the target twice the risk. A line that "
             "NIFTY has already jumped over at the open is not traded that day.",
       filled="Whether only the first break of a line counts is not said: each line is played once a day. In the trader's own test year this gives 126 trades where they "
              "report 78 (on the gapped lines they leave out: 106 against their 108), so a condition of theirs may be missing from the video; none was made up. "
              "Of the two targets the main one, 2 times the risk, is used, not 1.5. 'A smaller lot when the "
              "candle is very big' is left out: it is always one lot. This week's ATM option. Signals from the first candle's close at 9:20 to 14:45 and the exit "
              "at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; day = H.today("09:15", "15:14")
    for lv, s in ((D.PH, 1), (D.PL, -1)):
        if not np.isfinite(lv) or s * (D.open - lv) > 0: continue
        i = next((i for i in day if s * (H.c[i] - lv) > 0), None)
        if i is None: continue
        c = float(H.c[i]); st = min(float(H.l[i]), c - 5) if s > 0 else max(float(H.h[i]), c + 5)
        out.append(I(D, s, int(H.m[i]), st, rr=Q["rr_t"], tag="close beyond yesterday's " + ("high" if s > 0 else "low")))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-024-2
@strat("R2-024-2", "Supertrend 10, 2 on the options at the day's expected high and low", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="At 9:20 NIFTY's expected high and low of the day are worked out from India VIX. The call whose strike is nearest the expected high and the put "
             "nearest the expected low are watched all day, each on its own chart with Supertrend (10, 2). The one whose Supertrend turns up is bought. Stop at "
             "the Supertrend line of that moment, target twice that distance, out as well when the Supertrend turns down again.",
       filled="The two levels came from a scanner built on India VIX, on the trader's own site: here they are NIFTY at 9:20 plus and minus one day's move, NIFTY x VIX / "
              "root of 252 (this gives the size of the range in their example, 17,185 to 17,606). The chart's minutes are not stated: 5. Stop, target and exit "
              "are not stated: they are ours, as written above; so are the two trades a day, the signals from 9:20 to 14:45 and the exit at 15:15.")
def _(D, Q):
    m0 = T("09:20") - 1; px, v = float(D.Cf[m0]), float(D.vix[m0]); out = []
    if not np.isfinite(px + v): return []
    move = px * v / 100 / np.sqrt(252.0)
    for s in (1, -1):
        K = P.strike(D, s, m0, move); H = P.opt_chart(D, s, K, 0, 5) if K else None
        if H is None: continue
        line, dr = H.ind("st", 10, 2.0); d = E.ffill(dr); ex = sig_from(D, 5, dr[H.off:] < 0)
        for i in H.today("09:20", "14:45"):
            if i < 1 or dr[i] != 1 or d[i - 1] != -1: continue
            c, st = float(H.c[i]), float(line[i]); st = min(st, c - 1.0)
            out.append(opt_intent(s, int(H.m[i]), K, 0, stop=max(st, .05), tgt=c + Q["rr_t"] * (c - st), sig=ex, tag=f"Supertrend up, strike {K}"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-026
@strat("R2-026", "5-minute close across the day's average price, 5% stop, 10% target", "buy",
       P=dict(maxn=None, t0="09:30", t1="15:24", tx="15:29", pstop=.05, ptgt=.10),
       notes="From 9:30: when a 5-minute candle closes above the day's average price (VWAP) after closing below it, the ATM call is bought; when one closes back "
             "below it, the put. Stop 5% and target 10% of the option's price. One trade at a time, every cross while no trade is open, out at 15:29. The trader "
             "tested exactly this over a month and lost: they show it as a warning, and this account follows it as it was tested.",
       filled="Tested on NIFTY October futures; their VWAP is not recorded, so NIFTY's own average price of the day stands in. In the trader's month it gives 136 "
              "crosses against their 146, and the same crosses on their example day. A cross is two closes on different sides. What the 5% and 10% are taken on is "
              "not said: the option's price, as the average win (22 points) and loss (12 points) the trader reports fit an option near 225 rupees and not NIFTY. "
              "This week's ATM option is ours. No limit of trades a day is named (81 in the trader's month): none is set.")
def _(D, Q):
    B = D.bars(5); v = vwap_arr(D)[B.e]; a, b = T("09:30"), T("15:24"); x = [(j, P.cross(B.c, v, j)) for j in range(1, B.n) if a <= B.e[j] <= b]
    return [I(D, s, int(B.e[j]), tag="crossed the average price " + ("up" if s > 0 else "down")) for j, s in x if s]


# ------------------------------------------------------------------------------------------------------ R2-034
@strat("R2-034", "1-minute pullback to the 20 EMA with a green or hammer candle", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", hold=4, away=2.0, run=5, body=.6, tol=.0001),
       notes="1-minute NIFTY with the 20 EMA. The price has moved clearly away above the EMA, then falls back to it: a green candle there, with small wicks or "
             "shaped as a hammer, buys the ATM call at its close. The mirror below the EMA, with a red candle or a shooting star, buys the put. Stop just beyond "
             "that one candle. Out at the first 1-minute resistance (support for puts), at 1:2 at the latest, and after 4 minutes in any case. No trade on the "
             "first candle across the EMA, while the price hovers around the EMA, or on candles with big wicks.",
       filled="'Clearly away' has no number: at least five closes in a row on that side of the EMA and a distance of twice the average candle within the last 20 "
              "minutes; after a trade it must move away again. This also keeps the sideways market out. Small wicks: the body is at least 60% of the candle. "
              "The resistance is the nearest 1-minute turning point at least as far away as the stop, as the trader takes 1:1 when no more is there. The stop is never "
              "nearer than 5 points. Part booking is only mentioned in passing: one lot, closed whole. Strike (ATM, this week), time window 9:20 to 14:45 and three "
              "trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); e = H.ind("ema", 20); o, h, l, c = H.o, H.h, H.l, H.c; out, turns = [], None; a, b = T("09:20"), T("14:45"); since = {1: H.off, -1: H.off}
    far = {1: h - e, -1: e - l}
    for i in range(H.off, H.off + b + 1):
        if not np.isfinite(c[i]) or not np.isfinite(e[i]): continue
        for s in (1, -1):
            if s * (c[i] - e[i]) <= 0: since[s] = i + 1; continue                           # closed on the other side: the move starts anew
            if i - since[s] < Q["run"] or i - H.off < a or not (l[i] <= e[i] * (1 + Q["tol"]) if s > 0 else h[i] >= e[i] * (1 - Q["tol"])): continue
            if P.color(H, i) != s or not (P.body(H, i) >= Q["body"] * P.rng(H, i) or P.pin(H, i) == s): continue
            w = far[s][max(since[s], i - 20):i]
            if not np.isfinite(w).any() or np.nanmax(w) < Q["away"] * H.atr(i - 1): continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, l[i] if s > 0 else h[i], least=5); r = abs(c[i] - st); turns = turns if turns is not None else _turns(h, l)
            lv = [s * (p - c[i]) for k, j, p, side in turns if k <= i and side == s and s * (p - c[i]) >= r]
            out.append(I(D, s, m, st, tgt=float(c[i] + s * min([2 * r] + lv)), tag="pullback to the 20 EMA")); since[s] = i + 1
    return out


# ------------------------------------------------------------------------------------------------------ R2-046
@strat("R2-046", "Candle clear of the 5 EMA outside the Bollinger Band, trade the way back", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45"),
       notes="5-minute NIFTY with the 5 EMA and Bollinger Bands (20, 2). A candle that stays wholly above the 5 EMA while the move has reached outside the upper band "
             "is the alert; each further candle that does not touch the EMA replaces it. When the next candle breaks the alert candle's low, the ATM put is bought. "
             "The mirror below the EMA and the lower band buys the call when the candle's high breaks. Stop beyond the farthest point of these candles. Half "
             "leaves at 1:1, half at 1:2.",
       filled="The entry is shown in two ways: the break of the candle, and the touch of the 5 EMA a few points later; the break is used on both sides (on the "
              "trader's NIFTY day it gives their level, 18,661). The Bollinger settings are not stated: 20, 2. Their call example shows only the 5 EMA; the band is "
              "asked for on both sides, as the two are taught together. 1:1 is the only target named, 'often more': half is taken there and half at twice the "
              "risk. The strikes shown are Bank Nifty's round ones next to the price: ATM. Time window 9:20 to 14:45, two trades a day and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 5); lo, _mid, up = H.ind("bb", 20, 2.0); out = []; a, b = T("09:20"), T("14:45")
    for s in (1, -1):
        far, outside = None, False
        for i in range(H.off, H.off + H.n):
            if not np.isfinite(H.c[i]) or not np.isfinite(up[i]) or not (H.h[i] < e[i] if s > 0 else H.l[i] > e[i]): far, outside = None, False; continue
            x, band = (float(H.l[i]), lo[i]) if s > 0 else (float(H.h[i]), up[i]); far = x if far is None else min(far, x) if s > 0 else max(far, x); outside |= bool(s * (band - x) > 0)
            if not outside: continue
            trig = float(H.h[i] if s > 0 else H.l[i]); m = touch_after(D, trig, s, int(H.m[i]), int(H.m[i]) + 5)
            if m is None or not a <= m <= b: continue
            st = min(far - 1, trig - 5) if s > 0 else max(far + 1, trig + 5); r = abs(trig - st); c = float(D.Cf[m])
            if s * (c - st) < 3 or s * (trig + s * r - c) < 1: continue                     # already back at the stop, or at the target
            out.append(I(D, s, m, st, rr=1.0, ref=trig, itgt2=trig + s * 2 * r, tag="back from outside the band"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-059
def _sideways(H, i, most=36, k=2.5, least=6):
    """the longest sideways range of today that ends at the candle before i: P.box asked for every length from `least` to `most` candles -> (high, low) or None"""
    n = min(most, i - H.off)
    if n < least: return None
    H.atr(0); w = H._c["tr", 14]; hh, ll = np.maximum.accumulate(H.h[i - n:i][::-1]), np.minimum.accumulate(H.l[i - n:i][::-1])
    with np.errstate(invalid="ignore"): ok = np.flatnonzero((hh - ll <= k * w[i - np.arange(1, n + 1)])[least - 1:])
    return (float(hh[least - 1 + ok[-1]]), float(ll[least - 1 + ok[-1]])) if len(ok) else None


def _trail59(D, Q, pos, m):
    """the second half follows the 9 SMA: it leaves when a 5-minute candle closes back through it"""
    if (m + 1) % 5 or len(pos.legs) < 2 or not pos.legs[1]["open"]: return None
    H = P.hist(D, 5, 10); i = P.at(H, m); a = H.ind("sma", 9)
    return [("close", 1, "closed back through the 9 SMA")] if H.m[i] == m and np.isfinite(a[i]) and pos.s * (H.c[i] - a[i]) < 0 else None


@strat("R2-059", "5-minute range breakout with the 9 and 20 SMA, stop beyond the 20 SMA", "buy", manage=_trail59,
       P=dict(maxn=2, t0="09:20", t1="14:50", rr_t=2.0, big=1.8, flat=.15, pts=3.0, late=4),
       notes="5-minute NIFTY. The range is the first candle (9:15 to 9:20) or, later, a sideways stretch. Three things together buy the ATM call: a candle closes above "
             "the range, the 9 SMA is above the 20 SMA and points up, and the close is above both. The mirror buys the put. Stop 3 points beyond the 20 SMA of that "
             "moment; no trade if that is farther than the range is high. Half leaves at twice the risk, half stays until a 5-minute candle closes back through the 9 "
             "SMA; everything leaves when the 9 SMA crosses back over the 20. No trade on a day whose first candle is unusually large.",
       filled="The two exits are offered as a choice: each half takes one. 'A few points' = 3. A sideways range: the longest stretch of 30 minutes to 3 hours no higher "
              "than 2.5 average candles. 'Pointing, not flat': the 9 SMA moves at least 0.15 of an average candle in one candle, which also keeps flat, tangled lines "
              "out. The averages may agree up to four candles after the first close outside, as in the trader's example of 3 Dec 2026 ('no chasing five candles "
              "later'). 'Unusually large': over 1.8 times the last ten first candles. 'Extra careful' on big news and large gaps has no rule and is left out. Strike (ATM, "
              "this week), two trades a day and the exit at 15:15 are ours; signals run to 14:50, as in the trader's example of 7 Dec.")
def _(D, Q):
    H = P.hist(D, 5, 10); c, a, b, f = H.c, H.ind("sma", 9), H.ind("sma", 20), H.off; out = []; B = D.IX.bars_all(5); past = slice(max(D.ix - 10, 0), D.ix)
    if not H.n or not np.isfinite(c[f]) or H.h[f] - H.l[f] > Q["big"] * np.nanmean(B["h"][past, 0] - B["l"][past, 0]): return []
    with np.errstate(invalid="ignore"): back = {s: sig_from(D, 5, s * (a - b)[f:] < 0) for s in (1, -1)}
    left = {}
    for i in H.today("09:20", "14:50"):
        box = _sideways(H, i)
        for s in (1, -1):
            for name, z in (("first candle", (float(H.h[f]), float(H.l[f]))), ("sideways range", box)):
                if z is not None and s * (c[i] - (z[0] if s > 0 else z[1])) > 0 and s * (c[i - 1] - (z[0] if s > 0 else z[1])) <= 0: left[name, s] = (i, z[0] if s > 0 else z[1], z[0] - z[1])
            for name in ("first candle", "sideways range"):
                if (name, s) not in left: continue
                j, lv, high = left[name, s]
                if i - j > Q["late"] or s * (c[i] - lv) <= 0: del left[name, s]; continue
                if not (s * (a[i] - b[i]) > 0 and s * (a[i] - a[i - 1]) >= Q["flat"] * H.atr(i - 1) and s * (c[i] - a[i]) > 0 and s * (c[i] - b[i]) > 0): continue
                del left[name, s]; m = int(H.m[i]); st = float(b[i] - s * Q["pts"]); r = s * (float(D.Cf[m]) - st)
                if r <= high: out.append(I(D, s, m, st, rr=Q["rr_t"], itgt2=None, sig=back[s], tag=f"left the {name}")); break
    return out


# ------------------------------------------------------------------------------------------------------ R2-061
def _ha_chart(D, s, K):
    """an option's 1-minute chart as Heikin Ashi candles, yesterday's and today's, with Bollinger Bands (20, 2) on their closes; None if it was not recorded"""
    key = ("ha61", s, K)
    if key not in D._oc:
        H = P.opt_chart(D, s, K, 0, 1, 1); A = None
        if H is not None:
            A = P.Hist.__new__(P.Hist); A.off, A.n, A.tf, A.D, A.m, A.t0, A.day, A._c = H.off, H.n, 1, D, H.m, H.t0, H.day, {}
            A.o, A.h, A.l, A.c = E.heikin(H.o, H.h, H.l, H.c); A.lo, A.mid, A.up = E.bollinger(A.c, 20, 2.0)
        D._oc[key] = A
    return D._oc[key]


@strat("R2-061", "1-minute Heikin Ashi turn at the lower Bollinger Band on the option's chart", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", rr_t=2.0, least=.04, wait=2),
       notes="The option's own 1-minute chart, drawn as Heikin Ashi candles with Bollinger Bands. The candles fall to the lower band, then the colour changes to green: "
             "the option is bought when it trades above that candle's high. Also bought: the break of a strong green candle (no lower wick) that comes out of a small "
             "sideways stretch. The ATM call and the ATM put of the day's open are both watched. Stop under the turn, target twice the risk, three trades a day.",
       filled="Stop and exit are not explained (the trader only points at the candle where they left): the stop is the lowest point of the signal candle and the two "
              "before it, at least 4% of the price away, the target twice that. Bands 20, 2 on the Heikin Ashi closes. The sideways stretch: six candles no higher "
              "than 2.5 average ones; the strong candle is at least an average one and closes above it. The break must come within the next two minutes. Shown on one "
              "put on its expiry day whose strike was NIFTY's opening price: this week's ATM strike at the open, kept all day, call and put. The option is recorded "
              "once a minute, so a candle knows only its two ends. Time window 9:20 to 14:45 and the exit at 15:15 are ours; three trades as on the day shown.")
def _(D, Q):
    if not np.isfinite(D.open): return []
    K = D.atm(0, D.open); out = []; a, b = T("09:20"), T("14:45")
    for s in (1, -1):
        A = _ha_chart(D, s, K)
        if A is None: continue
        o, h, l, c, lo = A.o, A.h, A.l, A.c, A.lo; ix = np.flatnonzero(np.isfinite(c)); up = c > o; touched = False                # touched: the red run now running has reached the lower band
        for n, i in enumerate(ix):
            i = int(i); m = i - A.off; g = bool(up[i]); was, touched = touched, (False if g else touched or bool(l[i] <= lo[i]))
            if not g or n < 25 or not a <= m <= b: continue
            w = rng = float(h[i] - l[i]); why = None
            if was and not up[ix[n - 1]]: why = "green off the lower band"
            elif rng > 0 and o[i] - l[i] <= .05 * rng and rng >= A.atr(i - 1):
                z = P.box(A, i, 6)
                if z is not None and c[i] > z[0]: why = "strong candle out of a sideways stretch"
            if why is None: continue
            lv = float(h[i]) + .05; st = min(float(l[ix[n - 2:n + 1]].min()), lv * (1 - Q["least"]))
            out.append(buy_stop_intent(s, m, K, 0, lv, m + 1 + Q["wait"], st, lv + Q["rr_t"] * (lv - st), tag=why))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-067
@strat("R2-067", "RSI back over 30 on next week's ATM call, 10-point stop, 20-point target", "buy",
       P=dict(strike="sig", maxn=None, side="call", t0="09:20", t1="14:45"),
       notes="Calls only, and only while the market is in a bull phase. The call at the strike where NIFTY opens is put on a 5-minute chart with RSI 14. When the RSI "
             "has been under 30 and closes back above it, the call is bought. Stop 10 points of premium, target 20. As many trades as there are signals: some days none.",
       filled="The trader buys the next month's option because it swings less; monthly options are not recorded, so next week's, the longest we have, stands in, with "
              "the same 10 and 20 points (an ATM option moves about half of NIFTY in both). 'Bull phase' is not defined: yesterday's close above the 20-day average. The RSI "
              "length is not said: 14, as in the ready-made 'RSI strategy' the trader puts on the chart, which buys when RSI crosses back over 30. The larger targets named "
              "in passing (1:3, 1:5) are not used. Time window 9:20 to 14:45 and the exit at 15:15 are ours.")
def _(D, Q):
    if not np.isfinite(D.open) or P.day_view(D) <= 0: return []
    K = D.atm(0, D.open); H = P.opt_chart(D, 1, K, 1, 5, 2)
    if H is None: return []
    r = E.ffill(H.ind("rsi", 14))
    return [opt_intent(1, int(H.m[i]), K, 1, pstop_pts=10.0, ptgt_pts=20.0, tag="RSI back over 30") for i in H.today("09:20", "14:45") if i > 0 and r[i] > 30 >= r[i - 1]]
