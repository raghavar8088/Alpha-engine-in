"""Coder 81: R2-183 (trend line of four days and the second-last low), R2-192-2 (expiry-day move past a round figure after quiet days), R2-216 (the week's lines
from the option premium), R2-218-2 (big first-minute money, then trapped traders), R2-223 (triangle, the retest is bought), R2-224-1 (hourly Bollinger Band break),
R2-225-1 (retest of the broken level with the MACD bars), R2-225-2 (trend-line break, pullback candle, MACD cross), R2-229 (put-call ratio bands). None of the videos names an option."""
import math

import numpy as np

from yt200 import pats as P
from yt200.kit import strat, T, I


# ------------------------------------------------------------------------------------------------------ R2-183
def _slope_line(H, i, s, k=3):
    """the trend line known at candle i on the side a break in direction s would pass (s -1: under the lows, s 1: over the highs): it starts at the lowest turning
    low (highest turning high) of the sessions before today and runs under (over) every later one -> (index, price there, slope); None unless it rises (falls)"""
    L = [(a, s * p) for a, p, q, known in P.swings(H, k) if q == s and known <= i]; old = [x for x in L if x[0] < H.off]
    if not old: return None
    x1, y1 = max(old, key=lambda x: x[1]); g = [(y - y1) / (x - x1) for x, y in L if x > x1]
    return (x1, y1, max(g)) if g and max(g) < 0 else None


@strat("R2-183", "15-minute trend line and second-last swing low broken", "buy",
       P=dict(maxn=2, t0="09:29", t1="14:45", rr_t=2.0),
       notes="15-minute NIFTY of the last four sessions: while the market climbs, a trend line lies under its lows; it is the first support, the second-last turning low is the second one. When candles have closed "
             "below both, the buyers give up and new sellers come in: the ATM put is bought. If NIFTY closes back above the line before that, nothing is done. The mirror, a falling line over the highs and the "
             "second-last turning high, buys the ATM call. Stop beyond the candle that completed the break, target 2 x the risk, out at 15:15.",
       filled="The line was drawn by hand: here it starts at the lowest turning low of the four sessions before today and runs just under every later one; it must rise. A turning low is lower than the three "
              "candles on each side; the second-last is the last but one known when the line breaks. The video names no option, stop or target: the ATM option of this week, 10 to 40 NIFTY points, 2 x the risk. "
              "Only the fall is taught; the call is our mirror. Left out, as they described that week and not the rule: all four days inside one large red daily candle, and no break of the day before's low. That "
              "NIFTY also cools down at the upper end of the climb is only an observation. Hours to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 15, 4); c = H.c; out = []; day = set(H.today("09:29", "14:45")); end = max(day, default=-1)
    for s in (-1, 1):
        line = low = None; done = False                                       # line: the broken one; low: the second-last turning low (high) before its break
        for i in range(1, end + 1):
            if line is None:
                z = _slope_line(H, i, s)
                if z is None or not s * c[i] > z[1] + z[2] * (i - z[0]) or s * c[i - 1] > z[1] + z[2] * (i - 1 - z[0]): continue
                L = P.last_swings(H, i, s, 2, 3)
                if len(L) < 2: continue
                line, low, done = z, L[1][1], False
            elif s * c[i] <= line[1] + line[2] * (i - line[0]): line = None; continue
            if not done and s * (c[i] - low) > 0:
                done = True
                if i in day: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, float(H.h[i] if s < 0 else H.l[i])), rr=Q["rr_t"], tag="trend line and second-last low broken" if s < 0 else "trend line and second-last high broken"))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-192-2
@strat("R2-192-2", "Expiry-day break 50 points beyond a round figure after quiet days", "buy",
       P=dict(days="exp_only", maxn=2, t0="09:19", t1="14:45", back=5, wide=.021, over=50.0, rr_t=2.0),
       notes="Only on the day the weekly options expire, and only when NIFTY has gone sideways for days: the five sessions before closed within 2.1% of each other and none of them more than 50 points above a "
             "round figure. When a 5-minute candle then closes above that 50-point mark (26,050 for 26,000), the writers of calls run for cover and the move is fast: the ATM call is bought. A close 50 "
             "points under the round figure below the range buys the ATM put. Stop beyond the candle that broke out, target 2 x the risk, out at 15:15. Rare by nature: about one expiry day in three.",
       filled="The video names no option: the ATM option that expires that day is bought. The trader's round figures are thousands (25,000, 26,000); NIFTY is seldom near one on an expiry day, so every round "
              "hundred counts: the nearest one whose 50-point mark no close of the five sessions has passed. The pause of the example was 11 to 12 sessions without a close under 25,500 or over 26,050 "
              "(2.1%); here five such sessions are enough, or it would trade only a few times a year. No candle, stop or target is given: a 5-minute close, a stop 10 to 40 NIFTY points away, 2 x the risk. Only the call is taught; the put is the mirror, as they say that a "
              "breakdown after such days is just as fast. Their warning that sellers may push NIFTY back under the round figure later in the day has no rule: the stop covers it. The hours are ours.")
def _(D, Q):
    d = D.daily_series(Q["back"]); out = []
    if not D.is_exp or len(d) < Q["back"] or not np.isfinite(d).all() or d[:, 3].max() - d[:, 3].min() > Q["wide"] * D.PC: return []
    H = P.hist(D, 5); idx = H.today("09:19", "14:45")
    for s, x in ((1, float(d[:, 3].max())), (-1, float(d[:, 3].min()))):
        R = s * math.ceil((s * x - Q["over"]) / 100) * 100                    # the nearest round figure whose 50-point mark no close has passed
        i = P.break_at(H, R + s * Q["over"], s, idx)
        if i is not None: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, float(H.l[i] if s > 0 else H.h[i])), rr=Q["rr_t"], tag=f"{R + s * Q['over']:.0f} broken on expiry day"))
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------ R2-216
def _week_base(D):
    """what the week's lines are drawn from: (NIFTY's close on the last expiry day, the price of the new week's ATM call and put together at that close); None if it was not recorded"""
    if "s81 week" not in D._oc:
        r = None
        for k in range(1, 9):
            X = D.prev(k)
            if X is None or not X.is_exp: continue
            f = np.flatnonzero(np.isfinite(X.C))
            if len(f) and X.next == D.near:
                m = int(f[-1]); K = X.atm(m); a, b = X.opt(1, K, 1), X.opt(-1, K, 1)
                if a is not None and b is not None and np.isfinite(a["cf"][m] + b["cf"][m]): r = float(X.Cf[m]), float(a["cf"][m] + b["cf"][m])
            break
        D._oc["s81 week"] = r
    return D._oc["s81 week"]


@strat("R2-216", "Turn at the week's support and resistance lines, on expiry the way back to them", "buy",
       P=dict(maxn=2, t0="09:19", t1="14:45", s1=1.0, s2=1.85, s3=2.7, near=.0005),
       notes="Six lines stand for the whole week: three supports under and three resistances over NIFTY's close on the last expiry day. NIFTY at or below a support line is taken as bullish: a 5-minute candle that "
             "touches the line and closes green above it buys the ATM call. At a resistance line the mirror buys the ATM put. Between the lines there is no view and no trade. The stop lies beyond the line or the "
             "candle, the target is the next line; as that is far away, most trades end at the stop or at 15:15. On the expiry day NIFTY is expected to close at its line: only when it has gone beyond one, a "
             "candle that turns back buys the option towards the line, and the line is the target.",
       filled="The lines come from a paid calculator that says only that it uses the option greeks. Rebuilt here: the price of the new week's ATM call and put together at the last expiry day's close, taken 1, 1.85 and "
              "2.7 times each way. This gives the lines shown in the video (25,639 and 26,426, 23,155, 23,250, 23,788) to within about 25 points; the third is our guess, two equal steps on. The video names no option, "
              "entry, stop or strike: the ATM option of this week; a line counts as touched from 12 points away; the stop is 10 to 40 NIFTY points; on expiry a turn is a close beyond the candle before, and the line "
              "must be at least as far away as the stop. Left out: the 9:20 range and the trade finder of the same tool, taught in other lessons. Two trades a day and the hours are ours.")
def _(D, Q):
    b = _week_base(D)
    if b is None: return []
    H = P.hist(D, 5); out = []; L = {s: [b[0] - s * Q[k] * b[1] for k in ("s1", "s2", "s3")] for s in (1, -1)}        # s 1: the supports, -1: the resistances
    for i in H.today("09:19", "14:45"):
        m = int(H.m[i]); c = float(D.Cf[m])
        for s in (1, -1):
            far = float(H.l[i] if s > 0 else H.h[i])
            if D.is_exp:
                st = P.stop_by(D, s, m, far); g = [x for x in L[s] if s * (x - c) >= abs(c - st)]                      # the lines NIFTY has gone beyond
                if g and P.color(H, i) == s and s * (H.c[i] - (H.h[i - 1] if s > 0 else H.l[i - 1])) > 0: x = min(g, key=lambda z: abs(z - c)); out.append(I(D, s, m, st, tgt=x, tag=f"expiry day, back to the line at {x:.0f}"))
                continue
            x = next((x for x in L[s] if P.rejection(H, i, x, s, Q["near"] * c)), None)
            if x is None: continue
            st = P.stop_by(D, s, m, min(far, x) if s > 0 else max(far, x)); g = [z for z in L[1] + L[-1] if s * (z - c) >= abs(c - st)]
            out.append(I(D, s, m, st, tgt=min(g, key=lambda z: abs(z - c)) if g else None, tag=f"weekly {'support' if s > 0 else 'resistance'} {x:.0f} held"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-218-2
def _first_minute(X, width=5):
    """the money that went into this week's options in the day's first minute: price x contracts, calls and puts of the opening ATM strike and `width` strikes on each side"""
    if not np.isfinite(X.Cf[0]): return 0.0
    a = X.atm(0); L = [X.tape.q.get((X.near, float(K), c)) for K in range(a - 50 * width, a + 50 * width + 1, 50) for c in "CP"]     # one row a minute: price first, contracts so far last
    return sum(float(z[1, 0] * z[1, 4]) for z in L if z is not None and z[1, 0] > 0 and z[1, 4] > 0)


def _data_built(D, back=5):
    """True when that money is at least the average of the last `back` sessions (three must be recorded): the big players have built their positions at the open"""
    if "s81 built" not in D._oc:
        v = [_first_minute(X) for X in (D.prev(k) for k in range(1, back + 1)) if X is not None]; v = [x for x in v if x > 0]
        D._oc["s81 built"] = len(v) >= 3 and _first_minute(D) >= sum(v) / len(v)
    return D._oc["s81 built"]


def _money(D):
    """each minute's money in this week's options [375]: (all of it, the part that speaks for a rise): price x contracts of every recorded strike; money into rising calls and out of falling
    puts counts as plus, the other way round as minus"""
    if "s81 money" not in D._oc:
        t, w = np.zeros(375), np.zeros(375)
        for K in D.strikes():
            for s in (1, -1):
                o = D.opt(s, K, 0)
                if o is None: continue
                x = np.nan_to_num(o["v"] * o["c"]); d = np.diff(o["cf"], prepend=np.nan); t += x; w += s * np.sign(np.nan_to_num(d)) * x
        D._oc["s81 money"] = t, w
    return D._oc["s81 money"]


def _trap(D, H, i):
    """1: candle i went under a low that everybody sees (the last turning low, the day's low so far, yesterday's low) and closed back above it, so the sellers of that break are trapped;
    -1: the mirror at a high, the buyers are trapped; 0: neither, or both"""
    def one(s):
        x = P.last_swings(H, i - 1, -s, 1, 2); lv = [x[0][1]] if x else []; lv.append(D.PL if s > 0 else D.PH)
        if i > H.off: lv.append(float(np.nanmin(H.l[H.off:i]) if s > 0 else np.nanmax(H.h[H.off:i])))
        return any(P.sweep(H, i, s, level=v) is not None for v in lv)
    a, b = one(1), one(-1); return int(a) - int(b)


@strat("R2-218-2", "Failed break that traps buyers or sellers, on big first-minute option money", "buy",
       P=dict(maxn=2, t0="09:19", t1="14:45", noon="11:00", sl=10.0, tp=12.5, big=1.5),
       notes="First the question whether the big players are in: the money that went into this week's options in the first minute, 9:15 to 9:16, must be at least the average of the last five sessions. Then trapped "
             "traders are looked for until 11:00 on 5-minute candles: a candle that goes over a high everybody sees and closes back below it has trapped the buyers, and the ATM put is bought; the mirror under a low "
             "traps the sellers and buys the ATM call. If the first minute was thin, only the time after 11:00 counts, and only a trap candle with one and a half times the usual money, which must flow the same way. "
             "Stop 10 rupees, target 12.5 rupees on the premium, at most two trades a day; no big money, no trade.",
       filled="The trader's two indicators, one for the morning and one for the money flow later in the day, are their own and not explained. Stand-ins: price x contracts in the calls and puts of the ATM strike and "
              "five on each side in the first minute; later, the money in all recorded strikes, where rising calls and falling puts count for a rise, against the average candle of the day so far. The trap is said only "
              "in words (trapped sellers: up; buyers trapped at the top: down): here a failed break of the last turning point, of the day's high or low, or of yesterday's. The method itself has no stop or target; the "
              "10 rupees and the 10 to 15 rupees (12.5: 25 points in two trades) are given for every option buyer at the end of the same talk. 'Mornings only' is until 11:00, as the second guest says. The video "
              "names no option: ATM of this week. Left out: wave theory and the option greeks, named without a rule.")
def _(D, Q):
    H = P.hist(D, 5); noon = T(Q["noon"]); out = []
    if D.upto < 4: return []
    early = _data_built(D)
    for i in H.today("09:19", Q["noon"]) if early else H.today(Q["noon"], "14:45"):
        s = _trap(D, H, i)
        if not s: continue
        m, tag = int(H.m[i]), "buyers trapped" if s < 0 else "sellers trapped"
        if not early:
            t, w = _money(D); a = m - 4
            if not t[a:m + 1].sum() >= Q["big"] * 5 * t[:a].mean() or not s * w[a:m + 1].sum() > 0: continue
            tag += ", money flowing " + ("up" if s > 0 else "down")
        out.append(I(D, s, m, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=tag))
    return out


# ------------------------------------------------------------------------------------------------------ R2-223
def _triangle(H, i, k=2, look=60):
    """a symmetrical triangle seen from candle i: the line through the last two turning highs falls, the one through the last two turning lows rises and lies under it ->
    (upper line, lower line, each as (price at i, slope)), its highest price, its lowest price; None without one"""
    a, b = P.trendline(H, i, 1, k, rise=False), P.trendline(H, i, -1, k, rise=True)
    if a is None or b is None or not a[0] > b[0]: return None
    hi, lo = P.last_swings(H, i, 1, 2, k)[1], P.last_swings(H, i, -1, 2, k)[1]
    return (a, b, hi[1], lo[1]) if i - min(hi[0], lo[0]) <= look else None


@strat("R2-223", "Symmetrical triangle broken, the retest is bought on rising volume", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", wait=24, tol=.0005, rr_t=2.0),
       notes="5-minute NIFTY. Falling highs and rising lows make a symmetrical triangle. When a candle closes above its upper line, nothing is bought: small traders buy there, and the price is often pushed back to run "
             "their stops. The trade waits until the price has come back to the broken line or lower; the first green candle after that on more volume than the candle before buys the ATM call. The stop lies "
             "under the lowest price of that pullback. At the triangle's high half is sold, and the stop follows with the other half until 15:15. The mirror after a break downwards buys the ATM put.",
       filled="The video names no market, chart, option or numbers: played on 5-minute NIFTY with the ATM option of this week. The triangle was drawn by eye: here it is the last two turning highs, the second one lower, "
              "and the last two turning lows, the second one higher, within the last 60 candles. NIFTY has no volume: the contracts traded in this week's options near the money stand in. The retest must come on the same day within 24 "
              "candles, and no candle may close beyond the triangle's other end before it. The stop is 10 to 40 NIFTY points away; if the triangle's high is nearer than that, the high of the breakout is the target, "
              "or else 2 x the risk. The trailing stop follows by the size of the first risk. Only the upward case is taught, though the trader says it can break either way: the put is the mirror. Two trades a day and the hours are ours.")
def _(D, Q):
    H = P.hist(D, 5); V = P.vol_bars(D, 5); a = H.off; out = []; wait = {}; idx = H.today("09:15", "14:45")
    if not idx: return []
    for i in range(max(a, 2), idx[-1] + 1):
        for s in (1, -1):
            far, near = (H.h, H.l) if s > 0 else (H.l, H.h)
            if s in wait:
                w = wait[s]; line = w["line"] + w["slope"] * (i - w["i"]); w["low"] = min(w["low"], s * near[i]); w["back"] |= s * near[i] <= s * line + Q["tol"] * line
                if s * (H.c[i] - w["end"]) < 0 or i - w["i"] > Q["wait"]: del wait[s]
                elif w["back"] and P.color(H, i) == s and V[i - a] > V[i - a - 1]:
                    m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, s * w["low"]); r = abs(c - st)
                    g = next((x for x in (w["top"], s * w["run"]) if s * (x - c) >= r), c + s * Q["rr_t"] * r)
                    out.append(I(D, s, m, st, tgt=g, itgt2=None, itrail=(abs(g - c), r), tag=f"triangle broken {'up' if s > 0 else 'down'}, back at the line")); del wait[s]
                else: w["run"] = max(w["run"], s * far[i])
            if P.line_break(H, i, s, 2):
                z = _triangle(H, i)
                if z is not None: x = z[0] if s > 0 else z[1]; wait[s] = {"i": i, "line": x[0], "slope": x[1], "top": z[2] if s > 0 else z[3], "end": z[3] if s > 0 else z[2], "low": math.inf, "back": False, "run": s * float(far[i])}
    return out


# ------------------------------------------------------------------------------------------------------ R2-224-1
@strat("R2-224-1", "Hourly close outside the Bollinger Band, next candle takes out its end", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, by=1.0),
       notes="Hourly NIFTY candles with Bollinger Bands. A candle that closes above the upper band only looks like a breakout; the ATM call is bought when NIFTY takes out that candle's high "
             "within the very next hourly candle. A close below the lower band, followed by a next candle that takes out its low, buys the ATM put. If the next candle does not get "
             "there, there is no trade; the full setup comes on about one day in four. The stop is 10 to 40 NIFTY points away, the target twice that; the rest is sold at 15:15.",
       filled="The video names no option, no stop and no exit: the ATM option of this week, a stop beyond the other end of the signal candle but at most 40 points away (hourly candles are mostly "
              "taller, so 40 is the rule), target 2 x the risk. The band settings are not stated: 20 and 2, which give the trader's example of 13 July 2023: the first hour closed above the "
              "band, the next one came within a point of its high, and that did not count. So 'taken out' means at least one point beyond. For the upper band the trader says 'took out the band', "
              "for the lower one 'a close below': a close is asked for on both sides. Yesterday's last candle is confirmed by today's first one, from 9:20 on. Entries until 14:45 and two "
              "trades a day are ours. The fall to the middle of the daily band that the trader expected is a forecast for that week and is not used as a target.")
def _(D, Q):
    H = P.hist(D, 60); lo, _mid, up = H.ind("bb", 20, 2.0); a, b = T("09:20"), T("14:45"); out = []
    for i in range(max(H.off, 1), len(H.c)):                                  # i: the candle that has to confirm, read minute by minute
        q = i - 1; s = 1 if H.c[q] > up[q] else -1 if H.c[q] < lo[q] else 0
        if not s: continue
        m0, m1 = max(int(H.t0[i]), a), min(int(H.t0[i]) + 59, b); x, end = (D.H, H.h[q]) if s > 0 else (D.L, H.l[q])
        with np.errstate(invalid="ignore"): f = np.flatnonzero(s * (x[m0:m1 + 1] - end) >= Q["by"])
        if not len(f): continue
        m = m0 + int(f[0]); st = P.stop_by(D, s, m, H.l[q] if s > 0 else H.h[q])
        out.append(I(D, s, m, st, rr=Q["rr_t"], tag="high of the candle above the band taken out" if s > 0 else "low of the candle below the band taken out"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-225-1 and R2-225-2: price action with the MACD
def _way(H, k=2):
    """after each candle: (the trend, the level it broke last). The trend is 1 from the candle on that closes above the last confirmed turning high and -1 from the one that closes under the
    last confirmed turning low; that turning point is the level: an old resistance that is now the support, or the reverse"""
    if "s81 way" not in H._c:
        L = sorted(P.swings(H, k), key=lambda x: x[3]); n = d = 0; lv = {1: math.nan, -1: math.nan}; x = math.nan; w, b = np.zeros(len(H.c), int), np.full(len(H.c), np.nan)
        for i in range(len(H.c)):
            while n < len(L) and L[n][3] < i: lv[L[n][2]] = L[n][1]; n += 1
            for s in (1, -1):
                if s * (H.c[i] - lv[s]) > 0: d, x = s, lv[s]
            w[i], b[i] = d, x
        H._c["s81 way"] = w, b
    return H._c["s81 way"]


def _confirmed(H, i, s):
    """a doji or hammer (for s -1 a doji or shooting star) and its confirmation: candle i closes in direction s beyond the far end of candle i - 1 -> the near end of the two, where the stop
    goes; None otherwise"""
    j = i - 1
    if P.color(H, i) != s or not s * (H.c[i] - (H.h[j] if s > 0 else H.l[j])) > 0 or not (P.doji(H, j) or P.pin(H, j) == s): return None
    return float(min(H.l[j], H.l[i]) if s > 0 else max(H.h[j], H.h[i]))


def _bars_shrink(D, Q, pos, m):
    """once the first half is booked at the target: the rest goes too as soon as the bars of the MACD shrink"""
    if pos.m0 < 0 or not any(x.get("why") == "NIFTY target" for x in pos.legs): return None
    H = P.hist(D, 5); i = P.at(H, m); h = H.ind("macd", 12, 26, 9)[2]; return "MACD bars shrink" if i > 0 and pos.s * (h[i] - h[i - 1]) < 0 else None


@strat("R2-225-1", "Retest of the broken level, not when the MACD bars disagree", "buy", manage=_bars_shrink,
       P=dict(maxn=2, t0="09:20", t1="14:45", tol=.0004, rr_t=2.0),
       notes="5-minute NIFTY. The trend is up once a candle has closed above the last turning high; that old resistance is now the support. When the price comes back to it, or to the rising trend line, a doji or "
             "hammer forms there and the next candle closes green above it, the ATM call is bought, but only if the MACD bars do not disagree, that is, the last higher high did not come with smaller bars. In a "
             "downtrend the mirror buys the ATM put where the broken support, or the falling trend line, is tested from below. Stop just beyond the doji. At the next level half is sold; the other half stays only "
             "while the MACD bars still grow, with a stop that follows.",
       filled="The video names no market, chart or option: played on 5-minute NIFTY with the ATM option of this week. The MACD settings are not said: 12, 26, 9. The levels were drawn by hand: here the last turning "
              "point a candle closed through (beyond the two candles on each side) and the line through the last two turning lows or highs, touched to within about 10 points. The bars disagree when, at the last two "
              "turning highs (for puts lows), the price went further and the bar was smaller. For the put the trader says only 'a bearish candle': on both sides one of the signals they name is asked for, a doji, "
              "hammer or shooting star with its confirmation. The stop beyond the doji, from the second example, is kept between 10 and 40 NIFTY points. The target is the next level (yesterday's high, low and close, "
              "turning points of the last days, round hundreds) at least as far away as the stop, else 2 x the risk. How the rest is trailed is not said: by the size of the first risk. Hours, two trades a day and "
              "15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); w, b = _way(H); h = H.ind("macd", 12, 26, 9)[2]; out = []
    for i in H.today("09:20", "14:45"):
        s = int(w[i]); end = _confirmed(H, i, s) if s else None
        if end is None: continue
        m = int(H.m[i]); c = float(D.Cf[m]); near = Q["tol"] * c; z = P.trendline(H, i, -s, 2, rise=s > 0); L = [(float(b[i]), "broken level")] + ([(float(z[0]), "trend line")] if z else [])
        x = next((x for x in L if s * (end - x[0]) <= near and s * (c - x[0]) > 0 and s * (H.c[i - 2] - x[0]) > -near), None)         # touched, held, and reached from the trade's side
        if x is None or P.divergence(H, i, h, -s): continue
        st = P.stop_by(D, s, m, end); r = abs(c - st); g = P.around(P.sr(D, m), c, r)[0 if s > 0 else 1]; g = g if g == g else c + s * Q["rr_t"] * r
        out.append(I(D, s, m, st, tgt=g, itgt2=None, itrail=(abs(g - c), r), tag=f"{x[1]} {x[0]:.0f} held as {'support' if s > 0 else 'resistance'}"))
    return out


@strat("R2-225-2", "Trend line and swing broken, then a pullback candle with a MACD cross", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, back=30, fresh=12, close=10.0),
       notes="5-minute NIFTY. A falling trend line is broken upwards and the last turning high as well: the trend is up. Then a pullback is waited for. When a hammer or a doji forms and the next candle closes green above it, "
             "while the MACD line has crossed above its signal line within the last hour, the ATM call is bought. After a deep pullback, about 61.8% of the rise, three strong green candles in a row with a fresh "
             "MACD cross do the same. The stop is small, just under the hammer or doji (or the three candles); the target is the next resistance. In a new downtrend the mirror buys the ATM put. Never against the "
             "trend, and not with an old level less than 10 points ahead.",
       filled="The video names no market, chart or option: played on 5-minute NIFTY with the ATM option of this week. The MACD settings are not said: 12, 26, 9. The trend line runs through the last two turning highs "
              "(lows). A pullback is at least one average candle back from the best price; 'near 0.618' is 50% to 78.6% of the rise, counted from the lowest price of the 30 candles before the line broke. The MACD "
              "cross must come after that break and within the last hour (25 minutes for the three candles). Resistance and "
              "support: yesterday's high, low and close, the turning points of the last days and the best price of the rise; the target is the first one at least as far away as the stop, else 2 x the risk. The stop is 10 "
              "to 40 NIFTY points away. No example of a sale is given, only that one does not sell in an uptrend or with a support close below: the put is the mirror in a downtrend, and 'close' is our 10 points. "
              "Hours, two trades a day and 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); w = _way(H)[0]; ml, sg, _h = H.ind("macd", 12, 26, 9); out = []; day = set(H.today("09:20", "14:45")); a = H.off
    if not day: return []
    for s in (1, -1):
        far, near = (H.h, H.l) if s > 0 else (H.l, H.h); q = z = None         # q: the candle that broke the line; z: the new trend, its start, best price and the pullback's end
        for i in range(max(a - 75, 3), max(day) + 1):
            if z is not None and s * (H.c[i] - z["from"]) < 0: z = None        # its start is lost
            if s * (H.c[i] - H.c[i - 1]) > 0 and P.line_break(H, i, s): q = i
            if q is not None and w[i] == s and (z is None or z["q"] != q):
                e = near[max(q - Q["back"], 0):i + 1]; z = {"q": q, "from": float(np.nanmin(e) if s > 0 else np.nanmax(e)), "best": float(far[i]), "low": float(near[i])}; continue
            if z is None: continue
            best, low = z["best"], s * min(s * z["low"], s * float(near[i])); z["low"] = low
            if s * (far[i] - best) > 0: z["best"], z["low"] = float(far[i]), float(near[i])
            if i not in day or not s * (ml[i] - sg[i]) > 0: continue
            end = _confirmed(H, i, s) if w[i] == s else None; what = "pullback candle confirmed"; age = Q["fresh"]
            if end is not None and s * (best - end) < H.atr(i): end = None
            if end is None and all(P.color(H, x) == s and P.body(H, x) >= .5 * P.rng(H, x) for x in (i - 2, i - 1, i)) and s * (H.c[i] - H.c[i - 1]) > 0 and s * (H.c[i - 1] - H.c[i - 2]) > 0:
                if best != z["from"] and .5 <= (best - low) / (best - z["from"]) <= .786: end = float(np.nanmin(near[i - 2:i + 1]) if s > 0 else np.nanmax(near[i - 2:i + 1])); what = "three candles near the 61.8% pullback"; age = 5
            if end is None or not any(P.cross(ml, sg, x) == s for x in range(max(z["q"], i - age), i + 1)): continue
            m = int(H.m[i]); c = float(D.Cf[m]); L = P.sr(D, m, rounds=False)
            if any(0 < s * (v - c) < Q["close"] for v in L): continue
            st = P.stop_by(D, s, m, end); r = abs(c - st); g = min([v for v in L + [best] if s * (v - c) >= r], key=lambda v: abs(v - c), default=c + s * Q["rr_t"] * r)
            out.append(I(D, s, m, st, tgt=float(g), tag=f"{what}, MACD crossed {'up' if s > 0 else 'down'}"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-229
def _ratio(D, width):
    """open puts per open call at the end of every minute [375]: this week's options, the ATM strike of that minute and `width` strikes on each side; a strike counts once
    the open interest of its call and of its put is known"""
    key = ("s81 ratio", width)
    if key not in D._oc:
        ks, v = [], []
        for K in D.strikes():
            c, p = D.opt(1, K, 0), D.opt(-1, K, 0)
            if c is not None and p is not None: ks.append(K); v += [c["oi"], p["oi"]]
        v = np.array(v, float).reshape(-1, 375); j = np.maximum.accumulate(np.where(np.isfinite(v), np.arange(375), 0), axis=1); v = np.take_along_axis(v, j, 1).reshape(-1, 2, 375)
        with np.errstate(invalid="ignore", divide="ignore"):
            near = abs(np.array(ks, float)[:, None] - np.floor(D.Cf / 50 + .5) * 50) <= 50 * width; t = np.where((np.isfinite(v).all(1) & near)[:, None, :], v, 0.0).sum(0)
            D._oc[key] = np.where(t[0] > 0, t[1] / t[0], np.nan)
    return D._oc[key]


@strat("R2-229", "Put-call ratio bands near the money, checked every half hour", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, low=.7, mid=1.0, high=1.7, width=8),
       notes="Every half hour from 9:45 the open puts of this week's options are divided by the open calls, over the ATM strike and 8 strikes on each side of it. From 1 to 1.7 in a rising market more "
             "rise is expected and the ATM call is bought; from 0.7 to 1 in a falling market more fall is expected and the ATM put is bought. At 1.7 or more after a rise the market has gone "
             "too far and a turn down is expected: the put; at 0.7 or less after a fall a turn up: the call. The ratio is worked out afresh every half hour, and a reading for the other "
             "side closes the trade. Stop 10 to 40 NIFTY points away, target twice that, out at 15:15.",
       filled="The video explains the four bands but no option, no moment to buy, no stop and no exit. The ATM option of this week is bought at the half-hour reading itself, also when a turn is expected, since no "
              "sign for the turn is given. 'At least 5 to 8 strikes' above and below: 8. The market counts as rising or falling when NIFTY is above or below its 15-minute EMA 20. The stop lies "
              "beyond the last half-hour candle, 10 to 40 points away, the target is 2 x the risk. That a reading for the other side ends the trade is our use of 'check it every half hour'. The last "
              "reading that can buy is at 14:45, two trades a day at most. The trader calls the four numbers an estimate that may shift a little; they are used as spoken. A ratio of traded volume "
              "is mentioned too, but the trader calls open interest the important one.")
def _(D, Q):
    H = P.hist(D, 30); r = _ratio(D, Q["width"]); out = []; leave = {1: np.zeros(375, bool), -1: np.zeros(375, bool)}
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); x, v = float(r[m]), P.view(D, m); s = 0; why = ""
        if x >= Q["high"]: s, why = (-1, "too high after a rise") if v > 0 else (0, "")
        elif x >= Q["mid"]: s, why = (1, "rising market") if v > 0 else (0, "")
        elif x > Q["low"]: s, why = (-1, "falling market") if v < 0 else (0, "")
        elif x <= Q["low"]: s, why = (1, "too low after a fall") if v < 0 else (0, "")
        if not s: continue
        leave[-s][m] = True; out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], sig=leave[s], tag=f"ratio {x:.2f}, {why}"))
    return out
