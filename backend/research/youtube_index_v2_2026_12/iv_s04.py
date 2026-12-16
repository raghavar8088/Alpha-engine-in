"""Index option buying, Version 2, set 04 of the 20-set plan (13 Dec 2026): the second part of the methods batches 1-3 filed incomplete because their levels or patterns are judged by eye, plus
the ones shown on Bank Nifty, coded on the recorded NIFTY
option chain exactly as batches 2-3 and the earlier sets: index-chart rules decided minute by minute on the recorder's
own NIFTY prints with the candles known closed at that minute; every order decided at minute t fills at the next recorded
minute, buys at the ask, sales at the bid. Rules are in iv_spec_s04.json (E = stated in the video, I = inferred, A =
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

SET_ID = "S04"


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


# ── ANG-04 Angel One: ADX crossed above 25, price clear of the Alligator, the first small pullback, a print above the high before it ─
META_ANG04 = dict(sid="ANG-04", name="NIFTY 5 min: ADX(14) over 25 and price 0.05% clear of the Alligator, then a print above the high before the first lower-high candle buys the ATM call (put mirrored); swing stop, 1:2, trail",
                  chan="Angel One", video="29hrdG83WtM", tfs=(1,), limits="L3", origin="completed")

ANG04_ADX = 25.0                        # ADX line (01:33)
ANG04_CLEAR = 0.0005                    # "a little away, not touching": more than 0.05% beyond the farthest line (A: the plan's near zone)


def _ang04_scan(day, ist, i0, i1, lvl, side):
    """The first print in (i0, i1] beyond lvl, from 09:30 and before 15:00 (A: the window); None if none."""
    for i in range(i0 + 1, min(i1, len(day.t) - 1) + 1):
        if int(ist[i]) >= B2_LAST_ENTRY:
            return None
        s = float(day.spot[i])
        if int(ist[i]) >= T(9, 30) and np.isfinite(s) and side * (s - lvl) > 0:
            return i
    return None


def _ang04_trail(day, b, bars, n, side, s_in, stop0, R, i_in, tgt):
    """The plan's trail (like _trail1r, but starting at the entry print): the first stop until a close at +1R, then
    max(entry, best close - 1R), never back; the first print at the stop or at the target. A close is used only from
    the print at which it is known."""
    stop, best, on = float(stop0), None, False
    i_from = i_in
    for jj, dd in bars[n + 1:]:
        x = _first(day, i_from, dd, lambda s, st=stop: side * (s - st) <= 0 or side * (s - tgt) >= 0)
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
    return _first(day, i_from, len(day.t) - 1, lambda s, st=stop: side * (s - st) <= 0 or side * (s - tgt) >= 0)


def _ang04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (00:46); earlier sessions warm up ADX and the Alligator (A)
    if int((b.off < 0).sum()) < 40:
        return
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    adx, _p, _m = I.adx(b, 14)                         # ADX 14 (A: the platform default)
    jaw, teeth, lips = I.alligator(b)                  # Williams Alligator 13/8, 8/5, 5/3 on (high + low) / 2 (A: the platform default)
    hi_l = np.fmax(np.fmax(jaw, teeth), lips)
    lo_l = np.fmin(np.fmin(jaw, teeth), lips)
    fin = np.isfinite(adx) & np.isfinite(jaw) & np.isfinite(teeth) & np.isfinite(lips)
    on = np.zeros(len(adx), bool)                      # ADX at or above 25 having crossed up from below 25 and not under it since (01:33; A)
    for q in range(1, len(adx)):
        on[q] = bool(np.isfinite(adx[q]) and adx[q] >= ANG04_ADX and (on[q - 1] or (np.isfinite(adx[q - 1]) and adx[q - 1] < ANG04_ADX)))
    ok = {1: on & fin & (b.l > hi_l * (1 + ANG04_CLEAR)),        # the candle's low clear above the highest line (03:09; A)
          -1: on & fin & (b.h < lo_l * (1 - ANG04_CLEAR))}       # a put: its high clear below the lowest line (A)
    trades, busy, last = 0, -1, None
    run = {1: False, -1: False}                        # a valid candle (S) was seen and every candle since is valid
    armed = None                                       # (side, trigger = the high (low) before the pullback candle)
    i_prev = -1                                        # prints up to here are scanned

    def take(n_last, i_in, side, trig):
        nonlocal trades, busy, last
        j = bars[n_last][0] if n_last >= 0 else None
        if j is None or i_in <= busy:
            return
        s_in = float(day.spot[i_in])
        stop = _swing_stop(b, j, side, s_in)           # the last confirmed 5-bar swing (03:35; A: the plan's swing stop)
        R = side * (s_in - stop)
        if not R > 0:
            return
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
            return                                     # the desk cannot buy back a contract in the minute its sale fills
        tgt = s_in + 2 * side * R                      # 1:2 (03:41)
        i_out = _ang04_trail(day, b, bars, n_last, side, s_in, stop, R, i_in, tgt)   # trail after +1R (06:08; A), else the desk's 15:14
        k = _atm_leg(ctx_, picks, "ANG-04", day, i_in, side, i_out, R)   # the current weekly ATM call / put (A)
        if k is None:
            return
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k

    for n, (j, d) in enumerate(bars):
        if trades >= 3:
            break
        if armed is not None:                          # prints before this candle's close: the trigger (03:35, 04:02)
            sd, trig = armed
            i_in = _ang04_scan(day, ist, i_prev, d - 1, trig, sd)
            if i_in is not None:
                armed = None
                nl = max((q for q in range(n) if bars[q][1] <= i_in), default=-1)
                take(nl, i_in, sd, trig)
                if trades >= 3:
                    break
        i_prev = max(i_prev, d - 1)
        if int(ist[d]) >= B2_LAST_ENTRY:
            break
        for sd in (1, -1):
            v = bool(ok[sd][j])
            if not v:
                run[sd] = False
                if armed is not None and armed[0] == sd:
                    armed = None                       # a candle without the conditions cancels the setup before the trigger (A)
                continue
            if d <= busy:
                armed = None if armed is not None and armed[0] == sd else armed
                run[sd] = True
                continue
            if run[sd] and armed is None and j >= 1 and int(b.off[j - 1]) == 0 and sd * (float(b.h[j] if sd > 0 else b.l[j]) - float(b.h[j - 1] if sd > 0 else b.l[j - 1])) < 0:
                # the first small pullback after a valid candle: a lower high (higher low for a put) (04:02; A)
                armed = (sd, float(b.h[j - 1] if sd > 0 else b.l[j - 1]))
            run[sd] = True
    if armed is not None and trades < 3:               # still waiting after the last closed candle: the prints that follow
        sd, trig = armed
        i_in = _ang04_scan(day, ist, i_prev, len(day.t) - 1, trig, sd)
        if i_in is not None:
            nl = max((q for q in range(len(bars)) if bars[q][1] <= i_in), default=-1)
            take(nl, i_in, sd, trig)


ang04, ang04_x = _place2("ANG-04")


# ── AOL-01 Art of Option Learning (Ghanshyam): the day opens between the previous low and close (or close and high); the first close out of that zone is the trade ─
META_AOL01 = dict(sid="AOL-01", name="NIFTY 5 min: open inside the previous low-close or close-high zone (45 points max); first close above it buys the ATM call, below it the put; stop the candle's other end, next previous level or 1:2",
                  chan="Art of Option Learning (Ghanshyam)", video="qrsZS1emKZ0", tfs=(1,), limits="L3", origin="moved+completed")

AOL01_ZONE = 45.0                       # his "100 points or less" on Bank Nifty, moved to NIFTY by the plan's 0.45 ratio, rounded to 5 (10:18; A)


def _aol01_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # yesterday's high, low and close (12:45; the close is the last print, the 15:30 one)
    b = _series(days, di, 5, n_prev=0)                 # 5 minutes (24:51): his "2-3 minutes" is the close of a 5-minute candle (A)
    bars, ist = _closed_today(b), _ist_min(day)
    if p is None or not bars or int(ist[0]) != T(9, 15):
        return
    H, L, C = p
    O = float(b.o[0])                                  # the day's open: the first print
    if L <= O <= C and C - L <= AOL01_ZONE:           # the open between the low and the close (A: zone A)
        D, U, up_tgt, dn_tgt = L, C, H, None
    elif C <= O <= H and H - C <= AOL01_ZONE:        # the open between the close and the high (zone B); at O = C zone B is used first (A)
        D, U, up_tgt, dn_tgt = C, H, None, L
    else:
        return                                         # no zone, no trade that day (A)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        c = float(b.c[j])
        side = 1 if c > U else -1 if c < D else 0      # whichever side it comes out of, that side (11:01)
        if not side:
            continue
        stop = float(b.l[j] if side > 0 else b.h[j])   # the signal candle's other end (A: no stop stated)
        risk = side * (c - stop)
        tgt = up_tgt if side > 0 else dn_tgt           # the previous high / low next in line (14:30; A)
        if tgt is None or side * (tgt - c) <= 0:
            tgt = c + 2 * side * risk                  # no level ahead: twice the stop (A: 1:2)
        if risk > 0 and d > busy:                      # only the first exit from the zone counts for the day (A), traded or not
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                break                                  # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop, tgt)   # else the desk's 15:14 (A)
            k = _atm_leg(ctx_, picks, "AOL-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
        break


aol01, aol01_x = _place2("AOL-01")


# ── APT-02 Apna Trader: EMA 9 crossing EMA 20 and RSI 14 crossing 50 the same way within 3 candles, bought at that close; swing stop, 1.5R, RSI 75 / 25 exit ─
META_APT02 = dict(sid="APT-02", name="NIFTY 3 min: EMA 9 crossing EMA 20 and RSI(14) crossing 50 the same way within 3 candles buys the ATM call (put) at that close; swing stop, target 1.5x the stop distance, out at an RSI close of 75 (25)",
                  chan="Apna Trader", video="f9e8q2U-Ow4", tfs=(1,), limits="L3", origin="completed")

APT02_WITHIN = 3                        # the two crosses within 3 closed candles of each other (A: our number)
APT02_MULT = 1.5                        # target 1.5 x the stop distance (06:13; A: the first of "1.5 or 2")


def _apt02_cross(x, y, side):
    """True at bar q when x crossed y in direction side at q: beyond it at q, not beyond it at q - 1."""
    d = side * (np.asarray(x, float) - np.asarray(y, float))
    out = np.zeros(len(d), bool)
    out[1:] = (d[1:] > 0) & (d[:-1] <= 0)
    return out


def _apt02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=3)                 # 3-minute candles (05:33; A: the first timeframe he names)
    if int((b.off < 0).sum()) < 40:
        return
    bars, ist = _closed_today(b), _ist_min(day)
    if not bars:
        return
    e9, e20 = I.ema(b.c, 9), I.ema(b.c, 20)            # EMA 9 and 20 (04:12; A: the 9 of "9 or 10")
    rs = np.asarray(I.rsi(b.c, 14), float)             # RSI 14 (01:25)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries from 09:20 to 15:00 (07:38), 3 trades a day (A)
            break
        if int(ist[d]) < T(9, 20) or d <= busy or j < 3 or not np.isfinite(rs[j]):
            continue
        for side in (1, -1):
            if side * (e9[j] - e20[j]) <= 0 or side * (rs[j] - 50.0) <= 0:   # EMA 9 beyond EMA 20 and RSI beyond 50 on this candle (04:53)
                continue
            ce, cr = _apt02_cross(e9, e20, side), _apt02_cross(rs, np.full(len(rs), 50.0), side)
            span = range(j - APT02_WITHIN + 1, j + 1)
            if not (any(ce[q] for q in span) and any(cr[q] for q in span) and (ce[j] or cr[j])):
                continue                               # both crossed within the last 3 candles, the later one on this candle (A)
            c = float(b.c[j])
            stop = _swing_stop(b, j, side, c)          # "the base behind the entry" (06:57; A: the plan's swing stop)
            risk = side * (c - stop)
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_sp = _spot_exit(day, d, side, stop, c + APT02_MULT * side * risk)   # stop, or 1.5 x the gap (06:13)
            i_rs = _next_close(bars, n, lambda q: side * (rs[q] - (75.0 if side > 0 else 25.0)) >= 0)   # an RSI close at 75 (25) (07:38; A: on a close)
            outs = [x for x in (i_sp, i_rs) if x is not None]
            i_out = min(outs) if outs else None        # else the desk's 15:14
            k = _atm_leg(ctx_, picks, "APT-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            break


apt02, apt02_x = _place2("APT-02")


# ── BTS-01 BTST & STBT: Tradetron MACD version 2.0 - a fresh 1-minute MACD cross with Stochastic %K over %D and a print beyond that candle's high (low) buys the ATM call (put); +10 / -9 premium points, 10 entries, day limits ──
META_BTS01 = dict(sid="BTS-01", name="NIFTY 1-min MACD 2.0: fresh MACD cross up, %K over %D, a print over that candle's high buys the ATM call (mirror: put); out +10 / -9 premium points or reverse cross; 10 entries; day limits +Rs 2,000 / -1,600",
                  chan="BTST & STBT", video="gmv0OOK4ad8", tfs=(1,), limits="FREE", origin="completed")

BTS01_FIRST, BTS01_LAST = T(9, 30), T(14, 59)   # "time greater than 9:30 and less than 14:59" (09:28): prints 09:31 to 14:58
BTS01_MAX = 10                                  # at most 10 entries a day (10:07)
BTS01_TGT, BTS01_STOP = 10.0, 9.0               # +10 target, 9 points stop (17:07; A: the points are on the option's premium)
BTS01_LOT = 65                                  # the day limits are rupees per lot of 65 (A: the desk's lot)
BTS01_UP, BTS01_DN = 2000.0 / BTS01_LOT, -1600.0 / BTS01_LOT      # +Rs 2,000 / -Rs 1,600 a day (20:35) as premium points per lot (A)


def _bts01_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _bts01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    P, snap = [], []                            # NIFTY's prints: the two earlier sessions first (indicator warm-up), then today's
    for k in range(max(0, di - 2), di + 1):
        sp = np.asarray(days[k].spot, float)
        ix = np.flatnonzero(np.isfinite(sp))
        P.extend(sp[ix].tolist())
        if k == di:
            snap = ix.tolist()
    P = np.asarray(P, float)
    n0 = len(P) - len(snap)
    if n0 < 60 or not snap:
        return
    # (A) a 1-minute candle is read as its body (the plan's 16 Dec default): open = the previous print, close = this print, high / low = the higher / lower of the two
    O_ = np.r_[P[0], P[:-1]]
    H_, L_ = np.maximum(O_, P), np.minimum(O_, P)
    macd, sg, _h = I.macd(P, 12, 26, 9)         # MACD (12, 26, 9) (A: the platform default; the captions do not read the numbers)
    K, D = I.stochastic(type("_Bts01B", (), dict(h=H_, l=L_, c=P)), 14, 3, 3)   # Stochastic (14, 3, 3) (A)
    trades, free_any, free_key, real, stop_day = 0, -1, {}, 0.0, False
    for t, i in enumerate(snap):
        if stop_day or trades >= BTS01_MAX:
            break
        if not (BTS01_FIRST < int(ist[i]) < BTS01_LAST) or i <= free_any:      # one position at a time (A)
            continue
        a = n0 + t
        if not (np.all(np.isfinite([macd[a - 2], sg[a - 2], macd[a - 1], sg[a - 1], K[a - 1], D[a - 1]]))):
            continue
        hi1, lo1 = max(P[a - 2], P[a - 1]), min(P[a - 2], P[a - 1])           # the last closed candle's high / low (08:49)
        if macd[a - 2] < sg[a - 2] and macd[a - 1] > sg[a - 1] and K[a - 1] > D[a - 1] and P[a] > hi1:     # (09:40, 09:51, 08:49)
            side = 1
        elif macd[a - 2] > sg[a - 2] and macd[a - 1] < sg[a - 1] and K[a - 1] < D[a - 1] and P[a] < lo1:   # the put set is the mirror (12:34)
            side = -1
        else:
            continue
        key = _key(day, _atm(day, i), "C" if side > 0 else "P")   # (A) the current weekly ATM option
        if key is None or i <= free_key.get(key, -1):             # never in the minute the same contract's sale fills
            continue
        m = _mids(day, key)
        x = _bts01_next(ist, m, i)
        if x is None:
            continue
        E = float(ask(day, key, x))             # the price paid
        if not (np.isfinite(E) and E > 0):
            continue
        y, why = None, None
        for tq in range(t + 1, len(snap)):
            q = snap[tq]
            if q < x:
                continue
            aq = n0 + tq
            mark = float(bid(day, key, q))
            if np.isfinite(mark) and not (BTS01_DN < real + mark - E < BTS01_UP):       # day limit on closed trades plus the open one (20:35)
                y, why = q, "day"
                break
            if np.isfinite(m[q]) and (m[q] >= E + BTS01_TGT or m[q] <= E - BTS01_STOP):  # +10 target / 9 points stop (17:07)
                y, why = q, "px"
                break
            if side > 0 and macd[aq - 2] > sg[aq - 2] and macd[aq - 1] < sg[aq - 1]:    # the reverse MACD cross (16:53)
                y, why = q, "x"
                break
            if side < 0 and macd[aq - 2] < sg[aq - 2] and macd[aq - 1] > sg[aq - 1]:
                y, why = q, "x"
                break
        z = None if y is None else _bts01_next(ist, m, y)
        if z is not None:
            sold = float(bid(day, key, z))
            real += (sold if np.isfinite(sold) else float(m[z])) - E
        _leg(ctx_, picks, "BTS-01", day, key, day.t[i], None if y is None else day.t[y], frac=0.95,
             risk_frac=min(max(BTS01_STOP / E, MIN_RISK_FRAC), 0.95))
        trades += 1
        free_any = len(day.t) if y is None else y
        free_key[key] = len(day.t) if z is None else z
        if why == "day" or not BTS01_DN < real < BTS01_UP:
            stop_day = True                     # the day's profit or loss limit ends the day's trading (20:03)


bts01, bts01_x = _place2("BTS-01")


# ── CAK-01 Coach Aman Kumar: 15-minute RSI holding 60 (40) with a pullback to the 13 EMA, then the first green (red) 5-minute candle's high (low) bought ─
META_CAK01 = dict(sid="CAK-01", name="NIFTY 15 min: RSI(14) holding 60-63 and a red candle pulling back to the 13 EMA and closing above it; the first green 5-min candle's high bought, stop its low, 1:2, 60 min (puts mirror at 40)",
                  chan="Coach Aman Kumar", video="YYw4c_4AtAY", tfs=(1,), limits="L3", origin="moved+completed")

CAK01_BAND = 3.0                        # "RSI holds 60": between 60 and 63, and none of the last 3 candles under 60 (A: our band; puts 37-40, none over 40)
CAK01_ARM = 3                           # the trigger candle is one of the next 3 five-minute candles; its high stands for 3 more (A)
CAK01_HOLD = 60                         # the trade is completed within about an hour (03:04; A: out after 60 minutes)


def _cak01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=4)                # the setup on the 15-minute chart (01:37); earlier sessions warm up RSI and the EMAs (A)
    if int((b.off < 0).sum()) < 50:
        return
    f = _series(days, di, 5, n_prev=0)                 # the trigger on the 5-minute chart (01:59)
    bars, fb, ist = _closed_today(b), _closed_today(f), _ist_min(day)
    if not bars or not fb:
        return
    rs = np.asarray(I.rsi(b.c, 14), float)             # RSI 14 (A: the platform default)
    e13, e50 = I.ema(b.c, 13), I.ema(b.c, 50)          # the 13 EMA (00:42); the 50 EMA for the put side's downtrend (A: the plan's trend default)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        s0 = int(b.start[j])
        if s0 < T(9, 15) or s0 + 15 > T(14, 30) or trades >= 3:   # setup candles closing 09:30 to 14:30, 3 trades a day (A)
            continue
        if j < 3 or not (np.isfinite(rs[j]) and np.isfinite(e13[j])):
            continue
        o, h, l, c = (float(x[j]) for x in (b.o, b.h, b.l, b.c))
        for side in (1, -1):
            if side > 0:
                ok = (o > c and l <= e13[j] and c > e13[j]                       # a red candle pulls back to the 13 EMA and closes above it (01:59; A: pullback to an average)
                      and 60.0 <= rs[j] <= 60.0 + CAK01_BAND and rs[j - 2:j + 1].min() >= 60.0)   # RSI has come down to 60 and holds it (00:42, 01:37; A: our band)
            else:
                ok = (c > o and h >= e13[j] and c < e13[j] and c < e50[j]        # a green candle rejected at the EMA, NIFTY under its 50 EMA (06:32; A)
                      and 40.0 - CAK01_BAND <= rs[j] <= 40.0 and rs[j - 2:j + 1].max() <= 40.0)
            if not ok:
                continue
            t5 = [(q, dq) for q, dq in fb if s0 + 15 <= int(f.start[q]) < s0 + 15 + 5 * CAK01_ARM]
            t = next(((q, dq) for q, dq in t5 if side * (float(f.c[q]) - float(f.o[q])) > 0), None)   # the first green (red) 5-minute candle (01:59; A)
            if t is None:
                continue
            q, dq = t
            lvl = float(f.h[q] if side > 0 else f.l[q])
            stop = float(f.l[q] if side > 0 else f.h[q])   # the small trigger candle's stop (04:03)
            until = int(f.start[q]) + 5 + 5 * CAK01_ARM    # its high stands for the next 3 five-minute candles (A)
            i_in = next((i for i in range(dq + 1, len(day.t)) if int(ist[i]) < until and int(ist[i]) < B2_LAST_ENTRY
                         and np.isfinite(day.spot[i]) and side * (float(day.spot[i]) - lvl) > 0), None)   # buy above its high (02:05)
            if i_in is None or i_in <= busy or trades >= 3:
                continue
            s_in = float(day.spot[i_in])
            risk = side * (s_in - stop)
            if not risk > 0:
                continue
            if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_ex = _spot_exit(day, i_in, side, stop, s_in + 2 * side * risk)   # 1:2 (03:15; A: the first of "1:2 or 1:3")
            i_t = next((i for i in range(i_in + 1, len(day.t)) if int(ist[i]) >= int(ist[i_in]) + CAK01_HOLD), None)   # out within an hour (03:04)
            outs = [x for x in (i_ex, i_t) if x is not None]
            i_out = min(outs) if outs else None        # else the desk's 15:14
            k = _atm_leg(ctx_, picks, "CAK-01", day, i_in, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            break


cak01, cak01_x = _place2("CAK-01")


# ── CAU-01 CA Akshatha Udupa: EMA 10 / 20 cross with Supertrend agreeing, the later pullback candle that holds EMA 10 buys; the Supertrend flip is the exit ─
META_CAU01 = dict(sid="CAU-01", name="NIFTY 15 min: EMA 10/20 cross with Supertrend (10, 3) agreeing and a 0.25 ATR gap; a later candle dipping to EMA 10 and closing back beyond it buys the ATM call (put mirrored); out when Supertrend flips",
                  chan="CA Akshatha Udupa", video="tGohbtv4ICY", tfs=(1,), limits="L3", origin="completed")

CAU01_GAP = 0.25                        # "a very good distance" between the EMAs after the cross: at least 0.25 x ATR(14) (05:43; A: the plan's measure)


def _cau01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=6)                # NIFTY 15 minutes (01:57); earlier sessions carry an armed setup into today (03:37; A)
    if int((b.off < 0).sum()) < 40:
        return
    ist = _ist_min(day)
    e10, e20 = I.ema(b.c, 10), I.ema(b.c, 20)          # EMA 10 and EMA 20 (00:51)
    _line, dirn = I.supertrend(b, 10, 3.0)             # Supertrend at its default 10, 3 (00:57)
    atr = _atr14(b)
    bars = _closed_today(b)
    pos = {j: n for n, (j, _d) in enumerate(bars)}
    trades, busy, last = 0, -1, None
    armed = 0                                          # +1 / -1: a cross with Supertrend agreeing is waiting for its pullback; 0 none
    for j in range(1, len(b.c)):
        today = int(b.off[j]) == 0
        if today and j not in pos:
            break                                      # a candle still forming (or without a decision) is not used
        if not (np.isfinite(e20[j]) and np.isfinite(e20[j - 1]) and np.isfinite(atr[j])):
            continue
        st = int(dirn[j])
        if armed and (armed * (e10[j] - e20[j]) < 0 or st == -armed):
            armed = 0                                  # cancelled when the EMAs cross back or Supertrend flips before the entry (A)
        s0 = int(b.start[j])
        if armed and T(9, 30) <= s0 <= T(14, 45):      # not the first candle (08:52); signal candles 09:30 to 14:45, none around 15:00 (06:29; A)
            sd = armed
            c = float(b.c[j])
            if (sd * (e10[j] - e20[j]) >= CAU01_GAP * atr[j]                                   # the EMAs have opened a gap (05:43)
                    and ((float(b.l[j]) <= e10[j]) if sd > 0 else (float(b.h[j]) >= e10[j]))   # the candle dips to EMA 10 (04:12)
                    and sd * (c - e10[j]) > 0 and st == sd):                                   # and closes back beyond it, Supertrend agreeing (09:18; A)
                armed = 0                              # one entry per armed setup, traded or not (A)
                if today and trades < 3:
                    d = int(b.dec[j])
                    risk = sd * (c - float(_line[j]))  # the Supertrend line is the stop (05:00); it sizes the position
                    if d > busy and risk > 0 and int(ist[d]) < B2_LAST_ENTRY and not (
                            last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if sd > 0 else "P") == last):
                        i_out = _next_close(bars, pos[j], lambda q, sd=sd: int(dirn[q]) == -sd)   # out when Supertrend turns the other colour (10:31), else 15:14
                        k = _atm_leg(ctx_, picks, "CAU-01", day, d, sd, i_out, risk)   # the current weekly ATM call / put at the next candle's open (A)
                        if k is not None:
                            trades += 1
                            busy, last = (i_out if i_out is not None else len(day.t)), k
        if (e10[j] - e20[j]) * (e10[j - 1] - e20[j - 1]) <= 0 and e10[j] != e20[j]:   # a cross at this candle (02:11)
            sd = 1 if e10[j] > e20[j] else -1
            armed = sd if st == sd else 0              # a cross against the Supertrend colour arms nothing (02:48, 03:01)


cau01, cau01_x = _place2("CAU-01")


# ── ECU-01 Ecom Udaan: a closed 5-minute NIFTY candle beyond the 09:15-09:30 range with a tiny wick, the ATM option above its own VWAP; entry on a print beyond the candle's high (low), stop its other end, 1:2 ──
META_ECU01 = dict(sid="ECU-01", name="Ecom Udaan: a 5-minute NIFTY candle breaking the 9:15-9:30 range with a tiny wick, the ATM option above its own VWAP; a print beyond its high (low) buys the call (put); stop its other end, 1:2; 9:30-11:00 and 13:30-15:00",
                  chan="Ecom Udaan", video="RmkQUmRuwwQ", tfs=(1,), limits="L3", origin="completed")

ECU01_WICK = 0.10                               # "no upper wick or a very small one" (09:50): at most 10% of the candle's range (A: the plan's marubozu limit)
ECU01_WIN = ((T(9, 30), T(11, 0)), (T(13, 30), T(15, 0)))   # he trades 9:30-11:00 and the second wave 13:30-15:00 (01:39, 02:26, 11:16); nothing new from 15:00 (10:42)
ECU01_MORNING, ECU01_DAY = 2, 3                 # at most two trades in the morning (07:20); 3 a day in all (A)


def _ecu01_vwap(day, key):
    """The option's session VWAP from 09:15 = the running sum of mid x the minute's traded volume over the running volume, one value per
    snapshot (A: the recorded volume, which runs about a minute behind); NaN while no volume has traded."""
    m, v = _mids(day, key), _minute_vol(day, key)
    ok = np.isfinite(m)
    pv, vv = np.cumsum(np.where(ok, m * v, 0.0)), np.cumsum(np.where(ok, v, 0.0))
    return m, np.where(vv > 0, pv / np.where(vv > 0, vv, 1.0), np.nan)


def _ecu01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    b = _series(days, di, 5, n_prev=0)         # NIFTY 5-minute candles of today (A: built from the one print a minute)
    bars = _closed_today(b)
    if len(bars) < 4 or [int(b.start[q]) for q, _d in bars[:3]] != [T(9, 15), T(9, 20), T(9, 25)]:
        return                                  # the three candles 09:15-09:30 must all be there (A)
    q3 = [q for q, _d in bars[:3]]
    ORH, ORL = float(max(b.h[q] for q in q3)), float(min(b.l[q] for q in q3))   # the high and low of those three candles (04:27)
    trades, busy, last = [0, 0], -1, None
    cache, run, run_w, used = {}, 0, None, False

    def window(ist_):
        return next((w for w, (a_, z_) in enumerate(ECU01_WIN) if a_ <= ist_ < z_), None)

    for n in range(3, len(bars)):               # from the candle that starts 09:30 (01:53: no trade before 09:30)
        j, d = bars[n]
        o, h, l, c = (float(x[j]) for x in (b.o, b.h, b.l, b.c))
        side = 1 if c > ORH else -1 if c < ORL else 0            # a close beyond the range (05:50); the sell side is the mirror (10:29)
        w = window(int(b.start[j]))
        if side != run:                         # the candle that breaks the range; a close back inside ends the break (05:50, 09:53)
            run, run_w, used = side, w, False
        if not side or used or w is None or w != run_w:          # the break itself must come inside the window, one trade a break (09:15; A)
            continue
        if int(ist[d]) >= ECU01_WIN[w][1] or sum(trades) >= ECU01_DAY or (w == 0 and trades[0] >= ECU01_MORNING):
            continue
        if d <= busy:                           # one position at a time (A)
            continue
        rng = max(h - l, 1e-9)
        if (h - max(o, c) if side > 0 else min(o, c) - l) > ECU01_WICK * rng:    # no wick beyond the body, or a very small one; else the next candle is watched (09:50; A)
            continue
        key = _key(day, _atm(day, d), "C" if side > 0 else "P")  # the ATM option at the breakout candle's close (A)
        if key is None:
            continue
        if key not in cache:
            cache[key] = _ecu01_vwap(day, key)
        m, vw = cache[key]
        if not (np.isfinite(m[d]) and np.isfinite(vw[d]) and m[d] > vw[d]):    # its premium above its own VWAP (05:50; A: VWAP on the option's chart)
            continue
        hi, lo = h, l
        t_to = min(int(b.start[j]) + 9, ECU01_WIN[w][1] - 1)     # the order lives the next 5-minute candle only (A)
        i_e = None
        for i in range(d + 1, len(day.t)):
            if int(ist[i]) > t_to:
                break
            s = float(day.spot[i])
            if np.isfinite(s) and side * (s - (hi if side > 0 else lo)) >= 0:   # the first print at or beyond the candle's high (low) (06:21)
                i_e = i
                break
        if i_e is None:
            continue
        s_e = float(day.spot[i_e])
        stop = lo if side > 0 else hi                            # stop under the candle's low (above its high) (06:21)
        risk = side * (s_e - stop)
        if not risk > 0:
            continue
        if last is not None and key == last and i_e <= busy + 1:
            continue                            # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i_e, side, stop, s_e + 2 * side * risk)    # target 1:2 (06:24); else the desk's 15:14 (A)
        k_ = _leg_key(ctx_, picks, "ECU-01", day, key, i_e, i_out, risk)
        if k_ is None:
            continue
        trades[w] += 1
        used = True                             # another trade needs a new break of the range (A)
        busy, last = (i_out if i_out is not None else len(day.t)), k_


ecu01, ecu01_x = _place2("ECU-01")


# ── EQD-01 Equity Decode: 1-minute RSI 20 over RSI 100, Supertrend agreeing, RSI 20 crossing back through its 14-period average, stop at the Supertrend, 1:2 ─
META_EQD01 = dict(sid="EQD-01", name="NIFTY 1 min: RSI(20) above RSI(100), Supertrend (10, 3) green 3+ candles, ADX 20+, RSI(20) crossing up through its 14-average buys the ATM call at the close (put mirrored); stop the Supertrend line, 1:2",
                  chan="Equity Decode", video="cFekF2qg328", tfs=(1,), limits="L3", origin="completed")

EQD01_ADX = 20.0                        # no trade while ADX (14) is under 20 (04:46; A: the plan's sideways default)
EQD01_AGE = 3                           # the Supertrend colour must have held for at least 3 closed candles (05:40; A: our number)


def _eqd01_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _series(days, di, 1, n_prev=2)                 # 1-minute chart (00:30); earlier sessions warm up RSI 100 (A)
    if int((p.off < 0).sum()) < 150:
        return
    c = np.asarray(p.c, float)
    o = np.r_[c[:1], c[:-1]]                           # a 1-minute candle is read as its body: open = the previous minute's print (A: the desk's 1-minute rule)
    b = type("_Eqd01B", (), dict(o=o, h=np.maximum(o, c), l=np.minimum(o, c), c=c))
    bars, ist = _closed_today(p), _ist_min(day)
    if not bars:
        return
    r20, r100 = np.asarray(I.rsi(c, 20), float), np.asarray(I.rsi(c, 100), float)   # RSI 20 and RSI 100 on closes (01:30)
    ma = np.asarray(I.sma(r20, 14), float)             # the red line: a 14-period average of RSI 20 (03:34)
    line, dirn = I.supertrend(b, 10, 3.0)              # Supertrend at its default 10, 3 (A: no settings given)
    adx, _pp, _mm = I.adx(b, 14)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) < T(9, 20) or int(ist[d]) > T(14, 45) or trades >= 3:   # signals 09:20 to 14:45, 3 trades a day (A)
            continue
        if j < 2 or d <= busy or not (np.isfinite(r20[j]) and np.isfinite(r100[j]) and np.isfinite(ma[j]) and np.isfinite(ma[j - 1])
                                      and np.isfinite(adx[j]) and np.isfinite(line[j])):
            continue
        if adx[j] < EQD01_ADX:                         # a sideways market: no trade (04:59)
            continue
        side = 1 if r20[j] > r100[j] else -1 if r20[j] < r100[j] else 0   # RSI 20 over RSI 100 only longs, under it only shorts (03:34)
        if not side or int(dirn[j]) != side or any(int(dirn[q]) != side for q in range(j - EQD01_AGE + 1, j + 1)):
            continue                                   # Supertrend green (red) and not new (04:19, 05:40)
        if not (side * (r20[j] - ma[j]) > 0 and side * (r20[j - 1] - ma[j - 1]) <= 0):
            continue                                   # RSI 20 first on the other side of its average, then crossing back on this candle (04:19)
        s_in = float(c[j])                             # the entry at the cross candle's close (04:19; A)
        stop = float(line[j])                          # stop at the Supertrend line (04:19; A: no buffer)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # target 1:2 (04:19), else the desk's 15:14
        k = _atm_leg(ctx_, picks, "EQD-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


eqd01, eqd01_x = _place2("EQD-01")


# ── EQS-02 EQUITY STAR: the 09:15-09:45 range, then a three-candle body fair value gap at that range on 5 minutes; a touch of the third candle's high (low) is bought ─
META_EQS02 = dict(sid="EQS-02", name="NIFTY 5 min: after the 09:15-09:45 range, a three-candle body fair value gap at its high or low; a touch of the third candle's high (low) buys the ATM call (put); stop the first candle's close, 2R, to 10:15",
                  chan="EQUITY STAR", video="kpoMjIMhSwk", tfs=(1,), limits="L3", origin="completed")

EQS02_LAST = T(10, 15)                  # entries to 10:15: his "morning hour" read as 09:45 to 10:15 (20:36; A)


def _eqs02_ctx(ctx_, picks, days, di):
    day = days[di]
    rg = _orb(day, 30)                                 # the 30-minute candle 09:15-09:45: its high and low (08:34, 08:46)
    b = _series(days, di, 5, n_prev=0)                 # the 5-minute chart (08:59)
    bars, ist = _closed_today(b), _ist_min(day)
    if rg is None or not bars:
        return
    hi, lo, _dr = rg
    for n, (j, d) in enumerate(bars):
        if j < 2 or int(b.start[j - 2]) < T(9, 45) or int(ist[d]) >= EQS02_LAST:   # all three candles open at or after 09:45; to 10:15 (A)
            continue
        c1, c3 = j - 2, j
        for side in (1, -1):
            if not (side * (float(b.c[c1]) - float(b.o[c1])) > 0 and side * (float(b.c[c3]) - float(b.o[c3])) > 0):
                continue                               # the first and third candles of the gap's colour, the middle one any (03:32)
            if _fvg(b, j, side, body=True) is None:    # the body gap: the first candle's close to the third candle's open (25:15, 25:21)
                continue
            near = any(float(b.h[q]) >= hi * (1 - TOL) or float(b.l[q]) <= lo * (1 + TOL) for q in (c1, j - 1, c3))
            if not near:                               # the gap must sit at the 30-minute high or low (14:03; A: the plan's 0.05% near zone)
                continue
            stop = float(b.c[c1])                      # the stop stays at the gap: the first candle's close (19:54, 26:42; A)
            lvl = float(b.h[j] if side > 0 else b.l[j])   # the third candle's high (low): bought on the touch (18:42, 25:50)
            dc = next((dq for q, dq in bars[n + 1:] if side * (float(b.c[q]) - stop) < 0), None)   # a close beyond the stop first cancels it (A)
            i_in = next((i for i in range(d + 1, len(day.t)) if int(ist[i]) < EQS02_LAST and (dc is None or i < dc)
                         and np.isfinite(day.spot[i]) and side * (float(day.spot[i]) - lvl) >= 0), None)   # no wait for a close (12:24)
            s_in = float(day.spot[i_in]) if i_in is not None else 0.0
            risk = side * (s_in - stop)
            if i_in is not None and risk > 0:
                i_out = _spot_exit(day, i_in, side, stop, s_in + 2 * side * risk)   # target twice the stop distance (26:57), else the desk's 15:14
                _atm_leg(ctx_, picks, "EQS-02", day, i_in, side, i_out, risk)   # the current weekly ATM call / put (A)
            return                                     # the first gap of the day is the only trade (20:36), traded or not (A)


eqs02, eqs02_x = _place2("EQS-02")


# ── FTS-01 Fearless Trader Shivam: the FTS Open strategy - yesterday's high, low, close and last swing; a retest after a break or a trap reversal, never a direct breakout ─
META_FTS01 = dict(sid="FTS-01", name="NIFTY 5 min to 12:00: previous day's high, low, close and swing; a retest after a break or a trap back through a level buys past the signal candle's end; stop the level's far side, 1:2, 2 trades",
                  chan="Fearless Trader Shivam", video="p-6BDQWo5tY", tfs=(1,), limits="L3", origin="completed")

FTS01_LAST = T(12, 0)                   # the opening session only: no entry and no position after 12:00 (23:31; A: his latest time)
FTS01_WAIT = 3                          # the break of the signal candle's end must come within the next 3 candles (A)


def _fts01_levels(days, di):
    """Yesterday's high, low and close, and the swing near its close: the previous session's newest confirmed 5-bar fractal
    on 5 minutes, kept only when more than 0.05% from the other three (A); [] when yesterday is missing."""
    p = _prev_hlc(days, di)
    if p is None:
        return []
    lv = [float(p[0]), float(p[1]), float(p[2])]
    b = _series(days, di, 5, n_prev=1)
    old = np.flatnonzero(b.off < 0)
    if len(old):
        j = int(old[-1])
        cand = [x for hi in (True, False) for x in _frac_list(b, j, hi)[:1] if int(b.off[x[0]]) < 0]
        if cand:
            sw = max(cand)[1]                          # the newer of the last fractal high and low (the one nearer the close)
            if all(abs(sw - x) > TOL * x for x in lv):
                lv.append(float(sw))
    return lv


def _fts01_trap(b, j, lvl, side):
    """A trap reversal ending at candle j for a trade in direction side: _swept, with the level the price came from (the close
    before the sweep on that side), the sweep inside today: (the sweep's extreme, i.e. the stop) or None."""
    if not _swept(b, j, lvl, side):
        return None
    q0 = next((q for q in range(max(0, j - 3), j) if side * (float(b.c[q]) - lvl) < 0), j)
    if q0 < 1 or int(b.off[q0]) != 0 or side * (float(b.c[q0 - 1]) - lvl) <= 0:
        return None
    seg = range(q0, j + 1)
    return min(float(b.l[q]) for q in seg) if side > 0 else max(float(b.h[q]) for q in seg)


def _fts01_ctx(ctx_, picks, days, di):
    day = days[di]
    lv = _fts01_levels(days, di)
    b = _series(days, di, 5, n_prev=1)                 # the 5-minute chart (05:42)
    bars, ist = _closed_today(b), _ist_min(day)
    if not lv or not bars or int((b.off < 0).sum()) < 1 or int(b.off[bars[0][0] - 1]) >= 0:
        return
    used, pend = set(), {}                             # levels already traded (25:10); a breakout's retest position per level
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= FTS01_LAST or trades >= 2:   # 09:20 to 12:00, at most 2 trades a day (23:36; A)
            break
        c, pc = float(b.c[j]), float(b.c[j - 1])
        sigs = []
        for L in lv:
            if L in used:
                continue
            for sd in (1, -1):
                pr = pend.get(L)
                if pr is not None and pr[0] == sd and pr[1] == n:      # the retest candle after a break: touches the level, closes beyond (18:56)
                    sigs.append((L, sd, float(b.l[j] if sd > 0 else b.h[j])))   # continuation stop: the signal candle's other end (A)
                    pend.pop(L)
                st = _fts01_trap(b, j, L, sd)                        # a trap: through the level and a candle closes back (20:58)
                if st is not None:
                    sigs.append((L, sd, st))                         # the trap's stop: the extreme of the trap beyond the level (21:04; A)
            if (c - L) * (pc - L) < 0 or (pc == L and c != L):       # a close crossing the level is a breakout: only its retest is traded (17:30)
                sd = 1 if c > L else -1
                pend[L] = (sd, _retest(b, bars, n, L, sd))
        if not sigs or d <= busy:                      # one position at a time (A)
            continue
        L, sd, stop = sigs[0]
        dc = next((dq for q, dq in bars[n + 1:] if sd * (float(b.c[q]) - L) < 0), None)   # a close back through the level cancels it (A)
        until = int(b.start[j]) + 5 + 5 * FTS01_WAIT   # the break must come within the next 3 candles (A)
        lvl = float(b.h[j] if sd > 0 else b.l[j])
        i_in = next((i for i in range(d + 1, len(day.t)) if int(ist[i]) < min(until, FTS01_LAST) and (dc is None or i < dc)
                     and np.isfinite(day.spot[i]) and sd * (float(day.spot[i]) - lvl) > 0), None)   # a print past the signal candle's high (low) (20:58)
        if i_in is None:
            continue
        s_in = float(day.spot[i_in])
        risk = sd * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if sd > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_ex = _spot_exit(day, i_in, sd, stop, s_in + 2 * sd * risk)       # target twice the stop distance (A: 1:2)
        i_t = next((i for i in range(i_in + 1, len(day.t)) if int(ist[i]) >= FTS01_LAST), None)   # out at 12:00 at the latest (A)
        outs = [x for x in (i_ex, i_t) if x is not None]
        i_out = min(outs) if outs else None
        k = _atm_leg(ctx_, picks, "FTS-01", day, i_in, sd, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        used.add(L)                                    # each level is traded once (25:10)
        busy, last = (i_out if i_out is not None else len(day.t)), k
        ix = i_out if i_out is not None else len(day.t) - 1
        if sd * (float(day.spot[ix]) - s_in) > 0:      # after a first trade that ends in profit on NIFTY the day ends (23:36; A)
            break


fts01, fts01_x = _place2("FTS-01")


# ── HPL-03 Priyank's candle range strategy: the first 15-minute range, a breakout (two closes, then the swing) or a fake-out (back inside, then the swing) on 5 minutes ─
META_HPL03 = dict(sid="HPL-03", name="NIFTY 15-min range on 5 min: two closes beyond it then the first print past the first swing, or a close beyond, back inside within 3 candles, then a close past the first swing, buys the ATM call/put; swing stop, 1.5R",
                  chan="HOLD with Priyank", video="HqkQjPZyplM", tfs=(1,), limits="L3", origin="completed")

HPL03_BACK = 3                          # a fake-out: back inside within 3 candles of the close beyond the range (A: the plan's fake-out default)
HPL03_MULT = 1.5                        # the first target at least 1.5 times the risk (11:28; A: the first value)


def _hpl03_ctx(ctx_, picks, days, di):
    day = days[di]
    rg = _orb(day, 15)                                 # the range: the high and low of the first 15-minute candle (12:41)
    b = _series(days, di, 5, n_prev=3)                 # the 5-minute chart (14:28); earlier sessions only help the fractals
    bars, ist = _closed_today(b), _ist_min(day)
    if rg is None or not bars:
        return
    hi, lo, _dr = rg
    trades, busy, last = 0, -1, None
    taken = {1: False, -1: False}                      # one trade a side a day (22:57)
    used = set()                                       # a setup (kind, side) gives its signal once (A)
    runlen, runstart, lastout, reent = {1: 0, -1: 0}, {1: -1, -1: -1}, {1: -9, -1: -9}, {1: None, -1: None}
    n, arms = -1, []                                   # the last closed candle; (side, swing) of the breakouts waiting for a print past it
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or (taken[1] and taken[-1]):
            break
        s, sig, j = float(day.spot[i]), None, (bars[n][0] if n >= 0 else -1)
        for sd, lvl in arms:                           # the breakout: "as soon as it breaks this low we enter at once" (24:10), the first print past it
            if np.isfinite(s) and ("b", sd) not in used and sd * (s - lvl) > 0:
                used.add(("b", sd))
                sig = (sd, s)
                break
        while n + 1 < len(bars) and bars[n + 1][1] <= i:   # the candles this print closes; e: the side of the range edge (1: above the high)
            n += 1
            jj = bars[n][0]
            if int(b.start[jj]) < T(9, 30):            # nothing in the first 15 minutes (12:00); the first entries come after 09:30 (A)
                continue
            c = float(b.c[jj])
            for e in (1, -1):
                edge = hi if e > 0 else lo
                if e * (c - edge) > 0:                 # a close beyond the range
                    runlen[e] += 1
                    runstart[e] = jj if runlen[e] == 1 else runstart[e]
                    lastout[e], reent[e] = n, None
                else:
                    runlen[e] = 0
                    if reent[e] is None and 0 < n - lastout[e] <= HPL03_BACK:
                        reent[e] = jj                  # back inside within 3 candles: a fake-out of that edge, traded the other way (16:17; A)
            arms = []
            for sd in (1, -1):                         # sd: the side of the trade (call 1)
                swings = _frac_list(b, jj, sd > 0)[::-1]   # the confirmed fractal highs (lows for a put), oldest first (15:14; A: 5-bar fractals)
                if runlen[sd] >= 2:                    # two closes beyond the range make the breakout (14:47); the first swing formed beyond it
                    fr = [x for x in swings if x[0] >= runstart[sd] and sd * (x[1] - (hi if sd > 0 else lo)) > 0]
                    arms += [(sd, fr[0][1])] if fr else []
                if sig is None and reent[-sd] is not None and ("f", sd) not in used:   # the fake-out: the first swing formed after the candle back
                    fr = [x for x in swings if x[0] > reent[-sd]]                      # inside (09:50); its break is a close past it (20:45)
                    if fr and sd * (c - fr[0][1]) > 0:
                        used.add(("f", sd))
                        sig, j = (sd, c), jj
        if sig is None:
            continue
        sd, c = sig
        if taken[sd] or i <= busy or trades >= 3:
            continue
        stop = _swing_stop(b, j, sd, c)                # the last confirmed swing on the other side (24:14; A: the plan's swing stop)
        risk = sd * (c - stop)
        if not risk > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if sd > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i, sd, stop, c + HPL03_MULT * sd * risk)   # the whole position at 1.5R (22:01; A), else the desk's 15:14
        k = _atm_leg(ctx_, picks, "HPL-03", day, i, sd, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        taken[sd] = True
        busy, last = (i_out if i_out is not None else len(day.t)), k


hpl03, hpl03_x = _place2("HPL-03")


# ── HPL-04 HOLD with Priyank Live: a fake-out of the first 15-minute range, then a break of a 5-minute swing in the other direction; stop the fake-out extreme ─
META_HPL04 = dict(sid="HPL-04", name="NIFTY 15-min range, 5-min entry: a fake-out beyond it, then the first close past the last fractal low (high) buys the ATM put (call); stop the fake-out extreme, 1.5R or the range's far side",
                  chan="HOLD with Priyank Live", video="1Y0j0-khWJ4", tfs=(1,), limits="L3", origin="completed")

HPL04_BACK = 3                          # the close back inside may come within 3 candles of a close beyond the range (A: the plan's fake-out default)
HPL04_MULT = 1.5                        # the first target at least 1.5 times the risk (13:26)


def _hpl04_ctx(ctx_, picks, days, di):
    day = days[di]
    rg = _orb(day, 15)                                 # the range: the high and low of the first 15-minute candle (07:50)
    b = _series(days, di, 5, n_prev=3)                 # the entry chart: 5 minutes (45:07); earlier sessions only help the fractals
    bars, ist = _closed_today(b), _ist_min(day)
    if rg is None or not bars:
        return
    hi, lo, _dr = rg
    trades, busy, last = 0, -1, None
    qs = {1: None, -1: None}                           # the first candle that traded beyond each edge
    fk = {1: None, -1: None}                           # the fake-out extreme F per side (the excursion side), once found
    dead = {1: False, -1: False}                       # one fake-out signal per side a day (A)
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:
            break
        if int(b.start[j]) < T(9, 30):                 # nothing before the range has closed: the first candle is the 09:30 one (A)
            continue
        c = float(b.c[j])
        for e in (1, -1):                              # e: the edge the price went beyond (1: above the high), traded the other way
            if dead[e]:
                continue
            edge = hi if e > 0 else lo
            ex = float(b.h[j] if e > 0 else b.l[j])
            if qs[e] is None and e * (ex - edge) > 0:
                qs[e] = j                              # the first print beyond the range (A: read on 5-minute candles)
            if fk[e] is None:
                if qs[e] is None:
                    continue
                recent = [q for q in range(max(0, j - HPL04_BACK), j) if int(b.start[q]) >= T(9, 30)]
                a = e * (ex - edge) > 0 and e * (c - edge) < 0                       # (a) trades beyond the range and closes back inside (04:37)
                bb = e * (c - edge) <= 0 and any(e * (float(b.c[q]) - edge) > 0 for q in recent)   # (b) a close beyond, back inside within 3 candles (A)
                if a or bb:
                    seg = range(qs[e], j + 1)
                    fk[e] = max(float(b.h[q]) for q in seg) if e > 0 else min(float(b.l[q]) for q in seg)   # the fake-out's extreme: the stop (18:03; A)
                continue
            F = fk[e]
            if e * (c - F) > 0:                        # a close beyond the fake-out extreme first cancels the signal (A)
                dead[e] = True
                continue
            sd = -e                                    # the trade goes the other way: a put after a fake-out above the range
            fr = [x for x in _frac_list(b, j, sd > 0) if int(b.off[x[0]]) == 0][:1]     # the last confirmed 5-bar swing of today (13:05; A)
            if fr:
                lvl = fr[0][1]
            else:                                      # none yet today: the extreme of the last 5 closed candles of today (A)
                x = [float(b.l[q] if sd > 0 else b.h[q]) for q in range(max(0, j - 5), j) if int(b.off[q]) == 0]
                if not x:
                    continue
                lvl = max(x) if sd > 0 else min(x)
            if not sd * (c - lvl) > 0:                 # the first 5-minute close past that swing: the structure break (49:59; A)
                continue
            dead[e] = True                             # the one signal of this side, traded or not (A)
            if d <= busy:
                continue
            R = e * (F - c)                            # R = the distance from the entry to the fake-out extreme (18:03)
            far = lo if sd < 0 else hi                 # the range's far side is the second target (13:39)
            if not R > 0 or sd * (far - c) < R:        # no trade when the far side is under 1:1 (14:28)
                continue
            tgt = c + sd * min(HPL04_MULT * R, sd * (far - c))   # 1.5R, or the far side if it is nearer (13:26; A)
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if sd > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, sd, F, tgt)     # the stop is the fake-out extreme; else the desk's 15:14
            k = _atm_leg(ctx_, picks, "HPL-04", day, d, sd, i_out, R)   # the current weekly ATM call / put (A)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


hpl04, hpl04_x = _place2("HPL-04")


# ── HPL-05 HOLD with Priyank Live: two closes beyond the 09:15-09:30 range, a pullback fractal, then a print through the swing high, exit 1.5R ─
META_HPL05 = dict(sid="HPL-05", name="NIFTY 5 min, 09:15-09:30 range: two closes beyond it, a pullback fractal low (high), then a print through the swing high (low) buys the ATM call (put); stop the pullback's fractal, exit 1.5R",
                  chan="HOLD with Priyank Live", video="1Y0j0-khWJ4", tfs=(1,), limits="L3", origin="completed")

HPL05_RR = 1.5                          # breakout trades always come off at 1.5R (41:56)


def _hpl05_ctx(ctx_, picks, days, di):
    day = days[di]
    rg = _orb(day, 15)                                 # the first 15-minute candle's high and low (07:50)
    b = _series(days, di, 5, n_prev=3)                 # 5-minute candles; earlier sessions only warm the fractals (A: his own pair, 15 with 5)
    ist = _ist_min(day)
    if rg is None or not len(day.t) or int(ist[0]) != T(9, 15):
        return                                         # no range: no trade (A)
    hi, lo, _dr = rg
    bars = [x for x in _closed_today(b) if int(b.start[x[0]]) >= T(9, 30)]   # candles after the range (A)
    lvl = {1: hi, -1: lo}
    st = {1: dict(stage=0, prev=False), -1: dict(stage=0, prev=False)}   # per side: stage 0 waiting, 1 breakout confirmed, 2 armed; dead after a use (A)
    dead = {1: False, -1: False}
    trades, busy, last, n = 0, -1, None, -1
    for i in range(bars[0][1] if bars else len(day.t), len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        while n + 1 < len(bars) and bars[n + 1][1] <= i:
            n += 1
            j, dd = bars[n]
            c = float(b.c[j])
            for sd in (1, -1):
                s = st[sd]
                if dead[sd]:
                    continue
                if s["stage"] == 0:
                    beyond = sd * (c - lvl[sd]) > 0
                    if beyond and s["prev"]:           # the second candle in a row closing beyond the range = the breakout (03:35)
                        s["stage"], s["bb"] = 1, j
                    s["prev"] = beyond
                    continue
                if sd * (c - lvl[sd]) <= 0:            # a close back inside the range before the entry voids the setup (A)
                    dead[sd] = True
                    continue
                fh = [(q, v) for q, v in _frac_list(b, j, sd > 0) if q > s["bb"]]   # the swing high (low) formed after the breakout (26:17; A: 5-bar fractal)
                s["arm"] = None
                if not fh:
                    continue                           # no swing after the breakout: no setup yet (40:14)
                qh, vh = fh[0]
                fl = [(q, v) for q, v in _frac_list(b, j, sd < 0) if q > qh and sd * (vh - v) > 0]   # the pullback's fractal low (high) after it (A)
                if fl:
                    s["arm"] = (vh, fl[0][1], dd)      # (trigger, stop, the snapshot from which it is known)
        sp = float(day.spot[i])
        if not np.isfinite(sp):
            continue
        for sd in (1, -1):
            s = st[sd]
            a = s.get("arm") if s["stage"] else None
            if dead[sd] or a is None or a[2] >= i or sd * (sp - a[0]) <= 0:
                continue
            dead[sd] = True                            # one setup per side a day, used by its first print through the swing (A)
            stop = a[1]                                # the pullback's swing low (high) (49:59)
            R = sd * (sp - stop)
            if not R > 0 or i <= busy:                 # one position at a time (A)
                continue
            if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if sd > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, i, sd, stop, sp + HPL05_RR * sd * R)   # 1.5R, else the desk's 15:14 (41:56; A)
            k = _atm_leg(ctx_, picks, "HPL-05", day, i, sd, i_out, R)   # the current weekly ATM call / put (A)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


hpl05, hpl05_x = _place2("HPL-05")


# ── HTI-02 How to invest: a 15-minute close above the previous day's high, then its retest and bounce buys the ATM call ──────────────
META_HTI02 = dict(sid="HTI-02", name="NIFTY 15 min, calls only: after a close above the previous day's high, the first later candle back to it (low within 0.05% above) closing above it buys the ATM call; stop under the breakout candle's low, 1:2",
                  chan="How to invest", video="TlEv5kTEDNU", tfs=(1,), limits="L3", origin="moved+completed")


def _hti02_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # the previous session's high is the level (04:14; A: the plan's level default)
    b = _series(days, di, 15, n_prev=1)                # the 15-minute chart (17:02)
    ist = _ist_min(day)
    if p is None or not len(day.t):
        return
    L = p[0]
    brk, prev_c = None, None                           # brk = position of the breakout candle (A: one at a time)
    trades, busy, last = 0, -1, None
    bars = _closed_today(b)
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # first closed candle to 15:00, 3 trades a day (A)
            break
        c = float(b.c[j])
        was = prev_c
        prev_c = c
        if brk is None:
            if c > L and (was is None or was <= L):   # a 15-minute close above the high, the candle before not above it (04:14; A)
                brk = n
            continue
        if c <= L:                                     # a close back under the high before the bounce cancels it (A: the plan's retest rule)
            brk = None
            continue
        if not _touches(float(b.h[j]), float(b.l[j]), L, 1):   # the retest: low within 0.05% above the high or under it (08:01; A)
            continue
        stop = float(b.l[bars[brk][0]])                # under the breakout candle's low (16:00)
        brk = None                                     # one entry per breakout (A)
        risk = c - stop
        if not risk > 0 or d <= busy:                  # no stop beyond the entry, or a position is open (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, 1, stop, c + 2 * risk)   # target 1:2 (18:30); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "HTI-02", day, d, 1, i_out, risk)   # the current weekly ATM call (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


hti02, hti02_x = _place2("HTI-02")


# ── IOA-01 Indian Option Trading Academy: a 10-minute close across the classic pivot P, then a print beyond that candle's end in the next candle ─
META_IOA01 = dict(sid="IOA-01", name="NIFTY 10 min: a close above (below) the previous session's classic pivot P, then a print above its high (below its low) in the next candle buys the ATM call (put); stop 2 points beyond the candle, 1:2",
                  chan="INDIAN OPTION TRADING ACADEMY", video="eYDWa9olk1U", tfs=(1,), limits="L3", origin="completed")

IOA01_BUFFER = 2.0                      # the stop 2 points beyond the candle (02:14; A: he says 2-3, the first value)
IOA01_LAST = T(14, 30)                  # signal candles to 14:30 (A)


def _ioa01_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # the previous session's high, low, close (02:14; A: classic pivot)
    b = _series(days, di, 10, n_prev=1)                # the 10-minute chart (02:14)
    ist = _ist_min(day)
    if p is None or not len(day.t):
        return
    P = _classic(*p)["P"]                              # P = (H + L + C) / 3 (A: the classic formula)
    prev_c = p[2]                                      # the first candle's "candle before" is the previous session's close (A)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        c = float(b.c[j])
        was, prev_c = prev_c, c
        if int(ist[d]) >= IOA01_LAST or trades >= 3:   # from the 09:25 close to 14:30, 3 trades a day (A)
            break
        if c > P and was <= P:                         # a close above the pivot after one at or under it (02:14; A)
            side = 1
        elif c < P and was >= P:                       # a close below the pivot (04:58)
            side = -1
        else:
            continue
        st = int(b.start[j])
        i_end = max((i for i in range(d, len(day.t)) if int(ist[i]) < st + 20), default=d)
        lvl = float(b.h[j] if side > 0 else b.l[j])
        i_in = _first(day, d, i_end, lambda s: side * (s - lvl) > 0)   # a print beyond the candle's end during the next candle (02:23; A)
        if i_in is None or i_in <= busy:               # no follow-up print, or a position is open: dropped (A)
            continue
        s_in = float(day.spot[i_in])
        stop = (float(b.l[j]) - IOA01_BUFFER) if side > 0 else (float(b.h[j]) + IOA01_BUFFER)   # 2 points beyond the candle (02:14, 04:18)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i_in, side, stop, s_in + 2 * side * risk)   # 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "IOA-01", day, i_in, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


ioa01, ioa01_x = _place2("IOA-01")


# ── IOA-02 Indian Option Trading Academy: a 10-minute reversal candle touching the classic R1 (S1) and closing back, half out at P, the rest at S1 (R1) ─
META_IOA02 = dict(sid="IOA-02", name="NIFTY 10 min: a shooting star / bearish engulfing at classic R1 closing under it buys the ATM put (hammer / bullish engulfing at S1: call); stop 5 points past the last 5 candles, half at P, rest at S1 (R1)",
                  chan="INDIAN OPTION TRADING ACADEMY", video="eYDWa9olk1U", tfs=(1,), limits="L3", origin="completed")

IOA02_BUFFER = 5.0                      # the stop 5 points beyond the swing (02:57, 05:40)
IOA02_LAST = T(14, 30)                  # signal candles to 14:30 (A)


def _ioa02_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # the previous session's high, low, close (A: classic pivots)
    b = _series(days, di, 10, n_prev=1)                # the 10-minute chart (A: wicks are readable there)
    ist = _ist_min(day)
    if p is None or not len(day.t):
        return
    lv = _classic(*p)
    P, R1, S1 = lv["P"], lv["R1"], lv["S1"]
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    td = np.r_[False, np.asarray(b.off)[:-1] == 0]     # an engulfing needs the candle before from today (A)
    shape = {1: _hammer(o, h, l, c) | (_engulf(o, h, l, c, 1) & td), -1: _star(o, h, l, c) | (_engulf(o, h, l, c, -1) & td)}   # standard reversal candles (02:57; A)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= IOA02_LAST or trades >= 3:   # from the 09:25 close to 14:30, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        side = 0
        for sd, lvl in ((-1, R1), (1, S1)):
            if not (_touches(h[j], l[j], lvl, sd) and sd * (c[j] - lvl) > 0 and shape[sd][j]):
                continue                               # touches the level (0.05%), closes back on the side it came from, as a standard candle (A)
            side = sd
            break
        if not side:
            continue
        s_in = float(c[j])
        k0 = min(q for q in range(max(0, j - 4), j + 1) if int(b.off[q]) == 0)   # the last 5 closed candles of today (A)
        stop = (float(h[k0:j + 1].max()) + IOA02_BUFFER) if side < 0 else (float(l[k0:j + 1].min()) - IOA02_BUFFER)   # 5 points beyond the swing (02:57)
        risk = side * (s_in - stop)
        if not risk > 0 or d <= busy:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        t1, t2 = P, (S1 if side < 0 else R1)           # first target the pivot, the second S1 (R1 for a call) (02:57, 03:38)
        i_a = _spot_exit(day, d, side, stop, t1)
        i_half, i_out = None, None
        if i_a is not None:
            if side * (float(day.spot[i_a]) - stop) <= 0:
                i_out = i_a                            # the stop before the first target
            else:
                i_half = i_a                           # half at P (A); the stop is not moved after it
                i_out = i_a if side * (float(day.spot[i_a]) - t2) >= 0 else _spot_exit(day, i_a, side, stop, t2)
        k = _atm_leg(ctx_, picks, "IOA-02", day, d, side, i_out, risk, i_half=i_half)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


ioa02, ioa02_x = _place3("IOA-02", partial_be=False)


# ── JBD-02 Jyoti Budhia: 5-minute MACD cross + RSI 50 + 61 EMA on one candle; half at 1R, the rest trailed to each new fractal, out across the 61 EMA ─
META_JBD02 = dict(sid="JBD-02", name="NIFTY 5 min: MACD (12, 26, 9) cross on the right side of zero, RSI 14 over (under) 50, close over (under) the 61 EMA buys the ATM call (put); stop the last fractal, half at 1R, rest trailed",
                  chan="Jyoti Budhia", video="zXZnZRL9dXw", tfs=(1,), limits="L3", origin="completed")

JBD02_EMA = 61                          # the 61 EMA (10:26)
JBD02_WARM = 80                         # earlier 5-minute candles needed for the 61 EMA, MACD and RSI (A)


def _jbd02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=6)                 # the 5-minute chart only (11:40)
    if int((b.off < 0).sum()) < JBD02_WARM or not len(day.t):
        return
    ist = _ist_min(day)
    c = np.asarray(b.c, float)
    ema = I.ema(c, JBD02_EMA)
    ml, sg, _h = I.macd(c, 12, 26, 9)                  # MACD (12, 26, 9) (A: the platform default)
    rsi = I.rsi(c, 14)                                 # RSI 14 (A: the platform default)
    atr = _atr14(b)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(b.start[j]) + 5 > T(14, 0) or trades >= 3:   # no trade before 09:30 or after 14:00 (15:55; A: the order fills at or after 09:30), 3 a day (A)
            break
        if int(b.start[j]) + 5 < T(9, 30) or d <= busy or j < 1:   # one position at a time (A)
            continue
        side = 0
        if ml[j] > sg[j] and ml[j - 1] <= sg[j - 1] and ml[j] > 0 and rsi[j] > 50 and c[j] > ema[j]:
            side = 1                                   # a positive crossover in the positive zone, RSI over 50, over the 61 EMA, all on one candle (26:26, 10:26, 12:43)
        elif ml[j] < sg[j] and ml[j - 1] >= sg[j - 1] and ml[j] < 0 and rsi[j] < 50 and c[j] < ema[j]:
            side = -1                                  # the mirror (09:52, 09:33, 10:48; A: RSI under 50)
        if not side:
            continue
        s_in = c[j]
        stop = _swing_stop(b, j, side, s_in)           # the last fractal low (high) below (above) the entry, else the last 5 candles' extreme (15:22; A)
        if not np.isfinite(stop):
            continue
        R = side * (s_in - stop)
        if not R > 0 or not _stop_ok(atr, j, R):       # "if the risk is too big I will not take it" (27:58; A: over 2 x ATR)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = s_in + side * R                          # half at 1R (13:39)
        cur, i_from, i_half, i_out, start_h = stop, d, None, None, None
        for jj, dd in bars[n + 1:]:
            for x in range(i_from + 1, dd + 1):        # the prints up to this close, against the stop set by earlier closes
                s = float(day.spot[x])
                if not np.isfinite(s):
                    continue
                if side * (s - cur) <= 0:
                    i_out = x
                    break
                if i_half is None and side * (s - tgt) >= 0:
                    i_half = x                         # the first half is booked; the stop stays where it is (A: no break-even move)
                    start_h = T(9, 15) + ((int(ist[x]) - T(9, 15)) // 5) * 5
            if i_out is not None:
                break
            if side * (float(b.c[jj]) - ema[jj]) < 0:  # a close across the 61 EMA squares off everything (12:26)
                i_out = dd
                break
            if i_half is not None:                     # the rest's stop goes to each newly confirmed fractal after the booking (37:11, 35:14; A)
                for q, v in _frac_list(b, jj, side < 0):
                    if int(b.off[q]) == 0 and int(b.start[q + 2]) >= start_h and side * (v - cur) > 0:
                        cur = v
            i_from = dd
        if i_out is None:                              # prints after the last closed candle; else the desk's 15:14
            for x in range(i_from + 1, len(day.t)):
                s = float(day.spot[x])
                if not np.isfinite(s):
                    continue
                if side * (s - cur) <= 0:
                    i_out = x
                    break
                if i_half is None and side * (s - tgt) >= 0:
                    i_half = x
        k = _atm_leg(ctx_, picks, "JBD-02", day, d, side, i_out, R, i_half=i_half)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


jbd02, jbd02_x = _place3("JBD-02", partial_be=False)


# ── KML-03 Kamlainstitute: a big candle C1 crossing both EMAs (9, 15), then C2 closing beyond its high (low) touching neither, EMA9 sloping: the in-the-money option at C2's close; stop C2's end, 1:2 ──
META_KML03 = dict(sid="KML-03", name="9/15 EMA scalp, NIFTY 5 min: a big candle C1 with 70% of its body beyond the EMAs, then C2 closing beyond its high (low) touching neither EMA, EMA9 sloping: ITM call (put); stop C2's end; 1:2 or 9 EMA touch",
                  chan="Kamlainstitute", video="sL9kAT2a0KA", tfs=(1,), limits="L3", origin="completed")

KML03_BODY = 0.70                               # at least 70% of the body beyond the EMAs (12:40)


def _kml03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)          # NIFTY 5-minute chart (17:09)
    if int((b.off < 0).sum()) < 30:
        return
    e9, e15 = I.ema(b.c, 9), I.ema(b.c, 15)    # EMA 9 and EMA 15 (03:15)
    atr, big = _atr14(b), _big(b.o, b.h, b.l, b.c)   # (A) "big candle" = the plan's default; ATR 14
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n in range(1, len(bars)):               # C2 = bars[n], C1 = the candle right before it (11:18)
        j, d = bars[n]
        j1 = bars[n - 1][0]
        if int(b.start[j]) + 5 < T(9, 30) or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries from 09:30 to 15:00, 3 trades a day (A)
            if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:
                break
            continue
        if d <= busy or not (np.isfinite(e9[j]) and np.isfinite(e15[j]) and np.isfinite(atr[j])):   # one position at a time (A)
            continue
        o1, c1 = float(b.o[j1]), float(b.c[j1])
        hi1, lo1 = max(e9[j1], e15[j1]), min(e9[j1], e15[j1])
        o2, c2, h2, l2 = float(b.o[j]), float(b.c[j]), float(b.h[j]), float(b.l[j])
        hi2, lo2 = max(e9[j], e15[j]), min(e9[j], e15[j])
        if big[j1] and c1 > o1 and o1 <= hi1 and c1 - hi1 >= KML03_BODY * (c1 - o1) \
                and c2 > float(b.h[j1]) and l2 > hi2 and _slope(e9, atr, j) == 1:
            side = 1                            # C1 a big green candle opening at or under the EMAs with 70% of its body above them; C2 closes above C1's high, its low above both EMAs (06:30, 12:40; A: the reference is the higher EMA)
        elif big[j1] and c1 < o1 and o1 >= lo1 and lo1 - c1 >= KML03_BODY * (o1 - c1) \
                and c2 < float(b.l[j1]) and h2 < lo2 and _slope(e9, atr, j) == -1:
            side = -1                           # the put side mirrors it (14:05)
        else:
            continue
        stop = l2 if side > 0 else h2           # the second candle's low (high) (07:21, 17:48)
        risk = side * (c2 - stop)
        if not risk > 0 or not _stop_ok(atr, j, risk):   # a stop over 2 x ATR is too big: skipped (14:54; A)
            continue
        key = _key(day, _atm(day, d) - side * OPT_STEP, "C" if side > 0 else "P")   # one step in the money (19:17; A)
        if key is None or (last is not None and key == last and d <= busy + 1):
            continue                            # the desk cannot buy back a contract in the minute its sale fills
        i_x = _spot_exit(day, d, side, stop, c2 + 2 * side * risk)    # stop; target 1:2, the first of "1:2 or 1:3" (11:18; A)
        i_c = _next_close(bars, n, lambda q: side * (b.c[q] - b.o[q]) < 0 and b.l[q] <= e9[q] <= b.h[q])   # an opposite-colour candle touching the 9 EMA: out at its close (08:34)
        outs = [v for v in (i_x, i_c) if v is not None]
        i_out = min(outs) if outs else None
        k_ = _atm_leg(ctx_, picks, "KML-03", day, d, side, i_out, risk, itm=1)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


kml03, kml03_x = _place2("KML-03")


# ── KSG-01 Kumar Singh: first-candle anchored VWAPs (open and close source) on the ATM option's own 1-minute chart; two closes above both buy it, stop the open line, out on NIFTY's DEMA 21 ─
META_KSG01 = dict(sid="KSG-01", name="Anchored VWAPs from 9:15 (opens, closes) on the ATM option's own 1-minute chart: two closes in a row above both buy that call or put; stop the open line, out when NIFTY crosses its DEMA 21 against the trade",
                  chan="Kumar Singh", video="NxhzUWzXGKE", tfs=(1,), limits="L3", origin="completed")

KSG01_FIRST = T(9, 18)                  # judged from the close of the third candle on (05:01, 05:43; A)
KSG01_DEMA = 21                         # the colour DEMA 21 (08:13, 09:41)
KSG01_WARM = 3                          # earlier sessions' prints that warm the DEMA (A)


def _ksg01_lines(day, key):
    """The option's own 1-minute chart read as bodies (A: open = the previous minute's mid, close = this minute's mid, the
    first minute's open = its own mid) and its two anchored VWAPs from the first minute of the day, known at each minute:
    (mid, close above both lines flag, open-source line AO)."""
    m = _mids(day, key)
    v = _minute_vol(day, key)
    o = np.r_[m[:1], m[:-1]]
    o = np.where(np.isfinite(o), o, m)
    ok = np.isfinite(m) & np.isfinite(o)
    vv = np.where(ok, v, 0.0)
    cv = np.cumsum(vv)
    with np.errstate(invalid="ignore", divide="ignore"):
        ao = np.cumsum(np.where(ok, o, 0.0) * vv) / cv      # AO = running sum(open x volume) / running volume (01:47, 03:43)
        ac = np.cumsum(np.where(ok, m, 0.0) * vv) / cv      # AC = the same with the close (03:57)
    above = ok & np.isfinite(ao) & np.isfinite(ac) & (m > ao) & (m > ac)
    return m, above, ao


def _ksg01_dema(days, di):
    """NIFTY's DEMA 21 at every snapshot of today, from the prints (A: a missing print carries the last one; earlier sessions
    warm it up): 2 x EMA21 less EMA21 of the EMA21."""
    xs = []
    for k in range(max(0, di - KSG01_WARM), di + 1):
        s = np.asarray(days[k].spot, float)
        ok = np.isfinite(s)
        if ok.any():
            s = s.copy()
            idx = np.where(ok, np.arange(len(s)), 0)
            np.maximum.accumulate(idx, out=idx)
            s = np.where(np.isfinite(s[idx]), s[idx], s[ok][0])
        xs.append(s)
    x = np.concatenate(xs)
    e1 = I.ema(x, KSG01_DEMA)
    d = 2.0 * e1 - I.ema(e1, KSG01_DEMA)
    return d[len(x) - len(days[di].t):]


def _ksg01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    if not len(day.t):
        return
    dema = _ksg01_dema(days, di)
    spot = np.asarray(day.spot, float)
    charts = {}

    def chart(key):
        if key not in charts:
            charts[key] = _ksg01_lines(day, key)
        return charts[key]

    R = [x for x in range(len(day.t)) if x == 0 or int(ist[x]) != int(ist[x - 1])]   # one candle a minute: the first print of each recorded minute (A)
    trades, busy, free = 0, -1, {}                     # free: the row at which each contract's last sale fills
    for n in range(2, len(R)):
        i, p1, p2 = R[n], R[n - 1], R[n - 2]
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 a day (A)
            break
        if int(ist[i]) < KSG01_FIRST or i <= busy:     # from the third candle's close; one position at a time (A)
            continue
        fire = []
        for cp, side in (("C", 1), ("P", -1)):         # a call and a put of that minute's ATM, each on its own lines (A)
            key = _key(day, _atm(day, i), cp)
            if key is None:
                continue
            m, ab, ao = chart(key)
            if ab[i] and ab[p1] and (not ab[p2] or int(ist[i]) <= KSG01_FIRST):   # two closes above both lines, the one before not (05:01, 05:43; A)
                fire.append((key, side, m, ao))
        if len(fire) != 1:                             # both at once is unclear: wait for the next candle (05:43; A)
            continue
        key, side, m, ao = fire[0]
        if i <= free.get(key, -1):
            continue                                   # the desk cannot buy back a contract at or before the row its sale fills (re-entry guard)
        a = ask(day, key, i)
        if not (np.isfinite(a) and a > 0 and np.isfinite(ao[i])):
            continue
        risk = a - float(ao[i])                        # the distance to the open-source line, in premium points (06:56; A)
        if not risk > 0:
            continue
        i_stop = next((x for x in R[n + 1:] if np.isfinite(m[x]) and m[x] <= ao[x]), None)   # the option at or under its open line (06:56, 07:05)
        i_dm, seen = None, False
        for x in R[n:]:                                # the DEMA 21 turning against the trade: a print across it after one on the trade's side (09:41; A)
            if not np.isfinite(spot[x]):
                continue
            if side * (spot[x] - dema[x]) >= 0:
                seen = True
            elif seen:
                i_dm = x
                break
        outs = [x for x in (i_stop, i_dm) if x is not None]
        i_out = min(outs) if outs else None
        _leg(ctx_, picks, "KSG-01", day, key, day.t[i], None if i_out is None else day.t[i_out], frac=0.95,
             risk_frac=min(max(risk / a, MIN_RISK_FRAC), 1.0))   # sized on the distance to the open line; the line, not the backstop, is the stop (A)
        trades += 1
        busy = i_out if i_out is not None else len(day.t)
        if i_out is not None:                          # the sale fills at the contract's next quoted bid in a later minute
            free[key] = next((y for y in range(i_out + 1, len(day.t)) if np.isfinite(bid(day, key, y)) and int(ist[y]) > int(ist[i_out])), len(day.t))


ksg01, ksg01_x = _place2("KSG-01")


# ── LTE-01 Learn 2 Earn: the combined high and low of the 09:35 and 09:40 five-minute candles, the first close beyond it, 1:2 with half booked at a level on the way ─
META_LTE01 = dict(sid="LTE-01", name="NIFTY 5 min: high and low of the 09:35 and 09:40 candles together; the first close beyond buys the ATM call (put); stop the range's other side, 1:2 with half at the nearest level on the way; one trade a day",
                  chan="Learn 2 Earn", video="JUYiDIIz0KY", tfs=(1,), limits="L3", origin="completed")

LTE01_NEAR = 0.5                        # a level nearer than half the risk is not a stop on the way (A)


def _lte01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # the 5-minute chart (01:17)
    ist = _ist_min(day)
    rg = _orb(day, 15)
    p = _prev_hlc(days, di)
    if not len(day.t) or int(ist[0]) != T(9, 15):
        return
    two = [j for j in np.flatnonzero(b.off == 0) if int(b.start[j]) in (T(9, 35), T(9, 40))]   # the fifth and sixth candles (01:25)
    if len(two) != 2:
        return
    H, L = float(max(b.h[j] for j in two)), float(min(b.l[j] for j in two))   # the highest high and lowest low of the two together (01:33)
    for j, d in _closed_today(b):
        if int(b.start[j]) < T(9, 45):                 # candles after the pair, the first closing at 09:50 (A)
            continue
        if int(ist[d]) >= B2_LAST_ENTRY:               # entries to 15:00 (A)
            break
        c = float(b.c[j])
        side = 1 if c > H else -1 if c < L else 0      # a 5-minute close beyond the range is "the break" (02:20; A)
        if not side:
            continue
        stop = L if side > 0 else H                    # the range's other side (02:20)
        risk = side * (c - stop)
        if not risk > 0:
            return
        tgt = c + 2 * side * risk                      # reward 1:2 (04:32)
        past = [float(b.h[q] if side > 0 else b.l[q]) for q in np.flatnonzero(b.off == 0) if q < j]   # today's high (low) so far, without this candle (07:15; A)
        lv = [x for x in ([p[0] if side > 0 else p[1]] if p else []) + ([rg[0] if side > 0 else rg[1]] if rg else [])
              + ([max(past) if side > 0 else min(past)] if past else []) if side * (x - c) > 0]   # previous day's extreme, the 09:15-09:30 extreme, today's so far (A)
        k0 = int(c // 1000)
        lv += [1000.0 * k for k in range(k0 - 1, k0 + 3) if side * (1000.0 * k - c) > 0]   # the round thousands he cautions about (05:12; A)
        near = min(lv, key=lambda x: side * (x - c)) if lv else None   # the nearest level in the trade's direction
        half = near if near is not None and LTE01_NEAR * risk <= side * (near - c) < 2 * risk else None   # half there, the rest at 1:2 (05:52, 07:15; A)
        i_out = _spot_exit(day, d, side, stop, tgt)
        i_half = None
        if half is not None:
            i_half = _first(day, d, i_out if i_out is not None else len(day.t) - 1, lambda s: side * (s - half) >= 0)
        k = _atm_leg(ctx_, picks, "LTE-01", day, d, side, i_out, risk, i_half=i_half)   # the current weekly ATM call / put (A)
        if k is not None:
            return                                     # one trade a day: after 1:2 he stops (11:15; A: also after a stop)


lte01, lte01_x = _place3("LTE-01", partial_be=False)


# ── MBL-02 Market Breakout Live: the expiry-day hero-zero pair of Rs 30 or less at 14:00, half of both legs out at double, the rest at 5x or the close ──────
META_MBL02 = dict(sid="MBL-02", name="Expiry-day hero-zero pair, ladder: NIFTY weekly expiry from 14:00, call + put totalling Rs 30 or less (ATM, else 50, 100 ... points out); no stop; half of both legs out at 2x the cost, the rest at 5x or the close",
                  chan="Market Breakout Live", video="PpkcgSNT1b8", tfs=(1,), limits="L3", origin="completed")

MBL02_CAP = 30.0                                # the two premiums total Rs 20-30 (03:06): the cap Rs 30 is his upper figure (A: first pair at or under it)
MBL02_HALF, MBL02_RUN = 2.0, 5.0                # half of both legs out at 2x the pair's cost, the rest at 5x (10:51, 11:25; A: see the record)


def _mbl02_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    if not day.exp or day.exp[0] != day.date:          # expiry day only (01:39), NIFTY's weekly expiry
        return
    i0, i1 = _idx(day, T(14, 0)), _idx(day, T(14, 30))
    if i0 < 0:
        return
    i1 = i1 if i1 >= 0 else len(day.t) - 1
    for x in range(i0, i1 + 1):                        # from about 14:00 (02:32); re-checked each minute to 14:30 (A)
        if x + 2 >= len(day.t):
            return
        K = _atm(day, x)
        pair = None
        for d in range(0, 1050, 50):                   # the ATM pair if it fits, else 50 points out on each side, and so on (03:51, 06:37)
            kc, kp = _key(day, K + d, "C"), _key(day, K - d, "P")
            if kc is None or kp is None:
                break
            S = mid(day, kc, x) + mid(day, kp, x)
            if not np.isfinite(S):
                break
            if S <= MBL02_CAP:                         # the first pair whose premiums total Rs 30 or less (03:06; A)
                pair = (kc, kp)
                break
        if pair is None:
            continue
        kc, kp = pair
        C = ask(day, kc, x + 1) + ask(day, kp, x + 1)   # the cost: both bought at the next minute's ask
        if not (np.isfinite(C) and C > 0):
            continue
        y2 = y5 = None
        for y in range(x + 2, len(day.t)):             # the pair's two bids together against its cost (before the desk's 15:14 close)
            if int(ist[y]) >= T(15, 14):
                break
            V = bid(day, kc, y) + bid(day, kp, y)
            if np.isfinite(V) and y2 is None and V >= MBL02_HALF * C:
                y2 = y                                 # half of both legs sold at 2x (10:51; A: the desk books only one half)
            if np.isfinite(V) and y2 is not None and V >= MBL02_RUN * C:
                y5 = y                                 # the rest at 5x (11:25; A)
                break
        t_out = None if y5 is None else day.t[y5]      # else held to the desk's 15:14 (A)
        t_half = None if (y2 is None or y2 == y5) else day.t[y2]
        for k in (kc, kp):                             # no stop, no averaging: the whole premium is the risk (07:04, 18:12)
            _leg(ctx_, picks, "MBL-02", day, k, day.t[x], t_out, frac=1.0, risk_frac=1.0,
                 **({} if t_half is None else {"t_half": int(t_half)}))
        return                                         # one pair a day (A)


mbl02, mbl02_x = _place3("MBL-02", partial_be=False)


# ── MBL-03 Market Breakout Live: the expiry-day hero-zero pair of Rs 30 or less at 14:00, a leg that reaches 3x is sold, the other leg is kept to the close ──────
META_MBL03 = dict(sid="MBL-03", name="Expiry-day hero-zero pair, single-side booking: NIFTY weekly expiry from 14:00, call + put totalling Rs 30 or less; no stop; a leg reaching 3x its cost is sold, the other kept to the close",
                  chan="Market Breakout Live", video="PpkcgSNT1b8", tfs=(1,), limits="L3", origin="completed")

MBL03_CAP = 30.0                                # the two premiums total Rs 20-30 (03:06): the cap Rs 30 (A: first pair at or under it)
MBL03_X = 3.0                                   # a leg that moves "three to four times" is booked (12:35; A: the first value, 3x its own entry ask)


def _mbl03_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    if not day.exp or day.exp[0] != day.date:          # expiry day only (01:39)
        return
    i0, i1 = _idx(day, T(14, 0)), _idx(day, T(14, 30))
    if i0 < 0:
        return
    i1 = i1 if i1 >= 0 else len(day.t) - 1
    for x in range(i0, i1 + 1):                        # from about 14:00 (02:32); re-checked each minute to 14:30 (A)
        if x + 2 >= len(day.t):
            return
        K = _atm(day, x)
        pair = None
        for d in range(0, 1050, 50):                   # the ATM pair if it fits, else 50 points out on each side, and so on (03:51)
            kc, kp = _key(day, K + d, "C"), _key(day, K - d, "P")
            if kc is None or kp is None:
                break
            S = mid(day, kc, x) + mid(day, kp, x)
            if not np.isfinite(S):
                break
            if S <= MBL03_CAP:                         # the first pair whose premiums total Rs 30 or less (03:06; A)
                pair = (kc, kp)
                break
        if pair is None:
            continue
        legs = []
        for k in pair:
            a = ask(day, k, x + 1)                     # each leg's own cost: the next minute's ask
            if not (np.isfinite(a) and a > 0):
                legs = None
                break
            legs.append((k, a))
        if not legs:
            continue
        for k, a in legs:                              # one leg is sold when its bid reaches 3x its own cost; the other stays (12:35, 14:51)
            y = next((q for q in range(x + 2, len(day.t)) if int(ist[q]) < T(15, 14) and np.isfinite(bid(day, k, q)) and bid(day, k, q) >= MBL03_X * a), None)
            _leg(ctx_, picks, "MBL-03", day, k, day.t[x], None if y is None else day.t[y], frac=1.0, risk_frac=1.0)   # no stop; else the desk's 15:14 (A)
        return                                         # one pair a day (A)


mbl03, mbl03_x = _place2("MBL-03")


# ── MWM-03 Markets With Mack: a gap day's first 1-minute candle (09:15-09:16); a print beyond its high (low) by 09:25 buys the ATM call (put); stop 15 points beyond the other end, 1.5R, stop to cost at +1R ──
META_MWM03 = dict(sid="MWM-03", name="Gap scalp: on a gap of 0.4%+ from the previous close, a print beyond the 9:15-9:16 candle's high (low) by 9:25 buys the ATM call (put); stop 15 points beyond its other end; target 1.5R; stop to cost at +1R",
                  chan="Markets With Mack", video="xDA4B8pZkMs", tfs=(1,), limits="L3", origin="completed")

MWM03_GAP = 0.004                               # a gap of 0.4% or more, up or down (06:08)
MWM03_BUF = 15.0                                # a 15-20 point buffer beyond the candle's far end (18:38; A: the first value, 15)
MWM03_RR = 1.5                                  # the target 1.5 times the stop distance (19:01)
MWM03_LAST = T(9, 25)                           # the entry window 09:16 to 09:25 (17:08)


def _mwm03_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # the previous day's close = its last print (A)
    ist = _ist_min(day)
    i0, i1 = _idx(day, T(9, 15)), _idx(day, T(9, 16))
    if prev is None or i0 != 0 or i1 < 0 or int(ist[0]) != T(9, 15):
        return                                         # a day whose first print is not at 09:15 is not traded (A)
    p0, p1 = float(day.spot[i0]), float(day.spot[i1])
    if not (np.isfinite(p0) and np.isfinite(p1)) or abs(p0 / prev[2] - 1.0) < MWM03_GAP:
        return                                         # only a gap day: the first print against the previous close (06:08)
    H, L = max(p0, p1), min(p0, p1)                    # the first 1-minute candle read as its body: open = the 09:15 print, close = the 09:16 print (A: the plan's 16 Dec rule); its colour does not matter (07:25)
    trades, busy, last = 0, -1, None
    for i in range(i1 + 1, len(day.t)):
        if int(ist[i]) > MWM03_LAST or trades >= 3:    # breaks only to 09:25 (17:33); at most 3 trades a day (A)
            break
        s = float(day.spot[i])
        if i <= busy or not np.isfinite(s):            # one position at a time (A)
            continue
        if s > H:                                      # the high broken: the call (14:42)
            side, stop = 1, L - MWM03_BUF
        elif s < L:                                    # the low broken: the put (14:42)
            side, stop = -1, H + MWM03_BUF
        else:
            continue
        risk = side * (s - stop)                       # the stop beyond the candle's far end (18:38)
        if not risk > 0:
            continue
        key = _key(day, _atm(day, i), "C" if side > 0 else "P")
        if last is not None and key == last and i <= busy + 1:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i, side, stop, s + side * MWM03_RR * risk, be_at=risk)   # target 1.5 times the risk (19:01); the stop to the entry print at +1R (19:12); else 15:14 (A)
        k_ = _atm_leg(ctx_, picks, "MWM-03", day, i, side, i_out, risk)   # the current weekly ATM call / put (17:58)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


mwm03, mwm03_x = _place2("MWM-03")


# ── MWM-04 Markets With Mack: expiry-day 3 PM hero-zero, VWAP leg - the ATM option that was under its own VWAP at 15:00 and closes over it at 15:05 or 15:10 ──
META_MWM04 = dict(sid="MWM-04", name="Expiry-day 3 PM hero-zero, VWAP leg: the ATM option under its own 5-min VWAP at 15:00 that closes above it at 15:05 or 15:10 is bought; stop 30%; half out at +60%, stop to cost; rest at +120%; flat 15:14",
                  chan="Markets With Mack", video="Yd9Kx78oej0", tfs=(1,), limits="L3", origin="completed")

MWM04_STOP = 0.30                               # the stop is 30% of the premium paid (18:06; A: the first of 30-35%)
MWM04_TGT = 1.20                                # the rest at +120% (20:53; A: the first of 120% / 150% / 200%)
MWM04_BASE = T(14, 55)                          # the 5-minute candle that closes at 15:00 (starts 14:55): "before 3:00" (14:32)
MWM04_CHECKS = (T(15, 0), T(15, 5))             # the candles closing at 15:05 and 15:10; nothing later (12:44, 12:51)


def _mwm04_chart(day, key):
    """The option's own 5-minute candles of today from its one-minute mids: (start, close, decision snapshot, session VWAP known at that
    snapshot), VWAP = the running sum of mid x the minute's traded volume over the running volume from 09:15 (A: the recorded volume)."""
    m, v = _mids(day, key), _minute_vol(day, key)
    ok = np.isfinite(m)
    pv, vv = np.cumsum(np.where(ok, m * v, 0.0)), np.cumsum(np.where(ok, v, 0.0))
    _o, _h, _l, c, dec, start = _bars(day.t, m, 5)
    vw = np.array([pv[d] / vv[d] if d >= 0 and vv[d] > 0 else np.nan for d in dec], float)
    return start, c, dec, vw


def _mwm04_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] != day.date:          # only on an expiry day (12:16)
        return
    ist = _ist_min(day)
    _o, _h, _l, _c, ndec, nstart = _ibars(day, 5)      # NIFTY's 5-minute grid: the snapshot at which each candle is known closed
    trades, busy, last, cache = 0, -1, None, {}
    for s0 in MWM04_CHECKS:
        kk = np.flatnonzero(nstart == s0)
        if not len(kk) or int(ndec[kk[0]]) < 0:
            continue
        d = int(ndec[kk[0]])
        if trades >= 3 or d <= busy:                   # one position at a time, 3 trades a day (A)
            continue
        for cp in "CP":                                # the call leg first, else the put leg; the first signal wins (A)
            key = _key(day, _atm(day, d), cp)          # the ATM option at this close (14:22; A: nearest strike to NIFTY now, the contract expiring today)
            if key is None:
                continue
            if key not in cache:
                cache[key] = _mwm04_chart(day, key)
            st, oc, od, vw = cache[key]
            k1 = np.flatnonzero(st == s0)
            k0 = np.flatnonzero(st == MWM04_BASE)
            if not (len(k1) and len(k0)):
                continue
            k1, k0 = int(k1[0]), int(k0[0])
            if not (0 <= od[k1] <= d and 0 <= od[k0] <= d and np.isfinite(vw[k1]) and np.isfinite(vw[k0])):
                continue
            if not (oc[k0] < vw[k0] and oc[k1] > vw[k1]):    # under its own VWAP before 15:00, a close above it at 15:05 / 15:10 (14:32, 17:26)
                continue
            if last is not None and key == last and d <= busy + 1:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            # stop 30% of the premium (18:06); the target +120% (20:53); half booked at +60% = two risks, the stop then at cost (19:14, 19:24)
            k_ = _atm_leg(ctx_, picks, "MWM-04", day, d, 1 if cp == "C" else -1, None, 0.0, stop_frac=MWM04_STOP, target_frac=MWM04_TGT)
            if k_ is None:
                continue
            trades += 1
            i_s = _prem_exit(day, k_, d, MWM04_STOP)   # when a stop at 30% would have left it flat (A: a second signal needs a flat book)
            busy, last = (i_s if i_s is not None else len(day.t)), k_
            break


# +60% = two risks of a 30% stop: half is booked there (he books 30-40% of the quantity; the desk's engine books half, A) and the rest's stop moves to cost
mwm04, mwm04_x = _place3("MWM-04", partial_at_r=2.0)


# ── PRB-06 Nifty Trading by Prabhat Sir: the biggest 15-minute candle of 09:15-10:30, a close beyond its high or low, stop its other end, 1:1 ─
META_PRB06 = dict(sid="PRB-06", name="NIFTY 15 min: the biggest of the first five candles (after a 2-ATR run the plain 09:15-10:30 range); a close beyond its high (low) buys the ATM call (put); stop the breakout candle's other end, 1:1, 3 trades",
                  chan="Nifty Trading by Prabhat Sir", video="7S0LdaGeVNU", tfs=(1,), limits="L3", origin="completed")

PRB06_RALLY = 2.0                       # a "sudden rally": the 10:30 print at least 2 ATR from the 09:15 print (A: the plan's sharp-move default)


def _prb06_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=2)                # the 15-minute chart (08:18)
    ist = _ist_min(day)
    if not len(day.t) or int(ist[0]) != T(9, 15):
        return
    bars = _closed_today(b)
    if len(bars) < 6 or int(b.start[bars[0][0]]) != T(9, 15):
        return
    atr = _atr14(b)
    first5 = [j for j, _d in bars[:5]]                 # five candles exist by 10:30 (08:18)
    j5 = first5[-1]
    big = max(first5, key=lambda q: (float(b.h[q] - b.l[q]), -q))   # the biggest candle by high to low (11:38, 20:36), the first if tied (A)
    sp0, sp1 = float(day.spot[0]), float(b.c[j5])      # the 09:15 print and the 10:30 print (the fifth candle's close)
    only = 0
    if np.isfinite(atr[j5]) and abs(sp1 - sp0) >= PRB06_RALLY * float(atr[j5]):   # a sharp run: the plain 09:15-10:30 high and low (21:14)
        H, L = float(max(b.h[q] for q in first5)), float(min(b.l[q] for q in first5))
        only = 1 if sp1 > sp0 else -1                  # only the side of the run is traded (21:35; A)
    else:
        H, L = float(b.h[big]), float(b.l[big])
    armed = {1: True, -1: True}                        # after a trade a new close beyond needs a close back inside first (18:23; A)
    trades, busy, last = 0, -1, None
    for n in range(5, len(bars)):
        j, d = bars[n]
        c = float(b.c[j])
        if L <= c <= H:
            armed = {1: True, -1: True}
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # candles closing 10:45 to 15:00, 3 trades a day (A)
            break
        side = 1 if c > H else -1 if c < L else 0      # a 15-minute close beyond the high (low) (14:05)
        if not side or (only and side != only) or not armed[side] or d <= busy:
            continue
        stop = float(b.l[j] if side > 0 else b.h[j])   # the breakout candle's other end (12:44; A: both sides)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        armed[side] = False
        tgt = c + side * risk                          # 1:1 (12:55)
        i_out, i_from = None, d
        for jj, dd in bars[n + 1:]:
            hit = _first(day, i_from, dd, lambda s: side * (s - tgt) >= 0)   # a print at the target
            if side * (float(b.c[jj]) - stop) < 0:     # the stop is hit when a candle closes beyond it (17:55); the stop wins within one candle (A)
                i_out = dd
                break
            if hit is not None:
                i_out = hit
                break
            i_from = dd
        if i_out is None:
            i_out = _first(day, i_from, len(day.t) - 1, lambda s: side * (s - tgt) >= 0)   # else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "PRB-06", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


prb06, prb06_x = _place2("PRB-06")


# ── PRB-07 Nifty Trading by Prabhat Sir: the open and close of the first hour as a zone, a green (red) 15-minute close beyond it, stop at the other level, 2:1 ─
META_PRB07 = dict(sid="PRB-07", name="NIFTY first-hour zone (open and close, 09:15-10:15): a green 15-minute close above it buys the ATM call, a red close below it the put; stop the opposite level, 2:1, after a stop only the other side",
                  chan="Nifty Trading by Prabhat Sir", video="cxWEkjP7gVQ", tfs=(1,), limits="L3", origin="completed")

PRB07_WIDE = 1.0                        # a zone "a lot of difference" wide: at least 1 x ATR (14) of the 15-minute chart (A)


def _prb07_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=2)                # the 15-minute chart for entries (06:17)
    ist = _ist_min(day)
    if not len(day.t) or int(ist[0]) != T(9, 15):
        return
    hour = [i for i in range(len(day.t)) if int(ist[i]) < T(10, 15) and np.isfinite(day.spot[i])]
    if not hour or int(ist[hour[-1]]) < T(10, 14):     # the hour's prints must reach 10:14 (A)
        return
    op, cl = float(day.spot[hour[0]]), float(day.spot[hour[-1]])   # the open (09:15 print) and close (last print before 10:15) of the first 1-hour candle (05:10; A)
    UP, DN = max(op, cl), min(op, cl)                  # the open and the close, not the high and low (05:10, 09:59)
    atr = _atr14(b)
    prior = [q for q in np.flatnonzero(b.off == 0) if int(b.start[q]) == T(10, 0)]
    if not prior or not np.isfinite(atr[prior[0]]):
        return
    wide = UP - DN >= PRB07_WIDE * float(atr[prior[0]])   # a wide zone: the stop on a touch; a narrow one: on a close (15:01; A: ATR as at 10:15)
    bars = [x for x in _closed_today(b) if int(b.start[x[0]]) >= T(10, 15)]   # the first four candles are the hour itself (12:49)
    trades, busy, last, blocked = 0, -1, None, 0
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # candles closing 10:30 to 15:00, 3 trades a day (A)
            break
        o, c = float(b.o[j]), float(b.c[j])
        side = 1 if (c > o and c > UP) else -1 if (c < o and c < DN) else 0   # a green close above the upper level, a red close below the lower (11:21, 06:20)
        if not side or d <= busy or side == blocked:   # after a stop-out only the opposite side (21:55; A)
            continue
        stop = DN if side > 0 else UP                  # the opposite level (14:17)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = c + 2 * side * risk                      # at least 2:1 (18:24; A: taken as 2:1, no trail)
        i_out, stopped, i_from = None, False, d
        for jj, dd in bars[n + 1:]:
            if wide:                                   # a wide zone: the stop at the first print through the level (15:01)
                x = _first(day, i_from, dd, lambda s: side * (s - stop) <= 0 or side * (s - tgt) >= 0)
                if x is not None:
                    i_out, stopped = x, side * (float(day.spot[x]) - stop) <= 0
                    break
            else:                                      # a narrow zone: a 15-minute close beyond the level (15:01)
                x = _first(day, i_from, dd, lambda s: side * (s - tgt) >= 0)
                if x is not None:
                    i_out = x
                    break
                if side * (float(b.c[jj]) - stop) < 0:
                    i_out, stopped = dd, True
                    break
            i_from = dd
        if i_out is None:                              # prints after the last closed candle; else the desk's 15:14
            x = _first(day, i_from, len(day.t) - 1, lambda s: side * (s - stop) <= 0 or side * (s - tgt) >= 0) if wide else \
                _first(day, i_from, len(day.t) - 1, lambda s: side * (s - tgt) >= 0)
            if x is not None:
                i_out, stopped = x, wide and side * (float(day.spot[x]) - stop) <= 0
        k = _atm_leg(ctx_, picks, "PRB-07", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        blocked = side if stopped else 0
        busy, last = (i_out if i_out is not None else len(day.t)), k


prb07, prb07_x = _place2("PRB-07")


# ── PRB-08 Prabhat Sir: the option's own first 15-minute candle - NIFTY's first candle sets the side; the green option candle on 2x volume among ATM +-3 is bought at 9:30; stop its low, target 1:2 ──
META_PRB08 = dict(sid="PRB-08", name="First 15-minute option candle: NIFTY's first candle sets the side; of the 7 strikes ATM +-3 the one whose 9:15-9:30 candle is green on 2x the average volume (previous 10) is bought; stop its low; 1:2; one trade a day",
                  chan="Nifty Trading by Prabhat Sir", video="Jnd4NNItgR0", tfs=(1,), limits="L3", origin="completed")

PRB08_VOL = 2.0                                 # volume double the average (13:49, 28:41)
PRB08_N = 10                                    # the average of the previous 10 15-minute candles (A: the plan's default)
PRB08_SPAN = 3                                  # two or three strikes either side of where the market stands (18:53; A: ATM +-3)


def _prb08_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = O.previous_session(days, di)
    ist = _ist_min(day)
    if prev is None or not len(day.t) or int(ist[0]) != T(9, 15) or not day.exp:
        return                                         # a day whose first print is not at 09:15 is not traded (A)
    o, h, l, c, dec, start = _ibars(day, 15)           # NIFTY's first 15-minute candle (21:41)
    if not len(c) or int(start[0]) != T(9, 15) or int(dec[0]) < 0 or c[0] == o[0]:
        return                                         # no colour: no trade (A)
    d = int(dec[0])                                    # the candle is known closed at this snapshot (09:30; A)
    side = -1 if c[0] < o[0] else 1                    # a red first candle: the puts' candles are green, only puts are checked (21:41); green: calls
    cp = "C" if side > 0 else "P"
    atm = _atm(day, d)
    if not np.isfinite(atm):
        return
    cand = []
    for m in range(-PRB08_SPAN, PRB08_SPAN + 1):       # the strikes around the money on that side, the current weekly expiry (18:53; A)
        key = _key(day, atm + OPT_STEP * m, cp)
        pk = (key[0], key[1], key[2]) if key else None
        if key is None or pk not in prev.q:
            continue
        po, ph_, pl_, pc_, pdec, pst, pv = _pbars(day, key, 15)
        if not len(pst) or int(pst[0]) != T(9, 15) or not (0 <= int(pdec[0]) <= d):
            continue
        qo, qh, ql, qc, qdec, qst, qv = _pbars(prev, key, 15)        # the previous session's candles of the same contract (A)
        if len(qv) < PRB08_N:
            continue
        avg = float(np.mean(qv[-PRB08_N:]))            # the average volume: the previous 10 candles (28:41; A)
        if not (pc_[0] > po[0] and avg > 0 and pv[0] >= PRB08_VOL * avg):    # its own first candle green on twice the average volume (21:21, 13:49)
            continue
        itm = side * (atm - key[1]) > 0
        cand.append((abs(key[1] - atm), 0 if itm else 1, key, float(pl_[0])))
    if not cand:
        return                                         # none qualifies: no trade today (A)
    _dist, _t, key, low = min(cand, key=lambda x: x[:3])   # the qualifying one nearest the money, the in-the-money one on a tie (A)
    m = _mids(day, key)
    x = next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)
    if x is None:
        return
    E = float(ask(day, key, x))                        # entry at the ask of the next minute (A)
    if not (np.isfinite(E) and E > low):
        return
    tgt = E + 2.0 * (E - low)                          # the stop at the candle's low (14:13); target twice the risk (31:48)
    y = None
    for q in range(x, len(m)):                         # the bid touching the stop, or reaching the target; the stop first in one minute (A)
        if int(ist[q]) >= T(15, 14):
            break
        bq = float(bid(day, key, q))
        if np.isfinite(bq) and (bq <= low or bq >= tgt):
            y = q
            break
    _leg(ctx_, picks, "PRB-08", day, key, day.t[d], None if y is None else day.t[y], frac=0.95,
         risk_frac=min(max((E - low) / E, MIN_RISK_FRAC), 0.95))      # sized on the premium risk; else out by 15:14 (A); one trade a day


prb08, prb08_x = _place2("PRB-08")


# ── QSP-01 Quantsapp: the high and low of 09:30-10:30 on NIFTY, a 5-minute close beyond it buys the ATM call (put), stop the last fractal swing, 1:2 ─
META_QSP01 = dict(sid="QSP-01", name="NIFTY 5 min: high and low of 09:30-10:30; after 10:30 a close above it buys the ATM call, a close below it the put; stop the last 5-bar fractal swing, target 1:2, to 15:00, at most 3 trades",
                  chan="Quantsapp", video="kJmx5KcXGh0", tfs=(1,), limits="L3", origin="completed")


def _qsp01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # 5-minute candles (A: the video names no timeframe; the plan's default); earlier sessions warm the fractals
    ist = _ist_min(day)
    if not len(day.t) or int(ist[0]) != T(9, 15):
        return
    bars = _closed_today(b)
    zone = [j for j, _d in bars if T(9, 30) <= int(b.start[j]) < T(10, 30)]   # the high and low from 9:30 to about 10:30 (08:15, 08:21; A: to the 10:30 close)
    if len(zone) < 12:
        return
    H, L = float(max(b.h[j] for j in zone)), float(min(b.l[j] for j in zone))
    armed = {1: True, -1: True}                        # after a trade a new signal needs a close back inside the zone first, or the other side (A)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(b.start[j]) < T(10, 30):                # no trade in the zone's own hour (08:15)
            continue
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # signals from 10:30 to 15:00, 3 trades a day (A)
            break
        c = float(b.c[j])
        if L <= c <= H:
            armed = {1: True, -1: True}
        side = 1 if c > H else -1 if c < L else 0      # a close beyond the zone: breakout above buys the call (03:29), breakdown the put (03:26; A: a 5-minute close)
        if not side or not armed[side] or d <= busy:   # one position at a time (A)
            continue
        stop = _swing_stop(b, j, side, c)              # the latest swing: the last 5-bar fractal low (high), else the last 5 candles' extreme (13:41; A)
        if not np.isfinite(stop):
            continue
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        armed[side] = False
        i_out = _spot_exit(day, d, side, stop, c + 2 * side * risk)   # target 1:2 (14:32); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "QSP-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


qsp01, qsp01_x = _place2("QSP-01")


# ── RCT-01 Rich Traders: the first 5-minute candle opens at its low (high) and closes up (down); a print beyond it buys, a too-big one waits for a 50% pullback ─
META_RCT01 = dict(sid="RCT-01", name="NIFTY 5 min first candle opens at its low (high) and closes up (down): a print above its high (below its low) buys the ATM call (put); a too-big candle waits for a 50% pullback and a candle the trade's way; stop the open, 1:2, one trade",
                  chan="Rich Traders", video="SazY5tYUaHU", tfs=(1,), limits="L3", origin="completed")


def _rct01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # the 5-minute chart (01:32; A: the first of "5 or 15 minutes")
    if int((b.off < 0).sum()) < 10:                    # the previous 10 candles for the "too big" average (A)
        return
    bars, ist = _closed_today(b), _ist_min(day)
    if not bars or int(ist[0]) != T(9, 15) or int(b.start[bars[0][0]]) != T(9, 15):
        return                                         # a day whose first print is not at 09:15 is not traded (A)
    j0, d0 = bars[0]                                   # the first 5-minute candle, known closed at its last minute (02:10: never before it closes)
    op, hi, lo, cl = float(b.o[j0]), float(b.h[j0]), float(b.l[j0]), float(b.c[j0])
    if lo == op and cl > op:                           # open-low: no print under the open, the candle closes up (00:39; A: strict, on the prints)
        side = 1
    elif hi == op and cl < op:                         # open-high: the mirror (01:08)
        side = -1
    else:
        return
    q = np.flatnonzero(b.start < T(15, 15))            # the recorder's print stands still from 15:15: no bodies to average (A)
    big = np.zeros(len(b.c), bool)
    big[q] = _big(b.o[q], b.h[q], b.l[q], b.c[q])      # "too big" (02:10; A: the plan's big-candle default)
    stop = op                                          # the stop at the open (05:40; A: the open-high example; the open-low's low is the same print)
    i_in, s_in = None, None
    if not big[j0]:                                    # not too big: the entry is the break of the candle (02:17)
        lvl = hi if side > 0 else lo
        for i in range(d0 + 1, len(day.t)):
            s = float(day.spot[i])
            if int(ist[i]) >= B2_LAST_ENTRY:
                break
            if not np.isfinite(s):
                continue
            if side * (s - stop) <= 0:                 # the stop level printed first: no trade (A)
                break
            if side * (s - lvl) > 0:                   # the first print beyond the candle's high (low) after it closed (02:17; A)
                i_in, s_in = i, s
                break
    else:                                              # too big: wait for a 50% retracement, then a candle the trade's way (02:10, 03:16)
        mid_ = (hi + lo) / 2.0                         # 50% of the candle's range (A)
        i_t = None
        for i in range(d0 + 1, len(day.t)):
            s = float(day.spot[i])
            if int(ist[i]) >= B2_LAST_ENTRY:
                break
            if not np.isfinite(s):
                continue
            if side * (s - stop) <= 0:                 # the stop level printed before the pullback: no trade (A)
                break
            if side * (s - mid_) <= 0:                 # price came back to the midpoint
                i_t = i
                break
        if i_t is not None:
            st_t = T(9, 15) + ((int(ist[i_t]) - T(9, 15)) // 5) * 5
            i_c = _first(day, i_t, len(day.t) - 1, lambda s: side * (s - stop) <= 0)   # the stop printed before the entry cancels it (A)
            for j, d in bars[1:]:
                if int(ist[d]) >= B2_LAST_ENTRY or (i_c is not None and i_c <= d):
                    break
                if int(b.start[j]) < st_t + 5:         # the next 5-minute candle after the one holding the touch (A)
                    continue
                if side * (float(b.c[j]) - float(b.o[j])) > 0:   # a candle in the trade's direction, entered at its close (03:16; A)
                    i_in, s_in = d, float(b.c[j])
                    break
    if i_in is None:
        return
    risk = side * (s_in - stop)
    if not risk > 0:
        return
    i_out = _spot_exit(day, i_in, side, stop, s_in + 2 * side * risk)   # target twice the risk (02:33; A: "minimum 1:2" read as 1:2); else 15:14 (A)
    _atm_leg(ctx_, picks, "RCT-01", day, i_in, side, i_out, risk)       # one trade a day (A); the current weekly ATM call / put (A)


rct01, rct01_x = _place2("RCT-01")


# ── ROS-02 Roshan Mishra: a 15-minute close over the 20 EMA with RSI 14 over 50 arms a call (mirror: put); its high (low) broken, valid to the end of the next session ──
META_ROS02 = dict(sid="ROS-02", name="NIFTY 15 min: first close above (below) the 20 EMA with RSI 14 above (below) 50 arms a trigger at its high (low), valid to the next session's end; a print through it buys the ATM call (put); stop the swing, 1:2; 3 a day",
                  chan="ROSHAN MISHRA", video="15D1kef8X54", tfs=(1,), limits="L3", origin="completed")

ROS02_WARM = 50                         # at least 50 earlier 15-minute candles for the EMA 20 and RSI 14 (A)


def _ros02_sess(b, day, bars, pend, e20, r14, cb):
    """One session of the trigger book. bars = [(bar index in b, decision snapshot)] of that session's closed candles;
    pend = {side: (trigger, armed-at snapshot) or None} carried in (armed-at -1); cb(i, side, sp, j) is called when a
    pending trigger is first printed through (the entry decided at snapshot i) and returns True to stop the session."""
    ist = _ist_min(day)
    n = -1
    start_i = bars[0][1] if bars else len(day.t)
    for i in range(start_i, len(day.t)):
        while n + 1 < len(bars) and bars[n + 1][1] <= i:   # a candle just closed at this snapshot
            n += 1
            j, d = bars[n]
            c = float(b.c[j])
            if not (np.isfinite(e20[j]) and np.isfinite(r14[j]) and np.isfinite(e20[j - 1]) and np.isfinite(r14[j - 1])):
                continue
            up = c > e20[j] and r14[j] > 50                # a close above the 20 EMA with RSI over 50 (04:57, 06:57)
            dn = c < e20[j] and r14[j] < 50                # the put side (07:55, 08:16)
            pu = float(b.c[j - 1]) > e20[j - 1] and r14[j - 1] > 50
            pd = float(b.c[j - 1]) < e20[j - 1] and r14[j - 1] < 50
            if c < e20[j]:
                pend[1] = None                             # a close on the wrong side of the EMA cancels a pending call (A)
            if c > e20[j]:
                pend[-1] = None
            if int(ist[d]) < B2_LAST_ENTRY:
                if up and not pu:                          # the first candle of a qualifying run is the signal (A)
                    pend[1], pend[-1] = (float(b.h[j]), d), None       # its high is the trigger; a newer signal replaces, an opposite one cancels (A)
                elif dn and not pd:
                    pend[-1], pend[1] = (float(b.l[j]), d), None
        sp = float(day.spot[i])
        if n < 0 or int(ist[i]) >= B2_LAST_ENTRY or not np.isfinite(sp):
            continue
        for sd in (1, -1):
            p = pend.get(sd)
            if p is not None and p[1] < i and sd * (sp - p[0]) > 0:   # the next candle breaks the signal candle's high (low) (04:57, 08:16)
                pend[sd] = None                            # a trigger is used up by its first print through it, trade or not (A)
                if cb(i, sd, sp, bars[n][0]):
                    return


def _ros02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=6)                # the 15-minute chart (03:55)
    if int((b.off < 0).sum()) < ROS02_WARM:
        return
    e20, r14 = I.ema(b.c, 20), I.rsi(b.c, 14)          # EMA 20 and RSI 14 (03:13; his RSI levels both at 50, 02:35)
    prev = np.flatnonzero(b.off == -1)
    pend = {1: None, -1: None}
    if len(prev) and di >= 1:                          # the previous session: a trigger armed there and not yet printed through is still valid today (08:16)
        pd_ = days[di - 1]
        o_, h_, l_, c_, dec_, st_ = _ibars(pd_, 15)
        if len(c_) == len(prev):
            pbars = [(int(prev[k]), int(dec_[k])) for k in range(len(c_)) if int(dec_[k]) >= 0 and int(st_[k]) < T(15, 15)]
            _ros02_sess(b, pd_, pbars, pend, e20, r14, lambda i, sd, sp, j: False)   # (A) a trigger its prints went through is used up; no trade is made on that session
    state = dict(trades=0, busy=-1, last=None)
    pend = {sd: (None if v is None else (v[0], -1)) for sd, v in pend.items()}   # carried triggers may fill from today's first closed candle (A)

    def enter(i, sd, sp, j):
        if state["trades"] >= 3:
            return True
        if i <= state["busy"]:                         # one position at a time (A)
            return False
        stop = _swing_stop(b, j, sd, sp)               # the swing low / high (05:08, 07:15; A: the plan's swing stop)
        if not np.isfinite(stop):
            return False
        risk = sd * (sp - stop)
        if not risk > 0:
            return False
        if state["last"] is not None and i == state["busy"] + 1 and _key(day, _atm(day, i), "C" if sd > 0 else "P") == state["last"]:
            return False                               # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i, sd, stop, sp + 2 * sd * risk)   # target twice the risk (07:18; A: 1:2); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "ROS-02", day, i, sd, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            return False
        state["trades"] += 1
        state["busy"], state["last"] = (i_out if i_out is not None else len(day.t)), k
        return False

    bars = _closed_today(b)
    if bars:
        _ros02_sess(b, day, bars, pend, e20, r14, enter)


ros02, ros02_x = _place2("ROS-02")


# ── SET-02 Smart & Easy Trade: the one-candle breakout - a 5-minute candle closing beyond the previous candle's high (low) at a key level, entered at its close ──
META_SET02 = dict(sid="SET-02", name="NIFTY 5 min: after a down (up) candle, a candle closing above its high (below its low) at the previous day's high / low or the 09:15-09:30 range buys the ATM call (put) at its close; stop its low (high), 1:2; 3 a day",
                  chan="Smart & Easy Trade", video="wrmdlFVLztU", tfs=(1,), limits="L3", origin="completed")


def _set02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # the 5-minute chart (07:02; A: his title and NIFTY example)
    p = _prev_hlc(days, di)
    rg = _orb(day, 15)                                 # the 09:15-09:30 range, usable once it has closed (A: the plan's level default)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    bars = _closed_today(b)
    for n in range(1, len(bars)):                      # S needs the candle before it of today: from the 09:20 candle (A)
        (jp, _dp), (j, d) = bars[n - 1], bars[n]
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # decisions to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        levels = []                                    # the key areas: previous day's high and low, the opening range (06:05, 09:34; A)
        if p is not None:
            levels += [p[0], p[1]]
        if rg is not None and d >= rg[2]:
            levels += [rg[0], rg[1]]
        po, pc, ph, pl = float(b.o[jp]), float(b.c[jp]), float(b.h[jp]), float(b.l[jp])
        c, hi, lo = float(b.c[j]), float(b.h[j]), float(b.l[j])
        if c > ph and pc < po:                         # a candle closing above the previous high after a down candle (03:51, 03:45; A)
            side, stop = 1, lo                         # stop at the breaking candle's low (04:28)
        elif c < pl and pc > po:                       # the mirror: a close below the previous low after an up candle (05:02)
            side, stop = -1, hi                        # stop at its high
        else:
            continue                                   # a candle inside the previous one: no decision (05:25)
        if not any(_touches(max(ph, hi), min(pl, lo), lv, side) and side * (c - lv) > 0 for lv in levels):
            continue                                   # at a level: the pair's low (high) within 0.05% of it and the close back beyond it (09:34; A)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + 2 * side * risk)   # target 1:2 (05:09); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "SET-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


set02, set02_x = _place2("SET-02")


# ── SIN-02 Strategy in minutes: the 13:15 thirty-minute candle after a strong move - a break of its far end buys the reversal, exit at 1:1 ──
META_SIN02 = dict(sid="SIN-02", name="NIFTY 30 min 13:15 candle after a 2-ATR move: in an up (down) move a print under its low (over its high) buys the ATM put (call); stop its other end, exit 1:1 (one candle range); level valid 3 sessions",
                  chan="Strategy in minutes", video="DbI6bz7QnyI", tfs=(1,), limits="L3", origin="moved+completed")

SIN02_DAYS = 2                          # the level works for three days (12:50): the setup day and the two sessions after it (A)


def _sin02_scan(day, ist, side, H, L, i0):
    """The first event of a setup in one session from print i0: ("cancel", i) when NIFTY prints through the stop end, ("fire", i) at
    the first print through the trigger inside the entry window (a print before 15:00), else None."""
    trig, stp = (H, L) if side > 0 else (L, H)
    for i in range(i0, len(day.t)):
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if side * (s - stp) <= 0:                      # a print through the other end (the stop) cancels the setup (11:57; A)
            return "cancel", i
        if int(ist[i]) < B2_LAST_ENTRY and side * (s - trig) > 0:   # the first print through the trigger end (08:30), before 15:00 (A)
            return "fire", i
    return None


def _sin02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 30, n_prev=6)                # his 30-minute chart (03:05); candles from 09:15
    if int((b.off < 0).sum()) < 40:
        return
    atr = _atr14(b)
    ist = _ist_min(day)
    live = []                                          # setups still valid today: (side, H, L, first print to scan today)
    for off in range(-SIN02_DAYS, 1):
        idx = np.flatnonzero(b.off == off)
        js = [int(j) for j in idx if int(b.start[j]) == T(13, 15)]
        if not js or di + off < 0:
            continue
        j = js[0]
        if j < 1 or int(b.start[j - 1]) != T(12, 45) or int(b.off[j - 1]) != off:
            continue
        sd = di + off
        dec = int(b.dec[j]) if off == 0 else int(_ibars(days[sd], 30)[4][list(idx).index(j)])
        if dec < 0:                                    # the 13:15 candle (13:15-13:45) is not closed yet: no setup (03:19)
            continue
        up = _moved(b, atr, j - 1, 1)                  # a strong move before: the close at 13:15 is 2 ATR beyond the close 10 candles earlier (03:19; A)
        dn = _moved(b, atr, j - 1, -1)
        if up == dn:
            continue
        side = -1 if up else 1                         # a reversal: an up move buys the put, a down move the call (03:40, 07:38, 15:40)
        H, L = float(b.h[j]), float(b.l[j])
        if not H > L:
            continue
        dead, i0 = False, dec + 1
        for k in range(off, 0):                        # earlier sessions: used up when a trigger or a stop-end print came there (A)
            ev = _sin02_scan(days[di + k], _ist_min(days[di + k]), side, H, L,
                             dec + 1 if k == off else 1)
            if ev is not None:
                dead = True
                break
        if not dead:
            live.append((side, H, L, dec + 1 if off == 0 else 1))
    events = []
    for side, H, L, i0 in live:
        ev = _sin02_scan(day, ist, side, H, L, i0)
        if ev is not None and ev[0] == "fire":
            events.append((ev[1], side, H, L))
    trades, busy, last = 0, -1, None
    for i, side, H, L in sorted(events):
        if trades >= 3:
            break
        if i <= busy:                                  # one position at a time; the setup is used up (A)
            continue
        s_in = float(day.spot[i])
        stop = H if side < 0 else L                    # the same candle's other end (11:57)
        tgt = L - (H - L) if side < 0 else H + (H - L)   # 1:1: one candle range beyond the broken end (18:25; A)
        risk = side * (s_in - stop)
        if not risk > 0 or not side * (tgt - s_in) > 0:
            continue                                   # no room to the target: no trade (A)
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i, side, stop, tgt)    # else the desk's 15:14, no carry overnight (A)
        k = _atm_leg(ctx_, picks, "SIN-02", day, i, side, i_out, risk)   # the current weekly ATM put / call (20:27; A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


sin02, sin02_x = _place2("SIN-02")


# ── SMV-01 Stock Market Vidyalay Odia: three white soldiers / three black crows on 15 minutes, bought at the third candle's close ──
META_SMV01 = dict(sid="SMV-01", name="Three white soldiers / three black crows on 15 minutes (shown on Bank Nifty, traded on NIFTY): three rising green candles in a row buy the ATM call at the third close (three falling red ones the put); stop the pattern's other end, target 1:2",
                  chan="Stock Market Vidyalay Odia", video="cVQ_LvEYEZI", tfs=(1,), limits="L3", origin="moved+completed")


def _smv01_pat(b, j, side):
    """Three white soldiers (side +1) / three black crows (-1) ending at closed bar j of a _series: three consecutive candles of
    today, each in the pattern's colour, each closing beyond the previous close, each opening beyond (or at) the previous open and
    not more than 0.05% beyond the previous close, each closing in the outer quarter of its own range (A: the standard definition)."""
    if j < 2 or any(int(b.off[q]) != 0 for q in (j - 2, j - 1, j)):
        return False
    for q in (j - 2, j - 1, j):
        o, h, l, c = float(b.o[q]), float(b.h[q]), float(b.l[q]), float(b.c[q])
        if side * (c - o) <= 0 or not h > l:
            return False
        if side > 0 and (c - l) < 0.75 * (h - l):
            return False
        if side < 0 and (h - c) < 0.75 * (h - l):
            return False
    for q in (j - 1, j):
        o, c, po, pc = float(b.o[q]), float(b.c[q]), float(b.o[q - 1]), float(b.c[q - 1])
        if side * (c - pc) <= 0 or side * (o - po) < 0 or side * (o - pc) > TOL * pc:
            return False
    return True


def _smv01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=1)                # the 15-minute chart (05:20; A: NIFTY candles from the recorder's prints)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last, used = 0, -1, None, -1         # used: the position of the last candle of the previous pattern
    for n in range(2, len(bars)):
        j, d = bars[n]
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        if n - 2 <= used:                              # a fourth candle in the same run is not a new pattern (A)
            continue
        side = 1 if _smv01_pat(b, j, 1) else -1 if _smv01_pat(b, j, -1) else 0
        if not side:
            continue
        used = n                                       # the pattern is used up, trade or not (A)
        if d <= busy:                                  # one position at a time (A)
            continue
        c = float(b.c[j])
        stop = min(float(b.l[q]) for q in (j - 2, j - 1, j)) if side > 0 else max(float(b.h[q]) for q in (j - 2, j - 1, j))
        risk = side * (c - stop)                       # the pattern's other end (A)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + 2 * side * risk)   # target 1:2 (08:34); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "SMV-01", day, d, side, i_out, risk)   # the ATM call / put of the current weekly expiry (07:04; A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


smv01, smv01_x = _place2("SMV-01")


# ── STM-02 Stock Menthol: the 09:15-09:30 box (at least 25% of the average daily range), a reversal candle outside it, a break of its end ──
META_STM02 = dict(sid="STM-02", name="NIFTY 09:15-09:30 box of 25% of the 5-day average range or more: outside it, a 3-min hammer or 1-min engulfing, a print past its high (low) by 10:45 buys the ATM call (put); stop its far end, target the box's far side",
                  chan="Stock Menthol", video="I00ZqVg4BPA", tfs=(1,), limits="L3", origin="completed")

STM02_SHARE, STM02_DAYS = 0.25, 5       # the box against the average daily range: 25% (03:00), the previous 5 sessions (A: no period given)
STM02_END = T(10, 45)                   # the setup is for 9:15 to 10:45 (01:07)


def _stm02_adr(days, di):
    """The average daily range the desk can build: the mean of (day high - day low) of the NIFTY prints over the 5 stored sessions
    before day di; None if fewer are stored (A)."""
    if di < STM02_DAYS:
        return None
    r = []
    for p in days[di - STM02_DAYS:di]:
        x = np.asarray(p.spot, float)
        x = x[np.isfinite(x)]
        if not len(x):
            return None
        r.append(float(x.max() - x.min()))
    return float(np.mean(r))


def _stm02_ctx(ctx_, picks, days, di):
    day = days[di]
    adr, rg, ist = _stm02_adr(days, di), _orb(day, 15), _ist_min(day)   # the box: the 09:15-09:30 candle's high and low (02:07)
    if adr is None or rg is None or not (rg[0] - rg[1]) >= STM02_SHARE * adr:   # a small opening candle: no trade that day (03:00, 03:36)
        return
    BH, BL, _d0 = rg
    sigs = []                                          # (entry snapshot, side, stop, target)

    def entry(d, t0, t1, side, trig, stop):
        """The first print past the signal candle's end during the next candle (IST minutes t0..t1-1), by 10:45 (05:05, 06:02; A)."""
        i_end = max((i for i in range(d, len(day.t)) if int(ist[i]) < t1), default=d)
        i_in = _first(day, d, i_end, lambda s: side * (s - trig) > 0)
        if i_in is None or int(ist[i_in]) < t0 or int(ist[i_in]) > STM02_END:
            return
        s_in = float(day.spot[i_in])
        tgt = BH if side > 0 else BL                   # the box's opposite side (05:19)
        if side * (tgt - s_in) <= 0 or not side * (s_in - stop) > 0:
            return                                     # the target is not beyond the entry: no trade (A)
        sigs.append((i_in, side, stop, tgt))

    o1, h1, l1, c1, dec1, st1 = _ibars(day, 1)         # 1-minute candles = the prints (A: the plan's 1-minute rule); the engulfing (04:39)
    for j in range(2, len(c1)):
        if int(dec1[j]) < 0 or int(st1[j]) < T(9, 31) or int(st1[j]) + 1 >= STM02_END:
            continue
        if int(st1[j]) - int(st1[j - 1]) != 1 or int(st1[j - 1]) - int(st1[j - 2]) != 1:
            continue
        p0, p1, p2 = float(c1[j - 2]), float(c1[j - 1]), float(c1[j])
        if p1 < p0 and p2 >= p0 and p1 < BL:           # a minute that falls out of the box, then one back to the print before the fall (A)
            entry(int(dec1[j]), int(st1[j]) + 1, int(st1[j]) + 2, 1, p2, p1)   # stop the engulfing candle's low (06:05)
        if p1 > p0 and p2 <= p0 and p1 > BH:
            entry(int(dec1[j]), int(st1[j]) + 1, int(st1[j]) + 2, -1, p2, p1)
    b3 = _series(days, di, 3, n_prev=0)                # the hammer / inverted hammer on 3-minute candles (04:30; A: the wick rule)
    shape = _hammer(b3.o, b3.h, b3.l, b3.c) | _star(b3.o, b3.h, b3.l, b3.c)
    for j, d in _closed_today(b3):
        st = int(b3.start[j])
        if int(ist[d]) < T(9, 31) or st + 3 >= STM02_END or b3.o[j] == b3.c[j] or not shape[j]:
            continue
        if float(b3.l[j]) < BL:                        # the candle's low outside the box: a long (A)
            entry(d, st + 3, st + 6, 1, float(b3.h[j]), float(b3.l[j]))
        if float(b3.h[j]) > BH:
            entry(d, st + 3, st + 6, -1, float(b3.l[j]), float(b3.h[j]))
    trades, busy, last = 0, -1, None
    for i, side, stop, tgt in sorted(sigs):
        if trades >= 3:                                # 3 trades a day (A)
            break
        if i <= busy:                                  # one position at a time (A)
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        s_in = float(day.spot[i])
        i_out = _spot_exit(day, i, side, stop, tgt)    # the stop at the signal candle's far end, the box's far side as the target; else 15:14 (A)
        k = _atm_leg(ctx_, picks, "STM-02", day, i, side, i_out, side * (s_in - stop))   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


stm02, stm02_x = _place2("STM-02")


# ── TCH-03 Trader Chitra: Camarilla R3 / S3 reversal on the 5-minute chart, the very next candle breaking the reversal candle's end, out at S1 / R1 ──
META_TCH03 = dict(sid="TCH-03", name="NIFTY 5 min Camarilla R3/S3 reversal: a candle touching R3 (S3) and closing back inside, then a print under its low (over its high) buys the ATM put (call); stop its far end, whole position out at S1 (R1)",
                  chan="Trader Chitra", video="svp49UtXxLg", tfs=(1,), limits="L3", origin="completed")


def _tch03_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # the previous day's high, low and close (01:35)
    if p is None:
        return
    cam = _camarilla(*p)                               # the Camarilla levels (A: the platform's formulas)
    R3, S3, R1, S1 = cam["R3"], cam["S3"], cam["R1"], cam["S1"]
    b = _series(days, di, 5, n_prev=0)                 # the 5-minute chart (04:58)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if trades >= 3:                                # 3 trades a day (A)
            break
        o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
        st = int(b.start[j])
        if _touches(h, l, R3, -1) and o < R3 and c < R3:        # a candle touches R3 from inside and closes back inside: the reversal candle (05:29; A: 0.05%)
            side, stop, trig, tgt = -1, h, l, S1       # a put; stop at the reversal candle's high (08:55; A); out at S1 (06:57, 15:00)
        elif _touches(h, l, S3, 1) and o > S3 and c > S3:       # the mirror at S3 (08:22)
            side, stop, trig, tgt = 1, l, h, R1
        else:
            continue
        i_end = max((i for i in range(d, len(day.t)) if int(ist[i]) < st + 10), default=d)
        i_in = _first(day, d, i_end, lambda s: side * (s - trig) > 0)   # the very next candle breaks the reversal candle's low (high) (05:29, 08:22); else it is void (A)
        if i_in is None or int(ist[i_in]) >= B2_LAST_ENTRY or i_in <= busy:   # entries 09:20 to 15:00; one position at a time (A)
            continue
        s_in = float(day.spot[i_in])
        risk = side * (s_in - stop)
        if not risk > 0 or side * (tgt - s_in) <= 0:   # the target level is not beyond the entry: no trade (A)
            continue
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i_in, side, stop, tgt)   # the whole position out at the first target (15:00); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "TCH-03", day, i_in, side, i_out, risk)   # the current weekly ATM put / call (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


tch03, tch03_x = _place2("TCH-03")


# ── TCH-04 Trader Chitra: Camarilla R4 / S4 breakout on the 5-minute chart, the very next candle breaking the breakout candle's end, target R5 / S5 with a trail ──
META_TCH04 = dict(sid="TCH-04", name="NIFTY 5 min Camarilla R4/S4 breakout: a close beyond R4 (S4), then a print over its high (under its low) buys the ATM call (put); stop its far end, target R5 (S5), trail after +1R",
                  chan="Trader Chitra", video="svp49UtXxLg", tfs=(1,), limits="L3", origin="completed")


def _tch04_trail(day, b, bars, n, side, i_in, stop0, R, tgt):
    """The plan's trail (set 01's NJO-17, started at the entry print): the first stop stays until a close of chart b is 1R beyond
    the entry; then after each close the stop is the best close since the entry less 1R, never loosened. NIFTY at the target
    sells all. Returns the first print through the stop or the target (None: none yet). Each print is tested against the stop set by
    the closes before it. bars = _closed_today(b); n = the breakout candle's position; i_in = the entry's snapshot."""
    s_in = float(day.spot[i_in])
    stop, best, on = float(stop0), None, False
    i_from = i_in
    for jj, dd in bars[n + 1:]:
        if dd <= i_in:
            continue
        x = _first(day, i_from, dd, lambda s, st=stop: side * (s - st) <= 0 or side * (s - tgt) >= 0)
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
    return _first(day, i_from, len(day.t) - 1, lambda s, st=stop: side * (s - st) <= 0 or side * (s - tgt) >= 0)


def _tch04_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # the previous day's high, low and close (01:35)
    if p is None:
        return
    cam = _camarilla(*p)                               # the Camarilla levels (A: the platform's formulas)
    R4, S4, R5, S5 = cam["R4"], cam["S4"], cam.get("R5"), cam.get("S5")
    if R5 is None or S5 is None:
        return
    b = _series(days, di, 5, n_prev=0)                 # the 5-minute chart (04:58)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if trades >= 3:                                # 3 trades a day (A)
            break
        c, h, l = float(b.c[j]), float(b.h[j]), float(b.l[j])
        pc = float(b.c[bars[n - 1][0]]) if n > 0 else None   # the first candle of the day has no candle before it: its close alone counts (A)
        if c > R4 and (pc is None or pc <= R4):        # a candle closes above R4 (04:51; A: the plan's breakout default)
            side, stop, trig, tgt = 1, l, h, R5        # the stop is the breakout candle's low (16:38); target R5 (12:53)
        elif c < S4 and (pc is None or pc >= S4):      # the mirror below S4 (11:06)
            side, stop, trig, tgt = -1, h, l, S5
        else:
            continue
        st = int(b.start[j])
        i_end = max((i for i in range(d, len(day.t)) if int(ist[i]) < st + 10), default=d)
        i_in = _first(day, d, i_end, lambda s: side * (s - trig) > 0)   # the very next candle breaks the breakout candle's high (low) (12:20, 11:12); else void (A)
        if i_in is None or int(ist[i_in]) >= B2_LAST_ENTRY or i_in <= busy:   # entries 09:20 to 15:00; one position at a time (A)
            continue
        s_in = float(day.spot[i_in])
        R = side * (s_in - stop)
        if not R > 0 or side * (tgt - s_in) <= 0:      # the target level is not beyond the entry: no trade (A)
            continue
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _tch04_trail(day, b, bars, n, side, i_in, stop, R, tgt)   # the trail (12:58; A: the plan's trail) and R5 / S5; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "TCH-04", day, i_in, side, i_out, R)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


tch04, tch04_x = _place2("TCH-04")


# ── TCM-01 Trader CA Mohit: 5 EMA two-timeframe line break - a line at the open of a red candle opening above the 5 EMA, a 1-minute cross of it, entry on its high ──
META_TCM01 = dict(sid="TCM-01", name="NIFTY 5 EMA: 5-min green candle over the EMA then a red one opening over it draws a line at its open; a 1-min cross up through it buys the ATM call on its high, stop its low, 1:4 (puts mirror); to 12:00, alternate sides, 2 a day",
                  chan="Trader CA Mohit", video="F5ebrUuTgA0", tfs=(1,), limits="L3", origin="completed")

TCM01_END = T(12, 0)                    # "never follow the strategy after 12:00" (09:19)
TCM01_FOLLOW = 3                        # the next print through the 1-minute candle's high (low) must come within 3 minutes (A)
TCM01_RR = 4.0                          # target 1:4, the first value he states (05:34)


def _tcm01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # the 5-minute chart (01:12); the 5 EMA warms up on the previous session
    e5 = I.ema(b.c, 5)                                 # EMA length 5 (01:33)
    bars, ist = _closed_today(b), _ist_min(day)
    if not bars:
        return
    g = {1: False, -1: False}                          # a green (red) candle closed beyond the EMA has occurred today (02:56)
    line = {1: None, -1: None}                         # (the line's price, the snapshot its candle closed)
    trades, busy, last, last_side = 0, -1, None, 0
    n = -1
    for i in range(bars[0][1], len(day.t)):
        if int(ist[i]) >= TCM01_END or trades >= 2:    # nothing after 12:00 (09:19); one or two entries a day, 2 (00:29; A)
            break
        while n + 1 < len(bars) and bars[n + 1][1] <= i:   # a 5-minute candle has just closed at this snapshot
            n += 1
            j, d = bars[n]
            o, c, e = float(b.o[j]), float(b.c[j]), float(e5[j])
            if not np.isfinite(e):
                continue
            for sd in (1, -1):
                if g[sd] and sd * (o - e) > 0 and sd * (c - o) < 0:   # a red candle opening above the EMA (a green one opening below it): the line at its open (03:06, 03:37)
                    line[sd] = (o, d)                  # the newest such candle replaces an older line (A)
            for sd in (1, -1):
                if sd * (c - o) > 0 and sd * (c - e) > 0:   # a green candle closed above the EMA (a red one below it) (02:56)
                    g[sd] = True
        sp, sp0 = float(day.spot[i]), float(day.spot[i - 1]) if i > 0 else float("nan")
        if not (np.isfinite(sp) and np.isfinite(sp0)) or int(ist[i]) - int(ist[i - 1]) != 1:
            continue
        for sd in (1, -1):
            ln = line[sd]
            if ln is None or i <= ln[1]:
                continue
            L = ln[0]
            if not (sd * (L - sp0) > 0 and sd * (sp - L) > 0):   # a 1-minute candle opening on the wrong side of the line and closing beyond it (04:45; A: the 1-minute rule)
                continue
            line[sd] = None                            # the line's first crossing is its only signal, trade or not (A)
            if i <= busy or sd == last_side:           # one position at a time; calls and puts alternate (09:33)
                continue
            t_end = int(ist[i]) + TCM01_FOLLOW
            i_end = max((x for x in range(i, len(day.t)) if int(ist[x]) <= t_end), default=i)
            stop = sp0                                 # the signal candle's low (high for a put) (05:07)
            i_in = None
            for x in range(i + 1, i_end + 1):
                s = float(day.spot[x])
                if not np.isfinite(s):
                    continue
                if sd * (s - stop) <= 0:               # back through the stop first: cancelled (A)
                    break
                if sd * (s - sp) > 0:                  # a print beyond the signal candle's high (low): in at once (05:00, 07:58)
                    i_in = x
                    break
            if i_in is None or int(ist[i_in]) >= TCM01_END:
                continue
            s_in = float(day.spot[i_in])
            risk = sd * (s_in - stop)
            if not risk > 0:
                continue
            if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if sd > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, i_in, sd, stop, s_in + TCM01_RR * sd * risk)   # target 1:4 (05:34); else the desk's 15:14 (A)
            k = _atm_leg(ctx_, picks, "TCM-01", day, i_in, sd, i_out, risk)   # the current weekly ATM call / put (A)
            if k is None:
                continue
            trades += 1
            busy, last, last_side = (i_out if i_out is not None else len(day.t)), k, sd
            g, line = {1: False, -1: False}, {1: None, -1: None}   # the 5-minute setup starts again after a trade (A)
            break


tcm01, tcm01_x = _place2("TCM-01")


# ── TNT-02 Trading Notes: the first-15-minute box (20% of the average daily range or more), a 5-minute hammer outside it after a sharp move, the next candle's break ──
META_TNT02 = dict(sid="TNT-02", name="NIFTY 09:15-09:30 box of 20% of the 5-day average range or more: after a red (green) box a 5-min hammer (inverted hammer) outside it after a 2-ATR move, by 10:15; a print past its end buys the ATM call (put); stop its far end, target the box top (bottom)",
                  chan="Trading Notes", video="NMUd0oX_7Pg", tfs=(1,), limits="L3", origin="completed")

TNT02_SHARE, TNT02_DAYS = 0.20, 5       # the box against the average daily range: 20%, the first value of "20 to 25%" (05:04); the previous 5 sessions (A)
TNT02_END = T(10, 15)                   # the hammer must close within 60 minutes of the open, the first value of "60 to 90 minutes" (06:09; A)


def _tnt02_adr(days, di):
    """The average daily range the desk can build (the reviewer's note: not the 60-minute ATR): the mean of (day high - day low) of the
    NIFTY prints over the 5 stored sessions before day di; None if fewer are stored (A)."""
    if di < TNT02_DAYS:
        return None
    r = []
    for p in days[di - TNT02_DAYS:di]:
        x = np.asarray(p.spot, float)
        x = x[np.isfinite(x)]
        if not len(x):
            return None
        r.append(float(x.max() - x.min()))
    return float(np.mean(r))


def _tnt02_ctx(ctx_, picks, days, di):
    day = days[di]
    adr, rg, ist = _tnt02_adr(days, di), _orb(day, 15), _ist_min(day)   # the box: the high and low of the first 15-minute candle (01:16)
    if adr is None or rg is None or not (rg[0] - rg[1]) >= TNT02_SHARE * adr:   # under 20% of the average daily range: no manipulation candle (05:04)
        return
    BH, BL, _d0 = rg
    o15, c15 = _ibars(day, 15)[0], _ibars(day, 15)[3]
    side = 1 if c15[0] < o15[0] else -1 if c15[0] > o15[0] else 0   # a red box: only a bullish reversal below it (07:44); a green one: the mirror (A)
    if not side:
        return
    b = _series(days, di, 5, n_prev=2)                 # the 5-minute chart (05:11); the previous session gives the 10 candles of look-back
    if int((b.off < 0).sum()) < 30:
        return
    atr = _atr14(b)
    shape = _hammer(b.o, b.h, b.l, b.c) if side > 0 else _star(b.o, b.h, b.l, b.c)   # the hammer / inverted hammer (06:09; A: the standard shapes)
    trades, busy, last = 0, -1, None
    bars = _closed_today(b)
    for j, d in bars:
        st = int(b.start[j])
        if trades >= 3 or st + 5 > TNT02_END:          # the hammer closes within 60 minutes of the open (06:09); 3 trades a day (A)
            break
        o, c = float(b.o[j]), float(b.c[j])
        if st < T(9, 30) or not shape[j] or o == c:    # candles after the box, with a body (A)
            continue
        if (max(o, c) >= BL) if side > 0 else (min(o, c) <= BH):   # the hammer's whole body (open and close) outside the box on the far side (06:09, 11:17; A)
            continue
        if not _moved(b, atr, j - 1, -side):           # after a sharp move: the close before it 2 ATR beyond the close 10 candles earlier (06:28; A)
            continue
        trig, stop = (float(b.h[j]), float(b.l[j])) if side > 0 else (float(b.l[j]), float(b.h[j]))
        i_end = max((i for i in range(d, len(day.t)) if int(ist[i]) < st + 10), default=d)
        i_in = _first(day, d, i_end, lambda s: side * (s - trig) > 0)   # the next candle breaks the hammer's high (low) (08:13); else it is void (A)
        if i_in is None or i_in <= busy or int(ist[i_in]) >= B2_LAST_ENTRY:   # one position at a time (A)
            continue
        s_in = float(day.spot[i_in])
        tgt = BH if side > 0 else BL                   # the top (bottom) of the range (08:20)
        risk = side * (s_in - stop)                    # the hammer's low (high) (08:17)
        if not risk > 0 or side * (tgt - s_in) <= 0:   # the target is not beyond the entry: no trade (A)
            continue
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i_in, side, stop, tgt)   # else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "TNT-02", day, i_in, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


tnt02, tnt02_x = _place2("TNT-02")


# ── TRI-02 Trader Insights: a 5-minute candle closing beyond both the daily central pivot and the 10-period average, having crossed one of them: ATM option at its close; stop the candle's end, target 2R ──
META_TRI02 = dict(sid="TRI-02", name="Abhishek Kar pivot + 10 MA, NIFTY 5 min: a green (red) candle closing above (below) the daily central pivot and the 10 MA, crossing one, buys the ATM call (put) at its close; stop its low (high); target 2R",
                  chan="Trader Insights", video="wRx6nNCkib8", tfs=(1,), limits="L3", origin="completed")

TRI02_MA = 10                           # a moving average of length 10 (03:36)


def _tri02_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    if prev is None:
        return
    P = (prev[0] + prev[1] + prev[2]) / 3.0              # the central pivot = (previous high + low + close) / 3 (A: the standard pivot; the previous session's last print is its close)
    b = _series(days, di, 5, n_prev=2)                   # NIFTY 5-minute candles (A: the timeframe is not spoken)
    if int((b.off < 0).sum()) < TRI02_MA:
        return
    ma = I.sma(np.asarray(b.c, float), TRI02_MA)         # simple average of the last 10 closes, the candle itself included, continuous across sessions (A)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b)[1:]:                    # from the second candle of the day (A)
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:  # entries to 15:00, at most 3 trades a day (A)
            break
        if d <= busy or not np.isfinite(ma[j]):          # one position at a time (A)
            continue
        o, c = float(b.o[j]), float(b.c[j])
        if c > o and c > P and c > ma[j] and (o <= P or o <= ma[j]):          # green, closes above both, crossed at least one (04:09-04:51; A: "crossed" = opened at or under it)
            side = 1
        elif c < o and c < P and c < ma[j] and (o >= P or o >= ma[j]):        # the exact opposite for a put (10:14)
            side = -1
        else:
            continue
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the trigger candle's low / high (06:06, 10:20)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        key = _key(day, _atm(day, d), "C" if side > 0 else "P")
        if last is not None and d == busy + 1 and key == last:
            continue                                     # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + 2 * side * risk)   # target two times the risk (06:06); else the desk's 15:14 (A)
        k_ = _atm_leg(ctx_, picks, "TRI-02", day, d, side, i_out, risk)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


tri02, tri02_x = _place2("TRI-02")


# ── VGD-01 vinay gaddad: a 5-minute NIFTY close beyond the 09:15-09:30 range with the ATM option's premium above its own VWAP buys that option; out at +20%, on a close back inside the range, or 14:45 ──
META_VGD01 = dict(sid="VGD-01", name="Opening range + VWAP, 5 minutes: a NIFTY close beyond the 9:15-9:30 range with the ATM call's (put's) premium above its own VWAP buys that ATM option; out at +20%, a close back inside the range or 14:45; 2 trades",
                  chan="vinay gaddad", video="r_Te-gevqQs", tfs=(1,), limits="L3", origin="completed")

VGD01_TGT = 0.20                                # a gain of 20-30% on the premium paid (02:50; A: the first value)
VGD01_END = T(14, 45)                           # the time exit 14:45 (02:50; A: the first of 14:45-14:50)
VGD01_MAX = 2                                   # at most two trades a day (05:17)


def _vgd01_vwap(day, key):
    """The option's session VWAP from 09:15 = the running sum of mid x the minute's traded volume over the running volume, one value per
    snapshot (A: the recorded volume, which runs about a minute behind); NaN while no volume has traded."""
    m, v = _mids(day, key), _minute_vol(day, key)
    ok = np.isfinite(m)
    pv, vv = np.cumsum(np.where(ok, m * v, 0.0)), np.cumsum(np.where(ok, v, 0.0))
    return m, np.where(vv > 0, pv / np.where(vv > 0, vv, 1.0), np.nan)


def _vgd01_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _vgd01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    b = _series(days, di, 5, n_prev=0)         # NIFTY 5-minute candles (00:44; A: built from the one print a minute)
    bars = _closed_today(b)
    if len(bars) < 4 or [int(b.start[q]) for q, _d in bars[:3]] != [T(9, 15), T(9, 20), T(9, 25)]:
        return                                  # the three candles 09:15-09:30 must all be there (A)
    q3 = [q for q, _d in bars[:3]]
    ORH, ORL = float(max(b.h[q] for q in q3)), float(min(b.l[q] for q in q3))   # the high and low of the 9:15, 9:20 and 9:25 candles (01:49)
    t_end = _idx(day, VGD01_END)
    trades, busy, last, armed, cache = 0, -1, None, True, {}
    for n in range(3, len(bars)):               # the first signal candle starts 09:30 and closes 09:35 (02:07)
        j, d = bars[n]
        c = float(b.c[j])
        if int(b.start[j]) + 5 >= VGD01_END or trades >= VGD01_MAX:    # candles closing before 14:45, two trades (A, 05:17)
            break
        if ORL <= c <= ORH:
            armed = True                        # a close back inside the range: a new breakout counts as fresh (04:59; A)
            continue
        if d <= busy or not armed:              # one position at a time (A); after a trade only a fresh close outside the range (04:59)
            continue
        side = 1 if c > ORH else -1             # a close above the range high: the call; below its low: the put (02:27, 03:14)
        key = _key(day, _atm(day, d), "C" if side > 0 else "P")    # the ATM option at that close (01:18; A)
        if key is None:
            continue
        if key not in cache:
            cache[key] = _vgd01_vwap(day, key)
        m, vw = cache[key]
        if not (np.isfinite(m[d]) and np.isfinite(vw[d]) and m[d] > vw[d]):    # its premium above its own VWAP (02:27; A: VWAP on the option's chart)
            continue
        x = _vgd01_next(ist, m, d)
        if x is None or (last is not None and key == last and d <= busy + 1):
            continue                            # the desk cannot buy back a contract in the minute its sale fills
        E = float(ask(day, key, x))             # the price paid
        if not (np.isfinite(E) and E > 0):
            continue
        i_t = next((q for q in range(x, len(m)) if np.isfinite(m[q]) and m[q] >= (1.0 + VGD01_TGT) * E), None)   # +20% on the premium (02:50)
        i_r = _next_close(bars, n, lambda q: ORL <= b.c[q] <= ORH)      # a candle closing back inside the range: out at once (04:41)
        outs = [v for v in (i_t, i_r, t_end if t_end >= 0 else None) if v is not None]    # the 14:45 time exit (02:50)
        i_out = min(outs) if outs else None
        k_ = _atm_leg(ctx_, picks, "VGD-01", day, d, side, i_out, abs(c - (ORH if side > 0 else ORL)))
        if k_ is None:
            continue
        trades += 1
        armed = False
        busy, last = (i_out if i_out is not None else len(day.t)), k_


vgd01, vgd01_x = _place2("VGD-01")


# ═══ the set's context functions and records (iv_opt.context_fns and iv_strategies read these) ══════════════════
CTX_FN = {
    "ANG-04": _ang04_ctx,
    "AOL-01": _aol01_ctx,
    "APT-02": _apt02_ctx,
    "BTS-01": _bts01_ctx,
    "CAK-01": _cak01_ctx,
    "CAU-01": _cau01_ctx,
    "ECU-01": _ecu01_ctx,
    "EQD-01": _eqd01_ctx,
    "EQS-02": _eqs02_ctx,
    "FTS-01": _fts01_ctx,
    "HPL-03": _hpl03_ctx,
    "HPL-04": _hpl04_ctx,
    "HPL-05": _hpl05_ctx,
    "HTI-02": _hti02_ctx,
    "IOA-01": _ioa01_ctx,
    "IOA-02": _ioa02_ctx,
    "JBD-02": _jbd02_ctx,
    "KML-03": _kml03_ctx,
    "KSG-01": _ksg01_ctx,
    "LTE-01": _lte01_ctx,
    "MBL-02": _mbl02_ctx,
    "MBL-03": _mbl03_ctx,
    "MWM-03": _mwm03_ctx,
    "MWM-04": _mwm04_ctx,
    "PRB-06": _prb06_ctx,
    "PRB-07": _prb07_ctx,
    "PRB-08": _prb08_ctx,
    "QSP-01": _qsp01_ctx,
    "RCT-01": _rct01_ctx,
    "ROS-02": _ros02_ctx,
    "SET-02": _set02_ctx,
    "SIN-02": _sin02_ctx,
    "SMV-01": _smv01_ctx,
    "STM-02": _stm02_ctx,
    "TCH-03": _tch03_ctx,
    "TCH-04": _tch04_ctx,
    "TCM-01": _tcm01_ctx,
    "TNT-02": _tnt02_ctx,
    "TRI-02": _tri02_ctx,
    "VGD-01": _vgd01_ctx,
}
SET_META = [META_ANG04, META_AOL01, META_APT02, META_BTS01, META_CAK01, META_CAU01, META_ECU01, META_EQD01,
            META_EQS02, META_FTS01, META_HPL03, META_HPL04, META_HPL05, META_HTI02, META_IOA01, META_IOA02,
            META_JBD02, META_KML03, META_KSG01, META_LTE01, META_MBL02, META_MBL03, META_MWM03, META_MWM04,
            META_PRB06, META_PRB07, META_PRB08, META_QSP01, META_RCT01, META_ROS02, META_SET02, META_SIN02,
            META_SMV01, META_STM02, META_TCH03, META_TCH04, META_TCM01, META_TNT02, META_TRI02, META_VGD01]
SIDS = tuple(m["sid"] for m in SET_META)
