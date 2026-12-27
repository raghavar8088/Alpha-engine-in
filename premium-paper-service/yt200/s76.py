"""Coder 76: R1-038-1 R1-038-2 R1-040 R1-042 R1-050 R1-051 R1-057 R1-059 R1-060 (a zone tool with RSI, scalps on pullbacks, bands and trend lines, a Fibonacci hammer,
RSI's own trend line, a VWAP break after a resistance break)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, opt_intent, sig_from, pivots, vwap_arr, NAN


# ------------------------------------------------------------------------------------------------------ R1-038-1
@strat("R1-038-1", "Break of a daily zone with RSI between 40 and 50, out when RSI nears 30", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", low=40.0, mid=50.0, out=30.0, near=10.0),
       notes="3-minute NIFTY with levels that are worked out anew every morning, bands, a fast average and RSI. When a candle closes below one of the levels while the price is under the "
             "middle of the bands and under the average, and RSI stands between 40 and 50, the ATM put is bought at that close. With RSI already under 40 nothing is bought, nor with a "
             "support right below the price. The put is sold when RSI has come down to 30; the stop is just above the breaking candle. The mirror buys the ATM call: a close above a "
             "level, RSI between 50 and 60, out at 70; at most three trades a day.",
       filled="The zones, the bands and the black line belong to the channel's own tool and are only shown, not explained. Stand-ins: for the zones, which change every day and are ready "
              "before the open, the daily pivot levels, with the central pivot range as one zone that has to be left; for the bands Bollinger (20, 2), whose middle line parts the buying "
              "from the selling side; for the black line the 9 EMA; RSI 14. The chart is not named: 3 minutes, as the channel says for its tool in a later video. A stop is mentioned "
              "without a level: 10 to 40 NIFTY points, beyond the breaking candle. Calls are described in one sentence only, so they mirror the puts. 'Right at' a support or resistance "
              "means less than 10 points from yesterday's high, low or close or a 15-minute turning point. Hours (9:20 to 14:45, out at 15:15) and three trades a day are ours.")
def _(D, Q):
    if not np.isfinite(D.PC): return []
    H = P.hist(D, 3, 3); r, e, mid = H.ind("rsi", 14), H.ind("ema", 9), H.ind("bb", 20, 2.0)[1]; out = []
    lv = {s: [x for k, x in pivots(D).items() if k not in ("P", "BC" if s > 0 else "TC")] for s in (1, -1)}         # the central range is one zone: only its far edge counts
    with np.errstate(invalid="ignore"): done = {1: sig_from(D, 3, r[H.off:] >= 100 - Q["out"]), -1: sig_from(D, 3, r[H.off:] <= Q["out"])}
    for i in H.today("09:20", "14:45"):
        c, b = float(H.c[i]), float(H.c[i - 1]); s = 1 if c > b else -1
        if not any(s * (c - x) > 0 and s * (b - x) <= 0 for x in lv[s]) or not (s * (c - mid[i]) > 0 and s * (c - e[i]) > 0): continue
        z = r[i] if s < 0 else 100 - r[i]                                         # calls: 50 to 60 is the mirror of 40 to 50
        if not Q["low"] <= z < Q["mid"]: continue
        m = int(H.m[i])
        if any(0 < s * (x - c) <= Q["near"] for x in P.sr(D, m, rounds=False)): continue
        out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), sig=done[s], tag="zone broken, RSI not used up"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-038-2
@strat("R1-038-2", "Morning pullback to the middle of the premium's own rise, 1-minute", "buy",
       P=dict(strike="sig", maxn=3, t1="10:59", top=.5, deep=.618, least=.10, tp=36.0),
       notes="The 1-minute premium charts of the ATM call and the ATM put of the same strike stand side by side; the strike is fixed by NIFTY's opening price. On each chart the lowest "
             "price of the day is the bottom and the highest price since then the top. Once the rise is a real one (it has passed the last high before the bottom), the first return to "
             "the 50 to 61.8% pullback of that rise buys that option. If the bottom breaks, the lines are invalid and are drawn again from the new low; a premium that is only falling is "
             "never bought. Stop just under the bottom, target 36 points; entries until 11:00, at most three a day.",
       filled="The channel's pullback tool does not tell its ratios: 50 to 61.8% is used. The video trades Bank Nifty: played on NIFTY, and the 80 points of its target become 36 (Bank Nifty is about 2.2 times "
              "as high). 'Let the trend form' is read as a rise that is worth at least 10% of the premium and goes above the last turning point before the bottom (or above the first price, if there "
              "was none). The trader names 10:30 as the usual end and 11:00 as the last minute: 11:00 is used. Left out: the smaller target of 50 to 60 points for a sideways day, which cannot be known "
              "beforehand, and the remark that one may also sell the option at the pullback. One price a minute is recorded, so the wicks are those of the minute prices. Three trades a day are ours.")
def _(D, Q):
    if not np.isfinite(D.open): return []
    K, out = D.atm(0, D.open), []
    for s in (1, -1):
        C = P.opt_chart(D, s, K, 0, 1, 0)
        if C is None: continue
        o, h, l, c = C.o.tolist(), C.h.tolist(), C.l.tolist(), C.c.tolist(); b = None; lo = hi = before = first = NAN; used = False
        for j in range(T("10:59") + 1):
            if not c[j] == c[j]: continue
            if first != first: first = o[j]
            if b is None or l[j] < lo:                                            # a new low of the day: the lines start again from here
                L = [p for a, p in P.last_swings(C, j, 1, 1, 2)]; before = L[0] if L else first if b is not None else NAN
                b, lo, hi, used = j, l[j], c[j], False; continue
            if h[j] > hi: hi, used = h[j], False
            z, deep = hi - Q["top"] * (hi - lo), hi - Q["deep"] * (hi - lo)
            if used or hi - lo < Q["least"] * lo or hi <= before or not (l[j] <= z and c[j] >= deep): continue
            used = True; out.append(opt_intent(s, j, K, 0, stop=max(lo - .5, .05), ptgt_pts=Q["tp"], tag=f"pullback of the {'call' if s > 0 else 'put'}'s rise"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ trend lines drawn through two turning points
def _line(H, i, side, k=3, rise=None, look=10 ** 6):
    """the line through today's last two turning highs (side 1) or lows (side -1) known at candle i -> (its price at i, at i - 1, index and index of the two
    points) or None. rise True / False: only a rising / falling one; look: the last point is at most this many candles old"""
    L = P.last_swings(H, i, side, 2, k, today=True)
    if len(L) < 2 or i - L[0][0] > look: return None
    (b, y2), (a, y1) = L; g = (y2 - y1) / (b - a)
    return None if rise is not None and (g > 0) != rise else (y2 + g * (i - b), y2 + g * (i - 1 - b), a, b)


def _through(H, i, s, k=3, **kw):
    """candle i is the first to close through that line in direction s"""
    z = _line(H, i, s, k, **kw); return z is not None and s * (H.c[i] - z[0]) > 0 and s * (H.c[i - 1] - z[1]) <= 0


# ------------------------------------------------------------------------------------------------------ R1-040
def _to_cost(D, Q, pos, m):
    """from the second candle after the entry the stop stands at cost, then just beyond the last finished candle; it is only ever moved in the trade's favour"""
    s, x, B = pos.s, pos.x, D.bars(3); q = D.L[m] if s > 0 else D.H[m]
    if x.get("lv") is not None and s * (q - x["lv"]) <= 0: return "trailing stop" if x.get("run") else "back at cost"
    j = B.at(m)
    if j - B.at(pos.m0) < Q["cost"]: return None
    for lv, run in ((pos.ref, 0), (float(B.l[j] if s > 0 else B.h[j]), 1)):
        if s * (D.Cf[m] - lv) > 0 and (x.get("lv") is None or s * (lv - x["lv"]) > 0): x["lv"], x["run"] = lv, run
    return None


@strat("R1-040", "Bollinger band touched, then a trend line broken, stop to cost, 3-minute", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", wait=10, cost=2), manage=_to_cost,
       notes="3-minute NIFTY with Bollinger Bands (20, 2): nothing is done in the middle of the bands, first the price has to touch the upper one. When it then turns and a candle closes "
             "below the rising line under the last two small lows, the ATM put is bought. The stop stands just above the last two candles, goes to cost after two candles and then follows "
             "just above each finished candle; there is no target. The mirror after a touch of the lower band buys the ATM call, but there the candle must also close above the high of "
             "the one before it. One trade for each touch, at most three a day.",
       filled="The lines were drawn by hand through two points: here through the last two turning points of today that are lower (higher) than the candle on each side. The line must break within ten "
              "candles of the touch. The stop, 'about 10 points' in the video, lies beyond the last two candles, 10 to 40 NIFTY points away; it is moved to cost only if the trade is not under "
              "water at that moment. A support or resistance that is touched or broken falsely is named as a second condition, but several of the examples have none: it is not demanded. The trader plays "
              "mostly the falling side; both are played as shown. Strike (ATM, this week), hours (9:20 to 14:45, out at 15:15) and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 3, 2); lo, _, hi = H.ind("bb", 20, 2.0); out = []; side = 0; at = -99
    for i in H.today("09:15", "14:45"):
        up, dn = H.h[i] >= hi[i], H.l[i] <= lo[i]
        if up != dn: side, at = (-1 if up else 1), i                              # the band touched last gives the side
        s = side; m = int(H.m[i])
        if not s or i - at > Q["wait"] or m < T("09:20") or not _through(H, i, s, 1, rise=s < 0) or (s > 0 and not H.c[i] > H.h[i - 1]): continue
        out.append(I(D, s, m, P.stop_by(D, s, m, min(H.l[i - 1:i + 1]) if s > 0 else max(H.h[i - 1:i + 1])), tag="band touched, trend line broken")); side = 0
    return out


# ------------------------------------------------------------------------------------------------------ R1-042
@strat("R1-042", "1-minute trend line break on the right side of the 200 EMA, target 1:3", "buy",
       P=dict(maxn=4, t0="09:20", t1="14:45", rr_t=3.0),
       notes="1-minute NIFTY with the 200 EMA: above it only calls are bought, below it only puts. A trend line is drawn over the last two turning highs of the day; the first candle that "
             "closes above a falling one while the price is above the 200 EMA buys the ATM call. The stop is the low of that very candle, the target three times the risk. Below the "
             "average the mirror buys the put: a rising line under the last two turning lows is broken downwards, stop at that candle's high. At most four trades a day; a line break "
             "against the average is ignored.",
       filled="The lines were drawn by hand: here they join the last two turning points of today, each the highest (lowest) of the three candles on both sides; without two such points on a sloping "
              "line there is no trade, which stands for the trader's 'no proper structure'. The stop is as small as in the video (they speak of two to three points): at least 3, at most 40 NIFTY "
              "points. Their examples ran from 1:2 to 1:9; 1:3 is the target they name. They call three or four scalps a day enough: four at most. Strike (ATM, this week) and hours (9:20 "
              "to 14:45, out at 15:15) are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); e = H.ind("ema", 200); out = []
    for i in H.today("09:20", "14:45"):
        s = 1 if H.c[i] > e[i] else -1 if H.c[i] < e[i] else 0
        if s and _through(H, i, s, 3, rise=s < 0): m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i], least=3), rr=Q["rr_t"], tag="trend line broken"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-050
@strat("R1-050", "2-minute pullback to VWAP, RSI dips under its middle line and comes back, 1:2", "buy",
       P=dict(strike="itm2", maxn=4, t0="09:20", t1="12:59", rr_t=2.0, near=.0015, look=10, back=5, body=.5),
       notes="2-minute NIFTY: above the day's average price only calls, below it only puts, and never without a pullback. For a call a red candle comes, the momentum line dips under its "
             "middle and turns up over it again, and a green candle of normal shape closes above the high of that red candle while the price is still close to the average. The call 100 "
             "points in the money is bought, stop just under the pullback, target 1:2. Below the average the mirror (a green candle, then a red one through its low) buys the put. A new "
             "signal for the other side ends the trade; entries until 1 pm, at most four a day.",
       filled="The app's own RSI strength indicator is not public: RSI 14 stands in, with 50 as its centre line; the dip may lie up to ten candles back. NIFTY has no volume, so VWAP is the "
              "plain average of the day's prices. 'Close to VWAP' is within 0.15%, the red candle lies at most five candles back, and a candle whose body is less than half of its length counts as "
              "one with a big wick and is ignored. The stop is at least 8 NIFTY points, the lower end of the trader's 8 to 12. Lower highs are named as a warning for a running "
              "trade: it is cut when the signal for the other side comes, as in the example. Left out: half quantity after 1 pm (one lot cannot be halved, and they advise to be done with new "
              "entries by then), adding to a running trade, and the trailing stop, for which no method is given.")
def _(D, Q):
    H = P.hist(D, 2, 2); r = H.ind("rsi", 14); vw = vwap_arr(D); a = H.off; found = []; turn = {1: np.zeros(375, bool), -1: np.zeros(375, bool)}
    for i in H.today("09:20", "12:59"):
        m = int(H.m[i]); c, v = float(H.c[i]), float(vw[m]); s = 1 if c > v else -1; far = H.h if s > 0 else H.l
        if P.color(H, i) != s or P.body(H, i) < Q["body"] * P.rng(H, i) or not abs(c - v) <= Q["near"] * c or not s * (r[i] - 50) > 0: continue
        b = next((j for j in range(i - 1, max(i - Q["back"], a) - 1, -1) if P.color(H, j) == -s), None)          # the pullback candle
        if b is None or not s * (c - far[b]) > 0 or any(s * (H.c[j] - far[b]) > 0 for j in range(b + 1, i)): continue
        if not (s * (r[max(i - Q["look"], a):i] - 50) < 0).any(): continue
        turn[s][m] = True; found.append((s, m, float(H.l[b:i + 1].min() if s > 0 else H.h[b:i + 1].max())))
    return [I(D, s, m, P.stop_by(D, s, m, x, least=8), rr=Q["rr_t"], sig=turn[-s], tag="pullback to VWAP is over") for s, m, x in found]


# ------------------------------------------------------------------------------------------------------ R1-051
@strat("R1-051", "Hammer at a Fibonacci line, bought above it, 10-point stop, 20-point target", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", sl=10.0, tp=20.0, wait=3, least=3.0),
       notes="On the 3-minute chart a Fibonacci is drawn over the last move up, and the trader waits until the price has come back to one of its lines. There a hammer must form: a small "
             "body with a long lower wick that touches the line and closes above it. They do not buy the hammer itself but wait until a candle closes above its high, within three "
             "candles. Then the ATM call is bought with a stop of 10 and a target of 20 points of premium. The mirror, a shooting star at a line of the last move down, is a hammer on the "
             "put's own chart and buys the put.",
       filled="The trader reads the picture from the option's price (entry 290, stop 280, target 310) and does not say whether it is a call or a put: both are played. The desk records one option "
              "price a minute, too coarse for a wick, so the hammer is read on NIFTY. Which line it was is not said: 38.2, 50 and 61.8% all count. The move is the last one between two turning points, "
              "at least three average candles long. The chart is not named, only that 5 minutes look the same: 3 minutes. The stop under the hammer, which they call the proper but too wide one, "
              "is left out as in the video. Strike (ATM, this week), hours (9:20 to 14:45, out at 15:15) and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 3, 2); out = []; last = 0
    for i in H.today("09:15", "14:42"):
        s = P.pin(H, i); g = P.leg(H, i, 3) if s else None
        if g is None or g[2] != s or not abs(g[1] - g[0]) >= Q["least"] * H.atr(i - 1): continue
        if not any(P.rejection(H, i, P.fib(g[0], g[1], x), s) for x in (.382, .5, .618)): continue
        top, low = (H.h[i], H.l[i]) if s > 0 else (H.l[i], H.h[i])
        for q in range(i + 1, min(i + 1 + Q["wait"], len(H.c))):
            if not np.isfinite(H.c[q]) or s * (H.c[q] - low) < 0: break
            if s * (H.c[q] - top) > 0:
                if q != last: out.append(I(D, s, int(H.m[q]), pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag="held above the hammer" if s > 0 else "held under the shooting star")); last = q
                break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-057
@strat("R1-057", "Trend line broken on the price and on RSI together, a false break traded back", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, look=30, wait=6),
       notes="On 5-minute NIFTY a line is drawn over the last two turning highs (or under the last two lows), and a second one on RSI over the very same candles. A close above the price "
             "line is only bought when RSI is above its own line too: then the break is real and the ATM call is bought. If RSI stays under its line the break is false: nothing is "
             "bought, and when the price closes back inside, the ATM put is bought for the large move the other way that the trader expects after a false break. The mirror under the "
             "lows: both lines broken buys the put, a false breakdown that closes back inside buys the call. Stop beyond the last candle (after a false break beyond its farthest point), target 1:2, "
             "two trades a day.",
       filled="The lines were drawn by hand: here through the last two turning points of today, rising, falling or flat; the break has to come within 30 candles of the second one. The trader says "
              "that one may catch the big move after a false break but not where to enter: at the close back inside the line, within six candles; if RSI breaks its line in that time while the price is "
              "still outside, the break counts as real after all. No stop and no target is given: 10 to 40 NIFTY points, and twice the risk. They name 5 minutes, 15 minutes and the "
              "day: 5 minutes is used; RSI length 14. Strike (ATM, this week), hours (9:20 to 14:45, out at 15:15) and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5, 3); r = H.ind("rsi", 14); out = []; seen = set(); c = H.c
    def ours(i, z, s): return r[z[3]] + (r[z[3]] - r[z[2]]) / (z[3] - z[2]) * (i - z[3])                                   # RSI's own line at candle i
    for i in H.today("09:15", "14:45"):
        for s in (1, -1):
            z = _line(H, i, s, 3, look=Q["look"])
            if z is None or (s, z[2], z[3]) in seen or not (s * (c[i] - z[0]) > 0 and s * (c[i - 1] - z[1]) <= 0): continue
            seen.add((s, z[2], z[3])); g = z[0] - z[1]
            for q in range(i, min(i + 1 + Q["wait"], len(c))):                                                        # the break, and what becomes of it
                if not np.isfinite(c[q]): break
                y = z[0] + g * (q - i); m = int(H.m[q]); d = 0
                if s * (c[q] - y) <= 0: d, x, tag = -s, (float(H.h[i:q + 1].max()) if s > 0 else float(H.l[i:q + 1].min())), "false break, back inside the line"
                elif s * (r[q] - ours(q, z, s)) > 0: d, x, tag = s, float(H.l[q] if s > 0 else H.h[q]), "price and RSI broke their lines"
                if d:
                    if T("09:20") <= m <= T("14:45"): out.append(I(D, d, m, P.stop_by(D, d, m, x), rr=Q["rr_t"], tag=tag))
                    break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-059
@strat("R1-059", "Scalp pullbacks to the 20 average and to support lines after 9:45, 1-minute", "buy",
       P=dict(maxn=6, t0="09:45", t1="14:45", tol=.0002, room=8.0, far=10, rr_t=2.0),
       notes="1-minute NIFTY, never in the first half hour. When the 20-period average rises on the 1-minute and the 5-minute chart, the price is left to come back to a level: that "
             "average on either chart, yesterday's high, the central pivot range, or a line where it turned earlier today. If it holds and a green candle closes above the high of the one "
             "before, the ATM call is bought and booked quickly at the next line or swing high. Against the trend a line may be scalped too: a call at support while the 1-minute average "
             "falls, a put at a resistance such as the day's high while it rises; these are booked as soon as the price touches the 20 average. If the level gives way on a close there is "
             "no trade; in a falling market everything is mirrored with puts.",
       filled="A stop is always demanded but never given: 10 to 40 NIFTY points, beyond the pullback and the level. The lines were drawn by hand: here the last two turning highs and lows of today "
              "(above or below the five candles on each side). A pullback counts when the price comes within 0.02% of the level after having been at least 8 points away in the last ten minutes, and only once: "
              "it has to move away again before the next. The next line is the nearest one "
              "at least 8 points off, else twice the risk. Only calls with the trend were shown; the puts are their mirror. The trader bought without a bullish candle a few times: only the confirmed way is "
              "played. Left out: adding to a losing position, which goes against their own advice on stops, and leaving at cost when a move stalls, for which no time is given. They made about 13 trades and "
              "called it too many: six at most, about half. Strike (ATM, this week) and the last entry at 14:45 are ours.")
def _(D, Q):
    if not np.isfinite(D.PC): return []
    H, G = P.hist(D, 1, 2), P.hist(D, 5, 4); a, b = H.ind("sma", 20), G.ind("sma", 20); pv = pivots(D); marks = [D.PH, pv["TC"], pv["BC"]]; out = []; f = H.off; room = Q["room"]; last = {1: 0, -1: 0}
    o, h, l, c, av = H.o.tolist(), H.h.tolist(), H.l.tolist(), H.c.tolist(), a.tolist()
    with np.errstate(invalid="ignore"): home = {1: H.h[f:] >= a[f:], -1: H.l[f:] <= a[f:]}                                    # the price is back at the 20 average
    for i in H.today("09:45", "14:45"):
        s = 1 if c[i] > h[i - 1] and c[i] > o[i] else -1 if c[i] < l[i - 1] and c[i] < o[i] else 0
        if not s: continue
        m = int(H.m[i]); g = P.at(G, m); t1 = 1 if av[i] > av[i - 5] else -1; t5 = 1 if G.c[g] > b[g] > b[g - 1] else -1 if G.c[g] < b[g] < b[g - 1] else 0; trend = t1 == t5 == s
        if not trend and (t1 == s or s * (av[i] - c[i]) < room): continue                                                     # against the trend: only with room up to the average
        turns = [x[1] for z in (1, -1) for x in P.last_swings(H, i, z, 2, 5, today=True)]; day = max(h[f:i - 1]) if s < 0 else min(l[f:i - 1]); lines = marks + turns + [day]
        near, tol = (min(l[i - 1], l[i]) if s > 0 else max(h[i - 1], h[i])), Q["tol"] * c[i]; w = (h if s > 0 else l)[max(i - Q["far"], last[s] + 1):i - 1]
        if not w: continue
        away = max(w) if s > 0 else min(w)                                                                                # how far off it has been since the last signal
        held = [x for x in lines + [float(b[g])] + ([av[i]] if trend else []) if s * (near - x) <= tol and s * (c[i] - x) > 0 and s * (c[i - 1] - x) >= -tol and s * (away - x) >= room]
        if not held: continue
        last[s] = i; lv = min(held, key=lambda x: abs(x - near)); st = P.stop_by(D, s, m, min(near, lv) if s > 0 else max(near, lv))
        if not trend: out.append(I(D, s, m, st, sig=home[s], tag="line held, against the trend")); continue
        t = P.around(lines, c[i], room)[0 if s > 0 else 1]; tag = "pullback to the 20 average" if lv in (av[i], float(b[g])) else "pullback to a line"
        out.append(I(D, s, m, st, tgt=t, tag=tag) if t == t else I(D, s, m, st, rr=Q["rr_t"], tag=tag))
    return out


# ------------------------------------------------------------------------------------------------------ R1-060
def _daily_line(D, s, n=60, k=3):
    """yesterday's close lies above a rising line under the last two turning lows of the daily closes (s 1), or below a falling line over the last two highs (s -1)"""
    z = s * D.daily_series(n)[:, 3]; N = len(z); L = [i for i in range(k, N - k) if z[i] == z[i - k:i + k + 1].min()][-2:]
    if len(L) < 2: return False
    a, b = L; g = (z[b] - z[a]) / (b - a); return bool(g > 0 and z[-1] > z[b] + g * (N - 1 - b))


@strat("R1-060", "Sharp 5-minute break of resistance, then VWAP, with the daily trend line", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rng=24, big=1.5),
       notes="The day's direction comes first: on the daily chart NIFTY holds above a rising trend line, and on 5 minutes the last sharp break, yesterday or today, went up (one big "
             "candle that closed above the resistance over a pause in the market). Then only calls are looked for, even if the price dips again: the ATM call is bought when a 5-minute "
             "candle closes up through VWAP. Stop just under the entry candle, target the next resistance; a move back to cost on the way is sat through. The mirror, a falling daily line "
             "and a sharp break of support, buys the put when VWAP breaks downwards. The daily line and the last sharp break have to agree, so there is a trade on about one day in four "
             "only.",
       filled="The entry is read on NIFTY futures, which are not recorded: NIFTY's own average price of the day stands in for their VWAP. Levels, trend line and patterns were drawn by "
              "hand: the daily line runs through the last two turning points of the daily closes; the resistance is the highest price of the 24 candles before (two hours), broken by a "
              "candle of at least 1.5 times the average length with a body of 60% or more. The inverse head and shoulders, the flag and the channel are names for the same break, and the "
              "15-minute chart shows the same resistance: they are not asked for separately. A stop is mentioned but not where: 10 to 40 NIFTY points. The target was 26,000, a round "
              "level: here the next support or resistance at least as far away as the stop, round hundreds included. The trader only says that a falling market is to be sold: the put is "
              "the mirror. Shown on an expiry day, played every day. Strike (ATM, this week), hours (9:20 to 14:45, out at 15:15) and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5, 4); vw = vwap_arr(D); out = []; ok = {s: _daily_line(D, s) for s in (1, -1)}; f = np.flatnonzero(H.day == 1); last = 0; n = Q["rng"]
    if not len(f) or not (ok[1] or ok[-1]): return []
    for i in range(int(f[0]), H.off + H.n):
        if not np.isfinite(H.c[i]): continue
        z = P.strong(H, i, .6, Q["big"])
        if z and i >= n and z * (H.c[i] - (H.h[i - n:i].max() if z > 0 else H.l[i - n:i].min())) > 0: last = z       # the last sharp break of a two-hour range
        m = int(H.m[i]); s = last
        if i <= H.off or not T("09:20") <= m <= T("14:45") or not s or not ok[s]: continue
        if P.color(H, i) != s or not (s * (H.c[i] - vw[m]) > 0 and s * (H.c[i - 1] - vw[H.m[i - 1]]) <= 0): continue
        st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); c = float(D.Cf[m]); t = P.around(P.sr(D, m), c, abs(c - st))[0 if s > 0 else 1]
        out.append(I(D, s, m, st, tgt=t, tag="VWAP broken after the sharp break") if t == t else I(D, s, m, st, rr=2.0, tag="VWAP broken after the sharp break"))
    return out
