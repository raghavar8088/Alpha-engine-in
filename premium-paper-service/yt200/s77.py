"""R1-063 R1-068 R1-075 R1-078-2 R1-085 R1-094 R1-098 R1-106-1 R1-109: open against yesterday with the trend, a Fibonacci pullback on the premium chart, a liquidity
sweep into an order block, the outer pivots, call and put contests, a marked candle, open interest at a support, a big candle off a level, a gap trap at VWAP."""
import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, skip, T, I, opt_intent, sig_from, pivots, vwap_arr, NAN


# ------------------------------------------------------------------------------------------------------------- R1-063
def _keep_half(D, s, m, ref, r):
    """bool [375]: NIFTY comes back through half of its best move since minute m, once that move was twice the risk r"""
    f, g = (D.H, D.L) if s > 0 else (D.L, D.H); q = np.arange(375); up = np.where((q > m) & np.isfinite(f), s * (f - ref), -np.inf)
    best = np.concatenate([[-np.inf], np.maximum.accumulate(up)[:-1]])
    with np.errstate(invalid="ignore"): return (best >= 2 * r) & (s * (g - ref) <= .5 * best)


@strat("R1-063", "Open against yesterday with the 15-minute trend, one switch when it turns", "buy",
       P=dict(maxn=2, at="09:20", last="14:45", n=20),
       notes="At 9:20 two things are compared: did NIFTY open above or below yesterday's close, and does the trend point the same way. The trend is NIFTY's last finished 15-minute "
             "candle against its 20 EMA. Both up: the ATM call is bought; both down: the ATM put; if they disagree there is no trade that day. A fixed stop is set at once, just "
             "beyond the first five minutes' low (high for the put), 10 to 40 NIFTY points away. When NIFTY has moved in favour by as much as that risk, the stop goes to the entry, and "
             "from twice the risk on it keeps half of the best move so far. There is no fixed target: the trade is left when a 15-minute candle closes on the other side of the 20 EMA. "
             "At that turn, once a day and until 14:45, the other side is bought with the same kind of stop. Everything is closed at 15:15.",
       filled="The video advertises an automatic system and keeps its settings to itself. Not told, and ours: the measure of the trend (15-minute candles against their 20 EMA), what "
              "'yesterday' means (its close), the size of the first stop, how the stop moves up in profit, and the strike and expiry (ATM of this week). The 9:20 entry is that of the "
              "trader's example day, a trade that was held until the trend turned. The switch is played once a day, also when the first trade was stopped out before the turn.")
def _(D, Q):
    m0 = T(Q["at"]) - 1
    if not np.isfinite(D.Cf[m0]) or not D.gap == D.gap or D.open == D.PC: return []
    s = 1 if D.open > D.PC else -1
    if P.view(D, m0) != s: return []
    H = P.hist(D, 15, 6); e = H.ind("ema", Q["n"]); hi, lo = P.first_range(D, 5)
    with np.errstate(invalid="ignore"): turn = {z: sig_from(D, 15, z * (H.c - e)[H.off:] < 0) for z in (1, -1)}
    def one(z, m, lv, tag):
        c = float(D.Cf[m]); st = P.stop_by(D, z, m, lv); return I(D, z, m, st, ibe=1.0, sig=turn[z] | _keep_half(D, z, m, c, abs(c - st)), tag=tag)
    out = [one(s, m0, lo if s > 0 else hi, "open and trend agree")]
    for i in H.today("09:20", Q["last"]):
        if s * (H.c[i] - e[i]) < 0: out.append(one(-s, int(H.m[i]), H.h[i] if s > 0 else H.l[i], "the trend has turned")); break
    return out


# ------------------------------------------------------------------------------------------------------------- R1-068
def _plans(o, h, l, c, s, z):
    """the pullback plan as it stands before each candle: a list of (start of the move, its far end, void) or None. s 1: from the day's low up to the highest
    price after it; s -1: from the day's high down to the lowest price after it. void: a close beyond the share z of the move since the far end was made"""
    lo, hi, cc = (l, h, c) if s > 0 else (-h, -l, -c); out = []; a = b = NAN; ia = ib = -1; void = False
    for j, (x, y, w) in enumerate(zip(lo.tolist(), hi.tolist(), cc.tolist())):
        out.append((s * a, s * b, void) if ib > ia >= 0 else None)
        if not w == w: continue
        if ia < 0 or x < a: a, b, ia, ib, void = x, y, j, j, False
        elif y > b: b, ib, void = y, j, False
        if ib > ia and w < b - z * (b - a): void = True
    return out


@strat("R1-068", "Fibonacci pullback on the option's own 3-minute chart, 20% and 40% targets", "buy",
       P=dict(strike="sig", maxn=3, t_from="09:20", last="14:45", z1=.5, z2=.618, leg=.20, tp1=.20, tp2=.40),
       notes="On the 3-minute chart of the ATM call and of the ATM put: the day's lowest premium and the highest one after it are marked. When the premium has risen by at least 20% "
             "between them and then gives back 50% to 61.8% of that rise, a candle that dips into this zone, closes green and still above its lower edge is bought. NIFTY must back it: for "
             "a call it is still above the 61.8% line of its own move up from the day's low, for a put below that line of its move down from the day's high. The stop lies "
             "just under the zone or that candle's low, whichever is lower. Half is sold at 20% profit, half at 40%. A close under the zone ends the setup until a new high is made; after a "
             "winning trade the day is over, at most three trades a day, entries from 9:20 to 14:45.",
       filled="The zone, stop and target come from the firm's own Fibonacci tool and are only shown on the screen. In its place: the 50% to 61.8% pullback, a stop 0.5 rupees beyond the zone "
              "or the candle, and the trader's own booking on NIFTY, half at 20% and the rest at 40%. Ours too: the rise of at least 20% (the first target), the green candle as the sign "
              "of the turn, the hours, three trades a day and this week's expiry. The strike is the one at NIFTY's price at that minute, as in the examples. An option candle on this "
              "desk is made of one recorded price a minute. The video shows it on Bank Nifty and Sensex as well: here only NIFTY is traded, and percentages need no scaling.")
def _(D, Q):
    B = D.bars(3); out = []; ch = {}; z1, z2 = Q["z1"], Q["z2"]; N = {s: _plans(B.o, B.h, B.l, B.c, s, z2) for s in (1, -1)}
    for j in range(3, B.n):
        m = int(B.e[j])
        if m > T(Q["last"]) or m > D.upto: break
        if m < T(Q["t_from"]) or not np.isfinite(B.c[j]): continue
        K = D.atm(m)
        for s in (1, -1):
            q = N[s][j]
            if q is None or not s * (B.c[j] - P.fib(q[0], q[1], z2)) > 0: continue
            if (s, K) not in ch: O = P.opt_chart(D, s, K, 0, 3, 0); ch[s, K] = None if O is None else (O, _plans(O.o, O.h, O.l, O.c, 1, z2))
            if ch[s, K] is None: continue
            O, R = ch[s, K]; p = R[j]
            if p is None or p[2] or p[1] < p[0] * (1 + Q["leg"]) or not O.c[j] > max(P.fib(p[0], p[1], z2), O.o[j]) or not O.l[j] <= P.fib(p[0], p[1], z1): continue
            c = float(O.c[j]); st = min(float(O.l[j]), P.fib(p[0], p[1], z2)) - .5
            if st > .05: out.append(opt_intent(s, m, K, 0, stop=st, tgt=c * (1 + Q["tp1"]), ptgt2=c * (1 + Q["tp2"]), max_wins=1, tag="pullback of the premium"))
    return out


# ------------------------------------------------------------------------------------------------------------- R1-075
def _blocks(H, s):
    """the order blocks the video accepts: the last opposite candle (body at least half of it) before a move with a strong candle that broke the structure
    -> [(low, high, index of the break, index of the first touch since)]"""
    k = ("s77ob", s)
    if k not in H._c:
        out = []
        for q in range(16, len(H.c)):
            if not np.isfinite(H.c[q]) or P.bos(H, q, s, 2) is None: continue
            j = next((x for x in range(q - 1, max(q - 12, 0), -1) if P.color(H, x) == -s), None)
            if j is None or P.body(H, j) < .5 * P.rng(H, j) or not any(P.strong(H, x) == s for x in range(j + 1, q + 1)): continue
            lo, hi = float(H.l[j]), float(H.h[j])
            with np.errstate(invalid="ignore"): f = np.flatnonzero(H.l[q + 1:] <= hi if s > 0 else H.h[q + 1:] >= lo)
            out.append((lo, hi, q, q + 1 + int(f[0]) if len(f) else 10 ** 9))
        H._c[k] = out
    return H._c[k]


@strat("R1-075", "Liquidity sweep into a fresh order block, 5-minute with 1-minute confirmation", "buy",
       P=dict(maxn=3, t_from="09:20", last="14:45", buf=7.5, wait=3, look=225),
       notes="On 5-minute NIFTY candles: a candle trades below the last swing low, where stops lie, and closes back above it, while it stands in an order block that the "
             "price has just reached for the first time (at most three candles ago). The order block is the last red candle, at least half of it body, before a strong move up that broke the structure. Then a confirmation is awaited for "
             "at most three more candles: a finished 5-minute reversal candle (pin bar, engulfing, morning star) or a 1-minute close above the last 1-minute swing high. At the first of the two the "
             "ATM call is bought. The stop lies 7.5 NIFTY points under the sweep candle's low; half is booked at 1.5 times the risk, half at 3 times. Everything mirrored above the price buys the "
             "put. At most three trades a day, and none after two losses; entries from 9:20 to 14:45.",
       filled="The video names no option: the ATM option is bought, this week's expiry. The levels are drawn by hand there: here a swing point is above (below) the two candles on each side, the order block "
              "may be up to three days old, and a strong candle has at least 60% body and an average length. The fake breakout the trader also wants to see is the same candle: it breaks the old "
              "low and closes back inside. The stop's margin is said as 5 to 10 points: 7.5. Of the targets offered (the next liquidity, 1:2, or half at 1:1.5 and the rest at 1:3) the trader's own "
              "suggestion is played. The three candles of waiting and the hours are ours. The 1% risk rule is left out: every trade is one fixed size.")
def _(D, Q):
    H = P.hist(D, 5); H1 = P.hist(D, 1, 1); out = []; w = Q["wait"]
    for j in H.today("09:20", Q["last"]):
        for s in (1, -1):
            if P.sweep(H, j, s, 2) is None: continue
            x = H.l[j] if s > 0 else H.h[j]
            if not any(j - Q["look"] <= q < j and j - 3 <= t <= j and s * (H.c[j] - (lo if s > 0 else hi)) > 0 and s * (x - (hi if s > 0 else lo)) <= 0 for lo, hi, q, t in _blocks(H, s)): continue
            for m in range(int(H.m[j]), min(int(H.m[j]) + 5 * w, T(Q["last"])) + 1):
                if m > int(H.m[j]) and s * ((D.L[m] if s > 0 else D.H[m]) - x) < 0: break         # the swept low goes: the setup is void
                i = j + (m - int(H.m[j])) // 5; five = (m - int(H.m[j])) % 5 == 0 and i < len(H.c) and np.isfinite(H.c[i]) and P.reversal(H, i) == s
                i1 = H1.off + m; one = m > int(H.m[j]) and i1 < len(H1.c) and np.isfinite(H1.c[i1]) and P.bos(H1, i1, s, 2) is not None
                if five or one:
                    st = float(x - s * Q["buf"]); c = float(D.Cf[m])
                    if s * (c - st) > 0: out.append(I(D, s, m, st, rr=1.5, itgt2=c + 3 * (c - st), max_losses=2, tag="sweep into the order block, " + ("5-minute candle" if five else "1-minute turn")))
                    break
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------------- R1-078-2
@strat("R1-078-2", "Reversal at the outer daily pivots, target the pivot line", "buy",
       P=dict(maxn=2, t_from="09:20", last="14:45"),
       notes="The daily pivot points come from yesterday's high, low and close. When a 5-minute NIFTY candle touches S1 or S2 and closes green back above it, the line has held as support and the ATM "
             "call is bought. When a candle comes under R2 or R1 and closes red below it, also after a gap-up open above that line, the ATM put is bought. The stop lies beyond the line and "
             "the candle, 10 to 40 NIFTY points away; the target is the pivot line in the middle, and there is no trade when that is nearer than the stop. Each line is used once a day, at most two "
             "trades a day from 9:20 to 14:45, out at 15:15.",
       filled="The video names no option: the ATM option is bought, this week's expiry. These turns are shown in four examples without a stop: the stop is ours, and so are the 5-minute chart and the "
              "candle that closes back as the sign of the turn. The target is that of the two S2 examples, a move back to the pivot; for the put it is mirrored. The video shows S1 and S2 for "
              "the buy and only R2, after a gap up, for the short: a turn at R1, and at R2 without a gap, is the mirror. The price must come to the line from the pivot's side, or have opened "
              "beyond it and come back. Two trades a day and the hours are ours.")
def _(D, Q):
    pv = pivots(D); H = P.hist(D, 5); out = []; used = set()
    if not np.isfinite(pv["P"]) or not np.isfinite(D.open): return []
    for i in H.today(Q["t_from"], Q["last"]):
        for s, n in ((1, "S1"), (1, "S2"), (-1, "R1"), (-1, "R2")):
            lv = pv[n]
            if n in used or not P.rejection(H, i, lv, s) or not (s * (H.c[i - 1] - lv) > 0 or s * (D.open - lv) < 0): continue
            m = int(H.m[i]); st = P.stop_by(D, s, m, min(lv, H.l[i]) if s > 0 else max(lv, H.h[i])); used.add(n)
            if s * (pv["P"] - D.Cf[m]) >= abs(D.Cf[m] - st): out.append(I(D, s, m, st, tgt=pv["P"], tag=f"turn at {n}"))
    return out


# ------------------------------------------------------------------------------------------------------------- R1-085
def _hlc(o):
    """(high, low, last price) of an option's session, NaN without prices"""
    if o is None or not np.isfinite(o["c"]).any(): return NAN, NAN, NAN
    return float(np.nanmax(o["h"])), float(np.nanmin(o["l"])), E.last_val(o["c"], 374)


@strat("R1-085", "Call and put premiums against each other's levels, next strike pair after", "buy",
       P=dict(strike="sig", maxn=2, t_from="09:20", last="14:45", run=200.0),
       notes="Two contracts are set against each other: the call of the hundred just below yesterday's NIFTY close and the put of the hundred just above it. Their crossing level is the "
             "middle of the two closing premiums of yesterday. At the end of a 5-minute candle the call has won when it is above the crossing level and the put below it, the call is above the "
             "put's high of yesterday and of today, the put is below the call's low of today, and NIFTY is above yesterday's low: that call is bought. The put wins when it is above the level "
             "and the call below it, the put is above the call's low of yesterday and its high of today, the call is below the put's low of today, and NIFTY is below yesterday's high. The "
             "target is NIFTY at the strike plus the winning call's low of the day (strike minus the put's low), the stop lies beyond the candle, 10 to 40 NIFTY points away. A second trade can "
             "come from the next pair, call and put of the next hundred in that direction. No calls once NIFTY is 200 points above its low of the day, no puts 200 points under its high.",
       filled="How the trader works out the crossing level is kept back (it is posted in a private group): here the middle of yesterday's two closing premiums stands in; for the pair in the "
              "video that gives 156 against the trader's 148. No stop is given: the house stop beyond the 5-minute candle is used; the chart time is not stated either. The put side is only "
              "told in part ('the put is weak while it is under the call's low of yesterday'); the rest mirrors the call. A target that NIFTY has already reached means no trade. Left out: the later "
              "pairs, whose levels are only named, and the remark that a trade could reach 1:3 or 1:10. Expiry this week, two trades a day from 9:20 to 14:45, out at 15:15.")
def _(D, Q):
    if not np.isfinite(D.PC): return []
    a, b = int(np.floor(D.PC / 100)) * 100, int(np.ceil(D.PC / 100)) * 100; H = P.hist(D, 5); out = []
    for Kc, Kp, only in ((a, b, 0), (b, b, 1), (a, a, -1)):
        if only and a == b: continue
        c, p = D.opt(1, Kc, 0), D.opt(-1, Kp, 0)
        if c is None or p is None: continue
        ch, cl, cc = _hlc(D.opt_prev(1, Kc, 0)); ph, pl, pc = _hlc(D.opt_prev(-1, Kp, 0)); x = (cc + pc) / 2
        if not x == x: continue
        for i in H.today(Q["t_from"], Q["last"]):
            m, m0 = int(H.m[i]), int(H.t0[i]); u, w = float(c["cf"][m]), float(p["cf"][m]); s = 1 if u > x > w else -1 if w > x > u else 0
            if not s or (only and s != only) or not np.isfinite(c["h"][:m0]).any() or not np.isfinite(p["h"][:m0]).any(): continue
            win, lose, was = (u, w, ph) if s > 0 else (w, u, cl); o, r = (c, p) if s > 0 else (p, c)
            if not (win > was and win > np.nanmax(r["h"][:m0]) and lose < np.nanmin(o["l"][:m0]) and (D.Cf[m] > D.PL if s > 0 else D.Cf[m] < D.PH)): continue
            hi, lo = P.so_far(D, m); K = Kc if s > 0 else Kp; tg = K + s * float(np.nanmin(o["l"][:m + 1]))
            if (D.Cf[m] - lo if s > 0 else hi - D.Cf[m]) >= Q["run"] or s * (tg - D.Cf[m]) < 5: continue
            out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), tgt=tg, K=K, e=0, tag=f"{'call' if s > 0 else 'put'} wins {Kc} CE / {Kp} PE")); break
    return sorted(out, key=lambda z: z["m"])


# ------------------------------------------------------------------------------------------------------------- R1-094
@strat("R1-094", "Range of a marked 5-minute candle, break by a candle with 90% buyers or sellers", "buy",
       P=dict(maxn=3, at="09:35", last="14:45", wide=40.0, share=.90),
       notes="On 5-minute NIFTY candles: the high and low of the 9:35 candle are marked. A later candle that is less than 40 points long, closes above this range and shows at least 90% buyers is the "
             "signal candle: when NIFTY then trades above its high, the ATM call is bought. The mirror, a close below the range with at least 90% sellers and a break of that candle's low, buys "
             "the ATM put. If the 9:35 candle itself is under 40 points with 90% on one side, the break of its own high or low is enough. The stop is the other end of the signal candle. Half is booked at "
             "1:1; the rest is held with a trailing stop that moves under the low (over the high) of every later candle that again shows 90% on the trade's side. Nothing new after 14:45, at "
             "most three trades a day, and none after a winning one.",
       filled="The presenter posts the time of the important candle a day ahead and keeps back how it is found. 9:35 is used every day: it is the time the video names most often (its examples run from "
              "9:25 to 9:50). The buyer and seller shares come from an open TradingView indicator that splits a candle by where it closes between its low and its high; the same share is worked out "
              "here from NIFTY's own candle: closing in the top tenth is 90% buyers. How to trail is not said: the rule above follows the remark that new 90% candles are the reason to stay. The order "
              "waits until the candle's other end is broken or a new signal candle appears; a break that has run to 1:1 within its minute is not chased. Three trades are the upper end of the trader's two or three. ATM is one of the two strikes allowed; "
              "this week's expiry. Left out: the tip about the day after both ends of the first 15 minutes were broken.")
def _(D, Q):
    B = D.bars(5); j0 = T(Q["at"]) // 5; out = []
    if j0 >= B.n or not np.isfinite(B.c[j0]): return []
    with np.errstate(invalid="ignore", divide="ignore"): r = B.h - B.l; x = np.where(r > 0, (B.c - B.l) / r, .5)
    full = np.where(x >= Q["share"], 1, np.where(x <= 1 - Q["share"], -1, 0)); hi, lo = B.h[j0], B.l[j0]; last = T(Q["last"]); side = np.zeros(B.n, int)
    for j in range(j0, B.n):
        if full[j] and r[j] < Q["wide"] and (j == j0 or (B.c[j] > hi if full[j] > 0 else B.c[j] < lo)): side[j] = full[j]
    for j in np.flatnonzero(side):
        s, e = int(side[j]), int(B.e[j]); nxt = np.flatnonzero(side[j + 1:]); end = min(int(B.e[j + 1 + nxt[0]]) if len(nxt) else 374, last)
        top, bot = (float(B.h[j]), float(B.l[j])) if s > 0 else (float(B.l[j]), float(B.h[j])); q = None
        for m in range(e + 1, end + 1):
            if s * ((D.H[m] if s > 0 else D.L[m]) - top) > 0: q = m; break
            if s * ((D.L[m] if s > 0 else D.H[m]) - bot) < 0: break
        tg = top + s * abs(top - bot)
        if q is None or s * (tg - D.Cf[q]) < 2: continue
        sig = np.zeros(375, bool); lv = None; hit = False                                        # the rest: the trailing stop once 1:1 was reached
        for m in range(q + 1, 375):
            f, g = (D.H[m], D.L[m]) if s > 0 else (D.L[m], D.H[m])
            if hit and lv is not None and s * (g - lv) <= 0: sig[m] = True
            if s * (f - tg) >= 0: hit = True
            if (m + 1) % 5 == 0 and full[m // 5] == s: z = float(B.l[m // 5] if s > 0 else B.h[m // 5]); lv = z if lv is None else max(lv, z) if s > 0 else min(lv, z)
        out.append(I(D, s, q, bot, tgt=tg, ref=top, itgt2=None, sig=sig, max_wins=1, tag="marked candle itself" if j == j0 else "break after a 90% candle"))
    return out


# ------------------------------------------------------------------------------------------------------------- R1-098
def _levels(D, m):
    """supports and resistances known at minute m without today's own open and first minutes (they change with the quarter-hour and the round hundred)"""
    k = ("s77sr", (m + 1) // 15, round(float(D.Cf[m]) / 100))
    if k not in D._oc: D._oc[k] = P.sr(D, m, own=False)
    return D._oc[k]


def _build(D, m, s):
    """long (s 1) / short (s -1) build-up at the end of minute m, read from the options: over ATM +-3 strikes more puts than calls were opened (for a short
    build-up more calls than puts), since the open during the first 45 minutes, then over the last 30"""
    k = ("s77oi", m)
    if k not in D._oc: D._oc[k] = P.oi_flow(D, m, None if m < 45 else 30)
    c, p = D._oc[k]; return p > c and p > 0 if s > 0 else c > p and c > 0


def _pcr(D, m):
    k = ("s77pcr", m)
    if k not in D._oc: D._oc[k] = P.pcr(D, m)
    return D._oc[k]


@strat("R1-098", "Open interest build-up with a reversal off support, reward checked first", "buy",
       P=dict(maxn=2, t_from="09:29", last="14:45", tail=.3, near=.3, pcr=1.5),
       notes="From the end of the first 15 minutes on, 5-minute NIFTY candles: when buyers are building up positions and a green candle turns at a support, with a long lower tail and its close near "
             "the high, the ATM call is bought. The build-up is read from this week's options: more puts than calls opened around the money since the open, after 10:00 in the last half hour. The "
             "stop lies under the lowest point of the turn, 10 to 40 NIFTY points away, the target is the next resistance; if that is nearer than the stop, the trade is not taken. It "
             "is left early when, at a quarter-hour, the build-up has gone on for half an hour and NIFTY has still not risen, and in profit when the put-call ratio climbs above 1.5. The mirror at a resistance with "
             "more calls opened buys the ATM put. At most two trades a day until 14:45, out at 15:15.",
       filled="The video names no option: the ATM option is bought, this week's expiry. It reads the build-up from a broker's screen for NIFTY futures; that is not recorded here, so the open interest "
              "of the options from three strikes under to three over the money stands in, without a size for the 'huge quantity'. Support and resistance are not explained: yesterday's high, "
              "low and close, 15-minute turning points of the last days and round hundreds, like the 17,600 and 17,700 of the example. A long tail is at least 30% of the candle, 'near the "
              "high' is within 30% of it; the trader points at two such candles, one is enough here. Only the buy is shown, but the trader also looks for half an hour of short "
              "build-up: the put side mirrors it (put-call ratio under 0.67). Chart time, hours and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today(Q["t_from"], Q["last"]):
        r = P.rng(H, i); s = P.color(H, i)
        if not s or not r > 0 or ((H.o[i] - H.l[i] if s > 0 else H.h[i] - H.o[i]) < Q["tail"] * r) or (H.h[i] - H.c[i] if s > 0 else H.c[i] - H.l[i]) > Q["near"] * r: continue
        m = int(H.m[i]); L = _levels(D, m); c = float(D.Cf[m]); x = float(min(H.l[i - 1:i + 1]) if s > 0 else max(H.h[i - 1:i + 1]))
        if not any(P.rejection(H, i, lv, s) or (s * (x - lv) <= 0 and s * (min(H.c[i - 1], H.o[i]) - lv if s > 0 else max(H.c[i - 1], H.o[i]) - lv) > 0) for lv in L) or not _build(D, m, s): continue
        st = P.stop_by(D, s, m, x); up, dn = P.around(L, c, 1.0); tg = up if s > 0 else dn
        if not s * (tg - c) >= abs(c - st): continue                                         # reward smaller than the risk
        ex = np.zeros(375, bool)
        for q in range(29, min(D.upto, 359) + 1, 15):
            if q <= m: continue
            if q >= m + 30 and s * (D.Cf[q] - D.Cf[q - 30]) <= 0 and _build(D, q, s): ex[q] = True
            if s * (D.Cf[q] - c) > 0 and (_pcr(D, q) > Q["pcr"] >= _pcr(D, q - 15) if s > 0 else _pcr(D, q) < 1 / Q["pcr"] <= _pcr(D, q - 15)): ex[q] = True
        out.append(I(D, s, m, st, tgt=tg, sig=ex, tag="build-up and a turn at the level"))
    return out


# ------------------------------------------------------------------------------------------------------------- R1-106-1
@strat("R1-106-1", "Sudden big candle off support after small candles, held to resistance", "buy",
       P=dict(maxn=2, t_from="09:20", last="14:45", small=1.0, big=1.5, tol=.0006),
       notes="5-minute NIFTY with supports and resistances marked first. When at least two small candles sit on a support and then a sudden big green candle leaves it, the ATM call is "
             "bought at that candle's close and held to the next resistance that is at least as far away as the stop. A big candle that has already run into a resistance is not bought. The stop is the "
             "big candle's low. The call "
             "is sold earlier when a red candle closes below the low of the last green candle, or when three small candles in a row show that the move has stopped. The mirror, small candles under "
             "a resistance and then a big red candle, buys the ATM put. At most two trades a day, entries from 9:20 to 14:45, out at 15:15.",
       filled="Levels and candle sizes are judged by eye in the video, and the chart time is not stated: here 5 minutes; the levels are yesterday's high, low and close, 15-minute turning points of "
              "the last days and round hundreds. A small candle is shorter than the average of the last 14, a big one at least 1.5 times as long as it with 60% body; the "
              "small ones must come within 0.06% of the level, and a big candle that comes as near to the next one has run into it. Leaving on small candles is the "
              "trader's word, the number of three is ours. The put side is not taught for this set-up: it mirrors the call. Low volume in the small candles is not checked. ATM is the trader's word; "
              "this week's expiry, hours and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); a = H.off; n = H.n; out = []; r = H.h - H.l; av = np.array([H.atr(i - 1) for i in range(a, a + n)])
    with np.errstate(invalid="ignore"): sm = r[a:] < Q["small"] * av
    ex = {s: np.zeros(375, bool) for s in (1, -1)}; lg = lr = NAN
    for j in range(n):
        i = a + j
        if not np.isfinite(H.c[i]): continue
        if H.c[i] < H.o[i] and H.c[i] < lg: ex[1][int(H.m[i])] = True
        if H.c[i] > H.o[i] and H.c[i] > lr: ex[-1][int(H.m[i])] = True
        if H.c[i] > H.o[i]: lg = float(H.l[i])
        if H.c[i] < H.o[i]: lr = float(H.h[i])
    for i in H.today(Q["t_from"], Q["last"]):
        j = i - a; s = P.strong(H, i, .6, Q["big"])
        if not s or j < 2 or not (sm[j - 1] and sm[j - 2]): continue
        m = int(H.m[i]); c = float(H.c[i]); L = _levels(D, m); z = Q["tol"] * c; st = float(H.l[i] if s > 0 else H.h[i])
        x = float(min(H.l[i - 2:i])) if s > 0 else float(max(H.h[i - 2:i])); w = H.c[i - 2:i]
        if not any(abs(x - lv) <= z and (s * (w - lv) > -z / 3).all() for lv in L): continue
        far = float(H.h[i] if s > 0 else H.l[i]); up, dn = P.around(L, c, 1.0)
        if s * ((up if s > 0 else dn) - far) <= z: continue                                      # it has run into the next level
        up, dn = P.around(L, c, abs(c - st)); tg = up if s > 0 else dn; g = ex[s].copy()
        for k in range(j + 3, n):
            if sm[k] and sm[k - 1] and sm[k - 2]: g[int(H.m[a + k])] = True
        out.append(I(D, s, m, st, tgt=tg, sig=g, tag="big candle off the level"))
    return out


# ------------------------------------------------------------------------------------------------------------- R1-109
def _trap(X, pc, wick):
    """a gap trap in a day's first hour: -1 gap up, big upper wick, close below the day's average price; 1 the mirror; 0 none. X: the day's minutes [375, 4]"""
    x = X[:60]; f = np.flatnonzero(np.isfinite(x[:, 3]))
    if len(f) < 50 or not np.isfinite(pc): return 0
    o, h, l, c = float(x[f[0], 0]), float(np.nanmax(x[:, 1])), float(np.nanmin(x[:, 2])), float(x[f[-1], 3]); g = 100 * (o - pc) / pc; s = -1 if g > .15 else 1 if g < -.15 else 0
    w = h - max(o, c) if s < 0 else min(o, c) - l; return s if s and w >= wick * (h - l) and s * (c - float(np.nanmean(x[:, 1:]))) > 0 else 0


@strat("R1-109", "Gap trap in the first hour, entry at VWAP after 10:15 on 10-minute candles", "buy",
       P=dict(strike="otm1", maxn=2, t_from="10:16", last="14:45", wick=.3, tol=.0006, least=15.0),
       notes="NIFTY gaps up, its first hourly candle leaves a big upper wick and closes below VWAP: the buyers of the open are trapped. After 10:15 the price is awaited at VWAP on 10-minute "
             "candles: one that comes back to it and closes below it buys the put one strike out of the money. The same is tried once more on the next day when NIFTY again stands below VWAP at "
             "10:15. The stop is two 10-minute candles in a row that close above VWAP; that also ends the setup. Half is sold at the first daily pivot level below, half at the next one, whatever is "
             "left at 15:15. The mirror after a gap down, with a big lower wick and a close above VWAP, buys the call. At most two trades a day, entries until 14:45.",
       filled="Taught on single shares with monthly options; only NIFTY options are recorded, so it runs on NIFTY's own chart with this week's expiry. The basket of five or six shares and the rule "
              "not to use a month's options after the 18th fall away. NIFTY has no volume: VWAP is its average price of the day. How big the gap and the wick must be is not said: here more than 0.15% "
              "and at least 30% of the hourly candle; 'at VWAP' is within 0.06% of it. The stop is said twice, first as one close above VWAP, then as two 10-minute closes: the second, fuller wording is "
              "played. Pivots are the classic daily ones, the first at least 15 points away. Only the put trade is explained; as the trader also gives targets for the bullish case, the call "
              "mirrors it. They also accept the option's own premium at its VWAP: here NIFTY's price decides. Two trades a day and the last entry are ours. It is a rare trade: a few a month.")
def _(D, Q):
    if D.upto < 59 or not np.isfinite(D.Cf[59]): return []
    vw = vwap_arr(D); s = _trap(np.stack([D.O, D.H, D.L, D.C], 1), D.PC, Q["wick"]); out = []
    if not s: s = _trap(D.prev_minutes(1), D.daily(2)[3], Q["wick"]); s = s if s * (D.Cf[59] - vw[59]) > 0 else 0
    if not s: return []
    H = P.hist(D, 10); v = np.full(len(H.c), np.nan); v[H.off:] = vw[H.m[H.off:]]
    with np.errstate(invalid="ignore"): w = s * (H.c - v)[H.off:] < 0
    two = w & np.concatenate([[False], w[:-1]]); ex = sig_from(D, 10, two); lv = [x for k, x in pivots(D).items() if k not in ("BC", "TC")]
    for i in H.today(Q["t_from"], Q["last"]):
        if two[i - H.off] and H.t0[i] >= 70: break                                               # two closes on the other side since 10:15: the trap is over
        if s * (H.c[i] - v[i]) <= 0 or s * ((H.l[i] if s > 0 else H.h[i]) - v[i]) > Q["tol"] * v[i]: continue
        m = int(H.m[i]); c = float(D.Cf[m]); g = sorted((x for x in lv if s * (x - c) >= Q["least"]), key=lambda x: s * x)
        out.append(I(D, s, m, tgt=g[0] if g else None, itgt2=g[1] if len(g) > 1 else None, sig=ex, tag="back at VWAP after the gap trap"))
    return out
