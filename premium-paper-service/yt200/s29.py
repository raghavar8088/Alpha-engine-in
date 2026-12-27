"""Coder 29: R2-064 R2-111-1 R2-117 R2-188 R2-201 R2-236-1 R2-236-2 (a swept order block with a gap, the quiet expiry afternoon, a doji on a pullback's
trend line, three drives, the 9/20 EMA cross, MACD far from zero on 5 minutes and on the daily chart)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, sig_from


def _first(x, a, b):
    """the first minute in a .. b at which the bool array x is True, or None"""
    f = np.flatnonzero(x[a:b + 1]); return a + int(f[0]) if len(f) else None


# ------------------------------------------------------------------------------------------------------ R2-064
def _turns(D, nd=20, k=3, tol=.0008):
    """the prices at which NIFTY's hourly candles turned in the last nd sessions; turns closer together than tol are one line"""
    H = P.hist(D, 60, nd); out = []
    for v in sorted(p for a, p, q, known in P.swings(H, k) if known < H.off):
        if out and v - out[-1][-1] <= tol * v: out[-1].append(v)
        else: out.append([v])
    return [float(np.mean(g)) for g in out]


@strat("R2-064", "Swept order block with a fair value gap at an hourly level, entry at its midline", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, buf=20.0, back=6),
       notes="The prices at which NIFTY's 1-hour candles turned in the last 20 sessions are the key levels. On 5 minutes a candle runs through such a level to the "
             "lowest point of the fall; if the price comes back above the level and the low of the third candle stays above the high of that first one (a gap), the "
             "first candle is the order block. When NIFTY returns to the middle of the block the ATM call is bought, with the stop 20 points under the block and a "
             "target of twice the distance to the stop. The mirror above a level buys the put. A block that forms where an earlier one is being tested again is only "
             "a reaction and is skipped.",
       filled="The levels and the trend are marked by eye: here a level is an hourly high or low that beats the three candles on each side, and the trend is read from "
              "the last two hourly swing highs and lows. In a sideways trend the trader takes both sides; in a clear one only its own side is traded (they imply it). They want a "
              "small target in a sideways trend but give no number and still use 1:2 on the sideways day shown: always 1:2. Ours: the candle must be the "
              "extreme of the half hour before it, a block counts for the day it formed on, ATM strike of this week, entries 9:20 to 14:45, two trades a day, out at 15:15.")
def _(D, Q):
    H, X, LV, n, out, old = P.hist(D, 5), P.hist(D, 60, 20), _turns(D), Q["back"], [], {1: [], -1: []}
    for q in H.today("09:29", "14:40"):
        j = q - 2; lo, hi = float(H.l[j]), float(H.h[j])
        if j < H.off or j < n: continue
        for s, gap, far in ((1, H.l[q] > hi, lo <= np.nanmin(H.l[j - n:q + 1])), (-1, H.h[q] < lo, hi >= np.nanmax(H.h[j - n:q + 1]))):
            if not (gap and far): continue
            tip, w = (lo if s > 0 else hi), H.c[j - n:j]
            lv = [v for v in LV if s * (v - tip) > 0 and s * (H.c[q] - v) > 0 and (s * (w - v) > 0).any()]
            if not lv: continue
            again = any(a <= hi and lo <= b for a, b in old[s])                # it lies in an earlier block: a reaction to that one
            old[s].append((lo - (Q["buf"] if s > 0 else 0), hi + (Q["buf"] if s < 0 else 0)))
            m0 = int(H.m[q])
            if again or P.structure(X, P.at(X, m0), 2) == -s: continue
            mid, stop = (lo + hi) / 2, tip - s * Q["buf"]
            with np.errstate(invalid="ignore"): m = _first(D.L <= mid if s > 0 else D.H >= mid, m0 + 1, T("14:45"))
            if m is not None and s * (D.Cf[m] - stop) >= 2: out.append(I(D, s, m, stop, rr=Q["rr_t"], ref=mid, tag=f"order block at {lv[0]:.0f}"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-111-1
@strat("R2-111-1", "Quiet expiry day after 2 pm: nearest OTM option before a tested level breaks", "buy",
       P=dict(strike="sig", days="exp_only", maxn=1, t0="13:59", t1="14:45", quiet=.01, near=.001, tests=2),
       notes="Expiry day only, from 2 pm, and only if NIFTY has moved less than 1% from its open until then. In a wider up trend, when the day's high has turned the "
             "price back at least twice and a 5-minute candle rises towards it again and closes within 0.1% under it, the nearest out-of-the-money call beyond that "
             "level is bought before the break. It is sold as soon as NIFTY reaches the strike, so that the option has become at the money. The mirror at the day's "
             "low in a down trend buys the put. It is a rare trade: a few a month at most.",
       filled="No stop is given: the trader only uses money that may be lost completely, so the whole premium is the risk and what is left is sold at 15:15. The put "
              "side is not shown: the mirror is played. Which level is likely to break is judged by eye: here the day's high (low) with at least two earlier turns "
              "within 0.1% of it. The wider trend is yesterday's close above or below its 20-day EMA. The trader measures the 1% from the open to the high; here "
              "neither the high nor the low may be 1% away. 'No news or event' is not checked, as no calendar is recorded. Ours: entries until 14:45, one trade a "
              "day.")
def _(D, Q):
    a = T("14:00"); h, l = D.H[:a], D.L[:a]; s = P.day_view(D); H = P.hist(D, 5); out = []
    if D.upto < a - 1 or not s or not np.isfinite(h).any() or max(np.nanmax(h) / D.open - 1, 1 - np.nanmin(l) / D.open) >= Q["quiet"]: return []
    for i in H.today("13:59", "14:45"):
        x = H.h[H.off:i] if s > 0 else H.l[H.off:i]; lv = float(np.nanmax(x) if s > 0 else np.nanmin(x)); c = float(H.c[i]); t = Q["near"] * lv
        n = sum(abs(p - lv) <= t for _, p in P.last_swings(H, i, s, 20, 2, today=True))
        if n < Q["tests"] or not 0 < s * (lv - c) <= t or s * (H.c[i] - H.c[i - 1]) <= 0: continue
        K = int(np.ceil(lv / 50) if s > 0 else np.floor(lv / 50)) * 50
        if s * (K - c) < 5: K += s * 50
        if D.quoted(s, K, int(H.m[i]), 0): out.append(I(D, s, int(H.m[i]), tgt=float(K), K=K, e=0, tag=f"{lv:.0f} tested {n} times"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-117
@strat("R2-117", "Failed morning break, slow bounce: doji on the trend line, its low breaks", "buy",
       P=dict(strike="itm1", maxn=2, t0="09:30", t1="14:45", rr_t=3.0, share=.35, tol=.0006, wait=15),
       notes="5-minute NIFTY inside yesterday's range: in the morning the price broke above a level, could not hold it and then also broke the low of the day's "
             "first candle. The slow bounce that follows draws a rising trend line. When a doji-like candle forms on that line, the put is bought once NIFTY trades "
             "under the doji's low and under the line, never before, with the stop at a NIFTY level just above the doji. The target is three times the risk; once "
             "the day's low (the trader's second target) is reached and the gain is at least the risk, the stop goes to cost. The mirror after a failed break down "
             "buys the call.",
       filled="The video is one live put trade; the call side is not taught, so its mirror is played. The chart is not stated: 5 minutes. The line is drawn by hand: here it joins the last two "
              "swing lows made after the first candle's low broke. The level lost in the morning, 26,000 that day, is any of yesterday's levels, 15-minute turning points or "
              "round hundreds. Ours: a doji has a body of at most 35% of its range and lies within 0.06% of the line, its low must break within 15 minutes, and "
              "the stop is 10 to 40 points away (20 in the video). The strike is one in the money, as bought (26,000 put near 25,930), this week's. The trader left early because "
              "the premium moved slowly: that has no rule and is left out. Signals until 14:45, two trades a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); f = H.off; out = []; LV = None
    if not np.isfinite(H.c[f] if H.n else np.nan): return []
    for i in H.today("09:34", "14:40"):
        if not P.doji(H, i, Q["share"]) or not D.PL < H.c[i] < D.PH: continue
        for s in (-1, 1):
            z = P.trendline(H, i, s, 2, rise=s < 0)
            if z is None: continue
            y = s * (H.h[f:i] if s > 0 else H.l[f:i]); b = np.flatnonzero(y[1:] > y[0]); L = P.last_swings(H, i, s, 2, 2)
            if not len(b) or L[1][0] < f + 1 + int(b[0]) or abs((H.l[i] if s < 0 else H.h[i]) - z[0]) > Q["tol"] * z[0]: continue
            if LV is None: LV = P.sr(D, 4, own=False)
            top = float(np.nanmax(H.h[f:i]) if s < 0 else np.nanmin(H.l[f:i]))
            if not any(s * (D.open - v) > 0 and s * (v - top) > 0 and s * (H.c[i] - v) > 0 for v in LV): continue      # no level broken and lost
            m0, far = int(H.m[i]), float(H.h[i] if s < 0 else H.l[i]); lv = min(float(H.l[i]), z[0] + z[1]) if s < 0 else max(float(H.h[i]), z[0] + z[1])
            with np.errstate(invalid="ignore"): go, no = (D.L < lv, D.H > far) if s < 0 else (D.H > lv, D.L < far)
            m = _first(go | no, m0 + 1, min(m0 + Q["wait"], T("14:45")))
            if m is None or not go[m]: continue                               # not broken in time, or the doji's other end went first
            st = P.stop_by(D, s, m, far); r = abs(lv - st); low = float(np.nanmin(D.L[:m0 + 1]) if s < 0 else np.nanmax(D.H[:m0 + 1]))
            if s * (lv - st) > 0 and s * (lv + s * Q["rr_t"] * r - D.Cf[m]) > 1:
                out.append(I(D, s, m, st, rr=Q["rr_t"], ref=lv, ibe=max(1.0, s * (low - lv) / r), tag="doji on the trend line broken"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-188
def _ahead(H, i, s, px, n=3, apart=.0004):
    """the next n earlier swing highs (s 1) / lows (s -1) beyond px that no later candle up to i has passed, nearest first; closer than `apart` = one level"""
    out = []; best = px
    for a, p in P.last_swings(H, i, s, 400, 3):
        if s * (p - best) > (apart * p if out else 0):
            out.append(p); best = p
            if len(out) == n: break
    return out


def _peak(x, a, b):
    """the last swing high of x between candles a and b (above the two candles on each side), or the highest one if there is none"""
    for q in range(b - 2, a, -1):
        if x[q] > x[max(q - 2, 0):q].max() and x[q] >= x[q + 1:q + 3].max(): return float(x[q])
    return float(x[a:b].max())


@strat("R2-188", "Three drive: two stop hunts, then a structure break, half booked at the last high", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", near=.0006, back=2, look=60, bounce=1.5),
       notes="On 1-minute NIFTY a low is made, the price bounces, dips just under that low and closes back above it at once (first stop hunt), then bounces and does "
             "the same under the new low (second stop hunt): three lows close together. When a candle then closes above the last swing high of the final leg down "
             "and the next one does not fall back, the ATM call is bought, with the stop under the third low. The next earlier highs are the targets: half is sold "
             "at the first that pays at least 1:1 and the stop goes to cost, the rest at the high after it. If neither of the next two highs pays 1:1 there is no "
             "trade. The mirror at three highs buys the put.",
       filled="The video names no option: the ATM option is bought. Any chart may be used; 1 minute is the one shown for day trades. 'Very close' lows: each hunt "
              "goes at most 0.06% (about 15 points) under the low before it and is closed back within two more candles; the three lows themselves are the support "
              "area. Between them the price must bounce by at least 1.5 average candles, within an hour each. Earlier highs within 0.04% (about 10 points) of each "
              "other are one target. In one example a quarter is kept after the second target; the book has two halves. The better entry on a pullback into the leg, "
              "and adding there, are left out: the trader also enters directly. Stop 10 to 40 points away, this week's expiry, 9:20 to 14:45, two trades a day, out "
              "at 15:15.")
def _(D, Q):
    H = P.hist(D, 1, 1); N = H.off + H.n; out = []; n, b = Q["look"], Q["back"]
    for a, p1, side, known in P.swings(H, 3):
        if a < H.off or known >= N: continue
        s = -side; lo, hi = (H.l, H.h) if s > 0 else (-H.h, -H.l); c = s * H.c; p = s * p1; tol = Q["near"] * abs(p1); up = Q["bounce"] * H.atr(a)
        def hunt(i0, lv):
            """the first dip under lv from candle i0 on: (its first candle, the one that closes back above, its low), None if it is a true break"""
            with np.errstate(invalid="ignore"):
                x = _first(lo < lv, i0, min(i0 + n, N - 1)); r = None if x is None else _first(c > lv, x, min(x + b, N - 1))
            if r is None: return None
            q = float(lo[x:r + 1].min()); return (x, r, q) if lv - q <= tol else None
        one = hunt(known + 1, p)
        if one is None or not np.nanmax(hi[a:one[0] + 1]) - p >= up: continue
        two = hunt(one[1] + 1, one[2])
        if two is None or not np.nanmax(hi[one[1]:two[0] + 1]) - one[2] >= up: continue
        lv = _peak(hi, one[1], two[0])
        with np.errstate(invalid="ignore"): j, d = _first(c > lv, two[1], min(two[1] + n, N - 2)), _first(lo < two[2], two[1] + 1, N - 1)
        if j is None or (d is not None and d <= j + 1) or not c[j + 1] > lv: continue                 # no break, a fourth low, or an immediate fake-out
        m = int(H.m[j + 1])
        if m > T("14:45") or m < T("09:20"): continue
        st = P.stop_by(D, s, m, s * two[2]); ref = float(D.Cf[m]); r = abs(ref - st); A = _ahead(H, j + 1, s, ref); g = next((x for x in A[:2] if s * (x - ref) >= r), None)
        if g is None: continue
        z = A[A.index(g) + 1:]; out.append(I(D, s, m, st, tgt=g, itgt2=z[0] if z else None, ibe=s * (g - ref) / r, tag="three drives, structure broken"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-201
@strat("R2-201", "9/20 EMA crossover on 5 minutes, out at 1:2 or on the reverse cross", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="5-minute NIFTY with the 9 and the 20 EMA. When the 9 EMA crosses above the 20 EMA the ATM call is bought as the crossing candle closes, that is at the start of the "
             "next one; a cross below buys the ATM put. The stop is the low (for puts the high) of the biggest candle beside the entry. The trade is left at twice the risk, or "
             "on the reverse cross of the two averages if that comes first.",
       filled="The video names no option: the ATM option is bought. The trader teaches the same cross on 1 minute for scalps of up to an hour, on 5 minutes for intraday trades, on 15 "
              "minutes and 1 hour for trades carried over days: the intraday chart is played. The biggest candle beside the entry is the largest of the crossing candle and the "
              "two before it, with the stop 10 to 40 points away; the nearby support, which they also allow, is not used. RSI is called optional and has no rule: left out. Ours: "
              "this week's expiry, 9:20 to 14:45, two trades a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); a, b = H.ind("ema", 9), H.ind("ema", 20); f = H.off; out = []
    with np.errstate(invalid="ignore"): ex = {s: sig_from(D, 5, s * (a[f:] - b[f:]) < 0) for s in (1, -1)}
    for i in H.today("09:19", "14:45"):
        s = P.cross(a, b, i)
        if not s: continue
        j = max((i, i - 1, i - 2), key=lambda q: P.rng(H, q)); m = int(H.m[i])
        out.append(I(D, s, m, P.stop_by(D, s, m, float(H.l[j] if s > 0 else H.h[j])), rr=Q["rr_t"], sig=ex[s], tag="9 EMA above the 20" if s > 0 else "9 EMA below the 20"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-236-1
@strat("R2-236-1", "5-minute MACD cross beyond 30 from zero, confirmed by a close through the 9 EMA", "buy",
       P=dict(maxn=1, t0="09:45", t1="14:30", far=30.0, alone=4, biggap=.5),
       notes="5-minute NIFTY with MACD (12, 26, 9) and the 9 EMA, nothing before 9:45 or after 14:30. When MACD crosses above its signal line at least 30 under "
             "zero, the first green candle that closes above the 9 EMA while the histogram keeps growing buys the ATM call. The mirror, a cross down at least 30 "
             "above zero and a red candle closing under the 9 EMA, buys the put. The stop is just beyond the entry candle. Once the gain equals the risk (1:1) the "
             "trade is closed as soon as the histogram shrinks; while it still grows the trade is held on, at most to the next earlier resistance (support).",
       filled="The video names no option: the ATM option is bought. The target is once heard as '1:12', elsewhere as equal to the stop and then raised while the move "
              "goes on: 1:1 is used, and 'raised' is played with the histogram, whose lighter shade the trader calls the end of the momentum. If no earlier level is "
              "known ahead, three times the risk is the limit. They say 'the first 45 minutes' and 'before 9:45': the clock time is used. 30 is their strict number "
              "(25 at the least). Skipped as they say: a cross with another one in the 20 minutes before it, lines that ran side by side (the histogram never reached "
              "its average size in the 50 minutes before), a weak histogram (it must have climbed by its average size in three candles), and the first cross against "
              "a big gap (0.5% or more, our number). The 21 EMA and extra support levels, which they call optional, are left out. Stop 10 to 40 points, this week's "
              "expiry, one trade a day ('one is enough'), out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); line, _g, h = H.ind("macd", 12, 26, 9); e = H.ind("ema", 9); f = H.off; out = []; size = float(np.nanmean(np.abs(h[:f]))) if f else np.nan; seen = 0
    X = [q for q in range(f + 1, f + H.n) if np.isfinite(h[q]) and h[q] * h[q - 1] <= 0 and h[q] != 0 and h[q] * h[q - 1] != 0]
    if np.isfinite(h[f]) and h[f] * h[f - 1] < 0: X.insert(0, f)
    with np.errstate(invalid="ignore"):
        fade = {s: np.array([q >= 4 and bool(s * (h[f + (q + 1) // 5 - 1] - h[f + (q + 1) // 5 - 2]) < 0) for q in range(375)]) for s in (1, -1)}
    for x in X:
        s = 1 if h[x] > 0 else -1; seen += 1
        if not T("09:45") <= H.m[x] <= T("14:30") or -s * line[x] < Q["far"]: continue
        if any(h[q] * h[q - 1] < 0 for q in range(x - Q["alone"], x)) or not np.nanmax(np.abs(h[x - 10:x])) >= size: continue
        if seen == 1 and abs(D.gap) >= Q["biggap"] and s * D.gap < 0: continue
        for i in range(x, f + H.n):
            if not (np.isfinite(h[i]) and s * h[i] > 0 and s * (h[i] - h[i - 1]) > 0) or H.m[i] > T("14:30"): break
            if s * (H.c[i] - e[i]) > 0 and P.color(H, i) == s and s * (h[i] - h[i - 3]) >= size:
                m = int(H.m[i]); st = P.stop_by(D, s, m, float(H.l[i] if s > 0 else H.h[i])); c = float(D.Cf[m]); r = abs(c - st); lv = P.around(P.sr(D, m), c, r)[0 if s > 0 else 1]
                with np.errstate(invalid="ignore"): got = np.maximum.accumulate(np.concatenate([np.zeros(m + 1, bool), (D.H[m + 1:] >= c + r) if s > 0 else (D.L[m + 1:] <= c - r)]))
                out.append(I(D, s, m, st, tgt=lv if lv == lv else c + s * 3 * r, sig=got & fade[s], tag=f"MACD cross at {line[x]:.0f}")); break
    return out


# ------------------------------------------------------------------------------------------------------ R2-236-2
def _daily_macd(D):
    """(histogram, MACD line, 200-day EMA, daily candles) of the finished days, yesterday last"""
    if "s29d" not in D._oc:
        dd = E.daily_all()[:D.ix]; a, _g, h = E.macd(dd[:, 3], 12, 26, 9); D._oc["s29d"] = (h, a, E.ema(dd[:, 3], 200), dd)
    return D._oc["s29d"]


def _weaker(D, Q, pos, m):
    """on a later morning: the daily histogram shrank yesterday"""
    if pos.days < 1 or m < 4: return None
    h = _daily_macd(D)[0]; return "the daily histogram shrinks" if pos.s * (h[-1] - h[-2]) < 0 else None


@strat("R2-236-2", "Daily MACD cross at the 200-day average, held for days", "buy",
       P=dict(expiry="next", maxn=1, t0="09:19", t1="14:45", tol=.01, touch=5, alone=4), manage=_weaker,
       notes="Daily NIFTY with MACD (12, 26, 9) and the 200-day EMA, a rare trade: a few a year. Call: MACD has crossed above its signal line under zero; if the "
             "price touched the 200-day line in the last five days and closed above it, next week's ATM call is bought the morning after the cross, and if it is "
             "still below, only when a 5-minute candle closes above the line. Put: MACD has crossed down above zero, and the put is bought only when a 5-minute "
             "candle closes below the 200-day line, or the morning after the cross if the price was turned back under it. The target equals the stop (1:1). The "
             "trade is left earlier, the next morning, once the daily histogram shrinks, and after five sessions or on the expiry day at the latest.",
       filled="The video names no option: next week's ATM option is bought and held for up to five sessions. Two entries are shown, the bounce for a rise and the break for a fall; the other "
              "two are their mirrors, as the 200-day line takes the place the 9 EMA has on the 5-minute chart. No stop is given for this version: here just beyond the last daily "
              "candle, 80 to 300 points away. Shown on Bank Nifty, where a cross beyond -200 is 'better' (about -90 on NIFTY): a wish and not a must, so any cross on the right side of "
              "zero counts. 'Touched' means within 1% of the line. A break counts only while the histogram grows, as in the example. A cross with another one in the four "
              "days before it is skipped, as the trader says; a choppy, wave-like MACD is judged by that alone. The line is the exponential one from the trader's chart.")
def _(D, Q):
    h, a, e, dd = _daily_macd(D); n = len(h)
    if n < 220 or not np.isfinite(e[-1]): return []
    q = next((q for q in range(n - 1, n - 60, -1) if h[q] * h[q - 1] < 0), None)               # the last cross of the two lines
    if q is None or any(h[k] * h[k - 1] < 0 for k in range(q - Q["alone"], q)): return []
    s = 1 if h[q] > 0 else -1; y = dd[-1]; far = float(y[2] if s > 0 else y[1]); kw = dict(rr=1.0, carry=5, x_next="15:15")
    if s * a[q] >= 0: return []                                                                # under zero for a rise, above it for a fall
    if s * (y[3] - e[-1]) > 0:                                                                 # on the trade's side of the line: only as a bounce, right after the cross
        k = Q["touch"]; near = dd[-k:, 2] <= e[-k:] * (1 + Q["tol"]) if s > 0 else dd[-k:, 1] >= e[-k:] * (1 - Q["tol"])
        m = T("09:20") - 1
        return [I(D, s, m, P.stop_by(D, s, m, far, least=80, most=300), tag="turned at the 200-day line", **kw)] if q == n - 1 and near.any() else []
    if s * (h[-1] - h[-2]) <= 0 or (s * (dd[q:, 3] - e[q:]) > 0).any(): return []              # no growing strength, or it was through the line before
    i = P.break_at(P.hist(D, 5), float(e[-1]), s, P.hist(D, 5).today("09:19", "14:45"))
    if i is None: return []
    m = int(P.hist(D, 5).m[i]); return [I(D, s, m, P.stop_by(D, s, m, far, least=80, most=300), tag="through the 200-day line", **kw)]
