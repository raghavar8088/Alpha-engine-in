"""Ten NIFTY option-buying scalps, each from one YouTube video that no earlier set had read (27 Dec 2026). What a video leaves open is filled by the same
house rules as in the earlier video sets and said in `filled`. Nothing was backtested or tuned."""
import numpy as np

from nscalp import eng as E, pats as P
from nscalp.kit import strat, T, I, NAN

VWAP = "NIFTY itself has no traded volume, so VWAP here is the day's average price with equal weight for every minute. "


def _taken(D, m0, level, s, n, bad=None):
    """the first of the n minutes after m0 in which NIFTY trades beyond `level` in direction s; None if it reaches `bad` (the stop) before that"""
    for m in range(m0 + 1, min(m0 + n, 374) + 1):
        if bad is not None and (D.L[m] <= bad if s > 0 else D.H[m] >= bad): return None
        if D.H[m] > level if s > 0 else D.L[m] < level: return m
    return None


def _ends(H, mask):
    """exit array [375] from a true / false for every candle of H: True at the last minute of today's candles"""
    out = np.zeros(375, bool)
    for i in range(H.off, H.off + H.n):
        if np.isfinite(H.c[i]) and mask[i]: out[int(H.m[i])] = True
    return out


def _before(x):
    return np.concatenate([[np.nan], np.asarray(x, float)[:-1]])


def _ha(H):
    """the Heikin Ashi candles of H (o, h, l, c); on such a chart the indicators are drawn from these candles too"""
    if "sc ha" not in H._c: H._c["sc ha"] = E.heikin(H.o, H.h, H.l, H.c)
    return H._c["sc ha"]


# ------------------------------------------------------------------------------------------------------ SC-01   -y2hevgE0Ro
@strat("SC-01", "3-minute range of 3, 5 or 9 candles, entry when the breakout candle is taken out", "buy",
       P=dict(maxn=3, t0="09:24", t1="14:45", rr_t=2.0, n3=1.6, n5=2.2, n9=3.0),
       notes="3-minute NIFTY candles stay in a narrow range for 9, 5 or at least 3 candles. A candle that closes outside the range is not bought yet, as it may be a false break: the "
             "ATM call is bought only when NIFTY then goes above that candle's high, and the ATM put when it goes below the low of a candle that broke down. The stop is the "
             "other end of the breakout candle, the target twice the risk. If NIFTY falls back first, the range simply goes on.",
       filled="The video shows the idea on an index chart and names no option: the ATM option of this week is bought. How narrow a range must be is not said: at most 1.6 times an "
              "average candle for 3 candles, 2.2 times for 5 and 3 times for 9. The breakout candle must be taken out within the next 3 candles. The trader books at 1:1.5 or 1:2; here "
              "it is 1:2. The stop is kept between 10 and 40 NIFTY points. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 3); out = []; free = -1
    for i in H.today("09:24", "14:42"):
        if int(H.m[i]) <= free: continue
        for n, k in ((9, Q["n9"]), (5, Q["n5"]), (3, Q["n3"])):
            if i - n < H.off: continue                                      # a range of today's candles
            b = P.box(H, i, n, k)
            if b is None: continue
            s = 1 if H.c[i] > b[0] else -1 if H.c[i] < b[1] else 0
            if not s: continue
            hi, lo = (H.h[i], H.l[i]) if s > 0 else (H.l[i], H.h[i]); m = _taken(D, int(H.m[i]), hi, s, 9, lo)
            if m is not None and m <= T(Q.get("t1", "14:45")): out.append(I(D, s, m, P.stop_by(D, s, m, lo), rr=Q["rr_t"], tag=f"range of {n} candles broken")); free = m
            break
    return out


# ------------------------------------------------------------------------------------------------------ SC-02   Ba8W1qKkPmk
@strat("SC-02", "Midday range breakout after a pause at the edge of the range, 25 points", "buy",
       P=dict(maxn=2, t0="12:00", t1="14:00", pts=25.0, wide=5.0, edge=.4),
       notes="Between 12:00 and 14:00, when the market is calm, NIFTY moves in a range. The best setup is a pause of three candles at the top of that range, then a candle that closes above "
             "it: the ATM call is bought for a quick 25 NIFTY points. Three candles resting at the bottom of the range and a close below it buy the ATM put in the same way. No trade "
             "in the morning or late in the day, where the trader says a learner should not scalp.",
       filled="The chart is not named: 5-minute candles. The range is everything since 11:30 and may be at most 5 average candles high. 'At the top' means that the last three closes are in the "
              "upper 40% of the range. The trader aims for 15 to 30 points: 25 is used. No stop is given: beyond the three resting candles, 10 to 40 NIFTY points. The strike is "
              "not stated: ATM. The trader's second idea, buying a put for the small pullback in a rising market, has no entry rule and is left out.")
def _(D, Q):
    H = P.hist(D, 5); out = []; idx = H.today("11:34", "14:00")
    for n, i in enumerate(idx):
        if int(H.m[i]) < T("12:00") - 1 or n < 5: continue
        a = np.array(idx[:n]); hi, lo = float(H.h[a].max()), float(H.l[a].min()); w = hi - lo; r = a[-3:]
        if not w > 0 or w > Q["wide"] * H.atr(i - 1): continue
        s = 1 if H.c[i] > hi else -1 if H.c[i] < lo else 0
        if not s: continue
        if (H.c[r] >= hi - Q["edge"] * w).all() if s > 0 else (H.c[r] <= lo + Q["edge"] * w).all():
            m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, float(H.l[r].min()) if s > 0 else float(H.h[r].max())), pts=Q["pts"], tag="midday range broken"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-03   0cWun7A4sUg
@strat("SC-03", "9 and 15 EMA with a strong candle, direction from VWAP on the 3-minute chart", "buy",
       P=dict(maxn=3, t0="09:29", t1="14:45", body=.7),
       notes="The 3-minute chart gives the direction: NIFTY must hold on one side of VWAP. Then the 5-minute chart gives the entry: the 9 and 15 EMA both point that way and a candle at the "
             "averages is either a pin bar or a strong candle with small or no wicks. The ATM call is bought at its close (the put on the other side). There is no fixed target: the "
             "trade is held candle by candle until a 5-minute candle closes beyond the end of the candle before it.",
       filled="'Holds' means the last three 3-minute closes are on the same side of VWAP. A strong candle has a body of at least 70% of its height. The candle must reach the averages, as in the "
              "trader's example. The stop is only called small: beyond the signal candle, 10 to 40 NIFTY points. The trader warns against leaving on a mere touch, so only a close counts. "
              "The strike is not stated: ATM. " + VWAP + "At most 3 trades a day.")
def _(D, Q):
    H, G = P.hist(D, 5), P.hist(D, 3); a, b, v = H.ind("ema", 9), H.ind("ema", 15), G.ind("vwap"); out = []
    ex = {1: _ends(H, H.c < _before(H.l)), -1: _ends(H, H.c > _before(H.h))}
    for i in H.today("09:29", "14:45"):
        m = int(H.m[i]); g = P.at(G, m)
        if g - 2 < G.off: continue
        d = G.c[g - 2:g + 1] - v[g - 2:g + 1]; s = 1 if (d > 0).all() else -1 if (d < 0).all() else 0
        if not s or not (s * (a[i] - b[i]) > 0 and s * (a[i] - a[i - 1]) > 0 and s * (b[i] - b[i - 1]) > 0 and s * (H.c[i] - a[i]) > 0): continue
        if (H.l[i] if s > 0 else -H.h[i]) > s * a[i]: continue                # it did not come to the averages
        if P.pin(H, i) == s or (P.color(H, i) == s and P.body(H, i) >= Q["body"] * P.rng(H, i)):
            out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), sig=ex[s], tag="strong candle at the 9 and 15 EMA"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-04   eKGuB_cJ1J0
@strat("SC-04", "One candle closes across VWAP and the 9 EMA, entry beyond its end", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=3.0),
       notes="5-minute NIFTY candles with VWAP and the 9 EMA. A green candle that closes above both, when the one before had not, is the signal; the ATM call is bought when NIFTY goes above its high. "
             "A red candle that closes below both buys the ATM put when its low is taken out. The stop is the other end of that candle. The trade is closed at 1:3, or as soon as a "
             "candle of the other colour closes back across the 9 EMA. No trade when VWAP and the 9 EMA lie flat and close together, a sideways market.",
       filled="The entry may come within the next three candles, unless the stop is touched first. 'Flat and close' has no number in the video: the 9 EMA moved less than a quarter of an average "
              "candle in three candles and is less than half a candle from VWAP. The trader takes the ATM or the ITM strike, never OTM: ATM is used. The stop is kept between 10 and 40 NIFTY "
              "points. " + VWAP + "At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); e, v = H.ind("ema", 9), H.ind("vwap"); out = []
    ex = {1: _ends(H, (H.c < e) & (H.c < H.o)), -1: _ends(H, (H.c > e) & (H.c > H.o))}
    side = lambda j: 1 if H.c[j] > max(e[j], v[j]) else -1 if H.c[j] < min(e[j], v[j]) else 0
    for i in H.today("09:24", "14:40"):
        s = side(i)
        if i <= H.off or not s or side(i - 1) == s or P.color(H, i) != s: continue
        r = H.atr(i)
        if abs(e[i] - e[i - 3]) < .25 * r and abs(e[i] - v[i]) < .5 * r: continue
        top, end = (H.h[i], H.l[i]) if s > 0 else (H.l[i], H.h[i]); m = _taken(D, int(H.m[i]), top, s, 15, end)
        if m is not None: out.append(I(D, s, m, P.stop_by(D, s, m, end), rr=Q["rr_t"], sig=ex[s], tag="crossed VWAP and the 9 EMA"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-05   aPT2iP-Zomo
@strat("SC-05", "Outside yesterday's range: 1-minute engulfing candle at VWAP, stop under 20 points", "buy",
       P=dict(maxn=3, strike="itm2", t0="09:20", t1="14:45", rr_t=2.0, most=20.0, big=1.5),
       notes="Yesterday's high and low decide the day. Above yesterday's high only calls are bought, below its low only puts; inside yesterday's range the market is taken as sideways and nothing is "
             "traded. The entry is on the 1-minute chart: after a dip towards VWAP an engulfing candle turns back in the day's direction. The stop goes behind VWAP and the candle; if that is "
             "more than 20 NIFTY points away, the trade is skipped. Very big candles are never bought. The option is 100 points in the money, with at most three trades a day.",
       filled="The target for a buy is not stated (for a fall the trader names the day's low or yesterday's low): 2 x the risk. A big candle is one more than 1.5 times the average. The stop is at least "
              "10 points. The trader takes turns between the 1-minute and the 5-minute chart to avoid overtrading; here all entries are on the 1-minute chart and the limit of three trades "
              "does that job. The trader looks at NIFTY futures: here it is NIFTY itself. " + VWAP)
def _(D, Q):
    H = P.hist(D, 1, 2); v = H.ind("vwap"); out = []
    for i in H.today("09:20", "14:45"):
        s = 1 if H.c[i] > D.PH else -1 if H.c[i] < D.PL else 0
        if not s or i - 1 < H.off or P.engulf(H, i) != s or not s * (H.c[i] - v[i]) > 0 or P.rng(H, i) > Q["big"] * H.atr(i - 1): continue
        far = min(v[i], H.l[i], H.l[i - 1]) if s > 0 else max(v[i], H.h[i], H.h[i - 1]); m = int(H.m[i])
        if s * (H.c[i] - far) + 1 > Q["most"]: continue
        out.append(I(D, s, m, P.stop_by(D, s, m, far, most=Q["most"]), rr=Q["rr_t"], tag="above yesterday's high" if s > 0 else "below yesterday's low"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-06   0gJ2qEQjF60
@strat("SC-06", "9 EMA of the highs and lows as a channel: 15-minute direction, 1-minute entry after a halt", "buy",
       P=dict(maxn=3, t0="09:29", t1="14:45", rr_t=1.5),
       notes="Two 9 EMAs, one of the candles' highs and one of their lows, form a channel. The 15-minute chart gives the direction: the last close outside the channel. On the 1-minute chart NIFTY must first "
             "close on the wrong side of the channel, then close through all of it in the day's direction, then pause with a candle of the other colour; the next candle in the right direction "
             "that closes outside the channel is the entry. ATM call or put, two lots: one is sold at 1:1.5, the other runs until a 1-minute candle closes beyond the far side of the channel.",
       filled="The stop is the last swing beyond the far side of the channel: the lowest price since the channel was crossed (highest for a put), 10 to 40 NIFTY points. The trader books half and lets "
              "half run without naming the lots: two lots. The strike is not stated: ATM. A candle that goes back through the whole channel starts the count again. At most 3 trades a day.")
def _(D, Q):
    G, H = P.hist(D, 15), P.hist(D, 1, 2); gh, gl, h, l = G.ind("ema", 9, "h"), G.ind("ema", 9, "l"), H.ind("ema", 9, "h"), H.ind("ema", 9, "l"); out = []
    way = np.zeros(len(G.c), int); w = 0
    for i in range(len(G.c)): w = 1 if G.c[i] > gh[i] else -1 if G.c[i] < gl[i] else w; way[i] = w
    ex = {1: _ends(H, H.c < l), -1: _ends(H, H.c > h)}; st, far = {1: 0, -1: 0}, {1: NAN, -1: NAN}
    for i in H.today("09:15", "14:45"):
        m = int(H.m[i])
        for s in (1, -1):
            good, wrong = (H.c[i] > h[i], H.c[i] < l[i]) if s > 0 else (H.c[i] < l[i], H.c[i] > h[i]); low = H.l[i] if s > 0 else H.h[i]
            if wrong: st[s] = 1; continue                                   # 1 wrong side, 2 crossed, 3 halt
            if st[s] == 0: continue
            if st[s] == 1:
                if good: st[s], far[s] = 2, low
                continue
            far[s] = min(far[s], low) if s > 0 else max(far[s], low)
            if P.color(H, i) == -s: st[s] = 3
            elif st[s] == 3 and good and P.color(H, i) == s:
                st[s] = 0; g = P.at(G, m)
                if m >= T("09:29") and g >= 0 and way[g] == s:
                    out.append(I(D, s, m, P.stop_by(D, s, m, min(far[s], l[i]) if s > 0 else max(far[s], h[i])), rr=Q["rr_t"], itgt2=None, sig=ex[s], tag="halt outside the 9 EMA channel"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-07   NQoDhUxib5o
@strat("SC-07", "First 5-minute candle: break, retracement, then a new extreme; out within three candles", "buy",
       P=dict(maxn=2, t0="09:29", t1="14:45", rr_t=2.0, small=100.0, tol=.0003),
       notes="The high, the low and the middle of the first 5-minute candle are marked. If that candle is taller than 100 points, the day is expected to stay inside it and nothing is traded. A break above "
             "the high is never bought at once: NIFTY must come back to the high, or as far as the middle, and hold there. When it then closes above the top it made before coming back, the ATM call "
             "is bought. The same below the low buys the ATM put. It is a scalp: out after three 5-minute candles at the latest.",
       filled="The trader calls 70 to 100 points a small first candle, so 100 is the limit. The retracement counts from about 7 points above the high; a close beyond the middle cancels the setup until the "
              "next break. The stop is not stated: beyond the retracement's end, 10 to 40 NIFTY points. The target is 2 x the risk; 'two or three candles' is 15 minutes. The strike is not stated: "
              "ATM. At most 2 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); idx = H.today("09:15", "14:45"); out = []
    if not idx or int(H.t0[idx[0]]) != 0: return out
    f = idx[0]; hi, lo = float(H.h[f]), float(H.l[f]); mid = (hi + lo) / 2
    if hi - lo > Q["small"]: return out
    tol = Q["tol"] * hi
    for s, lev in ((1, hi), (-1, lo)):
        st, top, back = 0, NAN, NAN                                         # 0 waiting for the break, 1 broken, 2 came back
        for i in idx[1:]:
            far, near, c = (H.h[i], H.l[i], H.c[i]) if s > 0 else (H.l[i], H.h[i], H.c[i])
            if st and s * (c - mid) < 0: st = 0; continue
            if st == 0:
                if s * (c - lev) > 0: st, top = 1, far
            elif st == 1:
                if s * (near - lev) <= tol: st, back = 2, near
                else: top = max(top, far) if s > 0 else min(top, far)
            else:
                back = min(back, near) if s > 0 else max(back, near)
                if s * (c - top) > 0: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, back), rr=Q["rr_t"], hold_min=15, tag="first candle, after the retracement")); st, top = 1, far
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ SC-08   6E8XMOIXqZo
@strat("SC-08", "Parabolic SAR, RSI 50 and Heikin Ashi on 3 minutes, out if the entry candle fails", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.0),
       notes="A 3-minute Heikin Ashi chart with the RSI and the Parabolic SAR. When the RSI is above 50, the candle is green and stands above the SAR, the ATM call is bought as soon as the next candle goes above that "
             "candle's high. RSI below 50, a red candle and the SAR above it buy the ATM put below its low. If the next candle does not go there, there is no trade; if it goes there but closes back "
             "inside, the trade is closed at once. The stop is the other end of the signal candle, the target twice the risk.",
       filled="The settings are not named: RSI 14 and SAR 0.02 / 0.2, both worked out from the Heikin Ashi candles as the chart shows them. A signal is the first candle on which all three agree. The trader "
              "shows it on a share: here it is NIFTY, with the ATM option of this week. The stop is kept between 10 and 40 NIFTY points. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 3); o, h, l, c = _ha(H); out = []
    if "sc rsi" not in H._c: H._c["sc rsi"], H._c["sc sar"] = E.rsi(c, 14), E.psar(h, l)
    r, (sar, d) = H._c["sc rsi"], H._c["sc sar"]
    side = lambda i: 1 if r[i] > 50 and c[i] > o[i] and l[i] > sar[i] and d[i] > 0 else -1 if r[i] < 50 and c[i] < o[i] and h[i] < sar[i] and d[i] < 0 else 0
    for i in H.today("09:20", "14:42"):
        s = side(i)
        if not s or side(i - 1) == s: continue
        lev, end = (h[i], l[i]) if s > 0 else (l[i], h[i]); m = _taken(D, int(H.m[i]), lev, s, 3)
        if m is None: continue
        g = np.zeros(375, bool); e = int(H.m[i]) + 3
        if i + 1 < H.off + H.n and np.isfinite(c[i + 1]) and s * (c[i + 1] - lev) <= 0: g[min(max(e, m + 1), 374)] = True
        out.append(I(D, s, m, P.stop_by(D, s, m, end), rr=Q["rr_t"], sig=g, tag="SAR, RSI and Heikin Ashi agree"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-09   Aty4Z-Q4SM8
@strat("SC-09", "Heikin Ashi with VWAP, Supertrend 10/2 and RSI 50 on 3 minutes, trailed candle by candle", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45"),
       notes="A 3-minute Heikin Ashi chart. A red candle below VWAP, with the Supertrend (10, 2) red and the RSI below 50, buys the ATM put. A green candle above VWAP, with the Supertrend green and the RSI above 50, buys the "
             "ATM call. The trade is closed as soon as NIFTY breaks the end of the candle before it, a candle of the other colour closes, or the RSI goes back over the line. There is no fixed target.",
       filled="The trader draws the RSI lines at 51 and 49: above 51 for a call, below 49 for a put. The RSI is 14; Supertrend and RSI are worked out from the Heikin Ashi candles. A signal is the first candle on which "
              "all four agree. The stop is beyond the signal candle, 10 to 40 NIFTY points. The trader shows it on Bank Nifty futures: here it is NIFTY with the ATM option of this week. " + VWAP + "At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 3); o, h, l, c = _ha(H); v = H.ind("vwap"); out = []
    if "sc st" not in H._c: H._c["sc st"], H._c["sc rs9"] = E.supertrend(h, l, c, 10, 2.0)[1], E.rsi(c, 14)
    d, r = H._c["sc st"], H._c["sc rs9"]
    side = lambda i: 1 if c[i] > o[i] and c[i] > v[i] and d[i] > 0 and r[i] > 51 else -1 if c[i] < o[i] and c[i] < v[i] and d[i] < 0 and r[i] < 49 else 0
    ex = {1: _ends(H, (c < o) | (r < 49)), -1: _ends(H, (c > o) | (r > 51))}
    for i in range(H.off + 1, H.off + H.n):                                 # during candle i: the end of the candle before
        for q in range(int(H.t0[i]), min(int(H.t0[i]) + 3, 375)):
            if D.L[q] < l[i - 1]: ex[1][q] = True
            if D.H[q] > h[i - 1]: ex[-1][q] = True
    for i in H.today("09:20", "14:45"):
        s = side(i)
        if s and side(i - 1) != s: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, l[i] if s > 0 else h[i]), sig=ex[s], tag="all four agree"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-10   JOOx4dRcrYg
@strat("SC-10", "10 and 20 EMA both sloping, candle closes beyond them, held to the 20 EMA", "buy",
       P=dict(maxn=3, strike="itm1", t0="09:20", t1="14:45", slope=.3),
       notes="5-minute NIFTY candles with the 10 and the 20 EMA. When both averages slope up and a green candle closes above them, an in-the-money call is bought at the close, with the stop under that candle. When both slope "
             "down and a red candle closes below them, an in-the-money put is bought. There is no fixed target: the trade is held until a candle closes on the other side of the 20 EMA. When the averages run flat "
             "or zigzag, there is no trade.",
       filled="How steep a slope must be is not said: the 20 EMA moved at least 0.3 of an average candle in three candles, and the 10 EMA is on the right side of it. A signal is the first candle on which all of this is "
              "true. The trader buys at the money or in the money: one strike in the money is used. The stop is kept between 10 and 40 NIFTY points (the examples are 14 to 20). At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); a, b = H.ind("ema", 10), H.ind("ema", 20); out = []

    def side(i):
        for s in (1, -1):
            if s * (a[i] - b[i]) > 0 and s * (a[i] - a[i - 1]) > 0 and s * (b[i] - b[i - 3]) >= Q["slope"] * H.atr(i) and s * (H.c[i] - a[i]) > 0 and P.color(H, i) == s: return s
        return 0
    ex = {1: _ends(H, H.c < b), -1: _ends(H, H.c > b)}; last = 0            # last: the side already signalled, until the setup is lost
    for i in H.today("09:15", "14:45"):
        if last and last * (H.c[i] - b[i]) < 0: last = 0
        s = side(i); m = int(H.m[i])
        if not s or s == last: continue
        last = s
        if m >= T("09:20"): out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), sig=ex[s], tag="10 and 20 EMA slope " + ("up" if s > 0 else "down")))
    return out
