"""Coder 11: R2-177 R2-179-1 R2-180 R2-204 R2-208-1 R2-208-2 R2-217 (averages, bands and market structure on NIFTY's own chart, all option buying)."""
import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, scan


def _mean_so_far(x):
    """the average of today's candle values up to each candle (a VWAP anchored at the open, without volume: every candle counts the same)"""
    ok = np.isfinite(x); n = np.cumsum(ok); s = np.cumsum(np.where(ok, x, 0.0))
    return np.where(ok, s / np.maximum(n, 1), np.nan)


def _stop(D, s, m, level, ref, least=10.0, most=40.0):
    """a stop just behind `level` for a trade entered at the break of `ref`: at least `least` points behind both that break and the price"""
    return P.stop_by(D, s, m, s * min(s * level, s * ref - least + 1), least, most)


def _turn(x, i, s, k=3):
    """the last confirmed turning low (s 1, x = lows) or high (s -1, x = highs) known at candle i: what P.last_swings gives, without working through the whole chart"""
    z = s * x
    for j in range(i - k, k - 1, -1):
        if z[j] < z[j - k:j].min() and z[j] <= z[j + 1:j + k + 1].min(): return float(x[j])
    return float("nan")


@strat("R2-177", "Break of high/low anchored VWAPs and the first candle", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="5-minute NIFTY with two VWAP lines that start with the day, one made of the candles' lows and one of their highs. The high and low of the day's "
             "first candle are marked. When a candle closes above both lines and above the first candle's high, the ATM call is bought; below both lines and "
             "below the first candle's low, the ATM put. The stop is behind the candle that broke out, the target is twice that stop.",
       filled="The video names no option: the ATM option of this week is bought. NIFTY has no volume, so both VWAP lines are plain averages of the day's candles. "
              "A break is a 5-minute close beyond the level. The stop is only pointed at on the chart (\"this point\"). In the same video's EMA trades it is the other "
              "end of the signal candle, so here it lies just behind the breakout candle and the level it broke, 10 to 40 NIFTY points away. Of the targets offered "
              "(2 or 3 times the stop, or the last swing high) the first is used. The anchor is each day's own start, as the trader sets it for each day traded; the remark on "
              "the last 10 to 15 days is read as the days to compare the indicators over. Trades until 14:45, two a day, out at 15:15.")
def _(D, Q):
    B = D.bars(5); g, r = _mean_so_far(B.l), _mean_so_far(B.h); out = []
    if not np.isfinite(B.c[0]): return out
    top, bot = np.fmax(r, B.h[0]), np.fmin(g, B.l[0])                         # the last of the three levels on each side
    with np.errstate(invalid="ignore"): up, dn = B.c > top, B.c < bot
    for s, j, m in scan(D, 5, up, dn, "09:20", "14:45"):
        out.append(I(D, s, m, P.stop_by(D, s, m, min(top[j], B.l[j]) if s > 0 else max(bot[j], B.h[j])), rr=Q["rr_t"], tag="above both VWAPs and the first high" if s > 0 else "below both VWAPs and the first low"))
    return out


@strat("R2-179-1", "9/20 EMA cross with pin bar or engulfing, 15m trend, 1m entry", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.0, near=3, sup=10.0),
       notes="NIFTY's 15-minute chart gives the side: the 9 EMA above the 20 EMA, both rising, with higher highs and higher lows allows only calls; the mirror only puts. "
             "On the 1-minute chart the 9 EMA then crosses the 20 EMA the same way and a pin bar or an engulfing candle forms beside the cross, while a swing low or a "
             "support holds or the last high has just been broken. The ATM option is bought when the next candle trades beyond that candle's high (puts: low). "
             "Stop behind the farthest point of the whole set-up, target 1:2.",
       filled="The video names no option: the ATM option of this week is bought. It states three targets: at least 1:3 for the plain cross, 1:5 only as a promise "
              "before the last part, and at least 1:2 (10 points of stop, 20 of target) for this 15-minute and 1-minute version: 1:2 is used. The longer target "
              "\"if momentum is strong\" is left out, as strong is not explained. \"Beside the cross\" is at most three candles before or after it. A support is one of "
              "the usual levels (yesterday's high, low and close, 15-minute turning points, round hundreds) within 10 points. The stop is 10 to 40 NIFTY points. "
              "Trades until 14:45, three a day, out at 15:15.")
def _(D, Q):
    H, B = P.hist(D, 1, 1), P.hist(D, 15, 6); f, g, F, G = H.ind("ema", 9), H.ind("ema", 20), B.ind("ema", 9), B.ind("ema", 20); n, end, out = len(H.c), T("14:45"), []
    def trend(m):
        k = P.at(B, m); s = 1 if F[k] > G[k] else -1
        return s if s * (F[k] - F[k - 1]) > 0 and s * (G[k] - G[k - 1]) > 0 and P.structure(B, k) == s else 0
    for x in H.today("09:20", "14:45"):
        s = P.cross(f, g, x); best = None
        if not s: continue
        hi, lo = (H.h, H.l) if s > 0 else (H.l, H.h)
        for p in range(max(x - Q["near"], 1), min(x + Q["near"], n - 2) + 1):
            e = P.engulf(H, p) == s
            if not (e or P.pin(H, p) == s): continue
            k = max(p, x); trig = float(hi[p]); q = x if p < x and s * (H.c[x] - trig) > 0 else k + 1    # the cross itself closed beyond the candle, or the next candle passes it
            if s * (f[k] - g[k]) <= 0 or not s * (hi[q] - trig) > 0 or (best is not None and q >= best[0]): continue
            m = int(H.m[q]); a = min(p - e, x); base = s * float(np.nanmin(s * lo[a:q + 1]))
            if m > end or trend(m) != s: continue
            why = "swing held" if s * (base - _turn(lo, k, s)) >= 0 else "level just broken" if s * (H.c[k] - _turn(hi, k, -s)) > 0 else \
                  "at a level" if any(abs(base - v) <= Q["sup"] for v in P.sr(D, m)) else None
            if why: best = (q, m, base, trig, ("engulfing" if e else "pin bar") + ", " + why)
        if best is None: continue
        q, m, base, trig, why = best; ref = trig if q > x else float(D.Cf[m]); it = I(D, s, m, _stop(D, s, m, base, ref), rr=Q["rr_t"], ref=ref, tag=why)
        if s * (it["itgt"] - D.Cf[m]) > 2 and not any(o["m"] == m for o in out): out.append(it)
    return sorted(out, key=lambda it: it["m"])


@strat("R2-180", "Buy at close below the lower daily Bollinger Band, sell next day", "buy",
       P=dict(side="call", expiry="next_exp", maxn=1, n=20, sd=2.0),
       notes="Daily NIFTY with Bollinger Bands (20, 2). When the whole candle of the day, body and wicks, lies below the lower band, a small recovery is expected: the "
             "ATM call is bought at the close and sold at the close of the next session. The day of the sale is never a new entry, so a crash is not bought day after "
             "day. It is a very rare trade: the trader counted 19 in 21 years on the Sensex, about one a year, so this account rests for months.",
       filled="The video names no option: the ATM call is bought, next week's when today is the expiry day. It first says \"any part, wick or body\" below the band, but from "
              "then on that the whole candle must be below it; its three examples and its 19 trades in 21 years fit only the whole candle, so that is the rule. "
              "The close is taken at 15:15, on both days, because NIFTY's own minutes end there on many days. No stop is given and none is used: the premium is the "
              "limit. Bank Nifty, Sensex and shares, and other chart times, are only offered as ideas and are left out.")
def _(D, Q):
    m = T("15:14")
    if D.upto < m or D.ix < 2 * Q["n"]: return []
    d = D.daily_series(60); c = np.append(d[:, 3], D.Cf[m]); h = np.append(d[:, 1], np.nanmax(D.H[:m + 1])); on = False
    with np.errstate(invalid="ignore"): under = h < E.bollinger(c, Q["n"], Q["sd"])[0]
    for x in under: on = bool(x) and not on                                   # the day after an entry is its exit day: no entry
    return [I(D, 1, m, carry=1, x_next="15:15", tag="whole day below the band")] if on else []


def _channel(D):
    """15-minute candles, the lower and upper line of the 20-period band of 0.7 standard deviations, and the ATR"""
    H = P.hist(D, 15, 6); lo, _mid, up = H.ind("bb", 20, .7); return H, lo, up, H.ind("atr", 14)


def _r204(D, Q, pos, m):
    """the stop stands one ATR behind the far line of the channel as the last finished candle left it, and only moves the trade's way"""
    H, lo, up, a = _channel(D); i = P.at(H, m - 1); s = pos.s; v = float(lo[i] - a[i] if s > 0 else up[i] + a[i]); old = pos.x.get("stop")
    if v == v and (old is None or s * (v - old) > 0): pos.x["stop"] = old = v
    return "NIFTY trailing stop" if old is not None and s * ((D.L[m] if s > 0 else D.H[m]) - old) <= 0 else None


@strat("R2-204", "Pullback into a 0.7 SD Bollinger channel in an uptrend", "buy",
       P=dict(expiry="next", maxn=2, t0="09:20", t1="14:45", tol=.0008, tops=3), manage=_r204,
       notes="15-minute NIFTY with a Bollinger channel of 20 candles and 0.7 standard deviations. Price first leaves the channel upwards and makes a new high above the "
             "earlier tops. The first candle that then closes back inside the channel buys the ATM call. There is no target: the stop stands one average candle (ATR) "
             "under the lower line and follows it upwards, and the trade is held for days until it is hit. A pullback after a double top is not bought; the "
             "mirror in a falling market buys the put.",
       filled="Taught on monthly charts of shares; the trader says the same rule works on every chart and names 5 and 15 minutes: 15 minutes is used. No option is named: "
              "next week's ATM option is bought because the trade is held for days, at the latest to its expiry instead of being rolled over. The trend is judged by eye: here the move out of the channel "
              "must pass the last three turning points by more than 0.08%, else it counts as a double top. The first version of the exit, a close below the channel, is "
              "replaced by the trader's own later one, a resting order at the line less one ATR. ATR length: 14. Booking at a target is mentioned once, without a number, and left out. The put side is only mentioned; it is the mirror. The three buying points (upper, middle and "
              "lower line) become one, the first close inside. Averaging is left out.")
def _(D, Q):
    H, lo, up, a = _channel(D); out = []
    for i in H.today("09:20", "14:45"):
        if not lo[i] <= H.c[i] <= up[i]: continue
        s = 1 if H.c[i - 1] > up[i - 1] else -1 if H.c[i - 1] < lo[i - 1] else 0
        if not s: continue
        near, far, x = (up, lo, H.h) if s > 0 else (lo, up, H.l); j = i - 1
        while j > 0 and s * (H.c[j - 1] - near[j - 1]) > 0: j -= 1              # the candle that left the channel
        old = [s * p for _, p in P.last_swings(H, j, s, Q["tops"], 3)]; top = float(np.max(s * x[j:i + 1]))
        if not old or top - max(old) <= Q["tol"] * abs(top): continue
        out.append(I(D, s, int(H.m[i]), float(far[i] - s * a[i]), carry="expiry", tag="closed back inside the channel"))
    return out


@strat("R2-208-1", "8 and 30 EMA crossover, retest of the 30 EMA", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=3.0, tol=.0004, near=3),
       notes="5-minute NIFTY with the 8 and the 30 EMA. The 8 above the 30 allows only calls or nothing, below it only puts or nothing. The cross itself is only an alert: price "
             "must first stand clear of the 30 EMA and then come back to it. When a full-bodied candle or a strong rejection candle (long wick, like a hammer) in the "
             "trend's direction closes there, the ATM option is bought. Stop just behind that candle, or behind the few candles that stood at the line, target 1:3.",
       filled="The video names no option: the ATM option of this week is bought, at the close of the signal candle. \"Dominance candle\" is a candle with a body of at least 60% of its "
              "range, a strong rejection candle has a wick of twice its body that itself reaches the line; both are at least as large as the average candle. A touch is within "
              "0.04% of the 30 EMA, and the signal must come within four candles of it, as the trader speaks of two to four. The stop must be \"very small\": 10 to 40 NIFTY points. The target \"1:3 and above\" is 1:3. That "
              "sideways markets hit stops is a remark without a rule and is not coded. Trades until 14:45, two a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); f, g = H.ind("ema", 8), H.ind("ema", 30); out = []
    for i in H.today("09:20", "14:45"):
        s = 1 if f[i] > g[i] else -1
        x = H.l if s > 0 else H.h; at = lambda q: s * (x[q] - g[q]) <= Q["tol"] * g[q]; full = P.strong(H, i) == s
        if not s * (H.c[i] - g[i]) > 0 or not (full or (P.pin(H, i) == s and at(i) and P.rng(H, i) >= H.atr(i - 1))): continue
        t = next((q for q in range(i - Q["near"], i + 1) if at(q)), None)       # the candle that came back to the line
        if t is None or at(t - 1) or not s * (f[t - 1] - g[t - 1]) > 0: continue  # the one before stood clear of it, on the trend's side
        m = int(H.m[i]); far = s * float(np.min(s * x[t:i + 1]))
        out.append(I(D, s, m, P.stop_by(D, s, m, far), rr=Q["rr_t"], tag="retest of the 30 EMA, " + ("full candle" if full else "rejection candle")))
    return out


@strat("R2-208-2", "8 and 30 EMA trend, dominance candle continuation break", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, wide=1.0),
       notes="5-minute NIFTY with the 8 and the 30 EMA. The 8 above the 30 allows only calls, below it only puts. Once the two lines have moved apart and a gap has opened between "
             "them, a full-bodied candle in the trend's direction is marked; rejection candles do not count here. The ATM option is bought when NIFTY passes that "
             "candle's high (puts: its low). Stop just behind that candle, target 1:2.",
       filled="The video names no option: the ATM option of this week is bought. How wide the gap must be is not said: here at least one average candle (ATR 14), still so when the "
              "candle is passed. \"Dominance candle\" is a candle with a body of at least 60% of its range that is at least as large as the average one; it counts until its other "
              "end is broken. Of the targets 1:1 and 1:2 the trader calls 1:2 better, so 1:2 is used. That sideways markets hit stops is a remark without a rule and is "
              "not coded. Trades until 14:45, two a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); f, g = H.ind("ema", 8), H.ind("ema", 30); end, best = T("14:45"), {}
    def side(i):
        s = 1 if f[i] > g[i] else -1; return s if s * (f[i] - g[i]) >= Q["wide"] * H.atr(i) else 0
    for i in H.today("09:20", "14:45"):
        s = side(i)
        if not s or P.strong(H, i) != s: continue
        trig, far, X, Y = (H.h[i], H.l[i], D.H, D.L) if s > 0 else (H.l[i], H.h[i], D.L, D.H); a = int(H.m[i]) + 1
        with np.errstate(invalid="ignore"): go, no = np.flatnonzero(s * (X[a:end + 1] - trig) > 0), np.flatnonzero(s * (Y[a:end + 1] - far) < 0)
        if not len(go) or (len(no) and no[0] <= go[0]): continue
        m = a + int(go[0])
        if side(P.at(H, m - 1)) == s: best[m] = I(D, s, m, _stop(D, s, m, float(far), float(trig), most=150), rr=Q["rr_t"], ref=float(trig), tag="full candle passed")
    return [best[m] for m in sorted(best) if best[m]["s"] * (best[m]["itgt"] - D.Cf[m]) > 2]


def _bias(H, k=2):
    """market structure at each candle: +1 once the last two swing highs and lows both rise, -1 once both fall. It holds through pullbacks until a candle closes beyond the
    last swing low (high); after that a new swing point is needed"""
    if "bias" not in H._c:
        out, b, dead = np.zeros(len(H.c), int), 0, None
        for i in range(len(H.c)):
            if np.isfinite(H.c[i]):
                z = P.structure(H, i, k)
                if z and P.last_swings(H, i, -z, 1, k)[0][0] != dead: b = z
                if b:
                    q, lv = P.last_swings(H, i, -b, 1, k)[0]
                    if b * (H.c[i] - lv) < 0: b, dead = 0, q
            out[i] = b
        H._c["bias"] = out
    return H._c["bias"]


def _swept(H, lows=3, move=6, look=50, k=2):
    """entry zones on H, newest first: [(side, index of the gap's third candle, the sweep's farthest price, the gap's near edge)]. A candle takes one of the last `lows`
    swing lows with its wick and closes back above it; within `move` candles the rise leaves a fair value gap, and the sweep's low has held"""
    out = []; n = len(H.c)
    for a in range(max(H.off - look, k + 3), n):
        if not np.isfinite(H.c[a]): break
        for s, x, y in ((1, H.l, H.h), (-1, H.h, H.l)):
            if not any(P.sweep(H, a, s, level=lv) is not None for _, lv in P.last_swings(H, a - 1, -s, lows, k)): continue
            for q in range(a + 1, min(a + move, n - 1) + 1):
                if not s * (x[q] - x[a]) >= 0: break
                if s * (x[q] - y[q - 2]) > 0: out.append((s, q, float(x[a]), float(x[q]))); break
    return sorted(out, key=lambda z: -z[1])


@strat("R2-217", "Liquidity sweep, fair value gap retest, 1-minute CHoCH entry", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, back=15, look=50),
       notes="The 15-minute structure gives the side: rising swing highs and lows allow only calls, falling ones only puts, until the last swing low (high) is broken by a close. Then "
             "an old low must be swept: a wick below it and a close back above, and the strong rise that follows leaves a fair value gap. When price comes back into that gap or down "
             "to the sweep, the 1-minute chart decides: after lower lows a strong green candle closes above the last 1-minute high (change of character) and the ATM call is bought. "
             "Out at the next 15-minute swing high and not before, unless the stop is hit; everything mirrored buys the put. The four steps come together about once a week.",
       filled="The video names no option: the ATM option of this week is bought. No stop is given anywhere: it is put just beyond the turning point the price made in the zone, 10 to 40 "
              "NIFTY points away. The structure may be read on 5, 15 or 60 minutes: 15 is used, as in the main example. Swing points were picked by eye: a turning point has "
              "two lower (higher) candles on each side, and \"old lows\" are the last three of them. The gap must come within six candles of the sweep, counts for two sessions and is dropped "
              "when the sweep's low is broken. The next swing high must be at least as far as the stop; if there is none, the target is twice the risk. Trades until 14:45, "
              "two a day, out at 15:15.")
def _(D, Q):
    H, A = P.hist(D, 1, 1), P.hist(D, 15, 6); b, out, last = _bias(A), [], {1: -1, -1: -1}; Z = {s: [z[1:] for z in _swept(A, look=Q["look"]) if z[0] == s] for s in (1, -1)}
    def visited(s, m, k, m0):
        """price came back into one of the zones since minute m0, and the sweep behind it has held"""
        X, old = (D.L, A.l) if s > 0 else (D.H, A.h); far = lambda x: s * float(np.nanmin(s * x))      # the farthest price against the trade
        for q, base, edge in Z[s]:
            a = int(A.m[q]) + 1                                               # the first minute after the gap was complete (0: it is from an earlier day)
            if q > k or k - q > Q["look"] or a > m or s * (far(X[max(m0, a):m + 1]) - edge) > 0: continue
            if s * (far(X[a:m + 1]) - base) >= 0 and (q + 1 >= A.off or s * (far(old[q + 1:A.off]) - base) >= 0): return True
        return False
    for i in H.today("09:20", "14:45"):
        s, m = P.color(H, i), int(H.m[i])
        if not s or not Z[s] or P.strong(H, i) != s: continue
        k, m0 = P.at(A, m), max(m - Q["back"] + 1, last[s] + 1, 0)               # one change of character for each visit
        if b[k] != s or not visited(s, m, k, m0) or P.bos(H, i, s) is None: continue
        z = P.last_swings(H, i - 1, -s, 2)
        if len(z) < 2 or not s * (z[0][1] - z[1][1]) < 0: continue               # until now it made lower lows
        x = (D.L if s > 0 else D.H)[m0:m + 1]; last[s] = m; st = P.stop_by(D, s, m, s * float(np.nanmin(s * x))); c = float(D.Cf[m]); r = abs(c - st)
        up = [s * p for _, p in P.last_swings(A, k, s, 12) if s * (p - c) >= r]; how = {"tgt": s * min(up)} if up else {"rr": Q["rr_t"]}
        out.append(I(D, s, m, st, tag="sweep, gap, change of character", **how))
    return out
