"""Coder 21: R1-222 R1-223-1 R1-223-2 R1-235 R1-236 R2-030-1 R2-268 (averages in order on 5 minutes, 3 minutes and days, Renko bricks, yesterday's high and
low, an option's own VWAP, the first 15-minute candle)."""
import math

import numpy as np

from yt200 import eng as E, pats as P
from yt200.kit import strat, T, I, opt_intent, opt_vwap, sig_from


def _crosses(f, g):
    """at every candle: (index of the last cross of f and g up to it, its direction +1 / -1); direction 0 before the first one"""
    with np.errstate(invalid="ignore"): u, d = E.cross_up(f, g), E.cross_dn(f, g)
    x = u.astype(int) - d; k = np.maximum.accumulate(np.where(x != 0, np.arange(len(x)), 0)); return k, x[k]


# ------------------------------------------------------------------------------------------------------ R1-222
def _rest(D, Q, pos, m):
    """the second half: a call is trailed under the last finished 5-minute candle's low, a put over the last swing high"""
    if pos.m0 < 0 or pos.legs[0]["open"] or m <= pos.m0 + 1: return None
    H = P.hist(D, 5); i = P.at(H, m - 1); s = pos.s; L = P.last_swings(H, i, 1, 1) if s < 0 else None
    lv = float(H.l[i]) if s > 0 else L[0][1] if L else pos.ref; old = pos.x.get("lv", pos.ref); lv = pos.x["lv"] = max(lv, old) if s > 0 else min(lv, old)
    return "trailing stop" if (D.L[m] <= lv if s > 0 else D.H[m] >= lv) else None


@strat("R1-222", "5-minute 9 / 21 EMA cross, strong candle and swing break", "buy", manage=_rest,
       P=dict(maxn=3, t0="09:19", t1="14:45", rr1=1.5, rr2=2.5, buf=5.0),
       notes="5-minute NIFTY. After the 9 EMA has crossed above the 21 EMA today, the first green candle that is an engulfing, a hammer or a big full candle and closes "
             "above the last swing high buys the ATM call, if both averages rise and the market trends up. The mirror (big red candle or shooting star, close under the last swing low) "
             "buys the put. Stop 5 points beyond the candle of the cross. Half leaves at 1.5 times the risk and the stop goes to the entry; the rest leaves at 2.5 times the "
             "risk, when the averages cross back, or when the trailing stop is hit (a call: the low of the candle before; a put: the last swing high).",
       filled="The video names no option: the ATM option of this week is bought. The market's trend was judged by eye: NIFTY against its 15-minute EMA 20 and yesterday's close. "
              "A swing point is a high or low with two smaller candles on each side. The cross must be today's, one entry a cross. The 2% of capital risked a trade is left out: one lot a "
              "half. Ours: signals from 9:20 to 14:45, three trades a day (a scalp), out at 15:15.")
def _(D, Q):
    H = P.hist(D, 5); f, g = H.ind("ema", 9), H.ind("ema", 21); k, x = _crosses(f, g); a = H.off; out = []; done = set()
    ex = {s: sig_from(D, 5, (x[a:] == -s) & (k[a:] == np.arange(a, len(f)))) for s in (1, -1)}
    for i in H.today("09:19", "14:45"):
        c, s = int(k[i]), int(x[i])
        if not s or c < a or c in done or P.color(H, i) != s or not (P.strong(H, i) == s or P.pin(H, i) == s or (s > 0 and P.engulf(H, i) == s)): continue
        L = P.last_swings(H, i - 1, s, 1); m = int(H.m[i])
        if not L or not s * (H.c[i] - L[0][1]) > 0 or not (s * (f[i] - f[i - 1]) > 0 and s * (g[i] - g[i - 1]) > 0) or P.view(D, m) != s: continue
        st = float(H.l[c] - Q["buf"] if s > 0 else H.h[c] + Q["buf"]); r = s * (float(D.Cf[m]) - st)
        if r < 5: continue
        done.add(c); out.append(I(D, s, m, st, rr=Q["rr1"], itgt2=float(D.Cf[m] + s * Q["rr2"] * r), ibe=Q["rr1"], sig=ex[s], tag="9 / 21 EMA cross and swing break"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-223-1
@strat("R1-223-1", "9 and 21 EMA and 100 double EMA in order, break after a pullback, 3-minute", "buy",
       P=dict(maxn=3, t0="09:19", t1="14:45", rr_t=1.5),
       notes="3-minute NIFTY with the 9 EMA, the 21 EMA and a 100-period double EMA. For a put the three lines stand in order (9 under 21 under the double EMA) and all fall. After the "
             "9 / 21 cross the price has made a low and pulled back up; the first candle that closes under that low buys the ATM put. The cross itself, and any break while the three lines "
             "are not in order, is not traded. Stop just above the top of the pullback, target 1.5 times the risk. The mirror in a rising order buys the call.",
       filled="The video names no option: the ATM option of this week is bought. 3 or 5 minutes are allowed; the trader's scalp example is on 3 minutes, so that is used. A pullback was "
              "judged by eye: at least two candles after the low, one of them the other way. Leaving already at the earlier swing point, as some do, is left out. "
              "Ours: signals from 9:20 to 14:45, three trades a day (a scalp), out at 15:15.")
def _(D, Q):
    H = P.hist(D, 3); f, g, d = H.ind("ema", 9), H.ind("ema", 21), H.ind("dema", 100); k, x = _crosses(f, g); out = []
    for i in H.today("09:19", "14:45"):
        c, s = int(k[i]), int(x[i])
        if not s or i - c < 4 or not (s * (f[i] - g[i]) > 0 and s * (g[i] - d[i]) > 0 and all(s * (z[i] - z[i - 1]) > 0 for z in (f, g, d))): continue
        w = s * (H.h[c:i] if s > 0 else H.l[c:i]); q = c + int(np.nanargmax(w)); lv = float(s * w[q - c])
        if i - q < 3 or not s * (H.c[i] - lv) > 0 or not any(P.color(H, j) == -s for j in range(q + 1, i)): continue
        m = int(H.m[i]); far = float(np.nanmin(H.l[q + 1:i + 1]) if s > 0 else np.nanmax(H.h[q + 1:i + 1]))
        out.append(I(D, s, m, P.stop_by(D, s, m, far, most=400), rr=Q["rr_t"], tag="break after the pullback"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-223-2
def _daily(D):
    """daily NIFTY candles of the last 120 sessions with the three lines -> (candles, index of yesterday's, 9 EMA, 21 EMA, 100 double EMA)"""
    H = P.hist(D, 375, 120); return H, H.off - 1, H.ind("ema", 9), H.ind("ema", 21), H.ind("dema", 100)


def _lost(D, Q, pos, m):
    """two daily closes beyond the double EMA against the trade, the second one farther"""
    if pos.m0 >= 0: return None
    H, j, f, g, d = _daily(D); s = pos.s
    return "closed beyond the double EMA" if s * (H.c[j] - d[j]) < 0 and s * (H.c[j - 1] - d[j - 1]) < 0 and s * (H.c[j] - H.c[j - 1]) < 0 else None


@strat("R1-223-2", "Daily 9 and 21 EMA beyond the 100 double EMA, break of the last daily candle", "buy", manage=_lost,
       P=dict(expiry="next", maxn=1, t0="09:19", t1="14:45", gap=.002),
       notes="Daily NIFTY candles up to yesterday. When the 9 EMA stands above the 21 EMA and that above the 100-period double EMA, all three rise and lie clearly apart, the first "
             "5-minute candle that closes above yesterday's high buys next week's ATM call. Stop at yesterday's low (at most 500 points away), target the previous daily high above the price. The trade is held for "
             "days: it ends at the stop, at the target, when two daily candles in a row close under the double EMA and fall, or on the option's expiry day. Lines in falling order: the mirror, "
             "a put under yesterday's low. A cross on the wrong side of the double EMA is never traded; the lines are in order on about half of all days, so it is a trade a week or fewer.",
       filled="Taught mostly on shares, where the first high after the cross and a dip must break; for NIFTY the trader names the break of the last daily candle with the stop at that candle and "
              "the previous high as target, so that is played, at the break itself and not a day later. Only the rising case is shown on daily charts; the falling one, taught on small charts, is mirrored. No option is named: next "
              "week's ATM option, held to its expiry day at most. 'Clearly apart' is 0.2% of the price. The target is the next daily swing point at least as far away as the stop; without one "
              "there is none. The relative strength against NIFTY is for shares only. Ours: signals from 9:20 to 14:45, one trade a day.")
def _(D, Q):
    Y, j, f, g, d = _daily(D); H = P.hist(D, 5); out = []
    for s in (1, -1):
        if not (s * (f[j] - g[j]) > Q["gap"] * Y.c[j] and s * (g[j] - d[j]) > Q["gap"] * Y.c[j] and all(s * (z[j] - z[j - 1]) > 0 for z in (f, g, d))): continue
        lv, st = (D.PH, D.PL) if s > 0 else (D.PL, D.PH); i = P.break_at(H, lv, s, H.today("09:19", "14:45"))
        if i is None or not s * (H.c[i] - d[j]) > 0: continue
        m = int(H.m[i]); c = float(D.Cf[m]); r = min(s * (c - st), 500.0); L = [p for q, p in P.last_swings(Y, j, s, 12) if s * (p - c) >= r]
        out.append(I(D, s, m, c - s * r, tgt=(min(L) if s > 0 else max(L)) if L else None, carry="expiry", x_next="15:15", tag="last daily candle broken"))
    return out


# ------------------------------------------------------------------------------------------------------ R1-235
def _bricks(D, size=15.0, nd=3, n=5):
    """Renko bricks from the 1-minute closes of the last nd sessions and today -> (direction [375], bricks in a row [375], {minute: side} where a run's third brick,
    or the first one after it, closed beyond the average (EMA n) of the bricks' closes)"""
    if "bricks235" not in D._oc:
        H = P.hist(D, 1, nd); d, r, sig = np.zeros(375, int), np.zeros(375, int), {}; z = k = 0; top = av = None; told = False; a = 2 / (n + 1); off = H.off
        for i in np.flatnonzero(np.isfinite(H.c)):
            x = float(H.c[i])
            if top is None: top = bot = math.floor(x / size) * size; av = top
            while True:                                                       # the last brick is bot .. top; the next one needs a full brick beyond it
                if x >= top + size: bot, top, w, c = top, top + size, 1, top + size
                elif x <= bot - size: bot, top, w, c = bot - size, bot, -1, bot - size
                else: break
                if w != z: z, k, told = w, 0, False
                k += 1; av += a * (c - av)
                if k >= 3 and not told and w * (c - av) > 0:
                    told = True
                    if i >= off: sig[int(i - off)] = w
            if i >= off: d[i - off:], r[i - off:] = z, k
        D._oc["bricks235"] = d, r, sig
    return D._oc["bricks235"]


def _turned(D, Q, pos, m):
    d, r, _ = _bricks(D); return "three opposite bricks" if d[m] == -pos.s and r[m] >= 3 else None


@strat("R1-235", "Renko 15-point bricks on NIFTY, three bricks in a row turn the position", "buy", manage=_turned,
       P=dict(expiry="next", maxn=12, t0="09:15", t1="15:10"),
       notes="NIFTY drawn as Renko bricks of 15 points with a 5-brick EMA. After falling bricks, three rising bricks in a row, the third closing above the EMA, buy the ATM call; after "
             "rising bricks, three falling ones, the third closing under the EMA, buy the ATM put. There is no fixed stop and no target: the option is held, also overnight, until "
             "three bricks in a row go the other way; then it is sold and the other side is bought at once.",
       filled="Taught for NIFTY futures; the trader says it does not suit option buyers, because a flat market makes no brick while the premium melts. Here the ATM option of next week stands in for "
              "the future and is held to its expiry day at most. Bricks are built from 1-minute closes of NIFTY itself (the trader's chart: hourly, which they say hardly matters). For the exit three "
              "opposite bricks are enough: the video asks for the EMA side only at an entry and says the third brick is always beyond it. The hedge with a bought ATM option is left out: a "
              "bought option cannot lose more than its price. As the trader says that time does not matter, a turn counts all day (9:16 to 15:10) and every turn is taken.")
def _(D, Q):
    return [I(D, s, m, carry="expiry", x_next="15:15", tag="third brick in a row") for m, s in sorted(_bricks(D)[2].items())]


# ------------------------------------------------------------------------------------------------------ R1-236
def _ride(D, Q, pos, m):
    """once NIFTY has gone as far in favour as the stop is away: out under the last higher low (over the last lower high) or when a 5-minute candle closes across the 20 EMA"""
    if pos.m0 < 0 or m <= pos.m0 + 1: return None
    s, x = pos.s, pos.x; hi = D.H[m - 1] if s > 0 else D.L[m - 1]
    if not x.get("on") and s * (hi - pos.ref) >= abs(pos.ref - P.stop_by(D, s, pos.m0, D.PH if s > 0 else D.PL, most=Q["far"] + 1)): x["on"] = 1
    if not x.get("on"): return None
    H = P.hist(D, 5); L = P.last_swings(H, P.at(H, m - 1), -s, 1); i = P.at(H, m)
    if L and s * (L[0][1] - x.get("lv", pos.ref)) > 0: x["lv"] = L[0][1]
    if "lv" in x and s * ((D.L[m] if s > 0 else D.H[m]) - x["lv"]) <= 0: return "trailing stop"
    return "closed across the 20 EMA" if H.m[i] == m and s * (H.c[i] - H.ind("ema", 20)[i]) < 0 else None


@strat("R1-236", "Yesterday's high or low broken on volume, retest and bounce after 10:00, 1:2", "buy", manage=_ride,
       P=dict(maxn=2, t0="09:59", t1="14:45", rr_t=2.0, gap_pts=100.0, vol=1.5, far=60.0, calm=.6),
       notes="5-minute NIFTY with yesterday's high and low. A strong green candle closes above yesterday's high on 1.5 times the normal volume; then the price stays above, comes back to that "
             "level and within three candles a green candle on rising volume closes above it: buy the ATM call, from 10:00 on, if the 15-minute chart also points up (above its rising 20 EMA). "
             "Stop at yesterday's high, target 1:2. Once the gain equals the risk the stop goes to the entry; then the trade also ends under the last higher low or when a 5-minute candle closes under the "
             "20 EMA. The mirror under yesterday's low buys the put. No trade on days that open 100 points or more away from yesterday's close, when the 15-minute ATR is far below last "
             "week's, when both levels have been broken, or again after a loss. All this comes together on only about one day in eight.",
       filled="The video names no option: the ATM option of this week is bought. NIFTY has no volume: the contracts traded in this week's options near the money stand in, and the normal candle is the "
              "median of the 20 before. No trade in the first hour is played as entries from 10:00, the clock time given; the break itself may come earlier, as in the trader's examples. Of the "
              "two targets, next level or 1:2, 1:2 is used. 'ATR much lower than last week' is under 60% of its average at the same time on the last five days; the look for similar highs and lows "
              "by eye is left out. 'Stop too big' is over 60 points. The first 15-minute range is only marked in the video, no rule uses it. One lot instead of 1% of capital; two trades a day, "
              "last signals 14:45, out at 15:15.")
def _(D, Q):
    if not abs(D.open - D.PC) < Q["gap_pts"]: return []
    H = P.hist(D, 5); a, n = H.off, H.n; y = D.prev(1); v = np.concatenate([P.vol_bars(y, 5) if y is not None else np.full(n, np.nan), P.vol_bars(D, 5)]); lvs = {1: D.PH, -1: D.PL}
    atr = D.ind("atr", 15, 14); old = np.array([D.ind_prev("atr", 15, 14, k=k) for k in range(1, 6)]); br, near, gone, out = {}, {}, set(), []
    for i in H.today("09:15", "14:45"):
        m, j, c = int(H.m[i]), n + i - a, H.c[i]
        for s, lv in lvs.items():
            if s * (c - lv) > 0: gone.add(s)
            if s not in br:                                                   # waiting for a break
                w = v[j - 20:j]; w = w[np.isfinite(w)]
                if s * (c - lv) > 0 and s * (H.c[i - 1] - lv) <= 0 and P.strong(H, i) == s and v[j] >= Q["vol"] * (np.median(w) if len(w) else 0): br[s] = i; near[s] = -9
                continue
            if s * (c - lv) < -.0005 * lv: del br[s]; continue                # closed back through the level: a false break
            if (H.l[i] <= lv * 1.0005 if s > 0 else H.h[i] >= lv * .9995): near[s] = i
            if i - near[s] > 2 or m < T("09:59") or -s in gone or P.color(H, i) != s or not s * (c - lv) > 0 or not v[j] > v[j - 1]: continue
            q = (m + 1) // 15 - 1; o = old[:, q]; o = o[np.isfinite(o)]; far = s * (float(D.Cf[m]) - lv)
            if P.trend(D, m) != s or far > Q["far"] or (len(o) and atr[q] < Q["calm"] * o.mean()): continue
            near[s] = -9; out.append(I(D, s, m, P.stop_by(D, s, m, lv, most=Q["far"] + 1), rr=Q["rr_t"], ibe=1.0, max_losses=1, tag="retest of yesterday's " + ("high" if s > 0 else "low")))
    return out


# ------------------------------------------------------------------------------------------------------ R2-030-1
def _returns(D, q, K, tol, first):
    """the 5-minute chart of option K (q 1 call / -1 put): the minutes from `first` on at which its price is back at its VWAP (within tol of it) from below, after it had been turned away
    there once before; a close above the VWAP is no rejection"""
    O = P.opt_chart(D, q, K, 0, 5, 0); o = D.opt(q, K, 0); vw, p = opt_vwap(o).tolist(), o["cf"].tolist(); C, X = O.c.tolist(), O.h.tolist(); out = []; away = came = turned = trap = False
    for i in range(D.upto // 5 + 1):                                          # the running candle too: a touch counts in its own minute
        e = 5 * i + 4
        if away:
            m = next((m for m in range(5 * i, min(e, D.upto) + 1) if p[m] >= vw[m] * (1 - tol)), None)                 # back at the line
            if m is not None:
                away, came = False, True
                if turned and trap and m >= first and p[m] <= vw[m] * (1 + tol): out.append(m)
        if e > D.upto: break
        if C[i] != C[i]: continue
        trap = trap or P.strong(O, i) < 0 or P.engulf(O, i) < 0
        if C[i] > vw[e]: away = came = False
        elif X[i] < vw[e] * (1 - tol): turned |= came; away, came = True, False
    return out, p, vw, O.c > np.array(vw)[O.m]


@strat("R2-030-1", "Option chart back at its falling VWAP for the second time, buy the other side", "buy",
       P=dict(strike="sig", maxn=2, t0="10:14", t1="14:45", prem=160.0, tol=.035),
       notes="At 10:15 the call and the put that cost about Rs 160 are chosen and their own 5-minute charts watched. On one of them buyers have been trapped (a big red or bearish engulfing candle), the "
             "price has fallen under its VWAP, has come back to it once and was turned away. When it comes back to the VWAP the next time, the opposite option of about the same price is "
             "bought: a put when the call chart shows this, a call when the put chart does. NIFTY must point the same way. Out when a 5-minute candle of the watched option closes above its VWAP. After "
             "such a stop the next return is traded once more; a second one ends the day.",
       filled="The method is shown as an option sale; the trader tells buyers to do the opposite, which is played here on both sides. Taught on Bank Nifty options of 300 to 400 points: divided by 2.2 "
              "that is about Rs 160 on NIFTY, for the watched and the bought option. 'Near the VWAP' (10 to 15 points there) is within 3.5% of it. The confirmation on a bigger chart is NIFTY's side of its "
              "15-minute EMA 20 and yesterday's close. 'Decide after the first hour': from 10:15. No target is stated: twice the risk, the risk being the watched option's way from its price to 3.5% above its "
              "VWAP (at least 3.5%). Ours: this week's expiry, signals to 14:45, out at 15:15.")
def _(D, Q):
    c0 = T("10:15") - 1; W = []
    if D.upto < c0: return []
    for q in (1, -1):
        K = D.by_premium(q, c0, Q["prem"])
        if K is None: continue
        mm, p, vw, over = _returns(D, q, K, Q["tol"], c0); W += [(m, q, K, p[m], vw[m], over) for m in mm if m <= T("14:45")]
    out = []
    for m, q, K, p, vw, over in sorted(W, key=lambda z: z[:2]):
        s = -q; b = D.by_premium(s, m, Q["prem"]) if P.view(D, m) == s else None
        if b is None: continue
        risk = max(vw * (1 + Q["tol"]) - p, vw * Q["tol"]); it = opt_intent(s, m, b, 0, sig=sig_from(D, 5, over), ptgt_pts=2 * risk, tag=f"{'call' if q > 0 else 'put'} {K} back at its VWAP")
        if out: it["after"] = "signal"
        out.append(it)
    return out


# ------------------------------------------------------------------------------------------------------ R2-268
def _far_end(H, i, s):
    """the trader's stop for a strong 15-minute candle: its far end, or its middle when the candle is very large"""
    return float((H.h[i] + H.l[i]) / 2) if P.rng(H, i) > 1.8 * H.atr(i - 1) else float(H.l[i] if s > 0 else H.h[i])


def _trend_day(D):
    """the side of a strong first 15-minute candle: open at one end (15 points allowed), no tail over a quarter of it, not smaller than the average candle; else 0"""
    H = P.hist(D, 15); a = H.off; s = P.color(H, a); r = P.rng(H, a)
    if not s or not np.isfinite(H.c[a]) or r < H.atr(a - 1): return 0
    up, lo = float(H.h[a] - max(H.o[a], H.c[a])), float(min(H.o[a], H.c[a]) - H.l[a]); return s if (lo if s > 0 else up) <= 15 and max(up, lo) < .25 * r else 0


def _behind(D, Q, pos, m):
    """the stop follows behind every new strong 15-minute candle; after the first half is booked the rest is not held below its price"""
    if pos.m0 < 0: return None
    H = P.hist(D, 15); i = P.at(H, m - 1); s, x = pos.s, pos.x
    if i >= H.off and H.m[i] > pos.m0 and P.strong(H, i) == s: lv = _far_end(H, i, s) - s; x["lv"] = lv if "lv" not in x else max(lv, x["lv"]) if s > 0 else min(lv, x["lv"])
    if "lv" in x and s * ((D.L[m] if s > 0 else D.H[m]) - x["lv"]) <= 0: return "trailing stop"
    return "back at cost" if not pos.legs[0]["open"] and pos.price(1, m) <= pos.legs[1]["in"] else None


@strat("R2-268", "Strong first 15-minute candle, its break at 9:35 and after pullbacks", "buy", manage=_behind,
       P=dict(maxn=3, t0="09:34", t1="14:45", book=.5),
       notes="NIFTY's first 15-minute candle must be strong: it opens at one end (15 points allowed), has no long tail and is not smaller than the average candle. Its colour sets the side of the day. "
             "First entry: at 9:35, or by 9:45, when a 5-minute candle of that colour closes beyond it. More entries: after a pullback of weaker 15-minute candles, a strong one in the day's "
             "direction that closes beyond everything since the last strong one. Green buys ATM calls, red ATM puts, if more puts than calls (for a put: more calls than puts) have been "
             "added to the open interest since yesterday. Stop at the far end of the strong candle, or its middle if it is very large, moved behind every new strong 15-minute candle; half is booked at "
             "+50% of the premium and the rest is then not held below its cost. An entry comes on about one day in ten.",
       filled="The captions say 9:25 for a call and 9:35 for a put; the first candle ends at 9:30, so the 5-minute check is the one closing at 9:35 (or the next two). No long tail: under a quarter of the "
              "candle; later strong candles have a body of 60% and at least the average size; very large is over 1.8 times the average. The check asks for open interest falling on the other side, "
              "which hardly happens in the morning: more added on the right side is enough (ATM and three strikes each way). The look at the 1-hour and 4-hour charts has no stated rule: NIFTY's side of its "
              "15-minute EMA 20 (five hours) and yesterday's close stands in. No stop is given for the first entry: that of the later ones. Ours: this week's ATM option, at most three "
              "entries a day, side by side, last ones 14:45, out at 15:15.")
def _(D, Q):
    s = _trend_day(D) if D.upto >= 14 else 0; out = []
    if not s: return []
    H, F = P.hist(D, 15), P.hist(D, 5); a = H.off
    def add(m, i, tag):
        dc, dp = P.oi_since_yesterday(D, m)
        if not np.isfinite(dc + dp): dc, dp = P.oi_flow(D, m)
        if s * (dp - dc) > 0 and P.view(D, m) == s: out.append(I(D, s, m, P.stop_by(D, s, m, _far_end(H, i, s), most=400), ptgt_x=Q["book"], itgt2=None, overlap=True, tag=tag))
    lv = H.h[a] if s > 0 else H.l[a]; f = next((i for i in F.today("09:34", "09:45") if P.color(F, i) == s and s * (F.c[i] - lv) > 0), None)
    if f is not None: add(int(F.m[f]), a, "break of the first candle")
    j = a                                                                     # the last strong candle of the trend; None after a strong one against it
    for i in H.today("09:30", "14:45"):
        k = P.strong(H, i)
        if k == -s: j = None
        elif k == s:
            if j is not None and i - j > 1 and s * (H.c[i] - (np.nanmax(H.h[j:i]) if s > 0 else np.nanmin(H.l[j:i]))) > 0: add(int(H.m[i]), i, "strong candle after a pullback")
            j = i
    return sorted(out, key=lambda z: z["m"])
