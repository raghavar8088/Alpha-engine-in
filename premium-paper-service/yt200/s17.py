"""Coder 17: R2-003 R2-043 R2-079 R2-134 R2-246-1 R2-246-2 R2-248 (liquidity lines and sweeps, MACD, Bollinger Bands, the option's own averages)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, opt_intent, buy_stop_intent


@strat("R2-003", "Option scalp at 15-minute high and low liquidity lines", "buy",
       P=dict(strike="sig", maxn=3, t0="09:30", t1="14:45", prem=11.0, lo=8.0, hi=15.0, sl=1.5, tp=5.0),
       notes="The high and the low of the day's first 15-minute candle are marked as liquidity lines. When a 5-minute NIFTY candle reaches a line and turns there, a cheap "
             "option of about Rs 11 is bought: the put when it closes back under the line, the call when it closes back above it. Stop 1.5 points and "
             "target 5 points on the option's price. Three trades a day, no more. Options of about Rs 11 are recorded mainly on the expiry day and the day before, so "
             "most weeks it trades on Monday and Tuesday.",
       filled="Which 15-minute candles give the lines is not made clear: the day's first one is used, it fits the trade shown (7 December 2026, the 25350 put at Rs 11 as "
              "NIFTY turned at that candle's high). What 'price action' means is not said: a 5-minute candle that touches the line and closes back on the side it came from, in the trade's colour or as a pin bar. The call side "
              "is only mentioned: it is the mirror. 'Rs 10 to 12' is the option nearest to Rs 11 between Rs 8 and 15, this week's. The trader also speaks of leaving when a "
              "5-minute candle closes against the trade, but then waits for the stop: left out. The 4-point target of the third trade is left out. Hours 9:35 to 14:45 are ours.")
def _(D, Q):
    H = P.hist(D, 5, 1); lines = P.first_range(D, 15); out = []
    for i in H.today("09:34", "14:45"):
        for s in (1, -1):
            if not any(P.rejection(H, i, v, s) and (s * (H.c[i - 3:i] - v) > 0).any() for v in lines): continue
            m = int(H.m[i]); K = D.by_premium(s, m, Q["prem"], 0, Q["lo"], Q["hi"])
            if K is not None: out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag="turn at a 15-minute line"))
    return out


def _twice(H, s, tol):
    """places where the price has turned twice without falling through in between (s 1: a demand zone under the price, -1: a supply zone above it):
    [(its outer edge, index from which it is known)]"""
    L = [(i, p, q) for i, p, z, q in P.swings(H, 2) if z == -s]; out = []
    for n, (_, pb, known) in enumerate(L):
        for _, pa, _ in reversed(L[:n]):
            d = s * (pa - pb)
            if d < -tol * pb: break
            if d <= tol * pb: out.append((min(pa, pb) if s > 0 else max(pa, pb), known)); break
    return out


@strat("R2-043", "Liquidity sweep at supply/demand zones, 1:3 target", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=3.0, tol=.0008, most=40.0),
       notes="On 5-minute NIFTY, a place where the price has turned twice is a demand zone (below) or a supply zone (above); other traders' stops rest just beyond it. When NIFTY "
             "trades beyond the zone and a strong candle or a hammer brings it back inside, the stops were only swept: at a demand zone the ATM call is bought on the next candle, "
             "at a supply zone the ATM put. Up to three closes beyond the zone are allowed, a fourth is a break and no trade. Target 1:3, stop beyond the sweep, or just past the "
             "middle of the signal candle's body when that is over 40 points away; no trade if even that is too far.",
       filled="The video names no option: the ATM option of this week is bought. The chart is not stated: 5 minutes. The zones were drawn by hand: here two turning points (two candles "
              "on each side) within 0.08% of each other in the last five days. The stop is only given for one large candle; for the others it is just beyond the sweep, 10 to 40 NIFTY points. Strong "
              "candle: body 60% of its range and at least the average size; hammer: wick twice the body. A zone that the morning gap has jumped over is dead, as gaps "
              "use up the liquidity. The retest entry is only for someone who missed the first one and is not played. Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = {}; day = H.today("09:20", "14:45"); end = day[-1] if day else -1
    for s in (1, -1):
        far = H.l if s > 0 else H.h
        for lv, q in _twice(H, s, Q["tol"]):
            with np.errstate(invalid="ignore"): f = np.flatnonzero(s * (far[q + 1:] - lv) < 0)
            if not len(f): continue
            a = q + 1 + int(f[0])
            if a < H.off or (a == H.off and s * (H.o[a] - lv) <= 0): continue
            for i in range(a, min(a + 4, end + 1)):
                if not (s * (H.c[i] - lv) > 0 and s in (P.strong(H, i), P.pin(H, i))): continue
                m = int(H.m[i]); c = D.Cf[m]; x = far[a:i + 1].min() if s > 0 else far[a:i + 1].max()
                if s * (c - x) >= Q["most"]: x = (H.o[i] + H.c[i]) / 2
                if i >= day[0] and s * (c - x) < Q["most"]: out.setdefault((m, s), I(D, s, m, P.stop_by(D, s, m, x), rr=Q["rr_t"], tag="stops beyond the zone swept"))
                break
    return [out[k] for k in sorted(out)]


@strat("R2-079", "89 EMA bullish candle breakout on the option premium chart", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", prem=90.0, near=.01, wait=15),
       notes="At 9:20 the call and the put of about Rs 80 to 100 are chosen and the 9, 15 and 89 EMA are put on each option's own 5-minute chart. After the 9 EMA has crossed above the 15, the "
             "first strong green candle at the 89 EMA (it touches the line and closes above it) is the signal; two green candles together also count when one alone "
             "is weak. The option is bought when its price passes that candle's high. Stop under the last swing low or that candle's low, whichever is lower. No target: "
             "the trend is ridden until the 9 EMA falls back under the 15, at the latest to 15:15.",
       filled="The chart's timeframe is not stated: 5 minutes, with the option's candles of the days before for the averages. The exit is only 'ride the trend': the opposite crossover stands in. "
              "Good candle: body at least 60% of its range and at least the average size; 'at the 89 EMA': its low comes within 1% of the line. The buy order waits three candles; one trade for each crossover. The "
              "index is not named: this week's NIFTY options. Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    out = []; nw = Q["wait"] // 5
    for s in (1, -1):
        K = D.by_premium(s, 4, Q["prem"]); H = P.opt_chart(D, s, K, 0, 5, 2) if K is not None else None
        if H is None: continue
        a, b, e = (H.ind("ema", n) for n in (9, 15, 89)); ex = np.zeros(375, bool); cr = used = -1; wait = []
        for i in list(range(max(H.off - 75, 1), H.off)) + H.today("09:15", "15:14"):
            if P.cross(a, b, i) > 0: cr = i
            if i < H.off: continue
            m = int(H.m[i]); ex[m] = a[i] < b[i]
            if any(q < i <= q + nw and H.h[i] > hi for q, hi in wait): used = cr   # an order was filled by now: the next trade needs a new crossover
            if not a[i] > b[i] or cr <= used or not H.c[i] > max(H.o[i], e[i]) or not T("09:20") <= m <= T("14:45"): continue
            n = 1 if P.strong(H, i) > 0 else 2                                     # one good candle, or two green ones that make a good one together
            lo, hi = float(H.l[i - n + 1:i + 1].min()), float(H.h[i - n + 1:i + 1].max()); w = hi - lo
            if n == 2 and not (H.c[i - 1] > H.o[i - 1] and H.c[i] - H.o[i - 1] >= .6 * w and w >= H.atr(i - 2)): continue
            if not lo <= e[i] * (1 + Q["near"]): continue
            L = P.last_swings(H, i, -1, 1); st = min([lo] + [x[1] for x in L]) - .05; wait.append((i, hi))
            out.append(buy_stop_intent(s, m, K, 0, hi + .05, m + Q["wait"], max(st, .05), sig=ex, tag="good candle at the 89 EMA"))
    return sorted(out, key=lambda x: x["m"])


@strat("R2-134", "MACD cross, both lines past zero and big histogram bars", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, bars=50),
       notes="5-minute NIFTY with MACD 12/26/9. Three things must agree: the MACD line has crossed above its signal line, both lines are above zero, and the histogram bars are growing "
             "and not small. The first candle on which all three are true after a crossover buys the ATM call; everything mirrored (crossed below, both "
             "lines under zero) buys the ATM put. No trade while the bars are small, as the market then goes sideways. Stop just beyond the last swing low (swing high for the put), target 1:2.",
       filled="The video names no option: the ATM option of this week is bought. The chart is not stated: 5 minutes. How big a histogram bar must be is not said: at least the average bar of the last 50 candles "
              "and longer than the one before. The stop is kept between 10 and 40 NIFTY points. The earlier entry on two signals plus a 'smart money' confirmation, and "
              "the general advice to look at the trend and at support and resistance, have no rule and are left out. Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); ln, sg, h = H.ind("macd", 12, 26, 9); out = []; side = 0; done = False
    for i in list(range(max(H.off - 75, Q["bars"]), H.off)) + H.today("09:15", "14:45"):
        s = 1 if h[i] > 0 else -1
        if s != side: side, done = s, False
        if done or not (s * ln[i] > 0 and s * sg[i] > 0 and s * (h[i] - h[i - 1]) > 0 and s * h[i] >= np.nanmean(abs(h[i - Q["bars"]:i]))): continue
        done = True
        if i < H.off: continue
        m = int(H.m[i]); L = P.last_swings(H, i, -s, 1); out.append(I(D, s, m, P.stop_by(D, s, m, L[0][1] if L else H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], tag="three MACD signals agree"))
    return out


def _busy(v, j, n=20):
    """today's candle j traded more than the average of the candles before it (at most n, today's)"""
    return j > 0 and v[j] > np.mean(v[max(j - n, 0):j])


@strat("R2-246-1", "Bollinger outer-band reversal, entry once price is back at the middle band", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, most=40.0),
       notes="5-minute NIFTY with Bollinger Bands. The touch of an outer band is no signal by itself. Only when NIFTY has touched the lower band, turned and come back up to the middle band, "
             "and that candle closes green with more volume than usual, is the ATM call bought; from the upper band back down to the middle, with a red candle, the ATM "
             "put. Stop just beyond the band that was touched; if that is over 40 points away, at the last swing low (swing high for the put). Target 1:2.",
       filled="The video names no option: the ATM option of this week is bought. The chart is not stated: 5 minutes; bands 20, 2 as the platform sets them. NIFTY has no volume: contracts traded in this week's "
              "options near the money stand in, above the average of today's candles before it (at most 20). The stop is kept between 10 and 40 NIFTY points. The other "
              "target offered, the last swing low, is not used. The advice to add price action has no rule. Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); lo, mid, up = H.ind("bb", 20, 2.0); v = P.vol_bars(D, 5); was = 0; out = []
    for i in list(range(max(H.off - 75, 1), H.off)) + H.today("09:15", "14:45"):
        s = was                                                                 # the side of the trade: 1 after the lower band, -1 after the upper one
        if s and P.color(H, i) == s and (H.h[i] >= mid[i] if s > 0 else H.l[i] <= mid[i]):
            was = 0
            if i >= H.off and _busy(v, i - H.off):
                m = int(H.m[i]); x = lo[i] if s > 0 else up[i]
                if s * (H.c[i] - x) > Q["most"]: x = next((z[1] for z in P.last_swings(H, i, -s, 1)), x)
                out.append(I(D, s, m, P.stop_by(D, s, m, x), rr=Q["rr_t"], tag="back at the middle band"))
        if H.l[i] <= lo[i]: was = 1
        if H.h[i] >= up[i]: was = -1
    return out


@strat("R2-246-2", "Bollinger squeeze then expansion, trade the direction price moves", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, tight=.75, grow=1.1),
       notes="5-minute NIFTY with Bollinger Bands. While the bands are squeezed nothing is traded. When they open out again, the trade goes the way the price is moving: a green candle "
             "closing above the middle band buys the ATM call, a red one closing below it the ATM put, if it has more volume than usual. Stop at the opposite band of "
             "the squeeze, target 1:2.",
       filled="The video names no option: the ATM option of this week is bought. The chart is not stated: 5 minutes; bands 20, 2 as the platform sets them. How narrow a squeeze is and when it opens is only shown: "
              "narrow is under 75% of the average width of the last 50 candles, opening is 10% wider than the candle before. NIFTY has no volume: contracts traded in this week's options near "
              "the money stand in, above the average of today's candles before it (at most 20). Of the two stops offered (swing or band) the band is used, 10 to "
              "40 NIFTY points. Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); lo, mid, up = H.ind("bb", 20, 2.0); w = up - lo; v = P.vol_bars(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        s = P.color(H, i)
        if not (s and w[i - 1] <= Q["tight"] * np.nanmean(w[max(i - 51, 0):i - 1]) and w[i] >= Q["grow"] * w[i - 1] and s * (H.c[i] - mid[i]) > 0 and _busy(v, i - H.off)): continue
        m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, lo[i - 1] if s > 0 else up[i - 1]), rr=Q["rr_t"], tag="bands open after a squeeze"))
    return out


def _lines(D, nd=250):
    """the liquidity marked on the 4-hour chart: its turning highs and lows of the last nd sessions, and yesterday's high and low"""
    B = D.IX.bars_all(240); h, l = (B[x][max(D.ix - nd, 0):D.ix].reshape(-1) for x in "hl"); ok = np.isfinite(h + l)
    f = lambda z: z[2:-2][(z[2:-2] > np.maximum(z[:-4], z[1:-3])) & (z[2:-2] >= np.maximum(z[3:-1], z[4:]))]
    x = np.concatenate([f(h[ok]), -f(-l[ok]), [D.PH, D.PL]]); return x[np.isfinite(x)]


def _half_way(D, m0, s, near, ext, end):
    """after the setup of minute m0: the first minute in which NIFTY has given back half of the day's move and is in the gap -> (minute, level) or None. near: the gap's
    near edge, ext: the swept extreme. The far end of the move follows new extremes until the gap is reached for the first time; the setup dies beyond ext."""
    sg = -s; X, Y = (D.H, D.L) if s < 0 else (-D.L, -D.H); near, ext = sg * near, sg * ext                   # seen as a short: X the highs, Y the lows
    top, bot, back = float(np.nanmax(X[:m0 + 1])), float(np.nanmin(Y[:m0 + 1])), False
    for m in range(m0 + 1, end + 1):
        if not np.isfinite(X[m]): continue
        if not back: bot = min(bot, float(Y[m])); back = X[m] >= near
        if X[m] >= ext: return None
        lv = max((top + bot) / 2, near)
        if back and X[m] >= lv: return m, sg * lv
    return None


@strat("R2-248", "Sweep, structure break, FVG, entry at 50% retracement, 1:3", "buy",
       P=dict(strike="itm2", maxn=2, t0="09:20", t1="14:45", rr_t=3.0, wait=20),
       notes="3-minute NIFTY, only in the direction of the 4-hour trend. For a put: a candle takes the stops above a marked high and closes back under it, then NIFTY breaks its last swing low "
             "with a strong fall that leaves a fair value gap. The mere touch of that gap is no entry: only when NIFTY has also given back half of the day's move from high to low is this week's "
             "put bought, two strikes in the money; if it does not come back that far, there is no trade. Stop just beyond the swept high, target 1:3 on NIFTY. The mirror buys the call.",
       filled="The call side is only touched on ('buy in the discount half'): it is the exact mirror. The marked highs and lows are the turning points of the 4-hour chart of the last year and of the 3-minute chart, and "
              "yesterday's high and low; the 4-hour trend is the last close and the direction of its 20 EMA. The break must come within an hour of the sweep. Where the stop stands is not said: just beyond the "
              "swept high, 10 to 40 NIFTY points. The trader speaks of losing 6 to 10 points at most, but the 1:3 target of the trade shown was reached only near 2 pm, about 90 points away. The strike "
              "follows that trade (22700 put, NIFTY near 22610). The order block beside the gap changes nothing in the entry. Booking quarters is only for many lots: the one lot waits for the target. "
              "Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 3, 1); a = H.off; big = _lines(D); out = []; end = T("14:45"); day = H.today("09:15", "14:42")
    for s in (1, -1):
        sw = br = None; far, c, o, was = (s * (x[:, None] - big) for x in ((H.l if s > 0 else H.h)[a:], H.c[a:], H.o[a:], H.c[a - 1:-1]))
        with np.errstate(invalid="ignore"): swept = ((far < 0) & (c > 0) & ((o > 0) | (was > 0))).any(1)      # came from side s of a line, went beyond it, closed back
        for i in day:
            hit = bool(swept[i - a]) or P.sweep(H, i, s, 2) is not None
            cut = P.bos(H, i, s, 2) is not None
            if sw is not None and i - (sw if br is None else br) > (Q["wait"] if br is None else 2): sw = br = None       # too long ago
            if br is None and sw is not None and cut: br = i
            elif br is None and hit: sw, br = i, i if cut else None
            if br is None or P.trend(D, int(H.m[i]), 240, 20) != s: continue
            g = next((z for z in P.gaps(H, i, s, 6) if z[2] - 1 >= sw and P.strong(H, z[2] - 1) == s), None)
            if g is None: continue
            ext = float(H.l[sw:i + 1].min() if s > 0 else H.h[sw:i + 1].max()); sw = br = None
            r = _half_way(D, int(H.m[i]), s, g[1] if s > 0 else g[0], ext, end)
            if r is None or s * (r[1] - ext) < 5: continue
            m, lv = r; st = lv - s * min(max(s * (lv - ext) + 1, 10.0), 40.0)
            if s * (D.Cf[m] - st) >= 3: out.append(I(D, s, m, st, rr=Q["rr_t"], ref=lv, tag="half of the move given back"))
    return sorted(out, key=lambda x: x["m"])
