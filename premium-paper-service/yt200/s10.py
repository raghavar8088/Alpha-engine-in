"""Coder 10: R2-077-2 R2-112 R2-137 R2-143-1 R2-148 R2-172 R2-173 (resistance with the put-call ratio, order blocks, averages, MACD, yesterday's high as a
zone; all read on NIFTY's own chart, all option buying)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, touch_after


# ---------------------------------------------------------------------------------------------------- R2-077-2
def _pcr_line(D):
    """open puts per open call at the end of every minute [375]: this week's options, 10 strikes each side of the opening price; a strike counts when the
    open interest of its call and its put was known by 9:30 (use it after that)"""
    if "pcr line" not in D._oc:
        K0 = D.atm(0) if np.isfinite(D.Cf[0]) else D.atm(0, D.PC); v = []
        for K in range(K0 - 500, K0 + 501, 50):
            c, p = D.opt(1, K, 0), D.opt(-1, K, 0)
            if c is not None and p is not None: v += [c["oi"], p["oi"]]
        v = np.array(v, float).reshape(-1, 375); j = np.maximum.accumulate(np.where(np.isfinite(v), np.arange(375), 0), axis=1); v = np.take_along_axis(v, j, 1).reshape(-1, 2, 375)
        t = v[np.isfinite(v[:, :, 14]).all(1)].sum(0)
        with np.errstate(invalid="ignore", divide="ignore"): D._oc["pcr line"] = np.where(t[0] > 0, t[1] / t[0], np.nan)
    return D._oc["pcr line"]


def _levels(D, m):
    """P.sr(D, m), kept: it changes only with a finished 15-minute candle or with the round hundred NIFTY is nearest to"""
    k = ("levels", (m + 1) // 15, round(D.Cf[m] / 100))
    if k not in D._oc: D._oc[k] = P.sr(D, m)
    return D._oc[k]


@strat("R2-077-2", "NIFTY at resistance while the put-call ratio falls (mirror at support)", "buy",
       P=dict(maxn=2, t0="09:45", t1="14:45", near=30.0, over=10.0, tp=75.0, back=15),
       notes="5-minute NIFTY next to the put-call ratio of the nearest expiry. When NIFTY has come up to within 30 points of a resistance and the ratio is "
             "falling, buyers have no strength to break the level: the ATM put is bought, without waiting for a turn in the price. Stop 10 points beyond the "
             "level, target 75 points. The mirror: NIFTY down at a support while the ratio rises buys the ATM call.",
       filled="The video names no option and no buy side for this setup: the ATM option of this week is bought, and the support side is our mirror. The numbers "
              "are the example's: short at 19,570 under 19,600, stop 19,610; the captions' '7280' points are read as '70 80' (they also write '40 50' as '4250'), "
              "so 75. Resistance: yesterday's high, low and close, recent 15-minute turning points, today's first range, round hundreds. Falling: lower than 15 "
              "minutes ago, and that lower than 30 minutes ago. The ratio covers 10 strikes each side of the opening price. Hours and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); r = _pcr_line(D); b = Q["back"]; out = []
    for i in H.today("09:45", "14:45"):
        m = int(H.m[i]); now, mid, old = r[m], r[m - b], r[m - 2 * b]; s = 1 if now > mid > old else -1 if now < mid < old else 0
        if not s: continue
        c = float(H.c[i]); w = slice(max(i - 11, 0), i + 1); worst = np.nanmin(H.c[w]) if s > 0 else np.nanmax(H.c[w])
        if s * (c - worst) >= Q["near"]: continue                             # any level this near was closed through within the last hour
        up, dn = P.around(_levels(D, m), c); lv = dn if s > 0 else up
        if not s * (c - lv) <= Q["near"]: continue
        came = np.nanmax(H.h[w]) > lv + Q["near"] and np.nanmin(H.c[w]) > lv if s > 0 else np.nanmin(H.l[w]) < lv - Q["near"] and np.nanmax(H.c[w]) < lv
        if came: out.append(I(D, s, m, lv - s * Q["over"], pts=Q["tp"], tag=f"support {lv:.0f}, ratio rising" if s > 0 else f"resistance {lv:.0f}, ratio falling"))
    return out


# ---------------------------------------------------------------------------------------------------- R2-112
def _clock(H):
    """the minute at whose end each candle is known, counted from today's 09:15 (375 a session, negative for earlier ones)"""
    if "clock" not in H._c:
        D = H.D; B = D.IX.bars_all(H.tf); i0 = D.ix - (int(H.day[0]) if H.off else 0)
        H._c["clock"] = np.concatenate([375 * (i - D.ix) + B["e"][np.isfinite(B["c"][i])] for i in range(i0, D.ix)] + [H.m[H.off:]]).astype(int)
    return H._c["clock"]


def _blocks(H, s):
    """order blocks as taught: the whole candle before a fair value gap, with the wick of the candle that left it -> [(low, high, index of the candle that
    completes the gap)]"""
    h, l = H.h, H.l
    with np.errstate(invalid="ignore"): q = np.flatnonzero(l[2:] > h[:-2] if s > 0 else h[2:] < l[:-2]) + 2
    return [(float(min(l[x - 2], l[x - 1])), float(h[x - 2]), int(x)) if s > 0 else (float(l[x - 2]), float(max(h[x - 2], h[x - 1])), int(x)) for x in q]


def _sides(H):
    """after each candle: the side of the last break of structure (a close beyond the last confirmed swing high or low), 0 before the first"""
    out, d = np.zeros(len(H.c), int), 0
    for i in range(1, len(H.c)):
        if np.isfinite(H.c[i]): d = next((s for s in (1, -1) if P.bos(H, i, s) is not None), d)
        out[i] = d
    return out


@strat("R2-112", "1-hour order block, 5-minute change of character, entry at the new block", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45"),
       notes="The 1-hour chart gives the direction (the side of its last break of structure) and the order blocks: the whole candle before a fair value gap. "
             "Once NIFTY comes back into such a block for the first time, the 5-minute chart must change character, that is close above its last swing high for "
             "calls. Then the ATM call is bought when NIFTY returns to a 5-minute order block made since. Stop under that block; half leaves at 1:2 and the stop "
             "goes to cost, half runs to the 1-hour high from which the pullback began. The mirror in a downtrend buys the put. Later blocks are bought too, "
             "three trades a day at most.",
       filled="The video names no option: the ATM option of this week is bought. Its short recap says that a change of character for buys is a break below a "
              "swing low; that contradicts the rule and the worked example (a break above the swing high), so the example is followed. A swing point has two "
              "lower (higher) candles on each side. The charts are the example's, 1 hour and 5 minutes. 'A little wider' for a very small block and 'a smaller "
              "zone' for a very large one: the stop is 10 to 40 NIFTY points away. A block is dropped when a 5-minute candle closes beyond the 1-hour block, and "
              "a trade when the 1-hour high is nearer than 1:2. Three trades open at once is the video's limit; here it is three a day. The limit of 2% risk is "
              "left out: every half is one lot. Hours 9:20 to 14:45, out at 15:15.")
def _(D, Q):
    A, H = P.hist(D, 60, 20), P.hist(D, 5); ta, t5 = _clock(A), _clock(H); sd = _sides(A); a, b = T("09:20"), T("14:45"); got = {}
    side = lambda t: int(sd[max(int(np.searchsorted(ta, t, side="right")) - 1, 0)]); end = 374 if D.cut is None else D.cut
    last = int(np.searchsorted(t5, end, side="right"))                       # 5-minute candles finished so far
    for s in (1, -1):
        small = _blocks(H, s); x5, xa = (H.l, A.l) if s > 0 else (-H.h, -A.h)
        for lo, hi, q in reversed(_blocks(A, s)):
            edge, far = (hi, lo) if s > 0 else (-lo, -hi)                     # in the direction of s: the border it is entered through, the one behind
            k0 = int(np.searchsorted(t5, ta[q], side="right"))               # the first 5-minute candle after the block is known
            with np.errstate(invalid="ignore"):
                if k0 == 0 and (xa[q + 1:][ta[q + 1:] <= t5[0]] <= edge).any(): continue     # used up before these days
                f = np.flatnonzero(x5[k0:last] <= edge)
                if not len(f) or side(t5[k0 + f[0]]) != s: continue
                tap = k0 + int(f[0]); g = np.flatnonzero(s * H.c[tap:last] < far); dead = tap + int(g[0]) if len(g) else 10 ** 9
            ch = next((i for i in range(tap, min(last, dead)) if P.bos(H, i, s) is not None), None)
            if ch is None: continue
            z = np.searchsorted(ta, t5[tap], side="right"); top = float(np.nanmax(A.h[q:max(z, q + 1)]) if s > 0 else np.nanmin(A.l[q:max(z, q + 1)]))   # the 1-hour extreme it came back from
            for lo5, hi5, q5 in small:
                if q5 <= tap or (s, q5) in got: continue
                use = max(q5, ch); e5 = hi5 if s > 0 else -lo5
                if use >= min(last, dead): continue
                w = slice(q5 + 1, max(use + 1, H.off))                        # touched before the order could be placed, or yesterday
                with np.errstate(invalid="ignore"):
                    if (x5[w] <= e5).any() or (s * (H.h if s > 0 else H.l)[ch + 1:max(use + 1, H.off)] >= s * top).any(): continue
                    m0 = max(int(t5[use]) + 1, 0); m1 = min(end, b, int(t5[dead]) if dead < 10 ** 9 else 10 ** 6)
                    f = np.flatnonzero((D.L if s > 0 else -D.H)[m0:m1 + 1] <= e5) if m1 >= m0 else ()
                    if not len(f): continue
                    m = m0 + int(f[0])
                    if m < a or (s * (D.H if s > 0 else D.L)[m0:m] >= s * top).any() or side(m) != s: continue
                ref, back = (hi5, lo5) if s > 0 else (lo5, hi5)
                if not s * (D.Cf[m] - back) > 0: continue                     # fell right through the block
                st = P.stop_by(D, s, m, back); r = abs(ref - st)
                if s * (top - ref) < 2 * r: continue
                got[s, q5] = I(D, s, m, st, rr=2, ref=ref, itgt2=top, ibe=2.0, overlap=True, tag="5-minute block after a 1-hour block")
    return sorted(got.values(), key=lambda x: x["m"])


# ---------------------------------------------------------------------------------------------------- R2-137
def _ama(H, n, fast, slow):
    """the adaptive moving average (Kaufman) over the candles of H: quick in a straight move, slow in a sideways one"""
    out = np.full(len(H.c), np.nan); ok = np.isfinite(H.c); v = H.c[ok]
    if len(v) <= n: return out
    w = np.concatenate([[0.0], np.cumsum(abs(np.diff(v)))]); a, b = 2 / (fast + 1), 2 / (slow + 1); path = w[n:] - w[:-n]
    with np.errstate(invalid="ignore", divide="ignore"): k = (np.where(path > 0, abs(v[n:] - v[:-n]) / path, 0.0) * (a - b) + b) ** 2
    y = np.full(len(v), np.nan); x = float(v[n - 1])
    for i, (z, q) in enumerate(zip(v[n:].tolist(), k.tolist()), n): x += q * (z - x); y[i] = x
    out[ok] = y; return out


@strat("R2-137", "3-minute 200 EMA and adaptive average same colour, first candle broken", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", tp=45.0, big=73.0),
       notes="3-minute NIFTY with a 200 EMA and an adaptive moving average (50, 2, 30). When both lines are green (rising) and a candle closes above the day's "
             "first candle, the ATM call is bought; when both are red (falling) and a candle closes below it, the ATM put. While the price stays inside the "
             "first candle nothing is done. Stop at the far end of the entry candle, or half of it away when that candle is very large; target 45 points. One "
             "trade a day.",
       filled="The instrument is never named. The colours of both lines on the nine days shown in February 2025 and candles of 160 to 180 points fit Bank Nifty "
              "and not NIFTY, so the points are divided by 2.2: the target of 100 becomes 45, a very large candle of 160 becomes 73. The entry candle is left "
              "open: the first 3-minute close beyond the first candle, once both colours agree. Green and red are read as rising and falling. No option is named: "
              "the ATM option of this week is bought. Hours 9:20 to 14:45 and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 3, 10); e, a = H.ind("ema", 200), _ama(H, 50, 2, 30); f = H.off
    if not np.isfinite(H.c[f]): return []
    for i in H.today("09:20", "14:45"):
        s = 1 if e[i] > e[i - 1] and a[i] > a[i - 1] else -1 if e[i] < e[i - 1] and a[i] < a[i - 1] else 0
        if not s or not s * (H.c[i] - (H.h[f] if s > 0 else H.l[f])) > 0: continue
        m = int(H.m[i]); w = P.rng(H, i)
        st = float(H.c[i] - s * w / 2) if w >= Q["big"] else P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i], least=5, most=300)
        return [I(D, s, m, st, pts=Q["tp"], tag="both lines green, first candle broken" if s > 0 else "both lines red, first candle broken")]
    return []


# ---------------------------------------------------------------------------------------------------- R2-143-1
def _swing(H, i, s, k=2):
    """the last confirmed turning point behind a trade of side s at candle i (a swing low under the price, a swing high above it), else the extreme of ten candles"""
    p = next((p for _, p in P.last_swings(H, i, -s, 4, k) if s * (H.c[i] - p) > 0), None)
    return float(p) if p is not None else float(np.nanmin(H.l[max(i - 9, 0):i + 1]) if s > 0 else np.nanmax(H.h[max(i - 9, 0):i + 1]))


@strat("R2-143-1", "MACD crossover on the right side of the 100 SMA, target 1:2", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="5-minute NIFTY with MACD (12, 26, 9) and a 100-period simple moving average. When the MACD line crosses above its signal line while the price is "
             "above the average, the ATM call is bought at the candle's close; when it crosses below while the price is under the average, the ATM put. Crosses "
             "on the wrong side of the average are left alone. Stop just beyond the last swing low (high for puts), target 1:2.",
       filled="No option, chart time or stop level is named: the ATM option of this week, 5-minute candles, and for the 'safe zone' of the stop the last swing "
              "point, kept 10 to 40 NIFTY points away. The captions garble the target of the buy side; it sounds like 'one is to two', and the sell side is said "
              "to work the same way with 1:2, so 1:2 is used for both. Of the MACD settings only the 12 is heard: the usual 12, 26, 9. Against the false signals "
              "of a sideways market the video offers no rule but this average. Hours 9:20 to 14:45, out at 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); a, g, _x = H.ind("macd", 12, 26, 9); avg = H.ind("sma", 100); out = []
    for i in H.today("09:20", "14:45"):
        s = P.cross(a, g, i)
        if s and s * (H.c[i] - avg[i]) > 0: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, _swing(H, i, s)), rr=Q["rr_t"], tag="MACD cross above the 100 SMA" if s > 0 else "MACD cross under the 100 SMA"))
    return out


# ---------------------------------------------------------------------------------------------------- R2-148
@strat("R2-148", "9/21 EMA crossover, candle holds the 9 EMA, target 0.5%, stop 0.3%", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", tp=.005, sl=.003),
       notes="5-minute NIFTY with a 9 and a 21 EMA. After the 9 crosses above the 21 at least one candle must form above the 9 EMA; the ATM call is bought when "
             "a candle comes down to the 9 EMA, finds support there and closes green above it. The mirror after a cross below buys the put at a candle that "
             "meets resistance at the 9 EMA. Stop 0.30% of NIFTY beyond the 9 EMA, target 0.50% from the entry. One entry for each cross.",
       filled="The video names no option: the ATM option of this week is bought. It is taught on a share; the percentages are kept as spoken and measured on "
              "NIFTY. Of the target of 0.50 to 0.75% the 0.50% preferred for beginners is used. 'Taking support' is read as a candle that comes within 0.04% of "
              "the 9 EMA and closes back in the trade's direction; the candle that forms beyond the 9 EMA may be the same one, as in the short example. Hours "
              "9:20 to 14:45, out at 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); e9, e21 = H.ind("ema", 9), H.ind("ema", 21); out = []; s = 0; formed = False
    for i in H.today("09:15", "14:45"):
        x = P.cross(e9, e21, i)
        if x: s, formed = x, False; continue
        if not s: continue
        formed = formed or s * ((min if s > 0 else max)(H.o[i], H.c[i]) - e9[i]) > 0
        if formed and P.pullback(H, i, e9, s):
            m = int(H.m[i]); out.append(I(D, s, m, float(e9[i] * (1 - s * Q["sl"])), pts=Q["tp"] * float(D.Cf[m]), tag="support at the 9 EMA" if s > 0 else "resistance at the 9 EMA")); s = 0
    return out


# ---------------------------------------------------------------------------------------------------- R2-172
NEAR = .0025                                             # yesterday's high and today's are "not much different": within 0.25%


def _zone(D, s):
    """the zone at yesterday's high (s -1, to sell from) or yesterday's low (s 1, to buy from) -> (yesterday's level, the zone's border on the trade's side, the
    other border); today's open is its second border when it lies near the level"""
    lv = D.PL if s > 0 else D.PH; op = D.open if abs(D.open - lv) <= NEAR * lv else lv; a, b = min(lv, op), max(lv, op); return (lv, b, a) if s > 0 else (lv, a, b)


def _steps(D, Q, pos, m):
    """trades from the zone: after the first target the stop goes to the entry price, after the second to 10 points of profit"""
    if not pos.tag.startswith("zone"): return None
    s, x = pos.s, pos.x; best, worst = (D.H[m], D.L[m]) if s > 0 else (D.L[m], D.H[m]); lv = x.get("stop")
    if lv is not None and s * (worst - lv) <= 0: return "stop at the entry price" if x["n"] == 1 else "trailing stop"
    edge = _zone(D, s)[1]
    for n, goal, back in ((1, Q["g1"], 0.0), (2, Q["g2"], Q["lock"])):
        if x.get("n", 0) < n and s * (best - edge) >= goal: x["n"], x["stop"] = n, float(pos.ref + s * back)
    return None


@strat("R2-172", "Yesterday's high as a supply zone: sell weakness, buy a strong break", "buy",
       P=dict(maxn=3, t0="09:16", t1="14:45", g1=30.0, g2=50.0, g3=80.0, lock=10.0, tol=10.0, away=20.0), manage=_steps,
       notes="Yesterday's high and today's open, or today's high, lying close together form a supply zone. With the market's mood down the ATM put is bought "
             "when NIFTY opens just above yesterday's high and falls back through it, and again each time it comes back to the zone and a 5-minute candle shows "
             "weakness (red, or a long upper wick). Stop just above the day's high; targets 30, 50 and 80 points under the zone: after the first the stop goes "
             "to the entry price, after the second to 10 points of profit, at the third all is sold. Against the zone the call is bought only on strength: a "
             "strong green candle above the zone and the day's high, or 15 minutes held above it. Yesterday's low with today's open or low is the mirror.",
       filled="The captions are garbled; the levels were read from what is said to be drawn: 17,230 yesterday's high, 17,250 today's open, 17,280 the day's high. "
              "The video names no option: the ATM option of this week is bought. The targets 17,200, 17,180 and 17,150 are kept as distances from 17,230. Close "
              "together: within 0.25%. Mood ('sell on rise'): yesterday's close against the 20-day average of closes. Coming back: from at least 20 points away "
              "to within 10. The fall back through 17,230 is taken at once, as shown, not at a candle's close. On the second trade shown the last stop went to "
              "the first target instead of 10 points. The break trade has no stop or target in the video: just behind the zone, 10 to 40 points, and 1:2. The "
              "mirror at yesterday's low, the end of entries at 14:45 and three trades a day (three were taken) are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; mood = P.day_view(D); hi, lo = np.fmax.accumulate(D.H), np.fmin.accumulate(D.L); a = T("09:20")
    for s, name in ((-1, "high"), (1, "low")):
        lv, edge, outer = _zone(D, s); ext = hi if s < 0 else lo; near = lambda m: abs(ext[m] - lv) <= NEAR * lv
        def sell(m, tag, ref=None):
            c = float(D.Cf[m]); st = float(ext[m] - s * 4)
            if near(m) and s * (edge + s * Q["g1"] - c) > 0: out.append(I(D, s, m, st if s * (c - st) >= 10 else c - s * 10, tgt=edge + s * Q["g3"], ref=ref, tag=tag))
        if mood == s:
            if outer != lv and edge == lv:                                    # opened just beyond yesterday's level: the fall back through it
                m = touch_after(D, lv, s, 0, "14:45")
                if m is not None: sell(m, f"zone: yesterday's {name} broken back", float(lv))
            left = s * (D.open - outer) >= Q["away"]                          # has NIFTY been away from the zone since the last signal there?
            for i in H.today("09:15", "14:45"):
                m = int(H.m[i])
                if left and m >= a and P.rejection(H, i, outer, s, Q["tol"]): sell(m, f"zone: weak candle at yesterday's {name}" if s < 0 else f"zone: strong candle at yesterday's {name}"); left = False
                left = left or s * (H.c[i] - outer) >= Q["away"]
        for i in H.today("09:20", "14:45"):                                   # the other way: only with strength, once a day
            m = int(H.m[i]); e0 = ext[int(H.m[i - 1])] if i > H.off else np.nan
            if not abs(e0 - lv) <= NEAR * lv: continue
            past = lambda k: s * (H.c[k] - outer) < 0
            push = P.strong(H, i) == -s and past(i) and s * (H.c[i] - e0) < 0; held = i - 2 >= H.off and past(i) and past(i - 1) and past(i - 2) and P.color(H, i) == -s
            if push or held: out.append(I(D, -s, m, P.stop_by(D, -s, m, edge), rr=2, tag=f"strong break of yesterday's {name}" if push else f"15 minutes beyond yesterday's {name}")); break
    return sorted(out, key=lambda x: x["m"])


# ---------------------------------------------------------------------------------------------------- R2-173
@strat("R2-173", "9/21 EMA crossover confirmed by Supertrend (7, 3), 15-minute, target 1:2", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, wait=2),
       notes="15-minute NIFTY with a 9 and a 21 EMA and Supertrend (7, 3). When the 9 EMA crosses above the 21, the price is above both lines and Supertrend is "
             "green, the ATM call is bought at the start of the next candle; if Supertrend or the price is not there yet, one or two more candles are waited "
             "for, then the trade is dropped. The mirror buys the put. Stop just beyond the previous swing point, target twice that distance.",
       filled="The video gives 5 minutes for intraday trades and 15 minutes for options: options are bought here, so 15. It names no option for the trade: the "
              "ATM option of this week is bought. Previous swing: the last turning point with two lower (higher) candles on each side; the stop is as far as that "
              "point, at least 10 points. A trailing stop is suggested without a rule and is left out. Hours to 14:45, out at 15:15 and two trades a day are "
              "ours.")
def _(D, Q):
    H = P.hist(D, 15, 10); e9, e21 = H.ind("ema", 9), H.ind("ema", 21); dr = H.ind("st", 7, 3.0)[1]; out = []; b = T("14:45"); n = len(H.c)
    for x in range(max(H.off - Q["wait"], 1), n):
        s = P.cross(e9, e21, x)
        if not s: continue
        for i in range(x, min(x + Q["wait"] + 1, n)):
            c = H.c[i]
            if not np.isfinite(c) or H.m[i] > b or not s * (e9[i] - e21[i]) > 0: break
            if dr[i] == s and s * (c - e9[i]) > 0 and s * (c - e21[i]) > 0:
                if i >= H.off: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, _swing(H, i, s), most=600), rr=Q["rr_t"], tag="9 over 21 EMA, Supertrend green" if s > 0 else "9 under 21 EMA, Supertrend red"))
                break
    return out
