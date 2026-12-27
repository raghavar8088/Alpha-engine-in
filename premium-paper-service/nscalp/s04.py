"""Ten more NIFTY option-buying scalps, SC-401 to SC-410, from YouTube videos (27 Dec 2026). What a video leaves open is filled by the house rules of the
earlier sets and said in `filled`. Nothing was backtested or tuned."""
import numpy as np

from nscalp import pats as P
from nscalp.kit import strat, T, I, NAN


def _ends(H, mask):
    """exit array [375] from a true / false for every candle of H: True at the last minute of today's candles"""
    out = np.zeros(375, bool)
    for i in range(H.off, H.off + H.n):
        if np.isfinite(H.c[i]) and mask[i]: out[int(H.m[i])] = True
    return out


def _trail(D, H, s, m, stop, k=2):
    """exit array [375]: True in a minute that trades beyond the newest swing point (k candles each side) that is better than the stop, after minute m"""
    out = np.zeros(375, bool); lev = stop; pts = [(int(H.m[q]), p) for _, p, d, q in P.swings(H, k) if d == -s and H.m[q] > m]
    for q in range(m + 1, 375):
        for a, p in pts:
            if a == q - 1 and s * (p - lev) > 0: lev = p
        if lev != stop and (D.L[q] < lev if s > 0 else D.H[q] > lev): out[q] = True
    return out


# ------------------------------------------------------------------------------------------------------ SC-401   jlrVt96xvhg


# ------------------------------------------------------------------------------------------------------ SC-402   _NSyngsp4C0
@strat("SC-402", "First-hour range on 1 minute: break, small pullback, second break, 10:15 to 11:15 only", "buy",
       P=dict(maxn=2, t0="10:16", t1="11:14", rr_t=1.0, back=1.5),
       notes="The high and low of the first hour (9:15 to 10:15) are marked and the chart is changed to 1 minute. NIFTY must go beyond the high, pull back a little, and then trade above the top it made before the pullback: the ATM call is "
             "bought. Below the low the same steps buy the ATM put. Entries are taken only until 11:15. The stop is just behind the pullback and the target is equal to the risk; an open trade is held until one of the two is reached.",
       filled="How deep the pullback must be is not said: at least 1.5 average 1-minute candles away from the top (or bottom); it may dip back into the range, as in the trader's examples. The trader shows it on Bank Nifty options and futures: here it is "
              "NIFTY with the ATM option of this week. The stop is kept between 10 and 40 NIFTY points. The trader takes a second entry in the hour after a stop: at most 2 trades a day. What is still open is closed at 15:15.")
def _(D, Q):
    H = P.hist(D, 1, 2); hi, lo = P.first_range(D, 60); out = []
    if not hi > lo: return out
    for s, lev in ((1, hi), (-1, lo)):
        top = back = None
        for i in H.today("10:15", "11:14"):
            m = int(H.m[i]); far, near = (H.h[i], H.l[i]) if s > 0 else (H.l[i], H.h[i])
            if top is None:
                if s * (far - lev) > 0: top = far
                continue
            if back is not None and s * (far - top) > 0:
                out.append(I(D, s, m, P.stop_by(D, s, m, back), rr=Q["rr_t"], tag="second break of the first-hour " + ("high" if s > 0 else "low"))); top, back = far, None; continue
            if s * (far - top) > 0: top = far; continue
            if back is not None: back = min(back, near) if s > 0 else max(back, near)
            elif s * (top - near) >= Q["back"] * H.atr(i): back = near
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ SC-403   czz3tUHiczU
@strat("SC-403", "One-day EMA and Supertrend agree, entry when a later candle closes beyond that candle", "buy",
       P=dict(maxn=3, t0="09:24", t1="14:45", n=75, wait=3),
       notes="A 5-minute chart with an EMA as long as one full day of candles and the Supertrend. The trend is up when NIFTY is above that EMA. The first candle on which the EMA and the Supertrend point the same way is only marked. When one "
             "of the next candles closes above its high the ATM call is bought; for a fall, a close below its low buys the ATM put. The stop is the other end of the marked candle and is moved up behind each new swing low "
             "(for a put: down behind each new swing high). There is no fixed target. Supertrend signals against the EMA are ignored.",
       filled="The trader shows it on Bitcoin, where one day is 288 five-minute candles; a NIFTY day has 75, so the EMA is 75 long. The Supertrend keeps its usual setting (10, 3). The close beyond the marked candle must come within the "
              "next three candles, while both still agree: the examples show the next candle and a slightly later one. A swing low is a candle with a lower low than the two on each side. The stop is kept between 10 and "
              "40 NIFTY points at the start. The trader says the trade may also be closed when a reversal is seen, without a rule: left out. The video names no option: the ATM option is bought. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", Q["n"]); d = H.ind("st", 10, 3.0)[1]; out = []
    side = lambda i: 1 if H.c[i] > e[i] and d[i] > 0 else -1 if H.c[i] < e[i] and d[i] < 0 else 0
    mark = None; idx = H.today("09:15", "14:45")
    for i in idx:
        s = side(i)
        if not s: mark = None; continue
        if side(i - 1) != s: mark = (i, s); continue
        if mark is None or mark[1] != s: continue
        q = mark[0]
        if i - q > Q["wait"]: mark = None; continue
        if s * (H.c[i] - (H.h[q] if s > 0 else H.l[q])) > 0:
            m = int(H.m[i]); mark = None; stop = P.stop_by(D, s, m, H.l[q] if s > 0 else H.h[q])
            if m >= T("09:24"): out.append(I(D, s, m, stop, sig=_trail(D, H, s, m, stop), tag="one-day EMA and Supertrend agree"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-404   3BBr0KuVdT8


# ------------------------------------------------------------------------------------------------------ SC-405   x23VKb22dPU
@strat("SC-405", "The first 5-minute candle's colour picks one line; each return to it is traded", "buy",
       P=dict(maxn=3, t0="09:29", t1="14:45", rr_t=2.0, tol=.0002),
       notes="Only one line is drawn. If the first 5-minute candle closes red, its high is marked; if it closes green, its low. After a red first candle NIFTY must at some time of the day close above the line with a green candle. That is not bought. When NIFTY "
             "later comes back down to the line and a 5-minute candle closes green above it, the ATM call is bought. After a green first candle NIFTY must close below its low, come back up to it and close red: the ATM put is bought. Every new return "
             "to the line may be traded again. The stop is just beyond the line and the entry candle, the target twice the risk.",
       filled="The video gives no target, only that small scalps aim for 5 to 10 points and this setup often gives far more: 2 x the risk. 'Comes back to the line' means that the candle touches it or comes within about 5 points, and that the candle before it "
              "had closed on the far side. The stop is kept between 10 and 40 NIFTY points. A first candle without a body is no signal. The video names no option: the ATM option is bought. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); idx = H.today("09:15", "14:45"); out = []
    if not idx or int(H.t0[idx[0]]) != 0: return out
    f = idx[0]; s = -P.color(H, f)
    if not s: return out
    lev = float(H.h[f] if s > 0 else H.l[f]); tol = Q["tol"] * lev; gone = False
    for i in idx[1:]:
        good = s * (H.c[i] - lev) > 0 and P.color(H, i) == s; x = H.l[i] if s > 0 else H.h[i]
        if not gone: gone = good; continue
        if good and s * (H.c[i - 1] - lev) > 0 and s * (x - lev) <= tol:
            m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, min(x, lev) if s > 0 else max(x, lev)), rr=Q["rr_t"], tag="back at the first candle's " + ("high" if s > 0 else "low")))
    return out


# ------------------------------------------------------------------------------------------------------ SC-406   16JdPj6EvOk
@strat("SC-406", "Guppy average bands fully apart and RSI through 70 or 30 on 2 minutes, bought as momentum", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.0, wait=5),
       notes="A 2-minute chart with the Guppy averages (six short EMAs from 3 to 15, six long ones from 30 to 60) and the RSI. When all short averages have left the long ones upwards and the RSI rises above 70, that candle is marked; the ATM call is "
             "bought when NIFTY trades above its high. When all short averages lie below the long ones and the RSI falls under 30, the ATM put is bought below the candle's low. The RSI above 70 is read as strength, not as a reason to sell. The "
             "stop is the other end of the marked candle, the target twice the risk.",
       filled="The bands are the usual ones: 3, 5, 8, 10, 12, 15 and 30, 35, 40, 45, 50, 60; the RSI is 14 long. A signal is the first candle on which both are true, and its high must be passed within the next five candles, as long as the stop is not touched "
              "first. The trader prefers an RSI that has come up from the lower end over one that has been high for long: it must have been on the other side of 50 since the last signal in the same direction. No stop or target is given: "
              "beyond the marked candle, 10 to 40 NIFTY points, and 2 x the risk. The trader shows it on Fin Nifty and a mid-cap index and names no option: the ATM option of NIFTY is bought. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 2, 3); r = H.ind("rsi", 14); out = []
    if "s04 gmma" not in H._c:
        a, b = np.array([H.ind("ema", n) for n in (3, 5, 8, 10, 12, 15)]), np.array([H.ind("ema", n) for n in (30, 35, 40, 45, 50, 60)])
        H._c["s04 gmma"] = (a.min(0), a.max(0), b.min(0), b.max(0))
    a0, a1, b0, b1 = H._c["s04 gmma"]; ready = {1: True, -1: True}
    side = lambda i: 1 if a0[i] > b1[i] and r[i] > 70 else -1 if a1[i] < b0[i] and r[i] < 30 else 0
    for i in range(max(H.off - 60, 61), H.off + H.n):
        if not np.isfinite(H.c[i]): continue
        if r[i] < 50: ready[1] = True
        if r[i] > 50: ready[-1] = True
        s = side(i)
        if s and ready[s]:
            ready[s] = False
            if i < H.off: continue
            top, end, e = (H.h[i], H.l[i], int(H.m[i])) if s > 0 else (H.l[i], H.h[i], int(H.m[i]))
            for m in range(e + 1, min(e + 2 * Q["wait"], T("14:45")) + 1):  # the marked candle's end is passed
                if D.L[m] <= end if s > 0 else D.H[m] >= end: break
                if D.H[m] > top if s > 0 else D.L[m] < top:
                    if m >= T("09:20"): out.append(I(D, s, m, P.stop_by(D, s, m, end), rr=Q["rr_t"], tag="bands apart, RSI " + ("above 70" if s > 0 else "below 30")))
                    break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ SC-407   bpmTb1pTciw
@strat("SC-407", "1-minute M or W on the right side of the 100 double EMA, morning only", "buy",
       P=dict(maxn=2, strike="itm1", t0="09:20", t1="12:00", rr_t=1.0),
       notes="A 1-minute chart with a double EMA of 100 candles and the 10 and 20 EMA. Below the double EMA, with the 10 EMA under the 20 EMA, the trader waits for an M: a high, a lower high, and then a 1-minute close under the low between them. That close buys a put "
             "one strike in the money, with the stop above the second high. Above the double EMA, with the 10 EMA over the 20 EMA, a W with a higher second low buys the call. Two lots: one is sold at 1:1, the other is held until a candle closes back "
             "beyond both short averages. Only from the open to 12:00, at most two trades.",
       filled="The trader first looks at yesterday's move from 14:00 to 15:30 and expects it to go on; if it fails, the opposite is traded. As both directions are allowed in the end and the averages decide, this move is only noted with each trade. The turning points are "
              "highs and lows beyond the two candles on each side, all of today. The trader would like the W close to the double EMA, without a number: left out; so is the MACD, called an extra. The trader's further targets (1:2, 1:3, the day's "
              "high) are replaced by the exit at the averages, which is also named. It is taught on Bank Nifty with a stop of 35 to 45 points: here it is NIFTY, with the stop kept between 10 and 40 points.")
def _(D, Q):
    H = P.hist(D, 1, 1); d, a, b = H.ind("dema", 100), H.ind("ema", 10), H.ind("ema", 20); out = []; used = set()
    ex = {1: _ends(H, (H.c < a) & (H.c < b)), -1: _ends(H, (H.c > a) & (H.c > b))}
    X = D.prev_minutes(1)[T("14:00"):, 3]; X = X[np.isfinite(X)]; late = float(np.sign(X[-1] - X[0])) if len(X) else 0.0
    for i in H.today("09:20", "12:00"):
        s = 1 if H.c[i] > d[i] and a[i] > b[i] else -1 if H.c[i] < d[i] and a[i] < b[i] else 0
        if not s: continue
        L = P.last_swings(H, i, -s, 2, 2, today=True)
        if len(L) < 2: continue
        (q, new), (p, old) = L
        if s * (new - old) <= 0 or (q, s) in used: continue
        neck = float(H.h[p:q + 1].max() if s > 0 else H.l[p:q + 1].min())
        if s * (H.c[i] - neck) <= 0: continue
        used.add((q, s))
        if q + 1 < i and (s * (H.c[q + 1:i] - neck) > 0).any(): continue     # it had closed beyond the middle before
        m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, new), rr=Q["rr_t"], itgt2=None, sig=ex[s],
                                      tag=("W" if s > 0 else "M") + (", with" if late == s else ", against") + " yesterday's late move"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-408   klAPtctg9QY
@strat("SC-408", "Yesterday's range broken, then a hammer or engulfing candle at the retest, before 11:45", "buy",
       P=dict(maxn=2, t0="09:34", t1="11:44", rr_t=2.0, tol=.0005, wait=3),
       notes="Yesterday's high and low are marked. First a whole 15-minute candle must close above the high or below the low; a wick outside does not count. Then, on the 5-minute chart, NIFTY must come back to the broken line. A hammer or a bullish engulfing "
             "candle there buys the ATM call as soon as NIFTY goes above that candle's high; an inverted hammer or a bearish engulfing candle at yesterday's low buys the ATM put below its low. The stop is just behind this candle, the target twice the "
             "risk. No such candle, no trade, and nothing after the first two and a half hours.",
       filled="The candle, or for an engulfing one the candle before it, must come within about 12 NIFTY points of the line, and the close must be back outside yesterday's range; a dip inside the range before that is allowed, as in the trader's example. Its "
              "end must be passed within the next three candles, before the stop is touched. The lower wick of a hammer is at least twice its body. The stop is kept between 10 and 40 NIFTY points. The video names no option: the ATM option is bought. At most 2 "
              "trades a day.")
def _(D, Q):
    G, H = P.hist(D, 15), P.hist(D, 5); out = []; tol = Q["tol"] * D.PC
    for s, lev in ((1, D.PH), (-1, D.PL)):
        g = next((i for i in G.today("09:15", "11:44") if s * (G.c[i] - lev) > 0), None)
        if g is None: continue
        free = -1
        for i in H.today("09:15", "11:40"):
            m = int(H.m[i])
            if m <= int(G.m[g]) or m <= free or not s * (H.c[i] - lev) > 0: continue
            e = P.engulf(H, i) == s
            if not (e or P.pin(H, i) == s): continue
            j = i - 1 if e and i - 1 >= H.off else i
            near = min(H.l[i], H.l[j]) if s > 0 else max(H.h[i], H.h[j])
            if s * (near - lev) > tol: continue
            top, end = (H.h[i], H.l[i]) if s > 0 else (H.l[i], H.h[i])
            for q in range(m + 1, min(m + 5 * Q["wait"], T("11:44")) + 1):
                if D.L[q] <= end if s > 0 else D.H[q] >= end: break
                if D.H[q] > top if s > 0 else D.L[q] < top:
                    free = q; out.append(I(D, s, q, P.stop_by(D, s, q, end), rr=Q["rr_t"], tag=("engulfing" if e else "hammer") + " at yesterday's " + ("high" if s > 0 else "low"))); break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ SC-409   0taQrn25LXI
@strat("SC-409", "15-minute candle across the 9 EMA: 70% beyond, buy at once; 30%, wait for a second candle", "buy",
       P=dict(maxn=3, t0="09:29", t1="14:45", rr_t=1.0, full=.7, part=.3, wait=2),
       notes="15-minute NIFTY candles with the 9 EMA. A candle that closes across the average is measured: if at least 70% of it lies beyond the average, the ATM call (upwards) or put (downwards) is bought at its close. If only 30% to 70% lies beyond, "
             "the trader waits until a following candle closes beyond that candle's high (for a put, its low). Less than 30% is no signal. The stop is the other end of the crossing candle. Two lots: one is sold at 1:1; for the other the stop goes to "
             "the entry price and then behind each finished candle.",
       filled="The share is measured on the whole candle with its wicks; the trader speaks of the candle in one place and of its body in another. The crossing candle is one that closes on the other side of the average than the candle before. The second "
              "candle may be one of the next two. The trader asks for 1:1 and also for a trailing stop, without saying how: hence the two lots and the stop behind each finished 15-minute candle, once that is better than the entry price. The trader also "
              "allows 5-minute candles but calls 15 minutes the best. The stop is kept between 10 and 40 NIFTY points. The strike is not stated: ATM. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 15); e = H.ind("ema", 9); out = []; mark = None

    def add(i, s, end, how):
        m = int(H.m[i]); ref = float(D.Cf[m]); lev = NAN; g = np.zeros(375, bool)
        for j in range(i + 1, H.off + H.n):                                 # during candle j: the end of the candle before, once better than the entry
            x = H.l[j - 1] if s > 0 else H.h[j - 1]
            if j - 1 > i and np.isfinite(x) and s * (x - ref) > 0 and not s * (x - lev) <= 0: lev = x
            if lev == lev:
                for q in range(int(H.t0[j]), min(int(H.t0[j]) + 15, 375)): g[q] = D.L[q] < lev if s > 0 else D.H[q] > lev
        out.append(I(D, s, m, P.stop_by(D, s, m, end), rr=Q["rr_t"], itgt2=None, ibe=1.0, sig=g, tag=how))

    for i in H.today("09:29", "14:45"):
        s = 1 if H.c[i] > e[i] else -1
        if s * (H.c[i - 1] - e[i - 1]) <= 0:                                # crossed
            mark = None; r = P.rng(H, i)
            if not r > 0: continue
            k = min((H.h[i] - e[i]) if s > 0 else (e[i] - H.l[i]), r) / r; end = H.l[i] if s > 0 else H.h[i]
            if k >= Q["full"]: add(i, s, end, "70% beyond the 9 EMA")
            elif k >= Q["part"]: mark = (i, s, end)
        elif mark is not None and mark[1] == s and i - mark[0] <= Q["wait"]:
            if s * (H.c[i] - (H.h[mark[0]] if s > 0 else H.l[mark[0]])) > 0: add(i, s, mark[2], "second candle beyond the 9 EMA"); mark = None
    return out


# ------------------------------------------------------------------------------------------------------ SC-410   vIv0rsdAbQQ
@strat("SC-410", "Flat Bollinger Bands and a strong 3-minute candle that touches none of three averages", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=1.5, flat=.5, share=.6),
       notes="A 3-minute chart with the Bollinger Bands and the 7 and 15 EMA. Trades are looked for only while the bands run flat; when they slope up or down, nothing is done. The signal is a strong green candle that stands wholly above the 7 EMA, the 15 EMA and the "
             "middle line of the bands without touching them: the ATM call is bought when the very next candle goes above its high. A strong red candle wholly below all three buys the ATM put when the next candle goes below its low. The stop is the other end "
             "of the signal candle, the target 1.5 times the risk.",
       filled="'Flat' has no number in the video: the middle line moved at most half an average candle in the last five candles. A strong candle has a body of at least 60% of its height and is at least of average size. The bands are the usual 20 and 2, which matches the "
              "middle line of 20 the trader names. The stop is shown on the chart only; it is kept between 10 and 40 NIFTY points. The strike is not stated: ATM. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 3); a, b, c = H.ind("ema", 7), H.ind("ema", 15), H.ind("sma", 20); out = []
    for i in H.today("09:18", "14:42"):
        s = P.strong(H, i, Q["share"])
        if not s or abs(c[i] - c[i - 5]) > Q["flat"] * H.atr(i): continue
        if not (H.l[i] > max(a[i], b[i], c[i]) if s > 0 else H.h[i] < min(a[i], b[i], c[i])): continue
        top, end, e = (H.h[i], H.l[i], int(H.m[i])) if s > 0 else (H.l[i], H.h[i], int(H.m[i]))
        for m in range(e + 1, min(e + 3, 374) + 1):
            if D.L[m] <= end if s > 0 else D.H[m] >= end: break
            if D.H[m] > top if s > 0 else D.L[m] < top:
                if m >= T("09:20"): out.append(I(D, s, m, P.stop_by(D, s, m, end), rr=Q["rr_t"], tag="strong candle clear of the averages, flat bands"))
                break
    return out
