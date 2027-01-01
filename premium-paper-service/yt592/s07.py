"""Nine rows first marked not testable and coded after the audit (24 Dec 2026): V37 V272-1 V315-2 V424-1 V448-2 V452 V453 V482 V509."""
import numpy as np
from yt592 import eng as E
from yt592.kit import (strat, T, I, green, red, body, rng, scan, sig_from, swing_low, swing_high, opt_bars, opt_intent, legs_intent,
                 touch_after, strike_round, candle, range_rank, opt_delta, fresh, NAN)

_C = {}
E._ON_SETUP.append(_C.clear)


def _linreg(x, n):
    """TradingView linreg(x, n, 0): the least-squares line's value at the last point of each n-window"""
    out = np.full(len(x), np.nan)
    if len(x) < n: return out
    t = np.arange(n, dtype=float); tm = t.mean(); den = ((t - tm) ** 2).sum()
    W = np.lib.stride_tricks.sliding_window_view(x, n); ym = W.mean(1); out[n - 1:] = ym + ((W - ym[:, None]) * (t - tm)).sum(1) / den * (n - 1 - tm)
    return out


@strat("V37", "ADX + DMI trend candle break, in-the-money option at the ATR stop, 30-minute", "buy",
       P=dict(strike="sig", maxn=2, tf=30, n=14, adx_min=25, di_hi=25, di_lo=20, atr_k=1.0, rr_t=1.0, last="14:45"),
       GRID=dict(tf=[60, 15, 5], n=[10, 21], atr_k=[0.5, 1.5], rr_t=[2.0]), fixed=("strike",),
       notes="The trader's intraday version (30-minute candles) replaces the daily example held to expiry. The first candle with ADX above 25, "
             "+DI above 25 and -DI below 20 (mirror for puts) is marked; NIFTY trading above its high buys the call, below its low (mirror) the "
             "put. Stop: the candle's other end and 1 ATR; the strike is the in-the-money one at that stop. Half leaves at 1:1, the rest at the "
             "stop, when ADX falls under 25 with the DI lines crossed, or at 15:15. Periods of 14 are assumed.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf); ax, pd_, md = D.ind("adx", tf, Q["n"]); at = D.ind("atr", tf, Q["n"]); out = []
    c = lambda a, p, m: (a > Q["adx_min"]) & (p > Q["di_hi"]) & (m < Q["di_lo"])
    with np.errstate(invalid="ignore"):
        up, dn = c(ax, pd_, md), c(ax, md, pd_)
        a0, p0, m0 = D.ind_prev("adx", tf, Q["n"]); ok = np.isfinite(a0) & np.isfinite(p0) & np.isfinite(m0)
        pu, pn = (bool(c(a0, p0, m0)[ok][-1]), bool(c(a0, m0, p0)[ok][-1])) if ok.any() else (False, False)
        ex = {1: sig_from(D, tf, (ax < Q["adx_min"]) & (pd_ < md)), -1: sig_from(D, tf, (ax < Q["adx_min"]) & (md < pd_))}
    for s, j, e in scan(D, tf, up, dn, "09:15", Q["last"]):
        if (j == 0 and (pu if s > 0 else pn)) or not np.isfinite(at[j]): continue
        trig = B.h[j] if s > 0 else B.l[j]; m = touch_after(D, trig, s, e, Q["last"])
        if m is None: continue
        stop = B.l[j] - Q["atr_k"] * at[j] if s > 0 else B.h[j] + Q["atr_k"] * at[j]
        out.append(I(D, s, m, stop, rr=Q["rr_t"], ref=trig, K=strike_round(stop), itgt2=None, sig=ex[s]))
    return sorted(out, key=lambda x: x["m"])


def _day_profile(D0, i, wt, step=5.0):
    """NIFTY's volume of the session i days before by price in step-point bins {bin: share}: each minute's weight (volume of this week's options at the 9:15
    ATM +-2 strikes; 'tpo' = every minute counts 1) spread evenly over its high-low; the day adds up to 1"""
    k = ("prof", E.NIFTY.dates[D0.ix - i], wt)
    if k in _C: return _C[k]
    D = D0.prev(i); wt = "tpo" if D is None else wt; D = D or E.IxDay(E.NIFTY, D0.ix - i)      # not recorded: every minute counts the same
    ok = np.isfinite(D.H) & np.isfinite(D.L); v = np.ones(375)
    if wt == "opt":
        v = np.zeros(375); K0 = D.atm(0)
        for K in range(K0 - 100, K0 + 101, 50):
            for cp in (1, -1):
                o = D.opt(cp, K, 0)
                if o is not None: v += np.nan_to_num(np.asarray(o["v"], float))
    h = {}; tot = v[ok].sum() or 1.0
    for q in np.flatnonzero(ok):
        a, b = int(D.L[q] // step), int(D.H[q] // step)
        for i in range(a, b + 1): h[i] = h.get(i, 0.0) + v[q] / tot / (b - a + 1)
    _C[k] = h; return h


def _profile(D, nd, wt, va, step=5.0):
    """the profile of the nd sessions before today -> (first bin, bins, POC, VAH, VAL)"""
    k = ("pr", D.d, nd, wt, va)
    if k in _C: return _C[k]
    H = [_day_profile(D, i, wt, step) for i in range(1, nd + 1)]; lo = min(min(h) for h in H); hi = max(max(h) for h in H); p = np.zeros(hi - lo + 1)
    for h in H:
        for i, x in h.items(): p[i - lo] += x
    c = int(np.argmax(p)); i0 = i1 = c; acc = p[c]
    while acc < va * p.sum() and (i0 > 0 or i1 < len(p) - 1):
        u = p[i1 + 1] if i1 < len(p) - 1 else -1; d = p[i0 - 1] if i0 > 0 else -1
        if u >= d: i1 += 1; acc += u
        else: i0 -= 1; acc += d
    _C[k] = lo, p, (lo + c + .5) * step, (lo + i1 + 1) * step, (lo + i0) * step; return _C[k]


def _next_node(lo, p, x, s, step=5.0):
    """the first busy price after the first quiet one beyond price x (s = direction), on the 3-bin average; None if there is none"""
    z = np.convolve(p, np.ones(3) / 3, "same"); i = int(x // step) - lo + s; quiet = False
    while 1 <= i < len(z) - 1:
        a, b, c = z[i - s], z[i], z[i + s]
        if not quiet: quiet = b <= a and b < c and b < z.max() / 2
        elif b >= a and b > c: return (lo + i + .5) * step
        i += s
    return None


@strat("V272-1", "Low-VIX value-area breakout (Ganesh Sharma)", "buy",
       P=dict(maxn=1, vlo=11.0, vhi=13.0, rise=0.0, nd=5, tf=15, va=0.70, wt="opt", sl_rule="va"),
       GRID=dict(nd=[1, 3, 10], tf=[5, 60], rise=[0.3], wt=["tpo"], sl_rule=["poc"]),
       notes="NIFTY has no volume: the volume of this week's options at the 9:15 ATM +-2 strikes stands in (wt 'tpo' = time only). The profile "
             "covers the 5 sessions before today (nd). India VIX opens between 11 and 13 and NIFTY opens inside the 70% value area. From 9:30 to "
             "15:00 a 15-minute candle closes above the area, the next closes green and still above it, and VIX is above its first print: buy the "
             "call (mirror below the area). Target: the next busy price after a quiet zone, if there is one. No stop is taught: out when a candle "
             "closes back inside the area (sl_rule 'poc' = NIFTY stop at the busiest price). Candle size, profile length and stop were chosen here.")
def _(D, Q):
    v0 = D.vix[0]
    if D.t < Q["nd"] or not (np.isfinite(v0) and Q["vlo"] <= v0 <= Q["vhi"]): return []
    lo, p, poc, vah, val = _profile(D, Q["nd"], Q["wt"], Q["va"])
    if not val <= D.open <= vah: return []
    B = D.bars(Q["tf"]); out = []
    for j in range(1, B.n):
        e = int(B.e[j])
        if B.a[j - 1] < T("09:30") or e > T("15:00") or not np.isfinite(B.c[j]) or not D.vix[e] > v0 + Q["rise"]: continue
        for s, lv in ((1, vah), (-1, val)):
            if s * (B.c[j - 1] - lv) > 0 and s * (B.c[j] - lv) > 0 and s * (B.c[j] - B.o[j]) > 0:
                tgt = _next_node(lo, p, B.c[j], s)
                if tgt is not None and s * (tgt - B.c[j]) <= 0: tgt = None
                with np.errstate(invalid="ignore"): back = sig_from(D, Q["tf"], s * (B.c - lv) < 0)
                out.append(I(D, s, e, poc, tgt=tgt) if Q["sl_rule"] == "poc" else I(D, s, e, None, tgt=tgt, sig=back))
    return out


@strat("V315-2", "'Open-high' options: buy the reversal after a red leg, target the option's own open", "buy",
       P=dict(strike="sig", maxn=1, tf=5, red_n=3, width=5, oh_share=0.9, cushion=0.06, t_from="09:45", last="11:00", mirror=False),
       GRID=dict(tf=[3, 15], red_n=[2, 5], oh_share=[0.5, 0.7], cushion=[0.0, 0.1], last=["10:30", "12:00"], mirror=[True]), fixed=("strike", "expiry"),
       notes="'Open-high' is read as: the option's high of the day is still its opening price. After 3 red 5-minute NIFTY candles a strong green "
             "candle (body 60% of its range) closes above the last red one's high while at least 90% of this week's calls at ATM +-5 strikes, the ATM "
             "call included, are open-high: buy the ATM call. Stop just under that candle's low on the call's own chart; half out 6% below the "
             "call's opening price, half at the opening price. mirror adds the put side. Candle size and the 90% reading were chosen here; averaging "
             "and the held runner are not modelled.")
def _(D, Q):
    B = D.bars(Q["tf"]); n = Q["red_n"]; out = []

    def oh(o, e): f = np.flatnonzero(np.isfinite(o["c"][: e + 1])); return len(f) > 0 and np.nanmax(o["h"][: e + 1]) <= _op(o, f[0]) + 0.05
    def _op(o, q): return float(o["o"][q]) if np.isfinite(o["o"][q]) else float(o["c"][q])
    for j in range(n, B.n):
        e = int(B.e[j])
        if not T(Q["t_from"]) <= e <= T(Q["last"]) or not np.isfinite(B.c[j]) or body(B, j) < 0.6 * rng(B, j): continue
        for s in ((1, -1) if Q["mirror"] else (1,)):
            if not all(s * (B.c[x] - B.o[x]) < 0 for x in range(j - n, j)) or not s * (B.c[j] - B.o[j]) > 0: continue
            if not (B.c[j] > B.h[j - 1] if s > 0 else B.c[j] < B.l[j - 1]): continue
            K = D.atm(e); L = [D.opt(s, x, 0) for x in range(K - 50 * Q["width"], K + 50 * Q["width"] + 1, 50)]
            L = [o for o in L if o is not None and np.isfinite(o["cf"][e])]; o = D.opt(s, K, 0)
            if o is None or not np.isfinite(o["cf"][e]) or not oh(o, e) or np.mean([oh(x, e) for x in L]) < Q["oh_share"]: continue
            op = _op(o, np.flatnonzero(np.isfinite(o["c"][: e + 1]))[0]); t1 = op * (1 - Q["cushion"])
            if o["cf"][e] < t1: out.append(opt_intent(s, e, K, 0, stop=opt_bars(o, Q["tf"])["l"][j] - 0.5, tgt=t1, ptgt2=op))
    return out


@strat("V424-1", "Hedged short straddle, one adjustment at 0.7 delta (Vikas)", "hedged",
       P=dict(maxn=4, tx="15:15", at="09:20", dl=0.7, min_loss=500.0, zone=True, cap=150000.0, stop_pc=2.5, hp=6.0),
       GRID=dict(at=["09:30", "10:00"], dl=[0.6, 0.8], zone=[False], stop_pc=[2.0, 3.0]),
       fixed=("maxn", "t0", "t1", "vix_max", "vix_min", "hold", "leg_stop", "comb_stop", "comb_tgt", "sig_on"),
       notes="Sell this week's ATM call and put at 9:20 (time not stated) and buy a hedge on each side: the option nearest Rs 6 within 4% of NIFTY, "
             "or the farthest strike in the data (about 500 points out). One adjustment a day: when a sold leg reaches 0.7 delta, the position is "
             "down more than Rs 500 a lot and a 15-minute candle has closed beyond the day's earlier range (the stand-in for a broken demand "
             "zone), that leg is bought back and the ATM option of the same side sold. Everything closes at a loss of 2.5% of Rs 1.5 lakh (capital "
             "assumed), else at 15:15. The profit trail is not described and not modelled. Each leg is booked as its own trade.")
def _(D, Q):
    m0 = T(Q["at"]) - 1; K = D.atm(m0); S0 = D.Cf[m0]; hs = E.HSP[0]
    hed = {}
    for s in (1, -1):
        k = [x for x in D.strikes() if 0 < s * (x - K) and s * (x - S0) <= 0.04 * S0 and D.opt(s, x, 0) is not None and fresh(D.opt(s, x, 0), m0)]
        if not k: return []
        hed[s] = min(k, key=lambda x: (abs(D.opt(s, x, 0)["cf"][m0] - Q["hp"]), abs(x - K)))
    legs = [(1, hed[1], 1), (-1, hed[-1], 1), (1, K, -1), (-1, K, -1)]; fills = []
    for cp, k, side in legs:
        o = D.opt(cp, k, 0); f = E._first_trade(o, m0 + 1, m0 + (4 if side < 0 else 11)) if o is not None else None
        if f is None: fills.append(None)
        else: fills.append((o, side, f[0], f[1] + side * hs))
    base = [legs_intent(m0, [legs[0], legs[1]], s=0, dir=0, overlap=True), legs_intent(m0, [legs[2]], s=1, dir=0, overlap=True),
            legs_intent(m0, [legs[3]], s=-1, dir=0, overlap=True)]
    stop = np.zeros(375, bool); adj = {1: stop.copy(), -1: stop.copy()}; fresh_leg = None
    if any(f is None for f in fills[2:]) or all(f is None for f in fills[:2]):
        for it in base: it["sig"] = stop
        return base
    B = D.bars(15); open_ = [f for f in fills if f is not None]; q0 = max(f[2] for f in open_); done = 0.0; qa = None
    for q in range(q0, 374):
        if not np.isfinite(D.C[q]) and q > 359: break
        val = done + sum(side * (float(o["cf"][q]) - px) for o, side, fq, px in open_ if q >= fq) * E.LOT
        if val <= -Q["stop_pc"] / 100 * Q["cap"]: stop[q:] = True; break
        if qa is None and val < -Q["min_loss"]:
            j = B.at(q)
            for cp in (1, -1):
                if Q["zone"] and not (j >= 1 and any((B.c[x] > np.nanmax(B.h[:x])) if cp > 0 else (B.c[x] < np.nanmin(B.l[:x])) for x in range(1, j + 1))): continue
                d = opt_delta(D, cp, K, q, 0)
                if not (np.isfinite(d) and abs(d) >= Q["dl"]): continue
                Kn = D.atm(q); Kn = Kn if Kn != K else K + 50 * cp
                o2 = D.opt(cp, Kn, 0); qa = q; adj[cp][q:] = True; leg = fills[2 if cp > 0 else 3]
                open_ = [x for x in open_ if x is not leg]; done += (leg[3] - float(leg[0]["cf"][min(q + 1, 374)]) - hs) * E.LOT
                fresh_leg = legs_intent(q, [(cp, Kn, -1)], s=2 * cp, dir=0, overlap=True)
                f = E._first_trade(o2, q + 1, q + 4) if o2 is not None else None
                if f is not None: open_.append((o2, -1, f[0], f[1] - hs))
                break
    base[0]["sig"] = stop; base[1]["sig"] = stop | adj[1]; base[2]["sig"] = stop | adj[-1]
    if fresh_leg is not None: fresh_leg["sig"] = stop; base.insert(2, fresh_leg)
    return base


@strat("V448-2", "First touch of a round 50 level or yesterday's high / low / close: fade it, 10 stop 25 target", "buy",
       P=dict(maxn=2, end="10:30", sl=10.0, tp=25.0, fade=True),
       GRID=dict(end=["12:00", "15:14"], sl=[6.0, 15.0], tp=[15.0, 40.0], fade=[False]),
       notes="The two kinds of level the video names (50-point round numbers, yesterday's high, low and close) replace the trader's daily pick. The "
             "day's first touch of a level before 10:30, not counting levels inside the 9:15 minute: from below buy the put, from above the call "
             "(the direction is this reading of the row; fade off = go with the break). Stop 10 NIFTY points beyond the level, target 25. "
             "If one minute crosses several levels the farthest counts. The strike is not stated: ATM.")
def _(D, Q):
    out = []; extra = [x for x in (D.PH, D.PL, D.PC) if np.isfinite(x)]; hi, lo = D.H[0], D.L[0]
    if not np.isfinite(hi): return []
    for m in range(1, T(Q["end"]) + 1):
        h, l = D.H[m], D.L[m]
        if not np.isfinite(h): continue
        for d in (1, -1):
            a, b = (hi, h) if d > 0 else (l, lo)
            L = [x for x in list(range(int(a // 50) * 50, int(b // 50) * 50 + 51, 50)) + extra if (a < x <= b if d > 0 else a <= x < b)]
            if not L: continue
            v = max(L) if d > 0 else min(L); s = -d if Q["fade"] else d; st = v - s * Q["sl"]
            if s * (D.Cf[m] - st) > 0: out.append(I(D, s, m, st, pts=Q["tp"], ref=float(v)))
        hi, lo = max(hi, h), min(lo, l)
    return out


def _lr_candles(n, sg):
    k = ("lr", n, sg)
    if k not in _C:
        B = E._bars_all(1); sh = B["c"].shape; X = [B[x].reshape(-1) for x in "ohlc"]; ok = np.isfinite(X[3]) & np.isfinite(X[0])
        o, c = (_linreg(X[i][ok].astype(float), n) for i in (0, 3)); s = np.full(len(c), np.nan); f = np.isfinite(c); s[f] = E.sma(c[f], sg)
        _C[k] = tuple(E._spread(ok, z, len(ok)).reshape(sh) for z in (o, c, s))
    return _C[k]


@strat("V452", "1-minute linear regression candles, 5/15 averages, rising ADX, 2:20 to 3:00 pm", "buy",
       P=dict(t0="14:20", t1="15:00", maxn=3, lr=11, sg=11, f=5, sl=15, an=14, sw=5, pts=30.0, wait=3, lrx=False),
       GRID=dict(lr=[7, 20], sw=[3, 10], pts=[20.0, 40.0], lrx=[True]),
       notes="Taught for the one-hour Muhurat session; tested on ordinary days in the same 2:20 to 3:00 pm window. Linear Regression Candles with "
             "their published defaults (11, signal 11). A 1-minute candle closes above a green regression candle, its signal line and both simple "
             "averages (5 above 15, both rising) with ADX(14) rising; NIFTY trading above its high within 3 minutes buys the ATM call (mirror for "
             "puts). Stop: the 5-candle swing low; target 30 NIFTY points; out when the averages cross back (lrx adds the regression candle "
             "turning), or at 15:15. Trades a day are not stated: 3.")
def _(D, Q):
    B = D.bars(1); lo, lc, sg = (D._mask_b(np.array(z[D.ix], float), B.e) for z in _lr_candles(Q["lr"], Q["sg"]))
    a, b = D.ind("sma", 1, Q["f"]), D.ind("sma", 1, Q["sl"]); ax = D.ind("adx", 1, Q["an"])[0]; out = []
    with np.errstate(invalid="ignore"):
        ex = {s: sig_from(D, 1, (s * (a - b) < 0) | ((s * (lc - lo) < 0) if Q["lrx"] else False)) for s in (1, -1)}
        for j in range(T("14:00"), T("15:01")):
            if not np.isfinite(B.c[j]) or not ax[j] > ax[j - 1]: continue
            for s in (1, -1):
                if not (s * (lc[j] - lo[j]) > 0 and s * (B.c[j] - lc[j]) > 0 and s * (B.c[j] - sg[j]) > 0 and s * (a[j] - a[j - 1]) > 0
                        and s * (b[j] - b[j - 1]) > 0 and s * (B.c[j] - a[j]) > 0 and s * (B.c[j] - b[j]) > 0 and s * (a[j] - b[j]) > 0): continue
                trig = float(B.h[j] if s > 0 else B.l[j]); m = touch_after(D, trig, s, j, j + Q["wait"])
                if m is not None and not ex[s][m]:
                    out.append(I(D, s, m, swing_low(B, j, Q["sw"]) if s > 0 else swing_high(B, j, Q["sw"]), pts=Q["pts"], ref=trig, sig=ex[s]))
    return sorted(out, key=lambda x: x["m"])


@strat("V453", "Pullback to the 50% level of a very large first move, then a retest", "buy",
       P=dict(maxn=1, rk=0.8, near=2.0, sl=15.0, tp=50.0, put_rr=5.0, last="11:30", unit="index"),
       GRID=dict(rk=[0.6, 0.9], sl=[10.0, 20.0], tp=[25.0, 75.0], near=[0.0, 5.0], unit=["option"]),
       notes="The first 15-minute candle, when its range beats 80% of the last 20 days', stands in for the trader's paid indicator and marked levels; "
             "its midpoint is the 50% level. A 5-minute candle opens beyond that level and closes back on the move's side, then NIFTY returns to "
             "within 2 points of it in the next candle: buy the ATM option in the move's direction before 11:30. Stop 15 NIFTY points; target 50 (puts "
             "1:5); stop to cost after 15 points. unit 'option' uses the video's option points: stop 10, target 25 (puts 50), trailing 15 behind "
             "after +15. The example levels look like Bank Nifty; NIFTY stands in.")
def _(D, Q):
    c = candle(D, "09:15", 15)
    if c is None or c["c"] == c["o"] or not range_rank(D, "09:15", "09:30", 20) >= Q["rk"]: return []
    s = 1 if c["c"] > c["o"] else -1; lv = (c["h"] + c["l"]) / 2; B = D.bars(5)
    if s * (c["c"] - lv) <= 0: return []
    for j in range(B.n):
        e = int(B.e[j])
        if e <= c["e"] or e > T(Q["last"]) or not np.isfinite(B.c[j]) or not (s * (B.o[j] - lv) < 0 < s * (B.c[j] - lv)): continue
        ref = lv + s * Q["near"]; m = touch_after(D, ref, -s, e, e + 5)
        if m is None: return []
        if Q["unit"] == "option": return [I(D, s, m, pstop_pts=10.0, ptgt_pts=25.0 if s > 0 else 50.0, trail_pts=(15.0, 15.0))]
        return [I(D, s, m, ref - s * Q["sl"], pts=Q["tp"] if s > 0 else Q["put_rr"] * Q["sl"], ref=ref, ibe=1.0)]
    return []


@strat("V482", "Two ATM calls against a short NIFTY future, 9:30 to 3:15 pm", "hedged",
       P=dict(maxn=1, tx="15:15", at="09:30", ex=0), GRID=dict(at=["09:45", "10:30"], ex=[1]),
       notes="A short future equals selling a call and buying a put of one strike, so two calls against a short future are one call and one put bought at "
             "that strike. Strike: the first at or above the money whose call delta is at most 0.5. Bought at 9:30, sold just before 15:15, no stop or "
             "target taught. The future's own cost and basis are not modelled; the stock version is not tested. ex 1 = next week's expiry.")
def _(D, Q):
    m = T(Q["at"]) - 1; K0 = D.atm(m); K = K0
    for x in range(K0, K0 + 251, 50):
        d = opt_delta(D, 1, x, m, Q["ex"])
        if np.isfinite(d) and d <= 0.5: K = x; break
    return [legs_intent(m, [(1, K, 1, Q["ex"]), (-1, K, 1, Q["ex"])])]


def _oi_walls(D):
    """the strikes with the most call and put open interest at yesterday's close in this week's expiry -> {s: (K, OI)}"""
    P_ = D.prev(1); best = {}
    if P_ is None: return {}
    for K in P_.strikes():
        for s in (1, -1):
            o = D.opt_prev(s, K, 0, 1)
            if o is None: continue
            v = np.asarray(o["oi"][360:], float); v = v[np.isfinite(v)]
            if len(v) and v[-1] > best.get(s, (0, 0.0))[1]: best[s] = (K, float(v[-1]))
    return best


@strat("V509", "Break of the biggest open-interest strike the day before expiry, held to the next day", "buy",
       P=dict(maxn=1, tx="15:29", check_day="before_exp", band=2.0, fall=0.20, t_last="15:00", x_next="15:15", carry=True),
       GRID=dict(check_day=["monday"], band=[1.0, 3.0], fall=[0.1, 0.3], x_next=["09:25", "12:00"], carry=[False]),
       notes="Only the NIFTY part of a stock, Sensex and NIFTY rule. On the day before expiry (the video's NIFTY Monday), the strike with the most call "
             "open interest at yesterday's close must lie above yesterday's NIFTY close and within 2% (inside the stored ATM +-10 strikes). The first "
             "minute NIFTY closes above it with its call open interest down more than 20% from yesterday: buy the ATM call. The put side is the "
             "presumed mirror. Stop 50% of the premium, also on the next morning; sold at 15:15 the next day (the expiry day).")
def _(D, Q):
    if not (D.before_exp if Q["check_day"] == "before_exp" else (D.wd == 0 and not D.is_exp)): return []
    out = []; kw = {"hold_days": 1, "x_next": Q["x_next"]} if Q["carry"] else {}
    for s, (K, oi) in _oi_walls(D).items():
        o = D.opt(s, K, 0)
        if o is None or not 0 < s * (K - D.PC) <= Q["band"] / 100 * D.PC: continue
        for m in range(1, T(Q["t_last"]) + 1):
            if s * (D.C[m] - K) > 0 and E.last_val(o["oi"], m) < (1 - Q["fall"]) * oi:
                out.append(I(D, s, m, pstop_x=0.5, **kw)); break
    return sorted(out, key=lambda x: x["m"])
