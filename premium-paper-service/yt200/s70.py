"""R1-148 R1-151-1: price levels from yesterday's closing prices of calls and puts, and the middle Bollinger line with the Hilega Milega indicator."""
import math

import numpy as np
from yt200 import eng as E
from yt200.kit import strat, I, NAN, opt_bars, sig_from


# ------------------------------------------------------------------------------------------------------ R1-148
def _nse_close(o):
    """an option's official closing price: the volume-weighted average of its last half hour (the last trade if it had none)"""
    v = np.nan_to_num(np.asarray(o["v"][345:375], float)); tp = (np.asarray(o["h"][345:375], float) + o["l"][345:375] + o["c"][345:375]) / 3
    return float((v * np.nan_to_num(tp)).sum() / v[np.isfinite(tp)].sum()) if v[np.isfinite(tp)].sum() > 0 else float(o["cf"][374])


def _r148_levels(D, dist):
    """From yesterday's official closes of the contracts that are this week's expiry today: the strike where call and put closed
    nearest each other, the strikes dist points above / below it (rounded to a 100-strike), and the marked premium of the higher
    put and the lower call = its close minus the same strike's opposite close. -> {1: (Khigh, level), -1: (Klow, level)} or None"""
    def close(s, K):
        o = D.opt_prev(s, K, 0, 1); return NAN if o is None else _nse_close(o)
    if not np.isfinite(D.PC): return None
    K0 = D.atm(0, px=D.PC); best = None
    for K in range(K0 - 150, K0 + 151, 50):
        c, p = close(1, K), close(-1, K)
        if np.isfinite(c) and np.isfinite(p) and (best is None or abs(c - p) < best[0]): best = (abs(c - p), K, K + c - p)
    if best is None: return None
    _, Kc, syn = best; out = {}
    for s in (1, -1):                                                   # s = 1: the higher put opens the way up; -1: the lower call
        K = int(math.floor((Kc + s * dist) / 100 + .5)) * 100
        a, b = close(-s, K), close(s, K)
        out[s] = (K, a - b if np.isfinite(a) and np.isfinite(b) else s * (K - syn))     # not stored yesterday: put-call parity
    return out


@strat("R1-148", "Option levels from yesterday's call-put close differences", "buy",
       P=dict(maxn=1, t0="09:19", t1="14:30", ptgt=0.6, tf=5, dist=175, conf=1),
       notes="The strike whose call and put closed nearest to each other yesterday is the middle; a higher and a lower strike lie about 175 points away, rounded to a 100-strike. The higher "
             "strike's put gets a level (its close minus the call's close), the lower strike's call one (its close minus the put's close). When the higher put closes a 5-minute candle "
             "below its level, the way up is open: the ATM call is bought. When the lower call closes one below its level, the ATM put is bought. The trade is closed when that watched "
             "option closes a candle back at or above its level, at a gain of 60% of the premium, or at 15:15; one trade a day, from 9:20 to 14:30.",
       filled="The video marks the levels and says when the way up or down is open, but gives no order, no stop and no target: the entries, the option bought (ATM, this week), the exit "
              "back at the level and the 60% target are ours. 'Settles below' is one 5-minute close. The distance is 175 points in one example and 160, rounded to 150, in the next, "
              "without a reason: 175 rounded to 100-strikes gives the strikes of both. Yesterday's close is the average price of its last half hour, weighted by volume, as the exchange "
              "works it out. If a strike was not recorded yesterday, its level follows from the middle strike's prices. An option candle on this desk is made of one recorded price a "
              "minute. Left out: the third line, the distance between the two strikes (400 or 300 rupees), which the trader only calls a barrier to watch.")
def _(D, Q):
    key = ("r148", Q["dist"])                                           # the levels use yesterday only
    if key not in D._oc: D._oc[key] = _r148_levels(D, Q["dist"])
    L = D._oc[key]; tf, n = Q["tf"], Q["conf"]; out = []
    if L is None: return []
    for s, (K, lv) in L.items():
        o = D.opt(-s, K, 0)
        if o is None or not lv > 0: continue
        B = opt_bars(o, tf); C = B["c"]; back = np.zeros(B["n"], bool); run = 0; fired = False; hits = []
        for j in range(B["n"]):
            if not np.isfinite(C[j]): continue
            run = run + 1 if C[j] < lv else 0; back[j] = C[j] >= lv
            if not run: fired = False
            if run >= n and not fired and int(B["e"][j]) >= 4: hits.append(int(B["e"][j])); fired = True     # from 09:20 on
        if hits:
            sig = np.zeros(375, bool); sig[np.asarray(B["e"], int)[back]] = True
            out += [I(D, s, m, sig=sig) for m in hits]
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-151-1
@strat("R1-151-1", "Bollinger middle line with Hilega Milega signal, 15-minute", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:30", tf=15, bb_n=20, rsi_n=9, ema_n=3, wma_n=21, slope=1, mid=50.0, stop_n=2),
       notes="The 15-minute NIFTY chart carries the middle Bollinger line (the 20-candle average) and the Hilega Milega indicator (RSI 9 with two averages of it). The first candle that "
             "closes above a rising middle line while Hilega Milega's green line is above its red one buys the ATM call. The mirror, everything pointing down, buys the ATM put. The stop "
             "lies under the lows of the last two candles and under the middle line, whichever is lower (above the highs for a put). The trade is closed when the green line crosses back "
             "through the indicator's middle, or at 15:15; one trade a day, entries until 14:30.",
       filled="The video names no option: the ATM option is bought (this week's expiry). Hilega Milega's settings are only on the screen: the usual public ones are used, RSI 9, its "
              "3-candle EMA as the green line and its 21-candle weighted average as the red one; green above red is the buy signal and the 'zero line' is RSI 50. 'The band points up' "
              "means the middle line is higher than one candle before. The short side is only touched on: the exact mirror is played. No target is given, so none is set. After a very big "
              "opening gap the middle line can be far away: the stop is never more than 600 NIFTY points from the price. Left out: "
              "rising volume, which the trader then drops because the indicator has it built in; 'do not enter at the top' of the indicator, which has no number; the squeeze and the "
              "daily, weekly and monthly charts, shown as background only. Hours and one trade a day are ours.")
def _(D, Q):
    """yesterday's candles (three days) joined in front, so that the first candle is compared with yesterday's last one"""
    tf = Q["tf"]; B = D.bars(tf); days = 3; A = E._bars_all(tf); nb = B.n
    R = np.concatenate([D.ind_prev("rsi", tf, Q["rsi_n"], k=k) for k in range(days, 0, -1)] + [D.ind("rsi", tf, Q["rsi_n"])])
    M_ = np.concatenate([D.ind_prev("sma", tf, Q["bb_n"], k=k) for k in range(days, 0, -1)] + [D.ind("sma", tf, Q["bb_n"])])
    cat = lambda x: np.concatenate([A[x][D.ix - k] for k in range(days, 0, -1)] + [getattr(B, x)])
    C, Hi, Lo = cat("c"), cat("h"), cat("l"); at = np.concatenate([np.full(days * nb, -1), np.arange(nb)])
    ok = np.isfinite(C) & np.isfinite(R) & np.isfinite(M_); C, Hi, Lo, R, M_, at = (x[ok] for x in (C, Hi, Lo, R, M_, at))
    if not (at >= 0).any(): return []
    g, r = E.ema(R, Q["ema_n"]), E.wma(R, Q["wma_n"]); k = Q["slope"]; z = Q["mid"]
    up = np.zeros(len(C), bool); dn = up.copy()
    with np.errstate(invalid="ignore"):
        up[k:] = (C[k:] > M_[k:]) & (M_[k:] > M_[:-k]) & (g[k:] > r[k:]); dn[k:] = (C[k:] < M_[k:]) & (M_[k:] < M_[:-k]) & (g[k:] < r[k:])
        xd, xu = E.cross_dn(g, z), E.cross_up(g, 100 - z)
    today = at >= 0; ex = {}
    for s, x in ((1, xd), (-1, xu)):
        mask = np.zeros(nb, bool); mask[at[today & x]] = True; ex[s] = sig_from(D, tf, mask)
    out = []; w = Q["stop_n"]
    for i in np.flatnonzero(today):
        for s, c in ((1, up), (-1, dn)):
            if not c[i] or c[i - 1]: continue
            st = min(float(Lo[i - w + 1: i + 1].min()), float(M_[i])) if s > 0 else max(float(Hi[i - w + 1: i + 1].max()), float(M_[i]))
            m = int(B.e[at[i]]); px = float(D.Cf[m])
            if s * (px - st) > 600: st = px - s * 600.0                 # after a very big gap the average is far away
            out.append(I(D, s, m, st, sig=ex[s]))
    return out
