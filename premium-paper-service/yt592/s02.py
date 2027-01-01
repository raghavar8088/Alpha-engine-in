"""Rows 45-94 of the testable list (V58-3 .. V233)."""
import numpy as np
from yt592 import eng as E
from yt592.kit import (strat, untestable, T, I, hl, candle, green, red, body, rng, first_break, scan, sig_from, swing_low, swing_high, pivots,
                 vwap_bars, vwap_arr, opt_bars, opt_vwap, buy_stop_intent, opt_intent, legs_intent, touch_after, close_beyond, range_rank,
                 opt_hist_bars, ha_bars, daily_ind, prev_close_at, oi_sum, oi_change, first_oi, fresh, NAN)


def sig_opt(ob, mask):
    s = np.zeros(375, bool)
    with np.errstate(invalid="ignore"):
        for j in range(ob["n"]):
            if mask[j] and np.isfinite(ob["c"][j]): s[int(ob["e"][j])] = True
    return s


def last_ok(x):
    x = np.asarray(x, float); x = x[np.isfinite(x)]; return float(x[-1]) if len(x) else NAN


@strat("V58-3", "Fixed-time direction trade (futures rule, options bought)", "buy",
       P=dict(maxn=1, at="10:00", sl=100.0, tp=200.0),
       GRID=dict(at=["09:30", "10:30", "11:00"], sl=[50.0, 75.0], tp=[100.0, 150.0, 300.0]),
       notes="At 10:00: NIFTY above yesterday's close = buy the ATM call, below = the ATM put. Stop 100 NIFTY points, target 200; "
             "neither hit: out at 15:15 (not stated). The instrument is not stated (futures implied); tested by buying the option.")
def _(D, Q):
    m = T(Q["at"]) - 1; c = D.Cf[m]
    if not np.isfinite(c) or c == D.PC: return []
    s = 1 if c > D.PC else -1
    return [I(D, s, m, c - s * Q["sl"], pts=Q["tp"])]


@strat("V75", "Hammer after a fall on a gap-up day (Bank Nifty rule on NIFTY)", "buy",
       P=dict(maxn=1, fall=50.0, wick=2.0, last="12:00"),
       GRID=dict(fall=[30.0, 70.0], wick=[1.5, 3.0], last=["10:30", "14:00"]),
       notes="Taught on Bank Nifty (100-150 points), here NIFTY with 50 points. Gap up, NIFTY falls 50 points from today's open "
             "without trading back to yesterday's close, a 5-minute hammer (lower wick at least 2x the body, small upper wick): buy the "
             "call when its high trades; stop its low; out when a red candle breaks the low of the last green candle (the hammer or a later "
             "one). Gap down + shooting star mirror it.")
def _(D, Q):
    if not np.isfinite(D.gap) or D.gap == 0: return []
    s = 1 if D.open > D.PC else -1; B = D.bars(5)
    for j in range(B.n):
        e = int(B.e[j])
        if e > T(Q["last"]) or not np.isfinite(B.c[j]): continue
        bd = max(body(B, j), 0.05); top, bot = max(B.o[j], B.c[j]), min(B.o[j], B.c[j])
        if s > 0:
            ok = (D.open - B.l[j] >= Q["fall"]) and np.nanmin(B.l[: j + 1]) > D.PC and (bot - B.l[j]) >= Q["wick"] * bd and (B.h[j] - top) <= bd
        else:
            ok = (B.h[j] - D.open >= Q["fall"]) and np.nanmax(B.h[: j + 1]) < D.PC and (B.h[j] - top) >= Q["wick"] * bd and (bot - B.l[j]) <= bd
        if not ok: continue
        trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, min(e + 15, T(Q["last"])))
        if m is None: continue
        ex = np.zeros(B.n, bool); last_g = None
        for k in range(j, B.n):
            if not np.isfinite(B.c[k]): continue
            if (s > 0 and red(B, k) or s < 0 and green(B, k)) and last_g is not None:
                if (s > 0 and B.l[k] < B.l[last_g]) or (s < 0 and B.h[k] > B.h[last_g]): ex[k] = True
            if (s > 0 and green(B, k)) or (s < 0 and red(B, k)): last_g = k
        return [I(D, s, m, B.l[j] if s > 0 else B.h[j], ref=trig, sig=sig_from(D, 5, ex))]
    return []


@strat("V95", "Gap-side option sale at 9:30", "sell",
       P=dict(maxn=1, tx="15:15", at="09:30", prem=36.0, width=6.0, sl=19.0, dmin=0.01),
       GRID=dict(at=["09:20", "09:45", "10:00"], prem=[20.0, 50.0, 70.0], width=[3.0, 12.0], sl=[10.0, 30.0, 40.0], dmin=[0.0, 0.0075, 0.015]),
       notes="At 9:30 NIFTY below yesterday's 3:15 price: sell this week's call priced Rs 30-42 (nearest Rs 36); above: sell the put. "
             "The strike must be at least 1% away from NIFTY; if this week has none at that price, next week's options are used the same way. "
             "The data holds next week's options only to about 150 points from the money, so most expiry days and days before expiry are "
             "skipped. Stop 19 points above the sale; otherwise bought back at 3:15. One trade a day.")
def _(D, Q):
    m = T(Q["at"]) - 1; ref = prev_close_at(D, "15:15"); c = D.Cf[m]
    if not (np.isfinite(ref) and np.isfinite(c)) or c == ref: return []
    cp = 1 if c < ref else -1
    for e in (0, 1):
        best = None
        for K in D.strikes():
            o = D.opt(cp, K, e) if cp * (K - c) >= Q["dmin"] * c else None
            if o is None or not fresh(o, m): continue
            x = abs(o["cf"][m] - Q["prem"])
            if x <= Q["width"] and (best is None or x < best[0]): best = (x, K)
        if best: return [legs_intent(m, [(cp, best[1], -1, e)], lstop_pts=[Q["sl"]], dir=-cp)]
    return []


@strat("V100", "Smaller of the first two 3-minute candles", "buy",
       P=dict(maxn=1, rr_t=2.0, out="09:30"),
       GRID=dict(rr_t=[1.0, 1.5, 3.0], out=["09:45", "10:00"]),
       notes="The smaller BODY of the 9:15 and 9:18 three-minute candles; from 9:21 buy the call when NIFTY trades above that body, the "
             "put below; stop = a 3-minute close back at the other end of the body; target 2:1; out by 9:30.")
def _(D, Q):
    a, b = candle(D, "09:15", 3), candle(D, "09:18", 3)
    if a is None or b is None: return []
    c = a if abs(a["c"] - a["o"]) <= abs(b["c"] - b["o"]) else b; hi, lo = max(c["o"], c["c"]), min(c["o"], c["c"])
    if hi - lo <= 0: return []
    r = first_break(D, hi, lo, T("09:21"), T(Q["out"]) - 2, mode="touch")
    if not r: return []
    s, m = r; B = D.bars(3); other = lo if s > 0 else hi
    with np.errstate(invalid="ignore"):
        ex = sig_from(D, 3, (B.c < other) if s > 0 else (B.c > other))
    return [I(D, s, m, None, tgt=(hi if s > 0 else lo) + s * Q["rr_t"] * (hi - lo), ref=hi if s > 0 else lo, sig=ex, tx=Q["out"])]


def _marked(D):
    """(highs, lows) of yesterday's blocks 9:15-12:00, 12:00-1:00, 1:00-close that NIFTY did not trade through later yesterday"""
    X = D.prev_minutes(1); hi, lo = [], []
    for a, b in ((0, 165), (165, 225), (225, 375)):
        H, L = X[a:b, 1], X[a:b, 2]
        if not np.isfinite(H).any(): continue
        h, l = float(np.nanmax(H)), float(np.nanmin(L)); H2, L2 = X[b:, 1], X[b:, 2]
        if not (H2 > h).any(): hi.append(h)
        if not (L2 < l).any(): lo.append(l)
    return hi, lo


@strat("V101", "Previous-day liquidity sweep, then a structure shift", "buy",
       P=dict(maxn=1, look=6, pull=0.5, last="13:00", wait=12),
       GRID=dict(look=[4, 10], pull=[0.382, 0.618], last=["11:30", "14:30"], wait=[6, 24]),
       notes="Reduced to rules: a 5-minute candle trades above yesterday's high (the sweep) and closes back below it; then a 5-minute close "
             "below the lowest low of the last 6 candles (structure shift); entry when NIFTY comes back to 50% of the move from the sweep "
             "high (the highest high since NIFTY first traded above yesterday's high) to that close, within 12 candles; stop above the sweep high. "
             "Target: the next marked level below. Marked are the highs and lows of yesterday's blocks 9:15-12:00, 12:00-1:00 and 1:00-close, "
             "without those NIFTY had already passed later yesterday or today; if none is left there is no trade. Mirror below yesterday's low.")
def _(D, Q):
    B = D.bars(5); out = []; hi, lo = _marked(D)
    for s, lv in ((-1, D.PH), (1, D.PL)):
        j0 = jt = None
        for j in range(B.n):
            e = int(B.e[j])
            if e > T(Q["last"]) or not np.isfinite(B.c[j]): continue
            if jt is None and ((s < 0 and B.h[j] > lv) or (s > 0 and B.l[j] < lv)): jt = j
            if j0 is None:
                if (s < 0 and B.h[j] > lv and B.c[j] < lv) or (s > 0 and B.l[j] < lv and B.c[j] > lv): j0 = j
                continue
            prior = (B.l if s < 0 else B.h)[max(0, j - Q["look"]): j]
            if not np.isfinite(prior).any(): continue
            if (s < 0 and B.c[j] < np.nanmin(prior)) or (s > 0 and B.c[j] > np.nanmax(prior)):
                ext = np.nanmax(B.h[jt: j + 1]) if s < 0 else np.nanmin(B.l[jt: j + 1])
                lvl = B.c[j] + (ext - B.c[j]) * Q["pull"]; m = touch_after(D, lvl, -s, e, min(e + Q["wait"] * 5, 360))
                if m is not None:                                           # the next marked level NIFTY has not reached yet today
                    if s < 0: g = [x for x in lo if x < np.nanmin(D.L[: m + 1]) and x <= min(lvl, D.Cf[m]) - 1]
                    else: g = [x for x in hi if x > np.nanmax(D.H[: m + 1]) and x >= max(lvl, D.Cf[m]) + 1]
                    if g: out.append(I(D, s, m, ext + 2 if s < 0 else ext - 2, tgt=max(g) if s < 0 else min(g), ref=lvl))
                break
    return sorted(out, key=lambda x: x["m"])


@strat("V105", "Camarilla levels on the option with a 200 EMA channel", "buy",
       P=dict(strike="sig", maxn=2, tx="15:15", sl=25.0, slope=10, lvl="H3"),
       GRID=dict(sl=[15.0, 35.0], slope=[5, 20], lvl=["H4"]),
       fixed=("strike", "expiry"),
       notes="ATM call and put of the open (next week's on an expiry day). Camarilla levels from yesterday's high/low/close of the same "
             "option; a 1-minute close above H3 (or H4) while the 200 EMA of its highs and of its lows both rise over 10 minutes (warmed "
             "up with yesterday's minutes) and NIFTY is on the same side of its day average = buy; stop 25 points; half at the next level "
             "(H4 / H5), half held.")
def _(D, Q):
    K = D.atm(0); e = 1 if D.is_exp else 0; out = []
    for s in (1, -1):
        pv = D.opt_prev(s, K, e)
        if pv is None or not np.isfinite(pv["c"]).any(): continue
        PH, PL = np.nanmax(pv["h"]), np.nanmin(pv["l"]); PC = pv["cf"][-1]; r = PH - PL
        lv = {"H3": PC + r * 1.1 / 4, "H4": PC + r * 1.1 / 2, "H5": PC * PH / max(PL, 0.05)}
        a, nxt = lv[Q["lvl"]], lv["H4" if Q["lvl"] == "H3" else "H5"]
        if not nxt > a: continue
        h = opt_hist_bars(D, s, K, e, 1)
        if h is None: continue
        c, hh, ll, oo, n = h; off = len(c) - n; eh = E.ema(hh, 200); el = E.ema(ll, 200); vw = vwap_arr(D)
        for m in range(Q["slope"], 360):
            i = off + m
            if not (np.isfinite(c[i]) and np.isfinite(c[i - 1]) and np.isfinite(eh[i - Q["slope"]])): continue
            if c[i] > a >= c[i - 1] and eh[i] > eh[i - Q["slope"]] and el[i] > el[i - Q["slope"]] and s * (D.Cf[m] - vw[m]) > 0:
                out.append(opt_intent(s, m, K, e, stop=c[i] - Q["sl"], tgt=nxt, ptgt2=None)); break
    return sorted(out, key=lambda x: x["m"])


@strat("V107", "Short strangle chosen by premium steps", "sell",
       P=dict(maxn=1, tx="14:00", at="10:15", steps=2, chain="next"),
       GRID=dict(at=["09:45", "11:00"], steps=[1, 3], chain=["near"]),
       notes="The video steps out on the MONTHLY chain; only weekly chains are in the data, so next week's chain stands in: strike + the "
             "option's premium (rounded to 50), twice, for each side; this week's chain is used when next week's strike has no price. Sell "
             "that call and put of this week's expiry at 10:15; out at 2 pm. No stop.")
def _(D, Q):
    m = T(Q["at"]) - 1; atm = D.atm(m); legs = []
    for s in (1, -1):
        K = atm
        for _ in range(Q["steps"]):
            p = NAN
            for e in ((1, 0) if Q["chain"] == "next" else (0,)):
                o = D.opt(s, K, e)
                if o is not None and np.isfinite(o["cf"][m]): p = float(o["cf"][m]); break
            if not np.isfinite(p): return []
            K = int(round((K + s * p) / 50) * 50)
        legs.append((s, K, -1))
    return [legs_intent(m, legs)]


untestable("V108-1", "Needs advance/decline, the top-10 stocks and sector data (and NIFTY futures VWAP); not in the data.")


@strat("V109", "Overnight +50% option (Sanket Thakar)", "buy",
       P=dict(strike="sig", maxn=2, tx="15:29", pstop=0.5, at="09:20", prem=62.5, rise=0.5, x_next="09:25", exp_rule="next"),
       GRID=dict(at=["09:30", "10:00"], prem=[40.0, 90.0], rise=[0.3, 0.7], x_next=["09:16", "10:30"], exp_rule=["same", "skip"]),
       fixed=("strike", "expiry"),
       notes="At 9:20 the call and put nearest Rs 62.5 (Rs 50-75) of this week's expiry; a standing buy-stop 50% higher on each (both may fill); "
             "stop 50% below the entry, which also works on the exit morning; otherwise sold at 9:25 the next trading day. On an expiry day next week's options are used "
             "(as the 12-video test's taught reading; exp_rule 'same' = today's option closed at 15:29, 'skip' = no trade).")
def _(D, Q):
    m = T(Q["at"]) - 1; out = []
    if D.is_exp and Q["exp_rule"] == "skip": return []
    e = 1 if (D.is_exp and Q["exp_rule"] == "next") else 0
    for s in (1, -1):
        K = D.by_premium(s, m, Q["prem"], e, 50.0 if Q["prem"] == 62.5 else Q["prem"] * 0.8, 75.0 if Q["prem"] == 62.5 else Q["prem"] * 1.2)
        if K is None: continue
        p = D.opt(s, K, e)["cf"][m]
        hold = {} if (D.is_exp and e == 0) else {"hold_days": 1, "x_next": Q["x_next"]}
        out.append(buy_stop_intent(s, m, K, e, p * (1 + Q["rise"]), "15:29", overlap=True, **hold))
    return out


@strat("V111-1", "9:16 Mantra: first red 1-minute candle, Rs 40 option", "buy",
       P=dict(strike="p40", maxn=1, hold=15, rr_t=2.0, within=10, wait=15),
       GRID=dict(rr_t=[1.0, 3.0], within=[5, 20], wait=[5, 30]),
       notes="Skip the 9:15 minute; the first red 1-minute NIFTY candle within 10 minutes is marked. NIFTY trades above its high = buy "
             "the option nearest Rs 40 (call), below its low = the Rs 40 put, within 15 minutes. Stop: the other end of the red candle "
             "(the stop is loose in the video); target 2x the candle's range; out after 15 minutes. The 5-minute red-bar control "
             "line (no calls while NIFTY is below the 5-minute red bar until it breaks above) and the 30/31 SMA hold confirmation are left out.")
def _(D, Q):
    r = next((k for k in range(1, Q["within"] + 1) if np.isfinite(D.C[k]) and np.isfinite(D.O[k]) and D.C[k] < D.O[k]), None)
    if r is None: return []
    hi, lo = D.H[r], D.L[r]
    if not hi > lo: return []
    b = first_break(D, hi, lo, r + 1, r + Q["wait"], mode="touch")
    if not b: return []
    s, m = b
    return [I(D, s, m, lo if s > 0 else hi, rr=Q["rr_t"], ref=hi if s > 0 else lo)]


def _far(D, cp, K, dist, m, e=0):
    """the strike dist points out from K on side cp, or the farthest stored one nearer K that traded in the 5 minutes to m"""
    for d in range(int(dist), 0, -50):
        o = D.opt(cp, K + cp * d, e)
        if o is not None and np.isfinite(o["c"][max(0, m - 4): m + 1]).any(): return K + cp * d
    return None


@strat("V113", "9:40 rule: OI and VWAP pick the sale", "hedged",
       P=dict(maxn=1, tx="15:20", at="09:40", hedge=700, width=2, stop1=0.70, stop2=0.50, dte_set="0,1"),
       GRID=dict(at=["09:30", "10:00"], hedge=[300, 500], width=[1, 4], stop1=[0.5, 1.0], stop2=[0.3, 0.7], dte_set=["0", "1", "0,1,2"]),
       notes="At 9:40: change in OI since the open of the ATM and first two OTM calls vs the ATM and first two OTM puts (more call OI "
             "added = bearish) and NIFTY's 9:40 close vs its day average (VWAP stand-in). Both bearish: sell the ATM call; both bullish: "
             "the ATM put; mixed: both. Hedge bought 700 points away, or the farthest stored strike (the data holds about 500 points). "
             "Stop 70% above a single sale, 50% on each leg when both are sold; a stopped leg's hedge is kept to the close; out at "
             "15:20. NIFTY on the day before expiry and expiry day (the video's Monday/Tuesday).")
def _(D, Q):
    if str(D.dte) not in Q["dte_set"].split(","): return []
    m = T(Q["at"]) - 1; K = D.atm(m); vw = vwap_arr(D)[m]
    if not (np.isfinite(vw) and np.isfinite(D.Cf[m])): return []
    dc = dp = 0.0
    for j in range(Q["width"] + 1):
        for cp in (1, -1):
            o = D.opt(cp, K + cp * 50 * j, 0)
            if o is None: continue
            a, b = first_oi(o, m), E.last_val(o["oi"], m)
            if np.isfinite(a) and np.isfinite(b):
                if cp > 0: dc += b - a
                else: dp += b - a
    oi_b = 1 if dp > dc else (-1 if dc > dp else 0); vw_b = 1 if D.Cf[m] > vw else -1
    hc, hp = _far(D, 1, K, Q["hedge"], m), _far(D, -1, K, Q["hedge"], m)
    if oi_b == vw_b == -1:
        return [legs_intent(m, [(1, K, -1), (1, hc, 1)], leg_stop=Q["stop1"], dir=-1)] if hc else []
    if oi_b == vw_b == 1:
        return [legs_intent(m, [(-1, K, -1), (-1, hp, 1)], leg_stop=Q["stop1"], dir=1)] if hp else []
    return [legs_intent(m, [(1, K, -1), (-1, K, -1), (1, hc, 1), (-1, hp, 1)], leg_stop=Q["stop2"])] if hc and hp else []


untestable("V122-2", "Needs stock prices (a top-loser stock's 15-minute candles) and stock options.")


@strat("V130", "200 EMA touch on 1 minute (Bank Nifty rule on NIFTY)", "buy",
       P=dict(strike="itm1", maxn=3, n=200, rr_t=2.0, within=2),
       GRID=dict(n=[100, 50], rr_t=[1.5, 3.0, 4.0], within=[1, 4]),
       notes="Taught on Bank Nifty; tested on NIFTY 1-minute candles. NIFTY comes down to the 200 EMA from above (the last candle clear of "
             "the EMA was above it), a candle touches it and closes above it, then a bullish engulfing "
             "within 2 candles or a morning star: buy the call; stop beyond that candle; target 1:2; to cost at 1:1. Puts mirror it. "
             "ATM or 100 points in the money on Bank Nifty = one strike in the money here.")
def _(D, Q):
    B = D.bars(1); em = D.ind("ema", 1, Q["n"]); out = []; tch = {1: -99, -1: -99}; clr = 0
    for j in range(2, 370):
        if B.l[j - 1] > em[j - 1]: clr = 1                      # the side of the last candle clear of the EMA, before this one
        elif B.h[j - 1] < em[j - 1]: clr = -1
        if not np.isfinite(B.c[j]) or not np.isfinite(em[j]): continue
        if clr > 0 and B.c[j] > em[j] and B.l[j] <= em[j]: tch[1] = j
        if clr < 0 and B.c[j] < em[j] and B.h[j] >= em[j]: tch[-1] = j
        eu = green(B, j) and red(B, j - 1) and B.c[j] >= B.o[j - 1] and B.o[j] <= B.c[j - 1]
        ed = red(B, j) and green(B, j - 1) and B.c[j] <= B.o[j - 1] and B.o[j] >= B.c[j - 1]
        mu = red(B, j - 2) and body(B, j - 1) < 0.3 * max(rng(B, j - 1), 1e-9) and green(B, j) and B.c[j] > (B.o[j - 2] + B.c[j - 2]) / 2
        md = green(B, j - 2) and body(B, j - 1) < 0.3 * max(rng(B, j - 1), 1e-9) and red(B, j) and B.c[j] < (B.o[j - 2] + B.c[j - 2]) / 2
        if (eu or mu) and 0 <= j - tch[1] <= Q["within"] and B.c[j] > em[j]:
            out.append(I(D, 1, j, min(B.l[j], B.l[j - 1]), rr=Q["rr_t"], ibe=1.0)); tch[1] = -99
        if (ed or md) and 0 <= j - tch[-1] <= Q["within"] and B.c[j] < em[j]:
            out.append(I(D, -1, j, max(B.h[j], B.h[j - 1]), rr=Q["rr_t"], ibe=1.0)); tch[-1] = -99
    return out


@strat("V135", "Three Drive: stop hunts, then a structure break", "buy",
       P=dict(maxn=2, tf=1, look=60, hunts=2, r1=1.0, wait=30),
       GRID=dict(tf=[1, 15], look=[6, 24], hunts=[3], r1=[0.5, 2.0], wait=[3, 12]),
       notes="1-minute candles, as taught. Support = the lowest low of the previous 60 candles (one hour); a false break = a candle trades below it and closes back "
             "above; after 2 such hunts (each a new low), a close above the highest high since the first hunt is the structure "
             "break; the call is bought when NIFTY pulls back to that broken high within 30 minutes (no pullback = no trade). Stop 2 points "
             "under the lowest hunt low; half at 1:1, half at the high where the fall began (highest high of the hour before the "
             "first hunt); the second half's stop moves to cost at the first target. Resistance mirrors it.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); out = []; L = Q["look"]
    for s in (1, -1):
        hunts = []; base = None
        for j in range(L, B.n):
            e = int(B.e[j])
            if not np.isfinite(B.c[j]) or e > 360: continue
            prior = slice(j - L, j)
            if not hunts:
                sup = np.nanmin(B.l[prior]) if s > 0 else np.nanmax(B.h[prior])
                if (s > 0 and B.l[j] < sup < B.c[j]) or (s < 0 and B.h[j] > sup > B.c[j]):
                    hunts = [(j, B.l[j] if s > 0 else B.h[j])]; base = sup
                    start = np.nanmax(B.h[prior]) if s > 0 else np.nanmin(B.l[prior])
                continue
            ext = hunts[-1][1]
            if (s > 0 and B.l[j] < ext and B.c[j] > ext) or (s < 0 and B.h[j] > ext and B.c[j] < ext): hunts.append((j, B.l[j] if s > 0 else B.h[j]))
            elif (s > 0 and B.c[j] < ext) or (s < 0 and B.c[j] > ext): hunts = []; continue
            if len(hunts) >= Q["hunts"]:
                j0 = hunts[0][0]; hh = np.nanmax(B.h[j0:j]) if s > 0 else np.nanmin(B.l[j0:j])
                if (s > 0 and B.c[j] > hh) or (s < 0 and B.c[j] < hh):
                    lo = min(x[1] for x in hunts) if s > 0 else max(x[1] for x in hunts); stop = lo - 2 if s > 0 else lo + 2
                    m = touch_after(D, hh, -s, e, min(e + Q["wait"] * tf, 360))
                    c = D.Cf[m] if m is not None else NAN                     # skipped if that minute already ended at the stop or beyond the first target
                    if m is not None and s * (start - hh) > 0 and s * ((D.L[m] if s > 0 else D.H[m]) - stop) > 0 and s * (c - stop) >= 2 \
                            and s * (hh + s * Q["r1"] * abs(hh - stop) - c) >= 1:
                        out.append(I(D, s, m, stop, rr=Q["r1"], ref=hh, itgt2=start, ibe=Q["r1"]))
                    hunts = []
    return sorted(out, key=lambda x: x["m"])


@strat("V145", "Mother-Baby (inside candle) break", "buy",
       P=dict(maxn=2, tf=15, rr_t=1.0, wait=1),
       GRID=dict(tf=[5, 30], rr_t=[1.5, 2.0], wait=[2, 3]),
       notes="A 15-minute candle fully inside the one before; the call when the next candle trades above the baby's high, the put below "
             "its low; stop the other end of the mother candle; target 1:1. Of several open setups the one that breaks first is traded.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); out = []
    for j in range(1, B.n - 1):
        if not (np.isfinite(B.c[j]) and np.isfinite(B.c[j - 1])): continue
        if not (B.h[j] <= B.h[j - 1] and B.l[j] >= B.l[j - 1]): continue
        e = int(B.e[j]); end = min(e + Q["wait"] * tf, 360)
        mu, md = touch_after(D, B.h[j], 1, e, end), touch_after(D, B.l[j], -1, e, end)
        if mu is None and md is None: continue
        s, m = (1, mu) if (md is None or (mu is not None and mu <= md)) else (-1, md)
        out.append(I(D, s, m, B.l[j - 1] if s > 0 else B.h[j - 1], rr=Q["rr_t"], ref=B.h[j] if s > 0 else B.l[j]))
    return sorted(out, key=lambda x: x["m"])


@strat("V153-1", "VWAP break on 5 minutes, take half the delta (Manjushree Sharma)", "buy",
       P=dict(maxn=3, days="no_exp", wds="0,2,3", tp=25.0, look=5, be=0.10),
       GRID=dict(wds=["0,1,2,3,4", "0,2,3,4"], tp=[15.0, 35.0, 50.0], look=[3, 8]),
       notes="NIFTY 5-minute close below its day average (VWAP stand-in: NIFTY has no volume) and the next candle breaks that candle's "
             "low = ATM put; mirror = call. Target half the delta: +25 premium points at the money. Stop = the swing high of the last 5 "
             "candles (NIFTY); to cost after a 10% gain; out when a 5-minute candle closes back across the day average. Monday, Wednesday "
             "and Thursday only, as taught, and never on an expiry day.")
def _(D, Q):
    if str(D.wd) not in Q["wds"].split(","): return []
    B = D.bars(5); vw = vwap_bars(D, 5); out = []
    with np.errstate(invalid="ignore"):
        exu = sig_from(D, 5, B.c < vw); exd = sig_from(D, 5, B.c > vw)
    for j in range(1, B.n - 1):
        if not np.isfinite(B.c[j]) or not np.isfinite(vw[j]) or B.e[j] > 360: continue
        for s in (1, -1):
            if s * (B.c[j] - vw[j]) > 0 and s * (B.c[j - 1] - vw[j - 1]) <= 0:
                trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, int(B.e[j]), int(B.e[j]) + 5)
                if m is None: continue
                stop = swing_low(B, j, Q["look"]) if s > 0 else swing_high(B, j, Q["look"])
                out.append(I(D, s, m, stop, ptgt_pts=Q["tp"], ref=trig, sig=exu if s > 0 else exd))
    return sorted(out, key=lambda x: x["m"])


@strat("V157-1", "PCR of OI change after 11:00, buy at the option's VWAP (Nitin Murarka)", "buy",
       P=dict(strike="sig", maxn=2, tx="15:15", at="11:00", hi=1.25, lo=0.80, width=0, rr_t=1.5, off=2),
       GRID=dict(at=["10:30", "12:00"], hi=[1.1, 1.5], lo=[0.67, 0.9], width=[3, 5, 8], rr_t=[1.0, 2.0], off=[1, 3]),
       fixed=("strike", "expiry"),
       notes="At 11:00: put OI change / call OI change since the open, over +-N strikes around the strike nearest NIFTY's 9:15 "
             "open (stand-in for the 9:08 pre-open price); N = trading days to expiry counting the expiry day (1 on expiry day, at most 5; "
             "width 0 = this rule). Over 1.25 = calls, under 0.8 = puts. The 0.35-delta option = 2 strikes out of the money at 11:00, "
             "this week's; on an expiry day next week's is bought (no trade if that strike is not stored), while the OI is still read on "
             "the expiring chain. Buy when it trades back down to its own VWAP (it has volume); stop just under its day low; target 1:1.5.")
def _(D, Q):
    m0 = T(Q["at"]) - 1; K0 = D.atm(m0); Kc = D.atm(0, D.open) if np.isfinite(D.open) else K0
    dc, dp = oi_change(D, m0, Kc, Q["width"] or min(D.dte + 1, 5))
    if dc <= 0 and dp <= 0: return []
    pcr = dp / dc if dc > 0 else 99.0
    s = 1 if pcr > Q["hi"] else (-1 if pcr < Q["lo"] else 0)
    if not s: return []
    e = 1 if D.is_exp else 0; K = K0 + s * 50 * Q["off"]; o = D.opt(s, K, e)
    if o is None: return []
    vw = opt_vwap(o); out = []
    for m in range(m0 + 1, 345):
        if not (np.isfinite(o["l"][m]) and np.isfinite(vw[m - 1])): continue
        if o["l"][m] <= vw[m - 1] and o["cf"][m - 1] > vw[m - 1]:
            dl = np.nanmin(o["l"][: m + 1]); stop = dl - 0.5; ref = vw[m - 1]
            if ref - stop <= 0: continue
            out.append(opt_intent(s, m, K, e, stop=stop, tgt=ref + Q["rr_t"] * (ref - stop)))
            if len(out) >= 2: break
    return out


untestable("V163", "An iron condor built 1-2 months before a monthly expiry and held for weeks; the data holds only weekly options a day at a time.")


def _straddle_hist(D, K, tf):
    a = opt_hist_bars(D, 1, K, 0, tf); b = opt_hist_bars(D, -1, K, 0, tf)
    if a is None or b is None or len(a[0]) != len(b[0]): return None
    return a[0] + b[0], a[1] + b[1], a[2] + b[2], a[4]


def _v168_1(D, Q):
    m0 = T("09:30") - 1; K = D.atm(m0); tf = 5
    h = _straddle_hist(D, K, tf)
    if h is None: return [], K
    c, hh, ll, n = h; off = len(c) - n; rs = E.rsi(c, 14); em = E.ema(c, Q["ema_n"])
    c1, p1 = D.opt(1, K, 0), D.opt(-1, K, 0); comb1 = (c1["cf"] + p1["cf"])[:15]
    if not np.isfinite(comb1).any(): return [], K
    lo15 = float(np.nanmin(comb1)); out = []
    for j in range(3, n):
        i = off + j; e = j * tf + tf - 1
        if e > 350 or not np.isfinite(c[i]): continue
        if c[i] < lo15 and rs[i] < Q["rsi_lo"]:
            sh = np.nanmax(c[max(off, i - Q["look"]): i + 1]); stop_pts = sh - c[i]
            if stop_pts <= 0: continue
            ex = np.zeros(375, bool)
            for k in range(j + 1, n):
                if np.isfinite(c[off + k]) and c[off + k] > em[off + k]: ex[min(k * tf + tf - 1, 374)] = True
            out.append(legs_intent(e, [(1, K, -1), (-1, K, -1)], cstop_pts=float(stop_pts), sig=ex)); break
    return out, K


@strat("V168-1", "ATM straddle: first-15-minute low break with RSI below 40, to sell", "sell",
       P=dict(maxn=1, tx="15:15", wd_skip=2, rsi_lo=40, ema_n=34, look=6),
       GRID=dict(rsi_lo=[30, 50], ema_n=[21, 50], look=[3, 12]),
       notes="Combined ATM call + put (strike at 9:30) on 5-minute closes, warmed up with yesterday's candles. From 9:30, a close below "
             "the combined price's 9:15-9:30 low with RSI(14) under 40 = sell both; stop at the previous swing high of the combined price "
             "(highest close of the last 6 candles); out when a candle closes above the 34 EMA, else 15:15. No trade on Wednesdays, as taught "
             "(the first day of a new weekly contract while NIFTY expires on Tuesday; the same weekday is skipped in the Thursday-expiry months).")
def _(D, Q): return _v168_1(D, Q)[0]


@strat("V168-2", "Buy options on a spot band breakout once the straddle-sell stop is hit", "buy",
       P=dict(strike="itm1", maxn=2, band="e5h/s3l", rr_t=2.0, rsi_lo=40, ema_n=34, look=6),
       GRID=dict(band=["e9h/s5l"], rr_t=[1.0, 3.0, 4.0]),
       notes="Only after the V168-1 straddle sale's stop is hit (combined price closes above its swing high): on NIFTY 5-minute candles "
             "with a band of the EMA 5 of highs and the SMA 3 of lows (the video's later band, EMA 9 and SMA 5 of lows, is in the versions; the "
             "source of that EMA 9 is not stated and is taken as the highs), a close above the band then a trade above that candle's high = "
             "slightly ITM call; stop the previous candle's low; target 1:2; out on a close below the band. Puts mirror it.")
def _(D, Q):
    sells, K = _v168_1(D, dict(rsi_lo=Q["rsi_lo"], ema_n=Q["ema_n"], look=Q["look"]))
    if not sells: return []
    it = sells[0]; c, p = D.opt(1, K, 0), D.opt(-1, K, 0)
    if c is None or p is None: return []
    comb = c["cf"] + p["cf"]; entry = comb[min(it["m"] + 1, 374)]; hit = None
    for m in range(it["m"] + 1, 360):
        if np.isfinite(comb[m]) and comb[m] >= entry + it["cstop_pts"]: hit = m; break
    if hit is None: return []
    B = D.bars(5); nh, nl = (5, 3) if Q["band"] == "e5h/s3l" else (9, 5); bh = D.ind("ema", 5, nh, "h"); bl = D.ind("sma", 5, nl, "l"); out = []
    for j in range(1, B.n):
        e = int(B.e[j])
        if e <= hit or e > 355 or not np.isfinite(B.c[j]): continue
        for s in (1, -1):
            if (s > 0 and B.c[j] > bh[j] and B.c[j - 1] <= bh[j - 1]) or (s < 0 and B.c[j] < bl[j] and B.c[j - 1] >= bl[j - 1]):
                trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, e + 10)
                if m is None: continue
                out.append(I(D, s, m, B.l[j - 1] if s > 0 else B.h[j - 1], rr=Q["rr_t"], ref=trig, sig=sig_from(D, 5, (B.c < bl) if s > 0 else (B.c > bh))))
    return sorted(out, key=lambda x: x["m"])


@strat("V170-2", "5/15/50 EMA stack with MACD and Williams %R, 10% target (Himanshu)", "buy",
       P=dict(strike="itm2", maxn=3, ptgt=0.10, pstop=0.05, tf=3, wr=-50.0),
       GRID=dict(tf=[5, 9], wr=[-20.0, -80.0]),
       notes="OBV needs volume and NIFTY has none: that filter is left out. On 3 minutes: EMA 5 > 15 > 50, MACD above its signal and "
             "Williams %R(14) above -50 = call (mirror = put), on the candle where all first hold. In-the-money (about 0.6-0.65 delta = "
             "2 strikes); +10% target, 5% stop, or out when EMA 5 crosses back through EMA 50.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); a, b, c = D.ind("ema", tf, 5), D.ind("ema", tf, 15), D.ind("ema", tf, 50); m_, g, _h = D.ind("macd", tf, 12, 26, 9); wr = D.ind("willr", tf, 14)
    with np.errstate(invalid="ignore"):
        up = (a > b) & (b > c) & (m_ > g) & (wr > Q["wr"]); dn = (a < b) & (b < c) & (m_ < g) & (wr < -100 - Q["wr"])
    exu = sig_from(D, tf, a < c); exd = sig_from(D, tf, a > c)
    return [{"s": s, "m": m, "sig": exu if s > 0 else exd} for s, j, m in scan(D, tf, up, dn, "09:15", "15:00")]


untestable("V171", "Needs stock prices and stock option open interest (the three-bulb barrier is read on single stocks).")


@strat("V174-1", "15-minute pullback to the 10 EMA with a daily trend filter", "buy",
       P=dict(maxn=2, n=10, dn_=10, rr_t=2.0, days_clear=2),
       GRID=dict(n=[20], dn_=[20], rr_t=[1.0, 3.0], days_clear=[1, 3]),
       notes="Daily trend: the last 2 daily candles entirely above the daily 10 EMA = up (below = down). On 15 minutes, a candle touches "
             "the 10 EMA and closes above it green = call (mirror = put). Stop: that candle's low (not stated); target 1:2.")
def _(D, Q):
    tr = 0
    ups = [D.daily(k)[2] > daily_ind(D, "ema", Q["dn_"], k) for k in range(1, Q["days_clear"] + 1)]
    dns = [D.daily(k)[1] < daily_ind(D, "ema", Q["dn_"], k) for k in range(1, Q["days_clear"] + 1)]
    if all(ups): tr = 1
    elif all(dns): tr = -1
    if not tr: return []
    B = D.bars(15); em = D.ind("ema", 15, Q["n"]); out = []
    for j in range(B.n):
        if not np.isfinite(B.c[j]) or B.e[j] > 355: continue
        if tr > 0 and B.l[j] <= em[j] < B.c[j] and green(B, j): out.append(I(D, 1, int(B.e[j]), B.l[j], rr=Q["rr_t"]))
        if tr < 0 and B.h[j] >= em[j] > B.c[j] and red(B, j): out.append(I(D, -1, int(B.e[j]), B.h[j], rr=Q["rr_t"]))
    return out


@strat("V175", "Buy the ATM option only at its own premium support", "buy",
       P=dict(strike="sig", maxn=2, tx="15:15", mark="11:00", near=10.0, body_min=0.5),
       GRID=dict(mark=["10:30", "12:00"], near=[5.0, 20.0], body_min=[0.3, 0.7]),
       fixed=("strike", "expiry"),
       notes="Drawn support / resistance reduced to rules: NIFTY's day low (high) at 11:00 is the support (resistance). Later, when NIFTY "
             "comes within 10 points of it, take the ATM call (put); its own support = its lowest price up to 11:00; buy on the first "
             "green 1-minute candle (body at least half its range) closing above that support, within 15 minutes; stop 1 below the "
             "support. No target: 15:15.")
def _(D, Q):
    a = T(Q["mark"]); hi, lo = hl(D, 0, a); out = []
    for s, lv in ((1, lo), (-1, hi)):
        for m in range(a, 355):
            if not np.isfinite(D.C[m]): continue
            if (s > 0 and D.L[m] <= lv + Q["near"]) or (s < 0 and D.H[m] >= lv - Q["near"]):
                K = D.atm(m); o = D.opt(s, K, 0)
                if o is None or not np.isfinite(o["l"][:a]).any(): break
                sup = np.nanmin(o["l"][:a])
                for q in range(m, min(m + 15, 355)):
                    O, H, L, C = o["o"][q], o["h"][q], o["l"][q], o["c"][q]
                    if not np.isfinite(C) or H <= L: continue
                    if C > O and (C - O) >= Q["body_min"] * (H - L) and C > sup and L <= sup * 1.15:
                        out.append(opt_intent(s, q, K, 0, stop=sup - 1)); break
                break
    return sorted(out, key=lambda x: x["m"])


@strat("V176", "Rs 50 premium, enter on +10 point momentum", "buy",
       P=dict(strike="sig", maxn=1, tx="15:29", at="09:20", prem=50.0, up=10.0, sl=20.0, tp=40.0, dte_set="0,1", vix_cap=14.0),
       GRID=dict(at=["10:00", "10:30"], prem=[30.0, 80.0], up=[5.0, 15.0], sl=[10.0, 30.0], tp=[20.0, 60.0], dte_set=["0,1,2,3,4,5,6"], vix_cap=[99.0, 12.0, 16.0]),
       fixed=("strike", "expiry"),
       notes="At 9:20 the call and put nearest Rs 50; buy whichever first trades 10 points higher; stop 20 points, target 40, a 1:1 "
             "trailing stop (the stop stays 20 points under the highest price since entry); out at 3:29 pm. Only 1 and 0 days "
             "to expiry, and only when VIX is under 14.")
def _(D, Q):
    if str(D.dte) not in Q["dte_set"].split(","): return []
    m = T(Q["at"]) - 1
    if not (np.isfinite(D.vix[m]) and D.vix[m] < Q["vix_cap"]): return []
    out = []
    for s in (1, -1):
        K = D.by_premium(s, m, Q["prem"], 0)
        if K is None: continue
        p = D.opt(s, K, 0)["cf"][m]; lv = p + Q["up"]
        out.append(buy_stop_intent(s, m, K, 0, lv, "15:20", lv - Q["sl"], lv + Q["tp"], oco="a", trail_pts=(0.0, Q["sl"])))
    return out


@strat("V177-1", "33 EMA band + RSI 55/45 + VWAP breakout (Sankalp)", "buy",
       P=dict(strike="atm", maxn=3, tf=9, n=33, rsi_hi=55, r1=1.0, r2=3.0),
       GRID=dict(tf=[5, 15], n=[21, 50], rsi_hi=[60, 65], r1=[0.5, 2.0], r2=[2.0, 4.0]),
       notes="9-minute candles (their backtested timeframe). The candle's whole body above the 33 EMA of highs, RSI(14) over 55, close "
             "above VWAP (day average) = call, on the first such candle (first-time breakout); mirror below the 33 EMA of lows with RSI "
             "under 45. Stop the signal candle's low; the three Fibonacci-pivot targets become half at 1:1 and half at 1:3; "
             "the rest's stop moves to cost at the first target; the further trail is not coded.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); eh = D.ind("ema", tf, Q["n"], "h"); el = D.ind("ema", tf, Q["n"], "l"); rs = D.ind("rsi", tf, 14); vw = vwap_bars(D, tf)
    with np.errstate(invalid="ignore"):
        up = (np.fmin(B.o, B.c) > eh) & (rs > Q["rsi_hi"]) & (B.c > vw); dn = (np.fmax(B.o, B.c) < el) & (rs < 100 - Q["rsi_hi"]) & (B.c < vw)
    out = []
    for s, j, m in scan(D, tf, up, dn, "09:15", "15:00"):
        stop = B.l[j] if s > 0 else B.h[j]; c = B.c[j]
        out.append(I(D, s, m, stop, rr=Q["r1"], itgt2=c + s * Q["r2"] * abs(c - stop), ibe=Q["r1"]))
    return out


untestable("V180", "Needs NIFTY 100 stock prices (stocks picked on the hourly MACD) and their options.")


@strat("V182-2", "Put scalp in a bearish structure", "buy",
       P=dict(strike="sig", side="put", maxn=1, tx="15:15", look=6, rr_t=2.0, last="12:30", ema_n=50),
       GRID=dict(look=[3, 12], rr_t=[1.5, 3.0], last=["11:00", "14:00"], ema_n=[20, 100]),
       fixed=("strike", "expiry"),
       notes="Only on a gap-down day with NIFTY below its 50 EMA (hourly candles) and below yesterday's low. The put that is ATM when this first holds "
             "(from 9:30) is watched and bought: its 5-minute candle closes above its highest high of the last 6 candles = buy; stop that "
             "candle's low; target 1:2 on the premium. Calls are not taken. Before 12:30. The video books the first target and trails the "
             "rest; that trail has no stated distance, so it is not coded and the whole lot leaves at 1:2; the later cost-to-cost stop "
             "move is not coded either.")
def _(D, Q):
    if not (np.isfinite(D.gap) and D.open < D.PC): return []
    em = D.ind("ema", 60, Q["ema_n"]); B60 = D.bars(60); em0 = D.ind_prev("ema", 60, Q["ema_n"])
    em0 = em0[np.isfinite(em0)]; em0 = float(em0[-1]) if len(em0) else NAN

    def bear(m):
        j = B60.at(m); v = em[j] if j >= 0 else em0
        return np.isfinite(v) and D.Cf[m] < v and D.Cf[m] < D.PL

    for m in range(T("09:30"), T(Q["last"])):
        if not bear(m): continue
        K = D.atm(m); o = D.opt(-1, K, 0)
        if o is None: return []
        ob = opt_bars(o, 5)
        for j in range(Q["look"], ob["n"]):
            e = int(ob["e"][j])
            if e < m or e > T(Q["last"]) or not np.isfinite(ob["c"][j]): continue
            hh = np.nanmax(ob["h"][j - Q["look"]: j])
            if ob["c"][j] > hh and bear(e):
                stop = ob["l"][j]; R = ob["c"][j] - stop
                if R > 0: return [opt_intent(-1, e, K, 0, stop=stop, tgt=ob["c"][j] + Q["rr_t"] * R)]
        return []
    return []


@strat("V184", "Rising ADX plus breakout and big candle (Bank Nifty rule on NIFTY)", "buy",
       P=dict(strike="itm1", maxn=2, pstop=0.20, tf=15, look=8, big=1.5),
       GRID=dict(tf=[5, 10], look=[4, 12], big=[1.2, 2.0]),
       notes="Taught on Bank Nifty, tested on NIFTY. 15 minutes: ADX(14) turns up after falling, the candle closes beyond the high (low) "
             "of the last 8 candles, its body at least 1.5x the average body of the last 10: ATM or one strike in the money; stop 20% of "
             "the premium; held while ADX keeps rising (out on the first candle where ADX falls). The look-backs "
             "run on from the days before, so the morning is traded too.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); ax = D.ind("adx", tf, 14)[0]; out = []
    with np.errstate(invalid="ignore"):
        fall = np.concatenate([[False], ax[1:] < ax[:-1]])
    ex = sig_from(D, tf, fall)
    A = E._bars_all(tf); y = slice(D.ix - 2, D.ix); ok = np.isfinite(A["c"][y]); n0 = int(ok.sum())     # the last two days' candles, then today's
    O, H, L, C = (np.concatenate([A[x][y][ok], getattr(B, x)]) for x in "ohlc"); AX = np.concatenate([E.series("adx", tf, 14)[0][y][ok], ax])
    for j in range(B.n):
        k = n0 + j
        if not np.isfinite(B.c[j]) or not np.isfinite(AX[k - 2]) or B.e[j] > 355: continue
        if not (AX[k] > AX[k - 1] and AX[k - 1] < AX[k - 2]): continue
        avgb = np.nanmean(np.abs(C[k - 10: k] - O[k - 10: k]))
        if body(B, j) < Q["big"] * avgb: continue
        hh, ll = np.nanmax(H[k - Q["look"]: k]), np.nanmin(L[k - Q["look"]: k])
        if B.c[j] > hh and green(B, j): out.append({"s": 1, "m": int(B.e[j]), "sig": ex})
        elif B.c[j] < ll and red(B, j): out.append({"s": -1, "m": int(B.e[j]), "sig": ex})
    return out


@strat("V187", "9/20 EMA retest pullback, small stop, 1:2", "buy",
       P=dict(strike="itm2", maxn=2, look=6, max_sl=20.0, rr_t=2.0, big1=100.0),
       GRID=dict(look=[4, 10], max_sl=[12.0, 30.0], rr_t=[1.5, 3.0], big1=[70.0, 150.0]),
       notes="5 minutes, EMA 9 above EMA 20: a close above the highest high of the last 6 candles (the breakout); then a candle whose low "
             "comes back to the EMAs (the retest); then a green candle closing above the previous candle's high = call. Stop 1 point under "
             "the retest low; skip if that is more than 20 points; target 1:2. Delta 0.66-0.8 = 2 strikes in the money. Mirror for puts. The 15-minute and hourly "
             "trend must agree at the signal (EMA 9 against EMA 20 on the last complete candle, yesterday's before today's first). No trade "
             "on a day whose first 5-minute candle is 100 points or more high to low; the big gap named with it has no size and is not tested.")
def _(D, Q):
    c0 = candle(D, "09:15", 5)
    if c0 is not None and c0["h"] - c0["l"] >= Q["big1"]: return []
    B = D.bars(5); a = D.ind("ema", 5, 9); b = D.ind("ema", 5, 20); out = []; st = {1: 0, -1: 0}; rt = {1: None, -1: None}
    X = [(D.bars(tf), D.ind("ema", tf, 9) - D.ind("ema", tf, 20), last_ok(D.ind_prev("ema", tf, 9) - D.ind_prev("ema", tf, 20))) for tf in (15, 60)]

    def htf(s, m):
        return all(s * (x[Bt.at(m)] if Bt.at(m) >= 0 else p) > 0 for Bt, x, p in X)

    for j in range(Q["look"], B.n):
        if not np.isfinite(B.c[j]) or not np.isfinite(b[j]) or B.e[j] > 355: continue
        for s in (1, -1):
            trend = (a[j] > b[j]) if s > 0 else (a[j] < b[j])
            if not trend: st[s] = 0; rt[s] = None; continue
            prev = slice(j - Q["look"], j)
            if st[s] == 0 and ((s > 0 and B.c[j] > np.nanmax(B.h[prev])) or (s < 0 and B.c[j] < np.nanmin(B.l[prev]))): st[s] = 1; continue
            if st[s] == 1 and ((s > 0 and B.l[j] <= a[j]) or (s < 0 and B.h[j] >= a[j])): st[s] = 2; rt[s] = B.l[j] if s > 0 else B.h[j]; continue
            if st[s] == 2:
                rt[s] = min(rt[s], B.l[j]) if s > 0 else max(rt[s], B.h[j])
                if (s > 0 and green(B, j) and B.c[j] > B.h[j - 1]) or (s < 0 and red(B, j) and B.c[j] < B.l[j - 1]):
                    stop = rt[s] - 1 if s > 0 else rt[s] + 1
                    if abs(B.c[j] - stop) <= Q["max_sl"] and htf(s, int(B.e[j])): out.append(I(D, s, int(B.e[j]), stop, rr=Q["rr_t"]))
                    st[s] = 0; rt[s] = None
    return sorted(out, key=lambda x: x["m"])


@strat("V192", "3-minute EMA 10/30 crossover, ITM option, 20-point stop", "buy",
       P=dict(strike="itm4", maxn=6, tx="15:15", f=10, sl=30, tf=3, stop_pts=20.0),
       GRID=dict(f=[5, 20], sl=[20, 50], tf=[5, 15], stop_pts=[10.0, 30.0]),
       notes="EMA 10 crosses above EMA 30 on 3 minutes = buy a call 200 points in the money (put on the cross down); stop 20 points on the "
             "option; no target; at most 6 trades a day; the opposite cross ends the trade (and starts the next); square off 3:15. "
             "Yesterday's last EMA values are the starting side, so a cross on the first candle of the day counts.")
def _(D, Q):
    tf = Q["tf"]; a = D.ind("ema", tf, Q["f"]); b = D.ind("ema", tf, Q["sl"])
    with np.errstate(invalid="ignore"):
        up = a > b; dn = a < b
    exu = sig_from(D, tf, dn); exd = sig_from(D, tf, up)
    p = last_ok(D.ind_prev("ema", tf, Q["f"]) - D.ind_prev("ema", tf, Q["sl"])); pu, pd = not p <= 0, not p >= 0; B = D.bars(tf); out = []
    for j in range(B.n):
        if not np.isfinite(B.c[j]): continue
        u, d, e = bool(up[j]), bool(dn[j]), int(B.e[j])
        if e <= T("15:10") and (u and not pu or d and not pd): out.append({"s": 1 if u else -1, "m": e, "pstop_pts": Q["stop_pts"], "sig": exu if u else exd})
        pu, pd = u, d
    return out


@strat("V196", "2:30 PM Rs 100 premium option, 19% momentum entry (Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=7, tx="15:25", days="exp_only", at="14:30", prem=30.0, rise=0.19, sl=0.10),
       GRID=dict(at=["14:00", "15:00"], prem=[20.0, 50.0, 100.0], rise=[0.10, 0.30], sl=[0.05, 0.20]),
       fixed=("strike", "expiry"),
       notes="Taught on Sensex, tested on NIFTY: the Rs 100 premium is scaled by NIFTY / Sensex (about 0.3) to Rs 30, which keeps the "
             "option near the money. At 2:30 pm the call and put nearest Rs 30 (at least Rs 30); buy at the next trade after a 1-minute "
             "close at or above 19% over its 2:30 price; stop 10% below, trailed 1% for each 1% gained (a 10% trailing stop); re-entry on each new close across the "
             "level, up to six re-entries after the first trade (7 trades a day in all); out at 3:25 pm. Expiry day only (the trader's final choice).")
def _(D, Q):
    m0 = T(Q["at"]) - 1; out = []
    for s in (1, -1):
        K = D.by_premium(s, m0, Q["prem"], 0, lo=Q["prem"])
        if K is None: continue
        o = D.opt(s, K, 0); lv = o["cf"][m0] * (1 + Q["rise"]); below = o["cf"][m0] < lv
        for m in range(m0 + 1, T("15:20")):
            c = o["cf"][m]
            if not np.isfinite(c): continue
            if below and c >= lv: out.append(opt_intent(s, m, K, 0, pstop_x=Q["sl"], trail_x=(0.0, Q["sl"]))); below = False
            elif c < lv: below = True
    return sorted(out, key=lambda x: x["m"])


@strat("V198", "3 PM MACD histogram with ADX above 25, 2-minute scalp", "buy",
       P=dict(strike="itm2", maxn=2, tx="15:25", t_from="14:45", adx_min=25, tp=16.0, cut=6.0),
       GRID=dict(t_from=["14:30", "15:00"], adx_min=[20, 30], tp=[10.0, 25.0], cut=[3.0, 10.0]),
       notes="NIFTY 2-minute candles from 2:45 pm: the MACD histogram turns negative with ADX(14) over 25 and rising = an in-the-money put when "
             "that candle's low trades; turns positive = call. Take +16 premium points (15-17). No stop is stated; the video leaves at "
             "cost when the profit does not come, and its example of that lost about 6 points: tested as a stop 6 points below the "
             "entry. Otherwise out at 3:25 pm.")
def _(D, Q):
    B = D.bars(2); _m, _g, hs = D.ind("macd", 2, 12, 26, 9); ax = D.ind("adx", 2, 14)[0]; out = []
    for j in range(1, B.n):
        e = int(B.e[j])
        if e < T(Q["t_from"]) or e > T("15:20") or not np.isfinite(hs[j - 1]) or not np.isfinite(B.c[j]): continue
        if not (ax[j] > Q["adx_min"] and ax[j] > ax[j - 1]): continue
        for s in (1, -1):
            if s * hs[j] > 0 and s * hs[j - 1] <= 0:
                trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, e + 4)
                if m is not None: out.append(I(D, s, m, None, ptgt_pts=Q["tp"], pstop_pts=Q["cut"], ref=trig))
    return sorted(out, key=lambda x: x["m"])


@strat("V199", "Aroon oscillator middle-line cross, break of the cross candle", "buy",
       P=dict(maxn=2, n=14, rr_t=1.0, last="12:30"),
       GRID=dict(n=[9, 25], rr_t=[2.0, 3.0], last=["11:00", "14:00"]),
       notes="Aroon oscillator (14, settings not stated) crosses zero on a 5-minute candle of the same colour (green up / red down); "
             "entry when the next candle trades beyond it; stop the marked candle's other end; target 1:1. 9:15-12:30, no entry later; a "
             "second trade only after the first was stopped out (the day ends at a target or a winning trade).")
def _(D, Q):
    B = D.bars(5); _u, _d, osc = D.ind("aroon", 5, Q["n"]); out = []
    for j in range(1, B.n - 1):
        e = int(B.e[j])
        if e > T(Q["last"]) or not np.isfinite(osc[j - 1]) or not np.isfinite(B.c[j]): continue
        for s in (1, -1):
            if s * osc[j] > 0 and s * osc[j - 1] <= 0 and (green(B, j) if s > 0 else red(B, j)):
                trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, min(e + 5, T(Q["last"]) - 1))
                if m is not None: out.append(I(D, s, m, B.l[j] if s > 0 else B.h[j], rr=Q["rr_t"], ref=trig, end_on_tgt=True, max_wins=1))
    return sorted(out, key=lambda x: x["m"])


untestable("V202", "Trades only on big-event days (no event calendar in the data) with PCR from their software.")
untestable("V203", "Needs the NSE top-gainer stock list and stock options.")
untestable("V204", "Needs a total-OI (TOI) software chart and a 3% Renko chart of the option with triple averages; too many settings are unstated to rebuild.")
untestable("V205", "Needs a stock from the NSE top gainers / losers and its options (NIFTY and Bank Nifty only set the lean).")
untestable("V211", "Needs stock prices and stock OI change at 9:25 (F&O stocks up or down 2%).")
untestable("V212", "Needs a sector heatmap and the top-gaining stock of the top sector.")
untestable("V215", "A weekly iron condor held Wednesday to the next expiry with adjustments; short strikes about 500 points out are at the edge of the stored strikes and the position spans days.")


@strat("V216", "Supertrend + Fisher Transform + ADX momentum entry (Dhan)", "buy",
       P=dict(maxn=3, st_n=10, st_k=3.0, fl=9, near=1.0, wait=3),
       GRID=dict(st_n=[7, 14], st_k=[2.0, 4.0], fl=[5, 14], near=[0.5, 2.0], wait=[1, 6]),
       notes="5 minutes. Supertrend(10,3) green with the close above it = calls only (red = puts). The Fisher Transform(9) crossing "
             "up over its trigger below zero (down above zero for puts) arms the side until it crosses back; the signal is the first "
             "candle from then on with Fisher within +-1 of zero, ADX(14) rising and Supertrend on that side: buy when the signal "
             "candle's high trades within 3 candles; stop the previous candle's low; held until Supertrend changes colour.")
def _(D, Q):
    B = D.bars(5); line, dr = D.ind("st", 5, Q["st_n"], Q["st_k"]); f, tg = D.ind("fisher", 5, Q["fl"]); ax = D.ind("adx", 5, 14)[0]; out = []
    exu = sig_from(D, 5, dr < 0); exd = sig_from(D, 5, dr > 0); arm = {1: False, -1: False}
    for j in range(2, B.n):
        e = int(B.e[j])
        if e > 355 or not np.isfinite(f[j - 1]) or not np.isfinite(ax[j - 1]) or not np.isfinite(B.c[j]): continue
        for s in (1, -1):
            if s * (f[j] - tg[j]) > 0 and s * (f[j - 1] - tg[j - 1]) <= 0 and s * f[j] < 0: arm[s] = True
            elif s * (f[j] - tg[j]) < 0: arm[s] = False
            if arm[s] and abs(f[j]) <= Q["near"] and ax[j] > ax[j - 1] and dr[j] == s and s * (B.c[j] - line[j]) > 0:
                arm[s] = False; trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, e + 5 * Q["wait"])
                if m is not None: out.append(I(D, s, m, B.l[j - 1] if s > 0 else B.h[j - 1], ref=trig, sig=exu if s > 0 else exd))
    return sorted(out, key=lambda x: x["m"])


@strat("V219", "Blind premium break: buy the rising leg and sell the other", "hedged",
       P=dict(strike="sig", maxn=2, tx="15:15", prem=160.0, up=12.5, dn=12.5, sl=30.0, tp=30.0),
       GRID=dict(prem=[110.0, 210.0], up=[8.0, 18.0], dn=[8.0, 18.0], sl=[15.0, 20.0, 25.0], tp=[20.0, 45.0]),
       fixed=("strike", "expiry"),
       notes="At 9:29 the call and the put of this week's expiry priced Rs 150-170 (nearest Rs 160). After 9:30, whichever first trades "
             "12.5 points above its 9:29 price is bought; the other is sold once it trades 12.5 points below its own 9:29 price (the "
             "video's 170 -> 180-185 and 150 -> 135-140). Each leg has its own 30-point stop and 30-point (1:1) target; out at 3:15 "
             "(no exit time is given). The trail after 1:1 is not coded. 1 lot each.")
def _(D, Q):
    m = T("09:30") - 1; legs = {}
    for s in (1, -1):
        K = D.by_premium(s, m, Q["prem"], 0, Q["prem"] - 10, Q["prem"] + 10)
        if K is None: return []
        legs[s] = (K, float(D.opt(s, K, 0)["cf"][m]))
    first = None
    for q in range(m + 1, T("14:30")):
        for s in (1, -1):
            o = D.opt(s, legs[s][0], 0)
            if np.isfinite(o["h"][q]) and o["h"][q] >= legs[s][1] + Q["up"]: first = (s, q); break
        if first: break
    if not first: return []
    s, q = first
    out = [legs_intent(q, [(s, legs[s][0], 1)], lstop_pts=[Q["sl"]], ltgt_pts=[Q["tp"]], overlap=True, dir=s)]
    o2 = D.opt(-s, legs[-s][0], 0)
    for r in range(q, T("14:30")):
        if np.isfinite(o2["l"][r]) and o2["l"][r] <= legs[-s][1] - Q["dn"]:
            out.append(legs_intent(r, [(-s, legs[-s][0], -1)], lstop_pts=[Q["sl"]], ltgt_pts=[Q["tp"]], overlap=True, dir=s)); break
    return out


untestable("V220", "The entry zone is a judgement overlap of an RSI-move candle, a 0.5/0.7 Fibonacci level and a round number; no rule fixes it.")


@strat("V221-1", "Daily bias: previous-day high break with RSI 60 / 40 (futures rule, options bought)", "buy",
       P=dict(maxn=2, rsi_hi=60, rsi_hold=40, rr_t=2.0, d_rsi=50),
       GRID=dict(rsi_hi=[55, 65], rsi_hold=[30, 50], rr_t=[1.5, 3.0], d_rsi=[40, 60]),
       notes="Daily RSI(14) over 50 (yesterday's close). 15 minutes: a close above yesterday's high with RSI(14) over 60 = the first "
             "trade, stop under that candle's low (the small stop shown on screen), target 2:1. After that, a pullback whose RSI stays "
             "above 40 and a candle breaking the pullback's high = the second; a pullback candle with RSI under 40 ends the setup for "
             "the day. Shorts mirror below yesterday's low with daily RSI under 50. "
             "Futures in the video; options bought here.")
def _(D, Q):
    dr = daily_ind(D, "rsi", 14); B = D.bars(15); rs = D.ind("rsi", 15, 14); out = []
    for s in (1, -1):
        if not np.isfinite(dr) or s * (dr - Q["d_rsi"]) <= 0: continue
        lv = D.PH if s > 0 else D.PL; state = 0; pb = None
        for j in range(B.n):
            if not np.isfinite(B.c[j]) or B.e[j] > 355: continue
            if state == 0 and s * (B.c[j] - lv) > 0 and s * (rs[j] - (Q["rsi_hi"] if s > 0 else 100 - Q["rsi_hi"])) > 0:
                out.append(I(D, s, int(B.e[j]), B.l[j] if s > 0 else B.h[j], rr=Q["rr_t"])); state = 1; continue
            if state == 1:
                if (s > 0 and red(B, j)) or (s < 0 and green(B, j)):
                    if s * (rs[j] - (Q["rsi_hold"] if s > 0 else 100 - Q["rsi_hold"])) > 0: pb = j if pb is None else pb
                    else: break
                elif pb is not None:
                    top = np.nanmax(B.h[pb:j]) if s > 0 else np.nanmin(B.l[pb:j])
                    if s * (B.c[j] - top) > 0:
                        stop = np.nanmin(B.l[pb:j + 1]) if s > 0 else np.nanmax(B.h[pb:j + 1])
                        out.append(I(D, s, int(B.e[j]), stop, rr=Q["rr_t"])); break
    return sorted(out, key=lambda x: x["m"])


untestable("V224", "A spread bought 250 / sold 650 points out on 2-hour candles, held for days on an expiry 6-7 days away; beyond the stored strikes and days.")


@strat("V227-2", "Red bar after the first candle, 1:1 (Dr. Devendra)", "buy",
       P=dict(side="put", maxn=1, rr_t=1.0, last="10:30"),
       GRID=dict(rr_t=[1.5, 2.0, 3.0], last=["10:00", "11:30"]),
       notes="The first 5-minute candle is red and its middle is the point of balance. The next red 5-minute candle closing below that "
             "point (the follow-up selling) = short at its close (the scalp entry); stop its high; target 1:1. Morning only (to 10:30). "
             "A green first candle and a green follow-up bar give the call, in versions only.")
def _(D, Q):
    c0 = candle(D, "09:15", 5)
    if c0 is None: return []
    s = -1 if c0["c"] < c0["o"] else (1 if c0["c"] > c0["o"] else 0)
    if not s: return []
    pob = (c0["h"] + c0["l"]) / 2; B = D.bars(5)
    for j in range(1, B.n):
        e = int(B.e[j])
        if e > T(Q["last"]) or not np.isfinite(B.c[j]): continue
        if s < 0 and red(B, j) and B.c[j] < pob: return [I(D, -1, e, B.h[j], rr=Q["rr_t"])]
        if s > 0 and green(B, j) and B.c[j] > pob: return [I(D, 1, e, B.l[j], rr=Q["rr_t"])]
    return []


@strat("V229", "EMA 9/21 and VWAP pullback entry on 5 minutes", "buy",
       P=dict(strike="atm", maxn=3, rr_t=2.0, look=4, body_min=0.5),
       GRID=dict(rr_t=[1.5, 3.0], look=[2, 6], body_min=[0.3, 0.7]),
       notes="5 minutes: above VWAP (day average), EMA 9 over EMA 21 and both rising; a candle's low touches EMA 9 (the pullback, in "
             "the same EMA trend); then a candle closing above the previous high with a body at least half its range; buy at the next "
             "trade after that candle closes; stop one tick under "
             "the pullback swing low; target 1:2. Mirror for puts.")
def _(D, Q):
    B = D.bars(5); a = D.ind("ema", 5, 9); b = D.ind("ema", 5, 21); vw = vwap_bars(D, 5); out = []; pb = {1: False, -1: False}
    for j in range(2, B.n):
        e = int(B.e[j])
        if not np.isfinite(B.c[j]) or not np.isfinite(b[j - 1]) or e > 355: continue
        upt = B.c[j] > vw[j] and a[j] > b[j] and a[j] > a[j - 1] and b[j] > b[j - 1]
        dnt = B.c[j] < vw[j] and a[j] < b[j] and a[j] < a[j - 1] and b[j] < b[j - 1]
        if not a[j] > b[j]: pb[1] = False
        if not a[j] < b[j]: pb[-1] = False
        if upt and B.l[j] <= a[j]: pb[1] = True
        if dnt and B.h[j] >= a[j]: pb[-1] = True
        strong = rng(B, j) > 0 and body(B, j) >= Q["body_min"] * rng(B, j)
        for s, tr in ((1, upt), (-1, dnt)):
            if not (pb[s] and tr and strong and ((s > 0 and green(B, j) and B.c[j] > B.h[j - 1]) or (s < 0 and red(B, j) and B.c[j] < B.l[j - 1]))): continue
            stop = swing_low(B, j, Q["look"]) - 0.05 if s > 0 else swing_high(B, j, Q["look"]) + 0.05
            out.append(I(D, s, e, stop, rr=Q["rr_t"])); pb[s] = False
    return sorted(out, key=lambda x: x["m"])


@strat("V231", "Next-candle breakout entry, stop beyond the candle, 1:2", "buy",
       P=dict(maxn=3, tf=1, n=50, buf=2.0, rr_t=2.0),
       GRID=dict(tf=[5, 15], n=[20, 100], buf=[0.0, 5.0], rr_t=[1.5, 3.0]),
       notes="The moving-average version (resistance lines are drawn by hand): a candle closes across the 50-period MA (1-minute, as shown); "
             "buy only if the next candle trades above its high; stop 2 points under the breakout candle's low; target 2x the stop, "
             "or out on a close back across the MA if that comes first. Shorts mirror it.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); ma = D.ind("sma", tf, Q["n"]); out = []
    with np.errstate(invalid="ignore"):
        ex = {1: sig_from(D, tf, B.c < ma), -1: sig_from(D, tf, B.c > ma)}
    for j in range(1, B.n - 1):
        e = int(B.e[j])
        if e > 355 or not np.isfinite(ma[j - 1]) or not np.isfinite(B.c[j]): continue
        for s in (1, -1):
            if s * (B.c[j] - ma[j]) > 0 and s * (B.c[j - 1] - ma[j - 1]) <= 0:
                trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, e + tf)
                if m is not None: out.append(I(D, s, m, (B.l[j] - Q["buf"]) if s > 0 else (B.h[j] + Q["buf"]), rr=Q["rr_t"], ref=trig, sig=ex[s]))
    return sorted(out, key=lambda x: x["m"])


@strat("V233", "Trend-side option buy near the EMA (Trade Square)", "buy",
       P=dict(strike="sig", maxn=2, tx="15:10", n=20, above=30, sl=20.0, tp=40.0),
       GRID=dict(n=[9, 50], above=[15, 45], sl=[10.0, 30.0], tp=[25.0, 60.0]),
       fixed=("strike", "expiry"),
       notes="On the 5-minute chart of the slightly in-the-money call (put) of the open (one strike), warmed up with yesterday's candles: "
             "after 30 candles in a row closing above its 20 EMA, the first candle whose low comes back to the EMA = buy at the next "
             "trade; stop 20 points, target 40; out before 3:15. NIFTY must be on the trade's side of its own 20 EMA on the last 5-minute "
             "candle before the touch and on the last complete hourly candle. Consolidation, the support line and the later trail to 10 "
             "points under the recent low are not coded.")
def _(D, Q):
    out = []; X = []
    for tf in (5, 60):
        x = D.bars(tf).c - D.ind("ema", tf, Q["n"]); X.append((x, last_ok(E._bars_all(tf)["c"][D.ix - 1] - D.ind_prev("ema", tf, Q["n"]))))
    (x5, p5), (x60, p60) = X; B60 = D.bars(60)

    def side(s, j, m):                                      # j: the 5-minute candle of the touch, m its last minute
        u = B60.at(m); return s * (x5[j - 1] if j > 0 else p5) > 0 and s * (x60[u] if u >= 0 else p60) > 0

    for s in (1, -1):
        K = D.atm(0) - s * 50; h = opt_hist_bars(D, s, K, 0, 5, ndays=2)
        if h is None: continue
        c, hh, ll, oo, n = h; off = len(c) - n; em = E.ema(c, Q["n"]); run = 0; ob_e = np.minimum(np.arange(n) * 5 + 4, 374)
        for i in range(len(c)):
            if not np.isfinite(c[i]) or not np.isfinite(em[i]): continue
            j = i - off
            if j >= 0 and run >= Q["above"] and ll[i] <= em[i] and ob_e[j] < 350 and side(s, j, int(ob_e[j])):
                e = int(ob_e[j]); out.append(opt_intent(s, e, K, 0, stop=c[i] - Q["sl"], tgt=c[i] + Q["tp"])); break
            run = run + 1 if c[i] > em[i] else 0
    return sorted(out, key=lambda x: x["m"])
