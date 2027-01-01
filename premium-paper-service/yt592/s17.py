"""Batch E: 58 rows about open interest and PCR, levels on the option's own price, and expiry day, completed (V19 .. V587-3)."""
import numpy as np
from yt592 import eng as E, pats as P
from yt592.kit import strat, T, I, legs_intent, opt_intent, sig_from, vwap_arr, by_delta, first_oi, NAN

SX = 3.25                                                                     # Sensex is about 3.25 times NIFTY: its option points are divided by this
TOP = ("HDFCBANK", "ICICIBANK", "RELIANCE", "INFY", "BHARTIARTL", "LT", "ITC", "TCS", "AXISBANK", "SBIN")


# ------------------------------------------------------------------------------------------------------ helpers
def _line(D, H):
    """NIFTY's average price of the day (stands in for VWAP) at each candle of H"""
    out = np.full(len(H.c), np.nan); out[H.off:] = vwap_arr(D)[H.m[H.off:]]; return out


def _back(D, tf, s, level):
    """exit signal: a tf-minute candle closes on the wrong side of the level (a number, or one value a minute)"""
    B = D.bars(tf); lv = level[B.e] if isinstance(level, np.ndarray) else level
    with np.errstate(invalid="ignore"): return sig_from(D, tf, s * (B.c - lv) < 0)


def _oi(D, s, K, e=0):
    """open interest of a contract minute by minute, the last print carried forward [375]; NaN if it is not recorded"""
    k = ("s17oi", s, K, e)
    if k not in D._oc: o = D.opt(s, K, e); D._oc[k] = E.ffill(o["oi"]) if o is not None else np.full(375, np.nan)
    return D._oc[k]


def _flow(D, m, back=None, w=3, e=0):
    """P.oi_flow, faster: change in open calls and puts over ATM +- w strikes in the last `back` minutes (None: since the open)"""
    a, r = D.atm(m), [0.0, 0.0]
    for K in range(a - 50 * w, a + 50 * w + 1, 50):
        for j, s in enumerate((1, -1)):
            x = _oi(D, s, K, e); d = x[m] - (first_oi({"oi": x}, m) if back is None else x[max(m - back, 0)])
            if d == d: r[j] += d
    return tuple(r)


def _open_oi(D, m, w=3, e=0, a=None):
    """open calls and puts over ATM +- w strikes at minute m (a: around this strike instead)"""
    a = D.atm(m) if a is None else a; return tuple(float(np.nansum([_oi(D, s, K, e)[m] for K in range(a - 50 * w, a + 50 * w + 1, 50)])) for s in (1, -1))


def _since(D, m, w=3, e=0):
    """change in open calls and puts over ATM +- w strikes since yesterday's close, as an option chain shows it; since the open when yesterday was not recorded"""
    a, r, n = D.atm(m), [0.0, 0.0], 0
    for j, s in enumerate((1, -1)):
        y = _yday(D, s, e)
        for K in range(a - 50 * w, a + 50 * w + 1, 50):
            d = float(_oi(D, s, K, e)[m]) - y[K][1] if K in y else NAN
            if d == d: r[j] += d; n += 1
    return tuple(r) if n > 2 * w else _flow(D, m, None, w, e)


def _ratio(r):
    """puts added per call added; 99 when only puts were added, 0 when only calls were"""
    c, p = r; return NAN if c != c or (c <= 0 and p <= 0) else 99.0 if c <= 0 else max(p / c, 0.0)


def _bars(D, m, e=0, w=10):
    """the strike above NIFTY's price with the most open calls and the one below it with the most open puts (None: unknown)"""
    c, a, out = float(D.Cf[m]), D.atm(m), []
    for s in (1, -1):
        v = [(float(_oi(D, s, K, e)[m]), K) for K in range(a - 50 * w, a + 50 * w + 1, 50) if s * (K - c) > 0]; v = [x for x in v if x[0] == x[0]]; out.append(max(v)[1] if v else None)
    return out


def _yday(D, s, e=0):
    """{strike: (last price, last open interest) of yesterday} of the calls (s 1) or puts (s -1) that expire this week"""
    k = ("s17y", s, e)
    if k not in D._oc:
        out = {}; Y = D.prev(1); x = D.exp_slot_date[e]                            # yesterday's own strikes: today's list still grows during the day
        for K in sorted({int(k[1]) for k in Y.tape.q if k[0] == x}) if Y is not None else ():
            q = D.opt_prev(s, K, e)
            if q is not None: out[K] = (E.last_val(q["c"], 374), E.last_val(q["oi"], 374))
        D._oc[k] = out
    return D._oc[k]


def _sec(D, m):
    """D.sectors, faster and only the four that are asked for: {sector: average % change of its NIFTY 50 stocks}"""
    k = ("s17sec", (m + 1) // 5)
    if k not in D._oc:
        mv = D.moves(m); D._oc[k] = {}
        for x in ("bank", "oil", "it", "fmcg"):
            v = [mv[n] for n in E.SECTORS[x] if n in mv]
            if v: D._oc[k][x] = sum(v) / len(v)
    return D._oc[k]


def _votes(D, m, w=4):
    """how the data that Nitin Murarka's checklists read lean at minute m (+1 up, -1 down, 0 neither): rising against falling NIFTY stocks, the ten heaviest, the
    sectors, and puts against calls added"""
    up, dn = D.breadth(m); mv = D.moves(m); t = [np.sign(mv.get(n, 0.0)) for n in TOP]; sec = _sec(D, m); c, p = _since(D, m, w)
    top = 1 if t.count(1) >= 6 else -1 if t.count(-1) >= 6 else 0
    return {"breadth": int(np.sign(up - dn)), "top": top, "pcr": int(np.sign(p - c)) if c == c else 0, **{k: int(np.sign(sec.get(k, 0.0))) for k in ("bank", "oil", "it")}}


# ------------------------------------------------------------------------------------------------------ V19 .. V94-2
@strat("V19", "3 pm at-the-money option on expiry day (CA Sumeet Mongia)", "buy",
       P=dict(strike="sig", days="exp_only", maxn=1, tx="15:29", hold=15, near=5.0, lo=5.0, hi=10.0, pair=14.0, mult=5.0),
       notes="Expiry day, 3:00 to 3:15 pm. In the first minute in which NIFTY stands within 5 points of a strike and that strike's option costs Rs 5 to 10, one option is "
             "bought: the call when more puts than calls were written during the day and NIFTY is nearer to its support than to its resistance, the put when both say the "
             "opposite. When the two signs disagree, the call and the put are bought together if the pair costs at most Rs 14. There is no stop, the premium is the risk; an "
             "option is sold at 5 times its price, or 15 minutes after the purchase.",
       filled="The video leaves the choice between call and put to 'support, resistance and the option chain': here that is the day's change in open interest at the 7 strikes "
              "around NIFTY and the distance to the nearest support and resistance. 'Exactly at a strike' is read as within 5 points. The hope of Rs 25 to 50 from a Rs 5 option "
              "became a target of 5 times the price, and the wait of 10 to 15 minutes became the time exit.")
def _(D, Q):
    for m in range(T("15:00") - 1, T("15:15")):
        K, x = D.atm(m), float(D.Cf[m])
        if abs(x - K) > Q["near"]: continue
        c, p = P.prem(D, 1, K, m), P.prem(D, -1, K, m); dc, dp = _flow(D, m, None, 3); up, dn = P.around(P.sr(D, m), x, Q["near"])
        a, b = np.sign(dp - dc), np.sign((up - x) - (x - dn)); s = int(a) if a == b else 0                # b: nearer to the support +1, to the resistance -1
        if s and Q["lo"] <= (c if s > 0 else p) <= Q["hi"]: return [opt_intent(s, m, K, 0, ptgt_x=Q["mult"] - 1, tag="open interest and level agree")]
        if not s and c + p <= Q["pair"] and min(c, p) >= 3: return [legs_intent(m, [(1, K, 1), (-1, K, 1)], ltgt_pts=[(Q["mult"] - 1) * c, (Q["mult"] - 1) * p], tag="side not clear: both bought")]
    return []


@strat("V29-1", "Expiry-day gap through open-interest levels (Saransh, Vibhor Varshney)", "buy",
       P=dict(strike="otm1", days="exp_only", maxn=2, t0="09:25", t1="15:00", vol=1.5, rr1=1.5, far=200.0),
       notes="Expiry day only. From the evening before: the two strikes at or under NIFTY's close with the most open puts are the supports, the two at or above it with the most "
             "open calls the resistances. If NIFTY opens under the first support and the first 5-minute candle closes under it too, the trader waits for a big red 5-minute "
             "candle there with 1.5 times the usual option volume and buys the put one strike out. The stop is that candle's high; half leaves at the next big put strike (at "
             "least 1.5 times the risk away), the rest at the one after it. One trade before noon, one after, nothing after 3 pm. A gap up through the call strikes "
             "buys the call in the same way.",
       filled="The 'operator candle' comes from a hidden paid indicator: a big candle (body 60% of its range) with 1.5 times the average option volume of the six candles before it "
              "stands in. The strike is taken from the same trader's other video (one strike out, this week's). The gap up is only named, not shown: it is played as the mirror. "
              "If no further big strike is in reach, 200 points, the trader's figure for NIFTY, is the target. A gap through these strikes happens on about one expiry day in five.")
def _(D, Q):
    H = P.hist(D, 5); v = P.vol_bars(D, 5); out = []
    for s in (1, -1):
        y = sorted(((oi, K) for K, (_, oi) in _yday(D, s).items() if oi == oi and s * (K - D.PC) >= 0), reverse=True)
        if len(y) < 2: continue
        L = sorted((K for _, K in y[:2]), key=lambda K: s * K)                                             # nearest first
        if not (s * (D.open - L[0]) > 0 and s * (H.c[H.off] - L[0]) > 0): continue
        big = sorted((K for _, K in y[:6]), key=lambda K: s * K)
        for a, b in (("09:25", "11:59"), ("12:00", "15:00")):
            for i in H.today(a, b):
                j = i - H.off
                if s * (H.c[i] - L[0]) <= 0 or P.strong(H, i, .6, .8) != s or not v[j] >= Q["vol"] * np.mean(v[max(j - 6, 0):j]): continue
                m = int(H.m[i]); c = float(D.Cf[m]); st = P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]); r = abs(c - st)
                g = [K for K in big if s * (K - c) >= Q["rr1"] * r] + [c + s * Q["far"]]; g = sorted(g, key=lambda K: s * K)
                out.append(I(D, s, m, st, tgt=g[0], itgt2=float(g[1] if len(g) > 1 else g[0] + s * r), tag=f"below {L[0]}" if s < 0 else f"above {L[0]}")); break
    return sorted(out, key=lambda x: x["m"])


@strat("V47", "Watch both option charts, buy the one that breaks (Wise Stock Research)", "buy",
       P=dict(strike="sig", maxn=3, t0="12:30", t1="14:45", calm=.02, sl=11.0),
       notes="From 12:30, once the morning has settled (India VIX within 2% of its value half an hour before), the charts of the call and the put nearest to NIFTY at 12:30 are "
             "watched together on 3-minute candles. The first one that closes above its own last high point is bought. Stop 11 points of premium; once the option is 11 points up "
             "the stop goes to cost and then follows 11 points under the best price. No fixed target: the trail or 3:15 pm ends the trade. At most three trades a day.",
       filled="The zones were drawn by hand: here the level is the last turning point above the price on the option's own chart, with three candles on each side. The chart (3 "
              "minutes), the strike (nearest to NIFTY at 12:30) and the 2% for 'VIX has settled' are ours. The stop is the middle of the taught 10 to 12 points, and the loose trail is "
              "read as the same 11 points.")
def _(D, Q):
    m0 = T("12:30") - 1; K = D.atm(m0); out = []
    for s in (1, -1):
        H = P.opt_chart(D, s, K, 0, 3)
        if H is None: continue
        for i in H.today("12:30", "14:45"):
            m = int(H.m[i])
            if P.bos(H, i, 1, 3) is not None and P.color(H, i) > 0 and abs(D.vix[m] / D.vix[m - 30] - 1) <= Q["calm"]:
                out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], trail_pts=(Q["sl"], Q["sl"]), tag="call breaks out" if s > 0 else "put breaks out"))
    return sorted(out, key=lambda x: x["m"])


@strat("V52", "Last-5-minute change in open interest (Neeraj Joshi)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", net=.03),
       notes="Every 5 minutes the change in open interest of the last 5 minutes is read at the strike nearest to NIFTY and two strikes on each side. Open puts rising while open calls "
             "fall, together by at least 3% of all contracts open there, buys the at-the-money call; the reverse buys the put. The strike below the price with the most open puts "
             "is the support, the one above with the most open calls the resistance: the stop is just beyond the first (10 to 40 NIFTY points away), the target is the second.",
       filled="The video names no size of change, strikes, stop or target: the five strikes, the 3% and at most two trades a day are ours, and so is asking for both signs "
              "together, as in the trader's example. If the resistance (for puts the support) is nearer than the risk, the target is twice the risk.")
def _(D, Q):
    out = []; H = P.hist(D, 5)
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); dc, dp = _flow(D, m, 5, 2); s = 1 if dp > 0 > dc else -1 if dc > 0 > dp else 0
        if not s or abs(dp - dc) < Q["net"] * sum(_open_oi(D, m, 2)): continue
        w = _bars(D, m); lv, goal = (w[1], w[0]) if s > 0 else (w[0], w[1])
        if lv is None or goal is None: continue
        c = float(D.Cf[m]); st = P.stop_by(D, s, m, lv); r = abs(c - st); out.append(I(D, s, m, st, tgt=float(goal) if s * (goal - c) >= r else c + 2 * s * r, tag="puts up, calls down" if s > 0 else "calls up, puts down"))
    return out


def _all_agree(D, m):
    """breadth, the ten heaviest stocks, banks, oil and gas, and puts against calls added: +1 / -1 when all agree (IT must be down too for -1), else 0"""
    v = _votes(D, m); x = {v[k] for k in ("breadth", "top", "bank", "oil", "pcr")}; return 1 if x == {1} else -1 if x == {-1} and v["it"] < 0 else 0


@strat("V57-1", "Data checklist, then VWAP or a 60% pullback (Nitin Murarka, DeepakWadhwa.Official)", "buy",
       P=dict(strike="sig", maxn=2, t0="10:30", t1="15:00", delta=.35, sl=20.0, tp=25.0, tol=.0005),
       notes="The side comes from the data: more NIFTY stocks up than down, at least 6 of the ten heaviest up, banks and oil and gas up, and more puts than calls added since "
             "yesterday mean calls only; everything down (IT too) means puts only. The entry is a 10-minute candle that comes back to NIFTY's day average, or gives back 60 to 61% of the "
             "9:15 to 11:00 move, and closes in the trade's direction; never a breakout. From 10:30, on days with India VIX above 20 only from 12:00 to 3:00 pm. The option with a delta "
             "near 0.35 is bought: stop 20 points, target 25, out earlier when a 5-minute candle closes back through the line that was bought. At most two trades a day.",
       filled="The video gives no figures for the data in this version, so a plain majority decides and all five signs must agree. The whole market's advances and declines are replaced by "
              "the 50 NIFTY stocks, and VWAP by NIFTY's average price of the day on its own chart. The loss of 5 to 6 points that the trader takes when VWAP does not hold is the early exit. "
              "This week's expiry is ours. The one moving average the trader mentions has no name or period and is left out.")
def _(D, Q):
    H = P.hist(D, 10); L = _line(D, H); vw = vwap_arr(D); out = []; h, l = D.H[:105], D.L[:105]
    if not np.isfinite(h).any(): return out
    ih, il = int(np.nanargmax(h)), int(np.nanargmin(l)); hi, lo = float(h[ih]), float(l[il]); s0 = 1 if il < ih else -1; lv = P.fib(lo, hi, .605) if s0 > 0 else P.fib(hi, lo, .605)
    for i in H.today("10:30", "15:00"):
        m = int(H.m[i])
        if D.vix[m] > 20 and m < T("12:00"): continue
        for s in (1, -1):
            at = "day average" if P.pullback(H, i, L, s, Q["tol"]) else "60% pullback" if m >= 105 and s == s0 and P.rejection(H, i, lv, s, .02 * (hi - lo)) else None
            if at is None or _all_agree(D, m) != s: continue
            K = by_delta(D, s, m, Q["delta"])
            if K is not None: out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], sig=_back(D, 5, s, vw if at == "day average" else lv), tag=at))
    return out


def _by_hand(D, Q, pos, m): return "loss cut by hand" if pos.price(0, m) <= pos.legs[0]["in"] - Q["hand"] else None


@strat("V57-2", "Option on a green candle at VWAP (DeepakWadhwa.Official; Sensex rule on NIFTY)", "buy",
       P=dict(maxn=1, t0="10:30", t1="14:45", hand=10.0, sl=23.0, tp=17.0, tol=.0005), manage=_by_hand,
       notes="The same data must agree as in the trader's NIFTY method: NIFTY stocks, the ten heaviest, banks, oil and gas, and puts against calls added. When they are all "
             "positive and a green 10-minute candle forms at NIFTY's day average, the at-the-money call is bought at once; when all are negative, a red candle there buys the put. The trade is "
             "closed by hand once a minute ends 10 points in loss; a stop at 23 points lies behind that for safety. Target 17 points. One trade a day, as the trader now does.",
       filled="Taught on Sensex, which is not recorded: it runs on NIFTY and the option points are divided by 3.25, the size of Sensex against NIFTY (30 to 35 points of loss are 10, the "
              "safety stop of 70 to 80 is 23, the target of 50 to 60 is 17). The candle size (10 minutes) and the start (10:30) come from the trader's NIFTY method. The put side is not described: it is the mirror. This "
              "week's expiry is ours.")
def _(D, Q):
    H = P.hist(D, 10); L = _line(D, H)
    return [I(D, s, int(H.m[i]), pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag="green candle at the day average" if s > 0 else "red candle at the day average")
            for i in H.today("10:30", "14:45") for s in (1, -1) if P.pullback(H, i, L, s, Q["tol"]) and _all_agree(D, int(H.m[i])) == s]


@strat("V57-3", "20% shift between the biggest open-interest strikes (DeepakWadhwa.Official)", "buy",
       P=dict(days="exp_only", maxn=2, t0="10:15", t1="14:45", move=.20, ago=60),
       notes="Expiry day. The strike with the most open calls (resistance) and the one with the most open puts (support) are watched like a balance and compared with an hour before. When "
             "the open calls at the first have fallen by 20% or more while the open puts at the second have grown by 20% or more, the at-the-money call is bought; the reverse buys "
             "the put. The stop is just beyond the level that got stronger, 10 to 40 NIFTY points away; the target is twice the risk.",
       filled="The video gives the 20% shift and 'expiry day works best', but no entry, stop, target or time. The trader compares after about an hour: so each side is measured against 60 minutes "
              "earlier, every 5 minutes. The trade is taken at once, as the trader says; strike, stop, target and two trades a day are ours.")
def _(D, Q):
    out = []
    for i in (H := P.hist(D, 5)).today("10:15", "14:45"):
        m = int(H.m[i]); a = m - Q["ago"]; kc, kp = P.walls(D, a)
        if kc is None or kp is None: continue
        c, p = P.oi_at(D, 1, kc, m) / P.oi_at(D, 1, kc, a) - 1, P.oi_at(D, -1, kp, m) / P.oi_at(D, -1, kp, a) - 1; q = Q["move"]
        s = 1 if c <= -q and p >= q else -1 if p <= -q and c >= q else 0
        if s: out.append(I(D, s, m, P.stop_by(D, s, m, kp if s > 0 else kc), rr=2, tag=f"calls {100 * c:+.0f}%, puts {100 * p:+.0f}%"))
    return out


def _levels(H, i, near=.04, k=2):
    """the levels a trader marks on an option's own chart, known at candle i: yesterday's high, low and close and the turning points (k candles on each side) of the days
    shown; those closer together than `near` count as one. Sorted."""
    L = [p for a, p, s, known in P.swings(H, k) if known <= i]; w = H.day == 1
    if w.any(): L += [float(np.nanmax(H.h[w])), float(np.nanmin(H.l[w])), float(H.c[w][-1])]
    out = []
    for x in sorted(L):
        if out and x <= out[-1][-1] * (1 + near): out[-1].append(x)
        else: out.append([x])
    return [float(np.mean(g)) for g in out]


def _story(H, lv, idx, hold=True, pull=True):
    """how a premium behaves at one level of its own chart, as Marketcrashguide2020 reads it -> [(candle, 'hold' | 'reclaim', low of the dip)]
    hold: it opened above the level, a red candle pulls back and stays above it, then a candle closes above that red candle's high;
    reclaim: it was below the level and closed back above it, then (pull) the same pullback and continuation, or without pull the first close above the high of the candle that
    came back."""
    out = []; way = None; low = under = None; ref = None
    for i in idx:
        o, h, l, c = H.o[i], H.h[i], H.l[i], H.c[i]
        if c < lv: way = ref = None; under = l if under is None else min(under, l); continue
        if way is None:                                                       # first close above the level
            came = under is not None or l < lv
            if came or hold: way = "reclaim" if came else "hold"; low = min(l, under) if under is not None else l; ref = None if way == "hold" or pull else h; under = None
            if way == "hold" and c < o: ref, low = h, l
            continue
        if ref is not None and c > ref and c > o: out.append((i, way, low)); ref = None; low = l; continue
        if c < o: low = l if way == "hold" and ref is None else min(low, l); ref = h           # a red candle: its high is what has to be passed
        else: low = min(low, l)
    return out


def _cheap(D, s, rupees):
    """the strike whose option cost nearest `rupees` at yesterday's close, of those quoted at today's open (this morning's first price if yesterday was not recorded)"""
    y = [(abs(p - rupees), K) for K, (p, _) in _yday(D, s).items() if p == p and D.quoted(s, K, 2)]; return min(y)[1] if y else D.by_premium(s, 1, rupees)


@strat("V64", "Cheap option, pullback above its own level (Marketcrashguide2020)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:20", t1="14:45", pstop=.10, ptgt=1.0, prem=46.0),
       notes="The evening before, the call and the put that cost about Rs 46 are picked and the levels on their own charts are marked. In the morning the level just under the "
             "opening price counts: if the option opens above it, the trader waits for a red 5-minute candle that stays above it and buys when a candle closes above that "
             "candle's high. If the option opens under the nearest level or breaks it, the trader waits until it closes back above it, pulls back and goes on. The stop is 10% of the premium, "
             "the target is double the price. At most two trades, one at a time; nothing is held overnight.",
       filled="The levels were marked by eye: here they are yesterday's high, low and close of the option and its turning points on 5-minute candles. The chart, the entry candle and the trading time are not "
              "stated and are ours. 'At least 2x' became the target. The trader's warning about a big gap up that opens right at a hurdle is covered by the wait for the pullback.")
def _(D, Q):
    out = []
    for s in (1, -1):
        K = _cheap(D, s, Q["prem"]); H = P.opt_chart(D, s, K, 0, 5) if K else None
        if H is None or H.off < 1: continue
        idx = H.today("09:15", "14:45")
        if not idx: continue
        L = _levels(H, idx[0]); up, dn = P.around(L, H.o[idx[0]])
        for lv in (dn, up):
            if lv == lv: out += [opt_intent(s, int(H.m[i]), K, 0, tag=f"{'holds above' if w == 'hold' else 'back above'} Rs {lv:.0f}") for i, w, _ in _story(H, lv, idx) if H.m[i] >= 5]
    return sorted(out, key=lambda x: x["m"])


@strat("V68", "PCR of the day's change in open interest, entry near VWAP (Pushkar Raj Thakur)", "buy",
       P=dict(maxn=2, t0="11:00", t1="14:45", hi=1.5, lo=.2, tol=.0005),
       notes="From 11:00, never before: the puts added today over all recorded strikes are divided by the calls added. Above 1.5 the day counts as bullish, below 0.2 as a heavy fall; "
             "in between nothing is done. The entry waits for the price: a 5-minute candle that comes back to NIFTY's day average and closes above it in green buys the "
             "at-the-money call on a bullish day, the mirror buys the put on a falling one. The stop is just beyond that candle, 10 to 40 NIFTY points away; the target is twice the risk.",
       filled="The VWAP of the NIFTY future is not recorded: NIFTY's own average price of the day stands in. The captions are garbled for a PCR between 0.2 and 1, so no trade is taken there. The stop "
              "('small near VWAP'), the target, the at-the-money option, the 5-minute candles and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); L = _line(D, H); out = []
    for i in H.today("11:00", "14:45"):
        for s in (1, -1):
            if not P.pullback(H, i, L, s, Q["tol"]): continue
            m = int(H.m[i]); r = _ratio(_since(D, m, 10))
            if r > Q["hi"] if s > 0 else r < Q["lo"]: out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=2, tag=f"PCR of the change {min(r, 99):.1f}"))
    return out


def _jodi(D, Q, pos, m):
    L, x, out = pos.legs, pos.x, []; px = [pos.price(i, m) for i in range(4)]; live = [z["open"] for z in L]
    for i in range(4):                                                        # one side has doubled: that side is booked
        if live[i] and px[i] >= 2 * L[i]["in"]: out.append(("close", i, "side doubled")); live[i] = False
    for n, (a, b) in enumerate(((0, 1), (2, 3))):
        if not (live[a] and live[b]): continue
        v, cost = px[a] + px[b], L[a]["in"] + L[b]["in"]; x["up"] = max(x.get("up", 0.0), v - cost)
        why = "pair lost Rs 30" if v <= cost - Q["cut"] else "first pair booked" if n == 0 and v >= cost + Q["one"] else "pair booked" if n and v >= cost + Q["two"] else \
            "back under Rs 50" if x["up"] >= 5 and v < 50 else None
        if why: out += [("close", a, why), ("close", b, why)]
    return out


@strat("V70-4", "Equal-priced call and put on expiry day, two pairs (TRADING CAFE INDIA)", "buy",
       P=dict(days="exp_only", maxn=1, t0="13:00", t1="14:45", lo=25.0, hi=45.0, diff=2.0, cut=30.0, one=14.0, two=22.0), manage=_jodi,
       notes="Expiry day, from 1 pm: when the at-the-money call and put cost about Rs 35 each (25 to 45) and differ by at most Rs 2, and the market is moving, two pairs "
             "of them are bought. The first pair is sold when it is Rs 14 up, the second at Rs 22 up; a side that has doubled is booked and the other side is kept. A pair is cut at a loss of Rs 30, or "
             "when it falls back under Rs 50 after having been up. What is left goes at 3:15 pm.",
       filled="The trader judged the volatility by eye: here NIFTY's range of the last 15 minutes must be at least that of an average quarter of an hour that day. The entry was at about 1:15 pm: here "
              "1:00 to 2:45 pm. Two stops were spoken; the Rs 30 of the plan is used (it is also the stated risk of Rs 2,000 a pair), not the Rs 5 to 6 at which the trader gave up that day.")
def _(D, Q):
    H = P.hist(D, 15); out = []
    for m in range(T("13:00") - 1, T("14:45")):
        K = D.atm(m); c, p = P.prem(D, 1, K, m), P.prem(D, -1, K, m)
        if not (Q["lo"] <= min(c, p) and max(c, p) <= Q["hi"] and abs(c - p) <= Q["diff"]): continue
        i = P.at(H, m); past = [P.rng(H, x) for x in range(H.off, i + 1)]; now = float(np.nanmax(D.H[m - 14:m + 1]) - np.nanmin(D.L[m - 14:m + 1])) if np.isfinite(D.H[m - 14:m + 1]).any() else NAN
        if now >= np.mean(past): return [legs_intent(m, [(1, K, 1), (-1, K, 1)] * 2, tag=f"pair at Rs {c + p:.0f}")]
    return out


@strat("V94-1", "Rs 1,000 account: cheap expiry-day call at support (Saroj Luhura)", "buy",
       P=dict(strike="p5", side="call", days="exp_only", maxn=2, t0="12:00", t1="14:45", pstop=.27, ptgt=.97),
       notes="Expiry day, only from 12 noon. After a morning of selling (NIFTY under its opening price) the index comes down to a support: a 5-minute candle touches it "
             "and closes back above it in green. The trader then buys a far call that costs about Rs 5. The stop is 27% under the price paid and the target nearly double (Rs 3.50 and Rs 9.45 for a call "
             "bought at Rs 4.80). At most two trades a day.",
       filled="The support was a matter of feel: here the nearest of yesterday's high, low and close, 15-minute turning points and round hundreds. The entry candle is ours. The "
              "stop and target are the two prices of the trader's own trade as a share of the price paid. The trader bought three lots with the whole balance; the account here buys one. Only the call is taught.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("12:00", "14:45"):
        m = int(H.m[i])
        if H.c[i] >= D.open: continue
        lv = next((x for x in P.sr(D, m) if P.rejection(H, i, x, 1)), None)
        if lv is not None: out.append(I(D, 1, m, tag=f"support {lv:.0f}"))
    return out


@strat("V94-2", "Expiry-day put on the 9 EMA pullback (Saroj Luhura; Sensex rule on NIFTY)", "buy",
       P=dict(strike="p12", side="put", days="exp_only", maxn=2, t0="12:00", t1="14:45", pstop=.56, ptgt=1.16, room=30.0),
       notes="Expiry afternoon in a falling market: on 5-minute candles the 9 EMA is under the 20 EMA and NIFTY is below yesterday's close. When the price climbs back to the 9 EMA and "
             "a red candle closes under it again, a cheap put (about Rs 12) is bought. The stop is 56% of the premium and the target 116%; the put is also sold when NIFTY reaches the next "
             "support below. Only puts, at most two trades.",
       filled="Taught on Sensex: a Rs 40 put there is about Rs 12 on NIFTY. The trader's limits were in rupees on 20 shares (a loss of Rs 500, a profit of Rs 1,000 on a put bought at Rs 43); they are used "
              "here as a share of the price paid. The pullback candle, the start at noon and the support (at least 30 points away) are ours.")
def _(D, Q):
    H = P.hist(D, 5); a, b = H.ind("ema", 9), H.ind("ema", 20); out = []
    for i in H.today("12:00", "14:45"):
        m = int(H.m[i])
        if a[i] < b[i] and H.c[i] < D.PC and P.pullback(H, i, a, -1): out.append(I(D, -1, m, tgt=P.around(P.sr(D, m), H.c[i], Q["room"])[1], tag="9 EMA pullback"))
    return out


# ------------------------------------------------------------------------------------------------------ V108-2 .. V269
def _walls(D, m, e=0, w=10):
    """the strikes with the most open calls and the most open puts at minute m (None: unknown)"""
    a, out = D.atm(m), []
    for s in (1, -1):
        v = [(float(_oi(D, s, K, e)[m]), K) for K in range(a - 50 * w, a + 50 * w + 1, 50)]; v = [x for x in v if x[0] == x[0]]; out.append(max(v)[1] if v else None)
    return tuple(out)


def _touches(H, i, lv, s, tol):
    """how often today, before candle i, the price came to within tol of the level from side s (candles in a row count once)"""
    n, on = 0, False
    for j in range(H.off, i):
        t = bool(H.l[j] <= lv + tol if s > 0 else H.h[j] >= lv - tol); n += t and not on; on = t
    return n - on if on else n


def _goal(L, px, risk):
    """the next own level above an option's price that is at least the risk away, else twice the risk above it"""
    v = [x for x in L if x - px >= risk]; return min(v) if v else px + 2 * risk


def _data108(D, m):
    """the checklist of the trader's first method: puts against calls added (ATM +-4 strikes and the ATM strike), the ten heaviest stocks, breadth, the sectors"""
    k = ("s17d108", m)
    if k in D._oc: return D._oc[k]
    a, b = _flow(D, m, None, 4), _flow(D, m, None, 0); mv = D.moves(m); up, dn = D.breadth(m); sec = _sec(D, m); key = [sec[x] for x in ("bank", "oil", "it", "fmcg") if x in sec]; r = 0
    if mv and key:
        t, f, g = sum(mv.get(n, 0) > 0 for n in TOP), sum(mv.get(n, 0) < 0 for n in TOP), np.mean(key)
        r = 1 if a[1] > a[0] and b[1] > b[0] and t >= 6 and up > dn and g > 0 else -1 if a[1] < a[0] and b[1] < b[0] and f >= 6 and up < dn and g < 0 else 0
    D._oc[k] = r; return r


@strat("V108-2", "61 to 66% pullback of the morning move, on the same data (Nitin Murarka)", "buy",
       P=dict(strike="sig", maxn=2, t0="11:04", t1="14:45", hold=150, deep=.66, band=.05),
       notes="The same data must agree as in the trader's first method: more puts than calls added since the open, at least 6 of the ten heaviest stocks up, more NIFTY stocks rising "
             "than falling, the main sectors up on average. After 11:00 the move of NIFTY between 9:15 and 11:00 is measured. When the price has given back 61 to 66% of a rise and a "
             "5-minute candle closes green there, the at-the-money call is bought; the mirror after a fall buys the put. Stop 2 rupees under the option's low of the day, target twice that "
             "risk, out after 2.5 hours or when the data turn against the trade. Breakouts are never bought.",
       filled="No stop or target is given for this entry: those of the trader's first method are used. Of the three videos one measures NIFTY's move from the open to 11:00, two the option's own "
              "move; NIFTY's is used. 'At support' is left to this pullback level. The green candle, the 5-minute chart and two trades a day are ours.")
def _(D, Q):
    h, l = D.H[:105], D.L[:105]; out = []
    if not np.isfinite(h).any(): return out
    ih, il = int(np.nanargmax(h)), int(np.nanargmin(l)); hi, lo = float(h[ih]), float(l[il]); s = 1 if il < ih else -1; lv = P.fib(lo, hi, Q["deep"]) if s > 0 else P.fib(hi, lo, Q["deep"]); H = P.hist(D, 5)
    for i in H.today("11:04", "14:45"):
        if not P.rejection(H, i, lv, s, Q["band"] * (hi - lo)): continue
        m = int(H.m[i])
        if _data108(D, m) != s: continue
        K = D.atm(m); o = D.opt(s, K, 0)
        if o is None: continue
        c = float(o["cf"][m]); st = max(float(np.nanmin(o["l"][:m + 1])) - 2, .05); ex = np.zeros(375, bool); ex[m + 15::15] = [q <= D.upto and _data108(D, q) == -s for q in range(m + 15, 375, 15)]
        out.append(opt_intent(s, m, K, 0, stop=st, tgt=c + 2 * (c - st), sig=ex, tag="61 to 66% given back"))
    return out


@strat("V120", "Expiry-day put after repeated rejection (Saroj Luhura)", "buy",
       P=dict(strike="p22", side="put", days="exp_only", maxn=2, t0="10:00", t1="14:45", pstop=.42, ptgt=.92, trail=(.37, .37), tol=.0004, seen=2),
       notes="Expiry day, puts only, 10:00 to 2:45 pm. A resistance has turned NIFTY back at least twice today and no 5-minute candle has closed above it since. When the price comes to it "
             "again and a red 5-minute candle closes back under it, a put of about Rs 22 is bought. Stop 42% under the price paid, target 92% above it; once the put is 37% up the stop goes to "
             "cost and follows the best price at the same distance.",
       filled="Stop, target and trail were set on the screen, not spoken: they are taken from the prices of the trader's two trades (Rs 4.40 stopped at Rs 2.55; Rs 73 on Sensex sold about Rs 67 higher, trailed from "
              "Rs 500 to 600 of profit on 20 shares). The Rs 22 is that Rs 73 put scaled to NIFTY; the Rs 4 put was called a mistake by the trader. Resistances are yesterday's high, "
              "low and close, 15-minute turning points and round hundreds; the open interest that was looked at once is left out.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("10:00", "14:45"):
        m = int(H.m[i]); tol = Q["tol"] * H.c[i]
        for lv in P.sr(D, m):
            if not P.rejection(H, i, lv, -1, tol): continue
            f = next((j for j in range(H.off, i) if P.rejection(H, j, lv, -1, tol)), None)
            if f is not None and np.nanmax(H.c[f:i]) <= lv and _touches(H, i, lv, -1, tol) >= Q["seen"]: out.append(I(D, -1, m, tag=f"{lv:.0f} rejected again")); break
    return out


@strat("V140-2", "Biggest open-interest strikes as floor and ceiling (Sagar Sinha)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", near=10.0),
       notes="The strike with the most open puts is the floor, the one with the most open calls the ceiling. When NIFTY comes to within 10 points of the floor and a 5-minute "
             "candle closes green above it, while open puts at that strike have grown today, the at-the-money call is bought; the mirror at the ceiling buys the put. The stop is just beyond "
             "the strike (10 to 40 points away), the target is the opposite strike. From the third touch on the level is no longer trusted. At most two trades a day.",
       filled="The trader gives the idea and the target, but no entry candle, stop, strike or time: the touch with a close back, the stop, the at-the-money strike and 9:20 to 2:45 pm are ours. 'After two or three "
              "touches it may break' became the limit of two touches. No trade when the opposite strike is nearer than the stop.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); kc, kp = _walls(D, m); c = float(D.Cf[m])
        if kc is None or kp is None or kp >= kc: continue
        for s, lv, goal in ((1, kp, kc), (-1, kc, kp)):
            if not P.rejection(H, i, lv, s, Q["near"]) or _touches(H, i, lv, s, Q["near"]) >= 2: continue
            x = _oi(D, -s, lv)
            if not x[m] > first_oi({"oi": x}, m): continue
            st = P.stop_by(D, s, m, lv)
            if s * (goal - c) >= abs(c - st): out.append(I(D, s, m, st, tgt=float(goal), tag=f"floor {lv}" if s > 0 else f"ceiling {lv}"))
    return out


@strat("V151", "Open interest at the current strike plus price action (Bullish Bharat)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", near=20.0, big=1.4),
       notes="From 9:20 the open interest at the strike nearest to NIFTY is read, and only when NIFTY is within 20 points of that strike. Calls: open puts there have risen since yesterday and open calls fallen, "
             "puts are at least 1.4 times the calls, and a neighbouring strike says the same; then a 5-minute candle that closes above a resistance, or comes back to a level and closes green "
             "above it, buys the at-the-money call. Puts: at a resistance close to the strike the open calls are at least 1.4 times the puts, there and at a neighbouring strike, and a "
             "red candle is turned back. Roughly equal open interest is no trade. Stop just beyond the level (10 to 40 points), target twice the risk.",
       filled="How much bigger counts was shown by two examples (262 against 158 and 85 against 60): the smaller, 1.4 times, is used. The levels (yesterday's high and low, turning points, round "
              "hundreds), the 5-minute candle, stop, target, the at-the-money strike and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    def says(K, m, s):
        c, p = float(_oi(D, 1, K)[m]), float(_oi(D, -1, K)[m])
        if s < 0: return c >= Q["big"] * p
        if not p >= Q["big"] * c: return False
        y, z = _yday(D, 1).get(K), _yday(D, -1).get(K); a, b = (y[1], z[1]) if y and z else (NAN, NAN)
        if a != a or b != b: a, b = first_oi({"oi": _oi(D, 1, K)}, m), first_oi({"oi": _oi(D, -1, K)}, m)
        return p > b and c < a
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); c = float(D.Cf[m]); K = D.atm(m)
        if abs(c - K) > Q["near"]: continue
        s = next((s for s in (1, -1) if says(K, m, s) and (says(K - 50, m, s) or says(K + 50, m, s))), 0)
        if not s: continue
        for lv in P.sr(D, m):
            if s > 0 and not (H.c[i - 1] <= lv < H.c[i] or P.rejection(H, i, lv, 1)) or s < 0 and not (abs(lv - K) <= Q["near"] and P.rejection(H, i, lv, -1)): continue
            out.append(I(D, s, m, P.stop_by(D, s, m, lv), rr=2, tag=f"level {lv:.0f}, strike {K}")); break
    return out


def _fund_days(D, n):
    """for each of the last n sessions: puts minus calls added that day (5 strikes on each side; next week's on an expiry day), newest first; [] if one was not recorded"""
    out = []
    for k in range(1, n + 1):
        X = D.prev(k)
        if X is None: return []
        c, p = _flow(X, 374, None, 5, 1 if X.is_exp else 0); out.append(p - c)
    return out


def _fund_out(D, Q, pos, m):
    if pos.days < 1 or m != 4: return None
    f = _fund_days(D, 1); return "the writing turned" if f and pos.s * f[0] < 0 else None


@strat("V157-3", "Fund buying day after day as a swing signal (Upsurge Club)", "buy",
       P=dict(expiry="next", maxn=1, row=3), manage=_fund_out,
       notes="A trade of days, not of minutes. When on three sessions in a row more puts than calls were written in NIFTY's options and NIFTY closed above its 20-day average, next week's at-the-money call is "
             "bought at 9:20 the next morning; three days of more calls written with NIFTY under the average buy the put. The stop is the lowest low (for puts the highest high) of those three days, at least 60 and at most 600 points away, the target twice "
             "that distance. The trade also ends the morning after a day that went the other way, or after 5 sessions.",
       filled="The trader reads what foreign funds buy in index futures; that figure is not recorded. In its place stands what the option writers did each day, which is similar in purpose but not the same data. 'Day after "
              "day' is read as three sessions; the video gives no entry, stop or exit, so the next morning, the three-day low, the 1:2 target and the 5 sessions are ours. The trader's volume profile and chart reading "
              "is reduced to the 20-day average.")
def _(D, Q):
    f = _fund_days(D, Q["row"]); s = P.day_view(D)
    if len(f) < Q["row"] or not s or not all(s * x > 0 for x in f): return []
    m = T("09:20") - 1; c = float(D.Cf[m]); dd = D.daily_series(Q["row"]); st = float(dd[:, 2].min() if s > 0 else dd[:, 1].max())
    if s * (c - st) < 40: st = c - s * 60
    st = c - s * min(s * (c - st), 600)
    return [I(D, s, m, st, rr=2, carry=5, tag="three days of put writing" if s > 0 else "three days of call writing")]


@strat("V166", "Expiry-day cheap option, pullback or reclaim of a marked premium (Marketcrashguide2020)", "buy",
       P=dict(strike="sig", days="exp_only", maxn=2, t0="09:20", t1="14:45", ptgt=1.0),
       notes="On expiry day the opening decides which options are watched: after a gap up the call 50 points above yesterday's close and the put 50 points below it, after a gap down the call and the put 100 points below the close. "
             "Levels are marked on their own charts. If an option opens above its level, the first red 5-minute candle that stays above it is awaited and the option is bought when a candle closes over that candle's high; "
             "if it opens or falls under the level, it must first close back above it, then pull back and go on. The stop is under the low of that dip, the target is double the price, and a second set-up may be taken.",
       filled="The trader marked the levels by eye; here they are the option's high, low and close of yesterday and its turning points on 5-minute candles, and the one just under and just over the opening price are used. The four strikes are "
              "those of the example (close 25,610) as distances. The target is open in the video ('can double'): double is used. On a gap down the call is only bought after it has fallen under a level and come back, as told.")
def _(D, Q):
    up = D.open >= D.PC; out = []
    for s, d in ((1, 50), (-1, -50)) if up else ((1, -100), (-1, -100)):
        K = D.atm(0, D.PC + d); H = P.opt_chart(D, s, K, 0, 5); idx = H.today("09:15", "14:45") if H is not None else []
        if not idx or H.off < 1: continue
        for lv in P.around(_levels(H, idx[0]), H.o[idx[0]])[::-1]:
            if lv != lv or lv < 3: continue
            for i, w, low in _story(H, lv, idx, hold=up or s < 0):
                if H.m[i] >= 5 and H.c[i] - low >= 1: out.append(opt_intent(s, int(H.m[i]), K, 0, stop=max(low - .5, .05), tag=f"{'holds above' if w == 'hold' else 'back above'} Rs {lv:.0f}"))
    return sorted(out, key=lambda x: x["m"])


@strat("V171", "Three bulbs: open-interest barrier, resistance and volume (Kunal Saraogi; stock rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=1, t0="09:40", t1="14:45", pstop=.25, ptgt=.50, vol=1.8),
       notes="At 9:20 the strike above NIFTY with the most open calls is marked as the barrier, the one below with the most open puts as the lower barrier. Three things must be true at the end of a 5-minute candle: NIFTY has closed above the barrier, "
             "it is above the last 5-minute high point, and the volume of that call is larger than in each of the last five candles and about double their average. Then the call of the barrier strike is bought at once; the mirror buys "
             "the put. Stop 25% under the price paid, target 50% above, one trade a day, else out at 3:15 pm.",
       filled="Taught on single stocks and their options, which are not recorded: it runs on NIFTY. 'About double' is at least 1.8 times. The trader names no hours; 9:40 to 2:45 pm is ours because five earlier volume candles are needed. "
              "The trader speaks of two or three chances a month, so this account trades rarely.")
def _(D, Q):
    b = _bars(D, T("09:20") - 1); H = P.hist(D, 5); out = []
    for s, K in zip((1, -1), b):
        O = P.opt_chart(D, s, K, 0, 5) if K else None
        if O is None: continue
        for i in H.today("09:40", "14:45"):
            L = P.last_swings(H, i - 1, s, 1, 3); j = i - H.off + O.off; v = np.nan_to_num(O.v[j - 5:j])
            if s * (H.c[i] - K) > 0 and L and s * (H.c[i] - L[0][1]) > 0 and v.max() > 0 and O.v[j] > v.max() and O.v[j] >= Q["vol"] * v.mean():
                out.append(opt_intent(s, int(H.m[i]), K, 0, tag=f"barrier {K} broken")); break
    return sorted(out, key=lambda x: x["m"])


@strat("V173", "Premium level pullback with a look at the writers (Trade With Nadeeya SK)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:20", t1="15:10", tx="15:20", prem=165.0, sl=12.0, tp=25.0, run=15.0, sl2=25.0),
       notes="At 9:20 the in-the-money put and call that cost about Rs 165 are picked. Down day (NIFTY under yesterday's close and more calls than puts written): the put is bought on a pullback, when a 5-minute candle touches a support on the put's own chart "
             "and closes green above it; stop 12 points, target 25, and once it is 15 points up the stop follows 15 points behind. Up day (above yesterday's close, more puts written): the call is bought only when a 5-minute candle closes above a resistance on its "
             "own chart, stop 25 points, target 25. At most three trades a day until 3:10 pm; everything is sold by 3:20 pm.",
       filled="The rule was spoken for two options of one day (put 25,700 near Rs 150, call 25,400 above Rs 200): the premium, the levels of the option's own chart and the day's direction make it general. The stops are the middle of 10 to 15 points and "
              "the taught 200 against 175. CPR and VWAP stood on the chart without a rule and are left out. The four lots bought become one.")
def _(D, Q):
    out = []; m0 = T("09:20") - 1
    for s in (1, -1):
        K = D.by_premium(s, m0, Q["prem"]); H = P.opt_chart(D, s, K, 0, 5) if K else None
        if H is None: continue
        for i in H.today("09:20", "15:10"):
            m = int(H.m[i])
            if m <= m0 or s * (D.Cf[m] - D.PC) <= 0 or P.color(H, i) <= 0: continue
            up, dn = P.around(_levels(H, i), H.c[i]); hit = dn == dn and (P.rejection(H, i, dn, 1) if s < 0 else H.c[i - 1] <= dn)
            if not hit: continue
            c, p = _since(D, m, 5)
            if s * (p - c) <= 0: continue
            out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl2"], ptgt_pts=Q["tp"], tag=f"above Rs {dn:.0f}") if s > 0 else
                       opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], trail_pts=(Q["run"], Q["run"]), tag=f"pullback to Rs {dn:.0f}"))
    return sorted(out, key=lambda x: x["m"])


@strat("V182-3", "Expiry-morning put from the bottom of its base (Grow Up Traders)", "buy",
       P=dict(strike="sig", side="put", days="exp_only", maxn=2, t0="09:20", t1="14:45"),
       notes="Nothing is carried overnight into expiry. On the expiry morning, if NIFTY's structure was bearish at yesterday's close (under its 15-minute 20 EMA), only puts are watched. After a gap down: the put 100 points under the close, bought only when a 5-minute "
             "candle closes above the next level on its own chart. After a flat or higher opening: the put at the close and the one 100 points above it, bought when the premium touches a low level of its base and closes back above it in green. The stop is the "
             "premium's last low, the target the next level on its chart. At most two trades.",
       filled="The premium levels were shown on the screen, not spoken: here they are the put's own high, low and close of yesterday and its turning points. 'Bearish structure' and the time (9:20 to 2:45 pm) are ours. If the next level is nearer than the risk, "
              "the one after it or twice the risk is the target. Calls were named with many conditions and then called something the trader does not try on expiry day: they are left out.")
def _(D, Q):
    X = P.hist(D, 15, 6); j = X.off - 1
    if j < 0 or not X.c[j] < X.ind("ema", 20)[j]: return []
    down = P.gap_kind(D) < 0; out = []
    for d in (-100,) if down else (0, 100):
        K = D.atm(0, D.PC + d); H = P.opt_chart(D, -1, K, 0, 5); idx = H.today("09:20", "14:45") if H is not None else []
        if not idx or H.off < 1: continue
        base = _levels(H, H.off)
        up = P.around(base, H.o[H.off])[0]
        for i in idx:
            c = float(H.c[i]); L = _levels(H, i); dn = P.around(L, c)[1]
            if not (H.c[i - 1] <= up < c if down else dn == dn and P.rejection(H, i, dn, 1)): continue
            low = float(np.nanmin(H.l[max(i - 3, H.off):i + 1])) - .5
            if c - low >= 1.5: out.append(opt_intent(-1, int(H.m[i]), K, 0, stop=max(low, .05), tgt=_goal(L, c, c - low), tag=f"above Rs {up:.0f}" if down else f"base at Rs {dn:.0f}"))
    return sorted(out, key=lambda x: x["m"])


@strat("V194-4", "Heavy call writing: no calls, look to puts (THE INDIAN MARKET)", "buy",
       P=dict(maxn=2, t0="09:30", t1="14:45", heavy=2.0),
       notes="The day's writing is read every 5 minutes. When at least twice as many calls as puts have been added since yesterday, calls are left alone; if the at-the-money put is above its own 5-minute 20 EMA and the call below its own, the put is bought. The "
             "stop is above NIFTY's last high point (10 to 40 points). There is no fixed target: the put is kept while the heavy call writing stays, at most until 3:15 pm. Calls are bought only when a 15-minute candle closes above the day's high against the "
             "writers, with the stop under that candle and out when a 15-minute candle closes back under that high.",
       filled="The trader names no threshold; the examples were about four calls to one put, here two to one is enough. 'Put premium trend up, call trend down' is read with the 20 EMA of each option. Stop, strike (at the money), times and two trades a day are ours. "
              "SENSEX, also read by the trader, is not recorded.")
def _(D, Q):
    H = P.hist(D, 5); out = []; ex = np.zeros(375, bool); was = False
    def ema_side(s, K, m):
        O = P.opt_chart(D, s, K, 0, 5)
        if O is None: return 0
        i = P.at(O, m); e = O.ind("ema", 20)[i]; return int(np.sign(O.c[i] - e)) if e == e and O.c[i] == O.c[i] else 0
    B = P.hist(D, 15); day = {}
    for i in H.today("09:30", "15:14"):
        m = int(H.m[i]); c, p = _since(D, m, 5); hv = c > 0 and c >= Q["heavy"] * max(p, 0); day[m] = hv
        if not hv: ex[m] = True
        ok = hv and m <= T("14:45") and ema_side(-1, D.atm(m), m) > 0 > ema_side(1, D.atm(m), m)
        if ok and not was:
            L = P.last_swings(H, i, 1, 1, 2); out.append(I(D, -1, m, P.stop_by(D, -1, m, L[0][1] if L else H.h[i]), sig=ex, tag="heavy call writing"))
        was = ok
    for i in B.today("10:15", "14:45"):
        hi = float(np.nanmax(B.h[B.off:i])); m = int(B.m[i])
        if B.c[i] > hi and day.get(m): out.append(I(D, 1, m, P.stop_by(D, 1, m, B.l[i]), sig=_back(D, 15, 1, hi), tag="above the writers"))
    return sorted(out, key=lambda x: x["m"])


def _pct(D, s, K, m, e=0):
    """an option's price against yesterday's close, in % (NaN: unknown)"""
    y = _yday(D, s, e).get(K); p = P.prem(D, s, K, m, e); return 100 * (p / y[0] - 1) if y and y[0] > 0 else NAN


def _active(D, m, s, e=0, w=5, n=3):
    """average % change since yesterday of the n most traded calls (s 1) or puts (s -1) near the money"""
    a, v = D.atm(m), []
    for K in range(a - 50 * w, a + 50 * w + 1, 50):
        k = ("s17cv", s, K, e)
        if k not in D._oc: o = D.opt(s, K, e); D._oc[k] = np.cumsum(np.nan_to_num(o["v"])) if o is not None else np.zeros(375)
        v.append((float(D._oc[k][m]), K))
    x = [_pct(D, s, K, m, e) for _, K in sorted(v, reverse=True)[:n]]; x = [z for z in x if z == z]; return sum(x) / len(x) if x else NAN


def _five(D, m, e=0):
    """Nitin Murarka's five checks at minute m, each +1 / -1 / 0: advances against declines, banks and oil and gas against NIFTY, the most active options and what was written, at-the-money call
    against put premium, the centre of the day's range -> (the five, the call's and the put's % change)"""
    if ("s17five", m, e) in D._oc: return D._oc["s17five", m, e]
    up, dn = D.breadth(m); r = up / dn if dn else 99.0 if up else 1.0; nf = 100 * (D.Cf[m] / D.PC - 1); sec = _sec(D, m); b, o = sec.get("bank", nf) - nf, sec.get("oil", nf) - nf
    c, p = _since(D, m, 5, e); ac, ap = _active(D, m, 1, e), _active(D, m, -1, e); K = D.atm(m); x, y = _pct(D, 1, K, m, e), _pct(D, -1, K, m, e); h, l = P.so_far(D, m)
    D._oc["s17five", m, e] = (1 if r > 1.2 else -1 if r < .8 else 0, 1 if b > 0 and o > 0 else -1 if b < 0 and o < 0 else 0, 1 if ac > ap and p > c else -1 if ap > ac and c > p else 0,
            1 if x > y and x > 0 else -1 if y > x and y > 0 else 0, int(np.sign(D.Cf[m] - (h + l) / 2))), x, y; return D._oc["s17five", m, e]


@strat("V242", "Five-point data checklist, option near yesterday's price (Nitin Murarka)", "buy",
       P=dict(strike="sig", maxn=2, t0="10:00", t1="14:45", band=10.0, cut=.10, ptgt=.33),
       notes="From 10:00 five checks are read every 5 minutes: rising against falling stocks (above 1.20 is up, below 0.80 down, in between no trade), banks and oil and gas against NIFTY, the most active calls against puts together with what was written, the at-the-money call against the put compared "
             "with yesterday's prices, and NIFTY against the middle of the day's range. Until 11:00 all five must agree, later four. Then the at-the-money option of that side is bought, but only while it costs between yesterday's close and 10% more; a running option is not chased. The stop is "
             "10% under yesterday's close, the target 33% above the price paid. On an expiry day with both options under yesterday's price, next week's are used.",
       filled="The whole market's advances and declines are replaced by the 50 NIFTY stocks; the middle of the 52-week range is left out (it was the same on most days). The most active options are the three with the most volume among 11 strikes. The trader's team booked a Rs 130 put at 170 to 175: that is the "
              "33% target. Of the two band widths spoken, 10% is used. Four of five is allowed from 11:00, when the trader calls the data more accurate; two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("10:00", "14:45"):
        m = int(H.m[i]); e = 0; x, y = _pct(D, 1, D.atm(m), m), _pct(D, -1, D.atm(m), m)
        if not (0 <= x <= Q["band"] or 0 <= y <= Q["band"] or D.is_exp and x < 0 and y < 0): continue      # neither option near yesterday's price
        up, dn = D.breadth(m)
        if .8 <= up / max(dn, .1) <= 1.2: continue                                # no trade zone
        v, x, y = _five(D, m)
        if D.is_exp and x < 0 and y < 0: e = 1; v, x, y = _five(D, m, 1)
        s = v[0]
        if not s or v.count(s) < (5 if m < T("11:00") - 1 else 4): continue
        K = D.atm(m); z = x if s > 0 else y
        if 0 <= z <= Q["band"]: out.append(opt_intent(s, m, K, e, stop=(1 - Q["cut"]) * _yday(D, s, e)[K][0], tag=f"{v.count(s)} of 5 checks"))
    return out


def _retrace(D, s, K, wait, tol, strong=False):
    """a 15-minute candle of an option closes above a level of its own chart (strong: a big one), then a 5-minute candle comes back to the level and closes green above it
    -> [(minute, level, price, the other levels)]"""
    X, H, out = P.opt_chart(D, s, K, 0, 15, 3), P.opt_chart(D, s, K, 0, 5), []
    if X is None or H is None: return out
    for i in X.today("09:29", "14:30"):
        if i < 1 or strong and P.strong(X, i) <= 0: continue
        L = _levels(X, i - 1); lv = max((x for x in L if x >= 4 and X.c[i - 1] <= x < X.c[i]), default=None)
        if lv is None: continue
        j0 = P.at(H, int(X.m[i]))
        for j in range(j0 + 1, min(j0 + 1 + wait, H.off + H.n)):
            c = float(H.c[j])
            if not c > lv - 3 or H.m[j] > T("14:45"): break
            if H.l[j] <= lv * (1 + tol) and c > lv and P.color(H, j) > 0: out.append((int(H.m[j]), lv, c, L)); break
    return out


@strat("V269", "Premium closes above its level on 15 minutes, buy the retracement, expiry day (Option Trader Gujarati)", "buy",
       P=dict(strike="sig", days="exp_only", maxn=2, t0="09:30", t1="14:45", room=1.25, wait=12, tol=.04, sl=3.0),
       notes="Expiry day. The call 100 points above and the put 100 points below yesterday's close are watched on their own charts. When a 15-minute candle closes above a level of the premium (a fresh break, or a reclaim after it had fallen under the level), the trader waits up to an hour for the "
             "retracement: a 5-minute candle that comes back to the level and closes green above it. Then five lots are bought. The stop is 3 points under the level. Four lots (80%) are sold at the next level, the last one (20%) at the level after it, or at 3:15 pm.",
       filled="The levels (26, 31, 42, 57 rupees) come from the trader's chart of one day: here they are the option's own high, low and close of yesterday and its 15-minute turning points of the last three days, and a target level must be at least 25% higher, as in the trader's lists; without one, 1.5 and 2 times the level. "
              "No stop is given; 'a stop of only two or three points' in an earlier example became the 3 points. Opening hours and two trades a day are ours.")
def _(D, Q):
    out = []
    for s in (1, -1):
        K = D.atm(0, D.PC + s * 100)
        for m, lv, c, L in _retrace(D, s, K, Q["wait"], Q["tol"]):
            t = [x for x in L if x >= Q["room"] * lv and x > c + 1]; a = t[0] if t else max(1.5 * lv, c + 2); b = next((x for x in t if x >= Q["room"] * a), max(2 * lv, Q["room"] * a))
            out.append(legs_intent(m, [(s, K, 1, 0, 4), (s, K, 1, 0, 1)], lstops=[lv - Q["sl"]] * 2, ltgt_pts=[a - c, b - c], tag=f"back to Rs {lv:.0f}"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ V272-3 .. V406
_C = {}
E._ON_SETUP.append(_C.clear)


def _day_profile(D0, i, step=5.0):
    """where NIFTY traded on the i-th session before: {price step: share of the volume of the options near the money}"""
    k = ("day", E.NIFTY.dates[D0.ix - i])
    if k in _C: return _C[k]
    D = D0.prev(i); v = P.volume(D) if D is not None else np.ones(375); D = D if D is not None else E.IxDay(E.NIFTY, D0.ix - i); ok = np.isfinite(D.H) & np.isfinite(D.L); h = {}; tot = v[ok].sum() or 1.0
    for q in np.flatnonzero(ok):
        a, b = int(D.L[q] // step), int(D.H[q] // step)
        for x in range(a, b + 1): h[x] = h.get(x, 0.0) + v[q] / tot / (b - a + 1)
    _C[k] = h; return h


def _value(D, nd=5, va=.70, step=5.0):
    """the volume profile of the nd sessions before today -> (first step, shares, busiest price, top and bottom of the area that holds 70%)"""
    k = ("area", D.d)
    if k in _C: return _C[k]
    hs = [_day_profile(D, i, step) for i in range(1, nd + 1)]; hs = [h for h in hs if h]; lo, hi = min(map(min, hs)), max(map(max, hs)); p = np.zeros(hi - lo + 1)
    for h in hs:
        for x, y in h.items(): p[x - lo] += y
    c = a = b = int(np.argmax(p)); acc = p[c]
    while acc < va * p.sum() and (a > 0 or b < len(p) - 1):
        u, d = p[b + 1] if b < len(p) - 1 else -1, p[a - 1] if a > 0 else -1
        if u >= d: b += 1; acc += u
        else: a -= 1; acc += d
    _C[k] = lo, p, (lo + c + .5) * step, (lo + b + 1) * step, (lo + a) * step; return _C[k]


def _busy(lo, p, x, s, step=5.0):
    """the next busy price after a quiet stretch beyond x in direction s, None if there is none"""
    z = np.convolve(p, np.ones(3) / 3, "same"); i = int(x // step) - lo + s; quiet = False
    while 1 <= i < len(z) - 1:
        a, b, c = z[i - s], z[i], z[i + s]
        if not quiet: quiet = b <= a and b < c and b < z.max() / 2
        elif b >= a and b > c: return (lo + i + .5) * step
        i += s
    return None


@strat("V272-3", "Outside the value area: what is written decides, back or onward (Ganesh Sharma)", "buy",
       P=dict(maxn=2, t0="09:45", t1="14:45", back=30),
       notes="The prices at which most was traded in the last five sessions give a busiest price and an area around it that holds 70%. Only when NIFTY is outside that area is a trade looked for, with the change of the last 30 minutes. Below it: more puts than calls written and India VIX falling buys the call, "
             "back to the busiest price; more calls written and VIX rising buys the put, on to the next busy price below. Above it: more calls written with VIX falling buys the put back to the busiest price, more puts written with VIX rising buys the call onward. "
             "The entry is a 5-minute candle in that direction that closes beyond the candle before it. Stop just beyond the extreme of the last six candles, 10 to 40 points.",
       filled="NIFTY has no volume: the volume of the options near the money stands in. The video gives no entry candle, stop, strike or times, nor how big a change counts: the plain majority of the last 30 minutes at seven strikes is used. If no further busy price is known, the target is twice the risk; if "
              "the busiest price is nearer than the risk, nothing is done.")
def _(D, Q):
    if D.ix < 6: return []
    lo, p, poc, vah, val = _value(D); H = P.hist(D, 5); out = []
    for i in H.today("09:45", "14:45"):
        m = int(H.m[i]); c = float(H.c[i]); w = 1 if c > vah else -1 if c < val else 0; s = P.color(H, i)
        if not w or not s or not s * (c - (H.h[i - 1] if s > 0 else H.l[i - 1])) > 0: continue
        dc, dp = _flow(D, m, Q["back"], 3); v = D.vix[m] - D.vix[m - Q["back"]]; wr = 1 if dp > dc and dp > 0 else -1 if dc > dp and dc > 0 else 0
        if wr != s or not v * s * w > 0: continue                             # onward (s = w) with VIX rising, back (s = -w) with VIX falling
        x = H.l[max(i - 5, H.off):i + 1].min() if s > 0 else H.h[max(i - 5, H.off):i + 1].max(); st = P.stop_by(D, s, m, x); r = abs(D.Cf[m] - st); tg = _busy(lo, p, c, s) if s == w else poc
        if tg is None: tg = c + 2 * s * r
        if s * (tg - c) >= r: out.append(I(D, s, m, st, tgt=tg, tag="onward" if s == w else "back to the busiest price"))
    return out


@strat("V272-4", "NIFTY and India VIX both rising into resistance: put (Ganesh Sharma)", "buy",
       P=dict(side="put", maxn=2, t0="09:45", t1="14:45", back=30),
       notes="Normally NIFTY and India VIX move in opposite directions. When both have risen over the last 30 minutes, open calls near the money have grown too, and NIFTY meets a resistance, the rise is taken for a trap: a 5-minute candle that touches the resistance and closes red under it buys the at-the-money put. Stop "
             "just above the resistance, 10 to 40 points, target twice the risk. Only puts, at most two trades a day.",
       filled="The video gives the idea without entry candle, stop or target; these follow the house rules. The 30 minutes over which NIFTY, VIX and the open calls (seven strikes) are compared are ours. The resistances are yesterday's high, low and close, 15-minute turning points and round hundreds.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:45", "14:45"):
        m = int(H.m[i]); a = m - Q["back"]
        if not (D.Cf[m] > D.Cf[a] and D.vix[m] > D.vix[a]) or not _flow(D, m, Q["back"], 3)[0] > 0: continue
        lv = next((x for x in P.sr(D, m) if P.rejection(H, i, x, -1)), None)
        if lv is not None: out.append(I(D, -1, m, P.stop_by(D, -1, m, lv), rr=2, tag=f"trap at {lv:.0f}"))
    return out


@strat("V276", "Expiry-day cheap premium, failed breakdown on marked strikes (Marketcrashguide2020)", "buy",
       P=dict(strike="sig", days="exp_only", maxn=2, t0="09:20", t1="14:45", gap_max=1.5, ptgt=2.0, dear=40.0),
       notes="Expiry day, options up to Rs 40. After a gap up the call 200 points and the put 100 points above yesterday's close are watched; after a flat or lower opening the put 200 points and the call 150 points below it. The option must first fall under a level of its own chart and then come back: once a 5-minute candle has closed above the "
             "level again, it is bought when a candle closes above that candle's high. The stop is under the low of the failed breakdown, the target three times the price. Only calls or only puts on one day, at most two trades; no trade when NIFTY opens more than 1.5% away.",
       filled="The levels were marked by eye: here they are the option's high, low and close of yesterday, its turning points and the low of today's first half hour. The strikes are the distances of the example (close about 25,900). The target is a hope in the video (from Rs 30 or 35 to 100): that is the three times. The side was left to 'your own view': "
              "here the side that gives the first signal is kept for the day. The 5-minute candles are ours.")
def _(D, Q):
    up = P.gap_kind(D) > 0; out = []
    for s, d in ((1, 200), (-1, 100)) if up else ((-1, -200), (1, -150)):
        K = D.atm(0, D.PC + d); H = P.opt_chart(D, s, K, 0, 5); idx = H.today("09:15", "14:45") if H is not None else []
        if not idx: continue
        L = _levels(H, idx[0])
        if len(idx) > 6: L.append(float(np.nanmin(H.l[idx[0]:idx[0] + 6])))     # the low of the first half hour, used only after it
        for n, lv in enumerate(L):
            if not 2 <= lv <= Q["dear"]: continue
            late = len(idx) > 6 and n == len(L) - 1
            for i, w, low in _story(H, lv, idx[6:] if late else idx, hold=False, pull=False):
                if H.m[i] >= 5 and H.c[i] <= Q["dear"] and H.c[i] - low >= .5: out.append(opt_intent(s, int(H.m[i]), K, 0, stop=max(low - .3, .05), tag=f"back above Rs {lv:.0f}"))
    out.sort(key=lambda x: x["m"]); return [x for x in out if x["s"] == out[0]["s"]]


@strat("V277-1", "Put premium breaks its morning high, or the dip after it (Systematic Trader Vivek)", "buy",
       P=dict(strike="sig", side="put", maxn=2, t0="09:20", t1="11:59", prem=90.0, dip=7.0, sl=25.0, t_1=8.0, t_2=14.0),
       notes="Only on a day on which NIFTY has gapped down and stands under yesterday's low or its last low point. At 9:20 the put that costs about Rs 90 is picked and the high of its first five minutes marked. Once two 1-minute candles in a row close above that high, the put is bought (not when it has already run more than 5 points); later a dip to about 7 points "
             "under the mark is bought too. The stop is 25 points under the mark, half is sold 8 points above it, the rest 14 points above. Mornings only, no calls.",
       filled="The video is a live call on one put (break of 96, dip to 89, stop 70 to 72, targets 104 and 110): the distances from the mark are kept and the mark itself is made general as the high of the first five minutes. 'Holds above' became two closes. The cut-off at noon is ours.")
def _(D, Q):
    m0 = T("09:20") - 1
    if P.gap_kind(D) >= 0: return []
    K = D.by_premium(-1, m0, Q["prem"]); o = D.opt(-1, K, 0) if K else None
    if o is None or not np.isfinite(o["h"][:5]).any(): return []
    lv = float(np.nanmax(o["h"][:5])); c = o["cf"]; H = P.hist(D, 5); out = []; on = False
    for m in range(m0 + 2, min(T("11:59"), D.upto) + 1):
        if on and c[m] <= lv - Q["sl"]: break
        fresh = not on and c[m] > lv and c[m - 1] > lv; on = on or fresh; dip = on and lv - Q["dip"] - 2 <= c[m] <= lv - Q["dip"] + 2 and c[m - 1] > lv - Q["dip"] + 2
        if not (fresh and c[m] <= lv + 5 or dip): continue
        L = P.last_swings(H, P.at(H, m), -1, 1, 2)
        if D.Cf[m] < D.PL or L and D.Cf[m] < L[0][1]: out.append(opt_intent(-1, m, K, 0, stop=lv - Q["sl"], tgt=lv + Q["t_1"], ptgt2=lv + Q["t_2"], tag=f"dip under Rs {lv:.0f}" if dip else f"above Rs {lv:.0f}"))
    return out


@strat("V277-2", "Afternoon put, bought on the dip after its premium broke out (Systematic Trader Vivek)", "buy",
       P=dict(strike="sig", side="put", maxn=2, t0="12:00", t1="14:45", prem=85.0, hi=4.0, lo=10.0, sl=14.0),
       notes="From noon, only puts and only while the view on NIFTY is negative. The put that costs about Rs 85 at 12:00 is picked. When a 3-minute candle of the put closes above its last high point, the trade is armed; the put is then bought on a dip to 4 to 10 points under that point. The stop is 14 points under it. The targets are read on NIFTY: half is sold at the first "
             "support below (yesterday's low when it is there), the rest at the next one.",
       filled="A live call on one put (armed above 86 to 89, bought at 82 to 85, trouble under 75): the distances are kept, the mark is the last turning point of the put's own 3-minute chart. No firm stop was spoken: 'below 75 is trouble' is used as one. The negative view is NIFTY under its 15-minute 20 EMA. The Sensex "
              "alternative is not recorded. A support must be at least 15 points away.")
def _(D, Q):
    m0 = T("12:00") - 1
    if D.upto < m0: return []
    K = D.by_premium(-1, m0, Q["prem"]); H = P.opt_chart(D, -1, K, 0, 3) if K else None; out = []; lv = None
    if H is None: return []
    c = D.opt(-1, K, 0)["cf"]; ev = {int(H.m[i]): P.bos(H, i, 1, 2) for i in H.today("12:03", "14:45")}
    for m in range(m0 + 1, min(T("14:45"), D.upto) + 1):
        if lv is not None and c[m] <= lv - Q["sl"]: lv = None
        if ev.get(m) is not None: lv = ev[m]; continue
        if lv is None or not lv - Q["lo"] <= c[m] <= lv - Q["hi"] or P.view(D, m) >= 0: continue
        S = [x for x in P.sr(D, m) if x <= D.Cf[m] - 15]
        if not S: continue
        a = D.PL if D.PL in S or D.PL <= D.Cf[m] - 15 and D.PL >= S[-1] - 60 else S[-1]; b = max((x for x in S if x < a - 10), default=a - 50)
        out.append(I(D, -1, m, tgt=a, itgt2=float(b), K=K, e=0, pstop=max(lv - Q["sl"], .05), tag=f"dip under Rs {lv:.0f}")); lv = None
    return out


@strat("V277-4", "Puts only on a negative day, bought at the put's demand area (Systematic Trader Vivek)", "buy",
       P=dict(strike="sig", side="put", maxn=1, t0="09:25", t1="14:45", least=5.0, most=15.0),
       notes="At 9:25 the day is judged: NIFTY under its opening price and under yesterday's close is a negative day, on which only puts are bought. The at-the-money put of that minute is watched on its own 5-minute chart; when it comes back to a demand area (the small candles before a strong rise, or its last low point) and closes green above it, "
             "the put is bought. The stop is under the area, 5 to 15 points away. Half is sold when the gain equals the risk; the stop of the rest goes to cost and follows at the same distance. One trade a day, and none once a 5-minute candle of NIFTY has closed above the high of the first 15 minutes.",
       filled="Where the stop goes and how the area is drawn were not spoken; the risk of Rs 10 in the example set the 5 to 15 points. Calls above the swing high are only 'considered' in the video and left out. The further index targets were that day's prices: the trail stands in. The at-the-money strike of this week is ours.")
def _(D, Q):
    m0 = T("09:25") - 1
    if not (D.Cf[m0] < D.open and D.Cf[m0] < D.PC): return []
    K = D.atm(m0); O = P.opt_chart(D, -1, K, 0, 5); H = P.hist(D, 5); out = []
    if O is None: return out
    for i in O.today("09:25", "14:45"):
        m = int(O.m[i])
        if m >= 15 and H.c[P.at(H, m)] > P.first_range(D, 15)[0]: break
        z = [(lo, hi) for lo, hi, q in P.zones(O, i, 1)[:3] if q < i]; L = P.last_swings(O, i, -1, 1, 2); z += [(L[0][1], L[0][1])] if L else []; c = float(O.c[i])
        g = next(((lo, hi) for lo, hi in z if P.rejection(O, i, hi, 1)), None)
        if g is None: continue
        r = min(max(c - g[0] + 1, Q["least"]), Q["most"]); out.append(opt_intent(-1, m, K, 0, stop=max(c - r, .05), tgt=c + r, ptgt2=None, trail_pts=(r, r), tag=f"demand area Rs {g[1]:.0f}"))
    return out


def _pcr(D, m, both=False, a=None):
    """open puts per open call over 21 strikes of this week's options (both: this and next week's together; a: around this strike, to compare two times on the same strikes)"""
    c, p = _open_oi(D, m, 10, 0, a)
    if both: a, b = _open_oi(D, m, 10, 1); c, p = c + a, p + b
    return p / c if c > 0 else NAN


@strat("V289", "Put-call ratio, breadth and sectors, entry near VWAP (Nitin Murarka)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:35", t1="14:45", hi=1.5, lo=.75, under=10.0, tol=.0005),
       notes="Five signs are read: NIFTY's put-call ratio (above 1.5 up, under 0.75 down), the combined ratio in the same way, rising against falling stocks, banks, oil and gas. When at least three point one way, and NIFTY's ratio is not moving the other way over the last half hour, only that side is traded. The entry is a 10-minute candle that comes back to NIFTY's day average and closes "
             "in that direction: the at-the-money call or put is bought. The stop is 10 points under the option's low of the day. Half is sold when the gain equals the risk, the rest at twice the risk; after the first target the stop goes to cost and follows.",
       filled="The combined ratio of NIFTY, Sensex and Bank Nifty is not recorded: this and next week's NIFTY options together stand in. VWAP is NIFTY's average price of the day; the whole market's breadth is the 50 NIFTY stocks. The trader also says to move the stop to cost after a gain of one rupee; that would end almost every trade at once, so the first target "
              "is used for it. The spread trades for sideways data are other strategies. Times and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 10); L = _line(D, H); out = []
    for i in H.today("09:35", "14:45"):
        for s in (1, -1):
            if not P.pullback(H, i, L, s, Q["tol"]): continue
            m = int(H.m[i]); up, dn = D.breadth(m); sec = _sec(D, m); f = lambda r: 1 if r > Q["hi"] else -1 if r < Q["lo"] else 0; a = _pcr(D, m)
            v = [f(a), f(_pcr(D, m, True)), int(np.sign(up - dn)), int(np.sign(sec.get("bank", 0))), int(np.sign(sec.get("oil", 0)))]
            if v.count(s) < 3 or not s * (a - _pcr(D, max(m - 30, 0), a=D.atm(m))) >= 0: continue
            K = D.atm(m); o = D.opt(s, K, 0)
            if o is None: continue
            c = float(o["cf"][m]); st = max(float(np.nanmin(o["l"][:m + 1])) - Q["under"], .05); r = c - st; out.append(opt_intent(s, m, K, 0, stop=st, tgt=c + r, ptgt2=c + 2 * r, trail_pts=(r, r), tag=f"{v.count(s)} of 5 signs"))
    return out


@strat("V309-2", "Premium breaks its level on a strong 15-minute candle, buy the retest (Option Trader Gujarati)", "buy",
       P=dict(strike="sig", maxn=2, t0="09:30", t1="14:45", prem=30.0, wait=12, tol=.04, room=1.25),
       notes="The call and the put that cost about Rs 30 at yesterday's close are watched on their own charts. When a strong 15-minute candle closes above a level of the premium, the trader waits up to an hour for the retest: a 5-minute candle that comes back to the level and closes green above it buys the option. When a 15-minute candle closes back under the level, the trade is dropped. "
             "Half is sold at the next level, the rest when the price paid has doubled (or the other way round if the double comes first). At most two trades a day.",
       filled="The levels (16, 29, 46 and 31, 44, 68 rupees) came from the trader's own chart: here they are the option's high, low and close of yesterday and its 15-minute turning points of three days, the next one at least 25% higher. No stop is given; 'if it goes under and does not come back, forget it' became the exit. The Rs 7 put bought on a big gap up has no clear entry and is "
              "left out. Strikes follow the premium, times are ours.")
def _(D, Q):
    out = []
    for s in (1, -1):
        K = _cheap(D, s, Q["prem"]); X = P.opt_chart(D, s, K, 0, 15, 3) if K else None
        if X is None: continue
        for m, lv, c, L in _retrace(D, s, K, Q["wait"], Q["tol"], True):
            a = next((x for x in L if x >= Q["room"] * lv and x > c + 1), 1.5 * c); ex = np.zeros(375, bool)
            for j in X.today("09:29", "15:14"): ex[int(X.m[j])] = X.c[j] < lv
            out.append(opt_intent(s, m, K, 0, tgt=min(a, 2 * c), ptgt2=max(a, 2 * c), sig=ex, tag=f"retest of Rs {lv:.0f}"))
    return sorted(out, key=lambda x: x["m"])


@strat("V339-1", "Expiry day 2:30 pm: call of Rs 30 and put of Rs 33 sold (Jabalpur Share Bazar)", "sell",
       P=dict(days="exp_only", maxn=1, tx="15:25", leg_stop=1.0, lo=20.0, hi=40.0, put=33.0, cover=3.0),
       notes="Expiry day at 2:30 pm. Among the calls that cost Rs 20 to 40 the one with the most open contracts is sold, together with the put that costs nearest to Rs 33. Each is bought back at Rs 3, or when its price has doubled, else at 3:25 pm.",
       filled="No stop is given: the house rule for sold options (bought back when the price has doubled) stands in, because a sold option without one can lose without limit. The Rs 1 and Rs 3 purchases can be read as a hedge or as the buy-back; the buy-back is used. The strike is chosen by the trader's 'heavy call writing' within the taught price.")
def _(D, Q):
    m = T("14:30") - 1; v = []
    for K in D.strikes(m):
        c = P.prem(D, 1, K, m)
        if Q["lo"] <= c <= Q["hi"]: x = float(_oi(D, 1, K)[m]); v.append((x if x == x else 0.0, K))
    a = max(v)[1] if v else D.by_premium(1, m, 30.0); b = D.by_premium(-1, m, Q["put"])
    if a is None or b is None: return []
    c, p = P.prem(D, 1, a, m), P.prem(D, -1, b, m)
    return [legs_intent(m, [(1, a, -1), (-1, b, -1)], ltgt_pts=[max(c - Q["cover"], .5), max(p - Q["cover"], .5)], tag=f"call Rs {c:.0f}, put Rs {p:.0f}")]


@strat("V377", "Five-point data checklist, entry at the centre of the morning range (Nitin Murarka)", "buy",
       P=dict(maxn=2, t0="10:35", t1="14:45", tol=5.0),
       notes="From 10:30 five signs are read: rising against falling stocks; banks, IT and oil and gas all up; the most active calls up while the most active puts are down; the at-the-money call above and the put below yesterday's price; and NIFTY above the centre of its 9:15 to 10:30 range. When at least three point one way and at most one the other, the entry is a 5-minute candle that comes back to "
             "that centre and closes in the direction of the data: the at-the-money call, or the put when all is mirrored. The stop is the low (for puts the high) of the day so far, the target twice that distance. No trade when advances and declines are nearly equal or both at-the-money options are under yesterday's price.",
       filled="How many of the five must agree is not said ('most'): three, with at most one against. 'Nearly equal' is a ratio between 0.9 and 1.1. The whole market's breadth is replaced by the 50 NIFTY stocks. The target, the at-the-money strike, the 5-minute candle and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); hi, lo = P.first_range(D, 75); mid = (hi + lo) / 2; out = []
    for i in H.today("10:35", "14:45"):
        s = 1 if P.rejection(H, i, mid, 1, Q["tol"]) else -1 if P.rejection(H, i, mid, -1, Q["tol"]) else 0
        if not s: continue
        m = int(H.m[i]); up, dn = D.breadth(m); r = up / max(dn, .1); sec = _sec(D, m); t = [np.sign(sec.get(k, 0)) for k in ("bank", "it", "oil")]; K = D.atm(m); x, y = _pct(D, 1, K, m), _pct(D, -1, K, m)
        if .9 <= r <= 1.1 or x < 0 and y < 0: continue
        a, b = _active(D, m, 1), _active(D, m, -1); g = lambda u, w: 1 if u > 0 > w else -1 if u < 0 < w else 0
        v = [1 if r > 1 else -1, 1 if min(t) > 0 else -1 if max(t) < 0 else 0, g(a, b), g(x, y), s]; h, l = P.so_far(D, m); st = l - 1 if s > 0 else h + 1
        if v.count(s) >= 3 and v.count(-s) <= 1 and s * (D.Cf[m] - st) >= 5: out.append(I(D, s, m, st, rr=2, tag=f"{v.count(s)} of 5 signs"))
    return out


@strat("V380", "Expiry-day premium reclaims its low and goes on (Marketcrashguide2020; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", days="exp_only", maxn=2, t0="09:20", t1="14:45", ptgt=1.0),
       notes="Expiry day. After a gap up the call 150 points above and the put 50 points below yesterday's close are watched, after a gap down the put 150 points and the call 50 points below it. If the option opens under a marked low of its own chart, it must close back above it, pull back and go on (a close over the last red 5-minute candle's high) before it is bought. If that does not come, a false "
             "breakdown of the next level below is bought: under it, back above it, and a close over that candle's high. The put of a gap-up day may also be bought while it simply holds above its level. Stop under the low of the dip, target double the price, at most two trades.",
       filled="Taught on Sensex, which is not recorded: the distances of its strikes from the close are divided by 3.25, the size of Sensex against NIFTY. The marks were on the screen only: here they are the option's low, high and close of yesterday and its turning points, the one just above and the one just below the opening price. Stop and target were not spoken: the low of the dip and the 'doubled' of "
              "an earlier example.")
def _(D, Q):
    up = D.open >= D.PC; out = []
    for s, d in ((1, 150), (-1, -50)) if up else ((-1, -150), (1, -50)):
        K = D.atm(0, D.PC + d); H = P.opt_chart(D, s, K, 0, 5); idx = H.today("09:15", "14:45") if H is not None else []
        if not idx or H.off < 1: continue
        a, b = P.around(_levels(H, idx[0]), H.o[idx[0]])
        for lv, hold, pull in ((a, False, True), (b, up and s < 0, up and s < 0), (b, False, False)):
            if lv != lv or lv < 2: continue
            for i, w, low in _story(H, lv, idx, hold, pull):
                if H.m[i] >= 5 and H.c[i] - low >= .5: out.append(opt_intent(s, int(H.m[i]), K, 0, stop=max(low - .5, .05), tag=f"{'holds above' if w == 'hold' else 'back above'} Rs {lv:.0f}"))
    return sorted(out, key=lambda x: x["m"])


def _slow(D, i=None):
    H = P.hist(D, 120, 3); return H, H.ind("sma", 9), H.ind("sma", 30), H.ind("sma", 100)


def _slow_out(D, Q, pos, m):
    if m not in (119, 239, 359, 374): return None
    H, a, b, c = _slow(D); i = P.at(H, m); return "9 under 100" if i >= 0 and a[i] < c[i] else None


def _low_pcr(D, n):
    """the put-call ratio was under 0.8 at one of the last n closes"""
    for k in range(1, n + 1):
        d = ("pcr", E.NIFTY.dates[D.ix - k])
        if d not in _C: X = D.prev(k); _C[d] = _pcr(X, 374) if X is not None else NAN
        if _C[d] < .8: return True
    return False


@strat("V406", "Put-call ratio under 0.8, then averages on the 2-hour chart (Himanshu Arora)", "buy",
       P=dict(side="call", expiry="next", maxn=1, t0="11:00", t1="15:14", first=.025, last=.045, ago=10), manage=_slow_out,
       notes="A trade of days, calls only. When the put-call ratio of NIFTY's open interest was under 0.8 at one of the last ten closes, the trader waits for the 2-hour chart: once the 9 average stands above both the 30 and the 100 average, which it did not at the candle before, next week's at-the-money call is bought. Half is sold when NIFTY is 2.5% higher, the rest at 4.5%. "
             "Everything is sold when the 9 average falls under the 100, or at 3:15 pm of the expiry day. Such a signal comes only every few weeks or months, as the trader says.",
       filled="The kind of average is not said: simple ones are used. The exact signal and the instrument are not stated either: the crossing and next week's call are ours, and so are the ten days during which a low ratio counts. The ratio covers the 21 strikes around NIFTY of this week's options, as the whole chain is not recorded. The trader gives no stop: 'no worry while the 9 is above the 100'. "
              "The option expires within two weeks, while the trader's targets may take longer.")
def _(D, Q):
    H, a, b, c = _slow(D)
    for i in H.today("11:00", "15:14"):
        if i < 1 or not (a[i] > b[i] and a[i] > c[i]) or a[i - 1] > b[i - 1] and a[i - 1] > c[i - 1]: continue
        if _low_pcr(D, Q["ago"]): m = int(H.m[i]); x = float(D.Cf[m]); return [I(D, 1, m, tgt=x * (1 + Q["first"]), itgt2=x * (1 + Q["last"]), carry="expiry", tag="averages turn up")]
    return []


# ------------------------------------------------------------------------------------------------------ V409-1 .. V475
def _hours(D, s, t0, t1, off, tf=5):
    """an option's own chart for a longer watch: at every full hour the strike `off` steps out of the money (-1: one in) is picked anew -> [(strike, chart, today's candles in that hour)]"""
    a, end, out = T(t0) - 1, min(T(t1), D.upto), []
    while a <= end:
        K = D.atm(a) + s * 50 * off; H = P.opt_chart(D, s, K, 0, tf)
        if H is not None:
            idx = [i for i in range(H.off, H.off + H.n) if a < H.m[i] <= min(a + 60, end) and np.isfinite(H.c[i])]
            if out and out[-1][0] == K: out[-1][2].extend(idx)
            else: out.append((K, H, idx))
        a += 60
    return out


def _minutes(D, s, t0, t1, off, tf=5):
    """the same watch minute by minute: [(strike, chart, minutes)]"""
    a, end, out = T(t0) - 1, min(T(t1), D.upto), []
    while a <= end:
        K = D.atm(a) + s * 50 * off; H = P.opt_chart(D, s, K, 0, tf)
        if H is not None: out.append((K, H, range(a + 1, min(a + 60, end) + 1)))
        a += 60
    return out


@strat("V409-1", "Call against put reaction as a direction read (Nitin Murarka)", "buy",
       P=dict(maxn=2, t0="09:55", t1="14:45", move=25.0, weak=.25, react=.5),
       notes="The trader looks at how the options answer NIFTY. If NIFTY has risen at least 25 points in 30 minutes but the at-the-money call has gained less than a quarter of that, buyers do not follow. When then a red 5-minute candle comes and the at-the-money put gains at least half of what NIFTY loses in it, the put is bought. The mirror (NIFTY falls, the put does not follow, the call jumps on the first green "
             "candle) buys the call. The stop is beyond the extreme of those 30 minutes, 10 to 40 points away, the target twice the risk.",
       filled="The video only gives the thought, without numbers, entry or exit. The 25 points, the quarter (an at-the-money option normally gains about half) and the half are ours, and so are the candle, the stop, the target and two trades a day. The mirror is 'implied' by the trader, not spoken.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:55", "14:45"):
        m = int(H.m[i]); b, a = m - 5, m - 35; s = P.color(H, i)
        if not s or a < 0: continue
        up = -s * (D.Cf[b] - D.Cf[a]); fall = s * (D.Cf[m] - D.Cf[b]); K = D.atm(b)            # up: the move before, fall: this candle's move against it
        if up < Q["move"] or fall <= 0: continue
        if P.prem(D, -s, K, b) - P.prem(D, -s, K, a) < Q["weak"] * up and P.prem(D, s, K, m) - P.prem(D, s, K, b) >= Q["react"] * fall:
            x = np.nanmin(D.L[a:m + 1]) if s > 0 else np.nanmax(D.H[a:m + 1]); out.append(I(D, s, m, P.stop_by(D, s, m, float(x)), rr=2, tag="calls do not follow" if s < 0 else "puts do not follow"))
    return out


def _second(D, Q, pos, m):
    x, g = pos.x, pos.price(0, m) - pos.legs[0]["in"]
    if x.get("back") and g >= Q["first"]: return "second time 15 up"
    if g >= Q["first"]: x["up"] = 1
    elif x.get("up") and g <= .5: x["back"] = 1
    return None


@strat("V419-2", "Option bought again at its broken level (Learn With Mishan)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:30", t1="14:45", sl=10.0, tp=20.0, first=15.0, tol=.015), manage=_second,
       notes="On the 3-minute chart of the at-the-money call and put a level is marked when the option breaks its last high point. When the premium has gone at least 5 points further and then comes back to that level, a candle that touches it and closes green above it buys the option. Stop 10 points, target 20. If the option was 15 points up and fell back to cost, it is sold at the next +15. At most three trades a day.",
       filled="The trader's levels come from a paid indicator: the last turning point of the option's own chart that was broken stands in. Only a put was shown; the call is read on its own chart in the same way. The 3-minute chart is ours, and the strike (at the money) is picked anew every hour.")
def _(D, Q):
    out = []
    for s in (1, -1):
        for K, H, idx in _hours(D, s, "09:30", "14:45", 0, 3):
            lv = b = None; seen = set(idx)
            for i in range(H.off + 1, idx[-1] + 1 if idx else 0):
                x = P.bos(H, i, 1, 2) if H.c[i] > H.c[i - 1] else None
                if x is not None: lv, b = x, i; continue
                if lv is None or i - b < 2: continue
                if H.l[i] <= lv * (1 + Q["tol"]) and P.rejection(H, i, lv, 1, Q["tol"] * lv) and np.nanmax(H.h[b:i]) >= lv + 5:
                    if i in seen: out.append(opt_intent(s, int(H.m[i]), K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], tag=f"retest of Rs {lv:.0f}"))
                    lv = None
                elif H.c[i] < lv - Q["sl"]: lv = None
    return sorted(out, key=lambda x: x["m"])


@strat("V425", "Build-up filter: price against open interest on 5 minutes (Dhan Tamil)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", new=6),
       notes="Four things together buy the at-the-money put: NIFTY's 15-minute trend is down, the last high point on 5-minute candles is lower than the one before and at most half an hour old, the candle is red, and the open calls near the money have risen in these five minutes while the price fell (new sellers, a short build-up). The mirror with rising open puts buys the call. The stop is beyond that turning point, 10 to 40 points away, the target "
             "twice the risk. The trade ends early when a candle goes against it while those contracts are being closed (short covering).",
       filled="The trader reads the open interest of the NIFTY future, which is not recorded: the open calls (for a rise the open puts) of the five strikes near the money stand in. Stop, target and strike were not given and follow the house rules. How much the open interest must change was not said: any rise counts. The trend is the 15-minute 20 EMA.")
def _(D, Q):
    H = P.hist(D, 5); ex = {1: np.zeros(375, bool), -1: np.zeros(375, bool)}; out = []; idx = H.today("09:20", "15:14")
    for i in idx:
        m = int(H.m[i]); f = _flow(D, m, 5, 2)                                 # (calls, puts) in the last 5 minutes
        for s in (1, -1):
            g = f[1] if s > 0 else f[0]
            if P.color(H, i) == -s and g < 0: ex[s][m] = True
            if P.color(H, i) != s or not g > 0 or m > T("14:45") or P.trend(D, m) != s: continue
            L = P.last_swings(H, i, -s, 2, 2)
            if len(L) == 2 and s * (L[0][1] - L[1][1]) > 0 and i - L[0][0] <= Q["new"]: out.append(I(D, s, m, P.stop_by(D, s, m, L[0][1]), rr=2, sig=ex[s], tag="short build-up" if s < 0 else "long build-up"))
    return out


@strat("V427", "Next-day value-price plan on two options (Marketcrashguide2020)", "buy",
       P=dict(strike="sig", days="no_exp", maxn=2, t0="09:20", t1="14:45", ptgt=1.0, far=1.6, give=.8),
       notes="Not on expiry days. The call 150 points above and the put 150 points below yesterday's close are watched with the levels of their own charts. If an option opens under a level, it is bought when it has closed back above it and a 5-minute candle then closes above the high of the candle that came back. If it opens above its level, the trader waits for a red candle that holds above it and buys when that candle's high is passed. "
             "The trade ends when a 5-minute candle closes back under the level; after an opening far above it, already when it closes under 80% of the opening price. The target is double the price.",
       filled="The levels (106, 125 and 80 rupees) were read off that day's chart: here they are the option's high, low and close of yesterday and its turning points, the one just under and just over the opening price. The 80% is the trader's 190 after an opening above 240. No target was given; the doubling of the same trader's other plans is used. 'Far above' means at least 1.6 times the level. The plan was made for the start of a new weekly option, so expiry days are left out. Sensex is not recorded.")
def _(D, Q):
    out = []
    for s in (1, -1):
        K = D.atm(0, D.PC + s * 150); H = P.opt_chart(D, s, K, 0, 5); idx = H.today("09:15", "14:45") if H is not None else []
        if not idx or H.off < 1: continue
        o = float(H.o[idx[0]]); a, b = P.around(_levels(H, idx[0]), o)
        for lv, hold in ((b, True), (a, False)):
            if lv != lv or lv < 3: continue
            leave = max(Q["give"] * o, lv) if hold and o >= Q["far"] * lv else lv; ex = np.zeros(375, bool)
            for j in H.today("09:15", "15:14"): ex[int(H.m[j])] = H.c[j] < leave
            for i, w, low in _story(H, lv, idx, hold, hold):
                if H.m[i] >= 5 and H.c[i] > leave: out.append(opt_intent(s, int(H.m[i]), K, 0, sig=ex, tag=f"{'holds above' if w == 'hold' else 'back above'} Rs {lv:.0f}"))
    return sorted(out, key=lambda x: x["m"])


@strat("V434-1", "One side a day from the combined open interest (Nitin Murarka, SKT Podcast Hits)", "buy",
       P=dict(maxn=2, t0="10:00", t1="14:45", tol=.0005),
       notes="At 10:00 the open interest of two chains is put together: puts added since yesterday minus calls added. Above zero only calls are bought for the rest of the day, below zero only puts, never the other side. The entry is a 5-minute candle that comes back to NIFTY's day average and closes in the day's direction: the at-the-money option is bought. Stop beyond that candle, 10 to 40 points, target twice the risk. At most two trades.",
       filled="The combined figure of NIFTY, Sensex and Bank Nifty with its weights is the trader's own software; Sensex and Bank Nifty options are not recorded. This and next week's NIFTY chains (21 strikes each) stand in. The video gives no entry, stop or exit: the entry is the pullback to the average price that the same trader teaches elsewhere, 10:00 is the hour from which the trader trusts the data; the rest follows the house rules.")
def _(D, Q):
    m0 = T("10:00") - 1
    if D.upto < m0: return []
    a, b = _since(D, m0, 10), _since(D, m0, 10, 1); s = int(np.sign(a[1] + b[1] - a[0] - b[0])); H = P.hist(D, 5); L = _line(D, H)
    return [I(D, s, int(H.m[i]), P.stop_by(D, s, int(H.m[i]), H.l[i] if s > 0 else H.h[i]), rr=2, tag="only calls today" if s > 0 else "only puts today") for i in H.today("10:04", "14:45") if s and P.pullback(H, i, L, s, Q["tol"])]


def _implied(D, m, e=0):
    """NIFTY as this week's (e 1: next week's) options price it at minute m: strike + call - put, the middle one of five strikes"""
    a = D.atm(m); v = [K + P.prem(D, 1, K, m, e) - P.prem(D, -1, K, m, e) for K in range(a - 100, a + 101, 50)]; v = [x for x in v if x == x]; return float(np.median(v)) if v else NAN


@strat("V443", "Expiry-day last ten minutes, 3:20 entry (Nitin Murarka)", "buy",
       P=dict(strike="sig", days="exp_only", maxn=1, t0="15:20", t1="15:25", tx="15:29", pstop=.50, ptgt=2.0, want=25.0, most=30.0, least=8.0),
       notes="Expiry day, 3:20 to 3:25 pm. All signs must point one way: at least four of the five heavyweights (Reliance, HDFC Bank, ICICI Bank, Infosys, SBI) up on the day, NIFTY above yesterday's close at 3:15, the put-call ratio not below its value at 3:00, NIFTY as the options price it higher than at 3:15, and the call itself rising over the last three minutes. Then the call that costs nearest to Rs 25, never more than Rs 30, is bought; "
             "all signs down buys the put. Stop half the price, target three times the price, out at 3:29 pm.",
       filled="The exchange's closing-auction page (price change and order imbalance of the heavyweights) is not recorded: their change on the day and the level of NIFTY in the option prices stand in. The recorder ends at 3:30 pm, so the trade cannot run to 3:40. The momentum rule of the charts was not given: three minutes are ours. All signs agree only on about one expiry day in six.")
def _(D, Q):
    out = []; a, b = T("15:00") - 1, T("15:15") - 1
    for m in range(T("15:20") - 1, min(T("15:25"), D.upto) + 1):
        mv = D.moves(m); h = [np.sign(mv.get(n, 0.0)) for n in ("RELIANCE", "HDFCBANK", "ICICIBANK", "INFY", "SBIN")]; s = 1 if h.count(1) >= 4 else -1 if h.count(-1) >= 4 else 0
        if not s or s * (D.Cf[b] - D.PC) <= 0 or not s * (_pcr(D, m) - _pcr(D, a, a=D.atm(m))) >= 0 or not s * (_implied(D, m) - _implied(D, b)) > 0: continue
        K = D.by_premium(s, m, Q["want"], 0, Q["least"], Q["most"])
        if K is not None and P.prem(D, s, K, m) > P.prem(D, s, K, m - 3): out.append(opt_intent(s, m, K, 0, tag="all signs agree"))
    return out


@strat("V457-1", "Expiry-day call and put bought after 3 pm (Samriti Grover)", "buy",
       P=dict(days="exp_only", maxn=1, t0="15:00", t1="15:15", tx="15:29", pair=31.0, comb_tgt=3.0),
       notes="Expiry day, 3:00 to 3:15 pm: as soon as the at-the-money call and put together cost at most Rs 31, both are bought. There is no stop, the price paid is the risk. The pair is sold when it is worth four times its price, else at 3:29 pm.",
       filled="The example is Sensex, about Rs 100 for the pair: divided by 3.25, the size of Sensex against NIFTY, that is Rs 31. Four times is the trader's 'three to four times' and the 100 that became 400 to 500. The jump is hoped for in the closing auction after 3:30 pm, which is not recorded: this account must leave at 3:29. The choice by order imbalance is left out for the same reason.")
def _(D, Q):
    for m in range(T("15:00") - 1, min(T("15:15"), D.upto) + 1):
        K = D.atm(m); c, p = P.prem(D, 1, K, m), P.prem(D, -1, K, m)
        if m >= T("15:00") and c + p <= Q["pair"]: return [legs_intent(m, [(1, K, 1), (-1, K, 1)], tag=f"pair at Rs {c + p:.0f}")]
    return []


@strat("V459-2", "NIFTY at the call wall, India VIX decides: breakout or breakdown (Ganesh Sharma)", "buy",
       P=dict(maxn=2, t0="09:50", t1="14:45", near=15.0),
       notes="The resistance is the strike with the most open calls. When NIFTY has come within 15 points of it in the last half hour and India VIX was rising, a sharp move is expected. If a 5-minute candle closes above the strike while VIX falls, the breakout is taken as real and the at-the-money call is bought. If instead a candle closes under NIFTY's last low point while VIX is still rising, the put is bought. Stop back beyond the broken level, "
             "10 to 40 points, target twice the risk.",
       filled="The video gives the reading of VIX, not a trade: entry candle, stop, target and strike are ours. The put side is the 'breakdown' the trader names without a trigger; the last 5-minute low point is used. VIX is compared over 30 minutes for the rise and over 5 minutes at the breakout.")
def _(D, Q):
    H = P.hist(D, 5); out = []; v = D.vix
    for i in H.today("09:50", "14:45"):
        m = int(H.m[i]); K = _walls(D, m - 5)[0]
        if K is None or not v[m - 5] > v[m - 35 if m >= 35 else 0] or np.nanmax(H.h[max(i - 6, H.off):i]) < K - Q["near"]: continue
        if H.c[i] > K >= H.c[i - 1] and v[m] < v[m - 5]: out.append(I(D, 1, m, P.stop_by(D, 1, m, K), rr=2, tag=f"breakout over {K}, VIX falls")); continue
        lv = P.bos(H, i, -1, 2)
        if lv is not None and H.c[i] < K and v[m] > v[m - 5]: out.append(I(D, -1, m, P.stop_by(D, -1, m, lv), rr=2, tag=f"turned back at {K}, VIX rises"))
    return out


@strat("V474", "Expiry-day 10:00 entry at a premium of 100 to 130 (Telugu Trader Shyam; Bank Nifty rule on NIFTY)", "buy",
       P=dict(strike="p115", days="exp_only", maxn=1, pstop=.50, ptgt=.25),
       notes="Expiry day at 10:00: the option that costs about Rs 115 is bought, a call when NIFTY is above its 15-minute 20 EMA, a put when it is below. Stop 50% of the price, target 25%, else out at 3:15 pm. One trade.",
       filled="Only fragments of the video are readable: 10:00, expiry day, a premium of 100 to 130, a stop of 50% (30% was also said) and about 25% profit. The direction rule is missing: the 15-minute 20 EMA decides. It was taught on Bank Nifty's weekly options, which no longer exist: the same premium on NIFTY's weekly is used. That the options are bought, not sold, is our reading.")
def _(D, Q):
    m = T("10:00") - 1; s = P.view(D, m) if D.upto >= m else 0; return [I(D, s, m, tag="10:00, view up" if s > 0 else "10:00, view down")] if s else []


@strat("V475", "Future's premium against its fair value as a bias (Learning Markets With Manish)", "buy",
       P=dict(expiry="next", maxn=1, rate=.065, big=1.33, dear=60.0),
       notes="At 9:30 the synthetic future is worked out from next week's options (strike plus call minus put, the middle of five strikes) and compared with its fair premium: 6.5% a year for the days left. If the premium is at least a third above fair, the at-the-money call of next week is bought; if the future stands under NIFTY, the put. In between nothing is done, and no call is bought when the premium is more than 60 points above fair, because "
             "the options are too dear then. The stop is beyond the first 15 minutes' low (for puts the high), 10 to 40 points, the target twice the risk, out at 3:15 pm.",
       filled="The NIFTY future itself is not recorded; the trader names the synthetic one as giving the same reading. 'A third above fair' is the example of 160 against 121 points. The video calls it a bias only: the time, stop and target are ours. The put on a discount is only hinted at by the trader. Next week's option follows the advice to prefer longer options.")
def _(D, Q):
    m = T("09:30") - 1
    if D.upto < m: return []
    from datetime import date
    n = (date.fromisoformat(D.next) - date.fromisoformat(D.d)).days; c = float(D.Cf[m]); fair = c * Q["rate"] * n / 365; x = _implied(D, m, 1) - c
    s = 1 if Q["big"] * fair <= x <= fair + Q["dear"] else -1 if x < 0 else 0
    if not s: return []
    h, l = P.first_range(D, 15); return [I(D, s, m, P.stop_by(D, s, m, l if s > 0 else h), rr=2, tag=f"premium {x:.0f}, fair {fair:.0f}")]


# ------------------------------------------------------------------------------------------------------ V490-1 .. V587-3
def _cross_level(H, i, L=None):
    """the highest own level that candle i closes above and the candle before did not, None without one"""
    return max((x for x in (_levels(H, i - 1) if L is None else L) if H.c[i - 1] <= x < H.c[i]), default=None) if i > 0 else None


def _peer(D, s, K, m, tf=5):
    """the other side's chart of the strike as far in the money, and its last candle at minute m"""
    H = P.opt_chart(D, -s, K + s * 100, 0, tf); return (H, P.at(H, m)) if H is not None else (None, -1)


@strat("V490-1", "Premium breaks its level, the other option gives way (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", days="exp_only", maxn=4, t0="09:20", t1="11:30", vix_min=15.0, sl=14.0, t_1=17.0, t_2=41.0, run=15.0),
       notes="Expiry morning until 11:30, only when India VIX is at 15 or more. The call and the put one strike in the money are watched. When a 1-minute candle closes above a level of the option's own chart and holds there for one more minute, while the other option is at its low of the last half hour, the breaking option is bought. Stop 14 points. Half is sold 17 points up, the rest 41 points up; from 15 points of profit the stop goes to cost and follows. "
             "Each level is traded once, at most four trades.",
       filled="Taught on Sensex, which is not recorded: all points are divided by 3.25, the size of Sensex against NIFTY (stop 45, targets 55 and 135, cost after 50). The levels were judged by eye: here they are the option's high, low and close of yesterday and its 5-minute turning points. Three ticks became one minute. 'High VIX' has one figure in the video, 15: with VIX lower, as in mid-December 2026 (about 14), "
              "this account does not trade.")
def _(D, Q):
    out = []; used = set()
    for s in (1, -1):
        for K, H, ms in _minutes(D, s, "09:20", "11:30", -1):
            o, z = D.opt(s, K, 0), D.opt(-s, K + s * 100, 0)
            if o is None or z is None: continue
            c, w = o["cf"], z["cf"]
            for m in ms:
                if m < 6 or not c[m - 2] < min(c[m - 1], c[m]) or not w[m] <= np.nanmin(w[max(m - 30, 0):m + 1]) * 1.02: continue
                lv = max((x for x in _levels(H, P.at(H, m - 1)) if c[m - 2] <= x < min(c[m - 1], c[m])), default=None)
                if lv is None or any(k == K and abs(x - lv) <= .04 * lv for k, x in used): continue
                used.add((K, lv)); p = float(c[m]); out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["t_1"], ptgt2=p + Q["t_2"], trail_pts=(Q["run"], Q["run"]), tag=f"holds above Rs {lv:.0f}"))
    return sorted(out, key=lambda x: x["m"])


@strat("V490-2", "Dips bought at the bottom of the option's range (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=3, t0="09:45", t1="14:45", sl=11.0, n=8, part=.25),
       notes="On the 15-minute chart of the at-the-money call and put the range of the last two hours is taken, as long as its low has held for at least half an hour. Each time the premium falls into the lowest quarter of that range without breaking it, the option is bought. The stop is 11 points, the target the top of the range. Once the low breaks there is no further trade until a new range has formed. At most three trades a day.",
       filled="Taught with one Sensex call (range 350 to 450, bought at 370 to 380, stop 30 to 40 points): the points are divided by 3.25, the size of Sensex against NIFTY, and the range is measured afresh each day over eight 15-minute candles. The top must be at least 11 points away. The put is read on its own chart in the same way. The strike, picked anew every hour, and the times are ours.")
def _(D, Q):
    out = []
    for s in (1, -1):
        done = set()
        for K, H, ms in _minutes(D, s, "09:45", "14:45", 0, 15):
            c = D.opt(s, K, 0)["cf"]
            for m in ms:
                j = P.at(H, m - 1); a = j - Q["n"] + 1
                if a < 0 or (K, j) in done: continue
                lo, hi = float(np.nanmin(H.l[a:j + 1])), float(np.nanmax(H.h[a:j + 1])); edge = lo + Q["part"] * (hi - lo)
                if c[m] <= lo: done.add((K, j)); continue                      # broken: nothing more in this candle
                if lo == np.nanmin(H.l[j - 1:j + 1]): continue                 # the low is fresh
                if c[m] <= edge < c[m - 1] and hi - c[m] >= Q["sl"]: done.add((K, j)); out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], tgt=hi, tag=f"range Rs {lo:.0f} to {hi:.0f}"))
    return sorted(out, key=lambda x: x["m"])


def _capped(low, c, most, least=3.0):
    """a stop under a low of the premium, at least `least` and at most `most` points away"""
    return max(min(max(low - .5, c - most), c - least), .05)


@strat("V490-3", "A premium breakout counts only if the other option breaks down (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", days="exp_only", maxn=3, t0="09:20", t1="14:45", sl=14.0),
       notes="On expiry day the call and the put one strike in the money are watched together on 5-minute candles. When the put closes above its last high point and the call has already closed under its last low point, the put is bought with a stop of 14 points. When the put breaks out but the call still stands above its low, it is taken for a trap: then the call is bought on this dip, with the stop under its low (at most 14 points). Calls and puts are treated alike; "
             "if both break upwards, nothing is done. Target twice the risk, at most three trades.",
       filled="Taught on Sensex: the example's stop of 45 points is divided by 3.25, the size of Sensex against NIFTY. The video gives no target; 'three ticks' of holding became a 5-minute close. The turning points have two candles on each side. The call breakout with the roles exchanged is our mirror. The strike is picked anew every hour.")
def _(D, Q):
    out = []
    for s in (1, -1):
        for K, H, idx in _hours(D, s, "09:20", "14:45", -1):
            for i in idx:
                if P.bos(H, i, 1, 2) is None: continue
                m = int(H.m[i]); X, j = _peer(D, s, K, m)
                if X is None or j < X.off + 1: continue
                a, b = P.last_swings(X, j, -1, 1, 2), P.last_swings(X, j, 1, 1, 2); y = float(X.c[j])
                if not a or not b or y > b[0][1]: continue
                if y < a[0][1]: out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=2 * Q["sl"], tag="the other option broke down"))
                else: st = _capped(a[0][1], y, Q["sl"]); out.append(opt_intent(-s, m, K + s * 100, 0, stop=st, tgt=y + 2 * (y - st), tag="trap: other side bought"))
    return sorted(out, key=lambda x: x["m"])


@strat("V490-7", "Late expiry-day bounce from the premium's own support (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", days="exp_only", maxn=2, t0="14:00", t1="15:05", tx="15:25", sl=15.0, t_1=31.0, t_2=43.0, tol=.03),
       notes="Expiry day, 2:00 to 3:05 pm. The call and the put one strike in the money are watched on 5-minute candles. When a premium falls back to an earlier level of its own chart and a candle closes green above it, five lots are bought. The stop is 15 points. Three lots (60%) are sold 31 points up, two lots 43 points up; what is left goes at 3:25 pm.",
       filled="Taught on Sensex: the points are divided by 3.25, the size of Sensex against NIFTY (stop 50, first 100, then 140). The zones were drawn by hand: here they are the option's high, low and close of yesterday and its turning points. The entry candle is ours. After the first 100 points the trader trails without saying how: the second target stands in. The times follow the stream (about 2:55 pm for the call, 2:50 to 3:25 for the put).")
def _(D, Q):
    out = []
    for s in (1, -1):
        for K, H, idx in _hours(D, s, "14:00", "15:05", -1):
            for i in idx:
                dn = P.around(_levels(H, i - 1), H.c[i])[1]
                if dn == dn and dn >= 5 and P.rejection(H, i, dn, 1, Q["tol"] * dn): out.append(legs_intent(int(H.m[i]), [(s, K, 1, 0, 3), (s, K, 1, 0, 2)], lstop_pts=[Q["sl"]] * 2, ltgt_pts=[Q["t_1"], Q["t_2"]], tag=f"support Rs {dn:.0f}"))
    return sorted(out, key=lambda x: x["m"])


def _own_vwap(H, i, tol=.01):
    """candle i of an option's chart comes back to its volume-weighted average price of the day and closes green above it"""
    return P.pullback(H, i, H.ind("vwap"), 1, tol)


def _data503(D, m):
    """price action aside: puts against calls added (above 1.5 / under 0.67), breadth, banks with oil and gas: +1 / -1 when all three agree"""
    k = ("s17d503", m)
    if k not in D._oc:
        r = _ratio(_since(D, m, 5)); up, dn = D.breadth(m); sec = _sec(D, m); v = {1 if r > 1.5 else -1 if r < 1 / 1.5 else 0, int(np.sign(up - dn)), int(np.sign(sec.get("bank", 0) + sec.get("oil", 0)))}
        D._oc[k] = v.pop() if len(v) == 1 else 0
    return D._oc[k]


def _no_move(D, Q, pos, m): return "no movement in an hour" if pos.m0 >= 0 and m - pos.m0 >= Q["wait"] and pos.price(0, m) < pos.legs[0]["in"] * (1 + Q["moved"]) and not pos.x.get("ok") else pos.x.update(ok=1) if pos.m0 >= 0 and m - pos.m0 >= Q["wait"] else None


@strat("V503-1", "Five-point checklist, dip to the option's VWAP (Nitin Murarka)", "buy",
       P=dict(strike="sig", maxn=2, t0="10:30", t1="15:10", tx="15:25", pstop=.20, ptgt=.32, wait=60, moved=.05), manage=_no_move,
       notes="From 10:30 to 3:10 pm the data must agree: more than 1.5 puts added for each call, more NIFTY stocks up than down, banks with oil and gas up, and NIFTY's 5-minute turning points not falling. Then the call one strike out of the money is bought when it dips to its own volume-weighted average price and a 5-minute candle closes green above it; the mirror buys the put. With one day or less to expiry, next week's option is taken. Stop 20%, target 32%; after an hour with "
             "less than 5% gain the trade is closed, and also when the data turn round. At most two trades a day.",
       filled="No profit figure was stated: 32% is the example (bought at 72, target 95). The put-call limit for puts (0.67) is the mirror of 1.5; for breadth and sectors a plain majority of the 50 NIFTY stocks counts. The second lot that may be added lower is left out, as the trader says 'can'. The strike is the middle of 'at the money to two strikes out'. 'Has not moved' as less than 5% is ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; e = 1 if D.dte <= 1 else 0
    ex = {s: np.zeros(375, bool) for s in (1, -1)}
    for q in range(T("10:45") - 1, min(T("15:25"), D.upto) + 1, 15):
        x = _data503(D, q)
        if x: ex[-x][q] = True
    for i in H.today("10:30", "15:10"):
        m = int(H.m[i])
        for s in (1, -1):
            K = D.atm(m) + 50 * s; O = P.opt_chart(D, s, K, e, 5)
            if O is not None and _own_vwap(O, i - H.off + O.off) and P.structure(H, i) != -s and _data503(D, m) == s: out.append(opt_intent(s, m, K, e, sig=ex[s], tag="dip to the option's VWAP"))
    return out


@strat("V543-1", "Put falls back to an old support after a gap down, expiry day (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", side="put", days="exp_only", maxn=2, t0="09:20", t1="14:45", sl=12.0, t_1=22.0, t_2=50.0, tol=.03, ran=1.15),
       notes="Expiry day after a gap down, puts only. The put one strike in the money jumps early and is too dear; the trader waits until it has come back to an old support on its own 5-minute chart, and buys when a candle touches it, leaves a lower wick and closes green above it. Where NIFTY has a falling trend line, it must have come back to that line in the last half hour. The stop is 12 points. Half is sold 22 points up; the stop of the rest then goes to cost and follows, "
             "with 50 points as the last target.",
       filled="Taught on Sensex: the points are divided by 3.25, the size of Sensex against NIFTY (stop 40, first target 70, last about 165). The support was an old zone drawn by hand: here the put's high, low and close of yesterday and its turning points. 'Too dear before' means the put has been at least 15% above that level today. The wick must be at least a quarter of the candle. Two trades (one re-entry) are allowed.")
def _(D, Q):
    if P.gap_kind(D) >= 0: return []
    N = P.hist(D, 5); out = []
    for K, H, idx in _hours(D, -1, "09:20", "14:45", -1):
        for i in idx:
            dn = P.around(_levels(H, i - 1), H.c[i])[1]
            if dn != dn or not P.rejection(H, i, dn, 1, Q["tol"] * dn) or min(H.o[i], H.c[i]) - H.l[i] < .25 * P.rng(H, i) or np.nanmax(H.h[H.off:i + 1]) < Q["ran"] * dn: continue
            m = int(H.m[i]); j = P.at(N, m); t = P.trendline(N, j, 1, 3, rise=False)
            if t is not None and np.nanmax(N.h[max(j - 5, 0):j + 1]) < (t[0] - 2 * abs(t[1])) * .9996: continue
            c = float(H.c[i]); out.append(opt_intent(-1, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["t_1"], ptgt2=c + Q["t_2"], trail_pts=(Q["t_1"], Q["t_1"]), tag=f"support Rs {dn:.0f}"))
    return out


@strat("V543-3", "Premium holds above its day high, NIFTY breaks too (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", days="exp_only", maxn=3, t0="10:30", t1="14:55", most=17.0, t_1=30.0, keep=15.0),
       notes="Expiry day, 10:30 to 2:55 pm. The option one strike in the money is bought when two 1-minute candles in a row have closed above its high of the day so far, NIFTY has passed its own last 5-minute turning point in the same direction, and the other option has fallen under its last low point. The stop is under the low of the last five minutes; if that is more than 17 points away the trade is skipped. Half is sold 30 points up, the rest follows with a stop 15 points under the best price. "
             "At most three trades.",
       filled="Taught on Sensex: the points are divided by 3.25, the size of Sensex against NIFTY (stop at most 55, first target 90 to 100, trail 50). The premium levels were named live: the day's high, one of the levels the trader names, makes the rule general. Three ticks or seconds of holding became two 1-minute closes. The trend line on the premium is left out.")
def _(D, Q):
    N = P.hist(D, 5); out = []
    for s in (1, -1):
        for K, H, ms in _minutes(D, s, "10:30", "14:55", -1):
            o = D.opt(s, K, 0); c, l = o["cf"], np.fmin(E.ffill(o["l"]), o["cf"]); top = np.fmax.accumulate(np.nan_to_num(o["h"]))
            for m in ms:
                if not (c[m - 2] <= top[m - 2] < min(c[m - 1], c[m])): continue
                L = P.last_swings(N, P.at(N, m), s, 1, 2); X, j = _peer(D, s, K, m)
                if not L or s * (D.Cf[m] - L[0][1]) <= 0 or X is None: continue
                a = P.last_swings(X, j, -1, 1, 2); low = float(np.nanmin(l[m - 4:m + 1])) - .5
                if a and P.prem(D, -s, K + s * 100, m) < a[0][1] and c[m] - low <= Q["most"]: out.append(opt_intent(s, m, K, 0, stop=max(min(low, c[m] - 3), .05), tgt=float(c[m]) + Q["t_1"], ptgt2=None, trail_pts=(Q["t_1"], Q["keep"]), tag="above the day's high"))
    return sorted(out, key=lambda x: x["m"])


@strat("V546", "Checklist, at-the-money option near its VWAP, three exits (Nitin Murarka)", "buy",
       P=dict(maxn=2, t0="10:15", t1="14:45", under=2.0),
       notes="Four signs are read: open puts against open calls (above or under 1), rising against falling stocks, banks with oil and gas, and NIFTY against yesterday's close. When at least three point up, the at-the-money call is bought as it comes back to its own volume-weighted average price and a 5-minute candle closes green above it; three down buys the put in the same way. The stop is 2 rupees under the option's low of the day and is not moved. Of four lots two are sold when the gain equals the "
             "risk, one at 1.5 times and one at twice the risk.",
       filled="'Sentiment' has no definition: NIFTY against yesterday's close stands in. The whole market's breadth is replaced by the 50 NIFTY stocks. The start at 10:15, the 5-minute chart and two trades a day come from the trader's similar method or are ours; the put side is the mirror. Lots by the size of the stop are not used: every trade has four lots so that the three exits are possible.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("10:15", "14:45"):
        m = int(H.m[i]); K = D.atm(m)
        for s in (1, -1):
            O = P.opt_chart(D, s, K, 0, 5)
            if O is None or not _own_vwap(O, i - H.off + O.off): continue
            up, dn = D.breadth(m); sec = _sec(D, m); r = _pcr(D, m); v = [np.sign(r - 1) if r == r else 0, np.sign(up - dn), np.sign(sec.get("bank", 0) + sec.get("oil", 0)), np.sign(D.Cf[m] - D.PC)]
            if v.count(s) < 3: continue
            o = D.opt(s, K, 0); c = float(o["cf"][m]); st = max(float(np.nanmin(o["l"][:m + 1])) - Q["under"], .05); r = c - st
            out.append(legs_intent(m, [(s, K, 1, 0, 2), (s, K, 1, 0, 1), (s, K, 1, 0, 1)], lstops=[st] * 3, ltgt_pts=[r, 1.5 * r, 2 * r], tag=f"{v.count(s)} of 4 signs"))
    return out


@strat("V563-1", "Heavy open interest at a strike turns the price (Dhan Malayalam)", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", big=1.5, near=5.0, down=92.0, up=55.0),
       notes="On 5-minute candles: when NIFTY touches a strike at which the open calls are at least 1.5 times the open puts and closes red under it, the at-the-money put is bought with a target of 92 NIFTY points. When it touches a strike with at least 1.5 times as many open puts and closes green above it, the call is bought with a target of 55 points. The trade is left as soon as NIFTY is 10 points past the strike. On the expiry day and the day before nothing is bought when a strike that is "
             "heavy on the other side lies within 50 points ahead.",
       filled="'Clearly larger' has no figure: 1.5 times is ours. The targets are the middle of 90 to 95 and of 50 to 60 points. The candle that touches and turns back, the 10 points past the strike, the at-the-money option, the times and two trades a day are ours. The premium check on five timeframes was only announced and is left out.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    def heavy(K, m): c, p = float(_oi(D, 1, K)[m]), float(_oi(D, -1, K)[m]); return -1 if c >= Q["big"] * p else 1 if p >= Q["big"] * c else 0
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); a = D.atm(m); c = float(D.Cf[m])
        for s, K in ((s, K) for s in (-1, 1) for K in (a - 50, a, a + 50)):
            if not P.rejection(H, i, K, s, Q["near"]) or heavy(K, m) != s: continue
            if D.dte <= 1 and any(heavy(k, m) == -s and 0 < s * (k - c) <= 50 for k in range(a - 100, a + 101, 50)): continue
            out.append(I(D, s, m, P.stop_by(D, s, m, K - s * 9), pts=Q["up"] if s > 0 else Q["down"], tag=f"heavy {'puts' if s > 0 else 'calls'} at {K}")); break
    return out


@strat("V587-1", "Premium break on a trending expiry day, half out early (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", days="exp_only", maxn=3, t0="09:25", t1="14:45", sl=15.0, t_1=14.0, t_2=54.0),
       notes="Expiry day. After a gap down with NIFTY still under yesterday's close, only puts: the put one strike in the money is bought when a 5-minute candle closes above a level of its own chart or above its high of the day. The stop is 15 points. Half is sold 14 points up; the stop of the rest goes to cost and follows 14 points behind, with 54 points as the last target. The same level is not bought twice. After a gap up with NIFTY above yesterday's close the call is played in the same way.",
       filled="Taught on Sensex: the points are divided by 3.25, the size of Sensex against NIFTY (stop 50; 540 and 670 from an entry at 495). The levels were drawn by hand: here the option's high, low and close of yesterday, its turning points and the day's high. The resistance zone of that day became yesterday's close. The entry just before the break, called riskier by the trader, is not played. Only puts are shown; the call is our mirror. Three trades a day are ours.")
def _(D, Q):
    s = P.gap_kind(D); out = []; used = set()
    if not s: return out
    for K, H, idx in _hours(D, s, "09:25", "14:45", -1):
        for i in idx:
            m = int(H.m[i])
            if s * (D.Cf[m] - D.PC) <= 0 or i <= H.off: continue
            lv = _cross_level(H, i, _levels(H, i - 1) + [float(np.nanmax(H.h[H.off:i]))])
            if lv is None or any(k == K and abs(x - lv) <= .04 * lv for k, x in used): continue
            used.add((K, lv)); out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["t_1"], ptgt2=float(H.c[i]) + Q["t_2"], trail_pts=(Q["t_1"], Q["t_1"]), tag=f"above Rs {lv:.0f}"))
    return out


@strat("V587-2", "The day's strong option bought back at its support (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=3, t0="10:30", t1="14:45", sl=12.0, tp=31.0, big=1.4, tol=.03),
       notes="From 10:30. The option that has made the big move of the morning (its high at least 40% above its opening price) while the other one is under its opening price is watched at the money. When it falls back to a support on its own 5-minute chart and a candle closes green above it, it is bought. The stop is 12 points, the target 31. Once it has been 12 points up the stop goes to cost and follows, so that a stalling trade leaves without a loss. At most three trades.",
       filled="Taught with Sensex puts: the points are divided by 3.25, the size of Sensex against NIFTY (stop 40, target 100). The support zones were drawn by hand: here the option's high, low and close of yesterday and its turning points. The 40% for 'a big move' is ours. Only puts were shown; calls on a rising day are read in the same way. 'Exit at cost if it stalls' is the stop at cost. The strike is picked anew every hour.")
def _(D, Q):
    out = []
    for s in (1, -1):
        for K, H, idx in _hours(D, s, "10:30", "14:45", 0):
            z = D.opt(-s, K, 0); oo = H.o[H.off] if H.n else NAN
            if z is None or not oo > 0: continue
            f = np.flatnonzero(np.isfinite(z["o"])); z0 = float(z["o"][f[0]]) if len(f) else NAN
            for i in idx:
                m = int(H.m[i])
                if P.color(H, i) < 0 or i <= H.off or not z["cf"][m] < z0 or np.nanmax(H.h[H.off:i]) < Q["big"] * oo: continue
                dn = P.around(_levels(H, i - 1), H.c[i])[1]
                if dn == dn and P.rejection(H, i, dn, 1, Q["tol"] * dn):
                    out.append(opt_intent(s, m, K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"], trail_pts=(Q["sl"], Q["sl"]), tag=f"support Rs {dn:.0f}"))
    return sorted(out, key=lambda x: x["m"])


@strat("V587-3", "One option breaks down, the other does not follow: buy that one cheaper (Hitesh Nanwani; Sensex rule on NIFTY)", "buy",
       P=dict(strike="sig", maxn=3, t0="12:30", t1="14:45", most=17.0, wait=30),
       notes="Afternoon, 12:30 to 2:45 pm. When the put closes under its last low point on 5-minute candles while the call has not passed its own last high point, no put is bought: it would be a trap. The trader waits, and buys the at-the-money call within the next half hour as soon as it is a little cheaper than at that moment. The stop is under the call's last low point (at most 17 points), the target twice the risk. The same is done with the roles of call and put exchanged. At most three trades.",
       filled="Taught live on Sensex without stop, target or a rule for the price: the trader bought at 387 to 390 after waiting and would have liked 360. 'A little cheaper' is at least 1% under the price of that moment; after half an hour the idea is dropped. The limit of 17 points is 55 Sensex points divided by 3.25. The exchange of the roles, the target and the strike (picked anew every hour) are ours.")
def _(D, Q):
    out = []; end = min(T("14:45"), D.upto)
    for s in (1, -1):                                                         # s: the side that may be bought; the other one breaks down
        for K, X, idx in _hours(D, -s, "12:30", "14:45", 0):
            H = P.opt_chart(D, s, K, 0, 5)
            if H is None: continue
            c = D.opt(s, K, 0)["cf"]
            for i in idx:
                if P.bos(X, i, -1, 2) is None: continue
                m0 = int(X.m[i]); j = P.at(H, m0); a, b = P.last_swings(H, j, 1, 1, 2), P.last_swings(H, j, -1, 1, 2)
                if not a or not b or H.c[j] > a[0][1]: continue
                m = next((m for m in range(m0 + 1, min(m0 + Q["wait"], end) + 1) if c[m] <= .99 * c[m0]), None)
                if m is None: continue
                y = float(c[m]); st = _capped(b[0][1], y, Q["most"]); out.append(opt_intent(s, m, K, 0, stop=st, tgt=y + 2 * (y - st), tag="the other side is a trap"))
    return sorted(out, key=lambda x: x["m"])
