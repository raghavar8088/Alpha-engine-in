"""Coder 1: R1-171 R1-172 R1-179 R1-182 R1-185 R1-189 R1-193 R1-194 R1-203 (trend lines on Heikin Ashi candles, average stacks, turn candles, the first
hour, Bollinger midline, SSL channel, RSI turns, third swings)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, opt_intent, sig_from, candle, vwap_arr


# ------------------------------------------------------------------------------------------------------ R1-171
@strat("R1-171", "Three Supertrends on Heikin Ashi candles, out when two of them are lost", "buy",
       P=dict(maxn=2, t0="09:19", t1="14:45", sl=.005, sets=((7, 3), (14, 2), (21, 1))),
       notes="5-minute NIFTY drawn as Heikin Ashi candles with three Supertrends on them. A candle that closes above all three, when the one before had not, buys the "
             "ATM call; one that closes below all three buys the ATM put. The trade is left when a candle closes on the wrong side of any two of the three "
             "lines, or when NIFTY is 0.5% against the entry. There is no target.",
       filled="The video names no option: the ATM option is bought. It is a futures rule, and the trader advises against using it for buying options. The three "
              "settings are only shown on the screen and garbled in the captions, where 7 and 3 can still be made out: read as 7/3, 14/2 and 21/1. Ours: this "
              "week's expiry, signals from the first candle's close (9:20) to 14:45, two trades a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5, 4); o, h, l, c = E.heikin(H.o, H.h, H.l, H.c); L = np.array([E.supertrend(h, l, c, n, float(k))[0] for n, k in Q["sets"]]); a = H.off
    with np.errstate(invalid="ignore"): up, dn = (c > L).sum(0), (c < L).sum(0)
    ex = {1: sig_from(D, 5, dn[a:] >= 2), -1: sig_from(D, 5, up[a:] >= 2)}; out = []
    for i in H.today("09:19", "14:45"):
        for s, n in ((1, up), (-1, dn)):
            if n[i] == 3 and n[i - 1] < 3:
                m = int(H.m[i]); out.append(I(D, s, m, float(D.Cf[m]) * (1 - s * Q["sl"]), sig=ex[s], tag="beyond all three Supertrends"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-172
def _stack(C):
    """+1 where the 4, 11 and 18 EMA stand in that order from the top, -1 the other way round, else 0"""
    a, b, c = (C.ind("ema", n) for n in (4, 11, 18))
    with np.errstate(invalid="ignore"): return np.where((a > b) & (b > c), 1, np.where((a < b) & (b < c), -1, 0))


@strat("R1-172", "4, 11 and 18 EMA in order on NIFTY and on both ATM option charts", "buy",
       P=dict(strike="sig", maxn=2, t0="09:19", t1="14:45"),
       notes="5-minute charts of NIFTY, the ATM call and the ATM put with the 4, 11 and 18 EMA. When NIFTY's averages fall into order (4 above 11 above 18: up; the reverse: "
             "down) the ATM strike of that moment is fixed. The call is bought at the first candle at which NIFTY and the call chart both show the rising order and "
             "the put chart the falling one, also if an option chart confirms later; the put is bought on the mirror. It is held until a candle of the bought "
             "option closes below its own 18 EMA, which moves up with the price and is the only stop. No target.",
       filled="The expiry is not stated: this week's. If NIFTY's order stands since yesterday, the strike is that of 9:20. The trader likes Wednesday and Friday best "
              "for buying; as this is a preference and not a ban, every day is traded. Booking part way, which they allow, has no rule and is left out. A signal "
              "whose candle already closes under the 18 EMA is not taken. Ours: signals from 9:20 to 14:45, two trades a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); N = _stack(H); out = []; K = None; charts = {}
    def order(q, k):
        """the put or call chart of strike k, and its order at every candle"""
        if (q, k) not in charts: C = P.opt_chart(D, q, k, 0, 5); charts[q, k] = (C, None if C is None else _stack(C))
        return charts[q, k]
    def agree(j, s, k):
        """NIFTY's candle j: its own order is s, the call chart's s and the put chart's -s"""
        if N[j] != s: return False
        for q in (1, -1):
            C, S = order(q, k); x = -1 if C is None else C.off + j - H.off
            if x < 0 or S[x] != q * s: return False
        return True
    for i in H.today("09:15", "14:45"):
        s, m = int(N[i]), int(H.m[i])
        if K is None or s != N[i - 1]: K = D.atm(m)                            # a new order, or the day's first look: the strike is fixed here
        if not s or not agree(i, s, K) or agree(i - 1, s, K): continue
        B = order(s, K)[0]; e = B.ind("ema", 18); j = B.off + i - H.off
        if not B.c[j] >= e[j]: continue
        with np.errstate(invalid="ignore"): below = B.c[B.off:] < e[B.off:]
        ex = np.zeros(375, bool); ex[B.m[B.off:][below]] = True; out.append(opt_intent(s, m, K, 0, sig=ex, tag="three charts in order"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-179
def _ends(D, m, s, stop, tgt):
    """when NIFTY's stop or target ends a trade signalled at minute m: (minute, "stop" or "target"); (None, "") while neither was reached"""
    h, l = D.H[m + 1:], D.L[m + 1:]
    with np.errstate(invalid="ignore"): a, b = np.flatnonzero(l <= stop if s > 0 else h >= stop), np.flatnonzero(h >= tgt if s > 0 else l <= tgt)
    i, j = int(a[0]) if len(a) else 999, int(b[0]) if len(b) else 999
    return (None, "") if min(i, j) == 999 else (m + 1 + min(i, j), "stop" if i <= j else "target")


def _open_at(D, s, m, lv, far, rr, **kw):
    """buy side s at the break of lv, stop 1 point beyond the candle's other end `far`, target rr x that risk -> (intent, stop, target); None if NIFTY has
    already run past one of them"""
    stop = far - s; tgt = lv + s * rr * abs(lv - stop); c = float(D.Cf[m])
    return (I(D, s, m, stop, tgt=tgt, ref=lv, **kw), stop, tgt) if s * (c - stop) >= 2 and s * (tgt - c) >= 1 else None


@strat("R1-179", "Turn candle clear of the 9 SMA, with a counter trade when it fails", "buy",
       P=dict(maxn=8, t0="09:20", t1="14:45", rr_t=2.0, signals=4),
       notes="5-minute NIFTY with its 9-candle simple average. After a fall, a green candle that lies wholly under the average, wicks included, and has traded below the "
             "low of the red candle right before it is the signal: the ATM call is bought when the next candle passes its high, with the stop just under its low "
             "and a target of twice the risk. The mirror above the average (a red candle that went over the green one's high) buys the put. If such a trade is "
             "stopped out, the opposite option is bought at once, with the stop at the other end of the same candle and again twice the risk as the target.",
       filled="The trader does not say whether the index or the option chart is read: NIFTY's own. They speak of a target of at least 1:2: 1:2 is used. They count three or "
              "four signals a day: at most four are taken, and their counter trades come on top. A counter trade gets no second counter trade. Strike (ATM), expiry "
              "(this week's) and hours (9:20 to 14:45, out at 15:15) are ours.")
def _(D, Q):
    H = P.hist(D, 5); a = H.ind("sma", 9); out = []; free = n = 0
    for i in H.today("09:20", "14:40"):
        s = P.color(H, i)
        if not s or P.color(H, i - 1) != -s or not (H.h[i] < a[i] and H.l[i] < H.l[i - 1] if s > 0 else H.l[i] > a[i] and H.h[i] > H.h[i - 1]): continue
        lv, far = (float(H.h[i]), float(H.l[i])) if s > 0 else (float(H.l[i]), float(H.h[i])); e = int(H.m[i])
        m = next((q for q in range(e + 1, e + 6) if (D.H[q] > lv if s > 0 else D.L[q] < lv)), None)
        if m is None or m < free or n >= Q["signals"]: continue               # not passed by the next candle, or a trade is still open
        x = _open_at(D, s, m, lv, far, Q["rr_t"], tag="turn candle")
        if x is None: continue
        out.append(x[0]); n += 1; q, how = _ends(D, m, s, x[1], x[2]); free = 999 if q is None else q
        if how != "stop" or q > T("14:45"): continue
        y = _open_at(D, -s, q, far, lv, Q["rr_t"], after="stop", tag="counter trade")
        if y is not None: out.append(y[0]); q, how = _ends(D, q, -s, y[1], y[2]); free = 999 if q is None else q
    return out


# ------------------------------------------------------------------------------------------------------ R1-182
@strat("R1-182", "Engulfing candle on its side of VWAP, 9 and 21 EMA in order, 1-minute", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=3.0, wait=5, look=30, cross=4),
       notes="1-minute NIFTY with VWAP, the 9 and the 21 EMA. Above VWAP and with the 9 EMA at or above the 21, a strong green candle that closes above the high of the red "
             "candle right before it buys the ATM call at its close, stop just under that candle. Below VWAP and with the 9 EMA under the 21, a strong red candle that "
             "closes below the low of the green one before it is marked, and the put is bought as the price goes under it, stop just above it. Target three times "
             "the risk. Nothing is opened from 11:00 to 13:00, nor while VWAP and the two averages keep crossing each other.",
       filled="NIFTY has no volume: the average of (high + low + close) / 3 since the open stands in for VWAP. The trader uses 1 minute; the channel's description says "
              "5: the spoken word is followed. Ours: 'strong' = a body of at least 60% of the candle and a range of at least the average candle; 'keep crossing' = four or "
              "more crosses among the three lines in the last 30 minutes (one clean turn makes three); the put order waits five minutes at most; ATM strike of this week, "
              "9:20 to 14:45, three trades a day, out at 15:15. The advice to book fast has no number: the 1:3 target is the exit.")
def _(D, Q):
    H = P.hist(D, 1, 1); a = H.off; f, g = E.ema(H.c, 9), E.ema(H.c, 21); vw = vwap_arr(D); x, y = f[a:], g[a:]; out = []
    with np.errstate(invalid="ignore"): turns = sum(np.concatenate([[0], np.sign(z[1:]) * np.sign(z[:-1]) < 0]) for z in (x - y, x - vw, y - vw))
    n = np.concatenate([[0], np.cumsum(turns)]); quiet = lambda m: T("11:00") <= m < T("13:00")
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); s = P.color(H, i)
        if not s or quiet(m) or P.color(H, i - 1) != -s or not s * (H.c[i] - vw[m]) > 0 or not (f[i] >= g[i] if s > 0 else f[i] < g[i]): continue
        if not s * (H.c[i] - (H.h[i - 1] if s > 0 else H.l[i - 1])) > 0 or P.strong(H, i) != s or n[m + 1] - n[max(m + 1 - Q["look"], 0)] >= Q["cross"]: continue
        if s > 0: out.append(I(D, 1, m, float(H.l[i]) - 1, rr=Q["rr_t"], tag="engulfing candle")); continue
        lv, stop = float(H.l[i]), float(H.h[i]) + 1
        for q in range(m + 1, min(m + 1 + Q["wait"], 375)):
            if D.H[q] >= stop or quiet(q): break
            if D.L[q] < lv: out.append(I(D, -1, q, stop, rr=Q["rr_t"], ref=lv, tag="under the engulfing candle")); break
    return [it for it in out if it["s"] * (D.Cf[it["m"]] - it["istop"]) >= 2 and it["s"] * (it["itgt"] - D.Cf[it["m"]]) >= 1]


# ------------------------------------------------------------------------------------------------------ R1-185
@strat("R1-185", "First one-hour candle broken by a strong 5-minute candle, stop at its middle", "buy",
       P=dict(maxn=2, t0="10:15", t1="14:45", rr_t=2.0, body=.6, size=.6, clear=5.0, big=200.0, wait=15),
       notes="The high and low of NIFTY's first one-hour candle (9:15 to 10:15) are marked. From then on the first strong 5-minute candle that closes properly outside them "
             "is the signal, whatever weak or rejected breaks came before it. When the price then passes that candle's high (low, for a break downwards) the ATM call "
             "(put) is bought. The stop is the middle of the one-hour candle, the target twice the risk. No trade on days whose first hour spans 200 points or more, or "
             "when no strong candle closes outside.",
       filled="'Strong' and 'proper' were judged by eye. Here: a body of at least 60% of the candle, a range of at least 60% of the average candle, a close at least 5 points "
              "outside; with these numbers the examples of 1, 5 and 6 October give the candles the trader points at. The first example waits for the break of that "
              "candle's low, others enter on the candle itself: the break is waited for, 15 minutes at most and only while no 5-minute candle closes back inside. Of the "
              "three targets offered (1:1, 1:1.5, 1:2) the last is used. Ours: this week's expiry, last signal at 14:45, two trades a day, out at 15:15.")
def _(D, Q):
    B = candle(D, "09:15", 60)
    if B is None or B["h"] - B["l"] >= Q["big"]: return []
    hi, lo, mid = B["h"], B["l"], (B["h"] + B["l"]) / 2; H = P.hist(D, 5); out = []; used = 0
    for i in H.today("10:15", "14:45"):
        s = 1 if H.c[i] > hi else -1 if H.c[i] < lo else 0; edge = hi if s > 0 else lo
        if not s: used = 0; continue                                          # closed inside: the next strong candle outside counts again
        if used == s or s * (H.c[i] - edge) < Q["clear"] or P.strong(H, i, Q["body"], Q["size"]) != s: continue
        used = s; e = int(H.m[i]); lv = float(H.h[i] if s > 0 else H.l[i])
        for m in range(e + 1, min(e + 1 + Q["wait"], 375)):
            if D.H[m] > lv if s > 0 else D.L[m] < lv: out.append(I(D, s, m, mid, rr=Q["rr_t"], ref=lv, tag="first hour broken")); break
            if m % 5 == 4 and s * (D.Cf[m] - edge) <= 0: break
    return [it for it in out if it["s"] * (D.Cf[it["m"]] - mid) >= 2]


# ------------------------------------------------------------------------------------------------------ R1-189
@strat("R1-189", "Heikin Ashi close outside the Bollinger band, then over the midline, 1-minute", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.618),
       notes="1-minute NIFTY as Heikin Ashi candles with Bollinger bands (20, 2) on them. First a candle must close above the upper band; when a later candle then closes "
             "below the middle line, the ATM put is bought. The stop is the highest price since the move out of the band, the target 2.618 times that risk. The "
             "mirror, a close below the lower band and then one above the middle line, buys the ATM call. One trade at a time.",
       filled="The video names no option and no market: the ATM option of this week is bought on NIFTY's signal. It counts about 100 trades in 31 days, so three a "
              "day at most. A move out of the band counts from today's open on. Ours: hours 9:20 to 14:45, out at 15:15; an opposite signal does not close an open "
              "trade, as the video waits for the stop or the target.")
def _(D, Q):
    H = P.hist(D, 1, 1); o, h, l, c = E.heikin(H.o, H.h, H.l, H.c); lo, mid, up = E.bollinger(c, 20, 2.0); out = []; s = 0; far = 0.0
    for i in H.today("09:15", "14:45"):
        if s: far = max(far, h[i]) if s < 0 else min(far, l[i])                # s: the side waited for (-1 after a close above the upper band)
        if s and s * (c[i] - mid[i]) > 0:
            m = int(H.m[i]); it = I(D, s, m, float(far), rr=Q["rr_t"], tag="midline crossed")
            if s * (D.Cf[m] - far) >= 2: out.append(it)
            s = 0
        z = -1 if c[i] > up[i] else 1 if c[i] < lo[i] else 0
        if z and z != s: s = z; far = h[i] if z < 0 else l[i]
    return out


# ------------------------------------------------------------------------------------------------------ R1-193
def _ssl(H, n=70):
    """the SSL channel's state at each candle of a chart: +1 (green line on top) from a close above the average of the last n highs, -1 (red on top) from a
    close below the average of the last n lows, else as before; 0 while unknown"""
    a, b = E.sma(H.h, n), E.sma(H.l, n)
    with np.errstate(invalid="ignore"): z = np.where(H.c > a, 1, np.where(H.c < b, -1, 0))
    j = np.maximum.accumulate(np.where(z != 0, np.arange(len(z)), -1)); return np.where(j >= 0, z[np.maximum(j, 0)], 0)


@strat("R1-193", "SSL channel (70) turns on NIFTY, ATM call and ATM put together, 1-minute", "buy",
       P=dict(strike="sig", maxn=20, t0="09:20", t1="14:45", n=70),
       notes="1-minute charts of NIFTY, the ATM call and the ATM put, each with the SSL channel of length 70. When the green line crosses above the red one on NIFTY, the ATM "
             "strike of that moment is fixed; as soon as the call chart also has green on top and the put chart red, the call is bought. The mirror buys the put. It is "
             "held until all three charts have turned round, or until the next signal the other way; that one is then taken at the same moment, all day long. "
             "There is no stop price and no target, as taught.",
       filled="At one point the trader asks for all three charts, at another for any of them: all three are needed here, for the entry and for the exit. The earlier "
              "booking of profit is left to the viewer without a rule and is left out. A turn before 9:20 is taken from 9:20 on, if the three charts agree then. "
              "Ours: this week's expiry, no entry after 14:45, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 1, 1); S = _ssl(H, Q["n"]); a = H.off; out = []; f = np.flatnonzero(np.isfinite(H.c[a:]))
    if not len(f): return []
    last, first = min(int(f[-1]), T("14:45")), T("09:20"); turns = [j for j in range(int(f[-1]) + 1) if S[a + j - 1] == -S[a + j] != 0] if a else []
    for j, end in zip(turns, turns[1:] + [int(f[-1]) + 1]):
        s, K = int(S[a + j]), D.atm(j); C = [P.opt_chart(D, q, K, 0, 1) for q in (1, -1)]
        if C[0] is None or C[1] is None: continue
        c, p = (_ssl(X, Q["n"])[X.off:] for X in C); m = next((q for q in range(max(j, first), min(end, last + 1)) if c[q] == s and p[q] == -s), None)
        if m is None: continue
        for it in out:                                                        # the earlier trade ends where the opposite one begins
            if it["s"] == -s: it["sig"][m] = True
        out.append(opt_intent(s, m, K, 0, sig=(S[a:] == -s) & (c == -s) & (p == s), tag="three charts turned"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-194
@strat("R1-194", "RSI turns from 70 or 30 through its own 9 EMA, premium just above VWAP", "buy",
       P=dict(strike="sig", maxn=2, t0="09:19", t1="14:45", rr_t=2.0, top=70.0, low=30.0, near=.10),
       notes="5-minute NIFTY with RSI (9) and the 9 EMA of that RSI. When the RSI has been at 70 or higher and then crosses below its average, the put of the ATM strike "
             "of that moment is watched; when it has been at 30 or lower and crosses above, the call. The option is bought at the first candle that closes above the "
             "option's own VWAP, not more than 10% over it, while the RSI on the option's chart is above its average too. If NIFTY's RSI crosses back first, there is "
             "no trade. The stop lies beyond NIFTY's candles of the turn, 10 to 40 points away, the target is twice the risk.",
       filled="Stop, target and hours are not stated: the stop beyond the signal candles, 1:2, signals from 9:20 to 14:45, two trades a day and out at 15:15 are ours. The "
              "trader speaks of 70 to 80 at the top and of 20 to 25, later 20 to 30, at the bottom: 70 and 30 are used. 'Near VWAP' has no number: at most 10% above it. "
              "They read 5 minutes instead of 15 because India VIX was low (10.7): 5 minutes are used at any VIX. The earlier entry for risk takers, without the "
              "VWAP check, is left out. This week's expiry.")
def _(D, Q):
    H = P.hist(D, 5); r = H.ind("rsi", 9); e = E.ema(r, 9); out = []; days = H.today("09:15", "14:45")
    for i in days:
        s = P.cross(r, e, i); j = i - 1
        if not s: continue
        while j > 0 and s * (r[j] - e[j]) <= 0: j -= 1                        # back to where the RSI went over to the other side of its average
        if not (r[j + 1:i].min() <= Q["low"] if s > 0 else r[j + 1:i].max() >= Q["top"]): continue
        K = D.atm(int(H.m[i])); C = P.opt_chart(D, s, K, 0, 5)
        if C is None: continue
        v, q = C.ind("vwap"), C.ind("rsi", 9); g = E.ema(q, 9)
        for k in range(i, days[-1] + 1):
            if not s * (r[k] - e[k]) > 0: break
            x = C.off + k - H.off
            if v[x] < C.c[x] <= v[x] * (1 + Q["near"]) and q[x] > g[x]:
                m = int(H.m[k]); st = P.stop_by(D, s, m, float(H.l[i:k + 1].min() if s > 0 else H.h[i:k + 1].max()))
                out.append(I(D, s, m, st, rr=Q["rr_t"], K=K, e=0, tag="RSI turn, premium over VWAP")); break
    return out


# ------------------------------------------------------------------------------------------------------ R1-203
@strat("R1-203", "Reversal at the third swing low or swing high of the day, 5-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=3.0),
       notes="5-minute NIFTY. A swing low is three candles of which the middle one has the lowest low, a swing high three of which the middle one has the highest high; colours "
             "do not matter. When the third candle of the day's third swing low, or of any later one, closes, the ATM call is bought with the stop just under that "
             "low. After the third swing high, or any later one, the ATM put is bought with the stop just above that high. The target is three times the risk.",
       filled="Where the count starts is not said: here at the day's first candle, for lows and highs apart, as the method is meant for one day only. The three swings "
              "may rise, fall or stand level, as in the trader's drawings. Of 1:3 and 1:4 the first is used. A candle that is a swing low and a swing high at once is "
              "counted but not traded. Ours: entry at the close of the third candle, ATM strike of this week, 9:20 to 14:45, two trades a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); out = []; n = {1: 0, -1: 0}
    for i in H.today("09:15", "14:45"):
        j = i - 1
        if j - 1 < H.off: continue
        low, high = bool(H.l[j] < min(H.l[j - 1], H.l[i])), bool(H.h[j] > max(H.h[j - 1], H.h[i])); n[1] += low; n[-1] += high
        if low == high: continue
        s = 1 if low else -1; m = int(H.m[i]); stop = float(H.l[j]) - 1 if low else float(H.h[j]) + 1
        if n[s] >= 3 and s * (D.Cf[m] - stop) >= 2: out.append(I(D, s, m, stop, rr=Q["rr_t"], tag=f"swing {'low' if low else 'high'} no. {n[s]}"))
    return out
