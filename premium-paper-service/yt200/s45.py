"""R1-013 R1-027: two scalps on 1-minute NIFTY candles (a cross of the 10, 20 and 30 averages; an RSI of 5 at its extremes)."""
import numpy as np
from yt200.kit import strat, T, I, scan, sig_from, touch_after


def _room(D, it):
    """at the close of the signal's minute NIFTY is still 2 points away from the stop and 1 from the target"""
    s, c = it["s"], float(D.Cf[it["m"]]); return s * (c - it["istop"]) >= 2 and s * (it["itgt"] - c) >= 1


# ------------------------------------------------------------------------------------------------ 10/20/30 averages, 1 minute
@strat("R1-013", "1-minute 10/20 average cross below the 30 average, puts only", "buy",
       P=dict(side="put", maxn=3, tf=1, ma="ema", fast=10, mid=20, slow=30, wait=3, rr_t=2.0, t_from="09:20", last="14:30"),
       notes="1-minute NIFTY candles with the 10, 20 and 30 EMA. When the 10 falls below the 20 on a candle that closes below the 30, the low of that candle is "
             "the trigger: the ATM put is bought once NIFTY trades below it within the next three minutes. The stop is the high of the candle before the signal "
             "candle, the target twice the distance from the trigger to the stop. Only puts, at most three trades a day; signal candles from 9:20 to 14:30, "
             "sold by 15:15 at the latest.",
       filled="The video names no option: the ATM put of this week is bought. The trader only sells NIFTY or Bank Nifty and keeps the buying side for another "
              "video, so there are no calls. The kind of average is hard to hear: EMAs are used. They just say 'crossover': for a fall it must be the 10 going "
              "below the 20. How long the break of the low may take, the hours and the number of trades are not stated: three minutes, 9:20 to 14:30 and three "
              "are ours. No trade when NIFTY is already back within 2 points of the stop, or at the target. The trader likes a cross of all three averages on "
              "one candle best; it is not required. Trading a larger quantity because it is a scalp is left out: no figure is given.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); a = D.ind(Q["ma"], tf, Q["fast"]); b = D.ind(Q["ma"], tf, Q["mid"]); c30 = D.ind(Q["ma"], tf, Q["slow"])
    t0, t1 = T(Q["t_from"]), T(Q["last"]); out = []
    for j in range(1, B.n):
        e = int(B.e[j])
        if e < t0 or e > t1 or not np.isfinite(B.c[j]) or not np.isfinite(B.h[j - 1]): continue
        if not (np.isfinite(a[j]) and np.isfinite(b[j]) and np.isfinite(a[j - 1]) and np.isfinite(b[j - 1]) and np.isfinite(c30[j])): continue
        dn = a[j] < b[j] and a[j - 1] >= b[j - 1] and B.c[j] < c30[j]
        up = a[j] > b[j] and a[j - 1] <= b[j - 1] and B.c[j] > c30[j]
        for s, ok in ((-1, dn), (1, up)):
            if not ok: continue
            trig = float(B.l[j]) if s < 0 else float(B.h[j]); stop = float(B.h[j - 1]) if s < 0 else float(B.l[j - 1])
            if s * (trig - stop) <= 0: continue
            m = touch_after(D, trig, s, e, min(374, e + Q["wait"] * tf))
            if m is None: continue
            it = I(D, s, m, stop, rr=Q["rr_t"], ref=trig)
            if _room(D, it): out.append(it)
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------ RSI 5 at 20 and 85, 1 minute
@strat("R1-027", "1-minute RSI 5 scalp with 20 and 85 levels", "buy",
       P=dict(expiry="next_exp", pstop=0.3, maxn=3, tf=1, rsi_n=5, lo=20.0, hi=85.0, tgt=20.0, part=0.5, sl_pts=None,
              t_from="09:20", last="14:30"),
       notes="On 1-minute NIFTY candles the RSI over 5 candles is watched: when it falls below 20 the ATM call is bought, when it rises above 85 the ATM put. "
             "Half is sold after NIFTY has gone 10 points the right way, the other half after 20 points; a call is also sold when the RSI reaches 85, a put "
             "when it is back at 20. Stop: the option has lost 30% of its price. The next trade needs a fresh fall below 20 or rise above 85; at most three "
             "trades a day, signals from 9:20 to 14:30, sold by 15:15 at the latest.",
       filled="The trader's stop is 'a fixed number of points' that is never named: 30% of the option's price is ours. The chart of the RSI is not named: "
              "NIFTY's own. They take 20 points on NIFTY and do not say whether the index or the option is meant: NIFTY points. Selling the first half at half "
              "the target follows their second example (30 points, two of four lots sold at 15). The put is to be sold 'when the RSI comes down again': read as "
              "20. Strike, hours and number of trades are not stated: ATM, 9:20 to 14:30, three. On expiry day next week's option is bought, as the trader "
              "does. Left out: locking in the day's profit at Rs 2,500 and Rs 3,000, a setting of their own software.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); rs = D.ind("rsi", tf, Q["rsi_n"])
    with np.errstate(invalid="ignore"):
        up = rs < Q["lo"]; dn = rs > Q["hi"]
        ex_call = sig_from(D, tf, rs >= Q["hi"]); ex_put = sig_from(D, tf, rs <= Q["lo"])
    out = []
    for s, j, e in scan(D, tf, up, dn, Q["t_from"], Q["last"], edge=True):
        if j == 0 or not np.isfinite(rs[j - 1]): continue
        stop = float(D.Cf[e] - s * Q["sl_pts"]) if Q["sl_pts"] is not None else None
        kw = dict(itgt2=float(D.Cf[e] + s * Q["tgt"]), sig=ex_call if s > 0 else ex_put)
        out.append(I(D, s, e, stop, pts=Q["part"] * Q["tgt"], **kw))
    return out
