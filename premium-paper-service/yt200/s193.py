"""Coder 193: R2-171 (3-minute 9/21 EMA cross, then the pullback), R2-181 (first 15-minute candle with room to the pivot lines), R2-193 (hammer after a sharp pullback on a
trending day), R2-203 (30-minute range on volume, out at the 20 EMA), R2-234 (two-candle VWAP cross), R2-237 (9/26 EMA crossover, 1% target), R2-251 (key level, 1-minute retest, VWAP
and 9 EMA), R2-257-1 (small Heikin Ashi candle at the Bollinger Band with RSI), R2-259 (first hour broken and retested). R2-254 is the lesson of R2-112 once more: left out."""
import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, skip, T, I, pivots, range_rank, sig_from, touch_after, vwap_arr


def _order(out): return sorted(out, key=lambda z: z["m"])


def _end(H, i, s):
    """the far end of candle i for a trade on side s: its low for a call, its high for a put"""
    return float(H.l[i] if s > 0 else H.h[i])


def _clear(D, s, m, st, tg):
    """at minute m NIFTY stands at least 3 points from the stop and from the target, between the two"""
    c = float(D.Cf[m]); return s * (c - st) >= 3 and s * (tg - c) >= 3


# ------------------------------------------------------------------------------------------------------ R2-171
def _behind(H, i, s, a, e1, e2):
    """the turning point behind both averages: the far end of the pullback begun at candle a if it lies there, else the last confirmed swing low (high for a put) that does"""
    edge = min(e1[i], e2[i]) if s > 0 else max(e1[i], e2[i]); far = float(np.nanmin(H.l[a:i + 1]) if s > 0 else np.nanmax(H.h[a:i + 1]))
    if s * (edge - far) > 0: return far
    return next((p for _, p in P.last_swings(H, i, -s, 20) if s * (edge - p) > 0), -s * 1e9)


@strat("R2-171", "9/21 EMA cross, pullback that touches an average, close beyond it, 3-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", least=40.0, most=80.0, rr_t=2.0),
       notes="3-minute NIFTY with its 9 and 21 EMA. After a fresh cross upwards the trader waits for a pullback, one or more red candles that come back to the 9 or 21 EMA, and marks "
             "its high. When a candle closes above that high the ATM call is bought, as long as the averages have not crossed back. The stop is the last swing low below both averages, at least 40 and "
             "at most 80 NIFTY points away; the target is twice that, both read on NIFTY's chart. The mirror after a cross downwards buys the put, and each cross gives one entry.",
       filled="The expiry is not stated: this week's. As taught, the running trend of the day before and the day's first candles do not count: crosses on the first two candles are not judged. The pullback was "
              "shown by eye: here it is a run of candles against the trend and the first one back in its direction; a run that does not reach the 9 EMA is passed over. The swing is the far end of the pullback "
              "if it lies beyond both averages, else the last 3-minute turning point that does (two candles on each side). Left out: the sideways filter of the series' first part, trailing and "
              "re-entries (kept for its third part) and an exception for very fast markets. Sensex is named too, only NIFTY is played. Hours 9:20 to 14:45, out at 15:15, two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 3); a9, a21 = H.ind("ema", 9), H.ind("ema", 21); out = []; s, run, line = 0, [], None
    for i in H.today("09:15", "14:45"):
        x = P.cross(a9, a21, i)
        if x: s, run, line = (x if i >= H.off + 2 else 0), [], None; continue          # a fresh cross; those of the first two candles are not judged
        if not s: continue
        if line is not None:
            if s * (H.c[i] - line) > 0:
                m = int(H.m[i]); c = float(D.Cf[m]); d = s * (c - _behind(H, i, s, run[0], a9, a21))
                out.append(I(D, s, m, c - s * min(max(d, Q["least"]), Q["most"]), rr=Q["rr_t"], tag="pullback after the cross broken")); s = 0
            continue
        back = P.color(H, i) == -s
        if not back and not run: continue
        run.append(i)
        if any(s * (_end(H, j, s) - a9[j]) <= 0 for j in run): line = float(max(H.h[j] for j in run) if s > 0 else min(H.l[j] for j in run))
        elif not back: run = []                                                        # over without touching an average
    return out


# ------------------------------------------------------------------------------------------------------ R2-181
@strat("R2-181", "First 15-minute candle broken with room to the next pivot level, 1:1 or 1:2", "buy",
       P=dict(maxn=1, t0="09:30", t1="14:45"),
       notes="The high and low of NIFTY's first 15-minute candle and the day's pivot lines are marked. When NIFTY passes the candle's high the ATM call is bought, but only if the next resistance or support "
             "line above is at least as far away as the stop, which goes just under the candle's low. The target is twice the risk if that fits before the line, else once the risk. The mirror at the candle's "
             "low buys the put. Without that room there is no trade on that side; one trade a day.",
       filled="The video trades shares (DLF): played on NIFTY. It names no option: the ATM option of this week is bought. The lines are the classic daily ones, R1 to R3 and S1 to S3, from yesterday's high, low and "
              "close. The middle pivot itself is not counted as a barrier, as in the trader's first example, whose target lies beyond it. Beyond R3 or S3 there is no line to measure to and so no trade: the trader "
              "wants to stay between the lines. The trade starts as soon as the price passes the candle's end, as spoken, not on a close. 'Just beyond' (5 to 10 paise on the share) is one NIFTY "
              "point. Watching two or three shares has no use here. Entries until 14:45 and the exit at 15:15 are ours.")
def _(D, Q):
    hi, lo = P.first_range(D, 15); out = []
    if D.upto < 15 or not hi > lo: return []
    v = pivots(D); L = [v[k] for k in ("S3", "S2", "S1", "R1", "R2", "R3")]
    for s, lv, far in ((1, hi, lo), (-1, lo, hi)):
        st = far - s * 1.0; r = s * (lv - st); room = min((s * (x - lv) for x in L if s * (x - lv) > 0), default=0.0); n = 2 if room >= 2 * r else 1 if room >= r else 0
        m = touch_after(D, lv, s, 14, "14:45") if n else None
        if m is not None and _clear(D, s, m, st, lv + s * n * r): out.append(I(D, s, m, st, rr=n, ref=lv, tag=f"first candle broken, room for 1:{n}"))
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-193
@strat("R2-193", "Trending day: sharp pullback of 2 to 3 candles, then a hammer's high breaks", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", move=.005, fall=1.0),
       notes="5-minute NIFTY on a day with a strong move: at its top it stood at least 0.5% above yesterday's close. Then two or three red candles in a row fall sharply and a hammer follows, with NIFTY still up on the "
             "day. When the very next candle passes the hammer's high the ATM call is bought, with the stop under the hammer. Half is sold at the high from which the pullback began, the rest runs on with a trailing "
             "stop. The mirror on a falling day buys the put; nothing is traded before 9:30, and many days have no such setup.",
       filled="The video trades shares that are up or down 5 to 6% by 9:45: NIFTY hardly ever moves that much, so 0.5% stands for the strong trend, "
              "and at the hammer it must still be up (down) on the day. It names no option: the ATM option of this week is bought. The chart "
              "is not spoken, but three candles by 9:30 mean 5 minutes. A hammer has a lower wick of at least twice its body and twice its upper wick; 'sharp' means that the red candles together fall at least one "
              "average candle; the start of the pullback is the highest price of the last hour. For a very big hammer the trader takes a nearer level: the stop stays 10 to 40 NIFTY points away. How to trail is not "
              "said: once the high is reached the stop follows at the distance of the first risk. Of 'half or all' at the high, half is used, the trader's preference. Hours to 14:45, out at 15:15, two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; out = []
    for i in H.today("09:25", "14:40"):
        s = P.pin(H, i); n = 0
        while s and i - n - 1 >= a and P.color(H, i - n - 1) == -s: n += 1                                  # the candles against the trend right before the hammer
        if not 2 <= n <= 3: continue
        w = slice(max(i - 12, a), i); top = float(np.nanmax(H.h[w]) if s > 0 else np.nanmin(H.l[w]))
        if s * (top / D.PC - 1) < Q["move"] or s * (H.c[i] - D.PC) <= 0 or s * (H.o[i - n] - H.c[i - 1]) < Q["fall"] * H.atr(i - 1): continue
        m0 = int(H.m[i]); m = touch_after(D, float(H.h[i] if s > 0 else H.l[i]), s, m0, m0 + 5)              # only the next candle
        if m is None: continue
        st = P.stop_by(D, s, m, _end(H, i, s)); c = float(D.Cf[m])
        if _clear(D, s, m, st, top): out.append(I(D, s, m, st, tgt=top, itgt2=None, itrail=(s * (top - c), s * (c - st)), tag="hammer after a sharp pullback"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-203
def _lines(D):
    """the daily, weekly and monthly pivot lines: pivot, R1 to R3, S1 to S3"""
    L = []
    for h, l, c in ((D.PH, D.PL, D.PC), P.week_ohlc(D)[1:], P.month_ohlc(D)[1:]):
        p = (h + l + c) / 3; L += [p, 2 * p - l, 2 * p - h, p + h - l, p - h + l, h + 2 * (p - l), l - 2 * (h - p)]
    return [x for x in L if x == x]


@strat("R2-203", "30-minute opening range broken on volume, 5 and 20 EMA agree, out at the 20 EMA", "buy",
       P=dict(maxn=2, t0="09:50", t1="14:45", vol=1.5, wide=.8, near=.001, fresh=4),
       notes="The high and low of NIFTY's first 30 minutes are marked. After the price has stayed inside for a while, a 5-minute candle must close above the high on raised volume (a wick is not enough), with "
             "the price already above the 20 EMA and the 5 EMA above the range: the ATM call is bought. The stop is the low of the range; once the 20 EMA has passed the entry price it takes over, and a 5-minute close "
             "below it ends the trade. The target is the next pivot line. The mirror below the range buys the put; days with a very wide range are skipped.",
       filled="The video trades shares: played on NIFTY, so its advice to go with NIFTY and the sector is met by itself. It names no option: the ATM option of this week is bought. Of 30 or 15 minutes the first is used. "
              "NIFTY has no volume: the contracts traded in this week's options near the money stand in, 'raised' is 1.5 times the average of the six candles before. 'For a while' means at least one 5-minute close inside "
              "after 9:45. At the very break the 5 EMA is hardly ever outside already: the trade starts at the first close at which volume and both averages agree, at most four candles after the break; later the price has to come "
              "back inside first. Too wide: wider than on 16 or more of the last 20 days. Yesterday's high (low) is to be respected when it lies just beyond the range: within 0.1% it is the line to break instead. Pivot lines are the "
              "classic daily, weekly and monthly ones, the next one at least the risk away. Days of heavy news cannot be told from the data, and the share scanner has no use here. Entries to 14:45, out at 15:15, "
              "two trades a day are ours.")
def _(D, Q):
    hi, lo = P.first_range(D, 30)
    if D.upto < 34 or not hi > lo or range_rank(D, 0, 30) >= Q["wide"]: return []
    H = P.hist(D, 5); e5, e20 = H.ind("ema", 5), H.ind("ema", 20); v = P.vol_bars(D, 5); a = H.off; out = []; n, was, raised, L = None, 0, False, None
    up, dn = (D.PH if 0 < D.PH - hi <= Q["near"] * hi else hi), (D.PL if 0 < lo - D.PL <= Q["near"] * lo else lo)              # yesterday's high or low just beyond the range
    for i in H.today("09:46", "14:45"):
        c, j = float(H.c[i]), i - a; s = 1 if c > up else -1 if c < dn else 0
        if s != was or not s: n, raised = (0 if not s or n is not None else None), False                                       # n: closes outside in a row; None until one was inside
        was = s
        if not s or n is None: continue
        n += 1; raised = raised or v[j] >= Q["vol"] * v[j - 6:j].mean()
        if n > Q["fresh"] or not raised: continue
        if not (s * (H.c[i - 1] - e20[i - 1]) > 0 and s * (c - e20[i]) > 0 and s * (e5[i] - (hi if s > 0 else lo)) > 0): continue
        L = L or _lines(D); m, st = int(H.m[i]), (lo if s > 0 else hi) - s * 1.0; r = s * (c - st); tg = [x for x in L if s * (x - c) >= r]
        with np.errstate(invalid="ignore"): ex = sig_from(D, 5, (s * (H.c[a:] - e20[a:]) < 0) & (s * (e20[a:] - c) > 0))        # the 20 EMA takes over once it has passed the entry
        out.append(I(D, s, m, st, tgt=(min(tg) if s > 0 else max(tg)) if tg else None, sig=ex, tag="30-minute range broken on volume")); n = 99
    return out


# ------------------------------------------------------------------------------------------------------ R2-234
@strat("R2-234", "VWAP cross confirmed by a second candle closing beyond the first, 5-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="5-minute NIFTY. A green candle crosses the VWAP line from below and closes above it. Only if the very next candle is green too, stays above the line and closes above the first one's high is the ATM call "
             "bought, at that close. The stop goes under the first candle, the target is twice the risk. Two red candles down through the line buy the put in the same way.",
       filled="The video trades a share (Tata Motors): played on NIFTY. It names no option: the ATM option of this week is bought. NIFTY has no volume: the day's average price, every minute counted alike, stands in "
              "for VWAP. The video gives no target, it only shows afterwards how far the price ran (about 1:8 once): twice the risk is ours. The stop stays 10 to 40 NIFTY points away. As in one of the examples, "
              "the day's first candle can be the first of the two. Of 5 or 15 minutes the first is used. Hours 9:20 to 14:45, out at 15:15, two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); vw = vwap_arr(D); a = H.off; out = []
    for i in H.today("09:20", "14:45"):
        q, s = i - 1, P.color(H, i)
        if q < a or not s or P.color(H, q) != s: continue
        v1 = vw[int(H.m[q])]; crossed = s * (H.o[q] - v1) < 0 or (q > a and s * (H.c[q - 1] - vw[int(H.m[q - 1])]) < 0)
        if crossed and s * (H.c[q] - v1) > 0 and s * (H.c[i] - vw[int(H.m[i])]) > 0 and s * (H.c[i] - (H.h[q] if s > 0 else H.l[q])) > 0:
            m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, _end(H, q, s)), rr=Q["rr_t"], tag="second candle beyond the first"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-237
@strat("R2-237", "9/26 EMA crossover on 5 minutes, both ways, target 1%, out at the opposite cross", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", tp=.01),
       notes="5-minute NIFTY with its 9 and 26 EMA. When the 9 EMA crosses above the 26 EMA the ATM call is bought at that candle's close, when it crosses below the put. The target is a 1% move of NIFTY. The trade also ends "
             "at the opposite cross, at the stop beyond the candle that crossed, or at 15:15.",
       filled="The video trades shares: played on NIFTY. It names no option: the ATM option of this week is bought. It gives no stop and no exit for trades that miss the target: the far end of the crossing candle (10 to 40 "
              "NIFTY points away) and the opposite cross are ours. The trader names 1 to 1.5% and calls 1% a good target: 1% is kept, but that is far for NIFTY, so most trades end in another way. The remark that "
              "the averages act as support and resistance is not a rule of entry and is left out. Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); e9, e26 = H.ind("ema", 9), H.ind("ema", 26); a = H.off; out = []
    x = np.array([P.cross(e9, e26, i) for i in range(a, len(H.c))]); ex = {s: sig_from(D, 5, x == -s) for s in (1, -1)}
    for i in H.today("09:20", "14:45"):
        s = int(x[i - a])
        if s: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, _end(H, i, s)), pts=Q["tp"] * float(D.Cf[m]), sig=ex[s], tag="9 EMA crosses the 26 EMA"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-251
@strat("R2-251", "Key level broken with the daily trend, 1-minute retest, VWAP and 9 EMA agree", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, last=60, tol=.0003),
       notes="The daily chart gives the side: only calls if yesterday closed above its 9-day EMA, only puts if below. Marked are yesterday's high and low and the high (for puts the low) of the first five minutes. "
             "When a 5-minute candle closes through one of them in that direction and the price comes back to the line, the ATM option is bought as soon as a 1-minute candle closes beyond the line again, on "
             "the right side of VWAP and of the 5-minute 9 EMA. The stop goes behind the retest, the target is the next marked level.",
       filled="The video trades US shares and the fund on the S&P 500: played on NIFTY. It names no option: the ATM option of this week is bought. The pre-market high and the all-time high have no use here and are left out. "
              "NIFTY has no volume: the day's average price, every minute counted alike, stands in for VWAP. Targets are yesterday's high, low and close, the other end of the first five minutes and the day's extreme, "
              "at least the risk away; without one it is twice the risk. A retest counts within about 7 points of the line and within an hour of the break; it is void once a 5-minute candle closes back through line and "
              "VWAP. The stop stays 10 to 40 NIFTY points away. Three setups are named without rules of their own; what is played is the one routine shown in every example. 'Do not ignore volume and structure' "
              "comes without a rule as well. Hours 9:20 to 14:45, out at 15:15, two trades a day are ours.")
def _(D, Q):
    s = P.day_view(D, 9); hi, lo = P.first_range(D, 5); out = {}
    if not s or D.upto < 9 or not hi > lo: return []
    H = P.hist(D, 5); e = H.ind("ema", 9); vw = vwap_arr(D); a = H.off; C = H.c; end = T("14:45"); x = D.L if s > 0 else D.H
    for name, lv in (("yesterday's high", D.PH), ("yesterday's low", D.PL), ("the opening range", hi if s > 0 else lo)):
        for b in H.today("09:19", "14:40"):
            if not (s * (C[b] - lv) > 0 and s * (C[b - 1] - lv) <= 0): continue
            far = None
            for q in range(int(H.m[b]) + 1, min(int(H.m[b]) + Q["last"], end) + 1):
                c = D.C[q]
                if c != c: continue
                if far is not None or s * (x[q] - lv) <= Q["tol"] * lv: far = float(x[q]) if far is None else s * min(s * far, s * float(x[q]))
                right = s * (c - vw[q]) > 0
                if (q + 1) % 5 == 0 and s * (c - lv) < 0 and not right: break            # a 5-minute close back through the level and VWAP: the break has failed
                if far is None or not right or not (s * (c - lv) > 0 and s * (c - D.O[q]) > 0 and s * (c - e[a + (q + 1) // 5 - 1]) > 0): continue
                st = P.stop_by(D, s, q, far); c = float(D.Cf[q]); r = abs(c - st)
                t = [z for z in (D.PH, D.PL, D.PC, hi, lo, float(np.nanmax(D.H[:q + 1]) if s > 0 else np.nanmin(D.L[:q + 1]))) if s * (z - c) >= r]
                out.setdefault(q, I(D, s, q, st, tgt=(min(t) if s > 0 else max(t)) if t else None, rr=Q["rr_t"], tag=f"retest of {name}")); break
    return _order(out.values())


# ------------------------------------------------------------------------------------------------------ R2-257-1
@strat("R2-257-1", "Small Heikin Ashi candle at the Bollinger Band, RSI crosses its 9 EMA, 5-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", small=.25, near=.1, wait=2, room=10.0),
       notes="5-minute NIFTY as Heikin Ashi candles with Bollinger Bands (20, 2) and RSI 14 with its 9 EMA as signal line. When a doji or small candle forms near the lower band and the RSI, coming from below 40, crosses above its "
             "signal line, the ATM call is bought. The stop goes under the lowest point of the setup. Half is sold at the middle band, the rest at the upper band or at a trailing stop. At the upper band, with the RSI "
             "coming from above 60, the mirror buys the put; the opposite signal ends an open trade and is traded the other way.",
       filled="The video trades shares (Power Grid): played on NIFTY. It names no option: the ATM option of this week is bought. RSI and bands are worked out on the Heikin Ashi closes, as charting programs do. 'Small' "
              "is a body of at most a quarter of the average candle, 'near' within a tenth of the bands' width; the RSI may cross up to two candles after the small one. The targets are the bands as they stand at the entry; "
              "a signal that comes only when the price is already within 10 points of the middle band is passed over. How to trail is not said: once the middle band is reached the stop follows at the distance of the first risk. The stop stays 10 to 40 NIFTY points away. The use for swing trades and the video's "
              "second method, the rise after a squeeze, are not part of this one. Hours 9:20 to 14:45, out at 15:15, two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); o, h, l, c = E.heikin(H.o, H.h, H.l, H.c); r = E.rsi(c, 14); g = E.ema(r, 9); lo, mid, up = E.bollinger(c, 20, 2.0); hits, out = [], []
    for i in H.today("09:20", "15:09"):
        s = P.cross(r, g, i)
        if not s or not np.isfinite(lo[i]): continue
        if not (np.nanmin(r[i - 3:i + 1]) < 40 if s > 0 else np.nanmax(r[i - 3:i + 1]) > 60): continue
        band, x = (lo, l) if s > 0 else (up, h)
        k = next((k for k in range(i, i - 1 - Q["wait"], -1) if abs(c[k] - o[k]) <= Q["small"] * H.atr(k) and s * (x[k] - band[k]) <= Q["near"] * (up[k] - lo[k])), None)
        if k is not None: hits.append((i, s, k))
    ex = {1: np.zeros(375, bool), -1: np.zeros(375, bool)}
    for i, s, _k in hits: ex[-s][int(H.m[i])] = True                                   # the opposite signal ends the trade
    for i, s, k in hits:
        m = int(H.m[i]); px = float(D.Cf[m]); t1, t2 = float(mid[i]), float((up if s > 0 else lo)[i])
        st = P.stop_by(D, s, m, float(np.nanmin(l[k - 1:i + 1]) if s > 0 else np.nanmax(h[k - 1:i + 1])))
        if m <= T("14:45") and s * (t1 - px) >= Q["room"]: out.append(I(D, s, m, st, tgt=t1, itgt2=t2, itrail=(s * (t1 - px), abs(px - st)), sig=ex[s], tag="small candle at the band, RSI turns"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-259
@strat("R2-259", "First-hour high or low broken and retested on 1 minute, 10:15 to 11:15, 1:1", "buy",
       P=dict(maxn=3, t0="10:15", t1="11:15", buf=2.0, least=10.0, most=40.0),
       notes="The high and low of NIFTY's first hour (9:15 to 10:15) are marked. From then on the 1-minute chart counts: NIFTY breaks the high and comes back until it touches it, and the ATM call is bought the moment the "
             "price passes the high it had made before coming back. Without such a way back there is no entry. The stop goes just beyond the end of the way back, the target is 1:1; the mirror under the low buys the put. "
             "New trades start only until 11:15, an open one waits for its stop or target; after a target the day is done, after a stop a new setup may be taken.",
       filled="The video trades Bank Nifty: played on NIFTY; it gives no number of points that would have to be scaled. It names no option: the ATM option of this week is bought. A break is a 1-minute close beyond the line. "
              "The 'small buffer' of the stop is 2 points, and the stop is at least 10 NIFTY points away. A way back that would need a stop of more than 40 points counts as a failed break. At most three trades a day; "
              "a trade still open at 15:15 is closed. The trader calls the setup rare, one or two days a week.")
def _(D, Q):
    hi, lo = P.first_range(D, 60); out = []
    if D.upto < 61 or not hi > lo: return []
    for s, lv in ((1, hi), (-1, lo)):
        x, y, c = (D.H, D.L, D.C) if s > 0 else (-D.L, -D.H, -D.C); L = s * lv; top = low = None        # in the trade's direction: farthest price since the break, end of the way back
        for q in range(60, 120):
            if c[q] != c[q]: continue
            if top is None:
                if c[q] > L: top = float(x[q])
            elif low is None:
                top = max(top, float(x[q]))
                if y[q] <= L: low = float(y[q])                                        # it has come back and touched the level
            else:
                low = min(low, float(y[q]))
                if top - low + Q["buf"] > Q["most"]: top = low = None; continue        # too far back: the break has failed
                if x[q] > top:
                    d = max(top - low + Q["buf"], Q["least"]); st, ref = s * (top - d), s * top
                    if _clear(D, s, q, st, ref + s * d): out.append(I(D, s, q, st, rr=1.0, ref=ref, end_on_tgt=True, tag="first hour broken, retested"))
                    top, low = float(x[q]), None
    return _order(out)


skip("R2-254", "The same lesson as R2-112 in Hindi, step for step and with the same worked example (1-hour order block, 5-minute change of character, entry at the new block, half at 1:2, "
               "the rest at the last 1-hour high): that strategy is already there.")
