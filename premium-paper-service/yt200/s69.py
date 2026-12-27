"""R1-156 R1-166: a pullback above or below two Supertrends, and the 9/21 EMA cross with RSI and the break of a confirmation candle."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, I, hl, sig_from, touch_after

_fin = np.isfinite


def _on(D, tf, *ind):
    """yesterday's complete candles followed by all of today's, as the chart runs on -> (o, h, l, c, [indicator arrays], number of yesterday's)"""
    A, B, i = E._bars_all(tf), D.bars(tf), D.ix - 1; ok = np.flatnonzero(_fin(A["c"][i])); cat = lambda p, t: np.concatenate([p[ok], t])
    X = [cat(A[x][i], getattr(B, x)) for x in "ohlc"]; Z = []
    for name, *a in ind:
        p, t = D.ind_prev(name, tf, *a), D.ind(name, tf, *a); Z.append(tuple(cat(u, v) for u, v in zip(p, t)) if isinstance(t, tuple) else cat(p, t))
    return (*X, Z, len(ok))


# ------------------------------------------------------------------------------------------------------ R1-156
@strat("R1-156", "Dual Supertrend 7/2 and 14/3, entry after a pullback, 5-minute", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", tf=5, f_n=7, f_k=2.0, s_n=14, s_k=3.0, entry="pull", orb=15, sand=2, big=2.0, htf=0, rr_t=1.5,
              keep="both", t_from="09:20", t_to="14:30"),
       notes="The 5-minute NIFTY chart carries two Supertrends, a fast one (7, 2) and a slow one (14, 3); by the entry a candle must have closed beyond the range of the day's first 15 "
             "minutes on the trade's side. When candles close above both lines and a pullback follows (one or more red candles that still close above both), the first green candle buys "
             "the ATM call; the mirror below both lines buys the ATM put. The stop is the slow line at the entry; half is sold at 1.5 times the risk, and the trade, or what is left of "
             "it, is closed when a candle no longer closes beyond both lines, or at 15:15. There is no trade on a very big candle or once price has come back between the lines twice "
             "that day; one trade a day, entries until 14:30.",
       filled="Strike and expiry are not stated: ATM of this week. The video names 1 and 5 minutes for scalping, 5 and 15 for day trades: 5. A pullback is only shown; not said are the "
              "length of the opening range (15 minutes here) and what a very big candle is (over twice the average candle, ATR 14). Of 'two or three' returns between the lines, two "
              "end the day. The target is said as 1:1 or, better, 1:1.5, where 50 to 75% is booked: half here. The trader moves the stop by eye under each new support: instead the "
              "trade is held as long as candles close beyond both lines, their own reason to stay in. Yesterday's candles count for the lines and the pullback. Left out: the quick "
              "entry on the first candle beyond both lines, which they do not prefer; the put entry at the break of the previous candle's low; the next support or resistance as a "
              "target; and following the higher time frame, named without a rule.")
def _(D, Q):
    """call: price above both Supertrends, a pullback of red candles that stays above both, then the first green candle. Mirror for puts."""
    tf = Q["tf"]; B = D.bars(tf); o, h, l, c, ((f, fd), (g, gd), at), n0 = _on(D, tf, ("st", Q["f_n"], Q["f_k"]), ("st", Q["s_n"], Q["s_k"]), ("atr", 14))
    with np.errstate(invalid="ignore"):
        z = np.where((c > f) & (c > g), 1, np.where((c < f) & (c < g), -1, 0))                 # 1 above both, -1 below both, 0 sandwiched
    t0, t1 = E.M(Q["t_from"]), E.M(Q["t_to"]); orm = Q["orb"]; oh, ol = hl(D, 0, orm) if orm else (np.nan, np.nan)
    ht = D.ind("st", Q["htf"], 10, 3.0)[1] if Q["htf"] else None; hp = E.series("st", Q["htf"], 10, 3.0)[1][D.ix - 1] if Q["htf"] else None
    ex = {1: sig_from(D, tf, z[n0:] != 1), -1: sig_from(D, tf, z[n0:] != -1)}                  # held while price stays beyond both lines
    if Q["keep"] == "slow": ex = {1: sig_from(D, tf, c[n0:] < g[n0:]), -1: sig_from(D, tf, c[n0:] > g[n0:])}
    out = []; pull = False; prev = 0; lost = 0; broke = {1: orm == 0, -1: orm == 0}
    for k in range(len(c)):
        if not _fin(c[k]) or not (_fin(f[k]) and _fin(g[k])): continue
        s = int(z[k]); new = s != prev; j = k - n0; m = int(B.e[j]) if j >= 0 else -1
        if j >= 0 and s == 0 and new: lost += 1                                               # price came back between the two lines today
        if orm and m >= orm:                                                                  # a candle after the opening range closed beyond it
            broke[1] |= bool(c[k] > oh); broke[-1] |= bool(c[k] < ol)
        prev = s
        if new: pull = False
        if s == 0: continue
        col = s * (c[k] - o[k]); go = None
        if Q["entry"] == "first": go = (m, None) if new and j >= 0 else None
        elif col < 0:
            pull = True
            if Q["entry"] == "break" and j >= 0:                                              # the other put entry: the next candle breaks the pullback candle
                lv = float(h[k] if s > 0 else l[k]); q = touch_after(D, lv, s, m, min(m + tf, 374))
                if q is not None: go = (q, lv)
        elif col > 0 and pull and j >= 0:
            pull = False
            if Q["entry"] == "pull": go = (m, None)
        if go is None or not broke[s]: continue
        q, lv = go
        if not t0 <= q <= t1: continue
        if Q["sand"] is not None and lost >= Q["sand"]: break                                  # sandwiched too often: no more trades today
        if Q["big"] is not None and h[k] - l[k] > Q["big"] * at[k - 1]: continue               # no entry after a very big candle
        if ht is not None:
            i = D.bars(Q["htf"]).at(q); w = ht[i] if i >= 0 else hp[_fin(hp)][-1]
            if w != s: continue
        out.append(I(D, s, q, float(g[k]), rr=Q["rr_t"], ref=lv, itgt2=None, sig=ex[s]))
    return out


# ------------------------------------------------------------------------------------------------------ R1-166
@strat("R1-166", "EMA 9/21 cross with RSI 50, confirmation candle break", "buy",
       P=dict(strike="atm", expiry="near", maxn=2, tx="15:15", tf=5, fast=9, slow=21, rsi_n=14, rsi_gap=0, ex=70, stop="candle", conf="cross", wait=0, t_from="09:20", t_to="14:30"),
       notes="On the 5-minute NIFTY chart, after the 9 EMA crosses above the 21 EMA, the first candle that closes above the 9 EMA with RSI 14 above 50 is the confirmation candle; when "
             "NIFTY then trades above its high, the ATM call is bought. The mirror (cross down, a close below the 9 EMA, RSI below 50, a break of that candle's low) buys the ATM put. The "
             "stop is the other end of the confirmation candle. The trade is closed when RSI crosses 70 (30 for a put), when a candle closes back across the 21 EMA, or at 15:15. At most "
             "two trades a day, entries until 14:30.",
       filled="The video names no option: the ATM option is bought (this week's expiry); it names no market either: NIFTY's chart. For the stop the trader first gives the confirmation "
              "candle's low (high for a sale), then also allows the 21 EMA when that looks too near or too far for one's own risk, without a limit: the candle is used. The candle of "
              "the cross itself may be the confirmation candle, since all the rules can be met at its close. The break may come on any later candle; the set-up is dropped if a candle "
              "first closes back across the 21 EMA or the averages cross back. A cross late yesterday may be confirmed today. Two trades a day follow the trader's 'one or two'; the "
              "hours are ours.")
def _(D, Q):
    """call: EMA 9 crosses above EMA 21; the first candle with close > EMA 9 > EMA 21 and RSI > 50 is the confirmation candle; buy when NIFTY trades above its high"""
    tf = Q["tf"]; B = D.bars(tf); o, h, l, c, (f, g, rs), n0 = _on(D, tf, ("ema", Q["fast"]), ("ema", Q["slow"]), ("rsi", Q["rsi_n"]))
    t0, t1 = E.M(Q["t_from"]), E.M(Q["t_to"]); hi = Q["ex"]; n = len(c); out = []; idx = [k for k in range(n) if _fin(c[k]) and _fin(f[k]) and _fin(g[k]) and _fin(rs[k])]
    with np.errstate(invalid="ignore"):
        pr = np.concatenate([[np.nan], rs[:-1]])
        xc = ((rs >= hi) & (pr < hi)) | (c < g); xp = ((rs <= 100 - hi) & (pr > 100 - hi)) | (c > g)
    ex = {1: sig_from(D, tf, xc[n0:]), -1: sig_from(D, tf, xp[n0:])}
    Ee = [int(B.e[k - n0]) if k >= n0 else -1 for k in idx]; side = 0; wait = False; pd = 0
    for a, k in enumerate(idx):
        d = f[k] - g[k]; s = 1 if d > 0 else -1 if d < 0 else pd; new = bool(pd) and s != pd; pd = s; m = Ee[a]
        if new: side, wait = s, True                                                            # a fresh cross: wait for its confirmation candle
        if not wait or (new and Q["conf"] == "after"): continue
        if not (side * (c[k] - f[k]) > 0 and side * (rs[k] - 50) > Q["rsi_gap"]): continue
        wait = False
        if k < n0: continue                                                                     # confirmed yesterday: that trade belonged to yesterday
        lv = float(h[k] if side > 0 else l[k]); q = touch_after(D, lv, side, m, min(t1, m + Q["wait"] * tf) if Q["wait"] else t1)
        if q is None or q < t0: continue
        mid = [i for x, i in enumerate(idx[a:], a) if Ee[x] < q]                                # the candles complete before the break, from the confirmation candle on
        if any(side * (c[i] - g[i]) < 0 or side * (f[i] - g[i]) < 0 for i in mid): continue     # closed back across EMA 21, or the EMAs crossed back, before the break
        st = float(g[mid[-1]]) if Q["stop"] == "ema" else float(l[k] if side > 0 else h[k])
        if side * (lv - st) > 0: out.append(I(D, side, q, st, ref=lv, sig=ex[side]))
    return out
