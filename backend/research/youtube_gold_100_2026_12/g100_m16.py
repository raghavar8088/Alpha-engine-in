"""YouTube 100 (gold), 6 Dec 2026 - price action, scalping and intraday strategies YP-03, YS-18 and YI-09. Each block codes one
video's rules (read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the
A rules are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import T, XExits, _cached, _pivot_lists, _swings, _tgt, body, green, red, rng, sig
from yt_engine import Limits

RECORDS = []


def _first_true(x):
    i = np.flatnonzero(x)
    return int(i[0]) if len(i) else -1


# === YP-03  Trading With Kumar: True Day Open (open of the 03:30 IST candle), a 15-minute candle of the opposite colour
#     away from the line, break entry, swing stop, nearest swing target of at least 2.5R (video xg4p4xmJe_U, strategy 0) ==

def _nearest_pivot(pts, known_by, ref, side, min_dist):
    """Nearest confirmed pivot value (confirmed by bar known_by) beyond ref in the trade's direction by at least min_dist."""
    ks, vs = pts
    n = int(np.searchsorted(ks, known_by, "right"))
    if n == 0:
        return np.nan
    v = vs[:n]
    if side > 0:
        v = v[v >= ref + min_dist]
        return float(v.min()) if len(v) else np.nan
    v = v[v <= ref - min_dist]
    return float(v.max()) if len(v) else np.nan


def yp03(m, B, p, cache):
    b, b1 = B[15], B[1]
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    hs, ls = _pivot_lists(b, cache, "g100_yp03", 2)
    hp = (np.array([k for k, _ in hs], np.int64), np.array([v for _, v in hs], float))
    lp = (np.array([k for k, _ in ls], np.int64), np.array([v for _, v in ls], float))
    sw = _swings(b, cache, "g100_yp03", 2)
    lo_v, lo_i, hi_v, hi_i = sw[2], sw[3], sw[0], sw[1]
    ist0 = np.asarray(b.ist0, np.int64)
    h1, l1 = np.asarray(b1.h, float), np.asarray(b1.l, float)
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        q = np.flatnonzero(ist0[a:z] == p["open_ist"])
        if len(q) == 0:
            continue
        q = a + int(q[0])
        line = float(o[q])
        a1, z1 = int(b1.b0[d]), int(b1.b1[d])
        for j in range(q + 1, z):
            r = h[j] - l[j]
            if r <= 0 or body(b, j) < p["doji_body"] * r:        # a doji is not the signal candle
                continue
            if l[j] > line and red(b, j):
                side = 1
            elif h[j] < line and green(b, j):
                side = -1
            else:
                continue                                         # touching the line, or the wrong colour
            level = float(h[j] if side > 0 else l[j])            # the break level (the candle's high for a buy)
            if side > 0:
                sv = lo_v[j] if (lo_i[j] >= 0 and b.day[lo_i[j]] == b.day[j]) else np.nan
                stop = float(min(sv, l[j])) if np.isfinite(sv) else float(l[j])
            else:
                sv = hi_v[j] if (hi_i[j] >= 0 and b.day[hi_i[j]] == b.day[j]) else np.nan
                stop = float(max(sv, h[j])) if np.isfinite(sv) else float(h[j])
            risk = (level - stop) * side
            if not risk > 0:
                continue
            nl = _nearest_pivot(hp if side > 0 else lp, j, level, side, p["min_r"] * risk)
            tgt = _tgt(side, level, stop, nl, p["min_r"], p["min_r"])
            if tgt is None:
                continue
            s = max(a1, int(np.searchsorted(b1.i1, b.i1[j], "right")))
            hh, ll = h1[s:z1], l1[s:z1]
            if len(hh) == 0:
                continue
            if side > 0:
                brk = _first_true(hh > level)
                tch = _first_true(ll <= line)
            else:
                brk = _first_true(ll < level)
                tch = _first_true(hh >= line)
            if brk < 0 or (0 <= tch <= brk):                     # never broken, or the line was touched first: candle void
                continue
            out.append(sig(b1, s + brk, side, stop, "YP03_" + ("LONG" if side > 0 else "SHORT"), target_px=float(tgt)))
    return sorted(out, key=lambda s: (s.k, s.side))


def yp03_x(m, B, p, cache):
    return XExits(target_r=None)                                 # the target is a swing price (target_px)


RECORDS.append(dict(
    sid="YP-03", name="Gold 15-minute True Day Open (03:30 IST candle's open): a candle of the opposite colour away "
    "from the line, entry on its break, swing stop, nearest swing target of at least 2.5R",
    fn=yp03, ex=yp03_x, tfs=(1, 15), limits=Limits(2, False, False), chan="TRADING WITH KUMAR", video="xg4p4xmJe_U",
    strategy=0, category="price_action",
    params={"open_ist": T(3, 30), "min_r": 2.5, "doji_body": 0.3},
    assume=[
        "The True Day Open is the open of the 15-minute bar that starts 03:30 IST (the video's clock, no daylight saving); a gold day without that bar is skipped.",
        "'Away from the line' means the whole candle is on one side of it (low above the line for a buy, high below it for a sell); a candle touching the line is not a signal. The buy needs a red candle, the sell a green one.",
        "A doji is a candle whose body is under 30% of its range (the video gives no number; the same convention as the package's other candle-colour modules); the signal candle is any later 15-minute candle of the day.",
        "The stop is the last confirmed 2-bar fractal swing low (high for a sell) of the same gold day or the signal candle's own extreme, whichever lies further, since a swing stop cannot sit inside the entry candle.",
        "The break entry is coded as a market order at the next minute's open after the first 1-minute bar that trades through the signal candle's high (low); this is how the candle's validity can be watched without looking ahead.",
        "A signal candle stays valid until it is broken; if a 1-minute bar touches the True Day Open first (the video's 'market returned to the line'), that candle is void and only a new candle can trade.",
        "The target is the nearest confirmed 2-bar swing high (low) at least 2.5R beyond the signal candle's break level (risk = break level to stop); with no such swing the target is exactly 2.5R.",
        "Break-even or a trail after 1:1.5 / 1:2 is optional in the video with no default, so it is not coded; the very-big-3:30-candle day skip (no size stated) cannot be coded and is left out.",
        "The video says about one trade a day with a second possible after a failed first candle, so at most 2 trades a day, no other cap; the trade ends by the desk's 16:55 New York day end.",
    ]))


# === YS-18  pipwhiz: the previous 1-hour candle sets the bias, a 1-minute trend-failure break is the entry, stop past the
#     failed swing incl. wick (2-10 pips), 1:2, break-even at 1.5R (video R2X7AgWI4QQ, strategy 0) =======================

def _fractal2(b):
    """Vectorised 2-bar fractals (pivot known 2 bars later), never across a gold day."""
    h, l = np.asarray(b.h, float), np.asarray(b.l, float)
    N = len(h)
    ph = np.zeros(N, bool)
    pl = np.zeros(N, bool)
    if N < 5:
        return ph, pl
    i = np.arange(2, N - 2)
    same = np.asarray(b.day)[i - 2] == np.asarray(b.day)[i + 2]
    ph[i] = same & (h[i] > np.maximum(h[i - 1], h[i - 2])) & (h[i] >= np.maximum(h[i + 1], h[i + 2]))
    pl[i] = same & (l[i] < np.minimum(l[i - 1], l[i - 2])) & (l[i] <= np.minimum(l[i + 1], l[i + 2]))
    return ph, pl


def ys18(m, B, p, cache):
    b, bh = B[1], B[60]
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    ph, pl = _cached(cache, ("g100_ys18_fr", 1), lambda: _fractal2(b))
    phi, pli = np.flatnonzero(ph), np.flatnonzero(pl)
    day = np.asarray(b.day)
    utc = (np.asarray(b.t0, np.int64) // 60) % 1440
    oh, ch = np.asarray(bh.o, float), np.asarray(bh.c, float)
    out = []

    def add(side, i2, i1, i0):
        # side -1: pivot highs i0 < i1 > i2 (lower high i2), lows between: L1 (last low before i2, after i1), L0 before i1
        extreme = h if side < 0 else l
        counter = l if side < 0 else h
        cpiv = pli if side < 0 else phi
        t = int(np.searchsorted(cpiv, i2))                     # pivots of the other kind strictly before i2
        if t == 0:
            return
        q1 = int(cpiv[t - 1])
        if q1 <= i1 or t < 2:
            return
        q0 = int(cpiv[t - 2])
        if q0 > i1:                                            # L0 must be the low before the high that failed
            tt = int(np.searchsorted(cpiv, i1))
            if tt == 0:
                return
            q0 = int(cpiv[tt - 1])
        if side < 0:
            if not (h[i1] > h[i0] and l[q1] > l[q0] and h[i2] < h[i1]):
                return
        else:
            if not (l[i1] < l[i0] and h[q1] < h[q0] and l[i2] > l[i1]):
                return
        j = i2 + 2                                             # the bar that confirms the lower high (higher low)
        if j >= len(c) or day[j] != day[i2] or not (p["from_utc"] <= utc[j] < p["to_utc"]):
            return
        lvl = float(counter[q1])                               # the low (high) before the failed swing: the trigger
        if side < 0 and float(l[i2 + 1:j + 1].min()) <= lvl:
            return
        if side > 0 and float(h[i2 + 1:j + 1].max()) >= lvl:
            return
        qh = int(np.searchsorted(bh.i1, b.i1[j], "left"))      # the hourly candle that contains bar j
        if qh < 1 or qh >= len(bh.c) or bh.day[qh - 1] != bh.day[qh]:
            return
        prev_dir = 1 if ch[qh - 1] > oh[qh - 1] else (-1 if ch[qh - 1] < oh[qh - 1] else 0)
        cur_dir = 1 if c[j] > oh[qh] else (-1 if c[j] < oh[qh] else 0)
        if prev_dir != side or cur_dir != side:
            return
        exp = int(bh.i1[qh])
        if exp <= int(b.i1[j]):
            return
        dist = abs(float(extreme[i2]) - lvl)
        if not dist > 0:
            return
        out.append(sig(b, j, side, lvl - side * dist, "YS18_" + ("LONG" if side > 0 else "SHORT"), entry_stop=lvl,
                       expire_k=exp, info={"stop_dist": dist, "group": (side, int(q1))}))

    for pivs, side in ((phi, -1), (pli, 1)):
        for k in range(2, len(pivs)):
            i2, i1, i0 = int(pivs[k]), int(pivs[k - 1]), int(pivs[k - 2])
            if day[i0] != day[i2]:
                continue
            add(side, i2, i1, i0)
    return sorted(out, key=lambda s: (s.k, s.side))


def ys18_x(m, B, p, cache):
    return XExits(target_r=p["rr"], be_at_r=p["be_r"])


RECORDS.append(dict(
    sid="YS-18", name="Gold previous 1-hour candle bias, 1-minute trend-failure break entry, stop past the failed swing "
    "incl. wick, 1:2 with break-even at 1.5R",
    fn=ys18, ex=ys18_x, tfs=(1, 60), limits=Limits(99, False, False), chan="pipwhiz", video="R2X7AgWI4QQ", strategy=0,
    category="scalping",
    params={"rr": 2.0, "be_r": 1.5, "from_utc": T(6, 0), "to_utc": T(16, 0)},
    assume=[
        "'2-10 pips' is the stop size on the video's GBPUSD examples and is not used as a limit on gold: the stop is simply past the failed swing including the wick, with no minimum or maximum.",
        "The 1-minute trend is read from 2-bar fractal swings: for a sell, the last two swing highs rise and the last two swing lows before them rise (higher highs and higher lows), then a lower swing high forms; mirrored for a buy.",
        "The trigger is the swing low before the lower high (swing high before the higher low); it is a sell/buy stop order at that level, placed when the lower high is confirmed (2 bars later) and not yet broken.",
        "The order stays live to the end of the current hourly candle (the bias is only valid within it); one trade per broken swing; no cap on trades a day (none stated), one position at a time.",
        "The stop is the failed swing's high (low) including the wick, its distance from the entry level placed from the actual fill.",
        "'Previous hourly candle' is the last completed 1-hour bar of the same gold day by colour (close vs open); 'current hourly candle in line' is the latest 1-minute close against that hour's open; a doji hour gives no trade.",
        "The video's 06:00-16:00 'chart time' has no stated zone; it is taken as UTC (the creator trades GBPUSD from the UK), applied to the bar that confirms the setup.",
        "The video is on GBPUSD; gold is used here as a generic instrument with no pip conversion.",
    ]))


# === YI-09  TMT: the 05:30 one-hour candle; a close outside it by the next candle; a fib limit at 0.25, stop at 0.75, 1:2
#     (video tXaYYXJoy7U, strategy 0) =====================================================================================

def yi09(m, B, p, cache):
    b = B[60]
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    ist0 = np.asarray(b.ist0, np.int64)
    out = []
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        q = np.flatnonzero(ist0[a:z] == p["candle_ist"])
        if len(q) == 0:
            continue
        q = a + int(q[0])
        hi, lo = float(h[q]), float(l[q])
        R = hi - lo
        if R <= 0:
            continue
        for j in range(q + 1, z - 1):                          # every later hourly close; the next candle is the order's life
            if c[j] < lo:
                side, ent = -1, lo + p["entry_fib"] * R
                stop, tgt = lo + p["stop_fib"] * R, None
            elif c[j] > hi:
                side, ent = 1, hi - p["entry_fib"] * R
                stop, tgt = hi - p["stop_fib"] * R, None
            else:
                continue
            risk = (ent - stop) * side
            tgt = ent + side * p["rr"] * risk
            out.append(sig(b, j, side, stop, "YI09_" + ("LONG" if side > 0 else "SHORT"), entry_limit=ent,
                           expire_k=int(b.i1[j + 1]), target_px=float(tgt)))
    return sorted(out, key=lambda s: (s.k, s.side))


def yi09_x(m, B, p, cache):
    return XExits(target_r=None)                                 # the target is the 1:2 price (target_px)


RECORDS.append(dict(
    sid="YI-09", name="Gold 05:30 IST one-hour candle: a later hourly close beyond its low (high), fib limit at 0.25, "
    "stop at 0.75, 1:2 (breakout method on 1-hour entries)",
    fn=yi09, ex=yi09_x, tfs=(60,), limits=Limits(2, False, True), chan="TMT - Thought's Magic Trading",
    video="tXaYYXJoy7U", strategy=0, category="intraday",
    params={"candle_ist": T(5, 30), "entry_fib": 0.25, "stop_fib": 0.75, "rr": 2.0},
    assume=[
        "The '5:30' clock is IST (a Hindi-language channel on Asian-session gold; the title says morning): the one-hour bar that starts 05:30 IST (00:00 UTC on the hourly grid).",
        "The fibonacci runs from the extreme the close broke (the low for a sell, the high for a buy) with 0 there and 1 at the other end; the video's stop at 0.75 lies above a sell at 0.25, which fixes this (the drawing 'from high to low' puts 0 at the low in TradingView).",
        "The entry is a limit order at the 0.25 level, the stop at 0.75, the target 1:2 of that risk (the one '1:3' remark is ignored); the order lives for the one hourly candle after the signal close.",
        "The 'second candle' is the first hour after 05:30; the video's second try after a stop ('next candle closes outside again') is every later hourly close beyond the range, with at most 2 trades a day and the second only after a stop.",
        "A candle closing inside the range gives no order; there is no time limit on the later candles besides the gold day end (16:55 New York flat), none being stated.",
    ]))
