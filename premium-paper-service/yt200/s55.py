"""Group 16, part 1: R1-088 R1-100 R1-107 R1-108 R1-118 (Bollinger squeeze, option pullback to its 9 EMA, opening ranges, the 10:00 candle)."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, hl, scan, sig_from, first_break, vwap_bars, opt_hist_bars, opt_intent


# ------------------------------------------------------------------------------------------------------------- R1-088
def _r088(D, Q):
    """3-minute NIFTY: after a Bollinger (20, 2) squeeze, the first candle that closes outside the band, on the side of the 50 EMA"""
    tf = Q["tf"]; B = D.bars(tf); lo, mid, hi = D.ind("bb", tf, Q["bb_n"], Q["bb_k"]); em = D.ind("ema", tf, Q["ema_n"])
    with np.errstate(invalid="ignore", divide="ignore"):
        bw = (hi - lo) / mid                                                    # band width (relative)
        past = []
        for k in (2, 1):                                                        # the two days before warm up the reference
            plo, pmid, phi = D.ind_prev("bb", tf, Q["bb_n"], Q["bb_k"], k=k); w = (phi - plo) / pmid; past.append(w[np.isfinite(w)])
    okj = np.flatnonzero(np.isfinite(bw) & np.isfinite(B.c))
    arr = np.concatenate(past + [bw[okj]]); base = len(arr) - len(okj); n, kk = Q["sq_n"], Q["sq_k"]
    sq = np.zeros(B.n, bool)
    if len(arr) > n:
        win = np.lib.stride_tricks.sliding_window_view(arr, n)                  # win[i] = arr[i : i + n]
        qv = np.percentile(win, 100 * Q["sq_q"], axis=1)
        for q, j in enumerate(okj):
            p = base + q                                                        # candle j's position; reference = the n before it
            if p - n < 0 or p - kk < 0: continue
            sq[j] = arr[p - kk: p].min() <= qv[p - n]
    t0, t1 = T(Q["t_from"]), T(Q["t_to"]); out = []
    for j in range(1, B.n):
        e = int(B.e[j]); c = B.c[j]
        if e < t0 or e > t1 or not sq[j] or not np.isfinite(c) or not np.isfinite(em[j]): continue
        pc, ph, pl = B.c[j - 1], hi[j - 1], lo[j - 1]
        if c > hi[j] and c > em[j] and not (pc > ph):                           # first close above the upper band
            out.append(I(D, 1, e, float(B.l[j]), rr=Q["rr_t"]))
        elif c < lo[j] and c < em[j] and not (pc < pl):                         # first close below the lower band
            out.append(I(D, -1, e, float(B.h[j]), rr=Q["rr_t"]))
    return out


@strat("R1-088", "Bollinger squeeze breakout filtered by the 50 EMA", "buy",
       P=dict(strike="atm", expiry="near", maxn=3, tx="15:15", hold=15, tf=3, ema_n=50, bb_n=20, bb_k=2.0, sq_k=5, sq_n=100, sq_q=0.2,
              rr_t=2.0, t_from="09:20", t_to="14:30"),
       notes="3-minute NIFTY candles with the 50 EMA and Bollinger Bands (20, 2). Once the bands have squeezed, the first candle that closes above the upper band, "
             "and above the 50 EMA, buys the ATM call of this week at once; the first one that closes below the lower band, and below the 50 EMA, buys the ATM "
             "put. The stop is that candle's low (its high for a put), the target twice that risk, both watched on NIFTY. The option is sold after 15 minutes "
             "at the latest. Signals count from 9:20 to 14:30, up to three trades a day, one at a time.",
       filled="The video names no option: the ATM option is bought. How tight a squeeze must be is not said: here one of the five candles before the breakout has "
              "bands as narrow as in the narrowest fifth of the 100 candles before (yesterday's count too). Stop and target are only called very small: the "
              "other end of the breakout candle and twice that distance. The 15 minutes come from the remark that a scalp is not held for 15 to 20 minutes. "
              "Left out: the good volume seen in some of the examples, as NIFTY has no volume, and the loss limit for the day (3% of the capital in the "
              "example), as the rule does not see how its trades ended. The hours and the three trades a day are ours; the video also allows 1, 2 and 5-minute candles.")
def _(D, Q): return _r088(D, Q)


# ------------------------------------------------------------------------------------------------------------- R1-100
def _r100(D, Q):
    """index 5m EMA 20/50 + RSI direction; entry on the ATM option's own 2m chart on a pullback-bounce off its 9 EMA"""
    if D.d[5:] == "02-01": return []                                            # budget day
    tfi, tfo = Q["tf_i"], Q["tf_o"]; t0, t1 = T(Q["t_from"]), T(Q["t_to"])
    Bi = D.bars(tfi); ef = D.ind("ema", tfi, Q["ema_f"]); es = D.ind("ema", tfi, Q["ema_s"]); rs = D.ind("rsi", tfi, Q["rsi_n"])
    nb = -(-375 // tfo); ends = np.minimum(np.arange(nb) * tfo + tfo - 1, 374)
    k = np.searchsorted(Bi.e, ends, side="right") - 1; kk = np.maximum(k, 0)    # last closed index candle at each option candle's close
    with np.errstate(invalid="ignore"):
        g = np.where(k >= 0, ef[kk] - es[kk], np.nan); r = np.where(k >= 0, rs[kk], np.nan)
        inwin = (ends >= t0) & (ends <= t1) & np.isfinite(D.C[ends])
        side = np.where(inwin & (g >= Q["gap"]) & (r > Q["rsi_hi"]), 1, np.where(inwin & (g <= -Q["gap"]) & (r < Q["rsi_lo"]), -1, 0))
    want = {}
    for jj in np.flatnonzero(side):                                             # option candles whose close meets the index rule
        want.setdefault((D.atm(int(ends[jj])), int(side[jj])), []).append(int(jj))
    out = []
    for (K, s), js in want.items():
        h = opt_hist_bars(D, s, K, 0, tfo, ndays=1)                             # yesterday's candles of the contract warm the EMAs up
        if h is None: continue
        c, hh, ll, oo, n = h; off = len(c) - n
        e9, e21 = E.ema(c, Q["e9"]), E.ema(c, Q["e21"])
        ok = np.flatnonzero(np.isfinite(c) & np.isfinite(ll) & np.isfinite(oo) & np.isfinite(e9) & np.isfinite(e21))
        if len(ok) < 2: continue
        ex = np.zeros(375, bool)                                                # exit: 9 EMA crosses below the 21 EMA
        a9, a21 = e9[ok], e21[ok]; xq = np.flatnonzero((a9[1:] < a21[1:]) & (a9[:-1] >= a21[:-1])) + 1
        xp = ok[xq]; xp = xp[xp >= off]; ex[np.minimum((xp - off) * tfo + tfo - 1, 374)] = True
        for jj in js:
            p = off + jj; q = int(np.searchsorted(ok, p))
            if q >= len(ok) or ok[q] != p or q < Q["n_above"]: continue
            if not all(c[x] > e9[x] for x in ok[q - Q["n_above"]: q]): continue   # it ran above the 9 EMA first (not the cross)
            if not (ll[p] <= e9[p] * (1 + Q["tol"]) and c[p] > e9[p] and c[p] > oo[p]): continue   # came back to it and bounced
            stop = float(ll[p] - Q["buf"]); R = float(c[p]) - stop
            if not R > 0: continue
            t2 = None if Q["t2"] is None else float(c[p] + Q["t2"] * R)
            out.append(opt_intent(s, min(jj * tfo + tfo - 1, 374), K, 0, stop=stop, tgt=float(c[p] + Q["rr1"] * R), ptgt2=t2, sig=ex))
    return sorted(out, key=lambda x: x["m"])


@strat("R1-100", "Index EMA/RSI direction, 9 EMA bounce on the option chart", "buy",
       P=dict(strike="sig", expiry="near", maxn=3, tx="15:15", tf_i=5, ema_f=20, ema_s=50, rsi_n=14, rsi_hi=55, rsi_lo=45, gap=50.0,
              tf_o=2, e9=9, e21=21, n_above=2, tol=0.0, buf=15.0, rr1=2.0, t2=3.0, t_from="09:30", t_to="14:30"),
       notes="5-minute NIFTY gives the side: calls while its 20 EMA is at least 50 points above its 50 EMA and RSI 14 is above 55, puts while it is at least 50 "
             "points below and RSI is below 45. The entry comes from the ATM option's own 2-minute chart: after two candles that closed above the option's 9 EMA, "
             "one that dips to that line and closes green above it buys the option. The stop is 15 rupees under that candle's low. Half is sold at twice the "
             "risk, the other half at three times the risk; when the option's 9 EMA crosses below its 21 EMA, everything still held is sold. Signals count from "
             "9:30 to 14:30, up to three trades a day, out by 15:15.",
       filled="The bounce is not defined: a green candle whose low reaches the 9 EMA and which closes above it, with two closes above the line before, so that the first "
              "cross is never bought. The stop is taught as 12 to 18 rupees under the pullback: 15. For the second half the video names both the EMA cross and "
              "a full exit at 1:3: whichever comes first. The put is read the same way on its own chart, as in the example; the spoken rule for puts is "
              "muddled. On this desk an option candle is made of one recorded price a minute. The option is this week's. There is no trade on "
              "budget day (1 February). Left out: the other days to avoid (RBI policy, results, big world events), whose dates the desk does not have, and "
              "the pause of 30 minutes after a stop, as the rule does not see how its trades ended. Three losses in a row end the day in the video; "
              "here three trades are the most.")
def _(D, Q): return _r100(D, Q)


# ------------------------------------------------------------------------------------------------------------- R1-107
def _at(D, tf_from, tf_to, vals):
    """values of an indicator on tf_to candles, read at the close of each tf_from candle (last tf_to candle complete by then)"""
    if tf_from == tf_to: return vals
    Bf, Bt = D.bars(tf_from), D.bars(tf_to); out = np.full(Bf.n, np.nan)
    for j in range(Bf.n):
        k = Bt.at(int(Bf.e[j]))
        if k >= 0: out[j] = vals[k]
    return out


def _r107(D, Q):
    """5m candle closes above the first 15 minutes' high and above a rising VWAP, ADX at least 20; buy when its high trades"""
    tf = Q["tf"]; B = D.bars(tf); hi0, lo0 = hl(D, "09:15", Q["orb_end"])
    if not (np.isfinite(hi0) and np.isfinite(lo0)): return []
    vw = vwap_bars(D, tf); ax = _at(D, tf, Q["adx_tf"], D.ind("adx", Q["adx_tf"], 14)[0])
    pv = np.concatenate([[np.nan], vw[:-1]])
    with np.errstate(invalid="ignore"):
        rise = (vw > pv) if Q["slope"] else np.ones(B.n, bool); fall = (vw < pv) if Q["slope"] else np.ones(B.n, bool)
        gr = (B.c > B.o) if Q["color"] else np.ones(B.n, bool); rd = (B.c < B.o) if Q["color"] else np.ones(B.n, bool)
        up = (B.c > hi0) & (B.c > vw) & rise & gr & (ax >= Q["adx_min"])
        dn = (B.c < lo0) & (B.c < vw) & fall & rd & (ax >= Q["adx_min"])
        exc = sig_from(D, tf, (B.c < B.o) & (B.c < vw)); exp_ = sig_from(D, tf, (B.c > B.o) & (B.c > vw))
    early = B.e < T(Q["orb_end"]); up[early] = False; dn[early] = False
    out = []
    for s, j, e in scan(D, tf, up, dn, Q["t_from"], Q["t_to"]):
        trig = float(B.h[j] if s > 0 else B.l[j]); m = None
        for q in range(e + 1, min(e + Q["wait"] * tf, 374) + 1):              # buy when price trades beyond the signal candle
            if (s > 0 and D.H[q] > trig) or (s < 0 and D.L[q] < trig): m = q; break
        if m is None: continue
        stop = float(vw[j]) if Q["stop_on"] == "vwap" else float(lo0 if s > 0 else hi0)
        out.append(I(D, s, m, stop, rr=Q["rr_t"], ref=trig, sig=exc if s > 0 else exp_))
    return sorted(out, key=lambda x: x["m"])


@strat("R1-107", "15-minute opening range break with VWAP and ADX filter", "buy",
       P=dict(strike="atm", expiry="near", maxn=2, tx="15:15", tf=5, orb_end="09:30", adx_tf=5, adx_min=20, slope=True, color=True,
              wait=3, stop_on="vwap", rr_t=2.0, t_from="09:30", t_to="14:30"),
       notes="The range is NIFTY's high and low from 9:15 to 9:30. On 5-minute candles a green candle that closes above it and above a rising VWAP, with ADX 14 at 20 "
             "or more, is the signal: the ATM call of this week is bought when NIFTY trades above that candle's high within the next three candles. A red candle "
             "below the range and below a falling VWAP, broken at its low, buys the ATM put. The stop is VWAP as it stood at the signal candle, the target "
             "twice the risk; a red candle that closes below VWAP (a green one above it for a put) ends the trade earlier. Signals count from 9:30 to 14:30, "
             "two trades a day, out by 15:15.",
       filled="The video names no option: the ATM option is bought. NIFTY has no volume: VWAP is the plain average of the day's prices, and the volume spike "
              "that should come with the breakout is not asked for. The stop may stand at VWAP or at the other end of the range: VWAP is taken. A rising VWAP "
              "stands higher than one candle before. Only the put side is taught with a coloured candle, a red one: the call mirrors it with a green one. The three candles "
              "to pass the high, ADX on the 5-minute chart and the hours are ours; two trades, as two stops in a row end the day in the video. Left out, as no "
              "measure is given: a narrow range, a big opening gap, heavy news, the exit after a failed retest and the exit once the price has run far from VWAP.")
def _(D, Q): return _r107(D, Q)


# ------------------------------------------------------------------------------------------------------------- R1-108
def _r108(D, Q):
    """break of the 10:00-10:15 15-minute candle; stop at its other end (bigger earlier candle if tiny, 60% or skip if huge); half at 1:1, the rest
    trailed until a 15m candle closes across the 9 EMA; after a stop a second break or a reverse break within the hour"""
    B = D.bars(15); j4 = 3
    if not np.isfinite(B.c[j4]): return []
    hi4, lo4 = float(B.h[j4]), float(B.l[j4]); R4 = hi4 - lo4
    if R4 <= 0: return []
    big = R4 > Q["big_pts"]
    if big and Q["big_mode"] == "skip": return []                              # 'leave the day' for a very large fourth candle
    b = Q["buf"]
    if R4 < Q["small_pts"]:                                                     # very small: the bigger candle before it
        cand = [j for j in (2, 1) if np.isfinite(B.c[j])]
        jb = next((j for j in cand if B.h[j] - B.l[j] >= Q["small_pts"]), max(cand, key=lambda j: B.h[j] - B.l[j]) if cand else None)
        st = {1: min(lo4, float(B.l[jb])) - b, -1: max(hi4, float(B.h[jb])) + b} if jb is not None else {1: lo4 - b, -1: hi4 + b}
    elif big:                                                                   # very large and still traded: 60% of the candle
        st = {1: hi4 - Q["big_frac"] * R4 - b, -1: lo4 + Q["big_frac"] * R4 + b}
    else:
        st = {1: lo4 - b, -1: hi4 + b}
    em = D.ind("ema", 15, Q["ema_n"])
    with np.errstate(invalid="ignore"):
        dc = (B.c < em) & (B.c < B.o) if Q["ex_color"] else (B.c < em); dp = (B.c > em) & (B.c > B.o) if Q["ex_color"] else (B.c > em)
    exc, exp_ = sig_from(D, 15, dc), sig_from(D, 15, dp)
    a, last = int(B.e[j4]) + 1, T(Q["t_to"]); arm = {1: True, -1: True}; out = []; first = None
    for m in range(a, min(last, 374) + 1):
        h, l, c = D.H[m], D.L[m], D.C[m]
        if not np.isfinite(h): continue
        if first is not None and m > first + Q["win2"]: break                  # a second chance only within the hour
        up, dn = arm[1] and h > hi4, arm[-1] and l < lo4
        if up and dn: up, dn = (c >= D.O[m]), (c < D.O[m])
        for s, hit in ((1, up), (-1, dn)):
            if not hit: continue
            lvl = hi4 if s > 0 else lo4; more = {} if first is None else {"after": "stop"}                 # ... and only when the first trade was stopped
            out.append(I(D, s, m, st[s], rr=Q["r1"], ref=lvl, itgt2=None, sig=exc if s > 0 else exp_, **more)); arm[s] = False
            if first is None: first = m
        if not up and c <= hi4: arm[1] = True                                   # back inside: a fresh break may come
        if not dn and c >= lo4: arm[-1] = True
    return out


@strat("R1-108", "10 AM fourth 15-minute candle break with 9 EMA trail", "buy",
       P=dict(strike="atm", expiry="near", maxn=2, tx="15:15", small_pts=20.0, big_pts=80.0, big_mode="skip", big_frac=0.6, buf=0.0,
              r1=1.0, ema_n=9, ex_color=True, win2=60, t_to="14:30"),
       notes="15-minute NIFTY: the high and the low of the day's fourth candle, 10:00 to 10:15, are marked. As soon as NIFTY trades above the high the ATM call of this "
             "week is bought, below the low the ATM put, until 14:30. The stop is the candle's other end, or the far end of the bigger candle before it when the "
             "fourth one is very small; a very large fourth candle means no trade that day. Half is sold at 1:1, the rest is kept until a red 15-minute candle "
             "closes below the 9 EMA (a green one above it for a put) or until 15:15; that candle also ends a trade that has not reached 1:1. If the first trade "
             "is stopped, one more is taken, on a fresh break of the same level or on the break of the other side, within an hour of the first break.",
       filled="No strike or expiry is named: ATM of this week. Very small and very large are not measured: under 20 and over 80 NIFTY points. For a very large candle "
              "the video says to leave the day; its second choice, a stop at 60% of the candle, is not used. The first target is the least the video asks for; 1:2 and "
              "1:3 are named as well. The second chance is spoken as '1 hour' or '1 o'clock', the captions leave it open: an hour after the first break. "
              "Left out: the wish that Sensex breaks out too, as Sensex is not recorded here, the trader's own indicator, the small buffer that may be added to the "
              "stop, and the advice to wait for a good candle before the second trade, which has no measure. 14:30 as the last entry is ours.")
def _(D, Q): return _r108(D, Q)


# ------------------------------------------------------------------------------------------------------------- R1-118
def _r118(D, Q):
    """a 5-minute candle closes outside the 09:15-09:20 candle's range: trade that way; stop the breakout candle's other end"""
    hi, lo = hl(D, "09:15", Q["rng_end"]); r = first_break(D, hi, lo, T(Q["rng_end"]), Q["t_to"], tf=Q["tf"], mode="close", buf=Q["buf"])
    if not r: return []
    s, m = r; B = D.bars(Q["tf"]); j = B.at(m)
    stop = float(B.l[j] if s > 0 else B.h[j])
    return [I(D, s, m, stop, rr=Q["rr_t"])]


@strat("R1-118", "First 5-minute candle opening range breakout", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", rng_end="09:20", tf=5, buf=0.0, rr_t=2.0, t_to="14:30"),
       notes="The high and low of NIFTY's first 5-minute candle, 9:15 to 9:20, are the range. The first 5-minute candle that closes above it buys the ATM call of this "
             "week, the first one that closes below it the ATM put. The stop is the other end of that breakout candle, the target twice the risk, both watched on "
             "NIFTY. One trade a day: the first close outside counts, up or down, until 14:30; out by 15:15.",
       filled="The video names no option: the ATM option is bought (whether to buy or to sell options is left to the viewer). Profit is booked 'by risk-reward' without a "
              "ratio: twice the risk. The candle should close 'well' outside, again without a measure: any close outside counts. The stop is shown for a fall only, "
              "at the breakout candle's high: a call mirrors it with the low. One trade a day and the hours are ours. Left out: a stop read from the option's own "
              "chart, named as another way, and leaving at cost when the move stalls, which has no measure. The trader also names "
              "ranges of 15, 30 and 60 minutes; the 5-minute range shown on the chart is the one played.")
def _(D, Q): return _r118(D, Q)
