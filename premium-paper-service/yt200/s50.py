"""R1-036 (Bollinger Band and sloping EMA), R1-043-1 R1-043-2 R1-047-1 R1-047-2 (the first 30 minutes: break and retest, failed break, breakout, rejection at the
edge), R1-058 (20 EMA with the Supertrend as the exit): option buying on NIFTY's own chart."""
import numpy as np
from yt200.kit import strat, T, I, hl, sig_from


def _fire(D, s, e, lv, stop, until):
    """the buy-stop of an index level: first minute in (e, until] in which NIFTY trades beyond lv (s 1 above / -1 below);
    None if it trades through the stop first (the set-up is void) or never gets there"""
    for m in range(int(e) + 1, min(int(until), 374) + 1):
        h, l = D.H[m], D.L[m]
        if s > 0:
            if l <= stop: return None
            if h > lv: return m
        else:
            if h >= stop: return None
            if l < lv: return m
    return None


def _first30(D, Q):
    """the first candle of the day (09:15 to rng_end): (high, low, index of the first tf candle after it)"""
    b = T(Q["rng_end"]); hi, lo = hl(D, 0, b); return hi, lo, -(-b // Q["tf"])


# ------------------------------------------------------------------------------------------------------ R1-036
@strat("R1-036", "Candle where the outer Bollinger Band meets a sloping 60 EMA", "buy",
       P=dict(maxn=1, tf=3, ema_n=60, bb_n=20, bb_k=2.0, slope_n=1, near=0.0, cndl="color", fill_n=3, buf=0.0, rr_t=3.0, be_r=2.0,
              t_from="09:20", t_to="14:30"),
       notes="3-minute NIFTY candles with Bollinger Bands and the 60 EMA. The signal is a green candle that reaches across both the lower band and the 60 EMA while that EMA is rising: the ATM call of "
             "this week is bought when NIFTY passes the candle's high within the next three candles. The mirror, a red candle across both the upper band and a falling 60 EMA, buys the ATM put when its "
             "low is broken. The stop is the other end of the signal candle, the target three times that risk; once NIFTY is twice the risk in front, the stop goes to the entry price. One "
             "trade a day, out at 15:15.",
       filled="The video allows 3 or 5 minutes and an EMA of 60 or 30: 3 minutes and 60 are used. The bands keep their usual settings, 20 and 2, as the trader advises. The captions garble "
              "the spoken figures: 1:3 is inferred from the advice not to leave earlier even if the price turns back near 2.9, and 1:2 for moving the stop is the closest reading. What a "
              "'good candle' is stays open: here its colour must fit the trade; for the put the trader shows a shooting star. The EMA counts as rising or falling by its change from the "
              "candle before. The strike is not said: ATM. That the buy order waits three candles and lapses when the stop is touched first, one trade a day, entries from 9:20 to 14:30 "
              "and the exit at 15:15 are ours.")
def _(D, Q):
    """3-minute NIFTY: EMA 60 rising, a green candle whose range takes in both the lower Bollinger band and the EMA; buy-stop
    above its high, stop below its low, target 1:3, stop to cost at 1:2. Puts mirror it at the upper band with a falling EMA."""
    tf = Q["tf"]; B = D.bars(tf); em = D.ind("ema", tf, Q["ema_n"]); lob, _, hib = D.ind("bb", tf, Q["bb_n"], Q["bb_k"])
    t0, t1 = T(Q["t_from"]), T(Q["t_to"]); k = Q["slope_n"]; nr = Q["near"]; out = []
    for j in range(k, B.n):
        e = int(B.e[j])
        if e < t0: continue
        if e > t1: break
        o, h, l, c = B.o[j], B.h[j], B.l[j], B.c[j]
        if not (np.isfinite(c) and np.isfinite(em[j]) and np.isfinite(em[j - k]) and np.isfinite(lob[j]) and h > l): continue
        for s in (1, -1):
            band = lob[j] if s > 0 else hib[j]
            if s * (em[j] - em[j - k]) <= 0: continue                          # EMA rising for a call, falling for a put
            if not (l - nr <= min(band, em[j]) and h + nr >= max(band, em[j])): continue   # band, EMA and candle at one place
            if Q["cndl"] == "color" and s * (c - o) <= 0: continue
            if Q["cndl"] == "wick" and ((min(o, c) - l) if s > 0 else (h - max(o, c))) < 0.5 * (h - l): continue
            lv = h if s > 0 else l; stop = l - Q["buf"] if s > 0 else h + Q["buf"]
            m = _fire(D, s, e, lv, stop, min(e + Q["fill_n"] * tf, t1))
            if m is None: continue
            it = I(D, s, m, stop, rr=Q["rr_t"], ref=lv, tag="lower band and rising EMA" if s > 0 else "upper band and falling EMA")
            if Q["be_r"] > 0: it["ibe"] = float(Q["be_r"])
            out.append(it)
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-043-1
@strat("R1-043-1", "Break and retest of the first 30 minutes, 10 EMA and RSI", "buy",
       P=dict(maxn=1, tf=3, rng_end="09:45", ema_n=10, rsi_n=14, rsi_lvl=50, slope_n=1, tol=0.0, wait=2, fill_n=3, buf=0.0,
              rr_t=3.0, be_r=2.0, t_to="14:30"),
       notes="NIFTY's high and low from 9:15 to 9:45 are marked, then 3-minute candles are read; the first one that closes outside this range sets the day's side. After a close above the "
             "high the price must come back to it, and the candle that touches it or one of the next two must be green and close above it, with a rising 10 EMA and RSI above 50. The ATM "
             "call of this week is bought when NIFTY passes that candle's high; the mirror under the low buys the ATM put. The stop is the lowest point of the retest (for a put the "
             "highest), the target three times that risk, and at twice the risk the stop goes to the entry price. If a step fails, there is no trade that day.",
       filled="The captions garble several figures: the 10 EMA and the target of 1:3 are taken from the video's title, RSI 50 and the move of the stop at 1:2 are the closest reading. The "
              "RSI length is not said: 14. The retest is a touch of the broken high or low; the written description speaks of a retest of the 10 EMA, but the video itself shows the level. "
              "The EMA counts as rising or falling by its change from the candle before. The strike is not said: ATM. That the buy order waits three candles and lapses when the stop is "
              "touched first, the last entry at 14:30 and the exit at 15:15 are ours. The trader's second way, the failed break, is a strategy of its own here.")
def _(D, Q):
    """the first break of the 09:15-09:45 range on 3 minutes, then a retest of the level and, within two candles, a candle of the
    trade's colour closing beyond it with the 10 EMA sloping that way and RSI past 50: buy-stop beyond that candle. Stop the
    retest's extreme, target 1:3, stop to cost at 1:2. Only the first break of the day counts."""
    tf = Q["tf"]; B = D.bars(tf); hi, lo, j0 = _first30(D, Q)
    if not (np.isfinite(hi) and np.isfinite(lo)): return []
    em = D.ind("ema", tf, Q["ema_n"]); rs = D.ind("rsi", tf, Q["rsi_n"]); t1 = T(Q["t_to"]); k = Q["slope_n"]
    side = 0; r = None
    for j in range(max(j0, k), B.n):
        e = int(B.e[j])
        if e > t1: break
        if not np.isfinite(B.c[j]): continue
        if side == 0:                                                         # the first close beyond the range
            if B.c[j] > hi: side = 1
            elif B.c[j] < lo: side = -1
            continue
        s = side; lvl = hi if s > 0 else lo
        if r is None:                                                         # the retest: price trades back to the level
            if (s > 0 and B.l[j] <= hi + Q["tol"]) or (s < 0 and B.h[j] >= lo - Q["tol"]): r = j
            else: continue
        if j > r + Q["wait"]: return []                                       # no confirmation candle: no trade that day
        if not (np.isfinite(em[j]) and np.isfinite(em[j - k]) and np.isfinite(rs[j])): continue
        ok = s * (B.c[j] - B.o[j]) > 0 and s * (B.c[j] - lvl) > 0 and s * (em[j] - em[j - k]) > 0 and \
            (rs[j] > Q["rsi_lvl"] if s > 0 else rs[j] < 100 - Q["rsi_lvl"])
        if not ok: continue
        if s > 0: stop = float(np.nanmin(B.l[r: j + 1])) - Q["buf"]; lv = float(B.h[j])
        else: stop = float(np.nanmax(B.h[r: j + 1])) + Q["buf"]; lv = float(B.l[j])
        m = _fire(D, s, e, lv, stop, min(e + Q["fill_n"] * tf, t1))
        if m is None: return []
        it = I(D, s, m, stop, rr=Q["rr_t"], ref=lv, tag="retest of the 30-minute " + ("high" if s > 0 else "low"))
        if Q["be_r"] > 0: it["ibe"] = float(Q["be_r"])
        return [it]
    return []


# ------------------------------------------------------------------------------------------------------ R1-043-2
@strat("R1-043-2", "Failed break of the first 30 minutes, entry on the swing break", "buy",
       P=dict(maxn=1, tf=3, rng_end="09:45", min_rng=0.0, tol=0.0, trig="swing", buf=0.0, rr_t=3.0, t_to="14:30"),
       notes="NIFTY's high and low from 9:15 to 9:45 are marked, then 3-minute candles are read; only the first break of this range counts. If a candle closes above the high and a later "
             "one closes back under it, the break has failed; the price must then rise to the high once more and be turned away by a red candle that closes below it. The ATM put of this "
             "week is bought only when NIFTY falls under the lowest point since the price came back into the range; the mirror at the low buys the ATM call. The stop is the high of the "
             "candle that was turned away (for a call its low), the target three times that risk. One trade a day, out at 15:15.",
       filled="The stop of the put is only shown on the screen: the high of the rejection candle is used, the mirror of the call's spoken stop. The target may be a level drawn on the screen or a multiple of "
              "the risk: the multiple is used, 1:3 as in the video's title, since the captions garble the figure. The trader brings this up for a very large first candle but takes it after a normal "
              "one too, so the size does not matter here. If the stop is touched before the entry, the next rejection can set the trade up again. The strike is not said: ATM. One trade a day, "
              "the last entry at 14:30 and the exit at 15:15 are ours.")
def _(D, Q):
    """failed break of the first 30-minute range on 3 minutes: after a close beyond the level and a close back inside, price
    returns to the level and is rejected; enter on the break of the latest swing (low for the put after a failed break up, high for
    the call after a failed break down); stop the rejection candle's extreme; target 1:3."""
    tf = Q["tf"]; B = D.bars(tf); hi, lo, j0 = _first30(D, Q)
    if not (np.isfinite(hi) and np.isfinite(lo)) or hi - lo < Q["min_rng"]: return []
    t1 = T(Q["t_to"]); tol = Q["tol"]; side = 0; f = None; out = []
    for j in range(j0, B.n):
        e = int(B.e[j])
        if e > t1: break
        c = B.c[j]
        if not np.isfinite(c): continue
        if side == 0:                                                         # the first close beyond the range
            if c > hi: side = 1
            elif c < lo: side = -1
            continue
        if f is None:                                                         # the break fails: a close back inside
            if (side > 0 and c < hi) or (side < 0 and c > lo): f = j
            continue
        s = -side
        if side > 0:                                                          # back up to the high and rejected: put
            if not (B.h[j] >= hi - tol and c < hi and c < B.o[j]): continue
            stop = float(B.h[j]) + Q["buf"]; lv = float(np.nanmin(B.l[f: j + 1])) if Q["trig"] == "swing" else float(B.l[j])
        else:                                                                 # back down to the low and supported: call
            if not (B.l[j] <= lo + tol and c > lo and c > B.o[j]): continue
            stop = float(B.l[j]) - Q["buf"]; lv = float(np.nanmax(B.h[f: j + 1])) if Q["trig"] == "swing" else float(B.h[j])
        if not (np.isfinite(lv) and s * (lv - stop) > 0): continue
        m = _fire(D, s, e, lv, stop, t1)
        if m is None: continue
        out.append(I(D, s, m, stop, rr=Q["rr_t"], ref=lv, tag="failed break of the 30-minute " + ("high" if s < 0 else "low")))
        break
    return out


# ------------------------------------------------------------------------------------------------------ R1-047-1
@strat("R1-047-1", "Breakout of the first 30-minute candle on a 5-minute close", "buy",
       P=dict(maxn=2, tf=5, rng_end="09:45", t_to="11:00", fill_n=1, buf=0.0, rr_t=2.0, r2=0.0),
       notes="The first 30-minute NIFTY candle (9:15 to 9:45) is boxed, whatever its colour. A green 5-minute candle that closes above the box, not only with its wick, is the signal, and "
             "the ATM call of this week is bought when the next candle passes its high. The mirror, a red candle that closes below the box and has its low broken by the next one, buys "
             "the ATM put. The stop is the other end of the signal candle, the target twice that risk. Entries from 9:45 to 11:00, at most two trades a day, out at 15:15.",
       filled="The strike is not said: ATM; one example shows a 26,000 put. The trader wants at least 1:2 and then trails the stop from the entry price on; no distance for the trailing is given, so everything is "
              "sold at 1:2. If the next candle does not pass the end of the signal candle, or touches the stop first, the signal lapses, and a new one needs a close back inside the box first. 'Finished by "
              "11:00' is read as no new trade after 11:00; an open one may run until 15:15. 'One trade a day, two at most' is played as two.")
def _(D, Q):
    """5-minute NIFTY after 09:45: a green candle closing above the first 30-minute high (red below the low); enter when the next
    candle trades beyond it; stop its other end; target 1:2."""
    tf = Q["tf"]; B = D.bars(tf); hi, lo, j0 = _first30(D, Q)
    if not (np.isfinite(hi) and np.isfinite(lo)): return []
    t1 = T(Q["t_to"]); au = ad = True; out = []
    for j in range(j0, B.n):
        e = int(B.e[j])
        if e > t1: break
        c = B.c[j]
        if not np.isfinite(c): continue
        for s in (1, -1):
            if not (au if s > 0 else ad): continue
            if s * (c - B.o[j]) <= 0 or s * (c - (hi if s > 0 else lo)) <= 0: continue   # a body close beyond, not a wick
            if s > 0: au = False
            else: ad = False
            lv = float(B.h[j] if s > 0 else B.l[j]); stop = float(B.l[j] - Q["buf"] if s > 0 else B.h[j] + Q["buf"])
            m = _fire(D, s, e, lv, stop, min(e + Q["fill_n"] * tf, t1))
            if m is None: continue
            it = I(D, s, m, stop, rr=Q["rr_t"], ref=lv, tag="close " + ("above" if s > 0 else "below") + " the first 30 minutes")
            if Q["r2"] > 0: it.update(itgt2=lv + s * Q["r2"] * abs(lv - stop), ibe=float(Q["rr_t"]))
            out.append(it)
        if c <= hi: au = True                                                 # a new break needs a close back inside first
        if c >= lo: ad = True
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-047-2
@strat("R1-047-2", "Rejection at the edge of the first 30-minute candle", "buy",
       P=dict(maxn=2, tf=5, rng_end="09:45", t_to="11:00", tol=0.0, fill_n=1, buf=5.0, rr_t=2.0, tgt="rr", r2=0.0),
       notes="The first 30-minute NIFTY candle (9:15 to 9:45) is boxed; its high works as resistance, its low as support. A 5-minute candle that reaches the high but closes inside the box is the signal for the "
             "ATM put of this week, bought when the next candle falls below its low. A candle that reaches the low, or breaks it for a while, and closes inside the box buys the ATM call when the next "
             "candle passes its high. The stop is 5 NIFTY points beyond the signal candle, the target twice the risk. Entries from 9:45 to 11:00, at most two trades a day, out at 15:15.",
       filled="How near to the edge counts is not said: the candle must touch it. The stop is said to lie a few points beyond the candle: 5 here; in one example it was 20 points from the entry with the candle's high 12 "
              "points away. The trader's final target is the other edge of the box, the first one at least 1:2: everything is sold at 1:2, and trailing the stop from the entry price on is left out, "
              "as no distance is given. The strike is not said: ATM. If the next candle does not pass the end of the signal candle, or touches the stop first, the signal lapses. 'Finished by 11:00' is read "
              "as no new trade after 11:00. 'One trade a day, two at most' is played as two.")
def _(D, Q):
    """5-minute NIFTY after 09:45: a candle that reaches the first 30-minute high and closes back inside -> put when the next
    candle trades below its low; at the low -> call above its high. Stop a few points beyond the candle; target 1:2."""
    tf = Q["tf"]; B = D.bars(tf); hi, lo, j0 = _first30(D, Q)
    if not (np.isfinite(hi) and np.isfinite(lo)): return []
    t1 = T(Q["t_to"]); tol = Q["tol"]; out = []
    for j in range(j0, B.n):
        e = int(B.e[j])
        if e > t1: break
        c = B.c[j]
        if not (np.isfinite(c) and lo < c < hi): continue                     # the candle closes inside the box
        for s in (1, -1):
            if s < 0 and not B.h[j] >= hi - tol: continue                     # at the top (resistance)
            if s > 0 and not B.l[j] <= lo + tol: continue                     # at the bottom (support), also after a failed break
            lv = float(B.h[j] if s > 0 else B.l[j]); stop = float(B.l[j] - Q["buf"] if s > 0 else B.h[j] + Q["buf"])
            m = _fire(D, s, e, lv, stop, min(e + Q["fill_n"] * tf, t1))
            if m is None: continue
            edge = hi if s > 0 else lo; tag = "turned back at the 30-minute " + ("low" if s > 0 else "high")
            if Q["tgt"] == "edge" and s * (edge - lv) > 0: it = I(D, s, m, stop, tgt=edge, ref=lv, tag=tag)
            else: it = I(D, s, m, stop, rr=Q["rr_t"], ref=lv, tag=tag)
            if Q["r2"] > 0: it.update(itgt2=lv + s * Q["r2"] * abs(lv - stop), ibe=float(Q["rr_t"]))
            out.append(it)
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R1-058
@strat("R1-058", "20 EMA cross or bounce entry, Supertrend 10/1 exit", "buy",
       P=dict(maxn=1, tf=5, ema_n=20, st_n=10, st_k=1.0, sl_pts=20.0, tgt=40.0, fix_tgt=False, wait=2, bounce=True, wick=0.5,
              chop_n=3, big=0.0, t_from="09:20", t_to="14:30"),
       notes="5-minute NIFTY candles with the 20 EMA and Supertrend (10, 1). The signal is a candle that closes across the EMA, or one that comes back to it and is turned away with a "
             "wick of at least half the candle; the ATM call of this week (above the EMA) or put (below it) is bought when the first minute of the next candle goes the trade's way, else "
             "in the candle after that. The stop is 20 NIFTY points away, or at the low of the signal candle (for a put its high) if that is farther; once NIFTY is 40 points in front, it "
             "goes to the entry price. The option is sold when a candle closes across the Supertrend line, against the trade. One trade a day, out at 15:15.",
       filled="The trader speaks of 20 and 40 points and also of Rs 20 and Rs 40: NIFTY points are used. 'Wait 10 to 15 seconds and enter only if it moves your way' is one minute here, "
              "the shortest step recorded; if the entry comes one candle later, the candle in between counts for the stop as well. The target of 40 points is pushed on in a rally: here "
              "the stop goes to the entry price at that point and the Supertrend ends the trade; raising stop and target further by hand every 10 minutes or so is left out. 'No trade "
              "while the price hugs the average' is played as: no signal when a candle closed across the EMA during the three candles before. The advice to wait after a very large candle "
              "comes without a size and is left out. The strike is not said: ATM. One trade a day, entries from 9:20 to 14:30 and the exit at 15:15 are ours.")
def _(D, Q):
    """5-minute NIFTY: a close across the 20 EMA (or a rejection candle off it); enter on the next candle (or the one after)
    once it starts moving the trade's way; stop 20 points or the previous candle's extreme, whichever is wider; out on a 5-minute
    close across Supertrend (10, 1); the 40-point target is pushed on: the stop goes to cost there."""
    tf = Q["tf"]; B = D.bars(tf); em = D.ind("ema", tf, Q["ema_n"]); _, dr = D.ind("st", tf, Q["st_n"], Q["st_k"])
    t0, t1 = T(Q["t_from"]), T(Q["t_to"]); n = B.n
    with np.errstate(invalid="ignore"):
        side = np.sign(B.c - em)
        fdn = np.zeros(n, bool); fup = np.zeros(n, bool)
        fdn[1:] = (dr[1:] < 0) & (dr[:-1] > 0); fup[1:] = (dr[1:] > 0) & (dr[:-1] < 0)   # Supertrend flips = a close across its line
    sx = {1: sig_from(D, tf, fdn), -1: sig_from(D, tf, fup)}
    atr = D.ind("atr", tf, 14) if Q["big"] > 0 else None; out = []
    for j in range(1, n):
        e = int(B.e[j])
        if e < t0: continue
        if e > t1: break
        if not (np.isfinite(B.c[j]) and np.isfinite(em[j]) and np.isfinite(B.c[j - 1]) and np.isfinite(em[j - 1])): continue
        o, h, l, c = B.o[j], B.h[j], B.l[j], B.c[j]
        for s in (1, -1):
            cross = s * (c - em[j]) > 0 and s * (B.c[j - 1] - em[j - 1]) <= 0
            bnc = False
            if Q["bounce"] and not cross and h > l:                           # back to the EMA and rejected off it, still on its side
                wk = (min(o, c) - l) if s > 0 else (h - max(o, c)); tch = l <= em[j] if s > 0 else h >= em[j]
                bnc = s * (B.c[j - 1] - em[j - 1]) > 0 and s * (c - em[j]) > 0 and tch and wk >= Q["wick"] * (h - l)
            if not (cross or bnc): continue
            if Q["chop_n"] > 0 and any(side[x] * side[x - 1] < 0 for x in range(max(1, j - Q["chop_n"]), j)): continue   # sideways
            if cross and atr is not None and np.isfinite(atr[j]) and h - l > Q["big"] * atr[j]: continue
            for k in range(j + 1, min(j + Q["wait"], n - 1) + 1):
                a = int(B.a[k])
                if a > t1: break
                if k > j + 1 and not (np.isfinite(B.c[k - 1]) and s * (B.c[k - 1] - em[k - 1]) > 0): break   # closed back across
                if not (np.isfinite(D.C[a]) and np.isfinite(D.O[a])) or s * (D.C[a] - D.O[a]) <= 0: continue
                ref = float(D.C[a]); tag = "closed across the EMA" if cross else "turned back at the EMA"
                stop = min(ref - Q["sl_pts"], float(np.nanmin(B.l[j:k]))) if s > 0 else max(ref + Q["sl_pts"], float(np.nanmax(B.h[j:k])))
                R = abs(ref - stop)
                if Q["fix_tgt"]: it = I(D, s, a, stop, pts=Q["tgt"], ref=ref, sig=sx[s], tag=tag)
                else: it = I(D, s, a, stop, ref=ref, ibe=Q["tgt"] / R, sig=sx[s], tag=tag)
                out.append(it); break
    return sorted(out, key=lambda x: x["m"])
