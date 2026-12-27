"""R1-011: a 15-minute breakout, entered on the 1-minute chart after the price has come back to the broken level."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, NAN


def _c15(D):
    """yesterday's whole 15-minute NIFTY candles followed by today's, candles without prints dropped
    -> o, h, l, c, today's candle index (-1 = yesterday's candle)"""
    A = E._bars_all(15); i = D.ix - 1; B = D.bars(15)
    o = np.concatenate([A["o"][i], B.o]); h = np.concatenate([A["h"][i], B.h])
    l = np.concatenate([A["l"][i], B.l]); c = np.concatenate([A["c"][i], B.c])
    jt = np.concatenate([np.full(A["nb"], -1), np.arange(B.n)])
    ok = np.isfinite(o) & np.isfinite(h) & np.isfinite(l) & np.isfinite(c)
    return o[ok], h[ok], l[ok], c[ok], jt[ok]


def _breaks(D, sw):
    """today's 15-minute closes beyond the latest unbroken swing high (calls) / swing low (puts). A swing high is a 15-minute high above the sw candles
    before it and not below the sw after it (known when the sw-th candle after it closes); swing points of yesterday and today count. A break whose
    candle opens beyond the level (a gap through it) is skipped. -> list of (s, today's candle index j, level)"""
    o, h, l, c, jt = _c15(D); N = len(c); ph, pl, out = [], [], []
    for k in range(N):
        p = k - 1 - sw                                          # the swing point confirmed by the close of candle k-1
        if p >= sw:
            if h[p] > h[p - sw:p].max() and h[p] >= h[p + 1:p + sw + 1].max(): ph.append(float(h[p]))
            if l[p] < l[p - sw:p].min() and l[p] <= l[p + 1:p + sw + 1].min(): pl.append(float(l[p]))
        if ph and c[k] > ph[-1]:
            if jt[k] >= 0 and o[k] <= ph[-1]: out.append((1, int(jt[k]), ph[-1]))
            ph = [x for x in ph if x >= c[k]]                   # every swing high below this close is broken
        if pl and c[k] < pl[-1]:
            if jt[k] >= 0 and o[k] >= pl[-1]: out.append((-1, int(jt[k]), pl[-1]))
            pl = [x for x in pl if x <= c[k]]
    return out


def _retest(D, Q, s, j, L):
    """the 1-minute entry after the 15-minute break of level L (candle j): the price runs on, comes back near L, then passes the extreme it made before
    that pullback"""
    B = D.bars(15); e = int(B.e[j]); ext = float(B.h[j] if s > 0 else B.l[j]); near = Q["near"]; retr = False; rx = NAN
    for m in range(e + 1, min(T(Q["last"]), 373) + 1):
        h, l, c = D.H[m], D.L[m], D.C[m]
        if not np.isfinite(c): continue
        if s > 0:
            if retr:
                rx = min(rx, l)
                if (c > ext) if Q["close_in"] else (h > ext):
                    return I(D, 1, m, rx - Q["buf"], rr=Q["rr_t"], ref=None if Q["close_in"] else ext, tag="retest of the 15-minute breakout")
            elif l <= L + near: retr, rx = True, float(l)
            else: ext = max(ext, float(h))
            if c < L - near: return None                        # closed well back under the broken level: failed
        else:
            if retr:
                rx = max(rx, h)
                if (c < ext) if Q["close_in"] else (l < ext):
                    return I(D, -1, m, rx + Q["buf"], rr=Q["rr_t"], ref=None if Q["close_in"] else ext, tag="retest of the 15-minute breakdown")
            elif h >= L - near: retr, rx = True, float(h)
            else: ext = min(ext, float(l))
            if c > L + near: return None
    return None


# ------------------------------------------------------------------------------------------------------ R1-011
@strat("R1-011", "1-minute retest entry after a 15-minute breakout, target 1:1", "buy",
       P=dict(side="call", maxn=1, sw=2, near=10.0, buf=2.0, rr_t=1.0, close_in=False, last="14:30"),
       notes="First a 15-minute NIFTY candle must close above the last swing high, a high that stands above the two candles on each side of it. On the 1-minute chart the price "
             "must then come back to the broken level, to 10 points above it or closer, and the ATM call is bought as soon as it trades above the high it had made "
             "before that pullback. A 1-minute close more than 10 points under the level ends the setup. The stop lies 2 points under the pullback's low, and the "
             "target is as far above the old high as the stop is below it (1:1). Calls only, one trade a day until 14:30, out at 15:15.",
       filled="The trader marks the 15-minute high by hand: here it is the latest high that stands above two candles on each side and has not been broken yet, yesterday's "
              "included. How near to the level the pullback must come is not said: 10 NIFTY points. 'Just below' the pullback's low is 2 points. They leave the "
              "downtrend aside: no puts are bought. A chart that opens with a gap is passed over in the video: a candle that opens beyond the level does not count as "
              "a breakout. Left out: a small chart pattern near the level as another way in, the indicators they call optional, the 1-hour chart, and 'too large' "
              "pullback waves, for which no size is given. They allow a wider target by judgement: 1:1 is kept. The strike is not stated: ATM of this week. The last "
              "entry (14:30), one trade a day and the exit at 15:15 are ours.")
def _(D, Q):
    out = []
    for s, j, L in _breaks(D, Q["sw"]):
        it = _retest(D, Q, s, j, L)
        if it is not None and s * (it["itgt"] - D.Cf[it["m"]]) >= 1: out.append(it)          # not when the target is already reached
    return sorted(out, key=lambda x: x["m"])
