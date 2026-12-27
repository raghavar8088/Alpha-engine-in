"""Coder 13: R1-221 R2-022-1 R2-032 R2-066 R2-073 R2-084 R2-206 (breaks of the first range, an EMA pullback, Fibonacci steps, VWAP bands)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, first_break, opt_vwap


def _through(D, level, s, a, b):
    """the minutes a .. b in which NIFTY trades through the level in direction s, coming from its other side"""
    x = D.H if s > 0 else D.L; a, b = max(int(a), 1), min(int(b), 374)
    if b < a: return []
    with np.errstate(invalid="ignore"): f = np.flatnonzero((s * (x[a:b + 1] - level) > 0) & (s * (D.Cf[a - 1:b] - level) <= 0))
    return [a + int(q) for q in f]


def _fits(D, s, m, stop, tgt):
    """the price at the end of minute m still stands between the stop and the target"""
    c = D.Cf[m]; return s * (c - stop) >= 3 and s * (tgt - c) >= 3


@strat("R1-221", "9:45 break of the first six 5-minute candles while the Bollinger Bands widen", "buy",
       P=dict(maxn=2, t0="09:45", t1="11:15", rr_t=2.0, big=0.4),
       notes="5-minute NIFTY with Bollinger Bands (20, 2) and the 9 EMA. The first six candles are left alone; the high and low of all six and of the last "
             "three of them are marked. From 9:45 to 11:15, only while the bands widen: the break of the six candles' high buys the ATM call, stop at "
             "the low of the last three; the break of the six candles' low (after a large gap: of the last three candles' low) buys the ATM put, stop at "
             "the high of the last three. Target twice the stop, out after one hour at the latest, at most two trades a day.",
       filled="The video names no option: the ATM option of this week is bought. The bands must 'open out after a squeeze', without a number: here they are "
              "wider than six candles (half an hour) before. The 9 EMA is shown as support or resistance without a rule of its own: NIFTY must stand on the "
              "trade's side of it. A large gap is not measured: 0.4% here (about 100 points); the buy side keeps the six candles' high even then, as in the "
              "gap-up example. The sell stop is called the high of the six candles and of the last three, one price in the example: the last three is "
              "used, as on the buy side. The one-hour limit is said for a trade that does not move; it holds for every trade here, as only the morning is "
              "wanted. Gap days are only preferred and flat openings allowed, so no day is left out for its opening.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; lo_, _m, up_ = H.ind("bb", 20, 2.0); w = up_ - lo_; e = H.ind("ema", 9); out = []
    if not np.isfinite(H.c[a:a + 6]).all() or a < 6: return out
    hi, lo, h3, l3 = float(H.h[a:a + 6].max()), float(H.l[a:a + 6].min()), float(H.h[a + 3:a + 6].max()), float(H.l[a + 3:a + 6].min())
    for s, lv, st in ((1, hi, l3), (-1, l3 if abs(D.gap) >= Q["big"] else lo, h3)):
        for m in _through(D, lv, s, T("09:45"), T("11:15")):
            i = P.at(H, m)
            if w[i] > w[i - 6] and s * (lv - e[i]) > 0 and _fits(D, s, m, st, lv + s * Q["rr_t"] * abs(lv - st)):
                out.append(I(D, s, m, st, rr=Q["rr_t"], ref=lv, hold_min=60, tag="first half hour broken, bands widening")); break
    return sorted(out, key=lambda x: x["m"])


@strat("R2-022-1", "9/21 EMA crossover, break of the first pullback, 5-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, near=12, cap=.0035),
       notes="5-minute NIFTY with the 9 and the 21 EMA. After the 9 crosses above the 21, the first pullback is awaited: a turning high and a dip from it in "
             "which no candle closes below the 21 EMA. When NIFTY breaks the pullback's high (and the last turning high just before the crossover, if that "
             "one is higher) the ATM call is bought; the mirror after a cross downwards buys the ATM put. Stop at the pullback's turning point, target "
             "1:2. Pullbacks from before the crossover do not count, and a close beyond the 21 EMA ends the setup.",
       filled="The video names no option: the ATM option of this week is bought. It teaches on gold's chart, 5 minutes for the day. A pullback's high is a "
              "candle higher than the two on each side. A reversal point is 'close' to the crossover within 12 candles (one hour) before it. Gold stops "
              "are kept to about 160 pips ($16, some 0.35% of the price then): here at most 0.35% of NIFTY (about 85 points), at least 10 points. "
              "Trailing to 1:3 or 1:4 is offered as a choice: the trader's standard, 1:2, is played. Hours 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); a, b = H.ind("ema", 9), H.ind("ema", 21); n = len(H.c); out = []; X = []
    for i in range(1, n):
        s = P.cross(a, b, i)
        if s: X.append((i, s))
    SW = P.swings(H, 2)
    for q, (x, s) in enumerate(X):
        nx = X[q + 1][0] if q + 1 < len(X) else n; pb = next((z for z in SW if z[2] == s and z[0] >= x), None)
        if nx < H.off or pb is None: continue
        j, top, _s, known = pb
        with np.errstate(invalid="ignore"): f = np.flatnonzero(s * (H.c[x + 1:nx] - b[x + 1:nx]) < 0)
        dead = x + 1 + int(f[0]) if len(f) else nx                              # closed beyond the 21 EMA, or crossed back
        if known >= dead or dead < H.off: continue
        old = [z[1] for z in SW if z[2] == s and x - Q["near"] <= z[0] < x]     # the reversal point just before the crossover
        lv = top if not old else s * max(s * top, s * old[-1]); ext = H.h if s > 0 else -H.l
        if known < H.off - 1 and (ext[known + 1:H.off] > s * lv).any(): continue          # broken on an earlier day
        m0 = int(H.m[known]) + 1 if known >= H.off else 0; m1 = int(H.m[dead]) if dead < n else 375
        with np.errstate(invalid="ignore"): g = np.flatnonzero(s * ((D.H if s > 0 else D.L)[m0:m1] - lv) > 0)
        if not len(g) or not T("09:20") <= m0 + g[0] <= T("14:45"): continue
        m = m0 + int(g[0]); i = P.at(H, m); w = (H.l if s > 0 else -H.h)[j + 1:i + 1]; v = (D.L if s > 0 else -D.H)[(int(H.m[i]) + 1 if i >= H.off else 0):m + 1]
        st = P.stop_by(D, s, m, s * float(np.nanmin(np.concatenate([w, v]))), least=10, most=Q["cap"] * D.Cf[m])
        if _fits(D, s, m, st, lv + s * Q["rr_t"] * abs(lv - st)): out.append(I(D, s, m, st, rr=Q["rr_t"], ref=float(lv), tag="first pullback after the 9/21 cross broken"))
    return sorted(out, key=lambda x: x["m"])


@strat("R2-032", "15-minute opening range breakout, stop one range, target two", "buy",
       P=dict(maxn=2, t0="09:30", t1="15:10", rr_t=2.0),
       notes="The high and low of NIFTY's first 15 minutes (9:15 to 9:30) are marked. From 9:31 the first 1-minute candle that closes above the high buys the "
             "ATM call, the first that closes below the low buys the ATM put. The stop is one full range behind the broken border, the target two ranges "
             "beyond it; what reaches neither is closed at 3:15 pm. There is no other filter; each side is taken once a day.",
       filled="The video names no option (it says futures or options): the ATM option of this week is bought. It tests two pairs of exits: the first one, "
              "stop one range and target two, is played; the other is half a range and one range. Whether a touch or a close makes the break is not said: a "
              "1-minute close. Long and short are tested apart from each other: here they share one account, one position at a time. An example "
              "enters at 3:03 pm, so the afternoon stays open: entries until 3:10 pm.")
def _(D, Q):
    hi, lo = P.first_range(D, 15); out = []
    for s, lv, st in ((1, hi, lo), (-1, lo, hi)):
        x = first_break(D, hi, lo, "09:30", "15:10", side=s)
        if x and _fits(D, s, x[1], st, lv + s * Q["rr_t"] * (hi - lo)): out.append(I(D, s, x[1], st, rr=Q["rr_t"], ref=lv, tag="first 15 minutes broken"))
    return sorted(out, key=lambda x: x["m"])


class _Daily:
    """the days before today as candles, for P.structure"""
    def __init__(self, D, n=60): d = D.daily_series(n); self.h, self.l, self._c = d[:, 1], d[:, 2], {}


def _major(D, m):
    """the major trend: +1 / -1 by the majority of the daily, the 4-hour and the hourly chart (higher highs and higher lows, or lower ones), else 0"""
    if "day13" not in D._oc: d = _Daily(D); D._oc["day13"] = P.structure(d, len(d.h) - 1)
    v = D._oc["day13"]
    for tf, nd in ((240, 40), (60, 20)): H = P.hist(D, tf, nd); v += P.structure(H, P.at(H, m))
    return (v > 0) - (v < 0)


def _turns(H, k):
    """turning points that stand out from k candles on each side: {1: highs, -1: lows}, each (known at, index, price); as P.swings, for long rows"""
    out = {}
    for side, x in ((1, H.h), (-1, -H.l)):
        if len(x) <= 2 * k: out[side] = (np.zeros(0, int), np.zeros(0, int), np.zeros(0)); continue
        w = np.lib.stride_tricks.sliding_window_view(x, 2 * k + 1); c = x[k:-k]
        with np.errstate(invalid="ignore"): f = np.flatnonzero((c > w[:, :k].max(1)) & (c >= w[:, k + 1:].max(1))) + k
        out[side] = (f + k, f, side * x[f])
    return out


@strat("R2-066", "1-minute Fibonacci 0.5 to 0.618 pullback with the major trend", "buy",
       P=dict(maxn=3, t0="09:30", t1="14:45", k=5, leg=30.0, rr_t=2.0, lock=1.5),
       notes="1-minute NIFTY, only with the major trend (higher highs and higher lows, or lower ones, on the daily, 4-hour and hourly charts). After a swing that "
             "broke the last turning point, the Fibonacci tool is drawn over it. When the price comes back into the 0.5 to 0.618 zone and a candle closes "
             "out of it again in the trend's direction, the ATM call (uptrend) or put (downtrend) is bought; a swing whose zone is closed through is "
             "left. Stop at the swing's start, target 1:2; from 1:1.5 on the stop locks the profit in. Trades from 9:30, none between 11:30 and 1 pm, three a "
             "day at most, and the day ends after two losses.",
       filled="The target is spoken as 1:1.5 or 1:2 (some examples book 1:1): 1:2 is used, and once 1:1.5 is reached the stop follows half a risk behind the "
              "best price. Which swing to draw is not said: turning points with 5 candles on each side, at least 30 NIFTY points apart, as the smallest one "
              "shown (about 65 Bank Nifty points). The majority of the three charts gives the trend; without one there is no trade. Of the two entries, in "
              "the zone or safer on the way out of it, the second is played. The nearer Fibonacci stop for calls, open interest (named without a rule) and the "
              "personal daily target are left out. Three or four trades are allowed: three. ATM option of this week, last entry 14:45.")
def _(D, Q):
    H = P.hist(D, 1, 1); S = _turns(H, Q["k"]); out = []; clr = np.sign(H.c - H.o)
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i]); s = int(clr[i])
        if not s or T("11:30") <= m < T("13:00"): continue
        kn, ix, px = S[-s]; q = int(np.searchsorted(kn, i, side="right")) - 1    # the swing starts at the last known turn against the trend
        if q < 0: continue
        a, pa = int(ix[q]), float(px[q]); far = H.h if s > 0 else -H.l; b = a + 1 + int(np.nanargmax(far[a + 1:i])); pb = float(H.h[b] if s > 0 else H.l[b])
        z5, z6 = P.fib(pa, pb, .5), P.fib(pa, pb, .618); near = H.l if s > 0 else H.h
        if s * (pb - pa) < Q["leg"] or s * (near[i] - z5) > 0 or not s * (H.c[i] - z5) > 0: continue
        _k, jx, jp = S[s]; q2 = int(np.searchsorted(jx, a)) - 1
        if q2 < 0 or s * (pb - jp[q2]) <= 0: continue                              # no break of structure
        w = slice(b + 1, i); c, back = H.c[w], s * (near[w] - z5) <= 0
        if (s * (c - z6) < 0).any() or (back & (clr[w] == s) & (s * (c - z5) > 0)).any() or _major(D, m) != s: continue      # closed through, or used already
        st = P.stop_by(D, s, m, pa, least=5, most=400); r = abs(D.Cf[m] - st)
        out.append(I(D, s, m, st, rr=Q["rr_t"], itrail=(Q["lock"] * r, (Q["rr_t"] - Q["lock"]) * r), max_losses=2, tag="back out of the 0.5-0.618 zone"))
    return out


def _vwap_bands(D):
    """VWAP of the day and its standard deviation, minute by minute: NIFTY's prices weighted with the contracts traded in this week's options near the money"""
    tp = (D.H + D.L + D.C) / 3; ok = np.isfinite(tp); v = np.where(ok, P.volume(D), 0.0); x = np.where(ok, tp - D.open, 0.0); cv = np.cumsum(v)
    with np.errstate(invalid="ignore", divide="ignore"): a = np.cumsum(v * x) / cv; sd = np.sqrt(np.maximum(np.cumsum(v * x * x) / cv - a * a, 0.0))
    return D.open + a, sd


@strat("R2-073", "Back inside the 2 standard deviation VWAP band, out at VWAP", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", pstop=.15, k=2.0, least=1.0),
       notes="5-minute NIFTY with the day's VWAP and its bands at 2 standard deviations. A red candle closes below the lower band and the next candle is green and "
             "closes above the band again: when NIFTY breaks the green candle's high, the ATM call is bought, if VWAP is at least as far away as the lower low "
             "of the two candles. The mirror at the upper band buys the ATM put. Out as soon as NIFTY touches the VWAP line, when the two candles' low (for "
             "puts: high) breaks, or at a loss of 15% of the premium; what is left is closed at 3:15 pm.",
       filled="The chart taught is the NIFTY future's, which is not recorded: VWAP and bands are NIFTY's own prices weighted with the contracts traded in this week's "
              "options near the money. For options only the call is named; the short side is shown on a share, so its mirror buys the ATM put. Two stops are "
              "spoken, the two candles' low, and 10% or 15% of the option's price: both are set, with 15%. Reward to risk 'at least 1:1 or 1:1.5': 1:1 is asked. "
              "How long the signal holds is not said: until the stop level is touched. The far band as a second target is meant for option selling and left "
              "out. This week's expiry, 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    B = D.bars(5); vw, sd = _vwap_bands(D); e = B.e; end = T("14:45") + 1; out = []
    for s in (1, -1):
        edge = (vw - s * Q["k"] * sd)[e]; with_s, against = (D.H, D.L) if s > 0 else (D.L, D.H)
        with np.errstate(invalid="ignore"):
            f = (s * (B.c[:-1] - B.o[:-1]) < 0) & (s * (B.c[:-1] - edge[:-1]) < 0) & (s * (B.c[1:] - B.o[1:]) > 0) & (s * (B.c[1:] - edge[1:]) > 0); hit = s * (with_s - vw) >= 0
        for j in np.flatnonzero(f) + 1:
            trig, st = (float(B.h[j]), float(min(B.l[j - 1], B.l[j]))) if s > 0 else (float(B.l[j]), float(max(B.h[j - 1], B.h[j]))); a = int(e[j]) + 1
            with np.errstate(invalid="ignore"): go, lost = np.flatnonzero(s * (with_s[a:end] - trig) > 0), np.flatnonzero(s * (against[a:end] - st) <= 0)
            if not len(go) or (len(lost) and lost[0] <= go[0]): continue
            m = a + int(go[0])
            if s * (vw[m] - trig) >= Q["least"] * abs(trig - st) and _fits(D, s, m, st, vw[m]): out.append(I(D, s, m, st, ref=trig, sig=hit, tag="back inside the VWAP band"))
    return sorted(out, key=lambda x: x["m"])


STEPS = (.382, .618, .886)


def _ladder(D, Q, pos, m):
    """the stop follows from target to target: at the first one to the entry, at the second to the first, at the third to the second"""
    s, ref = pos.s, pos.ref; L = [v for v in (D.open * (1 + s * f / 100) for f in STEPS) if s * (v - ref) >= 10]; best = pos.x.get("best", ref)
    k = sum(s * (best - v) >= 0 for v in L); near, far = (D.L[m], D.H[m]) if s > 0 else (D.H[m], D.L[m])
    if k and s * (near - (ref if k == 1 else L[k - 2])) <= 0: return "stop moved with the targets"
    if far == far: pos.x["best"] = float(s * max(s * best, s * far))
    return None


@strat("R2-084", "Day open plus or minus Fibonacci steps of a 1% move", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", step=.236, last=1.0), manage=_ladder,
       notes="All levels come from NIFTY's opening price: the buy level 0.236% above it, the sell level 0.236% below it, targets 0.382%, 0.618%, 0.886% and 1% away "
             "from it. After 9:30 the ATM call is bought when NIFTY trades above the buy level, the ATM put when it trades below the sell level. When the "
             "first target is reached the stop moves to the entry, at the second to the first target, at the third to the second; at 1% the trade is closed.",
       filled="No first stop is given: the day's open, from which every level is counted, but at most 40 NIFTY points away (so 40 as a rule). 'Push the stop into "
              "the profit zone and let it decide where to book' is played as the steps above; a target less than 10 points from the entry is passed over. The "
              "trader says to choose the days but not how: every day is played. They time positional options with these levels; the sheet itself is for the "
              "day, so the trade ends at 3:15 pm. If NIFTY already stands beyond a level at 9:30, it is bought then. The strike (ATM, this week), last entry "
              "14:45 and two trades a day are ours.")
def _(D, Q):
    out = []; a = T("09:30")
    for s in (1, -1):
        lv, tg = (float(D.open * (1 + s * f / 100)) for f in (Q["step"], Q["last"]))
        for m in ([a] if s * ((D.H if s > 0 else D.L)[a] - lv) > 0 else []) + _through(D, lv, s, a + 1, T("14:45")):
            st = P.stop_by(D, s, m, D.open)
            if _fits(D, s, m, st, tg): out.append(I(D, s, m, st, tgt=tg, tag="0.236% from the open passed"))
    return sorted(out, key=lambda x: x["m"])


@strat("R2-206", "15-minute opening range, retest, option above its VWAP and 9 EMA", "buy",
       P=dict(strike="sig", maxn=2, t0="09:45", t1="14:45", rr_t=2.0, tol=.0005),
       notes="15-minute NIFTY; the range is the high and low of 9:15 to 9:30, and inside it there is no trade. A candle must close outside the range (a wick is not "
             "enough), then the price comes back to the broken border and a candle closes in the direction of the break. When NIFTY breaks that candle's "
             "high, the ATM call is bought; the mirror below the range buys the ATM put. At that moment the option must trade above its own VWAP and 9 "
             "EMA, and NIFTY on the trade's side of its 9 EMA. Stop at the retest candle's other end, target 1:2.",
       filled="The entry candle's length is not stated clearly; the chart shown is called the 15-minute one, so all candles are 15 minutes, the option's too. 'Back "
              "at the level' means within 0.05% (about 12 points). The stop at 'the previous candle' is read as the retest candle, the last one before the "
              "entry. The target is given as 1:2 or 1:3: 1:2. The entry waits until the stop level is touched or a newer retest candle comes. The strike (at the "
              "money when the retest candle closes, this week), last entry 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 15); a = H.off; e9 = H.ind("ema", 9); out = []; end = T("14:45")
    if not H.n or not np.isfinite(H.c[a]): return out
    for s, lv in ((1, float(H.h[a])), (-1, float(H.l[a]))):
        tol = Q["tol"] * lv; broken = False; R = []; with_s, against = (D.H, D.L) if s > 0 else (D.L, D.H)
        for i in H.today("09:31", "14:45"):
            d = s * (H.c[i] - lv)
            if not broken: broken = bool(d > 0)
            elif d < -tol: broken = False                                          # closed back inside: the break has failed
            elif d > 0 and P.color(H, i) == s and s * ((H.l[i] if s > 0 else H.h[i]) - lv) <= tol: R.append(i)
        for q, i in enumerate(R):
            m0 = int(H.m[i]); trig, st = (float(H.h[i]), float(H.l[i])) if s > 0 else (float(H.l[i]), float(H.h[i])); b = min(int(H.m[R[q + 1]]), end) if q + 1 < len(R) else end
            with np.errstate(invalid="ignore"): go, lost = np.flatnonzero(s * (with_s[m0 + 1:b + 1] - trig) > 0), np.flatnonzero(s * (against[m0 + 1:b + 1] - st) <= 0)
            if not len(go) or (len(lost) and lost[0] <= go[0]): continue
            m = m0 + 1 + int(go[0]); K = D.atm(m0); o = D.opt(s, K, 0); O = P.opt_chart(D, s, K, 0, 15)
            if o is None or O is None or not s * (D.Cf[m] - e9[P.at(H, m)]) > 0: continue
            px = o["cf"][m]
            if px > opt_vwap(o)[m] and px > O.ind("ema", 9)[P.at(O, m)] and _fits(D, s, m, st, trig + s * Q["rr_t"] * abs(trig - st)):
                out.append(I(D, s, m, st, rr=Q["rr_t"], ref=trig, K=K, e=0, tag="retest of the 15-minute range"))
    return sorted(out, key=lambda x: x["m"])
