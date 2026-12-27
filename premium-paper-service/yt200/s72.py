"""R1-157-2 R1-163: one side of the 9:20 straddle bought while its combined price is above VWAP, and a 1-minute 9/21 EMA pullback scalp."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I


# ------------------------------------------------------------------------------------------------------ R1-157-2
def _legs(D, K, get):
    """the 1-minute combined call + put price of strike K -> dict o h l c v [375], or None. get(s) gives the option dict."""
    c, p = get(1), get(-1)
    if c is None or p is None: return None
    f = {}
    for n, o in (("c", c), ("p", p)):
        cf = np.asarray(o["cf"], float)
        for k in "ohl":
            x = np.asarray(o[k], float); f[n + k] = np.where(np.isfinite(x), x, cf)
        f[n + "c"] = cf
    v = np.nan_to_num(np.asarray(c["v"], float)) + np.nan_to_num(np.asarray(p["v"], float))
    return {"o": f["co"] + f["po"], "c": f["cc"] + f["pc"], "a": f["ch"] + f["pl"], "b": f["cl"] + f["ph"],
            "hh": f["ch"] + f["ph"], "ll": f["cl"] + f["pl"], "v": v,
            "ok": np.isfinite(np.asarray(c["c"], float)) | np.isfinite(np.asarray(p["c"], float))}


def _candle_hl(X, hl):
    """high and low of the combined minute. 'pair': the call's high comes with the put's low and the other way round; 'sum': high + high"""
    if hl == "sum": return X["hh"], X["ll"]
    A = np.stack([X["o"], X["c"], X["a"], X["b"]]); return A.max(0), A.min(0)


def _straddle(D, K, hl="pair"):
    """today's combined price of strike K -> (close, vwap, high, low, printed) arrays [375], or None"""
    X = _legs(D, K, lambda s: D.opt(s, K, 0))
    if X is None: return None
    h, l = _candle_hl(X, hl); tp = (h + l + X["c"]) / 3; ok = np.isfinite(tp) & X["ok"]; v = np.where(ok, X["v"], 0.0)
    cv = np.cumsum(v); cs = np.cumsum(np.where(ok, tp, 0.0) * v)
    with np.errstate(invalid="ignore", divide="ignore"):
        vw = np.where(cv > 0, cs / np.maximum(cv, 1e-9), np.nan)
    c = np.where(np.arange(375) <= (D.cut if D.cut is not None else 374), X["c"], np.nan)
    return c, vw, h, l, ok


def _straddle_st(D, K, h, l, c, ok, n, mult, hl):
    """Supertrend direction [375] on the combined 1-minute chart, run on from the last 150 minutes of the day before (same two contracts)"""
    key = ("r1b32st", K, n, mult, hl)
    if key in D._oc: return D._oc[key]
    H, L, C = (np.where(ok, x, np.nan) for x in (h, l, c))
    P = _legs(D, K, lambda s: D.opt_prev(s, K, 0, 1)); k = 0
    if P is not None:
        ph, pl = _candle_hl(P, hl); k = 150
        H, L, C = (np.concatenate([np.where(P["ok"], a, np.nan)[-150:], b]) for a, b in ((ph, H), (pl, L), (P["c"], C)))
    dr = E.supertrend(H, L, C, n, mult)[1][k:]
    out = E.ffill(dr)                                        # a minute without a print keeps the direction
    if D.cut is not None: out[D.cut + 1:] = np.nan
    D._oc[key] = out; return out


@strat("R1-157-2", "Straddle above VWAP: buy one side on 1-minute Supertrend 20,2", "buy",
       P=dict(strike="sig", maxn=99, tx="15:25", at="09:20", st_n=20, st_k=2.0, sl=13.6, vwap_exit=False, way="at", hl="pair", last="15:10"),
       notes="The strike at the money at 9:20 is kept all day, and the prices of its call and put are added into one 1-minute chart with VWAP and a Supertrend (20, 2) on it. When this "
             "combined price is above its VWAP and the Supertrend is up, one option of that strike is bought at the close of the minute in which both become true: the call if NIFTY "
             "stands above its 9:20 price, the put if below. It is sold when the combined Supertrend turns down, at a stop 13.6 rupees under the buying price, or at 15:25. Every new "
             "signal from 9:20 to 15:10 is taken, until the day's buys have together lost 13.6 rupees.",
       filled="The trader's 30-point stop, and the rule to stop buying for the day after losing 30 points, are for Bank Nifty: divided by 2.2 they are 13.6 rupees on NIFTY. How to tell "
              "the market's side is not said, only 'the market had fallen, so the put': here NIFTY's price now against that at 9:20. The expiry is not stated: this week's. An option "
              "candle on this desk is made of one recorded price a minute: the combined candles, their VWAP and Supertrend come from those prices and the traded volume of both options. "
              "The last entry at 15:10 and the exit at 15:25 follow the expiry-day example, bought at 3:06 pm and held into the 3:20s; the trader's expiry-day 'zero to hero' trade is "
              "this same rule. Left out: leaving as soon as the price falls under VWAP, which the trader also allows; the looser stop of 10 to 15 combined points; and selling both "
              "options under VWAP, the video's other method.")
def _(D, Q):
    m0 = T(Q["at"]) - 1
    if not np.isfinite(D.Cf[m0]): return []
    K = D.atm(m0); S = _straddle(D, K, Q["hl"])
    if S is None: return []
    c, vw, h, l, ok = S; dr = _straddle_st(D, K, h, l, c, ok, Q["st_n"], Q["st_k"], Q["hl"])
    with np.errstate(invalid="ignore"):
        good = (c > vw) & (dr > 0); ex = dr < 0
        if Q["vwap_exit"]: ex = ex | (c < vw)
    out = []; prev = False; lost = 0.0; pos = None; last = T(Q["last"]); sl = float(Q["sl"])
    for q in range(m0, last + 1):
        if pos is not None:                                  # follow the open buy with the taught exits, for the day's loss limit
            o, p0 = pos; lo = o["l"][q]
            if np.isfinite(lo) and lo <= p0 - sl: lost -= sl; pos = None
            elif ex[q]: lost += float(o["cf"][q]) - p0; pos = None
            if lost <= -sl: break
        g = bool(good[q])
        if g and not prev and pos is None:
            ref = float(D.Cf[m0]) if Q["way"] == "at" else D.open if Q["way"] == "open" else float(D.Cf[max(q - 15, 0)])
            d = float(D.Cf[q]) - ref; s = 1 if d > 0 else -1
            o = D.opt(s, K, 0)
            if d != 0 and E.fresh(o, q):
                out.append({"s": s, "m": q, "K": K, "e": 0, "pstop_pts": sl, "sig": ex}); pos = (o, float(o["cf"][q]))
            else: g = False                                  # no side yet: look again next minute
        prev = g
    return out


# ------------------------------------------------------------------------------------------------------ R1-163
def _levels15(D, m, s, days):
    """turning points on 15-minute candles closed by minute m (a high above both neighbours for s = 1, a low below both for s = -1),
    from `days` days before until now"""
    A = E._bars_all(15); k = "h" if s > 0 else "l"; B = D.bars(15); j = B.at(m)
    x = np.concatenate([A[k][D.ix - days: D.ix].reshape(-1), getattr(B, k)[: j + 1]]); x = x[np.isfinite(x)] * s
    if len(x) < 3: return np.array([])
    i = np.flatnonzero((x[1:-1] > x[:-2]) & (x[1:-1] >= x[2:])) + 1
    return x[i] * s


@strat("R1-163", "1-minute 9/21 EMA cross, pullback then break, RSI check", "buy",
       P=dict(maxn=1, hold=3, fast=9, slow=21, rsi_up=54.0, slope=1, pb=2, gap_atr=1.0, min_rr=1.0, last="14:30"),
       notes="On the 1-minute NIFTY chart, after the 9 EMA crosses above the 21 EMA, neither the cross nor the first breakout is bought: a pullback must follow, at least two candles "
             "without a new high, one of them red. When a later candle trades above the previous high with both averages rising and RSI 14 at 54 or more, the ATM call is bought; the "
             "mirror buys the ATM put at the previous low with RSI at 46 or less. The stop is the far end of the pullback, the target the next turning point of the 15-minute chart at "
             "least as far away as the stop. The trade lasts three minutes at most and is left at once when a candle of the other colour closes far from the 9 EMA; one trade a day, from "
             "9:20 to 14:30.",
       filled="The stop is only pointed at on the screen: the pullback's far end, at least 2 NIFTY points from the price. Not stated: how long a pullback is (two candles), the RSI for "
              "puts (46, the mirror of 54; the trader would like 60 for calls but accepts 54), which level is the next support or resistance (15-minute turning points of the last ten "
              "days; without one there is no target), and how far is 'a big gap' to the 9 EMA (one average 1-minute candle, ATR 14). Three minutes is the trader's 'two to three candles "
              "at most'. ATM or one strike either side is allowed: ATM of this week. Hours and one trade a day are ours. Left out: good volume on the cross, for which no measure is "
              "given (NIFTY itself has none), and the nearer first target, an old low shown only on the screen.")
def _(D, Q):
    f, w = Q["fast"], Q["slow"]; P = D.prev_minutes(1); cat = lambda a, b: np.concatenate([a, b])
    get = lambda n, *a: cat(D.ind_prev(n, 1, *a), D.ind(n, 1, *a))
    ef, es, rs, at = get("ema", f), get("ema", w), get("rsi", 14), get("atr", 14)
    o, h, l, c = (cat(P[:, i], x) for i, x in enumerate((D.O, D.H, D.L, D.C)))
    idx = np.flatnonzero(np.isfinite(c) & np.isfinite(es) & np.isfinite(ef))
    o, h, l, c, ef, es, rs, at = (x[idx].tolist() for x in (o, h, l, c, ef, es, rs, at)); mins = (idx - 375).tolist()
    ex = {1: np.zeros(375, bool), -1: np.zeros(375, bool)}
    for i, q in enumerate(mins):
        if q < 0: continue
        g = Q["gap_atr"] * at[i]
        if c[i] < o[i] and c[i] - ef[i] >= g: ex[1][q] = True
        if c[i] > o[i] and ef[i] - c[i] >= g: ex[-1][q] = True
    a, b = T("09:20"), T(Q["last"]); n = Q["slope"]; out = []
    side = 0; lv = far = 0.0; k = 0; opp = False              # side of the cross, level, end of the retracement, candles since the level
    for i in range(1, len(c)):
        now = 1 if ef[i] > es[i] else -1 if ef[i] < es[i] else side
        if now != side:                                       # a new cross (the run's first candle has no known cross: side 0)
            crossed = (ef[i - 1] - es[i - 1]) * now <= 0
            side = now if crossed else 0
            lv = h[i] if now > 0 else l[i]; k = 0; opp = False; far = l[i] if now > 0 else h[i]; continue
        if side == 0: continue
        s = side; x = h[i] if s > 0 else l[i]; y = l[i] if s > 0 else h[i]
        if s * (x - lv) > 0:                                  # trades beyond the previous high / low
            q = mins[i]
            if k >= Q["pb"] and opp and a <= q <= b and i >= n:
                r = rs[i] if s > 0 else 100 - rs[i]
                if s * (ef[i] - ef[i - n]) > 0 and s * (es[i] - es[i - n]) > 0 and r >= Q["rsi_up"]:
                    ref = float(c[i]); risk = s * (ref - float(far))
                    if risk > 0:
                        risk = max(risk, 2.05)                # the stop is at least 2 NIFTY points away
                        L = _levels15(D, q, s, 10); L = L[s * (L - ref) >= Q["min_rr"] * risk]
                        tgt = float(s * np.min(s * L)) if len(L) else None
                        out.append(I(D, s, q, ref - s * risk, tgt=tgt, sig=ex[s]))
            lv = x; k = 0; opp = False; far = y
        else:
            far = y if k == 0 else (min(far, y) if s > 0 else max(far, y)); k += 1; opp = opp or s * (c[i] - o[i]) < 0
    return out
