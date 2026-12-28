"""Coder 110: R2-341 (50% line of a liquidity box), R2-342 (gap faded after an early doji, back to the CPR), R2-343-1, -2 (Camarilla pivots: turn at S3 / R3, break of
S4 / R4), R2-344 (UT Bot signals on the right side of the 200 EMA)."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I, pivots, touch_after


# ------------------------------------------------------------------------------------------------------ R2-341
def _boxes(H, n, k):
    """sideways boxes on these candles: n candles in a row of one session that together are no taller than k x the average candle of the 75 before them ->
    [(low, high, index of the candle it is known at)]. The next box can only start once a candle has closed outside the last one"""
    key = ("boxes", n, k)
    if key not in H._c:
        h, l, c, N = H.h, H.l, H.c, len(H.c); ok = np.isfinite(c); win = np.lib.stride_tricks.sliding_window_view; x = np.arange(N - n + 1); q = np.maximum(x - 75, 0)
        with np.errstate(invalid="ignore"):
            a, b = np.concatenate([[0.0], np.cumsum(np.where(ok, h - l, 0.0))]), np.concatenate([[0], np.cumsum(ok)]); num = b[x] - b[q]
            avg = np.where(num >= 15, (a[x] - a[q]) / np.maximum(num, 1), np.nan); hi, lo = win(h, n).max(1), win(l, n).min(1)
            tight = np.flatnonzero((hi - lo <= k * avg) & (H.day[x] == H.day[x + n - 1]))
        out, z = [], 0
        for j in tight:
            if j < z: continue
            z = j + n; out.append((float(lo[j]), float(hi[j]), int(z - 1)))
            while z < N and ok[z] and H.day[z] == H.day[j] and lo[j] <= c[z] <= hi[j]: z += 1
        H._c[key] = out
    return H._c[key]


@strat("R2-341", "50% line of a liquidity box: close beyond it, small stop, far target", "buy",
       P=dict(maxn=3, t0="09:19", t1="14:45", n=12, k=2.0, near=12.0, least=7.0, most=14.0, far=3.0, rr_t=5.0),
       notes="A liquidity box is an hour in which NIFTY went sideways; its middle, the 50% line, is drawn on to the right, for the last box of the days before and for every box that has formed today. When a "
             "5-minute candle reaches such a line and closes above it, green or with a long lower wick and at most 12 points away, the ATM call of this week is bought, whether NIFTY has just crossed the line or only "
             "dipped below it and come back; the mirror, a close below the line, buys the ATM put. The stop is very small, just beyond the line and the candle that turned there, 7 to 14 NIFTY points away. The target is "
             "the 50% line of the next box that is at least three times that far away, and the stop follows once the trade is well ahead. At most three trades a day.",
       filled="The boxes are drawn by the trader's own indicator, which is not explained. The closest open thing stands in: twelve 5-minute candles in a row that together are no taller than twice the average "
              "candle of the 75 before them, which gives one or two boxes on most days, as on the day shown. The 5-minute chart is ours. The stops shown are 7, 12 and 14 points: 7 and 14 are the limits here, and 12 points from "
              "the line is as far as such a stop can still lie beyond it; after a candle that closes farther away, one waits until NIFTY comes back to the line. In the video one sell is made the moment the price is back at "
              "the line, but the closing words say that a touch is no signal and the candle has to confirm: a close is waited for in every case. 'The next liquidity zone' is the target the trader names for the sell; at least "
              "three times the risk comes from the channel's own '1:3 to 1:5', and without such a line five times the risk is used, as in the title. How to trail is not said: once NIFTY is twice the risk ahead, the stop "
              "follows at that distance, so it starts at the entry price. The video names no option, only that the premium's chart is never looked at: the ATM option is bought. Three trades a day, as many as shown; the "
              "hours (first candle to 14:45, out at 15:15) are ours.")
def _(D, Q):
    H = P.hist(D, 5); B = _boxes(H, Q["n"], Q["k"]); a = H.off; live = ([b for b in B if b[2] < a][-1:] + [b for b in B if b[2] >= a])[::-1]; out = []
    for i in H.today("09:19", "14:45"):
        for lo, hi, q in live:
            ln = (lo + hi) / 2; c = float(H.c[i]); s = 1 if c > ln else -1
            if q >= i or abs(c - ln) > Q["near"] or not P.rejection(H, i, ln, s): continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, min(ln, H.l[i]) if s > 0 else max(ln, H.h[i]), Q["least"], Q["most"]); r = abs(D.Cf[m] - st)
            goal = [s * ((x + y) / 2 - D.Cf[m]) for x, y, z in B if z < i]; goal = [x for x in goal if x >= Q["far"] * r]; new = s * (H.c[i - 1] - ln) <= 0
            out.append(I(D, s, m, st, pts=min(goal) if goal else Q["rr_t"] * r, itrail=(2 * r, 2 * r), tag=f"{'closed across' if new else 'back at'} the 50% line")); break
    return out


# ------------------------------------------------------------------------------------------------------ R2-342
@strat("R2-342", "Gap faded after an early doji, back to the CPR, entry in the first 20 minutes", "buy",
       P=dict(maxn=1, most=90.0, body=.25, last="09:34", room=10.0),
       notes="Whoever carried options overnight books the profit of a gap in the first minutes, and NIFTY is drawn back to the CPR, the central pivot range worked out from yesterday's prices. After a gap up of at most 90 "
             "points the first or the second 5-minute candle, or the first 15-minute one, must be a doji: the ATM put of this week is bought as soon as NIFTY trades below its low, and below the pivot R1 too if the day opened "
             "above it. The stop is the high of the candle that breaks down, or the doji's high while that candle is still small; half is sold at yesterday's high if that is on the way, the rest at the upper line of the CPR. "
             "A gap down is the mirror and buys the ATM call (the doji's high, S1, yesterday's low, the lower line of the CPR). No entry after 9:35 and none on a day that opens beyond R2 or S2: it is a rare trade, about one a month.",
       filled="How small a doji's body is, is not said: at most a quarter of the candle. A gap counts from 0.15%, about 40 points; the video's own example is 70 to 80, and above '80 to 90' it is not traded: 90 is the limit. The level "
              "itself is the signal, since the trader enters as soon as a candle breaks it; no close is waited for. A candle counts as small while its height is below the average of the 14 before. Of the CPR's three lines the first one on "
              "the way is the target. The video sells 60 to 65% at the first target: half is sold here. For a gap down only the CPR is named as the target; yesterday's low is added as the mirror. A level less than 10 points away "
              "counts as reached: such a first target is left out, as the trader does when yesterday's high lies at the entry, and without 10 points to the CPR there is no trade. If neither stop nor target comes, the option is "
              "sold at 15:15; the trader expects the end within 5 to 15 minutes. The video names no option: the ATM option is bought. Left out: that several days of rising CPRs before the gap make the best case, which is a "
              "preference, and the limits given for shares and Bank Nifty.")
def _(D, Q):
    k = P.gap_kind(D); v = pivots(D); s = -k
    if not k or abs(D.open - D.PC) > Q["most"] or not v["S2"] <= D.open <= v["R2"]: return []
    H, F = P.hist(D, 5), P.hist(D, 15); a = H.off; far = v["TC"] if s < 0 else v["BC"]; first = D.PH if s < 0 else D.PL; marks = []
    lock = v["R1"] if s < 0 and D.open > v["R1"] else v["S1"] if s > 0 and D.open < v["S1"] else None                  # the pivot that has to break as well
    for C, i, m0 in ((F, F.off, 15), (H, a + 1, 10), (H, a, 5)):                                                            # the latest doji first
        if P.doji(C, i, Q["body"]):
            lv, end = (C.l[i], C.h[i]) if s < 0 else (C.h[i], C.l[i]); marks.append((float(lv) if lock is None else min(lv, lock) if s < 0 else max(lv, lock), float(end), m0))
    for m in range(5, min(T(Q["last"]), D.upto) + 1):
        for lv, end, m0 in marks:
            if m < m0 or not ((D.L[m] < lv) if s < 0 else (D.H[m] > lv)): continue
            j = m // 5; hi, lo = float(np.nanmax(D.H[5 * j:m + 1])), float(np.nanmin(D.L[5 * j:m + 1])); c = float(D.Cf[m]); own = hi if s < 0 else lo
            if hi - lo < H.atr(a + j - 1): own = max(own, end) if s < 0 else min(own, end)                                # still a small candle: the doji's end
            if s * (far - c) < Q["room"]: return []
            st = P.stop_by(D, s, m, own, most=300); tag = f"doji broken after a gap {'up' if s < 0 else 'down'}"
            if s * (first - c) >= Q["room"] and s * (far - first) > 0: return [I(D, s, m, st, tgt=first, itgt2=float(far), tag=tag)]
            return [I(D, s, m, st, tgt=far, tag=tag)]
    return []


# ------------------------------------------------------------------------------------------------------ R2-343-1 and R2-343-2
POOR = ("The captions of this video are very poor. What can be read: Camarilla pivots at their default settings on a 5-minute chart, one plan for a price between S3 and R3, another for a price between the third and the fourth "
        "level, and always the same entry, a candle that closes beyond the level and the next one that breaks it. ")


@strat("R2-343-1", "Camarilla S3 or R3 reversal, entry when the next candle breaks", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", room=10.0),
       notes="5-minute NIFTY with the Camarilla pivots worked out from yesterday's high, low and close. NIFTY goes below S3 and a candle turns there and closes back above it: when the next candle breaks that candle's high, the "
             "ATM call of this week is bought, with R1 as the target. The mirror: a candle that falls back below R3 and the next one that breaks its low buy the ATM put, target S1. The stop is just beyond the candle that "
             "turned, 10 to 40 NIFTY points away; the option is also sold when a candle closes beyond the level again and the next one goes on that way. Once the trade is ahead by the size of the stop, the stop follows at "
             "that distance. At most two trades a day.",
       filled=POOR + "The stop cannot be read for certain: the words fit 'a candle closes below the level and the next one breaks its low', which is played, and because the loss would be open until then, the usual stop "
              "beyond the signal candle is added. R1 is readable as the target of the call, a further one is not; S1 for the put is the mirror. Trailing is mentioned without a number: it starts at one risk and stays one risk "
              "behind. A trade with less than 10 points to its target is left out. While NIFTY is beyond S4 or R4 there is no trade, which this entry always respects, since it needs a close back inside. The video names no "
              "option: the ATM option is bought. Two trades a day and the hours (9:20 to 14:45, out at 15:15) are ours.")
def _(D, Q):
    v = pivots(D, "camarilla"); H = P.hist(D, 5); out = []; ex = {}
    for s, lv in ((1, v["S3"]), (-1, v["R3"])):
        g = np.zeros(375, bool)
        for i in H.today("09:15", "15:09"):                                   # closed back beyond the level, and the next candle breaks that candle
            if s * (H.c[i] - lv) < 0:
                q = touch_after(D, float(H.l[i] if s > 0 else H.h[i]), -s, int(H.m[i]), int(H.m[i]) + 5)
                if q is not None: g[q] = True
        ex[s] = g
    for i in H.today("09:19", "14:44"):
        for s, lv, goal in ((1, v["S3"], v["R1"]), (-1, v["R3"], v["S1"])):
            if not P.rejection(H, i, lv, s): continue
            edge, end = (float(H.h[i]), float(H.l[i])) if s > 0 else (float(H.l[i]), float(H.h[i])); m = touch_after(D, edge, s, int(H.m[i]), int(H.m[i]) + 5)
            if m is None or m > T("14:45") or s * (goal - D.Cf[m]) < Q["room"]: continue
            st = P.stop_by(D, s, m, end); r = abs(D.Cf[m] - st); out.append(I(D, s, m, st, tgt=goal, itrail=(r, r), sig=ex[s], tag=f"turn at {'S3' if s > 0 else 'R3'}"))
    return sorted(out, key=lambda x: x["m"])


@strat("R2-343-2", "Camarilla S4 or R4 break from between the third and fourth level", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="5-minute NIFTY with the Camarilla pivots worked out from yesterday's high, low and close. NIFTY stands between R3 and R4 and a candle closes above R4: when the next candle breaks that candle's high, the ATM call of this "
             "week is bought. Between S3 and S4 it is the mirror: a candle closes below S4 and the next one breaks its low, which buys the ATM put. The stop is just beyond the candle that broke the level, 10 to 40 NIFTY "
             "points away, and the target is twice the risk; once the trade is ahead by the size of the stop, the stop follows at that distance. At most two trades a day.",
       filled=POOR + "Stop and target cannot be read: the stop beyond the breaking candle and the 1:2 target are the usual ones. That the put, too, waits for the next candle is the mirror of the trader's other entries. "
              "Whether the day has to open between the two levels or may get there later is not clear: both count. If NIFTY turns back through the third level instead, that is the trader's other trade and is not taken here. "
              "Trailing is mentioned without a number: it starts at one risk and stays one risk behind. The video names no option: the ATM option is bought. Two trades a day and the hours (9:20 to 14:45, out at 15:15) are ours.")
def _(D, Q):
    v = pivots(D, "camarilla"); H = P.hist(D, 5); out = []
    for i in H.today("09:19", "14:44"):
        was = float(D.open if i == H.off else H.c[i - 1])                      # where NIFTY stood before this candle
        for s, near, lv in ((1, v["R3"], v["R4"]), (-1, v["S3"], v["S4"])):
            if not (s * (was - near) >= 0 and s * (was - lv) <= 0 and s * (H.c[i] - lv) > 0): continue
            edge, end = (float(H.h[i]), float(H.l[i])) if s > 0 else (float(H.l[i]), float(H.h[i])); m = touch_after(D, edge, s, int(H.m[i]), int(H.m[i]) + 5)
            if m is None or m > T("14:45"): continue
            st = P.stop_by(D, s, m, end); r = abs(D.Cf[m] - st); out.append(I(D, s, m, st, rr=Q["rr_t"], itrail=(r, r), tag=f"{'R4' if s > 0 else 'S4'} broken"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-344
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


@strat("R2-344", "UT Bot signals on the right side of the 200 EMA, 5-minute", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", key=2.0, atr=10, n=200, rr_t=2.0),
       notes="5-minute NIFTY with two open indicators: UT Bot Alerts with its sensitivity at 2 for the signals and the 200 EMA for the side. UT Bot's stop line follows the price at twice the average range, and a candle that closes "
             "beyond it is a buy or a sell signal. A buy signal above the 200 EMA buys the ATM call of this week, a sell signal below it buys the ATM put; signals on the wrong side of the average are left out as "
             "false ones. The stop is just beyond the signal candle, 10 to 40 NIFTY points away, and the target is twice the risk. At most three trades a day.",
       filled="No stop and no exit are given; the trader only counts the points some past signals made (33, 56, 40 and about 145). The stop beyond the signal candle and the 1:2 target are the usual ones. A UT Bot signal the other way does "
              "not end a trade, since on the wrong side of the average the trader calls it false. The second UT Bot setting is changed on the screen without a word: the indicator's own default of 10 candles is used. The video names no option: the "
              "ATM option is bought. Three trades a day, as for a scalp, and the hours (9:20 to 14:45, out at 15:15) are ours. A third indicator is only suggested, not named.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", Q["n"]); ut = _ut_side(H.c, H.ind("atr", Q["atr"]), Q["key"]); out = []
    for i in H.today("09:20", "14:45"):
        s = int(ut[i])
        if not s or s == ut[i - 1] or not s * (H.c[i] - e[i]) > 0: continue
        m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], tag=f"UT Bot {'buy above' if s > 0 else 'sell below'} the 200 EMA"))
    return out
