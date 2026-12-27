"""Coder 30: R1-258 R1-269 R2-019 R2-022-2 R2-057-1 R2-057-2 R2-227 (the day's first 5-minute candle in five ways, an early entry after a 9/21 EMA cross, an
expiry-day scalp on an app's signal)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, candle, first_break


# ------------------------------------------------------------------------------------------------------ R1-258
@strat("R1-258", "First 5-minute candle broken after 9:20, 10-point scalp", "buy",
       P=dict(maxn=1, t0="09:20", t1="14:45", tp=10.0),
       notes="The high and low of NIFTY's first 5-minute candle (9:15 to 9:20) are marked. The first 1-minute candle that closes above the high buys the ATM call; the first one "
             "that closes below the low buys the ATM put. The target is 10 NIFTY points from there, so a trade mostly lasts only a few minutes. The stop is the other end of that first "
             "candle, at most 40 points away. Only the day's first break is traded.",
       filled="The captions are very poor: the first 5-minute candle, its break and the 10 points are clear, the rest is not. The trader's sheet also tries other targets; 10 points is "
              "the one they stress. No stop is spoken: the other end of the first candle, 10 to 40 points away. No put side is spoken: a break works both ways, so the mirror is played. "
              "The video names no option: the ATM option of this week is bought. A break is a 1-minute close, as a 10-point target leaves no room to wait for a 5-minute one. One trade a "
              "day, as the sheet seems to hold one result a day. Last entry 14:45, out at 15:15.")
def _(D, Q):
    B = candle(D, "09:15", 5); x = first_break(D, B["h"], B["l"], "09:20", "14:45") if B else None
    if x is None: return []
    s, m = x; return [I(D, s, m, P.stop_by(D, s, m, B["l"] if s > 0 else B["h"]), pts=Q["tp"], tag="first candle broken")]


# ------------------------------------------------------------------------------------------------------ R1-269
@strat("R1-269", "First 5-minute candle broken, held and retested, Fibonacci lines as targets", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", fib=(.618, 1.618, 2.618)),
       notes="The high and low of NIFTY's first 5-minute candle stay marked for the day. A 5-minute candle closes above the high, the next one stays above it, and a candle that comes back "
             "to the high finds support there and closes green: the ATM call is bought at that close. If the next candle falls back, the break does not count; the mirror under the low "
             "buys the put. The stop lies just beyond the retested line. Half leaves at the next Fibonacci line; then the stop trails and the other half runs up to the third line.",
       filled="The video names no option: the ATM option of this week is bought. The Fibonacci ratios are only drawn on the screen; on the upload day (7 August 2025), which fits what is described, NIFTY "
              "turned close to 0.618 and 1.618 times the candle's height beyond it. These are the usual 1.618 and 2.618 lines, so they are used, with 2.618 heights for the third line. The stop is pointed at on the chart; for "
              "a put they say 'above this level': just beyond the line and the retest candle, 10 to 40 points. 'Trail by 50%' is read as: once the first line is reached, the stop follows the "
              "best price at half the distance made up to that line. The first target is the first line at least as far away as the stop. The line in the middle of the candle has no rule, and "
              "a reversal trade from an outer line is only pointed at once: both are left out. Ours: two trades a day, 9:20 to 14:45, out at 15:15.")
def _(D, Q):
    B = candle(D, "09:15", 5); out = []; seen = set()
    if B is None: return out
    H = P.hist(D, 5); day = H.today("09:20", "14:45"); r = B["h"] - B["l"]
    for s, lv in ((1, B["h"]), (-1, B["l"])):
        for i in day:
            if not s * (H.c[i] - lv) > 0 or s * (H.c[i - 1] - lv) > 0: continue                       # not the candle that breaks the line
            if i + 1 >= len(H.c) or not s * (H.c[i + 1] - lv) > 0: continue                          # the next candle did not stay beyond it
            q = P.retest_at(H, lv, s, i)
            if q is None or q > day[-1] or (s, q) in seen: continue
            m = int(H.m[q]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, min(lv, H.l[q]) if s > 0 else max(lv, H.h[q]))
            L = [x for x in (lv + s * f * r for f in Q["fib"]) if s * (x - c) >= abs(c - st)]
            if not L: continue
            d = abs(L[0] - c); more = {"itgt2": float(L[-1]), "itrail": (d, d / 2)} if len(L) > 1 else {}
            seen.add((s, q)); out.append(I(D, s, m, st, tgt=float(L[0]), tag="retest of the first candle held", **more))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-019
def _against(D, s, m):
    """the market is clearly against side s: the last 15-minute close lies beyond the EMA 20 and NIFTY beyond yesterday's close, both on the other side"""
    H = P.hist(D, 15, 6); i = P.at(H, m); return s * (H.c[i] - H.ind("ema", 20)[i]) < 0 and s * (D.Cf[m] - D.PC) < 0


@strat("R2-019", "First 5-minute candle broken, then back over the Fibonacci middle and the 21 EMA", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", ext=1.618),
       notes="The high and low of NIFTY's first 5-minute candle are marked, whatever its colour. If the low breaks, the Fibonacci tool is drawn from the high down to the lowest point, which is "
             "moved along as the fall goes on. The first 5-minute candle that closes above the tool's 0.5 line and above the 21 EMA buys the ATM call; the mirror after a break of the high "
             "buys the put. The target is the tool's box on the far side of the range, the stop lies just beyond the turning point. A trade against a clearly bearish (or bullish) market is "
             "left out.",
       filled="The video names no option: the ATM option of this week is bought. The box's ratio is only on the screen: the usual 1.618 line, that is 0.618 of the measured range beyond its far "
              "end. No stop is given, only that stops do get hit: just beyond the lowest (highest) point of the move, 10 to 40 NIFTY points away. The trader says trades against a bearish or "
              "bullish market may be avoided, without a measure: here no call while NIFTY is under both its 15-minute EMA 20 and yesterday's close, no put while it is above both. If the other "
              "side of the first candle breaks later, the tool is drawn anew between the day's low and high. One signal for each turning point, two trades a day, 9:20 to 14:45 and out at 15:15 "
              "are ours. The 15-minute version for gold and crypto is not played.")
def _(D, Q):
    B = candle(D, "09:15", 5); out = []; used = set()
    if B is None: return out
    H = P.hist(D, 5); e = H.ind("ema", 21)
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); h, l = D.H[:m + 1], D.L[:m + 1]; top, bot = float(np.nanmax(h)), float(np.nanmin(l)); a, b = int(np.flatnonzero(h == top)[-1]), int(np.flatnonzero(l == bot)[-1])
        s = 1 if bot < B["l"] and b > a else -1 if top > B["h"] and a > b else 0                    # the side that broke last: low -> long, high -> short
        if not s or (s, b if s > 0 else a) in used or not (s * (H.c[i] - (top + bot) / 2) > 0 and s * (H.c[i] - e[i]) > 0): continue
        used.add((s, b if s > 0 else a))                                      # the first candle beyond both lines counts, once for each turning point
        if _against(D, s, m): continue
        z, w = (bot, top - bot) if s > 0 else (top, bot - top); tg = z + Q["ext"] * w
        if s * (tg - D.Cf[m]) >= 1: out.append(I(D, s, m, P.stop_by(D, s, m, z), tgt=tg, tag="back over the 0.5 line"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-022-2
@strat("R2-022-2", "9 and 21 EMA cross, bought early at the break of the turning point before it", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", near=12, rr_t=2.0),
       notes="5-minute NIFTY with the 9 and 21 EMA. When the 9 crosses above the 21, the turning high that lies just before the cross is marked, if there is one close by. The first candle that "
             "closes above that high while the averages stay crossed buys the ATM call, without waiting for a pullback after the cross. The mirror below the turning low buys the put. Stop at "
             "the swing point, the lowest low (highest high) since that turning point; target twice the risk.",
       filled="The video shows gold and names no option: here NIFTY on 5 minutes, the time frame of the example, with this week's ATM option. How close the turning point must be is not said: "
              "at most 12 candles (one hour) before the cross and not broken yet when the averages cross. Stop and target are not repeated for this early entry; the trader's first "
              "example, a break of just such a point, has a stop at 160 pips of gold and a 1:2 target: here the swing point, 10 to 40 NIFTY points away, and 1:2. Letting the trade run to 1:3 or 1:4 "
              "is an option and left out. Checks from the first lesson are played only as far as they are repeated here. Two trades a day, 9:20 to 14:45, out at 15:15 are ours.")
def _(D, Q):
    H = P.hist(D, 5); f, g = H.ind("ema", 9), H.ind("ema", 21); out = []; w = None
    for i in H.today("09:15", "14:45"):
        x = P.cross(f, g, i)
        if x:                                                                 # a new cross: the last turning point before it, if it is near and still stands
            L = P.last_swings(H, i, x, 1); w = None
            if L and i - L[0][0] <= Q["near"] and np.nanmax(x * (H.c[L[0][0]:i] - L[0][1])) <= 0: w = (x, L[0][1], L[0][0])
        if w is None or not w[0] * (H.c[i] - w[1]) > 0: continue
        s, m = w[0], int(H.m[i]); far = float(np.nanmin(H.l[w[2]:i + 1]) if s > 0 else np.nanmax(H.h[w[2]:i + 1])); w = None
        out.append(I(D, s, m, P.stop_by(D, s, m, far), rr=Q["rr_t"], tag="turning point broken"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-057
def _line_ahead(D, s, m, st, more=()):
    """the nearest support or resistance line on side s that is at least one risk away; twice the risk where there is none"""
    c = float(D.Cf[m]); r = abs(c - st); L = [x for x in P.sr(D, m) + list(more) if s * (x - c) >= r]
    return float((min(L) if s > 0 else max(L)) if L else c + s * 2 * r)


@strat("R2-057-1", "First 5-minute candle broken on a close, its lines traded again all day", "buy",
       P=dict(maxn=7, t0="09:20", t1="14:45", big=1.5, calm=6),
       notes="The high and low of NIFTY's first 5-minute candle are marked: a 5-minute candle that closes above the high buys the ATM call, one that closes below the low buys the put, and before the "
             "day's first break at least half of the closes must lie in that half of the candle. A break that comes right after a failed one is not chased; as long as no candle closes back inside, "
             "each later return to the broken line that holds is bought again. When the price goes under the low of a big red candle, a call is closed and the put is bought at once, without waiting "
             "for a close. The profit is booked at the next support or resistance line.",
       filled="The video names no option: the ATM option of this week is bought. The stop changes from example to example (the candle's low, the last two or three candles, the resistance line, the "
              "open of the running candle): here always just beyond the signal candle, 10 to 40 NIFTY points. The next line: the first one at least as far away as the stop among yesterday's high, low "
              "and close, today's open and first 15 minutes, recent turning points, round hundreds and the first candle's own lines. A failed break: a candle that goes beyond the line and closes back inside; for half an hour after it "
              "no new close beyond that line is bought. Big red candle: a body of 60% of its range and 1.5 times the average range; its low counts until the price goes above its high. The trader shows "
              "this only for selling, so it has no mirror. They count up to seven entries a day: seven at most. Leaving early with a small loss or at cost has no rule and is left out; the sideways "
              "zone is kept for another video. Hours: 9:20 to 14:45, out at 15:15.")
def _(D, Q):
    B = candle(D, "09:15", 5); out = []; gone = np.zeros(375, bool); end = T("14:45")
    if B is None: return out
    H = P.hist(D, 5); day = H.today("09:20", "14:45"); hi, lo, o = B["h"], B["l"], H.off; first = True
    def add(s, m, far, tag):
        st = P.stop_by(D, s, m, far); out.append(I(D, s, m, st, tgt=_line_ahead(D, s, m, st, (hi, lo)), tag=tag, **({"sig": gone} if s > 0 else {})))
    big = [j for j in H.today("09:20") if P.strong(H, j, .6, Q["big"]) < 0]
    for n, j in enumerate(big):                                               # under the low of a big red candle, until its high is passed or a new one comes
        for q in range(int(H.m[j]) + 1, (int(H.m[big[n + 1]]) if n + 1 < len(big) else 374) + 1):
            if D.H[q] > H.h[j]: break
            if D.L[q] < H.l[j]:
                gone[q] = True
                if q <= end: add(-1, q, H.h[j], "under a big red candle")
                break
    for i in day:
        for s, lv, x in ((1, hi, H.h), (-1, lo, H.l)):
            if not (s * (H.c[i] - lv) > 0 and s * (H.c[i - 1] - lv) <= 0): continue
            j = max(i - Q["calm"], o + 1); failed = np.any((s * (x[j:i] - lv) > 0) & (s * (H.c[j:i] - lv) <= 0))      # it was beyond the line just now and closed back inside
            half = np.mean(s * (H.c[o + 1:i + 1] - (hi + lo) / 2) > 0) >= .5; ok = not failed and (half or not first); first = False      # half: time spent on that side
            if not ok: continue
            add(s, int(H.m[i]), H.l[i] if s > 0 else H.h[i], "closed beyond the first candle"); away = False
            for q in range(i + 1, day[-1] + 1):                               # later returns to the line, once the price had left it
                if not s * (H.c[q] - lv) > 0: break                           # closed back inside: this break is over
                near = H.l[q] if s > 0 else H.h[q]
                if s * (near - lv) > .0005 * lv: away = True
                elif away and P.color(H, q) == s: away = False; add(s, int(H.m[q]), min(lv, near) if s > 0 else max(lv, near), "broken line held")
    return sorted(out, key=lambda x: x["m"])


@strat("R2-057-2", "Buy at the first candle's low, sell at its high while the price stays inside", "buy",
       P=dict(maxn=7, t0="09:20", t1="14:45"),
       notes="The second rule of the first-candle method, for the time after a failed break. Once NIFTY has been outside its first 5-minute candle and is back between that candle's high and low, the "
             "low is support and the high is resistance: a 5-minute candle that reaches the low and closes back above it, green or with a long lower wick, buys the ATM call; one that reaches the "
             "high and closes back below it buys the ATM put. If the price is turned back at the other line, the trade is closed and the opposite one opened; if it goes through, it is held to the "
             "next support or resistance line beyond.",
       filled="The video names no option: the ATM option of this week is bought. No stop is stated: just beyond the line and the candle, 10 to 40 NIFTY points. Nor is a target: the trader holds the move "
              "and books where the price reacts at a drawn line. The lines beyond the first candle are yesterday's high, low and close, today's first 15 minutes, recent turning points and round hundreds. How near counts "
              "is not said: the candle must reach the line and one of the three candles before it must have closed between the lines, so a break that fails within three candles counts too. The trader "
              "takes as many trades as come and counts seven on one day: seven at most. Hours: 9:20 to 14:45, out at 15:15.")
def _(D, Q):
    B = candle(D, "09:15", 5); out = []; ex = {1: np.zeros(375, bool), -1: np.zeros(375, bool)}
    if B is None: return out
    H = P.hist(D, 5); hi, lo, o = B["h"], B["l"], H.off
    for i in H.today("09:20"):
        k = H.c[max(i - 3, o):i]
        if not (lo < H.c[i] < hi and np.any((k >= lo) & (k <= hi)) and (np.any(H.h[o + 1:i] > hi) or np.any(H.l[o + 1:i] < lo))): continue      # no failed break yet, or not between the lines
        for s, lv, other in ((1, lo, hi), (-1, hi, lo)):
            if not P.rejection(H, i, lv, s): continue
            m = int(H.m[i]); ex[-s][m] = True                                 # turned back at this line: a trade of the other side ends here
            if m > T("14:45"): continue
            c = float(D.Cf[m]); st = P.stop_by(D, s, m, min(lv, H.l[i]) if s > 0 else max(lv, H.h[i])); far = [x for x in P.sr(D, m) if s * (x - other) > .0006 * other]
            tg = float(min(far) if s > 0 else max(far)) if far else c + s * 2 * abs(c - st)
            out.append(I(D, s, m, st, tgt=tg, sig=ex[s], tag="at the first candle's " + ("low" if s > 0 else "high")))
    return out


# ------------------------------------------------------------------------------------------------------ R2-227
def _no_move(D, Q, pos, m):
    """out by hand when the move does not come: no new best NIFTY price for `idle` minutes"""
    a = pos.m0 + 1; x = D.H[a:m + 1] if pos.s > 0 else -D.L[a:m + 1]
    return "no movement" if m - a >= Q["idle"] and np.isfinite(x).any() and m - a - int(np.nanargmax(x)) >= Q["idle"] else None


@strat("R2-227", "Expiry-day scalp to the next strike on an app's signal, 20-point stop", "buy",
       P=dict(strike="sig", days="exp_only", maxn=3, t0="09:20", t1="14:45", sl=20.0, loss=7.7, idle=5, up=60.0, dn=40.0), manage=_no_move,
       notes="Only on NIFTY's expiry day. A signal upwards buys the call of the next strike ahead (the 23,400 call in the video); the target is one point before that strike, the stop 20 NIFTY "
             "points back. It is also closed when one lot loses about Rs 500 or when no movement comes, as the trader does by hand. At most three trades a day. The signal itself came from a broker's app that does "
             "not tell its rules, so an RSI signal stands in: this account tests the trader's strike and exits, not the app.",
       filled="Neither the app's rules nor which of its strategies was used is told. It lists an RSI strategy: here RSI 14 on 3-minute NIFTY candles, a call when it crosses above 60 and a put when it "
              "crosses below 40. Only a call is shown: the put is the mirror. The next strike: the first multiple of 50 at least 20 points ahead, so that the target is no nearer than the stop. "
              "Rs 500 on one lot of 65 is 7.7 points of premium. 'No movement for quite some time' is read as five minutes without a new best NIFTY price: the live trade, from entry to exit, "
              "takes about five minutes of the video. The hours (9:20 to 14:45, out at 15:15) are ours; they keep clear of the closing auction the trader warns about. One lot, as in the video; the five or six "
              "lots advised later are not used.")
def _(D, Q):
    if not D.is_exp: return []
    H = P.hist(D, 3); r = H.ind("rsi", 14); out = []
    for i in H.today("09:20", "14:45"):
        s = 1 if r[i - 1] <= Q["up"] < r[i] else -1 if r[i - 1] >= Q["dn"] > r[i] else 0
        if not s: continue
        m = int(H.m[i]); c = float(D.Cf[m]); K = int(np.ceil((c + Q["sl"] + 1) / 50) if s > 0 else np.floor((c - Q["sl"] - 1) / 50)) * 50
        if D.quoted(s, K, m): out.append(I(D, s, m, c - s * Q["sl"], tgt=float(K - s), K=K, e=0, pstop_pts=Q["loss"], tag="RSI through " + ("60" if s > 0 else "40")))
    return out
