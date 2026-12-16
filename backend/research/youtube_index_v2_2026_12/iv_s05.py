"""Index option buying, Version 2, set 05 of the 20-set plan (13 Dec 2026): new searched YouTube videos no study had read yet, coded on the recorded NIFTY
option chain exactly as batches 2-3 and the earlier sets: index-chart rules decided minute by minute on the recorder's
own NIFTY prints with the candles known closed at that minute; every order decided at minute t fills at the next recorded
minute, buys at the ask, sales at the bid. Rules are in iv_spec_s05.json (E = stated in the video, I = inferred, A =
our assumption). Each record says where its rules come from: "creator", "completed" (a real method whose missing or
eyeballed piece WE completed with the plan's fixed defaults, the owner's ask) or "moved" (shown on stocks, Bank Nifty or
another market, moved to NIFTY). This file is the code of those rules, version v1.

iv_opt.context_fns imports this file's CTX_FN (iv_opt.set_modules); iv_strategies registers its SET_META. The helpers
below repeat the earlier sets' on purpose, so each set file loads on its own; the by-eye definitions at the end (sets
03 and later) are the plan's, fixed before any result was seen (SETS.md).
"""

from __future__ import annotations

from bisect import bisect_right

import numpy as np

import yc_ind as I
import ze_more9 as X9
import ze_opt as O
from iv_b3 import (_atr_trail, _break_after, _camarilla, _cci, _classic, _cpr, _donchian, _leg_atm, _leg_key, _next_close,
                   _orb, _pivot_levels, _place2, _place3, _prem_exit, _prem_key, _prev_hlc, _willr, _wma)
from iv_opt import (B2_LAST_ENTRY, MIN_RISK_FRAC, OPT_STEP, T, _atm, _atm_leg, _bar_at, _bars, _closed_today, _first,
                    _ibars, _idx, _ist_min, _key, _leg, _legs_of, _mids, _minute_vol, _pick, _row_from, _series,
                    _session_vwap_bars, _spot_exit, _unit, ask, bid, mid)
from yc_common import ctx, sig
from yc_engine import XExits
from ze_common import sorted_out
from ze_more4 import _cached, _fin  # noqa: F401

SET_ID = "S05"


# ── candle patterns: the plan's standard definitions (READ_BRIEF.md DEFAULTS), the same in every set ───────────────────
# All take arrays (o, h, l, c) of CLOSED candles and return a boolean array; candles here are built from one NIFTY print
# a minute, so on 5 minutes and up a candle's high / low are the highest / lowest print, not the exchange's tick extremes.

def _rng(o, h, l, c):
    return np.maximum(np.asarray(h, float) - np.asarray(l, float), 1e-9)


def _body(o, c):
    return np.abs(np.asarray(c, float) - np.asarray(o, float))


def _hammer(o, h, l, c):
    """Lower wick >= 2x the body, upper wick <= 25% of the range (colour free)."""
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    b = _body(o, c)
    lw = np.minimum(o, c) - l
    uw = h - np.maximum(o, c)
    return (lw >= 2 * np.maximum(b, 1e-9)) & (uw <= 0.25 * _rng(o, h, l, c))


def _star(o, h, l, c):
    """Shooting star / inverted hammer shape: upper wick >= 2x the body, lower wick <= 25% of the range."""
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    b = _body(o, c)
    uw = h - np.maximum(o, c)
    lw = np.minimum(o, c) - l
    return (uw >= 2 * np.maximum(b, 1e-9)) & (lw <= 0.25 * _rng(o, h, l, c))


def _doji(o, h, l, c, frac: float = 0.10):
    """Body <= 10% of the range."""
    return _body(o, c) <= frac * _rng(o, h, l, c)


def _marubozu(o, h, l, c, frac: float = 0.10):
    """Both wicks <= 10% of the range."""
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    r = _rng(o, h, l, c)
    return ((h - np.maximum(o, c)) <= frac * r) & ((np.minimum(o, c) - l) <= frac * r)


def _engulf(o, h, l, c, side: int):
    """Bullish (side +1) / bearish (-1) engulfing at bar j: today's body covers the previous candle's body, colours
    opposite. Bar 0 is never one."""
    o, c = np.asarray(o, float), np.asarray(c, float)
    out = np.zeros(len(c), bool)
    if len(c) < 2:
        return out
    po, pc = o[:-1], c[:-1]
    co, cc = o[1:], c[1:]
    if side > 0:
        out[1:] = (pc < po) & (cc > co) & (co <= pc) & (cc >= po)
    else:
        out[1:] = (pc > po) & (cc < co) & (co >= pc) & (cc <= po)
    return out


def _inside(h, l):
    """Inside bar: high <= the previous high and low >= the previous low."""
    h, l = np.asarray(h, float), np.asarray(l, float)
    out = np.zeros(len(h), bool)
    out[1:] = (h[1:] <= h[:-1]) & (l[1:] >= l[:-1])
    return out


def _fractals(h, l, k: int = 2):
    """5-bar fractals (k = 2 each side) known WITHOUT look-ahead: (hi_val, lo_val) arrays where index j holds the most
    recent fractal high / low confirmed by the close of bar j (a fractal at q is known at q + k)."""
    h, l = np.asarray(h, float), np.asarray(l, float)
    n = len(h)
    hv, lv = np.full(n, np.nan), np.full(n, np.nan)
    last_h = last_l = np.nan
    for j in range(n):
        q = j - k
        if q - k >= 0:
            if h[q] > h[q - k:q].max() and h[q] >= h[q + 1:j + 1].max():
                last_h = h[q]
            if l[q] < l[q - k:q].min() and l[q] <= l[q + 1:j + 1].min():
                last_l = l[q]
        hv[j], lv[j] = last_h, last_l
    return hv, lv


def _trend50(c, n: int = 50):
    """+1 above its 50 EMA, -1 below (the plan's default for a 'trend' judged by eye); 0 while the EMA warms up."""
    c = np.asarray(c, float)
    e = I.ema(c, n)
    out = np.where(c > e, 1, np.where(c < e, -1, 0))
    out[:n] = 0
    return out


# ── set 02's added defaults (READ_BRIEF.md "NEW in set 02"), the same in every later set ──────────────────────────────

def _big(o, h, l, c, n: int = 10):
    """A 'big / strong / momentum' candle with no stated measure: body >= 2x the average body of the previous n candles
    and body >= 60% of its own range. The first n candles of the series are never one."""
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    b = _body(o, c)
    out = np.zeros(len(c), bool)
    for j in range(n, len(c)):
        out[j] = b[j] >= 2.0 * float(b[j - n:j].mean()) and b[j] >= 0.6 * float(_rng(o[j], h[j], l[j], c[j]))
    return out


def _small(o, c, n: int = 10):
    """'Small candles' with no stated measure: body under the average body of the previous n candles."""
    b = _body(o, c)
    out = np.zeros(len(b), bool)
    for j in range(n, len(b)):
        out[j] = b[j] < float(b[j - n:j].mean())
    return out


def _sideways(b, n: int = 14):
    """'Avoid a sideways / range-bound market' with no measure: True while ADX (n) on this chart is under 20 (or still
    warming up), i.e. no new trade."""
    adx, _p, _m = I.adx(b, n)
    return ~(np.isfinite(adx) & (adx >= 20))


def _trail1r(day, b, bars, n, side, s_in, stop0, R):
    """The plan's "trail it" (set 01's NJO-17): the first NIFTY print at or through the stop (None: none yet). The first
    stop stays until a close of the chart b reaches 1R beyond the entry; from that close on, after each close the stop is
    the best close since the entry less 1R, never loosened (so at the entry or better). Each print is tested against
    the stop set by the closes before it. bars = _closed_today(b); n = the signal candle's index in bars."""
    stop, best, on = float(stop0), None, False
    i_from = bars[n][1]
    for jj, dd in bars[n + 1:]:
        x = _first(day, i_from, dd, lambda s, st=stop: side * (s - st) <= 0)
        if x is not None:
            return x
        c = float(b.c[jj])
        best = c if best is None else (max(best, c) if side > 0 else min(best, c))
        if side * (best - s_in) >= R:
            on = True
        if on:
            lvl = best - side * R
            stop = max(stop, lvl) if side > 0 else min(stop, lvl)
        i_from = dd
    return _first(day, i_from, len(day.t) - 1, lambda s, st=stop: side * (s - st) <= 0)


# ── the plan's definitions of what creators judge by eye (SETS.md, "Added in sets 03-04"), the same in every later set ──
# j is always a bar index of a closed bar; nothing here reads a bar after j (or a fractal not yet confirmed at j).

TOL = 0.0005                           # "at / near a level": within 0.05% of it (about 12 NIFTY points)


def _atr14(b, n: int = 14):
    """Wilder's ATR (n) of a _series (the gap to the previous bar's close included), NaN while it warms up."""
    return np.asarray(I.rma(I.true_range(b), n), float)


def _frac_all(b, hi: bool, k: int = 2):
    """Every 5-bar fractal high (hi) or low of bars b, oldest first: (positions, [(q, price)]). A fractal at q is fixed by
    the bars q - k..q + k alone, so the list is worked out once per array and kept on b (a _series is read-only); a caller
    takes only those confirmed by its own bar (_frac_list)."""
    arr = b.h if hi else b.l
    memo = b.__dict__.setdefault("_fr", {}) if hasattr(b, "__dict__") else {}
    got = memo.get((hi, k))
    if got is None or got[0] is not arr:
        x = np.asarray(arr, float)
        s, n = (x if hi else -x), len(x)
        ok = np.ones(max(0, n - 2 * k), bool)
        for m in range(1, k + 1):
            if n > 2 * k:
                ok &= (s[k:n - k] > s[k - m:n - k - m]) & (s[k:n - k] >= s[k + m:n - k + m])
        qs = (np.nonzero(ok)[0] + k).tolist()
        got = memo[(hi, k)] = (arr, qs, [(q, float(x[q])) for q in qs])
    return got[1], got[2]


def _frac_list(b, j, hi: bool = True, k: int = 2):
    """The confirmed 5-bar fractal highs (hi) or lows of bars b known at the close of bar j, newest first:
    [(q, price)], q the fractal's bar (known from q + k on)."""
    qs, rows = _frac_all(b, hi, k)
    return rows[:bisect_right(qs, int(j) - k)][::-1]


def _zone_levels(days, di, tf: int, d: int, m: int = 2, n_prev: int = 3):
    """Levels of a level chart he names (15 minutes, 1 hour): its m newest confirmed fractal highs and lows using only
    the tf bars closed by snapshot d of day di: (highs, lows), newest first."""
    b = _series(days, di, tf, n_prev=n_prev)
    j = len(b.c) - 1
    while j >= 0 and not (int(b.off[j]) < 0 or 0 <= int(b.dec[j]) <= d):
        j -= 1
    if j < 0:
        return [], []
    return [x for _q, x in _frac_list(b, j, True)[:m]], [x for _q, x in _frac_list(b, j, False)[:m]]


def _touches(h, l, lvl: float, side: int) -> bool:
    """The candle came back to the level: from above for a long (its low at or under lvl + 0.05%), from below for a
    short (its high at or over lvl - 0.05%)."""
    return bool(l <= lvl * (1 + TOL)) if side > 0 else bool(h >= lvl * (1 - TOL))


def _retest(b, bars, n0: int, lvl: float, side: int):
    """After the breakout close at position n0 of bars (a _closed_today list): the position of the first later candle
    that comes back to the level and closes beyond it again (the retest), or None. A close back through the level
    before that cancels it."""
    for n in range(n0 + 1, len(bars)):
        j = bars[n][0]
        c = float(b.c[j])
        if side * (c - lvl) <= 0:
            return None
        if _touches(float(b.h[j]), float(b.l[j]), lvl, side):
            return n
    return None


def _swept(b, j: int, lvl: float, side: int, back: int = 3) -> bool:
    """A fake-out / stop hunt of lvl ending at bar j, for a trade in direction side (+1: a low taken out and given back):
    bar j trades beyond the level and closes back inside, or closes back inside within `back` candles of a close beyond."""
    c, x = np.asarray(b.c, float), np.asarray(b.l if side > 0 else b.h, float)
    if side * (c[j] - lvl) <= 0:
        return False
    if side * (x[j] - lvl) < 0:
        return True
    for q in range(max(0, j - back), j):
        if side * (c[q] - lvl) < 0:
            return True
    return False


def _trendline(b, j: int, side: int):
    """The trendline whose break at bar j gives a trade in direction side: through the last two fractal highs confirmed
    BEFORE bar j when the newer is lower (side +1, a falling line), through the last two fractal lows when the newer is
    higher (side -1, a rising line), both from today or the previous session. Its value at bar j, or NaN."""
    fr = _frac_list(b, j - 1, side > 0)[:2]
    if len(fr) < 2:
        return float("nan")
    (q2, p2), (q1, p1) = fr
    if int(b.off[q1]) < -1 or side * (p1 - p2) <= 0:
        return float("nan")
    return p2 + (p2 - p1) / (q2 - q1) * (j - q2)


def _tl_break(b, j: int, side: int) -> bool:
    """Bar j closes beyond its trendline (in direction side) and bar j-1 had not closed beyond it."""
    v = _trendline(b, j, side)
    if not np.isfinite(v) or j < 1:
        return False
    fr = _frac_list(b, j - 1, side > 0)[:2]
    (q2, p2), (q1, p1) = fr
    prev = p2 + (p2 - p1) / (q2 - q1) * (j - 1 - q2)
    return side * (float(b.c[j]) - v) > 0 and side * (float(b.c[j - 1]) - prev) <= 0


def _mss(b, j: int, side: int) -> bool:
    """A market-structure shift / break of structure at bar j: its close is beyond the last opposite 5-bar fractal
    confirmed before it (side +1: above the last fractal high), and the close before was not."""
    if j < 1:
        return False
    fr = _frac_list(b, j - 1, side > 0)[:1]
    if not fr:
        return False
    v = fr[0][1]
    return side * (float(b.c[j]) - v) > 0 and side * (float(b.c[j - 1]) - v) <= 0


def _boxes(b, n: int = 6, k: float = 2.0):
    """Consolidation boxes on bars b, today's candles only: a box starts when the last n closed candles of the day span
    at most k x ATR(14), and grows while candles close inside it; the first close beyond it breaks it. Returns
    {j: (side, box high, box low)} for every breaking bar j."""
    atr = _atr14(b)
    h, l, c, off = np.asarray(b.h, float), np.asarray(b.l, float), np.asarray(b.c, float), np.asarray(b.off)
    out, box = {}, None
    day0 = int(np.argmax(off == 0)) if (off == 0).any() else len(c)
    for j in range(day0, len(c)):
        if box is not None:
            hi, lo = box
            if c[j] > hi or c[j] < lo:
                out[j] = (1 if c[j] > hi else -1, hi, lo)
                box = None
            else:
                box = (max(hi, h[j]), min(lo, l[j]))
            continue
        if j - n + 1 >= day0 and np.isfinite(atr[j]):
            hi, lo = float(h[j - n + 1:j + 1].max()), float(l[j - n + 1:j + 1].min())
            if hi - lo <= k * float(atr[j]):
                box = (hi, lo)
    return out


def _fvg(b, j: int, side: int, body: bool = False):
    """A three-candle fair value gap completed by bar j (bullish for side +1: bar j's low above bar j-2's high):
    (gap low, gap high), or None. body=True measures it on candle bodies."""
    if j < 2:
        return None
    if body:
        hi = np.maximum(np.asarray(b.o, float), np.asarray(b.c, float))
        lo = np.minimum(np.asarray(b.o, float), np.asarray(b.c, float))
    else:
        hi, lo = np.asarray(b.h, float), np.asarray(b.l, float)
    if side > 0 and lo[j] > hi[j - 2]:
        return float(hi[j - 2]), float(lo[j])
    if side < 0 and hi[j] < lo[j - 2]:
        return float(hi[j]), float(lo[j - 2])
    return None


def _swing_stop(b, j: int, side: int, entry: float, n: int = 5):
    """A 'swing' stop at bar j: today's newest confirmed fractal low below the entry (high above it for a put); none
    today: the lowest low (highest high) of the last n closed candles of today. NaN if neither is beyond the entry."""
    for q, v in _frac_list(b, j, side < 0):
        if int(b.off[q]) == 0 and side * (entry - v) > 0:
            return float(v)
    x = [float(b.l[q] if side > 0 else b.h[q]) for q in range(max(0, j - n + 1), j + 1) if int(b.off[q]) == 0]
    v = (min(x) if side > 0 else max(x)) if x else float("nan")
    return v if side * (entry - v) > 0 else float("nan")


def _moved(b, atr, j: int, side: int, n: int = 10, k: float = 2.0) -> bool:
    """A 'trend / sharp move before': bar j's close is at least k x ATR beyond the close n candles earlier, in direction
    side."""
    return j >= n and bool(np.isfinite(atr[j])) and side * (float(b.c[j]) - float(b.c[j - n])) >= k * float(atr[j])


def _stop_ok(atr, j: int, risk: float, k: float = 2.0) -> bool:
    """False when 'the stop is too big, skip it' (no size given) applies: the risk is over k x ATR."""
    return not np.isfinite(atr[j]) or float(risk) <= k * float(atr[j])


def _slope(x, atr, j: int, n: int = 5, k: float = 0.25) -> int:
    """+1 / -1 when line x rose / fell at least k x ATR over the last n bars, 0 when it is flat (or still warming up)."""
    x = np.asarray(x, float)
    if j < n or not (np.isfinite(x[j]) and np.isfinite(x[j - n]) and np.isfinite(atr[j])):
        return 0
    d = x[j] - x[j - n]
    return 1 if d >= k * atr[j] else -1 if d <= -k * atr[j] else 0


def _width_vs_past(days, di, what: str = "cpr", n: int = 5, least: int = 3):
    """Today's CPR (or 09:15-09:30 opening range, what="orb") width over the average of the previous n sessions' widths
    (each CPR from the session before it); None when fewer than `least` of them can be computed. Narrow = under 1, wide
    = over 1. Only known values: the CPR before the open, the opening range once 09:30 has passed."""
    def width(i):
        if what == "cpr":
            p = _prev_hlc(days, i)
            if p is None:
                return None
            _p, lo, hi = _cpr(*p)
            return hi - lo
        r = _orb(days[i], 15)
        return None if r is None else r[0] - r[1]
    w0 = width(di)
    past = [x for x in (width(i) for i in range(max(0, di - n), di)) if x is not None]
    if w0 is None or len(past) < least or not np.mean(past) > 0:
        return None
    return float(w0) / float(np.mean(past))


def _pbars(day, key, minutes: int):
    """The option's OWN candles today for index-chart code (premium mids, as iv_opt._bars): (o, h, l, c, dec, start, v),
    v the contract's traded volume inside each candle."""
    o, h, l, c, dec, start = _bars(day.t, _mids(day, key), minutes)
    mv = _minute_vol(day, key)
    slot = (_ist_min(day) - T(9, 15)) // minutes
    v = np.array([float(mv[slot == (int(s) - T(9, 15)) // minutes].sum()) for s in start], float)
    return o, h, l, c, dec, start, v


def _oi(day, key, i: int) -> float:
    """The contract's open interest at snapshot i (NaN when not quoted)."""
    return float(day.q[key][i, 3]) if key in day.q and 0 <= i < len(day.t) else float("nan")


def _oi_change(day, key, i0: int, i1: int) -> float:
    """Open interest at i1 less at i0 (NaN when either is missing)."""
    return _oi(day, key, i1) - _oi(day, key, i0)


# ── ABX-02 AbhishekXTrades: two-hour opening range fake-out on NIFTY 15 minutes, a close beyond then a close back inside buys the opposite option ──
META_ABX02 = dict(sid="ABX-02", name="Two-hour opening range fake-out on NIFTY 15 minutes: a 15-minute close beyond the range then a close back inside "
                  "buys the opposite option; stop the excursion extreme, target 1:2, stop to entry at 1:1",
                  chan="AbhishekXTrades", video="Lrv64wYfCU8", tfs=(1,), limits="L3", origin="moved+completed")


def _abx02_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    n = len(day.t)
    spot = np.asarray(day.spot, float)
    win = (ist >= T(9, 15)) & (ist < T(11, 15)) & np.isfinite(spot)    # the first 2-hour candle, 09:15-11:15 (00:04; A: NIFTY's session start)
    if int(win.sum()) < 100 or int(ist[0]) > T(9, 16):                 # no trade without a proper opening window (A)
        return
    RH, RL = float(spot[win].max()), float(spot[win].min())            # its high and low, marked when it closes (05:37)
    o, h, l, c, dec, start = _ibars(day, 15)                           # entries read on 15 minutes (06:39)
    up = dn = None                                                     # snapshot of the first close beyond RH / RL, while the state stands
    trades, busy, last = 0, -1, None
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:      # candles closing to 15:00, 3 trades a day (A)
            break
        if int(start[j]) < T(11, 15):                                  # nothing before the 11:15 candle (A)
            continue
        cl = float(c[j])
        for side, st in ((-1, up), (1, dn)):                           # a close back inside after a close beyond: the opposite option (08:41, 09:50)
            if st is None:
                continue
            if not (cl <= RH if side < 0 else cl >= RL):
                continue
            if side < 0:
                up = None                                              # a trade (or a candle used up while busy) clears that side's state (A)
            else:
                dn = None
            if d <= busy:                                              # one position at a time (A)
                continue
            s_in = float(day.spot[d])
            ex = float(spot[st:d + 1][np.isfinite(spot[st:d + 1])].max() if side < 0 else spot[st:d + 1][np.isfinite(spot[st:d + 1])].min())
            stop = ex                                                  # the extreme of the move since the first close beyond, no buffer (11:46; A)
            risk = side * (s_in - stop)
            if not risk > 0:
                continue
            cp = "C" if side > 0 else "P"
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), cp) == last:
                continue                                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk, be_at=risk)   # target 1:2 (11:52); at 1:1 the stop to the entry (15:54); else 15:14 (A)
            k = _atm_leg(ctx_, picks, "ABX-02", day, d, side, i_out, risk)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else n), k
            if trades >= 3:
                break
        if cl > RH and up is None:                                     # a candle closing above the range (10:56): sets the state; it cannot also be the entry
            up = d
        if cl < RL and dn is None:
            dn = d


abx02, abx02_x = _place2("ABX-02")


# ── ALA-01 Anant Ladha: RSI (10) back inside 70 / 30, then the break of the swing, on NIFTY 5 minutes, stop the old swing, target 1:2 ──
META_ALA01 = dict(sid="ALA-01", name="RSI (10) 70/30 on NIFTY 5 minutes: after an RSI of 70 or more and its return under 70, a break of the last swing low buys the ATM put "
                  "(mirror at 30: the call); stop the swing high, target 1:2",
                  chan="Anant Ladha", video="iHU6NB1QP-8", tfs=(1,), limits="L3", origin="completed")


def _ala01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (05:41; A); RSI seeded with three earlier sessions
    if int((b.off < 0).sum()) < 30:
        return
    rs = np.asarray(I.rsi(b.c, 10), float)             # RSI of length 10 (02:14)
    atr = _atr14(b)
    ist = _ist_min(day)
    closed = {d: j for j, d in _closed_today(b)}       # minute -> the 5-minute candle that closes at it
    armed = {1: False, -1: False}                      # side: armed by an RSI beyond the zone
    back = {1: False, -1: False}                       # side: RSI has closed back inside since the arming
    lvl = {1: None, -1: None}                          # the swing to break: the last confirmed fractal high (call) / low (put)
    trades, busy, last, prev, jc = 0, -1, None, float("nan"), None
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00; 3 trades a day (06:01; A)
            break
        s = float(day.spot[i])
        if np.isfinite(s):
            for side in (-1, 1) if int(ist[i]) >= T(9, 30) and jc is not None else ():     # entries from 09:30 (A)
                X = lvl[side]
                if not (armed[side] and back[side]) or X is None:
                    continue
                if not (side * (s - X) > 0 and np.isfinite(prev) and side * (prev - X) <= 0):
                    continue                           # the print that breaks the swing low (put) / high (call): he enters as it breaks (09:32, 11:07)
                armed[side], back[side] = False, False     # the setup is used up, even when a position is open (A)
                if i <= busy:                          # one position at a time (A)
                    continue
                stop = _swing_stop(b, jc, side, s)     # the old swing as the stop (11:07; A: last fractal high above / low below the entry, else the last 5 candles)
                if not np.isfinite(stop):              # a stop not beyond the entry: no trade (A)
                    continue
                risk = side * (s - stop)
                if not risk > 0 or not _stop_ok(atr, jc, risk):    # a stop over 2 x ATR away: no trade (A)
                    continue
                if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
                    continue                           # the desk cannot buy back a contract in the minute its sale fills
                i_out = _spot_exit(day, i, side, stop, s + side * 2 * risk)    # target 1:2 (10:37; A); else the desk's 15:14
                k = _atm_leg(ctx_, picks, "ALA-01", day, i, side, i_out, risk)  # the current weekly ATM call / put (A)
                if k is None:
                    continue
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
                break
            prev = s
        if i in closed:                                # a candle closes: its RSI and the swings known by now
            jc = closed[i]
            r = float(rs[jc])
            if np.isfinite(r):
                for side, zone in ((-1, r >= 70), (1, r <= 30)):   # RSI at or over 70 arms the put (06:59, 06:48), at or under 30 the call (11:56)
                    if zone:
                        armed[side], back[side] = True, False
                    elif armed[side]:
                        back[side] = True              # the RSI has come back inside (09:20)
            for side in (-1, 1):
                fr = _frac_list(b, jc, side > 0)[:1]
                lvl[side] = fr[0][1] if fr else None


ala01, ala01_x = _place2("ALA-01")


# ── ALG-04 AlgoTest: EMA 9 / 26 cross on NIFTY 5 minutes buys the ATM call once its premium is 5% over the signal's; 25% stop, 5-by-5 trail ──
META_ALG04 = dict(sid="ALG-04", name="NIFTY 5-minute EMA 9 / 26 cross: EMA 9 crossing above EMA 26 after 9:20 buys the ATM weekly call once its premium has "
                  "risen 5% above the signal premium; 25% premium stop trailed 5 points per 5; out on the cross back or 3:15",
                  chan="AlgoTest", video="mu6ipQUmw9M", tfs=(1,), limits="L3", origin="creator")

ALG04_WARM = 30                          # at least 30 earlier 5-minute candles for the EMA 26 (A)
ALG04_WAIT = 1.05                        # the premium must rise more than 5% over its value at the signal (20:11)
ALG04_STOP = 0.25                        # a stop 25% under the premium paid (16:14)
ALG04_STEP = 5.0                         # each 5 points gained raise the stop 5 points (17:54)


def _alg04_next(day, key, ist, i):
    """The minute an order decided at snapshot i fills: the contract's next quoted ask in a later minute (None: none yet)."""
    return next((y for y in range(i + 1, len(day.t)) if np.isfinite(ask(day, key, y)) and int(ist[y]) > int(ist[i])), None)


def _alg04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY's spot 5-minute chart (12:37, 09:45); two earlier sessions seed the EMAs (A)
    if int((b.off < 0).sum()) < ALG04_WARM:
        return
    e9, e26 = I.ema(b.c, 9), I.ema(b.c, 26)            # EMA 9 and EMA 26 (06:57)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, quiet, free = 0, -1, -1                    # quiet: the minute the last position was sold; free: the row its sale fills
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # signals to 15:00 (A: his 3:15 PM cut to the desk's window), 3 trades a day (A)
            break
        if int(b.start[j]) < T(9, 20) or d <= quiet or j < 1:   # a candle after 9:20 (07:48); none while a trade is open (A)
            continue
        if not (e9[j] > e26[j] and not e9[j - 1] > e26[j - 1]):  # EMA 9 crosses above EMA 26 (07:55)
            continue
        key = _key(day, _atm(day, d), "C")             # the ATM weekly call at the signal; its premium noted (20:11; A)
        if key is None or not np.isfinite(ask(day, key, d)) or ask(day, key, d) <= 0:
            continue
        p0 = float(ask(day, key, d))
        d_end = next((d2 for j2, d2 in bars[n + 1:] if not e9[j2] > e26[j2]), len(day.t))   # the cross reverses first: cancelled (A)
        i_in = None
        for i in range(d + 1, min(d_end, len(day.t))):  # the wait for the premium to rise (20:11): the first minute with an ask over 1.05 x P0
            if int(ist[i]) >= B2_LAST_ENTRY:
                break
            a = ask(day, key, i)
            if i > free and np.isfinite(a) and a > ALG04_WAIT * p0:   # never in the minute its own sale fills (A)
                i_in = i
                break
        if i_in is None:
            continue
        x = _alg04_next(day, key, ist, i_in)           # the fill: the next recorded ask
        if x is None:
            continue
        e = float(ask(day, key, x))
        best, out = e, None
        closes = {dd for jj, dd in bars if dd > i_in and not e9[jj] > e26[jj]}   # candle closes where EMA 9 is no longer above EMA 26
        for k in range(x, len(day.t)):
            bd = float(bid(day, key, k))
            if np.isfinite(bd):
                stop = (1 - ALG04_STOP) * e + ALG04_STEP * np.floor((best - e) / ALG04_STEP + 1e-9)   # 75 -> 80 at 105 -> 100 at 125 (17:54)
                if bd <= stop:                         # tested against the stop set by the bids before (A)
                    out = k
                    break
                best = max(best, bd)
            if k in closes:                            # EMA 9 crosses back below EMA 26 (11:48)
                out = k
                break
        trades += 1
        _leg(ctx_, picks, "ALG-04", day, key, day.t[i_in], None if out is None else day.t[out], frac=0.95, risk_frac=ALG04_STOP)
        if out is None:                                # else the desk's 15:14 close (10:00; A)
            break
        quiet, free = out, _alg04_next(day, key, ist, out) or len(day.t)   # a new cross is needed after an exit (A)


alg04, alg04_x = _place2("ALG-04")


# ── AOF-01 Angel One for Traders: expiry-day gamma blast, the far-OTM call and put (about Rs 10) after 14:00 on their own 5-minute charts ──
META_AOF01 = dict(sid="AOF-01", name="Expiry-day gamma blast on NIFTY: after 14:00 the far-OTM call (and put) at about Rs 10 on its own 5-minute chart; a change of "
                  "character (previous high broken) then a buy 1 point above the next swing high; option swing-low stop, 1:2",
                  chan="Angel One for Traders", video="RMcfCNnZtpo", tfs=(1,), limits="L3", origin="completed")

AOF01_PRICE = 10.0                       # the option at about Rs 10 (05:40; A: the first value)
AOF01_MIN = 0.5                          # a strike quoted under 0.5 is not used (A)
AOF01_ABOVE = 1.0                        # the order a point above the swing high (09:08)


class _aof01_N:                          # the option's candles as the head's _frac_list wants them (.h, .l)
    pass


def _aof01_next(day, key, ist, i, f):
    """The row an order decided at snapshot i fills: the contract's next quote (f = ask or bid) in a later minute, else the end."""
    return next((y for y in range(i + 1, len(day.t)) if np.isfinite(f(day, key, y)) and int(ist[y]) > int(ist[i])), len(day.t))


def _aof01_pick(day, i14, cp):
    """The out-of-the-money call (put) of the current weekly expiry whose recorded ask at 14:00 is closest to Rs 10 (A)."""
    atm, best = _atm(day, i14), None
    for (ex, strike, c_), _q in day.q.items():
        if ex != day.exp[0] or c_ != cp or (strike - atm) * (1 if cp == "C" else -1) <= 0:
            continue
        a = ask(day, (ex, strike, c_), i14)
        if np.isfinite(a) and a > AOF01_MIN and (best is None or abs(a - AOF01_PRICE) < best[0]):
            best = (abs(a - AOF01_PRICE), (ex, strike, c_))
    return None if best is None else best[1]


def _aof01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] != day.date:          # only on the expiry day (00:05:28)
        return
    ist = _ist_min(day)
    i14 = _idx(day, T(14, 0))                          # the two options are fixed at 14:00 (A)
    if i14 < 0:
        return
    opts = []
    for cp in "CP":
        key = _aof01_pick(day, i14, cp)
        if key is None:
            continue
        o, h, l, c, dec, start, _v = _pbars(day, key, 5)   # its own 5-minute candles from 09:15 (A: the plan's timeframe)
        ns = _aof01_N()
        ns.h, ns.l = h, l
        closed = {}
        for j in range(len(c)):
            if int(dec[j]) >= 0:
                closed.setdefault(int(dec[j]), []).append(j)
        opts.append(dict(key=key, h=h, l=l, c=c, ns=ns, closed=closed, last=-1, arm=None))
    trades, busy, free = 0, -1, -1
    for i in range(i14, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # 14:00 to 15:00, 3 trades a day over both options (A)
            break
        for O_ in opts:
            for j in O_["closed"].get(i, []):          # the candles known closed at this minute
                O_["last"] = max(O_["last"], j)
                arm = O_["arm"]
                if arm is not None:
                    if float(O_["c"][j]) < arm["L1"]:  # a close under that low before the entry: cancelled (A)
                        O_["arm"] = None
                    elif arm["H2"] is None:            # the first confirmed fractal high formed after the closing: the next swing high (09:00)
                        later = [p for q, p in _frac_list(O_["ns"], j, True) if q > arm["j0"]]
                        if later:
                            arm["H2"] = later[-1]
                    continue
                if int(ist[i]) < T(14, 0):
                    continue
                fh, fl = _frac_list(O_["ns"], j, True), _frac_list(O_["ns"], j, False)
                if not fh:
                    continue
                qh, H1 = fh[0]                         # H1: the latest confirmed fractal high
                after = [p for q, p in fl if q > qh]   # L1: the first confirmed fractal low after H1; L0: the confirmed low before H1
                before = [p for q, p in fl if q < qh]
                if after and before and after[-1] < before[0] and float(O_["c"][j]) > H1:   # lower low, then the high broken (06:06, 06:53)
                    O_["arm"] = dict(j0=j, L1=after[-1], H2=None)
        for O_ in opts:
            arm = O_["arm"]
            if arm is None or arm["H2"] is None:
                continue
            a = ask(day, O_["key"], i)
            if not (np.isfinite(a) and a >= arm["H2"] + AOF01_ABOVE):   # a point over the next swing high (09:08)
                continue
            O_["arm"] = None                           # the set-up is used, also when another trade is open or its sale fills (A)
            if i <= busy or i <= free:
                continue
            j = O_["last"]
            E = float(a)
            lows = [p for q, p in _frac_list(O_["ns"], j, False) if p < E]
            stop = lows[0] if lows else float(O_["l"][max(0, j - 4):j + 1].min())   # the latest swing low under the entry, else the last 5 candles' low (A)
            if not (stop < E):
                continue
            tgt = E + 2 * (E - stop)                   # twice the stop distance (A: the plan's 1:2)
            out = next((k for k in range(i + 1, len(day.t)) if np.isfinite(ask(day, O_["key"], k))
                        and (ask(day, O_["key"], k) <= stop or ask(day, O_["key"], k) >= tgt)), None)
            _leg(ctx_, picks, "AOF-01", day, O_["key"], day.t[i], None if out is None else day.t[out], frac=0.95,
                 risk_frac=min(max((E - stop) / E, MIN_RISK_FRAC), 1.0))
            trades += 1
            busy = out if out is not None else len(day.t)
            free = _aof01_next(day, O_["key"], ist, out, bid) if out is not None else len(day.t)
            break


aof01, aof01_x = _place2("AOF-01")


# ── BJJ-02 Bharat Jhunjhunwala: RSI(50) side filter, RSI(10) crossing 60 up (40 down) on NIFTY 5 minutes, stop the last 5 candles, target 1:2 ──
META_BJJ02 = dict(sid="BJJ-02", name="Dual RSI on NIFTY 5 minutes: RSI(50) over 50 = calls only, RSI(10) crossing up through 60 buys the ATM call "
                  "(RSI50 under 50 and RSI(10) crossing down through 40: the put); stop last 5 candles' low (high), 1:2",
                  chan="Bharat Jhunjhunwala", video="EaAgHNcurAM", tfs=(1,), limits="L3", origin="completed")

BJJ02_WARM = 150                         # earlier candles so that RSI(50) has settled (A)


def _bjj02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=4)                 # NIFTY 5 minutes (A: the plan's default)
    if int((b.off < 0).sum()) < BJJ02_WARM:
        return
    r50 = np.asarray(I.rsi(b.c, 50), float)            # the trend RSI of 50 periods (12:48)
    r10 = np.asarray(I.rsi(b.c, 10), float)            # the second RSI of 10 periods (23:22)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # closes from the first candle to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < 1 or not np.all(np.isfinite([r50[j], r10[j], r10[j - 1]])):   # one position at a time (A)
            continue
        if r50[j] > 50 and r10[j] > 60 and r10[j - 1] <= 60:      # uptrend (22:15) and RSI(10) crosses up through 60 (29:07): the call
            side = 1
        elif r50[j] < 50 and r10[j] < 40 and r10[j - 1] >= 40:    # downtrend (30:52) and RSI(10) crosses down through 40 (31:37; I): the put
            side = -1
        else:
            continue
        c = float(b.c[j])
        x = [float(b.l[q] if side > 0 else b.h[q]) for q in range(max(0, j - 4), j + 1) if int(b.off[q]) == 0]   # the last 5 closed candles of today, signal included (A)
        stop = min(x) if side > 0 else max(x)
        risk = side * (c - stop)
        if not risk > 0:                               # a stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + side * 2 * risk)    # target 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "BJJ-02", day, d, side, i_out, risk)  # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


bjj02, bjj02_x = _place2("BJJ-02")


# ── BUL-01 Bullish Bull Master: post-breakout retest of a level on NIFTY 5 minutes, swing stop, target 1:2 ──────────────────────
META_BUL01 = dict(sid="BUL-01", name="Post-breakout retest on 5 minutes: a close beyond a level (previous day high/low, opening range), a return to the level, "
                  "then a candle closing beyond it again buys the ATM call (put); stop the swing, target 1:2",
                  chan="Bullish Bull Master", video="3I3cOPrUaNk", tfs=(1,), limits="L3", origin="moved+completed")


def _bul01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # the 5-minute chart (A); two earlier sessions for the fractals
    ph = _prev_hlc(days, di)
    r = _orb(day, 15)                                  # today's 09:15-09:30 range, known at 09:30 (A)
    if ph is None or r is None:
        return
    lv = [ph[0], ph[1], r[0], r[1]]                    # previous day's high / low, opening high / low (A: the plan's default levels)
    d0 = r[2]
    ist = _ist_min(day)
    bars = _closed_today(b)
    ev = []                                            # (position of the retest candle, side, level)
    for X in lv:
        for side in (1, -1):
            n0 = next((n for n, (j, d) in enumerate(bars) if d >= d0 and side * (float(b.c[j]) - X) > 0), None)   # a close beyond the level (05:36; A)
            if n0 is None:
                continue
            n = _retest(b, bars, n0, X, side)          # back to the level, then a candle closing beyond it again (04:55, 05:36; A)
            if n is not None:
                ev.append((n, side, X))                # each level and side can set up once a day (A)
    ev.sort(key=lambda e: e[0])
    trades, busy, last = 0, -1, None
    for n, side, X in ev:
        j, d = bars[n]
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # from 09:30 to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time; a setup completing meanwhile is dropped (A)
            continue
        c = float(b.c[j])
        stop = _swing_stop(b, j, side, c)              # the swing (05:38; A: last 5-bar fractal, else the last 5 candles)
        if not np.isfinite(stop):                      # a stop not beyond the entry: no trade (A)
            continue
        risk = abs(c - stop)
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + side * 2 * risk)    # target 1:2 (05:38); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "BUL-01", day, d, side, i_out, risk)  # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


bul01, bul01_x = _place2("BUL-01")


# ── BUL-02 Bullish Bull Master: reversal retest after a fake breakout on NIFTY 5 minutes, target the next level ────────────────
META_BUL02 = dict(sid="BUL-02", name="Reversal retest on 5 minutes: a fake breakout beyond a level that closes back, then a candle of the reversal colour "
                  "closing back beyond it after touching it buys the ATM call (put); target the next level",
                  chan="Bullish Bull Master", video="3I3cOPrUaNk", tfs=(1,), limits="L3", origin="moved+completed")


def _bul02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=0)                 # the 5-minute chart (A), today's candles
    ph = _prev_hlc(days, di)
    r = _orb(day, 15)                                  # today's 09:15-09:30 range, known at 09:30 (A)
    if ph is None or r is None:
        return
    lv = sorted({ph[0], ph[1], r[0], r[1]})            # previous day's high / low, opening high / low (A: the plan's default levels)
    d0 = r[2]
    ist = _ist_min(day)
    bars = [(j, d) for j, d in _closed_today(b) if d >= d0]    # from 09:30 (A)
    ev = []                                            # (position of the entry candle, side, level)
    for X in lv:
        for side in (1, -1):
            armed = False
            for n, (j, d) in enumerate(bars):
                o, h, l, c = (float(x[j]) for x in (b.o, b.h, b.l, b.c))
                if armed:
                    if side * (c - X) <= 0:            # a close back beyond the trap side cancels it (A)
                        armed = False
                    elif side * (c - o) > 0 and _touches(h, l, X, side):   # the retest, a candle of the reversal colour closing back beyond (06:14, 06:20)
                        ev.append((n, side, X))
                        armed = False
                        continue
                if (l < X < c) if side > 0 else (h > X > c):   # a fake breakout: trades beyond the level, closes back (03:11; A)
                    armed = True
    ev.sort(key=lambda e: e[0])
    trades, busy, last = 0, -1, None
    for n, side, X in ev:
        j, d = bars[n]
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time; a setup completing meanwhile is dropped (A)
            continue
        c = float(b.c[j])
        stop = float(b.l[j]) if side > 0 else float(b.h[j])    # stop missing: the entry candle's other end (A)
        risk = side * (c - stop)
        if not risk > 0:                               # a stop not beyond the entry: no trade (A)
            continue
        ahead = [L for L in lv if side * (L - c) > 0]  # the next level beyond the entry (06:11; A), none: 1:2
        tgt = (min(ahead) if side > 0 else max(ahead)) if ahead else c + side * 2 * risk
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, tgt)    # else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "BUL-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


bul02, bul02_x = _place2("BUL-02")


# ── DDN-04 Dhan: RSI (14) divergence in the 70 / 30 zone, then a close beyond the last swing buys the ATM option, stop the divergence extreme, 1:1 ──
META_DDN04 = dict(sid="DDN-04", name="RSI (14) divergence at 70/30 then market structure shift on NIFTY 5 minutes: higher highs with lower RSI highs (one above 70), "
                  "a close under the last swing low buys the ATM put (mirror: call); stop the divergence extreme, target 1:1",
                  chan="Dhan ⚡", video="avF_dFZzkwk", tfs=(1,), limits="L3", origin="completed")

DDN04_RSI = 14                           # RSI length 14 (07:05)
DDN04_HI, DDN04_LO = 70.0, 30.0          # overbought / oversold zone (17:22)


def _ddn04_swings(b):
    """3-candle swing highs / lows (27:09): bar q's high above the highs of the bars before and after it (low mirror).
    A swing at q is known only when bar q + 1 has closed (callers use q <= j - 1 at bar j)."""
    h, l = np.asarray(b.h, float), np.asarray(b.l, float)
    sh = [q for q in range(1, len(h) - 1) if h[q] > h[q - 1] and h[q] > h[q + 1]]
    sl = [q for q in range(1, len(l) - 1) if l[q] < l[q - 1] and l[q] < l[q + 1]]
    return sh, sl


def _ddn04_signal(b, rsi, sh, sl, j, side, used):
    """(stop, start of the move) of a divergence signal that closes at bar j, else None. side -1: put (bearish divergence on
    swing highs); +1: call (mirror on swing lows)."""
    xs, ys = (sh, sl) if side < 0 else (sl, sh)         # the diverging swings, and the opposite swings
    hi_, lo_ = np.asarray(b.h, float), np.asarray(b.l, float)
    px = hi_ if side < 0 else lo_                       # the diverging prices
    k = [q for q in xs if q <= j - 2]                   # confirmed before bar j (a swing at q is known at bar q + 1; A: strictly before j)
    if len(k) < 2:
        return None
    q1, q2 = k[-2], k[-1]
    if q2 in used or not (np.isfinite(rsi[q1]) and np.isfinite(rsi[q2])):
        return None
    if not (-side * (px[q2] - px[q1]) > 0):             # a higher high (lower low) in price (18:25)
        return None
    if not (-side * (rsi[q2] - rsi[q1]) < 0):           # with a lower RSI high (higher RSI low) (18:25)
        return None
    if not (max(rsi[q1], rsi[q2]) > DDN04_HI if side < 0 else min(rsi[q1], rsi[q2]) < DDN04_LO):   # one of them in the zone (17:22, 18:25)
        return None
    mid = [q for q in ys if q1 < q < q2]                # the lowest swing low between the two highs (20:04; A: the highest swing high for a call)
    if mid:
        L = min(float(lo_[q]) for q in mid) if side < 0 else max(float(hi_[q]) for q in mid)
    else:
        pre = [q for q in ys if q < q2]                 # none between: the last one before the second (A)
        if not pre:
            return None
        L = float(lo_[pre[-1]]) if side < 0 else float(hi_[pre[-1]])
    c = np.asarray(b.c, float)
    if not (c[j] < L if side < 0 else c[j] > L):        # a close beyond the last opposite swing: the structure shift (20:04)
        return None
    if np.any(c[q2 + 1:j] < L) if side < 0 else np.any(c[q2 + 1:j] > L):    # the first close beyond it since the second extreme (20:04; A)
        return None
    stop = max(float(hi_[q1]), float(hi_[q2])) if side < 0 else min(float(lo_[q1]), float(lo_[q2]))   # the divergence's highest high / lowest low (20:46)
    pre1 = [q for q in ys if q < q1]                    # where the move began (21:27; A): the swing before the first extreme ...
    if not pre1:
        return None
    start = float(lo_[pre1[-1]:j + 1].min()) if side < 0 else float(hi_[pre1[-1]:j + 1].max())   # ... its lowest low (highest high) up to now
    return stop, start, q2


def _ddn04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # his 5 minutes (38:21; A); earlier sessions warm the RSI and give swings
    if int((b.off < 0).sum()) < DDN04_RSI:
        return
    rsi = np.asarray(I.rsi(b.c, DDN04_RSI), float)     # RSI 14 (07:05)
    sh, sl = _ddn04_swings(b)
    ist = _ist_min(day)
    used = set()
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        c = float(b.c[j])
        for side in (-1, 1):                           # a put after a bearish divergence, a call after a bullish one
            got = _ddn04_signal(b, rsi, sh, sl, j, side, used)
            if got is None:
                continue
            stop, start, q2 = got
            used.add(q2)                               # one signal per second extreme (A)
            risk = side * (c - stop)                   # the stop distance on NIFTY
            if not risk > 0:                           # the entry already at or beyond the stop: no trade (A)
                break
            if side * (start - c) < risk:              # the move's start less than 1:1 away: skip it (21:27; A)
                break
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                break                                  # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop, c + side * risk)    # target 1:1 (34:51); else the desk's 15:14 (A)
            k = _atm_leg(ctx_, picks, "DDN-04", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k is None:
                break
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            break


ddn04, ddn04_x = _place2("DDN-04")


# ── DDN-05 Dhan: triple screen - 30m EMA 9/21 trend, 5m Stochastic (5,3,3) %D under 20, then a 1-minute range break, stop the range low, 1:2 ──
META_DDN05 = dict(sid="DDN-05", name="Triple screen on NIFTY: 30m EMA 9 over 21 (up-trend), 5m Stochastic (5,3,3) %D under 20 (oversold), then a 1-minute range "
                  "break buys the ATM call; stop the range low, target 1:2 (mirror puts)",
                  chan="Dhan ⚡", video="G1XD2fAkE7Q", tfs=(1,), limits="L3", origin="completed")

DDN05_RANGE = 6                          # the range = the last 6 closed 1-minute prints (A: the plan's consolidation default)
DDN05_K = 2.0                            # at most 2 x ATR(14) wide, and the stop no further than that (A)


def _ddn05_ctx(ctx_, picks, days, di):
    day = days[di]
    b30 = _series(days, di, 30, n_prev=3)              # the trend chart, 30 minutes (22:11); earlier sessions warm the EMA 21 (A)
    b5 = _series(days, di, 5, n_prev=1)                # the oscillator chart, 5 minutes (22:17)
    if int((b30.off < 0).sum()) < 21:
        return
    e9, e21 = I.ema(b30.c, 9), I.ema(b30.c, 21)        # moving-average phasing, platform defaults 9 / 21 (A)
    _k, dline = I.stochastic(b5, 5, 3, 3)              # Stochastic 5, 3, 3: %D is the line read (12:02, 13:45; A)
    s = np.asarray(day.spot, float).copy()
    ok = np.isfinite(s)
    if not ok.any():
        return
    for i in range(1, len(s)):                         # a missing print repeats the one before (A)
        if not np.isfinite(s[i]):
            s[i] = s[i - 1]
    tr = np.abs(np.diff(s, prepend=s[0]))              # 1-minute prints: the true range is the change between prints (A)
    atr = np.asarray(I.rma(tr, 14), float)
    ist = _ist_min(day)
    c30, c5 = _closed_today(b30), _closed_today(b5)
    n30 = n5 = 0
    used = {1: False, -1: False}                       # one entry per oversold spell (A)
    trades, busy, last = 0, -1, None
    for i in range(len(day.t)):
        while n30 < len(c30) and c30[n30][1] <= i:     # only candles closed by this minute
            n30 += 1
        while n5 < len(c5) and c5[n5][1] <= i:
            n5 += 1
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # to 15:00, 3 trades a day (A)
            break
        if n30 == 0 or n5 == 0:                        # from 09:45: the first 30-minute candle closed (A)
            continue
        j30, j5 = c30[n30 - 1][0], c5[n5 - 1][0]
        D = float(dline[j5])
        if not np.isfinite(D):
            continue
        if D >= 20:                                    # the oversold spell has ended: a new one may trade (A)
            used[1] = False
        if D <= 80:
            used[-1] = False
        if not ok[i] or i <= busy or i < DDN05_RANGE + 1 or not np.isfinite(atr[i - 1]):
            continue
        if e9[j30] > e21[j30] and D < 20:              # an up-trend on 30 minutes, oversold on 5 (13:45, 22:11)
            side = 1
        elif e9[j30] < e21[j30] and D > 80:            # the mirror (A)
            side = -1
        else:
            continue
        if used[side]:
            continue
        rg = s[i - DDN05_RANGE:i]                      # the last 6 closed prints, before the break print (A)
        hi, lo = float(rg.max()), float(rg.min())
        if hi - lo > DDN05_K * float(atr[i - 1]):      # no range, no trade (A)
            continue
        if not (s[i] > hi if side > 0 else s[i] < lo): # the print that breaks the range (22:47)
            continue
        stop = lo if side > 0 else hi                  # the range's low (high for a put) (17:36)
        risk = side * (s[i] - stop)
        if not risk > 0 or risk > DDN05_K * float(atr[i - 1]):   # a stop over 2 x ATR away: no trade (A)
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i, side, stop, s[i] + side * 2 * risk)    # target 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "DDN-05", day, i, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        used[side] = True
        busy, last = (i_out if i_out is not None else len(day.t)), k


ddn05, ddn05_x = _place2("DDN-05")


# ── DDN-06 Upsurge Club: the 9:15-9:45 candle's 50% level sets the side, a 5-minute close across EMA 10 with the 30 average agreeing, stop the previous candle ──
META_DDN06 = dict(sid="DDN-06", name="9:45 side rule: after 9:45 NIFTY above (below) the 50% level of the 9:15-9:45 30-minute candle allows only calls (puts); "
                  "a 5-minute close crossing above (below) EMA 10 with EMA 10 over (under) the 30 average buys; stop the previous candle's low (high)",
                  chan="Upsurge Club", video="5o7V6fi7mV4", tfs=(1,), limits="L3", origin="completed")


def _ddn06_ctx(ctx_, picks, days, di):
    day = days[di]
    o3, h3, l3, c3, dec3, st3 = _ibars(day, 30)        # the 30-minute chart: the 9:15-9:45 candle (01:37, 01:42)
    if not len(c3) or int(dec3[0]) < 0 or int(st3[0]) != T(9, 15):
        return
    mid = (float(h3[0]) + float(l3[0])) / 2            # its 0.5 level (02:49; A: (high + low) / 2)
    d30 = int(dec3[0])                                 # known from its close at 9:45
    b = _series(days, di, 5, n_prev=3)                 # the 5-minute chart (04:07); earlier sessions warm the averages (A)
    if int((b.off < 0).sum()) < 30:
        return
    e10, s30 = I.ema(b.c, 10), I.sma(b.c, 30)          # EMA 10 (04:45) and a 30 average (05:05; A: simple, of closes)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # to 15:00, 3 trades a day (A)
            break
        if d < d30 or int(ist[d]) < T(9, 50) or d <= busy or j < 1:   # nothing before 9:45 (04:36), first 5-minute close after it 9:50; one position (A)
            continue
        s = float(day.spot[d])
        if not (np.isfinite(s) and np.isfinite(e10[j]) and np.isfinite(e10[j - 1]) and np.isfinite(s30[j])):
            continue
        c, cp = float(b.c[j]), float(b.c[j - 1])
        if s > mid and c > e10[j] and cp <= e10[j - 1] and e10[j] > s30[j]:     # above the 50%: calls only (02:49); price above EMA 10 (04:45), the cloud green (05:17; A)
            side = 1
        elif s < mid and c < e10[j] and cp >= e10[j - 1] and e10[j] < s30[j]:   # below it: puts only (02:53); the mirror
            side = -1
        else:
            continue
        stop = float(b.l[j - 1] if side > 0 else b.h[j - 1])    # the previous candle's low (high) (07:10)
        risk = side * (c - stop)
        if not risk > 0:                               # a stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + side * 2 * risk)    # target 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "DDN-06", day, d, side, i_out, risk)  # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


ddn06, ddn06_x = _place2("DDN-06")


# ── DDN-07 Upsurge Club: Bow and Arrow on NIFTY 5 minutes: mother, inside bar, third candle pokes beyond it and closes inside, entry on a break of its other end, target 1:3 ──
META_DDN07 = dict(sid="DDN-07", name="Bow and Arrow on NIFTY 5 minutes: mother candle, inside bar, third candle wicks beyond the inside bar but closes inside it; "
                  "enter on a break of the third candle's other end, stop its far end, target 1:3",
                  chan="Upsurge Club", video="UdBnFZy8i_Y", tfs=(1,), limits="L3", origin="creator")


def _ddn07_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 5)            # NIFTY 5 minutes (00:..1:24); today's candles only, any of them can be the mother (A)
    ist = _ist_min(day)
    cand = []                                          # (entry snapshot, side, stop, entry print)
    for j in range(2, len(c)):
        d = int(dec[j])
        if d < 0:
            break
        h1, l1, h2, l2 = float(h[j - 2]), float(l[j - 2]), float(h[j - 1]), float(l[j - 1])
        if not (h2 <= h1 and l2 >= l1):                # candle 2 lies inside the mother (01:51, 05:14)
            continue
        h3, l3, c3 = float(h[j]), float(l[j]), float(c[j])
        if not (l2 <= c3 <= h2):                       # candle 3 closes back inside candle 2 (03:22)
            continue
        if not (h3 <= h1 and l3 >= l1):                # candle 3 stays inside the mother's range (05:34, 07:38; A: both ends)
            continue
        up, dn = h3 > h2, l3 < l2                      # its wick breaks candle 2's high / low (03:22)
        if up == dn:                                   # both or neither: no setup (A)
            continue
        side = -1 if up else 1                         # a poke above is sold (06:26), a poke below bought (02:27)
        trig = l3 if up else h3                        # entry as candle 3's far side breaks (06:26, 03:43)
        stop = h3 if up else l3                        # the stop beyond candle 3 on the other side (06:32)
        for i in range(d + 1, len(day.t)):             # the order is live on the prints after candle 3's close (A)
            if int(ist[i]) >= B2_LAST_ENTRY:           # it lapses at 15:00 (A)
                break
            s = float(day.spot[i])
            if not np.isfinite(s):
                continue
            if side * (s - stop) <= 0:                 # a print beyond candle 3's own other end first: cancelled (A)
                break
            if side * (s - trig) > 0:                  # the far side breaks: the entry print (06:26, 03:43)
                cand.append((i, side, stop, s))
                break
    cand.sort()
    trades, busy, last = 0, -1, None
    for i, side, stop, s in cand:
        if trades >= 3:
            break
        if i <= busy:                                  # one position at a time; an order that fills meanwhile is dropped (A)
            continue
        risk = side * (s - stop)
        if not risk > 0:                               # an entry on or beyond the stop: no trade (A)
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i, side, stop, s + side * 3 * risk)    # target 1:3 (12:55); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "DDN-07", day, i, side, i_out, risk)  # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


ddn07, ddn07_x = _place2("DDN-07")


# ── DHN-05 Dhan: EMA 20 / 200 pullback on NIFTY 5 minutes, stop 2 ATR, target 1:2, nothing after 14:00 ──────────────────────
META_DHN05 = dict(sid="DHN-05", name="EMA 20 / 200 pullback on NIFTY 5 minutes: with EMA 20 over EMA 200 and price over it, a green candle dipping to EMA 20 "
                  "and closing above buys the ATM call (mirror: put); stop 2 ATR, target 1:2, none after 14:00",
                  chan="Dhan ⚡", video="FqKZ1-I2__4", tfs=(1,), limits="L3", origin="completed")

DHN05_WARM = 200                         # at least 200 earlier 5-minute candles for the 200 EMA (A)
DHN05_LAST = T(14, 0)                    # no trading after 2 PM (04:48)


def _dhn05_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=5)                 # the EMAs are set to 5 minutes (10:18); five earlier sessions warm the 200 EMA (A)
    if int((b.off < 0).sum()) < DHN05_WARM:
        return
    e20, e200 = I.ema(b.c, 20), I.ema(b.c, 200)        # EMA 20 and EMA 200 (02:13)
    atr = _atr14(b)                                    # ATR 14 on its default (05:37)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= DHN05_LAST or trades >= 3:   # from the first closed candle, none after 14:00 (04:48), 3 trades a day (A)
            break
        if d <= busy or not (np.isfinite(e200[j]) and np.isfinite(atr[j])):   # one position at a time (A)
            continue
        c, o = float(b.c[j]), float(b.o[j])
        if c > e200[j] and e20[j] > e200[j] and c > o and float(b.l[j]) <= e20[j] and c > e20[j]:
            side = 1                                   # above the 200 EMA with the 20 over it (01:20, 02:13); a green bar after a dip to the 20 (06:40, 09:12; A)
        elif c < e200[j] and e20[j] < e200[j] and c < o and float(b.h[j]) >= e20[j] and c < e20[j]:
            side = -1                                  # the mirror (01:20; A)
        else:
            continue
        risk = 2.0 * float(atr[j])                     # the stop: 2 x ATR (05:37; A: from the entry close)
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, c - side * risk, c + side * 2 * risk)   # target 1:2 (06:00); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "DHN-05", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


dhn05, dhn05_x = _place2("DHN-05")


# ── DHN-06 Dhan: 15-minute DMI + ADX, skip the first candle, a break of its range with ADX rising, out when the ADX turns down ──────
META_DHN06 = dict(sid="DHN-06", name="15-minute DMI + ADX: skip the first candle; with +DI over -DI and ADX rising, a break of its high buys the ATM call "
                  "(mirror: put); stop its low (high); out when ADX turns down",
                  chan="Dhan ⚡", video="7X39Ssh05o4", tfs=(1,), limits="L3", origin="completed")


def _dhn06_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=4)                # only the 15-minute chart (02:50); earlier sessions warm the ADX (A)
    if int((b.off < 0).sum()) < 28:
        return
    adx, pdi, mdi = I.adx(b, 14)                       # DMI and ADX, length 14 (A)
    bars = _closed_today(b)
    if not bars or int(b.start[bars[0][0]]) != T(9, 15):
        return
    j0, d0 = bars[0]
    H, L = float(b.h[j0]), float(b.l[j0])              # the first candle is skipped; its high and low are the range (16:37, 20:31)
    flat = {j: bool(np.isfinite(adx[j]) and np.isfinite(adx[j - 1]) and adx[j] <= adx[j - 1]) for j, _d in bars[1:]}   # ADX not above the candle before (21:56; A)
    ist = _ist_min(day)
    armed = {1: True, -1: True}                        # a side that traded needs a new break after price re-enters the range (A)
    trades, busy, last, nb = 0, -1, None, 0
    for i in range(d0 + 1, len(day.t)):                # from the candle after the first (A)
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if s <= H:
            armed[1] = True
        if s >= L:
            armed[-1] = True
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:
            break
        if i <= busy:
            continue
        while nb + 1 < len(bars) and bars[nb + 1][1] <= i:    # the last candle closed at this minute
            nb += 1
        j = bars[nb][0]
        if not (np.isfinite(adx[j]) and np.isfinite(adx[j - 1])):
            continue
        if pdi[j] > mdi[j] and adx[j] > adx[j - 1] and s > H:     # +DI over -DI, ADX rising, the first candle's high broken (19:55, 16:31, 20:31)
            side = 1
        elif mdi[j] > pdi[j] and adx[j] > adx[j - 1] and s < L:   # the mirror (20:31)
            side = -1
        else:
            continue
        if not armed[side]:
            continue
        stop = L if side > 0 else H                    # the first candle's low (high for a put) (20:31)
        risk = side * (s - stop)
        if not risk > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_adx = None                                   # out when ADX turns down: two closed candles after the entry with ADX not above the one before (21:56; A)
        later = [(jj, dd) for jj, dd in bars if dd > i]
        for q in range(1, len(later)):
            if flat.get(later[q][0]) and flat.get(later[q - 1][0]):
                i_adx = later[q][1]
                break
        i_out = _spot_exit(day, i, side, stop, None, upto=i_adx)    # the stop first; else the ADX exit; else the desk's 15:14 (A)
        if i_out is None:
            i_out = i_adx
        k = _atm_leg(ctx_, picks, "DHN-06", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        armed[side] = False
        busy, last = (i_out if i_out is not None else len(day.t)), k


dhn06, dhn06_x = _place2("DHN-06")


# ── DHN-07 Dhan: seven closes outside Bollinger (100, 3), then a Heikin Ashi candle of the reversal colour with Supertrend (5, 1.5) flipped, on NIFTY 15 minutes ──
META_DHN07 = dict(sid="DHN-07", name="Bollinger (100, 3) band-hugging reversal on 15 minutes: 7 closes outside the band, then a Heikin Ashi candle of the reversal "
                  "colour with Supertrend (5, 1.5) flipped enters; stop the recent swing, target 0.6%",
                  chan="Dhan ⚡", video="GTmmzjCsFwQ", tfs=(1,), limits="L3", origin="moved+completed")

DHN07_RUN = 7                            # "seven or eight candles": the lower number (06:07; A)
DHN07_AGE = 25                           # the run's last candle at most 25 candles before the entry candle: about a day (08:36; A)
DHN07_TGT = 0.006                        # the target 0.6% (07:32)


def _dhn07_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=6)                # the 15-minute chart (02:47); six earlier sessions give the 100-candle average
    mid, up, lo = I.bollinger(b.c, 100, 3.0)           # a 100-period average and 3 standard deviations (03:23)
    ha_o, ha_c = I.heikin_ashi(b)                      # Heikin Ashi candles (06:40)
    _line, dirn = I.supertrend(b, 5, 1.5)              # Supertrend with period 5 and multiplier 1.5 (06:56)
    atr = _atr14(b)
    c = np.asarray(b.c, float)
    out_up = np.isfinite(up) & (c > up)                # a close outside the upper band (06:07; A: a close)
    out_lo = np.isfinite(lo) & (c < lo)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # candles closing to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < DHN07_RUN + 1:
            continue
        if ha_c[j] < ha_o[j] and dirn[j] < 0 and dirn[j - 1] > 0:      # a red Heikin Ashi candle with Supertrend flipped to sell (06:40, 06:56): the put
            side, out = -1, out_up
        elif ha_c[j] > ha_o[j] and dirn[j] > 0 and dirn[j - 1] < 0:    # the mirror: green, flipped to buy: the call
            side, out = 1, out_lo
        else:
            continue
        # a run of 7 closes outside the band, the last of them (the newest) 1 to 25 candles before this one (06:07, 08:36; A)
        if not any(bool(out[q - DHN07_RUN + 1:q + 1].all()) for q in range(max(DHN07_RUN - 1, j - DHN07_AGE), j)):
            continue
        s_in = float(b.c[j])
        stop = _swing_stop(b, j, side, s_in)           # the recent swing (07:45; A: last 15-minute fractal high above / low below, else the last 5 candles)
        if not np.isfinite(stop):                      # a stop not beyond the entry: no trade (A)
            continue
        risk = abs(s_in - stop)
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in * (1 + side * DHN07_TGT))   # the target 0.6% beyond the entry close (07:32); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "DHN-07", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


dhn07, dhn07_x = _place2("DHN-07")


# ── DHS-01 Dr. Harish shahi market expert: Stochastic RSI (14, 14, 3, 3) %K / %D cross in the zones on NIFTY 5 minutes, stop 30 ──
META_DHS01 = dict(sid="DHS-01", name="Stochastic RSI (14, 14, 3, 3) on NIFTY 5 minutes: %K crossing above %D under 20 buys the ATM call, crossing below %D "
                  "over 80 the put; stop 30 points; out at the opposite zone, or on a turn near 50",
                  chan="Dr. Harish shahi market expert", video="d7eSIyO58C8", tfs=(1,), limits="L3", origin="completed")

DHS01_N, DHS01_S = 14, 3                 # RSI 14 and Stochastic 14 (02:28), %K and %D smoothing 3 (A: the platform default)
DHS01_WARM = 40                          # at least 40 earlier 5-minute candles: the first %D comes after 31 (A)
DHS01_STOP = 30.0                        # "30 to 40 points": the first value (08:23; A)


def _dhs01_stochrsi(c):
    """%K and %D of the Stochastic RSI: RSI 14 of the closes, its place in its own 14-candle range (0-100), averaged over
    3 candles (%K) and again over 3 (%D). NaN until each step has its full length (as on a chart)."""
    r = I.rsi(c, DHS01_N)
    r[:DHS01_N] = np.nan
    lo, hi = I.lowest(r, DHS01_N), I.highest(r, DHS01_N)
    k, d = np.full(len(r), np.nan), np.full(len(r), np.nan)
    a = 2 * DHS01_N - 1                                # the first candle with a full Stochastic range
    if len(r) >= a + 2 * DHS01_S:
        with np.errstate(invalid="ignore", divide="ignore"):
            raw = np.where(hi[a:] > lo[a:], 100.0 * (r[a:] - lo[a:]) / (hi[a:] - lo[a:]), 50.0)
        k[a:] = I.sma(raw, DHS01_S)
        d[a + DHS01_S - 1:] = I.sma(k[a + DHS01_S - 1:], DHS01_S)
    return k, d


def _dhs01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # his 5-minute NIFTY chart (08:05); two earlier sessions warm it (A)
    if int((b.off < 0).sum()) < DHS01_WARM:
        return
    k, d_ = _dhs01_stochrsi(b.c)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:20 to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < 1 or not np.all(np.isfinite([k[j], d_[j], k[j - 1], d_[j - 1]])):   # one position at a time (A)
            continue
        if k[j] > d_[j] and k[j - 1] <= d_[j - 1] and k[j] < 20:       # the fast line crosses the slow from below, under 20 (13:46, 06:15)
            side = 1
        elif k[j] < d_[j] and k[j - 1] >= d_[j - 1] and k[j] > 80:     # from above, over 80: the sell (13:46)
            side = -1
        else:
            continue
        s_in = float(b.c[j])
        stop = s_in - side * DHS01_STOP                # a stop of 30 points (08:23; A: from the entry close)
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        def _x(m):                                     # the opposite zone, or a turn around 50 (12:25; A: the plan's reading)
            kk = float(k[m])
            if not (np.isfinite(kk) and np.isfinite(d_[m])):
                return False
            if side * (kk - 50) >= 30:                 # %K at 80 or over (call) / at 20 or under (put)
                return True
            return 40 <= kk <= 60 and side * (kk - d_[m]) < 0   # turns back through %D while %K is 40-60 ("at least 40 since entry": this close counts)
        i_ind = _next_close(bars, n, _x)
        i_stp = _first(day, d, len(day.t) - 1, lambda s, st=stop: side * (s - st) <= 0)
        outs = [x for x in (i_ind, i_stp) if x is not None]
        i_out = min(outs) if outs else None            # whichever comes first; else the desk's 15:14 (A)
        kk_ = _atm_leg(ctx_, picks, "DHS-01", day, d, side, i_out, DHS01_STOP)   # the current weekly ATM call / put (A)
        if kk_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), kk_


dhs01, dhs01_x = _place2("DHS-01")


# ── DHT-02 Dhan Tamil: a rejection candle at a strike whose put (call) OI is 1.4x the other side's buys the ATM call (put), stop the candle's end, 1:2, out when the OI flips ──
META_DHT02 = dict(sid="DHT-02", name="5-minute rejection candle at a NIFTY strike whose put OI is at least 1.4x its call OI buys the ATM call at the next open (mirror: call OI over put OI, the put); "
                  "stop the candle's low, 1:2, out when call OI passes put OI at the ATM strike",
                  chan="Dhan Tamil", video="TEcypPshygs", tfs=(1,), limits="L3", origin="completed")

DHT02_RATIO = 1.4                        # 'a big difference': the first example's 42 / 30 lakh (03:52; A)


def _dht02_oi_flip(day, i0, side):
    """The first snapshot after i0 at which, at the strike nearest NIFTY's print, the call OI exceeds the put OI (held call) or the put OI
    exceeds the call OI (held put) (09:01; A); None while it has not happened."""
    for i in range(i0 + 1, len(day.t)):
        k = _atm(day, i)
        kc, kp = _key(day, k, "C"), _key(day, k, "P")
        if kc is None or kp is None:
            continue
        oc, op = _oi(day, kc, i), _oi(day, kp, i)
        if np.isfinite(oc) and np.isfinite(op) and (oc > op if side > 0 else op > oc):
            return i
    return None


def _dht02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (01:13), today's candles
    star = _star(b.o, b.h, b.l, b.c) | _engulf(b.o, b.h, b.l, b.c, -1)     # shooting star / bearish engulfing (A)
    ham = _hammer(b.o, b.h, b.l, b.c) | _engulf(b.o, b.h, b.l, b.c, 1)     # a good bullish candle with rejection: hammer / bullish engulfing (05:10; A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        c, h, l = float(b.c[j]), float(b.h[j]), float(b.l[j])
        if ham[j]:
            side = 1
            S = float(round(l / OPT_STEP) * OPT_STEP)  # the support strike: nearest the candle's low (03:26; A)
            if not (l <= S * (1 + TOL) and c > S):     # the candle touches it and closes back above (05:10; A)
                continue
            stop = l                                   # stop at the signal candle's low (A)
        elif star[j]:
            side = -1
            S = float(round(h / OPT_STEP) * OPT_STEP)  # the resistance strike: nearest the candle's high (A)
            if not (h >= S * (1 - TOL) and c < S):
                continue
            stop = h
        else:
            continue
        kc, kp = _key(day, S, "C"), _key(day, S, "P")
        if kc is None or kp is None:
            continue
        oc, op = _oi(day, kc, d), _oi(day, kp, d)      # the strike's OI at the candle's last recorded minute (A)
        if not (np.isfinite(oc) and np.isfinite(op)):
            continue
        if not ((op >= DHT02_RATIO * oc) if side > 0 else (oc >= DHT02_RATIO * op)):    # put OI at least 1.4 x call OI (03:26, 03:52; A)
            continue
        s_in = float(day.spot[d])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_e = _dht02_oi_flip(day, d, side)             # out when the OI flips at the ATM strike (09:01; A)
        i_out = _spot_exit(day, d, side, stop, s_in + side * 2 * risk, None, x_e)    # stop / 1:2 (A), up to that exit
        if x_e is not None and (i_out is None or x_e < i_out):
            i_out = x_e
        k = _atm_leg(ctx_, picks, "DHT-02", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


dht02, dht02_x = _place2("DHT-02")


# ── DHT-03 Dhan (expiry day): a narrow CPR and a small previous range, a 5-minute close through the CPR or the previous high / low, stop its other end, 1:2 ──
META_DHT03 = dict(sid="DHT-03", name="Weekly expiry day with a narrow CPR and a small previous-day range: a 5-minute close below the CPR bottom (or below the previous low) "
                  "buys the ATM put, above the CPR top the call; stop its other end, 1:2",
                  chan="Dhan Tamil", video="E6rzSjH2F-c", tfs=(1,), limits="L3", origin="completed")

DHT03_SMALL = 150.0                      # a previous-day range of 150 points or less is small (01:12 / 04:34 '100-150'; A: the upper end)


def _dht03_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] != day.date:          # weekly expiry day only (01:12, 12:54; A)
        return
    p = _prev_hlc(days, di)
    if p is None:
        return
    pH, pL, pC = p
    w = _width_vs_past(days, di, "cpr")                # a narrow CPR: under the average of the previous 5 sessions' (A)
    if w is None or not w < 1.0 or not pH - pL <= DHT03_SMALL:     # a small previous range (04:34; A)
        return
    _pv, bot, top = _cpr(pH, pL, pC)                   # CPR bottom and top lines (A)
    b = _series(days, di, 5, n_prev=0)                 # 5-minute candles (A)
    ist = _ist_min(day)
    trades, busy, last, prev_c = 0, -1, None, pC
    for j, d in _closed_today(b):
        c = float(b.c[j])
        pc, prev_c = prev_c, c                         # the candle before's close (the previous day's close for the first)
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        if (c < bot and pc >= bot) or c < pL:          # below the CPR (12:13), or the previous low breaks (12:21) (A: closes)
            side = -1
        elif (c > top and pc <= top) or c > pH:        # the mirror: above the CPR top or the previous high (A)
            side = 1
        else:
            continue
        stop = float(b.h[j]) if side < 0 else float(b.l[j])    # the signal candle's other end (A)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + side * 2 * risk)    # target 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "DHT-03", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


dht03, dht03_x = _place2("DHT-03")


# ── DHT-04 Dhan Tamil: a level broken earlier in the day is retested from 14:00 by a candle closing back beyond it, 5 minutes, swing stop, target 1.5R ──
META_DHT04 = dict(sid="DHT-04", name="3 PM last hour on NIFTY 5 minutes: a level broken earlier in the day is retested from 14:00 by a green (red) candle closing "
                  "back beyond it, buys the ATM call (put); stop the 5-bar swing, target 1.5R",
                  chan="Dhan Tamil", video="YMXtjMSIClc", tfs=(1,), limits="L3", origin="moved+completed")

DHT04_FROM = T(14, 0)                    # he comes in at 14:00 (02:20)


def _dht04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # the 5-minute chart (01:14); two earlier sessions for the fractals
    ph = _prev_hlc(days, di)
    r = _orb(day, 15)                                  # today's 09:15-09:30 range, known at 09:30 (A)
    if ph is None or r is None:
        return
    lv = [ph[0], ph[1], r[0], r[1]]                    # previous day's high / low, opening range high / low (A: the plan's default levels)
    d0 = r[2]
    ist = _ist_min(day)
    bars = _closed_today(b)
    w = next((n for n, (j, d) in enumerate(bars) if int(b.start[j]) + 5 >= DHT04_FROM), None)   # the first candle closing at 14:00 or later
    if w is None:
        return
    ev = []                                            # (position of the retest candle, side, level)
    for X in lv:
        for side in (1, -1):
            n0 = next((n for n, (j, d) in enumerate(bars[:w]) if d >= d0 and side * (float(b.c[j]) - X) > 0), None)   # a close beyond it before 14:00 (02:27; A)
            if n0 is None:
                continue
            if any(side * (float(b.c[j]) - X) <= 0 for j, d in bars[n0 + 1:w]):    # a close back through it since the break cancels it (A)
                continue
            pos = -1
            while True:                                # the first retest candle that is also green (red) (A); a retest candle of the wrong colour is passed over
                n = _retest(b, bars[w:], pos, X, side)     # from 14:00: a candle back at the level that closes beyond it again (02:27; A)
                if n is None:
                    break
                if bool(float(b.c[bars[w + n][0]]) > float(b.o[bars[w + n][0]])) == (side > 0):
                    ev.append((w + n, side, X))
                    break
                pos = n
    ev.sort(key=lambda e: e[0])
    trades, busy, last = 0, -1, None
    for n, side, X in ev:
        j, d = bars[n]
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # signal candles to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        c = float(b.c[j])
        stop = _swing_stop(b, j, side, c)              # the swing (08:39; A: last 5-bar fractal, else the last 5 candles)
        if not np.isfinite(stop):                      # a stop not beyond the entry: no trade (A)
            continue
        risk = abs(c - stop)
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + side * 1.5 * risk)    # target 1:1.5 (03:24); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "DHT-04", day, d, side, i_out, risk)   # the ATM call / put (03:46; A: current weekly)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


dht04, dht04_x = _place2("DHT-04")


# ── EQS-03 Equity / index trader: 3-minute 15 EMA, a close beyond it, candles off it, one touching candle, entry on a close beyond its other end, 1:1 ──
META_EQS03 = dict(sid="EQS-03", name="3-minute 15 EMA touch-candle break: a close below (above) the 15 EMA, 2+ candles not touching it, one touching candle, "
                  "entry on a close beyond its low (high); stop its other end; target 1:1",
                  chan="EQUITY STAR", video="FFmE06DTfjk", tfs=(1,), limits="L3", origin="completed")

EQS03_OFF = 2                            # at least 2 candles that do not touch the EMA (08:20; A: the first value of '2 to 4')


def _eqs03_events(b, e, bars, side):
    """The setups of one side as (position in bars of the entry candle, stop). side -1 = the put machine: a close below the
    EMA arms it; candles wholly below it count; the first candle whose high reaches it (after the count) is the touching
    candle; the first later candle that closes below the touching candle's low triggers. The call side is the mirror."""
    out = []
    state, n, tlvl, stop = 0, 0, None, None            # 0 idle, 1 armed (counting), 2 touching candle found
    for pos, (j, d) in enumerate(bars):
        c, h, l = float(b.c[j]), float(b.h[j]), float(b.l[j])
        ev = float(e[j])
        away = (h < ev and c < ev) if side < 0 else (l > ev and c > ev)          # wholly beyond the EMA: no touch
        beyond = c < ev if side < 0 else c > ev
        if state == 0:
            if beyond:                                 # a close beyond the 15 EMA arms the setup (08:10, 09:45)
                state, n = 1, 0
        elif state == 1:
            if away:
                n += 1                                 # candles that do not touch it (08:20)
            elif n >= EQS03_OFF:                       # the first candle that touches the EMA is the touching candle, whatever its close (08:23)
                state, tlvl, stop = 2, (l if side < 0 else h), (h if side < 0 else l)   # its other end is the stop (09:01)
            else:
                state = 0                              # touching before 2 clear candles: not a setup (13:29; A)
        else:
            if (c < tlvl) if side < 0 else (c > tlvl):    # the first later candle closing beyond the touching candle's low (high) (08:53; A)
                out.append((pos, stop))
                state = 0
    return out


def _eqs03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=2)                 # the 3-minute chart (06:15); earlier sessions warm the EMA (A)
    if int((b.off < 0).sum()) < 15:
        return
    e = I.ema(b.c, 15)                                 # the 15 EMA (06:15)
    bars = _closed_today(b)
    ev = sorted([(p, -1, s) for p, s in _eqs03_events(b, e, bars, -1)] + [(p, 1, s) for p, s in _eqs03_events(b, e, bars, 1)])
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for pos, side, stop in ev:
        j, d = bars[pos]
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # from the first closed candle to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        c = float(b.c[j])
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + side * risk)    # target 1:1 (09:12; A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "EQS-03", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


eqs03, eqs03_x = _place2("EQS-03")


# ── EQS-04 EQUITY STAR: EMA 15 rejection on NIFTY 3 minutes: a red (green) candle touching the EMA and closing back, entry on a break of its low (high), out on a close through the EMA ──
META_EQS04 = dict(sid="EQS-04", name="3-minute EMA 15 rejection scalp: a red candle that touches the EMA from below and closes under it is sold on a break of its low "
                  "(a green one from above, bought on a break of its high); stop the candle's other end; out on a close back through the EMA",
                  chan="EQUITY STAR", video="rDuKNiBLQUI", tfs=(1,), limits="L3", origin="moved+completed")

EQS04_FROM = T(9, 24)                    # signal candles closing from 9:24 (A)


def _eqs04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=2)                 # the 3-minute chart (00:42); two earlier sessions warm the EMA
    e = I.ema(b.c, 15)                                 # one EMA of length 15 (03:28)
    atr = _atr14(b)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # signal candles to 15:00, 3 trades a day (A)
            break
        if int(b.start[j]) + 3 < EQS04_FROM or d <= busy or j < 1 or not np.isfinite(e[j]) or not np.isfinite(e[j - 1]):
            continue                                   # one position at a time (A)
        o, h, l, c = (float(x[j]) for x in (b.o, b.h, b.l, b.c))
        if c < o and h >= e[j] and c < e[j] and float(b.c[j - 1]) < e[j - 1]:     # a red candle takes resistance from the EMA below and closes under it (05:58; A: touch, previous close below)
            side = -1
        elif c > o and l <= e[j] and c > e[j] and float(b.c[j - 1]) > e[j - 1]:   # a green candle holds above it (08:38, 10:29; A: touch, previous close above)
            side = 1
        else:
            continue
        if not _stop_ok(atr, j, h - l):                # the candle far from the EMA: the risk is too big, wait for the next (14:21; A)
            continue
        trig = l if side < 0 else h                    # entry below the red candle's low / above the green candle's high (06:03, 10:29)
        stop = h if side < 0 else l                    # the stop at its other end (14:38, 10:29)
        i_end = int(np.flatnonzero(ist < int(b.start[j]) + 12)[-1])    # the order stands for the next 3 candles (A)
        i = _first(day, d, i_end, lambda s: side * (s - trig) > 0)
        if i is None or int(ist[i]) >= B2_LAST_ENTRY or i <= busy:     # entries to 15:00; one position at a time (A)
            continue
        s_in = float(day.spot[i])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_e = next((dd for jj, dd in bars if dd > i and side * (float(b.c[jj]) - e[jj]) < 0), None)   # out on a close back through the EMA (07:12): above for a put, below for a call
        x_s = _spot_exit(day, i, side, stop, None, None, x_e)    # a NIFTY print at the stop sells (14:38), up to the EMA exit; no target
        outs = [x for x in (x_s, x_e) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "EQS-04", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


eqs04, eqs04_x = _place2("EQS-04")


# ── GRW-02 Trading with Groww: 60-minute opening range breakout, wide-range days 3 or 4 days before expiry, before 12:00, stop a 1-minute close at the other end ──
META_GRW02 = dict(sid="GRW-02", name="60-minute opening range breakout on NIFTY: on wide-range days 3 or 4 days before expiry, the first breakout before 12:00 buys the ATM call (put); "
                  "stop a 1-minute close at the range's other end, no target, out 15:14",
                  chan="Trading with Groww", video="-vVYU3-ZmFs", tfs=(1,), limits="L3", origin="completed")

GRW02_LAST = T(12, 0)                    # the breakout must come before 12:00 (01:14)

def _grw02_dte(day):
    """Weekdays from the session to its current weekly expiry (expiry day 0, the weekday before it 1, ...); None without an expiry (A)."""
    def ordn(s):                                       # days since 1970-01-01 of 'YYYY-MM-DD'
        y, m, d = int(s[:4]), int(s[5:7]), int(s[8:10])
        y -= m <= 2
        era = y // 400
        yoe = y - era * 400
        doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
        return era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy - 719468
    if not day.exp:
        return None
    a, b = ordn(day.date), ordn(day.exp[0])
    if b < a:
        return None
    return sum(1 for z in range(a + 1, b + 1) if (z + 3) % 7 < 5)


def _grw02_orb_ratio(days, di, minutes):
    """Today's opening-range width (first `minutes` from 09:15) against the mean width of the previous 5 sessions' same range (at least 3
    of them); None when it cannot be told (A: the plan's narrow / wide default)."""
    def width(i):
        r = _orb(days[i], minutes)
        return None if r is None else r[0] - r[1]
    w0 = width(di)
    past = [x for x in (width(i) for i in range(max(0, di - 5), di)) if x is not None]
    if w0 is None or len(past) < 3 or not np.mean(past) > 0:
        return None
    return float(w0) / float(np.mean(past))


def _grw02_ctx(ctx_, picks, days, di):
    day = days[di]
    dte = _grw02_dte(day)
    if dte not in (3, 4):                              # 3 or 4 days before expiry (08:52; A)
        return
    r = _orb(day, 60)                                  # the first 60 minutes' high and low (01:07), known once they have closed
    w = _grw02_orb_ratio(days, di, 60)
    if r is None or w is None or not w > 1.0:          # a wide range: wider than the average of the previous 5 sessions' (01:14; A)
        return
    H, L, d0 = r
    ist = _ist_min(day)
    for i in range(d0 + 1, len(day.t)):                # the first breakout of the day (01:07)
        s = float(day.spot[i])
        if int(ist[i]) >= GRW02_LAST:                  # only before 12:00 (01:14)
            return
        if not np.isfinite(s) or not (s > H or s < L):
            continue
        side = 1 if s > H else -1                      # the ATM option in the direction of the breakout (01:59)
        stop = L if side > 0 else H                    # the range's other end (03:15)
        i_out = _first(day, i, len(day.t) - 1, lambda x, st=stop, sd=side: sd * (x - st) < 0)   # a 1-minute print (close) beyond it sells (03:15; A)
        _atm_leg(ctx_, picks, "GRW-02", day, i, side, i_out, abs(s - stop))   # the current weekly ATM call / put; else the desk's 15:14 (03:21; A)
        return                                         # one trade a day (A)


grw02, grw02_x = _place2("GRW-02")


# ── GRW-03 Trading with Groww: 30-minute opening range breakout and retest, narrow-range days, expiry day or the day before, within an hour ──
META_GRW03 = dict(sid="GRW-03", name="30-minute opening-range retest on NIFTY: on narrow-range days, expiry day or the day before, a retest within 1 hour of the breakout buys the ATM call (put); "
                  "stop a 1-minute close at the range's other end, no target, out 15:14",
                  chan="Trading with Groww", video="-vVYU3-ZmFs", tfs=(1,), limits="L3", origin="completed")

GRW03_WITHIN = 60                        # the retest within 1 hour of the breakout (01:26)

def _grw03_dte(day):
    """Weekdays from the session to its current weekly expiry (expiry day 0, the weekday before it 1, ...); None without an expiry (A)."""
    def ordn(s):                                       # days since 1970-01-01 of 'YYYY-MM-DD'
        y, m, d = int(s[:4]), int(s[5:7]), int(s[8:10])
        y -= m <= 2
        era = y // 400
        yoe = y - era * 400
        doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
        return era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy - 719468
    if not day.exp:
        return None
    a, b = ordn(day.date), ordn(day.exp[0])
    if b < a:
        return None
    return sum(1 for z in range(a + 1, b + 1) if (z + 3) % 7 < 5)


def _grw03_orb_ratio(days, di, minutes):
    """Today's opening-range width (first `minutes` from 09:15) against the mean width of the previous 5 sessions' same range (at least 3
    of them); None when it cannot be told (A: the plan's narrow / wide default)."""
    def width(i):
        r = _orb(days[i], minutes)
        return None if r is None else r[0] - r[1]
    w0 = width(di)
    past = [x for x in (width(i) for i in range(max(0, di - 5), di)) if x is not None]
    if w0 is None or len(past) < 3 or not np.mean(past) > 0:
        return None
    return float(w0) / float(np.mean(past))


def _grw03_ctx(ctx_, picks, days, di):
    day = days[di]
    dte = _grw03_dte(day)
    if dte not in (0, 1):                              # expiry day or one day before (08:52; A)
        return
    r = _orb(day, 30)                                  # the first 30 minutes' high and low (01:14), known once they have closed
    w = _grw03_orb_ratio(days, di, 30)
    if r is None or w is None or not w < 1.0:          # a narrow range: narrower than the average of the previous 5 sessions' (01:20; A)
        return
    H, L, d0 = r
    ist = _ist_min(day)
    out = {1: None, -1: None}                          # each side's first breakout (its snapshot), -1 once it is used up (A)
    for i in range(d0 + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY:
            return
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        for side, X, stop in ((1, H, L), (-1, L, H)):  # the stop: the range's other end (03:15)
            if out[side] is None:
                if side * (s - X) > 0:                 # the breakout: the first 1-minute print beyond the range (01:14; A: as in the test's first set-up)
                    out[side] = i
            elif out[side] >= 0 and side * (s - X) <= 0:   # back at the range: "it comes back and tests the range and that is your entry" (01:14)
                wait, out[side] = int(ist[i]) - int(ist[out[side]]), -1
                if wait > GRW03_WITHIN or side * (s - X) < -TOL * X or not side * (s - stop) > 0:
                    continue                           # within an hour of the breakout (01:26); more than 0.05% through it has failed (A)
                i_out = _first(day, i, len(day.t) - 1, lambda x, st=stop, sd=side: sd * (x - st) < 0)   # a 1-minute print (close) beyond it sells (03:15; A)
                _atm_leg(ctx_, picks, "GRW-03", day, i, side, i_out, abs(s - stop))   # the current weekly ATM call / put; else the desk's 15:14 (03:21; A)
                return                                 # one trade a day (A)


grw03, grw03_x = _place2("GRW-03")


# ── GRW-04 Trading with Groww: 5-minute opening range, a failed breakout that returns inside buys the opposite option, before 12:00, 1 or 3 days before expiry ──
META_GRW04 = dict(sid="GRW-04", name="5-minute opening-range reversal on NIFTY: a failed breakout that returns inside the range buys the opposite ATM option before 12:00, "
                  "only 1 or 3 days before expiry; stop beyond the range, no target, out 15:14",
                  chan="Trading with Groww", video="-vVYU3-ZmFs", tfs=(1,), limits="L3", origin="completed")

GRW04_LAST = T(12, 0)                    # before 12:00 (01:34)

def _grw04_dte(day):
    """Weekdays from the session to its current weekly expiry (expiry day 0, the weekday before it 1, ...); None without an expiry (A)."""
    def ordn(s):                                       # days since 1970-01-01 of 'YYYY-MM-DD'
        y, m, d = int(s[:4]), int(s[5:7]), int(s[8:10])
        y -= m <= 2
        era = y // 400
        yoe = y - era * 400
        doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
        return era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy - 719468
    if not day.exp:
        return None
    a, b = ordn(day.date), ordn(day.exp[0])
    if b < a:
        return None
    return sum(1 for z in range(a + 1, b + 1) if (z + 3) % 7 < 5)



def _grw04_ctx(ctx_, picks, days, di):
    day = days[di]
    if _grw04_dte(day) not in (1, 3):                  # 1 or 3 days before expiry (08:52; A)
        return
    r = _orb(day, 5)                                   # the first 5 minutes' high and low (01:30), known once they have closed
    if r is None:
        return
    H, L, d0 = r
    ist = _ist_min(day)
    up = dn = False                                    # a breakout beyond the high / low has been printed
    for i in range(d0 + 1, len(day.t)):
        s = float(day.spot[i])
        if int(ist[i]) >= GRW04_LAST:                  # only before 12:00 (01:34)
            return
        if not np.isfinite(s):
            continue
        if s > H:
            up, dn = True, False                       # a breakout (01:30; A: a 1-minute print beyond the range; the latest side counts)
        elif s < L:
            up, dn = False, True
        else:                                          # a print back inside the range
            side = -1 if up else (1 if dn else 0)      # the failed breakout is traded the other way (01:30)
            if side == 0:
                continue
            stop = H if side < 0 else L                # the end the new direction runs away from (03:15; A)
            risk = abs(s - stop)
            if not risk > 0:                           # a stop not beyond the entry: no trade (A)
                return
            i_out = _first(day, i, len(day.t) - 1, lambda x, st=stop, sd=side: sd * (x - st) < 0)   # a 1-minute print (close) beyond it sells (03:15; A)
            _atm_leg(ctx_, picks, "GRW-04", day, i, side, i_out, risk)   # the current weekly ATM call / put; else the desk's 15:14 (03:21; A)
            return                                     # only the first failure of the day (A)


grw04, grw04_x = _place2("GRW-04")


# ── GTR-01 Gujju The Trader: a full-body candle within two candles after a doji on NIFTY 5 minutes, entry on a break of its high (low), target 1:2, stop to cost at 25 points ──
META_GTR01 = dict(sid="GTR-01", name="After a doji, a full-body candle on NIFTY 5 minutes: its high broken buys the ATM call (a red one's low broken, the put); "
                  "stop its other end, target 1:2, stop to cost at 25 points",
                  chan="Gujju The Trader", video="tnMnb4AQT0U", tfs=(1,), limits="L3", origin="completed")

GTR01_COST = 25.0                        # once 25 points have come, the stop goes to cost (10:06)


def _gtr01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A: the plan's default); two earlier sessions warm ADX
    dj = _doji(b.o, b.h, b.l, b.c)                     # the doji: body at most 10% of its range (03:04; A)
    mb = _marubozu(b.o, b.h, b.l, b.c)                 # the full-body candle: wicks at most 10% of its range (14:52; A)
    flat = _sideways(b)                                # ADX (14) under 20: a range of small candles, no trade (09:16; A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    done = set()                                       # the full-body candles already used (A)
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # to 15:00, 3 trades a day (A)
            break
        if not dj[j]:
            continue
        for m in (n + 1, n + 2):                       # one of the next two closed candles after the doji (A)
            if m >= len(bars):
                break
            jf, df = bars[m]
            if not mb[jf] or float(b.c[jf]) == float(b.o[jf]) or jf in done:
                continue
            done.add(jf)                               # each doji gives at most one signal: its first full-body candle (A)
            if int(ist[df]) >= B2_LAST_ENTRY or df <= busy or flat[jf]:    # one position at a time; no trade in a small-candle range (A)
                break
            side = 1 if float(b.c[jf]) > float(b.o[jf]) else -1        # green: the call, red: the put (10:..; A)
            trig = float(b.h[jf]) if side > 0 else float(b.l[jf])      # entry from its high (11:54); a red one's low (A)
            stop = float(b.l[jf]) if side > 0 else float(b.h[jf])      # the candle's other end (03:33; A)
            i_end = int(np.flatnonzero(ist < int(b.start[jf]) + 10)[-1])   # during the next candle only: without the break no entry (15:02)
            i = _first(day, df, i_end, lambda s: side * (s - trig) > 0)
            if i is None or int(ist[i]) >= B2_LAST_ENTRY or i <= busy:
                break
            s_in = float(day.spot[i])
            risk = side * (s_in - stop)
            if not risk > 0:
                break
            if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
                break                                  # the desk cannot buy back a contract in the minute its sale fills
            be = GTR01_COST if 2 * risk > GTR01_COST else None   # stop to cost at 25 points, only when the 1:2 target is farther (A)
            i_out = _spot_exit(day, i, side, stop, s_in + side * 2 * risk, be_at=be)   # target 1:2 (03:33); else the desk's 15:14 (A)
            k = _atm_leg(ctx_, picks, "GTR-01", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k is None:
                break
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            break


gtr01, gtr01_x = _place2("GTR-01")


# ── HMA-03 Himanshu Arora: Supertrend (10, 1.5) flip on NIFTY 5 minutes, stop the signal candle's far end, out on the opposite flip ──
META_HMA03 = dict(sid="HMA-03", name="Supertrend (10, 1.5) flip on NIFTY 5 minutes: the flip to green buys the ATM call, to red the ATM put; "
                  "stop the signal candle's far end; out on the opposite flip",
                  chan="Himanshu Arora", video="7QeiL-CiR8k", tfs=(1,), limits="L3", origin="completed")


def _hma03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (06:09; A); three earlier sessions seed the ATR
    line, dirn = I.supertrend(b, 10, 1.5)              # Supertrend with ATR period 10 and factor 1.5 (06:46, 13:44)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last, by_flip = 0, -1, None, False
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # closes from the first candle to 15:00, 3 trades a day (A)
            break
        if j < 1 or not (np.isfinite(line[j]) and np.isfinite(line[j - 1])) or dirn[j] == dirn[j - 1]:
            continue                                   # the line turns colour on this candle (03:08, 03:16)
        side = int(dirn[j])                            # turned green: the call, turned red: the put
        if d < busy or (d == busy and not by_flip):    # one position at a time: only the flip that sells it may buy the other side (A)
            continue
        c = float(b.c[j])
        stop = float(b.l[j] if side > 0 else b.h[j])   # the signal candle's far end (A)
        risk = side * (c - stop)
        if not risk > 0:                               # a stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_e = next((dd for jj, dd in bars[n + 1:] if dirn[jj] != dirn[j]), None)    # out on the opposite flip, at that candle's close (05:49)
        x_s = _spot_exit(day, d, side, stop, None, None, x_e)    # a NIFTY print at the stop sells, up to the flip exit (A)
        outs = [x for x in (x_s, x_e) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "HMA-03", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k
        by_flip = i_out is not None and i_out == x_e


hma03, hma03_x = _place2("HMA-03")


# ── HMA-04 Himanshu Arora: Supertrend (10, 3) as support / resistance on NIFTY 5 minutes, price back at the line with an engulfing ──
META_HMA04 = dict(sid="HMA-04", name="Supertrend (10, 3) as support / resistance on NIFTY 5 minutes: price back at the red (green) line with a bearish "
                  "(bullish) engulfing buys the ATM put (call); stop its far end, 1:2", chan="Himanshu Arora", video="7QeiL-CiR8k",
                  tfs=(1,), limits="L3", origin="completed")

HMA04_FROM = T(9, 30)                    # entries from 09:30 (A)


def _hma04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A); the line is seeded on three earlier sessions
    if int((b.off < 0).sum()) < 30:
        return
    line, dirn = I.supertrend(b, 10, 3.0)              # the standard 10 / 3 setting (08:16)
    eb, es = _engulf(b.o, b.h, b.l, b.c, 1), _engulf(b.o, b.h, b.l, b.c, -1)   # the standard engulfing (12:53; A)
    n = len(b.c)
    used = {1: False, -1: False}                       # only the first such candle of a colour phase (A)
    cand = {}                                          # bar index -> side, over the series (earlier sessions use a phase up too)
    for j in range(1, n):
        if not np.isfinite(line[j]) or not np.isfinite(line[j - 1]):
            continue
        if dirn[j] != dirn[j - 1]:
            used = {1: False, -1: False}               # a new colour phase
        if dirn[j] < 0 and dirn[j - 1] < 0 and es[j] and not used[-1]:
            if float(b.h[j]) >= line[j] * (1 - TOL) and float(b.c[j]) < line[j]:   # back at the red line, red engulfing (12:41, 12:53; A)
                cand[j] = -1
                used[-1] = True
        elif dirn[j] > 0 and dirn[j - 1] > 0 and eb[j] and not used[1]:
            if float(b.l[j]) <= line[j] * (1 + TOL) and float(b.c[j]) > line[j]:   # the mirror at the green line as support (13:52; A)
                cand[j] = 1
                used[1] = True
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for jj, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # signal candles to 15:00, 3 trades a day (A)
            break
        side = cand.get(j, 0)
        if not side or int(ist[d]) < HMA04_FROM or d <= busy:   # from 09:30; one position at a time (A)
            continue
        s_in = float(day.spot[d])
        stop = float(b.h[j]) if side < 0 else float(b.l[j])    # the engulfing candle's other end (A)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_e = next((dd for kk, dd in bars[jj + 1:] if dirn[kk] != dirn[j]), None)   # out when the line flips against the trade (A)
        x_s = _spot_exit(day, d, side, stop, s_in + 2 * side * risk, None, x_e)    # stop or 1:2 target on NIFTY's prints (A)
        outs = [x for x in (x_s, x_e) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "HMA-04", day, d, side, i_out, risk)   # the current weekly ATM put / call (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


hma04, hma04_x = _place2("HMA-04")


# ── HPL-06 HOLD with Priyank: a clean break of a fractal level on NIFTY 15 minutes, the retest buys the ATM call (put) ─────────
META_HPL06 = dict(sid="HPL-06", name="Clean break and later retest on NIFTY 15 minutes: a 15-minute close beyond a fractal level whose neighbouring candles "
                  "did not touch it, then a retest candle closing back beyond it buys the ATM call (put); swing stop, target the move's extreme",
                  chan="HOLD with Priyank", video="qlPQ0Knf7vc", tfs=(1,), limits="L3", origin="completed")

HPL06_GAP = 3                            # the retest comes at least 3 candles after the break: "not immediately" (11:04; A)


def _hpl06_setups(b):
    """Every (retest bar R, break bar B, side, level) of the whole series, using only bars up to R (R decided at its own
    close): a close beyond one of the two newest confirmed fractal levels as of the candle before it, the first such close
    since the level was confirmed (A); clean when the candle before did not come within 0.05% of the level and the candle
    after did not come back to within 0.05% (05:28); then the first candle from B + 3 on that comes back to the level and
    closes beyond it again (08:54; A); a close back through the level before that cancels it (A)."""
    n = len(b.c)
    out = []
    fr = {}                                                      # the 5-bar fractals of each side, as _frac_list finds them
    for side in (1, -1):
        x = np.asarray(b.h if side > 0 else b.l, float) * side
        fr[side] = [q for q in range(2, n - 2) if x[q] > x[q - 2:q].max() and x[q] >= x[q + 1:q + 3].max()]
    for B in range(1, n - 1):
        for side in (1, -1):
            known = [q for q in fr[side] if q <= B - 3][::-1][:2]   # the two newest, known at the close of B - 1 (q + 2 <= B - 1)
            for q, L in ((q, float(b.h[q] if side > 0 else b.l[q])) for q in known):
                if not (side * (float(b.c[B]) - L) > 0 and all(side * (float(b.c[x]) - L) <= 0 for x in range(q + 3, B))):
                    continue                                     # the first close beyond it since it was confirmed
                far = float(b.h[B - 1]) if side > 0 else float(b.l[B - 1])
                if side * (far - L * (1 - side * TOL)) >= 0:    # the candle before already tested the level: not a clean break
                    continue
                if _touches(float(b.h[B + 1]), float(b.l[B + 1]), L, side):   # the candle after came back to it: not clean
                    continue
                for R in range(B + 1, n):
                    if side * (float(b.c[R]) - L) <= 0:          # a close back through the level cancels the set-up
                        break
                    if R >= B + HPL06_GAP and _touches(float(b.h[R]), float(b.l[R]), L, side):
                        out.append((R, B, side, L))              # the retest: back at the level and closed beyond it again
                        break
    return out


def _hpl06_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=6)                # his NIFTY 15-minute chart (01:05); six earlier sessions (A)
    ist = _ist_min(day)
    closed = {j: d for j, d in _closed_today(b)}       # today's candles closed so far, with their decision snapshots
    ev = []
    for R, B, side, L in _hpl06_setups(b):
        if R in closed:                                # a retest of an earlier session is not today's trade (A)
            ev.append((closed[R], B, R, side, L))
    ev.sort()
    trades, busy, last = 0, -1, None
    for d, B, R, side, L in ev:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # from the first closed candle to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A); a retest met while one is open is used up (A)
            continue
        entry = float(b.c[R])                          # bought at the retest candle's close
        stop = _swing_stop(b, R, side, entry)          # the swing beyond the entry, formed on the way back (06:06; A: the plan's)
        risk = side * (entry - stop) if np.isfinite(stop) else 0.0
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        ext = float(b.h[B:R + 1].max()) if side > 0 else float(b.l[B:R + 1].min())   # the extreme the price made on its way (09:24)
        tgt = ext if side * (ext - entry) >= risk else entry + 2 * side * risk       # nearer than 1 stop: twice the stop (A)
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, tgt)    # the first target (09:24), the stop; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "HPL-06", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


hpl06, hpl06_x = _place2("HPL-06")


# ── HTR-01 Hyper Trade: HalfTrend arrow with a Hull Suite filter on NIFTY 5 minutes, stop at the Hull line, target 2x ──────
META_HTR01 = dict(sid="HTR-01", name="HalfTrend arrow with a Hull Suite filter on NIFTY 5 minutes: a blue buy arrow with price above the Hull Suite line "
                  "buys the call (red arrow below it: the put); stop at the Hull line, target 2x the stop distance",
                  chan="Hyper Trade", video="GTMFJBaQxQU", tfs=(1,), limits="L3", origin="moved+completed")

HTR01_WARM = 100                         # earlier 5-minute candles needed before a day is traded (A)
HTR01_AMP = 2                            # HalfTrend amplitude 2 (the script's default; A)
HTR01_HULL = 55                          # Hull Suite length 55 (the script's default; A)


def _htr01_wma(x, n):
    """Weighted moving average, weights 1..n (the newest heaviest), NaN until n values."""
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    w = np.arange(1, n + 1, dtype=float)
    for i in range(n - 1, len(x)):
        out[i] = float(x[i - n + 1:i + 1] @ w / w.sum())
    return out


def _htr01_hull(c, n=HTR01_HULL):
    """Hull MA(n) = WMA(2 x WMA(n/2) - WMA(n), round(sqrt(n))): n = 55 -> WMA 27, WMA 55, smoothed over 7 (A: the standard
    definition; the Hull Suite script's default, multiplier 1)."""
    raw = 2.0 * _htr01_wma(c, n // 2) - _htr01_wma(c, n)
    out = np.full(len(raw), np.nan)
    k = int(round(float(n) ** 0.5))
    ok = np.flatnonzero(np.isfinite(raw))
    if len(ok):
        out[ok[0]:] = _htr01_wma(raw[ok[0]:], k)
    return out


def _htr01_arrows(b, amp=HTR01_AMP):
    """HalfTrend (everget, amplitude 2): the trend array (0 up, 1 down); arrow +1 where it goes 1 -> 0, -1 where 0 -> 1.
    Causal: bar j uses bars up to j only. The channel deviation / ATR(100) only draw the plotted lines, not the trend."""
    h, l, c = np.asarray(b.h, float), np.asarray(b.l, float), np.asarray(b.c, float)
    n = len(c)
    hi_p = I.highest(h, amp)
    lo_p = I.lowest(l, amp)
    hma, lma = I.sma(h, amp), I.sma(l, amp)
    arrow = np.zeros(n, int)
    trend, nxt = 0, 0
    max_low, min_high = l[0], h[0]
    for j in range(n):
        pl = l[j - 1] if j else l[j]
        ph = h[j - 1] if j else h[j]
        old = trend
        if not (np.isfinite(hi_p[j]) and np.isfinite(hma[j])):
            continue
        if nxt == 1:
            max_low = max(lo_p[j], max_low)
            if hma[j] < max_low and c[j] < pl:
                trend, nxt, min_high = 1, 0, hi_p[j]
        else:
            min_high = min(hi_p[j], min_high)
            if lma[j] > min_high and c[j] > ph:
                trend, nxt, max_low = 0, 1, lo_p[j]
        if trend != old:
            arrow[j] = 1 if trend == 0 else -1
    return arrow


def _htr01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=6)                 # his 5-minute chart (A: the plan's default timeframe); six sessions warm up
    if int((b.off < 0).sum()) < HTR01_WARM:
        return
    arrow = _htr01_arrows(b)                           # blue / red HalfTrend arrow (02:48, 04:10)
    hull = _htr01_hull(b.c)                            # the Hull Suite line (02:48)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # first closed candle to 15:00, 3 trades a day (A)
            break
        if d <= busy or arrow[j] == 0 or not np.isfinite(hull[j]):   # one position at a time (A)
            continue
        side, c, hl = int(arrow[j]), float(b.c[j]), float(hull[j])
        if side * (c - hl) <= 0:                       # price above the line for a buy, below it for a sell (02:48, 04:10); no retry (A)
            continue
        risk = side * (c - hl)                         # stop at the Hull line (02:48, 04:57); the entry close is beyond it
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, hl, c + side * 2 * risk)   # target 2x the stop distance (02:48, 04:57); else 15:14 (A)
        k = _atm_leg(ctx_, picks, "HTR-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


htr01, htr01_x = _place2("HTR-01")


# ── KML-04 Kamlainstitute: a big candle through the 9 EMA, a second candle clear of it closing beyond the first: buy the ATM option, stop on the premium chart, out after 8 minutes ──
META_KML04 = dict(sid="KML-04", name="9 EMA on NIFTY 5 minutes: a big candle crossing the EMA after a non-flat run, then a second candle that does not touch it and closes beyond the first: "
                  "buy the ATM option; stop the crossing candle's low on the premium, out after 8 minutes",
                  chan="Kamlainstitute", video="n8jPxqK2du0", tfs=(1,), limits="L3", origin="completed")

KML04_HOLD = 8                           # held 8 minutes: the first of '8 to 9' (06:46; A)
KML04_FLOOR = 0.10                       # a stop under 10% of the premium away is made 10% (A: the plan's sizing floor)


def _kml04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (08:03); earlier sessions for the EMA, ATR and the average body (A)
    if int((b.off < 0).sum()) < 20:
        return
    e9 = I.ema(b.c, 9)                                 # the 9 EMA (08:03)
    atr = _atr14(b)
    big = _big(b.o, b.h, b.l, b.c)                     # a big candle: body >= 2x the average of the previous 10 and >= 60% of its range (06:11; A)
    ist = _ist_min(day)
    t = np.asarray(day.t, np.int64)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if trades >= 3 or int(ist[d]) >= B2_LAST_ENTRY:    # 3 trades a day, signal closes to 15:00 (A)
            break
        if n < 1:
            continue
        if int(b.start[j]) + 5 < T(9, 30) or d <= busy:    # signal closes from 09:30 (A); one position at a time (A)
            continue
        jb = bars[n - 1][0]                            # the big candle B, the candle just before this second candle S
        if int(b.start[jb]) + 5 != int(b.start[j]) or not big[jb] or not np.isfinite(e9[jb]):
            continue
        o, c = float(b.o[jb]), float(b.c[jb])
        side = 1 if (o <= e9[jb] and c > e9[jb]) else -1 if (o >= e9[jb] and c < e9[jb]) else 0     # it crosses the EMA and closes beyond it (06:11; A)
        if not side:
            continue
        if _slope(e9, atr, jb - 1) == 0:               # a flat EMA: no trade (06:06; A: under 0.25 x ATR over the 5 candles before B)
            continue
        # the second candle does not touch the EMA (06:20) and closes beyond the big candle's end (A)
        if side > 0 and not (float(b.l[j]) > e9[j] and float(b.c[j]) > float(b.h[jb])):
            continue
        if side < 0 and not (float(b.h[j]) < e9[j] and float(b.c[j]) < float(b.l[jb])):
            continue
        k = _key(day, _atm(day, d), "C" if side > 0 else "P")      # the current weekly ATM call / put at the decision (A)
        if k is None or d + 1 >= len(t):
            continue
        in_b = np.flatnonzero((ist >= int(b.start[jb])) & (ist < int(b.start[jb]) + 5))    # the crossing candle's five minutes
        lows = [bid(day, k, int(x)) for x in in_b]
        lows = [x for x in lows if np.isfinite(x)]
        f = d + 1                                      # the fill minute
        a = ask(day, k, f)
        if not np.isfinite(a):
            a = ask(day, k, d)
        px = mid(day, k, d)
        if not lows or not (np.isfinite(a) and a > 0 and np.isfinite(px)):
            continue
        lvl = min(min(lows), a * (1 - KML04_FLOOR))    # the premium stop: the low of the option's own candle over B's minutes (08:55; A: the bid), at least 10% away (A)
        if last is not None and d == busy + 1 and k == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_s = next((x for x in range(f + 1, len(t)) if np.isfinite(bid(day, k, x)) and bid(day, k, x) <= lvl), None)    # a recorded bid at or under it sells (A)
        x_t = next((x for x in range(f, len(t)) if int(t[x]) >= int(t[f]) + (KML04_HOLD - 1) * 60), None)               # sold 8 minutes after the buy (06:46; A)
        outs = [x for x in (x_s, x_t) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14
        kk = _leg_key(ctx_, picks, "KML-04", day, k, d, i_out, 2 * (a - lvl), stop_dist=float(px - lvl))
        if kk is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


kml04, kml04_x = _place2("KML-04")


# ── KSA-01 Kunal Saraogi: three bulbs - the biggest-OI strike and a 5-minute resistance broken, then the ATM option's volume; stop 25%, target 50% of the premium ──
META_KSA01 = dict(sid="KSA-01", name="Three bulbs: NIFTY 5-minute close beyond the biggest-OI strike and beyond a 5-minute resistance, then the ATM option's "
                  "volume at least the previous five candles' maximum buys it; stop 25%, target 50% of the premium",
                  chan="Kunal Saraogi", video="xjRAvTc8RIs", tfs=(1,), limits="L3", origin="moved+completed")

KSA01_STOP = 0.25                        # stop 25% of the call's price (12:10)
KSA01_TGT = 0.50                         # target 50% above it (12:10)


def _ksa01_end(day, k, i_in):
    """The snapshot at which the premium stop (mid at 0.75 x the fill) or the target (bid at 1.5 x the fill) first ends the
    position decided at i_in (the fill is the next minute's ask); None: neither."""
    if i_in + 1 >= len(day.t):
        return None
    fill = ask(day, k, i_in + 1)
    if not (np.isfinite(fill) and fill > 0):
        fill = ask(day, k, i_in)
    if not (np.isfinite(fill) and fill > 0):
        return None
    for x in range(i_in + 2, len(day.t)):
        mm, bb = mid(day, k, x), bid(day, k, x)
        if np.isfinite(mm) and mm <= fill * (1 - KSA01_STOP):
            return x
        if np.isfinite(bb) and bb >= fill * (1 + KSA01_TGT):
            return x
    return None


def _ksa01_barrier(day, cp):
    """The strike with the largest open interest of its side at the day's first chain record: calls at or above the ATM, puts at or below it."""
    a = _atm(day, 0)
    best, bv = None, -1.0
    for key in sorted(day.q):
        if key[0] != day.exp[0] or key[2] != cp or (cp == "C" and key[1] < a) or (cp == "P" and key[1] > a):
            continue
        v = _oi(day, key, 0)
        if np.isfinite(v) and v > bv:
            best, bv = key[1], v
    return best


def _ksa01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or not np.isfinite(day.spot[0]):
        return
    cb, pb = _ksa01_barrier(day, "C"), _ksa01_barrier(day, "P")   # the option barriers, read once at 09:15 (02:32; A)
    prev = _prev_hlc(days, di)
    orb = _orb(day, 15)
    o, h, l, c, dec, start = _ibars(day, 5)            # the 5-minute chart (05:26)
    ist = _ist_min(day)
    if cb is None or pb is None or not len(c) or int(start[0]) != T(9, 15):
        return
    lit1, lit2 = {1: False, -1: False}, {1: False, -1: False}    # a lit bulb stays lit for the day (05:51; A)
    pcache = {}
    trades, busy, last = 0, -1, None
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # candles closing to 15:00, 3 trades a day (A)
            break
        if c[j] > cb:
            lit1[1] = True                             # bulb 1: a close beyond the biggest-OI strike (02:32, 11:18; A)
        if c[j] < pb:
            lit1[-1] = True
        if int(start[j]) < T(9, 30):
            continue
        lv = (list(prev[:2]) if prev is not None else []) + ([orb[0], orb[1]] if orb is not None else [])   # the plan's levels (05:26; A)
        if any(o[j] <= x < c[j] for x in lv):
            lit2[1] = True                             # bulb 2: a candle that opens at or under a resistance and closes above it (05:26; A)
        if any(o[j] >= x > c[j] for x in lv):
            lit2[-1] = True
        if d <= busy:                                  # one position at a time (A)
            continue
        ok = {}
        for sd in (1, -1):
            if not (lit1[sd] and lit2[sd]):
                continue
            cp = "C" if sd > 0 else "P"
            key = _key(day, _atm(day, d), cp)          # the ATM option at the candle's close (A)
            if key is None:
                continue
            if key not in pcache:
                pcache[key] = _pbars(day, key, 5)
            ob, hb, lb, cb_, db, sb, vb = pcache[key]
            kk = np.flatnonzero(sb == start[j])
            if not len(kk) or int(kk[0]) < 5 or int(db[kk[0]]) < 0:
                continue
            kk = int(kk[0])
            if not np.array_equal(sb[kk - 5:kk], start[j] - 5 * np.arange(5, 0, -1)):
                continue                               # the previous five candles of the option, today, without a gap (A)
            if vb[kk] >= vb[kk - 5:kk].max():          # bulb 3: the volume at least the largest of the previous five candles (09:34)
                ok[sd] = key
        if len(ok) != 1:                               # both sides on one candle: no trade (A)
            continue
        sd, key = next(iter(ok.items()))
        if last is not None and d == busy + 1 and key == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        k_ = _atm_leg(ctx_, picks, "KSA-01", day, d, sd, None, 0.0, stop_frac=KSA01_STOP, target_frac=KSA01_TGT)   # buy it at once (12:04); stop 25%, target 50% (12:10)
        if k_ is None:
            continue
        trades += 1
        e = _ksa01_end(day, k_, d)
        busy, last = (e if e is not None else len(day.t)), k_


ksa01, ksa01_x = _place3("KSA-01")


# ── LMM-01 Learning Markets With Manish: cluster break (5-minute EMA 50, opening high, 15-minute EMA 20) buys the ATM call ──
META_LMM01 = dict(sid="LMM-01", name="Cluster break on NIFTY 5 minutes: a close above the 50 EMA and the 09:15-09:30 high while the 15-minute 20 EMA "
                  "has been broken buys the ATM call; stop the entry candle's low (body if 40 points+), 2R, cost at +1R, trail under previous low",
                  chan="Learning Markets With Manish", video="ucTHmo3rsm4", tfs=(1,), limits="L3", origin="completed")

LMM01_WARM5, LMM01_WARM15 = 50, 20       # earlier candles for the 5-minute EMA 50 and the 15-minute EMA 20 (A)
LMM01_BIG = 40.0                         # a candle of 40 points or more: its body, not its wick (17:24)


def _lmm01_exit(day, b, bars, n, s_in, stop0, R):
    """First NIFTY print at the stop or at the target (2R above the entry close); once a print is 1R above the entry the
    stop is the entry (18:58); after that each closed 5-minute candle lifts it to that candle's low if higher (19:27)."""
    stop, be, tgt = float(stop0), False, s_in + 2 * R
    pos = {int(d): int(j) for j, d in bars[n + 1:]}
    for i in range(bars[n][1] + 1, len(day.t)):
        s = float(day.spot[i])
        if np.isfinite(s):
            if s - stop <= 0 or s >= tgt:
                return i
            if not be and s - s_in >= R:
                be, stop = True, max(stop, s_in)
        if be and i in pos:
            stop = max(stop, float(b.l[pos[i]]))
    return None


def _lmm01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # his 5-minute chart (00:11:35)
    q = _series(days, di, 15, n_prev=4)                # and the 15-minute chart (00:11:35)
    if int((b.off < 0).sum()) < LMM01_WARM5 or int((q.off < 0).sum()) < LMM01_WARM15:
        return
    e50 = I.ema(b.c, 50)                               # the 50 EMA on 5 minutes (00:13:21)
    e20 = I.ema(q.c, 20)                               # the 15-minute 20 EMA (00:13:21)
    o15, h15, l15, c15, dec15, st15 = _ibars(day, 15)
    if not len(c15) or int(st15[0]) != T(9, 15) or int(dec15[0]) < 0:
        return
    h0, d0 = float(h15[0]), int(dec15[0])              # the day's opening high: 09:15-09:30 high, known at its close (A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    q_today = _closed_today(q)
    jq, nq = int(np.flatnonzero(q.off < 0)[-1]), 0     # latest completed 15-minute candle: the previous session's last, then today's
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        while nq < len(q_today) and q_today[nq][1] <= d:   # only 15-minute candles closed at this decision
            jq, nq = q_today[nq][0], nq + 1
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d < d0 or d <= busy or j < 1 or not (np.isfinite(e50[j]) and np.isfinite(e20[jq])):   # from 09:30 (A); one at a time (A)
            continue
        c = float(b.c[j])
        up = lambda k: float(b.c[k]) > e50[k] and float(b.c[k]) > h0       # a close above the 50 EMA and the opening high (13:21, 13:54)
        if not up(j) or up(j - 1):                     # the close that breaks it, not the first touch (12:45, 14:53)
            continue
        if not float(q.c[jq]) > e20[jq]:               # the 15-minute 20 EMA broken as well (14:11)
            continue
        lo = float(b.l[j])                             # stop: the entry candle's low (17:09) ...
        if float(b.h[j]) - lo >= LMM01_BIG:            # ... for a candle of 40 points or more, its body (17:24)
            lo = min(float(b.o[j]), c)
        risk = c - lo
        if not risk > 0:                               # the stop not under the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _lmm01_exit(day, b, bars, n, c, lo, risk)       # 2R target (18:04), cost at +1R, previous-low trail; else 15:14 (A)
        k = _atm_leg(ctx_, picks, "LMM-01", day, d, 1, i_out, risk)   # the current weekly ATM call (A); entry on that closing (14:53)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


lmm01, lmm01_x = _place2("LMM-01")


# ── MAM-01 The Manager Midhun: the call and put priced Rs 150-170 before 09:30; after 09:30 the first to rise above Rs 185 is bought; stop 25 premium points, target 25 ──
META_MAM01 = dict(sid="MAM-01", name="Blind premium band (Nifty): the call and put priced Rs 150-170 before 09:30; after 09:30 the first to rise above Rs 185 is bought; stop 25 premium points, "
                  "target 25 (bought leg only)",
                  chan="The Manager Midhun", video="QZXZ5FwIFf4", tfs=(1,), limits="L3", origin="completed")

MAM01_LO, MAM01_HI, MAM01_MID = 150.0, 170.0, 160.0    # the band the watch list is picked in (07:09); the nearest to 160 if several (A)
MAM01_BREAK = 185.0                      # 'above 185' (11:00; A: the first of '180 to 185')
MAM01_PTS = 25.0                         # stop and target 25 premium points (15:05, 15:17; A: the first of '25 or 30')


def _mam01_ctx(ctx_, picks, days, di):
    day = days[di]
    i25 = _idx(day, T(9, 25))                          # just before 09:30 the watch list is made (07:09; A: the 09:25 print)
    i30 = _idx(day, T(9, 30))                          # nothing is bought before 09:30 (11:36)
    if i25 < 0 or i30 < 0 or not day.exp:
        return
    ist = _ist_min(day)
    watch = []
    for cp in ("C", "P"):                              # the one call and the one put priced 150-170, the nearest 160 if several (A)
        best, bd = None, 1e9
        for key in day.q:
            if key[0] != day.exp[0] or key[2] != cp:
                continue
            m = mid(day, key, i25)
            if np.isfinite(m) and MAM01_LO <= m <= MAM01_HI and abs(m - MAM01_MID) < bd:
                best, bd = key, abs(m - MAM01_MID)
        if best is not None:
            watch.append(best)
    ev = []                                            # (snapshot, 0 call / 1 put, contract): the first print above 185 after one at or under it (11:00; A)
    for key in watch:
        mids = _mids(day, key)
        prev = float("nan")
        for i in range(0, len(day.t)):
            m = float(mids[i])
            if not np.isfinite(m):
                continue
            if i >= i30 and int(ist[i]) < B2_LAST_ENTRY and np.isfinite(prev) and m > MAM01_BREAK and prev <= MAM01_BREAK:
                ev.append((i, 0 if key[2] == "C" else 1, key))
            prev = m
    ev.sort(key=lambda e: (e[0], e[1]))                # the first to cross; a call and a put in one minute: the call (A)
    trades, busy, last = 0, -1, None
    for i, _cp, key in ev:
        if trades >= 3:                                # 3 trades a day (A)
            break
        if i <= busy:                                  # one position at a time (A)
            continue
        if last is not None and i == busy + 1 and key == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        f = i + 1                                      # the fill minute: the next recorded ask
        if f >= len(day.t):
            continue
        a = ask(day, key, f)
        if not (np.isfinite(a) and a > 0):
            a = ask(day, key, i)
        px = mid(day, key, i)
        if not (np.isfinite(a) and a > 0 and np.isfinite(px)):
            continue
        stop, tgt = a - MAM01_PTS, a + MAM01_PTS       # stop 25 points under the fill, target 25 over it (15:05, 15:17)
        if not px - stop > 0:                          # the fill gapped 25 points over the decision print: the stop would sit above the price, no trade (A)
            continue
        i_out = None
        for x in range(f + 1, len(day.t)):             # each minute's bid: at or under the stop, or at or over the target, sells (A)
            bx = bid(day, key, x)
            if np.isfinite(bx) and (bx <= stop or bx >= tgt):
                i_out = x
                break
        kk = _leg_key(ctx_, picks, "MAM-01", day, key, i, i_out, 2 * MAM01_PTS, stop_dist=float(px - stop))
        if kk is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), key


mam01, mam01_x = _place2("MAM-01")


# ── MWM-06 Markets With Mack: stop-hunt reversal at the previous day's high / low on 15 minutes, stop the entry candle's other end, 1:5 ──
META_MWM06 = dict(sid="MWM-06", name="Stop-hunt reversal at the previous day's high/low on 15 minutes: after a candle through it, a reversal candle "
                  "within the next 3 candles, then a close beyond that candle's far end enters; stop the entry candle's other end, target 1:5",
                  chan="Markets With Mack", video="6UhUgFdtiaM", tfs=(1,), limits="L3", origin="moved+completed")

MWM06_RR = 5.0                           # held to 1:5 of the stop (32:07)


def _mwm06_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # the levels: the previous session's high and low (A: no week / 4-hour levels)
    if prev is None:
        return
    ph, pl = float(prev[0]), float(prev[1])
    o, h, l, c, dec, start = _ibars(day, 15)           # his entry chart: 15 minutes (17:19)
    ist = _ist_min(day)
    bars = [(j, int(dec[j])) for j in range(len(c)) if int(dec[j]) >= 0]    # today's closed candles only
    nb = len(bars)
    cands = {}                                         # entry candle position -> (side, reversal candle j, entry-defining data)
    for side in (-1, 1):
        lvl = ph if side < 0 else pl
        for n0 in range(nb):                           # B: a candle trading beyond the level (A)
            jb = bars[n0][0]
            if not (side < 0 and h[jb] > lvl or side > 0 and l[jb] < lvl):
                continue
            r = None                                   # the reversal candle: within the next 3 candles (20:27, 26:40)
            for n1 in range(n0 + 1, min(n0 + 3, nb - 1) + 1):
                jr = bars[n1][0]
                if side < 0 and c[jr] < o[jr] and c[jr] < lvl or side > 0 and c[jr] > o[jr] and c[jr] > lvl:   # red (green), back inside (A)
                    r = n1
                    break
            if r is None:                              # no reversal candle in the three: no trade (26:40)
                continue
            jr = bars[r][0]
            for n2 in range(r + 1, nb):                # entry: a close beyond the reversal candle's far end (28:11, 21:17)
                je = bars[n2][0]
                if side < 0 and c[je] > h[jb] or side > 0 and c[je] < l[jb]:
                    break                              # a close beyond the break candle's extreme first: cancelled (A)
                if side < 0 and c[je] < l[jr] or side > 0 and c[je] > h[jr]:
                    cands.setdefault(n2, side)         # the earliest break candle's setup wins a tie (A)
                    break
    trades, busy, last = 0, -1, None
    for n in sorted(cands):
        j, d = bars[n]
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        side = cands[n]
        cl = float(c[j])
        stop = float(h[j]) if side < 0 else float(l[j])    # the entry candle's other end: above its high for a short (32:07)
        risk = side * (cl - stop)
        if not risk > 0:                               # a stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, cl + side * MWM06_RR * risk)   # held to 1:5 of the stop (32:07); else 15:14 (A)
        k = _atm_leg(ctx_, picks, "MWM-06", day, d, side, i_out, risk)   # the current weekly ATM put / call (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


mwm06, mwm06_x = _place2("MWM-06")


# ── NMN-01 Nitin Murarka: a pullback to 61% of the option's own up-leg and a green candle there buys it; stop the swing low or 20%, half at +25%, the rest at cost, out after an hour without it ──
META_NMN01 = dict(sid="NMN-01", name="61% retracement bounce on the option's own 5-minute chart: the ATM call (put) falls back to 61% of its last up-leg and a green candle closes over that level, on NIFTY's trend side; stop the swing low or 20%, half at +25%, the rest at cost, out after 60 minutes without it",
                  chan="Nitin Murarka Nifty ke Nishanebaaz", video="uVy1w9CdXvw", tfs=(1,), limits="L3", origin="completed")

NMN01_FIB = 0.61                        # entry at the 61% retracement of the option's own move (07:03, 07:45)
NMN01_STOP = 0.20                       # at most Rs 20 of risk on a Rs 100 option (13:29)
NMN01_TGT = 0.25                        # first target 25% of the buying price (23:23)
NMN01_TIME = 60                         # no movement in an hour: out (12:49; A: the first value he states)
NMN01_GAP, NMN01_AFTER = 100.0, T(11, 0)   # a gap of 100 points or more: no trade before 11:00 (35:45, 36:25; A: his first values)


class _nmn01_N:                          # the option's own candles as the head's _frac_list wants them (.h, .l)
    pass


def _nmn01_gap(days, di):
    """Today's first NIFTY print less the previous session's last one (both known at the open); 0 when one is missing."""
    if di < 1:
        return 0.0
    p, t = np.asarray(days[di - 1].spot, float), np.asarray(days[di].spot, float)
    p, t = p[np.isfinite(p)], t[np.isfinite(t)]
    return float(t[0] - p[-1]) if len(p) and len(t) else 0.0


def _nmn01_next(day, key, ist, i, f):
    """The row an order decided at snapshot i fills: the contract's next quote (f = ask or bid) in a later minute (None: none yet)."""
    return next((y for y in range(i + 1, len(day.t)) if np.isfinite(f(day, key, y)) and int(ist[y]) > int(ist[i])), None)


def _nmn01_exit(day, key, ist, x, E, stop):
    """(i_half, i_out) on the option's own prints after the fill at row x: half at +25%, then the rest's stop at the price
    paid; before that the stop, or an hour without the first target."""
    m, half = _mids(day, key), None
    for y in range(x + 1, len(day.t)):
        s = float(m[y])
        if np.isfinite(s):
            if s <= (stop if half is None else E):      # the stop (13:29, 14:13); after the booking the price paid (24:48)
                return half, y
            if half is None and s >= E * (1 + NMN01_TGT):
                half = y                                # the first half is booked at the first target (23:23, 24:48)
                continue
        if half is None and int(ist[y]) >= int(ist[x]) + NMN01_TIME:
            return None, y                              # the time stop (12:49)
    return half, None


def _nmn01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not len(day.t) or not day.exp:
        return
    b = _series(days, di, 5, n_prev=3)                  # NIFTY's 5-minute candles for the side (A)
    if int((b.off < 0).sum()) < 50:
        return
    ist = _ist_min(day)
    trend = _trend50(b.c)                               # the index's structure gives the side (18:34, 19:14; A: above / below its 50 EMA)
    exp_i = 1 if day.exp[0] == day.date else 0          # on expiry day the next week's options (35:05)
    if exp_i and len(day.exp) < 2:
        return
    first = NMN01_AFTER if di >= 1 and abs(_nmn01_gap(days, di)) >= NMN01_GAP else T(9, 15)   # a big gap: wait (35:45, 36:25)
    charts = {}

    def chart(key):
        if key not in charts:
            o, h, l, c, dec, start, _v = _pbars(day, key, 5)   # the option's own 5-minute candles of today (07:45; A: 5 minutes)
            ns = _nmn01_N()
            ns.h, ns.l = h, l
            charts[key] = (o, h, l, c, dec, {int(s): q for q, s in enumerate(start)}, ns)
        return charts[key]

    trades, busy, used, free = 0, -1, set(), {}
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:        # entries to 15:00, 3 a day (A)
            break
        if int(ist[d]) < first or d <= busy or int(trend[j]) == 0:   # one position at a time (A)
            continue
        side = int(trend[j])
        key = _key(day, _atm(day, d), "C" if side > 0 else "P", exp_i)   # the ATM call (put) at that minute (A)
        if key is None or d <= free.get(key, -1):
            continue
        o, h, l, c, dec, at, ns = chart(key)
        q = at.get(int(b.start[j]))                            # the option's candle of the same five minutes
        if q is None or not 0 <= int(dec[q]) <= d:
            continue
        highs = _frac_list(ns, q, True)
        if not highs:
            continue
        qh, H = highs[0]                                       # the up-leg: from the last confirmed 5-bar fractal low before the
        base = [p for x, p in _frac_list(ns, q, False) if x < qh]   # last confirmed fractal high, up to that high (07:03; A)
        if not base or not H > base[0] or (key, qh) in used:   # each up-leg is bought once (A)
            continue
        L = base[0]
        lvl = H - NMN01_FIB * (H - L)                          # its 61% retracement (07:03, 07:45)
        if float(np.min(c[qh + 1:q + 1])) < L:                 # a close under the leg's low ends it (A)
            continue
        if not (l[q] <= lvl < c[q] and c[q] > o[q]):           # back at the level and a green candle closes over it: the bounce (08:27)
            continue
        a = float(ask(day, key, d))
        if not (np.isfinite(a) and a > 0):
            continue
        lows = [p for _x, p in _frac_list(ns, q, False) if p < a]
        swing = lows[0] if lows else float(np.min(l[max(0, q - 4):q + 1]))   # the previous low on the chart (12:49; A)
        near = max(swing, a * (1 - NMN01_STOP)) if swing < a else a * (1 - NMN01_STOP)
        size = min(max((a - near) / a, MIN_RISK_FRAC), 1.0)    # sized on the stop as it stands at the decision (A)
        x = _nmn01_next(day, key, ist, d, ask)                 # bought at the next recorded ask
        if x is None:                                          # not filled yet: decided now, the exits follow once it is
            _leg(ctx_, picks, "NMN-01", day, key, day.t[d], None, frac=0.5, risk_frac=size)
            return
        E = float(ask(day, key, x))                            # the chart's stop when it is near, never more than 20% under the
        stop = max(swing, E * (1 - NMN01_STOP)) if swing < E else E * (1 - NMN01_STOP)   # price paid (13:29, 14:13)
        i_half, i_out = _nmn01_exit(day, key, ist, x, E, stop)
        _leg(ctx_, picks, "NMN-01", day, key, day.t[d], None if i_out is None else day.t[i_out], frac=0.5,
             risk_frac=size, **({} if i_half is None else {"t_half": int(day.t[i_half])}))
        trades += 1
        used.add((key, qh))
        busy = i_out if i_out is not None else len(day.t)
        if i_out is not None:                                  # the desk cannot buy back a contract before its sale has filled
            z = _nmn01_next(day, key, ist, i_out, bid)
            free[key] = len(day.t) if z is None else z


nmn01, nmn01_x = _place3("NMN-01", partial_be=False)


# ── NTP-01 Nifty Trading by Prabhat Sir G: 5-minute counter-candle with a Heikin Ashi check, stop its low (high), opposite candle / doji exit ──
META_NTP01 = dict(sid="NTP-01", name="5-minute counter-candle with Heikin Ashi check: after a run, a green (red) candle with a body whose close is above "
                  "(below) the Heikin Ashi close enters; stop its low (high); exit on an opposite-colour candle or a doji",
                  chan="Nifty Trading by Prabhat Sir G", video="9jxvYKoZyxk", tfs=(1,), limits="L3", origin="completed")


def _ntp01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # his 5-minute chart, candlestick and Heikin Ashi side by side (04:07)
    ho, hc = I.heikin_ashi(b)                          # the Heikin Ashi close (O+H+L+C)/4 of the same candle (07:58; A)
    atr = _atr14(b)                                    # the run is measured in ATR (A)
    dj = _doji(b.o, b.h, b.l, b.c)                     # a doji is not a signal candle (13:36) and is an exit (20:00)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < 11 or dj[j]:               # one position at a time (A); the signal candle must have a body (13:36)
            continue
        o, c = float(b.o[j]), float(b.c[j])
        if c > o and c > hc[j] and b.c[j - 1] < b.o[j - 1] and _moved(b, atr, j - 1, -1):
            side = 1                                   # a green candle, close above the Heikin Ashi close (07:58), after red candles / a fall (06:03; A)
        elif c < o and c < hc[j] and b.c[j - 1] > b.o[j - 1] and _moved(b, atr, j - 1, 1):
            side = -1                                  # the mirror (13:30, 06:03; A)
        else:
            continue
        stop = float(b.l[j]) if side > 0 else float(b.h[j])    # the signal candle's low (high) (15:59)
        risk = side * (c - stop)
        if not risk > 0:                               # a stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_c = None                                     # sold at the close of the first later candle of the opposite colour or a doji (17:05, 20:00)
        for j2, d2 in bars[n + 1:]:
            if dj[j2] or side * (float(b.c[j2]) - float(b.o[j2])) < 0:
                x_c = d2
                break
        x_s = _spot_exit(day, d, side, stop, None, None, x_c)   # a NIFTY print at the stop sells (15:59), only up to that exit
        i_out = x_s if x_s is not None else x_c        # the earlier of the two; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "NTP-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


ntp01, ntp01_x = _place2("NTP-01")


# ── NTP-02 Nifty Trading by Prabhat Sir G: the first 15-minute candle at 9:30, open = high (red) buys the put, open = low (green) the call, stop its other end, 1:1 ──
META_NTP02 = dict(sid="NTP-02", name="First 15-minute candle at 9:30: red with open = high buys the ATM put, green with open = low the call; stop the candle's "
                  "other end, target 1:1; no gap needed, volume check dropped",
                  chan="Nifty Trading by Prabhat Sir G", video="fWFsQbDdg0Y", tfs=(1,), limits="L3", origin="moved+completed")


def _ntp02_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 15)           # the first 15-minute candle, 9:15 to 9:30 (01:11)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0 or not np.isfinite(day.spot[0]):
        return
    d = int(dec[0])                                    # decided at its last print (09:29), the entry at once (13:06; A: the next recorded ask)
    O, H, L, C = float(o[0]), float(h[0]), float(l[0]), float(c[0])
    tol = TOL * O                                      # "open = low / high": no wick beyond 0.05% of the open (03:19, 03:57; A)
    if C > O and (O - L) <= tol:
        side = 1                                       # green, open = low: bullish, the call (01:43, 03:57)
    elif C < O and (H - O) <= tol:
        side = -1                                      # red, open = high: bearish, the put (01:43, 03:57)
    else:
        return
    s_in = float(day.spot[d])
    stop = L if side > 0 else H                        # the candle's other end (13:34; A: not halved on a big candle)
    risk = side * (s_in - stop)
    if not risk > 0:
        return
    i_out = _spot_exit(day, d, side, stop, s_in + side * risk)   # target 1:1 of the stop distance (14:26); else the desk's 15:14 (A)
    _atm_leg(ctx_, picks, "NTP-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A); one trade a day


ntp02, ntp02_x = _place2("NTP-02")


# ── P2D-03 Profit2day: 30-minute Heikin Ashi engulfing plus two full-body normal candles breaking in the same direction ─────
META_P2D03 = dict(sid="P2D-03", name="30-minute Heikin Ashi engulfing plus two full-body normal candles each breaking the prior one in the same direction "
                  "buys the ATM put (call); stop the signal candle's other end, target 1:2",
                  chan="Profit2day", video="wEufeqGessM", tfs=(1,), limits="L3", origin="moved+completed")

P2D03_LAST = T(14, 15)                   # the last signal candle starts 14:15 and closes 14:45 (A)
P2D03_BODY = 0.6                         # 'full body': body at least 60% of the range (A)
P2D03_MAX = 2                            # at most 2 trades a day (A)


def _p2d03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 30, n_prev=2)                # the chart frame is always 30 minutes (06:38)
    ho, hh, hl, hc = I.ha_ohlc(b)                      # Heikin Ashi candles: close (O+H+L+C)/4, open (previous open + close) / 2 (02:19; A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(b.start[j]) > P2D03_LAST or trades >= P2D03_MAX:   # signal candles close to 14:45; 2 trades a day (A)
            break
        if n < 1:                                      # both candles of the pair are today's: the first signal closes at 10:15 (A)
            continue
        if d <= busy:                                  # one position at a time (A)
            continue
        p = j - 1                                      # the first candle of the pair (03:12)
        o0, c0, o1, c1 = float(b.o[p]), float(b.c[p]), float(b.o[j]), float(b.c[j])
        rg0, rg1 = max(float(b.h[p] - b.l[p]), 1e-9), max(float(b.h[j] - b.l[j]), 1e-9)
        full = abs(c0 - o0) >= P2D03_BODY * rg0 and abs(c1 - o1) >= P2D03_BODY * rg1   # both full-body candles (03:12; A)
        if not full:
            continue
        eb = lambda q, k: (hc[q] < ho[q] and hc[q - 1] > ho[q - 1] and hh[q] >= hh[q - 1] and hl[q] <= hl[q - 1]) if k < 0 else \
            (hc[q] > ho[q] and hc[q - 1] < ho[q - 1] and hh[q] >= hh[q - 1] and hl[q] <= hl[q - 1])   # the HA engulfing at candle q (its whole range covers the previous HA candle's; a body cannot, A)
        if (c0 < o0 and c1 < o1 and c1 < float(b.l[p])                    # two red candles, the second closing under the first's low (09:09)
                and eb(j, -1)):                    # a green Heikin Ashi candle covered by a red one, on this same candle (02:19; A)
            side = -1                                  # the market falls: the put (14:21)
        elif (c0 > o0 and c1 > o1 and c1 > float(b.h[p])                  # two green candles, the second closing over the first's high (03:12)
              and eb(j, 1)):                     # a red Heikin Ashi candle eaten by a green one, on this same candle (02:57; A)
            side = 1                                   # the market rises: the call (14:21)
        else:
            continue
        stop = float(b.l[j]) if side > 0 else float(b.h[j])    # the signal candle's other end (A)
        risk = side * (c1 - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c1 + side * 2 * risk)    # target 1:2 (A: his Fibonacci targets are by eye); else 15:14
        k = _atm_leg(ctx_, picks, "P2D-03", day, d, side, i_out, risk)   # the current weekly ATM put / call (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


p2d03, p2d03_x = _place2("P2D-03")


# ── P2D-04 Profit2day: expiry-day zero-to-hero - the nearest OTM call and put bought together at 10 or less, a side sold at 27, the other left to 15:00 ──
META_P2D04 = dict(sid="P2D-04", name="Expiry-day zero-to-hero: between 12:30 and 14:15 buy the nearest OTM call and put together once both premiums are 10 or less; "
                  "sell the side that reaches 27, leave the other open, all out at 15:00",
                  chan="Profit2day", video="GFS5bRiJp_E", tfs=(1,), limits="L3", origin="creator")

P2D04_BUY = 10.0                         # both premiums under 10 (03:35; A: 10 or less)
P2D04_SELL = 27.0                        # the target of 27 on each side (06:46)


def _p2d04_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] != day.date:          # the weekly expiry day only (02:01)
        return
    ist = _ist_min(day)
    i15 = _idx(day, T(15, 0))                          # everything is closed by 3 PM (02:38); not yet known when that minute is not recorded
    for x in range(len(day.t) - 2):
        if int(ist[x]) < T(12, 30):                    # trades between 12:30 and 14:15 (03:46)
            continue
        if int(ist[x]) > T(14, 15):
            return
        s = float(day.spot[x])
        if not np.isfinite(s):
            continue
        up = (int(s // OPT_STEP) + 1) * OPT_STEP       # the call at the nearest strike above the spot (18:27; A: strictly above)
        dn = (-int(-s // OPT_STEP) - 1) * OPT_STEP     # the put at the nearest strike below it (strictly below)
        kc, kp = _key(day, up, "C"), _key(day, dn, "P")
        if kc is None or kp is None:
            continue
        a, b_ = ask(day, kc, x), ask(day, kp, x)
        if not (np.isfinite(a) and np.isfinite(b_) and 0 < a <= P2D04_BUY and 0 < b_ <= P2D04_BUY):   # both premiums at 10 or less (03:35)
            continue
        for k in (kc, kp):                             # both bought at the same moment, one lot each (01:58, 13:30)
            y_t = next((y for y in range(x + 2, len(day.t)) if np.isfinite(bid(day, k, y)) and bid(day, k, y) >= P2D04_SELL), None)   # sold once its bid reaches 27 (06:46)
            outs = [z for z in (y_t, i15 if i15 >= 0 else None) if z is not None]
            t_out = None if not outs else day.t[min(outs)]       # the other leg stays open (07:25) to 15:00 (02:38)
            _leg(ctx_, picks, "P2D-04", day, k, day.t[x], t_out, frac=1.0, risk_frac=1.0)   # no stop: the whole premium is the risk (04:24)
        return                                         # one pair a day (A)


p2d04, p2d04_x = _place2("P2D-04")


# ── PLE-01 Price Lesson: EMA 9 / 20 pullback with price-action agreement on NIFTY 5 minutes, half out at 1:2, the rest until a close under EMA 20 ──
META_PLE01 = dict(sid="PLE-01", name="EMA 9 / 20 pullback with price-action agreement on NIFTY 5 minutes: price above both EMAs, a bullish candle touching "
                  "them, then a break of its high buys the call (mirror: put); stop its low, half out at 1:2, rest until a close under EMA 20",
                  chan="Price Lesson हिंदी", video="Ekdc3QsUZVU", tfs=(1,), limits="L3", origin="completed")

PLE01_WARM = 20                          # earlier candles for the EMA 20 (A)


def _ple01_events(b):
    """+1 / -1 at each bar whose close is above the newest fractal high (below the newest fractal low) confirmed before it, else 0."""
    ev = np.zeros(len(b.c), int)
    for k in range(1, len(b.c)):
        hi, lo = _frac_list(b, k - 1, True)[:1], _frac_list(b, k - 1, False)[:1]
        if hi and float(b.c[k]) > hi[0][1]:
            ev[k] = 1
        elif lo and float(b.c[k]) < lo[0][1]:
            ev[k] = -1
    return ev


def _ple01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A: the plan's default); the EMAs run through earlier sessions
    if int((b.off < 0).sum()) < PLE01_WARM:
        return
    e9, e20 = I.ema(b.c, 9), I.ema(b.c, 20)            # EMA 9 and EMA 20 (02:07)
    ev = _ple01_events(b)                              # price action: the last close beyond a confirmed fractal (09:04; A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # signal candles to 15:00, 3 trades a day (A)
            break
        o, c, h, l = float(b.o[j]), float(b.c[j]), float(b.h[j]), float(b.l[j])
        seen = np.flatnonzero(ev[:j + 1])
        pa = int(ev[seen[-1]]) if len(seen) else 0     # the most recent break of a fractal, up or down (09:04)
        side = 0
        if c > o and l <= max(e9[j], e20[j]) and c > e9[j] and c > e20[j] and pa > 0:
            side = 1                                   # a bullish candle at the EMAs, closing above both (06:20; A), the structure agreeing (09:04)
        elif c < o and h >= min(e9[j], e20[j]) and c < e9[j] and c < e20[j] and pa < 0:
            side = -1                                  # the mirror (09:45)
        if not side:
            continue
        up = (b.off >= -1) & (np.arange(len(b.c)) < j) & (b.c > e9) & (b.c > e20) if side > 0 else \
            (b.off >= -1) & (np.arange(len(b.c)) < j) & (b.c < e9) & (b.c < e20)
        if not up.any():                               # price came from above both EMAs: an earlier close beyond both, today or yesterday (03:33; A)
            continue
        trig = h if side > 0 else l                    # the confirmation candle breaks the signal candle's high (low) (09:45)
        i_end = int(np.flatnonzero(ist < int(b.start[j]) + 10)[-1])    # the next candle only; cancelled if it does not break it (A)
        i = _first(day, d, i_end, lambda s: side * (s - trig) > 0)
        if i is None or int(ist[i]) >= B2_LAST_ENTRY or i <= busy:     # entries to 15:00; one position at a time (A)
            continue
        s_in = float(day.spot[i])
        stop = l if side > 0 else h                    # stop at the signal candle's low (high) (06:20)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_e = next((dd for jj, dd in bars if dd > i and side * (float(b.c[jj]) - e20[jj]) < 0), None)   # the rest: until a close beyond EMA 20 (11:50)
        x_s = _spot_exit(day, i, side, stop, None, None, x_e)    # a NIFTY print at the stop sells (06:20), up to that exit
        outs = [x for x in (x_s, x_e) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 (A)
        i_half = _first(day, i, i_out if i_out is not None else len(day.t) - 1, lambda s: side * (s - s_in) >= 2 * risk)   # half at 1:2 (06:20, 11:50)
        k = _atm_leg(ctx_, picks, "PLE-01", day, i, side, i_out, risk, i_half=i_half)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


ple01, ple01_x = _place2("PLE-01")


# ── PLE-02 Price Lesson: trap on the 1-minute first candle (group), its low broken, then a big bullish candle buys the call; stop 10% of the premium ──
META_PLE02 = dict(sid="PLE-02", name="Trap on the 1-minute first candle (or same-colour group): its low broken, then a big bullish candle (hammer / "
                  "engulfing / star) buys the ATM call (mirror: put); stop 10% of the premium, target swing high or 1:2",
                  chan="Price Lesson हिंदी", video="ZZmdF9hDEAw", tfs=(1,), limits="L3", origin="moved+completed")

PLE02_FROM = T(9, 26)                    # ten minutes of changes are needed after the first candle (A)
PLE02_STOP = 0.10                        # stop 10% of the premium (10:04)
PLE02_TGT = 0.20                         # his 1:2 = twice the 10% stop (10:04; A)


class _ple02Px:
    """The day's one-print-a-minute NIFTY prints as a bars object for _frac_list (high = low = the print)."""
    def __init__(self, p):
        self.h = self.l = np.asarray(p, float)


def _ple02_end(day, k, i_in):
    """The snapshot at which the premium stop (mid at 0.9 x the fill) or the 1:2 target (bid at 1.2 x the fill) first
    ends the position bought at the decision i_in (the fill is the next minute's ask); None: neither."""
    if i_in + 1 >= len(day.t):
        return None
    fill = ask(day, k, i_in + 1)
    if not (np.isfinite(fill) and fill > 0):
        fill = ask(day, k, i_in)
    if not (np.isfinite(fill) and fill > 0):
        return None
    for x in range(i_in + 2, len(day.t)):
        mm, bb = mid(day, k, x), bid(day, k, x)
        if np.isfinite(mm) and mm <= fill * (1 - PLE02_STOP):
            return x
        if np.isfinite(bb) and bb >= fill * (1 + PLE02_TGT):
            return x
    return None


def _ple02_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    p = np.asarray(day.spot, float)
    n = len(p)
    if n < 14 or int(ist[0]) != T(9, 15) or int(ist[1]) != T(9, 16) or not (np.isfinite(p[0]) and np.isfinite(p[1])):
        return                                         # a day without the 09:15 and 09:16 prints is not traded (A)
    g = 1                                              # the first candle: the move from the 09:15 print to the 09:16 print (09:30)
    if p[1] != p[0]:
        sgn = 1 if p[1] > p[0] else -1
        while g + 1 < n and ist[g + 1] == ist[g] + 1 and np.isfinite(p[g + 1]) and (p[g + 1] - p[g]) * sgn > 0:
            g += 1                                     # candles keep coming in one colour: the group (09:40; A: a flat minute ends it)
    gend = g + 1                                       # the group is known to be over at the print that ends it
    seg = p[:g + 1]
    GH, GL = float(np.nanmax(seg)), float(np.nanmin(seg))   # the group's high and low (09:40)
    px = _ple02Px(np.where(np.isfinite(p), p, np.nanmean(seg)))
    used = {1: False, -1: False}                       # a new signal needs a new break (A)
    trades, busy, last = 0, -1, None
    for t in range(max(gend, 12), n):
        if int(ist[t]) >= B2_LAST_ENTRY or trades >= 3:    # to 15:00, 3 trades a day (A)
            break
        if not np.isfinite(p[t]):
            continue
        for sd in (1, -1):
            if used[sd] and sd * (p[t] - (GL if sd > 0 else GH)) >= 0:
                used[sd] = False                       # back inside the group's range: the break is over
        if int(ist[t]) < PLE02_FROM or t <= busy or int(ist[t]) - int(ist[t - 11]) != 11 or not np.isfinite(p[t - 11:t + 1]).all():
            continue                                   # needs the last 11 minutes' prints, none missing (A)
        avg = float(np.abs(np.diff(p[t - 11:t])).mean())   # the previous 10 minutes' absolute changes (A: the plan's momentum rule)
        side = 0
        for sd in (1, -1):
            if used[sd]:
                continue
            lvl = GL if sd > 0 else GH
            b1 = t - 1 >= gend and sd * (p[t - 1] - lvl) < 0       # the break: a minute closing beyond the group's low (high) (09:43; A)
            b2 = t - 2 >= gend and sd * (p[t - 2] - lvl) < 0
            up = sd * (p[t] - p[t - 1])                # this minute's move the trade's way
            strong = b1 and up > 0 and avg > 0 and up >= 2 * avg                                   # a big candle (09:43; A)
            engulf = b1 and sd * (p[t - 1] - p[t - 2]) < 0 and sd * (p[t] - p[t - 2]) >= 0         # engulfing (09:49; A)
            fall = sd * (p[t - 2] - p[t - 3])
            star = (b1 or b2) and fall < 0 and abs(p[t - 1] - p[t - 2]) < abs(fall) / 3 and up > abs(fall) / 2   # morning (evening) star (09:49; A)
            if strong or engulf or star:
                side = sd
                break
        if not side:
            continue
        used[side] = True
        s_in = float(p[t])
        cp = "C" if side > 0 else "P"
        if last is not None and t == busy + 1 and _key(day, _atm(day, t), cp) == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        fr = next((v for q, v in _frac_list(px, t, side > 0) if side * (v - s_in) > 0), None)   # the swing high (low) beyond the entry (10:04; A)
        i_x = None
        if fr is not None:
            i_x = _first(day, t, n - 1, lambda s: side * (s - fr) >= 0)                  # NIFTY's print at the swing level sells (A)
        extra = dict(stop_frac=PLE02_STOP) if fr is not None else dict(stop_frac=PLE02_STOP, target_frac=PLE02_TGT)   # else 1:2 (A)
        k = _atm_leg(ctx_, picks, "PLE-02", day, t, side, i_x, 0.0, **extra)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        e = _ple02_end(day, k, t)
        ends = [x for x in (i_x, e) if x is not None]
        busy, last = (min(ends) if ends else n), k


ple02, ple02_x = _place3("PLE-02")


# ── PRB-10 Nifty Trading by Prabhat Sir: 10-minute candle bias, a close beyond the previous candle's high (low) enters, stop on a close, 1:1 ──
META_PRB10 = dict(sid="PRB-10", name="10-minute candle bias on NIFTY: first 10-minute candle green = calls only (red = puts only); a 10-minute close above "
                  "the previous candle's high (red: below its low) enters; stop that candle's other end on a close, target 1:1",
                  chan="Nifty Trading by Prabhat Sir", video="CB5S01z8W28", tfs=(1,), limits="L3", origin="completed")

PRB10_MAX = 2                            # one or two entries a day (19:57)


def _prb10_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 10, n_prev=0)                # NIFTY 10-minute candles from 09:15 (12:02; A: built from the minute prints)
    ist = _ist_min(day)
    bars = _closed_today(b)
    if len(bars) < 2 or int(b.start[bars[0][0]]) != T(9, 15):
        return
    j0 = bars[0][0]
    body = float(b.c[j0]) - float(b.o[j0])             # the first candle sets the day's side by its colour (05:37)
    if body == 0:                                      # a plus-shaped candle is a doji: no decision that day (03:31, 04:57)
        return
    bias = 1 if body > 0 else -1                       # green: calls only, red: puts only (05:37)
    trades, busy, last = 0, -1, None
    for n in range(1, len(bars)):
        j, d = bars[n]
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= PRB10_MAX:   # 09:35 to 15:00 closes, at most 2 trades a day (19:57)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        c, pj = float(b.c[j]), bars[n - 1][0]          # the candle just before the signal candle is the one whose high (low) is broken (06:19; A)
        if bias * (c - float(b.h[pj] if bias > 0 else b.l[pj])) <= 0:   # a close above its high on a bullish day, below its low on a bearish one (06:19, 11:16)
            continue
        stop = float(b.l[pj]) if bias > 0 else float(b.h[pj])   # the other end of the candle that was broken (09:10)
        risk = bias * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if bias > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_c = next((dd for jj, dd in bars[n + 1:] if bias * (float(b.c[jj]) - stop) < 0), None)   # the stop works on a 10-minute close (19:12)
        x_t = _first(day, d, x_c if x_c is not None else len(day.t) - 1, lambda s: bias * (s - c) >= risk)   # target 1:1 (14:12)
        outs = [x for x in (x_c, x_t) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "PRB-10", day, d, bias, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


prb10, prb10_x = _place2("PRB-10")


# ── PRB-11 Nifty Trading by Prabhat Sir: gap day, first 15-minute candle with open = low (high) buys the call (put) at 09:30 ──
META_PRB11 = dict(sid="PRB-11", name="Gap day, first 15-minute NIFTY candle: open = low buys the ATM call at 09:30, open = high the put; stop the candle's "
                  "other end, target 1:2",
                  chan="Nifty Trading by Prabhat Sir", video="6SHEHuuSjvM", tfs=(1,), limits="L3", origin="completed")


def _prb11_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # the previous session's close = its last print (A)
    if prev is None:
        return
    P = float(prev[2])
    o, h, l, c, dec, start = _ibars(day, 15)           # the first 15-minute candle, 09:15-09:30 (13:48, 13:06)
    ist = _ist_min(day)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0 or int(ist[0]) != T(9, 15):   # a day without a 09:15 print or candle is not traded (A)
        return
    d = int(dec[0])                                    # decided at the candle's close, the 09:29 print (13:48; A)
    O, H, L, C = float(o[0]), float(h[0]), float(l[0]), float(c[0])
    first = [float(day.spot[i]) for i in range(len(day.t)) if int(ist[i]) <= T(9, 16) and np.isfinite(day.spot[i])]   # the 09:15 and 09:16 prints (A)
    if abs(O - P) <= 0.0005 * P or not first:          # a visible gap: the open more than 0.05% from the previous close (13:06; A)
        return
    if (O < P and max(first) >= P) or (O > P and min(first) <= P):   # blank space: neither of the first two prints touched the close (13:06; A)
        return
    tol = 0.0005 * O                                   # 'open = low (high)': within 0.05% of the open (14:28; A)
    if O - L <= tol < H - O:
        side, stop = 1, L                              # open = low: bullish, the call (16:35); stop the candle's low (16:35)
    elif H - O <= tol < O - L:
        side, stop = -1, H                             # open = high: bearish, the put (16:35); stop the candle's high (16:35)
    else:
        return                                         # both ends near the open, or neither: no trade (A)
    risk = side * (C - stop)
    if not risk > 0:                                   # the entry print already at / beyond the stop: no trade (A)
        return
    i_out = _spot_exit(day, d, side, stop, C + side * 2 * risk)   # target twice the risk (18:44); else the desk's 15:14 (A)
    _atm_leg(ctx_, picks, "PRB-11", day, d, side, i_out, risk)    # the current weekly ATM call / put (A); one trade a day


prb11, prb11_x = _place2("PRB-11")


# ── PRB-12 Nifty Trading by Prabhat Sir: the gap's edge (previous close) as resistance after a gap down / support after a gap up, bought on the touch ──
META_PRB12 = dict(sid="PRB-12", name="Gap edge as support / resistance on NIFTY: after a gap down, the first print that comes up to the previous close buys "
                  "the ATM put (after a gap up, the first that falls back to it, the call); stop beyond the line's zone, target 1:2",
                  chan="Nifty Trading by Prabhat Sir", video="6SHEHuuSjvM", tfs=(1,), limits="L3", origin="completed")


def _prb12_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # the gap's edge: the previous session's close, its last print (07:55; A)
    if prev is None:
        return
    P = float(prev[2])
    ist = _ist_min(day)
    if not len(day.t) or int(ist[0]) != T(9, 15) or not np.isfinite(day.spot[0]):    # a day without a 09:15 print is not traded (A)
        return
    O = float(day.spot[0])
    first = [float(day.spot[i]) for i in range(len(day.t)) if int(ist[i]) <= T(9, 16) and np.isfinite(day.spot[i])]   # the first minute (04:19; A)
    if abs(O - P) <= TOL * P:                          # a gap: the open more than 0.05% from the previous close (05:46; A)
        return
    if (O < P and max(first) >= P) or (O > P and min(first) <= P):   # blank space: the first prints did not touch the close (05:46; A)
        return
    side = -1 if O < P else 1                          # a gap down: the edge is resistance, the put (09:18); a gap up: support, the call (09:59)
    near, far = P * (1 + side * TOL), P * (1 - side * TOL)   # the line's zone, 0.05% each way: the end the price comes to, and the end beyond (A)
    trades, busy, last, off = 0, -1, None, False
    for i in range(len(day.t)):
        s = float(day.spot[i])
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if not np.isfinite(s):
            continue
        if side * (s - near) > 0:                      # off the line: the next touch is a new one (11:25)
            off = True
            continue
        if side * (s - far) <= 0:                      # through the whole zone: the gap is closed for the day (A)
            break
        touch, off = off, False                        # the print that comes to the line from outside its zone (09:53)
        if not touch or int(ist[i]) <= T(9, 16) or i <= busy:   # after the first minute (04:19); one position at a time (A)
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        risk = side * (s - far)                        # the stop: a print at the zone's far end (A)
        i_out = _spot_exit(day, i, side, far, s + side * 2 * risk)   # 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "PRB-12", day, i, side, i_out, risk)   # the current weekly ATM put / call (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


prb12, prb12_x = _place2("PRB-12")


# ── RBM-01 Raj B M | Finance Educator: a strong NIFTY 5-minute candle that the ATM premiums confirm buys the put (call) ─────────
META_RBM01 = dict(sid="RBM-01", name="Premium confirmation on NIFTY 5 minutes: a strong candle closing beyond the previous candle's extreme while the ATM "
                  "option premiums confirm (put breaks its high and call its low) buys the ATM put (mirror: call); stop the candle's other end, 1:2",
                  chan="Raj B M | Finance Educator", video="KZhijQ06vHE", tfs=(1,), limits="L3", origin="completed")


def _rbm01_opt(day, key, start, d):
    """The option's own 5-minute candle starting at IST minute `start` and the one before it, both closed by snapshot d:
    (high before, low before, close now, close before) of the mids, or None."""
    if key is None:
        return None
    o, h, l, c, dec, st, _v = _pbars(day, key, 5)
    n = np.flatnonzero(st == start)
    if not len(n) or n[0] < 1 or int(st[n[0] - 1]) != start - 5:
        return None
    q = int(n[0])
    if not (0 <= int(dec[q]) <= d and 0 <= int(dec[q - 1]) <= d):   # both candles closed by then
        return None
    return float(h[q - 1]), float(l[q - 1]), float(c[q]), float(c[q - 1])


def _rbm01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY's 5-minute candles (A: the plan's default timeframe); earlier sessions for the average
    strong = _big(b.o, b.h, b.l, b.c)                  # a strong candle (02:17; A: the plan's 'strong': body 2x the last 10's average and 60% of its range)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:20 to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < 1 or not strong[j]:        # one position at a time (A)
            continue
        o, c = float(b.o[j]), float(b.c[j])
        side = -1 if (c < o and c < float(b.l[j - 1])) else 1 if (c > o and c > float(b.h[j - 1])) else 0   # red, closing below the
        if not side:                                   # previous candle's low (01:33); the mirror for a call (04:26)
            continue
        K = _atm(day, d)                               # the strike fixed at this close (A)
        kc, kp = _key(day, K, "C"), _key(day, K, "P")
        oc, op = _rbm01_opt(day, kc, int(b.start[j]), d), _rbm01_opt(day, kp, int(b.start[j]), d)
        if oc is None or op is None:                   # two premium candles are needed (A)
            continue
        own, other = (op, oc) if side < 0 else (oc, op)   # the option bought, and its opposite
        if not (own[2] > own[0] and other[2] < other[1]):   # the bought premium breaks its previous high (03:08) and the other falls
            continue                                   # through its previous low (04:50)
        stop = float(b.h[j]) if side < 0 else float(b.l[j])   # the signal candle's other end (A: the plan's)
        risk = side * (c - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and (kc if side > 0 else kp) == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + 2 * side * risk)   # twice the stop (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "RBM-01", day, d, side, i_out, risk)   # the ATM put for the down side, the call for the up (01:33; A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


rbm01, rbm01_x = _place2("RBM-01")


# ── ROS-05 ROSHAN MISHRA 07: 15-minute RSI (14) against its 20 EMA, a break of the crossing candle's high (low) buys, out when the RSI crosses back ──
META_ROS05 = dict(sid="ROS-05", name="15-minute RSI (14) vs its 20 EMA: RSI closing above (below) it marks the candle's high (low); a break buys the ATM "
                  "call (put); out when the RSI closes back across; until 11:00",
                  chan="ROSHAN MISHRA 07", video="U33D3or5Nj0", tfs=(1,), limits="L3", origin="completed")

ROS05_LAST = T(11, 0)                    # he trades only until 11:00 (02:07)
ROS05_WARM = 40                          # earlier 15-minute candles for the RSI (14) and its EMA 20 (A)


def _ros05_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=3)                # the 15-minute chart (05:39); three earlier sessions warm the RSI and its average
    if int((b.off < 0).sum()) < ROS05_WARM:
        return
    rsi = I.rsi(b.c, 14)                               # RSI 14 and its 20 EMA (01:31)
    ema = I.ema(rsi, 20)
    ist = _ist_min(day)
    bars = _closed_today(b)
    cross = {}                                         # decision snapshot -> (side, candle j): the RSI closes above (below) its average (01:52, 01:58)
    for j, d in bars:
        if j >= 1 and np.isfinite(rsi[j]) and np.isfinite(rsi[j - 1]):
            if rsi[j] > ema[j] and rsi[j - 1] <= ema[j - 1]:
                cross[d] = (1, j)                      # a cross counts only on a candle of today (A)
            elif rsi[j] < ema[j] and rsi[j - 1] >= ema[j - 1]:
                cross[d] = (-1, j)
    armed = {}                                         # side -> level: the crossing candle's high (low) is marked (06:59)
    trades, busy, last = 0, -1, None
    for i in range(len(day.t)):
        if trades >= 3:                                # 3 trades a day (A)
            break
        s = float(day.spot[i])
        if np.isfinite(s) and int(ist[i]) <= ROS05_LAST:    # entries until 11:00 (02:07)
            for side in (1, -1):
                if side not in armed or i <= busy:     # one position at a time (A); an armed side waits (A)
                    continue
                if side * (s - armed[side]) <= 0:
                    continue
                del armed[side]                        # the break buys; the setup is used (06:59; A)
                k = _key(day, _atm(day, i), "C" if side > 0 else "P")   # the current weekly ATM call / put (A)
                if k is None or not (np.isfinite(ask(day, k, i)) and ask(day, k, i) > 0):
                    continue
                if last is not None and i == busy + 1 and k == last:
                    continue                           # the desk cannot buy back a contract in the minute its sale fills
                i_out = next((dd for jj, dd in bars if dd > i and side * (rsi[jj] - ema[jj]) < 0), None)   # out at the close of the candle where the RSI is back across (07:06); else the desk's 15:14 (A)
                _leg(ctx_, picks, "ROS-05", day, k, day.t[i], None if i_out is None else day.t[i_out], frac=1.0, risk_frac=1.0)   # "no target, no stop loss" (06:52): the whole premium is the risk (A)
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
        if i in cross:                                 # a candle closed at this print: its cross arms its side; the RSI back across drops the other (12:06)
            side, j = cross[i]
            armed[side] = float(b.h[j]) if side > 0 else float(b.l[j])
            armed.pop(-side, None)


ros05, ros05_x = _place2("ROS-05")


# ── RPR-01 RSI Pro: EMA 50 trend + RSI (14) over / under 50 + MACD (12, 26, 9) cross on NIFTY 5 minutes, stop the last 5 candles' end, 1:2 ──
META_RPR01 = dict(sid="RPR-01", name="EMA 50 trend + RSI (14) over / under 50 + MACD (12, 26, 9) cross on 5 minutes: price over EMA 50 with RSI over 50 and a "
                  "MACD cross up buys the ATM call (mirror: put); stop the last 5 candles' low, 1:2",
                  chan="RSI Pro", video="vb0Aj5wcPhI", tfs=(1,), limits="L3", origin="moved+completed")

RPR01_WARM = 60                          # earlier 5-minute candles for the EMA 50, RSI and MACD (A)


def _rpr01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # 5 minutes (A: the plan's default timeframe); earlier sessions warm the indicators
    if int((b.off < 0).sum()) < RPR01_WARM:
        return
    e50 = I.ema(b.c, 50)                               # the 50 EMA (00:46)
    rsi = I.rsi(b.c, 14)                               # the 14-period RSI (01:13)
    macd, sg, _h = I.macd(b.c, 12, 26, 9)              # MACD 12, 26, 9 (01:51)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # first closed candle to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < 1:                         # one position at a time (A)
            continue
        c = float(b.c[j])
        if c > e50[j] and rsi[j] > 50 and macd[j] > sg[j] and macd[j - 1] <= sg[j - 1]:
            side = 1                                   # above the 50 EMA, RSI over 50, the MACD line crossing above its signal (00:46, 01:13, 01:56)
        elif c < e50[j] and rsi[j] < 50 and macd[j] < sg[j] and macd[j - 1] >= sg[j - 1]:
            side = -1                                  # the mirror (00:46, 01:28, 02:14)
        else:
            continue
        last5 = [bars[q][0] for q in range(max(0, n - 4), n + 1)]    # the last 5 closed candles of today, the first ones if fewer (A)
        stop = min(float(b.l[q]) for q in last5) if side > 0 else max(float(b.h[q]) for q in last5)   # their lowest low (highest high) (A)
        risk = side * (c - stop)
        if not risk > 0:                               # a stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + side * 2 * risk)   # target 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "RPR-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


rpr01, rpr01_x = _place2("RPR-01")


# ── SAH-03 SAHI: double Supertrend (ATR 10, factors 1.5 and 3) on NIFTY 5 minutes, the fast line crossing the slow one buys the ATM-1 call / put, out on the opposite cross ──
META_SAH03 = dict(sid="SAH-03", name="Double Supertrend on NIFTY 5 minutes (ATR 10, factors 1.5 and 3): the fast line crossing above the slow one buys the "
                  "ATM-1 call, crossing below the put; exit on the opposite cross; stop 5-candle extreme",
                  chan="SAHI", video="1pjSgZDQNJ4", tfs=(1,), limits="L3", origin="completed")


def _sah03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # his 5-minute chart (05:37); three earlier sessions seed the lines (A)
    fl, _fd = I.supertrend(b, 10, 1.5)                 # the faster Supertrend: same ATR length 10 (A: the platform default), factor 1.5 (04:07)
    sl, _sd = I.supertrend(b, 10, 3.0)                 # the slower one: factor 3 (04:07)
    dif = np.asarray(fl, float) - np.asarray(sl, float)
    ist = _ist_min(day)
    bars = _closed_today(b)

    def cross(j):                                      # +1: the fast line crosses the slow one from below (04:57), -1: from above (04:35), else 0
        if j < 1 or not (np.isfinite(dif[j]) and np.isfinite(dif[j - 1])):
            return 0
        if dif[j] > 0 and dif[j - 1] <= 0:
            return 1
        if dif[j] < 0 and dif[j - 1] >= 0:
            return -1
        return 0

    trades, busy, last, by_flip = 0, -1, None, False
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        side = cross(j)
        if not side or int(b.start[j]) < T(9, 30):     # no signal from the first candles of the day (A: from the 09:30 candle on)
            continue
        if d < busy or (d == busy and not by_flip):    # one position at a time: only the cross that sells it may buy the other side (A)
            continue
        c = float(b.c[j])
        x = [float(b.l[q] if side > 0 else b.h[q]) for q in range(max(0, j - 4), j + 1) if int(b.off[q]) == 0]
        stop = min(x) if side > 0 else max(x)          # the plan's stop for a cross: the 5 closed candles' lowest low (highest high) of today (A)
        risk = side * (c - stop)
        if not risk > 0:                               # a stop not beyond the entry: no trade (A)
            continue
        cp = "C" if side > 0 else "P"
        if last is not None and d == busy + 1 and _key(day, _atm(day, d) - side * OPT_STEP, cp) == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_e = next((dd for jj, dd in bars[n + 1:] if cross(jj) == -side), None)   # out on the opposite cross, at that candle's close (06:32; A)
        x_s = _spot_exit(day, d, side, stop, None, None, x_e)    # a NIFTY print at the stop sells, up to the cross exit (A)
        outs = [v for v in (x_s, x_e) if v is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "SAH-03", day, d, side, i_out, risk, itm=1)   # one strike in the money: ATM-1 call (12:18), the put mirrored (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k
        by_flip = i_out is not None and i_out == x_e


sah03, sah03_x = _place2("SAH-03")


# ── SRI-01 Smart Risk: ICT Silver Bullet on NIFTY 5 minutes, a sweep of the previous day's / opening-range high (low), a close through the last swing, a pullback to the FVG ──
META_SRI01 = dict(sid="SRI-01", name="ICT Silver Bullet on NIFTY 5 minutes: a sweep of the previous day's or opening-range high (low), a close below the last "
                  "swing low (above the swing high), then a pullback to the bearish (bullish) FVG buys the put (call)",
                  chan="Smart Risk", video="vGyREXEwLIk", tfs=(1,), limits="L3", origin="moved+completed")


def _sri01_chain(day, b, bars, ist, n_s, side, lvls):
    """One chain started by the sweep candle bars[n_s] for a trade in direction side (+1: a low swept, a call): the entry snapshot
    and the FVG, or None. Only candles and prints up to each step are read."""
    js, ds = bars[n_s]
    sx = float(b.l[js]) if side > 0 else float(b.h[js])        # the sweep candle's extreme: a print beyond it cancels (A)
    # the swing: the last confirmed 5-bar fractal today before the sweep candle (00:38; A); none today: the 5 candles before it (A)
    sw = next((v for q, v in _frac_list(b, js - 1, side > 0) if int(b.off[q]) == 0), None)
    if sw is None:
        pre = [float(b.h[q] if side > 0 else b.l[q]) for q in range(max(0, js - 5), js) if int(b.off[q]) == 0]
        if not pre:
            return None
        sw = max(pre) if side > 0 else min(pre)
    n_m = None
    for n2 in range(n_s + 1, len(bars)):
        j2, d2 = bars[n2]
        if int(ist[d2]) >= B2_LAST_ENTRY:
            return None
        if _first(day, ds, d2, lambda s: side * (s - sx) < 0) is not None:    # a print beyond the sweep candle's extreme cancels (A)
            return None
        if side * (float(b.c[j2]) - sw) > 0:                   # the shift: a close through the swing (00:38)
            n_m = n2
            break
    if n_m is None:
        return None
    jm, dm = bars[n_m]
    gap = None
    for q in range(jm, js + 1, -1):                            # the latest FVG of the move: its three candles within the sweep candle .. the shift candle (00:49; A)
        gap = _fvg(b, q, side)                                 # a bearish gap for a put (candle 1's low above candle 3's high), a bullish one for a call
        if gap is not None:
            break
    if gap is None:
        return None
    near = gap[0] if side < 0 else gap[1]                      # the 'start' of the zone: its edge nearest the shift candle's close (01:01; A)
    far = gap[1] if side < 0 else gap[0]                       # the far edge: candle 1's low (put) / high (call)
    for i in range(dm + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY:
            return None
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if side * (s - sx) < 0:
            return None
        if (s >= near) if side < 0 else (s <= near):  # the pullback touches the zone's start: put: a print at or above the lower edge, call: at or below the upper edge (01:01)
            return i, far
    return None


def _sri01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)
    ist = _ist_min(day)
    bars = _closed_today(b)
    prev = _prev_hlc(days, di)
    rng = _orb(day, 15)
    his = ([prev[0]] if prev else []) + ([rng[0]] if rng else [])    # the day's high: the previous day's high and the 09:15-09:30 high (A)
    los = ([prev[1]] if prev else []) + ([rng[1]] if rng else [])
    allv = his + los
    if not allv:
        return
    ev = []
    for n_s, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or int(b.start[j]) < T(9, 30):    # from 09:30 (A)
            continue
        h_, l_, c_ = float(b.h[j]), float(b.l[j]), float(b.c[j])
        for side, lv in ((-1, his), (1, los)):
            if any((h_ > x > c_) if side < 0 else (l_ < x < c_) for x in lv):    # the sweep: beyond the level and closed back inside (00:22; A)
                got = _sri01_chain(day, b, bars, ist, n_s, side, lv)
                if got is not None:
                    ev.append((got[0], side, got[1], d))
    ev.sort(key=lambda e: (e[0], e[3]))
    trades, busy, last = 0, -1, None
    for k, side, far, _d in ev:
        if trades >= 3:
            break
        if k <= busy:                                  # one position at a time; a signal that finds one open is used up (A)
            continue
        s_in = float(day.spot[k])
        stop = max(far, s_in * (1 + TOL)) if side < 0 else min(far, s_in * (1 - TOL))   # the FVG's far edge, at least 0.05% beyond the entry (01:36; A)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        cand = [x for x in allv if side * (x - s_in) >= risk]       # the next important level ahead, at least 1R away (08:12; A)
        tgt = (min(cand) if side > 0 else max(cand)) if cand else s_in + 2 * side * risk    # none: 1:2 (A)
        cp = "C" if side > 0 else "P"
        if last is not None and k == busy + 1 and _key(day, _atm(day, k), cp) == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, k, side, stop, tgt)
        kk = _atm_leg(ctx_, picks, "SRI-01", day, k, side, i_out, risk)
        if kk is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), kk


sri01, sri01_x = _place2("SRI-01")


# ── SRI-02 Smart Risk: ICT Cameron model on NIFTY 5 minutes, a raid of the last swing in the trend's direction then a pullback to the FVG, target the 1-hour swing ──
META_SRI02 = dict(sid="SRI-02", name="ICT Cameron model on NIFTY 5 minutes: in an uptrend (above its 50 EMA), a raid of the last swing low that closes back above "
                  "it, then a pullback to the bullish FVG formed after it buys the call; stop the FVG's far edge, target the 1-hour swing high (mirror: put)",
                  chan="Smart Risk", video="vGyREXEwLIk", tfs=(1,), limits="L3", origin="moved+completed")


def _sri02_chain(day, b, bars, ist, n_r, side, draw):
    """One chain started by the raid candle bars[n_r] for a trade in direction side (+1: a low raided, a call): (the entry snapshot,
    the FVG's far edge) or None. Only candles and prints up to each step are read."""
    jr, dr = bars[n_r]
    sx = float(b.l[jr]) if side > 0 else float(b.h[jr])        # the raid candle's extreme: a print beyond it cancels (A)
    gap = None
    for n2 in range(n_r + 1, len(bars)):
        j2, d2 = bars[n2]
        if int(ist[d2]) >= B2_LAST_ENTRY:
            return None
        if _first(day, dr, d2, lambda s: side * (s - sx) < 0) is not None:
            return None
        if j2 - 2 >= jr:                                       # the first FVG whose candle 1 is the raid candle or a later one (02:53; A)
            gap = _fvg(b, j2, side)
            if gap is not None:
                break
    if gap is None:
        return None
    near = gap[1] if side > 0 else gap[0]                      # call: the bullish gap's upper edge (candle 3's low); put: the bearish gap's lower edge (candle 3's high)
    far = gap[0] if side > 0 else gap[1]                       # the far edge: candle 1's high (call) / low (put)
    for i in range(d2 + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY:
            return None
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if side * (s - sx) < 0:
            return None
        if (s <= near) if side > 0 else (s >= near):           # the pullback touches the zone's start (02:53, 03:16)
            return i, far
    return None


def _sri02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes, his execution chart (02:46); earlier sessions warm the EMA
    tr = _trend50(b.c)                                 # uptrend = above its 50 EMA, downtrend = below (A: the plan's default)
    ist = _ist_min(day)
    bars = _closed_today(b)
    ev = []
    for n_r, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or int(b.start[j]) < T(9, 30) or not tr[j]:    # from 09:30 (A)
            continue
        side = int(tr[j])                              # the draw's direction is the trend's (A)
        fr = _frac_list(b, j - 1, side < 0)[:1]        # the last confirmed 5-bar fractal low (call) / high (put) before the raid candle (02:46; A)
        if not fr:
            continue
        F = fr[0][1]
        c_ = float(b.c[j])
        if side > 0:
            if not (float(b.l[j]) < F < c_):           # a swing low taken out and given back by the close: the stop raid (02:46; A)
                continue
        elif not (float(b.h[j]) > F > c_):
            continue
        hi_, lo_ = _zone_levels(days, di, 60, d, m=1000)    # the 1-hour chart's confirmed 5-bar fractals (02:09; A)
        cand = [x for x in hi_ if x > c_] if side > 0 else [x for x in lo_ if x < c_]
        if not cand:                                   # no 1-hour level to draw to: no trade (A)
            continue
        D = min(cand) if side > 0 else max(cand)       # the nearest one ahead of the last print (A)
        got = _sri02_chain(day, b, bars, ist, n_r, side, D)
        if got is not None:
            ev.append((got[0], side, got[1], D, d))
    ev.sort(key=lambda e: (e[0], e[4]))
    trades, busy, last = 0, -1, None
    for k, side, far, D, _d in ev:
        if trades >= 3:
            break
        if k <= busy:                                  # one position at a time; a signal that finds one open is used up (A)
            continue
        s_in = float(day.spot[k])
        stop = min(far, s_in * (1 - TOL)) if side > 0 else max(far, s_in * (1 + TOL))   # the FVG's far edge, at least 0.05% beyond the entry (03:21; A)
        risk = side * (s_in - stop)
        if not risk > 0 or side * (D - s_in) < risk:   # a draw under 1R away: the trade is skipped (A)
            continue
        cp = "C" if side > 0 else "P"
        if last is not None and k == busy + 1 and _key(day, _atm(day, k), cp) == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, k, side, stop, D)      # the target: the liquidity the price draws to (02:09); else the desk's 15:14 (A)
        kk = _atm_leg(ctx_, picks, "SRI-02", day, k, side, i_out, risk)
        if kk is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), kk


sri02, sri02_x = _place2("SRI-02")


# ── SRI-03 Smart Risk: ICT inversion FVG on NIFTY 5 minutes, a gap a candle closes through, the retrace to its near edge, stop its far edge ──
META_SRI03 = dict(sid="SRI-03", name="ICT inversion FVG on NIFTY 5 minutes: a bullish FVG that a candle then closes below buys the ATM put on the retrace to its "
                  "lower edge (a bearish FVG closed over: the call); stop the zone's far edge",
                  chan="Smart Risk", video="vGyREXEwLIk", tfs=(1,), limits="L3", origin="moved+completed")


def _sri03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)
    ist = _ist_min(day)
    bars = _closed_today(b)
    prev = _prev_hlc(days, di)
    rng = _orb(day, 15)
    lvls = ([prev[0], prev[1]] if prev else []) + ([rng[0], rng[1]] if rng else [])    # the plan's level set for the target (A)
    ev = []
    for nq, (q, dq) in enumerate(bars):
        if q < 2 or int(b.off[q - 2]) != 0:
            continue
        for gs in (1, -1):                             # a bullish gap inverted gives a put, a bearish one a call (04:00, 04:11)
            g = _fvg(b, q, gs)                         # the standard three-candle gap, wicks (04:00; A): (candle 1's high, candle 3's low) bullish
            if g is None:
                continue
            side = -gs
            lo_e, hi_e = g                             # the gap's lower and upper edges
            near = lo_e if gs > 0 else hi_e            # the edge the retrace comes back to: candle 1's high (bullish) / candle 1's low (bearish) (04:11)
            far = hi_e if gs > 0 else lo_e             # the zone's far edge: candle 3's low (bullish) / candle 3's high (bearish)
            n_inv = None
            for n2 in range(nq + 1, len(bars)):        # inverted: the first later candle closing through the near edge (04:00; A)
                j2, d2 = bars[n2]
                if int(ist[d2]) >= B2_LAST_ENTRY:
                    break
                if int(b.start[j2]) >= T(9, 30) and gs * (float(b.c[j2]) - near) < 0:
                    n_inv = n2
                    break
            if n_inv is None:
                continue
            d_inv = bars[n_inv][1]
            for i in range(d_inv + 1, len(day.t)):     # the retrace: the first print back at the near edge (04:11; A)
                if int(ist[i]) >= B2_LAST_ENTRY:
                    break
                s = float(day.spot[i])
                if np.isfinite(s) and gs * (s - near) >= 0:
                    ev.append((i, side, far, dq))
                    break
    ev.sort(key=lambda e: (e[0], e[3]))
    trades, busy, last = 0, -1, None
    for k, side, far, _d in ev:
        if trades >= 3:
            break
        if k <= busy:                                  # one position at a time; a signal that finds one open is used up (A)
            continue
        s_in = float(day.spot[k])
        stop = max(far, s_in * (1 + TOL)) if side < 0 else min(far, s_in * (1 - TOL))   # the zone's far edge, at least 0.05% beyond the entry (A)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        cand = [x for x in lvls if side * (x - s_in) >= risk]       # the next important level ahead, at least 1R away (A)
        tgt = (min(cand) if side > 0 else max(cand)) if cand else s_in + 2 * side * risk    # none: 1:2 (A)
        cp = "C" if side > 0 else "P"
        if last is not None and k == busy + 1 and _key(day, _atm(day, k), cp) == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, k, side, stop, tgt)
        kk = _atm_leg(ctx_, picks, "SRI-03", day, k, side, i_out, risk)
        if kk is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), kk


sri03, sri03_x = _place2("SRI-03")


# ── SRI-04 Smart Risk: ICT turtle soup on NIFTY 5 minutes, a raid below the last swing low into a bullish FVG under it, bought on the close back above the low ──
META_SRI04 = dict(sid="SRI-04", name="ICT turtle soup on NIFTY 5 minutes: in an uptrend, a raid below the last swing low that reaches an older bullish FVG under it and closes "
                  "back above the low buys the call; stop the FVG's far edge (mirror: put)",
                  chan="Smart Risk", video="vGyREXEwLIk", tfs=(1,), limits="L3", origin="moved+completed")

SRI04_BACK = 3                           # the close back inside comes on the raid candle or within 3 candles of a close beyond the low (A: the plan's fake-out)


def _sri04_raid(b, j, side):
    """(first candle of the raid, swing level) of a raid that ends at bar j with a close back inside, or None. Same candle: it
    trades beyond the swing and closes back; else a close beyond it, every close since still beyond, and bar j back inside."""
    for r in range(j, max(j - SRI04_BACK, 1) - 1, -1):
        fr = _frac_list(b, r - 1, side < 0)[:1]        # the last swing low (high) confirmed before the raid (05:06; A: 5-bar fractal)
        if not fr:
            return None
        X = fr[0][1]
        ext = float(b.l[r] if side > 0 else b.h[r])
        if not (side * (ext - X) < 0 and side * (float(b.c[j]) - X) > 0):     # the raid beyond it, and price back inside the range (05:59, 06:05)
            continue
        if r == j or (side * (float(b.c[r - 1]) - X) > 0 and all(side * (float(b.c[k]) - X) <= 0 for k in range(r, j))):
            return r, X
    return None


def _sri04_gap(b, r, j, side, X):
    """The newest fair value gap completed before the raid that lies beyond the swing (under the low for a call), that no candle
    has traded through since, and that the raid reaches without trading through it: (gap low, gap high), or None."""
    lo, hi = np.asarray(b.l, float), np.asarray(b.h, float)
    ext = float(lo[r:j + 1].min()) if side > 0 else float(hi[r:j + 1].max())
    for g in range(r - 1, 1, -1):                      # "check the left-hand side": older gaps, newest first (05:50)
        f = _fvg(b, g, side)
        if f is None:
            continue
        near, far = (f[1], f[0]) if side > 0 else (f[0], f[1])     # the end the price comes to, and the end beyond
        if side * (near - X) > 0:                      # it must rest beyond the swing: price is above a bullish gap (05:06)
            continue
        since = lo[g + 1:r] if side > 0 else hi[g + 1:r]
        if len(since) and np.any(side * (since - far) <= 0):       # traded through already: not a demand zone any more (A)
            continue
        if side * (ext - near * (1 + side * TOL)) <= 0 and side * (ext - far) > 0:     # the raid reaches the gap and is rejected there (05:59; A: within 0.05%)
            return f
    return None


def _sri04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # the 5-minute chart (A); two earlier sessions warm the 50 EMA and hold older gaps
    if int((b.off < 0).sum()) < 50:
        return
    tr = _trend50(b.c)                                 # uptrend = close above its 50 EMA, down = below (05:24; A: the plan's default)
    ist = _ist_min(day)
    p = _prev_hlc(days, di)                            # the previous day's high and low, for the target levels (A)
    orb = _orb(day, 15)                                # the 09:15-09:30 range, known from its close (A)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if trades >= 3 or int(ist[d]) >= B2_LAST_ENTRY:    # 3 trades a day, decisions to 15:00 (A)
            break
        if int(b.start[j]) < T(9, 30) or d <= busy:    # candles from the 09:30 candle; one position at a time (A)
            continue
        side = int(tr[j])                              # only buying in an uptrend, only selling in a downtrend (05:24)
        if not side:
            continue
        raid = _sri04_raid(b, j, side)
        gap = _sri04_gap(b, raid[0], j, side, raid[1]) if raid else None
        if gap is None:
            continue
        s_in = float(day.spot[d])
        stop = gap[0] if side > 0 else gap[1]          # below the zone: the gap's far edge (06:05)
        if side * (s_in - stop) < TOL * s_in:          # a stop closer than 0.05% is put 0.05% beyond the entry (A)
            stop = s_in - side * TOL * s_in
        R = side * (s_in - stop)
        if not R > 0:
            continue
        lv = [x for x in ((p[0], p[1]) if p is not None else ()) + ((orb[0], orb[1]) if orb is not None and orb[2] <= d else ()) if side * (x - s_in) >= R]
        tgt = min(lv, key=lambda x: side * (x - s_in)) if lv else s_in + 2 * side * R   # the next important level, at least 1R away, else 1:2 (06:10; A)
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, tgt)    # stop print or target print; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "SRI-04", day, d, side, i_out, R)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


sri04, sri04_x = _place2("SRI-04")


# ── SRI-05 Smart Risk: ICT candle range theory on NIFTY, the 1-hour candle after the last red one sweeps its low and closes back inside, then the first 5-minute FVG pullback ──
META_SRI05 = dict(sid="SRI-05", name="ICT candle range theory on NIFTY (1-hour range, 5-minute entry): in an uptrend the 1-hour candle after the last red one sweeps its low and closes back inside, then the first 5-minute bullish FVG pullback buys the call (mirror: put)",
                  chan="Smart Risk", video="vGyREXEwLIk", tfs=(1,), limits="L3", origin="moved+completed")


def _sri05_ctx(ctx_, picks, days, di):
    day = days[di]
    h1 = _series(days, di, 60, n_prev=0)               # 1-hour candles from 09:15 (A), the range and the sweep candle (07:44, 07:54)
    b5 = _series(days, di, 5, n_prev=2)                # the 5-minute chart: trend and fair value gaps (08:05; A)
    if int((b5.off < 0).sum()) < 50:
        return
    tr = _trend50(b5.c)                                # trend by eye = the 5-minute close above / below its 50 EMA (A: the plan's default)
    ist = _ist_min(day)
    p = _prev_hlc(days, di)                            # the previous day's high and low, target levels (08:12; A)
    orb = _orb(day, 15)                                # the 09:15-09:30 range (08:12; A)
    c5 = _closed_today(b5)
    bars = _closed_today(h1)
    trades, busy, last = 0, -1, None
    for n in range(1, len(bars)):
        if trades >= 3:                                # 3 trades a day (A)
            break
        (jr, _dr), (js, ds) = bars[n - 1], bars[n]     # R = the candle before S; S = the very next candle (07:44, 07:48; A)
        k5 = max((m for m, (_j, d5) in enumerate(c5) if d5 <= ds), default=None)    # the last 5-minute candle closed by the sweep candle's close
        if k5 is None:
            continue
        side = int(tr[c5[k5][0]])                      # uptrend: calls, downtrend: puts (A)
        if side == 0:
            continue
        Ro, Rc, Rh, Rl = (float(b) for b in (h1.o[jr], h1.c[jr], h1.h[jr], h1.l[jr]))
        if side * (Rc - Ro) >= 0:                      # the range candle is red in an uptrend (green in a downtrend) (07:44)
            continue
        Sc, Sh, Sl = float(h1.c[js]), float(h1.h[js]), float(h1.l[js])
        if side > 0:
            ok = Sl < Rl and Rl < Sc <= Rh             # sweeps the low and closes back inside the range; a close below the low skips it (07:48, 07:54; A)
        else:
            ok = Sh > Rh and Rl <= Sc < Rh             # the mirror: sweeps the high and closes back inside
        if not ok:
            continue
        hs = int(h1.start[js]) + 60                    # the entry hour is the 1-hour candle after the sweep candle (A)
        i_end = max((i for i in range(ds, len(day.t)) if int(ist[i]) < min(hs + 60, B2_LAST_ENTRY)), default=ds)   # cancelled at the end of that hour; entries to 15:00 (A)
        gap = None
        for m in range(k5 + 1, len(c5)):               # the first 5-minute FVG fully formed inside that hour (08:05; A)
            g, dg = c5[m]
            if dg > i_end:
                break
            if int(b5.start[g - 2]) < hs or int(b5.start[g]) + 5 > hs + 60:
                continue
            f = _fvg(b5, g, side)
            if f is not None:
                gap = (g, dg, f)
                break
        if gap is None:
            continue
        g, dg, f = gap
        edge = f[1] if side > 0 else f[0]              # the limit: the gap's near edge (candle 3's low for a call, candle 3's high for a put) (08:05; A)
        far = float(b5.h[g - 2]) if side > 0 else float(b5.l[g - 2])   # the zone's far edge: candle 1's high (low) (08:12; A)
        i_in = _first(day, dg, i_end, lambda s: side * (s - edge) <= 0)   # the first print back at the limit after the gap exists (A)
        if i_in is None or i_in <= busy:
            continue
        s_in = float(day.spot[i_in])
        stop = far
        if side * (s_in - stop) < TOL * s_in:          # a stop closer than 0.05% (or not beyond the entry) is put 0.05% beyond the entry (A)
            stop = s_in - side * TOL * s_in
        R = side * (s_in - stop)
        lv = [x for x in ((p[0], p[1]) if p is not None else ()) + ((orb[0], orb[1]) if orb is not None and orb[2] <= i_in else ()) if side * (x - s_in) >= R]
        tgt = min(lv, key=lambda x: side * (x - s_in)) if lv else s_in + 2 * side * R   # the nearest plan level at least 1R away, else 1:2 (08:12; A)
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i_in, side, stop, tgt)     # stop print or target print; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "SRI-05", day, i_in, side, i_out, R)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


sri05, sri05_x = _place2("SRI-05")


# ── SRI-06 Smart Risk: ICT optimal trade entry on NIFTY 5 minutes, a touch of the middle of the 0.618-0.786 zone of the last swing leg, stop the swing end, target the other ──
META_SRI06 = dict(sid="SRI-06", name="ICT optimal trade entry on NIFTY 5 minutes: in an uptrend a pullback to the middle of the 0.618-0.786 Fibonacci zone of the last swing leg buys the call; stop the swing low, target the swing high (mirror: put)",
                  chan="Smart Risk", video="vGyREXEwLIk", tfs=(1,), limits="L3", origin="moved+completed")


def _sri06_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # the 5-minute chart (A); two earlier sessions warm the 50 EMA
    if int((b.off < 0).sum()) < 50:
        return
    tr = _trend50(b.c)                                 # uptrend = close above its 50 EMA (A: the plan's default)
    ist = _ist_min(day)
    sp = np.asarray(day.spot, float)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    done = set()                                       # legs already traded: one trade per leg (A)
    m, leg = -1, None                                  # the newest closed candle at this minute, and the leg known at its close
    for i in range(len(day.t)):
        if trades >= 3 or int(ist[i]) >= B2_LAST_ENTRY:    # 3 trades a day, entries to 15:00 (A)
            break
        while m + 1 < len(bars) and bars[m + 1][1] <= i:   # candles closed by this minute
            m += 1
            j = bars[m][0]
            leg = None
            fh = [(q, v) for q, v in _frac_list(b, j, True) if int(b.off[q]) == 0][:1]    # the newest confirmed fractal high and low of today (A)
            fl = [(q, v) for q, v in _frac_list(b, j, False) if int(b.off[q]) == 0][:1]
            if fh and fl and tr[j] != 0:
                (qh, SH), (ql, SL) = fh[0], fl[0]
                side = int(tr[j])
                # a leg up (call): the fractal low, then the fractal high after it; a leg down (put): the fractal high, then the low after it (A)
                if (side > 0 and qh > ql and SH > SL) or (side < 0 and ql > qh and SH > SL):
                    q_end = qh if side > 0 else ql     # the leg's end: SH for a call, SL for a put
                    i0 = int(np.argmax(ist >= int(b.start[q_end])))
                    dead = bool(np.nanmin(sp[i0:i + 1]) < SL) if side > 0 else bool(np.nanmax(sp[i0:i + 1]) > SH)   # a print through the stop since the leg's end voids it (A)
                    lim = SH - 0.702 * (SH - SL) if side > 0 else SL + 0.702 * (SH - SL)  # the middle of the 0.618-0.786 zone (09:52)
                    leg = dict(side=side, SH=SH, SL=SL, lim=lim, key=(ql, qh), dead=dead)
        if leg is None or int(ist[i]) < T(9, 30) or i <= busy or leg["key"] in done:   # entries from 09:30; one position at a time (A)
            continue
        s = float(sp[i])
        if not np.isfinite(s) or leg["dead"]:
            continue
        side, SH, SL = leg["side"], leg["SH"], leg["SL"]
        if side * (s - (SL if side > 0 else SH)) < 0:  # a print beyond the swing end the stop sits on voids the leg
            leg["dead"] = True
            continue
        if side * (s - leg["lim"]) > 0:                # the limit is touched by a print at or under it (call), at or over it (put) (09:52; A)
            continue
        stop, tgt = (SL, SH) if side > 0 else (SH, SL) # the stop below the swing low (09:23), the target the previous high (09:09); mirror for a put (A)
        if side * (s - stop) < TOL * s:                # a stop closer than 0.05% is put 0.05% beyond the entry (A)
            stop = s - side * TOL * s
        R = side * (s - stop)
        if not R > 0 or side * (tgt - s) <= 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i, side, stop, tgt)    # stop print or the swing end's print; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "SRI-06", day, i, side, i_out, R)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        done.add(leg["key"])
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


sri06, sri06_x = _place2("SRI-06")


# ── STM-03 Stock Menthol: price-action breakout held with EMA 9/20 on 5 minutes, out on a red (green) close back through EMA 20 ──
META_STM03 = dict(sid="STM-03", name="Price-action breakout held with EMA 9/20 on 5 minutes: a close beyond the previous day's high/low, the opening "
                  "range or a trendline on the EMA 9 over 20 side in a trending market buys; stop the candle's other end; out on a close back "
                  "through EMA 20", chan="Stock Menthol", video="eSs6coyjkgo", tfs=(1,), limits="L3", origin="completed")


def _stm03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (01:40); the averages and ADX run through earlier sessions
    if int((b.off < 0).sum()) < 30:
        return
    e9, e20 = I.ema(b.c, 9), I.ema(b.c, 20)            # the 9 and 20 EMAs (01:15)
    side_ok = ~_sideways(b)                            # trending market only: ADX (14) at 20 or more (08:08; A)
    prev = _prev_hlc(days, di)
    orb = _orb(day, 15)                                # today's 09:15-09:30 range, known from its close (A: the plan's levels)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # candles closing to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < 1 or not side_ok[j]:
            continue
        c0, c1 = float(b.c[j - 1]), float(b.c[j])
        side = 0
        for sd in (1, -1):
            if sd * (c1 - e20[j]) <= 0 or sd * (e9[j] - e20[j]) <= 0:
                continue                               # on the EMA 9 over 20 side, the close beyond EMA 20 (A)
            lv = []
            if prev is not None:
                lv.append(prev[0] if sd > 0 else prev[1])      # the previous day's high (low) (A)
            if orb is not None and d > orb[2]:
                lv.append(orb[0] if sd > 0 else orb[1])        # the opening range's high (low), once it is known (A)
            if any(sd * (c1 - L) > 0 and sd * (c0 - L) <= 0 for L in lv) or _tl_break(b, j, sd):   # a candle closing beyond a level, the one before not (04:01; A)
                side = sd
                break
        if not side:
            continue
        s_in = float(day.spot[d])
        stop = float(b.l[j]) if side > 0 else float(b.h[j])    # the breakout candle's other end (A)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_e = next((dd for kk, dd in bars[n + 1:] if (b.c[kk] < b.o[kk] if side > 0 else b.c[kk] > b.o[kk])
                    and side * (float(b.c[kk]) - e20[kk]) < 0), None)   # a red (green) candle closing below (above) EMA 20 (03:09)
        x_s = _spot_exit(day, d, side, stop, None, None, x_e)   # a NIFTY print at the stop sells (A)
        outs = [x for x in (x_s, x_e) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "STM-03", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


stm03, stm03_x = _place2("STM-03")


# ── STP-02 Stock Pro: Heikin Ashi 30 minutes, doji then flat-bottom candle with SMA 5 crossing above SMA 10, stop the doji's low, out under SMA 10 ──
META_STP02 = dict(sid="STP-02", name="Heikin Ashi 30 minutes on NIFTY: a doji, then a flat-bottom green candle with SMA 5 crossed above SMA 10 buys the call on the next candle "
                  "(flat-top red, SMA 5 below 10: the put); stop the doji's low; out on a close under SMA 10",
                  chan="Stock Pro", video="bfzZYH5vJR4", tfs=(1,), limits="L3", origin="completed")

STP02_WARM = 10                          # earlier candles so the SMA 10 and the Heikin Ashi open have run (A)
STP02_BACK = 5                           # the doji is among the last 5 candles before the signal candle (A)


def _stp02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 30, n_prev=3)                # NIFTY 30 minutes (09:15), earlier sessions only for the averages / HA open (A)
    if int((b.off < 0).sum()) < STP02_WARM:
        return
    ho, hh, hl, hc = I.ha_ohlc(b)                      # Heikin Ashi candles: each starts from the middle of the previous one (02:09)
    s5, s10 = I.sma(hc, 5), I.sma(hc, 10)              # SMA 5 and SMA 10 of the HA close (04:58; A)
    rg = np.maximum(hh - hl, 1e-9)
    doji = np.abs(hc - ho) <= 0.10 * rg                # a doji: body at most 10% of range (02:50; A the plan's doji)
    green, red = hc > ho, hc < ho
    flat_up = green & (np.asarray(b.l, float) >= ho)   # flat bottom: green, real low not under the HA open (02:50; A)
    flat_dn = red & (np.asarray(b.h, float) <= ho)     # flat top: red, real high not over the HA open (06:25; A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if trades >= 3:                                # 3 trades a day (A)
            break
        if int(b.start[j]) + 30 > T(14, 30) or int(ist[d]) >= B2_LAST_ENTRY:   # signals at closes from 09:45 to 14:30, entries to 15:00 (A)
            break
        if d <= busy or not (np.isfinite(s5[j]) and np.isfinite(s10[j])):    # one position at a time (A)
            continue
        side, jd = 0, None
        for side_ in (1, -1):
            if not (flat_up[j] if side_ > 0 else flat_dn[j]):
                continue                               # the signal candle: flat bottom green (flat top red) (02:50, 05:39, 06:25)
            if side_ * (s5[j] - s10[j]) <= 0:          # SMA 5 above SMA 10 at its close (05:39)
                continue
            for q in range(j - 1, max(j - STP02_BACK, 0) - 1, -1):    # a doji among the last 5 candles, today's, nearest first (02:50; A)
                if int(b.off[q]) != 0:
                    break
                if not np.isfinite(s10[q]):
                    break
                if (flat_up[q] if side_ > 0 else flat_dn[q]) and q < j and not doji[q]:
                    break                              # another flat-bottom candle in between: the doji is not this one's (A)
                if doji[q] and side_ * (s10[q] - hc[q]) > 0:   # doji after a fall: its close under SMA 10 (above for a put) (02:50; A)
                    crossed = any(side_ * (s5[k] - s10[k]) > 0 and side_ * (s5[k - 1] - s10[k - 1]) <= 0
                                  for k in range(q, j + 1) if np.isfinite(s5[k - 1]) and np.isfinite(s10[k - 1]))   # SMA 5 crossed (05:39)
                    if crossed:
                        side, jd = side_, q
                    break
            if side:
                break
        if not side:
            continue
        s_in = float(day.spot[d])
        stop = float(hl[jd]) if side > 0 else float(hh[jd])    # stop at the doji's HA low (HA high) (05:39)
        risk = side * (s_in - stop)
        if not risk > 0:                               # a stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_e = _next_close(bars, n, lambda k: side * (hc[k] - s10[k]) < 0)    # out on the first HA candle closing under SMA 10 (07:05)
        x_s = _spot_exit(day, d, side, stop, None, None, x_e)   # a NIFTY print at the stop sells (05:39), up to that exit
        outs = [x for x in (x_s, x_e) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "STP-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


stp02, stp02_x = _place2("STP-02")


# ── STR-01 First-candle retest: the 09:15-09:20 high (low) broken by a closing print, retested, a strong minute buys the ATM call (put) ──
META_STR01 = dict(sid="STR-01", name="First-candle retest on 1 minute: the 09:15-09:20 high (low) broken by a closing print, retested, and a strong candle off the retest "
                  "buys the ATM call (put); stop under the retest candle, target 2R",
                  chan="Scarface Trades", video="AZ95cTD9DZE", tfs=(1,), limits="L3", origin="moved+completed")


def _str01_ctx(ctx_, picks, days, di):
    day = days[di]
    r = _orb(day, 5)                                   # the first 5-minute candle's high and low (04:37), known at its close
    if r is None:
        return
    hi, lo, d0 = r
    b1 = _series(days, di, 1, n_prev=1)                # 1-minute prints, for the ATR of the minute-to-minute moves (A)
    atr = _atr14(b1)
    jat = {int(d): int(j) for j, d in enumerate(b1.dec) if d >= 0 and int(b1.off[j]) == 0}
    ist = _ist_min(day)
    sp = np.asarray(day.spot, float)
    lvl = {1: hi, -1: lo}
    trades, busy, last = 0, -1, None
    st = {1: [0, None, None], -1: [0, None, None]}     # per side: [state, retest row, retest print]; 0 = waiting for a break, 1 = broken, 2 = retested
    i = max(d0 + 1, int(np.argmax(ist >= T(9, 21)))) if (ist >= T(9, 21)).any() else len(day.t)    # closing prints from 09:21 on (A)
    while i < len(day.t) and trades < 3 and int(ist[i]) < B2_LAST_ENTRY:
        s = float(sp[i])
        if i <= busy or not np.isfinite(s):
            i += 1
            continue
        hit = 0
        for side in (1, -1):
            X, S = lvl[side], st[side]
            if S[0] == 0:
                if side * (s - X) > 0:                 # a minute's print beyond the 5-minute level: the break that closes beyond it (09:11; A)
                    S[0] = 1
            elif S[0] == 1:
                if side * (s - X) < 0:                 # a print back through the level before the retest cancels the setup (A)
                    S[0] = 0
                elif side * (s - X) <= X * TOL:        # the retest: back within 0.05% of the level (07:22, 16:31; A)
                    S[0], S[1], S[2] = 2, i, s
            elif S[0] == 2:
                if side * (s - S[2]) > 0 and side * (s - X) > 0:    # strong action: a print above the retest print and the level (07:22; A)
                    hit = side
                    break
        if not hit:
            i += 1
            continue
        side, S = hit, st[hit]
        s_in = float(sp[i])
        stop = min(float(sp[S[1]]), float(sp[S[1] - 1])) if side > 0 else max(float(sp[S[1]]), float(sp[S[1] - 1]))   # under the retest candle and the one before (09:55; A)
        risk = side * (s_in - stop)
        a = atr[jat[i]] if i in jat else float("nan")
        st = {1: [0, None, None], -1: [0, None, None]}
        if not risk > 0 or (np.isfinite(a) and risk > 2 * a):     # a stop not beyond the entry, or over 2 x ATR: skipped (A)
            i += 1
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            i += 1
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i, side, stop, s_in + side * 2 * risk)    # target 2R (08:01; A), else the desk's 15:14
        k = _atm_leg(ctx_, picks, "STR-01", day, i, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k is None:
            i += 1
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k
        i += 1


str01, str01_x = _place2("STR-01")


# ── TCH-06 Trader Chitra: Heikin Ashi 5 minutes, a strong candle closing beyond EMA 9 and 21, entry on a break of its high (low), out on a colour change ──
META_TCH06 = dict(sid="TCH-06", name="Heikin Ashi 5 minutes with EMA 9 / 21 on NIFTY: a strong green candle (no lower wick) closing above both EMAs, entry on a break of its high "
                  "(red: below both, break of its low); stop its other end, out when it turns red or doji",
                  chan="Trader Chitra", video="lD-DcXMiYxI", tfs=(1,), limits="L3", origin="completed")

TCH06_WARM = 30                          # earlier candles so the EMA 21 and the Heikin Ashi open have run (A)


def _tch06_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (07:56); earlier sessions only warm the EMAs / HA open (A)
    if int((b.off < 0).sum()) < TCH06_WARM:
        return
    ho, hh, hl, hc = I.ha_ohlc(b)                      # Heikin Ashi candles (06:33)
    e9, e21 = I.ema(hc, 9), I.ema(hc, 21)              # EMA 9 and EMA 21 of the HA close (07:56; A)
    rg = np.maximum(hh - hl, 1e-9)
    doji = np.abs(hc - ho) <= 0.10 * rg                # the small (doji) candle: body at most 10% of range (13:40; A)
    strong = {1: (hc > ho) & (np.asarray(b.l, float) >= ho) & (hc > e9) & (hc > e21),     # strong green: no lower wick, above both EMAs (06:33, 10:02; A)
              -1: (hc < ho) & (np.asarray(b.h, float) <= ho) & (hc < e9) & (hc < e21)}    # the mirror (11:27)
    ist = _ist_min(day)
    bars = _closed_today(b)
    last_ok = len(day.t) - 1
    cand = []                                          # (entry snapshot, side, signal bar position n, stop)
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY:
            break
        for side in (1, -1):
            if not strong[side][j] or not np.isfinite(e21[j]):
                continue
            trig = float(hh[j]) if side > 0 else float(hl[j])      # a print through the HA high (low) of the signal candle (08:41; A)
            stop = float(hl[j]) if side > 0 else float(hh[j])      # stop at its other end (08:41, 12:11)
            x_c = _next_close(bars, n, lambda k: side * (hc[k] - ho[k]) <= 0 or doji[k])   # cancelled when a candle closes not in its colour (A)
            i_end = (x_c - 1) if x_c is not None else last_ok
            i = None
            for q in range(d + 1, min(i_end, last_ok) + 1):
                s = float(day.spot[q])
                if not np.isfinite(s) or int(ist[q]) >= B2_LAST_ENTRY:    # cancelled at 15:00 (A)
                    if np.isfinite(s) and int(ist[q]) >= B2_LAST_ENTRY:
                        break
                    continue
                if side * (s - stop) <= 0:             # a print beyond the stop first: the order is cancelled (A)
                    break
                if side * (s - trig) > 0:
                    i = q
                    break
            if i is not None:
                cand.append((i, side, n, stop))
    cand.sort()
    trades, busy, last = 0, -1, None
    for i, side, n, stop in cand:
        if trades >= 3:                                # 3 trades a day (A)
            break
        if i <= busy:                                  # one position at a time (A)
            continue
        s_in = float(day.spot[i])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_e = next((dd for jj, dd in bars if dd > i and (side * (hc[jj] - ho[jj]) <= 0 or doji[jj])), None)   # out when it turns red or doji (13:40, 12:11; A)
        x_s = _spot_exit(day, i, side, stop, None, None, x_e)    # a NIFTY print at the stop sells (08:41)
        outs = [x for x in (x_s, x_e) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "TCH-06", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


tch06, tch06_x = _place2("TCH-06")


# ── TCH-07 Trader Chitra: Camarilla R4 / S4 confirmation entry on the 5-minute chart, a green candle after a retracement, its high broken, target R5 / S5 ──
META_TCH07 = dict(sid="TCH-07", name="Camarilla R4/S4 confirmation entry on NIFTY 5 minutes: above R4 a confirming green candle after a retracement, its high broken, buys the ATM call (below S4 a red candle, its low broken, the put); stop its far end, target R5 (S5)",
                  chan="Trader Chitra", video="kU8J4m9mSt4", tfs=(1,), limits="L3", origin="completed")


def _tch07_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # the previous day's high, low and close (01:28)
    if p is None:
        return
    cam = _camarilla(*p)                               # the Camarilla levels (A: the standard formulas)
    if "R5" not in cam:
        return
    lvl = {1: cam["R4"], -1: cam["S4"]}                # R4 for a call, S4 for a put (15:35, 15:02)
    tgt = {1: cam["R5"], -1: cam["S5"]}                # the first target R5 (S5) (16:32)
    b = _series(days, di, 5, n_prev=0)                 # the 5-minute chart (03:12)
    ist = _ist_min(day)
    bars = _closed_today(b)
    arms = []                                          # (position in bars, side): a confirming candle that has closed
    for n in range(1, len(bars)):
        j, jp = bars[n][0], bars[n - 1][0]
        for side in (1, -1):
            X = lvl[side]
            if (side * (float(b.c[j]) - float(b.o[j])) > 0 and side * (float(b.c[j]) - X) > 0       # the confirming candle: green above R4 (red below S4) (15:43, 15:47)
                    and side * (float(b.c[jp]) - float(b.o[jp])) < 0                              # after the retracement candle: red (green for a put) (15:15, 15:43)
                    and side * (float(b.c[jp]) - X * (1 - side * TOL)) >= 0):                     # which closed at or beyond R4 less 0.05% (S4 plus 0.05%) (15:35; A)
                arms.append((n, side))
    trades, busy, last = 0, -1, None
    for n, side in arms:
        if trades >= 3:                                # 3 trades a day (A)
            break
        j, d = bars[n]
        X = lvl[side]
        end = len(day.t) - 1                           # the confirmation lapses at the first later closed candle that closes back under R4 (over S4) or confirms again (A)
        for m in range(n + 1, len(bars)):
            if side * (float(b.c[bars[m][0]]) - X) < 0 or any(a == (m, side) for a in arms):
                end = bars[m][1] - 1
                break
        trig = float(b.h[j]) if side > 0 else float(b.l[j])      # buys above the confirming candle's high (below its low) (15:47, 15:02)
        stop = float(b.l[j]) if side > 0 else float(b.h[j])      # stop at its far end: the green candle's low (16:15)
        i_in = _first(day, d, end, lambda s: side * (s - trig) > 0)   # the first print beyond it after the candle closed; one trade per confirmation (A)
        if i_in is None or int(ist[i_in]) >= B2_LAST_ENTRY or i_in <= busy:   # entries to 15:00; one position at a time (A)
            continue
        s_in = float(day.spot[i_in])
        R = side * (s_in - stop)
        if not R > 0 or side * (tgt[side] - s_in) <= 0:    # the target level is not beyond the entry: no trade (A)
            continue
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i_in, side, stop, tgt[side])    # a print at the stop or at R5 (S5) sells everything (16:32; A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "TCH-07", day, i_in, side, i_out, R)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


tch07, tch07_x = _place2("TCH-07")


# ── TCI-04 Trading Cafe India: reversal on the first return to a 5-minute fractal zone, a 1-minute engulfing, or the break of a morning star / 3-minute pin bar, stop the pattern's other end, 1:2 ──
META_TCI04 = dict(sid="TCI-04", name="Reversal at a 5-minute zone on NIFTY: on the first return to a fractal-low (high) zone, a 1-minute engulfing, or the break of a morning star or 3-minute pin bar, buys the ATM call (put); stop the pattern's other end, 1:2",
                  chan="TRADING CAFE INDIA", video="bPnhMN8NrOU", tfs=(1,), limits="L3", origin="moved+completed")


TCI04_WAIT = 3                           # a morning star's or pin bar's high has the next 3 candles of its own chart to break (A)


def _tci04_trig(sp, ist, b3, k3, i, side, lo, hi):
    """The reversal pattern that completes at snapshot i for a zone [lo, hi] (side +1: a call at a demand zone), its low (high for
    a put) inside the zone: (that far end, the level to break, the minutes it has for it). A 1-minute engulfing is bought at once
    (no level); a 1-minute morning (evening) star or a closed 3-minute hammer (shooting star) only above (below) its other end.
    None: no pattern. Only prints up to i are read."""
    if i >= 3 and ist[i] - ist[i - 3] == 3:            # the 1-minute candles: open = the previous minute's print, close = this one (the plan's 1-minute rule)
        q0, q1, q2, q3 = (float(sp[i - 3 + t]) for t in range(4))
        if side * (q2 - q1) < 0 and side * (q3 - q2) > 0 and side * (q3 - q1) >= 0 and lo <= q2 <= hi:
            return q2, None, 0                         # the strong candle: a falling minute, then a rising one back to the print before the fall (30:06)
        F = side * (q0 - q1)                           # a fall (a rise for a put), a small minute, a rise of more than half the fall: morning (evening) star (30:00)
        if F > 0 and abs(q2 - q1) < F / 3 and side * (q3 - q2) > F / 2:
            ext = min(q1, q2) if side > 0 else max(q1, q2)
            if lo <= ext <= hi:
                return ext, q3, TCI04_WAIT             # "above this I will enter" (30:00): the star's high is its last print
    j3 = k3.get(i)                                     # a 3-minute candle that closes at this snapshot: pin bar (hammer / shooting star) (29:52)
    if j3 is not None:
        o_, h_, l_, c_ = (np.array([float(x[j3])]) for x in (b3.o, b3.h, b3.l, b3.c))
        if side > 0 and _hammer(o_, h_, l_, c_)[0] and lo <= float(l_[0]) <= hi:
            return float(l_[0]), float(h_[0]), 3 * TCI04_WAIT
        if side < 0 and _star(o_, h_, l_, c_)[0] and lo <= float(h_[0]) <= hi:
            return float(h_[0]), float(l_[0]), 3 * TCI04_WAIT
    return None


def _tci04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # the 5-minute zone chart (28:31)
    b3 = _series(days, di, 3, n_prev=0)                # the 3-minute chart for the pin bar (A)
    k3 = {int(b3.dec[j]): int(j) for j in np.flatnonzero(b3.off == 0) if int(b3.dec[j]) >= 0}
    ist = _ist_min(day)
    sp = np.asarray(day.spot, float)
    bars = _closed_today(b)
    first_off = {}                                     # where each earlier session's bars start inside b
    for j in range(len(b.c)):
        first_off.setdefault(int(b.off[j]), j)
    prev_j = np.flatnonzero(b.off < 0)
    j_prev = int(prev_j[-1]) if len(prev_j) else None
    zone_hist = {}                                     # (hi?, bar of the fractal) -> True when price already entered it before today

    def fresh_before_today(q, hi_):
        """True when no print of an earlier session entered the zone of the fractal at bar q after it was confirmed (A)."""
        key = (hi_, q)
        if key in zone_hist:
            return zone_hist[key]
        X = float(b.h[q] if hi_ else b.l[q])
        lo_, hi2 = X * (1 - TOL), X * (1 + TOL)
        c = q + 2                                      # confirmed at the close of bar q + 2
        kc = di + int(b.off[c])
        entered = False
        if kc < di:
            dcl = int(_ibars(days[kc], 5)[4][c - first_off[int(b.off[c])]])
            for k in range(kc, di):
                s_ = np.asarray(days[k].spot, float)
                s_ = s_[(dcl + 1 if k == kc else 0):]
                if ((s_ >= lo_) & (s_ <= hi2)).any():
                    entered = True
                    break
        zone_hist[key] = not entered
        return not entered

    born, used, wins = {}, set(), []                   # zone key -> snapshot it was confirmed at; zones entered; open entry windows
    arms = []                                          # stars and pin bars waiting for their break: (side, far end, level, last minute)
    m, zones = -1, []
    trades, busy, last = 0, -1, None
    for i in range(len(day.t)):
        if trades >= 3 or int(ist[i]) >= B2_LAST_ENTRY:    # 3 trades a day, entries to 15:00 (A)
            break
        new = False
        while m + 1 < len(bars) and bars[m + 1][1] <= i:
            m += 1
            new = True
        if new or (i == 0 and j_prev is not None):
            jj = bars[m][0] if m >= 0 else j_prev
            zones = []
            if jj is not None:
                for hi_ in (False, True):              # the two newest confirmed fractal lows (demand) and highs (supply) of the 5-minute chart (A: the plan's levels with a named chart)
                    for q, v in _frac_list(b, jj, hi_)[:2]:
                        key = (hi_, q)
                        if key not in born:
                            born[key] = i if int(b.off[q + 2]) == 0 else -1
                            if born[key] == -1 and not fresh_before_today(q, hi_):
                                used.add(key)
                        zones.append((key, hi_, v))
        s = float(sp[i])
        if not np.isfinite(s):
            continue
        for key, hi_, v in zones:                      # the first print inside a fresh zone after its fractal is confirmed uses it up and opens its window (06:46; A)
            if key in used or i <= born[key]:
                continue
            if v * (1 - TOL) <= s <= v * (1 + TOL):
                used.add(key)
                wins.append((key, hi_, v, i))
        if int(ist[i]) < T(9, 30) or i <= busy:        # entries from 09:30; one position at a time (A)
            continue
        arms = [a for a in arms if int(ist[i]) <= a[3] and a[0] * (s - a[1]) >= 0]    # out of time, or a print beyond the pattern's far end: over (A)
        hit = next(((sd, x) for sd, x, lv, _t in arms if sd * (s - lv) > 0), None)    # the first print above the star's / pin bar's high (30:00)
        wins = [w for w in wins if int(ist[i]) - int(ist[w[3]]) <= 3]     # the pattern forms in the same minute or the next 3 (A)
        for key, hi_, v, i_e in (wins if hit is None else []):
            side = -1 if hi_ else 1                    # a demand zone buys a call, a supply zone a put (A)
            pt = _tci04_trig(sp, ist, b3, k3, i, side, v * (1 - TOL), v * (1 + TOL))
            if pt is None:
                continue
            if pt[1] is None:                          # the strong candle: bought at once (30:06)
                hit = (side, pt[0])
                break
            arms.append((side, pt[0], pt[1], int(ist[i]) + pt[2]))
        if hit is None:
            continue
        side, ext = hit
        R = side * (s - ext)
        if not R > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i, side, ext, s + 2 * side * R)    # stop at the pattern's other end (14:05; A), target 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "TCI-04", day, i, side, i_out, R)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k
        wins, arms = [], []


tci04, tci04_x = _place2("TCI-04")


# ── TDD-02 Trade With Dr Devendra: Renko 12.5-point bricks with Supertrend (1, 2.1, close): a buy signal buys the call, a sell signal the put ──
META_TDD02 = dict(sid="TDD-02", name="Renko (12.5-point bricks) with Supertrend (1, 2.1, close) on NIFTY: a buy signal buys the ATM call, a sell signal the ATM put; "
                  "stop the last 5 bricks' extreme, out on the opposite signal",
                  chan="Trade With Dr Devendra", video="cKs0KEqOMww", tfs=(1,), limits="L3", origin="completed")

TDD02_BOX, TDD02_MULT = 12.5, 2.1        # brick size (03:04), Supertrend multiplier (04:41); ATR period 1 (04:31)


class _tdd02_M:
    """A holder of the prints the Renko builder reads (.c)."""


def _tdd02_super(h, l, c, mult):
    """Supertrend with ATR period 1 (the brick's own true range) and the CLOSE as its source (04:41): the standard flip rule."""
    n = len(c)
    pc = np.r_[c[0], c[:-1]]
    a = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    up, dn = c - mult * a, c + mult * a
    fu, fd, dr = up.copy(), dn.copy(), np.ones(n, int)
    for k in range(1, n):
        fu[k] = max(up[k], fu[k - 1]) if c[k - 1] > fu[k - 1] else up[k]
        fd[k] = min(dn[k], fd[k - 1]) if c[k - 1] < fd[k - 1] else dn[k]
        dr[k] = (-1 if c[k] < fu[k] else 1) if dr[k - 1] == 1 else (1 if c[k] > fd[k] else -1)
    return dr


def _tdd02_ctx(ctx_, picks, days, di):
    day = days[di]
    sp = np.asarray(day.spot, float)
    idx = np.flatnonzero(np.isfinite(sp))              # the day's own prints only: bricks restart every session (A)
    if len(idx) < 3:
        return
    m = _tdd02_M()
    m.c = sp[idx]
    _dirs, bo, bc, bh, bl, rows = I.renko(m, TDD02_BOX)    # traditional Renko of 12.5 points from the 1-minute prints (03:04; A)
    if len(bc) < 3:
        return
    dr = _tdd02_super(bh, bl, bc, TDD02_MULT)          # Supertrend (1, 2.1, close) on the bricks (04:31, 04:41)
    snap = idx[rows]                                   # the print at which each brick completed
    ist = _ist_min(day)
    sig = []                                           # (decision snapshot, side, last brick at that snapshot)
    prev = None
    k = 0
    while k < len(bc):
        k2 = k
        while k2 + 1 < len(bc) and snap[k2 + 1] == snap[k]:
            k2 += 1                                    # bricks completed by one print count together: the last decides (A)
        if k2 >= 2 and prev is not None and dr[k2] != prev:
            sig.append((int(snap[k]), int(dr[k2]), k2))    # a flip of the Supertrend: buy -> call, sell -> put (04:49)
        if k2 >= 1:
            prev = int(dr[k2])
        k = k2 + 1
    trades, busy, last = 0, -1, None
    for n, (d, side, kb) in enumerate(sig):
        if trades >= 3 or int(ist[d]) >= B2_LAST_ENTRY:    # 3 trades a day, entries to 15:00 (A)
            break
        if int(ist[d]) < T(9, 20) or d < busy:    # from 09:20 (A); one position at a time (A)
            continue
        s_in = float(sp[d])
        lo5 = bl[max(0, kb - 4):kb + 1]                # the last 5 closed bricks of today (A: the plan's indicator-cross stop)
        hi5 = bh[max(0, kb - 4):kb + 1]
        stop = float(lo5.min()) if side > 0 else float(hi5.max())
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_e = sig[n + 1][0] if n + 1 < len(sig) else None          # out on the opposite signal (04:49)
        x_s = _spot_exit(day, d, side, stop, None, None, x_e)      # a NIFTY print at the stop sells (A)
        outs = [x for x in (x_s, x_e) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 (A)
        k_ = _atm_leg(ctx_, picks, "TDD-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


tdd02, tdd02_x = _place2("TDD-02")


# ── TGU-01 Traders Guide: expiry-day gamma blast, the ATM straddle (1 minute) breaking its swing high after 14:30 buys the ATM call (put) by the spot's side, target double ──
META_TGU01 = dict(sid="TGU-01", name="Expiry-day gamma blast on NIFTY: day range under 1% to 14:30, the ATM straddle (1 minute) breaking its previous swing high after 14:30 buys the "
                  "ATM call (put) by the spot's side; target double, stop the last 5 prints' extreme",
                  chan="Traders Guide", video="mATwe9Bt0Nc", tfs=(1,), limits="L3", origin="completed")

TGU01_RANGE = 0.01                       # the day must not have moved more than 1% (00:53)


def _tgu01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] != day.date:          # weekly expiry days only (A: his examples are expiry days)
        return
    i30 = _idx(day, T(14, 30))                         # the entry is only after 14:30 (00:42)
    if i30 < 0:
        return
    sp = np.asarray(day.spot, float)
    pr = sp[:i30 + 1]
    pr = pr[np.isfinite(pr)]
    if len(pr) < 100 or (pr.max() - pr.min()) / pr.min() > TGU01_RANGE:     # (day high - day low) / day low of the prints to 14:30, at most 1% (00:53; A)
        return
    K = _atm(day, i30)                                 # the straddle strike: nearest the price at 14:30 (04:52)
    kc, kp = _key(day, K, "C"), _key(day, K, "P")
    if kc is None or kp is None:
        return
    st = (_mids(day, kc) + _mids(day, kp))[i30:]       # the straddle price each minute, from 14:30 (01:04, 03:19; A)
    hv, _lv = _fractals(st, st)                        # the last confirmed 5-bar fractal high of the straddle, formed from 14:30 (03:16; A)
    ist = _ist_min(day)
    t = np.asarray(day.t, np.int64)
    for q in range(1, len(st)):
        i = i30 + q                                    # the decision snapshot: a minute whose straddle is above the swing high (01:58)
        if int(ist[i]) >= B2_LAST_ENTRY:               # until 15:00 (A)
            break
        if not (np.isfinite(st[q]) and np.isfinite(hv[q]) and st[q] > hv[q]) or i < 5:
            continue
        prev = sp[i - 5:i]
        if not (np.isfinite(sp[i]) and np.isfinite(prev).all()):
            continue
        side = 1 if sp[i] > prev.max() else -1 if sp[i] < prev.min() else 0     # the spot shows the side: a break of the last 5 prints (02:15; A)
        if not side:
            continue
        last5 = sp[i - 4:i + 1]                        # the last 5 closed 1-minute prints (A: the plan's default stop)
        stop = float(last5.min()) if side > 0 else float(last5.max())
        risk = side * (sp[i] - stop)
        if not risk > 0:
            continue
        k = _key(day, _atm(day, i), "C" if side > 0 else "P")    # the ATM call / put of the current expiry (03:49; A)
        if k is None or i + 1 >= len(t):
            continue
        f = i + 1
        a = ask(day, k, f)
        if not (np.isfinite(a) and a > 0):
            a = ask(day, k, i)
        if not (np.isfinite(a) and a > 0):
            continue
        tgt = 2.0 * a                                  # target: double the price paid (04:06, 05:14; A)
        x_t = next((x for x in range(f + 1, len(t)) if np.isfinite(bid(day, k, x)) and bid(day, k, x) >= tgt), None)
        x_s = _spot_exit(day, i, side, stop, None, None, x_t)    # a NIFTY print beyond the stop sells (A), up to the target exit
        outs = [x for x in (x_t, x_s) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14
        if _atm_leg(ctx_, picks, "TGU-01", day, i, side, i_out, risk) is None:
            continue
        break                                          # one trade a day (A)


tgu01, tgu01_x = _place2("TGU-01")


# ── THU-01 Trade Hunter: 9/21 EMA cross, then pullback, entry on a break of the pullback candle's high (low), swing stop, 1:2, stop to entry at 1:1 ──
META_THU01 = dict(sid="THU-01", name="9/21 EMA cross then pullback on 5 minutes: after a cross the break of the pullback candle's high (low) is the entry; stop the previous swing point, "
                  "target 1:2, stop to entry at 1:1",
                  chan="Trade Hunter", video="vILrdWWuOjY", tfs=(1,), limits="L3", origin="moved+completed")

THU01_WARM = 25                          # earlier candles so the EMA 21 has run (A)


def _thu01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A: the plan's default timeframe; he used gold on 5 minutes, 04:54)
    if int((b.off < 0).sum()) < THU01_WARM:
        return
    e9, e21 = I.ema(b.c, 9), I.ema(b.c, 21)            # the 9 and 21 EMA (00:02)
    atr = _atr14(b)
    ist = _ist_min(day)
    bars = _closed_today(b)
    cross = {}                                         # bar index -> +1 / -1: the 9 EMA closes above / below the 21 after being at or under / over it (23:24; A)
    for j, _d in bars:
        if j >= 1 and np.isfinite(e21[j - 1]):
            if e9[j] > e21[j] and e9[j - 1] <= e21[j - 1]:
                cross[j] = 1
            elif e9[j] < e21[j] and e9[j - 1] >= e21[j - 1]:
                cross[j] = -1
    last_ok = len(day.t) - 1
    cand = []                                          # (entry snapshot, side, bar position of the last closed bar at entry, pullback candle)
    for n, (j, d) in enumerate(bars):
        side = cross.get(j)
        if not side:
            continue
        m = None
        x_c = None
        for n2 in range(n + 1, len(bars)):
            j2, d2 = bars[n2]
            if cross.get(j2) == -side:                 # a cross of the other side cancels the setup (A)
                x_c = d2
                break
            if side * (float(b.c[j2]) - float(b.o[j2])) < 0:    # the pullback: the first closed candle against the cross (23:24; A)
                m = n2
                break
        if m is None:
            continue
        jm, dm = bars[m]
        nxt = next((d2 for j2, d2 in bars[m + 1:] if cross.get(j2) == -side), None)   # the cancelling cross after the pullback (A)
        i_end = (nxt - 1) if nxt is not None else last_ok
        trig = float(b.h[jm]) if side > 0 else float(b.l[jm])     # a break of the pullback candle's high (low) (07:50, 08:22)
        i = _first(day, dm, i_end, lambda s: side * (s - trig) > 0)
        if i is None or int(ist[i]) >= B2_LAST_ENTRY:  # entries to 15:00 (A)
            continue
        cand.append((i, side, jm, jm))
    cand.sort()
    trades, busy, last = 0, -1, None
    for i, side, _jm, jm in cand:
        if trades >= 3:                                # 3 trades a day (A)
            break
        if i <= busy:                                  # one position at a time (A)
            continue
        s_in = float(day.spot[i])
        jc = max(j for j, d in bars if d <= i)         # the last candle closed at the entry (A)
        stop = _swing_stop(b, jc, side, s_in)          # the previous swing point (34:33; A: the last 5-bar fractal, else the last 5 candles)
        if not np.isfinite(stop):
            continue
        risk = side * (s_in - stop)
        if not risk > 0 or not _stop_ok(atr, jc, risk):    # a stop over 2 x ATR is too big: skipped (A)
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i, side, stop, s_in + side * 2 * risk, risk)    # target 1:2 (34:39); at +1R the stop moves to the entry (03:41)
        k = _atm_leg(ctx_, picks, "THU-01", day, i, side, i_out, risk)         # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


thu01, thu01_x = _place2("THU-01")


# ── THU-02 Trade Hunter: dual RSI on 3 minutes (1-hour RSI 14 for the side, RSI 21 for the pullback), break of the confirmation candle, swing stop, 1:2 ──
META_THU02 = dict(sid="THU-02", name="Dual RSI on 3 minutes: 1-hour RSI (14) above 60 = calls only (below 40 = puts only); after the chart's RSI (21) dips "
                  "under 40 (above 60 for puts) and returns, a green (red) candle's high (low) break enters; swing stop, target 1:2, stop to cost at 1:1",
                  chan="Trade Hunter", video="u8nMH9YVEL8", tfs=(1,), limits="L3", origin="completed")

THU02_HOURS = 14                         # the hourly RSI (14) needs 14 closed hourly candles (A)


def _thu02_hour_rsi(hb, hr, d):
    """The 1-hour RSI of the last hourly candle closed at snapshot d (earlier sessions' candles are all closed), NaN before 14 candles."""
    j = len(hb.c) - 1
    while j >= 0 and not (int(hb.off[j]) < 0 or 0 <= int(hb.dec[j]) <= d):
        j -= 1
    return float(hr[j]) if j >= THU02_HOURS else float("nan")


def _thu02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=3)                 # the 3-minute chart (04:36)
    hb = _series(days, di, 60, n_prev=6)               # 1-hour candles from 09:15 (05:30; A)
    if int((b.off < 0).sum()) < 30 or int((hb.off < 0).sum()) < THU02_HOURS:
        return
    rs = np.asarray(I.rsi(b.c, 21), float)             # RSI 21 on the chart (03:14)
    hr = np.asarray(I.rsi(hb.c, 14), float)            # RSI 14 on the hour (05:30; A: the length he leaves at default)
    ist = _ist_min(day)
    bars = _closed_today(b)
    dip = {1: False, -1: False}                        # an excursion under 40 (above 60) is open (10:33; A: today's candles only)
    cand = []                                          # (entry snapshot, side, bar of the entry decision)
    for n, (j, d) in enumerate(bars):
        r = rs[j]
        if not np.isfinite(r):
            continue
        conf = 0
        for sd in (1, -1):
            if dip[sd] and sd * (r - (40 if sd > 0 else 60)) >= 0:       # the RSI is back in: this candle is the return candle (10:33)
                dip[sd] = False
                if sd * (float(b.c[j]) - float(b.o[j])) > 0:             # a green (red) one is the confirmation candle (11:48, 09:49; A)
                    conf = sd
            if sd * (r - (40 if sd > 0 else 60)) < 0:                    # RSI (21) under 40 (over 60): an excursion (10:33)
                dip[sd] = True
        if not conf:
            continue
        h1 = _thu02_hour_rsi(hb, hr, d)                # the big RSI at that close: above 60 calls only, under 40 puts only, between: none (08:23, 10:33, 13:55)
        if not np.isfinite(h1) or conf * (h1 - 50) <= 10:
            continue
        trig = float(b.h[j]) if conf > 0 else float(b.l[j])           # the buy is entered above the confirmation candle's high (11:48)
        i_end = int(np.flatnonzero(ist < int(b.start[j]) + 12)[-1])   # within the next 3 candles (A)
        i = _first(day, d, i_end, lambda s: conf * (s - trig) > 0)
        if i is None or int(ist[i]) >= B2_LAST_ENTRY:  # entries to 15:00 (A)
            continue
        cand.append((i, conf))
    cand.sort()
    trades, busy, last = 0, -1, None
    for i, side in cand:
        if trades >= 3:                                # 3 trades a day (A)
            break
        if i <= busy:                                  # one position at a time (A)
            continue
        s_in = float(day.spot[i])
        jc = max(j for j, d in bars if d <= i)         # the last candle closed at the entry
        stop = _swing_stop(b, jc, side, s_in)          # the swing point: the last 5-bar fractal beyond the entry, else the last 5 candles (11:48; A)
        if not np.isfinite(stop):
            continue
        R = side * (s_in - stop)
        if not R > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i, side, stop, s_in + 2 * side * R, R)   # target 1:2 (11:56); the stop to the entry at 1:1 (11:30)
        k = _atm_leg(ctx_, picks, "THU-02", day, i, side, i_out, R)      # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


thu02, thu02_x = _place2("THU-02")


# ── TSA-01 Trade with Sanchit: the previous day's open / high / low / close on NIFTY 5 minutes, bias by the previous high ───────
META_TSA01 = dict(sid="TSA-01", name="Previous day's OHLC levels on NIFTY 5 minutes: above the previous high only calls, below it only puts; a candle "
                  "taking a level buys, a close through a level sells; targets the next two levels 50 / 50, 1:2.5 otherwise; 2 trades",
                  chan="Trade with Sanchit", video="Bsl_3OCY4KQ", tfs=(1,), limits="L3", origin="completed")

TSA01_TRADES = 2                         # at most two trades a day (09:05)
TSA01_RR = 2.5                           # no level ahead: a target of 1:2.5 (11:02)
TSA01_WAIT = 3                           # the call waits 3 candles for the break of the 'support' candle's high (A)


def _tsa01_levels(days, di):
    """(open, high, low, close, previous high) of the previous recorded session's NIFTY prints, or None."""
    p = _prev_hlc(days, di)
    prev = O.previous_session(days, di)
    if p is None or prev is None:
        return None
    sp = np.asarray(prev.spot, float)
    sp = sp[np.isfinite(sp)]
    return float(sp[0]), p[0], p[1], p[2]


def _tsa01_exit(day, i_in, side, s_in, stop0, R, ahead):
    """(i_half, i_out) from the prints after i_in. ahead: the levels in the trade's direction, nearest first. T1 the first,
    T2 the next (07:19); one level ahead: T2 is 2.5 R away; none: one target 2.5 R away (11:02). At T1 half is booked and the
    stop of the rest is the entry (07:44); a print one R in favour moves the stop to the entry (11:02; A: both sides)."""
    t1 = ahead[0] if ahead else None
    t2 = ahead[1] if len(ahead) > 1 else s_in + side * TSA01_RR * R
    stop, half = float(stop0), None
    for i in range(i_in + 1, len(day.t)):
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if side * (s - stop) <= 0:                     # the stop set by the prints before
            return half, i
        if side * (s - t2) >= 0:
            return half, i
        if t1 is not None and half is None and side * (s - t1) >= 0:
            half, stop = i, s_in                       # half booked, the rest's stop to cost
        if side * (s - s_in) >= R:
            stop = max(stop, s_in) if side > 0 else min(stop, s_in)
    return half, None


def _tsa01_ctx(ctx_, picks, days, di):
    day = days[di]
    lv = _tsa01_levels(days, di)                       # the four lines drawn before the open (09:54)
    b = _series(days, di, 5, n_prev=0)                 # the 5-minute chart (04:16), today's candles
    if lv is None:
        return
    po, ph, pl, pc = lv
    lines = sorted({po, ph, pl, pc})
    ist = _ist_min(day)
    ev = []                                            # (decision snapshot, side, entry level, stop, signal candle's snapshot)
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY:
            break
        o, h, l, c = (float(x[j]) for x in (b.o, b.h, b.l, b.c))
        if c < ph and any(o >= L > c for L in lines):  # below the high only puts (06:16); a close beyond a broken level (06:53),
            ev.append((d, -1, c, h))                   # sold with the next candle (07:00), stop at that candle's high (07:12; A)
        elif c > ph and any(_touches(h, l, L, 1) and c > L for L in lines):   # above the high only calls (06:33); a candle that takes
            i = _break_after(day, d, 1, h, until_ist=int(b.start[j]) + 5 * TSA01_WAIT + 4)   # a level (10:42): bought as its high breaks
            if i is not None:                          # within the next 3 candles (A)
                ev.append((i, 1, float(day.spot[i]), l))
    ev.sort()
    trades, busy, last = 0, -1, None
    for i, side, s_in, stop in ev:
        if trades >= TSA01_TRADES or int(ist[i]) >= B2_LAST_ENTRY:   # two trades a day (09:05), entries to 15:00 (A)
            break
        R = side * (s_in - stop)
        if i <= busy or not R > 0:                     # one position at a time (A); a signal met while one is open is used up (A)
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        ahead = sorted((L for L in lines if side * (L - s_in) > 0), key=lambda L: side * (L - s_in))
        i_half, i_out = _tsa01_exit(day, i, side, s_in, stop, R, ahead)
        if i_half is not None and i_out is not None and i_half >= i_out:
            i_half = None                              # T1 and T2 on one print: the whole position goes at once
        k = _atm_leg(ctx_, picks, "TSA-01", day, i, side, i_out, R, i_half=i_half)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


tsa01, tsa01_x = _place2("TSA-01")


# ── TSC-02 NIFTY 5-minute ORB with double confirmation: break close, return, second close beyond it; in-the-money next-week option ──
META_TSC02 = dict(sid="TSC-02", name="NIFTY 5-minute ORB with double confirmation: first candle from the third with range under 25 points; break close, "
                  "return, second close beyond it buys an in-the-money next-week option; stop range other end, target 2x",
                  chan="Telugu Stock Channel", video="CwkNWyyRpqo", tfs=(1,), limits="L3", origin="completed")

TSC02_MAXRANGE = 25.0                    # the range candle's high-low under 25 points (04:44)


def _tsc02_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 5)            # the 5-minute chart (11:59) from the day's own prints
    ist = _ist_min(day)
    if not len(c) or int(start[0]) != T(9, 15):
        return
    H = L = None                                       # the opening range: the first candle from the third with high - low under 25 (04:44)
    side = 0                                           # the side the first close beyond the range decided (02:26)
    trades, busy, last = 0, -1, None
    for j in range(2, len(c)):                         # the first two candles (09:15-09:25) are ignored completely (03:56)
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # candles closing to 15:00, 3 trades a day (A)
            break
        if H is None:
            if h[j] - l[j] < TSC02_MAXRANGE:
                H, L = float(h[j]), float(l[j])
            continue
        cl = float(c[j])
        if not side:
            side = 1 if cl > H else -1 if cl < L else 0   # the first close beyond the range is only the first confirmation (02:26)
            continue
        lvl, far = (H, L) if side > 0 else (L, H)
        if side * (cl - far) < 0:
            break                                      # a close the other side of the range: no valid signal, no trade that day (14:55)
        if not (side * (cl - lvl) > 0 and _touches(float(h[j]), float(l[j]), lvl, side) and side * (cl - float(o[j])) > 0):
            continue                                   # back at the range, then a green (red) candle closing beyond it again (06:08; A)
        if d <= busy:                                  # one position at a time (A)
            continue
        s_in = float(day.spot[d])
        risk = side * (s_in - far)                     # the stop at the range's other end (06:51)
        if not risk > 0:
            continue
        cp = "C" if side > 0 else "P"
        if last is not None and d == busy + 1 and _key(day, _atm(day, d) - side * OPT_STEP, cp, 1) == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, far, s_in + 2 * side * risk)   # target double the entry-to-stop distance (06:51); else the desk's 15:14
        k = _leg_atm(ctx_, picks, "TSC-02", day, d, side, i_out, risk, itm=1, exp_i=1)   # one strike in the money, NEXT weekly expiry (11:11; A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


tsc02, tsc02_x = _place2("TSC-02")


# ── TTG-01 Trade to Get Bangla: gap-zone reaction on NIFTY 5 minutes, an engulfing against the gap's side at the zone, stop its other end, 1:2 ──
META_TTG01 = dict(sid="TTG-01", name="Gap-zone reaction on NIFTY 5 minutes: the gap range (previous close to open, over 0.05%) is a zone; price back in it "
                  "and a 5-minute engulfing against the gap's side buys the put (gap down) or call (gap up); stop its other end, 1:2",
                  chan="Trade to Get Bangla", video="xQtWyXCj300", tfs=(1,), limits="L3", origin="completed")


def _ttg01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    o, h, l, c, dec, start = _ibars(day, 5)            # the 5-minute execution chart (08:03)
    ist = _ist_min(day)
    if prev is None or not len(c) or int(start[0]) != T(9, 15) or not np.isfinite(day.spot[0]):
        return
    C, O = prev[2], float(o[0])                        # the previous close and today's first print (A)
    if abs(O - C) <= TOL * C:                          # a gap over 0.05% of the close makes a zone; a smaller one none (A)
        return
    side = 1 if O > C else -1                          # gap up: a support box, buy a call; gap down: a resistance box, sell (a put) (20:31, 12:35, 17:16)
    zlo, zhi = (C, O) if side > 0 else (O, C)          # the zone is the gap itself, from the previous close to the open (20:31; A)
    eng = _engulf(o, h, l, c, side)                    # a bullish (bearish) engulfing against the gap's side (17:16, 12:35; A: the standard one only)
    cp = "C" if side > 0 else "P"
    used = False                                       # only the first engulfing after price re-enters the zone counts (A)
    trades, busy, last = 0, -1, None
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # candles closing to 15:00, 3 trades a day (A)
            break
        if not (h[j] >= zlo * (1 - TOL) and l[j] <= zhi * (1 + TOL)):
            used = False                               # the candle is clear of the zone: price has left it (A)
            continue
        if not eng[j] or used or int(start[j]) < T(9, 30):   # from the 09:30 candle (A)
            continue
        near = (l[j] <= O * (1 + TOL)) if side > 0 else (h[j] >= O * (1 - TOL))    # the candle reaches the zone's far edge, the open (A)
        beyond = side * (float(c[j]) - C) > 0                                       # and closes beyond the previous close (A)
        pin = side * (float(c[j - 1]) - C) >= 0                                     # the previous close inside the zone or beyond the close (A)
        if not (near and beyond and pin):
            continue
        used = True
        if d <= busy:                                  # one position at a time (A)
            continue
        s_in = float(day.spot[d])
        stop = float(l[j]) if side > 0 else float(h[j])       # the engulfing candle's other end (A)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), cp) == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # target 1:2 of the entry-to-stop distance (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "TTG-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


ttg01, ttg01_x = _place2("TTG-01")


# ── TTR-03 Tradetron: 15-minute opening range break by print, stop the other end, target the range height, stop and reverse, one call and one put a day ──
META_TTR03 = dict(sid="TTR-03", name="15-minute opening range break on NIFTY by print: above the 9:15-9:30 high buys the ATM call, below the low the put; "
                  "stop the other end, target the range height, stop-and-reverse, one call and one put a day, out 15:15",
                  chan="Tradetron", video="_S8hI-o23Fk", tfs=(1,), limits="L3", origin="moved+completed")


def _ttr03_ctx(ctx_, picks, days, di):
    day = days[di]
    rng = _orb(day, 15)                                # the first 15-minute candle, 9:15 to 9:30 (00:36): the prints 09:15-09:29
    if rng is None:
        return
    H, L, d0 = rng
    W = H - L                                          # the target is as many points as the range's high - low (02:02)
    if not W > 0:
        return
    ist = _ist_min(day)
    n = len(day.t)
    taken = set()                                      # one call and one put a day (07:17)
    i = d0 + 1
    while len(taken) < 2:
        e = None
        for k in range(i, n):
            if int(ist[k]) >= B2_LAST_ENTRY:           # entries to 15:00 (A)
                break
            s = float(day.spot[k])
            if not np.isfinite(s) or int(ist[k]) < T(9, 30):    # the check runs on the last traded price from 9:30 (05:01)
                continue
            if 1 not in taken and s > H:               # the range high broken: a call (00:51)
                e = (k, 1)
                break
            if -1 not in taken and s < L:              # the range low broken: a put (01:00)
                e = (k, -1)
                break
        if e is None:
            break
        k, side = e
        taken.add(side)
        s_in = float(day.spot[k])
        far = L if side > 0 else H                     # the stop: the range's other end (02:20)
        tgt = s_in + side * W                          # the target: the range height beyond the entry (02:02; A: from the entry print)
        x = None
        for m in range(k + 1, n):
            s = float(day.spot[m])
            if np.isfinite(s) and (side * (s - far) < 0 or side * (s - tgt) >= 0):
                x = m
                break
        k_ = _atm_leg(ctx_, picks, "TTR-03", day, k, side, x, side * (s_in - far))   # the current weekly ATM call / put (A); else the desk's 15:14
        if k_ is None:
            taken.discard(side)
        if x is None:
            break
        # a print beyond the other end squares off and takes the other side at once (08:34); after the target the other side waits for its own break
        i = x if side * (float(day.spot[x]) - far) < 0 else x + 1


ttr03, ttr03_x = _place2("TTR-03")


# ── WLE-01 Wealth Lesson: standard pivot points on NIFTY 5 minutes, a reversal candle at a level on the right side of the pivot, half at the next level, half at the following ──
META_WLE01 = dict(sid="WLE-01", name="Standard pivot points on NIFTY 5 minutes: a close below the pivot with a bearish candle (shooting star / bearish engulfing) at a level buys the put "
                  "(above it, a hammer / bullish engulfing at a level, the call); stop its other end, half at the next level, half at the following",
                  chan="Wealth Lesson", video="hzQdf5Rf0K0", tfs=(1,), limits="L3", origin="completed")


def _wle01_ctx(ctx_, picks, days, di):
    day = days[di]
    ph = _prev_hlc(days, di)                           # the previous session's high, low, close (00:40)
    if ph is None:
        return
    lv = _classic(*ph)                                 # standard pivots: P, R1-R3, S1-S3 (00:40; A)
    P = lv["P"]
    lines = sorted(lv.values())
    b = _series(days, di, 5, n_prev=0)                 # today's NIFTY 5 minutes (A: the plan's default timeframe)
    star = _star(b.o, b.h, b.l, b.c) | _engulf(b.o, b.h, b.l, b.c, -1)     # shooting star / bearish engulfing (04:18; A)
    ham = _hammer(b.o, b.h, b.l, b.c) | _engulf(b.o, b.h, b.l, b.c, 1)     # hammer / bullish engulfing (07:42; A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        c, h, l = float(b.c[j]), float(b.h[j]), float(b.l[j])
        if c < P and star[j]:                          # closed below the pivot with a bearish pattern (04:18)
            side = -1
            at = any(c < x and h >= x * (1 - TOL) for x in lines)    # its high reaches a pivot line (04:18; A)
            stop = h                                   # stop above the signal candle's high (04:18)
        elif c > P and ham[j]:                         # closed above the pivot with a bullish pattern (07:42)
            side = 1
            at = any(c > x and l <= x * (1 + TOL) for x in lines)    # its low reaches a pivot line (07:42; A)
            stop = l                                   # stop under its low (07:42)
        else:
            continue
        if not at:
            continue
        s_in = float(day.spot[d])
        risk = side * (s_in - stop)
        beyond = [x for x in lines if side * (x - s_in) > 0]
        beyond.sort(key=lambda x: side * x)            # the next lines in the trade's direction, nearest first (04:59)
        if not risk > 0 or len(beyond) < 1:
            continue
        if side * (beyond[0] - s_in) < risk:           # an important opposite level close by: nearer than the stop distance (05:39; A)
            continue
        t1 = beyond[0]
        t2 = beyond[1] if len(beyond) > 1 else None
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, t2)     # the rest at the following level (04:59), the stop above (04:18); else the desk's 15:14 (A)
        i_half = _first(day, d, i_out if i_out is not None else len(day.t) - 1, lambda s: side * (s - t1) >= 0)   # half at the next level (04:59)
        k = _atm_leg(ctx_, picks, "WLE-01", day, d, side, i_out, risk, i_half=i_half)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


wle01, wle01_x = _place2("WLE-01")


# ═══ the set's context functions and records (iv_opt.context_fns and iv_strategies read these) ══════════════════
CTX_FN = {
    "ABX-02": _abx02_ctx,
    "ALA-01": _ala01_ctx,
    "ALG-04": _alg04_ctx,
    "AOF-01": _aof01_ctx,
    "BJJ-02": _bjj02_ctx,
    "BUL-01": _bul01_ctx,
    "BUL-02": _bul02_ctx,
    "DDN-04": _ddn04_ctx,
    "DDN-05": _ddn05_ctx,
    "DDN-06": _ddn06_ctx,
    "DDN-07": _ddn07_ctx,
    "DHN-05": _dhn05_ctx,
    "DHN-06": _dhn06_ctx,
    "DHN-07": _dhn07_ctx,
    "DHS-01": _dhs01_ctx,
    "DHT-02": _dht02_ctx,
    "DHT-03": _dht03_ctx,
    "DHT-04": _dht04_ctx,
    "EQS-03": _eqs03_ctx,
    "EQS-04": _eqs04_ctx,
    "GRW-02": _grw02_ctx,
    "GRW-03": _grw03_ctx,
    "GRW-04": _grw04_ctx,
    "GTR-01": _gtr01_ctx,
    "HMA-03": _hma03_ctx,
    "HMA-04": _hma04_ctx,
    "HPL-06": _hpl06_ctx,
    "HTR-01": _htr01_ctx,
    "KML-04": _kml04_ctx,
    "KSA-01": _ksa01_ctx,
    "LMM-01": _lmm01_ctx,
    "MAM-01": _mam01_ctx,
    "MWM-06": _mwm06_ctx,
    "NMN-01": _nmn01_ctx,
    "NTP-01": _ntp01_ctx,
    "NTP-02": _ntp02_ctx,
    "P2D-03": _p2d03_ctx,
    "P2D-04": _p2d04_ctx,
    "PLE-01": _ple01_ctx,
    "PLE-02": _ple02_ctx,
    "PRB-10": _prb10_ctx,
    "PRB-11": _prb11_ctx,
    "PRB-12": _prb12_ctx,
    "RBM-01": _rbm01_ctx,
    "ROS-05": _ros05_ctx,
    "RPR-01": _rpr01_ctx,
    "SAH-03": _sah03_ctx,
    "SRI-01": _sri01_ctx,
    "SRI-02": _sri02_ctx,
    "SRI-03": _sri03_ctx,
    "SRI-04": _sri04_ctx,
    "SRI-05": _sri05_ctx,
    "SRI-06": _sri06_ctx,
    "STM-03": _stm03_ctx,
    "STP-02": _stp02_ctx,
    "STR-01": _str01_ctx,
    "TCH-06": _tch06_ctx,
    "TCH-07": _tch07_ctx,
    "TCI-04": _tci04_ctx,
    "TDD-02": _tdd02_ctx,
    "TGU-01": _tgu01_ctx,
    "THU-01": _thu01_ctx,
    "THU-02": _thu02_ctx,
    "TSA-01": _tsa01_ctx,
    "TSC-02": _tsc02_ctx,
    "TTG-01": _ttg01_ctx,
    "TTR-03": _ttr03_ctx,
    "WLE-01": _wle01_ctx,
}
SET_META = [META_ABX02, META_ALA01, META_ALG04, META_AOF01, META_BJJ02, META_BUL01, META_BUL02, META_DDN04,
            META_DDN05, META_DDN06, META_DDN07, META_DHN05, META_DHN06, META_DHN07, META_DHS01, META_DHT02,
            META_DHT03, META_DHT04, META_EQS03, META_EQS04, META_GRW02, META_GRW03, META_GRW04, META_GTR01,
            META_HMA03, META_HMA04, META_HPL06, META_HTR01, META_KML04, META_KSA01, META_LMM01, META_MAM01,
            META_MWM06, META_NMN01, META_NTP01, META_NTP02, META_P2D03, META_P2D04, META_PLE01, META_PLE02,
            META_PRB10, META_PRB11, META_PRB12, META_RBM01, META_ROS05, META_RPR01, META_SAH03, META_SRI01,
            META_SRI02, META_SRI03, META_SRI04, META_SRI05, META_SRI06, META_STM03, META_STP02, META_STR01,
            META_TCH06, META_TCH07, META_TCI04, META_TDD02, META_TGU01, META_THU01, META_THU02, META_TSA01,
            META_TSC02, META_TTG01, META_TTR03, META_WLE01]
SIDS = tuple(m["sid"] for m in SET_META)
