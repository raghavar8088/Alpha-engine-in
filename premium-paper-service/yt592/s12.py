"""Batch B1: 51 rows on chart patterns, zones and levels (part 1), completed: V21 .. V298-2."""
import numpy as np
from yt592 import eng as E, pats as P
from yt592.kit import strat, T, I, opt_intent, legs_intent, sig_from, opt_bars, vwap_arr, daily_ind, NAN


# ------------------------------------------------------------------------------------------------------ helpers of this file
def _sr(D, m, own=True):
    """the support and resistance levels (P.sr) as they stood at the last finished quarter hour; made once for each"""
    q = max((int(m) + 1) // 15 * 15 - 1, 0); k = ("b1sr", q, own)
    if k not in D._oc: D._oc[k] = P.sr(D, q, own=own) if np.isfinite(D.Cf[q]) else []
    return D._oc[k]


def _next(D, s, m, gap, own=True):
    """the next level on side s of the price, at least gap points away; NaN without one"""
    u, d = P.around(_sr(D, m, own), float(D.Cf[m]), gap); return u if s > 0 else d


def _swing_exit(D, H, s, m, k=1):
    """bool [375]: NIFTY trades back through the last confirmed swing low (s 1) / high (s -1) made after minute m; the level only moves with
    the trade"""
    lv, best = np.full(375, np.nan), NAN
    for a, p, q, kn in P.swings(H, k):
        if q == -s and a >= H.off and H.m[a] > m and (best != best or s * (p - best) > 0): best = p; lv[int(H.m[kn]) + 1:] = p
    with np.errstate(invalid="ignore"): return (D.L < lv) if s > 0 else (D.H > lv)


def _turns(h, l, k):
    """the confirmed turning points of a chart as P.swings finds them, in one go: (indices of the highs, of the lows)"""
    if len(h) < 2 * k + 1: return np.zeros(0, int), np.zeros(0, int)
    W = np.lib.stride_tricks.sliding_window_view; a, b = W(h, 2 * k + 1), W(l, 2 * k + 1); i = np.arange(k, len(h) - k)
    with np.errstate(invalid="ignore"):
        return i[(a[:, k] > a[:, :k].max(1)) & (a[:, k] >= a[:, k + 1:].max(1))], i[(b[:, k] < b[:, :k].min(1)) & (b[:, k] <= b[:, k + 1:].min(1))]


def _first(mask, m0):
    """the first minute of a bool slice that starts at minute m0; None without one"""
    f = np.flatnonzero(mask); return m0 + int(f[0]) if len(f) else None


# ------------------------------------------------------------------------------------------------------ V21 .. V92
def _v21_exit(D, Q, pos, m):
    """an hourly candle closes through the last swing point: the structure has changed"""
    H = P.hist(D, 60, 20); i = P.at(H, m)
    if i < H.off or H.m[i] != m: return None
    L = P.last_swings(H, i, -pos.s, 1, 2); return "structure changed" if L and pos.s * (H.c[i] - L[0][1]) < 0 else None


@strat("V21", "Five-filter pullback on the 1-hour chart (Bharat Jhunjhunwala)", "buy",
       P=dict(expiry="next", maxn=1, t0="09:20", t1="15:00", wait=5, rsi=30.0), manage=_v21_exit,
       notes="Hourly NIFTY, trades held for days. In an uptrend (rising swing highs and lows) price comes back to between 23.6% and 38.2% of the last "
             "rise, without an hourly close below 38.2%, and the RSI does not fall under 30. After a hammer, a bullish engulfing or "
             "an inside bar there, the call is bought when NIFTY passes the small high above that candle within the next 5 hours. Stop under the low of "
             "the pullback; half leaves at 2:1, the rest when an hourly candle closes under the last swing low, after 5 sessions at the latest. The "
             "mirror in a downtrend (the RSI stays under 70) buys the put; it is a rare trade, two or three a quarter.",
       filled="Options with 25 or more days to expiry are not recorded: next week's ATM option stands in, for at most 5 sessions. The volume profile "
              "filter is left out: the trader calls it optional and NIFTY has no volume of its own. Swing points were picked by eye: here a turning point "
              "with two lower (higher) hourly candles on each side. The trader wants the RSI to hold its 30 to 40 area (puts: to stop at 50 to 60): only "
              "'not oversold' and 'not overbought' are asked for, as so small a pullback almost never brings the RSI down there. The 1% risk rule becomes one position of two lots.")
def _(D, Q):
    H = P.hist(D, 60, 20); r = H.ind("rsi", 14); out = []
    for j in range(max(H.off - Q["wait"], 20), H.off + H.n):
        if not np.isfinite(H.c[j]): continue
        for s in (1, -1):
            low, high = (H.l, H.h) if s > 0 else (H.h, H.l); L = P.last_swings(H, j, -s, 2, 2)
            if len(L) < 2 or not s * (L[0][1] - L[1][1]) > 0: continue                                          # the lows rise
            (a, lo), _o = L; t = a + int(np.argmax(s * high[a:j + 1])); top = float(high[t]); old = [p for x, p in P.last_swings(H, j, s, 6, 2) if x < a]
            if t >= j or t - a < 2 or not old or not s * (top - old[0]) > 0: continue                           # and the last high was passed
            z1, z2, w = P.fib(lo, top, .236), P.fib(lo, top, .382), slice(t + 1, j + 1)
            if s * (s * min(s * low[w]) - z1) > 0 or (s * (H.c[w] - z2) < 0).any() or not (P.pin(H, j) == s or P.engulf(H, j) == s or P.inside(H, j)): continue
            x = np.nanmin(r[w]) if s > 0 else 100 - np.nanmax(r[w])
            if x < Q["rsi"]: continue
            trig, base = s * max(s * high[j - 1:j + 1]), s * min(s * low[w]); end = min(j + Q["wait"], H.off + H.n - 1)
            if end < H.off or (s * (high[j + 1:H.off] - trig) > 0).any() or (s * (low[j + 1:H.off] - base) < 0).any(): continue
            m0 = int(H.m[j]) + 1 if j >= H.off else 0; m1 = min(int(H.m[end]), T("15:00")); X, Y = (D.H, D.L) if s > 0 else (D.L, D.H)
            with np.errstate(invalid="ignore"): m = _first(s * (X[m0:m1 + 1] - trig) > 0, m0); dead = _first(s * (Y[m0:m1 + 1] - base) < 0, m0)
            if m is None or (dead is not None and dead <= m): continue
            c = float(D.Cf[m]); st = c - s * max(s * (c - base) + 1, 30.0); out.append(I(D, s, m, st, rr=2.0, itgt2=None, carry=5, tag="pullback in the trend"))
    return sorted(out, key=lambda x: x["m"])


def _v45_add(D, Q, pos, m):
    """two more lots once a pullback to the support has held and a candle closes further in the trade's direction"""
    x, s = pos.x, pos.s
    if x.get("added") or not pos.tag.startswith("reversal at") or not pos.legs[0]["open"] or m <= pos.m0 + 5: return None
    H = P.hist(D, 5); i = P.at(H, m)
    if H.m[i] != m or P.color(H, i) != s or not s * (H.c[i] - H.c[i - 1]) > 0: return None
    if s * ((H.l[i] if s > 0 else H.h[i]) - float(pos.tag.split()[-1])) > Q["near"]: return None
    x["added"] = 1; return [("open", s, pos.legs[0]["K"], 1, 0, 2)]


@strat("V45", "Small on breakouts, bigger on reversals (Booming Bulls)", "buy",
       P=dict(strike="p160", maxn=2, t0="09:20", t1="14:45", near=8.0), manage=_v45_add,
       notes="5-minute NIFTY, an option of about Rs 160. Breakout: a candle closes out of a half-hour sideways range: two lots. Reversal: price comes "
             "back into a demand zone that lies between 38% and 62% of the last rise and a reversal candle (morning star, hammer or engulfing) forms: two "
             "lots, and two more when a pullback to the zone holds and the next candle closes higher. Stop below the signal candle with 5 points of room; "
             "half leaves at 1:1.5, the rest runs with the stop at cost. After a losing trade the second one stays small; the mirror buys puts.",
       filled="The entry rules were only shown on charts: the range, the zone, the Fibonacci area and the reversal candles are our fixed versions. The put "
              "side is not stated: the mirror. The strike follows the video's Rs 12,000 per lot (75 pieces), the sizes its 20% and 50% of Rs 1 lakh. The "
              "stop is at least 15 NIFTY points, as the trader wants it wide. Two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); b = P.box(H, i)
        for s in (1, -1):
            low = H.l[i] if s > 0 else H.h[i]; st = P.stop_by(D, s, m, low - s * 5, least=15); kw = dict(rr=1.5, itgt2=None, ibe=1.5)
            if b is not None and s * (H.c[i] - (b[0] if s > 0 else b[1])) > 0: out.append(I(D, s, m, st, tag="breakout", **kw))
            if P.reversal(H, i) != s: continue
            g = P.leg(H, i - 1, 3)
            if g is None or g[2] != s: continue
            f1, f2 = sorted((P.fib(g[0], g[1], .382), P.fib(g[0], g[1], .618)))
            z = next(((lo, hi) for lo, hi, q in P.zones(H, i, s) if q < i and lo <= f2 and hi >= f1 and s * (low - (hi if s > 0 else lo)) <= 0 and s * (H.c[i] - (lo if s > 0 else hi)) > 0), None)
            if z: out += [I(D, s, m, st, tag="reversal after a loss, small", after="loss", **kw), I(D, s, m, st, tag=f"reversal at {z[1] if s > 0 else z[0]:.0f}", **kw)]
    return out


def _vwma(H, n):
    """volume-weighted average of the last n closes of an option chart"""
    v = np.nan_to_num(H.v); c = np.nan_to_num(H.c); a, b = np.cumsum(c * v), np.cumsum(v); a[n:], b[n:] = a[n:] - a[:-n], b[n:] - b[:-n]
    return np.where(b > 0, a / np.maximum(b, 1e-9), np.nan)


@strat("V54-2", "Support or resistance break with an in-the-money option (Telugu Trader Aryan)", "buy",
       P=dict(strike="sig", maxn=2, sl=20.0, tp=40.0, wait=30),
       notes="A 5-minute NIFTY candle closes above a resistance and the running 15-minute candle also closes above it. Then the trader opens the chart of "
             "the call two strikes in the money and buys when its 5-minute candle closes above the option's own Supertrend, VWAP and 20-candle volume "
             "average, within half an hour and while NIFTY is still above the level. Stop 20 points of premium, target 40. The mirror under a support buys "
             "the put.",
       filled="The level was drawn by hand: here yesterday's high, low and close, 15-minute turning points of the last days and round hundreds. The put side "
              "is not stated: the mirror. The three lines are those of the trader's first setup in the same video (Supertrend 10, 3). The stop of 18 to 22 "
              "points is taken as 20. Trading time 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; seen = set()
    for i in H.today("09:20", "14:45"):
        if len(seen) >= 8: break                                                                                # two trades a day come from the first breaks
        L = _sr(D, int(H.m[i]) - 5)
        for s in (1, -1):
            b = [x for x in L if s * (H.c[i] - x) > 0 >= s * (H.c[i - 1] - x)]
            if not b: continue
            lv = max(b) if s > 0 else min(b); q = (int(H.m[i]) + 15) // 15 * 15 - 1                     # the end of the running quarter hour
            if q > D.upto or (s, lv) in seen or not s * (D.Cf[q] - lv) > 0: continue
            seen.add((s, lv)); K = D.atm(q) - s * 100; X = P.opt_chart(D, s, K, 0, 5, 1)
            if X is None: continue
            st, vw, ma = X.ind("st", 10, 3.0)[0], X.ind("vwap"), _vwma(X, 20)
            for j in range(X.off, X.off + X.n):
                m = int(X.m[j])
                if m < q or not np.isfinite(X.c[j]): continue
                if m > min(q + Q["wait"], T("14:45")) or not s * (D.Cf[m] - lv) > 0: break
                if X.c[j] > max(st[j], vw[j], ma[j]): out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=f"break of {lv:.0f}")); break
    return sorted(out, key=lambda x: x["m"])


@strat("V61", "Failed M top under a broken support (TRADING CAFE INDIA)", "buy",
       P=dict(side="put", maxn=1, t0="09:20", t1="14:45", gap=.15, tol=.0012),
       notes="A gap-up day that keeps climbing. Two tops of about the same height form on the 5-minute chart (an M); when a 1-minute candle then closes below "
             "the low between them, the ATM put is bought at that close. The stop is one candle: the high of the breakdown candle, at least 8 NIFTY points "
             "(about the 4 option points of the video). Once the put is 10 points up, the stop follows 3.5 points behind its best price. No fixed target, "
             "one trade a day.",
       filled="Which support counts was judged by eye: here the low between the two tops. The two tops may differ by 0.12%. The rupee steps of the trailing "
              "stop on 100 lots are turned into points. The live trade came at about 1:50 pm; the rule looks from 9:20 to 14:45. Only the put side is taught.")
def _(D, Q):
    if not D.gap > Q["gap"]: return []
    H = P.hist(D, 5); out = []; tops = [(a, p, kn) for a, p, q, kn in P.swings(H, 2) if q > 0 and a >= H.off]
    for n in range(1, len(tops)):
        (a, p, _k), (b, q, kn) = tops[n - 1], tops[n]
        if abs(q - p) > Q["tol"] * p or min(p, q) < max(D.open, D.PC): continue
        neck = float(np.nanmin(H.l[a:b + 1])); m0 = int(H.m[kn]); m1 = int(H.m[tops[n + 1][2]]) if n + 1 < len(tops) else T("14:45")
        with np.errstate(invalid="ignore"): m = _first((D.C[m0 + 1:m1 + 1] < neck) & (D.Cf[m0:m1] >= neck), m0 + 1)
        if m is not None: out.append(I(D, -1, m, P.stop_by(D, -1, m, D.H[m], least=8), trail_pts=(10.0, 3.5), tag=f"M top, under {neck:.0f}"))
    return out


@strat("V62-1", "Zone rejection with a confirming candle (Stock Force)", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", sl=20.0, tp=40.0),
       notes="5-minute NIFTY. Price falls back into a demand zone, one candle is rejected there (it closes back out of the zone) and the next candle closes "
             "further up: the ATM call is bought at that close; stop 20 points of premium, target 40. Not after four green candles in a row. One trade a day: "
             "after one win or one loss the trader stops. The mirror at a supply zone buys the put.",
       filled="The zone was drawn by eye: here 1 to 4 small candles left by a strong one and not closed through since. The candle size, the strike (ATM) and "
              "the exact trigger are ours; stop and target come from the trader's other video on the same setup and are read as option points. The two "
              "500-point falls off the zone were that day's picture and are not asked for. The put side is the mirror.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        s = P.color(H, i); j = i - 1
        if not s or not s * (H.c[i] - H.c[j]) > 0 or all(P.color(H, x) == s for x in range(i - 4, i)): continue
        z = next(((lo, hi) for lo, hi, q in P.zones(H, j, s) if q < j and P.rejection(H, j, hi if s > 0 else lo, s)), None)
        if z: out.append(dict(I(D, s, int(H.m[i])), pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=f"zone {z[0]:.0f} to {z[1]:.0f}"))
    return out


@strat("V62-2", "Rejection candle, then continuation (Stock Force)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", run=6, sl=30.0),
       notes="5-minute NIFTY. After a one-way run (at least five of six candles in one direction) a rejection candle appears (shooting star, engulfing or "
             "evening star) and the next candle closes below its low: the ATM put is bought. Stop 30 NIFTY points, no target; the stop is moved to each new "
             "swing high while the fall goes on. If the next candle turns the rejection around, there is no trade. The mirror after a run down buys the call.",
       filled="Instrument, candle size and strike are not named: NIFTY, 5 minutes, ATM. The trader sold short; here the put is bought. The number of candles in "
              "the run and the kinds of rejection candle are ours. A swing is a candle with a lower (higher) one on each side. Two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); out = []; n = Q["run"]
    for i in H.today("09:20", "14:45"):
        j = i - 1; s = P.reversal(H, j)
        if not s or not s * (H.c[i] - (H.h[j] if s > 0 else H.l[j])) > 0: continue
        if sum(P.color(H, x) == -s for x in range(j - n, j)) < n - 1 or not s * (H.c[j - 1] - H.o[j - n]) <= -2 * H.atr(j - 1): continue
        m = int(H.m[i]); out.append(I(D, s, m, D.Cf[m] - s * Q["sl"], sig=_swing_exit(D, H, s, m), tag="rejection and continuation"))
    return out


@strat("V66", "15-minute 'black line' close after a fair value gap (Trade Circuit)", "buy",
       P=dict(strike="p160", maxn=2, t0="09:20", t1="14:45", look=26, wait=6),
       notes="15-minute NIFTY. After a sweep of a low or a break of the last swing high, the rise leaves a fair value gap; price comes back and taps it. The "
             "high of the candle that tapped the gap is the 'black line': a later 15-minute close above it buys a call of about Rs 160; the plan is dropped "
             "when the gap is closed through first. Stop on NIFTY at the last 5-minute swing, 8 to 15 points; half leaves at 1:2 and the stop then goes to "
             "cost, the rest leaves at the next level. The mirror buys the put; two trades a day, nothing overnight.",
       filled="The line was drawn by eye: here the tapping candle's high (low). The trader's targets from standard deviation zones are drawn by hand too: the "
              "next support or resistance at least three times the risk away stands in for the second half. How far back a gap counts (26 candles) and how "
              "long the close may take (6 candles) are ours. The strike follows the premiums named, Rs 150 to 170.")
def _(D, Q):
    H, F = P.hist(D, 15), P.hist(D, 5); out = []; used = set()
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i])
        for s in (1, -1):
            for lo, hi, q in P.gaps(H, i, s, look=Q["look"]):
                if q >= i or not any(P.sweep(H, x, s) is not None or P.bos(H, x, s) is not None for x in range(max(q - 6, 1), q + 1)): continue
                edge = hi if s > 0 else lo; low, high = (H.l, H.h) if s > 0 else (H.h, H.l)
                t = next((x for x in range(q + 1, i) if s * (low[x] - edge) <= 0), None)
                if t is None or i - t > Q["wait"] or (s, q) in used: continue
                if not s * (H.c[i] - high[t]) > 0 or any(s * (H.c[x] - high[t]) > 0 for x in range(t + 1, i)): continue
                used.add((s, q)); L = P.last_swings(F, P.at(F, m), -s, 1, 1); st = P.stop_by(D, s, m, L[0][1] if L else NAN, least=8, most=15); r = abs(D.Cf[m] - st)
                g = _next(D, s, m, 3 * r); out.append(I(D, s, m, st, rr=2.0, itgt2=g if g == g else None, ibe=2.0, tag=f"black line {high[t]:.0f}")); break
    return out


def _contracts(D, prem=120.0, lo=90.0, hi=150.0, at=("09:20", "10:30", "12:00", "13:30"), end="14:45"):
    """the call and the put priced nearest Rs 120 (90 to 150), picked again four times a day: [(s, K, first minute, last minute)]"""
    k = ("b1con", prem, at)
    if k not in D._oc:
        out = []; t = [T(x) - 1 for x in at] + [T(end)]
        for a, b in zip(t, t[1:]):
            if a > D.upto: break
            for s in (1, -1):
                K = D.by_premium(s, a, prem, 0, lo, hi)
                if K is not None: out.append((s, K, a, b))
        D._oc[k] = out
    return D._oc[k]


class _Prem:
    """an option's own chart: 1-minute o h l c of today, and the turning points of its 5-minute candles since yesterday as zones: lows (demand) and
    highs (supply), each (price, minute from which it is known)"""

    def __init__(self, D, s, K):
        o = D.opt(s, K, 0); X = P.opt_chart(D, s, K, 0, 5, 1); hi, lo = _turns(X.h, X.l, 2)
        self.o, self.h, self.l, self.c = (np.asarray(o[k], float) for k in "ohlc")
        self.lows = [(float(X.l[i]), int(X.m[i + 2])) for i in lo]; self.highs = [(float(X.h[i]), int(X.m[i + 2])) for i in hi]
        if X.off: y = X.day == 1; self.lows.append((float(X.c[X.off - 1]), -1)); self.highs.append((float(np.nanmax(X.h[y])), -1))
        with np.errstate(invalid="ignore"): r = np.nan_to_num(self.h - self.l); a = np.concatenate([[0], np.cumsum(r)]); j = np.arange(375); q = np.maximum(j - 15, 0); self.avg = (a[j] - a[q]) / np.maximum(j - q, 1)

    def supply(self, m, px): v = [p for p, k in self.highs if k <= m and p >= px]; return min(v) if v else NAN


def _prem(D, s, K):
    k = ("b1prem", s, K)
    if k not in D._oc: D._oc[k] = _Prem(D, s, K)
    return D._oc[k]


def _two_lots(X, s, K, m, st, tgt, tag):
    """one lot out at 15 points, the stop to cost and from there 15 points behind the best price, the other lot to the next zone"""
    c = float(X.c[m]); return opt_intent(s, m, K, 0, stop=st, tgt=c + 15, ptgt2=float(tgt), trail_pts=(15.0, 15.0), tag=tag)


@strat("V70-1", "Option price bounce at a marked zone (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", tol=3.0),
       notes="Read on the 1-minute chart of the call and of the put that cost about Rs 120 (90 to 150). When the premium falls back to a zone it turned up from "
             "before, for the first time, and a small green candle forms there, that option is bought. Stop at the candle's low, 8 to 15 points; if it would be "
             "wider there is no trade. At 15 points of profit one lot is sold and the stop goes to cost, then follows 15 points behind; the second lot aims at "
             "the next zone above, which must be at least 20 points away. Up to three trades a day.",
       filled="Zones were marked by hand: here the turning lows and highs of the option's own 5-minute candles of yesterday and today, and yesterday's closing "
              "price. The strike is chosen again at 9:20, 10:30, 12:00 and 13:30. A candle over twice the usual size counts as huge and is skipped. The "
              "'tight morning range' is read as a half-hour sideways range of NIFTY before 11:00. Prices are recorded once a minute, so a 1-minute candle "
              "has no wicks.")
def _(D, Q):
    H = P.hist(D, 5); out = []; tol = Q["tol"]
    for s, K, a, b in _contracts(D):
        X = _prem(D, s, K); o, h, l, c = X.o, X.h, X.l, X.c; used = []
        with np.errstate(invalid="ignore"): F = np.flatnonzero((c > o) & (c - o <= 2 * X.avg + .5))
        for m in F[(F > max(a, 6)) & (F <= b)]:
            m = int(m); dip = np.nanmin(l[m - 1:m + 1]); px = float(c[m])
            if px - l[m] > 15: continue
            for p, k in X.lows:
                if k > m - 2 or abs(dip - p) > tol or any(abs(p - x) <= tol for x in used) or not np.nanmax(h[max(m - 15, 0):m]) >= p + 10: continue
                w = l[max(k + 1, 0):m - 3]
                if len(w) and np.isfinite(w).any() and np.nanmin(w) <= p + tol: continue                       # touched before: the later bounce is weaker
                used.append(p); g = X.supply(m, px + 20); i = P.at(H, m)
                if g == g and not (m < T("11:00") and i >= H.off and P.box(H, i + 1) is not None):
                    out.append(_two_lots(X, s, K, m, px - min(max(px - float(l[m]) + .5, 8.0), 15.0), g, f"bounce at {p:.0f}"))
                break
    return sorted(out, key=lambda x: x["m"])


@strat("V70-2", "Pullback to the breakout zone on the option chart (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", big=2.5, base=15, tol=3.0, wait=30),
       notes="1-minute chart of the call and of the put that cost about Rs 120 (90 to 150). A big fast candle breaks out above the highest price of the last 15 "
             "minutes. It is not bought; the trader waits up to half an hour for the premium to come back to that breakout level and buys the first green "
             "candle there. No trade if a candle closes below the zone first; stop just under the pullback, 8 to 16 points. At 15 points of profit one lot is "
             "sold and the stop goes to cost, then follows 15 points behind; the second lot aims at the next zone above.",
       filled="How deep the pullback must be is not said: it has to reach the breakout level to within 3 points. A big candle is 2.5 times the usual one. The next "
              "zone is the next turning high of the option's 5-minute chart at least 20 points away, or twice the risk when there is none. The strike is "
              "chosen again at 9:20, 10:30, 12:00 and 13:30. Three trades a day.")
def _(D, Q):
    out = []; n, tol = Q["base"], Q["tol"]
    for s, K, a, b in _contracts(D):
        X = _prem(D, s, K); o, h, l, c = X.o, X.h, X.l, X.c
        with np.errstate(invalid="ignore"): F = np.flatnonzero(c - o >= np.maximum(Q["big"] * X.avg, 3.0))
        done = 0
        for q in F[(F > max(a, n)) & (F <= b)]:
            q = int(q); lv = float(np.nanmax(h[q - n:q]))
            if q <= done or not (c[q] > lv >= o[q] - 5): continue
            for m in range(q + 1, min(q + Q["wait"], T("14:45")) + 1):
                if not np.isfinite(c[m]): continue
                if c[m] < lv - tol: break
                if l[m] <= lv + tol and c[m] > o[m]:
                    px = float(c[m]); st = px - min(max(px - min(float(np.nanmin(l[q + 1:m + 1])), lv - tol) + .5, 8.0), 16.0); g = X.supply(m, px + 20)
                    out.append(_two_lots(X, s, K, m, st, g if g == g else px + max(2 * (px - st), 20), f"back at {lv:.0f}")); done = m; break
    return sorted(out, key=lambda x: x["m"])


@strat("V70-3", "Breakout close plus a follow-up candle on the option chart (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", base=15, width=12.0, risk=15.0),
       notes="1-minute chart of the call and of the put that cost about Rs 120 (90 to 150); the premium has stayed in a range of at most 12 points for 15 minutes. "
             "One candle closes above the range and the next one also closes above it: the option is bought. Stop at the range's low; no trade if that is more "
             "than 15 points away or the breakout candle was very large. At 15 points of profit one lot is sold and the stop goes to cost, then follows 15 "
             "points behind; the second lot aims at the next zone above. Two trades a day, as the trader takes few breakouts.",
       filled="The range was marked by hand: 15 minutes and 12 points (the size of the stop in the video) are our measure. A breakout candle over three times the "
              "usual one counts as very large. The next zone is the next turning high of the option's 5-minute chart at least 20 points away, or twice the risk "
              "when there is none. The follow-up candle must be the very next one. The strike is chosen again at 9:20, 10:30, 12:00 and 13:30.")
def _(D, Q):
    out = []; n = Q["base"]
    for s, K, a, b in _contracts(D):
        X = _prem(D, s, K); o, h, l, c = X.o, X.h, X.l, X.c
        for q in range(max(a, n) + 1, min(b, 373)):
            if not (np.isfinite(c[q]) and np.isfinite(c[q + 1])): continue
            if not (np.isfinite(h[q - n:q]).any() and np.isfinite(l[q - n:q]).any()): continue
            hi, lo = np.nanmax(h[q - n:q]), np.nanmin(l[q - n:q])
            if hi - lo > Q["width"] or not c[q] > hi or not c[q + 1] > hi or c[q] - o[q] > max(3 * X.avg[q], 4.0): continue
            m = q + 1; px = float(c[m]); st = float(lo)
            if px - st > Q["risk"] or px - st < 2: continue
            g = X.supply(m, px + 20); out.append(_two_lots(X, s, K, m, st, g if g == g else px + max(2 * (px - st), 20), f"range break {hi:.0f}"))
    return sorted(out, key=lambda x: x["m"])


@strat("V88-1", "Break of the day's high after a long sideways phase (Stock Force)", "buy",
       P=dict(maxn=1, t0="10:45", t1="14:45", age=90, deep=.5),
       notes="The daily direction is up. NIFTY has stayed sideways under the day's high for at least 90 minutes; when a 5-minute candle closes above that high, "
             "the ATM call is bought. Stop 20 points of premium. Half leaves at 40 points (1:2), the rest is held for the next resistance on NIFTY, else to "
             "3:15 pm. When the daily direction is down, the mirror: a close under the day's low buys the put; one trade a day.",
       filled="Daily direction: yesterday's close above or below the 20-day average (EMA). 'Sideways for a long time' is our measure: the high is at least 90 "
              "minutes old and price never fell further below it than half an average day's range. Candle (5 minutes) and strike (ATM) are not stated. The live trade was closed before 3 "
              "pm because of an index event that day; here 3:15 pm. The put side is the mirror.")
def _(D, Q):
    s = P.day_view(D); H = P.hist(D, 5); out = []; a = H.off
    if not s: return []
    hi, lo = (H.h, H.l) if s > 0 else (-H.l, -H.h)
    for i in H.today("10:45", "14:45"):
        t = a + int(np.nanargmax(hi[a:i])); top = hi[t]; m = int(H.m[i])
        if s * H.c[i] <= top or H.m[i] - H.m[t] < Q["age"] or np.nanmin(lo[t:i]) < top - Q["deep"] * P.adr(D): continue
        g = _next(D, s, m, 60); out.append(dict(I(D, s, m), pstop_pts=20.0, ptgt_pts=40.0, itgt2=g if g == g else None, tag=f"day's {'high' if s > 0 else 'low'} {abs(top):.0f}"))
    return out


def _v92_rest(D, Q, pos, m):
    """the kept half leaves when a 1-minute candle closes back across the average"""
    e = D.ind("ema", 1, Q["n"])[m]; return "back over the EMA" if not pos.legs[0]["open"] and pos.s * (D.C[m] - e) < 0 else None


@strat("V92", "Morning breakout that the call does not confirm (Pratyay Prakash)", "buy",
       P=dict(maxn=1, t0="09:20", t1="09:45", n=20), manage=_v92_rest,
       notes="1-minute NIFTY. Between 9:20 and 9:30 NIFTY makes a new high of the day but the ATM call stays under its own high of the day: "
             "the buyers are trapped. When a red candle then closes below the 20 EMA by 9:45, and more calls than puts have been written since the open, the ATM "
             "put is bought. Half leaves at the day's low, the rest at yesterday's close (the gap fill, when it lies "
             "below) or when a candle closes back above the EMA. The mirror after an unconfirmed new low buys the call.",
       filled="No stop was set (the trader regretted it): here just beyond the day's high, 10 to 40 NIFTY points. EMA length, candle size and strike are not stated: 20, "
              "1 minute and ATM. The trader says a buy setup can form as well: the mirror. The live trade was on an expiry day; the rule runs every day. The "
              "lots added on the way are left out, as no rule is given.")
def _(D, Q):
    e = D.ind("ema", 1, Q["n"]); out = []; a, b, z = T("09:20"), T("09:30"), T("09:45"); K = D.atm(a - 1) if np.isfinite(D.Cf[a - 1]) else None
    for s in (-1, 1):
        o = D.opt(-s, K, 0) if K is not None else None
        if o is None: continue
        X, oh = (D.H if s < 0 else -D.L), o["h"]; ok = False
        for m in range(a, z):
            if not (np.isfinite(D.C[m]) and np.isfinite(oh[:m]).any()): continue
            top = np.nanmax(oh[:m])
            if np.nan_to_num(oh[m]) > top: ok = False                                                          # the option has confirmed after all
            elif m < b and X[m] > np.nanmax(X[:m]) and -s * (D.C[m] - D.O[m]) > 0: ok = True
            elif ok and s * (D.C[m] - e[m]) > 0 and s * (D.C[m] - D.O[m]) > 0:
                dc, dp = P.oi_flow(D, m)
                if not -s * (dc - dp) >= 0: continue
                hi, lo = P.so_far(D, m); c = float(D.Cf[m]); st = P.stop_by(D, s, m, hi if s < 0 else lo); g = sorted((x for x in (lo if s < 0 else hi, D.PC) if s * (x - c) >= 5), key=lambda x: s * x)
                kw = dict(tgt=g[0], itgt2=g[1]) if len(g) > 1 else dict(tgt=g[0]) if g else dict(rr=2.0); out.append(I(D, s, m, st, tag="breakout not confirmed", **kw)); break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ V112 .. V185
@strat("V112", "Fade the breakout on a sideways day (The Trade Square)", "buy",
       P=dict(strike="itm4", maxn=2, t0="09:20", t1="14:45", tx="15:00", n=12, least=50.0),
       notes="5-minute NIFTY. The last hour is sideways: its candles overlap, it ended about where it began and its range is at least 50 points. When price pokes at the "
             "bottom of that range and a green candle closes back inside, still in the lower half, the call 200 points in the money is bought. Stop 10 "
             "points of premium, or earlier when the low just made breaks; half leaves 20 NIFTY points higher, half at 30 points or the top of the range. "
             "The mirror at the top buys the put; two trades a day, out at 3 pm.",
       filled="The trader calls a day sideways by eye: here the hour's net move is at most half its range and the range at most 4.5 average candles. The video's "
              "first trade went with a breakdown, against its own rule; only the stated rule is played. An EMA is on the chart but no rule uses it. The "
              "'books half on a big candle' is replaced by the two targets.")
def _(D, Q):
    H = P.hist(D, 5); n = Q["n"]; out = []
    for i in H.today("10:15", "14:45"):
        b = P.box(H, i, n, 4.5) if i - n >= H.off else None
        if b is None or b[0] - b[1] < Q["least"] or abs(H.c[i - 1] - H.o[i - n]) > .5 * (b[0] - b[1]): continue
        for s in (1, -1):
            lv, far = (b[1], b[0]) if s > 0 else b; low = H.l[i] if s > 0 else H.h[i]; c = H.c[i]; m = int(H.m[i])
            if not P.rejection(H, i, lv, s, .1 * (b[0] - b[1])) or s * (c - (b[0] + b[1]) / 2) >= 0: continue
            st = min(s * low, s * lv) * s - s
            out.append(I(D, s, m, st if s * (c - st) >= 3 else c - s * 3, pts=20.0, itgt2=float(c + s * min(30.0, s * (far - c))), pstop_pts=10.0, tag=f"edge of the range {lv:.0f}"))
    return out


@strat("V115", "Pullback to a broken support, buy the put (The Trade Room Fanpage)", "buy",
       P=dict(strike="p160", side="put", maxn=2, t0="09:20", t1="10:50", n=20),
       notes="5-minute NIFTY, from the open to 10:50; a candle closes below a support. The first fall is not chased: the trader waits up to two hours for a pullback into the "
             "broken level and buys the put (about Rs 160) when a red candle closes below it again. No trade while the 20 EMA is flat or rising. Stop 10 points of premium, target "
             "15; out at once when a 5-minute candle closes back above the level. Two trades a day.",
       filled="The zone was drawn by eye: here yesterday's high, low and close, 15-minute turning points of the last days and round hundreds. EMA length: 20; 'flat' "
              "means it has not fallen by a tenth of an average candle over three candles. The strike follows the two premiums of the video (165 and 156). The "
              "call side is only named, without a rule, so only the put is played.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", Q["n"]); out = []; c = D.bars(5).c
    for i in H.today("09:15", "10:45"):
        for lv in _sr(D, int(H.m[i]) - 5):
            if not H.c[i] < lv <= H.c[i - 1]: continue
            j = P.retest_at(H, lv, -1, i)
            if j is None or not e[j] < e[j - 3] - .1 * H.atr(j - 1): continue
            with np.errstate(invalid="ignore"): out.append(dict(I(D, -1, int(H.m[j])), pstop_pts=10.0, ptgt_pts=15.0, sig=sig_from(D, 5, c > lv), tag=f"broken support {lv:.0f}"))
    return sorted(out, key=lambda x: x["m"])


@strat("V117", "Poke above resistance, buy the put (Saroj Luhura)", "buy",
       P=dict(strike="p135", maxn=1, t0="09:20", t1="14:45", poke=17.0, gap=.15),
       notes="NIFTY opens higher and climbs into a resistance where it was turned back in the last two days. The trader does not sell at the line but waits for NIFTY to trade "
             "17 points above it, where the sellers' stops are hit, and buys a put of about Rs 135 there. If price turns before that, there is no trade. Stop 20 points of "
             "premium, target 40. The mirror after a lower open buys the call 17 points under a support; one trade a day.",
       filled="The resistance was marked by eye: here the highs of the last two days and the 15-minute turning points in them, above the opening price. A higher open "
              "means 0.15% or more. The stop was trailed and loosened by hand without a rule, which is left out. The trading time is not stated: 9:20 to 14:45. "
              "The call side is the mirror.")
def _(D, Q):
    if not abs(D.gap) >= Q["gap"]: return []
    s = -1 if D.gap > 0 else 1; H = P.hist(D, 15, 4); d2 = D.daily(2); out = []; X = D.H if s < 0 else -D.L
    L = [p for a, p, q, kn in P.swings(H, 3) if q == -s and 1 <= H.day[a] <= 2 and kn < H.off] + ([D.PH, d2[1]] if s < 0 else [D.PL, d2[2]])
    with np.errstate(invalid="ignore"):
        for lv in L:
            if not -s * (lv - D.open) > 0: continue
            m = _first(X >= -s * lv + Q["poke"], 0)
            if m is not None and m >= 5: out.append(dict(I(D, s, m), pstop_pts=20.0, ptgt_pts=40.0, tag=f"past {lv:.0f}"))
    return sorted(out, key=lambda x: x["m"])


@strat("V137", "Quick Rs 1,000 or Rs 500 scalp (Go Gyan)", "buy",
       P=dict(strike="p140", maxn=2, t0="09:20", t1="14:45", gap=.15, sl=6.7, tp=13.3),
       notes="NIFTY opens at least 0.15% higher and is in an uptrend. When it dips to a support and a 3-minute candle closes green above it, a call of about Rs 140 is "
             "bought. Out at 13.3 points of profit (Rs 1,000 on 75 pieces) or 6.7 points of loss (Rs 500), whichever comes first. After a lower open in a falling "
             "market the put is bought at a resistance the same way. At most two trades a day.",
       filled="Support was seen by eye: here yesterday's high, low and close, 15-minute turning points and round hundreds. The uptrend is price above its 15-minute "
              "20 EMA and yesterday's close (the EMA decides when they differ). The 3-minute candle is ours; the strike follows the premium of the video (138). The limit "
              "order one rupee under the market is replaced by a purchase at the market.")
def _(D, Q):
    if not abs(D.gap) >= Q["gap"]: return []
    s = 1 if D.gap > 0 else -1; H = P.hist(D, 3); out = []
    for i in H.today("09:20", "14:45"):
        if P.color(H, i) != s: continue
        m = int(H.m[i]); lv = next((x for x in _sr(D, m - 3) if P.rejection(H, i, x, s) and s * (H.c[i - 1] - x) > -5), None)
        if lv is not None and P.view(D, m) == s: out.append(dict(I(D, s, m), pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=f"level {lv:.0f}"))
    return out


def _marked(D, L, pad=0.0, away=15.0, m0=1, px=None, last="13:00", end="14:30", **kw):
    """the "Trade For Sure" way: levels marked beforehand; the first touch of a support buys the call, of a resistance the put, at once. After a
    target the day is over; a second trade (after a stop) only before `last`"""
    px = float(D.Cf[0]) if px is None else px; ev = []; end = T(end)
    with np.errstate(invalid="ignore"):
        for lv in L:
            if not abs(lv - px) >= away: continue
            s = 1 if lv < px else -1; m = _first((D.L[m0:end + 1] <= lv + pad) if s > 0 else (D.H[m0:end + 1] >= lv - pad), m0)
            if m is not None: ev.append((m, abs(lv - px), s, lv))
    return _fixed(D, ev, last, **kw)


def _fixed(D, ev, last="13:00", **kw):
    """trades at touches (minute, distance, s, level) with that trader's fixed stop and target"""
    out = []
    for m, _d, s, lv in sorted(ev):
        if out and m > T(last): break
        out.append(dict(I(D, s, m), pstop_pts=25.6, ptgt_pts=51.3, end_on_tgt=True, tag=f"{'support' if s > 0 else 'resistance'} {lv:.0f}", **kw))
    return out


@strat("V144", "Pre-marked level, Rs 5,000 stop, Rs 10,000 target (Trade For Sure)", "buy",
       P=dict(strike="itm2", maxn=2, tx="15:00"),
       notes="Supports and resistances are marked before the market opens. When NIFTY first touches the next support below, the call 100 points in the money is bought at "
             "once; at the next resistance above, the put. Stop Rs 5,000 and target Rs 10,000 on 3 lots, that is 25.6 and 51.3 points of premium. Nothing is done in between; out at 3 pm. "
             "After a stop one more trade at the next level, only before 1 pm; after a target the day is over.",
       filled="The levels come from the presenter's own marking: here yesterday's high, low and close, the 15-minute turning points of the last four days and round hundreds, at least "
              "15 points away from the first price. The 15-minute 200 EMA is only a supporting reason in the video and is not asked for. A first trade is taken until 2:30 pm.")
def _(D, Q): return _marked(D, _sr(D, 0, own=False))


def _failed_breaks(H, wait=6, k=2):
    """breakouts from a triangle that fail: [(index of the break, index of the candle that closed back inside, s of the trade, line there, price and
    slope of the opposite line at the break)]"""
    out = []
    for b in range(H.off, H.off + H.n):
        if not np.isfinite(H.c[b]) or P.squeeze_lines(H, b, k) is None: continue
        for d in (1, -1):
            v, g = P.trendline(H, b, d, k)
            if not (d * (H.c[b] - v) > 0 and d * (H.c[b - 1] - (v - g)) <= 0): continue
            i = next((x for x in range(b + 1, min(b + 1 + wait, H.off + H.n)) if np.isfinite(H.c[x]) and d * (H.c[x] - (v + g * (x - b))) < 0), None)
            if i is not None: out.append((b, i, -d, v + g * (i - b)) + P.trendline(H, b, -d, k))
    return out


@strat("V150-2", "Failed breakout of a triangle (Trade For Sure)", "buy",
       P=dict(strike="itm1", maxn=1, t0="09:20", t1="14:30", tx="15:00", near=15.0),
       notes="On 5-minute NIFTY the lines through the last tops and the last bottoms run together (a triangle). A candle closes above the upper line, up at a level where price had fallen "
             "through a support before, but within six candles one closes back below the line: the breakout has failed and the put 50 points in the money is bought. Stop 25.6 and target "
             "51.3 points of premium, left alone until one is hit or 3 pm. The mirror (a failed breakdown) buys the call. One trade a day.",
       filled="Stop and target are not stated for this trade: those of the same trader's series (Rs 5,000 and Rs 10,000 on 3 lots) are used. The lines were drawn by hand: here through the "
              "last two confirmed tops and bottoms. The old support is a level within 15 points of the breakout's high that a candle closed through on the last day. The live trade was on "
              "an expiry day between 10:30 and 11:00; the rule runs all day, every day. The call side is the mirror.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for b, i, s, line, _v, _g in _failed_breaks(H):
        ext = float(np.max(H.h[b:i + 1]) if s < 0 else np.min(H.l[b:i + 1])); m = int(H.m[i]); w = H.c[max(b - 75, 0):b]
        lv = next((x for x in _sr(D, int(H.m[b])) if abs(x - ext) <= Q["near"] and ((s * (w[1:] - x) > 0) & (s * (w[:-1] - x) <= 0)).any()), None)
        if lv is not None: out.append(dict(I(D, s, m), pstop_pts=25.6, ptgt_pts=51.3, tag=f"failed breakout at {lv:.0f}"))
    return sorted(out, key=lambda x: x["m"])


@strat("V159", "First touch of a Fibonacci pullback level (Learn With Mishan)", "buy",
       P=dict(maxn=1, side="call", t0="09:30", t1="14:45", gap=.2, rally=50.0, drop=20.0),
       notes="NIFTY opens at least 0.2% higher and rallies 50 points or more. The 0.5 and 0.7 pullback levels of that rally are marked, and the one that lies closest to a 0.5 or 0.7 level of the "
             "last smaller swing is chosen. When NIFTY touches it for the first time and the RSI has given back 20 points from its high, the ATM call is bought. Stop 10 points of premium, "
             "target 25. One trade a day.",
       filled="The trader chose the level by eye with a paid indicator: here the two Fibonacci measurements must agree best. RSI 14 on 5-minute candles; the fall 'from 90 to 70' is read as 20 points off "
              "its high of the day. The trader left early at a resistance by feel; here the stated target counts. The strike is ATM. Only the call side is taught.")
def _(D, Q):
    if not D.gap >= Q["gap"]: return []
    H = P.hist(D, 5); r = H.ind("rsi", 14); a = H.off; done = None
    for i in H.today("09:25", "14:40"):
        t = a + int(np.argmax(H.h[a:i + 1])); lo = float(np.min(H.l[a:t + 1])); top = float(H.h[t])
        if top - lo < Q["rally"] or t == done: continue
        g = P.leg(H, i, 2); f = [P.fib(lo, top, x) for x in (.5, .7)]
        z = [P.fib(g[0], g[1], x) for x in (.5, .7)] if g is not None and g[2] > 0 and g[3] >= a else f[:1]; lv = min(f, key=lambda x: min(abs(x - y) for y in z))
        if i > t and np.min(H.l[t + 1:i + 1]) <= lv: done = t; continue                                         # touched already without the other signs
        m0 = int(H.m[i]) + 1
        with np.errstate(invalid="ignore"): m = _first(D.L[m0:m0 + 5] <= lv, m0)
        if m is None or np.nanmax(D.H[m0:m + 1]) > top: continue
        c = np.append(H.c[max(i - 150, 0):i + 1], D.Cf[m]); now = E.rsi(c, 14)[-1]
        if np.nanmax(r[a:i + 1]) - now >= Q["drop"]: return [dict(I(D, 1, m), pstop_pts=10.0, ptgt_pts=25.0, tag=f"pullback level {lv:.0f}")]
    return []


def _sell_down(pos, m, steps, trail=None):
    """sells the lots one by one: the next leaves when the premium stands steps[number sold] points above the average price; after the first sale the
    rest leaves at cost, and `trail` points under the best price once all steps are done or one lot is left"""
    L = pos.legs; op = [i for i, g in enumerate(L) if g["open"]]; x = pos.x
    if not op: return None
    px = pos.price(op[0], m); avg = float(np.mean([g["in"] for g in L]))
    if px != px: return None
    x["hi"] = max(x.get("hi", px), px); sold = len(L) - len(op); act = []
    if sold and px <= avg: return "back at cost"
    if trail and sold and (sold >= len(steps) or len(op) == 1) and px <= x["hi"] - trail: return "trailing stop"
    while sold < len(steps) and len(op) > 1 and px >= avg + steps[sold]: act.append(("close", op.pop(0), "a lot sold in profit")); sold += 1
    return act or None


def _v160(D, Q, pos, m):
    x, s = pos.x, pos.s; r = _sell_down(pos, m, (14.0, 24.0), 10.0)
    if r: return r
    if not x.get("add") and all(g["open"] for g in pos.legs) and m > pos.m0 + 1 and s * ((D.L[m] if s > 0 else D.H[m]) - float(pos.tag.split()[-1])) <= 5:
        x["add"] = 1; return [("open", s, pos.legs[0]["K"], 1, 0, 1)]


@strat("V160", "Break of a two-hour range with volume (Options Scalping)", "buy",
       P=dict(maxn=1, t0="11:15", t1="14:45", n=40, width=.45, vol=1.5), manage=_v160,
       notes="3-minute NIFTY has moved inside a narrow range (at most 0.45%) for two hours. A candle closes above it on at least 1.5 times the usual volume while more puts than calls have been "
             "written since the open: two lots of the call 200 points in the money are bought; one lot is added when price comes back to the edge of the range. Stop just under NIFTY's average "
             "price of the day (VWAP). The first lot leaves 14 points above the average cost, the second at 24, the last trails 10 points behind. The mirror buys puts; one trade a day.",
       filled="NIFTY has no volume: the contracts traded in this week's near options stand in, and written puts against calls for the paid 'trending OI' tool. The width is our measure of 'sideways'. The exits are the "
              "video's prices (250 and 260 after an average of about 236) turned into points; its day limits of Rs 12,000 loss and Rs 14,500 profit close everything. No trade when NIFTY is already "
              "more than an average day's range away from the day's other end. The lots added later in strong momentum are left out; the put side is the mirror.")
def _(D, Q):
    H = P.hist(D, 3); v = P.vol_bars(D, 3); n = Q["n"]; out = []; vw = vwap_arr(D)
    for i in H.today("11:15", "14:45"):
        j = i - H.off; hi, lo = float(np.nanmax(H.h[i - n:i])), float(np.nanmin(H.l[i - n:i])); c = float(H.c[i])
        if j < n or hi - lo > Q["width"] / 100 * c or lo <= c <= hi or not v[j] >= Q["vol"] * v[j - n:j].mean(): continue
        s = 1 if c > hi else -1; m = int(H.m[i]); dc, dp = P.oi_flow(D, m); h, l = P.so_far(D, m); K = D.atm(m) - s * 200
        if not s * (dp - dc) > 0 or (c - l if s > 0 else h - c) > P.adr(D, 14) or not D.quoted(s, K, m): continue
        st = vw[m] - s * 2; st = st if s * (c - st) >= 10 else c - s * 10
        out.append(legs_intent(m, [(s, K, 1), (s, K, 1)], s=s, dir=s, ref=c, istop=float(st), cstop_pts=185.0, ctgt_pts=223.0, tag=f"range break of {hi if s > 0 else lo:.0f}"))
    return out


def _v162(D, Q, pos, m):
    x, s = pos.x, pos.s; r = _sell_down(pos, m, (15.0, 15.0, 30.0))
    if r: return r
    lv = float(pos.tag.split()[-1]); k = x.get("add", 0)
    if k < 2 and all(g["open"] for g in pos.legs) and m > pos.m0 + 1:
        at = (pos.ref + lv) / 2 if k == 0 else lv
        if s * ((D.L[m] if s > 0 else D.H[m]) - at) <= 0: x["add"] = k + 1; return [("open", s, pos.legs[0]["K"], 1, 0, 1)]


@strat("V162-1", "Range break, stop at the breakout candle (Options Scalping)", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", n=12, width=100.0, vol=1.5), manage=_v162,
       notes="NIFTY has fallen over the last two days and then stays inside 100 points for an hour. A 5-minute candle closes above that range on at least 1.5 times the usual volume: two lots of the ATM call are "
             "bought, three if the candle is strongly green. One lot is added when price falls back halfway to the broken level and one more at the level; stop 3 points under the breakout candle's low. Two "
             "lots leave 15 points above the average cost, one more at 30, the rest is held with the stop at cost. The mirror after two rising days buys puts; one trade a day.",
       filled="Candle size and strike are not stated: 5 minutes, ATM. Volume is that of this week's near options, as NIFTY has none. 'Two days of falling' means yesterday's close is below the close two days earlier. The "
              "lots left at a price limit and by hand; the points come from the video's prices (210 after an average of about 195). The trader does not ask for the open interest signs on a breakout; the put side is the mirror.")
def _(D, Q):
    H = P.hist(D, 5); v = P.vol_bars(D, 5); n = Q["n"]; out = []; k = D.PC - D.daily(3)[3]
    for i in H.today("10:15", "14:45"):
        j = i - H.off
        if j < n: continue
        hi, lo = float(np.nanmax(H.h[i - n:i])), float(np.nanmin(H.l[i - n:i])); c = float(H.c[i]); s = 1 if c > hi else -1 if c < lo else 0
        if not s or hi - lo > Q["width"] or not s * k < 0 or not v[j] >= Q["vol"] * v[j - n:j].mean(): continue
        m = int(H.m[i]); K = D.atm(m); st = (H.l[i] - 3) if s > 0 else (H.h[i] + 3); st = float(st if s * (c - st) >= 10 else c - s * 10)
        out.append(legs_intent(m, [(s, K, 1)] * (3 if P.strong(H, i) == s else 2), s=s, dir=s, ref=c, istop=st, tag=f"range break of {hi if s > 0 else lo:.0f}"))
    return out


@strat("V165", "Call buy on liquidity tap of daily / 15m low (STOCK BRO)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", room=20.0),
       notes="Levels are marked beforehand: yesterday's low and the 15-minute turning lows of the last two days; during the day also the last 5-minute turning low. When NIFTY taps one of them after at least ten "
             "minutes above it, the ATM call is bought at once. Stop 20 NIFTY points under the level; the target is the next level at least 40 points above. Once the nearest 5-minute turning high "
             "above is tapped, the stop goes to cost. The mirror: a tap of such a high buys the put; two trades a day.",
       filled="Stop and target are not given as numbers: 20 points under the level (a tap needs some room) and the next support or resistance are ours; the video's upside area lay about 50 points higher. The strike is ATM. "
              "Entries on a 'change of character' are named but not explained and left out. The trader left at 3:16 pm before the broker's square-off; here 3:15 pm. For the put side the trader waits for a high to be tapped: that is the mirror.")
def _(D, Q):
    H, F = P.hist(D, 15, 4), P.hist(D, 5); out = []; a, b = T("09:20"), T("14:45")
    for s in (1, -1):
        X = D.L if s > 0 else -D.H; sw = [(p, 0, 375) for x, p, q, kn in P.swings(H, 3) if q == -s and 1 <= H.day[x] <= 2 and kn < H.off] + [(D.PL if s > 0 else D.PH, 0, 375)]
        z = [(p, int(F.m[kn]) + 1) for x, p, q, kn in P.swings(F, 2) if q == -s and x >= F.off]; sw += [(p, m0, z[n + 1][1] if n + 1 < len(z) else 375) for n, (p, m0) in enumerate(z)]
        for p, m0, m1 in sw:
            lv = s * p; m0 = max(m0, a, 10)
            for m in range(m0, min(m1, b + 1, D.upto + 1)):
                if not X[m] <= lv: continue
                w = X[m - 10:m]
                if np.isfinite(w).any() and np.nanmin(w) > lv:
                    c = float(D.Cf[m]); st = float(p - s * Q["room"]); g = _next(D, s, m, 40)
                    if s * (c - st) < 5: break
                    hi = [y for x, y in P.last_swings(F, P.at(F, m), s, 6, 2) if s * (y - c) > 5]; kw = dict(ibe=s * (min(hi, key=lambda y: s * y) - c) / abs(c - st)) if hi else {}
                    out.append(I(D, s, m, st, tgt=g if g == g else c + s * 60, tag=f"tap of {p:.0f}", **kw))
                break
    return sorted(out, key=lambda x: x["m"])


def _v170(D, Q, pos, m):
    """after the average has been reached the rest leaves when the Supertrend turns"""
    if pos.legs[0]["open"] or (m + 1) % 5: return None
    d = D.ind("st", 5, 10, 2.1)[1][m // 5]; return "Supertrend turned" if d == -pos.s else None


@strat("V170-1", "30-minute point of balance toward the daily 5 EMA (Dr Devendra, Upsurge Club)", "buy",
       P=dict(strike="otm2", maxn=2, t0="09:45", t1="14:45", far=.2), manage=_v170,
       notes="NIFTY trades far below its daily 5 EMA, which pulls the price like a magnet. The 30-minute red candle that went farthest away is the target candle; its middle is the point of balance. When a 5-minute candle "
             "closes above that middle, buyers are in control and a cheap call 100 points out of the money is bought, aiming at the EMA; out when a 5-minute candle closes back below 44% of the target candle. Half "
             "leaves at the EMA, the rest when the Supertrend (10, 2.1) turns. The EMA must be at least twice the risk and 0.2% away; the mirror above the EMA buys the put.",
       filled="Which candle is the target candle and how far is 'far' were left to the eye: the farthest one of today and the two distances are ours (1:2 is the smallest reward the trader names). The trader trails with a Supertrend on a "
              "Renko chart; here the usual one on 5-minute candles. The strike is 'by budget, cheap ones preferred': 100 points out. Two trades a day; when NIFTY stands at the EMA there is none.")
def _(D, Q):
    e = daily_ind(D, "ema", 5); F, H = P.hist(D, 30), P.hist(D, 5); out = []; c5 = D.bars(5).c
    if not np.isfinite(e): return []
    for i in H.today("09:45", "14:45"):
        m = int(H.m[i]); j = P.at(F, m); c = float(H.c[i]); s = 1 if e > c else -1; w = [x for x in range(F.off, j + 1) if P.color(F, x) == -s]
        if not w: continue
        t = min(w, key=lambda x: s * (F.l[x] if s > 0 else F.h[x])); far, r = (F.l[t], F.h[t] - F.l[t]) if s > 0 else (F.h[t], F.h[t] - F.l[t]); mid, out_ = far + s * .5 * r, far + s * .44 * r
        if H.m[i] <= F.m[t] or not (s * (c - mid) > 0 >= s * (H.c[i - 1] - mid)) or abs(e - c) < max(2 * abs(c - out_), Q["far"] / 100 * c): continue
        with np.errstate(invalid="ignore"): out.append(I(D, s, m, tgt=e, itgt2=None, sig=sig_from(D, 5, s * (c5 - out_) < 0), tag=f"point of balance {mid:.0f}"))
    return out


@strat("V183", "Hammer at support, buy 200-point ITM call, trail stop (Nifty Live with Vivek)", "buy",
       P=dict(strike="itm4", maxn=2, t0="09:20", t1="14:45", tp=53.0, tol=5.0),
       notes="5-minute NIFTY falls to a support, bounces, and comes down to it a second time; the first touch is skipped as a possible trap. When a hammer closes above the support, the call 200 points in the money is bought in the next "
             "candle. Stop under the hammer, 15 to 40 NIFTY points; target 53 points. The stop is moved up under each new swing low, and to cost once the option is about 31 points up (Rs 2,000 a lot). The mirror, "
             "a shooting star at the second touch of a resistance, buys the put.",
       filled="The support was marked by eye: here yesterday's high, low and close, 15-minute turning points and round hundreds. Stop distance and candle size are not spoken: the trade dipped 12 to 13 points before it turned, so the stop is at "
              "least 15. Between the two touches price must have gone at least 15 points away. After the 31 points the stop follows at that distance. The put side is the mirror; two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); out = []; tol = Q["tol"]
    for i in H.today("09:30", "14:45"):
        s = P.pin(H, i)
        if not s: continue
        m = int(H.m[i]); low, high = (H.l, H.h) if s > 0 else (-H.h, -H.l)
        for lv in _sr(D, m - 5):
            x = s * lv
            if not (low[i] <= x + tol and s * H.c[i] > x): continue
            first = next((j for j in range(H.off, i - 1) if low[j] <= x + tol), None)
            if first is None or np.max(high[first + 1:i]) < x + 15: continue
            st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i], least=15)
            out.append(I(D, s, m, st, pts=Q["tp"], trail_pts=(30.8, 30.8), sig=_swing_exit(D, H, s, m), tag=f"second touch of {lv:.0f}")); break
    return out


@strat("V185", "ITM option trend ride on 5-minute breaks, delta 0.75 to 0.90 (Virendra Pandey)", "buy",
       P=dict(strike="itm4", days="no_exp", maxn=2, t0="09:20", t1="14:45", tp=45.0),
       notes="5-minute NIFTY. While it makes lower highs and lower lows, a close under the last swing low buys the put 200 points in the money. When a close above the last swing high ends the downtrend, the call is bought instead; the same the other "
             "way round. The stop is the last swing point on the other side and moves with every new one. One of two lots leaves at 45 points of premium, the other rides until its stop is hit or 3:15 pm; two trades a day, none on expiry day.",
       filled="The entry was only 'the break': here a 5-minute close beyond the last swing point, which needs two candles on each side to count. The delta of 0.75 to 0.90 is taken as four strikes in the money, as in the video's example. The first "
              "target of 40 to 50 points is set at 45.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            lv = P.bos(H, i, s)
            if lv is None or not P.structure(H, i - 1): continue
            L = P.last_swings(H, i, -s, 1, 2); m = int(H.m[i]); c = float(H.c[i])
            if not L: continue
            st = L[0][1] - s; st = st if s * (c - st) >= 10 else c - s * 10
            out.append(I(D, s, m, st, ptgt_pts=Q["tp"], itgt2=None, sig=_swing_exit(D, H, s, m, 2), tag=f"break of {lv:.0f}"))
    return out


# ------------------------------------------------------------------------------------------------------ V194-2 .. V226
def _old_first(D, k=1):
    """high and low of the first 15 minutes of the k-th session before"""
    B = D.IX.bars_all(15); return (float(B["h"][D.ix - k][0]), float(B["l"][D.ix - k][0])) if D.ix >= k else (NAN, NAN)


@strat("V194-2", "Wait for 15m close or sweep-and-reclaim at a support (trap avoidance) (THE INDIAN MARKET)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45"),
       notes="Marked levels: the low and high of the first hour (from 10:15), of the previous session's first 15 minutes, and yesterday's low and high. Nothing is done while a candle has not closed. A 15-minute candle "
             "that dips under a low and closes back above it is a trap for sellers: the call is bought. A 15-minute close below the low is a true breakdown: the put; the highs work the same way round. Stop beyond "
             "the candle's tip (after a break: 15 points back beyond the level), 10 to 40 NIFTY points; target the next level.",
       filled="Stop, target, option and exact entry are not given: the candle's tip, the next support or resistance at least one risk away (else twice the risk), and the ATM option are ours. The levels are the two the trader "
              "names (the 10:15 low and Friday's 9:30 low) plus yesterday's low and high; the high side is the mirror. The remark that a fourth test of a support breaks it is not used. Two trades a day.")
def _(D, Q):
    H = P.hist(D, 15); out = []; h1, l1 = _old_first(D)
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i]); L = {1: [D.PL, l1], -1: [D.PH, h1]}
        if m > 60: h, l = P.first_range(D, 60); L[1].append(l); L[-1].append(h)
        for q in (1, -1):                                                                                      # q 1: at a low, -1: at a high
            for lv in L[q]:
                if not lv == lv: continue
                if P.sweep(H, i, q, level=lv) is not None: s, st = q, P.stop_by(D, q, m, H.l[i] if q > 0 else H.h[i]); tag = f"swept {lv:.0f} and came back"
                elif q * (H.c[i] - lv) < 0 <= q * (H.c[i - 1] - lv): s = -q; st = P.stop_by(D, s, m, lv - s * 14); tag = f"15-minute close through {lv:.0f}"
                else: continue
                r = abs(D.Cf[m] - st); g = _next(D, s, m, r); out.append(I(D, s, m, st, rr=2.0, tgt=g if g == g else None, tag=tag))
    return out


@strat("V194-3", "Go bearish when price falls below client-averaging zone (THE INDIAN MARKET)", "buy",
       P=dict(maxn=2, t0="13:00", t1="14:45", pts=30.0),
       notes="From 11:30 on, every small turning low of two 5-minute candles (a red one, then a green one) is taken as a place where retail clients bought; the average of those lows is their zone. From 1 pm, when a "
             "5-minute candle closes below that average and more calls than puts have been written since the open, the clients sit on a loss and the ATM put is bought. Only a close above the highest price since 11:30 "
             "allows a call. Half leaves after 30 NIFTY points, the rest is held to 3:15 pm.",
       filled="No stop is given: here just beyond the last turning point on the other side, 15 to 40 NIFTY points. The 100 Sensex points of the target are about 30 on NIFTY. The FII and client figures of the video are not "
              "available live: the written calls and puts of this week's options stand in. At least two turning lows are needed. ATM strike; two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); out = []; a = T("11:30"); lows = []; j0 = next((i for i in range(H.off, H.off + H.n) if H.t0[i] >= a), None)
    if j0 is None: return []
    prev = None
    for i in range(j0 + 1, H.off + H.n):
        if not np.isfinite(H.c[i]): break
        if P.color(H, i - 1) < 0 < P.color(H, i): lows.append(min(H.l[i - 1], H.l[i]))
        m = int(H.m[i]); c = float(H.c[i]); avg = float(np.mean(lows)) if len(lows) > 1 else NAN; side = c < avg if avg == avg else None; top = float(np.nanmax(H.h[j0:i])); s = 0
        if side and prev is not True and T("13:00") <= m <= T("14:45"):
            dc, dp = P.oi_flow(D, m); s = -1 if dc > dp else 0
        elif c > top >= H.c[i - 1] and T("13:00") <= m <= T("14:45"): s = 1
        prev = side if side is not None and m >= T("13:00") - 5 else None
        if s:
            L = P.last_swings(H, i, -s, 1, 1); out.append(I(D, s, m, P.stop_by(D, s, m, L[0][1] if L else NAN, least=15), pts=Q["pts"], itgt2=None, tag=f"below the clients' average {avg:.0f}" if s < 0 else f"above the high {top:.0f}"))
    return out


@strat("V194-6", "Swing and liquidity-sweep reading on option charts (live) (THE INDIAN MARKET)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45"),
       notes="In a falling market the trader watches the 5-minute chart of the ATM call. A red candle that closes below the call's last swing low means panic among the call buyers: the ATM put is bought. A candle that only dips below and "
             "closes back is a sweep and does not count. The put is sold when the call reaches its next lower swing low, or when a 5-minute candle of the call closes back above the broken low. In a rising market the mirror: the put's "
             "chart breaks down and the call is bought.",
       filled="Entry, stop, exit and strike are not given as rules: the break itself, the close back above and the next lower swing (at least 5 points away; without one the trade runs to 3:15 pm) are ours, taken from how the trader reads the "
              "chart. A swing needs two candles on each side. Falling means NIFTY under its 15-minute 20 EMA and yesterday's close (the EMA decides when they differ). The rising side is the mirror; two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i]); s = P.view(D, m)
        if not s: continue
        K = D.atm(m); X = P.opt_chart(D, -s, K, 0, 5, 1)
        if X is None: continue
        j = X.off + (m + 1) // 5 - 1
        if j < 3 or not np.isfinite(X.c[j]) or not X.c[j] < X.o[j]: continue
        lv = P.bos(X, j, -1)
        if lv is None: continue
        low = [p for x, p in P.last_swings(X, j, -1, 10) if p < X.c[j] - 5]; c = X.c[X.off:]
        with np.errstate(invalid="ignore"): sig = sig_from(D, 5, c > lv); sig = sig | (D.opt(-s, K, 0)["cf"] <= max(low)) if low else sig
        out.append(dict(I(D, s, m), sig=sig, tag=f"the {'call' if s < 0 else 'put'} broke {lv:.0f}"))
    return out


@strat("V201", "Strong red opening candle under a key level, buy puts (Rdev Trader)", "buy",
       P=dict(maxn=1, tx="12:40", big=1.5),
       notes="In the first two minutes (9:16 and 9:17) NIFTY falls in one fast red candle from above a support or round level to below it: the ATM put is bought, no recovery is expected. If it only dips under the level and closes back above it in "
             "green, the call is bought instead. Target: twice the way back to the candle's far end. There is no stop, the loss is taken in full; what is still open is sold at 12:40. One trade a day.",
       filled="The minimum target was never named: twice the candle's own risk stands in. Bank Nifty, Sensex and NIFTY were bought together; here NIFTY alone. Levels: yesterday's high, low and close, 15-minute turning points and round hundreds. "
              "'Fast' means at least 1.5 times the average 1-minute candle and a body of 60%. The time exit is the minute the trader sold.")
def _(D, Q):
    H = P.hist(D, 1, 1); a = H.atr(H.off - 1, 60) if H.off else NAN; L = _sr(D, 0, own=False) if np.isfinite(D.Cf[0]) else []; out = []
    for m in range(0, min(2, D.upto + 1)):
        if not np.isfinite(D.C[m]): continue
        o, c, h, l = float(D.open), float(D.C[m]), float(np.nanmax(D.H[:m + 1])), float(np.nanmin(D.L[:m + 1]))
        if not h - l >= Q["big"] * a: continue
        for lv in L:
            if o > lv > c and o - c >= .6 * (h - l): out.append(I(D, -1, m, tgt=c - 2 * max(h - c, 10), tag=f"fell through {lv:.0f}")); break
            if o > lv and l < lv < c and D.C[m] > D.O[m]: out.append(I(D, 1, m, tgt=c + 2 * max(c - l, 10), tag=f"held above {lv:.0f}")); break
    return out


@strat("V206-1", "Pre-marked zone, wait at level, Rs 10,000 target (Trade For Sure) (Trade For Sure)", "buy",
       P=dict(strike="itm2", maxn=1, tx="15:00", pad=10.0),
       notes="Support and resistance zones, 20 points wide, are marked before the market opens. As soon as NIFTY touches the upper edge of the next support zone, the call 100 points in the money is bought; at the lower edge of the next resistance "
             "zone, the put. Nothing is done in between, whatever colour the candles have. After the entry only three things end the trade: the full stop (25.6 points of premium), the full target of Rs 10,000 on 3 lots (51.3 points) or 3 pm. One trade a day.",
       filled="The stop is not spoken in this video: the Rs 5,000 of the same trader's other videos is used. Zones were drawn by eye: here 10 points on each side of yesterday's high, low and close, the 15-minute turning points of the last four days and round "
              "hundreds, at least 15 points away from the first price. The strike follows the other videos. The put bought after a triangle broke, in the same video, is V206-2.")
def _(D, Q): return _marked(D, _sr(D, 0, own=False), pad=Q["pad"])


@strat("V206-2", "Triangle breakout fails, trade the breakdown (group call) (Trade For Sure)", "buy",
       P=dict(strike="itm1", side="put", maxn=1, t0="09:20", t1="14:30", tx="15:00"),
       notes="On 5-minute NIFTY the lines through the last tops and bottoms run together (a triangle). A close above the upper line fails: within six candles one closes back below it. When a candle then closes below the lower line as well, the put 50 "
             "points in the money is bought. Stop 25.6 and target 51.3 points of premium, out at 3 pm at the latest. One trade a day.",
       filled="No numbers are given at all: stop and target are those of the same trader's series (Rs 5,000 and Rs 10,000 on 3 lots). The breakdown must come within an hour of the failure. The lines go through the last two confirmed tops and bottoms. "
              "A 'retest' is mentioned in passing, without saying of what, and is not asked for. Only the put side is taught.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for b, i, s, line, v, g in _failed_breaks(H):
        if s > 0: continue
        x = next((x for x in range(i, min(i + 12, H.off + H.n)) if np.isfinite(H.c[x]) and H.c[x] < v + g * (x - b)), None)
        if x is not None: out.append(dict(I(D, -1, int(H.m[x])), pstop_pts=25.6, ptgt_pts=51.3, tag=f"triangle broken downwards at {v + g * (x - b):.0f}"))
    return sorted(out, key=lambda x: x["m"])


@strat("V210", "Call at marked support near 25,850, full stop or full target (Trade For Sure) (Trade For Sure)", "buy",
       P=dict(strike="itm1", maxn=2, tx="15:00", up=30.0, near=5.0),
       notes="NIFTY makes its low of the morning and turns up by at least 30 points. The trader does not buy high but waits until price comes back to within 5 points of that low and buys the call 50 points in the money there. Stop 25.6 points of premium, target "
             "51.3 (Rs 5,000 and Rs 10,000 on 3 lots), nothing in between, out at 3 pm. A second trade only after a stop with at least two hours left, so before 1 pm; none after a target. The mirror at the morning's high buys the put.",
       filled="How the support is found is not said: here the lowest price of the day so far, made before noon, with three higher 5-minute candles after it. The strike is taken from the premium named (206 to 210). The 200 EMA only "
              "explains why the trade failed and is no rule. The put side is the mirror, as in the trader's other videos.")
def _(D, Q):
    H = P.hist(D, 5); ev = []
    for a, p, q, kn in P.swings(H, 3):
        if a < H.off or H.m[a] > T("12:00"): continue
        s = -q; X, Y = (D.L, D.H) if s > 0 else (-D.H, -D.L); lv = s * p; m0 = int(H.m[kn]) + 1
        if np.nanmin(X[:m0]) < lv: continue                                                                     # not the day's low
        for m in range(int(H.m[a]) + 1, min(T("14:30"), D.upto) + 1):
            if X[m] < lv - 1 and m < m0: break
            if m >= m0 and X[m] <= lv + Q["near"]:
                if np.nanmax(Y[int(H.m[a]) + 1:m]) >= lv + Q["up"]: ev.append((m, 0, s, p))
                break
    return _fixed(D, ev)


@strat("V213-1", "In-the-money option on a level break, stop on spot (Booming Bulls)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", gap=.15),
       notes="NIFTY opens at least 0.15% higher. When a 5-minute rejection candle (long lower wick) or a big power candle closes above a level, the call 100 points in the money is bought, on expiry day 200 points; stop at the day's low on NIFTY. "
             "Half leaves when NIFTY has gone as far as the stop is away, the rest at twice that or back at the entry price. The put is bought when a head-and-shoulders top is completed, with the stop at the day's high. "
             "At most two trades a day, so never more than two stop-losses.",
       filled="Levels: yesterday's high, low and close, 15-minute turning points, the first 15 minutes and round hundreds. Candle size and target are not stated: 5 minutes, once and twice the stop distance (the trader only asks that the reward is bigger). "
              "The stop is at least 10 points away. The head and shoulders is made of three confirmed 5-minute tops and a close under the line between them; it may come on any day.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    def add(s, i, tag):
        m = int(H.m[i]); h, l = P.so_far(D, m); c = float(D.Cf[m]); st = P.stop_by(D, s, m, l if s > 0 else h, most=400); r = abs(c - st)
        out.append(I(D, s, m, st, rr=1.0, itgt2=c + s * 2 * r, ibe=1.0, K=D.atm(m) - s * (200 if D.is_exp else 100), tag=tag))
    for i in H.today("09:20", "14:45"):
        if D.gap >= Q["gap"] and 1 in (P.strong(H, i), P.pin(H, i)):
            lv = next((x for x in _sr(D, int(H.m[i]) - 5) if H.c[i] > x >= (H.c[i - 1] if i > H.off else H.o[i])), None)
            if lv is not None: add(1, i, f"close above {lv:.0f}")
        if P.shoulders(H, i, -1) is not None: add(-1, i, "head and shoulders")
    return out


def _v213_roll(D, Q, pos, m):
    """on the last afternoon the call is exchanged once for next week's; from then on the target is watched here"""
    x = pos.x; tgt = float(pos.tag.split()[-1])
    if x.get("rolled"): return "NIFTY target" if D.H[m] >= tgt else None
    if pos.legs[0]["exp"] == D.d and m == T("15:05"):
        x["rolled"] = 1; return [("close", 0, "rolled into next week"), ("open", 1, D.atm(m), 1, 1, 1)]


@strat("V213-2", "Daily area-of-interest swing futures buy (Booming Bulls)", "buy",
       P=dict(strike="atm", expiry="next", side="call", maxn=1, t0="15:10", t1="15:10", look=100), manage=_v213_roll,
       notes="Daily NIFTY chart, held for days. An area of interest is a demand zone: a few small daily candles from which a strong rise started, not closed through since. When price has come back into it and the day is green at 3:10 pm, next week's ATM "
             "call is bought. Stop 5 points under the zone, target one and a half times the stop distance. If neither is hit by the expiry, the trade is rolled over once into the following week's ATM call.",
       filled="The stock futures of the video (Reliance, SBI Life) become NIFTY, and the monthly future becomes next week's call. How the area is drawn is not explained: strong daily candles of the last 100 days with a body of 60% mark it. The target is only "
              "'a bit bigger' than the stop: 1.5 times. The candle is judged at 3:10 pm, as the day must be nearly over. Selling the top is not taught.")
def _(D, Q):
    H = P.hist(D, 375, 130); m = T("15:10"); i = H.off - 1; c = float(D.Cf[m]) if m <= D.upto else NAN
    if i < 20 or not c > D.open: return []
    lo = P.so_far(D, m)[1]
    for a, b, q in P.zones(H, i, 1, look=Q["look"]):
        if q < i and lo <= b and c > a: st = max(a - 5, c - 590); return [I(D, 1, m, st, rr=1.5, carry="expiry", tag=f"daily zone {a:.0f} to {b:.0f}, target {c + 1.5 * (c - st):.0f}")]
    return []


def _v217(D, Q, pos, m):
    x, L = pos.x, pos.legs; op = [i for i, g in enumerate(L) if g["open"]]; px = pos.price(op[0], m) if op else NAN
    if px != px: return None
    avg = float(np.mean([g["in"] for g in L])); x["hi"] = max(x.get("hi", 0.0), px); sold = len(L) - len(op)
    if px <= .7 * avg: return "premium stop"
    if not sold and len(op) < 5 and (m + 1) % 5 == 0:                                                           # add
        B = D.bars(5); j = m // 5; o, h, c = B.o[j], B.h[j], B.c[j]; ref = [vwap_arr(D)[m], D.ind("st", 5, 10, 3.0)[0][j], B.h[0]]
        if c < o and (j == 0 or any(h >= v - 3 and c < v for v in ref)): return [("open", -1, L[0]["K"], 1, 0, 1)]
    if len(op) > 2 and px >= avg * (1.16 if not sold else 1.40): return [("close", op[0], "a lot sold in profit")]
    if len(op) <= 2 and x["hi"] >= 1.16 * avg and px <= max(.85 * x["hi"], avg): return "trailing stop"


@strat("V217", "Averaged put buying after a weak open (Shiva) (Options Scalping)", "buy",
       P=dict(strike="p50", side="put", maxn=1, t0="09:16", t1="09:19"), manage=_v217,
       notes="NIFTY falls below a level in the first five minutes: one lot of a put of about Rs 50 is bought. A lot is added when the first 5-minute candle closes red, and again whenever a 5-minute candle is turned back at the VWAP, the Supertrend or the high of "
             "the opening candle, up to five lots. Everything is sold when NIFTY is 40 points above the level or the premium falls to 70% of the average price. In profit one lot is sold 16% above the average, "
             "one at 40%, and the last two trail 15% behind the best price.",
       filled="The stop levels come from the video's numbers (level 23,800, stop 23,840; premium stop 30 on an average of 43; sales at 50 and 60). The strike follows the premium of Rs 43 to 65; the level is yesterday's high, low and close, 15-minute turning points and round "
              "hundreds, at most 40 points above the price. Supertrend 10, 3 on 5 minutes; the most lots, the 15% and the 3:15 pm exit are ours. Lots added as the trade moves in favour are left out. The video was on expiry day; the rule runs daily.")
def _(D, Q):
    for m in range(1, 5):
        if m > D.upto or not np.isfinite(D.C[m]): continue
        c = float(D.C[m]); L = [x for x in _sr(D, 0, own=False) if c < x <= c + 38 and x <= max(D.open, D.PC)]
        if L and c < D.open and (D.C[m] < D.O[m] or D.C[m] < D.C[m - 1]): lv = min(L); return [I(D, -1, m, lv + 40, tag=f"weak open under {lv:.0f}")]
    return []


@strat("V218", "Early put buy against trapped buyers (Intraday Hunter) (Intraday Hunter)", "buy",
       P=dict(side="put", maxn=1, t0="09:25", t1="10:30"),
       notes="Yesterday closed strongly up and today opens flat or slightly higher (from 0.1% down to 0.5% up). Yesterday's buyers are the target. The trader skips the first rejection near the day's high; at the second red 5-minute candle turned back there, "
             "the ATM put is bought early, before the day's low breaks. Stop above the day's high, 10 to 40 NIFTY points; target twice the risk. No entry on sudden big candles; one trade, 9:25 to 10:30.",
       filled="Stop, target and entry candle are not given in numbers; the loss limit becomes the day's high. A strong day has a body of at least half its range. A rejection is a red candle whose high comes within a third of an average candle of the day's high. A big "
              "candle is over twice the average. Bank Nifty and Sensex puts become the NIFTY put; only the put side is taught.")
def _(D, Q):
    if P.day_kind(D) != 1 or not -.1 <= D.gap <= .5: return []
    H = P.hist(D, 5); n = 0; out = []
    for i in H.today("09:20", "10:30"):
        a = H.atr(i - 1); hi, lo = float(np.nanmax(H.h[H.off:i + 1])), float(np.nanmin(H.l[H.off:i])) if i > H.off else NAN
        if not (P.color(H, i) < 0 and H.h[i] >= hi - a / 3): continue
        n += 1; m = int(H.m[i])
        if n < 2 or P.rng(H, i) > 2 * a or H.c[i] < lo: continue
        out.append(I(D, -1, m, P.stop_by(D, -1, m, hi), rr=2.0, tag="second rejection at the high"))
    return out


@strat("V225", "1-minute triangle breakout, spot and option chart, PMP exit (NiFTY Gurukulam)", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", n=5, wait=5), manage=_v92_rest,
       notes="1-minute NIFTY forms a clean triangle: falling tops and rising bottoms. A candle closes out of it; the trader then waits for the ATM option's own chart (call for up, put for down) to close above the line of its last tops too, within five minutes, "
             "and buys at that close. Stop on NIFTY behind the last swing, 8 to 25 points. Half leaves at 1:1, the rest when a 1-minute candle closes back across the 5 EMA, at 1:4 at the latest. No trade without the triangle.",
       filled="The PMP indicator is the trader's own and unpublished: the 5 EMA, named as the other way out, is used. The triangle was drawn by hand: here the lines through the last two tops and bottoms, each with three candles on both sides. The stop distance is not "
              "given. The levels between which the trader does not trade are not explained and left out. Three trades a day, as this is a scalp.")
def _(D, Q):
    H = P.hist(D, 1, 1); out = []; busy = -1
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i])
        if m <= busy: continue
        a, b = P.trendline(H, i, 1, 3, rise=False), P.trendline(H, i, -1, 3, rise=True)
        if a is None or b is None or not a[0] > b[0]: continue
        s = 1 if H.c[i] > a[0] and H.c[i - 1] <= a[0] - a[1] else -1 if H.c[i] < b[0] and H.c[i - 1] >= b[0] - b[1] else 0
        if not s: continue
        ln, g = a if s > 0 else b; K = D.atm(m); X = P.opt_chart(D, s, K, 0, 1, 1); busy = m + Q["wait"]
        if X is None: continue
        q = ("b1top", s, K)
        if q not in D._oc: D._oc[q] = _turns(X.h, X.l, 2)[0]
        for k in range(m, min(m + Q["wait"], D.upto, T("14:45")) + 1):
            if not np.isfinite(D.C[k]) or not s * (D.C[k] - (ln + g * (k - m))) > 0: break
            j = X.off + k; w = D._oc[q]; w = w[w <= j - 2][-2:]
            if len(w) == 2 and X.c[j] > X.h[w[1]] + (X.h[w[1]] - X.h[w[0]]) / (w[1] - w[0]) * (j - w[1]):
                L = P.last_swings(H, H.off + k, -s, 1, 3); st = P.stop_by(D, s, k, L[0][1] if L else NAN, least=8, most=25); c = float(D.Cf[k])
                out.append(I(D, s, k, st, rr=1.0, itgt2=c + s * 4 * abs(c - st), tag="triangle broken on both charts")); break
    return out


@strat("V226", "Support-zone call buy, Rs 5,000 stop, Rs 10,000 target (Trade For Sure) (Trade For Sure)", "buy",
       P=dict(strike="itm2", maxn=2, tx="15:00", pad=10.0),
       notes="Zones come from the big charts: the high, low and close of last week and yesterday, last month's high and low, and the daily turning points of the last three months, 10 points on each side. As soon as NIFTY enters a support zone, even right after the "
             "open, the call 100 points in the money is bought; at a resistance zone the put. Stop Rs 5,000 on 3 lots (25.6 points of premium), target Rs 10,000 (51.3), and Rs 20,000 (102.6) for a call after an open at least 0.15% higher. Out at 3 pm.",
       filled="How the zones are drawn is not shown; the levels above stand in. When the market opens inside a zone, the direction of the gap decides, as in the video. Waiting for the middle or the bottom of the zone is left to feeling there and not used. The put side "
              "is only mentioned. As in the trader's other videos: a second trade only after a stop and before 1 pm, none after a target; the strike too.")
def _(D, Q):
    H = P.hist(D, 375, 65); w, mo = P.week_ohlc(D), P.month_ohlc(D); px = float(D.open); up = P.gap_kind(D); pad = Q["pad"]
    L = [w[1], w[2], w[3], mo[1], mo[2], D.PH, D.PL, D.PC] + [p for a, p, q, kn in P.swings(H, 2) if kn < H.off]; ev = []
    with np.errstate(invalid="ignore"):
        for lv in L:
            if not lv == lv or not abs(lv - px) <= 600: continue
            s = (1 if lv < px else -1) if abs(lv - px) > pad else up
            if not s: continue
            m = _first((D.L[1:T("14:30") + 1] <= lv + pad) if s > 0 else (D.H[1:T("14:30") + 1] >= lv - pad), 1)
            if m is not None: ev.append((m, abs(lv - px), s, lv))
    out = _fixed(D, ev)
    for x in out: x["ptgt_pts"] = 102.6 if up > 0 and x["s"] > 0 else 51.3
    return out


# ------------------------------------------------------------------------------------------------------ V227-3 .. V298-2
@strat("V227-3", "Asia range (to 12:45) with 30-minute 5 EMA, then Europe sweep (Dr. Devendra) (Upsurge Club)", "buy",
       P=dict(maxn=2, t0="12:50", t1="14:45"),
       notes="The range from 9:15 to 12:45 is drawn as one big candle: Europe's session will test its high and low. In the afternoon NIFTY falls below the range's low; when a 5-minute candle then closes back above it, and the 5 EMA of the 30-minute chart "
             "still lies above the price (it has to be touched again soon), the trader drops the put idea and buys the ATM call. Stop under that small candle, 10 to 40 NIFTY points. Half leaves at 1:1, the rest at 1:2. "
             "The mirror above the range's high buys the put; two trades a day.",
       filled="The 'barricade' was drawn by hand: the low (high) of the range is used. Strike (ATM), the 5-minute entry chart and the latest entry, 2:45 pm, are ours. The rule 'touched within five or six candles' is taken as the reason for the "
              "direction, not as a count. The mirror for the put is only hinted at in the video.")
def _(D, Q):
    if D.upto < T("12:50") - 1: return []
    H, F = P.hist(D, 5), P.hist(D, 30); e = F.ind("ema", 5); hi, lo = P.first_range(D, 210); out = []
    for i in H.today("12:50", "14:45"):
        m = int(H.m[i]); j = P.at(F, m); c = float(H.c[i])
        for s, lv in ((1, lo), (-1, hi)):
            if not (s * (c - lv) > 0 >= s * (H.c[i - 1] - lv) or P.sweep(H, i, s, level=lv) is not None) or not s * (e[j] - c) > 0: continue
            st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); out.append(I(D, s, m, st, rr=1.0, itgt2=float(D.Cf[m] + s * 2 * abs(D.Cf[m] - st)), tag=f"back over {lv:.0f}"))
    return out


@strat("V239-1", "15m close at liquidity/FVG/2.5 SD zone, put or call (Trade Circuit) (Trade Circuit)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:30", t1="14:45", most=20.0),
       notes="15-minute NIFTY. Price takes the stops above the last swing high and the candle closes back below it, or it taps a fair value gap from below and closes strongly down: a put of about Rs 130 is bought; the mirror buys the call, but not "
             "while tops and bottoms are falling. The stop is NIFTY's last small swing, or 10 points of premium if that comes first; when the swing is more than 20 NIFTY points away there is no trade. Half is sold at 10 points of profit, then "
             "the stop is at cost and follows 10 points behind; the rest aims at 30 points. Two trades a day.",
       filled="The zones were drawn by eye: the last confirmed 15-minute swing and unfilled fair value gaps stand in. The 2.5 standard deviation zones, the Fibonacci tool and the 'black line' have no stated settings and are left out here (the line is played in "
              "V66). The small swing is the last 5-minute turning point, at least 8 points away. The targets are the video's 138, 148 and 158 from 128. A second trade is the trader's re-entry or second setup.")
def _(D, Q):
    H, F = P.hist(D, 15), P.hist(D, 5); out = []
    for i in H.today("09:30", "14:45"):
        s = P.color(H, i); m = int(H.m[i])
        if not s or (s > 0 and P.structure(H, i) < 0): continue
        lv = P.sweep(H, i, s); tag = f"liquidity taken at {lv:.0f}" if lv is not None else ""
        if lv is None and P.strong(H, i) == s:
            z = next(((lo, hi) for lo, hi, q in P.gaps(H, i, s) if q < i and (H.l[i] <= hi if s > 0 else H.h[i] >= lo)), None); tag = f"fair value gap {z[0]:.0f} to {z[1]:.0f}" if z else ""
        if not tag: continue
        c = float(D.Cf[m]); L = [p for x, p in P.last_swings(F, P.at(F, m), -s, 3, 1) if s * (c - p) > 0]
        if not L or s * (c - L[0]) > Q["most"]: continue
        K = D.by_premium(s, m, 130.0, 0, 90, 170)
        if K is None: continue
        out.append(dict(I(D, s, m, c - s * max(s * (c - L[0]) + 1, 8.0)), K=K, pstop_pts=10.0, ptgt_pts=10.0, ptgt2=P.prem(D, s, K, m) + 30, trail_pts=(10.0, 10.0), tag=tag))
    return out


@strat("V239-2", "Telegram put signal with TP1/TP2/TP3 (continuation in selling) (Trade Circuit)", "buy",
       P=dict(strike="sig", maxn=1, t0="09:30", t1="14:45"),
       notes="NIFTY is falling and a 15-minute candle closes below the last swing low, so the selling goes on: four lots of a put of about Rs 165 are bought. The stop is 17 points of premium for all of them and is never moved. One lot is sold at 17 points of "
             "profit, one at 32 and the major part, two lots, at 52. What is left at 3:15 pm is sold. One trade a day.",
       filled="The message only gave prices: buy at 163 to 167, stop 148, targets 182, 197 and 217; they are turned into points from 165. What set it off was not said beyond 'continuation of selling': the break of the last confirmed 15-minute low, with NIFTY under its "
              "15-minute 20 EMA and yesterday's close (the EMA decides when they differ), is ours. The strike is the put nearest Rs 165 (140 to 190).")
def _(D, Q):
    H = P.hist(D, 15); out = []
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i]); lv = P.bos(H, i, -1)
        if lv is None or P.view(D, m) >= 0: continue
        K = D.by_premium(-1, m, 165.0, 0, 140, 190)
        if K is not None: out.append(legs_intent(m, [(-1, K, 1, 0, 1), (-1, K, 1, 0, 1), (-1, K, 1, 0, 2)], s=-1, dir=-1, ref=float(D.Cf[m]), lstop_pts=[17.0] * 3, ltgt_pts=[17.0, 32.0, 52.0], tag=f"selling goes on under {lv:.0f}"))
    return out


@strat("V245", "One call per day on a retrace, 40-point stop (VICKY OPTIONS TRADING)", "buy",
       P=dict(strike="sig", side="call", maxn=1, t0="09:16", t1="09:45", at=104.0),
       notes="Just after the open the trader picks a call that costs a little more than Rs 104. The price must first come back: when the premium falls to 104 or less, by 9:45, that call is bought. Stop 40 points of premium, target 80. One trade a day; "
             "after the stop nothing more is done.",
       filled="Why a call and which day is not said, so the rule runs every day and only buys calls. The strike is the call nearest Rs 115 at the end of the first minute (106 to 135), so that a fall to 104 is a real pullback; in the video it was about at the "
              "money. A target is not given: twice the stop. The video's entry was between 9:15 and 9:20; it may take until 9:45 here.")
def _(D, Q):
    K = D.by_premium(1, 0, 115.0, 0, 106, 135)
    if K is None: return []
    c = D.opt(1, K, 0)["cf"]
    with np.errstate(invalid="ignore"): m = _first(c[1:T("09:45") + 1] <= Q["at"], 1)
    return [] if m is None else [dict(I(D, 1, m), K=K, pstop_pts=40.0, ptgt_pts=80.0, tag="premium back at 104")]


@strat("V253-1", "Round-number levels, 15m close then retest (Learn With Mishan)", "buy",
       P=dict(maxn=2, t0="10:30", t1="14:45", travel=100.0, back=50.0),
       notes="A line is drawn at every 50 points of NIFTY. The first hour is only watched: a clear rejection wick on that hourly candle gives the day's direction, otherwise its colour. On an up day a 15-minute candle must close above a line and NIFTY must have "
             "travelled 100 points; then price pulls back at least 50 points to that line, and when a green 15-minute candle closes above it again the ATM call is bought. Also bought is a close above a line that is a new high of the day "
             "and above the opening price. Down days are the mirror with puts; two trades a day.",
       filled="Stop and target are not given: the stop is just beyond the candle's tip, 10 to 40 NIFTY points, the target twice that. A rejection is a wick at least twice as long as the body. The 100 points are counted from the day's low to the highest price "
              "after the close above the line (the mirror for puts), and the pullback has to come within 5 points of the line. The strike is ATM.")
def _(D, Q):
    if D.upto < 59: return []
    G, H = P.hist(D, 60, 5), P.hist(D, 15); d = P.pin(G, G.off) or P.color(G, G.off); out = []
    if not d or not np.isfinite(G.c[G.off]): return []
    hi, lo = (H.h, H.l) if d > 0 else (-H.l, -H.h); c, o = d * H.c, d * H.o; a = H.off; op = d * D.open
    for i in H.today("10:30", "14:45"):
        if not c[i] > o[i]: continue
        m = int(H.m[i]); done = None; base = np.min(lo[a:i + 1])
        x = np.ceil(c[i] / 50) * 50 - 50                                                                        # the line just under the close
        if c[i - 1] <= x and c[i] > np.max(hi[a:i]) and c[i] > op: done = f"new {'high' if d > 0 else 'low'} beyond {abs(x):.0f}"
        elif lo[i] <= x + 5:
            j = next((j for j in range(a + 1, i) if c[j] > x >= c[j - 1]), None)
            if j is not None:
                t = j + int(np.argmax(hi[j:i])); top = hi[t]
                if top - np.min(lo[a:t + 1]) >= Q["travel"] and top - np.min(lo[t:i + 1]) >= Q["back"]: done = f"retest of {abs(x):.0f}"
        if done: out.append(I(D, d, m, P.stop_by(D, d, m, d * lo[i]), rr=2.0, tag=done))
    return out


def _v260(D, Q, pos, m):
    """once a 5-minute candle has closed further in the trade's direction, the trade is not allowed to become a loss"""
    x = pos.x; px = pos.price(0, m)
    if x.get("be"): return "back at cost" if px <= pos.legs[0]["in"] else None
    if m > pos.m0 and (m + 1) % 5 == 0 and pos.s * (D.Cf[m] - pos.ref) > 0 and px > pos.legs[0]["in"]: x["be"] = 1


@strat("V260", "Trend-direction put buy at a zone, close the day after the second trade (Sunny Samal)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", n=20), manage=_v260,
       notes="Direction first: NIFTY must be below its 20 EMA on the daily and on the 4-hour chart. When price comes back up to a 15-minute supply zone and a big red 5-minute candle closes down out of it, while the put's own candle is a big green one, the ATM put is "
             "bought; out when a 5-minute candle closes back through the zone, or beyond the 20 EMA. Target 30 NIFTY points; a stop 20 points of premium away is only for safety. After a close in the right direction the stop is at cost; "
             "the mirror above the averages buys calls. At most two trades; the day is over after a loss or a target.",
       filled="Direction was judged by eye from zones and liquidity: the two averages stand in. EMA length: 20; a zone is a few small 15-minute candles left by a strong one. Trend line, fake breakout and the 50% Fibonacci level are named without a rule and "
              "left out. The exit at the EMA counts only if price was on the right side of it at the entry. The strike is ATM; the call side is the mirror.")
def _(D, Q):
    H, F, G = P.hist(D, 5), P.hist(D, 15), P.hist(D, 240, 40); e4, e = G.ind("ema", 20), H.ind("ema", 20); s = P.day_view(D); out = []; c5, e5 = D.bars(5).c, D.ind("ema", 5, 20)
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); c = float(H.c[i])
        if not s or P.strong(H, i) != s or not s * (c - e4[P.at(G, m)]) > 0: continue
        j = P.at(F, m); z = next(((lo, hi) for lo, hi, q in P.zones(F, j, s) if q < j and (min(H.l[i - 1:i + 1]) <= hi and c > hi if s > 0 else max(H.h[i - 1:i + 1]) >= lo and c < lo)), None)
        if z is None: continue
        X = P.opt_chart(D, s, D.atm(m), 0, 5, 1)
        if X is None or P.strong(X, X.off + (m + 1) // 5 - 1) != 1: continue
        with np.errstate(invalid="ignore"): x = s * (c5 - (z[0] if s > 0 else z[1])) < 0; x = x | (s * (c5 - e5) < 0) if s * (c - e[i]) > 0 else x
        out.append(dict(I(D, s, m, pts=30.0), pstop_pts=20.0, sig=sig_from(D, 5, x), end_on_tgt=True, max_losses=1, tag=f"zone {z[0]:.0f} to {z[1]:.0f}"))
    return out


@strat("V277-3", "Spot swing high/low bias filter for put or call side (Systematic Trader Vivek)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45"),
       notes="On a day that opens lower the view is negative: when a strong red 1-minute candle closes below the last 5-minute swing low, the ATM put is bought. The view stays negative until NIFTY breaks the swing high and sustains above it, that is two 5-minute "
             "closes in a row above it with a green second candle; only then a call is bought. On a day that opens higher everything is mirrored. Stop beyond the last small swing, 10 to 40 NIFTY points. "
             "Target yesterday's low (for calls the high), or twice the risk when that is too near or already passed.",
       filled="The swings were picked by eye: here a 5-minute turning point with two candles on each side. A gap under 0.15% counts as none; then NIFTY against its 15-minute 20 EMA and yesterday's close gives the view. Stop, strike and number of trades (two) "
              "are not stated. 'Too near' means nearer than the stop. The mirror for rising days is ours.")
def _(D, Q):
    F, H = P.hist(D, 5), P.hist(D, 1, 1); g = P.gap_kind(D); out = []
    def add(s, m, tag):
        L = P.last_swings(F, P.at(F, m), -s, 1, 1); st = P.stop_by(D, s, m, L[0][1] if L else NAN); c = float(D.Cf[m]); t = D.PL if s < 0 else D.PH
        out.append(I(D, s, m, st, rr=2.0, tgt=t if s * (t - c) >= abs(c - st) else None, tag=tag))
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); b = g or P.view(D, m)
        if not b: continue
        j = P.at(F, m); L = P.last_swings(F, j, b, 1, 2)
        if L and b * (H.c[i] - L[0][1]) > 0 >= b * (H.c[i - 1] - L[0][1]) and P.strong(H, i) == b: add(b, m, f"strong close beyond {L[0][1]:.0f}")
        if F.m[j] == m and P.color(F, j) == -b:
            L = P.last_swings(F, j - 2, -b, 1, 2); f = lambda x: -b * (F.c[x] - L[0][1]) > 0
            if L and f(j) and f(j - 1) and not f(j - 2): add(-b, m, f"sustained beyond {L[0][1]:.0f}")
    return out


@strat("V283", "Scalp buys at support, exit at resistance in a channel (The Trade Square)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:30", t1="14:45", room=10.0),
       notes="Only the side of the bigger trend is traded: puts while NIFTY is under its averages, calls while it is above. On the 5-minute chart of that ATM option the premium falls back to its last swing low, holds above it (a higher low) and a green candle closes: "
             "the option is bought. It is sold at the previous swing high of the premium, which must be at least 10 points away, and cut when the support breaks. Up to three trades a day, none after 2:45 pm.",
       filled="The support, resistance and channel were drawn by hand: the option's own confirmed 5-minute turning points stand in, and 'back at support' means the lowest third between the two. The trend is NIFTY against its 15-minute 20 EMA and yesterday's close (the EMA decides when "
              "they differ). The stop is 1 point under the support, at least 5 points from the entry. Adding when buying returns is left out, as no rule is given; a new trade may follow after the exit.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i]); s = P.view(D, m)
        if not s: continue
        K = D.atm(m); X = P.opt_chart(D, s, K, 0, 5, 1)
        if X is None: continue
        j = X.off + (m + 1) // 5 - 1
        if j < 5 or not np.isfinite(X.c[j]) or not X.c[j] > X.o[j]: continue
        a, b = P.last_swings(X, j, -1, 1, 2), P.last_swings(X, j, 1, 1, 2)
        if not a or not b: continue
        sup, top, low, c = a[0][1], b[0][1], float(np.nanmin(X.l[j - 1:j + 1])), float(X.c[j])
        if sup < low <= sup + (top - sup) / 3 and top - c >= Q["room"] and j - 1 > a[0][0]: out.append(opt_intent(s, m, K, 0, stop=max(min(sup - 1, c - 5), .5), tgt=float(top), tag=f"premium back at {sup:.0f}"))
    return out


def _delta(D):
    """option volume of minutes in which NIFTY rose minus that of minutes in which it fell, by minute: stands in for buy minus sell orders"""
    c = D.Cf[:375]; p = np.concatenate([[D.open], c[:-1]])
    with np.errstate(invalid="ignore"): return np.nan_to_num(np.sign(c - p)) * P.volume(D)


@strat("V291-1", "Delta absorption and exhaustion reversal (Neeraj joshi)", "buy",
       P=dict(maxn=2, t0="09:45", t1="14:45"),
       notes="Delta is buying minus selling volume, read for each 5-minute candle; absorption means that four candles in a row have negative delta but NIFTY has not fallen; when a green candle follows, the ATM call is bought. Exhaustion: delta was very negative, then less negative, then turns "
             "positive with a green candle: also a call; the mirrors buy the put. Delta alone is never enough, the candle must agree. Stop beyond the last candles, 10 to 40 NIFTY points; target twice that. Two trades a day.",
       filled="A footprint chart needs every single order, which is not recorded: the contracts traded in this week's near options stand in, counted as buying in minutes in which NIFTY rose and as selling in minutes in which it fell. 'Not fallen' allows a "
              "quarter of an average candle; 'very negative' is 1.5 times the day's usual delta. Candle size, stop, target and strike are not stated and are ours.")
def _(D, Q):
    H = P.hist(D, 5); d = _delta(D).reshape(75, 5).sum(1); out = []
    for i in H.today("09:45", "14:45"):
        s = P.color(H, i); j = i - H.off
        if not s: continue
        x = s * d; tag = None
        if (x[j - 4:j] < 0).all() and s * (H.c[i - 1] - H.o[i - 4]) >= -.25 * H.atr(i - 1): tag = "absorption"
        elif x[j - 2] <= -1.5 * np.abs(d[:j - 2]).mean() and x[j - 2] < x[j - 1] < 0 < x[j]: tag = "exhaustion"
        if tag: m = int(H.m[i]); w = slice(i - 3, i + 1); out.append(I(D, s, m, P.stop_by(D, s, m, np.min(H.l[w]) if s > 0 else np.max(H.h[w])), rr=2.0, tag=tag))
    return out


def _stacks(D, H, size=5.0, x=3.0, rows=3):
    """price zones with `rows` or more stacked imbalances: [(low, high, s, index of the candle)]. A 5-minute candle is cut into rows of 5 points; a
    minute's volume is spread over the rows it traded in, as buying if NIFTY rose in it, else as selling; buying is compared with the selling one row
    below, selling with the buying one row above"""
    v = _delta(D); out = []
    for j in range(H.n):
        i = H.off + j; a = 5 * j
        if not np.isfinite(H.c[i]): continue
        b = int(H.l[i] // size); n = int(H.h[i] // size) - b + 1; up, dn = np.zeros(n + 2), np.zeros(n + 2)
        for m in range(a, a + 5):
            if not np.isfinite(D.L[m]) or not v[m]: continue
            p, q = int(D.L[m] // size) - b + 1, int(D.H[m] // size) - b + 2; (up if v[m] > 0 else dn)[p:q] += abs(v[m]) / (q - p)
        big = .5 * (up + dn).sum() / n
        for s, w in ((1, (up[1:-1] >= x * dn[:-2]) & (up[1:-1] >= big)), (-1, (dn[1:-1] >= x * up[2:]) & (dn[1:-1] >= big))):
            k = 0
            for r in range(n + 1):
                if r < n and w[r]: k += 1; continue
                if k >= rows: out.append(((b + r - k) * size, (b + r) * size, s, i))
                k = 0
    return out


@strat("V291-2", "Stacked footprint imbalance level (Neeraj joshi)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45"),
       notes="Each 5-minute candle is cut into price rows of 5 points. Where buying is at least 3 times the selling one row lower, in three or more rows on top of each other, buyers were clearly stronger: that price area is a support. When NIFTY has left it, comes back to it for the first "
             "time and a green candle closes above it, the ATM call is bought; the mirror area, with selling 3 times the buying, gives the put. Stop beyond the area, 10 to 40 NIFTY points; target twice the stop distance. Two trades a day.",
       filled="A real footprint needs every single order: here the contracts traded in this week's near options are spread over the prices NIFTY had in that minute, as buying if it rose and as selling if it fell. This is a rough picture. Rows of 5 points, three "
              "stacked rows, the closing candle, stop, target and strike are not stated and are ours. An area is dropped once a candle closes through it.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for lo, hi, s, q in _stacks(D, H):
        edge, far = (hi, lo) if s > 0 else (lo, hi); away = False
        for i in range(q + 1, H.off + H.n):
            if not np.isfinite(H.c[i]) or s * (H.c[i] - far) < 0: break
            touch = (H.l[i] <= edge) if s > 0 else (H.h[i] >= edge)
            if away and touch:
                if P.rejection(H, i, edge, s): m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, far), rr=2.0, tag=f"imbalance {lo:.0f} to {hi:.0f}"))
                break
            away = away or not touch
    return sorted(out, key=lambda x: x["m"])


def _value_area(v, share=.7):
    """(first row, row of most volume, last row) of the rows around the busiest one that hold 70% of the volume"""
    k = int(np.argmax(v)); a = b = k; got, need = v[k], share * v.sum()
    while got < need:
        l, r = v[a - 1] if a else -1.0, v[b + 1] if b + 1 < len(v) else -1.0
        if l < 0 and r < 0: break
        if r >= l: b += 1; got += r
        else: a -= 1; got += l
    return a, k, b


@strat("V291-3", "Volume profile VAH/VAL/POC support and resistance (Neeraj joshi)", "buy",
       P=dict(maxn=2, t0="10:15", t1="14:45", size=5.0),
       notes="A volume profile is started at the day's open: how much was traded at each price; the value area is the price range around the busiest price that holds 70% of the volume. Its lower edge is support: when a 5-minute candle reaches it and closes green above it, the ATM call "
             "is bought. Its upper edge is resistance: a red candle closing back below it buys the put; when price shoots through on a very large candle, there is no trade. Stop beyond the candle, 10 to 40 NIFTY points; target twice that. "
             "From 10:15, two trades a day.",
       filled="NIFTY has no volume of its own: the contracts traded in this week's near options in each minute stand in, counted in price rows of 5 points. The confirmation the trader asks for is taken as the candle that closes back. A 'very large' candle is over twice the average. "
              "The first hour is left to build the profile. Stop, target and strike are not stated.")
def _(D, Q):
    H = P.hist(D, 5); v = P.volume(D); z = Q["size"]; ok = np.isfinite(D.C) & (v > 0); out = []
    if not ok.any(): return []
    r = np.zeros(375, int); tp = (D.H + D.L + D.C) / 3; r[ok] = (tp[ok] // z).astype(int); base = int(r[ok].min())
    for i in H.today("10:15", "14:45"):
        m = int(H.m[i]); w = np.flatnonzero(ok[:m - 4]); s = P.color(H, i)
        if not s or len(w) < 30 or P.rng(H, i) > 2 * H.atr(i - 1): continue
        a, k, b = _value_area(np.bincount(r[w] - base, weights=v[w])); lv = (base + a) * z if s > 0 else (base + b + 1) * z
        if s * (H.c[i - 1] - lv) > 0 and P.rejection(H, i, lv, s): out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=2.0, tag=f"value area edge {lv:.0f}"))
    return out


@strat("V291-4", "Volume bubbles over 150 as direction hint (Neeraj joshi)", "buy",
       P=dict(maxn=2, t0="10:15", t1="14:45", big=2.0),
       notes="A volume bubble is a candle with unusually heavy trading. Small bubbles are ignored. When a 5-minute candle has at least twice the volume of the usual candle of the last hour and closes green, aggressive buyers are at work and the ATM call is bought; when it closes "
             "red, the ATM put. Stop beyond that candle, 10 to 40 NIFTY points; target twice the stop distance. Two trades a day, from 10:15.",
       filled="The bubble indicator and its number 150 belong to one chart and cannot be carried over: 'twice the usual volume' stands in (the video's example, 297, is about twice the limit). NIFTY has no volume, so the contracts traded in this week's near options are used. "
              "The body must be at least 40% of the candle, so that the colour means something. Entry, stop, target and strike are not stated and are ours.")
def _(D, Q):
    H = P.hist(D, 5); v = P.vol_bars(D, 5); out = []
    for i in H.today("10:15", "14:45"):
        j = i - H.off; s = P.color(H, i)
        if j < 12 or not s or not v[j] >= Q["big"] * v[j - 12:j].mean() > 0 or P.body(H, i) < .4 * P.rng(H, i): continue
        m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=2.0, tag="big volume bubble"))
    return out


@strat("V298-2", "Fibonacci retracement levels as support and resistance (Upsurge Club)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45"),
       notes="The Fibonacci tool is drawn over the last finished swing on the 5-minute chart, from its low to its high, whichever way price went. The 38.2%, 50% and 61.8% lines are ready-made supports and resistances. When NIFTY comes down to one of them and a green candle "
             "closes back above it, the ATM call is bought; when it comes up to one and a red candle closes back below, the put. Stop beyond the candle, 10 to 40 NIFTY points; target twice the stop distance. Two trades a day.",
       filled="The video explains the tool only and gives no trade: entry, stop, target, strike and candle size are all ours. A swing runs between two confirmed turning points with three candles on each side and must be at least three average candles long, so that the "
              "lines are apart from each other.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        s = P.color(H, i); g = P.leg(H, i - 1, 3)
        if not s or g is None or abs(g[1] - g[0]) < 3 * H.atr(i - 1): continue
        lv = next((x for x in (P.fib(g[0], g[1], y) for y in (.382, .5, .618)) if s * (H.c[i - 1] - x) > 0 and P.rejection(H, i, x, s)), None)
        if lv is not None: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=2.0, tag=f"Fibonacci line {lv:.0f}"))
    return out
