"""R1-064 R1-082 R1-090-1: the first 15-minute candle with two EMAs and Supertrend, the 1-minute 15 EMA cross candle, and the 5-minute Bollinger Band breakout."""
import numpy as np

from yt200.kit import strat, T, I, sig_from


def _win(txt):
    """'HH:MM-HH:MM' -> (a, b) minutes, or None for ''"""
    if not txt: return None
    a, b = txt.split("-"); return T(a), T(b)


# ------------------------------------------------------------------------------------------------------------- R1-064
def _r064(D, Q):
    """The first tf-minute candle's high / low are the trigger levels; a break is traded only on the side where the 10/20 EMA
    state and the Supertrend colour (last complete tf candle before the break minute) agree. One trade per side a day."""
    tf = Q["tf"]; B = D.bars(tf)
    if B.n < 2 or not np.isfinite(B.c[0]): return []
    hi, lo, e0 = float(B.h[0]), float(B.l[0]), int(B.e[0])
    f = D.ind("ema", tf, Q["fast"]); sl = D.ind("ema", tf, Q["slow"]); dr = D.ind("st", tf, Q["st_n"], Q["st_k"])[1]
    with np.errstate(invalid="ignore"):
        bull = (f > sl) & (dr > 0); bear = (f < sl) & (dr < 0)
    t1 = min(T(Q["last"]), 373); qw = _win(Q["quiet"]); out = []
    for s in (1, -1):
        trig = hi + Q["buf"] if s > 0 else lo - Q["buf"]; ok = bull if s > 0 else bear
        X = D.H if s > 0 else D.L
        for m in range(e0 + 1, t1 + 1):
            px = X[m]
            if not np.isfinite(px) or s * (px - trig) <= 0: continue
            if s * (D.Cf[m - 1] - trig) > 0: continue                   # already beyond: not a fresh break
            if qw and qw[0] <= m < qw[1]: continue
            j = B.at(m - 1)                                             # the indicators as known before this minute traded
            if j < 0 or not ok[j]: continue
            stop = lo if s > 0 else hi; R = s * (trig - stop)
            if Q["far"] and R > Q["far"] and j >= 1:                    # stop too far: the candle before the entry candle
                alt = float(B.l[j]) if s > 0 else float(B.h[j])
                if np.isfinite(alt) and s * (trig - alt) > 0: stop = alt
            out.append(I(D, s, m, stop, rr=Q["rr_t"], ref=trig)); break
    return sorted(out, key=lambda x: x["m"])


@strat("R1-064", "First 15-minute candle break with 10/20 EMA cross and Supertrend", "buy",
       P=dict(maxn=2, tf=15, fast=10, slow=20, st_n=10, st_k=3.0, buf=2.0, rr_t=2.0, far=None, quiet="", last="14:30"),
       notes="15-minute NIFTY with the 10 and 20 EMA and Supertrend. The day's first candle (9:15 to 9:30) is not traded; its high and low are the levels. With the "
             "10 EMA above the 20 and Supertrend green, the ATM call is bought when NIFTY trades 2 points above the high; with the 10 EMA below the 20 and "
             "Supertrend red, the ATM put when it trades 2 points below the low. If the two disagree there is no trade. Stop at the other end of the first "
             "candle, target twice that distance; at most two trades a day, one on each side.",
       filled="The video names no option: the ATM option of this week is bought. It is taught for NIFTY and Bank Nifty futures. The Supertrend setting is not said: "
              "10 and 3. The averages and Supertrend are read from the last finished 15-minute candle, and a break counts only if NIFTY was not beyond the level "
              "at the end of the minute before. The 2 points are those of the example (high 26,028, order at 26,030). The trader would rather stay out of the quiet "
              "mid-morning but gives no hours, and leaves it to one's own judgement to take a nearer stop when the first candle's other end is 100 to 150 points "
              "away: both are left out. Of the targets from 1:2 to 1:4 the 1:2 is used. Ours: entries until 14:30, out at 15:15.")
def _(D, Q): return _r064(D, Q)


# ------------------------------------------------------------------------------------------------------------- R1-082
def _idx_exit(D, s, q0, stop, tgt, sg, end):
    """first minute in [q0, end) where NIFTY reaches the stop or the final target (or the exit signal fires) -> minute (end if none)"""
    if q0 >= end: return end
    H, L = D.H[q0:end], D.L[q0:end]
    with np.errstate(invalid="ignore"):
        hit = ((L <= stop) | (H >= tgt)) if s > 0 else ((H >= stop) | (L <= tgt))
    if sg is not None: hit = hit | np.asarray(sg[q0:end], bool)
    r = np.flatnonzero(hit); return q0 + int(r[0]) if len(r) else end


def _r082(D, Q):
    tf = Q["tf"]; B = D.bars(tf); ema = D.ind("ema", tf, Q["ema_n"])
    with np.errstate(invalid="ignore"):
        rg = B.h - B.l; bd = np.abs(B.c - B.o)
        full = (rg > 0) & (bd >= Q["body_min"] * rg) & (rg <= Q["max_rng"]) & (rg >= Q["min_pts"])
        up = full & (B.o < ema) & (B.c > ema); dn = full & (B.o > ema) & (B.c < ema)
        xl = sig_from(D, tf, B.c < ema) if Q["ema_exit"] else None; xs = sig_from(D, tf, B.c > ema) if Q["ema_exit"] else None
    t0, t1, end = T(Q["t_from"]), T(Q["last"]), T("15:15"); busy = -1; last = 0; out = []
    for j in range(B.n):
        e = int(B.e[j])
        if e < t0: continue
        if e > t1: break
        if e <= busy: continue                                          # a trade is open: nothing new is looked at
        s = 1 if up[j] else (-1 if dn[j] else 0)
        if s == 0 or (Q["alt"] and s == last): continue                 # after a sell look only for a buy, and the reverse
        trig = float(B.h[j]) + Q["buf"] if s > 0 else float(B.l[j]) - Q["buf"]
        X = D.H if s > 0 else D.L; m = None
        for q in range(e + 1, min(e + tf, 374) + 1):                    # only the very next candle may trigger it
            if np.isfinite(X[q]) and s * (X[q] - trig) >= 0: m = q; break
        if m is None: continue
        stop = float(B.l[j]) if s > 0 else float(B.h[j]); R = float(rg[j]); t2 = trig + 2 * s * R
        sg = (xl if s > 0 else xs) if Q["ema_exit"] else None
        kw = dict(itgt2=float(t2))
        if sg is not None: kw["sig"] = sg
        if s * (D.Cf[m] - stop) >= 2 and s * (trig + s * R - D.Cf[m]) >= 1:      # not when the minute already ended at the stop or the first target
            out.append(I(D, s, m, stop, tgt=trig + s * R, ref=trig, **kw))
        busy = _idx_exit(D, s, m + 1, stop, t2, sg, end); last = s
    return out


@strat("R1-082", "1-minute 15 EMA cross candle, next candle must break it", "buy",
       P=dict(maxn=10, tf=1, ema_n=15, body_min=0.6, buf=5.0, max_rng=70.0, min_pts=0.0, ema_exit=False, alt=True,
              t_from="09:15", last="14:30"),
       notes="1-minute NIFTY with a 15 EMA. The signal is a full-bodied candle that opens on one side of the EMA and closes on the other. If the very next candle "
             "trades 5 points above the high of a green signal candle, the ATM call is bought; if it trades 5 points below the low of a red one, the ATM put; "
             "otherwise the signal is void. The stop is the other end of the signal candle; half is sold when NIFTY has moved by that candle's height from the "
             "entry level, the other half at twice the height. Nothing new is looked at while a trade is open, and after a buy signal only a sell signal is "
             "taken, and the reverse; up to ten trades a day.",
       filled="Strike and expiry are not stated: the ATM option of this week; that a sell signal buys the put is our reading. The trader uses the method mostly on "
              "Bank Nifty: the 5 points, and the 70 points above which a signal candle is skipped, are their figures for it, kept as spoken. Full-bodied is read as "
              "a body of at least 60% of the candle. Without a rule, and so left out: candles without volume, a price that keeps crossing the EMA, signals against "
              "a strong morning trend, and trailing the stop along the EMA. A signal is dropped when the minute of the break ends within 2 points of the stop or 1 "
              "point of the first target. Ours: signals from the first candle to 14:30, out at 15:15.")
def _(D, Q): return _r082(D, Q)


# ------------------------------------------------------------------------------------------------------------- R1-090-1
_THIRD = {"first": (0, 125), "mid": (125, 250), "last": (250, 375)}


def _r090(D, Q):
    """every tf-minute close outside a Bollinger Band, in its direction; out on a close back across the average"""
    tf = Q["tf"]; B = D.bars(tf); lo, _, hi = D.ind("bb", tf, Q["bb_n"], Q["bb_k"]); line = D.ind(Q["ma"], tf, Q["ma_n"])
    with np.errstate(invalid="ignore"):
        up = B.c > hi; dn = B.c < lo
        if Q["body"] > 0:
            big = np.abs(B.c - B.o) > Q["body"] * (B.h - B.l); up &= (B.c > B.o) & big; dn &= (B.c < B.o) & big
        below = sig_from(D, tf, B.c < line); above = sig_from(D, tf, B.c > line)
    a, b = T(Q["t_from"]), T(Q["last"]); out = []
    if Q["third"]: a, b = max(a, _THIRD[Q["third"]][0]), min(b, _THIRD[Q["third"]][1] - 1)
    for j in range(B.n):
        e = int(B.e[j])
        if a <= e <= b and (up[j] or dn[j]): out.append({"s": 1, "m": e, "sig": below} if up[j] else {"s": -1, "m": e, "sig": above})
    return out


@strat("R1-090-1", "5-minute Bollinger Band breakout with a 50 MA exit", "buy",
       P=dict(maxn=10, tx="15:25", tf=5, bb_n=20, bb_k=2.0, ma="sma", ma_n=50, body=0.0, third="", t_from="09:15", last="15:15"),
       notes="5-minute NIFTY with Bollinger Bands (20, 2) and a 50-candle average. A candle that closes above the upper band buys the ATM call, one that closes below "
             "the lower band the ATM put. The call is left when a candle closes below the average, the put when one closes above it; this is the only stop, and "
             "there is no target. What is still open at 15:25 is sold then. Only one trade is open at a time, and the next close outside a band after it is a new "
             "signal.",
       filled="The video names no option: the ATM option of this week is bought. It counts NIFTY points and leaves ATM options to a second part. The kind of the 50 "
              "average is not said: a simple one. Two refinements shown later in the video, a body of more than half the candle and entries only in the middle third "
              "of the session, are left out: the plain rule is played, and the video itself asks to check them before use. Ours: no new trade after 15:15, at most "
              "ten a day.")
def _(D, Q): return _r090(D, Q)
