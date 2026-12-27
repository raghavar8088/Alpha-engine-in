"""Ten NIFTY option-buying scalps, each from a YouTube video that no earlier set had read (27-28 Dec 2026, part 6). What a video leaves open is filled by the
same house rules as in the earlier video sets and said in `filled`. Nothing was backtested or tuned."""
import numpy as np

from nscalp import eng as E, pats as P
from nscalp.kit import strat, T, I, NAN

VWAP = "NIFTY itself has no traded volume, so VWAP here is the day's average price with equal weight for every minute. "


def _ends(H, mask):
    """exit array [375] from a true / false for every candle of H: True at the last minute of today's candles"""
    out = np.zeros(375, bool)
    for i in range(H.off, H.off + H.n):
        if np.isfinite(H.c[i]) and mask[i]: out[int(H.m[i])] = True
    return out


def _taken(D, m0, level, s, n, bad=None):
    """the first of the n minutes after m0 in which NIFTY trades beyond `level` in direction s; None if it reaches `bad` (the stop) before that"""
    for m in range(m0 + 1, min(m0 + n, 374) + 1):
        if bad is not None and (D.L[m] <= bad if s > 0 else D.H[m] >= bad): return None
        if D.H[m] > level if s > 0 else D.L[m] < level: return m
    return None


def _way(H, k=2):
    """the running direction of the market's structure at every candle: +1 after a close above the last swing high, -1 after a close below the last swing low"""
    if ("s06 way", k) not in H._c:
        out = np.zeros(len(H.c), int); w = 0
        for i in range(1, len(H.c)):
            if np.isfinite(H.c[i]): w = 1 if P.bos(H, i, 1, k) is not None else -1 if P.bos(H, i, -1, k) is not None else w
            out[i] = w
        H._c["s06 way", k] = out
    return H._c["s06 way", k]


# ------------------------------------------------------------------------------------------------------ SC-601   Mwa9PQm5h9c
def _free_ride(D, Q, pos, m):
    """two candles after the entry the stop goes to cost; from then on it follows the end of the candle before"""
    if pos.m0 < 0 or m < pos.m0 + 6: return None
    if pos.pnl(m) <= 0: return "back at cost"
    H = P.hist(D, 3); i = P.at(H, m) if (m + 1) % 3 == 0 else P.at(H, m) + 1      # the running candle; its forerunner is finished
    if i - 1 >= H.off and (D.L[m] < H.l[i - 1] if pos.s > 0 else D.H[m] > H.h[i - 1]): return "trailed behind the last candle"
    return None


@strat("SC-601", "Bollinger band touched at a level, then level and trend line broken back on 3 minutes", "buy",
       P=dict(maxn=3, t0="09:29", t1="14:45", look=10), manage=_free_ride,
       notes="3-minute NIFTY candles with Bollinger bands (20, 2). First NIFTY must touch the upper band at or above a resistance, where late buyers get trapped. When a candle then closes back under that "
             "level and under the rising line through the last swing lows, the ATM put is bought. A touch of the lower band at a support, then a close back above it and above the falling line of the "
             "swing highs, buys the ATM call. The stop is the end of the candle before. After two candles the stop goes to cost, then follows the end of the candle before; there is no fixed target.",
       filled="The trader draws the levels and the line by hand: here the levels are yesterday's high, low and close, the 15-minute swing points of the last days, today's first 15 minutes and round hundreds, "
              "and the line runs through the last two small turning points. The break must come within ten candles of the band's touch. The stop is kept between 10 and 40 NIFTY points. The trader prefers the falling side, but shows both. "
              "The strike is not stated: ATM. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 3); lo, mid, hi = H.ind("bb", 20, 2.0); out = []
    for s in (1, -1):
        j = lev = None; far = NAN                                           # j: the candle that touched the band, lev: the levels it reached
        for i in H.today("09:15", "14:45"):
            m = int(H.m[i]); end = H.l[i] if s > 0 else H.h[i]
            if (H.l[i] <= lo[i] if s > 0 else H.h[i] >= hi[i]): far = end if j is None else min(far, end) if s > 0 else max(far, end); j, lev = i, P.sr(D, m)
            if j is None: continue
            if i - j > Q["look"]: j = None; continue
            far = min(far, end) if s > 0 else max(far, end)
            if m < T("09:29") or not (P.line_break(H, i, s, 1) or P.line_break(H, i - 1, s, 1)): continue
            if any((far - 3 <= x < H.c[i]) if s > 0 else (H.c[i] < x <= far + 3) for x in lev):
                out.append(I(D, s, m, P.stop_by(D, s, m, min(H.l[i], H.l[i - 1]) if s > 0 else max(H.h[i], H.h[i - 1])), tag="back from the " + ("lower" if s > 0 else "upper") + " band, line broken")); j = None
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ SC-602   VNpg847zw30
@strat("SC-602", "Rectangle from a failed wick at a fresh 15-minute level, 1-minute close out of it", "buy",
       P=dict(maxn=3, t0="09:30", t1="14:45", wait=45),
       notes="The 15-minute chart gives the structure and a fresh level: an untested swing high above, or yesterday's high, when the structure points down; a swing low or yesterday's low when it points up. A "
             "15-minute candle must reach the level with its wick but not close beyond it. A rectangle is drawn from that candle's close to the end of the wick. When a 1-minute candle then "
             "closes out of it, away from the level, the ATM put (at a high) or call (at a low) is bought. The stop is behind the wick. Half is sold at the next support or resistance, the stop then goes to "
             "cost, and the rest aims for the day's low or high, or yesterday's.",
       filled="Structure is the side of the last swing point through which a 15-minute candle closed. 'Fresh' means no candle has reached the level since it was made. The 1-minute close must come within 45 minutes "
              "of the wick. The next level is the first one at least as far away as the stop. If the day's or yesterday's end is not beyond it, the second half runs on to the stop or 15:15. The trader sells 50 to 60% at the first target: "
              "half. The price gap near the level is called optional and is not asked for. The stop is kept between 10 and 40 NIFTY points. The strike is not stated: ATM. At most 3 trades a day.")
def _(D, Q):
    G, H = P.hist(D, 15), P.hist(D, 1, 2); w = _way(G); out = []
    for i in G.today("09:29", "14:44"):
        s = int(w[i]); hit = False
        if not s: continue
        L = [(a, p) for a, p, side, known in P.swings(G, 2) if side == -s and known < i] + [(G.off - 1, D.PL if s > 0 else D.PH)]
        ext, c = (G.l[i], G.c[i]) if s > 0 else (G.h[i], G.c[i])
        for a, p in L:
            if not (ext <= p < c if s > 0 else c < p <= ext): continue
            mid = G.l[a + 1:i] if s > 0 else G.h[a + 1:i]                   # fresh: nothing has reached it since
            if len(mid) and (mid.min() <= p if s > 0 else mid.max() >= p): continue
            hit = True; break
        if not hit: continue
        m0 = int(G.m[i])                                                    # the wick candle closes on the rectangle's edge: NIFTY is there
        for m in range(m0 + 1, min(m0 + Q["wait"], T("14:45")) + 1):
            x = D.C[m]
            if not np.isfinite(x): continue
            if s * (x - ext) < 0: break                                     # closed behind the wick: the level is lost
            if s * (x - c) > 0:
                st = P.stop_by(D, s, m, ext); r = abs(x - st); up, dn = P.around(P.sr(D, m), x, r); t = up if s > 0 else dn
                if not np.isfinite(t): t = x + s * r
                top, low = P.so_far(D, m); far = [z for z in ((top, D.PH) if s > 0 else (low, D.PL)) if s * (z - t) > 0]
                out.append(I(D, s, m, st, tgt=t, itgt2=(min(far) if s > 0 else max(far)) if far else None, ibe=abs(t - x) / r, tag="out of the rectangle at a fresh level")); break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ SC-603   KOuRWJsj2uI
def _harsi(H, n=14, smooth=8):
    """the open "Heikin Ashi RSI Oscillator": candles made from the RSI less 50 -> (open, high, low, close)"""
    if "s06 harsi" not in H._c:
        c, h, l = (E.rsi(x, n) - 50 for x in (H.c, H.h, H.l)); o = np.concatenate([[np.nan], c[:-1]]); hh, ll = np.fmax(h, l), np.fmin(h, l)
        cl = (o + hh + ll + c) / 4; op = np.full(len(c), np.nan)
        for i in range(len(c)):
            if not np.isfinite(cl[i]): continue
            op[i] = (op[i - 1] * smooth + cl[i - 1]) / (smooth + 1) if i and np.isfinite(op[i - 1]) else (o[i] + c[i]) / 2
        H._c["s06 harsi"] = op, np.fmax(hh, np.fmax(op, cl)), np.fmin(ll, np.fmin(op, cl)), cl
    return H._c["s06 harsi"]


@strat("SC-603", "Heikin Ashi RSI oscillator turns colour after its outer zone, 1-minute entry, two targets", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", zone=20.0),
       notes="The 5-minute chart carries the Heikin Ashi RSI Oscillator, which draws the RSI itself as smoothed candles. When its green candles have touched the upper zone and the colour then changes to red, the "
             "ATM put is bought. When red candles have touched the lower zone and the colour changes to green, the ATM call is bought. A change of colour away from the zones is ignored. The stop is the last swing point of the "
             "1-minute chart. Two lots: one is sold at 1 x the risk, the other at 2 x the risk.",
       filled="The indicator is public: RSI 14, with the smoothing of its open set to 8 as in the video, and zones that begin at RSI 70 and 30, its own setting. The trader opens the 1-minute chart only to enter and place the stop, so the entry "
              "is at the close of the 5-minute candle that changes colour. The stop is kept between 10 and 40 NIFTY points. The video shows Bitcoin and names no option: the ATM option is bought on NIFTY. Two targets mean two lots. At most "
              "3 trades a day.")
def _(D, Q):
    H, M1 = P.hist(D, 5), P.hist(D, 1, 2); o, h, l, c = _harsi(H); col = np.sign(c - o); out = []
    for i in H.today("09:20", "14:45"):
        s = int(col[i]) if np.isfinite(col[i]) else 0; j = i - 1
        if not s or col[j] != -s: continue
        hit = False
        while j > 0 and col[j] == -s: hit |= bool(l[j] <= -Q["zone"] if s > 0 else h[j] >= Q["zone"]); j -= 1
        if not hit: continue
        m = int(H.m[i]); q = P.at(M1, m); L = P.last_swings(M1, q, -s, 1, 3)
        if not L: continue
        a = L[0][0]; far = float(M1.l[a:q + 1].min()) if s > 0 else float(M1.h[a:q + 1].max()); st = P.stop_by(D, s, m, far); r = abs(D.Cf[m] - st)
        out.append(I(D, s, m, st, rr=1.0, itgt2=float(D.Cf[m] + 2 * s * r), tag="oscillator turned " + ("green" if s > 0 else "red")))
    return out


# ------------------------------------------------------------------------------------------------------ SC-604   WK80MUIIEu0 (1)
@strat("SC-604", "Break of structure, then the 61.8% pullback holds: back to the swing high", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", tol=.05),
       notes="5-minute NIFTY candles. A close above the last swing high is a break of structure, but nothing is bought yet. The Fibonacci tool is laid from the swing low to the new swing high, and the trader waits until NIFTY has given back "
             "about 61.8% of that move. When a green candle then closes back above that level, the ATM call is bought: stop a little under the swing low, target the swing high. The mirror after a close below the last swing low buys "
             "the ATM put.",
       filled="The video allows the 1-minute or the 5-minute chart: the 5-minute chart is used, where the swing is large enough for an option. The swing low is the lowest price between the broken high and the break. 'Near' the 61.8% level is within "
              "5% of the move. A candle that closes beyond the swing low ends the setup, and nothing is bought when the swing high is less than 10 NIFTY points away. The stop is kept between 10 and 40 NIFTY points. The strike is not stated: ATM. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for s in (1, -1):
        low = top = None; touched = False
        for i in range(max(H.off - 40, 5), H.off + H.n):
            if not np.isfinite(H.c[i]): break
            near, far = (H.l[i], H.h[i]) if s > 0 else (H.h[i], H.l[i])
            if low is not None and s * (H.c[i] - low) < 0: low = None
            if P.bos(H, i, s) is not None and not touched:
                a = P.last_swings(H, i - 1, s, 1)[0][0]; low = float(H.l[a:i + 1].min()) if s > 0 else float(H.h[a:i + 1].max()); top = far; continue
            if low is None: touched = False; continue
            if not touched and s * (far - top) > 0: top = far
            lev = P.fib(low, top, .618)
            if s * (near - lev) <= Q["tol"] * abs(top - low): touched = True
            if touched and P.color(H, i) == s and s * (H.c[i] - lev) > 0:
                m = int(H.m[i])
                if m >= T("09:20") and m <= T("14:45") and s * (top - H.c[i]) >= 10: out.append(I(D, s, m, P.stop_by(D, s, m, low), tgt=float(top), tag="61.8% pullback held"))
                low = None; touched = False
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ SC-605   WK80MUIIEu0 (2)
@strat("SC-605", "Bollinger squeeze breakout with high option volume, bought on the retest of the band", "buy",
       P=dict(maxn=3, t0="09:24", t1="14:45", rr_t=2.0, tight=.25, vol=1.5, wait=3),
       notes="3-minute NIFTY candles with Bollinger bands (20, 2). The bands must first lie close together, a squeeze. Then a candle closes outside a band with high volume; low volume is taken as a false break and left alone. The "
             "trader waits up to three candles for NIFTY to come back to the band and close in the direction of the break again; if it does not come back but holds outside, the trade is entered anyway. ATM call above, ATM put below. The stop "
             "is the middle line: the trade is closed when a candle closes on its other side.",
       filled="The video allows 1 to 5 minutes: 3 is used. A squeeze: in one of the last five candles the bands were narrower than in three quarters of the last 100 candles. NIFTY has no volume, so the contracts traded in this week's options near "
              "the money are used: at least 1.5 times the average of the ten candles before. No target is given: 2 x the risk. The first stop is kept between 10 and 40 NIFTY points. The strike is not stated: ATM. At most 3 trades a "
              "day.")
def _(D, Q):
    H = P.hist(D, 3); lo, mid, hi = H.ind("bb", 20, 2.0); w = (hi - lo) / mid; v = P.vol_bars(D, 3); out = []; ex = {1: _ends(H, H.c < mid), -1: _ends(H, H.c > mid)}; idx = H.today("09:24", "14:45"); free = -1
    for i in idx:
        if i <= free: continue
        s = 1 if H.c[i] > hi[i] and H.c[i - 1] <= hi[i - 1] else -1 if H.c[i] < lo[i] and H.c[i - 1] >= lo[i - 1] else 0
        if not s: continue
        ref = np.nanquantile(w[max(i - 100, 0):i], Q["tight"]); j = i - H.off; a = v[max(j - 10, 0):j]
        if not (w[i - 5:i] <= ref).any() or len(a) < 3 or not a.mean() > 0 or v[j] < Q["vol"] * a.mean(): continue
        for q in range(i + 1, min(i + Q["wait"], H.off + H.n - 1) + 1):
            if not np.isfinite(H.c[q]) or s * (H.c[q] - mid[q]) < 0: break
            band = hi[q] if s > 0 else lo[q]; back = (H.l[q] <= band if s > 0 else H.h[q] >= band) and P.color(H, q) == s and s * (H.c[q] - band) > 0
            if back or (q == i + Q["wait"] and s * (H.c[q] - (H.h[i] if s > 0 else H.l[i])) > 0):
                m = int(H.m[q]); free = q
                if m <= T("14:45"): out.append(I(D, s, m, P.stop_by(D, s, m, mid[q]), rr=Q["rr_t"], sig=ex[s], tag="squeeze broken, " + ("retest" if back else "no retest")))
                break
    return out


# ------------------------------------------------------------------------------------------------------ SC-606   eKqeei5PfXA
@strat("SC-606", "Trend of the 1-hour chart, 5-minute order block after a break, 1-minute structure shift", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", wait=30),
       notes="Trades go only with the big trend: up when the 1-hour chart last closed above a swing high, down when it last closed below a swing low. On the 5-minute chart NIFTY must have broken its last swing in that direction, which leaves an order "
             "block; without a break there is no trade. When NIFTY comes back into that block, the trader waits on the 1-minute chart until a candle closes beyond the last small swing in the direction of the trend, then buys the ATM call or put. The "
             "stop is behind the end of the pullback. Two lots: one sold at the first target, one at the second.",
       filled="The trader looks at the 4-hour chart first and the 1-hour chart second. NIFTY trades about six hours a day, so the 1-hour chart alone gives the trend. An order block is the last candle of the other colour before the break. The 1-minute shift must come within 30 "
              "minutes of the visit. The targets are drawn by eye: 1 and 2 x the risk. The stop is kept between 10 and 40 NIFTY points. The video shows gold and names no option: the ATM option is bought. At most 3 trades a day.")
def _(D, Q):
    G, F, H = P.hist(D, 60, 30), P.hist(D, 5), P.hist(D, 1, 2); w = _way(G); out = []; t = -99; used = set(); z0 = None; far = NAN
    for i in H.today("09:15", "14:45"):
        m = int(H.m[i]); g, f = P.at(G, m), P.at(F, m); s = int(w[g]) if g >= 0 else 0
        if not s or f < 1: continue
        end = H.l[i] if s > 0 else H.h[i]
        for lo, hi, q in P.order_block(F, f, s)[:3]:
            if (q, s) in used or not (end <= hi if s > 0 else end >= lo) or not (H.h[i] >= lo and H.l[i] <= hi): continue
            if z0 != (q, s): z0, far = (q, s), end
            t = m; break
        if z0 is None or z0[1] != s or m - t > Q["wait"]: z0 = None; continue
        far = min(far, end) if s > 0 else max(far, end)
        if m >= T("09:20") and P.bos(H, i, s) is not None:
            st = P.stop_by(D, s, m, far); used.add(z0); z0 = None
            out.append(I(D, s, m, st, rr=1.0, itgt2=float(D.Cf[m] + 2 * s * abs(D.Cf[m] - st)), tag="1-minute shift at the order block"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-607   oxfZeB1mclM
@strat("SC-607", "1-minute pin bar at a swing level, entry above its high, 1:3, done after the first win", "buy",
       P=dict(maxn=4, t0="09:20", t1="14:45", rr_t=3.0),
       notes="The swing highs and lows of NIFTY are marked as resistance and support. On the 1-minute chart a pin bar whose long wick reaches a support is the signal: the ATM call is bought when NIFTY goes above its high. A pin bar with its wick at a resistance buys the "
             "ATM put below its low. The stop is a little behind the level and the wick. The target is 1:3. An entry far away from the level is left alone, as its risk is too large. After the first trade that reaches its target the trader is done for "
             "the day.",
       filled="The levels are the swing points of the 1-minute chart today, those of the 15-minute chart of the last days, and yesterday's high and low. The wick is at least twice the body and twice the other wick. The pin bar must be at least as tall as an average candle, and be taken out within three "
              "minutes. 'Far' means that the entry is more than 20 NIFTY points from the level. The stop is 10 to 40 NIFTY points. The trader leaves the strike open: ATM. The video shows Bank Nifty: here it is NIFTY. Four to five trades a day are possible in the video: "
              "at most 4 here.")
def _(D, Q):
    H = P.hist(D, 1, 2); G = P.hist(D, 15); out = []
    for i in H.today("09:19", "14:42"):
        s = P.pin(H, i); m = int(H.m[i])
        if not s or P.rng(H, i) < H.atr(i - 1): continue
        g = P.at(G, m); L = [p for a, p, x, k in P.swings(H, 5) if a >= H.off and k <= i] + [p for a, p, x, k in P.swings(G, 2) if k <= g] + [D.PH, D.PL]
        a, b = (H.l[i], min(H.o[i], H.c[i])) if s > 0 else (max(H.o[i], H.c[i]), H.h[i])
        L = [x for x in L if a - 1 <= x <= b + 1]
        if not L: continue
        top, end = (H.h[i], H.l[i]) if s > 0 else (H.l[i], H.h[i]); q = _taken(D, m, top, s, 3, end)
        lev = min(L) if s > 0 else max(L)
        if q is None or s * (D.Cf[q] - lev) > 20: continue
        out.append(I(D, s, q, P.stop_by(D, s, q, min(lev, end) if s > 0 else max(lev, end)), rr=Q["rr_t"], end_on_tgt=True, tag="pin bar at a swing level"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-608   IsC6HAw7p8g
@strat("SC-608", "9, 15 and 200 EMA agree on the 1-hour and 5-minute charts, strong candle after a pullback", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", body=.7),
       notes="Three averages, the 9, 15 and 200 EMA, on two charts. Calls are only looked for when, on the 1-hour and on the 5-minute chart, the 9 EMA is above the 15 EMA and NIFTY is above the 200 EMA; puts when all of it is the other way round. If "
             "the charts disagree, the market is taken as sideways and nothing is traded. After a pullback to the 9 and 15 EMA on the 5-minute chart, a pin bar, an engulfing candle or a big candle with small wicks in the day's direction buys the ATM option at its "
             "close. The stop is behind that candle. The target is 1:2, or the next support or resistance when that comes first.",
       filled="The stop is not described: behind the signal candle, 10 to 40 NIFTY points. A big candle has a body of at least 70% of its height. 'After a pullback' means that the candle, or the one before it, reached the 9 EMA. The next level counts "
              "as the target only if it is at least 1 x the risk away. The video shows Bank Nifty: here it is NIFTY. The strike is not stated: ATM. At most 3 trades a day.")
def _(D, Q):
    G, H = P.hist(D, 60, 10), P.hist(D, 5); A, B, L = (G.ind("ema", n) for n in (9, 15, 200)); a, b, l = (H.ind("ema", n) for n in (9, 15, 200)); out = []
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); g = P.at(G, m)
        if g < 0: continue
        s = 1 if A[g] > B[g] else -1
        if not (s * (A[g] - B[g]) > 0 and s * (G.c[g] - L[g]) > 0 and s * (a[i] - b[i]) > 0 and s * (H.c[i] - l[i]) > 0 and s * (H.c[i] - a[i]) > 0): continue
        if not (min(H.l[i] - a[i], H.l[i - 1] - a[i - 1]) <= 0 if s > 0 else max(H.h[i] - a[i], H.h[i - 1] - a[i - 1]) >= 0): continue
        if not (P.pin(H, i) == s or P.engulf(H, i) == s or (P.color(H, i) == s and P.body(H, i) >= Q["body"] * P.rng(H, i) and P.rng(H, i) >= H.atr(i - 1))): continue
        st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); c = H.c[i]; r = abs(c - st); up, dn = P.around(P.sr(D, m), c, r); t = c + 2 * s * r
        if s > 0 and up < t: t = up
        if s < 0 and dn > t: t = dn
        out.append(I(D, s, m, st, tgt=float(t), tag="three averages agree on two charts"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-609   hcFn0F6tU_Y
@strat("SC-609", "Bollinger bands wholly on one side of VWAP: 1-minute reversal back into the band", "buy",
       P=dict(maxn=3, t0="09:35", t1="14:45", tight=.3, out=.25),
       notes="1-minute NIFTY candles with VWAP and Bollinger bands (20, 2). When both bands and the price are below VWAP, only calls are bought, as VWAP pulls the price back up; when all are above it, only puts. For a call a red candle must "
             "close outside the lower band and the next one close back inside and above that red candle, or a hammer must stick out of the band. The ATM call is bought when NIFTY goes above that candle's high, with the stop under "
             "its low. The put is the mirror at the upper band. No trade while the bands are squeezed together. Two lots: one is sold at 1:1, the other at 1:2.",
       filled="Squeezed means that the bands are as narrow as in the narrowest 30% of the last 100 candles. A hammer counts when at least a quarter of its height is outside the band. The candle must be taken out within three minutes, unless the stop is touched "
              "first. The trader wants room to the other band: it must be at least 1 x the risk away. The second half may go at 1:2 or at the other band: 1:2 is used. The stop is kept between 10 and 40 NIFTY points. The video shows a share and names no option: "
              "the ATM option is bought. " + VWAP + "At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 1, 2); lo, mid, hi = H.ind("bb", 20, 2.0); v = H.ind("vwap"); w = hi - lo; out = []
    for i in H.today("09:35", "14:42"):
        s = 1 if hi[i] < v[i] else -1 if lo[i] > v[i] else 0
        if not s or i - 1 < H.off or not s * (v[i] - H.c[i]) > 0: continue
        b, b0 = (lo[i], lo[i - 1]) if s > 0 else (hi[i], hi[i - 1])
        if s * (H.c[i] - b) <= 0: continue
        top, end = (H.h[i], H.l[i]) if s > 0 else (H.l[i], H.h[i])
        turn = s * (H.c[i - 1] - b0) < 0 and P.color(H, i - 1) == -s and P.color(H, i) == s and s * (H.c[i] - (H.h[i - 1] if s > 0 else H.l[i - 1])) > 0
        ham = P.pin(H, i) == s and s * (b - end) >= Q["out"] * P.rng(H, i)
        if not (turn or ham) or w[i] <= np.nanquantile(w[max(i - 100, 0):i], Q["tight"]): continue
        m = _taken(D, int(H.m[i]), top, s, 3, end)
        if m is None: continue
        st = P.stop_by(D, s, m, end); x = float(D.Cf[m]); r = abs(x - st)
        if s * ((hi[i] if s > 0 else lo[i]) - x) < r: continue
        out.append(I(D, s, m, st, rr=1.0, itgt2=x + 2 * s * r, tag="back into the band, " + ("hammer" if ham else "engulfing")))
    return out


# ------------------------------------------------------------------------------------------------------ SC-610   Yu31OGn7xw4
@strat("SC-610", "Trending day: first 15 minutes broken, then pullbacks to the 8 EMA with the Supertrend", "buy",
       P=dict(maxn=3, t0="09:35", t1="14:45", gap=1.0),
       notes="Only a trending day is played: NIFTY opened with a gap of at least 1%, or trades beyond yesterday's high or low, and only in that direction. Nothing is done in the first 15 minutes. Then a 5-minute candle must close beyond the high (for "
             "calls) or low (for puts) of these 15 minutes. The break itself is not bought: on the 3-minute chart the trader waits until NIFTY comes back to the 8 EMA and a candle closes in the day's direction there, with the Supertrend (10, 3) in "
             "the same colour. ATM call or put, stop a little behind that candle. Two lots: one is sold at 1:1, the other at 1:2.",
       filled="The trader mostly chooses shares that move 3% or more, but allows the index on a day as described: here it is always NIFTY. The candle must touch the 8 EMA and close on its right side. The trader sells half at 1:1, a quarter at 1:2 and trails the rest: here it is "
              "two halves. A stop behind the Supertrend is named as the wider choice and is not used. After a gap NIFTY must still be on the gap's side of yesterday's close. The stop is kept between 10 and 40 NIFTY points. No option is named: the ATM option is bought. At most 3 "
              "trades a day.")
def _(D, Q):
    F, H = P.hist(D, 5), P.hist(D, 3); e, d = H.ind("ema", 8), H.ind("st", 10, 3.0)[1]; hi, lo = P.first_range(D, 15); out = []; at = {}
    for i in F.today("09:34", "14:45"):
        for s, lev in ((1, hi), (-1, lo)):
            if s not in at and s * (F.c[i] - lev) > 0: at[s] = int(F.m[i])
    for i in H.today("09:35", "14:45"):
        m, c = int(H.m[i]), H.c[i]; s = 1 if c > D.PC else -1
        if at.get(s, 999) >= m or not (s * D.gap >= Q["gap"] or s * (c - (D.PH if s > 0 else D.PL)) > 0) or d[i] * s <= 0: continue
        near = H.l[i] if s > 0 else H.h[i]
        if s * (near - e[i]) > 0 or s * (c - e[i]) <= 0 or P.color(H, i) != s: continue
        st = P.stop_by(D, s, m, near); out.append(I(D, s, m, st, rr=1.0, itgt2=float(D.Cf[m] + 2 * s * abs(D.Cf[m] - st)), tag="back at the 8 EMA"))
    return out
