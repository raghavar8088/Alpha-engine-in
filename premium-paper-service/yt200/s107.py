"""Coder 107: R2-329 (boxes of a hidden indicator, 1:3), R2-330 (UT Bot signals on the right side of the linear regression line), R2-331 (the Rs 62.50 option bought
after a 50% rise), R2-332-1, -2 (two candle theory with Supertrend below VWAP; buy order waiting at the option's own Supertrend)."""
import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, buy_stop_intent, sig_from, vwap_bars


def _order(out): return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-329
@strat("R2-329", "3-minute box broken by a strong candle, small stop, target 1:3", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=3.0, run=1.0, wait=24),
       notes="3-minute NIFTY. A box is one to four small candles in a row that a strong candle then leaves, closing beyond it. Left upwards it is a green box and the ATM call of this week is bought; left "
             "downwards it is a red one and the ATM put is bought. If the strong candle has already run farther than the box is tall, nothing is bought until the price has come back to the edge of the box and "
             "turned there. The stop is just behind the other side of the box, 10 to 40 NIFTY points away, and the target is three times the risk. Only the latest box counts: a new box of the other colour "
             "closes the trade. At most two trades a day.",
       filled="The indicator (Nivesh Yantra) is the channel's own, given out by invitation only, and its formula is not told: it paints green buying areas and red selling areas with a small stop and a 1:3 target. "
              "The closest open thing stands in: demand and supply boxes, the last one to four candles under the average size (or just the candle before, when there is none) in front of a strong one of at least 1.5 "
              "times the average, mostly body. The trader calls a pullback better and says to ignore a signal when the price already stands high, without a number: here that is more than one box height past the "
              "box, and the pullback may take 24 candles unless a newer box forms first. The chart is the 3-minute one of the intraday example. Left out: the same boxes on the option's own chart and on hourly "
              "charts, and the RSI value, which is shown without a rule. ATM strike of this week, two trades a day and the hours (9:20 to 14:45, out at 15:15) are ours.")
def _(D, Q):
    H = P.hist(D, 3, 1); box = {}; ex = {1: np.zeros(375, bool), -1: np.zeros(375, bool)}; out = []; idx = H.today("09:15", "15:14")
    for i in idx:
        for s in (1, -1):
            z = P.zones(H, i, s, look=0)                                      # the box that candle i has just left on side s
            if z and s * (H.c[i] - (z[0][1] if s > 0 else z[0][0])) > 0: box[i] = (s, z[0][0], z[0][1]); ex[-s][int(H.m[i])] = True
    for i, (s, lo, hi) in box.items():
        near, far = (hi, lo) if s > 0 else (lo, hi); j = i
        if s * (H.c[i] - near) > Q["run"] * (hi - lo):                        # already high above the box: wait for the pullback, unless a newer box comes first
            j = P.retest_at(H, near, s, i, Q["wait"]); new = next((k for k in idx if k > i and k in box), None)
            if j is None or (new is not None and new <= j): continue
        m = int(H.m[j]); out.append(I(D, s, m, P.stop_by(D, s, m, far), rr=Q["rr_t"], sig=ex[s], tag=f"{'green' if s > 0 else 'red'} box {'broken' if j == i else 'bought on the pullback'}"))
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-330
def _linreg(x, n):
    """TradingView's linreg(x, n, 0): where the least-squares line through the last n values ends (three times their weighted average less twice the plain one)"""
    return 3 * E.wma(x, n) - 2 * E.sma(x, n)


def _ut_side(c, a, k):
    """UT Bot Alerts: the side of its trailing stop at each candle, +1 under the price / -1 above it. The stop follows the close at k x the ATR (a) and changes side when a
    candle closes beyond it: that is the buy or the sell signal"""
    out, t, p = np.zeros(len(c), int), 0.0, None
    for i, (x, w) in enumerate(zip(c.tolist(), (k * a).tolist())):
        if not (x == x and w == w): out[i] = out[i - 1] if i else 0; continue
        if p is not None and x > t and p > t: t = max(t, x - w)
        elif p is not None and x < t and p < t: t = min(t, x + w)
        else: t = x - w if x > t else x + w
        out[i], p = (1 if x > t else -1), x
    return out


@strat("R2-330", "UT Bot signals on the right side of the linear regression line, 5-minute", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", n=11, line=7, key=1.0, atr=2, ibe=1.0),
       notes="5-minute NIFTY with two open indicators. Linear Regression Candles (length 11) with their average line (7) show the side of the trend. UT Bot Alerts (1, 2) gives the signals: its stop line follows the "
             "price at the average range of two candles, and a close beyond it is a buy or a sell signal. A buy signal counts when the regression candle is green and its body stands wholly above the line: the ATM "
             "call of this week is bought. A sell signal with a red candle wholly below the line buys the ATM put. If the line runs through the candle, or its colour is not yet right, the trade waits for the next "
             "ones; a signal on the wrong side of the line is ignored. The option is sold when UT Bot has turned against it and the candles stand on the other side of the line, which is where the other option can "
             "be bought. At most three trades a day.",
       filled="The stop is only called very tight: here it is just beyond the signal candle, 10 to 40 NIFTY points away. Leaving at cost after a sudden sharp turn is played by moving the stop to the entry price "
              "once the trade is ahead by the size of the stop. The trader holds while red candles stay above the line, so a sell signal up there does not yet close a call. The video names a put for the sell "
              "signal and nothing for the buy signal: the call is bought. It allows 3 or 5 minutes, its example is on 5. Three trades a day, as many as on the day shown; this week's expiry, the ATM strike, the "
              "hours (9:20 to 14:45) and the exit at 15:15 are ours. Swing trades on 30 minutes are left out.")
def _(D, Q):
    H = P.hist(D, 5, 3); o, c = _linreg(H.o, Q["n"]), _linreg(H.c, Q["n"]); ln = E.sma(c, Q["line"]); ut = _ut_side(H.c, H.ind("atr", Q["atr"]), Q["key"])
    with np.errstate(invalid="ignore"):
        side = np.where(np.minimum(o, c) > ln, 1, np.where(np.maximum(o, c) < ln, -1, 0)); col = np.where(c > o, 1, -1); a = H.off    # where the candle stands: above, below, across the line
        ex = {s: sig_from(D, 5, (ut[a:] == -s) & (side[a:] == -s)) for s in (1, -1)}
    out = []; w = 0
    for i in H.today("09:15", "14:45"):
        s = int(ut[i]); m = int(H.m[i])
        if s != ut[i - 1]: w = s                                              # a new signal: does it stand on the right side of the line?
        if w and side[i] == -w: w = 0                                         # no: a fake one
        if w and side[i] == w and col[i] == w and m >= T("09:20"):
            out.append(I(D, w, m, P.stop_by(D, w, m, H.l[i] if w > 0 else H.h[i]), ibe=Q["ibe"], sig=ex[w], tag=f"UT Bot {'buy above' if w > 0 else 'sell below'} the regression line")); w = 0
    return out


# ------------------------------------------------------------------------------------------------------ R2-331
@strat("R2-331", "9:20 option nearest Rs 62.50, bought after a 50% rise, sold the same day", "buy",
       P=dict(strike="sig", maxn=2, tx="15:15", at="09:20", last="14:45", prem=62.5, lo=50.0, hi=75.0, rise=.50, sl=.50),
       notes="Only the options' own prices count. At 9:20 the call and the put of this week whose premium is nearest Rs 62.50 are marked; each must lie between Rs 50 and 75. An option is bought only when it trades 50% "
             "above its 9:20 price (one of Rs 60 at 90), at any time up to 14:45: the trader reads such a rise as big money taking a side. Call and put are two separate orders, so if one is stopped out the other "
             "can still be bought, each at most once a day. The stop is 50% under the price paid (bought at 90, stop at 45). There is no target: what is still open is sold at 15:15. A day on which neither option "
             "rises 50% has no trade.",
       filled="The video keeps the option overnight and sells it at 9:25 the next morning, and the trader says that this is where most of the money is made. Nothing is kept overnight here: the option is sold at 15:15 "
              "on the day it was bought, so only what the move still gives in the same session is played. For the same reason the last purchase is at 14:45; the video buys at any hour, even at 3 pm. Whether "
              "both options may be held at the same time is not said: they may, as the two orders wait on their own. When only one of the two lies between Rs 50 and 75, that one is traded alone. The expiry day, "
              "which is not mentioned, is traded like the others with the option that expires on it.")
def _(D, Q):
    m = T(Q["at"]) - 1; out = []
    if D.upto < m: return out
    for s in (1, -1):
        K = D.by_premium(s, m, Q["prem"], 0, lo=Q["lo"], hi=Q["hi"])
        if K is None: continue
        lv = round(float(D.opt(s, K, 0)["cf"][m]) * (1 + Q["rise"]), 2)
        out.append(buy_stop_intent(s, m, K, 0, lv, Q["last"], pstop_x=Q["sl"], overlap=True, tag=f"{'call' if s > 0 else 'put'} up 50% from its {Q['at']} price"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-332-1 and R2-332-2
def _two_candles(D, Q):
    """the two candle signal on 3-minute NIFTY: two candles in a row of one colour, both with high volume and both closing beyond VWAP, while Supertrend lies on the far side of
    VWAP -> (H, [(index of the second candle, 1 call / -1 put)])"""
    H = P.hist(D, 3, 1); st = H.ind("st", 10, 3.0)[0]; vw = vwap_bars(D, 3); v = P.vol_bars(D, 3); a = H.off; out = []
    for i in H.today("09:20", "14:45"):
        j = i - a; s = P.color(H, i)
        if j < 4 or not s or P.color(H, i - 1) != s or not s * (vw[j] - st[i]) > 0: continue
        big = Q["vol"] * np.mean(v[max(j - 1 - 20, 0):j - 1])                 # the candles of today before the pair, at most 20
        if v[j] > big and v[j - 1] > big and s * (H.c[i] - vw[j]) > 0 and s * (H.c[i - 1] - vw[j - 1]) > 0: out.append((i, s))
    return H, out


POOR = ("The captions of this video are very poor. What can be read: Supertrend must lie below VWAP and the price above it, two candles must have more than 50,000 volume, and the call is bought as the third one "
        "starts. ")
SAME = ("The video trades Bank Nifty: played on NIFTY. The 50,000 are no measure for NIFTY, which has no volume of its own: here each of the two candles has at least 1.5 times the average of today's candles before "
        "them (at most 20), counted in the contracts traded in this week's options near the money, and VWAP is the plain average of the day's prices. ")


@strat("R2-332-1", "Two high-volume candles beyond VWAP with Supertrend on the other side of it", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", vol=1.5, rr_t=2.0),
       notes="3-minute NIFTY with Supertrend (10, 3) and VWAP. While Supertrend lies below VWAP, two green candles in a row that both close above VWAP and both have high volume are the signal: the ATM call of this "
             "week is bought as the third candle starts. A first candle without a second one is ignored. The mirror buys the ATM put: Supertrend above VWAP and two red high-volume candles that close below it. The "
             "stop is just beyond the two candles, 10 to 40 NIFTY points away, and the target is twice the risk. At most three trades a day.",
       filled=POOR + "The stop, the exit, the minutes of the chart and the put side cannot be read. " + SAME + "That the candles have the colour of the trade and close beyond VWAP, not only beyond Supertrend, is how this "
              "theory is taught by others. The chart is a scalper's 3 minutes, the settings of Supertrend are the usual 10 and 3, and the put is the mirror. The stop beyond the two candles, the 1:2 target, the ATM "
              "strike, three trades a day and the hours (9:20 to 14:45, out at 15:15) are ours.")
def _(D, Q):
    H, S = _two_candles(D, Q); out = []
    for i, s in S:
        m = int(H.m[i]); far = min(H.l[i - 1], H.l[i]) if s > 0 else max(H.h[i - 1], H.h[i])
        out.append(I(D, s, m, P.stop_by(D, s, m, far), rr=Q["rr_t"], tag=f"two high-volume candles {'above' if s > 0 else 'below'} VWAP"))
    return out


@strat("R2-332-2", "After two high-volume candles: buy order waiting at the option's Supertrend", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", vol=1.5, rr_t=2.0),
       notes="The second way into the two candle signal. On 3-minute NIFTY it stands when Supertrend (10, 3) lies below VWAP and two green candles in a row close above VWAP with high volume; the mirror stands for the "
             "put. Nothing is bought at once: the option that is at the money then is followed on its own 3-minute chart, where a buy order waits at its Supertrend line as long as Supertrend is green there, at the "
             "latest until 14:45. The option is bought when its price has come back to that line. The stop is just beyond NIFTY's own Supertrend line, 10 to 40 NIFTY points away, and the target is twice the "
             "risk. At most three trades a day.",
       filled=POOR + "Then the option's own chart is opened and a buy order is left at its Supertrend, which fills when the price falls back. The stop, the exit, the minutes of the chart and the put side cannot be read, "
              "only that some stop has to be kept. " + SAME + "The option's price is recorded once a minute, so the waiting order is played as a purchase at the next price after a minute that touches the line. A remark "
              "that a far too big candle can be left out comes without a size and is not played. The 3-minute chart, Supertrend 10 and 3, how long the order waits, the stop at NIFTY's Supertrend, the 1:2 target, "
              "three trades a day and the hours (9:20 to 14:45, out at 15:15) are ours.")
def _(D, Q):
    H, S = _two_candles(D, Q); nst = H.ind("st", 10, 3.0)[0]; out = {}
    for i, s in S:
        m = int(H.m[i]); K = D.atm(m); C = P.opt_chart(D, s, K, 0, 3, 1)
        if C is None: continue
        ln, dr = C.ind("st", 10, 3.0); low = D.opt(s, K, 0)["l"]
        for q in range(m + 1, min(T("14:45"), D.upto) + 1):
            j = C.off + q // 3 - 1                                            # the option's last finished candle: its line is where the order lies during minute q
            if dr[j] < 0: break
            if dr[j] > 0 and low[q] <= ln[j]:
                out.setdefault((q, s, K), I(D, s, q, P.stop_by(D, s, q, nst[P.at(H, q)]), rr=Q["rr_t"], K=K, e=0, tag=f"{'call' if s > 0 else 'put'} back at its Supertrend")); break
    return _order(out.values())
