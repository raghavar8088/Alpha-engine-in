"""Fourth hundred, file 75: R1-004 (range made while the KAMA is flat), R1-010-1 to -4 (a hidden trend-band indicator: pull-back, trap, order block, momentum
candle), R1-012 (Renko trend with the 10/30 EMA), R1-030 (yesterday's afternoon), R1-031 (paid 1-minute scalper), R1-037-2 (gap day, call and put)."""
import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, legs_intent, pivots, prev_close_at


# ---------------------------------------------------------------------------------------------------- R1-004: the flat KAMA
def _kama(H, n=10, fast=2, slow=30):
    """Kaufman's adaptive moving average of the closes (ER length, fast, slow), running on from the days before"""
    k = ("kama", n, fast, slow)
    if k not in H._c:
        ok = np.isfinite(H.c); v = H.c[ok]; y = np.full(len(v), np.nan); out = np.full(len(H.c), np.nan)
        if len(v) > n:
            cs = np.concatenate([[0.0], np.cumsum(np.abs(np.diff(v)))]); way = cs[n:] - cs[:-n]; er = np.where(way > 0, np.abs(v[n:] - v[:-n]) / np.maximum(way, 1e-9), 0.0)
            a, b = 2 / (fast + 1), 2 / (slow + 1); sc = ((er * (a - b) + b) ** 2).tolist(); p = float(v[n - 1])
            for i, x in enumerate(v[n:].tolist()): p += sc[i] * (x - p); y[n + i] = p
        out[ok] = y; H._c[k] = out
    return H._c[k]


def _flat_from(H, y, i, tol, least):
    """the first candle of today's longest stretch ending at candle i in which the line y moves no more than tol points; None if it is shorter than `least`"""
    if i < H.off or not np.isfinite(y[i]): return None
    a, hi, lo = i, y[i], y[i]
    while a > H.off and np.isfinite(y[a - 1]) and max(hi, y[a - 1]) - min(lo, y[a - 1]) <= tol: a -= 1; hi, lo = max(hi, y[a]), min(lo, y[a])
    return a if i - a + 1 >= least else None


def _volume_exit(H, vb, av, s, m, rest):
    """exit signal [375]: after a candle in the trade's direction with more than the average volume, the first opposite candle that is above the average too, or
    `rest` candles in a row without a new high (low)"""
    g = np.zeros(375, bool); best, peak, n = -np.inf, False, 0
    for i in H.today():
        e, j = int(H.m[i]), i - H.off
        if e <= m: continue
        x = float(H.h[i] if s > 0 else -H.l[i]); n = 0 if x > best else n + 1; best = max(best, x); c = P.color(H, i)
        g[e] = peak and (n >= rest or (c == -s and vb[j] > av[j])); peak = peak or (c == s and vb[j] > av[j])
    return g


@strat("R1-004", "Breakout of the range made while the KAMA runs flat, with open interest and volume", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", least=10, flat=1.0, near=0.5, wait=6, rest=4),
       notes="5-minute NIFTY with Kaufman's adaptive average, the KAMA (10, 2, 30): while it runs almost flat for at least ten candles, the highest and the lowest price of those "
             "candles are the range. A strong candle that closes above the range, with the KAMA at or near the upper line, is only the alert: when the price in the next candle "
             "first dips under that close and then rises above it again, the ATM call is bought; below the range the mirror buys the put. More puts than calls must have been "
             "opened since the morning (for the put: more calls), and the green candles of the range and its breakout must hold more volume than the red ones (for the put: "
             "less). There is no fixed target: after a candle with more than the average volume the option is sold when an opposite candle above the average follows, or when "
             "four candles in a row bring no new high. Stop beyond the breakout candle, 10 to 40 NIFTY points; one trade from each range, at most two a day.",
       filled="The video names no option: the ATM option is bought. How flat the KAMA must be is judged by eye: here it moves no more than one average candle over the whole "
              "stretch, and it is near the line within half an average candle; if it is not there yet, up to six candles are waited for it. A strong candle has a body of at "
              "least half its length. No stop is taught: the far end of the breakout candle is ours, as are the hours. NIFTY has no volume: contracts traded in this week's "
              "options near the money stand in, against the average of the last 20 candles. The trader leaves the exit between the opposite candle and the sideways phase "
              "after it: whichever comes first is played, and sideways means four candles without a new high (low). The Rs 2,000 to 3,000 mentioned as a fitting profit "
              "is not used as a target.")
def _(D, Q):
    H = P.hist(D, 5); y = _kama(H); vb = P.vol_bars(D, 5); av = np.array([vb[max(j - 19, 0):j + 1].mean() for j in range(len(vb))]); cand, out, used = [], [], -1
    for i in H.today("10:00", "14:45"):
        w = H.atr(i - 1); a = _flat_from(H, y, i - 1, Q["flat"] * w, Q["least"])
        if a is None: continue
        hi, lo = float(H.h[a:i].max()), float(H.l[a:i].min()); s = 1 if H.c[i] > hi else -1 if H.c[i] < lo else 0; edge = hi if s > 0 else lo
        if not s or P.color(H, i) != s or P.body(H, i) < .5 * P.rng(H, i): continue
        for k in range(i, min(i + Q["wait"], len(H.c))):                       # candle k: closed beyond the line, the KAMA there too
            if not np.isfinite(H.c[k]) or s * (H.c[k] - edge) <= 0: break
            if P.color(H, k) != s or s * (y[k] - edge) < -Q["near"] * w: continue
            c, back, hit = float(H.c[k]), False, None
            for q in range(int(H.m[k]) + 1, min(int(H.m[k]) + 6, 375)):
                back = back or s * ((D.L[q] if s > 0 else D.H[q]) - c) < 0
                if back and s * (D.C[q] - c) > 0: hit = q; break
            if hit is None: continue
            z = [P.color(H, x) for x in range(a, k + 1)]; vol = sum(vb[x - H.off] * z[x - a] for x in range(a, k + 1)); dc, dp = P.oi_flow(D, hit)
            if s * vol > 0 and s * (dp - dc) > 0: cand.append((hit, i, a, s))
            break
    for hit, i, a, s in sorted(cand):
        if a <= used: continue                                                  # one trade from each range
        used = i; out.append(I(D, s, hit, P.stop_by(D, s, hit, H.l[i] if s > 0 else H.h[i]), sig=_volume_exit(H, vb, av, s, hit, Q["rest"]), tag="KAMA range broken " + ("up" if s > 0 else "down")))
    return out


# ---------------------------------------------------------------------------------------------------- R1-010: the trend bands
def _bands(D):
    """3-minute NIFTY with the bands that stand in for the hidden ones: H; e, f = the near and the far edge (EMA 9 and 21); sd = the side of the band at every candle (1 up,
    -1 down); born = the candle it appeared at; lg = the side of the slower band (EMA 27 and 63, 0 while it does not show); no = the number of the pull-back into the band
    that the candle belongs to (0: clear of the band); top = the farthest price of the run before that pull-back"""
    if "s75bands" in D._oc: return D._oc["s75bands"]
    H = P.hist(D, 3); e, f, u, v = (H.ind("ema", n) for n in (9, 21, 27, 63)); n = len(H.c)
    with np.errstate(invalid="ignore"):
        sd = np.nan_to_num(np.sign(e - f)).astype(int); up, dn = np.zeros(n, bool), np.zeros(n, bool)
        up[1:] = (u > v)[1:] & (np.diff(u) > 0) & (np.diff(v) > 0); dn[1:] = (u < v)[1:] & (np.diff(u) < 0) & (np.diff(v) < 0)
    lg = up.astype(int) - dn.astype(int); born, no, top = np.zeros(n, int), np.zeros(n, int), np.full(n, np.nan); clear = inn = False; cnt, x = 0, np.nan
    for i in range(1, n):
        s = int(sd[i]); born[i] = born[i - 1] if s == sd[i - 1] else i
        if not s or not np.isfinite(H.c[i]): continue
        far, lo = (float(H.h[i]), float(H.l[i])) if s > 0 else (float(H.l[i]), float(H.h[i]))
        if born[i] == i: cnt, clear, inn, x = 0, False, False, far
        x = far if s * (far - x) > 0 or x != x else x
        if s * (lo - e[i]) <= 0:
            if clear: cnt += 1; clear, inn = False, True
            if inn: no[i], top[i] = cnt, x
        else:
            if inn: x = far                                                     # a new run starts
            clear, inn = True, False
    r = D._oc["s75bands"] = (H, e, f, sd, born, lg, no, top); return r


def _pass(D, m, level, s, n, dead=None):
    """the first of the n minutes after m in which NIFTY trades beyond the level in direction s; None if it trades beyond `dead` on the other side first"""
    for q in range(m + 1, min(m + n, 374) + 1):
        if dead is not None and s * ((D.L[q] if s > 0 else D.H[q]) - dead) < 0: return None
        if s * ((D.H[q] if s > 0 else D.L[q]) - level) > 0: return q
    return None


BAND = ("The trend bands belong to a members' indicator with a hidden formula: here the red and green band is the space between the EMA 9 and 21; it appears when they cross "
        "and is gone when they cross back. The chart's minutes are not said, the trader only calls it a low time frame for scalps: 3 minutes are used. ")
SLOW = "The slower orange and blue band is the one between the EMA 27 and 63, shown while both rise or both fall. "


@strat("R1-010-1", "First or second pull-back into the trend band, hammer or engulfing candle broken", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", pulls=2, wait=2),
       notes="3-minute NIFTY with a trend band: once the price has left an up band, it must come back into it. There a hammer buys the ATM call as soon as its high is broken, and "
             "an engulfing candle as soon as the high of the red candle it swallows is broken; in a down band the mirror (a candle with a long upper wick, or a red one that "
             "swallows a green one, and the break of the low) buys the put. Only the first two pull-backs after a band appears count, never against the slower band, and the "
             "break must come within two candles. The stop lies beyond the band, 10 to 40 NIFTY points away. Half is sold at the nearest swing, at least 1:1, the rest at "
             "1:2; at most two trades a day.",
       filled=BAND + SLOW + "The ATM strike and the hours are ours. No trade on 'sluggish' prices, as taught: that is judged by eye, here the break must come within six minutes. A doji "
              "alone is no signal; the extra ways out of a doji (a small trend line, a candle that swallows three others) are for experienced traders and left out, and so are "
              "the tighter stop of a very clean set-up and trailing the second half. When the candle's own wick reaches past the band, the stop goes beyond the wick.")
def _(D, Q):
    H, e, f, sd, born, lg, no, top = _bands(D); out = []
    for i in H.today("09:20", "14:45"):
        s = int(sd[i]); m = int(H.m[i])
        if not s or lg[i] == -s: continue
        ok = lambda x: 1 <= no[x] <= Q["pulls"]; ends = lambda x: float(H.h[x] if s > 0 else H.l[x])
        if ok(i) and P.pin(H, i) == s and not P.doji(H, i): level, tag, t = ends(i), "hammer" if s > 0 else "inverted hammer", top[i]
        elif i > H.off and sd[i - 1] == s and P.engulf(H, i) == s and (ok(i) or ok(i - 1)): level, tag, t = ends(i - 1), "engulfing candle", top[i] if ok(i) else top[i - 1]
        else: continue
        q = m if s * (H.c[i] - level) > 0 else _pass(D, m, level, s, 3 * Q["wait"])
        if q is None or sd[i + (q - m) // 3] != s: continue
        j = i - 1 if tag[0] == "e" else i; far = min(H.l[j:i + 1].min(), f[i]) if s > 0 else max(H.h[j:i + 1].max(), f[i])
        c = float(D.Cf[q]); st = P.stop_by(D, s, q, float(far)); r = abs(c - st)
        d = s * (t - c); out.append(I(D, s, q, st, tgt=c + s * min(max(d, r), 2 * r), itgt2=c + s * 2 * r, tag=tag + " in the band"))
    return sorted(out, key=lambda x: x["m"])


@strat("R1-010-2", "Trap: the first pull-back into the band fails after a fast run or on a range day", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", gap=0.4, run=4.0, wait=3, rr_t=2.0),
       notes="3-minute NIFTY with a trend band, traded against it: after a very fast move the first pull-back into the band is usually a fake. When a red candle comes back into an up "
             "band and its low is broken before its high, the ATM put is bought; the mirror in a down band buys the call. A move is very fast when the day opened with a gap "
             "of 0.4% or more in the band's direction or when the price had run four average candles away from the band. On a range day, while all of today's prices lie "
             "inside yesterday's range, the same trap is played too: puts only in the upper half of that range, calls only in the lower. Stop beyond the other end of the "
             "pull-back candle (10 to 40 NIFTY points), target twice the risk, at most two trades a day.",
       filled=BAND + "How fast 'parabolic' is, the trader judges by eye: the gap of 0.4% and the four average candles are ours. The low has to break within three candles and before the "
              "candle's high does; otherwise the trade is left, as taught. No stop and no target are given: the far end of the candle and twice the risk are ours, as are the ATM "
              "strike and the hours. Beginners are told not to take this trade.")
def _(D, Q):
    H, e, f, sd, born, lg, no, top = _bands(D); out = []; used = set(); mid = (D.PH + D.PL) / 2; touch0 = None
    for i in H.today("09:20", "14:45"):
        b = int(sd[i]); s = -b; m = int(H.m[i])                                 # b: the band's side, s: the trade's
        if not b or not no[i]: continue
        if touch0 is None: touch0 = no[i]                                       # the first pull-back of today
        gap = b * D.gap >= Q["gap"] and no[i] == touch0 and born[i] < H.off + 5
        if not (no[i] == 1 or gap) or P.color(H, i) != s or (born[i], no[i]) in used: continue
        used.add((born[i], no[i])); far = b * (top[i] - e[i]) >= Q["run"] * H.atr(i); dh, dl = P.so_far(D, m)
        rng = dh <= D.PH and dl >= D.PL and s * (mid - D.Cf[m]) > 0
        if not (gap or far or rng): continue
        level, back = (float(H.h[i]), float(H.l[i])) if s > 0 else (float(H.l[i]), float(H.h[i])); q = _pass(D, m, level, s, 3 * Q["wait"], back)
        if q is not None: out.append(I(D, s, q, P.stop_by(D, s, q, back), rr=Q["rr_t"], tag="trap after a gap" if gap else "trap after a fast run" if far else "trap on a range day"))
    return sorted(out, key=lambda x: x["m"])


@strat("R1-010-3", "Order-block candle next to the trend band, bought without a pull-back", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", near=1.0, life=20, rr_t=1.0),
       notes="3-minute NIFTY with a trend band, always in the band's direction and without waiting for a pull-back. In an up band the ATM call is bought at the close of a move above "
             "the last swing high when the last red candle before it (a bullish order block) lies next to the band, and also when the high of a bearish order block next to "
             "the band (the last green candle before a fall below the last swing low) is broken again. In a down band the mirror buys the put. A block far from the band is "
             "left, and so is one whose candle has a long wick pointing against the block. Stop beyond the other end of the block's candle (10 to 40 NIFTY points), target "
             "1:1, at most three trades a day.",
       filled=BAND + SLOW + "The indicator marks order blocks with arrows and does not say how: here they are the last opposite candle before a break of the last swing, and next to the band "
              "is within one average candle of it. An opposite block is watched for one hour, and the band must still show when it breaks. No stop is given: the far end of the "
              "block's candle is ours, as are the ATM strike, the hours and three trades a day. As with the pull-backs, nothing is bought against the slower band.")
def _(D, Q):
    H, e, f, sd, born, lg, no, top = _bands(D); out = []
    def block(q, z):                                                           # the candle of the block in direction z that candle q confirms, or None
        j = next((x for x in range(q - 1, max(q - 12, 0), -1) if P.color(H, x) == -z), None)
        if j is None or P.pin(H, j) == -z: return None
        a, b = min(e[j], f[j]), max(e[j], f[j]); return j if max(H.l[j] - b, a - H.h[j]) <= Q["near"] * H.atr(q) else None
    for i in H.today("09:20", "14:45"):
        for z in (1, -1):
            if P.bos(H, i, z) is None: continue
            j = block(i, z)
            if j is None: continue
            s, m = int(sd[i]), int(H.m[i]); lo, hi = float(H.l[j]), float(H.h[j])
            if s == z:
                if lg[i] != -s: out.append(I(D, s, m, P.stop_by(D, s, m, lo if s > 0 else hi), rr=Q["rr_t"], tag="order block with the band"))
                continue
            s = -z; q = _pass(D, m, hi if s > 0 else lo, s, 3 * Q["life"])        # the opposite block: bought when it fails while the band shows the other way
            if q is not None and sd[i + (q - m) // 3] == s and lg[i + (q - m) // 3] != -s: out.append(I(D, s, q, P.stop_by(D, s, q, lo if s > 0 else hi), rr=Q["rr_t"], tag="opposite order block broken"))
    return sorted(out, key=lambda x: x["m"])


@strat("R1-010-4", "Solid momentum candle next to the trend band, after quiet candles or a new band", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", near=1.0, new=5, quiet=2, rr_t=2.0),
       notes="3-minute NIFTY with a trend band, always in the band's direction. A solid green candle that starts next to an up band buys the ATM call at once, at its close; a solid red "
             "one next to a down band buys the put. It counts when the band has only just appeared (within its first five candles) or when at least two quiet candles came "
             "right before it. Half-hearted candles and candles far from the band are left. Stop beyond the candle's other end (10 to 40 NIFTY points), target twice "
             "the risk, at most three trades a day.",
       filled=BAND + SLOW + "The indicator colours its candles by a hidden rule: here a solid one has a body of at least 60% of its length and is at least as long as the average candle, a "
              "quiet (yellow) one is shorter than the average with a body of at most half its length, and next to the band means that the candle reaches to within one average "
              "candle of it. No stop and no target are given: both are ours, as are the ATM strike, the hours and three trades a day. The larger size when an order block "
              "agrees is left out: always one lot. Nothing is bought against the slower band.")
def _(D, Q):
    H, e, f, sd, born, lg, no, top = _bands(D); out = []
    for i in H.today("09:20", "14:45"):
        s = int(sd[i])
        if not s or lg[i] == -s or P.strong(H, i) != s or s * ((H.l[i] if s > 0 else H.h[i]) - e[i]) > Q["near"] * H.atr(i - 1): continue
        calm = all(P.rng(H, x) < H.atr(x - 1) and P.body(H, x) <= .5 * P.rng(H, x) for x in range(i - Q["quiet"], i)); fresh = i - born[i] < Q["new"]
        if calm or fresh: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, H.l[i] if s > 0 else H.h[i]), rr=Q["rr_t"], tag="solid candle " + ("after quiet ones" if calm else "at a new band")))
    return out


# ---------------------------------------------------------------------------------------------------- R1-012: Renko and the 10/30 EMA
def _bricks(D, size, nd=3):
    """Renko bricks of `size` points from NIFTY's 1-minute closes, running on from the days before -> (side of the last brick [375], the price at which that run of
    bricks began [375]) at the end of every minute"""
    k = ("s75bricks", size)
    if k not in D._oc:
        H = P.hist(D, 1, nd); d, lv = np.zeros(375, int), np.full(375, np.nan); s, at, top, bot = 0, np.nan, None, None
        for i, x in enumerate(H.c.tolist()):
            if x == x:
                if top is None: top = bot = x // size * size
                while True:                                                     # the last brick is bot .. top; the next needs a full size beyond it
                    if x >= top + size: z, edge, bot, top = 1, top, top, top + size
                    elif x <= bot - size: z, edge, bot, top = -1, bot, bot - size, bot
                    else: break
                    if z != s: s, at = z, edge
            if i >= H.off: d[i - H.off], lv[i - H.off] = s, at
        D._oc[k] = (d, lv)
    return D._oc[k]


@strat("R1-012", "Renko trend with the 10/30 EMA and Supertrend 1/3.1 on 1 minute, 163-point range", "buy",
       P=dict(maxn=3, t0="09:20", t1="14:45", size=16.0, span=.0066, least=10.0),
       notes="Two 1-minute NIFTY charts side by side: Renko bricks of 16 points allow only calls while they are green and only puts while they are red. On the candle chart the ATM call "
             "is bought when the EMA 10 stands above the EMA 30 and Supertrend (1, 3.1) shows buy, the ATM put when the price is below both averages and Supertrend shows "
             "sell; the trade starts in the minute when all agree. The target is the end of the range, 0.66% of NIFTY (163 points in the video) from the price at which the "
             "bricks turned; once it has been reached, that side is only bought again beyond this line on that day. The option is also sold when the bricks turn. Stop "
             "behind the Supertrend line, 10 to 40 NIFTY points away; at most three trades a day.",
       filled="The range indicator is the trader's own and hidden: its line is worked out from their example, 163 points from the price where the trend had turned. The brick size is only "
              "shown on the screen: one tenth of the range is used, as in the same trader's other lesson. Which signal decides is not said: all three must agree. No stop is "
              "given; the one behind the Supertrend line is ours, as are the way out when the bricks turn, the hours and three trades a day. The strike follows the only "
              "example, a 24,650 call with NIFTY near 24,665: ATM. The 'cloud' is a picture of the same averages and is left out.")
def _(D, Q):
    d, lv = _bricks(D, Q["size"]); a, b = D.ind("ema", 1, 10), D.ind("ema", 1, 30); ln, st = D.ind("st", 1, 1, 3.1); span = Q["span"] * D.PC; out = []; C = D.C; end = {1: -np.inf, -1: np.inf}
    with np.errstate(invalid="ignore"): ok = ((d > 0) & (a > b) & (st > 0)).astype(int) - ((d < 0) & (C < a) & (C < b) & (st < 0)).astype(int)
    for m in np.flatnonzero(np.isfinite(C)).tolist():
        z, s = int(d[m]), int(ok[m])
        if z and z * ((D.H[m] if z > 0 else D.L[m]) - lv[m]) >= span: end[z] = z * max(z * end[z], z * lv[m] + span)     # the range is covered: its end line stays
        if not s or m < T("09:20") or m > T("14:45") or ok[m - 1] == s or s * (C[m] - end[s]) <= 0: continue
        n = max(int(s * (C[m] - lv[m]) // span) + 1, 1); tgt = float(lv[m] + s * n * span)
        if s * (tgt - C[m]) >= Q["least"]: out.append(I(D, s, m, P.stop_by(D, s, m, float(ln[m])), tgt=tgt, sig=d == -s, tag="bricks, averages and Supertrend agree"))
    return out


# ---------------------------------------------------------------------------------------------------- R1-030 and R1-031
@strat("R1-030", "Yesterday's afternoon gives the side, first morning level broken before 10:30", "buy",
       P=dict(maxn=1, t0="09:25", t1="10:30", vix_min=11.0, sl=10.0, tp=30.0),
       notes="Yesterday after 12:00 gives the side: if yesterday closed above its 12:00 price only calls are bought today, if below only puts. On today's 5-minute NIFTY candles the "
             "resistance is the morning's latest high with a lower candle on each side. When two candles in a row have closed above it, by 10:30 at the latest, the ATM call "
             "is bought; the put is the mirror at the support. Stop 10 NIFTY points, target 30 points, one trade a day. No trade while India VIX is below 11: the trader "
             "stays out of such weeks, as the market then belongs to option sellers.",
       filled="Whether the afternoon was 'buying' is judged on the chart; on the unclear day shown the trader looks at the close against the 12:00 price, so that is the rule here. How the "
              "morning levels are drawn is not said: today's turning points on 5-minute candles are used (the candle times read out fit 5 minutes). Two closes beyond the level are "
              "asked for in one of the examples only; here always. That gives a trade about as often as the trader counts them: 7 in April and 6 in 15 days of March, one a day "
              "at most. The ATM strike is ours. Holding on for more than 30 points, which the trader allows, is left out.")
def _(D, Q):
    s = int(np.sign(np.nan_to_num(D.PC - prev_close_at(D, "12:00")))); H = P.hist(D, 5)
    if not s: return []
    for i in H.today("09:25", "10:30"):
        L = P.last_swings(H, i - 2, s, 1, 1, today=True) if i - 2 > H.off else []
        if L and s * (H.c[i - 2] - L[0][1]) <= 0 < s * (H.c[i - 1] - L[0][1]) and s * (H.c[i] - L[0][1]) > 0:
            m = int(H.m[i]); return [I(D, s, m, D.Cf[m] - s * Q["sl"], pts=Q["tp"], tag="morning " + ("resistance" if s > 0 else "support") + " broken")]
    return []


@strat("R1-031", "Trailing-line signals on 1-minute NIFTY, booked at the next support, resistance or pivot", "buy",
       P=dict(maxn=4, t0="09:19", t1="14:45", least=10.0, near=0.5),
       notes="1-minute NIFTY, without the first four candles. When the trailing line turns to buy, the ATM call is bought at that candle's close; when it turns to sell, the ATM put; "
             "and while the line holds, a candle in its direction that starts very close to it is bought as well. The option is sold at the next support, resistance or pivot "
             "line, or at a loss when a candle closes beyond the trailing line; a new signal turns the position round. A trade whose next line is less than 10 points away is "
             "left. At most four trades a day, and none after two winners.",
       filled="The indicator is sold by subscription and its rule is hidden: Supertrend (10, 3) on 1-minute candles stands in for its signals and its trailing line. The support and resistance "
              "lines drawn by hand are yesterday's high, low and close, the turning points of the last days on 15-minute candles, round hundreds, and today's open and first 15 "
              "minutes; the pivots are the usual ones from yesterday's prices. 'Very close' is within half an average candle of the line. One or two big moves are enough for "
              "the day, says the trader: here two winners end it. The ATM strike (the trader looks at the ATM option's chart) and the last entry at 14:45 are ours. That "
              "support should 'preferably' lie close below, and holding on for a bigger move, are left out.")
def _(D, Q):
    H = P.hist(D, 1, 2); ln, dr = H.ind("st", 10, 3.0); out = []; piv = [float(v) for v in pivots(D).values()]; lines = {}; turn = {z: np.nan_to_num(dr[H.off:]) == -z for z in (1, -1)}
    for i in H.today("09:19", "14:45"):
        if not np.isfinite(dr[i]) or not np.isfinite(dr[i - 1]): continue
        s, m = int(dr[i]), int(H.m[i]); flip = dr[i - 1] == -s
        back = not flip and P.color(H, i) == s and s * ((H.l[i] if s > 0 else H.h[i]) - ln[i]) <= Q["near"] * H.atr(i - 1)
        if not flip and not back: continue
        c = float(D.Cf[m]); k = ((m + 1) // 15, round(c / 100))                 # the lines only change with a new 15-minute candle or the next round hundred
        if k not in lines: lines[k] = P.sr(D, m) + piv
        d = min((s * (x - c) for x in lines[k] if s * (x - c) > 0), default=0)
        if d >= Q["least"]: out.append(I(D, s, m, tgt=c + s * d, sig=turn[s], max_wins=2, tag="line turned" if flip else "back at the line"))
    return out


# ---------------------------------------------------------------------------------------------------- R1-037-2: the gap day
def _survivor(D, Q, pos, m):
    """once one side has been stopped the other is trailed: after `up` points of profit it is sold when it has fallen `back` points from its best price"""
    left = [i for i, x in enumerate(pos.legs) if x["open"]]
    if len(left) != 1 or len(pos.legs) != 2: return None
    x, p = pos.legs[left[0]], pos.price(left[0], m); best = max(x["hi"], p) if p == p else x["hi"]
    return "trailing stop" if p == p and best >= x["in"] + Q["up"] and p <= best - Q["back"] else None


@strat("R1-037-2", "Gap day of 100 to 150 points: call and put of Rs 165 together, survivor trailed", "buy",
       P=dict(maxn=1, lo=100.0, hi=150.0, prem=165.0, sl=20.0, up=30.0, back=30.0), manage=_survivor,
       notes="Only on days when NIFTY opens 100 to 150 points above or below yesterday's close, about one session in nine. At 9:20 a call and a put are bought together, each the strike "
             "whose premium is nearest to Rs 165. Each side has its own stop 20 points under its price. When one side is stopped the other is kept and trailed: once it is 30 "
             "points in profit it is sold when it falls 30 points from its best price. What is still open is sold at 15:15.",
       filled="This gap-day version stands only in the channel's written description, the captions do not explain it. No time is given: 9:20 is the time of the same video's daily "
              "trade. 'SL will be 144 points for both side' is read as the price at which the stop stands, Rs 20 under a premium of 164, because Rs 20 is the stop named above "
              "it; so the stop is 20 points under each side's own price. 'Trail 30 points profit' leaves the method open: the trail starts at 30 points of profit and stays 30 "
              "points behind. The weekly option is ours. Larger gaps are not traded: the captions seem to leave out moves of 200 to 300 points and flat openings.")
def _(D, Q):
    m = T("09:20") - 1; g = abs(D.open - D.PC)
    if not Q["lo"] <= g <= Q["hi"]: return []
    K = [D.by_premium(s, m, Q["prem"], 0) for s in (1, -1)]
    return [] if None in K else [legs_intent(m, [(1, K[0], 1), (-1, K[1], 1)], lstop_pts=[Q["sl"], Q["sl"]], tag="gap day, call and put")]
