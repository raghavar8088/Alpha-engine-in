"""Fourth hundred, file 79: R1-159, R1-161, R1-165, R1-192, R1-209, R1-228-2, R1-228-3, R1-238 and R1-246. The nine cards lean on the trader's eye: daily view, Renko Supertrend,
money flow, zones and boxes, order block with the 0.786 pullback, first-minute Fibonacci and a 1-minute pullback scalp, each turned into the plain rule behind it."""
import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, vwap_arr


# ------------------------------------------------------------------------------------------------------ R1-159
def _day_lines(D):
    """what the trader sees on the daily chart before the open: Bollinger lines (20, 2), yesterday's high and low, the last three daily turning points on each side and the far edge
    of every gap of the last 20 days that is still open"""
    if "r159" in D._oc: return D._oc["r159"]
    a = D.daily_series(45); h, l, c = a[:, 1], a[:, 2], a[:, 3]; n = len(c); L = [float(h[-1]), float(l[-1])]; mid = P.NAN
    if n >= 20: mid, sd = float(c[-20:].mean()), float(c[-20:].std()); L += [mid, mid - 2 * sd, mid + 2 * sd]
    for x, s in ((h, 1), (-l, -1)): L += [s * float(x[i]) for i in range(2, n - 2) if x[i] > x[i - 2:i].max() and x[i] >= x[i + 1:i + 3].max()][-3:]
    for i in range(max(n - 20, 0), n - 1):
        if l[i + 1] > h[i] and l[i + 1:].min() > h[i]: L.append(float(h[i]))
        if h[i + 1] < l[i] and h[i + 1:].max() < l[i]: L.append(float(l[i]))
    D._oc["r159"] = sorted(x for x in L if x == x); return D._oc["r159"]


def _atm_pair(D, m):
    """price of the call and of the put exactly at NIFTY's level (between the two strikes around it)"""
    S = float(D.Cf[m]); K = int(S // 50) * 50; w = (S - K) / 50; return [(1 - w) * P.prem(D, s, K, m) + w * P.prem(D, s, K + 50, m) for s in (1, -1)]


def _helpers(D, s, m, q):
    """how many of Bank Nifty, Reliance and the IT shares have moved to side s since minute q -> (that number, how many are known)"""
    r = []; j, k = (m + 1) // 5 - 1, max((q + 1) // 5 - 1, 0)
    if D.bn is not None: r.append(s * (D.bn.Cf[m] - D.bn.Cf[q]))
    x = D.stk("RELIANCE")
    if x is not None: r.append(s * (x["c"][j] - x["c"][k]))
    a, b = D.sectors(m).get("it"), D.sectors(k * 5 + 4).get("it")
    if a is not None and b is not None: r.append(s * (a - b))
    r = [z for z in r if z == z]; return sum(z > 0 for z in r), len(r)


@strat("R1-159", "Fake break of a daily level: buy the recovery that leaves a long wick on the day", "buy",
       P=dict(strike="p135", days="no_exp", maxn=1, t0="09:30", t1="14:45", wick=.25, dear=1.5, high=1.4, rr_t=2.0),
       notes="The trader wants one to three trades a week, read from the daily chart and against the crowd: a level everybody watches is broken, the others follow, and the price comes back. "
             "Here: NIFTY trades below a daily level (the lines of the 20-day Bollinger Band, yesterday's low, a daily turning point, the edge of an open gap), then a 15-minute candle closes back "
             "above it while the day so far shows a long lower wick: buy the call of about Rs 135. The mirror above a level buys the put. At least two of Bank Nifty, Reliance and the IT "
             "shares must have turned the same way since the day's low (high), and the option must have risen with NIFTY. Stop at the end of the wick, at most 40 NIFTY points away; target the next daily "
             "level. No trade on expiry day, on the day before only until 12:15; one trade a day, out at 15:15.",
       filled="The video explains a way of reading the market and names no fixed entry, stop or target. The entry is taken from the call the trader describes, bought in the middle of a day's recovery that "
              "left a long lower wick; long means at least a quarter of the average day's range and half of today's range so far. Stop: the wick's end, 10 to 40 points. Target: the next daily level at "
              "least as far as the stop, without one twice the risk. The premium of Rs 120 to 150 is the trader's own. Calls that cost far more than puts are skipped (at the money over 1.5 times, "
              "their example is 520 against 350; the same for puts), and so are very dear days (India VIX over 1.4 times its 20-day average). The daily FII and DII figures, MACD and RSI are looked at in the "
              "video without a rule and are left out. The Sensex, their second market, is played on NIFTY too. Positions they sometimes keep overnight are closed at 15:15. No weekly count is kept: "
              "the signal comes about once or twice a week by itself.")
def _(D, Q):
    if D.ix < 25: return []
    lv = _day_lines(D); far = Q["wick"] * P.adr(D, 10); H = P.hist(D, 15); v = D.vx.daily_series(20)[:, 3] if D.vx is not None else np.array([]); normal = float(np.nanmean(v)) if len(v) else P.NAN; out = []; done = set()
    for i in H.today("09:30", "12:15" if D.before_exp else "14:45"):
        m = int(H.m[i]); c = float(H.c[i]); hi, lo = P.so_far(D, m)
        for s in (1, -1):
            end = lo if s > 0 else hi; wick = s * ((min(D.open, c) if s > 0 else max(D.open, c)) - end)
            if s in done or not (wick >= far and wick >= .5 * (hi - lo)): continue                       # a long wick on today's daily candle
            if not any(s * (end - x) < 0 < s * (c - x) for x in lv): continue                          # it broke a daily level and is back
            q = int(np.nanargmin(D.L[:m + 1]) if s > 0 else np.nanargmax(D.H[:m + 1])); n, known = _helpers(D, s, m, q)
            if known and n < min(2, known): continue
            if D.vix[m] > Q["high"] * normal: continue
            a, b = _atm_pair(D, m)[::s]
            if a > Q["dear"] * b: continue                                                             # everybody is on that side already
            K = D.by_premium(s, m, 135.0); o = D.opt(s, K) if K is not None else None
            if o is None or not o["cf"][m] > o["cf"][q]: continue                                       # the option must rise with NIFTY
            st = P.stop_by(D, s, m, end); r = abs(D.Cf[m] - st); ahead = [x for x in lv if s * (x - D.Cf[m]) >= r]
            done.add(s); out.append(I(D, s, m, st, tgt=min(ahead, key=lambda x: abs(x - c)) if ahead else D.Cf[m] + s * Q["rr_t"] * r, tag="fake break of a daily level"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-161
def _brick_trend(D, n, mult, nd=3):
    """Supertrend (n, mult) worked out on Renko bricks instead of candles -> direction [375] at the end of each minute (0 = unknown yet). Bricks: 1-minute closes of the last nd
    sessions and today; one size for the whole day, the average 1-minute candle (true range) of yesterday"""
    k = ("r161", n, mult)
    if k in D._oc: return D._oc[k]
    X = D.prev_minutes(1); size = float(np.nanmean(E.true_range(X[:, 1], X[:, 2], X[:, 3]))); H = P.hist(D, 1, nd); out = np.zeros(375, int)
    if not size > 0: return out
    top = bot = None; hi, lo, cl, at = [], [], [], []
    for i in np.flatnonzero(np.isfinite(H.c)).tolist():
        x = float(H.c[i])
        if top is None: top = bot = x
        while True:                                                            # the last brick is bot .. top: a new one needs a full size beyond it
            if x >= top + size: bot, top = top, top + size; cl.append(top)
            elif x <= bot - size: bot, top = bot - size, bot; cl.append(bot)
            else: break
            hi.append(top); lo.append(bot); at.append(i)
    if len(cl) > 2 * n:
        dr = E.supertrend(np.array(hi), np.array(lo), np.array(cl), n, mult)[1]; j = np.searchsorted(at, np.arange(H.off, H.off + 375), side="right") - 1
        known = np.arange(375) <= (374 if D.cut is None else D.cut); z = dr[np.maximum(j, 0)]; out = np.where(known & (j >= 0) & np.isfinite(z), np.nan_to_num(z), 0).astype(int)
    D._oc[k] = out; return out


@strat("R1-161", "Supertrend worked out on Renko bricks, 1-minute chart, turn to turn", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", n=10, mult=3.0),
       notes="NIFTY's 1-minute closes are turned into Renko bricks (a new brick only after a full step, a turn only after two), which wipes out small back-and-forth moves, and the "
             "Supertrend is worked out on the bricks instead of on candles. When it turns up, buy the ATM call; when it turns down, buy the ATM put. The trade is held until the "
             "opposite signal, which closes it and opens the other side, as in the trader's example of the day (long until the short signal, then short). At most three trades a day, "
             "out at 15:15.",
       filled="The trader's indicator is sold with a course and its formula is not shown: here it is the ordinary Supertrend with the 10 candles they name and the usual multiplier 3, on Renko "
              "bricks. The automatic brick size is taken as the average 1-minute candle of the day before (mostly 7 to 15 NIFTY points), fixed before the open. No stop is given: the opposite signal, "
              "a turn of about four bricks, is the only one. The 5-minute chart is only shown for the mood and the EMA is optional without a length: both are left out. Strike (ATM of this "
              "week), hours (9:20 to 14:45) and three trades a day are ours.")
def _(D, Q):
    d = _brick_trend(D, Q["n"], Q["mult"]); out = []
    for m in range(T("09:20"), T("14:45") + 1):
        s = int(d[m])
        if s and d[m - 1] == -s: out.append(I(D, s, m, sig=d == -s, tag="Renko Supertrend turned " + ("up" if s > 0 else "down")))
    return out


# ------------------------------------------------------------------------------------------------------ R1-165
@strat("R1-165", "Money flow turns after a one-sided morning: buy the side that steps in, 6-point stop", "buy",
       P=dict(strike="p140", maxn=2, t0="10:45", t1="14:45", hour=20, now=10, fall=.35, few=.4, tired=.7),
       notes="3-minute NIFTY. The market has been falling since the morning, but the sellers grow tired and buyers step in: buy a call of about Rs 140, without waiting for a candle or chart "
             "pattern. Played: NIFTY is below its open and its average price of the day, sellers clearly ruled the first hour, the falling candles of the last half hour are clearly smaller "
             "than those of the first hour, and in that half hour buying has just begun to outweigh selling. Stop 6 rupees under the price paid, target 20 rupees above. Once the option has closed 9 "
             "rupees up, the stop goes to cost and then follows 9 rupees behind. The mirror after a rising morning buys the put.",
       filled="The trader reads a tool of their own (smart money flow) and does not say how it works. In its place: each 3-minute candle's rise or fall times the contracts traded in this week's options near "
              "the money, added up over the last ten candles; buyers step in when the rises outweigh the falls. Sellers ruled: the rises were at most 40% of the first hour's flow and NIFTY has lost at least 35% "
              "of an average day's range since the open; tired: the red candles are at most 0.7 times as large. Stop and target are the trader's amounts, Rs 30,000 and Rs 1 lakh on 5,000 pieces, so 6 and "
              "20 rupees; the 9 rupees are their line at 153 for an entry at 144. How far the stop then follows is ours. The put side is not shown: it is the mirror. Signals from 10:45 (an "
              "hour of morning and half an hour after it) to 14:45, two trades a day, out at 15:15: ours.")
def _(D, Q):
    B = D.bars(3); body = B.c - B.o; fl = np.nan_to_num(body) * P.vol_bars(D, 3)[:B.n]; vw = vwap_arr(D); a, w = Q["hour"], Q["now"]; need = Q["fall"] * P.adr(D, 10); out = []
    if not np.isfinite(B.c[a - 1]): return []
    up, dn = np.concatenate([[0], np.cumsum(np.maximum(fl, 0))]), np.concatenate([[0], np.cumsum(np.maximum(-fl, 0))])
    def share(s, x, y):                                                        # the part of the flow of candles x .. y - 1 that went to side s
        p, q = up[y] - up[x], dn[y] - dn[x]; return (p if s > 0 else q) / (p + q) if p + q > 0 else .5
    def size(s, x, y):                                                         # the average candle against side s
        z = -s * body[x:y]; z = z[z > 0]; return float(z.mean()) if len(z) else 0.0
    for s in (1, -1):
        if share(s, 0, a) > Q["few"]: continue
        for j in range(a + w - 1, B.n):
            m = int(B.e[j]); c = B.c[j]
            if not np.isfinite(c) or m > T("14:45"): break
            hi, lo = P.so_far(D, m); gone = D.open - lo if s > 0 else hi - D.open
            if share(s, j - w + 1, j + 1) > .5 >= share(s, j - w, j) and s * (c - D.open) < 0 and s * (c - vw[m]) < 0 and gone >= need and size(s, j - w + 1, j + 1) <= Q["tired"] * size(s, 0, a):
                out.append(I(D, s, m, pstop_pts=6.0, ptgt_pts=20.0, trail_pts=(9.0, 9.0), tag="buyers step in" if s > 0 else "sellers step in"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-192
def _wick(H, i, s):
    """the lower (s 1) or upper (s -1) wick as a part of candle i's range"""
    r = H.h[i] - H.l[i]; return float((min(H.o[i], H.c[i]) - H.l[i] if s > 0 else H.h[i] - max(H.o[i], H.c[i])) / r) if r > 0 else 0.0


def _at_zone(D, m, lo, hi):
    """lo .. hi reaches into a demand or supply zone of the 15-minute chart as it stood at the end of minute m (-1: before the open)"""
    H = P.hist(D, 15); z = P.at(H, m); return any(a <= hi and b >= lo for s in (1, -1) for a, b, q in P.zones(H, z, s))


@strat("R1-192", "Break of a box of wicks at a 15-minute zone, or the failed pullback after it", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", wick=.25, tight=2.5, wait=8, rr_t=2.0),
       notes="The 15-minute NIFTY chart gives the demand and supply zones, 5-minute candles give the entry. At a zone the price stands still for 4 to 10 candles with wicks on both "
             "sides; the stops of the sellers rest above this box, those of the buyers below it. Nothing is done inside the box: a candle that closes above it buys the ATM call, "
             "one that closes below it the ATM put. The second entry at a zone: a strong candle closes beyond the last wicks, the pullback does not get past the far end of that "
             "candle, and then a candle in the old direction covers the one before it. The stop is where the last buyers (or sellers) stepped in: the last wick in the box, or the "
             "far end of the strong candle. The target is the next place where stops rest. At most three trades a day, out at 15:15.",
       filled="The video names no option to buy: the ATM option of this week is bought. It is shown on Bitcoin and gold and only mentions NIFTY. Zones and boxes are drawn by hand "
              "there: here a zone is 1 to 4 small 15-minute candles left by a strong one in the last five days and not closed through since, and a box is no higher than 2.5 average "
              "candles with at least two clear wicks (a quarter of the candle) on each side. The pullback may take up to nine candles. The trader names 1, 3 and 5 minutes at "
              "different points and recommends 5 to learn on: 5 is used. The stop is only shown on the screen: 10 to 40 NIFTY points. The places where stops rest are yesterday's "
              "high, low and close and earlier turning points, the next one at least as far away as the stop; without one, twice the risk. An entry waits for the close, as they "
              "never act on a running candle. Hours (9:20 to 14:45) and three trades a day are ours; their high leverage is not copied, it is one lot.")
def _(D, Q):
    H = P.hist(D, 5); out = {}; a, w = H.off, Q["wick"]
    def take(i, s, far, tag):
        m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, far); r = abs(c - st); lv = P.around(P.sr(D, m, rounds=False), c, r)[0 if s > 0 else 1]
        out.setdefault((m, s), I(D, s, m, st, tgt=lv if lv == lv else c + s * Q["rr_t"] * r, tag=tag))
    for i in H.today("09:20", "14:45"):
        before = int(H.m[i - 1])
        for n in range(min(10, i - a), 3, -1):                                 # the longest box of 4 to 10 candles that ends before candle i
            b = P.box(H, i, n, Q["tight"])
            if b is None or min(sum(_wick(H, x, z) >= w for x in range(i - n, i)) for z in (1, -1)) < 2: continue
            s = 1 if H.c[i] > b[0] else -1 if H.c[i] < b[1] else 0
            if s and _at_zone(D, before, b[1], b[0]):
                x = next(x for x in range(i - 1, i - n - 1, -1) if _wick(H, x, s) >= w); take(i, s, float(H.l[x] if s > 0 else H.h[x]), "box of wicks broken")
            break
        s = P.engulf(H, i)                                                     # second entry: a strong candle, a pullback that stays inside it, a candle that covers the last one
        if not s: continue
        for q in range(i - 2, max(i - 2 - Q["wait"], a + 2), -1):
            if P.strong(H, q) != s: continue
            top = H.l[q] if s > 0 else H.h[q]; old = H.h[q - 3:q].max() if s > 0 else H.l[q - 3:q].min()
            if s * ((H.l[q + 1:i + 1].min() if s > 0 else H.h[q + 1:i + 1].max()) - top) < 0 or s * (H.c[q] - old) <= 0: continue
            if any(_wick(H, x, -s) >= w for x in range(q - 3, q)) and _at_zone(D, int(H.m[q - 1]), float(H.l[q - 3:q + 1].min()), float(H.h[q - 3:q + 1].max())):
                take(i, s, float(top), "pullback failed"); break
    return [out[k] for k in sorted(out)]


# ------------------------------------------------------------------------------------------------------ R1-209
def _ote(D, Q, s):
    """1-minute NIFTY, side s (written for the call; the put is the same with prices turned over). A close above the last swing high leaves an order block (the last falling candle before the move)
    with a fair value gap; the first pullback low above it is taken (inducement); the price comes down into the block; then a close above the last small high (structure shift).
    -> [(minute the price is back at the 0.786 pullback of that rise, that level, the swing high before the fall)]"""
    H = P.hist(D, 1, 1); h, l, o, c = (H.h, H.l, H.o, H.c) if s > 0 else (-H.l, -H.h, -H.o, -H.c); k = Q["k"]; out = []; idx = H.today("09:15", "14:45")
    if not idx: return out
    last = idx[-1]; sw = lambda i, side, k_: [(a, s * p) for a, p in P.last_swings(H, i, s * side, 3, k_, today=True)]
    for q in idx[3:]:
        L = sw(q - 1, 1, k)
        if not L or not (c[q] > L[0][1] >= c[q - 1]): continue                 # the break of structure
        j = next((x for x in range(q - 1, max(q - 15, H.off - 1), -1) if c[x] < o[x]), None)
        if j is None or not any(l[t] > h[t - 2] for t in range(j + 2, q + 1)): continue      # no gap behind the move: not a valid block
        lo, hi, top, idm, x, shift = l[j], h[j], h[q], None, None, False
        for i in range(q + 1, last + 1):
            if not c[i] >= lo: break                                           # closed through the block
            if x is None:
                top = max(top, h[i])
                if idm is None:
                    low = [p for a, p in sw(i, -1, k) if a > q]; idm = low[-1] if low else None
                if l[i] <= hi:
                    if idm is None: break                                      # no inducement before the block
                    x, xi = l[i], i
                continue
            if not shift:
                small = next((p for a, p in sw(i - 1, 1, 1) if p < top), None)     # the last small high under the swing high
                if l[i] < x: x, xi = l[i], i
                if small is not None and c[i] > small: shift, y = True, float(h[xi:i + 1].max())
                continue
            lv = y - .786 * (y - x)
            if l[i] <= lv and y - x >= Q["leg"]:
                if c[i] > x: out.append((int(H.m[i]), s * lv, s * top))
                break
            if l[i] < x: break
            y = max(y, h[i])
    return out


@strat("R1-209", "Order block with a gap after inducement, bought at the 0.786 pullback, 1-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", k=3, leg=15.0, sl=15.0, far=60.0),
       notes="1-minute NIFTY. A close above the last turning point leaves an order block: the last red candle before that push, valid only when the push left a fair value gap. The "
             "first pullback low above the block has to be taken out (inducement), then the price fills the gap and comes down into the block without closing below it. When it "
             "turns and closes above the last small high (structure shift), the rise from that low is measured and the ATM call is bought when NIFTY is back at its 0.786 pullback. "
             "Stop 15 NIFTY points under that level; target 3 points under the swing high from which the price had come down, at most 60 points, or 30 rupees on the option, "
             "whichever comes first. The mirror under an order block above buys the put. Two trades a day at most, out at 15:15.",
       filled="The trader shows two entries: at once when the block is touched (stop 30 points), or the calmer one at the 0.786 level, which they took themselves: the second is "
              "played, so the first is left out. Blocks were marked by eye on 15, 5 and 1 minute; the one traded was a 1-minute block, so all is read on 1-minute candles: turning "
              "points with three candles on each side (one for the small high), a rise of at least 15 points. Only the call is taught; as the trader goes with the flow and marks "
              "blocks on both sides, the put is played as the mirror. The daily high and low are marked in the video but not used that day, so they play no part. The strike was the "
              "23,800 call without a rule: ATM of this week. When the minute that reaches the level ends less than 5 points from the stop or the target, nothing is bought. Hours "
              "(9:20 to 14:45) and two trades a day are ours.")
def _(D, Q):
    out = {}
    for s in (1, -1):
        for m, lv, top in _ote(D, Q, s):
            st, tg = lv - s * Q["sl"], lv + s * min(s * (top - lv) - 3.0, Q["far"]); c = float(D.Cf[m])
            if s * (c - st) >= 5 and s * (tg - c) >= 5: out.setdefault((m, s), I(D, s, m, st, tgt=tg, ptgt_pts=30.0, tag="0.786 pullback after the structure shift"))
    return [out[k] for k in sorted(out)]


# ------------------------------------------------------------------------------------------------------ R1-228-2 and R1-228-3
def _zone_list(D, s):
    """the 15-minute demand (s 1) / supply (s -1) zones of the last five days and today -> [(low, high, index of the first 3-minute candle after it was made)]"""
    A, B = P.hist(D, 15), P.hist(D, 3); i = P.at(A, 374); out = []
    for lo, hi, q in P.zones(A, i, s, fresh=False):
        d = A.day[q]; out.append((lo, hi, int(np.searchsorted(-B.day, -d)) + 5 * (q - int(np.searchsorted(-A.day, -d)) + 1)))
    return out


def _far_zone(D, m, s, r):
    """the target: the near edge of the next opposite zone when it lies at least three times the risk r and at most an average day's range away, else three times the risk"""
    A = P.hist(D, 15); c = float(D.Cf[m]); z = [s * ((lo if s > 0 else hi) - c) for lo, hi, q in P.zones(A, P.at(A, m), -s)]; z = [x for x in z if 3 * r <= x <= P.adr(D)]
    return c + s * (min(z) if z else 3 * r)


@strat("R1-228-2", "Three wicks into a demand or supply zone, buy the close back out of it, 1:3", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", wick=.33, longer=1.5),
       notes="Demand and supply zones come from the 15-minute NIFTY chart, the entry from 3-minute candles. The first touch of a zone is never traded. The price has to come into a "
             "demand zone at least three times, leave a lower wick each time and go back up without closing below the zone; when a candle then closes above the zone after the "
             "third wick, the ATM call is bought. A fourth or fifth test counts as well. The stop is just under the lowest of these wicks, the target is the next supply zone when "
             "that is at least three times the risk away, otherwise three times the risk. The mirror at a supply zone buys the put. Two or three trades a day are enough for the "
             "trader: three at most here, out at 15:15.",
       filled="The video names no market and no option: the rule is played on NIFTY and the ATM option of this week is bought. The timeframe is not stated: 15 minutes for the zones "
              "and 3 minutes for a scalp's entry. The zones were drawn by hand: here 1 to 4 small candles left by a strong one, in the last five days. A wick counts when it is at "
              "least a third of its candle; for the consistent length the trader asks for, the last wick may be at most 1.5 times the average of those before (getting shorter is "
              "fine, as they say). A test ends when a whole candle stands clear of the zone again. The buffer under the wicks is 3 points, the stop 10 to 40 points in all. A next "
              "zone farther away than an average day's range is not used as a target. The supply side is only named: it is the mirror. Hours (9:20 to 14:45) are ours.")
def _(D, Q):
    H = P.hist(D, 3); out = {}; a, z = H.today("09:20", "14:45")[:1], H.today("09:20", "14:45")[-1:]
    if not a: return []
    for s in (1, -1):
        h, l, c, o = (H.h, H.l, H.c, H.o) if s > 0 else (-H.l, -H.h, -H.c, -H.o)
        for x, y, i0 in _zone_list(D, s):
            lo, hi = (x, y) if s > 0 else (-y, -x); W, now, back = [], None, True      # W: (length, low) of the wick of every finished visit; now: the visit that is running
            for i in range(i0, z[0] + 1):
                if not c[i] >= lo: break                                       # the zone is broken
                if l[i] <= hi:                                                 # in the zone
                    if back: now, back, said = None, False, False
                    w = min(o[i], c[i]) - l[i]
                    if w >= Q["wick"] * (h[i] - l[i]) and w > 0 and (now is None or l[i] < now[1]): now = (w, l[i])
                elif not back: back = True
                if now is not None and c[i] > hi and not said:                 # a wick was made and the candle closes out of the zone
                    said = True; W.append(now)
                    if len(W) >= 3 and i >= a[0] and now[0] <= Q["longer"] * np.mean([v[0] for v in W[:-1]]):
                        m = int(H.m[i]); st = P.stop_by(D, s, m, s * (min(v[1] for v in W) - 2.0)); out.setdefault((m, s), I(D, s, m, st, tgt=_far_zone(D, m, s, abs(D.Cf[m] - st)), tag=f"{len(W)} wicks into the zone"))
    return [out[k] for k in sorted(out)]


@strat("R1-228-3", "Price crosses its 8 EMA inside a demand or supply zone, second lot at the EMA, 1:3", "buy",
       P=dict(maxn=6, t0="09:20", t1="14:45", first=3, near=.0004),
       notes="3-minute NIFTY with its 8 EMA, inside the demand and supply zones of the 15-minute chart. When the price has come into a demand zone and a candle closes back above "
             "the 8 EMA, with the crossing inside the zone or right next to it, the ATM call is bought at once. If the price later comes back to the EMA and closes above it again "
             "while the zone holds, a second lot is added. Both lots have the same stop just under the zone's low and the same target: the next supply zone when it is at least "
             "three times the risk away, otherwise three times the risk. The mirror at a supply zone buys the put. At most three such trades a day, each with one added lot; out at "
             "15:15.",
       filled="The video names no market and no option: the rule is played on NIFTY and the ATM option of this week is bought. The timeframe is not stated: 15 minutes for the zones "
              "and 3 minutes for a scalp's entry. The zones were drawn by hand: here 1 to 4 small candles left by a strong one, in the last five days, that no candle has closed "
              "through. Right next to the zone means within 0.04% (about 10 points) of its edge. Of the two stops named, a little under the EMA or under the zone's low, the second "
              "is used, because both positions are to be closed when the zone breaks; it is 10 to 40 NIFTY points from the first entry. The second lot comes once a trade, on the "
              "first candle in the trade's direction that touches the EMA again. A next zone farther away than an average day's range is not used as a target. Hours (9:20 to 14:45) "
              "and three trades a day are ours, after their two or three trades a day.")
def _(D, Q):
    H, A = P.hist(D, 3), P.hist(D, 15); e = H.ind("ema", 8); cand = []; out = []; near = Q["near"]; day = H.today("09:20", "14:45")
    for i in day:
        s = 1 if H.c[i] > e[i] and H.c[i - 1] <= e[i - 1] else -1 if H.c[i] < e[i] and H.c[i - 1] >= e[i - 1] else 0
        if not s: continue
        far = float(H.l[i - 2:i + 1].min() if s > 0 else H.h[i - 2:i + 1].max())
        for lo, hi, q in P.zones(A, P.at(A, int(H.m[i - 1])), s):
            edge, end = (hi, lo) if s > 0 else (lo, hi); tol = near * edge
            if s * (far - edge) <= 0 and s * (e[i] - edge) <= tol and s * (min(H.c[i], H.c[i - 1]) - end if s > 0 else max(H.c[i], H.c[i - 1]) - end) >= 0: cand.append((i, s, end)); break
    free, n = -1, 0
    for i, s, end in cand:
        m = int(H.m[i])
        if m <= free or n >= Q["first"]: continue
        st = P.stop_by(D, s, m, end - s * 2.0); tg = _far_zone(D, m, s, abs(D.Cf[m] - st)); n += 1; out.append(I(D, s, m, st, tgt=tg, tag="8 EMA crossed in the zone"))
        with np.errstate(invalid="ignore"): f = np.flatnonzero((s * (D.L if s > 0 else D.H)[m + 1:] <= s * st) | (s * (D.H if s > 0 else D.L)[m + 1:] >= s * tg))
        free = m + 1 + int(f[0]) if len(f) else 375
        for x in day:                                                          # scale in: the first candle that comes back to the EMA and closes on the right side of it
            if x > i + 1 and H.m[x] < free and s * ((H.l[x] if s > 0 else H.h[x]) - e[x]) <= near * e[x] and s * (H.c[x] - e[x]) > 0 and P.color(H, x) == s and s * (tg - H.c[x]) > 0:
                out.append(I(D, s, int(H.m[x]), st, tgt=tg, overlap=True, tag="second lot at the 8 EMA")); break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-238
@strat("R1-238", "First minute's Fibonacci 50% level broken after support at the first 15-minute low", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", near=.0003, sweep=.001, k=2),
       notes="The 50 to 60% Fibonacci zone of NIFTY's first 1-minute candle is marked, and after fifteen minutes the high and low of the first 15-minute candle. Then on 1-minute "
             "candles: the price comes down to that low and holds (a dip just below it or a hammer is only a warning), goes up, falls back and finds support a second time, higher "
             "than before. When a strong green candle then closes above the zone and above the average price of the day (VWAP), the ATM call is bought at its close. Stop under the "
             "50% level, 20 to 25 NIFTY points; target the first 15-minute high. The mirror: turned back twice at the first 15-minute high, then a strong red candle closes under "
             "the zone and VWAP: buy the put, target the 15-minute low. No trade when the price never comes to the level; at most two a day, the second only after a new test of a "
             "level. Out at 15:15.",
       filled="The video names no option: the ATM option of this week is bought. The put side gets only one sentence and is played as the exact mirror. Support is judged by eye "
              "there: here the price must come within 0.03% (about 7 points) of the level and may go at most 0.1% (about 25 points) past it, and a second 1-minute turning point "
              "must form above the first low. A strong candle has a body of at least 60% of its range and at least average size. The 60% line lies on the pullback side of the first "
              "candle, and the zone's far edge has to be passed. NIFTY has no volume, so its plain average price of the day stands in for VWAP; it is read on the 1-minute close "
              "instead of first on 5 minutes. A target less than 5 points away is not traded. The 9 and 20 EMA are optional and come without a rule: left out, as are news and RBI "
              "days, on which the trader expects less. Signals from 9:30 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); a = H.off; vw = vwap_arr(D); hi15, lo15 = P.first_range(D, 15); r = D.H[0] - D.L[0]; out = []
    if not (r > 0 and hi15 > lo15): return []
    half = (D.H[0] + D.L[0]) / 2; six = D.H[0] - .6 * r if D.C[0] >= D.O[0] else D.L[0] + .6 * r      # the 50 and 60% pullback of the first 1-minute candle
    for s in (1, -1):
        base, tgt = (lo15, hi15) if s > 0 else (hi15, lo15); line = max(half, six) if s > 0 else min(half, six); far = s * (H.l if s > 0 else H.h)
        x, t = np.inf, None                                                    # the lowest price since 9:30 or since the last signal (turned over for the put), and its candle
        for i in H.today("09:30", "14:45"):
            m = int(H.m[i])
            if far[i] < x: x, t = float(far[i]), i
            if x < s * base - Q["sweep"] * base: break                         # the level did not hold
            if x > s * base + Q["near"] * base: continue                       # it has not been reached
            now, old = s * max(s * line, s * vw[m]), s * max(s * line, s * vw[m - 1])
            if not (s * (H.c[i] - now) > 0 and s * (H.c[i - 1] - old) <= 0 and P.strong(H, i) == s and s * (tgt - H.c[i]) >= 5): continue
            if any(j > t + Q["k"] and s * p > x for j, p in P.last_swings(H, i, -s, 40, Q["k"], today=True)):      # the pullback: a second, higher support
                out.append(I(D, s, m, P.stop_by(D, s, m, half, least=20, most=25), tgt=float(tgt), tag="50% level and VWAP broken")); x, t = np.inf, None      # then the level has to be tested again
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-246
@strat("R1-246", "1-minute scalp: counter candle fails at the 20 average or trend line, its other end breaks", "buy",
       P=dict(maxn=3, t0="09:30", t1="14:45", near=.0002, wait=3),
       notes="The pattern is read on 5-minute NIFTY, the trade is taken on 1-minute candles, and not in the first 15 minutes. When the 5-minute turning points rise (higher highs "
             "and higher lows), the rule waits for a pullback to the 20 average or to the rising trend line of the 1-minute chart. A red candle there that cannot break the low of "
             "the candle before it shows that the sellers fail; a close above its high within three candles buys the ATM call. The stop is under the last swing low. Half is sold "
             "where the market turned down before, the other half at the next such place. The mirror in a falling pattern buys the put. At most three trades a day, out at 15:15.",
       filled="The video names no market and no option: the rule is played on NIFTY and the ATM option of this week is bought. Much is only pointed at on the screen, so the numbers "
              "are ours: the pattern is the last two highs and lows of the 5-minute chart (two candles on each side), the trend line runs through the last two 1-minute turning "
              "points, near means within 0.02% (about 5 points) of the simple 20 average or the line with a close on its right side, and the stop is 10 to 40 NIFTY points. The "
              "places where the market turned before are 5-minute turning points of the last five days, the first at least as far away as the stop; without one, twice the risk, and "
              "the second half goes one risk further. The trader waits 5 to 15 minutes in the morning: 15 is used. The trailing promised at the start is never explained, and the "
              "remark that a rise is more likely after a big fall is not a rule: both are left out. Hours (to 14:45) and three trades a day are ours.")
def _(D, Q):
    H, F = P.hist(D, 1, 2), P.hist(D, 5); ma = H.ind("sma", 20); out = []
    turns = {s: [(known, p) for a, p, q, known in P.swings(F, 2) if q == s] for s in (1, -1)}; pattern = {}
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i]); z = P.at(F, m)
        if z not in pattern: pattern[z] = P.structure(F, z)                     # the pattern on 5 minutes: highs and lows both rising (falling)
        s = pattern[z]
        if not s: continue
        far, near = (H.l, H.h) if s > 0 else (H.h, H.l)
        for r in range(i - 1, i - 1 - Q["wait"], -1):
            if P.color(H, r) != -s or s * (far[r] - far[r - 1]) < 0: continue       # a candle against the move that cannot break the low (high) before it
            if not (s * (H.c[i] - near[r]) > 0 and all(s * (H.c[x] - near[r]) <= 0 and s * (far[x] - far[r]) >= 0 for x in range(r + 1, i))): continue
            t = P.trendline(H, r, -s, 3, rise=s > 0)
            if not any(abs(far[r] - v) <= Q["near"] * v and s * (H.c[r] - v) >= 0 for v in [ma[r]] + ([t[0]] if t else [])): continue
            L = P.last_swings(H, i, -s, 1, 2); end = s * min(s * (far[r - 1:i + 1].min() if s > 0 else far[r - 1:i + 1].max()), s * L[0][1] if L else np.inf)
            st = P.stop_by(D, s, m, end); c = float(D.Cf[m]); k = abs(c - st); lv = sorted({s * p for known, p in turns[s] if known <= z and s * (p - c) >= k})
            one = lv[0] if lv else s * c + 2 * k; two = next((x for x in lv if x >= one + .5 * k), one + k)
            out.append(I(D, s, m, st, tgt=s * one, itgt2=s * two, tag="counter candle failed at the 20 average or line")); break
    return out
