"""Index option buying, Version 2, set 06 of the 20-set plan (13 Dec 2026): new searched YouTube videos no study had read yet, coded on the recorded NIFTY
option chain exactly as batches 2-3 and the earlier sets: index-chart rules decided minute by minute on the recorder's
own NIFTY prints with the candles known closed at that minute; every order decided at minute t fills at the next recorded
minute, buys at the ask, sales at the bid. Rules are in iv_spec_s06.json (E = stated in the video, I = inferred, A =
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

SET_ID = "S06"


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


# ── AAD-01 AI and Algos by Dhan: first 30-minute range breakout (09:15 to the 09:30 candle), scan from 09:35, close beyond it, stop the breakout candle's other end, 1:2, one trade a day ──
META_AAD01 = dict(sid="AAD-01", name="First 30-minute range breakout (09:15 candle to the 09:30 candle), scan from 09:35: a close beyond it buys the ATM call (put); stop the breakout candle's low (high); target 1:2; one trade a day; out 15:15",
                  chan="AI and Algos by Dhan", video="y3oRQ62jC2A", tfs=(1,), limits="L3", origin="moved+completed")


def _aad01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=0)                 # the 5-minute chart (A: the plan's default timeframe), today only
    bars = _closed_today(b)
    if len(bars) < 4:
        return
    first4 = [j for j, _d in bars[:4]]
    if [int(b.start[j]) for j in first4] != [T(9, 15), T(9, 20), T(9, 25), T(9, 30)]:
        return                                         # the range is the candles 09:15, 09:20, 09:25 and 09:30 (04:06): a day missing one is not traded (A)
    H = float(max(b.h[j] for j in first4))             # the first 30 minutes' range, the 09:30 candle included (04:06)
    L = float(min(b.l[j] for j in first4))
    ist = _ist_min(day)
    for j, d in bars[4:]:                              # the scan starts from 09:35 (04:41): the first candle that starts then closes at 09:40
        if int(ist[d]) >= B2_LAST_ENTRY:               # entries to 15:00 (A)
            return
        c = float(b.c[j])                              # entry at the close of the breakout candle (02:51)
        side = 1 if c > H else -1 if c < L else 0      # a close above the range high: call; below the range low: put (02:51, 06:58)
        if not side:
            continue
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the stop: the breakout candle's low (high for a put) (02:57)
        risk = side * (c - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            return
        tgt = c + side * 2.0 * risk                    # target 1:2 (02:57)
        i_out = _spot_exit(day, d, side, stop, tgt)    # a NIFTY print at the stop or the target; else the desk's 15:14 (06:40; A)
        _atm_leg(ctx_, picks, "AAD-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        return                                         # one trade a day (04:50)


aad01, aad01_x = _place2("AAD-01")


# ── ADC-01 Anurag Dwivedi: down trend + positive previous close + green (red) first candle, then a swing-low (high) trap candle on NIFTY 5 minutes buys the ATM call (put) at its close ──
META_ADC01 = dict(sid="ADC-01", name="Down trend + positive previous close + green first 5-minute candle opening above that close: a swing-low trap candle (breaks and closes back inside) buys the ATM call at its close; stop its low, 1:2 (red first candle: put at a swing-high trap)",
                  chan="Anurag Dwivedi Classes( IIT MBA Finance )", video="cmJg0kTeZ-4", tfs=(1,), limits="L3", origin="moved+completed")


def _adc01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # the previous session's high, low and close (A: levels and the close)
    if prev is None:
        return
    ps = O.previous_session(days, di)
    sp = np.asarray(ps.spot, float)
    i15 = _idx(ps, T(15, 0))
    if i15 < 0 or not np.isfinite(sp[i15]):
        return
    if not prev[2] > float(sp[i15]):                   # the previous day closed positive: its last print above its 15:00 print (09:53; A)
        return
    h60 = _series(days, di, 60, n_prev=6)              # the bigger trend: 60-minute closes of the earlier sessions (07:05; A: EMA 20)
    cp = np.asarray(h60.c, float)[h60.off < 0]
    if len(cp) < 25:
        return
    if not cp[-1] < float(I.ema(cp, 20)[-1]):          # last closed 60-minute close below its EMA 20: trend down (A)
        return
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A: the plan's default and his first 5-minute candle)
    bars = _closed_today(b)
    if not bars or int(b.start[bars[0][0]]) != T(9, 15):
        return
    j0 = bars[0][0]
    fo, fh, fl, fc = (float(x[j0]) for x in (b.o, b.h, b.l, b.c))
    if not abs(fc - fo) >= 0.6 * (fh - fl) or fh <= fl or fc == fo:   # a body-sized first candle (08:09; A: body >= 60% of its range)
        return
    side = 1 if fc > fo else -1                        # green first candle: calls at swing lows (09:43); red: puts at swing highs (10:59)
    if side > 0 and not fo > prev[2]:                  # the green candle opened positive too: above the previous close (08:11, 11:40)
        return
    ist = _ist_min(day)
    pd_lvl = prev[1] if side > 0 else prev[0]          # the previous day's low (high) is a swing level too (12:01)
    used = set()                                       # each swing level is traded once (A)
    trades, busy, last = 0, -1, None
    for j, d in bars[1:]:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 a day (A)
            break
        lv = [("pd", pd_lvl)] + [(q, v) for q, v in _frac_list(b, j - 1, side < 0)]   # fractals confirmed BEFORE this candle (A: today and the previous session)
        hit = [k for k, v in lv if k not in used
               and side * (float(b.c[j]) - v) > 0                                  # closes back inside: above the low (below the high) (10:23, 12:23)
               and side * (v - float(b.l[j] if side > 0 else b.h[j])) >= v * TOL]  # after trading at least 0.05% beyond it (A)
        if not hit:
            continue
        used.update(hit)                               # the level is used up, even when a position is open (A)
        if d <= busy:
            continue
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the trap candle's low (high) (12:23)
        s_in = float(b.c[j])                           # the entry at that candle's close (A)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # a NIFTY print at the stop or the 1:2 target sells (A); else 15:14
        k = _atm_leg(ctx_, picks, "ADC-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


adc01, adc01_x = _place2("ADC-01")


# ── ATN-02 AlgoTRONN: RSI (14) on NIFTY 5 minutes closing back above 35 buys the ATM call, back below 65 the ATM put, stop the last 2 candles, 1:2 ──
META_ATN02 = dict(sid="ATN-02", name="RSI (14) on NIFTY 5 minutes: a close back above 35 buys the ATM call, a close back below 65 the ATM put, at the candle's close; stop the last 2 candles' low (high), 1:2; 09:20-15:00",
                  chan="AlgoTRONN", video="jvAgJC3h2e4", tfs=(1,), limits="FREE", origin="creator")

ATN02_LO, ATN02_HI = 35.0, 65.0          # the bands (00:47)
ATN02_WARM = 30                          # at least 30 earlier 5-minute candles before the day for the RSI (A)


def _atn02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5-minute candles (00:06); three earlier sessions warm the RSI (A)
    if int((b.off < 0).sum()) < ATN02_WARM:
        return
    r = np.asarray(I.rsi(np.asarray(b.c, float), 14), float)   # RSI 14 (00:47), read on closed candles only
    ist = _ist_min(day)
    j_day = int(np.flatnonzero(b.off == 0)[0]) if (b.off == 0).any() else len(b.c)
    busy, last, last_stop = -1, None, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY:               # closes from 09:20 (02:55) to 15:00 (06:47); no cap on the count (21:47)
            break
        if d <= busy or j < 1 or not (np.isfinite(r[j]) and np.isfinite(r[j - 1])):   # one position at a time (21:47)
            continue
        up = r[j - 1] < ATN02_LO and r[j] > ATN02_LO   # crosses and closes above 35: the call (00:39)
        dn = r[j - 1] > ATN02_HI and r[j] < ATN02_HI   # crosses and closes below 65: the put (02:43)
        side = 1 if up else -1 if dn else 0
        if not side:
            continue
        s_in = float(b.c[j])                           # entry at the candle's close (01:53)
        j0 = max(j_day, j - 1)                         # the last two candles, this one included (00:43; A: today's candles only)
        stop = float(b.l[j0:j + 1].min()) if side > 0 else float(b.h[j0:j + 1].max())
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last_stop is not None and stop == last_stop:   # skip an entry whose stop equals the previous trade's stop (19:20)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # target 1:2 (02:18); else the desk's 15:14 (15:15 stated; A)
        k = _atm_leg(ctx_, picks, "ATN-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        busy, last, last_stop = (i_out if i_out is not None else len(day.t)), k, stop


atn02, atn02_x = _place2("ATN-02")


# ── AWC-01 ADK WEALTH (CPR TRADING): the 100-point in-the-money call and put on their own 5-minute charts; the first candle closing above its CPR and VWAP is bought, cut under the VWAP, re-entry ──
META_AWC01 = dict(sid="AWC-01", name="The 100-point in-the-money weekly call and put on their own 5-minute charts: a candle closing above the option's own CPR and its own VWAP buys that option; out when it closes under its VWAP, re-entry allowed, no target",
                  chan="ADK WEALTH ( CPR TRADING )", video="vs_BllW3I4g", tfs=(1,), limits="L3", origin="completed")

AWC01_ITM = 100.0                                      # 100 points in the money (05:02)


def _awc01_vwap(day, key):
    """The option's session VWAP after each recorded minute: mid x the minute's traded volume, from 09:15 (A)."""
    m, v = _mids(day, key), np.nan_to_num(np.asarray(_minute_vol(day, key), float))
    ok = np.isfinite(m)
    num, den = np.cumsum(np.where(ok, m, 0.0) * np.where(ok, v, 0.0)), np.cumsum(np.where(ok, v, 0.0))
    return np.where(den > 0, num / np.where(den > 0, den, 1.0), np.nan)


def _awc01_chart(day, prev, key):
    """One contract's day: the top line of its CPR from the previous session, its 5-minute candles (decision snapshot of each)
    and its VWAP. None: not recorded in the previous session, so it has no CPR."""
    if prev is None or key not in prev.q:
        return None
    pm = _mids(prev, key)
    pm = pm[np.isfinite(pm)]
    if not len(pm):
        return None
    _p, _bot, top = _cpr(float(pm.max()), float(pm.min()), float(pm[-1]))     # the CPR of the option's own previous session (02:52; A)
    _o, _h, _l, c, dec, _start, _v = _pbars(day, key, 5)                      # its own 5-minute candles (A)
    return dict(top=top, c=c, dec=dec, vw=_awc01_vwap(day, key), px=_mids(day, key))


def _awc01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = O.previous_session(days, di)
    a = _atm(day, 0)                                   # the two charts are put up once, at the day's first minute (A)
    if a is None or not np.isfinite(a):
        return
    ist = _ist_min(day)
    opts = []
    for strike, cp in ((a - AWC01_ITM, "C"), (a + AWC01_ITM, "P")):           # the call under, the put over: 100 points in the money (05:02); the call is checked first (A)
        key = _key(day, strike, cp)
        ch = _awc01_chart(day, prev, key) if key is not None else None
        if ch is not None:
            opts.append((key, ch, {int(d): j for j, d in enumerate(ch["dec"]) if int(d) >= 0}))
    if not opts:
        return
    trades, busy, last = 0, -1, None
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # candles closed before 15:00, 3 trades a day (A)
            break
        if i <= busy:                                  # one position at a time (A)
            continue
        for key, ch, at in opts:
            j = at.get(i)
            if j is None or not (np.isfinite(ch["c"][j]) and np.isfinite(ch["vw"][i])):
                continue
            c, vw = float(ch["c"][j]), float(ch["vw"][i])
            if not (c > ch["top"] and c > vw):         # this candle is above its CPR and above its VWAP: take it (02:52)
                continue
            if i == busy + 1 and key == last:          # the desk cannot buy back a contract in the minute its sale fills
                continue
            out = None
            for j2 in range(j + 1, len(ch["c"])):      # below its VWAP: cut it (05:02), read at the candle's close (A); no target (03:35)
                d2 = int(ch["dec"][j2])
                if d2 < 0:
                    break
                if np.isfinite(ch["c"][j2]) and np.isfinite(ch["vw"][d2]) and float(ch["c"][j2]) < float(ch["vw"][d2]):
                    out = d2
                    break
            rf = min(max((c - vw) / c, MIN_RISK_FRAC), 0.95)      # sized on the way to its VWAP, never under 10% of the premium (A)
            _leg(ctx_, picks, "AWC-01", day, key, day.t[i], None if out is None else day.t[out], frac=0.95, risk_frac=rf)
            trades += 1
            busy, last = (out if out is not None else len(day.t)), key
            break


awc01, awc01_x = _place2("AWC-01")


# ── AWC-02 ADK WEALTH: a 5-minute candle that has been outside the first candle's range and closes back inside buys the option towards the other side; stop the signal candle's other end, target the range's other boundary ──
META_AWC02 = dict(sid="AWC-02", name="First 5-minute candle's range on NIFTY: a later candle that comes back into it from outside and closes inside buys the option towards the other side (from below the ATM call, from above the put); stop the signal candle's other end, target the range's other boundary",
                  chan="ADK WEALTH ( CPR TRADING )", video="vs_BllW3I4g", tfs=(1,), limits="L3", origin="completed")


def _awc02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (A: the plan's timeframe)
    bars = _closed_today(b)
    if len(bars) < 2 or int(b.start[bars[0][0]]) != T(9, 15):
        return
    j0 = bars[0][0]
    fh, fl = float(b.h[j0]), float(b.l[j0])            # the first candle's high and low are marked (02:12)
    ist = _ist_min(day)
    state, trades, busy, last = 0, 0, -1, None         # state +1: closed below the range ('below'), -1: closed above it
    for n in range(1, len(bars)):
        j, d = bars[n]
        c = float(b.c[j])
        if c < fl:                                     # a close below the range: price has left it downwards (A)
            state = 1
            continue
        if c > fh:                                     # a close above the range: left it upwards (A)
            state = -1
            continue
        # the candle that comes back inside: the position is reversed, already on the day's second candle (02:12). It comes in over the
        # lower boundary when the last close was below it or the candle itself traded below it (A); over the upper one the mirror
        low_in, high_in = state == 1 or float(b.l[j]) < fl, state == -1 or float(b.h[j]) > fh
        state = 0                                      # one entry for each time price left the range (A)
        if low_in == high_in:                          # it never left, or it was beyond both boundaries: no entry (A)
            continue
        side = 1 if low_in else -1
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3 or d <= busy:   # to 15:00, 3 trades a day, one position at a time (A)
            continue
        tgt = fh if side > 0 else fl                   # the range's other boundary: the top when it came in over the lower boundary (02:12); a call aims at FH, a put at FL
        stop = float(b.l[j]) if side > 0 else float(b.h[j])    # the signal candle's other end (A)
        if side * (tgt - c) <= 0 or side * (c - stop) <= 0:    # the close already at the target, or no stop beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills (A)
        i_out = _spot_exit(day, d, side, stop, tgt)    # a NIFTY print at or beyond the stop or the boundary sells; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "AWC-02", day, d, side, i_out, side * (c - stop))   # the current weekly ATM call / put (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


awc02, awc02_x = _place2("AWC-02")


# ── BHE-01 BAJAR HELP: 9 EMA scalp on NIFTY 5 minutes, a big marubozu holding 2-4 small candles, the first print beyond them, stop their other end, 1:2 ──
META_BHE01 = dict(sid="BHE-01", name="9 EMA scalp on NIFTY 5 minutes: above the EMA a big green marubozu holding 2-4 small red candles, the first print above their high buys the ATM call (below the EMA the mirror, the put); stop under the small candles, 1:2",
                  chan="BAJAR HELP", video="lyrQERnKNa8", tfs=(1,), limits="L3", origin="completed")

BHE01_MIN, BHE01_MAX = 2, 4             # two or three small candles (04:45), four in his example (05:40)


def _bhe01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A: of his 1, 3, 5 minutes the 5-minute example, 06:43 / 07:03)
    if int((b.off < 0).sum()) < 12:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    e9 = I.ema(b.c, 9)                                 # the one indicator: a plain 9 EMA (02:46); above it buys only, below it sells only (03:45)
    big = _big(o, h, l, c)                             # a big candle (A: the plan's momentum measure)
    mar = _marubozu(o, h, l, c)                        # a marubozu (A: wicks at most 10% of the range)
    sml = _small(o, c)                                 # small candles (A: body under the 10-candle average body)
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    st = None                                          # the live setup: side, the marubozu's bar m and far end, small candles n with their hi / lo, run still open?, candles after the run
    ptr, trades, busy, last = 0, 0, -1, None
    for i in range(bars[0][1], len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            return
        s = float(day.spot[i])
        if st is not None and st["n"] >= BHE01_MIN and np.isfinite(s):
            side = st["side"]
            lvl, stop = (st["hi"], st["lo"]) if side > 0 else (st["lo"], st["hi"])
            if side * (s - lvl) > 0:                   # the first print beyond the small candles: where the stops of those who faded the big candle are hit (04:54, 06:05; down 07:49)
                st = None                              # a setup gives one entry, used up also when a position hides it (A)
                risk = side * (s - stop)               # a small stop: the small candles' other end (05:06; A)
                if risk > 0 and i > busy and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last):
                    i_out = _spot_exit(day, i, side, stop, s + side * 2 * risk)    # a NIFTY print at the stop or 1:2 (A); else the desk's 15:14
                    k = _atm_leg(ctx_, picks, "BHE-01", day, i, side, i_out, risk)    # the current weekly ATM call / put (A)
                    if k is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
        while ptr < len(bars) and bars[ptr][1] <= i:   # candles closed by this print are known from the next print on
            j = bars[ptr][0]
            ptr += 1
            if st is not None:
                side, m = st["side"], st["m"]
                if side * (c[j] - st["far"]) < 0:      # a close beyond the marubozu's other end kills the setup (A)
                    st = None
                elif st["run"]:                        # still the small candles that follow the marubozu directly
                    if bool(sml[j]) and h[j] <= h[m] and l[j] >= l[m] and (side < 0 or c[j] < o[j]) and st["n"] < BHE01_MAX:   # small, inside it; red for a call, either colour for a put (04:45, 07:41)
                        st["n"] += 1
                        st["hi"], st["lo"] = max(st["hi"], float(h[j])), min(st["lo"], float(l[j]))
                    elif st["n"] < BHE01_MIN:          # fewer than 2 small candles: no setup (04:45)
                        st = None
                    else:
                        st["run"], st["age"] = False, 1
                else:
                    st["age"] += 1
                if st is not None and st["age"] >= 3:  # no break within the 3 candles after them: the setup lapses (A)
                    st = None
            if bool(big[j]) and bool(mar[j]):          # a new marubozu above (below) the 9 EMA replaces any old setup (04:39, 07:41)
                side = 1 if c[j] > o[j] and c[j] > e9[j] else (-1 if c[j] < o[j] and c[j] < e9[j] else 0)
                if side:
                    st = dict(side=side, m=j, far=float(l[j] if side > 0 else h[j]), n=0, hi=-np.inf, lo=np.inf, run=True, age=0)


bhe01, bhe01_x = _place2("BHE-01")


# ── BRA-01 BrandonTrades: 30-minute opening-range break with a strong candle, then the retest candle (engulfing / long wick) at the level buys on NIFTY 5 minutes; stop a 5-minute close beyond its wick, 2R ──
META_BRA01 = dict(sid="BRA-01", name="30-minute opening-range break (strong candle) and retest on NIFTY 5 minutes: a bullish engulfing or long-wick candle at the retested level buys the ATM call (mirror: put); stop beyond the candle, target 2R",
                  chan="BrandonTrades", video="VP33RooFO4I", tfs=(1,), limits="L3", origin="moved+completed")


def _bra01_ctx(ctx_, picks, days, di):
    day = days[di]
    r = _orb(day, 30)                                  # the key level: the 30-minute opening range 09:15-09:45 (09:00)
    if r is None:
        return
    oh, ol = r[0], r[1]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (09:42; A); the previous session only warms up the "strong" average
    bars = _closed_today(b)
    if len(bars) < 8:
        return
    ist = _ist_min(day)
    big = _big(b.o, b.h, b.l, b.c)                     # step one, a strong break: large-body candles (06:09; A: the plan's strong candle)
    eng = {1: _engulf(b.o, b.h, b.l, b.c, 1), -1: _engulf(b.o, b.h, b.l, b.c, -1)}
    wick = {1: _hammer(b.o, b.h, b.l, b.c), -1: _star(b.o, b.h, b.l, b.c)}   # a long wick at the retested level (07:15; A: hammer / shooting star)
    cands = []                                         # (decision snapshot, side, bar position, bar index)
    for n, (j, d) in enumerate(bars):
        if int(b.start[j]) < T(9, 45) or n < 1:        # breaks only after the opening range is over (A)
            continue
        c = float(b.c[j])
        for side, lvl in ((1, oh), (-1, ol)):
            pc = float(b.c[bars[n - 1][0]])
            if not (big[j] and side * (c - lvl) > 0 and side * (pc - lvl) <= 0):   # a strong close beyond the level, the candle before not beyond: the break (06:09; A)
                continue
            m = _retest(b, bars, n, lvl, side)         # the first later candle back at the level that closes beyond it again (07:15; A)
            if m is None:
                continue
            jm = bars[m][0]
            if eng[side][jm] or wick[side][jm]:        # the confirmation: engulfing or a long wick; none, no trade (07:15, 08:04)
                cands.append((bars[m][1], side, m, jm))
    cands.sort()
    trades, busy, last = 0, -1, None
    for d, side, m, j in cands:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # beyond the confirmation candle's wick (08:31) ...
        s_in = float(b.c[j])                           # entry at the close of the confirmation candle (07:15)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = s_in + 2 * side * risk                   # at least two to one (08:40; A: exactly 2R, a NIFTY print)
        i_t = _first(day, d, len(day.t) - 1, lambda s: side * (s - tgt) >= 0)
        i_s = None
        for jj, dd in bars[m + 1:]:                    # ... judged on a 5-minute CLOSE beyond it (09:42): sold at that candle's close
            if side * (float(b.c[jj]) - stop) < 0:
                i_s = dd
                break
        ex = [x for x in (i_t, i_s) if x is not None]
        i_out = min(ex) if ex else None                # the earlier of the two; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "BRA-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


bra01, bra01_x = _place2("BRA-01")


# ── BTI-01 Brain Titans: a hammer at support on NIFTY 5 minutes, the next green candle closing above its high buys the call; stop the hammer's low; target the nearest swing high, at least 1:2 ──
META_BTI01 = dict(sid="BTI-01", name="Hammer at support on NIFTY 5 minutes: the next green candle closing above the hammer's high buys the ATM call; stop the hammer's low; target nearest swing high, at least 1:2",
                  chan="The Brain Titans", video="faQo6ctk3e4", tfs=(1,), limits="L3", origin="completed")


def _bti01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # support: the previous day's low (A: no level chart named)
    if prev is None:
        return
    pl = prev[1]
    r = _orb(day, 15)                                  # and today's 09:15-09:30 low (A)
    orl = None if r is None else r[1]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A)
    bars = _closed_today(b)
    if len(bars) < 2:
        return
    ist = _ist_min(day)
    ham = _hammer(b.o, b.h, b.l, b.c)                  # the hammer: lower wick >= 2x the body, upper wick very small (01:09; A: the standard shape)
    trades, busy, last = 0, -1, None
    for n in range(1, len(bars)):
        jn, d = bars[n]
        if int(ist[d]) < T(9, 30):                     # signals from 09:30 (A)
            continue
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # to 15:00, 3 a day (A)
            break
        jh = bars[n - 1][0]                            # the hammer is the candle just before the confirmation candle (04:31)
        if not (ham[jh] and float(b.h[jh]) > float(b.l[jh])):
            continue
        lvls = [pl] + ([orl] if orl is not None and int(b.start[jh]) >= T(9, 30) else [])   # the 09:15-09:30 low only once that range is over (A)
        hl = float(b.l[jh])
        if not any(abs(hl - v) <= v * TOL for v in lvls):   # at support: its low within 0.05% of a level (04:12; A)
            continue
        s_in = float(b.c[jn])
        if not (s_in > float(b.o[jn]) and s_in > float(b.h[jh])):   # the next candle is green and closes above the hammer's high (04:31; A)
            continue
        if d <= busy:                                  # one position at a time (A)
            continue
        stop = hl                                      # the hammer's low (07:28)
        risk = s_in - stop
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        up = [v for _q, v in _frac_list(b, jn, True) if v > s_in]   # swing highs above the entry (today and the previous session; A)
        tgt = max(s_in + 2 * risk, min(up)) if up else s_in + 2 * risk   # nearest swing high, but at least 1:2 (07:59)
        i_out = _spot_exit(day, d, 1, stop, tgt)       # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "BTI-01", day, d, 1, i_out, risk)   # the current weekly ATM call (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


bti01, bti01_x = _place2("BTI-01")


# ── BTS-02 BTST & STBT: EMA 15 / EMA 20 crossover on NIFTY 5 minutes, green (red) candle, ATM call (put) at that close, stop 5-candle extreme, 1:2 ──
META_BTS02 = dict(sid="BTS-02", name="EMA 15 / 20 crossover on NIFTY 5 minutes (Tradetron build): a green candle on which the small EMA crosses above the main one buys the ATM call, a red one on the cross below the put; stop 5-candle extreme, 1:2",
                  chan="BTST & STBT", video="YhZEW_Cvf9s", tfs=(1,), limits="L3", origin="completed")


def _bts02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (05:28); two earlier sessions warm the EMAs up (A)
    if int((b.off < 0).sum()) < 60:
        return
    c = np.asarray(b.c, float)
    em, ma = I.ema(c, 15), I.ema(c, 20)                # small EMA 15, main EMA 20 of the close (05:20, 05:51)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # candles to 15:00, 3 trades a day (A)
            break
        if j < 1 or not (np.isfinite(em[j]) and np.isfinite(ma[j]) and np.isfinite(em[j - 1]) and np.isfinite(ma[j - 1])):
            continue
        if em[j] > ma[j] and em[j - 1] <= ma[j - 1] and c[j] > float(b.o[j]):      # small above main (08:49) on a green candle (11:10): the crossing, read at the close (A)
            side = 1
        elif em[j] < ma[j] and em[j - 1] >= ma[j - 1] and c[j] < float(b.o[j]):    # the second set, the mirror: below, on a red candle (14:32)
            side = -1
        else:
            continue
        if d <= busy:                                  # no trade open (10:19)
            continue
        i = d                                          # the entry is the close of the signal candle (A)
        qs = [q for q, _d in bars[max(0, n - 4):n + 1]]    # stop: lowest low (highest high) of the last 5 closed candles of today, the signal candle included (A)
        stop = min(float(b.l[q]) for q in qs) if side > 0 else max(float(b.h[q]) for q in qs)
        risk = side * (float(c[j]) - stop)
        if not risk > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = float(c[j]) + side * 2 * risk            # no target in the video: 1:2 on NIFTY from the close (A)
        i_out = _spot_exit(day, i, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "BTS-02", day, i, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


bts02, bts02_x = _place2("BTS-02")


# ── CSO-01 The Chart Soldier: a reversal on the bought option's own 5-minute chart after 10:30 - a strong green candle closes above a falling VWAP, the first print above its high buys; stop its low, target 1:2, 2 trades ──
META_CSO01 = dict(sid="CSO-01", name="Own-chart VWAP reversal after 10:30: a green candle closes above a falling VWAP, the break of its high buys the ATM option; stop its low, target 1:2, 2 trades",
                  chan="The Chart Soldier", video="Uhzm74zHQmI", tfs=(1,), limits="L3", origin="completed")

CSO01_FROM = T(10, 30)                  # nothing before 10:30 (05:46)
CSO01_TRADES = 2                        # never more than two trades a day (12:31)
CSO01_BODY = 0.60                       # a strong candle: body at least 60% of its range (A, the plan's strong-candle body share)


class _cso01_Bars:
    def __init__(self, o, h, l, c):
        self.o, self.h, self.l, self.c = o, h, l, c


def _cso01_chart(day, key):
    """The contract's own 5-minute candles of today (premium mids) with its session VWAP (mid x each minute's volume, cumulative
    from the first recorded minute) read at each candle's closing snapshot, and ATR(14) of those candles; closed[d] = the candles
    known closed at snapshot d."""
    o, h, l, c, dec, start, _v = _pbars(day, key, 5)
    m, mv = _mids(day, key), _minute_vol(day, key)
    num, den = np.cumsum(np.nan_to_num(m) * mv), np.cumsum(mv)
    with np.errstate(invalid="ignore", divide="ignore"):
        vw = np.where(den > 0, num / den, np.nan)
    vwc = np.array([vw[int(d)] if int(d) >= 0 else np.nan for d in dec], float)
    closed = {}
    for j in range(len(c)):
        if int(dec[j]) >= 0:
            closed.setdefault(int(dec[j]), []).append(j)
    return dict(m=m, o=o, h=h, l=l, c=c, vwc=vwc, atr=_atr14(_cso01_Bars(o, h, l, c)), closed=closed)


def _cso01_next(day, key, ist, i, f):
    """The row an order decided at snapshot i fills: the contract's next quote (f = ask or bid) in a later minute (None: none)."""
    return next((y for y in range(i + 1, len(day.t)) if np.isfinite(f(day, key, y)) and int(ist[y]) > int(ist[i])), None)


def _cso01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp:
        return
    ist, n = _ist_min(day), len(day.t)
    cache, pend = {}, {}
    trades, busy, free = 0, -1, {}
    for i in range(1, n):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= CSO01_TRADES:   # entries to 15:00, two a day (12:31; A)
            break
        for key in sorted(pend, key=lambda k: -pend[k]["side"]):     # the first print above the signal candle's high buys (11:17); the call first on a tie (A)
            P, ch = pend[key], cache[key]
            p = float(ch["m"][i])
            if not (np.isfinite(p) and p > P["hi"]):
                continue
            del pend[key]                                  # used, also when another trade is open or its sale fills (A)
            if i <= busy or i <= free.get(key, -1) or trades >= CSO01_TRADES:
                continue
            x = _cso01_next(day, key, ist, i, ask)
            if x is None:
                continue
            E, stop = float(ask(day, key, x)), P["stop"]
            if not (E > stop):
                continue                                   # no stop beyond the price paid: skipped (A)
            tgt = E + 2.0 * (E - stop)                     # target 1:2 on the premium (07:22; A)
            m, y = ch["m"], None
            for q in range(x + 1, n):
                if int(ist[q]) >= T(15, 14):
                    break
                if np.isfinite(m[q]) and (m[q] <= stop or m[q] >= tgt):     # a print at or under the stop, or at the target, sells (A)
                    y = q
                    break
            z = None if y is None else _cso01_next(day, key, ist, y, bid)
            _leg(ctx_, picks, "CSO-01", day, key, day.t[i], None if y is None else day.t[y], frac=0.95,
                 risk_frac=min(max((E - stop) / E, MIN_RISK_FRAC), 0.95))      # neither reached: held to 15:14 (A)
            trades += 1
            busy = n if y is None else y
            free[key] = n if z is None else z
            pend.clear()                                   # (A) a signal that waits is not carried over a trade
        for side in (1, -1):                               # the ATM call and the ATM put of this minute, each on its own chart (A)
            cp = "C" if side > 0 else "P"
            atm = _atm(day, i)
            ak = _key(day, atm, cp) if np.isfinite(atm) else None
            for key in {k for k in (ak, *[k for k in pend if k[2] == cp]) if k is not None}:
                ch = cache.get(key)
                if ch is None:
                    ch = cache[key] = _cso01_chart(day, key)
                for j in ch["closed"].get(i, []):
                    c, vw = float(ch["c"][j]), float(ch["vwc"][j])
                    if key in pend and np.isfinite(vw) and c < vw:
                        del pend[key]                      # a close under VWAP lapses the signal (A)
                    if key != ak or j < 1 or int(ist[i]) < CSO01_FROM or key in pend:
                        continue
                    o_, h_, l_ = float(ch["o"][j]), float(ch["h"][j]), float(ch["l"][j])
                    v1 = float(ch["vwc"][j - 1])
                    if not (np.isfinite(vw) and np.isfinite(v1)):
                        continue
                    if _slope(ch["vwc"], ch["atr"], j) >= 0:       # VWAP falling, not flat (02:58, 01:50; A: 0.25 x ATR over 5 candles)
                        continue
                    if not (float(ch["c"][j - 1]) <= v1 and c > vw):   # price was below VWAP, this candle closes above it (02:58, 07:22)
                        continue
                    rng = h_ - l_
                    if not (c > o_ and rng > 0 and c - o_ >= CSO01_BODY * rng):    # a strong green candle (07:22; A)
                        continue
                    pend[key] = dict(hi=h_, stop=l_, side=side)    # the stop at the same candle's low (07:22; A: his "small buffer" has no size, none added)


cso01, cso01_x = _place2("CSO-01")


# ── CSP-06 CashParency Tv: Streak option-chart strategy on expiry day: on the option's own 5-minute chart ADX above 20, stochastic crossing up and a close above the previous high; out on a Supertrend (10, 2) cross; stop 50, target 100, trail 20 premium points ──
META_CSP06 = dict(sid="CSP-06", name="Zerodha Streak option-chart strategy: ADX above 20, stochastic crossing up and a close above the previous candle's high on the option's own chart buys it; out on a Supertrend (10, 2) cross; stop 50, target 100, trail 20 premium points",
                  chan="CashParency Tv", video="MZCoYwz5kpU", tfs=(1,), limits="L3", origin="completed")

CSP06_ADX = 20.0                        # ADX above 20 (04:04)
CSP06_STOP, CSP06_TGT, CSP06_TRAIL = 50.0, 100.0, 20.0     # stop 50, target 100, trailing 20 premium points (04:16)
CSP06_RISK_PTS = 2 * CSP06_STOP         # NIFTY points that stop stands for, only for sizing (A: delta about 0.5)


class _csp06_Bars:
    def __init__(self, o, h, l, c):
        self.o, self.h, self.l, self.c = o, h, l, c


def _csp06_chart(days, di, key):
    """The contract's own 5-minute candles over the previous session (when it was recorded, for the indicators) and today, with
    ADX (14), stochastic (14, 3, 3) %K / %D and Supertrend (10, 2) (settings: 04:04, 04:14; A for the stochastic's 3 / 3), the
    index of each of today's candles by its start minute and the decision snapshot of each."""
    day = days[di]
    parts = []
    if di > 0 and key in days[di - 1].q:
        parts.append(_bars(days[di - 1].t, _mids(days[di - 1], key), 5) + (-1,))
    parts.append(_bars(day.t, _mids(day, key), 5) + (0,))
    o = np.concatenate([p[0] for p in parts]); h = np.concatenate([p[1] for p in parts])
    l = np.concatenate([p[2] for p in parts]); c = np.concatenate([p[3] for p in parts])
    dec = np.concatenate([p[4] if p[6] == 0 else np.full(len(p[0]), -2, np.int64) for p in parts])
    start = np.concatenate([p[5] for p in parts])
    off = np.concatenate([np.full(len(p[0]), p[6], np.int64) for p in parts])
    bb = _csp06_Bars(o, h, l, c)
    adx = I.adx(bb, 14)[0]
    K, D = I.stochastic(bb, 14, 3, 3)
    st, _dirn = I.supertrend(bb, 10, 2.0)
    at = {int(start[j]): j for j in range(len(c)) if off[j] == 0}
    return dict(o=o, h=h, l=l, c=c, dec=dec, off=off, adx=adx, K=K, D=D, st=st, at=at)


def _csp06_watch(day, key, i_in):
    """The first minute at which the option's mid reaches its fill less 50 (the stop), its fill plus 100 (the target) or the
    trailing stop (once the premium has been 20 over the fill, the highest mid less 20, never lowered); the fill = the ask a
    minute after the decision at i_in. None: none yet."""
    if i_in + 1 >= len(day.t):
        return None
    fill = ask(day, key, i_in + 1)
    if not (np.isfinite(fill) and fill > 0):
        fill = ask(day, key, i_in)
    if not (np.isfinite(fill) and fill > 0):
        return None
    stop, hi = fill - CSP06_STOP, -np.inf
    for x in range(i_in + 2, len(day.t)):
        mm = mid(day, key, x)
        if not np.isfinite(mm):
            continue
        if mm <= stop or mm >= fill + CSP06_TGT:
            return x
        hi = max(hi, mm)
        if hi >= fill + CSP06_TRAIL:
            stop = max(stop, hi - CSP06_TRAIL)
    return None


def _csp06_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] != day.date:          # expiry day only: he built it for zero days to expiry (03:10; A: the recorded weekly expiry)
        return
    nb = _series(days, di, 5, n_prev=0)                # the 5-minute slots (A: his timeframe is not named)
    bars = _closed_today(nb)
    ist = _ist_min(day)
    cache = {}
    trades, busy, last = 0, -1, None
    for jn, dn in bars:
        s0 = int(nb.start[jn])
        for side in (1, -1):                           # the ATM call and the ATM put, each on its own chart (05:16; A: the put's mirror is the call)
            if trades >= 3 or int(ist[dn]) >= B2_LAST_ENTRY:
                break
            cp = "C" if side > 0 else "P"
            key = _key(day, _atm(day, dn), cp)         # the current weekly ATM at the decision minute (A)
            if key is None:
                continue
            ch = cache.get(key)
            if ch is None:
                ch = cache[key] = _csp06_chart(days, di, key)
            j = ch["at"].get(s0)
            if j is None or j < 1 or int(ch["dec"][j]) < 0:
                continue
            d = int(ch["dec"][j])                      # this option candle is closed at d
            if d <= busy:
                continue
            a, k_, d_, c, hprev = ch["adx"][j], ch["K"], ch["D"], float(ch["c"][j]), float(ch["h"][j - 1])
            if not (np.isfinite(a) and np.isfinite(k_[j]) and np.isfinite(d_[j]) and np.isfinite(k_[j - 1]) and np.isfinite(d_[j - 1])):
                continue
            if not (a > CSP06_ADX and k_[j] > d_[j] and k_[j - 1] <= d_[j - 1] and c > hprev):   # ADX > 20, the stochastic crosses above its signal line, the close above the previous candle's high (04:04, 04:11)
                continue
            if last is not None and d == busy + 1 and key == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            x = None                                   # the Supertrend (10, 2) exit: a close crossing below it on the option's chart (04:14)
            for j2 in range(j + 1, len(ch["c"])):
                dd = int(ch["dec"][j2])
                if dd < 0:
                    break
                if np.isfinite(ch["st"][j2]) and np.isfinite(ch["st"][j2 - 1]) and ch["c"][j2] < ch["st"][j2] and ch["c"][j2 - 1] >= ch["st"][j2 - 1]:
                    x = dd
                    break
            y = _csp06_watch(day, key, d)              # stop 50, target 100, trail 20 premium points (04:16)
            if y is not None and (x is None or y < x):
                x = y
            if _atm_leg(ctx_, picks, "CSP-06", day, d, side, x, CSP06_RISK_PTS, stop_dist=CSP06_STOP) is None:
                continue
            trades += 1
            busy, last = (x if x is not None else len(day.t)), key
            break                                      # one position at a time: the call is checked first, then the put (A)


csp06, csp06_x = _place3("CSP-06", target_abs=CSP06_TGT)


# ── CSP-07 CashParency Tv: 3-minute opening range break on NIFTY by close; exit on the opposite close, stop 59 and target 50 premium points ──
META_CSP07 = dict(sid="CSP-07", name="3-minute opening-range breakout on NIFTY (Streak demo): a 3-minute close that breaks the opening range high buys the ATM call (the low, the put); exit on the opposite close, stop 59 and target 50 premium points",
                  chan="CashParency Tv", video="MZCoYwz5kpU", tfs=(1,), limits="L3", origin="completed")

CSP07_TGT = 50.0                        # profit target 50 points (11:44), read as premium points (A)
CSP07_STOP = 59.0                       # "stop loss 59, because when the low breaks we exit" (11:39; the number is garbled in the captions), premium points (A)
CSP07_RISK_PTS = 2 * CSP07_STOP         # NIFTY points that stop is taken to stand for, only for sizing (A: delta about 0.5)


def _csp07_watch(day, key, i_in):
    """The first minute at which the option's mid is 50 or more above its fill, or 59 or more under it (the fill = the ask a
    minute after the decision at i_in), else None."""
    if key is None or i_in + 1 >= len(day.t):
        return None
    fill = ask(day, key, i_in + 1)
    if not (np.isfinite(fill) and fill > 0):
        fill = ask(day, key, i_in)
    if not (np.isfinite(fill) and fill > 0):
        return None
    for x in range(i_in + 2, len(day.t)):
        mm = mid(day, key, x)
        if np.isfinite(mm) and (mm >= fill + CSP07_TGT or mm <= fill - CSP07_STOP):
            return x
    return None


def _csp07_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=0)                 # NIFTY's 3-minute candles of today (02:07)
    bars = _closed_today(b)
    if len(bars) < 2 or int(b.start[bars[0][0]]) != T(9, 15):
        return                                         # the opening range is the first 3-minute candle, 09:15 (02:07): a day without it is not traded (A)
    H, L = float(b.h[bars[0][0]]), float(b.l[bars[0][0]])
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for n in range(1, len(bars)):                      # from the first candle after the opening range, the 09:18 one, closing 09:21 (A)
        j, d = bars[n]
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time; the close that exits is not also an entry (A)
            continue
        c, c0 = float(b.c[j]), float(b.c[bars[n - 1][0]])
        side = 1 if c > H and not c0 > H else -1 if c < L and not c0 < L else 0   # this close breaks the range: the one before was not beyond it (10:39; the put side is the mirror, A)
        if not side:
            continue
        cp = "C" if side > 0 else "P"
        key = _key(day, _atm(day, d), cp)              # the current weekly ATM call / put (A)
        if last is not None and d == busy + 1 and key == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        opp = L if side > 0 else H                     # the exit is the opposite of the entry: a close beyond the other end of the range (11:28)
        x = next((d2 for j2, d2 in bars[n + 1:] if side * (float(b.c[j2]) - opp) < 0), None)
        y = _csp07_watch(day, key, d)                  # the premium 50 above the fill (11:44) or 59 under it (11:39)
        if y is not None and (x is None or y < x):
            x = y
        if _atm_leg(ctx_, picks, "CSP-07", day, d, side, x, CSP07_RISK_PTS, stop_dist=CSP07_STOP) is None:
            continue
        trades += 1
        busy, last = (x if x is not None else len(day.t)), key


csp07, csp07_x = _place3("CSP-07", target_abs=CSP07_TGT)


# ── CSP-08 CashParency Tv: ITM3 weekly call and put from 09:17: the first minute the option's ask is 20% over its 09:17 ask buys it, to 11:20; stop 20 premium points trailed 15 per 20 gained; days 0, 1, 3, 4 before expiry only; no re-entry ──
META_CSP08 = dict(sid="CSP-08", name="NIFTY ITM3 weekly call and put from 09:17: the first minute the option is 20% above its 09:17 price buys it, to 11:20; stop 20 premium points trailed 15 per 20 gained; days 0, 1, 3, 4 before expiry only; no re-entry",
                  chan="CashParency Tv", video="L5vP15JHBuc", tfs=(1,), limits="L3", origin="creator")

CSP08_MOVE = 1.20                      # the premium moves 20% (03:30), from its 09:17 ask (A)
CSP08_STOP = 20.0                      # stop 20 premium points (03:18)
CSP08_STEP, CSP08_TRAIL = 20.0, 15.0   # every 20 points in favour, trail the stop 15 points (03:24)
CSP08_ITM = 150                        # ITM 3: three strikes of 50 (03:18)
CSP08_DAYS = (0, 1, 3, 4)              # trade on expiry day and 1, 3, 4 days before it (04:33)


def _csp08_dte(day):
    """Weekdays from the session to its current weekly expiry (expiry day 0, the weekday before it 1, ...); None without one (A)."""
    def ordn(s):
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


def _csp08_stop(day, key, i_in, i_end):
    """The snapshot at which the bid first falls to the trailing stop (stop = fill - 20 + 15 x n, n the whole 20-point gains of
    the best bid since the fill, never lower), else None. The stop is the one set by the minutes before the print (A)."""
    if i_in + 1 >= len(day.t):
        return None
    fill = ask(day, key, i_in + 1)
    if not (np.isfinite(fill) and fill > 0):
        fill = ask(day, key, i_in)
    if not (np.isfinite(fill) and fill > 0):
        return None
    stop, best = fill - CSP08_STOP, -np.inf
    last = len(day.t) - 1 if i_end is None else i_end
    for x in range(i_in + 2, last + 1):
        bx = bid(day, key, x)
        if not np.isfinite(bx):
            continue
        if bx <= stop:                                 # sell when the bid is at or under the stop (03:18)
            return x
        best = max(best, bx)
        n = int(np.floor((best - fill) / CSP08_STEP + 1e-9))
        if n >= 1:
            stop = max(stop, fill - CSP08_STOP + CSP08_TRAIL * n)   # trailed 15 points for every 20 gained (03:24)
    return None


def _csp08_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    dte = _csp08_dte(day)
    if dte not in CSP08_DAYS:
        return
    i0 = _idx(day, T(9, 17))                           # entry time 09:17 (02:11)
    if i0 < 0 or not len(day.t):
        return
    atm0 = _atm(day, i0)                               # the contract is fixed at 09:17 (A)
    ends = np.flatnonzero(ist <= T(11, 19))
    i_end = int(ends[-1]) if len(ends) and int(ist[-1]) >= T(11, 19) else None   # exit time 11:20: decided at the 11:19 print, sold at 11:20 (02:11; A)
    for side, cp in ((1, "C"), (-1, "P")):             # the put the same (03:41)
        key = _key(day, atm0 - side * CSP08_ITM, cp)   # ITM 3 of the current weekly expiry (03:18)
        if key is None:
            continue
        a0 = ask(day, key, i0)
        if not (np.isfinite(a0) and a0 > 0):
            continue
        for d in range(i0 + 1, len(day.t)):
            if int(ist[d]) >= T(11, 19):               # the last decision is at 11:18, so the position is open before the 11:20 exit (A)
                break
            a = ask(day, key, d)
            if not (np.isfinite(a) and a >= CSP08_MOVE * a0):   # the first minute the premium is 20% up (03:30, 03:33)
                continue
            if i_end is not None and d >= i_end:
                break
            y = _csp08_stop(day, key, d, i_end)
            x = y if y is not None else i_end          # the stop or the 11:20 exit, whichever first; one entry per option (05:37)
            _leg(ctx_, picks, "CSP-08", day, key, day.t[d], None if x is None else day.t[x], frac=0.95,
                 risk_frac=min(max(CSP08_STOP / a, MIN_RISK_FRAC), 1.0))
            break


csp08, csp08_x = _place3("CSP-08")


# ── CTR-01 Coastal Traders: a 15-minute close beyond the previous day's 12:00 candle zone and beyond the 09:15 candle, then the first print back at the zone buys the call (put); stop the break candle's far end, 1:2 ──
META_CTR01 = dict(sid="CTR-01", name="Previous day's 12:00 15-minute candle zone: a 15-minute close beyond it and beyond the 9:15 candle, then the first print back at the zone buys the ATM call (put); stop the break candle's far end, 1:2",
                  chan="Coastal Traders", video="OUKiaP44KTs", tfs=(1,), limits="L3", origin="completed")


def _ctr01_ctx(ctx_, picks, days, di):
    day = days[di]
    ps = O.previous_session(days, di)                  # the previous session (None across a recording gap)
    if ps is None:
        return
    po, ph, pl, pc, pdec, pst = _ibars(ps, 15)
    zi = [k for k in range(len(pst)) if int(pst[k]) == T(12, 0)]
    if not zi:
        return
    zh, zl = float(ph[zi[0]]), float(pl[zi[0]])        # the zone: the previous day's 12:00 candle, high to low (02:04; A: 15 minutes)
    o, h, l, c, dec, start = _ibars(day, 15)           # today's 15-minute NIFTY candles (A)
    if not len(c) or int(start[0]) != T(9, 15):
        return
    oh, ol = float(h[0]), float(l[0])                  # the 9:15 candle's high and low (02:43)
    ist = _ist_min(day)
    order = [k for k in range(len(c)) if int(dec[k]) >= 0]
    ptr = 0
    st = {1: dict(b=None, ok=False, dead=False), -1: dict(b=None, ok=False, dead=False)}   # per side: the break candle B, 9:15 level beaten, cancelled
    zone = {1: zh, -1: zl}
    first = {1: oh, -1: ol}
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY:               # entries to 15:00 (A)
            return
        s = float(day.spot[i])
        if np.isfinite(s):
            for side in (1, -1):
                S = st[side]
                if S["b"] is None or not S["ok"] or S["dead"]:
                    continue
                z = zone[side]
                if side * (s - z) <= z * TOL:          # the first print back at the zone: within 0.05% above it, or through it (06:19; A) ...
                    if side * (s - z) < -z * TOL:      # ... but more than 0.05% through it has failed it: no trade today (A)
                        S["dead"] = True
                        continue
                    jb = S["b"]
                    stop = float(l[jb]) if side > 0 else float(h[jb])    # the break candle's far end (A)
                    risk = side * (s - stop)
                    if not risk > 0:
                        return
                    tgt = s + 2 * side * risk          # 1:2 on NIFTY (A)
                    i_out = _spot_exit(day, i, side, stop, tgt)
                    _atm_leg(ctx_, picks, "CTR-01", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
                    return                             # one entry a day (A)
        while ptr < len(order) and int(dec[order[ptr]]) <= i:   # candles that close at this print count from the next print on
            k = order[ptr]
            ptr += 1
            cl = float(c[k])
            for side in (1, -1):
                S = st[side]
                if S["dead"]:
                    continue
                if S["b"] is None:
                    if side * (cl - zone[side]) > 0:   # B: the first candle that closes beyond the zone (02:22, 02:25)
                        S["b"] = k
                elif side * (cl - zone[side]) <= 0:    # a close back at or inside the zone before the retest cancels the day's setup (A)
                    S["dead"] = True
                    continue
                if S["b"] is not None and k >= 1 and side * (cl - first[side]) > 0:   # a close beyond the 9:15 candle's high / low, B itself or later (02:43)
                    S["ok"] = True


ctr01, ctr01_x = _place2("CTR-01")


# ── DAT-01 Data Trader: NIFTY 5-minute trend pullback, a hammer / engulfing candle touching the 50 EMA / previous-day / opening-range level and closing back with the trend, at its close, stop its other end, 1:2 ──
META_DAT01 = dict(sid="DAT-01", name="NIFTY 5-minute trend pullback: a hammer or engulfing candle touching the 50 EMA / previous-day or opening-range level and closing back with the trend buys the ATM call (put); stop its other end; 1:2",
                  chan="Data Trader", video="cKKLujAdvzk", tfs=(1,), limits="L3", origin="completed")


def _dat01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A); two earlier sessions warm the 50 EMA up
    if int((b.off < 0).sum()) < 100:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    e50 = I.ema(c, 50)                                 # the moving average = the 50-period EMA (02:36; A: EMA)
    hs = _hammer(o, h, l, c)                           # rejection candle: a hammer (05:39) ...
    ss = _star(o, h, l, c)                             # ... its mirror for a put (04:20)
    eg = {1: _engulf(o, h, l, c, 1), -1: _engulf(o, h, l, c, -1)}   # ... or an engulfing candle (04:28)
    p = _prev_hlc(days, di)                            # previous day's high / low (A: the plan's level default)
    orb = _orb(day, 15)                                # the 09:15-09:30 range (A), used by candles starting at 09:30 or later
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # candles to 15:00, 3 trades a day (A)
            break
        if d <= busy or not np.isfinite(e50[j]):       # one position at a time (A)
            continue
        side = 1 if c[j] > e50[j] else -1 if c[j] < e50[j] else 0     # trend by eye = side of the 50 EMA (A)
        if not side:
            continue
        if not ((hs[j] or eg[1][j]) if side > 0 else (ss[j] or eg[-1][j])):     # a hammer / bullish engulfing (shooting star / bearish engulfing)
            continue
        lv = [float(e50[j])]
        if p is not None:
            lv += [p[0], p[1]]
        if orb is not None and int(b.start[j]) >= T(9, 30):
            lv += [orb[0], orb[1]]
        # touches the level from above (below) and closes back beyond it, with the trend (03:31, 05:39; A: within 0.05%)
        if not any(_touches(h[j], l[j], v, side) and side * (c[j] - v) > 0 for v in lv):
            continue
        i = d                                          # the entry is the close of the signal candle (A)
        stop = float(l[j] if side > 0 else h[j])       # stop: the signal candle's other end (A)
        risk = side * (float(c[j]) - stop)
        if not risk > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = float(c[j]) + side * 2 * risk            # 1:2 on NIFTY from the close (A)
        i_out = _spot_exit(day, i, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "DAT-01", day, i, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


dat01, dat01_x = _place2("DAT-01")


# ── DAT-02 Data Trader: NIFTY 5-minute trend pullback to a level, then a close through the pullback's own small trend line buys with the trend, stop the candle's other end, 1:2 ──
META_DAT02 = dict(sid="DAT-02", name="NIFTY 5-minute trend pullback, trend line break: price pulls back to the 50 EMA / previous-day or opening-range level, then a close through the pullback's own small trend line buys the ATM call "
                  "(put); stop the candle's other end; 1:2", chan="Data Trader", video="cKKLujAdvzk", tfs=(1,), limits="L3", origin="completed")


def _dat02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A); two earlier sessions warm the 50 EMA up
    if int((b.off < 0).sum()) < 100:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    e50 = I.ema(c, 50)                                 # the moving average = the 50-period EMA (02:36; A: EMA)
    p = _prev_hlc(days, di)                            # previous day's high / low (A: the plan's level default)
    orb = _orb(day, 15)                                # the 09:15-09:30 range (A), used by candles starting at 09:30 or later
    ist = _ist_min(day)

    def levels(q):
        lv = [float(e50[q])] + ([float(p[0]), float(p[1])] if p is not None else [])
        return lv + ([float(orb[0]), float(orb[1])] if orb is not None and int(b.start[q]) >= T(9, 30) else [])

    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # candles to 15:00, 3 trades a day (A)
            break
        if d <= busy or not np.isfinite(e50[j]):       # one position at a time (A)
            continue
        side = 1 if c[j] > e50[j] else -1 if c[j] < e50[j] else 0     # trend by eye = side of the 50 EMA (A)
        if not side or not _tl_break(b, j, side):      # the close through the small trend line of the pullback (06:50, 07:13; A: its last two swing highs / lows)
            continue
        q0 = _frac_list(b, j - 1, side > 0)[1][0]      # the pullback starts at the older of the line's two swings (A)
        hit = False                                    # it has come back to a key level and not closed through it since (06:27, 07:00)
        for q in range(q0 + 1, j + 1):
            for v in levels(q):
                if _touches(h[q], l[q], v, side) and all(side * (c[x] - v) > 0 for x in range(q, j + 1)):
                    hit = True
        if not hit:
            continue
        stop = float(l[j] if side > 0 else h[j])       # stop: the signal candle's other end (A)
        risk = side * (float(c[j]) - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, float(c[j]) + side * 2 * risk)    # a NIFTY print at the stop or at 1:2 (A) sells; else the desk's 15:14
        k = _atm_leg(ctx_, picks, "DAT-02", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


dat02, dat02_x = _place2("DAT-02")


# ── DAT-03 Data Trader: NIFTY 5-minute trend pullback to a level, then the RSI (14) crossing its 50 line buys with the trend, stop the last 5 candles' low (high), 1:2 ──
META_DAT03 = dict(sid="DAT-03", name="NIFTY 5-minute trend pullback, RSI 50: price pulls back to the 50 EMA / previous-day or opening-range level with the RSI (14) under 50, then the RSI closing back above 50 buys the ATM call "
                  "(mirror: the put); stop the last 5 candles' low (high); 1:2", chan="Data Trader", video="cKKLujAdvzk", tfs=(1,), limits="L3", origin="completed")


def _dat03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A); two earlier sessions warm the 50 EMA up
    if int((b.off < 0).sum()) < 100:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    e50 = I.ema(c, 50)                                 # the moving average = the 50-period EMA (02:36; A: EMA)
    p = _prev_hlc(days, di)                            # previous day's high / low (A: the plan's level default)
    orb = _orb(day, 15)                                # the 09:15-09:30 range (A), used by candles starting at 09:30 or later
    ist = _ist_min(day)

    def levels(q):
        lv = [float(e50[q])] + ([float(p[0]), float(p[1])] if p is not None else [])
        return lv + ([float(orb[0]), float(orb[1])] if orb is not None and int(b.start[q]) >= T(9, 30) else [])

    rsi = np.asarray(I.rsi(c, 14), float)              # the RSI with one line at 50 (08:08; A: length 14)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # candles to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < 2 or not _fin(e50[j], rsi[j], rsi[j - 1]):       # one position at a time (A)
            continue
        side = 1 if c[j] > e50[j] else -1 if c[j] < e50[j] else 0     # trend by eye = side of the 50 EMA (A)
        if not side or not (side * (rsi[j] - 50) > 0 and side * (rsi[j - 1] - 50) <= 0):     # the RSI crosses the middle line back with the trend (08:43, 09:27)
            continue
        q, hit = j - 1, False
        while q >= 0 and int(b.off[q]) >= -1 and np.isfinite(rsi[q]) and side * (rsi[q] - 50) <= 0:    # the pullback = the candles the RSI spent on the other side of 50 (A)
            if any(_touches(h[q], l[q], v, side) and side * (c[j] - v) > 0 for v in levels(q)):     # it came back to a key level, and price is on the trend's side of it again (08:30)
                hit = True
            q -= 1
        if not hit:
            continue
        lows = [float(l[x] if side > 0 else h[x]) for x, _d in bars[max(0, n - 4):n + 1]]   # stop: the last 5 closed candles of today (A: an indicator cross has no signal candle)
        stop = min(lows) if side > 0 else max(lows)
        risk = side * (float(c[j]) - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, float(c[j]) + side * 2 * risk)    # a NIFTY print at the stop or at 1:2 (A) sells; else the desk's 15:14
        k = _atm_leg(ctx_, picks, "DAT-03", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


dat03, dat03_x = _place2("DAT-03")


# ── DHN-08 Dhan: 1-minute 200 EMA touch - a bullish engulfing / morning star at the touch above it buys the call, a bearish engulfing / evening star below it the put; stop the pattern's far end, 1:2, stop to cost at 1:1 ──
META_DHN08 = dict(sid="DHN-08", name="1-minute 200 EMA touch: a bullish engulfing / morning star at the touch above it buys the ATM call, a bearish engulfing / evening star below it the put; stop the pattern's far end; target 1:2; stop to cost at 1:1",
                  chan="Dhan", video="BjdeVTDnEhc", tfs=(1,), limits="L3", origin="moved+completed")

DHN08_EMA = 200                         # the 200 EMA of the 1-minute chart (05:31)
DHN08_TGT = 2.0                         # the target 1:2, his first figure (07:33)
DHN08_BE = 1.0                          # the stop to cost at 1:1, his first figure (10:59)


def _dhn08_pat(p, k, side):
    """The 1-minute pattern of side (+1 bullish, -1 bearish) whose last print is p[k], read on the one-print-a-minute candles (A, the plan's rule): the
    prints it spans, or None. Engulfing first, then the star."""
    x = [side * p[k - m] for m in range(3, -1, -1)] if k >= 3 else None      # x[0..3] = p[k-3] .. p[k], turned so a long is always "up"
    if k >= 2:
        a0, a1, a2 = side * p[k - 2], side * p[k - 1], side * p[k]
        if a1 < a0 and a2 >= a0:                       # a fall, then a rise to or above the print before the fall (06:04)
            return (k - 2, k)
    if x is not None:
        F = x[0] - x[1]
        if F > 0 and abs(x[2] - x[1]) < F / 3.0 and x[3] - x[2] > F / 2.0:   # a fall, a small move (under a third of it), a rise of over half the fall (06:04)
            return (k - 3, k)
    return None


def _dhn08_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 1, n_prev=2)                 # NIFTY's one-minute prints, two earlier sessions so the 200 EMA is warm at 09:15 (A)
    e = I.ema(b.c, DHN08_EMA)
    atr = _atr14(b)
    ist = _ist_min(day)
    p = np.asarray(b.c, float)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < DHN08_EMA or not np.isfinite(e[j]):   # one position at a time (A); the average needs 200 prints
            continue
        for side in (1, -1):
            pat = _dhn08_pat(p, j, side)
            if pat is None or int(b.off[pat[0]]) != 0:  # the whole pattern is today's prints (A)
                continue
            seg = p[pat[0]:j + 1]
            ext = float(seg.min()) if side > 0 else float(seg.max())      # the pattern's lowest (highest) print: the far end, the stop (09:14)
            E = float(e[j])
            if not side * (p[j] - E) > 0:              # long only above the 200 EMA, short only below it (05:31)
                continue
            if not (ext <= E * (1 + TOL) if side > 0 else ext >= E * (1 - TOL)):   # only on a touch: the pattern's low (high) within 0.05% of it or beyond it (A) (05:31, 03:48)
                continue
            s_in = float(p[j])
            risk = side * (s_in - ext)
            if not risk > 0 or not _stop_ok(atr, j, risk):   # the stop beyond the entry; "no big bars", small stops: not over 2 x ATR (10:48; A)
                continue
            cp = "C" if side > 0 else "P"
            key = _key(day, _atm(day, d), cp)          # the current weekly ATM call / put (02:40; A)
            if last is not None and d == busy + 1 and key == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            tgt = s_in + side * DHN08_TGT * risk       # target 1:2 (07:33)
            i_out = _spot_exit(day, d, side, ext, tgt, be_at=DHN08_BE * risk)   # a print at the stop / target; the stop to cost after 1:1 (10:59); else the desk's 15:14
            if _atm_leg(ctx_, picks, "DHN-08", day, d, side, i_out, risk) is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), key
            break


dhn08, dhn08_x = _place2("DHN-08")


# ── DHS-02 Dr. Harish shahi market expert: Stochastic (14,1,3) in the 20/80 zone with Williams %R and a reversal candle on NIFTY 5 minutes, stop its other end, 1:3 ──
META_DHS02 = dict(sid="DHS-02", name="Stochastic (14,1,3) in the 20/80 zone plus Williams %R in its zone and a reversal candle on NIFTY 5 minutes: at the candle's close buy the ATM call (put); stop its other end, 1:3",
                  chan="Dr. Harish shahi market expert", video="lFKPFlYZISg", tfs=(1,), limits="L3", origin="completed")

DHS02_ZONE = 20.0                        # Stochastic under 20 oversold, over 80 overbought (04:46)
DHS02_WR = 80.0                          # Williams %R: -80 / -20, its dotted lines (05:40)
DHS02_WARM = 30                          # at least 30 earlier 5-minute candles for the indicators (A)


def _dhs02_pats(o, h, l, c, j, n_today, side):
    """How many candles each reversal pattern ending at closed candle j has (side +1 bullish, -1 bearish), all of them today's.
    Standard definitions (A). Puts: shooting star, three black crows, evening star (11:13, 11:55); calls: hammer, bullish
    marubozu (13:20), piercing (14:03); the mirror of each is ours (A)."""
    out = []
    z = slice(j, j + 1)
    shape = _hammer if side > 0 else _star
    if bool(shape(o[z], h[z], l[z], c[z])[0]) or (bool(_marubozu(o[z], h[z], l[z], c[z])[0]) and side * (c[j] - o[j]) > 0):
        out.append(1)
    if n_today >= 1 and side * (c[j - 1] - o[j - 1]) < 0 < side * (c[j] - o[j]) and side * (o[j] - c[j - 1]) <= 0 \
            and side * (c[j] - (o[j - 1] + c[j - 1]) / 2.0) > 0:
        out.append(2)                                  # piercing: opens at or under the red close, closes above the middle of its body
    if n_today >= 2:
        b0, b1, b2 = (side * (c[q] - o[q]) for q in (j - 2, j - 1, j))
        if b0 < 0 and abs(b1) < -b0 / 3.0 and b2 > -b0 / 2.0:
            out.append(3)                              # star: a move, a candle under a third of it, then more than half of it back
        q3 = (j - 2, j - 1, j)
        if all(side * (c[q] - o[q]) > 0 and h[q] > l[q] and (c[q] - l[q] if side > 0 else h[q] - c[q]) >= 0.75 * (h[q] - l[q]) for q in q3) \
                and all(side * (c[q] - c[q - 1]) > 0 and side * (o[q] - o[q - 1]) >= 0 and side * (o[q] - c[q - 1]) <= TOL * c[q - 1] for q in q3[1:]):
            out.append(3)                              # three crows / soldiers: three in a row, each closing in its outer quarter
    return out


def _dhs02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # 5-minute chart for a small quick profit (09:35); three earlier sessions warm up (A)
    if int((b.off < 0).sum()) < DHS02_WARM:
        return
    K, _D = I.stochastic(b, 14, 1, 3)                  # Stochastic 14, smoothing 1, %D 3 (07:01)
    wr = _willr(b, 14)                                 # Williams %R (A: the platform default 14)
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    j0 = int(np.flatnonzero(b.off == 0)[0]) if bool((b.off == 0).any()) else len(c)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from 09:20 to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        # the reversal candle (or pattern) in the zone, the indicators confirming (03:12, 12:41, 14:06): both stood in the zone at the
        # close of the same candle, one of the pattern's own (A)
        side, m = 0, 0
        for sd in (1, -1):
            for m_ in _dhs02_pats(o, h, l, c, j, j - j0, sd):
                for q in range(j - m_ + 1, j + 1):
                    if _fin(K[q], wr[q]) and ((K[q] <= DHS02_ZONE and wr[q] <= -DHS02_WR) if sd > 0 else (K[q] >= 100 - DHS02_ZONE and wr[q] >= -(100 - DHS02_WR))):
                        side, m = sd, max(m, m_)
        if not side:
            continue
        s_in = float(c[j])                             # at the candle's close (A)
        stop = float(l[j - m + 1:j + 1].min() if side > 0 else h[j - m + 1:j + 1].max())   # the pattern's other end: his none, the plan's default (A)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 3 * side * risk)   # 1:3 (09:51); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "DHS-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


dhs02, dhs02_x = _place2("DHS-02")


# ── DMA-01 Dhan Marathi: NIFTY 3-minute EMA 3 / EMA 30 crossover in the direction of the hourly 50 EMA side, swing stop, 1:2, out on the opposite cross ──
META_DMA01 = dict(sid="DMA-01", name="NIFTY 3-minute EMA 3 / EMA 30 crossover with the hourly 50 EMA side: a cross down below it buys the ATM put (up above it, the call); stop the previous swing; target 1:2; out on the opposite cross",
                  chan="Dhan Marathi", video="XlpVWg-JK3c", tfs=(1,), limits="L3", origin="completed")


def _dma01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=1)                 # NIFTY 3 minutes (04:10); one earlier session warms the EMAs up (A)
    hb = _series(days, di, 60, n_prev=6)               # the hourly chart for the bias (01:54); six earlier sessions, the EMA seeded at the oldest close (A)
    if int((b.off < 0).sum()) < 60 or int((hb.off < 0).sum()) < 20:
        return
    c = np.asarray(b.c, float)
    em, ma = I.ema(c, 3), I.ema(c, 30)                 # EMA 3 and EMA 30 of the 3-minute closes (04:10)
    e50 = I.ema(np.asarray(hb.c, float), 50)           # the hourly 50 EMA (01:54)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # candles to 15:00 (his "avoid three o'clock", 07:36), 3 trades a day (A)
            break
        if j < 1 or not (np.isfinite(em[j]) and np.isfinite(ma[j]) and np.isfinite(em[j - 1]) and np.isfinite(ma[j - 1])):
            continue
        if em[j] < ma[j] and em[j - 1] >= ma[j - 1]:   # the 3 crosses below the 30 (04:22; A: known at the close)
            side = -1
        elif em[j] > ma[j] and em[j - 1] <= ma[j - 1]:
            side = 1
        else:
            continue
        k = len(hb.c) - 1                              # the last completed hourly candle at this close (A)
        while k >= 0 and not (int(hb.off[k]) < 0 or 0 <= int(hb.dec[k]) <= d):
            k -= 1
        if k < 0 or not np.isfinite(e50[k]):
            continue
        bias = 1 if hb.c[k] > e50[k] else -1 if hb.c[k] < e50[k] else 0
        if bias != side:                               # below the hourly 50 EMA: puts only; above: calls only (01:54)
            continue
        if d <= busy:                                  # one position at a time (A)
            continue
        i = d                                          # the entry is the close of the crossing candle (05:49)
        s_in = float(c[j])
        stop = _swing_stop(b, j, side, s_in)           # the previous swing: the newest 5-bar fractal beyond the entry, else the last 5 candles' extreme (06:09; A)
        risk = side * (s_in - stop) if np.isfinite(stop) else 0.0
        if not risk > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = s_in + side * 2 * risk                   # target 1:2 on NIFTY from the entry (06:34; A)
        outs = [_spot_exit(day, i, side, stop, tgt),   # a NIFTY print at the stop or the target sells
                _next_close(bars, n, lambda q, sd=side: (em[q] > ma[q] and em[q - 1] <= ma[q - 1]) if sd < 0 else (em[q] < ma[q] and em[q - 1] >= ma[q - 1]))]   # the opposite crossover at a close (07:29)
        outs = [x for x in outs if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 (A)
        kk = _atm_leg(ctx_, picks, "DMA-01", day, i, side, i_out, risk)    # the ATM option (06:17), the current weekly (A)
        if kk is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), kk


dma01, dma01_x = _place2("DMA-01")


# ── DPO-01 Dev Poswal: a 30-minute candle closing beyond the previous (green / red) candle's low (high) buys the put (call); none after 14:40; stop the signal candle's far end; 1:2 ──
META_DPO01 = dict(sid="DPO-01", name="Counter-trend break of the previous 30-minute candle on NIFTY: a 30-minute close under the previous green candle's low buys the ATM put (mirror: the call); none after 14:40; stop the signal candle's far end, 1:2",
                  chan="Dev Poswal", video="igXnLt3DNi4", tfs=(1,), limits="L3", origin="completed")

DPO01_LAST = T(14, 40)                  # the setup is not looked at after 14:40 (14:44)


def _dpo01_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 30)           # NIFTY 30-minute candles from 09:15 (A: his 30 minutes)
    ist = _ist_min(day)
    if not len(c) or int(start[0]) != T(9, 15):
        return
    trades, busy, last = 0, -1, None
    for n in range(1, len(c)):                         # the 09:15 candle has no previous candle today
        d = int(dec[n])
        if d < 0 or int(ist[d]) > DPO01_LAST or trades >= 3:   # decided at a candle's close, none after 14:40, 3 a day (14:44; A)
            break
        if int(start[n - 1]) + 30 != int(start[n]):    # the candle right before this one
            continue
        if d <= busy:                                  # one position at a time (A)
            continue
        if o[n - 1] < c[n - 1] and c[n] < l[n - 1]:    # a rise, then a 30-minute CLOSE under the previous (green) candle's low: put (14:05, 15:38)
            side = -1
        elif o[n - 1] > c[n - 1] and c[n] > h[n - 1]:  # a fall, then a close above the previous (red) candle's high: call (17:17; A: mirror)
            side = 1
        else:
            continue
        stop = float(h[n]) if side < 0 else float(l[n])   # the signal candle's other end (A)
        s_in = float(c[n])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # a NIFTY print at the stop or the 1:2 target sells; else 15:14 (A)
        k = _atm_leg(ctx_, picks, "DPO-01", day, d, side, i_out, risk)   # the current weekly ATM put / call (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


dpo01, dpo01_x = _place2("DPO-01")


# ── E2C-03 Equity2Commodity: the previous day's close equal to its high (low), that close held on NIFTY, the ATM option's close back above its own previous-session close, a 15-minute long build-up; swing stop, 1:1 ──
META_E2C03 = dict(sid="E2C-03", name="Previous day's close equal to its high (low): next day that close holds as support (resistance) on NIFTY, then the ATM option's own 5-minute close above its previous-session close with a 15-minute long build-up buys the ATM call (put); swing stop, target 1:1",
                  chan="Equity2Commodity", video="mC2up1aOoyI", tfs=(1,), limits="L3", origin="completed")


def _e2c03_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = O.previous_session(days, di)
    pr = _prev_hlc(days, di)
    if prev is None or pr is None or not day.exp:
        return
    PH, PL, PC = pr
    if PC >= PH * (1 - TOL):                           # the day before, the close equals its high (02:00; A: within 0.05%): a call day
        side = 1
    elif PC <= PL * (1 + TOL):                         # the close equals its low: the put day (02:00)
        side = -1
    else:
        return
    b = _series(days, di, 5, n_prev=0)                 # NIFTY's 5-minute candles of today (A)
    bars = _closed_today(b)
    if not bars or int(b.start[bars[0][0]]) != T(9, 15):
        return                                         # a day whose first 5-minute candle is not 09:15 is not traded (A)
    ist = _ist_min(day)
    cp = "C" if side > 0 else "P"
    held = False                                       # the level has been tested and respected on NIFTY (06:22; A)
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY:               # entries to 15:00 (A)
            return
        c = float(b.c[j])
        if side * (c - PC) < 0:                        # a 5-minute close through the level: the strategy is dropped for the day (03:05; A)
            return
        if side * (c - PC) > 0 and _touches(float(b.h[j]), float(b.l[j]), PC, side):
            held = True                                # a candle touching the level (within 0.05%) and closing back on the trade side (06:22; A)
        if not held:
            continue
        key = _key(day, _atm(day, d), cp)              # the current weekly expiry's ATM option of the side, picked at this minute (A)
        if key is None or key not in prev.q:
            continue                                   # no previous-session quotes for that contract: no signal on this candle (A)
        qc = _pbars(prev, key, 5)[3]
        qc = qc[np.isfinite(qc)]
        if not len(qc):
            continue
        base = float(qc[-1])                           # that contract's previous-session close: its last candle, the 15:30 quote included (07:27; A)
        po, ph_, pl_, pc_, pdec, pst, pv = _pbars(day, key, 5)
        n = np.flatnonzero(pst == b.start[j])
        if not len(n) or not (0 <= int(pdec[n[0]]) <= d):
            continue
        if not pc_[n[0]] > base:                       # the option's candle closes above the previous day's close (07:27)
            continue
        if int(ist[d]) - 15 < T(9, 15):
            continue                                   # a full 15 minutes of today's quotes are needed (A)
        i0 = _idx(day, int(ist[d]) - 15)               # the 15-minute long build-up: premium and open interest both up over the last 15 minutes (10:17; A)
        if i0 < 0 or i0 >= d:
            continue
        m = _mids(day, key)
        if not (np.isfinite(m[d]) and np.isfinite(m[i0]) and m[d] > m[i0] and _oi_change(day, key, i0, d) > 0):
            continue
        stop = _swing_stop(b, j, side, c)              # the swing that formed (07:38; A: the plan's swing stop)
        risk = side * (c - stop)
        if not (np.isfinite(stop) and risk > 0):
            continue
        i_out = _spot_exit(day, d, side, stop, c + side * risk)   # a NIFTY print at the stop, or as far the other way (10:00); else the desk's 15:14
        _atm_leg(ctx_, picks, "E2C-03", day, d, side, i_out, risk)
        return                                         # one trade a day (A)


e2c03, e2c03_x = _place2("E2C-03")


# ── ECU-02 Ecom Udaan: 9:15 scalp on NIFTY 5 minutes, a candle closes beyond the first candle, the first print beyond that confirmation candle's extreme buys, stop its other end, 1:2, one trade a day ──
META_ECU02 = dict(sid="ECU-02", name="9:15 scalp on NIFTY 5 minutes: a candle closes beyond the first candle's high (low); the first print beyond that confirmation candle's extreme buys the ATM call (put); stop its other end, 1:2, one trade a day",
                  chan="Ecom Udaan", video="-EX_QauPRYA", tfs=(1,), limits="L3", origin="completed")

ECU02_HUGE = 100.0                      # a first candle over 100 NIFTY points is too big (04:56)


def _ecu02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (03:43)
    bars = _closed_today(b)
    if not bars or int(b.start[bars[0][0]]) != T(9, 15):
        return
    j0 = bars[0][0]
    fo, fh, fl, fc = (float(x[j0]) for x in (b.o, b.h, b.l, b.c))
    if fh - fl > ECU02_HUGE or bool(_doji(fo, fh, fl, fc)):     # skip a huge first candle (04:56) and a doji (05:24; A: body at most 10% of its range)
        return
    ist = _ist_min(day)
    cside, chi, clo = 0, 0.0, 0.0                      # the confirmation candle: its side and its high / low
    ptr = 1                                            # the first candle (09:15, 07:23) sets the range; later candles are read from the next one
    for i in range(bars[0][1] + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY:               # entries to 15:00 (A)
            return
        s = float(day.spot[i])
        if cside and np.isfinite(s):                   # the first print beyond the CLOSED confirmation candle's extreme enters (07:40, 10:48; A: a stop-order entry)
            lvl, stop = (chi, clo) if cside > 0 else (clo, chi)     # stop: the confirmation candle's other end (07:46)
            if cside * (s - lvl) > 0:
                risk = cside * (s - stop)
                if not risk > 0:
                    return
                tgt = s + cside * 2 * risk             # target 1:2 on NIFTY (11:53), measured from the entry print (A)
                i_out = _spot_exit(day, i, cside, stop, tgt)    # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
                _atm_leg(ctx_, picks, "ECU-02", day, i, cside, i_out, risk)    # the current weekly ATM call / put (A)
                return                                 # one trade a day (A: the first of his one to two, 12:44)
        while ptr < len(bars) and bars[ptr][1] <= i:   # candles that have closed by this print are known from the next print on
            j = bars[ptr][0]
            c = float(b.c[j])
            if c > fh:                                 # a close above the first candle's high: the (new) call confirmation candle (07:30; A: the later one replaces)
                cside, chi, clo = 1, float(b.h[j]), float(b.l[j])
            elif c < fl:                               # a close below the first candle's low: the put one (10:48)
                cside, chi, clo = -1, float(b.h[j]), float(b.l[j])
            else:
                cside = 0                              # closed back inside the first candle: cancelled, the search restarts (A)
            ptr += 1


ecu02, ecu02_x = _place2("ECU-02")


# ── ECU-03 Ecom Udaan: expiry-day 2 PM box on NIFTY 5 minutes - the candles from 1:00 to 2:00 pm (narrow, no big move); the first later 5-minute close beyond them buys the ATM option; stop half the premium, target 2x ──
META_ECU03 = dict(sid="ECU-03", name="Expiry-day 2 PM box on NIFTY 5 minutes: the candles from 1:00 to 2:00 pm (narrow, no big morning move); the first later 5-minute close beyond them buys the ATM call (put); stop half the premium, target 2x premium",
                  chan="Ecom Udaan", video="iSrz8uz0MJY", tfs=(1,), limits="L3", origin="completed")

ECU03_STOP = 0.50                       # the stop is at most 50% of the premium (10:06)
ECU03_TGT = 1.00                        # target two times the premium = +100% (09:59; A: the first of two to three times)
ECU03_PAST = 5                          # narrow = under the average range of the same candles of the previous 5 sessions (09:21; A: the plan's 'narrow' default)
ECU03_MOVE = 0.015                      # a morning run of 1.5% or more of the previous close skips the day (05:36; A: the first number)


def _ecu03_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] != day.date:          # expiry day only (04:57)
        return
    b = _series(days, di, 5, n_prev=ECU03_PAST)        # NIFTY 5 minutes (08:15)
    prev = _prev_hlc(days, di)
    if prev is None:
        return
    bars = _closed_today(b)
    ist = _ist_min(day)
    box = [(j, d) for j, d in bars if T(13, 0) <= int(b.start[j]) <= T(14, 0)]
    if len(box) != 13:                                 # from the 1:00 candle to the 2:00 candle, both included, all closed (08:41, 08:57)
        return
    bh = max(float(b.h[j]) for j, _d in box)           # the box: highest high and lowest low of these candles (08:41)
    bl = min(float(b.l[j]) for j, _d in box)
    past = []                                          # the same box of each of the previous 5 sessions
    for off in range(-ECU03_PAST, 0):
        k = np.flatnonzero((b.off == off) & (b.start >= T(13, 0)) & (b.start <= T(14, 0)))
        if len(k) == 13:
            past.append(float(b.h[k].max()) - float(b.l[k].min()))
    if len(past) < 3 or not (bh - bl < float(np.mean(past))):    # narrow box only (09:21; A: narrower than the average of the previous 5 sessions' boxes, at least 3 known)
        return
    morning = [(float(b.h[j]), float(b.l[j])) for j, _d in bars if int(b.start[j]) <= T(14, 0)]
    if (max(x[0] for x in morning) - min(x[1] for x in morning)) >= ECU03_MOVE * float(prev[2]):   # no trade after a 1.5% morning run (05:36; A: day's range up to the box's end over the previous close)
        return
    for j, d in bars:
        if int(b.start[j]) <= T(14, 0):                # nothing before 2 pm (09:29); the 2:00 candle is the box's last (08:57)
            continue
        if int(ist[d]) >= B2_LAST_ENTRY:               # entries to 15:00 (A)
            return
        c = float(b.c[j])
        side = 1 if c > bh else (-1 if c < bl else 0)  # the first 5-minute candle that CLOSES beyond the box (10:29, 12:17; A: a plain break is a close); call above BH, put below BL
        if side == 0:
            continue
        # the ATM option decided at the close; stop 50% (10:06), target 2x the premium (09:59); VWAP test dropped (A)
        _atm_leg(ctx_, picks, "ECU-03", day, d, side, None, 0.0, stop_frac=ECU03_STOP, target_frac=ECU03_TGT)
        return                                         # one trade a day (A)


ecu03, ecu03_x = _place3("ECU-03")


# ── ETR-01 Eziway Trading: standard daily pivots on NIFTY 5 minutes - the first print touching a support buys the ATM call (a resistance, the put); 50 EMA side, stop the last 5 candles' extreme, target the next pivot ──
META_ETR01 = dict(sid="ETR-01", name="Standard daily pivot points on NIFTY 5 minutes: the first print touching a pivot support buys the ATM call (a resistance, the put) at the touch; trend side by 50 EMA, stop the last 5 candles' extreme, target the next pivot",
                  chan="Eziway Trading", video="BrZxJqXsfMs", tfs=(1,), limits="L3", origin="completed")

ETR01_ZONE = 5.0                        # the level is a zone of 5 points (04:34; A: the first of 5-10)
ETR01_LAST = 5                          # the stop: the last 5 closed candles of today (A: the plan's stop for a signal with no candle)


def _etr01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    if prev is None:
        return
    lv = _classic(*prev)                                # standard pivots from the previous session (00:48; A: P, R1-R3, S1-S3)
    levels = sorted(lv.values())
    b = _series(days, di, 5, n_prev=1)                 # the 5-minute chart (03:10); the 50 EMA warms up on the previous session
    ist = _ist_min(day)
    if not len(day.t) or int(ist[0]) != T(9, 15) or int((b.off < 0).sum()) < 60:
        return
    trend = _trend50(b.c)                              # +1 above its 50 EMA (calls only), -1 below (puts only) (10:01; A: the plan's trend rule)
    big = _big(b.o, b.h, b.l, b.c)                     # a very big candle: do nothing (10:13; A: the plan's big candle)
    bars = _closed_today(b)
    n, sp = -1, float("nan")                           # n: the newest closed candle known to the prints being tested; sp: the print before
    used = set()                                       # a level is used once a day (A)
    trades, busy, last = 0, -1, None
    for i in range(len(day.t)):
        if trades >= 3 or int(ist[i]) >= B2_LAST_ENTRY:   # entries to 15:00, 3 trades a day (A)
            break
        s = float(day.spot[i])
        if np.isfinite(s):
            if n >= 0 and i > busy and not big[bars[n][0]]:        # from the first closed candle on; one position at a time (A); not after a very big candle (10:13)
                for name, L in lv.items():
                    if name in used:
                        continue
                    # support: the print before was above the zone (price comes down to it), this print is in the zone and not more than 0.05% under the level (A)
                    # resistance: the print before was under the zone, this print in it and not more than 0.05% over the level (A)
                    sup = sp > L + ETR01_ZONE and L * (1 - TOL) <= s <= L + ETR01_ZONE
                    res = sp < L - ETR01_ZONE and L - ETR01_ZONE <= s <= L * (1 + TOL)
                    side = 1 if sup else (-1 if res else 0)
                    if side == 0 or side != int(trend[bars[n][0]]):    # buy at a support (10:34) only above the 50 EMA, the put at a resistance only below it (A)
                        continue
                    last5 = [j for j, _d in bars[max(0, n - ETR01_LAST + 1):n + 1]]
                    stop = min(float(b.l[j]) for j in last5) if side > 0 else max(float(b.h[j]) for j in last5)    # (A)
                    risk = side * (s - stop)
                    if not risk > 0:                   # a stop not beyond the entry: skip the signal (A)
                        continue
                    nxt = [x for x in levels if side * (x - L) > 0]    # the next pivot beyond the level in the trade's direction (04:53)
                    nxt = (min(nxt) if side > 0 else max(nxt)) if nxt else None
                    tgt = nxt if (nxt is not None and side * (nxt - s) >= risk) else s + side * 2 * risk    # none, or nearer than the stop: 1:2 (A)
                    cp = "C" if side > 0 else "P"
                    if last is not None and i == busy + 1 and _key(day, _atm(day, i), cp) == last:
                        continue                       # the desk cannot buy back a contract in the minute its sale fills
                    i_out = _spot_exit(day, i, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
                    k = _atm_leg(ctx_, picks, "ETR-01", day, i, side, i_out, risk)    # the current weekly ATM call / put (A)
                    if k is None:
                        continue
                    used.add(name)
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k
                    break
            sp = s
        while n + 1 < len(bars) and bars[n + 1][1] <= i:   # candles that closed on this print are known from the next print on
            n += 1


etr01, etr01_x = _place2("ETR-01")


# ── GGY-01 Go Gyan: EMA 5 / 9 cross, then a hammer (inverted hammer) touching an EMA within 8 candles: its close enters, stop beyond it, 1:5 ──
META_GGY01 = dict(sid="GGY-01", name="EMA 5 / 9 cross, then a hammer (after bullish cross) or inverted hammer (after bearish cross) touching an EMA "
                  "within 8 candles: its close enters; stop beyond it, target 1:5; 3-minute candles", chan="Go Gyan - తెలుగు",
                  video="ZTdEx2Dy-Bk", tfs=(1,), limits="L3", origin="moved+completed")

GGY01_WITHIN = 8                        # the pattern within 7-8 candles of the cross (05:51; A: 8)
GGY01_TGT = 5.0                         # target 1:5 (07:59)
GGY01_MIN_RISK = 4.0                    # a stop under 4 points is widened to 4 (A)
GGY01_MAX_TRADES = 2                    # "two or three trades" (14:16; A: the first figure)


def _ggy01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=2)                 # 3-minute candles (A: wick patterns are read on 3 minutes); two earlier sessions warm the EMAs
    if int((b.off < 0).sum()) < 40:
        return
    e5, e9 = I.ema(b.c, 5), I.ema(b.c, 9)              # EMA 5 and EMA 9 (02:12)
    ist = _ist_min(day)
    ham, star = _hammer(b.o, b.h, b.l, b.c), _star(b.o, b.h, b.l, b.c)
    cross, cside, used = -1, 0, True                   # the latest cross of today: its candle, its side; used = it has given its trade (A)
    trades, busy, last = 0, -1, None
    day0 = int(np.argmax(b.off == 0))
    for j, d in _closed_today(b):
        if j < 1 or not (np.isfinite(e5[j]) and np.isfinite(e9[j]) and np.isfinite(e5[j - 1]) and np.isfinite(e9[j - 1])):
            continue
        if e5[j] > e9[j] and e5[j - 1] <= e9[j - 1]:    # the EMAs cross over: bullish (05:07); a new cross cancels the old one (A)
            cross, cside, used = j, 1, False
        elif e5[j] < e9[j] and e5[j - 1] >= e9[j - 1]:  # bearish
            cross, cside, used = j, -1, False
        if cross < day0 or used or not 1 <= j - cross <= GGY01_WITHIN:   # candles 1..8 after the cross (05:51)
            continue
        if int(ist[d]) < T(9, 30):                      # from 09:30 (A)
            continue
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= GGY01_MAX_TRADES:   # to 15:00; two trades a day (A)
            break
        side = cside
        shape = ham[j] if side > 0 else star[j]         # hammer after a bullish cross, inverted hammer after a bearish one (05:51)
        if not shape:
            continue
        if not (float(b.l[j]) <= float(e5[j]) <= float(b.h[j]) or float(b.l[j]) <= float(e9[j]) <= float(b.h[j])):
            continue                                    # it touches the EMA 5 or the EMA 9 (05:07)
        used = True                                     # each cross gives one trade at most (A), taken or not
        if d <= busy:                                   # one position at a time (A)
            continue
        s_in = float(b.c[j])                            # he enters at the pattern candle's close (07:59)
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # just beyond the candle (07:59; A: exactly its low / high)
        if side * (s_in - stop) < GGY01_MIN_RISK:       # (A) at least 4 points
            stop = s_in - side * GGY01_MIN_RISK
        risk = side * (s_in - stop)
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                    # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + side * GGY01_TGT * risk)   # stop, or 1:5 (07:59); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "GGY-01", day, d, side, i_out, risk)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


ggy01, ggy01_x = _place2("GGY-01")


# ── GYA-01 Gyanwithadesh: NIFTY trendline break and retest on 5 minutes - every retest candle closing back beyond the line buys the ATM put (call), stop its other end, 1:4 ──
META_GYA01 = dict(sid="GYA-01", name="NIFTY trendline break-down and retest on 5 minutes: after a close through the line, each retest candle closing back beyond it buys the ATM put (call for a break-up); stop its other end; target 1:4",
                  chan="Gyanwithadesh", video="E1PqqpJFRVU", tfs=(1,), limits="L3", origin="completed")

GYA01_TGT = 4.0                         # target 1:4, the first of "1:4 1:5" (01:30)
GYA01_MIN_RISK = 5.0                    # a 'small stop': under 5 NIFTY points is skipped (A)


def _gya01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # 5 minutes (A); today and the previous session for the line's fractals
    bars = _closed_today(b)
    ist = _ist_min(day)
    pend = {}                                          # side -> (fractal q1, p1, q2, p2) of the line that broke, its retest still awaited
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        for side in (-1, 1):
            if side in pend:                           # the retest of the line that broke: a candle back at it (within 0.05%) closing back beyond it (00:19, 01:19)
                (q2, p2), (q1, p1) = pend[side]
                L_ = p2 + (p2 - p1) / (q2 - q1) * (j - q2)    # the same line, extended to this candle (A)
                if side * (float(b.c[j]) - L_) <= 0:
                    del pend[side]                     # a close back through the line cancels the setup (A)
                    # (a close through the line may itself be a new break below: handled by the break test)
                elif _touches(float(b.h[j]), float(b.l[j]), L_, side):
                    if d <= busy:                      # every retest is an entry, until a close back through the line (01:38, 05:40); one position at a time (A)
                        continue
                    c = float(b.c[j])                  # entry at the retest candle's close (01:19)
                    stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the candle's other end (03:42)
                    risk = side * (c - stop)
                    if not risk >= GYA01_MIN_RISK:     # no 'small' stop of at least 5 points: no trade (A)
                        continue
                    cp = "C" if side > 0 else "P"
                    key = _key(day, _atm(day, d), cp)  # the current weekly ATM option (A)
                    if last is not None and d == busy + 1 and key == last:
                        continue                       # the desk cannot buy back a contract in the minute its sale fills
                    i_out = _spot_exit(day, d, side, stop, c + side * GYA01_TGT * risk)   # a print at the stop or at 1:4; else the desk's 15:14 (01:30)
                    if _atm_leg(ctx_, picks, "GYA-01", day, d, side, i_out, risk) is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), key
                    continue
            if _tl_break(b, j, side):                  # the break: a close through the line (00:19, 00:27); side -1 = a rising line broken down (the put)
                pend[side] = tuple(_frac_list(b, j - 1, side > 0)[:2])


gya01, gya01_x = _place2("GYA-01")


# ── GYA-02 Gyanwithadesh: a rejection candle at the rising trend line of the ATM option's own 5-minute chart buys that option at its close, stop the candle's low, 1:4 ──
META_GYA02 = dict(sid="GYA-02", name="Trend line on the option's own 5-minute chart: a candle that dips to the rising line through the ATM call's (put's) last two swing lows and closes back above it buys that option; "
                  "stop the candle's low; target 1:4", chan="Gyanwithadesh", video="E1PqqpJFRVU", tfs=(1,), limits="L3", origin="completed")

GYA02_TGT = 4.0                         # target 1:4, the first of "1:4 1:5" (01:30)


class _gya02_N:                          # the option's own candles as the head's _frac_list wants them (.h, .l)
    pass


def _gya02_next(day, key, ist, i, f):
    """The row an order decided at snapshot i fills: the contract's next quote (f = ask or bid) in a later minute (None: none yet)."""
    return next((y for y in range(i + 1, len(day.t)) if np.isfinite(f(day, key, y)) and int(ist[y]) > int(ist[i])), None)


def _gya02_exit(day, key, x, stop, tgt):
    """The first snapshot after the fill at row x at which the option trades at or under the stop, or at or over the target (its own chart: mid prices)."""
    m = _mids(day, key)
    for y in range(x + 1, len(day.t)):
        s = float(m[y])
        if np.isfinite(s) and (s <= stop or s >= tgt):
            return y
    return None


def _gya02_line(ns, q):
    """The rising line through the option's last two confirmed 5-bar swing lows, read at candle q; NaN when the newer low is not the higher one."""
    fr = _frac_list(ns, q - 1, False)[:2]
    if len(fr) < 2 or not fr[0][1] > fr[1][1]:
        return float("nan")
    (q2, p2), (q1, p1) = fr
    return p2 + (p2 - p1) / (q2 - q1) * (q - q2)


def _gya02_ctx(ctx_, picks, days, di):
    day = days[di]
    if not len(day.t) or not day.exp:
        return
    b = _series(days, di, 5, n_prev=0)                 # NIFTY's 5-minute candles only give the clock (A: 5 minutes)
    ist = _ist_min(day)
    charts = {}

    def chart(key):
        if key not in charts:
            o, h, l, c, dec, start, _v = _pbars(day, key, 5)   # the option's own 5-minute candles of today (02:30)
            ns = _gya02_N()
            ns.h, ns.l = h, l
            charts[key] = (l, c, dec, {int(s): q for q, s in enumerate(start)}, ns)
        return charts[key]

    trades, busy, free = 0, -1, {}
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:        # entries to 15:00, 3 a day (A)
            break
        if d <= busy:                                          # one position at a time (A)
            continue
        for side in (1, -1):                                   # calls and puts alike (07:30); the call first when both fire (A)
            key = _key(day, _atm(day, d), "C" if side > 0 else "P")     # the ATM call / put at that minute (A)
            if key is None or d <= free.get(key, -1):
                continue
            l, c, dec, at, ns = chart(key)
            q = at.get(int(b.start[j]))                        # the option's candle of the same five minutes
            if q is None or not 0 <= int(dec[q]) <= d:
                continue
            v = _gya02_line(ns, q)                             # the rising trend line on its chart (03:08; A: its last two swing lows)
            if not np.isfinite(v) or not l[q] <= v < c[q]:     # the rejection candle: down to the line and a close back above it (03:27; A)
                continue
            a, stop = float(ask(day, key, d)), float(l[q])     # the stop is that candle's low (03:42)
            if not (np.isfinite(a) and a > stop):
                continue
            size = min(max((a - stop) / a, MIN_RISK_FRAC), 1.0)    # sized on the stop as it stands at the decision (A)
            x = _gya02_next(day, key, ist, d, ask)             # bought at the next recorded ask
            if x is None:                                      # not filled yet: decided now, the exit follows once it is
                _leg(ctx_, picks, "GYA-02", day, key, day.t[d], None, frac=0.5, risk_frac=size)
                return
            E = float(ask(day, key, x))
            i_out = _gya02_exit(day, key, x, stop, E + GYA02_TGT * max(E - stop, 0.05))   # 1:4 on the option's price (01:30); else the desk's 15:14
            _leg(ctx_, picks, "GYA-02", day, key, day.t[d], None if i_out is None else day.t[i_out], frac=0.5, risk_frac=size)
            trades += 1
            busy = i_out if i_out is not None else len(day.t)
            y = None if i_out is None else _gya02_next(day, key, ist, i_out, bid)
            free[key] = len(day.t) if y is None else y         # the desk cannot buy back a contract in the minute its sale fills
            break


gya02, gya02_x = _place2("GYA-02")


# ── GYO-01 Gain yourself: the Aroon oscillator (14) crossing its middle line on NIFTY 5 minutes; the cross candle must be green (red), the first later close beyond it buys, stop its other end, 1:1 ──
META_GYO01 = dict(sid="GYO-01", name="Aroon oscillator (14) crossing its middle line on NIFTY 5 minutes: the cross candle must be green (red); the first later candle whose body closes above its high (below its low) buys the ATM call (put); stop its other end, 1:1; until 12:30; one trade",
                  chan="Gain yourself", video="5doskiyPvVE", tfs=(1,), limits="L3", origin="completed")

GYO01_N = 14                             # Aroon length (A: the platform default)
GYO01_LAST = T(12, 30)                   # no entry from 12:30 (02:17)
GYO01_WARM = 30                          # at least 30 earlier 5-minute candles for the oscillator (A)


def _gyo01_aroon(b, n: int = GYO01_N):
    """Aroon oscillator = Aroon up - Aroon down (A: -100..100, zero the middle line): up = 100 x (n - candles since the highest high of
    the last n + 1 candles) / n, down likewise for the lowest low; the newest of equal extremes counts. NaN while warming up."""
    h, l = np.asarray(b.h, float), np.asarray(b.l, float)
    out = np.full(len(h), np.nan)
    for j in range(n, len(h)):
        wh, wl = h[j - n:j + 1], l[j - n:j + 1]
        since_h = n - int(np.flatnonzero(wh == wh.max())[-1])           # candles since the highest high (window index 0..n)
        since_l = n - int(np.flatnonzero(wl == wl.min())[-1])
        out[j] = 100.0 * (since_l - since_h) / n                        # up - down = 100 x (since_l - since_h) / n
    return out


def _gyo01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (01:19); three earlier sessions warm up (A)
    if int((b.off < 0).sum()) < GYO01_WARM:
        return
    osc = _gyo01_aroon(b)                              # the Aroon oscillator (01:26), only its middle line (04:31)
    bars, ist = _closed_today(b), _ist_min(day)
    if not bars:
        return
    mark = None                                        # (side, level, stop) of the marked candle still live
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= GYO01_LAST or trades >= 2:   # entries until 12:30 (02:17)
            break
        if j < 1 or not (np.isfinite(osc[j]) and np.isfinite(osc[j - 1])):
            continue
        c = float(b.c[j])
        x = 1 if osc[j - 1] <= 0 < osc[j] else (-1 if osc[j - 1] >= 0 > osc[j] else 0)    # the line crosses the middle line on this candle
        if x:                                          # a cross ends the old mark (A); the new one counts only on a green (red) candle (03:59, 06:40)
            mark = (x, float(b.h[j]), float(b.l[j])) if x > 0 else (x, float(b.l[j]), float(b.h[j]))
            if x * (c - float(b.o[j])) <= 0:
                mark = None
            continue
        if mark is None or mark[0] * (c - mark[1]) <= 0:   # a later candle whose BODY is beyond the marked candle's high (low); a wick alone is no entry (09:06, 09:44)
            continue
        side, _lvl, stop = mark
        mark = None                                    # a mark is used up by its first break, also while a trade hides it (A)
        if d <= busy or (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):
            continue
        risk = side * (c - stop)                       # the stop at the marked candle's other end (05:22)
        i_out = _spot_exit(day, d, side, stop, c + side * risk)    # 1:1 (02:33); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "GYO-01", day, d, side, i_out, risk)   # the entry in the candle that gives the breakout: at its close (08:10; A); the current weekly ATM option (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            if not (i_out is not None and side * (float(day.spot[i_out]) - stop) <= 0):
                trades = 2                             # one trade a day; a second only after a stop-out (02:25)


gyo01, gyo01_x = _place2("GYO-01")


# ── HMA-05 Himanshu Arora: 5 / 15 / 50 EMAs aligned and rising, ADX (14) over 20, Stochastic RSI in the extreme zone on NIFTY 5 minutes; out on the 5 / 15 cross or a falling ADX ──
META_HMA05 = dict(sid="HMA-05", name="5 / 15 / 50 EMAs aligned and rising, ADX (14) above 20, Stochastic RSI overbought (oversold for puts) on the 5-minute chart: buy the ATM call; out when the 5 EMA crosses the 15 EMA or ADX falls",
                  chan="Himanshu Arora", video="kehE8z6WHhg", tfs=(1,), limits="L3", origin="moved+completed")

HMA05_WARM = 60                          # at least 60 earlier 5-minute candles: the 50 EMA, ADX and Stochastic RSI are defined (A)
HMA05_SLOPE = 3                          # "sloping up" = higher than 3 candles ago (A)


def _hma05_stochrsi(c, n: int = 14, s: int = 3):
    """%K of the Stochastic RSI (14, 14, 3, 3): RSI 14 of the closes, its place in its own 14-candle range (0-100), averaged
    over 3 candles (%K). NaN until the full length exists."""
    r = I.rsi(c, n)
    r[:n] = np.nan
    lo, hi = I.lowest(r, n), I.highest(r, n)
    k = np.full(len(r), np.nan)
    a = 2 * n - 1
    if len(r) >= a + s:
        with np.errstate(invalid="ignore", divide="ignore"):
            raw = np.where(hi[a:] > lo[a:], 100.0 * (r[a:] - lo[a:]) / (hi[a:] - lo[a:]), 50.0)
        k[a:] = I.sma(raw, s)
    return k


def _hma05_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # his 5-minute chart (00:02:52; A: NIFTY); two earlier sessions warm it (A)
    if int((b.off < 0).sum()) < HMA05_WARM:
        return
    e5, e15, e50 = I.ema(b.c, 5), I.ema(b.c, 15), I.ema(b.c, 50)   # the 5, 15 and 50 averages (02:52; A: exponential)
    adx, _p, _m = I.adx(b, 14)                          # ADX 14 (A: the platform default)
    sk = _hma05_stochrsi(b.c)                           # Stochastic RSI 14, 14, 3, 3 (A: the platform default)
    n_ = len(b.c)
    up = np.zeros(n_, bool)
    dn = np.zeros(n_, bool)
    for j in range(HMA05_SLOPE, n_):
        if not np.all(np.isfinite([e5[j], e15[j], e50[j], e50[j - HMA05_SLOPE], adx[j], sk[j]])):
            continue
        rise = e5[j] > e5[j - 3] and e15[j] > e15[j - 3] and e50[j] > e50[j - 3]   # all three sloping upward (03:42; A)
        fall = e5[j] < e5[j - 3] and e15[j] < e15[j - 3] and e50[j] < e50[j - 3]
        up[j] = e5[j] > e15[j] > e50[j] and rise and adx[j] > 20 and sk[j] > 80      # buy: aligned, ADX over 20 (09:14), overbought (05:01; A: over 80)
        dn[j] = e5[j] < e15[j] < e50[j] and fall and adx[j] > 20 and sk[j] < 20      # sell: the mirror, oversold (07:09; A: under 20)
    cond = np.where(up, 1, np.where(dn, -1, 0))
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes to 15:00, 3 trades a day (A)
            break
        side = int(cond[j])
        if not side or d <= busy:                      # one position at a time (A)
            continue
        if cond[j - 1] == side:                        # the moment all of them hold (04:43; A: not all true on the candle before)
            continue
        s_in = float(b.c[j])                           # bought at the signal candle's close (A)
        lows = [float(b.l[q] if side > 0 else b.h[q]) for q, _d in bars[max(0, n - 4):n + 1]]   # last 5 closed candles of today (A)
        stop = min(lows) if side > 0 else max(lows)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_stp = _first(day, d, len(day.t) - 1, lambda s, st=stop: side * (s - st) <= 0)   # stop hit on a NIFTY print (A)
        i_x = _next_close(bars, n, lambda k: side * (e5[k] - e15[k]) < 0                  # 5 EMA back across the 15 (06:41)
                          or (np.isfinite(adx[k]) and adx[k] < adx[k - 1]))               # or ADX lower than on the candle before (06:49; A)
        outs = [x for x in (i_stp, i_x) if x is not None]
        i_out = min(outs) if outs else None            # whichever comes first; else the desk's 15:14 (A)
        k_ = _atm_leg(ctx_, picks, "HMA-05", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


hma05, hma05_x = _place2("HMA-05")


# ── ITR-01 Intraday trader: Renko (brick = ATR 14) with an 8 and a 13 average on NIFTY; two same-colour bricks with the black over (under) the red buy the ATM call (put); the red line is the stop and trails ──
META_ITR01 = dict(sid="ITR-01", name="Renko (brick = ATR 14) with an 8 and a 13 moving average: black 8 above red 13 and two green bricks buys the ATM call at the third brick (black below red and two red bricks, the put); the red line is the stop and trails",
                  chan="Intraday trader", video="lKNFzkriHig", tfs=(1,), limits="L3", origin="moved+completed")

ITR01_FAST, ITR01_SLOW = 8, 13                         # the black 8 and the red 13 (08:23)


def _itr01_events(prev_day, day, B):
    """The Renko of NIFTY's one-minute prints, started at the previous session's first print and carried through today with
    the brick size B (A). Returns {snapshot i of today: [(side, brick close, sma8, sma13, run length)]}, bricks in order.
    A green brick forms when a print is at least B above the last brick's top, a red one when it is at least B below its
    bottom; a jump forms several bricks at once (it counts as broken)."""
    ev = {}
    top = bot = None
    closes, col, run = [], 0, 0
    for dd, today in ((prev_day, False), (day, True)):
        for i in range(len(dd.t)):
            s = float(dd.spot[i])
            if not np.isfinite(s):
                continue
            if top is None:
                top = bot = s
                continue
            while True:
                if s >= top + B:
                    side, c_, top, bot = 1, top + B, top + B, top
                elif s <= bot - B:
                    side, c_, top, bot = -1, bot - B, bot, bot - B
                else:
                    break
                run = run + 1 if side == col else 1
                col = side
                closes.append(c_)
                if today and len(closes) >= ITR01_SLOW:
                    ev.setdefault(i, []).append((side, c_, float(np.mean(closes[-ITR01_FAST:])),
                                                 float(np.mean(closes[-ITR01_SLOW:])), run))
    return ev


def _itr01_ctx(ctx_, picks, days, di):
    if di < 1:
        return
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # his 5-minute chart; ATR 14 sets the brick (08:18)
    prev = np.flatnonzero(b.off == -1)
    if not len(prev):
        return
    atr = _atr14(b)
    a = float(atr[prev[-1]])                           # ATR (14) of the 5-minute candles at the previous session's close (A)
    if not np.isfinite(a) or a <= 0:
        return
    B = max(round(a / 0.05) * 0.05, 0.05)              # rounded to 0.05, fixed for the day (A)
    ev = _itr01_events(days[di - 1], day, B)
    ist = _ist_min(day)
    n = len(day.t)
    trades, busy, last = 0, -1, None
    for i in range(n):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        if i not in ev or i <= busy or int(ist[i]) < T(9, 20):   # from the first brick after 09:20 (A); one position at a time (A)
            continue
        pick = None
        for q, (side, c_, f_, sl_, run) in enumerate(ev[i]):
            if run == 2 and side * (f_ - sl_) > 0:     # the second brick of a colour with the black over (under) the red (09:19, 09:44)
                pick = (q, side, sl_)                  # = the start of the third brick (A: the print that completes the second)
                break
        if pick is None:
            continue
        q, side, stop0 = pick
        s_in = float(day.spot[i])
        risk = side * (s_in - stop0)                   # the stop: the red line, 13 (10:55)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        stop, i_out = stop0, None                      # no target: he holds and trails until the line is hit (09:16, 11:39)
        for e in ev[i][q + 1:]:                        # bricks formed by the same print move the stop (A)
            stop = max(stop, e[3]) if side > 0 else min(stop, e[3])
        for m in range(i + 1, n):
            s = float(day.spot[m])
            if not np.isfinite(s):
                continue
            if side * (s - stop) <= 0:                 # a print at or through the line sells (10:55, 11:39)
                i_out = m
                break
            for e in ev.get(m, ()):                    # then the new bricks move the line: up (down for a put), never back (11:39)
                stop = max(stop, e[3]) if side > 0 else min(stop, e[3])
        k = _atm_leg(ctx_, picks, "ITR-01", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


itr01, itr01_x = _place2("ITR-01")


# ── MAR-01 Market Mirror Trading: a 5-minute close beyond the morning 30-minute doji's body edge, stop the other body edge, 1:2 ──
META_MAR01 = dict(sid="MAR-01", name="Break of the morning 30-minute doji's body on NIFTY: a 5-minute close above its body high buys the ATM call, "
                  "below its body low the put; stop the other body edge, target 1:2", chan="Market Mirror Trading",
                  video="S4S7HsINRBU", tfs=(1,), limits="L3", origin="completed")

MAR01_LAST_DOJI = T(14, 30)             # the doji candle must have closed by 14:30, else no trade that day (A)


def _mar01_ctx(ctx_, picks, days, di):
    day = days[di]
    b30 = _series(days, di, 30, n_prev=0)              # the level candles are 30 minutes (11:21; A)
    b5 = _series(days, di, 5, n_prev=0)                # the break is read on 5 minutes (A)
    ist = _ist_min(day)
    bars30, bars5 = _closed_today(b30), _closed_today(b5)
    if not bars30 or not bars5 or int(b5.start[bars5[0][0]]) != T(9, 15):
        return
    dj = _doji(b30.o, b30.h, b30.l, b30.c)
    jd = None
    for j, d in bars30:                                # the first closed doji of the session is the level candle (A)
        if int(b30.start[j]) + 30 > MAR01_LAST_DOJI:
            break
        if dj[j]:
            jd = j
            break
    if jd is None:
        return
    BH, BL = max(float(b30.o[jd]), float(b30.c[jd])), min(float(b30.o[jd]), float(b30.c[jd]))   # the doji's body high and low (11:28)
    t0 = int(b30.start[jd]) + 30                       # 5-minute candles that start once the doji candle is complete (A)
    trades, busy, last = 0, -1, None
    for j, d in bars5:
        if int(b5.start[j]) < t0 or j < 1:
            continue
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # to 15:00, 3 trades a day (A)
            break
        c, cp = float(b5.c[j]), float(b5.c[j - 1])
        side = 1 if (c > BH and cp <= BH) else -1 if (c < BL and cp >= BL) else 0   # the market cuts the body high (11:28) / low (11:33): a close beyond, this candle the first (A)
        if not side or d <= busy:                      # one position at a time (A)
            continue
        stop = BL if side > 0 else BH                  # the stop at the other body edge (12:31)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + side * 2 * risk)   # a print at the stop, or 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "MAR-01", day, d, side, i_out, risk)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


mar01, mar01_x = _place2("MAR-01")


# ── MPR-01 The Market Predictor: three-candle theory on 5 minutes at support / resistance, entry at the third close, stop the three-candle extreme, 1:2 ──
META_MPR01 = dict(sid="MPR-01", name="Three-candle theory on NIFTY 5 minutes: green-red-green (strong first two bodies) at support buys the ATM call at the third "
                  "close (red-green-red at resistance, the put); stop the three-candle extreme, target 1:2", chan="The Market Predictor",
                  video="TMaFwcGX9mU", tfs=(1,), limits="L3", origin="completed")

MPR01_BODY = 0.6                        # "strong" first two bodies: at least 60% of their range (02:01; A)


def _mpr01_ctx(ctx_, picks, days, di):
    day = days[di]
    pr = _prev_hlc(days, di)                           # the previous day's high / low: levels drawn by eye (05:15, 06:47; A)
    orb = _orb(day, 15)                                # today's 09:15-09:30 range (A), known from its close
    if pr is None or orb is None:
        return
    PH, PL, _pc = pr
    b = _series(days, di, 5, n_prev=0)                 # 5-minute candles of today (A)
    bars = _closed_today(b)
    ist = _ist_min(day)
    sup, res = (PL, orb[1]), (PH, orb[0])
    rng = np.maximum(b.h - b.l, 1e-9)
    body = np.abs(b.c - b.o)
    green, red = b.c > b.o, b.c < b.o
    trades, busy, last = 0, -1, None
    for n in range(2, len(bars)):
        j, d = bars[n]
        j1, j2 = bars[n - 2][0], bars[n - 1][0]        # C1, C2 and C3 = bar j, all of today
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # to 15:00, 3 trades a day (A)
            break
        if d <= busy or d < orb[2]:                    # one position at a time (A); the 09:15-09:30 range must be known
            continue
        strong = body[j1] >= MPR01_BODY * rng[j1] and body[j2] >= MPR01_BODY * rng[j2]   # the first two with strong bodies (09:03)
        if green[j1] and red[j2] and green[j] and strong:        # green, red, green (00:50): a buy
            side, ext = 1, float(min(b.l[j1], b.l[j2], b.l[j]))
            lvls = sup
        elif red[j1] and green[j2] and red[j] and strong:        # red, green, red: the short mirror
            side, ext = -1, float(max(b.h[j1], b.h[j2], b.h[j]))
            lvls = res
        else:
            continue
        if not any(abs(ext - L) <= L * TOL for L in lvls):       # at support (05:15) / at resistance (06:47): the extreme within 0.05% of a level (A)
            continue
        s_in = float(b.c[j])                           # entry at the third candle's close (02:52)
        stop = ext                                     # the extreme of the three candles (04:17)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + side * 2 * risk)   # a print at the stop, or 1:2 (03:02); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "MPR-01", day, d, side, i_out, risk)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


mpr01, mpr01_x = _place2("MPR-01")


# ── NMN-03 Nitin Murarka: the centre strike +-3 strikes' change in OI since the previous session; the heavy side is left alone and the light side bought (heavy calls: the ATM put; heavy puts: the ATM call), price change agreeing ──
META_NMN03 = dict(sid="NMN-03", name="Option-chain direction from change in open interest on NIFTY: of the centre strike and 3 strikes either side, the side whose OI additions are far lighter is bought (heavy call additions: the ATM put; heavy put additions: the ATM call)",
                  chan="Nitin Murarka Nifty ke Nishanebaaz", video="ZFMwPPEM1Qw", tfs=(1,), limits="L3", origin="completed")


def _nmn03_at(x, i):
    """The last finite value of the series x up to and including snapshot i, else NaN."""
    fin = np.flatnonzero(np.isfinite(x[:i + 1]))
    return float(x[int(fin[-1])]) if len(fin) else float("nan")


def _nmn03_ctx(ctx_, picks, days, di):
    day = days[di]
    if di < 1 or not day.exp:
        return
    prev = days[di - 1]                                # the previous session's last recorded OI and premium (A)
    s0 = next((float(s) for s in day.spot if np.isfinite(s)), float("nan"))
    if not np.isfinite(s0):
        return
    cen = int(round(s0 / OPT_STEP)) * OPT_STEP         # the opening rounded to the nearest 50 is the centre strike (05:27; A: the 09:15 print, the pre-open is not recorded)
    keys = {(q, cp): _key(day, cen + q * OPT_STEP, cp) for q in range(-3, 4) for cp in "CP"}   # the centre and 3 strikes either side (07:05)
    if any(k is None or k not in prev.q for k in keys.values()):
        return                                         # the previous session's record of a strike is missing: no trade (A)
    base = {k: (_nmn03_at(prev.q[k][:, 3].astype(float), len(prev.t) - 1), _nmn03_at(prev.q[k][:, 0].astype(float), len(prev.t) - 1)) for k in keys.values()}
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (A)
    bars = _closed_today(b)
    ist = _ist_min(day)
    for n, (j, d) in enumerate(bars):
        if int(b.start[j]) + 5 < T(9, 30):             # evaluated at each candle close from 09:30 (A)
            continue
        if int(ist[d]) >= B2_LAST_ENTRY:               # no entry after 15:00 (A)
            return
        tot = {"C": 0.0, "P": 0.0}
        ok = True
        for (q, cp), k in keys.items():
            o = _nmn03_at(day.q[k][:, 3].astype(float), d)
            if not (np.isfinite(o) and np.isfinite(base[k][0])):
                ok = False
                break
            tot[cp] += o - base[k][0]                  # change in open interest on the two columns he reads (03:34; A: against the previous session's last record)
        if not ok:
            continue
        cc, pp = tot["C"], tot["P"]
        kc, kp = keys[(0, "C")], keys[(0, "P")]
        chg = {}
        for cp, k in (("C", kc), ("P", kp)):           # price change of the centre strike (03:34; A: the last traded premium less the previous session's last)
            v = _nmn03_at(day.q[k][:, 0].astype(float), d)
            chg[cp] = v - base[k][1]
        if not (np.isfinite(chg["C"]) and np.isfinite(chg["P"])):
            continue
        if cc > 0 and cc >= 2.0 * pp and chg["P"] > chg["C"]:      # heavy calls: the put (11:00), never the heavy side (10:14); the puts' price change agrees (11:11)
            side = -1
        elif pp > 0 and pp >= 2.0 * cc and chg["C"] > chg["P"]:    # heavy puts: the call (mirror)
            side = 1
        else:
            continue
        c = float(b.c[j])
        ext = [float(b.l[q] if side > 0 else b.h[q]) for q, _dd in bars[max(0, n - 4):n + 1]]
        stop = min(ext) if side > 0 else max(ext)      # no stop stated: the last 5 closed candles' extreme of today (A)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        tgt = c + side * 2.0 * risk                    # no target stated: 1:2 on NIFTY (A)
        i_out = _spot_exit(day, d, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else 15:14 (A)
        if _atm_leg(ctx_, picks, "NMN-03", day, d, side, i_out, risk) is not None:   # the current weekly ATM call / put (A)
            return                                     # one trade a day (A)


nmn03, nmn03_x = _place2("NMN-03")


# ── NTI-01 NSK Tech India: NIFTY 15 minutes, a strong red candle closing below the rising line through the last two fractal lows buys the ATM put at that close, stop its high, 1:2 ──
META_NTI01 = dict(sid="NTI-01", name="NIFTY 15 minutes: a strong red candle closing below the rising line through the last two fractal lows buys the ATM put; stop the candle's high; target 1:2",
                  chan="NSK Tech India", video="sSv3PxhXXu4", tfs=(1,), limits="L3", origin="completed")


def _nti01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=1)                # NIFTY 15 minutes (00:53); the previous session gives the average body and the fractals (A)
    if int((b.off < 0).sum()) < 20:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    big = _big(o, h, l, c)                             # "strong" candle = the plan's default (06:34)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # candles to 15:00, 3 trades a day (A)
            break
        if d <= busy or not (big[j] and c[j] < o[j]):  # a strong RED candle (06:34); one position at a time (A)
            continue
        if not _tl_break(b, j, -1):                    # closing below the rising line through the last two fractal lows (04:27; A), the first close beyond it
            continue
        i = d                                          # the entry is the close of the breakdown candle (06:34; A)
        stop = float(h[j])                             # stop: the signal candle's high (A)
        risk = stop - float(c[j])
        if not risk > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = float(c[j]) - 2 * risk                   # 1:2 on NIFTY from the close (A)
        i_out = _spot_exit(day, i, -1, stop, tgt)      # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "NTI-01", day, i, -1, i_out, risk)    # the current weekly ATM put (A); no call: he shows none
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


nti01, nti01_x = _place2("NTI-01")


# ── NTI-02 NSK Tech India: NIFTY 15 minutes, RSI (14) above 70 on the last strong green candle, a red candle closing below its low buys the ATM put at that close, stop its high, 1:2 ──
META_NTI02 = dict(sid="NTI-02", name="NIFTY 15 minutes with RSI (14) above 70: a red candle closing below the low of the last strong green candle buys the ATM put; stop the red candle's high; target 1:2",
                  chan="NSK Tech India", video="sSv3PxhXXu4", tfs=(1,), limits="L3", origin="completed")


def _nti02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=2)                # NIFTY 15 minutes (00:53); two earlier sessions warm the RSI up (A)
    if int((b.off < 0).sum()) < 30:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    rsi = np.asarray(I.rsi(c, 14), float)              # RSI 14 on the 15-minute closes (00:03; A: platform default)
    big = _big(o, h, l, c)                             # "very strong" candle = the plan's default (01:33)
    ist = _ist_min(day)
    bars = _closed_today(b)
    g = None                                           # the last strong green candle of today: (high, low)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # candles to 15:00, 3 trades a day (A)
            break
        if c[j] > o[j] and big[j] and np.isfinite(rsi[j]) and rsi[j] > 70:    # a very strong green candle with the RSI above 70 (00:03, 01:33); the newest replaces (A)
            g = (float(h[j]), float(l[j]))
            continue
        if g is None:
            continue
        if c[j] > g[0]:                                # broken upward: no trade (04:27)
            g = None
            continue
        if not (c[j] < o[j] and c[j] < g[1]):          # a red candle that closes below the green candle's low: the break that holds (01:33, 02:25; A)
            continue
        g = None                                       # one trade for each green candle, used also when a position hides it (A)
        if d <= busy:                                  # one position at a time (A)
            continue
        i = d                                          # the entry is the close of the red candle (A)
        stop = float(h[j])                             # stop: the red candle's high (A)
        risk = stop - float(c[j])
        if not risk > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = float(c[j]) - 2 * risk                   # 1:2 on NIFTY from the close (A)
        i_out = _spot_exit(day, i, -1, stop, tgt)      # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "NTI-02", day, i, -1, i_out, risk)    # the current weekly ATM put (A); no call: he shows none
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


nti02, nti02_x = _place2("NTI-02")


# ── NTP-03 Nifty Trading by Prabhat Sir G: the first 1-minute candle of the day bought at its close in a deep in-the-money next-expiry option, stop its 50%, 1:2 ──
META_NTP03 = dict(sid="NTP-03", name="First 1-minute candle of the day: at its close (09:16) buy a deep in-the-money next-expiry call if it is bullish, put if bearish; stop its 50% level; target 1:2; one trade a day",
                  chan="Nifty Trading by Prabhat Sir G", video="xEanDj1dr1Y", tfs=(1,), limits="L3", origin="completed")

NTP03_ITM = 6                            # fully in the money (12:44): about 300 points = 6 strikes of 50 (A: his examples)


def _ntp03_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    i0, i1 = _idx(day, T(9, 15)), _idx(day, T(9, 16))
    if i0 < 0 or i1 <= i0 or int(ist[i0]) != T(9, 15) or int(ist[i1]) != T(9, 16):   # the first 1-minute candle, 09:15 to 09:16 (02:04; A)
        return
    o, c = float(day.spot[i0]), float(day.spot[i1])    # the 1-minute rule: open = the 09:15 print, close = the 09:16 print (A)
    if not (np.isfinite(o) and np.isfinite(c)) or c == o:   # a doji gives nothing (06:20)
        return
    side = 1 if c > o else -1                          # bullish: call, bearish: put (07:00); decided at the candle's close (07:00)
    m = (o + c) / 2.0                                  # the candle's 50% level (07:52; A: of the body-only candle)
    risk = side * (c - m)
    if not risk > 0:
        return
    i_out = _spot_exit(day, i1, side, m, c + 2 * side * risk)   # stop: a print through the 50% (the opposite candle's close; A); 1:2 (09:58); else 15:14 (A)
    # the next expiry, six strikes in the money (12:44; A); one trade a day, none after the stop (17:28)
    _leg_atm(ctx_, picks, "NTP-03", day, i1, side, i_out, risk, itm=NTP03_ITM, exp_i=1)


ntp03, ntp03_x = _place2("NTP-03")


# ── NTP-04 Nifty Trading by Prabhat Sir G: 15-minute Heikin Ashi run of four, the opposite candle checked on both charts' closes, stop on a close, 1:1, turned by the opposite set-up ──
META_NTP04 = dict(sid="NTP-04", name="15-minute Heikin Ashi check: after at least 4 Heikin Ashi candles one way, the first opposite one with a body whose candlestick close is above its Heikin Ashi close (red: under it) enters; stop its far end on a close; 1:1; an opposite set-up turns the position",
                  chan="Nifty Trading by Prabhat Sir G", video="KpZyktSUsSY", tfs=(1,), limits="L3", origin="completed")

NTP04_RUN = 4                            # at least four candles one way (17:43)
NTP04_WARM = 25                          # at least one earlier session of 15-minute candles, for the Heikin Ashi open (A)


def _ntp04_bars(days, di):
    """NIFTY's 15-minute candles of the six sessions before day di and of today (00:09), each earlier session's 15:30 print joined to its
    15:15 candle as that candle's close: it is no candle of its own on a chart (A)."""
    b = _series(days, di, 15, n_prev=6)
    o, h, l, c, keep = b.o, b.h.copy(), b.l.copy(), b.c.copy(), np.ones(len(b.c), bool)
    for j in np.flatnonzero((b.off < 0) & (b.start == T(15, 30))):
        if j and b.off[j - 1] == b.off[j] and b.start[j - 1] == T(15, 15):
            h[j - 1], l[j - 1], c[j - 1], keep[j] = max(h[j - 1], h[j]), min(l[j - 1], l[j]), c[j], False
    return type(b)(o=o[keep], h=h[keep], l=l[keep], c=c[keep], dec=b.dec[keep], start=b.start[keep], off=b.off[keep])


def _ntp04_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    b = _ntp04_bars(days, di)
    if not len(day.t) or int(ist[0]) != T(9, 15) or int((b.off < 0).sum()) < NTP04_WARM:   # a day whose first print is not at 09:15 is not traded (A)
        return
    ho, hh, hl, hc = I.ha_ohlc(b)                      # the Heikin Ashi chart of the same candles (03:45, 04:26)
    col = np.where(_doji(ho, hh, hl, hc), 0, np.sign(hc - ho)).astype(int)     # its colour; a doji is not considered at all (11:43, 16:03; A: the plan's doji)
    ok = col * (b.c - hc) > 0                          # green: the candlestick close is the higher one; red: the Heikin Ashi close is (06:27)
    bars = _closed_today(b)
    pos_of = {j: n for n, (j, _d) in enumerate(bars)}
    cur, cnt, armed = 0, 0, 0                          # the running streak's colour and length; armed = the side being looked for after a run
    trades, busy, last, turn = 0, -1, None, None       # turn = the candle whose opposite set-up closed the last position
    for j in range(len(col)):
        if not col[j]:
            continue
        side = 0
        if col[j] != cur:                              # the colour changes: after at least four candles one way the opposite one is looked at (17:43);
            armed = int(col[j]) if cnt >= NTP04_RUN else 0     # after a shorter run it is not, and the count starts anew
            cur, cnt = int(col[j]), 0
        cnt += 1
        if armed and ok[j]:                            # the first valid one; an invalid one is passed over and the next of its colour checked (11:02, 12:24, 12:50)
            side, armed = armed, 0
        if j not in pos_of:
            continue
        n, d = pos_of[j], bars[pos_of[j]][1]
        if turn == j:                                  # in a position the opposite set-up needs no run: that position is closed and the other side taken (14:36, 15:22)
            side = int(col[j])
        if not side:
            continue
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        if d < busy or (d == busy and turn != j):      # one position at a time (A)
            continue
        s_in = float(b.c[j])                           # in at that candle's close (08:36; A)
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the candle's low (high) (18:05; A: NIFTY's own)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = s_in + side * risk                       # 1:1 (05:33)
        i_tgt = _first(day, d, len(day.t) - 1, lambda s, t=tgt: side * (s - t) >= 0)   # a print at the target sells it all (A)
        # the stop is given when a candle of the other colour closes beyond it, not at a touch (09:10)
        i_stp = next((dd for jj, dd in bars[n + 1:] if side * (b.c[jj] - b.o[jj]) < 0 and side * (b.c[jj] - stop) < 0), None)
        j_rev, i_rev = next(((jj, dd) for jj, dd in bars[n + 1:] if col[jj] == -side and ok[jj]), (None, None))   # the opposite set-up (14:36)
        outs = [x for x in (i_tgt, i_stp, i_rev) if x is not None]
        i_out = min(outs) if outs else None            # whichever comes first; else the desk's 15:14 (A)
        k_ = _atm_leg(ctx_, picks, "NTP-04", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_
        turn = j_rev if i_out is not None and i_out == i_rev else None


ntp04, ntp04_x = _place2("NTP-04")


# ── NTS-01 Nicholas Trading Strategy: 5-minute close beyond the VWAP of the ATM option's own chart buys it, flip on the opposite close, lots 1-2-3, the day ends at +-Rs 1,500 or 15:10 ──
META_NTS01 = dict(sid="NTS-01", name="5-minute VWAP cross on the ATM option's own chart: a close above its VWAP buys the ATM call (the put's own VWAP for the put), flip on the opposite close; lots 1, 2, 3 with each trade of the day, at most 3; the day ends at +-Rs 1,500 or 15:10",
                  chan="Nicholas Trading Strategy", video="vJV-5v3AyxE", tfs=(1,), limits="L3", origin="completed")

NTS01_LOT = 50                          # his lot of 50 for the Rs 1,500 day result (08:05; A: the NIFTY lot he builds on)
NTS01_MONEY = 1500.0                    # a universal exit at +-Rs 1,500 ends the day (08:05)
NTS01_END = T(15, 10)                   # the time exit 15:10 (08:05)
NTS01_MAX = 3                           # at most three trades a day (01:08)


def _nts01_chart(day, key):
    """The contract's own 5-minute candles of today (premium mids), its session VWAP (mid x each minute's volume, cumulative from
    the first recorded minute) read at each candle's close, and closed[d] = the candles known closed at snapshot d."""
    o, h, l, c, dec, start, _v = _pbars(day, key, 5)
    m, mv = _mids(day, key), _minute_vol(day, key)
    num, den = np.cumsum(np.nan_to_num(m) * mv), np.cumsum(mv)
    with np.errstate(invalid="ignore", divide="ignore"):
        vw = np.where(den > 0, num / den, np.nan)
    vwc = np.array([vw[int(d)] if int(d) >= 0 else np.nan for d in dec], float)
    closed = {}
    for j in range(len(c)):
        if int(dec[j]) >= 0:
            closed.setdefault(int(dec[j]), []).append(j)
    return dict(c=c, vwc=vwc, closed=closed)


def _nts01_next(day, key, ist, i, f):
    """The row an order decided at snapshot i fills: the contract's next quote (f = ask or bid) in a later minute (None: none)."""
    return next((y for y in range(i + 1, len(day.t)) if np.isfinite(f(day, key, y)) and int(ist[y]) > int(ist[i])), None)


def _nts01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp:
        return
    ist, n = _ist_min(day), len(day.t)
    cache = {}
    pos, trades, done, real, free = None, 0, False, 0.0, {}

    def chart(key):
        if key not in cache:
            cache[key] = _nts01_chart(day, key)
        return cache[key]

    def close(P, i):
        """Sells the open option on the decision at snapshot i: emits its leg, adds its result to the day's closed sum."""
        nonlocal pos, real
        y = _nts01_next(day, P["key"], ist, i, bid)
        b = float(bid(day, P["key"], y if y is not None else i))
        if np.isfinite(b):
            real += P["k"] * NTS01_LOT * (b - P["E"])
        free[P["key"]] = n if y is None else y
        _leg(ctx_, picks, "NTS-01", day, P["key"], day.t[P["i_in"]], day.t[i], frac=0.95, risk_frac=P["rf"])
        pos = None

    for i in range(1, n):
        if done:
            break
        if pos is not None and i >= pos["x"]:
            b = float(bid(day, pos["key"], i))
            if int(ist[i]) >= NTS01_END:               # the time exit 15:10 (08:05)
                close(pos, i)
                break
            if np.isfinite(b) and abs(real + pos["k"] * NTS01_LOT * (b - pos["E"])) >= NTS01_MONEY:   # the day's running result at +-Rs 1,500 sells it and ends the day (08:05; A)
                close(pos, i)
                done = True
                break
        if pos is not None:                            # a later candle of the held option closing under its own VWAP: out (01:00; A)
            ch = chart(pos["key"])
            for j in ch["closed"].get(i, []):
                if j > pos["j"] and np.isfinite(ch["vwc"][j]) and ch["c"][j] < ch["vwc"][j]:
                    close(pos, i)
                    break
        if pos is not None or trades >= NTS01_MAX or int(ist[i]) >= B2_LAST_ENTRY:
            continue
        atm = _atm(day, i)
        for side in (1, -1):                           # the call first when both fire (A)
            if pos is not None or not np.isfinite(atm):
                break
            key = _key(day, atm, "C" if side > 0 else "P")     # the ATM at the decision minute, held to the exit (A)
            if key is None:
                continue
            ch = chart(key)
            for j in ch["closed"].get(i, []):
                v0, v1 = float(ch["vwc"][j - 1]) if j >= 1 else np.nan, float(ch["vwc"][j])
                if not (j >= 1 and np.isfinite(v0) and np.isfinite(v1)):
                    continue
                if not (ch["c"][j] > v1 and ch["c"][j - 1] <= v0):     # the 5-minute close above the option's own VWAP, the candle before at or under it (00:23; A: a cross)
                    continue
                if i <= free.get(key, -1):
                    continue                           # the desk cannot buy back a contract in the minute its sale fills
                x = _nts01_next(day, key, ist, i, ask)
                if x is None:
                    continue
                E = float(ask(day, key, x))
                k = trades + 1                         # lots 1, 2, 3 with the trade's number of the day (09:58; A)
                rf = max(30.0 / E, 0.30) / k           # sized on 30 premium points or 30% of the premium, divided by the lots (A)
                pos = dict(key=key, i_in=i, x=x, E=E, k=k, rf=rf, j=j)
                trades += 1
                break
    if pos is not None:                                # still open: the desk's 15:14 close
        b = pos
        _leg(ctx_, picks, "NTS-01", day, b["key"], day.t[b["i_in"]], None, frac=0.95, risk_frac=b["rf"])


nts01, nts01_x = _place2("NTS-01")


# ── PGU-01 PaisaToBanega Gujarati: after a sellers' day, the first print above the 09:15-09:45 high buys the ATM call; out under the morning low or at 14:30 ──
META_PGU01 = dict(sid="PGU-01", name="After a sellers' day, the first print above the 09:15-09:45 high buys the ATM call (no close wait, by 11:00); "
                  "out when NIFTY comes back to the 09:15-09:45 low or at 14:30; no premium stop", chan="PaisaToBanega Gujarati",
                  video="ZllP2npMtQ8", tfs=(1,), limits="L3", origin="completed")

PGU01_BODY, PGU01_CLOSE = 0.6, 0.25     # a sellers' day: body >= 60% of its range, close in the lowest 25% of it (15:34; A)
PGU01_LAST = T(11, 0)                   # the last entry he tolerates (10:10; A: 11:00)


def _pgu01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = O.previous_session(days, di)
    if prev is None or not day.exp:
        return
    sp = np.asarray(prev.spot, float)
    sp = sp[np.isfinite(sp)]
    if len(sp) < 200:
        return
    po, pc, ph, pl = float(sp[0]), float(sp[-1]), float(sp.max()), float(sp.min())   # the previous session as one candle (A)
    rg = ph - pl
    if not (pc < po and (po - pc) >= PGU01_BODY * rg and (pc - pl) <= PGU01_CLOSE * rg):   # a day sellers dominated extremely (03:12, 15:34; A)
        return
    ist = _ist_min(day)
    sel = np.flatnonzero((ist >= T(9, 15)) & (ist <= T(9, 45)) & np.isfinite(np.asarray(day.spot, float)))
    if not len(sel) or int(ist[sel[0]]) != T(9, 15) or int(ist[sel[-1]]) < T(9, 44):
        return
    H, L = float(day.spot[sel].max()), float(day.spot[sel].min())   # the high and low of the first 30 minutes (04:11, 04:41; A: the prints to 09:45)
    i = None
    for k in range(int(sel[-1]) + 1, len(day.t)):
        if int(ist[k]) < T(9, 46):
            continue
        if int(ist[k]) > PGU01_LAST:                   # no entry after 11:00 (10:10; A)
            return
        s = float(day.spot[k])
        if np.isfinite(s) and s > H:                   # the first print above the high (04:41), at once, no close (07:24)
            i = k
            break
    if i is None:                                      # a print that jumps over the high counts as the break, not as missed (A)
        return
    s_in = float(day.spot[i])
    i_out = _spot_exit(day, i, 1, L)                   # the stop: NIFTY's own price comes back and hits the morning's low (05:29, 05:53)
    i_t = _idx(day, T(14, 30))                         # out at 14:30 whatever the profit (05:04)
    if i_t > i and (i_out is None or i_t < i_out):
        i_out = i_t
    exp_i = 1 if (np.datetime64(day.exp[0]) - np.datetime64(day.date)).astype(int) <= 1 and len(day.exp) > 1 else 0   # one day left: next expiry (08:51)
    _leg_atm(ctx_, picks, "PGU-01", day, i, 1, i_out, s_in - L, exp_i=exp_i)   # the ATM call; no premium stop (05:29); one trade a day (A)


pgu01, pgu01_x = _place2("PGU-01")


# ── PHI-01 Philodiscite: the ATM call and put each on their own 5-minute Heikin Ashi chart; the close crossing above the linear regression forecast (14) buys it; stop 40%, target 100%, or a close under Parabolic SAR (0.08, 0.2) ──
META_PHI01 = dict(sid="PHI-01", name="ATM call and ATM put each on their own 5-minute Heikin Ashi chart: the close crossing above the linear regression forecast (14) buys it; stop 40%, target 100% of the premium, or a close under Parabolic SAR (0.08, 0.2)",
                  chan="Philodiscite", video="K8mnbuF0cvs", tfs=(1,), limits="L3", origin="moved+completed")

PHI01_LR = 14                           # linear regression forecast of the close, period 14 (02:47)
PHI01_SAR = (0.08, 0.2)                 # Parabolic SAR minimum AF 0.08, maximum 0.2 (03:09; A: the step is the minimum AF)
PHI01_STOP, PHI01_TGT = 0.40, 1.00      # stop 40% and target 100% of the premium (03:03)


class _phi01_Bars:
    def __init__(self, o, h, l, c):
        self.o, self.h, self.l, self.c = o, h, l, c


def _phi01_lr(c, n):
    """The least-squares line through the last n values of c, read at the newest one (the forecast); NaN while warming up."""
    out = np.full(len(c), np.nan)
    x = np.arange(n, dtype=float)
    xm = x.mean()
    sxx = float(((x - xm) ** 2).sum())
    for j in range(n - 1, len(c)):
        y = c[j - n + 1:j + 1]
        if np.isfinite(y).all():
            ym = y.mean()
            out[j] = ym + float(((x - xm) * (y - ym)).sum()) / sxx * (n - 1 - xm)
    return out


def _phi01_chart(days, di, key):
    """The contract's own 5-minute candles of the previous session (where it was recorded: warm-up) and today, turned into
    Heikin Ashi (close (O+H+L+C)/4, open = the average of the previous HA open and close); the linear regression forecast of
    the HA close and the Parabolic SAR on the HA candles (A: all computed once, every value uses only candles up to its own)."""
    day = days[di]
    parts = []
    if di > 0 and key in days[di - 1].q:
        parts.append(_bars(days[di - 1].t, _mids(days[di - 1], key), 5) + (-1,))
    parts.append(_bars(day.t, _mids(day, key), 5) + (0,))
    o = np.concatenate([p[0] for p in parts]); h = np.concatenate([p[1] for p in parts])
    l = np.concatenate([p[2] for p in parts]); c = np.concatenate([p[3] for p in parts])
    dec = np.concatenate([p[4] if p[6] == 0 else np.full(len(p[0]), -2, np.int64) for p in parts])
    start = np.concatenate([p[5] for p in parts])
    off = np.concatenate([np.full(len(p[0]), p[6], np.int64) for p in parts])
    ho, hh, hl, hc = I.ha_ohlc(_phi01_Bars(o, h, l, c))
    lr = _phi01_lr(hc, PHI01_LR)
    sar, _tr = I.psar(_phi01_Bars(ho, hh, hl, hc), PHI01_SAR[0], PHI01_SAR[1])
    at = {int(start[j]): j for j in range(len(c)) if off[j] == 0}
    return dict(c=hc, dec=dec, lr=lr, sar=sar, at=at)


def _phi01_watch(day, key, i_in):
    """The first minute at which the option's mid is 40% under its fill or 100% over it (the fill = the ask a minute after the
    decision at i_in), else None."""
    if i_in + 1 >= len(day.t):
        return None
    fill = ask(day, key, i_in + 1)
    if not (np.isfinite(fill) and fill > 0):
        fill = ask(day, key, i_in)
    if not (np.isfinite(fill) and fill > 0):
        return None
    for x in range(i_in + 2, len(day.t)):
        mm = mid(day, key, x)
        if np.isfinite(mm) and (mm <= fill * (1 - PHI01_STOP) or mm >= fill * (1 + PHI01_TGT)):
            return x
    return None


def _phi01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp:
        return
    nb = _series(days, di, 5, n_prev=0)
    bars = _closed_today(nb)
    ist = _ist_min(day)
    cache = {}
    trades, busy, last = 0, -1, None
    for jn, dn in bars:
        s0 = int(nb.start[jn])
        for side in (1, -1):                           # the ATM call and the ATM put, each on its own chart (02:10; A: the one first in time wins, the call first on a tie)
            if trades >= 3 or int(ist[dn]) >= B2_LAST_ENTRY:
                break
            key = _key(day, _atm(day, dn), "C" if side > 0 else "P")    # the current weekly ATM at the decision minute (A)
            if key is None:
                continue
            ch = cache.get(key)
            if ch is None:
                ch = cache[key] = _phi01_chart(days, di, key)
            j = ch["at"].get(s0)
            if j is None or j < 1 or int(ch["dec"][j]) < 0:
                continue
            d = int(ch["dec"][j])
            if d <= busy:
                continue
            c, lr = ch["c"], ch["lr"]
            if not (np.isfinite(lr[j]) and np.isfinite(lr[j - 1])):
                continue
            if not (c[j] > lr[j] and c[j - 1] <= lr[j - 1]):    # the close crosses above the forecast (02:40; A: read at the candle's close, on the HA close)
                continue
            if last is not None and d == busy + 1 and key == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            x = None                                   # the HA close crossing below the Parabolic SAR (03:09)
            for j2 in range(j + 1, len(c)):
                dd = int(ch["dec"][j2])
                if dd < 0:
                    break
                if np.isfinite(ch["sar"][j2]) and np.isfinite(ch["sar"][j2 - 1]) and c[j2] < ch["sar"][j2] and c[j2 - 1] >= ch["sar"][j2 - 1]:
                    x = dd
                    break
            y = _phi01_watch(day, key, d)              # stop 40% and target 100% of the premium (03:03)
            if y is not None and (x is None or y < x):
                x = y
            ask0 = ask(day, key, d)
            if not (np.isfinite(ask0) and ask0 > 0):
                continue
            if _atm_leg(ctx_, picks, "PHI-01", day, d, side, x, 2 * PHI01_STOP * ask0, stop_frac=PHI01_STOP, target_frac=PHI01_TGT) is None:
                continue                               # sized on a stop 40% of the premium (A)
            trades += 1
            busy, last = (x if x is not None else len(day.t)), key
            break


phi01, phi01_x = _place3("PHI-01")


# ── PLE-04 Price Lesson: 60-minute trend and last candle agree, a strong 15-minute candle closes beyond the last fractal: buy at its close, stop its low, next 60-minute swing ──
META_PLE04 = dict(sid="PLE-04", name="Multi-timeframe: 60-minute trend and last candle agree, a strong 15-minute candle closes beyond the last fractal "
                  "high (low): buy the ATM call (put) at its close; stop its low, target the next 60-minute swing",
                  chan="Price Lesson हिंदी", video="5mzdMWzWUSo", tfs=(1,), limits="L3", origin="completed")

PLE04_MAX_TRADES = 2                    # "max 2 trades a day" (A)
PLE04_WARM60 = 21                       # at least 21 earlier hourly candles for the EMA 20 (A)


def _ple04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=2)                # the entry chart: 15 minutes (00:02:09); two earlier sessions for the 10-candle body average (A)
    hr = _series(days, di, 60, n_prev=6)               # the 4-hour direction and 1-hour behaviour read on 60 minutes (A: too little history for 4 hours)
    if int((hr.off < 0).sum()) < PLE04_WARM60:
        return
    e20 = I.ema(hr.c, 20)                              # 60-minute EMA 20 (A)
    big = _big(b.o, b.h, b.l, b.c)                     # strong candle: the plan's default (A)
    ist = _ist_min(day)
    hours = _closed_today(hr)
    n60 = int((hr.off < 0).sum())
    jh, nh = n60 - 1, 0                                # the last closed 60-minute candle: the previous session's before today's first one closes
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        while nh < len(hours) and hours[nh][1] <= d:   # only hourly candles closed at this decision
            jh, nh = hours[nh][0], nh + 1
        if int(ist[d]) < T(10, 15):                    # from 10:15 (A)
            continue
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= PLE04_MAX_TRADES:   # to 15:00, 2 trades a day (A)
            break
        if d <= busy or j < 1 or not big[j] or not np.isfinite(e20[jh]):   # one position at a time (A); a strong candle (08:08; A)
            continue
        side = 0
        if b.c[j] > b.o[j] and hr.c[jh] > e20[jh] and hr.c[jh] > hr.o[jh]:     # green 15-minute candle; the 60-minute trend and last candle up (01:36, 07:42; A)
            side = 1 if _mss(b, j, 1) else 0           # it closes above the last confirmed fractal high, the close before did not (06:26, 11:30; A)
        elif b.c[j] < b.o[j] and hr.c[jh] < e20[jh] and hr.c[jh] < hr.o[jh]:   # the mirror for a down trend (01:36)
            side = -1 if _mss(b, j, -1) else 0
        if not side:
            continue
        s_in = float(b.c[j])                           # the entry at the close of that candle (08:08)
        stop = float(b.l[j]) if side > 0 else float(b.h[j])   # the entry candle's low (high) (12:50; A)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        sw = [p for _q, p in _frac_list(hr, jh, side > 0) if side * (p - s_in) > 0]   # confirmed 60-minute swing highs (lows) beyond the entry (12:50; A)
        far = (min(sw) if side > 0 else max(sw)) if sw else None                       # the nearest one
        tgt = far if (far is not None and side * (far - s_in) >= 1.5 * risk) else s_in + side * 2 * risk   # else 1:2 (A)
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, tgt)    # a print at the stop, or at the swing target; else the desk's 15:14
        k = _atm_leg(ctx_, picks, "PLE-04", day, d, side, i_out, risk)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


ple04, ple04_x = _place2("PLE-04")


# ── PLE-05 Price Lesson: price at the 200 EMA on NIFTY 5 minutes, MACD signal cross as the confirmation (put: bearish cross above zero from below the average; call: bullish cross below zero from above it); stop last 5 candles' extreme, 1:2 ──
META_PLE05 = dict(sid="PLE-05", name="MACD signal cross as confirmation at the 200 EMA on NIFTY 5 minutes: price near EMA 200 from below plus a MACD bearish cross above zero buys the ATM put; near it from above plus a bullish cross below zero buys the call",
                  chan="Price Lesson हिंदी", video="I4mJ6-gPJOo", tfs=(1,), limits="L3", origin="completed")


def _ple05_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=4)                 # NIFTY 5 minutes (A); four earlier sessions warm the 200 EMA up
    if int((b.off < 0).sum()) < 200:
        return
    c_, h_, l_ = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    ema = I.ema(c_, 200)                               # the 200 EMA (01:22)
    line, sg, hist = I.macd(c_, 12, 26, 9)             # MACD 12/26/9 (A: the default)
    bars = _closed_today(b)
    if not bars:
        return
    ist = _ist_min(day)
    near = {1: False, -1: False}                       # near[-1]: since the last bullish cross a candle closed under the EMA with its high near it; near[1]: the mirror
    trades, busy, last = 0, -1, None
    nb = {j: n for n, (j, _d) in enumerate(bars)}
    j_first = bars[0][0]
    todo = list(range(1, j_first)) + [j for j, _d in bars]
    for j in todo:
        if not (np.isfinite(ema[j]) and np.isfinite(hist[j]) and np.isfinite(hist[j - 1])):
            continue
        up = hist[j] > 0 and hist[j - 1] <= 0          # the MACD line crosses above its signal line (A)
        dn = hist[j] < 0 and hist[j - 1] >= 0          # ... below it
        if up:
            near[-1] = False                           # the previous opposite cross resets the 'price came near' memory (A)
        if dn:
            near[1] = False
        if c_[j] < ema[j] and h_[j] >= ema[j] * (1 - TOL):    # a candle closed under the EMA after coming up to it: resistance (01:22; A: near = within 0.05%)
            near[-1] = True
        if c_[j] > ema[j] and l_[j] <= ema[j] * (1 + TOL):    # a candle closed over the EMA after coming down to it: support (01:22)
            near[1] = True
        if j < j_first or not (up or dn):
            continue
        n = nb[j]
        d = bars[n][1]
        side = -1 if dn else 1
        # put: bearish cross, MACD line above zero (01:53), price still under the average (01:53); call: bullish cross, line below zero, candle still above the average (02:32)
        if not (side * (0.0 - line[j]) > 0 and side * (c_[j] - ema[j]) > 0 and near[side]):
            continue
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3 or d <= busy:   # entries to 15:00, 3 trades a day, one position at a time (A)
            continue
        c = float(c_[j])
        ext = [float(l_[q] if side > 0 else h_[q]) for q, _dd in bars[max(0, n - 4):n + 1]]
        stop = min(ext) if side > 0 else max(ext)      # stop: the last 5 closed candles' extreme of today, signal candle included (A)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills (A)
        tgt = c + side * 2.0 * risk                    # no target stated: 1:2 on NIFTY (A)
        i_out = _spot_exit(day, d, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else 15:14 (A)
        k = _atm_leg(ctx_, picks, "PLE-05", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


ple05, ple05_x = _place2("PLE-05")


# ── PLE-06 Price Lesson: a MACD cross, then a candle breaks the fractal trendline, then the first close beyond that candle's high (low) buys the ATM call (put); stop the break candle's other end, 1:2 ──
META_PLE06 = dict(sid="PLE-06", name="MACD cross first, then the trendline: on NIFTY 5 minutes a green candle closing above a falling trendline after a bullish MACD cross, then its high broken, buys the ATM call (mirror: put); stop its other end, 1:2",
                  chan="Price Lesson हिंदी", video="I4mJ6-gPJOo", tfs=(1,), limits="L3", origin="completed")


def _ple06_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A); earlier sessions warm the MACD up and give the trendline's fractals
    if int((b.off < 0).sum()) < 100:
        return
    o_, h_, l_, c_ = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    line, sg, hist = I.macd(c_, 12, 26, 9)             # MACD 12/26/9 (A: the default)
    bars = _closed_today(b)
    if not bars:
        return
    ist = _ist_min(day)
    j_first = bars[0][0]
    nb = {j: n for n, (j, _d) in enumerate(bars)}
    lastx = 0                                          # the newest MACD cross so far: +1 bullish made below zero, -1 bearish made above zero, 2 / -2 a cross on the wrong side of zero
    pend = None                                        # the break candle B waiting for its high (low) to be broken: (side, high, low, j)
    trades, busy, last = 0, -1, None
    for j in list(range(1, j_first)) + [j for j, _d in bars]:
        if not (np.isfinite(hist[j]) and np.isfinite(hist[j - 1]) and np.isfinite(line[j])):
            continue
        if hist[j] > 0 and hist[j - 1] <= 0:           # the MACD line crosses above its signal line (00:47)
            lastx = 1 if line[j] < 0 else 2            # a bullish crossover is one made below the zero line (00:47)
        elif hist[j] < 0 and hist[j - 1] >= 0:
            lastx = -1 if line[j] > 0 else -2          # a bearish one above the zero line (00:47)
        if j < j_first:
            continue
        n = nb[j]
        d = bars[n][1]
        c = float(c_[j])
        if pend is not None and j > pend[3]:
            side, bh, bl, _jb = pend
            if side * (c - (bh if side > 0 else bl)) > 0:       # the break candle's high (low) is broken, read at a close (A: a plain 'broken' = a close; 03:24, 03:52)
                pend = None
                if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3 or d <= busy:   # entries to 15:00, 3 trades a day, one position at a time (A); the set-up is used up
                    pass
                else:
                    stop = bl if side > 0 else bh      # stop: the break candle's other end (A)
                    risk = side * (c - stop)
                    if risk > 0 and not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):
                        tgt = c + side * 2.0 * risk    # no target stated: 1:2 on NIFTY (A)
                        i_out = _spot_exit(day, d, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else 15:14 (A)
                        k = _atm_leg(ctx_, picks, "PLE-06", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
                        if k is not None:
                            trades += 1
                            busy, last = (i_out if i_out is not None else len(day.t)), k
            elif side * (c - (bl if side > 0 else bh)) < 0:   # a close beyond the break candle's other end first: the set-up lapses (A)
                pend = None
        for side in (1, -1):                           # a candle that breaks the trendline (03:14; A: the plan's fractal trendline), green for a call / red for a put (03:14), after a bullish (bearish) cross (02:56)
            if lastx == side and _tl_break(b, j, side) and side * (c - float(o_[j])) > 0:
                pend = (side, float(h_[j]), float(l_[j]), j)   # a newer break candle replaces an older one (A)


ple06, ple06_x = _place2("PLE-06")


# ── PRT-01 Pushkar Raj Thakur: inside candle (baby inside mother) on NIFTY 15 minutes, a close beyond the baby's high / low, stop its other end, 1:2 ──
META_PRT01 = dict(sid="PRT-01", name="Inside candle (baby inside mother) on NIFTY 15 minutes: a 15-minute close beyond the baby candle's high buys the ATM call, beyond its low the ATM put; stop its other end, target 1:2",
                  chan="Pushkar Raj Thakur: Stock Market Educator 📈", video="rIHcv2fdom8", tfs=(1,), limits="L3", origin="moved+completed")


def _prt01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=0)                # NIFTY 15 minutes (01:33); today's candles only, so the mother is a candle of today (A)
    ins = _inside(b.h, b.l)                            # the baby inside the mother: high at or under, low at or over (02:07; A: the plan's inside bar)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    hi = lo = None                                     # the live baby candle's high and low
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # candles to 15:00, 3 trades a day (A)
            break
        c = float(b.c[j])
        side = 0
        if hi is not None:
            side = 1 if c > hi else -1 if c < lo else 0    # a close beyond the baby's high is the break up, below its low the break down (02:47; A: a closing)
        if not side:
            if ins[j]:                                 # a new inside candle: the newest baby replaces the old setup (A)
                hi, lo = float(b.h[j]), float(b.l[j])
            continue
        stop = lo if side > 0 else hi                  # stop: the baby candle's other end (07:30)
        hi = lo = None                                 # one setup gives at most one trade (A)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        i = d                                          # the entry is the close of the breaking candle (A)
        if i <= busy:                                  # one position at a time (A)
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = c + side * 2 * risk                      # target 1:2 on NIFTY (A)
        i_out = _spot_exit(day, i, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "PRT-01", day, i, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


prt01, prt01_x = _place2("PRT-01")


# ── PRT-02 Pushkar Raj Thakur: 9:15-10:30, a 5-minute close beyond the previous day's high / low or the opening range buys the ATM call / put, stop the candle's other end, 1:2 ──
META_PRT02 = dict(sid="PRT-02", name="Morning 9:15-10:30: a 5-minute close beyond the previous day's high/low (or the opening range) buys the ATM call/put; stop the candle's other end, target 1:2",
                  chan="Pushkar Raj Thakur: Stock Market Educator 📈", video="_P-imGNAUNY", tfs=(1,), limits="L3", origin="moved+completed")


def _prt02_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # yesterday's high and low (10:02; A: the plan's by-eye level)
    if p is None:
        return
    orb = _orb(day, 15) or (float("nan"), float("nan"))     # the 09:15-09:30 range (A), known once its candle has closed; yesterday's levels
    #                                                    count before that too (09:43)
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (10:37)
    bars = _closed_today(b)
    ist = _ist_min(day)
    levels = {1: (p[0], orb[0]), -1: (p[1], orb[1])}   # call: above PDH / ORH, put: below PDL / ORL (11:30)
    crossed = {(1, 0): False, (1, 1): False, (-1, 0): False, (-1, 1): False}   # a level already closed beyond today is not fresh (A)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        c = float(b.c[j])
        side = 0
        if int(b.start[j]) + 5 <= T(10, 30) and trades < 3 and d > busy:   # candles closing to 10:30, the first one at 09:20 (03:38, 09:43; A)
            for s_ in (1, -1):
                for q, lvl in enumerate(levels[s_]):
                    if q == 1 and int(b.start[j]) < T(9, 30):
                        continue                       # the opening range is known only from 09:30 (A)
                    if not side and not crossed[(s_, q)] and s_ * (c - lvl) > 0:   # a close above (below) the level, the first one today, a gap open included (10:19, 10:26; A)
                        side = s_
        for s_ in (1, -1):                             # after the test: every close beyond a level marks it as crossed
            for q, lvl in enumerate(levels[s_]):
                if s_ * (c - lvl) > 0:
                    crossed[(s_, q)] = True
        if not side:
            continue
        stop = float(b.l[j] if side > 0 else b.h[j])   # the signal candle's other end (A)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = c + side * 2 * risk                      # 1:2 from the candle's close (08:15; A)
        i_out = _spot_exit(day, d, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "PRT-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


prt02, prt02_x = _place2("PRT-02")


# ── PRT-03 Pushkar Raj Thakur: after 12:30 a NIFTY 5-minute close beyond the previous day's / opening-range high or low buys the Rs 30 option in that direction; stop Rs 10, target double ──
META_PRT03 = dict(sid="PRT-03", name="After 12:30 a NIFTY 5-minute close beyond the previous day's / opening-range high or low buys the Rs 30 option; stop Rs 10, target double",
                  chan="Pushkar Raj Thakur: Stock Market Educator \U0001F4C8", video="_P-imGNAUNY", tfs=(1,), limits="L3", origin="completed")

PRT03_FROM = T(12, 30)                  # the second system works after 12:30 (08:32)
PRT03_AIM, PRT03_LO, PRT03_HI = 30.0, 20.0, 45.0     # the Rs 30 option ("30 or 40": the first figure); none with an ask within 20-45: no trade (08:32; A)
PRT03_SPAN = 12                         # from the money to 12 strikes out of the money (A)
PRT03_STOP = 10.0                       # a stop of Rs 10 on the option (08:46)
PRT03_MULT = 2.0                        # the target "double" (08:50; A: the first figure)


def _prt03_next(day, key, ist, i, f):
    """The row an order decided at snapshot i fills: the contract's next quote (f = ask or bid) in a later minute (None: none)."""
    return next((y for y in range(i + 1, len(day.t)) if np.isfinite(f(day, key, y)) and int(ist[y]) > int(ist[i])), None)


def _prt03_pick(day, i, side):
    """The out-of-the-money call (put) of the current weekly expiry, from the money to 12 strikes out, whose recorded ask at
    snapshot i is nearest Rs 30 and within Rs 20-45; the nearer to the money on a tie; None when none."""
    atm, best = _atm(day, i), None
    if not np.isfinite(atm):
        return None
    cp = "C" if side > 0 else "P"
    for (ex, strike, c_) in day.q:
        dist = side * (strike - atm)
        if ex != day.exp[0] or c_ != cp or not (0 <= dist <= PRT03_SPAN * OPT_STEP):
            continue
        a = ask(day, (ex, strike, c_), i)
        if np.isfinite(a) and PRT03_LO <= a <= PRT03_HI:
            r = (abs(a - PRT03_AIM), dist)
            if best is None or r < best[0]:
                best = (r, (ex, strike, c_))
    return None if best is None else best[1]


def _prt03_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp:
        return
    b = _series(days, di, 5, n_prev=0)                 # NIFTY's 5-minute candles of today (A)
    bars, ist, n = _closed_today(b), _ist_min(day), len(day.t)
    prev, orb = _prev_hlc(days, di), _orb(day, 15)
    ups, dns = [], []                                  # the "high or low" by eye: the previous day's high / low and the 09:15-09:30 range's (A, the plan's levels)
    if prev is not None:
        ups.append(float(prev[0])); dns.append(float(prev[1]))
    if orb is not None:
        ups.append(float(orb[0])); dns.append(float(orb[1]))
    if not bars or not (ups or dns):
        return
    trades, busy, free = 0, -1, {}
    for n_, (j, d) in enumerate(bars):
        if n_ < 1 or int(b.start[j]) < PRT03_FROM:     # only from the 12:30 candle on (08:32; A)
            continue
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # to 15:00, at most 3 trades a day (plan defaults)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        c, c0 = float(b.c[j]), float(b.c[bars[n_ - 1][0]])
        side = 0
        if any(c > L and c0 <= L for L in ups):        # a close above a high, the candle before at or under it: a call (08:32; A)
            side = 1
        elif any(c < L and c0 >= L for L in dns):      # a close below a low, the candle before at or over it: a put (A)
            side = -1
        if not side:
            continue
        key = _prt03_pick(day, d, side)
        if key is None:
            continue
        x = _prt03_next(day, key, ist, d, ask)
        if x is None or d <= free.get(key, -1):
            continue
        E = float(ask(day, key, x))                    # bought at the next recorded ask
        stop, tgt = E - PRT03_STOP, PRT03_MULT * E     # a stop Rs 10 under the price paid; a target twice the price paid (08:46, 08:50)
        y = None
        for q in range(x + 1, n):
            if int(ist[q]) >= T(15, 14):
                break
            bq = float(bid(day, key, q))
            if np.isfinite(bq) and (bq <= stop or bq >= tgt):      # the bid at or under the stop, or at the target, sells (A)
                y = q
                break
        z = None if y is None else _prt03_next(day, key, ist, y, bid)
        _leg(ctx_, picks, "PRT-03", day, key, day.t[d], None if y is None else day.t[y], frac=0.95,
             risk_frac=min(max(PRT03_STOP / E, MIN_RISK_FRAC), 0.95))      # sized on its Rs 10 premium risk; neither reached: held to 15:14 (A)
        trades += 1
        busy = n if y is None else y
        free[key] = n if z is None else z


prt03, prt03_x = _place2("PRT-03")


# ── PRT-04 Pushkar Raj Thakur: a level touched 3 times, a 3-candle pause under it, then a 5-minute close beyond it buys the ATM call (put at a support); stop the swing, target 1:2 ──
META_PRT04 = dict(sid="PRT-04", name="5-minute breakout of a level touched 3 times with a 3-candle pause under it: a close beyond it buys the ATM call (put for support); stop the swing low (high); target 1:2",
                  chan="Pushkar Raj Thakur: Stock Market Educator", video="7FzLVPdKe1s", tfs=(1,), limits="L3", origin="moved+completed")

PRT04_FIRST = T(9, 45)                  # entries from 09:45 (A)


def _prt04_near(x, lvl):
    """The candle's extreme x is within 0.05% of the level (A: the plan's 'at the level')."""
    return abs(float(x) - lvl) <= lvl * TOL


def _prt04_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # yesterday's high, low and close (23:43)
    orb = _orb(day, 15)                                # the 09:15-09:30 range (A), known once 09:30 has passed
    if p is None or orb is None:
        return
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (01:26); earlier sessions warm ATR(14) up
    atr = _atr14(b)
    bars = _closed_today(b)
    ist = _ist_min(day)
    # (side, level, first candle start that counts, touches it brings): a call above a resistance, a put below a support. His own levels:
    # yesterday's high, yesterday's close (a resistance from below, a support from above) and today's high so far (23:43); the plan's by-eye
    # ones beside them: yesterday's low and the 09:15-09:30 range (A). Yesterday's high / low is itself one touch (A)
    fixed = [(1, float(p[0]), T(9, 15), 1), (1, float(orb[0]), T(9, 30), 0), (-1, float(p[1]), T(9, 15), 1), (-1, float(orb[1]), T(9, 30), 0),
             (1, float(p[2]), T(9, 15), 0), (-1, float(p[2]), T(9, 15), 0)]
    done = set()                                       # the first such candle per level per day (A)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:
            break
        if int(ist[d]) < PRT04_FIRST or n < 3:
            continue
        c = float(b.c[j])
        # today's high so far (23:43; its mirror, today's low, A): as it stood before the pause's first candle (A)
        run = [bars[m][0] for m in range(n - 3)]
        levels = fixed + ([(1, max(float(b.h[x]) for x in run), T(9, 15), 0), (-1, min(float(b.l[x]) for x in run), T(9, 15), 0)] if run else [])
        for side, lvl, t0, touches in levels:
            q = (side, lvl)
            if q in done or side * (c - lvl) <= 0:     # this candle must close beyond the level: above it for a call, below it for a put (A)
                continue
            pz = [bars[m][0] for m in (n - 3, n - 2, n - 1)]
            if int(b.start[pz[0]]) < t0:               # the pause candles are today's, and after the level exists (A)
                continue
            if any(side * (float(b.c[x]) - lvl) >= 0 for x in pz):     # all 3 closed on the near side of the level (A)
                continue
            hi, lo = max(float(b.h[x]) for x in pz), min(float(b.l[x]) for x in pz)
            if not (hi - lo <= 2.0 * atr[pz[-1]]):     # their range together at most 2 x ATR(14) (the plan's pause) (06:40, A)
                continue
            if not _prt04_near(b.h[pz[-1]] if side > 0 else b.l[pz[-1]], lvl):   # the last one at the level (A)
                continue
            for m in range(0, n):                      # touches: today's candles before this one that came to the level without closing beyond it (03:29, A)
                x = bars[m][0]
                if int(b.start[x]) >= t0 and side * (float(b.c[x]) - lvl) <= 0 and _prt04_near(b.h[x] if side > 0 else b.l[x], lvl):
                    touches += 1
            if touches < 3:                            # three touches (03:29)
                continue
            done.add(q)
            if d <= busy:                              # one position at a time; the signal is used up (A)
                continue
            stop = _swing_stop(b, j, side, c)          # the swing low (high) (19:01; A: the plan's swing)
            if not np.isfinite(stop):
                continue
            risk = side * (c - stop)
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            tgt = c + side * 2.0 * risk                # no target of his: 1:2 from the close (A)
            i_out = _spot_exit(day, d, side, stop, tgt)
            k = _atm_leg(ctx_, picks, "PRT-04", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
                break                                  # one position at a time: nothing else on this candle


prt04, prt04_x = _place2("PRT-04")


# ── PRT-05 Pushkar Raj Thakur: 3 candles paused under a resistance (over a support), a close below their low (above their high) buys the ATM put (call); stop the level, target the next level ──
META_PRT05 = dict(sid="PRT-05", name="5-minute pause at a level, then away from it: three candles right under a resistance and a close below their low buys the ATM put (mirror at a support: the call); stop at the level, target the next level on the other side",
                  chan="Pushkar Raj Thakur: Stock Market Educator", video="7FzLVPdKe1s", tfs=(1,), limits="L3", origin="moved+completed")


def _prt05_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # yesterday's high, low and close (23:43)
    orb = _orb(day, 15)                                # the 09:15-09:30 range (A), known once 09:30 has passed
    if p is None or orb is None:
        return
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (01:26); earlier sessions warm ATR(14) up
    atr = _atr14(b)
    bars = _closed_today(b)
    ist = _ist_min(day)
    allv = [float(p[0]), float(p[1]), float(p[2]), float(orb[0]), float(orb[1])]
    # (trade side, level, first candle start that counts): put under a resistance, call over a support. His own levels: yesterday's high,
    # yesterday's close (a resistance from below, a support from above) and today's high so far (None: it moves) (23:43); the plan's by-eye
    # ones beside them: yesterday's low, the 09:15-09:30 range, today's low so far (A)
    levels = [(-1, float(p[0]), T(9, 15)), (-1, float(orb[0]), T(9, 30)), (1, float(p[1]), T(9, 15)), (1, float(orb[1]), T(9, 30)),
              (-1, float(p[2]), T(9, 15)), (1, float(p[2]), T(9, 15)), (-1, None, T(9, 15)), (1, None, T(9, 15))]
    st = [dict(pause=None, free=0, lvl=None) for _ in levels]    # pause = [low, high] of the running pause; free = first bar position that may start a new one
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:
            break
        c = float(b.c[j])
        for q, (side, lvl, t0) in enumerate(levels):
            s_ = st[q]
            if lvl is None:                            # today's high (low) so far: as it stood before the pause's first candle (A)
                run = [bars[m][0] for m in range(n - 2)]
                lvl = s_["lvl"] if s_["pause"] is not None else (max(float(b.h[x]) for x in run) if side < 0 else min(float(b.l[x]) for x in run)) if run else None
                if lvl is None:
                    continue
            if s_["pause"] is not None:
                lo, hi = s_["pause"]
                if side * (c - lvl) <= 0:              # a close at or beyond the level ends the pause without a trade (A)
                    s_["pause"], s_["free"] = None, n + 1
                elif (c < lo) if side < 0 else (c > hi):     # the first close below the pause's low (resistance) / above its high (support): the breakdown (08:20, A)
                    s_["pause"], s_["free"] = None, n + 1    # one trade a pause (A)
                    if d <= busy:    # one position at a time; the signal is used up (A)
                        continue
                    risk = side * (c - lvl)            # the stop is the level itself (07:36)
                    if not risk > 0:
                        continue
                    if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                        continue                       # the desk cannot buy back a contract in the minute its sale fills
                    td = [bars[m][0] for m in range(n + 1)]
                    far = max(float(b.h[x]) for x in td) if side > 0 else min(float(b.l[x]) for x in td)     # today's high (low) so far
                    cand = [x for x in allv + [far] if side * (x - c) >= risk]   # the support / resistance on the other side, at least 1R away (07:36, A)
                    tgt = (min(cand) if side > 0 else max(cand)) if cand else c + 2.0 * side * risk   # none: 1:2 (A)
                    i_out = _spot_exit(day, d, side, lvl, tgt)
                    k = _atm_leg(ctx_, picks, "PRT-05", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
                    if k is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
                else:                                  # still inside / above the pause (resistance), the candle belongs to it and extends it by its wicks (A)
                    s_["pause"] = [min(lo, float(b.l[j])), max(hi, float(b.h[j]))]
                continue
            if n < 2 or n - 2 < s_["free"]:
                continue
            pz = [bars[m][0] for m in (n - 2, n - 1, n)]
            if int(b.start[pz[0]]) < t0:               # today's candles, after the level exists (A)
                continue
            if any(side * (float(b.c[x]) - lvl) <= 0 for x in pz):     # all 3 closed on the near side of the level (08:20, A)
                continue
            hi, lo = max(float(b.h[x]) for x in pz), min(float(b.l[x]) for x in pz)
            if not (hi - lo <= 2.0 * atr[j]):          # their range together at most 2 x ATR(14) (A)
                continue
            if abs(float(b.h[j] if side < 0 else b.l[j]) - lvl) > lvl * TOL:   # the last one's high (low) within 0.05% of the level (A)
                continue
            s_["pause"], s_["lvl"] = [lo, hi], lvl


prt05, prt05_x = _place2("PRT-05")


# ── PTR-01 Polly Trader: Williams Alligator (13/8/5, shifts 8/5/3) on NIFTY 5 minutes, lips over teeth over jaw buys the call at the close, the reverse the put; stop the last 5 candles' low (high), 1:2 ──
META_PTR01 = dict(sid="PTR-01", name="Bill Williams Alligator (13/8/5, shifts 8/5/3) on NIFTY 5 minutes: lips above teeth above jaw buys the ATM call at the close, the reverse order the put; stop the last 5 candles' low (high), 1:2",
                  chan="Polly Trader", video="adufttO8v0s", tfs=(1,), limits="L3", origin="moved+completed")

PTR01_WARM = 40                          # at least 40 earlier 5-minute candles: the jaw (13, shifted 8) is defined (A)


def _ptr01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5-minute candles (A); two earlier sessions warm the lines
    if int((b.off < 0).sum()) < PTR01_WARM:
        return
    jaw, teeth, lips = I.alligator(b)                  # SMMA 13 / 8 / 5 of the median price, shifted 8 / 5 / 3 bars (02:47, 03:38)
    up = lips > teeth                                  # call: green (lips) over red (teeth) over blue (jaw) (04:33)
    up &= teeth > jaw
    dn = (lips < teeth) & (teeth < jaw)                # put: the reverse order (04:42)
    ok = np.isfinite(jaw) & np.isfinite(teeth) & np.isfinite(lips)
    cond = np.where(ok & up, 1, np.where(ok & dn, -1, 0))
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes to 15:00, 3 trades a day (A)
            break
        side = int(cond[j])
        if not side or d <= busy:                      # one position at a time (A)
            continue
        if cond[j - 1] == side:                        # the instant it forms (04:33; A: the order is new on this closed candle)
            continue
        s_in = float(b.c[j])                           # bought at the close of that candle (A)
        lows = [float(b.l[q] if side > 0 else b.h[q]) for q, _d in bars[max(0, n - 4):n + 1]]   # last 5 closed candles of today (A)
        stop = min(lows) if side > 0 else max(lows)
        risk = side * (s_in - stop)
        if not risk > 0:                               # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # a print at the stop; at 1:2 (A); else the desk's 15:14
        k_ = _atm_leg(ctx_, picks, "PTR-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


ptr01, ptr01_x = _place2("PTR-01")


# ── RIS-01 j3FpCHvPqCI: Camarilla reversal on NIFTY 5 minutes, a candle touching R3 (S3) and closing back inside buys the ATM put (call); stop R4 (S4); target 1:2 ──
META_RIS01 = dict(sid="RIS-01", name="NIFTY 5-minute Camarilla reversal: a candle touching R3 (S3) and closing back inside buys the ATM put (call); stop at R4 (S4); target 1:2",
                  chan="RisingPhoenixTrading", video="j3FpCHvPqCI", tfs=(1,), limits="L3", origin="completed")


def _ris01_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # yesterday's high, low and close (02:04)
    if p is None:
        return
    cam = _camarilla(p[0], p[1], p[2])                 # R3 = C + 1.1 x range / 4, R4 = C + 1.1 x range / 2 (A: the standard formulas)
    r3, r4, s3, s4 = cam["R3"], cam["R4"], cam["S3"], cam["S4"]
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (A)
    bars = _closed_today(b)
    ist = _ist_min(day)
    done = {1: False, -1: False}                       # one entry per level per day (A)
    broke = {1: False, -1: False}                      # an earlier candle today closed beyond R4 (S4): the reversal is off (03:55)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:
            break
        h, l, c = float(b.h[j]), float(b.l[j]), float(b.c[j])
        for side, lvl, stop, bk in ((-1, r3, r4, broke[-1]), (1, s3, s4, broke[1])):
            # put (side -1): the high reaches R3 (within 0.05%) and the candle closes back below it (03:22; A)
            # call (side +1): the low reaches S3 (within 0.05%) and the candle closes back above it (03:28; A)
            reach = h >= lvl * (1 - TOL) if side < 0 else l <= lvl * (1 + TOL)
            if done[side] or bk or not reach or side * (c - lvl) <= 0:
                continue
            done[side] = True
            if d <= busy:                              # one position at a time; the signal is used up (A)
                continue
            risk = side * (c - stop)                   # the stop right beyond R4 (S4) (03:34): a print at R4 / S4
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            tgt = c + side * 2.0 * risk                # no target of his: 1:2 (A)
            i_out = _spot_exit(day, d, side, stop, tgt)
            k = _atm_leg(ctx_, picks, "RIS-01", day, d, side, i_out, risk)   # the current weekly ATM put / call (A)
            if k is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
        if c > r4:
            broke[-1] = True                           # a close above R4: the reversal is off the table (03:55), for the rest of the day (A)
        if c < s4:
            broke[1] = True


ris01, ris01_x = _place2("RIS-01")


# ── RIS-02 j3FpCHvPqCI: Camarilla breakout on NIFTY 5 minutes, a strong candle closing beyond R4 (S4) buys the ATM call (put); stop the candle's other end; target 1:2 ──
META_RIS02 = dict(sid="RIS-02", name="NIFTY 5-minute Camarilla breakout: a strong candle closing beyond R4 buys the ATM call (S4: the put); stop the candle's other end; target 1:2",
                  chan="RisingPhoenixTrading", video="j3FpCHvPqCI", tfs=(1,), limits="L3", origin="completed")


def _ris02_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # yesterday's high, low and close (02:04)
    if p is None:
        return
    cam = _camarilla(p[0], p[1], p[2])                 # R4 = C + 1.1 x range / 2, S4 = C - 1.1 x range / 2 (A: the standard formulas)
    r4, s4 = cam["R4"], cam["S4"]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A); the previous session gives the 10 candles the strength test looks back on
    big = _big(b.o, b.h, b.l, b.c)                     # strong = body >= 2 x the average body of the previous 10 and >= 60% of its range (04:03; A)
    bars = _closed_today(b)
    ist = _ist_min(day)
    done = {1: False, -1: False}                       # one entry per level per day (A)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:
            break
        if j < 1:
            continue
        o, h, l, c, cp_ = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j]), float(b.c[j - 1])
        for side, lvl in ((1, r4), (-1, s4)):
            # call (side +1): green, closes above R4, the candle before closed at or below it (03:48; A); put: red, closes below S4, the one before at or above it
            if done[side] or not big[j] or side * (c - o) <= 0 or side * (c - lvl) <= 0 or side * (cp_ - lvl) > 0:
                continue
            done[side] = True
            if d <= busy:                              # one position at a time; the signal is used up (A)
                continue
            stop = l if side > 0 else h                # the signal candle's other end (A)
            risk = side * (c - stop)
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            tgt = c + side * 2.0 * risk                # no target of his: 1:2 (A)
            i_out = _spot_exit(day, d, side, stop, tgt)
            k = _atm_leg(ctx_, picks, "RIS-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k


ris02, ris02_x = _place2("RIS-02")


# ── RMA-01 Rajesh Matia: 15-minute breakout failure, the first 5-minute candle of a 15-minute period closes beyond the last 15-minute candle, the print back through its far end buys the opposite option, stop its other end, 1:2 ──
META_RMA01 = dict(sid="RMA-01", name="15-minute breakout failure: the first 5-minute candle of a 15-minute period closes beyond the last 15-minute candle's range, then a print back under its low (above its high for the mirror) buys the ATM put (call); stop its other end, 1:2",
                  chan="RAJESH MATIA", video="Xa-ibDIpho0", tfs=(1,), limits="L3", origin="completed")

RMA01_WAIT = 3                          # the failure must come within the next 3 five-minute candles (A)


def _rma01_ctx(ctx_, picks, days, di):
    day = days[di]
    b5, b15 = _series(days, di, 5, n_prev=0), _series(days, di, 15, n_prev=0)   # NIFTY 5 and 15 minutes (01:19)
    bars = _closed_today(b5)
    ist = _ist_min(day)
    p15 = {int(b15.start[j]): j for j in np.flatnonzero(b15.off == 0) if int(b15.dec[j]) >= 0}   # closed 15-minute candles by start
    trades, busy, last = 0, -1, None
    for j, d in bars:
        P = int(b5.start[j])
        if (P - T(9, 15)) % 15 or P < T(9, 30) or P > T(14, 45) or trades >= 3:   # the first 5-minute candle of a 15-minute period, 09:30-14:45 (01:46; A)
            continue
        q = p15.get(P - 15)                            # the 15-minute candle just before the period (01:19)
        if q is None:
            continue
        H, L = float(b15.h[q]), float(b15.l[q])
        c = float(b5.c[j])
        if c > H:                                      # closed above its high: the breakout candle (01:46); the failure buys the PUT (01:56)
            side, trig, stop = -1, float(b5.l[j]), float(b5.h[j])    # trigger: a print under its low; stop: its high (A)
        elif c < L:                                    # closed below its low: the breakdown candle (02:49); the failure buys the CALL (03:58)
            side, trig, stop = 1, float(b5.h[j]), float(b5.l[j])     # trigger: a print above its high; stop: its low (A)
        else:
            continue
        for i in range(d + 1, len(day.t)):             # NIFTY's one-minute prints after the candle closed
            if int(ist[i]) >= B2_LAST_ENTRY or int(ist[i]) >= P + 5 * (1 + RMA01_WAIT):   # to 15:00; within the next 3 candles (A)
                break
            s = float(day.spot[i])
            if not np.isfinite(s) or side * (s - trig) <= 0:   # the first print beyond the trigger: call above the high, put under the low (01:56, 03:58)
                continue
            if i <= busy:                              # a position is open: this failure is lost (A: one position at a time)
                break
            risk = side * (s - stop)
            if not risk > 0:
                break
            if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
                break                                  # the desk cannot buy back a contract in the minute its sale fills
            tgt = s + side * 2 * risk                  # 1:2 from the entry print (A)
            i_out = _spot_exit(day, i, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
            k = _atm_leg(ctx_, picks, "RMA-01", day, i, side, i_out, risk)   # the current weekly ATM put / call (A)
            if k is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
            break


rma01, rma01_x = _place2("RMA-01")


# ── SAH-04 SAHI: NIFTY 5-minute opening range 9:15-9:45, a strong breakout candle or breakout + pullback + strong confirmation candle at its close, stop the breakout candle's other end, half at 1:1.5, the rest trailed, entries to 11:30 ──
META_SAH04 = dict(sid="SAH-04", name="NIFTY 5-minute opening range 9:15-9:45: a strong breakout candle, or a breakout, a pullback and a strong confirmation candle, buys the ATM call at its close (put below); stop the breakout candle's other end; half out at 1:1.5, the rest at cost and trailed; entries to 11:30",
                  chan="SAHI", video="uV7P7n4UwJA", tfs=(1,), limits="L3", origin="completed")

SAH04_END = T(11, 30)                    # the entry must be taken before 11:30 (03:44)
SAH04_RANGE = 6                          # the six 5-minute candles of the first 30 minutes, 9:15 to 9:45 (02:07)
SAH04_RR = 1.5                           # "1:1.5 or 1:2": the first value (04:04; A)


def _sah04_out(day, b, bars, n, side, s_in, stop0, R):
    """(half, out): the first print at 1:1.5 books half (05:57); the rest's stop goes to the entry and is trailed from there: the best
    5-minute close since the entry less 1R, never loosened (05:57; A: the plan's trail). Stopped before the target: (None, out)."""
    x = _spot_exit(day, bars[n][1], side, stop0, s_in + SAH04_RR * side * R)
    if x is None or side * (float(day.spot[x]) - s_in) <= 0:
        return None, x
    stop, i_from, best = s_in, x, s_in
    for j, d in bars[n + 1:]:
        c = float(b.c[j])
        if d > x:
            y = _first(day, i_from, d, lambda s, st=stop: side * (s - st) <= 0)
            if y is not None:
                return x, y
            i_from = d
        best = max(best, c) if side > 0 else min(best, c)
        if d >= x:
            stop = max(stop, best - R) if side > 0 else min(stop, best + R)
    return x, _first(day, i_from, len(day.t) - 1, lambda s, st=stop: side * (s - st) <= 0)


def _sah04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # his 5-minute chart (01:30); the average body of the previous 10 candles may reach into the day before (A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    if len(bars) <= SAH04_RANGE or int(b.start[bars[0][0]]) != T(9, 15):
        return
    jr = [j for j, _d in bars[:SAH04_RANGE]]
    H, L = float(b.h[jr].max()), float(b.l[jr].min())  # the high and low of the first 30 minutes (02:07); no trade inside it (00:54)
    big = _big(b.o, b.h, b.l, b.c)                     # "big body" (A: the plan's big candle)
    rng = np.maximum(b.h - b.l, 1e-9)
    atr = _atr14(b)
    st = {1: None, -1: None}                           # per side: None = no breakout yet, "dead", or the pending setup [B, P]
    trades, busy, last = 0, -1, None
    for n in range(SAH04_RANGE, len(bars)):
        j, d = bars[n]
        if int(ist[d]) >= SAH04_END or trades >= 3:    # entries to 11:30 (03:44), 3 trades a day (A)
            break
        c = float(b.c[j])
        for side in (1, -1):
            s_ = st[side]
            lvl = H if side > 0 else L                 # the range end broken in this direction
            if s_ == "dead":
                continue
            if s_ is None:
                if side * (c - lvl) <= 0:              # the first candle closing above the high (below the low) is the breakout candle (02:22; A)
                    continue
                wick = (float(b.h[j]) - max(float(b.o[j]), c)) if side > 0 else (min(float(b.o[j]), c) - float(b.l[j]))
                if big[j] and wick <= 0.10 * rng[j]:   # big body, small wick on the side of the break (02:54; A): a direct entry (03:00)
                    st[side] = "dead"                  # one breakout per side a day (A)
                    ent = (side, j)
                else:
                    st[side] = [j, None]               # else wait for the pullback (02:34)
                    continue
            else:
                B, P = s_
                bfar = float(b.l[B]) if side > 0 else float(b.h[B])
                if side * (c - lvl) <= 0 or side * (c - bfar) < 0:   # a close back inside the range, or beyond the breakout candle's other end: dropped (A)
                    st[side] = "dead"
                    continue
                if side * (c - float(b.o[j])) < 0:     # a candle of the other colour is the pullback; its latest one counts (02:34, 05:14; A)
                    s_[1] = j
                    continue
                if P is None or not (side * (c - float(b.o[j])) > 0 and big[j] and side * (c - float(b.c[P])) > 0):   # a strong candle the break's way, closing beyond the pullback candle's close (03:29, 03:56, 07:47)
                    continue
                st[side] = "dead"
                ent = (side, B)
            side, B = ent
            if d <= busy:                              # one position at a time (A); the setup is used up
                continue
            s_in = float(c)                            # in at that candle's close (03:56; A)
            stop = float(b.l[B]) if side > 0 else float(b.h[B])   # below (above) the breakout candle (03:56; A: exactly its low / high)
            risk = side * (s_in - stop)
            if not risk > 0 or not _stop_ok(atr, j, risk):   # not beyond the entry, or "too big" (A: over 2 x ATR)
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_half, i_out = _sah04_out(day, b, bars, n, side, s_in, stop, risk)     # half at 1:1.5, the rest at cost and trailed (04:04, 05:57); else the desk's 15:14
            k_ = _atm_leg(ctx_, picks, "SAH-04", day, d, side, i_out, risk, i_half=i_half)     # the current weekly ATM call / put (A)
            if k_ is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k_


sah04, sah04_x = _place2("SAH-04")


# ── SAN-01 Sanket Thakar, CMT: 50 EMA crosses above 200 EMA on NIFTY 5 minutes: buy the ATM call at that close; out when 50 closes back below 200 ──
META_SAN01 = dict(sid="SAN-01", name="50 EMA / 200 EMA golden cross on the NIFTY 5-minute chart, long only: the close where 50 crosses above 200 buys the ATM call; out when 50 crosses back below 200",
                  chan="Sanket Thakar, CMT", video="WaYf_SltqWA", tfs=(1,), limits="L3", origin="completed")


def _san01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=4)                 # NIFTY 5 minutes (14:43); 4 earlier sessions warm the 200 EMA up (A)
    if int((b.off < 0).sum()) < 200:                   # both averages need their 200 candles of history
        return
    e50, e200 = I.ema(b.c, 50), I.ema(b.c, 200)        # 50 and 200 period EMA of the closes (02:08)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # candles to 15:00, 3 trades a day (A)
            break
        if j < 1 or not (np.isfinite(e50[j]) and np.isfinite(e200[j]) and np.isfinite(e50[j - 1]) and np.isfinite(e200[j - 1])):
            continue
        if not (e50[j] > e200[j] and e50[j - 1] <= e200[j - 1]):   # the 50 crosses above the 200: long only (05:19, 08:38; A: known at the close)
            continue
        i = d                                          # the entry is the close of the crossing candle (A)
        if i <= busy:                                  # one position at a time (A)
            continue
        c = float(b.c[j])
        lows = [float(b.l[q]) for q, _d in bars[max(0, n - 4):n + 1]]   # stop: lowest low of the last 5 closed candles of today, the signal candle included (A)
        stop = min(lows)
        risk = c - stop
        if not risk > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_sp = _first(day, i, len(day.t) - 1, lambda s, st=stop: s <= st)   # a NIFTY print at the stop sells (A); no target: his exit is the cross back
        i_x = _next_close(bars, n, lambda q: e50[q] < e200[q])   # out when the 50 is back below the 200, read at a candle's close (10:25)
        outs = [x for x in (i_sp, i_x) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 close (A)
        k = _atm_leg(ctx_, picks, "SAN-01", day, i, 1, i_out, risk)    # the current weekly ATM call (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


san01, san01_x = _place2("SAN-01")


# ── SKA-01 Sanjay Kathuria: PCR of the change in OI of the floor strike + 3 at 11:00 sets the side; after 11:30 the first touch of the option's own VWAP buys the 3-strikes-OTM option; stop 60 index points, 1:1.5 ──
META_SKA01 = dict(sid="SKA-01", name="PCR of the change in OI of the floor strike + 3 at 11:00 sets the side (above 1.25 call, under 1 put); after 11:30 the first touch of the option's own VWAP buys the 3-strikes-OTM option; stop 60 index points, target 1:1.5",
                  chan="Sanjay Kathuria", video="TK6eM3YL_VQ", tfs=(1,), limits="L3", origin="completed")

SKA01_CALL, SKA01_PUT = 1.25, 1.0       # PCR above 1.25 calls, under 1 puts, between: no trade (26:23, 26:44)
SKA01_STOP, SKA01_RR = 60.0, 1.5        # stop 60 NIFTY points, target 1:1.5 (46:49, 47:22)
SKA01_OTM = 3                           # 0.3 delta = three strikes out of the money, his own example (40:14, 38:48; A)


def _ska01_pcr(day):
    """The put-call ratio of the change in open interest read at 11:00: the puts of the day's floor strike and of the three
    strikes below it over the calls of the floor strike and of the three above it (23:05, 25:12), the floor = the ATM of the day's
    first print (his 9:08 level; A); the change = the OI now less the OI of the first recorded print of the day (A). None when it
    cannot be read or a side's change is not positive."""
    i = _idx(day, T(11, 0))
    if i < 0 or not day.exp:
        return None
    a = _atm(day, 0)
    if a is None:
        return None
    dc = dp = 0.0
    for q in range(4):
        for cp in "CP":
            k = _key(day, a + (q if cp == "C" else -q) * OPT_STEP, cp)
            if k is None:
                return None
            o = day.q[k][:, 3].astype(float)
            fin = np.flatnonzero(np.isfinite(o[:i + 1]))
            if not len(fin) or not np.isfinite(o[i]):
                return None
            d = float(o[i] - o[int(fin[0])])
            if cp == "C":
                dc += d
            else:
                dp += d
    if not (dc > 0 and dp > 0):
        return None
    return dp / dc


def _ska01_ctx(ctx_, picks, days, di):
    day = days[di]
    pcr = _ska01_pcr(day)
    if pcr is None:
        return
    side = 1 if pcr > SKA01_CALL else (-1 if pcr < SKA01_PUT else 0)    # above 1.25 call, under 1 put, else no trade (26:23, 26:44)
    if not side:
        return
    cp = "C" if side > 0 else "P"
    i0 = _idx(day, T(11, 30))                          # trades after 11:30 (07:03)
    if i0 < 1:
        return
    ist = _ist_min(day)
    cache = {}
    trades, busy, last = 0, -1, None
    for i in range(i0, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        if i <= busy:                                  # one position at a time (A)
            continue
        a = _atm(day, i)
        s = float(day.spot[i])
        if a is None or not np.isfinite(s):
            continue
        key = _key(day, a + side * SKA01_OTM * OPT_STEP, cp)    # the option three strikes out of the money, at the decision minute (38:48; A)
        if key is None:
            continue
        v = cache.get(key)
        if v is None:                                  # the option's own session VWAP: mid x each minute's volume, cumulative from the open (33:53; A: VWAP read on the option)
            m, mv = _mids(day, key), _minute_vol(day, key)
            num, den = np.cumsum(np.nan_to_num(m) * mv), np.cumsum(mv)
            with np.errstate(invalid="ignore", divide="ignore"):
                vw = np.where(den > 0, num / den, np.nan)
            v = cache[key] = (m, vw)
        m, vw = v
        if not (np.isfinite(m[i]) and np.isfinite(m[i - 1]) and np.isfinite(vw[i]) and np.isfinite(vw[i - 1])):
            continue
        if not ((m[i - 1] > vw[i - 1] and m[i] <= vw[i]) or (m[i - 1] < vw[i - 1] and m[i] >= vw[i])):   # the premium comes back to its VWAP: the first print at or across it after one clear of it (33:53; A)
            continue
        if last is not None and i == busy + 1 and key == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        stop = s - side * SKA01_STOP                   # 60 NIFTY points against the entry print (46:49)
        tgt = s + side * SKA01_STOP * SKA01_RR         # 1:1.5 of the stop (47:22)
        i_out = _spot_exit(day, i, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
        if _atm_leg(ctx_, picks, "SKA-01", day, i, side, i_out, SKA01_STOP, itm=-SKA01_OTM) is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), key


ska01, ska01_x = _place2("SKA-01")


# ── SMP-01 Stock Mart Pro: NIFTY 5-minute ORB from the 2nd and 3rd candles - the first 5-minute close beyond the range buys the ATM option; stop the range's other end, 1:1, one trade a day ──
META_SMP01 = dict(sid="SMP-01", name="NIFTY 5-minute ORB from the 2nd and 3rd candles (09:20-09:29): the first 5-minute close beyond the range buys the ATM call (put); stop the range's other end, target 1:1; one trade a day",
                  chan="Stock Mart Pro || Jyoti Karande Ingale", video="-XT0XyjA6pE", tfs=(1,), limits="L3", origin="completed")


def _smp01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (01:38)
    bars = _closed_today(b)
    ist = _ist_min(day)
    rg = [j for j, _d in bars if T(9, 20) <= int(b.start[j]) < T(9, 30)]   # the 2nd and 3rd candles; the first is skipped (01:51, 02:10)
    if len(rg) != 2 or int(b.start[rg[0]]) != T(9, 20):
        return
    hi = max(float(b.h[j]) for j in rg)
    lo = min(float(b.l[j]) for j in rg)
    for j, d in bars:
        if int(b.start[j]) < T(9, 30):                 # wait for the third candle (04:52); entries from the candle after it
            continue
        if int(ist[d]) >= B2_LAST_ENTRY:               # entries to 15:00 (A)
            return
        c = float(b.c[j])
        side = 1 if c > hi else (-1 if c < lo else 0)  # the first 5-minute close above the range high buys the call (02:46), below the low the put (02:36; A: a plain break is a close, 06:03)
        if side == 0:
            continue
        s = float(day.spot[d])
        stop = lo if side > 0 else hi                  # stop at the range's other end (03:19, 05:13)
        risk = side * (s - stop)
        if not risk > 0:
            return
        tgt = s + side * risk                          # target 1:1 (05:29), from the entry print (A)
        i_out = _spot_exit(day, d, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
        _atm_leg(ctx_, picks, "SMP-01", day, d, side, i_out, risk)    # the current weekly ATM call / put (02:46; A)
        return                                         # one trade a day (05:45)


smp01, smp01_x = _place2("SMP-01")


# ── STB-02 Stock Burner: doji at a level on NIFTY 5 minutes, the first later close beyond its high (low) buys the call (put), stop its other end, 1:1 ──
META_STB02 = dict(sid="STB-02", name="Doji at a level on NIFTY 5 minutes: the first later candle closing above (below) the doji's high (low) buys the ATM call (put); stop the doji's other end; target 1:1",
                  chan="Stock Burner", video="_8K8WCnKMJQ", tfs=(1,), limits="L3", origin="completed")


def _stb02_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    orb = _orb(day, 15)
    if prev is None or orb is None:
        return
    lv = [prev[0], prev[1], orb[0], orb[1]]            # support / resistance (18:49; A): yesterday's high and low, today's 09:15-09:30 high and low
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (A)
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    dj = _doji(o, h, l, c) & (h > l)                   # a doji: body at most 10% of its range (A)
    ist = _ist_min(day)
    pend = None                                        # the waiting doji: (high, low)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if pend is not None:
            side = 1 if c[j] > pend[0] else (-1 if c[j] < pend[1] else 0)    # any later candle: out above the doji's high = calls, under its low = puts (18:55, 19:14; A: a close)
            if side:
                stop = pend[1] if side > 0 else pend[0]    # the doji's other end (19:35)
                pend = None                            # the doji is used, a trade or not (A)
                risk = side * (c[j] - stop)
                if risk > 0 and d > busy and not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):   # one position at a time (A)
                    i_out = _spot_exit(day, d, side, stop, c[j] + side * risk)    # a NIFTY print at the doji's other end (19:28) or 1:1 on (23:57; A: the first value); else the desk's 15:14
                    k = _atm_leg(ctx_, picks, "STB-02", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
                    if k is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
        if int(b.start[j]) >= T(9, 30) and dj[j] and any(l[j] <= v * (1 + TOL) and h[j] >= v * (1 - TOL) for v in lv):   # a doji on a level, within 0.05% (18:49; A)
            pend = (float(h[j]), float(l[j]))          # the newest one counts (A)


stb02, stb02_x = _place2("STB-02")


# ── STB-03 Stock Burner: rejection (hammer) candle at support on NIFTY 5 minutes, the first print above its high buys the call, stop its low, 1:1 ──
META_STB03 = dict(sid="STB-03", name="Rejection (hammer) candle at support on NIFTY 5 minutes: the first print above its high buys the ATM call; stop its low; target 1:1",
                  chan="Stock Burner", video="_8K8WCnKMJQ", tfs=(1,), limits="L3", origin="completed")


def _stb03_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    orb = _orb(day, 15)
    if prev is None or orb is None:
        return
    lv = [prev[0], prev[1], orb[0], orb[1]]            # support levels (19:53; A): yesterday's high and low, today's 09:15-09:30 high and low
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (A)
    bars = _closed_today(b)
    ham = _hammer(b.o, b.h, b.l, b.c) & (np.asarray(b.h) > np.asarray(b.l))    # the rejection candle = the plan's hammer (20:30; A)
    ist = _ist_min(day)
    pend = []                                          # hammers waiting for a print above their high: (high, low)
    ptr, trades, busy, last = 0, 0, -1, None
    for i in range(bars[0][1] + 1 if bars else len(day.t), len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        s = float(day.spot[i])
        hit = None
        if np.isfinite(s):
            for hq in pend:                            # the first print above a waiting hammer's high enters (21:20; as soon as it breaks)
                if s > hq[0]:
                    hit = hq
                    break
        if np.isfinite(s):
            pend = [x for x in pend if s >= x[1]]      # price under a waiting hammer's low: its logic has failed (21:26)
        if hit is not None:
            pend = [x for x in pend if x[0] > s]       # a hammer whose high has printed is used, a trade or not (A)
            stop = hit[1]                              # stop: the hammer's low (21:26)
            risk = s - stop
            if risk > 0 and i > busy:                  # one position at a time (A)
                if not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C") == last):
                    i_out = _spot_exit(day, i, 1, stop, s + risk)    # a NIFTY print at the low ('as soon as price comes under it', 21:26) or 1:1 on (23:57; A: the first value); else the desk's 15:14
                    k = _atm_leg(ctx_, picks, "STB-03", day, i, 1, i_out, risk)    # the current weekly ATM call (A)
                    if k is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
        while ptr < len(bars) and bars[ptr][1] <= i:   # candles closed by this print are known from the next print on
            j, d = bars[ptr]
            ptr += 1
            c, hq = float(b.c[j]), (float(b.h[j]), float(b.l[j]))
            if int(b.start[j]) >= T(9, 30) and ham[j] and any(abs(hq[1] - v) <= v * TOL and c > v for v in lv):   # its low at a level, its close above it (19:53; A)
                pend.append(hq)


stb03, stb03_x = _place2("STB-03")


# ── STB-04 Stock Burner: a big candle that engulfs the previous one on NIFTY 5 minutes buys the call (put) at its close, stop its other end, 1:1 ──
META_STB04 = dict(sid="STB-04", name="Big engulfing candle on NIFTY 5 minutes: a big candle that engulfs the previous one buys the ATM call (put for a red one) at its close; stop the candle's other end; target 1:1",
                  chan="Stock Burner", video="_8K8WCnKMJQ", tfs=(1,), limits="L3", origin="completed")


def _stb04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A); the previous session warms the average body up
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    q = np.flatnonzero(b.start < T(15, 15))            # the recorder's print stands still from 15:15: no bodies to average (A)
    big = np.zeros(len(c), bool)
    big[q] = _big(o[q], h[q], l[q], c[q])              # a big bar, wherever it shows (17:21, 22:22; A: the set's big candle)
    up, dn = _engulf(o, h, l, c, 1), _engulf(o, h, l, c, -1)    # it has engulfed the candle before it (17:55, 18:02; a red one 29:30)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        side = 1 if up[j] else (-1 if dn[j] else 0)
        if not side or not big[j] or int(b.off[j - 1]) != 0:   # the engulfed candle is one of today (A)
            continue
        stop = float(l[j] if side > 0 else h[j])       # the big candle's low (13:45, 29:55), its high for a put
        risk = side * (c[j] - stop)
        if not risk > 0 or d <= busy:                  # one position at a time (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c[j] + side * risk)    # a NIFTY print at the stop or 1:1 on (23:57; A: the first value); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "STB-04", day, d, side, i_out, risk)    # the entry on that candle = its closing print (13:45; A); the current weekly ATM option (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


stb04, stb04_x = _place2("STB-04")


# ── STS-02 Strategic Stocks: long straddle triggers - at 09:30 the ATM call and put each get a trigger 15% over their 09:30 premium; the first to print there is bought; stop 25%, target 100% ──
META_STS02 = dict(sid="STS-02", name="Long straddle triggers at 9:30: the ATM call and put each triggered at +15% of its 9:30 premium; the first to cross is bought; stop 25%, target 100%, out 15:14",
                  chan="Strategic Stocks", video="HOhYoHy9hcI", tfs=(1,), limits="L3", origin="moved+completed")

STS02_AT = T(9, 30)                     # the premiums are noted at 9:30 (01:51)
STS02_UP = 0.15                         # each leg's entry level = its 9:30 premium + 15% (02:12)
STS02_STOP = 0.25                       # stop 25% of the premium paid (03:42; A: per cent)
STS02_TGT = 1.00                        # profit booked at 100% (03:49)


def _sts02_next(day, key, ist, i, f):
    """The row an order decided at snapshot i fills: the contract's next quote (f = ask or bid) in a later minute (None: none)."""
    return next((y for y in range(i + 1, len(day.t)) if np.isfinite(f(day, key, y)) and int(ist[y]) > int(ist[i])), None)


def _sts02_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp:
        return
    i0 = _idx(day, STS02_AT)                           # the 09:30 snapshot
    if i0 < 0:
        return
    atm = _atm(day, i0)                                # the current weekly expiry's ATM strike at 09:30 (A)
    if not np.isfinite(atm):
        return
    ist, n = _ist_min(day), len(day.t)
    legs = []
    for cp in "CP":
        key = _key(day, atm, cp)
        if key is None:
            return
        m = _mids(day, key)
        if not (np.isfinite(m[i0]) and m[i0] > 0):
            return
        legs.append((key, m, (1.0 + STS02_UP) * float(m[i0]), float(m[i0])))   # its 09:30 premium (mid) and the level 15% over it (02:12; A: mid)
    for i in range(i0 + 1, n):
        if int(ist[i]) >= B2_LAST_ENTRY:               # entries 09:31 to 15:00 (A)
            return
        hit = [(float(m[i]) / base, -k, key, m) for k, (key, m, lvl, base) in enumerate(legs) if np.isfinite(m[i]) and m[i] >= lvl]
        if not hit:
            continue
        _r, _k, key, m = max(hit, key=lambda h: h[:2])  # the first leg to print at or over its level is bought (02:52); both in one minute: the larger rise, the call on a tie (A)
        x = _sts02_next(day, key, ist, i, ask)
        if x is None:
            return
        E = float(ask(day, key, x))                    # bought at the next recorded ask
        stop, tgt = E * (1 - STS02_STOP), E * (1 + STS02_TGT)
        y = None
        for q in range(x + 1, n):
            if int(ist[q]) >= T(15, 14):
                break
            bq = float(bid(day, key, q))
            if np.isfinite(bq) and (bq <= stop or bq >= tgt):      # the bid at or under the stop, or at the target, sells (A)
                y = q
                break
        _leg(ctx_, picks, "STS-02", day, key, day.t[i], None if y is None else day.t[y], frac=0.95, risk_frac=STS02_STOP)   # out by the desk's 15:14 close otherwise (A)
        return                                         # the other leg is not bought; one trade a day (A)


sts02, sts02_x = _place2("STS-02")


# ── TAD-01 TradeTonic: expiry day, 15:00 buy of the ATM call and put together; stop when the pair's loss reaches Rs 100 per lot (his Rs 1000 for 10 lots); no target; both sold at 15:14 ──
META_TAD01 = dict(sid="TAD-01", name="Expiry-day 15:00 buy of the ATM call and ATM put together on NIFTY; stop when the pair's loss reaches Rs 100 per lot (his Rs 1000 for 10 lots); no target; both sold at 15:14",
                  chan="TradeTonic", video="4ov64DlJvYk", tfs=(1,), limits="L3", origin="creator")

TAD01_LOT = 65                          # NIFTY's lot, the desk's (A)
TAD01_LOSS = 100.0                      # the pair's loss limit: Rs 1000 for 10 lots = Rs 100 per lot of each leg (04:54, 03:21; A)


def _tad01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] != day.date:          # the weekly expiry day only (00:10)
        return
    i = _idx(day, T(15, 0))                            # bought at 15:00, a clock time (02:15)
    if i < 0 or i + 1 >= len(day.t):
        return
    a = _atm(day, i)
    kc, kp = _key(day, a, "C"), _key(day, a, "P")      # the ATM call and the ATM put together, the current weekly expiry (02:22, 07:28)
    if kc is None or kp is None:
        return
    fc, fp = ask(day, kc, i + 1), ask(day, kp, i + 1)  # the fills: the next recorded minute's asks
    if not (np.isfinite(fc) and np.isfinite(fp)):
        fc, fp = ask(day, kc, i), ask(day, kp, i)
    if not (np.isfinite(fc) and np.isfinite(fp) and fc > 0 and fp > 0):
        return
    cost = fc + fp
    x = None
    for y in range(i + 2, len(day.t)):                 # the pair cut when its loss reaches Rs 100 per lot-pair (04:54); no target (07:12); else the desk's 15:14 (04:07; A)
        v = bid(day, kc, y) + bid(day, kp, y)
        if np.isfinite(v) and (v - cost) * TAD01_LOT <= -TAD01_LOSS:
            x = y
            break
    for k in (kc, kp):                                 # no engine stop of its own (frac 1.0); sized on the sizing floor (A)
        _leg(ctx_, picks, "TAD-01", day, k, day.t[i], None if x is None else day.t[x], frac=1.0, risk_frac=MIN_RISK_FRAC)
                                                       # one pair a day, no re-entry (07:12)


tad01, tad01_x = _place2("TAD-01")


# ── TCH-09 Trader Chitra: 15-minute double Supertrend (ATR 5, factors 3 and 2) on NIFTY, the first green (red) candle beyond both lines, or one back at the nearer line, the first print above its high (below its low) buys the call (put), stop its other end, 1:2 ──
META_TCH09 = dict(sid="TCH-09", name="15-minute double Supertrend (ATR 5 with factors 3 and 2) on NIFTY: the first green (red) candle beyond both lines, or one back at the nearer line, the first print above its high (below its low) buys the ATM call (put); stop its other end; 1:2",
                  chan="Trader Chitra", video="pq_u-YnzUD0", tfs=(1,), limits="L3", origin="completed")

TCH09_WAIT = 3                          # the signal is dropped when 3 candles pass without a break (A)


def _tch09_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=2)                # NIFTY 15 minutes (08:15); two earlier sessions warm the lines up (A)
    if int((b.off < 0).sum()) < 20:
        return
    l3, _d3 = I.supertrend(b, 5, 3.0)                  # Supertrend ATR length 5, factor 3 (07:45)
    l2, _d2 = I.supertrend(b, 5, 2.0)                  # the second: ATR length 5, factor 2 (07:50)
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    lng = np.isfinite(l3) & np.isfinite(l2) & (c > l3) & (c > l2)      # the close beyond both lines: both support lines under it (08:53, 09:40)
    sht = np.isfinite(l3) & np.isfinite(l2) & (c < l3) & (c < l2)      # the mirror: both resistance lines over it (09:57)
    ist = _ist_min(day)
    bars = _closed_today(b)
    pend = None                                        # the waiting signal: (side, level, stop, line, candles seen)
    fresh = 0                                          # the side whose both-line state began and has had no signal candle yet
    ptr, trades, busy, last = 0, 0, -1, None
    for i in range(bars[0][1] + 1 if bars else len(day.t), len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        s = float(day.spot[i])
        if pend is not None and np.isfinite(s) and pend[0] * (s - pend[1]) > 0:    # the first print beyond the signal candle's high (low): no closing used (09:12, 09:57)
            side, _lv, stop = pend[:3]
            pend = None                                # the signal is used, a trade or not (A)
            risk = side * (s - stop)                   # stop: the signal candle's other end (09:04)
            if risk > 0 and i > busy:                  # one position at a time (A)
                if not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last):
                    tgt = s + side * 2 * risk          # target 1:2 on NIFTY (A)
                    i_out = _spot_exit(day, i, side, stop, tgt)    # a NIFTY print at the stop (touch) or the target sells; else the desk's 15:14 (A)
                    k = _atm_leg(ctx_, picks, "TCH-09", day, i, side, i_out, risk)    # the current weekly ATM call / put (A)
                    if k is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
        while ptr < len(bars) and bars[ptr][1] <= i:   # candles closed by this print are known from the next print on
            j = bars[ptr][0]
            ptr += 1
            if pend is not None:
                side, lv, stop, line, seen = pend
                seen += 1
                if side * (c[j] - _tch09_line(l3, l2, j, side)) < 0 or seen >= TCH09_WAIT:   # a close back through the nearest line, or 3 candles without a break: dropped (A)
                    pend = None
                else:
                    pend = (side, lv, stop, line, seen)
            side = 1 if lng[j] else (-1 if sht[j] else 0)
            if not side:
                fresh = 0
                continue
            if not (lng if side > 0 else sht)[j - 1]:  # both lines have just been taken away (08:53, 09:40; the day's first candle against the last one of the day before; A)
                fresh = side
            col = side * (c[j] - o[j]) > 0             # a green (red) candle
            pin = bool((_hammer if side > 0 else _star)(o[j], h[j], l[j], c[j]))    # a rejection candle: a pin bar / inverted hammer (10:14, 11:40; A: the plan's shapes)
            at = _touches(h[j], l[j], _tch09_line(l3, l2, j, side), side)     # price is back at the nearer line: within 0.05% (10:10, 11:23; A)
            if (fresh == side and col) or (at and (col or pin)):    # the first coloured candle beyond both lines (08:53, 09:57), or one that comes back to the line and closes on the trend's side
                pend = (side, h[j], l[j], 0, 0) if side > 0 else (side, l[j], h[j], 0, 0)    # the newest signal candle counts (A)
                fresh = 0


def _tch09_line(l3, l2, j, side):
    return max(l3[j], l2[j]) if side > 0 else min(l3[j], l2[j])


tch09, tch09_x = _place2("TCH-09")


# ── TCH-10 Trader Chitra: 5-minute Supertrend (10, 3) on NIFTY, the first green (red) candle beyond the line, or one back at it, the first print beyond its high (low) buys, stop its other end, 1:2 ──
META_TCH10 = dict(sid="TCH-10", name="5-minute Supertrend (ATR 10, factor 3) on NIFTY: the first green (red) candle beyond the line, or one back at it, the first print above its high (below its low) buys the ATM call (put); stop its other end; 1:2",
                  chan="Trader Chitra", video="pq_u-YnzUD0", tfs=(1,), limits="L3", origin="completed")

TCH10_WAIT = 3                          # a signal is dropped after 3 candles without a break (A)


def _tch10_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (00:03:21); two earlier sessions warm the line up (A)
    line, dirn = I.supertrend(b, 10, 3.0)              # default settings, ATR length 10, factor 3 (00:03:42)
    bars = _closed_today(b)
    if not bars or int(b.off[bars[0][0]]) != 0 or bars[0][0] < 1 or int(b.off[bars[0][0] - 1]) >= 0:
        return                                         # no earlier session to warm the line up: no trade
    ist = _ist_min(day)
    pend = None                                        # (side, high, low, candles since the signal)
    fresh = False                                      # the line has changed sides and no signal candle has come yet
    ptr, trades, busy, last = 0, 0, -1, None
    for i in range(bars[0][1] + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            return
        s = float(day.spot[i])
        if pend is not None and np.isfinite(s):
            side, hi, lo, _k = pend
            lvl, stop = (hi, lo) if side > 0 else (lo, hi)
            if side * (s - lvl) > 0:                   # the first print above the high (below the low) (04:59, 06:16)
                pend = None                            # used once, also when a position hides it (A)
                if i > busy:
                    risk = side * (s - stop)           # stop: the candle's other end (05:51)
                    if risk > 0:
                        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
                            continue                   # the desk cannot buy back a contract in the minute its sale fills
                        tgt = s + side * 2 * risk      # 1:2 on NIFTY from the entry print (A: he gives no number, 06:20)
                        i_out = _spot_exit(day, i, side, stop, tgt)   # a print at the stop or the target sells; else the desk's 15:14 (A)
                        k = _atm_leg(ctx_, picks, "TCH-10", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
                        if k is not None:
                            trades += 1
                            busy, last = (i_out if i_out is not None else len(day.t)), k
        while ptr < len(bars) and bars[ptr][1] <= i:   # candles closed by this print are used from the next print on
            j = bars[ptr][0]
            ptr += 1
            if int(ist[bars[ptr - 1][1]]) >= B2_LAST_ENTRY:
                return
            if pend is not None:
                if dirn[j] != pend[0] or pend[3] + 1 >= TCH10_WAIT:   # a candle closes on the other side of the line, or 3 candles pass (A)
                    pend = None
                else:
                    pend = (pend[0], pend[1], pend[2], pend[3] + 1)
            side = int(dirn[j])
            if dirn[j] != dirn[j - 1]:                 # the line changed sides (04:24, 05:43)
                fresh = True
            o_, h_, l_, c_ = (float(x[j]) for x in (b.o, b.h, b.l, b.c))
            col = side * (c_ - o_) > 0                 # a green candle above the line, a red one below it
            pin = bool((_hammer if side > 0 else _star)(o_, h_, l_, c_))    # a pin bar at the line (04:24, 06:55; A: the plan's shapes)
            at = _touches(h_, l_, float(line[j]), side)    # price is back at the line: within 0.05% (06:40, 06:55; A)
            if (fresh and col) or (at and (col or pin)):   # the first coloured candle after the flip, or one that comes back to the line and closes on the trend's side
                pend = (side, h_, l_, 0)               # the newest signal candle counts (A)
                fresh = False


tch10, tch10_x = _place2("TCH-10")


# ── TFT-01 Turf For Trading: 15-minute opening-range fake-out on NIFTY 5 minutes - a sweep of the range high (low) that closes back, then the first print back at the 50% of the reversal's fair value gap buys the ATM put (call); stop the sweep extreme, target the nearest liquidity ──
META_TFT01 = dict(sid="TFT-01", name="15-minute opening-range fake-out on NIFTY 5 minutes: a sweep of the 09:15 range high (low) that closes back, then the first print back at the 50% of the reversal's fair value gap buys the ATM put (call); stop the sweep extreme, target the nearest liquidity (at least 1R)",
                  chan="Turf For Trading ", video="LT1BEYjqr0c", tfs=(1,), limits="L3", origin="completed")

TFT01_GAP_WAIT = 6                      # the gap's third candle closes within 6 candles after the sweep candle (A)
TFT01_NOON = T(12, 0)                   # a setup with no touch by 12:00 is cancelled (A)


def _tft01_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    b = _series(days, di, 5, n_prev=0)                 # the 5-minute chart (29:51)
    bars = _closed_today(b)
    ist = _ist_min(day)
    if prev is None or not len(day.t) or int(ist[0]) != T(9, 15) or len(bars) < 3 or int(b.start[bars[0][0]]) != T(9, 15):
        return
    rg = [j for j, _d in bars[:3]]                     # the first 15-minute candle = the 09:15, 09:20, 09:25 candles (29:42)
    rh = max(float(b.h[j]) for j in rg)
    rl = min(float(b.l[j]) for j in rg)
    lvl = {-1: rh, 1: rl}                              # side -1: the range high is swept, a put follows; side +1: the range low, a call
    st = {-1: {"ph": "watch"}, 1: {"ph": "watch"}}     # per side: watch -> gap -> pend -> dead (one setup a side a day; A)
    n, sp = 2, float("nan")                            # n: the newest candle known to the prints being tested (the three range candles closed by 09:29)
    trades, busy, last = 0, -1, None
    for i in range(len(day.t)):
        if trades >= 3 or int(ist[i]) >= B2_LAST_ENTRY:    # entries to 15:00, 3 trades a day (A)
            break
        s = float(day.spot[i])
        if np.isfinite(s) and n >= 2 and int(ist[i]) >= T(9, 30):
            for side in (-1, 1):
                z = st[side]
                if z["ph"] != "pend":
                    continue
                m, stop = z["m"], z["stop"]
                if side * (s - stop) <= 0 or int(ist[i]) >= TFT01_NOON:    # a print at or beyond the sweep extreme first, or 12:00 passed: cancelled (A)
                    z["ph"] = "dead"
                    continue
                if side * (m - s) < 0:                 # NIFTY has not yet come back to the midpoint (put: below it; call: above it)
                    continue
                if -side * (s - m) > m * TOL:          # first print back at it; more than 0.05% through it has failed (A)
                    z["ph"] = "dead"
                    continue
                z["ph"] = "dead"                       # touched: used whether or not it is taken (A)
                cp = "C" if side > 0 else "P"
                if i <= busy or (last is not None and i == busy + 1 and _key(day, _atm(day, i), cp) == last):
                    continue                           # one position at a time; the desk cannot buy back a contract in the minute its sale fills
                risk = side * (s - stop)               # the stop is the sweep extreme (30:34)
                if not risk > 0:
                    continue
                hs, ls = _zone_levels(days, di, 15, i)     # the plan's liquidity levels: previous day's extreme, the opposite end of the range, the 15-minute fractals (23:49; A)
                cand = ([prev[1], rl] + ls) if side < 0 else ([prev[0], rh] + hs)
                cand = [x for x in cand if side * (x - s) >= risk]     # beyond the entry in the trade's direction, at least 1R away (29:31; A)
                tgt = (max(cand) if side < 0 else min(cand)) if cand else s + side * 2 * risk    # the nearest one; none: 1:2 (A)
                i_out = _spot_exit(day, i, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
                k = _atm_leg(ctx_, picks, "TFT-01", day, i, side, i_out, risk)    # the current weekly ATM put / call (A)
                if k is None:
                    continue
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
        if np.isfinite(s):
            sp = s
        while n + 1 < len(bars) and bars[n + 1][1] <= i:   # a candle has closed on this print: known from the next print on
            n += 1
            j, d = bars[n]
            if int(b.start[j]) < T(9, 30):
                continue
            for side in (-1, 1):
                z = st[side]
                L = lvl[side]
                if z["ph"] == "watch" and _swept(b, j, L, side):    # a candle that trades beyond the range and closes back inside, or a close beyond given back within 3 candles (20:12; A)
                    q = j                              # the run of candles that traded beyond the level, ending at the newest of them
                    while q >= 0 and not (int(b.start[q]) >= T(9, 30) and side * (float(b.l[q] if side > 0 else b.h[q]) - L) < 0):
                        q -= 1
                    f = q
                    while f - 1 >= 0 and int(b.start[f - 1]) >= T(9, 30) and side * (float(b.l[f - 1] if side > 0 else b.h[f - 1]) - L) < 0:
                        f -= 1
                    ext = [float(b.l[x] if side > 0 else b.h[x]) for x in range(max(f, 0), j + 1)]
                    z.update(ph="gap", f=f, S=n, stop=min(ext) if side > 0 else max(ext))    # the sweep extreme (30:34)
                if z["ph"] == "gap":
                    if n > z["S"] + TFT01_GAP_WAIT:
                        z["ph"] = "dead"
                    elif j - 2 >= z["f"] >= 0:
                        g = _fvg(b, j, side)           # the reversal's fair value gap: bearish after a high sweep (c3 high under c1 low), bullish after a low sweep (30:25; A)
                        if g is not None:
                            z.update(ph="pend", m=(g[0] + g[1]) / 2.0)    # its 50% (30:25)


tft01, tft01_x = _place2("TFT-01")


# ── TFT-02 Turf For Trading: 09:15 15-minute range break on 5 minutes, then the first print back at the 50% of the continuation's fair value gap; swing stop, nearest liquidity ──
META_TFT02 = dict(sid="TFT-02", name="15-minute opening-range breakout with imbalance on NIFTY 5 minutes: after a 5-minute close beyond the 09:15 range, the first print back at the 50% of the continuation's fair value gap buys the ATM call (put); swing stop, target the nearest liquidity",
                  chan="Turf For Trading ", video="LT1BEYjqr0c", tfs=(1,), limits="L3", origin="completed")

TFT02_MAXC3 = 6                                # the gap's third candle closes within 6 candles after the break candle (A)
TFT02_CANCEL = 12 * 60                         # no touch by 12:00: the setup is cancelled (A)


def _tft02_levels(days, di, day, i, rh, rl):
    """The plan's liquidity levels known at snapshot i: the previous day's high and low, the 09:15 range's high and low,
    the two newest confirmed 15-minute fractal highs and lows (A)."""
    lv = [rh, rl]
    pr = _prev_hlc(days, di)
    if pr is not None:
        lv += [float(pr[0]), float(pr[1])]
    hi, lo = _zone_levels(days, di, 15, i)
    return lv + [float(x) for x in hi] + [float(x) for x in lo]


def _tft02_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    rg = _orb(day, 15)                                  # the 15-minute candle of 09:15 (00:29:42)
    if rg is None or not len(day.t):
        return
    rh, rl, d_rg = rg
    b = _series(days, di, 5, n_prev=1)                  # the 5-minute chart (00:29:51)
    bars = _closed_today(b)
    nb = 0
    S = {1: None, -1: None}                             # per side: None (no break yet), a dict (break / gap state), False (cancelled or used)
    trades, busy, last, sp = 0, -1, None, None
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY:                # entries to 15:00 (A)
            break
        s = float(day.spot[i])
        # 1) this print against the gap midpoints known BEFORE it
        if np.isfinite(s):
            for side in (1, -1):
                st = S[side]
                if not st or st.get("M") is None:
                    continue
                if int(ist[i]) >= TFT02_CANCEL:         # 12:00 passes with no touch: cancelled (A)
                    S[side] = False
                    continue
                M = st["M"]
                if sp is not None and side * (sp - M) > 0 and side * (s - M) <= 0:   # the first print back at the midpoint (00:30:13 / 23:38): down to it after a break up
                    S[side] = False                     # the setup is used or failed from here on (A)
                    if side * (M - s) > TOL * M:        # more than 0.05% through it: it has failed (A)
                        continue
                    if trades >= 3 or i <= busy or nb == 0:    # at most 3 trades, one position at a time (A)
                        continue
                    jl = bars[nb - 1][0]
                    stop = _swing_stop(b, jl, side, s)  # the nearest pullback = the plan's swing stop (23:38; A)
                    risk = side * (s - stop)
                    if not (np.isfinite(stop) and risk > 0):
                        continue                        # a print at or through the stop level cancels it (A)
                    cand = [side * (L - s) for L in _tft02_levels(days, di, day, i, rh, rl) if side * (L - s) >= risk]
                    tgt = s + side * (min(cand) if cand else 2.0 * risk)   # the nearest liquidity at least 1R away; none: 1:2 (23:49; A)
                    if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
                        continue                        # the desk cannot buy back a contract in the minute its sale fills
                    i_out = _spot_exit(day, i, side, stop, tgt)
                    k = _atm_leg(ctx_, picks, "TFT-02", day, i, side, i_out, risk)
                    if k is None:
                        continue
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k
        if np.isfinite(s):
            sp = s
        # 2) take in the candles that close at this snapshot
        while nb < len(bars) and bars[nb][1] <= i:
            j, d = bars[nb]
            n = nb
            nb += 1
            if int(b.start[j]) < T(9, 30) or d < d_rg:  # nothing before 09:30 (A)
                continue
            c = float(b.c[j])
            for side in (1, -1):
                st = S[side]
                lvl = rh if side > 0 else rl
                if st is False:
                    continue
                if st is None:
                    if side * (c - lvl) > 0:            # a 5-minute close beyond the range = the break (A: 'breaks'); no entry on it (22:06)
                        S[side] = dict(n0=n, M=None)
                    continue
                if st["M"] is not None:
                    if side * (c - lvl) <= 0:           # a close back inside the range before the touch: cancelled (A)
                        S[side] = False
                    continue
                if side * (c - lvl) <= 0:
                    S[side] = False
                    continue
                if n - st["n0"] > TFT02_MAXC3:          # no gap within 6 candles of the break (A)
                    S[side] = False
                    continue
                if n - st["n0"] >= 2 and j - 2 >= bars[st["n0"]][0] and int(b.start[j]) - int(b.start[j - 2]) == 10:
                    g = _fvg(b, j, side)                # the first fair value gap of the continuation, c1 at or after the break candle (23:38; A)
                    if g is not None:
                        st["M"] = (g[0] + g[1]) / 2.0   # its 50 percent (23:38)


tft02, tft02_x = _place2("TFT-02")


# ── TIN-01 Trader Insights: 15-minute Bollinger (20, 1.5) alert candle on NIFTY, the first print beyond its high (low) buys, stop the lowest (highest) alert extreme, max 75 points, target 4 times ──
META_TIN01 = dict(sid="TIN-01", name="15-minute Bollinger Band (20, 1.5) alert candle on NIFTY: a candle completely below the lower band, then a print above its high buys the call (above the upper band, below its low the put); stop the lowest alert low, max 75 points; target 4 times",
                  chan="Trader Insights", video="lTYc55ZnEWQ", tfs=(1,), limits="L3", origin="completed")

TIN01_MAXSTOP = 75.0                    # a stop of more than 75 NIFTY points: no entry (03:54)


def _tin01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=1)                # NIFTY 15 minutes (02:22); the previous session warms the band up
    if int((b.off < 0).sum()) < 20:
        return
    _mid, up, lo = I.bollinger(np.asarray(b.c, float), 20, 1.5)    # Bollinger length 20, deviation 1.5 (02:36)
    bars = _closed_today(b)
    if not bars:
        return
    ist = _ist_min(day)
    pend = None                                        # (side, the latest alert candle's trigger, the chain's extreme)
    ptr, trades, busy, last = 0, 0, -1, None
    for i in range(bars[0][1] + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # to 15:00, 3 trades a day (A)
            return
        s = float(day.spot[i])
        if pend is not None and np.isfinite(s):
            side, trig, ext = pend
            if side * (s - trig) > 0:                  # the first print above the alert candle's high (below its low), inside the next candle (05:26; A)
                pend = None                            # the signal is used, also when a position hides it (A)
                if i > busy:
                    risk = side * (s - ext)            # stop: the lowest low of all the alert candles (03:51)
                    if 0 < risk <= TIN01_MAXSTOP:      # at most 75 points, else no entry (03:54)
                        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
                            continue                   # the desk cannot buy back a contract in the minute its sale fills
                        tgt = s + side * 4 * risk      # target four times the stop distance, from the entry print (04:12; A)
                        i_out = _spot_exit(day, i, side, ext, tgt)    # a print at the stop or the target sells; else the desk's 15:14 (A)
                        k = _atm_leg(ctx_, picks, "TIN-01", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
                        if k is not None:
                            trades += 1
                            busy, last = (i_out if i_out is not None else len(day.t)), k
        while ptr < len(bars) and bars[ptr][1] <= i:   # a candle that has closed by this print is known from the next print on
            j = bars[ptr][0]
            ptr += 1
            if int(ist[bars[ptr - 1][1]]) >= B2_LAST_ENTRY:
                return
            if not (np.isfinite(lo[j]) and np.isfinite(up[j])):
                pend = None
                continue
            a_up, a_dn = float(b.l[j]) > float(up[j]), float(b.h[j]) < float(lo[j])   # completely above the upper band / below the lower band (04:19)
            if pend is not None and not (a_up if pend[0] > 0 else a_dn):    # the next candle did not break it: it is the new alert candle (04:52), the chain's extreme kept (03:51)
                pend = (pend[0], float(b.h[j] if pend[0] > 0 else b.l[j]),
                        min(pend[2], float(b.l[j])) if pend[0] > 0 else max(pend[2], float(b.h[j])))
                continue                               # (a candle completely outside the OTHER band starts a chain of its own; A)
            if a_dn:
                pend = (1, float(b.h[j]), float(b.l[j]))
            elif a_up:
                pend = (-1, float(b.l[j]), float(b.h[j]))


tin01, tin01_x = _place2("TIN-01")


# ── TLE-01 Trading Learner: the first 5-minute candle's range, a later candle with 60% of its body beyond it, the print through its far end, stop 5 points beyond its other end, 1:1, out when price comes back inside and follows through ──
META_TLE01 = dict(sid="TLE-01", name="First 5-minute candle's range: a later 5-minute candle with at least 60% of its body beyond it, the break of its far end buys the ATM call (put); stop its other end + 5 points; 1:1; out when a "
                  "candle closes back inside and the next one follows through", chan="Trading Learner", video="3CNS-aJDUgA", tfs=(1,), limits="L3", origin="completed")

TLE01_BODY = 0.6                         # at least 60% of the body beyond the first candle's range (03:20)
TLE01_BUF = 5.0                          # the stop's buffer, "5 to 10 points": the first value (10:28; A)
TLE01_FROM = T(9, 30)                    # no trade before 9:30 (06:42)


def _tle01_out(day, b, bars, n, i, side, stop, tgt, edge):
    """The exit of a trade entered on print i (n = the last candle closed by then): a NIFTY print at the stop or at 1:1; or his own
    way out: a 5-minute candle closing back inside the first candle's range and the next one following through, i.e. closing
    further the same way (09:49-10:08; A), sold at that second close."""
    x = _spot_exit(day, i, side, stop, tgt)
    for m in range(n + 2, len(bars)):                  # both candles close after the entry
        (jp, dp), (j, d) = bars[m - 1], bars[m]
        if x is not None and d >= x:
            break
        if dp > i and side * (float(b.c[jp]) - edge) < 0 and side * (float(b.c[j]) - float(b.c[jp])) < 0:
            return d
    return x


def _tle01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=0)                 # today's 5-minute candles (01:47)
    bars, ist = _closed_today(b), _ist_min(day)
    if len(bars) < 2 or int(ist[0]) != T(9, 15):
        return
    H1, L1 = float(b.h[bars[0][0]]), float(b.l[bars[0][0]])   # the first candle's high and low, marked (01:47)
    mark, n = None, -1                                 # mark: (side, level, stop) of the newest qualifying candle not yet broken
    trades, busy, last = 0, -1, None
    for i in range(bars[0][1], len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # until 15:00, 3 trades a day (A)
            break
        s = float(day.spot[i])
        if mark is not None and np.isfinite(s) and mark[0] * (s - mark[1]) > 0:
            side, _lvl, stop = mark                    # the first print beyond the qualifying candle's far end, no close awaited (07:54, 11:12)
            mark = None                                # a mark is used up by its first break, also while a trade hides it (A)
            if i > busy and int(ist[i]) >= TLE01_FROM and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last):
                risk = side * (s - stop)               # the stop beyond the candle's other end, plus 5 points (10:28; A)
                i_out = _tle01_out(day, b, bars, n, i, side, stop, s + side * risk, H1 if side > 0 else L1)   # 1:1 (11:30), the stop or the failed break; else the desk's 15:14 (A)
                k = _atm_leg(ctx_, picks, "TLE-01", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
                if k is not None:
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k
        while n + 1 < len(bars) and bars[n + 1][1] <= i:   # the candles closing at this minute
            n += 1
            j = bars[n][0]
            if n == 0:
                continue
            o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
            body = abs(c - o)
            if c > H1 and body > 0 and c - max(o, H1) >= TLE01_BODY * body:        # 60% of the body above the first candle's high (03:20)
                mark = (1, h, l - TLE01_BUF)
            elif c < L1 and body > 0 and min(o, L1) - c >= TLE01_BODY * body:      # 60% of the body below its low (07:49)
                mark = (-1, l, h + TLE01_BUF)


tle01, tle01_x = _place2("TLE-01")


# ── TLE-02 Trading Learner: the first 30-minute candle's wick zones (+-0.09%); a later 30-minute candle closing outside buys the ATM call (put) at its close; stop the candle's other end, 1:2 ──
META_TLE02 = dict(sid="TLE-02", name="30-minute IB zone on NIFTY: the first 30-minute candle's wicks become zones (wick +-0.09%); a later 30-minute candle whose body closes outside the zone buys the ATM call (put) at its close; stop the candle's other end, target 2R",
                  chan="Trading Learner", video="aKgZ5xkL88g", tfs=(1,), limits="L3", origin="completed")

TLE02_BUF = 0.0009                     # the zone's buffer: 0.09% of the price (09:30; A: read as percent)
TLE02_WICK = 0.10                      # a side "has a wick" when the wick is over 10% of the range; a body at most 10% of the range = a tiny-body day (A: plan's limits)


def _tle02_edges(day, price):
    """The IB zone's outer edges (U, Lo) from the first 30-minute candle, or None (no candle, a tiny body, no range)."""
    o, h, l, c, dec, st = _ibars(day, 30)
    if not len(c) or int(st[0]) != T(9, 15) or int(dec[0]) < 0:
        return None
    io, ic, ih, il = float(o[0]), float(c[0]), float(h[0]), float(l[0])
    ir = ih - il
    if not ir > 0 or abs(ic - io) <= TLE02_WICK * ir:      # a very small body: that day may be avoided (08:56; A)
        return None
    up = ih + TLE02_BUF * price if ih - max(io, ic) > TLE02_WICK * ir else ih       # a wick: its zone; none: a single line (02:40, 02:46, 09:30)
    lo = il - TLE02_BUF * price if min(io, ic) - il > TLE02_WICK * ir else il
    return up, lo


def _tle02_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    b = _series(days, di, 30, n_prev=0)                # NIFTY's 30-minute candles of today (00:48, 07:11, 10:18)
    bars = _closed_today(b)
    if len(bars) < 2 or not len(day.t) or int(ist[0]) != T(9, 15):
        return
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        if int(b.start[j]) < T(9, 45) or n == 0:       # nothing before 09:45: the zone exists only after the first 30 minutes (A)
            continue
        c = float(b.c[j])
        e = _tle02_edges(day, c)                       # 0.09% of the price at the decision minute (A)
        if e is None:
            return
        up, lo = e
        pc = float(b.c[bars[n - 1][0]])
        side = 0
        if c > up and not pc > up:                     # the body closes above the zone's top: a fresh closing outside, the one before was not (08:32; A)
            side = 1
        elif c < lo and not pc < lo:                   # closes below the zone's bottom: a put (08:32, 10:38)
            side = -1
        if side == 0 or d <= busy:                     # one position at a time (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        stop = float(b.l[j]) if side > 0 else float(b.h[j])    # the signal candle's other end (A: plan's default)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        i_out = _spot_exit(day, d, side, stop, c + side * 2.0 * risk)   # a print at the stop, or twice the risk away (A: 1:2); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "TLE-02", day, d, side, i_out, risk)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


tle02, tle02_x = _place2("TLE-02")


# ── TLE-03 Trading Learner: the first 30-minute candle's wick zones (+-0.09%); a later 30-minute candle poking through the zone and closing back buys the ATM call (put) at its close; stop the candle's other end, 1:2 ──
META_TLE03 = dict(sid="TLE-03", name="30-minute IB zone rejection on NIFTY: a later 30-minute candle that pokes through the first 30-minute candle's wick zone (+-0.09%) and closes back buys the ATM call (put) at its close; stop the candle's other end, target 2R",
                  chan="Trading Learner", video="aKgZ5xkL88g", tfs=(1,), limits="L3", origin="completed")

TLE03_BUF = 0.0009                     # the zone's buffer: 0.09% of the price (09:30; A: read as percent)
TLE03_WICK = 0.10                      # a side "has a wick" when the wick is over 10% of the range; a body at most 10% of the range = a tiny-body day (A: plan's limits)


def _tle03_edges(day, price):
    """The IB zone's outer edges (U, Lo) from the first 30-minute candle, or None (no candle, a tiny body, no range)."""
    o, h, l, c, dec, st = _ibars(day, 30)
    if not len(c) or int(st[0]) != T(9, 15) or int(dec[0]) < 0:
        return None
    io, ic, ih, il = float(o[0]), float(c[0]), float(h[0]), float(l[0])
    ir = ih - il
    if not ir > 0 or abs(ic - io) <= TLE03_WICK * ir:      # a very small body: that day may be avoided (08:56; A)
        return None
    up = ih + TLE03_BUF * price if ih - max(io, ic) > TLE03_WICK * ir else ih       # a wick: its zone; none: a single line (02:40, 02:46, 09:30)
    lo = il - TLE03_BUF * price if min(io, ic) - il > TLE03_WICK * ir else il
    return up, lo


def _tle03_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    b = _series(days, di, 30, n_prev=0)                # NIFTY's 30-minute candles of today (00:48, 06:02, 07:11)
    bars = _closed_today(b)
    if len(bars) < 2 or not len(day.t) or int(ist[0]) != T(9, 15):
        return
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        if int(b.start[j]) < T(9, 45) or n == 0:       # nothing before 09:45: the zone exists only after the first 30 minutes (A)
            continue
        c = float(b.c[j])
        e = _tle03_edges(day, c)                       # 0.09% of the price at the decision minute (A)
        if e is None:
            return
        up, lo = e
        side = 0
        if float(b.l[j]) < lo and c > lo:              # the candle pokes under the zone's bottom edge and closes back above it: a failed attempt, buy the call (06:02, 04:48; A)
            side = 1
        elif float(b.h[j]) > up and c < up:            # pokes over the zone's top edge and closes back below it: the put (mirror; A)
            side = -1
        if side == 0 or d <= busy:                     # one position at a time (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        stop = float(b.l[j]) if side > 0 else float(b.h[j])    # the signal candle's other end (A: plan's default)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        i_out = _spot_exit(day, d, side, stop, c + side * 2.0 * risk)   # a print at the stop, or twice the risk away (A: 1:2); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "TLE-03", day, d, side, i_out, risk)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


tle03, tle03_x = _place2("TLE-03")


# ── TLE-04 Trading Learner: the first 30-minute candle's wick zones; after a 30-minute close outside, the candle that comes back to that candle's low (high) and turns away again buys the ATM put (call); stop its other end, 1:2 ──
META_TLE04 = dict(sid="TLE-04", name="30-minute IB zone retest on NIFTY: after a 30-minute candle closes outside the first 30-minute candle's wick zone, a later one that touches that candle's low (high) again and closes back outside "
                  "buys the ATM put (call); stop its other end, 1:2", chan="Trading Learner", video="aKgZ5xkL88g", tfs=(1,), limits="L3", origin="completed")

TLE04_BUF = 0.0009                     # the zone's buffer: 0.09% of the price (09:30; A: read as percent)
TLE04_WICK = 0.10                      # a side "has a wick" when the wick is over 10% of the range; a body at most 10% of the range = a tiny-body day (A: plan's limits)


def _tle04_edges(day, price):
    """The IB zone's outer edges (U, Lo) and the first 30-minute candle's high and low, or None (no candle, a tiny body, no range)."""
    o, h, l, c, dec, st = _ibars(day, 30)
    if not len(c) or int(st[0]) != T(9, 15) or int(dec[0]) < 0:
        return None
    io, ic, ih, il = float(o[0]), float(c[0]), float(h[0]), float(l[0])
    ir = ih - il
    if not ir > 0 or abs(ic - io) <= TLE04_WICK * ir:      # a very small body: that day may be avoided (08:56; A)
        return None
    up = ih + TLE04_BUF * price if ih - max(io, ic) > TLE04_WICK * ir else ih       # a wick: its zone; none: a single line (02:40, 02:46, 09:30)
    lo = il - TLE04_BUF * price if min(io, ic) - il > TLE04_WICK * ir else il
    return up, lo, ih, il


def _tle04_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    b = _series(days, di, 30, n_prev=0)                # NIFTY's 30-minute candles of today (00:48, 10:18)
    bars = _closed_today(b)
    if len(bars) < 3 or not len(day.t) or int(ist[0]) != T(9, 15):
        return
    out = {1: False, -1: False}                        # a 30-minute candle has closed outside on this side, its retest still awaited
    trades, busy, last = 0, -1, None
    for j, d in bars[1:]:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        c = float(b.c[j])
        e = _tle04_edges(day, c)                       # 0.09% of the price at the decision minute (A)
        if e is None:
            return
        up, lo, ih, il = e
        for side in (1, -1):
            edge, lvl = (up, ih) if side > 0 else (lo, il)     # the zone's outer edge; its middle = the first candle's high / low (10:10, 11:06)
            if not out[side]:
                out[side] = side * (c - edge) > 0      # the body closes outside the zone (10:31)
                continue
            if side * (c - lvl) <= 0:                  # a close back through the level: the break has failed (A)
                out[side] = False
                continue
            if not _touches(float(b.h[j]), float(b.l[j]), lvl, side):  # back to the level and away from it again (04:48, 11:00)
                continue
            if d <= busy:                              # one position at a time (A)
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            stop = float(b.l[j]) if side > 0 else float(b.h[j])    # the retest candle's other end (A: the plan's default)
            risk = side * (c - stop)
            if not risk > 0:
                continue
            i_out = _spot_exit(day, d, side, stop, c + side * 2.0 * risk)   # a print at the stop, or twice the risk away (A: 1:2); else the desk's 15:14
            k = _atm_leg(ctx_, picks, "TLE-04", day, d, side, i_out, risk)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


tle04, tle04_x = _place2("TLE-04")


# ── TLE-05 Trading Learner: a failed poke over the first 5-minute candle's high (under its low), the first red (green) candle closing back inside buys the ATM put (call), stop 5 points beyond the poke, 1:1 ──
META_TLE05 = dict(sid="TLE-05", name="Failed first attempt at the first 5-minute candle: after NIFTY pokes over its high without a real breakout candle, the first red candle closing back inside buys the ATM put (mirror: the call); "
                  "stop 5 points beyond the poke; 1:1; from 9:30", chan="Trading Learner", video="3CNS-aJDUgA", tfs=(1,), limits="L3", origin="completed")

TLE05_BODY = 0.6                         # 60% of the body beyond the range = a real breakout, not a poke (03:20)
TLE05_BUF = 5.0                          # the stop's buffer, "5 to 10 points": the first value (10:28; A)
TLE05_FROM = T(9, 30)                    # no trade before 9:30 (06:42)


def _tle05_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=0)                 # today's 5-minute candles (01:47)
    bars, ist = _closed_today(b), _ist_min(day)
    if len(bars) < 2 or int(ist[0]) != T(9, 15):
        return
    H1, L1 = float(b.h[bars[0][0]]), float(b.l[bars[0][0]])   # the first candle's high and low, marked (01:47)
    ext = {-1: None, 1: None}                          # put: the highest high since NIFTY first traded over H1; call: the lowest low under L1
    trades, busy, last = 0, -1, None
    for j, d in bars[1:]:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # until 15:00, 3 trades a day (A)
            break
        o, h, l, c = float(b.o[j]), float(b.h[j]), float(b.l[j]), float(b.c[j])
        body = abs(c - o)
        for side in (-1, 1):
            lvl, x = (H1, h) if side < 0 else (L1, l)
            if side * (x - lvl) < 0:                   # the candle pokes beyond the range (05:20)
                ext[side] = x if ext[side] is None else (max(ext[side], x) if side < 0 else min(ext[side], x))
            if ext[side] is None:
                continue
            past = (c - max(o, lvl)) if side < 0 else (min(o, lvl) - c)
            if body > 0 and past >= TLE05_BODY * body:     # 60% of the body outside: a real breakout, no trap (03:20; A)
                ext[side] = None
                continue
            if not L1 <= c <= H1 or not side * (c - o) > 0 or int(b.start[j]) + 5 < TLE05_FROM:    # a red (green) candle that has come back inside (06:07), from 9:30 (06:42)
                continue
            stop, ext[side] = ext[side] - side * TLE05_BUF, None   # beyond the poke, plus 5 points (10:28; A); one trade a poke (A)
            if d <= busy:                              # one position at a time (A)
                continue
            risk = side * (c - stop)
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop, c + side * risk)    # 1:1 (06:19); else the desk's 15:14 (A)
            k = _atm_leg(ctx_, picks, "TLE-05", day, d, side, i_out, risk)     # the current weekly ATM put / call (A)
            if k is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k


tle05, tle05_x = _place2("TLE-05")


# ── TRI-03 Trader Insights: RSI (14, bands 70 / 40) on NIFTY 5 minutes, the print through the support candle's high (low) buys, stop its other end clamped 10-25 points, out as soon as the live RSI is at 40 (70) ──
META_TRI03 = dict(sid="TRI-03", name="RSI (14, bands 70 / 40) on NIFTY 5 minutes: after RSI is above 70 the support (dip) candle's high break buys the ATM call; stop its low (10-25 points); out when the RSI hits 40; put mirrored",
                  chan="Trader Insights", video="23XAmTLKxQI", tfs=(1,), limits="L3", origin="completed")

TRI03_UP, TRI03_DN = 70.0, 40.0         # the RSI bands (02:36)
TRI03_MIN, TRI03_MAX = 10.0, 25.0       # NIFTY stop limits (11:51)


def _tri03_avgs(c, n: int = 14):
    """The RSI's running averages (gains, losses) after each candle, the ones I.rsi(c, n) is made of."""
    d = np.diff(c, prepend=c[0])
    ru, rd = np.empty(len(c)), np.empty(len(c))
    su = sd = 0.0
    for q in range(len(c)):
        su = su * (1 - 1 / n) + max(d[q], 0.0) / n
        sd = sd * (1 - 1 / n) + max(-d[q], 0.0) / n
        ru[q], rd[q] = su, sd
    return ru, rd


def _tri03_live(ru, rd, c, s, n: int = 14):
    """The RSI as the chart shows it inside a candle: the averages of the last closed candle plus this print's move from its close."""
    u = ru * (1 - 1 / n) + max(s - c, 0.0) / n
    v = rd * (1 - 1 / n) + max(c - s, 0.0) / n
    return 100.0 if v == 0 else 100.0 - 100.0 / (1.0 + u / v)


def _tri03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (01:57); three earlier sessions warm the RSI up
    cl = np.asarray(b.c, float)
    rsi = I.rsi(cl, 14)                                # RSI 14 (02:36)
    ru, rd = _tri03_avgs(cl)
    bars = _closed_today(b)
    if not bars or int(b.off[bars[0][0]]) != 0 or bars[0][0] < 1:
        return
    ist = _ist_min(day)
    trig = {1: None, -1: None}                         # the latest support candle's (high, low) per side
    used = {1: False, -1: False}                       # an entry was taken in this stay beyond the band: no second one (05:50)
    ptr, trades, busy, last = 0, 0, -1, None
    for i in range(bars[0][1] + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            return
        s = float(day.spot[i])
        if np.isfinite(s):
            for side in (1, -1):
                t = trig[side]
                if t is None or used[side]:
                    continue
                lvl, far = (t[0], t[1]) if side > 0 else (t[1], t[0])
                if side * (s - lvl) > 0:               # the first print through the trigger candle's high (low), no closing needed (03:51)
                    used[side], trig[side] = True, None
                    if i > busy and trades < 3:        # (a break while a position is open uses the arming up; A)
                        d = min(max(side * (s - far), TRI03_MIN), TRI03_MAX)    # the trigger's other end (04:08), 10 to 25 points (11:51)
                        stop = s - side * d
                        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
                            continue                   # the desk cannot buy back a contract in the minute its sale fills
                        i_out = _spot_exit(day, i, side, stop)        # a print at the stop sells (A)
                        q = 0                          # the RSI exit: out as soon as the live RSI hits 40 (70 for a put) (03:33, 12:25, 09:43)
                        for m in range(i + 1, len(day.t) if i_out is None else i_out):
                            while q + 1 < len(bars) and bars[q + 1][1] < m:
                                q += 1                 # the last candle closed before this print
                            x = float(day.spot[m])
                            if np.isfinite(x):
                                live = _tri03_live(ru[bars[q][0]], rd[bars[q][0]], cl[bars[q][0]], x)
                                if live <= TRI03_DN if side > 0 else live >= TRI03_UP:
                                    i_out = m
                                    break
                        k = _atm_leg(ctx_, picks, "TRI-03", day, i, side, i_out, d)   # the current weekly ATM call / put (A)
                        if k is not None:
                            trades += 1
                            busy, last = (i_out if i_out is not None else len(day.t)), k
        while ptr < len(bars) and bars[ptr][1] <= i:   # a candle that has closed by this print is known from the next print on
            j = bars[ptr][0]
            ptr += 1
            r, rp = float(rsi[j]), float(rsi[j - 1])
            for side in (1, -1):
                inside = r > TRI03_UP if side > 0 else r < TRI03_DN
                if not inside:
                    trig[side], used[side] = None, False       # the RSI left the band: a new crossing is needed (05:50)
                elif not used[side] and (r < rp if side > 0 else r > rp):   # RSI still beyond the band but dipping (rising for a put): the support candle (03:11, 03:15)
                    trig[side] = (float(b.h[j]), float(b.l[j]))


tri03, tri03_x = _place2("TRI-03")


# ── TRI-05 Trader Insights: MACD (24, 34, 9) cross, then Stochastic (9, 20, 20) beyond 50 and RSI beyond 70 on NIFTY 5 minutes; the trigger candle's close buys, no stop, out when the MACD recrosses ──
META_TRI05 = dict(sid="TRI-05", name="MACD (24,34,9) cross with Stochastic (9,20,20) over (under) 50 and RSI over 70 (under 70) on NIFTY 5 minutes: the trigger candle's close buys the ATM call (put); no stop; out when the MACD recrosses",
                  chan="Trader Insights", video="n0Une28oiEw", tfs=(1,), limits="L3", origin="moved+completed")

TRI05_WARM = 150                        # at least 150 earlier 5-minute candles (two sessions) for the MACD / stochastic to settle (A)


def _tri05_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A: no timeframe stated); three earlier sessions warm the indicators
    if int((b.off < 0).sum()) < TRI05_WARM:
        return
    line, sg, hist = I.macd(np.asarray(b.c, float), 24, 34, 9)    # MACD fast 24, slow 34 (02:42), signal 9 (A: the default)
    K, _D = I.stochastic(b, 9, 20, 20)                 # Stochastic length 9, both smoothings 20 (03:03); %K read against 50 (03:15)
    rsi = I.rsi(np.asarray(b.c, float), 14)            # RSI 14 (A: default) against its 70 level (03:30)
    bars = _closed_today(b)
    ist = _ist_min(day)
    pend, trades, busy, last = 0, 0, -1, None          # pend: the side of the latest MACD cross whose trade is not taken yet
    for n, (j, d) in enumerate(bars):
        if j < 1:
            continue
        up, dn = hist[j] > 0, hist[j] < 0
        if up and not hist[j - 1] > 0:                 # the MACD line crosses above its signal line: a call set-up (05:06)
            pend = 1
        elif dn and not hist[j - 1] < 0:               # the MACD line crosses below its signal line: a put set-up (07:10)
            pend = -1
        if not pend or pend * hist[j] <= 0:            # recrossed before the conditions held: the cross is void (A)
            pend = 0
            continue
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            continue
        if int(b.start[j]) < T(9, 30) or d <= busy:    # not before the 09:35 close (A); one position at a time (A)
            continue
        side = pend
        # side +1: stochastic over 50 and RSI over 70; side -1: stochastic under 50 and RSI under 70 (05:06, 07:10, 08:12; A: literally)
        if not (side * (K[j] - 50.0) > 0 and (rsi[j] > 70.0 if side > 0 else rsi[j] < 70.0)):
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        c = float(b.c[j])
        ext = [float(b.l[q] if side > 0 else b.h[q]) for q, _dd in bars[max(0, n - 4):n + 1]]
        size = max(side * (c - (min(ext) if side > 0 else max(ext))), 1.0)   # sizing only: the last 5 candles' extreme; no stop is placed (04:38; A)
        i_out = next((dd for jj, dd in bars[n + 1:] if side * hist[jj] < 0), None)   # the MACD line back across its signal line (04:48)
        k = _atm_leg(ctx_, picks, "TRI-05", day, d, side, i_out, size)   # the current weekly ATM call / put (A); else the desk's 15:14 (A)
        if k is not None:
            trades += 1
            pend = 0                                   # one trade per cross (A)
            busy, last = (i_out if i_out is not None else len(day.t)), k


tri05, tri05_x = _place2("TRI-05")


# ── TRS-01 Trading With Rai Sahab: expiry day after 12:00, NIFTY touches a 5-minute fair value gap, then the first print through the last 5-bar swing high (low) buys the ATM call (put), stop the touch extreme, out at the day's earlier high (low) or the next gap ──
META_TRS01 = dict(sid="TRS-01", name="Expiry day after 12:00: NIFTY touches a 5-minute fair value gap, then the first print through the last 5-bar swing high (low) buys the ATM call (put); stop the touch extreme, out at the day's earlier high (low) or the next gap",
                  chan="Trading With Rai Sahab", video="K_I2bpPl4U8", tfs=(1,), limits="L3", origin="completed")


def _trs01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or str(day.exp[0]) != str(day.date):     # expiry day only (03:34; A: the current weekly expiry is today)
        return
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes of today (A); the gap and the swing are read on closed candles only
    bars = _closed_today(b)
    ist = _ist_min(day)
    if not bars:
        return
    gaps = []                                          # {side, lo, hi, st: 0 waiting for the touch / 1 touched, ext: the extreme print since the touch,
    #                                                    dead: no more entry from it, gone: a close went through it}
    n, trades, busy, last, prev = -1, 0, -1, None, float("nan")
    for i in range(len(day.t)):
        s = float(day.spot[i])
        if np.isfinite(s) and int(ist[i]) >= T(12, 0) and int(ist[i]) < B2_LAST_ENTRY and trades < 3:   # from 12:00 to 15:00 (03:34; A)
            for g in gaps:
                if g["dead"]:
                    continue
                sd = g["side"]
                if g["st"] == 0:
                    # call: a print down into the bullish gap, within 0.05% above its top (07:46; A); put: up into the bearish gap, within 0.05% under its bottom
                    if (s <= g["hi"] * (1 + TOL)) if sd > 0 else (s >= g["lo"] * (1 - TOL)):
                        g["st"], g["ext"] = 1, s
                    continue
                fr = next((v for q, v in _frac_list(b, bars[n][0], sd > 0) if int(b.off[q]) == 0), None)   # the last confirmed 5-bar swing high (low) of today (09:02; A)
                if fr is not None and np.isfinite(prev) and sd * (s - fr) > 0 and sd * (prev - fr) <= 0:   # the first print through it (09:02, 12:32)
                    g["dead"] = True                   # one touch, one entry (A)
                    stop = g["ext"]                    # the far end of the move since the touch: its lowest (highest) print (02:33; A)
                    risk = sd * (s - stop)
                    if i <= busy or not risk > 0 or trades >= 3:
                        continue
                    if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if sd > 0 else "P") == last:
                        continue                       # the desk cannot buy back a contract in the minute its sale fills
                    sp = np.asarray(day.spot[:i], float)
                    sp = sp[np.isfinite(sp)]
                    # out as soon as the next level is reached (10:46): the previous high, today's high (low) so far (09:13), or the near edge of
                    # the fair value gap on the way (10:07), whichever comes first; neither on the way: 1:2 (A)
                    cand = [float(sp.max() if sd > 0 else sp.min())] + [(z["lo"] if sd > 0 else z["hi"]) for z in gaps if z["side"] == -sd and not z["gone"]]
                    ok = [v for v in cand if sd * (v - s) > 0]
                    tgt = (min(ok) if sd > 0 else max(ok)) if ok else s + sd * 2 * risk
                    i_out = _spot_exit(day, i, sd, stop, tgt)
                    k = _atm_leg(ctx_, picks, "TRS-01", day, i, sd, i_out, risk)   # the current weekly ATM call / put (A)
                    if k is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
                    continue
                g["ext"] = min(g["ext"], s) if sd > 0 else max(g["ext"], s)
        if np.isfinite(s):
            prev = s
        while n + 1 < len(bars) and bars[n + 1][1] <= i:   # candles that have closed by this print are known from the next print on
            n += 1
            j = bars[n][0]
            c = float(b.c[j])
            for g in gaps:                             # a close beyond the gap's far side cancels it (A)
                if c < g["lo"] if g["side"] > 0 else c > g["hi"]:
                    g["dead"] = g["gone"] = True
            for sd in (1, -1):
                z = _fvg(b, j, sd) if j >= 2 and int(b.off[j - 2]) == 0 else None   # the standard three-candle gap, wicks (03:40; A)
                if z is not None:
                    gaps.append(dict(side=sd, lo=z[0], hi=z[1], st=0, ext=float("nan"), dead=False, gone=False))


trs01, trs01_x = _place2("TRS-01")


# ── TRT-01 Tamil Retail Trader: the 14:15-14:30 candle on NIFTY 15 minutes, small or sideways, the first print beyond its high / low, stop its other end, 1:2, out 15:14 ──
META_TRT01 = dict(sid="TRT-01", name="2:15 candle on NIFTY 15 minutes: when the 14:15-14:30 candle is small or sideways, the first print above its high buys the ATM call, below its low the ATM put; stop its other end, 1:2, out 15:14",
                  chan="TAMIL RETAIL TRADER", video="9FTI1wqZWe8", tfs=(1,), limits="L3", origin="completed")


def _trt01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=1)                # NIFTY 15 minutes (02:19); the previous session's candles only give the average range
    j = next((q for q in np.flatnonzero(b.off == 0) if int(b.start[q]) == T(14, 15)), None)    # only the 2:15 candle (02:19, 02:21)
    if j is None or int(b.dec[j]) < 0 or j < 10:
        return
    j = int(j)
    d = int(b.dec[j])
    H, L = float(b.h[j]), float(b.l[j])
    rg = np.asarray(b.h, float) - np.asarray(b.l, float)
    small = (H - L) < float(rg[j - 10:j].mean())       # small: a range under the average of the previous 10 candles (02:36; A)
    flat = bool(_doji(b.o[j], H, L, b.c[j]))           # or sideways with big wicks: a body of at most 10% of the range (02:48; A)
    if not (small or flat):                            # a normal bullish / bearish candle or a marubozu: no trade (04:04)
        return
    ist = _ist_min(day)
    for i in range(d + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY:               # entries until 15:00 (A)
            return
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        side = 1 if s > H else -1 if s < L else 0      # the first print above the high is the call, below the low the put; whichever breaks first (04:11, 04:21, 04:30; A: on the print)
        if not side:
            continue
        stop = L if side > 0 else H                    # stop: the same candle's other end (05:02)
        risk = side * (s - stop)
        if not risk > 0:
            return
        tgt = s + side * 2 * risk                      # target 1:2 on NIFTY, from the entry print (A)
        i_out = _spot_exit(day, i, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
        _atm_leg(ctx_, picks, "TRT-01", day, i, side, i_out, risk)    # the current weekly ATM call / put (A)
        return                                         # one trade a day (A)


trt01, trt01_x = _place2("TRT-01")


# ── TRT-02 TAMIL RETAIL TRADER: Bollinger (20, 2) reversal on NIFTY 5 minutes, a close outside the band then a higher second low closing inside it, the first print through that candle's high (low) buys, stop its other end, target the opposite band ──
META_TRT02 = dict(sid="TRT-02", name="Bollinger (20, 2) reversal on NIFTY 5 minutes: a close outside the lower band, then a higher second low closing inside it; the first print above that candle's high buys the ATM call; stop its low; target the upper band (mirror: put)",
                  chan="TAMIL RETAIL TRADER", video="5g6INAD_GOk", tfs=(1,), limits="L3", origin="completed")

TRT02_SPAN = 12                         # candle 2 at most 12 candles after candle 1 ("again a low forms" has no time; A)


def _trt02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (01:24); the previous session warms the band up
    if int((b.off < 0).sum()) < 20:
        return
    _mid, up, lo = I.bollinger(np.asarray(b.c, float), 20, 2.0)    # the platform default, nothing changed (02:56)
    bars = _closed_today(b)
    if not bars:
        return
    ist = _ist_min(day)
    first = {1: None, -1: None}                        # candle 1: (its position in bars, its low / high)
    pend = {1: None, -1: None}                         # candle 2: (trigger = its high / low, stop = its low / high)
    ptr, trades, busy, last = 0, 0, -1, None
    for i in range(bars[0][1] + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            return
        s = float(day.spot[i])
        if np.isfinite(s):
            for side in (1, -1):
                p = pend[side]
                if p is None:
                    continue
                trig, stop = p
                if side * (s - stop) <= 0:             # a print reaches candle 2's low (high) first: the setup is dropped (A)
                    pend[side] = first[side] = None
                elif side * (s - trig) > 0:            # the first print above candle 2's high (below its low) (07:22, 05:34)
                    pend[side] = first[side] = None
                    if i > busy:
                        lj = bars[ptr - 1][0] if ptr else -1
                        tv = float(up[lj] if side > 0 else lo[lj]) if lj >= 0 else float("nan")   # the opposite band at the last closed candle (09:01)
                        risk = side * (s - stop)       # stop: candle 2's other end (03:59)
                        if np.isfinite(tv) and side * (tv - s) > 0 and risk > 0:    # skip when the target is already behind the entry (A)
                            if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
                                continue               # the desk cannot buy back a contract in the minute its sale fills
                            i_out, q = None, ptr       # exit: a print at the stop, or at the opposite band of the last closed candle (09:01; A)
                            for m in range(i + 1, len(day.t)):
                                while q < len(bars) and bars[q][1] <= m - 1:
                                    q += 1
                                sm = float(day.spot[m])
                                if not np.isfinite(sm):
                                    continue
                                lq = bars[q - 1][0]
                                tvm = float(up[lq] if side > 0 else lo[lq])
                                if side * (sm - stop) <= 0 or (np.isfinite(tvm) and side * (sm - tvm) >= 0):
                                    i_out = m
                                    break
                            k = _atm_leg(ctx_, picks, "TRT-02", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
                            if k is not None:
                                trades += 1
                                busy, last = (i_out if i_out is not None else len(day.t)), k
        while ptr < len(bars) and bars[ptr][1] <= i:   # a candle that has closed by this print is known from the next print on
            j = bars[ptr][0]
            n = ptr
            ptr += 1
            for side in (1, -1):
                ext = b.l if side > 0 else b.h         # the low (call) / high (put) the reversal is built on
                far = b.h if side > 0 else b.l
                band = lo if side > 0 else up
                if not np.isfinite(band[j]):
                    first[side] = pend[side] = None
                    continue
                f = first[side]
                if side * (float(b.c[j]) - float(band[j])) < 0:    # a close outside the band: the (new) first low (07:15; A: the newest replaces)
                    first[side], pend[side] = (n, float(ext[j])), None
                elif (f is not None and pend[side] is None and 0 < n - f[0] <= TRT02_SPAN and j > 0
                      and side * (float(ext[j]) - float(ext[j - 1])) < 0      # a fresh dip after a bounce: this low under the candle before's (A)
                      and side * (float(ext[j]) - f[1]) > 0                   # the second low above the first (03:59)
                      and side * (float(ext[j]) - float(band[j])) >= 0        # inside the band (03:59)
                      and side * (float(b.c[j]) - float(band[j])) >= 0):      # closing inside it (07:15)
                    pend[side] = (float(far[j]), float(ext[j]))
                if first[side] is not None and n - first[side][0] > TRT02_SPAN:
                    first[side] = pend[side] = None    # 12 candles have passed (A)


trt02, trt02_x = _place2("TRT-02")


# ── TRT-03 Tamil Retail Trader: the 1 o'clock strategy - the 13:00 15-minute candle's high or low triggered buys the ATM call or put; stop 13.5, target 20 option points; after a stop two lots on the other side ──
META_TRT03 = dict(sid="TRT-03", name="1 o'clock strategy: the first print above the 13:00 15-minute candle's high buys the ATM call, below its low the put; stop 13.5, target 20 option points; after a stop, two lots on the other side",
                  chan="Tamil Retail Trader", video="kc8XdXg4wQE", tfs=(1,), limits="L3", origin="completed")

TRT03_STOP, TRT03_TGT = 13.5, 20.0      # points of the option: 13.5 x 75 = 1,012 rupees lost, 20 x 75 = 1,500 made on one lot (04:20, 05:02)


def _trt03_next(day, key, ist, i, f):
    """The row an order decided at snapshot i fills: the contract's next quote (f = ask or bid) in a later minute (None: none)."""
    return next((y for y in range(i + 1, len(day.t)) if np.isfinite(f(day, key, y)) and int(ist[y]) > int(ist[i])), None)


def _trt03_trades(day, ist, d0, H, L, last_entry, upto):
    """The method on one marked candle that closed at snapshot d0: [(minute, contract, price paid, exit minute, target reached)].
    From the next print on, NIFTY above H buys the ATM call, under L the ATM put, at that print (07:57, 10:04); 13.5 option
    points under the price paid sell, 20 over it sell; the other side is traded only after a stop (07:57). Entries before
    last_entry, exits before upto."""
    n, out, done, i = len(day.t), [], set(), d0 + 1
    while i < n and len(out) < 2 and int(ist[i]) < last_entry:
        s = float(day.spot[i])
        side = 1 if s > H else -1 if s < L else 0      # the high triggered: the call; the low triggered: the put (03:43, 10:04)
        key = None if not side or side in done else _key(day, _atm(day, i), "C" if side > 0 else "P")   # each side once (A)
        x = None if key is None else _trt03_next(day, key, ist, i, ask)
        if x is None:
            i += 1
            continue
        done.add(side)
        E = float(ask(day, key, x))                    # bought at the next recorded ask
        y, won = None, False
        for q in range(x + 1, n):
            if int(ist[q]) >= upto:
                break
            bq = float(bid(day, key, q))
            if np.isfinite(bq) and (bq <= E - TRT03_STOP or bq >= E + TRT03_TGT):   # the bid 13.5 under the price paid, or 20 over it, sells (04:20; A: the bid)
                y, won = q, bq >= E + TRT03_TGT
                break
        out.append((i, key, E, y, won))
        if y is None or won:                           # the second trade is his answer to a stop, not to a target (07:57)
            break
        i = y + 1                                      # the other side: already beyond it, or from its next trigger on (A)
    return out


def _trt03_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp:
        return
    b = _series(days, di, 15, n_prev=3)                # NIFTY 15 minutes (02:57); three earlier sessions warm the ADX up
    ist = _ist_min(day)
    pos = {int(b.start[j]): (j, d) for j, d in _closed_today(b)}
    if T(13, 0) not in pos or T(9, 15) not in pos:
        return
    j13, d13 = pos[T(13, 0)]                           # the candle that opens at 13:00 and closes at 13:15 (02:57, 03:38)
    if bool(_sideways(b)[j13]):                        # a sideways day is left out (09:20, 11:30); his DAX test has no feed here: ADX 14 under 20 (A)
        return
    j0, d0 = pos[T(9, 15)]                             # the morning ORB: the same method on the first candle, 20 points (01:30, 07:15)
    orb = _trt03_trades(day, ist, d0, float(b.h[j0]), float(b.l[j0]), T(13, 15), T(13, 15))
    if any(won for *_r, won in orb):                   # the ORB reached its target in the morning: no 1 o'clock trade that day (11:54)
        return
    for k, (i, key, E, y, _won) in enumerate(_trt03_trades(day, ist, d13, float(b.h[j13]), float(b.l[j13]), B2_LAST_ENTRY, T(15, 14)), 1):
        _leg(ctx_, picks, "TRT-03", day, key, day.t[i], None if y is None else day.t[y], frac=0.95,
             risk_frac=min(max(TRT03_STOP / E, MIN_RISK_FRAC), 0.95) / k)   # one lot, then two lots after the stop (07:57)


trt03, trt03_x = _place2("TRT-03")


# ── WYS-01 Wysetrade: a gap into the previous day's high (low) zone, then a 5-minute trend line break and a new low (high) buys the ATM put (call); stop the candle's other end; target the opposite previous-day level ──
META_WYS01 = dict(sid="WYS-01", name="NIFTY gap into the previous-day high (low) zone, then a 5-minute trend line break and a lower low (higher high) buys the ATM put (call); stop the candle's other end; target the opposite previous-day level",
                  chan="Wysetrade", video="qkChxbuUqvU", tfs=(1,), limits="L3", origin="moved+completed")


def _wys01_below(b, j, side):
    """Bar j closes beyond both the trend line (the rising line through the last two fractal lows for a put, the falling line through the last two fractal
    highs for a call; today or the previous session) and the last confirmed opposite fractal (03:49; A: the plan's trendline and structure shift)."""
    v = _trendline(b, j, side)
    fr = _frac_list(b, j - 1, side > 0)[:1]
    c = float(b.c[j])
    return bool(np.isfinite(v) and fr and side * (c - v) > 0 and side * (c - fr[0][1]) > 0)


def _wys01_arm(day, lvl):
    """The first print (snapshot index) that is inside the zone lvl +- 0.05%, or whose predecessor lies on the other side of the zone (02:48, 03:30; A)."""
    lo, hi = lvl * (1 - TOL), lvl * (1 + TOL)
    prev = None
    for i in range(len(day.t)):
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        if abs(s - lvl) <= lvl * TOL or (prev is not None and ((prev < lo and s > hi) or (prev > hi and s < lo))):
            return i
        prev = s
    return None


def _wys01_ctx(ctx_, picks, days, di):
    day = days[di]
    p = _prev_hlc(days, di)                            # yesterday's high and low: the key zones (A: the plan's by-eye level)
    prev = O.previous_session(days, di)
    if p is None or prev is None:
        return
    sp = np.asarray(prev.spot, float)
    sp = sp[np.isfinite(sp)]
    s0 = np.asarray(day.spot, float)
    s0 = s0[np.isfinite(s0)]
    if not len(sp) or not len(s0) or s0[0] == sp[-1]:
        return
    side = -1 if s0[0] > sp[-1] else 1                 # a gap up gives the short setup (02:48), a gap down the long one (03:17)
    zone = p[0] if side < 0 else p[1]                  # the previous day's high (gap up), its low (gap down)
    tgt = p[1] if side < 0 else p[0]                   # the next zone, the other previous-day level (04:30; A)
    a = _wys01_arm(day, zone)                          # the gap has entered the zone (02:48)
    if a is None:
        return
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A)
    ist = _ist_min(day)
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY:
            return
        if d < a or j < 1:                             # a candle whose close is known at or after the arming (03:07)
            continue
        if not _wys01_below(b, j, side) or _wys01_below(b, j - 1, side):   # the first candle closing beyond both lines (03:49; A)
            continue
        c = float(b.c[j])
        stop = float(b.h[j] if side < 0 else b.l[j])  # the signal candle's other end (A)
        risk = side * (c - stop)
        if not risk > 0 or not side * (tgt - c) > 0:   # no trade when the entry is already at or past the target (A)
            continue
        i_out = _spot_exit(day, d, side, stop, tgt)
        k = _atm_leg(ctx_, picks, "WYS-01", day, d, side, i_out, risk)   # the current weekly ATM put / call (A)
        if k is not None:
            return                                     # one trade a day (A)


wys01, wys01_x = _place2("WYS-01")


# ── YTT-02 Yours Telugu Trader: NIFTY 5 minutes, first candle broken by a body, then a two-candle pair of both colours and a close beyond it the other way buys the reversal at that close, stop the extreme since the pair, 1:2 ──
META_YTT02 = dict(sid="YTT-02", name="First 5-minute candle broken by a body, then the reversal: after an upward break a green-red candle pair and a close below its low buys the ATM put (after a downward break a red-green pair and a close above its high the call); stop the highest high (lowest low) since the pair; target 1:2",
                  chan="Yours Telugu Trader", video="B7kakUSCLGI", tfs=(1,), limits="L3", origin="completed")


def _ytt02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (00:00:19)
    bars = _closed_today(b)
    if len(bars) < 2 or int(b.start[bars[0][0]]) != T(9, 15):
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    f = bars[0][0]                                     # the first 5-minute candle: its high and low (03:00)
    ist = _ist_min(day)
    brk, side = None, 0                                # the candle that broke the first candle with its body, and the trade's side
    for n in range(1, len(bars)):
        j = bars[n][0]
        if c[j] > h[f] or c[j] < l[f]:                 # either side (01:00); 'with the body' = a close beyond it (A)
            brk, side = n, (-1 if c[j] > h[f] else 1)  # the trade is the reversal: an up break -> puts (06:50, 11:37), a down break -> calls (A: the mirror)
            break
    if brk is None:
        return
    pair = None                                        # (far end, near end, its first bar): the newest pair that no body has broken
    trades, busy, last = 0, -1, None
    for n in range(brk + 1, len(bars)):
        j, d = bars[n]
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # decisions at closes up to 15:00, 3 trades a day (A)
            break
        if pair is not None and side * (c[j] - pair[1]) > 0:   # a candle closes beyond the pair the trade's way: below its low for a put, above its high for a call (02:29, 11:37)
            q0, pair = pair[2], None                   # the pair is used up, also when a position hides the break (A)
            stop = float(h[q0:j + 1].max() if side < 0 else l[q0:j + 1].min())    # the highest high (lowest low) 'until then' (02:38)
            risk = side * (c[j] - stop)
            if d > busy and risk > 0 and not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):   # one position at a time (A)
                i_out = _spot_exit(day, d, side, stop, c[j] + side * 2 * risk)   # target 1:2 on NIFTY from the close (02:41); the stop on a print at or beyond it (A); else the desk's 15:14
                k = _atm_leg(ctx_, picks, "YTT-02", day, d, side, i_out, risk)    # the current weekly ATM option at that close (A)
                if k is not None:
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k
            continue
        if pair is not None and side * (c[j] - pair[0]) < 0:   # a body closes beyond the pair's other end: a new pair is needed (08:15, 12:09)
            pair = None
        g = bars[n - 1][0]                             # the first candle of the pair; it may be the breaking candle itself (03:20, 04:25)
        if side * (c[g] - o[g]) < 0 < side * (c[j] - o[j]):    # green immediately followed by red for a put (01:43), red followed by green for a call (A)
            hi, lo = float(max(h[g], h[j])), float(min(l[g], l[j]))
            pair = (hi, lo, g) if side < 0 else (lo, hi, g)    # the newest pair replaces the old one (05:30)


ytt02, ytt02_x = _place2("YTT-02")


# ── YTT-03 Yours Telugu Trader: NIFTY 5 minutes, the first candle broken with a body = the breaker; the next candle that breaks the breaker sets the side; stop two-candle low, 1:2 ──
META_YTT03 = dict(sid="YTT-03", name="5-minute NIFTY: the first candle that breaks the first candle with its body is the breaker; the next candle closing beyond it buys the ATM call (put); stop the lowest low of the last two candles, 1:2; one second entry after a stop",
                  chan="Yours Telugu Trader", video="zm39QtDO-lY", tfs=(1,), limits="L3", origin="completed")


def _ytt03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes, no indicator (00:19)
    bars = _closed_today(b)
    if len(bars) < 3 or int(b.start[bars[0][0]]) != T(9, 15):
        return
    j0 = bars[0][0]
    fh, fl = float(b.h[j0]), float(b.l[j0])           # the first candle (00:46)
    if not fh > fl:                                    # a first candle with no range: no trade (A)
        return
    ist = _ist_min(day)
    bk, first = None, None                             # the breaker candle (high, low); the first trade, once stopped out: (side, its candle, sale, contract)
    for n in range(1, len(bars)):                      # candles are read at their own close, decision snapshot d
        j, d = bars[n]
        if int(ist[d]) >= B2_LAST_ENTRY:               # entries to 15:00 (A)
            return
        c = float(b.c[j])
        if bk is None:
            if c > fh or c < fl:                       # the first candle broken with its body, up or down: the breaker (00:46, 01:00; A: a close beyond it)
                bk = (float(b.h[j]), float(b.l[j]))
            continue
        side = 1 if c > bk[0] else (-1 if c < bk[1] else 0)    # the side in which this candle breaks the breaker candle (01:20; A: a close beyond it, either side)
        if not side:
            continue                                   # not broken yet: wait (03:02: "did not break, did not break, then this one did")
        if first is None:
            n0 = n - 1                                 # the stop covers this candle and the one before it (01:33; A: no buffer, 01:39 is only a suggestion)
        else:
            s1, n0, i_x, k1 = first                    # after a stop: the same line broken again, the stop at the low formed since (05:12, 05:54)
            if side != s1 or d <= i_x or (d == i_x + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == k1):
                continue                               # (A: the desk cannot buy back a contract in the minute its sale fills)
        js = [bars[q][0] for q in range(n0, n + 1)]
        stop = min(float(b.l[q]) for q in js) if side > 0 else max(float(b.h[q]) for q in js)
        risk = side * (c - stop)
        if not risk > 0:
            return
        tgt = c + side * 2 * risk                      # 1:2 (01:49), on NIFTY from this candle's close (A)
        i_out = _spot_exit(day, d, side, stop, tgt)    # a NIFTY print at the stop or the target sells; else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "YTT-03", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if first is not None or k is None or i_out is None or side * (float(day.spot[i_out]) - stop) > 0:
            return                                     # one second entry, and only after a stop (05:12; A: one)
        first = (side, n, i_out, k)


ytt03, ytt03_x = _place2("YTT-03")


# ═══ the set's context functions and records (iv_opt.context_fns and iv_strategies read these) ══════════════════
CTX_FN = {
    "AAD-01": _aad01_ctx,
    "ADC-01": _adc01_ctx,
    "ATN-02": _atn02_ctx,
    "AWC-01": _awc01_ctx,
    "AWC-02": _awc02_ctx,
    "BHE-01": _bhe01_ctx,
    "BRA-01": _bra01_ctx,
    "BTI-01": _bti01_ctx,
    "BTS-02": _bts02_ctx,
    "CSO-01": _cso01_ctx,
    "CSP-06": _csp06_ctx,
    "CSP-07": _csp07_ctx,
    "CSP-08": _csp08_ctx,
    "CTR-01": _ctr01_ctx,
    "DAT-01": _dat01_ctx,
    "DAT-02": _dat02_ctx,
    "DAT-03": _dat03_ctx,
    "DHN-08": _dhn08_ctx,
    "DHS-02": _dhs02_ctx,
    "DMA-01": _dma01_ctx,
    "DPO-01": _dpo01_ctx,
    "E2C-03": _e2c03_ctx,
    "ECU-02": _ecu02_ctx,
    "ECU-03": _ecu03_ctx,
    "ETR-01": _etr01_ctx,
    "GGY-01": _ggy01_ctx,
    "GYA-01": _gya01_ctx,
    "GYA-02": _gya02_ctx,
    "GYO-01": _gyo01_ctx,
    "HMA-05": _hma05_ctx,
    "ITR-01": _itr01_ctx,
    "MAR-01": _mar01_ctx,
    "MPR-01": _mpr01_ctx,
    "NMN-03": _nmn03_ctx,
    "NTI-01": _nti01_ctx,
    "NTI-02": _nti02_ctx,
    "NTP-03": _ntp03_ctx,
    "NTP-04": _ntp04_ctx,
    "NTS-01": _nts01_ctx,
    "PGU-01": _pgu01_ctx,
    "PHI-01": _phi01_ctx,
    "PLE-04": _ple04_ctx,
    "PLE-05": _ple05_ctx,
    "PLE-06": _ple06_ctx,
    "PRT-01": _prt01_ctx,
    "PRT-02": _prt02_ctx,
    "PRT-03": _prt03_ctx,
    "PRT-04": _prt04_ctx,
    "PRT-05": _prt05_ctx,
    "PTR-01": _ptr01_ctx,
    "RIS-01": _ris01_ctx,
    "RIS-02": _ris02_ctx,
    "RMA-01": _rma01_ctx,
    "SAH-04": _sah04_ctx,
    "SAN-01": _san01_ctx,
    "SKA-01": _ska01_ctx,
    "SMP-01": _smp01_ctx,
    "STB-02": _stb02_ctx,
    "STB-03": _stb03_ctx,
    "STB-04": _stb04_ctx,
    "STS-02": _sts02_ctx,
    "TAD-01": _tad01_ctx,
    "TCH-09": _tch09_ctx,
    "TCH-10": _tch10_ctx,
    "TFT-01": _tft01_ctx,
    "TFT-02": _tft02_ctx,
    "TIN-01": _tin01_ctx,
    "TLE-01": _tle01_ctx,
    "TLE-02": _tle02_ctx,
    "TLE-03": _tle03_ctx,
    "TLE-04": _tle04_ctx,
    "TLE-05": _tle05_ctx,
    "TRI-03": _tri03_ctx,
    "TRI-05": _tri05_ctx,
    "TRS-01": _trs01_ctx,
    "TRT-01": _trt01_ctx,
    "TRT-02": _trt02_ctx,
    "TRT-03": _trt03_ctx,
    "WYS-01": _wys01_ctx,
    "YTT-02": _ytt02_ctx,
    "YTT-03": _ytt03_ctx,
}
SET_META = [META_AAD01, META_ADC01, META_ATN02, META_AWC01, META_AWC02, META_BHE01, META_BRA01, META_BTI01,
            META_BTS02, META_CSO01, META_CSP06, META_CSP07, META_CSP08, META_CTR01, META_DAT01, META_DAT02,
            META_DAT03, META_DHN08, META_DHS02, META_DMA01, META_DPO01, META_E2C03, META_ECU02, META_ECU03,
            META_ETR01, META_GGY01, META_GYA01, META_GYA02, META_GYO01, META_HMA05, META_ITR01, META_MAR01,
            META_MPR01, META_NMN03, META_NTI01, META_NTI02, META_NTP03, META_NTP04, META_NTS01, META_PGU01,
            META_PHI01, META_PLE04, META_PLE05, META_PLE06, META_PRT01, META_PRT02, META_PRT03, META_PRT04,
            META_PRT05, META_PTR01, META_RIS01, META_RIS02, META_RMA01, META_SAH04, META_SAN01, META_SKA01,
            META_SMP01, META_STB02, META_STB03, META_STB04, META_STS02, META_TAD01, META_TCH09, META_TCH10,
            META_TFT01, META_TFT02, META_TIN01, META_TLE01, META_TLE02, META_TLE03, META_TLE04, META_TLE05,
            META_TRI03, META_TRI05, META_TRS01, META_TRT01, META_TRT02, META_TRT03, META_WYS01, META_YTT02,
            META_YTT03]
SIDS = tuple(m["sid"] for m in SET_META)
