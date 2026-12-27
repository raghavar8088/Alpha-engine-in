"""Coder 27: R2-056-1 R2-090 R2-108 R2-111-2 R2-144 R2-157-1 R2-168 (straddle charts, a failed breakout, a data checklist, average pullbacks, liquidity)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, legs_intent, opt_intent, sig_from


# ------------------------------------------------------------------------------------------------------ call + put as one chart
def _combo(D, K, tf, nd=2):
    """call and put of strike K added up, as one chart of tf-minute candles (the last nd sessions and today); None if one of them was not recorded today"""
    key = ("s27combo", K, tf, nd)
    if key in D._oc: return D._oc[key]
    def bars(a, b, cut=None):
        x = np.asarray(a["cf"] + b["cf"], float); nb = 375 // tf; e = np.arange(nb) * tf + tf - 1
        if cut is not None: x[cut + 1:] = np.nan
        y = x[:nb * tf].reshape(nb, tf); f = np.isfinite(y); r = np.arange(nb); ok = f.any(1) & (e <= (374 if cut is None else cut))
        z = [y[r, np.argmax(f, 1)], np.where(f, y, -np.inf).max(1), np.where(f, y, np.inf).min(1), y[r, tf - 1 - np.argmax(f[:, ::-1], 1)]]
        return [np.where(ok, v, np.nan) for v in z], ok, e
    a, b, H = D.opt(1, K, 0), D.opt(-1, K, 0), None
    if a is not None and b is not None:
        parts, day = [[] for _ in range(4)], []
        for q in range(nd, 0, -1):
            c, p = D.opt_prev(1, K, 0, q), D.opt_prev(-1, K, 0, q)
            if c is None or p is None: continue
            z, ok, _ = bars(c, p)
            for x, v in zip(parts, z): x.append(v[ok])
            day += [q] * int(ok.sum())
        z, _, e = bars(a, b, D.cut); H = P.Hist.__new__(P.Hist); H.off, H.n, H.tf, H.D, H._c = len(day), len(e), tf, D, {}
        H.o, H.h, H.l, H.c = (np.concatenate(x + [v]) for x, v in zip(parts, z)); H.day = np.array(day + [0] * len(e))
        H.m = np.concatenate([np.full(H.off, -1), e]).astype(int); H.t0 = np.concatenate([np.full(H.off, -1), e - tf + 1]).astype(int)
    D._oc[key] = H; return H


@strat("R2-056-1", "Straddle premium above VWAP with Supertrend green: call and put bought", "buy",
       P=dict(maxn=2, t1="14:45", rr_t=2.0),
       notes="NIFTY's 9:30 price fixes the strike. Its call and put of this week are added up and read as one 15-minute chart with the day's VWAP and Supertrend. "
             "When a candle ends with the joint premium above VWAP and Supertrend green, the call and the put are bought together. Above VWAP with a red "
             "Supertrend there is no trade. Both are sold when a 15-minute candle ends under VWAP or Supertrend turns red, at the stop, at the target or at 3:15 pm.",
       filled="The trader only says that this picture suits buyers, not what to buy. On the opposite picture they sell \"in the combined\", so the buyer "
              "buys the combined: the call and the put of the charted strike. Not stated: the Supertrend setting (10, 3 is used), the stop (the lower of VWAP and "
              "the signal candle's low, 10 to 40 points of joint premium), the target (twice that) and the exit when the picture ends. The tool was shown "
              "with the monthly expiry: this week's stands in. The offered 9:20 close on a 5-minute chart is left out, as the intraday example uses 9:30 and 15 "
              "minutes. New trades until 14:45, two a day.")
def _(D, Q):
    if not np.isfinite(D.Cf[T("09:30") - 1]): return []                         # no NIFTY price by 9:30: no strike to chart
    K = D.atm(T("09:30") - 1); H, S = _combo(D, K, 15), P.straddle(D, K); out = []
    if H is None or S is None: return out
    dr = E.supertrend(H.h, H.l, H.c, 10, 3.0)[1]; J = H.today("09:29", "15:14")
    on = {i: bool(H.c[i] > S["vwap"][H.m[i]] and dr[i] > 0) for i in J}; ex = np.zeros(375, bool)
    for i in J: ex[H.m[i]] = not on[i]
    for i in J:
        if not on[i] or on.get(i - 1) or H.m[i] > T("14:45"): continue
        r = min(max(H.c[i] - min(H.l[i], S["vwap"][H.m[i]]) + 1, 10.0), 40.0)
        out.append(legs_intent(int(H.m[i]), [(1, K, 1), (-1, K, 1)], cstop_pts=float(r), ctgt_pts=float(Q["rr_t"] * r), sig=ex, tag=f"{K} straddle above VWAP, Supertrend green"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-090
def _r090(D, Q, pos, m):
    """cost after 20 points, then under the option's last finished 5-minute candle; a weak candle after 1:3 or no progress in 5 minutes closes"""
    g, x = pos.legs[0], pos.x; e, p = g["in"], pos.price(0, m); o = D.opt(g["cp"], g["K"], g["e"])
    if o is None or not np.isfinite(p): return None
    x["hi"] = max(x.get("hi", e), p); up = x["hi"] - e; c = o["cf"]
    if up >= Q["cost"]: x["lock"] = max(x.get("lock", 0.0), e)
    if up >= 3 * Q["sl"]:
        b = (m + 1) // 5 * 5; w = o["l"][b - 5:b]; w = w[np.isfinite(w)]
        if len(w) and b - 5 > pos.m0: x["lock"] = max(x["lock"], float(w.min()))
        if m > pos.m0 + 2 and c[m] < c[m - 1] and c[m] < min(c[m - 1], c[m - 2]): return "weak candle after 1 : 3"
    if p <= x.get("lock", 0.0): return "stop at cost" if x["lock"] <= e else "stop under the last candle"
    return "did not move quickly" if m - pos.m0 == Q["quick"] and p <= e else None


@strat("R2-090", "Failed breakout of the day's high: put under the green retest candle", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", prem=200.0, sl=11.0, rr_t=6.0, cost=20.0, quick=5, old=3, wait=30, tol=.0005, deep=.001), manage=_r090,
       notes="A 5-minute NIFTY candle closes above the day's high. A price that merely falls back is no reason to buy the put: on the 1-minute chart a green candle must "
             "first form at the broken high. If its low then breaks, the put with a premium near Rs 200 is bought; if instead a green candle closes above the "
             "top of the breakout, the call. Mirrored at the day's low. Stop 11 points of premium, target 1:6; the stop goes to cost after 20 points and, from 1:3 on, "
             "under the option's last 5-minute candle, or out on a weak candle.",
       filled="Only the put trade is shown; the call after a retest that holds is stated as the plan, and the mirror at the day's low is ours. "
              "The day's high must be at least three 5-minute candles old, the zone reaches from 0.05% above it to 0.1% beyond it, and the retest must come within 30 "
              "minutes. \"Leave if the zone reacts\": NIFTY closes back beyond the other end of the retest candle. \"It must go fast\": out after 5 minutes without a "
              "gain. The premium must have risen since the retest candle. The last candle is read as the option's last 5-minute one, which fits the stop shown (4 points kept "
              "at a gain of 35). Left out: the hand-drawn trend lines, and that it was a Friday with yesterday's high already passed. Until 14:45, three a day.")
def _(D, Q):
    A, out = P.hist(D, 5, 1), []; n = 375 if D.cut is None else D.cut + 1
    for i in A.today("09:30", "14:40"):
        for b in (1, -1):                                                       # b: the side of the breakout
            x = b * (A.h if b > 0 else A.l)[A.off:i]
            if not np.isfinite(x).any(): continue                               # nothing recorded yet today
            t = int(np.nanargmax(x)); lv = b * float(x[t]); m0 = int(A.m[i])
            if i - A.off - t < Q["old"] or not b * (A.c[i] - lv) > 0: continue
            top = b * float(A.h[i] if b > 0 else A.l[i]); r = None              # the breakout's own extreme; the retest candle
            for q in range(m0 + 1, min(m0 + 1 + Q["wait"], n)):
                o, h, l, c = D.O[q], D.H[q], D.L[q], D.C[q]
                if not np.isfinite(c): break
                lo, hi = (l, h) if b > 0 else (h, l); s = 0
                if r is not None: s = b if b * c > top and b * (c - o) > 0 else -b if b * (lo - r[1]) < 0 else 0
                if s:
                    K = D.by_premium(s, q, Q["prem"], 0); g = D.opt(s, K, 0) if K else None
                    if g is not None and g["cf"][q] > g["cf"][r[0]]:
                        ex = np.zeros(375, bool)
                        with np.errstate(invalid="ignore"): ex[q + 1:] = s * (D.C[q + 1:] - (r[2] if s == -b else r[1])) < 0
                        out.append(opt_intent(s, q, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["rr_t"] * Q["sl"], sig=ex, tag="breakout failed" if s == -b else "retest held, breakout goes on"))
                    break
                top = max(top, b * hi)
                if b * (c - lv) < -Q["deep"] * lv: break                        # straight through the zone: no trade
                if b * (lo - lv) <= Q["tol"] * lv and b * (c - o) > 0: r = (q, float(lo), float(hi))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-108
def _options(D, m):
    """every recorded option of this week at the end of minute m: (side, strike, contracts traded so far, open interest or NaN)"""
    if "s27opts" not in D._oc:                                                     # the recorded quotes themselves: far quicker than 42 option charts
        k = [(s, K) for K in D.strikes() for s in (1, -1) if (D.near, float(K), "C" if s > 0 else "P") in D.tape.q]
        a = np.array([D.tape.q[(D.near, float(K), "C" if s > 0 else "P")][:376, 3:] for s, K in k], float).reshape(-1, 376, 2)
        j = np.maximum.accumulate(np.where(np.isfinite(a), np.arange(376)[None, :, None], 0), axis=1)
        D._oc["s27opts"] = k, np.take_along_axis(a, j, axis=1)                      # the last value known, carried forward
    k, a = D._oc["s27opts"]
    return [(s, K, v if v == v else 0.0, o) for (s, K), (o, v) in zip(k, a[:, m + 1].tolist())]


def _five_points(D, m, lim=1.2):
    """the five free NSE figures at minute m, each +1 (buy a call), -1 (buy a put) or 0 (sideways)"""
    up, dn = D.breadth(m); mv, sec = D.moves(m), D.sectors(m); names = ("bank", "it", "oil"); X = _options(D, m)
    w = [sum(np.sign(mv[n]) for n in E.SECTORS[k] if n in mv) for k in names]
    a = 1 if up >= lim * max(dn, 1) and sum(z > 0 for z in w) >= 2 else -1 if dn >= lim * max(up, 1) and sum(z < 0 for z in w) >= 2 else 0
    def busiest(s):
        v = []
        for x in sorted((x for x in X if x[0] == s), key=lambda x: -x[2])[:5]:
            c, y = D.opt(s, x[1], 0), D.opt_prev(s, x[1], 0)
            if c is not None and y is not None and c["cf"][m] > 0 and y["cf"][374] > 0: v.append(100 * float(c["cf"][m] / y["cf"][374] - 1))
        return sum(v) / len(v) if v else 0.0
    c, p = busiest(1), busiest(-1); v = 1 if c > 0 > p else -1 if p > 0 > c else 0
    top = sorted((x for x in X if x[3] == x[3]), key=lambda x: -x[3])[:5]; k = sum(x[0] > 0 for x in top); i = 0 if len(top) < 5 else -1 if k >= 4 else 1 if k <= 1 else 0
    z = [sec.get(n, 0.0) for n in names]; h = 1 if min(z) > 0 else -1 if max(z) < 0 else 0
    dc, dp = P.oi_since_yesterday(D, m, 0)
    if dc != dc or dp != dp: dc, dp = P.oi_flow(D, m, None, 0)
    r = 1 if dp > 0 and dp >= lim * dc else -1 if dc > 0 and dc >= lim * dp else 0
    return (a, v, i, h, r), list(sec.values())


@strat("R2-108", "Five free NSE figures pick the side, entry at support or resistance", "buy",
       P=dict(maxn=2, t0="11:00", t1="15:00", rr_t=2.0),
       notes="From 11:00 five figures are read: rising against falling stocks (with banks, IT and oil and gas), whether the most traded calls or puts are dearer than yesterday, "
             "which side holds the most open contracts (that side is not bought), whether the three sectors are all green or all red, and calls against puts "
             "added at the money. If at least three say the same and at most one the opposite, the at-the-money call or put of that side is bought when a 5-minute "
             "NIFTY candle turns at a support (call) or a resistance (put). No put while every sector is green, no call while every one is red. Out the same day.",
       filled="The lesson ends with the side; entry, stop and exit are kept for a second part. \"Entry at support or resistance\" is a 5-minute candle that touches a "
              "level (yesterday's high, low and close, 15-minute turning points, round hundreds) and closes back, the stop lies behind the level (10 to 40 NIFTY points), "
              "the target is twice the risk, the strike is at the money. No limits are named, only examples (2,000 to 1,000 is clear, 1,661 to 1,539 is not): one side must "
              "be 1.2 times the other. The 50 NIFTY stocks replace the whole market, the 21 recorded strikes the full chain; the busiest five contracts are read, four of "
              "five on one side count. Left out: the choice of a forced trader when both calls and puts fall. Two trades a day.")
def _(D, Q):
    H, out, seen = P.hist(D, 5), [], {}
    for i in H.today("11:00", "15:00"):
        m = int(H.m[i]); q = (m + 1) // 15 * 15 - 1                               # new levels only come with a finished 15-minute candle
        if q not in seen: seen[q] = P.sr(D, q) if np.isfinite(D.Cf[q]) else []
        L = seen[q]
        for s in {P.color(H, i), P.pin(H, i)} - {0}:
            lv = next((x for x in (L if s < 0 else L[::-1]) if P.rejection(H, i, x, s)), None)
            if lv is None: continue
            v, sec = _five_points(D, m)
            if v.count(s) < 3 or v.count(-s) > 1 or (sec and (max(sec) < 0 if s > 0 else min(sec) > 0)): continue
            out.append(I(D, s, m, P.stop_by(D, s, m, lv), rr=Q["rr_t"], tag=f"{v.count(s)} of 5 figures, level {lv:.0f}"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-111-2
@strat("R2-111-2", "Expiry day after 2:30: straddle chart breaks out, buy the side NIFTY breaks", "buy",
       P=dict(strike="sig", days="exp_only", maxn=2, t0="14:30", t1="15:05", calm=1.0, wait=3),
       notes="Expiry day after 2:30 pm, and only if NIFTY has stayed within 1% of its opening price. The call and put of the strike nearest to NIFTY at 2:30 are added up as "
             "one 5-minute chart, which normally sinks. When a candle of it closes above its last turning point, NIFTY's own chart shows the side: above its last "
             "high the call, below its last low the put, one strike out of the money. Sold when NIFTY reaches that strike, at the stop or at 3:15 pm.",
       filled="For this second model the trader names no chart time, strike, stop or exit. The first model of the same lesson lends the 5-minute chart, the nearest "
              "out-of-the-money strike and the exit (\"as soon as it has become at the money\"). The stop is ours: behind NIFTY's breakout candle, 10 to 40 points. "
              "A turning point has two lower (higher) candles on each side. If NIFTY has broken nothing yet, its break may follow within three candles. Entries until "
              "15:05. It is a rare trade: expiry days only.")
def _(D, Q):
    if not np.isfinite(D.Cf[T("14:30") - 1]): return []                         # nothing recorded yet today
    H, N, out = _combo(D, D.atm(T("14:30") - 1), 5, 0), P.hist(D, 5, 2), []
    if H is None: return out
    for i in H.today("14:30", "15:05"):
        if P.bos(H, i, 1) is None: continue
        for j in range(i, min(i + 1 + Q["wait"], H.off + H.n)):
            q = N.off + j - H.off; m = int(H.m[j])
            if m > T("15:05") or not np.isfinite(N.c[q]): break
            a, b = P.last_swings(N, q - 1, 1, 1), P.last_swings(N, q - 1, -1, 1); s = 1 if a and N.c[q] > a[0][1] else -1 if b and N.c[q] < b[0][1] else 0
            if not s: continue
            hi, lo = P.so_far(D, m); K = D.atm(m) + 50 * s
            if max(hi - D.open, D.open - lo) <= Q["calm"] / 100 * D.open and D.quoted(s, K, m):
                out.append(I(D, s, m, P.stop_by(D, s, m, N.l[q] if s > 0 else N.h[q]), tgt=K, K=K, e=0, tag="straddle and NIFTY break out" + (" upwards" if s > 0 else " downwards")))
            break
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-144
@strat("R2-144", "First test of the 9 EMA for a scalp, first test of the 20 EMA for the trend", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", wide=.4, wait=5, least=.10, most=.40),
       notes="5-minute NIFTY with the 9 and 20 EMA. After big candles in one direction the two averages spread apart. The first time NIFTY then comes back to the 9 "
             "EMA, the option of the trend's side, one strike out of the money, is bought as soon as its own 1-minute price is at its 20 EMA: a scalp, sold at the option's "
             "previous high. The first test of the 20 EMA is bought in the same way to ride the trend, until the averages cross back. After one winning trade the day is over.",
       filled="Only a put scalp is shown; the trader states the rule for any good trend, so calls mirror it. A strong trend is at least one big candle in the last "
              "three, and averages 0.4 average candles apart and widening for two candles. The limit order is played as a purchase within five minutes "
              "after the touch; if the premium does not come down to its average, or NIFTY is 10 points through the 20 EMA by then, there is no trade. The previous high counts as a target between 10% and 40% above "
              "the price paid, the range the trader names for scalps. No stop is stated: it lies behind the 20 EMA, 10 to 40 NIFTY points. The trend ride has no "
              "exit rule: the cross back of the two averages is ours. Trades until 14:45, at most three a day.")
def _(D, Q):
    H, out = P.hist(D, 5), []; f, g = H.ind("ema", 9), H.ind("ema", 20)
    with np.errstate(invalid="ignore"): back = {s: sig_from(D, 5, s * (f - g)[H.off:] < 0) for s in (1, -1)}
    def buy(s, q, far, first):
        K = D.atm(q) + 50 * s; X = P.opt_chart(D, s, K, 0, 1, 1)
        if X is None: return
        e = X.ind("ema", 20)
        for m in range(q, min(q + Q["wait"], 375)):
            k = X.off + m
            if not X.l[k] <= e[k]: continue
            c = float(X.c[k]); hi = float(np.nanmax(X.h[X.off:k + 1])); kw = dict(ptgt=min(max(hi, c * (1 + Q["least"])), c * (1 + Q["most"]))) if first else dict(sig=back[s])
            if s * (D.Cf[m] - far) > -10: out.append(I(D, s, m, P.stop_by(D, s, m, far), K=K, e=0, max_wins=1, tag="first test of the 9 EMA" if first else "first test of the 20 EMA", **kw))
            return
    for s in (1, -1):
        armed = nine = False                                                    # the averages have spread; the 9 EMA has been tested
        for i in range(max(H.off - 40, 4), H.off + H.n):
            d = s * (f[i - 1] - g[i - 1])
            if not d > 0: armed = nine = False; continue
            if not armed:
                armed = d > s * (f[i - 2] - g[i - 2]) > s * (f[i - 3] - g[i - 3]) and d >= Q["wide"] * H.atr(i - 1) and any(P.strong(H, k) == s for k in (i - 1, i - 2, i - 3)) and s * ((H.l if s > 0 else H.h)[i - 1] - f[i - 1]) > 0
                nine = False
                if not armed: continue
            if i < H.off: z = np.array([H.l[i] if s > 0 else H.h[i]]); a = 0
            else: a = int(H.t0[i]); z = (D.L if s > 0 else D.H)[a:a + 5]
            for w, first in ((f[i - 1], True), (g[i - 1], False)):
                if first == nine: continue                                      # the 9 EMA first, then the 20 EMA
                with np.errstate(invalid="ignore"): t = np.flatnonzero(s * (z - w) <= 0)
                if not len(t): break
                if i >= H.off and T("09:20") <= a + int(t[0]) <= T("14:45"): buy(s, a + int(t[0]), float(g[i - 1]), first)
                if first: nine = True
                else: armed = nine = False
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-157-1
def _daily_marks(D, tol=.0006):
    """the levels drawn on the daily chart: yesterday's high, low and close, the turning days of the last 60 sessions, and the close before each gap of the last 20"""
    if "s27marks" not in D._oc:
        d = D.daily_series(60); n = len(d); L = [D.PH, D.PL, D.PC]
        for i in range(2, n - 2):
            if d[i, 1] >= d[i - 2:i + 3, 1].max(): L.append(d[i, 1])
            if d[i, 2] <= d[i - 2:i + 3, 2].min(): L.append(d[i, 2])
        L += [d[i - 1, 3] for i in range(max(n - 20, 1), n) if d[i, 0] > d[i - 1, 1] or d[i, 0] < d[i - 1, 2]]; out = []
        for x in sorted(float(x) for x in L if x == x):
            if out and x - out[-1][-1] <= tol * x: out[-1].append(x)
            else: out.append([x])
        D._oc["s27marks"] = [float(np.mean(g)) for g in out]
    return D._oc["s27marks"]


def _fake_out(H, i, s, back):
    """the last candle within `back` candles up to i that went beyond a swing low (s 1; -1: a swing high), with a close back on the right side within two candles -> (index, level) or None"""
    x = H.l if s > 0 else H.h
    for q in range(i, max(i - back, H.off, 1) - 1, -1):
        L = P.last_swings(H, q - 1, -s, 1)
        if L and s * (x[q] - L[0][1]) < 0 <= s * (H.c[q - 1] - L[0][1]) and any(s * (H.c[z] - L[0][1]) > 0 for z in range(q, min(q + 3, i + 1))): return q, L[0][1]
    return None


@strat("R2-157-1", "Stop hunt inside the range, then the break of a swing high", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", back=18, slack=.0004),
       notes="Daily levels are marked: yesterday's high, low and close, old turning days and the edges of gaps. NIFTY has broken one of them upwards today: it is now "
             "the base, the next level above is the target. On 5-minute candles the trader waits until a swing low inside this range is faked out, does not buy yet, and buys "
             "the call on the first close above a swing high, with the stop under the last low taken out. Half is sold at the next level, half at the one after it, "
             "what is left at 3:15 pm. Puts mirror it.",
       filled="Only the long side is taught in full; for shorts the trader wants a hunt above a high, so the mirror is played. \"Marked levels\" were drawn by hand: here they "
              "are the turning days of the last 60 sessions, yesterday's three prices and the closes before the gaps of the last 20 sessions. A swing low has two "
              "higher candles on each side; a fake-out closes back above it within two candles and counts for an hour and a half. The first target must be at least as "
              "far as the stop; without a second level the second half has twice the distance. The strike is not stated: at the money. Of the two charts offered (15 and 5 "
              "minutes) the 5-minute one is used. Trades until 14:45, two a day.")
def _(D, Q):
    H, L, out = P.hist(D, 5), _daily_marks(D), []
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            if P.bos(H, i, s) is None: continue
            z = _fake_out(H, i, s, Q["back"])
            if z is None: continue
            x = H.l if s > 0 else H.h; far = s * float(np.nanmin(s * x[z[0]:i + 1])); m = int(H.m[i]); c = float(D.Cf[m]); slack = Q["slack"] * c
            base = [y for y in L if s * (far - y) >= -slack]                    # the nearest level behind the low that was taken
            if not base: continue
            b = max(base, key=lambda y: s * y)
            if min(s * D.PC, float(np.nanmin(s * H.c[H.off:i + 1]))) > s * b + slack: continue      # NIFTY has not come through it since yesterday
            st = P.stop_by(D, s, m, far, 5.0, 300.0); r = abs(c - st); g = sorted((y for y in L if s * (y - c) >= r), key=lambda y: s * y)
            if not g: continue
            out.append(I(D, s, m, st, tgt=g[0], itgt2=float(g[1] if len(g) > 1 else c + 2 * (g[0] - c)), tag=f"stop hunt, base {b:.0f}"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-168
@strat("R2-168", "9/21 EMA cross, entered only on the break of a pullback or swing point", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, near=.0025, back=40, room=5.0),
       notes="5-minute NIFTY with the 9 and 21 EMA; an upward cross alone is not bought. If a recent swing high with a strong rejection candle lies close above, the call is "
             "bought only when a candle closes above it. Otherwise the trader waits for a pullback that touches the averages and buys when a candle closes above the high of "
             "the pullback candle; without a pullback, above the last swing high. If nothing breaks before the averages cross back, there is no trade. The stop lies a "
             "little beyond the slower average, the target is 1:2, and puts mirror it.",
       filled="Not stated: the chart (5 minutes) and the strike (at the money). A strong rejection is a candle whose wick is at least twice its body. Close and recent mean "
              "within 0.25% of NIFTY's price and within the last 40 candles; the trader ignores points far away or long ago. A break is a 5-minute close, as the trader says for the "
              "swing point, and is used for the pullback too. \"A little beyond, not tight\" is 5 points behind the 21 EMA, at least 10 and at most 40 from the "
              "price. One entry a cross, only crosses of the day itself, two trades a day until 14:45. The channel's paid indicator is not needed for the rule.")
def _(D, Q):
    H, out = P.hist(D, 5), []; f, g = H.ind("ema", 9), H.ind("ema", 21); n = H.off + H.n; X = [(i, P.cross(f, g, i)) for i in range(H.off, n)]; X = [x for x in X if x[1]]
    for k, (x, s) in enumerate(X):
        far, near = (H.h, H.l) if s > 0 else (H.l, H.h); c0 = float(H.c[x]); trig = None; end = X[k + 1][0] if k + 1 < len(X) else n
        S = [p for a, p, q, known in P.swings(H) if q == s and known <= x and a >= x - Q["back"] and 0 < s * (p - c0) <= Q["near"] * c0 and P.pin(H, a) == -s and s * p >= np.nanmax(s * H.c[a:x + 1])]
        for j in range(x + 1, end):
            if not np.isfinite(H.c[j]) or H.m[j] > T("14:45"): break
            why = None
            if S: why = "rejection point broken" if s * (H.c[j] - S[-1]) > 0 else None
            elif trig is not None: why = "pullback broken" if s * (H.c[j] - trig) > 0 else None
            elif P.bos(H, j, s) is not None: why = "last swing point broken"
            if why:
                m = int(H.m[j]); out.append(I(D, s, m, P.stop_by(D, s, m, g[j] - s * Q["room"]), rr=Q["rr_t"], tag=f"{why} after the cross")); break
            if s * (near[j] - (max(f[j], g[j]) if s > 0 else min(f[j], g[j]))) <= 0: trig = float(far[j])
    return out
