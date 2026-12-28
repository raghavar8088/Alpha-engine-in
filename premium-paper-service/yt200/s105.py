"""Coder 105 (batch R2-B62): R2-321 (opening inside bar, entry on the retest), R2-322-1 (total open interest and the ATM option as Renko charts with Donchian channels),
R2-323-1 and -2 (1-minute channel or triangle with the neckline; inside candles as a flag), R2-324-1 and -2 (trending OI pullback bought in steps; two candle theory)."""
import math

import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, skip, T, I, opt_intent, legs_intent, strike_round, vwap_arr


def _order(out): return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-321
def _range_retests(H, hi, lo, idx, tol, away):
    """follows the range hi .. lo candle by candle: a close beyond one end is the break, a close back inside by more than tol ends it. A retest: the price has been `away` points
    beyond the broken end, comes back to within tol of it and closes in the direction of the break -> ([(i, s, level)], {i: (s, level, has been away since the break)})"""
    s, lv, far, ran, out, st = 0, np.nan, False, False, [], {}
    for i in idx:
        c = H.c[i]
        if s and s * (c - lv) < -tol: s, far, ran = 0, False, False
        if not s: s = 1 if c > hi else -1 if c < lo else 0; lv = hi if s > 0 else lo
        elif far and (H.l[i] <= lv + tol if s > 0 else H.h[i] >= lv - tol) and s * (c - lv) > 0 and s * (c - H.o[i]) > 0: out.append((i, s, lv)); far = False
        if s and s * ((H.h[i] if s > 0 else H.l[i]) - lv) >= away: far = ran = True
        st[i] = (s, lv, ran)
    return out, st


@strat("R2-321", "Opening inside bar: break of its range, bought on the retest", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", tol=.0005, away=.001, sl=10.0, tp=20.0, near=2.0),
       notes="The second NIFTY candle of the day lies inside the first one (1-minute chart, or else 5-minute). The high and the low of that first candle are the levels, and the side on which a candle first closes "
             "beyond them gives the direction. The break itself is not bought: the price must run away from the level, come back to it and turn there. Then the option whose strike is nearest to the level is bought, "
             "the put after a break of the low, the call after a break of the high. The same trade is taken when that option's own chart breaks a resistance and then finds support at it; the stop is 10 points of premium, the target 20.",
       filled="How close is a retest, and from how far, is not said: the price must first be 0.1% (about 25 points) beyond the level, come back to within 0.05% (12 points) and close in the direction of the break. A "
              "close back inside the range ends the break, the next one counts afresh. The stop is told as 7 to 10 points at most: 10 is used. No exit is taught (the example ran about 90 points): the target is 2 x "
              "the risk, 20 points. The option's own chart is read on 5 minutes: a close above its last turning high, then a return to within 2 points of it. This week's expiry, two trades a day and the hours "
              "(9:20 to 14:45, out at 15:15) are ours.")
def _(D, Q):
    H = None
    for tf in (1, 5):                                                         # the 1-minute chart of the video first, the 5-minute one if it has no inside bar
        X = P.hist(D, tf, 1); a = X.off
        if np.isfinite(X.c[a:a + 2]).all() and P.inside(X, a + 1): H = X; break
    if H is None: return []
    hi, lo = float(H.h[a]), float(H.l[a]); out = []
    back, st = _range_retests(H, hi, lo, [i for i in H.today("09:15", "14:45") if i > a + 1], Q["tol"] * hi, Q["away"] * hi)
    def buy(s, m, lv, tag):
        K = strike_round(lv)
        if D.quoted(s, K, m): out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=tag))
    for i, s, lv in back: buy(s, int(H.m[i]), lv, f"retest of the opening candle's {'high' if s > 0 else 'low'}")
    for s, lv in sorted({z[:2] for z in st.values() if z[0]}):                # the same on the option's own chart while the break stands
        X = P.opt_chart(D, s, strike_round(lv), 0, 5, 1)
        for j in X.today("09:20", "14:45") if X is not None else []:
            top = P.bos(X, j, 1, 2); r = P.retest_at(X, top, 1, j, tol=Q["near"] / top) if top else None
            if r is None: continue
            m = int(X.m[r]); z = st.get(P.at(H, m))
            if z is not None and z == (s, lv, True): buy(s, m, lv, "the option finds support at its broken resistance")
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-322
def _renko(x, step, n):
    """Renko chart of the positive series x, each brick `step` high (in logs), with a Donchian channel of its last n bricks -> (last [len]: +1 / -1 while the newest brick lies at the
    upper / lower edge of the channel, else 0; low [len]: the channel's lower edge, as a price; both from the n-th brick on)"""
    last, low = np.zeros(len(x), int), np.full(len(x), np.nan); f = np.flatnonzero(np.isfinite(x))
    if not len(f): return last, low
    y = (np.log(np.maximum(x[f], 1e-9)) / step).tolist(); top = math.floor(y[0]); bot = top; ix, t = [], []
    for i, v in zip(f.tolist(), y):                                           # a brick is one unit high; a turn needs a full brick beyond the last one
        if v >= top + 1: k = math.floor(v); t.extend(range(top + 1, k + 1)); ix.extend([i] * (k - top)); bot, top = k - 1, k
        elif v <= bot - 1: k = math.ceil(v); t.extend(range(bot, k, -1)); ix.extend([i] * (bot - k)); bot, top = k, k + 1
    if len(t) < n: return last, low
    t = np.array(t); w = np.lib.stride_tricks.sliding_window_view(t, n); hi, lo = w.max(1), w.min(1) - 1; z = np.where(t[n - 1:] == hi, 1, np.where(t[n - 1:] - 1 == lo, -1, 0))
    q = np.searchsorted(ix, np.arange(len(x)), side="right") - n; g = q >= 0; last[g], low[g] = z[q[g]], np.exp(lo[q[g]] * step)
    return last, low


def _open_pair(D, K):
    """the open calls and puts of strike K (this week's expiry) minute by minute, each last known number carried on: the session before in front of today; 0 for both while one is unknown"""
    k = ("s105oi", K)
    if k not in D._oc:
        r = []
        for s in (1, -1):
            a, b = D.opt_prev(s, K, 0, 1), D.opt(s, K, 0); x = np.full(750, np.nan)
            if a is not None: x[:375] = E.ffill(a["oi"])
            if b is not None: x[375:376 + D.upto] = E.ffill(b["oi"][:D.upto + 1])
            r.append(x)
        ok = np.isfinite(r[0]) & np.isfinite(r[1]); D._oc[k] = tuple(np.where(ok, x, 0.0) for x in r)
    return D._oc[k]


def _toi_side(D, K0, step, n, each=6):
    """the edge of its Donchian channel that the TOI line of strike K0 touched last, at the end of each minute of today: +1 upper, -1 lower, 0 none yet"""
    k = ("s105toi", K0)
    if k not in D._oc:
        L = [_open_pair(D, K) for K in range(K0 - 50 * each, K0 + 50 * each + 1, 50)]; c, u = sum(x[0] for x in L), sum(x[1] for x in L); x = np.where((c > 0) & (u > 0), u / np.maximum(c, 1), np.nan)
        z = _renko(x, step, n)[0]; j = np.maximum.accumulate(np.where(z != 0, np.arange(len(z)), 0)); D._oc[k] = z[j][375:]
    return D._oc[k]


def _option_renko(D, s, K, step, n):
    """(newest brick at the channel's edge, lower edge) of an option's own Renko chart at the end of each minute of today, or None"""
    k = ("s105opt", s, K)
    if k not in D._oc:
        X = P.opt_chart(D, s, K, 0, 1, 1); r = None if X is None else _renko(X.c, step, n); D._oc[k] = None if r is None else tuple(z[X.off:] for z in r)
    return D._oc[k]


def _box(D, Q, name): return math.log(1 + Q[name][1 if D.is_exp else 0])


def _with_the_channel(D, Q, pos, m):
    """the stop, one brick under the lower edge of the option's channel, follows that edge upwards"""
    g = next((i for i, z in enumerate(pos.legs) if z["open"]), None); r = _option_renko(D, pos.s, pos.legs[0]["K"], _box(D, Q, "opt"), Q["n_opt"]); x = pos.x
    if g is None or r is None: return None
    if np.isfinite(r[1][m]): x["st"] = max(x.get("st", 0.0), float(r[1][m]) * math.exp(-_box(D, Q, "opt")))
    return "trailing stop under the option's channel" if (pos.legs[g]["stop"] or 0) + .05 < x.get("st", 0.0) >= pos.price(g, m) else None


@strat("R2-322-1", "Total open interest and the ATM option on Renko, Donchian channel breakout", "buy", manage=_with_the_channel,
       P=dict(strike="sig", maxn=2, t0="09:29", t1="14:45", toi=(.005, .01), n_toi=40, opt=(.01, .02), n_opt=28),
       notes="Two Renko charts made of 1-minute prices, from 9:30 on. The first shows the total open interest of 13 strikes: the at-the-money one, six above and six below, with a Donchian channel of 40 bricks (brick "
             "0.5%, on expiry day 1%). When its bricks touch the lower edge the market is weak and the ATM put is watched, at the upper edge the ATM call. The second chart is that option itself (brick 1%, on expiry day "
             "2%) with a channel of 28 bricks: the option is bought when its bricks touch the upper edge. The stop is one brick below the lower edge and is trailed; half is sold at 1:1, half at 1:2.",
       filled="The software's TOI line is not explained further: here it is open puts divided by open calls of the 13 strikes, which falls when the market gets weak. The side it shows holds until the other edge is "
              "touched. The ATM strike is that of the moment, as in the trader's afternoon example. How to trail is not said: the stop stays one brick under the channel's lower edge as that rises. Both charts start with "
              "the day before. The D-Smart line of the software is on the chart but has no part in the rule as told, and targets from Renko counts are only mentioned: both are left out. A break that is already "
              "running at 9:30 is taken then. Last entry 14:45, two trades a day and the exit at 15:15 are ours. The selling of options, shown as the mirror, is not played.")
def _(D, Q):
    a, b = T("09:30") - 1, min(T("14:45"), D.upto); out = []
    if b < a: return []
    at = {m: D.atm(m) for m in range(a, b + 1)}; step = _box(D, Q, "opt")
    for K in sorted(set(at.values())):
        cue = _toi_side(D, K, _box(D, Q, "toi"), Q["n_toi"]); ms = [m for m in at if at[m] == K]
        for s in (1, -1):
            r = _option_renko(D, s, K, step, Q["n_opt"]) if (cue[ms] == s).any() else None
            if r is None: continue
            up = (r[0] > 0) & (cue == s)
            for m in ms:
                if not up[m] or (m > a and up[m - 1]): continue
                p, st = float(D.opt(s, K, 0)["cf"][m]), float(r[1][m]) * math.exp(-step)
                if p - st >= .5: out.append(opt_intent(s, m, K, 0, stop=st, tgt=p + (p - st), ptgt2=p + 2 * (p - st), tag="option breaks its channel with the TOI line"))
    return _order(out)


skip("R2-322-2", "This is the option seller's mirror of R2-322-1 (the ATM option is sold when its bricks break the lower edge); only the buying of options is played.")


# ------------------------------------------------------------------------------------------------------ R2-323
def _bias(D):
    """the day's side after each finished 5-minute candle [375]: +1 / -1 = the last marked level that a 5-minute close went through was passed upwards / downwards, 0 before the
    first. The levels are marked before the open: yesterday's high, low, close, the 15-minute turning points of the last four days and the round hundreds"""
    if "s105bias" not in D._oc:
        b = np.zeros(375, int); B = D.bars(5); p, cur = D.PC, 0; L = np.array(P.sr(D, 0, own=False)) if np.isfinite(D.Cf[0]) else np.zeros(0)
        for j in np.flatnonzero(np.isfinite(B.c)):
            c = float(B.c[j]); hit = (L > min(p, c)) & (L < max(p, c)); cur = (1 if c > p else -1) if hit.any() else cur; p = c; b[int(B.e[j]):] = cur
        D._oc["s105bias"] = b
    return D._oc["s105bias"]


def _half_then_trail(D, Q, pos, m):
    """not ahead after five minutes: out. Half is sold on the first weaker bar of the momentum tool while ahead (or at its 5% target); after that the rest goes when a 1-minute candle
    closes beyond the far end of the candle before it, or when the momentum crosses zero"""
    s, L = pos.s, pos.legs; op = [i for i, g in enumerate(L) if g["open"]]; H = P.hist(D, 1, 1); h = H.ind("macd", 12, 26, 9)[2]; i = H.off + m
    if not op or m < 1 or not np.isfinite(D.C[m]): return None
    p = pos.price(op[0], m)
    if len(op) == 2:
        if m == pos.m0 + Q["slow"] and p <= L[0]["in"]: return "no move within five minutes"
        return [("close", 0, "half sold on the first weaker momentum bar")] if p > L[0]["in"] and 0 < s * h[i] < s * h[i - 1] else None
    if s * h[i] < 0: return "momentum through zero"
    return "candle before it broken" if s * (D.C[m] - (D.L[m - 1] if s > 0 else D.H[m - 1])) < 0 else None


def _line3(H, i, side, k, tol):
    """a border as the trader draws it: three turning points in a row on one line, the middle one within tol points of it -> (its price at candle i, slope, the last turning point)"""
    L = P.last_swings(H, i, side, 3, k, today=True)
    if len(L) < 3: return None
    (c, z), (b, y), (a, x) = L; g = (z - x) / (c - a); return (z + g * (i - c), g, z) if abs(x + g * (b - a) - y) <= tol else None


def _inside_before(H, i, n, most=12):
    """True when at least the n candles right before candle i keep their bodies inside the high and low of the candle they follow"""
    for q in range(i - n - 1, max(i - most - 1, H.off) - 1, -1):
        w = slice(q + 1, i)
        if np.minimum(H.o[w], H.c[w]).min() >= H.l[q] and np.maximum(H.o[w], H.c[w]).max() <= H.h[q]: return True
    return False


@strat("R2-323-1", "1-minute channel or triangle and neckline broken, also on the option chart", "buy", manage=_half_then_trail,
       P=dict(strike="sig", expiry="next_exp", maxn=2, t0="09:20", t1="14:45", k=2, tol=4.0, widen=.3, n=2, wick=.5, far=40.0, book=.05, slow=5),
       notes="A 5-minute NIFTY close through a marked level sets the side of the day: below it only puts are looked for, above it only calls. On the 1-minute chart price then forms a channel or a triangle with at least "
             "two inside candles at its end. The put is bought when a 1-minute candle closes below the lower line and also below the last turning low, the neckline, while the put's own 1-minute chart breaks out of "
             "its falling line; the option may confirm one candle later. The stop lies behind the broken line; half is sold at 5% profit or on the first weaker momentum bar, the rest is trailed candle by "
             "candle, and a trade that is not ahead after five minutes is closed. The mirror buys the call.",
       filled="The lines were drawn by hand: here three turning points in a row (two candles on each side) within 4 points of one line make the border that breaks, the last two on the other side the second line, and the "
              "two may not run apart. Marked levels: yesterday's high, low and close, 15-minute turning points and round hundreds. The momentum tool (PMP) is the channel's own: the MACD histogram (12, 26, 9) on "
              "1 minute stands in, a shrinking bar is its grey bar. The stop is only told for another trade (behind the line; no trade when that is too far): 10 to 40 NIFTY points, farther is left out. Of 5% to 10% the "
              "first is used. A wick of more than half the breaking candle is a 'big wick'. The M pattern at a resistance made the example stronger and is not asked for; the call against a falling day, from 24,000, is called "
              "very risky and left out. That little comes after two or three strong moves, or after 12:30, is a feeling without a rule, as the trader says, and left out too. The option nearest to NIFTY is "
              "bought, this week's, on expiry day next week's, as taught. Last entry 14:45 and the exit at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); b = _bias(D); out = []; e = 1 if D.is_exp else 0; wait = None
    def option_breaks(s, K, m):
        X = P.opt_chart(D, s, K, e, 1, 1); a = P.trendline(X, X.off + m, 1, 2) if X is not None else None; return a is not None and X.c[X.off + m] > a[0]
    def buy(s, K, m, st): out.append(I(D, s, m, st, K=K, e=e, ptgt_x=Q["book"], ptgt2=None, tag="channel and neckline broken on both charts"))
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); c = float(H.c[i])
        if wait is not None:                                                  # NIFTY broke one candle ago, the option had not yet
            s, K, lv, edge, m0 = wait; wait = None
            if m == m0 + 1 and s * (c - lv) > 0 and b[m] == s and s * (c - edge) <= Q["far"] and option_breaks(s, K, m): buy(s, K, m, P.stop_by(D, s, m, edge)); continue
        s = int(b[m]); A = _line3(H, i, s, Q["k"], Q["tol"]) if s else None
        if A is None: continue
        U = P.trendline(H, i, -s, Q["k"]); lv, lv1 = s * max(s * A[0], s * A[2]), s * max(s * (A[0] - A[1]), s * A[2])
        if U is None or not s * (A[0] - U[0]) > 0 or s * (A[1] - U[1]) > Q["widen"] or not (s * (c - lv) > 0 and s * (H.c[i - 1] - lv1) <= 0): continue
        tail = (H.h[i] - max(H.o[i], c)) if s > 0 else (min(H.o[i], c) - H.l[i])
        if tail > Q["wick"] * P.rng(H, i) or s * (c - A[0]) > Q["far"] or not _inside_before(H, i, Q["n"]): continue
        K = D.atm(m)
        if not D.quoted(s, K, m, e): continue
        if option_breaks(s, K, m): buy(s, K, m, P.stop_by(D, s, m, A[0]))
        else: wait = (s, K, lv, A[0], m)
    return out


def _flag(H, i, n, s, big, most=15):
    """candle i is the first to close beyond the end of a strong candle in direction s that n to `most` quiet candles follow: they all close inside that candle, except single pokes
    over its other end that come straight back -> index of the strong candle, or None"""
    for q in range(i - n - 1, max(i - most - 1, H.off) - 1, -1):
        if P.strong(H, q, .6, big) != s: continue
        c, end, far = H.c[q + 1:i], (H.h[q] if s > 0 else H.l[q]), (H.l[q] if s > 0 else H.h[q]); out = s * (c - far) < 0
        if s * (H.c[i] - end) > 0 and not (s * (c - end) > 0).any() and not (out[1:] & out[:-1]).any() and not out[-1]: return q
    return None


@strat("R2-323-2", "Inside candles as a flag after a strong move, break of the move's end", "buy", manage=_half_then_trail,
       P=dict(strike="sig", expiry="next_exp", maxn=2, t0="09:20", t1="14:45", big=1.5, book=.05, slow=5),
       notes="After the first five minutes a 5-minute NIFTY close through a marked level sets the side. Then a strong candle runs in that direction and the market pauses, the flag: at least five 1-minute candles, or four "
             "on the 2-minute chart, close inside that candle; one that pokes out on the other side and comes straight back counts as a wick. When a candle closes below the low of the strong candle the fall goes on "
             "and the ATM put is bought (mirror: the call). Half is sold at 5% profit or on the first weaker momentum bar, the rest is trailed candle by candle, and a trade that is not ahead after five minutes is "
             "closed.",
       filled="No stop is given: it stands behind the breaking candle, 10 to 40 NIFTY points away. How strong the first move must be is not said: a body of 60% and a range of 1.5 times the average of the 14 candles "
              "before. A pause of more than 15 candles is no flag any more. Marked levels: yesterday's high, low and close, 15-minute turning points and round hundreds. The momentum tool (PMP) is the channel's own: the "
              "MACD histogram (12, 26, 9) on 1 minute stands in, a shrinking bar is its grey bar. Only the falling side is shown: the call side is the mirror. It was shown at the open, but the trader uses the "
              "flag in general: here the whole day until 14:45. Of 5% to 10% the first is used. The ATM option of this week, on expiry day next week's, as taught. Exit at 15:15 is ours. The Sensex chart is played on NIFTY.")
def _(D, Q):
    b = _bias(D); out = []; e = 1 if D.is_exp else 0
    for tf, n in ((1, 5), (2, 4)):
        H = P.hist(D, tf, 1)
        for i in H.today("09:20", "14:45"):
            m = int(H.m[i]); s = int(b[m])
            if not s or P.color(H, i) != s or _flag(H, i, n, s, Q["big"]) is None: continue
            K = D.atm(m)
            if D.quoted(s, K, m, e): out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), K=K, e=e, ptgt_x=Q["book"], ptgt2=None, tag=f"flag of inside candles broken ({tf} minute)"))
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-324
def _trending(D):
    """the Trending OI tool, rebuilt, minute by minute [375]: contracts added since the open at the strike nearest to the opening price and seven on each side (this week), puts minus calls as a share of the larger
    number; below zero the calls are ahead. For 2 June 2026 it gives 9.6 against 11.6 crore just before 10:00, 8.0 against 14.0 at 10:26 and 11.5 against 15.4 at 12:43, where the video reads 9.5 / 11.5, 8 / 14.3
    and 11.2 / 14.9; the dated readings in six more videos of the channel fit closely too"""
    if "s105trend" not in D._oc:
        a = D.atm(0) if np.isfinite(D.Cf[0]) else D.atm(0, D.PC); t = {1: np.zeros(375), -1: np.zeros(375)}
        for K in range(a - 350, a + 351, 50):
            for s in (1, -1):
                o = D.opt(s, K, 0); x = E.ffill(o["oi"]) if o is not None else np.full(375, np.nan); ok = np.isfinite(x)
                if ok.any(): t[s] += np.where(ok, x - x[int(np.argmax(ok))], 0.0)
        b = np.maximum(abs(t[1]), abs(t[-1])); D._oc["s105trend"] = np.where(b > 0, (t[-1] - t[1]) / np.maximum(b, 1.0), 0.0)
    return D._oc["s105trend"]


def _lines(D): H = P.hist(D, 3); return H, *H.ind("st", 10, 3.0), vwap_arr(D)


def _far_end(D, s, m):
    """s x the far end (low for a call, high for a put) of the last 3-minute candle finished by the end of minute m"""
    B = D.bars(3); x = (B.l if s > 0 else B.h)[:B.at(m) + 1]; x = x[np.isfinite(x)]; return float(s * x[-1]) if len(x) else -math.inf


def _by_steps(D, Q, pos, m, levels):
    """two single lots are held; levels: the NIFTY prices, fixed before the entry, at which 4 and then 8 more are bought. The added lots all go once the option is a little above the average price paid. If none
    were needed one lot goes when the option is `book` ahead, and the other is not kept below its cost. From then on nothing is added, and what is left goes when NIFTY passes the far end of the last finished
    3-minute candle (this stop only moves in the trade's favour)"""
    s, x, L = pos.s, pos.x, pos.legs; o = [i for i, g in enumerate(L) if g["open"] and not g.get("why")]; far = D.L[m] if s > 0 else D.H[m]
    if not o or not np.isfinite(far): return None
    p = pos.price(o[0], m); more = [i for i in o if L[i]["lots"] > 1]
    if "tr" in x:
        if s * far <= x["tr"]: return "stop trailed candle by candle"
        if p <= x.get("cost", 0.0): return "back at the price paid"
        x["tr"] = max(x["tr"], _far_end(D, s, m)); return [("close", i, "added lots sold") for i in more] or None
    avg = sum(g["in"] * g["lots"] for g in L) / sum(g["lots"] for g in L)
    if p >= avg * (1 + Q["over" if more else "book"]):
        x["tr"] = _far_end(D, s, m)
        if more: return [("close", i, "added lots sold above the average price") for i in more]
        x["cost"] = avg; return [("close", o[0], "one lot sold as it moved away")]
    for k, (lv, n) in enumerate(levels):
        if not x.get(f"add{k}") and s * (far - lv) <= 0: x[f"add{k}"] = 1; return [("open", s, L[0]["K"], 1, 0, n)]
    return None


def _lines_then_low(D, Q, pos, m):
    H, ln, _dr, vw = _lines(D); s, q = pos.s, pos.m0; hi, lo = P.so_far(D, q); a, b = s * float(ln[P.at(H, q)]), s * float(vw[q])
    return _by_steps(D, Q, pos, m, [(s * min(a, b) + s * Q["near"], 4), ((lo if s > 0 else hi) + s * Q["near"], 8)])


@strat("R2-324-1", "Trending OI near 50% apart: pullback to Supertrend and VWAP bought in steps", "buy", manage=_lines_then_low,
       P=dict(maxn=2, t0="09:30", t1="14:45", diff=.44, near=5.0, move=1.5, under=5.0, book=.08, over=.02),
       notes="3-minute NIFTY stands above Supertrend (10, 3) and VWAP, and since the open clearly more puts than calls were added near the money: a difference close to 50%, 14.3 against 8 is enough. The next pullback is "
             "then bought in steps fixed before the entry: 2 lots of the ATM call at the nearer line (Supertrend in the video), 4 at the other one (VWAP), 8 near the day's low, with the stop 5 points under that low. If "
             "the open interest turns after that, nothing is sold for that reason: once the option is above the average price paid the added lots go, and the last two are trailed candle by candle. No trade between the "
             "two lines, and none when NIFTY is already farther from its open than its average day's range. Puts mirror it.",
       filled="The paid Trending OI tool does not say how it counts. It is rebuilt from the contracts added since the open at fifteen strikes around the opening price, the difference as a share of the larger side: for the "
              "video's day this gives 8.0 against 14.0 crore where the trader reads 8 against 14.3. The limit is their 6.3 of 14.3 = 44%, read from 9:30 on; it must be seen before the pullback, as in the example, and is void "
              "once both sides are equal. Near means within 5 points; a pullback must first have been 1.5 average candles away. If the price turns at the first line, one lot is sold when the option is 8% up (the channel's step "
              "in another video), the other is not kept below its cost and trailed, as in the trader's second trade that day. That Supertrend and VWAP lay far apart, a second reason not to chase, has no number and is left out; "
              "the round number only confirmed the day's low. The 3-minute chart is the one of the channel's other videos. Only the call is shown. Supertrend's settings, strike, last entry and two trades a day are ours; "
              "VWAP is NIFTY's average price, as it has no volume.")
def _(D, Q):
    H, ln, dr, vw = _lines(D); oi, top, t0, out = _trending(D), P.adr(D, 10), T("09:30"), []; was = ran = seen = 0
    for m in range(min(T("14:45"), D.upto) + 1):
        i, c = P.at(H, m), float(D.C[m]); s = int(dr[i]) if np.isfinite(dr[i]) else 0; x = s * oi[m] if m >= t0 - 1 else 0.0
        if s != was: was, ran, seen = s, 0, 0                                 # Supertrend turned: the new trend must run and show its open interest first
        seen = 1 if x >= Q["diff"] else 0 if x <= 0 else seen
        if not s or not np.isfinite(c): continue
        lv = s * max(s * float(ln[i]), s * float(vw[m])); far, back = (D.H[m], D.L[m]) if s > 0 else (D.L[m], D.H[m])
        if s * (far - lv) >= Q["move"] * H.atr(i): ran = 1
        if not (ran and seen) or m < t0 or s * (c - lv) <= 0 or s * (back - lv) > Q["near"] or s * (c - D.open) > top: continue
        hi, lo = P.so_far(D, m); ran = seen = 0; out.append(legs_intent(m, [(s, D.atm(m), 1, 0, 1)] * 2, dir=s, ref=c, istop=(lo if s > 0 else hi) - s * Q["under"], tag="pullback after an open-interest gap near 50%"))
    return out


def _inside_the_pair(D, Q, pos, m):
    H = P.hist(D, 3); s, i = pos.s, P.at(H, pos.m0); st = float((H.l if s > 0 else H.h)[i - 1])
    return _by_steps(D, Q, pos, m, [((pos.ref + st) / 2, 4), (st + s * Q["near"], 8)])


@strat("R2-324-2", "Two candle theory: two high-volume candles in a row beyond Supertrend and VWAP", "buy", manage=_inside_the_pair,
       P=dict(maxn=2, t0="09:30", t1="14:45", vol=1.5, back=20, near=5.0, book=.08, over=.02),
       notes="Two green 3-minute NIFTY candles in a row, both with high volume and both closing above Supertrend (10, 3) and VWAP, while more puts than calls were added near the money since the open; here a mild lead is "
             "enough. 2 lots of the ATM call are bought at the close of the second candle, the stop is the low of the first. When the price falls back into that range, 4 lots are added half-way to the stop and 8 just "
             "before it; they go as soon as the option is above the average price paid. When it runs at once, one lot is sold, the other is not kept below its cost and is trailed candle by candle. Two red candles below "
             "the lines buy the put, and there is no trade when NIFTY is already farther from its open than its average day's range.",
       filled="High volume means more than 125,000 in the video, the futures' volume. NIFTY itself has none: here each of the two candles has more than 1.5 times the average of today's candles before them (at most 20), "
              "counted in the contracts traded in this week's options near the money. On the video's own day this gives the signal where the trader shows it, with the candle of 12:45. The paid Trending OI tool is rebuilt as in "
              "R2-324-1. The 3-minute chart is the one of the channel's other videos. 'Just before' the stop is 5 points. 'Once it moves away' is taken as 8% of the premium, the channel's step in another video; how added "
              "lots are sold is told for the trader's other trade of that day and done the same way here. Supertrend's settings, strike, hours and two trades a day are ours; VWAP is NIFTY's average price.")
def _(D, Q):
    H, _ln, dr, vw = _lines(D); v = P.vol_bars(D, 3); oi, a, top = _trending(D), H.off, P.adr(D, 10); out = []
    for i in H.today("09:30", "14:45"):
        j, s, m = i - a, P.color(H, i), int(H.m[i]); c = float(H.c[i])
        if j < 4 or not s or P.color(H, i - 1) != s or not dr[i] == dr[i - 1] == s or s * (c - vw[m]) <= 0 or s * (H.c[i - 1] - vw[H.m[i - 1]]) <= 0: continue
        if not min(v[j], v[j - 1]) > Q["vol"] * v[max(j - 1 - Q["back"], 0):j - 1].mean() or s * (c - D.open) > top or s * oi[m] <= 0: continue
        out.append(legs_intent(m, [(s, D.atm(m), 1, 0, 1)] * 2, dir=s, ref=c, istop=float((H.l if s > 0 else H.h)[i - 1]), tag="two high-volume candles beyond Supertrend and VWAP"))
    return out
