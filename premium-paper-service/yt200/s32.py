"""Coder 32: R2-147-1 (1-hour order block broken, retest bought), R2-147-2 (liquidity grab below a 1-hour demand block), R2-153 (RSI back inside 70 / 30,
confirmed by the next close), R2-157-2 (gap day, first 15-minute candle as an order block), R2-157-3 (break of the first 15-minute candle, 5-minute entry),
R2-162 (round figure held, then the breakout), R2-179-2 (EMA cloud touched, reversal candle)."""
import math

import numpy as np
from yt200 import pats as P
from yt200.kit import strat, I, first_break


# ------------------------------------------------------------------------------------------------------ order blocks as the trader of video 147 draws them
def _blocks(H, i, side, k=2):
    """places known at candle i where the price turned at least twice (side 1: highs, sellers sit there; -1: lows, buyers), the turns no more than one average
    candle apart and no close beyond them since the last turn -> [(low, high)]"""
    w = H.atr(i); x = sorted((p, a) for a, p, q, known in P.swings(H, k) if q == side and known <= i); out, g = [], []
    for p, a in x + [(math.inf, 0)]:
        if g and p - g[0][0] > w:
            lo, hi, last = g[0][0], g[-1][0], max(z[1] for z in g); c = H.c[last + 1:i + 1]
            if len(g) > 1 and not ((c > hi) if side > 0 else (c < lo)).any(): out.append((lo, hi))
            g = []
        g.append((p, a))
    return out


def _next_block(H, i, s, c, r):
    """the near edge of the next block of the other side ahead of price c, at least r points away; None without one"""
    L = [z for lo, hi in _blocks(H, i, s) for z in [lo if s > 0 else hi] if s * (z - c) >= r]; return (min(L) if s > 0 else max(L)) if L else None


def _swing_trade(D, Q, H, i, s, level, tag):
    """the intent at the close of 1-hour candle i: stop beyond the level, target the next block on the other side (else 2 x the risk), up to five sessions"""
    m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, level, most=Q["far"]); r = abs(c - st); t = _next_block(H, i, s, c, r)
    return I(D, s, m, st, tgt=t if t is not None else c + s * Q["rr_t"] * r, carry=5, tag=tag)


@strat("R2-147-1", "1-hour order block broken, then the retest is bought", "buy",
       P=dict(expiry="next", maxn=2, t0="09:20", t1="14:45", wait=24, far=100.0, rr_t=2.0),
       notes="1-hour NIFTY. An order block is a narrow zone where the price has turned at least twice. When an hourly candle closes above a block of sellers, the breakout itself is not bought: "
             "the trade waits until the price comes back into the zone and an hourly candle closes green above it again, with the overall trend up. Then the ATM call is bought, with the stop under "
             "the zone and the target at the next block of sellers above. The mirror (a block of buyers broken downwards and tested from below) buys the put. It is a swing trade, held for five "
             "sessions at most, and a slow rule: about one trade in one to two weeks.",
       filled="Taught on Bitcoin and for every market; no option is named: the ATM option is bought, of next week's expiry because the trade may last days. Blocks were drawn by eye: here two or more "
              "hourly turning points of the last 20 sessions within one average candle of each other, not closed through since. No stop is given: it stands just beyond the block, 10 to 100 NIFTY "
              "points away (the hourly chart needs more room than our usual 40). Without a next block the target is 2 x the risk. 'Buying must be visible at the retest' is the green hourly close, "
              "at most 24 candles after the break; the trend is the 15-minute EMA 20 and yesterday's close. The put side, two trades a day and the limit of five sessions are ours. Left out: "
              "the evening hours and weekdays named for crypto, and the news.")
def _(D, Q):
    H = P.hist(D, 60, 20); n = len(H.c); now = set(H.today("09:20", "14:45")); out = {}
    for q in range(max(H.off - Q["wait"], 20), n):
        if not np.isfinite(H.c[q]): continue
        for s in (1, -1):
            for lo, hi in _blocks(H, q - 1, s):
                edge, back = (hi, lo) if s > 0 else (lo, hi)
                if not s * (H.c[q] - edge) > 0: continue                        # not broken by this candle (before it, no close was beyond)
                i = P.bounce_at(H, lo, hi, s, range(q + 1, min(q + 1 + Q["wait"], n)))
                if i in now and P.view(D, int(H.m[i])) == s: out[i, s] = _swing_trade(D, Q, H, i, s, back, "retest of a broken order block")
    return [out[k] for k in sorted(out)]


@strat("R2-147-2", "Liquidity grab beyond a 1-hour demand or supply block", "buy",
       P=dict(expiry="next", maxn=2, t0="09:20", t1="14:45", back=3, far=100.0, rr_t=2.0),
       notes="1-hour NIFTY. The price comes back to a demand block, a narrow zone where it has turned up at least twice. Nothing is bought there at once: the trade waits until the price has "
             "dipped below the block, where the stops of the early buyers lie, and an hourly candle closes green back above its lower edge. Then the ATM call is bought with the stop "
             "under the low of the dip. The mirror above a supply block buys the put. It is a swing trade, held for five sessions at most.",
       filled="Taught on Bitcoin and for every market; no option is named: the ATM option is bought, of next week's expiry because the trade may last days. Blocks were drawn by eye: here two or more "
              "hourly turning points of the last 20 sessions within one average candle of each other, not closed through since. The return must come on the candle of the dip or one of the next two. A stop is "
              "asked for but not placed: here just beyond the dip, 10 to 100 NIFTY points away. No target is given for this method: the next block on the other side, as in the trader's own trade, else "
              "2 x the risk. The put side, two trades a day and five sessions are ours. The trader's third way, waiting until several signs agree (trend, trend line, candle, "
              "day, time, news), is separate advice without a rule: only its candle is played, the green close.")
def _(D, Q):
    H = P.hist(D, 60, 20); n = len(H.c); now = set(H.today("09:20", "14:45")); out = {}
    for j in range(max(H.off - Q["back"] + 1, 20), n):
        if not np.isfinite(H.c[j]): continue
        for s in (1, -1):
            for lo, hi in _blocks(H, j - 1, -s):
                edge = lo if s > 0 else hi; x = H.l if s > 0 else H.h
                if not s * (x[j] - edge) < 0: continue                          # candle j does not dip beyond the block
                i = next((i for i in range(j, min(j + Q["back"], n)) if s * (H.c[i] - edge) > 0 and P.color(H, i) == s), None)
                if i in now:
                    far = float(np.min(x[j:i + 1]) if s > 0 else np.max(x[j:i + 1])); out[i, s] = _swing_trade(D, Q, H, i, s, far, "stops taken beyond an order block")
    return [out[k] for k in sorted(out)]


# ------------------------------------------------------------------------------------------------------ R2-153
@strat("R2-153", "RSI back inside 70 / 30, confirmed by the next candle's close", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", hi=70, lo=30, rr_t=2.0),
       notes="5-minute NIFTY with the RSI. An RSI above 70 is strength, not a sell signal; the signal is the candle on which it falls back below 70. The ATM put is bought only when the very next "
             "candle closes below that candle's low. The mirror for the call: the RSI rises back above 30 and the next candle closes above that candle's high. Without this second close the signal "
             "counts as a trap and there is no trade.",
       filled="Shown on NIFTY's daily chart, where the full signal came only about three times a year (2024 to 2026) and an option of this week cannot wait for it. The trader says the RSI alone also serves scalping and "
              "short-term trading, so it runs on 5-minute candles: this account shows the intraday version, not the daily trade that was shown. The RSI length is not said: 14, as the chart program sets it. No stop "
              "and no exit are given: the stop stands beyond the two candles (10 to 40 NIFTY points), the target is 2 x the risk, the rest leaves at 15:15. The video names no option: the ATM option "
              "is bought. Two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); r = H.ind("rsi", 14); out = []
    for i in H.today("09:20", "14:45"):
        q = i - 1
        for s, lv in ((1, Q["lo"]), (-1, Q["hi"])):
            if not (s * (r[q] - lv) > 0 and s * (r[q - 1] - lv) <= 0 and s * (H.c[i] - (H.h[q] if s > 0 else H.l[q])) > 0): continue
            m = int(H.m[i]); far = float(min(H.l[q], H.l[i]) if s > 0 else max(H.h[q], H.h[i]))
            out.append(I(D, s, m, P.stop_by(D, s, m, far), rr=Q["rr_t"], tag=f"RSI back {'above 30' if s > 0 else 'below 70'}, confirmed"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-157
@strat("R2-157-2", "Gap day: first 15-minute candle retested as an order block", "buy",
       P=dict(maxn=1, t0="09:30", t1="14:45", rr_t=2.0),
       notes="Only on days that open with a gap, up or down. If the first 15-minute candle is red and the price then breaks straight out above it, that candle is an order block (the last selling "
             "before the buying). When the price comes back to it, the ATM call is bought at once, at the touch of the candle's high. The mirror: a green first candle broken "
             "downwards and touched again from below buys the put. A red candle broken downwards or a green one broken upwards is no order block: no trade.",
       filled="The video names no option: the ATM option is bought. A gap is an opening at least 0.15% away from yesterday's close. The break is the first 15-minute close beyond the candle. The trader "
              "says to go long 'directly' at the retest, so the touch is enough. Stop and target are not given in this video: the stop stands beyond the candle's other end, 10 to 40 NIFTY points away, "
              "the target is 2 x the risk. The put side is only mentioned as the bearish order block; it is the mirror. One trade a day, entries until 14:45 and the exit at 15:15 are ours.")
def _(D, Q):
    B = D.bars(15)
    if not P.gap_kind(D) or not np.isfinite(B.c[0]) or B.c[0] == B.o[0]: return []
    s = 1 if B.c[0] < B.o[0] else -1; hi, lo = float(B.h[0]), float(B.l[0]); b = first_break(D, hi, lo, "09:30", "14:30", tf=15)
    if b is None or b[0] != s: return []
    for m in range(b[1] + 1, 331):
        if (D.L[m] <= hi if s > 0 else D.H[m] >= lo): return [I(D, s, m, P.stop_by(D, s, m, lo if s > 0 else hi), rr=Q["rr_t"], tag="first candle retested")]
    return []


@strat("R2-157-3", "First 15-minute candle broken, entry at the next high on 5 minutes", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45"),
       notes="The high and low of the first 15-minute candle are marked. After a breakout the trade is taken on the 5-minute chart: a 5-minute candle must close above the range, and as soon as "
             "its high is passed the ATM call is bought. A close back inside the range cancels it. Stop just under the low made since the breakout candle; half leaves at the next marked level, the rest at the "
             "one after it. A break of the low is played in the mirror with the put.",
       filled="The video names no option: the ATM option is bought. Which 15-minute candle is meant is not said outright: the first of the day, as in the setup taught just before. Stop and both targets "
              "are only pointed at on the screen: the stop is 10 to 40 NIFTY points, and the targets are read as the next two levels, as in the rest of the video (yesterday's high, low and close and the "
              "turning points of the last days), the first at least 1 x the risk away; where no level is left, 1 x the risk and one risk further. Two trades a day, entries until 14:45 and the exit at 15:15 are "
              "ours.")
def _(D, Q):
    hi, lo = P.first_range(D, 15); H = P.hist(D, 5); off = H.off; out = []; on = None                       # on: (side, trigger, far end so far)
    if not np.isfinite(hi) or not np.isfinite(H.c[off + 2]): return []
    for m in range(15, 331):
        if not np.isfinite(D.C[m]): continue
        if on is not None:
            s, trig, far = on; far = min(far, float(D.L[m])) if s > 0 else max(far, float(D.H[m])); on = (s, trig, far)
            if s * ((D.H[m] if s > 0 else D.L[m]) - trig) > 0:
                c = float(D.Cf[m]); st = P.stop_by(D, s, m, far); r = abs(c - st); on = None
                L = sorted((x for x in P.sr(D, m, rounds=False, own=False) if s * (x - c) >= r), key=lambda x: s * x); t1 = L[0] if L else c + s * r; t2 = L[1] if len(L) > 1 else t1 + s * r
                out.append(I(D, s, m, st, tgt=t1, itgt2=float(t2), tag="15-minute range broken, high passed" if s > 0 else "15-minute range broken, low passed"))
        if (m + 1) % 5: continue
        i = off + m // 5; c, p = H.c[i], H.c[i - 1]
        if on is not None and on[0] * (c - (hi if on[0] > 0 else lo)) <= 0: on = None                       # back inside the range
        if on is None:
            if c > hi >= p: on = (1, float(H.h[i]), float(H.l[i]))
            elif c < lo <= p: on = (-1, float(H.l[i]), float(H.h[i]))
    return out


# ------------------------------------------------------------------------------------------------------ R2-162
@strat("R2-162", "Round figure held by 55 points for 30 to 90 minutes, then the breakout", "buy",
       P=dict(maxn=2, t0="09:45", t1="14:45", gap=55.0, least=6, most=18, rr_t=2.0),
       notes="Option writers defend round figures, so a round figure that NIFTY did not hold at yesterday's close is not crossed quickly. The trade waits until NIFTY has stayed at least 55 points "
             "above it for 30 to 90 minutes on end. When a 5-minute candle then closes above the high of that stretch, the ATM call is bought for the short-covering move. The mirror below a round "
             "figure buys the put.",
       filled="The video names no option: the ATM option is bought. The trader's figure of that day was 24,000 and any round figure counts: here every round hundred, because the big ones are crossed too seldom. "
              "'Holds 55 to 60 points above' means every 5-minute close at least 55 points beyond it; what must break is not said: the high of the stretch held so far, at most its last 90 minutes. No stop or "
              "target is given: the stop stands under the low of that stretch, 10 to 40 NIFTY points away, the target is 2 x the risk. Only the upward case is taught; the put is the mirror (writers of puts "
              "caught below a round figure). The 5-minute chart, one trade a round figure and two a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); a, g = H.off, Q["gap"]; out = []; used = set()
    for i in H.today("09:45", "14:45"):
        for s in (1, -1):
            R = s * math.floor((s * H.c[i - 1] - g) / 100) * 100                                            # the nearest round figure at least 55 points behind the price
            if (s, R) in used or not s * (R - D.PC) > 0: continue
            n = 0
            while i - 1 - n >= a and s * (H.c[i - 1 - n] - R) >= g: n += 1
            if n < Q["least"]: continue
            k = min(n, Q["most"]); top, low = float(H.h[i - k:i].max()), float(H.l[i - k:i].min())
            if not s * (H.c[i] - (top if s > 0 else low)) > 0: continue
            used.add((s, R)); m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, low if s > 0 else top), rr=Q["rr_t"], tag=f"{R:.0f} held for {5 * n} minutes"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-179-2
@strat("R2-179-2", "EMA cloud touched, reversal candle, with the 15-minute trend", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", run=3, size=1.0, rr_t=2.0),
       notes="1-minute NIFTY with an EMA cloud. The cloud is green and the price runs above it, then dips and touches it. If a bullish pin bar or a bullish engulfing candle forms there while the cloud "
             "stays green, the ATM call is bought as soon as the next candle passes its high. Only in the direction of the 15-minute chart: its 9 EMA over its 20 EMA, both rising. Stop under the low of "
             "the whole setup, target 1:2. The mirror at a red cloud buys the put.",
       filled="The Dhan EMA cloud's settings are not said: the band between the EMA 9 and 21 stands in. The chart is not named for this setup; the trader closes with 15 minutes for the trend and 1 minute for the "
              "entry for the whole method, so that is used. Stop, target and entry over the candle's high are taken from the 9 / 20 EMA setup of the same video ('10 points of stop, at least 20 of target'); the stop "
              "is held between 10 and 40 NIFTY points. 'Runs above it': the three candles before closed above the cloud, and the signal candle closes back above it; its long shadow or big body, as the "
              "video describes them, means at least the range of an average candle. The sell side is only hinted at (a red "
              "cloud means sellers); it is the mirror. The video names no option: the ATM option is bought. Three trades a day and the hours are ours.")
def _(D, Q):
    H, G = P.hist(D, 1, 2), P.hist(D, 15, 6); a, b = H.ind("ema", 9), H.ind("ema", 21); x, y = G.ind("ema", 9), G.ind("ema", 20); out = []; k = Q["run"]
    I_ = np.array([i for i in H.today("09:20", "14:44") if i + 1 < len(H.c)], int)
    for s in (1, -1):
        far, z = (H.l, H.h) if s > 0 else (H.h, H.l)
        with np.errstate(invalid="ignore"): cloud, over, hit = s * (a - b) > 0, s * (H.c - a) > 0, s * (far - a) <= 0   # the EMA 9 is the cloud's edge on the price's side
        for i in I_[cloud[I_] & cloud[I_ - 1] & over[I_] & (hit[I_] | hit[I_ - 1]) & (s * (z[I_ + 1] - z[I_]) > 0)]:     # last: the next candle passes the signal candle
            i = int(i); w = 1 if P.engulf(H, i) == s else 0                                                  # an engulfing pattern is two candles
            if not w and not (P.pin(H, i) == s and hit[i]) or not over[i - w - k:i - w].all() or P.rng(H, i) < Q["size"] * H.atr(i - 1): continue
            m = int(H.m[i]) + 1; j = P.at(G, m)
            if not (s * (x[j] - y[j]) > 0 and s * (x[j] - x[j - 1]) > 0 and s * (y[j] - y[j - 1]) > 0): continue
            low = float(np.min(H.l[i - w:i + 2]) if s > 0 else np.max(H.h[i - w:i + 2]))
            out.append(I(D, s, m, P.stop_by(D, s, m, low), rr=Q["rr_t"], tag="engulfing candle at the cloud" if w else "pin bar at the cloud"))
    return sorted(out, key=lambda it: it["m"])
