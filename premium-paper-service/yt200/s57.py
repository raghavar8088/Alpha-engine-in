"""Group 16, part 2: R1-065-1 R1-065-2 (open interest gives the side) R1-081 (sweep and fair value gap) R1-083 (13 EMA retest) R1-114 (9:16 red bar)."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, vwap_bars, pivots

NAN = float("nan")


def _least(D, s, m, stop):
    """the stop as it is, but never less than 2 NIFTY points from the price at the end of minute m"""
    c = float(D.Cf[m]); return c - 2.0 * s if 0 < s * (c - stop) < 2 else float(stop)


# ---------------------------------------------------------------------------------------- R1-065: the open interest difference
def _oi_base(D, s, K):
    """yesterday's last open interest of this week's contract, NaN where it was not recorded"""
    o = D.opt_prev(s, K, 0, 1); return NAN if o is None else E.last_val(o["oi"], 374)


def _oi_net(D, tf, width):
    """puts minus calls: the change in open interest since yesterday's close (since today's first print where yesterday's is missing), in
    lakh, over the ATM strike and `width` strikes on each side, at the close of every tf-minute candle [nb]. This week's expiry; ATM from
    that candle's close."""
    key = ("r1_b17_oi", tf, width)
    if key in D._oc: return D._oc[key]
    B = D.bars(tf); out = np.full(B.n, np.nan); js = np.flatnonzero(np.isfinite(B.c)); add = {}
    def change(s, K):
        if (s, K) not in add:
            o = D.opt(s, K, 0)
            if o is None or not np.isfinite(o["oi"]).any(): add[s, K] = np.zeros(B.n)
            else:
                x = np.asarray(o["oi"], float); b = _oi_base(D, s, K); b = b if np.isfinite(b) else float(x[np.isfinite(x)][0])
                add[s, K] = np.nan_to_num(E.ffill(x)[B.e] - b)                  # 0 before the first print
        return add[s, K]
    for j in js:
        K0 = D.atm(int(B.e[j])); out[j] = sum(change(-1, K)[j] - change(1, K)[j] for K in range(K0 - 50 * width, K0 + 50 * width + 1, 50)) / 1e5
    D._oc[key] = out; return out


def _oi_side(d, tf, th, turn, grow):
    """the side the open interest backs at each candle: (calls, puts) as bool arrays. The difference d is past +-th lakh, or it moved
    th lakh that way within the last `turn` minutes (0 = off); with `grow` it must also be further that way than `grow` minutes ago."""
    ago = lambda n: np.concatenate([np.zeros(min(n, len(d))), d[: max(len(d) - n, 0)]])           # 0 before the day's start
    with np.errstate(invalid="ignore"):
        mv = d - ago(turn // tf) if turn else np.zeros(len(d)); c, p = (d >= th) | (mv >= th), (d <= -th) | (mv <= -th)
        if grow: g = d - ago(grow // tf); c, p = c & (g > 0), p & (g < 0)
    return c, p


def _r065_1(D, Q):
    """3-minute NIFTY: the open-interest side agrees with price beyond VWAP and Supertrend; buy when NIFTY trades through the last
    complete candle's low (put) or high (call). A Camarilla level just beyond it must break first."""
    tf = Q["tf"]; B = D.bars(tf); vw = vwap_bars(D, tf); dr = D.ind("st", tf, Q["st_n"], Q["st_k"])[1]
    oc, op = _oi_side(_oi_net(D, tf, Q["width"]), tf, Q["th"], Q["turn"], Q["grow"]); pv = pivots(D, "camarilla")
    with np.errstate(invalid="ignore"):
        up = oc & (B.c > vw) & (dr > 0); dn = op & (B.c < vw) & (dr < 0)
    H, L = D.H.tolist(), D.L.tolist(); t0, t1 = T(Q["t_from"]), T(Q["last"]); out = []
    for j in range(B.n - 1):
        s = 1 if up[j] else (-1 if dn[j] else 0); e = int(B.e[j])
        if s == 0 or e < t0 or e >= t1: continue
        trig, stop = (float(B.h[j]), float(B.l[j])) if s > 0 else (float(B.l[j]), float(B.h[j]))
        near = [s * (pv[("R" if s > 0 else "S") + str(k)] - trig) for k in range(1, 5)]
        near = [x for x in near if 0 < x <= Q["cam"]]
        if near: trig += s * min(near)                                         # resistance / support in the way: wait for its break
        for m in range(e + 1, min(int(B.e[j + 1]), t1) + 1):
            if (H[m] > trig) if s > 0 else (L[m] < trig):
                it = I(D, s, m, _least(D, s, m, stop), rr=Q["rr_t"], ref=trig)
                if not 0 < s * (it["itgt"] - float(D.Cf[m])) < 1: out.append(it)      # all but at its target in the minute of the break: no trade
                break
    return out


@strat("R1-065-1", "Open interest gives the side, entry on the break of a candle's low or high", "buy",
       P=dict(maxn=6, tf=3, width=4, th=66.0, turn=30, grow=0, st_n=10, st_k=3.0, cam=10.0, rr_t=2.0, t_from="09:20", last="15:00"),
       notes="3-minute NIFTY with VWAP and Supertrend (10, 3). Open interest gives the side: what the puts have added since yesterday's close minus what the calls "
             "have added, over the ATM strike and four strikes on each side of this week's expiry. When that difference is 66 lakh or more, or has risen by 66 lakh "
             "within 30 minutes, and a candle closes above VWAP and Supertrend, the ATM call is bought as soon as NIFTY trades above that candle's high during the "
             "next candle; the put is the mirror, at minus 66 lakh and under the low of a candle that closed below both lines. A Camarilla level of the day that lies "
             "within 10 points beyond that high or low must be passed first. The stop is the candle's other end, the target twice the risk; each new high or low is "
             "traded again, one trade at a time and at most six a day, from 9:20 to 15:00, out by 15:15.",
       filled="The index is not named, but the strikes read out (43,200 to 44,700) are Bank Nifty's, so the 30 to 35 lakh asked for are Bank Nifty's as well. On "
              "NIFTY, which stands about 2.2 times lower, the same money is 2.2 times as many units: 30 lakh there is 66 lakh here. Calls are taken in the video while "
              "the difference is still negative, because it had already moved far enough: a move within 30 minutes is our reading of that. No stop is given and the "
              "target is only pointed at on the screen: the candle's other end (never less than 2 points away) and twice the risk; a break that gets there within its "
              "first minute is not bought. NIFTY has no volume: VWAP is the plain average of the day's prices. Supertrend's setting, the ATM strike, six trades (as on "
              "the day shown) and the hours are ours. Left out: that the difference should 'preferably' keep growing, the wait after an engulfing candle (no length is "
              "given), calls bought at a support level, the good volume pointed at on the chart, and the opening trades taken on world markets and the day before.")
def _(D, Q): return _r065_1(D, Q)


def _r065_2(D, Q):
    """3-minute NIFTY: in a Supertrend down-leg the day's first pull-back that reaches the line and closes back under it, and the day's
    first such pull-back to VWAP, buy the put when the open interest backs it (calls mirror)."""
    tf = Q["tf"]; B = D.bars(tf); vw = vwap_bars(D, tf); line, dr = D.ind("st", tf, Q["st_n"], Q["st_k"])
    A = E._bars_all(tf); yl, yd = D.ind_prev("st", tf, Q["st_n"], Q["st_k"]); f = np.flatnonzero(np.isfinite(A["c"][D.ix - 1]))
    oc, op = _oi_side(_oi_net(D, tf, Q["width"]), tf, Q["th"], 0, Q["grow"]); t0, t1 = T(Q["t_from"]), T(Q["last"]); out = []
    lev = [v for k, v in pivots(D, "camarilla").items() if k != "P"] if Q["cam"] else None
    e15 = D.ind("ema", 15, 20) if Q["ema15"] else None; B15 = D.bars(15) if Q["ema15"] else None
    for s in (1, -1):
        X = B.l if s > 0 else B.h                                               # the end of the candle that comes back to the line
        for which in ("st", "vwap"):
            ln = line if which == "st" else vw; away = 0; done = False
            if which == "st":                                                   # yesterday's last candles away from the line count too
                Y = A["l" if s > 0 else "h"][D.ix - 1]
                for j in f[::-1]:
                    if away >= Q["away"] or yd[j] != s or not s * (Y[j] - yl[j]) > Q["near"]: break
                    away += 1
            for j in range(B.n):
                e = int(B.e[j]); c = B.c[j]
                if not np.isfinite(c) or not np.isfinite(ln[j]): continue
                if s * (c - ln[j]) <= 0 or (which == "st" and dr[j] != s):      # closed across the line: this leg is over
                    away = 0; done = done and which == "vwap"; continue
                if s * (X[j] - ln[j]) > Q["near"]: away += 1; continue          # not back at the line
                fresh, away = away >= Q["away"], 0
                if not fresh or done: continue
                done = True                                                     # only the first touch counts, traded or not
                if e < t0 or e > t1 or not (oc if s > 0 else op)[j]: continue
                if lev is not None and min(abs(v - ln[j]) for v in lev) > Q["cam"]: continue
                if e15 is not None:
                    k = B15.at(e); r = e15[k] if k >= 0 else NAN
                    if not s * (c - r) > 0: continue
                stop = (min(X[j], ln[j]) if s > 0 else max(X[j], ln[j])) - s * Q["buf"]
                out.append(I(D, s, e, _least(D, s, e, stop), rr=Q["rr_t"]))
    return sorted(out, key=lambda x: x["m"])


@strat("R1-065-2", "First pullback to Supertrend or VWAP, with open interest on that side", "buy",
       P=dict(maxn=2, tf=3, width=4, th=88.0, grow=0, st_n=10, st_k=3.0, near=5.0, away=5, cam=0.0, ema15=False, buf=0.0, rr_t=2.0,
              t_from="09:20", last="14:30"),
       notes="3-minute NIFTY with Supertrend (10, 3) and VWAP. For a put, the calls must have added at least 88 lakh more open interest than the puts since "
             "yesterday's close, over the ATM strike and four strikes on each side of this week's expiry. Then the first pullback of a falling Supertrend leg that "
             "comes within 5 points of the line and closes back under it buys the ATM put at that close; so does the day's first pullback up to VWAP, never the second "
             "one. The call is the mirror, with the puts 88 lakh ahead. The stop is the far side of that line or of the candle, whichever is farther, the target twice "
             "the risk; at most two trades a day, from 9:20 to 14:30, out by 15:15.",
       filled="The index is not named, but the strikes read out (43,200 to 44,700) are Bank Nifty's, so the 35 to 40 lakh asked for are Bank Nifty's as well. On "
              "NIFTY, which stands about 2.2 times lower, the same money is 2.2 times as many units: 40 lakh there is 88 lakh here. Only puts are shown: calls mirror "
              "them. No stop or target is given: the far side of the line or the candle (never less than 2 points away) and twice the risk. 'Coming close' is within 5 "
              "points, after five candles in a row that stayed farther away. NIFTY has no volume: VWAP is the plain average of the day's prices. Left out: the "
              "Camarilla level and the 20 EMA of the 15-minute chart, which only confirmed the trades shown, and a difference that is still growing, which was true "
              "for the first trade shown but not for the second. The ATM strike, Supertrend's setting, two trades a day (as in the example) and the hours are ours.")
def _(D, Q): return _r065_2(D, Q)


# ------------------------------------------------------------------------- R1-081: liquidity sweep + inverse fair value gap
def _swings(D, s, tf, n, back):
    """swing lows (s 1) or highs (s -1), as s x price, of the tf-minute NIFTY candles from `back` days ago to now: a candle whose low is
    under the n candles before it and not above the n after it -> [(minute it is known from, level)]. Minutes count from today's open,
    yesterday's are -375 to -1. Levels traded through before yesterday's open are left out."""
    A = E._bars_all(tf); B = D.bars(tf); side = "l" if s > 0 else "h"; x, kn, old = [], [], 0
    for k in range(back, -1, -1):
        if k == 1: old = len(x)
        v = A[side][D.ix - k] if k else getattr(B, side); f = np.isfinite(v); x += (s * v[f]).tolist(); kn += (A["e"][f] - 375 * k).tolist()
    return [(kn[i + n], x[i]) for i in range(n, len(x) - n) if x[i] < min(x[i - n: i]) and x[i] <= min(x[i + 1: i + n + 1])
            and (i + 1 >= old or min(x[i + 1: old]) >= x[i])]


def _r081(D, Q):
    """buy case (sells are the same on the mirrored prices): a tf candle trades under a 15-minute swing low, then a candle closes above
    a bearish fair value gap that formed near that sweep, and back above the swing low -> call at that close. Yesterday's candles run
    into today's, as on a chart; only today's signals count."""
    tf = Q["tf"]; A = E._bars_all(tf); B = D.bars(tf); y = D.ix - 1; f, g_ = np.isfinite(A["c"][y]), np.isfinite(B.c)
    a = np.concatenate([A["a"][f] - 375, B.a[g_]]).tolist(); e = np.concatenate([A["e"][f] - 375, B.e[g_]]).tolist()
    px = {k: np.concatenate([A[k][y][f], getattr(B, k)[g_]]) for k in "hlc"}; t0, t1 = T(Q["t_from"]), T(Q["last"]); out = []
    for s in (1, -1):
        lo, hi, c = ((s * px[k]).tolist() for k in ("lhc" if s > 0 else "hlc"))
        live = _swings(D, s, Q["ltf"], Q["n"], Q["back"]); sweeps, gaps = [], []
        tops = [(k, -v) for k, v in _swings(D, -s, Q["ltf"], Q["n"], Q["back"])] if Q["tgt"] == "liq" else []
        for j in range(len(c)):
            hit = [z for z in live if z[0] < a[j] and lo[j] < z[1]]             # levels swept by this candle
            if hit: live = [z for z in live if z not in hit]; sweeps += [(j, z[1]) for z in hit]
            if tops: tops = [z for z in tops if z[0] >= a[j] or hi[j] <= z[1]]  # highs still untouched
            shut = [g for g in gaps if c[j] > g[1]]                             # gaps closed through: inverse gaps
            if shut:
                gaps = [g for g in gaps if g not in shut]; g = shut[-1]         # the latest one, nearest the sweep
                use = [z for z in sweeps if j - z[0] <= Q["wait"] and z[0] - g[0] <= Q["near"] and (not Q["inside"] or c[j] > z[1])]
                sweeps = [z for z in sweeps if z not in use]
                if use and t0 <= e[j] <= t1:
                    stop = g[2] - Q["buf"]; R = c[j] - stop; tgt = c[j] + Q["rr_t"] * R
                    up = [z[1] for z in tops if z[0] <= e[j] and z[1] >= c[j] + R]                     # the nearest one at least 1:1 away
                    out.append(I(D, s, e[j], s * stop, tgt=s * (min(up) if up else tgt)))
            if j >= 2 and lo[j - 2] - hi[j] >= max(Q["gmin"], 0.05): gaps.append((j, lo[j - 2], hi[j]))       # bearish: candle, top, bottom
    return sorted(out, key=lambda x: x["m"])


@strat("R1-081", "Liquidity sweep, then a close back through a fair value gap, 1:2", "buy",
       P=dict(maxn=1, tf=3, ltf=15, n=3, back=3, near=10, wait=10, gmin=2.0, inside=True, buf=2.0, rr_t=2.0, tgt="rr",
              t_from="09:20", last="14:30"),
       notes="The levels are the swing lows and highs of 15-minute NIFTY, the entries come from the 3-minute chart. First a 3-minute candle trades below such a swing "
             "low (the sweep); then a candle closes above a bearish fair value gap that formed near the sweep, and back above the swing low: the ATM call of this week "
             "is bought at that close. The mirror above a swing high, with a close down through a bullish gap, buys the ATM put. The stop is 2 points beyond the far "
             "side of the gap, the target twice the risk, both watched on NIFTY. One trade a day, from 9:20 to 14:30, out by 15:15.",
       filled="The video names no option: the ATM option is bought. Levels may come from charts of 15 minutes to 4 hours: 15 minutes here. A swing low lies under the "
              "three candles on each side of it (a swing high above them), is from today or the last three days and has not been traded through since; how sharply the "
              "price turned there is not measured. Entries are shown on 3 and on 5 minutes: 3 here. 'Near' the sweep has no measure: the gap formed at most 10 candles "
              "before it and is closed through at most 10 candles after it. The gap must be at least 2 points wide; the jump at the market's opening can be one. The "
              "close back inside the swept level stands for the price that 'turns back fast'. 'A little' beyond the gap is 2 points. Left out: the bigger target at "
              "the old high. One trade a day and the hours are ours.")
def _(D, Q): return _r081(D, Q)


# --------------------------------------------------------------------------- R1-083: 13 EMA break, retest, confirmation
def _r083(D, Q):
    """5-minute NIFTY, call side (puts mirror): price already closing above the 13 EMA, a red candle comes back and does not close below
    it, the next green candle takes back 70% of the red body -> call at its close. Stop under the red candle's low."""
    if D.d[5:] == "02-01": return []                                            # budget day
    tf = Q["tf"]; B = D.bars(tf); n = Q["ema_n"]; k = Q["look"]; em = D.ind("ema", tf, n)
    p = D.ind_prev("ema", tf, n); p = p[np.isfinite(p)]; pc = E._bars_all(tf)["c"][D.ix - 1]; pc = pc[np.isfinite(pc)]
    if len(p) < k or not len(pc): return []
    ex = np.concatenate([p[-k:], em]); cb = np.concatenate([pc[-1:], B.c[:-1]]); eb = ex[k - 1: -1]     # the candle before each
    t0, t1 = T(Q["t_from"]), T(Q["last"]); out = []
    for j in range(1, B.n):
        e = int(B.e[j]); r = j - 1
        if e < t0 or e > t1 or not (np.isfinite(B.c[j]) and np.isfinite(B.c[r])): continue
        s = 1 if cb[r] > eb[r] else -1                                          # the side price was closing on before the retest
        if not s * (cb[r] - eb[r]) > 0 or s * (B.c[r] - em[r]) < 0: continue    # the retest candle must not close across the EMA
        if not (s * (B.o[r] - B.c[r]) > 0 and s * (B.c[j] - B.o[j]) > 0): continue
        if s * (B.c[j] - B.c[r]) < Q["cover"] * abs(B.o[r] - B.c[r]): continue
        X = B.l if s > 0 else B.h
        if s * (X[r] - em[r]) > Q["tol"] and s * (X[j] - em[j]) > Q["tol"]: continue      # one of the two must touch the EMA
        if s * (em[j] - ex[j]) < Q["slope"]: continue                           # ex[j] = the EMA k candles before candle j
        ref = float(B.c[j]); stop = float(X[r]) - s * Q["buf"]; t = float(s * (B.o[j] - X[r])); R = s * (ref - stop)
        if t <= max(Q["tmin"], 1.0) + 1e-9 or R <= 0: continue                  # a first target of a point or less is no trade
        out.append(I(D, s, e, stop, tgt=ref + s * t, itgt2=ref + s * Q["r2"] * R, ibe=t / R))
    return out


@strat("R1-083", "5-minute 13 EMA: breakout, retest, then a strong confirming candle", "buy",
       P=dict(maxn=3, tf=5, ema_n=13, cover=0.7, tol=0.0, look=3, slope=3.0, buf=5.0, tmin=0.0, r2=2.0, t_from="09:20", last="14:30"),
       notes="5-minute NIFTY with the 13 EMA, which must slope the trade's way. For a call the candles have been closing above it; a red candle comes back without "
             "closing below it, and the next one is green and wins back at least 70% of the red body, one of the two touching the EMA: the ATM call of this week is "
             "bought at that close. The put is the mirror below a falling EMA. The stop is 5 points under the red candle's low; the first target is as many points "
             "above the entry as the green candle's open stood above that low. Half is sold there, the stop moves to the entry price and the rest aims at twice the "
             "risk; up to three trades a day, from 9:20 to 14:30, out by 15:15.",
       filled="A flat EMA is to be avoided, without a measure: here it must have moved at least 3 points the trade's way over three candles. The stop is taught as 5 "
              "to 6 points beyond the candle: 5. The video sells 70% at the first target and trails 30%, which may reach 1:2; on this desk a trade is sold in two "
              "equal halves, and as the trail has no rule, the second half has a fixed target of 1:2. How long after the breakout the retest may come is left open on "
              "purpose, as in the video. A first target of a point or less is no trade. There is no trade on budget day (1 February); other days of very big news, "
              "which the video avoids too, are not known here. The ATM strike, three trades a day and the hours are ours.")
def _(D, Q): return _r083(D, Q)


# --------------------------------------------------------------------------- R1-114: the 9:16 red bar on 1 minute
def _r114(D, Q):
    """1-minute NIFTY: the first red candle after 9:15 is the red bar. Its high (low) broken and the EMA line agreeing, whichever comes
    last, is the trade; stop at the candle before the entry candle. Once that trade is out, the other side on a close across the red
    bar's middle. The first red 5-minute candle after 9:20 is traded like the red bar."""
    em = D.ind("ema", 1, Q["ema_n"]); p = D.ind_prev("ema", 1, Q["ema_n"]); p = p[np.isfinite(p)]
    if len(p) < 5: return []
    sl = em - np.concatenate([p[-5:], em])[:375]                                # the line's change over the last 5 minutes
    with np.errstate(invalid="ignore"):
        up = (D.C > em) & (sl >= Q["flat"]) & (sl > 0); dn = (D.C < em) & (sl <= -Q["flat"]) & (sl < 0)      # green / red line
        xl, xs = D.C < em, D.C > em                                             # trailing exit: a close back across the line
    if Q["trail_by"] == "bar":                                                  # or a close beyond the last complete 5-minute candle
        B = D.bars(5); lo5, hi5 = np.full(375, np.nan), np.full(375, np.nan)
        for j in range(1, B.n): lo5[5 * j: 5 * j + 5], hi5[5 * j: 5 * j + 5] = B.l[j - 1], B.h[j - 1]
        with np.errstate(invalid="ignore"): xl, xs = D.C < lo5, D.C > hi5
    O, H, L, C = D.O.tolist(), D.H.tolist(), D.L.tolist(), D.C.tolist(); t1 = min(T(Q["last"]), 373); out = []

    def add(s, m, ref):
        """a trade entered in minute m -> the minute it is over (stop traded, or trailing exit), None if it never is"""
        stop = _least(D, s, m, L[m - 1] if s > 0 else H[m - 1]); x = xl if s > 0 else xs      # stop: the candle before the entry candle
        if not s * (ref - stop) > 0: return None
        out.append(I(D, s, m, stop, ref=ref, sig=x))
        return next((q for q in range(m + 1, t1 + 1) if (L[q] <= stop if s > 0 else H[q] >= stop) or x[q]), None)

    def brk(h, l, k):
        """the red bar [l, h] is complete at minute k: the first later minute with a break and the line agreeing -> (side, minute, price)"""
        for m in range(k + 1, t1 + 1):
            if up[m - 1] and C[m - 1] <= h < H[m]: return 1, m, h               # breaks while the line already agrees
            if dn[m - 1] and C[m - 1] >= l > L[m]: return -1, m, l
            if up[m] and C[m] > h and C[m] > L[m - 1]: return 1, m, C[m]        # broken before: the line has now turned
            if dn[m] and C[m] < l and C[m] < H[m - 1]: return -1, m, C[m]
        return None

    r = next((k for k in range(1, 60) if C[k] < O[k]), None); b = brk(H[r], L[r], r) if r is not None else None
    q = add(*b) if b else None
    if q is not None and Q["flip"]:                                             # that trade is out: the other side past the 50% level
        if Q["mid"] == "bar": mid = (H[r] + L[r]) / 2
        else: n = 1 if Q["mid"] == "first1" else 5; mid = (max(H[:n]) + min(L[:n])) / 2; q = max(q, n - 1)
        s = -b[0]; ok, X = (up, L) if s > 0 else (dn, H)
        q = next((j for j in range(q, t1 + 1) if ok[j] and s * (C[j] - mid) > 0 and s * (C[j] - X[j - 1]) > 0), None)
        if q is not None: add(s, q, C[q])
    if Q["bar5"]:
        B = D.bars(5); j = next((j for j in range(1, B.n) if B.c[j] < B.o[j]), None)
        b = brk(float(B.h[j]), float(B.l[j]), int(B.e[j])) if j is not None else None
        if b: add(*b)
    return sorted(out, key=lambda x: x["m"])


@strat("R1-114", "9:16 red bar high or low break on 1 minute, EMA line filter", "buy",
       P=dict(maxn=3, ema_n=30, flat=1.0, flip=True, mid="bar", bar5=True, trail_by="ema", last="14:30"),
       notes="1-minute NIFTY with its 30 EMA. The 9:15 candle is ignored and the next red candle is the red bar: its high broken with the price above a rising EMA "
             "buys the ATM call of this week, its low broken below a falling EMA the ATM put; if the EMA agrees only after the break, the trade starts then. The stop "
             "is the low of the candle before the entry (its high for a put); there is no target, the option is sold when a minute closes back across the EMA. Once "
             "that trade is over, the other side is bought when a minute closes beyond the middle of the red bar with the EMA agreeing. The first red 5-minute candle "
             "after 9:20 is traded like the red bar, which makes up to three trades a day, one at a time, until 14:30.",
       filled="The lengths of the EMA lines are not spoken: 30, which the trader names for the same indicator in another video. 'Always a trailing stop' comes without "
              "a rule: here it is the close back across the EMA. A flat line means no trade: one that moved less than 1 point in five minutes. The 50% level is read "
              "as the middle of the red bar, as in the example; the middle of the day's first candle, which the indicator draws too, is not used. A stop less than 2 "
              "points from the price is moved to 2 points. The red bar must come within the first hour. No strike is named: ATM. The last entry at 14:30 and the exit "
              "at 15:15 are ours. The video shows moves of 44 to 144 points and calls 20 to 25 points a day possible; neither is a target.")
def _(D, Q): return _r114(D, Q)
