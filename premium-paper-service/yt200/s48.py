"""R1-032-1 R1-032-2 (RSI lines at 40 and 60), R1-044 (two closes outside the Bollinger Band), R1-052 (break of the first 15 minutes with VWAP and volume):
option buying on NIFTY's own chart."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, NAN, hl, scan, sig_from, vwap_bars


def _with_prev(D, name, tf, *args):
    """today's indicator values on tf candles and the value one candle before each (the first candle's 'before' is
    yesterday's last value of the continuous series)"""
    cur = D.ind(name, tf, *args); p = D.ind_prev(name, tf, *args); p = p[np.isfinite(p)]
    return cur, np.concatenate([[p[-1] if len(p) else NAN], cur[:-1]])


# ------------------------------------------------------------------------------------------------------ R1-032-1
@strat("R1-032-1", "RSI above 60 buys the call, below 40 the put", "buy",
       P=dict(pstop=0.3, ptgt=0.6, maxn=1, tf=5, rsi_n=14, hi=60.0, lo=40.0, tgt_pts=None, zone_exit=False,
              t_from="09:20", t_to="14:30"),
       notes="5-minute NIFTY candles with RSI 14. When a candle closes with RSI above 60 and the candle before still had it at 60 or lower, the ATM call of this week is bought; when RSI "
             "falls below 40 in the same way, the ATM put. Between 40 and 60 the market counts as sideways and nothing is bought. The option is sold when it stands 30% below its "
             "buying price (stop) or 60% above it (target), else at 15:15. One trade a day, the first signal between 9:20 and 14:30.",
       filled="The video gives no stop, no exit and no strike: the stop at 30%, the target at 60% and the ATM option are ours. On one chart the trader only remarks that some 10 to 15 points could "
              "have been had. The chart may be 5 or 15 minutes, as one likes: 5 is used. The RSI length is not said: 14, the usual one. One trade a day, entries from 9:20 to 14:30 and the exit "
              "at 15:15 are ours as well.")
def _(D, Q):
    tf = Q["tf"]; rs, pr = _with_prev(D, "rsi", tf, Q["rsi_n"])
    with np.errstate(invalid="ignore"):
        up = (rs > Q["hi"]) & (pr <= Q["hi"]); dn = (rs < Q["lo"]) & (pr >= Q["lo"])
        exc = sig_from(D, tf, rs <= Q["hi"]) if Q["zone_exit"] else None
        exp_ = sig_from(D, tf, rs >= Q["lo"]) if Q["zone_exit"] else None
    out = []
    for s, j, e in scan(D, tf, up, dn, Q["t_from"], Q["t_to"], edge=False):
        kw = {"tag": f"RSI rose above {Q['hi']:g}" if s > 0 else f"RSI fell below {Q['lo']:g}"}
        if Q["zone_exit"]: kw["sig"] = exc if s > 0 else exp_
        out.append(I(D, s, e, pts=Q["tgt_pts"], **kw))
    return out


# ------------------------------------------------------------------------------------------------------ R1-032-2
@strat("R1-032-2", "RSI crosses above 40: quick call, booked at 60", "buy",
       P=dict(side="call", pstop=0.3, hold=10, maxn=1, tf=5, rsi_n=14, lo=40.0, hi=60.0, t_from="09:20", t_to="14:30"),
       notes="A quick trade between the RSI lines 40 and 60, on 5-minute NIFTY candles with RSI 14. When a candle closes with RSI above 40 and the candle before still had it at 40 or lower, the ATM "
             "call of this week is bought. It is sold when a candle closes with RSI above 60, after 10 minutes at the latest, or when the option stands 30% below its buying price. Only calls are "
             "bought, one a day, between 9:20 and 14:30.",
       filled="Only the call is taught for this scalp, so no put is bought. The trader says such trades last 5 to 10 minutes and are booked quickly: 10 minutes is the limit here, and as RSI seldom "
              "climbs from 40 to 60 in that time, most trades end by the clock. The video gives no stop and no strike: 30% under the buying price and the ATM option are ours. The chart may be 5 or 15 "
              "minutes: 5 is used. The RSI length is not said: 14. One trade a day and entries from 9:20 to 14:30 are ours. That the scalp is meant for traders with some years of "
              "experience is advice, not a rule, and is left out.")
def _(D, Q):
    tf = Q["tf"]; rs, pr = _with_prev(D, "rsi", tf, Q["rsi_n"])
    with np.errstate(invalid="ignore"):
        up = (rs > Q["lo"]) & (pr <= Q["lo"]); dn = (rs < Q["hi"]) & (pr >= Q["hi"])
        exc = sig_from(D, tf, rs > Q["hi"]); exp_ = sig_from(D, tf, rs < Q["lo"])
    return [I(D, s, e, sig=exc if s > 0 else exp_, tag=f"RSI rose above {Q['lo']:g}" if s > 0 else f"RSI fell below {Q['hi']:g}")
            for s, j, e in scan(D, tf, up, dn, Q["t_from"], Q["t_to"], edge=False)]


# ------------------------------------------------------------------------------------------------------ R1-044
@strat("R1-044", "Two candles close outside the Bollinger Band, 1:3 target", "buy",
       P=dict(maxn=3, tf=5, bb_n=20, bb_k=2.0, nc=2, rr_t=3.0, t_from="09:20", t_to="14:30"),
       notes="5-minute NIFTY candles with Bollinger Bands. When two green candles in a row both close above the upper band, the ATM call of this week is bought at the close of the second one; two red "
             "candles in a row that close below the lower band buy the ATM put. The stop is the low of the second candle (for a put its high), the target three times that distance. The trade is "
             "left alone until NIFTY reaches one of the two, or until 15:15. At most three trades a day, one at a time, entries until 14:30.",
       filled="The settings of the bands are not said: 20 candles and 2 standard deviations, the usual ones. The strike is not said: ATM. Both candles must be of the same day. A third candle outside "
              "the band makes a new pair with the second one and is traded if no trade is open then. The trader expects two or three trades a day: three at most. Entries from 9:20 to 14:30 "
              "and the exit at 15:15 are ours.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); lo, mid, hi = D.ind("bb", tf, Q["bb_n"], Q["bb_k"]); nc = Q["nc"]
    with np.errstate(invalid="ignore"):
        cu = (B.c > B.o) & (B.c > hi); cd = (B.c < B.o) & (B.c < lo)
    up = np.zeros(B.n, bool); dn = np.zeros(B.n, bool)
    for j in range(nc - 1, B.n):
        up[j] = bool(cu[j - nc + 1: j + 1].all()); dn[j] = bool(cd[j - nc + 1: j + 1].all())
    out = []
    for s, j, e in scan(D, tf, up, dn, Q["t_from"], Q["t_to"], edge=False):
        stop = float(B.l[j]) if s > 0 else float(B.h[j])
        if not np.isfinite(stop) or s * (D.Cf[e] - stop) <= 0: continue
        out.append(I(D, s, e, stop, rr=Q["rr_t"], tag="closes above the upper band" if s > 0 else "closes below the lower band"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-052
@strat("R1-052", "15-minute range break with VWAP and volume, 10-point scalp", "buy",
       P=dict(maxn=2, tx="11:30", tf=5, or_end="09:30", t_to="11:30", body_min=0.0, sl_pts=5.0, tp_pts=10.0, cstop=False),
       notes="NIFTY's high and low from 9:15 to 9:30 are marked. After that a green 5-minute candle that closes above the high and above VWAP, on more than 1.2 times the average volume of the last 10 "
             "candles, buys the ATM call of this week; a red candle that closes below the low and below VWAP on such volume buys the ATM put. The stop is 5 rupees below the option's buying price, "
             "the target 10 rupees above it. At most two trades a day, and everything is closed at 11:30.",
       filled="The signals of the video come from the trader's own free indicator; beyond these conditions its rules are not shown, so its triangle and its filter for sideways markets are left out. "
              "The candle length is not said: 5 minutes. NIFTY has no volume of its own: the contracts traded in this week's options near the money stand in, averaged over the candles of the "
              "same day, and VWAP is the plain average price of the day. Of '4 or 5 points' stop and '8 or 10' target, 5 and 10 are used, in the option's price, as the trader's rupee figures for one "
              "lot show; the stop is also once named beyond the entry candle, which is not used. What makes a candle 'strong' is not said apart from the volume. Moving the stop to the entry price at a "
              "second signal and trailing instead of booking are left out, and yesterday's high and low are only marked in the video. Of '2 or 3 trades a day, none after two stops', two are played.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); b = T(Q["or_end"]); orh, orl = hl(D, 0, b)
    if not (np.isfinite(orh) and np.isfinite(orl)): return []
    vw = vwap_bars(D, tf); v = P.vol_bars(D, tf); t1 = T(Q["t_to"]); out = []
    for j in range(B.n):
        e = int(B.e[j]); c, o, h, l = B.c[j], B.o[j], B.h[j], B.l[j]
        if B.a[j] < b or not np.isfinite(c): continue
        if e > t1: break
        if Q["body_min"] and not (h - l > 0 and abs(c - o) >= Q["body_min"] * (h - l)): continue
        s = 1 if (c > o and c > orh and c > vw[j]) else (-1 if (c < o and c < orl and c < vw[j]) else 0)
        if not s or not v[j] > 1.2 * v[max(j - 9, 0):j + 1].mean(): continue      # volume above 1.2 x its 10-candle average (the candle itself counts, as on a chart)
        tag = "first 15 minutes broken " + ("upward" if s > 0 else "downward") + " on volume"
        if Q["cstop"]:
            out.append(I(D, s, e, (l - Q["sl_pts"]) if s > 0 else (h + Q["sl_pts"]), ptgt_pts=Q["tp_pts"], tag=tag))
        else:
            out.append(I(D, s, e, pstop_pts=Q["sl_pts"], ptgt_pts=Q["tp_pts"], tag=tag))
    return out
