"""R1-149 R1-150: the break of a 15-minute plus-shaped candle, and the call bought when a candle closes under one that stood clear of the 5 EMA."""
import numpy as np
from yt200.kit import strat, I, sig_from

_fin = np.isfinite


# ------------------------------------------------------------------------------------------------------ R1-149
@strat("R1-149", "15-minute plus-candle (doji) close breakout", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:30", tx="15:15", tf=15, body=0.1, tail=0.3, wait=25, rr1=2.0, rest="cost"),
       notes="On the 15-minute NIFTY chart a candle shaped like a plus sign (a very small body in the middle, a long tail on both sides, either colour) is marked with its "
             "high and low; a newer one replaces it. The first later green candle that closes above the high buys the ATM call, the first red candle that closes below the low "
             "buys the ATM put. The stop is not a touch: the trade is left when a red candle closes below the plus candle's low (for a put, a green one above its high). Half is "
             "sold at twice the distance from the entry to that line, the rest when NIFTY comes back to the entry price, by the stop, or at 15:15. One trade a day, entries "
             "until 14:30.",
       filled="How small the body and how long the tails must be is only drawn: here the body is at most 10% of the candle's height and each tail at least 30%. Only candles of "
              "the same day count, as in the examples; the marks hold until the end of the day. How to trail the second half is not said: its stop goes to the entry price after "
              "the first target. Strike, expiry, hours and trades a day are not stated: ATM of this week, entries until 14:30, out at 15:15, one trade a day. Left out: selling "
              "the opposite option, named as another way to trade it, and the advice that beginners stay away on days of big news (election, war), for which there is no news "
              "calendar here.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); o, h, l, c = B.o, B.h, B.l, B.c; r = h - l; out = []; mark = None
    with np.errstate(invalid="ignore"):
        plus = (r > 0) & (np.abs(c - o) <= Q["body"] * r) & (h - np.maximum(o, c) >= Q["tail"] * r) & (np.minimum(o, c) - l >= Q["tail"] * r)
    for j in range(B.n):
        if not _fin(c[j]): continue
        if mark is not None and j - mark > Q["wait"]: mark = None
        if mark is not None:
            hi, lo = float(h[mark]), float(l[mark]); s = 1 if c[j] > hi and c[j] > o[j] else -1 if c[j] < lo and c[j] < o[j] else 0
            if s:
                m = int(B.e[j]); ref = float(c[j]); far = lo if s > 0 else hi; tgt = ref + s * Q["rr1"] * s * (ref - far)
                with np.errstate(invalid="ignore"):
                    sig = sig_from(D, tf, ((c < far) & (c < o)) if s > 0 else ((c > far) & (c > o)))
                    hit = np.flatnonzero(((D.H if s > 0 else D.L)[m + 1:] - tgt) * s >= 0)
                    if len(hit) and Q["rest"] != "stop":                      # after the first target: only the second half is still open
                        q = m + 1 + int(hit[0])
                        if Q["rest"] == "cost": x = s * ((D.L if s > 0 else D.H) - ref) <= 0
                        else:                                                 # a close beyond the candle before
                            z = np.zeros(B.n, bool); z[1:] = (c[1:] < l[:-1]) if s > 0 else (c[1:] > h[:-1]); x = sig_from(D, tf, z)
                        x = np.array(x, bool); x[: q + 1] = False; sig = sig | x
                out.append(I(D, s, m, tgt=tgt, itgt2=None, sig=sig)); mark = None
        if plus[j]: mark = j
    return out


# ------------------------------------------------------------------------------------------------------ R1-150
@strat("R1-150", "15-minute 5 EMA no-touch candle, buy the call on the close below it", "buy",
       P=dict(side="call", maxn=1, t1="14:45", tx="15:00", tf=15, ema=5, wait=1, out="entry"),
       notes="On the 15-minute NIFTY chart with a 5 EMA, a candle that lies wholly above the average, its low not touching it, is the alert candle. If the very next candle closes "
             "below the alert candle's low, the ATM call is bought at that close, for the bounce; if not, the set-up is dropped and the next candle that stays clear of the average "
             "becomes the alert candle. The call is sold when a later 15-minute candle closes above the high of the candle it was bought on, otherwise at 15:00. There is no stop, as "
             "in the video. One trade a day, calls only, last entry 14:45.",
       filled="The video teaches calls only, so no puts are bought. Its lack of a stop is deliberate (the trader says the stop is open until 3 pm), so none was added. Not stated: "
              "the expiry (this week's) and the trades a day (one). The alert candle must be one of the same day; the average runs on from the days before. The second line in the "
              "indicator's window, a smoothing of 9, is used by no rule and is left out.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); g = D.ind("ema", tf, Q["ema"]); out = []
    for s in (1, -1):                                                         # the book takes the calls only
        X, Y = (B.l, B.h) if s > 0 else (B.h, B.l); al = None
        for j in range(B.n):
            if not _fin(B.c[j]): continue
            if al is not None and j - al > Q["wait"]: al = None
            if al is not None and s * (B.c[j] - X[al]) < 0:
                lv = float(Y[j] if Q["out"] == "entry" else Y[al]); al = None
                with np.errstate(invalid="ignore"): z = s * (B.c - lv) > 0
                z[: j + 1] = False; out.append(I(D, s, int(B.e[j]), sig=sig_from(D, tf, z)))
            if s * (X[j] - g[j]) > 0: al = j                                  # a fresh no-touch candle replaces the older one
    return sorted(out, key=lambda x: x["m"])
