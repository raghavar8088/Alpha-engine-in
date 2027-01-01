"""Batch B2 completed: chart patterns, zones and levels, part 2 (51 rows)."""
import math

import numpy as np

from yt592 import eng as E, pats as P
from yt592.kit import strat, T, I, opt_intent, sig_from, hl, range_rank, vol_profile, NAN

# Intraday Hunter trades 1,170 Bank Nifty, 900 Sensex and 1,430 NIFTY together. Bank Nifty moves about 2.3 and Sensex about 3.3 points for one of
# NIFTY: together like 7,050 NIFTY. Rs 3 lakh = 43 points of a NIFTY option, Rs 2.4 lakh = 34, Rs 3.5 lakh = 50.
# Where one of their videos names no stop, their own loss limit stands in: about Rs 2.4 lakh (said in V402 and V428), 34 points of premium.
LAKH3, LAKH24, LAKH35 = 43.0, 34.0, 50.0
FLAT = .25                                               # % : a "flat" open for this trader, about 60 points


# ------------------------------------------------------------------------------------------------------ helpers
def _run(D, n=3):
    """+1 / -1: NIFTY closed higher (lower) than n days before and most of those days rose (fell)"""
    c = D.daily_series(n + 1)[:, 3]
    if len(c) < n + 1: return 0
    d = np.diff(c); return 1 if c[-1] > c[0] and (d > 0).sum() >= .6 * n else -1 if c[-1] < c[0] and (d < 0).sum() >= .6 * n else 0


def _day(D, k=1):
    """+1 / -1: a day of buying / selling: it closed at least 0.3% above (below) its own open, or trended all day; else 0"""
    o, h, l, c = D.daily(k); x = 100 * (c / o - 1); return P.day_kind(D, k) or (1 if x >= .3 else -1 if x <= -.3 else 0)


def _next(D, s, m, st, L=None, k=1.0):
    """the next level at least k x the risk away, else twice the risk"""
    c = float(D.Cf[m]); r = abs(c - st); L = [x for x in (P.sr(D, m) if L is None else L) if s * (x - c) >= k * r]
    return (min(L) if s > 0 else max(L)) if L else c + 2 * s * r


def _gain(pos, m): return pos.price(0, m) - pos.legs[0]["in"]


def _pct(X, a, b): return 100 * (X.Cf[b] / X.Cf[a] - 1)


def _together(D, s, a, m):
    """NIFTY and Bank Nifty have both moved the trade's way by 0.1% since minute a"""
    return s * _pct(D, a, m) >= .1 and (D.bn is None or s * _pct(D.bn, a, m) >= .1)


def _alone(D, s, a, m):
    """only Bank Nifty moves the trade's way: 0.15% more than NIFTY since minute a"""
    return D.bn is not None and s * _pct(D.bn, a, m) >= .15 and s * (_pct(D.bn, a, m) - _pct(D, a, m)) >= .15


def _steps(D, Q, pos, m):
    """steps = [(points up, points locked in)]: the stop follows the best price seen"""
    g, x = _gain(pos, m), pos.x
    if not g == g: return None
    x["top"] = max(x.get("top", 0.0), g); k = [b for a, b in Q["steps"] if x["top"] >= a]
    if Q.get("slow") and not k and m - pos.m0 >= Q["slow"][0] and x["top"] < Q["slow"][1]: k = [Q["slow"][2]]
    return "stop moved up" if k and g <= k[-1] else None


def _smaller(D, Q, pos, m):
    """the smaller goal is taken when the indices do not move together; else the trade runs on to the larger one"""
    return "smaller goal: indices not together" if _gain(pos, m) >= Q["goal1"] and not _together(D, pos.s, pos.m0, m) else None


def _lagging(D, Q, pos, m):
    """booked when only Bank Nifty is still moving"""
    return "only Bank Nifty moves" if m - pos.m0 >= Q["wait"] and _gain(pos, m) > 0 and _alone(D, pos.s, pos.m0, m) else None


# ------------------------------------------------------------------------------------------------------ part 1
@strat("V298-3", "Break after consolidation, structure shift, no wait for the retest (Upsurge Club)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", n=8, wide=3.5, near=.0006, rr_t=2.0),
       notes="5-minute NIFTY moves sideways for eight candles right under a resistance of the 15-minute chart. When a candle closes above the resistance, "
             "above the sideways range and above the last swing high, the ATM call is bought at once, without waiting for a retest. Stop below the last swing "
             "low (10 to 40 points), target 1:2. The mirror under a support buys the put.",
       filled="Of the two ways shown, the one the trader prefers is played: skip the retest, enter when the first high breaks. The levels were drawn by hand "
              "on 'a bigger timeframe': here yesterday's high, low and close and the 15-minute swing points. What counts as consolidation, the 5-minute "
              "chart, the strike and the target (twice the risk) are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        b = P.box(H, i, Q["n"], Q["wide"])
        if b is None: continue
        s = 1 if H.c[i] > b[0] else -1 if H.c[i] < b[1] else 0
        if not s: continue
        m = int(H.m[i]); e = b[0] if s > 0 else b[1]; w = b[0] - b[1]
        lv = [x for x in P.sr(D, max(m - 5, 0), rounds=False) if (-.35 * w if s > 0 else -Q["near"] * x) <= x - e <= (Q["near"] * x if s > 0 else .35 * w) and s * (H.c[i] - x) > 0]
        sw = P.last_swings(H, i - 1, s, 1, 2); lo = P.last_swings(H, i, -s, 1, 2)
        if lv and sw and s * (H.c[i] - sw[0][1]) > 0:
            z = lo[0][1] if lo and s * (H.c[i] - lo[0][1]) > 0 else (b[1] if s > 0 else b[0])
            out.append(I(D, s, m, P.stop_by(D, s, m, z), rr=Q["rr_t"], tag="structure shift"))
    return out


@strat("V309-1", "Wait outside the range for a break or a trap (Option Trader Gujarati)", "buy",
       P=dict(maxn=2, t0="09:35", t1="14:45", least=60.0),
       notes="At 9:30 the nearest support and the nearest resistance around NIFTY are marked and nothing is done while the price stays between them. A 5-minute "
             "close beyond one of them buys the ATM option in that direction; so does a trap, when the price goes through a level and closes back inside. "
             "Targets are the next levels beyond the range: on the upside half at the first and half at the second, on the downside all at the first. Stop "
             "behind the signal candle (10 to 40 points). Only one trap trade a day, and only one trade on a Monday.",
       filled="25,705 and 25,807 were the levels of one day: here the nearest levels by yesterday's prices, 15-minute swing points, the first 15 minutes and "
              "round hundreds, at least 60 points apart. No stop is given for the trader's own trade (they only say where the trapped sellers' stops lie): the signal "
              "candle is used. The 5-minute candle and the ATM strike are ours.")
def _(D, Q):
    if not np.isfinite(D.Cf[14]): return []
    c = float(D.Cf[14]); L = P.sr(D, 14); up, dn = [x for x in L if x > c + 5], [x for x in L if x < c - 5][::-1]
    while up and dn and up[0] - dn[0] < Q["least"]:
        a = up[1] - dn[0] if len(up) > 1 else 1e9; b = up[0] - dn[1] if len(dn) > 1 else 1e9
        if min(a, b) > 1e8: return []
        if a <= b: up.pop(0)
        else: dn.pop(0)
    if not up or not dn: return []
    hi, lo = up[0], dn[0]; H = P.hist(D, 5); out = []; trapped = False
    for i in H.today("09:35", "14:45"):
        m = int(H.m[i]); p = H.c[i - 1]
        for s, near, far in ((1, hi, lo), (-1, lo, hi)):
            brk = s * (H.c[i] - near) > 0 and s * (p - near) <= 0
            x = min(H.l[i], H.l[i - 1]) if s > 0 else max(H.h[i], H.h[i - 1])
            trap = not trapped and not brk and s * (x - far) < 0 and s * (H.c[i] - far) > 0 and s * (near - H.c[i]) > 0 and P.color(H, i) == s
            if not (brk or trap): continue
            st = P.stop_by(D, s, m, x if trap else H.l[i] if s > 0 else H.h[i]); px = float(D.Cf[m]); r = abs(px - st)
            g = sorted((z for z in P.sr(D, m) if s * (z - near) > 5 and s * (z - px) >= r), reverse=s < 0); trapped |= trap
            kw = {"itgt2": g[1]} if s > 0 and len(g) > 1 else {}
            out.append(I(D, s, m, st, tgt=g[0] if g else px + s * max(2 * r, hi - lo), tag="trap" if trap else "close beyond the range", **kw)); break
    return out[:1] if D.wd == 0 else out


@strat("V310-2", "Retracement after a very big candle, 15 points (Wise Stock Research)", "buy",
       P=dict(maxn=3, t0="09:25", t1="14:00", big=2.0, back=.33, sl=12.0, tp=15.0),
       notes="3-minute NIFTY in a trending market: a very big candle (twice the average) comes in the trend's direction. It is never bought directly; the trader "
             "waits until a third of it has been given back and buys the ATM option when a candle closes in the trend's direction again. Stop 12 points of "
             "premium, target 15 points. No new trade after 2 pm.",
       filled="The retracement was judged by eye: a third of the big candle, but not all of it, and one candle turning back. The trend is NIFTY against its "
              "15-minute average (EMA 20). Chart, strike (ATM) and three trades a day are ours. The stop is the 10 to 12 points they want. Always one lot: "
              "the smaller second trade is not copied. The remark that the price had moved away from its average is not made a condition. The put side was not stated and is the mirror.")
def _(D, Q):
    H = P.hist(D, 3); out = []; used = set()
    for i in H.today("09:25", "14:00"):
        for j in range(i - 1, max(i - 10, H.off) - 1, -1):
            s = P.strong(H, j, .6, Q["big"])
            if not s: continue
            seg = slice(j + 1, i + 1); deep = (H.h[j] - np.nanmin(H.l[seg]) if s > 0 else np.nanmax(H.h[seg]) - H.l[j]) / P.rng(H, j)
            m = int(H.m[i])
            if j not in used and Q["back"] <= deep < 1 and P.color(H, i) == s and s * (H.c[i] - H.c[i - 1]) > 0 and P.view(D, int(H.m[j])) == s:
                used.add(j); out.append({"s": s, "m": m, "pstop_pts": Q["sl"], "ptgt_pts": Q["tp"], "tag": "pullback after a big candle"})
            break
    return out


def _columns(D, box=.001, n=3, nd=3):
    """Point & Figure columns from 1-minute closes: [(minute the column turned, its direction, the end of the column before)] of today"""
    H = P.hist(D, 1, nd); d = 0; x = None; out = []
    for i in range(len(H.c)):
        c = float(H.c[i])
        if c != c: continue
        if x is None: x = c; continue
        if d == 0: d = 1 if c > x else -1 if c < x else 0; x = c; continue
        if d * (c - x) > 0: x = c
        elif d * (x - c) >= n * box * x:
            if i >= H.off: out.append((int(H.m[i]), -d, x))
            d, x = -d, c
    return out


def _cloud(D, m):
    """(low, high, direction) of the EMA 9 / 21 band on hourly candles"""
    H = P.hist(D, 60, 6); i = P.at(H, m); a, b = H.ind("ema", 9)[i], H.ind("ema", 21)[i]; return min(a, b), max(a, b), 1 if a > b else -1


def _v320(D, Q, pos, m):
    lo, hi, d = _cloud(D, m); s = pos.s; x = pos.x
    if d == -s: return "cloud changed colour"
    if m in (15, 195):
        z = lo if s > 0 else hi; x["st"] = z if "st" not in x else max(x["st"], z) if s > 0 else min(x["st"], z)
    return "trailing stop at the cloud" if "st" in x and s * (D.Cf[m] - x["st"]) < 0 and m > 15 else None


@strat("V320-2", "Second lot in and out at 4-hour levels, column reversal (Shubhangi, Definedge)", "buy",
       P=dict(expiry="next", maxn=2, t0="09:20", t1="15:10", near=.0015, days_=5), manage=_v320,
       notes="The hourly trend cloud gives the direction. When NIFTY has pulled back against it to a 4-hour support (or to 61% of the last swing) and the "
             "Point & Figure chart then turns back into the trend's direction, next week's ATM call is bought; the mirror buys the put. It is booked at the next "
             "4-hour level, about 100 to 300 points away. The stop is the far side of the cloud, re-read at 9:30 and 12:30. Held up to five sessions.",
       filled="Only the in-and-out lot is played here, not the main lot; the future is replaced by next week's ATM option. The trader's MUST cloud is private: the band between the EMA 9 and 21 on "
              "hourly candles stands in. Point & Figure: boxes of 0.1% and a 3-box reversal (the captions give both 1% and 0.1%; only 0.1% can show the "
              "150 to 200 point bounces described). The hand-drawn 4-hour levels are the turning points of the 4-hour candles of 20 days and yesterday's high and low.")
def _(D, Q):
    out = []; col = _columns(D)
    if not col: return []
    for m, s, x in col:
        lo, hi, d = _cloud(D, m)
        if d != s or not lo == lo: continue
        L = [v for v in P.sr(D, m, tf=240, nd=20, k=1, rounds=False, own=False)]; g = P.leg(P.hist(D, 60), P.at(P.hist(D, 60), m), 2)
        near = L + ([P.fib(g[0], g[1], .61)] if g is not None and g[2] == s else [])
        if not any(abs(x - v) <= Q["near"] * x for v in near): continue
        c = float(D.Cf[m]); z = lo if s > 0 else hi; st = z if s * (c - z) >= 30 else x - s * 25
        t = [v for v in L if 100 <= s * (v - c) <= 300]
        out.append(I(D, s, m, st, tgt=(min(t) if s > 0 else max(t)) if t else c + s * 250, carry=Q["days_"], tag="column reversal at a 4-hour level"))
    return out


@strat("V329", "Break of the day's low, in-the-money put, held overnight (Chandan Sahu)", "buy",
       P=dict(strike="itm1", expiry="next", maxn=1, t0="12:00", t1="15:10", rr_t=2.0),
       notes="On a weak day (NIFTY below yesterday's close and below its open), from 12:00 on, a 5-minute candle that closes under the day's low so far buys an "
             "in-the-money put of next week's expiry. Stop above the last hour's high (20 to 60 points), target twice the risk. If neither is reached the put is "
             "kept overnight and sold at 3:15 pm of the next session at the latest.",
       filled="The trader gives no numbers: only 'below the day's low a fresh entry for the downside', always in the money, monthly expiry, and holding "
              "overnight if the trade is not done. Next week's options stand in for the monthly ones, so there are never just two days left. The strike (one step in the "
              "money), the stop, the target and the last selling time are ours. One lot is always traded, so their limit of 20% of the capital is not needed. They use much other data by feeling, which is not copied. Only the put side has a rule.")
def _(D, Q):
    H = P.hist(D, 5)
    for i in H.today("12:00", "15:10"):
        m = int(H.m[i]); lo = float(np.nanmin(H.l[H.off:i]))
        if H.c[i] < lo and D.Cf[m] < min(D.PC, D.open):
            return [I(D, -1, m, P.stop_by(D, -1, m, float(np.nanmax(D.H[m - 59:m + 1])), 20, 60), rr=Q["rr_t"], carry=1, tag="day's low broken")]
    return []


@strat("V335", "Morning call near support, Rs 8,000 stop, Rs 13,000 target (Daily Help Trading 2.0)", "buy",
       P=dict(maxn=1, t0="09:16", t1="09:45", tx="10:00", sl=31.0, tp=50.0, steps=[(31, -15.4), (36, -3.8), (41, 11.5), (46, 23.0)]), manage=_steps,
       notes="In the first half hour NIFTY comes down to a support and a 1-minute candle closes green back above it: the ATM call is bought. Stop 31 points of "
             "premium, target 50. When the option is up 31 points the stop is halved to 15, then as the profit grows it goes to 4 points of loss, 11.5 points of "
             "profit and 23 points of profit. Everything is closed by 10:00.",
       filled="What the trader's 'morning setup' is, they never say: a bounce at the nearest support stands in (yesterday's high, low, close, swing points, round "
              "hundreds). The rupee amounts are divided by their 4 lots of 65: Rs 8,000 = 31 points, Rs 13,000 = 50. The profits at which the later steps are "
              "taken (36, 41, 46 points) are ours. The trade shown was done by about 10:00, so that is the last exit.")
def _(D, Q):
    H = P.hist(D, 1)
    for i in H.today("09:16", "09:45"):
        m = int(H.m[i]); L = P.sr(D, m, own=False)
        for lv in L:
            if abs(lv - H.c[i]) < 40 and float(np.nanmin(D.L[max(m - 2, 0):m + 1])) <= lv + 3 and H.c[i] > lv and P.green(H, i) and H.c[i - 1] <= H.c[i]:
                return [{"s": 1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": Q["sl"], "ptgt_pts": Q["tp"], "tag": f"support {lv:.0f}"}]
    return []


def _bn_close_break(D, s, m):
    """exit [375]: Bank Nifty (NIFTY without it) closes a 5-minute candle through yesterday's close in the trade's direction"""
    X = D.bn or D
    with np.errstate(invalid="ignore"): return sig_from(D, 5, s * (X.bars(5).c - X.PC) > 0)


@strat("V338", "Put when a flat open tries to rise and no sellers' stops are above (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:16", t1="09:45"),
       notes="NIFTY opens flat (within 0.25%) after a day that was not a selling day, so few sellers have stops above. As soon as it tries to rise, a 5-minute "
             "candle trading above both the open and yesterday's close, the ATM put is bought. It is closed when Bank Nifty breaks down through its previous close, "
             "or a little earlier when NIFTY has already done so by 0.1%. Stop 34 points of premium, else out at 3:15 pm.",
       filled="No stop is stated: the trader's own loss limit from other videos stands in (Rs 2.4 lakh with their quantities on three indices, about 34 points of a NIFTY option). 'No sellers' stops above' and 'the same chart cannot repeat' are judgement: here yesterday simply was no "
              "down day (0.3% or more). Taught on Bank Nifty and Sensex puts: NIFTY's ATM put is traded, Bank Nifty's chart gives the exit; Sensex is not recorded. "
              "The 5-minute candle and the last entry time (9:45) are ours.")
def _(D, Q):
    if not abs(D.gap) <= FLAT or _day(D) < 0: return []
    H = P.hist(D, 5); X = D.bn or D
    for i in H.today("09:19", "09:45"):
        m = int(H.m[i])
        if H.h[i] > max(D.open, D.PC) + 5 and D.Cf[m] > D.PC and X.Cf[m] > X.PC:
            return [I(D, -1, m, tgt=min(D.PC * .999, D.Cf[m] - 5), pstop_pts=LAKH24, sig=_bn_close_break(D, -1, m), tag="flat open tries to rise")]
    return []


@strat("V343", "Calls on a flat open against trapped sellers (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:16", t1="10:00", goal1=LAKH24), manage=_smaller,
       notes="Yesterday was a day of selling that closed under a round hundred. Today opens flat (within 0.25%) and stays above the last support (the next round hundred below, or "
             "yesterday's low). The first 5-minute candle that closes green then buys the ATM call. Target 43 points of premium when NIFTY and Bank Nifty rise "
             "together, 34 points when one lags. Stop under the support (10 to 40 points); no trade once NIFTY has been below it.",
       filled="The trader names no stop, only that the trade is wrong if the round number breaks. Rs 3 lakh over all three indices is about 43 NIFTY points of "
              "premium with their quantities (Bank Nifty moves about 2.3 and Sensex 3.3 points for one of NIFTY); the smaller goal is the Rs 2.4 lakh of their other videos. "
              "Only NIFTY is traded. The candle, the ATM strike and the last entry time (10:00) are ours.")
def _(D, Q):
    if not abs(D.gap) <= FLAT or _day(D) >= 0 or not math.floor(D.PO / 100) > math.floor(D.PC / 100): return []
    b = math.floor(D.open / 100) * 100.0; lv = max(x for x in (b, b - 100, D.PL) if x <= D.open - 5) if D.PL < D.open else b if b <= D.open - 5 else b - 100; H = P.hist(D, 5)
    for i in H.today("09:19", "10:00"):
        m = int(H.m[i])
        if H.l[i] < lv: return []
        if P.green(H, i): return [I(D, 1, m, P.stop_by(D, 1, m, lv), ptgt_pts=LAKH3, tag=f"flat open above {lv:.0f}")]
    return []


@strat("V344", "Puts with continued selling after a flat or small gap-down open (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:30", t1="11:30"),
       notes="After a day of continuous selling NIFTY opens flat or slightly lower (down to -0.5%). The first 15 choppy minutes are left alone. When a 5-minute candle "
             "then closes red under the low of those 15 minutes and away from yesterday's close, the ATM put is bought. No entry on a very fast candle (over twice "
             "the average). Stop 34 points of premium, target 43, and out early after two green candles in a row.",
       filled="Stop and target are not given: the trader's own figures from other videos stand in (a loss of about Rs 2.4 lakh, a goal of about Rs 3 lakh, with their quantities 34 and 43 points of a NIFTY option). 'Clear momentum' is the break of the first 15 minutes; 'near the previous close' is less than 0.1% below it. The trader "
              "says two retracing candles can halve the profit, so two green ones close the trade. Taught on three indices, NIFTY's ATM put is traded. "
              "Entries until 11:30.")
def _(D, Q):
    if not -.5 <= D.gap <= .15 or _day(D) >= 0: return []
    H = P.hist(D, 5); lo = hl(D, 0, 15)[1]; B = D.bars(5); up = B.c > B.o; two = np.concatenate([[False], up[1:] & up[:-1]])
    for i in H.today("09:30", "11:30"):
        if i < H.off + 3: continue
        if H.c[i] < lo and P.red(H, i) and H.c[i] < D.PC * .999 and P.rng(H, i) <= 2 * H.atr(i - 1):
            m = int(H.m[i]); two = two & (np.arange(B.n) > i - H.off); return [I(D, -1, m, pstop_pts=LAKH24, ptgt_pts=LAKH3, sig=sig_from(D, 5, two), tag="selling goes on")]
    return []


@strat("V348", "Calls after the opening drop that wiped out a rally (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:15", t1="09:30", rally=.25),
       notes="Yesterday's last four hours brought a rally of at least 0.25%. Today the market opens with a drop that wipes out that whole rally within the first 15 "
             "minutes. The trader then expects a sideways day and buys the ATM call, because the price is at the low end of the range. Target and stop are both 34 "
             "points of premium. It needs a special opening, so it is a rare trade.",
       filled="The loss limit and the 'normal target' are not named here; in other videos the same trader gives Rs 2.4 lakh for both, which is 34 points of a NIFTY "
              "option with their quantities on three indices. The size of the rally and the 15 minutes (they speak of one minute) are ours, so is the ATM strike. "
              "The put version after a retracement is only mentioned and is not played.")
def _(D, Q):
    X = D.prev_minutes(1)[135:]; ok = np.isfinite(X[:, 3])
    if not ok.any(): return []
    X = X[ok]; a = int(np.argmin(X[:, 2])); lo, hi = float(X[a, 2]), float(X[a:, 1].max())
    if hi - lo < Q["rally"] / 100 * lo: return []
    for m in range(0, 16):
        if D.L[m] <= lo: return [{"s": 1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": LAKH24, "ptgt_pts": LAKH24, "tag": "rally wiped out at the open"}]
    return []


@strat("V349", "Call at a round number after a sharp opening fall (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:17", t1="09:45", fall=.15, near=12.0, hold=20, wait=3), manage=_lagging,
       notes="Flat open (within 0.25%), then a fast fall of at least 0.15% with at least two red minutes. When NIFTY has reached a round number and a 1-minute candle closes green "
             "above it, the ATM call is bought against the sellers who came late. Target: the point where the fall began. Stop 34 points of premium. "
             "Booked early when only Bank Nifty still rises, and closed after 20 minutes at the latest.",
       filled="The target is where the sellers' stops lie: the high before the fall. No stop is given: the trader's own loss limit from other videos stands in (Rs 2.4 lakh, about 34 points of a NIFTY option). A round number on NIFTY is a multiple of "
              "50 here (57,000 on Bank Nifty there). The trader entered around 9:20 to 9:30 and left within a few minutes; entries run to 9:45 and "
              "the 20 minutes are ours. A single red spike is not traded, as they say.")
def _(D, Q):
    if not abs(D.gap) <= FLAT: return []
    for m in range(2, 31):
        if not np.isfinite(D.C[m]): continue
        q = int(np.nanargmin(D.L[:m + 1])); lo = float(D.L[q]); top = float(np.nanmax(D.H[:q + 1])); lv = round(lo / 50) * 50.0
        with np.errstate(invalid="ignore"): reds = int((D.C[:q + 1] < D.O[:q + 1]).sum())
        if top - lo >= Q["fall"] / 100 * D.open and reds >= 2 and abs(lo - lv) <= Q["near"] and D.C[m] > max(lv, D.O[m]) and D.C[m] < top - 10:
            return [I(D, 1, m, tgt=top, pstop_pts=LAKH24, tag=f"bounce at {lv:.0f}")]
    return []


# ------------------------------------------------------------------------------------------------------ part 2
@strat("V350-1", "Call at support inside the first candle, 4 lots (Daily Help Trading 2.0)", "buy",
       P=dict(maxn=1, sl=31.0, tp=52.0, steps=[(31, -4.2), (36, 6.2), (41, 15.4), (46, 23.0)]), manage=_steps,
       notes="Inside the first 5-minute candle of the day: NIFTY has opened near a support, touches it or comes within 10 points of it, and a minute closes green "
             "above it. The ATM call is bought at once. Stop 31 points of premium, target 52. When the option is up 31 points the stop goes to 4 points of loss, "
             "then in steps to 6, 15 and 23 points of profit.",
       filled="The 'morning setup' is never explained: the support alone decides here (yesterday's close first of all, its high and low, swing points, round "
              "hundreds). The rupee amounts are divided by 4 lots of 65: a loss of Rs 8,000 = 31 points, the Rs 13,500 booked = 52, the later stops of 1,600, "
              "4,000 and 6,000 = 6, 15 and 23. The profits at which the later steps are taken (36, 41, 46 points) and the ATM strike are ours.")
def _(D, Q):
    for m in range(5):
        if not np.isfinite(D.C[m]) or not D.C[m] > D.O[m]: continue
        lo = float(np.nanmin(D.L[:m + 1])); L = [x for x in P.sr(D, m, own=False) if x < D.C[m] and x < D.open + 5 and lo <= x + 10]
        if L and D.C[m] - max(L) < 40: return [{"s": 1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": Q["sl"], "ptgt_pts": Q["tp"], "tag": f"support {max(L):.0f}"}]
    return []


@strat("V350-2", "Expiry day, call on 15-minute strength above several supports (Daily Help Trading 2.0)", "buy",
       P=dict(days="exp_only", maxn=1, t0="10:00", t1="13:00", sl=15.4, tp=30.8),
       notes="Only on the weekly expiry day, from 10:00 to 1 pm: a green 15-minute candle closes above the high of the candle before it, at least 60% of it is body, "
             "and two or more supports lie within 100 points below. The ATM call is bought. Stop 15.4 points of premium, target 30.8 points.",
       filled="Rs 20,000 and Rs 40,000 are divided by the 1,300 quantity named. The supports are the usual levels (yesterday's prices, 15-minute swing points, the "
              "first 15 minutes, round hundreds). The candle, the hours ('mid morning') and the ATM strike are ours. NIFTY's own goal of 26,000 belonged to that day: "
              "the premium target ends the trade.")
def _(D, Q):
    H = P.hist(D, 15)
    for i in H.today("10:00", "13:00"):
        m = int(H.m[i]); c = float(H.c[i])
        if P.green(H, i) and c > H.h[i - 1] and P.body(H, i) >= .6 * P.rng(H, i) and sum(5 < c - x <= 100 for x in P.sr(D, m)) >= 2:
            return [{"s": 1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": Q["sl"], "ptgt_pts": Q["tp"], "tag": "15-minute break upward"}]
    return []


@strat("V351", "Calls when the recovery starts after a sharp opening breakdown (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:20", t1="10:30"),
       notes="NIFTY opens flat (within 0.25%) and then breaks down through a round hundred or yesterday's low by a 5-minute close. Nothing is done while it falls. The first "
             "green candle that closes above the high of the candle before it is the recovery: the ATM call is bought. Stop 34 points of premium. No fixed target: "
             "once the option has been up 20 points it is sold when it has given back 10.",
       filled="No stop is given: the trader's own loss limit from other videos stands in (Rs 2.4 lakh with their quantities, about 34 points of a NIFTY option). 'Booked when "
              "the profit started to shrink' became the 20 and 10 points. The recovery candle, the ATM strike and the last entry (10:30) are ours. Taught on three "
              "indices, traded on NIFTY.")
def _(D, Q):
    if not abs(D.gap) <= FLAT: return []
    H = P.hist(D, 5); down = False
    for i in H.today("09:19", "10:30"):
        lv = [x for x in (math.floor(D.open / 100) * 100.0, D.PL) if x < D.open]
        if down and P.green(H, i) and H.c[i] > H.h[i - 1]:
            m = int(H.m[i]); return [{"s": 1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": LAKH24, "trail_pts": (20.0, 10.0), "tag": "recovery after the breakdown"}]
        down |= any(H.c[i] < x for x in lv)
    return []


def _v352(D, Q, pos, m):
    g = _gain(pos, m); return "loser not held long" if m - pos.m0 >= Q["patience"] and g < 0 else None


@strat("V352", "Calls on a flat open after selling, booked when a rejection cuts the profit (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:16", t1="10:15", patience=30), manage=_v352,
       notes="Yesterday was a day of selling that closed under a round hundred, and today opens flat (within 0.25%). When the upward move starts, a green 5-minute candle closing above "
             "the high of the one before it, the ATM call is bought. No fixed target: once the option has been up 25 points it is sold when it has given back 10. "
             "Stop 34 points of premium, and a trade still losing after 30 minutes is closed.",
       filled="The unit of the 'about 350' is not said (perhaps Rs 3.5 lakh over three indices, 50 NIFTY points). As the trader leaves earlier on a rejection and stays when it "
              "goes higher, the give-back rule replaces the number. The stop is their loss limit from other videos. The entry candle, the 30 minutes and the ATM strike are "
              "ours. Taught on three indices, traded on NIFTY.")
def _(D, Q):
    if not abs(D.gap) <= FLAT or _day(D) >= 0 or not math.floor(D.PO / 100) > math.floor(D.PC / 100): return []
    H = P.hist(D, 5)
    for i in H.today("09:20", "10:15"):
        if i > H.off and P.green(H, i) and H.c[i] > H.h[i - 1]:
            m = int(H.m[i]); return [{"s": 1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": LAKH24, "trail_pts": (25.0, 10.0), "tag": "upward move starts"}]
    return []


def _taps(D, s, t0, t1, level):
    """the first touch of a pullback level since the day's last new high (s 1) / low (s -1), minute by minute.
    level(extreme, its minute) -> price or None. -> [(minute, price)]"""
    x, y = (D.H, D.L) if s > 0 else (D.L, D.H); a, e, lv, out = T(t0), None, None, []
    for m in range(min(T(t1), D.upto) + 1):
        if not np.isfinite(x[m]): continue
        if e is None or s * (x[m] - e) > 0: e = float(x[m]); lv = level(e, m); continue
        if lv is not None and s * (y[m] - lv) <= 0:
            if m >= a and s * (D.Cf[m] - lv) > -8: out.append((m, lv))
            lv = None
    return out


def _fib_round(D, s, base, fracs, near, move):
    """level(...) for _taps: the first of the Fibonacci shares that lies within `near` points of a round 50; the middle of the two"""
    def f(e, q):
        b = base(q)
        if not s * (e - b) >= move / 100 * D.open: return None
        for x in fracs:
            v = P.fib(b, e, x); r = round(v / 50) * 50.0
            if abs(v - r) <= near: return (v + r) / 2
        return None
    return f


@strat("V357", "Middle of the 0.5 Fibonacci level and a round number (Learn With Mishan)", "buy",
       P=dict(maxn=1, sl=10.0, tp=25.0, near=15.0, move=.3),
       notes="NIFTY opens and runs straight up. The move is measured from the low where it started (yesterday's last two hours count too) to today's high; its half-way "
             "level and the nearest round 50 must lie within 15 points of each other. From 11:30 the first return to the middle of the two buys the ATM call. "
             "Stop 10 points of premium, target 25, one trade a day. The mirror after a straight fall buys the put.",
       filled="Which swing to use was chosen by eye: ours starts at the lowest price of yesterday's last two hours and today. The trader's own pullback indicator is "
              "hidden and left out. Stop and target are read as points of the option, as in the example (166 to 190). The put side was not stated and is the mirror; ATM strike and a "
              "last entry at 14:45 are ours.")
def _(D, Q):
    out = []; X = D.prev_minutes(1)[255:]
    if not np.isfinite(X[:, 3]).any(): return []
    a, b = float(np.nanmin(X[:, 2])), float(np.nanmax(X[:, 1]))
    for s in (1, -1):
        base = (lambda q: min(a, float(np.nanmin(D.L[:q + 1])))) if s > 0 else (lambda q: max(b, float(np.nanmax(D.H[:q + 1]))))
        f = _fib_round(D, s, base, (.5,), Q["near"], Q["move"]); g = lambda e, q, f=f, s=s: f(e, q) if s * (e - D.open) >= Q["move"] / 100 * D.open else None
        out += [{"s": s, "m": m, "ref": float(D.Cf[m]), "pstop_pts": Q["sl"], "ptgt_pts": Q["tp"], "tag": f"pullback to {lv:.0f}"} for m, lv in _taps(D, s, "11:30", "14:45", g)]
    return sorted(out, key=lambda z: z["m"])


@strat("V358", "Puts after the support breaks on a gap-down open (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:20", t1="11:00"),
       notes="Yesterday was a day of heavy selling and today opens lower (by 0.15% or more). When a 5-minute candle closes under the nearest support below the open, and Bank Nifty is "
             "below its own open too, the ATM put is bought to follow the selling. Stop 34 points of premium, target 43 points. Such "
             "mornings are rare: once or twice a month.",
       filled="The loss limit is not named in this video: the trader's usual Rs 2.4 lakh stands in, 34 points of a NIFTY option with their quantities on three indices; the target of "
              "Rs 3 lakh is 43 points. The support is the nearest of yesterday's low, 15-minute swing points and round hundreds. Sensex is not recorded. "
              "The candle, the ATM strike and the last entry (11:00) are ours.")
def _(D, Q):
    if not D.gap <= -.15 or _day(D) >= 0: return []
    lv = P.around(P.sr(D, 0, own=False), D.open, 5)[1]; H = P.hist(D, 5)
    for i in H.today("09:19", "11:00"):
        m = int(H.m[i])
        if H.c[i] < lv and (D.bn is None or D.bn.Cf[m] < D.bn.open):
            return [{"s": -1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": LAKH24, "ptgt_pts": LAKH3, "tag": f"support {lv:.0f} broken"}]
    return []


@strat("V359", "Calls at a flat open after days of selling (Intraday Hunter)", "buy",
       P=dict(maxn=1, tx="14:30"),
       notes="NIFTY has fallen over the last three days, and yesterday it failed again: it closed below its open and under a round hundred. If today opens near yesterday's "
             "3:15 pm price (from -0.15% to +0.3%), the ATM call is bought right at the open for a recovery. Target: yesterday's high, or 43 points of premium, "
             "whichever comes first. Stop 34 points of premium, out by 2:30 pm.",
       filled="No stop is given: the trader's own loss limit from other videos stands in (Rs 2.4 lakh with their quantities, 34 points of a NIFTY option); Rs 3 lakh is 43 points. In the video "
              "yesterday had also opened higher; any failed day counts here, or it would hardly ever trade. 'By time' is taken as 2:30 pm. Three days, the ATM strike and the "
              "size of a small gap are ours.")
def _(D, Q):
    X = D.prev_minutes(1)[:361, 3]; ok = np.isfinite(X)
    if not ok.any() or _run(D) >= 0 or not D.PC < D.PO or not math.floor(D.PO / 100) > math.floor(D.PC / 100): return []
    if not -.15 <= 100 * (D.open / float(X[ok][-1]) - 1) <= .3 or not np.isfinite(D.Cf[0]): return []
    return [I(D, 1, 0, tgt=D.PH if D.PH > D.Cf[0] + 10 else None, pstop_pts=LAKH24, ptgt_pts=LAKH3, tag="recovery after days of selling")]


def _prem_levels(H, i, s0=0):
    """premium levels of an option chart known at candle i: its confirmed swing highs"""
    return [p for _, p in P.last_swings(H, i, 1, 6, 2)]


@strat("V362-1", "Premium level crossed, then retested (Learn With Mishan)", "buy",
       P=dict(maxn=2, strike="sig", expiry="near", wait=20, tol=.01),
       notes="From 11:30, in the direction of the market, on the 1-minute chart of the option that is ATM at 11:30. Its levels are the last swing highs of its own "
             "5-minute chart. The premium must close above a level, come back to it and close above it again in a rising minute: then it is bought. The first touch alone is never "
             "bought. Stop 10 points under the entry, target 25 points. Call when NIFTY is up, put when it is down.",
       filled="The trader's level indicator is hidden: the option's own swing highs stand in. Their NIFTY levels of that day (22,500 and 22,650) are not a separate condition. Market direction is NIFTY against its 15-minute average (EMA 20). The retest "
              "must come within 20 minutes. The put side was not shown and is the mirror; the strike is not stated: ATM. Two trades a day and the last entry at 14:45 are ours.")
def _(D, Q):
    a = T("11:30") - 1
    if D.upto < a or not np.isfinite(D.Cf[a]): return []
    K = D.atm(a); out = []
    for s in (1, -1):
        o = D.opt(s, K, 0); H5 = P.opt_chart(D, s, K, 0, 5, 1)
        if o is None or H5 is None: continue
        c = o["cf"]; done = -1; end = min(T("14:45"), D.upto)
        for m in range(a + 1, end + 1):
            if not (c[m] > c[m - 1]) or not np.isfinite(o["c"][m]) or m <= done: continue
            i = P.at(H5, m)
            for lv in _prem_levels(H5, i):
                if not lv + .5 <= c[m] <= lv * 1.04 or not c[m - 1] <= lv * (1 + Q["tol"]): continue
                w = c[max(m - Q["wait"], a - 20):m]; x = np.flatnonzero((w[1:] > lv + .5) & (w[:-1] <= lv))     # the minutes it crossed the level
                if len(x) and np.nanmax(w[x[-1] + 1:]) >= lv * (1 + 2 * Q["tol"]) and np.nanmin(w[x[-1] + 1:]) >= lv * (1 - Q["tol"]) and P.view(D, m) == s:
                    out.append(opt_intent(s, m, K, 0, pstop_pts=10.0, ptgt_pts=25.0, tag=f"premium level {lv:.0f} retested")); done = m + 5; break
    return sorted(out, key=lambda z: z["m"])


@strat("V362-2", "0.786 pullback at a round level with RSI through 60 (Learn With Mishan)", "buy",
       P=dict(maxn=1, t0="09:45", t1="14:45", near=15.0, fall=.3),
       notes="5-minute NIFTY has fallen at least 0.3% from the day's high and climbed back to 78.6% of that fall, where a round 50 level lies within 15 points. When RSI has crossed "
             "60 in the last six candles and a candle touches that area and closes green above it, the ATM call is bought. Target: just above the day's high, where other traders' stops lie, "
             "but at least the size of the risk. Stop under the candle (10 to 40 points). The mirror (RSI under 40) buys the put.",
       filled="No stop is given: the entry candle's low. The swing is the day's high to the lowest price after it. The RSI length is not spoken: 14. The hidden level "
              "indicator is left out. The put side, the ATM strike and the size of the fall are ours. All three together are rare, as the trader's A+ setup should be.")
def _(D, Q):
    H = P.hist(D, 5); r = H.ind("rsi", 14); out = []; a = H.off
    for i in H.today("09:45", "14:45"):
        for s in (1, -1):
            x = H.h[a:i + 1] if s > 0 else -H.l[a:i + 1]; t = a + int(np.nanargmax(x)); top = float(H.h[t] if s > 0 else H.l[t])
            if i - t < 3: continue
            lo = float(np.nanmin(H.l[t:i + 1]) if s > 0 else np.nanmax(H.h[t:i + 1]))
            if s * (top - lo) < Q["fall"] / 100 * top: continue
            v = P.fib(top, lo, .786); rd = round(v / 50) * 50.0; lv = max(v, rd) if s > 0 else min(v, rd); lim = 60 if s > 0 else 40
            if abs(v - rd) > Q["near"] or not s * (r[i] - lim) > 0 or not any(s * (r[q] - lim) <= 0 for q in range(i - 6, i)): continue
            if P.rejection(H, i, lv, s, 5):
                m = int(H.m[i]); st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); c = float(D.Cf[m]); g = top + s * 3
                out.append(I(D, s, m, st, tgt=g if s * (g - c) >= abs(c - st) else c + s * abs(c - st), tag=f"0.786 and {rd:.0f}"))
    return out


@strat("V365-2", "Two strong candles, third-candle entry for the same points (TRADING LEGEND F&O)", "buy",
       P=dict(maxn=2, t0="09:25", t1="14:45", least=40.0),
       notes="5-minute NIFTY: two strong candles in a row in one direction, the second at least as big as the first, together at least 40 points. The ATM option is bought as the third candle "
             "begins. Target: as many points as the two candles covered. If the price reaches half of that way and a candle closes back below the half-way mark against the trade, it is closed. "
             "Stop behind the second candle (10 to 40 points). Calls and puts.",
       filled="No stop is given: the second candle. 'Strong' is at least 60% body and at least an average candle. The filter is only half explained; here a pair is skipped when it turned at 1.5 or "
              "1.618 times the range of the day's first 12 minutes on the other side, unless it broke one of that range's levels. Chart, ATM strike and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; hi, lo = hl(D, 0, 12); w = hi - lo; B = D.bars(5)
    for i in H.today("09:25", "14:45"):
        if i < H.off + 1: continue
        s = P.strong(H, i)
        if not s or P.strong(H, i - 1) != s or P.rng(H, i) < P.rng(H, i - 1): continue
        a = float(H.l[i - 1] if s > 0 else H.h[i - 1]); b = float(H.c[i]); mv = abs(b - a); m = int(H.m[i])
        if mv < Q["least"]: continue
        if m >= 12:
            z = lo if s > 0 else hi; far = [z - s * w * k for k in (.5, .618)]; lv = [z - s * w * .33] + [lo + w * k for k in (0, .5, .618, 1)]
            if any(abs(a - x) <= 3 for x in far) and not any(min(a, b) < x < max(a, b) for x in lv): continue
        c = float(D.Cf[m]); half = c + s * mv / 2; ex = np.zeros(375, bool); seen = False
        for j in range(i + 1, H.off + B.n):
            if not np.isfinite(H.c[j]): break
            seen |= s * ((H.h[j] if s > 0 else H.l[j]) - half) >= 0
            if seen and s * (H.c[j] - half) < 0 and P.color(H, j) == -s: ex[int(H.m[j])] = True
        out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), pts=mv, sig=ex, tag=f"two candles, {mv:.0f} points"))
    return out


@strat("V366", "Put at a flat open above a twice-held support (Intraday Hunter)", "buy",
       P=dict(maxn=1),
       notes="For two days Bank Nifty has stayed above the same 500 level and come within 0.5% of it, and yesterday was no day of selling, so few sellers are in the market. When NIFTY "
             "opens flat to slightly lower (from -0.4% to +0.15%), the ATM put is bought after the first five minutes. It is booked on a sudden burst: a red 5-minute Bank "
             "Nifty candle 1.5 times the average. Stop 34 points of premium; else out at 3:15 pm. A rare trade, "
             "about twice a month.",
       filled="The rupee loss limit is not named here; the trader's usual Rs 2.4 lakh is 34 points of a NIFTY option with their quantities on three indices. How few sellers are trapped is their "
              "judgement: the two conditions above stand in. What a burst is, the five minutes and the ATM strike are ours. Only the put side is taught; NIFTY's put is traded.")
def _(D, Q):
    X = D.bn or D; d = X.daily_series(2)
    if len(d) < 2 or not -.4 <= D.gap <= .15 or _day(D) < 0 or not np.isfinite(D.Cf[4]): return []
    lv = math.floor(min(d[:, 2]) / 500) * 500.0
    if not all(0 <= x - lv <= .005 * lv for x in d[:, 2]): return []
    H = P.hist(X, 5); n = X.bars(5).n; ex = np.zeros(375, bool)
    for j in range(H.off + 1, H.off + n):
        if np.isfinite(H.c[j]) and P.strong(H, j, .6, 1.5) < 0: ex[int(H.m[j])] = True
    return [{"s": -1, "m": 4, "ref": float(D.Cf[4]), "pstop_pts": LAKH24, "sig": ex, "tag": "no sellers to push it up"}]


# ------------------------------------------------------------------------------------------------------ part 3
@strat("V367", "Put at a selling level or trend line, second try after a stop (Daily Help Trading 2.0)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:30", sl=29.0, tp=48.0, near=6.0),
       notes="First trade, until 10:15: a 5-minute candle rises into a selling level or a falling trend line of the 15-minute chart and closes red below it: the ATM put is "
             "bought. Stop 29 points of premium, target 48. Only if that trade was stopped out, a second put is bought later at a resistance in the same way, with a small stop "
             "just above it (10 to 40 NIFTY points) and a target of twice the risk.",
       filled="The 'fire setup' is kept for a paid course and the levels are drawn by eye: here they are yesterday's prices and the turning points of the 15-minute chart, and the "
              "line through its last two falling highs. The first trade's Rs 7,000 to 8,000 and 12,000 to 13,000 are divided by 4 lots of 65. Both trades are one lot, though the "
              "second one was larger. World news and leaving by hand in a fast move are not copied. Only puts are taught.")
def _(D, Q):
    H = P.hist(D, 5); F = P.hist(D, 15); out = []; second = []
    for i in H.today("09:20", "14:30"):
        if P.color(H, i) >= 0: continue
        m = int(H.m[i]); q = P.at(F, max(m - 5, 0)); L = P.sr(D, max(m - 5, 0), rounds=False); g = P.trendline(F, q, 1, 3, rise=False)
        if g is not None: L = L + [g[0]]
        lv = next((x for x in L if P.rejection(H, i, x, -1, Q["near"]) and x - H.c[i] < 40), None)
        if lv is None: continue
        if m < T("10:15"): out.append({"s": -1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": Q["sl"], "ptgt_pts": Q["tp"], "tag": f"selling level {lv:.0f}"})
        out.append(I(D, -1, m, P.stop_by(D, -1, m, max(lv, H.h[i])), rr=2, after="stop", tag=f"second try at {lv:.0f}"))
    return out


@strat("V368-1", "Strong first candle, pullback, cross and retest with RSI 60 (Learn With Mishan)", "buy",
       P=dict(maxn=1, t0="11:30", t1="14:45", sl=10.0, tp=25.0, near=15.0),
       notes="The first 15-minute candle must be large (larger than on 60% of the last 20 days) and at least 60% body; its colour gives the direction. The price must "
             "then give back half of it. From 11:30, when a 5-minute candle has closed back above the 0.3 pullback level of the day's move (with a round 50 within 15 points) and RSI has "
             "crossed 60, the retest of that level that closes green buys the ATM call. Stop 10 points of premium, target 25. Mirror for puts with RSI 40.",
       filled="The premium level of the hidden indicator is left out. The day's move is taken from the far end of the first candle to the day's high (low). RSI has the usual 14. The candle "
              "was 250 points that day: 'large' compares with the same candle of the last 20 days. 11:30 holds on expiry days too. The put side and the ATM strike are ours. "
              "Many conditions together: a rare trade.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; B = D.bars(15); o, h, l, c = B.o[0], B.h[0], B.l[0], B.c[0]
    if not np.isfinite(c) or not h > l or abs(c - o) < .6 * (h - l) or not range_rank(D, 0, 15) >= .6: return []
    s = 1 if c > o else -1; r = H.ind("rsi", 14); lim = 60 if s > 0 else 40; base = float(l if s > 0 else h); mid = (h + l) / 2; out = []
    for i in H.today("11:30", "14:45"):
        x = H.h[a:i + 1] if s > 0 else -H.l[a:i + 1]; t = a + int(np.nanargmax(x)); top = float(H.h[t] if s > 0 else H.l[t])
        y = float(np.nanmin(H.l[a + 3:i + 1]) if s > 0 else np.nanmax(H.h[a + 3:i + 1]))
        if s * (y - mid) > 0: continue                                         # half of the first candle has not been given back yet
        v = P.fib(base, top, .3); rd = round(v / 50) * 50.0
        if abs(v - rd) > Q["near"]: continue
        lv = max(v, rd) if s > 0 else min(v, rd)
        crossed = any(s * (H.c[j] - lv) > 0 and s * (H.c[j - 1] - lv) <= 0 for j in range(max(i - 12, a + 3), i))
        rs = s * (r[i] - lim) > -3 and any(s * (r[j] - lim) > 0 and s * (r[j - 1] - lim) <= 0 for j in range(max(i - 12, a + 3), i + 1))
        if crossed and rs and P.rejection(H, i, lv, s, 5):
            m = int(H.m[i]); out.append({"s": s, "m": m, "ref": float(D.Cf[m]), "pstop_pts": Q["sl"], "ptgt_pts": Q["tp"], "tag": f"{lv:.0f} crossed and retested"})
    return out


@strat("V372-2", "Lower high after the first rise, put (PhyZan swing 2)", "buy",
       P=dict(maxn=1, t0="09:45", t1="14:30", rise=.3, less=8.0, rr_t=3.0),
       notes="A big first move up (at least 0.3% from the day's low) sets the day's resistance. The price falls, giving back at least a third, rises again and turns "
             "down at least 8 points short of the resistance: a lower high. The red 5-minute candle that turns it, an engulfing one or one closing under the low of the candle before, buys "
             "the ATM put, from 9:45 to 2:30 pm. Stop above the lower high (10 to 40 points), target 1:3. A new high of the day sets a new resistance.",
       filled="The stop is not stated: just above the lower high. The 1:3 was said for the twin setup (higher low). How big the first rise is, the third given back and the 8 points are "
              "ours, so is the ATM strike. Bank Nifty is not traded.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; out = []
    for i in H.today("09:45", "14:30"):
        t = a + int(np.nanargmax(H.h[a:i + 1])); top = float(H.h[t]); base = float(np.nanmin(H.l[a:t + 1]))
        if i - t < 3 or top - base < Q["rise"] / 100 * top or not P.red(H, i): continue
        j = t + 1 + int(np.nanargmin(H.l[t + 1:i])); dip = float(H.l[j])                       # the low of the fall
        if top - dip < (top - base) / 3 or i - j < 1: continue
        lh = float(np.nanmax(H.h[j + 1:i + 1])); q = j + 1 + int(np.nanargmax(H.h[j + 1:i + 1]))
        if i - q > 1 or not (top - lh >= Q["less"] and lh - dip >= .3 * (top - dip)): continue
        if P.engulf(H, i) < 0 or H.c[i] < H.l[i - 1]:
            m = int(H.m[i]); out.append(I(D, -1, m, P.stop_by(D, -1, m, lh), rr=Q["rr_t"], tag="lower high"))
    return out


def _tested(H, i, s, n=4, look=6, tol=.0007, bounce=15.0):
    """the day's high (s 1) / low (s -1) was set earlier, left by `bounce` points and tested in a row by the last n to `look` candles before i -> level or None"""
    a = H.off
    if i - a < n + 3: return None
    x = H.h if s > 0 else H.l; y = H.l if s > 0 else H.h; w = range(i - n, i); lv = float(np.nanmax(x[a:i]) if s > 0 else np.nanmin(x[a:i]))
    tol = tol * lv; near = [j for j in range(max(i - look, a), i) if s * (lv - x[j]) <= tol]
    if not all(s * (lv - x[j]) <= 2 * tol for j in w) or len(near) < 3: return None
    f = next(j for j in range(a, i) if s * (lv - x[j]) <= tol)                                 # where the level was made
    return lv if i - f > n and any(s * (lv - y[j]) >= bounce for j in range(f, i - n)) else None


def _v3723(D, Q, pos, m):
    """price goes sideways after the break instead of moving on"""
    n = m - pos.m0; return "sideways again after the break" if n >= Q["wait"] and n % 5 == 0 and pos.s * (D.Cf[m] - pos.ref) < 5 else None


@strat("V372-3", "Break of a support tested again and again, put (PhyZan swing 3)", "buy",
       P=dict(maxn=2, t0="09:45", t1="14:30", rr_t=2.0, wait=20), manage=_v3723,
       notes="NIFTY makes a low, bounces and comes back to it. At least four 5-minute candles in a row stay close to that low, at least three of the last six touch it, without breaking it. "
             "The first candle that closes below it buys the ATM put, between 9:45 and 2:30 pm. If the range breaks upward there is no trade. Stop above the last candle (10 to 40 "
             "points), target 1:2. If NIFTY is not at least 5 points lower after 20 minutes, the trade is closed early.",
       filled="Stop and target are not stated: the breaking candle and twice the risk. 'Close to the low' is within 0.14%, a touch within 0.07% (about 17 points). How long to give it before "
              "'consolidates again' counts is ours: 20 minutes. ATM strike of NIFTY; Bank Nifty is not traded.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:45", "14:30"):
        lv = _tested(H, i, -1)
        if lv is not None and H.c[i] < lv: m = int(H.m[i]); out.append(I(D, -1, m, P.stop_by(D, -1, m, H.h[i]), rr=Q["rr_t"], tag=f"tested support {lv:.0f} broken"))
    return out


@strat("V372-4", "Break of a resistance tested again and again, call (PhyZan swing 4)", "buy",
       P=dict(maxn=2, t0="09:45", t1="14:30", rr_t=2.0),
       notes="NIFTY rises to the day's high, dips and comes back. At least four 5-minute candles in a row stay close under that high, at least three of the last six touch it, without breaking it. "
             "The first candle that closes above it buys the ATM call, between 9:45 and 2:30 pm. If the range breaks downward there is no trade. Stop under the "
             "breaking candle (10 to 40 points), target 1:2.",
       filled="Stop and target are not stated: the breaking candle and twice the risk. 'Close to the high' is within 0.14%, a touch within 0.07% (about 17 points). 'Not near the close' is "
              "taken as 2:30 pm, from the same trader's other setup. ATM strike of NIFTY; Bank Nifty is not traded.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:45", "14:30"):
        lv = _tested(H, i, 1)
        if lv is not None and H.c[i] > lv: m = int(H.m[i]); out.append(I(D, 1, m, P.stop_by(D, 1, m, H.l[i]), rr=Q["rr_t"], tag=f"tested resistance {lv:.0f} broken"))
    return out


@strat("V374", "Point-of-control line of the first two candles (Unique Telugu Trader)", "buy",
       P=dict(maxn=2, t0="09:23", t1="14:45", rr_t=2.0),
       notes="3-minute NIFTY. The price at which most was traded during the first two candles (9:15 to 9:21) gives one line for the whole day. A green candle closing above the line "
             "buys the ATM call, a red candle closing below it buys the ATM put, each time the price changes side. Stop beyond the candle (10 to 40 points), target 1:2. After a stop the next signal on the same "
             "line is taken, two trades a day at most.",
       filled="Stop and target are not stated. The example is a Bank Nifty option chart and it is not said whether the index or the option is read: NIFTY's own chart is used. An index has no "
              "volume: the contracts traded in the near options in each minute stand in. The ATM strike and the two trades are ours.")
def _(D, Q):
    if D.upto < 5: return []
    p = vol_profile({"h": D.H, "l": D.L, "v": P.volume(D)}, 0, 6, step=1.0)
    if p is None: return []
    lv = p[0]; H = P.hist(D, 3); out = []; side = 0
    for i in H.today("09:20", "14:45"):
        s = P.color(H, i)
        if s and s * (H.c[i] - lv) > 0 and side != s:
            side = s; m = int(H.m[i])
            if m > 5: out.append(I(D, s, m, P.stop_by(D, s, m, min(H.l[i], lv) if s > 0 else max(H.h[i], lv)), rr=Q["rr_t"], tag=f"line {lv:.0f}"))
    return out


@strat("V376-1", "Hammer after a pullback in a strong uptrend (Dev Invisible Trading)", "buy",
       P=dict(maxn=1, t0="09:45", t1="14:45", near=.0012, rr_t=2.0),
       notes="Only in an uptrend: yesterday's close is above that of five days before and above the 20-day average. NIFTY pulls back at least 0.3% from the highest price of today and yesterday to a "
             "support, and a hammer forms there on the 15- or 30-minute chart. The ATM call is bought when one of the next four candles closes above the hammer's top. Stop: the hammer's low. Target 1:2.",
       filled="24,800 to 24,912 was one day's zone: here any support by yesterday's prices, 15-minute swing points and round hundreds, within 0.12% of the hammer's low. No target number is "
              "given: twice the risk. Size of the pullback, waiting time and ATM strike are ours. Dips only: no puts. It needs a hammer in the right place, so it is not frequent.")
def _(D, Q):
    c = D.daily_series(6)[:, 3]
    if len(c) < 6 or not c[-1] > c[0] or P.day_view(D) < 0: return []
    out = []
    for tf, back in ((15, 25), (30, 12)):
        H = P.hist(D, tf)
        for i in H.today("09:45", "14:45"):
            for j in range(i - 1, max(i - 5, 1), -1):
                if P.pin(H, j) != 1: continue
                hi, lo = float(H.h[j]), float(H.l[j]); top = float(np.nanmax(H.h[max(j - back, 0):j])); m = int(H.m[i])
                if top - lo < .003 * top or not H.c[i] > hi or any(H.c[q] > hi or H.l[q] < lo for q in range(j + 1, i)) or H.l[i] < lo: break
                L = P.sr(D, int(H.m[j]) if H.m[j] >= 0 else 0, own=False)
                if any(abs(x - lo) <= Q["near"] * x for x in L): out.append(I(D, 1, m, lo - 1 if D.Cf[m] - lo >= 5 else D.Cf[m] - 6, rr=Q["rr_t"], tag=f"hammer, {tf} minutes"))
                break
    return sorted(out, key=lambda z: z["m"])


def _breakout(D, m0, s, lv):
    """exit [375]: a 5-minute close of Bank Nifty beyond its next multiple of 500, seen from minute m0"""
    if D.bn is None: return None
    c = float(D.bn.Cf[m0]); r = (math.floor(c / 500) + (1 if s > 0 else 0)) * 500.0
    with np.errstate(invalid="ignore"): return sig_from(D, 5, s * (D.bn.bars(5).c - r) > 0)


@strat("V379", "Call below the resistance in an uptrend, booked at the breakout (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:19", t1="10:00", most=.3),
       notes="NIFTY has risen over the last three days and does not open with a gap down. After the open there is a small rejection: a red 5-minute candle or one that closes in the lower half of its range, no more than 0.3% "
             "under the day's high, while the price is below the next resistance. The ATM call is bought before the breakout. It is booked when NIFTY passes that resistance, or when "
             "Bank Nifty closes above its next multiple of 500. Stop 34 points of premium.",
       filled="No stop is stated: the trader's own loss limit from other videos stands in (Rs 2.4 lakh with their quantities on three indices, 34 points of a NIFTY option). The resistance is the "
              "next of yesterday's prices, swing points and round hundreds at least 15 points away. Which buyers are 'flushed' is their judgement. The candle, the hour (to 10:00) and the ATM strike are ours.")
def _(D, Q):
    if _run(D) <= 0 or not D.gap >= -.15: return []
    H = P.hist(D, 5)
    for i in H.today("09:19", "10:00"):
        m = int(H.m[i]); hi = P.so_far(D, m)[0]; c = float(D.Cf[m])
        if P.red(H, i) or H.c[i] < (H.h[i] + H.l[i]) / 2:
            if hi - c > Q["most"] / 100 * hi: return []                         # a sudden large selling: no trade
            up = P.around(P.sr(D, m, own=False), c, 15)[0]
            if up == up: return [I(D, 1, m, tgt=up + 2, pstop_pts=LAKH24, sig=_breakout(D, m, 1, up), tag=f"below {up:.0f}")]
    return []


@strat("V382-2", "After 11:30, pullback to the middle of two crossed levels (Learn With Mishan)", "buy",
       P=dict(maxn=1, sl=10.0, tp=25.0, move=.5, steps=[(20, 0.0)]), manage=_steps,
       notes="NIFTY has already run up at least 0.5% from the day's low and has crossed two round 50 levels. From 11:30 the first pullback to the middle between those two levels "
             "buys the ATM call. Stop 10 points of premium, target 25; once 20 points have been made the stop is at the buying price. One trade a day. The mirror after a fall buys the put.",
       filled="The premium level comes from a hidden indicator; the trader describes it as a level between two levels the market has already crossed, so the middle of the two last round "
              "50 levels on NIFTY stands in (22,675 in the example). The run was 150 points that day (about 0.65%); 0.5% is asked here. The put side was not stated. ATM strike and last entry at 14:45 are ours.")
def _(D, Q):
    out = []
    for s in (1, -1):
        def f(e, q, s=s):
            b = float(np.nanmin(D.L[:q + 1]) if s > 0 else np.nanmax(D.H[:q + 1]))
            if not s * (e - b) >= Q["move"] / 100 * D.open: return None
            return (math.floor((e - 3) / 50) * 50 - 25.0) if s > 0 else (math.ceil((e + 3) / 50) * 50 + 25.0)
        out += [{"s": s, "m": m, "ref": float(D.Cf[m]), "pstop_pts": Q["sl"], "ptgt_pts": Q["tp"], "tag": f"pullback to {lv:.0f}"} for m, lv in _taps(D, s, "11:30", "14:45", f)]
    return sorted(out, key=lambda z: z["m"])


@strat("V383", "Middle of two 50% Fibonacci zones after a structure break (Learn With Mishan)", "buy",
       P=dict(maxn=1, sl=10.0, tp=30.0, near=40.0, steps=[(20, 0.0)]), manage=_steps,
       notes="5-minute NIFTY makes a lower low, then breaks that structure by rising above the last swing high. The half-way level of the whole rise from the low and that of the last smaller rise "
             "inside it must lie within 40 points of each other. From 11:30 the first return to the middle of the two buys the ATM call. Stop 10 points of premium, target 30; the stop goes to the "
             "buying price after 20 points. One trade a day; the mirror buys the put.",
       filled="The two swings were picked by eye: here from the day's low to the high since, and from the last confirmed swing low inside it to the same high. Stop and target were said in two "
              "versions (10 or 25, 30 or 50 points): the ones of the live trade are used. The hidden level indicator is left out. The put side, the ATM strike and the 40 points are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; a = H.off
    for i in H.today("10:00", "14:40"):
        for s in (1, -1):
            x, y = (H.h, H.l) if s > 0 else (H.l, H.h); ext = lambda z, d: int(np.nanargmax(z) if d > 0 else np.nanargmin(z))
            lo = a + ext(y[a:i + 1], -s); hi = lo + ext(x[lo:i + 1], s)
            if hi - lo < 3 or i <= hi: continue
            old = [p for q, p, d, known in P.swings(H, 2) if d == s and q < lo and q >= lo - 40]; ins = [(q, p) for q, p, d, known in P.swings(H, 2) if d == -s and lo < q < hi and known <= i]
            if not old or not ins or not s * (x[hi] - old[-1]) > 0: continue
            z1, z2 = P.fib(y[lo], x[hi], .5), P.fib(ins[-1][1], x[hi], .5); lv = (z1 + z2) / 2
            if abs(z1 - z2) > Q["near"]: continue
            t = int(H.m[i]); y1 = D.L if s > 0 else D.H; h0 = int(H.m[hi])
            with np.errstate(invalid="ignore"):
                if (s * (y1[h0 + 1:t + 1] - lv) <= 0).any(): continue                          # touched before
            for m in range(max(t + 1, T("11:30")), min(t + 5, 330, D.upto) + 1):
                if s * (y1[m] - lv) <= 0:
                    if s * (D.Cf[m] - lv) > -8: out.append({"s": s, "m": m, "ref": float(D.Cf[m]), "pstop_pts": Q["sl"], "ptgt_pts": Q["tp"], "tag": f"middle of two 50% levels {lv:.0f}"})
                    break
    return sorted(out, key=lambda z: z["m"])


def _fell_and_recovered(D):
    """yesterday fell at least 0.4% from a high and won back at least half of it before the close, and closed a little below the top of that recovery"""
    X = D.prev_minutes(1); X = X[np.isfinite(X[:, 3])]
    if len(X) < 100: return False
    b = int(np.argmin(X[:, 2])); lo = float(X[b, 2]); top = float(X[:b + 1, 1].max()); c = float(X[-1, 3]); top2 = float(X[b:, 1].max())
    return top - lo >= .004 * top and top2 - lo >= .5 * (top - lo) and c - lo >= .3 * (top - lo) and c < top2 - 5


@strat("V384", "Calls on a flat open after a sell-off and recovery (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:19", t1="10:00"),
       notes="Yesterday NIFTY fell at least 0.4% and then won back at least half of it, and gave a little of that back before the close, which pushed the buyers out. Today it opens flat or slightly lower (from "
             "-0.4% to +0.25%). The first 5-minute candle that closes green buys the ATM call. Target 43 points of premium, stop 34 points; else out at 3:15 pm. Never after a gap up.",
       filled="No stop is given: the trader's own loss limit from other videos stands in (Rs 2.4 lakh with their quantities on three indices, 34 points of a NIFTY option); Rs 3 lakh is 43 points. "
              "How big the fall and the recovery must be, the green candle, the hour (to 10:00) and the ATM strike are ours.")
def _(D, Q):
    if not -.4 <= D.gap <= FLAT or not _fell_and_recovered(D): return []
    H = P.hist(D, 5)
    for i in H.today("09:19", "10:00"):
        if P.green(H, i): m = int(H.m[i]); return [{"s": 1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": LAKH24, "ptgt_pts": LAKH3, "tag": "buyers already pushed out"}]
    return []


@strat("V385", "Call on the first dip after a gap up in an uptrend (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:16", t1="09:45", wait=15, goal=1.25), manage=_lagging,
       notes="NIFTY has risen over the last three days and opens at least 0.25% higher. As soon as it dips under its opening price in the first half hour (by 0.03% or more), the ATM call is bought. Target: a rise of 1.25% in "
             "NIFTY. It is booked earlier when, after 15 minutes, only Bank Nifty is still rising while NIFTY lags. Stop 34 points of premium; else out at 3:15 pm. In a "
             "falling market it may not trade for weeks.",
       filled="No stop is given: the trader's own loss limit from other videos stands in (Rs 2.4 lakh with their quantities on three indices, 34 points of a NIFTY option). The 720 to 740 points expected in "
              "Bank Nifty are about 1.25%, used on NIFTY. The size of the gap and the dip and the ATM strike are ours.")
def _(D, Q):
    if _run(D) <= 0 or not D.gap >= .25: return []
    for m in range(1, 31):
        if D.L[m] <= D.open * .9997 and np.isfinite(D.C[m]): return [I(D, 1, m, tgt=D.Cf[m] * (1 + Q["goal"] / 100), pstop_pts=LAKH24, tag="dip after the gap up")]
    return []


@strat("V387", "Calls after a sharp rejection under a round number near the highs (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:20", t1="11:00"),
       notes="NIFTY has risen over the last three days, closed within 1.5% of its 20-day high and opens flat (within 0.25%). A sharp fall takes it below a round number. The trader waits; when a green "
             "5-minute candle closes back above that number, the ATM call is bought. Target and stop are both 43 points of premium; else out at 3:15 pm. "
             "Away from the highs it does not trade at all, so it is rare.",
       filled="Rs 3 lakh over the trader's three indices is about 43 points of a NIFTY option with their quantities; the loss they accept is about the same. 61,000 on Bank Nifty became a multiple of 50 on "
              "NIFTY. 'Wait for the market to cover' is the close back above it. How near the highs, the hour (to 11:00) and the ATM strike are ours.")
def _(D, Q):
    d = D.daily_series(20)
    if _run(D) <= 0 or not abs(D.gap) <= FLAT or D.PC < .985 * d[:, 1].max(): return []
    H = P.hist(D, 5)
    for i in H.today("09:19", "11:00"):
        lo = float(np.nanmin(H.l[H.off:i + 1])); hi = float(np.nanmax(H.h[H.off:i + 1])); lv = math.ceil(lo / 50) * 50.0
        if lv < hi and any(H.c[q] < lv for q in range(H.off, i)) and P.green(H, i) and H.c[i] > lv:
            m = int(H.m[i]); return [{"s": 1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": LAKH3, "ptgt_pts": LAKH3, "tag": f"back above {lv:.0f}"}]
    return []


# ------------------------------------------------------------------------------------------------------ part 4
def _bank_up(D, Q, pos, m):
    """a put is left when Bank Nifty rises strongly, whatever NIFTY does"""
    return "Bank Nifty keeps rising" if D.bn is not None and _pct(D.bn, pos.m0, m) >= Q["bnup"] else None


@strat("V390", "Put against the buyers of a gap up (Intraday Hunter)", "buy",
       P=dict(maxn=1, tx="10:30", bnup=.25), manage=_bank_up,
       notes="NIFTY opens at least 0.15% higher and is still at or above its opening price after the first five minutes: only buyers are in the market. The ATM put is bought while the price is still "
             "above yesterday's close, waiting for a break of that close. Target 43 points of premium. Stop 34 points, and out at once when Bank Nifty has risen 0.25% since the entry. Everything is closed by 10:30.",
       filled="The loss limit is not named here: the trader's usual Rs 2.4 lakh (34 points of a NIFTY option with their quantities on three indices); for the 'bigger target' their larger goal of Rs 3 lakh, "
              "43 points. The video was an expiry day with the indices on round numbers; the reasoning is about the gap, so it is played on every day. The five minutes and the 0.25% are ours.")
def _(D, Q):
    if not D.gap >= .15 or not np.isfinite(D.Cf[4]) or not D.Cf[4] >= D.open: return []
    return [{"s": -1, "m": 4, "ref": float(D.Cf[4]), "pstop_pts": LAKH24, "ptgt_pts": LAKH3, "tag": "gap up, only buyers"}]


def _calm(D, m, most):
    """the day so far is not volatile: its range is at most `most` %"""
    h, l = P.so_far(D, m); return h - l <= most / 100 * D.open


@strat("V392", "Call on the small dip after a big gap up (Intraday Hunter)", "buy",
       P=dict(maxn=1, tx="10:30", gap=.4, calm=.35),
       notes="NIFTY opens at least 0.4% higher and is calm: the range so far is no more than 0.35%. When it dips a little under its opening price in the first 20 minutes, the ATM call is bought to go with "
             "the move. Target 43 points of premium, stop 34 points, closed by 10:30. No trade in a wild opening.",
       filled="Rs 3 lakh over the trader's three indices is about 43 points of a NIFTY option with their quantities. They only say that a small loss is acceptable: their loss limit of Rs 2.4 lakh from other "
              "videos stands in, 34 points. The sizes of the gap, the dip (0.03%) and the calm opening and the ATM strike are ours. Big gaps are rare: a few a month.")
def _(D, Q):
    if not D.gap >= Q["gap"]: return []
    for m in range(1, 21):
        if D.L[m] <= D.open * .9997 and np.isfinite(D.C[m]):
            return [{"s": 1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": LAKH24, "ptgt_pts": LAKH3, "tag": "dip after a big gap up"}] if _calm(D, m, Q["calm"]) else []
    return []


@strat("V394", "Put after a gap up, a rejection and a lower high (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:24", t1="10:00", tx="10:30", bnup=.25), manage=_bank_up,
       notes="NIFTY opens at least 0.15% higher and is rejected: a red 5-minute candle stays under the day's high and closes below the low of the candle before it. The ATM put is bought. Target and stop are "
             "both 34 points of premium. It is left early when Bank Nifty comes within 50 points of its next multiple of 500 above, or has risen 0.25% since the entry. Closed by 10:30.",
       filled="Stop and target are only described ('an average loss', 'a good profit'): the trader's usual Rs 2.4 lakh for both, 34 points of a NIFTY option with their quantities on three indices. The round "
              "number of that day was 58,000 on Bank Nifty. The candle rule, the 0.25% and the ATM strike are ours.")
def _(D, Q):
    if not D.gap >= .15: return []
    H = P.hist(D, 5)
    for i in H.today("09:24", "10:00"):
        if P.red(H, i) and H.h[i] < float(np.nanmax(H.h[H.off:i])) and H.c[i] < H.l[i - 1]:
            m = int(H.m[i]); it = {"s": -1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": LAKH24, "ptgt_pts": LAKH24, "tag": "lower high after the gap up"}
            if D.bn is not None:
                r = math.ceil((D.bn.Cf[m] + 75) / 500) * 500.0 - 50
                with np.errstate(invalid="ignore"): it["sig"] = np.asarray(D.bn.H >= r, bool)
            return [it]
    return []


@strat("V397-1", "Break of a round level after a narrow morning, no retest (Learn With Mishan)", "buy",
       P=dict(maxn=1, t0="11:30", t1="14:45", sl=15.0, tp=25.0),
       notes="From 11:30: for the last hour every 5-minute candle has closed between two neighbouring round hundreds of NIFTY. The first candle that closes above the upper one buys the ATM call, below the lower "
             "one the ATM put, at once, without waiting for a retest. Stop 15 points of premium, target 25 points; a put is also booked when NIFTY reaches the day's low. One trade a day.",
       filled="Stops of 15 and 10 points are both spoken: 15 was the one used. The narrow range was judged by eye: here one hour between the two levels. That day began with a gap up; as the trader "
              "takes either direction, it is not asked for. The trader's hidden indicator for the entry price is left out. The 5-minute chart and the ATM strike are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("11:30", "14:45"):
        w = H.c[i - 12:i]; lo = math.floor(float(np.nanmean(w)) / 100) * 100.0; hi = lo + 100; s = 1 if H.c[i] > hi else -1 if H.c[i] < lo else 0
        if s and np.nanmin(w) >= lo and np.nanmax(w) <= hi:
            m = int(H.m[i]); dl = P.so_far(D, m)[1]; c = float(D.Cf[m])
            out.append(I(D, s, m, tgt=dl if s < 0 and c - dl >= 10 else None, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=f"{hi if s > 0 else lo:.0f} broken"))
    return out


def _v401(D, Q, pos, m):
    """stays while the profit grows; once the goal was reached it leaves when the profit falls back"""
    g, x = _gain(pos, m), pos.x
    if not g == g: return None
    x["top"] = max(x.get("top", 0.0), g); return "profit began to fall" if x["top"] >= Q["goal"] and g <= max(x["top"] - 5, Q["goal"] - 5) else None


@strat("V401", "Call at once on a big gap up in an uptrend (Intraday Hunter)", "buy",
       P=dict(maxn=1, tx="10:30", gap=.35, calm=.35, goal=LAKH3), manage=_v401,
       notes="NIFTY has risen over the last three days and opens at least 0.35% higher. If the first five minutes are calm (a range of no more than 0.35%), the ATM call is bought at their end without any other sign. The trader stays while the profit grows: "
             "once the option has been up 43 points it is sold when it falls back by 5. Stop 34 points of premium, closed by 10:30. In a falling market it does not trade for weeks.",
       filled="No stop is stated: the trader's own loss limit from other videos stands in (Rs 2.4 lakh with their quantities on three indices, 34 points of a NIFTY option); Rs 3 lakh is 43 points. The size of the "
              "gap, the measure of a calm opening, the 5 points and the ATM strike are ours. Taught mainly on Bank Nifty, traded on NIFTY.")
def _(D, Q):
    if _run(D) <= 0 or not D.gap >= Q["gap"] or not np.isfinite(D.Cf[4]) or not _calm(D, 4, Q["calm"]): return []
    return [{"s": 1, "m": 4, "ref": float(D.Cf[4]), "pstop_pts": LAKH24, "tag": "big gap up in an uptrend"}]


@strat("V402", "Quick put at a flat open after a down day (Intraday Hunter)", "buy",
       P=dict(maxn=1, tx="10:30", goal1=LAKH24), manage=_smaller,
       notes="Yesterday was a down day and NIFTY opens flat or slightly higher (from -0.15% to +0.4%). The ATM put is bought right after the first minute, with no other sign. Target 34 points of premium, "
             "or 43 points when NIFTY and Bank Nifty are both falling. Stop 34 points. Closed by 10:30.",
       filled="Rs 2.4 lakh of profit or loss over the trader's three indices is about 34 points of a NIFTY option with their quantities; 43 points is the Rs 3 lakh of their other videos, used for the "
              "'widened' target. They once let the loss grow to Rs 3 lakh; that is not copied. Sensex is not recorded. A down day is a fall of at least 0.3% from open to close, or a day that fell all along. The ATM strike is ours.")
def _(D, Q):
    if not -.15 <= D.gap <= .4 or _day(D) >= 0 or not np.isfinite(D.Cf[0]): return []
    return [{"s": -1, "m": 0, "ref": float(D.Cf[0]), "pstop_pts": LAKH24, "ptgt_pts": LAKH3, "tag": "flat open after a down day"}]


@strat("V407", "Put after a small push up from a flat open (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:15", t1="09:45", tx="10:30", goal1=LAKH24), manage=_smaller,
       notes="Yesterday closed with a retracement, at least 0.15% above the low of its last two hours. Today opens flat or slightly higher (from -0.15% to +0.4%). When NIFTY has been pushed 0.1% above its open in the first half "
             "hour, the ATM put is bought. Target 34 points of premium, 43 when NIFTY and Bank Nifty fall together; also booked when yesterday's late low is reached. Stop 34 points, closed by 10:30.",
       filled="No stop is stated: the trader's usual loss limit stands in (Rs 2.4 lakh with their quantities on three indices, 34 points of a NIFTY option). The 'lower point' is taken as the low of yesterday's last two hours. "
              "The two-day holiday of that week is not a condition. Sizes, hours and the ATM strike are ours.")
def _(D, Q):
    X = D.prev_minutes(1)[255:]
    if not -.15 <= D.gap <= .4 or not np.isfinite(X[:, 2]).any(): return []
    lo = float(np.nanmin(X[:, 2]))
    if D.PC - lo < .0015 * D.PC: return []
    for m in range(0, 31):
        if D.H[m] >= D.open * 1.001 and np.isfinite(D.C[m]): return [I(D, -1, m, tgt=lo if D.Cf[m] - lo >= 10 else None, pstop_pts=LAKH24, ptgt_pts=LAKH3, tag="push up from a flat open")]
    return []


@strat("V412", "Expiry day, call at a flat open after a sell-off and recovery (Intraday Hunter)", "buy",
       P=dict(days="exp_only", maxn=1, t0="09:19", t1="10:00", tx="10:30", pstop=.2, ptgt=.225),
       notes="Only on the weekly expiry day: the day before NIFTY fell at least 0.4%, won back at least half of it and gave a little back. Today opens flat (within 0.25%). The first green 5-minute candle buys the ATM call. "
             "Stop 20% of the premium or a move under the nearest support (10 to 40 points), target 22.5%. Closed by 10:30. The three conditions together come only every month or two.",
       filled="The levels were spoken as premiums: 160 the lowest accepted, 240 to 250 the goal. The buying price is not said; taking about 200 gives -20% and +22.5%, used on whatever the option costs. 22,625 as "
              "support became the nearest level below. Bank Nifty and Sensex calls were bought: here NIFTY's. The candle, the hour and the ATM strike are ours.")
def _(D, Q):
    if not abs(D.gap) <= FLAT or not _fell_and_recovered(D): return []
    H = P.hist(D, 5)
    for i in H.today("09:19", "10:00"):
        if P.green(H, i):
            m = int(H.m[i]); lv = P.around(P.sr(D, m, own=False), float(D.Cf[m]), 5)[1]; return [I(D, 1, m, P.stop_by(D, 1, m, lv), tag="expiry day, buyers shaken out")]
    return []


@strat("V413", "Put after a big gap down and a small recovery (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:19", t1="10:00", tx="10:30", gap=.4),
       notes="NIFTY opens at least 0.4% lower. It is not sold directly: the trader waits for a small recovery, a green 5-minute candle that is still below yesterday's close, and then buys the ATM put, expecting the low "
             "to be crossed. Stop and target are both 34 points of premium. Closed by 10:30.",
       filled="The loss limit and the 'normal target' are not named here: the trader's usual Rs 2.4 lakh for both, 34 points of a NIFTY option with their quantities on three indices. The size of the gap, the green candle, the "
              "last entry (10:00) and the ATM strike are ours. Big gaps down come a few times a month at most.")
def _(D, Q):
    if not D.gap <= -Q["gap"]: return []
    H = P.hist(D, 5)
    for i in H.today("09:19", "10:00"):
        if P.green(H, i) and H.c[i] < D.PC: m = int(H.m[i]); return [{"s": -1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": LAKH24, "ptgt_pts": LAKH24, "tag": "small recovery after a gap down"}]
    return []


@strat("V415", "First pullback of a falling day to a Fibonacci and round level (Learn With Mishan)", "buy",
       P=dict(maxn=1, sl=10.0, tp=25.0, near=12.0, move=.4),
       notes="NIFTY has fallen at least 0.4% from the day's high to its low. The 0.3 and 0.5 pullback levels of that fall are marked; the first of them that lies within 12 points of a round 50 counts. From 11:30 the first "
             "return to it (the middle of the two) buys the ATM put. Stop 10 points of premium, target 25, one trade a day. The mirror on a rising day buys the call.",
       filled="The swing is the day's high to the lowest price since. Targets of 30 and 25 points are both spoken: 25 is used, as in the trader's other videos. The hidden premium indicator is left out, one lot instead "
              "of three. The call side is the mirror. The ATM strike and the last entry (14:45) are ours.")
def _(D, Q):
    out = []
    for s in (-1, 1):
        base = (lambda q: float(np.nanmax(D.H[:q + 1]))) if s < 0 else (lambda q: float(np.nanmin(D.L[:q + 1])))
        out += [{"s": s, "m": m, "ref": float(D.Cf[m]), "pstop_pts": Q["sl"], "ptgt_pts": Q["tp"], "tag": f"pullback to {lv:.0f}"} for m, lv in _taps(D, s, "11:30", "14:45", _fib_round(D, s, base, (.3, .5), Q["near"], Q["move"]))]
    return sorted(out, key=lambda z: z["m"])


@strat("V419-1", "Bull trap over two levels after a gap up, put (Learn With Mishan)", "buy",
       P=dict(maxn=1, t0="09:24", t1="12:00", tp=100.0),
       notes="NIFTY opens higher and reaches yesterday's high. A strong green 5-minute candle closes above two levels at once, and the next candle closes back below both: the ATM put is bought immediately. Stop above the "
             "high of the two candles, target 100 NIFTY points. Once the trade has made as much as it risks, the stop goes to the entry. Mornings only, puts only, and rare: "
             "many weeks have no such trap.",
       filled="The two levels came from a paid indicator: here any two of yesterday's prices, 15-minute swing points and round 50 levels that lie at least 5 points apart. The chart (5 minutes), the end of the "
              "morning (noon) and the ATM strike are ours, also when the stop moves ('once in profit'). The NIFTY stop is used instead of the 10 points of premium it came to that day.")
def _(D, Q):
    if not D.gap > 0: return []
    H = P.hist(D, 5); out = []
    for i in H.today("09:24", "12:00"):
        j = i - 1
        if j < H.off or not P.green(H, j) or P.body(H, j) < .5 * P.rng(H, j) or not float(np.nanmax(H.h[H.off:i + 1])) >= D.PH: continue
        r = math.floor(H.c[j] / 50) * 50.0; L = sorted(set(P.sr(D, max(int(H.m[j]) - 5, 0), rounds=False, own=False) + [r, r - 50])); a = float(H.o[j])
        lv = [x for x in L if a - 3 <= x < H.c[j] and H.c[i] < x]
        if len(lv) >= 2 and max(lv) - min(lv) >= 5:
            m = int(H.m[i]); hi = float(max(H.h[i], H.h[j])); out.append(I(D, -1, m, max(hi + 1, D.Cf[m] + 5), pts=Q["tp"], ibe=1.0, tag=f"trap above {max(lv):.0f}"))
    return out


def _zone_pair(D):
    """the demand zone under the open and the supply zone above it, at least 100 points apart: ((low, high), (low, high)); None where there is none"""
    o = D.open; got = {}
    for tf, nd in ((15, 10), (60, 20)):
        H = P.hist(D, tf, nd); i = H.off - 1
        if i < 20: continue
        dem = [(a, b) for a, b, q in P.zones(H, i, 1, look=400)] + [(a, b) for a, b, q in P.zones(H, i, -1, look=400, fresh=False) if b < o]      # an old supply now under the open
        sup = [(a, b) for a, b, q in P.zones(H, i, -1, look=400)]
        sw = lambda s: [(p, p + 8) if s < 0 else (p - 8, p) for _, p in P.last_swings(H, i, s, 20, 3)]
        for s, z in ((1, dem), (-1, sup)):
            ok = lambda L: [x for x in L if (o - x[1] >= 10 if s > 0 else x[0] - o >= 10) and x[1] - x[0] <= 80]
            z = ok(z) or ok(sw(-s))                                            # else the last strong swing
            if s not in got and z: got[s] = sorted(z, key=lambda x: o - x[1] if s > 0 else x[0] - o)
    d, u = got.get(1, []), got.get(-1, []); d, u = list(d), list(u)
    while d and u and u[0][0] - d[0][1] < 100:                                 # too near each other: the next one on the nearer side
        x = d if (len(d) > 1 and (len(u) < 2 or o - d[0][1] <= u[0][0] - o)) else u
        if len(x) < 2: break
        x.pop(0)
    return d[0] if d else None, u[0] if u else None


@strat("V424-2", "Demand zone under the open, supply zone above it (Vikas, Mahatmaji Technical)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="Before the open two zones are marked on the 15-minute chart: the nearest demand zone below today's open and the nearest supply zone above it, at least 100 points apart where possible; without a "
             "zone the hourly chart or the last strong swing is used. A 5-minute candle that enters the demand zone and closes green back out of it buys the ATM call; the mirror at the supply zone buys the put. Stop beyond the zone (10 to 40 points), target 1:2.",
       filled="The trader says to choose between reversal and breakout: reversal is played. Entry candle, stop and target are not stated. A zone is one to four small candles left by a strong one. The 100 to 140 points "
              "between the zones are kept as 'at least 100', as far as a next zone exists. An old supply zone below the open counts as demand, as taught. The ATM strike is ours.")
def _(D, Q):
    if not np.isfinite(D.open): return []
    d, u = _zone_pair(D); H = P.hist(D, 5); out = []
    for s, z in ((1, d), (-1, u)):
        if z is None: continue
        idx = H.today("09:20", "14:45")
        while idx:
            i = P.bounce_at(H, z[0], z[1], s, idx)
            if i is None: break
            m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, z[0] if s > 0 else z[1]), rr=Q["rr_t"], tag="demand zone" if s > 0 else "supply zone")); idx = [q for q in idx if q > i + 5]
    return sorted(out, key=lambda x: x["m"])


@strat("V428", "Put after a small false break in an uptrend (Intraday Hunter)", "buy",
       P=dict(maxn=1, t0="09:24", t1="11:00", poke=.2, goal1=LAKH24), manage=_smaller,
       notes="NIFTY has risen over the last three days and does not open with a gap up (over 0.25%). The trader does not sell the open. The price must first break slightly above a level (up to 0.2%), come "
             "back and close a red 5-minute candle under it: then the ATM put is bought against the buyers. Stop 34 points of premium. Target 34 points, 43 when NIFTY and Bank Nifty fall together. "
             "It needs a rising market, so it is not frequent.",
       filled="64,000 on Bank Nifty became the levels above NIFTY's open: yesterday's high and close, 15-minute swing points and round hundreds. Rs 2.4 to 2.5 lakh of loss and Rs 2.4 to 3 lakh of profit over three indices "
              "are about 34 and 43 points of a NIFTY option with the trader's quantities. The size of the break, the hour (to 11:00) and the ATM strike are ours.")
def _(D, Q):
    if _run(D) <= 0 or not D.gap <= FLAT: return []
    H = P.hist(D, 5); L = [x for x in P.sr(D, 0, own=False) if x > D.open + 2]
    for i in H.today("09:24", "11:00"):
        hi = float(np.nanmax(H.h[H.off:i + 1]))
        if P.red(H, i) and any(x < hi <= x * (1 + Q["poke"] / 100) and H.c[i] < x for x in L):
            m = int(H.m[i]); return [{"s": -1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": LAKH24, "ptgt_pts": LAKH3, "tag": "false break, buyers trapped"}]
    return []


@strat("V429", "Call on the opening dip in a long uptrend (Intraday Hunter)", "buy",
       P=dict(maxn=1),
       notes="NIFTY has closed higher than five days ago with at least three rising days, and does not open with a gap down (over 0.15%). As soon as it trades 0.03% under its opening price in the first 30 minutes, the ATM call is bought. Target and stop "
             "are equal, 43 points of premium; small rejections are sat through. Else out at 3:15 pm. It only trades in a rising market.",
       filled="Rs 3 lakh of risk and the same of profit over the trader's three indices are about 43 points of a NIFTY option with their quantities. How long 'days of rising' is, the size of the dip, the half hour and the ATM "
              "strike are ours. NIFTY alone is traded; Bank Nifty's options are not recorded.")
def _(D, Q):
    if _run(D, 5) <= 0 or not D.gap >= -.15: return []
    for m in range(1, 31):
        if D.L[m] <= D.open * .9997 and np.isfinite(D.C[m]): return [{"s": 1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": LAKH3, "ptgt_pts": LAKH3, "tag": "opening dip in an uptrend"}]
    return []


@strat("V432", "Put at the open under a resistance after a quiet day (Intraday Hunter)", "buy",
       P=dict(maxn=1),
       notes="Yesterday was a quiet day: NIFTY closed within 0.4% of the close before. Today opens flat to higher (from -0.15% to +0.5%) with a resistance above. The ATM put is bought right after the first "
             "minute, expecting a rejection there. It is closed when a 5-minute candle closes above that resistance or when 34 points of premium are lost. Target 68 points, else out at 3:15 pm.",
       filled="No target is stated: twice the risk. The loss limit is not named here: the trader's usual Rs 2.4 lakh, 34 points of a NIFTY option with their quantities on three indices. The resistance is the nearest of "
              "yesterday's prices, 15-minute swing points and round hundreds at least 10 points above. What a quiet day is and the ATM strike are ours.")
def _(D, Q):
    c = D.daily_series(2)[:, 3]
    if len(c) < 2 or abs(c[1] / c[0] - 1) > .004 or not -.15 <= D.gap <= .5 or not np.isfinite(D.Cf[0]): return []
    r = P.around(P.sr(D, 0, own=False), float(D.Cf[0]), 10)[0]
    if not r == r: return []
    with np.errstate(invalid="ignore"): ex = sig_from(D, 5, D.bars(5).c > r)
    return [{"s": -1, "m": 0, "ref": float(D.Cf[0]), "pstop_pts": LAKH24, "ptgt_pts": 2 * LAKH24, "sig": ex, "tag": f"under the resistance {r:.0f}"}]


@strat("V439", "Call when an early down candle reaches support, 4 lots (Daily Help Trading 2.0)", "buy",
       P=dict(maxn=1, t0="09:19", t1="10:15", sl=31.0, tp=58.0, near=8.0, slow=(15, 10.0, -25.0), steps=[]), manage=_steps,
       notes="In the first hour a red 5-minute candle comes down into a support (within 8 points) and closes no lower than just at it: the ATM call is bought at once, without waiting for a turn. Stop 31 points of "
             "premium, target 58. If the option has not been up 10 points after 15 minutes, there is no momentum and the stop is cut to 25 points.",
       filled="Rs 8,000, 6,500 and 15,000 are divided by the trader's 4 lots of 65. Support is the nearest of yesterday's high, low and close, 15-minute swing points and round hundreds. When 'momentum is missing' is ours, "
              "so are the last entry (10:15) and the ATM strike. The advice to keep the risk small in December is general and not a rule.")
def _(D, Q):
    H = P.hist(D, 5)
    for i in H.today("09:19", "10:15"):
        m = int(H.m[i])
        if P.red(H, i):
            lv = [x for x in P.sr(D, m, own=False) if H.l[i] <= x + Q["near"] and -Q["near"] <= H.c[i] - x <= 25 and H.o[i] > x]
            if lv: return [{"s": 1, "m": m, "ref": float(D.Cf[m]), "pstop_pts": Q["sl"], "ptgt_pts": Q["tp"], "tag": f"support {max(lv):.0f}"}]
    return []
