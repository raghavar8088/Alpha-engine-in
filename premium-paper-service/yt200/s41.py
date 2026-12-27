"""R1-001 R1-003 R1-007 R1-008: the MACD on the option's own chart, VWAP and DMI with swing points, failed range breaks, a pullback scalp after 9:45."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, NAN, sig_from, vwap_bars, opt_hist_bars, buy_stop_intent, touch_after, opt_delta


# ------------------------------------------------------------------------------------------------------ R1-001
@strat("R1-001", "MACD cross, then a close above the 21 EMA, on the option's own 3-minute chart", "buy",
       P=dict(strike="sig", expiry="near", maxn=1, tf=3, ema_n=21, fast=12, slow=26, sig_n=9, rr_t=2.0, stop_n=1, wait=3, swing=False,
              t_from="09:20", t_to="14:30"),
       notes="The 3-minute charts of the ATM call and of the ATM put are read, each with its own MACD (12, 26, 9) and 21 EMA. Once the MACD line has crossed above "
             "its signal line, the first candle that closes above the 21 EMA is marked (it may be the candle of the cross itself), and that option is bought as "
             "soon as its price passes the marked candle's high; if the MACD crosses back down before such a close, nothing is marked. The stop is the marked "
             "candle's low and the target is twice that risk. One trade a day, candles from 9:20 to 14:30, out at 15:15.",
       filled="The video uses the platform's own MACD and does not name its settings: the usual 12, 26, 9 are used. The target is given as 1:1 or 1:2: 1:2 is used. "
              "The strike follows its one example (25150 with NIFTY near 25150): ATM at the marked candle's close, this week's expiry. An option candle on this "
              "desk is made of one recorded price a minute; yesterday's candles of the same option start the averages. The buy order is dropped when the high "
              "has not been passed within three candles. Left out, as no measure is given: the wider stop under the previous swing when the candle is 'too "
              "narrow', 'ideally close to the average', and 'not without a trend'. The other way out they show, holding until a close under the EMA or a MACD "
              "cross down, is not used. Hours and one trade a day are ours.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); t0, t1 = T(Q["t_from"]), T(Q["t_to"]); byK = {}
    for j in range(B.n):
        e = int(B.e[j])
        if e < t0 or e > t1 or not np.isfinite(D.Cf[e]): continue
        byK.setdefault(D.atm(e), set()).add(j)                       # the ATM strike at that candle's close
    out = []
    for K, js in byK.items():
        for s in (1, -1):
            h = opt_hist_bars(D, s, K, 0, tf, ndays=1)               # yesterday's candles of the same contract for the averages
            if h is None: continue
            c, hh, ll, _, n = h; off = len(c) - n
            em = E.ema(c, Q["ema_n"]); mc, sg, _ = E.macd(c, Q["fast"], Q["slow"], Q["sig_n"])
            with np.errstate(invalid="ignore"):
                ok = np.flatnonzero(np.isfinite(c) & np.isfinite(em) & np.isfinite(mc) & np.isfinite(sg))
            armed = False; pb = None; sigs = []
            bulls = (mc[ok] > sg[ok]).tolist(); above = (c[ok] > em[ok]).tolist()
            for i, bull, ab in zip(ok.tolist(), bulls, above):
                if bull and pb is False: armed = True                # a fresh cross up
                if not bull: armed = False                           # crossed down again: void
                if armed and ab:                                     # the first close above the EMA since the cross
                    armed = False
                    if i - off in js: sigs.append(i)
                pb = bull
            if not sigs: continue
            ex = None
            if Q["swing"]:                                           # no target: out on a close below the EMA or a MACD below its signal line
                ex = np.zeros(375, bool)
                for jj in range(n):
                    i = off + jj
                    if np.isfinite(c[i]) and np.isfinite(em[i]) and np.isfinite(mc[i]) and np.isfinite(sg[i]) and (c[i] < em[i] or mc[i] < sg[i]):
                        ex[min(jj * tf + tf - 1, 374)] = True
            for i in sigs:
                jj = i - off; e = min(jj * tf + tf - 1, 374)
                lv = float(hh[i]) + 0.05
                lo = float(ll[i]) if Q["stop_n"] <= 1 else float(np.nanmin(ll[max(0, i - Q["stop_n"] + 1): i + 1]))
                R = lv - lo
                if not (np.isfinite(R) and R > 0): continue
                tgt = None if Q["swing"] else lv + Q["rr_t"] * R
                kw = {"sig": ex} if ex is not None else {}
                out.append(buy_stop_intent(s, e, K, 0, lv, e + Q["wait"] * tf + 1, stop=lo, tgt=tgt, tag="close above the EMA after a MACD cross", **kw))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-003
@strat("R1-003", "VWAP, the DMI lines and the first higher high on 2-minute candles", "buy",
       P=dict(maxn=3, tf=2, di_n=140, k_sw=2, part_r=1.33, struct_exit=True, ha=False, t_from="09:20", t_to="14:30"),
       notes="2-minute NIFTY candles, the day's average price as VWAP, and the +DI and -DI lines of the DMI over 140 candles. The ATM call is bought when a candle "
             "closes above the last swing high while the last swing low is higher than the one before it, the price is above VWAP and +DI is above -DI; the "
             "mirror (a close below the last swing low after a lower swing high, below VWAP, -DI above +DI) buys the ATM put. The stop is the last swing low, for "
             "a put the last swing high, and half is sold at 1.33 times the risk. What is still held is sold when a candle closes on the other side of VWAP, when "
             "the DI lines change places, or when a candle closes beyond the latest swing low (for a put: high). At most three trades a day from 9:20 to 14:30, "
             "out at 15:15.",
       filled="The video names no option: the ATM option is bought, this week's expiry. It reads the futures chart, because NIFTY itself has no volume: here it is NIFTY's "
              "own chart, and a plain average of the day's prices stands in for VWAP. The swings are read by eye in the video: here a swing high must top the two "
              "candles on each side of it (a swing low must lie under them), so it is known two candles later, and only today's candles count. The stop is only "
              "pointed at on the screen, at the last swing. The trader books parts at 40, 50 or 60 points on a stop of 30: here one half at 1.33 times the risk, "
              "as 40 is to 30. The ADX smoothing they also raise does not touch the two DI lines. Entering again on a fresh signal is taught; hours and three trades "
              "a day are ours. Heikin Ashi candles, offered as an aid for seeing the swings, are not used.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); k = Q["k_sw"]; t0, t1 = T(Q["t_from"]), T(Q["t_to"])
    if Q["ha"]:                                                       # Heikin Ashi candles without their wicks
        ho, _, _, hc = D.ind("ha", tf)
        with np.errstate(invalid="ignore"):
            H, L, C = np.fmax(ho, hc), np.fmin(ho, hc), hc
    else:
        H, L, C = B.h, B.l, B.c
    _, pdi, mdi = D.ind("adx", tf, Q["di_n"]); vb = vwap_bars(D, tf); n = B.n
    sh, sl = [], []                                                   # confirmed swings: (index, level)
    lastSH = np.full(n, np.nan); lastSL = np.full(n, np.nan); used = set(); cand = []
    for j in range(n):
        i = j - k
        if i - k >= 0 and np.isfinite(H[i - k: j + 1]).all() and np.isfinite(L[i - k: j + 1]).all():
            if H[i] > H[i - k: i].max() and H[i] >= H[i + 1: j + 1].max(): sh.append((i, float(H[i])))
            if L[i] < L[i - k: i].min() and L[i] <= L[i + 1: j + 1].min(): sl.append((i, float(L[i])))
        if sh: lastSH[j] = sh[-1][1]
        if sl: lastSL[j] = sl[-1][1]
        if not (np.isfinite(C[j]) and np.isfinite(B.c[j])): continue
        e = int(B.e[j])
        if sh and ("h", sh[-1][0]) not in used and C[j] > sh[-1][1]:            # a higher high: the last swing high is broken
            used.add(("h", sh[-1][0]))
            if len(sl) >= 2 and sl[-1][1] > sl[-2][1]: cand.append((1, j, e, sl[-1][1]))
        if sl and ("l", sl[-1][0]) not in used and C[j] < sl[-1][1]:            # a lower low: the last swing low is broken
            used.add(("l", sl[-1][0]))
            if len(sh) >= 2 and sh[-1][1] < sh[-2][1]: cand.append((-1, j, e, sh[-1][1]))
    with np.errstate(invalid="ignore"):
        exl = (B.c < vb) | (mdi > pdi); exs = (B.c > vb) | (pdi > mdi)
        if Q["struct_exit"]: exl = exl | (C < lastSL); exs = exs | (C > lastSH)
    sxl, sxs = sig_from(D, tf, exl), sig_from(D, tf, exs); out = []
    for s, j, e, stop in cand:
        if e < t0 or e > t1 or not (np.isfinite(vb[j]) and np.isfinite(pdi[j]) and np.isfinite(mdi[j])): continue
        if s * (B.c[j] - vb[j]) <= 0 or s * (pdi[j] - mdi[j]) <= 0: continue       # the VWAP side and the DMI side must agree
        if s * (B.c[j] - stop) <= 0: continue
        kw = {"rr": Q["part_r"], "itgt2": None} if Q["part_r"] > 0 else {}
        out.append(I(D, s, e, stop, sig=sxl if s > 0 else sxs, tag="higher high after a higher low" if s > 0 else "lower low after a lower high", **kw))
    return out


# ------------------------------------------------------------------------------------------------------ R1-007
def _range_before(j, hiC, loC, phC, plC):
    """highest and lowest close of the candles before candle j (yesterday's candles count before the first one)"""
    for x in range(j - 1, -1, -1):
        if np.isfinite(hiC[x]) and np.isfinite(loC[x]): return float(hiC[x]), float(loC[x])
    okp = np.flatnonzero(np.isfinite(phC) & np.isfinite(plC))
    return (float(phC[okp[-1]]), float(plC[okp[-1]])) if len(okp) else (NAN, NAN)


@strat("R1-007", "15-minute failed range breakout or breakdown, trade the reversal", "buy",
       P=dict(maxn=1, tf=15, n=8, wait=4, trig="low", entry="break", t_from="09:20", t_to="14:30"),
       notes="15-minute NIFTY candles; the range is the highest and the lowest close of the last eight of them. When a candle closes above the range and NIFTY then trades "
             "below that candle's low within the next four candles, the breakout has failed: the ATM put is bought, with the stop at the highest price since the "
             "breakout candle began and the target at the bottom of the range. When a candle closes below the range and its high is passed within four candles, the "
             "ATM call is bought, with the stop at the lowest price since and the target at the top of the range. The newest candle that closes outside the range "
             "counts. One trade a day from 9:20 to 14:30, out at 15:15.",
       filled="In the video the sideways range is marked by eye, at its highest and lowest close: here it is always made of the last eight 15-minute closes (two hours), "
              "yesterday's included early in the day. Two signs of a failure are taught, the break of the breakout candle's low (for a breakdown: its high) and a close "
              "back inside the range: the first is used. The trader buys one half there and the other half at the middle of that candle, or at about 60% of a wide "
              "one, reading the reaction on a 2- to 5-minute chart: here the whole trade is opened at the break. They often hold beyond the far end of the range: here "
              "the trade ends there. 'No trade once the price has travelled away' has no measure: a failure later than four candles is left alone. The strike is not "
              "stated: ATM of this week. Hours and one trade a day are ours.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); N = Q["n"]; t0, t1 = T(Q["t_from"]), T(Q["t_to"]); W = Q["wait"]
    hiC, loC = D.ind("rollmax", tf, N, "c"), D.ind("rollmin", tf, N, "c")
    phC, plC = D.ind_prev("rollmax", tf, N, "c"), D.ind_prev("rollmin", tf, N, "c")
    armed = None; out = []
    for j in range(B.n):
        a, e = int(B.a[j]), int(B.e[j])
        if a > t1: break
        if armed is not None and j - armed["j"] > W: armed = None             # the failure must come within `wait` candles
        if armed is not None:                                                  # minute by minute: also inside an unfinished candle
            s = armed["s"]; m = None
            if Q["trig"] in ("low", "either"):                                 # the breakout candle's low (breakdown: high) trades
                m = touch_after(D, armed["lo"] if s < 0 else armed["hi"], s, a - 1, e)
            if m is None and Q["trig"] in ("close_in", "either") and np.isfinite(B.c[j]) and s * (B.c[j] - armed["edge"]) < 0:
                m = e                                                          # a candle closes back inside the range
            if m is not None:
                tgt = armed["RL"] if s < 0 else armed["RH"]; a0 = armed["a"]
                if Q["entry"] == "mid":                                        # wait for the way back to the candle's middle
                    mid = (armed["lo"] + armed["hi"]) / 2; m2 = touch_after(D, mid, -s, m, t1)
                    if m2 is not None and touch_after(D, tgt, s, m, m2) is not None: m2 = None
                    m = m2
                if m is not None and t0 <= m <= t1:
                    stop = float(np.nanmax(D.H[a0: m + 1])) if s < 0 else float(np.nanmin(D.L[a0: m + 1]))
                    ref = float(D.Cf[m])
                    if s * (tgt - ref) >= 1 and s * (ref - stop) >= 2: out.append(I(D, s, m, stop, tgt=tgt, tag="failed breakout" if s < 0 else "failed breakdown"))
                armed = None
        if not np.isfinite(B.c[j]): continue
        RH, RL = _range_before(j, hiC, loC, phC, plC)
        if not (np.isfinite(RH) and np.isfinite(RL)): continue
        if B.c[j] > RH:                                                        # breakout: a failure means a put
            armed = dict(s=-1, j=j, a=a, lo=float(B.l[j]), hi=float(B.h[j]), edge=RH, RH=RH, RL=RL)
        elif B.c[j] < RL:                                                      # breakdown: a failure means a call
            armed = dict(s=1, j=j, a=a, lo=float(B.l[j]), hi=float(B.h[j]), edge=RL, RH=RH, RL=RL)
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-008
@strat("R1-008", "Scalp after 9:45: first candle back in the trend after a short pullback", "buy",
       P=dict(maxn=1, hold=12, tf=3, t_dir="09:45", min_move=0.0, pb=2, pb_extra=1, tgt=10.0, rr_min=2.0, t_to="14:30"),
       notes="Nothing is bought before 9:45; whether NIFTY then stands below or above its open sets the side for the day. On 3-minute NIFTY candles, after a fall, the ATM "
             "put is bought at the close of the first red candle that follows two or three green ones, with the stop at its high; after a rise the ATM call is "
             "bought at the close of the first green candle that follows two or three red ones, with the stop at its low. The option is sold at a gain of 10 rupees, "
             "or after 12 minutes (four candles). A trade is only taken when the 10 rupees are at least twice the loss to be expected at the stop. One trade a day, "
             "until 14:30.",
       filled="How sharp the morning move must be is not said: any move counts. The target is given as 7 to 10 rupees, 15 at most: 10 is used. The stop for the call is not "
              "spoken: it mirrors the put's. The trader wants a target of at least twice the stop: the loss at the stop is NIFTY's distance to it times the option's "
              "delta (0.5 where that cannot be worked out). Taken at its word, this rule also turns down their own example of 3 December, whose stop was about 18 "
              "rupees away. A candle that closes less than 2 NIFTY points from its stop is passed over. The strike is only 'a good premium' near the market: ATM of "
              "this week. 'Book at once if the premium jumps' has no number: the target stands for it. The last entry (14:30) and one trade a day are ours.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); a45 = T(Q["t_dir"]); t1 = T(Q["t_to"])
    if not (np.isfinite(D.Cf[a45 - 1]) and np.isfinite(D.open)): return []
    mv = float(D.Cf[a45 - 1] - D.open)
    if mv == 0 or abs(mv) < Q["min_move"]: return []
    d = 1 if mv > 0 else -1; run = 0; out = []
    lo_run, hi_run = Q["pb"], Q["pb"] + Q["pb_extra"]
    for j in range(B.n):
        if B.a[j] < a45: continue
        if not np.isfinite(B.c[j]): run = 0; continue
        e = int(B.e[j])
        if e > t1: break
        up, dn = B.c[j] > B.o[j], B.c[j] < B.o[j]
        counter, trend = (dn, up) if d > 0 else (up, dn)
        if trend and lo_run <= run <= hi_run:
            stop = float(B.l[j] if d > 0 else B.h[j]); R = abs(float(D.Cf[e]) - stop); ok = R >= 2
            if ok and Q["rr_min"] > 0:
                dl = abs(opt_delta(D, d, D.atm(e), e, 0))
                if not np.isfinite(dl): dl = 0.5
                ok = Q["tgt"] >= Q["rr_min"] * dl * R
            if ok: out.append(I(D, d, e, stop, ptgt_pts=Q["tgt"], tag="first candle back in the trend"))
        run = run + 1 if counter else 0
    return out
