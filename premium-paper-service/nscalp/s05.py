"""NIFTY option-buying scalps SC-501 .. SC-510, each from a YouTube video that no earlier set had read (27 Dec 2026). What a video leaves open is filled
by the house rules and said in `filled`. Nothing was backtested or tuned."""
import numpy as np

from nscalp import eng as E, pats as P
from nscalp.kit import strat, T, I, NAN, opt_intent, pivots

VWAP = "NIFTY itself has no traded volume, so VWAP here is the day's average price with equal weight for every minute. "


def _ends(H, mask):
    """exit array [375] from a true / false for every candle of H: True at the last minute of today's candles"""
    out = np.zeros(375, bool)
    for i in range(H.off, H.off + H.n):
        if np.isfinite(H.c[i]) and mask[i]: out[int(H.m[i])] = True
    return out


def _touch(D, m0, level, s, n, bad):
    """the first of the n minutes after m0 in which NIFTY comes back to `level` against direction s; None if it goes beyond `bad` in or before that minute"""
    for m in range(m0 + 1, min(m0 + n, 374) + 1):
        if (D.L[m] < bad) if s > 0 else (D.H[m] > bad): return None
        if (D.L[m] <= level) if s > 0 else (D.H[m] >= level): return m
    return None


# ------------------------------------------------------------------------------------------------------ SC-501   AUDtAicDVoA
@strat("SC-501", "Fibonacci pivot line crossed on the 1-minute chart, on the right side of the 9 EMA, until 10:30", "buy",
       P=dict(maxn=1, t0="09:16", t1="10:30", sl=23.0),
       notes="A 1-minute NIFTY chart with the 9 EMA and the Fibonacci pivot lines, for the morning move only. When a candle closes above a pivot line and above the 9 EMA, the ATM call is bought; when a candle closes "
             "below a pivot line and below the 9 EMA, the ATM put. A break by the day's very first candle is left alone and the next break is awaited. The stop is 23 NIFTY points and the target "
             "46. One trade a day, none after 10:30.",
       filled="The trader shows it on Bank Nifty with a stop of 50 points and at least 100 points or 1:2 as the target; scaled to NIFTY's level that is 23 and 46 points. The trader says that it works well on Bank Nifty and "
              "less well on NIFTY; it is played on NIFTY here because only NIFTY options are traded. The pivot lines are worked out from yesterday's high, low and close: the pivot and three lines "
              "on each side. The video names no option: the ATM option is bought.")
def _(D, Q):
    H = P.hist(D, 1, 2); e = H.ind("ema", 9); L = list(pivots(D, "fib").values()); out = []
    for i in H.today("09:16", "10:30"):
        for s in (1, -1):
            if s * (H.c[i] - e[i]) > 0 and any(s * (H.c[i] - x) > 0 >= s * (H.c[i - 1] - x) for x in L):
                m = int(H.m[i]); out.append(I(D, s, m, D.Cf[m] - s * Q["sl"], rr=2.0, tag="Fibonacci pivot line crossed")); break
    return out


# ------------------------------------------------------------------------------------------------------ SC-502   dMEZFnN9HrU
def _reacted(D, m, tol):
    """price zones where the 1-hour chart turned at least twice in the last 15 sessions: [(low, high)], known at minute m"""
    H = P.hist(D, 60, 15); i = P.at(H, m); x = sorted(p for a, p, q, known in P.swings(H, 1) if known <= i); out, g = [], []
    for p in x + [np.inf]:
        if g and p - g[0] > tol: out += [(g[0], g[-1])] if len(g) > 1 else []; g = []
        g.append(p)
    return out


@strat("SC-502", "Change in state of delivery at a 1-hour zone, bought on the return to the line", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", rr_t=2.0, tol=.001, move=1.5, wait=60),
       notes="On the 1-hour chart the zones are marked where NIFTY has turned at least twice. Then the 5-minute chart: when NIFTY falls sharply into such a zone with several red candles in a row, a line is drawn at the "
             "close of the last green candle before the fall. A candle that closes above that line shows the change; the ATM call is bought when NIFTY comes back to the line. The stop is just under the "
             "low of the fall, the target twice the risk. The mirror after a sharp rise into a zone buys the ATM put.",
       filled="A zone is two or more turning points of the last 15 sessions within 0.1% of each other. A sharp move has at least two candles of the same colour in a row and is at least 1.5 average candles high. NIFTY must "
              "come back to the line within an hour, without breaking the end of the move first. The trader shows it on a crypto chart: here it is NIFTY. The trader also allows the last swing as the target; the fixed 1:2, "
              "which they ask for as the least, is used. The video names no option: the ATM option is bought. The stop is kept between 10 and 40 NIFTY points. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for s in (1, -1):
        run, line, ext, start = 0, NAN, NAN, NAN
        for i in range(max(H.off - 30, 1), H.off + H.n):
            if not np.isfinite(H.c[i]): continue
            k = P.color(H, i); low = H.l[i] if s > 0 else H.h[i]
            if k == -s:
                run += 1
                if run == 1: start, far = H.c[i - 1], low
                far = min(far, low) if s > 0 else max(far, low)
                if run >= 2: line, ext = start, far
            else: run = 0
            if line == line: ext = min(ext, low) if s > 0 else max(ext, low)
            if not (line == line and s * (H.c[i] - line) > 0): continue
            lv, ex, line = line, ext, NAN
            if i < H.off or abs(lv - ex) < Q["move"] * H.atr(i): continue
            m = int(H.m[i]); tol = Q["tol"] * H.c[i]
            if m > T("14:44") or not any(lo - tol / 2 <= ex <= hi + tol / 2 for lo, hi in _reacted(D, m, tol)): continue
            q = _touch(D, m, lv, s, Q["wait"], ex)
            if q is not None: out.append(I(D, s, q, P.stop_by(D, s, q, ex), rr=Q["rr_t"], tag="back at the line after the change"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ SC-503   KQCO14G3hvM
@strat("SC-503", "8 and 16 EMA cross on the option's own 1-minute chart, bought on the dip back to the averages", "buy",
       P=dict(maxn=3, strike="sig", t0="09:20", t1="14:45", gap=2.0, wait=10, sl=7.0),
       notes="The 1-minute charts of the ATM call and of the ATM put, each with the 8 and the 16 EMA of the premium. When the 8 EMA crosses above the 16 EMA on one of them, that option is not bought at once: it is bought "
             "when its price comes back to the averages while they still lie close together. If the averages have already spread apart, the move has gone and there is no trade. The stop is 7 "
             "premium points, the target 14.",
       filled="The trader uses Bank Nifty options of about Rs 700 with stops of 10 to 20 points and a target of at least 1:2; scaled to NIFTY that is 7 and 14 points. 'Close together' is at most 2 premium points between "
              "the two averages, and the price must come back within 10 minutes. The trader waits with a limit order; here the option is bought at the next price after the minute that touched the 8 EMA. "
              "The ATM strike is chosen at 9:20 and anew at every full hour, and kept in between. The trader lets good trades run without a rule for it; the 1:2 target is used. At most 3 trades a day.")
def _(D, Q):
    out = []; marks = [T("09:20")] + [T(f"{h}:00") for h in range(10, 15)] + [T("14:46")]
    for a, b in zip(marks[:-1], marks[1:]):
        if not np.isfinite(D.Cf[a - 1]): break
        K = int(round(float(D.Cf[a - 1]) / 50) * 50)
        for s in (1, -1):
            H = P.opt_chart(D, s, K, 0, 1)
            if H is None: continue
            x, y = H.ind("ema", 8), H.ind("ema", 16); up = -1                 # up: the candle of the cross, -1 none
            for m in range(a, b):
                i = H.off + m
                if i < 1 or i >= len(H.c): break
                if not np.isfinite(H.c[i]): continue
                if P.cross(x, y, i) > 0: up = m; continue
                if x[i] <= y[i] or m - up > Q["wait"]: up = -1
                if up >= 0 and H.l[i] <= x[i - 1] and x[i] - y[i] <= Q["gap"]:
                    out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=2 * Q["sl"], tag="dip to the 8 and 16 EMA")); up = -1
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ SC-504   Zwd6Fal7YaI
@strat("SC-504", "Pause with wicks on both sides at an old turning point, bought when one side gives way", "buy",
       P=dict(maxn=3, t0="09:39", t1="14:45", rr_t=2.0, wide=2.2, wick=.25, near=.0005),
       notes="The 15-minute chart gives the places where NIFTY turned before. When NIFTY pauses at such a place on the 5-minute chart, and the candles show wicks above and below, buyers and sellers are pressing against each "
             "other and nothing is bought inside. A candle that closes above the pause hits the sellers' stops: the ATM call is bought. A close below it buys the ATM put. The stop is behind the last wick at which "
             "the winning side stepped in, the target twice the risk.",
       filled="A pause is four candles in a row, together at most 2.2 times as high as an average candle, with at least two long upper and two long lower wicks (a quarter of the candle or more). The places are the turning points of the "
              "last days on the 15-minute chart and yesterday's high and low, within 0.05% of the pause. The trader enters for a quick move and names no distance: 2 x the risk. The stop is kept between 10 and 40 NIFTY points. The "
              "examples are on Bitcoin and gold: here it is NIFTY. The strike is not stated: ATM. At most 3 trades a day.")
def _(D, Q):
    H, G = P.hist(D, 5), P.hist(D, 15); out = []; sw = P.swings(G, 2)
    up, dn = H.h - np.maximum(H.o, H.c), np.minimum(H.o, H.c) - H.l
    for i in H.today("09:39", "14:45"):
        if i - 4 < H.off: continue
        b = P.box(H, i, 4, Q["wide"])
        if b is None: continue
        s = 1 if H.c[i] > b[0] else -1 if H.c[i] < b[1] else 0
        if not s: continue
        r = np.arange(i - 4, i); w = H.h[r] - H.l[r]; a, z = up[r] >= Q["wick"] * w, dn[r] >= Q["wick"] * w
        if a.sum() < 2 or z.sum() < 2: continue
        m = int(H.m[i]); g = P.at(G, int(H.m[i - 1])); tol = Q["near"] * H.c[i]
        if not any(b[1] - tol <= x <= b[0] + tol for x in [p for q, p, k, known in sw if known <= g] + [D.PH, D.PL]): continue
        j = int(r[z if s > 0 else a][-1]); out.append(I(D, s, m, P.stop_by(D, s, m, H.l[j] if s > 0 else H.h[j]), rr=Q["rr_t"], tag="pause at an old turning point broken"))
    return out


# ------------------------------------------------------------------------------------------------------ SC-505   1_gN-e3zbD4
@strat("SC-505", "Central pivot range left behind, then each pivot line in turn, no trade on wide-range days", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", wide=.5),
       notes="5-minute NIFTY candles with the central pivot range (CPR) and the pivot lines R1 to R3 and S1 to S3. Inside the CPR nothing is traded, and on a day with a wide CPR, usually sideways, neither. A candle that closes out "
             "of the CPR buys at once: ATM call above, ATM put below. At R1 and beyond, NIFTY must first close above the line, take a small pullback of at least one red candle, and then show a green candle above "
             "the line (the mirror at S1 and beyond). The stop is the other end of the entry candle, the target the next pivot line. Entries until 11:00 and again from 12:30.",
       filled="Wide has no number in the video: the CPR is more than 0.5% of NIFTY's price. The next line must be at least as far away as the stop, as the trader asks for 1:1 or more; if it is nearer, the one after it is used. The pullback "
              "may take up to six candles and may not close back below the line it broke. The option is not named: ATM. The stop is kept between 10 and 40 NIFTY points. Adding the 9 EMA is only mentioned as "
              "another method and is left out. At most 3 trades a day.")
def _(D, Q):
    H = P.hist(D, 5); p = pivots(D); out = []
    if not p["TC"] - p["BC"] <= Q["wide"] / 100 * D.PC: return out
    for s in (1, -1):
        N = ("R1", "R2", "R3") if s > 0 else ("S1", "S2", "S3"); edge = p["TC"] if s > 0 else p["BC"]; L = [edge] + [p[x] for x in N]; got = {}
        for i in H.today("09:15", "14:45"):
            m = int(H.m[i]); c = H.c[i]; hit = False
            for k, x in enumerate(L):
                if s * (c - x) <= 0: got.pop(k, None); continue
                if s * (H.c[i - 1] - x) <= 0 and P.color(H, i) == s:
                    if k == 0: hit = True
                    else: got[k] = [i, False]
                elif k in got:
                    if i - got[k][0] > 6: got.pop(k)
                    elif P.color(H, i) == -s: got[k][1] = True
                    elif got[k][1] and P.color(H, i) == s: hit = True; got.pop(k)
            if not hit or m < T("09:20") or T("11:00") < m < T("12:30") - 1: continue
            st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); far = [x for x in L if s * (x - c) >= abs(c - st)]
            if far: out.append(I(D, s, m, st, tgt=far[0], tag="out of the central pivot range" if s * (c - L[1]) < 0 else "pivot line held after the pullback"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ SC-506   Vr1yYNDK9tI
def _way(D, n=40):
    """the daily direction: it turns down when a day closes below the low of the day before, up when one closes above the high of the day before"""
    a = D.daily_series(n); w = 0
    for i in range(1, len(a)): w = -1 if a[i, 3] < a[i - 1, 2] else 1 if a[i, 3] > a[i - 1, 1] else w
    return w




# ------------------------------------------------------------------------------------------------------ SC-507   Vr1yYNDK9tI


# ------------------------------------------------------------------------------------------------------ SC-508   Ib8RZ4HBF-E
@strat("SC-508", "First 50 minutes: a break that runs into an old zone is faded with a 2-minute reversal", "buy",
       P=dict(maxn=2, t0="10:05", t1="14:45", rr_t=2.0, near=.0006, wait=20),
       notes="The high and the low of the first 50 minutes are marked. The trader expects most breaks of this range to fail, so a break is not followed. When NIFTY goes above the range and into a zone where it turned down in "
             "the last days, the 2-minute chart is watched: once a candle closes below the whole of the last green candle, and NIFTY then comes back to that candle's low, the ATM put is bought. The stop is above the highest "
             "point of the break, the target twice the risk. The mirror below the range buys the ATM call. When no old zone is near, there is no trade.",
       filled="A zone is a turning point of the last five days on the 25-minute chart, reached to within 0.06% (about 15 points). The return to the candle must come within 20 minutes. The target is not stated: 2 x the risk. The "
              "strike is not stated: ATM. The stop is kept between 10 and 40 NIFTY points. The trader's other entry, several rejections at the zone, is explained in another video and is left out. The trader does not trade on event "
              "days such as the budget; no calendar is kept here, so these are not skipped. At most 2 trades a day.")
def _(D, Q):
    out = []
    if not np.isfinite(D.Cf[49]) or not np.isfinite(D.C[50:]).any(): return out
    hi, lo = P.first_range(D, 50); H, G = P.hist(D, 2, 2), P.hist(D, 25, 5); sw = [(p, k, known) for a, p, k, known in P.swings(G, 1)]
    for s, edge in ((-1, hi), (1, lo)):                                       # s: the direction of the trade, against the break
        ext, last, done = NAN, None, False                                    # last: the newest candle of the break's colour while outside
        for i in H.today("10:06", "14:45"):
            m = int(H.m[i]); far = H.h[i] if s < 0 else H.l[i]
            if ext != ext and -s * (far - edge) <= 0: continue
            if ext == ext and done and s * (H.c[i] - edge) > 0: ext, last, done = NAN, None, False; continue   # back inside: the next break is a new one
            if ext != ext or -s * (far - ext) > 0: ext, done = far, False     # a new extreme: watch for the turn again
            if P.color(H, i) == -s: last = i
            if last is None: last = i - 1
            if done or last == i: continue
            lev = H.l[last] if s < 0 else H.h[last]
            if not s * (H.c[i] - lev) > 0: continue
            g = P.at(G, m); tol = Q["near"] * H.c[i]
            if any(k == -s and known <= g and -tol <= -s * (ext - p) <= 2 * tol for p, k, known in sw):
                q = _touch(D, m, lev, s, Q["wait"], ext)
                if q is not None and q <= T("14:45"): out.append(I(D, s, q, P.stop_by(D, s, q, ext), rr=Q["rr_t"], tag="failed break of the first 50 minutes"))
            done = True                                                       # one turn for each extreme
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ SC-509   QWHEIX5hXJQ
@strat("SC-509", "Supertrend turns on the 1-minute chart, the first fractal is ignored, the second is bought", "buy",
       P=dict(maxn=6, t0="09:20", t1="14:45", buf=.0002),
       notes="A 1-minute NIFTY chart with the Supertrend (10, 3) and Williams fractals of 3 candles on each side. When the Supertrend turns green, the first upper fractal is left alone. The ATM call is bought when NIFTY goes 0.02% "
             "above the high of the second upper fractal while the Supertrend is still green. The stop is 0.02% under the last lower fractal. Two lots: one is sold at 1:1, then the stop of the other moves to cost and its target is "
             "1:2. The mirror under a red Supertrend buys the ATM put. After two losing trades the day is over.",
       filled="The trader shows it on shares that trend well and says it can be used on an index: here it is NIFTY. The trader offers 1:2 or a trail along the Supertrend for the second half and wants only one of them to be used: 1:2 is "
              "used. If the day before ended with the same Supertrend colour, the fractals since that turn are counted, as in the trader's example. The option is not named: ATM. The stop is kept between 10 and 40 NIFTY points. The "
              "number of trades is not limited in the video: at most 6 a day.")
def _(D, Q):
    H = P.hist(D, 1, 1); d = H.ind("st", 10, 3.0)[1]; ok = np.isfinite(d); d = np.where(ok, d, 0); out = []; n = H.off + H.n
    turns = [i for i in range(1, n) if d[i] and d[i - 1] and d[i] != d[i - 1]]; sw = P.swings(H, 3)
    for t, e in zip(turns, turns[1:] + [n]):
        if e <= H.off: continue
        s = int(d[t]); F = [x for x in sw if x[2] == s and t <= x[0] and x[3] < e][:2]
        if len(F) < 2: continue
        lev = F[1][1] * (1 + s * Q["buf"])
        for i in range(max(F[1][3] + 1, H.off), e):
            if not np.isfinite(H.c[i]): break
            if not s * ((H.h[i] if s > 0 else H.l[i]) - lev) > 0: continue
            m = int(H.m[i]); b = P.last_swings(H, i, -s, 1, 3)
            if b and T("09:20") <= m <= T("14:45"):
                out.append(I(D, s, m, P.stop_by(D, s, m, b[0][1] * (1 - s * Q["buf"])), rr=1.0, ibe=1.0, max_losses=2, tag="second fractal after the Supertrend turned"))
                r = abs(out[-1]["ref"] - out[-1]["istop"]); out[-1]["itgt2"] = float(out[-1]["ref"] + 2 * s * r)
            break
    return out
