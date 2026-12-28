"""Coder 108: R2-333-1 .. -4 (the first half hour's low holds, pullback to a daily pivot line, flag with a pole, sandwich candle), R2-334-1 and -2 (1-minute scalps: a
five-candle range on the option's own chart, a plus-shaped candle after a run), R2-335 (ten points for the day), R2-336 (5 paise on options of Rs 1 to 3)."""
from datetime import date

import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, opt_intent, pivots


def _order(out): return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-333: what its four set-ups share
def _base(D, s):
    """the minute at which the low (s 1) or high (s -1) of the first half hour is broken: until then it is the low / high of the day (375: never)"""
    x = D.L if s > 0 else -D.H
    if not np.isfinite(x[:30]).any(): return 0
    with np.errstate(invalid="ignore"): f = np.flatnonzero(x[30:] < np.nanmin(x[:30]))
    return 30 + int(f[0]) if len(f) else 375


def _calm(H, i, s, n=6):
    """exit signal of a trade bought at the close of candle i: the last n candles after it are a narrow sideways stretch and brought no new best price"""
    ex = np.zeros(375, bool); flat = H._c.setdefault("s108flat", {}); X = s * (H.h if s > 0 else H.l); best = [float(X[i])]
    for x in range(i + 1, H.off + H.n):
        if not np.isfinite(H.c[x]): break
        best.append(max(best[-1], float(X[x])))
        if x - i < n or best[-1] > best[-1 - n]: continue
        if x not in flat: flat[x] = P.box(H, x + 1, n) is not None
        if flat[x]: ex[int(H.m[x])] = True
    return ex


_SHARE = "The video buys options on shares picked with a scanner: played on NIFTY's own chart, with the ATM option of this week. "
_OUT = ("How to leave is kept for another video; the exit played is the one of the trades shown there, out when the price goes sideways: six 5-minute candles in a row without a new best price that "
        "together are no higher than 2.5 average candles. ")


# ------------------------------------------------------------------------------------------------------ R2-333-1
def _low_risk(H, i, s):
    """the low-risk entry that candle i gives in direction s, by name, or None"""
    X = H.h if s > 0 else H.l; a = H.off; c = H.c[i]
    if i - a < 3 or P.color(H, i) != s: return None
    x = s * X[a:i]; k = a + int(np.argmax(x))
    if s * c > x[k - a] and i - k >= 2: return "day's " + ("high" if s > 0 else "low") + " broken after a pause"
    b = P.box(H, i) if i - 6 >= a else None
    if b is not None and s * (c - (b[0] if s > 0 else b[1])) > 0: return "out of a sideways stretch"
    if P.color(H, i - 1) == -s and P.color(H, i - 2) == -s and s * (c - X[i - 1]) > 0: return "pullback over"
    return None


@strat("R2-333-1", "First half hour's low holds: low-risk pullback or breakout after 10:00", "buy",
       P=dict(maxn=2, t0="09:59", t1="14:45", risk=40.0),
       notes="5-minute NIFTY from 10:00. The low of the first half hour (9:15 to 9:45) must still be the low of the day, NIFTY must point up and more of its 50 shares must be rising than falling. Then the "
             "ATM call is bought at a low-risk entry: a green candle that closes above the day's high after a pause, out of a sideways stretch, or above the candle before it after a pullback of at least two "
             "red candles. The stop is just under that candle and the one before it; if it would be more than 40 NIFTY points away, there is no trade. One of two lots is sold at 1:1, the other when the price "
             "goes sideways, at the latest at 15:15. The mirror, with the first half hour's high still the high of the day, buys the put.",
       filled=_SHARE + "The trader leaves the entry to everyone's own method and names pullback, breakout and break of a consolidation: all three are played, with candle rules of ours. 'The market goes in your "
              "direction' is read as NIFTY on that side of its 15-minute EMA 20, with the majority of its 50 shares moving the same way. The stop only has to be small: 10 to 40 NIFTY points. " + _OUT +
              "The last entry at 14:45 and two trades a day are ours. Left out: the scanner for sectors and money flow with which the share is found, and the rare entries before 10:00.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for s in (1, -1):
        end = _base(D, s); Y = H.l if s > 0 else H.h
        for i in H.today("09:59", "14:45"):
            m = int(H.m[i])
            if m >= end: break
            tag = _low_risk(H, i, s)
            if tag is None or P.view(D, m) != s: continue
            far = float(min(Y[i], Y[i - 1]) if s > 0 else max(Y[i], Y[i - 1])); up, dn = D.breadth(m)
            if s * (H.c[i] - far) + 1 > Q["risk"] or (up + dn and s * (up - dn) <= 0): continue
            out.append(I(D, s, m, P.stop_by(D, s, m, far, most=Q["risk"]), rr=1.0, itgt2=None, sig=_calm(H, i, s), tag=tag))
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-333-2
@strat("R2-333-2", "Pullback to a daily pivot line while the first half hour's low holds", "buy",
       P=dict(maxn=2, t0="09:59", t1="14:45", gone=1.0),
       notes="5-minute NIFTY with the standard daily pivot lines (pivot, R1 to R3, S1 to S3), from 10:00 and only while the low of the first half hour is still the low of the day. NIFTY has been above a line, "
             "comes back to it or a little under it, and a green candle closes above it again: the ATM call is bought at that close. The stop is just under the low of that candle or of the one before it, "
             "whichever is lower. There is no target: sold when the price goes sideways, at the latest at 15:15. The mirror, a line reached from below while the first half hour's high holds, buys the put.",
       filled=_SHARE + "The captions speak of 'the pivot' and of a second pivot that is tested as well: every line of the usual daily set counts. 'Gone above' means by at least one average candle, and after a "
              "test the price must leave the line again before the next test counts. Of the two stops offered, the farther one is used, 1 point beyond and at least 5 points away. The put side is only shown "
              "with the first half hour's high, not at a pivot: it is the mirror. " + _OUT + "The last entry at 14:45 and two trades a day are ours.")
def _(D, Q):
    pv = pivots(D); H = P.hist(D, 5); out = []
    if not np.isfinite(pv["P"]): return out
    L = [float(pv[k]) for k in ("P", "R1", "R2", "R3", "S1", "S2", "S3")]; c = H.c
    for s in (1, -1):
        end = _base(D, s); X, Y = (H.h, H.l) if s > 0 else (H.l, H.h); left = set()
        for i in H.today("09:15", "14:45"):
            m = int(H.m[i])
            if m >= end: break
            hit = [lv for lv in left if s * (c[i] - lv) > 0 and (s * (Y[i] - lv) <= 0 or s * (c[i - 1] - lv) <= 0)] if P.color(H, i) == s else []
            if hit:
                lv = min(hit) if s > 0 else max(hit); far = float(min(Y[i], Y[i - 1]) if s > 0 else max(Y[i], Y[i - 1])); left -= set(hit)
                if m >= T("09:59"): out.append(I(D, s, m, P.stop_by(D, s, m, far, least=5.0, most=300.0), sig=_calm(H, i, s), tag=f"back from the pivot line {lv:.0f}"))
            w = Q["gone"] * H.atr(i); left |= {lv for lv in L if s * (X[i] - lv) >= w and lv not in hit}
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-333-3
def _flag(H, i, s, Q):
    """candle i closes out of a flag in direction s -> (base of the flag, its shape) or None. The pole ends at the farthest price of the last candles, the flag is what follows it"""
    a = H.off; X, Y = (H.h, H.l) if s > 0 else (-H.l, -H.h); c = s * H.c[i]                 # seen in the trade's direction: up is good
    lo = max(i - Q["most"] - 1, a); t = lo + int(np.argmax(X[lo:i])); n = i - 1 - t          # t: the top of the pole, n: candles in the flag
    if n < Q["least"] or t - a < 1: return None
    k0 = max(t - Q["run"] + 1, a); k = k0 + int(np.argmin(Y[k0:t + 1])); pole = X[t] - Y[k]; w = H.atr(max(k - 1, 0))
    up, dn = X[t + 1:i], Y[t + 1:i]; top, base = float(up.max()), float(dn.min())
    if not pole >= Q["pole"] * w or X[t] - base > Q["back"] * pole: return None              # no pole, or more than half of it given back
    if top - base <= 2.5 * w and c > top: return s * base, "narrow band"
    h = n // 2; p, q = int(np.argmax(up[:h])), h + int(np.argmax(up[h:])); x, y = float(up[p]), float(up[q])
    if y < x and dn[h:].min() > dn[:h].min():                                                 # lower highs and higher lows: the line over the highs
        g = (y - x) / (q - p); z = y + g * (n - q)
        if c > z and s * H.c[i - 1] <= z - g: return s * base, "triangle"
    return None


@strat("R2-333-3", "Flag breakout with a pole, stop at the base of the flag", "buy",
       P=dict(maxn=2, t0="09:59", t1="14:45", pole=3.0, run=6, least=4, most=8, back=.5),
       notes="5-minute NIFTY from 10:00. A pole, a quick rise of at least three average candles within half an hour, is followed by a flag: four to eight candles that rest in a narrow band or in a narrowing "
             "triangle and give back at most half of the pole. When a green candle closes outside the flag, the ATM call is bought; the stop is the base of the flag. There is no target: the trend is ridden "
             "until the price goes sideways, at the latest until 15:15. A falling pole with the flag upside down buys the put. A sideways stretch without a pole is no trade.",
       filled=_SHARE + "Pole and flag are only drawn in the video, which says that the pole may be small but must be there: all sizes in candles are ours. The narrow band is no higher than 2.5 average candles; "
              "the triangle has falling highs and rising lows, and a close above the line over the highs is its breakout. The stop is 1 point beyond the base, at least 5 points away. " + _OUT +
              "The start at 10:00 is what the trader says about their entries in general. The last entry at 14:45 and two trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []
    for i in H.today("09:59", "14:45"):
        s = P.color(H, i); f = _flag(H, i, s, Q) if s else None
        if f is not None: m = int(H.m[i]); out.append(I(D, s, m, P.stop_by(D, s, m, f[0], least=5.0, most=300.0), sig=_calm(H, i, s), tag=f"flag ({f[1]}) broken"))
    return out


# ------------------------------------------------------------------------------------------------------ R2-333-4
@strat("R2-333-4", "Sandwich: one red candle trapped between two green ones, then the breakout", "buy",
       P=dict(maxn=2, t0="09:59", t1="14:45", wait=3),
       notes="5-minute NIFTY from 10:00, only with the trend. In an up-trend one red candle stands between two green ones, and the second green one closes above the red one's high: everybody who sold in those "
             "five minutes is trapped. When one of the next three candles closes above the high of all three, before another red candle appears, the ATM call is bought with the stop under the sandwich's low. "
             "Sold when the price goes sideways, at the latest at 15:15. In a down-trend one green candle between two red ones and the break downwards buys the put, stop above the sandwich's high.",
       filled=_SHARE + "The trend before the sandwich is NIFTY against its 15-minute EMA 20. That the third candle must close beyond the whole middle candle is our reading of 'everybody who traded there is "
              "trapped'. The breakout has to follow, the trader says, and not another candle of the wrong colour: the closing price and the limit of three candles are ours. The stop is 1 point beyond the "
              "sandwich, at least 5 points away. No exit is named for this set-up. " + _OUT + "The start at 10:00 is what the trader says about their entries in general. The last entry at 14:45 and two "
              "trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 5); out = []; a = H.off; c = H.c
    for i in H.today("09:29", "14:45"):                                       # i: the third candle of the sandwich
        s = P.color(H, i)
        if i - 3 < a or not s or P.color(H, i - 1) != -s or P.color(H, i - 2) != s or s * (c[i] - (H.h if s > 0 else H.l)[i - 1]) <= 0 or P.view(D, int(H.m[i - 3])) != s: continue
        hi, lo = float(H.h[i - 2:i + 1].max()), float(H.l[i - 2:i + 1].min()); top, base = (hi, lo) if s > 0 else (lo, hi)
        for j in range(i + 1, min(i + 1 + Q["wait"], a + H.n)):
            if not np.isfinite(c[j]) or P.color(H, j) == -s: break
            if s * (c[j] - top) > 0:
                m = int(H.m[j]); out.append(I(D, s, m, P.stop_by(D, s, m, base, least=5.0, most=300.0), sig=_calm(H, j, s), tag="sandwich broken " + ("upwards" if s > 0 else "downwards"))); break
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-334: what the two scalps share
def _week_away(D):
    """the recorded expiry nearest to seven days away: 0 this week's, 1 next week's"""
    n = [abs((date.fromisoformat(x) - date.fromisoformat(D.d)).days - 7) for x in (D.near, D.next)]; return int(n[1] < n[0])


_WEEK = ("No trade on NIFTY's expiry day, and of the two recorded expiries the one nearest to a week away is bought (this week's in the first days after an expiry, next week's in the last days before "
         "one): the trader keeps about a week's distance. ")


# ------------------------------------------------------------------------------------------------------ R2-334-1
@strat("R2-334-1", "Break of a five-candle range on the option's own 1-minute chart", "buy",
       P=dict(strike="sig", days="no_exp", maxn=3, t0="09:20", t1="14:45", hold=10, n=5, k=2.5, least=5.0, most=10.0, tp=9.0),
       notes="A quick scalp read on the option's own 1-minute chart, not on NIFTY's. The at-the-money call and put are both watched. When the last five candles of one of them form a small range and the next one "
             "closes above its high, that option is bought. The stop is the low of the range, 5 to 10 rupees under the price paid; the target is 9 rupees, as in the trader's example (181 to 190). After ten "
             "minutes the position is closed in any case. A range that breaks downwards is traded on the other option, whose own chart then breaks upwards.",
       filled="How narrow a range is, is only said to be plain to see: here the five candles together are no higher than 2.5 average candles, and the low lies at most 10 rupees under the price, the trader's "
              "largest stop. They wait for the break; a close beyond the range is ours. The stop is given as 5 to 10 points without its place: the low of the range is ours, at least 5 away. The only target "
              "spoken is that example in a quiet market, though the title promises a big one. Positions are cut after 5 or 10 minutes: ten is used. " + _WEEK + "The strike shown is one step from NIFTY's price: ATM. One price a minute is recorded, so an option's candle is made of the prices at its "
              "start and end. Hours (9:20 to 14:45) and three trades a day are ours.")
def _(D, Q):
    e, n = _week_away(D), Q["n"]; a, b = T("09:20"), T("14:45"); cf = D.Cf; ok = np.isfinite(cf); out = []
    atm = np.where(ok, np.floor(np.where(ok, cf, 0) / 50 + .5) * 50, 0).astype(int)
    for K in sorted(set(atm[a:b + 1][ok[a:b + 1]].tolist())):
        for s in (1, -1):
            o = D.opt(s, K, e)
            if o is None: continue
            h, l, c = o["h"], o["l"], o["c"]; r = h - l; f = np.isfinite(r); x, y = np.concatenate([[0], np.cumsum(np.where(f, r, 0))]), np.concatenate([[0], np.cumsum(f)])
            for m in np.flatnonzero((atm == K) & np.isfinite(c)).tolist():
                if not a <= m <= b or m < n or not f[m - n:m].all(): continue
                hi, lo = float(h[m - n:m].max()), float(l[m - n:m].min())
                if not c[m] > hi: continue
                q = m - n if m - n > 5 else m - 1; p = max(q - 13, 0); w = (x[q + 1] - x[p]) / max(y[q + 1] - y[p], 1)      # the average candle before the range
                if hi - lo <= Q["k"] * w and c[m] - lo <= Q["most"]: out.append(opt_intent(s, m, K, e, pstop_pts=max(float(c[m]) - lo, Q["least"]), ptgt_pts=Q["tp"], tag="five-candle range broken"))
    return _order(out)


# ------------------------------------------------------------------------------------------------------ R2-334-2
@strat("R2-334-2", "1-minute plus candle after a run as a U-turn signal", "buy",
       P=dict(strike="sig", days="no_exp", maxn=3, t0="09:20", t1="14:45", hold=10, body=.1, tail=.3, look=10, run=3.0, least=5.0, most=10.0, rr_t=2.0),
       notes="1-minute scalp on a turn. NIFTY has been falling and then a candle shaped like a plus sign appears at the lowest point, a very small body in the middle with a tail on both sides, green or red: a "
             "U-turn is expected and the ATM call is bought at its close. After a rise the same candle at the highest point buys the ATM put. The stop is 5 to 10 rupees under the price paid, the target twice "
             "that, and after ten minutes the position is closed in any case.",
       filled="The trader looks at the option's own 1-minute chart. One price a minute is recorded for options, so their candles have no tails: the plus candle is read on NIFTY's 1-minute chart, which the ATM "
              "option follows. How small the body is, is only drawn: at most 10% of the candle, each tail at least 30%. A run: ten minutes that moved at least three average candles, with the plus candle at "
              "their end and no smaller than an average one. Whether to buy at the candle's close or on its break is not said: at its close. The stop's place is not said either: half of NIFTY's distance to "
              "the candle's end, kept within the 5 to 10 rupees the trader names. No target is given: 2 x the risk. Positions are cut after 5 or 10 minutes: ten is used. " + _WEEK +
              "Strike ATM, hours (9:20 to 14:45) and three trades a day are ours.")
def _(D, Q):
    H = P.hist(D, 1, 1); e, a = _week_away(D), H.off; o, h, l, c = H.o, H.h, H.l, H.c; r = h - l; out = []
    with np.errstate(invalid="ignore"): plus = (r > 0) & (abs(c - o) <= Q["body"] * r) & (h - np.maximum(o, c) >= Q["tail"] * r) & (np.minimum(o, c) - l >= Q["tail"] * r)
    for i in np.flatnonzero(plus[a:] & np.isfinite(c[a:])).tolist():
        i += a; m = int(H.m[i]); w = H.atr(i - 1); b = max(i - Q["look"], a)
        if not T("09:20") <= m <= T("14:45") or i - b < 3 or r[i] < w: continue
        up, dn = float(np.nanmax(h[b:i])), float(np.nanmin(l[b:i])); s = 1 if l[i] <= dn and up - l[i] >= Q["run"] * w else -1 if h[i] >= up and h[i] - dn >= Q["run"] * w else 0
        if not s or not D.quoted(s, D.atm(m), m, e): continue
        d = min(max(.5 * (abs(float(c[i]) - float(l[i] if s > 0 else h[i])) + 1), Q["least"]), Q["most"])
        out.append(opt_intent(s, m, D.atm(m), e, pstop_pts=d, ptgt_pts=Q["rr_t"] * d, tag="plus candle after a " + ("fall" if s > 0 else "rise")))
    return out


# ------------------------------------------------------------------------------------------------------ R2-335
_TEN = ("HDFCBANK", "ICICIBANK", "RELIANCE", "BHARTIARTL", "SBIN", "TCS", "INFY", "AXISBANK", "LT", "KOTAKBANK")


def _share(D, n):
    """a share's 5-minute closes today [75], a missing one replaced by one of the two before it (as D.moves does), and yesterday's close; None if unknown"""
    o = D.stk(n)
    if o is None or not np.isfinite(o["pc"]): return None
    c = o["c"]; x = c.copy()
    for k in (1, 2): x[k:] = np.where(np.isfinite(x[k:]), x[k:], c[:-k])
    return x, float(o["pc"])


def _shares(D):
    """the points of the ten heaviest shares at each 5-minute candle [75], -3 .. 3: each counts for a rise above yesterday's close and its average price of today, against it below both"""
    z = []
    for n in _TEN:
        o = _share(D, n)
        if o is None: continue
        c, pc = o; ok = np.isfinite(c); avg = np.cumsum(np.where(ok, c, 0)) / np.maximum(np.cumsum(ok), 1)
        with np.errstate(invalid="ignore"): z.append(np.where(ok, 1.0 * (c > np.maximum(avg, pc)) - 1.0 * (c < np.minimum(avg, pc)), np.nan))
    if len(z) < 8: return np.full(75, np.nan)
    z = np.array(z); k = np.isfinite(z).sum(0); return np.where(k >= 8, 3 * np.nansum(z, 0) / np.maximum(k, 1), np.nan)


def _sectors(D):
    """the points of the sectors at each 5-minute candle [75], -2 .. 2: rising less falling ones, by the average move of their NIFTY shares from yesterday's close"""
    up, n = np.zeros(75), np.zeros(75)
    for names in E.SECTORS.values():
        a, k = np.zeros(75), np.zeros(75)
        for o in (_share(D, x) for x in names):
            if o is None: continue
            r = o[0] / o[1] - 1
            with np.errstate(invalid="ignore"): f = abs(r) < .2
            a += np.where(f, r, 0); k += f
        up += np.sign(a) * (k > 0); n += k > 0
    return 2 * up / np.maximum(n, 1)


def _writers(D):
    """open interest of this week's options, carried forward: f(s, m) -> [(contracts, strike)] at the money and the four strikes beyond it (calls above, puts below)"""
    oi = {}
    def at(s, K):
        if (s, K) not in oi: o = D.opt(s, K, 0); oi[s, K] = None if o is None else E.ffill(o["oi"])
        return oi[s, K]
    def f(s, m):
        a = D.atm(m); v = [(at(s, a + 50 * s * k), a + 50 * s * k) for k in range(5)]; return [(float(x[m]), K) for x, K in v if x is not None and np.isfinite(x[m])]
    return f


@strat("R2-335", "Ten points for the day: heavyweights, open interest, sectors, world markets", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", need=5.0, rr_t=2.0),
       notes="The day gets up to ten points for or against a rise. Three points: the ten heaviest shares of NIFTY, each for a rise when it stands above yesterday's close and above its average price of today, "
             "against it when below both. Three points: open puts at and under the price against open calls at and above it. Two points: rising against falling sectors. Two points: the world's markets, seen "
             "in NIFTY's opening gap. When the sum reaches five, the ATM call is bought; at minus five the ATM put; in between the market consolidates and nothing is done. The stop is just beyond the "
             "strike with the most open puts under the price (for a put: the most open calls above it), 10 to 40 NIFTY points away, the target twice the risk.",
       filled="The video only teaches the scoring, by eye, with points that do not add up (the world's markets get two points, later five). It names no score at which to buy, and no entry, stop or target: half of the ten "
              "points, read at every 5-minute candle from 9:20 to 14:45, is ours, and so are the stop at the strikes it calls support and resistance and the target of 2 x the risk. The captions lose two of the "
              "ten names: SBI and TCS complete the list. Open interest of single shares, US futures, gold, silver and crude oil are not recorded: NIFTY's opening gap, its answer to the night, stands in for "
              "the world (up or down more than 0.15%: two points). No strike is named: ATM of this week. Two trades a day, the second when the score has fallen back and reaches five again; out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); pts = _shares(D) + _sectors(D) + 2.0 * P.gap_kind(D); W = _writers(D); out = []; was = 0
    for i in H.today("09:20", "14:45"):
        m = int(H.m[i]); c, p = W(1, m), W(-1, m); a, b = sum(x for x, _ in c), sum(x for x, _ in p)
        x = pts[(m + 1) // 5 - 1] + (3 * (b - a) / (a + b) if a + b > 0 else 0.0); now = 1 if x >= Q["need"] else -1 if x <= -Q["need"] else 0
        if now and now != was:
            wall = max(p if now > 0 else c, default=(0, float("nan")))[1]
            out.append(I(D, now, m, P.stop_by(D, now, m, wall), rr=Q["rr_t"], tag=f"{abs(x):.1f} of 10 points for a {'rise' if now > 0 else 'fall'}"))
        was = now
    return out


# ------------------------------------------------------------------------------------------------------ R2-336
def _five(D, Q, pos, m):
    """5 paise up or down from the option's price at the purchase, read at the end of every minute"""
    a = pos.x.setdefault("a", pos.price(0, pos.m0)); p = pos.price(0, m)
    return "5 paise up" if p >= a + Q["step"] - .001 else "5 paise down" if p <= a - Q["step"] + .001 else None


@strat("R2-336", "5-paise scalps in far out-of-the-money options of Rs 1 to 3", "buy",
       P=dict(strike="sig", maxn=10, lo=1.0, hi=3.3, off=.25, vol=100000.0, move=.15, step=.05, lots=14), manage=_five,
       notes="In the first hour, and on days without an expiry also in the last hour: when NIFTY has risen since the open, a far out-of-the-money put of this week that costs Rs 1 to 3.30 is bought, when it has "
             "fallen a far call. The option's own price must have come down first, by at least a quarter from its high of the day (Rs 3 to 2.25), and it must be traded briskly, at least 1 lakh pieces in the last 20 "
             "minutes. Of these the farthest strike is taken. It is sold as soon as the price is 5 paise higher or 5 paise lower. On the expiry day nothing is held after 1:30 pm. Such cheap options are "
             "on the recorded list mostly on the expiry day and the day before it, so there are trades on about one day in three, and most of them last only a minute or two.",
       filled="The video trades Bank Nifty: played on NIFTY, with the same prices, since 5 paise is the smallest step of both. The trader works the order book by hand; here one price a minute is recorded and the account "
              "buys at the asking price and sells at the bid. This gap and the charges weigh more than 5 paise, so the account shows the rule and not the trader's own fills. An order is 900 pieces in the video: 14 lots of 65. "
              "'The market has risen' has no size: at least 0.15% from the open. The count of buyers and sellers is not recorded and is left out, and so are the small trades between the two hours, averaging "
              "down, and holding a Friday purchase until its price comes back. The trader's sums speak of 100 trades a day: at most ten here.")
def _(D, Q):
    out = []; c = D.Cf; hours = [(1, T("10:15") - 1)] + ([] if D.is_exp else [(T("14:30") - 1, T("15:10") - 1)]); ok = {}
    for s in (1, -1):
        for K in sorted(D.strikes(), reverse=s > 0):                          # the farthest strike first
            o = D.opt(s, K, 0)
            if o is None: continue
            v = np.concatenate([np.zeros(20), np.cumsum(np.nan_to_num(o["v"]))]); x = o["c"]
            with np.errstate(invalid="ignore"): f = (x >= Q["lo"]) & (x <= Q["hi"]) & (x <= (1 - Q["off"]) * np.fmax.accumulate(o["h"]) + .001) & (v[20:] - v[:-20] >= Q["vol"])
            if f.any(): ok[s, K] = f
    if not ok: return out
    for a, b in hours:
        for m in range(a, b + 1):
            z = 100 * (c[m] / D.open - 1); s = -1 if z >= Q["move"] else 1 if z <= -Q["move"] else 0
            K = next((k for (d, k), f in ok.items() if d == s and f[m]), None) if s and np.isfinite(D.C[m]) else None
            if K is not None: out.append(opt_intent(s, m, K, 0, lots=Q["lots"], tag=f"far {'call' if s > 0 else 'put'}, market {'down' if s > 0 else 'up'}", **({"tx": "13:30"} if D.is_exp else {})))
    return out
