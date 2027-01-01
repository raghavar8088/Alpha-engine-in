"""Batch A2: option selling and hedged positions, part 2 (50 rows completed). Most are positions held for days: a monthly position is played with next week's options,
its distances times 0.67 (the square root of time), a year-long one with the farthest strikes recorded."""
from datetime import date, timedelta

import numpy as np

from yt592 import eng as E, pats as P
from yt592.kit import strat, T, I, legs_intent, by_delta, opt_delta, sig_from, oi_change, NAN


# ------------------------------------------------------------------------------------------------------ helpers of this file
def _k(D, s, m, pts, e=0, base=None):
    """the recorded strike nearest to base (NIFTY's price if none) plus s x pts"""
    return P.strike(D, s, m, 0, e, px=(float(D.Cf[m]) if base is None else base) + s * pts)


def _left(D, e=0):
    """sessions until the expiry of slot e (0 on the day itself)"""
    return E.sessions_to(D.d, D.exp_slot_date[e])


def _net(D, m, legs):
    """premium received minus premium paid for the legs at minute m, in points"""
    return -sum(g[2] * (g[4] if len(g) > 4 else 1) * P.prem(D, g[0], g[1], m, g[3] if len(g) > 3 else 0) for g in legs)


def _weekend(D):
    """True on the last session before a break of at least two days without trade"""
    d = date.fromisoformat(D.d); n = d + timedelta(days=1)
    while not E.trading_day(n): n += timedelta(days=1)
    return (n - d).days >= 3


def _held(pos, cp, side):
    """indices of the open legs of that kind"""
    return [i for i, x in enumerate(pos.legs) if x["open"] and x["cp"] == cp and x["side"] == side]


def _wait(pos, m, start=False):
    """an added leg takes up to 5 minutes to be filled: True while that may still be so (start: count from now)"""
    q = pos.days * 1000 + m
    if start: pos.x["wait"] = q + 7
    return q < pos.x.get("wait", -1)


def _vix(D, n=20):
    """India VIX: (yesterday's close, the average of the last n closes); NaN if not recorded"""
    if D.vx is None: return NAN, NAN
    c = D.vx.daily_series(n)[:, 3]; c = c[np.isfinite(c)]; return (float(c[-1]), float(c.mean())) if len(c) else (NAN, NAN)


def _bearish(D):
    """a mildly bearish view for days: yesterday's close within 2% of the year's highest one, or under its 20-day average"""
    c = D.daily_series(250)[:, 3]; return len(c) > 20 and (c[-1] >= .98 * np.nanmax(c) or P.day_view(D) < 0)


# ------------------------------------------------------------------------------------------------------ the rows
@strat("V411", "Rich call sold, cheaper call bought, held to the expiry (Innocent Investor)", "hedged",
       P=dict(expiry="next", maxn=1, wide=200),
       notes="On the first morning of a new weekly cycle at 9:30, and only when India VIX is above its average of the last 20 days, next week's call at NIFTY's "
             "price (the richest one) is sold and the call 200 points higher is bought, so that money comes in at once. Held to 3:15 pm of the expiry day. "
             "There is no stop, as the trader says: the bought call fixes the loss in advance.",
       filled="The strikes were only shown on the screen: the sold call (Rs 370 at the start of a month) was about at the money, the 200 points are ours. 'Volatility is "
              "high' is VIX above its 20-day average. The monthly series is replaced by next week's options (about 9 sessions). When VIX is low nothing is opened.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1
    if not D.vix[m] > _vix(D)[1]: return []
    a = _k(D, 1, m, 0, 1); b = _k(D, 1, m, Q["wide"], 1, a) if a else None
    return [legs_intent(m, [(1, a, -1), (1, b, 1)], carry="expiry", tag="rich call sold")] if b and b > a else []


@strat("V414", "Wide 1 : 4 strangle around a bought straddle (Option Seekho Academy)", "hedged",
       P=dict(expiry="next", maxn=1, far=500, stop=162.0, tgt=113.0),
       notes="On the first session of a new weekly cycle at 10:00 one call and one put of next week are bought at the round hundred nearest to NIFTY, and four calls and "
             "four puts are sold 500 points away from it. Everything is closed at a loss of 162 points (3% of the margin), at a profit of 113 points (2.1%), "
             "or at 3:15 pm of the day before the expiry: it is never held into the expiry.",
       filled="Taught on the first trading day of a month with an expiry months away and sold strikes 2,000 points out; the recorder has next week's options and about 500 "
              "points each way, so these stand in. The 3% is measured on a margin of Rs 3.5 lakh, which another trader names for a 1 : 4 position. 'A good profit' is "
              "2.1%, what the trader showed after the first month.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("10:00") - 1; a = _k(D, 1, m, 0, 1, round(D.Cf[m] / 100) * 100.0)
    if a is None: return []
    c, p = _k(D, 1, m, Q["far"], 1, a), _k(D, -1, m, Q["far"], 1, a)
    if not (c and p and p < a < c and D.quoted(-1, a, m, 1)): return []
    return [legs_intent(m, [(1, a, 1, 1), (-1, a, 1, 1), (1, c, -1, 1, 4), (-1, p, -1, 1, 4)], cstop_pts=Q["stop"], ctgt_pts=Q["tgt"], carry=max(_left(D, 1) - 1, 1), tag="1 : 4 strangle")]


def _ladder4(D, m):
    """the taught put position (188 / 388 / 588 / 738 points below, monthly) in next week's options -> strikes or None"""
    k = [_k(D, -1, m, x, 1) for x in (100, 250, 400, 500)]
    return k if None not in k and k[0] > k[1] > k[2] > k[3] else None


@strat("V417", "Mildly bearish put position of four strikes (The Option School)", "hedged",
       P=dict(expiry="next", maxn=1, book=.22),
       notes="On the first morning of a new weekly cycle at 9:30, when the trader would expect a small fall, next week's put 100 points below NIFTY is bought, the puts 250 and 400 "
             "points below are sold and the put 500 points below is bought. It is closed at 22% of the most it can make, else at 3:15 pm of the day before the expiry. "
             "No stop, as taught: the loss is capped, mostly at the small sum paid.",
       filled="The bearish view had one reason: NIFTY near its all-time high. Here it is a close within 2% of the highest of the last year, or a close under the 20-day "
              "average. The monthly strikes (188, 388, 588 and 738 points below) are brought nearer for next week's options. The profit of 2.4% of the margin was 22% "
              "of the largest possible one. The adjustment is in another video and is left out.")
def _(D, Q):
    if not (P.new_week(D) and _bearish(D)): return []
    m = T("09:30") - 1; k = _ladder4(D, m)
    if k is None: return []
    L = [(-1, k[0], 1, 1), (-1, k[1], -1, 1), (-1, k[2], -1, 1), (-1, k[3], 1, 1)]; most = k[0] - k[1] + _net(D, m, L)
    return [legs_intent(m, L, dir=-1, ctgt_pts=max(Q["book"] * most, 5.0), carry=max(_left(D, 1) - 1, 1), tag="bearish puts")] if most == most else []


def _walls_half(D, Q, pos, m):
    if pos.legs[0]["open"] and pos.price(0, m) <= .5 * pos.legs[0]["in"]: return [("close", 0, "premium halved"), ("close", 3, "premium halved")]
    return None


@strat("V418-1", "Hedged call sale into heavy call writing, day before expiry (Jabalpur Share Bazar)", "hedged",
       P=dict(days="before_exp_only", maxn=1, gap_max=.3, hedge=300), manage=_walls_half,
       notes="The day before the expiry, after a flat open and not before 10:00: more calls than puts were written since the open and the strike with the most open calls "
             "lies above the price. When two big red 5-minute candles in a row break the rising line of the lows, five lots of the call just in the money and five "
             "lots of the call one strike beyond that wall are sold, each with a call 300 points higher bought. Three of the five in-the-money lots are booked when "
             "their price has halved; all is closed when half of the premium sold is earned, when a sold call has doubled, or at 3:15 pm.",
       filled="Stop, hedge strikes and the exact trigger are not given. The stop is the doubling of a sold call, the hedges are 300 points further, 'big' is a candle about as "
              "large as the average one or larger with a real body. If the wall is more than 200 points away the second call is sold 200 points out. The goal of Rs 60,000 to 70,000 was "
              "about half of the premium sold. Every weekly expiry stands in for the monthly one, and nothing is carried overnight. It is a rare trade.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("10:00", "14:45"):
        if not (P.strong(H, i, .5, .8) < 0 and P.strong(H, i - 1, .5, .8) < 0): continue
        t = P.trendline(H, i, -1, 2, rise=True)
        if t is None or not (H.c[i] < t[0] and H.c[i - 2] >= t[0] - 2 * t[1]): continue
        m = int(H.m[i]); c = float(D.Cf[m]); w = P.walls(D, m)[0]; dc, dp = P.oi_flow(D, m, None, 4)
        if w is None or w < c or not dc > dp: continue
        a = int(c // 50 * 50); o = _k(D, 1, m, 0, 0, min(w + 50, c + 200)); h1, h2 = _k(D, 1, m, Q["hedge"], 0, a), _k(D, 1, m, Q["hedge"], 0, o)
        if None in (o, h1, h2) or not (a < o < h2 and h1 > a and D.quoted(1, a, m)): continue
        got = 5 * (P.prem(D, 1, a, m) + P.prem(D, 1, o, m))
        out.append(legs_intent(m, [(1, a, -1, 0, 3), (1, a, -1, 0, 2), (1, o, -1, 0, 5), (1, h1, 1, 0, 3), (1, h1, 1, 0, 2), (1, h2, 1, 0, 5)], dir=-1, leg_stop=1.0, all_out=True, ctgt_pts=.5 * got, tag=f"call wall {w}"))
    return out


def _cal5(D, Q, pos, m):
    x, v = pos.x, pos.pnl(m) / 5
    if not x.get("a") and v >= Q["one"]: x["a"] = 1; return [("close", i, "3 of 5 lots booked") for i in range(4)]
    if x.get("a") and not x.get("b") and v >= Q["two"]: x["b"] = 1; return [("close", i, "a 4th lot booked") for i in range(4, 8)]
    c = D.Cf[m]
    return "break-even passed" if (m + 1) % 30 == 0 and (c > pos.legs[0]["K"] + Q["beyond"] or c < pos.legs[1]["K"] - Q["beyond"]) else None


@strat("V420", "Far calendar strangle, five lots booked in steps (The Option School)", "hedged",
       P=dict(maxn=1, far=500, one=11.0, two=12.4, beyond=150.0), manage=_cal5,
       notes="On the first morning of a new weekly cycle at 9:30 this week's call and put about 500 points away from NIFTY are sold and the same strikes of next week are bought, "
             "five lots each. At a profit of 11 points a lot three lots of everything are closed, at 12.4 points one more, and the last is held to 3:15 pm of the "
             "day before this week's expiry. On the half hours it is checked: 150 points beyond a sold strike (about the break-even) all is closed.",
       filled="Taught with this month's and next month's options 1,000 points out; the weekly pair stands in, at half the distance. The profit is the trader's goal, 3% of the "
              "margin of Rs 1.21 lakh at the start; the second step keeps their Rs 36,000 to Rs 40,000. What they do at a break-even is not shown: here the "
              "position is closed.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; c, p = _k(D, 1, m, Q["far"]), _k(D, -1, m, Q["far"])
    if not (c and p and p < c and D.quoted(1, c, m, 1) and D.quoted(-1, p, m, 1)): return []
    L = [(1, c, -1, 0), (-1, p, -1, 0), (1, c, 1, 1), (-1, p, 1, 1)]
    return [legs_intent(m, [g + (n,) for n in (3, 1, 1) for g in L], carry=max(_left(D) - 1, 1), tag="far calendar")]


def _add_put(D, Q, pos, m):
    c, p = _held(pos, 1, -1), _held(pos, -1, -1)
    if p and pos.price(p[0], m) >= 2 * pos.legs[p[0]]["in"]: return [("close", p[0], "stop: the put has doubled")]
    if c and not pos.x.get("put") and pos.price(c[0], m) <= Q["low"] and m < T("15:20"):
        K = D.by_premium(-1, m, Q["second"]); pos.x["put"] = 1
        if K is not None: return [("open", -1, K, -1, 0, 1)]
    return None


@strat("V422", "Failed breakout on a gap-down day: call sold, put added later (Jabalpur Share Bazar)", "sell",
       P=dict(days="before_exp_only", maxn=1, first=70.0, low=40.0, second=56.0), manage=_add_put,
       notes="The day before the expiry, after a gap down of at least 0.2%: NIFTY has climbed to a resistance above its opening price, and between 10:30 and 2:00 pm a 5-minute candle "
             "trades over it and closes back under it. The call that costs about Rs 70 is sold. When it has fallen to Rs 40, the put that costs about Rs 56 is sold too. "
             "Everything is bought back at 12:00 on the expiry day; an option whose price has doubled is bought back earlier.",
       filled="No stop is given: the doubling of the price is ours. The resistance is the nearest known level (yesterday's high, low and close, swing points, round hundreds). The time "
              "window is set around the trader's sale at about noon. One lot each instead of ten.")
def _(D, Q):
    if not D.gap <= -.2: return []
    H = P.hist(D, 5); out = []
    for i in H.today("10:30", "13:59"):
        m = int(H.m[i])
        if any(x > D.open + 20 and P.rejection(H, i, x, -1) for x in P.sr(D, m)):
            K = D.by_premium(1, m, Q["first"])
            if K is not None: out.append(legs_intent(m, [(1, K, -1)], s=-1, leg_stop=1.0, carry="expiry", x_next="12:00", tag="failed breakout"))
    return out


def _avg20(D): return float(E.ema(D.daily_series(200)[:, 3], 20)[-1])


def _view_gone(D, Q, pos, m):
    return "view turned" if (m + 1) % 60 == 0 and pos.s * (D.Cf[m] - _avg20(D)) < 0 else None


@strat("V431-1", "Put sold below the market, far put bought, bullish week (Sahi Trade)", "hedged",
       P=dict(maxn=1, sold=200, hedge=400), manage=_view_gone,
       notes="On the first morning of a new weekly cycle (about five sessions to the expiry) at 9:30, with a bullish view, this week's put 200 points below NIFTY is sold and the put 400 "
             "points lower (or the farthest one recorded) is bought in the same minute. Held to 3:15 pm of the expiry day to keep the premium. It is closed earlier when an "
             "hour closes under NIFTY's 20-day average, which means the view was wrong. No stop on the position itself, as taught.",
       filled="The trader's own market view is not explained: here NIFTY's last daily close, and the price at 9:30, stand above its 20-day average. Of the strikes named (100 to 300 points "
              "below) the middle is used. Both legs are closed in the same minute, where the trader closes the sold one first for the margin.")
def _(D, Q):
    m = T("09:30") - 1
    if not (P.new_week(D) and P.day_view(D) > 0 and D.Cf[m] > _avg20(D)): return []
    a = _k(D, -1, m, Q["sold"]); b = _k(D, -1, m, Q["hedge"], 0, a) if a else None
    return [legs_intent(m, [(-1, a, -1), (-1, b, 1)], s=1, carry="expiry", tag="put spread, bullish week")] if b and b < a else []


@strat("V431-2", "Put bought as insurance before an uncertain time (Sahi Trade)", "buy",
       P=dict(maxn=1, far=350),
       notes="At 9:30, when the market is nervous, one put 350 points below NIFTY is bought as an insurance against a fall of 5 to 7%. It is held to 3:15 pm of the expiry day and may end "
             "worthless: that is the cost of the insurance. A new one is bought only after that.",
       filled="The trader buys it before an event or in uncertain conditions, by feel. We record no events: India VIX 5% above yesterday's close, or 10% above its average of the last 20 "
              "days, stands in. The share portfolio it protects is not part of this account. This week's expiry; next week's when fewer than two sessions are left.")
def _(D, Q):
    m = T("09:30") - 1; y, a = _vix(D); v = D.vix[m]
    if not (v >= 1.05 * y or v >= 1.10 * a): return []
    e = 1 if _left(D) < 2 else 0; K = _k(D, -1, m, Q["far"], e)
    return [legs_intent(m, [(-1, K, 1, e)], s=-1, carry="expiry", tag="insurance put")] if K else []


def _halves(D, Q, pos, m):
    out = []
    for i, share in ((0, .5), (1, Q["end"])):
        if pos.legs[i]["open"] and pos.price(i, m) <= share * pos.legs[i]["in"]: out.append(("close", i, "premium halved" if i == 0 else "most of the premium earned"))
    return out or None


@strat("V444", "In-the-money call sold when a gap up fails in a falling trend (Jabalpur Share Bazar)", "sell",
       P=dict(maxn=1, t0="09:30", t1="12:00", tx="15:15", leg_stop=1.0, end=.28), manage=_halves,
       notes="NIFTY opens at least 0.15% higher although its daily trend is down. When a 5-minute candle closes below the low of the first 15 minutes, before noon, two lots of the call 100 "
             "points in the money are sold. One lot is bought back when the price has halved, the other when only 28% of it is left (Rs 115 of Rs 417 in the video), or at "
             "3:15 pm. Stop: the price has doubled.",
       filled="The level, the stop and the index are not clear in the video: ours are the low of the first 15 minutes, the doubling of the premium and NIFTY. The falling trend is a "
              "close under the 20-day average. The later sale of a cheaper option is left out, because its side and moment are not told. Only the call side is taught.")
def _(D, Q):
    if not D.gap >= .15 or P.day_view(D) >= 0: return []
    H = P.hist(D, 5); lo = P.first_range(D, 15)[1]; idx = H.today("09:30", "12:00")
    for i in idx:
        if H.c[i] < lo:
            m = int(H.m[i]); K = D.atm(m) - 100
            return [legs_intent(m, [(1, K, -1), (1, K, -1)], s=-1, tag="gap up failed")] if D.quoted(1, K, m) else []
    return []


# ------------------------------------------------------------------------------------------ long-dated options sold with a nearer hedge
def _rsi_side(D, m):
    """which side is on at minute m: -1 (sell calls) since an hourly RSI below 32, +1 (sell puts) since one above 52"""
    H = P.hist(D, 60, 40)
    if "rsi side" not in H._c:
        r = H.ind("rsi", 14); s = 0; a = []
        for x in r: s = -1 if x < 32 else 1 if x > 52 else s; a.append(s)
        H._c["rsi side"] = a
    i = P.at(H, m); return H._c["rsi side"][i] if i >= 0 else 0


def _ema_side(D, m):
    """2-hour closes against their 20 EMA"""
    H = P.hist(D, 120, 30); e = H.ind("ema", 20); i = P.at(H, m); return int(np.sign(H.c[i] - e[i])) if i >= 0 and np.isfinite(e[i]) else 0


def _roll_hedge(D, pos, m):
    """on the hedge's expiry day at 3 pm it is replaced by the same strike of the sold option's expiry"""
    if not D.is_exp or m < T("15:00") - 1: return None
    out = []
    for i, x in enumerate(pos.legs):
        if x["open"] and x["side"] > 0 and x["e"] == 0 and any(y["open"] and y["side"] < 0 and y["e"] == 1 for y in pos.legs):
            out.append(("close", i, "hedge rolled")); K = P.strike(D, x["cp"], m, 0, 1, px=x["K"])
            if K is not None: out.append(("open", x["cp"], K, 1, 1, x["lots"]))
    return out or None


def _leap_rsi(D, Q, pos, m):
    if (m + 1) % 60 == 0 and _rsi_side(D, m) == -pos.s: return "opposite signal"
    return _roll_hedge(D, pos, m)


def _leap(D, s, m, prem, hedge, lo=0.0, hi=1e9):
    """sell next week's option at a round hundred that costs nearest `prem` (s 1: a put, s -1: a call) -> (kind, sold strike, hedge's expiry slot) or None"""
    cp = -s; a = [(abs(P.prem(D, cp, K, m, 1) - prem), K) for K in D.strikes() if K % 100 == 0 and cp * (K - D.Cf[m]) > 0 and D.quoted(cp, K, m, 1) and lo <= P.prem(D, cp, K, m, 1) <= hi]
    return (cp, min(a)[1], 1 if D.is_exp else 0) if a else None


@strat("V447", "Hourly RSI 52 / 32: far option sold, nearer one bought as hedge (IBBM Academy)", "hedged",
       P=dict(expiry="next", maxn=2, prem=140.0, hedge=250), manage=_leap_rsi,
       notes="NIFTY's RSI is looked at after every hourly close. Once it closes below 32 the call side is on: next week's call at a round hundred costing about Rs 140 is sold and this week's call 250 "
             "points further out is bought. Once it closes above 52 the put side is on, the same with puts. Each side is held until the opposite signal and then switched; "
             "there is no stop and no target. The hedge is renewed at 3 pm on its expiry day; when the sold option expires, a new one is sold the next day while the side is still on.",
       filled="Taught with quarterly options of Rs 300 to 400 and a monthly hedge about 2% further out. The quarter becomes next week's expiry (the same distance for the time left gives about Rs "
              "140) and the month becomes this week's, with half the distance. RSI length: 14. Strikes at multiples of 500 become round hundreds. News days cannot be left out: we have no news calendar.")
def _(D, Q):
    H = P.hist(D, 60, 40); out = []
    for i in H.today("10:14", "15:14"):
        m = int(H.m[i]); s = _rsi_side(D, m)
        if not s: continue
        r = _leap(D, s, m, Q["prem"], Q["hedge"])
        if r is None: continue
        cp, K, e = r; h = _k(D, cp, m, Q["hedge"], e, K)
        if h is not None and cp * (h - K) > 0: out.append(legs_intent(m, [(cp, K, -1, 1), (cp, h, 1, e)], s=s, carry="expiry", tag="puts sold, RSI above 52" if s > 0 else "calls sold, RSI below 32"))
    return out


def _trail80(D, Q, pos, m):
    v = pos.pnl(m); pk = pos.x["pk"] = max(pos.x.get("pk", 0.0), v); return "fell to 80% of the best profit" if pk >= Q["mark"] and v <= .8 * pk else None


@strat("V449", "Two-sided 1-4-3 position in wide steps (Uday Trader)", "hedged",
       P=dict(expiry="next", maxn=1, mark=23.0), manage=_trail80,
       notes="On the first morning of a new weekly cycle at 9:30, next week's options: one call at NIFTY's price is bought, four calls 300 points higher are sold and three calls 450 points higher are "
             "bought. The puts mirror it from one strike lower (50, 350 and 500 points below), so that no two legs share a strike. Once the profit has passed 23 points it is trailed: "
             "out when it falls to 80% of its best. Everything is closed when a sold option has doubled in price, or at 3:15 pm of the expiry day.",
       filled="Taught six months before the expiry with steps of 1,000 points (bought at 0, sold at 2,000, bought at 3,000); the recorder has about 500 points, so the steps are 150. The trader's profit "
              "of 4.6 is read as 4.6% of about Rs 2.2 lakh, shrunk like the steps: 23 points. The '80 rule' is read as keeping 80% of the best profit. A stop is "
              "asked for but not given: the doubling of a sold option.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; a = _k(D, 1, m, 0, 1)
    if a is None: return []
    c = [_k(D, 1, m, x, 1, a) for x in (0, 300, 450)]; p = [_k(D, -1, m, x, 1, a) for x in (50, 350, 500)]
    if None in c + p or len(set(c + p)) < 6: return []
    return [legs_intent(m, [(1, c[0], 1), (1, c[1], -1, 1, 4), (1, c[2], 1, 1, 3), (-1, p[0], 1), (-1, p[1], -1, 1, 4), (-1, p[2], 1, 1, 3)], leg_stop=1.0, all_out=True, carry="expiry", tag="1-4-3 both sides")]


@strat("V450-2", "Bear call spread at the money (Kotak Neo)", "hedged",
       P=dict(maxn=1, tx="15:20", wide=200),
       notes="At 9:20, when NIFTY is sideways or falling, this week's call at NIFTY's price is sold and the call 200 points higher is bought. Both are closed at 3:20 pm. There is no stop: "
             "the bought call limits the loss.",
       filled="The video only shows the position in a testing tool. The times are those of its other example (9:20 to 3:20 pm), the 200 points are ours. 'Sideways or bearish' means that the 15-minute "
              "price is not above its average. Without a stop in the video, the bought call is the limit.")
def _(D, Q):
    m = T("09:20") - 1
    if P.trend(D, m) > 0: return []
    a = _k(D, 1, m, 0); b = _k(D, 1, m, Q["wide"], 0, a) if a else None
    return [legs_intent(m, [(1, a, -1), (1, b, 1)], dir=-1, tag="bear call spread")] if b and b > a else []


@strat("V450-3", "Iron condor with the sold strikes at the money (Kotak Neo)", "hedged",
       P=dict(maxn=1, tx="15:20", wide=500),
       notes="At 9:20, when NIFTY has opened inside yesterday's range, this week's call and put at NIFTY's price are sold and a call and a put 500 points away (or the farthest recorded) are bought as "
             "protection. All four are closed at 3:20 pm. There is no stop: the bought options limit the loss.",
       filled="The video only shows that the testing tool can handle four legs. The times are those of its other example (9:20 to 3:20 pm). 'Range-bound market' means an opening price "
              "between yesterday's low and high; 'far out of the money' is 500 points.")
def _(D, Q):
    m = T("09:20") - 1
    if P.open_where(D) != "inside": return []
    a = _k(D, 1, m, 0)
    if a is None or not D.quoted(-1, a, m): return []
    c, p = _k(D, 1, m, Q["wide"], 0, a), _k(D, -1, m, Q["wide"], 0, a)
    return [legs_intent(m, [(1, a, -1), (-1, a, -1), (1, c, 1), (-1, p, 1)], tag="iron condor at the money")] if p < a < c else []


def _since(D):
    """sessions since the last weekly expiry (1 = the first session of the new cycle), looked for up to 6 sessions back"""
    for k in range(1, 7):
        Y = D.prev(k)
        if Y is None: break
        if Y.is_exp: return k
    e = date.fromisoformat(D.near); e += timedelta(days=(1 - e.weekday()) % 7 - 7)
    while not E.trading_day(e): e -= timedelta(days=1)
    return E.sessions_to(e.isoformat(), D.d)


def _fly_shift(D, Q, pos, m):
    """the taught break-even adjustment of the iron fly and the way back"""
    x, L, c = pos.x, pos.legs, float(D.Cf[m]); K = L[0]["K"]; cr = x.setdefault("cr", pos.credit); st = x.setdefault("st", 0)
    if _wait(pos, m): return None
    e = L[0]["e"]
    if st == 0 and T("15:00") - 1 <= m < T("15:15") and L[0]["exp"] != D.d and abs(c - K) > cr:
        s = 1 if c > K else -1; i = _held(pos, s, -1); w = L[2 if s > 0 else 3]["K"]; n = w - s * 50; far = _k(D, -s, m, 500, e)
        if not i or s * (n - K) <= 0 or far is None or not D.quoted(s, n, m, e): return None
        x.update(st=s, far=far); _wait(pos, m, True)
        return [("close", i[0], "break-even passed: moved to the wing"), ("open", s, n, -1, e, 1), ("open", -s, far, 1, e, 1)]
    if st and st * (c - K) <= 0:
        i = _held(pos, st, -1); f = [j for j in _held(pos, -st, 1) if L[j]["K"] == x["far"] and j > 3]
        if not D.quoted(st, K, m, e): return None
        x["st"] = 0; _wait(pos, m, True)
        return [("close", j, "NIFTY is back: fly rebuilt") for j in i + f] + [("open", st, K, -1, e, 1)]
    return None


@strat("V454", "Iron fly with 3% wings, moved at the break-evens (Uday Chandra)", "hedged",
       P=dict(expiry="next", maxn=1, vix_max=25.0, loss=46.0, stop=61.0), manage=_fly_shift,
       notes="The day after an expiry is skipped; on the next session at 11:00 next week's call and put at NIFTY's price are sold and a call and a put are bought at the distance that "
             "limits the loss to about 46 points (3% of Rs 1 lakh). If NIFTY stands beyond a break-even at 3 pm, the losing sold option is bought back, the strike just inside the wing is "
             "sold, and a far option is bought on the other side. When NIFTY comes back to the first strike the fly is rebuilt; this can repeat. Stop at a loss of 61 points (4%); "
             "no target; else 3:15 pm of the expiry day. No new trade with India VIX above 25.",
       filled="Taught on the monthly expiry, which is not recorded: next week's options stand in, and the second session of the weekly cycle for the second of the monthly one. The far option is "
              "500 points from NIFTY, as the video only says 'until the line is flat'. Of the two VIX limits named, 25 and 30, the lower is used. The rule of percentages is kept as taught, on Rs 1 "
              "lakh a lot.")
def _(D, Q):
    if P.new_week(D) or _since(D) != 2: return []
    m = T("11:00") - 1; a = _k(D, 1, m, 0, 1)
    if a is None or not D.quoted(-1, a, m, 1): return []
    b = []
    for w in range(100, 501, 50):
        if D.quoted(1, a + w, m, 1) and D.quoted(-1, a - w, m, 1):
            L = [(1, a, -1, 1), (-1, a, -1, 1), (1, a + w, 1, 1), (-1, a - w, 1, 1)]; b.append((abs(w - _net(D, m, L) - Q["loss"]), w, L))
    b = [z for z in b if z[0] == z[0]]
    return [legs_intent(m, min(b)[2], cstop_pts=Q["stop"], carry="expiry", tag=f"iron fly, wings {min(b)[1]}")] if b else []


def _walls(D, m):
    """P.walls at minute m, quicker when asked often"""
    if "a2oi" not in D._oc:
        D._oc["a2oi"] = {s: [(K, E.ffill(o["oi"])) for K in D.strikes() if (o := D.opt(s, K, 0)) is not None] for s in (1, -1)}
    a = D.atm(m); out = []
    for s in (1, -1): v = [(x[m], K) for K, x in D._oc["a2oi"][s] if abs(K - a) <= 500 and x[m] == x[m]]; out.append(max(v)[1] if v else None)
    return out


def _decayed(D, Q, pos, m):
    return "90% decayed" if pos.legs[0]["open"] and pos.price(0, m) <= .1 * pos.legs[0]["in"] else None


@strat("V462-2", "Option sold inside the open-interest walls, with the day's ATR as filter (Dhan Tamil)", "hedged",
       P=dict(maxn=2, t0="09:29", t1="14:00", tx="15:15", leg_stop=.3, hedge=200), manage=_decayed,
       notes="From 9:30, looked at every 15 minutes, while NIFTY stands between the strike with the most open puts and the one with the most open calls: the option at NIFTY's price is sold, the put in "
             "a rising market, the call in a falling one. If NIFTY has already moved a full daily ATR (14) from yesterday's close, the other side is sold instead (back towards the "
             "middle). A further option 200 points out is always bought. Out when the sold price has risen 30%, when 90% of it is gone, or at 3:15 pm. After a 90% decay a new "
             "one is sold at the money.",
       filled="The exact entry is not given: here it is the first look from 9:30 on at which NIFTY is inside the walls, in the direction of the 15-minute average and yesterday's close. The hedge "
              "distance is ours. One lot instead of 0.5% of the capital at risk. The video is listed as option selling; the bought hedge is its own rule.")
def _(D, Q):
    d = D.daily_series(60); A = float(E.atr(d[:, 1], d[:, 2], d[:, 3], 14)[-1]) if len(d) > 20 else NAN; out = []
    for m in range(T("09:30") - 1, T("14:00"), 15):
        if m > D.upto or not np.isfinite(D.Cf[m]): break
        c = float(D.Cf[m]); w, p = _walls(D, m)
        if w is None or p is None or not p < c < w: continue
        s = P.view(D, m); mv = c - D.PC; late = abs(mv) >= A
        if late: s = -1 if mv > 0 else 1
        a = _k(D, -s, m, 0); h = _k(D, -s, m, Q["hedge"], 0, a) if a else None
        if not s or not h or -s * (h - a) <= 0: continue
        out.append(legs_intent(m, [(-s, a, -1), (-s, h, 1)], s=s, all_out=True, tag="against the used-up move" if late else "with the market", **({"after": "90%"} if out else {})))
    return out


def _balance(D, Q, pos, m):
    """the two sold legs are kept at about the same price"""
    c, p = _held(pos, 1, -1), _held(pos, -1, -1); x = pos.x
    if len(c) != 1 or len(p) != 1 or _wait(pos, m) or m >= T("15:00"): return None
    i, j = c[0], p[0]; a, b = pos.price(i, m), pos.price(j, m)
    if not max(a, b) >= 10: return None
    base = x.setdefault("base", pos.legs[i]["in"] + pos.legs[j]["in"]); s = 1 if a >= b else -1; dear, cheap = (i, j) if s > 0 else (j, i); hi, lo = max(a, b), min(a, b); L = pos.legs
    def go(cp, leg, px, why):
        K = D.by_premium(cp, m, px)
        if K is None or K == L[leg]["K"]: return None
        x["base"] = float(P.prem(D, cp, K, m) + (hi if leg == cheap else lo)); _wait(pos, m, True); return [("close", leg, why), ("open", cp, K, -1, 0, 1)]
    if a + b >= (1 + Q["up"]) * base:
        K = D.by_premium(-s, m, hi)
        if K is not None and -s * (K - L[dear]["K"]) >= 0: return go(-s, cheap, hi, "cheaper leg moved closer")      # up to a straddle, never past it
        return go(s, dear, lo, "dearer leg moved away")
    if pos.pnl(m) > 0 and hi >= Q["apart"] * lo: return go(s, dear, lo, "dearer leg moved away")
    return None


@strat("V472", "Strangle by weekday premium, kept in balance (Theta Gainers)", "sell",
       P=dict(maxn=1, tx="15:15", comb_stop=.5, up=.2, apart=2.0), manage=_balance,
       notes="At 9:20 one call and one put of the same price are sold: Rs 120 each on the first session after an expiry, 90 on the second, 60 on the third, 40 after that. When both together "
             "cost 20% more than at the last change, the cheaper one is bought back and a new one is sold at the dearer one's price; once they are a straddle, the dearer one is moved away instead. While "
             "in profit, a leg that costs twice the other is moved away to match it. Everything is closed when half of the premium received is lost, or at 3:15 pm.",
       filled="Weekdays are counted from the expiry, because it has moved from Thursday to Tuesday. The figures for the last two days are garbled in the video (about 20 less than the third day): 40. The "
              "trader keeps the 20% trigger secret and the day's stop is not understandable: 20%, 'twice the other' and half of the premium are ours. Nothing is moved any more once the dearer leg costs less than Rs 10.")
def _(D, Q):
    m = T("09:20") - 1; x = {1: 120.0, 2: 90.0, 3: 60.0}.get(_since(D), 40.0) if not D.is_exp else 40.0; c, p = D.by_premium(1, m, x), D.by_premium(-1, m, x)
    return [legs_intent(m, [(1, c, -1), (-1, p, -1)], tag=f"strangle at Rs {x:.0f} each")] if c and p and c >= p else []


def _rambaan(D, Q, pos, m):
    x, s, v = pos.x, pos.s, pos.pnl(m); b = _held(pos, s, 1); a = _held(pos, s, -1)
    if not b or not a or _wait(pos, m): return None
    L = pos.legs; e = L[b[0]]["e"]
    if x.get("add"):
        x["low"] = min(x.get("low", v), v); return "half of the loss recovered" if v >= .5 * x["low"] else None
    if not x.get("lock") and v >= Q["lock"]:
        K = _k(D, s, m, 0, e, L[a[0]]["K"] - s * 100); x["lock"] = 1
        if K is not None and s * (K - L[b[0]]["K"]) > 0 and K != L[a[0]]["K"]: _wait(pos, m, True); return [("open", s, K, -1, e, 1), ("close", a[0], "profit locked: sold leg closer")]
    if not x.get("lock") and v <= -Q["help"]:
        K = _k(D, s, m, 0, e, round((L[a[0]]["K"] + L[b[0]]["K"]) / 100) * 50.0); x["add"] = 1; x["low"] = v
        if K is not None: _wait(pos, m, True); return [("open", s, K, -1, e, 1)]
    return None


@strat("V478", "Rambaan spread: 150 points out bought, 400 sold (PaisaToBanega)", "hedged",
       P=dict(expiry="next", maxn=1, lock=31.0, help=23.0), manage=_rambaan,
       notes="At 10:00, in the direction of the daily chart, next week's option 150 points out is bought and the one 400 points out is sold: puts when bearish, calls when bullish. Both are moved a strike "
             "at a time until the possible gain is 1.2 to 2 times the risk. Out when NIFTY passes the high (for calls the low) of the time before the entry. At a profit of 31 points the sold leg is moved 100 "
             "points closer, which cuts the risk. At a loss of 23 points one more option between the two is sold, and all is closed when half of that loss is recovered. Else 3:15 pm of the expiry day.",
       filled="The direction was judged by eye: here yesterday's close against its 20-day average. The 'reference candle' is the time from 9:15 to 10:00, at least 40 points away. The lock (3 to 5% of the "
              "capital) is 4% of Rs 50,000, the help for a loss starts at half of the loss the trader took at the stop. The optional extra hedge is left out.")
def _(D, Q):
    m = T("10:00") - 1; s = P.day_view(D); c = float(D.Cf[m]); b = []
    if not s: return []
    hi, lo = P.so_far(D, m)
    for q, sh in enumerate((0, 50, -50, 100, -100, 150)):
        a, z = _k(D, s, m, 150 + sh, 1), _k(D, s, m, 400 + sh, 1)
        if a is None or z is None or s * (z - a) < 200: continue
        d = -_net(D, m, [(s, a, 1, 1), (s, z, -1, 1)]); r = (abs(z - a) - d) / d if d > 0 else NAN
        if r == r: b.append((0 if 1.2 <= r <= 2 else min(abs(r - 1.2), abs(r - 2)), q, a, z))
    if not b: return []
    _, _, a, z = min(b); st = P.stop_by(D, s, m, lo if s > 0 else hi, least=40, most=400)
    return [legs_intent(m, [(s, a, 1), (s, z, -1)], s=s, dir=s, istop=st, ref=c, carry="expiry", tag="call spread" if s > 0 else "put spread")]


@strat("V479-1", "20-delta iron condor, only for a credit of 40 (Satpal Sehrawat)", "hedged",
       P=dict(days="no_exp", maxn=1, delta=.20, wide=200, least=40.0),
       notes="At 9:30 this week's call and put with a delta of 0.20 are sold and options 200 points further out are bought on both sides. The trade is only taken when at least 40 points come in "
             "(0.20 x 200); otherwise there is no trade that day. It is held to 3:15 pm of the expiry day. No stop: the bought options limit the loss.",
       filled="Expiry, time and exit are not stated: this week's options, 9:30, held to the expiry, one position at a time. The 40 points are asked of the whole position, both sides together.")
def _(D, Q):
    m = T("09:30") - 1; c, p = by_delta(D, 1, m, Q["delta"]), by_delta(D, -1, m, Q["delta"])
    if c is None or p is None or c <= p: return []
    a, b = _k(D, 1, m, Q["wide"], 0, c), _k(D, -1, m, Q["wide"], 0, p); L = [(1, c, -1, 0), (-1, p, -1, 0), (1, a, 1, 0), (-1, b, 1, 0)]
    return [legs_intent(m, L, carry="expiry", tag="20-delta condor")] if a - c >= 150 and p - b >= 150 and _net(D, m, L) >= Q["least"] else []


def _delta15(D, Q, pos, m):
    if _wait(pos, m): return None
    out, L = [], pos.legs
    for i, x in enumerate(L):
        if x["open"] and x["side"] < 0 and pos.price(i, m) >= 2 * x["in"] and T("09:20") <= m < T("15:10"):
            K = by_delta(D, x["cp"], m, Q["delta"], x["e"]); out.append(("close", i, "doubled: moved out"))
            if K is not None and x["cp"] * (K - x["K"]) > 0: out.append(("open", x["cp"], K, -1, x["e"], 1))
        elif x["open"] and x["side"] > 0 and x["e"] == 0 and D.is_exp and m >= T("15:00") - 1 and any(y["open"] and y["side"] < 0 and y["e"] == 1 for y in L):
            K = D.by_premium(x["cp"], m, Q["hedge"], 1); out.append(("close", i, "hedge rolled"))
            if K is not None: out.append(("open", x["cp"], K, 1, 1, 1))
    if out: _wait(pos, m, True)
    return out or None


@strat("V479-2", "15-delta strangle of the later expiry, hedged with this week's Rs 12 options (Satpal Sehrawat)", "hedged",
       P=dict(expiry="next", maxn=1, delta=.15, hedge=12.0), manage=_delta15,
       notes="On the first morning of a new weekly cycle at 9:30 next week's call and put with a delta of 0.15 are sold, and this week's call and put costing about Rs 12 each are bought as a hedge. A sold "
             "option whose price has doubled is bought back and a new 15-delta one is sold further out. At 3 pm of this week's expiry the hedges are bought anew in the next one. Held to 3:15 "
             "pm of the sold options' expiry. No stop loss, as the trader says: hedge and adjustment replace it.",
       filled="Taught with next month's options and a weekly hedge; next week's stand in for the month. The trader says that adjustments are a must but names none: moving a doubled leg out is "
              "ours, as are the entry time and the exit.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; c, p = by_delta(D, 1, m, Q["delta"], 1), by_delta(D, -1, m, Q["delta"], 1); a, b = D.by_premium(1, m, Q["hedge"]), D.by_premium(-1, m, Q["hedge"])
    return [legs_intent(m, [(1, c, -1, 1), (-1, p, -1, 1), (1, a, 1, 0), (-1, b, 1, 0)], carry="expiry", tag="15-delta strangle")] if None not in (c, p, a, b) and p < c else []


def _leap_ema(D, Q, pos, m):
    if m in (119, 239, 359) and _ema_side(D, m) == -pos.s: return "opposite cross"
    return _roll_hedge(D, pos, m)


@strat("V480", "2-hour crossover: far option sold, nearer one as hedge (IBBM Academy)", "hedged",
       P=dict(expiry="next", maxn=2, prem=140.0, lo=100.0, hi=180.0, hedge=20.0, most=300), manage=_leap_ema,
       notes="Looked at only at 11:15, 1:15 and 3:15. When NIFTY's 2-hour close crosses above its 20 EMA, next week's put at a round hundred costing nearest Rs 140 (100 to 180) is sold; when it crosses "
             "below, the call. In the same minute this week's option of the same kind costing about Rs 20 is bought, never more than 300 points beyond the sold strike. Held until the opposite cross, which "
             "opens the other side, or to 3:15 pm of the expiry day. No stop, as taught. The hedge is renewed at 3 pm on its own expiry day.",
       filled="The second line of the cross cannot be understood in the video: the 20 EMA stands in. Selling puts on an up cross is named as an example, the mirror and the exit at the opposite cross are ours. "
              "Quarterly options of Rs 350 with a monthly Rs 50 hedge within 700 points become next week's and this week's, scaled with the time. Only NIFTY is played.")
def _(D, Q):
    H = P.hist(D, 120, 30); e = H.ind("ema", 20); out = []
    for i in H.today("11:14", "15:14"):
        s = P.cross(H.c, e, i); m = int(H.m[i])
        if not s: continue
        r = _leap(D, s, m, Q["prem"], 0, Q["lo"], Q["hi"])
        if r is None: continue
        cp, K, x = r; h = [(abs(P.prem(D, cp, k, m, x) - Q["hedge"]), k) for k in range(K + cp * 50, K + cp * (Q["most"] + 50), cp * 50) if D.quoted(cp, k, m, x)]
        if h: out.append(legs_intent(m, [(cp, K, -1, 1), (cp, min(h)[1], 1, x)], s=s, carry="expiry", tag="puts sold, up cross" if s > 0 else "calls sold, down cross"))
    return out


def _iv_jump(D, Q, pos, m):
    v = float(D.vix[m]); a = pos.x.setdefault("v", v)
    if a != a: pos.x["v"] = v
    return "volatility has jumped" if m == T("15:00") - 1 and v >= (1 + Q["jump"]) * a else None


@strat("V488", "Call and put bought while volatility is low (Keshav Jindal)", "buy",
       P=dict(expiry="next", maxn=1, delta=.25, share=25, jump=.15), manage=_iv_jump,
       notes="On the first morning of a new weekly cycle at 9:30, only when India VIX is in the lowest quarter of its last year, next week's call and put with a delta of 0.25 are bought. Each "
             "afternoon at 3 pm VIX is looked at: once it is 15% higher than at the entry both are sold. Otherwise they are held through quiet days until 3:15 pm of the day before the expiry. No stop, as none is "
             "taught.",
       filled="Taught on a single share with low volatility and at least 25 days to the expiry; only NIFTY options of two weeks are recorded, so NIFTY's next week and India VIX stand in. The trader's 'low' and 'spike' "
              "are not numbers: the lowest quarter and 15% (3 points on a volatility of about 20) are ours. With VIX not low it does not trade for weeks.")
def _(D, Q):
    if not P.new_week(D) or D.vx is None: return []
    m = T("09:30") - 1; y = D.vx.daily_series(250)[:, 3]; y = y[np.isfinite(y)]
    if len(y) < 60 or not D.vix[m] <= np.percentile(y, Q["share"]): return []
    c, p = by_delta(D, 1, m, Q["delta"], 1), by_delta(D, -1, m, Q["delta"], 1)
    return [legs_intent(m, [(1, c, 1), (-1, p, 1)], carry=max(_left(D, 1) - 1, 1), tag="low volatility")] if c and p else []


@strat("V490-8", "Weekend strangle outside the daily candle (Hitesh Nanwani)", "hedged",
       P=dict(maxn=1, hedge=200),
       notes="On the last session before a weekend at 3:15 pm the call just above the day's high and the put just below the day's low are sold, and options 200 points further out are bought. All is closed "
             "at 3:15 pm of the next session (Monday), as the trader expects the profit by Monday's close, not in the morning. No stop: the bought options limit the loss.",
       filled="The strikes 22,600 and 22,200 were the high and low of that day's candle. Entry time and exit time are ours, and this week's expiry (next week's if today is the expiry). Long breaks "
              "count as weekends too. The trader's warning not to sell a straddle at a high VIX is kept: it is always a strangle.")
def _(D, Q):
    if not _weekend(D): return []
    m = T("15:15") - 1; e = 1 if D.is_exp else 0; hi, lo = P.so_far(D, m); c, p = P.strike(D, 1, m, 0, e, px=np.ceil(hi / 50) * 50), P.strike(D, -1, m, 0, e, px=np.floor(lo / 50) * 50)
    if c is None or p is None or c <= p: return []
    a, b = _k(D, 1, m, Q["hedge"], e, c), _k(D, -1, m, Q["hedge"], e, p)
    return [legs_intent(m, [(1, c, -1, e), (-1, p, -1, e), (1, a, 1, e), (-1, b, 1, e)], carry=1, tag="weekend strangle")] if a > c and b < p else []


@strat("V492", "Set-and-forget short strangle (The Option School)", "sell",
       P=dict(expiry="next", maxn=1, far=500),
       notes="On the first morning of a new weekly cycle at 9:30 two lots of next week's put and two lots of the call, both 500 points from NIFTY, are sold. Nothing is done after that: no stop, no target, no "
             "adjustment. They are bought back at 3:15 pm of the expiry day. The loss is not limited, as the trader admits.",
       filled="Taught in January with the December expiry (a put 2,500 and a call 4,500 points away). A year is not recorded; for next week's options these distances shrink to about 480 and 860 points, and "
              "500 is the farthest strike we have, so the call is nearer than taught. The trader left open whether to book earlier: here it is held to the end.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; c, p = _k(D, 1, m, Q["far"], 1), _k(D, -1, m, Q["far"], 1)
    return [legs_intent(m, [(1, c, -1, 1, 2), (-1, p, -1, 1, 2)], carry="expiry", tag="set and forget")] if c and p and p < c else []


@strat("V498", "Two-sided crippled butterfly from 3:15 pm before the expiry (IBBM Academy)", "hedged",
       P=dict(days="before_exp_only", maxn=1),
       notes="At 3:15 pm of the day before the expiry: the call at NIFTY's price is bought, two calls 100 points higher are sold and one call 150 points above those is bought; the same with puts below. When India VIX is 13 "
             "or more the first gap is 150 and the second 200 points. No stop: the largest loss is fixed at the entry. On the expiry day at 3:15 pm everything is closed, whatever it shows.",
       filled="The video names 3:15 pm and also shows a booking at 9:45 on the expiry day: the stated 3:15 pm is played. For the VIX limit the corrected figure (13) is used, for the wide version the smaller second gap "
              "(200). The strike of the last put follows from the 150-point rule.")
def _(D, Q):
    m = T("15:15") - 1; a = _k(D, 1, m, 0)
    if a is None or not D.quoted(-1, a, m): return []
    g, h = (100, 250) if D.vix[m] < 13 else (150, 350); c, d, p, q = _k(D, 1, m, g, 0, a), _k(D, 1, m, h, 0, a), _k(D, -1, m, g, 0, a), _k(D, -1, m, h, 0, a)
    return [legs_intent(m, [(1, a, 1), (1, c, -1, 0, 2), (1, d, 1), (-1, a, 1), (-1, p, -1, 0, 2), (-1, q, 1)], carry="expiry", tag="crippled butterfly")] if q < p < a < c < d else []


def _push_trail(D, Q, pos, m):
    x, g = pos.x, pos.legs[0]; px = pos.price(0, m); r = x.setdefault("r", max(pos._p["it"]["lstops"][0] - g["in"], 1.0)); st = x.get("st"); H = P.opt_chart(D, g["cp"], g["K"], 0, 3, 0)
    if pos.pnl(m) >= Q["goal"]: return "target"
    if (m + 1) % 3 == 0 and st is not None and H is not None:
        i = P.at(H, m)
        if i > H.off and H.l[i] < H.l[i - 1]: st = x["st"] = min(st, float(H.h[i]))
    if st is None and g["in"] - px >= 2 * r: st = x["st"] = g["in"]
    if st is not None and px >= st: return "trailing stop"
    if not x.get("two") and g["in"] - px >= r: x["two"] = 1; return [("open", g["cp"], g["K"], -1, 0, 1)]
    return None


@strat("V501", "Premium sold after a failed push over the line (Trading Believer)", "sell",
       P=dict(maxn=3, t0="09:20", t1="14:45", tx="15:15", goal=61.5, calm=25.0), manage=_push_trail,
       notes="3-minute chart of the at-the-money put or call, in a calm market: its price trades over its last high of the day and the same candle closes back under it. One lot is sold there, stop just over that candle's high. "
             "When the price has fallen by as much as the risk, a second lot is sold; at twice the risk the stop goes to cost. From then on, each time a candle breaks the low before it, the stop is pulled "
             "down to that candle's high. Target: Rs 4,000 on the two lots together. At most three trades a day, out at 3:15 pm.",
       filled="The marked line was never explained: here it is the option's last turning point of the day. 'Calm' means an ADX (14) under 25 on 5-minute NIFTY. The chart, the stop and the hours are not stated. Trades on Sensex cannot be "
              "played, as it is not recorded.")
def _(D, Q):
    N = P.hist(D, 5); ad = N.ind("adx", 14); ad = ad[0] if isinstance(ad, tuple) else ad; out = []
    for m in range(T("09:30") - 1, min(T("14:45"), D.upto) + 1, 3):
        i = P.at(N, m)
        if not ad[i] < Q["calm"]: continue
        for s in (1, -1):
            K = D.atm(m); H = P.opt_chart(D, s, K, 0, 3, 0)
            if H is None: continue
            j = P.at(H, m)
            if j < H.off or H.m[j] != m or P.sweep(H, j, -1, 2, True) is None: continue
            out.append(legs_intent(m, [(s, K, -1)], s=-s, lstops=[round(max(float(H.h[j]) + .5, float(H.c[j]) + 2), 2)], tag="call: push failed" if s > 0 else "put: push failed"))
    return out


def _roll_far(D, Q, pos, m):
    if _wait(pos, m) or not pos.ref: return None
    x, c = pos.x, float(D.Cf[m])
    for i, g in enumerate(pos.legs):
        if g["open"] and g["side"] < 0 and g["cp"] * (c - x.get("ref", pos.ref)) >= Q["near"] * g["cp"] * (g["K"] - x.get("ref", pos.ref)) > 0 and T("09:20") <= m < T("15:10"):
            K = _k(D, g["cp"], m, 500, g["e"])
            if K is None or g["cp"] * (K - g["K"]) < 50: continue
            x["ref"] = c; _wait(pos, m, True); return [("close", i, "NIFTY came near: moved out"), ("open", g["cp"], K, -1, g["e"], g["lots"])]
    return None


@strat("V502", "Far strangle sold when VIX has jumped after a fall (The Option School Hindi)", "sell",
       P=dict(expiry="next", maxn=1, far=500, up=1.15, fall=.985, book=.15, near=.6), manage=_roll_far,
       notes="At 3:15 pm, when NIFTY has fallen at least 1.5% in five sessions and India VIX is 15% above its average of 20 days, two lots of next week's put and two lots of the call, both 500 points away, are sold. Closed when "
             "15% of the premium is earned, else at 3:15 pm of the expiry day. When NIFTY has gone 60% of the way to a sold strike, that option is bought back and sold again 500 points from the price. "
             "No stop, as taught. It is a rare trade: only after sharp falls.",
       filled="Taught with December options in March (a put 3,500 points below, a call 4,500 above); the recorder ends about 500 points away. How high VIX must be is not said: the two limits are ours. The profit is what the trader "
              "had after a month, Rs 11,000 of Rs 75,000 received. They say where they would adjust, but not how: moving the option out is ours.")
def _(D, Q):
    m = T("15:15") - 1; c = float(D.Cf[m]); d = D.daily_series(5)
    if len(d) < 5 or not c <= Q["fall"] * d[0, 3] or not D.vix[m] >= Q["up"] * _vix(D)[1]: return []
    a, b = _k(D, 1, m, Q["far"], 1), _k(D, -1, m, Q["far"], 1)
    return [legs_intent(m, [(1, a, -1, 1, 2), (-1, b, -1, 1, 2)], comb_tgt=Q["book"], ref=c, carry="expiry", tag="high VIX strangle")] if a and b and b < a else []


@strat("V503-2", "Debit spread in the direction of the data (Nitin Murarka)", "hedged",
       P=dict(maxn=1, stop=21.0),
       notes="From 10:15, looked at every 15 minutes to 2:00 pm. More puts than calls written since the open around NIFTY's price, more NIFTY shares up than down, most of the key sectors up and NIFTY above its day average: the call at "
             "NIFTY's price is bought and the call costing about 70% of it is sold. Everything the other way round: the same with puts. Stop 21 points of the position (2.5% of the margin), target twice that or 80% of the most "
             "it can make. It may stay overnight: out at 3:15 pm of the next session.",
       filled="The data checklist is the trader's own from the same video. Target and exit are not stated: twice the risk and one night are ours. The sold strike follows the example of 100 bought and 70 sold; the margin is their Rs 50,000 to "
              "60,000 a lot. Breadth is that of the 50 NIFTY shares. Next week's options on the expiry day and the day before.")
def _(D, Q):
    for m in range(T("10:15") - 1, T("14:00"), 15):
        if m > D.upto: break
        c = float(D.Cf[m]); a, b = oi_change(D, m, D.atm(m), 4); u, d = D.breadth(m); sec = D.sectors(m); k = [sec[x] for x in ("bank", "oil", "it", "fmcg") if x in sec]
        if not k: continue
        up = sum(x > 0 for x in k); dn = sum(x < 0 for x in k); v = D.vwap(m); s = 1 if b > a and u > d and up > dn and c > v else -1 if b < a and u < d and up < dn and c < v else 0
        if not s: continue
        e = 1 if _left(D) < 2 else 0; K = _k(D, s, m, 0, e)
        if K is None: continue
        p = P.prem(D, s, K, m, e); z = [(abs(P.prem(D, s, K + s * w, m, e) - .7 * p), w) for w in range(50, 301, 50) if D.quoted(s, K + s * w, m, e)]
        if not z: continue
        w = min(z)[1]; most = w - (p - P.prem(D, s, K + s * w, m, e))
        if most > 5: return [legs_intent(m, [(s, K, 1, e), (s, K + s * w, -1, e)], s=s, cstop_pts=Q["stop"], ctgt_pts=min(2 * Q["stop"], .8 * most), carry=1, tag="call spread" if s > 0 else "put spread")]
    return []


# ------------------------------------------------------------------------------------------------------ positions of calls, ladders, flies
@strat("V517", "1-2-3-4 lot ladder on both sides (Sttrategy Adda)", "hedged",
       P=dict(expiry="next", maxn=1, stop=60.0, tgt=234.0),
       notes="On the first session of a new weekly cycle at 11:00, next week's options, on the call side and the put side alike: buy 1 lot 100 points out, sell 2 at 150, buy 3 at 250 and sell 4 at 400 points. "
             "All is closed at a loss of 60 points (1% of the margin) or a profit of 234 points (3.9%), else at 3:15 pm of the expiry day. If it has already been closed by then, the same set-up is built again at 11:00 on the "
             "second or third session. No other adjustment.",
       filled="Taught on the monthly series with 150, 200, 400 and 600 points; for next week's options the distances and the rupee figures are two thirds of that. The 1% is measured on the margin the trader names "
              "(Rs 4.5 lakh, lot of 50), the profit is where they booked. The optional extra purchase in the last week, which locks the trade, is left out.")
def _(D, Q):
    if not P.new_week(D) and _since(D) > 3: return []
    m = T("11:00") - 1; L = []
    for s in (1, -1):
        k = [_k(D, s, m, x, 1) for x in (100, 150, 250, 400)]
        if None in k or len(set(k)) < 4: return []
        L += [(s, k[0], 1, 1, 1), (s, k[1], -1, 1, 2), (s, k[2], 1, 1, 3), (s, k[3], -1, 1, 4)]
    return [legs_intent(m, L, cstop_pts=Q["stop"], ctgt_pts=Q["tgt"], carry="expiry", tag="1-2-3-4 ladder")]


@strat("V528", "Future against an at-the-money call and put (Uday Trader; the trader advises against it)", "hedged",
       P=dict(expiry="next", maxn=1, away=200),
       notes="On the first morning of a new weekly cycle at 9:30 three things that cancel each other are taken in next week's expiry: a NIFTY future sold, the call at NIFTY's price bought and the put sold, or all "
             "of it the other way round, whichever is priced better at that minute. Held to 3:15 pm of the expiry day. Only small price differences can be earned. The trader tested it and advises against it; "
             "here it runs as a record.",
       filled="Futures are not recorded: the call and put 200 points higher, one sold and one bought, behave exactly like one. No condition for the entry is given, so it is opened in every cycle. No stop is "
              "needed: the legs cancel out. Charges and the difference between buying and selling prices will usually cost more than it earns.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; a = _k(D, 1, m, 0, 1); b = _k(D, 1, m, Q["away"], 1, a) if a else None
    if b is None or b <= a or not (D.quoted(-1, a, m, 1) and D.quoted(-1, b, m, 1)): return []
    L = [(1, a, 1), (-1, a, -1), (1, b, -1), (-1, b, 1)]; w = b - a + _net(D, m, [g + (1,) for g in L]); s = 1 if w >= 0 else -1
    return [legs_intent(m, [(c, K, s * z) for c, K, z in L], carry="expiry", tag="future sold, call bought, put sold" if s > 0 else "future bought, call sold, put bought")]


def _ratio_puts(D, Q, pos, m):
    x, L = pos.x, pos.legs
    if _wait(pos, m): return None
    near = [i for i in _held(pos, -1, 1) if i > 0 and L[i]["e"] == 0]
    if D.is_exp and near and L[0]["e"] == 1 and m >= T("15:00") - 1:
        if pos.pnl(m) > 0: return "in profit at half time"
        K = L[near[0]]["K"]; _wait(pos, m, True); return [("close", near[0], "protection rolled")] + ([("open", -1, K, 1, 1, 3)] if D.quoted(-1, K, m, 1) else [])
    if L[1]["open"] and D.Cf[m] <= L[1]["K"] + Q["near"]: return [("close", 1, "NIFTY came near: 1 : 2 now")]
    return None


@strat("V529", "One put bought, four sold lower, protected further down (The Option School)", "hedged",
       P=dict(expiry="next", maxn=1, near=50, far=1.2), manage=_ratio_puts,
       notes="On the first morning of a new weekly cycle at 9:30 next week's put 200 points below NIFTY is bought, four puts 400 points below are sold, and three of this week's puts 500 points below are bought as protection. "
             "Only when the break-even lies at least 1.2 times as far away as the sold strike. When NIFTY comes within 50 points of the sold strike, two of the four are bought back (1 : 2). Closed when 95% of the premium received "
             "is earned, at 3 pm of this week's expiry if in profit, else at 3:15 pm of the sold puts' expiry; the protection is then renewed.",
       filled="Taught on the monthly expiry with puts 1,000, 2,000 and 2,500 points below; the recorder ends at 500, so everything is a fifth of that. The adjustment point is not named: 50 points and the taught change to 1 : 2 "
              "are used. The protection was named once as weekly, once as monthly: the weekly one is played. 'Leave by the middle of the month if in profit' became this week's expiry day.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; a, b, h = _k(D, -1, m, 200, 1), _k(D, -1, m, 400, 1), _k(D, -1, m, 500, 0)
    if None in (a, b, h) or not h < b < a: return []
    cr = _net(D, m, [(-1, a, 1, 1), (-1, b, -1, 1, 4)]); be = b - (a - b + cr) / 3; L = [(-1, a, 1, 1), (-1, b, -1, 1, 2), (-1, b, -1, 1, 2), (-1, h, 1, 0, 3)]; net = _net(D, m, L); c = float(D.Cf[m])
    return [legs_intent(m, L, ctgt_pts=.95 * net, carry="expiry", tag="1 : 4 puts")] if c - be >= Q["far"] * (c - b) and net >= 10 else []


def _middle(D, Q, pos, m):
    return "NIFTY in the middle of the fly" if D.is_exp and m >= T("09:20") and abs(D.Cf[m] - pos.legs[8]["K"]) <= Q["mid"] else None


@strat("V531", "Double plateau plus iron fly, no adjustment (Uday Trader)", "hedged",
       P=dict(maxn=1, mid=25.0, wing=200), manage=_middle,
       notes="Three sessions before the expiry at 9:46, this week's options: on each side one bought 150 points from NIFTY's price, one sold at 250, one sold at 400 and one bought at 500 points; plus an iron fly at the money "
             "with wings 200 points away. Nothing is changed. If on the expiry day NIFTY stands within 25 points of the middle of the fly, at any time, everything is closed; otherwise at 3:15 pm, with "
             "whatever loss it shows. No stop: the structure fixes the loss.",
       filled="Taught at 200, 400, 600 and 800 points; only about 500 points are recorded, so the strikes are closer together in nearly the same proportion. The day (the example started on Monday for a Thursday expiry), "
              "the wings of the fly and the 25 points for 'the middle' are ours.")
def _(D, Q):
    if D.dte != 3: return []
    m = T("09:46") - 1; a = _k(D, 1, m, 0); L = []
    if a is None or not D.quoted(-1, a, m): return []
    for s in (1, -1):
        k = [_k(D, s, m, x, 0, a) for x in (150, 250, 400, 500)]
        if None in k or len(set(k)) < 4: return []
        L += [(s, K, z) for K, z in zip(k, (1, -1, -1, 1))]
    c, p = _k(D, 1, m, Q["wing"], 0, a), _k(D, -1, m, Q["wing"], 0, a)
    return [legs_intent(m, L + [(1, a, -1), (-1, a, -1), (1, c, 1), (-1, p, 1)], carry="expiry", tag="double plateau and fly")]


@strat("V534", "2 pm on expiry day: 2 calls bought, 1 and 4 sold higher (Option Seekho Academy)", "hedged",
       P=dict(days="exp_only", expiry="next", maxn=1, stop=108.0),
       notes="On the weekly expiry day at 2:00 pm, in next week's options: two calls at NIFTY's price are bought, one call 100 points higher and four calls 300 points higher are sold. Everything is closed at a loss of 108 points "
             "(2% of the margin), else at 3:15 pm of the day before the next expiry. No target and no adjustment. A strong rise is the danger: three of the sold calls are not covered.",
       filled="The video's examples and its spoken rule disagree on the expiries, and the 100-point call was sold one week later than the others. Only this week's and next week's options are recorded, so on the expiry day all "
              "legs are next week's. The 2% is measured on Rs 3.5 lakh, a margin another trader names for three uncovered lots. Closing only three of the four sold lots is the trader's alternative and is not played.")
def _(D, Q):
    m = T("14:00") - 1; k = [_k(D, 1, m, 0, 1)]
    if k[0] is None: return []
    k += [_k(D, 1, m, x, 1, k[0]) for x in (100, 300)]
    return [legs_intent(m, [(1, k[0], 1, 1, 2), (1, k[1], -1, 1, 1), (1, k[2], -1, 1, 4)], cstop_pts=Q["stop"], carry=max(_left(D, 1) - 1, 1), tag="2-1-4 calls")] if k[0] < k[1] < k[2] else []


def _r132(D, m, base, most=None, step=100):
    """next week's calls base + 200 / 400 / 600 in the ratio 1 : -3 : 2; when 600 points are not recorded all three come nearer by whole steps, the gaps stay.
    most: a credit above it moves them further out as far as there are strikes -> legs or None"""
    S = {x: [int(base) + g + x for g in (200, 400, 600)] for x in range(-400, 401, step)}; S = {x: k for x, k in S.items() if all(D.quoted(1, K, m, 1) for K in k)}; ok = [x for x in S if x <= 0]
    if not ok: return None
    L = lambda x: [(1, S[x][0], 1, 1, 1), (1, S[x][1], -1, 1, 3), (1, S[x][2], 1, 1, 2)]; x = max(ok)
    while most is not None and _net(D, m, L(x)) > most and x + step in S: x += step
    return L(x)


def _to_friday(D):
    """sessions to the last session of this calendar week"""
    d = date.fromisoformat(D.d); f = d + timedelta(days=4 - d.weekday())
    while f > d and not E.trading_day(f): f -= timedelta(days=1)
    return E.sessions_to(D.d, f.isoformat())


def _quiet_week(D):
    """False in the week of the yearly budget (1 February), the one event we know beforehand"""
    d = date.fromisoformat(D.d); return not d <= date(d.year, 2, 1) <= d + timedelta(days=6)


@strat("V542-1", "Weekly 1-3-2 call ratio, Monday to Friday (Kundan Prajapati, Motilal Oswal video)", "hedged",
       P=dict(expiry="next", maxn=1, goal=19.0, credit=11.5, debit=13.5),
       notes="Every Monday at 9:45, in the expiry of the following week, counted from the round hundred nearest to NIFTY: buy 1 call 200 points higher, sell 3 calls at 400, buy 2 calls at 600. If more than 11.5 points come in (0.6% of the "
             "capital) all strikes are moved further out; if 13.5 points or more must be paid (0.7%) there is no trade. Out at a profit or a loss of 19 points (1%), else on Friday at 3:00 pm. No adjustment, no second "
             "trade in the week, none in the budget week.",
       filled="The percentages are taken on Rs 1.25 lakh a set, from the trader's 8 sets on Rs 10 lakh. The recorder ends about 500 points from NIFTY: then all three strikes come 100 points nearer, with the same gaps, and cannot "
              "always be moved out when the credit is high. Weeks of elections and big company results cannot be left out, as we have no such calendar.")
def _(D, Q):
    if D.wd != 0 or not _quiet_week(D): return []
    m = T("09:45") - 1; L = _r132(D, m, round(D.Cf[m] / 100) * 100, Q["credit"])
    if L is None or not _net(D, m, L) > -Q["debit"]: return []
    return [legs_intent(m, L, cstop_pts=Q["goal"], ctgt_pts=Q["goal"], carry=_to_friday(D), x_next="15:00", tag="1-3-2 calls")]


@strat("V542-2", "The longer 1-3-2 call ratio, held about a week (Kundan Prajapati)", "hedged",
       P=dict(expiry="next", maxn=1, goal=19.0),
       notes="On the first morning of a new weekly cycle at 9:45, next week's options, counted from the round hundred nearest to NIFTY: buy 1 call 200 points higher, sell 3 calls at 400, buy 2 calls at 600. Closed at a "
             "profit of 19 points, else after five sessions at 3:15 pm. No adjustment and no stop: the bought calls limit the loss.",
       filled="Only the result of this monthly version is shown: three legs, no adjustment, 1.5% in 10 to 12 days. The strikes of the trader's weekly version stand in, next week's options replace the monthly ones, the 1.5% on Rs 1.25 lakh is "
              "shrunk to two thirds and the holding time to five sessions. Where 600 points are not recorded the three strikes come nearer, with the same gaps. Entry day and time are ours.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:45") - 1; L = _r132(D, m, round(D.Cf[m] / 100) * 100)
    return [legs_intent(m, L, ctgt_pts=Q["goal"], carry=5, tag="1-3-2 calls, longer")] if L else []


def _rally(D, Q, pos, m): return "NIFTY rose 400 points" if D.Cf[m] >= pos.ref + Q["rally"] else None


@strat("V576", "Weekly 1-3-2 call ratio with the 400-point rally exit (Kundan Prajapati, Upsurge Club video)", "hedged",
       P=dict(expiry="next", maxn=1, goal=15.0, rally=400.0), manage=_rally,
       notes="Every Monday at 9:45, in the expiry of the following week, counted from the nearest step of 200 points (25,557 gives 25,600): buy 1 call 200 points higher, sell 3 calls at 400, buy 2 calls at 600. Out at a profit or a loss "
             "of 15 points (1%), when NIFTY has risen 400 points since the entry, or on Friday at 3:15 pm. Nothing is done in between; no trade in the budget week.",
       filled="What the 1% is measured on is not said: the Rs 1 lakh of the trader's test. The recorder ends about 500 points from NIFTY: then all three strikes come nearer in steps of 100, with the same gaps. Election weeks and "
              "central bank meetings cannot be left out, as we have no such calendar.")
def _(D, Q):
    if D.wd != 0 or not _quiet_week(D): return []
    m = T("09:45") - 1; L = _r132(D, m, round(D.Cf[m] / 200) * 200)
    return [legs_intent(m, L, ref=float(D.Cf[m]), cstop_pts=Q["goal"], ctgt_pts=Q["goal"], carry=_to_friday(D), tag="1-3-2 calls")] if L else []


@strat("V544", "Friday close: the dearer at-the-money side, four legs to the expiry (Trade with PS)", "hedged",
       P=dict(maxn=1, apart=.10, goal=23.0),
       notes="On the last session before the weekend, from 3:25 pm on, the at-the-money call and put are compared. On the side that costs at least 10% more: buy the at-the-money option, sell one 200 points out, sell one 300 "
             "points out and buy one 500 points out. If both cost about the same, the trader waits up to five minutes and then skips the week. Out at a profit or a loss of 23 points (Rs 1,500, 2% of the capital), else at 3:00 pm of the "
             "expiry day.",
       filled="'About equal' was shown as 140 against 151 and 137 against 136: under 10% apart. The trader acts at 3:30 to 3:35 pm; our prices end at 3:30, so it is done five minutes earlier. Of the two target ranges the "
              "lower one, Rs 1,500 on a lot of 65, is used; the version for several lots is not played.")
def _(D, Q):
    if not _weekend(D): return []
    e = 1 if D.is_exp else 0
    for m in range(T("15:25") - 1, T("15:29")):
        if m > D.upto: break
        a = _k(D, 1, m, 0, e)
        if a is None or not D.quoted(-1, a, m, e): continue
        x, y = P.prem(D, 1, a, m, e), P.prem(D, -1, a, m, e)
        if not max(x, y) >= (1 + Q["apart"]) * min(x, y): continue
        s = 1 if x > y else -1; k = [a] + [_k(D, s, m, z, e, a) for z in (200, 300, 500)]
        if None in k or len(set(k)) < 4: return []
        return [legs_intent(m, [(s, K, z, e) for K, z in zip(k, (1, -1, -1, 1))], cstop_pts=Q["goal"], ctgt_pts=Q["goal"], dir=s, carry="expiry", x_next="15:00", tag="calls dearer" if s > 0 else "puts dearer")]
    return []


@strat("V549-1", "Future plus two bought puts, the leg for big moves (Stockan; Bank Nifty rule on NIFTY)", "hedged",
       P=dict(expiry="next", maxn=1, away=350, goal=55.0),
       notes="On the first morning of a new weekly cycle at 9:30: a NIFTY future is bought together with one put 350 points in the money and one put 350 points out of the money, one lot each, all of next week. It earns when the market "
             "moves far either way. Everything is closed at a profit of 55 points or a loss of 55 points, else at 3:15 pm of the expiry day.",
       filled="Taught on Bank Nifty's monthly expiry, 1,000 points each way, from the first Monday of the month: on NIFTY and next week's options that is about 350 points. The future is replaced by a bought call and a sold put at NIFTY's price, "
              "which behave like one. The Rs 5,000 for profit and loss on 30 units are 167 Bank Nifty points, about 55 here; the loss figure is taken as a hard stop.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; a = _k(D, 1, m, 0, 1)
    if a is None or not D.quoted(-1, a, m, 1): return []
    u, d = _k(D, -1, m, -Q["away"], 1, a), _k(D, -1, m, Q["away"], 1, a)
    return [legs_intent(m, [(1, a, 1), (-1, a, -1), (-1, u, 1), (-1, d, 1)], cstop_pts=Q["goal"], ctgt_pts=Q["goal"], carry="expiry", tag="future and two puts")] if d < a < u else []


@strat("V549-2", "Wide iron condor, the leg for quiet markets (Stockan; Bank Nifty rule on NIFTY)", "hedged",
       P=dict(expiry="next", maxn=1),
       notes="On the first morning of a new weekly cycle at 9:30 next week's call and put 150 points from NIFTY's price are sold and the call and put 350 points away are bought, one lot each. It is held to 3:15 pm of the expiry day. No stop "
             "and no target, as in the video: the bought options limit the loss.",
       filled="Taught on Bank Nifty's monthly expiry with 500 points sold and 1,000 bought, from the first Monday of the month: on NIFTY and next week's options that is about 150 and 350 points. The trader holds it together with the "
              "future-and-puts leg (V549-1), which is a paper account of its own here.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; a = _k(D, 1, m, 0, 1)
    if a is None: return []
    c, p, u, d = _k(D, 1, m, 150, 1, a), _k(D, -1, m, 150, 1, a), _k(D, 1, m, 350, 1, a), _k(D, -1, m, 350, 1, a)
    return [legs_intent(m, [(1, c, -1), (-1, p, -1), (1, u, 1), (-1, d, 1)], carry="expiry", tag="wide condor")] if None not in (c, p, u, d) and d < p < c < u else []


@strat("V554", "Friday 3:16 pm call ratio 1-2-1 (Kundan, Market Pulse App)", "hedged",
       P=dict(expiry="next", maxn=1, flat=22.0, tgt=27.0, stop=33.0),
       notes="On Friday at 3:16 pm, next week's options, counted from the first round hundred above NIFTY: buy 1 call 150 points higher, sell 2 calls at 300 and buy 1 call as far out as recorded, about 500 points from NIFTY. If more than 22 points "
             "come in, the first two strikes are moved further out; if more than 22 points must be paid, the week is skipped. Out at a profit of 27 or a loss of 33 points, else at 3:15 pm two sessions before the expiry. No "
             "adjustment.",
       filled="Taught on the last Friday of each month with next month's options, steps of 300 points and a hedge 1,000 to 1,500 points further: half of that fits next week's options, and it starts on any Friday when nothing is open. The "
              "trader's percentages are taken on Rs 1.43 lakh a set (7 sets on Rs 10 lakh); target and stop (2.5% and 3%) are halved with the strikes, the 1% filter is not, because the nearer hedge costs more. The exit on the 21st became two sessions before the expiry.")
def _(D, Q):
    if D.wd != 4: return []
    m = T("15:16") - 1; c = float(D.Cf[m]); b = (int(c // 100) + 1) * 100; h = _k(D, 1, m, 500, 1); L = None
    for x in range(0, 201, 50):
        k = (b + 150 + x, b + 300 + x)
        if h is None or k[1] >= h or not all(D.quoted(1, K, m, 1) for K in k): break
        L = [(1, k[0], 1, 1, 1), (1, k[1], -1, 1, 2), (1, h, 1, 1, 1)]
        if _net(D, m, L) <= Q["flat"]: break
    if L is None or not _net(D, m, L) >= -Q["flat"]: return []
    return [legs_intent(m, L, cstop_pts=Q["stop"], ctgt_pts=Q["tgt"], carry=max(_left(D, 1) - 2, 1), tag="1-2-1 calls")]


@strat("V563-2", "Expiry-day strangle at the two open-interest strikes (Dhan Malayalam)", "sell",
       P=dict(days="exp_only", maxn=1, tx="15:15", leg_stop=1.0, width=400),
       notes="On the expiry morning, looked at from 9:30 to 11:00 every 15 minutes: when the strike with the most open calls lies above NIFTY and the one with the most open puts below it, not more than 400 points apart, both of these out-of-the-money options are "
             "sold. Each is bought back when its price has doubled, the rest at 3:15 pm.",
       filled="The video gives only the idea: price held between the two strikes, sell a strangle in the morning. The strikes are taken as these two themselves. 'Close on either side' (400 points), the stop at the doubled price, the hours "
              "and the exit are ours.")
def _(D, Q):
    for m in range(T("09:30") - 1, T("11:00"), 15):
        if m > D.upto: break
        c, p = _walls(D, m)
        if c and p and p < D.Cf[m] < c and c - p <= Q["width"] and D.quoted(1, c, m) and D.quoted(-1, p, m): return [legs_intent(m, [(1, c, -1), (-1, p, -1)], tag=f"between {p} and {c}")]
    return []


def _breakevens(D, m, legs, credit):
    """where the position (this week's options sold, next week's bought) neither earns nor loses at this week's expiry -> (lower, upper); one lot"""
    c = float(D.Cf[m]); T2 = E.years(D.near, D.next, 374); far = [(cp, K, E.implied_vol(P.prem(D, cp, K, m, 1), c, K, E.years_left(D, m, 1), cp)) for cp, K, sd, e in legs if sd > 0]
    if any(v != v for _, _, v in far): return NAN, NAN
    f = lambda S: credit + sum(E.bs_price(S, K, T2, v, cp) for cp, K, v in far) - sum(max(cp * (S - K), 0) for cp, K, sd, e in legs if sd < 0)
    if not f(c) > 0: return NAN, NAN
    out = []
    for s in (-1, 1):
        d = 0
        while d < 2000 and f(c + s * d) > 0: d += 20
        out.append(c + s * d)
    return tuple(out)


def _book_weekend(D, Q, pos, m):
    x, L = pos.x, pos.legs
    if "be" not in x:
        b = _breakevens(D, m, [(g["cp"], g["K"], g["side"], g["e"]) for g in L[:4]], pos.credit / 4); x["be"] = list(b) if b[0] == b[0] else None
    if x["be"] and not x["be"][0] < D.Cf[m] < x["be"][1]: return "break-even passed"
    v = pos.pnl(m)
    if not x.get("b") and (v >= 4 * Q["book"] or (v > 0 and m == T("15:00") - 1 and _weekend(D))): x["b"] = 1; return [("close", i, "3 of 4 lots booked") for i in range(4)]
    return None


@strat("V567", "This week's strangle sold, next week's wings bought (The Option School Hindi)", "hedged",
       P=dict(maxn=1, safe=1400.0, book=69.0), manage=_book_weekend,
       notes="On the first morning of a new weekly cycle at 9:30, four lots: this week's put 350 points below and call 450 points above NIFTY are sold; next week's put and call 100 points further out are bought. Only when the "
             "break-evens are at least 1,400 points apart. Three lots are booked at a profit of 69 points a lot, or at 3 pm before the weekend if there is any profit; the last lot stays until 3:15 pm of the day before the expiry. "
             "When NIFTY passes a break-even all is closed. It is a rare trade: only rich premiums give that much room.",
       filled="The trader books by feel (Rs 18,000 on four lots in the example). What they do at a break-even is not shown: here the position is closed. The break-evens are calculated from the volatility in next week's prices. '1,600 "
              "points' was 1,506 in the example, so 1,400 is asked. Where 550 points are not recorded, the call side is one strike nearer.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; p, b = _k(D, -1, m, 350), _k(D, 1, m, 550, 1)
    if p is None or b is None: return []
    a, q = _k(D, 1, m, -100, 0, b), _k(D, -1, m, 100, 1, p)
    if a is None or q is None or not q < p < a < b: return []
    L = [(1, a, -1, 0), (-1, p, -1, 0), (1, b, 1, 1), (-1, q, 1, 1)]; lo, hi = _breakevens(D, m, L, _net(D, m, L))
    return [legs_intent(m, [g + (n,) for n in (3, 1) for g in L], carry=max(_left(D) - 1, 1), tag=f"break-evens {hi - lo:.0f} points apart")] if hi - lo >= Q["safe"] else []


@strat("V569", "NIFTY held, call sold against it, put as insurance (Trading Chanakya)", "hedged",
       P=dict(expiry="next", maxn=1, away=300),
       notes="NIFTY itself is held; on the first morning of a new weekly cycle at 9:30 a call 300 points above it is sold as rent and a put 300 points below it is bought as insurance, all of next week. Nothing is done until 3:15 pm of the expiry "
             "day; then the next set starts with the next cycle. No stop: the put limits the loss, the held NIFTY covers the sold call.",
       filled="The fund units are not recorded: a bought call and a sold put at NIFTY's price, which move like NIFTY, stand in. Taught with a call 500 points above and 41 days to go: 300 points for next week's options. The put of a year, 500 points "
              "below, is replaced by one of the same expiry at the same distance as the call and bought anew each time.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; a = _k(D, 1, m, 0, 1)
    if a is None or not D.quoted(-1, a, m, 1): return []
    c, p = _k(D, 1, m, Q["away"], 1, a), _k(D, -1, m, Q["away"], 1, a)
    return [legs_intent(m, [(1, a, 1), (-1, a, -1), (1, c, -1), (-1, p, 1)], dir=1, carry="expiry", tag="covered call with put")] if p < a < c else []


def _three_days(D, Q, pos, m):
    x = pos.x
    if pos.days >= 1 and m == T("15:00") - 1: x["n"] = x.get("n", 0) + 1 if pos.pnl(m) < 0 else 0
    if x.get("n", 0) >= 3 and m == T("10:00") - 1:
        if pos.pnl(m) <= 0: return "three losing days"
        x["n"] = 0
    return None


@strat("V570", "At-the-money call and put bought before the weekend (PaisaToBanega)", "buy",
       P=dict(expiry="next", maxn=1, comb_stop=.2, comb_tgt=.4), manage=_three_days,
       notes="On the last session before a weekend at 3 pm next week's call and put at NIFTY's price are bought together. Out when 20% of the money paid is lost, or at a profit of twice that (40%). Each day at 3 pm the result is looked at: after "
             "three losing days in a row it is closed at 10 am of the next day, unless it is in profit by then; one good day starts the count again. At the latest it ends at 3:15 pm of the day before the expiry.",
       filled="The 20% is of the margin, which for bought options is the money paid. Of the targets named, 1:2 to 1:4, the first is used. The other reasons to enter (three quiet days, the 50-day average) and the optional trailing with one leg "
              "are by the trader's feel and are left out. 'About two weeks to the expiry' is next week's.")
def _(D, Q):
    if not _weekend(D): return []
    m = T("15:00") - 1; a = _k(D, 1, m, 0, 1)
    return [legs_intent(m, [(1, a, 1), (-1, a, 1)], carry=max(_left(D, 1) - 1, 1), tag="weekend straddle")] if a and D.quoted(-1, a, m, 1) else []


def _two_of_four(D, Q, pos, m):
    most = 4 * (pos.legs[0]["K"] - pos.legs[1]["K"]) + pos.credit
    if not pos.x.get("b") and pos.pnl(m) >= max(Q["book"] * most, 20.0): pos.x["b"] = 1; return [("close", i, "2 of 4 lots booked") for i in range(4)]
    return None


@strat("V572", "Bearish put ladder, half booked, half kept to the expiry (The Option School Hindi)", "hedged",
       P=dict(expiry="next", maxn=1, book=.27), manage=_two_of_four,
       notes="On the first morning of a new weekly cycle at 9:30, when the trader would guess a small fall, four lots of next week's puts: buy 100 points below NIFTY, sell at 250, sell at 400 and buy at 500 points below. At 27% of the most "
             "it can make, two of the four lots are closed, which removes the risk of a rise; the other two are kept to 3:15 pm of the expiry day. No stop, as taught.",
       filled="The guess had one reason: NIFTY near its all-time high. Here it is a close within 2% of the highest of the last year, or under the 20-day average. The monthly strikes are brought nearer for next week's options, day and time are ours. The profit "
              "at which the trader locked it (Rs 11,934 on four lots) was 27% of the largest one. Their first way to lock it, a lower bought put, is not played: they did not like it.")
def _(D, Q):
    if not (P.new_week(D) and _bearish(D)): return []
    m = T("09:30") - 1; k = _ladder4(D, m)
    return [legs_intent(m, [(-1, K, z, 1, 2) for _ in (0, 1) for K, z in zip(k, (1, -1, -1, 1))], dir=-1, carry="expiry", tag="put ladder")] if k else []


def _leap_call(D, Q, pos, m):
    x, L, c = pos.x, pos.legs, float(D.Cf[m]); a = _held(pos, 1, -1)
    if _wait(pos, m) or not a or not pos.ref: return None
    g = L[a[0]]; e = g["e"]
    if c >= g["K"]: return "NIFTY above the sold call: profit booked"
    if D.is_exp and e == 0 and L[0]["e"] == 1 and m >= T("15:00") - 1:
        K = by_delta(D, 1, m, Q["delta"], 1); _wait(pos, m, True)
        if K == L[0]["K"]: K = _k(D, 1, m, 50, 1, K)                          # never the very contract that is held
        return [("close", a[0], "next call sold")] + ([("open", 1, K, -1, 1, 1)] if K is not None and K > c else [])
    if not x.get("down") and c <= pos.ref - .5 * (g["K"] - pos.ref):
        x["down"] = 1; K = _k(D, 1, m, 0, e, max(pos.ref, L[0]["K"] + 50.0 if e == L[0]["e"] else 0.0))
        if K is not None and c < K < g["K"]: _wait(pos, m, True); return [("close", a[0], "call moved down"), ("open", 1, K, -1, e, 1)]
    return None


@strat("V574", "Future with a long put, calls sold against it (Option Sailor)", "hedged",
       P=dict(expiry="next", maxn=1, delta=.20), manage=_leap_call,
       notes="On the first morning of a new weekly cycle at 9:30 a future is held together with next week's put at the round hundred next to NIFTY; against it this week's call with a delta of 0.20 is sold, and a new one at 3 pm of each expiry day. If NIFTY "
             "falls by half of the distance to the sold call, that call is moved down to the entry price, once. When NIFTY rises to the sold call, all is closed with the profit. Else 3:15 pm of the put's expiry day. No stop: the "
             "loss is limited to the price of the put.",
       filled="A future and a bought put of the same strike together are worth exactly a bought call, so that call is what is bought; futures are not recorded. The December put becomes next week's and the monthly call this week's. "
              "Of the two adjustments the first is played; the second one (a further call of the current week) is left out. Only the exit above the call is told, the last day is ours.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; c = float(D.Cf[m]); a = _k(D, 1, m, 0, 1, round(c / 100) * 100.0); b = by_delta(D, 1, m, Q["delta"], 0)
    return [legs_intent(m, [(1, a, 1, 1), (1, b, -1, 0)], dir=1, ref=c, carry="expiry", tag="future, put and sold call")] if a and b and b > max(a, c + 50) else []


@strat("V580-4", "Covered call against pledged fund units (Harsh Vira)", "hedged",
       P=dict(expiry="next", maxn=1, share=.0043),
       notes="NIFTY itself is held; on the first morning of a new weekly cycle at 9:30 one of next week's calls is sold against it, the one that brings about 0.43% of NIFTY's price (1% for a month). Held to 3:15 pm of the expiry day to keep "
             "the premium, then repeated with the next cycle. No stop; a fall of NIFTY is felt in full, and a strong rise earns no more than up to the sold strike.",
       filled="The fund units are not recorded: a bought call and a sold put at NIFTY's price, which move like NIFTY, stand in. The strike was only called 'above a chosen price': it is picked by the income the trader names (0.5 to 1.5% a "
              "month, about 1%). Expiry, time and exit are ours. That it suits a neutral market best is said, but not used as a filter.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; a = _k(D, 1, m, 0, 1); b = D.by_premium(1, m, Q["share"] * float(D.Cf[m]), 1)
    return [legs_intent(m, [(1, a, 1), (-1, a, -1), (1, b, -1)], dir=1, carry="expiry", tag="covered call")] if a and b and b > a and D.quoted(-1, a, m, 1) else []


def _wing_edge(D, Q, pos, m):
    K = pos.x.setdefault("K", (pos.legs[0]["K"] + pos.legs[1]["K"]) / 2); b = pos.x.setdefault("b", 400 + max(200 + pos.credit, 0) / Q["open_"]); return "break-even passed" if abs(D.Cf[m] - K) >= b else None


def _wings23(D, Q, mid):
    """2 bought at 100 points, 3 sold at 400 on both sides, and the middle: `mid` = (points, lots)"""
    if not P.new_week(D): return []
    m = T("10:00") - 1; a = _k(D, 1, m, 0); L = []
    if a is None: return []
    for x, sd, n in ((100, 1, 2), (400, -1, 3), (mid[0], -1, mid[1])):
        k = [_k(D, s, m, x, 0, a) for s in (1, -1)]
        if None in k or k[0] - a != x or a - k[1] != x: return []
        L += [(1, k[0], sd, 0, n), (-1, k[1], sd, 0, n)]
    return [legs_intent(m, L, ctgt_pts=Q["tgt"], carry=max(_left(D) - 1, 1), tag="2-buy 3-sell wings")]


@strat("V582-1", "Two bought and three sold on each side, plus a straddle (Sttrategy Adda)", "hedged",
       P=dict(maxn=1, tgt=81.0, open_=2.0), manage=_wing_edge,
       notes="On the first session after an expiry at 10:00, this week's options: on each side buy 2 lots 100 points from NIFTY's price and sell 3 lots 400 points away, and sell one call and one put at the money. Booked at a profit of 81 points "
             "(1.5% of Rs 3.5 lakh), else at 3:15 pm of the day before the expiry. Everything is closed when NIFTY passes the outer break-even, a little beyond the 400-point strikes.",
       filled="Taught on Friday with the expiry on the next Thursday: that is the first session of the weekly cycle, which is kept now that the expiry is on Tuesday. No stop is given; beyond the outer strikes the loss is not limited, so the "
              "break-even is ours. 1.5% is the middle of the 1 to 2% suggested.")
def _(D, Q): return _wings23(D, Q, (0, 1))


@strat("V582-2", "Two bought and three sold on each side, plus a strangle (Sttrategy Adda)", "hedged",
       P=dict(maxn=1, tgt=127.0, open_=3.0), manage=_wing_edge,
       notes="On the first session after an expiry at 10:00, this week's options: on each side buy 2 lots 100 points from NIFTY's price, sell 2 lots at 200 and sell 3 lots at 400 points. Booked at a profit of 127 points (1.5% of Rs 5.5 lakh), "
             "else at 3:15 pm of the day before the expiry. Everything is closed when NIFTY passes the outer break-even, a little beyond the 400-point strikes.",
       filled="The sister of V582-1 with the middle sold 200 points out, two lots each. Taught on Friday with the expiry on the next Thursday, which is the first session of the weekly cycle. No stop is given: the break-even is ours, "
              "because the loss is not limited beyond the outer strikes.")
def _(D, Q): return _wings23(D, Q, (200, 2))


def _condor_lock(D, Q, pos, m):
    b = _held(pos, pos.s, 1)
    if not pos.x.get("lock") and pos.pnl(m) >= Q["lock"] and pos.legs[0]["open"]:
        g = pos.legs[0]; K = g["K"] + pos.s * 50; pos.x["lock"] = 1
        if D.quoted(pos.s, K, m, g["e"]) and pos.s * (pos.legs[1]["K"] - K) > 0: return [("open", pos.s, K, 1, g["e"], 1), ("close", 0, "risk cut: bought leg moved")]
    return None


@strat("V586", "Hourly close back through a level after a failed gap: four-leg condor (PaisaToBanega)", "hedged",
       P=dict(expiry="next", maxn=1, risk=37.0, tgt=50.0, lock=28.0), manage=_condor_lock,
       notes="Hourly NIFTY. The price had jumped over a resistance with a gap; when an hourly candle closes back under it the view is bearish. Four of next week's puts: buy at NIFTY's price, sell 200 and 300 points lower, buy a last one lower, chosen so "
             "that the largest loss is nearest to 37 points (Rs 2,400). Out when NIFTY comes back over the level, at a profit of 50 points (4.5% of the capital), or at 3:15 pm of the expiry day. At a profit of 28 points the bought put is moved one strike lower, which cuts "
             "the risk. The mirror with calls after a failed gap down through a support.",
       filled="The level was seen by eye: here an hourly turning point of the last days at which another one lies within 0.25%, jumped by an opening gap in the last five sessions. The strikes were not given except one. The stop is at least 20 points away, as in the "
              "example. Moving the bought leg is our reading of 'moving the strike'.")
def _(D, Q):
    H = P.hist(D, 60, 15); out = []; op = [q for q in range(1, len(H.c)) if H.day[q] != H.day[q - 1] and H.day[q] <= 5]
    for i in H.today("10:14", "14:14"):
        for s in (1, -1):
            lv = [p for _, p in P.last_swings(H, i, -s, 12, 2)]
            for x in lv:
                if sum(abs(y - x) <= .0025 * x for y in lv) < 2 or not (s * (H.c[i] - x) > 0 and s * ((H.c[i - 1] if H.day[i - 1] == 0 else H.o[i]) - x) <= 0): continue
                if not any(q <= i and s * (H.o[q] - x) < 0 and s * (H.c[q - 1] - x) >= 0 for q in op): continue
                m = int(H.m[i]); a = _k(D, s, m, 0, 1); k = [_k(D, s, m, z, 1, a) for z in (200, 300)] if a else [None]
                if None in k: continue
                b = []
                for z in range(350, 501, 50):
                    K = _k(D, s, m, z, 1, a)
                    if K is None or s * (K - k[1]) < 50: continue
                    L = [(s, a, 1, 1), (s, k[0], -1, 1), (s, k[1], -1, 1), (s, K, 1, 1)]; d = -_net(D, m, L); b.append((abs(max(d, d + abs(K - k[1]) - abs(k[0] - a)) - Q["risk"]), z, L))
                b = [z for z in b if z[0] == z[0]]
                if b: out.append(legs_intent(m, min(b)[2], s=s, dir=s, istop=P.stop_by(D, s, m, x, least=20, most=200), ref=float(D.Cf[m]), ctgt_pts=Q["tgt"], carry="expiry", tag=f"failed gap at {x:.0f}"))
                break
    return out


def _non_directional(D, Q, pos, m):
    if _wait(pos, m): return None
    x, L = pos.x, pos.legs; a = [i for i, g in enumerate(L) if g["open"]]
    if not a: return None
    last = L[a[0]]["exp"] == D.d
    if m >= T("15:14") and not last and pos.pnl(m) <= 0: return "day ends without a profit"
    if m >= T("15:00") or m < T("09:20"): return None
    for i in a:
        g = L[i]; p = pos.price(i, m)
        if p >= 2 * g["in"]: return [("close", i, "stop: the price has doubled")]
        if p <= .10: return [("close", i, "bought back at 0.10")]
        if p <= Q["small"] and not last and p < .5 * g["in"]:
            K = D.by_premium(g["cp"], m, Q["prem"], g["e"])
            if K is not None and g["cp"] * (g["K"] - K) > 0: _wait(pos, m, True); return [("close", i, "little left: nearer strike sold"), ("open", g["cp"], K, -1, g["e"], 1)]
    if len(a) == 1 and not x.get("two") and not last:
        g = L[a[0]]; c = float(D.Cf[m]); s = -g["cp"]
        if pos.price(a[0], m) <= .75 * g["in"] and (m + 1) % 5 == 0 and any(-5 <= s * (y - c) <= Q["near"] for y in P.sr(D, m)):
            K = D.by_premium(s, m, Q["prem"], g["e"]); x["two"] = 1
            if K is not None: _wait(pos, m, True); return [("open", s, K, -1, g["e"], 1)]
    return None


@strat("V590", "One side sold first, the other once it is in profit (Trade For Sure 2.0)", "sell",
       P=dict(maxn=1, prem=15.0, small=4.0, near=15.0, leg_stop=1.0, tgt=31.0), manage=_non_directional,
       notes="At 9:30, when nothing is open, a far option costing about Rs 15 is sold in the market's direction: the put after a gap up of 0.3% or in a rising market, the call the other way round. When its price has fallen by a quarter and NIFTY stands at a level ahead, "
             "the other side is sold too, also at about Rs 15. An option with Rs 4 or less left is bought back and a nearer strike sold; one at Rs 0.10 is bought back. It is kept overnight only if the day ends in profit. An option whose price has doubled is bought back. Out at a profit of 31 points, or at 3:15 pm of the expiry day.",
       filled="Strikes and moments were chosen by feel. Rs 15 is the size of the options in the examples (Rs 13 to 15), the levels are the known ones (yesterday's high, low, close, swing points, round hundreds). There is no stop rule, only a Rs 3,000 to 4,000 named once: the doubling of the price is ours. The "
              "target is their goal of Rs 15,000 a week. This week's options, next week's on the expiry day. On quiet openings the 15-minute average decides the direction.")
def _(D, Q):
    m = T("09:30") - 1; s = 1 if D.gap >= .3 else -1 if D.gap <= -.3 else P.view(D, m); e = 1 if D.is_exp else 0
    if not s: return []
    K = D.by_premium(-s, m, Q["prem"], e)
    return [legs_intent(m, [(-s, K, -1, e)], s=s, ctgt_pts=Q["tgt"], carry="expiry", tag="put sold first" if s > 0 else "call sold first")] if K else []
