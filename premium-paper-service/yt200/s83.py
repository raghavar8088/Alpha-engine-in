"""Coder 83: R2-287 (the first zone behind an inducement zone), R2-289 (5 EMA across VWAP with the put-call data), R2-290-1 and -2 (a breakout judged by two candle opens),
R2-291 (break of yesterday's close), R2-292 (W pattern after a stop hunt)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, legs_intent, sig_from, vwap_arr


def _order(out): return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-287
def _moves(H, s, k=2):
    """every break of structure on side s: (index of the candle that broke it, low and high of the zone it left: the last opposite candle before the move, the price the move began at)"""
    key = ("s83moves", s, k)
    if key not in H._c:
        out = []
        for q in range(3, len(H.c)):
            if not np.isfinite(H.c[q]) or P.bos(H, q, s, k) is None: continue
            j = next((x for x in range(q - 1, max(q - 12, 0), -1) if P.color(H, x) == -s), None)
            if j is None: continue
            w = slice(P.last_swings(H, q - 1, s, 1, k)[0][0], q + 1)          # from the swing point that was broken: the move began at the turn after it
            out.append((q, float(H.l[j]), float(H.h[j]), float(np.nanmin(H.l[w]) if s > 0 else np.nanmax(H.h[w]))))
        H._c[key] = out
    return H._c[key]


@strat("R2-287", "First demand or supply zone behind the inducement zone, told apart by Fibonacci", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", deep=.832),
       notes="15-minute NIFTY. Two breaks of structure upwards leave two demand zones, and a Fibonacci tool is laid from the low where the move began to the highest price since. The upper zone, "
             "above or between the 50%, 61.8% and 83.2% lines, is the trap for early buyers: nothing is bought there. When the price has fallen through it and touches the first zone, below those "
             "lines, the at-the-money call is bought at once, with the stop just under that zone and the swing high as the target. Two breaks downwards are the mirror: the first supply zone buys the "
             "put. The target is often too far for one day, so many trades end at 3:15 pm.",
       filled="The video names no option: the ATM option of this week is bought. Its examples are 15-minute charts of the euro-dollar: the same rule runs on 15-minute NIFTY. How a zone is drawn is "
              "not told: here it is the last candle against the move before a candle closes beyond the last swing point; it may be up to ten sessions old and counts only the first time the price is "
              "back. A zone lies above or below the lowest line (83.2%, as spoken) by its middle. No confirming candle is asked for, so the touch is the entry; one before 9:20 counts only if the "
              "price is in the zone again, or still, from 9:20 on. The setup comes on about one day in four. Signals 9:20 to 14:45, out at 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 15, 10); a = H.off; out = []; end = T("14:45") + 1
    for s in (1, -1):
        mv = _moves(H, s); lows, highs = (H.l, H.h) if s > 0 else (-H.h, -H.l); dl, dh = (D.L, D.H) if s > 0 else (-D.H, -D.L)
        for n, (q, lo, hi, start) in enumerate(mv):
            near, far = (hi, lo) if s > 0 else (lo, hi); k0 = 0 if q < a else int(H.m[q]) + 1; m0 = max(k0, T("09:20"))
            if (lows[q + 1:a] <= s * near).any(): continue                    # the price has been back at this zone on an earlier day
            with np.errstate(invalid="ignore"): f = np.flatnonzero(dl[m0:end] <= s * near); lost = (dl[k0:m0] <= s * far).any()
            if lost or not len(f): continue
            m = m0 + int(f[0]); c = float(D.Cf[m])                            # the first minute back at the zone
            top = s * max(float(np.nanmax(highs[q:max(a, q + 1)])), float(np.nanmax(dh[k0:m + 1]))); line = P.fib(start, top, Q["deep"])
            if not s * (line - (lo + hi) / 2) > 0 or not s * (c - far) > 0: continue           # the zone is not at a discount, or it is lost already
            trap = [z for z in mv[n + 1:] if (z[0] < a or H.m[z[0]] < m) and s * ((z[1] + z[2]) / 2 - line) >= 0 and s * ((z[1] if s > 0 else z[2]) - near) >= 0]
            if trap: out.append(I(D, s, m, P.stop_by(D, s, m, far, most=300), tgt=top, tag="first demand zone, trap above it cleared" if s > 0 else "first supply zone, trap below it cleared"))
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-289
def _data(D, m):
    """the day's put-call data at the last finished 5-minute mark: +1 more puts than calls written since the open (ratio above 1), -1 fewer, 0 unknown or level"""
    q = (m + 1) // 5 * 5 - 1; k = ("s83pcr", q)
    if k not in D._oc:
        c, p = P.oi_flow(D, q, None, 10) if q >= 4 else (0.0, 0.0); D._oc[k] = 1 if p > c else -1 if p < c else 0
    return D._oc[k]


def _steps(D, Q, pos, m):
    """first entry: one lot out at 1:3 and one at 1:5 of the NIFTY risk (levels in the tag); re-entry: the stop goes to cost after 1:1 on the premium; both: the last lot goes when the data turn"""
    s = pos.s; up = [x["open"] for x in pos.legs]; out = []
    if "targets" in pos.tag:
        far = D.H[m] if s > 0 else D.L[m]; lv = [float(z) for z in pos.tag.split("targets ")[1].split(" / ")]
        out = [("close", k, f"1:{Q['steps'][k]} booked") for k in (0, 1) if up[k] and s * (far - lv[k]) >= 0]
    else:
        px, cost = pos.price(2, m), pos.legs[2]["in"]
        if px >= cost + Q["fixed"]: pos.x["cost"] = True
        elif pos.x.get("cost") and px <= cost: return "back at the entry price"
    return "put-call data turned" if up == [False, False, True] and m % 15 == 14 and _data(D, m) == -s else out


@strat("R2-289", "5 EMA crossing the VWAP on 5 minutes, put-call data as a second check, booked in steps", "buy",
       P=dict(maxn=6, t0="09:20", t1="14:45", steps=(3, 5), fixed=40.0), manage=_steps,
       notes="5-minute NIFTY with the 5 EMA and the VWAP; the opening candle is ignored. When the EMA crosses above the VWAP, the at-the-money call is bought as soon as NIFTY trades above the "
             "crossing candle's high, with the stop at that candle's low; a cross downwards is the mirror and buys the put. The put-call data must agree: more puts than calls written since the open "
             "for a call, fewer for a put. A swing high less than 1 x the risk above must break first; with a swing low that close below, the put is left out. The stop goes to cost at 1:1, one lot "
             "is sold at 1:3, one at 1:5, and the last is held until the put-call data turn or 3:15 pm. When the price comes back to the VWAP and turns there, it is entered again with a stop of 40 "
             "premium points. Three losing trades end the day.",
       filled="The data come from the channel's paid NSE Trend tool, whose formula is not told: here puts and calls written since the open are counted at ten strikes on each side of the money and "
              "read every 5 minutes (every 15 for the last lot). Days on which the data keep flipping are not left out as such; each entry needs the last reading on its side. The fixed stop for a "
              "return to the VWAP is garbled in the captions ('32', '3250'): most likely 30 to 50 points, 40 is used, with the steps at 120 and 200. The pattern wanted there is not named: a candle "
              "that touches the VWAP and closes back in the trade's direction. 'ATM or ITM' is played as ATM. 50, 30 and 20 percent need ten lots: three lots are bought and sold one by one, at the "
              "nearer end of '1:3 to 1:4' and '1:5 or 1:6'. NIFTY has no volume, so the VWAP is the day's average price, every minute counting the same. The stop at the crossing candle is at least 10 "
              "points away. Holding the rest for days is left out. Signals 9:20 to 14:45, out at 15:15 and six trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5, 3); a = H.off; e = H.ind("ema", 5); V = np.full(len(H.c), np.nan); V[a:] = vwap_arr(D)[H.m[a:]]; out = []; side = 0; wait = None
    def buy(s, m, **kw):
        K = D.atm(m)
        if _data(D, m) == s and D.opt(s, K, 0) is not None: out.append(legs_intent(m, [(s, K, 1)] * 3, dir=s, max_losses=3, **kw))
    for q in range(5, T("14:45") + 1):
        i = a + q // 5; new = None
        if q % 5 == 4 and np.isfinite(H.c[i]):                                                                    # a candle has ended (the first one, 9:15 to 9:19, is ignored)
            s = P.cross(e, V, i); near = H.l if side > 0 else H.h
            if s:
                side, wait = s, None; trig, st = (float(H.h[i]), float(H.l[i])) if s > 0 else (float(H.l[i]), float(H.h[i])); R = max(s * (trig - st), 10.0); st = trig - s * R
                close = [p for _, p in P.last_swings(H, i, s, 6, 3) if 0 < s * (p - trig) <= R]                       # a last swing point just ahead
                if s > 0 or not close: new = (max([trig] + close) if s > 0 else trig, st)                             # a call waits until it has broken, a put is left out
            elif side and s == 0 and side * (e[i] - V[i]) > 0 and side * (near[i - 1] - V[i - 1]) > 0 and P.rejection(H, i, V[i], side):
                buy(side, q, ref=float(D.Cf[q]), lstop_pts=[Q["fixed"]] * 3, ltgt_pts=[Q["steps"][0] * Q["fixed"], Q["steps"][1] * Q["fixed"], None],
                    tag="back at the VWAP and turned " + ("up" if side > 0 else "down"))
        if wait and side * ((D.H if side > 0 else D.L)[q] - wait[0]) > 0:
            trig, st = wait; wait = None; R = abs(trig - st); lv = [trig + side * k * R for k in Q["steps"]]
            buy(side, q, ref=trig, istop=st, ibe=1.0, tag=f"5 EMA crossed {'above' if side > 0 else 'below'} the VWAP, targets {lv[0]:.1f} / {lv[1]:.1f}")
        wait = new or wait
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-290-1, R2-290-2
def _levels(D, m):
    """P.sr at minute m, worked out again only when a 15-minute candle has ended or the round hundreds around the price have moved on"""
    k = ("s83sr", P.at(P.hist(D, 15, 4), m), round(D.Cf[m] / 100))
    if k not in D._oc: D._oc[k] = P.sr(D, m)
    return D._oc[k]


def _breaks(D):
    """5-minute candles that close through a support or resistance and beyond the open of the opposite candle that stood there: (side, index of the breaking candle, its own open, the beaten
    candle's open, the beaten candle's index), in time order"""
    if "s83brk" not in D._oc:
        H = P.hist(D, 5, 5); out = []; o, h, l, c = H.o, H.h, H.l, H.c
        for i in H.today("09:20", "14:45"):
            s = P.color(H, i); best = None
            opp = [q for q in range(i - 1, max(i - 25, 0), -1) if P.color(H, q) == -s] if s and s * (c[i] - c[i - 1]) > 0 else []   # the last two hours' opposite candles
            if not any(s * (c[i] - o[q]) > 0 and s * (o[q] - o[i]) > 0 for q in opp): continue
            for lv in _levels(D, int(H.m[i]))[::s]:                                                         # from the near side to the far side
                if not (s * (c[i] - lv) > 0 and s * (c[i - 1] - lv) <= 0): continue
                r = next((q for q in opp if s * ((h if s > 0 else l)[q] - lv) >= 0 and s * (c[q] - lv) < 0), None)   # the last one turned back at this level
                if r is not None and s * (c[i] - o[r]) > 0 and s * (o[r] - o[i]) > 0: best = (s, i, float(o[i]), float(o[r]), r)
            if best: out.append(best)
        D._oc["s83brk"] = out
    return D._oc["s83brk"]


@strat("R2-290-1", "Breakout retest at the open of the beaten candle or of the breakout candle", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, last=24),
       notes="5-minute NIFTY. A green candle breaks a resistance and closes above the open of the red candle that stood there. Two prices are marked: the red candle's open (seller open) and the open "
             "of the green candle that broke out (buyer open). When the price comes back to either line and a candle turns up there, the at-the-money call is bought. A close below the buyer open "
             "means the break was a fake: the idea is dropped, and an open trade is closed. A broken support is the mirror and buys the put. The stop lies just beyond the breakout candle's open and "
             "the signal candle, 10 to 40 NIFTY points away; the target is 2 x the risk.",
       filled="The video names no market, chart time or option: 5-minute NIFTY is used and the ATM option of this week is bought. Levels are drawn by hand there; here they are yesterday's high, low "
              "and close, today's open and first 15 minutes, the turning points of the last four days and the round hundreds. The beaten candle is the last one of the opposite colour, within two "
              "hours, that reached the level and closed back. What a turn is, is not said: a candle that touches the line and closes back over it in its own colour or with a long wick. The stop is "
              "only pointed at on the board and no target is given. The first return within two hours counts. Trend lines, chart patterns and the opening candle, where the same reading may be used, "
              "are left out: the lesson is mainly about support and resistance. Signals 9:20 to 14:45, out at 15:15 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5, 5); out = []; got = set(); n = len(H.c)
    for s, i, bo, so, r in _breaks(D):
        for q in range(i + 1, min(i + 1 + Q["last"], n)):
            if not np.isfinite(H.c[q]) or s * (H.c[q] - bo) < 0: break                                          # a close beyond the breakout candle's open: the break was a fake
            first = P.rejection(H, q, so, s)
            if not first and not P.rejection(H, q, bo, s): continue
            m = int(H.m[q]); far = min(bo, float(H.l[q])) if s > 0 else max(bo, float(H.h[q]))
            if (m, s) not in got:
                with np.errstate(invalid="ignore"): sig = sig_from(D, 5, s * (H.c[H.off:] - bo) < 0)
                got.add((m, s)); out.append(I(D, s, m, P.stop_by(D, s, m, far), rr=Q["rr_t"], sig=sig, tag="turn at the beaten candle's open" if first else "turn at the breakout candle's open"))
            break
    return _order(out)


@strat("R2-290-2", "Fake breakout: close back through the breakout candle's open, trade the other way", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0, last=24),
       notes="5-minute NIFTY. A red candle breaks a support and closes below the open of the green candle that stood there. Its own open (seller open) is then the line that matters: when a candle "
             "closes back above it, the break was a fake and the at-the-money call is bought at once; a wick through the line does not count. The target is the place from where the fall had come, "
             "the stop lies just beyond the signal candle, 10 to 40 NIFTY points away. A broken resistance is the mirror: a close back below the open of the green candle that broke it buys the put.",
       filled="The video names no market, chart time or option: 5-minute NIFTY is used and the ATM option of this week is bought. Levels are drawn by hand there; here they are yesterday's high, low "
              "and close, today's open and first 15 minutes, the turning points of the last four days and the round hundreds. The beaten candle is the last one of the opposite colour, within two "
              "hours, that reached the level and closed back. The place the move came from is the last turning point before that candle which is at least 1 x the risk away; without one the target is "
              "2 x the risk. No stop is stated: beyond the candle that closed back. How long a fake still counts is not said: two hours. Signals 9:20 to 14:45, out at 15:15 and two trades a day are "
              "ours.")
def _(D, Q):
    H = P.hist(D, 5, 5); out = []; got = set(); n = len(H.c)
    for b, i, bo, so, r in _breaks(D):
        s = -b; q = next((q for q in range(i + 1, min(i + 1 + Q["last"], n)) if np.isfinite(H.c[q]) and s * (H.c[q] - bo) > 0), None)
        if q is None or (int(H.m[q]), s) in got: continue
        m = int(H.m[q]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, float(H.l[q] if s > 0 else H.h[q])); R = abs(c - st); got.add((m, s))
        came = next((p for a, p in P.last_swings(H, r, s, 4, 3) if s * (p - c) >= R), None)                        # where the move into the level had begun
        out.append(I(D, s, m, st, tgt=came, tag="fake break, back to where the move began") if came is not None else I(D, s, m, st, rr=Q["rr_t"], tag="fake break, twice the risk"))
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-291
@strat("R2-291", "Break of yesterday's close after an open inside yesterday's body", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="Played only when yesterday was a trending day and NIFTY opens today between yesterday's open and close. After a day up the at-the-money call is bought the moment NIFTY trades above "
             "yesterday's close; after a day down the at-the-money put is bought the moment it trades below that close. The stop lies just beyond the other end of the last five minutes, 10 to 40 "
             "NIFTY points away; the target is twice that distance. A second trade needs a close back over the line first. The setup comes on about one day in five.",
       filled="The video teaches shares (Axis Bank, Bajaj Finance, ONGC): here the rule runs on NIFTY's own chart. Its advice to choose a trending share is left to the look at yesterday: a trending "
              "day is one whose open-to-close body is at least half of its range. The video names no option: the ATM option of this week is bought. It gives no chart time, no stop and no target "
              "(viewers are told to keep a stop of their own): 1-minute prices, the stop beyond the last five minutes, target 2 x the risk. The entry is the touch of yesterday's close, as shown on "
              "the chart, not a candle's close beyond it. A break before 9:20 is bought at 9:20 if the price is then still beyond the line. Signals until 14:45, out at 15:15 and two trades a day are "
              "ours.")
def _(D, Q):
    s = P.day_kind(D); x = D.H if s > 0 else D.L; out = []; a = T("09:20")       # yesterday: a trending day up or down
    if not s or not s * (D.open - D.PO) > 0 or not s * (D.PC - D.open) > 0: return []
    for m in range(a, T("14:45") + 1):
        if s * (x[m] - D.PC) > 0 and (m == a or s * (D.Cf[m - 1] - D.PC) <= 0):
            w = slice(m - 4, m + 1); far = float(np.nanmin(D.L[w]) if s > 0 else np.nanmax(D.H[w]))              # the five minutes in which it broke
            out.append(I(D, s, m, P.stop_by(D, s, m, far), rr=Q["rr_t"], tag="yesterday's close broken upwards" if s > 0 else "yesterday's close broken downwards"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-292
@strat("R2-292", "W pattern neckline break after a stop hunt, one-candle stop, trailed", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="15:09", rr_t=2.0, look=60, near=.0005),
       notes="1-minute NIFTY. The price falls to a support and an engulfing candle turns it up; that first low is not bought. The real W forms lower: a second low runs under the first one and takes "
             "the early buyers' stops. When a strong candle then closes above the neckline, the high between the two lows, the at-the-money call is bought at once. The stop is the other end of that "
             "single candle, 10 to 40 NIFTY points away, the target the place where the fall began; once NIFTY is up by the risk, the stop follows at half that distance. An M at a resistance is the "
             "mirror and buys the put. On expiry day from 3 pm on next week's option is bought.",
       filled="The support comes from the trader's own TCI Institutional Level indicator: here it is yesterday's high, low and close, today's open and first 15 minutes, the turning points of the last "
              "four days and the round hundreds, with the first low within 0.05% of one. The chart time of this trade is not stated: 1 minute. The pattern may take an hour, and the second low may go "
              "under the first by no more than the height of the bounce between them. Where the fall began is the last turning point before the first low that is at least 1 x the risk away; without "
              "one the target is 2 x the risk. How close the stop is pulled up is only shown (first about half of the profit was locked). The option's own chart, which made the trader act at once, is "
              "no condition here. The strike is not spoken: ATM. The put side is not shown. One lot is bought instead of 100. The trade shown was taken at 3:09 pm, while the trader is usually done by "
              "10:00: signals run from 9:20 to 15:09, out at 15:15, three trades a day at most.")
def _(D, Q):
    H = P.hist(D, 1, 1); h, l, c = H.h, H.l, H.c; out = []; k = 3; a0 = H.off
    for i in H.today("09:20", "15:09"):
        s = P.strong(H, i)
        if not s: continue                                                                                   # s -1: an M at a resistance, the same upside down
        N = P.last_swings(H, i - 1, s, 1, k, True)
        if not N or N[0][0] < i - Q["look"]: continue
        a, neck = N[0]
        if not (s * (c[i] - neck) > 0) or (s * (c[a:i] - neck) > 0).any(): continue                          # the first close through the neckline
        F = [x for x in P.last_swings(H, i - 1, -s, 15, k, True) if x[0] < a]
        if not F or F[0][0] < i - Q["look"]: continue
        f, first = F[0]; second = float(np.nanmin(l[a:i + 1]) if s > 0 else np.nanmax(h[a:i + 1]))             # the first low, and the lowest price after the neckline's high
        if not 0 < s * (first - second) <= s * (neck - first): continue                                       # the second low has taken the stops under the first, without running away
        mf = int(H.m[f])
        if not any(abs(first - lv) <= Q["near"] * first for lv in P.sr(D, mf)): continue                      # the first low stood at a support ...
        if not any(P.engulf(H, q) == s for q in range(max(f - 1, a0 + 1), min(f + 4, a + 1))): continue       # ... and an engulfing candle turned there
        m = int(H.m[i]); st = P.stop_by(D, s, m, float(l[i] if s > 0 else h[i])); R = abs(float(D.Cf[m]) - st)
        came = next((p for x, p in P.last_swings(H, f, s, 6, k, True) if s * (p - c[i]) >= R), None)          # where the fall had begun
        kw = dict(K=D.atm(m), e=int(D.is_exp and m >= T("15:00")), itrail=(R, R / 2), tag="W broken upwards after the stop hunt" if s > 0 else "M broken downwards after the stop hunt")
        out.append(I(D, s, m, st, tgt=came, **kw) if came is not None else I(D, s, m, st, rr=Q["rr_t"], **kw))
    return out
