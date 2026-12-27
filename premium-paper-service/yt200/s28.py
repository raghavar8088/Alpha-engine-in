"""Coder 28: R2-047 (1-hour trend, 5-minute break and retest), R2-092 (close to next open), R2-136-1 (15-minute range on rising volume), R2-196-1 and
R2-196-2 (narrow CPR: retest entry, failed break), R2-218-1 (morning open interest and volume), R2-255 (most-written strike back above its anchored VWAP)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, buy_stop_intent, pivots


# ------------------------------------------------------------------------------------------------------ R2-047
@strat("R2-047", "1-hour trend, 5-minute break of structure, retest and rejection candle, 1:4", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=4.0, wait=24, tol=.0005),
       notes="The 1-hour NIFTY chart sets the side: rising highs and rising lows, only calls; falling highs and lows, only puts; anything else is a range and is not "
             "traded. On 5-minute candles a strong candle must close beyond the last swing high (for puts the last swing low). Then the price has to come back to "
             "that level, and a candle with a long wick that closes back up, or a bullish engulfing, buys the ATM call at its close; the mirror buys the put. Stop "
             "just behind that candle, target four times the risk. If the price runs away without a retest there is no trade.",
       filled="The video names no option: the ATM option of this week is bought. It is shown on a gold chart and names no market: played on NIFTY. The swings were pointed "
              "at on the chart: here a turning point with two lower (higher) candles on each side, on both charts. 'Good momentum' is a body of at least 60% of a candle "
              "no smaller than the average. 'Back at the level' is within 0.05% of it, on the same day and within two hours, with no close back through it. A long wick is "
              "twice the body. The stop is kept between 10 and 40 points. Ours too: 9:20 to 14:45, at most three trades a day (a scalp), out at 15:15.")
def _(D, Q):
    H, B = P.hist(D, 5), P.hist(D, 60, 20); out = []; live = {}
    for i in H.today("09:15", "14:45"):
        m = int(H.m[i]); way = P.structure(B, P.at(B, m))
        for s in (1, -1):
            if s in live:
                lv, q = live[s]; near = Q["tol"] * lv; back = lambda x: x > q and (H.l[x] <= lv + near if s > 0 else H.h[x] >= lv - near)
                if s * (H.c[i] - lv) < -near or i - q > Q["wait"]: del live[s]
                elif way == s and s * (H.c[i] - lv) > 0 and (P.pin(H, i) == s and P.color(H, i) != -s and back(i) or P.engulf(H, i) == s and (back(i) or back(i - 1))):
                    out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], tag=f"retest of {lv:.0f}")); del live[s]
            if way == s and P.strong(H, i) == s:
                lv = P.bos(H, i, s)
                if lv is not None: live[s] = (lv, i)
    return out


# ------------------------------------------------------------------------------------------------------ R2-092
@strat("R2-092", "Buy at the close, sell at the next morning's open, no filter", "buy",
       P=dict(expiry="next_exp", maxn=1),
       notes="Every session at 15:29, in the last minute of trading, the ATM call is bought, whatever the day was like, and it is sold at the first price of the next session, "
             "about 9:16. There is no stop, no target and no put side: the idea is that NIFTY's rise of the last ten years came overnight.",
       filled="The video trades NIFTY and share futures and names no option: the ATM call is bought. This week's expiry, on the expiry day next week's. Four versions "
              "are shown (no filter; a close above yesterday's close; above yesterday's high; the 21 EMA on top of either) and none is chosen: the plain one is "
              "played, the base rule that the trader says did best on NIFTY, and the filters are left out. The title says 3:15, the lesson and the test 3:29. The desk's "
              "first quote after the open comes at about 9:16. No stop is named and none is added. A basket of shares, as the trader advises, is not possible here.")
def _(D, Q):
    m = T("15:28"); return [I(D, 1, m, carry=1, x_next="09:16", tag="close to open")] if np.isfinite(D.Cf[m]) else []


# ------------------------------------------------------------------------------------------------------ R2-136-1
@strat("R2-136-1", "First 15-minute high or low broken on more volume than the candle before", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", sl=25.0, rr_t=2.0),
       notes="The high and low of the first 15 minutes are marked. A 5-minute candle that closes above that high, when the one before had not, on more volume than the one before buys the ATM "
             "call; the mirror under the low buys the put. A break on less volume is left alone, as the price tends to turn back there. If the first 5-minute candle of "
             "the day is a big one, only its side is traded, and only if the first 15-minute candle closes the same way; otherwise there is no trade that day. Stop 25 "
             "NIFTY points, target 50.",
       filled="NIFTY has no volume: the contracts traded in this week's options near the money stand in. The chart of the breaking candle is not named: 5 minutes, like the "
              "trader's first-candle rule. The stop is only spoken in an example, '2025 points' in the captions: read as 20 to 25, the wider one is used; the target of 1:2 "
              "is the trader's. 'Big' is a body of at least 60% and a range over the average candle; its 'big volume' is not tested, as the first candle nearly always "
              "has the most. Only the upper side is shown, the lower is its mirror. 'Buy every dip' on a bullish day comes without a level or stop and is left out. Strike (ATM of "
              "this week), last entry 14:45, two trades a day and 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; out = []
    if D.upto < 19 or not np.isfinite(H.c[a]): return []
    hi, lo = P.first_range(D, 15); V = P.vol_bars(D, 5); big = P.strong(H, a); d = np.sign(D.Cf[14] - D.open)
    if big and d != big: return []
    for i in H.today("09:31", "14:45"):
        for s, lv in ((1, hi), (-1, lo)):
            if big != -s and s * (H.c[i] - lv) > 0 and s * (H.c[i - 1] - lv) <= 0 and V[i - a] > V[i - a - 1]:
                m = int(H.m[i]); out.append(I(D, s, m, D.Cf[m] - s * Q["sl"], rr=Q["rr_t"], tag="15-minute " + ("high" if s > 0 else "low")))
    return out


# ------------------------------------------------------------------------------------------------------ R2-196-1 and R2-196-2: a narrow CPR
def _cpr(D, width):
    """what the trader reads on a day whose CPR is narrow: [("retest" | "failed", side, candle)]. A 5-minute candle that closes on the other side of the CPR than the
    price stood on (the day's first candle: that comes out of it) is its break and is marked; a candle of the other colour and then one of its own colour closing
    beyond the marked one's end is a "retest" entry; a close beyond the marked candle's other end is a "failed" break. Then the next break is waited for."""
    v = pivots(D); H = P.hist(D, 5); out = []; mark = None; hi, lo = v["TC"], v["BC"]; side = 1 if D.open > hi else -1 if D.open < lo else 0
    if not hi - lo <= width / 100 * D.PC: return H, v, out
    for i in H.today("09:15", "15:14"):
        c, col = float(H.c[i]), P.color(H, i); now = 1 if c > hi else -1 if c < lo else 0
        if mark is not None:
            d, top, bot, seen = mark
            if (c < bot if d > 0 else c > top): out.append(("failed", -d, i)); mark = None
            elif seen and col == d and (c > top if d > 0 else c < bot): out.append(("retest", d, i)); mark = None
            else: mark = (d, top, bot, seen or col == -d)
        elif now and (now != side or i == H.off and H.l[i] <= hi and H.h[i] >= lo): mark = (now, float(H.h[i]), float(H.l[i]), False)
        side = now or side
    return H, v, out


def _cpr_trades(D, Q, what, tag):
    H, v, L = _cpr(D, Q["width"]); out = []
    for kind, s, i in L:
        if kind != what: continue
        m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, H.l[i] - Q["buf"] if s > 0 else H.h[i] + Q["buf"])
        g = [v[k] for k in (("R1", "R2", "R3") if s > 0 else ("S1", "S2", "S3")) if s * (v[k] - c) >= abs(c - st)]
        if not g: continue
        kw = {"itgt2": float(g[0] + Q["part"] * (g[1] - g[0]))} if len(g) > 1 else {}
        out.append(I(D, s, m, st, tgt=float(g[0] - s * Q["buf"]), max_losses=2, tag=tag, **kw))
    return out


_CPR = dict(maxn=6, t0="09:20", t1="14:45", width=.1, buf=2.0, part=.8)
_CPR_FILLED = ("'Narrow' was judged by eye: here the CPR is at most 0.1% of NIFTY wide, as on eight of the ten days the trader dates in the chart walk-through (the other two were a "
               "little wider); about three days in ten. A break is a 5-minute close on the other side of the CPR than the price stood on. Of the places named for the stop (behind the break candle, behind the CPR, behind the entry candle) the last is "
               "used, as in all the worked examples, with 2 points to spare and kept between 10 and 40 points. The lines are the classic pivots S1 to S3 and R1 to R3; one nearer than the risk "
               "is passed over. 'A little before the line' is 2 points, 'about 80%' is counted from the first line to the second. ATM of this week, as the trader prefers. ")


@strat("R2-196-1", "Narrow CPR broken, one candle back, entry beyond the break candle", "buy", P=dict(_CPR),
       notes="Only on days when the CPR drawn from yesterday's prices is narrow (about three trades a month): the first 5-minute candle that closes out of it is marked. After a break "
             "downwards a green candle must follow, and the next red candle that closes under the marked candle's low buys the ATM put; after a break upwards the mirror buys the "
             "call. Stop just behind that entry candle on NIFTY. Half is booked a little before the next pivot line, the rest at 80% of the way to the second one. No trade on "
             "a day that opens away from the CPR and never breaks it, and none after two losses.",
       filled=_CPR_FILLED + "The marked line is the candle's low or high, not its body. Entry at the candle's close, not just before it. Hours (9:20 to 14:45, out at 15:15) are ours.")
def _(D, Q): return _cpr_trades(D, Q, "retest", "CPR break, retest done")


@strat("R2-196-2", "Narrow CPR break that fails, entry on the break of the other side", "buy", P=dict(_CPR),
       notes="Only on days when the CPR drawn from yesterday's prices is narrow (one or two trades a month): the first 5-minute candle that closes out of it is marked with its high and "
             "low. If the price turns back instead of following through and a candle closes beyond the marked candle's other end, that side is bought at once: the ATM call "
             "after a failed break downwards, the ATM put after a failed break upwards. Stop just behind that candle on NIFTY. Half is booked a little before the next pivot "
             "line, the rest at 80% of the way to the second one, and there are no more trades after two losses.",
       filled=_CPR_FILLED + "A break of the other side is a 5-minute close beyond it. Once the break has followed through (the entry of the first method), it no longer counts as failed. Hours "
              "(9:20 to 14:45, out at 15:15) are ours.")
def _(D, Q): return _cpr_trades(D, Q, "failed", "CPR break failed")


# ------------------------------------------------------------------------------------------------------ R2-218-1
@strat("R2-218-1", "Morning option buying from open interest and volume, Rs 10 stop", "buy",
       P=dict(maxn=2, t0="09:20", t1="10:45", tx="11:00", sl=10.0, tp=12.5),
       notes="Mornings only, no chart set-up: just open interest and volume. At the close of a 5-minute candle from 9:25 to 10:45, if more puts than calls have been added around the money since "
             "the open and also in that candle, and its volume is higher than the candle before, the ATM call is bought; the mirror (more calls added) buys the ATM "
             "put. Stop 10 rupees, target 12.5 rupees on the premium, at most two trades, everything closed by 11:00. No data building on one side, no trade. Nothing is "
             "traded from 22 to 31 December, which the trader advises option buyers to sit out.",
       filled="The guests say what to look at, not when to press the button, so the trigger is ours: contracts added at the ATM strike and three on each side (more puts written "
              "is read as support), growing in the last five minutes, on rising volume of the same options. The stop and target come later in the talk than the rest and are "
              "taken to belong to it. The target of 10 to 15 rupees is 12.5, which makes the 25 points in two trades they ask for. ATM or ITM: ATM, this week's expiry. They finish by "
              "11:00 because of the closing auction and say afternoons work again from December; as they give no afternoon rule and call the morning the best time, "
              "it stays a morning trade. The advice on capital is left out.")
def _(D, Q):
    if D.d[5:7] == "12" and D.d[8:] >= "22": return []
    H = P.hist(D, 5); V = P.vol_bars(D, 5); out = []
    for i in H.today("09:20", "10:45"):
        m, j = int(H.m[i]), i - H.off; (dc, dp), (qc, qp) = P.oi_flow(D, m), P.oi_flow(D, m, 5)
        s = 1 if dp > max(dc, 0) and qp > max(qc, 0) else -1 if dc > max(dp, 0) and qc > max(qp, 0) else 0
        if s and V[j] > V[j - 1]: out.append(I(D, s, m, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=("puts" if s > 0 else "calls") + " being written"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-255
def _cycle(D):
    """how many sessions before today had the same weekly expiry"""
    if "cycle" not in D._oc:
        k = 0
        while k < 6 and (p := D.prev(k + 1)) is not None and p.near == D.near: k += 1
        D._oc["cycle"] = k
    return D._oc["cycle"]


def _chart(D, s, K):
    """the option's 5-minute chart since the last expiry and its average price from the first volume on, weighted with volume; None if not recorded"""
    C = P.opt_chart(D, s, K, 0, 5, _cycle(D))
    if C is None: return None
    if "anchored" not in C._c:
        tp = (C.h + C.l + C.c) / 3; ok = np.isfinite(tp); v = np.where(ok, np.nan_to_num(C.v), 0.0); a, b = np.cumsum(np.where(ok, tp, 0.0) * v), np.cumsum(v)
        C._c["anchored"] = np.where(b > 0, a / np.maximum(b, 1e-9), np.nan)
    return C, C._c["anchored"]


def _most(D, s, m):
    """the strike with the most open contracts on side s within 500 points of the money at the end of minute m"""
    if ("oi", s) not in D._oc:
        L = [(K, E.ffill(o["oi"])) for K in D.strikes() if (o := D.opt(s, K, 0)) is not None]; D._oc["oi", s] = np.array([k for k, _ in L]), np.array([x for _, x in L])
    ks, X = D._oc["oi", s]
    if not len(ks): return None
    w = np.where(abs(ks - D.atm(m)) <= 500, X[:, m], np.nan); return int(ks[np.nanargmax(w)]) if np.isfinite(w).any() else None


def _under(D, Q, pos, m):
    """once the trade has made its risk: out when a 5-minute candle of the option closes under its anchored average"""
    if (m + 1) % 5 or pos.m0 < 0: return None
    x = next(q for q in pos.legs if q["open"]); r = _chart(D, x["cp"], x["K"])
    if r is None or x["stop"] is None or x["hi"] < 2 * x["in"] - x["stop"]: return None
    j = r[0].off + (m + 1) // 5 - 1; return "closed under its average" if r[0].c[j] < r[1][j] else None


@strat("R2-255", "Most-written strike closes back above its anchored VWAP, sellers trapped", "buy", manage=_under,
       P=dict(strike="sig", days="exp_and_before", maxn=2, t0="09:20", t1="14:45", trend="vwap", back=12),
       notes="Only on the expiry day and the day before. The call and the put with the most open contracts of this week's expiry are watched on their own 5-minute charts, with the "
             "volume-weighted average price since the last expiry. When the premium, until then below that average, closes above it, its sellers are trapped: the option is bought when "
             "it passes that candle's high, a call only with NIFTY above its own VWAP and a put only below. The stop is the recent low under the average, and half is sold at "
             "twice the risk. From 1:1 on the stop follows one risk behind the best price (at cost at 1:1, at the 1:1 level at 1:2), and what is left is also sold when a "
             "candle closes back under the average.",
       filled="The candle size is not given: 5 minutes. The average is anchored at the first volume after the last expiry, as far as the desk has recorded the strike. The taught Wednesday and Thursday "
              "are one day before and the day of the old Thursday expiry: now Monday and Tuesday. The target is garbled in the captions, but it is spoken as 1:2, twice the risk of 42 "
              "rupees; the trader also says they would rather trail than book, so half is booked and half trails. 'Recent low' is the lowest price of the last hour. The order "
              "waits as long as the candles close above the average. If the most-written strike changes later, the one of the signal stays. NIFTY has no volume: its VWAP is "
              "the average price of the day. Hours (9:20 to 14:45, out at 15:15) and two trades a day are ours. The advice on capital is left out; Sensex is not traded here.")
def _(D, Q):
    N = P.hist(D, 5); out = []; live = {}
    for i in N.today("09:20", "14:45"):
        m, t = int(N.m[i]), i - N.off
        for s in (1, -1):
            if s in live:                                                     # passed (bought), or closed back under the average: over
                (C, w), j = _chart(D, s, live[s][0]), 0; j = C.off + t
                if C.h[j] >= live[s][1] or not C.c[j] > w[j]: del live[s]
            K = _most(D, s, m); r = _chart(D, s, K) if K is not None else None
            if r is not None:
                C, w = r; j = C.off + t
                if j > 0 and C.c[j] > w[j] and C.c[j - 1] <= w[j - 1]: live[s] = K, float(C.h[j]) + .05, max(float(np.nanmin(C.l[max(j - Q["back"] + 1, 0):j + 1])) - .05, .05)
            if s in live:
                K, lv, st = live[s]; risk = lv - st
                out.append(buy_stop_intent(s, m, K, 0, lv, m + 6, st, lv + 2 * risk, ptgt2=None, trail_pts=(risk, risk), tag="sellers trapped"))
    return out
