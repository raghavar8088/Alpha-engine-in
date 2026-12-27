"""Coder 82: R2-281-1 to -4 (four uses of RSI: second test of a level, RSI out of its range first, double divergence, divergence confirmed on the smaller chart) and R2-282-1 to -3
(liquidity grabs as a scalp and with a change of character, the breakout that follows a grab). R2-284, a NIFTY future hedged for months, is not played."""
import numpy as np

from yt200 import pats as P
from yt200.kit import strat, skip, T, I


def _order(out): return sorted(out, key=lambda z: z["m"])


def _end(H, i, s):
    """the far end of candle i for a trade on side s: its low for a call, its high for a put"""
    return float(H.l[i] if s > 0 else H.h[i])


# ------------------------------------------------------------------------------------------------------ R2-281: four uses of RSI
@strat("R2-281-1", "Second test of a swing level, broken only with RSI beyond 70 or 30 again", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, top=70.0, wait=3),
       notes="On 15-minute NIFTY a swing high of the last days was made with RSI above 70: that rise had strength. When NIFTY has corrected, comes back to this high and a candle closes above it, the "
             "ATM call is bought only if RSI is above 70 this time too; if RSI does not get there, the second attempt has less force than the first and there is no trade. The mirror at a swing low "
             "made with RSI under 30 buys the ATM put. Stop beyond the candle, target 2 x the risk, out at 15:15.",
       filled="The video names no option: the ATM option of this week is bought. It shows charts of shares and says that any timeframe works (it names daily, hourly and 15 minutes): played on NIFTY's "
              "own 15-minute chart. How the first swing is found is ours: a turning point of the last six sessions with two lower highs (higher lows) on each side, which is also the least correction "
              "asked for, with RSI 14 beyond 70 or 30 at that candle or one beside it. The break is a 15-minute close beyond the swing. RSI has to be beyond 70 or 30 at that close or at one of the "
              "next two that stay beyond the level; after that the level is given up. No stop and no target is given: 10 to 40 NIFTY points beyond the candle, and twice the risk. Hours (9:20 to 14:45) "
              "and two trades a day are ours. Left out: a trade against a failed second test, because the trader only says to stay away then, and the remark on young and old trends, for which no entry "
              "is given.")
def _(D, Q):
    H = P.hist(D, 15, 6); r, c = H.ind("rsi", 14), H.c; day = set(H.today("09:20", "14:45")); out = {}
    for a, p, s, _known in P.swings(H, 2):
        lim = Q["top"] if s > 0 else 100 - Q["top"]
        if not max(s * r[max(a - 1, 0):a + 2]) > s * lim: continue                                                  # the first visit had no force
        with np.errstate(invalid="ignore"): f = np.flatnonzero(s * (c[a + 1:] - p) > 0)
        if not len(f): continue
        i = a + 1 + int(f[0])                                                                                       # the second visit: the first close beyond the swing
        for j in range(i, min(i + Q["wait"], len(c))):
            if not s * (c[j] - p) > 0: break
            if s * (r[j] - lim) > 0:
                if j in day: m = int(H.m[j]); out[m, s] = I(D, s, m, P.stop_by(D, s, m, _end(H, j, s)), rr=Q["rr_t"], tag=f"{p:.0f} broken, RSI {r[j]:.0f}")
                break
    return _order(out.values())


def _rsi_first(r, a, i, s, early=3, wide=15.0):
    """RSI moved sideways from candle a on (within `wide` points) and left that range on side s one to `early` candles before candle i, where the price does it"""
    for q in range(max(i - early, a + 3), i):
        x = s * r[a:q]
        if x.max() - x.min() <= wide and s * r[q] > x.max(): return True
    return False


def _wedge(H, r, i, s, k=2, look=40):
    """candle i leaves a triangle (the lines of the last two turning highs and lows run together) on side s, and RSI was beyond its own line over the same two points a candle before"""
    if P.squeeze_lines(H, i - 1, k) is None: return False
    v, g = P.trendline(H, i - 1, s, k)
    if not (s * (H.c[i] - v - g) > 0 and s * (H.c[i - 1] - v) <= 0): return False
    (b, _), (a, _) = P.last_swings(H, i - 1, s, 2, k); o = P.last_swings(H, i - 1, -s, 2, k)[1][0]                      # o: the oldest point of the other line
    return i - min(a, o) <= look and s * (r[i - 1] - r[b] - (r[b] - r[a]) / (b - a) * (i - 1 - b)) > 0


@strat("R2-281-2", "Pause at a level, RSI leaves its range first, then the price breaks out", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, n=8, narrow=2.5, near=.001),
       notes="On 15-minute NIFTY the price comes to an earlier swing high and does not break out at once but moves sideways there, and RSI moves sideways over the same candles. If RSI leaves its "
             "range upwards first and NIFTY then closes above the range and the level, the break has momentum behind it and the ATM call is bought; the RSI break alone is no entry. A triangle counts "
             "as a pause too: RSI must then be through its own line a candle before the price is. The mirror below a pause at a swing low buys the ATM put. Stop beyond the breakout candle, target 2 x "
             "the risk, out at 15:15.",
       filled="The video names no option: the ATM option of this week is bought. It shows charts of shares and says that any timeframe works (it names daily, hourly and 15 minutes): played on NIFTY's "
              "own 15-minute chart, RSI 14. The boxes and lines were drawn by hand. Here a pause is eight candles (two hours) no higher than 2.5 average candles, with one of the last twelve turning "
              "highs (lows) or yesterday's high (low) inside it or at most 0.1% beyond it; RSI stays within 15 points over those candles and leaves that range one to three candles before the price. A "
              "triangle is made of the lines through the last two turning highs and the last two turning lows of the last 40 candles when they run together, and RSI's line goes through the same two "
              "candles. No stop and no target is given: 10 to 40 NIFTY points beyond the candle, and twice the risk. Hours (9:20 to 14:45) and two trades a day are ours. The advice to prefer, of two "
              "shares, the one whose RSI has already broken out has no use with NIFTY alone: without RSI's break there is no trade.")
def _(D, Q):
    H = P.hist(D, 15, 5); r, c, n = H.ind("rsi", 14), H.c, Q["n"]; out = []
    for i in H.today("09:20", "14:45"):
        b = P.box(H, i, n, Q["narrow"])
        for s in (1, -1):
            hit = "triangle" if _wedge(H, r, i, s) else ""
            if not hit and b is not None and _rsi_first(r, i - n, i, s):
                top, far = b if s > 0 else b[::-1]
                L = [p for a, p in P.last_swings(H, i - 1, s, 12, 2) if a < i - n] + [D.PH if s > 0 else D.PL]        # the level the pause stands at, older than the pause
                L = [x for x in L if s * (x - far) >= 0 and s * (x - top) <= Q["near"] * top]
                if L and s * c[i] > max(s * top, max(s * x for x in L)): hit = "range"
            if hit: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, _end(H, i, s)), rr=Q["rr_t"], tag=f"{hit} left, RSI was first")); break
    return out


def _close_turns(H, k=2):
    """turning points of the line of closing prices: (index, close, +1 high / -1 low, known at)"""
    key = ("s82 turns", k)
    if key not in H._c:
        c, out = H.c, []
        for i in range(k, len(c) - k):
            if not np.isfinite(c[i - k:i + k + 1]).all(): continue
            a, b = c[i - k:i], c[i + 1:i + k + 1]
            if c[i] > a.max() and c[i] >= b.max(): out.append((i, float(c[i]), 1, i + k))
            if c[i] < a.min() and c[i] <= b.min(): out.append((i, float(c[i]), -1, i + k))
        H._c[key] = out
    return H._c[key]


def _divs(H, name, osc, k=2, look=40):
    """divergences between two turning closes and every line of osc: (known at, index of the second close, side of the trade)"""
    key = ("s82 div", name, k)
    if key not in H._c:
        out = []
        for s in (1, -1):
            L = [z for z in _close_turns(H, k) if z[2] == -s]
            out += [(kn, b, s) for (a, pa, _, _), (b, pb, _, kn) in zip(L, L[1:]) if b - a <= look and s * (pb - pa) < 0 and all(s * (o[b] - o[a]) > 0 for o in osc)]
        H._c[key] = sorted(out)
    return H._c[key]


@strat("R2-281-3", "Double divergence of RSI and MACD on closes, then the last swing breaks", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, life=25),
       notes="On 15-minute closing prices NIFTY makes a higher high while RSI and the MACD line both make a lower one: the rise has lost its force. That alone is not traded: the ATM put is bought "
             "when NIFTY then makes a lower top or closes under the last swing low, whichever comes first. The mirror, a lower closing low with RSI and MACD higher, buys the ATM call at a higher low "
             "or at a close above the last swing high. Stop beyond the candle, target 2 x the risk, out at 15:15. A new double divergence the other way ends the open trade and cancels a waiting one.",
       filled="The video names no option: the ATM option of this week is bought. It shows charts of shares and says that any timeframe works (it names daily, hourly and 15 minutes): played on NIFTY's "
              "own 15-minute chart with RSI 14 and the MACD line of the 12 and 26 averages, without signal line and histogram, as shown. Ours: a turning point is a close beyond the two closes on each "
              "side; the two compared closes lie at most 40 candles apart; the trade has to come within 25 candles (one session) and is given up when NIFTY closes beyond the second of them. Lower top "
              "and broken swing are taught for the put, the broken swing for the call; the higher low is the mirror. That a double divergence against the trade means getting out, or not getting in, is "
              "taught for buyers and mirrored for puts. No stop and no target is given: 10 to 40 NIFTY points beyond the candle, and twice the risk. Hours (9:20 to 14:45) and two trades a day are "
              "ours. Left out: buying the retest of the broken swing, the other way in that is named, since the break comes first, and a look at other timeframes, which is the video's next method.")
def _(D, Q):
    H = P.hist(D, 15, 5); c = H.c; Z = _close_turns(H, 2); day = set(H.today("09:20", "14:45")); out = []; ex = {s: np.zeros(375, bool) for s in (1, -1)}
    div = _divs(H, "both", (H.ind("rsi", 14), H.ind("macd", 12, 26, 9)[0]))
    new_ = {(kn, s) for kn, _, s in div}
    for kn, s in new_:
        if kn >= H.off: ex[-s][int(H.m[kn])] = True
    for kn, b, s in div:
        for i in range(kn, min(kn + Q["life"], len(c))):
            if not s * (c[i] - c[b]) > 0 or (i, -s) in new_: break                                                  # beyond the turning close again, or a new one the other way
            x = next((p for a, p, q, k in reversed(Z) if q == s and k < i), None); new = next((p for a, p, q, k in Z if q == -s and k == i and a > b), None)
            why = "last swing broken" if x is not None and s * (c[i] - x) > 0 and s * (c[i - 1] - x) <= 0 else ("lower top" if s < 0 else "higher low") if new is not None else ""
            if not why: continue
            if i in day: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, _end(H, i, s)), rr=Q["rr_t"], sig=ex[s], tag=f"double divergence, {why}"))
            break
    return _order(out)


@strat("R2-281-4", "15-minute RSI divergence, then the 5-minute trend line or 50 EMA breaks", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, life=25),
       notes="On 15-minute NIFTY the closes make a higher high and RSI does not: a divergence, but not yet a trade. One timeframe lower, on 5 minutes, the ATM put is bought as soon as a candle closes "
             "under the rising trend line of the lows or under the 50 EMA. The second way in is the retest: NIFTY comes back up to the broken 50 EMA and a red candle closes under it again. The mirror "
             "after a bullish divergence buys the ATM call. Stop beyond the candle, everything booked at 2 x the risk, out at 15:15.",
       filled="The video names no option: the ATM option of this week is bought. It finds the divergence on the daily chart of a share and enters on the hourly one, for trades that can last days, and "
              "says that the method works on any timeframe: here both charts are smaller, NIFTY on 15 and on 5 minutes, so that the trade opens and closes on the same day. Only the put is spelled out; "
              "the call is its mirror. Ours: closes that turn against the two on each side and lie at most 40 candles apart (RSI 14, closes only, as taught); the divergence counts from its "
              "confirmation to the end of the next session, unless NIFTY closes beyond its second close; the trend line joins the last two turning points (three candles on each side); whichever of "
              "line and average breaks first is the entry, and if NIFTY is already beyond the average when the divergence is confirmed the retest is left. The stop was only shown on the screen: 10 to 40 NIFTY points beyond the "
              "candle. The target 2:1 is theirs; the second lot that they would trail is left out, because with a single lot they book everything there. The head and shoulders of the example is not "
              "asked for, it was only that chart's shape. Hours (9:20 to 14:45) and two trades a day are ours.")
def _(D, Q):
    G, H = P.hist(D, 15, 5), P.hist(D, 5, 4); e, c = H.ind("ema", 50), H.c; day = H.today("09:15", "14:45"); out = {}
    for kn, b, s in _divs(G, "rsi", (G.ind("rsi", 14),)):
        lv = float(G.c[b])
        if kn < G.off - Q["life"] or not (s * (G.c[kn:max(kn, G.off)] - lv) > 0).all(): continue
        first, t = False, None                                                                                      # the break was taken; the candle since which the average is broken
        for i in day:
            if H.m[i] < G.m[kn]: continue
            if not s * (c[i] - lv) > 0: break                                                                       # beyond the second close again: the divergence has failed
            line = not first and P.line_break(H, i, s, 3); over, was = s * (c[i] - e[i]) > 0, s * (c[i - 1] - e[i - 1]) > 0
            if not over: t = None
            elif t is None: t = i
            if line or (over and not was and not first): why = "trend line broken" if line else "50 EMA broken"; first = True
            elif over and i > t + 1 and P.pullback(H, i, e, s): why = "back at the broken 50 EMA"
            else: continue
            m = int(H.m[i])
            if m >= T("09:20"): out.setdefault((m, s), I(D, s, m, P.stop_by(D, s, m, _end(H, i, s)), rr=Q["rr_t"], tag=f"15-minute divergence, {why}"))
            if why[:4] == "back": break
    return _order(out.values())


# ------------------------------------------------------------------------------------------------------ R2-282: liquidity grabs
def _turns(x, k):
    """turning highs of a row of prices (give -x for the lows): above the k before, not below the k after; known k later"""
    w = np.lib.stride_tricks.sliding_window_view(x, 2 * k + 1); a = w[:, k]
    with np.errstate(invalid="ignore"): return np.flatnonzero((a > w[:, :k].max(1)) & (a >= w[:, k + 1:].max(1))) + k


def _pools(H, k=3, good=3.0, n=8, high=2.5):
    """where the stop losses lie, on 5-minute candles -> [(level, side of the trade after a grab, candle the place is known at, candle that first trades through it or None)]: a turning low from
    which the price then rose by `good` average candles, or the floor, touched three times, of `n` candles that stay within `high` average ones after such a rise; highs and ceilings mirror it"""
    if "s82 pools" not in H._c:
        w = H.ind("atr", 14); N = len(H.c); raw = []; seen = set(); view = np.lib.stride_tricks.sliding_window_view
        with np.errstate(invalid="ignore"):
            for a, p, side, known in P.swings(H, k):
                far = np.flatnonzero(-side * ((H.l if side > 0 else H.h)[a + 1:] - p) >= good * w[a])
                if len(far): raw.append((p, -side, max(a + 1 + int(far[0]), known), a + 1))
            for s in (1, -1):
                x, y = (H.l, H.h) if s > 0 else (-H.h, -H.l); f = view(x, n)[12:]; low, top, base, r = f.min(1), view(y, n)[12:].max(1), view(x, 12)[:N - n - 11].min(1), w[11:N - n]
                for u in np.flatnonzero((top - low <= high * r) & (low - base >= good * r) & ((f - low[:, None] <= .3 * r[:, None]).sum(1) >= 3)):
                    lv = s * float(low[u])
                    if (lv, s) not in seen: seen.add((lv, s)); raw.append((lv, s, int(u) + n + 11, int(u) + n + 12))      # a floor that goes on is the same place
            out = []
            for p, s, q, b in raw:
                g = np.flatnonzero(s * ((H.l if s > 0 else H.h)[b:] - p) < 0); g = b + int(g[0]) if len(g) else None
                if g is None or g > q: out.append((p, s, q, g))
        H._c["s82 pools"] = out
    return H._c["s82 pools"]


def _grabs(D, fast=1.5, back=10):
    """today's liquidity grabs on the 1-minute chart -> [(m, s, level, far, g)]: NIFTY rushed through such a place (`fast` average 5-minute candles within ten minutes) and closed back across it at
    minute m, at most `back` minutes later; far: the farthest price of the grab, made at minute g"""
    if "s82 grabs" not in D._oc:
        H = P.hist(D, 5, 3); out = {}
        for p, s, q, g in _pools(H):
            if g is not None and g < H.off: continue                                                                # used up on an earlier day
            x, y = (D.L, D.H) if s > 0 else (D.H, D.L); t0 = int(H.m[q]) + 1                                        # H.m is -1 on earlier days
            with np.errstate(invalid="ignore"): f = np.flatnonzero(s * (x[t0:] - p) < 0)
            if not len(f): continue
            t = t0 + int(f[0])                                                                                      # the first trade beyond the level
            m = next((m for m in range(t, min(t + back + 1, 375)) if s * (D.C[m] - p) > 0), None)
            if m is None: continue
            g = t + int(np.nanargmin(s * x[t:m + 1])); far = float(x[g]); top = np.nanmax(s * y[max(g - 10, 0):g + 1])
            if g < 10: top = max(top, s * D.PC)
            if top - s * far >= fast * H.atr(P.at(H, t)) and ((m, s) not in out or s * (far - out[m, s][1]) < 0): out[m, s] = (p, far, g)
        D._oc["s82 grabs"] = [(m, s) + z for (m, s), z in sorted(out.items())]
    return D._oc["s82 grabs"]


def _ride(D, s, m, far, tag):
    """the trade of both entries: stop 5 points beyond the grab however far that is; target the recent high (low) if it is at least 2 x the risk away, else 2 x the risk; to cost at 1 x"""
    H = P.hist(D, 5, 3); stop = P.stop_by(D, s, m, far - 4 * s, most=500.0); c = float(D.Cf[m]); L = P.last_swings(H, P.at(H, m), s, 1, 2)
    return I(D, s, m, stop, tgt=L[0][1] if L and s * (L[0][1] - c) >= 2 * abs(c - stop) else None, rr=2.0, ibe=1.0, tag=tag)


@strat("R2-282-1", "Liquidity grab at a swing low or high, entered at once, 1-minute scalp", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45"),
       notes="A place full of stop losses is marked on 5-minute NIFTY: under a swing low from which the price made a good rise, or under a floor that held again and again after a sharp rise. When "
             "NIFTY rushes through that level and comes straight back, the scalper does not wait for more: at the first 1-minute close back above it the ATM call is bought. The mirror above a swing "
             "high or a flat ceiling buys the ATM put. Stop some points beyond the farthest price of the grab; target the recent high (low) or at least 1:2; at 1:1 the stop goes to cost.",
       filled="The video names no option: the ATM option of this week is bought. It explains the method on 5-minute Bitcoin, trades it on 1-minute Solana and shows it on a NIFTY chart: the levels come "
              "from 5-minute candles of today and the three sessions before, the grab is read on 1 minute. The words 'good', 'fast' and 'at once' got numbers: a turning point with three candles on "
              "each side and a move of at least three average candles away from it; a floor or ceiling is eight candles within 2.5 average ones, touched three times, at least three average candles "
              "away from where the move of the hour before began; the rush covers 1.5 average 5-minute candles in the ten minutes before its farthest price; the close back comes within ten minutes, as "
              "the trader allows one or two closes beyond. Each level is used once, by the first trade through it. The stop is 5 points beyond the grab, however far that is, and never nearer than 10 "
              "points, because the trader warns of small and misplaced stops. The recent high is the last 5-minute turning point, taken when it is at least 2 x the risk away, otherwise 2 x the risk. "
              "The trader calls the stop to cost a choice; it is used. Hours (9:20 to 14:45, out at 15:15) and three trades a day are ours.")
def _(D, Q): return [_ride(D, s, m, far, f"stops at {p:.0f} taken, back at once") for m, s, p, far, g in _grabs(D) if m >= T("09:20")]


@strat("R2-282-2", "Liquidity grab, change of character, then entry on the trapping pullback", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", life=90),
       notes="NIFTY rushes through a swing low or a flat floor, where stop losses lie, and comes straight back above it: a liquidity grab, read on 1 minute. The trader then waits for a change of "
             "character: a candle closes above the last high of the fall. Even then nothing is bought at once: the price has to pull back and take a small low, which traps a few more traders. The ATM "
             "call is bought at the first green candle that closes back above that small low; the mirror after a grab above a swing high buys the ATM put. Stop some points beyond the farthest price "
             "of the grab; target the recent high (low) or at least 1:2; at 1:1 the stop goes to cost.",
       filled="The video names no option: the ATM option of this week is bought. The explanation runs on 5 minutes, the live trade of this method on 1 minute: levels from 5-minute candles, everything "
              "after that on 1 minute. The grab is measured as in R2-282-1: a level with a move of three average candles away from it, a rush of 1.5 average 5-minute candles within ten minutes, back "
              "within ten minutes. Ours too: the last high of the fall is the last 1-minute high above the two candles on each side of it that is known when the price is back; the small low is the "
              "last 1-minute low under both its neighbours since the grab; everything has to happen within 90 minutes after the return and before the grab's farthest price is passed. The trader would "
              "also accept a plain pullback but waits for the small low to be taken in the live trade: that is played. The stop is 5 points beyond the grab, however far that is, and never nearer than "
              "10 points, because the trader warns of small and misplaced stops. The recent high is the last 5-minute turning point, taken when it is at least 2 x the risk away, otherwise 2 x the "
              "risk. The trader calls the stop to cost a choice; it is used. Hours (9:20 to 14:45, out at 15:15) and two trades a day are ours.")
def _(D, Q):
    out = {}; tops = {s: _turns(D.H if s > 0 else -D.L, 2) for s in (1, -1)}; lows = {s: _turns(-D.L if s > 0 else D.H, 1) for s in (1, -1)}
    for m0, s, p, far, g in _grabs(D):
        x, y = (D.L, D.H) if s > 0 else (D.H, D.L); a = tops[s]; a = a[(a < g) & (a + 2 <= m0)]
        if not len(a): continue
        hi, turned, small = float(y[a[-1]]), False, None
        for m in range(m0, min(m0 + Q["life"], T("14:45")) + 1):
            if s * (x[m] - far) < 0: break                                                                          # the grab's own low is gone: the set-up is over
            if not turned: turned = s * (D.C[m] - hi) > 0; continue                                                 # the change of character
            if small is None:
                b = lows[s]; b = b[(b > g) & (b + 1 < m)]
                if len(b) and s * (x[m] - x[b[-1]]) < 0: small = float(x[b[-1]])                                    # the small low is taken
            if small is not None and s * (D.C[m] - small) > 0 and s * (D.C[m] - D.O[m]) > 0:
                if m >= T("09:20"): out.setdefault((m, s), _ride(D, s, m, far, f"stops at {p:.0f} taken, turned, pullback done"))
                break
    return _order(out.values())


@strat("R2-282-3", "Resistance broken on high volume after a liquidity grab and pullbacks", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, vol=1.5, look=60, near=.5, stay=4),
       notes="On 5-minute NIFTY a break of an important swing high is trusted only when the way to it was right: after that high the price first took the stops under a swing low and turned, then "
             "climbed with at least one pullback instead of a straight run, and did not linger under the level. When a strong candle then closes above the high, with the trend and on much higher "
             "volume than before, the ATM call is bought. The mirror, a swing low broken after a grab above a high, buys the ATM put. Stop beyond the candle, target 2 x the risk, out at 15:15.",
       filled="The video names no option: the ATM option of this week is bought. The example is a 5-minute Bitcoin chart: played on 5-minute NIFTY. NIFTY has no volume of its own: the contracts traded "
              "in this week's options near the money stand in, at least 1.5 times the average of the ten candles before. Ours: the resistance is any turning point of today and the three sessions "
              "before, with three candles on each side and no close beyond it since; the grab came within the last 60 candles, by a wick or with one or two closes beyond, at a low from which the price "
              "had risen by three average candles or under a flat floor; a pullback is a candle whose low is under both its neighbours; lingering means that more than four of the ten candles before "
              "the break came within half an average candle of the level; a strong candle is at least as big as the average one with a body of 60% or more; the trend is NIFTY against its 15-minute EMA "
              "20 and yesterday's close. Breakdowns are not spelled out and mirror the breakouts. Left out: the follow-through after a real break, which is only seen once one is in. No stop and no "
              "target is given: 10 to 40 NIFTY points beyond the candle, and twice the risk. Hours (9:20 to 14:45) and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5, 3); v = P.vol_bars(D, 5); c, out = H.c, []; back = []
    for p, s, q, g in _pools(H):                                                                                    # the grabs on this chart: beyond the level, back within two closes
        j = next((j for j in range(g, min(g + 3, len(c))) if s * (c[j] - p) > 0), None) if g is not None else None
        if j is not None: back.append((j, s))
    for i in H.today("09:20", "14:45"):
        s, z = P.strong(H, i), i - H.off
        if not s or z < 3 or not v[z] >= Q["vol"] * v[max(z - 10, 0):z].mean(): continue
        m, w, y = int(H.m[i]), Q["near"] * H.atr(i - 1), H.h if s > 0 else H.l
        for a, p in P.last_swings(H, i - 1, s, 60, 3):
            if not s * (c[i] - p) > 0 or (s * (c[a + 1:i] - p) > 0).any(): continue                                 # the first close beyond the level
            j = max((j for j, d in back if d == s and max(a, i - Q["look"]) < j < i), default=None)
            if j is None or not any(j < b < i for b, _ in P.last_swings(H, i, -s, 12, 1)) or (s * (y[i - 10:i] - p) >= -w).sum() > Q["stay"] or P.view(D, m) != s: continue
            out.append(I(D, s, m, P.stop_by(D, s, m, _end(H, i, s)), rr=Q["rr_t"], tag=f"{p:.0f} broken on volume after a grab")); break
    return out


skip("R2-284", "A NIFTY future is bought and renewed every month against one December put: a hedged position held for months, without a signal that opens and closes on the same day.")
