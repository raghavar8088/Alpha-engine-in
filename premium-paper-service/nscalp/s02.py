"""NIFTY option-buying scalps from YouTube videos that no earlier set had read (27-28 Dec 2026), second person of six. What a video leaves open is filled
by the same house rules as in the other files and said in `filled`. Nothing was backtested or tuned."""
import numpy as np

from nscalp import eng as E, pats as P
from nscalp.kit import strat, T, I, opt_intent, buy_stop_intent, NAN

VWAP = "NIFTY itself has no traded volume, so VWAP here is the day's average price with equal weight for every minute. "


def _ends(H, mask):
    """exit array [375] from a true / false for every candle of H: True at the last minute of today's candles"""
    out = np.zeros(375, bool)
    for i in range(H.off, H.off + H.n):
        if np.isfinite(H.c[i]) and mask[i]: out[int(H.m[i])] = True
    return out


# ------------------------------------------------------------------------------------------------------ SC-201   0U37HFTdqYU
@strat("SC-201", "Big momentum candle out of a quiet stretch, bought on the small pullback candle", "buy",
       P=dict(maxn=3, t0="09:44", t1="14:45", quiet=2.8, big=1.6, body=.7, small=.5, pts=50.0, most=20.0),
       notes="5-minute NIFTY candles are small and go nowhere for half an hour; then one very big candle with almost no wicks shoots out. That candle itself is never bought. The trader waits for the small candle of "
             "the other colour that follows it and buys at its close: the ATM call after a big green candle, the ATM put after a big red one. The stop is behind the big candle, at most 20 NIFTY points. "
             "The target is 50 NIFTY points, and the trade is over after 15 minutes in any case.",
       filled="The chart is not named: 5-minute candles. Quiet means the six candles before stay within 2.8 average candles. The big candle is at least 1.6 times the average with a body of at least 70%. The pullback "
              "candle must come within the next two candles, be at most half as tall and close in the better half of the big one. The trader speaks of 40 to 60 points, one to three candles and a stop of 10 to 20 points: "
              "50 points, 15 minutes and at most 20 points are used. The strike is not stated: ATM. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); out = []; end = H.off + H.n
    for i in H.today("09:39", "14:40"):
        s = P.strong(H, i, Q["body"], Q["big"]); b = P.box(H, i, 6, Q["quiet"]) if s else None
        if b is None or not s * (H.c[i] - (b[0] if s > 0 else b[1])) > 0: continue
        for j in (i + 1, i + 2):
            if j >= end or not np.isfinite(H.c[j]) or s * (H.c[j] - (H.h[i] + H.l[i]) / 2) < 0: break
            if P.color(H, j) == -s and P.rng(H, j) <= Q["small"] * P.rng(H, i):
                m = int(H.m[j]); out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i], most=Q["most"]), pts=Q["pts"], hold_min=15, tag="small pullback after a momentum candle")); break
    return out


# ------------------------------------------------------------------------------------------------------ SC-202   0U37HFTdqYU


# ------------------------------------------------------------------------------------------------------ SC-203   ODKGKdIjwbE
@strat("SC-203", "The 12:15 candle of the 30-minute chart, broken on the 5-minute chart, 14 option points", "buy",
       P=dict(maxn=1, t0="12:49", t1="14:45", pts=14.0),
       notes="The high and low of the 30-minute candle from 12:15 to 12:45 decide the afternoon. On the 5-minute chart the first candle that closes above that high buys the ATM call; the first that closes below that low buys "
             "the ATM put. The stop is the low (for a put the high) of the 5-minute candle before the entry candle. The target is 14 points on the option. One trade a day; if the stop is hit, the next try is tomorrow.",
       filled="The trader teaches it on Bank Nifty with a target of 30 to 35 points on the ATM option: divided by 2.2, that is 14 points on NIFTY's option. The stop is kept between 10 and 40 NIFTY points. Those who know "
              "how to trail may stay longer, says the trader, without a rule: left out.")
def _(D, Q):
    a, b = T("12:15"), T("12:45"); H = P.hist(D, 5)
    if not np.isfinite(D.C[b - 1:b]).any(): return []
    hi, lo = float(np.nanmax(D.H[a:b])), float(np.nanmin(D.L[a:b]))
    for i in H.today("12:49", "14:45"):
        s = 1 if H.c[i] > hi else -1 if H.c[i] < lo else 0
        if s: m = int(H.m[i]); return [I(D, s, m, P.stop_by(D, s, m, H.l[i - 1] if s > 0 else H.h[i - 1]), ptgt_pts=Q["pts"], tag="12:15 candle broken")]
    return []


# ------------------------------------------------------------------------------------------------------ SC-204   ZSeYRvr8MkA
@strat("SC-204", "VWAP side with an RSI dip through 50 and back on the 2-minute chart", "buy",
       P=dict(maxn=3, strike="itm1", t0="09:20", t1="14:45", rr_t=2.0, back=10, body=.5),
       notes="2-minute NIFTY candles. Above VWAP only calls are bought, below it only puts. The trader never runs after the price: the RSI must first dip below its middle line and come back above it, while NIFTY is above VWAP. Then "
             "a green candle that closes above the last red candle buys an in-the-money call. Below VWAP the RSI must first rise above the middle and fall back, and a red candle that closes below the last green one buys an "
             "in-the-money put. The stop is behind the pullback, the target twice the risk. Candles with long wicks are ignored.",
       filled="The trader uses a free momentum indicator of a broker, whose formula is not given: here it is the RSI 14 with the middle at 50. The dip must lie within the last 10 candles. A candle without long wicks has a body of at "
              "least half its height. In the money means one strike. The stop is kept between 10 and 40 NIFTY points. The trader finds entries close to VWAP and before 12:30 better and then trades less: advice without a limit, so "
              "it is left out. " + VWAP + "At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 2, 3); v, r = H.ind("vwap"), H.ind("rsi", 14); out = []; used = -1
    for i in H.today("09:20", "14:45"):
        s = 1 if H.c[i] > v[i] else -1 if H.c[i] < v[i] else 0
        if not s or not s * (r[i] - 50) > 0 or P.color(H, i) != s or P.body(H, i) < Q["body"] * P.rng(H, i): continue
        a = max(i - Q["back"], H.off, used + 1); dip = [x for x in range(a, i) if s * (r[x] - 50) < 0]
        p = next((x for x in range(i - 1, a - 1, -1) if P.color(H, x) == -s), None)
        if not dip or p is None or not s * (H.c[i] - (H.h[p] if s > 0 else H.l[p])) > 0: continue
        used = i; q = min(p, dip[-1]); m = int(H.m[i])
        out.append(I(D, s, m, P.stop_by(D, s, m, float(H.l[q:i + 1].min()) if s > 0 else float(H.h[q:i + 1].max())), rr=Q["rr_t"], tag="RSI back over 50 on the VWAP side"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-205   m5JjlHwYyqU
@strat("SC-205", "Stop hunt into an order block with a rejection candle, next swing as target", "buy",
       P=dict(maxn=3, t0="09:24", t1="14:45", rr_t=2.0),
       notes="5-minute NIFTY candles. First the price must dip under an earlier swing low and close back above it: the stops of the buyers are taken, a false breakdown. This must happen at a fresh bullish order block, the last red "
             "candle before a strong rise. When a rejection candle then closes (a pin bar, an engulfing or a strong green candle), the ATM call is bought. The mirror above a swing high at a bearish order block buys the ATM put. "
             "The stop is beyond the wick of the false break; the target is the next swing high (low), at least twice the risk. At most three trades a day, and none after two losses.",
       filled="The rejection candle is the false-break candle itself or one of the next two. The order block counts until a candle closes through it; the price may touch it up to 5 points away. The trader's second way to confirm, a change of structure on "
              "the 1-minute chart, is left out: the closed 5-minute candle is enough for the trader. The strike is not stated: ATM. The stop is kept between 10 and 40 NIFTY points.")
def _(D, Q):
    H = P.hist(D, 5); out = []; used = {1: -1, -1: -1}
    for i in H.today("09:24", "14:45"):
        for s in (1, -1):
            if not (P.pin(H, i) == s or P.engulf(H, i) == s or P.strong(H, i, .6, .8) == s): continue
            j = next((x for x in range(i, max(i - 3, H.off - 1, used[s]), -1) if P.sweep(H, x, s) is not None), None)
            if j is None: continue
            end = float(H.l[j:i + 1].min()) if s > 0 else float(H.h[j:i + 1].max()); c = H.c[i]
            if not any((end <= hi + 5 and c > lo) if s > 0 else (end >= lo - 5 and c < hi) for lo, hi, q in P.order_block(H, i, s, look=150) if q < j): continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, end); need = Q["rr_t"] * abs(c - st); used[s] = i
            L = [p for _, p in P.last_swings(H, i, s, 12) if s * (p - c) >= need]
            out.append(I(D, s, m, st, tgt=(min(L) if s > 0 else max(L)) if L else c + s * need, max_losses=2, tag="stops taken at an order block"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-206   FlVND2MNxAU
@strat("SC-206", "Third 3-minute candle of the day broken on the side of the 10 SMA, held to that average", "buy",
       P=dict(maxn=2, t0="09:26", t1="14:45", tall=45.0),
       notes="3-minute NIFTY candles with a simple moving average of 10. The high and low of the third candle, 9:21 to 9:24, are marked. The first later candle that closes above the high and above the average buys the ATM call; the first that "
             "closes below the low and below the average buys the ATM put. The stop is half the height of the third candle, or 70% when that candle is very tall. There is no fixed target: the trade is held until a 3-minute "
             "candle closes on the other side of the average.",
       filled="The trader teaches it on Bank Nifty, where a third candle above 100 points is very tall: divided by 2.2, that is 45 NIFTY points. The stop is measured from the entry and is at least 10 and at most 40 NIFTY points. The trader once speaks of "
              "the range of the first three candles, but marks only the third on the chart: that is played. The trader wants more than 1:1 and leaves by the average, so no target is set. One trade for each side, at most 2 a day.")
def _(D, Q):
    H = P.hist(D, 3); a = H.ind("sma", 10); idx = H.today("09:15", "14:45"); f = next((i for i in idx if int(H.t0[i]) == 6), None); out = []
    if f is None: return out
    hi, lo = float(H.h[f]), float(H.l[f]); d = (hi - lo) * (.7 if hi - lo > Q["tall"] else .5); ex = {1: _ends(H, H.c < a), -1: _ends(H, H.c > a)}
    for s, lev in ((1, hi), (-1, lo)):
        for i in idx:
            if i > f and s * (H.c[i] - lev) > 0 and s * (H.c[i] - a[i]) > 0:
                m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, H.c[i] - s * d), sig=ex[s], tag="third candle broken")); break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ SC-207   vQmgBL0qktw
@strat("SC-207", "15-minute Supertrend side, 9/20 EMA and MACD cross on the option's own 1-minute chart", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.0, near=5, least=.05, most=.25),
       notes="The Supertrend (10, 3) on NIFTY's 15-minute chart gives the side: green means only calls, red only puts. The entry is read on the 1-minute chart of the ATM option's own premium: the 9 EMA crosses above the 20 EMA, the MACD "
             "(24, 52, 9) has crossed up as well, and the candle closes green above both averages. That option is bought. The stop is the last turning low of the premium, the target twice the risk.",
       filled="The two crosses may lie up to 5 minutes apart. The stop is at least 5% and at most 25% of the premium away. The trader names no fixed target, only good risk to reward: 2 x the risk. The examples are Bank Nifty options at the "
              "money: here it is NIFTY's ATM option of this week. The trader also avoids sideways markets, but the rule for that is in another video: left out. At most 3 trades a day.")
def _(D, Q):
    G = P.hist(D, 15); d = G.ind("st", 10, 3.0)[1]; out = []
    if "s02 up" not in D._oc: D._oc["s02 up"] = {}
    C = D._oc["s02 up"]
    def crosses(s, K):
        """minutes at which the later of the two crosses came, with the stop: {m: stop}"""
        if (s, K) not in C:
            H = P.opt_chart(D, s, K, 0, 1); r = {}
            if H is not None and H.off + H.n > 60:
                a, b = H.ind("ema", 9), H.ind("ema", 20); x, y = H.ind("macd", 24, 52, 9)[:2]
                with np.errstate(invalid="ignore"):
                    f, g = a > b, x > y; ca, cb = np.flatnonzero(f[1:] & (a[:-1] <= b[:-1])) + 1, np.flatnonzero(g[1:] & (x[:-1] <= y[:-1])) + 1; ok = f & g & (H.c > a) & (H.c > H.o)
                for e in ca:
                    z = cb[abs(cb - e) <= Q["near"]]
                    if not len(z): continue
                    for i in range(max(int(e), int(z[-1])), min(max(int(e), int(z[-1])) + 2, H.off + H.n)):
                        if i < H.off or not ok[i]: continue
                        q = max(int(e) - 1, 1)                                  # the turning low: the last one below its neighbours before the cross
                        while q > 1 and not (H.l[q] <= H.l[q - 1] and H.l[q] < H.l[q + 1]): q -= 1
                        r[int(H.m[i])] = float(np.nanmin(H.l[q:i + 1])); break
            C[(s, K)] = r
        return C[(s, K)]
    for m in range(T("09:20"), T("14:45") + 1):
        if not np.isfinite(D.C[m]): continue
        g = P.at(G, m); s = int(np.sign(d[g])) if g >= 0 and np.isfinite(d[g]) else 0
        if not s: continue
        K = D.atm(m); low = crosses(s, K).get(m)
        if low is None: continue
        o = D.opt(s, K, 0); p = float(o["cf"][m])
        if not p > 0: continue
        st = p - min(max(p - low, Q["least"] * p), Q["most"] * p); out.append(opt_intent(s, m, K, 0, st, p + Q["rr_t"] * (p - st), tag="9/20 EMA and MACD cross on the premium"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-208   2fDD2R-hdjQ
@strat("SC-208", "Option's own 1-minute chart: 9 and 20 EMA spreading, a red alert candle, then green", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", wait=4, least=.05, most=.25),
       notes="Only the 1-minute chart of the ATM option's premium is read, for the call and for the put. The 9 EMA has crossed above the 20 EMA at least four candles ago and the gap between them grows. Then a red candle is the alert, and the next green "
             "candle the signal: the option is bought when the premium goes above the green candle's high. If one of these candles, or of the four before them, touches both averages, there is no trade. The stop is the lowest point of the red and green candles. There is no fixed "
             "target: the trade is closed when a candle closes below the 9 EMA.",
       filled="The high must be passed within the next three minutes. 'The gap grows' compares it with the gap three candles earlier. The stop is at least 5% and at most 25% of the premium away. The trader shows the falling chart as well: that "
              "means buying the other option, whose own chart is read here anyway. The examples are Bank Nifty options: here it is NIFTY's ATM option of this week. At most 3 trades a day.")
def _(D, Q):
    if "s02 ema" not in D._oc: D._oc["s02 ema"] = {}
    C = D._oc["s02 ema"]; out = []

    def chart(s, K):
        """{m: (high to pass, lowest point)} and the exit array of one option"""
        if (s, K) not in C:
            H = P.opt_chart(D, s, K, 0, 1); r, ex = {}, np.zeros(375, bool)
            if H is not None and H.off + H.n > 30:
                a, b = H.ind("ema", 9), H.ind("ema", 20)
                with np.errstate(invalid="ignore"): up = a > b; g = a - b; ex[H.m[H.off:]] = (H.c < a)[H.off:]; col = np.sign(H.c - H.o); both = (H.l <= b) & (H.h >= a)
                for i in np.flatnonzero((col[1:] > 0) & (col[:-1] < 0)) + 1:
                    if i < max(H.off + 1, 12): continue
                    p = i - 1
                    while p > i - 4 and col[p - 1] < 0: p -= 1                  # the red candles just before
                    if not up[p - Q["wait"]:i + 1].all() or not g[i] > g[i - 3] or both[p - Q["wait"]:i + 1].any(): continue
                    r[int(H.m[i])] = (float(H.h[i]), float(np.nanmin(H.l[p:i + 1])))
            C[(s, K)] = r, ex
        return C[(s, K)]
    for m in range(T("09:20"), T("14:45") + 1):
        if not np.isfinite(D.C[m]): continue
        K = D.atm(m)
        for s in (1, -1):
            r, ex = chart(s, K); x = r.get(m)
            if x is None: continue
            hi, low = x; st = hi - min(max(hi - low, Q["least"] * hi), Q["most"] * hi)
            out.append(buy_stop_intent(s, m, K, 0, hi + .05, m + 3, st, sig=ex, tag="green after the alert candle"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-209   ik6G_XbacEQ
def _taken(D, m0, level, s, n, bad):
    """the first of the n minutes after m0 in which NIFTY trades beyond `level` in direction s; None if it reaches `bad` (the stop) before that"""
    for m in range(m0 + 1, min(m0 + n, 374) + 1):
        if D.L[m] <= bad if s > 0 else D.H[m] >= bad: return None
        if D.H[m] > level if s > 0 else D.L[m] < level: return m
    return None


@strat("SC-209", "9 and 21 EMA, a candle of the other colour, then the break; CPR sets the exit", "buy",
       P=dict(maxn=3, t0="09:29", t1="14:45", wait=15),
       notes="5-minute NIFTY candles with the 9 and the 21 EMA. A green candle that closes above both is not bought yet: a red candle must follow. When NIFTY then goes above the high of the last green candle before it, the ATM call is bought. A red "
             "close below both averages, a green candle and a break of the red one's low buy the ATM put. The stop is the other end of these candles. Yesterday's central pivot range (CPR) tells the kind of day: when it is wide, a sideways "
             "day is expected and the target is 1:1; when it is narrow, the trade is held until a candle closes on the other side of the 21 EMA. No trades from 11:00 to 12:30, nor in the first and last two candles of the day.",
       filled="Narrow means that the pivot range is smaller than its average of the ten days before. The break must come within three candles after the candle of the other colour, unless the stop is touched first. The stop is kept between 10 and 40 "
              "NIFTY points. The strike is not stated: ATM. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); a, b = H.ind("ema", 9), H.ind("ema", 21); out = []
    o, h, l, c = D.daily_series(11).T; w = 2 * abs((h + l + c) / 3 - (h + l) / 2); narrow = bool(w[-1] < np.nanmean(w[:-1])) if len(w) > 5 else False
    ex = {1: _ends(H, H.c < b), -1: _ends(H, H.c > b)}; free = -1
    for i in H.today("09:29", "14:44"):
        s = -P.color(H, i); j = i - 1; m0 = int(H.m[i])
        if not s or j < H.off or m0 <= free or P.color(H, j) != s: continue
        if not (s * (H.c[j] - a[j]) > 0 and s * (H.c[j] - b[j]) > 0): continue
        lev, end = (H.h[j], min(H.l[i], H.l[j])) if s > 0 else (H.l[j], max(H.h[i], H.h[j])); m = _taken(D, m0, lev, s, Q["wait"], end)
        if m is None or m > T("14:45") or T("11:00") <= m < T("12:30"): continue
        free = m; it = dict(sig=ex[s], tag="narrow pivot range: held") if narrow else dict(rr=1.0, tag="wide pivot range: 1:1"); out.append(I(D, s, m, P.stop_by(D, s, m, end), **it))
    return out


# ------------------------------------------------------------------------------------------------------ SC-210   RSGVU9VZgmM
