"""Coder 15: R1-174 R1-191 R1-197-2 R2-245 R2-250 R2-264 R2-267 (a range break, market structure, a put at a weekly top, averages, two Supertrends, Fibonacci,
Heikin Ashi)."""
from datetime import date

import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, I, T, sig_from, range_rank


# --------------------------------------------------------------------------------------- R1-174: the range of the morning
def _tired(D, Q, pos, m):
    """the 1-minute chart gets stuck while the trade is in profit: half is booked; the rest leaves when the whole trade shows only 70% of that profit"""
    x, g, a, s = pos.x, pos.legs, pos.m0 + 1, pos.s; p = pos.price(0, m) - g[0]["in"]
    if x.get("half") is None and not g[0]["open"]: x["half"] = g[0]["out"] - g[0]["in"]            # the first half left at its step
    if x.get("half") is not None: return "the trade gave back 30% of its profit" if (x["half"] + p) / 2 <= .7 * x["half"] else None
    v = D.H[a:m + 1] if s > 0 else -D.L[a:m + 1]
    if not p > 0 or len(v) <= Q["stuck"] or not np.isfinite(v).any() or not s * (D.C[m] - D.O[m]) < 0: return None
    if len(v) - 1 - int(np.nanargmax(v)) < Q["stuck"]: return None
    x["half"] = float(p); return [("close", 0, "half booked: stuck on the 1-minute chart")]


@strat("R1-174", "Break of the morning range in steps, held by the 1-minute chart", "buy", manage=_tired,
       P=dict(maxn=3, t0="09:30", t1="13:00", tx="14:00", small=.25, stuck=5, sl=27.0),
       notes="The range of the first 15 minutes is the day's yardstick. A 5-minute candle that closes beyond it buys the ATM option on that side, and so does a close "
             "beyond one or two more such ranges, because the trader counts in steps that double: 100 points done means 200 will come, then 400. Half leaves at the next "
             "step, half at the one after; when the 1-minute chart gets stuck in profit, half leaves at once and the rest when the whole trade is down to 70% of that profit. Stop 27 points of "
             "premium, all out by 14:00, one or two trades a day, three at most, none after two losses. No trade when the morning range is small.",
       filled="This is an interview: the trader trades Bank Nifty by a 'range calculation' and never says how the range is worked out or what makes them buy. Both are therefore "
              "ours, built on the few hints given (known in the morning, 'where it has broken out', the steps of 100, 200, 400): the first 15 minutes and a 5-minute close "
              "beyond them. A small range is one in the lowest quarter of the last 20 days. The 50 to 70 points at risk on a Bank Nifty option are 23 to 32 on NIFTY (divided by 2.2): 27 is used. 'Hard to go "
              "further' on the 1-minute chart is five minutes without a new high (low for the put) and a candle against the trade; any profit counts, since the trader takes even 500 rupees. "
              "Half is booked, not the 75% also named. ATM option of this week. Price action and Fibonacci are only mentioned. Left out: averaging and trades without a quick stop (at odds with the "
              "stop), the half-hour break after a profit (signals here do not know how a trade ended), the money rules for expiry days and losing streaks (always one lot).")
def _(D, Q):
    hi, lo = P.first_range(D, 15); r = hi - lo; H = P.hist(D, 5); out = []; step = (0, 1, 2, 4)
    if not r > 0 or range_rank(D, "09:15", "09:30", 20) < Q["small"]: return out
    for i in H.today("09:30", "13:00"):
        for s in (1, -1):
            lv = [(hi if s > 0 else lo) + s * k * r for k in step]
            k = next((k for k in (2, 1, 0) if s * (H.c[i] - lv[k]) > 0 >= s * (H.c[i - 1] - lv[k])), None)
            if k is None or s * (lv[k + 1] - H.c[i]) < 5: continue
            out.append(I(D, s, int(H.m[i]), tgt=lv[k + 1], itgt2=lv[k + 2] if k < 2 else None, pstop_pts=Q["sl"], max_losses=2, tag=("morning range broken", "one range done", "two ranges done")[k]))
    return out


# --------------------------------------------------------------------------------------- R1-191: change of character, order block, fair value gap
def _turns(H, k=2):
    """the trader's market structure: the protected point is the start of the move that last broke the structure (a wick is enough for that); a candle that
    CLOSES beyond it is a change of character -> [(its index, new side, the order block's near edge, its far edge, the turning point, the old trend's start)]"""
    if "turns" in H._c: return H._c["turns"]
    h, l, c, S, last, out = H.h, H.l, H.c, P.swings(H, k), {}, []; n = t = 0; kp = np.nan; ki = st = 0; used = -1
    def far(s, a, b): z = l[a:b + 1] if s > 0 else h[a:b + 1]; j = a + int(np.nanargmin(z) if s > 0 else np.nanargmax(z)); return j, float(l[j] if s > 0 else h[j])
    for i in range(1, len(c)):
        if not np.isfinite(c[i]): continue
        while n < len(S) and S[n][3] < i: last[S[n][2]] = S[n]; n += 1
        if not t:
            for s in (1, -1):
                if s in last and s * (c[i] - last[s][1]) > 0: t, used = s, last[s][0]; ki, kp = far(s, used, i); st = ki; break
            continue
        w = last.get(t)
        if w and w[0] > used and t * ((h[i] if t > 0 else l[i]) - w[1]) > 0: used = w[0]; ki, kp = far(t, used, i)          # structure broken: the protected point moves
        if t * (c[i] - kp) < 0 and i > ki:
            s = -t; o, _x = far(s, ki, i); j = next((x for x in range(o, max(o - 7, -1), -1) if P.color(H, x) == -s), o); e = far(s, j, o)[1]
            out.append((i, s, float(h[j] if s > 0 else l[j]), e, o, st)); t, ki, kp, st, used = s, o, float(l[o] if s > 0 else h[o]), o, i - 1
    H._c["turns"] = out; return out


def _first_gap(H, i, s, o, upto):
    """the fair value gap of the push nearest to its start, still open at candle i -> (its near edge, the candle it is known at) or None"""
    for q in range(max(o + 1, 2), min(upto, len(H.c) - 1) + 1):
        a, b = (H.h[q - 2], H.l[q]) if s > 0 else (H.l[q - 2], H.h[q])
        if s * (b - a) > 0 and not (s * (np.array(H.l[q + 1:i + 1] if s > 0 else H.h[q + 1:i + 1]) - a) <= 0).any(): return float(b), q
    return None


@strat("R1-191", "Change of character, then the return to order block and fair value gap", "buy",
       P=dict(strike="p100", maxn=2, t0="09:20", t1="14:45"),
       notes="5-minute NIFTY. In a falling market a candle closes above the last lower high: change of character. The last red candle at the bottom of that push is the order "
             "block, the first three-candle gap above it the fair value gap. When NIFTY comes back and touches the gap (the order block if there is no gap) a call is bought. The "
             "stop is under the order block; half leaves at the high of the push, half at the highest point of the old trend. The mirror after a rising market buys the put.",
       filled="No timeframe is named: 5 minutes. Turning points are highs and lows beyond the two candles on each side. A zone is played once and counts until the next change of "
              "character, today or the next day. The 200 to 250 rupee Bank Nifty option becomes an option of about 100 rupees on NIFTY (divided by 2.2). The trader says the setup "
              "is surer (90% against 70 to 75%) when the option's own chart shows it too; the index chart alone is their basic version and is played here. 'Only upward "
              "trades after a flat or gap-up open' was the plan for one single day, so it is not a rule here. Stop 10 to 60 NIFTY points, two trades a day and 9:20 to 14:45 are ours.")
def _(D, Q):
    H = P.hist(D, 5); L = _turns(H); out = []; n = len(H.c)
    for z, (i, s, ob, far, o, st) in enumerate(L):
        end = L[z + 1][0] if z + 1 < len(L) else n - 1
        if H.day[i] > 1 or end < H.off: continue
        gap = _first_gap(H, i, s, o, i); late = None if gap else _first_gap(H, i, s, o, i + 1)      # the push may leave its gap only one candle later
        edge = gap[0] if gap else ob; away = (lambda x, lv: x <= lv) if s > 0 else (lambda x, lv: x >= lv); low, mins = (H.l, D.L) if s > 0 else (H.h, D.H)
        if i < H.off:
            old = edge if gap or not late else late[0]
            if away(low[i + 1:H.off], old).any(): continue                                      # touched yesterday already
            parts = [(0, 374, old)]
        else:
            a = int(H.m[i]) + 1; parts = [(a, 374, edge)] if not late else [(a, int(H.m[late[1]]), edge), (int(H.m[late[1]]) + 1, 374, late[0])]
        stop_at = int(H.m[end]) if z + 1 < len(L) else 374; m = None
        for a, b, lv in parts:
            b = min(b, stop_at)
            with np.errstate(invalid="ignore"): f = np.flatnonzero(away(mins[a:b + 1], lv))
            if len(f): m = a + int(f[0]); break
        if m is None: continue
        c = float(D.Cf[m]); j = P.at(H, m); top = float(np.nanmax(H.h[o:j + 1]) if s > 0 else np.nanmin(H.l[o:j + 1])); last = float(np.nanmax(H.h[st:o + 1]) if s > 0 else np.nanmin(H.l[st:o + 1]))
        if s * (c - far) <= 2 or s * (top - c) < 5: continue
        two = dict(itgt2=last) if s * (last - top) > 5 else {}
        out.append(I(D, s, m, P.stop_by(D, s, m, far, most=60), tgt=top, tag="back at the gap" if gap or late else "back at the order block", **two))
    return sorted(out, key=lambda it: it["m"])


# --------------------------------------------------------------------------------------- R1-197-2: the put at a weekly top
def _tops(D, n=52, k=2):
    """what weekly candles show as major resistance: turning highs of the last n weeks that no week has closed above since, and the line through the last two of
    them (the channel's top) in the running week"""
    dd, y, now, W, last = E.daily_all(), lambda d: date.fromisoformat(d).isocalendar()[:2], date.fromisoformat(D.d).isocalendar()[:2], [], None
    for i in range(max(D.ix - 5 * n, 0), D.ix):
        w = y(D.IX.dates[i])
        if w == now or not np.isfinite(dd[i, 3]): continue
        if w != last: W.append([float(dd[i, 1]), float(dd[i, 3])]); last = w
        else: W[-1] = [max(W[-1][0], float(dd[i, 1])), float(dd[i, 3])]
    h, c = [w[0] for w in W], [w[1] for w in W]; z = len(W)
    S = [i for i in range(k, z - k) if h[i] > max(h[i - k:i]) and h[i] >= max(h[i + 1:i + k + 1])]; out = [h[i] for i in S if max(c[i + 1:]) <= h[i]]
    if len(S) > 1:
        a, b = S[-2:]; g = (h[b] - h[a]) / (b - a)
        if all(c[x] <= h[b] + g * (x - b) for x in range(b + 1, z)): out.append(h[b] + g * (z - b))
    return out


@strat("R1-197-2", "Rs 200 NIFTY put at a weekly resistance, booked and bought afresh", "buy",
       P=dict(strike="p200", expiry="next", maxn=4, near=.01),
       notes="When NIFTY comes up to within 1% of a major resistance of the weekly chart (an unbroken weekly turning high or the top line of the channel), a put of about 200 rupees "
             "is bought. It is booked when it has doubled and a fresh 200-rupee put is bought at once; every later put is booked at 1.5 times and replaced again. There is no stop: "
             "the premium is the risk, and a put that does not get there is held to its expiry. If NIFTY is still at the resistance then, the next put is bought. Only puts, and only "
             "there, so months can pass without a trade: the trader expects two or three such chances a year.",
       filled="Taught on the monthly option, which is not recorded: next week's option (5 to 9 sessions) of the same 200 rupees, near the money as well, stands in, and 'again next month' "
              "becomes 'again after the expiry'. The resistance was drawn by hand: here it is a weekly high above the two weeks on each side in the last 52 weeks with no weekly close above "
              "it since, or the line through the last two of them. The trader's own zone was somewhere between 23,000 and 24,000; 1% under the level is ours. Bought at the first minute from 9:20 at which NIFTY is "
              "there. That a fall of 10% within two months should look likely, and the swing target as another moment to buy, cannot be measured and are left out. One lot throughout: "
              "the raise of the risk from 10,000 to 20,000 rupees is not played.")
def _(D, Q):
    t0 = T("09:20"); c = D.Cf[t0:T("14:45") + 1]; at = np.zeros(len(c), bool); L = _tops(D)
    with np.errstate(invalid="ignore"):
        for v in L: at |= (c >= v * (1 - Q["near"])) & (c <= v * 1.0025)
    f = np.flatnonzero(at); out = [I(D, -1, t0 + int(f[0]), ptgt_x=1.0, carry="expiry", tag="at the weekly resistance")] if len(f) else []
    return out + [{"s": -1, "m": q, "after": "target", "ptgt_x": .5, "carry": "expiry", "tag": "booked, fresh put of 200 rupees"} for q in range(0, 345)]


# --------------------------------------------------------------------------------------- R2-245: 9 / 21 / 200 EMA
@strat("R2-245", "9 / 21 EMA cross after a pullback, on the side of the 200 EMA", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", wait=5, far=1.5, near=1.0, wick=.35, slope=20),
       notes="1-minute NIFTY. The price is above the 200 EMA and pulls back until the 9 EMA is under the 21 EMA; when the 9 crosses back above the 21, the first candle after it that closes "
             "green above both averages buys the ATM call. The stop is just under the pullback's low; half leaves at 1:1, half at 1:2. No trade far away from the averages, close to the "
             "200 EMA, with a flat 200 EMA, after candles with long wicks, or with the RSI under 50. The mirror under the 200 EMA buys the put.",
       filled="No market and no timeframe is named; it is taught as a scalp: NIFTY on 1 minute. The video names no option: the ATM option of this week is bought. 'Too far' is more than 1.5 "
              "average candles from the 9 EMA, 'stuck near the 200 EMA' less than one, 'directionless' a 200 EMA that has not moved the trade's way in 20 candles, 'long irregular shadows' "
              "bodies of under 35% of the last five candles. The confirming candle may come up to five candles after the cross. RSI 14; the trader calls it an extra that improves the "
              "entry, and it is used. Two stops are offered, the pullback's low is used (10 to 40 points). Half at each target, 9:20 to 14:45 and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 1, 3); a, b, z, r = H.ind("ema", 9), H.ind("ema", 21), H.ind("ema", 200), H.ind("rsi", 14); out = []; n = len(H.c); k = Q["slope"]
    with np.errstate(invalid="ignore"): sg = np.sign(a - b)
    ok = np.flatnonzero(np.isfinite(sg) & (sg != 0)); X = [(int(ok[q]), int(sg[ok[q]])) for q in range(1, len(ok)) if sg[ok[q]] != sg[ok[q - 1]]]; t = set(H.today("09:20", "14:45"))
    for q in range(1, len(X)):
        (y, _x), (x, s) = X[q - 1], X[q]
        if x + Q["wait"] < H.off or not (s * (H.c[y:x + 1] - z[y:x + 1]) > 0).all(): continue            # the pullback stayed on the trend's side of the 200 EMA
        for i in range(x + 1, min(x + 1 + Q["wait"], n)):
            if not np.isfinite(H.c[i]): continue
            if sg[i] != s: break                                                                # crossed back
            if P.color(H, i) != s or not s * (H.c[i] - (max(a[i], b[i]) if s > 0 else min(a[i], b[i]))) > 0: continue
            w = H.atr(i - 1); w5 = np.nansum(H.h[i - 4:i + 1] - H.l[i - 4:i + 1]); body = np.nansum(np.abs(H.c[i - 4:i + 1] - H.o[i - 4:i + 1]))
            if i in t and s * (H.c[i] - z[i]) >= Q["near"] * w and s * (H.c[i] - a[i]) <= Q["far"] * w and s * (z[i] - z[i - k]) > 0 and s * (r[i] - 50) > 0 and body >= Q["wick"] * w5:
                m = int(H.m[i]); c = float(D.Cf[m]); v = P.stop_by(D, s, m, float(np.nanmin(H.l[y:i + 1]) if s > 0 else np.nanmax(H.h[y:i + 1])))
                out.append(I(D, s, m, v, rr=1.0, itgt2=c + s * 2 * abs(c - v), tag="9 back through 21"))
            break                                                                               # only the first confirming candle counts
    return out


# --------------------------------------------------------------------------------------- R2-250: two Supertrends, held for days
S60, S15, FIVE = (31, 5.0), (125, 5.0), 5.0


def _row(D, tf, i0, n, k):
    """tf-minute candles from session i0 to today with their Supertrend -> (minute each is known at, counted from session i0; high, low, line, direction, day, candle)"""
    B, T_, (ln, dr), (a, b) = D.IX.bars_all(tf), D.bars(tf), D.IX.series("st", tf, n, k), D.ind("st", tf, n, k); cat = lambda old, new: np.concatenate([old[i0:D.ix].ravel(), new])
    g = (np.arange(D.ix - i0 + 1)[:, None] * 375 + B["e"][None, :]).ravel(); d = cat(dr, b); w = np.isfinite(cat(B["c"], T_.c)) & np.isfinite(d)
    return g[w], cat(B["h"], T_.h)[w], cat(B["l"], T_.l)[w], cat(ln, a)[w], d[w], w


def _campaign(D, nd=30):
    """the trader's trades on NIFTY itself over the last nd sessions -> those that begin today: [(minute, side, level broken, stop, words)]"""
    i0 = max(D.ix - nd, 0); g6, h6, l6, _a, d6, w6 = _row(D, 60, i0, *S60); g5, h5, l5, n5, d5, _b = _row(D, 15, i0, *S15); X = D.IX.X
    if not len(g6) or not len(g5): return []
    at = np.concatenate([D.IX.series("atr", 60, S60[0])[i0:D.ix].ravel(), D.ind("atr", 60, S60[0])])[w6]; hi, lo = np.concatenate([X[i0:D.ix, :, 1].ravel(), D.H]), np.concatenate([X[i0:D.ix, :, 2].ravel(), D.L])
    N, t0 = len(hi), (D.ix - i0) * 375; q5 = np.searchsorted(g5, np.arange(N)) - 1; line, way = np.where(q5 >= 0, n5[q5], np.nan), np.where(q5 >= 0, d5[q5], 0)      # the 15-minute line as it stood before each minute
    ev = [(int(g6[i]), 0, int(d6[i]), float(h6[i] if d6[i] > 0 else l6[i]), float(at[i])) for i in range(1, len(g6)) if d6[i] != d6[i - 1]]
    ev += [(int(g5[i]), 1, int(d5[i]), float(h5[i] if d5[i] > 0 else l5[i]), float(at[max(np.searchsorted(g6, g5[i], side="right") - 1, 0)])) for i in range(1, len(g5)) if d5[i] != d5[i - 1]]
    big = int(d6[0]); plan = pos = None; n = q = 0; out = []
    for g, kind, s, lv, rk in sorted(ev) + [(N - 1, 2, 0, 0.0, 0.0)]:
        while q <= g:
            if pos is None:
                if plan is None or n >= 2: break
                u, v, risk, word = plan
                with np.errstate(invalid="ignore"): f = np.flatnonzero(hi[q:g + 1] > v if u > 0 else lo[q:g + 1] < v)
                if not len(f): break
                f = q + int(f[0]); n += 1
                if n == 1: st, first = v - u * risk, f
                else: st = float(np.nanmin(lo[first:f + 1]) - 1 if u > 0 else np.nanmax(hi[first:f + 1]) + 1)       # the swing of the trade that was stopped
                pos = [u, v, st, None]; q = f + 1
                if f >= t0: out.append((f - t0, u, v, st, word if n == 1 else "same break again after a stop"))
            else:
                u, v, st, five = pos; good, bad = (hi[q:g + 1], lo[q:g + 1]) if u > 0 else (lo[q:g + 1], hi[q:g + 1])
                with np.errstate(invalid="ignore"):
                    if five is None: f = np.flatnonzero(u * (good - v) >= FIVE * abs(v - st)); five = q + int(f[0]) if len(f) else None
                    k = np.arange(q, g + 1); hit = u * (bad - st) <= 0
                    if five is not None: hit |= (k > five) & ((u * (bad - line[q:g + 1]) <= 0) | (way[q:g + 1] == -u))
                f = np.flatnonzero(hit)
                if not len(f): pos[3] = five; break
                f = q + int(f[0]); q = f + 1; pos = None
                if five is not None and f > five: plan = None                                  # trailed out: the next one needs a new 15-minute turn
        q = max(q, g + 1)
        if kind == 0:
            big, plan, n = s, (s, lv, rk, "1-hour Supertrend turned"), 0; pos = None if pos and pos[0] == -s else pos
        elif kind == 1: plan, n = ((s, lv, rk, "15-minute Supertrend back with the hour"), 0) if s == big else (None, n)
    return out


def _ride(D, Q, pos, m):
    """after five times the risk the 15-minute Supertrend is the hard stop; a turn of the 1-hour one ends the trade as well"""
    s, x = pos.s, pos.x; G, H = P.hist(D, 60, 3), P.hist(D, 15, 3); i = P.at(G, m)
    if i >= 0 and G.ind("st", *S60)[1][i] == -s: return "1-hour Supertrend turned"
    v, b = (D.H[m], D.L[m]) if s > 0 else (D.L[m], D.H[m])
    if x.get("on"):
        ln, dr = H.ind("st", *S15); i = P.at(H, m - 1)
        if dr[i] == -s or s * (b - ln[i]) <= 0: return "15-minute Supertrend after 5 times the risk"
    elif s * (v - pos.ref) >= FIVE * abs(pos.ref - pos._p["it"]["istop"]): x["on"] = 1
    return None


@strat("R2-250", "1-hour and 15-minute Supertrend held for days, stop one hourly ATR", "buy", manage=_ride,
       P=dict(expiry="next", maxn=2),
       notes="The 1-hour Supertrend (31, 5) gives the direction. When it turns up, the break of that candle's high buys the ATM call of next week, stop one hourly ATR (31) under the break. "
             "While the hour stays up, every new upturn of the 15-minute Supertrend (125) gives another trade at the break of its candle; signals against the hour are skipped. After a stop with "
             "the trend unchanged the same high is bought once more, with the stop under the swing low since the first entry. No target: once NIFTY has made five times the risk, the 15-minute Supertrend "
             "is the hard stop. The mirror buys the put. Trades run over days, at most to the option's expiry.",
       filled="The trader plays it with synthetic futures (a call bought and a put sold) and says options should not be bought alone for this; this desk only buys, so the ATM option of next "
              "week is bought and time decay is not avoided. NIFTY's own chart replaces the continuous future. The multiplier of the 15-minute Supertrend is not said: 5, as on the hour. A turn of the "
              "1-hour Supertrend against the trade also closes it, and the option's expiry ends it (5 to 9 sessions; the trader speaks of 2 to 4 days). A break counts at any minute of the day, as an order "
              "resting there would; two entries a day at most are ours. Smaller size for wider stops is not played: one lot.")
def _(D, Q):
    return [I(D, s, m, st, ref=lv, carry="expiry", tag=w) for m, s, lv, st, w in _campaign(D) if 2 <= s * (D.Cf[m] - st) <= 600]


# --------------------------------------------------------------------------------------- R2-264: Fibonacci with the 9 EMA
FIB = (.236, .382, .5, .618, .786, 1.0)


@strat("R2-264", "Fibonacci pullback, entry when the 9 EMA crosses back through a line", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, leg=3.0, under=.6, look=75),
       notes="5-minute NIFTY. After a swing up with the candles above the 9 EMA, Fibonacci lines (23.6, 38.2, 50, 61.8, 78.6%) are drawn from the swing low to the swing high. The price comes "
             "back to at least one line; a touch is no entry. Only when the 9 EMA itself then crosses a line upwards is the ATM call bought, on the next candle. The stop is at the next line "
             "below, the target 1:2. If the EMA turns before it has crossed a line there is no trade. The mirror after a swing down buys the put.",
       filled="Index, timeframe and option are not named: NIFTY on 5 minutes and the ATM option of this week. The swing was picked by eye: here it is the last turning low and turning high (each beyond the "
              "three candles beside it), at least three average candles tall, with 60% of its candles on the right side of the EMA. The lines count until the price passes either end of "
              "the swing, at most 75 candles, and one swing gives one trade. The stop is at least 10 and at most 80 NIFTY points away. Of the two targets shown for buys, 1:2 is used, not the 0% line. "
              "Two trades a day and 9:20 to 14:45 are ours.")
def _(D, Q):
    H = P.hist(D, 5); e, h, l, c, S, out = H.ind("ema", 9), H.h, H.l, H.c, P.swings(H, 3), []; t = set(H.today("09:20", "14:45")); n = len(c)
    for q, (b, pb, s, known) in enumerate(S):
        if b + Q["look"] < H.off: continue
        a = next((x for x in reversed(S[:q]) if x[2] == -s and x[0] < b), None)
        if a is None or abs(pb - a[1]) < Q["leg"] * H.atr(b): continue
        a, pa = a[:2]; z = (h if s > 0 else l)[a:b + 1]; y = (l if s > 0 else h)[a:b + 1]
        if s * (pb - (np.nanmax(z) if s > 0 else np.nanmin(z))) < 0 or s * ((np.nanmin(y) if s > 0 else np.nanmax(y)) - pa) < 0 or np.mean(s * (c[a + 1:b + 1] - e[a + 1:b + 1]) > 0) < Q["under"]: continue
        L = [P.fib(pa, pb, x) for x in FIB]; near = False
        for i in range(b + 1, min(b + 1 + Q["look"], n)):
            if not np.isfinite(c[i]) or s * ((h[i] if s > 0 else l[i]) - pb) > 0 or s * ((l[i] if s > 0 else h[i]) - pa) < 0: break       # past an end of the swing
            near = near or s * ((l[i] if s > 0 else h[i]) - L[0]) <= 0
            if not near or i < known or s * (c[i] - e[i]) <= 0: continue
            k = next((k for k in range(5) if s * (e[i] - L[k]) > 0 >= s * (e[i - 1] - L[k])), None)                                       # the line crossed, the one nearest to the swing's end first
            if k is None: continue
            if i in t: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, L[k + 1], most=80), rr=Q["rr_t"], tag=f"9 EMA through the {100 * FIB[k]:.1f}% line"))
            break
    return sorted(out, key=lambda it: it["m"])


# --------------------------------------------------------------------------------------- R2-267: Heikin Ashi
@strat("R2-267", "Trend by highs and lows, entry when Heikin Ashi resumes, 15-minute", "buy",
       P=dict(days="no_exp", maxn=2, t0="09:20", t1="14:45", wick=.03, calm=.7),
       notes="15-minute NIFTY. Normal candles must show higher highs and higher lows. Then, on Heikin Ashi candles, one or more small red ones are waited for, and the first green one without a wick "
             "under its body buys the ATM call; a green one with such a wick is passed over. The stop is under the recent higher low, not under the candle. Half leaves at 1:2, the rest when two red Heikin "
             "Ashi candles come in a row. Lower highs and lower lows give the mirror with the put. No trade on expiry day, without a trend or in a quiet market, two trades a day at most.",
       filled="Taught on Bitcoin and said to work on NIFTY. The video names no option: the ATM option of this week is bought. The trader wants at least 1:2 and also holds until two opposite candles: so half is "
              "booked at 1:2 and all of the rest follows the candles. Trend: the last two turning highs and lows (beyond two candles on each side) both rise or both fall. 'Small' pullback "
              "candles: bodies on average no bigger than those of the trend candles before. A wick of up to 3% of the candle counts as none. Low volatility: average candle under 70% of its five-day mean. "
              "'Wicks grow and the structure breaks' is left to the stop. Stop 10 to 80 NIFTY points; 9:20 to 14:45 is ours.")
def _(D, Q):
    H = P.hist(D, 15, 6); o, h, l, c = H.ind("ha"); out = []; n = len(c)
    with np.errstate(invalid="ignore"): col = np.nan_to_num(np.sign(c - o)); wide = np.nanmean([H.atr(i) for i in range(14, n)]) if H.off <= 14 else np.nanmean([H.atr(i) for i in range(14, H.off)])
    def firm(i, s): return col[i] == s and (o[i] - l[i] if s > 0 else h[i] - o[i]) <= Q["wick"] * (h[i] - l[i])
    two = {s: sig_from(D, 15, [col[i] == -s and col[i - 1] == -s for i in range(H.off, n)]) for s in (1, -1)}
    for i in H.today("09:20", "14:45"):
        s = P.structure(H, i)
        if not s or not firm(i, s) or H.atr(i) < Q["calm"] * wide: continue
        j = i - 1
        while j > 0 and col[j] == s and not firm(j, s): j -= 1                                 # weak candles of the trend's colour are passed over
        a = j
        while a > 0 and col[a] == -s: a -= 1
        b = a
        while b > 0 and col[b] == s: b -= 1
        if a == j or b == a: continue                                                          # no pullback
        if np.mean(np.abs(c - o)[a + 1:j + 1]) > np.mean(np.abs(c - o)[b + 1:a + 1]): continue
        k = P.last_swings(H, i, s, 1)[0][0]; m = int(H.m[i]); x = float(D.Cf[m]); st = P.stop_by(D, s, m, float(np.nanmin(H.l[k:i + 1]) if s > 0 else np.nanmax(H.h[k:i + 1])), most=80)
        out.append(I(D, s, m, st, rr=2.0, itgt2=None, sig=two[s], tag="Heikin Ashi back in the trend"))
    return out
