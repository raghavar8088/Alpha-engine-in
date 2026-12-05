"""YouTube 50 (gold), 4 Dec 2026: shared helpers of the strategy code (g50_*.py).

Market: XAUUSD as the desk books it, i.e. Delta Exchange India's XAUTUSD perpetual, 1-minute candles with Delta's own
traded volume, on the gold week (Sunday 17:00 to Friday 17:00 New York; the desk drops the weekend minutes). Bars never
cross gold's trading day (it rolls at 17:00 New York); daily bars are one bar per gold day.

Conventions are the 11-channel study's (yc_common): fn(m, B, p, cache) -> list of Signal from completed bars only; a
signal carries its bar's last row, so its order starts on the next row; a swing pivot of n bars is used only n bars
after it; a higher-timeframe bar is used only once complete (_last_done). Every function is deterministic and reads
nothing beyond its signal bar, which g50_checks.py tests by cutting the data at random minutes.

The helpers below are copied from the Gold Version 2 study (gv_gold.py, version v1) so this study imports none of its
modules: a later change there can never change a rule here.
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESEARCH = HERE.parent
for _p in (HERE, RESEARCH / "youtube_channels11_2026_11", RESEARCH / "youtube_top20_2026_11",
           RESEARCH / "booming_bulls_2026_11", RESEARCH / "crypto_playlist_2026_11"):
    if str(_p) not in sys.path:
        sys.path.insert(0, str(_p))

import numpy as np  # noqa: E402

import bb_markets as BM  # noqa: E402
import yc_ind as I  # noqa: E402
import yt_ind as YI  # noqa: E402
from yc_common import bear_engulf, body, bull_engulf, green, lw, red, rng, sig, uw, utc_bars  # noqa: E402,F401
from yc_engine import XExits  # noqa: E402,F401

TICK = 0.01                 # Delta XAUTUSD's price tick (US dollars)
PIP = 0.10                  # a gold pip (US dollars); 10 pips = $1
CATASTROPHE = 0.02          # a far guard stop (2% of price) for rules whose video gives no hard stop
T = lambda h, mi: h * 60 + mi  # noqa: E731  (New York minute of the day)


def _fin(*xs) -> bool:
    return all(np.isfinite(x) for x in xs)


def _cached(cache, key, fn):
    if key not in cache:
        cache[key] = fn()
    return cache[key]


def _last_done(big, small, j):
    """Index of the last `big` bar completed by the close of `small` bar j (-1 if none)."""
    return int(np.searchsorted(big.i1, small.i1[j], "right")) - 1


def _daily(m, cache):
    """One bar per gold trading day (the day rolls at 17:00 New York); a day's bar is known after its last row."""
    def calc():
        d0 = np.asarray(m.d0, np.int64)
        d1 = np.asarray(m.d1, np.int64)
        n = len(d0)
        o = np.asarray(m.o, float)[d0]
        h = np.maximum.reduceat(np.asarray(m.h, float), d0)
        l = np.minimum.reduceat(np.asarray(m.l, float), d0)
        c = np.asarray(m.c, float)[d1 - 1]
        t0 = np.asarray(m.t, np.int64)[d0]
        ist0, ny0 = BM._clocks(t0)
        idx = np.arange(n, dtype=np.int64)
        return BM.Bars(1440, idx, d0, d1 - 1, t0, o, h, l, c, ist0, ny0, idx, idx + 1)
    return _cached(cache, ("g50_daily",), calc)


def _ny(b, j) -> int:
    """New York minute of the day at which bar j starts."""
    return int(b.ny0[j])


def _in(b, j, lo: int, hi: int) -> bool:
    """Bar j starts inside [lo, hi) New York minutes (windows that do not cross midnight)."""
    return lo <= _ny(b, j) < hi


def _ny_end(b, j) -> int:
    """New York minute at which bar j ends (its start plus its length)."""
    return (_ny(b, j) + int(b.tf)) % 1440


def _day_bars(b, d):
    return range(int(b.b0[d]), int(b.b1[d]))


def _week_key(m, d) -> int:
    """Monday-based week number of gold day d (by the day's date)."""
    days = int(m.date[d].astype("datetime64[D]").astype(np.int64))
    return (days + 3) // 7


def _prior_week_hl(m, D, d):
    """(high, low) of the last complete gold week before day d's week, NaN if none."""
    wk = _week_key(m, d)
    hs, ls = [], []
    e = d - 1
    while e >= 0 and _week_key(m, e) == wk:
        e -= 1
    if e < 0:
        return np.nan, np.nan
    wk0 = _week_key(m, e)
    while e >= 0 and _week_key(m, e) == wk0:
        hs.append(D.h[e])
        ls.append(D.l[e])
        e -= 1
    return float(max(hs)), float(min(ls))


def _pivots(b, n=2):
    """Per bar: (last confirmed pivot high value, its bar, last confirmed pivot low value, its bar, previous pivot high,
    previous pivot low), each known n bars after its pivot (yc_ind.pivots_known)."""
    ph, pl = YI.fractals(b, n)
    return I.pivots_known(b, ph, pl, n)


def _profile(m, a: int, z: int, width: float):
    """Volume profile of minute rows [a, z): each minute's volume spread evenly over the price bins its range covers
    (bins of `width` dollars). Returns (poc, vah, val) with a 70% value area grown from the point of control, the side
    with the larger next bin first; NaNs when there are no rows."""
    if z <= a:
        return np.nan, np.nan, np.nan
    lo = np.asarray(m.l[a:z], float)
    hi = np.asarray(m.h[a:z], float)
    v = np.asarray(m.vol[a:z], float)
    v = np.where(np.isfinite(v) & (v > 0), v, 1.0)
    base = np.floor(lo.min() / width) * width
    i0 = np.floor((lo - base) / width + 1e-9).astype(np.int64)
    i1 = np.floor((hi - base) / width + 1e-9).astype(np.int64)
    nb = int(i1.max()) + 1
    vol = np.zeros(nb)
    span = i1 - i0 + 1
    share = v / span
    for k in range(int(span.max())):
        sel = span > k
        np.add.at(vol, i0[sel] + k, share[sel])
    poc = int(np.argmax(vol))
    total = vol.sum()
    lo_i = hi_i = poc
    acc = vol[poc]
    while acc < 0.70 * total and (lo_i > 0 or hi_i < nb - 1):
        up = vol[hi_i + 1] if hi_i < nb - 1 else -1.0
        dn = vol[lo_i - 1] if lo_i > 0 else -1.0
        if up >= dn:
            hi_i += 1
            acc += vol[hi_i]
        else:
            lo_i -= 1
            acc += vol[lo_i]
    mid = lambda i: base + (i + 0.5) * width  # noqa: E731
    return float(mid(poc)), float(base + (hi_i + 1) * width), float(base + lo_i * width)


def _rows_between(m, d, lo_min: int, hi_min: int, evening: bool = False):
    """Minute rows [a, z) of gold day d whose New York clock is inside [lo_min, hi_min); evening=True takes the rows
    from lo_min to midnight plus those from midnight to hi_min (the overnight session, which starts the gold day)."""
    a, z = int(m.d0[d]), int(m.d1[d])
    ny = np.asarray(m.ny[a:z], np.int64)
    sel = ((ny >= lo_min) | (ny < hi_min)) if evening else ((ny >= lo_min) & (ny < hi_min))
    idx = np.flatnonzero(sel)
    if not len(idx):
        return None
    return a + int(idx[0]), a + int(idx[-1]) + 1


def _sweep_tail_short(b, j, level, look):
    """Highest high of bars j-look..j (the tail of a break above `level`) if one of them traded above it."""
    j0 = max(int(b.b0[b.day[j]]), j - look)
    hh = float(np.max(b.h[j0:j + 1]))
    return hh if hh > level else np.nan


def _sweep_tail_long(b, j, level, look):
    j0 = max(int(b.b0[b.day[j]]), j - look)
    ll = float(np.min(b.l[j0:j + 1]))
    return ll if ll < level else np.nan


def _tgt(side, entry_ref, stop, level, min_r, default_r):
    """A structural target `level` if it is at least min_r R beyond the reference entry, else default_r R."""
    risk = (entry_ref - stop) * side
    if not risk > 0:
        return None
    if np.isfinite(level) and (level - entry_ref) * side >= min_r * risk:
        return float(level)
    return float(entry_ref + side * default_r * risk)


def _vwap_sums(m, cache):
    """Running sums of typical price x volume and of volume over the minute rows (Delta volume; 1 where missing)."""
    def calc():
        tp = (np.asarray(m.h, float) + np.asarray(m.l, float) + np.asarray(m.c, float)) / 3
        v = np.asarray(m.vol, float)
        v = np.where(np.isfinite(v) & (v > 0), v, 1.0)
        return np.r_[0.0, np.cumsum(tp * v)], np.r_[0.0, np.cumsum(v)]
    return _cached(cache, ("g50_vwap_sums",), calc)


def _atr(b, cache, key, n=14):
    return _cached(cache, ("g50_atr", key, n), lambda: I.atr(b, n))


def _swings(b, cache, key, n=2):
    """(hi_val, hi_idx, lo_val, lo_idx, prev_hi_val, prev_lo_val) per bar: the last pivot high / low of n bars each side
    confirmed by that bar (yc_ind.pivots_known: a pivot is known n bars after it)."""
    def calc():
        ph, pl = YI.fractals(b, n)
        return I.pivots_known(b, ph, pl, n)
    return _cached(cache, ("g50_swings", key, n), calc)


def _pivot_lists(b, cache, key, n=2):
    """Every confirmed pivot as (confirming bar index, value), highs and lows, in order."""
    def calc():
        ph, pl = YI.fractals(b, n)
        hs = [(i + n, float(b.h[i])) for i in np.flatnonzero(ph)]
        ls = [(i + n, float(b.l[i])) for i in np.flatnonzero(pl)]
        return hs, ls
    return _cached(cache, ("g50_pivlists", key, n), calc)


def _nearest_beyond(points, known_by: int, ref: float, side: int, min_dist: float, lookback: int = 10 ** 9):
    """The nearest pivot value beyond `ref` in the trade's direction (side +1: above, -1: below) that is at least
    min_dist away, among pivots confirmed by bar known_by (and within `lookback` bars of it); NaN if none."""
    best = np.nan
    for k, v in points:
        if k > known_by:
            break
        if k < known_by - lookback:
            continue
        d = (v - ref) * side
        if d >= min_dist and (not np.isfinite(best) or (v - best) * side < 0):
            best = v
    return best


def _same(b, j, k) -> bool:
    return bool(b.day[j] == b.day[k])


def _line_at(i1, v1, i2, v2, j):
    return v1 + (v2 - v1) * (j - i1) / (i2 - i1)


def _day_profile(m, d, cache):
    def calc():
        a, z = int(m.d0[d]), int(m.d1[d])
        return _profile(m, a, z, PAV01_BIN)
    return _cached(cache, ("g50_dayprof", d), calc)


def _rows_ny(m, d, lo_min: int, hi_min: int):
    """Minute rows of gold day d whose New York clock is in [lo_min, hi_min), with a window crossing midnight allowed
    (lo_min > hi_min); None when there are none."""
    a, z = int(m.d0[d]), int(m.d1[d])
    ny = np.asarray(m.ny[a:z], np.int64)
    sel = ((ny >= lo_min) | (ny < hi_min)) if lo_min > hi_min else ((ny >= lo_min) & (ny < hi_min))
    idx = np.flatnonzero(sel)
    return (a + idx) if len(idx) else None


def _bb(b, cache, key, n=20, k=2.0):
    def calc():
        mid = I.sma(b.c, n)
        sd = np.full(len(b.c), np.nan)
        for i in range(n - 1, len(b.c)):
            sd[i] = float(np.std(b.c[i - n + 1:i + 1]))
        return mid, mid + k * sd, mid - k * sd
    return _cached(cache, ("g50_bb", key, n, k), calc)


def _mfi(m, b, n=14):
    """Money flow index of the bars, each bar's volume the sum of its minute rows' (Delta) volume."""
    vol = np.asarray(m.vol, float)
    vol = np.where(np.isfinite(vol) & (vol > 0), vol, 0.0)
    v = np.add.reduceat(vol, np.asarray(b.i0, np.int64))
    v = np.where(v > 0, v, 1.0)
    tp = (b.h + b.l + b.c) / 3.0
    flow = tp * v
    out = np.full(len(b.c), np.nan)
    for i in range(n, len(b.c)):
        up = sum(flow[x] for x in range(i - n + 1, i + 1) if tp[x] > tp[x - 1])
        dn = sum(flow[x] for x in range(i - n + 1, i + 1) if tp[x] < tp[x - 1])
        out[i] = 100.0 if dn == 0 else 100.0 - 100.0 / (1.0 + up / dn)
    return out


def _kama(x, n=10, fast=2, slow=30):
    out = np.full(len(x), np.nan)
    fsc, ssc = 2.0 / (fast + 1), 2.0 / (slow + 1)
    for i in range(n, len(x)):
        if not np.isfinite(out[i - 1]):
            out[i - 1] = x[i - 1]
        change = abs(x[i] - x[i - n])
        vol = float(np.sum(np.abs(np.diff(x[i - n:i + 1]))))
        er = change / vol if vol > 0 else 0.0
        sc = (er * (fsc - ssc) + ssc) ** 2
        out[i] = out[i - 1] + sc * (x[i] - out[i - 1])
    return out


def _wr(b, n):
    """Williams %R (n): -100 x (highest high - close) / (highest high - lowest low); 0 at the top, -100 at the bottom."""
    hh, ll = I.highest(b.h, n), I.lowest(b.l, n)
    with np.errstate(invalid="ignore", divide="ignore"):
        r = np.where(hh > ll, -100.0 * (hh - b.c) / (hh - ll), -50.0)
    return np.where(np.isfinite(hh) & np.isfinite(ll), r, np.nan)


def _cci(b, n=20):
    """Commodity Channel Index (n) of the typical price, as TradingView: (tp - SMA) / (0.015 x mean absolute deviation)."""
    tp = (b.h + b.l + b.c) / 3
    out = np.full(len(tp), np.nan)
    if len(tp) < n:
        return out
    w = np.lib.stride_tricks.sliding_window_view(tp, n)
    mu = w.mean(axis=1)
    md = np.abs(w - mu[:, None]).mean(axis=1)
    with np.errstate(invalid="ignore", divide="ignore"):
        v = (tp[n - 1:] - mu) / (0.015 * md)
    out[n - 1:] = np.where(md > 0, v, 0.0)
    return out


def _day_vwap(m, b, cache, tf):
    """The session VWAP (from the gold day's first row, 17:00 New York) at the close of each bar."""
    def calc():
        S, V = _vwap_sums(m, cache)
        i1 = np.asarray(b.i1, np.int64)
        d0 = np.asarray(m.d0, np.int64)[np.asarray(b.day, np.int64)]
        with np.errstate(invalid="ignore", divide="ignore"):
            return (S[i1 + 1] - S[d0]) / (V[i1 + 1] - V[d0])
    return _cached(cache, ("g50_dvwap", tf), calc)


def _tv_pivots(H, L, C):
    """TradingView's Traditional daily pivots P, R1-R4 and S1-S4 from the previous day's high, low and close."""
    P = (H + L + C) / 3
    R = [2 * P - L, P + (H - L), H + 2 * (P - L), P * 3 + (H - 3 * L)]
    S = [2 * P - H, P - (H - L), L - 2 * (H - P), P * 3 - (3 * H - L)]
    return [P] + R + S


def _leg_gap(b, piv, ext_i, j, side, a0):
    """The last fair value gap of the leg that made the extreme at bar ext_i (a low for side +1, a high for -1): the leg
    runs from the last pivot high (low) before the extreme, as known by bar j. (gap low, gap high, its third candle)."""
    top = next((q for q in range(ext_i - 1, a0 - 1, -1) if piv[q] and q + 2 <= j), None)
    if top is None:
        return None
    for k in range(ext_i, top + 1, -1):
        if k - 2 < top:
            break
        if side > 0 and b.h[k] < b.l[k - 2]:              # a bearish gap of the falling leg
            return float(b.h[k]), float(b.l[k - 2]), k
        if side < 0 and b.l[k] > b.h[k - 2]:              # a bullish gap of the rising leg
            return float(b.h[k - 2]), float(b.l[k]), k
    return None


def _first_tf_bar(b, big, q):
    """Index of the first bar of `b` inside the `big` bar q."""
    return int(np.searchsorted(b.i1, int(big.i0[q]), "left"))
