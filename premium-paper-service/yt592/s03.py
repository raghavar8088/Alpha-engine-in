"""Rows 95-144 of the testable list (V236-1 .. V317)."""
import math
import numpy as np
from yt592 import eng as E
from yt592.kit import (strat, untestable, T, I, hl, candle, green, red, body, rng, first_break, scan, sig_from, swing_low, swing_high,
                 vwap_bars, vwap_arr, opt_bars, opt_vwap, buy_stop_intent, opt_intent, legs_intent, touch_after, range_rank,
                 opt_hist_bars, ha_bars, daily_ind, oi_sum, first_oi, by_delta, opt_delta, vol_profile, NAN)


def _engulf(B, j):
    """(bullish, bearish) engulfing at candle j"""
    eu = green(B, j) and red(B, j - 1) and B.c[j] >= B.o[j - 1] and B.o[j] <= B.c[j - 1]
    ed = red(B, j) and green(B, j - 1) and B.c[j] <= B.o[j - 1] and B.o[j] >= B.c[j - 1]
    return eu, ed


def _star(B, j):
    """(morning star, evening star) ending at candle j"""
    small = body(B, j - 1) < 0.3 * max(rng(B, j - 1), 1e-9)
    mu = red(B, j - 2) and small and green(B, j) and B.c[j] > (B.o[j - 2] + B.c[j - 2]) / 2
    md = green(B, j - 2) and small and red(B, j) and B.c[j] < (B.o[j - 2] + B.c[j - 2]) / 2
    return mu, md


def _pin(B, j, wick=2.0):
    """(hammer, shooting star) at candle j: the long wick at least `wick` x the body, the other wick at most one body"""
    bd = max(body(B, j), 0.05); top, bot = max(B.o[j], B.c[j]), min(B.o[j], B.c[j])
    return (bot - B.l[j]) >= wick * bd and (B.h[j] - top) <= bd, (B.h[j] - top) >= wick * bd and (bot - B.l[j]) <= bd


def _swing(seg, i, k, high):
    """is candle i-k a swing (high=True: a high above the k candles each side), judged at candle i -> bool"""
    j = i - k
    if j - k < 0 or not np.isfinite(seg[j]): return False
    win = np.r_[seg[j - k: j], seg[j + 1: i + 1]]
    if not np.isfinite(win).all(): return False
    return seg[j] > win.max() if high else seg[j] < win.min()


@strat("V236-1", "Yesterday's close picks the side, then yesterday's high / low break (Bank Nifty rule on NIFTY)", "buy",
       P=dict(maxn=1, last="09:35", tp=40.0, look=15),
       GRID=dict(last=["09:25", "09:45", "10:15"], tp=[25.0, 60.0], look=[5, 30]),
       notes="Taught on Bank Nifty (first target 80-100 points); NIFTY here with 40 points. Open above yesterday's close = calls only: buy "
             "when NIFTY trades above yesterday's high; stop the lowest low of the last 15 minutes (the small swing low); target 40 "
             "points. Open below = puts only, on a break of yesterday's low. Only the first move: the break must come by 9:35 (the "
             "first 10-20 minutes). A day that opens beyond yesterday's high (low) buys the call (put) at 9:19 if NIFTY is still beyond it; "
             "stop the low (high) since the open. The one-tenth size against the daily trend is left out.")
def _(D, Q):
    if not np.isfinite(D.open) or D.open == D.PC: return []
    s = 1 if D.open > D.PC else -1; lv = D.PH if s > 0 else D.PL
    if s * (D.open - lv) >= 0:                                     # opened beyond the level: the first 4 minutes must hold it
        m = T("09:19") - 1
        if not s * (D.Cf[m] - lv) > 0: return []
        stop = np.nanmin(D.L[: m + 1]) if s > 0 else np.nanmax(D.H[: m + 1])
        return [I(D, s, m, stop, pts=Q["tp"])] if s * (D.Cf[m] - stop) > 0 else []
    m = touch_after(D, lv, s, -1, T(Q["last"]) - 1)
    if m is None: return []
    a = max(0, m - Q["look"] + 1); stop = np.nanmin(D.L[a: m + 1]) if s > 0 else np.nanmax(D.H[a: m + 1])
    return [I(D, s, m, stop, pts=Q["tp"], ref=lv)]


@strat("V237", "Twin candle reversal at the day's high or low on expiry day", "buy",
       P=dict(maxn=1, days="exp_only", tf=15, move=0.4, wait=2),
       GRID=dict(tf=[30], move=[0.25, 0.6], wait=[1, 4]),
       notes="Expiry day only. 15-minute candles: a green candle then a red one, the pair holding the day's high so far, after NIFTY has "
             "risen at least 0.4% from the open (the strong trend) = buy the put when NIFTY trades below the pair's low within 2 candles; "
             "stop above the pair's high; no target (out at 15:15). A red-then-green pair at the day's low after a 0.4% fall = the call. "
             "The sideways spell is not coded.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf)
    for j in range(1, B.n):
        e = int(B.e[j])
        if e > 345 or not (np.isfinite(B.c[j]) and np.isfinite(B.c[j - 1])): continue
        hi2, lo2 = max(B.h[j], B.h[j - 1]), min(B.l[j], B.l[j - 1]); dh, dl = hl(D, 0, e + 1)
        if green(B, j - 1) and red(B, j) and hi2 >= dh and (dh / D.open - 1) * 100 >= Q["move"]:
            m = touch_after(D, lo2, -1, e, e + tf * Q["wait"])
            if m is not None: return [I(D, -1, m, hi2, ref=lo2)]
        if red(B, j - 1) and green(B, j) and lo2 <= dl and (1 - dl / D.open) * 100 >= Q["move"]:
            m = touch_after(D, hi2, 1, e, e + tf * Q["wait"])
            if m is not None: return [I(D, 1, m, lo2, ref=hi2)]
    return []


untestable("V240", "Built on the 'Structure Adaptive Trend' line, a custom TradingView indicator whose formula is not given.")
untestable("V241", "A strangle held from the first day of the weekly series to the day before expiry, with next week's wings; multi-day.")
untestable("V242", "Needs advance/decline, bank and oil-and-gas sector moves and the premium-% chart; breadth and sector data are not in the data.")
untestable("V246", "Positions carried across days until the opposite 2-hour SMA close, rolled before expiry; multi-day.")


@strat("V248", "44FR Fibonacci buy after an 80-point fall", "buy",
       P=dict(side="call", maxn=2, fall=80.0, entry=0.44, stopf=0.22, tg1=0.77, tg2=1.0),
       GRID=dict(fall=[50.0, 120.0], entry=[0.382, 0.5], stopf=[0.0, 0.3], tg1=[0.618, 1.0], tg2=[1.22]),
       notes="5 minutes: once NIFTY has fallen at least 80 points from the day's high (the high, then the lowest low after it), the "
             "custom Fibonacci levels on that fall are 0.22, 0.44, 0.77, 1 and 1.22 of it above the low. A close above the 0.44 level = "
             "buy the call; stop the 0.22 level; half at 0.77, half at 1 (back to the high). Buy side only; a new high starts a new fall.")
def _(D, Q):
    B = D.bars(5); out = []; hi = -np.inf; lo = np.inf
    for j in range(B.n):
        e = int(B.e[j])
        if not np.isfinite(B.c[j]): continue
        if B.h[j] >= hi: hi, lo = B.h[j], B.l[j]; continue
        lo = min(lo, B.l[j]); R = hi - lo
        if R < Q["fall"] or e > 360 or j == 0 or not np.isfinite(B.c[j - 1]): continue
        lv = lo + Q["entry"] * R
        if B.c[j] > lv >= B.c[j - 1]:
            out.append(I(D, 1, e, lo + Q["stopf"] * R, tgt=lo + Q["tg1"] * R, itgt2=lo + Q["tg2"] * R))
            hi, lo = B.h[j], B.l[j]
    return out


untestable("V252", "Hourly triple-Supertrend trades in stock options held until the fast Supertrend flips, often for days; multi-day.")


@strat("V255", "Rs 100 premium +10% momentum, 8% stop trailed point for point (Bank Nifty rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=4, tx="15:10", at="09:30", prem=100.0, rise=0.10, sl=0.08, reent=1),
       GRID=dict(at=["09:20", "10:00"], prem=[60.0, 150.0], rise=[0.05, 0.20], sl=[0.05, 0.12], reent=[0, 2]),
       fixed=("strike", "expiry"),
       notes="Taught on Bank Nifty weekly options; NIFTY's here. At 9:30 the call and the put nearest Rs 100; each is bought when a "
             "1-minute close is 10% above its 9:30 price (both may be held); stop 8% below, trailed 1 point for each point gained (a fixed "
             "distance of 8% of the level); no target; out at 3:10 pm. One re-entry per side on a fresh close above the level after its "
             "stop (the signal follows the same stop to know when the first trade ended).")
def _(D, Q):
    m0 = T(Q["at"]) - 1; out = []
    for s in (1, -1):
        K = D.by_premium(s, m0, Q["prem"], 0)
        if K is None: continue
        o = D.opt(s, K, 0); p0 = o["cf"][m0]
        if not np.isfinite(p0): continue
        lv = p0 * (1 + Q["rise"]); dist = Q["sl"] * lv; below = o["cf"][m0] < lv; n = 0; held = None
        for m in range(m0 + 1, T("15:05")):
            if held is not None:                                   # follow the trade's trailing stop
                h, l = o["h"][m], o["l"][m]
                if np.isfinite(l) and l <= held: held = None; below = False
                elif np.isfinite(h): held = max(held, h - dist)
                continue
            c = o["c"][m]
            if not np.isfinite(c): continue
            if below and c >= lv:
                out.append(opt_intent(s, m, K, 0, pstop_x=Q["sl"], trail_pts=(0.0, dist), overlap=True)); n += 1; below = False
                held = c - dist
                if n > Q["reent"]: break
            elif c < lv: below = True
    return sorted(out, key=lambda x: x["m"])


@strat("V256", "VWAP-filtered 9/21 EMA crossover with a confirming candle", "buy",
       P=dict(maxn=3, rr_t=2.0, buf=2.0),
       GRID=dict(rr_t=[1.0, 1.5, 3.0], buf=[0.0, 5.0]),
       notes="5 minutes: EMA 9 crosses above EMA 21 with the close above the day average (VWAP stand-in); the next candle confirms by "
             "closing green above the cross candle's close = buy the call at that close; stop 2 points under the confirming candle's low; "
             "target 1:2. Mirror for puts. The bought option's own chart must agree: at the confirming candle the 5-minute EMA 9 of this "
             "week's ATM call (put) is above its EMA 21 (warmed up with the contract's previous day) and its close is above its own VWAP. "
             "That is a stand-in for 'the option chart shows the same setup' (a fresh cross on the option is not asked), and versions "
             "with another strike or expiry still check this week's ATM contract. The optional trailing stop is left out.")
def _(D, Q):
    B = D.bars(5); a, b = D.ind("ema", 5, 9), D.ind("ema", 5, 21); vw = vwap_bars(D, 5); out = []
    for j in range(1, B.n - 1):
        k = j + 1; e = int(B.e[k])
        if e > 355 or not (np.isfinite(a[j - 1]) and np.isfinite(b[j - 1]) and np.isfinite(B.c[j]) and np.isfinite(B.c[k])): continue
        for s in (1, -1):
            if s * (a[j] - b[j]) > 0 and s * (a[j - 1] - b[j - 1]) <= 0 and s * (B.c[j] - vw[j]) > 0:
                if (s > 0 and green(B, k) and B.c[k] > B.c[j]) or (s < 0 and red(B, k) and B.c[k] < B.c[j]):
                    Ko = D.atm(e); h = opt_hist_bars(D, s, Ko, 0, 5)
                    if h is None: continue
                    oc = h[0]; i = len(oc) - h[4] + k; o9, o21 = E.ema(oc, 9), E.ema(oc, 21)
                    if not (o9[i] > o21[i] and oc[i] > opt_vwap(D.opt(s, Ko, 0))[e]): continue      # the option's own chart must be bullish too
                    out.append(I(D, s, e, B.l[k] - Q["buf"] if s > 0 else B.h[k] + Q["buf"], rr=Q["rr_t"]))
    return out


@strat("V257", "Pivot support on the option's own chart (Star Setup)", "buy",
       P=dict(strike="sig", maxn=1, tx="15:15", tf=5, rr_t=2.0, near=0.02),
       GRID=dict(tf=[1, 15], rr_t=[1.0, 3.0], near=[0.01, 0.05]),
       fixed=("strike", "expiry"),
       notes="The call and the put of the strike nearest NIFTY's open (this week's expiry), each with classic pivots from its own "
             "previous-day high, low and close (only P is used for the entry). The day's first 5-minute candle must stay clear above "
             "P (its low more than 2% above); if it opens on or touches P the line is dropped for the day. An option that then comes back to "
             "P (a 5-minute low within 2% of it) and closes green above it is bought: support on the call = the call; support on the put "
             "(resistance on the call) = the put. A close below P first = the line failed, no trade on it. Stop 1 under the lower of P and that candle's low; target 1:2. First trade of the day only.")
def _(D, Q):
    K = D.atm(0); tf = Q["tf"]; best = []
    for s in (1, -1):
        pv = D.opt_prev(s, K, 0); o = D.opt(s, K, 0)
        if pv is None or o is None or not np.isfinite(pv["c"]).any(): continue
        H, L, C = np.nanmax(pv["h"]), np.nanmin(pv["l"]), float(pv["cf"][-1]); P_ = (H + L + C) / 3
        ob = opt_bars(o, tf); f = np.flatnonzero(np.isfinite(ob["c"]))
        if not len(f) or not ob["l"][f[0]] > P_ * (1 + Q["near"]): continue      # the first candle opened on / touched P
        for j in range(f[0] + 1, ob["n"]):
            e = int(ob["e"][j])
            if e > 350 or not np.isfinite(ob["c"][j]): continue
            if ob["l"][j] <= P_ * (1 + Q["near"]) and ob["c"][j] > P_ and ob["c"][j] > ob["o"][j]:
                stop = min(P_, ob["l"][j]) - 1; c = ob["c"][j]
                best.append(opt_intent(s, e, K, 0, stop=stop, tgt=c + Q["rr_t"] * (c - stop))); break
            if ob["c"][j] < P_: break                              # closed through P: the line failed
    return sorted(best, key=lambda x: x["m"])[:1]


@strat("V259-1", "Same-day bull put spread after an up day (SPX rule on NIFTY)", "hedged",
       P=dict(maxn=1, days="exp_only", tx="15:29", at="10:00", up=0.5, width=2),
       GRID=dict(at=["09:30", "11:00"], up=[0.3, 1.0], width=[1, 4]),
       notes="Taught on S&P 500 (SPX) same-day options; NIFTY's expiry day stands in. After an up day of at least 0.5% (yesterday's close "
             "vs the day before), at 10:00 sell the first put strike under NIFTY and buy the put 2 strikes (100 points) lower (the video's "
             "15 SPX points is about 0.33%). Held to the close (the 3:29 pm price); no stop.")
def _(D, Q):
    c2 = D.daily(2)[3]
    if not (np.isfinite(c2) and (D.PC / c2 - 1) * 100 >= Q["up"]): return []
    m = T(Q["at"]) - 1; S = D.Cf[m]
    if not np.isfinite(S): return []
    K = int(math.floor(S / 50) * 50)
    if K >= S: K -= 50
    return [legs_intent(m, [(-1, K, -1), (-1, K - 50 * Q["width"], 1)], dir=1)]


@strat("V259-2", "Same-day iron condor on a quiet morning (SPX rule on NIFTY)", "hedged",
       P=dict(maxn=1, days="exp_only", tx="15:29", at="10:00", dist=2, wing=1, quiet=0.5),
       GRID=dict(at=["10:30", "11:30"], dist=[1, 3], wing=[2], quiet=[0.3, 1.01]),
       notes="Taught on SPX; NIFTY's expiry day stands in. 'A day expected to stay in a small range' becomes: NIFTY's 9:15-10:00 range is "
             "in the lower half of the same window over the previous 20 days. At 10:00 sell the call 2 strikes above the ATM strike and "
             "the put 2 below (about the video's 15 SPX points), and buy each 1 strike further out (the video's 10 points). Held to the "
             "close (3:29 pm); no stop.")
def _(D, Q):
    rr = range_rank(D, "09:15", Q["at"])
    if not (np.isfinite(rr) and rr < Q["quiet"]): return []
    m = T(Q["at"]) - 1; K = D.atm(m); d, w = 50 * Q["dist"], 50 * Q["wing"]
    return [legs_intent(m, [(1, K + d, -1), (1, K + d + w, 1), (-1, K - d, -1), (-1, K - d - w, 1)])]


@strat("V259-3", "Calendar after a strong morning: sell today's ATM call, buy next week's (SPX rule on NIFTY)", "hedged",
       P=dict(maxn=1, days="exp_only", tx="15:29", at="10:30", rally=0.5),
       GRID=dict(at=["10:00", "11:30"], rally=[0.3, 0.8]),
       fixed=("expiry",),
       notes="Taught on SPX with a next-day expiry; NIFTY's next expiry is a week away, so the bought call is next week's. On expiry day, "
             "once NIFTY is at least 0.5% above its open by 10:30, sell today's ATM call and buy next week's call of the same strike; both "
             "closed at the 3:29 pm price. No stop.")
def _(D, Q):
    m = T(Q["at"]) - 1
    if not (np.isfinite(D.Cf[m]) and (D.Cf[m] / D.open - 1) * 100 >= Q["rally"]): return []
    K = D.atm(m)
    return [legs_intent(m, [(1, K, -1, 0), (1, K, 1, 1)])]


def _steps(D, s, e, c, R):
    """the trail in steps of the risk R: once NIFTY has been k x R (k >= 2) beyond the entry c, True when it is back at (k - 1) x R"""
    sg = np.zeros(375, bool); best = 0.0
    for q in range(e + 1, 375):
        k = int(best / R + 1e-9)
        if k >= 2: sg[q] = bool(s * ((D.L[q] if s > 0 else D.H[q]) - c) <= (k - 1) * R)
        x = s * ((D.H[q] if s > 0 else D.L[q]) - c)
        if x > best: best = float(x)
    return sg


@strat("V261", "Far from the 21 EMA: first opposite candle, break of it, half at 1:1", "buy",
       P=dict(strike="atm", expiry="next_exp", maxn=2, away=1.0, skip=1.0),
       GRID=dict(away=[1.5, 2.0], skip=[0.5, 99.0]),
       notes="5 minutes, from the second candle; this week's option, next week's on an expiry day. NIFTY well above its 21 EMA: the first "
             "red candle whose low is at least 1x its own range above the EMA (the trader aims for 1.5x) is the trigger; buy the "
             "put when a later candle closes below the trigger's low; no trade if that close is more than one trigger range beyond it "
             "('too far away': no figure is taught, ours); stop the trigger's high (hit on a touch). Half off at 1:1 and the rest to cost; "
             "at 1:2 its stop goes to 1:1, at 1:3 to 1:2 and so on, with no fixed end (out at 15:15). Below the EMA it mirrors with the first green "
             "candle. A close back across the EMA cancels the trigger.")
def _(D, Q):
    B = D.bars(5); em = D.ind("ema", 5, 21); out = []; trig = {1: None, -1: None}
    for j in range(1, B.n):
        e = int(B.e[j])
        if not (np.isfinite(B.c[j]) and np.isfinite(em[j])) or e > 355: continue
        for s in (1, -1):                                       # s = the trade; -1 when NIFTY is stretched above the EMA
            t = trig[s]
            if t is not None:
                if s * (B.c[j] - em[j]) > 0: trig[s] = None; continue
                lv = B.l[t] if s < 0 else B.h[t]
                if (s < 0 and B.c[j] < lv) or (s > 0 and B.c[j] > lv):
                    if abs(B.c[j] - lv) > Q["skip"] * rng(B, t): trig[s] = None; continue
                    stop = B.h[t] if s < 0 else B.l[t]; c = float(D.Cf[e])
                    out.append(I(D, s, e, stop, rr=1.0, ibe=1.0, itgt2=None, sig=_steps(D, s, e, c, abs(c - stop)))); trig[s] = None
                continue
            far = (B.l[j] - em[j] if s < 0 else em[j] - B.h[j]) >= Q["away"] * rng(B, j)
            if far and ((s < 0 and red(B, j)) or (s > 0 and green(B, j))): trig[s] = j
    return sorted(out, key=lambda x: x["m"])


@strat("V264", "Option's own chart: above the 21 EMA with RSI near 70 and a MACD cross", "buy",
       P=dict(strike="sig", maxn=2, tx="15:15", rsi_min=65, r1=1.0, r2=2.0),
       GRID=dict(rsi_min=[60, 70], r1=[0.5, 1.5], r2=[1.5, 3.0]),
       fixed=("strike", "expiry"),
       notes="5-minute candles of the ATM call and of the ATM put of the open (this week's expiry), warmed up with the contract's previous "
             "day: a close above the 21 EMA with RSI(14) at 65 or more (about 70) and the MACD line above its signal after crossing within "
             "the last 2 candles = buy at the close (first time each day). Stop: the low of the candle before; half off when the premium "
             "has gained the stop distance, half at twice it (the 25% steps reduced to two). Out at the next open after a 5-minute close "
             "under the 21 EMA or with the MACD line back under its signal; 'RSI weakens' is not coded, nor is turning it into a spread at the close.")
def _(D, Q):
    K = D.atm(0); out = []
    for s in (1, -1):
        h = opt_hist_bars(D, s, K, 0, 5)
        if h is None: continue
        c, hh, ll, oo, n = h; off = len(c) - n; em = E.ema(c, 21); rs = E.rsi(c, 14); mc, sg, _x = E.macd(c, 12, 26, 9)
        sx = np.zeros(375, bool); sx[np.minimum(np.arange(n) * 5 + 4, 374)] = ((c < em) | (mc < sg))[off:]
        for j in range(2, n):
            i = off + j; e = min(j * 5 + 4, 374)
            if e > 350 or not np.isfinite(c[i]) or not np.isfinite(sg[i - 2]): continue
            crossed = any(mc[k] > sg[k] and mc[k - 1] <= sg[k - 1] for k in (i, i - 1) if np.isfinite(mc[k - 1]) and np.isfinite(sg[k - 1]))
            if c[i] > em[i] and rs[i] >= Q["rsi_min"] and mc[i] > sg[i] and crossed:
                stop = ll[i - 1]
                if not (np.isfinite(stop) and c[i] > stop): continue
                R = c[i] - stop; out.append(opt_intent(s, e, K, 0, stop=stop, tgt=c[i] + Q["r1"] * R, ptgt2=c[i] + Q["r2"] * R, sig=sx)); break
    return sorted(out, key=lambda x: x["m"])


untestable("V268", "Two puts plus NIFTY futures bought for a whole weekly cycle with a capital-% exit; futures are not in the data and it is multi-day.")


@strat("V270", "1-minute 200 EMA pullback with a 15-minute 200 EMA bias", "buy",
       P=dict(strike="itm2", maxn=3, sl=19.0, tp=19.0, be_at=15.0, n=200, win_stop=2, flips=2, chop_n=8),
       GRID=dict(win_stop=[1, 99], flips=[3, 99], chop_n=[5, 16], sl=[12.0, 25.0], tp=[25.0, 38.0], be_at=[10.0, 99.0], n=[100]),
       notes="Bias: NIFTY's last 15-minute close above its 15-minute 200 EMA = calls only (below = puts only). On 1-minute candles, a close "
             "through the 1-minute 200 EMA against the bias (the pullback), then the first close back on the bias side = buy. Stop 19 index "
             "points, target 19, stop to cost once NIFTY is 15 points in favour. Two strikes (about 100 points) in the money, delta about "
             "0.6-0.7. At most 3 trades a day, done after two winners. No trade in chop: 2 or more changes of side of the 15-minute 200 EMA "
             "in today's last 8 fifteen-minute closes (the video gives no count or window: ours); a pullback seen in chop is forgotten.")
def _(D, Q):
    e1 = D.ind("ema", 1, Q["n"]); e15 = D.ind("ema", 15, Q["n"]); B15 = D.bars(15)
    p15 = D.ind_prev("ema", 15, Q["n"]); p15 = p15[np.isfinite(p15)]; v0 = float(p15[-1]) if len(p15) else NAN

    def bias(m):
        j = B15.at(m); c, v = (B15.c[j], e15[j]) if j >= 0 else (D.PC, v0); a = max(0, j - Q["chop_n"] + 1)
        w = np.sign(B15.c[a: j + 1] - e15[a: j + 1]); w = w[np.isfinite(w) & (w != 0)]
        if np.sum(w[1:] != w[:-1]) >= Q["flips"]: return 0
        return 0 if not (np.isfinite(c) and np.isfinite(v)) or c == v else (1 if c > v else -1)

    out = []; pulled = 0
    for m in range(1, 360):
        if not (np.isfinite(D.C[m]) and np.isfinite(e1[m])): continue
        s = bias(m)
        if not s: pulled = 0; continue
        if s * (D.C[m] - e1[m]) < 0: pulled = s; continue
        if pulled == s and s * (D.C[m] - e1[m]) > 0:
            c = float(D.C[m]); out.append(I(D, s, m, c - s * Q["sl"], pts=Q["tp"], ibe=Q["be_at"] / Q["sl"], max_wins=Q["win_stop"])); pulled = 0
    return out


def _bars_v(D, s, K, e, tf, ndays=1):
    """option tf-minute candles of the previous ndays (same expiry) then today's, with volume -> (dict o h l c v, n_today) or None"""
    parts = []
    for k in range(ndays, 0, -1):
        p = D.opt_prev(s, K, e, k)
        if p is not None: parts.append(opt_bars(p, tf))
    o = D.opt(s, K, e)
    if o is None: return None
    t = opt_bars(o, tf); parts.append(t)
    return {f: np.concatenate([x[f] for x in parts]) for f in ("o", "h", "l", "c", "v")}, t["n"]


@strat("V271", "Heikin Ashi RSI 30-40 with above-average volume on the ATM option (Bank Nifty rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=2, tx="15:15", pstop=0.20, trail=(1.0, 0.20), lo=30, hi=40, vn=20),
       GRID=dict(lo=[20, 35], hi=[45, 50], vn=[10, 40]),
       fixed=("strike", "expiry"),
       notes="Taught (a Streak scanner) on Bank Nifty weekly ATM options; NIFTY's here. 5-minute Heikin Ashi candles of the ATM call and "
             "of the ATM put of the open, warmed up with the previous day: RSI(14) of the Heikin Ashi close between 30 and 40 and the "
             "candle's volume above its 20-candle average = buy at the close (once a side; at least 30 option candles must exist by then). Stop 20%; from +100% a 20% trailing stop, no "
             "target; out at 3:15 pm.")
def _(D, Q):
    K = D.atm(0); out = []
    for s in (1, -1):
        r = _bars_v(D, s, K, 0, 5)
        if r is None: continue
        X, n = r; off = len(X["c"]) - n
        ok = np.isfinite(X["c"])
        if ok.sum() < 30: continue
        cnt = np.cumsum(ok)
        ho, hh, hl_, hc = ha_bars(X["o"], X["h"], X["l"], X["c"]); rs = E.rsi(hc, 14); va = E.sma(X["v"], Q["vn"])
        for j in range(n):
            i = off + j; e = min(j * 5 + 4, 374)
            if e > 350 or not ok[i] or cnt[i] < 30 or not np.isfinite(rs[i]) or not np.isfinite(va[i]): continue
            if Q["lo"] < rs[i] < Q["hi"] and X["v"][i] > va[i]:
                out.append(opt_intent(s, e, K, 0, overlap=True)); break
    return sorted(out, key=lambda x: x["m"])




@strat("V275", "Overnight +50% option, Rs 100 (Sanket Thakar; Bank Nifty rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=2, tx="15:29", pstop=0.5, at="09:20", prem=100.0, rise=0.5, x_next="09:25", exp_rule="next"),
       GRID=dict(at=["09:30", "10:00"], prem=[60.0, 150.0], rise=[0.3, 0.7], x_next=["09:16", "10:30"], exp_rule=["same", "skip"]),
       fixed=("strike", "expiry"),
       notes="Taught on Bank Nifty with monthly options; NIFTY's weekly options here (no monthly chain in the data). At 9:20 the call and "
             "the put nearest Rs 100; a standing buy-stop 50% higher on each (both may fill); stop 50% below the entry; otherwise sold at "
             "9:25 the next trading day. The stop also works on that morning, from 9:15 until the sale (at the open if it opens below). On an expiry day next week's options are used ('same' = today's, closed at 3:29 pm; 'skip').")
def _(D, Q):
    m = T(Q["at"]) - 1; out = []
    if D.is_exp and Q["exp_rule"] == "skip": return []
    e = 1 if (D.is_exp and Q["exp_rule"] == "next") else 0
    for s in (1, -1):
        K = D.by_premium(s, m, Q["prem"], e)
        if K is None: continue
        p = D.opt(s, K, e)["cf"][m]
        hold = {} if (D.is_exp and e == 0) else {"hold_days": 1, "x_next": Q["x_next"]}
        out.append(buy_stop_intent(s, m, K, e, p * (1 + Q["rise"]), "15:29", overlap=True, **hold))
    return out


untestable("V277-1", "A live call on one day's 25600 put with fixed prices (break 96, buy the dip at 89); not a rule for other days.")


@strat("V279-1", "Expiry-day short straddle, 9:20 to 15:15", "sell",
       P=dict(maxn=1, days="exp_only", tx="15:15", at="09:20"),
       GRID=dict(at=["09:30", "10:00", "11:00"]),
       notes="The expiry-day version of the test: sell the ATM call and put at 9:20 on expiry day and buy them back at 15:15; no stop, "
             "target or adjustment. The weekly and monthly versions, held from the day after the last expiry, are multi-day and not tested.")
def _(D, Q):
    m = T(Q["at"]) - 1; K = D.atm(m); return [legs_intent(m, [(1, K, -1), (-1, K, -1)])]


@strat("V279-2", "Expiry-day short strangle at 0.30 delta, 9:20 to 15:15", "sell",
       P=dict(maxn=1, days="exp_only", tx="15:15", at="09:20", dl=0.30),
       GRID=dict(at=["09:30", "10:00"], dl=[0.2, 0.4]),
       notes="Expiry day: at 9:20 sell the call and the put whose delta (Black-Scholes, from each option's own price) is nearest 0.30; "
             "bought back at 15:15; no stop. The weekly and monthly holds are multi-day and not tested.")
def _(D, Q):
    m = T(Q["at"]) - 1; kc, kp = by_delta(D, 1, m, Q["dl"]), by_delta(D, -1, m, Q["dl"])
    if kc is None or kp is None: return []
    return [legs_intent(m, [(1, kc, -1), (-1, kp, -1)])]


@strat("V279-3", "Expiry-day iron condor, 0.30 delta sold and 0.10 bought, 9:20 to 15:15", "hedged",
       P=dict(maxn=1, days="exp_only", tx="15:15", at="09:20", dl=0.30, dh=0.10),
       GRID=dict(at=["09:30", "10:00"], dl=[0.2, 0.4], dh=[0.05, 0.15]),
       notes="Expiry day: at 9:20 sell the 0.30-delta call and put and buy the 0.10-delta call and put as protection (deltas from each "
             "option's own price); bought back / sold at 15:15; no stop.")
def _(D, Q):
    m = T(Q["at"]) - 1
    kc, kp, hc, hp = by_delta(D, 1, m, Q["dl"]), by_delta(D, -1, m, Q["dl"]), by_delta(D, 1, m, Q["dh"]), by_delta(D, -1, m, Q["dh"])
    if None in (kc, kp, hc, hp) or hc <= kc or hp >= kp: return []
    return [legs_intent(m, [(1, kc, -1), (-1, kp, -1), (1, hc, 1), (-1, hp, 1)])]


untestable("V280-1", "Trades only on the trader's published 'book dates'; no such calendar is in the data.")


@strat("V280-2", "9:15-10:15 hourly candle break and retest (futures rule, options bought)", "buy",
       P=dict(maxn=1, tx="15:15", tf=15, buf=2.0),
       GRID=dict(tf=[5, 60], buf=[0.0, 5.0]),
       notes="NIFTY's published hour is 9:15-10:15: mark its high and low. After a 15-minute close beyond it, the first candle that comes "
             "back to the level (within 2 points) and closes on the breakout side = enter (call above, put below); stop the recent low "
             "(high) since the break, 1 point beyond. No target is stated: out at 15:15. A close beyond the other side starts the "
             "setup on that side instead.")
def _(D, Q):
    hi, lo = hl(D, 0, 60)
    if not np.isfinite(hi): return []
    tf = Q["tf"]; B = D.bars(tf); brk = None
    for j in range(B.n):
        e = int(B.e[j])
        if e < 60 or not np.isfinite(B.c[j]) or e > 355: continue
        if brk is None:
            if B.c[j] > hi: brk = (1, j)
            elif B.c[j] < lo: brk = (-1, j)
            continue
        s, j0 = brk
        if (s > 0 and B.c[j] < lo) or (s < 0 and B.c[j] > hi): brk = (-s, j); continue
        lv = hi if s > 0 else lo
        if j > j0 and ((s > 0 and B.l[j] <= lv + Q["buf"] and B.c[j] > lv) or (s < 0 and B.h[j] >= lv - Q["buf"] and B.c[j] < lv)):
            stop = np.nanmin(B.l[j0: j + 1]) - 1 if s > 0 else np.nanmax(B.h[j0: j + 1]) + 1
            return [I(D, s, e, stop)]
    return []


@strat("V281-1", "Sideways morning: range break after 12:15, in the money", "buy",
       P=dict(strike="itm3", maxn=1, tx="15:00", quiet=0.5, start="12:15"),
       GRID=dict(quiet=[0.3, 0.7, 1.01], start=["12:30", "13:00"]),
       notes="A range-bound first half: NIFTY's 9:15-12:15 range is in the lower half of the same window over the previous 20 days. After "
             "12:15, the first minute that trades below the morning low while the 15-minute candle is red = buy a put 3 strikes in the "
             "money at once; stop the high of that 15-minute candle so far; calls mirror at the morning high. No target: out at 3:00 pm "
             "(the 'no momentum by 3' exit).")
def _(D, Q):
    a = T(Q["start"]); rr = range_rank(D, "09:15", Q["start"])
    if not (np.isfinite(rr) and rr < Q["quiet"]): return []
    hi, lo = hl(D, 0, a)
    for m in range(a, T("14:45")):
        if not np.isfinite(D.C[m]): continue
        j0 = (m // 15) * 15; o15 = D.O[j0]
        if not np.isfinite(o15): continue
        if D.L[m] < lo and D.C[m] < o15: return [I(D, -1, m, float(np.nanmax(D.H[j0: m + 1])))]
        if D.H[m] > hi and D.C[m] > o15: return [I(D, 1, m, float(np.nanmin(D.L[j0: m + 1])))]
    return []


@strat("V281-2", "12:15 candle high / low break", "buy",
       P=dict(strike="itm3", maxn=1, tx="15:00", rr_t=2.0, at="12:15"),
       GRID=dict(rr_t=[1.0, 3.0], at=["11:15", "13:15"]),
       notes="The 15-minute candle from 12:15 to 12:30: NIFTY trades above its high = call, stop its low; below its low = put, stop its "
             "high; target 1:2; out at 3:00 pm if not done. In-the-money options (3 strikes), as advised for the other setup. The "
             "trail after the 1:2 target is not defined in the video and is left out: the whole lot leaves at 1:2. The optional second "
             "entry after a stop-out is not taken (one trade a day).")
def _(D, Q):
    c = candle(D, Q["at"], 15)
    if c is None: return []
    b = first_break(D, c["h"], c["l"], c["e"] + 1, T("14:45"), mode="touch")
    if not b: return []
    s, m = b
    return [I(D, s, m, c["l"] if s > 0 else c["h"], rr=Q["rr_t"], ref=c["h"] if s > 0 else c["l"])]


untestable("V282", "Needs a scan of F&O stocks (open = high / open = low with above-average volume); stock data is not in the store.")
untestable("V284", "A ratio spread built 40-50 days before a monthly expiry and held to expiry; multi-week, monthly chain not in the data.")


@strat("V286", "Hammer after a fall, buy above it (Bank Nifty rule on NIFTY)", "buy",
       P=dict(side="call", maxn=2, fall=65.0, n=6, wick=2.0, tp=100.0, reds=3, big=0.5),
       GRID=dict(reds=[2, 4], big=[0.35, 0.7], fall=[45.0, 90.0], n=[4, 10], wick=[1.5, 3.0], tp=[60.0, 150.0]),
       notes="Taught on Bank Nifty (a 150-point fall, 200-250 points taken); NIFTY here with 65 and 100 points. 5 minutes: the highest high "
             "of the last 6 candles is at least 65 points above this candle's low and the candle is a hammer (lower wick at least 2x the "
             "body, small upper wick) = buy the call when NIFTY trades above the hammer's high (within 2 candles); stop its low; target "
             "100 points, or out when a 5-minute candle closes under the previous candle's low (the trail). A "
             "single big candle does not count: from the candle with that high to the one before the hammer at least 3 candles fall and none "
             "does half the fall or more (our figures); the hammer makes the low of the fall. 'Near support' is not coded.")
def _(D, Q):
    B = D.bars(5); out = []
    with np.errstate(invalid="ignore"):
        ex = sig_from(D, 5, np.concatenate([[False], B.c[1:] < B.l[:-1]]))
    for j in range(Q["n"], B.n):
        e = int(B.e[j])
        if e > 355 or not np.isfinite(B.c[j]): continue
        top = np.nanmax(B.h[j - Q["n"]: j])
        if top - B.l[j] >= Q["fall"] and _pin(B, j, Q["wick"])[0]:
            k = j - Q["n"] + int(np.nanargmax(B.h[j - Q["n"]: j])); drop = B.o[k: j] - B.c[k: j]
            if np.sum(drop > 0) < Q["reds"] or np.nanmax(drop) >= Q["big"] * (top - B.l[j]) or B.l[j] > np.nanmin(B.l[k: j]): continue
            m = touch_after(D, B.h[j], 1, e, e + 10)
            if m is not None: out.append(I(D, 1, m, B.l[j], pts=Q["tp"], ref=B.h[j], sig=ex))
    return out


untestable("V289", "Needs combined PCR from their software, advance/decline and a sector heat map; breadth and sector data are not in the data.")
untestable("V290", "A NIFTY-vs-Sensex futures value-gap trade held for days to weeks; Sensex and futures are not in the data.")


@strat("V293", "2-minute EMA 10/20 pullback with a star or engulfing candle", "buy",
       P=dict(strike="itm2", maxn=3, tx="12:00", t1="11:30", max_pts=30.0, opt_sl=18.0, gap_pct=0.3),
       GRID=dict(gap_pct=[0.15, 0.6], max_pts=[20.0, 45.0], opt_sl=[12.0, 25.0]),
       notes="2-minute candles: EMA 10 above EMA 20 (trend up) and a candle's low reaches the 20 EMA (the pullback); within 3 candles a "
             "bullish engulfing or morning star closes, then NIFTY trades above the high of the pattern's last candle within the next 3 candles "
             "= buy a call 2 strikes in the money (delta about 0.6); one trade per pullback. The day's first trade must be a star (three "
             "candles), and after an opening gap of 0.3% or more (our figure) it must go in the gap's direction. Stop: the pattern's own low on "
             "NIFTY, skipped if more than 30 points away (about 18 option points at that delta); also an 18-point option stop that trails "
             "18 points under the option's high (the trailing stop of the video). Mirror for puts. At most 3 a day, entries to 11:30, out "
             "by 12:00. 'VIX above 15-16' is advice for beginners and is left out.")
def _(D, Q):
    B = D.bars(2); a, b = D.ind("ema", 2, 10), D.ind("ema", 2, 20); out = []; pb = {1: -99, -1: -99}; cand = []
    g = D.gap if np.isfinite(D.gap) else 0.0; gs = 0 if abs(g) < Q["gap_pct"] else (1 if g > 0 else -1)
    for j in range(2, B.n):
        e = int(B.e[j])
        if not (np.isfinite(B.c[j]) and np.isfinite(b[j])) or e > T("11:30"): continue
        if a[j] > b[j] and B.l[j] <= b[j]: pb[1] = j
        if a[j] < b[j] and B.h[j] >= b[j]: pb[-1] = j
        (eu, ed), (mu, md) = _engulf(B, j), _star(B, j)
        for s, pat in ((1, eu or mu), (-1, ed or md)):
            if not pat or not (0 <= j - pb[s] <= 3) or s * (a[j] - b[j]) <= 0: continue
            star = bool(mu if s > 0 else md); k = 3 if star else 2; lv = B.h[j] if s > 0 else B.l[j]
            stop = np.nanmin(B.l[j - k + 1: j + 1]) if s > 0 else np.nanmax(B.h[j - k + 1: j + 1])
            mm = touch_after(D, lv, s, e, min(e + 6, T("11:30")))
            if mm is not None and abs(lv - stop) <= Q["max_pts"]: cand.append((mm, j, s, pb[s], star, lv, stop))
    used = set()
    for mm, j, s, p, star, lv, stop in sorted(cand):              # in the order the breaks happen
        if (s, p) in used or (not out and (not star or (gs and s != gs))): continue
        out.append(I(D, s, mm, stop, ref=lv, pstop_pts=Q["opt_sl"], trail_pts=(0.0, Q["opt_sl"]))); used.add((s, p))
    return out


@strat("V297", "Quick Flip: opening-range box reversal", "buy",
       P=dict(maxn=2, frac=0.25, last="10:45", tf=5, nd=14),
       GRID=dict(frac=[0.15, 0.4], last=["10:15", "11:30"], tf=[1, 3]),
       notes="Box the 9:15-9:30 high and low; only if its range is at least 25% of the average daily range of the last 14 days. Under the "
             "box, a 5-minute hammer or bullish engulfing whose low is below the box = buy the call when its high trades (the next "
             "candle); stop under its low; target the box high. Above the box the mirror (shooting star or bearish engulfing, target the "
             "box low). Entries to 10:45.")
def _(D, Q):
    hi, lo = hl(D, 0, 15)
    if not np.isfinite(hi): return []
    dd = D.daily_series(Q["nd"]); adr = float(np.nanmean(dd[:, 1] - dd[:, 2]))
    if not (hi - lo >= Q["frac"] * adr): return []
    tf = Q["tf"]; B = D.bars(tf); out = []; last = T(Q["last"]) - 1
    for j in range(1, B.n):
        e = int(B.e[j])
        if e < 15 or e > last or not np.isfinite(B.c[j]): continue
        (hm, ss), (eu, ed) = _pin(B, j), _engulf(B, j)
        if (hm or eu) and B.l[j] < lo and hi > B.h[j]:
            m = touch_after(D, B.h[j], 1, e, min(e + tf, last))
            if m is not None: out.append(I(D, 1, m, B.l[j] - 0.5, tgt=hi, ref=B.h[j]))
        if (ss or ed) and B.h[j] > hi and lo < B.l[j]:
            m = touch_after(D, B.l[j], -1, e, min(e + tf, last))
            if m is not None: out.append(I(D, -1, m, B.h[j] + 0.5, tgt=lo, ref=B.l[j]))
    return sorted(out, key=lambda x: x["m"])


@strat("V298-4", "Immediate fakeout of yesterday's high or low", "buy",
       P=dict(maxn=2, tf=5, r2=2.0),
       GRID=dict(tf=[15, 3], r2=[1.0, 3.0]),
       notes="The level is not named; yesterday's high and low stand in. A 5-minute candle closes above yesterday's high (the breakout "
             "candle: the one before it had not) and the very next closes back below it = short (put) at that close; stop above the higher of the two highs; half off at 1:1, the rest to cost "
             "at 1:1 and out at 1:2 (the trail). Mirror at yesterday's low.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); out = []
    for j in range(1, B.n):
        e = int(B.e[j])
        if e > 355 or not (np.isfinite(B.c[j]) and np.isfinite(B.c[j - 1])): continue
        c = B.c[j]
        if B.c[j - 1] > D.PH and c < D.PH and (j < 2 or not B.c[j - 2] > D.PH):
            st = max(B.h[j], B.h[j - 1]); out.append(I(D, -1, e, st, rr=1.0, ibe=1.0, itgt2=c - Q["r2"] * (st - c)))
        if B.c[j - 1] < D.PL and c > D.PL and (j < 2 or not B.c[j - 2] < D.PL):
            st = min(B.l[j], B.l[j - 1]); out.append(I(D, 1, e, st, rr=1.0, ibe=1.0, itgt2=c + Q["r2"] * (c - st)))
    return out


@strat("V298-5", "Three drives at yesterday's high or low, then a break", "buy",
       P=dict(maxn=1, tf=5, near=15.0, k=2),
       GRID=dict(tf=[15, 3], near=[5.0, 30.0], k=[1, 3]),
       notes="Yesterday's high stands in for the higher-timeframe resistance. 5-minute swing highs (a high above the 2 candles each side) "
             "within 15 points of yesterday's high or above it: three in a row, each higher than the one before (the early sellers "
             "stopped twice); then a close below the lowest low between the first and the third = short (put); stop 1 point above the third "
             "high; half at 1:1, the rest to cost and out at 1:2. If NIFTY first trades above the third high the setup is void and three "
             "new highs are needed. Mirror at yesterday's low for calls.")
def _(D, Q):
    tf, k = Q["tf"], Q["k"]; B = D.bars(tf); out = []
    for s, lv in ((-1, D.PH), (1, D.PL)):
        seg = B.h if s < 0 else B.l; sw = []; armed = None
        for i in range(B.n):
            e = int(B.e[i])
            if not np.isfinite(B.c[i]) or e > 355: continue
            if armed is not None and ((s < 0 and B.h[i] > armed[1]) or (s > 0 and B.l[i] < armed[1])): armed = None      # a fourth drive
            if _swing(seg, i, k, s < 0):
                j = i - k; v = seg[j]
                if (s < 0 and v >= lv - Q["near"]) or (s > 0 and v <= lv + Q["near"]):
                    if sw and ((s < 0 and v <= sw[-1][1]) or (s > 0 and v >= sw[-1][1])): sw = []
                    sw.append((j, v))
                    if len(sw) >= 3:
                        j1, j3 = sw[-3][0], sw[-1][0]; mid = (B.l if s < 0 else B.h)[j1 + 1: j3]
                        if np.isfinite(mid).any(): armed = (np.nanmin(mid) if s < 0 else np.nanmax(mid), v)
                        sw = []
            if armed is not None and ((s < 0 and B.c[i] < armed[0]) or (s > 0 and B.c[i] > armed[0])):
                st = armed[1] + (1 if s < 0 else -1); c = B.c[i]
                out.append(I(D, s, e, st, rr=1.0, ibe=1.0, itgt2=c + s * 2.0 * abs(c - st))); break
    return sorted(out, key=lambda x: x["m"])


@strat("V298-6", "21 EMA cross, then the break of an opposite-colour candle", "buy",
       P=dict(maxn=3, tf=5, within=3, rr_t=1.5),
       GRID=dict(tf=[1, 15], within=[2, 5], rr_t=[1.0, 2.0]),
       notes="5 minutes (not stated): a close across the 21 EMA; within the next 3 candles an opposite-colour candle (red after an up cross) "
             "with no close back across the EMA in between; enter when NIFTY trades above that candle's high during the next candle; stop "
             "its low; target 1.5 R. Mirror for puts.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); em = D.ind("ema", tf, 21); out = []
    for j in range(1, B.n):
        if not (np.isfinite(B.c[j]) and np.isfinite(em[j]) and np.isfinite(em[j - 1])) or B.e[j] > 355: continue
        for s in (1, -1):
            if not (s * (B.c[j] - em[j]) > 0 and s * (B.c[j - 1] - em[j - 1]) <= 0): continue
            for k in range(j + 1, min(j + 1 + Q["within"], B.n)):
                if not np.isfinite(B.c[k]) or s * (B.c[k] - em[k]) <= 0: break
                if (s > 0 and red(B, k)) or (s < 0 and green(B, k)):
                    trig = B.h[k] if s > 0 else B.l[k]; e = int(B.e[k]); m = touch_after(D, trig, s, e, e + tf)
                    if m is not None: out.append(I(D, s, m, B.l[k] if s > 0 else B.h[k], rr=Q["rr_t"], ref=trig))
                    break
    return sorted(out, key=lambda x: x["m"])


@strat("V298-7", "RSI divergence beyond 30 / 70, then a structure break", "buy",
       P=dict(maxn=2, tf=5, k=2, lvl=30, r2=2.0),
       GRID=dict(tf=[15, 3], k=[1, 3], lvl=[25, 35], r2=[1.5, 3.0]),
       notes="5 minutes (not stated). Two swing lows (a low under the 2 candles each side): the second lower in price while RSI(14) at it is "
             "higher, with RSI under 30 at the first; then a close above the highest high between them = call; stop 1 under the second low; "
             "half at 1:1, the rest to cost and out at 1:2. If NIFTY first trades under the second low the setup is void. Mirror above 70 for puts.")
def _(D, Q):
    tf, k = Q["tf"], Q["k"]; B = D.bars(tf); rs = D.ind("rsi", tf, 14); out = []
    for s in (1, -1):
        seg = B.l if s > 0 else B.h; last = None; armed = None
        for i in range(B.n):
            e = int(B.e[i])
            if not np.isfinite(B.c[i]) or e > 355: continue
            if armed is not None and ((s > 0 and B.l[i] < armed[1]) or (s < 0 and B.h[i] > armed[1])): armed = None      # the divergence is gone
            j = i - k
            if _swing(seg, i, k, s < 0) and np.isfinite(rs[j]):
                if last is not None:
                    j1, p1, r1 = last
                    div = (s > 0 and seg[j] < p1 and rs[j] > r1 and r1 < Q["lvl"]) or (s < 0 and seg[j] > p1 and rs[j] < r1 and r1 > 100 - Q["lvl"])
                    if div:
                        mid = (B.h if s > 0 else B.l)[j1: j + 1]; armed = (np.nanmax(mid) if s > 0 else np.nanmin(mid), seg[j])
                last = (j, seg[j], rs[j])
            if armed is not None and ((s > 0 and B.c[i] > armed[0]) or (s < 0 and B.c[i] < armed[0])):
                st = armed[1] - (1 if s > 0 else -1); c = B.c[i]
                out.append(I(D, s, e, st, rr=1.0, ibe=1.0, itgt2=c + s * Q["r2"] * abs(c - st))); armed = None
    return sorted(out, key=lambda x: x["m"])


@strat("V298-8", "Liquidity sweep under a swing low, then a break of structure", "buy",
       P=dict(maxn=2, tf=5, k=2, rr_t=1.0),
       GRID=dict(tf=[15, 3], k=[1, 3], rr_t=[1.5, 2.0]),
       notes="5 minutes (not stated). A swing low (under the 2 candles each side) is swept: a later candle trades below it; then a close "
             "above the last swing high before the sweep (the break of market structure; that high must be above the sweep candle's close) = call; stop 1 under the sweep's low; target 1:1. "
             "Mirror for puts.")
def _(D, Q):
    tf, k = Q["tf"], Q["k"]; B = D.bars(tf); out = []
    for s in (1, -1):
        sweep_side, brk_side = (B.l, B.h) if s > 0 else (B.h, B.l); lvl_sw = None; lvl_br = None; sweep = None; target = None
        for i in range(B.n):
            e = int(B.e[i])
            if not np.isfinite(B.c[i]) or e > 355: continue
            if sweep is not None:
                sweep = min(sweep, B.l[i]) if s > 0 else max(sweep, B.h[i])
                if (s > 0 and B.c[i] > target) or (s < 0 and B.c[i] < target):
                    out.append(I(D, s, e, sweep - 1 if s > 0 else sweep + 1, rr=Q["rr_t"])); sweep = None; lvl_sw = None; continue
            elif lvl_sw is not None and lvl_br is not None and s * (lvl_br - B.c[i]) > 0 and ((s > 0 and B.l[i] < lvl_sw) or (s < 0 and B.h[i] > lvl_sw)):
                sweep = B.l[i] if s > 0 else B.h[i]; target = lvl_br
            if _swing(sweep_side, i, k, s < 0): lvl_sw = sweep_side[i - k]
            if _swing(brk_side, i, k, s > 0): lvl_br = brk_side[i - k]
    return sorted(out, key=lambda x: x["m"])


@strat("V299", "2-minute 9/20 EMA pullback into the gap with ADX over 25", "buy",
       P=dict(strike="itm1", maxn=3, sl=15.0, tp=15.0, adx_min=25),
       GRID=dict(sl=[10.0, 20.0], tp=[30.0, 45.0], adx_min=[20, 30]),
       notes="2-minute candles: after EMA 9 crosses above EMA 20 (the cross itself is not bought) and a whole candle has stood above EMA 9 "
             "(the move away), the first candle that comes back into the gap between them (its low at or under EMA 9 while the close stays above EMA 20) with ADX(14) over 25 = buy a call one "
             "strike in the money at its close; stop 15 index points, target 15. After another move away the next return is bought too, until "
             "the EMAs cross back. Mirror for puts.")
def _(D, Q):
    B = D.bars(2); a, b = D.ind("ema", 2, 9), D.ind("ema", 2, 20); ax = D.ind("adx", 2, 14)[0]; out = []; armed = {1: False, -1: False}; away = {1: False, -1: False}
    for j in range(1, B.n):
        e = int(B.e[j])
        if not (np.isfinite(B.c[j]) and np.isfinite(b[j]) and np.isfinite(b[j - 1])) or e > 355: continue
        for s in (1, -1):
            clear = B.l[j] > a[j] if s > 0 else B.h[j] < a[j]                   # the whole candle beyond EMA 9
            if s * (a[j] - b[j]) > 0 and s * (a[j - 1] - b[j - 1]) <= 0: armed[s] = True; away[s] = clear; continue
            if s * (a[j] - b[j]) <= 0: armed[s] = False; continue
            inside = (B.l[j] <= a[j] and B.c[j] > b[j]) if s > 0 else (B.h[j] >= a[j] and B.c[j] < b[j])
            if armed[s] and away[s] and inside and ax[j] > Q["adx_min"]:
                c = float(B.c[j]); out.append(I(D, s, e, c - s * Q["sl"], pts=Q["tp"])); away[s] = False
            elif clear: away[s] = True
    return out


@strat("V307", "5 EMA alert candle that does not touch the EMA, break, 1:3 (Subhash Ispani)", "buy",
       P=dict(strike="atm", maxn=3, rr_t=3.0, tf_put=5, tf_call=15),
       GRID=dict(rr_t=[1.5, 2.0, 4.0], tf_put=[15], tf_call=[5]),
       notes="Puts: on 5 minutes a candle whose low stays above the 5 EMA (no touch) is the alert candle; the put is bought when the next "
             "candle trades below its low (a newer alert candle replaces it); stop the alert candle's high on NIFTY; target 3x the stop. "
             "Calls: the same on 15 minutes with a candle whose high stays under the 5 EMA. At the money.")
def _(D, Q):
    out = []
    for s, tf in ((-1, Q["tf_put"]), (1, Q["tf_call"])):
        B = D.bars(tf); em = D.ind("ema", tf, 5)
        for j in range(B.n - 1):
            e = int(B.e[j])
            if e > 355 or not (np.isfinite(B.c[j]) and np.isfinite(em[j])): continue
            if (s < 0 and B.l[j] > em[j]) or (s > 0 and B.h[j] < em[j]):
                trig = B.l[j] if s < 0 else B.h[j]; m = touch_after(D, trig, s, e, e + tf)
                if m is not None: out.append(I(D, s, m, B.h[j] if s < 0 else B.l[j], rr=Q["rr_t"], ref=trig))
    return sorted(out, key=lambda x: x["m"])


untestable("V308", "A bull put spread on a monthly or 45-50 day expiry held for weeks; multi-week, monthly chain not in the data.")
untestable("V312-1", "A calendar spread with monthly options bought and weekly options rolled for weeks; multi-week, monthly chain not in the data.")
untestable("V313-1", "A debit spread held 5-6 days on hourly signals; multi-day.")


@strat("V314", "61.8% pullback on the option's own chart after 10:00", "buy",
       P=dict(strike="sig", maxn=1, tx="15:15", at="10:00", fib=0.618, rr_t=1.5, width=5, tf=5, nx=1),
       GRID=dict(tf=[3, 10, 15], nx=[0], at=["10:30", "11:00"], fib=[0.5, 0.786], rr_t=[1.0, 2.0]),
       fixed=("strike", "expiry"),
       notes="Direction at 10:00: NIFTY above its open (the 9:15 level), above its day average and with more put than call open "
             "interest (PCR above 1; this week's ATM +-5 strikes) = calls; all three the other way = puts; mixed = no trade (advance/decline "
             "is not in the data). The ATM option of that side, next week's on an expiry day as in the example: Fibonacci from "
             "its day low to its later day high so far; a 5-minute candle that dips to the 61.8% retracement and closes green above it (the "
             "rejection) = buy; stop 2 under its day low; target 1:1.5.")
def _(D, Q):
    m0 = T(Q["at"]) - 1; K = D.atm(m0); vw = vwap_arr(D)[m0]
    if not (np.isfinite(vw) and np.isfinite(D.Cf[m0])): return []
    co, po = oi_sum(D, m0, K, Q["width"]); a = 1 if D.Cf[m0] > vw else -1; b = 1 if po > co else -1; st_ = 1 if D.Cf[m0] > D.open else -1
    if not (a == b == st_) or co + po <= 0: return []
    s = a; e0 = 1 if (Q["nx"] and D.is_exp) else 0; o = D.opt(s, K, e0)
    if o is None: return []
    ob = opt_bars(o, Q["tf"])
    for j in range(ob["n"]):
        a0, m = j * Q["tf"], int(ob["e"][j])
        if a0 <= m0: continue
        if m >= 345: break
        hs, ls = o["h"][:a0], o["l"][:a0]
        if not np.isfinite(hs).any(): continue
        ih, il = int(np.nanargmax(hs)), int(np.nanargmin(ls)); H, L = float(hs[ih]), float(ls[il])
        if il >= ih or H <= L: continue
        lv = H - Q["fib"] * (H - L); O_, L_, C_ = ob["o"][j], ob["l"][j], ob["c"][j]
        if np.isfinite(C_) and np.isfinite(O_) and L_ <= lv < C_ and C_ > O_:
            stop = min(L, L_) - 2; return [opt_intent(s, m, K, e0, stop=stop, tgt=C_ + Q["rr_t"] * (C_ - stop))]
    return []


untestable("V316", "A monthly put butterfly plus a call calendar held 15-20 days; multi-week, monthly chain not in the data.")


def _after_first(o, ob, e, tgt):
    """exit signal for the second half of a trade bought after minute e: nothing until the option has traded beyond tgt (the first
    half's target); from the next minute True when it trades at cost or below, or under the low of the last candle finished since"""
    sg = np.zeros(375, bool); f = E._first_trade(o, e + 1, e + 4)
    if f is None: return sg
    q0, p0 = f; hit = np.flatnonzero(o["h"][q0:] >= tgt + 0.05)
    if not len(hit): return sg
    x = q0 + int(hit[0]); lv = p0 + E.HSP[0]; low = dict(zip(ob["e"].tolist(), ob["l"].tolist()))
    for q in range(x + 1, 375):
        if low.get(q - 1, NAN) > lv: lv = low[q - 1]
        sg[q] = o["l"][q] <= lv
    return sg


def _v317_short(D, Q):
    """the short side, read on the ATM call: a close above its value-area high, then the first close back inside on a red candle that covers the
    one before -> [m, stop, first and second target]: prices of the CALL (the put is bought)"""
    o = D.opt(1, D.atm(0), 0); vp = vol_profile(o, 0, 16) if o is not None else None
    if vp is None: return []
    poc, vah, val = vp; ob = opt_bars(o, Q["tf"]); top = None; out = []; seen = False
    for j in range(1, ob["n"]):
        e = int(ob["e"][j]); c = ob["c"][j]
        if e < T("09:31") or not np.isfinite(c): continue
        if e > T("11:30") or (not seen and e > T(Q["by"])): break
        if c > vah: top = max(top, ob["h"][j]) if top is not None else ob["h"][j]; continue
        if top is not None:
            seen = True
            if c < ob["o"][j] and c <= ob["o"][j - 1] and val < c:
                dl = float(np.nanmin(o["l"][: e + 1])); out.append({"m": e, "stop": float(max(top, ob["h"][j])) + 0.5, "t1": float(val), "t2": dl if dl < val else None})
            top = None
    return out


def _v317_manage(D, Q, pos, m):
    """exits of the bought put, read on the call: stop, half at the value-area low, the rest to cost, trailed above each finished candle"""
    if pos.s > 0 or pos.legs[0]["in_u"] > m: return None
    x = pos.x
    if "stop" not in x:
        lv = next((v for v in _v317_short(D, Q) if v["m"] == pos.m0), None)
        if lv is None: return None
        x.update(stop=lv["stop"], t1=lv["t1"], t2=lv["t2"])
    o = D.opt(1, pos.legs[0]["K"], 0); h, l = o["h"], o["l"]; tf = Q["tf"]
    if "hit" not in x:
        if h[m] >= x["stop"]: return "stop"
        if l[m] <= x["t1"]:
            if x["t2"] is None: return "target"
            x["hit"] = m; return [("close", 0, "target")]
        return None
    if m % tf == 0 and m - 1 >= x["hit"] and np.isfinite(h[m - tf: m]).any(): x["lv"] = min(x.get("lv", 1e9), float(np.nanmax(h[m - tf: m])))
    if pos.price(1, m) <= pos.legs[1]["in"]: return "back at cost"
    if h[m] >= x.get("lv", 1e9): return "trailing stop"
    return "target" if l[m] <= x["t2"] else None


@strat("V317", "Option's first-15-minute value area: rejection back above the value-area low", "buy",
       P=dict(strike="sig", maxn=2, tx="15:15", t1="11:30", tf=2, by="09:51", side_band=0.2, call_gap=0.3), manage=_v317_manage,
       GRID=dict(tf=[1, 5], by=["09:46", "10:00"], side_band=[0.0, 0.4], call_gap=[0.6, 99.0]),
       fixed=("strike", "expiry"),
       notes="The side comes from yesterday's NIFTY: closed above its open = up (calls), below = down (puts), and a sideways day (open to close "
             "under 20% of its range, our figure) = puts. Both sides are read on the ATM call (strike of the open): a volume profile of 9:15-9:31 gives the "
             "value area (70% of the volume), then 2-minute candles after 9:31. Calls, only if today opens within 0.3% of yesterday's close (ours for 'near "
             "the close or slightly down'): a close below the value-area low, then the first candle that closes back above it must be green and close at or "
             "above the previous candle's open (the engulfing) = buy the call at that close; stop just under the lowest low of the dip; half at the value-area "
             "high, half at the day's high so far when that is higher. Puts: the call closes above its value-area high and the first candle that closes back "
             "inside is red and closes at or below the previous candle's open = buy the ATM put; stop when the call trades just above the high of that push; "
             "half when the call reaches the value-area low, half at the call's low of the day so far when that is lower. After the first half the rest leaves "
             "at cost or when the last finished candle is broken (the trail). No first close back by 9:51 (20 minutes) = no trade that day; entries to 11:30. "
             "The half size when EMA 10 / 20 disagree is left out.")
def _(D, Q):
    m0 = T("09:31") - 1
    if not (np.isfinite(D.PC) and np.isfinite(D.PO) and np.isfinite(D.Cf[0])): return []
    s = 1 if D.PC > D.PO and D.PC - D.PO >= Q["side_band"] * (D.PH - D.PL) else -1
    if s > 0 and not abs(D.gap) <= Q["call_gap"]: return []
    K = D.atm(0)
    if s < 0: return [{**opt_intent(-1, x["m"], K, 0), "ptgt2": None} for x in _v317_short(D, Q)] if D.opt(-1, K, 0) is not None else []
    o = D.opt(1, K, 0)
    if o is None: return []
    vp = vol_profile(o, 0, 16)
    if vp is None: return []
    poc, vah, val = vp; tf = Q["tf"]; ob = opt_bars(o, tf); dip = None; out = []; seen = False
    for j in range(1, ob["n"]):
        e = int(ob["e"][j])
        if e <= m0 or not np.isfinite(ob["c"][j]): continue
        if e > T("11:30") or (not seen and e > T(Q["by"])): break
        c = ob["c"][j]
        if c < val: dip = min(dip, ob["l"][j]) if dip is not None else ob["l"][j]; continue
        if dip is not None:
            seen = True
            if c > ob["o"][j] and c >= ob["o"][j - 1]:
                dh = float(np.nanmax(o["h"][: e + 1])); stop = min(dip, float(ob["l"][j])) - 0.5
                if vah > c:
                    kw = {"ptgt2": dh, "sig": _after_first(o, ob, e, vah)} if dh > vah else {}
                    out.append(opt_intent(s, e, K, 0, stop=stop, tgt=vah, **kw))
            dip = None
    return out
