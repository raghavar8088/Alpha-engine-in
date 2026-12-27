"""Coder 80: R1-017 (the end of an ABC correction), R1-026 (order block with a 1-minute entry), R2-029 (break of a level made from two days' lows), R2-036 (9/20 EMA
with structure), R2-076 (1-hour sweep, 5-minute turn), R2-083 (9/21 EMA with hammer lines), R2-102 (strong candle lines), R2-110 (RSI divergence), R2-020 (30-minute swing candles)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, pivots, vwap_bars


def _clock(H):
    """the minute at whose end each candle is known, counted from today's 09:15 (375 a session, negative for the sessions before)"""
    if "clock" not in H._c:
        D = H.D; e = D.IX.bars_all(H.tf); old = [375 * (x - D.ix) + e["e"][np.isfinite(e["c"][x])] for x in range(D.ix - int(H.day[0]), D.ix)] if len(H.day) else []
        H._c["clock"] = np.concatenate(old + [H.m[H.off:]]).astype(int)
    return H._c["clock"]


# ------------------------------------------------------------------------------------------------------ R1-017
def _abc(H, i, s, n, big):
    """the correction inside a rise (s 1; a fall for -1) as it stands at 5-minute candle i -> (index of the top of B, its price, the end of A, the length of A) or None.
    The top is the highest candle of the last n; B is the biggest bounce since; A runs from the top to the low before that bounce."""
    hi, lo = (H.h, H.l) if s > 0 else (-H.l, -H.h); q = max(i - n + 1, 0); t = q + int(np.argmax(hi[q:i + 1])); best = None
    for b, p in P.last_swings(H, i, s, 12):
        if b <= t + 1: break
        a = float(lo[t:b].min())
        if s * p < hi[t] and (best is None or s * p - a > best[0]): best = (s * p - a, b, s * p, a)
    if best is None: return None
    _, b, p, a = best; A = float(hi[t]) - a
    return (b, s * p, s * a, A) if A >= big * H.atr(t) and p - 1.618 * A > lo[max(t - n, 0):t + 1].min() else None


def _wedge(H, j, s, first):
    """candle j closes over the fourth of five small closing-in waves down (s 1; up for -1) that began after candle `first`: the waves' last extreme, or None"""
    a, b = P.last_swings(H, j, -s, 3), P.last_swings(H, j, s, 2)
    if len(a) < 3 or len(b) < 2: return None
    (x5, p5), (x3, p3), (x1, p1) = a; (x4, p4), (x2, p2) = b
    if not first < x1 < x2 < x3 < x4 < x5 or not min(s * (p1 - p3), s * (p3 - p5), s * (p2 - p4), s * (p4 - p1)) > 0: return None      # the fourth wave comes back over the end of the first
    return p5 if s * (p2 - p4) / (x4 - x2) > s * (p1 - p5) / (x5 - x1) and s * (H.c[j] - p4) > 0 and s * (H.c[j - 1] - p4) <= 0 else None


@strat("R1-017", "End of an A-B-C correction, C at 1.618 of A, 1-minute entry", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", n=150, big=2.0, near=5.0, most=2.0),
       notes="The waves are counted on 5-minute NIFTY and the trade is taken on 1 minute. In a rise, NIFTY falls back in three legs: A down, B up, C down. When C is about 1.618 times as long as A, the first "
             "1-minute candle that touches that price and closes green above it buys the ATM call. The call is also bought when C falls in five small waves that close in on each other and a candle "
             "closes above the fourth of them. The stop is the low of the correction. Half is sold where C began, the trader's own target that day; the other half is kept for the rest of the "
             "day's rise, until 15:15 or the stop. The mirror in a fall buys the put.",
       filled="The trader counts the waves by eye. Here the top is the highest 5-minute candle of the last two sessions, B the biggest bounce since that top, and A the fall before it, at least "
              "two average candles long; the whole correction must stay above the low the rise came from. 'About 1.618': the price is touched within 5 points, and C is not longer than twice A. The put side is not spoken of: it is the mirror. "
              "No fixed target is taught: besides the start of C, the 161% and 261% lines of the next wave are named, but not when to use which. A chart pattern on 15 minutes that they also "
              "point at cannot be made out from the captions and is left out. The stop is at least 10 NIFTY points away, and there is no trade when it is farther away than the first "
              "target. ATM option of this week, 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H, M1 = P.hist(D, 5, 5), P.hist(D, 1, 3); c5, c1 = _clock(H), _clock(M1); out = []; used = set(); at = None
    for j in M1.today("09:20", "14:45"):
        m = int(M1.m[j]); i = P.at(H, m)
        if i != at: at = i; W = [(s, _abc(H, i, s, Q["n"], Q["big"])) for s in (1, -1)]
        for s, w in W:
            if w is None: continue
            b, top, a, A = w; x = M1.l if s > 0 else M1.h; f = int(np.searchsorted(c1, c5[b], side="right"))
            if f >= j: continue
            ext = float(x[f:j + 1].min() if s > 0 else x[f:j + 1].max()); c = float(D.Cf[m])
            if s * (a - ext) <= 0 or s * (top - ext) > Q["most"] * A: continue        # C has not passed the end of A yet, or is far longer than 1.618 x A
            tag = "C at 1.618 of A" if P.rejection(M1, j, top - s * 1.618 * A, s, Q["near"]) else "small fourth wave passed" if _wedge(M1, j, s, f) is not None else None
            if tag is None or (b, s, tag) in used: continue
            st = P.stop_by(D, s, m, ext, most=300)
            if s * (top - c) >= abs(c - st): used.add((b, s, tag)); out.append(I(D, s, m, st, tgt=top, itgt2=None, tag=tag))
    return out


# ------------------------------------------------------------------------------------------------------ R1-026
def _plan(D, H, k=2, runs=True):
    """the side of the plan at the end of each candle: the last close beyond a swing point (k candles on each side), or since then (runs) a run on yesterday's low (high) that closed back"""
    out = np.zeros(len(H.c), int); s = 0
    for i in range(3, len(H.c)):
        if np.isfinite(H.c[i]):
            new = next((x for x in (1, -1) if P.bos(H, i, x, k) is not None), 0)
            if not new and runs and i >= H.off: new = next((x for x, lv in ((1, D.PL), (-1, D.PH)) if P.sweep(H, i, x, level=lv) is not None), 0)
            s = new or s
        out[i] = s
    return out


def _taps(H, blocks, i, s, k, c5, seen):
    """5-minute candle i turns at an unbroken order block of side s for the first time, and a small swing point lies on the way back to it -> (near edge, far edge) or None"""
    for A, cl in blocks:
        for lo, hi, q in P.order_block(A, P.at(A, int(H.m[i])), s, k):
            near, far = (hi, lo) if s > 0 else (lo, hi); key = (A.tf, s, q)
            if cl[q] >= c5[i] or key in seen or not P.rejection(H, i, near, s): continue
            j = next(x for x in range(q - 1, max(q - 12, 0), -1) if P.color(A, x) == -s); seen.add(key)       # the block's own candle
            if any(c5[x] > cl[j] and s * (p - near) > 0 for x, p in P.last_swings(H, i, -s, 8)): return near, far
    return None


@strat("R1-026", "5- or 15-minute order block tapped after a stop run, 1-minute entry", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", look=60, wait=15),
       notes="Order blocks are marked on the 5- and the 15-minute chart: the last candle against the move that broke the structure. For a put, NIFTY's structure must point down; it comes back up to a block "
             "above, over a small swing high that lies on the way (the inducement, where early sellers have their stops), and a 5-minute candle touches the block and closes back under it. Then the "
             "1-minute chart decides: the first candle within 15 minutes that closes under its last small swing low, outside the block, buys the ATM put. Stop just above the highest point of that "
             "turn. Half is sold at the nearest swing low, the other half is trailed. The mirror buys the call. The trade is off when a candle closes through the block.",
       filled="The blocks are drawn by eye in the video. Structure is read on 15 minutes: the last close beyond a swing point decides the side, and a run on yesterday's high or low that closes back turns "
              "it, as in the video. A block counts for its first touch only, up to 60 candles after the break. The first trade shown, on a 1-minute block, lost 15 points and is called a mistake, so 1-minute blocks are not "
              "used. Where the stop stands is only shown: 10 to 40 NIFTY points, beyond the turn. The first target is the nearest swing point (or yesterday's or today's extreme) at least one risk away; the trail has no number "
              "in the video: one risk behind the best price. Fair value gaps are also marked by the trader, but both trades were taken at blocks, so gaps are left out. ATM option of this week, 9:20 to 14:45; two "
              "trades a day, as on that day.")
def _(D, Q):
    H, A, M1 = P.hist(D, 5, 5), P.hist(D, 15, 8), P.hist(D, 1, 1); c5 = _clock(H); plan = _plan(D, A); out = []; seen = set(); o = M1.off
    for i in H.today("09:20", "14:45"):
        m0 = int(H.m[i]); s = int(plan[P.at(A, m0)]); z = _taps(H, ((H, c5), (A, _clock(A))), i, s, Q["look"], c5, seen) if s else None
        if z is None: continue
        near, far = z
        for m in range(m0 + 1, min(m0 + Q["wait"], T("14:45")) + 1):
            c = M1.c[o + m]
            if not np.isfinite(c) or s * (c - far) < 0: break                 # closed through the block: the plan is off
            if s * (c - near) <= 0 or P.bos(M1, o + m, s, 1) is None: continue
            w = slice(o + int(H.t0[i]), o + m + 1); st = P.stop_by(D, s, m, float(M1.l[w].min() if s > 0 else M1.h[w].max())); r = abs(D.Cf[m] - st)
            pool = [p for _, p in P.last_swings(H, i, s, 12)] + [D.PH if s > 0 else D.PL, P.so_far(D, m)[0 if s > 0 else 1]]; pool = [s * p for p in pool if s * (p - D.Cf[m]) >= r]
            if pool: out.append(I(D, s, m, st, tgt=s * min(pool), itgt2=None, itrail=(float(min(pool) - s * D.Cf[m]), float(r)), tag="order block tapped, 1-minute turn"))
            break
    return out


# ------------------------------------------------------------------------------------------------------ R2-029
@strat("R2-029", "Gap day: break of yesterday's low and the opening low, Fibonacci and pivot goals", "buy",
       P=dict(maxn=2, t0="09:31", t1="14:45", lines=(1.27, 1.62, 2.0)),
       notes="A day that opens with a gap down: yesterday's low and the low of the first 15 minutes are marked. When a 5-minute candle closes under the lower of the two, with NIFTY also under the day's pivot and its "
             "first support S1, the ATM put is bought. A Fibonacci tool laid from the higher to the lower of the two marks gives the targets, its 127%, 162% and 200% lines, together with the pivot "
             "supports S1, S2 and S3: half is sold at the nearest one that is at least as far away as the stop, half at the next. After NIFTY has been at the 127% line, one that comes back up to the day's average price and "
             "is turned down there buys the put once more. The mirror on a gap up (highs, R1 to R3) buys the call.",
       filled="How the level is worked out is not told, only that it comes from yesterday's low and today's low, with a formula for gap days. The numbers spoken for NIFTY that day (200% at 23,960, the next level at 23,860) "
              "fit this reading: from 24,136 to the first 15 minutes' low of 24,047 the 200% line is 23,958 and the 300% line 23,870. The call side is not taught: it is the mirror. A gap is an open more than "
              "0.15% away from yesterday's close. The chart is not named: 5 minutes. No stop is given: beyond the candle that broke the level, 10 to 40 NIFTY points; at the average, beyond the candle that turned. If every "
              "target is already passed: 2 x the risk. Bank Nifty and Sensex, taught alongside, are not traded. ATM option of this week, up to 14:45 and two trades a day are ours.")
def _(D, Q):
    s = P.gap_kind(D); hi, lo = P.first_range(D, 15); a, b = (D.PH, hi) if s > 0 else (D.PL, lo)
    if not s or not np.isfinite(a + b): return []
    start, line = (min(a, b), max(a, b)) if s > 0 else (max(a, b), min(a, b)); v = pivots(D); side = "R" if s > 0 else "S"
    goals = [start + x * (line - start) for x in Q["lines"]] + [v[side + n] for n in "123"]; H = P.hist(D, 5); vw = vwap_bars(D, 5); out = []; broken = reached = False
    for i in H.today("09:31", "14:45"):
        c, m = float(H.c[i]), int(H.m[i]); tag = level = None
        if not broken:
            if s * (c - line) > 0 and s * (c - v["P"]) > 0 and s * (c - v[side + "1"]) > 0: broken, tag, level = True, "level broken", (min(line, H.l[i]) if s > 0 else max(line, H.h[i]))
        elif reached and P.rejection(H, i, float(vw[i - H.off]), s): tag, level, reached = "back at the day's average", (H.l[i] if s > 0 else H.h[i]), False
        if broken and tag is None and s * ((H.h[i] if s > 0 else H.l[i]) - goals[0]) >= 0: reached = True
        if tag is None: continue
        st = P.stop_by(D, s, m, level); r = abs(c - st); far = sorted((g for g in goals if s * (g - c) >= r), key=lambda g: s * g)
        out.append(I(D, s, m, st, rr=2.0, tag=tag) if not far else I(D, s, m, st, tgt=far[0], tag=tag, **({"itgt2": far[1]} if len(far) > 1 else {})))
    return out


# ------------------------------------------------------------------------------------------------------ R2-036
def _left_behind(H, q, s, back):
    """what the push that broke the structure at candle q left behind it -> [(near edge, far edge)]: its first gap between three candles, and its order block, the candle against
    the move right before such a gap"""
    out = []
    for lo, hi, g in P.gaps(H, q, s, back, fresh=False)[::-1]:
        near, far = (hi, lo) if s > 0 else (lo, hi); out.append((near, far)); j = g - 2
        if P.color(H, j) == -s: out.append((float(H.h[j]), float(H.l[j])) if s > 0 else (float(H.l[j]), float(H.h[j])))
        break
    return out


@strat("R2-036", "9/20 EMA cross and structure break, rejection candle on the pullback, 3-minute", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.0),
       notes="NIFTY on 3 minutes with the 9 and the 20 EMA. A cross of the two averages alone is no trade: after the 9 EMA has crossed above the 20 EMA, a candle must also close above the last swing "
             "high (a break of structure). Then the pullback is awaited: a candle that dips to the averages, or into the price gap or the order block that this push left behind, and turns there as a hammer "
             "or a bullish engulfing candle closing above the 20 EMA buys the ATM call. The stop is under that candle and the 20 EMA (or the gap, or the block), the target twice the risk. The "
             "mirror buys the put. When the structure breaks the other way the plan is off, whatever the averages do afterwards, until it breaks again in the direction of the averages.",
       filled="The video names no option: the ATM option is bought. It names no market and no chart either: NIFTY on 3 minutes, as it is called scalping. The structure is marked by eye: here a swing high or "
              "low has two lower highs or higher lows on each side. The targets taught run from 1:2 to 1:4 or up to the earlier high: 1:2 is played. The stop is under the candle, the block or the 20 EMA, a different one "
              "in each example: here under whatever the candle touched, 10 to 40 NIFTY points. In some examples the trader enters at the mere touch; here the rejection candle, which they call the confirmation, "
              "is always needed. The count of five waves that they use as an early hint is left out. The title says 9 and 21, the trader 9 and 20. This week's option, 9:20 to 14:45 and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 3, 2); e, f = H.ind("ema", 9), H.ind("ema", 20); out = []; side = up = 0; left = []
    for i in range(21, len(H.c)):
        if not np.isfinite(H.c[i] + e[i] + f[i]): continue
        now = 1 if e[i] > f[i] else -1
        if now != up: up, side = now, 0                                       # a cross alone is no trade: the structure has to break the same way after it
        z = next((s for s in (1, -1) if P.bos(H, i, s) is not None), 0)
        if z: side = z if z == up else 0; left = _left_behind(H, i, z, 10) if side else []; continue
        s = side; m = int(H.m[i])
        if not s or i < H.off or not T("09:20") <= m <= T("14:45") or (P.pin(H, i) or P.engulf(H, i)) != s: continue
        x = H.l[i] if s > 0 else H.h[i]; hit = [(float(e[i]), float(f[i]))] + left; hit = [far for near, far in hit if s * (x - near) <= 0 and s * (H.c[i] - far) > 0]
        if not hit or s * (H.c[i] - f[i]) <= 0: continue
        far = min(s * v for v in hit + [x]); out.append(I(D, s, m, P.stop_by(D, s, m, s * far), rr=Q["rr_t"], tag="rejection on the pullback"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-076
def _waits_at(H, i, s, t):
    """where the order waits once the structure has turned at candle i, after the extreme at candle t -> (price, tag): the near edge of the order block when a gap between three candles lies
    beside it, else the start of the first gap; (None, None): the Fibonacci zone"""
    g = [(hi if s > 0 else lo, q - 2) for lo, hi, q in P.gaps(H, i, s, i - t)]; j = next((x for x in (t, t - 1, t - 2) if P.color(H, x) == -s), None)
    if j is not None and any(a in (j, j + 1) for _, a in g): z = float(H.h[j] if s > 0 else H.l[j]), "order block"
    else: z = next(((v, "start of the gap") for v, a in g[::-1] if a >= t), (None, None))
    return z if z[0] is not None and s * (H.c[i] - z[0]) > 0 else (None, None)


@strat("R2-076", "1-hour liquidity sweep, 5-minute change of character, entry on the pullback", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=3.0, fib=.702),
       notes="Two charts are used: 1 hour for the direction and the sweep, 5 minutes for the entry. The direction is down when NIFTY's last 1-hour close beyond a small swing point was below a "
             "swing low. Then a sweep of a high is awaited: the running 1-hour candle trades above the previous candle's high, or above one of the last small swing highs, and NIFTY comes back "
             "under it. On 5 minutes a candle must now close under the last small pullback low before that high (a change of character). The ATM put is bought when NIFTY climbs back to the "
             "order block at the high, if a price gap lies beside it; else to the start of the gap; else to the premium zone, midway between the 61.8% and 78.6% Fibonacci lines. Stop just "
             "above the high, target three times the risk. The mirror in a rise buys the call.",
       filled="The video names no option: the ATM option is bought. Which small highs and lows count is marked by eye: here those with a lower high or a higher low on each side, on 1 hour the "
              "last three. The sweep counts at a 5-minute close back under the level, without waiting for the hour to end, and only on the same day. One entry for each sweep: the order waits "
              "until 14:45 and is dropped when NIFTY passes the high, a newer sweep comes or the 1-hour direction turns; as in the video, not every order is filled. The trader names several "
              "prices for the order (start or middle of the gap; 61.8%, 78.6% or between): one of each is played. Targets of 1:3 to 1:5 are named, mostly 1:3. The 4-hour, daily and weekly "
              "charts, which the trader uses to judge how far a trade can run, are left out. The stop is at least 10 NIFTY points away. 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H, A = P.hist(D, 5, 2), P.hist(D, 60, 20); plan = _plan(D, A, 1, False); out = []; w = None; free = 0
    for a in range(0, T("14:45") + 1, 5):
        i = H.off + a // 5; h0 = a // 60 * 60; p = P.at(A, h0 - 1); s = int(plan[p]); X, Y = (H.l, D.L) if s > 0 else (H.h, D.H); Z = D.H if s > 0 else D.L; best = np.nanmin if s > 0 else np.nanmax
        if w and w["s"] != s: w = None                                        # the 1-hour direction has turned
        if not s: continue
        if w and w["on"]:                                                     # the order waits: does NIFTY come back to it before it passes the sweep's extreme?
            for m1 in range(a, min(a + 5, T("14:45") + 1)):                   # the running candle too: a signal is there at its own minute
                lv = w["lv"] if w["lv"] is not None else P.fib(w["x"], float(np.nanmax(Z[w["m"]:m1]) if s > 0 else np.nanmin(Z[w["m"]:m1])), Q["fib"])
                if s * (Y[m1] - w["x"]) <= 0: break
                if s * (Y[m1] - lv) <= 0:
                    if m1 >= T("09:20"): out.append(I(D, s, m1, P.stop_by(D, s, m1, w["x"], most=300), rr=Q["rr_t"], ref=lv, tag=w["tag"] or ("discount zone" if s > 0 else "premium zone")))
                    w, free = None, i + 1; break
        if i >= len(H.c): break
        k0 = max(H.off + h0 // 5, free)
        if k0 > i or not np.isfinite(H.c[i]): continue
        if w and s * (X[i] - w["x"]) < 0: w.update(x=float(X[i]), t=i, on=False)
        elif w is None or w["h"] != h0:
            x = float(best(X[k0:i + 1])); o = float(H.o[H.off + h0 // 5]); L = [float(A.l[p] if s > 0 else A.h[p])] + [v for _, v in P.last_swings(A, p, -s, 3, 1)]
            if any(s * (o - v) > 0 and s * (x - v) < 0 and s * (H.c[i] - v) > 0 for v in L): w = dict(s=s, h=h0, x=x, t=k0 + int(np.nanargmin(s * X[k0:i + 1])), on=False)
        if w and not w["on"]:
            v = next((v for j, v in P.last_swings(H, i, s, 8, 1) if j < w["t"]), None)                                     # the last small pullback before the sweep's extreme
            if v is not None and s * (H.c[i] - v) > 0:
                q = slice(int(H.t0[w["t"]]), int(H.m[w["t"]]) + 1); lv, tag = _waits_at(H, i, s, w["t"]); w.update(on=True, lv=lv, tag=tag, m=q.start + int(np.nanargmin(s * Y[q])))
    return out


# ------------------------------------------------------------------------------------------------------ R2-083
def _hammer_line(H, i, s):
    """the newest swing high (s 1) or low (s -1) known at candle i with a hammer-type candle at it or right beside it -> (the outer end of that candle, index of the swing) or None"""
    for j, _ in P.last_swings(H, i, s, 12):
        x = next((x for x in (j, j - 1, j + 1) if x >= 0 and P.pin(H, x)), None)
        if x is not None: return float(H.h[x] if s > 0 else H.l[x]), j
    return None


@strat("R2-083", "9/21 EMA cross played only after a close beyond the hammer candle's line", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, late=12),
       notes="NIFTY on 5 minutes with the 9 and the 21 EMA. Two lines are drawn: one at the hammer-type candle of the last swing high, one at the hammer-type candle of the last swing low. "
             "While NIFTY stays between them the market is sideways and every cross of the averages is ignored. The ATM call is bought when a candle closes above the upper line and the 9 EMA "
             "is above the 21 EMA: at once if it is a strong candle, else as soon as a second candle closes above the line too. Under the lower line, with the 9 EMA below the 21 EMA, the ATM "
             "put is bought in the same way. The stop lies beyond the line and the entry candle, the target is twice the risk.",
       filled="The video names no option: the ATM option is bought. Market and chart are not named either (one example is gold): NIFTY on 5 minutes. Which hammer counts is chosen by eye: here "
              "it is the newest swing high or low, with two lower highs or higher lows on each side, that has a candle with one long wick at it or right beside it, whichever way the wick "
              "points; the line lies at the outer end of that candle. The averages may also cross after the break, within an hour, as long as NIFTY stays beyond the line. No stop is given for "
              "this method: 10 to 40 NIFTY points. Twice the risk is only the example the trader counts with. One trade for each line. This week's option, 9:20 to 14:45 and two trades a day are "
              "ours.")
def _(D, Q):
    H = P.hist(D, 5, 5); e, f = H.ind("ema", 9), H.ind("ema", 21); out = []; broken = {1: None, -1: None}; used = set()
    for i in H.today("09:15", "14:45"):
        for s in (1, -1):
            b = broken[s]
            if b and s * (H.c[i] - b[0]) <= 0: b = None                       # back between the lines
            if b is None:
                L = _hammer_line(H, i - 1, s)
                if L and s * (H.c[i] - L[0]) > 0 and s * (H.c[i - 1] - L[0]) <= 0: b = L + (i,)
            broken[s] = b; m = int(H.m[i])
            if b is None or (s, b[1]) in used or m < T("09:20") or i - b[2] > Q["late"] or not s * (e[i] - f[i]) > 0 or (i == b[2] and P.strong(H, i) != s): continue
            used.add((s, b[1])); out.append(I(D, s, m, P.stop_by(D, s, m, s * min(s * b[0], s * float(H.l[i] if s > 0 else H.h[i]))), rr=Q["rr_t"], tag="line broken with the averages"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-102
@strat("R2-102", "Trend line and strong candle lines on 15 minutes, hammer at the top or bottom", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=1.5, share=.7, low=22, top=8, back=50),
       notes="NIFTY on 15 minutes; every decision falls at the close of a candle. One line lies on the high of the last strong red candle, one on the low of the last strong green candle; "
             "between them the market is sideways. The ATM call is bought when a candle closes above the upper line with at least 70% of its length above it, the ATM put when one closes the "
             "same way under the lower line. A rising trend line broken downwards buys the put, a falling one broken upwards the call. A hammer with its long wick up at the top of the last two "
             "hours buys the put, one with its wick down at the bottom buys the call; in the middle it means nothing. RSI at 22 or lower buys the call. The target is 1.5 times the risk; after "
             "a trade that reached it there is none more that day.",
       filled="The video names no option: the ATM option is bought. Lines and strong candles are chosen by eye: here a strong candle has a body of at least 60% of its length and is no shorter "
              "than the average of the 14 before it, and the trend line runs through the last two swing lows or highs. No stop is given: beyond the line or the signal candle, 10 to 40 NIFTY "
              "points. Targets of 1:1 to 1:1.5 are named: 1.5 is played. The trader enters about 20 seconds before the candle closes, here it is at the close. The RSI trade is told as the one "
              "made that morning; its length (14) is our reading, and the mirror (a put at a high RSI) is not taught and left out. If two signs of one candle disagree there is no trade. This "
              "week's option, up to 14:45 and at most two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 15, 5); r = H.ind("rsi", 14); out = []; used = set()
    for i in H.today("09:20", "14:45"):
        found = []; w = max(P.rng(H, i), .05)
        for s in (1, -1):
            j = next((j for j in range(i - 1, max(i - Q["back"], 1), -1) if P.strong(H, j) == -s), None)                     # the last strong candle against s: its outer end is the line
            if j is not None and (s, j) not in used:
                v = float(H.h[j] if s > 0 else H.l[j]); out_ = (H.h[i] - v if s > 0 else v - H.l[i]) / w
                if s * (H.c[i] - v) > 0 and out_ >= Q["share"] and min(s * (H.c[i - 1] - v), s * (H.c[i - 2] - v)) <= 0: used.add((s, j)); found.append((s, "strong candle's line broken", s * min(s * v, s * float(H.l[i] if s > 0 else H.h[i]))))
            tip = float(H.l[i] if s > 0 else H.h[i])
            if P.line_break(H, i, s, 2): found.append((s, "trend line broken", tip))
            if P.pin(H, i) == s and s * (tip - (H.l[i - Q["top"]:i].min() if s > 0 else H.h[i - Q["top"]:i].max())) < 0: found.append((s, "hammer at the bottom" if s > 0 else "hammer at the top", tip))
        if r[i] <= Q["low"] < r[i - 1]: found.append((1, "RSI at 22", float(H.l[i])))
        if len({s for s, _, _ in found}) == 1: s, tag, v = found[0]; m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, v), rr=Q["rr_t"], max_wins=1, tag=tag))
    return out


# ------------------------------------------------------------------------------------------------------ R2-110
@strat("R2-110", "RSI divergence with a double bottom and retest, or a shooting star at resistance", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, look=60, more=2.0, tol=.0004),
       notes="NIFTY on 5 minutes with RSI 14: the chart gives the trade, RSI has to agree. Setup one: NIFTY falls and makes two lows at about the same price while RSI is clearly higher at the "
             "second one, then closes above the peak between them (the neckline). When it comes back to that line and a green candle turns there, the ATM call is bought. Setup two: at an "
             "important resistance a shooting star forms and the next candle closes red below it; the ATM put is bought if RSI is lower than at an earlier high that was no higher (bearish "
             "divergence), or if it is at 70 or more. The stop is just beyond the turning candle or the star, the target twice the risk. Both setups are played in both directions.",
       filled="The video names no option: the ATM option is bought. Market, chart and RSI length are not named either: NIFTY on 5 minutes, RSI 14. The double bottom is only shown for a buy and "
              "the star only for a sale; their mirrors (a double top for the put, a hammer at a support for the call) are added. Two lows are equal within 0.08% of the price, and RSI must "
              "differ by at least 2 points, because a flat RSI is to be ignored. Resistances and supports are yesterday's high, low and close, today's open and first 15 minutes, and the swing "
              "points of the last four days on 15 minutes. The nearest resistance, named as another target, is not used. For the sale neither stop nor target is told: the same as for the buy. "
              "The stop of 10 to 40 NIFTY points, 9:20 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5, 5); r = H.ind("rsi", 14); out = []
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            w = P.double(H, i, s, look=Q["look"])
            if w:                                                             # two equal lows, RSI higher at the second one, and now a close over the peak between them
                (b, _), (a, _) = P.last_swings(H, i, -s, 2); neck, ext = w; before = slice(max(a - 24, 0), a); top = float(H.h[before].max() if s > 0 else H.l[before].min())
                if s * (r[b] - r[a]) >= Q["more"] and s * (top - neck) >= abs(neck - ext):
                    j = P.retest_at(H, neck, s, i); m = int(H.m[j]) if j is not None else 999
                    if m <= T("14:45"): out.append(I(D, s, m, P.stop_by(D, s, m, float(H.l[j] if s > 0 else H.h[j])), rr=Q["rr_t"], tag="double bottom, retest of the neckline" if s > 0 else "double top, retest of the neckline"))
            k = i - 1; tip, end = (float(H.l[k]), float(H.h[k])) if s > 0 else (float(H.h[k]), float(H.l[k]))
            if k < H.off or P.pin(H, k) != s or P.color(H, i) != s or s * (H.c[i] - end) <= 0: continue                        # a star at k and a candle that closes beyond its other end
            t = Q["tol"] * tip; now = s * min(s * r[k], s * r[k - 1])
            if not any(s * (tip - v) <= t and s * (H.c[k] - v) > 0 for v in P.sr(D, int(H.m[k]), rounds=False)): continue
            far = [(a, p) for a, p in P.last_swings(H, k, -s, 6) if k - Q["look"] <= a < k - 3]
            if s * (now - 50) <= -20 or any(s * (tip - p) <= t and s * (now - r[a]) >= Q["more"] for a, p in far):
                m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, tip), rr=Q["rr_t"], tag="hammer at support" if s > 0 else "shooting star at resistance"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-020
def _marks(G, g, n=13):
    """the 30-minute candles that are marked once candle g has finished: the wave ends at the highest of the last n candles when the lowest of them came before it (side 1), else at the lowest (side -1);
    it began at the last turning low (high) before that -> (side, the candle it began at, the one it ended at, the extreme candle since then, which counts once it has traded beyond the far end of that one, else None)"""
    q = max(g - n + 1, 0); hi, lo = q + int(np.argmax(G.h[q:g + 1])), q + int(np.argmin(G.l[q:g + 1])); w, e = (1, hi) if hi > lo else (-1, lo)
    b = next((x for x, _ in P.last_swings(G, g, -w, 12, 2) if x < e), None)
    if b is None or not w * ((G.h[e] - G.l[b]) if w > 0 else (G.l[e] - G.h[b])) > 0: return None
    x = None if e == g else e + 1 + int(np.argmin(G.l[e + 1:g + 1]) if w > 0 else np.argmax(G.h[e + 1:g + 1]))
    return w, b, e, x if x is not None and (G.l[x] < G.l[e] if w > 0 else G.h[x] > G.h[e]) else None


def _premium(D, s, m, start, back):
    """the Fibonacci tool on the ATM option of side s, its prices since minute `start` (from today's 09:15, at most yesterday's open): how much of its last rise it has given back at the worst (back),
    or how much of its last fall it has won back by minute m; NaN if unknown"""
    K = D.atm(m); a, b = D.opt_prev(s, K, 0), D.opt(s, K, 0)
    if b is None: return np.nan
    x = np.concatenate([a["cf"] if a is not None else np.full(375, np.nan), b["cf"][:m + 1]])[max(start + 375, 0):]
    if not np.isfinite(x).any(): return np.nan
    h = int(np.nanargmax(x)); hi = float(x[h]); lo = float(np.nanmin(x[:h + 1] if back else x[h:]))
    return (hi - float(np.nanmin(x[h:])) if back else float(x[-1]) - lo) / (hi - lo) if hi > lo else np.nan


@strat("R2-020", "3-candle swing break or its failure on 30 minutes, 38% Fibonacci line", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", line=.382, near=10.0),
       notes="30-minute NIFTY, with the peak candle and the lowest candle of the running swing marked: a candle that closes above the lowest candle's high buys the ATM call, one that closes below the peak candle's low "
             "the ATM put. A break that fails points the other way: when a candle has passed the lowest candle's high but closed back under it, the put is bought at the first 5-minute close below that candle's "
             "low, provided the put's own chart has won back 38% of its last fall. A pullback that holds the 38% line of the rise, after the call has lost half of its own rise, buys the call. All of it is played in "
             "the mirror too. Targets are the earlier low (or high) and the 38% line if it is still untouched, half at each.",
       filled="No strike and no stop are given: the ATM option of this week; the stop stands beyond the marked candle, the line NIFTY failed to close above, or the 50% line after a pullback, 10 to 40 NIFTY points "
              "away. How swings are picked is only shown: here the highest and the lowest of the last 13 candles (one session); the rise starts at the last turning low before the peak, and the lowest candle "
              "counts once it has traded below the peak candle's low. On the example's day this gives the trader's own levels (22,757.95, 22,729.60, 22,655.35, 38% near 22,653) and the entry at 12:55. A target "
              "nearer than 10 points does not count; without one there is no trade. That the 38% line was still untouched was one of the trader's reasons; here it only adds the second target. Left out: the ABCD "
              "projection, a mere reference for the trader, and holding on beyond the plan because the move was fast, which has no rule. Two trades a day and the hours are ours.")
def _(D, Q):
    G, H = P.hist(D, 30, 6), P.hist(D, 5, 6); tg, th = _clock(G), _clock(H); out = []; used = set(); marks = {}
    for i in H.today("09:20", "14:45"):
        m, c = int(H.m[i]), float(H.c[i]); g = P.at(G, m); full = int(G.m[g]) == m                                  # full: a 30-minute candle ends here too
        if full:                                                              # the 30-minute close beyond a marked candle, the first one since it was marked
            z = marks[g - 1] if g - 1 in marks else marks.setdefault(g - 1, _marks(G, g - 1))
            for s, k in ((-z[0], z[2]), (z[0], z[3])) if z else ():
                if k is None: continue
                edge = float(G.h[k] if s > 0 else G.l[k])
                if s * (c - edge) > 0 and not (s * (G.c[k + 1:g] - edge) > 0).any(): _add20(D, Q, out, G, H, tg, th, z, g, i, s, float(G.l[k] if s > 0 else G.h[k]), "close above the lowest candle" if s > 0 else "close below the peak candle")
        z = marks[g] if g in marks else marks.setdefault(g, _marks(G, g))
        if z is None: continue
        w, b, e, x = z; end, start = (float(G.h[e]), float(G.l[b])) if w > 0 else (float(G.l[e]), float(G.h[b])); line, half = P.fib(start, end, Q["line"]), P.fib(start, end, .5)
        k = int(np.searchsorted(th, tg[e], side="right"))                     # the first 5-minute candle after the end of the wave
        if k > i: continue
        if x is not None:                                                     # a failed break back in the wave's direction
            edge = float(G.h[x] if w > 0 else G.l[x]); f = [y for y in range(x + 1, g + 1) if w * ((G.h[y] if w > 0 else G.l[y]) - edge) > 0]
            if f and not (w * (G.c[x + 1:g + 1] - edge) > 0).any() and ("fail", e, f[-1]) not in used and w * (c - (G.l[f[-1]] if w > 0 else G.h[f[-1]])) < 0:
                if _premium(D, -w, m, int(tg[x]) - 29, False) >= Q["line"]:
                    used.add(("fail", e, f[-1])); _add20(D, Q, out, G, H, tg, th, z, g, i, -w, edge, "failed rise, 5-minute break" if w > 0 else "failed fall, 5-minute break")
        if ("line", e) not in used and P.rejection(H, i, line, w) and not (w * (H.c[k:i + 1] - half) < 0).any() and _premium(D, w, m, int(tg[b]) - 29, True) >= .5:
            used.add(("line", e)); _add20(D, Q, out, G, H, tg, th, z, g, i, w, half, "38% line held")
    return sorted(out, key=lambda y: y["m"])


def _add20(D, Q, out, G, H, tg, th, z, g, i, s, back, tag):
    """adds the trade of side s known at 5-minute candle i, with the stop beyond `back`: half at the nearer target, half at the farther one"""
    w, b, e, x = z; m = int(H.m[i]); c = float(D.Cf[m])
    if s == w: goals = [float(G.h[e] if w > 0 else G.l[e])]                   # with the wave: its end
    else:                                                                     # against it: the extreme since, and the 38% line if nothing has touched it
        k = int(np.searchsorted(th, tg[e], side="right")); way = H.l[k:i + 1] if w > 0 else H.h[k:i + 1]
        line = P.fib(float(G.l[b] if w > 0 else G.h[b]), float(G.h[e] if w > 0 else G.l[e]), Q["line"]); goals = [line] if len(way) and (w * (way - line) > 0).all() else []
        if x is not None: goals.append(float(G.l[x] if w > 0 else G.h[x]))
    goals = sorted((v for v in goals if s * (v - c) >= Q["near"]), key=lambda v: s * v)
    if goals: out.append(I(D, s, m, P.stop_by(D, s, m, back), tgt=goals[0], tag=tag, **({"itgt2": goals[1]} if len(goals) > 1 else {})))
