"""Coder 2: R1-206 (premium back at its opening price), R1-207 (Hull 20/100 on 1 minute), R1-208 (first 15-minute break with a narrow CPR), R1-214-1 and
R1-214-2 (VWAP break, VWAP pullback), R1-226 (50-point grid, call and put), R1-229 (Heikin Ashi against its average, always in), R1-232 (ADX and DI cross,
option above its VWAP), R1-241 (first red 5-minute candle)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, opt_intent, opt_bars, opt_vwap, pivots, vwap_bars, NAN


def _swing(x, i, k=2):
    """the last swing low of the row x that is known at i (k candles on each side, as in P.swings), or the lowest value since, if it went below. For
    swing highs give the highs turned round (-H.h). NaN without one. Looks back from i only as far as it must."""
    for a in range(i - k, max(i - 400, k) - 1, -1):
        if x[a] < x[a - k:a].min() and x[a] <= x[a + 1:a + k + 1].min(): return float(np.nanmin(x[a:i + 1]))
    return NAN


# ------------------------------------------------------------------------------------------------------ the premium's own opening price
@strat("R1-206", "ATM option bought back at its opening price in a pullback", "buy",
       P=dict(strike="sig", maxn=1, t0="09:20", t1="12:00", up=50.0, back=25.0, buf=3.0, book=.15),
       notes="NIFTY first moves at least 50 points up from its open, then gives back 25 or more but stays above the open, while the call that was at the "
             "money at the open has come all the way back to its own opening price. If the option chain shows support (more puts than calls added since the "
             "open around the money), the first small green 5-minute candle of that call at this price is bought. Stop 3 rupees under that candle's low, "
             "booked at +15%, one trade a day, mornings only. After a fall the mirror buys the put.",
       filled="Only the call is explained; the put is its mirror. The 50 and 25 points are the trader's example, used here as the least size. The chart is "
              "not named: 5-minute candles of the option. 'Back at its opening price' means within 3% of it after trading at least 5% above; 'small' means "
              "no bigger than the option's average candle of the day so far. How to read the chain is not taught: open interest added over the seven strikes "
              "around the money is used, and it also stands for 'the trend is still up'. The stop's buffer (2 to 4 points) is 3, the goal (10 to 20%) is "
              "15%, and 'morning' ends at 12:00. It is said to be often seen on the expiry day and the day before: every day is played.")
def _(D, Q):
    N, out = D.bars(5), []
    for s in (1, -1):
        K = D.atm(0, D.open); o = D.opt(s, K, 0); f = np.flatnonzero(np.isfinite(o["o"][:5])) if o is not None else ()
        if not len(f): continue
        op = float(o["o"][f[0]]); b = opt_bars(o, 5); r = b["h"] - b["l"]; far = np.fmax.accumulate(D.H if s > 0 else -D.L)
        for j in range(1, N.n):
            m = int(N.e[j]); c = float(D.Cf[m])
            if not (np.isfinite(b["c"][j]) and np.isfinite(N.c[j])): continue
            if far[m] - s * D.open < Q["up"] or far[m] - s * c < Q["back"] or s * (c - D.open) <= 0: continue
            if not np.isfinite(r[:j]).any() or not (b["c"][j] > b["o"][j] and r[j] <= np.nanmean(r[:j])): continue
            if not (np.nanmin(b["l"][j - 1:j + 1]) <= 1.03 * op and b["c"][j] >= .92 * op): continue
            if not np.nanmax(b["h"][:j]) >= 1.05 * op: continue
            dc, dp = P.oi_flow(D, m)
            if s * (dp - dc) > 0: out.append(opt_intent(s, m, K, 0, stop=max(b["l"][j] - Q["buf"], .05), ptgt_x=Q["book"], tag=f"back at its opening price {op:.0f}"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ Hull averages, 1 minute
@strat("R1-207", "Hull average 20 crossing Hull 100 on 1-minute candles", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=1.5),
       notes="1-minute NIFTY with a fast (20) and a slow (100) Hull moving average. When the fast line crosses above the slow one and is still above it at the "
             "close of the next candle, the ATM call is bought; a cross below, confirmed the same way, buys the put. Stop 1 point beyond the last swing low "
             "(high for the put), 10 to 100 points away, target 1.5 times the risk, at most three trades a day.",
       filled="The video names no option and tests the rule on Ethereum: the ATM option of this week is bought on NIFTY's chart. 'Wait for it to confirm' is "
              "not explained: one more closed candle with the lines still crossed. The last swing low is a low with three higher lows on each side, or the "
              "lowest price since. The 1-minute chart stands only in the title. Trading time (9:20 to 14:45) and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); f, g = H.ind("hma", 20), H.ind("hma", 100); out = []
    for i in H.today("09:20", "14:45"):
        s = P.cross(f, g, i - 1)
        if not s or not s * (f[i] - g[i]) > 0: continue
        lv = s * _swing(H.l if s > 0 else -H.h, i, 3); m = int(H.m[i])
        if lv == lv: out.append(I(D, s, m, P.stop_by(D, s, m, lv, most=100), rr=Q["rr_t"], tag="Hull cross"))
    return out


# ------------------------------------------------------------------------------------------------------ first 15 minutes, CPR and pivots
@strat("R1-208", "First 15-minute break with a narrow CPR, beyond yesterday's high and R1", "buy",
       P=dict(maxn=2, t1="14:45", gap_max=2.0, buf=2.0),
       notes="On a day whose CPR is narrower than the day before's, the first 5-minute candle that closes above the first 15-minute candle's high, "
             "yesterday's high and the pivot R1 together buys the ATM call; the mirror below the first 15 minutes' low, yesterday's low and S1 buys the put. Stop 2 "
             "points under the breaking candle's low, or under the previous one's too if the breaking candle is small. Half is booked at the next pivot (R2, for puts S2), "
             "then the stop goes to half of that move and trails while the rest runs to R3 (S3). No trade when NIFTY opens beyond R2 or S2 or gaps more than 2%.",
       filled="'Narrow' follows the trader's own words, narrower than the day before; 'breaks' is a 5-minute close. The first 15 minutes need not have "
              "passed the levels already, as in the trader's own charts. A break of yesterday's high alone is allowed once in the video, but the example of a "
              "short waits for S1 as well, so the pivot is asked for too. A small candle is one under the average of the 14 before. The trader books 60 to "
              "70% at the first target, here half. The targets are told in two ways: the one for an entry beyond R1 is used, a pivot nearer than the risk "
              "is passed over, and there is no trade beyond R3. The 2% gap limit was said for shares. RSI is only in the title. The video names no option: "
              "the ATM option is bought. 'Take few trades': one a side at most, until 14:45.")
def _(D, Q):
    v = pivots(D); h, l, c = D.daily(2)[1:]; hi, lo = P.first_range(D, 15); H = P.hist(D, 5); out = []
    if not v["TC"] - v["BC"] < abs(2 * (h + l + c) / 3 - (h + l)) or not v["S2"] <= D.open <= v["R2"]: return []
    for s, lv, L in ((1, max(hi, D.PH, v["R1"]), (v["R2"], v["R3"])), (-1, min(lo, D.PL, v["S1"]), (v["S2"], v["S3"]))):
        i = P.break_at(H, lv, s, H.today("09:30", "14:45"))
        if i is None: continue
        far = H.l if s > 0 else -H.h; m = int(H.m[i]); c = float(D.Cf[m]); low = s * float(far[i] if P.rng(H, i) >= H.atr(i - 1) else min(far[i], far[i - 1]))
        st = P.stop_by(D, s, m, low - s * (Q["buf"] - 1), most=100); T_ = [x for x in L if s * (x - c) >= abs(c - st)]
        if len(T_) == 2: out.append(I(D, s, m, st, tgt=T_[0], itgt2=T_[1], itrail=(abs(T_[0] - c), .5 * abs(T_[0] - c)), tag="first 15 minutes"))
        elif T_: out.append(I(D, s, m, st, tgt=T_[0], tag="first 15 minutes"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ VWAP
def _vwap_day(D):
    """5-minute candles, the day's average price at each of today's, the side of it each one closed on, how often that side has changed so far"""
    H = P.hist(D, 5); v = vwap_bars(D, 5)
    with np.errstate(invalid="ignore"): side = np.nan_to_num(np.sign(H.c[H.off:] - v))
    return H, v, side, np.concatenate([[0], np.cumsum((side[1:] != side[:-1]) & (side[1:] != 0))])


@strat("R1-214-1", "VWAP breakout: strong close across, more volume, the next candle holds", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, calm=6),
       notes="5-minute NIFTY goes sideways under its day's average price for at least three candles. Then a strong candle closes above it with more volume "
             "than the five candles before, and the next candle also closes above it: the ATM call is bought at that close if NIFTY stands above its 50 EMA "
             "too. The stop is 1 point under the lowest price since that sideways stretch began (10 to 100 points away), the target twice the risk. The "
             "mirror buys the put. No trade once the day has crossed the average more than six times: that is a sideways day.",
       filled="NIFTY has no volume: its average price of the day stands in for VWAP, and the contracts traded in this week's options near the money for the "
              "volume. 'Some consolidation' is three candles within 2.5 average candles that all close on that side. A strong candle has a body of 60% of its "
              "range and at least an average range. For 'a retest or continuation' the next candle's close is taken, whether it dipped to the average or not. The "
              "broader structure is read by the 50 EMA, as the video does itself. The limit of six crossings lies "
              "between the video's own trending day (1) and sideways day (11). No target is given: 2 x the risk. The chart (5 minutes, called popular), the "
              "times 9:20 to 14:45, two trades a day and the ATM option are ours; the video names no option.")
def _(D, Q):
    H, v, side, turns = _vwap_day(D); e = H.ind("ema", 50); vb = P.vol_bars(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        j = i - H.off; b = j - 1; s = int(side[j])                            # candle b breaks, candle j holds
        if j < 4 or not s or side[b] != s or not (side[b - 3:b] == -s).all() or P.box(H, i - 1, 3) is None: continue
        if P.strong(H, i - 1) != s or not vb[b] > vb[max(b - 5, 0):b].mean() or turns[b] > Q["calm"] or not s * (H.c[i] - e[i]) > 0: continue
        m = int(H.m[i]); low = float(np.nanmin(H.l[i - 4:i + 1]) if s > 0 else np.nanmax(H.h[i - 4:i + 1]))
        out.append(I(D, s, m, P.stop_by(D, s, m, low, most=100), rr=Q["rr_t"], tag="VWAP break"))
    return out


@strat("R1-214-2", "VWAP pullback with a rejection candle, stop under the pullback", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, tol=.0005, calm=6),
       notes="NIFTY trades above its day's average price and above its 50 EMA (5-minute candles). It has been at least one average candle away since it crossed that "
             "price, comes back to it, and a candle that touches it closes back above it, green or with a long lower wick: the ATM call is bought at that close. "
             "The stop is 1 point under the lowest price of the pullback (10 to 100 points away), the target twice the risk. The mirror below the average "
             "price buys the put. No trade once the day has crossed the average more than six times.",
       filled="NIFTY has no volume: its average price of the day stands in for VWAP. 'Above it' means the three candles before closed above it; 'back to it' "
              "means within 0.05%. The bullish structure is read by the 50 EMA, as the video does itself. The rejection candle's close is taken as the "
              "confirmation. The limit of six crossings lies between the video's own trending day (1) and sideways day (11). No target is given: 2 x the "
              "risk. The chart (5 minutes, called popular), the times 9:20 to 14:45, two trades a day and the ATM option are ours; the video names no option.")
def _(D, Q):
    H, v, side, turns = _vwap_day(D); e = H.ind("ema", 50); out = []
    for i in H.today("09:20", "14:45"):
        j = i - H.off; s = int(side[j - 1]) if j >= 3 else 0
        if not s or not (side[j - 3:j] == s).all() or turns[j] > Q["calm"] or not s * (H.c[i] - e[i]) > 0 or not P.rejection(H, i, v[j], s, Q["tol"] * v[j]): continue
        a = i - 3
        while a > H.off and side[a - 1 - H.off] == s: a -= 1                  # since NIFTY closed on this side
        x = s * (H.h[a:i] if s > 0 else H.l[a:i]); k = a + int(np.nanargmax(x))       # the farthest point: the pullback starts there
        if x[k - a] - s * v[j] < H.atr(i): continue
        low = float(np.nanmin(H.l[k:i + 1]) if s > 0 else np.nanmax(H.h[k:i + 1])); m = int(H.m[i])
        out.append(I(D, s, m, P.stop_by(D, s, m, low, most=100), rr=Q["rr_t"], tag="VWAP pullback"))
    return out


# ------------------------------------------------------------------------------------------------------ the 50-point grid
@strat("R1-226", "50-point grid, call and put together, 3 ATR stop and 9 ATR target", "buy",
       P=dict(maxn=60, tx="15:10", step=50, sl=3.0, tp=9.0),
       notes="Grid lines stand at every 50 points of NIFTY. When a 5-minute candle passes through a line, the ATM call and the ATM put are both bought at its "
             "close. Each is a trade of its own: out when NIFTY has gone 3 x ATR against it or 9 x ATR for it, so one side is stopped and the other may "
             "run. No new pair while two trades are still open. Entries from 9:20 to 15:00, the rest is closed at 15:10.",
       filled="The video buys and sells the index itself: here the call stands for the long and the put for the short, ATM, this week. The candle is not "
              "named: 5 minutes; the ATR's length neither: 14. As in the code shown, a line counts as crossed when it lies between the candle's low and high. "
              "The closing time is garbled in the captions ('151'): read as 15:10. The number of pairs a day is not limited by the trader.")
def _(D, Q):
    H = P.hist(D, 5); atr = H.ind("atr", 14); out, ends = [], []
    for i in H.today("09:19", "14:59"):
        if np.floor(H.l[i] / Q["step"]) == np.floor(H.h[i] / Q["step"]) or not atr[i] > 0: continue
        m = int(H.m[i]); c = float(D.Cf[m]); r = float(atr[i])
        if sum(q > m for q in ends) >= 2: continue                            # two trades are still open
        line = min(np.arange(np.floor(H.l[i] / Q["step"]) + 1, np.floor(H.h[i] / Q["step"]) + 1) * Q["step"], key=lambda x: abs(x - c))
        for s in (1, -1):
            st, tg = c - s * Q["sl"] * r, c + s * Q["tp"] * r
            with np.errstate(invalid="ignore"): f = np.flatnonzero((D.L[m + 1:] <= st) | (D.H[m + 1:] >= tg) if s > 0 else (D.H[m + 1:] >= st) | (D.L[m + 1:] <= tg))
            ends.append(m + 1 + int(f[0]) if len(f) else 999); out.append(I(D, s, m, st, tgt=tg, overlap=True, tag=f"grid line {line:.0f}"))
    return out


# ------------------------------------------------------------------------------------------------------ Heikin Ashi, always in the market
def _ha(D):
    """5-minute candles and the side of its 50-candle average on which each Heikin Ashi close stands: +1 / -1 (0: unknown)"""
    if "s02ha" not in D._oc:
        H = P.hist(D, 5); c = H.ind("ha")[3]
        with np.errstate(invalid="ignore"): D._oc["s02ha"] = H, np.nan_to_num(np.sign(c - E.ema(c, 50))).astype(int)
    return D._oc["s02ha"]


def _turned(D, Q, pos, m):
    """the day's last candle ends with the market: its turn waits for the next opening, where P.at still gives that candle"""
    H, side = _ha(D); return "reverse signal" if m < T("15:29") and side[P.at(H, m)] == -pos.s else None


@strat("R1-229", "Heikin Ashi against its 50 EMA, stop and reverse, held overnight", "buy",
       P=dict(expiry="next_exp", maxn=30), manage=_turned,
       notes="5-minute Heikin Ashi candles of NIFTY with one 50-candle average (EMA), always in the market. When a candle closes above the average the ATM call "
             "is bought and a put that is held is sold; when one closes below it, the other way round. There is no stop and no target: only the opposite "
             "signal ends a trade, also on a later day. The day's last candle closes with the market, so its signal is traded at the next opening. On the "
             "expiry day at 15:15 the option is exchanged for next week's of the same side.",
       filled="Taught on NIFTY futures, long and short: here the ATM call stands for the long, the ATM put for the short, on NIFTY's own chart, and because an "
              "option runs out it is renewed on the expiry day. The length of the average is garbled in the captions ('... day EMA'); 50 is used because it "
              "turns about 1,000 times in 250 sessions, near the 924 trades a year the trader counts (a 30 average would turn 1,400 times). A signal counts "
              "at the candle's close. Without a position a day starts on the side that is running.")
def _(D, Q):
    H, side = _ha(D); out = []; a = H.off - 1                                 # a: yesterday's last candle, traded at the opening (if it is not held already)
    if a > 0 and side[a]: out.append(I(D, int(side[a]), 0, carry="expiry", tag="turn" if side[a] != side[a - 1] else "side that is running"))
    for n, i in enumerate(H.today("09:19", "15:24")):
        s, m = int(side[i]), int(H.m[i]); turn = side[i] != side[i - 1]
        if s and (turn or n == 0 or (D.is_exp and m == T("15:14"))): out.append(I(D, s, m, carry="expiry", tag="turn" if turn else "side that is running"))
    return out


# ------------------------------------------------------------------------------------------------------ ADX and DI, the option above its VWAP
@strat("R1-232", "ADX above 20 and a DI cross, option closes above its VWAP", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", adx=20.0, rr_t=2.0, least=5.0),
       notes="1-minute NIFTY with ADX and its two DI lines. When DI+ crosses above DI- while ADX is above 20, the call one strike in the money is watched: after a "
             "green NIFTY candle it is bought as soon as one of its own 1-minute candles closes green and above its VWAP, with ADX still above 20 and the lines "
             "not crossed back. DI- crossing above DI+ and a red NIFTY candle do the same for the put. Stop at the option's last swing low, target twice that "
             "risk, at most three trades a day.",
       filled="The ADX length is not stated: 14. 'In or at the money' is allowed; both examples take a strike just in the money. How old the cross may be is "
              "not said: it counts until the lines cross back, for one trade. One option price a minute is recorded, so its candles and swing lows are made of "
              "these. A swing low is a low with two higher ones on each side, or the lowest price since, and at least 5 points away (the two examples: 20 and "
              "16 points). Holding on beyond the target with a moved stop is only called possible, without a rule: not played. Times (9:20 to 14:45) and "
              "three trades a day are ours.")
def _(D, Q):
    a, up, dn = D.ind("adx", 1, 14); y = D.ind_prev("adx", 1, 14); body = D.C - D.O; opts, out = {}, []
    with np.errstate(invalid="ignore"): side, old = np.nan_to_num(np.sign(up - dn)).astype(int), np.nan_to_num(np.sign(y[1] - y[2])).astype(int)
    f = np.flatnonzero(old); last = old[f[-1]] if len(f) else 0; s, K, moved = 0, 0, False
    for m in range(T("14:45") + 1):
        d = int(side[m])
        if not d: continue
        if d != last:                                                         # the lines cross: a new watch, on the strike of this moment
            last, s, K, moved = d, d if a[m] > Q["adx"] else 0, D.atm(m) - 50 * d, False
            if s and (s, K) not in opts: o = D.opt(s, K, 0); opts[s, K] = (o, opt_vwap(o)) if o is not None else None
        if not s or opts[s, K] is None: continue
        moved = moved or s * body[m] > 0; o, v = opts[s, K]
        if moved and m >= 5 and a[m] > Q["adx"] and o["c"][m] > o["o"][m] and o["c"][m] > v[m]:
            c = float(o["c"][m]); lv = _swing(o["l"], m); st = max(min(lv if lv == lv else float(np.nanmin(o["l"][:m + 1])), c - Q["least"]), .05)
            out.append(opt_intent(s, m, K, 0, stop=st, tgt=c + Q["rr_t"] * (c - st), tag="DI cross, option above its VWAP")); s = 0
    return out


# ------------------------------------------------------------------------------------------------------ the first red candle
@strat("R1-241", "Close beyond the first red 5-minute candle after 9:20", "buy",
       P=dict(maxn=1, big=2.0, rr_t=2.0),
       notes="5-minute NIFTY. The 9:15 candle is ignored and the first red candle after it is marked. When a later candle closes above its high, the ATM call is "
             "bought as soon as NIFTY passes that candle's own high; a close below its low buys the put under that candle's low (a wick beyond is not enough). "
             "Stop 1 point beyond that candle's other end, or beyond the previous candle's too if it is a small one; target twice the risk, and at 1:1 the stop "
             "moves to the entry. One trade a day; none when the first red candle is more than twice the average candle.",
       filled="The trader says sell and speaks of premium: the put is bought; the strike is not stated: ATM. 'A very big red candle' is one of more than twice the "
              "average of the 14 candles before, which skips about one day in ten, as in the days shown; a small signal candle is one under that average. The "
              "entry waits at the signal candle's high or low, where the trader marks it, until its stop level is touched. Of the two tips for 1:1 (stop to "
              "cost, or book half and stop to cost) the first is played. One trade a day, as on every day shown: after a stop the trader leaves the day. "
              "Entries until 14:45, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); idx = H.today("09:20", "14:45"); r = next((i for i in idx if P.red(H, i)), None); free = 0
    if r is None or P.rng(H, r) > Q["big"] * H.atr(r - 1): return []
    for i in idx:
        s = 1 if H.c[i] > H.h[r] else -1 if H.c[i] < H.l[r] else 0; e = int(H.m[i])
        if i <= r or not s or e < free: continue
        a = i if P.rng(H, i) >= H.atr(i - 1) else i - 1; x = float(H.h[i] if s > 0 else H.l[i]); low = float(H.l[a:i + 1].min() if s > 0 else H.h[a:i + 1].max())
        for m in range(e + 1, T("14:45") + 1):
            if s * ((D.L[m] if s > 0 else D.H[m]) - low) <= 0: free = m; break                              # the other end first: no trade from this candle
            if s * ((D.H[m] if s > 0 else D.L[m]) - x) >= 0: return [I(D, s, m, P.stop_by(D, s, m, low, most=100), rr=Q["rr_t"], ref=x, ibe=1.0, tag="first red candle")]
        else: break
    return []
