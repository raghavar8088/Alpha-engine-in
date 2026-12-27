"""R1-076 (sideways range break with RSI), R1-078-1 (retest of the daily pivot) and R1-104 (1-minute breakout retest)."""
import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, pivots, NAN


# ------------------------------------------------------------------------------------------------------ R1-076
@strat("R1-076", "10-candle sideways range break with RSI 60/40 filter", "buy",
       P=dict(strike="p130", maxn=1, tf=5, n=10, max_w=0.15, rsi_n=14, lvl=60.0, rr_t=2.0, t_from="09:20", last="14:30"),
       notes="On 5-minute NIFTY candles: the last ten candles have moved sideways in a narrow range. A candle that closes above this range buys the call if the RSI (14) is above "
             "60; one that closes below it buys the put if the RSI is below 40. The option of this week priced nearest to 130 rupees is bought. The stop is the breakout candle's "
             "low (high for the put) on NIFTY, the target twice that risk. One trade a day, entries until 14:30, out at 15:15.",
       filled="How narrow the range must be is only shown on the chart: here at most 0.15% of NIFTY's price from top to bottom, about 37 points at 25,000. Whether the break needs "
              "a candle's close is not said: it does here. The range is always the ten candles before the breakout, all of the same day, so the first trade can come at 10:10; how "
              "often the price has turned at the two edges is not counted. The premium is given as 120 to 140 or 150 rupees: the option nearest to 130 is taken, of this week's "
              "expiry. One trade a day and the last entry time are ours.")
def _(D, Q):
    tf, n = Q["tf"], Q["n"]; B = D.bars(tf); rs = D.ind("rsi", tf, Q["rsi_n"]); t0, t1 = T(Q["t_from"]), T(Q["last"]); out = []
    for j in range(n, B.n):
        e = int(B.e[j])
        if e < t0: continue
        if e > t1: break
        if not (np.isfinite(B.c[j]) and np.isfinite(rs[j])): continue
        hs, ls = B.h[j - n: j], B.l[j - n: j]
        if not (np.isfinite(hs).all() and np.isfinite(ls).all()): continue
        hi, lo = float(hs.max()), float(ls.min())
        if hi - lo > Q["max_w"] / 100.0 * B.c[j - 1]: continue
        c = float(B.c[j])
        if c > hi and rs[j] > Q["lvl"] and B.l[j] < c:
            out.append(I(D, 1, e, float(B.l[j]), rr=Q["rr_t"]))
        elif c < lo and rs[j] < 100.0 - Q["lvl"] and B.h[j] > c:
            out.append(I(D, -1, e, float(B.h[j]), rr=Q["rr_t"]))
    return out


# ------------------------------------------------------------------------------------------------------ R1-078-1
@strat("R1-078-1", "Pivot retest in the direction of the open, targets R1/R2 or S1/S2", "buy",
       P=dict(maxn=1, tf=5, tol=0.0, buf=5.0, t_from="09:20", last="14:30"),
       notes="The daily pivot points come from yesterday's high, low and close. When NIFTY opens above the pivot, the first 5-minute candle that comes down to it and closes back "
             "above it buys the ATM call; when NIFTY opens below the pivot, the first candle that comes up to it and closes back below it buys the ATM put. The stop lies 5 NIFTY "
             "points beyond the pivot, or at the candle's low (high for the put) if that is farther. Half is sold at R1 and half at R2 (S1 and S2 for the put), whatever is left at "
             "15:15. Once a candle has closed on the other side of the pivot, there is no trade that day; one trade a day, entries until 14:30.",
       filled="The video names no option: the ATM option is bought, this week's expiry. What counts as a test of the pivot, and on which chart, is not said: a 5-minute candle that touches the line and "
              "closes back; the day's first candle is not used for it. The stop is only given for the buy, as below the pivot line: the 5 points are ours, and the put mirrors it. "
              "'R1, then R2 if R1 breaks' is played as half the position at each. When the candle already closes beyond R1 (S1), there is no trade. One trade a day and the hours "
              "are ours. Left out: the remark that a pivot above the one of the day before is bullish (a tip, not a condition), and the turns at the outer lines, which are "
              "only shown in examples without a stop.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); pv = pivots(D); P_ = pv["P"]; op = D.open
    if not (np.isfinite(P_) and np.isfinite(op)) or op == P_: return []
    s = 1 if op > P_ else -1
    t1_, t2_ = (pv["R1"], pv["R2"]) if s > 0 else (pv["S1"], pv["S2"])
    t0, t1 = T(Q["t_from"]), T(Q["last"])
    for j in range(B.n):
        e = int(B.e[j])
        if e > t1: break
        if not np.isfinite(B.c[j]): continue
        c = float(B.c[j])
        if s * (c - P_) <= 0: return []                                    # closed on the wrong side of the pivot: no test
        if e < t0: continue
        touched = B.l[j] <= P_ + Q["tol"] if s > 0 else B.h[j] >= P_ - Q["tol"]
        if not touched: continue
        if s * (c - t1_) >= 0: return []
        stop = min(float(B.l[j]), P_ - Q["buf"]) if s > 0 else max(float(B.h[j]), P_ + Q["buf"])
        return [I(D, s, e, stop, tgt=t1_, itgt2=float(t2_))]
    return []


# ------------------------------------------------------------------------------------------------------ R1-104
def _pin(o, h, l, c, s):
    r = h - l
    if not r > 0: return False
    bd = abs(c - o); up = h - max(o, c); dn = min(o, c) - l
    return (dn >= 2 * bd and up <= 0.25 * r) if s > 0 else (up >= 2 * bd and dn <= 0.25 * r)


@strat("R1-104", "1-minute breakout retest with pin bar or engulfing candle", "buy",
       P=dict(maxn=1, tf=1, k=3, tol=3.0, wait=30, sbuf=1.0, rr_t=None, hl_only=False, t_from="09:20", last="14:30"),
       notes="On 1-minute NIFTY candles. The resistance is the last high that three candles on each side have not passed, the support the last such low. When a candle has closed "
             "beyond one of them, the price must come back to within 3 points of it in the next 30 minutes and form a pin bar or an engulfing candle that closes on the side of the "
             "breakout: at that close the ATM call is bought after a break upwards, the ATM put after a break downwards. The stop lies 1 point beyond that candle's low (high for "
             "the put), the target is the next resistance above (support below) that is at least as far away as the stop. One trade a day, entries from 9:20 to 14:30, out at 15:15.",
       filled="The video names no option: the ATM option is bought, this week's expiry. The lesson is meant for all markets and shows only currency pairs. How a level is found is only shown: the point "
              "where a pullback began, or the edge of a sideways range; the last turning point of the day stands for both. Breakouts are taught in a trend and out of a range, so "
              "the trend is not judged. The next resistance (support) is the point where the pullback after the breakout began "
              "or, when that is nearer than the stop, the next level on the chart: yesterday's high, low and close, 15-minute turning points of the last days, round hundreds. A pin bar has a wick on the "
              "side of the level of at least twice its body and another wick of at most a quarter of the candle; an engulfing candle's body covers the body of the candle before, "
              "which has the other colour. A close more than 3 points back through the level ends the setup. These "
              "distances, the 30 minutes, one trade a day and the hours are ours.")
def _(D, Q):
    tf, k = Q["tf"], Q["k"]; B = D.bars(tf); O, H, L, C = B.o, B.h, B.l, B.c; t0, t1 = T(Q["t_from"]), T(Q["last"]); tol = Q["tol"]
    out = []; swh = []; swl = []; allh = []; alll = []                   # unbroken / all confirmed swing highs and lows (price, candle)
    act = {1: None, -1: None}                                              # active set-up per side: [level, break candle, extreme]
    pc = NAN                                                               # the last close before this candle
    for j in range(B.n):
        if not np.isfinite(C[j]): continue
        cprev, pc = pc, float(C[j])
        i = j - k                                                          # the swing at i is confirmed by the close of candle j
        if i >= k:
            wh, wl = H[i - k: j + 1], L[i - k: j + 1]
            if np.isfinite(wh).all():
                if H[i] >= wh.max(): swh.append((float(H[i]), i)); allh.append(float(H[i]))
                if L[i] <= wl.min(): swl.append((float(L[i]), i)); alll.append(float(L[i]))
        e = int(B.e[j])
        if e > t1: break
        for s in (1, -1):
            a = act[s]
            if a is not None:
                lv, jb, ext = a
                if s * (C[j] - lv) < -tol or j - jb > Q["wait"]:
                    act[s] = None
                else:
                    near = (L[j] <= lv + tol) if s > 0 else (H[j] >= lv - tol)
                    pin = _pin(O[j], H[j], L[j], C[j], s)
                    eng = (j - 1 > jb and np.isfinite(C[j - 1]) and s * (C[j - 1] - O[j - 1]) < 0 and s * (C[j] - O[j]) > 0
                           and s * (O[j] - C[j - 1]) <= 0 and s * (C[j] - O[j - 1]) > 0)
                    if eng: near = near or ((L[j - 1] <= lv + tol) if s > 0 else (H[j - 1] >= lv - tol))
                    if j > jb and near and (pin or eng) and s * (C[j] - lv) > 0 and t0 <= e:
                        stop = float(L[j] - Q["sbuf"]) if s > 0 else float(H[j] + Q["sbuf"])
                        if Q["rr_t"] is not None: out.append(I(D, s, e, stop, rr=Q["rr_t"]))
                        else:                                              # the next level at least as far away as the stop
                            far = max(s * (float(C[j]) - stop), 1.0); up = [x for x in [float(ext)] + P.sr(D, e) if s * (x - C[j]) >= far]
                            out.append(I(D, s, e, stop, tgt=min(up) if s > 0 else max(up)) if up else I(D, s, e, stop, rr=2.0))
                        act[s] = None
                    else:
                        act[s] = [lv, jb, max(ext, float(H[j])) if s > 0 else min(ext, float(L[j]))]
                continue
            sw = swh if s > 0 else swl
            if not sw: continue
            lv, ji = sw[-1]
            if Q["hl_only"]:
                oth = alll if s > 0 else allh
                if len(oth) < 2 or s * (oth[-1] - oth[-2]) <= 0: continue
            if s * (C[j] - lv) > 0 and np.isfinite(cprev) and s * (cprev - lv) <= 0:
                act[s] = [lv, j, float(H[j]) if s > 0 else float(L[j])]
                sw.pop()                                                   # the level is used up once broken
    return sorted(out, key=lambda x: x["m"])
