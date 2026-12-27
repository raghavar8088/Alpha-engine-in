"""R1-061 (Fibonacci lines on the premium chart), R1-067 (first two 10-minute candles), R1-073-1 (yesterday's point of control) and R1-112 (back inside the
Bollinger Band)."""
import numpy as np

from yt200.kit import strat, T, I, sig_from, opt_bars, opt_intent, NAN


# ------------------------------------------------------------------------------------------------------ R1-061
def _fib_levels(h, l, lv):
    """Fibonacci levels over one stretch of an option's minutes (h, l arrays): TradingView puts 0 at the end of the move and 1 at
    its start, so after a rise (low first, high later) level x = high - x * range, after a fall level x = low + x * range"""
    if not np.isfinite(h).any() or not np.isfinite(l).any(): return None
    H, L = float(np.nanmax(h)), float(np.nanmin(l)); R = H - L
    if not R > 0: return None
    up = int(np.nanargmax(h)) > int(np.nanargmin(l))
    return [H - x * R if up else L + x * R for x in lv]


@strat("R1-061", "Previous-day Fibonacci 0.5/0.7 cross and retest on the premium chart", "buy",
       P=dict(strike="sig", expiry="near", maxn=1, tf=5, lv="0.5,0.7", tol=0.0, sl=10.0, tp=22.0, far=True, far_t="11:30",
              t_from="09:20", t_to="14:30"),
       notes="Watched are the 5-minute premium charts of this week's call and put at the strike nearest to yesterday's NIFTY close. On each, a Fibonacci is drawn over the option's "
             "range of yesterday, in the direction of that day's move, and its 0.5 and 0.7 lines are used. When a candle has come from below and closed above one of these lines, "
             "and a later candle dips back to the line and closes above it, that option is bought; without this retest there is no trade. Stop 10 rupees, target 22 rupees; one "
             "trade a day, entries from 9:20 to 14:30, out at 15:15. If the option opens outside yesterday's range, the lines are drawn anew at 11:30 from today's prices, and only "
             "what happens after that counts.",
       filled="The strike is not named: the one nearest to yesterday's NIFTY close, because the lines are drawn before the open. The trader waits until 11:30 when the lines are far "
              "from the price, as after a gap down: here, when the option opens outside yesterday's range. As the target 22 points are used; 25 and 30 are also mentioned. An option "
              "candle on this desk is made of one recorded price a minute, so a short dip to a line can be missed. The trader says that there is nothing to win below 0.5, but also "
              "buys at 0.7 for the way to 0.5: both lines are played. Left out: the setup that the trader first wants to see on the index, because it is not explained. One trade a "
              "day and the hours are ours.")
def _(D, Q):
    if not np.isfinite(D.PC): return []
    K = D.atm(0, px=D.PC); tf = Q["tf"]; lv = [float(x) for x in Q["lv"].split(",")]
    t0, t1 = T(Q["t_from"]), T(Q["t_to"]); out = []
    for s in (1, -1):
        o = D.opt(s, K, 0); p = D.opt_prev(s, K, 0, 1)
        if o is None or p is None: continue
        levels = _fib_levels(np.asarray(p["h"], float), np.asarray(p["l"], float), lv); start = t0; arm0 = 0
        f = np.flatnonzero(np.isfinite(o["c"]))
        if levels is None or not len(f): continue
        first = float(o["o"][f[0]]) if np.isfinite(o["o"][f[0]]) else float(o["c"][f[0]])
        lo_y, hi_y = float(np.nanmin(p["l"])), float(np.nanmax(p["h"]))
        if Q["far"] and not lo_y <= first <= hi_y:                   # opened outside yesterday's range: levels out of reach
            a = T(Q["far_t"])                                        # wait to 11:30 and draw over today's move so far
            levels = _fib_levels(np.asarray(o["h"][:a], float), np.asarray(o["l"][:a], float), lv); start = max(t0, a); arm0 = a
            if levels is None: continue
        ob = opt_bars(o, tf); C, Lo, A, Ee = ob["c"].tolist(), ob["l"].tolist(), (ob["e"] - tf + 1).tolist(), ob["e"].tolist()
        armed = [False] * len(levels); prev = NAN; hit = None
        for j in range(ob["n"]):
            c, l = C[j], Lo[j]
            if not np.isfinite(c): continue
            if Ee[j] > t1: break
            for i, L_ in enumerate(levels):
                if armed[i]:
                    if c < L_: armed[i] = False                      # closed back below: the cross failed
                    elif l <= L_ + Q["tol"] and Ee[j] >= start:
                        hit = j; break                               # the retest held: entry at this close
                elif np.isfinite(prev) and prev <= L_ < c and A[j] >= arm0:
                    armed[i] = True                                  # cross and close above the level
            if hit is not None: break
            prev = c
        if hit is not None:
            out.append(opt_intent(s, Ee[hit], K, 0, pstop_pts=Q["sl"], ptgt_pts=Q["tp"]))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-067
@strat("R1-067", "Break of the smaller body of the first two 10-minute candles", "buy",
       P=dict(maxn=1, tf=10, mode="close", sl_close=True, rr_t=1.0, t_to="14:30"),
       notes="Nothing is done before 9:35. Of the first two 10-minute NIFTY candles, the one with the smaller body gives two lines, the top and the bottom of that body; wicks and colour "
             "do not matter. The first 10-minute candle after them that closes above the top buys the ATM call, one that closes below the bottom the ATM put. The trade is closed when a "
             "10-minute candle closes beyond the opposite line; the target is as far from the entry as that line (1:1). One trade a day, entries from 9:45 to 14:30, out at 15:15.",
       filled="The strike and the expiry are not named: ATM of this week. Whether the breakout needs a candle's close is not said: it does here. The trader speaks of a red candle closing "
              "at the stop line of a call (a green one for a put): any candle that closes beyond the line counts. Left out: selling half at 1:1 and trailing the rest, which is meant for "
              "large quantities; a smaller target for trades against the market's trend, because no size is given; and a second trade on the same day, which the trader calls risky. "
              "The last entry time is ours.")
def _(D, Q):
    tf = Q["tf"]; B = D.bars(tf)
    if B.n < 3 or not (np.isfinite(B.c[0]) and np.isfinite(B.c[1])): return []
    b0, b1 = abs(B.c[0] - B.o[0]), abs(B.c[1] - B.o[1]); j0 = 1 if b1 < b0 else 0
    top, bot = float(max(B.o[j0], B.c[j0])), float(min(B.o[j0], B.c[j0]))
    a, t1 = int(B.a[2]), T(Q["t_to"])
    if Q["mode"] == "touch":
        hit = None
        for m in range(a, min(t1, 374) + 1):
            u, d = D.H[m] > top, D.L[m] < bot
            if u and d: hit = ((1 if D.C[m] >= D.O[m] else -1), m); break
            if u: hit = (1, m); break
            if d: hit = (-1, m); break
        if hit is None: return []
        s, m = hit; ref = top if s > 0 else bot; R = top - bot
        if not R > 0.5: return []
    else:
        hit = None
        for j in range(2, B.n):
            e = int(B.e[j])
            if e > t1: break
            if not np.isfinite(B.c[j]): continue
            if B.c[j] > top: hit = (1, e, float(B.c[j])); break
            if B.c[j] < bot: hit = (-1, e, float(B.c[j])); break
        if hit is None: return []
        s, m, ref = hit; R = abs(ref - (bot if s > 0 else top))
    stop = bot if s > 0 else top; tgt = ref + s * Q["rr_t"] * R
    if Q["sl_close"]:
        with np.errstate(invalid="ignore"): sg = sig_from(D, tf, (B.c < bot) if s > 0 else (B.c > top))
        return [I(D, s, m, None, tgt=tgt, ref=ref, sig=sg)]
    return [I(D, s, m, stop, tgt=tgt, ref=ref)]


# ------------------------------------------------------------------------------------------------------ R1-073-1
def _prof(D, wt, rows, va):
    """yesterday's fixed-range profile over its whole session -> (point of control, value area high, value area low) or None. NIFTY has no volume: each minute is
    weighted by the volume of yesterday's this-week options at its 09:15 ATM +-2 strikes (wt 'opt'; 'tpo' = every minute counts
    1), spread evenly over the rows its high-low covers; `rows` rows from the low to the high of the day; value area `va`."""
    k = ("prof", wt, rows, va)
    if k in D._oc: return D._oc[k]
    X = D.prev_minutes(1); H, L = X[:, 1], X[:, 2]; ok = np.isfinite(H) & np.isfinite(L); r = None
    if ok.sum() >= 30:
        w = np.ones(375)
        if wt == "opt":
            Y = D.prev(1)
            if Y is not None and np.isfinite(Y.Cf[0]):
                v = np.zeros(375); K0 = Y.atm(0)
                for K in range(K0 - 100, K0 + 101, 50):
                    for cp in (1, -1):
                        o = Y.opt(cp, K, 0)
                        if o is not None: v += np.nan_to_num(np.asarray(o["v"], float))
                if v[ok].sum() > 0: w = v
        lo, hi = float(L[ok].min()), float(H[ok].max()); step = (hi - lo) / rows
        if step > 0:
            i0 = np.clip(((L[ok] - lo) / step).astype(int), 0, rows - 1); i1 = np.clip(((H[ok] - lo) / step).astype(int), 0, rows - 1)
            per = w[ok] / (i1 - i0 + 1); dif = np.zeros(rows + 1); np.add.at(dif, i0, per); np.add.at(dif, i1 + 1, -per)
            p = np.cumsum(dif)[:rows]; c = int(np.argmax(p)); a = b = c; acc = p[c]; tot = p.sum()
            while acc < va * tot and (a > 0 or b < rows - 1):
                up = p[b + 1] if b < rows - 1 else -1.0; dn = p[a - 1] if a > 0 else -1.0
                if up >= dn: b += 1; acc += up
                else: a -= 1; acc += dn
            r = (lo + (c + 0.5) * step, lo + (b + 1) * step, lo + a * step)
    D._oc[k] = r; return r


def _stop_kw(D, s, stop, close_stop):
    """the stop beyond the signal candle: only on a 5-minute close beyond it (exit signal), or a NIFTY touch"""
    if close_stop:
        B = D.bars(5)
        with np.errstate(invalid="ignore"): return None, sig_from(D, 5, (B.c < stop) if s > 0 else (B.c > stop))
    return stop, None


@strat("R1-073-1", "Previous-day point of control cross after the first three 5-minute candles", "buy",
       P=dict(maxn=1, wt="opt", rows=60, va=0.70, skip=3, rr_t=3.0, sl_close=True, max_rng=None, last="13:30"),
       notes="Yesterday's volume profile gives the price with the most volume, the point of control, and around it the value area with 70% of the volume. Only when yesterday closed inside "
             "this area is the point of control watched today, on 5-minute NIFTY candles. From the day's fourth candle on, a candle that touches it and closes above it buys the ATM call, "
             "one that touches it and closes below it the ATM put. The trade is closed when a 5-minute candle closes beyond the signal candle's low (high for the put), a wick alone does "
             "not count; the target is three times that risk. One trade a day, entries until 13:30, out at 15:15.",
       filled="The video names no option: the ATM option is bought, this week's expiry. NIFTY has no volume of its own: each minute of yesterday counts with the contracts traded in that week's options near "
              "the money (all minutes alike if those are missing), so the lines can lie a little beside the trader's. The 60 price rows and the 70% are the video's. The end of the entries "
              "at 13:30 comes from its second setup, where 1:40 pm is called too late. Very large signal candles should be left out, but no size is given: none is. A red candle as an "
              "extra confirmation for the put is optional in the video and not asked for here. How far to ride beyond 1:3 is left to everyone: everything is sold at 1:3. One trade a "
              "day is ours.")
def _(D, Q):
    pr = _prof(D, Q["wt"], Q["rows"], Q["va"])
    if pr is None or not np.isfinite(D.PC): return []
    poc, vah, val = pr
    if not val <= D.PC <= vah: return []                             # yesterday closed outside its value area
    B = D.bars(5); last = T(Q["last"]); out = []
    for j in range(Q["skip"], B.n):
        e = int(B.e[j])
        if e > last: break
        c = B.c[j]
        if not np.isfinite(c) or not B.l[j] <= poc <= B.h[j] or c == poc: continue
        if Q["max_rng"] is not None and B.h[j] - B.l[j] > Q["max_rng"]: continue
        s = 1 if c > poc else -1; stop = float(B.l[j] if s > 0 else B.h[j]); R = abs(c - stop)
        if not R > 0: continue
        st, sg = _stop_kw(D, s, stop, Q["sl_close"]); kw = {"sig": sg} if sg is not None else {}
        out.append(I(D, s, e, st, tgt=float(c + s * Q["rr_t"] * R), **kw))
    return out


# ------------------------------------------------------------------------------------------------------ R1-112
@strat("R1-112", "1-minute break back inside the Bollinger Band, 1:3 target", "buy",
       P=dict(maxn=3, bb_n=20, bb_k=2.0, mode="card", rr_t=3.0, wait=None, t_from="09:16", t_to="14:30"),
       notes="On 1-minute NIFTY candles with Bollinger Bands. Put: a green candle closes above the upper band and the next one, a red candle, closes back inside; when NIFTY breaks the green "
             "candle's low, the ATM put is bought, with the stop at the green candle's high. Call: a red candle closes below the lower band and the next one, a green candle, closes back "
             "inside; when NIFTY breaks the green candle's high, the ATM call is bought, with the stop at the red candle's low. The target is three times the risk. At most three trades a "
             "day, one at a time, entries from 9:16 to 14:30, out at 15:15.",
       filled="The settings of the bands are not said: the usual 20 candles and 2 standard deviations. The expiry is not said either: this week's. Going outside means a close beyond the band, and the candle that brings the price back "
              "must be the very next one. The stop of the call is not said (13 points in the example): it mirrors the put's. For the put the trader first names the low of the green candle "
              "as the trigger, later that of the red one: the first is played. The break may come at any later time, as long as NIFTY has not passed the stop level before; when it "
              "ends the minute of the break less than 2 points from the stop, there is no trade. Three trades a day (the trader speaks of two or three in half an hour to an hour) and the "
              "hours are ours. Trailing the rest for a bigger move is optional in the video and left out.")
def _(D, Q):
    lo, _, hi = D.ind("bb", 1, Q["bb_n"], Q["bb_k"]); t0, t1 = T(Q["t_from"]), T(Q["t_to"]); md = Q["mode"]
    O, H, L, C = D.O.tolist(), D.H.tolist(), D.L.tolist(), D.C.tolist(); lo, hi = lo.tolist(), hi.tolist(); out = []
    for j in range(1, min(t1, 374) + 1):
        c0, c1 = C[j - 1], C[j]
        if not (np.isfinite(c0) and np.isfinite(c1) and np.isfinite(hi[j - 1]) and np.isfinite(hi[j])): continue
        if c0 > O[j - 1] and c0 > hi[j - 1] and c1 < O[j] and c1 < hi[j]:
            s = -1; stop = H[j - 1]; trig = L[j] if md == "back" else L[j - 1]        # the low of the green candle that went outside
        elif c0 < O[j - 1] and c0 < lo[j - 1] and c1 > O[j] and c1 > lo[j]:
            s = 1; stop = L[j - 1]; trig = H[j - 1] if md == "out" else H[j]           # the high of the green candle that came back inside
        else: continue
        if not s * (trig - stop) > 0: continue
        m = None
        if md != "back" and s * ((L[j] if s < 0 else H[j]) - trig) > 0: m = j         # the break came inside the re-entry candle
        else:
            end = min(t1, 374) if Q["wait"] is None else min(t1, 374, j + Q["wait"])
            for q in range(j + 1, end + 1):
                if (s < 0 and H[q] > stop) or (s > 0 and L[q] < stop): break           # the stop traded first: set-up void
                if (s < 0 and L[q] < trig) or (s > 0 and H[q] > trig): m = q; break
        if m is None or m < t0 or s * (C[m] - stop) < 2: continue                      # NIFTY is back at the stop when the minute ends
        R = abs(trig - stop); out.append(I(D, s, m, float(stop), tgt=float(trig + s * Q["rr_t"] * R), ref=float(trig)))
    return sorted(out, key=lambda x: x["m"])
