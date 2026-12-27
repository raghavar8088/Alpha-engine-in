"""R1-119 (sweep of the first 15 minutes' high or low, reversal, fair value gap) and R1-142 (9/21 EMA cross with VWAP and ADX)."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, sig_from


# ------------------------------------------------- 119: sweep of the first 15 minutes, reversal, fair value gap
def _r119(D, Q):
    """1-minute NIFTY, written for the short; the long runs the same code on the negated prices. Sweep: NIFTY trades above the high of the
    first 15 minutes, later above the day's high so far. Change of character: a candle closes below the last swing low. Then sell at
    once if the day's high (the stop) is near enough, else wait until price comes back up into a fair value gap that the fall left in
    the upper half of its move. One trade per sweep: after it only a new day high starts a new set-up."""
    a = int(Q["rng_min"]); n = int(Q["pv"]); t0, t1 = T(Q["t_from"]), min(T(Q["t_to"]), 373); out = []
    for s in (-1, 1):
        k = -s; O, C = (k * D.O).tolist(), (k * D.C).tolist()
        H, L = ((k * x).tolist() for x in ((D.H, D.L) if k > 0 else (D.L, D.H)))
        first = [v for v in H[:a] if v == v]
        if not first: continue
        hi = max(first); x = -1; used = True; low = chg = None; gaps = []; g = -1; sw = None      # g: last green candle, sw: last swing low

        def order(q, stop, tag):
            """the short at candle q's close, or None when the previous swing low pays too little"""
            stop += Q["buf"]; R = stop - C[q]; swing = min(v for v in L[max(0, x - Q["swing_n"]): q + 1] if v == v)
            tgt = swing if Q["tgt"] == "swing" else C[q] - float(Q["tgt"][2:]) * R
            if R <= 0 or C[q] - tgt < Q["rr_min"] * R or C[q] <= tgt: return None
            return I(D, s, q, k * stop, tgt=k * tgt, max_losses=2, tag=tag)

        for q in range(t1 + 1):
            if C[q] != C[q]: continue
            if q >= a:
                if H[q] > hi: hi, x, low, chg, gaps, used = H[q], q, L[q], None, [], False         # a sweep: the set-up starts anew
                if not used:
                    low = min(low, L[q])
                    for z in list(gaps):                                                           # 3. back up into a gap
                        bot, top, stop = z; stop = hi if Q["stop_at"] == "ext" else stop
                        if H[q] < bot + Q["tap"] * (top - bot): continue
                        upper = (bot + top) / 2 >= low + Q["prem"] * (hi - low)                    # the gap's middle, against the fall so far
                        if chg is not None and q - chg <= Q["wait"] and q >= t0 and upper and H[q] < stop + Q["buf"]:
                            it = order(q, stop, "back in the fair value gap")
                            if it is not None: out.append(it); used = True; break
                        if H[q] > top: gaps.remove(z)                                              # traded through: filled
                    if not used and chg is None:                                                   # 2. the change of character
                        lv = {"opp": L[g] if g >= 0 else None, "ext": L[x] if q > x else None, "swing": sw}[Q["chg"]]
                        if lv is not None and C[q] < lv:
                            chg = q
                            it = order(q, hi, "reversal after the sweep") if q >= t0 and hi - C[q] <= Q["direct"] else None
                            if it is not None: out.append(it); used = True
                    if q - 2 >= x and C[q - 1] == C[q - 1] and L[q - 2] - H[q] >= max(Q["gmin"], 0.05):    # a bearish gap of candles q-2..q
                        gaps.append((H[q], L[q - 2], max(H[q - 2], H[q - 1])))
            if C[q] > O[q]: g = q
            p = q - n                                                       # is candle p a swing low? after the day-high candle x the
            left = L[max(p - n, x + 1 if p > x else 0): max(p, 0)]          # candles up to x do not count: the first dip off the high
            if p >= n and all(v > L[p] for v in left) and all(v >= L[p] for v in L[p + 1: q + 1]): sw = L[p]
    return sorted(out, key=lambda z: z["m"])


@strat("R1-119", "Sweep of the first 15 minutes' high or low, reversal, fair value gap, 1-minute", "buy",
       P=dict(maxn=5, rng_min=15, chg="swing", pv=2, direct=20.0, gmin=0.0, prem=0.5, tap=0.0, wait=375, stop_at="gap", buf=0.0, tgt="swing",
              swing_n=20, rr_min=1.0, t_from="09:30", t_to="14:55"),
       notes="1-minute NIFTY with the high and low of the first 15 minutes. When NIFTY trades above that high, or later above the day's high, the stops up there "
             "count as taken; the reversal shows when a candle then closes below the last swing low. The ATM put of this week is bought at that close if the "
             "day's high, which is then the stop, is at most 20 points away; otherwise when NIFTY comes back up into a fair value gap in the upper half of the "
             "fall, with the stop above the candles of that gap. The target is the previous swing low; a sweep of the low mirrors all this with the call. "
             "Every sweep gives one trade; two losing trades, or five trades, end the day (bought from 9:30 to 14:55, out by 15:15).",
       filled="The video names no option: the ATM option is bought. Which candle's low must break is not clear from the captions: the last swing low, with two "
              "candles on each side. How small a stop allows the direct entry is not said: 20 NIFTY points; on the live day shown 19 were taken at once, 21 and more "
              "were waited for. The gap is three candles of which the first and the third do not overlap; its middle must lie in the half nearer to the day's "
              "high (low for calls), and it is bought in the first minute that reaches it. The previous swing is the lowest low since 20 minutes before the "
              "day's high and must pay at least what is risked, as the trader wants 'a fairly good target'. The waiting has no time limit, but a new high of "
              "the day starts all over. Left out: the 15-minute levels the trader marks by eye before the open. The hours are ours; the trader still waits for "
              "an entry at 2:56 pm.")
def _(D, Q): return _r119(D, Q)


# ----------------------------------------------------------------------------- 142: 9/21 EMA cross, VWAP side, ADX over 20
_S142 = {}
E._ON_SETUP.append(_S142.clear)


def _signals142(Q):
    """the whole NIFTY chart, days running on: after each cross of the two EMAs the first candle that confirms it, +1 / -1 at that candle
    -> [index days, candles]. A candle confirms when it lies wholly beyond VWAP, closes beyond both EMAs and has ADX above the limit."""
    key = tuple(Q[n] for n in ("tf", "fast", "slow", "adx_n", "adx_min", "gap", "whole", "carry"))
    if key in _S142: return _S142[key]
    tf = Q["tf"]; B = E._bars_all(tf); f, w = E.series("ema", tf, Q["fast"]), E.series("ema", tf, Q["slow"]); ax = E.series("adx", tf, Q["adx_n"])[0]
    tp = E.NIFTY.X[:, :, 1:4].mean(2); ok = np.isfinite(tp)                         # VWAP: the day's average price, equal weight per minute
    vw = (np.cumsum(np.where(ok, tp, 0.0), 1) / np.maximum(np.cumsum(ok, 1), 1))[:, B["e"]]
    c = B["c"]; lo, hi = (B["l"], B["h"]) if Q["whole"] else (c, c)
    with np.errstate(invalid="ignore"):
        side = np.sign(f - w); up = (ax > Q["adx_min"]) & (lo > vw + Q["gap"]) & (c > f) & (c > w)
        dn = (ax > Q["adx_min"]) & (hi < vw - Q["gap"]) & (c < f) & (c < w)
    out = np.zeros(c.shape, np.int8); cur = 0; fresh = False
    for i in range(c.shape[0]):
        if not Q["carry"]: fresh = False
        for j in np.flatnonzero(np.isfinite(c[i]) & np.isfinite(side[i])).tolist():
            s = int(side[i, j])
            if s and s != cur: fresh = cur != 0; cur = s                         # a cross (yesterday's last candle counts as the one before)
            if fresh and s and (up if s > 0 else dn)[i, j]: out[i, j] = s; fresh = False
    _S142[key] = out; return out


def _r142(D, Q):
    tf = Q["tf"]; B = D.bars(tf); w = D.ind("ema", tf, Q["slow"]); f = D.ind("ema", tf, Q["fast"]); t0, t1 = T(Q["t_from"]), T(Q["t_to"]); out = []
    row = _signals142(Q)[D.ix]
    for j in np.flatnonzero(row).tolist():
        e = int(B.e[j]); s = int(row[j])
        if not t0 <= e <= t1 or not np.isfinite(B.c[j]): continue
        it = I(D, s, e, float(w[j]), rr=None if Q["exit"] == "cross" else Q["rr_t"], tag="EMA cross confirmed")
        if Q["exit"] != "rr":
            with np.errstate(invalid="ignore"): it["sig"] = sig_from(D, tf, s * (f - w) < 0)            # the next crossover
        out.append(it)
    return out


@strat("R1-142", "9/21 EMA cross confirmed by the VWAP side and ADX above 20, 5-minute", "buy",
       P=dict(maxn=1, tf=5, fast=9, slow=21, adx_n=14, adx_min=20.0, gap=0.0, whole=True, carry=True, exit="rr", rr_t=2.0,
              t_from="09:20", t_to="14:30"),
       notes="5-minute NIFTY with the 9 and 21 EMA, VWAP and ADX (14). Once the 9 EMA has crossed above the 21 EMA, the first candle that lies wholly above VWAP, "
             "closes above both averages and has ADX above 20 buys the ATM call of this week at its close; its colour does not matter, and it may come many "
             "candles after the cross. The mirror, wholly below VWAP, buys the put. The stop is the value of the 21 EMA at that candle, the target twice the "
             "risk, both watched on NIFTY. One trade a day, bought from 9:20 to 14:30 and out by 15:15.",
       filled="The video names no option: the ATM option is bought. Market and candle size are not named either: NIFTY on 5 minutes. The 'gap between price and VWAP' "
              "has no size: the whole candle must lie beyond the line, and the candle that crosses it does not count. NIFTY has no volume of its own, so "
              "VWAP is the day's average price here. How long a cross stays valid is not said: until the averages cross back, also overnight, and it gives one "
              "signal. Left out: holding on to the next cross of the averages, which the trader allows in place of the 1:2 target. The hours and one trade "
              "a day are ours.")
def _(D, Q): return _r142(D, Q)
