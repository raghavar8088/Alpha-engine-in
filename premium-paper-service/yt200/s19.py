"""Coder 19: R2-016 (open-interest walls read at 9:30), R2-018-1 to -3 (one trader's three entries on the same market data), R2-035-2 (call and put
together before big news), R2-037 (order block midline with the 1-hour structure), R2-040 (narrow range breakout)."""
import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, legs_intent, vwap_arr, NAN


# ------------------------------------------------------------------------------------------------------ R2-016
def _oi(D, m, s, a, b):
    """open contracts of the strikes a .. b steps out of the money (s 1: calls above, -1: puts below), near to far: [(strike, contracts)]"""
    k = D.atm(m); L = [(k + s * 50 * j, P.oi_at(D, s, k + s * 50 * j, m)) for j in range(a, b + 1)]; return [x for x in L if x[1] > 0]


def _walls(D, m, s, share):
    """(heavy strikes near to far, how many of the first five are heavy, the biggest one's contracts); the last entry is the next one beyond them"""
    L = _oi(D, m, s, 1, 5)
    if not L: return None
    top = max(v for _, v in L); lv = [K for K, v in L if v >= share * top]; n = len(lv); far = [x for x in _oi(D, m, s, 2, 10) if s * (x[0] - lv[-1]) > 0]
    return lv + ([max(far, key=lambda x: x[1])[0]] if far else []), n, top


@strat("R2-016", "9:30 open-interest walls: retest or breakout to the next heavy strike", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", share=2 / 3, more=1.25, early=45.0, tol=.0005),
       notes="At 9:30 the open contracts of the five strikes out of the money on each side are read once; the at-the-money strike is ignored. The heavy call strikes are resistance, the heavy put strikes "
             "support. Three trades come from them, on 5-minute NIFTY candles. The ride: if one side's biggest strike holds clearly more contracts than the other's, the market is expected to go there and the option "
             "of that side is bought at 9:30. The retest: a candle reaches a wall without closing beyond it and its low then breaks: buy the put (at a support, its high breaks: the call). The breakout: a "
             "candle closes beyond the wall: buy in that direction. The target is always the next heavy strike, left 45 points early. When three strikes on both sides are about equally heavy the day is taken "
             "as sideways and only the retests are played.",
       filled="Taught on Bank Nifty: leaving 100 points before the strike there is 45 points on NIFTY. The trader only says 'a small stop or the recent stop': here it is beyond the signal candle or the turning "
              "point, 10 to 40 NIFTY points away. An entry is only shown for the put (the green candle at the resistance, when its low breaks); the call at a support is its mirror. 'Heavy' is not given in numbers: a strike with at "
              "least two thirds of the contracts of the side's biggest one; 'clearly more': by a quarter. The next heavy strike must be at least 1 x the risk away, else the one after it is the target. If nothing heavy "
              "is left among the five strikes, the biggest one up to the tenth is used (the trader's rule for longer holds). Not stated and ours: the ATM option of this week, 5-minute candles, two trades a day, out at 3:15 pm.")
def _(D, Q):
    m0 = T("09:30") - 1
    if D.upto < m0: return []
    W = {s: _walls(D, m0, s, Q["share"]) for s in (1, -1)}
    if None in W.values(): return []
    H = P.hist(D, 5); out = []; calm = W[1][1] >= 3 and W[-1][1] >= 3

    def add(s, m, level, tag):
        st = P.stop_by(D, s, m, level); c = float(D.Cf[m]); g = next((K - s * Q["early"] for K in W[s][0] if s * (K - s * Q["early"] - c) >= abs(c - st)), None)
        if g is not None: out.append(I(D, s, m, st, tgt=g, tag=tag))
    a, b = W[1][2], W[-1][2]; s = 1 if a >= Q["more"] * b else -1 if b >= Q["more"] * a else 0
    if s and not calm: hi, lo = P.so_far(D, m0); add(s, m0, lo if s > 0 else hi, "ride to the heavier wall")
    for s in (1, -1):                                                         # s 1: the call walls above, -1: the put walls below
        L = list(W[s][0]); t, ext = None, NAN                                 # t: the last candle that reached the wall L[0]
        for q in range(m0 + 1, min(D.upto, T("14:45")) + 1):
            if not np.isfinite(D.C[q]): continue
            if t is not None:
                ext = max(ext, D.H[q]) if s > 0 else min(ext, D.L[q])
                if (D.L[q] < H.l[t] if s > 0 else D.H[q] > H.h[t]): add(-s, q, ext, f"turn at the {L[0]} wall"); t = None
            if q % 5 != 4: continue
            i = H.off + q // 5; c = H.c[i]
            if s * (c - L[0]) > 0:
                if not calm: add(s, q, H.l[i] if s > 0 else H.h[i], f"{L[0]} wall broken")
                L = [K for K in L if s * (c - K) <= 0]; t = None
                if not L: break
            elif (H.h[i] >= L[0] * (1 - Q["tol"]) if s > 0 else H.l[i] <= L[0] * (1 + Q["tol"])):
                ext = (H.h[i] if s > 0 else H.l[i]) if t is None else ext; t = i
            elif t is not None and i - t > 3: t = None
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-018: the same data, three places to enter
TOP = ("HDFCBANK", "ICICIBANK", "RELIANCE", "INFY", "BHARTIARTL", "LT", "ITC", "TCS", "AXISBANK", "SBIN")


def _chain(D, m):
    """this week's open contracts ten strikes each side of the money at minute m: {1: [(contracts, strike)] of the calls, -1: of the puts}"""
    t = D._oc.setdefault("r18oi", {}); a = D.atm(m); out = {1: [], -1: []}
    for s in (1, -1):
        for K in range(a - 500, a + 501, 50):
            if (s, K) not in t: o = D.opt(s, K, 0); t[s, K] = None if o is None else E.ffill(o["oi"])
            x = t[s, K]
            if x is not None and x[m] == x[m]: out[s].append((float(x[m]), K))
    return out


def _data(D, m):
    """1: more open puts than calls, and most of the NIFTY 50 shares and of the ten heaviest are up; -1: all the other way round; else 0"""
    k = ("r18", m)
    if k not in D._oc:
        mv = D.moves(m); up, dn = D.breadth(m); a, b = sum(mv.get(n, 0) > 0 for n in TOP), sum(mv.get(n, 0) < 0 for n in TOP)
        s = 1 if up > dn and a > b else -1 if up < dn and a < b else 0
        if s: x = _chain(D, m); s = s if s * (sum(v for v, _ in x[-1]) - sum(v for v, _ in x[1])) > 0 else 0          # the put-call ratio against 1
        D._oc[k] = s
    return D._oc[k]


def _side(D, q):
    """the side the data has chosen since 11:00: its last clear reading at the end of a 10-minute candle, kept until it turns to the other side"""
    for m in [q] + list(range(q - (q + 1) % 10, T("11:00") - 1, -10)) + [T("11:00") - 1]:
        v = _data(D, m)
        if v: return v
    return 0


def _turns(D, s, lv, tol=0.0, end=NAN, t0="11:00", t1="14:45"):
    """what the trader waits for at a level (lv [375]: its price at every minute) on 10-minute candles: a candle comes down to it (s 1; s -1: up to
    it), which is no entry yet. The turn is confirmed when the next candle closes in the trade's colour on the right side of the level, or as soon
    as the high (low) of the last touching candle is broken. end: past this price the level has failed. -> [(minute, turning point)]"""
    H = P.hist(D, 10); a = T(t0); out = []; t = f = None; ext = x = NAN
    for q in range(a - 20, min(D.upto, T(t1)) + 1):
        if not np.isfinite(D.C[q]): continue
        if t is not None:
            ext = min(ext, D.L[q]) if s > 0 else max(ext, D.H[q])
            if s * (ext - end) < 0: return out
            if (D.H[q] > H.h[t] if s > 0 else D.L[q] < H.l[t]) and s * (D.C[q] - x) > 0:
                if q >= a: out.append((q, float(ext)))
                t = None
        if q % 10 != 9: continue
        i = H.off + q // 10; v = lv[q]
        if t is not None and i == t + 1 and P.color(H, i) == s and s * (H.c[i] - x) > 0:
            if q >= a: out.append((q, float(ext)))
            t = None
        elif np.isfinite(v) and (H.l[i] <= v * (1 + tol) if s > 0 else H.h[i] >= v * (1 - tol)) and (t is not None or s * (H.c[i - 1] - v) > 0):
            if t is None: f, ext = i, (H.l[i] if s > 0 else H.h[i])
            t, x = i, v
            if s * (ext - end) < 0: return out
        if t is not None and i - f >= 6: t = None                             # an hour without a turn: the level did not hold
    return out


def _order(D, s, q, ext, tag, V):
    """the order all three entries share: strike by India VIX, half out at 1:1.5, the rest trailed, out when the data has changed sides"""
    k = ("r18x", s)
    if k not in D._oc:
        g = np.zeros(375, bool)
        for m in range(T("11:00") + 4, min(D.upto, 374) + 1, 10): g[m] = s * (D.Cf[m] - V[m]) < 0 and _data(D, m) == -s
        D._oc[k] = g
    st = P.stop_by(D, s, q, ext); r = abs(float(D.Cf[q]) - st); v = D.vix[q]; n = 0 if not v >= 15 else 1 if v <= 25 else 2
    return I(D, s, q, st, rr=1.5, itgt2=None, itrail=(1.5 * r, r), K=D.atm(q) + s * 50 * n, sig=D._oc[k], tag=tag)


_EXIT = ("The stop is never put in numbers; on the chart the trader points at the turning candle, so it lies just beyond the turning point, 10 to 40 NIFTY points away. In the one trade shown with prices an "
         "option bought at 65 to 70 had its stop at 40, so 40% of the premium is a second stop. How to trail is not said: once 1.5 x the risk is made the stop follows 1 x the risk behind the best price. For VIX 10 to 15 "
         "the trader allows the ATM strike or one '100 50 points' out of the money and then settles on ATM below 15: that is played. For a higher VIX only 'a little' (15 to 20) and 'more' (above 25) out of the money is said, "
         "so the distances are ours: one strike (50 points) from 15 to 25, two strikes (100 points) above 25. ")
_DATA = ("The put-call ratio is taken over ten strikes each side of the money of this week's options; the advance-decline count of the whole market is not recorded, and the trader says to leave it aside when the NIFTY 50 shares "
         "and the ten heaviest agree. ")
_P18 = dict(strike="sig", expiry="next_exp", maxn=2, t0="11:00", t1="14:45", pstop=.40)


@strat("R2-018-1", "VWAP pullback after 11:00 with put-call ratio and breadth bias", "buy", P=dict(_P18, tol=.0005),
       notes="10-minute NIFTY candles, entries only after 11:00. For calls the put-call ratio must be above 1, more NIFTY 50 shares and more of the ten heaviest must be up than down, and NIFTY must stand above its day "
             "average (VWAP) and above the day's open; for puts everything is reversed. Then the trader waits for a pullback to the average. The touch itself is no entry: the next candle must close green above it, or the high of the "
             "touching candle must break. Half is sold at 1:1.5, the rest is trailed. If the data changes sides the trade is closed and the other side may follow. On expiry day next week's option is bought. Breakouts are never bought.",
       filled=_EXIT + _DATA + "NIFTY has no volume, so its plain average price of the day is the VWAP; within 0.05% of it counts as a touch. The trader also reads the time spent above or below the average until 11:00: a trade against that side "
              "needs data that agreed one candle earlier already. Two trades a day and the exit at 3:15 pm are ours; the 20 to 25 premium points a day are named as an aim only and are not a rule here.")
def _(D, Q):
    a = T("11:00")
    if D.upto < a - 1: return []
    V = vwap_arr(D); out = []; w = np.sign(np.nansum(np.sign(D.C[:a] - V[:a])))
    for s in (1, -1):
        for q, ext in _turns(D, s, V, Q["tol"]):
            c = D.Cf[q]
            if s * (c - V[q]) > 0 and s * (c - D.open) > 0 and _data(D, q) == s and (w != -s or _data(D, q - 10) == s): out.append(_order(D, s, q, ext, "pullback to VWAP", V))
    return sorted(out, key=lambda x: x["m"])


@strat("R2-018-2", "60-65% retracement of the morning move until 11:00, with a bounce", "buy", P=dict(_P18),
       notes="At 11:00 the day's low and high so far are marked. If the data is positive (put-call ratio above 1, more NIFTY 50 shares and more of the ten heaviest up than down) the trader waits until NIFTY has given back "
             "60% to 65% of the way from that low to that high, and then for a bounce on 10-minute candles: the next candle closes green, or the high of the candle that reached the zone breaks. Then the call is bought; with "
             "negative data the retracement is drawn from the high to the low and the put is bought when the rise turns. Never without the bounce and never at a third of the move. Half is sold at 1:1.5, the rest is trailed. On expiry day "
             "next week's option is bought. It is not a daily trade.",
       filled=_EXIT + _DATA + "The zone runs from 60% to 66% (both are shown); a fall past 80%, the next line the trader names, ends the setup. If the price turns at VWAP before it reaches the zone, the trader takes that entry: "
              "it is traded in the account of R2-018-1 and not repeated here. The data chooses the side when the levels are drawn at 11:00 and keeps it until it turns to the other side, because a pullback this deep "
              "also weakens the share counts for a while; for the same reason price above VWAP is not asked for. Two trades a day and the exit at 3:15 pm are ours.")
def _(D, Q):
    a = T("11:00")
    if D.upto < a: return []
    hi, lo = P.so_far(D, a - 1); V = vwap_arr(D); out = []
    if not hi > lo: return []
    for s in (1, -1):
        A, B = (lo, hi) if s > 0 else (hi, lo); lv = np.full(375, NAN); lv[a:] = P.fib(A, B, .60); far = P.fib(A, B, .66)
        for q, ext in _turns(D, s, lv, 0.0, P.fib(A, B, .80)):
            if s * (D.Cf[q] - far) > 0 and _side(D, q) == s: out.append(_order(D, s, q, ext, "60-65% given back", V))
    return sorted(out, key=lambda x: x["m"])


@strat("R2-018-3", "Bounce off the strike with the biggest open interest", "buy", P=dict(_P18, tol=.0005),
       notes="The strike with the most open puts is support, the one with the most open calls is resistance; both are read again after every 10-minute candle. When NIFTY comes down to the support after 11:00 and turns there (the "
             "next candle closes green above it, or the high of the candle that touched it breaks) while the data is positive, the call is bought; the put is bought when it turns down at the resistance with negative data. The "
             "trader finds it works best on expiry day, when next week's option is bought, but it is played every day. Half is sold at 1:1.5, the rest is trailed.",
       filled="No stop, target or time is given for this entry: the trader's general rules from the same talk are used. " + _EXIT + _DATA + "The data (the put-call ratio and the two share counts) chooses the side from 11:00 on and keeps it until it turns to the other side, because a fall to the support also weakens the share counts for a while. A VWAP or a retracement at the same place makes the "
              "level better, the trader says; that is not asked for, only written on the trade. Within 0.05% of the strike counts as a touch. Two trades a day and the exit at 3:15 pm are ours.")
def _(D, Q):
    a = T("11:00")
    if D.upto < a: return []
    V = vwap_arr(D); lv = {1: np.full(375, NAN), -1: np.full(375, NAN)}; out = []
    for q in range(a - 26, min(D.upto, T("14:45")) + 1, 10):                  # the walls known when the next candle starts
        x = _chain(D, q)
        for s in (1, -1):
            if x[-s]: lv[s][q + 1:q + 11] = max(x[-s])[1]
    for s in (1, -1):
        for q, ext in _turns(D, s, lv[s], Q["tol"]):
            if _side(D, q) == s: out.append(_order(D, s, q, ext, "biggest open interest" + (", VWAP there too" if abs(V[q] - lv[s][q]) <= .001 * V[q] else ""), V))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-035-2
def _pair_out(D, Q, pos, m):
    return "one side gained more than the other lost" if pos.days and pos.pnl(m) > 0 else None


@strat("R2-035-2", "Call and put together overnight before big news, only when volatility is high", "buy",
       P=dict(expiry="next_exp", maxn=1, iv=.20, big=300.0, out=200), manage=_pair_out,
       notes="When big news is due (an election, a budget, a war) and a large gap up or down is expected, a call and a put are bought together at 3:15 pm and kept overnight. It is only done when the implied volatility of the options is at "
             "least 20%. Both are at the money; only when moves of more than 300 points are expected are they taken 200 points out of the money. The next morning both are sold as soon as one side has gained more than the other lost, at the "
             "latest at 9:30. This is a rare trade: it comes for some days in a row (as before the Union Budget of February 2025 and in the war weeks of March 2026) and in quiet months not at all.",
       filled="No calendar of events is in the data: news in the air is read from the trader's own sign, an implied volatility of 20% or more (they say 'at least 20 to 25'), here the average of the at-the-money call and put at 3:15 pm. 'More "
              "than 300 points expected' is read as an opening gap of more than 300 points in the last five sessions. The entry time comes from the overnight trades of the same talk (3:00 to 3:30 pm), the last exit at 9:30 is ours. No stop "
              "is given: the premium is the limit. The same money on both sides is one lot each, at the strike where both cost about the same. This week's options, on expiry day next week's.")
def _(D, Q):
    m = T("15:15") - 1; e = 1 if D.is_exp else 0
    if D.upto < m: return []
    a = D.atm(m); L = [(abs(P.prem(D, 1, K, m, e) - P.prem(D, -1, K, m, e)), K) for K in range(a - 100, a + 101, 50) if D.quoted(1, K, m, e) and D.quoted(-1, K, m, e)]; L = [x for x in L if x[0] == x[0]]
    if not L: return []
    K = min(L)[1]; y = E.years_left(D, m, e); v = [E.implied_vol(P.prem(D, s, K, m, e), float(D.Cf[m]), K, y, s) for s in (1, -1)]
    if not np.mean(v) >= Q["iv"]: return []
    d = D.daily_series(5); g = np.nanmax(abs(np.append(d[1:, 0], D.open) - d[:, 3])); c, p = (P.strike(D, s, m, Q["out"], e) for s in (1, -1)) if g > Q["big"] else (K, K)
    return [legs_intent(m, [(1, c, 1, e), (-1, p, 1, e)], carry=1, x_next="09:30", tag="pair before the news" + (", 200 points out" if c != p else ""))] if c is not None and p is not None else []


# ------------------------------------------------------------------------------------------------------ R2-037
def _hour_trend(D):
    """the 1-hour structure until yesterday's close, by the trader's rules: 1 up, -1 down, 0 sideways. A high or low counts only once the price has
    given back half of the move to it. A close through the last one in the direction of the move is a break of structure, a close through the
    move's start a change of character: that ends a trend (sideways first), and out of a sideways market it starts one. A break that does not
    hold (a close back behind it) is sideways again."""
    H = P.hist(D, 60, 30); n = H.off
    if n < 20: return 0
    h, l, c = H.h[:n].tolist(), H.l[:n].tolist(), H.c[:n].tolist(); d, b, x, y, t, hold = 1, l[0], h[0], None, 0, None
    for i in range(1, n):
        far, near, z = (h[i], l[i], c[i]) if d > 0 else (l[i], h[i], c[i])
        if y is not None and d * (z - x) > 0: t, hold, b, x, y = (d if t != -d else 0), x, y, far, None             # break of structure
        elif d * (z - b) < 0: t, hold, d, b, x, y = (-d if t != d else 0), b, -d, x, near, None                     # change of character
        elif y is not None: y = min(y, near) if d > 0 else max(y, near)
        else:
            x = max(x, far) if d > 0 else min(x, far)
            if d * (near - (x + b) / 2) <= 0: y = near
        if t and hold is not None and t * (z - hold) < 0: t = 0
    return t


def _blocks(H, s):
    """order blocks to buy from (s 1, below the price; -1 above): the candle that swept the last swing low (high) and stands at the turning point,
    never an inside candle; the candles inside it are not counted, and between it and the third candle there is a fair value gap
    -> [(low, high, the gap's far edge, index of the third candle)]"""
    k = ("smc", s)
    if k not in H._c:
        out = []; h, l, c = H.h.tolist(), H.l.tolist(), H.c.tolist(); n = len(c)
        for q in range(5, n - 2):
            j = q + 1
            while j < min(q + 4, n - 1) and h[j] <= h[q] and l[j] >= l[q]: j += 1
            z = j + 1
            if z >= n or c[z] != c[z] or not (l[z] > h[q] if s > 0 else h[z] < l[q]) or not (l[j] >= l[q] if s > 0 else h[j] <= h[q]) or P.inside(H, q): continue
            w = P.last_swings(H, q - 1, -s, 1, 2)
            if w and (l[q] < w[0][1] < c[z] if s > 0 else h[q] > w[0][1] > c[z]): out.append((l[q], h[q], l[z] if s > 0 else h[z], z))
        H._c[k] = out
    return H._c[k]


def _first(x):
    f = np.flatnonzero(x); return int(f[0]) if len(f) else None


@strat("R2-037", "Order block midline after a liquidity sweep and fair value gap, 1-hour trend", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", past=10.0),
       notes="The 1-hour structure until yesterday's close decides the side: calls in an up trend, puts in a down trend, both in a sideways market. On 5- and 15-minute candles an order block is the candle that swept the last swing "
             "low (or high) and turned the price, with a fair value gap between it and the third candle. When NIFTY comes back to the block for the first time, the option is bought at the block's 50% line, even against big candles. "
             "Stop 10 points beyond the block. Half is sold at 1:2, half at 1:3; in a clear trend the second half waits for the last swing high (low). If the price has left the gap and comes back to it before the target, the "
             "rest is sold there.",
       filled="The stop is spoken as '5' or '10 to 15' points beyond the block: 10 is used. A high or low of the 1-hour chart counts only after half of the move was given back, as taught; the exact order of the trend rules "
              "is our reading of the chart. Blocks of the last five sessions are used, each once. '1:2 or 1:3' is played as half and half. The trader says that a return to a block cannot be forced: some days have no trade. "
              "Not stated and ours: the ATM option of this week, entries from 9:20 to 14:45, two trades a day, out at 3:15 pm.")
def _(D, Q):
    tr = _hour_trend(D); out = []; end = min(D.upto, T("14:45"))
    if end < 5: return []
    for tf in (5, 15):
        H = P.hist(D, tf)
        for s in (1, -1):
            if tr == -s: continue
            X, Y = (D.L, -D.H) if s > 0 else (-D.H, D.L)                      # X: how far the price came to the block, seen from its side
            for lo, hi, g, z in _blocks(H, s):
                edge, far = (hi, lo) if s > 0 else (lo, hi); mid = (lo + hi) / 2
                if z < H.off:
                    w = H.l[z + 1:H.off] if s > 0 else -H.h[z + 1:H.off]
                    if (w <= s * edge).any(): continue                        # touched on an earlier day: used up
                    a = 0
                else: a = int(H.m[z]) + 1
                if a > end: continue
                with np.errstate(invalid="ignore"): u, r = _first(X[a:end + 1] <= s * edge), _first(X[a:end + 1] <= s * mid)
                if r is None or a + r < 5: continue
                m = a + r; st = far - s * Q["past"]; risk = abs(mid - st); c = float(D.Cf[m])
                with np.errstate(invalid="ignore"): left = r > u and ((D.H[a + u:m] > g).any() if s > 0 else (D.L[a + u:m] < g).any())
                if left or s * (c - st) < 3: continue                         # it had left again without reaching the line, or fell straight through
                t2 = mid + s * 3 * risk; w = P.last_swings(H, P.at(H, m), s, 1, 2)
                if tr == s and w and s * (w[0][1] - mid) > 2 * risk: t2 = w[0][1]
                sig = np.zeros(375, bool); e = np.arange(375); done = min(D.upto, 374) + 1
                with np.errstate(invalid="ignore"): x = _first((s * (D.C[m + 1:done] - g) > 0) & (e[m + 1:done] % tf == tf - 1))
                if x is not None:
                    with np.errstate(invalid="ignore"): y = _first((X[m + 2 + x:done] <= s * g))
                    if y is not None: sig[m + 2 + x + y:] = True
                if s * (mid + s * 2 * risk - c) > 1: out.append(I(D, s, m, st, ref=mid, tgt=mid + s * 2 * risk, itgt2=float(t2), sig=sig, tag=f"{tf}-minute order block"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-040
@strat("R2-040", "Narrow range breakout: 4 to 6 candles inside the range of 1 to 3 candles", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", wide=80.0, far=110.0),
       notes="On 5-minute NIFTY one, two or three candles make a range of at most 80 points and the next 4 to 6 candles stay inside it. When a candle closes above the range the call is bought at the next candle, when one closes below it the "
             "put, and only in the direction of the market's trend. A wick outside that comes back does not count. The stop is beyond the other side of the range. Half is sold at 1:1 and the stop of the rest goes to the entry price.",
       filled="The trader leaves the chart open (5, 10 or 15 minutes, also 3 and 1): 5 minutes is used, and today's candles only. NIFTY ranges of 50 to 80 points are fine, 30 to 50 too, 110 to 150 are too wide: the limit here is 80 points, and a break candle so big that the stop would be 110 points away is left out too. The Bank Nifty size is garbled "
              "in the captions and not needed, as only NIFTY is traded. They say 'at least 4 to 5 candles, not more' and show one of about six: 4 to 6 are allowed, with open and close inside. The trend is NIFTY against its 15-minute 20 EMA and yesterday's close. The "
              "second half leaves at 1:4, the most the trader names, at the entry price or at 3:15 pm. A place at support, resistance or a broken trend line is called better, not needed, so it is not asked for; trades against the trend in "
              "small size are left out. The ATM option of this week and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); o, h, l, c = (getattr(H, k).tolist() for k in "ohlc"); f = H.off; out = []
    for i in H.today("09:40", "14:45"):
        s = 0
        for n in (4, 5, 6):
            for k in (1, 2, 3):
                a = i - n - k
                if a < f: break
                hi, lo = max(h[a:i - n]), min(l[a:i - n]); w = o[i - n:i] + c[i - n:i]
                if hi - lo <= Q["wide"] and max(w) <= hi and min(w) >= lo: s = 1 if c[i] > hi else -1 if c[i] < lo else 0
                if s: break
            if s: break
        if not s: continue
        m = int(H.m[i])
        if P.view(D, m) != s: continue
        st = P.stop_by(D, s, m, lo if s > 0 else hi, 10, 200); r = abs(float(D.Cf[m]) - st)
        if r < Q["far"]: out.append(I(D, s, m, st, rr=1.0, itgt2=float(D.Cf[m] + s * 4 * r), ibe=1.0, tag=f"{k}-candle range, {n} inside"))
    return out
