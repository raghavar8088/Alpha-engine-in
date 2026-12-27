"""R1-124-1 R1-131 R1-139-1: a 30-minute opening range break, the first return to an order block, a 1-minute pullback to the 9 EMA."""
import numpy as np
from yt200 import eng as E
from yt200.kit import strat, T, I, hl, first_break, opt_intent


# ------------------------------------------------------------------------------------------------------------------------------------ 124: NIFTY opening range breakout
def _orb(D, Q):
    """the day's first tf-minute NIFTY candle that closes beyond the opening range (09:15 to rng_end) -> (s, m, high, low) or None"""
    hi, lo = hl(D, "09:15", Q["rng_end"])
    r = first_break(D, hi, lo, T(Q["rng_end"]), Q["t_to"], tf=Q["tf"], mode="close", buf=Q["buf"])
    return None if r is None else (r[0], r[1], hi, lo)


@strat("R1-124-1", "30-minute opening range break, buy the ATM option, 30% premium stop", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", pstop=0.3, ptgt=0.6, rng_end="09:45", tf=5, buf=0.0, t_to="14:30"),
       notes="NIFTY's high and low from 9:15 to 9:45 are marked. The first 5-minute candle that then closes outside this range decides: above the high the ATM call of "
             "this week is bought, below the low the ATM put. The option is sold when its price is 30% below the buying price, when it is 60% above it, or at 3:15 pm. "
             "One trade a day, and no entry after 2:30 pm.",
       filled="The video names no target and no time to leave: 60%, twice the stop, and 3:15 pm are ours, as are one trade a day, this week's expiry and the last entry "
              "at 2:30 pm. Ranges of 15 and of 30 minutes are named; buying options is shown with the 30-minute range, so that one is played. The trader's own advice is "
              "to sell options on this signal, not to buy them; here the buying rule is played as they describe it.")
def _(D, Q):
    r = _orb(D, Q)
    return [] if r is None else [I(D, r[0], r[1])]


# ---------------------------------------------------------------------------------------------------------------------------------------------------- 131: order blocks
def _r131(D, Q):
    """Structure on the continuous tf-minute chart. U / N are the levels whose break upward / downward counts: the swing high and low of
    the running structure. A swing stands once `pv` candles have passed without a new extreme; a wick through it only moves it (a sweep);
    a CLOSE through it is a break of structure (BOS). On a BOS up the order block is the whole candle that made the lowest low of the
    pullback before it. It counts if a 3-candle gap (imbalance) formed between it and the break and if price has not come back to it. The
    first later touch of its near edge is the trade; a block is used once. Everything is mirrored for a BOS down."""
    tf, k = Q["tf"], Q["pv"]; A = E._bars_all(tf); B = D.bars(tf); nb = B.n; dd = Q["carry"] + 2; i0 = D.ix - dd
    X = {x: np.concatenate([A[x][i0: D.ix].reshape(-1), getattr(B, x)]) for x in "hlc"}
    ok = np.isfinite(X["c"]); h, l, c = (X[x][ok].tolist() for x in "hlc"); n = len(c)
    day = np.concatenate([np.repeat(np.arange(-dd, 0), nb), np.zeros(nb, int)])[ok].tolist()       # 0 = today
    bar = np.tile(np.arange(nb), dd + 1)[ok].tolist(); t0, t1 = T(Q["t_from"]), T(Q["t_to"])
    if n < 5: return []

    def block(s, segs, tb, now):
        """the block of a BOS (side s) made by candle tb, as known at the close of candle now: the latest pullback whose extreme candle
        left an imbalance and is untouched and unbroken -> [s, near edge, far edge, candle] or None"""
        for a, b in reversed(segs):                                         # the last pullback first, then the ones before it
            if b <= a: continue
            seg = range(a + 1, b + 1); i = min(seg, key=l.__getitem__) if s > 0 else max(seg, key=h.__getitem__)    # first of equals
            near, far = (h[i], l[i]) if s > 0 else (l[i], h[i])
            if any((l[q] < far) if s > 0 else (h[q] > far) for q in range(i + 1, now + 1)): continue      # price went beyond it: failed
            out_ = next((q for q in range(i + 1, tb) if ((l[q] > near) if s > 0 else (h[q] < near))), tb)    # price has left the block
            if any((l[q] <= near) if s > 0 else (h[q] >= near) for q in range(out_ + 1, now + 1)): continue   # and come back: used up
            mids = range(i + 1, min(tb, now - 1) + 1)
            if Q["fvg"] and not any((l[q + 1] > h[q - 1]) if s > 0 else (h[q + 1] < l[q - 1]) for q in mids):
                if now == tb: return None                                   # the next candle may still complete its gap: look again then
                continue
            return [s, near, far, i]
        return None

    def touches(act, a, b, last):
        """today's minutes [a, b): trades the first touch of each live block -> the blocks still untouched"""
        keep = []
        for z in act:
            s, near, far, i = z; seg = D.L[a:b] if s > 0 else D.H[a:b]
            with np.errstate(invalid="ignore"): hit = np.flatnonzero((seg <= near) if s > 0 else (seg >= near))
            if not len(hit): keep.append(z); continue
            m = a + int(hit[0])                                             # the first touch: the block is spent whatever happens
            if m < t0 or m > t1 or day[i] < -Q["carry"] or (Q["bos_side"] and s != last): continue
            if s * (float(seg[hit[0]]) - far) <= 0: continue                # straight through the far edge: the block has failed
            out.append(I(D, s, m, far - s * Q["buf"], rr=Q["rr_t"], ref=near))
        return keep

    U, Ui, Uc = h[0], [0], False; N, Ni, Nc = l[0], [0], False; act = []; pend = None; last = 0; out = []; seen = 0
    for t in range(1, n):
        # 1. touches of the live blocks during candle t
        if day[t] < 0: act = [z for z in act if ((l[t] > z[1]) if z[0] > 0 else (h[t] < z[1]))]
        else: a, seen = seen, int(B.e[bar[t]]) + 1; act = touches(act, a, seen, last) if act else act
        # 2. the structure at the close of candle t
        if pend is not None:                                                # the gap may be completed by the candle after the break
            z = block(*pend, t); pend = None
            if z: act.append(z)
        s = 1 if (Uc and c[t] > U) else -1 if (Nc and c[t] < N) else 0
        if s:
            Z = Ui if s > 0 else Ni; segs = [(Z[q], Z[q + 1]) for q in range(len(Z) - 1)] + [(Z[-1], t)]
            z = block(s, segs, t, t)
            if z: act.append(z)
            else: pend = (s, segs, t)
            last = s; rest = range(Z[0] + 1, t + 1)
            if s > 0:
                i = min(rest, key=l.__getitem__); N, Ni, Nc = l[i], [i], True; U, Ui, Uc = h[t], [t], False
            else:
                i = max(rest, key=h.__getitem__); U, Ui, Uc = h[i], [i], True; N, Ni, Nc = l[t], [t], False
            continue
        if h[t] > U: U, Ui = h[t], (Ui + [t] if Uc else [t])                # a sweep of a standing high, or the move simply runs on
        elif not Uc and t - Ui[0] >= k: Uc = True
        if l[t] < N: N, Ni = l[t], (Ni + [t] if Nc else [t])
        elif not Nc and t - Ni[0] >= k: Nc = True
    if act: touches(act, seen, 375, last)                                   # the minutes of a candle that is still forming
    return sorted(out, key=lambda x: x["m"])


@strat("R1-131", "First return to an untouched order block after a break of structure", "buy",
       P=dict(strike="atm", expiry="near", maxn=1, tx="15:15", tf=5, pv=3, fvg=True, carry=3, bos_side=False, buf=0.0, rr_t=2.0,
              t_from="09:20", t_to="14:30"),
       notes="5-minute NIFTY: when a candle closes above the last swing high, the whole candle that made the low of the pullback before it is the order block, if the "
             "price left it with a gap (of three candles in a row the third does not reach back to the first) and has not touched it since. The first time NIFTY comes "
             "back down to the top of such a block, the ATM call is bought; the stop is the block's bottom, the target twice the block's height. The mirror after a "
             "close below the last swing low buys the put. Blocks of today and of the three trading days before are used, each only once. One trade a day between 9:20 "
             "and 2:30 pm, out at 3:15 pm at the latest.",
       filled="The video names no option: the ATM option of this week is bought. Entry, stop and target are left for a later video: the first touch of the block's near "
              "edge is the entry; the far edge is the stop, because the trader says a block no longer works beyond it; the target is twice the risk. How to find the "
              "swings is not said: here a high or low stands once three candles have passed without a new one, and a wick through it only moves it. If the candle of the "
              "last pullback does not qualify, that of the pullback before is taken. The trader's fourth point, a bigger candle when many stops may rest above a small "
              "one, is judged by eye and left out, like reading far-off blocks on 15-minute to 1-hour candles. The hours, the three days and one trade a day are ours.")
def _(D, Q): return _r131(D, Q)


# ----------------------------------------------------------------------------------------------------------------------------------- 139: a 1-minute scalp at the 9 EMA
def _two_days(D, tf, *inds):
    """yesterday's and today's tf-minute candles in one row, as the chart shows them -> dict o h l c, day (0 = today), e (last minute) and
    one array per indicator asked for as (name, args...); candles without prints are left out"""
    A = E._bars_all(tf); B = D.bars(tf); i = D.ix - 1
    R = {x: np.concatenate([A[x][i], getattr(B, x)]) for x in "ohlc"}
    R["day"] = np.repeat([-1, 0], B.n); R["e"] = np.concatenate([B.e, B.e])
    V = [np.concatenate([D.ind_prev(a[0], tf, *a[1:]), D.ind(a[0], tf, *a[1:])]) for a in inds]
    ok = np.isfinite(R["c"])
    for v in V: ok &= np.isfinite(v)
    return {k: v[ok] for k, v in R.items()}, [v[ok] for v in V]


def _r139(D, Q):
    """With the trend = the side of the EMA. A run of `away` candles clear of the EMA, then a pullback with at least `pb` candles of the
    other colour that touches it, then the first candle back in the trend's colour that closes on the trend's side, within `wait` candles
    of the touch -> buy the in-the-money option at that candle's close. Stop: the low of the option's own candle of that time."""
    tf = Q["tf"]; R, (em,) = _two_days(D, tf, ("ema", Q["ema_n"])); t0, t1 = T(Q["t_from"]), T(Q["t_to"]); out = []
    k = max(int((R["day"] < 0).sum()) - 40, 0); R = {x: v[k:] for x, v in R.items()}; em = em[k:]; n = len(em)     # yesterday's last 40 candles
    today = (R["day"] == 0).tolist(); end = R["e"].tolist()
    for s in (1, -1):
        o, c, ma = (s * R["o"]).tolist(), (s * R["c"]).tolist(), (s * em).tolist()
        hi, lo = ((R["h"], R["l"]) if s > 0 else (-R["l"], -R["h"])); hi, lo = hi.tolist(), lo.tolist()
        run = 0; armed = False; top = -np.inf; cnt = 0; tch = None              # cnt: counter candles since the move's extreme
        for j in range(n):
            clear = lo[j] > ma[j]                                               # the whole candle on the trend's side of the EMA
            if tch is None:
                if clear:
                    run += 1; armed = armed or run >= Q["away"]
                    if hi[j] > top: top = hi[j]; cnt = 0
                    elif c[j] < o[j]: cnt += 1
                else:
                    run = 0
                    if armed and hi[j] >= ma[j]: tch = j; cnt += c[j] < o[j]     # the pullback has reached the EMA
                    else: armed = False; top = -np.inf; cnt = 0                 # no run before it, or it jumped over the line
                continue
            if j - tch > Q["wait"] or hi[j] < ma[j]:                            # candles keep touching the line, or it is broken
                tch = None; armed = False; run = int(clear); top = hi[j] if clear else -np.inf; cnt = 0; continue
            if c[j] < o[j]: cnt += 1; continue
            if not (c[j] > o[j] and c[j] > ma[j] and cnt >= Q["pb"]): continue
            tch = None; armed = False; run = int(clear); top = hi[j] if clear else -np.inf; cnt = 0     # one signal per pullback
            m = end[j]
            if not today[j] or m < t0 or m > t1: continue
            K = D.atm(m) - s * 50 * Q["itm"]; op = D.opt(s, K, 0)
            if op is None: continue
            pc = float(op["c"][m])
            if not np.isfinite(pc): continue                                    # the contract did not trade in that minute
            pl = float(np.nanmin(op["l"][m - tf + 1: m + 1]))
            risk = pc - pl
            if not 0 < risk <= Q["max_stop"]: continue                          # a large stop: leave the trade
            out.append(opt_intent(s, m, K, 0, stop=pl, tgt=pc + max(Q["rr_t"] * risk, Q["tmin"])))
    return sorted(out, key=lambda x: x["m"])


@strat("R1-139-1", "1-minute pullback to the 9 EMA, trade with the trend, ITM option", "buy",
       P=dict(strike="sig", expiry="near", maxn=1, tx="15:15", tf=1, ema_n=9, away=5, pb=2, wait=3, itm=1, max_stop=10.0, rr_t=2.0, tmin=10.0,
              t_from="09:20", t_to="14:30"),
       notes="1-minute NIFTY with the 9 EMA. The price must first stay above the EMA for at least five whole candles and then fall back to touch it, with two or more "
             "red candles in the pullback; the first green candle that closes above the EMA, at most three candles after the touch, buys the call one strike in the "
             "money. The mirror below the EMA buys the put. The stop is the low of the option's own candle in that minute (no trade if it is over 10 rupees away), the "
             "target twice that risk and at least 10 rupees. One trade a day between 9:20 and 2:30 pm, out at 3:15 pm at the latest.",
       filled="How the trend is judged is not said: here it is the side of the EMA on which those five candles stood, yesterday's last ones included. Also ours: one "
              "strike in the money, 10 rupees as the largest stop, three candles after the touch (longer means the price keeps sticking to the EMA, which the trader "
              "avoids), the hours and one trade a day. The least target of 10 rupees is the trader's 10 to 15 points; they take no trade that only returns the 4 or 5 "
              "points it risks. For a put they once name a stop just above the candle's high: that fits NIFTY's candle, so for the bought put its own low is used. "
              "Leaving after a single candle with a gain of 7 to 8% is left out, as the target is close to that. An option's candle is made of one recorded price a "
              "minute here: its low, and with it the stop, is often only a few rupees away, and most trades are over within minutes.")
def _(D, Q): return _r139(D, Q)
