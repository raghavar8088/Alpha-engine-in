"""R1-084 (a swing break confirmed by the open interest of two in-the-money strikes) and R1-116 (3-minute candles clear of the Smoothed Heikin Ashi, 5-minute RSI)."""
import math

import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, sig_from


NAN = float("nan")


# --------------------------------------------------------------------------------------- 084: open interest of two ITM strikes
def _pivot(X, i, k, s):
    """is candle i a swing high (s 1, X = highs) / swing low (s -1, X = lows)? k candles after it, up to k of today's before it"""
    v = X[i]; return all(s * (v - x) > 0 for x in X[max(0, i - k): i]) and all(s * (v - x) >= 0 for x in X[i + 1: i + k + 1])


def _r084(D, Q):
    """5-minute NIFTY: a close beyond the last swing high / low gives the direction (calls also need the retest); the trade is taken at
    the first close at which the OI of the round-figure ITM call and ITM put has moved the right way since the break: call OI down and
    put OI up -> buy the call; put OI down and call OI up -> buy the put. A break stays valid until the next break on either side."""
    tf = Q["tf"]; B = D.bars(tf); k = Q["sw"]; n = Q["oi_n"]; g = Q["min_chg"]; step = Q["step"]; t0, t1 = T(Q["t_from"]), T(Q["last"])
    lev = {1: None, -1: None}; first = Q["lvl"] == "first30"; S = None; out = []; H, L, C = B.h.tolist(), B.l.tolist(), B.c.tolist(); cache = {}

    def oi(cp, K, m):                                                   # the contract's last open interest at or before minute m
        if (cp, K) not in cache:
            o = D.opt(cp, K, 0); cache[cp, K] = E.ffill(o["oi"]) if o is not None else None
        x = cache[cp, K]; return float(x[m]) if x is not None else NAN

    for j in range(B.n):
        e = int(B.e[j]); c = C[j]
        if e > t1: break
        if not np.isfinite(c): continue
        # 1. the levels known before this candle
        if Q["lvl"] == "first30":
            if first and B.a[j] >= 30: lev = {1: max(H[:j]), -1: min(L[:j])}; first = False
        elif j - 1 - k >= 0:                                            # a swing point the candle before this one has confirmed
            i = j - 1 - k
            for s, X in ((1, H), (-1, L)):
                if _pivot(X, i, k, s) and (Q["lvl"] == "swing" or all(s * (x - X[i]) <= 0 for x in X[:j])): lev[s] = X[i]
        # 2. the break: a close beyond the level (each level counts once); the two strikes are read off the price now
        for s in (1, -1):
            if lev[s] is not None and s * (c - lev[s]) > 0:
                kc, kp = int(math.floor(c / step)) * step, int(math.ceil(c / step)) * step
                S = {"s": s, "j": j, "lv": lev[s], "kc": kc, "kp": kp, "touch": False, "oc": oi(1, kc, e), "op": oi(-1, kp, e)}
                lev[s] = None
        if S is None: continue
        s, d = S["s"], j - S["j"]
        if Q["wait"] and d > Q["wait"]: S = None; continue
        # 3. the retest: price back at the broken level, then a close beyond it again
        if Q["retest"] == "both" or (Q["retest"] == "call" and s > 0):
            if d > 0 and s * ((L[j] if s > 0 else H[j]) - S["lv"]) <= 0: S["touch"] = True
            if not S["touch"] or s * (c - S["lv"]) <= 0: continue
        # 4. the open interest of the two strikes, against the break candle's close (or n candles back)
        if n == 0:
            if d == 0: continue
            oc0, op0 = S["oc"], S["op"]
        else:
            if j < n: continue
            e0 = int(B.e[j - n]); oc0, op0 = oi(1, S["kc"], e0), oi(-1, S["kp"], e0)
        oc1, op1 = oi(1, S["kc"], e), oi(-1, S["kp"], e)
        if not (oc0 > 0 and op0 > 0 and np.isfinite(oc1) and np.isfinite(op1)): continue
        dc, dp = oc1 / oc0 - 1, op1 / op0 - 1
        own, oth = (dc, dp) if s > 0 else (dp, dc)                      # own: OI of the side bought, must fall; oth: the other side, must build
        if not (own < 0 and own <= -g) or (Q["both"] and not (oth > 0 and oth >= g)) or e < t0: continue
        stop = None
        if Q["nstop"]:
            a = max(0, j - Q["nstop"] + 1); stop = min(L[a: j + 1]) if s > 0 else max(H[a: j + 1])
        out.append(I(D, s, e, stop, tag="break confirmed by open interest")); S = None
    return out


@strat("R1-084", "Swing break confirmed by the open interest of an in-the-money call and put", "buy",
       P=dict(maxn=2, pstop=0.3, ptgt=0.6, tf=5, sw=2, lvl="swing", retest="call", step=100, oi_n=0, min_chg=0.0, both=True, wait=0,
              nstop=0, t_from="09:20", last="14:30"),
       notes="5-minute NIFTY gives the side: a close above the last swing high means calls, a close below the last swing low means puts; for a call NIFTY must "
             "then also come back to the broken high and close above it again. At the break two round-hundred strikes just in the money are marked, a call and a "
             "put of this week (at NIFTY 24,169 the 24,100 call and the 24,200 put). The ATM call is bought at the first close at which that call's open "
             "interest is lower and that put's higher than at the break, the ATM put when it is the other way round; without such a move there is no trade. "
             "The option is sold at a loss of 30%, a gain of 60% or at 15:15; at most two trades a day, bought from 9:20 to 14:30.",
       filled="The levels are only pointed at on the chart: here a swing has two candles on each side, among today's candles. How far the open interest must move is "
              "not said: any change since the break counts, but it must be there on both sides, as the trader wants it for a quick trade. The retest is spoken of "
              "for the upside only, so a put needs none. A break stays valid until the next one. Which option to buy, the stop and the target are left to the viewer: "
              "ATM, and 30% and 60% of the price paid (a percentage is one of the stops the trader names). Left out: such a trade 'should be over in 15 to 30 "
              "minutes', because it is an expectation and not a rule for selling. Taught for NIFTY and SENSEX, played on NIFTY. The hours and two trades a day "
              "are ours.")
def _(D, Q): return _r084(D, Q)


# --------------------------------------------------------------------------- 116: 3-minute Smoothed Heikin Ashi, 5-minute RSI
_C = {}
E._ON_SETUP.append(_C.clear)


def _cont(tf, key, fn):
    """a custom indicator fn(o, h, l, c) on the continuous NIFTY tf-minute series (days running on; on the live desk only the last weeks, like
    the engine's own indicators: the warm-up is far shorter) -> tuple of [days, candles]"""
    k = (tf, key)
    if k not in _C:
        B = E._bars_all(tf); n, nb = B["c"].shape; w = min(n, E.NIFTY.CAP.get(tf, n)) if E.NIFTY.live else n
        r = fn(*(np.asarray(B[z][-w:], float).reshape(-1) for z in "ohlc"))
        _C[k] = tuple(np.concatenate([np.full((n - w, nb), np.nan), np.asarray(x, float).reshape(w, nb)]) for x in r)
    return _C[k]


def _today(D, arr, tf):
    """today's row of a _cont array, hidden after the look-ahead cut like D.ind"""
    return D._mask_b(np.array(arr[D.ix], float), E._bars_all(tf)["e"])


def _sha(tf, n1, n2):
    """Smoothed Heikin Ashi candles as the public TradingView script draws them: EMA n1 of open / high / low / close, Heikin Ashi
    candles of those, EMA n2 of the result -> (open, high, low, close); green when close >= open"""
    def fn(o, h, l, c): return tuple(E.ema(x, n2) for x in E.heikin(*(E.ema(x, n1) for x in (o, h, l, c))))
    return _cont(tf, ("sha", n1, n2), fn)


def _rsi_avg(tf, n, k, kind):
    """RSI n of the tf-minute closes and its k-candle average ('ema' or 'sma')"""
    def fn(o, h, l, c): r = E.rsi(c, n); return r, (E.ema if kind == "ema" else E.sma)(r, k)
    return _cont(tf, ("rsi", n, k, kind), fn)


def _r116(D, Q):
    """3-minute NIFTY: a green candle wholly above the overlay but close to it while the overlay is green (red, wholly below, for
    puts), with the last closed 5-minute RSI above (below) its average -> buy at the close. After a signal, or a candle too far away,
    price must first be back at the overlay. Out when the overlay changes colour at a 3-minute close; stop beyond the previous candle."""
    tf = Q["tf"]; B = D.bars(tf); so, sh, sl, sc = (_today(D, x, tf) for x in _sha(tf, Q["n1"], Q["n2"]))
    rt = Q["rsi_tf"]; R = _rsi_avg(rt, Q["rsi_n"], Q["ma_n"], Q["ma"]); rs, ra = (_today(D, x, rt) for x in R); Br = D.bars(rt)
    y = [x[D.ix - 1] for x in R]; ok = np.isfinite(y[0]) & np.isfinite(y[1]); y = (y[0][ok][-1], y[1][ok][-1]) if ok.any() else (NAN, NAN)
    t0, t1 = T(Q["t_from"]), T(Q["t_to"]); lv = Q["lvl"]; out = []
    with np.errstate(invalid="ignore"):
        grn, red = sc >= so, sc < so
    ex = {1: sig_from(D, tf, red), -1: sig_from(D, tf, grn)}
    for s in (1, -1):
        armed = not Q["fresh"]; col = grn if s > 0 else red             # fresh: the day must first show a candle at the overlay
        gap = B.l - sh if s > 0 else sl - B.h                           # points between the whole candle (wicks too) and the overlay
        for j in range(B.n):
            e = int(B.e[j])
            if e > t1: break
            if not np.isfinite(B.c[j]): continue
            if not gap[j] > 0: armed = True; continue                   # touches the overlay or is beyond it: sideways
            if Q["far"] and gap[j] > Q["far"]: armed = False; continue  # too far: wait until price is back at the overlay
            if not armed or not col[j] or e < t0 or s * (B.c[j] - B.o[j]) <= 0: continue
            q = Br.at(e); a, b = (rs[q], ra[q]) if q >= 0 else y        # the last closed 5-minute candle (yesterday's before the first)
            if not s * (a - b) > 0 or (lv and not s * (a - 50) > lv - 50): continue
            if Q["stop"] == "sha": stop = sl[j] if s > 0 else sh[j]
            else:
                x = [j - 1, j] if Q["stop"] == "prev" and j > 0 else [j]; stop = np.nanmin(B.l[x]) if s > 0 else np.nanmax(B.h[x])
            stop = float(stop) - s * Q["buf"]; kw = {}
            if Q["half"]: kw = dict(pts=Q["half"], itgt2=None, ibe=float(Q["half"] / abs(D.Cf[e] - stop)))   # half off early, the rest at cost
            out.append(I(D, s, e, stop, sig=ex[s], tag="candle clear of the overlay", **kw)); armed = False
    return sorted(out, key=lambda x: x["m"])


@strat("R1-116", "3-minute candle clear of the Smoothed Heikin Ashi, 5-minute RSI as filter", "buy",
       P=dict(maxn=3, tf=3, n1=10, n2=10, rsi_tf=5, rsi_n=14, ma="ema", ma_n=9, lvl=0, fresh=False, far=20.0, stop="prev", buf=0.0, half=0.0,
              t_from="09:20", t_to="14:30"),
       notes="3-minute NIFTY with Smoothed Heikin Ashi candles laid over it, and RSI (14) with its 9 EMA on 5 minutes. When the overlay is green and the RSI is above "
             "its average, a green candle that lies wholly above the overlay, but close to it, buys the ATM call of this week at its close; the mirror (overlay "
             "and candle red, wholly below it, RSI under its average) buys the put. The stop is the low of the previous or the signal candle, whichever is "
             "lower (the high for a put). There is no target: the option is sold when a candle closes with the overlay in the other colour. Each move away from the "
             "overlay gives one trade, at most three a day, bought from 9:20 to 14:30 and out by 15:15.",
       filled="The lengths of the overlay are never spoken: 10 and 10, which we take to be the public TradingView script's own setting. The captions are poor: they "
              "garble the indicator's name (read as Smoothed Heikin Ashi) and the RSI length (read as 14). 'It must be close' has no clear distance: at most 20 "
              "NIFTY points between candle and overlay, else the price must first come back to it. Two stops are offered: the one behind the previous candle is "
              "used. Shown on Bank Nifty and NIFTY, played on NIFTY. Left out: selling two of several lots early, because no level is given, and care after a "
              "very large fall, because no size for NIFTY is clear. The strike is not named: ATM. The hours and three trades a day are ours.")
def _(D, Q): return _r116(D, Q)
