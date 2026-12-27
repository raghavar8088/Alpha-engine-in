"""Coder 20: R2-119 R2-156 R2-159-1 R2-159-2 R2-159-3 R2-164 R2-222 (VWAP with Fibonacci on the option's chart, the biggest put / call open interest,
three expiry-day methods, pivots with the option's own Supertrend and RSI, the trend direction force index)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, I, opt_intent, sig_from, pivots, first_oi, NAN


# ------------------------------------------------------------------------------------------------------ R2-119
def _steps(D, Q, pos, m):
    """the stop goes to cost + 10 once a candle closes above half the target, and to half the target once the target is touched"""
    g, x = pos.legs[0], pos.x; px = g["in"]; r = px - (g["stop"] or px); p = pos.price(0, m)
    if not np.isfinite(p) or r <= 0: return None
    if p >= px + Q["rr_t"] * r: x["lock"], x["why"] = px + Q["rr_t"] / 2 * r, "back at half the target"
    elif "lock" not in x and m % 5 == 4 and p > px + Q["rr_t"] / 2 * r: x["lock"], x["why"] = px + min(10.0, Q["rr_t"] / 4 * r), "back at cost plus 10"
    return x["why"] if "lock" in x and p <= x["lock"] else None


@strat("R2-119", "VWAP and Fibonacci pullback on the option's chart, stop raised in two steps", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", rr_t=2.0, tol=.02), manage=_steps,
       notes="5-minute chart of the ATM option, call and put alike. After a rise the premium comes back to the 50% level of that rise with the option's own VWAP at the "
             "same place, and a candle closes green above both: buy it. When a candle closes above half the target the stop goes to cost plus 10 points; when the "
             "target is touched it goes to half the target and the trade runs on until that stop or 15:15.",
       filled="The trader says only that the entry comes from VWAP and Fibonacci, not how: the pullback is our reading. It counts when the VWAP lies between the 38.2% "
              "and 61.8% levels (2% of the premium of tolerance). It is played on the option's chart because the trader gives the entry as a premium (217). Only a put "
              "is shown; calls are bought on the same picture. Ours too: 5-minute candles, the ATM strike of this week, the stop under the candle and the 61.8% level "
              "(5 to 20 points of premium), the target of 2 x the risk (the 19 points booked at half the target fit a target of about 40) and two trades a "
              "day. When the target is under 40 points, 'cost plus 10' becomes a quarter of the target. The 15-minute support zone is only the reason for raising the stop.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); K = D.atm(m)
        for s in (1, -1):
            C = P.opt_chart(D, s, K, 0, 5, 0)                                    # today only: the VWAP starts anew too
            if C is None or m > D.upto: continue
            x = C.off + i - H.off; c = float(C.c[x]); v = float(C.ind("vwap")[x])
            if not c > C.o[x] or not c > v: continue
            z = P.leg(C, x, 2)
            if z is None or z[2] != 1 or z[3] < C.off or not z[1] - z[0] >= 2 * C.atr(x - 1): continue
            mid, deep, top = (P.fib(z[0], z[1], f) for f in (.5, .618, .382)); near = Q["tol"] * c
            if not deep - near <= v <= top + near or not C.l[x] <= max(mid, v) < c: continue
            r = min(max(c - min(float(C.l[x]), deep) + .5, 5.0), 20.0)
            if c - r > 1: out.append(opt_intent(s, m, K, 0, stop=c - r, tag="pullback to VWAP and the 50% level"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-156
def _chain5(D):
    """strikes, and at the end of every 5-minute candle the open interest and the day's volume so far of each call (1) and put (-1): arrays [75, strikes]"""
    if "s20_chain" not in D._oc:
        ks = D.strikes(); e = np.arange(4, 375, 5); oi, vol = {}, {}
        for s in (1, -1):
            A, V = np.full((75, len(ks)), np.nan), np.zeros((75, len(ks)))
            for j, K in enumerate(ks):
                o = D.opt(s, K, 0)
                if o is not None: A[:, j] = E.ffill(o["oi"])[e]; V[:, j] = np.cumsum(np.nan_to_num(o["v"]))[e]
            oi[s], vol[s] = A, V
        D._oc["s20_chain"] = (ks, oi, vol)
    return D._oc["s20_chain"]


def _oi_start(D, s, K, m):
    """the contract's open interest at yesterday's close; without it today's first one"""
    p = D.opt_prev(s, K, 0); v = E.last_val(p["oi"], 374) if p is not None else NAN
    return v if v == v else first_oi(D.opt(s, K, 0), m)


@strat("R2-156", "Turn at the biggest put (call) open interest while it grows, out when it drops", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", near=10.0, room=50.0, drop=.20, calm=1.02),
       notes="The put strike with the most open interest is the support and holds for 50 points below it. The call is bought when a 5-minute candle turns up in that "
             "stretch, an earlier 15-minute swing low lies there too, the put open interest of the strike is up on the day and rising again, the day's biggest put "
             "volume sits at the same strike and volatility is calm. The trade is left when a fifth of that open interest is gone or NIFTY falls through the 50 "
             "points. The strike with the most call open interest is the resistance: the mirror there buys the put.",
       filled="The trader speaks of buying the call only and marks the other side as resistance; the put is the mirror. The target is not stated: the opposite wall (the biggest "
              "call open interest for a call), or 2 x the risk if that is nearer than the risk. Near is our 10 points from the strike; yesterday's low counts as an "
              "earlier low too, and one strike of difference is allowed for the volume. The chain is read every 5 minutes (they say 5 to 10) and rising means above the reading before. A drop is 20%, as in the "
              "example (5 lakh to 4 lakh). IV stable or falling: India VIX at most 2% above its value half an hour before. Only strikes within about 500 points are "
              "recorded. Strike (ATM, so none of the far ones the trader warns of), trading time and two trades a day are ours.")
def _(D, Q):
    H, G = P.hist(D, 5), P.hist(D, 15); ks, oi, vol = _chain5(D); out = []
    if not ks: return out
    for i in H.today("09:20", "14:45"):
        s, m, j = P.color(H, i) or P.pin(H, i), int(H.m[i]), i - H.off
        if not s or j < 1 or m > D.upto: continue
        A = oi[-s]; c = float(H.c[i])
        if not np.isfinite(A[j]).any(): continue
        w = int(np.nanargmax(A[j])); K = ks[w]; end = K - s * Q["room"]                    # the wall and where its hold ends
        ext = min(H.l[i], H.l[i - 1]) if s > 0 else max(H.h[i], H.h[i - 1])
        if s * (ext - K) > Q["near"] or s * (c - end) <= 0 or s * (c - K) > Q["room"]: continue
        if not A[j, w] > A[j - 1, w] or not A[j, w] > _oi_start(D, -s, K, m) or abs(ks[int(np.argmax(vol[-s][j]))] - K) > 50: continue
        if D.vix[m] > Q["calm"] * D.vix[max(m - 30, 0)]: continue
        turn = [p for a, p in P.last_swings(G, P.at(G, m), -s, 40, 2)] + [D.PL if s > 0 else D.PH]
        if not any(-Q["room"] <= s * (p - K) <= Q["near"] for p in turn): continue
        r = abs(c - end) + 1; f = oi[s][j]; T = ks[int(np.nanargmax(f))] if np.isfinite(f).any() else NAN
        with np.errstate(invalid="ignore"): gone = A[:, w] <= (1 - Q["drop"]) * A[j, w]
        gone[:j + 1] = False
        out.append(I(D, s, m, end - s, tgt=float(T) if s * (T - c) >= r else None, rr=2.0, sig=sig_from(D, 5, gone), tag=f"{'put' if s > 0 else 'call'} wall {K}"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-159: three methods for the expiry day
@strat("R2-159-1", "Expiry day, break of the first 15 minutes towards yesterday's high or low", "buy",
       P=dict(days="exp_only", gap_max=.5, maxn=2, t0="09:30", t1="14:45", least=20.0),
       notes="Played on NIFTY's weekly expiry day only, when it opens with a small gap or none. The high and low of 9:15 to 9:30 are marked. The first 5-minute candle that "
             "closes above the high buys the ATM call with the stop at the low of those 15 minutes and yesterday's high as the target. The first close below the "
             "low buys the ATM put, with the stop at the 15-minute high and yesterday's low as the target.",
       filled="For the downside trade the video gives no stop or target: both are the mirror of the long side. If yesterday's high (low) is already passed or less than 20 "
              "points ahead, the target is 2 x the risk. A small gap is our 0.5% at most. The trader says the method also works on other days but is better on expiry days, so "
              "only those are traded. Ours too: the break is a 5-minute close, one trade each way, the ATM strike, no new trade after 14:45 and out at 15:15.")
def _(D, Q):
    hi, lo = P.first_range(D, 15); H = P.hist(D, 5); idx = H.today("09:30", "14:45"); out = []
    for s, lv, far, y in ((1, hi, lo, D.PH), (-1, lo, hi, D.PL)):
        i = P.break_at(H, lv, s, idx)
        if i is None: continue
        m = int(H.m[i]); c = float(D.Cf[m]); out.append(I(D, s, m, far, tgt=y if s * (y - c) >= Q["least"] else None, rr=2.0, tag="15-minute range break"))
    return sorted(out, key=lambda x: x["m"])


def _breaks(H, kind, big, t1):
    """[(s, i, j)]: candle j is the first to close beyond the high (s 1) / low (s -1) of the newest signal candle i. A signal candle is forgotten when a candle
    closes beyond its other end or a newer one appears; one larger than `big` average candles is passed over"""
    out = []; cur = None
    for j in H.today("09:15", t1):
        if cur is not None:
            s, i = cur; a, b = (H.h[i], H.l[i]) if s > 0 else (H.l[i], H.h[i])
            if s * (H.c[j] - a) > 0: out.append((s, i, j)); cur = None
            elif s * (H.c[j] - b) < 0: cur = None
        k = kind(H, j)
        if k and P.rng(H, j) <= big * H.atr(j - 1): cur = (k, j)
    return out


@strat("R2-159-2", "Expiry day, break of an engulfing candle's high or low, 15 minutes", "buy",
       P=dict(days="exp_only", maxn=2, t0="09:20", t1="14:45", big=1.8),
       notes="Played on NIFTY's weekly expiry day, the subject of the lesson, on 15-minute candles. After a bullish engulfing candle the ATM call is bought when a candle closes "
             "above its high; after a bearish one the ATM put when a candle closes below its low. The stop is the other end of the engulfing candle and the target is "
             "twice the risk. Without that break there is no trade, and very large engulfing candles are passed over.",
       filled="No target is given: 2 x the risk. The call's stop is not stated: the candle's low, the mirror of the put's. The trader's chart is 15 minutes (5 is allowed "
              "too). The break is a candle's close, as the trader asks for with reversal candles in the same lesson. Very large is over 1.8 times the average candle. An engulfing candle "
              "counts until a newer one comes or a candle closes beyond its other end. Ours too: the ATM strike, two trades a day, no new trade after 14:45 "
              "and out at 15:15. The advice to risk 2 to 3% of the capital is not a chart rule and is left out.")
def _(D, Q):
    H = P.hist(D, 15); out = []
    for s, i, j in _breaks(H, P.engulf, Q["big"], "14:45"): out.append(I(D, s, H.m[j], H.l[i] if s > 0 else H.h[i], rr=2.0, tag="engulfing candle broken"))
    return out


def _turned(D, Q, pos, m):
    """a reversal candle against the trade while it is in profit: booked"""
    if m % 5 != 4: return None
    H = P.hist(D, 5); i = P.at(H, m)
    return "opposite reversal candle" if H.m[i] == m and P.reversal(H, i) == -pos.s and pos.pnl(m) > 0 else None


@strat("R2-159-3", "Expiry day, reversal candle broken, booked at the opposite reversal candle", "buy", manage=_turned,
       P=dict(days="exp_only", maxn=2, t0="09:20", t1="14:45", big=1.8),
       notes="Played on NIFTY's weekly expiry day, the subject of the lesson, on 5-minute candles. After a bullish reversal candle the ATM call is bought when a later candle closes "
             "above its high, with the stop at its low; after a bearish one the ATM put when a candle closes below its low, with the stop at its high. The profit "
             "is booked when a reversal candle the other way appears. A reversal candle that is not broken gives no trade, and very large ones are passed over.",
       filled="The reversal candles come from a community script whose rules are not explained: hammers and shooting stars, engulfing candles and morning and evening stars "
              "stand in. The put's stop is not stated: the mirror. The opposite candle books a profit, as taught; a losing trade waits for its stop or 15:15. 5 minutes "
              "is used (3 is named too). Very large is over 1.8 times the average candle. A reversal candle counts until a newer one comes or a candle closes beyond "
              "its other end. The ATM strike, two trades a day and no new trade after 14:45 are ours; the 2 to 3% risk rule is left out.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for s, i, j in _breaks(H, P.reversal, Q["big"], "14:45"): out.append(I(D, s, H.m[j], H.l[i] if s > 0 else H.h[i], tag="reversal candle broken"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-164
@strat("R2-164", "Pivot R1 or S1 break, the option's 2-minute Supertrend and RSI above 60", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", rsi=60.0, most=30.0),
       notes="A 5-minute NIFTY candle closes above the day's pivot R1: the ATM call of that moment is put on a 2-minute chart and bought as soon as its Supertrend is up and "
             "its RSI is above 60. The same is done with the ATM put after a close below S1. While NIFTY stays beyond the level the trade can be taken again when "
             "the two conditions come back. It is a scalp for at most 30 NIFTY points with a stop just behind the pivot level.",
       filled="No stop or exit is taught. The stop is 1 point behind R1 or S1, at least 10 and at most 40 NIFTY points away; the target is 2 x the risk but at most 30 points, "
              "because the trader says NIFTY scalps are for 10 to 30 points. Standard daily pivots, Supertrend 10/3 and RSI 14 are the usual settings; only the 60 is "
              "said. This week's expiry, as in the example. Ours: three trades a day, signals from 9:20 to 14:45 and out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); pv = pivots(D); out = []
    for s, lv in ((1, pv["R1"]), (-1, pv["S1"])):
        K = C = None; was = False
        for i in H.today("09:15", "14:45"):
            m0 = int(H.m[i])
            if not s * (H.c[i] - lv) > 0: K = None; continue
            if K is None:                                                     # the break: the contract is fixed here
                K, was = D.atm(m0), False; C = P.opt_chart(D, s, K, 0, 2)
                if C is not None: up, rs = C.ind("st", 10, 3.0)[1], C.ind("rsi", 14)
            if C is None: continue
            for q in range(m0 | 1, min(m0 + 5, D.upto + 1), 2):               # the option's 2-minute candles until NIFTY's next one is finished
                x = C.off + q // 2; now = bool(up[x] == 1 and rs[x] > Q["rsi"])
                if now and not was:
                    st = P.stop_by(D, s, q, lv); out.append(I(D, s, q, st, pts=min(2 * abs(float(D.Cf[q]) - st), Q["most"]), K=K, e=0, tag="R1 broken" if s > 0 else "S1 broken"))
                was = now
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-222
def _jma(x, n, phase=50, power=2):
    """the open version of the Jurik average (as published for TradingView)"""
    ph = phase / 100 + 1.5; b = .45 * (n - 1) / (.45 * (n - 1) + 2); a = b ** power; e0 = e1 = e2 = j = 0.0; out = np.full(len(x), np.nan)
    for i, v in enumerate(x):
        if v != v: continue
        e0 = (1 - a) * v + a * e0; e1 = (v - e0) * (1 - b) + b * e1; e2 = (e0 + ph * e1 - j) * (1 - a) ** 2 + a * a * e2; j += e2; out[i] = j
    return out


def _force(H, n=20, smooth=10):
    """the trend direction force index: EMA n of the close and the EMA n of that; their distance times the cube of their average step, as a share of the largest
    such value of the last 3n candles (-1 to 1), smoothed"""
    if "s20_force" not in H._c:
        ok = np.isfinite(H.c); a = E.ema(H.c[ok], n); b = E.ema(a, n); step = np.diff((a + b) / 2, prepend=np.nan); raw = np.abs(a - b) * step ** 3
        top = E.rollmax(np.abs(raw), 3 * n)
        with np.errstate(invalid="ignore", divide="ignore"): z = np.where(top > 0, raw / top, np.where(np.isfinite(top), 0.0, np.nan))
        f = np.full(len(H.c), np.nan); f[ok] = _jma(z, smooth); H._c["s20_force"] = f
    return H._c["s20_force"]


def _smi(H, k=10, d=3, g=3):
    """the stochastic momentum index with TradingView's lengths -> (line, its own average)"""
    if "s20_smi" not in H._c:
        hh, ll = E.rollmax(H.h, k), E.rollmin(H.l, k); two = lambda z: E.ema(E.ema(z, d), d)
        with np.errstate(invalid="ignore", divide="ignore"): x = 200 * two(H.c - (hh + ll) / 2) / two(hh - ll)
        x[~np.isfinite(x)] = np.nan; H._c["s20_smi"] = (x, E.ema(x, g))
    return H._c["s20_smi"]


@strat("R2-222", "Trend force index leaves its grey zone with EMA 21, EMA 50 and SMI agreeing", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", trig=.09),
       notes="5-minute NIFTY. No trade while the trend direction force index is grey, between -0.09 and +0.09. The call is bought at the first candle at which the index is "
             "above +0.09, the 21 and 50 EMA both rise and the stochastic momentum index (SMI) points up after turning below its zero line and stands above -40; the "
             "mirror buys the put. The trade is held until the force index falls back into the grey zone. There is no target.",
       filled="The force index is a TradingView community script; it is rebuilt here from the publicly known formula (trend period 20, the finished line smoothed over 10 with an "
              "open version of the Jurik average). Where the script smooths is our assumption, so its values can differ a little from the trader's chart. Its trigger is set to 0.05 first and then widened to 0.09 against false signals: the "
              "last one is used. The trader puts the SMI of a safe call below zero and still rising; it has mostly passed zero when the index breaks out, so its turn has to "
              "come from below zero. SMI lengths 10, 3 and 3 are the usual ones. A stop is mentioned but its place is not said: beyond the signal candle, 10 to 40 "
              "points. The ATM strike of this week, two trades a day, signals from 9:20 to 14:45 and out at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); f = _force(H); a, b = H.ind("ema", 21), H.ind("ema", 50); k, g = _smi(H); t = f[H.off:]; out = []
    with np.errstate(invalid="ignore"): ex = {s: sig_from(D, 5, s * t <= Q["trig"]) for s in (1, -1)}
    def agree(i, s):
        if not (s * f[i] > Q["trig"] and s * (a[i] - a[i - 1]) > 0 and s * (b[i] - b[i - 1]) > 0 and s * (k[i] - g[i]) > 0 and s * k[i] > -40): return False
        while i > 1 and s * (k[i - 1] - g[i - 1]) > 0: i -= 1                  # the candle at which the SMI turned
        return s * k[i] < 0
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            if agree(i, s) and not agree(i - 1, s):
                m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), sig=ex[s], tag="force index out of the grey zone"))
    return out
