"""Index option buying, Version 2, set 07 of the 20-set plan (13 Dec 2026): new searched YouTube videos no study had read yet, coded on the recorded NIFTY
option chain exactly as batches 2-3 and the earlier sets: index-chart rules decided minute by minute on the recorder's
own NIFTY prints with the candles known closed at that minute; every order decided at minute t fills at the next recorded
minute, buys at the ask, sales at the bid. Rules are in iv_spec_s07.json (E = stated in the video, I = inferred, A =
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

SET_ID = "S07"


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


# ── AFM-01 Asia Forex Mentor: Fibonacci 'golden respect' on NIFTY 5 minutes: price holds the 50-61.8% zone of the last swing for 2+ candles, an engulfing candle buys the call (put); stop beyond the swing's end; half at the 0% level, the rest until exhaustion ──
META_AFM01 = dict(sid="AFM-01", name="Fibonacci retracement 'golden respect': price holds the 50-61.8% zone of the last swing for 2+ candles, then an engulfing candle buys the call (put); stop beyond the swing's end; half out at the 0% level, rest until exhaustion",
                  chan="Asia Forex Mentor – Ezekiel Chew", video="FFNQ1PyoNLo", tfs=(1,), limits="L3", origin="moved+completed")

AFM01_MIN_RANGE = 2.0                    # (A) the swing must be at least 2 x ATR(14)


def _afm01_out(day, b, bars, n, side, stop, tgt, atr_body):
    """(half, out): the first print at the 0% level books half (14:34); the other half keeps the stop and goes at the close of the
    second consecutive candle after that print with a small body and a wick at least as long as the body on the trade's side (15:28; A).
    Stopped before the target: (None, out)."""
    x = _spot_exit(day, bars[n][1], side, stop, tgt)
    if x is None or side * (float(day.spot[x]) - tgt) < 0:
        return None, x
    i_from, run = x, 0
    for j, d in bars[n + 1:]:
        if d <= x:
            continue
        y = _first(day, i_from, d, lambda s: side * (s - stop) <= 0)
        if y is not None:
            return x, y
        i_from = d
        o, c = float(b.o[j]), float(b.c[j])
        body = abs(c - o)
        wick = (float(b.h[j]) - max(o, c)) if side > 0 else (min(o, c) - float(b.l[j]))
        run = run + 1 if (body < atr_body[j] and wick >= body) else 0
        if run >= 2:
            return x, d
    return x, _first(day, i_from, len(day.t) - 1, lambda s: side * (s - stop) <= 0)


def _afm01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # 5-minute candles (A: the plan's default; he says the chart with clean swings)
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    atr = _atr14(b)
    bodies = np.abs(np.asarray(b.c, float) - np.asarray(b.o, float))
    avg10 = np.full(len(bodies), np.nan)               # the average body of the previous 10 candles
    for q in range(10, len(bodies)):
        avg10[q] = bodies[q - 10:q].mean()
    eng = {1: _engulf(b.o, b.h, b.l, b.c, 1), -1: _engulf(b.o, b.h, b.l, b.c, -1)}
    used = set()                                       # one trade per swing (A)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy:
            continue
        c = float(b.c[j])
        tol = TOL * c
        for side in (1, -1):
            if not eng[side][j]:                       # the engulfing candle: bullish for a call, bearish for a put (11:20)
                continue
            fa = _frac_list(b, j, side > 0)            # long: the last fractal high of today; short: the last fractal low (A)
            if not fa or int(b.off[fa[0][0]]) != 0:
                continue
            qa, pa = fa[0]
            fb = [(q, p) for q, p in _frac_list(b, j, side < 0) if q < qa]   # the most recent opposite fractal before it (A)
            if not fb:
                continue
            qb, pb = fb[0]
            H, L = (pa, pb) if side > 0 else (pb, pa)
            R = H - L
            if not R > 0 or not np.isfinite(atr[j]) or R < AFM01_MIN_RANGE * float(atr[j]):
                continue
            if (qa, qb) in used:
                continue
            # the 50% and 61.8% levels measured back from the swing's end (10:46; A: widened by 0.05%)
            if side > 0:
                z_lo, z_hi = H - 0.618 * R - tol, H - 0.5 * R + tol
                cut = H - 0.618 * R
                lows = [float(b.l[q]) for q in range(qa + 1, j + 1)]
                n_in = sum(1 for v in lows[:-1] if z_lo <= v <= z_hi)   # the candles before the engulfing one
                voided = any(float(b.c[q]) < cut for q in range(qa + 1, j + 1))
                e_in = z_lo <= float(b.l[j]) <= z_hi
                stop, tgt = L, H                       # just below the swing low (12:23; A: no size given, so the swing low itself); the 0% level (14:34)
            else:
                z_lo, z_hi = L + 0.5 * R - tol, L + 0.618 * R + tol
                cut = L + 0.618 * R
                highs = [float(b.h[q]) for q in range(qa + 1, j + 1)]
                n_in = sum(1 for v in highs[:-1] if z_lo <= v <= z_hi)
                voided = any(float(b.c[q]) > cut for q in range(qa + 1, j + 1))
                e_in = z_lo <= float(b.h[j]) <= z_hi
                stop, tgt = H, L
            if n_in < 2 or voided or not e_in:         # "hesitates ... fails to break the level multiple times" (10:46; A: 2 candles in the zone before the engulfing one, no close beyond 61.8%)
                continue
            risk = side * (c - stop)
            if not risk > 0 or not side * (tgt - c) > 0:   # the stop and the 0% level must lie beyond the entry
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            used.add((qa, qb))
            i_half, i_out = _afm01_out(day, b, bars, n, side, stop, tgt, avg10)
            k = _atm_leg(ctx_, picks, "AFM-01", day, d, side, i_out, risk, i_half=i_half)   # the current weekly ATM call / put (A)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            break


afm01, afm01_x = _place2("AFM-01")


# ── AFM-02 Asia Forex Mentor: Parabolic SAR flip with the 200 EMA on NIFTY 5 minutes; stop the first SAR dot capped at 0.7%; target the next level, at least 1:1.5 ──
META_AFM02 = dict(sid="AFM-02", name="Parabolic SAR flip with the 200 EMA: the SAR flips below the candles while price is over the EMA 200 buys the call (flips above under it, the put); stop the first SAR dot capped at 0.7%; target the next level, at least 1:1.5",
                  chan="Asia Forex Mentor – Ezekiel Chew", video="bQP-hyXwHTU", tfs=(1,), limits="L3", origin="moved+completed")

AFM02_EMA = 200                          # the 200 EMA (07:43)
AFM02_CAP = 0.007                        # the risk limited to about 0.7% (12:36)
AFM02_RR = 1.5                           # at least 1:1.5 (11:46)


def _afm02_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    if prev is None:
        return
    b = _series(days, di, 5, n_prev=4)                 # 5 minutes (A); four earlier sessions warm the 200 EMA and the SAR up
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    ema = I.ema(c, AFM02_EMA)                          # EMA 200 of the close (07:43)
    sar, _tr = I.psar(b)                               # Parabolic SAR, 0.02 / 0.02 / 0.2 (A)
    orb = _orb(day, 15)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < AFM02_EMA or d <= busy or not np.isfinite(ema[j]):    # the first candle with 200 candles of history (A)
            continue
        for side in (1, -1):
            # the SAR flips below (above) the candle while price is above (below) the EMA 200 (08:15, 08:24)
            if side > 0:
                flip = sar[j] < l[j] and sar[j - 1] > h[j - 1] and c[j] > ema[j]
            else:
                flip = sar[j] > h[j] and sar[j - 1] < l[j - 1] and c[j] < ema[j]
            if not flip:
                continue
            s_in = float(c[j])
            stop = float(sar[j])                       # the first dot after the switch (11:30)
            cap = s_in * (1 - side * AFM02_CAP)        # limited to about 0.7% (12:36; A: of the entry)
            stop = max(stop, cap) if side > 0 else min(stop, cap)
            risk = side * (s_in - stop)
            if not risk > 0:
                continue
            # target: the next support / resistance (11:36; A: the plan's levels), at least 1:1.5 away (11:46); else 1:1.5 itself
            lv = [prev[0], prev[1]]
            if orb is not None and orb[2] <= d:
                lv += [orb[0], orb[1]]
            floor = s_in + side * AFM02_RR * risk
            ok = [v for v in lv if side * (v - floor) >= 0]
            tgt = (min(ok) if side > 0 else max(ok)) if ok else floor
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop, tgt)    # a print at the stop or the target; else the desk's 15:14
            k = _atm_leg(ctx_, picks, "AFM-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k is None:
                break
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            break


afm02, afm02_x = _place2("AFM-02")


# ── ALA-04 Anant Ladha: the 10 EMA crossing the 20 EMA on a marubozu, NIFTY 15 minutes; a print through its extreme buys; stop its other end, 1:2; re-entry at the 10 EMA ──
META_ALA04 = dict(sid="ALA-04", name="10 / 20 EMA bumper on NIFTY 15 minutes: the 10 EMA crossing the 20 EMA on a marubozu candle; a print through that candle's extreme buys the call (put); stop its other end, 1:2; re-entry at the 10 EMA",
                  chan="Anant Ladha", video="G4DPwn0dE1o", tfs=(1,), limits="L3", origin="moved+completed")


def _ala04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=3)                # NIFTY 15 minutes for an index (06:34); three earlier sessions warm the EMAs (A)
    if int((b.off < 0).sum()) < 30:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    e10, e20 = I.ema(c, 10), I.ema(c, 20)              # the 10 and the 20 EMA (03:36)
    mar = _marubozu(o, h, l, c) & (h > l)              # a marubozu: wicks at most 10% of the range (01:26; A)
    bars, ist = _closed_today(b), _ist_min(day)
    if not bars:
        return
    pend = None                                        # the waiting candle: (side, level to break, stop, snapshot of its close)
    trend, stopped_at = 0, None                        # the EMAs' side now; the snapshot of the last stop-out in this trend (07:46)
    trades, busy, last, n = 0, -1, None, -1
    for i in range(bars[0][1], len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # first closed candle to 15:00; 3 trades a day (A)
            break
        s = float(day.spot[i])
        if pend is not None and i > pend[3] and np.isfinite(s) and pend[0] * (s - pend[1]) > 0:
            side, _lvl, stop, _d = pend                # the first print through the candle's high (low): "as soon as the low breaks" (07:35)
            pend = None                                # used, a trade or not (A)
            risk = side * (s - stop)                   # the stop at the candle's other end (05:00, 07:35)
            if (i > busy and risk > 0 and not (last is not None and i == busy + 1
                                               and _key(day, _atm(day, i), "C" if side > 0 else "P") == last)):
                i_out = _spot_exit(day, i, side, stop, s + 2 * side * risk)   # 1:2 (05:00; A: the first of 1:2 / 1:3); else the desk's 15:14
                k = _atm_leg(ctx_, picks, "ALA-04", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
                if k is not None:
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k
                    stopped_at = i_out if (i_out is not None and side * (float(day.spot[i_out]) - stop) <= 0) else None
        while n + 1 < len(bars) and bars[n + 1][1] <= i:    # the candles closing at this print are known from here on
            n += 1
            j, d = bars[n]
            if not (np.isfinite(e10[j]) and np.isfinite(e20[j])):
                continue
            ts = 1 if e10[j] > e20[j] else -1 if e10[j] < e20[j] else 0   # 10 over 20: bullish trades only (09:02)
            if ts != trend:
                trend, stopped_at = ts, None
            if pend is not None and pend[0] != ts:
                pend = None                            # the lines crossed back: the signal is dropped (A)
            if j >= 1 and np.isfinite(e10[j - 1]) and np.isfinite(e20[j - 1]):
                up = e10[j] > e20[j] and e10[j - 1] <= e20[j - 1] and c[j] > o[j] and mar[j]    # the cross on a green marubozu (05:15, 04:56)
                dn = e10[j] < e20[j] and e10[j - 1] >= e20[j - 1] and c[j] < o[j] and mar[j]    # the cross on a red marubozu (06:20)
                if up or dn:
                    pend = (ts, h[j], l[j], d) if up else (ts, l[j], h[j], d)
                    continue
            if (ts and stopped_at is not None and d > stopped_at and _ala04_with(ts, o[j], c[j])
                    and _touches(h[j], l[j], e10[j], ts)):
                # after a stop-out, a candle of the trend right at the 10 EMA (a red one in a falling trend): the break of its other end (07:46)
                pend = (ts, h[j], l[j], d) if ts > 0 else (ts, l[j], h[j], d)


def _ala04_with(ts, op, cl):
    return ts * (cl - op) > 0                          # the candle is of the trend's colour: red in a falling trend, green in a rising one (07:46; A: the mirror)


ala04, ala04_x = _place2("ALA-04")


# ── BJJ-03 Bharat Jhunjhunwala: ADX/DMI continuation on NIFTY 5 minutes, DI lines touch in a pullback without crossing and separate, a close beyond the pullback's high (low) buys the call (put), stop its low (high), 2:1 ──
META_BJJ03 = dict(sid="BJJ-03", name="ADX/DMI continuation on NIFTY 5 minutes (DI 13, ADX 8 over 20): in a trend the DI lines touch in a pullback without crossing and separate; a close beyond the pullback's high (low) buys the call (put); stop its low (high); 2:1",
                  chan="Bharat Jhunjhunwala", video="pZzhUaJ1e0c", tfs=(1,), limits="L3", origin="completed")


def _bjj03_dmi(b, di_n=13, adx_n=8):
    """His DMI: DI length 13, ADX smoothing 8 (05:43), Wilder's lines as the platform draws them."""
    h, l = np.asarray(b.h, float), np.asarray(b.l, float)
    up = h - np.r_[h[0], h[:-1]]
    dn = np.r_[l[0], l[:-1]] - l
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = I.rma(I.true_range(b), di_n)
    with np.errstate(invalid="ignore", divide="ignore"):
        pdi = 100 * I.rma(pdm, di_n) / tr
        mdi = 100 * I.rma(mdm, di_n) / tr
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    dx = np.where(np.isfinite(dx), dx, 0.0)
    first = int(np.argmax(np.isfinite(tr))) if np.isfinite(tr).any() else len(tr)
    a = np.full(len(dx), np.nan)
    if first < len(dx):
        a[first:] = I.rma(dx[first:], adx_n)
    return a, pdi, mdi


def _bjj03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A); three earlier sessions warm the indicator
    adx, pdi, mdi = _bjj03_dmi(b)
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    ist = _ist_min(day)
    j_day = int(np.flatnonzero(b.off == 0)[0]) if (b.off == 0).any() else len(c)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # closes from the first candle to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < 1 or not (np.isfinite(adx[j]) and np.isfinite(adx[j - 1])):   # one position at a time (A)
            continue
        if not (adx[j] > 20 and adx[j - 1] > 20):      # ADX above 20 on the signal candle and the one before (02:07, 05:34; A)
            continue
        w0 = max(j_day, j - 19)                        # the last 20 candles of today (A)
        for side in (1, -1):
            sp = side * (pdi[w0:j + 1] - mdi[w0:j + 1])    # the trend's spread: +DI minus -DI for a call, -DI minus +DI for a put (04:11)
            if not (len(sp) >= 5 and np.all(np.isfinite(sp)) and sp[-1] > 0):
                continue
            m = float(sp.min())                        # the lines came near each other (07:31, 08:11): the smallest gap is 0 to 3 points, never negative (A)
            q = w0 + int(np.argmin(sp))
            if not (0 <= m <= 3 and q <= j - 2):       # the touch was at least 2 candles ago, so the lines have since turned away (A)
                continue
            if not sp[-1] >= m + 2:                    # "separate again" (10:02): at least 2 points more than the smallest gap (A)
                continue
            p = w0 + int(len(sp) - 1 - np.argmax(sp[::-1]))    # the last peak of the spread = where the pullback began (A)
            if j - p + 1 < 3:                          # a pullback of fewer than 3 candles is not traded (A)
                continue
            if side > 0:
                lvl = float(h[p:j].max())              # the pullback's high, the candles before the signal candle (16:35; A)
                brk = c[j] > lvl and c[j - 1] <= lvl
                stop = float(l[p:j + 1].min())         # just below the swing: the pullback's low (16:40; A)
            else:
                lvl = float(l[p:j].min())
                brk = c[j] < lvl and c[j - 1] >= lvl
                stop = float(h[p:j + 1].max())
            if not brk:                                # a close beyond the pullback, the break itself (16:35; A: a close)
                continue
            s_in = float(c[j])
            risk = side * (s_in - stop)
            if not risk > 0:                           # the stop not beyond the entry: no trade (A)
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop, s_in + side * 2 * risk)    # a NIFTY print at the stop; target 2:1 (16:40); else the desk's 15:14
            k = _atm_leg(ctx_, picks, "BJJ-03", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            break


bjj03, bjj03_x = _place2("BJJ-03")


# ── BJJ-04 Bharat Jhunjhunwala: ADX/DMI reversal on NIFTY 5 minutes, a DI cross against the trend with ADX over 20, then a close beyond the last swing buys the put (call), stop the opposite swing, 2:1 ──
META_BJJ04 = dict(sid="BJJ-04", name="ADX/DMI reversal on NIFTY 5 minutes (DI 13, ADX 8 over 20): -DI crosses over +DI with ADX staying above 20, then a close under the last swing low buys the put (mirror: call); stop the opposite swing; 2:1",
                  chan="Bharat Jhunjhunwala", video="pZzhUaJ1e0c", tfs=(1,), limits="L3", origin="completed")


def _bjj04_dmi(b, di_n=13, adx_n=8):
    """His DMI: DI length 13, ADX smoothing 8 (05:43), Wilder's lines as the platform draws them."""
    h, l = np.asarray(b.h, float), np.asarray(b.l, float)
    up = h - np.r_[h[0], h[:-1]]
    dn = np.r_[l[0], l[:-1]] - l
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = I.rma(I.true_range(b), di_n)
    with np.errstate(invalid="ignore", divide="ignore"):
        pdi = 100 * I.rma(pdm, di_n) / tr
        mdi = 100 * I.rma(mdm, di_n) / tr
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    dx = np.where(np.isfinite(dx), dx, 0.0)
    first = int(np.argmax(np.isfinite(tr))) if np.isfinite(tr).any() else len(tr)
    a = np.full(len(dx), np.nan)
    if first < len(dx):
        a[first:] = I.rma(dx[first:], adx_n)
    return a, pdi, mdi


def _bjj04_swing(b, j, hi):
    """The newest confirmed 5-bar fractal high (hi) / low known at bar j, of today or the previous session (A), or None."""
    for q, v in _frac_list(b, j, hi):
        if int(b.off[q]) >= -1:
            return float(v)
    return None


def _bjj04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A)
    adx, pdi, mdi = _bjj04_dmi(b)
    c = np.asarray(b.c, float)
    ist = _ist_min(day)
    trades, busy, last, pend = 0, -1, None, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # closes from the first candle to 15:00, 3 trades a day (A)
            break
        if j < 1 or not (np.isfinite(adx[j]) and np.isfinite(pdi[j]) and np.isfinite(mdi[j]) and np.isfinite(pdi[j - 1]) and np.isfinite(mdi[j - 1])):
            continue
        if pend is not None:
            side, x, lvl, stop = pend
            if j - x > 12 or not (adx[j] > 20 and side * (pdi[j] - mdi[j]) > 0):   # ADX stays above 20 and the lines stay crossed (23:53; A), within 12 candles (A)
                pend = None
            elif side * (c[j] - lvl) > 0 and side * (c[j] - stop) > 0:   # the swing breaks: a close beyond it (24:35, 25:56; A: a close)
                pend = None                            # the set-up is used, a trade or not (A)
                s_in = float(c[j])
                risk = side * (s_in - stop)
                if d > busy and risk > 0 and not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):   # one position at a time (A)
                    i_out = _spot_exit(day, d, side, stop, s_in + side * 2 * risk)   # a NIFTY print at the opposite swing (26:05); target 2:1 (26:05); else the desk's 15:14
                    k = _atm_leg(ctx_, picks, "BJJ-04", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
                    if k is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
            elif side * (c[j] - stop) <= 0:            # a close already past the stop: no trade left (A)
                pend = None
        if pend is None and adx[j] > 20:               # ADX above 20 at the cross (23:30)
            for side in (1, -1):                       # -DI over +DI = side -1 (20:02), the mirror at 26:58
                if side * (pdi[j] - mdi[j]) > 0 and side * (pdi[j - 1] - mdi[j - 1]) <= 0:
                    sup = _bjj04_swing(b, j - 1, side > 0)    # the support (call: the swing high) before the cross candle (24:35; A)
                    stp = _bjj04_swing(b, j - 1, side < 0)    # the opposite swing, his stop (26:05; A)
                    if sup is not None and stp is not None:
                        pend = (side, j, sup, stp)
                    break
bjj04, bjj04_x = _place2("BJJ-04")


# ── BJJ-05 Bharat Jhunjhunwala: Ichimoku (9/26/52/26) on NIFTY 5 minutes, close above (below) the cloud with the Chikou clear of the cloud and of the price 26 candles back buys the call (put); stop the cloud's far edge; target 2:1 ──
META_BJJ05 = dict(sid="BJJ-05", name="Ichimoku cloud breakout confirmed by the Chikou span: the candle on which price is above the cloud and the Chikou is clear of it buys the call (mirror: put); stop under the cloud; target 2:1",
                  chan="Bharat Jhunjhunwala", video="Qocc0k3DaVw", tfs=(1,), limits="L3", origin="moved+completed")

BJJ05_BACK = 26                          # the Chikou is the close plotted 26 candles back (04:15)


def _bjj05_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A); two earlier sessions give the 78 candles the cloud and its 26-candle look-back need
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    ten, kij, ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)   # the default 9 / 26 / 52 / 26 (A)
    top, bot = np.fmax(ca, cb), np.fmin(ca, cb)        # the cloud at each candle as plotted
    n = len(c)
    up = np.zeros(n, bool)
    dn = np.zeros(n, bool)
    for j in range(BJJ05_BACK, n):
        k = j - BJJ05_BACK
        if not (np.isfinite(top[j]) and np.isfinite(top[k])):
            continue
        # price out of the cloud (05:41) AND the Chikou (this close, plotted 26 candles back) out of the cloud there (05:44) with no price above it (07:50, A: above that candle's high)
        up[j] = c[j] > top[j] and c[j] > top[k] and c[j] > h[k]
        dn[j] = c[j] < bot[j] and c[j] < bot[k] and c[j] < l[k]
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1 or d <= busy:
            continue
        for side, st in ((1, up), (-1, dn)):
            if not (st[j] and not st[j - 1]):          # the crossing into "both true", not every later candle (14:38 waits for the Chikou, A: a fresh event)
                continue
            stop = float(bot[j] if side > 0 else top[j])   # under the cloud (17:43); the cloud edge itself, no buffer is named (A)
            s_in = float(c[j])                         # the decision candle's close; the next candle's first print is the fill (17:43)
            risk = side * (s_in - stop)
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)    # a print at the stop, or 2:1 (18:09); else the desk's 15:14
            k_ = _atm_leg(ctx_, picks, "BJJ-05", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k_ is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k_
            break


bjj05, bjj05_x = _place2("BJJ-05")


# ── BJJ-06 Bharat Jhunjhunwala: Ichimoku (9/26/52/26) on NIFTY 5 minutes, close out of the cloud + Chikou clear + MACD line beyond its signal line and zero buys the call (put) on the next candle; stop the cloud's far edge; target 2:1 ──
META_BJJ06 = dict(sid="BJJ-06", name="Ichimoku cloud breakout plus a MACD bullish crossover above zero plus the Chikou clear of the cloud: buy the call on the next candle (mirror: put); stop under the cloud; target 2:1",
                  chan="Bharat Jhunjhunwala", video="Qocc0k3DaVw", tfs=(1,), limits="L3", origin="moved+completed")

BJJ06_BACK = 26                          # the Chikou is the close plotted 26 candles back (04:15)


def _bjj06_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A); three earlier sessions give the cloud, its 26-candle look-back and the MACD their history
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    ten, kij, ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)   # the default 9 / 26 / 52 / 26 (A)
    top, bot = np.fmax(ca, cb), np.fmin(ca, cb)        # the cloud at each candle as plotted
    ml, sl, _hist = I.macd(c, 12, 26, 9)               # MACD 12 / 26 / 9, the platform default (18:37; A)
    n = len(c)
    up = np.zeros(n, bool)
    dn = np.zeros(n, bool)
    for j in range(BJJ06_BACK, n):
        k = j - BJJ06_BACK
        if not (np.isfinite(top[j]) and np.isfinite(top[k])):
            continue
        # price out of the cloud (05:41) AND the Chikou (this close, plotted 26 candles back) out of the cloud there (05:44) with no price above it (07:50, A: above that candle's high)
        up[j] = c[j] > top[j] and c[j] > top[k] and c[j] > h[k]
        dn[j] = c[j] < bot[j] and c[j] < bot[k] and c[j] < l[k]
        # the MACD line above its signal line (a positive crossover, 16:52) and above zero (18:00); a cross that came earlier counts while both still hold (A); put: the mirror
        up[j] = up[j] and ml[j] > sl[j] and ml[j] > 0
        dn[j] = dn[j] and ml[j] < sl[j] and ml[j] < 0
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1 or d <= busy:
            continue
        for side, st in ((1, up), (-1, dn)):
            if not (st[j] and not st[j - 1]):          # the crossing into "both true", not every later candle (14:38 waits for the Chikou; A: a fresh event)
                continue
            stop = float(bot[j] if side > 0 else top[j])   # under the cloud (17:43); the cloud edge itself, no buffer is named (A)
            s_in = float(c[j])                         # the decision candle's close; the next candle's first print is the fill (17:43)
            risk = side * (s_in - stop)
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)    # a print at the stop, or 2:1 (18:09); else the desk's 15:14
            k_ = _atm_leg(ctx_, picks, "BJJ-06", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k_ is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k_
            break


bjj06, bjj06_x = _place2("BJJ-06")


# ── BJJ-07 Bharat Jhunjhunwala: Alligator (13/8/5) on NIFTY 15 minutes, lines sloping and ordered, price beyond them, a print through the latest fractal's level buys the in-the-money put (call), stop the last opposite fractal and trailed at each new one ──
META_BJJ07 = dict(sid="BJJ-07", name="Alligator (13/8/5) on NIFTY 15 minutes: lines sloping and ordered, price beyond them, a fractal confirmed; a print through the latest fractal's level buys the put (call mirror); stop the last opposite fractal and trailed at each new one",
                  chan="Bharat Jhunjhunwala", video="CHiDZsdyYAI", tfs=(1,), limits="L3", origin="completed")


def _bjj07_line(sm, sh, k):
    """The Alligator line as DISPLAYED at bar k: the smoothed average of sh bars earlier (A: Bill Williams' shifts)."""
    return float(sm[k - sh]) if k - sh >= 0 else float("nan")


def _bjj07_trail(day, b, bars, i_in, side, stop):
    """First print at or through the stop, the stop pulled to each opposite fractal confirmed after the entry (21:21; never loosened)."""
    i_from = i_in
    for j2, dd in bars:
        if dd <= i_in:
            continue
        x = _first(day, i_from, dd, lambda s, st=stop: side * (s - st) <= 0)
        if x is not None:
            return x
        fr = _frac_list(b, j2, side < 0)[:1]           # a put trails on top fractals, a call on bottom fractals
        if fr and fr[0][0] == j2 - 2:                  # confirmed by this very candle
            stop = min(stop, fr[0][1]) if side < 0 else max(stop, fr[0][1])
        i_from = dd
    return _first(day, i_from, len(day.t) - 1, lambda s, st=stop: side * (s - st) <= 0)


def _bjj07_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=4)                # the 15-minute chart (12:58); four earlier sessions warm the lines
    if int((b.off < 0).sum()) < 40:
        return
    med = (np.asarray(b.h, float) + np.asarray(b.l, float)) / 2
    jaw, teeth, lips = I.rma(med, 13), I.rma(med, 8), I.rma(med, 5)    # (A) Bill Williams' standard SMMAs 13 / 8 / 5 of the median price
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last, nb, sp = 0, -1, None, -1, float("nan")
    for i in range(len(day.t)):
        if trades >= 3 or int(ist[i]) >= B2_LAST_ENTRY:    # entries to 15:00, 3 trades a day (A)
            break
        while nb + 1 < len(bars) and bars[nb + 1][1] <= i:   # a candle has closed: its fractals and the lines for the next candle are known
            nb += 1
        s = float(day.spot[i])
        prev, sp = sp, (s if np.isfinite(s) else sp)
        if nb < 0 or not np.isfinite(s) or not np.isfinite(prev) or i <= busy:    # one position at a time (A); first closed candle at 09:30
            continue
        j = bars[nb][0]
        k = j + 1                                      # the candle still forming: the lines are displayed for it from bars already closed
        ln = {}
        for nm, sm, sh in (("jaw", jaw, 8), ("teeth", teeth, 5), ("lips", lips, 3)):
            ln[nm] = (_bjj07_line(sm, sh, k), _bjj07_line(sm, sh, k - 1))
        if not all(np.isfinite(v) for t in ln.values() for v in t):
            continue
        for side in (-1, 1):
            if not all(side * (t[0] - t[1]) > 0 for t in ln.values()):    # all three lines slope the trade's way (13:24): put = down, call = up
                continue
            nj, nt, nl = ln["jaw"][0], ln["teeth"][0], ln["lips"][0]
            if not (side * (nl - nt) > 0 and side * (nt - nj) > 0):   # put: blue over red over green (14:55); call: green over red over blue
                continue
            if not all(side * (s - v[0]) > 0 for v in ln.values()):       # price beyond all three lines (15:10): under for a put, over for a call
                continue
            fr = _frac_list(b, j, side > 0)[:1]        # the latest confirmed fractal: a bottom fractal for a put, a top fractal for a call (15:15; A)
            if not fr or int(b.off[fr[0][0]]) != 0:    # one of today (A)
                continue
            lvl = float(fr[0][1])                      # the level of its bar (15:59)
            if not (side * (s - lvl) > 0 and side * (prev - lvl) <= 0):   # the print goes through it in the trade's direction (put: below the bottom fractal), a fresh break (15:59)
                continue
            stop = _swing_stop(b, j, side, s)          # the last opposite fractal, nearer than the entry; none today: the last 5 candles (17:55; A)
            if not np.isfinite(stop):
                continue
            risk = side * (s - stop)
            if not risk > 0 or (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last):
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _bjj07_trail(day, b, bars, i, side, stop)    # his stop, trailed at each new fractal; no target (21:36); else the desk's 15:14
            k2 = _atm_leg(ctx_, picks, "BJJ-07", day, i, side, i_out, risk, itm=1)   # one strike in the money (19:52; A)
            if k2 is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k2
            break


bjj07, bjj07_x = _place2("BJJ-07")


# ── BJJ-08 Bharat Jhunjhunwala: strong same-colour candles, a 1-3 candle pause, the first NIFTY print beyond the pause buys the ATM call (put), stop the pause's other end, half at 1:2, the rest trailed ──
META_BJJ08 = dict(sid="BJJ-08", name="Momentum then pause (price action, 5m): after strong same-colour candles and a 1-3 candle consolidation, the first print beyond the consolidation buys the ATM call (below: put); stop its other end; half off at 1:2, rest trailed",
                  chan="Bharat Jhunjhunwala", video="PMkKSGUrznM", tfs=(1,), limits="L3", origin="moved+completed")

BJJ08_RR = 2.0                           # "minimum 2:1" (00:01, 07:51): half off there
BJJ08_PAUSE = 3                          # "one, two or three candles of consolidation" (03:17)
BJJ08_LOOK = 6                           # the strong candles among the last 6 closed candles of today (A)


def _bjj08_out(day, b, bars, i0, side, s_in, stop0, R):
    """(half, out): the first print at 2R books half (07:59); the rest's stop goes to the entry and is trailed: the best 5-minute close
    since the entry less 1R, never loosened (07:59; A: the plan's trail). Stopped before the target: (None, out)."""
    x = _spot_exit(day, i0, side, stop0, s_in + BJJ08_RR * side * R)
    if x is None or side * (float(day.spot[x]) - s_in) <= 0:
        return None, x
    stop, i_from, best = s_in, x, s_in
    for j, d in bars:
        if d <= i0:
            continue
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


def _bjj08_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A: moved from stocks / daily charts)
    if int((b.off < 0).sum()) < 12:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    big = _big(o, h, l, c)                             # a "strong candle" (A: the plan's momentum measure)
    sml = _small(o, c)                                 # a pause candle: small body (A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    st = None                                          # the live setup: side, the strong candle S, the pause so far (n, hi, lo)
    ptr, trades, busy, last = 0, 0, -1, None
    for i in range(bars[0][1], len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            return
        s = float(day.spot[i])
        if st is not None and st["n"] >= 1 and np.isfinite(s):
            side = st["side"]
            lvl, stop = (st["hi"], st["lo"]) if side > 0 else (st["lo"], st["hi"])
            if side * (s - lvl) > 0:                   # the first print beyond the pause: the entry (05:22); stop beyond its other end (05:33)
                st = None                              # one entry per range, also when a position hides it (A)
                risk = side * (s - stop)
                if risk > 0 and i > busy and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last):
                    i_half, i_out = _bjj08_out(day, b, bars, i, side, s, stop, risk)    # half at 2:1, the rest to cost and trailed (07:59); else the desk's 15:14
                    k = _atm_leg(ctx_, picks, "BJJ-08", day, i, side, i_out, risk, i_half=i_half)    # the current weekly ATM call / put (A)
                    if k is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
        while ptr < len(bars) and bars[ptr][1] <= i:   # candles closed by this print are known from the next print on
            j = bars[ptr][0]
            ptr += 1
            if st is not None:
                side = st["side"]
                far = st["lo"] if side > 0 else st["hi"]
                S = st["S"]
                if st["n"] >= 1 and side * (c[j] - far) < 0:    # a close beyond the pause's far end cancels it (A)
                    st = None
                elif bool(sml[j]) and h[j] <= h[S] and l[j] >= l[S] and st["n"] < BJJ08_PAUSE:   # small and inside the strong candle: a pause candle (03:17; A)
                    st["n"] += 1
                    st["hi"], st["lo"] = max(st["hi"], float(h[j])), min(st["lo"], float(l[j]))
                else:                                  # a 4th candle or any other candle ends the pause (A)
                    st = None
            if bool(big[j]) and int(b.off[j]) == 0:   # a strong candle: the move before the pause (03:00)
                side = 1 if c[j] > o[j] else (-1 if c[j] < o[j] else 0)
                if side:
                    cnt = sum(1 for q in range(max(0, j - BJJ08_LOOK + 1), j + 1)
                              if int(b.off[q]) == 0 and bool(big[q]) and side * (c[q] - o[q]) > 0)
                    if cnt >= 2:                       # at least 2 strong candles of its colour in the last 6 (A)
                        st = dict(side=side, S=j, n=0, hi=-np.inf, lo=np.inf)


bjj08, bjj08_x = _place2("BJJ-08")


# ── BJJ-09 Bharat Jhunjhunwala: shrinking candles into a level, a rejection candle, the first close beyond the pullback's trend line buys the ATM put (call at support), stop beyond the level, 1:2 ──
META_BJJ09 = dict(sid="BJJ-09", name="Fade a rally that loses momentum at resistance (5m): shrinking candles into the level, then a rejection candle and a close under the up-trendline buys the ATM put (support: call); stop beyond the level; 1:2",
                  chan="Bharat Jhunjhunwala", video="PMkKSGUrznM", tfs=(1,), limits="L3", origin="moved+completed")

BJJ09_LAPSE = 12                         # the setup lapses 12 candles after the touch (A)


def _bjj09_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    orb = _orb(day, 15)
    if prev is None or orb is None:
        return
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A: moved from stocks / daily charts)
    if int((b.off < 0).sum()) < 12:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    sml = _small(o, c)                                 # shrinking candles: body under the average body of the previous 10 (10:49; A)
    star = _star(o, h, l, c)                           # a shooting star (rejection, 10:55; A: the plan's pattern)
    ham = _hammer(o, h, l, c)
    eng = {-1: _engulf(o, h, l, c, -1), 1: _engulf(o, h, l, c, 1)}
    ist = _ist_min(day)
    bars = _closed_today(b)
    st = {1: None, -1: None}                           # per side: the live setup (touch bar, level, extreme, rejected?)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        for side in (-1, 1):                           # -1: a rally into resistance, buys the put; +1: a fall into support, buys the call
            s_ = st[side]
            if s_ is not None:
                s_["age"] += 1
                if s_["age"] > BJJ09_LAPSE:            # lapses after 12 candles (A)
                    s_ = st[side] = None
            if s_ is not None:
                ext = s_["ext"] = max(s_["ext"], float(h[j])) if side < 0 else min(s_["ext"], float(l[j]))
                if not s_["rej"]:
                    red, grn = c[j] < o[j], c[j] > o[j]
                    if side < 0:                       # rejection at resistance: a shooting star, a bearish engulfing, or a red candle closing under the previous low (10:55; A)
                        rej = bool(star[j]) or bool(eng[-1][j]) or (red and c[j] < l[j - 1])
                    else:                              # mirror at support: a hammer, a bullish engulfing, or a green candle closing over the previous high
                        rej = bool(ham[j]) or bool(eng[1][j]) or (grn and c[j] > h[j - 1])
                    if rej and j > s_["t"]:
                        s_["rej"] = True
                elif _tl_break(b, j, side):           # after the rejection: the first close beyond the pullback's trend line (13:21, 19:49; A: a close)
                    st[side] = None                    # the setup gives one entry (A)
                    stop = max(float(s_["lvl"]), ext) if side < 0 else min(float(s_["lvl"]), ext)   # just beyond the level and the candles at it (13:33; A)
                    s_in = float(c[j])
                    risk = side * (s_in - stop)
                    if risk > 0 and d > busy and not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):
                        i_out = _spot_exit(day, d, side, stop, s_in + side * 2 * risk)    # a NIFTY print at the stop or 1:2 (00:01; A); else the desk's 15:14
                        k = _atm_leg(ctx_, picks, "BJJ-09", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
                        if k is not None:
                            trades += 1
                            busy, last = (i_out if i_out is not None else len(day.t)), k
                    continue
            # a candle at the level after shrinking candles with a wick on the level's side (10:49, 12:46; A)
            if j >= 2 and all(int(b.off[q]) == 0 for q in range(j - 2, j + 1)) and bool(sml[j - 2:j + 1].all()):
                lv = [prev[0], orb[0]] if int(b.start[j]) >= T(9, 30) else [prev[0]]
                lv2 = [prev[1], orb[1]] if int(b.start[j]) >= T(9, 30) else [prev[1]]
                for L in (lv if side < 0 else lv2):
                    near = abs((h[j] if side < 0 else l[j]) - L) <= TOL * L
                    if not near:
                        continue
                    wick = any((h[q] - max(o[q], c[q])) >= abs(c[q] - o[q]) if side < 0 else (min(o[q], c[q]) - l[q]) >= abs(c[q] - o[q])
                               for q in range(j - 2, j + 1))
                    if wick:
                        st[side] = dict(t=j, lvl=L, ext=float(h[j]) if side < 0 else float(l[j]), rej=False, age=0)
                        break


bjj09, bjj09_x = _place2("BJJ-09")


# ── BJJ-10 Bharat Jhunjhunwala: a weak pullback in a trend of lower tops and bottoms, the first close under the pullback's rising trend line buys the ATM put (up trend: call), stop beyond the pullback, 1:2 ──
META_BJJ10 = dict(sid="BJJ-10", name="Ride the trend after a weak pullback (5m): in a down trend of lower tops and bottoms, small candles pull back; a close under the pullback's rising trend line buys the ATM put (up trend: call); stop beyond; 1:2",
                  chan="Bharat Jhunjhunwala", video="PMkKSGUrznM", tfs=(1,), limits="L3", origin="moved+completed")

BJJ10_RETR = 0.5                         # retraces at most 50% of the leg before it (19:05: 38.2 to 50; A)


def _bjj10_find(b, j, m, big, Hf, Lf, Of, Cf):
    """The weak-pullback setup at the closed candle j, in the space where the trend is DOWN (m = +1: a put; m = -1: the whole chart turned
    upside down, a call). Returns (stop in real prices, True) when candle j closes under the pullback's rising line (the candle before had
    not), else None. Tops = fractal highs, bottoms = fractal lows of that space; nothing after j is read."""
    tops = [(q, m * p) for q, p in _frac_list(b, j, m > 0)]     # newest first, confirmed by j (16:16: lower tops)
    bots = [(q, m * p) for q, p in _frac_list(b, j, m < 0)]     # lower bottoms
    if len(bots) < 2 or bots[0][1] >= bots[1][1]:               # the newest bottom is a lower bottom (16:16)
        return None
    qL, L0 = bots[0]
    if int(b.off[qL]) != 0 or j - qL < 3:               # the pullback = the candles since it, today's; 3 are needed for a line (A)
        return None
    before = [(q, p) for q, p in tops if q < qL]
    if len(before) < 2 or before[0][1] >= before[1][1]:         # a lower top is already there (16:16); this pullback is the second (17:40)
        return None
    Hb = before[0][1]
    if not Hb > L0:
        return None
    pb = range(qL + 1, j + 1)
    P = max(float(Hf[q]) for q in pb)                           # the pullback's highest point
    if (P - L0) > BJJ10_RETR * (Hb - L0):                       # retraces at most 50% of the leg before it (19:05; A)
        return None
    if any(Cf[q] > Of[q] and big[q] for q in pb):               # no big counter-candles: no strong candle of the pullback's colour (18:20; A: the plan's strong candle)
        return None
    low3 = [(q, m * p) for q, p in _frac_list(b, j - 1, m < 0, k=1) if q >= qL][:2]   # the pullback's lows (3-bar: five candles hold no two 5-bar ones) (A)
    if len(low3) < 2 or low3[0][1] <= low3[1][1]:               # the newer higher: a rising line (19:49)
        return None
    (q2, p2), (q1, p1) = low3
    v = lambda x: p1 + (p2 - p1) / (q2 - q1) * (x - q1)         # noqa: E731
    if Cf[j] < v(j) and Cf[j - 1] >= v(j - 1):                  # the candle closes under the line, the one before had not (19:49; A: a close)
        return (P if m > 0 else -P), True
    return None


def _bjj10_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A: moved from stocks / daily charts)
    if int((b.off < 0).sum()) < 12:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    big = _big(o, h, l, c)                             # a big candle (A: the plan's momentum measure)
    sp = {1: (h, l, o, c), -1: (-l, -h, -o, -c)}       # m = +1: as is (down trend, put); m = -1: turned over (up trend, call)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        for m in (1, -1):
            r = _bjj10_find(b, j, m, big, *sp[m])
            if r is None:
                continue
            side = -m                                  # m = +1 (down trend): the put
            stop, s_in = float(r[0]), float(c[j])
            risk = side * (s_in - stop)                # a put: the pullback's high less the entry
            if risk > 0 and d > busy and not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):
                i_out = _spot_exit(day, d, side, stop, s_in + side * 2 * risk)    # a NIFTY print beyond the pullback (19:49; A) or 1:2 (20:02; A); else the desk's 15:14
                k = _atm_leg(ctx_, picks, "BJJ-10", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
                if k is not None:
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k
            break


bjj10, bjj10_x = _place2("BJJ-10")


# ── BJJ-11 Bharat Jhunjhunwala: a strong retracement against a trend, a weak pullback up into its resistance zone, the first print under the pullback's rising line buys the ATM put (mirror: call), stop at the resistance, 1:2 ──
META_BJJ11 = dict(sid="BJJ-11", name="Trend change after a strong retracement (5m): a deep retracement of big candles in a trend, then a weak pullback into a resistance; a close under its rising trend line buys the ATM put (mirror: call); stop beyond; 1:2",
                  chan="Bharat Jhunjhunwala", video="PMkKSGUrznM", tfs=(1,), limits="L3", origin="moved+completed")

BJJ11_DEEP = 0.5                         # the retracement falls at least half of the up-leg before it (22:33; A)
BJJ11_STRONG = 2                         # made of at least 2 strong candles (23:16; A)


def _bjj11_find(b, j, m, big, Hf, Lf, Of, Cf):
    """The strong-retracement / weak-pullback setup known at the closed candle j, in the space where the earlier trend is UP and the
    retracement is a fall (m = +1: the pullback sells, a put; m = -1: the chart turned upside down, a call). Returns (stop, q1, p1, slope):
    the stop at the resistance and the pullback's rising line p1 + slope x (candle - q1), else None. Nothing after j is read."""
    tops = [(q, m * p) for q, p in _frac_list(b, j, m > 0)]     # fractal highs of that space, newest first
    bots = [(q, m * p) for q, p in _frac_list(b, j, m < 0)]
    if len(tops) < 2:
        return None
    qT, T = max(tops[:3], key=lambda x: (x[1], x[0]))           # the top the retracement starts from: the highest of the newest three
    if int(b.off[qT]) != 0 or j - qT < 6 or float(Hf[qT + 1:j + 1].max()) > Hf[qT]:   # today's; no higher high since
        return None
    seg = Lf[qT + 1:j + 1]
    qL = qT + 1 + int(np.argmin(seg))                           # the retracement's low
    if j - qL < 3:                                              # a pullback of 3 candles at least, for a trend line (A)
        return None
    older = [(q, p) for q, p in tops if q < qT]
    lows0 = [(q, p) for q, p in bots if q < qT]
    if not older or not older[0][1] < T or len(lows0) < 2 or not lows0[0][1] > lows0[1][1]:   # the trend before: higher tops and higher bottoms (21:53; A)
        return None
    D = T - float(Lf[qL])                                       # the retracement
    if D < BJJ11_DEEP * (T - lows0[0][1]):                      # deep: at least half of the last up-leg (22:33; A)
        return None
    run = [(qT, T)]                                             # the run of higher tops: every earlier pullback of this trend must be smaller (21:53; A)
    for q, p in older:
        if p < run[-1][1]:
            run.append((q, p))
        else:
            break
    for (qa, pa), (qb, _pb) in zip(run[1:], run[:-1]):
        if not D > pa - float(Lf[qa:qb + 1].min()):
            return None
    strong = [q for q in range(qT + 1, qL + 1) if big[q] and Cf[q] < Of[q]]
    if len(strong) < BJJ11_STRONG:                              # big candles (23:16; A)
        return None
    # the resistance zones: where the strong fall began (23:52, "nanbar van"; A: its first big candle, low to high) and the gaps it left
    # (24:00 - 24:11; A: three candles of which the first's low lies above the third's high)
    zones = [(float(Lf[strong[0]]), float(Hf[strong[0]]))]
    zones += [(float(Hf[q + 1]), float(Lf[q - 1])) for q in range(qT + 1, qL) if Lf[q - 1] > Hf[q + 1]]
    pb = range(qL + 1, j + 1)
    if any(Cf[q] > Of[q] and big[q] for q in pb):               # a weak pullback: no big candle of the pullback's colour in it (24:41, 32:42; A)
        return None
    P = max(float(Hf[q]) for q in pb)
    tol = TOL * abs(P)
    held = [zh for zl, zh in zones if zl - tol <= P <= zh + tol]
    if not held:                                                # price comes into the zone and stops in it (23:52, 25:55)
        return None
    low3 = [(q, m * p) for q, p in _frac_list(b, j, m < 0, k=1) if q >= qL][:2]   # the pullback's lows, 3-bar (A)
    if len(low3) < 2 or low3[0][1] <= low3[1][1]:               # the newer higher: a rising line (26:05, 32:42)
        return None
    (q2, p2), (q1, p1) = low3
    return max(min(held), P), q1, p1, (p2 - p1) / (q2 - q1)     # the stop at the zone's top, over the pullback's high (26:05, 32:59; A: no buffer)


def _bjj11_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A: moved from stocks / daily charts)
    if int((b.off < 0).sum()) < 12:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    big = _big(o, h, l, c)                             # a big candle (A: the plan's momentum measure)
    sp = {1: (h, l, o, c), -1: (-l, -h, -o, -c)}       # m = +1: as is (retracement down, put); m = -1: turned over (call)
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    ptr, st, hf = 0, {1: None, -1: None}, {1: -np.inf, -1: -np.inf}
    trades, busy, last, prev, kp = 0, -1, None, float("nan"), -1
    for i in range(bars[0][1] + 1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            return
        if ptr < len(bars) and bars[ptr][1] < i:       # a candle has closed: the setup as known at that close
            while ptr < len(bars) and bars[ptr][1] < i:
                ptr += 1
            for m in (1, -1):
                st[m], hf[m] = _bjj11_find(b, bars[ptr - 1][0], m, big, *sp[m]), -np.inf
        s = float(day.spot[i])
        if not np.isfinite(s):
            continue
        k = bars[ptr - 1][0] + 1                       # the number of the candle still forming: the line is read there
        for m in (1, -1):
            if st[m] is None:
                continue
            S, q1, p1, g = st[m]
            if m * s < p1 + g * (k - q1) and np.isfinite(prev) and m * prev >= p1 + g * (kp - q1):   # as soon as the line breaks (26:05, 32:59): the first print under it, the print before was not
                side = -m                              # m = +1: the put
                stop = m * max(S, hf[m])
                risk = side * (s - stop)
                if risk > 0 and i > busy and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last):
                    i_out = _spot_exit(day, i, side, stop, s + side * 2 * risk)    # a NIFTY print at the stop (26:05) or 1:2 (20:02); else the desk's 15:14
                    kk = _atm_leg(ctx_, picks, "BJJ-11", day, i, side, i_out, risk)    # the current weekly ATM call / put (A)
                    if kk is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), kk
                break
        for m in (1, -1):
            hf[m] = max(hf[m], m * s)                  # the forming candle's prints belong to the pullback's high
        prev, kp = s, k


bjj11, bjj11_x = _place2("BJJ-11")


# ── BJJ-12 Bharat Jhunjhunwala: Ichimoku Tenkan / Kijun cross with the cloud on NIFTY 5 minutes. Call: bullish cross with the close above the cloud, then the first close over the swing high buys the call, stop under the cross, out on the negative cross. Put: bearish cross with the close below the cloud buys the put at once, stop over the cloud, out when price closes over Kijun ──
META_BJJ12 = dict(sid="BJJ-12", name="Ichimoku Tenkan/Kijun cross with the cloud (5m): a bullish cross above the cloud then a close over the swing high buys the call, stop under the cross, out on the negative cross; a bearish cross below the cloud buys the put, stop over the cloud, out over Kijun",
                  chan="Bharat Jhunjhunwala", video="QClj7uQ8hqo", tfs=(1,), limits="L3", origin="moved+completed")


def _bjj12_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A); two earlier sessions give the 52 + 26 candles the cloud needs
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    ten, kij, ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)   # the default 9 / 26 / 52 / 26 (A)
    top, bot = np.fmax(ca, cb), np.fmin(ca, cb)        # the cloud at each candle as plotted
    pend = None                                        # the armed bullish cross: (swing high S, stop)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1 or not all(np.isfinite(x) for x in (ten[j], kij[j], ten[j - 1], kij[j - 1], top[j], bot[j])):
            continue
        if pend is not None and (ten[j] < kij[j] or c[j] <= top[j]):    # the negative cross or a close back in the cloud cancels the set-up (04:25; A)
            pend = None
        if pend is not None and c[j] > pend[0] and d > busy:    # the first close over the swing high above the cross (04:08; A: a close)
            side, stop, s_in = 1, pend[1], float(c[j])
            risk = side * (s_in - stop)
            pend = None                                # the set-up is used (A)
            if risk > 0 and not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C") == last):    # the desk cannot buy back a contract in the minute its sale fills
                i_ind = _next_close(bars, n, lambda q: ten[q] < kij[q])     # out on the negative cross, read at a candle's close (04:25; A)
                i_stop = _spot_exit(day, d, side, stop, None, upto=i_ind)   # a NIFTY print under the cross area (04:17)
                i_out = i_stop if i_stop is not None else i_ind             # no target: his own exit stands
                k_ = _atm_leg(ctx_, picks, "BJJ-12", day, d, side, i_out, risk)    # the current weekly ATM call (A)
                if k_ is not None:
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k_
                continue
        if ten[j] > kij[j] and ten[j - 1] <= kij[j - 1] and c[j] > top[j]:    # a bullish cross with the close above the cloud (09:05; A: the candle's close)
            sw = [v for q, v in _frac_list(b, j, True) if int(b.off[q]) == 0 and v > c[j]]    # the swing high above the cross: today's newest confirmed fractal high above the close (04:08; A)
            S = sw[0] if sw else max(float(h[q]) for q in range(max(0, j - 4), j + 1) if int(b.off[q]) == 0)    # none: the highest high of today's last 5 closed candles (A)
            pend = (float(S), float(min(l[j], l[j - 1])))    # the stop just under the cross: the lowest low of the crossing candle and the one before (04:17; A)
        if ten[j] < kij[j] and ten[j - 1] >= kij[j - 1] and c[j] < bot[j] and d > busy:    # a bearish cross with the close below the cloud: in at once (19:22; A: at that close)
            side, stop, s_in = -1, float(top[j]), float(c[j])    # the stop over the cloud (19:34; A: its top)
            risk = side * (s_in - stop)
            if risk > 0 and not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "P") == last):
                i_ind = _next_close(bars, n, lambda q: c[q] > kij[q])       # out when price goes over the middle line, read at a candle's close (19:34; A)
                i_stop = _spot_exit(day, d, side, stop, None, upto=i_ind)
                i_out = i_stop if i_stop is not None else i_ind
                k_ = _atm_leg(ctx_, picks, "BJJ-12", day, d, side, i_out, risk)
                if k_ is not None:
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k_


bjj12, bjj12_x = _place2("BJJ-12")


# ── BJJ-13 Bharat Jhunjhunwala: Ichimoku cloud breakout on NIFTY 5 minutes: the candle that closes above (below) the cloud buys the call (put) at its close, stop just beyond the cloud, out when a candle closes under (over) Tenkan ──
META_BJJ13 = dict(sid="BJJ-13", name="Ichimoku cloud breakout (5m): the first candle closing above the cloud buys the call at its close (closing below: the put); stop just beyond the cloud; out when a candle closes under Tenkan (over for the put)",
                  chan="Bharat Jhunjhunwala", video="QClj7uQ8hqo", tfs=(1,), limits="L3", origin="moved+completed")


def _bjj13_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A); two earlier sessions give the 52 + 26 candles the cloud needs
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    ten, kij, ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)   # the default 9 / 26 / 52 / 26 (A)
    top, bot = np.fmax(ca, cb), np.fmin(ca, cb)        # the cloud at each candle as plotted
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1 or d <= busy or not all(np.isfinite(x) for x in (top[j], bot[j], top[j - 1], bot[j - 1], ten[j])):
            continue
        # the breakout candle: this close beyond the cloud, the previous close not (22:38, 26:34; A: the crossing, the day's first candle compares with the previous session's last)
        if c[j] > top[j] and c[j - 1] <= top[j - 1]:
            side, stop = 1, float(bot[j])              # stop just under the cloud (22:38; A: its bottom edge, no margin is named)
        elif c[j] < bot[j] and c[j - 1] >= bot[j - 1]:
            side, stop = -1, float(top[j])             # stop just over the cloud (27:58; A: its top edge)
        else:
            continue
        s_in = float(c[j])                             # in at the closing of the breakout candle (22:38)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_ind = _next_close(bars, n, lambda q: side * (c[q] - ten[q]) < 0)    # the Tenkan trail: out when a candle closes under (put: over) it (29:34; A: a close)
        i_stop = _spot_exit(day, d, side, stop, None, upto=i_ind)             # a NIFTY print through the cloud edge; no target (his own trail stands)
        i_out = i_stop if i_stop is not None else i_ind
        k_ = _atm_leg(ctx_, picks, "BJJ-13", day, d, side, i_out, risk)       # the current weekly ATM call / put (A)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


bjj13, bjj13_x = _place2("BJJ-13")


# ── BJJ-14 Bharat Jhunjhunwala: Ichimoku re-entry on NIFTY 5 minutes: price above the cloud falls back to the Tenkan / Kijun zone and bounces up: the call at the bounce candle's close (below the cloud and a pullback into the zone: the put); stop the candle's other end, 1:2 ──
META_BJJ14 = dict(sid="BJJ-14", name="Ichimoku re-entry (5m): price above the cloud falls back between Tenkan and Kijun and bounces up: buy the call at the bounce close (below the cloud and a pullback into the zone: the put); stop the candle's other end; 1:2",
                  chan="Bharat Jhunjhunwala", video="QClj7uQ8hqo", tfs=(1,), limits="L3", origin="moved+completed")


def _bjj14_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A); two earlier sessions give the 52 + 26 candles the cloud needs
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    ten, kij, ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)   # the default 9 / 26 / 52 / 26 (A)
    top, bot = np.fmax(ca, cb), np.fmin(ca, cb)        # the cloud at each candle as plotted
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1 or d <= busy or not all(np.isfinite(x) for x in (top[j], bot[j], top[j - 1], bot[j - 1], ten[j], kij[j])):
            continue
        hi_z, lo_z = max(ten[j], kij[j]), min(ten[j], kij[j])    # the zone between the two lines (32:17)
        # long: price above the cloud (the previous close and this whole candle), it comes back to the zone (low reaches the nearer line) and bounces: closes back above both lines (30:07, 32:17; A)
        if c[j - 1] > top[j - 1] and l[j] > top[j] and l[j] <= hi_z and c[j] > hi_z:
            side, stop = 1, float(l[j])                # no stop is given: the candle's other end (A)
        # short: price under the cloud, the pullback goes into the zone (its high reaches the nearer line) and falls back under both lines (32:58; A)
        elif c[j - 1] < bot[j - 1] and h[j] < bot[j] and h[j] >= lo_z and c[j] < lo_z:
            side, stop = -1, float(h[j])
        else:
            continue
        s_in = float(c[j])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)    # a print at the candle's other end, or 1:2 (A: he gives no exit); else the desk's 15:14
        k_ = _atm_leg(ctx_, picks, "BJJ-14", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


bjj14, bjj14_x = _place2("BJJ-14")


# ── BKM-02 Bazaar Ke Mahir: Ichimoku 9/26/52/26 on NIFTY 5 minutes: after the conversion line crosses the base line, the first candle closing beyond the cloud with the lagging span beyond price buys the call (put); stop beyond the cloud, 1:2 ──
META_BKM02 = dict(sid="BKM-02", name="Ichimoku (9/26/52/26) on 5 minutes: after the conversion line crosses the base line, the first candle closing beyond the cloud with the lagging span beyond price buys the call (mirror put); stop beyond the cloud, 1:2",
                  chan="Bazaar Ke Mahir", video="tPxdzR8n2-o", tfs=(1,), limits="L3", origin="completed")

BKM02_BACK = 26                          # the lagging span sits 26 candles back (09:20)


def _bkm02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # 5 minutes (A); two earlier sessions give the 52 + 26 candles the cloud needs
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    ten, kij, ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)   # the default 9 / 26 / 52 / 26 (03:45)
    top, bot = np.fmax(ca, cb), np.fmin(ca, cb)        # the cloud at each candle: the spans computed 26 candles earlier
    n = len(c)
    state = np.zeros(n, int)                           # the side of the latest conversion / base cross at or before each candle (12:50, 13:30)
    cid = np.full(n, -1, int)                          # which cross that is
    cur, k = 0, -1
    for j in range(1, n):
        if np.isfinite(ten[j]) and np.isfinite(kij[j]) and np.isfinite(ten[j - 1]) and np.isfinite(kij[j - 1]):
            if ten[j] > kij[j] and ten[j - 1] <= kij[j - 1]:
                cur, k = 1, k + 1
            elif ten[j] < kij[j] and ten[j - 1] >= kij[j - 1]:
                cur, k = -1, k + 1
        state[j], cid[j] = cur, k
    used = set()                                       # one entry per cross (A)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < BKM02_BACK or d <= busy or not (np.isfinite(top[j]) and np.isfinite(bot[j])):
            continue
        side = int(state[j])
        if side == 0 or int(cid[j]) in used:
            continue
        # the lagging span beyond the candle 26 back, a close beyond the cloud, after the cross: all three (18:27)
        if side * (c[j] - (h[j - BKM02_BACK] if side > 0 else l[j - BKM02_BACK])) <= 0:    # (A: above that candle's high / below its low)
            continue
        edge = top[j] if side > 0 else bot[j]          # the cloud's near edge: the close must be beyond it (17:46)
        if side * (c[j] - edge) <= 0:
            continue
        far = bot[j] if side > 0 else top[j]           # the stop beyond the cloud (21:16, 'aggressive' first); his 'little buffer' has no size, so the edge itself (A)
        s_in = float(c[j])
        stop = float(far)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        used.add(int(cid[j]))
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)    # a print at the stop, or 1:2 (21:23); else the desk's 15:14
        k_ = _atm_leg(ctx_, picks, "BKM-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


bkm02, bkm02_x = _place2("BKM-02")


# ── BTI-02 The Brain Titans: Ichimoku cloud trend change on NIFTY 5 minutes: a close through the cloud, then a pullback rejected by the cloud and a close back beyond it buys the put (call); stop the candle's end, 1:2 ──
META_BTI02 = dict(sid="BTI-02", name="Ichimoku (9/26/52) cloud trend change on 5 minutes: a close through the cloud, then a pullback rejected by the cloud and a close back beyond it buys the put (mirror: call); stop the candle's end, 1:2",
                  chan="The Brain Titans", video="HUB9PSBudwM", tfs=(1,), limits="L3", origin="moved+completed")


def _bti02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A); two earlier sessions give the 52 + 26 candles the cloud needs
    if int((b.off < 0).sum()) < 78:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    _t, _k, ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)   # default 9 / 26 / 52 / 26 (A)
    top, bot = np.fmax(ca, cb), np.fmin(ca, cb)        # the cloud at each candle: spans computed 26 candles earlier
    n = len(c)
    out = np.zeros(n, int)                             # the side of the LAST close outside the cloud before each candle (A)
    cur = 0
    for j in range(n):
        out[j] = cur
        if np.isfinite(top[j]) and np.isfinite(bot[j]):
            cur = 1 if c[j] > top[j] else -1 if c[j] < bot[j] else cur
    ist = _ist_min(day)
    pend = None                                        # (side, cross candle): the setup waiting for its rejection
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if not (np.isfinite(top[j]) and np.isfinite(bot[j])):
            continue
        if pend is not None:
            side = pend
            # the cancel: a close back through the OTHER edge (above the top for the put setup, under the bottom for the call) (A)
            if (side < 0 and c[j] > top[j]) or (side > 0 and c[j] < bot[j]):
                pend = None
            else:
                # the rejection: it comes back to the near edge (within 0.05%) and closes back beyond it (03:34 'comes back down'; A: close)
                if side < 0:
                    rej = h[j] >= bot[j] * (1 - TOL) and c[j] < bot[j]
                else:
                    rej = l[j] <= top[j] * (1 + TOL) and c[j] > top[j]
                if rej:
                    pend = None                        # the setup is used, a trade or not (A)
                    stop = float(h[j]) if side < 0 else float(l[j])    # the rejection candle's other end (A)
                    s_in = float(c[j])
                    risk = side * (s_in - stop)
                    if risk > 0 and d > busy and not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):
                        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # a print beyond the stop, or 1:2 (A); else 15:14
                        k = _atm_leg(ctx_, picks, "BTI-02", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
                        if k is not None:
                            trades += 1
                            busy, last = (i_out if i_out is not None else len(day.t)), k
                    continue
        # the cross (03:13): this close is through the cloud, the last close outside it was on the other side (A)
        if c[j] < bot[j] and out[j] > 0:
            pend = -1                                  # a trend change down: wait for the pullback and the rejection (03:23, 03:52)
        elif c[j] > top[j] and out[j] < 0:
            pend = 1                                   # the mirror (03:49)


bti02, bti02_x = _place2("BTI-02")


# ── BTI-03 The Brain Titans: Ichimoku cloud edge as support / resistance on NIFTY 5 minutes: a touch of the near edge that closes back on the same side buys the call (put); stop the candle's end, 1:2 ──
META_BTI03 = dict(sid="BTI-03", name="Ichimoku (9/26/52) cloud edge as support / resistance on 5 minutes: above the cloud a candle touching its upper edge and closing above buys the call (below: touching the lower edge and closing below buys the put); stop the candle's end, 1:2",
                  chan="The Brain Titans", video="HUB9PSBudwM", tfs=(1,), limits="L3", origin="moved+completed")


def _bti03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A); two earlier sessions give the 52 + 26 candles the cloud needs
    if int((b.off < 0).sum()) < 78:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    _t, _k, ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)   # default 9 / 26 / 52 / 26 (A)
    top, bot = np.fmax(ca, cb), np.fmin(ca, cb)        # the cloud at each candle: spans computed 26 candles earlier
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1 or d <= busy or not _fin(top[j], bot[j], top[j - 1], bot[j - 1]):
            continue
        # above the cloud (01:17): the candle before closed above its upper edge; this one touches the edge (low within 0.05% of it or
        # lower) and closes back above it (02:37, 02:42; A: the close is the entry). Below the cloud (02:52): the mirror at the lower edge.
        if c[j - 1] > top[j - 1] and l[j] <= top[j] * (1 + TOL) and c[j] > top[j]:
            side = 1
        elif c[j - 1] < bot[j - 1] and h[j] >= bot[j] * (1 - TOL) and c[j] < bot[j]:
            side = -1
        else:
            continue
        stop = float(l[j]) if side > 0 else float(h[j])    # the bounce candle's other end (A)
        s_in = float(c[j])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # a print beyond the stop, or 1:2 (A); else 15:14
        k = _atm_leg(ctx_, picks, "BTI-03", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


bti03, bti03_x = _place2("BTI-03")


# ── BTI-04 The Brain Titans: inside bar after a level breakout, NIFTY 5 minutes: the next candle after the inside bar closing beyond the mother's high (low) buys the ATM call (put); stop the mother's other end, 1:2 ──
META_BTI04 = dict(sid="BTI-04", name="Inside bar after a level breakout, NIFTY 5 minutes: the breakout candle is the mother, the next candle sits inside it, and the candle after that closing above the mother's high buys the ATM call; stop the mother's low, target 1:2 (put: mirror)",
                  chan="The Brain Titans", video="J25IYlUIpqM", tfs=(1,), limits="L3", origin="completed")


def _bti04_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    orb = _orb(day, 15)
    if prev is None:
        return
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (05:17 chart; A)
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    ins = _inside(h, l)                                # inside bar: high <= the mother's high, low >= the mother's low (04:58)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 2 or not ins[j - 1]:                    # the candle before this one is the inside bar of the mother j - 2
            continue
        m = j - 2
        side = 0
        for sd in (1, -1):
            # the mother: a green (red) candle that closes through a level (04:16; A: previous day's high / low, and the 09:15-09:30
            # high / low once that range is over, i.e. for mothers starting 09:30 on), the close before it not yet beyond it
            lv = [prev[0] if sd > 0 else prev[1]]
            if orb is not None and int(b.start[m]) >= T(9, 30):
                lv.append(orb[0] if sd > 0 else orb[1])
            if sd * (c[m] - o[m]) > 0 and any(sd * (c[m] - v) > 0 and (m == 0 or sd * (c[m - 1] - v) <= 0) for v in lv):
                # the next candle's close beyond the mother's high (low) (05:38)
                if sd * (c[j] - (h[m] if sd > 0 else l[m])) > 0:
                    side = sd
        if not side:
            continue
        stop = float(l[m]) if side > 0 else float(h[m])    # the mother candle's other end (05:50)
        s_in = float(c[j])
        risk = side * (s_in - stop)
        if not risk > 0 or d <= busy:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # a print beyond the stop, or 1:2 (A); else 15:14
        k = _atm_leg(ctx_, picks, "BTI-04", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


bti04, bti04_x = _place2("BTI-04")


# ── BTI-05 The Brain Titans: double top / bottom on NIFTY 5 minutes: after the neckline breaks, the return to it with a rejection candle; its close buys the put (call); stop its far end, 1:2 ──
META_BTI05 = dict(sid="BTI-05", name="Double top / bottom, NIFTY 5 minutes: after the neckline breaks, wait for price to come back to it and show a rejection candle; its close enters (put at a top, call at a bottom); stop the candle's far end, target 1:2",
                  chan="The Brain Titans", video="J25IYlUIpqM", tfs=(1,), limits="L3", origin="completed")


def _bti05_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (A)
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    rej = {-1: _star(o, h, l, c) | _engulf(o, h, l, c, -1),      # a rejection pattern at the top: shooting star or bearish engulfing (06:43; A)
           1: _hammer(o, h, l, c) | _engulf(o, h, l, c, 1)}      # at the bottom: hammer or bullish engulfing (A)
    ist = _ist_min(day)
    pat = {}                                           # side -> [neckline, fractal bar q2, bar of the neckline break or None]
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        for side in (-1, 1):
            # a double top (bottom): the two newest confirmed fractal highs (lows) of today within 0.15% of each other (A, plan default);
            # it is registered at the candle that confirms the second one; the neckline = the lowest low (highest high) between them
            fr = [(q, v) for q, v in _frac_list(b, j, side < 0)[:2] if int(b.off[q]) == 0]
            if len(fr) == 2 and fr[0][0] + 2 == j:
                (q2, p2), (q1, p1) = fr
                if abs(p2 - p1) <= 0.0015 * 0.5 * (p1 + p2):
                    seg = slice(q1, q2 + 1)
                    pat[side] = [float(l[seg].min()) if side < 0 else float(h[seg].max()), q2, None]
                    # the neckline is broken by a close beyond it (06:33; A: a close); closes already known since the second fractal
                    for jj in range(q2 + 1, j + 1):
                        if (c[jj] < pat[side][0]) if side < 0 else (c[jj] > pat[side][0]):
                            pat[side][2] = jj
                            break
                    continue
            p = pat.get(side)
            if p is None:
                continue
            nl = p[0]
            if p[2] is None:
                if (c[j] < nl) if side < 0 else (c[j] > nl):
                    p[2] = j                           # the break itself is no entry (06:36)
                continue
            if p[2] >= j:
                continue
            # a close back beyond the neckline (above it for a top) cancels the set-up (A)
            if (c[j] > nl) if side < 0 else (c[j] < nl):
                del pat[side]
                continue
            near = (h[j] >= nl * (1 - TOL)) if side < 0 else (l[j] <= nl * (1 + TOL))     # back to the neckline within 0.05% (06:43; A)
            if not (near and rej[side][j]):
                continue
            del pat[side]                              # the set-up is used, a trade or not (A)
            stop = float(h[j]) if side < 0 else float(l[j])    # the signal candle's other end (A)
            s_in = float(c[j])
            risk = side * (s_in - stop)
            if not risk > 0 or d <= busy:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # a print beyond the stop, or 1:2 (A); else 15:14
            k = _atm_leg(ctx_, picks, "BTI-05", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            break                                      # one position at a time: the other side's set-up waits (A)


bti05, bti05_x = _place2("BTI-05")


# ── BTI-06 The Brain Titans: shrinking candles with wicks into a level, then a doji there, NIFTY 5 minutes: the doji's close buys the ATM put (call at a support); stop the doji's far end, 1:2 ──
META_BTI06 = dict(sid="BTI-06", name="Shrinking candles with upper wicks into a resistance followed by a doji there, NIFTY 5 minutes: the doji's close buys the ATM put (support: call); stop the doji's far end, target 1:2",
                  chan="The Brain Titans", video="J25IYlUIpqM", tfs=(1,), limits="L3", origin="completed")


def _bti06_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    orb = _orb(day, 15)
    if prev is None or orb is None:
        return
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A); the earlier session feeds the 10-candle average body
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    dj = _doji(o, h, l, c) & (h > l)                   # the doji: body at most 10% of its range (08:02; A)
    body = np.abs(c - o)
    uw, lw = h - np.maximum(o, c), np.minimum(o, c) - l
    lv_hi, lv_lo = [prev[0], orb[0]], [prev[1], orb[1]]    # resistance / support: previous day's high / low, 09:15-09:30 high / low (A)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 3 or d <= busy or not dj[j] or int(b.off[j - 3]) != 0:    # the three candles before the doji are today's (A)
            continue
        if not body[j - 2] > body[j - 1] > body[j]:    # the bodies get smaller and smaller into the level (06:58, 07:27; A: the two candles before the doji and the doji itself)
            continue
        side = 0
        for sd in (-1, 1):
            wick = uw if sd < 0 else lw
            if not any(wick[q] >= body[q] and wick[q] > 0 for q in (j - 3, j - 2, j - 1)):    # long wicks away from the level (07:47; A: wick >= body)
                continue
            edge = float(h[j]) if sd < 0 else float(l[j])
            for v in (lv_hi if sd < 0 else lv_lo):     # at the level: the doji's high (low) within 0.05% of it (08:02; A)
                if abs(edge - v) <= v * TOL :
                    side = sd                          # a doji at a resistance (sd -1): put; at a support (sd +1): call (08:02)
        if not side:
            continue
        stop = float(h[j]) if side < 0 else float(l[j])    # the doji's other end (A)
        s_in = float(c[j])                             # its close enters (08:02; A)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # a print beyond the stop, or 1:2 (A); else 15:14
        k = _atm_leg(ctx_, picks, "BTI-06", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


bti06, bti06_x = _place2("BTI-06")


# ── BTR-01 Base trader: a strong move back into an old support with a bullish candle buys the ATM call (resistance, bearish candle: put), not on lower highs, stop beyond the zone, target the swing high ──
META_BTR01 = dict(sid="BTR-01", name="Price action at an old support: return to the area with a strong move and a bullish candle buys the call (resistance, bearish candle: put); not when price comes in on lower highs; stop just beyond the zone; target the swing high",
                  chan="Base trader", video="a_pOaE2of0k", tfs=(1,), limits="L3", origin="completed")


def _btr01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # his NIFTY 50 5-minute chart (00:43)
    if int((b.off < 0).sum()) < 12:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    atr = _atr14(b)
    pat = {1: _hammer(o, h, l, c) | _engulf(o, h, l, c, 1), -1: _star(o, h, l, c) | _engulf(o, h, l, c, -1)}   # a bullish (bearish) candle: a hammer / engulfing, the plan's standard ones (01:23, 07:36; A)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        for side in (1, -1):
            lv = _frac_list(b, j - 1, side < 0)[:2]    # an old support (resistance): the two newest confirmed 5-bar fractal lows (highs) of the chart (07:22; A)
            if not lv or not bool(pat[side][j]):
                continue
            hit = [p for _q, p in lv if _touches(h[j], l[j], p, side) and side * (c[j] - p) > 0]   # the candle came back into the zone and closed on the support's side of the level (07:36; A)
            if not hit:
                continue
            if not _moved(b, atr, j, -side):           # it comes back with a strong move: the sharp move into the area (07:36; A: 2 x ATR over 10 candles)
                continue
            fr = _frac_list(b, j - 1, side > 0)[:2]    # lower highs into a support (higher lows into a resistance): weak buyers (sellers), no trade (07:59)
            if len(fr) == 2 and side * (fr[0][1] - fr[1][1]) < 0:
                continue
            lvl = hit[0]
            stop = lvl * (1 - side * TOL)              # a little beyond the zone: the zone's far edge, 0.05% (09:13; A)
            s_in = float(c[j])
            risk = side * (s_in - stop)
            if not risk > 0:
                continue
            sw = [p for _q, p in _frac_list(b, j, side > 0) if side * (p - s_in) > 0][:1]   # the first target: the previous swing high (low), the newest confirmed fractal beyond the entry (07:22; A)
            tgt = sw[0] if sw else s_in + side * 2 * risk      # none: the plan's 1:2 (A)
            if d > busy and not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):
                i_out = _spot_exit(day, d, side, stop, tgt)    # a NIFTY print at the stop or the swing; else the desk's 15:14
                k = _atm_leg(ctx_, picks, "BTR-01", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
                if k is not None:
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k
            break


btr01, btr01_x = _place2("BTR-01")


# ── CAR-01 The Chartistt: the 0.6 Fibonacci level of the last fractal swing broken by a 5-minute close, stop the signal candle's other end, 1:2 ──
META_CAR01 = dict(sid="CAR-01", name="Fibonacci 0.6 break on NIFTY 5 minutes: after a fractal down-swing a candle closes above its 0.6 retracement level (call); after an up-swing one closes below it (put); stop signal candle's other end, 1:2",
                  chan="The Chartistt", video="OhU2uOwnJz4", tfs=(1,), limits="L3", origin="completed")

CAR01_LEVEL = 0.6                        # the level he trades (35:57)


def _car01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A); the previous session's swings count (A)
    bars, ist = _closed_today(b), _ist_min(day)
    used = set()                                       # one entry per swing (A)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1:
            continue
        hi, lo = _frac_list(b, j, True)[:1], _frac_list(b, j, False)[:1]    # the newest confirmed fractal high and low (A), wick to wick (13:08)
        if not hi or not lo:
            continue
        (qh, ph), (ql, pl) = hi[0], lo[0]
        if ql > qh:                                    # a down-swing: the high, then a later low (16:52): its level is resistance, a close above it buys (35:57)
            side, lvl = 1, pl + CAR01_LEVEL * (ph - pl)
        else:                                          # an up-swing: the low, then a later high (16:46): its level is support, a close below it sells (mirror)
            side, lvl = -1, ph - CAR01_LEVEL * (ph - pl)
        c = float(b.c[j])
        if side * (c - lvl) <= 0 or side * (float(b.c[j - 1]) - lvl) > 0:   # the crossing candle: this close beyond the level, the one before not
            continue
        if (qh, ql) in used:
            continue
        used.add((qh, ql))
        stop = float(b.l[j]) if side > 0 else float(b.h[j])    # the signal candle's other end (23:22; A)
        risk = side * (c - stop)
        if not risk > 0 or d <= busy:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + 2 * side * risk)    # 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "CAR-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


car01, car01_x = _place2("CAR-01")


# ── COI-01 CoinSwitch: a swing low swept, the falling trend line broken, the close of a bullish candle with EMA 9 > 13 > 21 > 55 buys the ATM call at its close, stop its low, 1:2 (mirror: put) ──
META_COI01 = dict(sid="COI-01", name="Liquidity sweep + trendline + EMAs 9/13/21/55 on 5 minutes: after a swing low is swept and the falling trendline broken, the close of the candle where 9>13>21>55 are stacked buys the ATM call; stop its low; 1:2 (mirror put)",
                  chan="CoinSwitch", video="aXgVxEL4q8Y", tfs=(1,), limits="L3", origin="moved+completed")


def _coi01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # his 5-minute chart (title, 1:12; A)
    if int((b.off < 0).sum()) < 60:                    # the EMA 55 warms up on the earlier sessions
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    e9, e13, e21, e55 = (I.ema(b.c, n) for n in (9, 13, 21, 55))     # the four EMAs (04:12)
    stack = {1: (e9 > e13) & (e13 > e21) & (e21 > e55), -1: (e9 < e13) & (e13 < e21) & (e21 < e55)}   # "trending": 9 on top, then 13, 21, 55 (09:38; down: the reverse)
    ist = _ist_min(day)
    st = {1: None, -1: None}                           # per side: the live sweep [its bar, line broken yet?]
    prev_all = {1: False, -1: False}                   # did the candle before meet every condition?
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        for side in (1, -1):                           # +1: a swing low swept, a call; -1: a swing high swept, a put (13:48)
            s_ = st[side]
            if s_ is not None and not s_[1] and _tl_break(b, j, side):   # the trend line through the swing highs (lows) is broken by a close (08:55, 12:24; A)
                s_[1] = True
            colour = c[j] > o[j] if side > 0 else c[j] < o[j]            # it closes bullishly (bearishly) (09:38)
            cond = bool(s_ is not None and s_[1] and colour and stack[side][j])
            if cond and not prev_all[side]:            # the first candle that meets all of it, at its close (10:10, 12:36)
                st[side] = None                        # one sweep gives one trade (A)
                stop, s_in = float(l[j] if side > 0 else h[j]), float(c[j])    # the stop at this candle's low (high) (10:13; A: the first of his three)
                risk = side * (s_in - stop)
                if risk > 0 and d > busy and not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):
                    i_out = _spot_exit(day, d, side, stop, s_in + side * 2 * risk)    # a NIFTY print at the stop or 1:2 (10:31); else the desk's 15:14
                    k = _atm_leg(ctx_, picks, "COI-01", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
                    if k is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
            prev_all[side] = cond
            fr = _frac_list(b, j - 1, side < 0)[:1]    # the latest confirmed swing low (high) before this candle
            if fr and (l[j] < fr[0][1] if side > 0 else h[j] > fr[0][1]):    # this candle trades beyond it: the stops are taken (07:08, 11:25; A)
                st[side] = [j, False]


coi01, coi01_x = _place2("COI-01")


# ── DDN-08 Upsurge Club: daily CPR support / resistance on NIFTY 5 minutes, hourly candles beyond the weekly CPR the same way; stop beyond the CPR; held to the close ──
META_DDN08 = dict(sid="DDN-08", name="Daily CPR support / resistance on 5 minutes: candles above the CPR that touch its top and close back above buy the call (below it, a touch of the CPR bottom closing back below buys the put); stop beyond the CPR; held to the close",
                  chan="Upsurge Club", video="pUOoDLdJSA4", tfs=(1,), limits="L3", origin="completed")


def _ddn08_wid(date):
    """The Monday-based week number of a 'YYYY-MM-DD' date (days since 1970-01-01, shifted so weeks start on Monday)."""
    y, m, d = int(date[:4]), int(date[5:7]), int(date[8:10])
    if m <= 2:
        y -= 1
    era = y // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    n = era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy - 719468
    return (n + 3) // 7


def _ddn08_weekly(days, di):
    """The weekly CPR (bottom, top) of the previous calendar week's recorded sessions (their high, low and last print), or None."""
    wk = _ddn08_wid(days[di].date) - 1
    hi, lo, cl = None, None, None
    for k in range(di - 1, -1, -1):
        w = _ddn08_wid(days[k].date)
        if w < wk:
            break
        if w != wk:
            continue
        sp = np.asarray(days[k].spot, float)
        sp = sp[np.isfinite(sp)]
        if len(sp) < 200:
            continue
        hi = float(sp.max()) if hi is None else max(hi, float(sp.max()))
        lo = float(sp.min()) if lo is None else min(lo, float(sp.min()))
        if cl is None:
            cl = float(sp[-1])                         # the last session of that week closes it (the loop runs backwards)
    if hi is None:
        return None
    _p, bc, tc = _cpr(hi, lo, cl)
    return bc, tc


def _ddn08_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    wk = _ddn08_weekly(days, di)
    if prev is None or wk is None:
        return
    _p, bc, tc = _cpr(*prev)                           # the daily CPR of the previous session (A: the plan's formula)
    b = _series(days, di, 5, n_prev=1)                 # his 5-minute chart (09:48); the day's first candle sees the session before's last candle
    h60 = _series(days, di, 60, n_prev=1)              # the hourly chart against the weekly CPR (00:50)
    ist = _ist_min(day)
    bars = _closed_today(b)
    h60b = _closed_today(h60)
    first60 = int(np.argmax(h60.off == 0)) if (h60.off == 0).any() else len(h60.c)
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1 or d <= busy:
            continue
        q = first60 - 1                                # the latest hourly candle closed by this snapshot
        for jj, dd in h60b:
            if dd <= d:
                q = jj
        if q < 0:
            continue
        hc = float(h60.c[q])
        for side in (1, -1):
            if side > 0:
                # hourly candles above the weekly CPR and 5-minute candles above the daily CPR (00:50, 01:30): the 'high probable' long
                if not (hc > wk[1] and c[j - 1] > tc):
                    continue
                # candles taking support at the daily CPR (04:34): the low touches its top (within 0.05%), the close is back above it
                if not (l[j] <= tc * (1 + TOL) and c[j] > tc):
                    continue
                stop = float(bc)                       # the stop beyond the CPR (04:15; A: its far edge, no buffer)
            else:
                if not (hc < wk[0] and c[j - 1] < bc):
                    continue
                if not (h[j] >= bc * (1 - TOL) and c[j] < bc):      # facing resistance at the daily CPR (04:03)
                    continue
                stop = float(tc)
            s_in = float(c[j])
            risk = side * (s_in - stop)
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop)     # a print at the stop; else held to the close, the desk's 15:14 (04:48)
            k = _atm_leg(ctx_, picks, "DDN-08", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k is None:
                break
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            break


ddn08, ddn08_x = _place2("DDN-08")


# ── DDN-09 Upsurge Club: daily pivots break on NIFTY 5 minutes (candles above / below the daily CPR, hourly candles beyond the weekly CPR the same way): a close beyond R1 and the previous day's high (S1 and the previous day's low); stop the broken level; held to the close ──
META_DDN09 = dict(sid="DDN-09", name="Daily pivots break on 5 minutes: with candles above the daily CPR a close above R1 and the previous day's high buys the call (below the CPR, a close under S1 and the previous day's low the put), later breaks of R2 / R3 (S2 / S3) too; stop beyond the level; held to the close",
                  chan="Upsurge Club", video="pUOoDLdJSA4", tfs=(1,), limits="L3", origin="completed")


def _ddn09_wid(date):
    """The Monday-based week number of a 'YYYY-MM-DD' date (days since 1970-01-01, shifted so weeks start on Monday)."""
    y, m, d = int(date[:4]), int(date[5:7]), int(date[8:10])
    if m <= 2:
        y -= 1
    era = y // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    n = era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy - 719468
    return (n + 3) // 7


def _ddn09_weekly(days, di):
    """The weekly CPR (bottom, top) of the previous calendar week's recorded sessions (their high, low and last print), or None."""
    wk = _ddn09_wid(days[di].date) - 1
    hi, lo, cl = None, None, None
    for k in range(di - 1, -1, -1):
        w = _ddn09_wid(days[k].date)
        if w < wk:
            break
        if w != wk:
            continue
        sp = np.asarray(days[k].spot, float)
        sp = sp[np.isfinite(sp)]
        if len(sp) < 200:
            continue
        hi = float(sp.max()) if hi is None else max(hi, float(sp.max()))
        lo = float(sp.min()) if lo is None else min(lo, float(sp.min()))
        if cl is None:
            cl = float(sp[-1])                         # the last session of that week closes it (the loop runs backwards)
    if hi is None:
        return None
    _p, bc, tc = _cpr(hi, lo, cl)
    return bc, tc


def _ddn09_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    wk = _ddn09_weekly(days, di)
    if prev is None or wk is None:
        return
    P = _classic(*prev)
    _p, bc, tc = _cpr(*prev)                           # the daily CPR and pivots of the previous session (A: the plan's formulas)
    # (level, stop): a call breaks R1 AND the previous day's high (04:38): above the higher, the stop below the lower; or R2 / R3, the stop below the level before
    up_lv = [(max(P["R1"], prev[0]), min(P["R1"], prev[0])), (P["R2"], P["R1"]), (P["R3"], P["R2"])]
    # a put breaks S1 AND the previous day's low (02:28), or S2 / S3 (03:22), the stop above S1 / S2 (03:33)
    dn_lv = [(min(P["S1"], prev[1]), max(P["S1"], prev[1])), (P["S2"], P["S1"]), (P["S3"], P["S2"])]
    b = _series(days, di, 5, n_prev=1)                 # his 5-minute chart (09:48); the day's first candle sees the session before's last candle
    h60 = _series(days, di, 60, n_prev=1)              # the hourly chart against the weekly CPR (00:50)
    ist = _ist_min(day)
    bars = _closed_today(b)
    h60b = _closed_today(h60)
    first60 = int(np.argmax(h60.off == 0)) if (h60.off == 0).any() else len(h60.c)
    c = np.asarray(b.c, float)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1 or d <= busy:
            continue
        q = first60 - 1                                # the latest hourly candle closed by this snapshot
        for jj, dd in h60b:
            if dd <= d:
                q = jj
        if q < 0:
            continue
        hc = float(h60.c[q])
        for side in (1, -1):
            if side > 0:
                # hourly candles above the weekly CPR, 5-minute candles above the daily CPR (00:50, 01:30)
                if not (hc > wk[1] and c[j] > tc):
                    continue
                hit = [st for lvl, st in up_lv if c[j] > lvl and c[j - 1] <= lvl]   # the close breaks the level (04:38; A: a close; the candle before had not)
            else:
                if not (hc < wk[0] and c[j] < bc):
                    continue
                hit = [st for lvl, st in dn_lv if c[j] < lvl and c[j - 1] >= lvl]   # S1 and the previous day's low (02:28), S2 or S3 (03:22)
            if not hit:
                continue
            stop = float(hit[-1])                      # two levels broken by one candle: the farther one counts (A)
            s_in = float(c[j])
            risk = side * (s_in - stop)                # the stop below (above) the broken level (04:45, 05:37; A: no buffer)
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop)     # a print at the stop; else held to the close, the desk's 15:14 (04:48)
            k = _atm_leg(ctx_, picks, "DDN-09", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k is None:
                break
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            break


ddn09, ddn09_x = _place2("DDN-09")


# ── DDN-10 Sahil Rohmetra (swing course): 30-minute ADX over 25 with -DI over 25 and +DI under 20 (mirror for a call), a print under the signal candle's low buys the put at the strike nearest high + ATR, stop high + ATR, out if ADX falls under 25 ──
META_DDN10 = dict(sid="DDN-10", name="30-minute ADX over 25 with -DI over 25 and +DI under 20 (mirror for a call): a print under the signal candle's low buys the put at the strike nearest high+ATR; stop signal high + ATR(14); out if ADX falls under 25",
                  chan="Upsurge Club", video="17Zg7puzAEA", tfs=(1,), limits="L3", origin="completed")


def _ddn10_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 30, n_prev=6)                # NIFTY 30 minutes (32:23); six earlier sessions warm ADX / ATR
    if int((b.off < 0).sum()) < 40:
        return
    adx, pdi, mdi = I.adx(b, 14)                       # ADX, +DI, -DI 14 (A: the platform default)
    atr = _atr14(b)                                    # ATR 14 of the same chart (19:31, 32:23)
    h, l = np.asarray(b.h, float), np.asarray(b.l, float)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if not (np.isfinite(adx[j]) and np.isfinite(atr[j])):
            continue
        side = 0
        if adx[j] > 25 and mdi[j] > 25 and pdi[j] < 20:    # a put signal candle: ADX over 25, -DI over 25, +DI under 20 (16:03, 16:38)
            side = -1
        elif adx[j] > 25 and pdi[j] > 25 and mdi[j] < 20:  # the mirror for a call (16:43)
            side = 1
        if not side:
            continue
        lvl = float(l[j]) if side < 0 else float(h[j])     # the signal candle's low (high): his standing order sits there (18:51)
        stop = float(h[j]) + atr[j] if side < 0 else float(l[j]) - atr[j]    # signal high + ATR (low - ATR) (19:31, 26:28)
        t_end = int(b.start[j]) + 60                       # the order stands during the next 30-minute candle only (A)
        i_end = max([i for i in range(d, len(day.t)) if int(ist[i]) < t_end] or [d])
        i_hit = _first(day, d, i_end, lambda s, v=lvl, sd=side: (s > v) if sd > 0 else (s < v))   # the first print through the signal candle's low (high) (18:51, 22:16)
        if i_hit is None or i_hit <= busy or int(ist[i_hit]) >= B2_LAST_ENTRY:    # one position at a time (A)
            continue
        s_in = float(day.spot[i_hit])
        risk = side * (s_in - stop)                        # entry to the stop, NIFTY points
        if not risk > 0:
            continue
        cp = "C" if side > 0 else "P"
        atm = _atm(day, i_hit)
        stk = np.floor(stop / OPT_STEP + 0.5) * OPT_STEP   # the strike nearest the stop level (20:11, 27:13)
        it = int(round((atm - stk) / OPT_STEP)) * side     # strikes in the money: call below the ATM, put above it
        while it > 0 and _key(day, atm - side * OPT_STEP * it, cp) is None:
            it -= 1                                    # not in the recorded chain: the farthest recorded strike in the money (A)
        if it < 0 or (last is not None and i_hit == busy + 1 and _key(day, atm - side * OPT_STEP * it, cp) == last):
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_stop = _spot_exit(day, i_hit, side, stop)    # a NIFTY print at the stop level (19:31, 26:28)
        i_adx = None
        for jj, dd in bars:                            # out at the first 30-minute close after the entry with ADX under 25 (26:28)
            if dd > i_hit and np.isfinite(adx[jj]) and adx[jj] < 25:
                i_adx = dd
                break
        outs = [x for x in (i_stop, i_adx) if x is not None]
        i_out = min(outs) if outs else None            # the earliest; no target (34:10); else the desk's 15:14 (A)
        k = _atm_leg(ctx_, picks, "DDN-10", day, i_hit, side, i_out, risk, itm=it)    # the strike nearest the stop (20:11)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


ddn10, ddn10_x = _place2("DDN-10")


# ── DDN-11 Upsurge Club: dual Bollinger bands (20, 2 and 20, 1) on NIFTY 15 minutes, a close through the 1-SD band from inside buys the put (call), out when a candle closes back inside it ──
META_DDN11 = dict(sid="DDN-11", name="Dual Bollinger bands (20, 2 and 20, 1) on 15 minutes: a close through the 1-SD band from inside buys the put (call above); out when price closes back inside it; stop and trending filter ours",
                  chan="Upsurge Club", video="VLAQoo6UVeY", tfs=(1,), limits="L3", origin="completed")


def _ddn11_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=3)                # NIFTY 15 minutes (07:00, 16:45); three earlier sessions warm the bands and the ADX
    if int((b.off < 0).sum()) < 30:
        return
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    _m, up1, lo1 = I.bollinger(c, 20, 1.0)             # the second band: 20 average with 1 standard deviation (15:06); the 2-SD band only sets no rule (A)
    flat = _sideways(b)                                # trending markets only (14:01, 17:28; A: ADX 14 at least 20, the plan's default)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # closes from the first candle to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < 1 or flat[j] or not (np.isfinite(up1[j]) and np.isfinite(up1[j - 1])):    # one position at a time (A)
            continue
        side = 0
        if c[j] < lo1[j] and c[j - 1] >= lo1[j - 1]:   # a close through the lower 1-SD band from inside it (15:41): the put
            side = -1
        elif c[j] > up1[j] and c[j - 1] <= up1[j - 1]:  # a close through the upper 1-SD band from inside it: the call
            side = 1
        if not side:
            continue
        s_in = float(c[j])
        stop = float(h[j]) if side < 0 else float(l[j])    # the signal candle's other end (A: none stated)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_stop = _spot_exit(day, d, side, stop)        # a NIFTY print at the stop (A)
        i_band = None
        for jj, dd in bars[n + 1:]:                    # out when a candle closes back inside the 1-SD band (16:02, 16:45)
            if (side < 0 and c[jj] > lo1[jj]) or (side > 0 and c[jj] < up1[jj]):
                i_band = dd
                break
        outs = [x for x in (i_stop, i_band) if x is not None]
        i_out = min(outs) if outs else None            # the earliest; no target; else the desk's 15:14
        k = _atm_leg(ctx_, picks, "DDN-11", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


ddn11, ddn11_x = _place2("DDN-11")


# ── DDN-12 Upsurge Club: Bollinger (20, 2.5) overextension fade on NIFTY 15 minutes, the first candle closing back inside the band after a pierce buys the other way, target the 20 average, stop its extreme ──
META_DDN12 = dict(sid="DDN-12", name="Bollinger (20, 2.5) overextension fade on 15 minutes: after price pierces the 2.5-SD band, the candle that closes back inside it buys the other way (put at the top, call at the bottom); target the 20 average; stop its extreme",
                  chan="Upsurge Club", video="VLAQoo6UVeY", tfs=(1,), limits="L3", origin="completed")


def _ddn12_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=2)                # NIFTY 15 minutes (07:00); two earlier sessions warm the bands
    if int((b.off < 0).sum()) < 20:
        return
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    mid, up, lo = I.bollinger(c, 20, 2.5)              # Bollinger (20, 2.5) of the close (08:12)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    armed = {1: False, -1: False}                      # a candle of today pierced the lower band (side 1) / the upper band (side -1) and none has closed back inside yet
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # closes from the first candle to 15:00, 3 trades a day (A)
            break
        if not (np.isfinite(up[j]) and np.isfinite(mid[j])):
            continue
        if l[j] < lo[j]:
            armed[1] = True                            # the pierce of the lower band (08:23, 10:41)
        if h[j] > up[j]:
            armed[-1] = True                           # the pierce of the upper band
        for side in (1, -1):
            if not armed[side]:
                continue
            if (side > 0 and c[j] >= lo[j]) or (side < 0 and c[j] <= up[j]):    # the first candle that closes back inside the band (13:46, 14:01)
                armed[side] = False                    # used, a trade or not (A)
                if d <= busy:                          # one position at a time (A)
                    continue
                s_in = float(c[j])
                stop = float(l[j]) if side > 0 else float(h[j])    # the signal candle's extreme (A: none stated)
                tgt = float(mid[j])                    # the 20-period average, the first target he names (08:23, 10:41)
                risk = side * (s_in - stop)
                if not (risk > 0 and side * (tgt - s_in) > 0):     # no room to the average: nothing to trade (A)
                    continue
                if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                    continue                           # the desk cannot buy back a contract in the minute its sale fills
                i_out = _spot_exit(day, d, side, stop, tgt)    # a NIFTY print at the stop or at the average; else the desk's 15:14
                k = _atm_leg(ctx_, picks, "DDN-12", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
                if k is not None:
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k
                    break


ddn12, ddn12_x = _place2("DDN-12")


# ── DDN-13 Upsurge Club: Supertrend (10, 3), the 30-minute line gives the view, a 10-minute flip in that direction enters at the next candle's open, swing stop, out on a flip ──
META_DDN13 = dict(sid="DDN-13", name="Supertrend (10, 3): the 30-minute line gives the view, a 10-minute flip in that direction enters at the next candle's open; stop the swing; trail with the 10-minute line; re-enter on later flips",
                  chan="Upsurge Club", video="0lCu7US1HdU", tfs=(1,), limits="L3", origin="moved+completed")


def _ddn13_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 10, n_prev=3)                # the 10-minute chart for the entry (18:02); earlier sessions seed the ATR
    b3 = _series(days, di, 30, n_prev=3)               # the 30-minute chart for the view (18:02)
    line, dirn = I.supertrend(b, 10, 3.0)              # Supertrend, default 10 and 3 (11:18)
    line3, dir3 = I.supertrend(b3, 10, 3.0)
    ist = _ist_min(day)
    bars = _closed_today(b)
    bars3 = _closed_today(b3)
    prior3 = [k for k in range(len(b3.c)) if int(b3.off[k]) < 0]
    trades, busy, last, by_close = 0, -1, None, False
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # candles closing up to 15:00, 3 trades a day (A)
            break
        if j < 1 or not (np.isfinite(line[j]) and np.isfinite(line[j - 1])) or dirn[j] == dirn[j - 1]:
            continue                                   # the line turns colour on this candle: the signal (05:59), not every candle beyond it
        side = int(dirn[j])                            # price crossed up, line green: call; down, red: put (05:59)
        k3 = prior3[-1] if prior3 else None            # the last COMPLETED 30-minute candle as of this close (07:03)
        for k, dd in bars3:
            if dd <= d:
                k3 = k
        if k3 is None or not np.isfinite(line3[k3]) or int(dir3[k3]) != side:
            continue                                   # only the signals that agree with the 30-minute view (07:03)
        if d < busy or (d == busy and not by_close):   # one position at a time (A): only a candle-close exit lets the next signal in at once
            continue
        c = float(b.c[j])                              # the candle must close (12:52); the entry is the next candle's open (13:00)
        stop = _swing_stop(b, j, side, c)              # the swing low (high) below (above) the entry (11:41; A: the plan's swing stop)
        risk = side * (c - stop) if np.isfinite(stop) else 0.0
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_a = next((dd for jj, dd in bars[n + 1:] if dirn[jj] != side), None)      # the trailing line is hit: a 10-minute close on the other side of it (12:13; A)
        x_b = next((dd for kk, dd in bars3 if dd > d and dir3[kk] != side), None)  # the 30-minute view turns (14:14; A)
        xs = [x for x in (x_a, x_b) if x is not None]
        x_e = min(xs) if xs else None
        x_s = _spot_exit(day, d, side, stop, None, None, x_e)    # a NIFTY print at the swing stop, up to the close exit (11:41)
        outs = [x for x in (x_s, x_e) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14 (A); no target: his own exit stands
        kk = _atm_leg(ctx_, picks, "DDN-13", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if kk is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), kk
        by_close = i_out is not None and i_out == x_e and x_e != x_s


ddn13, ddn13_x = _place2("DDN-13")


# ── DDN-17 Upsurge Club: the 'low probable' CPR scalp on NIFTY 5 minutes: the daily CPR side against the weekly one, next level as the target, out within 30 minutes ──
META_DDN17 = dict(sid="DDN-17", name="CPR scalp against the weekly side (5m): candles below the daily CPR while the hourly chart is not below the weekly CPR: rejection at the daily CPR, or a close under S1 and the previous day's low, buys the put (call: mirror); out at the next level or after 30 minutes",
                  chan="Upsurge Club", video="pUOoDLdJSA4", tfs=(1,), limits="L3", origin="completed")

DDN17_MAX = 30                           # "that trade should last only for less than 30 minutes" (02:43)


def _ddn17_wid(date):
    """The Monday-based week number of a 'YYYY-MM-DD' date (days since 1970-01-01, shifted so weeks start on Monday)."""
    y, m, d = int(date[:4]), int(date[5:7]), int(date[8:10])
    if m <= 2:
        y -= 1
    era = y // 400
    yoe = y - era * 400
    doy = (153 * (m + (-3 if m > 2 else 9)) + 2) // 5 + d - 1
    n = era * 146097 + yoe * 365 + yoe // 4 - yoe // 100 + doy - 719468
    return (n + 3) // 7


def _ddn17_weekly(days, di):
    """The weekly CPR (bottom, top) of the previous calendar week's recorded sessions (their high, low and last print), or None."""
    wk = _ddn17_wid(days[di].date) - 1
    hi, lo, cl = None, None, None
    for k in range(di - 1, -1, -1):
        w = _ddn17_wid(days[k].date)
        if w < wk:
            break
        if w != wk:
            continue
        sp = np.asarray(days[k].spot, float)
        sp = sp[np.isfinite(sp)]
        if len(sp) < 200:
            continue
        hi = float(sp.max()) if hi is None else max(hi, float(sp.max()))
        lo = float(sp.min()) if lo is None else min(lo, float(sp.min()))
        if cl is None:
            cl = float(sp[-1])                         # the last session of that week closes it (the loop runs backwards)
    if hi is None:
        return None
    _p, bc, tc = _cpr(hi, lo, cl)
    return bc, tc


def _ddn17_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)
    wk = _ddn17_weekly(days, di)
    if prev is None or wk is None:
        return
    P = _classic(*prev)
    _p, bc, tc = _cpr(*prev)                           # the daily CPR and pivots of the previous session (A: the plan's formulas)
    b = _series(days, di, 5, n_prev=1)                 # his 5-minute chart (09:48)
    h60 = _series(days, di, 60, n_prev=1)              # the hourly chart against the weekly CPR (02:13)
    ist = _ist_min(day)
    bars, h60b = _closed_today(b), _closed_today(h60)
    first60 = int(np.argmax(h60.off == 0)) if (h60.off == 0).any() else len(h60.c)
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1 or d <= busy:
            continue
        q = first60 - 1                                # the latest hourly candle closed by this snapshot
        for jj, dd in h60b:
            if dd <= d:
                q = jj
        if q < 0:
            continue
        hc = float(h60.c[q])
        for side in (-1, 1):
            if side < 0:                               # hourly candles above (or inside) the weekly CPR, 5-minute candles below the daily CPR (02:13, 07:51)
                if hc < wk[0] or not c[j] < bc:
                    continue
                lo2, hi2 = min(P["S1"], prev[1]), max(P["S1"], prev[1])
                if c[j] < lo2 and c[j - 1] >= lo2:     # the candles break S1 and the previous day's low (02:28): down to S2 (09:05, the mirror)
                    stop, tgts = hi2, (P["S2"], P["S3"])
                elif c[j - 1] < bc and h[j] >= bc * (1 - TOL):   # the candles take resistance at the daily CPR (02:24): down to S1 / the previous day's low (07:58)
                    stop, tgts = float(tc), (P["S1"], prev[1])
                else:
                    continue
            else:                                      # hourly candles below or inside the weekly CPR, 5-minute candles above the daily CPR (08:32, 09:13)
                if hc > wk[1] or not c[j] > tc:
                    continue
                lo2, hi2 = min(P["R1"], prev[0]), max(P["R1"], prev[0])
                if c[j] > hi2 and c[j - 1] <= hi2:     # R1 and the previous day's high broken: a quick scalp till R2 (09:05)
                    stop, tgts = lo2, (P["R2"], P["R3"])
                elif c[j - 1] > tc and l[j] <= tc * (1 + TOL):   # support at the daily CPR: a quick scalp to R1 and the previous day's high (08:56)
                    stop, tgts = float(bc), (P["R1"], prev[0])
                else:
                    continue
            s_in = float(c[j])
            ahead = [float(x) for x in tgts if side * (float(x) - s_in) > 0]
            risk = side * (s_in - stop)
            if not risk > 0 or not ahead:              # the stop behind and the next level ahead of the entry
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            tgt = min(ahead, key=lambda x: abs(x - s_in))    # the nearest target (02:49)
            late = np.flatnonzero(np.asarray(ist) >= int(ist[d]) + DDN17_MAX)
            i_lim = int(late[0]) if len(late) else None
            x = _spot_exit(day, d, side, stop, tgt, upto=i_lim)   # a print at the nearest level or at the stop, at the latest 30 minutes after the entry (02:43)
            i_out = x if x is not None else i_lim
            k = _atm_leg(ctx_, picks, "DDN-17", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k is None:
                break
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            break


ddn17, ddn17_x = _place2("DDN-17")


# ── DHN-09 Dhan: RSI (14) divergence beyond 70 / 30, the Stochastic signal times the entry, out on the Stochastic reversal ──
META_DHN09 = dict(sid="DHN-09", name="RSI(14) divergence beyond 70 (30) on 5 minutes, then the Stochastic sell (buy) signal buys the ATM put (call) at that close; stop the recent high (low), out on the Stochastic reversal",
                  chan="Dhan", video="Q1EMRjdRMtQ", tfs=(1,), limits="L3", origin="completed")


def _dhn09_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A); three earlier sessions warm the indicators
    if int((b.off < 0).sum()) < 60:
        return
    c, o, h, l = (np.asarray(x, float) for x in (b.c, b.o, b.h, b.l))
    rs = I.rsi(c, 14)                                  # RSI 14 (A: platform default)
    K, D = I.stochastic(b, 14, 3, 3)                   # Stochastic 14, 3, 3; %K the fast line, %D its average (A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < 6 or not np.isfinite([K[j], D[j], K[j - 1], D[j - 1]]).all():
            continue
        w = range(j - 4, j + 1)                        # the last 5 closed candles including this one (A)
        side = 0
        if K[j] < D[j] and K[j - 1] >= D[j - 1] and K[j - 1] > 80:      # the Stochastic sell signal: %K under %D from above 80 (07:58; A)
            fr = [(q, v) for q, v in _frac_list(b, j, True) if q <= j - 5 and int(b.off[q]) >= -1]   # P1: latest fractal high >= 5 candles back
            if fr:
                q1, p1 = fr[0]
                p2 = max(h[q] for q in w)
                rmax = max(rs[q] for q in w)
                if p2 > p1 and np.isfinite(rmax) and np.isfinite(rs[q1]) and rmax < rs[q1] and rs[q1] > 70 and rmax > 70:   # higher high, lower RSI high, beyond 70 (02:10, 04:22)
                    side, stop = -1, float(p2)         # the stop: a 5-minute close above the recent high (08:31; A)
        elif K[j - 1] <= 20 < K[j] and c[j] > o[j]:    # the Stochastic comes up through 20 on a green candle (10:00; A)
            fr = [(q, v) for q, v in _frac_list(b, j, False) if q <= j - 5 and int(b.off[q]) >= -1]
            if fr:
                q1, p1 = fr[0]
                p2 = min(l[q] for q in w)
                rmin = min(rs[q] for q in w)
                if p2 < p1 and np.isfinite(rmin) and np.isfinite(rs[q1]) and rmin > rs[q1] and rs[q1] < 30 and rmin < 30:   # lower low, higher RSI low, below 30 (02:53, 04:22)
                    side, stop = 1, float(l[j])        # his "minor stop loss": the signal candle's low (10:00; A)
        if not side:
            continue
        risk = -side * (stop - float(c[j]))             # put: stop - entry; call: entry - stop
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        if side < 0:
            outs = [_next_close(bars, n, lambda q: c[q] > stop)]                                   # close above the recent high
            outs.append(_next_close(bars, n, lambda q: K[q] > D[q] and K[q - 1] <= D[q - 1]))     # %K back up through %D (10:43)
        else:
            outs = [_spot_exit(day, d, 1, stop)]                                                   # a print at or under the candle's low
            outs.append(_next_close(bars, n, lambda q: K[q] < D[q] and K[q - 1] >= D[q - 1]))     # %K back down through %D (10:43)
        outs = [e for e in outs if e is not None]
        i_out = min(outs) if outs else None            # whichever comes first, else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "DHN-09", day, d, side, i_out, risk)   # the weekly ATM put / call (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


dhn09, dhn09_x = _place2("DHN-09")


# ── DRA-01 Devansh Rai: 200 EMA side plus a trendline break on NIFTY 15 minutes, stop the signal candle's other end, 1:2 ──
META_DRA01 = dict(sid="DRA-01", name="200 EMA side plus trendline break on NIFTY 15 minutes: above the EMA a close above a falling trendline buys the call, below it a close under a rising trendline buys the put; stop the signal candle's other end, 1:2",
                  chan="Devansh Rai", video="_8L1MyVtkaY", tfs=(1,), limits="L3", origin="completed")

DRA01_EMA = 200                          # the exponential average of length 200 (03:13)
DRA01_WARM = 200                         # earlier 5-minute candles needed before the EMA is read (A)


def _dra01_ctx(ctx_, picks, days, di):
    day = days[di]
    b5 = _series(days, di, 5, n_prev=4)                # the 200 EMA of the 5-minute closes: the desk keeps too few 15-minute candles (A)
    if int((b5.off < 0).sum()) < DRA01_WARM:
        return
    ema5 = I.ema(np.asarray(b5.c, float), DRA01_EMA)
    b = _series(days, di, 15, n_prev=1)                # his chart: NIFTY 15 minutes (02:53); the line may start the day before (A)
    bars, ist = _closed_today(b), _ist_min(day)
    d5 = np.asarray(b5.dec)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        k5 = [q for q in np.flatnonzero((b5.off == 0) & (d5 >= 0) & (d5 <= d))]
        if not k5 or not np.isfinite(ema5[k5[-1]]):
            continue
        q5 = int(k5[-1])
        side = 1 if float(b5.c[q5]) > float(ema5[q5]) else (-1 if float(b5.c[q5]) < float(ema5[q5]) else 0)   # above the EMA: calls only (01:33), below: puts only (04:59)
        if not side or not _tl_break(b, j, side):      # the candle that breaks the trend line (03:35): a close beyond it, the close before not (A)
            continue
        c = float(b.c[j])
        stop = float(b.l[j]) if side > 0 else float(b.h[j])    # a small stop: the signal candle's other end (03:47; A)
        risk = side * (c - stop)
        if not risk > 0 or d <= busy:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + 2 * side * risk)    # minimum 1:2 (03:47): exactly 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "DRA-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


dra01, dra01_x = _place2("DRA-01")


# ── E2C-04 Equity2Commodity: Ichimoku conversion (9) / base (26) line cross on NIFTY 5 minutes: a close above both after the conversion line crosses above the base line buys the call (mirror: put); stop 0.05% under the base line; trailed ──
META_E2C04 = dict(sid="E2C-04", name="Ichimoku conversion (9) / base (26) line cross on NIFTY 5 minutes: a close above both after the conversion line crosses above the base line buys the call (mirror: put); stop 0.05% under the base line; trailed",
                  chan="Equity2Commodity", video="ajsUrsg9_OI", tfs=(1,), limits="L3", origin="completed")


def _e2c04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A); the earlier session warms the 26-candle base line up
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    cv, bs, _a, _b = I.ichimoku(h, l, c, 9, 26, 52, 26)    # his two lines only (08:12): conversion (9) and base (26); the rest unused
    ist = _ist_min(day)
    bars = _closed_today(b)
    arm, used = 0, -1                                  # the side of today's latest cross still waiting for its close beyond both lines
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1 or not _fin(cv[j], bs[j], cv[j - 1], bs[j - 1]):
            continue
        # the cross (13:08, 14:04): the conversion line goes from at or under the base line to above it (put: the mirror) on this candle
        if cv[j] > bs[j] and cv[j - 1] <= bs[j - 1]:
            arm = 1
        elif cv[j] < bs[j] and cv[j - 1] >= bs[j - 1]:
            arm = -1
        elif arm and arm * (cv[j] - bs[j]) <= 0:
            arm = 0                                    # the lines crossed back: the set-up lapses (A)
        side = arm
        if not side or d <= busy:
            continue
        if not (side * (c[j] - cv[j]) > 0 and side * (c[j] - bs[j]) > 0):    # the candle is above both lines (13:08): this close (A)
            continue
        arm = 0                                        # one signal per cross (A)
        stop = float(bs[j]) * (1 - side * TOL)         # a little under (over) the base line, the support it makes (13:41; A: 0.05%)
        s_in = float(c[j])
        R = side * (s_in - stop)
        if not R > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _trail1r(day, b, bars, n, side, s_in, stop, R)   # a print at the stop, which he trails (13:41; A: the plan's 1R trail); no target
        k = _atm_leg(ctx_, picks, "E2C-04", day, d, side, i_out, R)   # the current weekly ATM call / put (A); else the desk's 15:14
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


e2c04, e2c04_x = _place2("E2C-04")


# ── E2C-05 Equity2Commodity: Ichimoku cloud break on NIFTY 5 minutes (9/26/52/26): the first candle closing beyond the cloud, with the conversion line on that side of the base line, buys the call (put); stop the signal candle's other end; 1:2 ──
META_E2C05 = dict(sid="E2C-05", name="Ichimoku cloud break on NIFTY 5 minutes (9/26/52/26): the first candle closing above the cloud, with the conversion line above the base line, buys the call (below it, conversion under base: the put); stop the signal candle's other end; 1:2",
                  chan="Equity2Commodity", video="ajsUrsg9_OI", tfs=(1,), limits="L3", origin="completed")


def _e2c05_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A); two earlier sessions give the 52 + 26 candles the cloud needs
    if int((b.off < 0).sum()) < 78:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    cv, bs, ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)    # the standard 9 / 26 / 52 / 26 (A); the cloud at a candle = spans of 26 candles earlier
    top, bot = np.fmax(ca, cb), np.fmin(ca, cb)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1 or d <= busy or not _fin(top[j], bot[j], top[j - 1], bot[j - 1], cv[j], bs[j]):
            continue
        # the first close beyond the cloud (16:04, 18:12 'this should close, then we enter'): the close before was inside it or on the
        # other side. The cloud is the filter on top of the two-line entry (15:57, 16:18, 18:56): the conversion line is already on
        # the same side of the base line (A: the state, not a fresh cross)
        if c[j] > top[j] and c[j - 1] <= top[j - 1] and cv[j] > bs[j]:
            side = 1
        elif c[j] < bot[j] and c[j - 1] >= bot[j - 1] and cv[j] < bs[j]:
            side = -1
        else:
            continue
        stop = float(l[j]) if side > 0 else float(h[j])    # the signal candle's other end (A)
        s_in = float(c[j])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # a print beyond the stop, or 1:2 (A); else 15:14
        k = _atm_leg(ctx_, picks, "E2C-05", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


e2c05, e2c05_x = _place2("E2C-05")


# ── ECU-04 Ecom Udaan: Renko (12-point bricks on 15-minute closes) with EMA 9 / 21, the second same-colour brick after a pullback to the 9 EMA, stop the 21 EMA, out on a brick closing beyond the 9 EMA ──
META_ECU04 = dict(sid="ECU-04", name="Renko (12-point bricks on 15-minute closes) with EMA 9 / 21: after a pullback to the 9 EMA, the second same-colour brick buys the call (red: the put); stop the 21 EMA; out when a brick closes beyond the 9 EMA",
                  chan="Ecom Udaan", video="ppQyJCXSnt0", tfs=(1,), limits="L3", origin="completed")

ECU04_BOX = 12.0                        # the box size: 10 to 15 for Nifty (05:23), he sets 12 (07:09)
ECU04_WARM = 30                         # bricks before today so that the 21 EMA has settled (A)


def _ecu04_bricks(cl):
    """Traditional Renko from a list of closes [(close, tag)]: the bricks as (open, close, tag of the closing that formed it);
    a brick continues from the last brick's close, a reversal needs two boxes beyond the last close (A: the platform's
    traditional method, 06:37)."""
    out = []
    ref = None
    for c, tag in cl:
        if ref is None:
            ref = c
            continue
        while True:
            if not out:
                if c >= ref + ECU04_BOX:
                    out.append((ref, ref + ECU04_BOX, tag)); ref = ref + ECU04_BOX
                elif c <= ref - ECU04_BOX:
                    out.append((ref, ref - ECU04_BOX, tag)); ref = ref - ECU04_BOX
                else:
                    break
                continue
            o, k, _t = out[-1]
            up = k > o
            if up and c >= k + ECU04_BOX:
                out.append((k, k + ECU04_BOX, tag))
            elif up and c <= o - ECU04_BOX:
                out.append((o, o - ECU04_BOX, tag))
            elif (not up) and c <= k - ECU04_BOX:
                out.append((k, k - ECU04_BOX, tag))
            elif (not up) and c >= o + ECU04_BOX:
                out.append((o, o + ECU04_BOX, tag))
            else:
                break
    return out


def _ecu04_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=6)                # the 15-minute base chart (05:45); earlier sessions' bricks are kept (A)
    ist = _ist_min(day)
    cl = [(float(b.c[j]), None) for j in range(len(b.c)) if int(b.off[j]) < 0]
    bars = _closed_today(b)
    cl += [(float(b.c[j]), d) for j, d in bars]
    br = _ecu04_bricks(cl)
    if len(br) < ECU04_WARM:
        return
    bo = np.array([x[0] for x in br], float)
    bc = np.array([x[1] for x in br], float)
    bt = [x[2] for x in br]                            # the decision snapshot of the candle that formed the brick (None: an earlier session)
    e9, e21 = I.ema(bc, 9), I.ema(bc, 21)              # EMA 9 and 21 on the brick closes (07:20)
    up = bc > bo
    jc = {int(d): int(j) for j, d in bars}
    trades, stops, busy, last = 0, 0, -1, None
    for m in range(ECU04_WARM, len(br)):
        d = bt[m]
        if d is None or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3 or stops >= 2:    # 15:00; 3 trades; a rest after two stops (21:13)
            continue
        if not (np.isfinite(e9[m]) and np.isfinite(e21[m])):
            continue
        side = 1 if up[m] else -1
        if bool(up[m - 1]) != bool(up[m]) or bool(up[m - 2]) == bool(up[m]):
            continue                                   # the second same-colour brick, the one before them the pullback (14:41, 17:50)
        if side * (bc[m] - e9[m]) <= 0 or side * (bc[m] - e21[m]) <= 0 or side * (e9[m] - e21[m]) <= 0:
            continue                                   # bricks beyond both EMAs, the 9 beyond the 21 (14:19)
        if not side * ((e9[m] - e21[m]) - (e9[m - 1] - e21[m - 1])) > 0:
            continue                                   # the gap between the averages keeps widening (11:32; A)
        p = m - 2                                      # the pullback brick: its low (high) comes back to the 9 EMA (14:27; A: within 0.05%)
        low_p = min(bo[p], bc[p]) if side > 0 else max(bo[p], bc[p])
        if not _touches(low_p, low_p, float(e9[p]), side):
            continue
        if sum(1 for q in range(m - 9, m - 2) if bool(up[q]) != bool(up[q + 1])) >= 4:
            continue                                   # bricks changing colour again and again: sideways, no trade (10:25; A)
        if d <= busy:
            continue
        j = jc[d]
        c = float(b.c[j])
        stop = float(e21[m])                           # the stop: the 21 EMA at the entry (14:45)
        risk = side * (c - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue
        x_e, x_stop = None, False
        for k in range(m + 1, len(br)):
            dk = bt[k]
            if dk is None or dk <= d:
                continue
            if side * (bc[k] - stop) < 0:              # a brick closing beyond the 21 EMA: the stop
                x_e, x_stop = dk, True
                break
            if side * (bc[k] - e9[k]) < 0:             # a brick closing back inside the 9 EMA: out (19:24)
                x_e = dk
                break
        k_ = _atm_leg(ctx_, picks, "ECU-04", day, d, side, x_e, risk)    # the current weekly ATM call / put (A); else the desk's 15:14
        if k_ is None:
            continue
        trades += 1
        stops += 1 if x_stop else 0
        busy, last = (x_e if x_e is not None else len(day.t)), k_


ecu04, ecu04_x = _place2("ECU-04")


# ── GRW-06 Trading with Groww: 20 MA over 50 MA, a pullback to the 20 MA, CCI back over -100 buys the call (mirror: put) ──
META_GRW06 = dict(sid="GRW-06", name="CCI trend-following on 5 minutes: 20 MA above 50 MA, a pullback that touches the 20 MA, then CCI crosses back above -100 buys the call (mirror: puts, CCI back under +100); stop the previous swing",
                  chan="Trading with Groww", video="SdQPksbHyw4", tfs=(1,), limits="L3", origin="moved+completed")


def _grw06_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (01:33, 05:48 "5 minat taaim phrem"; moved from Bank Nifty)
    if int((b.off < 0).sum()) < 60:
        return
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    e20, e50 = I.ema(c, 20), I.ema(c, 50)              # the 20 and 50 moving averages (02:59; A: exponential, the plan's pick)
    cc = _cci(b, 20)                                   # CCI at its default 20, levels +-100 (01:33)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < 52 or not np.isfinite([cc[j], cc[j - 1], e20[j], e50[j]]).all():
            continue
        side = 0
        if e20[j] > e50[j] and cc[j] > -100 >= cc[j - 1]:      # 20 over 50 (03:42), CCI back above -100 (04:25)
            if any(l[q] <= e20[q] < c[q] for q in range(j - 9, j + 1)):   # a pullback that touched the 20 MA and closed back above it (04:25; A: within 10 candles)
                side = 1
        elif e20[j] < e50[j] and cc[j] < 100 <= cc[j - 1]:     # the mirror (A)
            if any(h[q] >= e20[q] > c[q] for q in range(j - 9, j + 1)):
                side = -1
        if not side:
            continue
        stop = _swing_stop(b, j, side, float(c[j]))    # "the previous swing" (05:19; A: the plan's swing stop)
        risk = side * (float(c[j]) - stop) if np.isfinite(stop) else 0.0
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, float(c[j]) + 2 * side * risk)   # a print at the swing; 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "GRW-06", day, d, side, i_out, risk)   # the weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


grw06, grw06_x = _place2("GRW-06")


# ── GRW-07 Trading with Groww: CCI divergence between two 5-bar fractals on 5 minutes, stop the second extreme, 1:2 ──
META_GRW07 = dict(sid="GRW-07", name="CCI divergence on 5 minutes: price makes a lower low while the CCI makes a higher low buys the call (mirror: higher high with a lower CCI high buys the put); stop the second low; target 1:2",
                  chan="Trading with Groww", video="SdQPksbHyw4", tfs=(1,), limits="L3", origin="moved+completed")


def _grw07_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (moved from Bank Nifty)
    if int((b.off < 0).sum()) < 60:
        return
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    cc = _cci(b, 20)                                   # CCI 20 (01:33)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy:
            continue
        for side in (1, -1):
            fr = _frac_list(b, j, side < 0)            # confirmed fractal lows (side +1) / highs, newest first (A: his "lows" and "highs")
            if len(fr) < 2 or fr[0][0] != j - 2 or int(b.off[fr[0][0]]) != 0:
                continue                               # the divergence is decided at the close that confirms the second fractal (A)
            (q2, p2), (q1, p1) = fr[0], fr[1]
            if q2 - q1 > 40 or not np.isfinite([cc[q1], cc[q2]]).all():
                continue
            # price lower low with CCI higher low (06:40, 07:20) / the mirror: higher high with a lower CCI high
            if not (side * (p1 - p2) > 0 and side * (cc[q2] - cc[q1]) > 0):
                continue
            stop = float(p2)                           # the second low (high): the plan's default for the signal extreme (A)
            risk = side * (float(c[j]) - stop)
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue
            i_out = _spot_exit(day, d, side, stop, float(c[j]) + 2 * side * risk)   # 1:2 (A); else the desk's 15:14
            k = _atm_leg(ctx_, picks, "GRW-07", day, d, side, i_out, risk)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k
            break


grw07, grw07_x = _place2("GRW-07")


# ── HBH-01 Harsh Bhagat: RSI (14) divergence on closes, 3-7 candles, RSI beyond 40 / 60, NIFTY 15 minutes; first print past the first opposite candle ──
META_HBH01 = dict(sid="HBH-01", name="RSI (14) divergence on closing prices, 3-7 candles, RSI at or under 40 (at or over 60), NIFTY 15 minutes: first print beyond the first opposite candle's extreme enters; stop the divergence / entry extreme; target the swing, at least 1:2",
                  chan="Harsh Bhagat", video="FDZgx8tbeoc", tfs=(1,), limits="L3", origin="moved+completed")


def _hbh01_pair(b, rs, bars_j, k, side):
    """Bar bars_j[k] = B, the last candle of a divergence on closes, of colour red (side +1, bottom) / green (-1, top): the
    nearest earlier candle A of the same colour, 3-7 candles apart counting both ends (03:22, 12:45), whose close is lower
    (higher) while the RSI is higher (lower), both RSIs at or under 40 (at or over 60) (17:44, 18:26), and no candle between
    them closing beyond B's close (A). Today's candles only (A). True / False."""
    b_ = int(bars_j[k])
    c, o = b.c, b.o
    for a in range(b_ - 6, b_ - 1):                    # A is 2..6 candles before B: A..B inclusive is 3..7 candles
        if a < 1 or int(b.off[a]) != 0:
            continue
        if side > 0:
            if not (c[a] < o[a] and c[b_] < c[a] and rs[b_] > rs[a] and rs[a] <= 40 and rs[b_] <= 40):
                continue
            if any(c[q] < c[b_] for q in range(a + 1, b_)):
                continue
        else:
            if not (c[a] > o[a] and c[b_] > c[a] and rs[b_] < rs[a] and rs[a] >= 60 and rs[b_] >= 60):
                continue
            if any(c[q] > c[b_] for q in range(a + 1, b_)):
                continue
        return True
    return False


def _hbh01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=4)                # NIFTY 15 minutes, never under 15 (15:10; A: moved from stocks / the hourly chart)
    if int((b.off < 0).sum()) < 40:
        return
    c, o, h, l = (np.asarray(x, float) for x in (b.c, b.o, b.h, b.l))
    rs = I.rsi(c, 14)                                  # RSI (14) on closes (02:52; A: the platform default)
    ist = _ist_min(day)
    bars = _closed_today(b)
    bj = [j for j, _d in bars]
    pend = None                                        # (side, trigger, stop, target source): the waiting signal candle
    trades, busy, last, n = 0, -1, None, 0
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        s = float(day.spot[i])
        if pend is not None and np.isfinite(s):
            side, trig, stop, jl = pend
            if side * (s - stop) <= 0:                 # a print reached the stop before the entry: the signal is gone (A)
                pend = None
            elif side * (s - trig) > 0:                # the first print beyond the first opposite candle's extreme (13:26, 15:43)
                pend = None                            # this signal is used, a trade or not (A)
                if i > busy and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last):
                    risk = side * (s - stop)
                    sw = _frac_list(b, jl, side > 0)   # the swing: the newest confirmed 5-bar fractal high (call) / low (put) (15:43; A)
                    tgt = s + 2 * side * risk          # at least 1:2 (15:43)
                    if sw:
                        tgt = max(tgt, sw[0][1]) if side > 0 else min(tgt, sw[0][1])
                    i_out = _spot_exit(day, i, side, stop, tgt)
                    k = _atm_leg(ctx_, picks, "HBH-01", day, i, side, i_out, risk)   # the weekly ATM call / put (A)
                    if k is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
        while n < len(bars) and bars[n][1] <= i:       # the candle closing at this print
            j = bars[n][0]
            if n >= 1 and np.isfinite(rs[j]):
                p = bars[n - 1][0]                     # B, the candle before the first opposite candle G (= j)
                if c[j] > o[j] and c[p] < o[p] and _hbh01_pair(b, rs, bj, n - 1, 1):    # G green after a bottom divergence: call
                    stop = min(float(l[p]), float(l[j]))       # the larger of the bottom's and the entry candle's extreme (17:38; A)
                    pend = (1, float(h[j]), stop, j)
                elif c[j] < o[j] and c[p] > o[p] and _hbh01_pair(b, rs, bj, n - 1, -1):  # G red after a top divergence: put
                    stop = max(float(h[p]), float(h[j]))
                    pend = (-1, float(l[j]), stop, j)
            n += 1


hbh01, hbh01_x = _place2("HBH-01")


# ── KSH-01 Kaushik Shah: Supertrend (7, 1) on NIFTY 15 minutes, the close flipping above the line buys the ATM call (below it the put); out on the flip back, at 15:02, at +Rs 2000 or -Rs 750 a lot ──
META_KSH01 = dict(sid="KSH-01", name="Supertrend (ATR 7, multiplier 1) on 15 minutes: the close flipping above the line buys the ATM call (below it the put); out on the flip back, at 15:02, at +Rs 2000 or -Rs 750 a lot",
                  chan="Kaushik Shah", video="MToVCJogZlo", tfs=(1,), limits="L3", origin="moved+completed")

KSH01_LOT = 65.0                        # the desk's NIFTY lot size (A)
KSH01_TGT = 2000.0 / KSH01_LOT          # a profit of Rs 2000 on the lot, in option points (21:33)
KSH01_STOP = 750.0 / KSH01_LOT          # a loss of Rs 750 on the lot, in option points (21:50)


def _ksh01_next(day, key, ist, i):
    """The row an order decided at snapshot i fills: the contract's next ask in a later minute (None: none)."""
    return next((y for y in range(i + 1, len(day.t)) if np.isfinite(ask(day, key, y)) and int(ist[y]) > int(ist[i])), None)


def _ksh01_flip(line, c, j):
    """+1 when the line was above the close at candle j-1 and is below it at j, -1 for the opposite, else 0."""
    if j < 1 or not (np.isfinite(line[j]) and np.isfinite(line[j - 1])):
        return 0
    if line[j - 1] > c[j - 1] and line[j] < c[j]:
        return 1
    if line[j - 1] < c[j - 1] and line[j] > c[j]:
        return -1
    return 0


def _ksh01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=3)                # NIFTY 15 minutes (00:24); three earlier sessions seed the ATR
    line, _dr = I.supertrend(b, 7, 1.0)                # Supertrend, ATR period 7, multiplier 1 (10:48)
    c = np.asarray(b.c, float)
    ist = _ist_min(day)
    bars = _closed_today(b)
    i_t = _idx(day, T(15, 2))                          # the clock exit 15:02 (19:34); -1: not recorded, the desk's 15:14 stands
    n = len(day.t)
    trades, busy, last, by_flip = 0, -1, None, False
    for q, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # closes up to 15:00, 3 trades a day (A)
            break
        side = _ksh01_flip(line, c, j)                 # +1: the line was above the close one candle earlier, now below it: the call (12:49, 13:31); -1: the exact opposite, the put (20:34)
        if not side:
            continue
        if d < busy or (d == busy and not by_flip):    # one position at a time (A): the flip that sells it may buy the other side
            continue
        key = _key(day, _atm(day, d), "C" if side > 0 else "P")    # the current weekly ATM option (A)
        if key is None:
            continue
        if last is not None and d == busy + 1 and key == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x = _ksh01_next(day, key, ist, d)
        if x is None:
            continue
        E = float(ask(day, key, x))                    # price paid: the next recorded ask
        x_f = next((dd for jj, dd in bars[q + 1:] if _ksh01_flip(line, c, jj) == -side), None)    # the flip back, at that candle's close (19:55)
        up_to = min([v for v in (x_f, i_t if i_t > d else None) if v is not None] or [n])
        y, why = None, None
        for r in range(x + 1, min(up_to, n)):          # the bid of the option against the price paid, every recorded minute (21:33, 21:50; A)
            bq = float(bid(day, key, r))
            if np.isfinite(bq) and (bq >= E + KSH01_TGT or bq <= E - KSH01_STOP):
                y = r
                break
        outs = [v for v in (y, x_f, i_t if i_t > d else None) if v is not None]
        i_out = min(outs) if outs else None            # first of target, stop, flip back, 15:02; else the desk's 15:14
        _leg(ctx_, picks, "KSH-01", day, key, day.t[d], None if i_out is None else day.t[i_out], frac=0.95,
             risk_frac=min(max(KSH01_STOP / E, MIN_RISK_FRAC), 0.95))    # sized on the Rs 750 stop (A)
        trades += 1
        busy, last = (i_out if i_out is not None else n), key
        by_flip = i_out is not None and i_out == x_f and y != i_out


ksh01, ksh01_x = _place2("KSH-01")


# ── MRK-01 marketfeed: bullish flag on NIFTY 5 minutes, a close above the consolidation buys the call, stop just under it, target 1% ──
META_MRK01 = dict(sid="MRK-01", name="Bullish flag on 5 minutes: after a strong rise and a downward consolidation, a close above the consolidation's high buys the call (bear flag: close below the low, the put); stop just beyond the consolidation; target 1% of NIFTY",
                  chan="marketfeed", video="k22dBXDk980", tfs=(1,), limits="L3", origin="moved+completed")

MRK01_BUF = 0.5 / 850.0           # "50 P or even 60 p" under a low of "850 rupees or 800" (04:19-05:02): 0.5 / 850 of the price, the first values (A)
MRK01_TGT = 0.01                  # "a target of 1 percentage" (03:35, 05:32): 1% of NIFTY's level


def _mrk01_boxes(b, n: int = 6, k: float = 2.0):
    """The plan's _boxes (last 6 candles within 2 x ATR, grows while candles close inside, first close beyond breaks it),
    the same logic with the box's first candle kept: {j: (side, high, low, start)} for every breaking bar j (A)."""
    atr = _atr14(b)
    h, l, c, off = np.asarray(b.h, float), np.asarray(b.l, float), np.asarray(b.c, float), np.asarray(b.off)
    out, box = {}, None
    day0 = int(np.argmax(off == 0)) if (off == 0).any() else len(c)
    for j in range(day0, len(c)):
        if box is not None:
            hi, lo, s0 = box
            if c[j] > hi or c[j] < lo:
                out[j] = (1 if c[j] > hi else -1, hi, lo, s0)
                box = None
            else:
                box = (max(hi, h[j]), min(lo, l[j]), s0)
            continue
        if j - n + 1 >= day0 and np.isfinite(atr[j]):
            hi, lo = float(h[j - n + 1:j + 1].max()), float(l[j - n + 1:j + 1].min())
            if hi - lo <= k * float(atr[j]):
                box = (hi, lo, j - n + 1)
    return out


def _mrk01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A: his chart is a 5-minute one, 02:08); a day of history warms the ATR
    atr = _atr14(b)
    boxes = _mrk01_boxes(b)
    c = np.asarray(b.c, float)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # to 15:00, 3 trades a day (A)
            break
        if j not in boxes:
            continue
        side, hi, lo, s0 = boxes[j]                    # the close beyond the consolidation: the breakout (03:35; A: a close)
        # strong move up (down) first (02:50): 2 x ATR over the 10 candles before the box, measured today only (A)
        if s0 < 1 or s0 - 1 - 10 < 0 or int(b.off[s0 - 1 - 10]) != 0 or not _moved(b, atr, s0 - 1, side):
            continue
        # then a consolidation drifting down (up for the put): the box's last close is beyond the close before the box (02:50; A)
        if not side * (c[j - 1] - c[s0 - 1]) < 0:
            continue
        stop = (lo - MRK01_BUF * c[j]) if side > 0 else (hi + MRK01_BUF * c[j])   # just below the consolidation low (03:22; A: the buffer)
        risk = side * (c[j] - stop)
        if not risk > 0 or d <= busy:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = c[j] * (1 + side * MRK01_TGT)            # target 1% of NIFTY (05:32)
        i_out = _spot_exit(day, d, side, stop, tgt)
        k = _atm_leg(ctx_, picks, "MRK-01", day, d, side, i_out, risk)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


mrk01, mrk01_x = _place2("MRK-01")


# ── MRK-02 marketfeed: 5 EMA crosses the 20 EMA on NIFTY 5 minutes, the crossing candle's close buys the call (put), stop the previous candle's low (high), target 1% ──
META_MRK02 = dict(sid="MRK-02", name="5 EMA crosses the 20 EMA on 5 minutes: the close of the crossing candle buys the call (cross down: the put); stop the previous candle's low (high); target 1% of NIFTY",
                  chan="marketfeed", video="k22dBXDk980", tfs=(1,), limits="L3", origin="moved+completed")

MRK02_TGT = 0.01                  # "a 1% to 1.2% Target" (08:07): the first value, 1% of NIFTY's level


def _mrk02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A); two earlier sessions warm the 20 EMA
    c = np.asarray(b.c, float)
    e5, e20 = I.ema(c, 5), I.ema(c, 20)                # a 5 EMA and a 20 EMA (06:25, 06:50)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3 or j < 20:    # to 15:00, 3 trades a day (A)
            break
        if d <= busy:
            continue
        # the 5 EMA crosses the 20 EMA from below (07:07) / from above (06:25): this close beyond, the close before not (A)
        side = 1 if (e5[j] > e20[j] and e5[j - 1] <= e20[j - 1]) else (-1 if (e5[j] < e20[j] and e5[j - 1] >= e20[j - 1]) else 0)
        if not side:
            continue
        stop = float(b.l[j - 1]) if side > 0 else float(b.h[j - 1])   # the low (high) of the previous candle (07:48)
        risk = side * (c[j] - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = c[j] * (1 + side * MRK02_TGT)            # target 1% of NIFTY (08:07)
        i_out = _spot_exit(day, d, side, stop, tgt)
        k = _atm_leg(ctx_, picks, "MRK-02", day, d, side, i_out, risk)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


mrk02, mrk02_x = _place2("MRK-02")


# ── MRK-03 marketfeed: previous day's range breakout on NIFTY 5 minutes, stop the previous candle's low (high), target 1.5 x risk, not in the first 15 / last 30 minutes ──
META_MRK03 = dict(sid="MRK-03", name="Previous-range breakout on 5 minutes: a close above the previous day's high buys the call, below its low the put; stop the previous candle's low (high); target 1.5 x risk; none in the first 15 and last 30 minutes",
                  chan="marketfeed", video="k22dBXDk980", tfs=(1,), limits="L3", origin="moved+completed")

MRK03_RR = 1.5                    # "a target of 1.5 is to 1" (11:50): the first of 1.5 and 2


def _mrk03_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # the high and low of the previous daily candle (10:27)
    if prev is None:
        return
    pdh, pdl = float(prev[0]), float(prev[1])
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A)
    c = np.asarray(b.c, float)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # no entry in the last 30 minutes (12:40): to 15:00; 3 trades a day (A)
            break
        if int(b.start[j]) < T(9, 25) or j < 1 or d <= busy:   # none in the first 15 minutes (12:24): the first entry fills at 09:30
            continue
        # a close beyond the previous day's high / low, the close before not beyond it (10:44; A: the crossing, a close)
        side = 1 if (c[j] > pdh and c[j - 1] <= pdh) else (-1 if (c[j] < pdl and c[j - 1] >= pdl) else 0)
        if not side:
            continue
        stop = float(b.l[j - 1]) if side > 0 else float(b.h[j - 1])   # at least below the previous candle's low (11:37)
        risk = side * (c[j] - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = c[j] + side * MRK03_RR * risk            # target 1.5 to 1 (11:50)
        i_out = _spot_exit(day, d, side, stop, tgt)
        k = _atm_leg(ctx_, picks, "MRK-03", day, d, side, i_out, risk)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


mrk03, mrk03_x = _place2("MRK-03")


# ── MRK-04 marketfeed: NR7 previous-day range breakout on NIFTY 5 minutes, stop the previous candle's low (high), target 1.5 x risk, not in the first 15 / last 30 minutes ──
META_MRK04 = dict(sid="MRK-04", name="NR7 range breakout on 5 minutes: only when the previous day had the narrowest range of the last 7 days, a close above its high buys the ATM call (below its low the put); stop the previous candle's low (high); target 1.5 x risk; none in the first 15 and last 30 minutes",
                  chan="marketfeed", video="k22dBXDk980", tfs=(1,), limits="L3", origin="moved+completed")

MRK04_RR = 1.5                    # "a target of 1.5 is to 1" (11:50): the first of 1.5 and 2


def _mrk04_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = _prev_hlc(days, di)                         # the high and low of the previous daily candle (10:27)
    if prev is None:
        return
    pdh, pdl = float(prev[0]), float(prev[1])
    if di < 7:                                         # seven earlier sessions are needed: none, no trade (A)
        return

    def rng(x):                                        # a session's range: its highest less its lowest NIFTY print
        sp = np.asarray(days[x].spot, float)
        return float(np.nanmax(sp) - np.nanmin(sp))
    r1 = rng(di - 1)                                   # NR7: the previous day's range under each of the six sessions before it (15:41; A)
    if not all(r1 < rng(x) for x in range(di - 7, di - 1)):
        return
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A)
    c = np.asarray(b.c, float)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # no entry in the last 30 minutes (12:40): to 15:00; 3 trades a day (A)
            break
        if int(b.start[j]) < T(9, 25) or j < 1 or d <= busy:   # none in the first 15 minutes (12:24): the first entry fills at 09:30
            continue
        # a close beyond the previous day's high / low, the close before not beyond it (10:44; A: the crossing, a close)
        side = 1 if (c[j] > pdh and c[j - 1] <= pdh) else (-1 if (c[j] < pdl and c[j - 1] >= pdl) else 0)
        if not side:
            continue
        stop = float(b.l[j - 1]) if side > 0 else float(b.h[j - 1])   # at least below the previous candle's low (11:37)
        risk = side * (c[j] - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        tgt = c[j] + side * MRK04_RR * risk            # target 1.5 to 1 (11:50)
        i_out = _spot_exit(day, d, side, stop, tgt)
        k = _atm_leg(ctx_, picks, "MRK-04", day, d, side, i_out, risk)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


mrk04, mrk04_x = _place2("MRK-04")


# ── NJT-01 Neeraj Joshi Talks: optimal trade entry, the first print back at 61.8% of the last fractal swing leg with the 50 EMA side, stop beyond 78.6%, target the swing's end ──
META_NJT01 = dict(sid="NJT-01", name="Optimal trade entry on NIFTY 5 minutes: with the 50 EMA side, the first print back at the 61.8% level of the last fractal swing leg buys the call (put); stop 0.05% beyond 78.6%, target the swing's end",
                  chan="Neeraj Joshi Talks", video="q5aSOy1u1ao", tfs=(1,), limits="L3", origin="moved+completed")

NJT01_ENTRY = 0.618                      # he enters at the 61.8% level, "so that your trade is executed" (09:59)
NJT01_STOP = 0.786                       # the stop sits just beyond the 78.6% level (10:08)
NJT01_WARM = 50                          # earlier 5-minute candles needed for the 50 EMA (A)


def _njt01_swing(b, j, side):
    """The last swing leg known at the close of bar j for a trade in direction side: up leg (side +1) = the newest confirmed
    fractal high H with the newest fractal low L before it, H above L; down leg = the newest fractal low with the newest
    fractal high before it. Returns (q_end, q_start, end, start) or None."""
    fe = _frac_list(b, j, side > 0)[:1]
    if not fe:
        return None
    qe, pe = fe[0]
    fs = [(q, p) for q, p in _frac_list(b, j, side < 0) if q < qe][:1]
    if not fs or side * (pe - fs[0][1]) <= 0:
        return None
    return qe, fs[0][0], pe, fs[0][1]


def _njt01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A); the previous session's fractals may serve (A)
    ist = _ist_min(day)
    if not len(day.t) or int((b.off < 0).sum()) < NJT01_WARM:
        return
    tr = _trend50(b.c)                                 # up = above the 50 EMA: calls only, down: puts only (09:03; A: the plan's trend default)
    bars = _closed_today(b)
    nb, side_tr = 0, 0
    sw = {}                                            # side -> (key, level 61.8, level 78.6, swing end) of the swing now live
    dead, used = set(), set()                          # swings cancelled by a print through 78.6%; swings already entered (A: one per swing)
    trades, busy, last = 0, -1, None
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        s = float(day.spot[i])
        side = side_tr
        if np.isfinite(s) and side and side in sw:     # the print is tested against the swing known from the candles closed before it
            key, l61, l78, end = sw[side]
            if key not in dead and key not in used:
                if side * (s - l78) <= 0:              # a print through 78.6% before the entry cancels the set-up (A)
                    dead.add(key)
                elif side * (s - l61) <= 0:            # the first print back at 61.8% (or deeper, in the zone) (09:28, 09:59)
                    used.add(key)
                    if i > busy:                       # one position at a time (A); the swing is used up even then
                        stop = l78 - side * TOL * l78  # just beyond 78.6%: 0.05% (10:08; A)
                        risk = side * (s - stop)
                        if risk > 0 and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last):
                            i_out = _spot_exit(day, i, side, stop, end)    # the target near the other end of the move (10:26; A: the swing's end), no 1:2 added; else 15:14
                            k = _atm_leg(ctx_, picks, "NJT-01", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
                            if k is not None:
                                trades += 1
                                busy, last = (i_out if i_out is not None else len(day.t)), k
        while nb < len(bars) and bars[nb][1] <= i:     # candles that close at this print: known from the next one
            j, d = bars[nb]
            nb += 1
            side_tr = int(tr[j])
            for sd in (1, -1):
                g = _njt01_swing(b, j, sd)
                if g is None:
                    sw.pop(sd, None)
                    continue
                qe, qs, pe, ps = g
                key = (sd, qe, qs)
                if sw.get(sd, (None,))[0] == key:
                    continue
                span = sd * (pe - ps)                         # an up leg: 61.8% / 78.6% back from its end towards its start (09:28); the mirror for a put
                l61, l78 = pe - sd * NJT01_ENTRY * span, pe - sd * NJT01_STOP * span
                sw[sd] = (key, l61, l78, pe)
                i0 = int(np.searchsorted(ist, int(b.start[qe]))) if int(b.off[qe]) == 0 else 0
                if any(np.isfinite(x) and sd * (x - l78) <= 0 for x in day.spot[i0:i + 1]):   # prints since the swing's end already through 78.6%
                    dead.add(key)


njt01, njt01_x = _place2("NJT-01")


# ── PRT-06 Pushkar Raj Thakur: a shooting star at the top of a move (an inverted hammer at the bottom), the next candle's body closes beyond its low (high), in at that close, stop the star's far end, 1:2 ──
META_PRT06 = dict(sid="PRT-06", name="Shooting star at the top / inverted hammer at the bottom of the move on 5 minutes: the next candle must close (body) beyond its low (high); enter at that close; stop the star's far end; 1:2",
                  chan="Pushkar Raj Thakur: Stock Market Educator", video="98HGZq8stag", tfs=(1,), limits="L3", origin="moved+completed")


def _prt06_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (05:03; A: moved from Bank Nifty)
    if int((b.off < 0).sum()) < 14:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    atr = _atr14(b)
    shape = _star(o, h, l, c) & (np.abs(c - o) > 0)    # the long wick at least twice the body, colour free (01:56; A: the plan's star, a zero body is not one)
    ist = _ist_min(day)
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        s = j - 1                                      # the pattern candle: the one before the confirming candle (02:57)
        if s < 0 or int(b.off[s]) != 0 or not bool(shape[s]):
            continue
        # a shooting star counts at the top of the move (a rise before it), an inverted hammer at the bottom (a fall before it) (01:40; A: 2 x ATR over 10 candles)
        if _moved(b, atr, s, 1) and c[j] < l[s]:       # the next candle's body closes under the star's low (02:57): the put
            side, stop = -1, float(h[s])               # the stop at the star's high (03:05)
        elif _moved(b, atr, s, -1) and c[j] > h[s]:    # the inverted hammer: the next candle's body closes over its high (00:49): the call
            side, stop = 1, float(l[s])                # the stop at the hammer's low (A: the mirror)
        else:
            continue
        s_in = float(c[j])                             # in at the confirming candle's close (02:57; A)
        risk = side * (s_in - stop)
        if risk > 0 and d > busy and not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):
            i_out = _spot_exit(day, d, side, stop, s_in + side * 2 * risk)    # a NIFTY print at the stop or 1:2 (A: he names no target); else the desk's 15:14
            k = _atm_leg(ctx_, picks, "PRT-06", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
            if k is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k


prt06, prt06_x = _place2("PRT-06")


# ── RJU-01 Rishi Juneja: Ashwani Gujral's 20-200 on NIFTY 3 minutes, a big candle closing beyond the 200 EMA with the 20 EMA rising and the candle close to the 200 buys the call, stop the signal candle's low, stop to cost then a trail ──
META_RJU01 = dict(sid="RJU-01", name="Ashwani Gujral's 20-200 on the 3-minute chart: a big candle closing above the 200 EMA, 20 EMA rising, close to the 200 EMA, buys the call (mirror: put); stop the signal candle's low; trail",
                  chan="Rishi Juneja", video="3VO6IeYXjiM", tfs=(1,), limits="L3", origin="completed")

RJU01_NEAR = 0.0025                     # "close to the 200 EMA" (30:07): at most 0.25% of the close away (A: ours, wide enough for his own Kotak example)


def _rju01_exit(day, bars, n, b, side, s_in, stop0):
    """His stop: the signal candle's far end; the first NIFTY print beyond the entry level (in profit) moves it to the entry
    (42:24); after each closed candle it moves up to that candle's low (down to its high for a put), the candle just closed
    being 'the previous candle' for the next print (43:30); never loosened. Each print is tested against the stop set before it.
    Returns the snapshot of the first print at or through the stop, or None."""
    stop, be = float(stop0), False
    closes = {int(dd): jj for jj, dd in bars[n + 1:]}      # candles that close after the entry, by their decision snapshot
    for m in range(bars[n][1] + 1, len(day.t)):
        s = float(day.spot[m])
        if np.isfinite(s):
            if side * (s - stop) <= 0:
                return m
            if not be and side * (s - s_in) > 0:
                be = True
                stop = max(stop, s_in) if side > 0 else min(stop, s_in)
        jj = closes.get(m)
        if jj is not None and be:                      # the trail starts once the trade is in profit and the stop is at cost (A)
            x = float(b.l[jj]) if side > 0 else float(b.h[jj])
            stop = max(stop, x) if side > 0 else min(stop, x)
    return None


def _rju01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 3, n_prev=3)                 # NIFTY 3 minutes (17:46); three earlier sessions warm the 200 EMA
    if int((b.off < 0).sum()) < 200:
        return
    c = np.asarray(b.c, float)
    o, h, l = (np.asarray(x, float) for x in (b.o, b.h, b.l))
    e20, e200 = I.ema(c, 20), I.ema(c, 200)            # 20 EMA and 200 EMA (17:46)
    atr = _atr14(b)
    big = _big(o, h, l, c)                             # "moree baajo", a very big candle (25:49; A: the plan's measure)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy or not big[j] or not np.isfinite(e200[j]):    # one position at a time (A)
            continue
        side = 1 if c[j] > e200[j] else -1 if c[j] < e200[j] else 0    # the close beyond the 200 EMA: above = long, below = short (17:46, 21:33)
        if side == 0 or side * (c[j] - o[j]) <= 0:     # a big candle in his direction: green for the call, red for the put (25:49)
            continue
        if _slope(e20, atr, j) != side:                # the 20 EMA rising (falling): not flat (21:33; A: the plan's slope measure)
            continue
        if abs(c[j] - e200[j]) > RJU01_NEAR * c[j]:    # close to the 200 EMA (29:48, 40:17; A)
            continue
        stop = float(l[j]) if side > 0 else float(h[j])    # the signal candle's low (high for a put) (42:19)
        risk = side * (c[j] - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _rju01_exit(day, bars, n, b, side, float(day.spot[d]), stop)   # no target: the stop moved to cost and trailed is his exit (41:37)
        k = _atm_leg(ctx_, picks, "RJU-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


rju01, rju01_x = _place2("RJU-01")


# ── SBH-03 Siddharth Bhanushali: Stochastic 75/25 with a rising / falling 62 average, a print beyond the signal candle, stop its other end, 1:2 ──
META_SBH03 = dict(sid="SBH-03", name="Stochastic 75/25 with a 62 moving average on 5 minutes: with the average rising, the stochastic coming back above 25 buys the call on a print over that candle's high (falling average and a return under 75: the put); stop its other end; 1:2",
                  chan="SIDDHARTH BHANUSHALI", video="c-3dOeiaqhc", tfs=(1,), limits="L3", origin="moved+completed")


def _sbh03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A: moved from the daily chart, 16:16)
    if int((b.off < 0).sum()) < 70:
        return
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    K, _D = I.stochastic(b, 14, 3, 3)                  # Stochastic 14, 3, 3, the smoothed %K (A: platform default)
    ma = I.sma(c, 62)                                  # the 62 moving average (05:35; A: simple)
    atr = _atr14(b)
    ist = _ist_min(day)
    bars = _closed_today(b)
    pend = None                                        # (side, trigger, stop): the waiting signal candle
    trades, busy, last, n = 0, -1, None, 0
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        s = float(day.spot[i])
        if pend is not None and np.isfinite(s):
            side, trig, stop = pend
            if side * (s - stop) <= 0:                 # the other end of the candle reached before the entry: the signal is gone (A)
                pend = None
            elif side * (s - trig) > 0:                # a print above the signal candle's high (below its low) (07:56, 14:11)
                pend = None                            # used, a trade or not (A)
                if i > busy and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last):
                    risk = side * (s - stop)
                    i_out = _spot_exit(day, i, side, stop, s + 2 * side * risk)   # stop its other end (07:56); 1:2 (07:59; A: the first value); else 15:14
                    k = _atm_leg(ctx_, picks, "SBH-03", day, i, side, i_out, risk)   # the weekly ATM call / put (A)
                    if k is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
        while n < len(bars) and bars[n][1] <= i:       # the candle closing at this print
            j = bars[n][0]
            if j >= 1 and np.isfinite([K[j], K[j - 1]]).all():
                sl = _slope(ma, atr, j)                # rising / falling = 0.25 x ATR over 5 candles (A: the plan's slope)
                if sl > 0 and K[j - 1] <= 25 < K[j]:   # 25 (6:31): under it, then back above it on this close (01:06, 07:53)
                    pend = (1, float(h[j]), float(l[j]))
                elif sl < 0 and K[j - 1] >= 75 > K[j]:    # 75: over it, then back under it (14:06)
                    pend = (-1, float(l[j]), float(h[j]))
            n += 1


sbh03, sbh03_x = _place2("SBH-03")


# ── SDI-01 Stock Dictionary: trendline break + trend change on NIFTY 5 minutes; the close above the previous high makes the breakout candle, a later close above ITS high buys, stop its low, 1:2 ──
META_SDI01 = dict(sid="SDI-01", name="Trendline break + trend change on 5 minutes: higher low, close above the line, close above the previous high (breakout candle), then a close above that candle's high buys the ATM call; stop its low; 1:2 (mirror: put)",
                  chan="Stock Dictionary.", video="wpAgGHeCUl0", tfs=(1,), limits="L3", origin="moved+completed")


def _sdi01_setups(b, bars, side):
    """Every breakout candle B of one side, in order: (position of B in bars, previous high P). A trendline break (the plan's _tl_break:
    03:35) arms P = the line's second point (the last confirmed fractal high before it, 02:08); B = the first candle at or after the break
    that closes above P (02:18) while the trend change pattern stands (01:31): the last two confirmed fractal lows rise (a lower high
    for a put). Side -1 is the exact mirror."""
    out, arm = [], None
    h, l, c = np.asarray(b.h, float), np.asarray(b.l, float), np.asarray(b.c, float)
    for n, (j, d) in enumerate(bars):
        if j >= 1 and _tl_break(b, j, side):
            arm = float(_frac_list(b, j - 1, side > 0)[0][1])          # P: the line's second point
        if arm is None or side * (c[j] - arm) <= 0:
            continue
        fl = _frac_list(b, j, side < 0)[:2]                            # the lows (highs for a put) of the trend change
        if len(fl) == 2 and side * (fl[0][1] - fl[1][1]) > 0:
            out.append((n, arm))
            arm = None
    return out


def _sdi01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A), today and the previous session (the plan's trendline)
    bars, ist = _closed_today(b), _ist_min(day)
    if not bars:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    sigs = []                                          # (decision snapshot, side, entry candle)
    for side in (1, -1):
        for n0, P in _sdi01_setups(b, bars, side):
            j0 = bars[n0][0]
            hB = float(h[j0] if side > 0 else l[j0])   # the breakout candle's high (low for a put) (02:18)
            for j, d in bars[n0 + 1:]:
                if side * (c[j] - P) <= 0:             # a close back through the previous high cancels it (A: the plan's retest rule)
                    break
                if side * (c[j] - hB) > 0:             # the first later close beyond it: "break" read as a close (A)
                    sigs.append((d, side, j))
                    break
    trades, busy, last = 0, -1, None
    for d, side, j in sorted(sigs):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:
            break
        stop = float(l[j] if side > 0 else h[j])       # the entry candle's other end (A)
        risk = side * (float(c[j]) - stop)
        if d <= busy or not risk > 0:                  # one position at a time (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, float(c[j]) + 2 * side * risk)    # 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "SDI-01", day, d, side, i_out, risk)           # the current weekly ATM call / put (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


sdi01, sdi01_x = _place2("SDI-01")


# ── SDI-02 Stock Dictionary: trendline break + trend change on NIFTY 5 minutes; after the breakout candle the retest of the previous high, the first candle back to it that closes above it buys, stop its low, 1:2 ──
META_SDI02 = dict(sid="SDI-02", name="Trendline break + trend change on 5 minutes, then break-and-retest of the previous high: the first candle back to it that closes above it (rejection) buys the ATM call; stop its low; 1:2 (mirror: put)",
                  chan="Stock Dictionary.", video="wpAgGHeCUl0", tfs=(1,), limits="L3", origin="moved+completed")


def _sdi02_setups(b, bars, side):
    """Every breakout candle B of one side, in order: (position of B in bars, previous high P). A trendline break (the plan's _tl_break:
    03:35) arms P = the line's second point (the last confirmed fractal high before it, 02:08); B = the first candle at or after the break
    that closes above P (02:18) while the trend change pattern stands (01:31): the last two confirmed fractal lows rise (a lower high
    for a put). Side -1 is the exact mirror."""
    out, arm = [], None
    h, l, c = np.asarray(b.h, float), np.asarray(b.l, float), np.asarray(b.c, float)
    for n, (j, d) in enumerate(bars):
        if j >= 1 and _tl_break(b, j, side):
            arm = float(_frac_list(b, j - 1, side > 0)[0][1])          # P: the line's second point
        if arm is None or side * (c[j] - arm) <= 0:
            continue
        fl = _frac_list(b, j, side < 0)[:2]                            # the lows (highs for a put) of the trend change
        if len(fl) == 2 and side * (fl[0][1] - fl[1][1]) > 0:
            out.append((n, arm))
            arm = None
    return out


def _sdi02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (A), today and the previous session (the plan's trendline)
    bars, ist = _closed_today(b), _ist_min(day)
    if not bars:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    sigs = []                                          # (decision snapshot, side, entry candle)
    for side in (1, -1):
        for n0, P in _sdi02_setups(b, bars, side):
            n = _retest(b, bars, n0, P, side)          # the first later candle back at the previous high (low) that closes beyond it again: the rejection candle (02:23, 02:28); a close back through it first cancels (the plan's retest)
            if n is not None:
                sigs.append((bars[n][1], side, bars[n][0]))
    trades, busy, last = 0, -1, None
    for d, side, j in sorted(sigs):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:
            break
        stop = float(l[j] if side > 0 else h[j])       # the rejection candle's other end (A)
        risk = side * (float(c[j]) - stop)
        if d <= busy or not risk > 0:                  # one position at a time (A)
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, float(c[j]) + 2 * side * risk)    # 1:2 (A); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "SDI-02", day, d, side, i_out, risk)           # the current weekly ATM call / put (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


sdi02, sdi02_x = _place2("SDI-02")


# ── SIM-03 The Simple Trade: candles outside the Bollinger (20, 1) band + RSI beyond 70 / 30 on a narrow or inside-value CPR day, SAR the stop ──
META_SIM03 = dict(sid="SIM-03", name="Scalping with four tools: candles above the upper Bollinger (20, 1) band on a narrow or inside-value CPR day with RSI above 70 buys the call (below the lower band: put); Parabolic SAR is the stop and exit",
                  chan="The Simple Trade", video="uEYdTJhWAwc", tfs=(1,), limits="L3", origin="completed")


def _sim03_ctx(ctx_, picks, days, di):
    day = days[di]
    p0 = _prev_hlc(days, di)                           # the CPR of today from the previous session (02:12)
    if p0 is None:
        return
    _p, lo0, hi0 = _cpr(*p0)
    wr = _width_vs_past(days, di, "cpr")               # narrow: under the average of the previous 5 sessions' widths (A: the plan's measure)
    pp = _prev_hlc(days, di - 1) if di >= 1 else None
    inside = False                                     # inside value: today's CPR wholly inside the previous session's CPR (01:57)
    if pp is not None:
        _q, lop, hip = _cpr(*pp)
        inside = bool(lo0 >= lop and hi0 <= hip)
    if not ((wr is not None and wr < 1.0) or inside):  # a narrow or an inside-value CPR day, else no trade (01:57, 05:32)
        return
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A)
    if int((b.off < 0).sum()) < 30:
        return
    c = np.asarray(b.c, float)
    rs = I.rsi(c, 14)                                  # RSI 14, the default (02:52)
    _mid, up, lw = I.bollinger(c, 20, 1.0)             # Bollinger length 20, standard deviation 1 (00:47, 05:22)
    sar, _trd = I.psar(b, 0.02, 0.2)                   # Parabolic SAR at its default 0.02 / 0.02 / 0.2 (04:18), running on over the sessions as a chart draws it (A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy or not np.isfinite([rs[j], up[j], lw[j], sar[j]]).all():
            continue
        side = 0
        if c[j] > up[j] and rs[j] > 70 and sar[j] < c[j]:      # above the upper band, RSI over 70 (03:02, 05:22), the SAR under the candle as its stop
            side = 1
        elif c[j] < lw[j] and rs[j] < 30 and sar[j] > c[j]:    # the mirror below the lower band (01:39; A: RSI 30)
            side = -1
        if not side:
            continue
        risk = side * (c[j] - sar[j])                  # sizing only: the SAR is the stop (05:08)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _next_close(bars, n, lambda q: side * (c[q] - sar[q]) < 0)   # out when a candle closes beyond the SAR (05:42); no target (his own exit)
        k = _atm_leg(ctx_, picks, "SIM-03", day, d, side, i_out, risk)   # the weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


sim03, sim03_x = _place2("SIM-03")


# ── SMH-01 Strike Money Hindi: three Supertrends (10,1), (11,2), (12,3) on NIFTY 15 minutes, all green buys the call, all red the put; out when any one turns, 1:5 ──
META_SMH01 = dict(sid="SMH-01", name="Triple Supertrend on NIFTY 15 minutes (10,1), (11,2), (12,3): the close where all three are green buys the ATM call, all red the put; out when any one turns against (stop and trail in one), target 1:5",
                  chan="Strike Money Hindi", video="XWQMlY2iSfM", tfs=(1,), limits="L3", origin="completed")

SMH01_SET = ((10, 1.0), (11, 2.0), (12, 3.0))     # length and factor of the three lines (03:08-03:34)
SMH01_RR = 5.0                                    # risk to reward 1:5, the first value he states (05:49)


def _smh01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=3)                # NIFTY 15 minutes (06:20); three earlier sessions seed the ATRs
    dirs, lines = [], []
    for n_, f_ in SMH01_SET:
        ln, dr = I.supertrend(b, n_, f_)
        dirs.append(np.where(np.isfinite(ln), dr, 0))
        lines.append(np.asarray(ln, float))
    allc = np.where((dirs[0] == dirs[1]) & (dirs[1] == dirs[2]), dirs[0], 0)     # +1 all green, -1 all red, 0 they disagree (04:10, 11:12)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last, by_close = 0, -1, None, False
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # closes up to 15:00, 3 trades a day (A)
            break
        side = int(allc[j])
        if not side or j < 1 or int(allc[j - 1]) == side:   # the candle on which all three come to one colour (04:13), not every candle after it
            continue
        if d < busy or (d == busy and not by_close):   # one position at a time (A)
            continue
        c = float(b.c[j])
        near = [float(x[j]) for x in lines]            # his stop is a line turning (04:13): the first to turn is the one nearest to price, so it measures the risk of the 1:5 (A)
        risk = side * (c - (max(near) if side > 0 else min(near)))
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_e = _next_close(bars, n, lambda q: any(int(dr[q]) != side for dr in dirs))    # any one of the three turns: his stop, his trail and his exit, at that close (04:13, 05:39, 07:07)
        x_t = _first(day, d, len(day.t) - 1, lambda s: side * (s - (c + side * SMH01_RR * risk)) >= 0)    # target 1:5 (05:49)
        outs = [x for x in (x_e, x_t) if x is not None]
        i_out = min(outs) if outs else None            # whichever comes first; else the desk's 15:14
        k = _atm_leg(ctx_, picks, "SMH-01", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k
        by_close = i_out is not None and i_out == x_e and i_out != x_t


smh01, smh01_x = _place2("SMH-01")


# ── SMH-02 Strike Money Hindi: ADX (14) crossing above 20 on NIFTY 5 minutes, the Supertrend colour gives the side, the stop is the Supertrend line ──
META_SMH02 = dict(sid="SMH-02", name="Supertrend plus ADX: when ADX (14) crosses above 20 from below, the Supertrend colour sets the side (red: put, green: call); stop at the Supertrend line, which trails and is the exit; 5 minutes",
                  chan="Strike Money Hindi", video="XWQMlY2iSfM", tfs=(1,), limits="L3", origin="completed")


def _smh02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A: he shows a daily chart and says any timeframe; the plan's default)
    line, dirn = I.supertrend(b, 10, 3.0)              # Supertrend, platform default 10 and 3 (A)
    adx, _p, _m = I.adx(b, 14)                         # ADX 14, the ADX line (A: the platform default, 12:46)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # closes up to 15:00, 3 trades a day (A)
            break
        if j < 1 or not (np.isfinite(adx[j]) and np.isfinite(adx[j - 1]) and np.isfinite(line[j])):
            continue
        if not (adx[j - 1] <= 20 and adx[j] > 20):     # ADX goes from under 20 to over 20 (13:39)
            continue
        side = int(dirn[j])                            # Supertrend green: the call, red: the put (13:52)
        if d <= busy:
            continue
        c = float(b.c[j])
        risk = side * (c - float(line[j]))             # the stop is where the Supertrend line is (16:06)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        # the stop follows the line: after each close the latest closed candle's line value, hit by NIFTY's print; the line never moves against the trade
        i_out, stop, i_from = None, float(line[j]), d
        for jj, dd in bars[n + 1:]:
            i_out = _first(day, i_from, dd, lambda s, st=stop: side * (s - st) <= 0)
            if i_out is not None:
                break
            if np.isfinite(line[jj]) and int(dirn[jj]) == side:
                stop = float(line[jj])
            else:
                i_out = dd                             # the candle closed beyond the line: the stop is hit
                break
            i_from = dd
        else:
            i_out = _first(day, i_from, len(day.t) - 1, lambda s, st=stop: side * (s - st) <= 0)
        k = _atm_leg(ctx_, picks, "SMH-02", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


smh02, smh02_x = _place2("SMH-02")


# ── SMH-03 Strike Money Hindi: Supertrend plus the Ichimoku cloud on NIFTY 5 minutes, green and a close above the cloud buys the call (red and below it the put), 1:5, out when the Supertrend turns ──
META_SMH03 = dict(sid="SMH-03", name="Supertrend plus Ichimoku cloud on 5 minutes: with Supertrend green and price closing out above the cloud buy the ATM call (red and below the cloud: put); stop the signal candle's far end; target 1:5; out when Supertrend turns",
                  chan="Strike Money Hindi", video="XWQMlY2iSfM", tfs=(1,), limits="L3", origin="completed")

SMH03_RR = 5.0                                    # risk to reward 1:5, the first value he states (19:12)


def _smh03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes, the first of his 5 or 15 (18:20); earlier sessions fill the cloud's 78 candles
    line, dirn = I.supertrend(b, 10, 3.0)              # Supertrend, platform default 10 and 3 (A)
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    _t, _k, ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)    # the standard 9 / 26 / 52 / 26 (A); the cloud as plotted at each candle
    top, bot = np.fmax(ca, cb), np.fmin(ca, cb)
    ist = _ist_min(day)
    bars = _closed_today(b)

    def sig(q):                                         # +1: Supertrend green and the close above the cloud, -1: red and below it (18:51, 20:26)
        if q < 0 or not (np.isfinite(line[q]) and np.isfinite(top[q]) and np.isfinite(bot[q])):
            return 0
        if dirn[q] > 0 and c[q] > top[q]:
            return 1
        if dirn[q] < 0 and c[q] < bot[q]:
            return -1
        return 0

    trades, busy, last, by_close = 0, -1, None, False
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # closes up to 15:00, 3 trades a day (A)
            break
        side = sig(j)
        if not side or sig(j - 1) == side:             # the candle on which both conditions come true (they may come together, 18:51), not every one after it
            continue
        if d < busy or (d == busy and not by_close):   # one position at a time (A)
            continue
        stop = float(l[j] if side > 0 else h[j])       # no stop in his words here: the signal candle's far end (A, the plan's default)
        risk = side * (c[j] - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        x_e = _next_close(bars, n, lambda q: int(dirn[q]) != side)    # the Supertrend turns against it: out at that close (19:26)
        x_s = _spot_exit(day, d, side, stop, float(c[j]) + side * SMH03_RR * risk, None, x_e)    # a NIFTY print at the stop, or 1:5 (19:12), up to that close
        outs = [x for x in (x_s, x_e) if x is not None]
        i_out = min(outs) if outs else None            # else the desk's 15:14
        k = _atm_leg(ctx_, picks, "SMH-03", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k
        by_close = i_out is not None and i_out == x_e and i_out != x_s


smh03, smh03_x = _place2("SMH-03")


# ── SMT-01 Stock Market Telugu Tips: the 9:20 strategy, a close beyond the first 5-minute candle's high / low, stop its low if big else the first candle's low, 1:2 ──
META_SMT01 = dict(sid="SMT-01", name="9:20 strategy on NIFTY 5 minutes: a candle closing above (below) the 9:15 candle's high (low) buys the ATM call (put) at its close; stop its low if big else the first candle's low; target 1:2",
                  chan="Stock Market Telugu Tips", video="l0NzUgD8xKY", tfs=(1,), limits="L3", origin="moved+completed")


def _smt01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # the 5-minute chart (01:49; A); the previous session only feeds the 'big candle' average (A)
    bars, ist = _closed_today(b), _ist_min(day)
    if len(bars) < 2 or int(ist[0]) != T(9, 15):       # a day whose first print is not at 09:15 is not traded (A)
        return
    j0 = bars[0][0]
    hi, lo = float(b.h[j0]), float(b.l[j0])            # the first 5-minute candle's high and low are marked (01:49)
    big = _big(b.o, b.h, b.l, b.c)                     # "big" breaking candle (03:13; A: the plan's default measure)
    trades, busy, last = 0, -1, None
    for j, d in bars[1:]:                              # from the 9:20 candle on (A)
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        c, cp = float(b.c[j]), float(b.c[j - 1])
        side = 1 if (c > hi and cp <= hi) else (-1 if (c < lo and cp >= lo) else 0)   # a candle closes beyond the first candle's high (low) (02:33; A: the crossing)
        if not side:
            continue
        if big[j]:
            stop = float(b.l[j]) if side > 0 else float(b.h[j])    # a big breaking candle: its low (high) is the stop (03:13)
        else:
            stop = lo if side > 0 else hi              # a medium / small one: the first candle's low (high) (03:42)
        risk = side * (c - stop)
        if not risk > 0 or d <= busy:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, c + 2 * side * risk)    # 1:2 (03:53; A: exactly); the half-and-trail is optional (06:48) and not taken; else the desk's 15:14
        k = _atm_leg(ctx_, picks, "SMT-01", day, d, side, i_out, risk)   # entry at the breaking candle's close (03:18); the current weekly ATM call / put (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


smt01, smt01_x = _place2("SMT-01")


# ── STS-03 Strategic Stocks: 9 / 15 EMA scalp on NIFTY 5 minutes, both EMAs sloping up and a strong green candle (or a hammer) through the 9 EMA, entry at its close, stop its low, target 1:2 ──
META_STS03 = dict(sid="STS-03", name="9 / 15 EMA scalp, NIFTY 5 minutes: both EMAs sloping up and a strong green candle (body over 75%, lower wick under 10%, or a hammer) straddling the 9 EMA; entry at its close, stop its low, target 1:2 (put: mirror)",
                  chan="Strategic Stocks", video="j-6jlcphMRQ", tfs=(1,), limits="L3", origin="completed")


def _sts03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (A: his timeframe is not fixed; the plan's 5 minutes, the first he tests, 04:54)
    if int((b.off < 0).sum()) < 15:
        return
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    e9, e15 = I.ema(c, 9), I.ema(c, 15)                # EMA 9 and EMA 15 (00:45)
    atr = _atr14(b)
    rng = np.maximum(h - l, 1e-9)
    ham, star = _hammer(o, h, l, c), _star(o, h, l, c)
    body = np.abs(c - o)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        for side in (1, -1):
            if _slope(e9, atr, j) != side or _slope(e15, atr, j) != side:    # both EMAs sloping the trade's way (01:25; A: his indicator's 30 is not available, the plan's slope measure)
                continue
            if side * (c[j] - o[j]) <= 0:              # a green (red) candle (02:05)
                continue
            if not (l[j] < e9[j] < c[j] if side > 0 else c[j] < e9[j] < h[j]):   # it touches / crosses the 9 EMA: low below it, close above (02:05: "close above and low below" in his code; mirror)
                continue
            wick = (min(o[j], c[j]) - l[j]) if side > 0 else (h[j] - max(o[j], c[j]))    # the lower (upper) wick
            strong = body[j] >= 0.75 * rng[j] and wick < 0.10 * rng[j]    # body over 75% of the range, the wick on the entry side under 10% (02:22)
            if not (strong or (ham[j] if side > 0 else star[j])):    # or a hammer (shooting star) (02:22; A: the plan's definition)
                continue
            stop = float(l[j]) if side > 0 else float(h[j])    # the entry candle's low (high) (02:52)
            risk = side * (c[j] - stop)
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop, c[j] + 2 * side * risk)    # a NIFTY print at the stop, or at twice the stop distance (02:59); else the desk's 15:14
            k = _atm_leg(ctx_, picks, "STS-03", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
            if k is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
            break


sts03, sts03_x = _place2("STS-03")


# ── TAI-01 Technical Analysis Institute: the Ichimoku lagging span crossing Span B on NIFTY 15 minutes: the close of the crossing candle buys the ATM call (cross down: the put); stop the lower of the two previous relative lows (put: higher of two relative highs); out on the opposite cross, which is also the reverse entry ──
META_TAI01 = dict(sid="TAI-01", name="Ichimoku lagging span crossing Span B on 15 minutes: the close of the crossing candle buys the ATM call (cross down: the put); stop the lower of the two previous relative lows; exit and reverse on the opposite cross",
                  chan="Technical Analysis Institute", video="R_RenLM6rDQ", tfs=(1,), limits="L3", origin="moved+completed")


def _tai01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=5)                # NIFTY 15 minutes (04:58); five earlier sessions (125 candles) give the 52 + 52 candles Span B at the lagging span's place needs
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    _ten, _kij, _ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)    # Span B as plotted at each candle (the default 9 / 26 / 52 / 26; A)
    n = len(c)
    up = np.zeros(n, bool)
    dn = np.zeros(n, bool)
    for t in range(28, n):
        # the lagging span at candle t is the close of t drawn 26 candles back, where Span B is the value plotted at t - 26 (A: the same place)
        s1, s0 = cb[t - 26], cb[t - 27]
        if np.isfinite(s1) and np.isfinite(s0):
            up[t] = c[t] > s1 and c[t - 1] <= s0       # the lagging span crosses above Span B (01:41; 02:32 at the close of that bar)
            dn[t] = c[t] < s1 and c[t - 1] >= s0       # crosses below: the opposite signal (11:48)
    rl = np.zeros(n, bool)                             # a relative low: lower than the bar on each side (06:21)
    rh = np.zeros(n, bool)                             # a relative high: higher than the bar on each side
    for q in range(1, n - 1):
        rl[q] = l[q] < l[q - 1] and l[q] < l[q + 1]
        rh[q] = h[q] > h[q - 1] and h[q] > h[q + 1]
    trades, busy, last = 0, -1, None
    for k, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d < busy or not (up[j] or dn[j]):           # the reverse entry may come at the very close that sells the other side (11:42)
            continue
        side = 1 if up[j] else -1
        s_in = float(c[j])                             # in right at the close of the crossing bar (02:32)
        qs = [q for q in range(j - 1, 0, -1) if (rl[q] if side > 0 else rh[q])][:2]    # the two previous relative lows (highs), confirmed by the bar after them (01:47; 06:21)
        if len(qs) < 2:
            continue
        stop = min(float(l[q]) for q in qs) if side > 0 else max(float(h[q]) for q in qs)    # the lowest of the two (07:01); a put: the highest of two relative highs (12:00)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue                                   # a stop not beyond the entry is skipped
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_ind = _next_close(bars, k, lambda q, s=side: bool(dn[q] if s > 0 else up[q]))    # out when the lagging span crosses the other way (11:48)
        i_stop = _spot_exit(day, d, side, stop, None, upto=i_ind)    # a NIFTY print through the stop; no target (his own exit stands)
        i_out = i_stop if i_stop is not None else i_ind
        k_ = _atm_leg(ctx_, picks, "TAI-01", day, d, side, i_out, risk)    # the current weekly ATM call / put (A)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


tai01, tai01_x = _place2("TAI-01")


# ── TCH-11 Trading Chanakya: Donchian (20) on NIFTY 15 minutes, the first print beyond the previous 20 candles' high (low), stop and exit the trailing middle line, no target ──
META_TCH11 = dict(sid="TCH-11", name="Donchian (20) on NIFTY 15 minutes: the first print above the previous 20 candles' high buys the ATM call (below their low: the put); stop and exit the channel's middle line, trailing; no target",
                  chan="Trading Chanakya", video="SgO-rrOdlBk", tfs=(1,), limits="L3", origin="moved+completed")

TCH11_N = 20                             # the Donchian setting: the previous 20 candles (02:47)


def _tch11_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=1)                # his intraday chart: 15 minutes (12:59); the previous session feeds the first candles (A)
    if int((b.off < 0).sum()) < TCH11_N:
        return
    h, l = np.asarray(b.h, float), np.asarray(b.l, float)
    n = len(h)
    up, lo = np.full(n, np.nan), np.full(n, np.nan)    # the channel as it stands after each closed candle: the highest high / lowest low of the last 20 (02:47)
    for q in range(TCH11_N - 1, n):
        up[q], lo[q] = h[q - TCH11_N + 1:q + 1].max(), l[q - TCH11_N + 1:q + 1].min()
    bars, ist = _closed_today(b), _ist_min(day)
    nb, jc = 0, -1                                     # candles taken in; the newest closed candle
    pos = None                                         # (side, i_in, risk) of the open trade
    prev = {1: False, -1: False}                       # the print before was beyond the line (a fresh break needs it was not)
    trades, busy, last = 0, -1, None
    for i in range(len(day.t)):
        s = float(day.spot[i])
        if jc >= 0 and np.isfinite(s):
            mid = (up[jc] + lo[jc]) / 2.0              # the middle line of the channel (03:57): the stop, rolled with every closed candle (06:35, 06:42)
            if pos is not None:
                side, i_in, risk = pos
                if i > i_in and side * (s - mid) <= 0:     # a print at or through the middle line sells (06:35): the trade is over
                    i_out = i
                    k = _atm_leg(ctx_, picks, "TCH-11", day, i_in, side, i_out, risk)
                    if k is not None:
                        trades += 1
                        busy, last = i_out, k
                    pos = None
            if pos is None and i > busy and int(ist[i]) < B2_LAST_ENTRY and trades < 3 and np.isfinite(up[jc]):
                for side, lvl in ((1, up[jc]), (-1, lo[jc])):    # the 20-period high breaks: buy (06:10); the mirror turns to selling (02:07)
                    beyond = side * (s - lvl) > 0
                    if beyond and not prev[side] and pos is None:    # the first print beyond it (04:17); A: a fresh crossing
                        risk = side * (s - mid)
                        if risk > 0 and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last):
                            pos = (side, i, risk)
                    prev[side] = beyond
            else:
                prev = {1: np.isfinite(up[jc]) and s > up[jc], -1: np.isfinite(lo[jc]) and s < lo[jc]}
        while nb < len(bars) and bars[nb][1] <= i:     # candles closed at this print count from the next one
            jc = bars[nb][0]
            nb += 1
    if pos is not None:                                # still open at the end of the day: the desk's 15:14 closes it
        side, i_in, risk = pos
        _atm_leg(ctx_, picks, "TCH-11", day, i_in, side, None, risk)


tch11, tch11_x = _place2("TCH-11")


# ── TCI-07 Trading Cafe India: an inside-bar cluster at a seller (buyer) zone on NIFTY 5 minutes, a close below (above) it buys the put (call), stop the cluster's other end, half at 1:2, the rest trailed ──
META_TCI07 = dict(sid="TCI-07", name="Inside-bar cluster at a seller zone on NIFTY 5 minutes (previous-day or 9:15-9:30 high): a close below the cluster buys the put (buyer zone: the call); stop the cluster's high; half out at 1:2, rest trailed",
                  chan="TRADING CAFE INDIA", video="jWvn-aPFZZg", tfs=(1,), limits="L3", origin="completed")

TCI07_MIN = 1                            # a cluster = one or more inside candles in a row (00:06, 12:47; A: the plan's inside-bar test, no minimum count stated)
TCI07_WAIT = 6                           # the break must come within 6 candles of the cluster's last candle (A)
TCI07_RR = 2.0                           # part booking when the reward is 1:2 of the risk (07:51)


def _tci07_out(day, b, bars, n, side, s_in, stop0, R):
    """(half, out): half is booked at the first print at 1:2 (07:51); the rest's stop then goes to the entry (the desk's rule) and the
    plan's trail runs on the whole trade (A): the first stop stays until a 5-minute close reaches 1R beyond the entry, then after each close
    the stop is the best close since the entry less 1R, never loosened. A print at or through the stop sells everything left."""
    stop, best, on, half = float(stop0), None, False, None
    tgt = s_in + TCI07_RR * side * R
    i_from = bars[n][1]

    def run(i0, i1):
        nonlocal stop, half
        while True:
            x = _first(day, i0, i1, lambda s, st=stop, h=half: side * (s - st) <= 0 or (h is None and side * (s - tgt) >= 0))
            if x is None:
                return None
            if side * (float(day.spot[x]) - stop) <= 0:
                return x
            half = x                                   # half sold at 1:2; the rest's stop moves to the entry
            stop = max(stop, s_in) if side > 0 else min(stop, s_in)
            i0 = x

    for jj, dd in bars[n + 1:]:
        x = run(i_from, dd)
        if x is not None:
            return half, x
        c = float(b.c[jj])
        best = c if best is None else (max(best, c) if side > 0 else min(best, c))
        if side * (best - s_in) >= R:
            on = True
        if on:
            lvl = best - side * R
            stop = max(stop, lvl) if side > 0 else min(stop, lvl)
        i_from = dd
    return half, run(i_from, len(day.t) - 1)


def _tci07_ctx(ctx_, picks, days, di):
    day = days[di]
    prev, orb = _prev_hlc(days, di), _orb(day, 15)     # the opening range is None until 09:30
    if prev is None:
        return
    orb = orb or (float("nan"), float("nan"))
    highs, lows = [float(prev[0]), float(orb[0])], [float(prev[1]), float(orb[1])]    # the plan's levels for his indicator zones: the previous day's high / low and the 9:15-9:30 high / low (A)
    b = _series(days, di, 5, n_prev=0)                 # NIFTY 5 minutes (00:06)
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    ins = _inside(h, l)                                # inside candles (00:06, 12:47): high at or under the previous high, low at or over the previous low
    bars, ist = _closed_today(b), _ist_min(day)
    run, pend = 0, None                                # the inside run ending at this candle; the newest cluster (hh, ll, its last candle's position)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        run = run + 1 if ins[j] else 0
        if run >= TCI07_MIN:                           # a cluster of inside candles: its high and low
            q = j - run                                # the candle the inside candles formed in: its high / low is the one made in the zone (13:39)
            pend = (float(h[q + 1:j + 1].max()), float(l[q + 1:j + 1].min()), float(h[q:j + 1].max()), float(l[q:j + 1].min()), n)
            continue
        if pend is None or ins[j]:
            continue
        hh, ll, top, bot, n0 = pend
        if n - n0 > TCI07_WAIT:
            pend = None
            continue
        nl = 2 if int(b.start[j]) >= T(9, 30) else 1   # the opening range's levels exist from 09:30, the previous day's from the open (A)
        if not (c[j] < ll or c[j] > hh):               # still inside the small candles' range
            continue
        pend = None                                    # the first close beyond the cluster uses it up, whichever side it takes (00:06, 13:18)
        side = 0
        if c[j] < ll and any(abs(top - L) <= TOL * L for L in highs[:nl]):    # a close below the small candles in a seller zone: the high made there is within 0.05% of a level (00:22, 13:18; A)
            side, stop = -1, top                       # the high made in the seller zone is the stop (13:39)
        elif c[j] > hh and any(abs(bot - L) <= TOL * L for L in lows[:nl]):  # the mirror in a buyer zone (12:47)
            side, stop = 1, bot
        if not side:
            continue
        risk = side * (float(c[j]) - stop)
        if not risk > 0 or d <= busy:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_half, i_out = _tci07_out(day, b, bars, n, side, float(c[j]), stop, risk)    # half at 1:2 (07:51), the rest trailed (08:31; A: the plan's trail); else the desk's 15:14
        k = _atm_leg(ctx_, picks, "TCI-07", day, d, side, i_out, risk, i_half=i_half)    # the current weekly ATM put / call (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


tci07, tci07_x = _place2("TCI-07")


# ── TDD-04 Trade With Dr Devendra: two Supertrends (ATR 60, factors 3 and 2, close as source) on NIFTY 1 minute, both on one side buys the call (both red: the put), the factor-2 line is the stop and the exit ──
META_TDD04 = dict(sid="TDD-04", name="Double Supertrend on 1 minute (ATR 60, factors 3 and 2, close as source): when both turn the same side, the close of that 1-minute candle buys the ATM call (both red: the put); stop and exit the factor-2 line flipping",
                  chan="Trade With Dr Devendra", video="k-fMgh7xu48", tfs=(1,), limits="L3", origin="completed")

TDD04_N = 60                                    # ATR period 60: 60 one-minute candles are an hour (14:05)


def _tdd04_st(c, atr, f):
    """Supertrend with the CLOSE as its source (14:13): bands close -/+ f x ATR, tightened as usual; (line, direction +1 green / -1 red).
    NaN line and direction 0 while the ATR warms up."""
    n = len(c)
    line, dr = np.full(n, np.nan), np.zeros(n, int)
    fu = fd = np.nan
    d = 1
    for i in range(n):
        if not np.isfinite(atr[i]):
            continue
        up, dn = c[i] - f * atr[i], c[i] + f * atr[i]
        if np.isfinite(fu):
            fu = max(up, fu) if c[i - 1] > fu else up
            fd = min(dn, fd) if c[i - 1] < fd else dn
            d = (-1 if c[i] < fu else 1) if d == 1 else (1 if c[i] > fd else -1)
        else:
            fu, fd = up, dn
        line[i], dr[i] = (fu if d == 1 else fd), d
    return line, dr


def _tdd04_ctx(ctx_, picks, days, di):
    day = days[di]
    n = len(day.t)
    prev = days[di - 1] if di >= 1 else None
    s0 = [] if prev is None else [float(x) for x in prev.spot]
    s = np.array(s0 + [float(x) for x in day.spot], float)       # the previous session's prints, then today's (A: ATR warm-up)
    ok = np.isfinite(s)
    if not ok.any():
        return
    s = s[np.maximum.accumulate(np.where(ok, np.arange(len(s)), 0))]    # a missing print repeats the one before it (A)
    off = len(s0)
    # a 1-minute candle is read as its two prints (the plan's 1-minute rule): its true range is the move from the previous minute's print
    tr = np.r_[np.nan, np.abs(np.diff(s))]
    atr = np.asarray(I.rma(tr[1:], TDD04_N), float)
    atr = np.r_[np.nan, atr]
    la, da = _tdd04_st(s, atr, 3.0)                    # the factor-3 line (14:20)
    lb, db = _tdd04_st(s, atr, 2.0)                    # the factor-2 line: his stop (14:37, 16:22)
    both = np.where((da == db) & (da != 0), da, 0)     # +1 both green, -1 both red, 0 not the same side (16:00, 18:19)
    ist = _ist_min(day)
    trades, busy, last, by_close = 0, -1, None, False
    for i in range(1, n):                              # closed 1-minute candles after 09:15, to 15:00
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:
            break
        k = off + i
        side = int(both[k])
        if not side or int(both[k - 1]) == side:       # the minute on which they come to one side (16:00), not every minute after it
            continue
        if i < busy or (i == busy and not by_close):   # one position at a time (A)
            continue
        c = float(s[k])
        risk = side * (c - float(lb[k]))               # the factor-2 line is the stop (16:22)
        if not risk > 0:
            continue
        if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = next((q for q in range(i + 1, n) if int(db[off + q]) != side), None)     # the factor-2 line flips against it: out at that close (16:29); no target
        kk = _atm_leg(ctx_, picks, "TDD-04", day, i, side, i_out, risk)    # the current weekly ATM call / put (A)
        if kk is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else n), kk
        by_close = i_out is not None


tdd04, tdd04_x = _place2("TDD-04")


# ── TOP-01 TopDogTrading: Parabolic SAR with ADX (14) over 20 on NIFTY 5 minutes: the ADX back above 20 enters on the SAR's side, a SAR flip while ADX is over 20 reverses; stop beyond the signal candle; out when the SAR flips ──
META_TOP01 = dict(sid="TOP-01", name="Parabolic SAR with ADX (14) over 20 on 5 minutes: the ADX closing back above 20 enters on the SAR's side, a SAR flip while ADX is over 20 reverses; stop beyond the signal candle; out when the SAR flips",
                  chan="TopDogTrading", video="EJVQQWohqUg", tfs=(1,), limits="L3", origin="completed")

TOP01_ADX = 20.0                         # the ADX comes down to 20 and back above it (05:06)


def _top01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # 5 minutes (A); two earlier sessions warm the ADX and the SAR up
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    sar, _tr = I.psar(b)                               # Parabolic SAR 0.02 / 0.02 / 0.2 (A)
    adx, _pd, _md = I.adx(b, 14)                       # ADX 14 (A: the platform default), his level 20 (05:06)
    # per candle: +1 when the SAR is under the candle (up trend), -1 when over it (down trend), else 0 (00:30)
    sd = np.where(sar < l, 1, np.where(sar > h, -1, 0))
    trades, busy, last, last_side = 0, -1, None, 0
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 1 or not (np.isfinite(adx[j]) and np.isfinite(adx[j - 1]) and np.isfinite(sar[j]) and np.isfinite(sar[j - 1])):
            continue
        if d < busy or (d == busy and last_side == 0):   # one position at a time; a stop-and-reverse may take the other side at the exit's own minute (A)
            continue
        side = int(sd[j])
        if side == 0:
            continue
        cross = adx[j - 1] <= TOP01_ADX < adx[j]       # (a) the ADX back above 20: a trend; enter on the SAR's side (05:06, 06:21)
        flip = int(sd[j - 1]) == -side and adx[j] > TOP01_ADX   # (b) the dots change sides while there is a trend: stop and reverse (00:47, 01:15; A)
        if not (cross or flip):
            continue
        if d == busy and side == last_side:
            continue
        s_in = float(c[j])
        stop = float(l[j]) if side > 0 else float(h[j])    # right below (above) the first bar, the signal candle (00:57; A)
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d in (busy, busy + 1) and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop)         # a print at the stop (00:57)
        for j2, d2 in bars[n + 1:]:                    # out when the dots reverse: the first later candle whose SAR is on the other side (01:15)
            if i_out is not None and d2 >= i_out:
                break
            if int(sd[j2]) == -side:
                i_out = d2
                break
        k = _atm_leg(ctx_, picks, "TOP-01", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last, last_side = (i_out if i_out is not None else len(day.t)), k, side


top01, top01_x = _place2("TOP-01")


# ── TRL-01 The Trading School: golden pocket on NIFTY 5 minutes, after a strong impulse leg price retraces into 0.618-0.786 and a candle closes back beyond the 0.5 level; entry at that close, stop beyond 0.786, target 1:2 ──
META_TRL01 = dict(sid="TRL-01", name="Golden pocket: after a strong impulse leg, price retraces into the 0.618-0.786 Fibonacci area and a candle then closes back outside the 0.5 level; entry at that close, stop beyond 0.786, target 1:2 (NIFTY 5 minutes)",
                  chan="The Trading School", video="s4ZKUNuCd6s", tfs=(1,), limits="L3", origin="moved+completed")


def _trl01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (12:36: any timeframe; the plan's 5 minutes); one earlier session warms the ATR
    o, h, l, c = (np.asarray(x, float) for x in (b.o, b.h, b.l, b.c))
    atr = _atr14(b)
    ist = _ist_min(day)
    bars = _closed_today(b)
    legs = []                                          # drawings still alive: dict(side, S start, E end, R, q, pocket)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        # a leg is drawn when its end fractal is confirmed: a fractal low after a fractal high (a fall, the put side), a high after a low (a rise, the call side) (05:30; A)
        for side in (-1, 1):
            hi_end = side > 0                          # the end of a rising leg is a fractal high
            ends = [(q, v) for q, v in _frac_list(b, j, hi_end) if q == j - 2 and int(b.off[q]) == 0]
            if not ends:
                continue
            q, E = ends[0]
            starts = [(qq, v) for qq, v in _frac_list(b, j, not hi_end) if qq < q and int(b.off[qq]) == 0]
            if not starts:
                continue
            S = starts[0][1]                           # the newest opposite fractal before it: the leg's start
            R = side * (E - S)
            if not (R > 0 and np.isfinite(atr[j]) and R >= 2.0 * float(atr[j])):   # a strong move: at least 2 x ATR (05:30; A)
                continue
            legs.append(dict(side=side, S=float(S), E=float(E), R=float(R), q=q, k=q, pocket=False, j0=j))
        alive = []
        for g in legs:
            side, S, E, R = g["side"], g["S"], g["E"], g["R"]
            lv = lambda f, E=E, side=side, R=R: E - side * f * R       # a retracement level: 0 at the end of the leg, 1 at its start
            sig = False
            dead = False
            for k in range(g["k"] + 1, j + 1):
                x = h[k] if side < 0 else l[k]         # the extreme the retracement reaches
                y = l[k] if side < 0 else h[k]         # the extreme beyond the leg's end
                if side * (x - lv(0.786)) < 0 or side * (c[k] - S) < 0 or side * (y - E) > 0:
                    dead = True                        # a print beyond 0.786, a close beyond the leg's start, or the leg's end broken: the drawing is dropped (09:58; A)
                    break
                if side * (x - lv(0.618)) <= 0:
                    g["pocket"] = True                 # price came back into the pocket (06:10)
                if g["pocket"] and side * (c[k] - lv(0.5)) > 0 and k == j and j >= g["j0"]:
                    sig = True                         # a candle closes out of the area beyond the 0.5 level (13:45, 14:17)
            g["k"] = j
            if dead:
                continue
            if sig:                                    # one signal per leg, taken or not (A)
                if int(ist[d]) < B2_LAST_ENTRY and trades < 3 and d > busy:
                    stop = lv(0.786)                   # the stop beyond 0.786 (08:13; A: the first print through the level)
                    risk = side * (c[j] - stop)
                    if risk > 0:
                        if not (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):
                            i_out = _spot_exit(day, d, side, stop, c[j] + 2 * side * risk)   # 1:2 (08:13, 14:26); else the desk's 15:14
                            k_ = _atm_leg(ctx_, picks, "TRL-01", day, d, side, i_out, risk)  # the current weekly ATM call / put (A)
                            if k_ is not None:
                                trades += 1
                                busy, last = (i_out if i_out is not None else len(day.t)), k_
                continue
            alive.append(g)
        legs = alive
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:
            break


trl01, trl01_x = _place2("TRL-01")


# ── VPD-04 Virendra Pandey: 5-minute trend following, the first close beyond a level buys the put (call) 4 strikes in the money; stop and trail at the swing; a break of the swing flips; max 2 trades; no expiry day ──
META_VPD04 = dict(sid="VPD-04", name="5-minute trend following: the first close beyond a level buys the put (call) 4 strikes in the money; stop and trail at the last swing; a break of the previous swing flips to the other side; max 2 trades; no expiry day",
                  chan="Virendra Pandey", video="1S4TeGsVax0", tfs=(1,), limits="L3", origin="completed")

VPD04_ITM = 4                            # four strikes in the money (15:30; A: in place of his delta 0.75-0.90, 07:22)


def _vpd04_run(day, b, bars, m, side, s_in, i_in, ist):
    """One trade decided at snapshot i_in (m: the last candle of bars closed by then): (stop, i_out) with the swing stop of the plan (A: 'at the
    swing', 10:04) trailed to every newly confirmed 5-bar fractal high lower than it (a low higher than it for a call) (10:04, 11:55): i_out =
    the first NIFTY print at or beyond the stop (stop 02:05, 17:24; None: still open at the desk's 15:14 close). (None, None): no stop beyond the entry."""
    stop = _swing_stop(b, bars[m][0], side, s_in)
    if not np.isfinite(stop):
        return None, None
    stop0, i_from = stop, i_in
    last_i = max(i for i in range(len(day.t)) if int(ist[i]) <= T(15, 13))        # the desk is flat from 15:14
    for j, d in bars[m + 1:]:
        x = _first(day, i_from, min(d, last_i), lambda s, st=stop: side * (s - st) <= 0)
        if x is not None:
            return stop0, x
        for q, v in _frac_list(b, j, side < 0)[:1]:                               # the swing confirmed with this close (A)
            if q == j - 2 and side * (v - stop) > 0:
                stop = float(v)                                                    # the trailing stop moves to the new swing (10:04), never back
        i_from = d
    return stop0, _first(day, i_from, last_i, lambda s, st=stop: side * (s - st) <= 0)


def _vpd04_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] == day.date:          # no trading on the expiry day (12:25; A: 'if possible' read as a rule)
        return
    prev, orb = _prev_hlc(days, di), _orb(day, 15)     # the opening range is None until 09:30
    if prev is None:
        return
    orb = orb or (float("nan"), float("nan"))
    b = _series(days, di, 5, n_prev=1)                 # NIFTY 5 minutes (08:49, 11:31)
    bars, ist = _closed_today(b), _ist_min(day)
    if not bars:
        return
    c = np.asarray(b.c, float)
    hi_lv, lo_lv = (prev[0], orb[0]), (prev[1], orb[1])   # the levels he draws by eye (A: the plan's: yesterday's high / low, the 09:15-09:30 range)
    # his first trade of the day is the first 5-minute candle to close beyond a level (the opening range's from 09:30) (16:34; A): above either high = call, below either low = put
    first = None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY:
            break
        if j < 1:
            continue
        nl = 2 if int(b.start[j]) >= T(9, 30) else 1
        if any(c[j] > L >= c[j - 1] for L in hi_lv[:nl]):
            first = (n, 1)
        elif any(c[j] < L <= c[j - 1] for L in lo_lv[:nl]):
            first = (n, -1)
        if first:
            break
    if first is None:
        return
    m, side = first
    i_in, s_in = bars[m][1], float(c[bars[m][0]])
    trades = 0
    while trades < 2:                                  # one or two trades a day on his logic (14:36; A: the reverse is the second)
        stop, i_out = _vpd04_run(day, b, bars, m, side, s_in, i_in, ist)
        if stop is None:
            break
        risk = side * (s_in - stop)
        k = _atm_leg(ctx_, picks, "VPD-04", day, i_in, side, i_out, risk, itm=VPD04_ITM)   # the current weekly put 200 points above (call 200 below) the ATM strike (15:30; A)
        if k is None:
            break
        trades += 1
        if i_out is None or int(ist[i_out]) >= B2_LAST_ENTRY:
            break
        # the stop broken = the previous swing broken: the trend is invalid, out and the other side at once, on that print (18:04, 18:47)
        m = max(q for q, (jj, dd) in enumerate(bars) if dd <= i_out)
        side, i_in, s_in = -side, i_out, float(day.spot[i_out])


vpd04, vpd04_x = _place2("VPD-04")


# ═══ the set's context functions and records (iv_opt.context_fns and iv_strategies read these) ══════════════════
CTX_FN = {
    "AFM-01": _afm01_ctx,
    "AFM-02": _afm02_ctx,
    "ALA-04": _ala04_ctx,
    "BJJ-03": _bjj03_ctx,
    "BJJ-04": _bjj04_ctx,
    "BJJ-05": _bjj05_ctx,
    "BJJ-06": _bjj06_ctx,
    "BJJ-07": _bjj07_ctx,
    "BJJ-08": _bjj08_ctx,
    "BJJ-09": _bjj09_ctx,
    "BJJ-10": _bjj10_ctx,
    "BJJ-11": _bjj11_ctx,
    "BJJ-12": _bjj12_ctx,
    "BJJ-13": _bjj13_ctx,
    "BJJ-14": _bjj14_ctx,
    "BKM-02": _bkm02_ctx,
    "BTI-02": _bti02_ctx,
    "BTI-03": _bti03_ctx,
    "BTI-04": _bti04_ctx,
    "BTI-05": _bti05_ctx,
    "BTI-06": _bti06_ctx,
    "BTR-01": _btr01_ctx,
    "CAR-01": _car01_ctx,
    "COI-01": _coi01_ctx,
    "DDN-08": _ddn08_ctx,
    "DDN-09": _ddn09_ctx,
    "DDN-10": _ddn10_ctx,
    "DDN-11": _ddn11_ctx,
    "DDN-12": _ddn12_ctx,
    "DDN-13": _ddn13_ctx,
    "DDN-17": _ddn17_ctx,
    "DHN-09": _dhn09_ctx,
    "DRA-01": _dra01_ctx,
    "E2C-04": _e2c04_ctx,
    "E2C-05": _e2c05_ctx,
    "ECU-04": _ecu04_ctx,
    "GRW-06": _grw06_ctx,
    "GRW-07": _grw07_ctx,
    "HBH-01": _hbh01_ctx,
    "KSH-01": _ksh01_ctx,
    "MRK-01": _mrk01_ctx,
    "MRK-02": _mrk02_ctx,
    "MRK-03": _mrk03_ctx,
    "MRK-04": _mrk04_ctx,
    "NJT-01": _njt01_ctx,
    "PRT-06": _prt06_ctx,
    "RJU-01": _rju01_ctx,
    "SBH-03": _sbh03_ctx,
    "SDI-01": _sdi01_ctx,
    "SDI-02": _sdi02_ctx,
    "SIM-03": _sim03_ctx,
    "SMH-01": _smh01_ctx,
    "SMH-02": _smh02_ctx,
    "SMH-03": _smh03_ctx,
    "SMT-01": _smt01_ctx,
    "STS-03": _sts03_ctx,
    "TAI-01": _tai01_ctx,
    "TCH-11": _tch11_ctx,
    "TCI-07": _tci07_ctx,
    "TDD-04": _tdd04_ctx,
    "TOP-01": _top01_ctx,
    "TRL-01": _trl01_ctx,
    "VPD-04": _vpd04_ctx,
}
SET_META = [META_AFM01, META_AFM02, META_ALA04, META_BJJ03, META_BJJ04, META_BJJ05, META_BJJ06, META_BJJ07,
            META_BJJ08, META_BJJ09, META_BJJ10, META_BJJ11, META_BJJ12, META_BJJ13, META_BJJ14, META_BKM02,
            META_BTI02, META_BTI03, META_BTI04, META_BTI05, META_BTI06, META_BTR01, META_CAR01, META_COI01,
            META_DDN08, META_DDN09, META_DDN10, META_DDN11, META_DDN12, META_DDN13, META_DDN17, META_DHN09,
            META_DRA01, META_E2C04, META_E2C05, META_ECU04, META_GRW06, META_GRW07, META_HBH01, META_KSH01,
            META_MRK01, META_MRK02, META_MRK03, META_MRK04, META_NJT01, META_PRT06, META_RJU01, META_SBH03,
            META_SDI01, META_SDI02, META_SIM03, META_SMH01, META_SMH02, META_SMH03, META_SMT01, META_STS03,
            META_TAI01, META_TCH11, META_TCI07, META_TDD04, META_TOP01, META_TRL01, META_VPD04]
SIDS = tuple(m["sid"] for m in SET_META)
