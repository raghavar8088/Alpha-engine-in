"""Coder 12: R1-195 R1-205 R1-210 R1-219 R1-245 R2-004 R2-014 (first-candle breaks, scalps on 1 and 2 minutes, an expiry-day hero-zero; all option buying)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, candle, first_break, hl, opt_intent, pivots, sig_from


@strat("R1-195", "First 5-minute candle broken, confirmed by a second close and open interest", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", tp=30.0, tr=15.0, big=227.0, flat=12, lo=.9, hi=1.1),
       notes="5-minute NIFTY: the high and low of the day's first candle are the borders. A candle closes beyond one of them, and a later candle closes beyond that "
             "breaking candle as well, with no close back inside in between: above the borders the ATM call is bought, below them the ATM put. Open interest must "
             "lean the same way, clearly more open puts than calls for a call and clearly fewer for a put; if it does not yet, the next candle that closes beyond "
             "the last one is looked at. Target 30 NIFTY points with a trailing stop. No trade after a giant first candle, and none for the rest of the day once "
             "NIFTY has closed inside the borders for a whole hour.",
       filled="No stop is taught: a 100-point stop on a Bank Nifty drawing is waved aside, 'keep trailing' is all that is said. Here it stands just inside the broken "
              "border, 10 to 40 NIFTY points away, and follows 15 points behind the best price once the trade is 15 points up. The target is spoken as 15 to 30 "
              "points on NIFTY: 30 is used. A put/call ratio 'around one, 0.9 or 1' means no trade: 0.9 to 1.1 here, counted over the recorded strikes (ATM +-10). "
              "The giant candle, about 500 Bank Nifty points, is 227 on NIFTY. 'Half an hour to an hour' sideways is taken as an hour, as in the example. Left "
              "out: the quick entry on the breaking candle (for risk takers), holding on for 200 points when 'sure', and the remark to take 5-minute trades. ATM of "
              "this week, 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); day = H.today("09:15", "14:45"); out = []
    if not day or H.t0[day[0]] != 0: return out
    hi, lo = float(H.h[day[0]]), float(H.l[day[0]]); br = None; inside = 0
    if hi - lo >= Q["big"]: return out
    for i in day[1:]:
        c = H.c[i]; s = 1 if c > hi else -1 if c < lo else 0
        if not s:
            br = None; inside += 1
            if inside >= Q["flat"]: break
            continue
        inside = 0
        if br is None or br[0] != s: br = [s, H.h[i] if s > 0 else H.l[i], False]; continue
        if br[2] or s * (c - br[1]) <= 0: continue
        m = int(H.m[i]); x = P.pcr(D, m); br[1] = H.h[i] if s > 0 else H.l[i]; br[2] = bool(x > Q["hi"] if s > 0 else x < Q["lo"])
        if br[2]:
            out.append(I(D, s, m, P.stop_by(D, s, m, hi if s > 0 else lo), pts=Q["tp"], itrail=(Q["tr"], Q["tr"]), tag="first candle, second close"))
    return out


@strat("R1-205", "Supertrend 10,3 touched and held on 1 minute, 1:1.5 scalp", "buy",
       P=dict(maxn=None, t0="09:29", t1="15:13", buf=.0001, rr_t=1.5),
       notes="1-minute NIFTY with Supertrend 10, 3, from 9:30. While the line is green, and was at the candle before, a candle that comes down to it (within 0.01%) and "
             "closes above it buys the ATM call of this week at that close; the mirror under a red line buys the put. The stop is that candle's low (high for the "
             "put) with 0.01% to spare, the target 1.5 times the risk, both watched on NIFTY. Out as well when Supertrend turns, and everything at 15:15. One "
             "position at a time and no limit of trades, as the video wants it: about ten a day, most of them over within a few minutes, as the stop is close.",
       filled="The captions swallow the first letter of 'one minute', just as they do in 'one lot': 1 minute. The buffer is 0.01%: the trader's own sum gives 2.2 points at "
              "NIFTY 22,215, and the stop is typed as 0.9999, so the 1.001 in the captions stands for 1.0001. Left out: the day's loss limit for one lot, "
              "because its figure is lost in the captions. New trades run up to the 15:15 exit, as in the video. Nothing else had to be filled.")
def _(D, Q):
    H = P.hist(D, 1, 1); ln, dr = E.supertrend(H.h, H.l, H.c, 10, 3.0); t = dr[H.off:]; b = Q["buf"]; out = []      # yesterday is warm-up enough
    with np.errstate(invalid="ignore"): turn = {s: sig_from(D, 1, t == -s) for s in (1, -1)}
    for i in H.today("09:29", "15:13"):
        s = 1 if dr[i] == 1 else -1 if dr[i] == -1 else 0
        if not s or dr[i - 1] != s or not s * (H.c[i] - ln[i]) > 0: continue
        far = H.l[i] if s > 0 else H.h[i]
        if s * (far - ln[i] * (1 + s * b)) <= 0:
            out.append(I(D, s, int(H.m[i]), float(far * (1 - s * b)), rr=Q["rr_t"], sig=turn[s], tag="Supertrend touched"))
    return out


def _turns(H, k):
    """the turning points of P.swings, found in one go (a 1-minute chart is long): [(index, price, +1 high / -1 low)], each known k candles later"""
    key = ("s12", k)
    if key not in H._c:
        out = []
        for x, s in ((H.h, 1), (-H.l, -1)):
            if len(x) <= 2 * k: continue
            W = np.lib.stride_tricks.sliding_window_view(x, 2 * k + 1); mid = W[:, k]
            with np.errstate(invalid="ignore"): f = (mid > W[:, :k].max(1)) & (mid >= W[:, k + 1:].max(1))
            out += [(int(i) + k, float(s * mid[i]), s) for i in np.flatnonzero(f)]
        H._c[key] = sorted(out)
    return H._c[key]


def _fib_pullbacks(H, k, least):
    """The chart read candle by candle. A close beyond the last turning high or low breaks it: the first break against the running direction is the change of
    character, every further one in the new direction a break of structure. That break's leg (from the end of the last correction to the farthest price so
    far) is then watched until its 78.6% line is touched. -> [(index of the candle that closes in the trade's direction inside 50 to 61.8%, side, the 61.8%
    line, the 78.6% line, the end of the leg)], one a leg"""
    tp = _turns(H, k); p = 0; last = {1: None, -1: None}; d = 0; leg = None; out = []; o, h, l, c = (x.tolist() for x in (H.o, H.h, H.l, H.c))
    for i in range(len(c)):
        if c[i] != c[i]: continue
        while p < len(tp) and tp[p][0] + k < i: last[tp[p][2]] = tp[p]; p += 1
        for s in (1, -1):
            q = last[s]
            if q is None or s * (c[i] - q[1]) <= 0: continue
            last[s] = None
            if d != s: d, leg = s, None; continue
            a, b = float(np.nanmin(H.l[q[0]:i + 1])), float(np.nanmax(H.h[q[0]:i + 1])); leg = [s, a if s > 0 else b, b if s > 0 else a, i]
        if leg is None or i <= leg[3]: continue
        s, a, b = leg[:3]; far, near = (h[i], l[i]) if s > 0 else (l[i], h[i])
        if s * (far - b) > 0: b = leg[2] = far
        z50, z61, z78 = (P.fib(a, b, x) for x in (.5, .618, .786))
        if s * (near - z78) <= 0: leg = None; continue
        if abs(b - a) >= least and s * (near - z50) <= 0 and s * (c[i] - z61) >= 0 and s * (z50 - c[i]) >= 0 and s * (c[i] - o[i]) > 0:
            out.append((i, s, z61, z78, b)); leg = None
    return out


@strat("R1-210", "Change of character, break of structure, then the 50 to 61.8% pullback, 1-minute", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", k=5, least=30.0),
       notes="1-minute NIFTY, read by its turning points. A close beyond the last turning high or low against the running direction is the change of character, the next "
             "one in the new direction the break of structure. From then on a Fibonacci is laid over each new leg, from the end of the last correction to the "
             "farthest price so far. In a rising leg the first candle that closes green inside the 50 to 61.8% zone buys the ATM call: stop at the 78.6% line, target the high "
             "where the correction began. Once NIFTY has gained as much as was risked, the stop moves to the 61.8% line. A falling leg mirrors it with the put.",
       filled="Turning points are not defined: a high or low with 5 candles on each side, on yesterday's and today's chart. Legs under 30 points are passed over, "
              "their stop would be a few points only (the leg shown near 25,850 was about 70 points). A confirmation candle is wanted but not described: it is the "
              "candle closing in the trade's direction inside the zone, where the entry must lie. When exactly the stop moves up is not said: after a "
              "gain of one risk. The video uses 1 minute and also allows 5 and 15. Targets beyond the old high are left to the viewer and not played. ATM of "
              "this week, 9:20 to 14:45 and three trades a day are ours. After a stop the same method simply goes on in the other direction.")
def _(D, Q):
    H = P.hist(D, 1, 1); out = []
    for i, s, z61, z78, end in _fib_pullbacks(H, Q["k"], Q["least"]):
        m = int(H.m[i])
        if not T("09:20") <= m <= T("14:45"): continue
        up, dn = (D.H, D.L) if s > 0 else (-D.L, -D.H); c = s * float(D.Cf[m]); ex = np.zeros(375, bool)
        with np.errstate(invalid="ignore"):
            f = np.flatnonzero(up[m + 1:] >= c + (c - s * z78))
            if len(f): q = m + 2 + int(f[0]); ex[q:] = dn[q:] <= s * z61
        out.append(I(D, s, m, z78, tgt=end, sig=ex, tag="50 to 61.8% pullback"))
    return out


@strat("R1-219", "NIFTY EMA 20/50 and RSI give the side, pullback on the option's 2-minute 9/21 EMA", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:44", rr_t=2.0),
       notes="5-minute NIFTY gives the side: EMA 20 above EMA 50 with RSI above 55 means calls, EMA 20 below EMA 50 with RSI below 45 means puts. When that reading "
             "begins, this week's ATM option of that side is picked and its own 2-minute chart is watched with EMA 9 and 21. While the 9 is above the 21, a dip "
             "to the 9 EMA that ends with a green candle closing back above it buys the option. No new trade from 2:45 pm on.",
       filled="The video gives no stop and no target: the stop stands just beyond NIFTY's low (for puts its high) during the dip, 10 to 40 points away, and the target is twice "
              "that risk. What counts as the turn after the dip is not described: the green candle back above the 9 EMA is ours. For calls RSI 55 is "
              "named first and used in the example, once later 45 is said: 55 is used. The call shown was the ATM one, the put cost only Rs 14: ATM is used "
              "for both. RSI length 14, the start at 9:20 and three trades a day are ours. 2:45 pm is the time the trader passes over as too late for a scalp.")
def _(D, Q):
    H = P.hist(D, 5); e20, e50, r = H.ind("ema", 20), H.ind("ema", 50), H.ind("rsi", 14); out = []; was = K = m1 = 0
    for i in H.today("09:15", "14:44"):
        s = 1 if e20[i] > e50[i] and r[i] > 55 else -1 if e20[i] < e50[i] and r[i] < 45 else 0; m0 = int(H.m[i])
        if s and s != was: K, m1 = D.atm(m0), m0
        was = s; O = P.opt_chart(D, s, K, 0, 2, 1) if s else None
        if O is None: continue
        e9, e21 = O.ind("ema", 9), O.ind("ema", 21)
        for m in range(max(m0, m1 + 1), m0 + 5):                              # the 2-minute candles that end while this 5-minute reading is the latest one
            j = O.off + m // 2
            if m % 2 == 0 or m > T("14:44") or not (e9[j] > e21[j] and P.pullback(O, j, e9, 1)): continue
            hi, lo = hl(D, m - 3, m + 1); out.append(I(D, s, m, P.stop_by(D, s, m, lo if s > 0 else hi), rr=Q["rr_t"], K=K, e=0, tag="option dips to its 9 EMA"))
    return out


@strat("R1-245", "First 5-minute candle break before 10:30, narrow CPR and candle up to 75 points", "buy",
       P=dict(maxn=2, t0="09:20", t1="10:29", cpr=75.0, big=75.0, mid=40.0),
       notes="NIFTY's first 5-minute candle sets the levels. The day is traded only if that candle is at most 75 points high and the central pivot range (CPR) at most "
             "75 points wide. The first 5-minute close above the candle buys the ATM call, the first one below it the ATM put, up to the close at 10:30. The stop "
             "is the candle's other end. If the candle is above 40 points the target lies its own size beyond the broken end (1:1), if it is smaller twice its "
             "size. When the first trade has been stopped, a break of the other side before 10:30 is traded too.",
       filled="The chart is not named and the stop never spoken, but the video's numbers settle both: the candle sizes read out (78.9 on 18 May, 42 on 30 May, 44 on 31 May "
              "2022) are those of NIFTY's 5-minute candles, and the 71.4 points of a 1:1 trade on 19 May are that day's candle, so the risk is the whole candle. "
              "For candles up to 40 points only 'above 40 it is 1:1' is said: 1:2 is ours. The CPR widths read out (13, 20 and 26 May) fit pivots made from "
              "the same day's prices, which nobody knows in the morning: here it is the usual CPR from yesterday's prices, so other days are filtered than in "
              "the video. No trade if the breaking candle already closes at the target. ATM of this week and the exit at 15:15 are ours.")
def _(D, Q):
    c, pv, out = candle(D, 0, 5), pivots(D), []
    if c is None or not (pv["TC"] - pv["BC"] <= Q["cpr"] and 1 < c["h"] - c["l"] <= Q["big"]): return out
    w = c["h"] - c["l"]; k = 1.0 if w > Q["mid"] else 2.0
    for s in (1, -1):
        b = first_break(D, c["h"], c["l"], 5, T("10:29"), tf=5, side=s)
        if b is None: continue
        lv, far = (c["h"], c["l"]) if s > 0 else (c["l"], c["h"]); out.append(I(D, s, b[1], far, tgt=lv + s * k * w, ref=lv, tag="first candle broken"))
    out.sort(key=lambda x: x["m"])
    if len(out) == 2: out[1]["after"] = "stop"
    return out


@strat("R2-004", "Expiry hero-zero: Rs 5 to 20 option on a level break, half booked at double", "buy",
       P=dict(strike="sig", days="exp_only", maxn=2, t0="09:20", t1="14:45", px=10.0, lo=5.0, hi=20.0),
       notes="Only on NIFTY's own expiry day. On 5-minute candles, when NIFTY closes through an important level in the direction of the day's trend, the option of that side "
             "that costs nearest to Rs 10 (Rs 5 to 20) is bought. There is no stop: the premium paid is the most that can be lost. Half is sold when the price "
             "has doubled, the rest runs on without a trailing stop until 15:15. Two entries a day at most, the second on a later break and in another contract.",
       filled="The captions mix up ATM and OTM, but the trader's own words settle it: out of the money, Rs 5 to 20, never Rs 1 or 2. Important levels and the trend are "
              "judged by eye: here yesterday's high, low and close, 15-minute turning points, round hundreds and today's opening range; the trend is NIFTY "
              "against its 15-minute EMA 20 and yesterday's close. Booking starts at 1:2 (they mean a double) or 1:3: the double is used, and half is sold where "
              "they speak of 20 to 40% of the profit. The day's money is split into two entries, as taught. Left out: the three setups explained in other videos, "
              "entries on a strong candle alone, and the rare trade against the trend after a sharp rejection. Chart and hours are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; have = set()
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); s = P.view(D, m); a, b = H.c[i - 1], H.c[i]
        if not s or s * (b - a) <= 0 or not any(s * (a - x) <= 0 < s * (b - x) for x in P.sr(D, m - 5)): continue
        K = D.by_premium(s, m, Q["px"], 0, Q["lo"], Q["hi"])
        if K is None or (s, K) in have: continue
        have.add((s, K)); out.append(opt_intent(s, m, K, 0, ptgt_x=1.0, ptgt2=None, overlap=True, tag="level broken on expiry day"))
        if len(out) == 2: break
    return out


@strat("R2-014", "1-minute MACD crossover, one call and one put a day, 20 NIFTY points", "buy",
       P=dict(maxn=2, t0="09:15", t1="14:45", tp=20.0),
       notes="1-minute NIFTY with MACD, read at each candle's close from the open on. When MACD crosses above its signal line the ATM call is bought, when it crosses below "
             "the ATM put: at most one call and one put a day, one at a time. Out after 20 NIFTY points in favour, when the two lines cross back, or at the stop. "
             "Both trades mostly come in the restless first half hour and last a few minutes only.",
       filled="No stop value is given, only that there must be one and that a small target with a large stop loses: it stands beyond the signal candle, 10 to 20 NIFTY "
              "points away. The exit when the lines cross back is taken from the remark that the put keeps running until the next crossover. MACD lengths are "
              "not spoken: 12, 26, 9. The strike is not named: ATM of this week, as the put shown gained half of NIFTY's move. The bot works from the opening "
              "bell; its last entry at 14:45 is ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); a, g, h = E.macd(H.c, 12, 26, 9); t = h[H.off:]; out = []
    with np.errstate(invalid="ignore"): back = {s: sig_from(D, 1, s * t < 0) for s in (1, -1)}
    for i in H.today("09:15", "14:45"):
        s = P.cross(a, g, i)
        if not s: continue
        m = int(H.m[i]); st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i], most=Q["tp"])
        out.append(I(D, s, m, st, pts=Q["tp"], sig=back[s], oco="call" if s > 0 else "put", tag="MACD cross"))
    return out
