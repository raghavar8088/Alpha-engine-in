"""Coder 109 (batch R2-B66): R2-337-1 and -2 (the 20 EMA alone on 5 minutes: its side after the first 15 minutes, the pullback to it in a trend), R2-338 (15-minute inside
candle broken in the mother candle's direction), R2-339 (the turn between 1:30 and 2:00 pm), R2-340 (double confirmation candle on high volume)."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I, sig_from


# ------------------------------------------------------------------------------------------------------ R2-337: the 20 EMA alone
def _decisive(H, e, k):
    """for each of today's candles +1 / -1 when it closes decisively above / below the line e, else 0: in its own colour and without a wick beyond its close that is longer
    than k x its body (such a wick shows the other side stepping in)"""
    a = H.off; o, h, l, c, z = H.o[a:], H.h[a:], H.l[a:], H.c[a:], e[a:]; b = k * np.abs(c - o)
    with np.errstate(invalid="ignore"): return ((c > z) & (c > o) & (h - c <= b)).astype(int) - ((c < z) & (c < o) & (c - l <= b)).astype(int)


@strat("R2-337-1", "20 EMA side after the first 15 minutes, out on a decisive close across it", "buy",
       P=dict(maxn=2, t0="09:29", t1="14:45", n=20, wick=1.0),
       notes="5-minute NIFTY with the 20 EMA as the only indicator: calls only above the line, puts only below it. Nothing is bought in the first 15 minutes. From 9:30 on the first green candle that closes above the "
             "line buys the ATM call if no candle of the day has closed decisively under it before; the mirror buys the ATM put. After that, or once both sides have had a decisive close, only a decisive close from "
             "one side of the line to the other buys the option of the new side. The stop is small: just beyond the signal candle and the line, 10 to 40 NIFTY points. There is no target: the trend is ridden "
             "until a candle closes decisively on the other side of the line, else until 15:15. At most two trades a day.",
       filled="The stop is only called 'very small' and no exit is spoken. Its place and its limits are ours, and so is the exit on a decisive close across the line, which follows the trader's rule that a call has no place "
              "under the line and a put none above it. 'Decisive' is explained by its opposite, a close with a long wick that shows the other side stepping in: here the candle closes in its own colour and the wick beyond "
              "its close is not longer than its body. The 200 to 300 points named are a hope in a long trend, not a target. On a day that opens far from the line the first trade is taken all the same, as on the trader's "
              "example of a day that opened under it. Strike (ATM of this week), last entry 14:45, the exit at 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", Q["n"]); d = _decisive(H, e, Q["wick"]); ex = {s: sig_from(D, 5, d == -s) for s in (1, -1)}; out = []
    for i in H.today("09:29", "14:45"):
        s, j = P.color(H, i), i - H.off
        if not s or not s * (H.c[i] - e[i]) > 0: continue
        first = not out and not (d[:j + 1] == -s).any()
        if not first and not (d[j] == s and s * (H.c[i - 1] - e[i - 1]) <= 0): continue
        m = int(H.m[i]); st = P.stop_by(D, s, m, min(H.l[i], e[i]) if s > 0 else max(H.h[i], e[i]))
        out.append(I(D, s, m, st, sig=ex[s], tag=("above" if s > 0 else "below") + " the 20 EMA" + (" after the first 15 minutes" if first else ", decisive close across it")))
    return out


@strat("R2-337-2", "Pullback to the 20 EMA in a trend, ridden until a decisive close across it", "buy",
       P=dict(maxn=2, t0="09:29", t1="14:45", n=20, wick=1.0, run=6, away=1.0),
       notes="5-minute NIFTY with the 20 EMA alone: in a trend the line is support from above and resistance from below. When the last six candles have all closed above the rising line and the price then comes back and "
             "touches it, a green candle that closes above the line again buys the ATM call; below the falling line a red candle that touches it and closes under it buys the ATM put. The way back to the line after a gap "
             "counts too. The stop is small: just beyond that candle and the line, 10 to 40 NIFTY points. There is no target: the trade is ridden until a candle closes decisively on the other side of the line, else until "
             "15:15. Nothing in the first 15 minutes, at most two trades a day.",
       filled="The trader shows the touches of the line but names no entry candle: one that comes within 0.04% of the line and closes away from it in the trend's colour is ours. A trend has no number either: six closes in a "
              "row on one side, a line that has moved that way over them, and a price that was at least one average candle away from it, so that there is something to pull back from. The stop is only called 'very small' "
              "and no exit is spoken: the stop's place and limits and the exit on a decisive close across the line (in the candle's own colour, the wick beyond the close not longer than the body) are ours. Strike (ATM of "
              "this week), hours 9:30 to 14:45, the exit at 15:15 and two trades a day are ours as well.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", Q["n"]); d = _decisive(H, e, Q["wick"]); ex = {s: sig_from(D, 5, d == -s) for s in (1, -1)}; k = Q["run"]; out = []
    far = {1: H.h - e, -1: e - H.l}
    for i in H.today("09:29", "14:45"):
        for s in (1, -1):
            w = slice(i - k, i)
            if i < k or not P.pullback(H, i, e, s) or not (s * (H.c[w] - e[w]) > 0).all() or not s * (e[i] - e[i - k]) > 0: continue
            if not np.nanmax(far[s][w]) >= Q["away"] * H.atr(i - 1): continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, min(H.l[i], e[i]) if s > 0 else max(H.h[i], e[i]))
            out.append(I(D, s, m, st, sig=ex[s], tag="20 EMA held as " + ("support" if s > 0 else "resistance")))
    return out


# ------------------------------------------------------------------------------------------------------ R2-338
@strat("R2-338", "15-minute inside candle broken in the mother candle's direction, 0.6% stop", "buy",
       P=dict(maxn=2, t1="14:45", sl=.006, tp=.012, body=.6, big=1.0),
       notes="15-minute NIFTY candles. After an impulsive candle, the mother, comes one that lies wholly inside it, the baby. If the mother candle is green, the ATM call is bought as soon as NIFTY trades above the baby's high; "
             "if it is red, the ATM put as soon as NIFTY trades below the baby's low. The stop is 0.6% of NIFTY's price (about 150 points), the target 1.2% (about 300 points), both counted from the broken price. What is "
             "left at 15:15 is sold. At most two trades a day.",
       filled="The video names no option: the ATM option is bought. The video is a back-test of another trader's rule, and its own verdict is that the rule does not work on NIFTY and Bank Nifty and should be kept for shares; "
              "it is played here as described all the same. Of the three versions tested the second is used, where the mother candle's colour gives the side, with the stop and the target of the first two; in the third the "
              "mother candle had to be 2% long, which a 15-minute NIFTY candle hardly ever is. The impulsive move has no number: the mother candle's body is at least 60% of its range, and the range at least the average of "
              "the 14 candles before it. Mother and baby are of the same day. How long the break is waited for is not said: as long as NIFTY has not left the baby candle on the other side, until 14:45. This week's "
              "expiry, the exit at 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 15); end = T("14:45"); out = []
    for i in H.today("09:44", "14:30"):
        if i - 1 < H.off or not np.isfinite(H.c[i - 1]) or not (H.h[i] < H.h[i - 1] and H.l[i] > H.l[i - 1]): continue
        s = P.strong(H, i - 1, Q["body"], Q["big"])
        if not s: continue
        lv, back = (float(H.h[i]), float(H.l[i])) if s > 0 else (float(H.l[i]), float(H.h[i]))
        for m in range(int(H.m[i]) + 1, end + 1):
            hit, dead = (D.H[m] > lv, D.L[m] < back) if s > 0 else (D.L[m] < lv, D.H[m] > back)
            if dead: break                                                    # the baby candle was left on the other side
            if hit: out.append(I(D, s, m, lv * (1 - s * Q["sl"]), tgt=lv * (1 + s * Q["tp"]), ref=lv, tag="inside candle broken " + ("up" if s > 0 else "down"))); break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-339
@strat("R2-339", "2 pm turn: close beyond the last swing low or high after 1:30 pm", "buy",
       P=dict(maxn=2, t0="13:34", t1="14:45", rr_t=2.0, w0="13:25", w1="14:00"),
       notes="5-minute NIFTY, afternoon only: the sideways hours before are left alone. When NIFTY has made a top between about 1:30 and 2:00 pm and turned down, the first candle that closes below the last swing low buys the "
             "ATM put; the stop is just above the swing high from which it fell, often a wide one. The mirror, a low at that time and then a close above the last swing high, buys the ATM call. The target is twice the risk, "
             "what is left at 15:15 is sold. Signals until 14:45 and at most two trades, so that the other side can still be taken when the first break was a trap.",
       filled="The chart (5 minutes), the strike (ATM of this week), the target (twice the risk) and the last entry are not stated and are ours. A swing high or low is a turning point beyond the two candles on each side. 'A turn "
              "between 1:30 and 2:00 pm' is read as: the highest (lowest) price since 1:00 pm, or since the broken swing if that is older, belongs to a candle that began between 1:25 and 2:00 pm. The stop is at least 10 "
              "points away. The upward side is only taught in the words 'in whichever direction the market turns': the exact mirror is played. The trader's setups with a smaller stop belong to a paid course and are only "
              "named, so they are left out.")
def _(D, Q):
    H = P.hist(D, 5); one = H.off + T("13:00") // 5; a, b = T(Q["w0"]), T(Q["w1"]); out = []
    for i in H.today("13:34", "14:45"):
        for s in (1, -1):
            if P.bos(H, i, s) is None: continue
            j = P.last_swings(H, i - 1, s, 1)[0][0]; x = -H.l if s > 0 else H.h; q = min(j, one); t = q + int(np.nanargmax(x[q:i + 1]))
            if not a <= H.t0[t] <= b: continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, abs(float(np.nanmax(x[j:i + 1]))), most=300.0)
            out.append(I(D, s, m, st, rr=Q["rr_t"], tag="2 pm turn " + ("up, swing high" if s > 0 else "down, swing low") + " broken"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-340
@strat("R2-340", "Double confirmation candle on high volume near a bottom or top, 15 minutes", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, n=20, look=25, near=.25),
       notes="15-minute NIFTY candles with their volume and its average of 20 candles. A green candle that closes above the high of the candle before it, on a volume above that average, is taken as a big buyer coming in: near a "
             "bottom it buys the ATM call at its close. A red candle that closes below the low of the candle before it on such a volume buys the ATM put near a top. The colour of the first of the two candles does not matter. "
             "The stop is just beyond the signal candle, 10 to 40 NIFTY points, the target twice the risk; what is left at 15:15 is sold. At most two trades a day.",
       filled="Taught on the daily chart, entered at 3:20 pm with an expiry about a month away and held for days. Nothing is carried overnight here, so it is played as a same-day trade on the 15-minute chart, one of those the "
              "trader names as working too; the extra conditions for it are promised for later videos and are not known. The video says buy and sell without naming an option: this week's ATM call and put are bought. NIFTY has "
              "no volume here: the contracts traded in this week's options near the money stand in, and their average is made of today's candles only, up to the last 20. The trader asks to try to buy near a bottom and to "
              "sell near a top; it is a rule here: one of the two candles reaches into the lowest (highest) quarter of the price range of the last 25 candles, about one day. Stop and target are not stated and are ours, "
              "and so are the hours (9:20 to 14:45) and two trades a day.")
def _(D, Q):
    H = P.hist(D, 15); v = P.vol_bars(D, 15); n = Q["n"]; out = []
    for i in H.today("09:20", "14:45"):
        s, j = P.color(H, i), i - H.off
        if i < Q["look"] or not s or not (H.c[i] > H.h[i - 1] if s > 0 else H.c[i] < H.l[i - 1]) or not v[j] > v[max(j - n + 1, 0):j + 1].mean(): continue
        w = slice(i - Q["look"] + 1, i + 1); lo, hi = float(np.nanmin(H.l[w])), float(np.nanmax(H.h[w])); edge = Q["near"] * (hi - lo)
        if (np.nanmin(H.l[i - 1:i + 1]) > lo + edge) if s > 0 else (np.nanmax(H.h[i - 1:i + 1]) < hi - edge): continue
        m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], tag="double confirmation on volume near a " + ("bottom" if s > 0 else "top")))
    return out
