"""Coder 114 (batch R2-B71): R2-357 (middle of the first candle and of the red bar, side from the 10 and 30 EMA), R2-358 (5-minute compression box, three-candle
time stop), R2-360 (Hull average, Aroon and 20 EMA on the option's own 3-minute chart). Video 359 is a lesson on choosing a strike: it holds no strategy."""
import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, opt_intent, touch_after


# ------------------------------------------------------------------------------------------------------ R2-357
@strat("R2-357", "Close across the middle of the first candle and the red bar, 10/30 EMA", "buy",
       P=dict(maxn=2, t0="09:25", t1="14:45", rr_t=2.0, wait=6),
       notes="5-minute NIFTY. The day's first candle (9:15 to 9:20) is not traded, but its middle is marked, and so is the middle of the red bar, the first red candle after it. When a later candle closes above both middles, "
             "with the 10 EMA above the 30 EMA and the price above the 10 EMA, the ATM call is bought. When the price has come up to the middle of the red bar, fails there and a candle closes below both middles, with the 10 EMA "
             "under the 30 and the price under the 10 EMA, the ATM put is bought. If the averages agree only within the next half hour, and the price is still on that side, the trade starts then. The stop is just beyond the "
             "signal candle, the target twice the risk. At most two trades a day, out at 15:15.",
       filled="The trader points at the chart and says only 'this mid point': whether the first candle's or the red bar's is meant cannot be heard, so the price has to be beyond both. The red bar is the first red candle "
              "after the first one. No stop is given: 1 point beyond the signal candle, 10 to 40 NIFTY points away. The first target is only shown on the screen: twice the risk is used. The put side is taught as the "
              "short after the first try at the red bar's level fails; that the averages must then point down is the mirror of the call. The half hour the averages may take, the strike (ATM, this week's expiry), two trades "
              "a day and the hours (until 14:45, out at 15:15) are ours. The high and low of the first candle, which the trader marks too and calls rejection areas, come without a rule of their own and are left out, and so "
              "is their Renko indicator, offered as another way to see the same structure.")
def _(D, Q):
    H = P.hist(D, 5); L = H.today("09:15", "14:45"); a = H.off; out = []
    red = next((i for i in L if i > a and H.c[i] < H.o[i]), None)              # the red bar: the seller has shown up
    if red is None or not np.isfinite(H.c[a]): return []
    fast, slow = H.ind("ema", 10), H.ind("ema", 30); m1, m2 = float(H.h[a] + H.l[a]) / 2, float(H.h[red] + H.l[red]) / 2; top, low = max(m1, m2), min(m1, m2)
    up = down = None; tried = False                                           # up: the candle that closed above both middles; down: the one with which a try at the red bar's middle failed
    for i in L:
        if i <= red: continue
        c = H.c[i]; m = int(H.m[i]); tried = tried or H.h[i] >= m2; up = None if c <= top else i if H.c[i - 1] <= top else up
        if c >= low: down = None
        elif tried: down, tried = i, False
        if up is not None and i - up <= Q["wait"] and c > fast[i] > slow[i]: s, up = 1, None
        elif down is not None and i - down <= Q["wait"] and c < fast[i] < slow[i]: s, down = -1, None
        else: continue
        out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], tag="closed above the middle of the red bar" if s > 0 else "try at the red bar's middle failed"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-358
def _no_move(D, Q, pos, m):
    """three candles (15 minutes) after the buy, and every five minutes from then on: out when NIFTY stands no better than at the entry"""
    n = m - pos.m0; return "no move in three candles" if n >= 15 and n % 5 == 0 and pos.s * (D.Cf[m] - pos.ref) <= 0 else None


@strat("R2-358", "5-minute compression box broken by a strong candle, three-candle time stop", "buy",
       P=dict(maxn=3, least=5, most=12, tight=2.5, out=.5, big=40.0, rr_t=2.0), manage=_no_move,
       notes="5-minute NIFTY, entries only from 9:30 to 10:30 and from 2:00 to 3:00 pm. At least five candles in a row have to lie close together in a narrow box. When a strong candle then closes outside the box, with at least half "
             "of its body outside, and the very next candle breaks its high, the ATM call is bought; the mirror below the box buys the ATM put. The main stop is time: the option is sold at once if NIFTY "
             "stands no better than the entry three candles (15 minutes) after the purchase, or at one of the checks every five minutes from then on. The price stop is the far side of the box, or its middle when the box "
             "is big, and the target is twice that risk. At most three trades a day.",
       filled="How narrow the box must be is not said: its height is at most 2.5 times the average 5-minute candle before it, and the box reaches back as long as it stays that narrow, up to an hour. A strong candle has a body of "
              "at least 60% of its range and is no smaller than the average candle; one with a small body and a long wick is a trap and left alone, as taught. For a big box the captions put the stop at '20' or at the "
              "bottom; the Hindi words for twenty and for the middle sound alike, so the middle is used when the far side is more than 40 NIFTY points from the entry. 'Not in your favour' is read as no better than the entry "
              "price. The trader forbids 12:00 to 1:30 and calls 9:30 to 10:30 and 2:00 to 3:00 the best time: only these two hours are traded. In or at the money is allowed, out of the money is not: ATM of this week. "
              "Three trades a day and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for a, b in ((T("09:30"), T("10:30")), (T("14:00"), T("15:00"))):
        for i in H.today(a - 6, b - 2):
            s = P.strong(H, i); box = None
            if not s: continue
            for n in range(Q["least"], min(Q["most"], i - H.off) + 1):         # the longest box of today's candles that is still narrow
                x = P.box(H, i, n, Q["tight"])
                if x is None: break
                box, k = x, n
            if box is None: continue
            hi, lo = box; edge, far = (hi, lo) if s > 0 else (lo, hi)
            if not s * (H.c[i] - edge) >= Q["out"] * P.body(H, i): continue
            trig = float(H.h[i] if s > 0 else H.l[i]); m = int(H.m[i]); q = touch_after(D, trig, s, m, m + 5)
            if q is None or not a - 1 <= q <= b - 1: continue
            st = far if s * (trig - far) <= Q["big"] else (hi + lo) / 2
            out.append(I(D, s, q, st, ref=trig, rr=Q["rr_t"], tag=f"box of {k} candles, {hi - lo:.0f} points, broken " + ("upwards" if s > 0 else "downwards")))
    return out


# ------------------------------------------------------------------------------------------------------ R2-360
def _hull(c, n): return E.wma(2 * E.wma(c, n // 2) - E.wma(c, n), int(round(n ** .5)))


def _aroon(h, l, n):
    """Aroon Up and Down in %: how recent the highest high and the lowest low of the last n + 1 candles are (eng.aroon takes the highest low for Down, so it is not used)"""
    f = np.flatnonzero(np.isfinite(h) & np.isfinite(l)); up, dn = np.full(len(h), np.nan), np.full(len(h), np.nan)
    if len(f) > n:
        w = lambda x: np.lib.stride_tricks.sliding_window_view(x[f], n + 1)[:, ::-1]
        up[f[n:]] = 100 - 100 * np.argmax(w(h), 1) / n; dn[f[n:]] = 100 - 100 * np.argmin(w(l), 1) / n
    return up, dn


def _crossed(D, Q, s, K):
    """the option's own 3-minute chart (yesterday's candles before today's): True at each of today's candles that meets the three entry conditions; None if it was not recorded"""
    k = ("s114", s, K, Q["hull"], Q["aroon"], Q["ema_n"])
    if k not in D._oc:
        X = P.opt_chart(D, s, K, 0, 3, 1); r = None
        if X is not None:
            h, e = _hull(X.c, Q["hull"]), X.ind("ema", Q["ema_n"]); up, dn = _aroon(X.h, X.l, Q["aroon"])
            with np.errstate(invalid="ignore"): r = (E.cross_up(X.c, h) & (up > dn) & (X.c > e))[X.off:]
        D._oc[k] = r
    return D._oc[k]


@strat("R2-360", "Option closes above its Hull 20 on 3 minutes, Aroon 50 and 20 EMA agree", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", pstop=.20, trail=(0.0, .20), hull=20, aroon=50, ema_n=20),
       notes="The ATM call and the ATM put of this week are watched on their own 3-minute charts. An option is bought when its candle closes above its 20-period Hull moving average after one that did not, while on the same chart Aroon Up "
             "(50) is above Aroon Down (50) and the close is above the 20 EMA. This is done only while NIFTY itself trends in the direction of that option. The stop starts 20% under the purchase price and follows the "
             "option's best price at a distance of 20%; there is no target, and what is left is sold at 15:15. One position at a time, at most three a day.",
       filled="The video trades Bank Nifty: played on NIFTY; its periods and percentages need no scaling. The trader wants the method only on trending days and leaves that choice to manual analysis: here NIFTY's last 15-minute "
              "candle must have closed beyond its 20 EMA, and that average must move the same way. The strike is the one at the money at each candle's close; the averages also use the contract's candles of the day "
              "before. The option's price is recorded once a minute, so its candles' highs and lows are those of the recorded prices. The target typed in (999) is only a placeholder. Hours (9:20 to 14:45), three trades a "
              "day and one position at a time are ours; their ten lots are one lot here.")
def _(D, Q):
    H = P.hist(D, 3, 1); out = []
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); K = D.atm(m)
        for s in (1, -1):
            r = _crossed(D, Q, s, K)
            if r is not None and r[i - H.off] and P.trend(D, m) == s: out.append(opt_intent(s, m, K, 0, tag=("call" if s > 0 else "put") + " above its Hull average"))
    return out
