"""Rows 145-194 of the testable list (V319 .. V437)."""
import numpy as np
from yt592 import eng as E
from yt592.kit import (strat, untestable, T, I, hl, candle, green, red, body, rng, first_break, scan, sig_from, pivots,
                 vwap_bars, vwap_arr, opt_bars, opt_vwap, buy_stop_intent, opt_intent, legs_intent, touch_after, close_beyond,
                 opt_hist_bars, daily_ind, oi_change, first_oi, by_delta, NAN)

_C = {}
E._ON_SETUP.append(_C.clear)


def _cont(tf, key, fn):
    """a custom indicator fn(o, h, l, c) on the continuous NIFTY tf-minute series (all days, warm-up included) -> [NI, nb]"""
    k = (tf, key)
    if k not in _C:
        B = E._bars_all(tf); sh = B["c"].shape; f = lambda z: np.asarray(z, float).reshape(-1)
        r = fn(f(B["o"]), f(B["h"]), f(B["l"]), f(B["c"]))
        _C[k] = tuple(x.reshape(sh) for x in r) if isinstance(r, tuple) else r.reshape(sh)
    return _C[k]


def _today(D, arr, tf):
    """today's row of a _cont array, hidden after the look-ahead cut like D.ind"""
    return D._mask_b(np.array(arr[D.ix], float), E._bars_all(tf)["e"])


def _linreg(x, n):
    """TradingView linreg(x, n, 0): the least-squares line's value at the last point of each n-window"""
    N = len(x); out = np.full(N, np.nan)
    if N < n: return out
    t = np.arange(n, dtype=float); tm = t.mean(); den = ((t - tm) ** 2).sum()
    W = np.lib.stride_tricks.sliding_window_view(x, n); ym = W.mean(1); slope = ((W - ym[:, None]) * (t - tm)).sum(1) / den
    out[n - 1:] = ym + slope * (n - 1 - tm); return out


def _squeeze(o, h, l, c, n=20):
    """LazyBear's Squeeze Momentum value (NaN candles skipped)"""
    ok = np.isfinite(c) & np.isfinite(h) & np.isfinite(l); H, L, C = h[ok], l[ok], c[ok]
    x = C - ((E.rollmax(H, n) + E.rollmin(L, n)) / 2 + E.sma(C, n)) / 2
    return E._spread(ok, _linreg(x, n), len(c))


_DHA = {}
E._ON_SETUP.append(_DHA.clear)


def _daily_ha(D, k=1):
    """colour of the daily Heikin Ashi candle k days back: +1 green, -1 red, 0 flat"""
    if "ha" not in _DHA:
        dd = np.asarray(E.daily_all(), float); ho, hh, hl_, hc = E.heikin(dd[:, 0], dd[:, 1], dd[:, 2], dd[:, 3]); _DHA["ha"] = (ho, hc)
    ho, hc = _DHA["ha"]; i = D.ix - k
    return 0 if not (np.isfinite(ho[i]) and np.isfinite(hc[i])) else (1 if hc[i] > ho[i] else (-1 if hc[i] < ho[i] else 0))


def _swing(seg, i, k, high):
    j = i - k
    if j - k < 0 or not np.isfinite(seg[j]): return False
    win = np.r_[seg[j - k: j], seg[j + 1: i + 1]]
    if not np.isfinite(win).all(): return False
    return seg[j] > win.max() if high else seg[j] < win.min()


untestable("V319", "A monthly iron fly held from the first day of the series with wing and breakeven adjustments; multi-week, monthly chain not in the data.")
untestable("V320-1", "Positional futures on a 1-minute Point & Figure chart with the 'MUST' cloud, a custom indicator; multi-day.")


@strat("V320-3", "3-minute Supertrend on the option, with the NIFTY trend (Shubhangi)", "buy",
       P=dict(strike="sig", maxn=2, tx="15:15", st_n=10, st_k=3.0, sl=50.0, tp=100.0),
       GRID=dict(st_n=[7, 14], st_k=[2.0, 4.0], sl=[30.0, 40.0], tp=[60.0, 150.0]),
       fixed=("strike", "expiry"),
       notes="The marked support / resistance is drawn by hand and is not coded; the main trend becomes NIFTY above (calls) or below "
             "(puts) its day average. On 3-minute candles of the ATM call and put of the open (warmed up with the previous day), "
             "Supertrend(10,3) turning green while NIFTY is on that side = buy at the close; stop 50 points on the option, target 100 "
             "(1:2), or out when that Supertrend turns red.")
def _(D, Q):
    K = D.atm(0); vw = vwap_arr(D); out = []
    for s in (1, -1):
        h = opt_hist_bars(D, s, K, 0, 3)
        if h is None: continue
        c, hh, ll, oo, n = h; off = len(c) - n; line, dr = E.supertrend(hh, ll, c, Q["st_n"], Q["st_k"])
        ex = np.zeros(375, bool)
        for j in range(n):
            i = off + j
            if np.isfinite(dr[i]) and dr[i] < 0 and np.isfinite(c[i]): ex[min(j * 3 + 2, 374)] = True
        for j in range(1, n):
            i = off + j; e = min(j * 3 + 2, 374)
            if e > 350 or not (np.isfinite(c[i]) and np.isfinite(dr[i]) and np.isfinite(dr[i - 1])): continue
            if dr[i] > 0 and dr[i - 1] < 0 and np.isfinite(vw[e]) and s * (D.Cf[e] - vw[e]) > 0:
                out.append(opt_intent(s, e, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], sig=ex))
    return sorted(out, key=lambda x: x["m"])


untestable("V325", "A monthly 1-by-4 call ratio held through the series with adjustments; multi-week, monthly chain not in the data.")


@strat("V326", "9:45 strategy: break of the second 15-minute candle", "buy",
       P=dict(maxn=3, tf=3),
       GRID=dict(tf=[5, 15]),
       notes="Skip the first 15-minute candle; mark the high and low of the second (9:30-9:45). From 9:45, a green 3-minute candle "
             "closing above the high and above the 20-period average of 3-minute closes = buy the call at that close; a red one below the "
             "low and the average = the put; stop the breakout candle's low (high). Re-entry only when the zone then breaks the other way, "
             "at most 3 trades a day (our cap; none is taught). No target is given: out at 15:15 (targets are tried in versions).")
def _(D, Q):
    c = candle(D, "09:30", 15)
    if c is None: return []
    B = D.bars(Q["tf"]); sm = D.ind("sma", Q["tf"], 20); out = []; last = 0
    for j in range(B.n):
        e = int(B.e[j])
        if e <= c["e"] or e > 355 or not (np.isfinite(B.c[j]) and np.isfinite(sm[j])): continue
        s = 1 if (B.c[j] > max(c["h"], sm[j]) and green(B, j)) else (-1 if (B.c[j] < min(c["l"], sm[j]) and red(B, j)) else 0)
        if s and s != last: out.append(I(D, s, e, B.l[j] if s > 0 else B.h[j])); last = s
    return out


@strat("V327", "9/20 EMA crossover on 5 minutes, out on the reverse cross", "buy",
       P=dict(strike="atm", maxn=10, f=9, sl=20, start="10:00"),
       GRID=dict(f=[5, 13], sl=[15, 30, 50], start=["09:30", "11:00"]),
       notes="NIFTY 5 minutes from 10:00: EMA 9 crosses above EMA 20 = buy the ATM call; crosses below = the ATM put. Held until the "
             "opposite cross, profit or loss (which also starts the next trade); out at 15:15.")
def _(D, Q):
    a, b = D.ind("ema", 5, Q["f"]), D.ind("ema", 5, Q["sl"])
    with np.errstate(invalid="ignore"):
        up, dn = a > b, a < b
    exu, exd = sig_from(D, 5, dn), sig_from(D, 5, up)
    return [{"s": s, "m": m, "sig": exu if s > 0 else exd} for s, j, m in scan(D, 5, up, dn, Q["start"], "15:10")]


@strat("V328", "Daily Heikin Ashi side, squeeze momentum turn, Supertrend 5/1", "buy",
       P=dict(strike="sig", maxn=3, st_n=5, st_k=1.0, buf=15.0, n=200),
       GRID=dict(st_n=[10], st_k=[2.0, 3.0], buf=[5.0, 25.0], n=[50, 100]),
       fixed=("strike", "expiry"),
       notes="Yesterday's daily Heikin Ashi candle green = calls only today (red = puts). 5 minutes: NIFTY above the 200 EMA of "
             "highs and above a Supertrend(5,1) that was already green on the candle before (no trade on the candle that first "
             "crosses it); the Squeeze Momentum turns light green (positive and rising, after not being so) = buy when NIFTY trades "
             "above that Heikin Ashi candle's high (next candle). Its value depends only on the Keltner length (20); the video's "
             "Bollinger length of 34 changes only the squeeze dots, which the rule does not use. Out when the Supertrend turns (this "
             "always comes before a close 15 points beyond it) or when the squeeze value goes negative. Mirror for puts. One strike "
             "in the money, this week's expiry; next week's on the expiry day and the day before it.")
def _(D, Q):
    side = _daily_ha(D)
    if not side: return []
    B = D.bars(5); eh, el = D.ind("ema", 5, Q["n"], "h"), D.ind("ema", 5, Q["n"], "l"); line, dr = D.ind("st", 5, Q["st_n"], Q["st_k"])
    hao, hah, hal, hac = D.ind("ha", 5); sq = _today(D, _cont(5, ("sq", 20), _squeeze), 5); s = side; out = []
    with np.errstate(invalid="ignore"):
        exit_ = (dr * s < 0) | (s * (B.c - (line - s * Q["buf"])) < 0) | (s * sq < 0)
    ex = sig_from(D, 5, exit_)
    for j in range(1, B.n):
        e = int(B.e[j])
        if e > 355 or not (np.isfinite(B.c[j]) and np.isfinite(sq[j]) and np.isfinite(sq[j - 1])): continue
        light = s * sq[j] > 0 and s * (sq[j] - sq[j - 1]) > 0
        was = s * sq[j - 1] > 0 and (j < 2 or not np.isfinite(sq[j - 2]) or s * (sq[j - 1] - sq[j - 2]) > 0)
        band = (B.c[j] > eh[j]) if s > 0 else (B.c[j] < el[j])
        if light and not was and band and dr[j] == s and dr[j - 1] == s and s * (B.c[j] - line[j]) > 0:
            trig = hah[j] if s > 0 else hal[j]; m = touch_after(D, trig, s, e, e + 5)
            if m is not None: out.append(I(D, s, m, None, ref=trig, sig=ex, K=D.atm(m) - s * 50, e=1 if (D.is_exp or D.before_exp) else 0))
    return out


@strat("V331", "First-hour candle open / close levels, 15-minute close break", "buy",
       P=dict(strike="itm3", maxn=2, rr_t=2.0, wide=50.0),
       GRID=dict(rr_t=[1.0, 1.5, 3.0], wide=[30.0, 80.0]),
       notes="After 10:15, the first hour's candle body: upper = the higher of its open and close, lower = the other. A 15-minute close "
             "above the upper = buy a call 3 strikes in the money (deep ITM, as suggested); below the lower = the put. Stop: the "
             "opposite level - NIFTY touching it when the two levels are 50 points or more apart (the large gap; the size is our choice), "
             "only a 15-minute close beyond it when they are closer; target 2:1 (the trail after it is left out).")
def _(D, Q):
    c = candle(D, "09:15", 60)
    if c is None: return []
    up, lo = max(c["o"], c["c"]), min(c["o"], c["c"])
    if up - lo <= 0: return []
    B = D.bars(15); out = []; small = up - lo < Q["wide"]
    with np.errstate(invalid="ignore"): exu, exd = sig_from(D, 15, B.c < lo), sig_from(D, 15, B.c > up)

    def it(s, e, stop):
        if not small: return I(D, s, e, stop, rr=Q["rr_t"])
        r = float(D.Cf[e]); return I(D, s, e, None, tgt=r + s * Q["rr_t"] * abs(r - stop), sig=exu if s > 0 else exd)
    for j in range(4, B.n):
        e = int(B.e[j])
        if e > 355 or not np.isfinite(B.c[j]): continue
        if B.c[j] > up and (j == 4 or B.c[j - 1] <= up): out.append(it(1, e, lo))
        elif B.c[j] < lo and (j == 4 or B.c[j - 1] >= lo): out.append(it(-1, e, up))
    return out


def _closes_out(D, a, b, level, s):
    """first minute in [a, b] whose 1-minute NIFTY close is beyond level (s=1 above, -1 below) -> minute or None"""
    for m in range(a, min(b, 374) + 1):
        c = D.C[m]
        if np.isfinite(c) and s * (c - level) > 0: return m
    return None


@strat("V332-1", "60-minute range: first 1-minute close beyond, a big range, before noon", "buy",
       P=dict(maxn=1, tx="15:29", mins=60, big=0.5, last="12:00"),
       GRID=dict(mins=[30, 90], big=[0.3, 0.8], last=["11:00", "13:00"]),
       notes="Mark the high and low of 9:15-10:15. A 1-minute close above the high = buy the ATM call, below the low = the ATM put, only if "
             "the range is over 0.5% of the open and the close comes before 12:00. Stop: a 1-minute close beyond the opposite end; no "
             "target; out at 3:29 pm.")
def _(D, Q):
    a = Q["mins"]; hi, lo = hl(D, 0, a)
    if not (np.isfinite(hi) and (hi - lo) / D.open * 100 > Q["big"]): return []
    mu, md = _closes_out(D, a, T(Q["last"]) - 1, hi, 1), _closes_out(D, a, T(Q["last"]) - 1, lo, -1)      # the candle closing at 12:00:00 is the last
    if mu is None and md is None: return []
    s, m = (1, mu) if md is None or (mu is not None and mu <= md) else (-1, md)
    return [I(D, s, m, None, sig=close_beyond(D, lo if s > 0 else hi, s))]


@strat("V332-2", "30-minute range: break, back inside, then the same edge again", "buy",
       P=dict(maxn=1, tx="15:29", mins=30, small=0.5, within=60),
       GRID=dict(mins=[15, 45], small=[0.3, 0.8], within=[30, 120]),
       notes="Mark the high and low of 9:15-9:45; only if the range is 0.5% of the open or smaller. A 1-minute close beyond an edge, then a "
             "1-minute close back inside, then a 1-minute close beyond the same edge again within 60 minutes of the first break = enter "
             "that way (ATM call above, put below). Stop: a 1-minute close beyond the opposite end; no target; out at 3:29 pm.")
def _(D, Q):
    a = Q["mins"]; hi, lo = hl(D, 0, a)
    if not (np.isfinite(hi) and (hi - lo) / D.open * 100 <= Q["small"]): return []
    first = None; inside = False
    for m in range(a, 360):
        c = D.C[m]
        if not np.isfinite(c): continue
        if first is None:
            if c > hi: first = (1, m)
            elif c < lo: first = (-1, m)
            continue
        s, m1 = first; lv = hi if s > 0 else lo
        if m - m1 > Q["within"]: return []
        if not inside:
            if s * (c - lv) <= 0: inside = True
            continue
        if s * (c - lv) > 0: return [I(D, s, m, None, sig=close_beyond(D, lo if s > 0 else hi, s))]
    return []


@strat("V332-3", "5-minute range: failed break, then a close beyond the other edge, before noon", "buy",
       P=dict(maxn=1, tx="15:29", mins=5, last="12:00"),
       GRID=dict(mins=[15, 30], last=["11:00", "13:00"]),
       notes="Mark the high and low of 9:15-9:20. NIFTY closes (1 minute) beyond one edge, comes back inside, then a 1-minute close beyond "
             "the opposite edge before 12:00 = trade that way (ATM option). Stop: a 1-minute close back beyond the first edge; no target; "
             "out at 3:29 pm.")
def _(D, Q):
    a = Q["mins"]; hi, lo = hl(D, 0, a)
    if not np.isfinite(hi): return []
    first = None
    for m in range(a, T(Q["last"])):
        c = D.C[m]
        if not np.isfinite(c): continue
        if first is None:
            if c > hi: first = 1
            elif c < lo: first = -1
            continue
        s = -first
        if s * (c - (hi if s > 0 else lo)) > 0:
            return [I(D, s, m, None, sig=close_beyond(D, lo if s > 0 else hi, s))]
    return []


def _cost_after_half(D, Q, pos, m):
    """V333: once the first half has left, the stop of the other half is the price paid"""
    a, b = pos.legs[0], pos.legs[1]
    if a["open"] or not b["open"]: return None
    p = pos.price(1, m); return "back at cost" if p <= b["in"] else None


@strat("V333", "Change-in-OI imbalance side, buy the 0.3-delta option at its VWAP (Nitin Murarka)", "buy",
       P=dict(strike="sig", maxn=2, tx="15:15", at="11:00", width=3, dl=0.30, r1=1.5, tp2=32.0, maxr=20.0), manage=_cost_after_half,
       GRID=dict(at=["10:30", "12:00"], width=[2, 5], dl=[0.2, 0.4], r1=[1.0, 2.0], tp2=[20.0, 50.0], maxr=[15.0, 26.0]),
       fixed=("strike", "expiry"),
       notes="Centre strike = the ATM of the open (the 9:08 pre-open stands in). At 11:00, change in OI since the open at the centre and 3 "
             "strikes each side, calls vs puts: heavier call OI = buy puts, heavier put OI = calls (this week's OI). The option of that side "
             "nearest 0.3 delta (out of the money; next week's expiry on the expiry day and the day before it) must be above yesterday's "
             "last price at 11:00. It is bought when it trades back down to its own VWAP, or, when call and put OI both grew, when NIFTY "
             "comes back to its day average (VWAP stand-in); only while NIFTY is under that average for puts, above it for calls, never "
             "above Rs 100, and not when the day low is more than 20 points under the entry (15 is usual, 26 was too far). Stop 2 under "
             "its day low; half at 1:1.5, half at +32 points. Early exit: a 15-minute NIFTY close on the wrong side of its average, or "
             "the heavier OI side has changed at a 15-minute close. Once the first half has left, the other half's stop is the price paid.")
def _(D, Q):
    m0 = T(Q["at"]) - 1; K0 = D.atm(0); dc, dp = oi_change(D, m0, K0, Q["width"])
    if dc == dp: return []
    s = -1 if dc > dp else 1; ex = 1 if (D.is_exp or D.before_exp) else 0; K = by_delta(D, s, m0, Q["dl"], e=ex)
    if K is None: return []
    o = D.opt(s, K, ex); pv = D.opt_prev(s, K, ex, 1)
    if pv is not None and not o["cf"][m0] > E.last_val(pv["c"], 374): return []
    vw = opt_vwap(o); va = vwap_arr(D); both = dc > 0 and dp > 0; B = D.bars(15); out = []; near = D.H if s < 0 else D.L
    with np.errstate(invalid="ignore"): sg = sig_from(D, 15, s * (B.c - vwap_bars(D, 15)) < 0)
    for q in (int(x) for x in B.e):
        if q > m0 and not sg[q]:
            dc2, dp2 = oi_change(D, q, K0, Q["width"]); sg[q] = (dc2 - dp2) * (dc - dp) < 0
    for m in range(m0 + 1, 345):
        if not (np.isfinite(o["l"][m]) and np.isfinite(vw[m - 1]) and np.isfinite(o["cf"][m - 1])): continue
        if not s * (D.Cf[m - 1] - va[m - 1]) > 0: continue
        if (s * (near[m] - va[m - 1]) <= 0) if both else (o["l"][m] <= vw[m - 1] < o["cf"][m - 1]):
            ref = float(o["cf"][m] if both else vw[m - 1]); stop = float(np.nanmin(o["l"][: m + 1])) - 2
            if ref - stop <= 0 or ref > 100 or ref - (stop + 2) > Q["maxr"]: continue
            out.append(opt_intent(s, m, K, ex, stop=stop, tgt=ref + Q["r1"] * (ref - stop), ptgt2=ref + Q["tp2"], sig=sg))
            if len(out) >= 2: break
    return out


untestable("V336", "A monthly 30-delta iron condor with spread shifts across the series; multi-week, monthly chain not in the data.")


@strat("V340-1", "Close above the 50 EMA and the resistance cluster, 20/50/100/200 EMAs", "buy",
       P=dict(maxn=2, rr_t=2.0),
       GRID=dict(rr_t=[1.0, 1.5, 3.0]),
       notes="5 minutes: a close crossing above the highest of the 20 EMA, the 50 EMA, the 15-minute 20 EMA "
             "(last complete 15-minute candle) and the "
             "day's first 5-minute candle high (the cluster) = buy the call at that close; stop the candle's low; target the nearest of the "
             "5-minute 100 and 200 EMAs above the entry (the next EMA zone), or 1:2 when neither is above. Once NIFTY has gone "
             "20 points in favour the stop moves to cost and then trails under the low of the last complete 5-minute candle. Mirror for "
             "puts. (Booking most, not all, at the first hurdle is left out: the whole lot leaves there.)")
def _(D, Q):
    B = D.bars(5); e20, e50, e100, e200 = D.ind("ema", 5, 20), D.ind("ema", 5, 50), D.ind("ema", 5, 100), D.ind("ema", 5, 200); B15 = D.bars(15); e15 = D.ind("ema", 15, 20)
    if not np.isfinite(B.c[0]): return []
    oh, ol = B.h[0], B.l[0]; out = []; prev = {1: None, -1: None}

    def trail(s, j, e, c):
        """after 20 points in favour: exit when NIFTY trades beyond the last complete candle's low (high), never worse than cost"""
        sg = np.zeros(375, bool); fav, adv, lows = (D.H, D.L, B.l) if s > 0 else (D.L, D.H, B.h); ts = c; on = False
        for q in range(e + 2, 375):
            if np.isfinite(fav[q - 1]) and s * (fav[q - 1] - c) >= 20: on = True
            if not on: continue
            i = B.at(q - 1)
            if i > j and np.isfinite(lows[i]): ts = max(ts, lows[i]) if s > 0 else min(ts, lows[i])
            if np.isfinite(adv[q]) and s * (adv[q] - ts) < 0: sg[q] = True
        return sg
    for j in range(3, B.n):
        e = int(B.e[j]); k = B15.at(e)
        if e > 355 or not np.isfinite(B.c[j]) or k < 0 or not np.isfinite(e15[k]) or not np.isfinite(e50[j]): continue
        for s in (1, -1):
            lvl = max(e20[j], e50[j], e15[k], oh) if s > 0 else min(e20[j], e50[j], e15[k], ol); c = B.c[j]
            if prev[s] is not None and s * (c - lvl) > 0 and s * (B.c[j - 1] - prev[s]) <= 0:
                stop = B.l[j] if s > 0 else B.h[j]
                zs = [z for z in (e100[j], e200[j]) if np.isfinite(z) and s * (z - c) > 0]
                tg = (min(zs) if s > 0 else max(zs)) if zs else c + s * Q["rr_t"] * abs(c - stop)
                if abs(c - stop) > 0: out.append(I(D, s, e, stop, tgt=tg, ibe=20.0 / abs(c - stop), sig=trail(s, j, e, c)))
            prev[s] = lvl
    return sorted(out, key=lambda x: x["m"])


untestable("V341", "A next-month strangle entered mid-month and held about two weeks; multi-week, monthly chain not in the data.")


@strat("V342", "First 5-minute candle break within half an hour (Bank Nifty rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=1, within=30, min_sl=32.0, gap_cap=0.7, big=0.5, idle=20, move=15.0),
       GRID=dict(within=[15, 60], min_sl=[20.0, 45.0], gap_cap=[0.4, 99.0], big=[0.4, 0.7], idle=[15], move=[8.0, 25.0]),
       fixed=("strike", "expiry"),
       notes="Taught on Bank Nifty (stop at least 70-80 points, skip a 300-400 point gap); NIFTY here with 32 points and 0.7%. The first "
             "5-minute candle's high breaks within 30 minutes = buy the call (low = the put); stop the candle's other end (its close "
             "when the candle is bigger than 0.5% of the open, the video's 250 Bank Nifty points), but at least 32 points away. If NIFTY "
             "has not gone 15 points in favour (our size for 'does not move') within 20 minutes, out. No target is given: else out at "
             "15:15 (targets in versions). At the money, one strike in the money on the expiry day and the day before it.")
def _(D, Q):
    if np.isfinite(D.gap) and abs(D.gap) > Q["gap_cap"]: return []
    c = candle(D, "09:15", 5)
    if c is None: return []
    b = first_break(D, c["h"], c["l"], 5, 4 + Q["within"], mode="touch")
    if not b: return []
    s, m = b; ref = c["h"] if s > 0 else c["l"]; stop = c["l"] if s > 0 else c["h"]
    if c["h"] - c["l"] > Q["big"] * D.open / 100: stop = c["c"]
    if abs(ref - stop) < Q["min_sl"]: stop = ref - s * Q["min_sl"]
    sg = np.zeros(375, bool); q = min(m + Q["idle"], 374); w = s * ((D.H if s > 0 else D.L)[m + 1: q + 1] - ref); w = w[np.isfinite(w)]
    if len(w) and w.max() < Q["move"]: sg[q] = True
    return [I(D, s, m, stop, ref=ref, sig=sg, K=D.atm(m) - s * 50 if (D.is_exp or D.before_exp) else D.atm(m), e=0)]


untestable("V354", "Quarterly LEAP options sold on a daily Bollinger signal and held until the opposite signal; multi-month, not in the data.")
untestable("V356", "The buy zone is where 0.5 and 0.38 Fibonacci levels of two hand-picked swings overlap; which swings is a judgement.")
untestable("V357", "The buy level is the middle of a hand-picked swing's 0.5 Fibonacci level and a chosen round number; a judgement.")
untestable("V369", "A multi-expiry straddle with far wings opened on expiry day and held to the next Tuesday; multi-day.")


@strat("V370", "Rs 100 premium momentum scalp, 6-point stop, loss-recovery target", "buy",
       P=dict(strike="sig", maxn=10, tx="12:45", lvl=100.0, sl=6.0, tp=20.0),
       GRID=dict(lvl=[60.0, 150.0], sl=[4.0, 10.0], tp=[12.0, 30.0]),
       fixed=("strike", "expiry", "pstop", "ptgt", "trail", "be", "hold", "t0", "t1", "side", "trend", "vix_max", "vix_min"),
       notes="Any call or put of this week's expiry whose 1-minute close crosses up through Rs 100 is bought at once (one position at a "
             "time); stop 6 points, target 20; after a stop the next target is 20 plus the points lost so far (the recovery rule). The "
             "day ends after a target (the Rs 500 cap on 25 quantity) or when one more stop would take the loss past 40 points (Rs 1,000 "
             "on 25). No new trades after 12:45; anything open is closed at 12:45. (The signal follows each trade's stop and "
             "target to place the next one, so versions do not change those exits or skip trades.)")
def _(D, Q):
    opts = []
    for s in (1, -1):
        for K in D.strikes():
            o = D.opt(s, K, 0)
            if o is not None: opts.append((s, K, o))
    out = []; m = 1; owed = 0.0; end = T("12:45") - 1; lv = Q["lvl"]
    while m < end and owed + Q["sl"] <= 40.0:
        hit = None
        for s, K, o in opts:
            c0, c1 = o["cf"][m - 1], o["c"][m]
            if np.isfinite(c0) and np.isfinite(c1) and c0 < lv <= c1: hit = (s, K, o); break
        if hit is None: m += 1; continue
        s, K, o = hit; tg = Q["tp"] + owed; out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=tg, end_on_tgt=True))
        q0 = next((q for q in range(m + 1, min(m + 4, 375)) if np.isfinite(o["o"][q]) or np.isfinite(o["c"][q])), None)
        if q0 is None: m += 1; continue
        px = (o["o"][q0] if np.isfinite(o["o"][q0]) else o["c"][q0]) + E.HSP[0]; x = None; won = False
        for q in range(q0, end + 1):
            if np.isfinite(o["l"][q]) and o["l"][q] <= px - Q["sl"]: x = q; owed += Q["sl"]; break
            if np.isfinite(o["h"][q]) and o["h"][q] >= px + tg + 0.05: won = True; break
        if x is None or won: break
        m = x + 1
    return out


@strat("V372-1", "Higher low after the first fall, buy the breakout (PhyZan swing 1)", "buy",
       P=dict(maxn=1, start="09:45", fall=0.4, k=2, hl_min=10.0, rr_t=3.0, last="14:30"),
       GRID=dict(fall=[0.25, 0.6], k=[1, 3], hl_min=[5.0, 20.0], rr_t=[2.0, 4.0], last=["12:00"]),
       notes="Nothing before 9:45. If NIFTY's low by 9:45 is at least 0.4% under the open (a big first fall), the support follows each new "
             "low; once a 5-minute swing low (above the 2 candles each side) forms at least 10 points above that low (the higher low; "
             "an equal low is not valid, the 10 points are our choice), a close above the "
             "highest high between the low and the higher low = buy the call; stop 1 under the higher low; target 1:3. Calls only. "
             "Until 2:30 pm.")
def _(D, Q):
    a = T(Q["start"]); hi0, lo0 = hl(D, 0, a)
    if not np.isfinite(hi0): return []
    if (1 - lo0 / D.open) * 100 < Q["fall"]: return []
    B = D.bars(5); k = Q["k"]; seg = B.l; ext = None; j_ext = None; arm = None
    for i in range(B.n):
        e = int(B.e[i])
        if not np.isfinite(B.c[i]): continue
        if ext is None or seg[i] < ext:
            ext, j_ext, arm = seg[i], i, None; continue
        if e < a or e > T(Q["last"]): continue
        if arm is None and _swing(seg, i, k, False) and i - k > j_ext and seg[i - k] - ext >= Q["hl_min"]:
            j = i - k; arm = (np.nanmax(B.h[j_ext: j + 1]), seg[j])
        if arm is not None and B.c[i] > arm[0]: return [I(D, 1, e, arm[1] - 1, rr=Q["rr_t"])]
    return []


@strat("V373", "Gap against the trend, first candle in the trend's colour, break (Bank Nifty rule on NIFTY)", "buy",
       P=dict(maxn=1, gmin=0.6, gmax=1.2, tp=40.0, sl=30.0, trend_n=20, wait=30, near=0.15),
       GRID=dict(gmin=[0.4, 0.8], gmax=[2.0], tp=[30.0, 60.0], sl=[20.0, 45.0], trend_n=[10, 50], wait=[10, 60], near=[0.0, 0.3]),
       notes="Taught on Bank Nifty (a 300-500 point gap, 70-100 points taken, 60-70 stop); NIFTY here. Uptrend = yesterday's close above "
             "its 20-day average. A gap down of 0.6% to 1.2% and a green first 5-minute candle = buy the call when its high trades (within "
             "30 minutes); stop 30 points; target 40. A gap up in a downtrend with a red first candle mirrors it (put). No "
             "trade when that high (low) is within 0.15% of yesterday's close or of a round figure (a multiple of 250, for the video's "
             "500 on Bank Nifty); both sizes are our choice.")
def _(D, Q):
    g = D.gap; ma = daily_ind(D, "sma", Q["trend_n"])
    if not (np.isfinite(g) and np.isfinite(ma) and Q["gmin"] <= abs(g) <= Q["gmax"]): return []
    c = candle(D, "09:15", 5)
    if c is None: return []
    if g < 0 and D.PC > ma and c["c"] > c["o"]: s = 1
    elif g > 0 and D.PC < ma and c["c"] < c["o"]: s = -1
    else: return []
    trig = c["h"] if s > 0 else c["l"]
    if min(abs(trig - D.PC), abs(trig - round(trig / 250) * 250)) < Q["near"] * D.open / 100: return []
    m = touch_after(D, trig, s, 4, 4 + Q["wait"])
    if m is None: return []
    return [I(D, s, m, trig - s * Q["sl"], pts=Q["tp"], ref=trig)]


untestable("V375", "A monthly iron fly held from the 2nd to the 20th of the month with date-based adjustments; multi-week, monthly chain not in the data.")
untestable("V376-1", "The dip-buy zone (24,800-24,912) is one day's hand-drawn level; no rule sets it on other days.")
untestable("V377", "Needs advance/decline, bank / IT / oil-and-gas sector moves and most-active option lists; breadth and sector data are not in the data.")


@strat("V381", "22 MA support on the 2nd out-of-the-money option's chart, ADX over 20", "buy",
       P=dict(strike="sig", maxn=2, tx="15:15", n=22, adx_min=20, r1=2.0, r2=3.0, off=2),
       GRID=dict(n=[15, 30], adx_min=[15, 25], r1=[1.0, 1.5], r2=[2.0, 4.0], off=[1, 3]),
       fixed=("strike", "expiry"),
       notes="5-minute candles of the second out-of-the-money call (2 strikes above the ATM of the open) and put (2 below), warmed up with "
             "the previous day: ADX(14) over 20, the 22-period average rising, and a candle whose low reaches the average and closes above "
             "it (the support) = a buy-stop at that candle's high, valid for the next candle; every "
             "such candle of the day counts, at most 2 trades; stop under its low; half at 1:2, half at 1:3.")
def _(D, Q):
    K0 = D.atm(0); out = []
    for s in (1, -1):
        K = K0 + s * 50 * Q["off"]; h = opt_hist_bars(D, s, K, 0, 5)
        if h is None: continue
        c, hh, ll, oo, n = h; off = len(c) - n; ma = E.sma(c, Q["n"]); ax = E.adx(hh, ll, c, 14)[0]
        for j in range(1, n):
            i = off + j; e = min(j * 5 + 4, 374)
            if e > 345 or not (np.isfinite(c[i]) and np.isfinite(ma[i]) and np.isfinite(ma[i - 1]) and np.isfinite(ax[i])): continue
            if ax[i] > Q["adx_min"] and ma[i] > ma[i - 1] and ll[i] <= ma[i] < c[i]:
                lv = float(hh[i]); stop = float(ll[i]) - 0.05; R = lv - stop
                if R <= 0: continue
                out.append(buy_stop_intent(s, e, K, 0, lv, e + 6, stop, lv + Q["r1"] * R, ptgt2=lv + Q["r2"] * R))
    return sorted(out, key=lambda x: x["m"])


untestable("V383", "The buy level is the middle of two 50% Fibonacci zones of hand-picked full and internal swings; a judgement.")


@strat("V386-1", "Opening direction: the 9:25 candle against VWAP (futures rule, options bought)", "buy",
       P=dict(maxn=1, exit_tf=5),
       GRID=dict(exit_tf=[3, 15]),
       notes="NIFTY's 9:25-9:30 five-minute candle closing above the day average (VWAP stand-in: NIFTY has no volume) = buy the ATM call at "
             "its close; below = the put. Out when a 5-minute candle closes back across the average (the VWAP trail), else at 3:15 pm.")
def _(D, Q):
    m = T("09:30") - 1; vw = vwap_arr(D)
    if not (np.isfinite(D.Cf[m]) and np.isfinite(vw[m])) or D.Cf[m] == vw[m]: return []
    s = 1 if D.Cf[m] > vw[m] else -1; tf = Q["exit_tf"]; B = D.bars(tf); vb = vwap_bars(D, tf)
    with np.errstate(invalid="ignore"):
        ex = sig_from(D, tf, (B.c < vb) if s > 0 else (B.c > vb))
    return [I(D, s, m, None, sig=ex)]


@strat("V386-2", "First reversal through VWAP after the 9:25 candle (futures rule, options bought)", "buy",
       P=dict(maxn=1, tf=5),
       GRID=dict(tf=[3, 15]),
       notes="If the 9:25 candle closes above the day average (VWAP stand-in), the first later 5-minute candle closing below it = buy the "
             "put at that close (mirror: calls). Out on a 5-minute close back across the average, else at 3:15 pm.")
def _(D, Q):
    m0 = T("09:30") - 1; vw = vwap_arr(D)
    if not (np.isfinite(D.Cf[m0]) and np.isfinite(vw[m0])) or D.Cf[m0] == vw[m0]: return []
    s = -1 if D.Cf[m0] > vw[m0] else 1; tf = Q["tf"]; B = D.bars(tf); vb = vwap_bars(D, tf)
    with np.errstate(invalid="ignore"):
        ex = sig_from(D, tf, (B.c < vb) if s > 0 else (B.c > vb))
    for j in range(B.n):
        e = int(B.e[j])
        if e <= m0 or e > 355 or not (np.isfinite(B.c[j]) and np.isfinite(vb[j])): continue
        if s * (B.c[j] - vb[j]) > 0: return [I(D, s, e, None, sig=ex)]
    return []


@strat("V386-3", "Mean reversion 0.5% away from VWAP (futures rule, options bought)", "buy",
       P=dict(maxn=3, dist=0.5, start="09:30"),
       GRID=dict(dist=[0.3, 0.75, 1.0], start=["09:15", "10:00"]),
       notes="After the open (from 9:30): a 5-minute close at least 0.5% under the day average (VWAP stand-in) = buy the ATM call; 0.5% "
             "above = the put. Out when a 1-minute close is back at the average; stop 0.5% of NIFTY beyond the entry.")
def _(D, Q):
    B = D.bars(5); vb = vwap_bars(D, 5); vw = vwap_arr(D); out = []
    with np.errstate(invalid="ignore"):
        exu, exd = D.C >= vw, D.C <= vw
    for j in range(B.n):
        e = int(B.e[j])
        if e < T(Q["start"]) or e > 355 or not (np.isfinite(B.c[j]) and np.isfinite(vb[j])): continue
        d = (B.c[j] / vb[j] - 1) * 100
        if abs(d) >= Q["dist"]:
            s = -1 if d > 0 else 1; c = float(B.c[j])
            out.append(I(D, s, e, c * (1 - s * Q["dist"] / 100), sig=exu if s > 0 else exd))
    return out


untestable("V388", "A Bank Nifty monthly long strangle held for days after the monthly expiry; multi-day, monthly chain not in the data.")


@strat("V391", "Gap over 50 points: first 15-minute candle close break", "buy",
       P=dict(strike="itm1", maxn=1, gap_pts=50.0, rr_t=1.5, max_rng=120.0),
       GRID=dict(gap_pts=[30.0, 80.0], rr_t=[1.0, 2.0], max_rng=[80.0, 999.0]),
       notes="Only when NIFTY opens more than 50 points away from yesterday's close. A 15-minute close above the first 15-minute candle's "
             "high = buy the call at the next candle (one strike in the money); below its low = the put; stop the other end of the first "
             "candle; target 1.5x the stop. Skipped when the first candle is over 120 points (the too-wide case).")
def _(D, Q):
    if not (np.isfinite(D.open) and abs(D.open - D.PC) > Q["gap_pts"]): return []
    c = candle(D, "09:15", 15)
    if c is None or c["h"] - c["l"] > Q["max_rng"]: return []
    r = first_break(D, c["h"], c["l"], c["e"] + 1, 355, tf=15, mode="close")
    if not r: return []
    s, m = r; return [I(D, s, m, c["l"] if s > 0 else c["h"], rr=Q["rr_t"])]


@strat("V395", "3:20 pm ATM call plus put buy on expiry day", "hedged",
       P=dict(maxn=1, days="exp_only", tx="15:29", at="15:20", ct=1.0),
       GRID=dict(at=["15:00", "15:10", "15:25"], ct=[0.5, 2.0]),
       notes="Expiry day: the ATM strike from NIFTY at 3:15 pm (or the entry time, if earlier); buy that call and put at 3:20 pm; sell "
             "both when their combined value has doubled (1:2), else at the 3:29 pm price. No stop.")
def _(D, Q):
    m = T(Q["at"]) - 1; K = D.atm(min(T("15:15"), T(Q["at"])) - 1)
    return [legs_intent(m, [(1, K, 1), (-1, K, 1)], comb_tgt=Q["ct"])]


untestable("V397-2", "The entry needs a pullback to a hand-picked swing's 0.5 Fibonacci level at a round number; a judgement.")
untestable("V400", "A double calendar of mid-month and monthly options rolled each week; multi-week, monthly chain not in the data.")


@strat("V403", "9:30 change in OI: sell the ATM option of the heavier side", "sell",
       P=dict(maxn=1, tx="15:00", at="09:30", width=2, stop=0.5),
       GRID=dict(at=["09:45", "10:00"], width=[1, 4], stop=[0.3, 0.7, 1.0]),
       notes="At 9:30, change in OI since the open of the ATM and the first two OTM calls vs the ATM and first two OTM puts. Sell the ATM "
             "option of the side with the larger sum (more call OI added = sell the call) at market; stop 50% above the sale; no target; "
             "out at 3:00 pm. One trade a day. The expiry-day far hedge (700 points out; it only cut the margin) is left out: the recorded "
             "strikes reach about 500 points from the money.")
def _(D, Q):
    m = T(Q["at"]) - 1; K = D.atm(m); dc = dp = 0.0
    for j in range(Q["width"] + 1):
        for cp in (1, -1):
            o = D.opt(cp, K + cp * 50 * j, 0)
            if o is None: continue
            a, b = first_oi(o, m), E.last_val(o["oi"], m)
            if np.isfinite(a) and np.isfinite(b):
                if cp > 0: dc += b - a
                else: dp += b - a
    if dc == dp: return []
    cp = 1 if dc > dp else -1
    return [legs_intent(m, [(cp, K, -1)], leg_stop=Q["stop"], dir=-cp)]


untestable("V405", "Options sold on 15-minute Heikin Ashi channel signals and held until the 34 channel is tested, often for days; multi-day.")


@strat("V408-1", "Daily Heikin Ashi side, 5-minute MACD 8/21/8 cross above the 21 EMA band (Animesh K)", "buy",
       P=dict(strike="itm1", maxn=10, tx="15:25", f=8, s_=21, g=8, rr_t=2.0, big=2.0),
       GRID=dict(f=[12], s_=[26], g=[9], rr_t=[1.0, 1.5], big=[1.5, 3.0]),
       notes="Yesterday's daily Heikin Ashi candle green = calls only (red = puts). 5 minutes from 9:25: the MACD (8,21,8) line crosses "
             "above its signal and the candle closes above the band of two 21 EMAs (of highs and of lows) = a break of that candle's high "
             "(next candle) is bought; stop the lower band (21 EMA of lows) at the signal, or the middle of the signal candle when it "
             "is very big (over 2x the 14-candle average range before it; the size is our choice); target 1:2, stop to cost at 1:1. No trade inside "
             "the band. Trades are not capped, as taught (10 a day is only a technical limit). Out by 3:25 pm.")
def _(D, Q):
    s = _daily_ha(D)
    if not s: return []
    B = D.bars(5); mc, sg, _h = D.ind("macd", 5, Q["f"], Q["s_"], Q["g"]); eh, el = D.ind("ema", 5, 21, "h"), D.ind("ema", 5, 21, "l"); at = D.ind("atr", 5, 14); out = []
    for j in range(2, B.n):
        e = int(B.e[j])
        if e < 10 or e > 355 or not (np.isfinite(B.c[j]) and np.isfinite(sg[j - 1]) and np.isfinite(el[j])): continue
        if s * (mc[j] - sg[j]) > 0 and s * (mc[j - 1] - sg[j - 1]) <= 0 and ((s > 0 and B.c[j] > eh[j]) or (s < 0 and B.c[j] < el[j])):
            trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, e + 5)
            if m is None: continue
            stop = el[j] if s > 0 else eh[j]
            if np.isfinite(at[j - 1]) and rng(B, j) > Q["big"] * at[j - 1]: stop = (B.h[j] + B.l[j]) / 2
            if s * (trig - stop) > 0: out.append(I(D, s, m, stop, rr=Q["rr_t"], ref=trig, ibe=1.0))
    return out


@strat("V408-2", "1-minute MACD 8/21/8 scalp in two windows with the daily Heikin Ashi side (Animesh K)", "buy",
       P=dict(strike="itm1", maxn=4, tx="15:25", rr_t=1.5, below0=0, zl=1.0),
       GRID=dict(rr_t=[1.0, 2.0], below0=[1], zl=[0.5, 2.0]),
       notes="Yesterday's daily Heikin Ashi candle sets the side. 1-minute candles, 9:30-11:00 and 2:00-3:20 pm (out at 3:25 pm): "
             "after the MACD (8,21,8) buy cross (sell cross for puts) buy when the crossing candle's high (low) breaks within the "
             "next two candles, else no trade; stop the low of the candle before the crossing one; target 1:1.5. (The cross under "
             "the zero line is preferred, not required.) Crosses within 1 point of the zero line are skipped (the zero-line cut; the "
             "width is our choice). The band is optional and left out.")
def _(D, Q):
    s = _daily_ha(D)
    if not s: return []
    mc, sg, _h = D.ind("macd", 1, 8, 21, 8); out = []
    for m in range(1, 370):
        if not ((T("09:30") <= m <= T("11:00")) or (T("14:00") <= m <= T("15:20"))): continue
        if not (np.isfinite(mc[m]) and np.isfinite(sg[m - 1]) and np.isfinite(D.C[m])): continue
        if s * (mc[m] - sg[m]) > 0 and s * (mc[m - 1] - sg[m - 1]) <= 0 and (not Q["below0"] or s * mc[m] < 0) and abs(mc[m]) >= Q["zl"]:
            stop = D.L[m - 1] if s > 0 else D.H[m - 1]
            trig = float(D.H[m] if s > 0 else D.L[m]); q = touch_after(D, trig, s, m, m + 2)
            if q is None or s * (D.Cf[q] - stop) < 2: continue                  # back at the stop within the same minute
            past = s * (D.Cf[q] - trig) + 1 > Q["rr_t"] * abs(trig - stop)       # the minute ran past the target: 1:1.5 from the price itself
            out.append(I(D, s, q, stop, rr=Q["rr_t"], ref=None if past else trig))
    return out


untestable("V410", "A monthly put and call ratio spread held to near expiry; multi-week, monthly chain not in the data.")
untestable("V414", "A monthly 1-by-4 strangle held for months; multi-week, monthly chain not in the data.")
untestable("V416", "Needs the NIFTY 50 gainers / losers with open = low (high) and their stock options.")


@strat("V421", "15-minute opening range break with VWAP, two windows", "buy",
       P=dict(maxn=2, rr_t=2.0, wick=0.2),
       GRID=dict(rr_t=[1.0, 1.5, 3.0], wick=[0.1, 0.35]),
       notes="Mark the 9:15-9:30 high and low. From 9:30 to 11:00, a 5-minute candle closing above the range high with "
             "NIFTY above the day average (VWAP stand-in) = buy the call when its high trades in the next candle; stop under its low; "
             "target 1:2. From 1:30 to 3:00 pm the same break of the same morning range counts only with a strong close (upper wick at "
             "most 20% of the candle; the size is our choice) and is bought at once at that close. Puts mirror below the low and the "
             "average (lower wick). At most 2 trades a day.")
def _(D, Q):
    hi, lo = hl(D, 0, 15)
    if not np.isfinite(hi): return []
    B = D.bars(5); vb = vwap_bars(D, 5); out = []
    for j in range(3, B.n):
        e = int(B.e[j])
        am = T("09:30") <= e <= T("11:00"); pm = T("13:30") <= e <= T("15:00")
        if not np.isfinite(B.c[j]) or not (am or pm): continue
        for s in (1, -1):
            if (s > 0 and B.c[j] > hi and B.c[j] > vb[j]) or (s < 0 and B.c[j] < lo and B.c[j] < vb[j]):
                stop, trig = (B.l[j], B.h[j]) if s > 0 else (B.h[j], B.l[j])
                if pm:
                    if rng(B, j) > 0 and s * (trig - B.c[j]) <= Q["wick"] * rng(B, j): out.append(I(D, s, e, stop, rr=Q["rr_t"]))
                    continue
                m = touch_after(D, trig, s, e, e + 5)
                if m is not None: out.append(I(D, s, m, stop, rr=Q["rr_t"], ref=trig))
    return sorted(out, key=lambda x: x["m"])


@strat("V423", "30-minute range sweep, then a fair value gap the other way", "buy",
       P=dict(maxn=2, rr_t=2.0, mins=30),
       GRID=dict(rr_t=[1.0, 3.0], mins=[15, 60]),
       notes="Mark the 9:15-9:45 high and low. On 5 minutes, once NIFTY trades above the high (the sweep), a three-candle fair value gap "
             "downward (the first candle's low above the third's high) completing back under the high = buy the put at that close; stop "
             "1 above the sweep's high; target 1:2. The mirror at the low gives calls.")
def _(D, Q):
    a = Q["mins"]; hi, lo = hl(D, 0, a)
    if not np.isfinite(hi): return []
    B = D.bars(5); out = []
    for s, lv in ((-1, hi), (1, lo)):
        swept = None
        for j in range(2, B.n):
            e = int(B.e[j])
            if e < a or e > 355 or not np.isfinite(B.c[j]): continue
            if swept is None:
                if (s < 0 and B.h[j] > lv) or (s > 0 and B.l[j] < lv): swept = (j, B.h[j] if s < 0 else B.l[j])
                continue
            ext = max(swept[1], B.h[j]) if s < 0 else min(swept[1], B.l[j]); swept = (swept[0], ext)
            fvg = (B.l[j - 2] > B.h[j]) if s < 0 else (B.h[j - 2] < B.l[j])
            if j - 2 >= swept[0] and fvg and s * (B.c[j] - lv) > 0 * s and ((s < 0 and B.c[j] < lv) or (s > 0 and B.c[j] > lv)):
                out.append(I(D, s, e, ext + 1 if s < 0 else ext - 1, rr=Q["rr_t"])); break
    return sorted(out, key=lambda x: x["m"])




@strat("V430", "9:30 opening range: close beyond with a buffer, retest and hold (Make-or-Break)", "buy",
       P=dict(maxn=2, buf=5.0, inval=5.0, rr_t=2.0, near=5.0, vw=1, pdx=1, max_w=150.0),
       GRID=dict(buf=[2.0, 10.0], inval=[2.0, 10.0], rr_t=[1.0, 3.0], near=[2.0, 10.0], vw=[0], pdx=[0], max_w=[100.0, 999.0]),
       notes="Mark the 9:15-9:30 high and low. A 5-minute close more than 5 points above the high, then a later candle that comes back to "
             "within 5 points of the high and closes above it (the retest holds); that candle or the next green one closing above the high "
             "confirms it = buy the call at that close; stop 5 points under the high "
             "(the video's 26,095 under 26,100); target 1:2. A close back inside cancels. Puts mirror under the low (a red "
             "candle confirms). Filters: calls only above the day average (VWAP stand-in), puts only below; no trade when yesterday's "
             "high (low) lies between the entry and the 1:2 target - after such a skip a new retest is needed; no trade on a day whose "
             "range is wider than 150 points (our choice). At most two a day.")
def _(D, Q):
    hi, lo = hl(D, 0, 15)
    if not np.isfinite(hi) or hi - lo > Q["max_w"]: return []
    B = D.bars(5); vb = vwap_bars(D, 5); out = []; brk = {1: False, -1: False}; rt = {1: False, -1: False}
    for j in range(3, B.n):
        e = int(B.e[j])
        if not np.isfinite(B.c[j]) or e > 355: continue
        for s, lv in ((1, hi), (-1, lo)):
            c = float(B.c[j])
            if not brk[s]:
                if s * (c - lv) > Q["buf"]: brk[s] = True; rt[s] = False
                continue
            if s * (c - lv) <= 0: brk[s] = False; continue
            if (s > 0 and B.l[j] <= lv + Q["near"]) or (s < 0 and B.h[j] >= lv - Q["near"]): rt[s] = True
            if rt[s] and s * (c - B.o[j]) > 0:
                stop = lv - s * Q["inval"]; tg = c + s * Q["rr_t"] * abs(c - stop); y = D.PH if s > 0 else D.PL; rt[s] = False
                if (Q["vw"] and not s * (c - vb[j]) > 0) or (Q["pdx"] and s * (y - c) > 0 and s * (tg - y) > 0): continue
                out.append(I(D, s, e, stop, rr=Q["rr_t"])); brk[s] = False
    return sorted(out, key=lambda x: x["m"])


@strat("V435", "Supertrend + RSI 70 + pivot R1 + close outside the Bollinger band (DD Nifty)", "buy",
       P=dict(maxn=3, rsi_hi=70, st_n=10, st_k=3.0, bb_k=2.0),
       GRID=dict(rsi_hi=[60, 75], st_n=[7, 14], st_k=[2.0, 4.0], bb_k=[1.5, 2.5]),
       notes="5 minutes: NIFTY above a green Supertrend(10,3), RSI(14) over 70, above yesterday's classic pivot R1 and closing outside the "
             "upper Bollinger band (20, 2) = buy the call when NIFTY trades above that candle's high in the next candle (each candle where "
             "all four hold sets its own trigger); the Supertrend line is the stop and "
             "the trailing exit (out when it turns). Puts mirror (under a red Supertrend, RSI under 30, under S1, outside the lower band).")
def _(D, Q):
    B = D.bars(5); line, dr = D.ind("st", 5, Q["st_n"], Q["st_k"]); rs = D.ind("rsi", 5, 14); bl, bm, bu = D.ind("bb", 5, 20, Q["bb_k"]); pv = pivots(D)
    exu, exd = sig_from(D, 5, dr < 0), sig_from(D, 5, dr > 0)
    with np.errstate(invalid="ignore"):
        up = (dr > 0) & (B.c > line) & (rs > Q["rsi_hi"]) & (B.c > pv["R1"]) & (B.c > bu)
        dn = (dr < 0) & (B.c < line) & (rs < 100 - Q["rsi_hi"]) & (B.c < pv["S1"]) & (B.c < bl)
    out = []
    for s, j, m in scan(D, 5, up, dn, "09:15", "15:00", edge=False):
        trig = B.h[j] if s > 0 else B.l[j]; m2 = touch_after(D, trig, s, m, m + 5)
        if m2 is not None: out.append(I(D, s, m2, line[j], ref=trig, sig=exu if s > 0 else exd))
    return out


def _rsi_ma(o, h, l, c):
    r = E.rsi(c, 14); return r, E.sma(r, 20)


def _rsi_apart(D, Q, pos, m):
    """V436: +30% is taken only while the last complete 15-minute candle no longer agrees with the trade"""
    if not pos.price(0, m) >= pos.legs[0]["in"] * (1 + Q["part"]): return None
    r, a = (_today(D, x, 15) for x in _cont(15, ("rsima",), _rsi_ma)); k = D.bars(15).at(m)
    return "30% taken, the charts disagree" if k >= 0 and pos.s * (r[k] - a[k]) < 0 else None


@strat("V436", "RSI above its 20 MA on 15 and 5 minutes, a Rs 60-100 option (Roshan)", "buy",
       P=dict(strike="sig", maxn=1, tx="11:30", part=0.30, most=1.0, lo=60.0, hi=100.0, last="11:00"), manage=_rsi_apart,
       GRID=dict(lo=[40.0, 80.0], hi=[80.0, 150.0], last=["10:00", "12:00"]),
       fixed=("strike", "expiry"),
       notes="RSI(14) above its 20-period average on both the 15-minute (last complete candle) and the 5-minute chart = buy a call; "
             "below on both = a put; the option is the round-100 strike priced Rs 60-100 (nearest Rs 80). The first 5-minute close "
             "to 11:00 at which both agree and such a strike exists. Out when the 5-minute RSI crosses back through its average, at "
             "+30% while the 15-minute chart disagrees, at +100% while both agree, or at 11:30. One trade a day.")
def _(D, Q):
    r5, m5 = (_today(D, x, 5) for x in _cont(5, ("rsima",), _rsi_ma)); r15, m15 = (_today(D, x, 15) for x in _cont(15, ("rsima",), _rsi_ma))
    B = D.bars(5); B15 = D.bars(15); p15r = np.asarray(_cont(15, ("rsima",), _rsi_ma)[0][D.ix - 1], float); p15m = np.asarray(_cont(15, ("rsima",), _rsi_ma)[1][D.ix - 1], float)
    ok = np.isfinite(p15r) & np.isfinite(p15m); y15 = (p15r[ok][-1], p15m[ok][-1]) if ok.any() else (NAN, NAN)
    for j in range(B.n):
        e = int(B.e[j])
        if e > T(Q["last"]) or not (np.isfinite(r5[j]) and np.isfinite(m5[j])): continue
        k = B15.at(e); a, b = (r15[k], m15[k]) if k >= 0 else y15
        if not (np.isfinite(a) and np.isfinite(b)): continue
        s = 1 if (r5[j] > m5[j] and a > b) else (-1 if (r5[j] < m5[j] and a < b) else 0)
        if s:
            cand = []
            for K in D.strikes():
                if K % 100: continue
                o = D.opt(s, K, 0)
                if o is None: continue
                p = o["cf"][e]
                if np.isfinite(p) and Q["lo"] <= p <= Q["hi"]: cand.append((abs(p - (Q["lo"] + Q["hi"]) / 2), K))
            if cand:
                K = min(cand)[1]
                with np.errstate(invalid="ignore"):
                    ex = sig_from(D, 5, (r5 < m5) if s > 0 else (r5 > m5))
                return [opt_intent(s, e, K, 0, sig=ex, ptgt_x=Q["most"])]
    return []


@strat("V437", "5-minute EMA 9/26 crossover, ATM call", "buy",
       P=dict(strike="atm", side="call", maxn=5, f=9, sl=26),
       GRID=dict(f=[5, 13], sl=[21, 50]),
       notes="NIFTY 5 minutes: EMA 9 crosses above EMA 26 on a candle close (the day's first candle counts only if EMA 9 ended yesterday "
             "on the other side) = buy the ATM weekly call; out when EMA 9 crosses back below "
             "EMA 26 (the optional 50% stop of the demo is not a rule). Calls only; puts on the cross down are a version. Out at 15:15.")
def _(D, Q):
    a, b = D.ind("ema", 5, Q["f"]), D.ind("ema", 5, Q["sl"])
    with np.errstate(invalid="ignore"):
        up, dn = a > b, a < b
    exu, exd = sig_from(D, 5, dn), sig_from(D, 5, up)
    ya, yb = D.ind_prev("ema", 5, Q["f"]), D.ind_prev("ema", 5, Q["sl"]); k = np.flatnonzero(np.isfinite(ya) & np.isfinite(yb))
    y = np.sign(ya[k[-1]] - yb[k[-1]]) if len(k) else 0; fin = np.flatnonzero(np.isfinite(D.bars(5).c)); j0 = int(fin[0]) if len(fin) else -1
    return [{"s": s, "m": m, "sig": exu if s > 0 else exd} for s, j, m in scan(D, 5, up, dn, "09:15", "15:10") if not (j == j0 and y == s)]
