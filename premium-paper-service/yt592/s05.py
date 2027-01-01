"""Rows 195-238 of the testable list (V438 .. V526-1)."""
import math
import numpy as np
from yt592 import eng as E
from yt592.eng import M
from yt592.kit import (strat, untestable, T, I, hl, candle, green, red, body, rng, first_break, scan, sig_from, pivots,
                 vwap_bars, vwap_arr, opt_bars, opt_vwap, buy_stop_intent, opt_intent, legs_intent, touch_after,
                 oi_sum, oi_change, first_oi, by_delta, daily_ind, strike_round, NAN)


def _crosses(D, tf, fa, fb, t0="09:15", t1="15:10"):
    """candles where line a crosses line b, the first candle of the day compared with yesterday's last -> ([(s, j, e)], a, b)"""
    a, b = D.ind(fa[0], tf, *fa[1:]), D.ind(fb[0], tf, *fb[1:])
    pa, pb = D.ind_prev(fa[0], tf, *fa[1:]), D.ind_prev(fb[0], tf, *fb[1:]); ok = np.isfinite(pa) & np.isfinite(pb)
    prev = float(np.sign(pa[ok][-1] - pb[ok][-1])) if ok.any() else 0.0
    B = D.bars(tf); out = []; lo, hi = M(t0), M(t1)
    for j in range(B.n):
        if not (np.isfinite(a[j]) and np.isfinite(b[j]) and np.isfinite(B.c[j])): continue
        cur = float(np.sign(a[j] - b[j])); e = int(B.e[j])
        if cur != 0 and prev != 0 and cur != prev and lo <= e <= hi: out.append((int(cur), j, e))
        if cur != 0: prev = cur
    return out, a, b


@strat("V438", "3:19 pm ATM straddle buy, out before 3:22", "hedged",
       P=dict(maxn=1, tx="15:22", at="15:19"),
       GRID=dict(at=["15:10", "15:24"]),
       notes="Every day (no day is named; expiry-only is a version): buy the ATM call and put at 3:19 pm (strike from NIFTY's last price) "
             "and sell both at 3:21 pm, before 3:22. No stop; the trader calls it a gamble on the closing-session jumps.")
def _(D, Q):
    m = T(Q["at"]) - 1; K = D.atm(m)                 # NIFTY's last price (carried from 15:14 on the closing-auction days)
    return [legs_intent(m, [(1, K, 1), (-1, K, 1)], tx=min(m + 3, 374))]


@strat("V442", "Expiry-day 9:30 call butterfly: 2 ATM sold, wings 100 points away", "hedged",
       P=dict(maxn=1, days="exp_only", tx="15:29", at="09:30", w=2),
       GRID=dict(at=["10:00", "11:00"], w=[1, 3]),
       notes="Expiry day (the expiry-eve entry would be held overnight and is not tested): at 9:30 buy the call 100 points under the ATM "
             "strike, sell 2 ATM calls, buy the call 100 points above (the video's breakevens put the wings 100 points out). No stop and no "
             "exit given: held to the 3:28 pm close.")
def _(D, Q):
    m = T(Q["at"]) - 1; K = D.atm(m); w = 50 * Q["w"]
    return [legs_intent(m, [(1, K - w, 1), (1, K, -1), (1, K, -1), (1, K + w, 1)])]


untestable("V443", "Needs the NSE closing-auction page (heavyweights' order imbalance at equilibrium) read at 3:20 pm; not in the data.")


@strat("V445", "Open = low or open = high first candle, break of it, 1:2", "buy",
       P=dict(maxn=1, tf=5, tol=2.0, rr_t=2.0, big=150.0),
       GRID=dict(tf=[15], tol=[0.5, 5.0], rr_t=[1.0, 3.0], big=[100.0, 999.0]),
       notes="The first 5-minute candle opening at its low (within 2 points) = buy the call when NIFTY trades above its high; opening at its "
             "high = the put below its low. Stop the first candle's other end; target 1:2. A very big first candle would "
             "need a pullback entry, which is not coded: skipped (very big = over 150 "
             "points, about twice the usual 70-point first 5-minute range).")
def _(D, Q):
    c = candle(D, "09:15", Q["tf"])
    if c is None or c["h"] - c["l"] > Q["big"] or c["h"] <= c["l"]: return []
    if c["o"] - c["l"] <= Q["tol"]: s, lv, st = 1, c["h"], c["l"]
    elif c["h"] - c["o"] <= Q["tol"]: s, lv, st = -1, c["l"], c["h"]
    else: return []
    m = touch_after(D, lv, s, c["e"], 360)
    return [I(D, s, m, st, rr=Q["rr_t"], ref=lv)] if m is not None else []


@strat("V446-1", "Bald first 15-minute candle, 5-minute close beyond it, 1:3 (Tanisha Garg)", "buy",
       P=dict(maxn=2, tol=2.0, rr_t=3.0, big=45.0),
       GRID=dict(tol=[1.0, 4.0], rr_t=[2.0, 4.0], big=[30.0, 999.0]),
       notes="Only when the 9:15-9:30 candle has no wick on its closing side (green with the high within 2 points of the close, or red with "
             "the low within 2 points). A later 5-minute close above that high (green day) or below that low (red day) = enter at that "
             "close; stop the entry candle's other end; when that is over 45 points away, the opening-range line instead: out on a 5-minute "
             "close back across it. Target 1:3 of that risk. One re-entry after a stop-out, on a fresh 5-minute close beyond the line (the "
             "candle before it closed inside); none after a target.")
def _(D, Q):
    c = candle(D, "09:15", 15)
    if c is None: return []
    if c["c"] > c["o"] and c["h"] - c["c"] <= Q["tol"]: s, lv = 1, c["h"]
    elif c["c"] < c["o"] and c["c"] - c["l"] <= Q["tol"]: s, lv = -1, c["l"]
    else: return []
    B = D.bars(5); out = []
    with np.errstate(invalid="ignore"): back = sig_from(D, 5, (B.c < lv) if s > 0 else (B.c > lv))
    for j in range(3, B.n):
        e = int(B.e[j])
        if e > 355 or not np.isfinite(B.c[j]): continue
        if s * (B.c[j] - lv) > 0 and not s * (B.c[j - 1] - lv) > 0:
            cl = float(B.c[j]); stop = B.l[j] if s > 0 else B.h[j]
            if abs(cl - stop) > Q["big"]: out.append(I(D, s, e, None, tgt=cl + s * Q["rr_t"] * abs(cl - lv), sig=back, end_on_tgt=True))
            elif s * (cl - stop) > 0: out.append(I(D, s, e, stop, rr=Q["rr_t"], end_on_tgt=True))
    return out


untestable("V447", "Quarterly LEAP options sold on hourly RSI signals and held for weeks; multi-week, quarterly chain not in the data.")


@strat("V448-3", "5-minute close through yesterday's high / low, then a retest, 10 stop 25 target", "buy",
       P=dict(maxn=2, sl=10.0, tp=25.0, near=2.0),
       GRID=dict(sl=[6.0, 15.0], tp=[15.0, 40.0], near=[0.0, 5.0]),
       notes="The level is not named; yesterday's high and low stand in. A 5-minute candle that opens below yesterday's high and closes above "
             "it, then the next candle coming back to it (low within 2 points) = buy the call at that touch; stop 10 index points, target "
             "25. Mirror at yesterday's low. Their main entry comes after 11:00; all day here.")
def _(D, Q):
    B = D.bars(5); out = []
    for j in range(B.n - 1):
        e = int(B.e[j])
        if e > 355 or not np.isfinite(B.c[j]): continue
        for s, lv in ((1, D.PH), (-1, D.PL)):
            if s * (B.c[j] - lv) > 0 and s * (B.o[j] - lv) < 0:
                ref = lv + s * Q["near"]; m = touch_after(D, ref, -s, e, e + 5)
                if m is not None: out.append(I(D, s, m, ref - s * Q["sl"], pts=Q["tp"], ref=ref))
    return sorted(out, key=lambda x: x["m"])


@strat("V450-1", "9:20 short straddle, 30% stop on each leg, out 3:20 pm", "sell",
       P=dict(maxn=1, tx="15:20", at="09:20", ls=0.30),
       GRID=dict(at=["09:30", "10:00"], ls=[0.2, 0.5]),
       notes="Sell the ATM call and put at 9:20 every day; each leg has its own 30% stop; everything left is bought back at 3:20 pm. No "
             "target (the video shows only a backtest demo).")
def _(D, Q):
    m = T(Q["at"]) - 1; K = D.atm(m); return [legs_intent(m, [(1, K, -1), (-1, K, -1)], leg_stop=Q["ls"])]


untestable("V454", "A monthly iron fly with breakeven shifts held to the monthly expiry; multi-week, monthly chain not in the data.")


@strat("V455-1", "7/21 EMA crossover on 15 minutes, confirmed by the next candle", "buy",
       P=dict(maxn=4, f=7, sl=21, tf=15),
       GRID=dict(f=[5, 9], sl=[15, 30], tf=[5, 30]),
       notes="15 minutes: EMA 7 crosses above EMA 21 and the next candle confirms by closing above the cross candle's close = buy the call "
             "at that close; stop the cross candle's low (the video's starting stop is unclear); out on the opposite cross (the video "
             "leaves just before it), else 15:15. Mirror for puts. The trailing stop is left out (the video gives no method).")
def _(D, Q):
    tf = Q["tf"]; xs, a, b = _crosses(D, tf, ("ema", Q["f"]), ("ema", Q["sl"]), "09:15", "15:00"); B = D.bars(tf)
    with np.errstate(invalid="ignore"):
        exu, exd = sig_from(D, tf, a < b), sig_from(D, tf, a > b)
    out = []
    for s, j, e in xs:
        k = j + 1
        if k >= B.n or not np.isfinite(B.c[k]) or int(B.e[k]) > 355: continue
        if s * (B.c[k] - B.c[j]) > 0 and s * (a[k] - b[k]) > 0:
            out.append(I(D, s, int(B.e[k]), B.l[j] if s > 0 else B.h[j], sig=exu if s > 0 else exd))
    return out


@strat("V456", "ADX over 25 with +DI over 25 and -DI under 20, signal-candle break", "buy",
       P=dict(maxn=2, adx_min=25, di_hi=25, di_lo=20),
       GRID=dict(adx_min=[20, 30], di_hi=[20, 30], di_lo=[15, 25]),
       notes="5 minutes: the first candle with ADX(14) over 25, +DI over 25 and -DI under 20 is the signal candle; buy the call when NIFTY "
             "trades above its high in the next candle; stop its low; no target, held to the close (15:15). Shorts mirror with -DI over 25 "
             "and +DI under 20. The trail is left out (no method given).")
def _(D, Q):
    B = D.bars(5); ax, pdi, mdi = D.ind("adx", 5, 14)
    with np.errstate(invalid="ignore"):
        up = (ax > Q["adx_min"]) & (pdi > Q["di_hi"]) & (mdi < Q["di_lo"]); dn = (ax > Q["adx_min"]) & (mdi > Q["di_hi"]) & (pdi < Q["di_lo"])
    out = []
    for s, j, e in scan(D, 5, up, dn, "09:15", "15:00"):
        trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, e + 5)
        if m is not None: out.append(I(D, s, m, B.l[j] if s > 0 else B.h[j], ref=trig))
    return out


@strat("V460", "Pivot, VWAP and 20 EMA on one side, a normal green candle, targets at R1 / R2", "buy",
       P=dict(maxn=2, tx="15:20", big=2.0),
       GRID=dict(big=[1.5, 3.0]),
       notes="5 minutes: a green candle (body at most 2x the average of the last 10, yesterday's last candles included) "
             "closing above yesterday's classic pivot, the day "
             "average (VWAP stand-in) and the 20 EMA, the previous close not above all three = buy the call at that close; stop the "
             "candle's low; half at the first of R1 / R2 / R3 above the entry, half at the next; trailed on the 20 EMA: out "
             "after a 5-minute close back across it; out by 15:20. Shorts mirror with S levels.")
def _(D, Q):
    B = D.bars(5); em = D.ind("ema", 5, 20); vb = vwap_bars(D, 5); pv = pivots(D); out = []
    Bp = E._bars_all(5); n0 = Bp["nb"]; Bd = np.abs(np.concatenate([Bp["c"][D.ix - 1] - Bp["o"][D.ix - 1], B.c - B.o]))
    with np.errstate(invalid="ignore"): tu, td = sig_from(D, 5, B.c < em), sig_from(D, 5, B.c > em)
    for j in range(1, B.n):
        e = int(B.e[j])
        if e > 350 or not (np.isfinite(B.c[j]) and np.isfinite(em[j]) and np.isfinite(vb[j]) and np.isfinite(em[j - 1]) and np.isfinite(vb[j - 1])): continue
        bd = Bd[n0 + j - 10: n0 + j]; bd = bd[np.isfinite(bd)]
        if not len(bd) or body(B, j) > Q["big"] * bd.mean(): continue
        for s in (1, -1):
            f = max if s > 0 else min; lv, lvp = f(pv["P"], vb[j], em[j]), f(pv["P"], vb[j - 1], em[j - 1])
            if (green(B, j) if s > 0 else red(B, j)) and s * (B.c[j] - lv) > 0 and s * (B.c[j - 1] - lvp) <= 0:
                c = B.c[j]; st = B.l[j] if s > 0 else B.h[j]; ex = tu if s > 0 else td
                tg = [x for x in ((pv["R1"], pv["R2"], pv["R3"]) if s > 0 else (pv["S1"], pv["S2"], pv["S3"])) if s * (x - c) > 0]
                if len(tg) >= 2: out.append(I(D, s, e, st, tgt=tg[0], itgt2=tg[1], sig=ex))
                elif tg: out.append(I(D, s, e, st, tgt=tg[0], sig=ex))
                else: out.append(I(D, s, e, st, sig=ex))
    return out


def _candle_trail(D, Q, pos, m):
    """V463: once the candle of the break is finished its low (high for puts) is the stop, if that is closer; after the first half has left, the low
    of every finished 5-minute candle"""
    s, x = pos.s, pos.x; lv = x.get("st"); adv = D.L[m] if s > 0 else D.H[m]
    if lv is not None and s * (adv - lv) <= 0: return "stop at a candle's end"
    B = D.bars(5); j = B.at(m)
    if j >= 0 and np.isfinite(B.c[j]) and (int(B.e[j]) >= pos.m0 if lv is None else int(B.e[j]) == m and not pos.legs[0]["open"]):
        n = float(B.l[j] if s > 0 else B.h[j]); x["st"] = n if lv is None else max(lv, n) if s > 0 else min(lv, n)
    return None


@strat("V463", "Momentum: a big candle closing out of the range, hold above its high", "buy",
       P=dict(maxn=3, k=2.0, look=12, wick=0.2), manage=_candle_trail,
       GRID=dict(k=[1.5, 3.0], look=[6, 24], wick=[0.1, 0.35]),
       notes="5 minutes: a green (for puts red) candle whose range is at least 2x the ATR(14) before it, with little wick on the "
             "side of the move (the close in the last 20% of its range), closing beyond the highest high (lowest low) of the "
             "previous 12 candles (yesterday's last ones included) = buy the call when NIFTY trades above its high in the next "
             "candle; first stop the candle's midpoint. When the candle of the break is finished, the stop goes to its low if that "
             "is closer. Half leaves at 1:1 (the half-candle distance); the rest follows under the low of each finished 5-minute "
             "candle. Mirror for puts.")
def _(D, Q):
    B = D.bars(5); at = D.ind("atr", 5, 14); out = []
    Bp = E._bars_all(5); n0 = Bp["nb"]; Hc, Lc = np.concatenate([Bp["h"][D.ix - 1], B.h]), np.concatenate([Bp["l"][D.ix - 1], B.l])
    for j in range(1, B.n):
        e = int(B.e[j])
        if e > 355 or not (np.isfinite(B.c[j]) and np.isfinite(at[j - 1])): continue
        r = rng(B, j)
        if r <= 0 or r < Q["k"] * at[j - 1]: continue
        w = slice(n0 + j - Q["look"], n0 + j); hh, ll = np.nanmax(Hc[w]), np.nanmin(Lc[w]); mid = (B.h[j] + B.l[j]) / 2
        if B.c[j] > hh and green(B, j) and B.h[j] - B.c[j] <= Q["wick"] * r: s, trig = 1, B.h[j]
        elif B.c[j] < ll and red(B, j) and B.c[j] - B.l[j] <= Q["wick"] * r: s, trig = -1, B.l[j]
        else: continue
        m = touch_after(D, trig, s, e, e + 5)
        if m is None: continue
        past = s * (D.Cf[m] - trig) + 1 > abs(trig - mid)                        # the minute ran past the target: 1:1 from the price itself
        out.append(I(D, s, m, mid, rr=1.0, itgt2=None, ref=None if past else trig))
    return out


untestable("V464-1", "A Sensex put at one day's 83,000 resistance after hand-counted rejection candles; the level is one day's.")


@strat("V477", "Expiry day: a strong red candle breaks the day's low, puts (Shiva)", "buy",
       P=dict(side="put", maxn=1, days="exp_only", tf=1, start="09:20", strong=0.6, big=1.5),
       GRID=dict(tf=[3, 5], start=["09:30", "10:00"], strong=[0.5, 0.75], big=[1.0, 2.0]),
       notes="Expiry day after the flat open (from 9:20): a 1-minute candle breaking below the day's low so far, red with its body at least "
             "60% of its range and its range at least 1.5x the average of the day's candles before it (at most the last 10) = "
             "buy the put at its close; stop 1 point above "
             "that candle; half at the next round 100 below (when at least half a risk away; else at 1:2), the rest with the stop at cost "
             "after 1:1 and held to 15:15. One trade (the trader stopped after it). Calls on a break of the day's high are a version.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); out = {}
    for j in range(1, B.n):
        e = int(B.e[j])
        if e < T(Q["start"]) or e > 355 or not np.isfinite(B.c[j]): continue
        dl, dh = np.nanmin(B.l[:j]), np.nanmax(B.h[:j]); r = rng(B, j); w = slice(max(0, j - 10), j); avg = np.nanmean(B.h[w] - B.l[w])
        if r <= 0 or not np.isfinite(avg): continue
        for s in (-1, 1):
            if s in out: continue
            brk = (B.l[j] < dl and red(B, j)) if s < 0 else (B.h[j] > dh and green(B, j))
            if brk and body(B, j) >= Q["strong"] * r and r >= Q["big"] * avg:
                c = float(B.c[j]); st = B.h[j] + 1 if s < 0 else B.l[j] - 1
                rn = math.floor((c - 1) / 100) * 100 if s < 0 else math.ceil((c + 1) / 100) * 100
                tg = rn if s * (rn - c) >= 0.5 * abs(c - st) else c + s * 2 * abs(c - st)
                out[s] = I(D, s, e, st, tgt=tg, itgt2=None, ibe=1.0)
        if len(out) == 2: break
    return sorted(out.values(), key=lambda x: x["m"])            # the first of each side; the side setting picks


@strat("V481", "First 15-minute candle break, stop at the other end, target twice the candle", "buy",
       P=dict(strike="sig", maxn=2, huge=150.0, k=2.0, ma_n=1),
       GRID=dict(huge=[100.0, 999.0], k=[1.0, 1.5, 3.0], ma_n=[0]),
       notes="Mark the 9:15 15-minute candle. NIFTY trades below its low = buy the put; above its high = the call. Strike: the round hundred "
             "about 100 points in the money (50-150; never one ending in 50). Stop the first candle's other end (the day's high / low then); "
             "target twice the candle's size, or the nearest moving average when it lies nearer. Averages: simple averages of daily closes "
             "up to yesterday (the type is not stated), 20 and 50 as named, 200 standing in for the unclear third. An average within half "
             "the candle's size beyond the entry level blocks the way: the entry waits until NIFTY trades through it. After a stop-out the "
             "break of the other end the same day is taken too; no second trade after a target. Skipped when the candle is over 150 "
             "points. Hand-drawn support / resistance and sideways days are not coded.")
def _(D, Q):
    c = candle(D, "09:15", 15)
    if c is None: return []
    R = c["h"] - c["l"]; out = []
    if R <= 0 or R > Q["huge"]: return []
    for s in (1, -1):
        ref = c["h"] if s > 0 else c["l"]; b = first_break(D, c["h"], c["l"], 15, 355, mode="touch", side=s)
        if not b: continue
        m = b[1]; av = [daily_ind(D, "sma", n) for n in (20, 50, 200)] if Q["ma_n"] else []; stop_at = None
        for v in sorted((x for x in av if np.isfinite(x)), key=lambda x: s * x):
            if s * (v - ref) <= 0: continue
            if s * (v - ref) >= 0.5 * R: stop_at = float(v); break
            m = touch_after(D, v, s, m - 1, 355); ref = float(v)        # too close: wait until NIFTY trades through it
            if m is None: break
        if m is None: continue
        tgt = ref + s * Q["k"] * R
        if stop_at is not None and s * (tgt - stop_at) > 0: tgt = stop_at
        out.append(I(D, s, m, c["l"] if s > 0 else c["h"], tgt=tgt, ref=ref, K=strike_round(float(D.Cf[m]) - s * 100, 100), end_on_tgt=True))
    return sorted(out, key=lambda x: (x["m"], -x["s"] * (D.C[x["m"]] - D.O[x["m"]])))




def _four_options(D, Q):
    """V484: when each of the four options comes in -> [(minute, cp, K, side)]: the ITM ones sold after a 3-point fall, the Rs 15 ones bought after +120%"""
    m0 = T(Q["at"]) - 1; K = D.atm(m0); out = []
    for cp in (1, -1):
        Ks = K - cp * 100; o = D.opt(cp, Ks, 0)
        if o is not None and np.isfinite(o["cf"][m0]):
            p0 = o["cf"][m0]; q = next((q for q in range(m0 + 1, 350) if np.isfinite(o["c"][q]) and o["c"][q] <= p0 - Q["decay"]), None)
            if q is not None: out.append((q, cp, Ks, -1))
        best = None
        for Kb in D.strikes():
            if cp * (Kb - K) <= 0: continue
            ob = D.opt(cp, Kb, 0)
            if ob is None or not np.isfinite(ob["cf"][m0]): continue
            if best is None or abs(ob["cf"][m0] - Q["prem"]) < best[0]: best = (abs(ob["cf"][m0] - Q["prem"]), Kb, ob)
        if best is None: continue
        _, Kb, ob = best; lv = ob["cf"][m0] * (1 + Q["spike"]); q = next((q for q in range(m0 + 1, 350) if np.isfinite(ob["h"][q]) and ob["h"][q] >= lv), None)
        if q is not None: out.append((q, cp, Kb, 1))
    return sorted(out, key=lambda x: x[0])


def _together(D, Q, pos, m):
    """V484: one position. The stop and the target of all options together, those of each option, and the options that come in later"""
    v = pos.pnl(m); x = pos.x
    if v <= -Q["cs"]: return "strategy stop"
    if v >= Q["ct"]: return "strategy target"
    acts = []; L = pos.legs
    for i, g in enumerate(L):
        p = pos.price(i, m)
        if not g["open"] or not p == p: continue
        if g["side"] < 0: why = "stop" if p >= g["in"] * (1 + Q["ls"]) else "99% of the premium gone" if p <= g["in"] * .01 else None
        else: why = "stop" if p <= g["in"] - Q["bsl"] else "bought option at its goal" if p >= g["in"] + Q["btp"] else None
        if why: acts.append(("close", i, why))
    seen = x.setdefault("in", [f"{g['cp']} {g['K']} {g['side']}" for g in L])
    for q, cp, K, side in _four_options(D, Q):
        k = f"{cp} {K} {side}"
        if pos.m0 <= q <= m and k not in seen: seen.append(k); acts.append(("open", cp, K, side, 0, 1))
    return acts or None


@strat("V484", "Sell the 100-point ITM call and put after a 3-point decay; buy Rs 15 options after a 120% spike", "hedged",
       P=dict(maxn=4, tx="15:15", at="09:16", decay=3.0, ls=0.55, prem=15.0, spike=1.2, bsl=60.0, btp=120.0, cs=60.0, ct=200.0), manage=_together,
       GRID=dict(decay=[1.0, 6.0], ls=[0.4, 0.8], spike=[0.8, 2.0], bsl=[10.0, 20.0], btp=[40.0, 80.0]),
       fixed=("expiry",),
       notes="At 9:16: the call and the put 100 points in the money, and the out-of-the-money call and put nearest Rs 15. Each ITM "
             "option is sold once it has fallen 3 points from its 9:16 price (55% stop on it, bought back after a 99% fall); each Rs "
             "15 option is bought only after it gains 120% (stop 60 points, target 120 points). All of them are one position with "
             "one stop of 60 points and one target of 200 points (the video's Rs 4,500 and Rs 15,000 on 75 quantity = Rs 3,900 and "
             "Rs 13,000 on 65); either of them ends the day. Out at 15:15.")
def _(D, Q):
    # the first option to come in opens the position; _together adds the others while it is open
    return [legs_intent(q, [(cp, K, side)], max_losses=1, end_on_tgt=True) for q, cp, K, side in _four_options(D, Q)]


@strat("V487", "3-minute 9/21 EMA cross, buy the break of the pullback (Dhananjay Pawar)", "buy",
       P=dict(maxn=3, max_sl=60.0, r2=2.0),
       GRID=dict(max_sl=[40.0, 90.0], r2=[1.5, 3.0]),
       notes="Taught on Sensex (stop about 150 points); NIFTY 3-minute candles here. After EMA 9 crosses above EMA 21: a pullback (one or "
             "more red candles), then a 3-minute close above the pullback's highest high with no cross back = buy the call; stop 1 under "
             "the lowest low from the pullback's first candle to the entry candle (the swing point), or 60 points when that is farther (the worst case); half at 1:1, "
             "half at 1:2. One entry per crossover (re-entries are not taught). Mirror for puts.")
def _(D, Q):
    B = D.bars(3); a, b = D.ind("ema", 3, 9), D.ind("ema", 3, 21); out = []; st = {1: None, -1: None}
    pa, pb = D.ind_prev("ema", 3, 9), D.ind_prev("ema", 3, 21); ok = np.isfinite(pa) & np.isfinite(pb); d0 = float(pa[ok][-1] - pb[ok][-1]) if ok.any() else NAN
    for j in range(B.n):
        e = int(B.e[j]); d1 = a[j - 1] - b[j - 1] if j else d0       # the first candle is compared with yesterday's last
        if not (np.isfinite(B.c[j]) and np.isfinite(b[j]) and np.isfinite(d1)) or e > 355: continue
        for s in (1, -1):
            if s * (a[j] - b[j]) > 0 and s * d1 <= 0: st[s] = []; continue
            if s * (a[j] - b[j]) <= 0: st[s] = None; continue
            S = st[s]
            if S is None: continue
            if (s > 0 and red(B, j)) or (s < 0 and green(B, j)): S.append(j); continue
            if S:
                top = max(B.h[k] for k in S) if s > 0 else min(B.l[k] for k in S)
                if s * (B.c[j] - top) > 0:
                    c = float(B.c[j]); stop = (float(np.nanmin(B.l[S[0]: j + 1])) - 1) if s > 0 else (float(np.nanmax(B.h[S[0]: j + 1])) + 1)
                    if abs(c - stop) > Q["max_sl"]: stop = c - s * Q["max_sl"]
                    out.append(I(D, s, e, stop, rr=1.0, itgt2=c + s * Q["r2"] * abs(c - stop))); st[s] = None
    return sorted(out, key=lambda x: x["m"])


untestable("V490-1", "Sensex premium levels named live on one day (72100 call above 365 and so on); not a rule for other days.")
untestable("V490-2", "Buys dips of one day's Sensex 72300 call at 370-380; the levels are one day's.")
untestable("V490-6", "A hand-drawn retracement zone on one day's Sensex 71800 put; the levels are one day's.")
untestable("V490-7", "One day's Sensex premium support zones (71300 call 370-410, 72000 put 100-110); the levels are one day's.")


@strat("V491", "After the day's low: 0.5 retracement of the rally and an engulfing break, 15-point option stop", "buy",
       P=dict(side="call", maxn=1, move=40.0, fib=0.5, band=0.1, sl=15.0, tp=30.0, start="10:00"),
       GRID=dict(move=[25.0, 60.0], fib=[0.382, 0.618], sl=[10.0, 20.0], tp=[20.0, 45.0], start=["09:30", "11:00"]),
       notes="Supply and demand levels are drawn by hand and are not coded. 5 minutes: after the day's low, a rally of at least 40 points "
             "(the strong buying; only prices after the low itself count); from 10:00 a bullish engulfing whose low sits within 10% of the rally around its 0.5 retracement = buy "
             "the call when NIFTY trades above the engulfing high (next candle); stop 15 points on the option, target 30 (1:2).")
def _(D, Q):
    B = D.bars(5); lo = np.inf; hi = -np.inf
    for j in range(B.n):
        e = int(B.e[j])
        if not np.isfinite(B.c[j]): continue
        if B.l[j] < lo:                                               # only the part of the candle after its low counts as rally
            k = int(B.a[j]) + int(np.nanargmin(D.L[int(B.a[j]): e + 1])); lo, hi = float(B.l[j]), float(np.nanmax(D.H[k: e + 1])); continue
        R = hi - lo
        if T(Q["start"]) <= e <= 345 and R >= Q["move"] and np.isfinite(B.c[j - 1]):
            z = hi - Q["fib"] * R; pl = min(B.l[j], B.l[j - 1])
            eu = green(B, j) and red(B, j - 1) and B.c[j] >= B.o[j - 1] and B.o[j] <= B.c[j - 1]
            if eu and abs(pl - z) <= Q["band"] * R:
                m = touch_after(D, B.h[j], 1, e, e + 5)
                if m is not None: return [I(D, 1, m, None, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], ref=B.h[j])]
        hi = max(hi, B.h[j])
    return []


@strat("V496", "PCR sets the side after 10:15, buy near VWAP, stop at the day's low (Nitin Murarka)", "buy",
       P=dict(maxn=2, at="10:15", width=5, r1=1.5, r2=2.0, near=5.0),
       GRID=dict(at=["11:00", "12:00"], width=[3, 8], r1=[1.0, 2.0], r2=[1.5, 3.0], near=[2.0, 10.0]),
       notes="No trade before 10:15. At 10:15 the put / call open-interest ratio over ATM +-5 strikes: above 1 = calls, below 1 = puts (the "
             "sector reads are not in the data); the first hour must agree: 9:45-10:15 makes a higher high than 9:15-9:45 for calls, a lower "
             "low for puts. When NIFTY comes back to within 5 points of its day average (VWAP stand-in) and closes on "
             "the trade's side = buy the ATM option; stop NIFTY's day low (high for puts) so far; half at 1:1.5, half at 1:2. A new entry "
             "needs NIFTY to move 15 points away from the average first.")
def _(D, Q):
    m0 = T(Q["at"]) - 1; K = D.atm(m0); co, po = oi_sum(D, m0, K, Q["width"])
    if co <= 0 or po <= 0 or co == po: return []
    s = 1 if po > co else -1; (h1, l1), (h2, l2) = hl(D, 0, 30), hl(D, 30, 60)
    if (s > 0 and not h2 > h1) or (s < 0 and not l2 < l1): return []
    vw = vwap_arr(D); out = []; armed = True
    for m in range(m0 + 1, 345):
        if not (np.isfinite(D.C[m]) and np.isfinite(vw[m])): continue
        if not armed:
            if abs(D.C[m] - vw[m]) > 3 * Q["near"]: armed = True
            continue
        if (s > 0 and D.L[m] <= vw[m] + Q["near"] and D.C[m] > vw[m]) or (s < 0 and D.H[m] >= vw[m] - Q["near"] and D.C[m] < vw[m]):
            stop = float(np.nanmin(D.L[: m + 1])) if s > 0 else float(np.nanmax(D.H[: m + 1])); c = float(D.C[m])
            if s * (c - stop) <= 0: continue
            out.append(I(D, s, m, stop, rr=Q["r1"], itgt2=c + s * Q["r2"] * abs(c - stop))); armed = False
            if len(out) >= 2: break
    return out


untestable("V498", "A crippled butterfly bought at 3:15 pm the day before expiry and held into expiry day; overnight multi-leg holds are not in the engine.")
untestable("V503-1", "Needs advance/decline and the sector heat map with PCR to pick the day's side; breadth and sector data are not in the data.")


@strat("V505", "9 EMA cross with a confirmation candle, out within 3 candles", "buy",
       P=dict(maxn=3, hold=15, slope=3),
       GRID=dict(slope=[0, 6]),
       notes="15-minute trend: the last complete 15-minute close above its 9 EMA = calls only (below = puts). 5 minutes: a candle closing "
             "above the 9 EMA after a close below it, the 9 EMA higher than 3 candles ago (not flat), and the next candle breaking its high "
             "= buy at that touch; stop the crossing candle's low; out after 15 minutes (the 2-4 candle exit). Mirror for puts.")
def _(D, Q):
    B = D.bars(5); em = D.ind("ema", 5, 9); B15 = D.bars(15); e15 = D.ind("ema", 15, 9); out = []
    for j in range(max(1, Q["slope"]), B.n - 1):
        e = int(B.e[j])
        if e > 355 or not (np.isfinite(B.c[j]) and np.isfinite(em[j]) and np.isfinite(em[j - 1]) and np.isfinite(B.c[j - 1])): continue
        k = B15.at(e)
        if k < 0 or not np.isfinite(e15[k]) or not np.isfinite(B15.c[k]): continue
        s = 1 if B15.c[k] > e15[k] else -1
        if s * (B.c[j] - em[j]) > 0 and s * (B.c[j - 1] - em[j - 1]) <= 0 and (Q["slope"] == 0 or s * (em[j] - em[j - Q["slope"]]) > 0):
            trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, e + 5)
            if m is not None: out.append(I(D, s, m, B.l[j] if s > 0 else B.h[j], ref=trig))
    return out


@strat("V506", "Supertrend, RSI 70, R1 and upper Bollinger, premium about 1% of NIFTY (DD Nifty)", "buy",
       P=dict(strike="sig", maxn=3, rsi_hi=70, prem=1.0),
       GRID=dict(rsi_hi=[60, 75], prem=[0.5, 1.5]),
       fixed=("strike", "expiry"),
       notes="5 minutes, from the first finished candle (entry from 9:20): Supertrend(10,3) up, RSI(14) over 70, a close above yesterday's pivot R1 and above the upper "
             "Bollinger band (20, 2) = buy the option priced nearest 1% of NIFTY (about Rs 250) at the next candle; the Supertrend line is "
             "the stop and the exit (out when it flips); out by 3:15 pm. Puts flip every condition.")
def _(D, Q):
    B = D.bars(5); line, dr = D.ind("st", 5, 10, 3.0); rs = D.ind("rsi", 5, 14); bl, bm, bu = D.ind("bb", 5, 20, 2.0); pv = pivots(D)
    exu, exd = sig_from(D, 5, dr < 0), sig_from(D, 5, dr > 0)
    with np.errstate(invalid="ignore"):
        up = (dr > 0) & (rs > Q["rsi_hi"]) & (B.c > pv["R1"]) & (B.c > bu); dn = (dr < 0) & (rs < 100 - Q["rsi_hi"]) & (B.c < pv["S1"]) & (B.c < bl)
    out = []
    for s, j, m in scan(D, 5, up, dn, "09:15", "15:00"):
        K = D.by_premium(s, m, Q["prem"] / 100 * D.Cf[m], 0)
        if K is not None: out.append(opt_intent(s, m, K, 0, istop=float(line[j]), ref=float(D.Cf[m]), sig=exu if s > 0 else exd))
    return out


untestable("V507-1", "The breakout zone on the premium chart is drawn by hand; no rule marks it.")


@strat("V507-4", "Jodi: buy a call and a put of about Rs 35 each on expiry day, combined stop 30", "hedged",
       P=dict(maxn=1, days="exp_only", tx="15:25", at="12:00", prem=35.0, cs=30.0, ct=45.0, pdiff=3.0),
       GRID=dict(at=["11:00", "14:00"], prem=[20.0, 60.0], cs=[15.0, 45.0], ct=[30.0, 80.0], pdiff=[6.0, 99.0]),
       notes="Expiry day, late morning (12:00): the call and the put whose premiums are nearest Rs 35 are bought together, skipped when their prices differ by more than Rs 3; out when the pair "
             "has lost 30 points combined or gained 45 (a combined Rs 110-120 from Rs 70), else at 3:25 pm. The 'during a consolidation' "
             "condition is not coded.")
def _(D, Q):
    m = T(Q["at"]) - 1; kc, kp = D.by_premium(1, m, Q["prem"], 0), D.by_premium(-1, m, Q["prem"], 0)
    if kc is None or kp is None: return []
    if abs(float(D.opt(1, kc, 0)["cf"][m]) - float(D.opt(-1, kp, 0)["cf"][m])) > Q["pdiff"]: return []
    return [legs_intent(m, [(1, kc, 1), (-1, kp, 1)], cstop_pts=Q["cs"], ctgt_pts=Q["ct"])]




@strat("V511", "Bow and Arrow: inside bar, a fake poke, then the break the other way, 1:3", "buy",
       P=dict(maxn=2, rr_t=3.0, wait=2),
       GRID=dict(rr_t=[1.5, 2.0, 4.0], wait=[1, 4]),
       notes="5 minutes: candle 2 inside candle 1 (the mother); candle 3 trades beyond candle 2's high but closes back inside candle 2 (the "
             "fakeout) and stays inside candle 1; no trade when it breaks candle 2 on both sides = sell (put) when NIFTY breaks candle 3's low within 2 candles; stop candle 3's high; target 1:3; stop to cost at "
             "1:2. Mirror when candle 3 pokes under candle 2's low.")
def _(D, Q):
    B = D.bars(5); out = []
    for j in range(2, B.n):
        e = int(B.e[j])
        if e > 355 or not all(np.isfinite(B.c[k]) for k in (j - 2, j - 1, j)): continue
        i1, i2 = j - 2, j - 1
        if not (B.h[i2] <= B.h[i1] and B.l[i2] >= B.l[i1]): continue
        if B.h[j] > B.h[i1] or B.l[j] < B.l[i1] or (B.h[j] > B.h[i2] and B.l[j] < B.l[i2]): continue
        inside3 = B.l[i2] <= B.c[j] <= B.h[i2]
        if B.h[j] > B.h[i2] and inside3: s, trig, st = -1, B.l[j], B.h[j]
        elif B.l[j] < B.l[i2] and inside3: s, trig, st = 1, B.h[j], B.l[j]
        else: continue
        m = touch_after(D, trig, s, e, e + 5 * Q["wait"])
        if m is not None and abs(trig - st) > 0: out.append(I(D, s, m, st, rr=Q["rr_t"], ref=trig, ibe=2.0))
    return sorted(out, key=lambda x: x["m"])


@strat("V513-1", "9/21 EMA cross stop-and-reverse on 15 minutes, out at 3:15 (futures rule, options bought)", "buy",
       P=dict(maxn=10, f=9, sl=21, tf=15),
       GRID=dict(f=[5, 13], sl=[15, 50], tf=[5, 30]),
       notes="NIFTY 15 minutes: EMA 9 crossing above EMA 21 on a closed candle = buy the ATM call; crossing below = the put; each opposite "
             "cross closes and reverses; anything open at 3:15 pm is closed (the next day starts flat, waiting for a cross). No stop.")
def _(D, Q):
    tf = Q["tf"]; xs, a, b = _crosses(D, tf, ("ema", Q["f"]), ("ema", Q["sl"]))
    with np.errstate(invalid="ignore"):
        exu, exd = sig_from(D, tf, a < b), sig_from(D, tf, a > b)
    return [{"s": s, "m": e, "sig": exu if s > 0 else exd} for s, j, e in xs]


@strat("V513-2", "50/200 EMA cross stop-and-reverse, the 15-minute version, out at 3:15", "buy",
       P=dict(maxn=10, f=50, sl=200, tf=15),
       GRID=dict(f=[20], sl=[100], tf=[5, 30]),
       notes="The daily version holds for weeks to years and is not tested; the video also ran it on 15 minutes with a forced 3:15 pm "
             "close, which is this: EMA 50 crossing above EMA 200 on a 15-minute close = buy the ATM call, below = the put; the opposite "
             "cross reverses; out at 3:15 pm. No stop.")
def _(D, Q):
    tf = Q["tf"]; xs, a, b = _crosses(D, tf, ("ema", Q["f"]), ("ema", Q["sl"]))
    with np.errstate(invalid="ignore"):
        exu, exd = sig_from(D, tf, a < b), sig_from(D, tf, a > b)
    return [{"s": s, "m": e, "sig": exu if s > 0 else exd} for s, j, e in xs]


untestable("V514", "Needs an F&O stock with a big OI change and stock volume (the low-volume inside candle); stock data is not in the store.")
untestable("V516", "Buys at the 9:15 open and sells within 10-15 seconds; needs tick prices, the data is 1-minute.")
untestable("V517", "A monthly 1-2-3-4 lot ladder held for the series; multi-week, monthly chain not in the data.")
untestable("V518-1", "Buys recently listed IPO stocks on base breakouts, held for weeks; stocks.")


@strat("V525", "Supertrend flip, buy the break of the flip candle, 20-point option stop", "buy",
       P=dict(strike="atm", maxn=1, st_n=10, st_k=3.0, sl=20.0, wait=3),
       GRID=dict(st_n=[7, 14], st_k=[2.0, 4.0], sl=[10.0, 30.0], wait=[1, 6]),
       notes="5 minutes: NIFTY closes above the Supertrend (10,3; settings not stated) after closing below it = mark that candle's high; "
             "buy the ATM call when NIFTY trades above it within 3 candles; out if the option falls 20 points from the entry; no target; "
             "out when a 5-minute candle closes back across the Supertrend, else at 15:15. Puts mirror on a close below, using the candle's low. One entry a day.")
def _(D, Q):
    B = D.bars(5); line, dr = D.ind("st", 5, Q["st_n"], Q["st_k"]); pl = D.ind_prev("st", 5, Q["st_n"], Q["st_k"])[0]; ok = np.isfinite(pl); l0 = float(pl[ok][-1]) if ok.any() else NAN
    for j in range(B.n):
        e = int(B.e[j]); c1, l1 = (B.c[j - 1], line[j - 1]) if j else (D.PC, l0)      # the first candle is compared with yesterday's last
        if e > 355 or not (np.isfinite(B.c[j]) and np.isfinite(line[j]) and np.isfinite(l1) and np.isfinite(c1)): continue
        for s in (1, -1):
            if s * (B.c[j] - line[j]) > 0 and s * (c1 - l1) <= 0:
                trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, e + 5 * Q["wait"])
                if m is None: continue
                with np.errstate(invalid="ignore"): ex = sig_from(D, 5, (B.c < line) if s > 0 else (B.c > line))
                return [I(D, s, m, None, pstop_pts=Q["sl"], ref=trig, sig=ex)]
    return []


@strat("V526-1", "PCR above 1 and not falling: buy at the option's VWAP after 11:00, Rs 20 target (Nitin Murarka)", "buy",
       P=dict(strike="sig", maxn=2, tx="15:15", at="11:00", lag=30, width=5, tp=20.0, max_sl=20.0, exp_lo=28.0, exp_hi=38.0),
       GRID=dict(at=["10:30", "12:00"], lag=[15, 60], width=[3, 8], tp=[12.0, 30.0], max_sl=[12.0, 30.0]),
       fixed=("strike", "expiry"),
       notes="Breadth and sectors are not in the data. At 11:00 the put / call OI ratio over ATM +-5 strikes: above 1 and not lower than 30 "
             "minutes earlier = calls; under 1 and not higher = puts; the open interest added since the morning over the same strikes must "
             "be larger on the put side for calls (call side for puts). The ATM option of that side; on an expiry day this week's only when "
             "it costs about Rs 30-35 (28-38) at 11:00, with a target of double the price paid, else next week's: when a 1-minute candle dips to its own VWAP and "
             "closes green above it (the reversal), buy; stop 1 under its day low, skipped when that is more than Rs 20 away; target +Rs 20. "
             "At most 2, 15 minutes apart.")
def _(D, Q):
    m0 = T(Q["at"]) - 1; m1 = m0 - Q["lag"]; K = D.atm(m0)
    co, po = oi_sum(D, m0, K, Q["width"]); c1, p1 = oi_sum(D, m1, K, Q["width"])
    if min(co, po, c1, p1) <= 0: return []
    r0, r1 = po / co, p1 / c1; s = 1 if (r0 > 1 and r0 >= r1) else (-1 if (r0 < 1 and r0 <= r1) else 0)
    if not s: return []
    dc, dp = oi_change(D, m0, K, Q["width"])
    if s * (dp - dc) <= 0: return []
    e = 0; tg = {"ptgt_pts": Q["tp"]}
    if D.is_exp:
        o = D.opt(s, K, 0); p0 = float(o["cf"][m0]) if o is not None else NAN
        if np.isfinite(p0) and Q["exp_lo"] <= p0 <= Q["exp_hi"]: tg = {"ptgt_x": 1.0}
        else: e = 1
    o = D.opt(s, K, e)
    if o is None: return []
    vw = opt_vwap(o); out = []; last = -99
    for m in range(m0 + 1, 345):
        if m - last < 15 or not (np.isfinite(o["l"][m]) and np.isfinite(vw[m - 1]) and np.isfinite(o["c"][m]) and np.isfinite(o["o"][m])): continue
        if o["l"][m] <= vw[m - 1] < o["c"][m] and o["c"][m] > o["o"][m]:
            stop = float(np.nanmin(o["l"][: m + 1])) - 1
            if o["c"][m] - stop > Q["max_sl"]: continue
            out.append(opt_intent(s, m, K, e, stop=stop, **tg)); last = m
            if len(out) >= 2: break
    return out
