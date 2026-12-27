"""R1-033 R1-046 R1-048 R1-056-1: the highs and lows of the last two days with RSI and the 15 EMA; an opening range breakout with the stop on the option's price;
the MACD with the RSI's 50 line; breaks of the strikes with the most open interest at 9:20."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, hl, scan, sig_from, NAN


# ------------------------------------------------------------------------------------------------ the last two days' highs and lows, RSI and the 15 EMA
def _r033(D, Q):
    """near one of the last two days' lows with the RSI oversold, the first close back above the EMA buys the call (mirrored at their highs: the put)"""
    tf = Q["tf"]; B = D.bars(tf); n = B.n; rs = D.ind("rsi", tf, Q["rsi_n"]); em = D.ind("ema", tf, Q["ema_n"])
    ye = D.ind_prev("ema", tf, Q["ema_n"]); ye = ye[np.isfinite(ye)]; yc = E._bars_all(tf)["c"][D.ix - 1]; yc = yc[np.isfinite(yc)]      # yesterday's last candle, for a cross on today's first
    pc = np.concatenate([[float(yc[-1]) if len(yc) else NAN], B.c[:-1]]); pe = np.concatenate([[float(ye[-1]) if len(ye) else NAN], em[:-1]])
    d2 = D.daily(2); nr = Q["near"]; ob = Q["ob"]; os_ = 100 - ob; at_lo = np.zeros(n, bool); at_hi = np.zeros(n, bool)
    with np.errstate(invalid="ignore"):
        for x in (D.PL, d2[2]): at_lo |= (B.l <= x + nr) & (B.h >= x - nr)
        for x in (D.PH, d2[1]): at_hi |= (B.l <= x + nr) & (B.h >= x - nr)
        osd = rs < os_; obt = rs > ob; up_x = (B.c > em) & (pc <= pe) & (rs > os_); dn_x = (B.c < em) & (pc >= pe) & (rs < ob)
    s1, s2a, s2b = T(Q["s1_end"]), T(Q["s2_start"]), T(Q["s2_end"]); out = []
    for j in range(n):
        if not np.isfinite(B.c[j]): continue
        t = int(B.e[j]) + 1                                         # the candle's close (decision minute + 1)
        if not (t <= s1 or s2a <= t < s2b): continue
        a = max(0, j - Q["look"] + 1)
        for s, x, lv, ex in ((1, up_x, at_lo, osd), (-1, dn_x, at_hi, obt)):
            if not (x[j] and lv[a: j + 1].any() and ex[a: j + 1].any()): continue
            k = max(0, j - Q["nstop"] + 1); stop = float(np.nanmin(B.l[k: j + 1])) if s > 0 else float(np.nanmax(B.h[k: j + 1]))
            if s * (float(D.Cf[int(B.e[j])]) - stop) < 2: continue        # a stop nearer than two points is no stop
            out.append(I(D, s, int(B.e[j]), stop, rr=2.0))
    return out


@strat("R1-033", "Reversal at the last two days' high or low with RSI and 15 EMA", "buy",
       P=dict(maxn=1, tx="15:20", tf=5, rsi_n=15, ob=70, ema_n=15, near=10.0, look=6, nstop=2, s1_end="11:30", s2_start="13:00", s2_end="15:20"),
       notes="On the 5-minute NIFTY chart with the highs and lows of the last two trading days drawn in. When NIFTY has been at one of the two lows and the RSI (15) under 30 within "
             "the last six candles, the first candle that closes back above the 15 EMA with the RSI above 30 buys the ATM call. The put is the mirror: at one of the two highs with "
             "the RSI over 70, then a close below the 15 EMA with the RSI under 70. The stop lies at the low (for the put the high) of the last two candles, the target is twice that "
             "distance. One trade a day, only from 9:15 to 11:30 and from 13:00, out at 15:20.",
       filled="The video names no option: the ATM option of this week is bought. It gives no target (only that the move can be large): twice the risk is ours. Also ours: within 10 "
              "points counts as being at a level, touch and RSI may lie up to six candles before the entry, one trade a day, and no trade when the stop would be nearer than 2 "
              "points. The trade ends at 15:20, the end of the trader's own hours.")
def _(D, Q): return _r033(D, Q)


# ------------------------------------------------------------------------------------------------ 15-minute opening range, 5-minute signal
def _r046(D, Q):
    """15-minute opening range (9:15-9:30), buffer 5% of its width (at least 2 points); a 5-minute close above high + buffer buys
    the call (below low - buffer the put) if the fill is before 11:00, the index stop (signal candle low - buffer) is 10-50% of
    the width away and any previous-day high/low ahead is at least twice that far. Exits: index stop touch, premium -20% (1R),
    a 5-minute close back inside the range, 15-minute time stop below +0.5R, half at +2R and a 1R trail, out 15:10."""
    a = T(Q["rng_end"]); H, L = hl(D, 0, a)
    if not np.isfinite(H) or H <= L: return []
    W = H - L; buf = max(Q["bufp"] * W, Q["bufmin"]); tf = Q["tf"]; B = D.bars(tf); fb = T(Q["fill_by"])
    e_slot = 0 if D.dte - 1 >= Q["min_gap"] else 1
    with np.errstate(invalid="ignore"):
        back = {1: sig_from(D, tf, B.c < H), -1: sig_from(D, tf, B.c > L)}       # completed candle closes back inside
    lv_ahead = [x for x in (D.PH, D.PL) if np.isfinite(x)]
    armed = True; out = []; R = Q["R"]
    for j in range(B.n):
        c = B.c[j]
        if not np.isfinite(c) or B.a[j] < a: continue
        e = int(B.e[j])
        if L <= c <= H: armed = True; continue
        if not armed or e + 1 >= fb: continue
        s = 1 if c > H + buf else (-1 if c < L - buf else 0)
        if s == 0: continue
        stop = B.l[j] - buf if s > 0 else B.h[j] + buf; dist = s * (c - stop)
        if not (Q["dmin"] * W <= dist <= Q["dmax"] * W): continue
        ahead = [x for x in lv_ahead if s * (x - c) > 0]
        if ahead and min(s * (x - c) for x in ahead) < Q["room"] * dist: continue
        K = D.atm(e) - s * 50 * Q["itm"]; o = D.opt(s, K, e_slot)
        if o is None or not np.isfinite(o["cf"][e]): continue
        sg = back[s].copy()
        q0 = next((q for q in range(e + 1, min(e + 4, 375)) if np.isfinite(o["o"][q]) or np.isfinite(o["c"][q])), None)
        if q0 is not None:                                                     # time stop, from the engine's own fill
            px = (o["o"][q0] if np.isfinite(o["o"][q0]) else o["c"][q0]) + E.HSP[e_slot]; qe = q0 + Q["tstop_min"] - 1
            if qe < 375:
                hh = np.nanmax(np.nan_to_num(o["h"][q0: qe + 1], nan=-1.0))
                if hh < px * (1 + Q["tstop_r"] * R): sg[qe] = True
        r_est = R * (float(o["cf"][e]) + E.HSP[e_slot])                       # 1R in rupees, from the price at the signal
        it = {"s": s, "m": e, "K": int(K), "e": e_slot, "istop": float(stop), "ref": float(c), "sig": sg, "ptgt_x": Q["tgt_r"] * R}
        if Q["half"]: it.update(ptgt2=None, trail_pts=(Q["tgt_r"] * r_est, r_est))
        out.append(it); armed = False
    return out


@strat("R1-046", "15-minute opening range breakout with a premium trailing ladder", "buy",
       P=dict(strike="sig", expiry="near", maxn=2, tx="15:10", pstop=0.2, be=0.2,
              rng_end="09:30", tf=5, bufp=0.05, bufmin=2.0, fill_by="11:00", dmin=0.1, dmax=0.5, room=2.0, itm=0, min_gap=2,
              R=0.2, tgt_r=2.0, half=True, tstop_min=15, tstop_r=0.5),
       notes="NIFTY's high and low from 9:15 to 9:30 make the range, with a margin of 5% of its width (at least 2 points) around it. Before 11:00, a 5-minute "
             "candle that closes above range and margin buys the ATM call, one that closes below them the ATM put; NIFTY's stop lies one margin beyond that "
             "candle, and there is no trade unless it is 10 to 50% of the range's width away and yesterday's high or low, if one lies ahead, at least twice as "
             "far. The option is also sold when it has lost 20%, when a 5-minute candle closes back inside the range, when it has not gained 10% within 15 "
             "minutes, or at 15:10. At +20% its stop goes to the buying price; at +40% half is sold and the rest goes when it falls 20% of the buying price "
             "from its best. At most two trades a day, the second only after a 5-minute close back inside the range.",
       filled="Nearly everything is stated in the video. The trader allows the ATM strike or one in the money: ATM. As they ask, two full trading days must lie "
              "between today and the option's expiry, otherwise next week's option is bought. Their stop goes up in steps of 20% after the first sale; here it "
              "follows the best price at that distance, which is the same at every step and a little tighter in between. The option's price is seen once a "
              "minute. Left out: the limit order that is cancelled after 30 seconds and the limit on chasing the price (here the next recorded price is paid), "
              "the rule that buying and selling price may be at most 1% apart (at the money they are normally far closer), the pause around big announcements "
              "(no calendar here), and the position size and daily loss limit in percent of the capital.")
def _(D, Q): return _r046(D, Q)


# ------------------------------------------------------------------------------------------------ MACD and the RSI's 50 line, 5 minutes
def _r048(D, Q):
    """5-minute NIFTY: MACD (12,26,9) above zero and RSI 14 above 50 together -> call (both below -> put); out when MACD crosses
    its signal line back against the trade."""
    tf = Q["tf"]; B = D.bars(tf); rs = D.ind("rsi", tf, Q["rsi_n"]); mc, sl, _ = D.ind("macd", tf, Q["fast"], Q["slow"], Q["sg"])
    lv = Q["rsi_lv"]
    with np.errstate(invalid="ignore"):
        if Q["trig"] == "both":
            up = (mc > 0) & (rs > lv); dn = (mc < 0) & (rs < lv); edge = True
        else:                                                                  # RSI crosses 50 while MACD already agrees
            pr = np.concatenate([[NAN], rs[:-1]])
            up = (mc > 0) & (rs > lv) & (pr <= lv); dn = (mc < 0) & (rs < lv) & (pr >= lv); edge = False
        if Q["exit"] == "signal":
            xc, xp = E.cross_dn(mc, sl), E.cross_up(mc, sl)
        else:
            xc, xp = E.cross_dn(mc, 0.0), E.cross_up(mc, 0.0)
    ex = {1: sig_from(D, tf, xc), -1: sig_from(D, tf, xp)}
    return [{"s": s, "m": m, "sig": ex[s]} for s, j, m in scan(D, tf, up, dn, Q["t_from"], Q["t_to"], edge=edge)]


@strat("R1-048", "MACD trend with RSI 50-line entry on 5-minute NIFTY", "buy",
       P=dict(maxn=2, pstop=0.3, tf=5, rsi_n=14, rsi_lv=50, fast=12, slow=26, sg=9, trig="both", exit="signal", t_from="09:20", t_to="14:30"),
       notes="5-minute NIFTY candles with the MACD (12, 26, 9) and the RSI (14). When a candle closes with the MACD above zero and the RSI above 50, "
             "and the candle before it did not show both, the ATM call is bought; the same with the MACD below zero and the RSI below 50 buys the ATM "
             "put. The trade is held until the MACD crosses its signal line against it. Stop: the option has lost 30% of its price. At most two trades "
             "a day, signals from 9:20 to 14:30, sold by 15:15 at the latest.",
       filled="The video names no option: the ATM option of this week is bought. The trader calls it a concept, not a finished strategy, and gives no stop: 30% "
              "of the option's price is ours, as are the hours. For the way out they show the MACD crossing its average; a price target, a number of candles or "
              "a fixed time, which they also mention, have no figures and are left out. 'After two failed entries at the same level wait for a new breakout' "
              "has no exact rule: instead there are at most two trades a day. Flat zones, which the trader wants to avoid, are not filtered out: no measure is "
              "given.")
def _(D, Q): return _r048(D, Q)


# ------------------------------------------------------------------------------------------------ strikes with the most open interest at 9:20 (one video)
def _oi_levels(D, Q):
    """at the fix minute: NIFTY's close, the strike above it with the most call OI, the strike below it with the most put OI"""
    m0 = T(Q["t_fix"]); p = float(D.C[m0]) if np.isfinite(D.C[m0]) else float(D.Cf[m0])
    if not np.isfinite(p): return None
    atm = D.atm(m0); bc = bp = None
    for K in D.strikes():
        if abs(K - atm) > 50 * Q["width"]: continue
        if K > p:
            o = D.opt(1, K, Q["oi_exp"]); v = E.last_val(o["oi"], m0) if o is not None else NAN
            if np.isfinite(v) and (bc is None or v > bc[0]): bc = (v, K)
        if K < p:
            o = D.opt(-1, K, Q["oi_exp"]); v = E.last_val(o["oi"], m0) if o is not None else NAN
            if np.isfinite(v) and (bp is None or v > bp[0]): bp = (v, K)
    if bc is None or bp is None: return None
    return m0, p, float(bc[1]), float(bp[1])


def _r056(D, Q):
    lv = _oi_levels(D, Q)
    if lv is None: return []
    m0, p, kc, kp = lv; out = []; last = T(Q["last"]); prev = p
    for m in range(m0 + 1, min(last, 373) + 1):
        c = D.C[m]
        if not np.isfinite(c): continue
        up = c > kc and prev <= kc; dn = c < kp and prev >= kp; prev = c
        if not (up or dn): continue
        brk = 1 if up else -1; c = float(c)
        if brk * (c - p) <= 0: continue
        out.append(I(D, brk, m, p, rr=Q["rr_t"]))      # stop at the 9:20 price, target twice that risk
    return out


_LEVELS = ("At 9:20 NIFTY's price is noted, with the strike above it that has the most open interest in calls and the strike below it that has the most "
           "in puts; all three stay fixed for the day. ")
_OURS = ("The video names no option and counts NIFTY points: the ATM option of this week is bought. The price 'at 9:20' is the close of that minute. "
         "The open interest is that of this week's expiry, recorded for about ten strikes on each side of the money: the heaviest strike is looked for "
         "among these. Not stated in the video, so ours: one trade a day, the first break, and no entry after 14:30.")


@strat("R1-056-1", "Breakout of the 9:20 highest call or put OI strike", "buy",
       P=dict(maxn=1, tx="15:25", t_fix="09:20", width=20, oi_exp=0, last="14:30", rr_t=2.0),
       notes=_LEVELS + "The first 1-minute candle that closes above the call strike buys the ATM call; if one closes below the put strike first, the ATM put is "
             "bought. A mere touch does not count. The stop is NIFTY's 9:20 price, the target twice that distance; otherwise the option is sold at "
             "15:25. One trade a day.",
       filled=_OURS)
def _(D, Q): return _r056(D, Q)
