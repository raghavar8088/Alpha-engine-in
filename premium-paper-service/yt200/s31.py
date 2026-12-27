"""Coder 31: R2-058 R2-063 R2-093 R2-127 R2-132 R2-133 R2-136-2 (the first candle's colour with a Fibonacci pullback, the lines of the last two days, the
put-call ratio at a level, order blocks, intrinsic-value levels on a premium chart, VWAP bounces, low-volume breaks of the first 15 minutes)."""
import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, candle, daily_ind, vwap_arr


def _turn(H, i, lv, s):
    """candle i came to the level from side s of it (the close before was there), touched it and closed back in direction s"""
    return s * (H.c[i - 1] - lv) > 0 and P.rejection(H, i, lv, s)


@strat("R2-058", "First candle's colour, entry at the 50% or 61.8% Fibonacci pullback", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", fibs=(.5, .618), least=30.0, rr_t=2.0),
       notes="The colour of NIFTY's first 5-minute candle gives the side for the day: green only calls, red only puts. A Fibonacci is drawn over the day's move so far, on a green day from its low to "
             "its high. When the price has come back to the 50% or the 61.8% level of that move and a candle closes green from there, the ATM call is bought. On a red day the mirror "
             "buys the put. There are at most two entries a day, the second only if the first one did not win.",
       filled="The video is a short piece of a live class: the Fibonacci level, the chart time, the stop and the target are only on the screen and never spoken. Ours are the two usual pullback levels, 50% and "
              "61.8%, 5-minute candles, a stop just behind the signal candle (10 to 40 NIFTY points) and a target of twice that. The trader draws 'from the high to the low' without saying which "
              "ones: here they are the ends of the day's move so far, once it is 30 points long. The video names no option: the ATM option of this week is bought. Entries 9:20 "
              "to 14:45, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; out = []
    s = P.color(H, a) if np.isfinite(H.c[a]) else 0
    if not s: return out
    far, near = (H.h, H.l) if s > 0 else (H.l, H.h)
    for i in H.today("09:20", "14:45"):
        t = a + int(np.nanargmax(s * far[a:i])); top = float(far[t]); base = s * float(np.nanmin(s * near[a:t + 1]))      # the move made before this candle
        if s * (top - base) < Q["least"]: continue
        f = next((f for f in Q["fibs"] if _turn(H, i, P.fib(base, top, f), s)), None)
        if f is None: continue
        m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, near[i]), rr=Q["rr_t"], max_wins=1, tag=f"{'green' if s > 0 else 'red'} first candle, {100 * f:.1f}% pullback"))
    return out


def _lines(D, tol=.0006):
    """the high, low and close of yesterday and of the day before: [(price, their names)]; lines closer together than tol are one"""
    L = sorted((float(v), f"{w} {n}") for k, w in ((1, "yesterday's"), (2, "the day before's")) for n, v in zip(("high", "low", "close"), D.daily(k)[1:4]) if v == v); out = []
    for v, n in L:
        if out and v - out[-1][0][-1] <= tol * v: out[-1][0].append(v); out[-1][1].append(n)
        else: out.append(([v], [n]))
    return [(float(np.mean(v)), n) for v, n in out]


@strat("R2-063", "High, low and close of the last two days: break or hold of the line", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="Lines are drawn at the high, low and close of yesterday and of the day before. On 5-minute NIFTY candles: a close above a day's high buys the ATM call, a close below a day's low buys the "
             "put. At a day's close both count: held as support or broken upwards is a call, broken downwards or held as resistance a put. Any line that is touched and holds is traded from in "
             "the same way. The stop lies just behind the line, the target is the next line.",
       filled="No stop is given: it lies behind the line, 10 to 40 NIFTY points from the price. The target is the next of the six lines that is at least as far away as the stop; beyond the last line it is "
              "twice the risk. Of the charts shown (5 minutes, 1 hour, 1 day) the 5-minute one is used. The candle that decides is ours: a close beyond the line, or a touch and a close back in the "
              "trade's direction. Lines closer together than 0.06% count as one. A second, short-term trade after a flat open, to the end of yesterday's last candle, is put off to another video and is "
              "left out. The video names no option: the ATM option of this week is bought, twice a day at most, from 9:20 to 14:45.")
def _(D, Q):
    H = P.hist(D, 5); L = _lines(D); out = []
    for i in H.today("09:20", "14:45"):
        c, p, w = H.c[i], H.c[i - 1], []
        for lv, n in L:
            up, dn = any(not x.endswith("low") for x in n), any(not x.endswith("high") for x in n)      # a high is broken upwards, a low downwards, a close both ways
            if c > lv >= p and up: w.append((abs(c - lv), 1, lv, n[0] + " broken upwards"))
            elif c < lv <= p and dn: w.append((abs(c - lv), -1, lv, n[0] + " broken downwards"))
            elif _turn(H, i, lv, 1): w.append((abs(c - lv), 1, lv, n[0] + " held as support"))
            elif _turn(H, i, lv, -1): w.append((abs(c - lv), -1, lv, n[0] + " held as resistance"))
        if not w: continue
        _, s, lv, what = min(w); m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, lv); r = abs(c - st); t = [v for v, _ in L if s * (v - c) >= r]
        out.append(I(D, s, m, st, tgt=(min(t) if s > 0 else max(t)) if t else None, rr=Q["rr_t"], tag=what))
    return out


def _pcr(D, width=10):
    """open puts per open call of this week's options over ATM +- width strikes at the end of every minute [375] (the values of P.pcr, read
    straight from the recorded open interest: D.opt would work out every contract's candles first)"""
    if "s31pcr" not in D._oc:
        ks = np.array(D.strikes()); z = np.zeros((2, len(ks), 375))
        for a, cp in enumerate("CP"):
            for b, K in enumerate(ks):
                o = D.tape.q.get((D.near, float(K), cp))
                if o is not None: z[a, b] = np.nan_to_num(E.ffill(o[1:376, 3]))
        with np.errstate(invalid="ignore", divide="ignore"):
            w = abs(ks[:, None] - np.floor(D.Cf / 50 + .5) * 50) <= 50 * width; c, p = (z[0] * w).sum(0), (z[1] * w).sum(0); D._oc["s31pcr"] = np.where(c > 0, p / c, np.nan)
    return D._oc["s31pcr"]


@strat("R2-093", "Put-call ratio too low or too high, then a turn at support or resistance", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", days_=60, run=10.0, rr_t=2.0),
       notes="The put-call ratio only says when NIFTY is oversold or overbought; the entry comes from the price. In a neutral market a ratio of 0.75 or less is a bullish sign (0.6 a very strong one): when "
             "NIFTY comes to a support and a 5-minute candle closes green from it, the ATM call is bought. At 1.4 or more, a red candle turned back at a resistance buys the put. In a strong bull "
             "run 1.2 already counts as oversold and only 1.75 as overbought; in a strong bear market 1.0 counts as overbought and only 0.4 as oversold. In between there is no trade.",
       filled="The trader divides the totals of NSE's whole option chain; here the open contracts of this week's options are counted, ten strikes each side of the money. How to tell the kind of market is not "
              "said: a strong bull run is 10% or more gained in 60 sessions, a strong bear market 10% or more lost. The two trades described have a ratio of about 0.6 and of 1.5 to 1.6; the limits "
              "used, 0.75 and 1.4, are where the trader's table begins to speak of a sign. For the bull run no overbought number is given: the table's 'very overbought' 1.75 is used. Supports and resistances are yesterday's high, low and close, the turning "
              "points of the last days and round hundreds. The stop (behind the candle at the level, 10 to 40 points), the target (twice that) and the 5-minute chart are ours. The video says futures or "
              "options but no strike: the ATM option of this week, twice a day at most, 9:20 to 14:45.")
def _(D, Q):
    H = P.hist(D, 5); d = D.daily_series(Q["days_"])[:, 3]; g = 100 * (d[-1] / d[0] - 1) if len(d) == Q["days_"] else 0.0; out = []
    kind, low, high = ("bull run", 1.2, 1.75) if g >= Q["run"] else ("bear market", .4, 1.0) if g <= -Q["run"] else ("neutral market", .75, 1.4)
    pc, Z, S = _pcr(D), P.hist(D, 15, 4), {}
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); r = float(pc[m]); s = 1 if r <= low else -1 if r >= high else 0
        if not s or s not in (P.color(H, i), P.pin(H, i)): continue
        k = (P.at(Z, m), round(D.Cf[m] / 100), m >= 14)                       # the levels only change with these
        if k not in S: S[k] = P.sr(D, m)
        w = [v for v in S[k] if _turn(H, i, v, s)]
        if w: out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], tag=f"ratio {r:.2f}, {kind}, turn at {min(w, key=lambda v: abs(v - H.c[i])):.0f}"))
    return out


def _blocks(H, s, big):
    """order blocks on side s: [(low, high, index of the candle that broke the structure, index of the first close through the block)]"""
    key = ("s31ob", s, big)
    if key not in H._c:
        out = []; r, b = H.h - H.l, s * (H.c - H.o); H.atr(0)
        with np.errstate(invalid="ignore"): ok = (r > 0) & (b >= .6 * r) & (r >= big * np.concatenate([[np.inf], H._c[("tr", 14)][:-1]]))
        for q in np.flatnonzero(ok).tolist():
            if q < 18 or P.bos(H, q, s) is None: continue                                                                 # small candles do not count
            a = q - 1 if ok[q - 1] else q                                                                                 # one big candle, or two together
            if not any(P.structure(H, x) for x in range(a - 1, max(a - 13, 4), -1)): continue                             # no trend that could go on or change
            w, j = H.atr(a - 1), a - 1
            while j > a - 6 and P.rng(H, j) < w: j -= 1
            if a - 1 - j < 2: j = next((x for x in range(a - 1, a - 6, -1) if P.color(H, x) == -s), a - 1); k = j + 1      # the last opposite candle alone
            else: j, k = j + 1, a                                                                                         # the whole small range
            lo, hi = float(np.nanmin(H.l[j:k])), float(np.nanmax(H.h[j:k]))
            with np.errstate(invalid="ignore"): f = np.flatnonzero(H.c[q + 1:] < lo if s > 0 else H.c[q + 1:] > hi)
            out.append((lo, hi, q, q + 1 + int(f[0]) if len(f) else 10 ** 9))
        H._c[key] = out
    return H._c[key]


@strat("R2-127", "Return to an order block after a big candle broke the structure", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", big=1.5, look=150, rr_t=2.0),
       notes="5-minute NIFTY. In a trend of at least two higher highs and higher lows (or two lower ones) a big candle, or two in a row, closes beyond the last swing high or low: with the trend a break of "
             "structure, against it a change of character. The high and low of the last opposite candle before that move, or of the whole small range there, are marked. When the price comes back into "
             "that block and a candle closes out of it again in the direction of the break, the ATM call is bought at a bullish block, the put at a bearish one. The stop lies behind the block, "
             "the target is the swing high (low) made since the break. A block counts until a candle closes through it.",
       filled="No stop, no entry candle and no chart time are spoken: ours are a stop behind the far side of the block (10 to 40 NIFTY points), the candle that closes back out of it, and 5-minute candles. "
              "'Big' is a range of at least 1.5 times the average of the 14 candles before, with a body of 60% or more. The trend must have stood within the last hour before the break; a small range is "
              "two to five small candles. That the price 'usually reaches the swing high or low' is the trader's remark and used as the target; if it is nearer than the stop, twice the risk. A "
              "block is forgotten after 150 candles (two days). The fair value gap is only named as an extra confirmation and not asked for, and a broken block is not traded from the other side. The video "
              "names no option: the ATM option of this week is bought, twice a day at most.")
def _(D, Q):
    H = P.hist(D, 5); Z = {s: _blocks(H, s, Q["big"]) for s in (1, -1)}; out = []
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            b = next(((lo, hi, q) for lo, hi, q, dead in reversed(Z[s]) if i - Q["look"] <= q < i < dead and P.rejection(H, i, hi if s > 0 else lo, s)), None)
            if b is None: continue
            lo, hi, q = b; m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, lo if s > 0 else hi); t = float(np.nanmax(H.h[q:i + 1]) if s > 0 else np.nanmin(H.l[q:i + 1]))
            out.append(I(D, s, m, st, tgt=t if s * (t - c) >= abs(c - st) else None, rr=Q["rr_t"], tag=f"back at the block {lo:.0f} to {hi:.0f}"))
    return out


@strat("R2-132", "First candle's intrinsic value as support or break on a premium chart", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", itm=200, same=8.0, rr_t=2.0),
       notes="NIFTY's first 5-minute candle picks a premium chart: if it closed nearer its low, a call about 200 points in the money, if nearer its high, such a put. Two lines are drawn on it, the intrinsic "
             "value of that strike at the candle's close and at its low (put: high). If the premium comes down to the close line and turns up from it, NIFTY should not stay beyond that close: that "
             "side is bought. If it closes under the lower line, NIFTY should stay beyond the candle's low (put: high): the other side is bought, also when the premium comes back to "
             "the line from below and is turned away. The trade ends when the premium closes beyond the other line, for then the reading is wrong.",
       filled="The trader only reads where NIFTY can stay and names no order, stop or target; the trades are ours. Bought is the ATM option of this week, with a stop behind NIFTY's own signal candle (10 to 40 "
              "points), a target of twice that and the exit when the reading fails. Any strike with intrinsic value may be read: ours is the round hundred nearest to 200 points in the money, as in their "
              "examples (23,600 put and 22,900 call; the third was 150 points in). When high and low are about equally far from the close (within 8 points) they allow either chart: both are read "
              "and the first signal counts. In that example they also mark the candle's high on the call chart; this third line is left out. Far from the expiry day the premium holds more time value, so "
              "the lines are reached later or not at all. 5-minute premium candles, two trades a day, 9:20 to 14:45.")
def _(D, Q):
    f = candle(D, "09:15", 5); N = D.bars(5); out = []
    if f is None: return out
    d = (f["c"] - f["l"]) - (f["h"] - f["c"])                                  # below 0: the close is nearer the low
    for t in (1, -1) if abs(d) <= Q["same"] else (1,) if d < 0 else (-1,):
        K = int(round((f["c"] - t * Q["itm"]) / 100)) * 100; G = P.opt_chart(D, t, K, 0, 5, 0)
        if G is None: continue
        A, B = t * (f["c"] - K), t * ((f["l"] if t > 0 else f["h"]) - K); p = float(G.c[0]); under = p < B; name = f"{K} {'call' if t > 0 else 'put'}"
        ex = {1: np.zeros(375, bool), -1: np.zeros(375, bool)}
        with np.errstate(invalid="ignore"): ex[t][G.m[G.c < B]] = True; ex[-t][G.m[G.c > A]] = True
        for i in G.today("09:20", "14:45"):
            c, m, s, why = float(G.c[i]), int(G.m[i]), 0, ""
            if c < B <= p: s, why = -t, f"{name} broke {B:.0f}"
            elif p > A and P.rejection(G, i, A, 1): s, why = t, f"{name} held {A:.0f}"
            elif under and P.rejection(G, i, B, -1): s, why = -t, f"{name} turned away at {B:.0f}"
            under = c < B or (under and c <= A); p = c
            if s and np.isfinite(N.c[i]): out.append(I(D, s, m, P.stop_by(D, s, m, N.l[i] if s > 0 else N.h[i]), rr=Q["rr_t"], sig=ex[s], tag=why))
    return sorted(out, key=lambda it: it["m"])


@strat("R2-133", "Bounce at VWAP with the daily trend, 5-minute candle checked on 15 minutes", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", tol=.0003, rr_t=2.0),
       notes="Only with the daily trend: in an uptrend calls, in a downtrend puts. After NIFTY has stood clear above VWAP it comes back to it, and a green 5-minute candle closes above the line again. Then the "
             "15-minute candle that holds this bounce must close above VWAP too; the ATM call is bought at its close. A breakdown through VWAP against the daily trend is never sold. In a "
             "downtrend the mirror buys the put. Stop behind the low of the dip, target twice that.",
       filled="No stop, exit or strike is given: the stop (10 to 40 NIFTY points), the 1:2 target, the ATM option of this week, two trades a day and 9:20 to 14:45 are ours. The daily trend is judged from the "
              "chart by eye: here yesterday's close above a rising 20-day EMA (below a falling one); in between there is no trade. The put side is ours: the trader only says to keep to the overall trend and "
              "not to short in an uptrend. VWAP is read on NIFTY futures in the video, which we do not record: NIFTY's own average price of the day stands in. 'Clear' means a whole candle away from "
              "the line. Hourly candles are only named for those who do not look at the daily chart.")
def _(D, Q):
    e, e1, c = daily_ind(D, "ema", 20, 1), daily_ind(D, "ema", 20, 2), D.PC; s = 1 if c > e > e1 else -1 if c < e < e1 else 0; out = []
    if not s: return out
    H = P.hist(D, 5); vw = vwap_arr(D); B = D.bars(15); end = T("14:45"); clear, dip = False, None
    near = H.l if s > 0 else H.h
    for i in H.today("09:15", "14:45"):
        m = int(H.m[i]); v = float(vw[m])
        if s * (near[i] - v) > Q["tol"] * v: clear, dip = True, None; continue
        dip = float(near[i]) if dip is None else s * min(s * dip, s * float(near[i]))
        if not clear or s * (H.c[i] - v) <= 0 or P.color(H, i) != s: continue
        q = m // 15; x = int(B.e[q])                                          # the 15-minute candle the bounce belongs to
        if x > end or not np.isfinite(B.c[q]) or s * (B.c[q] - vw[x]) <= 0: continue
        w = near[i:H.off + (x + 1) // 5]; out.append(I(D, s, x, P.stop_by(D, s, x, s * min(s * dip, float(np.nanmin(s * w)))), rr=Q["rr_t"], tag="bounce at VWAP")); clear = False
    return out


@strat("R2-136-2", "Break of the first 15 minutes on low volume fades back inside", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", rr_t=2.0),
       notes="NIFTY's high and low from 9:15 to 9:30 are marked. When a 5-minute candle breaks the high on less volume than the candle before it, a reversal is expected: as soon as a candle closes back under "
             "the high the ATM put is bought. The mirror at the low buys the call. If the price goes on beyond the line on rising volume instead, it is a real break and there is no trade. Stop behind "
             "the end of the failed break, target twice that. Such failed breaks are the mark of a sideways day, so there are no more than two trades.",
       filled="Only the high side is shown; the trader names 'high or low', so the low is its mirror. The entry candle, stop, target and strike are not given: the first close back inside the range, a stop of 10 to "
              "40 NIFTY points, 1:2 and the ATM option of this week. NIFTY has no volume of its own: the contracts traded in this week's options near the money are counted. The breaking candle's "
              "chart time is not said: 5 minutes. 'Two or three such breaks mean a sideways day' is a remark and not asked for before a trade. The bias from a big first 5-minute candle belongs to the video's "
              "other rule, the breakout on high volume, and is left out here. Entries until 14:45, out at 15:15.")
def _(D, Q):
    hi, lo = P.first_range(D, 15); B = D.bars(5); v = P.vol_bars(D, 5); end = T("14:45"); out = []
    for s, lv in ((-1, hi), (1, lo)):
        far = B.h if s < 0 else B.l; p, wait = B.c[2], None                   # wait: the farthest point of a break on low volume
        for j in range(3, B.n):
            if not np.isfinite(B.c[j]): continue
            m, c = int(B.e[j]), float(B.c[j])
            if m > end: break
            beyond, more = s * (far[j] - lv) < 0, v[j] > v[j - 1]
            if beyond and s * (p - lv) >= 0: wait = float(far[j]) if v[j] < v[j - 1] else None
            elif wait is not None: wait = None if more and s * (c - lv) < 0 else s * min(s * wait, s * float(far[j]))
            if wait is not None and s * (c - lv) > 0:
                out.append(I(D, s, m, P.stop_by(D, s, m, wait), rr=Q["rr_t"], tag=f"low-volume break of the 15-minute {'high' if s < 0 else 'low'}")); wait = None
            p = c
    return sorted(out, key=lambda it: it["m"])
