"""Coder 23: R1-199-1 R1-199-2 R1-239 R2-012-1 R2-012-2 R2-028 R2-035-1 (trend lines, zones, order flow, planned levels and an overnight view that the
videos leave to the trader's eye, made mechanical)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, opt_intent, pivots, sig_from, vol_profile


# ------------------------------------------------------------------------------------------------------ R1-199-1
@strat("R1-199-1", "Trend line broken and tested again, next zone as the target, 5-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", wait=24, tol=.0005, part=1.0, zone=1.5),
       notes="5-minute NIFTY. When a candle has closed below a rising trend line and the price comes back up to that line from below, a red candle that closes under it buys "
             "the ATM put. The stop is just above the last candle with which the buyers tried, at most 40 points away. Half is sold when the trade has made its risk "
             "(1:1) and the stop goes to cost; the other half is held for the next support zone below. The mirror at a falling line that was broken upwards buys the call.",
       filled="The line is drawn by hand through three lows: here it runs through the last two confirmed 5-minute turning points, and the price has 24 candles to come back to "
              "it. The zone is drawn by hand too: the nearest support of the desk (yesterday's high, low and close, 15-minute turning points, round hundreds) that is at "
              "least 1.5 x the risk away, because the trader's was 60 to 65 points off for a stop of about 40. The call side is not taught: it is the mirror. They book half at 1:1, or "
              "on a follow-through candle at about 20 points of premium: 1:1 is used. Order flow (more selling orders), which backs up their entry, is not recorded and is left out. "
              "Strike: they bought the 25,700 put near the money, here ATM of this week. Hours (9:20 to 14:45, out at 15:15) are ours; two trades a day, as they stop after two wins.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for s in (1, -1):
        for q in H.today("09:15", "14:40"):
            if not P.line_break(H, q, s): continue
            y, g = P.trendline(H, q, s, 3)                                     # the line as it stood when it broke, drawn on
            for i in range(q + 1, min(q + 1 + Q["wait"], len(H.c))):
                lv = y + g * (i - q); x = s * (H.c[i] - lv)
                if not x >= -Q["tol"] * lv: break                              # closed back through the line (or the candle is not finished)
                if not (x > 0 and s * ((H.l[i] if s > 0 else H.h[i]) - lv) <= Q["tol"] * lv and P.color(H, i) == s): continue
                b = next((j for j in range(i - 1, q - 1, -1) if P.color(H, j) == -s), i)      # the other side's last attempt
                far = float(H.l[b:i + 1].min() if s > 0 else H.h[b:i + 1].max()); m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, far); r = abs(c - st)
                z = P.around(P.sr(D, m), c, Q["zone"] * r)[0 if s > 0 else 1]
                out.append(I(D, s, m, st, rr=Q["part"], itgt2=z if z == z else c + s * Q["zone"] * r, ibe=Q["part"], tag="broken trend line tested again")); break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-199-2
@strat("R1-199-2", "Option premium back at a zone where selling was absorbed before", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", half=15.0, big=1.5, nv=10),
       notes="The ATM option's own 5-minute premium chart. A zone from which the premium has shot up before is marked. When the premium falls back into it on heavy volume and a "
             "candle closes back up out of it, the selling has been absorbed and that option is bought. It is sold if a 5-minute candle closes below the zone. Half is booked "
             "at +15 points; from then on the stop is at cost and follows 15 points behind the best price; the other half goes at the last high the premium made after "
             "leaving the zone. At most two trades a day.",
       filled="The trader reads absorption from order flow, which is not recorded, and from a volume profile over a range picked by hand. Here the zone is 1 to 4 small candles left by a strong rising "
              "one, not closed through since, and absorption means that the candle that comes into the zone, or the one that turns there, has at least 1.5 x the option's average "
              "volume of the ten before. The chart's timeframe is not stated: 5 minutes. Their plan was to book half at 15 to 16 points (15 here); later the stop stood at 95 "
              "for an entry at 86 while the premium was around 108 to 112: the 15-point trail. The last exit (138) has no rule: here it is the premium's last high, and only the "
              "trail if that is less than 15 points away. They show it on the put (25,650, near the money); the call's chart is read the same way. "
              "The trade was their second of the day and risked 30% of the first one's profit: every trade has the same size here. Leaving early when momentum fades at the "
              "busiest price is by eye and left out. Hours 9:20 to 14:45, out at 15:15, are ours.")
def _(D, Q):
    H = P.hist(D, 5, 1); out = []
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); K = D.atm(m)
        for s in (-1, 1):
            C = P.opt_chart(D, s, K, 0, 5); j = -1 if C is None else C.off + i - H.off
            if j < 12 or not C.c[j] > C.o[j]: continue
            a = np.nanmean(C.v[max(j - 1 - Q["nv"], 0):j - 1])
            if not np.nanmax(C.v[j - 1:j + 1]) >= Q["big"] * max(a, 1.0): continue
            z = next(((lo, hi, q) for lo, hi, q in P.zones(C, j, 1)[:3] if q < j and P.rejection(C, j, hi, 1)), None)
            if z is None: continue
            top = float(np.nanmax(C.h[z[2]:j + 1])); ex = np.zeros(375, bool)
            with np.errstate(invalid="ignore"): ex[C.m[C.off:][C.c[C.off:] < z[0]]] = True
            out.append(opt_intent(s, m, K, 0, ptgt_pts=Q["half"], ptgt2=top if top > C.c[j] + Q["half"] else None, trail_pts=(Q["half"], Q["half"]), sig=ex,
                                  tag="selling absorbed at the premium's zone"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-239
def _profile(D):
    """yesterday's volume profile over NIFTY's own prices, weighted with the options traded in each minute -> (POC, value area high, value area low)"""
    if "s23vp" not in D._oc:
        X, Y = D.prev_minutes(1), D.prev(1); v = P.volume(Y) if Y is not None else np.zeros(375)
        D._oc["s23vp"] = vol_profile({"h": X[:, 1], "l": X[:, 2], "v": v if (v > 0).sum() > 60 else np.ones(375)}, 0, 375, step=5.0)
    return D._oc["s23vp"]


def _delta(D, tf=5):
    """buying less selling in each of today's candles, as charts without tick data show it: the volume of the minutes in which NIFTY rose less that of the
    minutes in which it fell"""
    x = P.volume(D) * np.nan_to_num(np.sign(D.C - D.O)); return x.reshape(-1, tf).sum(1)


@strat("R1-239", "Buyers or sellers absorbed at yesterday's volume profile levels, 5-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="Before the open the levels are marked from yesterday: value area high and low and point of control of the volume profile, and the day's high and low. When a 5-minute "
             "candle reaches one of them and closes red below it although more was bought than sold in it, the buyers have been absorbed; if the next candle is red too, now with "
             "more selling than buying, the ATM put is bought. Target: the next marked level below. The put is sold early when the price stalls and the buyers are back: a green "
             "candle with more buying than selling and no new low. The mirror (sellers absorbed at a level from above) buys the call.",
       filled="Order flow is not recorded. Buying less selling (delta) is worked out as charts without tick data do it: the volume of the minutes in which NIFTY rose less that of the "
              "minutes in which it fell. NIFTY has no volume of its own: contracts traded in this week's options near the money stand in for it, in the profile too (value area 70%). "
              "If yesterday's options were not recorded, every minute counts the same. The trader reads the futures chart; NIFTY's own is used. No stop is given: just beyond the two candles, 10 to 40 NIFTY points. With no marked level left on the way the "
              "target is 2 x the risk; the 'about 100 points' they name are what the trade shown made. Low volume nodes, which they mark on some days by experience, and the heat map with its large resting orders are left out. The call side is not "
              "taught: it is the mirror. The one trade shown ran from 9:40 to 9:55, but no window is named: 9:20 to 14:45, two trades a day, ATM option of this week.")
def _(D, Q):
    H = P.hist(D, 5); pr = _profile(D); a = H.off; out = []
    if pr is None: return out
    L = {"point of control": pr[0], "value area high": pr[1], "value area low": pr[2], "high": D.PH, "low": D.PL}; lv = sorted(L.values()); dl = _delta(D)
    with np.errstate(invalid="ignore"):
        col = np.nan_to_num(np.sign(H.c[a:] - H.o[a:])); stall = {1: H.h[a:] <= H.h[a - 1:-1], -1: H.l[a:] >= H.l[a - 1:-1]}      # no new extreme in the trade's direction
        ex = {s: sig_from(D, 5, (col == -s) & (s * dl < 0) & stall[s]) for s in (1, -1)}
    for i in H.today("09:24", "14:45"):
        k = i - a; s = int(col[k])
        if not s or col[k - 1] != s or not s * dl[k - 1] < 0 < s * dl[k]: continue
        at = [n for n, x in L.items() if (H.l[i - 1] <= x < H.c[i - 1] if s > 0 else H.h[i - 1] >= x > H.c[i - 1])]
        if not at: continue
        m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, float(min(H.l[i - 1:i + 1]) if s > 0 else max(H.h[i - 1:i + 1]))); r = abs(c - st)
        z = P.around(lv, c, r)[0 if s > 0 else 1]
        out.append(I(D, s, m, st, tgt=z if z == z else c + s * Q["rr_t"] * r, sig=ex[s], tag=("sellers" if s > 0 else "buyers") + " absorbed at yesterday's " + at[0]))
    return out


# ------------------------------------------------------------------------------------------------------ R2-012-1
def _shelves(D, s, n=20):
    """the highs (s 1) / lows (s -1) of the last n days that no later day has passed, nearest first: where stops rest on the daily chart"""
    d = D.daily_series(n); out = []
    for v in (d[:, 1] if s > 0 else d[:, 2])[::-1]:
        if v == v and (not out or s * (v - out[-1]) > 0): out.append(float(v))
    return out


def _trail(D, Q, pos, m):
    """once the first half is booked: out when NIFTY closes a minute beyond the last 5-minute turning point on the other side"""
    x = pos.legs
    if len(x) < 2 or x[0]["open"] or not x[1]["open"]: return None
    H = P.hist(D, 5); L = P.last_swings(H, P.at(H, m), -pos.s, 1, 2, today=True)
    return "stop trailed to the last turning point" if L and pos.s * (D.Cf[m] - L[0][1]) < 0 else None


@strat("R2-012-1", "Pullback after a close beyond the planned daily level, half booked early", "buy", manage=_trail,
       P=dict(strike="p170", maxn=2, t0="09:20", t1="14:45", part=1.0, far=1.5, rr_t=2.0),
       notes="The level is planned before the open from the daily chart: yesterday's low for the put side. After a 5-minute candle has closed below it, the first green candle that still "
             "closes below the level is the small pullback in which the put is bought. The stop is just above the level. Half is booked when the trade has made its risk and the stop goes "
             "to cost; the rest is trailed above the last 5-minute turning point and sold at the next low of the daily chart, where stops rest. The mirror above yesterday's "
             "high buys the call.",
       filled="The trader's level (25,500) and target (25,350) belong to that day and how they were chosen is not said. Here the level is yesterday's low, and the target is the nearest low of "
              "the last 20 days that has not been passed since and is at least 1.5 x the risk away; without one, 2 x the risk. The first stop is not stated: just beyond the level, 10 to 40 NIFTY "
              "points. When to book the first half is not said: at 1:1, as the same channel does in another video. They sold three more of the ten lots at a later breakout; a "
              "trade here has two halves only, so that step is left out. The strike is not named: the option nearest Rs 170, their price. The call side is the mirror. Hours "
              "(9:20 to 14:45, out at 15:15) and two trades a day are ours. Nothing is carried overnight, as they say.")
def _(D, Q):
    H = P.hist(D, 5); out = []; day = H.today("09:15", "14:45")
    for s in (1, -1):
        L = _shelves(D, s); state = 0                                          # 0 inside the level, 1 closed beyond it, 2 traded: wait for the next break
        for i in day if L else ():
            if not s * (H.c[i] - L[0]) > 0: state = 0; continue
            if state == 0: state = 1; continue
            if state == 2 or P.color(H, i) != -s: continue
            m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, L[0]); r = abs(c - st); state = 2
            z = next((y for y in L[1:] if s * (y - c) >= Q["far"] * r), c + s * Q["rr_t"] * r)
            out.append(I(D, s, m, st, rr=Q["part"], itgt2=z, ibe=Q["part"], tag="pullback beyond yesterday's " + ("high" if s > 0 else "low")))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-012-2
@strat("R2-012-2", "Expiry-day zero hero: Rs 40 option on a volume candle near the heaviest strike", "buy",
       P=dict(strike="sig", days="exp_only", maxn=2, t0="09:20", t1="14:45", prem=40.0, lo=25.0, hi=60.0, sl=13.0, tp=105.0, near=100.0, big=1.5, n=6, k=2.5, nv=10),
       notes="Expiry days, 5-minute NIFTY. The price rests in a narrow range below the strike with the most open calls. When a green candle closes above that range on big volume, the "
             "call that costs about Rs 40 is bought at its close, before the heavy strike itself has to break. Stop when the option trades at Rs 13, target Rs 105, else out at 15:15. "
             "The mirror above the strike with the most open puts buys the put. It can trade only on expiry days, about once a week.",
       filled="'Zero hero' is what traders call a cheap option bought on the expiry day, and by the video's date the trader's day was one: only expiry days are traded. What they call a smart money "
              "entry with volume and price action is read as a candle that closes out of the last six candles' narrow range with at least 1.5 x the average volume of the ten before; NIFTY has no "
              "volume, so contracts traded in options near the money stand in for it. 'Below the level' means within 100 points of the strike with the most open interest. There is no "
              "fixed target; they sold at Rs 105, which is used. The option must cost Rs 25 to 60. The put side is the mirror. The scalp on a Fibonacci rejection that they mention in "
              "passing is left out. No time is named: 9:20 to 14:45, at most two trades a day.")
def _(D, Q):
    H = P.hist(D, 5); v = P.vol_bars(D, 5); out = []
    for i in H.today("09:24", "14:45"):
        s, j = P.color(H, i), i - H.off; b = P.box(H, i, Q["n"], Q["k"]) if s else None
        if b is None or not s * (H.c[i] - (b[0] if s > 0 else b[1])) > 0 or not v[j] >= Q["big"] * v[max(j - Q["nv"], 0):j].mean(): continue
        m = int(H.m[i]); w = P.walls(D, m)[0 if s > 0 else 1]
        if w is None or not 0 < s * (w - H.o[i]) <= Q["near"]: continue
        K = D.by_premium(s, m, Q["prem"], 0, Q["lo"], Q["hi"])
        if K is not None: out.append(opt_intent(s, m, K, 0, Q["sl"], Q["tp"], tag=f"volume candle {'under' if s > 0 else 'over'} the heavy {w} strike"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-028
@strat("R2-028", "Turn at a Fibonacci pivot level worked out before the open, 5-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="Before the open the day's levels are worked out from yesterday's high, low and close: the pivot and the Fibonacci levels above and below it. Nothing else is on the chart. When "
             "NIFTY comes up to a level and turns back down there, the ATM put is bought; when it comes down to a level and turns back up, the ATM call. A turn is a 5-minute candle "
             "that touches the level and closes back, or a first candle at the level that the next one does not break before it closes back. Stop just beyond these candles, target 2 x the risk.",
       filled="The channel does not show how its levels are worked out. The video's title names a pivot and Fibonacci levels, so the open Fibonacci pivots are used (pivot, and 38.2%, 61.8% "
              "and 100% of yesterday's range on each side); its gap calculation is not explained and is left out. The channel reads futures: NIFTY's own chart is used. No exact trigger is given: the channel "
              "speaks of a rejection at the level for selling, and of a first red candle that is not broken for buying; both are played in both directions. The quick 20 points right after the "
              "open are only reported, without a rule, and are left out. Stop (10 to 40 NIFTY points), target, 5-minute chart, ATM option of this week, 9:20 to 14:45 and two "
              "trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); L = pivots(D, "fib"); out = []
    for i in H.today("09:20", "14:45"):
        s = P.color(H, i)
        if not s: continue
        x = H.l if s > 0 else H.h; lv = np.array([z for z in L.values() if s * (H.c[i] - z) > 0]); hit = None
        for z in lv:
            if s * (H.o[i] - z) > 0 >= s * (x[i] - z): hit = float(x[i])       # opened on the trade's side, reached the level, closed back
            elif i > H.off and P.color(H, i - 1) == -s and s * (H.o[i - 1] - z) > 0 >= s * (x[i - 1] - z) and s * (x[i] - x[i - 1]) >= 0: hit = float(x[i - 1])
            if hit is not None: break
        if hit is None: continue
        m = int(H.m[i]); name = next(n for n, y in L.items() if y == z)
        out.append(I(D, s, m, P.stop_by(D, s, m, hit), rr=Q["rr_t"], tag=f"turn at the Fibonacci pivot level {name}"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-035-1
def _cpr(o, h, l, c):
    """(lower line, pivot, upper line) of the central pivot range"""
    p, b = (h + l + c) / 3, (h + l) / 2; return min(b, 2 * p - b), p, max(b, 2 * p - b)


def _next_open(D, Q, pos, m):
    """the morning after: a gap either way is sold at once, a flat open gets the first 5-minute candle (x_next)"""
    if pos.days < 1: return None
    g = P.gap_kind(D); return None if not g else "gap sold at the open" if g == pos.s else "opened against the view"


@strat("R2-035-1", "Overnight option bought after 3 pm when the CPRs and price action agree", "buy", manage=_next_open,
       P=dict(expiry="next_exp", at="15:14", back=30),
       notes="At 3:15 pm the ATM call is bought for one night when everything points up: the daily CPR lies above the weekly and the monthly CPR, NIFTY is above all three, the day has made a "
             "higher high and a higher low than yesterday, the last half hour has gone up, and more NIFTY shares are up than down. The mirror buys the put. Next morning it "
             "is sold as soon as the market has opened with a gap, for the view or against it; after a flat open it gets the first 5-minute candle and is sold at 9:20. "
             "It trades only when all of this agrees, a few nights a month.",
       filled="The exact trigger is not given; the conditions come from the trader's NIFTY example (weekly and monthly CPR below, daily above, bullish price action) and from their remarks on "
              "the 3:00 to 3:30 window: momentum must be there, the index's shares must be strong, and nothing is done while the price is between the daily and the weekly CPR. "
              "Price action is read from the daily chart as higher high and higher low. A gap is more than 0.15%. Strike: 'not always OTM' gives ATM; this week's expiry, next week's if today is the "
              "expiry day. Left out: the five-point checklist and the scanner, which are named but not shown, the hedge, which they want without saying how, narrow CPRs, seen in one example, and "
              "GIFT Nifty, which only opens later. There is no price stop, as in the video. "
              "The volatility of 20 to 25 which the video asks for belongs to its other strategy, a call and a put before big news.")
def _(D, Q):
    m = T(Q["at"]); d, w, n = _cpr(D.PO, D.PH, D.PL, D.PC), _cpr(*P.week_ohlc(D)), _cpr(*P.month_ohlc(D)); c, b = float(D.Cf[m]), float(D.Cf[m - Q["back"]]); out = []
    if not np.isfinite(c): return out
    (hi, lo), (up, dn) = P.so_far(D, m), D.breadth(m)
    for s in (1, -1):
        edge = max(d[2], w[2], n[2]) if s > 0 else min(d[0], w[0], n[0])
        if s * (c - edge) > 0 and s * (d[1] - w[1]) > 0 and s * (d[1] - n[1]) > 0 and s * (hi - D.PH) > 0 and s * (lo - D.PL) > 0 and s * (c - b) > 0 and (s * (up - dn) > 0 or not up + dn):
            out.append(I(D, s, m, carry=1, x_next="09:20", tag="overnight: daily, weekly and monthly CPR agree"))
    return out
