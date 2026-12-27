"""Coder 7: R1-187 (levels on an in-the-money call and put), R1-211-1 .. -3 (three 1-minute scalps of one lesson), R1-233 and R1-267 (opening range)."""
import math

import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I, opt_intent, first_break, touch_after, pivots, vwap_arr


# ------------------------------------------------------------------------------------------------------ R1-187
def _pair(D):
    """from yesterday's closes of this week's options: (the call's strike, the put's strike, call minus put at the middle strike, the distance)"""
    Y = D.prev(1); e = None if Y is None else 0 if Y.near == D.near else 1 if Y.next == D.near else None
    if e is None: return None
    a, L = D.atm(0, D.PC), []
    for K in range(a - 200, a + 201, 50):
        c, p = P.prem(Y, 1, K, 374, e), P.prem(Y, -1, K, 374, e)
        if c == c and p == p: L.append((abs(c - p), K, c, p))
    if not L or min(L)[0] >= 25: return None
    _, K, c, p = min(L); d = max(int(math.floor((c + p) / 100 + .5)) * 50, 50); return K - d, K + d, c - p, d


@strat("R1-187", "ITM call-put pair levels around the synthetic future close", "buy",
       P=dict(strike="sig", maxn=2, t0="09:19", t1="14:45", least=5.0, most=20.0, rr_t=2.0),
       notes="From yesterday's closes: at the strike where this week's call and put cost nearly the same, the difference of the two gives the synthetic future "
             "(24,050 with 156 and 153: 24,053). One such premium, rounded to 50 points, away from it lie an in-the-money call (23,900) and put (24,200). On its own "
             "5-minute premium chart each has two lines: its value at the synthetic future (153 and 147) and the width of the pair (300). An option is bought when a "
             "candle reaches its lower line and closes back above it (green, or with a long lower wick), or when a candle of the other one was at 300 and closes "
             "red under it, since the first one then comes into the money. Small stop under the line, target yesterday's close of the option.",
       filled="The trader names the turn at a line and the break of a line as the two trades, without an exact order rule: the two candle rules are ours. The stop is only "
              "called small: 1 point under the line or the candle's low, 5 to 20 points of premium. The target is left to everyone's own risk-reward: here it is the line "
              "at which the move on the chart ended, yesterday's close of that option (240), or twice the risk when that line is nearer than the risk. Two trades a "
              "day, entries from 9:20 to 14:45 and out at 15:15 are ours. A quiet zone of the day (24,080 to 24,165) is left out: how it is found is not said.")
def _(D, Q):
    pr = _pair(D)
    if pr is None: return []
    Kc, Kp, x, d = pr; K = {1: Kc, -1: Kp}; line = {1: d + x, -1: d - x}; top = 2.0 * d; H = {s: P.opt_chart(D, s, K[s], 0, 5) for s in (1, -1)}; out = []
    if H[1] is None or H[-1] is None: return []
    for s in (1, -1):
        A, B, lv = H[s], H[-s], line[s]; old = A.c[:A.off]; old = old[np.isfinite(old)]; goal = float(old[-1]) if len(old) else np.nan
        for i in A.today("09:19", "14:45"):
            j = B.off + i - A.off; turn = P.rejection(A, i, lv, 1); lost = np.isfinite(B.c[j]) and B.h[j] >= top > B.c[j] and B.c[j] < B.o[j]
            if not (turn or lost): continue
            m, c = int(A.m[i]), float(A.c[i]); under = min(lv, float(A.l[i])) if turn else lv if lv < c else float(A.l[i])
            r = min(max(c - under + 1, Q["least"]), Q["most"], .6 * c); tgt = goal if goal - c >= r else c + Q["rr_t"] * r
            out.append(opt_intent(s, m, K[s], 0, stop=c - r, tgt=tgt, tag=f"turn at its line {lv:.0f}" if turn else f"the other option lost {top:.0f}"))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R1-211: what the three scalps share
def _hours(m): return T("09:25") <= m < T("10:30") or T("13:30") <= m < T("15:00")


def _trends(D, m): return P.trend(D, m, 15), P.trend(D, m, 5)


def _stuck(D, Q, pos, m):
    """three candles after the buy NIFTY stands no better than at the entry: out at about cost"""
    return "no movement in three minutes" if m == pos.m0 + 3 and pos.s * (D.Cf[m] - pos.ref) <= 0 else None


def _end(D, it):
    """how a scalp ends, followed on NIFTY's minutes with the exits the book plays: (minute, "stop" | "cost" | "target" | "stuck"); None while it is open"""
    s, a, ref, st, tg = (it[k] for k in ("s", "m", "ref", "istop", "itgt")); lv = st; H, L = D.H, D.L; o = D.opt(s, D.atm(a), 0)
    for q in range(a + 1, T("15:15")):
        if not np.isfinite(D.C[q]): continue
        if (L[q] <= lv if s > 0 else H[q] >= lv): return q, "stop" if lv == st else "cost"
        if (H[q] >= tg if s > 0 else L[q] <= tg) or (o is not None and o["cf"][q] - o["cf"][a] >= it["ptgt_pts"]): return q, "target"
        if q == a + 3 and s * (D.C[q] - ref) <= 0: return q, "stuck"
        if s * ((H[q] if s > 0 else L[q]) - ref) >= abs(ref - st): lv = ref
    return None


def _day(D, cand, most=3, rest=20):
    """the trader's rules for the day: one trade at a time, at most three, 20 minutes' break after a stop, over after two stops in a row"""
    out, free, row = [], -1, 0
    for it in sorted(cand, key=lambda z: z["m"]):
        c, s = float(D.Cf[it["m"]]), it["s"]
        if it["m"] <= free or s * (c - it["istop"]) < 2 or s * (it["itgt"] - c) < 1: continue
        out.append(it); e = _end(D, it)
        if e is None or len(out) == most: break
        row = row + 1 if e[1] == "stop" else 0; free = e[0] + (rest if e[1] == "stop" else 0)
        if row == 2: break
    return out


SCALP = dict(maxn=3, t0="09:25", t1="15:00", rr_t=2.0, spike=15.0)
EXITS = ("Target 1:2 or 15 points of premium, whichever comes first; the stop goes to cost after 1:1, and the trade is closed if NIFTY stands no better than the entry after "
         "three candles. At most three trades a day, a 20-minute break after a stop, and the day ends after two stops in a row.")
OURS = ("Of 1:1.5 and 1:2 the second is used, of the 7 to 15 points of premium the upper end. The strike is not named: ATM of this week. Watching the first 5 to 10 "
        "minutes is ten minutes here. Between 10:30 and 1:30 nothing is traded: only the two busy spells count (the lesson's daily routine runs to 11:00). Left out: the rules on capital (each trade is one lot) and "
        "the look at foreign markets before the open.")


@strat("R1-211-1", "1-minute 9/20 EMA pullback scalp with VWAP trend side", "buy", P=dict(SCALP, tol=.0001, wait=3, least=5.0), manage=_stuck,
       notes="From 9:25 to 10:30 and 1:30 to 3:00 pm, with the trend up on 15 and 5 minutes and NIFTY above the day's average price: on 1-minute candles the price comes back to the "
             "9 or 20 EMA, and a green candle, or one with a long lower wick, touches the line and closes above it. When its high is passed, the ATM call is bought, stop at its low. The mirror buys the put. " + EXITS,
       filled="How the trend is judged is not said: the last candle closed above a rising 20 EMA, on both charts. NIFTY has no volume, so VWAP is the plain average of the day's "
              "prices. The candle's high must be passed within three minutes; a stop nearer than 5 NIFTY points is set at 5. " + OURS)
def _(D, Q):
    H = P.hist(D, 1); lines = H.ind("ema", 9), H.ind("ema", 20); vw = vwap_arr(D); cand = []
    for i in H.today("09:25", "14:59"):
        m = int(H.m[i]); s = 1 if H.c[i] > vw[m] else -1
        if not _hours(m) or not any(s * (H.c[i - 1] - e[i - 1]) > 0 and P.rejection(H, i, e[i], s, Q["tol"] * H.c[i]) for e in lines) or _trends(D, m) != (s, s): continue
        trig, far = (float(H.h[i]), float(H.l[i])) if s > 0 else (float(H.l[i]), float(H.h[i])); q = touch_after(D, trig, s, m, m + Q["wait"])
        if q is None or not _hours(q): continue
        gone = touch_after(D, far, -s, m, q)
        if gone is not None and gone < q: continue
        st = trig - s * max(abs(trig - far), Q["least"]); cand.append(I(D, s, q, st, rr=Q["rr_t"], ref=trig, ibe=1.0, ptgt_pts=Q["spike"], tag="pullback to the EMA"))
    return _day(D, cand)


@strat("R1-211-2", "1-minute box breakout scalp on high volume", "buy", P=dict(SCALP, n=15, tight=3.0, vol=1.5), manage=_stuck,
       notes="From 9:25 to 10:30 and 1:30 to 3:00 pm: NIFTY has moved sideways in a tight box for 15 minutes. When a 1-minute candle closes outside the box on high volume, "
             "the ATM call (above) or put (below) is bought at once, if the trend on 15 and 5 minutes and the day's average price are on that side. Stop beyond the breakout candle. " + EXITS,
       filled="No stop is given: the other end of the breakout candle, 10 to 40 NIFTY points. Tight and high volume have no numbers in the video: a box no wider than three "
              "average 1-minute candles, and 1.5 times the average volume of the box. NIFTY has no volume: the contracts traded in this week's options near the money "
              "stand in, and VWAP is the plain average of the day's prices. Trend: the last candle closed beyond a 20 EMA that points the same way. " + OURS)
def _(D, Q):
    H = P.hist(D, 1); v = P.volume(D); vw = vwap_arr(D); n = Q["n"]; cand = []
    for i in H.today("09:25", "14:59"):
        m = int(H.m[i])
        if not _hours(m) or i - n < H.off: continue
        b = P.box(H, i, n, Q["tight"])
        s = 0 if b is None else 1 if H.c[i] > b[0] else -1 if H.c[i] < b[1] else 0
        if not s or not v[m] >= Q["vol"] * v[m - n:m].mean() or s * (H.c[i] - vw[m]) <= 0 or _trends(D, m) != (s, s): continue
        cand.append(I(D, s, m, P.stop_by(D, s, m, float(H.l[i] if s > 0 else H.h[i])), rr=Q["rr_t"], ibe=1.0, ptgt_pts=Q["spike"], tag="box broken on volume"))
    return _day(D, cand)


@strat("R1-211-3", "Fake breakout reversal scalp at major support or resistance", "buy", P=dict(SCALP), manage=_stuck,
       notes="From 9:25 to 10:30 and 1:30 to 3:00 pm: a 1-minute NIFTY candle closes through a major support or resistance and the very next one closes back inside. The break has "
             "failed, so the trade goes the other way at that close: the ATM call after a failed break down, the put after a failed break up. Stop beyond the extreme of the "
             "failed break. " + EXITS,
       filled="No stop is given: 1 point beyond the failed break, 10 to 40 NIFTY points. The levels are those the trader marks: yesterday's high, low and close, the open and first 15 "
              "minutes, the daily pivot points and the turning points of the 15-minute chart. The lesson also wants every trade with the 15- and 5-minute trend and on the right "
              "side of VWAP, which a turn at a broken level can hardly be: here it is left out only when both trends stand against it, and VWAP is not asked. " + OURS)
def _(D, Q):
    H = P.hist(D, 1); pv = pivots(D); piv = [pv[k] for k in ("P", "R1", "R2", "R3", "S1", "S2", "S3")]; cand = []; levels = {}
    for i in H.today("09:25", "14:59"):
        m = int(H.m[i])
        if not _hours(m) or i - 2 < H.off: continue
        a, b, c = H.c[i - 2], H.c[i - 1], H.c[i]
        if not (c - b) * (b - a) < 0: continue
        k = (m - 1) // 15                                                     # the levels change only when a 15-minute candle is finished
        if k not in levels: levels[k] = P.sr(D, k * 15 - 1, rounds=False) + piv
        s = 1 if c > b else -1; lv = [x for x in levels[k] if s * (a - x) >= 0 > s * (b - x) and s * (c - x) > 0]
        if not lv or _trends(D, m) == (-s, -s): continue
        far = float(min(H.l[i - 1], H.l[i]) if s > 0 else max(H.h[i - 1], H.h[i]))
        cand.append(I(D, s, m, P.stop_by(D, s, m, far), rr=Q["rr_t"], ibe=1.0, ptgt_pts=Q["spike"], tag=f"failed break of {lv[0]:.0f}"))
    return _day(D, cand)


# ------------------------------------------------------------------------------------------------------ the opening range
@strat("R1-233", "Opening range break, stop run and CISD entry, 2R", "buy", P=dict(days="no_exp", maxn=2, t0="09:30", t1="14:45", rr_t=2.0, least=5.0),
       notes="The high and low of 9:15 to 9:30 are marked. The first 1-minute close beyond one side sets the day's direction, but nothing is bought yet: above the range NIFTY must "
             "first dip under a short-term low that itself lies above the range (a stop run), and then close above the run of red candles that made the dip. At that close the ATM "
             "call is bought, stop at the low of the dip, target 1:2; below the range the mirror buys the put. Once two candles have closed back inside the range the day is "
             "dropped; most breaks end that way, so trades are few, and expiry days are skipped. After a stop there is one more try by the same rule, after a target none.",
       filled="The video names no option: the ATM option of this week is bought. A short-term low is a 1-minute candle whose low is under those of its two neighbours; the red candles "
              "are beaten by a close above the open of the first of them. The trader first says one return into the range ends the day, later that it takes two closes inside: "
              "two, counted from the break on. The dip's candle must close outside the range, its wick may not, as shown. No last hour is given, only that earlier is "
              "better: entries until 14:45, out at 15:15. A stop nearer than 5 NIFTY points is set at 5. The trader also looks at Bank Nifty and Midcap Nifty: only NIFTY is traded.")
def _(D, Q):
    hi, lo = P.first_range(D, 15); b = first_break(D, hi, lo, "09:30", "14:45")
    if b is None: return []
    s, m0 = b; edge = s * (hi if s > 0 else lo); o, c, l = s * D.O, s * D.C, s * (D.L if s > 0 else D.H); out = []       # turned over for a break down, so that the range is always below
    lows, dip, inside = [], None, 0
    for m in range(m0, T("14:45") + 1):
        if not np.isfinite(c[m]): continue
        if c[m] <= edge:
            inside += 1; dip = None
            if inside == 2: break
        if any(l[m] < x for x in lows):
            lows = [x for x in lows if not l[m] < x]
            if dip is None and c[m] > edge: dip = m
        if dip is not None:
            if l[m] < l[dip]: dip = m
            j = dip
            while j > 0 and not c[j] < o[j]: j -= 1                           # the last red candle down to the low, then the first of its run
            a = j
            while a > 0 and c[a - 1] < o[a - 1]: a -= 1
            if c[m] > o[a:j + 1].max():
                r = max(float(c[m] - l[dip]), Q["least"]); out.append(I(D, s, m, D.C[m] - s * r, rr=Q["rr_t"], end_on_tgt=True, tag="stop run and turn outside the range")); dip = None
        if m - 1 > m0 and edge < l[m - 1] < l[m - 2] and l[m - 1] <= l[m]: lows.append(float(l[m - 1]))
    return out


@strat("R1-267", "First 15-minute candle close breakout, stop at other side", "buy", P=dict(maxn=2, t0="09:30", t1="14:45", rr_t=2.0, fast=1.5, vix=20.0),
       notes="The high and low of the first 15-minute candle (9:15 to 9:30) are marked. When a later 15-minute candle closes above the high, the ATM call is bought at that close; "
             "below the low, the ATM put. After a fast breakout the trade waits until a candle comes back to the line and closes away from it again (breakout and retest). The stop is the "
             "other end of the first candle, the target twice that risk. No trade while India VIX is above 20.",
       filled="The video names no option: the ATM option of this week is bought. Of its three charts the trader's own, 15 minutes, is used (5 minutes is called aggressive, one hour slow), and "
              "of 1:2 and 1:3 the first. The retest is called the better entry after a fast breakout, without saying what is fast: a full candle of at least 1.5 times the average is ours. "
              "A VIX of 20 to 22 is only a warning in the video; here it is a rule. One trade each way at most, entries until 14:45 and out at 15:15 are ours as well.")
def _(D, Q):
    H = P.hist(D, 15); day = H.today("09:30", "14:45"); out = []
    if not np.isfinite(H.c[H.off]): return []
    hi, lo = float(H.h[H.off]), float(H.l[H.off])
    for s, lv, far in ((1, hi, lo), (-1, lo, hi)):
        idx, i = day, None
        while idx:
            b = P.break_at(H, lv, s, idx)
            if b is None: break
            fast = P.strong(H, b, .6, Q["fast"]) == s; i = P.retest_at(H, lv, s, b) if fast else b
            if i is not None: break
            idx = [k for k in idx if k > b]                                   # that breakout failed: the next close beyond the line counts
        if i is None or i not in day: continue
        m = int(H.m[i])
        if D.vix[m] > Q["vix"]: continue
        out.append(I(D, s, m, far, rr=Q["rr_t"], tag="breakout and retest" if fast else "15-minute close beyond the first candle"))
    return sorted(out, key=lambda z: z["m"])
