"""Coder 25: R2-113 R2-123 R2-129 R2-151 R2-207 R2-253-2 R2-270 (videos that leave the level or the moment to the trader's eye; all option buying)."""
import math

import numpy as np
from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, opt_intent, by_delta, vwap_arr, NAN


# ------------------------------------------------------------------------------------------------------ R2-113
def _fib_lines(D, s, spans=(15, 30, 60)):
    """the .382, .5 and .618 lines of the last daily moves against which the price now climbs back (s -1: of falls, s 1: of rises)"""
    dd = D.daily_series(max(spans)); out = []
    for n in spans:
        w = dd[-n:]; hi, lo = w[:, 1], w[:, 2]
        if len(w) < 5 or not np.isfinite(w).all(): continue
        if s < 0: j = int(np.argmax(hi)); i = j + int(np.argmin(lo[j:])); a, b = hi[j], lo[i]
        else: j = int(np.argmin(lo)); i = j + int(np.argmax(hi[j:])); a, b = lo[j], hi[i]
        if i - j >= 3 and abs(a - b) >= .02 * b: out += [float(P.fib(a, b, x)) for x in (.382, .5, .618)]
    return out


def _pushes(D, m, s):
    """how many pushes the 15-minute move in direction s has made by minute m: turning points each beyond the one before, and the run going on now"""
    H = P.hist(D, 15, 8); i = P.at(H, m); L = P.last_swings(H, i, s, 5)
    if not L: return 0
    n = 1
    while n < len(L) and s * (L[n - 1][1] - L[n][1]) > 0: n += 1
    x = (H.h if s > 0 else H.l)[L[0][0] + 1:i + 1]; now = P.so_far(D, m)[0 if s > 0 else 1]; far = max([s * now] + [float(np.nanmax(s * x))] * bool(np.isfinite(x).any()))
    return n + (far > s * L[0][1])


@strat("R2-113", "VWAP lost at a daily Fibonacci line after a mature 15-minute move", "buy",
       P=dict(maxn=2, t0="09:19", t1="14:45", near=.003, pushes=3, rr_t=2.0),
       notes="A Fibonacci is drawn over the last big daily fall. NIFTY has climbed back to one of its lines, the 15-minute move up is mature (three pushes or more, each "
             "higher than the one before), and today it opened or traded at the line. Late breakout buyers are expected to be trapped there: when a 5-minute "
             "candle then closes down through the day's VWAP, the ATM put is bought. The mirror buys the call: a daily rise pulled back to its line, three "
             "pushes down, and a candle that closes up through VWAP. Without a line close by or without a mature move there is no trade that day.",
       filled="Only the put is shown; the call is the mirror. The trader found the 0.382 line near the price that day; here the 0.382, 0.5 and 0.618 lines of the largest "
              "moves of the last 15, 30 and 60 sessions count, 'at the line' is within 0.3%. A push is a confirmed 15-minute turning point beyond the last one, "
              "or the run now going on. The 5-minute consolidation is drawn by eye and is not a separate condition, as the trader also takes an open "
              "anywhere there. NIFTY has no volume: VWAP is its average price of the day. Stop (beyond the signal candle, 10 to 40 NIFTY points), target "
              "(2 x the risk), ATM strike, hours 9:19 to 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); vw = vwap_arr(D); lines = {s: _fib_lines(D, s) for s in (1, -1)}; out = []
    for i in H.today("09:19", "14:45"):
        m = int(H.m[i]); s = P.color(H, i)
        if not s or not s * (H.c[i] - vw[m]) > 0: continue
        if s * ((H.c[i - 1] - vw[int(H.m[i - 1])]) if i > H.off else (H.o[i] - vw[m])) > 0: continue                     # it was already through
        hi, lo = P.so_far(D, m); far = hi if s < 0 else lo
        if not any(abs(far - x) <= Q["near"] * x for x in lines[s]) or _pushes(D, m, -s) < Q["pushes"]: continue
        out.append(I(D, s, m, P.stop_by(D, s, m, H.h[i] if s < 0 else H.l[i]), rr=Q["rr_t"], tag="VWAP break at the Fibonacci line"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-123
@strat("R2-123", "Morning call or put whose premium jumps, kept overnight, sold after the open", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="15:15", mark="09:20", jump=.5, sl=.5, x_next="09:25"),
       notes="At 9:20 one call and one put are picked, the ATM strikes of this week (on expiry days of next week). The one whose premium jumps to 50% above its 9:20 price "
             "is bought, whatever the hour, and is kept through the night. Stop 50% below the purchase price, no target; it is sold at 9:25 the next morning. "
             "Only one position at a time: the other side is bought only if the first is already out. A gap against the trade can cost more than the stop.",
       filled="The trader shows results only; the size of the jump, the strike, the stop and the times are not told. They credit the idea to another trader, whose "
              "known version marks at 9:20, buys at +50%, puts the stop 50% below and sells at 9:25: those numbers stand in. ATM is ours; the one trade shown "
              "(about Rs 159 in February 2026, about Rs 1,000 the next morning) fits an option near the money and 9:25, but it was bought earlier in its move "
              "than this rule would have done. The filters for 'days that go badly' are secret and left out.")
def _(D, Q):
    a = T(Q["mark"]) - 1; e = 1 if D.is_exp else 0; K = D.atm(a); out = []
    for s in (1, -1):
        o = D.opt(s, K, e)
        if o is None or not np.isfinite(o["cf"][a]): continue
        with np.errstate(invalid="ignore"): f = np.flatnonzero(o["c"][a + 1:T("15:15") + 1] >= (1 + Q["jump"]) * o["cf"][a])
        if len(f): out.append(opt_intent(s, a + 1 + int(f[0]), K, e, pstop_x=Q["sl"], carry=1, x_next=Q["x_next"], tag="premium up 50% since 9:20"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-129
@strat("R2-129", "One-minute option scalp with the market, risk 1 to make 2, 30 minutes at most", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="11:00", look=10, back=5, big=1.5, least=3.0, rr_t=2.0, keep=30),
       notes="NIFTY's 5-minute chart and the open interest give the direction: in a falling market with more calls than puts written since the open, puts are watched; the "
             "mirror watches calls. On the 1-minute chart of the option one strike in the money, a green candle that closes above the highs of the ten "
             "minutes before it is bought, but never off a very big candle. Stop at the option's low of the last five minutes, target twice that risk, out "
             "after 30 minutes at the latest. No new trade after 11:00, two trades a day at most; on expiry days next week's option is used.",
       filled="The entry is never spoken. The candle rule was read off the trade shown (24,900 put of next week, 2 March 2026, after 11:00 as an exception: bought near 259, "
              "target 267); it finds that trade in the same minute with the same target. Order flow is not recorded: the change in open calls and puts near the money "
              "stands in for it. Falling market: NIFTY (for its future) under a falling 20 EMA. A very big candle is over 1.5 times the average of the 14 before it. The risk "
              "is at least 3 points. The call side is the mirror. The entry in two halves is one here. The money at risk (1 to 2%) only sets the quantity.")
def _(D, Q):
    e = 1 if D.is_exp else 0; n = Q["look"]; out = []; prev = -9
    for m in range(n, min(T("11:00"), D.upto) + 1):
        s = P.trend(D, m, 5, 20)
        if not s: continue
        K = D.atm(m) - 50 * s; X = P.opt_chart(D, s, K, e, 1)
        if X is None: continue
        i = X.off + m
        if not np.isfinite(X.c[i]) or not X.c[i] > X.o[i] or not np.isfinite(X.h[i - n:i]).any() or not X.c[i] > np.nanmax(X.h[i - n:i]): continue
        if not P.rng(X, i) <= Q["big"] * X.atr(i - 1): continue
        dc, dp = P.oi_flow(D, m, e=e)
        if not s * (dp - dc) > 0: continue
        r = max(float(X.c[i] - np.nanmin(X.l[i - Q["back"] + 1:i + 1])), Q["least"])
        if m > prev + 1: out.append(opt_intent(s, m, K, e, pstop_pts=r, ptgt_pts=Q["rr_t"] * r, hold_min=Q["keep"], tag="sellers in charge: put" if s < 0 else "buyers in charge: call"))
        prev = m
    return out


# ------------------------------------------------------------------------------------------------------ R2-151
def _stall(D, Q, pos, m):
    """out when the option has made no new high for a while (the trader leaves by hand when it 'does not go higher')"""
    p, x = pos.price(0, m), pos.x
    if "t" not in x or (p == p and p > x["b"]): x["b"], x["t"] = (p if p == p else 0.0), m
    return "it does not go higher" if m - x["t"] >= Q["stall"] else None


@strat("R2-151", "Three rejections at a NIFTY level, a Rs 58 option on its green 2-minute candle", "buy",
       P=dict(strike="sig", maxn=3, t0="09:24", t1="14:45", prem=58, look=6, times=3, tol=.0002, sl=4.5, tp=10.3, trail_from=3.0, trail_by=6.0, stall=10, sup=3.0), manage=_stall,
       notes="2-minute charts: at least three of NIFTY's last six candles reach a resistance and none closes above it. The put costing about Rs 58 is then bought when it has held a "
             "support of its own chart and closes a green candle. Stop 4.5 points of premium, target 10.3; once it is 3 points up, the stop follows 6 points "
             "behind the best price. When it makes no new high for ten minutes it is sold. The mirror at a support buys the call; up to three scalps a day.",
       filled="How the level is found is not said: yesterday's high, low and close, recent 15-minute turning points, the first 15 minutes and round hundreds are used, touched "
              "within 0.02%. The put's support is its lowest price of the last 30 minutes. One of the trades shown was a call bought without a reason; the "
              "call is the mirror here. The stop of Rs 300 and target of Rs 682 were set on one Bank Nifty lot of 30, 10 and 22.7 points; at NIFTY's size (Bank "
              "Nifty about 2.2 times) that is 4.5 and 10.3. The two later trades had no stop order, only a hand on the exit: the same stop is used. The "
              "stop was moved up once in the video, here it goes on following. 'Sideways for long' is ten minutes. Hours 9:24 to 14:45 are ours.")
def _(D, Q):
    H = P.hist(D, 2, 2); a0 = H.off; HH, LL, C = (z[a0:].tolist() for z in (H.h, H.l, H.c)); n, k3 = Q["look"], Q["times"]; out = []; L = {}; seen = {1: (-9, None), -1: (-9, None)}
    for i in H.today("09:24", "14:45"):
        j = i - a0; m = int(H.m[i]); c = C[j - n + 1:j + 1] if j >= n - 1 else []
        if len(c) < n or any(x != x for x in c): continue
        key = (m + 1) // 15; t = Q["tol"] * c[-1]
        if key not in L: L[key] = P.sr(D, m)
        for s in (-1, 1):
            if s < 0: far, near = sorted(HH[j - n + 1:j + 1])[-k3] + t, max(c); lv = [x for x in L[key] if near < x <= far]                 # the third highest high reached it, no close beyond
            else: far, near = sorted(LL[j - n + 1:j + 1])[k3 - 1] - t, min(c); lv = [x for x in L[key] if far <= x < near]
            if not lv: continue
            K = seen[s][1] if seen[s][0] == j - 1 else D.by_premium(s, m, Q["prem"]); seen[s] = (j, K)                                    # the option is picked when the rejections show, then watched
            X = P.opt_chart(D, s, K, 0, 2) if K is not None else None
            if X is None: continue
            q = X.off + j; a = max(q - 14, X.off)
            if q - a < 5 or not (X.c[q] > X.o[q] and X.c[q] > X.c[q - 1]) or not np.isfinite(X.l[a:q - 2]).any(): continue
            if not -1 <= np.nanmin(X.l[q - 2:q + 1]) - np.nanmin(X.l[a:q - 2]) <= Q["sup"]: continue                                      # not at its support, or through it
            out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], trail_pts=(Q["trail_from"], Q["trail_by"]), tag=f"rejected at {min(lv) if s < 0 else max(lv):.0f}")); break
    return out


# ------------------------------------------------------------------------------------------------------ R2-207
@strat("R2-207", "Expiry day: call or put by the side of the day's level at 9:21 and after 12:00", "buy",
       P=dict(days="exp_only", maxn=2, strong=.003, up=(.0086, .0146), down=(.0114, .0134)),
       notes="Expiry days only. The market is watched until 9:20; if NIFTY stands above the day's level at 9:21, the ATM call is bought, below it the ATM put. The trade is kept while "
             "NIFTY stays on that side of the level and is booked at 10:30. Premiums fade from 11 to 12, so the second trade comes after 12:00: a call while "
             "NIFTY is above the level, a put once the strong level 0.3% lower is broken, kept to 15:15. Half leaves at the first target (0.86% above or 1.14% "
             "below the level), half at the last one (1.46% and 1.34%).",
       filled="How the level is worked out is not told. On the day shown it was 24,985 with NIFTY's last close at 24,986, so yesterday's close is used. The strong level was "
              "24,910, 75 points lower: 0.3%. It is meant for small accounts, which should wait until 12:00; here it decides the second put. The targets, 25,200 to 25,350 "
              "and 24,700 to 24,650, are turned into percentages. For puts no stop is spoken: the level again, as for calls, at least 10 points away. "
              "ATM strike (the trader only warns against far options of Rs 4 to 6). The outlook from the put-call ratio, the dearer premium and India VIX "
              "is a forecast that the trader puts behind the level: not used.")
def _(D, Q):
    L = float(D.PC); out = []
    if not np.isfinite(L): return out
    def buy(m, s, lv, tag, **kw):
        c = float(D.Cf[m]); g = [L * (1 + s * x) for x in (Q["up"] if s > 0 else Q["down"])]; g = [x for x in g if s * (x - c) >= 10]
        if g: out.append(I(D, s, m, P.stop_by(D, s, m, lv, most=2000), tgt=g[0], tag=tag, **({"itgt2": g[1]} if len(g) > 1 else {}), **kw))
    a = T("09:21") - 1; c = D.Cf[a]
    if np.isfinite(c) and c != L: buy(a, 1 if c > L else -1, L, "side of the level at 9:21", tx="10:30")
    down = L * (1 - Q["strong"])
    for m in range(T("12:00"), T("14:45") + 1):
        if D.C[m] > L: buy(m, 1, L, "after 12:00, above the level"); break
        if D.C[m] < down: buy(m, -1, down, "after 12:00, strong level broken"); break
    return out


# ------------------------------------------------------------------------------------------------------ R2-253-2
@strat("R2-253-2", "Option above the middle of yesterday's call and put, square-number targets", "buy",
       P=dict(strike="sig", maxn=2, t0="09:30", t1="14:45", half="12:30", least=5.0, most=20.0),
       notes="Two option charts are watched: the first call strike above and the first put strike below yesterday's NIFTY close. The line is the average of their closing prices of "
             "yesterday. When a 5-minute candle of one of them closes above that line and above its own close of yesterday, while the other option is "
             "under the line, it is bought; from 12:30 on the other option no longer matters. Targets are square numbers of the premium: the entry is rounded to the "
             "nearest square, half is sold at the second square above it and half at the third (from about 25: 49 and 64). Nothing in the first 15 minutes.",
       filled="How the trader's 'sniper' line is made is not told. On the day shown the call had to pass 52 while the 23,400 put was under its line; the average of the closes of "
              "the day before of that put (47.0) and of the 23,450 call (56.2) is 51.6, so this average is the line here. 'Individual close' is read as the option's own close of "
              "yesterday; the four charts of the video are cut to the two that decide. The put side is unclear: it is the mirror. 'At least two squares' is said of the targets. "
              "No stop is given: just under the line or the signal candle, 5 to 20 points of premium. The 5-minute chart, 12:30 as the start of the second half, the "
              "end at 14:45 and two trades a day are ours.")
def _(D, Q):
    if not np.isfinite(D.PC): return []
    a = int(math.floor(D.PC / 50)) * 50; K = {1: a + 50, -1: a}; y, X = {}, {}
    for s in (1, -1):
        p = D.opt_prev(s, K[s], 0); y[s] = float(p["cf"][374]) if p is not None else NAN; X[s] = P.opt_chart(D, s, K[s], 0, 5)
        if X[s] is None or not np.isfinite(y[s]): return []
    line = (y[1] + y[-1]) / 2; was = {1: False, -1: False}; t0, t1, half = T("09:30"), T("14:45"), T(Q["half"]); out = []
    for j in range(X[1].n):
        for s in (1, -1):
            A, B = X[s], X[-s]; i, q = A.off + j, B.off + j; m = int(A.m[i]); c = float(A.c[i])
            if m < t0 or m > t1 or not np.isfinite(c): continue
            lv = max(line, y[s]); on = c > lv and (m > half or B.c[q] < line)
            if on and not was[s]:
                st = min(max(min(lv, float(A.l[i])) - 1, c - Q["most"]), c - Q["least"]); k = int(round(math.sqrt(c)))
                out.append(opt_intent(s, m, K[s], 0, stop=max(st, .05), tgt=float((k + 2) ** 2), ptgt2=float((k + 3) ** 2), tag="call over the line" if s > 0 else "put over the line"))
            was[s] = on
    return out


# ------------------------------------------------------------------------------------------------------ R2-270
@strat("R2-270", "Strong break of a level in the last half hour, a 25-delta option kept overnight", "buy",
       P=dict(strike="sig", maxn=1, t0="15:00", t1="15:24", tx="15:29", delta=.25, x_next="09:30"),
       notes="In the last 30 minutes before the close, a strong 5-minute candle closes through a marked level, a sign that a gap may follow in the morning. On an upside break an "
             "out-of-the-money call with a delta of about 25 is bought, on a downside break such a put, never an ATM or in-the-money option. It is kept overnight and sold "
             "at 9:30 the next morning. There is no stop, as taught: the small premium is all that can be lost. One trade a day.",
       filled="What counts as the break is left to the viewer: yesterday's high, low and close, today's own high and low until 15:00, 15-minute turning points and round hundreds are the "
              "levels, and the candle needs a body of 60% of its range and at least the average size ('strong move', 'high conviction'). Delta 20 to 30 is taught, 25 "
              "is aimed at. The trader holds one to three days without naming an exit: 9:30 the next morning is ours. A doubled or tripled premium is spoken of "
              "as luck, not as a target. This week's option, on expiry days next week's. The three-candle and 9 EMA entry belongs to another video and is not used.")
def _(D, Q):
    H = P.hist(D, 5); e = 1 if D.is_exp else 0; hi, lo = P.so_far(D, T("15:00") - 1); out = []
    for i in H.today("15:00", "15:24"):
        s = P.strong(H, i)
        if not s: continue
        m = int(H.m[i]); L = [x for x in P.sr(D, m) + [hi, lo] if s * (H.c[i] - x) > 0 and s * (H.c[i - 1] - x) <= 0]
        if not L: continue
        K = by_delta(D, s, m, Q["delta"], e)
        if K is not None: out.append(opt_intent(s, m, K, e, carry=1, x_next=Q["x_next"], tag=f"late break of {max(L) if s > 0 else min(L):.0f}")); break
    return out
