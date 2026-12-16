"""Index option buying, Version 2, set 03 of the 20-set plan (13 Dec 2026): the first part of the methods batches 1-3 filed incomplete because their levels, trendlines or patterns are judged
by eye, coded on the recorded NIFTY
option chain exactly as batches 2-3 and the earlier sets: index-chart rules decided minute by minute on the recorder's
own NIFTY prints with the candles known closed at that minute; every order decided at minute t fills at the next recorded
minute, buys at the ask, sales at the bid. Rules are in iv_spec_s03.json (E = stated in the video, I = inferred, A =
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

SET_ID = "S03"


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


# ── ANG-02 Angel One 2025: the ATM call and put of 09:15; a momentum minute with volume, NIFTY not breaking, price over VWAP, then a cross of the 5-minute swing high with room: stop 5, target the next swing high ──
META_ANG02 = dict(sid="ANG-02", name="ATM call and put, own 1-minute charts: momentum minute, 2x volume, price over VWAP, NIFTY not breaking its high with 15 points of room; buy a 5-minute swing-high cross; stop 5, target the next high",
                  chan="Angel One", video="LtCBAgiAllI", tfs=(1,), limits="L3", origin="completed")

ANG02_K = 2.0                                   # big candle / big volume = 2 x the average of the previous 10 minutes (A, plan default)
ANG02_N, ANG02_NEAR = 10, 3                     # the previous 10 minutes; the momentum and the volume minute may be up to 3 minutes apart (A)
ANG02_ROOM_IDX = 15.0                           # NIFTY needs at least 15 points to its next resistance (support) (03:30; first value of "15-20")
ANG02_ROOM_OPT = 10.0                           # space above the entry level: 2 x the 5-point stop (A)
ANG02_STOP = 5.0                                # a 5-point stop on the premium (04:30)
ANG02_QUICK = 2                                 # not above the entry price 2 minutes after the entry: out (04:20; A: his example took 2 minutes)


def _ang02_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _ang02_fr(x, off):
    """Flags of the 5-bar fractal highs / lows of x, each inside one session (a fractal at q is known two bars later)."""
    n = len(x)
    fh, fl = np.zeros(n, bool), np.zeros(n, bool)
    for q in range(2, n - 2):
        if off[q - 2] != off[q + 2]:
            continue
        w = x[q - 2:q + 3]
        if np.isfinite(w).all():
            fh[q] = x[q] > max(x[q - 2], x[q - 1]) and x[q] >= max(x[q + 1], x[q + 2])
            fl[q] = x[q] < min(x[q - 2], x[q - 1]) and x[q] <= min(x[q + 1], x[q + 2])
    return fh, fl


def _ang02_nifty(days, di, day):
    """For each snapshot i of today: the confirmed NIFTY fractal highs and lows (1-minute prints, today and the previous
    session) known at i, as (highs, lows) lists, oldest first. Only bars closed at i and fractals two bars later count."""
    b = _series(days, di, 1, n_prev=1)
    x, off = np.asarray(b.c, float), np.asarray(b.off)
    fh, fl = _ang02_fr(x, off)
    hi = [float(x[q]) for q in range(len(x)) if fh[q] and off[q] < 0]
    lo = [float(x[q]) for q in range(len(x)) if fl[q] and off[q] < 0]
    ev = {}                                     # snapshot at which each of today's fractals is confirmed
    for q in range(len(x)):
        if off[q] == 0 and (fh[q] or fl[q]) and q + 2 < len(x) and int(b.dec[q + 2]) >= 0:
            ev.setdefault(int(b.dec[q + 2]), []).append((bool(fh[q]), float(x[q])))
    out = []
    for i in range(len(day.t)):
        for is_h, v in ev.get(i, []):
            (hi if is_h else lo).append(v)
        out.append((list(hi), list(lo)))
    return out


def _ang02_ctx(ctx_, picks, days, di):
    day = days[di]
    ist, i0 = _ist_min(day), _idx(day, T(9, 15))
    if i0 < 0 or not day.exp:
        return
    a = _atm(day, i0)                           # the ATM call and put of the 09:15 print, this week's expiry, fixed for the day (A)
    nf = _ang02_nifty(days, di, day)
    pv_, orb = _prev_hlc(days, di), _orb(day, 15)
    res = [(-1, float(v)) for v in (pv_[:2] if pv_ is not None else ())]     # NIFTY's support / resistance: the previous day's high and low,
    res += [(int(orb[2]), float(v)) for v in (orb[:2] if orb is not None else ())]     # and the 09:15-09:30 range once known (A: the plan's levels)
    n = len(day.t)
    legs = []
    for cp, side in (("C", 1), ("P", -1)):
        key = _key(day, a, cp)
        if key is None:
            return
        m, vol = _mids(day, key), _minute_vol(day, key)
        chg = np.full(n, np.nan)
        chg[1:] = np.abs(np.diff(m))
        hv, _lv = _fractals(m, m)               # the option's confirmed 1-minute swing high (A)
        num, den = np.cumsum(np.nan_to_num(m) * vol), np.cumsum(vol)
        vw = np.where(den > 0, num / np.maximum(den, 1e-9), np.nan)       # the option's own session VWAP (04:50)
        mom, hig, rise = np.zeros(n, bool), np.zeros(n, bool), np.zeros(n)
        for i in range(1, n):
            s = float(day.spot[i])
            hs, ls = nf[i]                      # NIFTY tests at this minute: has not broken its own level, room of 15 points (02:30, 03:30)
            if side > 0:
                ok = bool(hs) and np.isfinite(s) and s <= hs[-1] and not any(d <= i and s < v < s + ANG02_ROOM_IDX for d, v in res)
            else:
                ok = bool(ls) and np.isfinite(s) and s >= ls[-1] and not any(d <= i and s - ANG02_ROOM_IDX < v < s for d, v in res)
            if np.isfinite(m[i]) and np.isfinite(m[i - 1]):
                past = chg[max(1, i - ANG02_N):i]
                past = past[np.isfinite(past)]
                rise[i] = m[i] - m[i - 1]
                mom[i] = (ok and len(past) >= 4 and rise[i] > 0 and rise[i] >= ANG02_K * float(past.mean())
                          and np.isfinite(hv[i]) and m[i] > hv[i])          # big green candle breaking the swing high (01:05, 01:45)
            pv = vol[max(0, i - ANG02_N):i]
            hig[i] = i >= 5 and vol[i] > 0 and vol[i] >= ANG02_K * float(pv.mean())        # volume about double (01:35)
        o5, h5, l5, c5, dec5, st5 = _bars(day.t, m, 5)      # the option's own 5-minute candles (07:30)
        f5, _l5 = _ang02_fr(h5, np.zeros(len(h5), int))
        conf = [(int(dec5[q + 2]), float(h5[q])) for q in range(len(h5))
                if f5[q] and q + 2 < len(h5) and int(dec5[q + 2]) >= 0]             # a 5-minute swing high, known when the bar two later closes
        if di > 0 and key in days[di - 1].q:    # "a level from behind" (07:30): the previous session's swing highs of the same contract too (A)
            ph = _bars(days[di - 1].t, _mids(days[di - 1], key), 5)[1]
            pf, _pl = _ang02_fr(ph, np.zeros(len(ph), int))
            conf += [(-1, float(ph[q])) for q in range(len(ph)) if pf[q]]
        conf.sort()
        legs.append(dict(key=key, m=m, vw=vw, mom=mom, hig=hig, rise=rise, conf=conf, used=set()))
    out, trades, free_any, free_key = [], 0, -1, {}
    for i in range(1, n):
        if int(ist[i]) < T(9, 20):
            continue
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:      # entries 09:20 to 15:00, at most 3 a day (A)
            break
        if i <= free_any:                       # one position at a time (A)
            continue
        best = None
        for L in legs:
            m = L["m"]
            if not (np.isfinite(m[i]) and np.isfinite(m[i - 1]) and np.isfinite(L["vw"][i]) and m[i] > L["vw"][i]):
                continue                        # the price above its VWAP (04:50)
            fr = sorted({v for d, v in L["conf"] if d <= i - 1})        # 5-minute swing highs known at the previous minute
            up = [v for v in fr if v > m[i - 1]]
            if not up:
                continue
            lvl = up[0]                         # the lowest swing high above the price: the level to cross (03:40)
            above = [v for v in fr if v > lvl]
            if not m[i] > lvl or lvl in L["used"] or (above and above[0] < lvl + ANG02_ROOM_OPT):
                continue                        # a cross of it, each level once, space above it (A; no swing high above it = open space)
            lo = max(0, i - ANG02_NEAR + 1)
            if i <= free_key.get(L["key"], -1) or not (L["mom"][lo:i + 1].any() and L["hig"][lo:i + 1].any()):
                continue                        # momentum with NIFTY not breaking, and volume, in the last 3 minutes; never in the minute its own sale fills
            sc = float(L["rise"][lo:i + 1].max())
            if best is None or sc > best[0]:
                best = (sc, L, lvl, above[0] if above else None)   # both at once: the larger momentum minute (A)
        if best is None:
            continue
        _sc, L, lvl, tgt = best
        m, s = L["m"], float(L["m"][i])
        L["used"].add(lvl)
        x = _ang02_next(ist, m, i)
        if x is None:
            continue
        E = float(ask(day, L["key"], x))        # the price paid
        stop = E - ANG02_STOP                   # 5 premium points below the price paid (04:30)
        tgt = E + 2 * ANG02_STOP if tgt is None else tgt          # open space: twice the stop (A: the plan's 1:2)
        t2 = int(ist[x]) + ANG02_QUICK
        y = None
        for q in range(x, n):
            if not np.isfinite(m[q]):
                continue
            if m[q] <= stop or m[q] >= tgt:     # the stop, or the next swing high (08:40)
                y = q
                break
            if int(ist[q]) >= t2:               # 2 minutes in and not above the price paid: out at once (04:20; A)
                if m[q] <= E:
                    y = q
                break
        z = None if y is None else _ang02_next(ist, m, y)
        _leg(ctx_, picks, "ANG-02", day, L["key"], day.t[i], None if y is None else day.t[y], frac=0.95,
             risk_frac=min(max(ANG02_STOP / s, MIN_RISK_FRAC), 0.95))      # sized on the 5-point stop; none of the exits: held to 15:14
        trades += 1
        free_any = len(day.t) if y is None else y
        free_key[L["key"]] = len(day.t) if z is None else z


ang02, ang02_x = _place2("ANG-02")


# ── ANG-03 Angel One CVDT: a beaten-down weekly option of Rs 70-100 gone quiet; a momentum minute with volume while NIFTY is not; mark its high, let a trap happen, buy 1.5 above the trapped high ──
META_ANG03 = dict(sid="ANG-03", name="CVDT: a Rs 70-100 weekly option, under its 50 EMA, quiet and dry; momentum minute with 2x volume while NIFTY is not; mark the high, wait for a trap, buy 1.5 above it; stop last 5 minutes' low, target 2R",
                  chan="Angel One", video="ALkq386ALz8", tfs=(1,), limits="L3", origin="completed")

ANG03_LO, ANG03_HI = 70.0, 100.0                # a strike under Rs 100, "around 70-90" (01:55; A: 70 up to 100)
ANG03_K = 2.0                                   # momentum candle / high volume = 2 x the average of the previous 10 minutes (A, plan default)
ANG03_N = 10                                    # the previous 10 minutes
ANG03_EMA = 50                                  # beaten down = under its own 50 EMA of 1-minute prints (02:58; A, the plan's trend default)
ANG03_BOX, ANG03_BOXK = 6, 2.0                  # sideways = the last 6 prints within 2 x ATR(14) (02:09; A, the plan's consolidation default)
ANG03_WAIT, ANG03_BACK = 20, 3                  # the trap must come within 20 minutes (A); the print back below within 3 minutes (A, the plan's fake-out default)
ANG03_ABOVE = 1.5                               # entry 1.5 premium points above the trapped high (07:43)
ANG03_TGT = 2.0                                 # no target is given: twice the risk (A)


def _ang03_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _ang03_roll(x, n, lag):
    """Mean and count of the finite values of x over the n entries ending `lag` places before each index."""
    f = np.isfinite(x)
    cs, cf = np.r_[0.0, np.cumsum(np.where(f, x, 0.0))], np.r_[0, np.cumsum(f)]
    N = len(x)
    hi = np.clip(np.arange(N) - lag + 1, 0, N)
    lo = np.clip(hi - n, 0, N)
    c = cf[hi] - cf[lo]
    return np.where(c > 0, (cs[hi] - cs[lo]) / np.maximum(c, 1), np.nan), c


def _ang03_prep(days, di, key, n):
    """The contract's arrays over the previous session (when it was recorded) and today: mids, minute volume, absolute
    minute change (never across the overnight gap), the 50 EMA, ATR(14) and the 6-print range; p0 = today's first index."""
    day = days[di]
    pm, pv = np.zeros(0), np.zeros(0)
    if di > 0 and key in days[di - 1].q:
        pm, pv = _mids(days[di - 1], key), _minute_vol(days[di - 1], key)
    m, v = np.r_[pm, _mids(day, key)], np.r_[pv, _minute_vol(day, key)]
    p0 = len(pm)
    chg = np.full(len(m), np.nan)
    chg[1:] = np.abs(np.diff(m))
    if p0:
        chg[p0] = np.nan
    ema, e = np.full(len(m), np.nan), np.nan
    for j in range(len(m)):
        if np.isfinite(m[j]):
            e = m[j] if not np.isfinite(e) else e + (m[j] - e) * 2.0 / (ANG03_EMA + 1)
        ema[j] = e
    atr = _ang03_roll(chg, 14, 0)[0]
    pad = np.r_[np.full(ANG03_BOX - 1, np.nan), m]
    win = np.lib.stride_tricks.sliding_window_view(pad, ANG03_BOX)
    rng = np.fmax.reduce(win, axis=1) - np.fmin.reduce(win, axis=1)
    return dict(m=m, v=v, chg=chg, ema=ema, atr=atr, rng=rng, p0=p0)


def _ang03_ctx(ctx_, picks, days, di):
    day = days[di]
    ist, n = _ist_min(day), len(day.t)
    if not day.exp or n < 12:
        return
    sp = np.asarray(day.spot, float)
    dsp = np.full(n, np.nan)
    dsp[1:] = np.diff(sp)
    mc, cc = _ang03_roll(np.abs(dsp), ANG03_N, 1)           # NIFTY's average absolute minute change of the previous 10 minutes
    cand = {}
    for cp in "CP":
        for k in sorted((k for k in day.q if k[0] == day.exp[0] and k[2] == cp), key=lambda k: k[1]):
            mm = _mids(day, k)
            if not ((mm >= ANG03_LO) & (mm < ANG03_HI)).any():
                continue
            P = _ang03_prep(days, di, k, n)
            p0 = P["p0"]
            m, v, chg = P["m"], P["v"], P["chg"]
            mc10, c10 = _ang03_roll(chg, ANG03_N, 1)
            mv10, _c = _ang03_roll(v, ANG03_N, 1)
            hmax = np.full(len(m), np.nan)
            pad = np.r_[np.full(ANG03_N, np.nan), m]
            hmax = np.fmax.reduce(np.lib.stride_tricks.sliding_window_view(pad, ANG03_N)[:len(m)], axis=1)   # highest print of the previous 10 minutes
            cand[k] = dict(P=P, mc10=mc10[p0:], c10=c10[p0:], mv10=mv10[p0:], hmax=hmax[p0:], m=m[p0:], v=v[p0:],
                           ema=P["ema"][p0:], atr=P["atr"][p0:], rng=P["rng"][p0:], side=1 if cp == "C" else -1)
    out, pend, trades, free_any, free_key = [], {}, 0, -1, {}
    for i in range(1, n):
        if int(ist[i]) < T(9, 20):
            continue
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:      # entries 09:20 to 15:00, at most 3 a day (A)
            break
        for k in list(pend):                    # a pending set-up: wait for the print above H0, the trap, then the buy-stop
            S, L = pend[k], cand[k]
            p = float(L["m"][i])
            if not np.isfinite(p):
                continue
            el = int(ist[i]) - int(ist[S["t0"]])
            if S["st"] == 0:                    # waiting for a print above the marked high (07:11)
                if el > ANG03_WAIT:
                    del pend[k]
                elif p > S["h0"]:
                    S.update(st=1, qa=i, hi=p)
            elif S["st"] == 1:                  # the attempt: back below H0 within 3 minutes makes the trap (07:43; A)
                if p < S["h0"] and int(ist[i]) - int(ist[S["qa"]]) <= ANG03_BACK:
                    r5 = [float(x) for x in L["m"][max(0, i - 4):i + 1] if np.isfinite(x)]
                    S.update(st=2, h1=S["hi"], st_low=min(r5))
                elif int(ist[i]) - int(ist[S["qa"]]) > ANG03_BACK:
                    del pend[k]                 # the high held: no trap, no trade (07:11)
                else:
                    S["hi"] = max(S["hi"], p)
            else:
                if p < S["st_low"]:
                    del pend[k]                 # the premium printed under the stop level first: dropped (A)
                elif p >= S["h1"] + ANG03_ABOVE and i > free_any and i > free_key.get(k, -1):
                    del pend[k]
                    m = L["m"]
                    x = _ang03_next(ist, m, i)
                    r5 = [float(q) for q in m[max(0, i - 5):i] if np.isfinite(q)]      # the last 5 minutes before the entry (A)
                    if x is None or not r5:
                        continue
                    stop, E = min(r5), float(ask(day, k, x))        # the price paid
                    if stop >= E - 0.5:
                        continue                # no room under the price: skip (A)
                    tgt = E + ANG03_TGT * (E - stop)
                    y = next((q for q in range(x, n) if np.isfinite(m[q]) and (m[q] <= stop or m[q] >= tgt)), None)
                    z = None if y is None else _ang03_next(ist, m, y)
                    _leg(ctx_, picks, "ANG-03", day, k, day.t[i], None if y is None else day.t[y], frac=0.95,
                         risk_frac=min(max((p - stop) / p, MIN_RISK_FRAC), 0.95))      # neither reached: held to 15:14 (A)
                    trades += 1
                    free_any = len(day.t) if y is None else y
                    free_key[k] = len(day.t) if z is None else z
                    if trades >= 3:
                        break
        for k, L in cand.items():               # a new set-up: C, V and D at this minute on an armed option
            if k in pend or i <= free_any:
                continue
            m = L["m"]
            if not (np.isfinite(m[i]) and np.isfinite(m[i - 1]) and ANG03_LO <= m[i - 1] < ANG03_HI):
                continue
            armed = (m[i - 1] < L["ema"][i - 1] and np.isfinite(L["atr"][i - 1]) and L["rng"][i - 1] <= ANG03_BOXK * L["atr"][i - 1]
                     and np.isfinite(L["mv10"][i - 1]) and L["v"][i - 1] < L["mv10"][i - 1])      # beaten down, sideways, volume dry (A)
            if not armed or L["c10"][i] < 4 or cc[i] < 4 or not (np.isfinite(sp[i]) and np.isfinite(sp[i - 1])):
                continue
            rise = m[i] - m[i - 1]
            c_ = rise > 0 and rise >= ANG03_K * L["mc10"][i] and m[i] > L["hmax"][i]              # C: a good candle breaking the previous high (04:08)
            v_ = i >= 5 and L["v"][i] > 0 and L["v"][i] >= ANG03_K * L["mv10"][i]                  # V: the dry volume rises (04:14)
            mv = L["side"] * (sp[i] - sp[i - 1])
            d_ = mv < ANG03_K * mc[i]           # D: the option shows demand, NIFTY does not (06:18)
            if c_ and v_ and d_:
                pend[k] = dict(t0=i, h0=float(m[i]), st=0)      # T: mark the high (06:47)
    return


ang03, ang03_x = _place2("ANG-03")


# ── ANG-07 Angel One: the weekly call and put nearest Rs 100 at 09:15; a momentum minute with high volume and a print above the premium's last swing high buys it ──
META_ANG07 = dict(sid="ANG-07", name="Momentum buy on the weekly call and put nearest Rs 100: a 2x rise, 2x volume and a print over the last swing high buys it; stop the last 5 minutes' low, target 2R; 3 a day",
                  chan="Angel One", video="FrS5SvgxDg8", tfs=(1,), limits="L3", origin="completed")

ANG07_PX = 100.0                                # "both premiums near Rs 1.." (01:23, garbled): Rs 100 from his examples, entries about 125 (A)
ANG07_K = 2.0                                   # big candle / big volume = 2 x the average of the previous 10 minutes (A, plan default)
ANG07_N, ANG07_NEAR = 10, 3                     # the previous 10 minutes; the sign and the volume may be up to 3 minutes apart (A)
ANG07_TGT = 2.0                                 # no target is taught (08:32): the plan's 1:2 on the premium (A)


def _ang07_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _ang07_ctx(ctx_, picks, days, di):
    day = days[di]
    ist, i0 = _ist_min(day), _idx(day, T(9, 15))
    if i0 < 0 or not day.exp:
        return
    legs = []
    for cp in "CP":                             # the call and the put whose premium is nearest Rs 100 at the 09:15 print, this week's expiry (00:41, 01:23; A)
        cand = sorted((k for k in day.q if k[0] == day.exp[0] and k[2] == cp), key=lambda k: k[1])
        cand = [(abs(float(mid(day, k, i0)) - ANG07_PX), k) for k in cand if np.isfinite(mid(day, k, i0))]
        if not cand:
            return
        key = min(cand, key=lambda x: x[0])[1]  # moneyness does not matter (01:50); a tie goes to the lower strike (A)
        m, vol = _mids(day, key), _minute_vol(day, key)
        n = len(m)
        chg = np.full(n, np.nan)
        chg[1:] = np.abs(np.diff(m))
        mom, hig, rise = np.zeros(n, bool), np.zeros(n, bool), np.zeros(n)
        for i in range(1, n):
            if np.isfinite(m[i]) and np.isfinite(m[i - 1]):
                past = chg[max(1, i - ANG07_N):i]            # the previous 10 minutes' absolute changes (A: at least 4 of them)
                past = past[np.isfinite(past)]
                rise[i] = m[i] - m[i - 1]
                mom[i] = len(past) >= 4 and rise[i] > 0 and rise[i] >= ANG07_K * float(past.mean())      # big green candle (03:15)
            pv = vol[max(0, i - ANG07_N):i]
            hig[i] = i >= 5 and vol[i] > 0 and vol[i] >= ANG07_K * float(pv.mean())      # big volume (03:55)
        hv, _lv = _fractals(m, m)               # the premium's confirmed 5-bar swing high, known two minutes after it (06:15; A)
        legs.append(dict(key=key, m=m, mom=mom, hig=hig, rise=rise, hv=hv, lastH=None))
    out, trades, free_any, free_key = [], 0, -1, {}
    for i in range(len(day.t)):
        if int(ist[i]) < T(9, 20):
            continue
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:      # entries 09:20 to 15:00, at most 3 a day (A)
            break
        if i <= free_any:                       # one position at a time (A)
            continue
        best = None
        for L in legs:
            s, H = float(L["m"][i]), float(L["hv"][i])
            lo = max(0, i - ANG07_NEAR + 1)
            if not (np.isfinite(s) and np.isfinite(H) and s > H and H != L["lastH"]):
                continue                        # a print above the swing high, a new one after a trade (07:25, 09:20; A)
            if i <= free_key.get(L["key"], -1) or not (L["mom"][lo:i + 1].any() and L["hig"][lo:i + 1].any()):
                continue                        # all three signs (04:05); never in the minute its own sale fills
            sc = float(L["rise"][lo:i + 1].max())
            if best is None or sc > best[0]:
                best = (sc, L)                  # both at once: the larger momentum minute (A)
        if best is None:
            continue
        L = best[1]
        m, s = L["m"], float(L["m"][i])
        L["lastH"] = float(L["hv"][i])
        x = _ang07_next(ist, m, i)
        recent = [float(v) for v in m[max(0, i - 4):i + 1] if np.isfinite(v)]       # the last 5 minutes incl. this one (A)
        stop = min(recent)
        if x is None or not s - stop > 0:       # no stop under the price: skip the signal (A)
            continue
        E = float(ask(day, L["key"], x))        # the price paid
        if not E - stop > 0:
            continue
        tgt = E + ANG07_TGT * (E - stop)        # 2R on the premium (A)
        y = next((q for q in range(x, len(m)) if np.isfinite(m[q]) and (m[q] <= stop or m[q] >= tgt)), None)
        z = None if y is None else _ang07_next(ist, m, y)
        _leg(ctx_, picks, "ANG-07", day, L["key"], day.t[i], None if y is None else day.t[y], frac=0.95,
             risk_frac=min(max((s - stop) / s, MIN_RISK_FRAC), 0.95))      # neither reached: held to 15:14 (A)
        trades += 1
        free_any = len(day.t) if y is None else y
        free_key[L["key"]] = len(day.t) if z is None else z


ang07, ang07_x = _place2("ANG-07")


# ── BJJ-01 Bharat Jhunjhunwala: the 200 EMA side, a pullback trendline and a base broken by one close, next week's ATM option ─
META_BJJ01 = dict(sid="BJJ-01", name="NIFTY 5 min, 200 EMA side: a close through the pullback trendline and a 6-candle base buys next week's ATM put (call); stop the last fractal high (low); half at 2R, rest to cost, out beyond the 10/20 EMA",
                  chan="Bharat Jhunjhunwala", video="w8zSzTqFzdM", tfs=(1,), limits="L3", origin="completed")

BJJ01_WARM = 200                        # at least 200 earlier 5-minute candles before the day, for the 200 EMA (A)
BJJ01_LOSSES = 2                        # two losses in a row stop the day (25:55)


def _bjj01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=5)                 # his chart: 5 minutes, the first he names (00:49; A)
    if int((b.off < 0).sum()) < BJJ01_WARM:
        return
    e200, e10, e20 = I.ema(b.c, 200), I.ema(b.c, 10), I.ema(b.c, 20)   # the 200 EMA and the 10 / 20 EMA he names (A: closes)
    atr = _atr14(b)
    side_ok = _sideways(b)                             # chopping around the average: ADX under 20 means no trade (04:56; A)
    boxes = _boxes(b)                                  # the base: 6 candles within 2 ATR, broken by a close (09:55; A)
    ist = _ist_min(day)
    trades, busy, last, lost = 0, -1, None, 0
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3 or lost >= BJJ01_LOSSES:   # 09:20 to 15:00, 3 trades a day (A); two losses
            break                                      # in a row end the day (25:55)
        if d <= busy or j < 1 or not np.isfinite(e200[j]) or side_ok[j]:
            continue
        if _slope(e200, atr, j) == 0:                  # a flat 200 EMA: no trade (A: it moved under 0.25 ATR in 5 candles)
            continue
        c = float(b.c[j])
        side = 1 if c > e200[j] else -1 if c < e200[j] else 0   # above the 200 EMA calls only, below puts only (01:30, 01:42)
        bx = boxes.get(j)
        if not side or bx is None or bx[0] != side:    # the close breaks the base the trade's way (18:11, 19:50)
            continue
        line = _trendline(b, j, side)                  # and the pullback trendline (28:47; A: the plan's two-fractal line)
        if not np.isfinite(line) or side * (c - line) <= 0:
            continue
        stop = _swing_stop(b, j, side, c)              # the stop beside the swing (22:23; A: the plan's swing stop)
        if not np.isfinite(stop):
            continue
        R = side * (c - stop)
        if not R > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P", 1) == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_x = _spot_exit(day, d, side, stop, c + 2 * side * R)   # the first stop, or 2R: one lot sold there (19:00, 22:23)
        i_half, i_out, loss = None, i_x, False
        if i_x is not None:
            if side * (float(day.spot[i_x]) - c) >= 2 * R:       # 2R reached: the rest's stop goes to cost (22:50)
                i_half = i_x
                be = _spot_exit(day, i_half, side, c)            # the rest is sold at cost on a print back at the entry level
                em = next((dd for q, dd in _closed_today(b) if dd > i_half
                           and side * (b.c[q] - e10[q]) < 0 and side * (b.c[q] - e20[q]) < 0), None)   # or on a close beyond both
                outs = [x for x in (be, em) if x is not None]   # the 10 and 20 EMA (23:25)
                i_out = min(outs) if outs else None
            else:
                loss = True                            # the first stop hit with nothing booked
        k = _leg_atm(ctx_, picks, "BJJ-01", day, d, side, i_out, R, exp_i=1, i_half=i_half)   # next weekly expiry ATM (17:00; A: ATM)
        if k is None:
            continue
        trades += 1
        lost = lost + 1 if loss else 0
        busy, last = (i_out if i_out is not None else len(day.t)), k


bjj01, bjj01_x = _place2("BJJ-01")


# ── BOB-01 Bull Of Bengal: a narrow-CPR day, a candle closing beyond the CPR (trigger), an opposite candle, then a close beyond the trigger ─
META_BOB01 = dict(sid="BOB-01", name="Narrow-CPR day, NIFTY 5 min: green close above the CPR (trigger), a red, then a green closing above its high buys the ATM call (mirror: put); stop its low (high); half at R1, rest at 80% to R2",
                  chan="Bull Of Bengal", video="gHkdcSDmX9I", tfs=(1,), limits="L3", origin="completed")

BOB01_END = T(14, 0)                    # no such trade after 14:00 (15:00)
BOB01_NEAR = 0.0005                     # a target "very close" (21:32): within 0.05% of the entry (A: the plan's near-a-level default)
BOB01_FRAC = 0.8                        # the rest at "80% or 70%" of the way to the second line (14:05): the first value (A)


def _bob01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    w = _width_vs_past(days, di, "cpr")                # a narrow CPR: today's width under the average of the last 5 sessions (A)
    if prev is None or w is None or not w < 1.0:
        return
    _p, bot, top = _cpr(*prev)                         # the CPR lines: BC, TC and the pivot, from the previous session (08:19)
    lv = _classic(*prev)                               # his pivot lines: the indicator's classic R1, R2, S1, S2 (A)
    b = _series(days, di, 5, n_prev=0)                 # the 5-minute chart (05:20)
    ist = _ist_min(day)
    pend, trades, busy, last = None, 0, -1, None       # pend: [side, trigger high, trigger low, an opposite candle has come]
    for j, d in _closed_today(b):
        if int(ist[d]) >= BOB01_END or trades >= 3:    # 3 trades a day (A); entries to 14:00 (15:00)
            break
        o, c, h, l = float(b.o[j]), float(b.c[j]), float(b.h[j]), float(b.l[j])
        pc = float(b.c[j - 1]) if j > 0 else o         # the 09:15 candle is compared with its own open (A)
        col = 1 if c > o else -1 if c < o else 0
        if pend is not None:
            side, kh, kl, seen = pend
            if seen and col == side and side * (c - (kh if side > 0 else kl)) > 0:   # the trigger's colour again, closing beyond its
                pend = None                            # high (low): the trade candle (12:58, 13:06, 18:02); used up whatever happens
                if d <= busy:                          # one position at a time (A)
                    continue
                stop = l if side > 0 else h            # the entry candle's low (high) (13:25, 18:19)
                risk = side * (c - stop)
                T1, T2 = (lv["R1"], lv["R2"]) if side > 0 else (lv["S1"], lv["S2"])
                near = BOB01_NEAR * c
                if not risk > 0 or side * (T2 - c) <= near:   # no stop room, or the second line is too near: no trade (A)
                    continue
                p80 = c + BOB01_FRAC * (T2 - c)        # 80% of the way to the second line (14:05)
                if side * (T1 - c) > near:             # two parts: half at the first line, the rest at 80% (13:30, 13:35)
                    p80 = max(p80, T1) if side > 0 else min(p80, T1)   # never short of the first line (A)
                    two = True
                else:                                  # the first line is very close: the second is the target (21:35; A)
                    two = False
                if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                    continue                           # the desk cannot buy back a contract in the minute its sale fills
                i_half = None
                i_out = _spot_exit(day, d, side, stop, T1 if two else p80)
                if i_out is not None and two and side * (float(day.spot[i_out]) - T1) >= 0:   # the first line reached: half sold
                    i_half = i_out
                    i_out = i_half if side * (float(day.spot[i_half]) - p80) >= 0 else _spot_exit(day, i_half, side, stop, p80)
                k = _atm_leg(ctx_, picks, "BOB-01", day, d, side, i_out, risk, i_half=i_half)   # the current weekly ATM (A)
                if k is None:
                    continue
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
                continue
            if col == -side:                           # after the trigger, a candle of the opposite colour (12:43)
                pend[3] = True
        trig = 0                                       # a trigger: a green candle closing above the CPR from at or below its top (a
        if col > 0 and c > top and pc <= top:          # red one closing below it from at or above its bottom) (11:27, 23:43)
            trig = 1
        elif col < 0 and c < bot and pc >= bot:
            trig = -1
        if trig:                                       # no trade on the trigger itself (12:00); a new one replaces or cancels the
            pend = [trig, h, l, False]                 # pending one (A)


bob01, bob01_x = _place2("BOB-01")


# ── CSP-05 CashParency Tv: the weekly call and put nearest Rs 180 premium; a print above the option's own 9:25-9:30 high buys it; stop 20, target 20 points; out 9:45 ──
META_CSP05 = dict(sid="CSP-05", name="Weekly call and put nearest Rs 180 premium: from 9:30 a print above the option's own 9:25-9:30 high buys it; stop 20 and target 20 premium "
                  "points, everything out at 9:45; one entry per leg",
                  chan="CashParency Tv", video="qpP5vEY_1yY", tfs=(1,), limits="L3", origin="creator")

CSP05_PX = 180.0                                # "the premium closest to 180" (07:44)
CSP05_STOP, CSP05_TGT = 20.0, 20.0              # stop 20 points, target 20 points (08:02, 08:51)


def _csp05_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _csp05_ctx(ctx_, picks, days, di):
    day = days[di]
    ist, i0 = _ist_min(day), _idx(day, T(9, 25))        # the strikes are read at the 09:25 print (A)
    if i0 < 0 or not day.exp:
        return
    t_end = _idx(day, T(9, 45))                         # "after 9:45 no trade, the open trade is cut" (08:11); None while unknown
    for cp in "CP":                                     # a call leg and a put leg, each its own (02:51, 08:26; A)
        cand = sorted((k for k in day.q if k[0] == day.exp[0] and k[2] == cp), key=lambda k: k[1])
        cand = [(abs(float(mid(day, k, i0)) - CSP05_PX), k) for k in cand if np.isfinite(mid(day, k, i0))]
        if not cand:
            continue
        key = min(cand, key=lambda x: x[0])[1]          # the weekly option nearest Rs 180, the current expiry, a tie to the lower strike (A)
        m = _mids(day, key)
        rng = m[(ist >= T(9, 25)) & (ist < T(9, 30)) & np.isfinite(m)]   # its own range 9:25 to 9:30 (08:43, 08:51)
        if not len(rng):
            continue
        hi = float(rng.max())
        d = next((i for i in range(len(day.t)) if T(9, 30) <= int(ist[i]) < T(9, 45) and np.isfinite(m[i]) and m[i] > hi), None)
        if d is None:                                   # the first break only: one entry per leg (A)
            continue
        x, y = _csp05_next(ist, m, d), None
        if x is None:
            continue
        E = float(ask(day, key, x))                     # the price paid
        y = next((q for q in range(x, len(m)) if np.isfinite(m[q]) and (m[q] <= E - CSP05_STOP or m[q] >= E + CSP05_TGT)), None)
        if t_end >= 0 and (y is None or y > t_end):     # still open at 9:45: cut (08:11)
            y = t_end
        _leg(ctx_, picks, "CSP-05", day, key, day.t[d], None if y is None else day.t[y], frac=0.95,
             risk_frac=min(max(CSP05_STOP / float(m[d]), MIN_RISK_FRAC), 0.95))      # sized on the 20-point stop


csp05, csp05_x = _place2("CSP-05")


# ── DEV-01 Trade With Dr Devendra: the 50% level of a sharp swing, a candle touching it and closing beyond it, a break of that candle's end ─
META_DEV01 = dict(sid="DEV-01", name="5-min 50% retracement scalp: after a 2-ATR swing, a green (red) candle touching the 50% level and closing beyond it; a print past its high (low) buys the ATM call (put); stop its low (high), 1:2, out in 5 min",
                  chan="Trade With Dr Devendra", video="sQ39_9fZLD8", tfs=(1,), limits="L3", origin="completed")

DEV01_HOLD = 5                          # a scalper is out within 5 minutes (08:22)


def _dev01_swing(b, atr, j):
    """The latest swing known at the close of bar j: the newest confirmed fractal A and the newest fractal of the other kind
    before it, B (A): (side, high, low, bar of A, bar of B) when the swing is at least 2 ATR, else None. side +1: a down
    swing (a low came last), the call setup; side -1: an up swing, the put setup."""
    fh, fl = _frac_list(b, j, True), _frac_list(b, j, False)
    if not fh or not fl or fh[0][0] == fl[0][0]:
        return None
    if fl[0][0] > fh[0][0]:
        qa, lo = fl[0]
        qb, hi = fh[0]
        side = 1
    else:
        qa, hi = fh[0]
        qb, lo = fl[0]
        side = -1
    if not np.isfinite(atr[j]) or hi - lo < 2.0 * float(atr[j]):   # "a break" of at least 2 ATR (A: the plan's sharp-move default)
        return None
    return side, hi, lo, qa, qb


def _dev01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # 5-minute candles (01:33); earlier sessions give the swing (A)
    atr = _atr14(b)
    ist = _ist_min(day)
    armed, trades, busy, last = None, 0, -1, None      # armed: (swing's two fractal bars, side) after a close beyond the 50% level
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # signals from the 09:20 close to 15:00, 3 trades a day (A)
            break
        sw = _dev01_swing(b, atr, j)
        o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
        if armed is not None and (sw is None or armed[0] != (sw[3], sw[4])):
            armed = None                               # a newer fractal changes the swing (A), or it is no longer 2 ATR
        if sw is None:
            continue
        side, hi, lo, qa, qb = sw
        M = (hi + lo) / 2.0                            # the 50% level of the swing (03:50; A: the midpoint)
        if armed is not None and d > armed[1]:         # a later candle at the level: green for a call, red for a put
            if side * (c - o) > 0 and _touches(h, l, M, side) and side * (c - M) > 0:   # touches it and closes beyond it (06:34; A: 0.05%)
                armed = None                           # one signal per arming (A)
                st = int(b.start[j])
                i_end = max((i for i in range(d, len(day.t)) if int(ist[i]) < st + 10), default=d)
                lvl = h if side > 0 else l
                i_in = _first(day, d, i_end, lambda s: side * (s - lvl) > 0)   # a print beyond the candle's high (low), in the next candle
                if i_in is None or i_in <= busy:       # only (06:34); no print, or a position open: dropped (A)
                    continue
                s_in = float(day.spot[i_in])
                stop = l if side > 0 else h            # the signal candle's low (high) (06:05; A)
                risk = side * (s_in - stop)
                if not risk > 0:
                    continue
                if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
                    continue                           # the desk cannot buy back a contract in the minute its sale fills
                i_ex = _spot_exit(day, i_in, side, stop, s_in + 2 * side * risk)   # target twice the risk (A: 1:2)
                i_t = next((i for i in range(i_in + 1, len(day.t)) if int(ist[i]) >= int(ist[i_in]) + DEV01_HOLD), None)   # out after 5 minutes (08:22)
                outs = [x for x in (i_ex, i_t) if x is not None]
                i_out = min(outs) if outs else None
                k = _atm_leg(ctx_, picks, "DEV-01", day, i_in, side, i_out, risk)   # the current weekly ATM call / put (A)
                if k is None:
                    continue
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
                continue
        if armed is not None and (c < lo if side > 0 else c > hi):   # a close beyond the swing's far end: it goes on, not back (03:56)
            armed = None
        if armed is None and j > qa + 2 and side * (c - M) > 0:   # a candle closes beyond the 50% level after the fractal is known (04:10)
            armed = ((qa, qb), d)


dev01, dev01_x = _place2("DEV-01")


# ── DEV-02 Trade With Dr Devendra: the 09:30-09:45 candle's high / low broken by a 3-minute close above its SMA 20, stop the candle before ─
META_DEV02 = dict(sid="DEV-02", name="9:45 setup on NIFTY: high and low of the 09:30-09:45 candle; a green 3-min close above the high and SMA 20 buys the ATM call (red below the low and SMA 20: put); stop the previous candle's end, 1:2",
                  chan="Trade With Dr Devendra", video="0pWbe-Z-5Lg", tfs=(1,), limits="L3", origin="completed")


def _dev02_ctx(ctx_, picks, days, di):
    day = days[di]
    o15, h15, l15, c15, dec15, st15 = _ibars(day, 15)  # the 09:30-09:45 candle (09:52); the first one is ignored (10:30)
    k = next((q for q in range(len(st15)) if int(st15[q]) == T(9, 30)), None)
    if k is None or int(dec15[k]) < 0:
        return
    H, L, d15 = float(h15[k]), float(l15[k]), int(dec15[k])   # its high and low, known once it has closed (10:33)
    b = _series(days, di, 3, n_prev=1)                 # his own timeframe, 3 minutes, for the break, the stop and the average (13:29, 16:49)
    sma = I.sma(b.c, 20)                               # a simple 20-period average on the closes (21:27, 21:35; A: carried on from the day before)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # signals to 15:00, 3 trades a day (A)
            break
        if int(b.start[j]) < T(9, 45) or d <= d15 or d <= busy or j < 1 or not np.isfinite(sma[j]):   # from 09:45 (10:55); one position (A)
            continue
        o, c = float(b.o[j]), float(b.c[j])
        up = c > o and c > H and float(b.c[j - 1]) <= H and c > sma[j]    # a green candle closing above the high and above the average
        dn = c < o and c < L and float(b.c[j - 1]) >= L and c < sma[j]    # (13:45, 21:35, 21:52); a red one below the low and below it
        side = 1 if up else -1 if dn else 0            # (A: the mirror); each break needs a fresh close across the level (20:11; A)
        if not side:
            continue
        stop = float(b.l[j - 1]) if side > 0 else float(b.h[j - 1])   # the previous candle's low (13:54, 15:56; A: its high for a put)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + 2 * side * risk)   # target twice the risk (A: 1:2); else the desk's 15:14 (A)
        k2 = _atm_leg(ctx_, picks, "DEV-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k2 is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k2


dev02, dev02_x = _place2("DEV-02")


# ── DHV-01 Dhruv is Trading: yesterday's zone highs / lows as liquidity, a structure shift after one is hit, then the 50% of the displaced swing ─
META_DHV01 = dict(sid="DHV-01", name="NIFTY sweep of yesterday's zone high (low), a 5-min close beyond the last fractal low (high), then the print back at the swing's 50% buys the ATM put (call); stop its extreme, target the next zone level",
                  chan="Dhruv is Trading", video="b6b6MXpU2eo", tfs=(1,), limits="L3", origin="completed")

DHV01_ZONES = ((T(9, 15), T(12, 0)), (T(12, 0), T(13, 0)), (T(13, 0), T(15, 31)))   # his lines at 09:15, 12:00, 13:00 (00:12); the
#                                                      # unreadable fourth line is replaced by the session's end (A)


def _dhv01_points(days, di):
    """Yesterday's liquidity points (00:29): (high or low, kind +1 / -1 for a high / low) of each zone, less every one NIFTY traded
    beyond again later in that session (00:42). None when the previous session is not the one just before."""
    prev = O.previous_session(days, di)
    if prev is None:
        return None
    ist, sp = _ist_min(prev), np.asarray(prev.spot, float)
    pts = []
    for t0, t1 in DHV01_ZONES:
        m = (ist >= t0) & (ist < t1) & np.isfinite(sp)
        later = np.isfinite(sp) & (ist >= t1)
        if not m.any():
            continue
        hi, lo = float(sp[m].max()), float(sp[m].min())
        if not (later.any() and sp[later].max() > hi):
            pts.append((hi, 1))
        if not (later.any() and sp[later].min() < lo):
            pts.append((lo, -1))
    return pts


def _dhv01_ctx(ctx_, picks, days, di):
    day = days[di]
    pts = _dhv01_points(days, di)
    if not pts:
        return
    b = _series(days, di, 5, n_prev=2)                 # the lower timeframe is not named: 5 minutes (A: 00:56); fractals reach back a session
    ist, sp = _ist_min(day), np.asarray(day.spot, float)
    n = len(day.t)
    cand = []                                          # every setup's entry: (snapshot, side, stop level, target or None)
    for lvl, kind in pts:
        side = -kind                                   # a high taken: the put; a low taken: the call (02:22, 04:49)
        i_hit = next((i for i in range(n) if np.isfinite(sp[i]) and kind * (sp[i] - lvl) > 0), None)   # a print trades beyond the point (00:50)
        if i_hit is None:
            continue
        jp = max((j for j in range(len(b.c)) if int(b.off[j]) < 0 or 0 <= int(b.dec[j]) < i_hit), default=None)
        if jp is None:
            continue
        fr = _frac_list(b, jp, side > 0)               # the last confirmed fractal low (high) before the hit: the swing of the run (01:41; A)
        if not fr:
            continue
        sl0 = fr[0][1]
        d_s = next((int(b.dec[j]) for j in range(len(b.c)) if int(b.off[j]) == 0 and int(b.dec[j]) >= i_hit
                    and side * (b.c[j] - sl0) < 0 and int(b.dec[j]) >= 0), None)   # the first 5-minute close beyond it (01:41, 01:55)
        if d_s is None:
            continue
        ext = opp = None                               # the displaced swing: ext the extreme that took the liquidity, opp the other end
        for i in range(i_hit, n):
            s = sp[i]
            if not np.isfinite(s):
                continue
            if i > d_s and int(ist[i]) >= B2_LAST_ENTRY:
                break                                  # no setup is taken after 15:00 (A)
            if i > d_s and int(ist[i]) >= T(9, 20) and ext is not None and kind * (s - 0.5 * (ext + opp)) >= 0:
                # ^ the first print back in the upper (lower) half of the swing (02:22, 04:49): at or beyond its 50% (A)
                stop = ext                             # the swing's extreme (02:31; A)
                risk = side * (s - stop)
                if risk > 0:                           # a print through the extreme itself is no entry (A)
                    cand.append((i, side, stop, s, risk))
                break
            if ext is None or kind * (s - ext) > 0:    # the highest (lowest) print since the hit; the other end is the lowest (highest) since it
                ext, opp = s, s
            elif kind * (s - opp) < 0:
                opp = s
    trades, busy, last = 0, -1, None
    for i, side, stop, s_in, risk in sorted(cand):
        if trades >= 3:
            break
        if i <= busy:                                  # one position at a time (A)
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        cp = "C" if side > 0 else "P"
        # the next untaken liquidity point on the profit side: a zone level NIFTY has not traded beyond yet today (02:32; A)
        ok = [v for v, kk in pts if side * (v - s_in) > 0 and kk == side
              and not any(np.isfinite(x) and side * (x - v) >= 0 for x in sp[:i + 1])]
        tgt = (min(ok) if side > 0 else max(ok)) if ok else s_in + 2 * side * risk   # none left: twice the risk (A: 1:2)
        i_out = _spot_exit(day, i, side, stop, tgt)    # a print at the extreme or the target; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "DHV-01", day, i, side, i_out, risk)   # the current weekly ATM put / call (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


dhv01, dhv01_x = _place2("DHV-01")


# ── E2C-01 Equity2Commodity: a big red first 5-minute candle, price back up to within 0.05% of its high, the ATM put in a long build-up: buy the ATM put; stop its high, target its low ──
META_E2C01 = dict(sid="E2C-01", name="Big red first 5-minute candle: price back within 0.05% of its high, never 0.05% under its low, ATM put premium and OI both up over 15 minutes: buy the ATM put; stop its high, target its low; 3 a day",
                  chan="Equity2Commodity", video="r9rpXQSo-0E", tfs=(1,), limits="L3", origin="completed")

E2C01_BACK = 15                                 # the OI build-up looks back 15 minutes (A, the plan's OI default: premium and OI both up)


def _e2c01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    b = _series(days, di, 5, n_prev=1)          # NIFTY 5 minutes (00:08); the previous session seeds the 'big' average (A)
    if int((b.off < 0).sum()) < 10:
        return
    bars = _closed_today(b)
    if not bars or int(b.start[bars[0][0]]) != T(9, 15):
        return                                  # the first candle must run 09:15-09:20 and be closed (00:08, 01:04)
    j, d = bars[0]
    o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
    if not (c < o and bool(_big(b.o, b.h, b.l, b.c)[j])):
        return                                  # a big red candle (01:25; A: the plan's big-candle default); sell side only (A)
    hi, lo = h, l
    mid_ = (hi + lo) / 2.0                      # (A) re-arming after a trade: a print at or under the candle's middle (07:36)
    armed, skip, busy, trades = True, False, -1, 0
    for i in range(d, len(day.t)):
        s = float(day.spot[i])
        if int(ist[i]) < T(9, 20) or not np.isfinite(s):
            continue                            # trading starts after the first 5 minutes (01:04)
        if s < lo * (1 - TOL):
            return                              # price went more than 0.05% under the low: the day is void (01:25; A: 0.05%)
        if i <= busy:                           # one position at a time (A)
            continue
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:
            return                              # entries to 15:00, at most 3 a day (A)
        if s > hi:
            skip = True                         # the approach's first print is above the high: that approach is skipped (A)
            continue
        if skip:
            skip = s >= hi * (1 - TOL)          # a print back under the near-high band starts a new approach (A)
            continue
        if not armed:
            armed = s <= mid_                   # after a trade: back at the middle first (07:36; A)
            continue
        if s < hi * (1 - TOL):                  # 'near the high' = within 0.05% under it (01:38; A)
            continue
        i15 = _idx(day, int(ist[i]) - E2C01_BACK)
        k = _key(day, _atm(day, i), "P")
        if i15 < 0 or i15 >= i or k is None or s >= hi:
            continue                            # fewer than 15 minutes of today's prints, or no room to the stop: no trade (A)
        p0, p1 = float(mid(day, k, i15)), float(mid(day, k, i))
        if not (np.isfinite(p0) and np.isfinite(p1) and p1 > p0 and _oi_change(day, k, i15, i) > 0):
            continue                            # the ATM put in a long build-up: premium and open interest both up (03:07, 03:20; A)
        y = _spot_exit(day, i, -1, hi, lo)      # stop the red candle's high (05:28), target its low (04:29), on NIFTY prints
        _atm_leg(ctx_, picks, "E2C-01", day, i, -1, y, hi - s)
        trades += 1
        busy = y if y is not None else len(day.t)
        armed = False


e2c01, e2c01_x = _place2("E2C-01")


# ── KML-01 Kamlainstitute: the 9 EMA crossed by a candle, a confirmation candle breaking its extreme, with the 15-minute side ─────────────
META_KML01 = dict(sid="KML-01", name="9 EMA scalp, NIFTY 5 min with a 15-min side: a candle crossing the 9 EMA, then one breaking and closing beyond its high (low) buys the ATM call (put); stop its low (high), 1:2, out in 10 min, 2 trades a day",
                  chan="Kamlainstitute", video="fJ_PTOfj2vY", tfs=(1,), limits="L3", origin="completed")

KML01_HOLD = 10                         # do not hold: out 10 minutes after the entry (06:30; A: the first value of 10-20)
KML01_BACK = 3                          # the confirmation within 3 candles of the crossing candle (A)


def _kml01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # the 5-minute chart gives the signal (01:23)
    b15 = _series(days, di, 15, n_prev=6)              # the 15-minute chart gives the side (01:23; A)
    if int((b.off < 0).sum()) < 30 or int((b15.off < 0).sum()) < 50:
        return
    e9, atr = I.ema(b.c, 9), _atr14(b)
    flat = _sideways(b)                                # ADX (14) under 20: no trade (11:25; A)
    f9, f50 = I.ema(b15.c, 9), I.ema(b15.c, 50)
    ist = _ist_min(day)
    j15 = np.flatnonzero((b15.off < 0) | (b15.dec >= 0))   # the 15-minute candles that can be closed (decision snapshot checked below)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 2:   # 09:30 to 15:00, 2 trades a day (the first of "two to three", 11:50; A)
            break
        if int(ist[d]) < T(9, 30) or d <= busy or j < 2 or flat[j] or not np.isfinite(e9[j]):
            continue
        if _slope(e9, atr, j) == 0:                    # a dead flat 9 EMA: no trade (11:25; A: under 0.25 ATR in 5 candles)
            continue
        q = [x for x in j15 if int(b15.off[x]) < 0 or int(b15.dec[x]) <= d]   # 15-minute candles closed at this minute
        if not q or not np.isfinite(f50[q[-1]]):
            continue
        x = q[-1]
        side = 1 if (b15.c[x] > f9[x] and b15.c[x] > f50[x]) else -1 if (b15.c[x] < f9[x] and b15.c[x] < f50[x]) else 0
        if not side:                                   # trend side only: calls in an up trend, puts in a down one (09:19; A: 15-minute
            continue                                   # candle beyond its 9 EMA and NIFTY beyond the 15-minute 50 EMA)
        c = float(b.c[j])
        for k in range(1, KML01_BACK + 1):             # the crossing candle S within 3 candles, the nearest one that is confirmed (A)
            s = j - k
            if s < 0 or int(b.off[s]) != 0:
                break
            cross = (b.c[s] > b.o[s] and b.o[s] <= e9[s] < b.c[s]) if side > 0 else (b.c[s] < b.o[s] and b.o[s] >= e9[s] > b.c[s])
            if not cross:                              # a candle crossing the 9 EMA the trend's way (04:56; A: green opening at or under it
                continue                               # and closing above it; the mirror)
            ext = float(b.h[s] if side > 0 else b.l[s])
            if any(side * (b.c[m] - ext) > 0 for m in range(s + 1, j)):   # the first confirmation only (05:36)
                continue
            if not (side * ((b.h[j] if side > 0 else b.l[j]) - ext) > 0 and side * (c - ext) > 0):   # breaks its high (low) and closes
                continue                               # beyond it (05:36, 09:59; A: at the close)
            stop = float(b.l[s] if side > 0 else b.h[s])   # the crossing candle's low (08:35; A: its high for a put)
            risk = side * (c - stop)
            if not risk > 0:
                break
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                break                                  # the desk cannot buy back a contract in the minute its sale fills
            i_x = _spot_exit(day, d, side, stop, c + 2 * side * risk)   # target 1:2 (10:45; A: the first value)
            i_t = next((i for i in range(d + 1, len(day.t)) if int(ist[i]) >= int(ist[d]) + KML01_HOLD), None)   # out after 10 minutes (A)
            outs = [v for v in (i_x, i_t) if v is not None]
            i_out = min(outs) if outs else None
            kk = _atm_leg(ctx_, picks, "KML-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if kk is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), kk
            break


kml01, kml01_x = _place2("KML-01")


# ── KML-02 Kamlainstitute: the daily pivot and the 20 EMA give the side, a pullback to the 20 EMA, a strong candle back, 1:2 ─────────────
META_KML02 = dict(sid="KML-02", name="20 EMA and daily pivot on NIFTY 5 min: below both, a pullback to the 20 EMA and a strong red candle closing below both buys the ATM put (above both: call); stop its high (low), 1:2, no sideways market",
                  chan="Kamlainstitute", video="X6AuARByQZo", tfs=(1,), limits="L3", origin="completed")

KML02_BACK = 3                          # the strong candle is the touching candle or comes within 3 candles after it (A)


def _kml02_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    if prev is None:
        return
    P = _classic(*prev)["P"]                           # the standard daily pivot point (05:03; 03:07)
    b = _series(days, di, 5, n_prev=3)                 # his 5-minute chart (04:57)
    if int((b.off < 0).sum()) < 40:
        return
    e20 = I.ema(b.c, 20)                               # a 20-period EMA on the closes (04:25; A: closes)
    q = np.flatnonzero(b.start < T(15, 15))            # the recorder's print stands still from 15:15: no bodies to average (A)
    big = np.zeros(len(b.c), bool)
    big[q] = _big(b.o[q], b.h[q], b.l[q], b.c[q])      # "a good strong candle" (19:08; A: the set's big candle)
    side_ = _sideways(b)                               # no trade in a sideways market (13:36; A: ADX 14 under 20)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # 09:30 to 15:00, 3 trades a day (A)
            break
        if int(ist[d]) < T(9, 30) or d <= busy or j < KML02_BACK or side_[j] or not big[j] or not np.isfinite(e20[j]):
            continue
        o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
        side = 1 if (c > e20[j] and c > P and c > o) else -1 if (c < e20[j] and c < P and c < o) else 0   # above both the 20 EMA and the
        if not side:                                   # pivot, a green candle (calls); below both, a red one (puts) (04:25, 03:07, 19:08)
            continue
        pulled = any(int(b.off[m]) == 0 and _touches(float(b.h[m]), float(b.l[m]), float(e20[m]), side)
                     and side * (float(b.c[m]) - float(e20[m])) > 0 for m in range(j - KML02_BACK, j + 1))
        if not pulled:                                 # a pullback to the 20 EMA first, never straight after a move (18:52, 19:02)
            continue
        stop = h if side < 0 else l                    # the strong candle's high for a put (19:08; A: its low for a call)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + 2 * side * risk)   # target twice the risk (A: 1:2); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "KML-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


kml02, kml02_x = _place2("KML-02")


# ── LMN-03 Lemonn: NIFTY 1 minute, the 20 EMA over / under the 50 EMA, a pullback to the 20 EMA and an engulfing pair, 15-point stop ─────
META_LMN03 = dict(sid="LMN-03", name="NIFTY 1 minute, 20 EMA over (under) 50 EMA: a bullish (bearish) engulfing pair at the 20 EMA buys the ATM call (put); stop 15, target 30, stop to cost at +15; out by 13:00; 2 a day",
                  chan="Lemonn", video="2AVwrXEAr8I", tfs=(1,), limits="L3", origin="completed")

LMN03_STOP = 15.0                       # the "15-20 points" minimum stop (12:28): the first value, in NIFTY points (A)
LMN03_OUT = T(13, 0)                    # "exit the market by 1 to 1:30" (09:02): the first value; no entry from then, flat at then (A)


def _lmn03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 1, n_prev=2)                 # his chart: 1 minute (01:29); a minute is one print (A: the plan's 1-minute default)
    if int((b.off < 0).sum()) < 100:
        return
    e20, e50 = I.ema(b.c, 20), I.ema(b.c, 50)          # the 20 and 50 EMA of the prints (01:45, 03:59; A: his VIX choice of 10 / 20 is dropped)
    ist = _ist_min(day)
    i_cl = _idx(day, LMN03_OUT)                        # the clock exit, known only once that minute is recorded
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= LMN03_OUT or trades >= 2:    # entries until 13:00 (A); two trades a day, the first of "two to three" (09:02)
            break
        if d <= busy or j < 2 or not (np.isfinite(e20[j]) and np.isfinite(e50[j])):
            continue
        if any(int(b.off[m]) != 0 or int(b.start[m]) - int(b.start[m - 1]) != 1 for m in (j, j - 1)):
            continue                                   # three consecutive minutes of today (A)
        p0, p1, p2 = float(b.c[j - 2]), float(b.c[j - 1]), float(b.c[j])   # the print before, the fall (rise) and the pair's last print
        side = 1 if e20[j] > e50[j] else -1 if e20[j] < e50[j] else 0   # 20 over 50: calls only; under: puts only (03:59, 04:08)
        if not side:
            continue
        if side > 0:                                   # a bullish engulfing: a minute that falls, then one back to the print before the
            pat = p1 < p0 and p2 >= p0                 # fall or above it (09:07; A: the plan's 1-minute engulfing)
        else:
            pat = p1 > p0 and p2 <= p0
        if not pat or not _touches(p1, p1, float(e20[j]), side) or side * (p2 - float(e20[j])) <= 0:   # the pair's low (high) touches the
            continue                                   # 20 EMA, and its last print closes back beyond it (08:51, 05:21; A: 0.05%)
        s_in = p2
        stop = s_in - side * LMN03_STOP                # 15 points (12:28; A)
        i_x = _spot_exit(day, d, side, stop, s_in + 2 * side * LMN03_STOP, be_at=LMN03_STOP)   # 1:2 (12:31; A); at 1R the stop goes to
        outs = [v for v in (i_x, i_cl if i_cl >= 0 and i_cl > d else None) if v is not None]   # the entry (12:41); out by 13:00 (09:02; A)
        i_out = min(outs) if outs else None
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        k = _atm_leg(ctx_, picks, "LMN-03", day, d, side, i_out, LMN03_STOP)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


lmn03, lmn03_x = _place2("LMN-03")


# ── LWM-02 Learn With Mishan: 50-point and previous-day levels, the first touch or a cross-and-retest, 10-point stop, 25-point target ──
META_LWM02 = dict(sid="LWM-02", name="Levels every 50 NIFTY points plus the previous day's high, low, close: first touch, or 5-minute cross-and-retest, buys the ATM call (put) with the 50 EMA side; stop 10 points, target 25 points",
                  chan="Learn With Mishan", video="UTIQMV8dpVo", tfs=(1,), limits="L3", origin="completed")

LWM02_STEP = 50.0                       # a universal level every 50 NIFTY points (00:24)
LWM02_STOP = 10.0                       # the 10-point stop (11:12, 13:01)
LWM02_TGT = 25.0                        # the 25-point target (11:12, 13:01)
LWM02_WARM = 50                         # at least 50 earlier 5-minute candles for the 50 EMA (A)


def _lwm02_grid(lo, hi):
    """Every multiple of 50 from lo to hi (both included)."""
    k0 = int(np.floor(lo / LWM02_STEP))
    k1 = int(np.ceil(hi / LWM02_STEP))
    return [k * LWM02_STEP for k in range(k0, k1 + 1) if lo <= k * LWM02_STEP <= hi]


def _lwm02_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # the previous day's high, low and close (01:11); no such day: no trade (A)
    b = _series(days, di, 5, n_prev=3)                 # the 5-minute chart (13:44; A: also for the first touch's trend side)
    ist = _ist_min(day)
    if prev is None or not len(day.t) or int(ist[0]) != T(9, 15) or int((b.off < 0).sum()) < LWM02_WARM:
        return                                         # a day whose first print is not at 09:15 is not traded (A)
    extras = [float(x) for x in prev]
    tr = _trend50(b.c)                                 # 50 EMA side of the closed 5-minute candle: calls above, puts below (A: the plan's trend default)
    bars = _closed_today(b)
    nb, side_tr = 0, 0                                 # bars processed; the trend side of the last closed candle
    touched = set()                                    # levels whose first touch has happened today (A)
    armed, used_b = {}, set()                          # crossed levels waiting for their retest; each level arms once a day (A)
    trades, busy, last, sp = 0, -1, None, None
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY:               # entries to 15:00
            break
        while nb < len(bars) and bars[nb][1] <= i:     # candles closed by this print
            j, d = bars[nb]
            nb += 1
            side_tr = int(tr[j])
            c, o = float(b.c[j]), float(b.o[j])
            lo, hi = min(o, c), max(o, c)
            for L in sorted(set(_lwm02_grid(lo, hi) + [x for x in extras if lo <= x <= hi])):
                if L in used_b:
                    continue
                if o <= L < c:                         # a candle that crosses the level and closes beyond it (10:52; A: opens at or under it)
                    armed[L] = 1
                    used_b.add(L)
                elif o >= L > c:
                    armed[L] = -1
                    used_b.add(L)
        s = float(day.spot[i])
        cand_a = cand_b = None
        if np.isfinite(s):
            back = []
            for L, sd in list(armed.items()):          # the retest: "as soon as the next candle takes the retest here, my entry is made" (10:56):
                if sd * (s - L) <= 0:                  # the first later print back at the level
                    del armed[L]
                    if sd == side_tr and sd * (s - L) >= -TOL * L:   # with the 50 EMA side; more than 0.05% through it is no retest (A)
                        back.append((abs(s - L), L, sd))
            if back:
                cand_b = (min(back)[2], s)             # several at once: the nearest level (A)
            if sp is None:                             # the day's first print: a level it sits on counts as touched (A)
                for L in set(_lwm02_grid(s, s) + [x for x in extras if x == s]):
                    touched.add(L)
            else:
                lo, hi = min(sp, s), max(sp, s)
                hit = [L for L in set(_lwm02_grid(lo, hi) + [x for x in extras if lo <= x <= hi]) if L not in touched
                       and ((sp > L >= s) or (sp < L <= s))]   # the first print at the level, coming from above (a call) or below (a put) (09:42)
                for L in hit:
                    touched.add(L)                         # only the first touch of the day (10:05), whatever else happens then
                if hit:
                    sd = 1 if s < sp else -1               # from above: the level held as support -> call; from below -> put (A)
                    if sd == side_tr and nb > 0:
                        cand_a = (sd, s)
            sp = s
        cand = cand_a or cand_b                        # both at one print: the first touch (A)
        if cand is None or trades >= 3 or i <= busy:   # at most 3 trades a day, one position at a time (A); a level used meanwhile is used up
            continue
        side, s_in = cand
        stop = s_in - side * LWM02_STOP
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, i, side, stop, s_in + side * LWM02_TGT)   # stop 10 and target 25 points on NIFTY (11:12, 13:01); else 15:14 (A)
        k = _atm_leg(ctx_, picks, "LWM-02", day, i, side, i_out, LWM02_STOP)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


lwm02, lwm02_x = _place2("LWM-02")


# ── LWM-03 Learn With Mishan: the third touch of a rising trend line through two higher lows, stop under it (at most 15 points), target 25 ──
META_LWM03 = dict(sid="LWM-03", name="Rising line through the last two higher 5-minute fractal lows on NIFTY: the third touch, the "
                  "first print back at the line, buys the ATM call; stop 15 points, target 25 points",
                  chan="Learn With Mishan", video="UTIQMV8dpVo", tfs=(1,), limits="L3", origin="completed")

LWM03_STOP_MAX = 15.0                   # a stop of no more than 15 points (03:41)
LWM03_TGT = 25.0                        # the 25-point target (07:52)
LWM03_WARM = 12                         # at least 12 earlier 5-minute candles (a fractal pair may come from the previous session) (A)


def _lwm03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # the 5-minute chart (A: today and the previous session)
    ist = _ist_min(day)
    if not len(day.t) or int(ist[0]) != T(9, 15) or int((b.off < 0).sum()) < LWM03_WARM:
        return                                         # a day whose first print is not at 09:15 is not traded (A)
    used = set()                                       # lines already broken or traded: one entry per line (03:26; A)
    trades, busy, last = 0, -1, None
    bars, n, line, sp = _closed_today(b), -1, None, float("nan")   # line: (its two lows, its value at the candle still open); sp: the last print
    for i in range(len(day.t)):
        if trades >= 3 or int(ist[i]) >= B2_LAST_ENTRY:   # entries to 15:00, 3 trades a day (A)
            break
        s, touch = float(day.spot[i]), False
        if np.isfinite(s):
            if line is not None and line[0] not in used:
                v = line[1]
                touch = sp > v * (1 + TOL) >= s >= v * (1 - TOL)   # "make your entry at the third touch" (03:26): the first print that comes
                if touch or s < v * (1 - TOL):         # down to the line (within 0.05% of it, his "zone", 05:12; A); further under it: broken (A)
                    used.add(line[0])                  # one entry per line, also when a position is open (A)
            sp = s
        if touch and i > busy and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C") == last):
            # ^ the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, i, 1, s - LWM03_STOP_MAX, s + LWM03_TGT)   # the stop under the line, 15 points under the entry (03:41,
            k = _atm_leg(ctx_, picks, "LWM-03", day, i, 1, i_out, LWM03_STOP_MAX)   # 07:52; A: the most he allows); target 25 points (07:52),
            if k is not None:                          # else the desk's 15:14 (A); the current weekly ATM call; calls only (06:48; A)
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
        while n + 1 < len(bars) and bars[n + 1][1] <= i:   # a candle has closed: the line for the prints of the next one
            n += 1
            j = bars[n][0]
            if line is not None and float(b.c[j]) < line[1]:   # a close under the line breaks it (A)
                used.add(line[0])
            fr, line = _frac_list(b, j, False)[:2], None   # the last two confirmed fractal lows (A: the plan's swing default)
            if len(fr) == 2 and int(b.off[fr[1][0]]) >= -1 and fr[0][1] > fr[1][1]:   # a rising line from today or the previous session (06:48)
                (q2, p2), (q1, p1) = fr
                line = ((q1, q2), p2 + (p2 - p1) / (q2 - q1) * (j + 1 - q2))   # its value at the next candle (A: counted straight through the night)


lwm03, lwm03_x = _place2("LWM-03")


# ── MMR-02 Market Maharathi: EMA 10 pullback in the 60-minute trend, Stochastic (7, 3, 2) reversal in a flat market, stop the signal candle, 1:2 ──
META_MMR02 = dict(sid="MMR-02", name="NIFTY 15 min, 60-minute EMA 10/20 trend: a candle touching the EMA 10 and closing back in its colour buys a call (put); flat: Stochastic 7-3-2 red over 80 puts, green under 20 calls; stop its other end, 1:2",
                  chan="Market Maharathi - ( By Sujeet Singh )", video="RNJ9obMJ4WE", tfs=(1,), limits="L3", origin="completed")

MMR02_WARM15 = 20                       # at least 20 earlier 15-minute candles before the day, for the EMA 10 and the Stochastic (A)
MMR02_WARM60 = 28                       # at least 28 earlier hourly candles (four sessions), for the EMA 20 and the ATR (A)
MMR02_HI, MMR02_LO = 80.0, 20.0         # the Stochastic's overbought / oversold zones: the platform default (10:35, 11:05; A)


def _mmr02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=3)                # the entry chart: 15 minutes (03:00; A: three earlier sessions for the indicators)
    hr = _series(days, di, 60, n_prev=6)               # his daily trend read on the 60-minute chart with the same EMAs (A: the set's daily-filter default)
    n60 = int((hr.off < 0).sum())
    ist = _ist_min(day)
    if int((b.off < 0).sum()) < MMR02_WARM15 or n60 < MMR02_WARM60 or not len(day.t) or int(ist[0]) != T(9, 15):
        return                                         # a day whose first print is not at 09:15 is not traded (A)
    e15 = I.ema(b.c, 10)                               # the 10 EMA of the 15-minute chart (02:49, 03:34)
    k15, _d15 = I.stochastic(b, 7, 2, 3)               # Stochastic 7, 3, 2 read as %K 7, smoothing 2, %D 3 (02:49; A)
    e10, e20 = I.ema(hr.c, 10), I.ema(hr.c, 20)        # EMA 10 and EMA 20 (03:34)
    atr = _atr14(hr)
    hours = _closed_today(hr)
    jh, nh = n60 - 1, 0                                # before 10:15: the previous session's last hourly candle (A)
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY:               # entries to 15:00 (A)
            break
        while nh < len(hours) and hours[nh][1] <= d:   # only hourly candles closed at this decision
            jh, nh = hours[nh][0], nh + 1
        if int(ist[d]) < T(9, 30) or not _fin(e10[jh], e20[jh], atr[jh], k15[j], e15[j]):   # from the 09:30 candle's close (A)
            continue
        flat = _slope(e10, atr, jh) == 0 and _slope(e20, atr, jh) == 0   # both averages flat (10:05; A: under 0.25 x ATR over 5 candles)
        up = (not flat) and e10[jh] > e20[jh] and hr.c[jh] > e10[jh]    # an up trend: calls only (07:02; A: the plan's reading of "trend")
        dn = (not flat) and e10[jh] < e20[jh] and hr.c[jh] < e10[jh]    # a down trend: puts only (07:02)
        green, red = b.c[j] > b.o[j], b.c[j] < b.o[j]
        side = 0
        if up and green and b.l[j] <= e15[j] < b.c[j]:     # touches the 10 EMA and closes back above it as a bullish candle (05:10; A)
            side = 1
        elif dn and red and b.h[j] >= e15[j] > b.c[j]:     # the mirror: a negative candle at the 10 EMA (09:30)
            side = -1
        elif flat and red and k15[j] > MMR02_HI:           # a range: a negative candle in the overbought zone sells (10:55; A)
            side = -1
        elif flat and green and k15[j] < MMR02_LO:         # in the oversold zone buys (11:05; A: with a green candle, as the mirror)
            side = 1
        if not side:
            continue
        s_in = float(b.c[j])
        stop = float(b.l[j] if side > 0 else b.h[j])   # the signal candle's other end (A: no stop stated)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # 1:2 (06:35); else the desk's 15:14 (A)
        if _atm_leg(ctx_, picks, "MMR-02", day, d, side, i_out, risk) is None:   # the current weekly ATM call / put (A)
            continue
        break                                          # one trade a day (12:00; A: the first value)


mmr02, mmr02_x = _place2("MMR-02")


# ── MTJ-01 MTJ: the 09:15-09:30 opening range - a narrow day's first close beyond it, or a trap (a close beyond it, then back inside within 3 candles) ──
META_MTJ01 = dict(sid="MTJ-01", name="NIFTY 5 min, opening range 09:15-09:30: a narrow day's first close beyond it buys the ATM call (put); a close beyond, back inside within 3 candles, buys the other side; stop the candle's other end, 2R",
                  chan="MTJ", video="lZxWDU1IjAY", tfs=(1,), limits="L3", origin="completed")

MTJ01_BACK = 3                          # a close back inside within 3 candles of the close beyond the range (A: the plan's fake-out default)
MTJ01_WARM = 50                         # at least 50 earlier 5-minute candles for the 50 EMA (A)


def _mtj01_ctx(ctx_, picks, days, di):
    day = days[di]
    rg = _orb(day, 15)                                 # the opening range: the high and low of 09:15-09:30 (00:49, 02:50; A: the 15-minute one he names first)
    ratio = _width_vs_past(days, di, "orb")            # narrow = under the average of the previous 5 sessions' ranges (04:30; A: the plan's default)
    b = _series(days, di, 5, n_prev=3)                 # the 5-minute chart (A: the plan's default timeframe)
    ist = _ist_min(day)
    if rg is None or ratio is None or int((b.off < 0).sum()) < MTJ01_WARM:
        return                                         # no range, too few earlier ranges, or no warm-up: no trade (A)
    hi, lo, _dr = rg
    narrow = ratio < 1.0
    tr = _trend50(b.c)                                 # the 50 EMA side, for a wide day (08:35; A: the plan's trend default)
    trades, busy, last = 0, -1, None
    done_a, brk = False, None                          # the narrow-day break is taken once a day (A); brk = (side, position) of the last close beyond
    bars = [x for x in _closed_today(b) if int(b.start[x[0]]) >= T(9, 30)]   # candles after the range, from the 09:30 one (A: the first candle after the range)
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        c = float(b.c[j])
        side, setup = 0, None
        if brk is not None and n - brk[1] <= MTJ01_BACK and lo <= c <= hi:   # back inside the range within 3 candles: the break was a trap (10:34, 10:55)
            side, setup = -brk[0], "trap"              # a sellers' trap buys the call, a buyers' trap the put (10:34, 10:55)
            brk = None                                 # each trap is used once (A)
            if not narrow and int(tr[j]) != side:      # a wide day only with the 50 EMA side (08:35; A)
                side = 0
        elif c > hi or c < lo:
            k = 1 if c > hi else -1
            brk = (k, n)
            if narrow and not done_a:                  # a narrow range's break is a trade (04:50; A: the first close beyond it, once a day)
                done_a = True
                side, setup = k, "break"
        if not side or d <= busy:                      # one position at a time (A)
            continue
        stop = float(b.l[j] if side > 0 else b.h[j])   # the signal candle's other end (A: no stop stated)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + 2 * side * risk)   # twice the stop (A: 1:2); else the desk's 15:14 (A)
        k_ = _atm_leg(ctx_, picks, "MTJ-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


mtj01, mtj01_x = _place2("MTJ-01")


# ── P2D-01 Profit2day: the 09:15-10:15 candle - a strong green one on a day that did not gap up buys the ATM call two minutes before 10:15 ──
META_P2D01 = dict(sid="P2D-01", name="First-hour candle on NIFTY (09:15-10:15, read at 10:13): a strong green one (body 75% of range) with no gap up buys the ATM call (strong red, no gap down: put); stop 30 points, target 200; 1 a day",
                  chan="Profit2day", video="Tb8bZbsPgfI", tfs=(1,), limits="L3", origin="completed")

P2D01_AT = T(10, 13)                    # "two or three minutes before the next candle forms" (11:03): two minutes before 10:15 (A: the first value)
P2D01_BODY = 0.75                       # "75% body" (06:16)
P2D01_STOP = 30.0                       # "30 to 50 points" (08:16): the first value (A)
P2D01_TGT = 200.0                       # "200 points" (08:58)


def _p2d01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # yesterday's close matters (04:58): the previous session's last print, its 15:30 print included (A)
    ist = _ist_min(day)
    if prev is None or not len(day.t) or int(ist[0]) != T(9, 15):
        return                                         # a day whose first print is not at 09:15 is not traded (A)
    i = _idx(day, P2D01_AT)                            # the 10:13 print (the snapshot of that minute, at most 3 minutes late)
    if i < 0:
        return
    sp = np.asarray(day.spot[:i + 1], float)
    sp = sp[np.isfinite(sp)]
    if len(sp) < 10 or not np.isfinite(float(day.spot[i])):
        return
    o, h, l, c = float(sp[0]), float(sp.max()), float(sp.min()), float(sp[-1])   # the hourly candle so far, from the prints 09:15 to 10:13 (A)
    rng = h - l
    if not rng > 0:
        return
    side = 0
    if c > o and (c - o) >= P2D01_BODY * rng and o <= prev[2]:     # strong green, NIFTY did not open above yesterday's close (04:58, 15:10; A)
        side = 1
    elif c < o and (o - c) >= P2D01_BODY * rng and o >= prev[2]:   # the mirror (03:49)
        side = -1
    if not side:
        return
    s_in = float(day.spot[i])
    i_out = _spot_exit(day, i, side, s_in - side * P2D01_STOP, s_in + side * P2D01_TGT)   # stop 30, target 200 NIFTY points; else the desk's 15:14 (A)
    _atm_leg(ctx_, picks, "P2D-01", day, i, side, i_out, P2D01_STOP)   # the current weekly ATM call / put, one trade a day (A)


p2d01, p2d01_x = _place2("P2D-01")


# ── POS-02 Power of Stocks: two or more candles of one colour, a candle of the other colour, then a print beyond that candle; Rs 10 stop, Rs 20 target ──
META_POS02 = dict(sid="POS-02", name="NIFTY 5 minutes: two or more same-colour candles, each beyond the last, then one opposite candle; the first print beyond it in the first move's direction buys the ATM call (put); stop Rs 10, target Rs 20",
                  chan="Power of Stocks (Subasish Pani)", video="Qofnwi8BpWk", tfs=(1,), limits="L3", origin="completed")

POS02_STOP = 10.0                       # a stop of Rs 10 of premium (19:38)
POS02_TGT = 20.0                        # a target of Rs 20 (19:38), 1:2 (18:35)
POS02_RISK_PTS = 20.0                   # NIFTY points a Rs 10 premium stop is taken to stand for, only for sizing (A: delta about 0.5)


def _pos02_watch(day, key, i_in):
    """(snapshot, "stop" | "target") of the first minute the bought option's mid is at or under its fill less 10 or at or over its fill plus 20
    (the fill = the ask a minute after the decision at i_in), else (None, None): the desk's own stop and target of this strategy (19:38)."""
    if key is None or i_in + 1 >= len(day.t):
        return None, None
    fill = ask(day, key, i_in + 1)
    if not (np.isfinite(fill) and fill > 0):
        fill = ask(day, key, i_in)
    if not (np.isfinite(fill) and fill > 0):
        return None, None
    for x in range(i_in + 2, len(day.t)):
        mm = mid(day, key, x)
        if not np.isfinite(mm):
            continue
        if mm <= fill - POS02_STOP:
            return x, "stop"
        if mm >= fill + POS02_TGT:
            return x, "target"
    return None, None


def _pos02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=0)                 # NIFTY's 5-minute candles of today (08:28; A: the 1-minute reading of the first minutes is not coded)
    ist = _ist_min(day)
    if not len(day.t) or int(ist[0]) != T(9, 15):
        return                                         # a day whose first print is not at 09:15 is not traded (A)
    bars = _closed_today(b)
    nb = 0
    armed = None                                       # (side, trigger level, cancel level) of the newest pattern (A)
    am, pm, busy, last, hit = 0, 0, -1, None, False    # entries 09:30-10:30, entries from 12:00, flat again at, last contract, a target reached
    for i in range(len(day.t)):
        t = int(ist[i])
        if t >= B2_LAST_ENTRY:                         # no entry from 15:00 (A)
            break
        s = float(day.spot[i])
        if armed is not None and np.isfinite(s):       # a print beyond the opposite candle in the first move's direction is the entry (10:39, 16:30, 19:30)
            side, lvl, cancel = armed
            if side * (s - lvl) > 0:
                armed = None                           # the pattern is used up, entered or not (A)
                in_am, in_pm = T(9, 30) <= t <= T(10, 30), t >= T(12, 0)   # two by 10:30 (02:57), one more from 12:00 (19:09)
                if (in_am and am < 2) or (in_pm and pm < 1):
                    if i > busy and not hit:           # one trade after another (29:57); none after a trade has reached its target (A)
                        cp = "C" if side > 0 else "P"
                        key = _key(day, _atm(day, i), cp)   # the current weekly ATM call / put (A)
                        if not (last is not None and i == busy + 1 and key == last):   # the desk cannot buy back a contract in the minute its sale fills
                            x, why = _pos02_watch(day, key, i)
                            if _atm_leg(ctx_, picks, "POS-02", day, i, side, x, POS02_RISK_PTS, stop_dist=POS02_STOP) is not None:
                                am, pm = am + int(in_am), pm + int(in_pm)
                                busy, last = (x if x is not None else len(day.t)), key
                                hit = why == "target"
            elif side * (s - cancel) < 0:
                armed = None                           # price ran through the leg's other end: the pattern is dropped (A)
        while nb < len(bars) and bars[nb][1] <= i:     # candles closed at this print
            j = bars[nb][0]
            nb += 1
            colour = 1 if b.c[j] > b.o[j] else -1 if b.c[j] < b.o[j] else 0
            if not colour or nb < 3:                   # the pullback candle needs two leg candles before it (A)
                continue
            side = -colour                             # a red candle after green ones: the first move was up (A)
            if side * (float(b.c[j - 1]) - float(b.o[j - 1])) <= 0:
                continue
            q, run = j - 1, [j - 1]
            while q - 1 >= 0 and int(b.off[q - 1]) == 0 and side * (float(b.c[q - 1]) - float(b.o[q - 1])) > 0 and \
                    ((float(b.h[q]) - float(b.h[q - 1])) if side > 0 else (float(b.l[q - 1]) - float(b.l[q]))) > 0:
                q -= 1                                 # each candle after the first trades beyond the one before it (09:36, 09:27, 12:57)
                run.append(q)
            if len(run) < 2:                           # at least two candles in continuation (07:59, 08:28)
                continue
            if side > 0:                               # then one opposite candle: the break of its high (low) is the trade (10:37, 10:39, 37:20)
                armed = (1, float(b.h[j]), min(float(b.l[x]) for x in run))
            else:
                armed = (-1, float(b.l[j]), max(float(b.h[x]) for x in run))


pos02, pos02_x = _place3("POS-02", target_abs=POS02_TGT)


# ── POS-03 Power of Stocks: a gap up after a strong close - the first dip under the morning's high, then the first print above it by 09:30 ──
META_POS03 = dict(sid="POS-03", name="NIFTY gap-up first pullback: after a strong green close and a gap up, the first print above the morning's high after a dip, by 09:30, buys the ATM call; stop Rs 10, target Rs 10 (Rs 20 after 10 minutes)",
                  chan="Power of Stocks (Subasish Pani)", video="Qofnwi8BpWk", tfs=(1,), limits="L3", origin="completed")

POS03_WICK = 0.10                       # a "strong closing" = a green day closing within 10% of its range from its high (A: the plan's marubozu wick limit)
POS03_STOP = 10.0                       # a stop of Rs 10 of premium (05:30)
POS03_T1 = 10.0                         # a scalp's target of Rs 10, 1:1 (07:05)
POS03_T2 = 20.0                         # Rs 20 when neither was reached within 10 minutes (18:08, 36:08)
POS03_HOLD = 600                        # 10 minutes after the entry (36:08), in seconds
POS03_LAST = T(9, 30)                   # the entry print to 09:30 (19:50: "done in 15 minutes"; A)
POS03_RISK_PTS = 20.0                   # NIFTY points a Rs 10 premium stop is taken to stand for, only for sizing (A: delta about 0.5)


def _pos03_watch(day, key, i_in):
    """The first minute at which the option's mid is at or under its fill less 10 (the stop), at or over its fill plus 10 within 10 minutes of
    the fill, or at or over its fill plus 20 later (the fill = the ask a minute after the decision at i_in); None when none."""
    if key is None or i_in + 1 >= len(day.t):
        return None
    fill = ask(day, key, i_in + 1)
    if not (np.isfinite(fill) and fill > 0):
        fill = ask(day, key, i_in)
    if not (np.isfinite(fill) and fill > 0):
        return None
    t0 = int(day.t[i_in + 1])
    for x in range(i_in + 2, len(day.t)):
        mm = mid(day, key, x)
        if not np.isfinite(mm):
            continue
        if mm <= fill - POS03_STOP:
            return x
        if mm >= fill + (POS03_T1 if int(day.t[x]) - t0 <= POS03_HOLD else POS03_T2):
            return x
    return None


def _pos03_ctx(ctx_, picks, days, di):
    day = days[di]
    prev, ps = _prev_hlc(days, di), O.previous_session(days, di)
    ist = _ist_min(day)
    if prev is None or ps is None or not len(day.t) or int(ist[0]) != T(9, 15):
        return                                         # a day whose first print is not at 09:15 is not traded (A)
    sp = np.asarray(ps.spot, float)
    sp = sp[np.isfinite(sp)]
    PH, PL, PC, PO = prev[0], prev[1], prev[2], float(sp[0])   # yesterday's daily candle from its prints, the 15:30 print its close (A)
    if not (PC > PO and PH > PL and PH - PC <= POS03_WICK * (PH - PL)):   # it closed strong: green, close within 10% of its range from the high (34:32, 39:41; A)
        return
    s0 = float(day.spot[0])
    if not (np.isfinite(s0) and s0 > PC):              # NIFTY opens above that close: the gap is in its favour (09:03, 39:41)
        return
    hi, dipped = s0, False                             # the morning's high so far; whether a print has fallen under it (06:50, 34:40)
    for i in range(1, len(day.t)):
        t = int(ist[i])
        if t > POS03_LAST:                             # no entry after 09:30 (A)
            return
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if dipped and s > hi:                          # the first print above the high after the dip: the entry (09:10, 04:10)
            if t >= T(9, 17):
                key = _key(day, _atm(day, i), "C")     # the current weekly ATM call; calls only, the video teaches the upward case (A)
                _atm_leg(ctx_, picks, "POS-03", day, i, 1, _pos03_watch(day, key, i), POS03_RISK_PTS, stop_dist=POS03_STOP)
            return                                     # one trade a day (03:02)
        if s > hi:
            hi = s                                     # a new high with no dip before it only raises the high (A)
        elif s < hi:
            dipped = True


pos03, pos03_x = _place3("POS-03", target_abs=POS03_T2)


# ── PRJ-01 Prajwaltrades01: the ATM call's own 5-minute close above its VWAP, in a NIFTY up-trend; target the hourly resistance, stop the signal candle ──
META_PRJ01 = dict(sid="PRJ-01", name="ATM call's own 5-minute VWAP breakout in a NIFTY up-trend (above its 50 EMA): the first close above its VWAP buys the call; stop the NIFTY candle's low, target the nearest hourly fractal high, else 1:2",
                  chan="Prajwaltrades01", video="AmXKcxrVhFU", tfs=(1,), limits="L3", origin="completed")

PRJ01_WARM = 50                         # at least 50 earlier 5-minute candles for the 50 EMA (A)
PRJ01_MIN_TGT = 10.0                    # the target level at least 10 NIFTY points above the entry (A)


def _prj01_chart(day, key):
    """The option's own 5-minute candles of today from its one-minute mids: (start, close, decision snapshot, session VWAP known at
    that snapshot), VWAP = the running sum of mid x the minute's traded volume over the running volume (A: the recorded volume)."""
    m, v = _mids(day, key), _minute_vol(day, key)
    ok = np.isfinite(m)
    pv, vv = np.cumsum(np.where(ok, m * v, 0.0)), np.cumsum(np.where(ok, v, 0.0))
    _o, _h, _l, c, dec, start = _bars(day.t, m, 5)
    vw = np.array([pv[d] / vv[d] if d >= 0 and vv[d] > 0 else np.nan for d in dec], float)
    return start, c, dec, vw


def _prj01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY's 5-minute chart: the up-trend and the signal candle (07:18; A)
    ist = _ist_min(day)
    if not len(day.t) or int(ist[0]) != T(9, 15) or int((b.off < 0).sum()) < PRJ01_WARM:
        return                                         # a day whose first print is not at 09:15 is not traded (A)
    tr = _trend50(b.c)                                 # his "market is in an up-trend on the 5-minute chart" (05:16; A: above its 50 EMA)
    charts = {}
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy or tr[j] != 1:                    # one position at a time (A); calls only, in an up-trend
            continue
        key = _key(day, _atm(day, d), "C")             # the ATM call at this close (A)
        if key is None:
            continue
        if key not in charts:
            charts[key] = _prj01_chart(day, key)
        st, oc, od, vw = charts[key]
        k = int(np.flatnonzero(st == int(b.start[j]))[0]) if (st == int(b.start[j])).any() else -1
        if k < 1 or not (0 <= od[k] <= d) or not (0 <= od[k - 1] <= d):
            continue
        if not (np.isfinite(vw[k]) and np.isfinite(vw[k - 1])):
            continue
        if not (oc[k] > vw[k] and oc[k - 1] <= vw[k - 1]):   # the first close above its VWAP after a close at or under it (07:18; A: the option's own chart)
            continue
        s_in = float(b.c[j])
        stop = float(b.l[j])                           # the signal candle's low on NIFTY's 5-minute chart (A: no stop is given)
        risk = s_in - stop
        if not risk > 0:
            continue
        highs, _lows = _zone_levels(days, di, 60, d)   # the hourly resistance: the two newest 60-minute fractal highs known now (01:04; A)
        above = [x for x in highs if x - s_in >= PRJ01_MIN_TGT]
        tgt = min(above) if above else s_in + 2 * risk   # the nearest of them above the entry, else 1:2 (04:20; A)
        if last is not None and d == busy + 1 and key == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, 1, stop, tgt)       # else the desk's 15:14 (A)
        k_ = _atm_leg(ctx_, picks, "PRJ-01", day, d, 1, i_out, risk)   # the current weekly ATM call (A)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


prj01, prj01_x = _place2("PRJ-01")


# ── TCI-03 Trading Cafe India: the opening candle's range broken, pulled back to and closed beyond again: buy the option; stop the last 6 candles' end, half at 2R, the rest trailed ──
META_TCI03 = dict(sid="TCI-03", name="Opening range break with pullback: first 5-minute candle's range broken on a close, then a candle back at the edge closing beyond it buys the option; stop the last 6 candles' end, half at 2R, rest trailed",
                  chan="TRADING CAFE INDIA", video="wqBdp6fwwGY", tfs=(1,), limits="L3", origin="completed")

TCI03_LO, TCI03_HI = 100.0, 150.0               # "options in the 100 to 150 range" (01:00)


def _tci03_strike(day, d, side):
    """The strike he prefers (01:00): nearest the money among the current expiry's strikes whose ask is Rs 100-150, in the
    money first on a tie; none: the ATM strike (A)."""
    cp, atm = ("C" if side > 0 else "P"), _atm(day, d)
    if not day.exp or not np.isfinite(atm):
        return None
    c = []
    for k in day.q:
        if k[0] == day.exp[0] and k[2] == cp:
            a = ask(day, k, d)
            if np.isfinite(a) and TCI03_LO <= a <= TCI03_HI:
                c.append((abs(k[1] - atm), 0 if side * (atm - k[1]) > 0 else 1, k))
    return min(c)[2] if c else _key(day, atm, cp)


def _tci03_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    b = _series(days, di, 5, n_prev=2)          # NIFTY 5-minute candles (00:05; A: the 1-minute chart is replaced by 5 minutes)
    if int((b.off < 0).sum()) < 20:
        return
    bars = _closed_today(b)
    if len(bars) < 3 or int(b.start[bars[0][0]]) != T(9, 15):
        return                                  # the first candle must run 09:15-09:20 (A)
    H0, L0 = float(b.h[bars[0][0]]), float(b.l[bars[0][0]])      # the range = an opening 5-minute candle's high and low (13:20; A: the first)
    atr = _atr14(b)
    lvl = {1: H0, -1: L0}
    arm = {1: None, -1: None}                   # the breakout candle's position in bars, per side
    trades, busy, last = 0, -1, None
    for n in range(1, len(bars)):
        j, d = bars[n]
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, at most 3 a day (A)
            break
        c, hit = float(b.c[j]), 0
        for side in (1, -1):
            if arm[side] is not None:
                if side * (c - lvl[side]) <= 0:
                    arm[side] = None            # a close back through the edge cancels the breakout (A)
                elif _touches(float(b.h[j]), float(b.l[j]), lvl[side], side):
                    arm[side], hit = None, side # the pullback to the edge and a close beyond it again: the continuation (13:35; A)
            if arm[side] is None and not hit and side * (c - lvl[side]) > 0 and side * (float(b.c[bars[n - 1][0]]) - lvl[side]) <= 0:
                arm[side] = n                   # a 5-minute close beyond the range: the breakout (A); the candle itself is no retest
        if not hit or d <= busy:                # one position at a time (A)
            continue
        side, s_in = hit, c
        x = [float(b.l[q] if side > 0 else b.h[q]) for q, _d in bars[max(0, n - 5):n + 1]]
        stop = min(x) if side > 0 else max(x)   # the low (high) of the last 6 closed candles, today's: the base of the breakout (10:44; A)
        R = side * (s_in - stop)
        if not R > 0 or not _stop_ok(atr, j, R):        # a stop over 2 ATR is too big: skipped (A: 'quite small', 13:45)
            continue
        key = _tci03_strike(day, d, side)
        a = ask(day, key, d) if key is not None else float("nan")
        if key is None or not np.isfinite(a) or a <= 0 or (key == last and d <= busy + 1):
            continue                            # the desk cannot buy back a contract in the minute its sale fills
        i_tr = _trail1r(day, b, bars, n, side, s_in, stop, R)    # the first stop, then trailed (10:55; A: the plan's trail)
        i_half = _first(day, d, i_tr if i_tr is not None else len(day.t) - 1, lambda x: side * (x - s_in) >= 2 * R)
        # ^ part booked at 2R (08:50; A: the plan's 1:2; half, as the desk's engine books); the rest's stop then moves to cost
        _leg(ctx_, picks, "TCI-03", day, key, day.t[d], None if i_tr is None else day.t[i_tr], frac=0.5,
             risk_frac=min(max(0.5 * R / a, MIN_RISK_FRAC), 1.0), **({} if i_half is None else {"t_half": int(day.t[i_half])}))
        trades += 1
        busy, last = (i_tr if i_tr is not None else len(day.t)), key


tci03, tci03_x = _place2("TCI-03")


# ── TDR-01 Trading Direction: 5-minute low sweep, a big green candle breaking the last fractal high, the pullback hammer's high bought ─
META_TDR01 = dict(sid="TDR-01", name="NIFTY 5 minutes: a sweep of the last fractal low, then a big green candle closing above the last fractal high, then a "
                  "hammer at the pullback; the first print above the hammer's high buys the ATM call (mirror: puts); stop the hammer's low, target 2R",
                  chan="Trading Direction", video="SAvakD1MRhw", tfs=(1,), limits="L3", origin="completed")


def _tdr01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=6)                 # 5-minute candles, history from earlier sessions for the fractals (A: the plan's timeframe)
    if int((b.off < 0).sum()) < 30:
        return
    bars, ist = _closed_today(b), _ist_min(day)
    if not bars or int(ist[0]) != T(9, 15):            # a day whose first print is not at 09:15 is not traded (A)
        return
    atr = _atr14(b)
    big = _big(b.o, b.h, b.l, b.c)                     # the "elephant" candle (01:13; A: the plan's big-candle default)
    shape = {1: _hammer(b.o, b.h, b.l, b.c), -1: _star(b.o, b.h, b.l, b.c)}     # the small hammer (02:40; A: standard shapes; put: shooting star)
    st = {1: None, -1: None}                           # each side's live setup (A: one setup per side at a time)
    trades, busy, last, n = 0, -1, None, -1
    for i in range(bars[0][1], len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # first closed candle to 15:00, 3 trades a day (A)
            break
        while n + 1 < len(bars) and bars[n + 1][1] <= i:
            n += 1
            j, dd = bars[n]
            for sd in (1, -1):
                s = st[sd]
                if s is None:                          # 1: a sweep of the last fractal low (high for a put) (01:26-02:05; A: _swept)
                    fl = _frac_list(b, j - 1, sd < 0)[:1]
                    ob = _frac_list(b, j - 1, sd > 0)[:1]
                    if fl and ob and _swept(b, j, fl[0][1], sd):
                        st[sd] = dict(stage=1, ext=float(b.l[j] if sd > 0 else b.h[j]), brk=ob[0][1])
                    continue
                c = float(b.c[j])
                if s["stage"] == 1:
                    if sd * (c - s["ext"]) < 0:        # a close beyond the sweep candle's extreme cancels the setup (A)
                        st[sd] = None
                    elif sd * (c - float(b.o[j])) > 0 and big[j] and sd * (c - s["brk"]) > 0:
                        s["stage"] = 2                 # the big candle closes beyond the last fractal high: change of character (01:13; A)
                elif s["stage"] == 2:
                    if sd * (c - s["ext"]) < 0:
                        st[sd] = None
                    elif shape[sd][j] and sd * ((b.l[j] if sd > 0 else b.h[j]) - s["ext"]) > 0:
                        s.update(stage=3, jh=j, armed=dd,   # the hammer at the pullback, its low above the sweep's low (02:40; A)
                                 trig=float(b.h[j] if sd > 0 else b.l[j]), stopl=float(b.l[j] if sd > 0 else b.h[j]))
                else:
                    if sd * (c - s["ext"]) < 0 or sd * (c - s["stopl"]) < 0:   # cancelled by a close beyond the sweep's or the hammer's low (A)
                        st[sd] = None
        sp = float(day.spot[i])
        if not np.isfinite(sp):
            continue
        for sd in (1, -1):
            s = st[sd]
            if s is None or s["stage"] != 3 or s["armed"] >= i or sd * (sp - s["trig"]) <= 0:
                continue
            st[sd] = None                              # the setup is used up by its first print beyond the hammer, trade or not (A)
            stop = s["stopl"]
            R = sd * (sp - stop)                       # the stop at the hammer (02:55)
            if not R > 0 or not _stop_ok(atr, s["jh"], R):   # "no stop, no entry" (11:44); stop over 2 x ATR is too big (A)
                continue
            if i <= busy:                              # one position at a time (A)
                continue
            if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if sd > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            tgt = sp + 2 * sd * R                      # (A) 1:2 target
            start_e = T(9, 15) + ((int(ist[i]) - T(9, 15)) // 5) * 5
            cur, i_from, i_out = stop, i, None
            for jj, d2 in bars[n + 1:]:
                if d2 <= i:
                    continue
                i_out = _first(day, i_from, d2, lambda x, c0=cur: sd * (x - c0) <= 0 or sd * (x - tgt) >= 0)
                if i_out is not None:
                    break
                for q, v in _frac_list(b, jj, sd < 0):   # trail to each fractal low (high) formed after the entry (04:17; A)
                    if int(b.off[q]) == 0 and int(b.start[q]) > start_e:
                        cur = max(cur, v) if sd > 0 else min(cur, v)
                i_from = d2
            if i_out is None:
                i_out = _first(day, i_from, len(day.t) - 1, lambda x, c0=cur: sd * (x - c0) <= 0 or sd * (x - tgt) >= 0)
            k = _atm_leg(ctx_, picks, "TDR-01", day, i, sd, i_out, R)    # the current weekly ATM call / put (A)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


tdr01, tdr01_x = _place2("TDR-01")


# ── TME-01 TradeMaster Edutech: a 5-minute close beyond a 15-minute fractal level, then a retest candle of the right colour at the close ─
META_TME01 = dict(sid="TME-01", name="NIFTY 5 minutes, levels = 15-minute fractal highs / lows: after a close beyond one, the first candle within 12 candles that "
                  "returns to it and closes back beyond it, green (red), buys the ATM call (put); stop under the zone or the candle, target the next level",
                  chan="TradeMaster Edutech", video="OcQQWRV7pyw", tfs=(1,), limits="L3", origin="completed")

TME01_WAIT = 12                         # the retest within 12 candles, an hour (14:49; A: the top of his "10 to 25 minutes ... an hour")


def _tme01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # 5-minute candles, his entry chart (11:52, 12:34; A)
    bars, ist = _closed_today(b), _ist_min(day)
    prev = _prev_hlc(days, di)
    if not bars or int(ist[0]) != T(9, 15) or prev is None:
        return
    orb = _orb(day, 15)                                # the 09:15-09:30 range, known from its close (A: a target level, the plan's default)
    live, used = [], set()                             # live breakouts (level, side, position); levels already broken today (A)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # first closed candle to 15:00, 3 trades a day (A)
            break
        c, h, l, o = float(b.c[j]), float(b.h[j]), float(b.l[j]), float(b.o[j])
        s = float(day.spot[d])
        highs, lows = _zone_levels(days, di, 15, d)    # the 15-minute chart's two newest fractal highs and lows (11:52; A: the plan's levels)
        for x in list(live):                           # retests of earlier breakouts, in the order they broke
            lvl, side, n0 = x
            if n - n0 > TME01_WAIT or side * (c - lvl) <= 0:   # not within an hour (A); a close back through the level cancels it (A)
                live.remove(x)
                continue
            if not (_touches(h, l, lvl, side) and side * (c - o) > 0):   # back at the level, a green (red) candle closing beyond it (13:46)
                continue
            live.remove(x)
            if not np.isfinite(s) or d <= busy:        # one position at a time; that retest is used up (A)
                continue
            stop = min(lvl * (1 - TOL), l) if side > 0 else max(lvl * (1 + TOL), h)   # just under the zone, or the candle if further (14:33; A)
            risk = side * (s - stop)
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            cand = list(highs) + list(lows) + [prev[0], prev[1]]    # the next level: 15-minute fractals, the previous day's high / low, (A)
            if orb is not None and orb[2] <= d:        # and the opening range once it is known (A)
                cand += [orb[0], orb[1]]
            beyond = [v for v in cand if side * (v - s) > 0]
            nxt = (min(beyond) if side > 0 else max(beyond)) if beyond else None
            tgt = nxt if nxt is not None and side * (nxt - s) >= risk else s + 2 * side * risk   # at least 1:1, else 1:2 (07:09; A)
            i_out = _spot_exit(day, d, side, stop, tgt)
            k = _atm_leg(ctx_, picks, "TME-01", day, d, side, i_out, risk)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
        if trades >= 3:
            break
        if n >= 1:                                     # a close beyond a level that the previous close was still on the near side of (A)
            pc = float(b.c[bars[n - 1][0]])
            for lvl in highs:
                if pc <= lvl < c and ("H", round(lvl, 2)) not in used:
                    used.add(("H", round(lvl, 2)))
                    live.append((lvl, 1, n))
            for lvl in lows:
                if c < lvl <= pc and ("L", round(lvl, 2)) not in used:
                    used.add(("L", round(lvl, 2)))
                    live.append((lvl, -1, n))


tme01, tme01_x = _place2("TME-01")


# ── TNC-01 Techno Charts: the weekly ATM call's and put's own 09:17-09:35 premium high; the first mid above it buys that leg; stop 25 points, trailed 25 for every 25 gained ──
META_TNC01 = dict(sid="TNC-01", name="Weekly ATM call and put, each on its own 9:17-9:35 premium range: from 9:35 the first mid above its high buys it; stop 25 premium points, trailed 25 for every 25 gained; out 15:15; each leg once",
                  chan="Techno Charts", video="cxYZF69n280", tfs=(1,), limits="L3", origin="completed")

TNC01_STOP, TNC01_STEP = 25.0, 25.0             # "stop loss 25 points and trailing stop loss 25 points" (01:00); at +100 the stop is at +75 (01:30)


def _tnc01_next(ist, m, d):
    """The minute an order decided at snapshot d fills: the contract's next quote in a later minute (None: none yet)."""
    return next((y for y in range(d + 1, len(m)) if np.isfinite(m[y]) and int(ist[y]) > int(ist[d])), None)


def _tnc01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist, i0 = _ist_min(day), _idx(day, T(9, 17))        # the range starts at 09:17 (00:45); the ATM strike of that print, for the day (A)
    if i0 < 0:
        return
    for cp in "CP":                                     # the call and the put each have their own range (00:38, 00:53)
        key = _key(day, _atm(day, i0), cp)              # this week's expiry, expiry day included (A: the strike is unreadable, the plan's ATM)
        if key is None:
            continue
        m = _mids(day, key)
        rng = m[(ist >= T(9, 17)) & (ist < T(9, 35)) & np.isfinite(m)]    # 09:17 to 09:35: its mids up to 09:34 (00:45; A)
        if not len(rng):
            continue
        hi = float(rng.max())
        d = next((i for i in range(len(day.t)) if T(9, 35) <= int(ist[i]) < B2_LAST_ENTRY and np.isfinite(m[i]) and m[i] > hi), None)
        if d is None:                                   # the first break only: each leg once (A)
            continue
        x = _tnc01_next(ist, m, d)
        if x is None:
            continue
        E = float(ask(day, key, x))                     # the price paid
        best, y = E, None
        for q in range(x, len(m)):                      # the stop is tested against the one set by the prints before it (A)
            if not np.isfinite(m[q]):
                continue
            stop = E + TNC01_STEP * (max(int(np.floor((best - E) / TNC01_STEP + 1e-9)), 0) - 1)   # 25 under; +25 gained: cost; +100: +75
            if m[q] <= stop:
                y = q
                break
            best = max(best, float(m[q]))
        _leg(ctx_, picks, "TNC-01", day, key, day.t[d], None if y is None else day.t[y], frac=0.95,
             risk_frac=min(max(TNC01_STOP / float(m[d]), MIN_RISK_FRAC), 0.95))      # sized on the 25-point stop; no target; else 15:14 (A)


tnc01, tnc01_x = _place2("TNC-01")


# ── TPL-01 Traders Paradise Live: a touch of a 15-minute fractal level and the cross back over it on the 1-minute prints ─────────
META_TPL01 = dict(sid="TPL-01", name="NIFTY 1 minute, levels = the 15-minute chart's two newest fractal highs and lows: a print at a support (resistance) "
                  "and the next print back above (below) it buys the ATM call (put); stop 5 points, target the next level if 10+ points away",
                  chan="Traders Paradise Live", video="BxaxP9q67bI", tfs=(1,), limits="L3", origin="completed")

TPL01_STOP = 5.0                        # the stop: 5 index points (15:09; the first value he gives)
TPL01_ROOM = 10.0                       # the next level must be at least 10 points away (10:57)
TPL01_GONE = 0.001                      # a print this far (0.1%) through the level is a break, not a bounce: the setup is cancelled (A)


def _tpl01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    if not len(day.t) or int(ist[0]) != T(9, 15):      # a day whose first print is not at 09:15 is not traded (A)
        return
    armed, dead = set(), set()                         # levels touched and waiting for the cross; levels used or cancelled today (A)
    trades, busy, last, prev = 0, -1, None, float("nan")
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:
            break
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        p, prev = prev, s
        if int(ist[i]) < T(9, 20):                     # entries from 09:20 (A: the plan's window for this method)
            continue
        highs, lows = _zone_levels(days, di, 15, i)    # the 15-minute chart's two newest fractal highs and lows (03:10; A: the plan's levels)
        for side, levels in ((1, lows), (-1, highs)):
            for lvl in levels:
                key = (side, round(lvl, 2))
                if key in dead:
                    continue
                if key in armed:
                    if side * (s - lvl * (1 - side * TPL01_GONE)) < 0:   # through the level by 0.1% before the cross: no bounce (A)
                        armed.discard(key)
                        dead.add(key)
                    elif side * (s - lvl) > 0:         # the print back across the level: the confirmation (06:34, 06:44; A)
                        armed.discard(key)
                        dead.add(key)                  # one trade per level a day (A)
                        if i <= busy or trades >= 3:
                            continue
                        nxt = [v for v in list(highs) + list(lows) if side * (v - s) > 0]   # the next level on the profit side (04:47; A)
                        tgt = (min(nxt) if side > 0 else max(nxt)) if nxt else None
                        if tgt is None or abs(tgt - s) < TPL01_ROOM:      # only when it is at least 10 points away (10:57)
                            continue
                        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
                            continue                   # the desk cannot buy back a contract in the minute its sale fills
                        i_out = _spot_exit(day, i, side, s - side * TPL01_STOP, tgt)   # 5 points below (above) the entry print (15:09)
                        k = _atm_leg(ctx_, picks, "TPL-01", day, i, side, i_out, TPL01_STOP)
                        if k is None:
                            continue
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
                elif np.isfinite(p) and side * (p - lvl) > 0 and side * (s - lvl * (1 + side * TOL)) <= 0:
                    if side * (s - lvl * (1 - side * TPL01_GONE)) < 0:   # a touch (08:02): a print at the level or within 0.05% of it, the
                        dead.add(key)                  # print before it on the near side (A); one already through by 0.1% is a break
                    else:
                        armed.add(key)


tpl01, tpl01_x = _place2("TPL-01")


# ── TTA-01 Trading Tamil: a red spinning top at a resistance line / zone on 5 minutes, a print under its low buys the put, 20 points ─
META_TTA01 = dict(sid="TTA-01", name="NIFTY 5 minutes: a red spinning top whose high is at the line through the last two fractal highs, or at the previous day's "
                  "high or the 9:15-9:30 high; a print under its low within 3 candles buys the ATM put (mirror: calls); stop its high, target 20 points, 1 trade a day",
                  chan="Trading Tamil", video="ltpoMxAY88s", tfs=(1,), limits="L3", origin="completed")

TTA01_POINTS = 20.0                     # "20 points or 15 points" (00:43; A: the first value)
TTA01_WAIT = 3                          # the break must come within 3 candles of the spinning top (A: a freshness limit)


def _tta01_top(o, h, l, c):
    """A spinning top (A, ours: the plan has no definition): body at most a third of the candle's range and both wicks longer than the body."""
    o, h, l, c = (np.asarray(x, float) for x in (o, h, l, c))
    b, r = _body(o, c), _rng(o, h, l, c)
    return (b <= r / 3.0) & ((h - np.maximum(o, c)) > b) & ((np.minimum(o, c) - l) > b)


def _tta01_line(b, j, hi):
    """The line through the last two 5-bar fractal highs (lows) confirmed before candle j (today or the previous session), its value at j,
    or NaN. The two fractal candles are its touches (A)."""
    fr = _frac_list(b, j - 1, hi)[:2]
    if len(fr) < 2:
        return float("nan")
    (q2, p2), (q1, p1) = fr
    if int(b.off[q1]) < -1:
        return float("nan")
    return p2 + (p2 - p1) / (q2 - q1) * (j - q2)


def _tta01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=6)                 # his 5-minute chart (01:23; A: fractals warm up on earlier sessions)
    if int((b.off < 0).sum()) < 30:
        return
    bars, ist = _closed_today(b), _ist_min(day)
    prev, orb = _prev_hlc(days, di), _orb(day, 15)
    if not bars or prev is None or orb is None or int(ist[0]) != T(9, 15):
        return
    top = _tta01_top(b.o, b.h, b.l, b.c)
    best = None                                        # the earliest entry of all setups: one trade a day (05:35; A: the first value)
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY:
            break
        if not top[j] or d < orb[2]:                   # the 9:15-9:30 range must be known (A)
            continue
        o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
        for side in (-1, 1):                           # -1: red top at a resistance (the put he shows); +1: the mirror (A)
            if side * (c - o) <= 0:                    # red for the put, green for the call (01:23)
                continue
            ext = h if side < 0 else l                 # the top's end that touches the line
            lvls = [prev[0] if side < 0 else prev[1], orb[0] if side < 0 else orb[1]]   # previous day's and 9:15-9:30 high (low) (A: the plan's zones)
            line = _tta01_line(b, j, side < 0)         # a line through the last two fractal highs (lows) (01:23; A)
            if np.isfinite(line):
                lvls.append(line)
            if not any(abs(ext - v) <= TOL * v for v in lvls):   # "touches the line": within 0.05% of it (A)
                continue
            trig = l if side < 0 else h                # a break of the top's low (02:06); the mirror its high
            last_d = bars[n + TTA01_WAIT][1] if n + TTA01_WAIT < len(bars) else len(day.t) - 1
            for i in range(d + 1, last_d + 1):
                s = float(day.spot[i])
                if int(ist[i]) >= B2_LAST_ENTRY:
                    break
                if np.isfinite(s) and int(ist[i]) >= T(9, 30) and side * (s - trig) > 0:
                    if best is None or i < best[0]:
                        best = (i, side, s, h if side < 0 else l)
                    break
    if best is None:
        return
    i, side, s, stop = best
    risk = abs(stop - s)
    if not risk > 0:
        return
    i_out = _spot_exit(day, i, side, stop, s + side * TTA01_POINTS)   # stop at the top's high; 20 points (02:06, 00:43)
    _atm_leg(ctx_, picks, "TTA-01", day, i, side, i_out, risk)        # the current weekly ATM put (call) (A)


tta01, tta01_x = _place2("TTA-01")


# ── TWJ-01 Trade With Jitesh: Camarilla H3 / L3 reversals and H4 / L4 breakouts that sit on a CPR line or the previous day's levels, 5 minutes ─
META_TWJ01 = dict(sid="TWJ-01", name="NIFTY 5 minutes, daily Camarilla + CPR: a green (red) candle touching L3 (H3) and closing back beyond it where L3 (H3) is within 0.05% "
                  "of a CPR line, or closing beyond H4 (L4) near the previous high / R1 (low / S1); stop the candle's other end, target 2R",
                  chan="Trade With Jitesh", video="-J0jxkNZkBs", tfs=(1,), limits="L3", origin="completed")


def _twj01_near(a, b):
    """'At the same place' (04:40: 'a little around each other, not much difference'): within 0.05% of the second level (A: the plan's near)."""
    return abs(float(a) - float(b)) <= TOL * float(b)


def _twj01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    b = _series(days, di, 5, n_prev=0)                 # his 5-minute chart with the daily levels (14:40; A)
    bars, ist = _closed_today(b), _ist_min(day)
    if prev is None or not bars or int(ist[0]) != T(9, 15):
        return
    H, L, C = prev
    cam, cl = _camarilla(H, L, C), _classic(H, L, C)  # the standard Camarilla and floor pivots of the previous session (00:42; A)
    P, bc, tc = _cpr(H, L, C)
    H3, H4, L3, L4 = cam["R3"], cam["R4"], cam["S3"], cam["S4"]
    cpr = (P, bc, tc)
    ok = {"a": any(_twj01_near(L3, x) for x in cpr),    # L3 / H3 at a CPR line (05:40), H4 at the previous high or R1 (04:20), L4 at the previous
          "b": any(_twj01_near(H3, x) for x in cpr),    # low or S1 (05:00), each within 0.05% (A)
          "c": _twj01_near(H4, H) or _twj01_near(H4, cl["R1"]),
          "d": _twj01_near(L4, L) or _twj01_near(L4, cl["S1"])}
    done, trades, busy, last = set(), 0, -1, None      # each setup once a day (A)
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries from 09:30 to 15:00, 3 trades a day (A)
            break
        if int(ist[d]) < T(9, 30) or n < 1 or d <= busy:   # one position at a time (A)
            continue
        o, h, l, c, pc = (float(x) for x in (b.o[j], b.h[j], b.l[j], b.c[j], b.c[j - 1]))
        sig = None
        if "a" not in done and ok["a"] and c > o and _touches(h, l, L3, 1) and c > L3:       # green candle at L3 closing above it: reversal up (14:35)
            sig = ("a", 1)
        elif "b" not in done and ok["b"] and c < o and _touches(h, l, H3, -1) and c < H3:    # red candle at H3 closing below it: reversal down (05:35)
            sig = ("b", -1)
        elif "c" not in done and ok["c"] and c > o and c > H4 and pc <= H4:                  # green candle closing above H4: break-out (02:30)
            sig = ("c", 1)
        elif "d" not in done and ok["d"] and c < o and c < L4 and pc >= L4:                  # red candle closing below L4: break-down (05:05)
            sig = ("d", -1)
        if sig is None:
            continue
        done.add(sig[0])
        side = sig[1]
        s = float(day.spot[d])
        stop = l if side > 0 else h                    # the signal candle's other end (12:45 'a small stop'; A: the plan's default)
        risk = side * (s - stop) if np.isfinite(s) else 0.0
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s + 2 * side * risk)    # twice the stop distance (A); else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "TWJ-01", day, d, side, i_out, risk)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


twj01, twj01_x = _place2("TWJ-01")


# ── UPS-01 Upsurge Club: two stop hunts of a level, then a print beyond the important high (low) buys the call (put); half at 1R, rest trailed ─
META_UPS01 = dict(sid="UPS-01", name="NIFTY 1 minute: two stop hunts of the previous-day or opening-range level, then a print over the important high buys the call (mirror puts); stop 3 points past; half at 1R, trail, rest at the drop's start",
                  chan="Upsurge Club", video="ygk0xsV8pSc", tfs=(1,), limits="L3", origin="completed")

UPS01_PAD = 3.0                         # the stop "a small distance" from the drives' extreme: 3 NIFTY points (14:50, 18:03; A: ours)
UPS01_BACK = 3                          # a push counts as a hunt when price is back inside within 3 minutes (13:05; A: the plan's fake-out)


def _ups01_exit(day, i, side, s_in, stop0, R, tgt):
    """The rest of the trade from the entry at snapshot i: (snapshot the half is booked at 1R or None, snapshot of the final exit or None).
    The first stop stays until the first print 1R beyond the entry; then the stop moves to the entry and trails the best print less 1R,
    never back (15:22-18:23; A: the plan's trail on a 1-minute chart, where a close is the minute's print). Each print is tested against
    the stop set by the prints before it."""
    stop, best, half = float(stop0), float(s_in), None
    for k in range(i + 1, len(day.t)):
        s = float(day.spot[k])
        if not np.isfinite(s):
            continue
        if side * (s - stop) <= 0 or side * (s - tgt) >= 0:
            return half, k
        best = max(best, s) if side > 0 else min(best, s)
        if half is None and side * (s - s_in) >= R:
            half = k
        if half is not None:
            lvl = max(s_in, best - R) if side > 0 else min(s_in, best + R)
            stop = max(stop, lvl) if side > 0 else min(stop, lvl)
    return half, None


def _ups01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 1, n_prev=0)                 # the 1-minute chart: each minute's print is its candle (03:10; A: the recorder)
    bars, ist = _closed_today(b), _ist_min(day)
    prev, orb = _prev_hlc(days, di), _orb(day, 15)
    if not bars or prev is None or orb is None or int(ist[0]) != T(9, 15):
        return
    st = {(sd, nm): dict(dip=None, drives=[], dead=False) for sd in (1, -1) for nm in ("PD", "OR")}
    lv = {(1, "PD"): prev[1], (-1, "PD"): prev[0], (1, "OR"): orb[1], (-1, "OR"): orb[0]}   # support: the previous low / 9:15-9:30 low (12:42; A)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:
            break
        x = float(b.c[j])
        px = float(b.c[bars[n - 1][0]]) if n else float("nan")
        for key, s in st.items():
            sd, nm = key
            if s["dead"] or (nm == "OR" and d < orb[2]):
                continue
            lvl = lv[key]
            if s["dip"] is not None:                   # a push through the level: back inside within 3 minutes is a hunt, a "drive" (13:05)
                n0, ext, jx = s["dip"]
                if n - n0 > UPS01_BACK:
                    s["dip"] = None
                else:
                    if sd * (x - ext) < 0:
                        ext, jx = x, j
                        s["dip"] = (n0, ext, jx)
                    if sd * (x - lvl) > 0:
                        s["drives"].append((ext, jx))
                        s["dip"] = None
            if s["dip"] is None and n and sd * (x - lvl) < 0 and sd * (px - lvl) >= 0 and abs(px - lvl) <= TOL * lvl:
                s["dip"] = (n, x, j)                   # a fresh close through a level the print before was near (within 0.05%) (A)
            if len(s["drives"]) < 2 or d <= busy:      # two hunts at least (13:05); one position at a time (A)
                continue
            if int(ist[d]) < T(9, 30):                 # entries from 09:30 (A)
                continue
            ext = min(e for e, _ in s["drives"]) if sd > 0 else max(e for e, _ in s["drives"])
            stop = ext - sd * UPS01_PAD                # under the low of the hunts, a small distance away (14:50, 18:03)
            if sd * (x - stop) <= 0:                   # a print at or through the stop level before the entry cancels the setup (A)
                s["dead"] = True
                continue
            fr = [(q, p) for q, p in _frac_list(b, j, sd > 0) if int(b.off[q]) == 0]   # today's confirmed 5-bar fractals of the print chart (A)
            jl, j1 = s["drives"][-1][1], s["drives"][0][1]
            imp = next(((q, p) for q, p in fr if q < jl), None)    # the important high (low): the newest fractal before the last drive (13:15; A)
            if imp is None or sd * (x - imp[1]) <= 0:  # a print beyond it, the structure shift (13:15, 15:41)
                continue
            s["dead"] = True                           # one trade per level a day (A)
            R = sd * (x - stop)
            if not R > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if sd > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            q0 = next((q for q, p in fr if q < j1), None)       # where the drop began: the extreme from the fractal before the first drive (15:29; A)
            seg_a = q0 if q0 is not None else int(np.argmax(b.off == 0))
            seg = np.asarray(b.h if sd > 0 else b.l, float)[seg_a:j1 + 1]
            g = float(seg.max() if sd > 0 else seg.min())
            tgt = max(g, x + 2 * R) if sd > 0 else min(g, x - 2 * R)   # never closer than 1:2 (A: the missing-target default)
            i_half, i_out = _ups01_exit(day, d, sd, x, stop, R, tgt)    # half at 1:1 (15:22), then the stop to entry and trailed (18:23)
            k = _atm_leg(ctx_, picks, "UPS-01", day, d, sd, i_out, R, i_half=i_half)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


ups01, ups01_x = _place2("UPS-01")


# ═══ the set's context functions and records (iv_opt.context_fns and iv_strategies read these) ══════════════════
CTX_FN = {
    "ANG-02": _ang02_ctx,
    "ANG-03": _ang03_ctx,
    "ANG-07": _ang07_ctx,
    "BJJ-01": _bjj01_ctx,
    "BOB-01": _bob01_ctx,
    "CSP-05": _csp05_ctx,
    "DEV-01": _dev01_ctx,
    "DEV-02": _dev02_ctx,
    "DHV-01": _dhv01_ctx,
    "E2C-01": _e2c01_ctx,
    "KML-01": _kml01_ctx,
    "KML-02": _kml02_ctx,
    "LMN-03": _lmn03_ctx,
    "LWM-02": _lwm02_ctx,
    "LWM-03": _lwm03_ctx,
    "MMR-02": _mmr02_ctx,
    "MTJ-01": _mtj01_ctx,
    "P2D-01": _p2d01_ctx,
    "POS-02": _pos02_ctx,
    "POS-03": _pos03_ctx,
    "PRJ-01": _prj01_ctx,
    "TCI-03": _tci03_ctx,
    "TDR-01": _tdr01_ctx,
    "TME-01": _tme01_ctx,
    "TNC-01": _tnc01_ctx,
    "TPL-01": _tpl01_ctx,
    "TTA-01": _tta01_ctx,
    "TWJ-01": _twj01_ctx,
    "UPS-01": _ups01_ctx,
}
SET_META = [META_ANG02, META_ANG03, META_ANG07, META_BJJ01, META_BOB01, META_CSP05, META_DEV01, META_DEV02,
            META_DHV01, META_E2C01, META_KML01, META_KML02, META_LMN03, META_LWM02, META_LWM03, META_MMR02,
            META_MTJ01, META_P2D01, META_POS02, META_POS03, META_PRJ01, META_TCI03, META_TDR01, META_TME01,
            META_TNC01, META_TPL01, META_TTA01, META_TWJ01, META_UPS01]
SIDS = tuple(m["sid"] for m in SET_META)
