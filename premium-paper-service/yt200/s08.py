"""Coder 8: R1-270 R2-001 R2-007 R2-009 R2-015 R2-033 R2-042 (first candles, an envelope, averages, Fibonacci and price-gap rules on NIFTY's own chart; all buy options)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, touch_after


@strat("R1-270", "First three 5-minute candles breakout, target one range width", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", inside=2.0),
       notes="On 5-minute candles the high and low of the day's first three (9:15 to 9:30) are the range. The first candle that closes above it buys the ATM "
             "call, the first that closes below it buys the ATM put. The stop is the other side of the range; the target is the range's own width, measured "
             "from the border that broke, and twice that width when the second and third candle both lie inside the first. Anything still open is sold at 15:15.",
       filled="The video names no option: the ATM option of this week is bought. It draws the range on the NIFTY futures chart to see volume; here it is NIFTY's "
              "own chart, and volume is not used, as no rule is given for it. How the trader guesses the day's side from the first candles (heavy selling, "
              "confused or rising candles, the size of the gap) is talk without a rule and is left out: the break alone decides, as the trader also says. "
              "Not stated: the last entry (14:45), the time exit (15:15) and the trades a day (at most two: the first break of each side).")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; out = []
    if not np.isfinite(H.c[a:a + 3]).all(): return []
    hi, lo = float(H.h[a:a + 3].max()), float(H.l[a:a + 3].min())
    inside = H.h[a + 1:a + 3].max() <= H.h[a] and H.l[a + 1:a + 3].min() >= H.l[a]; w = (Q["inside"] if inside else 1.0) * (hi - lo)
    idx = H.today("09:31", "14:45")
    for s, edge, far in ((1, hi, lo), (-1, lo, hi)):
        i = P.break_at(H, edge, s, idx)
        if i is None: continue
        m = int(H.m[i]); tgt = edge + s * w
        if s * (tgt - D.Cf[m]) > 1: out.append(I(D, s, m, far, tgt=tgt, ref=edge, tag="range break, inside candles" if inside else "range break"))
    return sorted(out, key=lambda x: x["m"])


def _envelope(H, h=4.0, mult=2.5, n=499):
    """Nadaraya-Watson envelope without repainting: the Gaussian average of the closes up to each candle (weight exp(-k^2 / 2h^2) for the k-th candle
    back), minus / plus mult x the mean distance of the last n closes from it -> (lower, upper)"""
    key = ("nwe", h, mult, n)
    if key not in H._c:
        ok = np.isfinite(H.c); c = H.c[ok]; w = np.exp(-np.arange(500.0) ** 2 / (2 * h * h)); w = w[w > 1e-12]; lo, up = (np.full(len(H.c), np.nan) for _ in "ab")
        if len(c) >= len(w) + n:
            y = np.convolve(c, w)[:len(c)] / w.sum(); d = np.abs(c - y); d[:len(w) - 1] = 0.0; q = np.concatenate([[0.0], np.cumsum(d)])
            e = np.full(len(c), np.nan); e[n - 1:] = mult * (q[n:] - q[:-n]) / n; e[:len(w) + n - 2] = np.nan; lo[ok], up[ok] = y - e, y + e
        H._c[key] = lo, up
    return H._c[key]


@strat("R2-001", "1-minute envelope band bounce with a 200 EMA trend filter", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.0),
       notes="1-minute NIFTY with a 200 EMA and the Nadaraya-Watson envelope (bandwidth 4, multiplier 2.5, no repainting). Above the 200 EMA: once NIFTY has "
             "touched or broken the lower band, the first green candle that closes back above the band buys the ATM call. Below the 200 EMA the mirror buys "
             "the ATM put: the upper band is touched and a red candle closes back under it. Stop beyond that candle; target 1:2, or out as soon as NIFTY "
             "touches the opposite band.",
       filled="Rule one is spoken once as '20 EMA', but the average is set to 200 and every other mention says 200: 200 is used. The envelope is rebuilt from its "
              "public formula: a Gaussian average of the closes, plus and minus 2.5 times their mean distance from it over the last 499 candles. The video "
              "names no option: the ATM option of this week is bought. The stop is at least 10 NIFTY points from the price, since a 1-minute candle is often "
              "only a few points tall. Hours and trades a day are not stated: 9:20 to 14:45, out at 15:15, at most three. The 3- and 5-minute charts named in "
              "the description are not used.")
def _(D, Q):
    H = P.hist(D, 1); lo, up = _envelope(H); e = H.ind("ema", 200); a = H.off; day = H.today("09:15", "14:45"); start = T("09:20"); out = []
    with np.errstate(invalid="ignore"): leave = {1: H.h[a:] >= up[a:], -1: H.l[a:] <= lo[a:]}
    for s, x, band in ((1, H.l, lo), (-1, H.h, up)):
        touched = False
        for i in day:
            if not s * (H.c[i] - e[i]) > 0: touched = False; continue
            if s * (x[i] - band[i]) <= 0: touched = True
            if touched and P.color(H, i) == s and s * (H.c[i] - band[i]) > 0:
                touched = False; m = int(H.m[i])
                if m >= start: out.append(I(D, s, m, P.stop_by(D, s, m, x[i]), rr=Q["rr_t"], sig=leave[s], tag="band bounce"))
    return sorted(out, key=lambda z: z["m"])


@strat("R2-007", "9:30 candle close beyond the 10 and 20 EMA, 15 minutes", "buy",
       P=dict(maxn=2, t0="09:29", t1="14:45", far=64.0),
       notes="15-minute NIFTY with the 10 and 20 EMA. If the first candle, closed at 9:30, ends above both averages, the ATM call is bought; below both, the ATM put. "
             "Otherwise the next candle that comes from the averages and closes beyond both counts, also in the afternoon. The stop is the farther average (the "
             "lower one for a call, the upper one for a put). Half leaves at 1:1, then the stop goes to cost and the other half runs to 1:2; the rest is sold at "
             "15:15. When NIFTY opens far from the averages it must first come back to them. A second trade only after a losing first one.",
       filled="The video names no option: the ATM option of this week is bought. The stop is spoken as 'the upper average' for a sell and 'the lower one' for a buy: "
              "it is read at the signal candle's close, one point beyond the average and at least 10 points away. How far is too far is not said, and the index is "
              "not named, but its moves (stops of 28 to 100 points, runs of 400) are the size of Bank Nifty's: a stop of 140 points is called one to avoid there, "
              "64 on NIFTY. So a stop wider than 64 points is not taken, and an open more than 64 points from the nearer average waits for the way back. 1:1 is "
              "always booked and 1:2 comes 'by trailing': hence two halves. One trade a day is advised for the first month, two later: two. The last entry (14:45) "
              "is ours; the 2% limit for shares does not apply.")
def _(D, Q):
    H = P.hist(D, 15); e1, e2 = H.ind("ema", 10), H.ind("ema", 20); up, dn = np.fmax(e1, e2), np.fmin(e1, e2); y = H.off - 1; out = []
    near = not (D.open - up[y] > Q["far"] or dn[y] - D.open > Q["far"])
    for i in H.today("09:29", "14:45"):
        s = 1 if H.c[i] > up[i] else -1 if H.c[i] < dn[i] else 0; from_them = H.l[i] <= up[i] and H.h[i] >= dn[i]
        if not s or not (from_them or (near and i == H.off)): continue
        m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, dn[i] if s > 0 else up[i], most=300); r = abs(c - st)
        if r <= Q["far"]: out.append(I(D, s, m, st, pts=r, itgt2=c + s * 2 * r, ibe=1.0, max_wins=1, tag="close beyond both averages"))
    return out


@strat("R2-009", "Support above old resistance, triangle, Fibonacci 1.618 target", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", keep=.618, book=1.618),
       notes="5-minute NIFTY, its turning points marked as high A, low B, higher high C, low D. When D holds above A (the new support above the old resistance) and "
             "a lower high and a higher low follow, a triangle stands in a rising structure: the ATM call is bought once that second low is confirmed. The "
             "Fibonacci tool lies on the rise from B to C: the stop is its 61.8% line, the target its 1.618 extension, where everything is sold. The mirror "
             "(new resistance under the old support, then a triangle) buys the ATM put. The pattern comes on about one day in four.",
       filled="The entry candle is not spoken. The trader's own buy near 23,950 lies inside the triangle, under the 23,974 where it broke out: so it is bought when "
              "two candles have confirmed the triangle's second low, not at the break. The chart is not stated: 5 minutes; a turning point is a high or low beyond "
              "the two candles on each side. If the triangle has already dipped under the 61.8% line, the stop goes behind the old resistance, the line the "
              "trader watches next. The bearish side is not taught: the exact mirror is played. No strike is named: ATM of this week. Hours (9:20 to 14:45, out at "
              "15:15) and two trades a day are ours. Left out: the 1.272 line, which is only watched, the hedge of a bought future with a put, and the short after "
              "1.618, an aside.")
def _(D, Q):
    H = P.hist(D, 5); a, b = T("09:20"), T("14:45"); row = []; out = []
    for _, p, side, known in P.swings(H, 2):
        if row and row[-1][1] == side:                                        # two highs (lows) in a row: the farther one counts
            if side * (p - row[-1][0]) <= 0: continue
            row[-1] = (p, side)
        else: row.append((p, side))
        if known < H.off or len(row) < 6 or not a <= H.m[known] <= b: continue
        s = -side; A, B, C, low, high2, low2 = (x[0] for x in row[-6:]); line, tgt = B + Q["keep"] * (C - B), B + Q["book"] * (C - B)
        if not (s * (low - A) > 0 and s * (C - high2) > 0 and s * (low2 - low) > 0): continue
        m = int(H.m[known]); st = P.stop_by(D, s, m, line if s * (low - line) >= 0 else A, most=300)
        if s * (tgt - D.Cf[m]) > 1: out.append(I(D, s, m, st, tgt=tgt, tag="triangle over old resistance" if s > 0 else "triangle under old support"))
    return out


@strat("R2-015", "Fibonacci pullback on the first 1-minute candle", "buy",
       P=dict(maxn=2, t0="09:16", t1="09:55", tx="09:45"),
       notes="Fibonacci lines are laid on NIFTY's first 1-minute candle, from its start to its end. After a rising one, the first later candle that comes back into the "
             "0.5-0.618 zone and does not close through it buys the ATM call; if it does close through, the 0.786-0.886 zone is used the same way. A falling first "
             "candle buys the put. Shallow zone: once NIFTY has passed the first candle's end, out at the first candle of the other colour. Deep zone: out just "
             "before that end. All done by 9:45, no second trade after a win. On the first day of a new monthly series only the deep zone counts, after 9:30.",
       filled="The video names no option: the ATM option of this week is bought. The stop is spoken two ways, the wick of the candle that touched the zone ('at least') "
              "and the 0.618 line ('a little more'): the farther of the two is used (0.886 in the deep zone), one point beyond it and at least 10 points from the "
              "price. In the deep zone the trader books 'around or a little before' the first candle's end, or at once when a candle turns: here a tenth of the "
              "candle before its end, or at the first candle of the other colour once NIFTY has moved as far as the risk. 'Free by 9:45': last entry 9:40; on the "
              "first day of a monthly series last entry 9:55, out at 10:00. Left out: trailing, 'for those who know how', and the trade the other way when the "
              "touching candle breaks, an aside without stop or target.")
def _(D, Q):
    o, h, l, c = (float(x[0]) for x in (D.O, D.H, D.L, D.C)); out = []
    if not c == c or c == o or not h > l: return []
    s = 1 if c > o else -1; end = h if s > 0 else l; back, ahead = (D.L, D.H) if s > 0 else (D.H, D.L); lv = lambda x: end - s * x * (h - l)
    fresh = D.near[:7] != D.IX.dates[D.ix - 1][:7] and P.new_week(D)          # yesterday was the monthly expiry
    t0, t1, tx = ("09:30", "09:55", "10:00") if fresh else ("09:16", "09:40", "09:45"); shallow = not fresh; q = np.arange(375)

    def leave(m, level):
        """the first candle of the other colour, once a candle after m has gone past the level"""
        with np.errstate(invalid="ignore"): return (np.cumsum((q > m) & (s * (ahead - level) > 0)) > 0) & (s * (D.C - D.O) < 0)

    def stop(m, line): return P.stop_by(D, s, m, s * min(s * float(back[m]), s * line))
    for m in range(T(t0), T(t1) + 1):
        if not np.isfinite(D.C[m]): continue
        x, was = float(D.C[m]), float(D.Cf[m - 1])                            # a zone is entered from the first candle's end, not from behind
        if shallow and s * (was - lv(.5)) > 0 and s * (back[m] - lv(.5)) <= 0:
            shallow = False
            if s * (x - lv(.618)) >= 0: out.append(I(D, s, m, stop(m, lv(.618)), sig=leave(m, end), tx=tx, max_wins=1, tag="0.5-0.618 zone")); continue
        if s * (was - lv(.786)) > 0 and s * (back[m] - lv(.786)) <= 0:
            st = stop(m, lv(.886)); tgt = lv(.1)
            if s * (x - lv(.886)) >= 0 and s * (tgt - x) > 1: out.append(I(D, s, m, st, tgt=tgt, sig=leave(m, 2 * x - st), tx=tx, max_wins=1, tag="0.786-0.886 zone"))
            break
    return out


@strat("R2-033", "First 5-minute candle break to the next liquidity level", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", least=20.0, most=30.0),
       notes="The high and low of the first 5-minute candle (9:15 to 9:20) are marked. A later 5-minute candle that closes above the high buys the ATM call, one that "
             "closes below the low buys the ATM put. The stop is just beyond the first candle's 50% line, 40 NIFTY points at most. The target is the next liquidity "
             "level, not nearer than 20 and not farther than 30 points. If the first trade wins, the day is closed; if it loses, one more is taken at the next "
             "break. Out at 15:15.",
       filled="The video names no option: the ATM option of this week is bought. The stop is not clear: for a call 'at the 50% line or a little below', for a put 'above "
              "this' on the screen, and it is to be small: the 50% line is used for both, one point beyond it, at least 10 and at most 40 points. The target is said "
              "as 'the next liquidity', as '20, 30 points, I expect no more' and as 'at least 20 to 30': here the nearest support or resistance (yesterday's high, low "
              "and close, 15-minute turning points, round hundreds) that is 20 to 30 points away, else 30 points. A break is a candle's close; the trader also buys the "
              "pullback after it when there is one: left out, as the break comes first. The 'trend' is read off the break itself, as shown. Last entry 14:45.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; out = []
    if not np.isfinite(H.c[a]): return []
    hi, lo = float(H.h[a]), float(H.l[a])
    for i in H.today("09:21", "14:45"):
        s = 1 if H.c[i] > hi >= H.c[i - 1] else -1 if H.c[i] < lo <= H.c[i - 1] else 0
        if not s: continue
        m = int(H.m[i]); c = float(D.Cf[m]); lv = P.around(P.sr(D, m), c, Q["least"])[0 if s > 0 else 1]; d = min(abs(lv - c), Q["most"]) if lv == lv else Q["most"]
        out.append(I(D, s, m, P.stop_by(D, s, m, (hi + lo) / 2), pts=d, max_wins=1, tag="first candle break"))
    return out


@strat("R2-042", "Prev-day low break, structure shift, buy the fair value gap", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", rr_t=3.0, buf=3.0),
       notes="A bullish setup, calls only. No trade while NIFTY stays inside yesterday's range. Once a 3-minute candle has closed below yesterday's low, the last lower "
             "high is watched: a candle that closes above it, in a rise that started under yesterday's low, is the structure shift. If that rise left a fair "
             "value gap (three candles, the third one's low above the first one's high), the ATM call is bought when NIFTY comes back and touches the gap. Stop a "
             "little below the last swing low, target 1:3, one trade a day; no gap, no trade. It needs a break of yesterday's low: it comes on about one day in four.",
       filled="The video names no option: the ATM option of this week is bought. It offers 15, 5 and 3 minutes: the 3 minutes of its example are used. A lower high is a "
              "high above the two candles on each side and under the high before it. The gap is looked for in the rise that broke the high, the newest one first, "
              "when the candle after the break is complete. The buffer under the swing low is not given: 3 points. The trader says to leave at 1:3; yesterday's high "
              "is a second target only for a strong move, which is not defined: left out. The bearish side is not taught: no puts. Hours are ours: 9:20 to 14:45, "
              "out at 15:15.")
def _(D, Q):
    H = P.hist(D, 3); a = H.off; day = H.today("09:15", "14:45"); last = T("14:45"); out = []
    below = next((i for i in day if H.c[i] < D.PL), None)
    for i in day if below is not None else []:
        if i <= below or i + 1 not in day or P.bos(H, i, 1) is None: continue
        L = P.last_swings(H, i - 1, 1, 2); j = L[0][0]
        if j < a or len(L) < 2 or L[1][1] <= L[0][1]: continue
        bottom = j + int(np.argmin(H.l[j:i + 1])); low = float(H.l[bottom])
        if low >= D.PL: continue
        g = P.gaps(H, i + 1, 1, look=i - bottom)
        if not g: continue
        m = touch_after(D, g[0][1] + .01, -1, int(H.m[i + 1]), last)
        if m is not None and D.Cf[m] > low: out.append(I(D, 1, m, P.stop_by(D, 1, m, low - Q["buf"] + 1, most=300), rr=Q["rr_t"], tag="fair value gap after the shift"))
    return sorted(out, key=lambda x: x["m"])
