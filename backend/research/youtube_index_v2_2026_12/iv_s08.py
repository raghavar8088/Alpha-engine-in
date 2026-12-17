"""Index option buying, Version 2, set 08 of the 20-set plan (13 Dec 2026): new searched YouTube videos no study had read yet, coded on the recorded NIFTY
option chain exactly as batches 2-3 and the earlier sets: index-chart rules decided minute by minute on the recorder's
own NIFTY prints with the candles known closed at that minute; every order decided at minute t fills at the next recorded
minute, buys at the ask, sales at the bid. Rules are in iv_spec_s08.json (E = stated in the video, I = inferred, A =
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

SET_ID = "S08"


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


def _week_no(date) -> int:
    """The number of a date's calendar week (Monday to Sunday)."""
    return int((np.datetime64(str(date)) - np.datetime64("1969-12-29")).astype(int)) // 7


def _prev_week(days, di, min_prints: int = 200):
    """(high, low, close) of the previous calendar week from its recorded sessions' NIFTY prints (the close = that week's last
    print), or None when no session of it is recorded. The desk always holds the last two weeks, so the levels are the same live."""
    wk = _week_no(days[di].date) - 1
    hi, lo, cl = None, None, None
    for k in range(di - 1, -1, -1):
        w = _week_no(days[k].date)
        if w < wk:
            break
        sp = np.asarray(days[k].spot, float)
        sp = sp[np.isfinite(sp)]
        if w > wk or len(sp) < min_prints:
            continue
        hi = float(sp.max()) if hi is None else max(hi, float(sp.max()))
        lo = float(sp.min()) if lo is None else min(lo, float(sp.min()))
        cl = float(sp[-1]) if cl is None else cl       # the loop runs backwards: the first one met is the week's last session
    return None if hi is None else (hi, lo, cl)


def _series_x(days, di, tf: int, n_prev: int):
    """_series(...) with each EARLIER session's lone 15:30 print joined to that session's last candle (as its close), so it is no
    extra candle in a run, a pattern, a swing or a Heikin Ashi chain. Today's candles are unchanged."""
    b = _series(days, di, tf, n_prev=n_prev)
    o, h, l, c, keep = b.o, b.h.copy(), b.l.copy(), b.c.copy(), np.ones(len(b.c), bool)
    for j in np.flatnonzero((b.off < 0) & (b.start == T(15, 30))):
        if j and b.off[j - 1] == b.off[j]:
            h[j - 1], l[j - 1], c[j - 1], keep[j] = max(h[j - 1], h[j]), min(l[j - 1], l[j]), c[j], False
    return type(b)(o=o[keep], h=h[keep], l=l[keep], c=c[keep], dec=b.dec[keep], start=b.start[keep], off=b.off[keep])


# ── AAT-02 A&A Trading Blog: Heikin Ashi 1-hour, 4-hour trend + EMA 10/30, a wick-free HA candle, stop the swing, out on the opposite HA candle ──
META_AAT02 = dict(sid="AAT-02", name="Heikin Ashi 1-hour: with the 4-hour trend down and EMA 10 under EMA 30, a red HA candle with no upper wick buys the ATM put at the next candle's open (green, no lower wick, EMA 10 over 30: call); stop the last swing high (low); out on the opposite confirmation candle",
                  chan="A&A Trading Blog", video="GsgGMJhYYG0", tfs=(1,), limits="L3", origin="completed")

AAT02_WARM = 30                         # at least 30 earlier 1-hour candles for the EMA 30 (A)


def _aat02_ha(b):
    """Heikin Ashi candles of a _series (00:12 / 09:26): the standard formula, running over the earlier sessions too (A).
    Returns a namespace copy of b whose o, h, l, c are the HA ones."""
    ho, hh, hl, hc = I.ha_ohlc(b)
    return type(b)(o=np.asarray(ho, float), h=np.asarray(hh, float), l=np.asarray(hl, float), c=np.asarray(hc, float),
                   dec=b.dec, start=b.start, off=b.off)


def _aat02_trend(b4, d):
    """The 4-hour HA trend at snapshot d (00:52, 16:00): +1 when the latest two confirmed 3-bar swing highs (k = 1: only six sessions keep ~13 4-hour candles, 5-bar ones give one a side) ascend AND the latest
    two fractal lows ascend (higher highs, higher lows), -1 when both descend, else 0 (a range: no trade) (A). Only the 4-hour
    candles closed by d count (earlier sessions' always, today's first one from 13:14)."""
    j = len(b4.c) - 1
    while j >= 0 and not (int(b4.off[j]) < 0 or 0 <= int(b4.dec[j]) <= d):
        j -= 1
    if j < 0:
        return 0
    hi, lo = _frac_list(b4, j, True, 1)[:2], _frac_list(b4, j, False, 1)[:2]
    if len(hi) < 2 or len(lo) < 2:
        return 0
    up = hi[0][1] > hi[1][1] and lo[0][1] > lo[1][1]
    dn = hi[0][1] < hi[1][1] and lo[0][1] < lo[1][1]
    return 1 if up else -1 if dn else 0


def _aat02_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 60, n_prev=6)                # 1-hour candles (06:38, 20:13)
    if int((b.off < 0).sum()) < AAT02_WARM:
        return
    b4 = _aat02_ha(_series(days, di, 240, n_prev=6))   # 4-hour trend (00:52, 06:38); HA may be used (06:38)
    ha = _aat02_ha(b)                                  # the 1-hour chart in Heikin Ashi (16:40)
    e10, e30 = I.ema(ha.c, 10), I.ema(ha.c, 30)        # EMA 10 and 30 of the HA close (18:08, 18:50; A: the HA close)
    ist = _ist_min(day)
    bars = _closed_today(b)
    rd = lambda x: round(float(x), 2)                  # noqa: E731  "no wick" at the printed precision (A)
    red_nw = np.array([ha.c[j] < ha.o[j] and rd(ha.h[j]) <= rd(ha.o[j]) for j in range(len(ha.c))])      # red, no wick on top (17:33)
    grn_nw = np.array([ha.c[j] > ha.o[j] and rd(ha.l[j]) >= rd(ha.o[j]) for j in range(len(ha.c))])      # green, no wick below (17:22)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # the open after the candle's close; to 15:00; 3 trades a day (A)
            break
        if d <= busy:                                  # one position at a time (A)
            continue
        tr = _aat02_trend(b4, d)
        side = 0
        if tr < 0 and e10[j] < e30[j] and red_nw[j]:   # downtrend, 10 under 30, red candle without an upper wick: sell (19:27, 17:33)
            side = -1
        elif tr > 0 and e10[j] > e30[j] and grn_nw[j]:  # mirror: green without a lower wick (17:22, 24:26)
            side = 1
        if not side:
            continue
        sw = _frac_list(ha, j, side < 0)[:2]           # the 1-hour chart must show its own lower high (higher low for a call) first: "not taking entry because high low and lower high is not formed" (20:06, 20:33)
        if len(sw) < 2 or side * (sw[0][1] - sw[1][1]) <= 0:
            continue
        s_in = float(day.spot[d])
        stop = _swing_stop(ha, j, side, s_in)          # the previous swing high (low) on the HA chart (20:56; A: the plan's swing stop)
        if not np.isfinite(stop):
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        # the exit: the first later 1-hour candle that closes as the opposite confirmation (22:28), a stop on a print (A)
        i_x = None
        for j2, d2 in bars[n + 1:]:
            if (side < 0 and grn_nw[j2]) or (side > 0 and red_nw[j2]):
                i_x = d2
                break
        i_out = _spot_exit(day, d, side, stop, None, None, i_x)
        if i_out is None:
            i_out = i_x
        risk = side * (s_in - stop)
        k = _atm_leg(ctx_, picks, "AAT-02", day, d, side, i_out, risk)    # the current weekly ATM put / call (A)
        if k is not None:
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k


aat02, aat02_x = _place2("AAT-02")


# ── ANG-08 Angel One: 3 / 30 EMA cross on NIFTY 5 minutes; a print above the big green candle or hammer (below the big red candle or shooting star) buys; out on the cross back ──
META_ANG08 = dict(sid="ANG-08", name="3/30 EMA on NIFTY 5 minutes: after EMA 3 crosses 30, the first print above a big green candle or hammer (below a big red candle or shooting star) buys the ATM call (put); stop the candle's other end; out when EMA 3 crosses back",
                  chan="Angel One", video="QdmMGUwafMQ", tfs=(1,), limits="L3", origin="completed")


def _ang08_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (00:45); two earlier sessions warm the EMAs
    if int((b.off < 0).sum()) < 31:
        return
    c = np.asarray(b.c, float)
    e3, e30 = I.ema(c, 3), I.ema(c, 30)                # EMA 3 and EMA 30 (01:12)
    o, h, l = (np.asarray(x, float) for x in (b.o, b.h, b.l))
    big, ham, star = _big(o, h, l, c), _hammer(o, h, l, c), _star(o, h, l, c)   # "baree" candle, hammer, shooting star (04:01, 04:21; A: the standard shapes)
    st = np.where(e3 > e30, 1, np.where(e3 < e30, -1, 0))
    n_old = int((b.off < 0).sum())                     # the earlier sessions' candles
    sign = lambda q, s: (big[q] and s * (c[q] - o[q]) > 0) or bool(ham[q] if s > 0 else star[q])    # noqa: E731  a big green (red) candle or a hammer (shooting star) (04:01, 04:21)
    cur, used, wait = 0, False, None                   # this stay beyond the cross: its side, its one trade taken, the waiting candle (its edge, its other end, its number)
    for q in range(31, n_old):                         # the earlier sessions first: a cross whose candle was already broken there has had its trade (A)
        if wait is not None and cur * ((h[q] if cur > 0 else l[q]) - wait[0]) > 0:
            used, wait = True, None
        if st[q] != cur:
            cur, used, wait = int(st[q]), False, None
        if cur and not used and sign(q, cur):
            wait = (float(h[q] if cur > 0 else l[q]), float(l[q] if cur > 0 else h[q]), q)
    wait = None                                        # an order above yesterday's candle is not left over night: his trades are intraday (00:50; A)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last, n = 0, -1, None, -1
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        s = float(day.spot[i])
        if wait is not None and np.isfinite(s) and cur * (s - wait[0]) > 0:    # NIFTY prints above this candle: "is kaindal ke oopar aap baaing keejie" (04:35)
            side, stop = cur, wait[1]                  # the plan's default stop, that candle's other end (A)
            used, wait = True, None                    # this cross has had its trade (A)
            risk = side * (s - stop)
            if i > busy and risk > 0 and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last):   # one position at a time; no buying back in the minute of the sale
                i_out = _spot_exit(day, i, side, stop)     # a NIFTY print at the stop (A); no target (his exit stands)
                x = next((d2 for j2, d2 in bars if d2 > i and st[j2] != side), None)    # out when EMA 3 is back on the other side of EMA 30 (03:12), at that close
                if x is not None and (i_out is None or x < i_out):
                    i_out = x
                k = _atm_leg(ctx_, picks, "ANG-08", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
                if k is not None:
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k
        while n + 1 < len(bars) and bars[n + 1][1] <= i:   # the candles closing at this print are known from here on
            n += 1
            q = bars[n][0]
            if st[q] != cur:                           # EMA 3 crossed EMA 30: a new signal, the old candle no longer counts (02:01, 02:08)
                cur, used, wait = int(st[q]), False, None
            if cur and not used and sign(q, cur):      # the confirming candle: the newest one waits; none, no entry (05:08)
                wait = (float(h[q] if cur > 0 else l[q]), float(l[q] if cur > 0 else h[q]), q)


ang08, ang08_x = _place2("ANG-08")


# ── ARV-01 The Arvindams (Nitin Murarka): at 11:00 NIFTY vs its open + the ATM strike's change-in-OI PCR pick the side; the first return of that option to its own VWAP buys it; stop 20, target 30 option points ──
META_ARV01 = dict(sid="ARV-01", name="Nitin Murarka's 5 steps: at 11:00 NIFTY above its open and the ATM strike's put/call change-in-OI PCR above 1 (below its open and PCR under 1: put); then the first return of the option to its own VWAP buys the ATM call (put); stop 20, target 30 option points",
                  chan="The Arvindams", video="5Ae2VwhlqUc", tfs=(1,), limits="L3", origin="completed")

ARV01_STOP, ARV01_TGT = 20.0, 30.0      # option points: stop 20 (first of 20-25, 19:11, 39:18), target 30 (first of 30-40, 19:04, 38:51)
ARV01_NEAR = 1.01                       # "around VWAP": the premium within 1% above its VWAP, or under it (A, the plan's default)


def _arv01_next(day, key, ist, i, f):
    """The row an order decided at snapshot i fills: the contract's next quote (f = ask or bid) in a later minute (None: none)."""
    return next((y for y in range(i + 1, len(day.t)) if np.isfinite(f(day, key, y)) and int(ist[y]) > int(ist[i])), None)


def _arv01_dpcr(days, di, S):
    """(call change, put change) of strike S at 11:00 over the previous session's last recorded OI (the NSE 'change in OI', 11:48);
    None when either contract or its OI is missing."""
    day, i = days[di], _idx(days[di], T(11, 0))
    if di < 1 or i < 0 or not day.exp:
        return None
    out = []
    for cp in "CP":
        k = _key(day, S, cp)
        if k is None or k not in days[di - 1].q:
            return None
        prev = days[di - 1].q[k][:, 3].astype(float)
        fin = prev[np.isfinite(prev)]
        now = _oi(day, k, i)
        if not len(fin) or not np.isfinite(now):
            return None
        out.append(now - float(fin[-1]))
    return out


def _arv01_ctx(ctx_, picks, days, di):
    day = days[di]
    i11, i0 = _idx(day, T(11, 0)), _idx(day, T(9, 15))
    if i11 < 0 or i0 < 0 or not day.exp:
        return
    s11, s0 = float(day.spot[i11]), float(day.spot[i0])
    if not (np.isfinite(s11) and np.isfinite(s0)):
        return
    S = float(round(s11 / OPT_STEP) * OPT_STEP)          # the nearest strike (21:58: 24,583 rounds to 24,600)
    ch = _arv01_dpcr(days, di, S)
    if ch is None or not (ch[0] > 0 and ch[1] > 0):      # PCR = put change / call change; needs both positive (A)
        return
    pcr = ch[1] / ch[0]                                  # put change in OI / call change in OI (15:01)
    # both checks must agree, else nothing (40:17): above the open and PCR over 1 -> call; below the open and PCR under 1 -> put
    side = 1 if (s11 > s0 and pcr > 1.0) else -1 if (s11 < s0 and pcr < 1.0) else 0
    if not side:
        return
    key = _key(day, S, "C" if side > 0 else "P")         # the ATM option of 11:00, kept for the day (A: its own VWAP needs one contract)
    if key is None:
        return
    ist = _ist_min(day)
    m, mv = _mids(day, key), _minute_vol(day, key)       # the option's own session VWAP from the day volume (A: NIFTY has no volume)
    num, den = np.cumsum(np.nan_to_num(m) * mv), np.cumsum(mv)
    with np.errstate(invalid="ignore", divide="ignore"):
        vw = np.where(den > 0, num / den, np.nan)
    trades, busy, n = 0, -1, len(day.t)
    for i in range(i11, n):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:  # entries 11:00-15:00, 3 trades a day (A)
            break
        if i <= busy + 1:                                # one position at a time; the desk cannot buy the contract back in the minute its sale fills
            continue
        if not (np.isfinite(m[i]) and np.isfinite(m[i - 1]) and np.isfinite(vw[i]) and np.isfinite(vw[i - 1])):
            continue
        # the first return to VWAP (37:56 "wait"): this print inside the band, the one before it above it (jumping over counts)
        if not (m[i] <= ARV01_NEAR * vw[i] and m[i - 1] > ARV01_NEAR * vw[i - 1]):
            continue
        x = _arv01_next(day, key, ist, i, ask)
        if x is None:
            continue
        E = float(ask(day, key, x))
        y = None
        for q in range(x + 1, n):
            if int(ist[q]) >= T(15, 14):                 # the desk is flat at 15:14 (A)
                break
            # 20 option points under the price paid, or 30 over it, read on the bid (A)
            bq = float(bid(day, key, q))
            if np.isfinite(bq) and (bq <= E - ARV01_STOP or bq >= E + ARV01_TGT):
                y = q
                break
        _leg(ctx_, picks, "ARV-01", day, key, day.t[i], None if y is None else day.t[y], frac=0.95,
             risk_frac=min(max(ARV01_STOP / E, MIN_RISK_FRAC), 0.95))
        trades += 1
        busy = y if y is not None else n


arv01, arv01_x = _place2("ARV-01")


# ── BJJ-15 Bharat Jhunjhunwala: Ichimoku (9/26/52/26) on NIFTY 5 minutes: price broke out of the cloud and comes back to retest it, +DI crosses over -DI there, the Chikou is clear of the cloud: the call at that close; stop the cloud's far edge, 2:1 ──
META_BJJ15 = dict(sid="BJJ-15", name="Ichimoku cloud retest with a DMI cross (5m): after a breakout price comes back to the cloud, holds it, and +DI crosses over -DI with the Chikou clear of the cloud: buy the call (mirror: put); stop beyond the cloud; 2:1",
                  chan="Bharat Jhunjhunwala", video="Qocc0k3DaVw", tfs=(1,), limits="L3", origin="moved+completed")

BJJ15_BACK = 26                          # the Chikou is the close plotted 26 candles back (27:12)
BJJ15_NEAR = 5                           # the DMI cross comes at the retest: the touch is the cross candle or one of the 5 before it (A)


def _bjj15_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A); the earlier sessions give the 78 candles of the cloud and warm the DMI
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    ten, kij, ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)   # the default 9 / 26 / 52 / 26 (A)
    top, bot = np.fmax(ca, cb), np.fmin(ca, cb)        # the cloud at each candle as plotted
    _adx, pdi, mdi = I.adx(b, 14)                      # the default DMI 14 (A)
    n = len(c)
    st = np.zeros(n, int)                              # the side of the cloud's last break: it stands until a close beyond the other edge (A)
    br = np.full(n, -1)                                # the candle of that break
    s, q = 0, -1
    for j in range(n):
        if np.isfinite(top[j]) and np.isfinite(bot[j]):
            if c[j] > top[j] and s != 1:
                s, q = 1, j
            elif c[j] < bot[j] and s != -1:
                s, q = -1, j
        st[j], br[j] = s, q
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        k = j - BJJ15_BACK
        if k < 0 or d <= busy or st[j] == 0 or not np.isfinite([top[j], bot[j], top[k], bot[k], pdi[j], pdi[j - 1], mdi[j], mdi[j - 1]]).all():
            continue
        side = int(st[j])
        dmi, dmi1 = side * (pdi[j] - mdi[j]), side * (pdi[j - 1] - mdi[j - 1])
        if not (dmi > 0 and dmi1 <= 0):                # "when price came back to retest the cloud, the DMI positive cross happened here" (25:48)
            continue
        near = top if side > 0 else bot                # the edge price broke out of and comes back to
        a = max(int(br[j]) + 1, j - BJJ15_NEAR)        # the retest: a later candle than the break, the cross candle or one of the 5 before it (A)
        if a > j or not any(_touches(h[x], l[x], near[x], side) for x in range(a, j + 1)):
            continue
        if not side * (c[j] - near[j]) > 0:            # the cloud holds as support: the close is back beyond it (26:28; A)
            continue
        if not side * (c[j] - (top[k] if side > 0 else bot[k])) > 0:    # the Chikou, this close 26 candles back, is out of the cloud (27:12)
            continue
        stop = float(bot[j] if side > 0 else top[j])   # under the cloud (17:43)
        s_in = float(c[j])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)    # a print at the stop, or 2:1 (18:09, 21:51); else the desk's 15:14
        k_ = _atm_leg(ctx_, picks, "BJJ-15", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
        if k_ is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k_


bjj15, bjj15_x = _place2("BJJ-15")


# ── BJJ-16 Bharat Jhunjhunwala: NIFTY 5 minutes: a higher low of price at the cloud or the Tenkan / Kijun lines with a lower low of the RSI (a bullish reversal) buys the call when that low is confirmed; stop below the low, 2:1 ──
META_BJJ16 = dict(sid="BJJ-16", name="Ichimoku support with an RSI bullish reversal (5m): price makes a higher low at the cloud or the Tenkan / Kijun lines while the RSI makes a lower low: buy the call when the low is confirmed (mirror: put); stop below that low; 2:1",
                  chan="Bharat Jhunjhunwala", video="Qocc0k3DaVw", tfs=(1,), limits="L3", origin="moved+completed")


def _bjj16_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (A); the earlier sessions give the 78 candles of the cloud
    ist = _ist_min(day)
    bars = _closed_today(b)
    if not bars:
        return
    h, l, c = (np.asarray(x, float) for x in (b.h, b.l, b.c))
    ten, kij, ca, cb = I.ichimoku(h, l, c, 9, 26, 52, 26)   # the default 9 / 26 / 52 / 26 (A)
    top, bot = np.fmax(ca, cb), np.fmin(ca, cb)        # the cloud at each candle as plotted
    rs = np.asarray(I.rsi(c, 14), float)                 # the default RSI 14 (A)
    trades, busy, last = 0, -1, None
    for j, d in bars:
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy:
            continue
        for side in (1, -1):
            fr = _frac_list(b, j, side < 0)            # confirmed fractal lows (side +1) / highs, newest first (A: his lows)
            if len(fr) < 2 or fr[0][0] != j - 2 or int(b.off[fr[0][0]]) != 0:
                continue                               # decided at the close that confirms today's second low (A)
            (q2, p2), (q1, p1) = fr[0], fr[1]
            if q2 - q1 > 40 or not np.isfinite([rs[q1], rs[q2], top[q2], bot[q2], ten[q2], kij[q2], top[j], bot[j]]).all():
                continue
            if not (side * (p2 - p1) > 0 and side * (rs[q2] - rs[q1]) < 0):    # price a higher low, the RSI a lower low: the bullish reversal (23:42)
                continue
            near, far = (top[q2], bot[q2]) if side > 0 else (bot[q2], top[q2])
            hi_z, lo_z = max(ten[q2], kij[q2]), min(ten[q2], kij[q2])
            n_tk, f_tk = (hi_z, lo_z) if side > 0 else (lo_z, hi_z)
            at_cloud = _touches(h[q2], l[q2], near, side) and side * (p2 - far) >= -TOL * far    # the low came to the cloud and was not through it (24:22)
            at_tk = _touches(h[q2], l[q2], n_tk, side) and side * (p2 - f_tk) >= -TOL * f_tk     # or to the Tenkan / Kijun lines (24:25)
            if not (at_cloud or at_tk):
                continue
            if not side * (c[j] - (top[j] if side > 0 else bot[j])) > 0:    # an up trend: the close is above the cloud (23:36; A)
                continue
            stop = float(p2)                           # below this swing (21:51)
            risk = side * (float(c[j]) - stop)
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop, float(c[j]) + 2 * side * risk)   # a print at the stop, or 2:1 (21:51); else the desk's 15:14
            k_ = _atm_leg(ctx_, picks, "BJJ-16", day, d, side, i_out, risk)   # the current weekly ATM call / put (A)
            if k_ is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else len(day.t)), k_
            break


bjj16, bjj16_x = _place2("BJJ-16")


# ── BKM-03 Bazaar Ke Mahir: triple EMA 5 / 8 / 13 cluster on NIFTY 5 minutes, a lower high then a close below the whole cluster buys the put, stop the immediate high, out when price closes back beyond the cluster ──
META_BKM03 = dict(sid="BKM-03", name="Triple EMA 5 / 8 / 13 cluster on 5 minutes: after a lower high, a close below all three with EMA 5 < 8 < 13 buys the ATM put (mirror: call); stop the immediate high; out only when the averages have turned and price closes beyond them",
                  chan="Bazaar Ke Mahir", video="5kASz_6Wnd0", tfs=(1,), limits="L3", origin="moved+completed")


def _bkm03_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (15:39); two earlier sessions warm the EMAs
    if int((b.off < 0).sum()) < 13:
        return
    c = np.asarray(b.c, float)
    e5, e8, e13 = I.ema(c, 5), I.ema(c, 8), I.ema(c, 13)   # EMA 5, 8, 13 (04:22)
    low3, high3 = np.minimum(np.minimum(e5, e8), e13), np.maximum(np.maximum(e5, e8), e13)
    # a close beyond the whole cluster with the averages in order: 5 on top for a put, 5 at the bottom for a call (07:51, 08:37)
    cond = {-1: (c < low3) & (e5 < e8) & (e8 < e13), 1: (c > high3) & (e5 > e8) & (e8 > e13)}
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last, by_flip = 0, -1, None, False
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if j < 13 or d < busy or (d == busy and not by_flip):    # 13 candles of EMA history; one position at a time; the candle that turns the cluster may open the other side (A)
            continue
        for side in (-1, 1):
            if not (cond[side][j] and not cond[side][j - 1]):     # the flip only: the candle before did not meet it all (A)
                continue
            fr = _frac_list(b, j, side < 0)[:2]        # a lower high (higher low): the newest confirmed fractal high below the one before (07:12, 09:01; A)
            if len(fr) < 2 or side * (fr[0][1] - fr[1][1]) <= 0:
                continue
            stop = float(fr[0][1])                     # the immediate high (07:31): that fractal high (low for a call)
            risk = side * (c[j] - stop)                # put: stop - close; call: close - stop
            if not risk > 0:                           # the stop must lie beyond the entry
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop)     # a NIFTY print at or over the stop (A); no target (his exit stands)
            x = _next_close(bars, n, lambda q, s_=side: bool(cond[-s_][q]))    # out only when the cluster has turned and a candle closes beyond it: 'egjit aap sirph tab karenge' (09:17)
            flip = x is not None and (i_out is None or x < i_out)
            if flip:
                i_out = x
            k = _atm_leg(ctx_, picks, "BKM-03", day, d, side, i_out, risk)   # the current weekly ATM put / call (A)
            if k is not None:
                trades += 1
                busy, last, by_flip = (i_out if i_out is not None else len(day.t)), k, flip
            break


bkm03, bkm03_x = _place2("BKM-03")


# ── E2C-06 Equity2Commodity: 9/21 EMA side plus a chart-pattern break on NIFTY 5 minutes; stop the pattern's far end, 1:2 ──
META_E2C06 = dict(sid="E2C-06", name="9/21 EMA side plus a chart-pattern break on 5 minutes: with the 9 EMA under (over) the 21, the first print through the neckline of a double top (bottom) or a consolidation box buys the ATM put (call); stop the pattern's far end; 1:2",
                  chan="Equity2Commodity", video="9RzM-o5b1Hw", tfs=(1,), limits="L3", origin="moved+completed")

E2C06_TOL = 0.0015                       # "two tops at the same level": within 0.15% of each other (the plan's double top)
E2C06_N, E2C06_K = 6, 2.0                # the plan's consolidation box: the last 6 closed candles within 2 x ATR(14)


def _e2c06_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=3)                 # NIFTY 5 minutes (01:08); three earlier sessions warm the EMAs and ATR (A)
    if int((b.off < 0).sum()) < 30:
        return
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    e9, e21 = I.ema(c, 9), I.ema(c, 21)                # the white 9 and the red 21 EMA (01:31)
    atr, off = _atr14(b), np.asarray(b.off)
    bars, ist = _closed_today(b), _ist_min(day)
    if not bars:
        return
    pats = []                                          # waiting patterns: [side, neckline / box edge, stop, kind], newest last
    seen = set()                                       # double tops / bottoms already listed: (hi?, q1, q2)
    box, day0 = None, int(np.argmax(off == 0))         # the live consolidation box (high, low) (A: the plan's _boxes, kept as it grows)
    trades, busy, last, n, ema_j = 0, -1, None, -1, None
    for i in range(bars[0][1], len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # first closed candle to 15:00; 3 trades a day (A)
            break
        s, sp = float(day.spot[i]), float(day.spot[i - 1])
        if ema_j is not None and np.isfinite(s) and np.isfinite(sp):
            st = 1 if e9[ema_j] > e21[ema_j] else -1 if e9[ema_j] < e21[ema_j] else 0     # 9 over 21: buy side; under: sell side (02:13)
            edges = [(p, p[1], True) for p in pats] + ([([1, box[0], box[1], "box"], box[0], False),
                                                        ([-1, box[1], box[0], "box"], box[1], False)] if box else [])
            for p, lvl, is_pat in edges:
                side = p[0]
                if side * (s - lvl) <= 0 or side * (sp - lvl) > 0:    # the first print through the line: a fresh break (04:16)
                    continue
                if side != st:                         # both the EMAs and the pattern must agree (04:28); else no trade (08:54)
                    continue
                stop = p[2]
                risk = side * (s - stop)               # the pattern's far end (10:33)
                if is_pat:
                    pats.remove(p)                     # a pattern gives one trade (A)
                else:
                    box = None                         # so does a box
                if np.isfinite(atr[ema_j]) and risk > 2 * float(atr[ema_j]):
                    continue                           # the risk has grown (a gap far beyond the line): he leaves the trade (06:16; A: the plan's 2 x ATR)
                if (i <= busy or not risk > 0 or (last is not None and i == busy + 1
                                                  and _key(day, _atm(day, i), "C" if side > 0 else "P") == last)):
                    continue
                i_out = _spot_exit(day, i, side, stop, s + 2 * side * risk)    # 1:2 (A: his target has no number); else the desk's 15:14
                k = _atm_leg(ctx_, picks, "E2C-06", day, i, side, i_out, risk)   # the current weekly ATM put / call (A)
                if k is not None:
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k
                break
        while n + 1 < len(bars) and bars[n + 1][1] <= i:    # the candles closing at this print are known from here on
            n += 1
            j, d = bars[n]
            ema_j = j
            # the consolidation box: the plan's _boxes rule kept live (a close beyond ends it; a close inside grows it)
            if box is not None:
                if c[j] > box[0] or c[j] < box[1]:
                    box = None
                else:
                    box = (max(box[0], h[j]), min(box[1], l[j]))
            elif j - E2C06_N + 1 >= day0 and np.isfinite(atr[j]):
                hi, lo = float(h[j - E2C06_N + 1:j + 1].max()), float(l[j - E2C06_N + 1:j + 1].min())
                if hi - lo <= E2C06_K * float(atr[j]):
                    box = (hi, lo)
            for top in (True, False):                  # a double top (put) / double bottom (call) of two fractals within 0.15% (03:37)
                fr = _frac_list(b, j, top)[:2]
                if len(fr) < 2:
                    continue
                (q2, p2), (q1, p1) = fr
                if int(off[q1]) != 0 or (top, q1, q2) in seen or abs(p1 - p2) > E2C06_TOL * max(p1, p2):
                    continue
                seen.add((top, q1, q2))
                if q2 - q1 < 2:
                    continue
                if top:   # the neckline: the lowest low between the tops (03:37); the stop the higher top (10:33)
                    pats.append([-1, float(l[q1 + 1:q2].min()), max(p1, p2), "top"])
                else:
                    pats.append([1, float(h[q1 + 1:q2].max()), min(p1, p2), "bottom"])


e2c06, e2c06_x = _place2("E2C-06")


# ── E2C-07 Equity2Commodity: a strike whose put/call OI ratio is above 2 is a strong support (the first print back at it buys the ATM call), under 0.5 a strong resistance (the put); stop 45 NIFTY points beyond the level ──
META_E2C07 = dict(sid="E2C-07", name="Straddle-chain support / resistance: a strike with put/call OI ratio above 2 is strong support (first touch buys the ATM call), below 0.5 strong resistance (touch buys the put); stop 45 NIFTY points beyond the level",
                  chan="Equity2Commodity", video="q9YdscsjrAs", tfs=(1,), limits="L3", origin="moved+completed")

E2C07_SUP, E2C07_RES = 2.0, 0.5         # put OI / call OI above 2 = strong support, under 0.5 = strong resistance (05:02, 05:24); 1.03 / 0.79 are no levels (05:02)
E2C07_STOP = 45.0                       # his 100 Bank Nifty points beyond the level (07:16) x 0.44 (his own 19,500 / 44,400 charts), rounded to 5 (A)
E2C07_TOL = TOL                         # a touch: within 0.05% of the level; further through it the level has failed (A, the plan's default)


def _e2c07_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp:
        return
    exp0 = day.exp[0]
    strikes = sorted({k[1] for k in day.q if k[0] == exp0 and k[2] == "C" and (exp0, k[1], "P") in day.q})
    ist, n = _ist_min(day), len(day.t)
    trades, busy, last = 0, -1, None
    for i in range(1, n):                              # every minute from the second print: the plan's first 1-minute decision (A)
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        if i <= busy:                                  # one position at a time (A)
            continue
        s, p = float(day.spot[i]), float(day.spot[i - 1])
        if not (np.isfinite(s) and np.isfinite(p)):
            continue
        for K in strikes:
            if abs(s - K) > 3 * OPT_STEP:
                continue
            co, po = _oi(day, (exp0, K, "C"), i), _oi(day, (exp0, K, "P"), i)   # the strike's own OI, read at the minute of the touch (A)
            if not (np.isfinite(co) and np.isfinite(po) and co > 0):
                continue
            r = po / co
            hi, lo = K * (1 + E2C07_TOL), K * (1 - E2C07_TOL)
            if r > E2C07_SUP and lo <= s <= hi and p > hi:       # support: the first print back down at the level (06:38, 06:50)
                side = 1
            elif r < E2C07_RES and lo <= s <= hi and p < lo:     # resistance: the first print back up at the level (09:21)
                side = -1
            else:
                continue
            stop = K - side * E2C07_STOP                 # 45 NIFTY points beyond the level (07:16)
            risk = side * (s - stop)
            if not risk > 0:
                continue
            c = _key(day, _atm(day, i), "C" if side > 0 else "P")
            if last is not None and i == busy + 1 and c == last:
                continue                                 # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, i, side, stop, s + 2 * side * risk)   # no target of his: 1:2 on NIFTY (A); else the desk's 15:14 close
            k = _atm_leg(ctx_, picks, "E2C-07", day, i, side, i_out, risk)
            if k is None:
                continue
            trades += 1
            busy, last = (i_out if i_out is not None else n), k
            break


e2c07, e2c07_x = _place2("E2C-07")


# ── HPL-07 HOLD with Priyank: Bollinger (20, 2) W / M on NIFTY 5 minutes, band exit, swing low, a lower (or equal) low, a close beyond the swing high buys the call (put), stop the second low, half at 1:1, the rest where the drop began ──
META_HPL07 = dict(sid="HPL-07", name="Bollinger (20,2) W / M on 5 minutes: band exit, swing low, a lower (or equal) low, then a 5-minute close above the last swing high buys the ATM call; stop the second low; half at 1:1, rest at the start of the drop",
                  chan="HOLD with Priyank", video="1HrzR91m7ww", tfs=(1,), limits="L3", origin="moved+completed")


def _hpl07_find(b, j, st, side, lo_s, low_s, up_s, high_s, today0):
    """One step of the pattern for candle j, in the frame where a call is the pattern (prices times side). Returns the break
    data (L2 in the frame, neckline in the frame, the second-low candle) when candle j closes beyond the neckline, else None.
    st is the pattern's state dict, changed in place; st['dead'] marks a pattern that is over."""
    if "E" not in st:
        if low_s[j] < lo_s[j]:                         # band exit: a candle outside the lower band (upper for a put) (27:10)
            st["E"] = j
        return None
    if "q1" not in st:
        got = [(q, v) for q, v in _frac_list(b, j, side < 0) if st["E"] <= q <= st["E"] + 5 and q >= today0]   # the first swing low at or after it (A)
        if got:
            st["q1"], st["L1"] = got[-1][0], side * got[-1][1]
        elif j > st["E"] + 7:
            st.clear()                                 # no swing low came: the pattern lapses (A)
            if low_s[j] < lo_s[j]:
                st["E"] = j
        return None
    q1, L1 = st["q1"], st["L1"]
    if "s2" not in st:
        if any(high_s[q] >= up_s[q] for q in range(q1 + 1, j + 1)):    # price has tested the other band since: this low (high) is no longer considered (23:13); the middle band may be touched
            st.clear()
            if low_s[j] < lo_s[j]:
                st["E"] = j
            return None
        if j > q1 and low_s[j] <= L1 + TOL * abs(L1) and any(q1 < q < j for q, _v in _frac_list(b, j, side > 0)):   # a lower (or equal) low after a swing high between (23:53, 27:28; A)
            st["s2"] = j
        return None
    if j <= st["s2"]:
        return None
    hs = [side * v for q, v in _frac_list(b, j, side > 0) if q1 < q < st["s2"]]    # the last swing high between the two lows (28:13; A)
    if not hs or not side * float(b.c[j]) > hs[0]:     # a close beyond it (28:22)
        return None
    L2 = float(np.min(low_s[q1:j + 1]))                # the lowest low from the first low to now (A)
    return L2, hs[0]


def _hpl07_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 5, n_prev=2)                 # NIFTY 5 minutes (26:08); two earlier sessions warm the bands
    if int((b.off < 0).sum()) < 20:
        return
    c, h, l = (np.asarray(x, float) for x in (b.c, b.h, b.l))
    _m, up, lo = I.bollinger(c, 20, 2.0)               # Bollinger (20, 2) of the close (10:37)
    ist = _ist_min(day)
    today0 = int(np.flatnonzero(b.off == 0)[0]) if (b.off == 0).any() else len(c)
    sts = {1: {}, -1: {}}
    trades, busy, last = 0, -1, None
    for j, d in _closed_today(b):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # closes from the first candle to 15:00, 3 trades a day (A)
            break
        if not (np.isfinite(up[j]) and np.isfinite(lo[j])):
            continue
        for side in (1, -1):
            low_s = l if side > 0 else -h
            lo_s = lo if side > 0 else -up
            high_s, up_s = (h, up) if side > 0 else (-l, -lo)
            r = _hpl07_find(b, j, sts[side], side, lo_s, low_s, up_s, high_s, today0)
            if r is None:
                continue
            L2s, necks = r
            q1, E = sts[side]["q1"], sts[side]["E"]
            sts[side].clear()                          # one trade per pattern, taken or not (A)
            s_in = float(c[j])
            c_s = side * s_in
            tgt1_s = necks + (necks - L2s)             # first target as far beyond the neckline as the low was below it (14:06; 1:1)
            if not (tgt1_s - c_s > 0 and c_s - L2s > 0):    # the first target is already reached at the close: nothing left to trade (A)
                continue
            if d <= busy or (last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last):
                continue                               # one position at a time (A); the desk cannot buy back a contract in the minute its sale fills
            tgt1 = side * tgt1_s
            stop = side * max(L2s, c_s - (tgt1_s - c_s))   # the stop belongs at the second low (19:42); entered later than the neckline, he moves it up until the first target is 1:1 (21:15)
            t2 = [side * v for q, v in _frac_list(b, j, side > 0) if q < E and int(b.off[q]) >= -1][:1]   # where the drop began: the last swing high before the band exit (20:02; A)
            if t2 and t2[0] > tgt1_s:
                i_out = _spot_exit(day, d, side, stop, side * t2[0], be_at=side * (tgt1 - s_in))   # the rest to the second target, its stop at the entry once the first target is reached (19:54, 20:02)
                i_half = _first(day, d, i_out if i_out is not None else len(day.t) - 1, lambda s, v=tgt1, sd=side: sd * (s - v) >= 0)   # half sold at the first target (19:54)
            else:
                i_out = _spot_exit(day, d, side, stop, tgt1)    # no second target beyond the first: all of it at the first (A)
                i_half = None
            k = _atm_leg(ctx_, picks, "HPL-07", day, d, side, i_out, side * (s_in - stop), i_half=i_half)   # the current weekly ATM call / put (A)
            if k is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
                break


hpl07, hpl07_x = _place2("HPL-07")


# ── NGU-01 NiFTY Gurukulam: a triangle on NIFTY's 1 minute breaks first, then the same triangle on the ATM option's own chart breaks out too; buy it; stop = the broken level on NIFTY; sell in steps at 1R to 4R ──
META_NGU01 = dict(sid="NGU-01", name="Triangle on NIFTY 1 minute plus the same triangle on the ATM option: when NIFTY and the option (call chart for an up break, put chart for a down break) both break out, buy it; stop on the NIFTY chart; sell in steps at 1R to 4R",
                  chan="NiFTY Gurukulam", video="rbNrrFsH2Qw", tfs=(1,), limits="L3", origin="completed")

NGU01_WIN, NGU01_AGE, NGU01_CONFIRM = 40, 10, 10    # a triangle lives in the last 40 minutes, its last pivot at most 10 minutes old (A); the option confirms within 10 minutes of NIFTY (A)
NGU01_STEPS = (1.0, 4.0)                            # the desk books half at 1R (his compulsory 1:1, 08:39) and the rest at 4R, his last step (08:17; A)


def _ngu01_tri(x, i):
    """The triangle of the one-minute series x known at snapshot i (prints up to i-1 only): ((slope, q, p) of the falling line through the
    last two pivot highs, (slope, q, p) of the rising line through the last two pivot lows), or None. A pivot = a print above (below)
    the 2 prints before and the 2 after it (A); the lines must still be apart at the last pivot, the last pivot at most 10 minutes old (A)."""
    lo0 = max(2, i - NGU01_WIN)
    hi, lo = [], []
    for q in range(lo0, i - 2):                    # a pivot at q is known from q + 2 on
        a = x[q - 2:q + 3]
        if not np.all(np.isfinite(a)):
            continue
        if a[2] > max(a[0], a[1], a[3], a[4]):
            hi.append(q)
        elif a[2] < min(a[0], a[1], a[3], a[4]):
            lo.append(q)
    if len(hi) < 2 or len(lo) < 2:
        return None
    h1, h2, l1, l2 = hi[-2], hi[-1], lo[-2], lo[-1]
    if not (x[h2] < x[h1] and x[l2] > x[l1]):      # two descending highs and two ascending lows
        return None
    if i - max(h2, l2) > NGU01_AGE:
        return None
    su, sl = (x[h2] - x[h1]) / (h2 - h1), (x[l2] - x[l1]) / (l2 - l1)
    tm = max(h2, l2)
    if not (x[h2] + su * (tm - h2) > x[l2] + sl * (tm - l2)):   # converging, not yet met at the last pivot
        return None
    return (su, h2, float(x[h2])), (sl, l2, float(x[l2]))


def _ngu01_val(line, t):
    return line[2] + line[0] * (t - line[1])


def _ngu01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp:
        return
    ist, n = _ist_min(day), len(day.t)
    x = np.asarray(day.spot, float)
    trades, busy, last, pend = 0, -1, None, None
    for i in range(3, n):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        if i <= busy:                                  # one position at a time (A)
            pend = None
            continue
        if int(ist[i]) < T(9, 30) or not np.isfinite(x[i]):   # from 09:30: the 40-minute pattern needs time (A)
            continue
        s = float(x[i])
        if pend is None:
            tri = _ngu01_tri(x, i)
            if tri is None or not np.isfinite(x[i - 1]):
                continue
            up, dn = tri
            if s > _ngu01_val(up, i) and x[i - 1] <= _ngu01_val(up, i - 1):      # NIFTY breaks the upper line first (21:36)
                side, ln = 1, up
            elif s < _ngu01_val(dn, i) and x[i - 1] >= _ngu01_val(dn, i - 1):    # ... or the lower line (down break, 09:00)
                side, ln = -1, dn
            else:
                continue
            a = _atm(day, i)
            key = _key(day, a, "C" if side > 0 else "P")   # the ATM strike at the minute the spot breaks; the call chart for an up break, the put chart for a down break (19:57)
            if key is None:
                continue
            pend = dict(side=side, ln=ln, bn=i, key=key, lvl=_ngu01_val(ln, i), m=_mids(day, key))
        else:
            side, ln = pend["side"], pend["ln"]
            if side * (s - _ngu01_val(ln, i)) <= 0 or i - pend["bn"] > NGU01_CONFIRM:   # back inside his triangle (or too late): the set-up is dead
                pend = None
                continue
        m, key = pend["m"], pend["key"]
        if not (np.isfinite(m[i]) and np.isfinite(m[i - 1])):
            continue
        ot = _ngu01_tri(m, i)                          # the option's own triangle; its premium must break above its upper line (21:36; the put chart breaks up when NIFTY breaks down)
        if ot is None or not m[i] > _ngu01_val(ot[0], i):
            continue
        if last is not None and i == busy + 1 and key == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        lvl, R = pend["lvl"], side * (s - pend["lvl"])  # the stop: the level that broke, crossed back (21:58); R = entry to it on NIFTY
        pend = None
        if not R > 0:                                  # the stop must be beyond the entry
            continue
        # half at 1R (08:39), the rest at 4R (08:17); after the half the rest's stop is the entry print (the desk's rule)
        i_half = _first(day, i, n - 1, lambda v: side * (v - s) >= NGU01_STEPS[0] * R)
        i_out = _spot_exit(day, i, side, lvl, s + side * NGU01_STEPS[1] * R, be_at=NGU01_STEPS[0] * R)
        if i_half is not None and i_out is not None and i_half >= i_out:
            i_half = None
        k = _atm_leg(ctx_, picks, "NGU-01", day, i, side, i_out, R, i_half=i_half)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else n), k


ngu01, ngu01_x = _place2("NGU-01")


# ── NMN-04 Nitin Murarka Nifty ke Nishanebaaz: the intraday change-in-OI put/call ratio of NIFTY's chain: above 1 buys the ATM call, below 1 the ATM put, at the first 5-minute close on that side; stop last 5 candles' end, 1:2 ──
META_NMN04 = dict(sid="NMN-04", name="Intraday change-in-OI put/call ratio on NIFTY's chain: above 1 buys the ATM call, below 1 the ATM put, at the first 5-minute close on that side; stop last 5 candles' end, 1:2",
                  chan="Nitin Murarka Nifty ke Nishanebaaz", video="cotueWLn-yg", tfs=(1,), limits="L3", origin="completed")


def _nmn04_pcr(days, di, d):
    """PCR of the change in OI at snapshot d (10:55, 11:11): the sum over the current weekly expiry's recorded strikes of (put OI now less
    the previous session's last recorded OI) over the same for the calls (A: the whole chain, the first reading he shows, 10:41). None when
    the previous session is missing or a total is not above zero."""
    day = days[di]
    if di < 1 or not day.exp:
        return None
    exp0, prev = day.exp[0], days[di - 1]
    dp = dc = 0.0
    ns = 0
    for (e, K, cp), a in day.q.items():
        if e != exp0 or cp != "C":
            continue
        kc, kp = (e, K, "C"), (e, K, "P")
        if kp not in day.q or kc not in prev.q or kp not in prev.q:
            continue
        oc, op = _oi(day, kc, d), _oi(day, kp, d)
        pc, pp = prev.q[kc][:, 3].astype(float), prev.q[kp][:, 3].astype(float)
        pc, pp = pc[np.isfinite(pc)], pp[np.isfinite(pp)]
        if not (np.isfinite(oc) and np.isfinite(op) and len(pc) and len(pp)):
            continue
        dc += oc - float(pc[-1])
        dp += op - float(pp[-1])
        ns += 1
    if ns < 5 or not (dp > 0 and dc > 0):
        return None
    return dp / dc


def _nmn04_ctx(ctx_, picks, days, di):
    day = days[di]
    o, h, l, c, dec, start = _ibars(day, 5)            # NIFTY 5-minute candles (A: the plan's default timeframe)
    ist = _ist_min(day)
    trades, busy, last, prev_side = 0, -1, None, 0
    for j in range(len(c)):
        d = int(dec[j])
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # closes from the first one to 15:00, 3 trades a day (A)
            break
        pcr = _nmn04_pcr(days, di, d)                  # read at each 5-minute close (A)
        side = 0 if pcr is None or pcr == 1.0 else (1 if pcr > 1.0 else -1)   # above 1: positive, the call (11:11, 12:23); the other way: the put (12:31)
        was, prev_side = prev_side, side
        if not side or side == was:                    # the event is the change of side, or the day's first reading with a side (A)
            continue
        if d <= busy:                                  # one position at a time (A); a flip while in a trade does not close it (he names no exit)
            continue
        j0 = max(0, j - 4)                             # no signal candle: the last 5 closed candles of today, this one included (A)
        stop = float(l[j0:j + 1].min()) if side > 0 else float(h[j0:j + 1].max())
        s_in = float(c[j])
        risk = side * (s_in - stop)
        if not risk > 0:
            continue
        if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        i_out = _spot_exit(day, d, side, stop, s_in + 2 * side * risk)   # target 1:2 on NIFTY (A); else the desk's 15:14 close
        k = _atm_leg(ctx_, picks, "NMN-04", day, d, side, i_out, risk)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


nmn04, nmn04_x = _place2("NMN-04")


# ── PCA-01 Pivot Call: expiry-day gamma blast - after 14:30 (day range under 1%) the ATM straddle on 1 minute breaks its previous swing high, the spot's side picks the ATM call or put; stop below the breakout minute on the option, target 1:2 in option points ──
META_PCA01 = dict(sid="PCA-01", name="Expiry-day gamma blast: after 14:30 (day range under 1%) the ATM straddle on 1 minute breaks its previous swing high, the spot's side picks the ATM call or put; stop below the breakout minute on the option, target the double of the premium",
                  chan="Pivot Call", video="CmFz_QjYq4U", tfs=(1,), limits="L3", origin="completed")

PCA01_RANGE = 0.01                      # the market must not have moved more than 1% by 14:30 (02:34, 05:09)


def _pca01_ctx(ctx_, picks, days, di):
    day = days[di]
    if not day.exp or day.exp[0] != day.date:          # applicable only on expiry day (12:52)
        return
    ist, n = _ist_min(day), len(day.t)
    x = np.asarray(day.spot, float)
    i30 = _idx(day, T(14, 30))                         # his 2:30 pm candle (02:17)
    if i30 < 0 or not np.isfinite(x[i30]):
        return
    seen = x[:i30 + 1][np.isfinite(x[:i30 + 1])]
    if not (seen.max() - seen.min()) / seen.min() <= PCA01_RANGE:   # high to low from the open to 14:30 within 1% (05:09, 10:04)
        return
    K = float(round(float(x[i30]) / OPT_STEP) * OPT_STEP)   # the straddle strike: the ATM at 14:30 (06:40)
    kc, kp = _key(day, K, "C"), _key(day, K, "P")
    if kc is None or kp is None:
        return
    v = _mids(day, kc) + _mids(day, kp)                # the straddle chart: call + put of one strike, 1 minute (07:09)
    hv, _ = _fractals(v, v)                            # swing highs of the straddle (04:25; A: the plan's 5-bar fractal), known two prints later
    sh, sl = _fractals(x, x)                           # the same swing definition on the spot chart: which side broke out (08:03)
    trades, busy, last, H = 0, -1, None, None
    for i in range(max(i30, 1), n):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:   # entries 14:30 to 15:00 (02:17), 3 trades a day (A)
            break
        if not (np.isfinite(v[i]) and np.isfinite(v[i - 1])):
            continue
        if H is None:                                  # the break of the previous swing high is the event (04:25, 07:20)
            h0 = hv[i - 1]
            if i > busy and np.isfinite(h0) and v[i] > h0 and v[i - 1] <= h0:
                H = float(h0)
            else:
                continue
        elif v[i] <= H:                                # the straddle fell back under that high: no break any more
            H = None
            continue
        if i <= busy:
            continue
        s = float(x[i])
        side = 1 if (np.isfinite(sh[i - 1]) and s > sh[i - 1]) else -1 if (np.isfinite(sl[i - 1]) and s < sl[i - 1]) else 0   # the spot breaks up: the call, down: the put (03:31, 08:44)
        if not side:
            continue                                   # wait while the straddle stays above its high (A)
        a = _atm(day, i)
        key = _key(day, a, "C" if side > 0 else "P")   # the ATM option, preferably (05:03)
        if key is None:
            continue
        if last is not None and i == busy + 1 and key == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        m = _mids(day, key)
        if not (np.isfinite(m[i]) and np.isfinite(m[i - 1])):
            continue
        S = float(min(m[i], m[i - 1]))                 # below the breakout candle on the option's chart: a one-minute candle = its two prints (09:56; A)
        x_ = next((y for y in range(i + 1, n) if np.isfinite(ask(day, key, y)) and int(ist[y]) > int(ist[i])), None)
        if x_ is None:
            continue
        E = float(ask(day, key, x_))
        R = E - S
        if not R > 0:
            H = None
            continue
        y = None
        for q in range(x_ + 1, n):                     # stop under the breakout candle; target the double of the premium paid: 18 -> 36-37 (10:04), 27/28 -> 54-55 (12:10); on the bid (A)
            if int(ist[q]) >= T(15, 14):
                break
            bq = float(bid(day, key, q))
            if np.isfinite(bq) and (bq <= S or bq >= 2 * E):
                y = q
                break
        _leg(ctx_, picks, "PCA-01", day, key, day.t[i], None if y is None else day.t[y], frac=0.95,
             risk_frac=min(max(R / E, MIN_RISK_FRAC), 0.95))
        trades += 1
        busy, last, H = (y if y is not None else n), key, None


pca01, pca01_x = _place2("PCA-01")


# ── RUM-01 The Rumers: opening range reversal, the first 15-minute candle >= 25% of the daily ATR against the 50 SMA bias; a print over the previous red 5-minute candle's high buys, stop the day's low, target the open ──
META_RUM01 = dict(sid="RUM-01", name="Opening range reversal: day's first 15-min candle at least 25% of the daily ATR against the 50 SMA bias; a print over the previous red 5-min candle's high buys the ATM call (mirror: put); stop the day's low; target the open",
                  chan="The Rumers", video="4zazKDSXlh8", tfs=(1,), limits="L3", origin="moved+completed")

RUM01_ATR_DAYS = 6                       # the daily ATR: the sessions the desk keeps (A: the plan's six, not 14)
RUM01_SHARE = 0.25                       # the opening candle at least 25% of the daily ATR (11:46)


def _rum01_atr(days, di):
    """The mean true range (high less low, widened to the previous session's last print) of the six sessions before day di
    (A: his daily ATR(14) needs more sessions than the desk keeps); None with fewer than six earlier sessions."""
    if di < RUM01_ATR_DAYS:
        return None
    tr = []
    for k in range(di - RUM01_ATR_DAYS, di):
        x = np.asarray(days[k].spot, float)
        x = x[np.isfinite(x)]
        if not len(x):
            return None
        hi, lo = float(x.max()), float(x.min())
        if k >= 1:
            y = np.asarray(days[k - 1].spot, float)
            y = y[np.isfinite(y)]
            if len(y):
                hi, lo = max(hi, float(y[-1])), min(lo, float(y[-1]))
        tr.append(hi - lo)
    return float(np.mean(tr))


def _rum01_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    if not len(day.t) or int(ist[0]) != T(9, 15):
        return
    atr = _rum01_atr(days, di)
    b15 = _series(days, di, 15, n_prev=3)              # NIFTY 15 minutes (09:00): the 50 SMA of their closes (A: his daily 50 SMA cannot be had)
    bars15 = _closed_today(b15)
    if atr is None or not bars15 or int(b15.start[bars15[0][0]]) != T(9, 15) or int((b15.off < 0).sum()) < 50:
        return
    j0, d0 = bars15[0]                                 # the first 15-minute candle, once closed (08:58)
    o0, h0, l0, c0 = (float(x[j0]) for x in (b15.o, b15.h, b15.l, b15.c))
    if c0 == o0:
        return
    jp = j0 - 1                                        # the bias is read before the open, on the finished chart (02:47: first the daily chart, then the 15-minute one; A):
    sma = np.mean(np.asarray(b15.c, float)[jp - 49:jp + 1])   # the 50 SMA of the 15-minute closes up to the previous session's last candle (with its 15:30 print)
    bias = 1 if float(b15.c[jp]) >= sma else -1        # that close at or above it: buy dips (04:07); below: sell rallies (05:32)
    if bias * (c0 - o0) >= 0:                          # the sweep runs against the bias: a red opening candle for the long side, a green one for the short (13:57; A)
        return
    side, open_px = bias, float(day.spot[0])           # the target: where the first candle started, the opening range (17:23; A: the 09:15 print)
    pc = _prev_hlc(days, di)
    if pc is not None and side * (pc[2] - open_px) > 0:    # a gap against the bias belongs to the move: it started at yesterday's close, the target is "the start of the entire move" (23:05, 24:34)
        open_px = float(pc[2])
    size = max(h0 - l0, open_px - l0 if side > 0 else h0 - open_px)
    if not size >= RUM01_SHARE * atr:                  # the whole move, wicks and the gap included, at least 25% of the daily ATR (11:46, 23:05)
        return
    b5 = _series(days, di, 5, n_prev=0)                # NIFTY 5 minutes (15:20)
    bars5 = _closed_today(b5)
    if not bars5:
        return
    o5, h5, l5, c5 = (np.asarray(x, float) for x in (b5.o, b5.h, b5.l, b5.c))
    lvl, n = None, -1                                  # the level: the last closed 5-minute candle's high (low) when it is red (green)
    trades, busy, last = 0, -1, None
    for i in range(d0, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # 09:30 to 15:00, 3 trades a day (A)
            break
        s, sp = float(day.spot[i]), float(day.spot[i - 1])
        if lvl is not None and i > d0 and np.isfinite(s) and np.isfinite(sp) and side * (s - lvl) > 0 and side * (sp - lvl) <= 0:
            lvl = None                                 # the first print through the previous red candle's high (16:01), no close needed (16:55); used, also when a position hides it (A)
            x = np.asarray(day.spot[:i + 1], float)
            stop = float(np.nanmin(x) if side > 0 else np.nanmax(x))   # the low (high) of the day so far (17:10)
            risk = side * (s - stop)
            if (i > busy and risk > 0 and side * (open_px - s) > 0
                    and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last)):
                i_out = _spot_exit(day, i, side, stop, open_px)   # a print at the opening price (17:31); his stop; no 1:2; else the desk's 15:14
                k = _atm_leg(ctx_, picks, "RUM-01", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
                if k is not None:
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k
        while n + 1 < len(bars5) and bars5[n + 1][1] <= i:    # the candles closing at this print are known from here on
            n += 1
            j = bars5[n][0]
            red = side * (c5[j] - o5[j]) < 0           # a red candle for a buy (a green one for a sell): one reversal candle takes out its top (15:20)
            lvl = float(h5[j] if side > 0 else l5[j]) if red else None


rum01, rum01_x = _place2("RUM-01")


# ── RUM-02 The Rumers: the same 25%-of-ATR sweep later in the day: a straight run of 5-minute candles against the 50 SMA bias, a print over the last one's high buys, stop under it, target the run's start ──
META_RUM02 = dict(sid="RUM-02", name="Delayed opening-range reversal (5m): later in the day a straight run of red candles falls at least 25% of the daily ATR while NIFTY is above its 50 SMA; the first print over the last red candle's high buys the ATM call (mirror: put); stop under that candle, target the start of the move",
                  chan="The Rumers", video="4zazKDSXlh8", tfs=(1,), limits="L3", origin="moved+completed")

RUM02_ATR_DAYS = 6                       # the daily ATR: the sessions the desk keeps (A: the plan's six, not 14)
RUM02_SHARE = 0.25                       # one straight move of at least 25% of the daily ATR (20:21, 25:26)


def _rum02_atr(days, di):
    """The mean true range (high less low, widened to the previous session's last print) of the six sessions before day di
    (A: his daily ATR(14) needs more sessions than the desk keeps); None with fewer than six earlier sessions."""
    if di < RUM02_ATR_DAYS:
        return None
    tr = []
    for k in range(di - RUM02_ATR_DAYS, di):
        x = np.asarray(days[k].spot, float)
        x = x[np.isfinite(x)]
        if not len(x):
            return None
        hi, lo = float(x.max()), float(x.min())
        if k >= 1:
            y = np.asarray(days[k - 1].spot, float)
            y = y[np.isfinite(y)]
            if len(y):
                hi, lo = max(hi, float(y[-1])), min(lo, float(y[-1]))
        tr.append(hi - lo)
    return float(np.mean(tr))


def _rum02_ctx(ctx_, picks, days, di):
    day = days[di]
    ist = _ist_min(day)
    atr = _rum02_atr(days, di)
    b15 = _series(days, di, 15, n_prev=3)              # the 50 SMA of 15-minute closes (A: his daily 50 SMA cannot be had)
    old = np.flatnonzero(b15.off < 0)
    if atr is None or len(old) < 50:
        return
    c15 = np.asarray(b15.c, float)
    jp = int(old[-1])                                  # the bias is read before the open, on the finished chart (19:46: "before we ever got involved")
    side = 1 if c15[jp] >= np.mean(c15[jp - 49:jp + 1]) else -1    # at or above it: buy dips (04:07, 20:27); below: sell rallies (05:32)
    b5 = _series(days, di, 5, n_prev=0)                # the 5-minute chart (19:40)
    bars = _closed_today(b5)
    o5, h5, l5, c5 = (np.asarray(x, float) for x in (b5.o, b5.h, b5.l, b5.c))
    run, lvl, n = [], None, -1                         # the straight move: consecutive candles against the bias; the level its last candle sets
    trades, busy, last = 0, -1, None
    for i in range(len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # to 15:00, 3 trades a day (A)
            break
        s = float(day.spot[i])
        if lvl is not None and np.isfinite(s) and side * (s - lvl[0]) > 0:     # the next candle takes out the high of this candle: "we have a trade" (20:45, 21:08)
            _l, stop, tgt = lvl
            lvl, run = None, []                        # this sweep has had its trade (A)
            risk = side * (s - stop)                   # "the stop loss goes below the previous candle" (21:12)
            if (i > busy and risk > 0 and side * (tgt - s) > 0
                    and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last)):
                i_out = _spot_exit(day, i, side, stop, tgt)    # back to the origin of the entire move (21:20); his stop; no 1:2
                k = _atm_leg(ctx_, picks, "RUM-02", day, i, side, i_out, risk)   # the current weekly ATM call / put (A)
                if k is not None:
                    trades += 1
                    busy, last = (i_out if i_out is not None else len(day.t)), k
        while n + 1 < len(bars) and bars[n + 1][1] <= i:    # the candles closing at this print are known from here on
            n += 1
            j = bars[n][0]
            lvl = None                                 # the level holds for the next candle only, as in the opening version (A)
            if int(b5.start[j]) < T(9, 30):            # the first 15 minutes are the opening version, RUM-01 (A)
                continue
            if side * (c5[j] - o5[j]) >= 0:            # a candle the other way (or without a body) ends the straight move (A)
                run = []
                continue
            run.append(j)
            far = float(l5[run].min()) if side > 0 else float(h5[run].max())
            top = float(h5[run[0]]) if side > 0 else float(l5[run[0]])
            if side * (top - far) >= RUM02_SHARE * atr:    # the whole move, wicks included, at least 25% of the daily ATR (20:21)
                lvl = (float(h5[j]), float(l5[j]), float(o5[run[0]])) if side > 0 else (float(l5[j]), float(h5[j]), float(o5[run[0]]))


rum02, rum02_x = _place2("RUM-02")


# ── SIA-01 Amar Bhatia: Heikin Ashi 15 minutes, a doji at a top / bottom, then an open = low (high) candle, its high (low) broken on the next candle buys the ATM call (put), stop the doji's low (high), trail, out on the first red (green) ──
META_SIA01 = dict(sid="SIA-01", name="Heikin Ashi 15 minutes: a doji at a top or bottom, then a candle with open = low (open = high), the first print through its high (low) buys the ATM call (put); stop the doji's low (high); trail, out on the first red (green)",
                  chan="Stock Investment Academy by Amar Bhatia Sir", video="MPgV2GYQ3r0", tfs=(1,), limits="L3", origin="completed")

SIA01_WARM = 25                         # at least one earlier session of 15-minute candles, for the Heikin Ashi open (A)
SIA01_EPS = 1e-9                        # "open equals low (high)": the Heikin Ashi open is its low (high) exactly (07:18)
SIA01_LAST = T(12, 0)                   # "before 12, 1:00": the first value, no entry from 12:00 (11:50; A)


def _sia01_bars(days, di):
    """NIFTY's 15-minute candles of the six sessions before day di and of today (_series), each earlier session's 15:30 print
    joined to its 15:15 candle as that candle's close: the recorder's print stands still from 15:15 until then (A)."""
    b = _series(days, di, 15, n_prev=6)
    o, h, l, c, keep = b.o, b.h.copy(), b.l.copy(), b.c.copy(), np.ones(len(b.c), bool)
    for j in np.flatnonzero((b.off < 0) & (b.start == T(15, 30))):
        if j and b.off[j - 1] == b.off[j] and b.start[j - 1] == T(15, 15):
            h[j - 1], l[j - 1], c[j - 1], keep[j] = max(h[j - 1], h[j]), min(l[j - 1], l[j]), c[j], False
    return type(b)(o=o[keep], h=h[keep], l=l[keep], c=c[keep], dec=b.dec[keep], start=b.start[keep], off=b.off[keep])


def _sia01_setups(b, bars, ho, hh, hl, hc):
    """Every (n, side, jD): the closed candle bars[n] is an open = low (high) candle (07:18) right after a Heikin Ashi doji
    (06:54) at a bottom (top), all of today."""
    red, grn = hc < ho, hc > ho
    tr = np.zeros(len(hc), int)                          # at a bottom (-1) = right after some red Heikin Ashi candles, at a top (+1) = after some green ones (05:32, 13:55, 14:19); some = the three before the doji (A)
    for q in range(3, len(hc)):
        tr[q] = -1 if red[q - 3:q].all() else 1 if grn[q - 3:q].all() else 0
    dj = (np.abs(hc - ho) <= 0.10 * (hh - hl)) & (hh > hl)       # a doji: a small body, long wicks (04:51; A: the plan's 10% of the range)
    out = []
    for n in range(1, len(bars)):
        j, jd = bars[n][0], bars[n - 1][0]
        if not dj[jd]:
            continue
        if hc[j] > ho[j] and ho[j] - hl[j] <= SIA01_EPS and tr[jd] < 0:
            out.append((n, 1, jd))                       # a doji at a bottom (05:32), a green open = low candle
        elif hc[j] < ho[j] and hh[j] - ho[j] <= SIA01_EPS and tr[jd] > 0:
            out.append((n, -1, jd))                      # a doji at a top, a red open = high candle (14:36)
    return out


def _sia01_ctx(ctx_, picks, days, di):
    day, ist = days[di], _ist_min(days[di])
    b = _sia01_bars(days, di)
    if not len(day.t) or int(ist[0]) != T(9, 15) or int((b.off < 0).sum()) < SIA01_WARM:   # a day whose first print is not at 09:15 is not
        return                                         # traded (A)
    ho, hh, hl, hc = I.ha_ohlc(b)                      # the 15-minute Heikin Ashi chart (04:10, 02:07)
    bars = _closed_today(b)
    setups = _sia01_setups(b, bars, ho, hh, hl, hc)
    trades, busy, last = 0, -1, None
    for n, side, jd in setups:
        j, d = bars[n]
        i_end = len(day.t) - 1
        if trades >= 3:                                # at most 3 trades a day (A)
            break
        lvl = float(hh[j]) if side > 0 else float(hl[j])     # the open = low candle's high (low) (07:30)
        stop = float(hl[jd]) if side > 0 else float(hh[jd])  # the doji's low (high) (07:55)
        t_end = int(b.start[j]) + 30                   # the third candle, the one after it (07:30; A: only that one)
        i_in = None
        for i in range(d + 1, i_end + 1):              # the first print through it, in the next candle (A) (07:30, 21:13)
            t, s = int(ist[i]), float(day.spot[i])
            if t >= t_end or t >= min(SIA01_LAST, B2_LAST_ENTRY):
                break
            if np.isfinite(s) and side * (s - lvl) > 0:
                i_in = i
                break
        if i_in is None or i_in <= busy:
            continue
        s_in = float(day.spot[i_in])
        R = side * (s_in - stop)
        if not R > 0:                                  # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        ends = [x for k, x in bars if x > i_in and side * (hc[k] - ho[k]) < 0]   # out at the close of the first candle of the other colour (11:24)
        i_tr = _trail1r(day, b, [(j, i_in)] + [x for x in bars if x[1] > i_in], 0, side, s_in, stop, R)   # the stop trailed as
        outs = [x for x in (i_tr, ends[0] if ends else None) if x is not None]   # price moves (16:06; A: the set's 1R trail)
        i_out = min(outs) if outs else None            # whichever comes first; else the desk's 15:14 (A); no target (11:24)
        k = _atm_leg(ctx_, picks, "SIA-01", day, i_in, side, i_out, R)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


sia01, sia01_x = _place2("SIA-01")


# ── SIA-02 Stock Investment Academy (Amar Bhatia): Heikin Ashi 15 minutes, a doji at a top / bottom, then one of the next two candles opens at its low (high), its high (low) broken in the next candle buys the ATM call (put), stop the doji's low (high), trail, out on the first red (green) ──
META_SIA02 = dict(sid="SIA-02", name="Heikin Ashi 15 minutes: a doji at a top or bottom, then one of the next two candles opens at its low (high), the first print through its high (low) buys the ATM call (put); stop the doji's low (high); trail, out on the first red (green) candle",
                  chan="Stock Investment Academy by Amar Bhatia Sir", video="3lQtfqba7tY", tfs=(1,), limits="L3", origin="completed")

SIA02_WARM = 25                         # at least one earlier session of 15-minute candles, for the Heikin Ashi open (A)
SIA02_EPS = 1e-9                        # "open equals low (high)": the Heikin Ashi open is its low (high) exactly (05:23)


def _sia02_bars(days, di):
    """NIFTY's 15-minute candles of the six sessions before day di and of today (_series), each earlier session's 15:30 print
    joined to its 15:15 candle as that candle's close: the recorder's print stands still from 15:15 until then (A)."""
    b = _series(days, di, 15, n_prev=6)
    o, h, l, c, keep = b.o, b.h.copy(), b.l.copy(), b.c.copy(), np.ones(len(b.c), bool)
    for j in np.flatnonzero((b.off < 0) & (b.start == T(15, 30))):
        if j and b.off[j - 1] == b.off[j] and b.start[j - 1] == T(15, 15):
            h[j - 1], l[j - 1], c[j - 1], keep[j] = max(h[j - 1], h[j]), min(l[j - 1], l[j]), c[j], False
    return type(b)(o=o[keep], h=h[keep], l=l[keep], c=c[keep], dec=b.dec[keep], start=b.start[keep], off=b.off[keep])


def _sia02_setups(b, bars, ho, hh, hl, hc):
    """Every (n, side, jD): the closed candle bars[n] is the first of the two candles after a Heikin Ashi doji (05:00) at a
    bottom (top) that opens at its low (high) (06:15, 05:23): the very next candle, else the one after it (11:45)."""
    red, grn = hc < ho, hc > ho
    tr = np.zeros(len(hc), int)                          # at a bottom (-1) = right after some red Heikin Ashi candles, at a top (+1) = after some green ones (04:46, 08:17); some = the three before the doji (A)
    for q in range(3, len(hc)):
        tr[q] = -1 if red[q - 3:q].all() else 1 if grn[q - 3:q].all() else 0
    dj = (np.abs(hc - ho) <= 0.10 * (hh - hl)) & (hh > hl)       # a doji: a small body, long wicks (02:08, 04:49; A: the plan's 10% of the range)
    out = []
    for m in range(len(bars) - 1):
        jd = bars[m][0]
        if not dj[jd] or tr[jd] == 0:
            continue
        side = 1 if tr[jd] < 0 else -1                   # a doji at a bottom: calls (05:00); at a top: puts (08:17)
        for n in (m + 1, m + 2):                         # the first candle after it, or one more candle waited for (11:45)
            if n >= len(bars):
                break
            j = bars[n][0]
            if side > 0 and hc[j] > ho[j] and ho[j] - hl[j] <= SIA02_EPS:
                out.append((n, 1, jd))                   # a green open = low candle (05:23)
                break
            if side < 0 and hc[j] < ho[j] and hh[j] - ho[j] <= SIA02_EPS:
                out.append((n, -1, jd))                  # a red open = high candle (08:59)
                break
    return sorted(out)


def _sia02_ctx(ctx_, picks, days, di):
    day, ist = days[di], _ist_min(days[di])
    b = _sia02_bars(days, di)
    if not len(day.t) or int(ist[0]) != T(9, 15) or int((b.off < 0).sum()) < SIA02_WARM:   # a day whose first print is not at 09:15 is not
        return                                         # traded (A)
    ho, hh, hl, hc = I.ha_ohlc(b)                      # the 15-minute Heikin Ashi chart (03:28, 05:55)
    bars = _closed_today(b)
    setups = _sia02_setups(b, bars, ho, hh, hl, hc)
    trades, busy, last = 0, -1, None
    for n, side, jd in setups:
        j, d = bars[n]
        i_end = len(day.t) - 1
        if trades >= 3:                                # at most 3 trades a day (A)
            break
        lvl = float(hh[j]) if side > 0 else float(hl[j])     # the open = low candle's high (low) (06:15)
        stop = float(hl[jd]) if side > 0 else float(hh[jd])  # the doji's low (high) (06:47)
        t_end = int(b.start[j]) + 30                   # the candle after it (06:15; A: only that one)
        i_in = None
        for i in range(d + 1, i_end + 1):              # the first print through it, in the next candle (A) (06:40)
            t, s = int(ist[i]), float(day.spot[i])
            if t >= t_end or t >= B2_LAST_ENTRY:   # no time limit is named: to 15:00 (A)
                break
            if np.isfinite(s) and side * (s - lvl) > 0:
                i_in = i
                break
        if i_in is None or i_in <= busy:
            continue
        s_in = float(day.spot[i_in])
        R = side * (s_in - stop)
        if not R > 0:                                  # the stop not beyond the entry: no trade (A)
            continue
        if last is not None and i_in == busy + 1 and _key(day, _atm(day, i_in), "C" if side > 0 else "P") == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        ends = [x for k, x in bars if x > i_in and side * (hc[k] - ho[k]) < 0]   # out at the close of the first candle of the other colour (07:13)
        i_tr = _trail1r(day, b, [(j, i_in)] + [x for x in bars if x[1] > i_in], 0, side, s_in, stop, R)   # the stop trailed as
        outs = [x for x in (i_tr, ends[0] if ends else None) if x is not None]   # price moves (07:55; A: the set's 1R trail)
        i_out = min(outs) if outs else None            # whichever comes first; else the desk's 15:14 (A); no target (07:13)
        k = _atm_leg(ctx_, picks, "SIA-02", day, i_in, side, i_out, R)   # the current weekly ATM call / put (A)
        if k is None:
            continue
        trades += 1
        busy, last = (i_out if i_out is not None else len(day.t)), k


sia02, sia02_x = _place2("SIA-02")


# ── TBI-01 Trade Bazaar India (AlgoTest): at 09:35 the call and the put priced nearest Rs 90; each is bought when its premium is 10 points above its 09:35 price; stop 10 points trailed 1 per 1; out 15:00; one re-entry after a stop ──
META_TBI01 = dict(sid="TBI-01", name="AlgoTest momentum buying: at 09:35 the call and the put priced nearest Rs 90; each is bought when its premium is 10 points above its 09:35 price; stop 10 points trailed 1 per 1; out 15:00; one re-entry after a stop",
                  chan="Trade Bazaar India", video="OVuw8Fl8KC4", tfs=(1,), limits="FREE", origin="moved+completed")

TBI01_PREM, TBI01_MOM, TBI01_SL = 90.0, 10.0, 10.0     # premium nearest 90 (00:58), momentum 10 points (01:27), stop 10 points trailed 1 per 1 (00:58, 01:05): option points


def _tbi01_ctx(ctx_, picks, days, di):
    day = days[di]
    i0, i15 = _idx(day, T(9, 35)), _idx(day, T(15, 0))   # starts 09:35, out at 15:00 (00:42)
    if i0 < 0 or not day.exp:
        return
    ist, n = _ist_min(day), len(day.t)
    exp0 = day.exp[0]
    for cp in "CP":                                    # call and put each on its own (01:27, 02:00)
        best = None
        for (e, K, c), a in day.q.items():
            if e != exp0 or c != cp:
                continue
            p = mid(day, (e, K, c), i0)
            if np.isfinite(p) and (best is None or abs(p - TBI01_PREM) < best[0]):
                best = (abs(p - TBI01_PREM), (e, K, c), float(p))
        if best is None:
            continue
        key, ref = best[1], best[2]                    # the leg whose premium is closest to 90, and its 09:35 price (00:58; A: the mid)
        entries, busy, i = 0, -1, i0 + 1
        while i < n and entries < 2:                   # the first entry and one re-entry after a stop (01:12; A)
            if int(ist[i]) >= B2_LAST_ENTRY or (i15 >= 0 and i >= i15):
                break
            a_i = ask(day, key, i)
            if i <= busy + 1 or not np.isfinite(a_i):  # the desk cannot buy the contract back in the minute its sale fills
                i += 1
                continue
            if entries == 0 and not a_i >= ref + TBI01_MOM:   # the first entry: the premium 10 points over its 09:35 price (01:27)
                i += 1
                continue
            x = next((y for y in range(i + 1, n) if np.isfinite(ask(day, key, y)) and int(ist[y]) > int(ist[i])), None)
            if x is None:
                break
            E = float(ask(day, key, x))
            hi, y, stopped = E, None, False
            for q in range(x + 1, n):
                if i15 >= 0 and q >= i15:              # everything is sold at 15:00 (00:49)
                    y = i15
                    break
                bq = float(bid(day, key, q))
                if not np.isfinite(bq):
                    continue
                if bq <= hi - TBI01_SL:                # the stop: 10 points under the highest bid since the entry, trailed 1 per 1 (01:05)
                    y, stopped = q, True
                    break
                hi = max(hi, bq)
            _leg(ctx_, picks, "TBI-01", day, key, day.t[i], None if y is None else day.t[y], frac=0.95,
                 risk_frac=min(max(TBI01_SL / E, MIN_RISK_FRAC), 0.95))
            entries += 1
            busy = y if y is not None else n
            if not stopped:
                break
            i = y + 2                                  # the re-entry: at once, at the first minute the desk can buy the contract again (01:12)


tbi01, tbi01_x = _place2("TBI-01")


# ── TCH-12 Trader Chitra: 1-minute scalp, price over / under the 50 EMA with RSI beyond 60 / 40, a print through the candle, stop its other end, 4 NIFTY points ──
META_TCH12 = dict(sid="TCH-12", name="1-minute scalp: price above the 50 EMA with RSI over 60 (below it with RSI under 40); a print through the candle's high (low) buys the call (put); stop the candle's other end; target 4 NIFTY points",
                  chan="Trader Chitra", video="cvnAoRFKFlY", tfs=(1,), limits="L3", origin="completed")

TCH12_TARGET = 4.0                      # "four to five points" on Nifty: the first value, NIFTY points (02:12, 03:35)


def _tch12_ffill(x):
    x = np.asarray(x, float).copy()
    for q in range(len(x)):
        if not np.isfinite(x[q]) and q:
            x[q] = x[q - 1]
    return x


def _tch12_ctx(ctx_, picks, days, di):
    day = days[di]
    prev = O.previous_session(days, di)
    n0 = 0
    parts = []
    if prev is not None:                               # the previous session's prints warm the 50 EMA and the RSI up (A)
        pv = _tch12_ffill(np.asarray(prev.spot, float))
        parts.append(pv)
        n0 = len(pv)
    parts.append(np.asarray(day.spot, float))
    sp = _tch12_ffill(np.concatenate(parts))           # a missing print keeps the one before it (A)
    e50 = I.ema(sp, 50)                                # the 50 EMA of the 1-minute closes (00:44; the default 9 changed to 50)
    rs = I.rsi(sp, 14)                                 # RSI 14, bands 60 / 40 (02:53; A: the platform default length)
    ist = _ist_min(day)
    pend = None                                        # (side, trigger, stop): the waiting signal candle
    trades, busy, last = 0, -1, None
    for i in range(1, len(day.t)):
        if int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        g = n0 + i
        s = float(day.spot[i])
        if pend is not None and np.isfinite(s):
            side, trig, stop = pend
            if side * (s - trig) > 0:                  # the first print above the green candle's high (below the red one's low) (01:39, 08:06)
                pend = None                            # one entry per signal candle (A)
                risk = side * (s - stop)               # the candle's other end (01:28, 07:55)
                if risk > 0 and i > busy and not (last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last):
                    i_out = _spot_exit(day, i, side, stop, s + side * TCH12_TARGET)   # the stop, or 4 points on the print (02:12; A); else the desk's 15:14
                    k = _atm_leg(ctx_, picks, "TCH-12", day, i, side, i_out, risk)   # the weekly ATM call / put (A)
                    if k is not None:
                        trades += 1
                        busy, last = (i_out if i_out is not None else len(day.t)), k
        if g < 50 or not np.isfinite([e50[g], rs[g], sp[g], sp[g - 1]]).all():
            continue
        op, cl = float(sp[g - 1]), float(sp[g])        # this minute's candle read as its body: open = the print before, close = this print (A: the plan's rule)
        if pend is not None and pend[0] * (cl - e50[g]) < 0:    # a candle closing on the other side of the 50 EMA ends the signal (A)
            pend = None
        if cl > e50[g] and rs[g] > 60 and cl > op:     # a green candle over the 50 EMA with RSI over 60 (01:28, 02:53, 05:13)
            pend = (1, max(op, cl), min(op, cl))       # a newer signal candle replaces the old one (A)
        elif cl < e50[g] and rs[g] < 40 and cl < op:   # a red candle under the 50 EMA with RSI under 40 (03:11, 07:49)
            pend = (-1, min(op, cl), max(op, cl))


tch12, tch12_x = _place2("TCH-12")


# ── THU-05 Trade Hunter: 15-minute trendline break (two touches, a good candle closing beyond it) with the 9 / 21 EMA and the 200 EMA side, entry the next print, stop the 1-minute swing, 1:2 then stop to cost and trail ──
META_THU05 = dict(sid="THU-05", name="15-minute trendline break (two touches, closing beyond it with a body) in the direction of 9/21 EMA and the 200 EMA side; entry the next print, stop the 1-minute swing, 1:2 then stop to cost and trail",
                  chan="Trade Hunter", video="hG_k6fRitl0", tfs=(1,), limits="L3", origin="moved+completed")


def _thu05_exit(day, i, side, s_in, stop0, R):
    """The first snapshot after i at which a print is at or through the stop (None: none yet). A print 2R in favour moves the
    stop to the entry (06:47 .. 07:36); from then on the stop = max(entry, best print - 1R) (put: mirrored), never back (A: the plan's
    trail on prints). Each print is tested against the stop set before it."""
    stop, best, on = float(stop0), float(s_in), False
    for m in range(i + 1, len(day.t)):
        s = float(day.spot[m])
        if not np.isfinite(s):
            continue
        if side * (s - stop) <= 0:
            return m
        best = max(best, s) if side > 0 else min(best, s)
        if not on and side * (s - s_in) >= 2 * R:
            on = True
            stop = max(stop, s_in) if side > 0 else min(stop, s_in)
        if on:
            lvl = best - side * R
            stop = max(stop, lvl) if side > 0 else min(stop, lvl)
    return None


def _thu05_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=6)                # NIFTY 15 minutes, his analysis chart (02:11); six earlier sessions warm the EMAs
    if int((b.off < 0).sum()) < 100:                   # the 200 EMA needs about 4 earlier sessions (A: all the desk keeps)
        return
    b1 = _series(days, di, 1, n_prev=0)                # his entry / stop chart, 1 minute (02:11, 06:20)
    c = np.asarray(b.c, float)
    o, h, l = (np.asarray(x, float) for x in (b.o, b.h, b.l))
    e9, e21, e200 = I.ema(c, 9), I.ema(c, 21), I.ema(c, 200)    # 9 / 21 EMA (02:11) and the 200 EMA (03:35)
    ist = _ist_min(day)
    bars = _closed_today(b)
    def bey(j, side):                                  # bar j closed beyond its trendline (03:00; A: the plan's fractal line)
        v = _trendline(b, j, side)
        return bool(np.isfinite(v)) and side * (float(c[j]) - v) > 0
    if not bars:
        return
    run_taken = {s_: bars[0][0] >= 1 and bey(bars[0][0] - 1, s_) for s_ in (1, -1)}    # already beyond the line at the open: not a new break
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        i = d + 1                                      # the first print after the close: the next candle's open (06:34)
        if i >= len(day.t) or int(ist[i]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        for side in (1, -1):
            inside = not bey(j, side)
            if inside:
                run_taken[side] = False                # a close back inside the line: the break failed (04:58), a new one is needed
            if inside or run_taken[side]:
                continue
            if side * (e9[j] - e21[j]) <= 0 or side * (c[j] - e200[j]) <= 0:    # 9 crossed through 21 the trade's way (02:48); the close on the right side of the 200 EMA (04:03)
                continue
            body, shadow = abs(c[j] - o[j]), (c[j] - l[j]) if side < 0 else (h[j] - c[j])
            if side * (c[j] - o[j]) <= 0 or shadow > body:      # a good candle: its body its way, the shadow no larger than the body (05:24; A)
                continue
            run_taken[side] = True                     # this stay beyond the line has had its signal (A)
            if i <= busy:                              # one position at a time (A)
                continue
            s = float(day.spot[i])
            if not np.isfinite(s):
                continue
            j1 = max(q for q in range(len(b1.c)) if int(b1.dec[q]) <= i and int(b1.dec[q]) >= 0)
            stop = _swing_stop(b1, j1, side, s)        # the previous swing point on the 1-minute chart (06:47; A)
            risk = side * (s - stop) if np.isfinite(stop) else 0.0
            if not risk > 0:
                continue
            if last is not None and i == busy + 1 and _key(day, _atm(day, i), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _thu05_exit(day, i, side, s, stop, risk)    # stop to cost at 1:2, then trailed; no fixed target (07:00)
            k = _atm_leg(ctx_, picks, "THU-05", day, i, side, i_out, risk)   # the current weekly ATM put / call (A)
            if k is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k
            break


thu05, thu05_x = _place2("THU-05")


# ── TRP-01 Trade Pro: triple EMA 200 / 50 / 20 pullback on NIFTY 15 minutes, a close above the 20 then back below it without closing beyond the 50 buys the put (call), stop the swing, 1:2 ──
META_TRP01 = dict(sid="TRP-01", name="Triple EMA 200/50/20 pullback on NIFTY 15 minutes: with 20 under 50 under 200 (or the reverse), a close above (below) the 20 then back through it without closing beyond the 50 buys the put (call); stop the swing; 1:2",
                  chan="Trade Pro", video="xkLo5L212ds", tfs=(1,), limits="L3", origin="moved+completed")


def _trp01_ctx(ctx_, picks, days, di):
    day = days[di]
    b = _series(days, di, 15, n_prev=8)                # NIFTY 15 minutes, the chart of all his test trades (03:43); up to eight earlier sessions (about 200 candles) warm the 200 EMA (A)
    if int((b.off < 0).sum()) < 100:
        return
    c = np.asarray(b.c, float)
    e20, e50, e200 = I.ema(c, 20), I.ema(c, 50), I.ema(c, 200)    # EMA 20, 50, 200 (00:08)
    ist = _ist_min(day)
    bars = _closed_today(b)
    trades, busy, last = 0, -1, None
    for n, (j, d) in enumerate(bars):
        if int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:    # entries to 15:00, 3 trades a day (A)
            break
        if d <= busy or j < 1:                         # one position at a time (A)
            continue
        for side in (-1, 1):
            # short (side -1): 20 < 50 < 200 (00:08); long (side +1): 20 > 50 > 200 (00:40)
            if not (side * (e20[j] - e50[j]) > 0 and side * (e50[j] - e200[j]) > 0):
                continue
            # this candle closes back through the 20 (short: below it) and the one before was the pullback close (00:51, 01:02)
            if not (side * (c[j] - e20[j]) > 0 and side * (c[j - 1] - e20[j - 1]) < 0):
                continue
            k = j - 1                                  # the pullback: the run of closes beyond the 20 just before this candle (00:51)
            ok = True
            while k >= 0 and side * (c[k] - e20[k]) < 0:
                if side * (c[k] - e50[k]) < 0:         # no close over the 50 (short) / under it (long) in that process (01:48); wicks are allowed
                    ok = False
                    break
                k -= 1
            if not ok:
                continue
            stop = _swing_stop(b, j, side, float(c[j]))    # the nearest swing high (low for a long) beyond the entry (01:10; A: the plan's swing)
            risk = side * (c[j] - stop) if np.isfinite(stop) else 0.0
            if not risk > 0:
                continue
            if last is not None and d == busy + 1 and _key(day, _atm(day, d), "C" if side > 0 else "P") == last:
                continue                               # the desk cannot buy back a contract in the minute its sale fills
            i_out = _spot_exit(day, d, side, stop, c[j] + 2 * side * risk)    # a print at the swing, or twice the risk (01:10, 03:48); else the desk's 15:14
            k_ = _atm_leg(ctx_, picks, "TRP-01", day, d, side, i_out, risk)   # the current weekly ATM put / call (A)
            if k_ is not None:
                trades += 1
                busy, last = (i_out if i_out is not None else len(day.t)), k_
            break


trp01, trp01_x = _place2("TRP-01")


# ── UKR-01 Ungal Krish: NIFTY expiry day, the 1:30 rally pair - strikes one OTM each side fixed at 13:15; when both premiums meet at 10-14 buy both (1 lot each); no stop; trail 5 points once +10 ──
META_UKR01 = dict(sid="UKR-01", name="Expiry-day 1:30 rally pair: strikes one OTM each side fixed at 13:15; when both premiums meet at 10-14 buy both (1 lot each); no stop; trail 5 points once +10",
                  chan="Ungal Krish", video="0WIxOuDfxIk", tfs=(1,), limits="L3", origin="completed")

UKR01_FIX, UKR01_FROM, UKR01_TO = T(13, 15), T(13, 30), T(14, 0)   # strikes fixed at 1:15 pm (12:08; A), entry from 1:30 (12:32), the rally is over by 2 o'clock (13:18; A)
UKR01_OTM, UKR01_LO, UKR01_HI = 1, 10.0, 14.0                      # one strike OTM (12:29); both premiums in 10-14 rupees is the 'meeting' (12:32, 13:18)
UKR01_ARM, UKR01_TRAIL = 10.0, 5.0                                 # once a leg is 10 points up, its stop is 5 points under its high (20:19)


def _ukr01_pair(ctx_, picks, sid, day, fix, t0, t1, otm, lo, hi):
    """The pair method of both UKR books: the strikes ATM +- otm strikes (the ATM = the nearest 50 to the print at `fix`), expiring contract,
    fixed at `fix`; at the first minute from t0 to t1 on which both asks are in [lo, hi] both legs are bought,
    one lot each, no stop; each leg alone: once its bid has been 10 points over its price paid, its stop is 5 points under its highest bid."""
    ist, n = _ist_min(day), len(day.t)
    i_fix, i0 = _idx(day, fix), _idx(day, t0)
    if not day.exp or day.exp[0] != day.date or i_fix < 0 or i0 < 0 or not np.isfinite(day.spot[i_fix]):   # NIFTY's expiry day only (07:03)
        return
    A = float(round(float(day.spot[i_fix]) / OPT_STEP) * OPT_STEP)
    kc, kp = _key(day, A + otm * OPT_STEP, "C"), _key(day, A - otm * OPT_STEP, "P")
    if kc is None or kp is None:
        return
    for i in range(i0, n):
        if int(ist[i]) >= t1:                          # no pair after the window (A)
            return
        ac, ap = ask(day, kc, i), ask(day, kp, i)
        if not (np.isfinite(ac) and np.isfinite(ap) and lo <= ac <= hi and lo <= ap <= hi):
            continue
        for k in (kc, kp):                             # both sides, one lot each (13:18)
            x = next((y for y in range(i + 1, n) if np.isfinite(ask(day, k, y)) and int(ist[y]) > int(ist[i])), None)
            if x is None:
                continue
            E = float(ask(day, k, x))
            top, y = E, None
            for q in range(x + 1, n):
                if int(ist[q]) >= T(15, 14):           # whatever is open goes at the desk's 15:14 (22:07; A)
                    break
                bq = float(bid(day, k, q))
                if not np.isfinite(bq):
                    continue
                if top - E >= UKR01_ARM and bq <= top - UKR01_TRAIL:   # no stop until +10; then 5 points under the highest bid, only upward (20:19)
                    y = q
                    break
                top = max(top, bq)
            _leg(ctx_, picks, sid, day, k, day.t[i], None if y is None else day.t[y], frac=1.0, risk_frac=1.0)   # no stop, the premium is the risk (17:49)
        return                                         # one-time entry (09:00)


def _ukr01_ctx(ctx_, picks, days, di):
    _ukr01_pair(ctx_, picks, "UKR-01", days[di], UKR01_FIX, UKR01_FROM, UKR01_TO, UKR01_OTM, UKR01_LO, UKR01_HI)


ukr01, ukr01_x = _place2("UKR-01")


# ── UKR-02 Ungal Krish: NIFTY expiry day, the 2:30 rally pair - strikes two OTM each side; when both premiums meet at 8-12 buy both (1 lot each); no stop; trail 5 points once +10 ──
META_UKR02 = dict(sid="UKR-02", name="Expiry-day 2:30 rally pair: one strike OTM each side; when both premiums meet at 8-12 buy both (1 lot each); no stop; trail 5 points once +10",
                  chan="Ungal Krish", video="0WIxOuDfxIk", tfs=(1,), limits="L3", origin="completed")

UKR02_FIX, UKR02_FROM, UKR02_TO = T(14, 30), T(14, 30), B2_LAST_ENTRY   # at 2:30 he looks and takes the two strikes (14:11); entries to 15:00 (A)
UKR02_OTM, UKR02_LO, UKR02_HI = 1, 8.0, 12.0                           # one strike OTM on each side, as at 1:15 (12:18, 14:11); both premiums in 8-12 rupees is the 'meeting' (14:28, 13:18)
UKR02_ARM, UKR02_TRAIL = 10.0, 5.0                                     # once a leg is 10 points up, its stop is 5 points under its high (20:19)


def _ukr02_ctx(ctx_, picks, days, di):
    day = days[di]
    ist, n = _ist_min(day), len(day.t)
    i_fix, i0 = _idx(day, UKR02_FIX), _idx(day, UKR02_FROM)
    if not day.exp or day.exp[0] != day.date or i_fix < 0 or i0 < 0 or not np.isfinite(day.spot[i_fix]):   # NIFTY's expiry day only (07:03)
        return
    A = float(round(float(day.spot[i_fix]) / OPT_STEP) * OPT_STEP)
    kc, kp = _key(day, A + UKR02_OTM * OPT_STEP, "C"), _key(day, A - UKR02_OTM * OPT_STEP, "P")
    if kc is None or kp is None:
        return
    for i in range(i0, n):
        if int(ist[i]) >= UKR02_TO:
            return
        ac, ap = ask(day, kc, i), ask(day, kp, i)
        if not (np.isfinite(ac) and np.isfinite(ap) and UKR02_LO <= ac <= UKR02_HI and UKR02_LO <= ap <= UKR02_HI):
            continue
        for k in (kc, kp):                             # both sides, one lot each (13:18)
            x = next((y for y in range(i + 1, n) if np.isfinite(ask(day, k, y)) and int(ist[y]) > int(ist[i])), None)
            if x is None:
                continue
            E = float(ask(day, k, x))
            top, y = E, None
            for q in range(x + 1, n):
                if int(ist[q]) >= T(15, 14):           # whatever is open goes at the desk's 15:14 (22:07; A)
                    break
                bq = float(bid(day, k, q))
                if not np.isfinite(bq):
                    continue
                if top - E >= UKR02_ARM and bq <= top - UKR02_TRAIL:   # no stop until +10; then 5 points under the highest bid, only upward (20:19)
                    y = q
                    break
                top = max(top, bq)
            _leg(ctx_, picks, "UKR-02", day, k, day.t[i], None if y is None else day.t[y], frac=1.0, risk_frac=1.0)   # no stop, the premium is the risk (17:49)
        return                                         # one-time entry (09:00)


ukr02, ukr02_x = _place2("UKR-02")


# ── VJI-02 V Investment (Jagriti): VWAP with the day's trend - with the trend up, a 15-minute close of the ATM call's premium above its own VWAP buys the call (trend down: the put's premium above its own VWAP buys the put); stop and trail the VWAP ──
META_VJI02 = dict(sid="VJI-02", name="VWAP with the day's trend (15 minutes, on the ATM option's own VWAP): with the hourly trend up, a 15-minute close of the call's premium above its VWAP buys the call (trend down: the put's premium above its own VWAP buys the put); stop and trail the VWAP",
                  chan="VJINVESTMENT", video="hSTFDHCFV0w", tfs=(1,), limits="L3", origin="moved+completed")

VJI02_WARM60 = 28                       # at least 28 earlier hourly candles (four sessions) before the day for the trend's EMA (A)


def _vji02_vwap(day, key):
    """The option's own session VWAP at every snapshot: cumulative (mid x minute volume) over cumulative volume from 09:15 (A: NIFTY has no volume, 00:46)."""
    m, mv = _mids(day, key), _minute_vol(day, key)
    num, den = np.cumsum(np.nan_to_num(m) * mv), np.cumsum(mv)
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(den > 0, num / den, np.nan)


def _vji02_ctx(ctx_, picks, days, di):
    day = days[di]
    hr = _series(days, di, 60, n_prev=6)               # the day-chart trend, read on NIFTY's hourly chart (A: the plan's daily-filter default)
    n60 = int((hr.off < 0).sum())
    ist, n = _ist_min(day), len(day.t)
    if n60 < VJI02_WARM60 or not n or not day.exp:
        return
    e = I.ema(np.asarray(hr.c, float), 50)             # "trend by eye" = NIFTY against its 50 EMA (A: the plan's default), on the hourly closes
    hours = _closed_today(hr)
    b15 = _bars(day.t, np.asarray(day.spot, float), 15)   # NIFTY's 15-minute candles only give the decision minutes (the option's own candles below)
    cache = {}
    trades, busy, last, jh, nh = 0, -1, None, n60 - 1, 0
    for dd in b15[4]:                                  # each 15-minute close (09:30 on), its snapshot
        d = int(dd)
        if d < 0 or int(ist[d]) >= B2_LAST_ENTRY or trades >= 3:   # entries to 15:00, 3 trades a day (A)
            break
        while nh < len(hours) and hours[nh][1] <= d:   # only hourly candles closed at this decision; before 10:15 the previous session's last one
            jh, nh = hours[nh][0], nh + 1
        if d <= busy or not np.isfinite(e[jh]):        # one position at a time (A)
            continue
        side = 1 if hr.c[jh] > e[jh] else -1 if hr.c[jh] < e[jh] else 0   # trend up: buys only (the call); down: sells only (the put) (05:39, 10:16)
        a = _atm(day, d)
        key = _key(day, a, "C" if side > 0 else "P") if side else None
        if key is None:
            continue
        got = cache.get(key)
        if got is None:                                # the option's own 15-minute candles and VWAP
            _o, _h, _l, c, dec, start, _v = _pbars(day, key, 15)
            got = cache[key] = (c, dec, _vji02_vwap(day, key))
        c, dec, vw = got
        js = [j for j in range(len(dec)) if int(dec[j]) == d]
        if not js:
            continue
        j = js[0]
        if not (np.isfinite(c[j]) and np.isfinite(vw[d])):
            continue
        prev_above = bool(j >= 1 and int(dec[j - 1]) >= 0 and np.isfinite(c[j - 1]) and c[j - 1] > vw[int(dec[j - 1])])
        if not (c[j] > vw[d] and not prev_above):      # a 15-minute close beyond the VWAP, the close before it was not (12:01; A: the crossing, not a state)
            continue
        if last is not None and d == busy + 1 and key == last:
            continue                                   # the desk cannot buy back a contract in the minute its sale fills
        ak = ask(day, key, d)
        if not np.isfinite(ak):
            continue
        m_ = _mids(day, key)                           # the VWAP is the stop, moving with it: once the price touches it and goes beyond, out (07:33, 08:41): a print under it
        i_out = next((q for q in range(d + 1, n) if np.isfinite(m_[q]) and np.isfinite(vw[q]) and m_[q] < vw[q]), None)
        _leg(ctx_, picks, "VJI-02", day, key, day.t[d], None if i_out is None else day.t[i_out], frac=0.5,
             risk_frac=min(max((ak - float(vw[d])) / ak, MIN_RISK_FRAC), 1.0))   # sized on the premium less its VWAP, never under 10% of the premium (A)
        trades += 1
        busy, last = (i_out if i_out is not None else n), key


vji02, vji02_x = _place2("VJI-02")


# ═══ the set's context functions and records (iv_opt.context_fns and iv_strategies read these) ══════════════════
CTX_FN = {
    "AAT-02": _aat02_ctx,
    "ANG-08": _ang08_ctx,
    "ARV-01": _arv01_ctx,
    "BJJ-15": _bjj15_ctx,
    "BJJ-16": _bjj16_ctx,
    "BKM-03": _bkm03_ctx,
    "E2C-06": _e2c06_ctx,
    "E2C-07": _e2c07_ctx,
    "HPL-07": _hpl07_ctx,
    "NGU-01": _ngu01_ctx,
    "NMN-04": _nmn04_ctx,
    "PCA-01": _pca01_ctx,
    "RUM-01": _rum01_ctx,
    "RUM-02": _rum02_ctx,
    "SIA-01": _sia01_ctx,
    "SIA-02": _sia02_ctx,
    "TBI-01": _tbi01_ctx,
    "TCH-12": _tch12_ctx,
    "THU-05": _thu05_ctx,
    "TRP-01": _trp01_ctx,
    "UKR-01": _ukr01_ctx,
    "UKR-02": _ukr02_ctx,
    "VJI-02": _vji02_ctx,
}
SET_META = [META_AAT02, META_ANG08, META_ARV01, META_BJJ15, META_BJJ16, META_BKM03, META_E2C06, META_E2C07,
            META_HPL07, META_NGU01, META_NMN04, META_PCA01, META_RUM01, META_RUM02, META_SIA01, META_SIA02,
            META_TBI01, META_TCH12, META_THU05, META_TRP01, META_UKR01, META_UKR02, META_VJI02]
SIDS = tuple(m["sid"] for m in SET_META)
