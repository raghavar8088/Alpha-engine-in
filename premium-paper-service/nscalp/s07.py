"""NIFTY option-buying scalps SC-701 .. SC-710, each from one YouTube video (27 Dec 2026). What a video leaves open is filled by the house rules and said in
`filled`. Nothing was backtested or tuned."""
import numpy as np

from nscalp import eng as E, pats as P
from nscalp.kit import strat, T, I, NAN, opt_intent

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


# ------------------------------------------------------------------------------------------------------ SC-701   BQly-9yUQwo
@strat("SC-701", "An option that climbs from Rs 90 to Rs 100 is bought: stop 6, target 20 points, to 12:45", "buy",
       P=dict(maxn=6, strike="sig", t0="09:18", t1="12:40", tx="12:45", low=90.0, high=100.0, most=120.0, stop=6.0, tgt=20.0),
       notes="No chart and no view of the market: only the option prices are watched. As soon as any NIFTY call or put of this week that cost Rs 90 or less trades at Rs 100, there is momentum and it is bought. The stop is 6 "
             "points of premium, the target 20 points. After a loss the next target is 6 points higher for every loss of the day, so that one winner pays for them. The first target reached ends the day, as do six "
             "losses. Everything is closed at 12:45: if no move came by then, it is not a day for it.",
       filled="The strikes watched are those within 10 of the money. If several options reach Rs 100 in the same minute, the one nearest to Rs 100 is bought; one that has already jumped above Rs 120 is left alone. An option can signal "
              "again only after falling back to Rs 90. For the next target every loss is counted as 6 points, as in the trader's example. The trader stops at a loss of about Rs 1,000 with 25 units, 40 points: six stops of 6 points. The trader also describes doubling the quantity after two losing "
              "days: left out, one lot is always bought. The first minutes until 9:18 are only watched.")
def _(D, Q):
    pr = []
    for K in D.strikes():
        for s in (1, -1):
            o = D.opt(s, K, 0)
            if o is not None: pr.append((s, K, o["cf"]))
    out = []; armed = [False] * len(pr); pos = None; lost = 0
    for m in range(0, min(D.upto, T("12:40")) + 1):
        if pos is not None:                                                 # the trade before: is it over, and how
            a, b = float(pos[0][m - 1]), float(pos[0][m]); up, dn = D.H[m] - max(D.O[m], D.C[m]), min(D.O[m], D.C[m]) - D.L[m]
            if pos[3] < 0: up, dn = dn, up                                  # within the minute the option follows NIFTY's wicks by about half
            if min(a, b) - .5 * np.nan_to_num(dn) <= pos[1] - Q["stop"]: lost += 1; pos = None
            elif max(a, b) + .5 * np.nan_to_num(up) >= pos[2]: return out
        hit = []
        for j, (s, K, cf) in enumerate(pr):
            p = cf[m]
            if not p == p: continue
            if p <= Q["low"]: armed[j] = True
            elif armed[j] and p >= Q["high"]:
                armed[j] = False
                if p <= Q["most"]: hit.append((p, s, K, cf))
        if not hit or pos is not None or m < T("09:18") or lost >= 6: continue
        p, s, K, cf = min(hit, key=lambda x: x[:3]); t = Q["tgt"] + Q["stop"] * lost; pos = (cf, p, p + t, s)
        out.append(opt_intent(s, m, K, 0, pstop_pts=Q["stop"], ptgt_pts=t, end_on_tgt=True, max_losses=6, tag=f"from Rs 90 to 100, target {t:.0f} points"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-702   Itxu-Pht0qM
def _m702(D, Q, pos, m):
    """the second lot runs until a 5-minute candle closes on the wrong side of the 13 EMA"""
    if pos.legs[0]["open"]: return None
    H = P.hist(D, 5); i = P.at(H, m)
    return "closed beyond the 13 EMA" if int(H.m[i]) == m and pos.s * (H.c[i] - H.ind("ema", 13)[i]) < 0 else None


@strat("SC-702", "13 and 34 EMA: the opposite-coloured candle that tests the 13 but never touches the 34", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.0), manage=_m702,
       notes="5-minute NIFTY candles. In a rising market the 13 EMA is above the 34 EMA and both point up. A red candle then dips to the 13 EMA and closes back above it, without touching the 34 EMA: the ATM call is bought at "
             "that close, without waiting for its high. In a falling market a green candle that reaches the 13 EMA and closes below it buys the ATM put. The stop is the 34 EMA. Two lots: one is sold at 1:2, the other is held until a candle "
             "closes on the wrong side of the 13 EMA, or to the stop.",
       filled="The video shows it on crypto and names no option: the ATM option is bought. A candle of the trend's own colour is no signal, as in the video. The trader takes a part of the profit at 1:1.5 or 1:2 without naming how much: one of two "
              "lots at 1:2. The stop at the 34 EMA is kept between 10 and 40 NIFTY points. The hint to take everything after one very big candle is optional in the video and left out. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); a, b = H.ind("ema", 13), H.ind("ema", 34); out = []
    for i in H.today("09:20", "14:45"):
        s = 1 if a[i] > b[i] else -1
        if not (s * (a[i] - a[i - 1]) > 0 and s * (b[i] - b[i - 1]) > 0) or P.color(H, i) != -s: continue
        far = H.l[i] if s > 0 else H.h[i]
        if s * (far - a[i]) <= 0 and s * (H.c[i] - a[i]) > 0 and s * (far - b[i]) > 0:
            m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, float(b[i])), rr=Q["rr_t"], itgt2=None, tag="13 EMA tested, 34 EMA not touched"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-703   YKNbCN96AyE
@strat("SC-703", "1-minute RSI divergence at the edge of the Bollinger Bands, to the opposite band", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", look=40, rr_min=2.0),
       notes="1-minute NIFTY candles with Bollinger Bands (20, 2) and the RSI (14). NIFTY makes a new low at the lower band, but the RSI makes a higher low than at the low before: a divergence. The ATM call is bought when NIFTY goes above the "
             "high of the green candle that follows. The stop is below the new low, the target is the upper band. A new high at the upper band with a lower RSI high buys the ATM put below the first red candle. If the target is not "
             "at least twice as far as the stop, the trade is skipped.",
       filled="The video names no option: the ATM option is bought. The low before is the last turning point at the band within 40 minutes; an equally deep low counts too, as in one example. The coloured candle must come within 3 minutes of the new low and "
              "its high must be passed within the next 5 minutes, before the low breaks. The target is the band's price at the entry. The trader sometimes leaves earlier, when NIFTY pauses near the band after 1:2: left out, as no rule is given. "
              "The stop is kept between 10 and 40 NIFTY points. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 1, 2); lo, _mid, hi = H.ind("bb", 20, 2.0); r = H.ind("rsi", 14); out = []; used = set()
    for i in H.today("09:17", "14:40"):
        s = P.color(H, i)
        if not s: continue
        x, band, far = (H.l, lo, hi) if s > 0 else (-H.h, -hi, lo); w = x[i - 3:i + 1]; j = i - 3 + int(np.argmin(w)); x2 = float(x[j])
        if j < H.off or (s, j) in used or not x2 <= band[j]: continue
        q = next((q for q in range(j - 3, max(j - Q["look"], 2) - 1, -1) if x[q] <= band[q] and x[q] <= min(x[q - 2], x[q - 1], x[q + 1], x[q + 2])), None)
        if q is None: continue
        if x2 > x[q] or float(x[q:j].min()) < x2 or not s * (r[j] - r[q]) > 0: continue
        used.add((s, j)); end = H.l[j] if s > 0 else H.h[j]; m = _taken(D, int(H.m[i]), H.h[i] if s > 0 else H.l[i], s, 5, end)
        if m is None: continue
        k = P.at(H, m); tg = float(far[k]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, end)
        if s * (tg - c) >= Q["rr_min"] * abs(c - st): out.append(I(D, s, m, st, tgt=tg, tag="RSI divergence at the " + ("lower" if s > 0 else "upper") + " band"))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ SC-704   ZShc1eiKlGo
@strat("SC-704", "Sloping 9 EMA touched by a hammer, normal or big candle, in-the-money option", "buy",
       P=dict(maxn=3, strike="itm1", t0="09:20", t1="14:45", rr_t=2.0, slope=.4),
       notes="5-minute NIFTY candles with only the 9 EMA, which must clearly slope; when it runs flat there is no trade. On a rising line a candle touches the EMA and closes above it: a hammer, a normal green candle or a big green one. "
             "The call one strike in the money is bought when NIFTY goes above that candle's high, with the stop at its low. On a falling line the mirror candle buys the put below its low, with the stop at its high. The target is twice the risk.",
       filled="How steep the line must be is not said: the 9 EMA moved at least 0.4 of an average candle over the last three candles. The candle's end must be passed within the next two candles, unless the stop is touched first. The trader names 1:1 to "
              "1:3 and mostly 1:2: 1:2 is used. The stop is kept between 10 and 40 NIFTY points. The trader is careful near support and resistance without giving a rule: left out. Two to three trades a day are enough for the trader: at most 3.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 9); out = []
    for i in H.today("09:19", "14:40"):
        s = 1 if e[i] > e[i - 3] else -1
        if abs(e[i] - e[i - 3]) < Q["slope"] * H.atr(i) or s * (e[i] - e[i - 1]) <= 0 or not s * (H.c[i] - e[i]) > 0: continue
        top, end = (H.h[i], H.l[i]) if s > 0 else (H.l[i], H.h[i])
        if s * (end - e[i]) > 0 or not (P.color(H, i) == s or P.pin(H, i) == s): continue
        m = _taken(D, int(H.m[i]), top, s, 10, end)
        if m is not None: out.append(I(D, s, m, P.stop_by(D, s, m, end), rr=Q["rr_t"], tag="candle on the sloping 9 EMA"))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ SC-705   nawQZfAN_Ow
@strat("SC-705", "First-hour range break with 9 and 21 EMA: puts at once, calls only after a pullback", "buy",
       P=dict(maxn=2, t0="09:29", t1="10:30", rr_t=2.0),
       notes="5-minute NIFTY candles with the 9 and the 21 EMA, only until 10:30, when premiums move best. NIFTY first rests in a sideways zone. A candle that closes below the zone and below both averages buys the ATM put at once, as falls are fast; the stop is "
             "that candle's high. After a close above the zone and both averages the trader waits for a pullback: the ATM call is bought when a green candle has dipped to the zone's top or the 9 EMA and closes above both averages, with the stop at the 21 EMA. It is a game of "
             "two or three candles: out at 1:2 or after 15 minutes. Two trades, then the day is over.",
       filled="The zones are drawn by hand: here the last 3 to 6 candles of the day, at most 1.6 (3 candles) to 2.4 (6 candles) times an average candle high. The pullback must come within 6 candles and may not close below the 21 EMA. The trader shows 1:2 to 1:3: 1:2 is used. The "
              "stop is kept between 10 and 40 NIFTY points. The trader shows it on Sensex and names no strike: here it is NIFTY with the ATM option. The trader allows trades in the second half too, but advises against them: left out.")
def _(D, Q):
    H = P.hist(D, 5); a, b = H.ind("ema", 9), H.ind("ema", 21); out = []; idx = H.today("09:15", "10:30"); wait = None
    for i in idx:
        m = int(H.m[i]); lo2, hi2 = min(a[i], b[i]), max(a[i], b[i])
        if wait is not None:                                                # a break upwards that waits for its pullback
            lev, n = wait
            if i - n > 6 or H.c[i] < b[i]: wait = None
            elif H.l[i] <= max(lev, a[i]) and P.color(H, i) > 0 and H.c[i] > hi2:
                out.append(I(D, 1, m, P.stop_by(D, 1, m, float(b[i])), rr=Q["rr_t"], hold_min=15, tag="zone broken upwards, pullback done")); wait = None; continue
        for n, k in ((6, 2.4), (5, 2.1), (4, 1.9), (3, 1.6)):
            z = P.box(H, i, n, k) if i - n >= H.off else None
            if z is None: continue
            if H.c[i] < z[1] and H.c[i] < lo2: out.append(I(D, -1, m, P.stop_by(D, -1, m, float(H.h[i])), rr=Q["rr_t"], hold_min=15, tag="zone broken downwards")); wait = None; break
            if H.c[i] > z[0] and H.c[i] > hi2: wait = (z[0], i); break
    return out


# ------------------------------------------------------------------------------------------------------ SC-706   h0jWHsP7J1I
@strat("SC-706", "15-minute range broken with the trend, then a 1-minute dip to the middle Bollinger Band", "buy",
       P=dict(maxn=3, t0="09:30", t1="14:45", wait=60),
       notes="The 15-minute chart finds the range and the trend: a green candle that closes above the range in a rising market gives the view for calls, a red one that closes below it in a falling market the view for puts. A break against the trend is not traded. The entry is on "
             "the 1-minute chart with Bollinger Bands (20, 2): NIFTY must come back to the middle band and then pass the top it had made before. The ATM call (or put) is bought there. The stop is just beyond the end of the dip, the target 1:1.",
       filled="The range is drawn by hand: here the last 4 to 8 candles of 15 minutes, at most 2 (4 candles) to 3 (8 candles) times an average candle high. The trend is NIFTY against its rising or falling 15-minute 20 EMA. The dip and the new top must come within 60 minutes, and a 1-minute close back inside the "
              "range ends the setup. A day that opens outside the range gives no signal, and neither does a break after 14:15: the trader leaves both out. The trader also offers the height of the move before the dip as a target; the simple 1:1 is used. The strike is not stated: ATM. The stop is kept between 10 and 40 "
              "NIFTY points. At most 3 trades a day.")
def _(D, Q):
    G, H = P.hist(D, 15), P.hist(D, 1, 2); mid = H.ind("bb", 20, 2.0)[1]; out = []
    for i in G.today("09:29", "14:15"):
        s = P.color(G, i); m0 = int(G.m[i])
        if not s or P.trend(D, m0) != s: continue
        for n, k in ((8, 3.0), (6, 2.5), (5, 2.2), (4, 2.0)):
            z = P.box(G, i, n, k)
            if z is None: continue
            edge = z[0] if s > 0 else z[1]
            if not s * (G.c[i] - edge) > 0 or not z[1] <= G.o[i] <= z[0]: continue
            top = float(s * (G.h[i] if s > 0 else G.l[i])); low, dip = NAN, False
            for m in range(m0 + 1, min(m0 + Q["wait"], T("14:45"), D.upto) + 1):
                q = P.at(H, m); h, l = (D.H[m], D.L[m]) if s > 0 else (-D.L[m], -D.H[m])
                if not np.isfinite(h) or int(H.m[q]) != m: continue
                if h > top:
                    if dip: out.append(I(D, s, m, P.stop_by(D, s, m, s * min(low, l)), rr=1.0, tag="range break, dip to the middle band")); break
                    top, low = float(h), NAN; continue
                low = l if low != low else min(low, l)
                if s * (D.C[m] - edge) < 0: break
                if l <= s * mid[q]: dip = True
            break
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ SC-707   9EKN03o3zeE
@strat("SC-707", "34 EMA crossed while the RSI crosses both 50 and its own average, bought beyond the candle", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.0, near=3),
       notes="5-minute NIFTY candles with the 34 EMA, and the RSI (14) with its own moving average. A candle that closes across the 34 EMA from below loads the setup. It fires only when, in the same move, the RSI crosses above 50 and above its own average. The ATM call is "
             "bought when NIFTY goes above that candle's high, with the stop at its low. The mirror, all three crossed downwards, buys the ATM put below the candle's low. The target is 1:2. If the RSI had crossed its average long before, there is no trade.",
       filled="'In the same move' means that all three crossings fall within three candles; the last of them is the signal candle. The RSI's average is the usual simple one of 14. The candle's end must be passed within the next three candles, unless the stop is touched first. The trader asks for at "
              "least 1:2 and may also hold to hand-drawn levels: 1:2 is used. The video shows Bank Nifty, NIFTY and shares and names no option: the ATM option is bought. The stop is kept between 10 and 40 NIFTY points. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); e, r = H.ind("ema", 34), H.ind("rsi", 14); out = []
    if "s07 rma" not in H._c: H._c["s07 rma"] = E.sma(r, 14)
    a = H._c["s07 rma"]; n = Q["near"]

    def crossed(x, y, i, s):                                                # x is beyond y now and was not within the last n candles
        return s * (x[i] - y[i]) > 0 and any(s * (x[q] - y[q]) <= 0 for q in range(i - n, i))
    half = np.full(len(r), 50.0); ok = lambda i, s: crossed(H.c, e, i, s) and crossed(r, half, i, s) and crossed(r, a, i, s)
    for i in H.today("09:19", "14:40"):
        for s in (1, -1):
            if not ok(i, s) or ok(i - 1, s): continue
            top, end = (H.h[i], H.l[i]) if s > 0 else (H.l[i], H.h[i]); m = _taken(D, int(H.m[i]), top, s, 15, end)
            if m is not None: out.append(I(D, s, m, P.stop_by(D, s, m, end), rr=Q["rr_t"], tag="34 EMA, RSI 50 and RSI average crossed"))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ SC-708   sc7JOJ_HJ8M
@strat("SC-708", "5 EMA sell-on-rise: a candle floating above the line fails at once, puts trailed after 1:3", "buy",
       P=dict(maxn=3, side="put", t0="09:20", t1="14:45", rr_t=3.0),
       notes="Only puts. On 5-minute NIFTY candles with the 5 EMA, a candle that stays wholly above the line without touching it is the alert candle: the rise is overstretched. If the very next candle closes below the alert candle's low, the ATM put is bought at that close; "
             "otherwise the next floating candle becomes the alert candle. The stop is above the alert candle's high. There is no fixed target: once 1:3 is reached the trade is trailed. Every candle that stays wholly below the 5 EMA then gives a new trailing stop, its high.",
       filled="The trader avoids the trade when a strong green candle meets only a weak red one: here the red candle's body must be at least as big as the alert candle's. Trailing begins at 1:3, the least the trader wants; a mere touch of the trailing level closes the trade. The stop is kept between 10 and 40 "
              "NIFTY points. The trader shows it on Sensex and gold: here it is NIFTY, and as the video names no option for the index, the ATM put. The call side is left for another video and is not played. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 5); out = []
    for i in H.today("09:20", "14:45"):
        j = i - 1
        if j < H.off or not (H.l[j] > e[j] and H.c[i] < H.l[j] and P.body(H, i) >= P.body(H, j)): continue
        m = int(H.m[i]); st = P.stop_by(D, -1, m, float(H.h[j])); c = float(D.Cf[m]); goal = c - Q["rr_t"] * (st - c); sig = np.zeros(375, bool); lev, on = NAN, False
        for q in range(m + 1, min(D.upto, 374) + 1):
            if on and D.H[q] > lev: sig[q] = True
            if D.L[q] <= goal: on = True
            k = P.at(H, q)
            if int(H.m[k]) == q and k > i and H.h[k] < e[k]: lev = float(H.h[k])
        out.append(I(D, -1, m, st, sig=sig, tag="candle above the 5 EMA failed"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-709   tsCtBDiOT7Y
@strat("SC-709", "2-minute breaks of structure with DMI 50 and VWAP, equal target and stop of 23 points", "buy",
       P=dict(maxn=7, t0="09:20", t1="14:45", pts=23.0),
       notes="2-minute NIFTY candles with VWAP and the two lines of the Directional Movement Index at length 50. When DI+ is above DI- and NIFTY is above VWAP, the trader waits for a rising structure: a high, then a higher low. A candle that closes above that high is a break of structure and buys the "
             "ATM call. In a falling structure below VWAP with DI- on top, a close below the last low buys the ATM put. Target and stop are both 23 NIFTY points, and every new break in the trend may be traded. Once a candle closes beyond the last higher low (or lower high), the "
             "structure has changed and that side is over until the DI lines cross again.",
       filled="The trader uses 50 points on Bank Nifty; scaled to NIFTY's level that is 23 points. Highs and lows are turning points with two candles on each side. A wick beyond the high is no break, as in the video. The advice to leave at cost when the market goes sideways has no exact "
              "rule: left out. At most 7 trades a day, as many as on the trader's example day. " + VWAP)
def _(D, Q):
    H = P.hist(D, 2, 2); _a, up, dn = H.ind("adx", 50); v = H.ind("vwap"); out = []; way, over = 0, False
    for i in H.today("09:15", "14:45"):
        w = 1 if up[i] > dn[i] else -1 if up[i] < dn[i] else 0
        if w != way: way, over = w, False
        if not w: continue
        L = P.last_swings(H, i - 1, -w, 2); m = int(H.m[i])
        if L and w * (H.c[i] - L[0][1]) < 0: over = True
        if over or len(L) < 2 or not w * (L[0][1] - L[1][1]) > 0 or not w * (H.c[i] - v[i]) > 0 or P.bos(H, i, w) is None: continue
        out.append(I(D, w, m, float(D.Cf[m]) - w * Q["pts"], pts=Q["pts"], tag="break of structure " + ("up" if w > 0 else "down")))
    return out


# ------------------------------------------------------------------------------------------------------ SC-710   CNwPvSvCS48
@strat("SC-710", "1-minute dip to the 20 average: one red and one green candle, 1:4, ten minutes at most", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=4.0, clean=10, big=25.0),
       notes="1-minute NIFTY candles with the simple 20 average. In a rising market NIFTY comes down to the rising line: a red candle touches it and the very next candle is green and closes above it. The ATM call is bought when NIFTY goes above the green candle's high; the stop is at the lower low of "
             "the two candles. A green candle that touches the falling line and then a red one that closes below it buy the ATM put below the red candle's low. The target is 1:4. If NIFTY had already been going back and forth across the line, there is no trade, nor with very big candles. Two trades a "
             "day at most, and none is held longer than ten minutes.",
       filled="'Not back and forth' means that the ten candles before the touch all closed on the trend's side; the touching candle itself may close just beyond the line, as in the video. The end of the second candle must be passed within the next two minutes, unless the stop is touched first. A stop further than 25 "
              "points away counts as a big candle, as in the trader's example. The trader's own stops are as small as 6 points, so the stop is at least 5 points here. The swing high, the trader's other target, is left out: 1:4 is the one worked out in the examples. The strike is not stated: ATM.")
def _(D, Q):
    H = P.hist(D, 1, 2); a = H.ind("sma", 20); out = []; n = Q["clean"]
    for i in H.today("09:20", "14:43"):
        s = P.color(H, i); j = i - 1
        if not s or j < H.off or P.color(H, j) != -s or not s * (H.c[i] - a[i]) > 0 or not s * (a[i] - a[i - 5]) > 0: continue
        if not s * ((H.l[j] if s > 0 else H.h[j]) - a[j]) <= 0 or not (s * (H.c[j - n:j] - a[j - n:j]) > 0).all(): continue
        top, end = (H.h[i], min(H.l[i], H.l[j])) if s > 0 else (H.l[i], max(H.h[i], H.h[j]))
        if abs(top - end) > Q["big"]: continue
        m = _taken(D, int(H.m[i]), top, s, 2, end)
        if m is not None: out.append(I(D, s, m, P.stop_by(D, s, m, end, least=5.0), rr=Q["rr_t"], hold_min=10, tag="two candles at the 20 average"))
    return out
