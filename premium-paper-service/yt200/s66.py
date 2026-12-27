"""R1-122 (morning star after a stop hunt) and R1-134-1, R1-134-2 (breaks of the first 30 and of the first 15 minutes, each with a second entry on the return)."""
import numpy as np
from yt200 import eng as E
from yt200.kit import I, daily_ind, first_break, hl, range_rank, strat, strike_round, touch_after


NAN = float("nan"); _fin = np.isfinite


def _run_on(D, tf, n):
    """o, h, l, c as lists: yesterday's last n complete candles, then today's -> (lists, number of yesterday's)"""
    A, B, i = E._bars_all(tf), D.bars(tf), D.ix - 1; ok = np.flatnonzero(_fin(A["c"][i]))[-n:]
    return [A[x][i][ok].tolist() + getattr(B, x).tolist() for x in "ohlc"], len(ok)


def _edge(X, a, b, s):
    """the lowest (s=1) or highest (s=-1) value of X[a:b]"""
    v = [x for x in X[max(0, a): b] if _fin(x)]; return (min(v) if s > 0 else max(v)) if v else NAN


def _itm100(D, s, m):
    """the round hundred nearest to 100 points in the money"""
    return strike_round(float(D.Cf[m]) - s * 100, 100)


# ------------------------------------------------------------------------------------------------------- 122: stop hunt
def _r122(D, Q):
    """call: red candle, small doji-like candle, full covering candle; they traded under the lowest low of `look` candles before and closed back above it"""
    tf, n = Q["tf"], Q["look"]; (o, h, l, c), n0 = _run_on(D, tf, n); Ee = D.bars(tf).e; out = []
    for j in range(max(n0 + 2, 2), len(c)):
        if not (_fin(c[j]) and _fin(c[j - 1]) and _fin(c[j - 2])): continue
        m = int(Ee[j - n0])
        for s in (1, -1):
            b1 = s * (o[j - 2] - c[j - 2]); X = l if s > 0 else h
            if b1 <= 0 or abs(c[j - 1] - o[j - 1]) > Q["doji"] * (h[j - 1] - l[j - 1]): continue
            if s * (c[j] - o[j]) <= 0 or s * (c[j] - c[j - 2]) < Q["cover"] * b1: continue
            lv, ext = _edge(X, j - 2 - n, j - 2, s), _edge(X, j - 2, j + 1, s)
            if not (s * (ext - lv) < 0 and s * (c[j] - lv) > 0): continue
            if Q["inside"] and not D.PL < c[j] < D.PH: continue
            ref, R = c[j], s * (c[j] - X[j])
            if R <= 0: continue
            day = float(np.nanmax(D.H[: m + 1]) if s > 0 else np.nanmin(D.L[: m + 1]))
            lv2 = sorted({x for x in (day, D.PH if s > 0 else D.PL) if s * (x - ref) >= R}, key=lambda x: s * x)
            t1 = lv2[0] if lv2 else ref + s * 2 * R; t2 = lv2[1] if len(lv2) > 1 and Q["last"] == "level" else None
            out.append(I(D, s, m, X[j], tgt=t1, itgt2=t2, K=_itm100(D, s, m), pstop_pts=Q["sl"], trail_pts=(Q["free"], Q["trail_by"]),
                         tag="morning star after a stop hunt" if s > 0 else "evening star after a stop hunt"))
    return out


@strat("R1-122", "Morning star after a stop hunt: call, trailed to the day's and yesterday's high", "buy",
       P=dict(strike="sig", side="call", maxn=2, t0="09:20", t1="14:00", tx="14:30", tf=5, look=12, doji=0.33, cover=1.0, inside=True, sl=10.0,
              free=15.0, trail_by=10.0, last="level"),
       notes="5-minute NIFTY, only while it is inside yesterday's range. A red candle, a small doji-like candle and a green candle that covers the red one form a "
             "morning star; together they must have traded under the lowest low of the twelve candles before, and the third must close back above it: the stops "
             "down there were hunted. At that close the call about 100 points in the money is bought, with a stop 10 rupees under the price paid or at the third "
             "candle's low on NIFTY; once the option is up 15 rupees, the stop follows 10 rupees behind its best price. Half is sold at the nearer of the "
             "day's high and yesterday's high, the rest at the farther one. At most two trades a day, none after 14:00, all sold by 14:30.",
       filled="The video shows one live trade and gives no fixed rule for the hunt: the twelve candles, a doji-like body of at most a third of its candle and a third "
              "candle that closes at or above the first one's open are ours. The chart is not named: 5 minutes fits the candles shown. The strike is not spoken: a "
              "round hundred about 100 points in the money fits the Rs 178 that were paid. A level nearer than the NIFTY risk is passed over; if only one is "
              "ahead the rest just trails, if none is, half is sold at twice the risk. Left out: halving the risk after 8 to 10 rupees of gain, because the "
              "stop here moves by one rule only, and selling up to 70% in steps, because half is sold in one go. For the put no rule is given (the trader's own one "
              "that day was stopped out before this trade), so none is bought. Open interest at 23,350 is a remark in the video, not a condition.")
def _(D, Q): return _r122(D, Q)


# ------------------------------------------------------------------------------------- 134: first 30 and 15 minutes
def _returns(D, s, lv, m0, tf, near):
    """minutes after m0 at which NIFTY comes back to the level, each time after a whole tf candle beyond it"""
    B = D.bars(tf); X = (D.L if s > 0 else D.H).tolist(); Z = (B.l if s > 0 else B.h).tolist(); out = []; away = False
    for q in range(m0 + 1, 374):
        if not _fin(X[q]): continue
        if away and s * (X[q] - lv) <= near: out.append(q); away = False; continue
        j = q // tf
        if q == j * tf + tf - 1 and j * tf > m0 and s * (Z[j] - lv) > near: away = True
    return out


def _r134a(D, Q):
    b = Q["rng"]; hi, lo = hl(D, 0, b); out = []
    if not hi > lo: return []
    for s in (1, -1):
        lv, far = (hi, lo) if s > 0 else (lo, hi); r = first_break(D, hi, lo, b, 373, tf=Q["tf"], mode=Q["mode"], side=s)
        if not r: continue
        if Q["entry"] != "retest": out.append(I(D, s, r[1], far, rr=Q["rr_t"], ref=lv if Q["mode"] == "touch" else None, tag="first range broken"))
        if Q["entry"] != "break": out += [I(D, s, q, far, rr=Q["rr_t"], ref=lv, tag="back at the broken level") for q in _returns(D, s, lv, r[1], Q["tf"], Q["near"])]
    return sorted(out, key=lambda x: x["m"])


@strat("R1-134-1", "First 30-minute range broken on 3-minute candles, second entry on the return", "buy",
       P=dict(maxn=2, t1="15:00", tx="15:15", rng=30, tf=3, mode="close", entry="both", near=0.0, rr_t=2.0),
       notes="The high and low of NIFTY's first 30 minutes are marked. From 9:45 the first 3-minute candle that closes above the high buys the ATM call of this week, "
             "the first that closes below the low the ATM put. A second entry comes when NIFTY returns to the broken level after at least one whole 3-minute "
             "candle beyond it. The stop is the other end of the range, the target twice the risk, both watched on NIFTY. At most two trades a day, one at a "
             "time, bought until 15:00 and out by 15:15.",
       filled="The trader explains a formula that others sell and says plainly that its stop, target and risk rules are not known: the other end of the range and "
              "twice the risk are ours. Whether the break needs a close is not said: a 3-minute close is asked for. At the return the option is bought at the first "
              "touch, without waiting for the turn. A break of the other side can be the second trade. Buying goes on until 15:00, because the trader says any time "
              "later in the day and shows a second entry late in the day. The strike is not named: ATM. Taught for NIFTY and Bank Nifty, played on NIFTY.")
def _(D, Q): return _r134a(D, Q)


def _r134b(D, Q):
    tf = Q["tf"]; B = D.bars(tf); out = []
    if not B.h[0] > B.l[0]: return []
    H0, L0 = float(B.h[0]), float(B.l[0]); R0 = H0 - L0; big = range_rank(D, 0, tf) >= Q["big"]
    av = [daily_ind(D, "sma", int(x)) for x in Q["ma"].split(",")] if Q["ma"] else []
    for s in (1, -1):
        lv, far = (H0, L0) if s > 0 else (L0, H0); stop = (H0 + L0) / 2 if big else far
        j = next((k for k in range(1, B.n) if s * (B.c[k] - lv) > 0), None)
        if j is None: continue
        trig = float(B.h[j] if s > 0 else B.l[j]); m = touch_after(D, trig, s, int(B.e[j]), 373)
        if m is None: continue
        hits = [(m, trig)] if Q["entry"] != "retest" else []
        if Q["entry"] != "break":
            X, Y = (D.L.tolist(), D.H.tolist()) if s > 0 else (D.H.tolist(), D.L.tolist()); beyond = True
            for q in range(m + 1, 374):
                if beyond and s * (X[q] - lv) <= Q["near"]: hits.append((q, lv)); beyond = False
                elif not beyond and s * (Y[q] - trig) > 0: beyond = True
        for q, ref in hits:
            if any(0 < s * (v - ref) <= Q["ahead"] * R0 for v in av): continue      # a moving average just ahead
            out.append(I(D, s, q, stop, rr=Q["rr_t"], tgt=ref + s * Q["k_rng"] * R0 if Q["k_rng"] else None, ref=ref,
                         tag="back at the first candle" if ref == lv else "alert candle broken"))
    return sorted(out, key=lambda x: x["m"])


@strat("R1-134-2", "Close outside the first 15-minute candle, then the break of that closing candle", "buy",
       P=dict(maxn=2, t1="15:00", tx="15:15", tf=15, big=0.4, ma="20,50", ahead=0.5, entry="both", near=0.0, k_rng=0.0, rr_t=2.0),
       notes="On 15-minute NIFTY the high and low of the day's first candle are marked; the first later candle that closes above the high, or below the low, is only an "
             "alert. The ATM call of this week is bought when NIFTY then trades above the alert candle's high, the ATM put when it trades below that candle's low; a "
             "second entry comes when NIFTY returns to the broken end of the first candle. The stop is the middle of the first candle if that was a big one, "
             "otherwise its other end; the target is twice the risk. No entry when the 20- or 50-day average lies just ahead; at most two trades a day, "
             "bought from 9:45 to 15:00 and out by 15:15.",
       filled="Target and strike are left to an earlier video of the trader (there: twice the first candle's height, and a round strike in the money); played here "
              "are twice the risk and the ATM option. How large a 'big' first candle is, is not said: larger than at least "
              "40% of the first candles of the last 20 days. The length of the moving average is not said: the 20- and 50-day averages, as in the earlier video, "
              "and 'just ahead' means within half the first candle's height. At the return the option is bought at the first touch, and again only after NIFTY has "
              "been beyond the alert candle once more. Buying goes on until 15:00, because the trader says any time after 9:45. "
              "Taught for Bank Nifty and NIFTY, played on NIFTY. Left out: resistance and selling areas ahead, which are drawn by eye.")
def _(D, Q): return _r134b(D, Q)
