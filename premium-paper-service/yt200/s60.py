"""R1-071 (a put after a morning rise, 9 EMA) and R1-074-1, R1-074-2 (the day's opening swing: its Fibonacci pullback, or its break when no pullback comes)."""
import numpy as np
from yt200.kit import strat, T, I


# ------------------------------------------------------------------------------------------------ 071: 9 EMA close after a rise
def _r071(D, Q):
    """After a visible rise above the day's open, the first red tf candle that closes below the EMA is the put. The mirror (a fall, then
    a green close above the EMA: call) is returned too; P's side="put" keeps only the taught side."""
    tf = Q["tf"]; B = D.bars(tf); em = D.ind("ema", tf, Q["ema_n"]); tb = T(Q["top_by"]); out = []
    if not (np.isfinite(B.o[0]) and np.isfinite(B.c[0])): return []
    for s in (-1, 1):
        u = -s                                                          # +1: a rise came first (put), -1: a fall (call); all prices x u
        X, Y = (B.h, B.l) if u > 0 else (-B.l, -B.h); O, C, EM = u * B.o, u * B.c, u * em
        Xm = D.H if u > 0 else -D.L; need = Q["up"] / 100 * abs(O[0])
        top, base, lo, jt = X[0], Y[0], Y[0], 0                         # the day's top so far, the low before it, its candle
        for j in range(1, B.n):
            if not np.isfinite(C[j]): continue
            lo = min(lo, Y[j])
            if X[j] > top: top, base, jt = X[j], lo, j
            if not (C[j] < EM[j] and C[j - 1] >= EM[j - 1] and C[j] < O[j]): continue
            if top - O[0] < need or (Q["after1"] and jt == 0): continue             # no visible rise after the first candle
            if int(B.a[jt]) >= tb: continue                                         # the rise came after the first half of the day
            if top - C[j] > Q["give"] * (top - base): continue                      # entry too far below the top
            m = int(B.e[j]); st = X[j] + Q["buf"]
            if Q["pull"] > 0:                                           # the other way in: a pullback first (3 candles at most)
                lvl = C[j] + Q["pull"] * (X[j] - C[j]); m = None
                for q in range(int(B.e[j]) + 1, min(int(B.e[j]) + 3 * tf, 374) + 1):
                    if not np.isfinite(Xm[q]): continue
                    if Xm[q] >= st: break
                    if Xm[q] >= lvl: m = q; break
                if m is None: continue
            out.append(I(D, s, m, float(u * st), rr=Q["rr_t"], tag="close below the EMA" if s < 0 else "close above the EMA"))
    return sorted(out, key=lambda x: x["m"])


@strat("R1-071", "Put on a 5-minute close below the 9 EMA after a morning rise", "buy",
       P=dict(side="put", maxn=1, t0="09:20", t1="14:30", tf=5, ema_n=9, up=0.35, top_by="12:20", give=0.5, after1=True, buf=0.0, rr_t=2.0,
              pull=0.0),
       notes="5-minute NIFTY with the 9 EMA. NIFTY must first have risen visibly above the day's open. Then the first red candle that closes below the "
             "average, when the one before had closed at or above it, buys the ATM put of this week at its close. The stop is that candle's high and the "
             "target twice the risk, both watched on NIFTY. One trade a day, bought between 9:20 and 14:30 and sold by 15:15.",
       filled="The video names no option: the ATM put is bought, because the trade is called a short. Only this side is taught (the upward one is promised for "
              "another video), so no call is bought. How big the rise must be is not said: here NIFTY's high is at least 0.35% above the open. It must be made after "
              "the first candle, as a gap up alone does not count for the trader, and before 12:20, as they want the rise at the open or in the first half "
              "of the day. Entries far below the top are called weak: none is taken once more than half of the rise has been given back. These limits were "
              "read off the days shown in the video. The target is spoken as 1:2 to 1:3: 1:2 is used. Left out: waiting for a pullback before buying, "
              "which the trader allows as another way in; their own count uses the candle's close. The hours and one trade a day are ours.")
def _(D, Q): return _r071(D, Q)


# ------------------------------------------------------------------------------------ 074: Fibonacci on the opening swing, two entries
BRK = dict(big=2.0, retest=False, r1=2.0, r2=3.0)                       # R1-074-2's breakout rules, for R1-074-1's second trade


def _swing(D, Q):
    """The opening swing: the first candle's colour gives its direction, the first later candle of the other colour (body at
    least Q['doji'] of its range) ends it. -> None or (s, one, zero, k, ms, z): s -1 = first candle red (down swing, puts), +1 =
    green (up swing, calls); one = the swing's start (Fibonacci 1), zero = its end (Fibonacci 0), both known at the close of
    candle k; ms = the first minute from which a move back counts as the pullback; z = the minute it reaches Q['zone'] or None"""
    B = D.bars(Q["tf"])
    if not np.isfinite(B.c[0]) or B.c[0] == B.o[0]: return None
    s = 1 if B.c[0] > B.o[0] else -1
    for k in range(1, B.n):
        bd = B.c[k] - B.o[k]
        if np.isfinite(bd) and s * bd < 0 and abs(bd) >= Q["doji"] * (B.h[k] - B.l[k]): break
    else: return None
    e = int(B.e[k])
    if s < 0: one, zero, mz = float(np.nanmax(B.h[:k])), float(np.nanmin(B.l[:k + 1])), int(np.nanargmin(D.L[:e + 1]))
    else: one, zero, mz = float(np.nanmin(B.l[:k])), float(np.nanmax(B.h[:k + 1])), int(np.nanargmax(D.H[:e + 1]))
    if s * (zero - one) <= 0: return None
    ms = max(int(B.a[k]), mz + 1); lvl = zero + Q["zone"] * (one - zero)
    with np.errstate(invalid="ignore"): hit = np.flatnonzero((D.H[ms:] >= lvl) if s < 0 else (D.L[ms:] <= lvl))
    return s, one, zero, k, ms, (ms + int(hit[0]) if len(hit) else None)


def _stopped(D, it):
    """the minute NIFTY hits the intent's stop; None when its first target comes first, or neither by 15:15 (used only to allow
    the next trade of the day, whose own signal is later than that minute)"""
    s, a, b = it["s"], it["m"] + 1, T("15:15"); H, L = D.H[a:b], D.L[a:b]
    with np.errstate(invalid="ignore"):
        hs = (L <= it["istop"]) if s > 0 else (H >= it["istop"]); ht = (H >= it["itgt"]) if s > 0 else (L <= it["itgt"])
    i, k = np.flatnonzero(hs), np.flatnonzero(ht)
    return a + int(i[0]) if len(i) and not (len(k) and k[0] < i[0]) else None


def _conf(D, Q, sw, after, end):
    """the first confirming candle that ends after minute `after` and before minute `end`, once the pullback has reached the
    zone: it closes in the trade's colour and back below the 0.786 level (above, for calls) -> intent or None"""
    s, one, zero, k, ms, z = sw; lv = lambda r: zero + r * (one - zero)
    C = D.bars(Q["ctf"]); ek = int(D.bars(Q["tf"]).e[k]); back = D.H if s < 0 else D.L         # the side the pullback runs to
    for j in range(C.n):
        e = int(C.e[j]); o, c = C.o[j], C.c[j]
        if int(C.a[j]) <= ek or e <= after or e < z or not np.isfinite(c): continue
        if e >= end or s * (c - zero) >= 0: return None                 # set-up over, or straight through the swing's end
        if s * (c - o) <= 0 or s * (c - lv(Q["back"])) <= 0 or s * (c - lv(Q["near"])) > 0: continue
        w = back[ms: e + 1]; wick = float(np.nanmax(w) if s < 0 else np.nanmin(w))
        if Q["stop_at"] == "candle": st = float(C.h[j] if s < 0 else C.l[j])
        elif Q["stop_at"] == "one": st = max(one, wick) if s < 0 else min(one, wick)
        else: st = wick
        st -= s * Q["buf"]; R = s * (c - st)
        t1 = float(np.nanmin(D.L[: e + 1]) if s < 0 else np.nanmax(D.H[: e + 1])); d1 = s * (t1 - c)
        if not (R > 0 and d1 > 0): continue
        if Q["t2"] == "off": return I(D, s, e, float(st), tgt=t1, tag="pullback confirmed")
        pd = D.PL if s < 0 else D.PH; x = lv(-0.27); t2 = None          # half at the day's low / high, the rest further on
        if Q["t2"] == "pd" and np.isfinite(pd) and s * (pd - t1) > 0: t2 = float(pd)
        elif s * (x - t1) > 0: t2 = float(x)
        return I(D, s, e, float(st), tgt=t1, itgt2=t2, ibe=float(d1 / R) * (1 - 1e-9), tag="pullback confirmed")         # stop to cost after the first target
    return None


def _brk(D, Q, sw, after, one_ok):
    """the first breakout candle that ends after minute `after`: a tf close beyond the zero line, or (one_ok) beyond the 1 level
    the other way, unless that candle already reached the 1.27 extension. A candle larger than Q['big'] x ATR 14 is not entered;
    after it (or always with Q['retest']) a later candle must trade back at the zero line and close beyond it -> intent or None"""
    s, one, zero, k = sw[:4]; B = D.bars(Q["tf"]); at = D.ind("atr", Q["tf"], 14); x127 = zero + 1.27 * (one - zero)
    for j in range(k + 1, B.n):
        e = int(B.e[j]); h, l, c = float(B.h[j]), float(B.l[j]), float(B.c[j]); edge = h if s < 0 else l; d = 0
        if e <= after or not np.isfinite(c): continue
        if np.isfinite(at[j - 1]) and h - l > Q["big"] * at[j - 1]: continue
        if s * (c - zero) > 0:
            if s * (B.c[j - 1] - zero) > 0: d = s if s * (edge - zero) <= 0 else 0             # already beyond: only a retest counts
            elif not Q["retest"]: d = s
        elif one_ok and s * (c - one) < 0 and s * (edge - x127) > 0: d = -s
        if d == 0: continue
        st = (l if d > 0 else h) - d * Q["buf"]; R = d * (c - st)
        if R > 0:
            tag = "opening swing broken" if d == s else "opening swing broken the other way"
            return I(D, d, e, st, rr=Q["r1"], itgt2=float(c + d * Q["r2"] * R), ibe=float(Q["r1"]) * (1 - 1e-9), tag=tag)
    return None


def _r074a(D, Q):
    """Pullback into the zone, then the confirming candle. After a loss: a new confirmation or a breakout, whichever is first."""
    sw = _swing(D, Q)
    if sw is None or sw[5] is None: return []
    s, one, zero, k, ms, z = sw; B = D.bars(Q["tf"]); void = zero + Q["void"] * (one - zero); end = 375
    for j in range(k, B.n):
        c, e = B.c[j], int(B.e[j])
        if not np.isfinite(c): continue
        if e < z and s * (c - zero) > 0: return []                      # the zero line broke first: R1-074-2's day
        if s * (c - void) < 0: end = e; break                           # ran far past the swing's start: set-up over
    after = int(B.e[k]); out = []
    while len(out) < 5:
        it = _conf(D, Q, sw, after, end)
        if out and Q["second"] != "zone":
            b = _brk(D, {**BRK, **Q}, sw, after, True)
            if it is None or Q["second"] == "break" or (b is not None and b["m"] < it["m"]): it = b
        if it is None: break
        out.append(it); after = _stopped(D, it)
        if after is None: break                                         # another trade only after a loss
    return out


@strat("R1-074-1", "Fibonacci 0.618 to 0.786 pullback of the day's opening swing, 5-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:30", tf=5, ctf=5, doji=0.1, zone=0.7, back=0.786, near=0.0, void=1.27, stop_at="wick", buf=0.0,
              t2="pd", second="either"),
       notes="5-minute NIFTY: the day's first candle and the first later candle of the other colour mark the opening swing (red, then green: a fall; green, then "
             "red: a rise). After a fall NIFTY must come back up into the 0.618 to 0.786 Fibonacci zone of that swing; then the first red candle that closes "
             "back below the 0.786 line buys the ATM put of this week. The stop lies above the wicks of the pullback; half is sold at the day's low, the rest at "
             "yesterday's low or, if that is not farther down, at the 1.27 extension, with the stop at the entry once the first half is sold. After a rise the "
             "mirror buys the call. After a winner the day is over, after a loser one more trade may follow; bought from 9:20 to 14:30, out by 15:15.",
       filled="What confirms the turn is not said: a candle that closes in the trade's direction and back on the right side of 0.786. The trader would buy anywhere in "
              "the zone, but on most days shown that candle closed past the zone already, so its place is not limited. A touch of 0.618 that turns away is not "
              "to be taken: the zone counts from 0.70 on, a limit read off the days shown. 'Trail the rest' has no number: the second target and the stop at the "
              "entry stand for it. The second trade after a loss is a new confirming candle or a close beyond either end of the swing, whichever comes first, as "
              "both are offered; such a break has its stop behind its own candle and is sold at 2 and 3 times the risk. A close more than 27% of the swing beyond "
              "its start ends the set-up. A doji (body under 10% of the candle) does not end the swing; the trader allows either. Stop and targets are watched on "
              "NIFTY, as the video asks. Left out: zones of earlier days and 'very volatile areas', which are judged by eye, and averaging. ATM and the hours are ours.")
def _(D, Q): return _r074a(D, Q)


def _r074b(D, Q):
    """No pullback into the zone: the break of the swing's zero line. After a loss: a new break of it, or of the 1 level."""
    sw = _swing(D, Q)
    if sw is None: return []
    z = sw[5]; after = int(D.bars(Q["tf"]).e[sw[3]]); out = []
    while len(out) < 5:
        it = _brk(D, Q, sw, after, bool(out) and Q["flip"])
        if it is None or (not out and Q["nopull"] and z is not None and z <= it["m"]): break   # the pullback came: R1-074-1's day
        out.append(it); after = _stopped(D, it)
        if after is None: break                                         # another trade only after a loss
    return out


@strat("R1-074-2", "Break of the day's opening swing when no Fibonacci pullback comes, 5-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:30", tf=5, doji=0.1, zone=0.7, nopull=True, big=2.0, retest=False, flip=True, buf=0.0, r1=2.0, r2=3.0),
       notes="5-minute NIFTY: the day's first candle and the first later candle of the other colour mark the opening swing. When NIFTY does not come back into the "
             "0.618 to 0.786 Fibonacci zone of that swing but a candle closes beyond the swing's end, the option in that direction is bought: the ATM put of this week "
             "below the low of a falling swing, the ATM call above the high of a rising one. The stop is the other end of the breaking candle; half is sold at "
             "twice the risk, the rest at three times the risk, with the stop at the entry once the first half is sold. A very large breaking candle is not "
             "bought: NIFTY must then first come back to the line and close beyond it again. After a winner the day is over, after a loser one more trade may "
             "follow; bought from 9:20 to 14:30, out by 15:15.",
       filled="How the break is confirmed is not said: by the candle's close. 'No pullback' means that less than 70% of the swing was taken back. A very large candle is "
              "one over twice the average candle (ATR 14): the one the trader warns of was 4.5 times, those they take at most 1.7 times. The target is left "
              "open for this entry (the next levels): 2 and 3 times the risk are what the trader names for the method as a whole. The second trade after a "
              "loss is a new break of the swing's end or a close beyond its start the other way, but not when that candle has already run 27% of "
              "the swing past it (the 1.27 extension), where the trader often sees false breaks. Left out: standing aside when a level of an earlier day is "
              "just ahead, because no distance is given, and the quick entry on 1 minute. ATM and the hours are ours.")
def _(D, Q): return _r074b(D, Q)
