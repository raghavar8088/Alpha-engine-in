"""Rows of batch A1 completed: option selling and hedged positions, part 1 (51 rows)."""
import math

import numpy as np

from yt592 import eng as E, pats as P
from yt592.kit import strat, T, I, legs_intent, opt_delta, bs_price, implied_vol, range_rank, vwap_arr

EVE = T("15:15") - 1                                       # the evening look: NIFTY at 3:15 pm


# ------------------------------------------------------------------------------------------------------ helpers of this file
def _near(ks, x):
    """the strike of ks nearest to x"""
    return min(ks, key=lambda K: (abs(K - x), K)) if ks else None


def _beyond(D, cp, K, m, e, rs):
    """the bought option of a spread: same side, further out than K, the one that costs nearest `rs` rupees"""
    v = [(abs(P.prem(D, cp, k, m, e) - rs), abs(k - K), k) for k in D.strikes() if cp * (k - K) > 0 and D.quoted(cp, k, m, e)]; v = [x for x in v if x[0] == x[0]]
    return min(v)[2] if v else None


def _spread(D, cp, m, sell, buy, e=0):
    """(sold strike, bought strike): the option nearest `sell` rupees and one further out nearest `buy` rupees; None without them"""
    K = D.by_premium(cp, m, sell, e); w = _beyond(D, cp, K, m, e, buy) if K is not None else None
    return None if w is None else (K, w)


def _wing(D, cp, K, dist, m, e):
    """the strike `dist` points further out than K on side cp (the nearest recorded one); None if none lies beyond K"""
    ks = [k for k in D.strikes() if cp * (k - K) > 0 and D.quoted(cp, k, m, e)]; return _near(ks, K + cp * dist)


def _by_delta(D, cp, m, target, e=0, step=50):
    """the out-of-the-money strike whose delta is nearest target"""
    c = D.Cf[m]; v = [(abs(abs(opt_delta(D, cp, K, m, e)) - target), K) for K in D.strikes() if K % step == 0 and cp * (K - c) > 0 and D.quoted(cp, K, m, e)]; v = [x for x in v if x[0] == x[0]]
    return min(v)[1] if v else None


def _fwd(D, m, e):
    """the future of expiry e as the options price it: strike + call - put at the money (NIFTY itself without them)"""
    a = _near(D.strikes(m, e), D.Cf[m]); f = a + P.prem(D, 1, a, m, e) - P.prem(D, -1, a, m, e) if a is not None else np.nan
    return float(f) if f == f else float(D.Cf[m])


def _live(pos, cp=None, sd=None):
    """[(index, leg)] still held and not on their way out"""
    return [(i, l) for i, l in enumerate(pos.legs) if l["open"] and not l.get("why") and (cp is None or l["cp"] == cp) and (sd is None or l["side"] == sd)]


def _sum(D, legs, m, e):
    """net premium received for (cp, K, side[, e[, lots]]) at minute m"""
    return -sum(g[2] * P.prem(D, g[0], g[1], m, g[3] if len(g) > 3 else e) * (g[4] if len(g) > 4 else 1) for g in legs)


# ------------------------------------------------------------------------------------------------------ part 1
def _v22(D, Q, pos, m):
    x, L = pos.x, _live(pos); cr = x.setdefault("cr", pos.credit / 3); K = pos.legs[0]["K"]
    if not x.get("part") and pos.pnl(m) >= Q["goal"]: x["part"] = 1; return [("close", i, "two of three lots booked") for i, l in L if l["lots"] == 2]
    if not x.get("roll") and pos.legs[3]["exp"] == D.d and m >= T("15:00") - 1:
        v = pos.price(7, m); e = pos.legs[0]["e"]; n = P.strike(D, 1, m, 0, e, px=math.ceil((K + cr + (v if v == v else 0)) / 50) * 50); x["roll"] = 1
        if n is not None: return [z for i, l in L if l["cp"] > 0 and l["side"] > 0 for z in (("close", i, "near call replaced"), ("open", 1, n, 1, e, l["lots"]))]
    return None


@strat("V22", "Two-week short straddle above the market with bought wings (The Option School Hindi)", "hedged",
       P=dict(expiry="next", maxn=1, up=125, dn=300, goal=123.0), manage=_v22,
       notes="On the first morning of a new weekly cycle at 9:30 the call and the put of next week's expiry about 125 points above NIFTY are sold, the put "
             "300 points lower is bought, and this week's call at the upper break-even is bought: three lots of each. When that call expires it is "
             "replaced at 3 pm by next week's call at the new break-even. At a profit of 2% of the margin (Rs 8,000 on the three lots) two lots "
             "of every leg are closed; the last one runs to 3:15 pm of the expiry day. No stop: the bought options cap the loss.",
       filled="The two expiries are the ones the video uses. It names two ways to take the profit, all of it at about 2% of the margin or two of the three "
              "lots to lock it in: here two lots go at 2%. The hour of the swap (3 pm) is ours. What to do when NIFTY jumps past the break-even "
              "before the swap is not taught: nothing is done, the bought call covers it.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; K = _near(D.strikes(m, 1), D.Cf[m] + Q["up"]); p = P.strike(D, -1, m, 0, 1, px=K - Q["dn"]) if K else None
    if p is None or p >= K: return []
    cr = _sum(D, [(1, K, -1), (-1, K, -1), (-1, p, 1)], m, 1)
    c = P.strike(D, 1, m, 0, 0, px=math.ceil((K + cr) / 50) * 50) if cr == cr else None
    if c is None or c <= K: return []
    one = lambda n: [(1, K, -1, 1, n), (-1, K, -1, 1, n), (-1, p, 1, 1, n), (1, c, 1, 0, n)]
    return [legs_intent(m, one(2) + one(1), carry="expiry", tag="straddle above the market")]


def _v58(D, Q, pos, m):
    if m != EVE or D.is_exp: return None
    x, L, c = pos.x, _live(pos), D.Cf[m]; g = pos.legs; M_ = x.setdefault("main", {"1": [g[0]["K"], g[2]["K"]], "-1": [g[1]["K"], g[3]["K"]]}); out = []
    find = lambda cp, K, sd: next((i for i, l in L if (l["cp"], l["K"], l["side"]) == (cp, K, sd)), None)
    b = 1 if c > M_["1"][0] else -1 if c < M_["-1"][0] else 0
    if not b:
        if x.get("extra"):
            cp, a, w = x["extra"]; x["extra"] = None; out += [("close", i, "extra pair closed") for i in (find(cp, a, -1), find(cp, w, 1)) if i is not None]
        for s in (1, -1):                                                    # s: the side NIFTY has gone to; the wing of the other side moves in
            if s * (c - pos.ref) < .5 * s * (M_[str(s)][0] - pos.ref) or s * (c - pos.ref) <= 0: continue
            a, w = M_[str(-s)]; i, n = find(-s, w, 1), w + s * 50
            if i is not None and -s * (n - a) > 0 and D.quoted(-s, n, m): out += [("close", i, "wing moved in"), ("open", -s, n, 1, pos.legs[i]["e"], 1)]; M_[str(-s)] = [a, n]
        return out or None
    cp = -b; a, w = M_[str(cp)]; i, j = find(cp, a, -1), find(cp, w, 1); n = _spread(D, cp, m, Q["sell"], Q["buy"])
    if n and i is not None and cp * (a - n[0]) >= 50:                        # the winning side is sold again closer
        out += [("close", i, "moved closer")] + ([("close", j, "moved closer")] if j is not None else []) + [("open", cp, n[0], -1, 0, 1), ("open", cp, n[1], 1, 0, 1)]; M_[str(cp)] = list(n)
    if not x.get("extra"):
        n = _spread(D, cp, m, 80, 40)
        if n: out += [("open", cp, n[0], -1, 0, 1), ("open", cp, n[1], 1, 0, 1)]; x["extra"] = [cp, n[0], n[1]]
    return out or None


@strat("V58-1", "Weekly iron condor with wings that move in the evening (Trading with Groww; Bank Nifty rule on NIFTY)", "hedged",
       P=dict(maxn=1, sell=45.0, buy=20.0, goal=.53, stop=1.07), manage=_v58,
       notes="On the first morning of a new weekly cycle at 9:30 the call and the put nearest Rs 45 are sold and the ones nearest Rs 20 bought. Only at 3:15 pm is "
             "anything changed: once NIFTY has gone half the way to a sold strike, the wing on the other side moves in by one strike; once it is beyond a sold strike, "
             "the winning side is closed and sold again closer at Rs 45 and 20, and an extra pair (Rs 80 sold, Rs 40 bought) is added until the market is back. "
             "Closed at a gain of about half the net premium, at a loss of about all of it, or at 3:15 pm of the expiry day.",
       filled="Bank Nifty has no weekly options any more: NIFTY's of this week stand in, chosen by the same premiums. The goal of 1% a week and the cut at 2% of the "
              "Rs 40,000 margin (lot of 15 at that time) are 53% and 107% of the net premium. When a wing moves and how far was not said: half the way, one strike. The rules for the whole "
              "month (stop after two good weeks or a loss of 3%) are left out, because every week's position stands by itself here.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; a, b = _spread(D, 1, m, Q["sell"], Q["buy"]), _spread(D, -1, m, Q["sell"], Q["buy"])
    if not a or not b or not b[0] < D.Cf[m] < a[0]: return []
    L = [(1, a[0], -1), (-1, b[0], -1), (1, a[1], 1), (-1, b[1], 1)]; cr = _sum(D, L, m, 0)
    return [legs_intent(m, L, ref=float(D.Cf[m]), ctgt_pts=Q["goal"] * cr, cstop_pts=Q["stop"] * cr, carry="expiry", tag="iron condor")] if cr > 0 else []


@strat("V71", "Bought call hedged at the strike where the put costs the same (TechTalkYT)", "hedged",
       P=dict(expiry="next_exp", maxn=1, at="09:30"),
       notes="At 9:30, when NIFTY looks bullish, the ATM call is bought and the call of that higher strike is sold whose put costs the same as the bought call. "
             "When it looks bearish the mirror is played with puts. Held to 3:15 pm without a stop: the pair caps both the loss and the profit. On the "
             "expiry day next week's options are used, as the trader does not open a position in an option that expires the same day.",
       filled="The video gives no entry signal: the market's direction is read from NIFTY against its 15-minute average of 20 candles (yesterday's close when that is flat). The time "
              "(9:30), one trade a day, the exit at 3:15 pm and the put side are ours. The sold strike is at least one strike away from the bought one.")
def _(D, Q):
    m = T(Q["at"]) - 1; s = P.view(D, m); e = 1 if D.is_exp else 0; K = P.strike(D, s, m, 0, e) if s else None
    if K is None: return []
    a = P.prem(D, s, K, m, e); v = [(abs(P.prem(D, -s, k, m, e) - a), abs(k - K), k) for k in D.strikes(m, e) if s * (k - K) > 0]; v = [x for x in v if x[0] == x[0]]
    return [legs_intent(m, [(s, K, 1), (s, min(v)[2], -1)], dir=s, tag="bullish: call spread" if s > 0 else "bearish: put spread")] if v else []


def _v82(D, Q, pos, m):
    x, c = pos.x, D.Cf[m]; cr = x.setdefault("cr", pos.credit); K = pos.legs[0]["K"]
    if x.get("adj"): return "stopped after the adjustment" if pos.pnl(m) <= -Q["stop"] else None
    s = 1 if c >= K + cr else -1 if c <= K - cr else 0
    if s and m < EVE:
        x["adj"] = 1; n = _spread(D, -s, m, 35, 5)
        if n: return [("open", -s, n[0], -1, 0, 1), ("open", -s, n[1], 1, 0, 1)]
    return None


@strat("V82", "Weekly straddle with wings at the premium distance (Trade With Vikas)", "hedged",
       P=dict(maxn=1, stop=80.0), manage=_v82,
       notes="On the first day of a new weekly cycle, from 9:30, when NIFTY is not inside an hourly supply or demand zone, this week's ATM call and put are sold and a call "
             "and a put are bought as far away as the premium received. Nothing is done inside the break-evens (the net premium each way). When NIFTY reaches one, "
             "another spread worth about 30 points is sold on the winning side; if the position is then down 80 points it is closed. Otherwise it is held to 3:15 pm of the expiry day.",
       filled="How the trader's own paid zones decide the entry is not said: here NIFTY must stand between the zones (small hourly candles left by a strong one, last 20 days), checked at 9:30 "
              "and at each hourly close. The room of about 300 points is what the premium gives, not a filter. The extra spread is the option near Rs 35 sold and the "
              "one near Rs 5 bought. The stop of Rs 4,000 on the lot of 50 of that time is 80 points; no profit target is taught.")
def _(D, Q):
    if not P.new_week(D): return []
    H = P.hist(D, 60, 20)
    for m in [T("09:30") - 1] + [int(H.m[i]) for i in H.today("10:00", "14:45")]:
        c = float(D.Cf[m]); i = P.at(H, m)
        if any(lo <= c <= hi for s in (1, -1) for lo, hi, q in P.zones(H, i, s)): continue
        K = _near(D.strikes(m), c)
        if K is None: return []
        tot = _sum(D, [(1, K, -1), (-1, K, -1)], m, 0); a, b = (_wing(D, s, K, tot, m, 0) for s in (1, -1)) if tot == tot else (None, None)
        return [legs_intent(m, [(1, K, -1), (-1, K, -1), (1, a, 1), (-1, b, 1)], carry="expiry", tag="straddle with wings")] if a and b else []
    return []


def _v88(D, Q, pos, m):
    x, L, c = pos.x, pos.legs, D.Cf[m]; out = []
    for i, l in _live(pos):
        if i > 1 and pos.price(i, m) >= 2 * l["in"]: out.append(("close", i, "stop: price doubled"))
    if not x.get("re") and m < T("14:45"):
        for i in (0, 1):
            j = 1 - i
            if L[i].get("why", "").startswith("stop") and L[j]["open"] and not L[j].get("why"):
                cp = L[j]["cp"]; x["re"] = 1; K = P.strike(D, cp, m, 0, 0, px=max(cp * (L[j]["K"] - cp * 100), cp * c + 50) * cp)
                if K is not None: out.append(("open", cp, K, -1, 0, 1))
    return out or None


@strat("V88-2", "Range sale with a stop at double the premium (Stock Force)", "sell",
       P=dict(maxn=1, tx="15:15", leg_stop=1.0, gap=75.0), manage=_v88,
       notes="At 9:30 the call at the nearest resistance and the put at the nearest support, both at least 75 points out of the money, are sold for a day in a range. Each is bought back when its price "
             "has doubled (sold at 70, out at 140). If one of them is stopped, one more option is sold on the other side, 100 points closer to the money, with the same "
             "stop. Everything is closed at 3:15 pm.",
       filled="Support and resistance were read by eye: here yesterday's high, low and close, 15-minute swing points and round hundreds. The time (9:30), the "
              "75 points and the exit at 3:15 pm are ours; no target is taught. The trader's idea of a second call sale 'if rejection comes' is "
              "left out, as no level is given for it.")
def _(D, Q):
    m = T("09:30") - 1; c = float(D.Cf[m]); up, dn = P.around(P.sr(D, m), c, Q["gap"])
    if up != up or dn != dn: return []
    a, b = P.strike(D, 1, m, 0, px=math.ceil(up / 50 - .2) * 50), P.strike(D, -1, m, 0, px=math.floor(dn / 50 + .2) * 50)
    return [legs_intent(m, [(1, a, -1), (-1, b, -1)], tag=f"range {dn:.0f} to {up:.0f}")] if a and b and b < c < a else []


def _st60(D, m):
    """direction of the hourly Supertrend (10, 2) if an hourly candle ended at minute m, else 0"""
    B = D.bars(60); j = B.at(m); return int(np.nan_to_num(D.ind("st", 60, 10, 2.0)[1][j])) if j >= 0 and B.e[j] == m and np.isfinite(B.c[j]) else 0


def _v98(D, Q, pos, m):
    if (m + 1) % 60 == 0 and _st60(D, m) < 0: return "trend turned down"
    if m == EVE and D.dte > 1:
        L = _live(pos); c = D.Cf[m]
        if len(L) == 2 and c >= L[0][1]["K"]:
            K = L[0][1]["K"]; n = _near([k for k in D.strikes(m, 0) if k % 100 == 0 and k > K and D.quoted(-1, k, m, 1)], K + Q["step"])
            if n is not None: return [("close", i, "moved up a strike") for i, _ in L] + [("open", -1, n, -1, 0, 1), ("open", -1, n, 1, 1, 1)]
    return None


@strat("V98", "In-the-money put calendar for a rising market (Karthick The Trader)", "hedged",
       P=dict(maxn=1, away=450, step=200), manage=_v98,
       notes="When the hourly Supertrend (10, 2) is up at the close of an hourly candle, this week's put about 450 points above NIFTY (a round hundred) is sold and next week's put of the "
             "same strike is bought. If NIFTY stands at that strike at 3:15 pm, the pair is moved 200 points up. It is closed when an hourly candle turns the "
             "Supertrend down, and at 3:15 pm on the day before this week's expiry. New positions only while at least three sessions are left. No stop, as taught.",
       filled="Taught with this month's and next month's options, 1,000 points up in steps of 500: this week and next week stand in and the distances shrink with "
              "the time to 450 and 200. Any trend tool was allowed: the Supertrend with the trader's own numbers is used, on hourly candles. 'Skip the month within 15 days "
              "of expiry' became three sessions. The optional sale of a far weekly call on top is left out, because this pair already is a weekly one.")
def _(D, Q):
    if D.dte < 3: return []
    out = []
    for m in range(59, T("14:45"), 60):
        if _st60(D, m) <= 0: continue
        K = _near([k for k in D.strikes(m, 0) if k % 100 == 0 and k > D.Cf[m] and D.quoted(-1, k, m, 1)], D.Cf[m] + Q["away"])
        if K is not None: out.append(legs_intent(m, [(-1, K, -1, 0), (-1, K, 1, 1)], carry=D.dte - 1, tag="put calendar, trend up"))
    return out


def _v99(D, Q, pos, m):
    p, b = pos.price(0, m), pos.legs[0]["in"]
    if p <= b - 10: pos.x["be"] = 1
    return "stop at cost" if pos.x.get("be") and p >= b else None


@strat("V99", "Tiny-stop option sale at support (Trading Believer)", "sell",
       P=dict(maxn=3, t0="09:20", t1="14:45", prem=87.0, near=10.0, sl=5.0, tp=15.0), manage=_v99,
       notes="3-minute NIFTY: the market falls, pulls back and halts again at the same low. A green candle closing above that low sells the put that costs nearest "
             "Rs 87; the mirror at a high sells the call. Stop 5 points on the option, target 15 points, stop to cost once it is 10 points ahead. After a "
             "stop the same option is sold again when it is back at the first price. At most three trades, none after a winning one.",
       filled="The video does not say which option was sold: as a rise was expected, the put. The mirror for falling markets, the 3-minute chart and the time window "
              "are ours. 'The same point' means within 10 NIFTY points of the day's last low, with a pullback of at least 15 points between. The price of 87 was that "
              "day's: the option nearest it stands in, sold at its price when the candle closes.")
def _(D, Q):
    H = P.hist(D, 3); out = []
    for i in H.today("09:20", "14:45"):
        for s in (1, -1):
            w = P.last_swings(H, i, -s, 1, 2, today=True)
            if not w or i - w[0][0] < 4: continue
            a, lv = w[0]; x = H.h[a:i] if s > 0 else H.l[a:i]
            if s * ((np.nanmax(x) if s > 0 else np.nanmin(x)) - lv) < 15 or not P.rejection(H, i, lv, s, Q["near"]) or s * (lv - (H.l[i] if s > 0 else H.h[i])) > Q["near"]: continue
            m = int(H.m[i]); K = D.by_premium(-s, m, Q["prem"], 0); o = D.opt(-s, K) if K is not None else None
            if o is None: continue
            kw = dict(dir=s, lstop_pts=[Q["sl"]], ltgt_pts=[Q["tp"]], max_wins=1); cf = o["cf"]; out.append(legs_intent(m, [(-s, K, -1)], tag=f"{'low' if s > 0 else 'high'} {lv:.0f} held", **kw))
            for q in range(m + 1, min(m + 60, T("14:45"))):
                if cf[q] <= cf[m] < cf[q - 1]: out.append(legs_intent(q, [(-s, K, -1)], after="stop", tag="same price again", **kw))
    return sorted(out, key=lambda z: z["m"])


def _v102(D, Q, pos, m):
    p = pos.price(0, m)
    if p != p: return None
    lo = pos.x["lo"] = min(pos.x.get("lo", pos.legs[0]["in"]), p); return "trailing stop" if lo < pos.legs[0]["in"] and p >= lo + Q["sl"] else None


@strat("V102", "Naked option sale on a view from levels (Saroj Luhura)", "sell",
       P=dict(maxn=2, t0="09:20", t1="12:00", prem=150.0, sl=25.0, tp=35.0), manage=_v102,
       notes="5-minute NIFTY in the morning, with levels from the 30-minute chart. A candle that is turned back at a support, or that closes above a resistance, gives a bullish view: the put "
             "nearest Rs 150 is sold. Turned back at a resistance or closing below a support: the call is sold. Stop 25 points on the option, "
             "following 25 points above its lowest price; target 35 points. At most two trades, out at 3:15 pm.",
       filled="The view was formed by eye: here it is a rejection or a break of the nearest level (yesterday's high, low and close, 30-minute swing points, round "
              "hundreds). The trader's targets ran from 30 to 55 points and they call 30 to 35 realistic: 35 is used. When the stop is trailed was not said. Morning "
              "means until noon; the daily loss limit is not stated.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "12:00"):
        m = int(H.m[i]); c = H.c[i]; up, dn = P.around(P.sr(D, m, tf=30), H.c[i - 1]); hit = {}
        for s, a, b in ((1, dn, up), (-1, up, dn)):                          # a: the level that may turn the candle back, b: the one it may break
            if a == a and P.rejection(H, i, a, s): hit[s] = f"turned at {a:.0f}"
            elif b == b and s * (c - b) > 0 and P.color(H, i) == s: hit[s] = f"broke {b:.0f}"
        if len(hit) != 1: continue
        s, say = next(iter(hit.items())); K = D.by_premium(-s, m, Q["prem"], 0)
        if K is not None: out.append(legs_intent(m, [(-s, K, -1)], dir=s, lstop_pts=[Q["sl"]], ltgt_pts=[Q["tp"]], tag=("up view: " if s > 0 else "down view: ") + say))
    return out


@strat("V104", "Hedged option sale at supply and demand zones (Trade With Vikas)", "hedged",
       P=dict(maxn=2, t0="09:20", t1="14:45", tx="15:26", stop=60.0, goal=87.0),
       notes="Zones from the 15-minute chart of the last days, trades on the 3-minute chart. After NIFTY has touched a demand zone, a big green candle closing above it sells the ATM put "
             "with a cheap put bought as the hedge. After it has touched a supply zone, a candle that closes below the zone and through the rising trend line sells the "
             "ATM call with a hedge. Booked when NIFTY reaches the opposite zone or the position is 87 points up; stopped at 60 points down; out at 3:26 pm. At most two trades a day.",
       filled="Zones were drawn by eye: here one to four small candles left by a strong one; after an open beyond yesterday's high or low that level counts as a zone too. Strikes "
              "were not given: ATM, hedged with the option nearest Rs 10. The chart's stop is not given either: the planned risk of Rs 4,500 and goal of Rs 6,500 on a lot "
              "of 75 are 60 and 87 points on the whole position. The entry window is ours.")
def _(D, Q):
    Z, H = P.hist(D, 15), P.hist(D, 3); out = []; own = {1: [(D.PH - 10, D.PH + 10)] if D.open > D.PH else [], -1: [(D.PL - 10, D.PL + 10)] if D.open < D.PL else []}
    for i in H.today("09:20", "14:45"):
        a = max(i - 9, H.off); g = P.strong(H, i); br = P.line_break(H, i, -1)
        if g <= 0 and not br: continue
        m = int(H.m[i]); zi = P.at(Z, m); z = {s: [(lo, hi) for lo, hi, q in P.zones(Z, zi, s)] + own[s] for s in (1, -1)}; c = float(H.c[i])
        s = 1 if g > 0 and any(H.l[a:i + 1].min() <= hi < c and H.c[a:i + 1].min() >= lo for lo, hi in z[1]) else -1 if br and any(H.h[a:i + 1].max() >= lo > c and H.c[a:i + 1].max() <= hi for lo, hi in z[-1]) else 0
        if not s: continue
        K = D.atm(m); w = _beyond(D, -s, K, m, 0, 10) if D.quoted(-s, K, m) else None; t = [lo if s > 0 else hi for lo, hi in z[-s] if s * ((lo if s > 0 else hi) - c) > 20]
        if w is None: continue
        kw = dict(itgt=float(min(t) if s > 0 else max(t))) if t else {}
        out.append(legs_intent(m, [(-s, K, -1), (-s, w, 1)], dir=s, cstop_pts=Q["stop"], ctgt_pts=Q["goal"], tag="demand zone held" if s > 0 else "supply zone, line broken", **kw))
    return out


def _v114(D, Q, pos, m):
    c = D.Cf[m]
    for i, l in _live(pos, sd=-1):
        if l["cp"] * (c - l["K"]) >= Q["roll"] and m < EVE:
            K = D.atm(m)
            if D.quoted(l["cp"], K, m): return [("close", i, "rolled to the new ATM strike"), ("open", l["cp"], K, -1, 0, 1)]
    return None


@strat("V114-1", "Hedged straddle, rolled to keep the deltas equal (Trade With Vikas)", "hedged",
       P=dict(maxn=1, tx="15:15", at="09:25", roll=100.0, stop=38.0), manage=_v114,
       notes="At 9:25 this week's ATM call and put are sold and a call and a put are bought as far away as the premium received. When NIFTY has moved 100 points, so that one "
             "sold option is that far in the money, it is bought back and the new ATM option of the same side is sold, which brings the two deltas back together. "
             "All is closed at a loss of 38 points, else at 3:15 pm.",
       filled="The hedge distance is taught only in the trader's class: the rule of their other video, wings at the distance of the premium received, stands in. The stop of 2 to 3% "
              "of capital is 2.5% of the Rs 1 lakh of margin they name there: Rs 2,500, 38 points on a lot of 65. The exit time is ours. The captions "
              "are unclear about the put's strike (23,900 or 24,000): both options are sold at the money.")
def _(D, Q):
    m = T(Q["at"]) - 1; K = _near(D.strikes(m), D.Cf[m])
    if K is None: return []
    tot = _sum(D, [(1, K, -1), (-1, K, -1)], m, 0)
    if tot != tot: return []
    a, b = _wing(D, 1, K, tot, m, 0), _wing(D, -1, K, tot, m, 0)
    return [legs_intent(m, [(1, K, -1), (-1, K, -1), (1, a, 1), (-1, b, 1)], cstop_pts=Q["stop"], tag="hedged straddle")] if a and b else []


def _v119(D, Q, pos, m):
    x, L, c = pos.x, _live(pos), D.Cf[m]; g = pos.legs[0]; cp, K, e = g["cp"], g["K"], g["e"]
    if x.get("off"): return "sold option closed after the future" if x["off"][0] != D.d or m >= x["off"][1] + 5 else None
    if not x.get("fut"):
        if pos.price(0, m) <= g["in"] - Q["goal"]: return "profit booked"
        if (D.is_exp and e == 0 and m >= EVE - 5) or cp * (_fwd(D, m, e) - (K + cp * g["in"])) < 0: return None
        a = _near(D.strikes(m, e), c); x["fut"] = 1; return [("open", cp, a, 1, e, 1), ("open", -cp, a, -1, e, 1)] if a is not None else None
    if len(L) > 1 and cp * (c - K) <= 0: x["off"] = [D.d, m]; return [("close", i, "future closed first") for i, _ in L if i]
    return None


@strat("V119", "Deep in-the-money call sale, rescued with a future (CA Sumeet Mongia)", "hedged",
       P=dict(expiry="next", maxn=1, deep=450, goal=35.0), manage=_v119,
       notes="At 9:30 with a bearish view, next week's call about 450 points in the money is sold. If it falls 35 points the profit is booked. If the market "
             "rises instead and the future reaches the break-even (strike plus premium received), a future is bought and both are held to 3:15 pm of the expiry day, which "
             "fixes the result near zero. If NIFTY then falls back to the strike, the future is closed and the call five minutes later. A bullish view sells the put and is the mirror. No stop, as taught.",
       filled="Taught on the monthly series: next week's options stand in. The view is ours: yesterday's close under or over its 20-day average. The future is played as a bought call and a sold put of the "
              "ATM strike, which together move like one. The trader names profits of 20 to 50 points (35 used) and several prices for buying the future; the break-even, their "
              "'number to remember', is used, so the fixed gain is smaller than their 17 points. They mention the bullish mirror but do not explain it.")
def _(D, Q):
    m = T("09:30") - 1; s = P.day_view(D)
    if not s: return []
    K = P.strike(D, -s, m, -Q["deep"], 1)
    return [legs_intent(m, [(-s, K, -1)], dir=s, carry="expiry", tag="bearish: deep call sold" if s < 0 else "bullish: deep put sold")] if K is not None and -s * (D.Cf[m] - K) > 200 else []


def _v126(D, Q, pos, m):
    c = D.Cf[m]
    for i, l in _live(pos, sd=-1):
        cp, K = l["cp"], l["K"]; w = next((q["K"] for _, q in _live(pos, cp, 1)), None); n = K + 50 * cp
        if cp * (c - K) >= 10 and w is not None and cp * (w - n) >= 50 and D.quoted(cp, n, m) and m < T("15:15"): return [("close", i, "in the money: next strike sold"), ("open", cp, n, -1, 0, 1)]
    return None


@strat("V126", "Expiry-day strangle with hedges (Trade With Vikas)", "hedged",
       P=dict(days="exp_only", maxn=1, tx="15:29", delta=.30), manage=_v126,
       notes="On the expiry day at 9:30, after the first 15 minutes, the call and the put with a delta of about 0.3 are sold, both outside the range of that first move, and a call "
             "and a put are bought further out, as far away as the premium received. When a sold option goes in the money by 10 points it is bought back and the next strike further out is "
             "sold. The rest is left to expire (closed at 3:29 pm). No stop is taught: the bought options cap the loss.",
       filled="The hedges ('the right strike') are taught in a paid class: the distance of the trader's other video, the total premium received, stands in. The put's strike is muddled "
              "in the captions: the same delta as the call is used. 'Starts to go in the money' became 10 points, as in the example. When to skip a day is not "
              "said, so every expiry day is played.")
def _(D, Q):
    m = T("09:30") - 1; r = P.first_range(D, 15); K = {}
    for s in (1, -1):
        k = _by_delta(D, s, m, Q["delta"])
        if k is not None and s * (k - r[0 if s > 0 else 1]) <= 0: k = _near([z for z in D.strikes() if s * (z - r[0 if s > 0 else 1]) > 0 and D.quoted(s, z, m)], r[0 if s > 0 else 1])
        if k is None: return []
        K[s] = k
    tot = _sum(D, [(1, K[1], -1), (-1, K[-1], -1)], m, 0)
    if tot != tot: return []
    w = {s: _wing(D, s, K[s], max(tot, 100), m, 0) for s in (1, -1)}
    return [legs_intent(m, [(1, K[1], -1), (-1, K[-1], -1), (1, w[1], 1), (-1, w[-1], 1)], tag="expiry strangle")] if w[1] and w[-1] else []


# ------------------------------------------------------------------------------------------------------ part 2
def _otm(D, cp, m, rs, e=0, room=0, step=50, lo=0.0, hi=1e9):
    """the out-of-the-money strike whose price is nearest rs rupees (within lo..hi), with a recorded strike at least `room` points beyond it"""
    ks = [k for k in D.strikes() if cp * (k - D.Cf[m]) > 0 and D.quoted(cp, k, m, e)]; v = [(abs(P.prem(D, cp, k, m, e) - rs), abs(k - D.Cf[m]), k) for k in ks if k % step == 0 and
         (not room or any(cp * (q - k) >= room for q in ks)) and lo <= P.prem(D, cp, k, m, e) <= hi]
    return min(v)[2] if v else None


def _two(D, nd=40):
    """NIFTY's 2-hour candles, three a day (9:15, 11:15, 13:15; the 15 minutes after 15:15 are left out) -> dict o h l c, off = where today starts"""
    if "two" not in D._oc:
        B = D.IX.bars_all(120); a = max(D.ix - nd, 0); T_ = D.bars(120); r = {k: np.concatenate([B[k][a:D.ix, :3].reshape(-1), getattr(T_, k)[:3]]) for k in "ohlc"}
        r["off"] = len(r["c"]) - 3; D._oc["two"] = r
    return D._oc["two"]


ENDS = (119, 239, 359)                                     # the minutes at which the 2-hour candles are complete: 11:15, 13:15, 15:15


def _over(D, m):
    """sides (1, -1, 0 = both) on which an option of about Rs 50 costs 50/30 of its fair value, and the strikes"""
    r = np.diff(np.log(D.daily_series(21)[:, 3])); v = float(np.nanstd(r) * math.sqrt(252)); t = P.trend(D, m, 60); out = []
    for cp in ((-t,) if t else (1, -1)):
        K = _otm(D, cp, m, 50.0)
        if K is None: return t, []
        if P.prem(D, cp, K, m) < 50 / 30 * bs_price(_fwd(D, m, 0), K, E.years_left(D, m, 0), v, cp, 0.0): return t, []
        out.append((cp, K))
    return t, out


def _v131(D, Q, pos, m):
    out = [("close", i, "stop: price doubled") for i, l in _live(pos)[:] if i >= pos.x.setdefault("n", len(pos.legs)) and pos.price(i, m) >= 2 * l["in"]]
    if out or not pos.s or pos.x.get("adds", 0) >= 2 or (m + 1) % 15 or m >= T("14:45") or len(pos.legs) - pos.x["n"] != pos.x.get("adds", 0): return out or None
    i, l = len(pos.legs) - 1, pos.legs[-1]
    if l["open"] and pos.price(i, m) <= .5 * l["in"] and P.trend(D, m, 60) == pos.s:
        K = _otm(D, l["cp"], m, 50.0, l["e"])
        if K is not None and P.prem(D, l["cp"], K, m, l["e"]) >= 35: pos.x["adds"] = pos.x.get("adds", 0) + 1; return [("open", l["cp"], K, -1, l["e"], 1)]
    return None


@strat("V131-2", "Selling overpriced options with the trend (Suhas / Saharsh, Deepak Wadhwa)", "sell",
       P=dict(maxn=1, stop=115.0), manage=_v131,
       notes="From 9:30, every 15 minutes: when this week's option of about Rs 50 costs at least 50/30 of its fair value, it is sold with the hourly trend: the put in a rising market, the call in a "
             "falling one, both without a trend. It is held to 3:15 pm of the expiry day and bought back when its price has doubled. While the trend holds and the last sold option "
             "has halved, another one of about Rs 50 is added, at most twice. Everything is closed when the position is down 115 points.",
       filled="The video tells the habits of the trader, not a rule. Its one example, 'worth 30, trades at 50', is the entry test; fair value is worked out from how much NIFTY really moved in the "
              "last 20 days. Direction (hourly average of 20 candles), the option of Rs 50, the stop at double and the two additions are ours. The monthly limit of 5% became 5% of "
              "Rs 1.5 lakh for each position.")
def _(D, Q):
    out = []
    for m in range(T("09:30") - 1, T("14:45"), 15):
        t, L = _over(D, m)
        if L: out.append(legs_intent(m, [(cp, K, -1) for cp, K in L], dir=t, leg_stop=1.0, cstop_pts=Q["stop"], carry="expiry", tag="overpriced option sold")); break
    return out


@strat("V163", "Iron condor by delta on the later expiry (Dhan)", "hedged",
       P=dict(expiry="next", maxn=1, ds=.32, db=.16),
       notes="After a sideways day, at 9:30, next week's call and put with a delta of about 0.32 are sold and those with about 0.16 are bought, in strikes of round hundreds. It is only opened when at least "
             "six sessions are left and the largest loss is at most twice the premium received. Booked at 62% of the premium; closed at a loss equal to the premium, when one sold option "
             "costs 2.25 times its price, or about two sessions before its expiry.",
       filled="Taught one to two months before a monthly expiry: next week's options stand in, and 'out ten days before' became two sessions. 'Sideways' is a day before whose candle body "
              "is under half its range. Of the two stops both are used: the loss equal to the profit, and 2.2 to 2.3 times the sold price, where the trader leaves the whole position. "
              "The optional removal of the put side in a bearish market is left out, as the video calls it not required.")
def _(D, Q):
    n = E.sessions_to(D.d, D.next); m = T("09:30") - 1
    if D.next == D.near or n < 6 or P.day_kind(D) != 0: return []
    a, b = (_by_delta(D, s, m, Q["ds"], 1, 100) for s in (1, -1)); c, d = (_by_delta(D, s, m, Q["db"], 1, 100) for s in (1, -1))
    if None in (a, b, c, d): return []
    c, d = c if c > a else _wing(D, 1, a, 100, m, 1), d if d < b else _wing(D, -1, b, 100, m, 1)
    if c is None or d is None: return []
    L = [(1, a, -1), (-1, b, -1), (1, c, 1), (-1, d, 1)]; cr = _sum(D, L, m, 1)
    if not cr > 0 or max(c - a, b - d) - cr > 2 * cr: return []
    return [legs_intent(m, L, comb_tgt=.62, comb_stop=1.0, leg_stop=1.25, all_out=True, carry=n - 2, tag="iron condor by delta")]


@strat("V169", "Three put calendars and a long straddle (Chirag Jain)", "hedged",
       P=dict(expiry="next", maxn=1),
       notes="On the first morning of a new weekly cycle at 9:30 next week's call and put of the nearest round hundred are bought. Put calendars are added 200 points above, 100 below and 400 below "
             "that strike: this week's put is sold and next week's put of the same strike is bought. At 3:15 pm on the day this week's options expire everything is closed, and the "
             "next morning the same position is set up again. There is no stop: the loss is limited to the premium paid.",
       filled="The three strikes are the ones named in the video (25,200, 24,900 and 24,600 with a straddle at 25,000). The side is unclear in the captions: puts, as the trader speaks of the put side. The "
              "trader keeps the position for months and rolls only the sold options each week; we can only see two expiries, so the whole position is renewed every week. "
              "The entry time is ours; no target is taught.")
def _(D, Q):
    m = T("09:30") - 1; K = _near([k for k in D.strikes(m, 1) if k % 100 == 0], D.Cf[m]) if P.new_week(D) and D.next != D.near else None
    if K is None: return []
    ks = [_near([k for k in D.strikes() if D.quoted(-1, k, m, 0) and D.quoted(-1, k, m, 1)], K + x) for x in (200, -100, -400)]
    if None in ks or len(set(ks)) < 3: return []
    return [legs_intent(m, [(1, K, 1, 1), (-1, K, 1, 1)] + [g for k in ks for g in ((-1, k, -1, 0), (-1, k, 1, 1))], carry="expiry", tag="straddle and three put calendars")]


@strat("V179", "Debit spread: ATM bought, the strike at half the price sold (marketfeed Telugu)", "hedged",
       P=dict(expiry="next", maxn=1, at="13:00"),
       notes="At 1 pm, when the direction is clear, next week's ATM call is bought and the call that costs about half as much is sold; in a falling market the same with puts. "
             "Both are closed together on NIFTY's chart: at the stop just beyond the nearest support or resistance, at a target of twice that risk, or at 3:15 pm two sessions later.",
       filled="The trader leaves the view to the viewer. Here it is clear when the 15-minute trend (price beyond a rising or falling average of 20 candles) and the daily one (yesterday's close "
              "against its 20-day average) agree. The stop level is not given: the next level at least 30 points away, at most 75. The target and the two "
              "sessions (from 'intraday or 2 to 3 days') are ours too.")
def _(D, Q):
    m = T(Q["at"]) - 1; s = P.trend(D, m)
    if not s or s != P.day_view(D) or D.next == D.near: return []
    K = P.strike(D, s, m, 0, 1); a = P.prem(D, s, K, m, 1) if K else np.nan; w = _beyond(D, s, K, m, 1, a / 2) if a == a else None
    if w is None: return []
    c = float(D.Cf[m]); up, dn = P.around(P.sr(D, m), c, 30); lv = dn if s > 0 else up; r = min(max(s * (c - lv) + 1, 30), 75) if lv == lv else 75.0
    return [legs_intent(m, [(s, K, 1), (s, w, -1)], dir=s, ref=c, istop=c - s * r, itgt=c + s * 2 * r, carry=2, tag="bull call spread" if s > 0 else "bear put spread")]


@strat("V209", "Short ATM pair with double wings, expiry to expiry (Stockan)", "hedged",
       P=dict(expiry="next", days="exp_only", maxn=1, goal=147.0),
       notes="At 9:30 on the weekly expiry day, next week's ATM call and put are sold, one lot each, and two lots each of the call and the put 200 points away are bought. If the bought options cost more "
             "than the sold ones bring in, they are moved further out in steps of 50, up to 300 points; if that is not enough there is no trade. A big move either way makes the profit. "
             "Booked at 147 points, else closed at 9:25 on the next expiry day, before the new position.",
       filled="The payoff graph 'without a loss at the sides' is read as: the bought options cost no more than the sold ones. The target is the Rs 11,000 shown in one of the tests, on a lot of "
              "75. No stop is taught, as the structure caps the loss. The trader leaves before the end of the expiry day; we leave that morning, so that the "
              "next position can start at 9:30.")
def _(D, Q):
    m = T("09:30") - 1; K = _near(D.strikes(m, 1), D.Cf[m]) if D.next != D.near else None
    if K is None: return []
    for w in (200, 250, 300):
        L = [(1, K, -1), (-1, K, -1), (1, K + w, 1, 1, 2), (-1, K - w, 1, 1, 2)]
        if D.quoted(1, K + w, m, 1) and D.quoted(-1, K - w, m, 1) and _sum(D, L, m, 1) >= 0:
            return [legs_intent(m, L, ctgt_pts=Q["goal"], carry="expiry", x_next="09:25", tag=f"double wings {w} points away")]
    return []


def _v215(D, Q, pos, m):
    if D.is_exp and m >= T("15:10"): return None
    for i, l in _live(pos, sd=-1):
        if pos.price(i, m) >= 2 * l["in"]:
            cp = l["cp"]; K = _otm(D, cp, m, Q["rs"], l["e"], 50); w = _wing(D, cp, K, Q["wing"], m, l["e"]) if K is not None else None
            out = [("close", j, "price doubled: side renewed") for j, x in _live(pos, cp)]
            return out + ([("open", cp, K, -1, l["e"], 1), ("open", cp, w, 1, l["e"], 1)] if w is not None and K != l["K"] else [])
    return None


@strat("V215", "Weekly iron condor, a side renewed when its price doubles (marketfeed Telugu)", "hedged",
       P=dict(maxn=1, rs=11.0, wing=200, stop=15.0), manage=_v215,
       notes="On the first morning of a new weekly cycle at 9:30 this week's call and put of about Rs 11 are sold and a call and a put 200 points further out are bought. When a sold option has doubled, it "
             "and its hedge are closed and a fresh option of about Rs 11 with a new hedge is sold on that side, as often as needed. Everything is closed at a loss of 15 points (1% of "
             "Rs 1 lakh), otherwise at 3:15 pm of the expiry day. There is no target: the premium is kept.",
       filled="The time (9:30) is ours. The trader names a premium of Rs 20 and of Rs 25 to 30 for the adjustment: 'doubled' is used. The distance by India VIX (500 points at 11, 1,000 at 15 to "
              "16) cannot be followed, as only strikes about 500 points away are recorded: the price of Rs 10 to 12 decides, and when nothing is that cheap the nearest price "
              "is taken. The wing is then also the farthest strike we have.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; L = []
    for cp in (1, -1):
        K = _otm(D, cp, m, Q["rs"], 0, 50); w = _wing(D, cp, K, Q["wing"], m, 0) if K is not None else None
        if w is None: return []
        L += [(cp, K, -1), (cp, w, 1)]
    return [legs_intent(m, L, cstop_pts=Q["stop"], carry="expiry", tag="weekly iron condor")]


def _s224(D, m):
    """+1 / -1: the 2-hour candle that ended at minute m is the first completely above / below the EMA 7; else 0"""
    if m not in ENDS: return 0
    B = _two(D); i = B["off"] + ENDS.index(m); e = B.setdefault("ema7", E.ema(B["c"], 7)); full = lambda j: 1 if B["l"][j] > e[j] else -1 if B["h"][j] < e[j] else 0
    s = full(i); j = next((q for q in range(i - 1, -1, -1) if np.isfinite(B["c"][q])), -1); return s if s and j >= 0 and full(j) != s else 0


def _v224(D, Q, pos, m):
    if _s224(D, m) == -pos.s: return "opposite signal"
    if (m + 1) % 15 or pos.x.get("rolled") or (min(l["exp"] for l in pos.legs) == D.d and m >= T("14:45")): return None
    (i, a), (j, b) = (0, pos.legs[0]), (1, pos.legs[1]); s, e = pos.s, b["e"]; p = pos.price(j, m); cost = -pos.credit
    v = [k for k in D.strikes() if 0 < s * (k - a["K"]) < s * (b["K"] - a["K"]) and D.quoted(s, k, m, e) and P.prem(D, s, k, m, e) >= cost + p + 1]
    if not v: return None
    pos.x["rolled"] = 1; return [("close", j, "moved closer: no loss possible"), ("open", s, max(v) if s > 0 else min(v), -1, e, 1)]


@strat("V224", "Life Support 2.0: 2-hour candle clear of the EMA 7 (PaisaToBanega)", "hedged",
       P=dict(maxn=2, near=250, far=650), manage=_v224,
       notes="2-hour NIFTY candles with the 7 EMA. When the first whole candle after a crossing one has formed completely above the average, the call 250 points above NIFTY is bought and the one 650 points above is "
             "sold; the mirror below it uses puts. Out when the low (high) of that candle breaks, 12 points later if it is a doji. As soon as a closer strike pays for the whole cost, "
             "the sold option is moved there, so the trade can no longer lose. Closed at three times the cost, on the opposite signal, or on the expiry day at 3:15 pm.",
       filled="Options about 650 points away are not recorded: the farthest strike we have (about 500 points) is sold instead. The expiry is this week's when at least six days are left, else "
              "next week's. When to move the sold option is not said: at the first quarter hour in which it covers the cost. The target stands for the trader's 8 to 10% profit against a loss of 2 to 4%.")
def _(D, Q):
    from datetime import date
    e = 0 if (date.fromisoformat(D.near) - date.fromisoformat(D.d)).days >= 6 else 1; out = []; B = _two(D)
    for m in ENDS:
        if m > D.upto or not np.isfinite(D.Cf[m]): break
        s = _s224(D, m)
        if not s: continue
        a = P.strike(D, s, m, Q["near"], e); b = P.strike(D, s, m, Q["far"], e)
        if a is None or b is None or s * (b - a) < 100: continue
        i = B["off"] + ENDS.index(m); o, h, l, c = (float(B[k][i]) for k in "ohlc"); st = (l if s > 0 else h) - s * (12 if abs(c - o) <= .15 * (h - l) else 0); debit = -_sum(D, [(s, a, 1), (s, b, -1)], m, e)
        if not debit > 0 or s * (D.Cf[m] - st) < 3: continue
        out.append(legs_intent(m, [(s, a, 1, e), (s, b, -1, e)], dir=s, ref=float(D.Cf[m]), istop=st, ctgt_pts=3 * debit, carry="expiry", tag="candle clear above the EMA" if s > 0 else "candle clear below the EMA"))
    return out


def _v241(D, Q, pos, m):
    if pos.x.get("part") or not (pos.pnl(m) >= 5 * Q["goal"] or (D.dte == 1 and m == EVE)): return None
    pos.x["part"] = 1; return [("close", i, "four of five lots booked") for i, l in _live(pos) if l["lots"] == 4]


@strat("V241", "Weekly far strangle with next week's wings (The Option School)", "hedged",
       P=dict(maxn=1, goal=83.0), manage=_v241,
       notes="On the first morning of a new weekly cycle at 9:30 this week's call and put 400 points away from NIFTY are sold, and next week's call and put 100 points further out are bought, five lots of each. "
             "Four of the five lots are closed when the position makes 83 points a lot (about 5% of the margin), at the latest at 3:15 pm on the day before the expiry. The last lot is closed "
             "at 3:15 pm of the expiry day. No stop is taught.",
       filled="How the strikes were chosen is not said: in the example they stand 400 points on each side of the middle. The Rs 27,000 booked on five lots of 65 are the 83 points. The trader says such a wide "
              "trade is not there every week and likes a high VIX, but gives no rule for skipping: it is opened every week. When NIFTY has moved close to the edge "
              "of the recorded strikes, the farthest one is bought.")
def _(D, Q):
    if not P.new_week(D) or D.next == D.near: return []
    m = T("09:30") - 1; K = {s: P.strike(D, s, m, 400, 0) for s in (1, -1)}
    if None in K.values(): return []
    w = {s: _wing(D, s, K[s], 100, m, 1) for s in (1, -1)}
    if None in w.values(): return []
    return [legs_intent(m, [g for n in (4, 1) for s in (1, -1) for g in ((s, K[s], -1, 0, n), (s, w[s], 1, 1, n))], carry="expiry", tag="far strangle, next week's wings")]


def _touch_buy(D, pos, m, key="cap", last="15:00"):
    """NIFTY at a sold strike: one more option bought beyond it (once a side) -> action or None"""
    if min(l["exp"] for l in pos.legs) == D.d and m >= T(last): return None
    for i, l in _live(pos, sd=-1):
        cp, K = l["cp"], l["K"]
        if cp * (D.Cf[m] - K) >= 0 and not pos.x.get(f"{key}{cp}"):
            w = P.strike(D, cp, m, 0, l["e"], px=K + cp * 50)
            if w is not None and cp * (w - K) >= 0: pos.x[f"{key}{cp}"] = 1; return [("open", cp, w, 1, l["e"], 1)]
    return None


@strat("V244", "Batman: one bought, two sold on both sides (The Option School)", "hedged",
       P=dict(expiry="next", maxn=1, delta=.32, width=200, goal=.47), manage=lambda D, Q, pos, m: _touch_buy(D, pos, m),
       notes="On the first morning of a new weekly cycle at 9:30 next week's call and put with a delta of about 0.32 are bought, one lot each, and two lots each of the call and put 200 points further out are sold. "
             "When NIFTY reaches a sold strike, one more option is bought just beyond it, so that side is covered. Booked at a profit of 47% of the bought call's price, "
             "else held to 3:15 pm of the expiry day. No stop, as taught.",
       filled="Taught on the monthly series with 300 points between the strikes: next week's options stand in, and the distance shrinks with the time to 200. The profit is the example's: "
              "Rs 23,000 on four lots with a bought call of Rs 186. How the trader adjusts at the sold strikes is only in a paid course: the bought option is ours, "
              "after their own remark that cheap far options cap the loss.")
def _(D, Q):
    m = T("09:30") - 1
    if not P.new_week(D) or D.next == D.near: return []
    a, b = _by_delta(D, 1, m, Q["delta"], 1), _by_delta(D, -1, m, Q["delta"], 1)
    if a is None or b is None: return []
    c, d = _wing(D, 1, a, Q["width"], m, 1), _wing(D, -1, b, Q["width"], m, 1)
    if c is None or d is None: return []
    return [legs_intent(m, [(1, a, 1, 1, 1), (-1, b, 1, 1, 1), (1, c, -1, 1, 2), (-1, d, -1, 1, 2)], ctgt_pts=Q["goal"] * P.prem(D, 1, a, m, 1), carry="expiry", tag="1:2 on both sides")]


def _s246(D, m):
    """+1 / -1: the 2-hour candle that ended at minute m closed above / below the average of the last 9 closes"""
    if m not in ENDS: return 0
    B = _two(D); i = B["off"] + ENDS.index(m); a = B.setdefault("sma9", E.sma(B["c"], 9)); return int(np.sign(np.nan_to_num(B["c"][i] - a[i])))


def _v246(D, Q, pos, m):
    if m == ENDS[2] and D.before_exp and pos.legs[0]["exp"] == D.near: return "rolled before the expiry"
    return "2-hour close on the other side" if _s246(D, m) == -pos.s else None


@strat("V246", "2-hour SMA 9 flip, option of Rs 80 to 100 sold with a hedge (IBBM Academy)", "hedged",
       P=dict(maxn=3), manage=_v246,
       notes="Three 2-hour NIFTY candles a day, decided at 11:15, 1:15 and 3:15. A close below the average of the last 9 closes sells an out-of-the-money call of Rs 80 to 100 and buys a call about 500 points further "
             "as the hedge; a close above it closes that and does the same with puts. This week's options, or next week's when none costs that much. At 3:15 pm "
             "on the day before the expiry the position is closed and next week's option is sold instead. No other stop and no target. Nothing new on Budget day (1 February).",
       filled="The rule is complete; only details are ours. 'Known events' other than the Budget have no calendar here, so they are traded. Strikes are recorded about 500 points around NIFTY, so "
              "the hedge is the farthest one there is, often 200 to 350 points beyond the sold strike. If no option costs Rs 80 to 100, the one nearest to Rs 90 is sold.")
def _(D, Q):
    if D.d[5:] == "02-01": return []
    out = []
    for m in ENDS:
        if m > D.upto: break
        s = _s246(D, m)
        if not s: continue
        nx = D.is_exp or D.before_exp; K = None
        for e, lo, hi in ([] if nx else [(0, 80, 100)]) + [(1, 80, 100), (1, 0, 1e9)]:
            K = _otm(D, -s, m, 90.0, e, 50, 50, lo, hi)
            if K is not None: break
        w = _wing(D, -s, K, 500, m, e) if K is not None else None
        if w is not None: out.append(legs_intent(m, [(-s, K, -1, e), (-s, w, 1, e)], dir=s, carry="expiry", tag="close above the average: put sold" if s > 0 else "close below the average: call sold"))
    return out


def _v247(D, Q, pos, m):
    B = D.bars(5); j = B.at(m); a = (pos.m0 + 1) // 5
    return "candle closed beyond the entry candle" if j > a and B.e[j] == m and (B.c[j] < B.l[a] if pos.s > 0 else B.c[j] > B.h[a]) else None


@strat("V247", "Three-leg trend trade with a fixed loss (Telugu Trader Aryan)", "hedged",
       P=dict(maxn=1, loss=47.0), manage=_v247,
       notes="Between 10:00 and 10:30, when NIFTY trends up, this week's ATM call is bought, the ATM put is sold and a deeper in-the-money put is bought, all at once; in a falling market the mirror. The three together "
             "can lose about 47 points (Rs 3,500 a lot) and gain without a limit. Closed when a 5-minute candle closes below the low (above the high) of the first candle after "
             "the entry, else at 3:15 pm. No target.",
       filled="'Strongly trending' is read from the 15-minute chart: price beyond a rising or falling average of 20 candles. The distance of the in-the-money option is unclear in the captions: the "
              "strike is chosen so that the largest loss is the Rs 3,500 named, on a lot of 75. The 5-minute candle is ours. One lot every day; the swing version with "
              "monthly options and the bigger size on expiry days are left out.")
def _(D, Q):
    for m in range(T("10:00") - 1, T("10:30"), 5):
        s = P.trend(D, m)
        if not s: continue
        K = _near(D.strikes(m), D.Cf[m]); v = [(abs(P.prem(D, s, k, m) - Q["loss"]), k) for k in D.strikes(m) if s * (k - K) > 0] if K else []; v = [x for x in v if x[0] == x[0]]
        return [legs_intent(m, [(s, K, 1), (-s, K, -1), (-s, min(v)[1], 1)], dir=s, tag="trend up" if s > 0 else "trend down")] if v else []
    return []


@strat("V249", "Iron fly at the price expected at the expiry (Pushkar Raj Thakur; Ethereum rule on NIFTY)", "hedged",
       P=dict(expiry="next", maxn=1),
       notes="On the first morning of a new weekly cycle at 9:30 next week's call and put are sold at the strike where NIFTY is expected to be at the expiry: a third of the straddle's price above NIFTY in a rising "
             "market, below it in a falling one. A call and a put as far away as the premium received are bought. Held to 3:15 pm of the expiry day, without a stop or a target.",
       filled="Taught on Ethereum options a month before their expiry: NIFTY's options of next week stand in, with the distances of the example in proportion (price 2,400, strike 2,300, premium and wings 300). "
              "The trader's view is a guess, they say so themselves: here it is yesterday's close against its 20-day average. The optional wings are bought, as the "
              "title of the method has them.")
def _(D, Q):
    m = T("09:30") - 1; s = P.day_view(D); a = _near(D.strikes(m, 1), D.Cf[m]) if s and P.new_week(D) and D.next != D.near else None
    if a is None: return []
    x = _sum(D, [(1, a, -1), (-1, a, -1)], m, 1); K = _near(D.strikes(m, 1), D.Cf[m] + s * x / 3); t = _sum(D, [(1, K, -1), (-1, K, -1)], m, 1)
    if t != t: return []
    u, d = _wing(D, 1, K, t, m, 1), _wing(D, -1, K, t, m, 1)
    return [legs_intent(m, [(1, K, -1), (-1, K, -1), (1, u, 1), (-1, d, 1)], carry="expiry", tag="iron fly above the price" if s > 0 else "iron fly below the price")] if u and d else []


# ------------------------------------------------------------------------------------------------------ part 3
def _big(D, m, nd=20):
    """the big support and resistance levels: hourly swing points of the last 20 sessions, yesterday's high, low and close"""
    return P.sr(D, m, tf=60, nd=nd, rounds=False, own=False)


@strat("V265", "This week's put sold at the expected level, next week's bought (TradeMaster Edutech)", "hedged",
       P=dict(maxn=1, rs=25.0),
       notes="Three or four sessions before the expiry, at 9:30, with a bearish view: this week's put of about Rs 25 is sold, at the level NIFTY may fall to, and next week's put that costs about the same is "
             "bought, so a rise costs next to nothing. The mirror with calls is played with a bullish view. When NIFTY reaches the sold strike the profit is booked, else both are "
             "closed at 3:15 pm of this week's expiry day. There is no stop, as taught.",
       filled="The expected range comes from another video: the option of Rs 25, the example's price, marks the level. The view is yesterday's close against its 20-day average. The captions are unclear on "
              "the price of the bought put (125 or 25): the one that costs as much as the sold one is used, because the trader says a rise must not lose. If it lies "
              "beyond the recorded strikes, the farthest one is bought and the position costs a little.")
def _(D, Q):
    if D.dte not in (3, 4) or D.next == D.near: return []
    m = T("09:30") - 1; s = P.day_view(D); K = _otm(D, s, m, Q["rs"], 0) if s else None
    if K is None: return []
    w = _otm(D, s, m, P.prem(D, s, K, m, 0), 1); c = float(D.Cf[m])
    return [legs_intent(m, [(s, K, -1, 0), (s, w, 1, 1)], dir=s, ref=c, itgt=float(K), carry="expiry", tag=f"expected at {K}")] if w is not None else []


@strat("V268", "Two puts and a long future for the week (Study Nifty Malayalam)", "hedged",
       P=dict(maxn=1, goal=40.0, stop=84.0),
       notes="On the first morning of a new weekly cycle at 9:20 this week's ATM put and the put one strike in the money are bought together with one long NIFTY future. Everything is closed at a profit of 40 points "
             "(5% of Rs 60,000), at a loss of 84 points (10.5%), or at 3:15 pm of the expiry day. After that nothing is done until the next weekly cycle.",
       filled="The future is played as next week's ATM call bought and put sold, which together move like one. The 5% and the 10 to 11% are taken of the Rs 60,000 the trader used in the back-test, on "
              "a lot of 75. The minute is garbled in the captions (between 9:15 and 9:30): 9:20. What happens when neither is reached is not said: out on the expiry day. The version with a call is unclear "
              "and left out.")
def _(D, Q):
    if not P.new_week(D) or D.next == D.near: return []
    m = T("09:20") - 1; K = _near([k for k in D.strikes(m, 0) if D.quoted(1, k, m, 1) and D.quoted(-1, k, m, 1)], D.Cf[m])
    if K is None or not D.quoted(-1, K + 50, m, 0): return []
    return [legs_intent(m, [(-1, K, 1, 0), (-1, K + 50, 1, 0), (1, K, 1, 1), (-1, K, -1, 1)], ctgt_pts=Q["goal"], cstop_pts=Q["stop"], carry="expiry", tag="two puts and a future")]


@strat("V272-2", "Iron condor when a high VIX is falling (Ganesh Sharma)", "hedged",
       P=dict(maxn=1, vix_min=22, vix_max=30),
       notes="Between 9:30 and 2:45 pm, when India VIX stands between 22 and 30 but is falling (below yesterday's close and below today's first value), this week's call at the strike with the most open calls and the put at the "
             "strike with the most open puts are sold, with a call and a put 200 points further out bought. Everything is closed at 3:15 pm. No stop: the bought options cap the loss. "
             "It trades rarely, because the VIX is seldom that high.",
       filled="The video gives the idea only: strikes inside the range of the open interest, no stop, no exit. The sold strikes are the two walls themselves, at least one strike out of the money; the "
              "200-point wings, the time window and the exit at 3:15 pm are ours. Above 30 the trader looks for other trades, so nothing is sold. The volume "
              "profile is not used: NIFTY has no volume of its own.")
def _(D, Q):
    y = D.vx.PC if D.vx is not None else np.nan; f = np.flatnonzero(np.isfinite(D.vix))
    for m in range(T("09:30") - 1, T("14:45"), 15):
        if m > D.upto: break
        v = D.vix[m]
        if not (22 <= v <= 30 and v < D.vix[f[0]] and not v >= y): continue
        a, b = P.walls(D, m); c = D.Cf[m]
        if a is None or b is None or not b < c < a: continue
        u, d = _wing(D, 1, a, 200, m, 0), _wing(D, -1, b, 200, m, 0)
        if u and d: return [legs_intent(m, [(1, a, -1), (-1, b, -1), (1, u, 1), (-1, d, 1)], tag=f"VIX {v:.0f} and falling")]
    return []


@strat("V284", "Batman double ratio without adjustment (Theta Gainers)", "hedged",
       P=dict(maxn=1, comb_tgt=1.0, comb_stop=1.0),
       notes="On the first morning of a new weekly cycle at 9:30, on each side, one option with a delta of about 0.20 is bought and two with about 0.16 are sold. It is closed when it has made the profit of the centre (the "
             "whole premium received), at a loss of the same size at any time, or at 3:15 pm of the expiry day. It is never adjusted.",
       filled="Taught 40 to 50 days before the expiry with a centre profit of about 4% of the margin: monthly options are not recorded, so this week's stand in, and the centre profit is the net premium. Next week's "
              "strikes of 0.16 would lie at the edge of what we record. The trader shifts a side by eye to make the graph even: here the deltas alone decide. If both deltas fall on one strike, the "
              "sold one is the next further out.")
def _(D, Q):
    if not P.new_week(D): return []
    m = T("09:30") - 1; L = []
    for s in (1, -1):
        a = _by_delta(D, s, m, .20); b = _by_delta(D, s, m, .16)
        if a is None or b is None: return []
        if s * (b - a) <= 0: b = a + s * 50
        if not D.quoted(s, b, m): return []
        L += [(s, a, 1, 0, 1), (s, b, -1, 0, 2)]
    return [legs_intent(m, L, carry="expiry", tag="batman")] if _sum(D, L, m, 0) > 0 else []


@strat("V285", "Put sold at a big support after a gap down, hedged (Jabalpur Share Bazar)", "hedged",
       P=dict(maxn=1, comb_tgt=.75, near_=75.0),
       notes="After a fall of several days NIFTY opens with a gap down near a big support, and at that strike more puts than calls are open. Then at 9:30 the put just in the money is sold, a call of about Rs 25 is sold, "
             "and both get a cheap bought option as hedge. Booked at 75% of the net premium, else closed at 3:15 pm of the expiry day. The mirror at a big "
             "resistance after a gap up sells the call and a far put. No stop is taught.",
       filled="The support was read by eye: here an hourly turning point of the last 20 sessions (or yesterday's high, low or close) within 75 points of NIFTY. 'Fell for three to four days' means yesterday's close is below the one three days "
              "earlier. The hedges are the options near Rs 10. This week's options, next week's when less than two sessions are left. The 75% is the 200 to 250 of 290 points planned on the "
              "Sensex put; Sensex is not recorded. The trader's adjustments are only in a paid class. The mirror is ours.")
def _(D, Q):
    s = -P.gap_kind(D); m = T("09:30") - 1; dd = D.daily_series(4)[:, 3]
    if not s or len(dd) < 4 or s * (dd[-1] - dd[0]) >= 0: return []
    c = float(D.Cf[m]); lv = _near(_big(D, m), c); e = 0 if D.dte >= 2 else 1
    if lv is None or abs(c - lv) > Q["near_"]: return []
    k = _near(D.strikes(m), lv); co, po = (P.oi_at(D, x, k, m) for x in (1, -1))
    if not s * (po - co) > 0: return []
    K = int(math.ceil(c / 50) if s > 0 else math.floor(c / 50)) * 50
    if not D.quoted(-s, K, m, e): return []
    w = _beyond(D, -s, K, m, e, 10); f = _otm(D, s, m, 25.0, e, 50); g = _beyond(D, s, f, m, e, 10) if f is not None else None
    if w is None or g is None: return []
    return [legs_intent(m, [(-s, K, -1, e), (-s, w, 1, e), (s, f, -1, e), (s, g, 1, e)], dir=s, carry="expiry", tag=f"{'support' if s > 0 else 'resistance'} {lv:.0f} after a gap")]


def _synth(D, m, s, e=1, lots=1):
    """a NIFTY future from options: ATM call and put of expiry e, bought (s 1) or sold (s -1)"""
    K = _near(D.strikes(m, e), D.Cf[m]); return None if K is None else [(1, K, s, e, lots), (-1, K, -s, e, lots)]


def _g290(D, m, ref=None):
    """how much NIFTY is dearer than Bank Nifty against their usual ratio (the average of the last 20 closes), in %; and that average"""
    if D.bn is None or not np.isfinite(D.bn.Cf[m]): return np.nan, np.nan
    if ref is None: ref = float(np.nanmean(D.daily_series(20)[:, 3] / D.bn.daily_series(20)[:, 3]))
    return 100 * (D.Cf[m] / D.bn.Cf[m] / ref - 1), ref


def _v290(D, Q, pos, m):
    x = pos.x
    if "ref" not in x: g, x["ref"] = _g290(D, m); x["g0"] = abs(g) if g == g else Q["gap"]; return None
    g = -pos.s * _g290(D, m, x["ref"])[0]
    if not g == g: return None
    if g <= .2: return "gap closed"
    if pos.days >= 5 and g <= .5 * x["g0"]: return "half the gap closed after a week"
    if g >= x["g0"] + Q["more"] and not x.get("added") and T("09:30") <= m < T("14:45") and min(l["exp"] for l in pos.legs) > D.d:
        L = _synth(D, m, pos.s, pos.legs[0]["e"], 2)
        if L: x["added"] = 1; return [("open",) + g_ for g_ in L]
    return None


@strat("V290", "Value gap between two indices, NIFTY side (Pushkar Raj Thakur)", "hedged",
       P=dict(expiry="next", maxn=1, gap=1.5, more=.9), manage=_v290,
       notes="When NIFTY has become 1.5% dearer than Bank Nifty against their usual ratio, NIFTY is sold for two lots; when it is 1.5% cheaper it is bought. The trade is closed when the gap is nearly gone, "
             "after a week when half of it is gone, or on the expiry day at 3:15 pm. If the gap widens by another 0.9%, two more lots are added once. No stop, as taught. Looked at every half hour from 9:30 to 2:30 pm.",
       filled="Taught with NIFTY against Sensex: Sensex is not recorded, so Bank Nifty measures the gap, against the average ratio of the last 20 sessions. We can hold only NIFTY, so the other half of the pair is missing "
              "and this trade carries NIFTY's whole move: a real difference from the video. The future is next week's ATM call and put, one bought and one sold. Rs 30,000 to 40,000 on Rs 22 lakh are the "
              "1.5%, the example's widening from 22,000 to 42,000 the 0.9%. It opens only when the two indices have drifted apart.")
def _(D, Q):
    out = []
    if D.next == D.near: return out
    for m in range(T("09:30") - 1, T("14:45"), 30):
        if m > D.upto: break
        g, _r = _g290(D, m); s = -1 if g >= Q["gap"] else 1 if g <= -Q["gap"] else 0; L = _synth(D, m, s, 1, 2) if s else None
        if L: out.append(legs_intent(m, L, dir=s, carry="expiry", tag="NIFTY dearer: sold" if s < 0 else "NIFTY cheaper: bought"))
    return out


def _v292(D, Q, pos, m):
    l = pos.legs[0]; return "bought strike in the money" if l["cp"] * (D.Cf[m] - l["K"]) > 0 and pos.pnl(m) > 0 else None


@strat("V292", "Half-premium spread with the next strike, renewed on profit (PaisaToBanega)", "hedged",
       P=dict(maxn=3, comb_stop=.8), manage=_v292,
       notes="Direction from 2-hour NIFTY candles: the 9 EMA above or below the 21 EMA. At 10:00 the option that costs at most half the ATM option is bought and the very next strike is sold. When the bought strike is in "
             "the money and the spread is in profit it is closed, and a new one is opened at the next quarter hour from the market as it stands then. Out at a loss of 80% of the cost, or at 3:15 pm of the "
             "expiry day.",
       filled="The trader leaves the direction to the viewer and shows an EMA crossover on 2-hour candles once: 9 and 21 are our lengths. This week's options are used while more than four days are left, "
              "else next week's, as the trader avoids an expiry of four days. A good profit is not defined: the bought strike in the money, with a gain, is the sign the trader names. At most three "
              "spreads a day.")
def _(D, Q):
    from datetime import date
    B = _two(D); c = B["c"]; a, b = B.setdefault("e9", E.ema(c, 9)), B.setdefault("e21", E.ema(c, 21)); e = 0 if (date.fromisoformat(D.near) - date.fromisoformat(D.d)).days > 4 else 1; out = []
    for m in range(T("10:00") - 1, T("15:00"), 15):
        if m > D.upto: break
        i = B["off"] + sum(z <= m for z in ENDS) - 1; j = next((q for q in range(i, -1, -1) if np.isfinite(a[q]) and np.isfinite(b[q])), None)
        s = int(np.sign(a[j] - b[j])) if j is not None else 0; K0 = _near(D.strikes(m, e), D.Cf[m])
        if not s or K0 is None: continue
        half = P.prem(D, s, K0, m, e) / 2; v = [k for k in D.strikes() if s * (k - K0) > 0 and D.quoted(s, k, m, e) and D.quoted(s, k + s * 50, m, e) and P.prem(D, s, k, m, e) <= half]
        if v: K = min(v, key=lambda k: s * k); out.append(legs_intent(m, [(s, K, 1, e), (s, K + s * 50, -1, e)], dir=s, carry="expiry", tag="half-premium spread" if not out and m < T("10:00") else "spread renewed", **({} if m < T("10:00") else {"after": "in the money"})))
    return out


@strat("V296", "Covered call and covered put side by side (Pushkar Raj Thakur; gold and Bitcoin rule on NIFTY)", "hedged",
       P=dict(maxn=1),
       notes="On the first morning of a new weekly cycle at 9:30 this week's call one strike above NIFTY and the put one strike below are sold. Next week's ATM call and put are bought and stand for the long and the short future "
             "that cover them. At 3:15 pm on the expiry day of the sold options everything is closed, and it is set up again the next morning. No stop, as taught.",
       filled="Taught on gold and Bitcoin with options that expire the next day: NIFTY's shortest options are weekly, so the sale is repeated weekly. A long and a short NIFTY future at the same time would only cancel each "
              "other, so a bought call and a bought put take their places; they also limit the loss, which the video does not have. The strikes are the 'one above, one below' the trader names. The entry time is ours.")
def _(D, Q):
    m = T("09:30") - 1; K = _near(D.strikes(m, 1), D.Cf[m]) if P.new_week(D) and D.next != D.near else None
    if K is None or not D.quoted(1, K + 50, m, 0) or not D.quoted(-1, K - 50, m, 0): return []
    return [legs_intent(m, [(1, K + 50, -1, 0), (-1, K - 50, -1, 0), (1, K, 1, 1), (-1, K, 1, 1)], carry="expiry", tag="covered call and covered put")]


def _g300(D, m, base=None):
    """NIFTY's return minus Bank Nifty's since the close 20 sessions ago, in %; and the two closes"""
    if D.bn is None or not np.isfinite(D.bn.Cf[m]): return np.nan, None
    if base is None: base = [float(D.daily(20)[3]), float(D.bn.daily(20)[3])]
    return 100 * (D.Cf[m] / base[0] - D.bn.Cf[m] / base[1]), base


def _v300(D, Q, pos, m):
    x = pos.x
    if not x.get("base"): g, x["base"] = _g300(D, m); x["g0"] = abs(g) if g == g else Q["gap"]; return None
    g = -pos.s * _g300(D, m, x["base"])[0]; return "gap shrunk to a quarter" if g <= .25 * x["g0"] else None


@strat("V300", "NIFTY against Bank Nifty, the one that ran ahead is sold (Pushkar Raj Thakur)", "hedged",
       P=dict(expiry="next", maxn=1, gap=2.0), manage=_v300,
       notes="At 9:30 the gain of NIFTY and of Bank Nifty over the last 20 sessions is compared. When NIFTY is at least 2% ahead, a NIFTY future is sold; when it is at least 2% behind, one is bought. The trade is closed when "
             "the gap has shrunk to a quarter of what it was at the entry, or on the expiry day at 3:15 pm; if the gap is still there, it is opened again the next morning. No stop, as taught.",
       filled="The other half of the pair, the Bank Nifty future, cannot be held here: only NIFTY's options are recorded. The trade therefore carries NIFTY's whole move, a real difference from the video. The starting date of the "
              "video (3 July) became '20 sessions ago', and its gap of 10% over six months became 2%. The future is next week's ATM call and put, one bought and one sold, as the trader also suggests. "
              "A quarter stands for the 20 to 30% named.")
def _(D, Q):
    m = T("09:30") - 1
    if D.next == D.near or m > D.upto: return []
    g, _b = _g300(D, m); s = -1 if g >= Q["gap"] else 1 if g <= -Q["gap"] else 0; L = _synth(D, m, s) if s else None
    return [legs_intent(m, L, dir=s, carry="expiry", tag=f"NIFTY {'ahead' if s < 0 else 'behind'} by {abs(g):.1f}%")] if L else []


@strat("V306", "Future with an ATM option as insurance (Keshav Jindal; share rule on NIFTY)", "buy",
       P=dict(expiry="next", maxn=1, most=.008),
       notes="At 10:15, with a bullish view, a future plus an ATM put, which is the same as one ATM call: next week's ATM call is bought. With a bearish view, a sold future plus an ATM call is the same as one ATM put, which is "
             "bought. The stop is the day's low (high), at most 0.8% of NIFTY away. The profit is left open; the trade ends on the expiry day at 3:15 pm.",
       filled="Taught on shares, whose futures we do not have: NIFTY stands in. The view is not taught: yesterday's close against its 20-day average. The stop of about 2% on a share became 0.8% on NIFTY, "
              "which moves less. The entry time, 10:15, is ours: by then the day has a high and a low. The future and its option are bought as the one option they add up to, which saves two orders.")
def _(D, Q):
    m = T("10:15") - 1; s = P.day_view(D)
    if not s or m > D.upto: return []
    hi, lo = P.so_far(D, m); c = float(D.Cf[m]); r = min(max(s * (c - (lo if s > 0 else hi)) + 1, 15), Q["most"] * c)
    return [I(D, s, m, c - s * r, carry="expiry", tag="future and put" if s > 0 else "short future and call")]


@strat("V308", "Put spread at the support, held for time decay (Trading Chanakya)", "hedged",
       P=dict(expiry="next", maxn=1, away=300, comb_tgt=.85),
       notes="On the first morning of a new weekly cycle at 9:30, with a bullish view, next week's put at a support at least 300 points below NIFTY is sold and the put 100 points lower is bought. The spread is closed when NIFTY comes "
             "down to the sold strike, when 85% of the premium has been earned, or on the expiry day at 3:15 pm. With a bearish view the mirror with calls at a resistance.",
       filled="Taught for 23 to 50 days and expressly not for the nearest week: next week's options are the longest we record. The view is yesterday's close against its 20-day average, the support an hourly turning point of "
              "the last 20 sessions; without one, the strike 400 points away. In the video the strike stood 700 points away for a month and a half. The bearish mirror is not shown there and is ours.")
def _(D, Q):
    m = T("09:30") - 1; s = P.day_view(D)
    if not s or not P.new_week(D) or D.next == D.near: return []
    c = float(D.Cf[m]); up, dn = P.around(_big(D, m), c, Q["away"]); lv = dn if s > 0 else up; lv = lv if lv == lv else c - s * 400
    v = [k for k in D.strikes() if -s * (k - c) >= Q["away"] - 25 and D.quoted(-s, k, m, 1) and D.quoted(-s, k - s * 100, m, 1)]; K = _near(v, lv)
    if K is None: return []
    return [legs_intent(m, [(-s, K, -1), (-s, K - s * 100, 1)], dir=s, ref=c, istop=float(K), carry="expiry", tag=f"{'support' if s > 0 else 'resistance'} {lv:.0f}")]


def _cal311(D, cp, m):
    """Chirag Jain's 3:1:1 spread on side cp: 3 x next week's option of about Rs 200, 1 x this week's of about 150 and of about 450 sold -> legs or None"""
    ks = [k for k in D.strikes() if k % 100 == 0]; out = []
    for rs, e, sd, n, tol in ((200, 1, 1, 3, 60), (150, 0, -1, 1, 60), (450, 0, -1, 1, 120)):
        v = [(abs(P.prem(D, cp, k, m, e) - rs), k) for k in ks if D.quoted(cp, k, m, e)]; v = [x for x in v if x[0] <= tol]
        if not v: return None
        out.append((cp, min(v)[1], sd, e, n))
    return out if abs(out[0][1] - out[2][1]) <= 600 and out[1][1] != out[2][1] else None


def _roll311(D, pos, m, skip=()):
    """at 3:15 pm on the day before an expiry: this week's sold options are sold again in next week's; when the bought ones expire next, all is closed"""
    if not (D.before_exp and m == EVE): return None
    if all(l["e"] == 0 for i, l in _live(pos)): return "out the day before the expiry"
    out = []
    for i, l in _live(pos, sd=-1):
        if i in skip or l["e"]: continue
        K = l["K"] if D.quoted(l["cp"], l["K"], m, 1) else P.strike(D, l["cp"], m, 0, 1, px=l["K"]); out.append(("close", i, "rolled to next week"))
        if K is not None: out.append(("open", l["cp"], K, -1, 1, l["lots"]))
    return out or None


@strat("V312-1", "Zone calendar 3:1:1 with a weekly roll (Chirag Jain)", "hedged",
       P=dict(expiry="next", maxn=1, goal=69.0), manage=lambda D, Q, pos, m: _roll311(D, pos, m),
       notes="On the first morning of a new weekly cycle at 9:45 three lots of next week's option of about Rs 200 are bought, and one lot each of this week's options of about Rs 150 and Rs 450 are sold: puts when NIFTY is nearer to its "
             "lifetime high than to its fair value, else calls. On the day before the expiry at 3:15 pm the sold ones are closed and sold again at the same strikes for next week. "
             "Booked at 69 points (3% of Rs 1.5 lakh); otherwise closed on the day before the bought options expire. No stop, as taught.",
       filled="The bought options are monthly ones in the video and are rolled against for weeks: next week's stand in, so there is one roll. Fair value is the trader's own: 12,430 in January 2020, growing 11.7% a year. "
              "The trade is skipped when no round strike has about the right price (within 60, 60 and 120 rupees) or when the bought strike and the farthest sold one are over 600 points "
              "apart, the trader's limit for two rolls. Staying out for the rest of the month after a profit became: until the next weekly cycle.")
def _(D, Q):
    from datetime import date
    m = T("09:45") - 1
    if not P.new_week(D) or D.next == D.near: return []
    c = float(D.Cf[m]); top = max(26277.0, float(np.nanmax(E.daily_all()[:D.ix, 1])), P.so_far(D, m)[0] if m <= D.upto else 0); fair = 12430 * 1.117 ** ((date.fromisoformat(D.d) - date(2020, 1, 20)).days / 365.25)
    cp = -1 if c > fair and c > (top + fair) / 2 else 1; L = _cal311(D, cp, m)
    return [legs_intent(m, L, ctgt_pts=Q["goal"], carry="expiry", tag="near the high: puts" if cp < 0 else "near or below fair value: calls")] if L else []


def _v312(D, Q, pos, m):
    r = _roll311(D, pos, m, (6, 7, 8))
    if r: return r
    if min(l["exp"] for l in pos.legs) == D.d and m >= EVE: return None
    x = pos.x; mv = abs(D.Cf[m] - pos.ref); n = x.get("cut", 0)
    if n >= 2 or mv < Q["step"] * (n + 1): return None
    side = lambda cp: [(i, l) for i, l in _live(pos, cp) if i not in (6, 7, 8)]
    val = {cp: sum(l["side"] * l["lots"] * ((pos.price(i, m) if l["open"] else l["out"]) - l["in"]) for i, l in enumerate(pos.legs) if l["cp"] == cp and i not in (6, 7, 8)) for cp in (1, -1) if side(cp)}
    if not val: return None
    cp = max(val, key=lambda z: val[z] if val[z] == val[z] else -1e9); x["cut"] = n + 1; return [("close", i, "booked after the move") for i, l in side(cp)]


@strat("V312-2", "Both calendars with butterflies against them (Chirag Jain)", "hedged",
       P=dict(expiry="next", maxn=1, step=250.0), manage=_v312,
       notes="On the first morning of a new weekly cycle at 9:45 the 3:1:1 calendar of the trader is set up on the calls and on the puts (three of next week's options of about Rs 200 bought, this week's of about Rs 150 and 450 sold), "
             "together with two butterflies around NIFTY that earn when it stands still. When NIFTY has moved 250 points, the calendar with the better result is closed; at 500 points the other one. The butterflies stay. "
             "The sold weekly options are rolled on the day before their expiry; everything ends on the day before the bought ones expire.",
       filled="The video only describes the mix. The butterflies are ours: next week's calls, one bought 250 points below and one above, two sold at the money. The trader's moves of 500 and 1,000 points belong to a month: half of them "
              "for our two weeks. No stop is taught; nothing new is opened before the next weekly cycle. Skipped when an option of the right price is not there.")
def _(D, Q):
    m = T("09:45") - 1
    if not P.new_week(D) or D.next == D.near: return []
    a, b = _cal311(D, 1, m), _cal311(D, -1, m); K = _near(D.strikes(m, 1), D.Cf[m])
    if a is None or b is None or not all(D.quoted(1, k, m, 1) for k in (K - 250, K, K + 250)): return []
    return [legs_intent(m, a + b + [(1, K - 250, 1, 1, 2), (1, K, -1, 1, 4), (1, K + 250, 1, 1, 2)], ref=float(D.Cf[m]), carry="expiry", tag="two calendars and butterflies")]


# ------------------------------------------------------------------------------------------------------ part 4
@strat("V316", "Volcano: put butterfly and call calendar (Strategy in minutes)", "hedged",
       P=dict(maxn=1, goal=35.0),
       notes="On the first session of a new weekly cycle at 3:16 pm this week's put butterfly is opened (the ATM put bought, two puts 200 points lower sold, one 400 points lower bought), together with a call calendar 100 points "
             "above NIFTY (this week's sold, next week's bought). If the position would show more than 35 points (2%) at the joint of the two parts on the expiry day, all strikes are moved out by 50 points, at most twice. Nothing is changed "
             "afterwards. Out at a profit or a loss of 35 points, or at 3:15 pm of the expiry day.",
       filled="Taught on the last Friday of the month with this and next month's options, held for 15 to 20 days: this week's and next week's stand in, at half the distances (200 and 100 instead of 400 and 200). The 2% "
              "are taken of about Rs 1.15 lakh of margin, a figure of ours. The trader likes a VIX of 10 to 13 but makes no condition of it: every week is played.")
def _(D, Q):
    if not P.new_week(D) or D.next == D.near: return []
    m = T("15:16") - 1; K = _near(D.strikes(m), D.Cf[m]) if m <= D.upto else None
    if K is None: return []
    keep = None
    for x in (0, 50, 100):
        a, c = K - x, K + 100 + x; L = [(-1, a, 1, 0, 1), (-1, a - 200, -1, 0, 2), (-1, a - 400, 1, 0, 1), (1, c, -1, 0, 1), (1, c, 1, 1, 1)]
        if not all(D.quoted(g[0], g[1], m, g[3]) for g in L): break
        cr = _sum(D, L, m, 0); v = implied_vol(P.prem(D, 1, c, m, 1), _fwd(D, m, 1), c, E.years_left(D, m, 1), 1, 0.0)
        if cr != cr or v != v: break
        keep = L; joint = cr + bs_price(a, c, E.years(D.near, D.next, 374), v, 1, 0.0)      # NIFTY at the butterfly's upper end on the expiry day
        if joint <= Q["goal"]: break
    return [legs_intent(m, keep, ctgt_pts=Q["goal"], cstop_pts=Q["goal"], carry="expiry", tag="put butterfly and call calendar")] if keep else []


def _v318(D, Q, pos, m):
    x, c = pos.x, D.Cf[m]
    if (m + 1) % 15 or x.get("n", 0) >= 3 or m < 14 or (D.is_exp and pos.legs[0]["exp"] == D.d and m >= T("14:45")): return None
    cr = x.setdefault("cr", pos.credit); K0 = x.setdefault("K", pos.legs[0]["K"]); s = 1 if c > K0 + cr else -1 if c < K0 - cr else 0
    for cp in (1, -1):
        L = [z for z in _live(pos, cp, -1)]; W = [z for z in _live(pos, cp, 1)]
        if not L or not W: continue
        (i, l), (j, w) = L[0], W[0]; d = abs(opt_delta(D, cp, l["K"], m, l["e"]))
        if not ((s == -cp and not x.get(f"be{cp}")) or d <= .2): continue
        n = _by_delta(D, cp, m, Q["to"], l["e"]); u = _wing(D, cp, n, Q["wing"], m, l["e"]) if n is not None else None
        if u is None or cp * (l["K"] - n) < 50: continue
        x["n"] = x.get("n", 0) + 1; x[f"be{cp}"] = 1; return [("close", i, "sold again closer"), ("close", j, "wing moved along"), ("open", cp, n, -1, l["e"], 1), ("open", cp, u, 1, l["e"], 1)]
    return None


@strat("V318", "ATM iron fly, sold side moved at a break-even or 0.2 delta (The Option School)", "hedged",
       P=dict(expiry="next", maxn=1, wing=350, to=.40, goal=.167), manage=_v318,
       notes="On the first morning of a new weekly cycle at 9:30 next week's call and put are sold at the strike where both cost about the same, and a call and a put 350 points away are bought. When NIFTY passes a break-even, or the delta of a "
             "sold option falls to 0.2, the sold option on the winning side is closed and sold again closer to the market with its wing moved along, at most three times. Booked at 16.7% of the first "
             "premium (3% of the capital), else held to 3:15 pm of the expiry day. No stop, as taught.",
       filled="Taught on the monthly series with wings 500 points away: next week's options stand in, and the wings shrink with the time to 350. How far the sold option is moved is only shown in one example: it goes to a delta "
              "of about 0.4 here. The three moves are the ones of the example. The deltas are looked at every quarter of an hour. The profit is Rs 30,000 on seven lots with about 396 points received.")
def _(D, Q):
    m = T("09:30") - 1
    if not P.new_week(D) or D.next == D.near: return []
    K = _near(D.strikes(m, 1), _fwd(D, m, 1)); a, b = (_wing(D, s, K, Q["wing"], m, 1) for s in (1, -1)) if K else (None, None)
    if a is None or b is None: return []
    L = [(1, K, -1), (-1, K, -1), (1, a, 1), (-1, b, 1)]; cr = _sum(D, L, m, 1)
    return [legs_intent(m, L, ctgt_pts=Q["goal"] * cr, carry="expiry", tag="iron fly")] if cr > 0 else []


def _v336(D, Q, pos, m):
    x, c = pos.x, D.Cf[m]; cr0 = x.setdefault("cr0", pos.credit / 2); cr = x.setdefault("cr", cr0); v = pos.pnl(m)
    if v >= .72 * 2 * cr0: return "goal reached"
    last = pos.legs[0]["exp"] == D.d and m >= T("14:45")
    if not x.get("part") and v >= .59 * 2 * cr0:
        seen, out = set(), []; x["part"] = 1
        for i, l in _live(pos):
            k = (l["cp"], l["K"], l["side"])
            if k in seen: out.append(("close", i, "half booked"))
            seen.add(k)
        return out or None
    if x.get("n", 0) >= 3 or last: return None
    for cp in (1, -1):                                                        # cp: the side NIFTY moves away from
        A, B = _live(pos, cp, -1), _live(pos, cp, 1); O = _live(pos, -cp, -1)
        if not A or not B or not O or -cp * (c - (O[0][1]["K"] - cp * cr)) <= 0: continue
        n = _by_delta(D, cp, m, Q["delta"], A[0][1]["e"]); e = A[0][1]["e"]; w = _wing(D, cp, n, 100, m, e) if n is not None else None
        if w is None or cp * (A[0][1]["K"] - n) < 50: continue
        g = P.prem(D, cp, n, m, e) - P.prem(D, cp, w, m, e) - pos.price(A[0][0], m) + pos.price(B[0][0], m)
        if g != g: continue
        x["cr"] = cr + g; x["n"] = x.get("n", 0) + 1
        return [("close", i, "sold again closer") for i, l in A + B] + [("open", cp, n, -1, e, 1) for _ in A] + [("open", cp, w, 1, e, 1) for _ in B]
    return None


@strat("V336", "30-delta iron condor, a side sold again at a break-even (The Option School)", "hedged",
       P=dict(expiry="next", maxn=1, delta=.30), manage=_v336,
       notes="On the first morning of a new weekly cycle at 9:30 next week's call and put with a delta of about 0.30 are sold and a call and a put 100 points further out are bought, two lots of each. When NIFTY passes a break-even, the spread on the other side "
             "is closed and sold again nearer, at a delta of about 0.30, at most three times. One of the two lots is closed when 59% of the first premium is earned, the other at 72%, else at 3:15 pm of the expiry day. No stop.",
       filled="Taught on the monthly series with nine lots: next week's options and two lots stand in. The words say the threatened side is closed, but the strikes shown (the calls moved down after a fall) are those of the side NIFTY moves away from: "
              "the strikes are followed. The two profits are the example's Rs 22,681, where five of nine lots were closed, and the middle of the goal of Rs 25,000 to 30,000, against a largest profit of Rs 4,260 a set. The limit of three moves is ours.")
def _(D, Q):
    m = T("09:30") - 1
    if not P.new_week(D) or D.next == D.near: return []
    L = []
    for s in (1, -1):
        K = _by_delta(D, s, m, Q["delta"], 1); w = _wing(D, s, K, 100, m, 1) if K is not None else None
        if w is None: return []
        L += [(s, K, -1), (s, w, 1)]
    return [legs_intent(m, L + L, carry="expiry", tag="iron condor, two lots")] if _sum(D, L, m, 1) > 0 else []


def _v339(D, Q, pos, m):
    x, s = pos.x, pos.s; out = []; A = [z for z in _live(pos, -s, -1)]; C = _live(pos, s, -1)
    for i, l in C:
        if pos.price(i, m) >= 2 * l["in"]: out.append(("close", i, "stop: price doubled"))
    if A:
        p = pos.price(A[0][0], m)
        if len(A) == 2 and p <= .5 * A[0][1]["in"]: out.append(("close", A[0][0], "one lot booked at half")); A = A[1:]
        if len(A) == 1 and p <= 2: out += [("close", i, "nearly worthless") for i, l in _live(pos, -s)]
    if D.is_exp and pos.legs[0]["exp"] == D.d and m == T("09:30") - 1 and P.gap_kind(D) == s and not x.get("two") and not any(a[2] == "nearly worthless" for a in out):
        K = _otm(D, s, m, Q["rs2"]); x["two"] = 1
        if K is not None: out.append(("open", s, K, -1, 0, 2))
    return out or None


@strat("V339-2", "Hedged put sold before the weekend, call added on a gap up (Jabalpur Share Bazar)", "hedged",
       P=dict(maxn=1, rs=119.0, rs2=48.0), manage=_v339,
       notes="Two sessions before the expiry (Friday) at 9:30, with a bullish view, two lots of this week's put of about Rs 119 are sold and the put of about Rs 10 is bought as the hedge. One lot is booked when the price has halved, the other at Rs 2. "
             "If NIFTY opens the expiry day with a gap up, two calls of about Rs 48 are also sold at 9:30, bought back if their price doubles. Everything is closed at 3:15 pm of the expiry day. A bearish view plays the mirror.",
       filled="How the view is found is not said: yesterday's close against its 20-day average. The time of the first sale, the point where the first lot is booked and the stop of the call are ours; for the put no stop is taught, "
              "the bought option caps the loss. The mirror (a call sold, a put added on a gap down) is ours. The video names no hedge for the added call, so it has none. When the put has already been booked before the expiry day, no call is sold.")
def _(D, Q):
    m = T("09:30") - 1; s = P.day_view(D)
    if D.dte != 2 or not s: return []
    K = D.by_premium(-s, m, Q["rs"], 0); w = _beyond(D, -s, K, m, 0, 10) if K is not None else None
    return [legs_intent(m, [(-s, K, -1, 0, 1), (-s, K, -1, 0, 1), (-s, w, 1, 0, 2)], dir=s, carry="expiry", tag="bullish: put sold" if s > 0 else "bearish: call sold")] if w is not None else []


@strat("V341", "Strangle by the premium needed, sold early and left early (Option Sailor)", "sell",
       P=dict(expiry="next", maxn=1, rs=45.0, comb_tgt=.5, leg_stop=1.0),
       notes="In the middle of the weekly cycle (two sessions before this week's expiry) at 9:30 next week's call and put of about Rs 45 each are sold, only at strikes of round hundreds. Closed when half of the premium has been earned, and in any case at 3:15 pm two sessions "
             "before their expiry. A sold option is bought back when its price has doubled.",
       filled="Taught in the middle of the month for the next monthly expiry, with Rs 92 on each side (8% of Rs 1.5 lakh on a lot of 65): next week's options have a fourth of that time, so half the price is asked. 'Out 15 days before the expiry' became two sessions. No stop "
              "is given in this video: the stop at double is ours. The filter by the volatility's rank and the Rs 1 hedges, which only lower the margin, are optional there and left out.")
def _(D, Q):
    m = T("09:30") - 1; n = E.sessions_to(D.d, D.next)
    if D.dte != 2 or D.next == D.near or n < 4: return []
    a, b = _otm(D, 1, m, Q["rs"], 1, 0, 100), _otm(D, -1, m, Q["rs"], 1, 0, 100)
    return [legs_intent(m, [(1, a, -1), (-1, b, -1)], carry=n - 2, tag="strangle by premium")] if a and b else []


def _s354(D, m):
    """+1 / -1: NIFTY at 3:15 pm above / below the middle Bollinger line (21 days, today's price as the last)"""
    c = D.daily_series(20)[:, 3]; return int(np.sign(D.Cf[m] - (c.sum() + D.Cf[m]) / 21)) if len(c) == 20 and np.isfinite(c).all() else 0


def _v354(D, Q, pos, m):
    if m != EVE: return None
    if _s354(D, m) == -pos.s: return "close on the other side of the middle line"
    if not D.before_exp: return None
    S, H = _live(pos, sd=-1), _live(pos, sd=1)
    if S and S[0][1]["e"] == 0: return "rolled before the expiry"
    if H and H[0][1]["e"] == 0:
        i, l = H[0]; w = l["K"] if D.quoted(l["cp"], l["K"], m, 1) else _wing(D, l["cp"], S[0][1]["K"], Q["wing"], m, 1) if S else None
        return [("close", i, "hedge rolled")] + ([("open", l["cp"], w, 1, 1, 1)] if w is not None else [])
    return None


@strat("V354", "Golden Goose: option sold against the 21-day middle line (IBBM Academy)", "hedged",
       P=dict(expiry="next", maxn=1, rs=100.0, wing=200), manage=_v354,
       notes="Once a day at 3:15 pm: NIFTY below the middle Bollinger line of 21 days sells next week's call of about Rs 100, above it the put, at a strike of a round hundred. An option of the nearer expiry 200 points further out is bought as the hedge and rolled on the day "
             "before it expires. The position is kept until NIFTY stands on the other side of the line at 3:15 pm; then it is closed and the opposite one is opened. The sold option is rolled on the day before its expiry. No stop and no target. Nothing is opened on Budget day (1 February).",
       filled="Taught with quarterly options of Rs 200 to 350 and a monthly hedge 500 points away: next week's and this week's stand in, with the price and the distance reduced for the time. When two sessions or fewer are left this week, the hedge is bought in next week's options, "
              "as the trader starts in the next month after the 15th. Other news days than the Budget have no calendar here. Rolling the sold option is needed because ours ends after a week or two.")
def _(D, Q):
    m = EVE
    if m > D.upto or D.next == D.near or D.d[5:] == "02-01": return []
    s = _s354(D, m); K = _otm(D, -s, m, Q["rs"], 1, 50, 100) if s else None; e = 0 if D.dte > 2 else 1; w = _wing(D, -s, K, Q["wing"], m, e) if K is not None else None
    return [legs_intent(m, [(-s, K, -1, 1), (-s, w, 1, e)], dir=s, carry="expiry", tag="above the middle line: put sold" if s > 0 else "below the middle line: call sold")] if w is not None else []


def _v364(D, Q, pos, m):
    c = D.Cf[m]
    if any(l["cp"] * ((D.H[m] if l["cp"] > 0 else D.L[m]) - l["K"]) >= 0 for i, l in _live(pos, sd=-1)): return "sold strike reached"
    if m == EVE and D.before_exp:
        H = [(i, l) for i, l in _live(pos, sd=1) if l["e"] == 0]
        if H and any(l["e"] for i, l in _live(pos, sd=-1)):
            out = []
            for i, l in H:
                w = P.strike(D, l["cp"], m, 1000, 1); out.append(("close", i, "hedge renewed"))
                if w is not None and l["cp"] * (w - c) > 0: out.append(("open", l["cp"], w, 1, 1, 1))
            return out
    return None


@strat("V364", "Strangle at support and resistance with cheap weekly hedges (Trading Chanakya)", "hedged",
       P=dict(expiry="next", maxn=1, away=300), manage=_v364,
       notes="On the first morning of a new weekly cycle at 9:30 next week's call at a resistance and put at a support, both at least 300 points away, are sold. This week's farthest call and put are bought as cheap hedges and are renewed with next week's on the day before they expire. "
             "Everything is closed when NIFTY reaches a sold strike, because the view was wrong then; otherwise at 3:15 pm of the expiry day.",
       filled="Taught on a monthly expiry with strikes 700 to 800 points away: next week's options stand in, and levels at least 300 points away are used (hourly turning points of the last 20 sessions; without one, the strike 400 points away). The trader closes all 'when the hedge gains "
              "and the sold option loses': the touch of a sold strike stands for that moment. Hedges can be about 500 points away at most, as nothing further is recorded.")
def _(D, Q):
    m = T("09:30") - 1
    if not P.new_week(D) or D.next == D.near: return []
    c = float(D.Cf[m]); lv = P.around(_big(D, m), c, Q["away"]); S, B = [], []
    for s, x in zip((1, -1), lv):
        K = _near([k for k in D.strikes() if s * (k - c) >= Q["away"] - 25 and D.quoted(s, k, m, 1)], x if x == x else c + s * 400); w = P.strike(D, s, m, 1000, 0)
        if K is None or w is None or s * (w - c) <= 0: return []
        S.append((s, K, -1, 1)); B.append((s, w, 1, 0))
    return [legs_intent(m, S + B, carry="expiry", tag="strangle at the levels")]


@strat("V369", "Straddle with wide break-evens and far hedges (Option Seekho Academy)", "hedged",
       P=dict(maxn=1, stop=92.0),
       notes="On the first session of a new weekly cycle at 10:00 this week's ATM call and put are sold, one lot each, and two lots each of the call and put 400 points away; five lots each of next week's call and put 500 points away are bought. Closed at a loss of 92 points (3% of "
             "Rs 2 lakh), else at 9:30 on the expiry day. No adjustments and no target.",
       filled="Taught on the expiry day itself, for the next two expiries: the later one is not recorded yet on that day, so the position starts one session later. Strikes are recorded up to 500 points away: 400 and 500 stand in for 500 and 600, with the same 100 points between them. The four lots sold 900 points "
              "away, worth a rupee or two each, are left out. The base of the 3% is not named: Rs 2 lakh is ours. 'Exit on Tuesday morning' is 9:30.")
def _(D, Q):
    m = T("10:00") - 1
    if not P.new_week(D) or D.next == D.near: return []
    K = _near(D.strikes(m), D.Cf[m])
    if K is None: return []
    w = {s: P.strike(D, s, m, 0, 1, px=K + s * 500) for s in (1, -1)}; a = {s: P.strike(D, s, m, 0, 0, px=K + s * 400) for s in (1, -1)}
    if None in w.values() or None in a.values() or any(s * (w[s] - a[s]) < 50 for s in w): return []
    return [legs_intent(m, [g for s in (1, -1) for g in ((s, K, -1, 0, 1), (s, a[s], -1, 0, 2), (s, w[s], 1, 1, 5))], cstop_pts=Q["stop"], carry="expiry", x_next="09:30", tag="straddle with far hedges")]


def _v375(D, Q, pos, m):
    x, c = pos.x, D.Cf[m]; cr = x.setdefault("cr", pos.credit); n = x.setdefault("n", E.sessions_to(D.d, pos.legs[0]["exp"])); K = pos.legs[0]["K"]
    if x.get("adj") or not n / 3 <= pos.days <= 2 * n / 3 - .5 or m >= T("15:00"): return None
    s = 1 if c > K + cr else -1 if c < K - cr else 0
    if not s: return None
    cp = -s; A, B = _live(pos, cp, -1), _live(pos, cp, 1); mv = min(100, int(cr // 50) * 50)
    if not A or not B or mv < 50: return None
    e = A[0][1]["e"]; k = K + s * mv; w = P.strike(D, cp, m, 1000, e)
    if not D.quoted(cp, k, m, e) or w is None or cp * (w - k) <= 0: return None
    x["adj"] = 1; return [("close", A[0][0], "moved towards the market"), ("close", B[0][0], "hedge replaced by a cheaper one"), ("open", cp, k, -1, e, 1), ("open", cp, w, 1, e, 1)]


@strat("V375", "Iron fly that is only adjusted in the middle third (Option Sailor)", "hedged",
       P=dict(expiry="next", maxn=1, wing=350), manage=_v375,
       notes="On the first morning of a new weekly cycle at 9:30 next week's ATM call and put are sold and a call and a put 350 points away are bought. In the first third of its life nothing is changed, even if a break-even breaks. In the second third, when NIFTY is beyond a break-even, the "
             "sold option on the winning side is moved 100 points towards the market, once, and its hedge is replaced by a cheaper, farther one. After two thirds of the time everything is closed. No stop, no target.",
       filled="Taught on the monthly series from the 1st to the 20th: next week's options stand in, the days 1 to 10 and 11 to 20 became the first and second third, and the 500-point wings shrink with the time to 350. The 'support price' of the simulator is taken as NIFTY's own price. The move is never larger than the "
              "premium received, as the trader asks. The new hedge is the farthest option of the same expiry: a weekly one, as in the video, would end before the position does. An upside break is treated as the mirror.")
def _(D, Q):
    m = T("09:30") - 1; n = E.sessions_to(D.d, D.next)
    if not P.new_week(D) or D.next == D.near: return []
    K = _near(D.strikes(m, 1), D.Cf[m]); a, b = (_wing(D, s, K, Q["wing"], m, 1) for s in (1, -1)) if K else (None, None)
    return [legs_intent(m, [(1, K, -1), (-1, K, -1), (1, a, 1), (-1, b, 1)], carry=int(round(2 * n / 3)), tag="iron fly")] if a and b else []


def _v388(D, Q, pos, m):
    for i, l in _live(pos):
        p = pos.price(i, m)
        if p >= 2 * l["in"]: return "one option doubled: both sold"
        if p <= .25 * l["in"]: return "one option lost 75%: both sold"
    return "sideways: both sold" if pos.days >= 3 and m == EVE and abs(D.Cf[m] / pos.ref - 1) <= .005 else None


@strat("V388", "Bought strangle early in the cycle, 100% target and 75% stop (The Manager Midhun)", "buy",
       P=dict(expiry="next", maxn=1, calm=.5), manage=_v388,
       notes="In the first three sessions of a weekly cycle at 10:30, on a calm morning, next week's call and put just out of the money are bought, at strikes of round hundreds and at nearly the same price. Both are sold as soon as one of them has doubled or lost 75%. From the third evening on they are sold "
             "when NIFTY is still within 0.5% of the entry; at the latest at 3:15 pm three sessions before the expiry.",
       filled="Taught on Bank Nifty's monthly options: NIFTY's of next week stand in, and 'not in the last ten days' became three sessions. Calm means that the move of the morning is not above the middle one of the last 20 days, which also keeps out one-way mornings. The sideways exit after one to two weeks "
              "is the trader's own judgement: the third evening and 0.5% are ours. News days have no calendar here.")
def _(D, Q):
    m = T("10:30") - 1; n = E.sessions_to(D.d, D.next)
    if D.is_exp or D.dte < 2 or D.next == D.near or n < 5 or m > D.upto or not range_rank(D, "09:15", "10:30") <= Q["calm"]: return []
    c = float(D.Cf[m]); ks = {s: sorted((k for k in D.strikes() if k % 100 == 0 and s * (k - c) > 0 and D.quoted(s, k, m, 1)), key=lambda k: abs(k - c))[:2] for s in (1, -1)}
    v = [(abs(P.prem(D, 1, a, m, 1) - P.prem(D, -1, b, m, 1)), a - b, a, b) for a in ks[1] for b in ks[-1]]; v = [x for x in v if x[0] == x[0]]
    return [legs_intent(m, [(1, min(v)[2], 1), (-1, min(v)[3], 1)], ref=c, carry=n - 3, tag="calm morning strangle")] if v else []


def _v396(D, Q, pos, m):
    if not D.is_exp or not T("10:00") <= m < T("12:00"): return None
    g = P.gap_kind(D); h, l = P.first_range(D, 45); return "range broken after the gap" if g and g * (D.Cf[m] - (h if g > 0 else l)) > 0 else None


@strat("V396", "Hedged 400-point box over the weekend (Jabalpur Share Bazar)", "hedged",
       P=dict(maxn=1, away=200), manage=_v396,
       notes="Two sessions before the expiry (Friday) at 12:00, when NIFTY is sideways, that is inside the range of the last two sessions, this week's call and put 200 points away are sold and the farthest recorded call and put are bought. Held without an adjustment to 3:15 pm of the expiry day. If that day opens with a gap up and "
             "NIFTY breaks the high of the first 45 minutes between 10:00 and 12:00, it is closed at once; after a gap down the same with the low.",
       filled="The legs are not read out: 200 points on each side, the distance named, with hedges as far out as we record (about 500 points). The profit target is unclear (Rs 500 in words, Rs 53,000 on the graph): none is used. 'Sideways' is ours. The trader says the largest loss would never be taken but does not show how: no stop. "
              "The gap-down mirror is ours.")
def _(D, Q):
    m = T("12:00") - 1
    if D.dte != 2 or m > D.upto: return []
    dd = D.daily_series(2); c = float(D.Cf[m])
    if not dd[:, 2].min() < c < dd[:, 1].max(): return []
    K = {s: P.strike(D, s, m, Q["away"], 0) for s in (1, -1)}; w = {s: _wing(D, s, K[s], 500, m, 0) if K[s] else None for s in (1, -1)}
    return [legs_intent(m, [(1, K[1], -1), (-1, K[-1], -1), (1, w[1], 1), (-1, w[-1], 1)], carry="expiry", tag="400-point box")] if w[1] and w[-1] else []


@strat("V399", "Back spread: two bought, one sold (Neeraj Joshi)", "hedged",
       P=dict(maxn=1),
       notes="At 9:30, when NIFTY stands above yesterday's close, this week's calls about 100 and 250 points above NIFTY are bought and the call 50 points in the money is sold. When it stands below, the puts about 100 and 200 points below are bought and the put 50 points in the money is sold. Closed at 3:15 pm. No stop: the structure limits "
             "the loss, and the profit of a big move is open.",
       filled="The view is the trader's reason in the demo: NIFTY was 18 points up. The strike of the sold call is garbled ('1850'): 18,050 with NIFTY at 18,100 fits the put example. The entry time and the exit at 3:15 pm are ours; the demo was closed by hand after 25 minutes only to end it.")
def _(D, Q):
    m = T("09:30") - 1; c = D.Cf[m]; s = int(np.sign(c - D.PC)) if D.PC == D.PC else 0
    if not s: return []
    a, b, k = P.strike(D, s, m, 100), P.strike(D, s, m, 250 if s > 0 else 200), P.strike(D, s, m, -50)
    if None in (a, b, k) or len({a, b, k}) < 3: return []
    return [legs_intent(m, [(s, a, 1), (s, b, 1), (s, k, -1)], dir=s, tag="up on the day: calls" if s > 0 else "down on the day: puts")]


def _pair400(D, cp, m, rs):
    """this week's option of about rs rupees and next week's of 15 rupees more -> (sold strike, bought strike) or None"""
    K = _otm(D, cp, m, rs, 0); w = D.by_premium(cp, m, P.prem(D, cp, K, m, 0) + 15, 1) if K is not None else None; return None if w is None else (K, w)


def _v400(D, Q, pos, m):
    if D.before_exp and m >= EVE: return "out the day before the expiry"
    x = pos.x
    if m != T("15:00") - 1 or D.dte <= 1 or x.get("n", 0) >= 4: return None
    S = {cp: _live(pos, cp, -1) for cp in (1, -1)}
    if not S[1] or not S[-1]: return None
    p = {cp: pos.price(S[cp][0][0], m) for cp in (1, -1)}
    for cp in (1, -1):
        if p[cp] >= 2 * p[-cp]:
            n = _pair400(D, cp, m, p[-cp])
            if n is None or n[0] == S[cp][0][1]["K"]: return None
            x["n"] = x.get("n", 0) + 1; return [("close", i, "premium doubled: pair renewed") for i, l in _live(pos, cp)] + [("open", cp, n[0], -1, 0, 1), ("open", cp, n[1], 1, 1, 1)]
    return None


@strat("V400", "Balanced double calendar, a pair renewed when one side is double (Theta Gainers)", "hedged",
       P=dict(maxn=1, delta=.20, stop=46.0, goal=38.0), manage=_v400,
       notes="On the first session of a new weekly cycle at 3 pm this week's call and put with a delta of about 0.20 are sold and next week's call and put that cost about Rs 15 more are bought. Every day at 3 pm the two sold prices are compared: when one is at least double the other, that side's pair is closed and opened again at the "
             "price of the other side, at most four times. Out at a loss of 46 points, at a profit of 38, or at 3:15 pm on the day before the expiry.",
       filled="Taught with an expiry 10 to 12 days away and the monthly one behind it: this week's and next week's stand in. The stop of Rs 6,000 and the target of Rs 5,000 belong to Rs 2 lakh, taken as two sets of 65. The last adjustment, into a straddle, is only named in the description and left out.")
def _(D, Q):
    m = T("15:00") - 1
    if not P.new_week(D) or D.next == D.near or m > D.upto: return []
    L = []
    for s in (1, -1):
        K = _by_delta(D, s, m, Q["delta"]); w = D.by_premium(s, m, P.prem(D, s, K, m, 0) + 15, 1) if K is not None else None
        if w is None: return []
        L += [(s, K, -1, 0), (s, w, 1, 1)]
    return [legs_intent(m, L, cstop_pts=Q["stop"], ctgt_pts=Q["goal"], carry="expiry", tag="double calendar")]


def _v410(D, Q, pos, m):
    r = _touch_buy(D, pos, m)
    if r: return r
    for cp in (1, -1):
        L = _live(pos, cp)
        if L and all(pos.price(i, m) <= (6 if l["side"] < 0 else 10) for i, l in L) and any(l["side"] < 0 for i, l in L): return [("close", i, "nearly worthless") for i, l in L]
    return None


@strat("V410", "Wide put and call ratio spreads (The Option School Hindi)", "hedged",
       P=dict(expiry="next", maxn=1), manage=_v410,
       notes="On the first morning of a new weekly cycle at 9:30, in next week's options: one put 300 points below NIFTY is bought and two 450 points below are sold; one call 400 points above is bought and two 500 points above are sold. Booked at 80% of the premium received. A side that is nearly worthless (sold at Rs 6, bought at Rs 10 or less) "
             "is closed. When NIFTY reaches a sold strike, one more option is bought just beyond it. Otherwise held to 3:15 pm of the expiry day. No stop, as taught.",
       filled="Taught on the monthly series with strikes 900 to 1,600 points away: next week's options stand in, and all distances are shrunk by the same factor, because we record about 500 points each way. What the trader does when a sold strike breaks is not stated: the bought option is ours. The bought options are moved 50 points out, "
              "as the trader does with the call, when the position would otherwise cost money; if that is not enough there is no trade.")
def _(D, Q):
    m = T("09:30") - 1
    if not P.new_week(D) or D.next == D.near: return []
    for x in (0, 50):
        a, b, c, d = P.strike(D, -1, m, 300 + x, 1), P.strike(D, -1, m, 450, 1), P.strike(D, 1, m, 400 + x, 1), P.strike(D, 1, m, 500, 1)
        if None in (a, b, c, d) or a <= b or c >= d: return []
        L = [(-1, a, 1, 1, 1), (-1, b, -1, 1, 2), (1, c, 1, 1, 1), (1, d, -1, 1, 2)]; cr = _sum(D, L, m, 1)
        if cr > 0: return [legs_intent(m, L, ctgt_pts=.8 * cr, carry="expiry", tag="two wide ratio spreads")]
    return []
