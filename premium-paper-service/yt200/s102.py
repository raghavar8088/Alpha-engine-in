"""Coder 102: R2-309 (bullish engulfing candle at a support on the option's own chart), R2-310 (a put of Rs 150-170 above its own 11:58 candle), R2-311 (open under a
resistance: a put bought in steps from the break of the day's low), R2-312 (call and put of Rs 150-170 at 9:30, bought at Rs 185)."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I, buy_stop_intent


# ------------------------------------------------------------------------------------------------------ R2-309
def _held(H, i, near):
    """a support under the option's candles i - 1 and i: a price at which its own chart has turned up before, or its low or close of yesterday, that one of the two came to
    within `near` average candles, with candle i closing above it"""
    y = np.flatnonzero(H.day[:H.off] == 1); L = [p for _, p, z, known in P.swings(H, 2) if z < 0 and known < i]
    if len(y): L += [float(H.l[y].min()), float(H.c[y[-1]])]
    lo, tol = min(H.l[i - 1], H.l[i]), near * H.atr(i - 1); return any(abs(lo - p) <= tol and H.c[i] > p for p in L)


@strat("R2-309", "Bullish engulfing candle at a support on the option's own chart", "buy",
       P=dict(strike="sig", maxn=2, under=1.5, rr_t=2.0, near=.5, wait=15),
       notes="The chart is the option's own price, call and put alike, on 5-minute candles. The option has been falling, one red candle after another, and has come to a support. When a green candle then covers the whole "
             "body of the red candle before it (wicks do not count), that option is bought as soon as its price passes the green candle's high. The stop is 1.5 rupees under the green candle's low, the target twice the "
             "risk; a shooting star at the top while the trade is ahead ends it earlier. No trade when the option is rising before the pattern.",
       filled="The video trades a Bank Nifty option: played on NIFTY, nothing had to be scaled. 3, 5, 15 and 60 minutes are allowed: 5 is used. The strike is not stated: the call and the put at the money at each candle's "
              "end, this week's expiry. A fall means that at least three of the five candles before the green one are red and the last of them closes at the lowest price of ten candles. The support was drawn by hand: a price at which the option's own "
              "chart has turned up since yesterday, or its low or close of yesterday, reached to within half an average candle. The stop is taught as 1 or 2 points under the low: the middle. No fixed target is taught, 1:1 to "
              "1:2 'can be reached': 1:2 is used. The buy order waits three candles. Hours 9:20 to 14:45, out at 15:15 and two trades a day are ours. One price a minute is recorded, so the option's candles are made "
              "of the minute prices.")
def _(D, Q):
    out = []
    for m in range(T("09:20") + 4, T("14:45"), 5):
        if m > D.upto or not np.isfinite(D.Cf[m]): break
        K = D.atm(m)
        for s in (1, -1):
            H = P.opt_chart(D, s, K, 0, 5, 1)
            if H is None: continue
            i = H.off + m // 5
            if i < 11 or not np.isfinite(H.c[i - 10:i + 1]).all() or P.engulf(H, i) != 1: continue
            w = slice(i - 5, i)
            if (H.c[w] < H.o[w]).sum() < 3 or H.c[i - 1] > H.c[i - 10:i].min() or not _held(H, i, Q["near"]): continue
            lv, st = round(float(H.h[i]) + .05, 2), round(float(H.l[i]) - Q["under"], 2)
            if st < .5: continue
            ex = np.zeros(375, bool); top = lv
            for q in range(i + 1, H.off + H.n):                               # a shooting star at the highest price since the pattern
                if not np.isfinite(H.c[q]): continue
                if H.h[q] >= top and H.c[q] > lv and P.pin(H, q) < 0: ex[H.m[q]] = True
                top = max(top, float(H.h[q]))
            out.append(buy_stop_intent(s, m, K, 0, lv, m + Q["wait"] + 1, st, lv + Q["rr_t"] * (lv - st), sig=ex, tag=f"{'call' if s > 0 else 'put'}: engulfing candle at a support"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-310
@strat("R2-310", "12 pm scalp: put of Rs 150-170 above its own 11:58 candle", "buy",
       P=dict(strike="sig", side="put", maxn=1, prem=160.0, over=1.0, sl=20.0, tp=40.0, last="14:45"),
       notes="Only the premium is watched, not NIFTY. At 11:58 the put of this week's expiry that costs about Rs 150 to 170 is taken and the high of its 1-minute candle of 11:58 is marked. From 12:01 on, never at "
             "12:00 itself, the put is bought when its price is one rupee above that high. If it never gets there, there is no trade that day. The stop is 20 rupees under the price paid, the target 40 rupees above it. "
             "Only the put is traded, one trade a day; what is left is sold at 15:15.",
       filled="The stop of Rs 20 and the words 'Target Double' stand only in the channel's written description. Double is read as twice the stop, Rs 40: the trader wants more than 1:1 and quotes a call bought at 85 with "
              "a target of 120; a premium that doubles would be the other reading. The candle's length is not said: a candle named 11:58 and an entry at 12:01 fit the 1-minute chart. Of the premiums between 150 and 170 "
              "the nearest to 160 is used. A price that is already above the mark before 12:01 is not bought: it must first be under it again. How long to wait and when to sell are not said: no entry after 14:45, out at "
              "15:15. One price a minute is recorded here, so the candle's high is the higher of its two ends. The channel's gap-day rule in the same description is another strategy (R1-037-2).")
def _(D, Q):
    q, u = T("11:58"), T(Q["last"]); K = D.by_premium(-1, q, Q["prem"], 0); o = D.opt(-1, K, 0) if K is not None else None
    if o is None: return []
    lv = round(float(np.fmax(o["h"][q], o["cf"][q])) + Q["over"], 2)
    m = next((z for z in range(T("12:01") - 1, u - 1) if o["cf"][z] < lv), None)            # the first minute from which the mark is a break upwards
    return [] if m is None else [buy_stop_intent(-1, m, K, 0, lv, Q["last"], pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag="put above its 11:58 candle")]


# ------------------------------------------------------------------------------------------------------ R2-311
def _in_steps(D, Q, pos, m):
    """the put (a call has its own stop and target): a lot more at 40% and at 80% of the first candle's range on the way back up, one on a strong red candle, then the stop stands
    above that candle; all out on a strong green candle; one lot sold at every new low of the day while ahead, the last one trailed"""
    x, L = pos.x, pos.legs; held = [i for i, g in enumerate(L) if g["open"]]; px = pos.price(held[0], m) if held else np.nan
    if pos.s > 0 or not (np.isfinite(px) and np.isfinite(D.C[m])): return None
    hi, lo = P.first_range(D, 3); r = hi - lo; avg = float(np.mean([g["in"] for g in L])); x["top"] = max(x.get("top", 0.0), px)
    if D.H[m] >= x.get("st", 1e9): return "NIFTY above the strong red candle"
    red = False; w = slice(m - 2, m + 1)
    if (m + 1) % 3 == 0 and np.isfinite(D.C[w]).all():                       # a 3-minute candle is finished
        o, h, l, c = D.O[m - 2], D.H[w].max(), D.L[w].min(), D.C[m]
        if c - o >= Q["big"] * r: return "strong green candle"
        red = o - c >= .6 * (h - l) and o - c >= Q["big"] / 2 * r
    if len(held) == 1 and (x.get("sold") or x["top"] >= (1 + Q["ahead"]) * avg) and px <= (1 - Q["trail_"]) * x["top"]: return "trailing stop"
    if red and x.get("sold"): x["st"] = float(min(x.get("st", 1e9), h + 1))
    if len(held) > 1 and px > avg and D.L[m] < np.nanmin(D.L[:m]): x["sold"] = x.get("sold", 0) + 1; return [("close", held[0], "one lot sold at a new low")]
    if x.get("sold") or "st" in x: return None
    if red and len(L) > 1: x["st"] = float(h + 1); return [("open", -1, L[0]["K"], 1, L[0]["e"], 1)]
    if len(L) <= len(Q["adds"]) and D.H[m] >= lo + Q["adds"][len(L) - 1] * r: return [("open", -1, L[0]["K"], 1, L[0]["e"], 1)]
    return None


@strat("R2-311", "Open under a resistance: put on the break of the day's low, in steps", "buy", manage=_in_steps,
       P=dict(maxn=1, near=.005, last="09:45", big=.6, adds=(.4, .8), ahead=.2, trail_=.1),
       notes="The trade of the first half hour. NIFTY opens just under a price where it has turned down before (yesterday's high, for example). One lot of the ATM put is bought when it falls below the low of its first "
             "3-minute candle; the stop is just above that candle's high. If NIFTY comes back up inside that candle a second and a third lot are added, and a last one when a strong red candle follows: then the "
             "stop moves to just above that candle's high. One strong green candle ends everything. At each new low of the day one lot is sold, the last one is trailed. A call is bought instead only when one strong green candle "
             "closes above the resistance, with a tight stop and a quick exit.",
       filled="Resistance is yesterday's high or a 15-minute turning high of the last four days, at most 0.5% above the open. Not said: the candle's length (3 minutes), the strike (ATM of this week) and the end of the "
              "opening trade (no entry after 9:45). Lots are added at 40% and 80% of the first candle's height, read off the premiums at which the trader added. Strong green: a body of 60% of the first candle's height; "
              "strong red: half of that and 60% of its own range. The last lot is sold 10% under its best price (249 and 225 in the video); a lot that was never joined by others is trailed like that once it is 20% "
              "ahead. The call's stop is under the breaking candle, 10 to 40 points, and 'as soon as there is a move' is taken as 1 x the risk. What is left goes at 15:15. The paid Trending OI tool only served to judge "
              "later trades and is left out, and so is the later pullback trade that needs it.")
def _(D, Q):
    hi, lo = P.first_range(D, 3); H = P.hist(D, 15, 4)
    if not hi > lo or H.off < 1: return []
    L = [x for x in [D.PH] + [p for _, p in P.last_swings(H, H.off - 1, 1, 60, 3)] if D.open < x <= D.open * (1 + Q["near"])]
    if not L: return []
    lv = min(L)
    for m in range(2, T(Q["last"])):
        c = float(D.C[m]); o = float(D.O[m - 2])
        if not np.isfinite(c): continue
        if (m + 1) % 3 == 0 and o <= lv < c and c - o >= Q["big"] * (hi - lo): return [I(D, 1, m, P.stop_by(D, 1, m, float(np.nanmin(D.L[m - 2:m + 1]))), rr=1.0, tag="strong break of the resistance")]
        if m > 2 and D.L[m] < lo: return [I(D, -1, m, max(hi + 1, c + 10), tag="day's low broken under a resistance")]
    return []


# ------------------------------------------------------------------------------------------------------ R2-312
@strat("R2-312", "9:30 call and put of Rs 150-170, bought at Rs 185, 30 points each way", "buy",
       P=dict(strike="sig", maxn=2, tx="15:25", prem=160.0, lv=185.0, pts=30.0, last="14:45", left=(2, 3)),
       notes="No chart is used, only the premium. At 9:30 the NIFTY call and the NIFTY put that cost about Rs 150 to 170 are chosen (this week's expiry). Each is bought when its price goes through 185. The stop is 30 "
             "rupees under the price paid, the target 30 rupees above it, and what is left at 3:25 pm is sold. Call and put are two separate trades, at most one of each a day. It trades only on the days with two or "
             "three sessions to go to the weekly expiry, about two days a week.",
       filled="The video back-tests another channel's rule and then changes it; the changed version is played. The plain rule trades every day and takes only the first of the two options; the tester takes both sides and "
              "leaves out Wednesday, Thursday and Friday: near the expiry an option of this price lies in the money and swings through a 30-point stop, and on Friday premiums were high. The expiry was on a Thursday "
              "then and is on a Tuesday now, so the rule goes by the sessions to the expiry: Monday and Tuesday then are Thursday and Friday now. A volatility (VIX) limit that the tester adds last is left out: its "
              "number is garbled in the captions. Of the premiums between 150 and 170 the nearest to 160 is used. The time is read as 9:30 (the captions write 9:38 and later 9:31). The last entry at 14:45 is ours.")
def _(D, Q):
    if D.dte not in Q["left"]: return []
    m = T("09:30") - 1; out = []
    for s in (1, -1):
        K = D.by_premium(s, m, Q["prem"], 0, hi=Q["lv"] - .05)
        if K is not None: out.append(buy_stop_intent(s, m, K, 0, Q["lv"], Q["last"], pstop_pts=Q["pts"], ptgt_pts=Q["pts"], overlap=True, tag=f"{'call' if s > 0 else 'put'} through 185"))
    return out
