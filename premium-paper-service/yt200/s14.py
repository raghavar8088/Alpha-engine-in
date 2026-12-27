"""Coder 14: R2-086 and R2-178 (order blocks), R2-195 (1-hour gap), R2-152 (support broken at the open), R2-121 R2-184 (rules of the daily chart, played as
day trades on the days they hold), R2-192-1 (a star on the daily chart, held for days)."""
from datetime import date
from types import SimpleNamespace

import numpy as np
from yt200 import pats as P
from yt200.kit import strat, T, I, sig_from


def _trail(D, Q, pos, m):
    """the stop follows just behind every new 5-minute higher low (lower high for puts) made since the entry; a level counts from the minute after it is known"""
    if pos.m0 < 0: return None
    s, lv = pos.s, pos.x.get("lv")
    if lv is not None and s * ((D.L[m] if s > 0 else D.H[m]) - lv) <= 0: return "trailing stop at the last swing"
    H = P.hist(D, 5); i = P.at(H, m)
    if i >= H.off and H.m[i] == m:
        L = P.last_swings(H, i, -s, 1)
        if L and H.m[L[0][0]] > pos.m0 and (lv is None or s * (L[0][1] - s * Q["buf"] - lv) > 0): pos.x["lv"] = L[0][1] - s * Q["buf"]
    return None


def _days(D, n):
    """the last n daily candles before today as one chart, the newest last"""
    d = D.daily_series(n); d = d[np.isfinite(d).all(1)]; return SimpleNamespace(o=d[:, 0], h=d[:, 1], l=d[:, 2], c=d[:, 3], n=len(d))


# ------------------------------------------------------------------------------------------------------ R2-086
def _blocks86(H):
    """order blocks as this video marks them -> [(side, near edge, far edge, index from which the block may be used)], all three rules met when it is known"""
    if "b86" in H._c: return H._c["b86"]
    out = []
    for q in range(6, len(H.c)):
        if not np.isfinite(H.c[q]): continue
        for s in (1, -1):
            if P.bos(H, q, s) is None: continue                                # a body closes beyond the last swing high
            L = P.last_swings(H, q - 1, s, 2)
            if len(L) < 2 or s * (L[0][1] - L[1][1]) >= 0: continue            # after a falling market: that high lies under the one before
            j = next((x for x in range(q - 1, max(q - 9, 3), -1) if P.color(H, x) == -s), None)
            if j is None: continue
            w = max(q, j + 2); g = j
            if w >= len(H.c) or not np.isfinite(H.c[w]): continue              # the third candle is not there yet
            if P.inside(H, j): g = z = j - 1                                   # an inside candle: its mother candle is the block
            else:
                z = j
                while j - g < 2 and P.color(H, g - 1) == -s and P.rng(H, g - 1) < H.atr(g - 2) and P.rng(H, j) < H.atr(j - 1): g -= 1      # two or three small ones are one block
            if g == z == j and P.body(H, j) >= .6 * P.rng(H, j): lo, hi = sorted((float(H.o[j]), float(H.c[j])))
            else: lo, hi = float(H.l[g:z + 1].min()), float(H.h[g:z + 1].max())
            x, far = (H.l, float(H.l[g:z + 1].min())) if s > 0 else (-H.h, float(H.h[g:z + 1].max())); near = hi if s > 0 else lo
            if not s * far < x[g - 1]: continue                                # rule 2: it went beyond the candle before
            if not x[j + 2] > s * (H.h if s > 0 else H.l)[j]: continue         # rule 1: a gap between it and the third candle
            f = np.flatnonzero(x[j + 1:] > s * near)                           # rule 3: once the price has left the block ...
            if not len(f): continue
            v = j + 1 + int(f[0]); w = max(w, v)
            if not (x[v:w + 1] <= s * near).any(): out.append((s, near, far, w))      # ... it has not been back
    H._c["b86"] = out; return out


@strat("R2-086", "Order block with sweep and gap, entry on a change of character one chart lower", "buy", manage=_trail,
       P=dict(maxn=2, t0="09:20", t1="14:45", buf=5.0, book=2.0, charts=((60, 20, 5, 5), (15, 10, 1, 1))),
       notes="A falling market turns: a candle closes above the last swing high, and the last red candle before that move is the order block. It counts only if it went under "
             "the low of the candle before it, if a gap lies between it and the third candle, and if NIFTY has not been back in it since. When NIFTY comes into the block for "
             "the first time and a candle of the smaller chart then closes above its last swing high (the change of character), the ATM call is bought. Stop 5 points under "
             "the low made in the block; half leaves at 1:2, the rest at an old high, and the stop follows under every new 5-minute higher low. The mirror buys the put.",
       filled="The video names no option: the ATM option of this week. Of its three entries (limit order at the edge, limit order in the middle of a big candle, change of character on the "
              "small chart) the last is played, which the trader calls the safest. Their example is a 1-hour block with a 5- or 1-minute entry; on NIFTY that alone gives about eight trades a "
              "year, so 15-minute blocks with a 1-minute entry are played too. Falling market: the broken high lies under the one before. A big body is 60% of the candle (then only the body "
              "is the block); two or three small red candles in a row are one block; for an inside candle it is the one before. Of 5 to 10 points buffer 5, of 50 or 70% at 1:2 or 1:3 "
              "half at 1:2. A block is dropped once a candle closes beyond it. The risk of 1 to 2% of the capital is not modelled. Ours: 9:20 to 14:45, two trades a day.")
def _(D, Q):
    out = []; a, b = T("09:20"), T("14:45")
    for big, nd, small, ns in Q["charts"]:
        A = P.hist(D, big, nd)
        for s, near, far, w in _blocks86(A):
            x = A.l if s > 0 else -A.h; k = int(A.m[w]); came = None           # k: the minute it is known at, -1 for an earlier day
            if w < A.off and (x[w + 1:A.off] <= s * near).any(): continue      # touched on an earlier day
            with np.errstate(invalid="ignore"):
                if not ((D.L if s > 0 else -D.H)[k + 1:b + 1] <= s * near).any(): continue
            H = P.hist(D, small, ns)
            for i in H.today("09:15", "14:45"):
                if H.t0[i] <= k: continue
                if came is None:
                    if s * ((H.l if s > 0 else H.h)[i] - near) > 0: continue
                    came = i
                if s * (H.c[i] - far) < 0: break                               # closed through the block
                if P.bos(H, i, s) is None or H.m[i] < a: continue
                m = int(H.m[i]); ext = float(H.l[came:i + 1].min() if s > 0 else H.h[came:i + 1].max()); st = P.stop_by(D, s, m, ext - s * (Q["buf"] - 1), most=300); r = abs(D.Cf[m] - st)
                old = [p for y, p in P.last_swings(A, P.at(A, m), s, 12) if s * (p - D.Cf[m]) > Q["book"] * r]
                out.append(I(D, s, m, st, rr=Q["book"], itgt2=(min(old) if s > 0 else max(old)) if old else None, tag=f"{big}-minute block, {small}-minute turn")); break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-178
def _swept(H, x, s, y):
    """candle x took the stops beyond one of the last three swing lows (highs for s -1) or beyond the day before's low (high) and closed back"""
    L = [p for _, p in P.last_swings(H, x - 1, -s, 3)] + ([y[1 if s > 0 else 0]] if y else []); return any(P.sweep(H, x, s, level=p) is not None for p in L)


@strat("R2-178", "Order block after a sweep, break and gap, bought at the middle of its body, 15-minute", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45"),
       notes="15-minute NIFTY: the last red candle before a fast rise is the order block when lows were swept just before the rise (a wick under a recent swing low or "
             "yesterday's low, close back above it), the rise closed above the last major high, and it left a gap between three candles. An old high above that nobody has "
             "touched since must be left as the target. The ATM call is bought when NIFTY comes back to the middle of the block's body, only the first time, with the stop "
             "under the block's low with its wick. If a 15-minute candle closes under the middle, the trade is left at once. The mirror buys the put.",
       filled="The video names no option: the ATM option of this week is bought. 'Major' high or low: a turning point with three candles on each side; the sweep must come from the block's "
              "candle or one of the two before it, under any of the last three swing lows. The target is the nearest untouched turning point (or yesterday's high or low) at least 1 x the risk away; the examples gave 1:3 and "
              "1:4. Blocks of the last ten sessions; one that NIFTY reaches before 9:20 counts as missed, and a missed trade is not chased. The examples are gold, "
              "Bitcoin, Euro and Ether in the London and New York sessions: ours are the hours 9:20 to 14:45, two trades a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 15, 10); out = []; a, b = T("09:20"), T("14:45"); end = min(b, 374 if D.cut is None else D.cut); hi, lo, n = H.h, H.l, len(H.c)
    pd = {}                                                                   # the day before's high and low for every candle
    for t in set(H.day.tolist()):
        w = H.day == t + 1
        if w.any(): pd[t] = float(np.nanmax(hi[w])), float(np.nanmin(lo[w]))
    for q in range(8, n):
        if not np.isfinite(H.c[q]): continue
        for s in (1, -1):
            if P.bos(H, q, s, 3) is None: continue
            j = next((x for x in range(q - 1, max(q - 9, 4), -1) if P.color(H, x) == -s), None)
            if j is None: continue
            y = pd.get(int(H.day[j]))
            if not any(_swept(H, x, s, y) for x in (j, j - 1, j - 2)): continue
            near, far = (lo, hi) if s > 0 else (-hi, -lo)                      # in the direction of s: each candle's side towards the block, and the other
            g = next((x for x in range(j + 2, min(q + 2, n)) if np.isfinite(H.c[x]) and near[x] > far[x - 2]), None)
            if g is None: continue
            w = max(q, g); mid = float(H.o[j] + H.c[j]) / 2
            if (near[j + 2:w + 1] <= s * mid).any() or (w < H.off and (near[w + 1:H.off] <= s * mid).any()): continue      # touched already
            k = int(H.m[w]) if w >= H.off else -1; X = (D.L if s > 0 else -D.H)[k + 1:end + 1]
            with np.errstate(invalid="ignore"): f = np.flatnonzero(X <= s * mid)
            if not len(f) or k + 1 + f[0] < a: continue
            m = k + 1 + int(f[0]); st = P.stop_by(D, s, m, float(lo[j] if s > 0 else hi[j]), least=5, most=300)
            if s * (D.Cf[m] - (lo[j] if s > 0 else hi[j])) <= 0 or ((m + 1) % 15 == 0 and s * (D.Cf[m] - mid) < 0): continue      # already through the block
            i = P.at(H, m) + 1; r = abs(mid - st); run = float(np.nanmax((D.H if s > 0 else -D.L)[int(H.t0[j]) if j >= H.off else 0:m + 1]))
            old = [(x, s * p) for x, p in P.last_swings(H, w, s, 20, 3) if x < j] + ([(int(np.argmax(H.day == H.day[j])) - 1, s * y[0 if s > 0 else 1])] if y else [])
            old = [p for x, p in old if p - s * mid >= r and p > run and not (far[x + 1:i] >= p).any()]      # untouched since it was made, at least as far as the risk
            if not old: continue
            with np.errstate(invalid="ignore"): ex = sig_from(D, 15, s * (H.c[H.off:] - mid) < 0)
            out.append(I(D, s, m, st, tgt=s * min(old), ref=mid, sig=ex, tag="middle of the order block"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-195
@strat("R2-195", "1-hour fair value gap, bought when NIFTY comes back to it, target 1:3", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=3.0),
       notes="1-hour NIFTY. A big green candle leaves a gap when the high of the candle before it and the low of the candle after it do not meet: that space is marked. "
             "When the price comes back to it for the first time, the ATM call is bought. Stop just under the gap, target three times the risk. The mirror, a gap left by "
             "a big red candle, buys the put.",
       filled="Taught on Ether futures, no option is named: the ATM option of this week is bought. The stop is only shown on the screen (about 16 dollars, 0.4% of the price, 'by the "
              "strategy'): just beyond the far edge of the gap, not made smaller, as the trader insists. The put side is not spoken: the mirror. The exact price is not said either: at the "
              "first touch of the gap's near edge, once a gap. Big candle: body 60% of its range and at least the average size. Gaps of the last ten sessions. The lesson's main "
              "subject, the position size from the stop (at most 2 to 5% of the capital), is not modelled. Ours: hours 9:20 to 14:45, two trades a day, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 60, 10); out = []; a = T("09:20"); end = min(T("14:45"), 374 if D.cut is None else D.cut)
    for s in (1, -1):
        for lo, hi, q in P.gaps(H, len(H.c) - 1, s, look=100, fresh=False):
            if P.strong(H, q - 1) != s: continue
            near, far = (hi, lo) if s > 0 else (-lo, -hi); x = H.l if s > 0 else -H.h
            if q < H.off and (x[q + 1:H.off] <= near).any(): continue          # touched on an earlier day
            k = int(H.m[q]) + 1 if q >= H.off else 0; X = (D.L if s > 0 else -D.H)[k:end + 1]
            with np.errstate(invalid="ignore"): f = np.flatnonzero(X <= near)
            if not len(f): continue
            m = k + int(f[0])
            if m < a:                                                          # touched in the first minutes: still there at 9:20?
                if (X[:a - k + 1] <= far).any() or not s * D.Cf[a] <= near: continue
                m = a
            if not s * D.Cf[m] > far: continue                                 # fell right through it
            out.append(I(D, s, m, P.stop_by(D, s, m, lo if s > 0 else hi, most=300), rr=Q["rr_t"], tag="back at the 1-hour gap"))
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-152
def _broken(D, s, near=.005):
    """the daily support (s -1; resistance for s 1) that stood for three days and that today's open lies beyond -> the level or None"""
    d = _days(D, 8); x = -d.l if s < 0 else d.h; c = s * d.c; o = s * D.open; L = []
    if d.n < 5 or not np.isfinite(o): return None
    for e in (d.n, d.n - 1):                                                  # broken by today's open, or by yesterday's close
        w = x[e - 3:e]; lv = float(w.max())
        if w.max() - w.min() <= near * abs(lv) and (e == d.n or c[-1] > lv): L.append(lv)
    r = (np.ceil(D.open / 500) if s < 0 else np.floor(D.open / 500)) * 500      # a round 500 that held on the last three days' closes
    if (s * (d.c[-3:] - r) <= 0).all(): L.append(float(s * r))
    L = [v for v in L if o > v]; return s * min(L) if L else None


@strat("R2-152", "Daily support broken: back under the day's open, or a flag that breaks", "buy",
       P=dict(maxn=2, t0="09:20", t1="14:45", rr_t=2.0),
       notes="A support that held for three days on the daily chart, or a round 500, is broken: the day opens under it. First entry: NIFTY trades above its opening price for ten minutes "
             "or more and then a 5-minute candle closes back under it: the ATM put is bought. Second entry: under the opening price NIFTY falls, rests in a flag, and a "
             "candle closes under the flag: put with half the quantity, stop over the flag's upper end, target a move as long as the first one. Two trades a day at most. A resistance "
             "broken upwards gives the mirror with calls; if the daily trend is down, a second resistance must be passed too, as the trader asks.",
       filled="The video names no option: the ATM option of this week is bought. The call side is only touched on: it is the mirror. The support: the lows of the last three days lie within 0.5% "
              "of each other, broken by today's open or yesterday's close. The intraday chart is not named: 5 minutes. No stop is said for the first entry: just beyond the signal "
              "candle and the opening price, 10 to 40 points; its target is 2 x the risk. Flag: four to eight candles in a band of at most 2.5 average candles, no higher than the fall "
              "before it is long. Two lots on the first entry, one on the second. Ours: hours 9:20 to 14:45, one position at a time, out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); out = []; day = H.today("09:15", "14:45"); op = D.open
    for s in (1, -1):
        lv = _broken(D, s)
        if lv is None: continue
        def ok(m):
            """a call against the daily trend needs a second resistance behind it"""
            if s < 0 or P.day_view(D) > 0: return True
            x = P.around(P.sr(D, m, own=False), lv, .001 * lv)[0]; return x != x or D.Cf[m] > x
        side = 0; first = False
        for i in day:
            m = int(H.m[i]); c = s * (H.c[i] - op)
            if not first and side >= 2 and c > 0:                              # back beyond the opening price after ten minutes on its other side
                first = True
                if ok(m): out.append(I(D, s, m, P.stop_by(D, s, m, min(H.l[i], op) if s > 0 else max(H.h[i], op)), rr=Q["rr_t"], lots=2, tag="back through the opening price"))
            side = side + 1 if c < 0 else 0
            for n in (8, 7, 6, 5, 4):
                x = P.box(H, i, n)
                if x is None or i - n < H.off: continue
                hi, lo = x; near, back = (hi, lo) if s > 0 else (lo, hi)
                if s * (back - op) <= 0 or s * (H.c[i] - near) <= 0: continue
                ext = float(H.h[H.off:i].max() if s > 0 else H.l[H.off:i].min()); pole = s * (ext - op)
                before = float(H.h[H.off:i - n + 1].max() if s > 0 else H.l[H.off:i - n + 1].min())
                if pole < hi - lo or s * (before - near) < 0: continue         # no fall before the rest, or the rest itself went on falling
                if ok(m): out.append(I(D, s, m, P.stop_by(D, s, m, back, most=300), pts=pole, lots=1, tag="flag broken"))
                break
    return sorted(out, key=lambda x: x["m"])


# ------------------------------------------------------------------------------------------------------ R2-121
def _fall(D, least):
    """the last fall of at least `least` on the daily chart, up to yesterday -> (its high, its low, the highest price since NIFTY was back over the 61.8% line, or None
    while it has not been). A fall ends, as the trader says, when NIFTY trades above 61.8% of it."""
    d = _days(D, 400); hi = lo = None; top = 0.0; up = True
    for h, l in zip(d.h, d.l):
        if up:
            if l <= top * (1 - least): hi, lo, up = top, l, False
            elif lo is not None and l < lo: hi, lo, up = max(hi, top), l, False
            else: top = max(top, h)
        elif l < lo: lo = l
        elif h > lo + .618 * (hi - lo): up, top = True, h
    return None if lo is None else (float(hi), float(lo), float(top) if up else None)


@strat("R2-121", "Above the 61.8% line of a fall of 5% or more, on the way to 100 and 127%", "buy",
       P=dict(side="call", maxn=1, t0="09:19", t1="14:45", least=.05),
       notes="Daily NIFTY: the last fall of at least 5% is measured from its high to its low. Once NIFTY trades above 61.8% of the way back, the fall is over and the trader "
             "expects one green day after another up to the 100% line and then, faster, to 127%. So on every day of that stretch the first 5-minute candle that closes above "
             "the 61.8% line buys the ATM call. Half leaves at the 100% line, the rest at 127%, else at 15:15. After 127% has been reached the account rests until NIFTY has "
             "fallen 5% again and is on its way back.",
       filled="Taught as a trade held for weeks on the daily chart; the trader says it helps intraday too, as a momentum trade upwards, and so it is played: a new call each day, out by 15:15. The "
              "video names no option: this week's ATM call. No stop is given: just under the signal candle, 10 to 40 NIFTY points. It is not said whether a candle must close above the line: "
              "a 5-minute one here. Only the way up is taught, the falling market is left for another video: no puts. A short at 127% after two or three days of rest is mentioned as "
              "a chance without a rule and left out.")
def _(D, Q):
    x = _fall(D, Q["least"])
    if x is None: return []
    hi, lo, top = x; line = {f: lo + f * (hi - lo) for f in (.618, 1.0, 1.27)}; H = P.hist(D, 5)
    if top is not None and top >= line[1.27]: return []
    for i in H.today("09:19", "14:45"):
        m = int(H.m[i]); c = float(D.Cf[m])
        if P.so_far(D, m)[0] >= line[1.27]: return []
        if H.c[i] > line[.618]:
            st = P.stop_by(D, 1, m, H.l[i]); L = [v for v in (line[1.0], line[1.27]) if v - c >= c - st]; far = not L or L[0] - c > 1500
            return [I(D, 1, m, st, tgt=None if far else L[0], tag="above 61.8% of the last fall", **({"itgt2": L[1]} if len(L) > 1 and not far else {}))]
    return []


# ------------------------------------------------------------------------------------------------------ R2-184
def _left_range(D, weeks, wide):
    """the last multi-week range that NIFTY left by a daily close and whose move is not over yet, up to yesterday -> (side, target) or None. A range: all daily closes since
    the close of the week `weeks` weeks back lie within `wide` of each other; the highest and the lowest are its borders. Over: the height of the range has been made
    beyond it, or a day closes back through its other side."""
    a = max(D.ix - 130, 0); d = D.daily_series(130); wk = [date.fromisoformat(x).isocalendar()[:2] for x in D.IX.dates[a:D.ix]]; ends = []; out = None
    for t in range(len(d)):
        _, h, l, c = d[t]
        if t and wk[t] != wk[t - 1]: ends.append(t - 1)                        # that week is over, with this close
        if len(ends) >= weeks:
            x = d[ends[-weeks]:t, 3]; hi, lo = float(x.max()), float(x.min())
            if hi - lo <= wide * lo and not lo <= c <= hi: out = (1, 2 * hi - lo, lo) if c > hi else (-1, 2 * lo - hi, hi)
        if out:
            s, far, back = out
            if s * ((h if s > 0 else l) - far) >= 0 or s * (c - back) < 0: out = None
    return out and out[:2]


@strat("R2-184", "Four-week range left by a daily close, then the last day's high passed", "buy", manage=_trail,
       P=dict(maxn=1, t0="09:19", t1="14:45", weeks=4, wide=.025, buf=1.0),
       notes="Four weeks in which all daily closes of NIFTY lie within 2.5% of each other are a range (the trader's 400 to 500 points), and nothing is traded in it. When a "
             "day closes above it, the close alone is not enough: on the days after, the first 5-minute candle that closes above the high of the day before buys the ATM call. "
             "The stop starts under the last 5-minute swing low and follows every new higher low; the target is the height of the range added to it. The move counts until "
             "that target, or until a day closes back under the range. A close below the range is the mirror with puts.",
       filled="Taught for a position held for weeks to months: here every day of the move is its own trade, out at 15:15. The video names no option: this week's ATM option. The day's own numbers "
              "(support 25,480, resistance 26,000 to 26,500) become the lowest and highest daily close since the first of the last four weekly closes (620 points on the day of the video). Which swing to trail under is "
              "not said: 5-minute turning points; the first stop is 10 to 40 points away. For the short side only the close under the range is taught: the last day's low is "
              "the mirror. Ours: one trade a day, 9:20 to 14:45. Left out: the 2.5-year range of 4,000 points, and the remark that 50 points over a round thousand can start "
              "a short-covering move, which has no rule here.")
def _(D, Q):
    x = _left_range(D, Q["weeks"], Q["wide"])
    if x is None: return []
    s, far = x; H = P.hist(D, 5); i = P.break_at(H, D.PH if s > 0 else D.PL, s, H.today("09:19", "14:45"))
    if i is None: return []
    m = int(H.m[i]); L = P.last_swings(H, i, -s, 1); st = P.stop_by(D, s, m, L[0][1] if L else H.l[i] if s > 0 else H.h[i])
    if s * (far - D.Cf[m]) < 10 or s * ((P.so_far(D, m)[0] if s > 0 else P.so_far(D, m)[1]) - far) >= 0: return []      # the move has been made
    return [I(D, s, m, st, tgt=far, tag="last day's high passed after a range" if s > 0 else "last day's low passed after a range")]


# ------------------------------------------------------------------------------------------------------ R2-192-1
def _star(D, n, wide):
    """the last shooting star at the top of the daily chart, once a day has closed under its support, up to yesterday -> (support, round figure below, the star's high) or None. Over: a close
    above the star's high, or the round figure is reached."""
    d = _days(D, 120); x = None
    for t in range(21, d.n):
        if P.pin(d, t) < 0 and d.h[t] >= d.h[t - 20:t].max() * .998:           # at the highest prices of a month
            w = d.c[t - n:t]; x = {"top": d.h[t], "sup": float(w.min() if w.max() - w.min() <= wide * w.min() else d.l[t - 1]), "tgt": None}
        elif x and d.c[t] > x["top"]: x = None
        elif x and x["tgt"] is None:
            if d.c[t] < x["sup"]: x["tgt"] = float(np.ceil((d.c[t] - 50) / 500) - 1) * 500
        elif x and d.l[t] <= x["tgt"]: x = None
    return (x["sup"], x["tgt"], float(x["top"])) if x and x["tgt"] else None


def _above_star(D, Q, pos, m):
    """the sellers' stop: a day that closes above the star's high"""
    x = _star(D, Q["quiet"], Q["wide"])
    if x is None: return "the setup is over" if pos.m0 < 0 else None
    return "NIFTY closes above the star" if m >= T("15:14") and D.Cf[m] > x[2] else None


@strat("R2-192-1", "Daily shooting star at the top, put after a close under the support", "buy", manage=_above_star,
       P=dict(side="put", expiry="next", maxn=1, t0="09:19", t1="14:45", quiet=8, wide=.02),
       notes="Daily NIFTY: a shooting star at the top of a rise is a warning, not yet a trade. If NIFTY stood in a range before it, a day must close under that range; if it had risen "
             "straight, under the candle before the star. On the next day the first 5-minute candle that closes under that support buys the ATM put of next week, held for "
             "days: to the next lower round 500, until a day closes above the star's high, or to the expiry day. Between support and resistance nothing is traded. A rare "
             "trade: such a star comes about four times a year, but only two were confirmed in the last two years, so the account can rest for a year.",
       filled="The video names no option: next week's ATM put, because the sale is held for days. The stop is what the trader says of the sellers, that they do not cover before a day closes above the star (read at 15:14); "
              "a nearer one is not given. Star: upper wick at least twice the body and the lower wick, at the highest prices of the last 20 sessions. Range: the eight closes "
              "before it (the title's 'eight silent candles') within 2%; its support is their lowest close. Round figure: the next 500 at least 50 points under the confirming close. Only "
              "the sale is taught: no calls. Left out: selling the top and buying the bottom of the range, which the trader leaves to those who know how.")
def _(D, Q):
    x = _star(D, Q["quiet"], Q["wide"])
    if x is None: return []
    sup, tgt, _top = x; H = P.hist(D, 5)
    for i in H.today("09:19", "14:45"):
        m = int(H.m[i])
        if P.so_far(D, m)[1] <= tgt: return []
        if H.c[i] < sup: return [I(D, -1, m, tgt=tgt, carry="expiry", x_next="15:15", tag="under the support after a shooting star")]
    return []
