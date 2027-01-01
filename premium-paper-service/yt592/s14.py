"""Batch B3: 49 rows on chart patterns, zones and levels (part 3), completed: V440 .. V591."""
import numpy as np
from yt592 import eng as E, pats as P
from yt592.kit import strat, T, I, opt_intent, legs_intent, buy_stop_intent, sig_from, NAN

SX = 3.2                                                                      # Sensex stands at about 3.2 times NIFTY: its points divided by this


# ------------------------------------------------------------------------------------------------------ helpers: NIFTY
def _sr(D, m, own=True):
    """the support and resistance levels (P.sr) as they stood at the last finished quarter hour; made once for each"""
    q = max((int(m) + 1) // 15 * 15 - 1, 0); k = ("b3sr", q, own)
    if k not in D._oc: D._oc[k] = P.sr(D, q, own=own) if np.isfinite(D.Cf[q]) else []
    return D._oc[k]


def _next(D, s, m, gap):
    """the next level on side s of the price, at least gap points away; NaN without one"""
    u, d = P.around(_sr(D, m), float(D.Cf[m]), gap); return u if s > 0 else d


def _bank(D, H, i):
    """Bank Nifty's 5-minute candles (o h l c up to candle i of today, yesterday's close), or None where it is not recorded"""
    if D.bn is None: return None
    B, j = D.bn.bars(5), i - H.off
    return None if not np.isfinite(B.c[j]) or not np.isfinite(B.o[0]) else (B.o[:j + 1], B.h[:j + 1], B.l[:j + 1], B.c[:j + 1], D.bn.PC)


def _line(H, i, s, k=2, tol=5.0, look=80, today=False):
    """a trend line under the price (s 1: through rising lows; -1: over it, through falling highs) at candle i, from the turning points known before
    it, never closed through since, that candle i touches (within tol) and closes on the right side of -> (price at i, points on it, first point,
    slope) or None: the line with the most points. today: only today's points, the day's first candle counts as one"""
    x = H.l if s > 0 else H.h; xi, ci = float(x[i]), float(H.c[i])
    L = [(a, p) for a, p in P.last_swings(H, i - 1, -s, 6, k) if i - a <= look and (not today or a >= H.off)][::-1]
    if today and i > H.off and (not L or L[0][0] > H.off + 1): L = [(H.off, float(x[H.off]))] + L
    best = None
    for n, (a, pa) in enumerate(L):
        for b, pb in L[n + 1:]:
            g = (pb - pa) / (b - a)
            v = pa + g * (i - a)
            if b - a < 3 or s * g <= 0 or s * (xi - v) > tol or s * (ci - v) <= 0: continue
            j = np.arange(a, i)
            with np.errstate(invalid="ignore"):
                if (s * (H.c[a:i] - (pa + g * (j - a))) < -tol).any(): continue
            t = sum(abs(p - (pa + g * (q - a))) <= tol for q, p in L if q >= a)
            if best is None or t >= best[1]: best = (pa + g * (i - a), t, a, g)
    return best


# ------------------------------------------------------------------------------------------------------ helpers: the option's own chart
def _contracts(D, prem=150.0, lo=105.0, hi=200.0, at=("09:20", "10:30", "12:00", "13:30"), end="14:45", sides=(1, -1)):
    """the call and the put priced nearest `prem` (prem None: at the money), picked again at the times `at`: [(s, K, first minute, last minute)]"""
    k = ("b3con", prem, at, end, sides)
    if k not in D._oc:
        out = []; t = [T(x) - 1 for x in at] + [T(end)]
        for a, b in zip(t, t[1:]):
            if a > D.upto: break
            for s in sides:
                K = D.atm(a) if prem is None and np.isfinite(D.Cf[a]) else D.by_premium(s, a, prem, 0, lo, hi) if prem else None
                if K is not None and D.quoted(s, K, a) and D.opt(s, K, 0) is not None: out.append((s, K, a, b))
        D._oc[k] = out
    return D._oc[k]


def _ch(D, s, K, tf): return P.opt_chart(D, s, K, 0, tf, 1)


def _supply(X, i, px):
    """the next zone above on an option's chart: the nearest known turning high (or yesterday's highest price) at or above px; NaN without one"""
    v = [p for a, p, q, kn in P.swings(X, 2) if q > 0 and kn <= i and p >= px]
    if X.off: y = float(np.nanmax(X.h[:X.off])); v += [y] if y >= px else []
    return min(v) if v else NAN


def _flips(X):
    """old resistance turned support: turning highs a later candle closed above -> [(low, high, index of that candle, index it was lost at)]"""
    if "flips" not in X._c:
        out = []
        for a, p, q, kn in P.swings(X, 2):
            if q < 0: continue
            with np.errstate(invalid="ignore"):
                f = np.flatnonzero(X.c[kn:] > p)
                if not len(f): continue
                b = kn + int(f[0]); g = np.flatnonzero(X.c[b + 1:] < p - 5)
            out.append((p - 4.0, p + 1.0, b, b + 1 + int(g[0]) if len(g) else 10 ** 9))
        X._c["flips"] = out
    return X._c["flips"]


def _bases(X):
    """the demand zones of P.zones (a base of 1 to 4 small candles left by a strong one) for a whole chart, looking only at the strong candles"""
    if "bases" not in X._c:
        out = []; X.atr(0); at = X._c[("tr", 14)]; g = X.h - X.l
        with np.errstate(invalid="ignore"): F = np.flatnonzero((X.c[16:] - X.o[16:] >= .6 * g[16:]) & (g[16:] >= 1.5 * at[15:-1]) & (g[16:] > 0)) + 16
        for q in F:
            q = int(q); w = float(at[q - 1]); j = q - 1
            while j > max(q - 5, 0) and g[j] < w: j -= 1
            if j == q - 1: j = q - 2
            if not np.isfinite(X.l[j + 1:q]).any(): continue
            lo, hi = float(np.nanmin(X.l[j + 1:q])), float(np.nanmax(X.h[j + 1:q]))
            with np.errstate(invalid="ignore"): f = np.flatnonzero(X.c[q + 1:] < lo)
            out.append((lo, hi, q, q + 1 + int(f[0]) if len(f) else 10 ** 9))
        X._c["bases"] = out
    return X._c["bases"]


def _demand(X, i, kinds, look=75):
    """the zones under the price on an option's chart, known at candle i and not lost: base (a small base left by a strong candle), gap (fair
    value gap), block (order block), flip (old resistance) -> [(low, high, index)] newest first"""
    k = ("dem", i, kinds)
    if k not in X._c:
        z = []
        if "base" in kinds: z += [(lo, hi, q) for lo, hi, q, dead in _bases(X) if i - look <= q <= i < dead]
        if "gap" in kinds: z += P.gaps(X, i, 1, look)
        if "block" in kinds: z += P.order_block(X, i, 1, look)
        if "flip" in kinds: z += [(lo, hi, q) for lo, hi, q, dead in _flips(X) if i - look <= q <= i < dead]
        X._c[k] = sorted(z, key=lambda t: -t[2])
    return X._c[k]


def _avg(X, n=15):
    """the average size of the n one-minute candles before each candle"""
    if "avg" not in X._c:
        r = np.nan_to_num(X.h - X.l); a = np.concatenate([[0], np.cumsum(r)]); j = np.arange(len(r)); q = np.maximum(j - n, 0); X._c["avg"] = (a[j] - a[q]) / np.maximum(j - q, 1)
    return X._c["avg"]


def _ctrail(X, i, px, start, n=3):
    """exit signal: once the premium has been `start` points above px, the first candle that closes under the low of the n candles before it"""
    sig = np.zeros(375, bool); k = ("low", n)
    if k not in X._c:
        z = np.concatenate([np.full(n, np.inf), np.where(np.isfinite(X.l), X.l, np.inf)]); X._c[k] = np.lib.stride_tricks.sliding_window_view(z, n).min(1)[:len(X.c)]
    with np.errstate(invalid="ignore"): on = np.flatnonzero(X.h[i + 1:] >= px + start)
    if len(on):
        a = i + 2 + int(on[0])
        with np.errstate(invalid="ignore"): f = np.flatnonzero(X.c[a:] < X._c[k][a:])
        if len(f): sig[int(X.m[a + int(f[0])])] = True
    return sig


def _pulls(D, s, K, a, b, kinds, away=10.0, uses=1, tf=1):
    """green candles of the option's tf-minute chart at a zone the premium has come back to -> (candle index in that chart, its minute, zone low, zone
    high). The premium must have been `away` points above the zone before; each zone is used at most `uses` times"""
    X, Z = _ch(D, s, K, tf), _ch(D, s, K, 5); used, last = {}, {}
    with np.errstate(invalid="ignore"): F = np.flatnonzero((X.c > X.o) & (X.m > a) & (X.m <= b))
    for i in F:
        i = int(i); m = int(X.m[i])
        if i <= X.off: continue
        j = P.at(Z, m if tf == 5 else m - 1); dip = X.l[i] if tf != 1 or X.l[i - 1] > X.l[i] else X.l[i - 1] if X.l[i - 1] == X.l[i - 1] else X.l[i]
        for lo, hi, q in _demand(Z, j - (tf == 5), kinds):
            k = (round(lo), round(hi))
            if dip > hi + 1 or X.c[i] <= lo or X.c[i] > hi + 8 or used.get(k, 0) >= uses or m - last.get(k, -99) < 10: continue
            h = Z.h[q:j + 1]
            if not len(h) or not np.nanmax(h) >= hi + away: continue
            used[k] = used.get(k, 0) + 1; last[k] = m; yield i, m, float(lo), float(hi); break


def _two(X, i, s, K, m, px, st, first, far, tag, n=3, level=None, until=None):
    """two lots: one leaves `first` points up, the other at `far`; after that the candle trail. level: bought when the premium trades there"""
    sig = _ctrail(X, i, px, first, n)
    if level is not None: return buy_stop_intent(s, m, K, 0, level, until, stop=st, tgt=px + first, ptgt2=float(far), sig=sig, tag=tag)
    return opt_intent(s, m, K, 0, stop=st, tgt=px + first, ptgt2=float(far), sig=sig, tag=tag)


def _order(out): return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ helpers: looking after the trade
def _steps(D, Q, pos, m):
    """steps ((gain, keep), ...) in premium points: once the option was `gain` up it is sold when it falls back to the price paid + keep"""
    w, x = pos.price(0, m), pos.legs[0]["in"]
    if not w == w: return None
    b = pos.x["b"] = max(pos.x.get("b", x), w); keep = [k for g, k in Q["steps"] if b >= x + g]
    return ("back at cost" if max(keep) >= 0 else "tightened stop") if keep and w <= x + max(keep) else None


def _half(D, Q, pos, m):
    """the first lot is sold: the stop of the second one stands at cost"""
    L = pos.legs; return "back at cost" if len(L) > 1 and not L[0]["open"] and L[1]["open"] and pos.price(1, m) <= L[1]["in"] else None


def _giveback(D, Q, pos, m):
    """momentum gone: once the option was `start` points up it is sold when the share `share` of the best profit is lost again"""
    w, x = pos.price(0, m), pos.legs[0]["in"]
    if not w == w: return None
    b = pos.x["b"] = max(pos.x.get("b", x), w); return "momentum gone" if b >= x + Q["start"] and w <= x + (1 - Q["share"]) * (b - x) else None


# ------------------------------------------------------------------------------------------------------ V440 .. V490-6
def _v440(D, Q, pos, m):
    """near the support each finished 5-minute candle tightens the stop by one step"""
    w, x, g = pos.price(0, m), pos.legs[0]["in"], pos.x; lv = g.setdefault("lv", float(_next(D, -1, max(pos.m0, 0), 10.0)))
    if (m + 1) % 5 == 0 and D.Cf[m] <= lv + 15: g["n"] = g.get("n", 0) + 1
    n = min(g.get("n", 0), 3); return "tightened stop at the support" if n and w <= x - Q["steps"][n - 1] else None


@strat("V440", "Put on a strong down candle, Rs 8,000 stop, Rs 13,000 target (Daily Help Trading 2.0)", "buy",
       P=dict(side="put", maxn=1, t0="09:20", t1="11:00", sl=30.8, tp=50.0, steps=(21.2, 9.6, 4.2)), manage=_v440,
       notes="5-minute NIFTY in the first part of the morning. A large, fast red candle closes below a round hundred level: the ATM put is bought. The stop is 30.8 points "
             "of premium and the target 50 points (Rs 8,000 and Rs 13,000 on 4 lots of 65). When NIFTY comes near its next support, every further 5-minute candle there tightens "
             "the stop: first to 21, then to 10, then to 4 points of loss. Only puts, one trade a day.",
       filled="What a large candle is was not said: here its body is at least 60% of it and it is at least as big as the average candle before. '600' becomes any round "
              "hundred. 'Right after the start' is read as 9:20 to 11:00. The strike is ours (ATM), and so are the moments at which the stop is tightened; the steps themselves "
              "(Rs 5,500, 2,500 and 1,100) are the trader's. Exits by feel at half of a big candle are left out.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "11:00"):
        if P.strong(H, i) >= 0: continue
        lv = np.ceil(H.c[i] / 100) * 100
        if max(H.o[i], H.c[i - 1]) >= lv > H.c[i]:
            m = int(H.m[i]); out.append(I(D, -1, m, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=f"large candle under {lv:.0f}"))
    return out


@strat("V441", "Morning put after a rejection at resistance, Rs 8,000 stop, Rs 13,000 target (Daily Help Trading 2.0)", "buy",
       P=dict(strike="p250", side="put", maxn=1, t0="09:20", t1="10:15", steps=((25.0, -19.2),), sl=30.8, tp=50.0), manage=_steps,
       notes="NIFTY opens above yesterday's close, climbs into a resistance in the first hour, and a red 5-minute candle closes back under it: a put of about Rs 250 is bought. "
             "Stop 30.8 points of premium, target 50 points (Rs 8,000 and Rs 13,000 on 4 lots of 65). Once the put is 25 points up, the stop is tightened to a loss of 19 "
             "points (Rs 5,000). Only puts, one trade a day.",
       filled="The seller's zone was drawn by eye: here it is the nearest resistance among yesterday's high, low and close, the turning points of the last days and the round "
              "hundreds, such as the 26,000 of the video. The 26,300 put becomes the put nearest Rs 250, in the middle of the Rs 200 to 300 the trader prefers. 'A good profit' "
              "before tightening is half of the target. The call that was sold beside it has no rules in the video and is left out.")
def _(D, Q):
    if not D.gap > 0: return []
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "10:15"):
        m = int(H.m[i])
        for lv in _sr(D, max(m - 5, 0), own=False):
            if P.color(H, i) < 0 and P.rejection(H, i, lv, -1): out.append(I(D, -1, m, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=f"rejected at {lv:.0f}")); break
    return out


@strat("V448-1", "Rising trend line, buy on the third touch (Learn With Mishan)", "buy",
       P=dict(side="call", maxn=2, t0="09:35", t1="14:45", sl=15.0, tp=25.0, tol=5.0),
       notes="5-minute NIFTY. A rising line is drawn through two higher lows of the day; the day's start may count as the first. When price comes back to the line for the third time "
             "and closes above it, the ATM call is bought. If a round hundred lies just above, the trader waits until a candle closes over it. Stop under the line, 10 to 15 "
             "NIFTY points, target 25 points. Only rising lines and only calls, as taught; lines touched more often are left alone.",
       filled="The line was drawn by hand: here it goes through confirmed lows of the day, a touch is within 5 points, and no candle has closed under it. The chart (5 minutes, as in the "
              "trader's level trades), the ATM strike and two trades a day are ours. 'Just above' means within 15 points, for up to three candles. The 25 points come "
              "from the example; a larger target was mentioned without a number.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:35", "14:45"):
        L = _line(H, i, 1, 2, Q["tol"], 80, True)
        if L is None or L[1] != 2 or not P.rejection(H, i, L[0], 1, Q["tol"]): continue
        q, up = i, np.ceil(H.c[i] / 100) * 100; tag = "third touch"
        if 0 < up - H.c[i] <= 15:
            q = next((x for x in range(i + 1, min(i + 4, len(H.c))) if H.c[x] > up), None); tag = f"third touch and {up:.0f} crossed"
            if q is None: continue
        m = int(H.m[q])
        if m <= T("14:45"): out.append(I(D, 1, m, P.stop_by(D, 1, m, L[0] + L[3] * (q - i), least=10, most=Q["sl"]), pts=Q["tp"], tag=tag))
    return _order(out)


@strat("V458", "Morning call at a round-number support, Rs 8,000 stop, Rs 13,000 target (Daily Help Trading 2.0)", "buy",
       P=dict(strike="p250", side="call", maxn=1, t0="09:20", t1="10:15", sl=30.8, tp=50.0),
       notes="In the first hour NIFTY falls to a round hundred level and a green 5-minute candle closes back above it: a call of about Rs 250 is bought. Stop 30.8 points of premium, "
             "target 50 points (Rs 8,000 and Rs 13,000 on 4 lots of 65). The stop is not moved: it is the one or the other, or the end of the day. Only calls, one trade a day.",
       filled="The reversal was judged by eye: here a candle that touches the level and closes green above it (or leaves a long wick below). The 500 level of the video becomes any round "
              "hundred. The strike follows the price the trader paid, Rs 253. The 5-minute chart is ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "10:15"):
        lv = np.floor(H.c[i] / 100) * 100
        if P.rejection(H, i, lv, 1): out.append(I(D, 1, int(H.m[i]), pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=f"support {lv:.0f}"))
    return out


@strat("V464-1", "Rejected at resistance, put on the 9 EMA touch (Saroj Luhura; Sensex rule on NIFTY)", "buy",
       P=dict(days="no_exp", maxn=1, t0="11:00", t1="14:45", near=12.0, move=.35, sl=60 / SX, tp=120 / SX, steps=((60 / SX, -35 / SX),)), manage=_steps,
       notes="5-minute NIFTY from 11:00. The market has climbed all morning into a resistance; at least three candles of the last six reach it and none closes above it. When a candle then "
             "comes down to the 9 EMA, the ATM put is bought. Stop 19 points of premium, target 37.5 points; once the trade is up as much as it risks, the stop is raised to a loss of 11 "
             "points. The mirror after a fall into a support buys the call. Not on the expiry day, one trade a day.",
       filled="Taught on Sensex with 60 points of stop and 100, then 120 points of target; Sensex stands at about 3.2 times NIFTY, so the points are divided by that. The level was "
              "chosen by eye: here a support or resistance of the last days or a round hundred. 'Climbed all morning' is a move of at least 0.35% from the day's low. The start at 11:00 and "
              "the mirror on the call side are ours.")
def _(D, Q):
    H = P.hist(D, 5); e = H.ind("ema", 9); out = []; a = H.off
    for i in H.today("11:00", "14:45"):
        m = int(H.m[i])
        for s in (1, -1):
            lo, hi = (H.l, H.h) if s < 0 else (-H.h, -H.l); v, w, c = -s * e[i], -s * e[i - 1], -s * H.c
            if not (lo[i] <= v and lo[i - 1] > w): continue
            t = max(a, i - 6) + int(np.nanargmax(hi[max(a, i - 6):i])); low = float(np.nanmin(lo[a:t + 1]))
            if hi[t] < np.nanmax(hi[a:i]) - Q["near"] or 100 * (hi[t] - low) / abs(low) < Q["move"]: continue
            for lv in _sr(D, m, own=False):
                z = -s * lv; w6 = slice(i - 6, i)
                if (hi[w6] >= z - Q["near"]).sum() >= 3 and (c[max(a, i - 12):i + 1] <= z).all():
                    out.append(I(D, s, m, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=f"rejected at {lv:.0f}, 9 EMA")); break
    return out


@strat("V464-2", "Small support, limit order for a Rs 130 option, 10-point stop (Saroj Luhura)", "buy",
       P=dict(strike="sig", maxn=2, t0="12:00", t1="14:45", sl=10.0, tp=25.6, wait=10),
       notes="3-minute NIFTY in the afternoon. In the direction of the market a small candle takes support at the last low: a limit order for a call of about Rs 130 is placed at its price "
             "of that moment. It is bought when the premium comes back to that price within 10 minutes. Stop 10 points of premium, target 25.6 points (Rs 25,000 on 975 options), no trailing. "
             "The mirror at a small resistance in a falling market buys the put.",
       filled="The support was judged by eye: here the last turning low of the day or a usual support level, touched within 4 points by a candle smaller than the average. The "
              "trader's 'upside view' is NIFTY above its 15-minute 20 EMA. The video shows it on an expiry day; it runs on all days. The 3-minute chart, the 10 minutes of waiting and the put "
              "side are ours.")
def _(D, Q):
    H = P.hist(D, 3); out = []; busy = -1
    for i in H.today("12:00", "14:40"):
        m = int(H.m[i]); s = P.view(D, m)
        if m <= busy or not s or P.body(H, i) > .5 * H.atr(i - 1): continue
        L = [p for _, p in P.last_swings(H, i - 1, -s, 1, 2, today=True)] + _sr(D, m); x = H.l[i] if s > 0 else H.h[i]
        if not any(abs(x - p) <= 4 and s * (H.c[i] - p) > 0 for p in L): continue
        K = D.by_premium(s, m, 130, 0, 100, 165)
        if K is None: continue
        o = D.opt(s, K, 0); px = float(o["cf"][m]); f = np.flatnonzero(o["c"][m + 1:m + 1 + Q["wait"]] <= px)
        if len(f): busy = m + 1 + int(f[0]); out.append(opt_intent(s, busy, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag="limit order at the small support"))
    return _order(out)


@strat("V466", "Puts after the opening rejection, when Bank Nifty falls too (Intraday Hunter)", "buy",
       P=dict(side="put", maxn=1, t0="09:20", t1="10:15", rr_t=2.0),
       notes="The daily trend is up. NIFTY first tries higher after the open, is rejected, and trades under its open and under yesterday's close. The trader waits until Bank Nifty is under its open as "
             "well: at the first 5-minute candle on which both have turned down, the ATM put is bought. The stop lies above the high of the day, 10 to 40 NIFTY points away; the "
             "target is twice that. One trade a day, only puts.",
       filled="The trader buys puts on Bank Nifty, Sensex and NIFTY together; only NIFTY options are recorded and Sensex has no data, so NIFTY's put stands for all three and Bank Nifty is the "
              "condition. No stop and no target number are given: both are ours, a quick profit as the trader wants. 'Strongly positive' is yesterday's close above the 20-day average. "
              "The hour after the open is our window.")
def _(D, Q):
    if P.day_view(D) < 0: return []
    H = P.hist(D, 5); a = H.off
    for i in H.today("09:20", "10:15"):
        m = int(H.m[i]); B = _bank(D, H, i); hi = float(np.nanmax(H.h[a:i + 1]))
        if H.c[i] < min(D.open, D.PC) and P.color(H, i) < 0 and hi >= D.open * 1.0003 and (B is None or B[3][-1] < B[0][0]):
            return [I(D, -1, m, P.stop_by(D, -1, m, hi), rr=Q["rr_t"], tag="all turn down")]
    return []


@strat("V467", "Puts after an opening cover and rejection, with a loss limit (Intraday Hunter)", "buy",
       P=dict(side="put", maxn=1, t0="09:20", t1="10:15", hold=90, tgt=.0045),
       notes="Yesterday NIFTY rose first and was then sold: it closed in the lower half of its range. Today it opens with a small rise and is rejected: the first red 5-minute "
             "candle that closes under the open, with Bank Nifty under its open too, buys the ATM put. The loss limit is a NIFTY stop above the day's high, 10 to 40 points away. The "
             "target is 0.45% of NIFTY, about 110 points; the trade is closed after 90 minutes at the latest. One trade a day.",
       filled="The amount of the loss limit is not said: the stop is ours. 'About 240 to 250' as target is unclear in the captions; it is read as Bank Nifty points, which is 0.45%. "
              "'Not sitting on the trade for long' became 90 minutes. The puts on three indices are one NIFTY put here, as only NIFTY options are recorded.")
def _(D, Q):
    r = D.PH - D.PL
    if not r > 0 or not (D.PH - D.PO > .25 * r and D.PC < D.PL + .5 * r): return []
    H = P.hist(D, 5); a = H.off
    for i in H.today("09:20", "10:15"):
        m = int(H.m[i]); B = _bank(D, H, i); hi = float(np.nanmax(H.h[a:i + 1]))
        if P.color(H, i) < 0 and H.c[i] < D.open and hi >= D.open * 1.0003 and (B is None or B[3][-1] < B[0][0]):
            return [I(D, -1, m, P.stop_by(D, -1, m, hi), pts=Q["tgt"] * float(D.Cf[m]), tag="cover rejected")]
    return []


@strat("V489", "Flat open that keeps rising: calls while the momentum lasts (Intraday Hunter)", "buy",
       P=dict(side="call", maxn=1, t0="09:20", t1="10:00", flat=.2, start=10.0, share=.5), manage=_giveback,
       notes="NIFTY opens flat (within 0.2% of yesterday's close) after a day that closed higher than it opened. As soon as a green 5-minute candle leaves NIFTY and Bank Nifty above their open, "
             "above yesterday's close and at the high of the day, the ATM call is bought. It is held while the momentum goes on: once it was 10 points up it is sold when half "
             "of the best profit is lost again. The stop lies under the day's low, 10 to 40 NIFTY points away. One trade a day, only calls.",
       filled="The trader buys calls on Bank Nifty, Sensex and NIFTY; only NIFTY options are recorded. No stop is given: ours is the day's low. 'Gives back a large part of the profit' is "
              "half of it, once 10 points were made. Yesterday's rising day stands for 'the sell trade lost the day before'. Momentum, the first 45 minutes and the ATM strike are our reading.")
def _(D, Q):
    if not abs(D.gap) <= Q["flat"] or not D.PC > D.PO: return []
    H = P.hist(D, 5); a = H.off
    for i in H.today("09:20", "10:00"):
        m = int(H.m[i]); B = _bank(D, H, i)
        if P.color(H, i) > 0 and H.c[i] > max(D.open, D.PC) and (i == a or H.c[i] > np.nanmax(H.c[a:i])) and (B is None or B[3][-1] > max(B[0][0], B[4])):
            return [I(D, 1, m, P.stop_by(D, 1, m, float(np.nanmin(H.l[a:i + 1]))), tag="all rise together")]
    return []


@strat("V490-4", "Follow the fall: puts until the day's low is taken (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(side="put", maxn=3, t0="09:30", t1="14:45", sl=35 / SX, tp1=50 / SX, tp2=100 / SX),
       notes="5-minute NIFTY in a falling market: price is under the day's open and its 15-minute 20 EMA, and the low of the day still waits below. A red candle that closes under the low of the "
             "candle before it buys the ATM put, as long as the market is not in a narrow range. Stop 11 points of premium; half is sold 15.6 points up, the other half rides to 31 points. "
             "No calls. Up to three trades a day.",
       filled="The video gives no exact entry: the red candle under the last low is ours, as are the 5-minute chart and the ATM strike. Taught on Sensex with a stop of 30 to 40 points and "
              "25 to 50 or 100 points of profit: the points are divided by 3.2, the ratio of the two indices. 'Very dirty range' is read as six candles inside 2.5 average candles.")
def _(D, Q):
    H = P.hist(D, 5); out = []; a = H.off
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i]); c = H.c[i]
        if i - a < 2 or not (P.color(H, i) < 0 and c < H.l[i - 1] and c < D.open): continue
        if not c > np.nanmin(H.l[a:i]) + 3 or P.box(H, i) is not None or P.view(D, m) >= 0: continue
        K = D.atm(m); p = P.prem(D, -1, K, m)
        if p > Q["sl"] + 3: out.append(I(D, -1, m, K=K, pstop_pts=Q["sl"], ptgt_pts=Q["tp1"], ptgt2=p + Q["tp2"], tag="towards the day's low"))
    return out


@strat("V490-5", "Put bought at its own fair value gap (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", side="put", maxn=2, t0="09:30", t1="14:45", under=3.0, most=40 / SX, away=8.0),
       notes="3-minute chart of the ATM put. The put has run up and left a fair value gap; when its price falls back into that box for the first time, it is bought. The stop is 3 points "
             "under the box and at most 12.5 points away, the target twice the risk. If the price turns before it reaches the box there is no trade; it is never chased. Only puts, two "
             "trades a day.",
       filled="The box was drawn by hand: here the space between the first and the third of three candles, after which the put ran at least 8 points higher. The video has no "
              "target: twice the risk. Its risk of 40 points on a Sensex put is 12.5 points on NIFTY (divided by 3.2). The chart (3 minutes), the ATM strike, chosen again at 9:30, 10:30, 12:00 and 13:30, "
              "and two trades a day are ours.")
def _(D, Q):
    out = []
    for s, K, a, b in _contracts(D, None, at=("09:30", "10:30", "12:00", "13:30"), sides=(-1,)):
        X = _ch(D, s, K, 3); used = set(); o = D.opt(s, K, 0)
        for m in range(a + 1, min(b, D.upto) + 1):
            c = float(o["c"][m]); i = P.at(X, m - 1)
            if not np.isfinite(c): continue
            for lo, hi, q in P.gaps(X, i, 1, 80):
                if q in used or c > hi or i <= q: continue
                used.add(q)
                if c <= lo or hi - lo < 1 or not np.nanmax(X.h[q:i + 1]) >= hi + Q["away"]: continue
                st = max(lo - Q["under"], c - Q["most"]); r = c - st; out.append(opt_intent(s, m, K, 0, stop=st, tgt=c + 2 * r, tag=f"gap {lo:.0f} to {hi:.0f}")); break
    return _order(out)


@strat("V490-6", "Put pulled back, NIFTY rejected at resistance (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", side="put", maxn=2, t0="09:45", t1="14:45", sl=40 / SX, tp1=100 / SX, tp2=145 / SX, run=25.0, steps=((100 / SX, 0.0),)), manage=_steps,
       notes="The ATM put has made a big run today and has since given back between half and 80% of it. When NIFTY is rejected at a resistance or a fair value gap above it, with a red "
             "5-minute candle, the put is bought in that zone. Stop 12.5 points of premium. Half is sold 31 points up and the stop goes to cost; the rest aims at 45 points. If a "
             "5-minute candle closes above the resistance, the put is sold at once. Only puts, two trades a day.",
       filled="How the zone was drawn is not said: here 50 to 80% of the put's own run of the day, which must be at least 25 points. The points of the Sensex example (stop 40, half booked "
              "near 100, last target about 145) are divided by 3.2. The resistance is a usual level of the last days or an open gap. The 5-minute chart and the ATM strike are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; a = H.off
    for i in H.today("09:45", "14:45"):
        m = int(H.m[i])
        if P.color(H, i) >= 0: continue
        L = [lv for lv in _sr(D, m) + [g[0] for g in P.gaps(H, i, -1)] if P.rejection(H, i, lv, -1, 3)]
        if not L: continue
        K = D.atm(m); o = D.opt(-1, K, 0)
        if o is None: continue
        c = o["cf"][:m + 1]; w = np.where(np.isfinite(c), c, -1); t = int(np.argmax(w)); lo = float(np.nanmin(c[:t + 1])) if w[t] > 0 else NAN; run = w[t] - lo
        if not run >= Q["run"] or not w[t] - .8 * run <= c[m] <= w[t] - .5 * run: continue
        with np.errstate(invalid="ignore"): ex = sig_from(D, 5, D.bars(5).c > max(L) + 1)
        p = float(c[m]); out.append(opt_intent(-1, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp1"], ptgt2=p + Q["tp2"], sig=ex, tag=f"put pulled back, NIFTY rejected at {max(L):.0f}"))
    return out


# ------------------------------------------------------------------------------------------------------ V493 .. V508-3
@strat("V493", "Puts on a gap down against buyers left holding (Intraday Hunter)", "buy",
       P=dict(side="put", maxn=1, t0="09:20", t1="10:15", gap=.15, start=10.0, share=.5), manage=_giveback,
       notes="Yesterday the market climbed from about 11:30 to the close, so buyers are still holding. Today it opens at least 0.15% lower and a first attempt to rise is rejected: when a red "
             "5-minute candle leaves both NIFTY and Bank Nifty under their open, the ATM put is bought. It is held while the fall goes on: once it was 10 points up it is sold when "
             "half of the best profit is lost again. The stop lies above the day's high, 10 to 40 NIFTY points away. One trade a day, only puts. The conditions meet only now and then.",
       filled="The trader buys puts on Bank Nifty, Sensex and NIFTY, most on Bank Nifty; only NIFTY options are recorded, so Bank Nifty's fall is the condition. The gap size, the stop and the "
              "'half of the best profit' are ours: no number is given. That the market stood near its all-time high that day is not asked for. The hour after the open is our window.")
def _(D, Q):
    if not D.gap <= -Q["gap"]: return []
    y = D.prev_minutes(1)[:, 3]; y = y[T("11:30"):T("11:45")]
    if not np.isfinite(y).any() or not D.PC > np.nanmean(y): return []
    H = P.hist(D, 5); a = H.off
    for i in H.today("09:20", "10:15"):
        m = int(H.m[i]); B = _bank(D, H, i)
        if P.color(H, i) < 0 and H.c[i] < D.open and (B is None or B[3][-1] < B[0][0]):
            return [I(D, -1, m, P.stop_by(D, -1, m, float(np.nanmax(H.h[a:i + 1]))), tag="gap down goes on")]
    return []


@strat("V494", "Puts on a flat open under yesterday's close (Intraday Hunter)", "buy",
       P=dict(side="put", maxn=1, t0="09:24", t1="09:45", hi=.1, lo=-.5, quiet=.5, tp=32.0),
       notes="The larger trend is up and NIFTY opens flat or a little lower (from 0.5% under to 0.1% above yesterday's close) without a big move either way. The trader waits the first ten minutes: "
             "if NIFTY and Bank Nifty are then not above yesterday's close, the ATM put is bought, at the latest at 9:45. The target is 32 points of premium, so a sharp fall is sold at "
             "once. The trade is wrong when NIFTY rises above yesterday's close: the stop lies there, 10 to 40 points away. One trade a day, only puts. In a falling market it does not trade.",
       filled="The larger trend is yesterday's close above the 20-day average. 'No big momentum' is a day's range under 0.5% so far. The target of about Rs 2,30,000 on Bank Nifty, Sensex and "
              "NIFTY together (1,170, 900 and 1,430 options), measured by the size of the indices, is about 32 points of a NIFTY option. The puts on three indices are one NIFTY put here; "
              "the extra quantity on the index that expires is left out.")
def _(D, Q):
    if not Q["lo"] <= D.gap <= Q["hi"] or P.day_view(D) < 0: return []
    H = P.hist(D, 5)
    for i in H.today("09:24", "09:45"):
        m = int(H.m[i]); B = _bank(D, H, i); h, l = P.so_far(D, m)
        if H.c[i] < D.PC and h - l <= Q["quiet"] / 100 * D.PC and (B is None or B[3][-1] < B[4]):
            return [I(D, -1, m, P.stop_by(D, -1, m, D.PC), ptgt_pts=Q["tp"], tag="under yesterday's close")]
    return []


def _hundred(D, s, m):
    """the in-the-money strike that is a round hundred, 25 to 125 points in"""
    c = float(D.Cf[m]); K = int(np.floor((c - 25) / 100) * 100 if s > 0 else np.ceil((c + 25) / 100) * 100); return K if D.quoted(s, K, m) and D.opt(s, K, 0) is not None else None


@strat("V495", "Buy at the bottom of the option's channel, sell at its top (The Trade Square)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:45", t1="14:45", near=.35, wide=10.0),
       notes="5-minute chart of the in-the-money option with a round-hundred strike. Its highs and its lows run in a channel. When the price touches the lower part of it and a green candle closes "
             "there, the option is bought. Stop just under the last turning low; the way to the channel's top must be at least twice the risk. Half is sold at the top, the rest is "
             "held for more with the same stop. Up to three trades a day.",
       filled="The channel was drawn by hand: here the lines through the last two turning highs and the last two turning lows, when both run at nearly the same slope and are at least 10 points apart. 'Near "
              "the bottom' is the lower third. The trader adds 10 lots at a time; here it is one order of two lots. The micro trend-line break and the 5-minute average have no details "
              "and are left out. The trader showed calls only: the same is done with the put.")
def _(D, Q):
    out = []; H5 = P.hist(D, 5); con = {}
    for t in ("09:45", "10:45", "11:45", "12:45", "13:45"):
        q = T(t) - 1
        if q <= D.upto and np.isfinite(D.Cf[q]):
            for s in (1, -1):
                K = _hundred(D, s, q)
                if K is not None: con.setdefault((s, K), []).append(q)
    for (s, K), qs in con.items():
        X = _ch(D, s, K, 5)
        for i in range(X.off + 5, len(X.c)):
            m = int(X.m[i])
            if m > T("14:45") or not any(q < m <= q + 60 for q in qs) or not X.c[i] > X.o[i]: continue
            u, d = P.trendline(X, i, 1, 2), P.trendline(X, i, -1, 2)
            if u is None or d is None: continue
            w = u[0] - d[0]; c = float(X.c[i])
            if not w >= Q["wide"] or abs(u[1] - d[1]) * 12 > .5 * w or not X.l[i] <= d[0] + Q["near"] * w or not d[0] < c < u[0]: continue
            low = P.last_swings(X, i, -1, 1, 2)[0][1]; low = min(low, float(X.l[i])); st = max(low - 1, .05)
            if c - st >= 3 and u[0] - c >= 2 * (c - st): out.append(opt_intent(s, m, K, 0, stop=st, tgt=float(u[0]), ptgt2=None, tag="bottom of the channel"))
    return _order(out)


@strat("V497", "Volume imbalance, quiet base, third move (Ravindra Rokde; stock rule on NIFTY)", "buy",
       P=dict(expiry="next", maxn=1, t0="10:30", t1="14:45", vol=1.8, rr_t=4.0, n=6),
       notes="5-minute NIFTY. First a strong candle comes with at least 1.8 times the usual option volume of the day: the big players' move. Then price goes quiet: six candles in a narrow "
             "range with smaller volume, which give back less than half of the move. A candle that closes out of this base in the direction of the first move buys next week's ATM option on that side. Stop "
             "at the other side of the base, target four times the risk; held up to 5 sessions.",
       filled="Taught on daily charts of shares that jump 20 to 40% on 100 times their usual volume. Neither shares nor such jumps exist for NIFTY, so the same three steps are read on its 5-minute "
              "chart, with the option volume near the money as volume. The trigger (a close out of the base) and the stop (its other side, 15 to 60 points away) are not in the video. Of its 1:4 to "
              "1:10 the nearest is used. The 1% risk rule becomes one lot.")
def _(D, Q):
    H = P.hist(D, 5); v = P.vol_bars(D, 5); a = H.off; n = Q["n"]; bars = []
    for i in H.today("09:45", "14:45"):
        j = i - a
        if j >= 6 and v[j] >= Q["vol"] * v[3:j].mean() > 0 and P.strong(H, i): bars.append((i, P.strong(H, i)))
        if H.m[i] < T("10:30"): continue
        for q, s in reversed(bars):
            if not n < i - q <= 36 or s * (H.c[i] - H.c[q]) < -.5 * P.rng(H, q): continue
            b = P.box(H, i, n, 2.5); hl = (H.h, H.l) if s > 0 else (-H.l, -H.h)
            if b is None: continue
            top, bot = b if s > 0 else (-b[1], -b[0]); w = float(np.nanmin(hl[1][max(q - 3, a):q + 1])); peak = float(np.nanmax(hl[0][q:i]))
            if s * H.c[i] > top and bot >= peak - .5 * (peak - w) and v[j - n:j].mean() < .7 * v[q - a]:
                m = int(H.m[i]); return [I(D, s, m, P.stop_by(D, s, m, s * bot, least=15, most=60), rr=Q["rr_t"], carry=5, tag="out of the quiet base")]
    return []


@strat("V507-1", "Option breakout close, buy above the follow-up candle (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="12:30", base=15, width=15.0, big=22.0, first=10.0, steps=((10.0, 0.0),)), manage=_steps,
       notes="1-minute chart of the call and of the put that cost about Rs 150, in the morning. The premium has moved sideways for 15 minutes; a strong candle closes above that range. The next candle "
             "must stay above it, and the option is bought only when the price passes the high of this follow-up candle. Stop at the base of the breakout, 10 to 22 points. One lot is sold 10 "
             "points up and the stop goes to cost; the other aims at the next zone, at least 1:2, and is sold when a candle closes under the last three. Up to three trades a day.",
       filled="The zones were drawn by hand: here the range of the last 15 minutes, at most 15 points wide, and turning highs of the option's 5-minute chart as targets. 'Strong' is 1.5 times the "
              "usual candle. The order waits five minutes. The follow-up candle is the very next one. The recorder has one price a minute, so the trail uses three candles instead of one. The video "
              "shows an expiry morning; it runs on all days.")
def _(D, Q):
    out = []; n = Q["base"]
    for s, K, a, b in _contracts(D, at=("09:20", "10:30"), end="12:30"):
        X, Z = _ch(D, s, K, 1), _ch(D, s, K, 5); av = _avg(X); o, h, l, c = X.o, X.h, X.l, X.c; last = -1
        for q in range(X.off + max(a + 1, n), min(X.off + min(b, D.upto), len(c) - 1)):
            f = q + 1
            if q <= last or not (np.isfinite(c[q]) and np.isfinite(c[f])): continue
            top, low = np.nanmax(h[q - n:q]), np.nanmin(l[q - n:q])
            if top - low > Q["width"] or not c[q] > top or c[q] - o[q] < max(1.5 * av[q], 1.0) or not c[f] > top: continue
            m = int(X.m[f]); lv = round(float(h[f]) + .05, 2); st = min(float(low), lv - 10)
            if lv - st > Q["big"]: continue
            r = lv - st; g = _supply(Z, P.at(Z, m), lv + 2 * r); last = f + 5
            out.append(_two(X, f, s, K, m, lv, st, Q["first"], g if g == g else lv + 2 * r, f"follow-up above {top:.0f}", level=lv, until=m + 6))
    return _order(out)


@strat("V507-2", "Option zone pullback with a small stop (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", lo=6.0, hi=16.0, first=10.0, steps=((10.0, 0.0),)), manage=_steps,
       notes="1-minute chart of the call and of the put that cost about Rs 150. The premium has risen and comes back to a base or to an old resistance it had broken. The first green candle that closes "
             "there buys the option. The stop lies just under the zone; it must be 6 to 16 points away, otherwise there is no trade. One lot is sold 10 points up and the "
             "stop goes to cost; the other aims at the next zone and is sold when a candle closes under the last three. Up to three trades a day.",
       filled="The zones were marked by hand: here, on the option's 5-minute chart, small bases left by a strong candle and turning highs that were closed above. The next zone is the next turning high at "
              "least twice the risk away, or twice the risk when there is none. The second way in (a close above a resistance) is played by V507-1. The strike is chosen again four times a day.")
def _(D, Q):
    out = []
    for s, K, a, b in _contracts(D):
        X, Z = _ch(D, s, K, 1), _ch(D, s, K, 5)
        for i, m, lo, hi in _pulls(D, s, K, a, b, ("base", "flip")):
            c = float(X.c[i]); r = c - (lo - 1)
            if r > Q["hi"]: continue
            r = max(r, Q["lo"]); g = _supply(Z, P.at(Z, m), c + 2 * r); out.append(_two(X, i, s, K, m, c, c - r, Q["first"], g if g == g else c + 2 * r, f"back at {lo:.0f} to {hi:.0f}"))
    return _order(out)


@strat("V507-3", "Put reversal after a strong call move (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", side="put", maxn=2, t0="10:15", t1="12:30", sl=11.0, tp=44.0, up=.25, steps=((11.0, 0.0),)), manage=_steps,
       notes="Between 10:15 and 12:30, after NIFTY has climbed at least 0.25% from its low and the calls have stalled. A put of about Rs 125 is bought only when its own chart shows strength: a strong "
             "5-minute candle closes above the put's last turning high, or a pin bar at one of its zones is confirmed by the next candle. Stop 11 points. One lot is sold at the put's next zone, the "
             "other at 44 points; after 11 points of profit the stop goes to cost. Up to two trades a day.",
       filled="The marked levels are the turning highs and the demand zones of the put's 5-minute chart. The stop of 10 to 12 points is the trader's; 44 points is the way in both examples (151 to 195 and 103 "
              "to about 148). 'Stalled' is no new day's high in the last three candles. The first zone must be at least 11 points away, else it is set at 15 points. The "
              "trader showed an expiry day; it runs on all days.")
def _(D, Q):
    H = P.hist(D, 5); out = []; h0 = H.off
    for s, K, a, b in _contracts(D, 125.0, 95.0, 160.0, at=("10:15", "11:15"), end="12:30", sides=(-1,)):
        X = _ch(D, s, K, 5)
        for i in range(X.off + 3, len(X.c)):
            m = int(X.m[i])
            if m <= a or m > b or not np.isfinite(X.c[i]): continue
            j = P.at(H, m); t = h0 + int(np.nanargmax(H.h[h0:j + 1])); low = float(np.nanmin(H.l[h0:t + 1]))
            if H.h[t] < low * (1 + Q["up"] / 100) or j - t < 3: continue
            lv = P.bos(X, i, 1); why = None
            if lv is not None and P.strong(X, i, .5, .8) > 0: why = f"put closes above {lv:.0f}"
            elif P.pin(X, i - 1) > 0 and X.c[i] > X.h[i - 1] and any(X.l[i - 1] <= z[1] + 1 and X.c[i] > z[0] for z in _demand(X, i - 1, ("base", "gap", "flip"))): why = "pin bar at a zone, confirmed"
            if why:
                c = float(X.c[i]); g = _supply(X, i, c + 11); g = g if g == g and g < c + Q["tp"] else c + 15
                out.append(opt_intent(-1, m, K, 0, stop=c - Q["sl"], tgt=g, ptgt2=c + Q["tp"], tag=why))
    return _order(out)


@strat("V508-3", "Fibonacci level, 50 EMA and a price level together (The Chartistt; stock pick on NIFTY)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", near=.0012, rr_t=2.0),
       notes="15-minute NIFTY with the 50 and 200 EMA. The last five days' high and low give the Fibonacci levels (23.6, 38.2, 50, 61.8 and 78.6%). Where such a level, the 50 EMA and a support or resistance lie "
             "within 0.12% of each other, a candle that touches the spot and closes away from it is traded: upwards with the ATM call, downwards with the put. Stop beyond the level, 10 to 40 "
             "points, target twice the risk.",
       filled="The video only picks the share that stands on such a spot; it gives no entry, stop or target. Entry candle, stop, target and two trades a day are ours. The trader chooses among "
              "NIFTY shares; here NIFTY itself has to stand there. The averages are taken on the 15-minute candles shown. The trader gives the 200 EMA no job in the choice, so it has none here.")
def _(D, Q):
    H = P.hist(D, 15); e = H.ind("ema", 50); out = []
    for i in H.today("09:30", "14:45"):
        if not np.isfinite(e[i]): continue
        t, b = int(np.nanargmax(H.h[:i + 1])), int(np.nanargmin(H.l[:i + 1])); hi, lo = float(H.h[t]), float(H.l[b]); tol = Q["near"] * H.c[i]; m = int(H.m[i])
        F = [P.fib(lo, hi, x) if t > b else P.fib(hi, lo, x) for x in (.236, .382, .5, .618, .786)]; F = [f for f in F if abs(f - e[i]) <= tol]
        if not F: continue
        for s in (1, -1):
            L = [f for f in F if P.rejection(H, i, f, s, 3) and s * (H.c[i] - e[i]) > 0 and any(abs(x - f) <= tol for x in _sr(D, max(m - 15, 0)))]
            if L: out.append(I(D, s, m, P.stop_by(D, s, m, min(L) if s > 0 else max(L)), rr=Q["rr_t"], tag=f"Fibonacci {L[0]:.0f} and 50 EMA")); break
    return out


# ------------------------------------------------------------------------------------------------------ V518-1 .. V530-3
def _v518(D, Q, pos, m):
    """hourly: out after two red candles in a row under the 21 EMA; one more lot at the retest of the old high"""
    H = P.hist(D, 60, 25); i = P.at(H, m); x = pos.x
    if i < H.off + 0 or H.m[i] != m or i < 2: return None
    e = H.ind("ema", 21)
    if P.red(H, i) and P.red(H, i - 1) and H.c[i] < e[i] and H.c[i - 1] < e[i - 1]: return "two red candles under the 21 EMA"
    if "top" not in x: x["top"] = float(np.nanmax(H.h[max(i - 60, 0):i]))
    if x.get("over") and not x.get("added") and H.l[i] <= x["top"] * 1.0015 and H.c[i] > x["top"] and P.green(H, i):
        x["added"] = 1; n = pos.legs[0]["e"]; K = P.strike(D, 1, m, 0, n)
        if K is not None and m < 370: return [("open", 1, K, 1, n, 1)]
    if H.c[i] > x["top"]: x["over"] = 1
    return None


@strat("V518-1", "Base breakout, add at the retest, 21 EMA trail (Harsh; IPO rule on NIFTY)", "buy",
       P=dict(expiry="next", side="call", maxn=1, t0="10:14", t1="15:14", n=8, fell=.6), manage=_v518,
       notes="Hourly NIFTY, held for days. NIFTY has fallen at least 0.6% from an earlier high and then built a base of eight hours whose second half is tighter than its first. An hourly close above the "
             "base buys next week's ATM call. When price later closes above the old high, comes back to it and holds, a second call is added. Everything is sold after two red hourly "
             "candles in a row that close under the 21 EMA, after 5 sessions at the latest. If a breakout trade was left, an hourly close back above the 21 EMA buys again. Only calls.",
       filled="Taught on daily charts of newly listed shares; NIFTY's hourly chart stands in, and its earlier high takes the place of the listing price. The size of the base and the tightness are ours. There is no "
              "stop at the entry, as taught: the 21 EMA rule is the exit. The trader's limit of 10% on a share has no meaning for an option and is left out, and so is the choice of "
              "companies. The first lot is one option, the added one too.")
def _(D, Q):
    H = P.hist(D, 60, 25); e = H.ind("ema", 21); n = Q["n"]; R = lambda a, b: np.nanmax(H.h[a:b]) - np.nanmin(H.l[a:b])
    def out_of_base(i):
        if i - n - 10 < 0: return False
        top = np.nanmax(H.h[i - n:i]); old = np.nanmax(H.h[max(i - n - 40, 0):i - n])
        return H.c[i] > top >= H.c[i - 1] and old >= top * (1 + Q["fell"] / 100) and R(i - n // 2, i) < R(i - n, i - n // 2)
    for i in H.today("10:14", "15:14"):
        m = int(H.m[i])
        if out_of_base(i): return [I(D, 1, m, carry=5, tag="out of the base")]
        if P.cross(H.c, e, i) > 0 and any(out_of_base(x) for x in range(max(i - 21, 0), i - 2)): return [I(D, 1, m, carry=5, tag="21 EMA taken back")]
    return []


@strat("V521", "Range break of the first hour, 60 to 70 points (Ghanshyam Tech)", "buy",
       P=dict(maxn=2, t0="10:29", t1="14:45", tp=65.0, stay=4),
       notes="15-minute NIFTY. The first hour makes the range. A candle that closes below it buys the ATM put at once. Upwards the trader is careful: only when price has stayed above "
             "the range for four closes in a row (an hour) is the ATM call bought. The target is 65 NIFTY points. The stop lies back inside the range, 10 to 40 points away. At most one "
             "trade each way.",
       filled="The numbers of the video (17,855 and so on) belong to one day; the first hour's range takes their place. The video gives no stop and no instrument: the stop is ours, the trade "
              "is an ATM option of this week. The target is the middle of the 60 to 70 points the trader expects. Special levels for a gap down are left out.")
def _(D, Q):
    H = P.hist(D, 15); out = []; a = H.off; x = H.today("10:29", "14:45"); hi, lo = (float(np.nanmax(H.h[a:a + 4])), float(np.nanmin(H.l[a:a + 4]))) if len(x) else (NAN, NAN)
    dn = next((i for i in x if H.c[i] < lo), None); up = next((i for i in x if i - Q["stay"] >= a + 3 and (H.c[i - Q["stay"] + 1:i + 1] > hi).all()), None)
    if dn is not None: m = int(H.m[dn]); out.append(I(D, -1, m, P.stop_by(D, -1, m, min(float(H.h[dn]), hi)), pts=Q["tp"], tag="under the first hour"))
    if up is not None: m = int(H.m[up]); out.append(I(D, 1, m, P.stop_by(D, 1, m, hi), pts=Q["tp"], tag="an hour above the range"))
    return _order(out)


@strat("V523", "Trend line touched for the third or fourth time (Saroj Luhura)", "buy",
       P=dict(strike="p130", maxn=2, t0="09:35", t1="14:45", hold=60, tol=6.0),
       notes="5-minute NIFTY. A rising trend line has held two or three times; when price comes back to it again and closes above it, a call of about Rs 130 is bought. There is no fixed stop and no target: "
             "the call is sold as soon as a 5-minute candle closes under the line, or after an hour. The mirror at a falling line buys the put. Up to two trades a day.",
       filled="The line was drawn by hand: here it goes through confirmed turning lows of the last days, a touch is within 6 points and no candle has closed through it. The 5-minute chart, the close as "
              "'break' of the line and the put side are ours. The trader does not hold for long: that became one hour. The stop and the Rs 141 target "
              "were shown in the app and then cancelled, so they are not used.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:35", "14:45"):
        for s in (1, -1):
            L = _line(H, i, s, 2, Q["tol"], 90)
            if L is None or L[1] not in (2, 3) or not P.rejection(H, i, L[0], s, Q["tol"]): continue
            j = np.arange(H.off, len(H.c)); ln = L[0] + L[3] * (j - i)
            with np.errstate(invalid="ignore"): ex = sig_from(D, 5, (j > i) & (s * (H.c[H.off:] - ln) < 0))
            out.append(I(D, s, int(H.m[i]), sig=ex, tag=f"touch {L[1] + 1} of the trend line")); break
    return out


@strat("V524", "Pullback after a breakout, stop at its low, trailed, out by 3 pm (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=2, t0="12:00", t1="14:30", tx="15:00", look=12, wait=12, most=20.0),
       notes="3-minute chart of the ATM call and put, in the afternoon. The premium closes above its highest price of the last 36 minutes; this is not chased. The trader waits for a pullback towards "
             "that level and buys when a strong green candle closes there. Stop at the pullback's low, at most 20 points away. Nothing is booked before the profit is 1.5 times the "
             "risk; from then on the option is sold when a candle closes under the one before. Always out at 3 pm, up to two trades a day.",
       filled="A strong ('dominating') candle has a body of 60% and is at least 80% of the usual size; the pullback has to come within 4 points of the broken level or give back 40% of the rise. The chart (3 minutes), "
              "the strike (ATM, chosen at 12:00 and 13:15) and the longest wait (36 minutes) are ours. The 'bear zone' was not explained: it is read as the broken resistance.")
def _(D, Q):
    out = []; n = Q["look"]
    for s, K, a, b in _contracts(D, None, at=("12:00", "13:15"), end="14:30"):
        X = _ch(D, s, K, 3); used = -1
        for q in range(X.off + n + 1, len(X.c)):
            if q <= used or X.m[q] <= a or X.m[q] > b or not np.isfinite(X.c[q]): continue
            lv = float(np.nanmax(X.h[q - n:q])); base = float(np.nanmin(X.l[q - n:q]))
            if not X.c[q] > lv: continue
            for i in range(q + 1, min(q + 1 + Q["wait"], len(X.c))):
                if not np.isfinite(X.c[i]) or X.m[i] > b: break
                low = float(np.nanmin(X.l[q + 1:i + 1])); top = float(np.nanmax(X.h[q:i + 1])); c = float(X.c[i])
                if low < lv - 10: break
                if low <= max(lv + 4, top - .4 * (top - base)) and i > q + 1 and P.strong(X, i, .6, .8) > 0:
                    r = c - low + .5; used = i
                    if 4 <= r <= Q["most"]: out.append(opt_intent(s, int(X.m[i]), K, 0, stop=c - r, sig=_ctrail(X, i, c, 1.5 * r, 1), tag=f"pullback to {lv:.0f}"))
                    break
    return _order(out)


@strat("V530-1", "Option breakout, buy above the pullback candle (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", wait=10, most=12.0, first=20.0, steps=((10.0, 0.0),)), manage=_steps,
       notes="1-minute chart of the call and of the put that cost about Rs 150. A strong candle closes above a resistance zone of the option; it is not bought. The trader waits up to ten minutes for a "
             "pullback candle that holds the zone, and buys when the price passes that candle's high. Stop at its low, 7 to 12 points; wider stops are skipped. After 10 points of "
             "profit the stop goes to cost; one lot is sold 20 points up, the other at the next zone or when a candle closes under the last three. Up to three trades a day.",
       filled="The zones were marked by hand: here the turning highs of the option's 5-minute chart, yesterday's included. 'Strong' is 1.5 times the usual candle. A pullback candle closes lower than the one "
              "before. The recorder has one price a minute, so the smallest stop is 7 points, the top of the 5 to 7 the trader wants. When there is no zone above, twice the first target is used. The strike is chosen again four times a day.")
def _(D, Q):
    out = []
    for s, K, a, b in _contracts(D):
        X, Z = _ch(D, s, K, 1), _ch(D, s, K, 5); av = _avg(X); o, h, l, c = X.o, X.h, X.l, X.c; last = -1; S = [(p, kn) for _, p, q, kn in P.swings(Z, 2) if q > 0]
        with np.errstate(invalid="ignore"): F = np.flatnonzero(c - o >= np.maximum(1.5 * av, 1.5))
        for q in F[(F > X.off + a) & (F <= X.off + b)]:
            q = int(q); j = P.at(Z, int(X.m[q]) - 1)
            if q <= last: continue
            lv = max((p for p, kn in S if kn <= j and o[q] <= p < c[q]), default=None)
            if lv is None: continue
            f = next((x for x in range(q + 1, min(q + 1 + Q["wait"], len(c))) if np.isfinite(c[x]) and (c[x] < c[x - 1] or c[x] < lv - 3)), None)
            if f is None or c[f] < lv - 3: continue
            m = int(X.m[f]); up = round(float(h[f]) + .05, 2); r = max(up - float(l[f]) + .5, 7.0); last = f
            if r > Q["most"] or m > T("14:45"): continue
            g = _supply(Z, P.at(Z, m), up + 22); out.append(_two(X, f, s, K, m, up, up - r, Q["first"], g if g == g else up + 2 * Q["first"], f"follow-up above {lv:.0f}", level=up, until=m + 6))
    return _order(out)


@strat("V530-2", "Option zone pullback, one green candle, tiny stop (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", least=6.0, most=12.0, steps=((8.0, 0.0),)), manage=_steps,
       notes="1-minute chart of the call and of the put that cost about Rs 150. The premium was strong and comes back to a support zone. One green candle must form there; the option is bought when the "
             "price passes that candle's high. Stop under that candle and the zone, 6 to 12 points away, else no trade. After 8 points of profit the stop goes to cost; "
             "the option is sold at the next zone, or when a candle closes under the last three. A zone is used twice, not a third time. Calls only after a resistance of the call was broken. "
             "Up to three trades a day.",
       filled="The zones were marked by eye: here, on the option's 5-minute chart, bases left by a strong candle, fair value gaps, order blocks and old resistance. The next zone is the next turning high at "
              "least as far away as the stop, or twice the risk when there is none. The buy order waits three minutes. The strike is chosen again four times a day.")
def _(D, Q):
    out = []
    for s, K, a, b in _contracts(D):
        X, Z = _ch(D, s, K, 1), _ch(D, s, K, 5)
        for i, m, lo, hi in _pulls(D, s, K, a, b, ("base", "gap", "block", "flip"), uses=2):
            j = P.at(Z, m); up = round(float(X.h[i]) + .05, 2); r = max(up - min(float(np.nanmin(X.l[i - 1:i + 1])), lo) + .5, Q["least"])
            if r > Q["most"] or (s > 0 and not any(X.off and Z.off <= q <= j for _, _, q, _ in _flips(Z))): continue
            g = _supply(Z, j, up + r); out.append(buy_stop_intent(s, m, K, 0, up, m + 4, stop=up - r, tgt=g if g == g else up + 2 * r, sig=_ctrail(X, i, up, 8.0), tag=f"green candle at {lo:.0f} to {hi:.0f}"))
    return _order(out)


@strat("V530-3", "Option range: buy near its low, sell at its high (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=2, t0="10:20", t1="14:45", lo=15.0, hi=45.0, under=3.0, most=8.0), manage=_half,
       notes="Read on the call and the put that cost about Rs 150. Both have moved sideways for an hour. When one of them falls to the low of its range and a green 1-minute candle forms there, it is "
             "bought. Stop 3 points under the range, at most 8 points; one lot is sold when the profit equals the stop, and the stop then goes to cost; the other aims at the range high. "
             "Nothing is bought in the middle or at the top. Up to two trades a day.",
       filled="The range was marked by eye: here the last 60 minutes, 15 to 45 points high, with the price ending not far from where it started (less than half the range). 'Near the low' is the "
              "lowest fifth. The second way (a breakout from a small base at the top) is played by the breakout strategies of the same trader. Two trades a day are ours.")
def _(D, Q):
    out = []; ct = _contracts(D, at=("10:20", "11:30", "13:00")); R = {}
    def rng(X, i):
        w = slice(i - 60, i)
        if i - 60 < X.off: return None
        hi, lo = np.nanmax(X.h[w]), np.nanmin(X.l[w]); g = hi - lo; c = X.c[w]; c = c[np.isfinite(c)]
        return (hi, lo) if len(c) > 30 and abs(c[-1] - c[0]) <= .5 * g else None
    for s, K, a, b in ct:
        X = _ch(D, s, K, 1); o2 = next(((x[0], x[1]) for x in ct if x[0] == -s and x[2] == a), None); Y = _ch(D, *o2, 1) if o2 else None; last = -99
        with np.errstate(invalid="ignore"): F = np.flatnonzero(X.c > X.o)
        for i in F[(F > X.off + a) & (F <= X.off + b)]:
            i = int(i); r = rng(X, i) if i - last >= 15 else None
            if r is None or not Q["lo"] <= r[0] - r[1] <= Q["hi"]: continue
            hi, lo = r; c = float(X.c[i])
            if np.nanmin(X.l[i - 1:i + 1]) > lo + .2 * (hi - lo) or np.nanmin(X.l[i - 1:i + 1]) < lo - 2 or not lo < c <= lo + .35 * (hi - lo): continue
            risk = max(min(c - lo + Q["under"], Q["most"]), 4.0)
            if hi - c < 1.5 * risk or (Y is not None and rng(Y, Y.off + i - X.off) is None): continue
            last = i; out.append(opt_intent(s, int(X.m[i]), K, 0, stop=c - risk, tgt=c + risk, ptgt2=float(hi), tag=f"range {lo:.0f} to {hi:.0f}"))
    return _order(out)


# ------------------------------------------------------------------------------------------------------ V532 .. V545
@strat("V532", "Pullback to the Fibonacci middle at a round level, 10-point stop (Learn With Mishan)", "buy",
       P=dict(maxn=2, t0="10:00", t1="14:45", move=50.0, near=12.0, sl=10.0, tp=20.0),
       notes="From 10:00, after a big fall that broke round levels. The last swing down on 5-minute NIFTY is measured: where its 50% or 70% pullback and a round 50 level lie within 12 points of each "
             "other, and the put's own price has given back about the same share of its run, the ATM put is bought at the first touch, without waiting for a candle. Stop 10 NIFTY points, target 20. The "
             "mirror after a big rise buys the call. Up to two trades a day.",
       filled="'Big fall' and the valid swing were judged by eye: here the last confirmed swing of the day, at least 50 points long and going beyond a round 50 level, on a day that is down from its open. "
              "The share given back by the premium may differ by 20%. Of the targets spoken (20 live, 30 for the second trade, 40 in the explanation) the 20 is used; points are taken as "
              "NIFTY points. The ATM strike and the call side are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; used = set()
    for i in H.today("09:54", "14:40"):
        g = P.leg(H, i, 2)
        if g is None or g[3] < H.off or abs(g[1] - g[0]) < Q["move"]: continue
        a, b, s, t = g; e = int(H.m[i]); mt = int(H.m[t]); f0 = next((x for x, p, q, kn in reversed(P.swings(H, 2)) if x < t and q == -s and p == a), None)
        if f0 is None or f0 < H.off or s * (b - D.open) <= 0 or np.floor(a / 50) == np.floor(b / 50): continue
        x = D.L if s > 0 else D.H; w = x[mt + 1:e + 1]; ext = D.H if s > 0 else D.L
        for fr in (.5, .7):
            lv = P.fib(a, b, fr)
            if abs(lv - round(lv / 50) * 50) > Q["near"] or (t, fr) in used: continue
            with np.errstate(invalid="ignore"):
                if (s * (w - lv) <= 0).any(): used.add((t, fr)); continue
                n = np.flatnonzero(s * (x[e + 1:e + 6] - lv) <= 0)
            if not len(n): continue
            m = e + 1 + int(n[0]); used.add((t, fr))
            if m < T("10:00") or m > T("14:45") or not s * (D.Cf[m] - (lv - s * Q["sl"])) >= 3 or not s * (lv + s * Q["tp"] - D.Cf[m]) > 1: continue
            o = D.opt(s, D.atm(m), 0)
            if o is None: continue
            p0, p1 = o["cf"][int(H.m[f0])], o["cf"][mt]
            if not p1 > p0 or not abs((p1 - o["cf"][m]) / (p1 - p0) - fr) <= .2: continue
            out.append(I(D, s, m, lv - s * Q["sl"], pts=Q["tp"], ref=lv, tag=f"{100 * fr:.0f}% pullback at {round(lv / 50) * 50:.0f}"))
    return _order(out)


@strat("V536-1", "Black-line close after a fair value gap tap (TRADING CAFE INDIA; Sensex rule on NIFTY)", "buy",
       P=dict(maxn=4, t0="09:30", t1="14:45", most=100 / SX, least=46 / SX, usual=70 / SX, tp1=30 / SX, tp3=100 / SX, steps=((60 / SX, 0.0),)), manage=_steps,
       notes="The day's first 15-minute candle gives the direction. NIFTY then has to take the stops beyond a turning point or yesterday's high or low, or come back into a 15-minute fair value gap. "
             "When a 5-minute candle afterwards closes above the black line (the last turning high before), the ATM call is bought; the mirror buys the put. The stop is on NIFTY beyond the last low, 14 "
             "to 22 points; a trade that needs more than 31 is skipped. Half is sold 9 points of premium up, the stop goes to cost at 19 points, the rest is sold at 31. Up to four trades a day.",
       filled="The line and the range were drawn by hand: here the last confirmed turning point on 5-minute candles, broken within an hour after the tap. All points are Sensex points of the video "
              "divided by 3.2 (stop 46 to 70, never 100; targets of about 30, 60 and 100). The levels from the standard deviation tool, news times and 'the premium does not follow' are left out.")
def _(D, Q):
    H, F = P.hist(D, 5), P.hist(D, 15); out = []; a = F.off
    if not np.isfinite(F.c[a]): return []
    s = P.color(F, a); used = set(); ev = -99
    if not s: return []
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i]); j = P.at(F, m - 5); low = H.l[i] if s > 0 else H.h[i]
        if P.sweep(H, i, s) is not None or P.sweep(H, i, s, level=D.PL if s > 0 else D.PH) is not None or any(
                q < j + 1 and (low <= hi if s > 0 else low >= lo) for lo, hi, q in P.gaps(F, j, s, 26)): ev = i
        if i - ev > 12: continue
        lv = P.bos(H, i, s)
        if lv is None or lv in used: continue
        used.add(lv); L = P.last_swings(H, i, -s, 1, 1); c = float(D.Cf[m]); d = s * (c - L[0][1]) + 1 if L else NAN
        if not d <= Q["most"]: continue
        st = c - s * min(max(d, Q["least"]), Q["usual"]); p = P.prem(D, s, D.atm(m), m)
        if p == p: out.append(I(D, s, m, st, ptgt_pts=Q["tp1"], ptgt2=p + Q["tp3"], tag=f"close beyond the black line {lv:.0f}"))
    return out


@strat("V536-2", "Liquidity hunt, engulfing, change of structure, gap retest (TRADING CAFE INDIA; Sensex rule on NIFTY)", "buy",
       P=dict(maxn=2, t0="09:45", t1="14:45", rr_t=2.0),
       notes="5-minute NIFTY. Price takes the stops above a turning high and a red engulfing candle follows. Then a close under the last turning low changes the structure; this is not traded yet. Price comes "
             "back up into a fair value gap of the fall and makes a green candle there; when a candle closes under that green candle's low, the ATM put is bought. Stop above the pullback, 10 to 40 "
             "points, target twice the risk; once the trade has made its risk, the stop goes to cost. The mirror buys the call. Up to two trades a day.",
       filled="Stop and target are not stated: both are ours; the example made about 120 points of a Sensex put. The steps may be at most an hour apart and the last close must come within three candles. The gap is "
              "the space between the first and third of three candles, on the 5-minute chart. The doji before the engulfing candle and the 15-minute hammer are not asked for. The call side is the mirror.")
def _(D, Q):
    H = P.hist(D, 5); out = []; n = len(H.c); a = H.off
    for s in (1, -1):
        hi, lo = (H.h, H.l) if s < 0 else (-H.l, -H.h); c = -s * H.c; done = -1            # everything seen as the put side: hunt above, fall below
        for e in range(a + 1, n):
            if e <= done or not np.isfinite(H.c[e]) or P.engulf(H, e) != s: continue
            if not any(P.sweep(H, w, s) is not None or P.sweep(H, w, s, level=D.PL if s > 0 else D.PH) is not None or (len(L := P.last_swings(H, w - 1, -s, 1, 2)) and hi[w] > -s * L[0][1]) for w in range(max(e - 3, a), e + 1)): continue
            b = next((x for x in range(e, min(e + 13, n)) if np.isfinite(H.c[x]) and any(P.bos(H, x, s, k) is not None for k in (1, 2))), None)
            if b is None: continue
            for x in range(b + 1, min(b + 13, n)):
                if not np.isfinite(H.c[x]) or c[x] > np.nanmax(hi[max(e - 3, a):e + 1]): break
                if P.color(H, x) != -s or not any(q >= e - 1 and hi[x] >= (g0 if s < 0 else -g1) for g0, g1, q in P.gaps(H, x, s)): continue
                y = next((y for y in range(x + 1, min(x + 4, n)) if np.isfinite(H.c[y]) and c[y] < lo[x]), None)
                if y is None: continue
                m = int(H.m[y]); done = y
                if T("09:45") <= m <= T("14:45"): out.append(I(D, s, m, P.stop_by(D, s, m, -s * float(np.nanmax(hi[b + 1:y + 1]))), rr=Q["rr_t"], ibe=1.0, tag="gap retest after the change of structure"))
                break
    return _order(out)


@strat("V536-3", "Rejection at the 2.25 Fibonacci extension, continuation entry (TRADING CAFE INDIA; Sensex rule on NIFTY)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", ext=2.25, tol=5.0, rr_t=2.0),
       notes="5-minute NIFTY. The Fibonacci tool is drawn over the first swing away from a reversal point; 2.25 times that swing is a heavy resistance. Price reaches it and is rejected. The first fall is not traded: "
             "after a small pullback, a candle that closes under the low of the pullback buys the ATM put. Stop above the pullback, 10 to 40 points, target twice the risk. The mirror at a 2.25 "
             "extension of a fall buys the call.",
       filled="The video names only the level and 'continuation after the pullback'. How the tool is anchored is ours: a swing of 12 to 60 points from a confirmed turning point to the next one. The level "
              "counts when it is reached within 5 points and not closed beyond. The pullback must come within an hour. Stop, target, chart, strike and two trades a day are ours. Taught on Sensex.")
def _(D, Q):
    H = P.hist(D, 5); out = []; n = len(H.c); S = P.swings(H, 2); a0 = H.off
    for (ia, pa, qa, _), (ib, pb, qb, kb) in zip(S, S[1:]):
        if qa == qb or not 12 <= abs(pb - pa) <= 60 or ib < a0 - 40: continue
        s = -qb; lv = pa + Q["ext"] * (pb - pa); hi, lo = (H.h, H.l) if s < 0 else (-H.l, -H.h); c = -s * H.c; z = -s * lv; base = -s * pa
        t = None
        for x in range(kb + 1, min(kb + 60, n)):
            if not np.isfinite(H.c[x]) or c[x] > z or lo[x] < base: break
            if hi[x] >= z - Q["tol"]: t = x; break
        if t is None or t < a0: continue
        p = next((x for x in range(t + 1, min(t + 13, n)) if P.color(H, x) == -s), None)
        if p is None: continue
        for y in range(p + 1, min(p + 7, n)):
            if not np.isfinite(H.c[y]) or c[y] > z: break
            if c[y] < lo[p]:
                m = int(H.m[y])
                if T("09:30") <= m <= T("14:45"): out.append(I(D, s, m, P.stop_by(D, s, m, -s * float(np.nanmax(hi[p:y + 1]))), rr=Q["rr_t"], tag=f"rejected at 2.25 ({lv:.0f})"))
                break
    return _order(out)


@strat("V538", "Lowest-volume candle with the market's breadth (Kushal Varshney; stock rule on NIFTY)", "buy",
       P=dict(maxn=2, t0="09:34", t1="14:45", least=5.0),
       notes="At 9:25 the trader counts the NIFTY 50 shares that are up and down; more falling than rising means only puts that day, and the weakest sector must be falling too. The first three 5-minute candles are "
             "skipped. When a green candle then has the lowest volume of the day so far, the ATM put is bought when its low breaks. The stop is its high. If the price does not break it, the next green candle with a "
             "new lowest volume counts. Half is sold at 1:2, the stop goes to cost, the rest is held to 3:15 pm. On a rising day the mirror buys the call. At most two entries.",
       filled="Taught on the F&O share that leads the weakest (strongest) sector; options on shares are not recorded, so NIFTY itself is traded and the breadth and the sectors are the condition. NIFTY has no "
              "volume: the volume of its options near the money stands in. Of the two ways to leave, the one for new traders is used, not the 10 EMA trail. 'Lowest' is strictly lower than every "
              "candle after the first three. The stop is at least 5 points. Shares already down 5% have no meaning here.")
def _(D, Q):
    q = T("09:25") - 1
    if D.upto < q: return []
    up, dn = D.breadth(q); s = 1 if up > dn else -1 if dn > up else 0; sec = [v for k, v in D.sectors(q).items() if k != "other"]
    if not s or (sec and not max(s * v for v in sec) > 0): return []
    H = P.hist(D, 5); v = P.vol_bars(D, 5); a = H.off; out = []; low = np.inf; cand = None
    for i in H.today("09:30", "14:45"):
        j = i - a
        if j >= 3 and v[j] > 0:
            if v[j] < low and P.color(H, i) == -s: cand = (float(H.h[i]), float(H.l[i])) if s > 0 else (float(H.l[i]), float(H.h[i]))
            low = min(low, v[j])
        if cand is not None:                                                  # its break in the five minutes that follow, minute by minute, until a new one counts
            lv, st = cand; k0 = int(H.m[i]) + 1; x = D.H[k0:min(k0 + 5, D.upto + 1)] if s > 0 else -D.L[k0:min(k0 + 5, D.upto + 1)]
            with np.errstate(invalid="ignore"): f = np.flatnonzero(x > s * lv)
            if len(f):
                m = k0 + int(f[0]); c = float(D.Cf[m]); z = min(s * st, s * c - Q["least"]) * s; cand = None
                if m <= T("14:45") and s * (c - z) <= 60: out.append(I(D, s, m, z, rr=2.0, itgt2=None, ibe=2.0, tag="lowest-volume candle broken"))
    return out


@strat("V543-2", "Call reversal at its fair value gap on expiry day (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", days="exp_only", maxn=2, t0="09:45", t1="14:45", run=250 / SX, near=25.0, sl=48 / SX, tp1=70 / SX, tp2=120 / SX),
       notes="Expiry day. The ATM put has already run at least 78 points and NIFTY has come down to within 25 points of a support. The call that costs about Rs 120 is bought only when its price falls back into its own fair "
             "value gap, or when it breaks out of a double bottom. Stop 15 points of premium; half is sold 22 points up, half at 37.5 points. It is never chased when it "
             "is above the gap. The mirror after a run of the calls into a resistance buys the put. Up to two trades.",
       filled="Taught on a Sensex call with levels of one day; its points (stop 45 to 50, targets 70 and 120, price 380, put run 250) are divided by 3.2, the ratio of the two indices. The support is a usual level of the "
              "last days or a round hundred. The gap is read on the 3-minute chart of the call, the double bottom too. The put side is the mirror.")
def _(D, Q):
    out = []; H = P.hist(D, 5)
    for s, K, a, b in _contracts(D, 120.0, 80.0, 170.0, at=("09:45", "10:30", "11:30", "12:30", "13:30")):
        X = _ch(D, s, K, 3); o = D.opt(s, K, 0); used = set(); o2 = D.opt(-s, D.atm(a), 0)
        if o2 is None: continue
        w = o2["cf"]
        for m in range(a + 1, min(b, D.upto) + 1):
            c = float(o["c"][m]); i = P.at(X, m)
            if not np.isfinite(c) or i <= X.off: continue
            why = None
            for lo, hi, q in P.gaps(X, i if X.m[i] < m else i - 1, 1, 80):
                if q not in used and lo < c <= hi: used.add(q); why = f"in the gap {lo:.0f} to {hi:.0f}"; break
            if why is None and X.m[i] == m and P.double(X, i, 1, 1, .03) is not None: why = "double bottom"
            if why is None or not np.nanmax(w[:m + 1]) - np.nanmin(w[:int(np.nanargmax(w[:m + 1])) + 1]) >= Q["run"]: continue
            x = float(np.nanmin(D.L[max(m - 15, 0):m + 1]) if s > 0 else np.nanmax(D.H[max(m - 15, 0):m + 1]))
            if any(abs(x - lv) <= Q["near"] and s * (D.Cf[m] - lv) > -Q["near"] for lv in _sr(D, m)): out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp1"], ptgt2=c + Q["tp2"], tag=why))
    return _order(out)


@strat("V543-4", "Call on the retest after a breakout close (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", side="call", maxn=2, t0="09:30", t1="14:45", least=8.0, most=20.0),
       notes="5-minute chart of the ATM call. A candle closes above the call's last turning high; this breakout is not bought. When the price comes back to that level and a green candle closes above it, the call "
             "is bought. Stop under the retest, 8 to 20 points of premium, target twice the risk. If a candle closes back under the level first, there is no trade. Only calls, two trades a day.",
       filled="The video gives neither stop nor target: both are ours. The level (a turning high of the call's own chart) stands for the lines the trader draws by hand; the retest must come within an hour and to "
              "within 2 points. The strike is ATM, chosen again at 9:30, 11:00 and 12:30. Taught on a Sensex call.")
def _(D, Q):
    out = []
    for s, K, a, b in _contracts(D, None, at=("09:30", "11:00", "12:30"), sides=(1,)):
        X = _ch(D, s, K, 5); last = -1
        for q in range(X.off + 1, len(X.c)):
            if X.m[q] > b or not np.isfinite(X.c[q]) or q <= last: continue
            lv = P.bos(X, q, 1)
            if lv is None: continue
            r = P.retest_at(X, lv, 1, q, 12, 2.0 / lv)
            if r is None or not a < X.m[r] <= b: continue
            c = float(X.c[r]); risk = max(c - min(float(np.nanmin(X.l[q + 1:r + 1])), lv) + 1, Q["least"]); last = r
            if risk <= Q["most"]: out.append(opt_intent(1, int(X.m[r]), K, 0, stop=c - risk, tgt=c + 2 * risk, tag=f"retest of {lv:.0f}"))
    return _order(out)


@strat("V545", "Zone and price action scalp with open interest (Saransh, Josh Talks)", "buy",
       P=dict(strike="itm1", days="exp_and_before", maxn=2, t0="09:30", t1="14:45", sl=10.0, tp=15.0, hold=30, near=.0008),
       notes="Only on the expiry day and the day before. 5-minute NIFTY: at a support that is also a demand zone, a green candle closes and more puts than calls were written in the last half hour: a call one strike "
             "in the money is bought. At a resistance with a supply zone, a red candle and more calls written, the put. Fixed stop of 10 points of premium, small fixed target of 15 "
             "points, out after half an hour if neither comes. Never averaged, two trades a day.",
       filled="The mentor's zone indicator has no name: small bases left by a strong candle stand in (5-minute chart). The sizes of stop and target are not given, only that both are fixed and the target small: "
              "10 and 15 points are ours, and so are the half hour and the two trades. The trader avoids Mondays and Fridays; with today's Tuesday expiry Monday is the day before "
              "the expiry, so the rule 'expiry day and the day before' is followed instead.")
def _(D, Q):
    H = P.hist(D, 5); out = []; tol = Q["near"] * D.PC
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i])
        for s in (1, -1):
            if P.color(H, i) != s: continue
            Z = [(lo, hi) for lo, hi, q in P.zones(H, i, s, 250) if q < i and (H.l[i] <= hi + tol and H.c[i] > lo if s > 0 else H.h[i] >= lo - tol and H.c[i] < hi)]
            L = [lv for lv in _sr(D, max(m - 5, 0)) if P.rejection(H, i, lv, s, 3) and any(lo - tol <= lv <= hi + tol for lo, hi in Z)] if Z else []
            if not L: continue
            dc, dp = P.oi_flow(D, m, 30, 3)
            if s * (dp - dc) > 0: out.append(I(D, s, m, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=f"zone and level {L[0]:.0f}")); break
    return out


# ------------------------------------------------------------------------------------------------------ V548 .. V562-3
@strat("V548", "Trend-line pullback, Rs 5,000 stop, Rs 10,000 or 15,000 target (Trade For Sure)", "buy",
       P=dict(strike="p180", maxn=1, t0="09:44", t1="14:29", tx="15:00", sl=25.6, tp1=51.3, tp2=76.9, room=150.0, steps=((51.3, 2.6),)), manage=_steps,
       notes="15-minute NIFTY in a bull run. Price pulls back to a rising trend line that has held at least twice and a candle closes above it: a call of about Rs 180 is bought. Stop 25.6 points of premium. "
             "Target 51 points; when the last month's high is still at least 150 NIFTY points away the target is 77 points, and once 51 are reached the stop goes to cost plus 2.6. Otherwise "
             "the stop is never moved. Out at 3 pm, one trade a day. The mirror at a falling line in a falling market buys the put.",
       filled="The line was drawn by hand: here it goes through confirmed turning lows of the last days on the 15-minute chart, with 10 points of tolerance. The bull run is yesterday's close above the 20-day "
              "average. The rupee amounts (Rs 5,000, 10,000 and 15,000, and Rs 500 over cost) are divided by the trader's 3 lots of 65. When the larger target "
              "applies was judged by eye that day: the 150 points are ours, and so is the put side. The limit order is replaced by a purchase at the candle's close.")
def _(D, Q):
    s = P.day_view(D); H = P.hist(D, 15); out = []
    if not s: return []
    dd = D.daily_series(20); far = float(dd[:, 1].max() if s > 0 else dd[:, 2].min())
    for i in H.today("09:44", "14:29"):
        L = _line(H, i, s, 2, 10.0, 125)
        if L is None or L[1] < 2 or not P.rejection(H, i, L[0], s, 10.0): continue
        m = int(H.m[i]); big = s * (far - H.c[i]) >= Q["room"]; out.append(I(D, s, m, pstop_pts=Q["sl"], ptgt_pts=Q["tp2"] if big else Q["tp1"], tag="trend line held, larger target" if big else "trend line held"))
    return out


@strat("V555-1", "Option pullback to a zone, buy above the green candle (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="14:45", least=6.0, most=15.0, first=10.0, steps=((9.0, 0.0),)), manage=_steps,
       notes="3-minute chart of the call and of the put that cost about Rs 150. After a rise the premium comes back to a base, an old hurdle or a demand zone. When a green candle forms there, the option is bought once "
             "the price passes its high. Stop just under the zone, 6 to 15 points; a wider one is skipped, and so is a trade with a new hurdle closer than the stop. One lot is sold 10 points "
             "up and the stop goes to cost after 9; the other aims at the next zone and is sold when a candle closes under the one before. Up to three trades a day.",
       filled="The zones were marked by eye: here, on the option's 5-minute chart, bases left by a strong candle and old turning highs that were broken. The candle size is not said: 3 minutes. The next zone is the "
              "next turning high at least twice the risk away, or twice the risk when there is none. The order waits six minutes. The strike is chosen again four times a day.")
def _(D, Q):
    out = []
    for s, K, a, b in _contracts(D):
        X, Z = _ch(D, s, K, 3), _ch(D, s, K, 5)
        for i, m, lo, hi in _pulls(D, s, K, a, b, ("base", "flip"), tf=3):
            up = round(float(X.h[i]) + .05, 2); r = max(up - (lo - 1), Q["least"]); j = P.at(Z, m); g = _supply(Z, j, up + 2)
            if r > Q["most"] or g < up + r: continue
            g = _supply(Z, j, up + 2 * r); out.append(_two(X, i, s, K, m, up, up - r, Q["first"], g if g == g else up + 2 * r, f"green candle at {lo:.0f} to {hi:.0f}", n=1, level=up, until=m + 7))
    return _order(out)


@strat("V555-2", "Option closes above a hurdle after a tight base (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:30", t1="14:45", base=20, width=10.0, least=6.0, most=12.0, rr_t=3.0, first=11.0, steps=((11.0, 0.0),)), manage=_steps,
       notes="1-minute chart of the call and of the put that cost about Rs 150. The premium has knocked at least three times at the same price from below, in a base of 20 minutes that is at most 10 points high. A "
             "candle that closes above it buys the option. Stop under the last part of the base, 6 to 12 points. The next zone must be at least three times the risk away. One lot is sold 11 points up and the "
             "stop goes to cost; the other aims at that zone and is sold when a candle closes under the last three. Up to three trades a day.",
       filled="The hurdle was marked by eye: here the top of the base, with a knock being a price within 1.5 points of it. The candle size is not said: 1 minute. The next zone is the next turning high of the "
              "option's 5-minute chart; without one the target is three times the risk. The trader's own indicator is not explained and not used. The strike is chosen again four times a day.")
def _(D, Q):
    out = []; n = Q["base"]
    for s, K, a, b in _contracts(D, at=("09:30", "10:30", "12:00", "13:30")):
        X, Z = _ch(D, s, K, 1), _ch(D, s, K, 5); last = -99
        with np.errstate(invalid="ignore"): F = np.flatnonzero((X.c > X.o) & (X.m > a) & (X.m <= b))
        for i in F:
            i = int(i)
            if i - n < X.off or i - last < 10: continue
            h = X.h[i - n:i]; top, bot = np.nanmax(h), np.nanmin(X.l[i - n:i]); c = float(X.c[i])
            if top - bot > Q["width"] or not c > top or not c <= top + 6: continue
            with np.errstate(invalid="ignore"): k = np.flatnonzero(h >= top - 1.5)
            if len(k) < 3 or 1 + int((np.diff(k) >= 2).sum()) < 3: continue
            m = int(X.m[i]); r = max(c - float(np.nanmin(X.l[i - 6:i])) + .5, Q["least"]); g = _supply(Z, P.at(Z, m), max(c, float(top)) + 2)
            if r > Q["most"] or g < c + Q["rr_t"] * r: continue
            last = i; out.append(_two(X, i, s, K, m, c, c - r, Q["first"], g if g == g else c + Q["rr_t"] * r, f"close above {top:.0f}"))
    return _order(out)


@strat("V556", "Liquidity tap with the option at its own low, 6-point stop (STOCK BRO)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:30", t1="14:45", sl=6.0, room=30.0, wait=5),
       notes="1-minute NIFTY. Price taps a liquidity level below: yesterday's or last week's low, a low of the hourly chart, the day's low or a round 500. If the ATM call also makes a new low of the day within five "
             "minutes, it is bought at once. Stop 6 points of premium. The target is the next liquidity level on NIFTY, which must be at least 30 points away; the call is also sold when the put "
             "comes back to its own low of the day. The mirror at a level above buys the put. Up to three trades a day, none after 2:45 pm.",
       filled="What a tap is was not defined: here the first touch after at least 15 minutes away from the level. A new low of the premium means the lowest price since the open. The 6 points are "
              "taken on the option. The comparison with earlier days and weeks was made by eye and is left out. The least distance to the target is ours.")
def _(D, Q):
    out = []; w = P.week_ohlc(D); H = P.hist(D, 60, 6); fix = [D.PH, D.PL, w[1], w[2]]; hi = np.fmax.accumulate(D.H); lo = np.fmin.accumulate(D.L); last = {}
    for m in range(T("09:30") - 1, min(T("14:45") + 1, D.upto + 1)):
        c = float(D.Cf[m])
        if not np.isfinite(D.L[m]): continue
        r = round(c / 500) * 500.0; h0, l0 = float(hi[m - 30]) if m >= 30 else NAN, float(lo[m - 30]) if m >= 30 else NAN
        if m % 60 == 14 or m == T("09:30") - 1: i = P.at(H, m); sw = {s: [p for _, p in P.last_swings(H, i, -s, 4, 1)] for s in (1, -1)}
        for s in (1, -1):
            x = D.L if s > 0 else D.H; b = float(np.nanmin(s * x[max(m - 15, 0):m]))
            L = [lv for lv in fix + sw[s] + [r, l0 if s > 0 else h0] if s * x[m] <= s * lv < b and m - last.get((s, round(lv)), -99) > 30]
            if not L: continue
            for lv in L: last[(s, round(lv))] = m
            K = D.atm(m); o, z = D.opt(s, K, 0), D.opt(-s, K, 0)
            if o is None or z is None: continue
            for q in range(m, min(m + Q["wait"], D.upto) + 1):
                if o["c"][q] <= np.nanmin(o["cf"][:q + 1]) + .5:
                    pc = float(D.Cf[q]); v = [p for p in fix + sw[1] + sw[-1] + [r, r + 500, r - 500, float(hi[q]), float(lo[q])] if s * (p - pc) >= Q["room"]]
                    if not v: break
                    g = min(v) if s > 0 else max(v); y = float(np.nanmin(z["cf"][:q + 1])); ex = np.zeros(375, bool)
                    with np.errstate(invalid="ignore"): ex[q + 2:] = z["c"][q + 2:] <= y + 1
                    out.append(opt_intent(s, q, K, 0, pstop_pts=Q["sl"], itgt=g, ref=pc, sig=ex, tag=f"tap of {L[0]:.0f}, option at its low")); break
    return _order(out)


@strat("V558", "Fake breakdown at yesterday's low, buy the rejection (tr)", "buy",
       P=dict(maxn=2, t0="09:25", t1="14:45", rr_t=2.0),
       notes="5-minute NIFTY. Price breaks a support (yesterday's low, close or high, or the day's own low) but does not hold below it: within three candles a green candle or a pin bar closes back above. "
             "The ATM call is bought there or at the retest of the level. Stop at the low of that candle, 10 to 40 points; the target is 1:2, and after 1:1 the stop goes to cost. The mirror at a resistance buys "
             "the put, but only when the next support leaves room for 1:2. Closed the same day, up to two trades.",
       filled="The zones were drawn by hand: here yesterday's high, low and close and the day's high and low as they stood half an hour before. 'Not a strong close' is read as at most one candle that closes beyond the "
              "level, by no more than half an average candle. The strike (ATM) and two trades a day are ours. The trader's 'break-even if the momentum stalls' is the stop at cost after 1:1.")
def _(D, Q):
    H = P.hist(D, 5); out = []; a = H.off; used = {}
    for i in H.today("09:25", "14:45"):
        m = int(H.m[i]); L = [D.PH, D.PL, D.PC]
        for s in (1, -1):
            ext = [float(np.nanmin(H.l[a:i - 5]) if s > 0 else np.nanmax(H.h[a:i - 5]))] if i - 6 >= a else []
            for lv in L + ext:
                if not P.rejection(H, i, lv, s, 2) or i - used.get((s, round(lv)), -99) < 6: continue
                w = range(max(i - 3, a), i + 1); x = H.l if s > 0 else H.h; bad = [y for y in w if s * (H.c[y] - lv) < 0]
                if not any(s * (x[y] - lv) < -2 for y in w) or len(bad) > 1 or any(s * (H.c[y] - lv) < -.5 * H.atr(i - 4) for y in bad): continue
                if i - 4 >= a and not s * (H.c[i - 4] - lv) > 0: continue
                st = P.stop_by(D, s, m, float(x[i])); r = abs(D.Cf[m] - st); g = _next(D, s, m, 5.0)
                if s < 0 and g == g and abs(g - D.Cf[m]) < 2 * r: continue
                used[(s, round(lv))] = i; out.append(I(D, s, m, st, rr=Q["rr_t"], ibe=1.0, tag=f"false break of {lv:.0f}")); break
    return _order(out)


@strat("V562-1", "Option cluster breakout with a follow-up candle, early morning (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:30", t1="10:30", n=3, width=16.0, least=6.0, most=16.0, first=12.0, steps=((12.0, 0.0),)), manage=_steps,
       notes="5-minute chart of the call and of the put that cost about Rs 145, only until 10:30. The premium has moved sideways for three candles; one candle closes above that cluster and the next one also holds "
             "above it: the option is bought. Stop under the low of the breakout, 6 to 16 points; a wider one is skipped. One lot is sold 12 points up and the stop goes to cost; the other aims at the next zone, at "
             "least 1:2, and is sold when a candle closes under the last two. Up to two trades a day.",
       filled="The cluster was read by eye: here three candles, today's or yesterday's last ones, inside 16 points. The stop is the lower of the last two candles' lows. The next zone is the next turning high of the option's chart at least twice the risk away, or twice "
              "the risk when there is none. In the second part of the video the follow-up candle is not mentioned; it is kept here. The strike is chosen at 9:20 and 10:00.")
def _(D, Q):
    out = []; n = Q["n"]
    for s, K, a, b in _contracts(D, 145.0, 105.0, 190.0, at=("09:20", "10:00"), end="10:30"):
        X = _ch(D, s, K, 5)
        for f in range(X.off + 2, len(X.c)):
            m = int(X.m[f]); q = f - 1
            if m <= a or m > b or q - n < 0 or not np.isfinite(X.c[f]): continue
            w = slice(q - n, q); top, bot = float(np.nanmax(X.h[w])), float(np.nanmin(X.l[w])); c = float(X.c[f])
            if top - bot > Q["width"] or not X.c[q] > top or not c > top or not X.c[q] > X.o[q]: continue
            r = max(c - float(min(X.l[q], X.l[f])) + .5, Q["least"])
            if r > Q["most"]: continue
            g = _supply(X, f, c + 2 * r); out.append(_two(X, f, s, K, m, c, c - r, Q["first"], g if g == g else c + 2 * r, f"cluster {bot:.0f} to {top:.0f} broken", n=2))
    return _order(out)


@strat("V562-2", "Option zone pullback on the first green 5-minute candle (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:25", t1="14:45", least=6.0, most=17.0, first=12.0, steps=((12.0, 0.0),)), manage=_steps,
       notes="5-minute chart of the call and of the put that cost about Rs 150. After a strong breakout the premium drifts back into a zone: a fair value gap or an old resistance. The first green candle that closes there "
             "buys the option. Stop under that single candle, 6 to 17 points; wider setups are skipped. One lot is sold 12 points up and the stop goes to cost; the other aims at the next zone, at least 1:2, "
             "and is sold when a candle closes under the last two. Up to three trades a day.",
       filled="The zones were drawn by hand: here the space between the first and third of three candles, and turning highs that a later candle closed above. The premium must have been at least 10 points above "
              "the zone since. The next zone is the next turning high at least twice the risk away, or twice the risk when there is none. The put bought under a pin bar has no clear rule and "
              "is left out. The strike is chosen again four times a day.")
def _(D, Q):
    out = []
    for s, K, a, b in _contracts(D):
        X = _ch(D, s, K, 5)
        for i, m, lo, hi in _pulls(D, s, K, a, b, ("gap", "flip"), tf=5):
            c = float(X.c[i]); r = max(c - float(X.l[i]) + .5, Q["least"])
            if r > Q["most"]: continue
            g = _supply(X, i, c + 2 * r); out.append(_two(X, i, s, K, m, c, c - r, Q["first"], g if g == g else c + 2 * r, f"green candle at {lo:.0f} to {hi:.0f}", n=2))
    return _order(out)


@strat("V562-3", "Option reversal at a zone, 10-point stop (TRADING CAFE INDIA)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:25", t1="14:45", sl=10.0, tp1=14.5, tp2=29.0, steps=((10.0, -3.0), (14.5, 0.0))), manage=_steps,
       notes="5-minute chart of the put that costs about Rs 130. The premium has come back to a zone and a reversal candle forms there (a pin bar, an engulfing candle or a morning star): the put is bought at the close. "
             "Stop 10 points. One lot is sold 14.5 points up, the other at 29 points. After 10 points of profit the stop is raised to 3 under the price paid, after 14.5 to cost. The "
             "call is traded the same way. Up to two trades a day.",
       filled="The zone was plotted by hand: here, on the option's own chart, bases left by a strong candle, fair value gaps, order blocks and old resistance. The kinds of reversal candle are ours. The points come from the "
              "example (bought at 133, stop near 123 to 125, targets 147 to 148 and 162). The slower entry above the next high is not played. The call side and two trades a day are ours.")
def _(D, Q):
    out = []
    for s, K, a, b in _contracts(D, 130.0, 95.0, 170.0):
        X = _ch(D, s, K, 5); used = {}
        for i in range(X.off + 1, len(X.c)):
            m = int(X.m[i])
            if m <= a or m > b or not np.isfinite(X.c[i]) or not P.reversal(X, i) > 0: continue
            dip = float(np.nanmin(X.l[i - 1:i + 1])); c = float(X.c[i])
            z = next(((lo, hi) for lo, hi, q in _demand(X, i - 1, ("base", "gap", "block", "flip")) if dip <= hi + 1 and lo < c <= hi + 12 and (round(lo), round(hi)) not in used), None)
            if z: used[(round(z[0]), round(z[1]))] = 1; out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp1"], ptgt2=c + Q["tp2"], tag=f"reversal at {z[0]:.0f} to {z[1]:.0f}"))
    return _order(out)


# ------------------------------------------------------------------------------------------------------ V566 .. V591
@strat("V566", "Breakout above the trend line, 20-point stop, 1:3 (Indian Stock Trader)", "buy",
       P=dict(maxn=2, t0="09:29", t1="14:45", sl=20.0, tp=60.0, big=.6, flat=.15),
       notes="15-minute NIFTY. While price is above the line through the last turning lows, a candle that closes above the last turning high buys the ATM call. After a gap up, or a gap down of more than 0.6%, the "
             "trader waits for the first hour. A fall under the line is not sold at once: only a fresh close under the last turning low, after at least one candle below the line, buys the put. "
             "Stop 20 NIFTY points, target 60 (1:3). Up to two trades a day.",
       filled="The line near 25,640 was drawn by hand: here it runs through the last two confirmed turning lows of the 15-minute chart. The breakout level was not named: the last turning high. A gap up starts at 0.15%; "
              "'large' is ours. The stop is the 20 points of the example. The ATM strike, the times and two trades a day are ours. Booking when the move stops has no number and is left out.")
def _(D, Q):
    H = P.hist(D, 15); out = []; t0 = "10:14" if D.gap > Q["flat"] or D.gap < -Q["big"] else "09:29"
    for i in H.today(t0, "14:45"):
        L = P.trendline(H, i, -1, 2); m = int(H.m[i])
        if L is None: continue
        if H.c[i] > L[0] and P.bos(H, i, 1) is not None: out.append(I(D, 1, m, D.Cf[m] - Q["sl"], pts=Q["tp"], tag="breakout above the line"))
        elif H.c[i] < L[0] and H.c[i - 1] < L[0] - L[1] and P.bos(H, i, -1) is not None: out.append(I(D, -1, m, D.Cf[m] + Q["sl"], pts=Q["tp"], tag="fresh breakdown under the line"))
    return out


def _v571(D, Q, pos, m):
    """the trailing steps of the call trade: 5 points tighter after 21.5 points of profit, 10 points of risk after 27.7"""
    return _steps(D, Q, pos, m) if pos.s > 0 else None


@strat("V571", "Option at its support, green NIFTY candle, 25-point stop (Saroj Luhura)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:30", t1="14:45", tol=6.0, sl=25.0, tp=50.0, sl2=4.6, tp2=11.4, steps=((21.5, -20.0), (27.7, -10.0))), manage=_v571,
       notes="5-minute charts. An option of about Rs 130 has come back to a support of its own price, and NIFTY takes support with a green candle: the call is bought. Stop 25 points of premium, target 50 points, or "
             "earlier when NIFTY reaches the next resistance. After 21.5 points of profit the stop is raised by 5, after 27.7 points to a risk of 10. The put is bought the same way when NIFTY turns down at a "
             "resistance; it has the smaller numbers of the trader's put trade, 4.6 points of stop and 11.4 of target. Up to two trades a day.",
       filled="Supports were drawn by hand: for NIFTY the usual levels of the last days, for the option a turning low of its 5-minute chart or yesterday's close, within 6 points. The rupee amounts are divided by the "
              "trader's 325 options. The trend lines set the direction in the video, but the trade shown was taken against their break, so they are not a condition. It was shown on an expiry morning; it "
              "runs on all days from 9:30 to 2:45 pm. The resistance must be at least 20 points away.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:30", "14:45"):
        m = int(H.m[i])
        for s in (1, -1):
            if P.color(H, i) != s or not any(P.rejection(H, i, lv, s, 3) for lv in _sr(D, max(m - 5, 0))): continue
            K = D.by_premium(s, m, 130, 0, 105, 160)
            if K is None: continue
            X = _ch(D, s, K, 5); j = P.at(X, m); low = float(np.nanmin(X.l[max(j - 1, 0):j + 1])); sup = [p for _, p in P.last_swings(X, j - 1, -1, 6, 2)] + ([float(X.c[X.off - 1])] if X.off else [])
            if j < X.off or not any(abs(low - p) <= Q["tol"] and X.c[j] > p for p in sup): continue
            g = _next(D, s, m, 20.0); a, b = (Q["sl"], Q["tp"]) if s > 0 else (Q["sl2"], Q["tp2"])
            out.append(opt_intent(s, m, K, 0, pstop_pts=a, ptgt_pts=b, tag="option and NIFTY at support" if s > 0 else "put at its support", ref=float(D.Cf[m]), **({"itgt": g} if g == g else {}))); break
    return out


@strat("V573", "Puts on a gap up that climbs without a pullback (Intraday Hunter)", "buy",
       P=dict(side="put", maxn=1, t0="09:20", t1="10:00", gap=.15, near=.98, tp=49.0),
       notes="NIFTY stands near its high, closed up yesterday near the day's high and opens at least 0.15% higher. It then climbs straight on with no 5-minute close under the open, and small rejections "
             "show: a 5-minute candle with a long upper wick or a red one. The ATM put is bought there. Target 49 points of premium; the stop lies above the day's high, 10 to 40 NIFTY points away. "
             "One trade a day, only puts. It is a rare trade: most gaps up dip first.",
       filled="No stop is given: ours is the day's high. The profit of about Rs 2.1 to 2.2 lakh on 900 options of the larger index and 1,430 of NIFTY, measured by the size of the indices, is about 49 points of a NIFTY option. 'Near the all-time high' "
              "is within 2% of the highest price of the last 20 days, so that it does not wait for a record. A long wick is a third of the candle. The puts on three indices are one NIFTY put here. The first 45 minutes are our window.")
def _(D, Q):
    dd = D.daily_series(20)
    if not D.gap >= Q["gap"] or not len(dd) or D.PC < Q["near"] * np.nanmax(dd[:, 1]) or not (D.PC > D.PO and D.PC > D.PL + .6 * (D.PH - D.PL)): return []
    H = P.hist(D, 5); a = H.off
    for i in H.today("09:20", "10:00"):
        m = int(H.m[i]); hi, lo = float(np.nanmax(H.h[a:i + 1])), float(np.nanmin(H.l[a:i + 1]))
        if lo < D.open * .998 or H.c[i] < D.open: return []
        if hi >= D.open * 1.0005 and (P.color(H, i) < 0 or H.h[i] - max(H.o[i], H.c[i]) >= P.rng(H, i) / 3): return [I(D, -1, m, P.stop_by(D, -1, m, hi), ptgt_pts=Q["tp"], tag="straight up, small rejection")]
    return []


@strat("V588", "Short NIFTY from a resistance zone, held for days (WAY2LAABH)", "buy",
       P=dict(expiry="next", side="put", maxn=1, t0="10:14", t1="15:00", up=.02, down=.025, rise=1.0),
       notes="Hourly NIFTY. When price enters a supply zone or comes within 0.9% of the highest price of the last 20 days without closing above it, next week's ATM put is bought and held for three sessions. It is not "
             "done on a day on which NIFTY is already 1% up. The trade is given up when NIFTY rises 2% from there, the most the trader expects; the target is a fall of 2.5%. Only this "
             "side is taught.",
       filled="The zone (25,247 to 25,470) comes from the trader's own number method, which is not explained: a supply zone on the hourly chart, or the area under the 20-day high, as wide as that zone, stands in. The dates 11, "
              "17 and 21 from the same method are left out. NIFTY sold becomes a put bought. The hedge with Bank Nifty is left out: it is optional and its options are not recorded. 'At least two or three "
              "days' is three sessions; the target is the way to the last level named (24,670).")
def _(D, Q):
    H = P.hist(D, 60, 20); top = float(np.nanmax(D.daily_series(20)[:, 1]))
    for i in H.today("10:14", "15:00"):
        c = float(H.c[i]); m = int(H.m[i])
        if 100 * (c / D.PC - 1) >= Q["rise"]: continue
        if (top * .991 <= H.h[i] and c <= top) or any(q < i and H.h[i] >= lo and c <= hi for lo, hi, q in P.zones(H, i, -1, 140)):
            return [I(D, -1, m, c * (1 + Q["up"]), tgt=c * (1 - Q["down"]), carry=3, tag="in the resistance zone")]
    return []


def _failed(rows, r3, s3, prev):
    """the days (o h l c) of a month in order: +1 on the day a break of S3 has failed, -1 when a break of R3 has failed, else 0"""
    out = []; up = dn = False
    for o, h, l, c in rows:
        up |= h > r3; dn |= l < s3; b = max(abs(c - o), .05 * (h - l)); po, pc = prev[0], prev[3]
        bear = h >= .998 * r3 and c < o and (h - max(o, c) >= 2 * b or (pc > po and o >= pc and c < po)); bull = l <= 1.002 * s3 and c > o and (min(o, c) - l >= 2 * b or (pc < po and o <= pc and c > po))
        out.append(-1 if c < o and c < r3 and (up or bear) else 1 if c > s3 and c > o and (dn or bull) else 0); prev = (o, h, l, c)
    return out


@strat("V589", "Gravity: credit spread after a failed break of monthly R3 / S3 (Upsurge Club; Reliance rule on NIFTY)", "hedged",
       P=dict(expiry="next", maxn=1, wide=100, least=.05, book=.9),
       notes="Daily NIFTY with the monthly Camarilla levels R3 and S3. When NIFTY has been above R3 this month and a red day closes back under it, a call spread is sold at 3:05 pm: the first strike above the day's high is sold, "
             "the call two strikes higher is bought. After a failed break of S3 and a green day that closes above it, the put spread is sold the same way. A reversal candle right at the level counts too. Closed at 90% of the "
             "premium received, when NIFTY reaches the sold strike, or on the expiry day. At most one trade a month, so it is a rare trade.",
       filled="Taught on Reliance with monthly options; only NIFTY's weekly options are recorded, so NIFTY's own levels and next week's options stand in. The day's candle is read at 3:05 pm. 'Two strikes' are 100 points on NIFTY. "
              "Reversal candles are a long wick or an engulfing day within 0.2% of the level. The pause before quarterly results has no meaning for an index. Switching sides on an opposite signal is optional in the video and left out.")
def _(D, Q):
    m = T("15:05") - 1; o, h, l, c = P.month_ohlc(D, 1)
    if D.upto < m or not h > l or not np.isfinite(D.Cf[m]): return []
    r3, s3 = c + (h - l) * 1.1 / 4, c - (h - l) * 1.1 / 4; k = 0
    while k < 24 and D.ix - k - 1 >= 0 and D.IX.dates[D.ix - k - 1][:7] == D.d[:7]: k += 1
    dd = [tuple(float(z) for z in r) for r in D.daily_series(k + 1)]; hi, lo = P.so_far(D, m); S = _failed(dd[1:] + [(D.open, hi, lo, float(D.Cf[m]))], r3, s3, dd[0])
    if any(S[:-1]) or not S[-1]: return []
    s = S[-1]; K = int(np.floor(hi / 50) * 50 + 50) if s < 0 else int(np.ceil(lo / 50) * 50 - 50); cp = -s; A = P.strike(D, cp, m, 0, 1, px=K)
    B = P.strike(D, cp, m, 0, 1, px=A + cp * Q["wide"]) if A is not None else None
    if B is None or cp * (B - A) <= 0 or cp * (A - D.Cf[m]) < 5: return []
    cr = P.prem(D, cp, A, m, 1) - P.prem(D, cp, B, m, 1)
    if not cr >= Q["least"] * abs(B - A): return []
    return [legs_intent(m, [(cp, A, -1), (cp, B, 1)], comb_tgt=Q["book"], istop=float(A), dir=s, ref=float(D.Cf[m]), carry="expiry", tag="failed break of R3" if s < 0 else "failed break of S3")]


@strat("V591", "Calls on a gap up, for the round-number breakout (Intraday Hunter)", "buy",
       P=dict(side="call", maxn=1, t0="09:15", t1="09:20", gap=.15, hold=20, room=15.0),
       notes="NIFTY and Bank Nifty open above yesterday's close, NIFTY by at least 0.15%: no sale is looked for, the ATM call is bought in the first minute. The target is the break of the next round "
             "hundred. From the fifth minute on it is sold as soon as the move slows (a 1-minute close under the last three minutes' low), after 20 minutes at the latest. The stop lies under yesterday's "
             "close, but at most 40 NIFTY points away. One trade a day, only calls.",
       filled="The trader buys calls on Bank Nifty, Sensex and NIFTY; only NIFTY options are recorded and Bank Nifty's gap is the condition. No stop is given: ours is the price that would undo the gap, 10 to 40 points. The '800 level' "
              "becomes the next round hundred at least 15 points away. 'Booked when the move was slow' became the close under the last three minutes. The 20 minutes are the trader's own limit.")
def _(D, Q):
    if not D.gap >= Q["gap"] or (D.bn is not None and D.bn.gap == D.bn.gap and D.bn.gap <= 0) or not np.isfinite(D.Cf[0]) or D.Cf[0] <= D.PC: return []
    c = float(D.Cf[0]); g = np.ceil((c + Q["room"]) / 100) * 100 + 2; ex = np.zeros(375, bool)
    for q in range(5, 40): ex[q] = bool(D.C[q] < np.min(D.L[q - 3:q]))
    return [I(D, 1, 0, P.stop_by(D, 1, 0, D.PC), tgt=float(g), sig=ex, tag="gap up, for the next round number")]
