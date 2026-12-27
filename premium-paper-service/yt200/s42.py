"""R1-006 R1-009-1 R1-009-2: failed breaks of yesterday's high and low, and two puts of one live morning (the first candle's low, the 0.5 Fibonacci pullback)."""
import numpy as np
from yt200.kit import strat, T, I, NAN, hl, first_break


# ------------------------------------------------------------------------------------------------------ R1-006
@strat("R1-006", "Failed break of previous-day high/low, 3-minute reversal scalp", "buy",
       P=dict(maxn=3, tf=3, t_from="09:30", last="14:30", color=True, buf=5.0, rr_t=1.5),
       notes="3-minute NIFTY candles from 9:30 on, with yesterday's high and low. A red candle that goes above yesterday's high but closes back below it is marked, and the "
             "ATM put is bought as soon as NIFTY trades below that candle's low; if NIFTY passes its high first, the setup is off. The mirror at yesterday's low, a "
             "green candle that dips under it and closes back above, buys the ATM call above its high. The stop lies 5 NIFTY points beyond the marked candle's wick "
             "and the target is 1.5 times the risk. At most three trades a day until 14:30, out at 15:15.",
       filled="The video is shown mainly on Sensex, with a target of at least 1:2. For NIFTY the trader calls 1:2 hard and 1:1.5 better: 1:1.5 is used, so locking in at 1:2 "
              "and trailing from there fall away. They buy at or in the money, never out of the money: ATM. The expiry is not stated: this week's. They expect three or "
              "four chances a day: at most three trades. 'Not on trending days' comes without a way to tell such a day and is left out. If one minute passes both ends "
              "of the marked candle, the setup is dropped. The last entry (14:30) and the exit at 15:15 are ours.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); t0, t1 = T(Q["t_from"]), T(Q["last"]); out = []
    for j in range(B.n):
        if B.a[j] < t0 or B.e[j] >= t1 or not np.isfinite(B.c[j]): continue
        h, l, o, c = float(B.h[j]), float(B.l[j]), float(B.o[j]), float(B.c[j])
        for s, lv in ((-1, D.PH), (1, D.PL)):
            if not np.isfinite(lv): continue
            if s < 0: ok = h > lv and c < lv and (not Q["color"] or c < o)
            else: ok = l < lv and c > lv and (not Q["color"] or c > o)
            if not ok: continue
            trig, kill = (l, h) if s < 0 else (h, l)
            for m in range(int(B.e[j]) + 1, t1 + 1):
                hit = (D.L[m] < trig) if s < 0 else (D.H[m] > trig)
                gone = (D.H[m] > kill) if s < 0 else (D.L[m] < kill)
                if hit and not gone:
                    stop = kill + Q["buf"] if s < 0 else kill - Q["buf"]
                    out.append(I(D, s, m, stop, rr=Q["rr_t"], ref=trig, tag="failed break of yesterday's high" if s < 0 else "failed break of yesterday's low"))
                if hit or gone: break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-009-1
@strat("R1-009-1", "Put below the low of the first 5-minute candle, from 9:20", "buy",
       P=dict(side="put", maxn=1, ptgt=0.22, first=5, last="14:30"),
       notes="NIFTY's first 5-minute candle, 9:15 to 9:20, sets the level. From 9:20 the ATM put is bought as soon as NIFTY trades below that candle's low; a break upwards is not "
             "traded. The stop is the candle's high, and the option is sold at a gain of 22%. One trade a day until 14:30, out at 15:15.",
       filled="The video is a clip of one live morning and shows only the put side: no calls are bought. No stop is given: the other end of the first candle. The target was 155 to "
              "156 rupees on a put bought at about 127, which the trader calls 22%: 22% is used for every trade. From there they trail, without saying how far: here the "
              "trade ends at the target. The strike has no rule (theirs lay about 100 points in the money): ATM of this week. The last entry (14:30), one trade a day "
              "and the exit at 15:15 are ours.")
def _(D, Q):
    f = int(Q["first"]); hi, lo = hl(D, 0, f); out = []
    for s in (1, -1):
        r = first_break(D, hi, lo, f, Q["last"], mode="touch", side=s)
        if r:
            s_, m = r; ref, stop = (hi, lo) if s_ > 0 else (lo, hi)
            out.append(I(D, s_, m, stop, ref=ref, tag="above the first candle" if s_ > 0 else "below the first candle"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-009-2
@strat("R1-009-2", "Pull-back put entry at the 0.5 Fibonacci level after a breakdown", "buy",
       P=dict(strike="sig", expiry="near", side="put", maxn=1, ptgt=0.15, tf=5, fib=0.5, last="14:30"),
       notes="5-minute NIFTY candles. When a red candle closes below the day's low so far, the fall is measured from the day's high to the lowest price since. Once NIFTY has come "
             "back up to the 0.5 Fibonacci level of that fall, the first red candle that closes above the fall's lowest point buys the ATM put at its close; a new high "
             "of the day ends the setup. The stop is the put's own lowest price during that red candle, and the put is sold at a gain of 15%. Only puts, one trade a "
             "day, signals from 9:20 to 14:30, out at 15:15.",
       filled="The video is a clip of one live morning: the trader names the level, waits for a red candle and then gives the word. Here the first red candle is the entry. The "
              "targets were fixed prices of that day, 140 on a put bought at 120 to 122 and 451 on a Sensex put at about 400: a gain of 15% is used. An option candle "
              "on this desk is made of one recorded price a minute, so its low can differ a little from a chart's. How strong the breakdown candle must be is not said: "
              "any red close below the day's low counts. 'Start trailing' soon after the entry has no distance and is left out. The strike has no rule: ATM of this "
              "week. Only puts are shown, so no calls are bought. Hours and one trade a day are ours.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); t1 = T(Q["last"]); tst = T("09:20"); out = []
    for s in (-1, 1):
        if s < 0: H, L, O, C = B.h, B.l, B.o, B.c
        else: H, L, O, C = -B.l, -B.h, -B.o, -B.c                      # the mirror for calls: a 'red' candle here is a green one
        armed = used = touched = False; bot = top = NAN; rhi = -np.inf; rlo = np.inf
        for j in range(B.n):
            if not np.isfinite(C[j]): continue
            e = int(B.e[j])
            if e > t1: break
            red = C[j] < O[j]
            if armed and not used:
                lvl = bot + Q["fib"] * (top - bot)
                touched = touched or H[j] >= lvl
                if touched and red and H[j] <= top and C[j] > bot and e >= tst:
                    K = D.atm(e); o = D.opt(s, K, 0)
                    if o is not None:
                        lows = np.asarray(o["l"][int(B.a[j]): e + 1], float)
                        if np.isfinite(lows).any():
                            ps = float(np.nanmin(lows)); px = float(o["cf"][e])
                            if np.isfinite(px) and ps < px:
                                out.append({"s": s, "m": e, "K": int(K), "e": 0, "pstop": ps, "tag": "red candle after the pullback" if s < 0 else "green candle after the pullback"}); used = True
            if armed and H[j] > top: armed = False                     # a new day high (low for calls): the fall is over
            if j >= 1 and red and C[j] < rlo:                           # breakdown: a red candle closes below the day's low so far
                armed, used, touched = True, False, False; bot = float(L[j]); top = float(max(rhi, H[j]))
            elif armed and L[j] < bot:                                  # a lower bottom: a new pull-back is awaited
                bot = float(L[j]); used = touched = False
            rhi = max(rhi, float(H[j])); rlo = min(rlo, float(L[j]))
    return sorted(out, key=lambda x: x["m"])
