"""Gold Version 2 (the owner's 100-channel gold list of 29 Nov 2026): the strategies read from the channels' videos,
written as code (gv_spec.py holds every rule with its tag, quote and video time; the 'A' rules there are the choices this
code makes where a video leaves a gap).

Market: XAUUSD as the desk books it, i.e. Delta Exchange India's XAUTUSD perpetual, 1-minute candles with Delta's own
traded volume, on the gold week (Sunday 17:00 to Friday 17:00 New York; the desk drops the weekend minutes). Bars never
cross gold's trading day (it rolls at 17:00 New York); daily bars are one bar per gold day.

Conventions are the 11-channel study's (yc_common): fn(m, B, p, cache) -> list of Signal from completed bars only; a
signal carries its bar's last row, so its order starts on the next row; a swing pivot of n bars is used only n bars
after it; a higher-timeframe bar is used only once complete (_last_done). Every function is deterministic and reads
nothing beyond its signal bar, which gv_checks.py tests by cutting the data at random minutes.

The shared helpers below are copied from the gold channels 21-40 study (zg_gold.py, version v1) so this study imports
none of its modules: a later change there can never change a Version 2 rule.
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
from yc_common import ctx, sig  # noqa: E402
from yc_engine import XExits  # noqa: E402


# small helpers (from zg_gold.py, which took them from the channel-shortlist study's ze_more2 / ze_more4)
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
    return _cached(cache, ("gv_daily",), calc)

TICK = 0.01                 # Delta XAUTUSD's price tick (US dollars)
CATASTROPHE = 0.02          # a far guard stop (2% of price) for rules whose video gives no stop
ALL_IN = 0.01               # risk unit of a position the size of the account, as a fraction of the price (1% risk)


# ── shared helpers ──────────────────────────────────────────────────────────────────────────────────────────────────

def _ny(b, j) -> int:
    """New York minute of the day at which bar j starts."""
    return int(b.ny0[j])


def _in(b, j, lo: int, hi: int) -> bool:
    """Bar j starts inside [lo, hi) New York minutes (windows that do not cross midnight)."""
    return lo <= _ny(b, j) < hi


def _ny_end(b, j) -> int:
    """New York minute at which bar j ends (its start plus its length)."""
    return (_ny(b, j) + int(b.tf)) % 1440


T = lambda h, mi: h * 60 + mi  # noqa: E731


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
    return _cached(cache, ("gv_vwap_sums",), calc)


# ── Version 2 helpers ──────────────────────────────────────────────────────────────────────────────────────────────────

def _atr(b, cache, key, n=14):
    return _cached(cache, ("gv_atr", key, n), lambda: I.atr(b, n))


def _swings(b, cache, key, n=2):
    """(hi_val, hi_idx, lo_val, lo_idx, prev_hi_val, prev_lo_val) per bar: the last pivot high / low of n bars each side
    confirmed by that bar (yc_ind.pivots_known: a pivot is known n bars after it)."""
    def calc():
        ph, pl = YI.fractals(b, n)
        return I.pivots_known(b, ph, pl, n)
    return _cached(cache, ("gv_swings", key, n), calc)


def _pivot_lists(b, cache, key, n=2):
    """Every confirmed pivot as (confirming bar index, value), highs and lows, in order."""
    def calc():
        ph, pl = YI.fractals(b, n)
        hs = [(i + n, float(b.h[i])) for i in np.flatnonzero(ph)]
        ls = [(i + n, float(b.l[i])) for i in np.flatnonzero(pl)]
        return hs, ls
    return _cached(cache, ("gv_pivlists", key, n), calc)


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


# ═══ TNU-01  Trading Nut (Daniel Holmes): a 15-minute close through a clean level, the next candle retests it and
#     leaves a wick, a stop order at the break of that candle; stop beyond its wick; out at 0.8R ══════════════════════

TNU01_CLEAN = 12            # bars to the left of the level that must be free of other tests (his "clean traffic")
TNU01_NEAR = 0.25           # a test: a low (high) within 0.25 ATR of the level


def tnu01(m, B, p, cache):
    b = B[15]
    hv, hi, lv, li, _, _ = _swings(b, cache, 15)
    atr = _atr(b, cache, 15)
    out, used = [], set()
    for j in range(TNU01_CLEAN + 4, len(b.c) - 1):
        k = j - 1                                              # the breakout candle; j = the retest candle
        if not (_same(b, j, k) and _same(b, j, j + 1) and _in(b, j, T(2, 0), T(15, 0))):
            continue
        a = atr[k]
        if not (np.isfinite(a) and a > 0):
            continue
        for side, val, idx in ((-1, lv[k - 1], li[k - 1]), (1, hv[k - 1], hi[k - 1])):
            q = int(idx)
            if q < TNU01_CLEAN or not np.isfinite(val) or (side, q) in used:
                continue
            L = float(val)
            left = range(q - TNU01_CLEAN, q)
            if side < 0:
                clean = not any(b.l[i] <= L + TNU01_NEAR * a for i in left)
                intact = bool(np.all(b.c[q + 1:k] >= L)) if k > q + 1 else True
                broke = b.c[k] < L
                retest = b.h[j] >= b.c[k] + 0.5 * (L - b.c[k]) and b.c[j] < L and b.h[j] > max(b.o[j], b.c[j])
            else:
                clean = not any(b.h[i] >= L - TNU01_NEAR * a for i in left)
                intact = bool(np.all(b.c[q + 1:k] <= L)) if k > q + 1 else True
                broke = b.c[k] > L
                retest = b.l[j] <= b.c[k] - 0.5 * (b.c[k] - L) and b.c[j] > L and b.l[j] < min(b.o[j], b.c[j])
            if not (clean and intact and broke):
                continue
            used.add((side, q))                                  # one try per level: the first close through it
            if not retest:
                continue
            trig = float(b.l[j]) - TICK if side < 0 else float(b.h[j]) + TICK
            stop = float(b.h[j]) + TICK if side < 0 else float(b.l[j]) - TICK
            out.append(sig(b, j, side, stop, "TNU01_BREAK_RETEST_" + ("SHORT" if side < 0 else "LONG"),
                           entry_stop=trig, expire_k=int(b.i1[j + 1])))
    return sorted(out, key=lambda s: (s.k, s.side))


def tnu01_x(m, B, p, cache):
    return XExits(target_r=0.8)


# ═══ TNU-02  Trading Nut (Joe Trades): the recent 15-minute range; a close outside it trades the breakout, a sweep
#     beyond an edge that closes back inside trades the rejection; target the next two-candle liquidity point ══════════

TNU02_WIN = 16              # the recent range: the 16 bars (4 hours) before the signal bar
TNU02_TOUCH = 0.2           # an edge 'acts' when at least two bars reach within 0.2 ATR of it
TNU02_MAXW = 4.0            # ranges wider than 4 ATR are not traded (a stop beyond the range would be too far)


def _liq_points(b, cache):
    """His liquidity points: a bullish then a bearish candle -> the higher high of the two is a liquidity high; a
    bearish then a bullish candle -> the lower low is a liquidity low; each known when its second candle closes."""
    def calc():
        hs, ls = [], []
        for k in range(1, len(b.c)):
            up0, dn0 = b.c[k - 1] > b.o[k - 1], b.c[k - 1] < b.o[k - 1]
            up1, dn1 = b.c[k] > b.o[k], b.c[k] < b.o[k]
            if up0 and dn1:
                hs.append((k, float(max(b.h[k - 1], b.h[k]))))
            if dn0 and up1:
                ls.append((k, float(min(b.l[k - 1], b.l[k]))))
        return hs, ls
    return _cached(cache, ("gv_liq", int(b.tf)), calc)


def tnu02(m, B, p, cache):
    b = B[15]
    atr = _atr(b, cache, 15)
    lh, ll = _liq_points(b, cache)
    out = []
    for j in range(TNU02_WIN + 2, len(b.c)):
        if not _in(b, j, T(2, 0), T(15, 0)):
            continue
        j0 = j - TNU02_WIN
        if not _same(b, j0, j):
            continue
        a = atr[j - 1]
        if not (np.isfinite(a) and a > 0):
            continue
        R, S = float(np.max(b.h[j0:j])), float(np.min(b.l[j0:j]))
        if not (R - S > 0 and R - S <= TNU02_MAXW * a):
            continue
        if np.sum(b.h[j0:j] >= R - TNU02_TOUCH * a) < 2 or np.sum(b.l[j0:j] <= S + TNU02_TOUCH * a) < 2:
            continue
        c, o, h, l = float(b.c[j]), float(b.o[j]), float(b.h[j]), float(b.l[j])
        pad = 0.1 * (R - S)
        cand = []
        if c > R:                                                # breakout up: stop a little below the range
            cand.append((1, S - pad, "TNU02_BREAKOUT_LONG"))
        elif c < S:
            cand.append((-1, R + pad, "TNU02_BREAKOUT_SHORT"))
        elif h > R and c < R and c < o:                          # took the liquidity above, closed back inside, bearish
            cand.append((-1, h + TICK, "TNU02_REJECTION_SHORT"))
        elif l < S and c > S and c > o:
            cand.append((1, l - TICK, "TNU02_REJECTION_LONG"))
        for side, stop, setup in cand:
            risk = (c - stop) * side
            if not risk > 0:
                continue
            lv = _nearest_beyond(lh if side > 0 else ll, j - 1, c, side, 1.0 * risk, lookback=4 * 96)
            tp = float(lv) if np.isfinite(lv) else c + side * 2.0 * risk
            out.append(sig(b, j, side, stop, setup, target_px=tp))
    return out


def tnu02_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ VAS-01  VasilyTrader: a daily key level is tested, a 30-minute horizontal range forms on it, a close through the
#     range's far edge; a limit on the retest of that edge, stop beyond the range, target the closest 4-hour structure,
#     taken only at 1.2R or more ══════════════════════════════════════════════════════════════════════════════════════

VAS01_RANGE = 6             # the range: the 6 completed 30-minute bars (3 hours) before the breakout bar
VAS01_MAXH = 1.5            # its height at most 1.5 ATR(14) of 30-minute bars (a 'consolidation')
VAS01_NEAR = 0.0015         # the key level lies within 0.15% of the range
VAS01_RR = 1.2              # his minimum reward to risk
VAS01_WAIT = 4              # the retest limit waits 4 bars (2 hours)


def vas01(m, B, p, cache):
    b, b4 = B[30], B[240]
    D = _daily(m, cache)
    dph, dpl = YI.fractals(D, 2)
    keys = sorted([(i + 2, float(D.h[i])) for i in np.flatnonzero(dph)] + [(i + 2, float(D.l[i])) for i in np.flatnonzero(dpl)])
    h4, l4 = _pivot_lists(b4, cache, 240)
    atr = _atr(b, cache, 30)
    out, last_d = [], -1
    for j in range(VAS01_RANGE + 1, len(b.c) - 1):
        d = int(b.day[j])
        if d == last_d or not _in(b, j, T(2, 0), T(14, 0)):
            continue
        j0 = j - VAS01_RANGE
        if not (_same(b, j0, j) and np.isfinite(atr[j - 1]) and atr[j - 1] > 0):
            continue
        R, S = float(np.max(b.h[j0:j])), float(np.min(b.l[j0:j]))
        if R - S > VAS01_MAXH * atr[j - 1]:
            continue
        lv = [v for k, v in keys if k < d and S * (1 - VAS01_NEAR) <= v <= R * (1 + VAS01_NEAR)]   # confirmed by a closed day
        if not lv:
            continue
        mid = 0.5 * (R + S)
        c = float(b.c[j])
        side = 0
        if c > R and b.c[j - 1] <= R and any(v <= mid for v in lv):      # from a key support: the bullish break
            side, entry, stop = 1, R, S - TICK
        elif c < S and b.c[j - 1] >= S and any(v >= mid for v in lv):    # from a key resistance: the bearish break
            side, entry, stop = -1, S, R + TICK
        if side == 0:
            continue
        k4 = _last_done(b4, b, j)
        tgt = _nearest_beyond(h4 if side > 0 else l4, k4, entry, side, 1e-9)
        risk = (entry - stop) * side
        if not (np.isfinite(tgt) and risk > 0 and (tgt - entry) * side >= VAS01_RR * risk):
            continue
        last = min(j + VAS01_WAIT, int(b.b1[d]) - 1)
        out.append(sig(b, j, side, stop, "VAS01_RANGE_BREAK_RETEST_" + ("LONG" if side > 0 else "SHORT"),
                       entry_limit=float(entry), expire_k=int(b.i1[last]), target_px=float(tgt)))
        last_d = d
    return out


def vas01_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ VAS-02  VasilyTrader: break of structure in a bullish trend (1 hour): a close above the last higher high buys,
#     stop below the last higher low, target 1R (his scoring rule); long only, as taught ═════════════════════════════

def vas02(m, B, p, cache):
    b = B[60]
    hv, hi, lv, li, phv, plv = _swings(b, cache, 60)
    atr = _atr(b, cache, 60)
    out, used = [], set()
    for j in range(10, len(b.c)):
        if not _in(b, j, T(2, 0), T(15, 0)):
            continue
        H, Lw, pH, pL = hv[j - 1], lv[j - 1], phv[j - 1], plv[j - 1]
        if not _fin(H, Lw, pH, pL, atr[j - 1]) or int(hi[j - 1]) in used:
            continue
        if not (H > pH and Lw > pL):                       # higher high and higher low: a bullish trend
            continue
        if b.c[j] > H and b.c[j - 1] <= H:
            stop = float(Lw) - TICK
            risk = float(b.c[j]) - stop
            if 0 < risk <= 4 * atr[j - 1]:
                out.append(sig(b, j, 1, stop, "VAS02_BOS_LONG"))
                used.add(int(hi[j - 1]))
    return out


def vas02_x(m, B, p, cache):
    return XExits(target_r=1.0)


# ═══ VAS-03  VasilyTrader: a 4-hour liquidity grab - a sweep below a key low that closes back above it, then a bullish
#     change of character (a close above the minor high before the sweep); a buy limit on the retest of that high,
#     stop below the sweep's low, target the closest 4-hour supply (mirror for the buy-side grab); swing ═════════════

VAS03_BACK = 2              # the sweep must close back beyond the level within 2 bars
VAS03_CHOCH = 6             # the change of character must come within 6 bars of the sweep
VAS03_WAIT = 6              # the retest limit waits 6 bars (a day)


def vas03(m, B, p, cache):
    b = B[240]
    hv, hi, lv, li, _, _ = _swings(b, cache, 240)
    h4, l4 = _pivot_lists(b, cache, 240)
    out, used = [], set()
    N = len(b.c)
    for j in range(8, N):
        for side in (1, -1):
            val, idx = (lv[j - 1], li[j - 1]) if side > 0 else (hv[j - 1], hi[j - 1])
            q = int(idx)
            if q < 3 or not np.isfinite(val) or (side, q) in used:
                continue
            L = float(val)
            swept = (b.l[j] < L) if side > 0 else (b.h[j] > L)
            if not swept:
                continue
            used.add((side, q))
            back = next((k for k in range(j, min(j + VAS03_BACK, N)) if (b.c[k] > L if side > 0 else b.c[k] < L)), None)
            if back is None:
                continue
            ext = float(np.min(b.l[j:back + 1])) if side > 0 else float(np.max(b.h[j:back + 1]))
            minor = float(np.max(b.h[j - 3:j])) if side > 0 else float(np.min(b.l[j - 3:j]))
            for k in range(back, min(j + VAS03_CHOCH, N)):
                if (b.c[k] > minor) if side > 0 else (b.c[k] < minor):
                    stop = ext - TICK if side > 0 else ext + TICK
                    tgt = _nearest_beyond(h4 if side > 0 else l4, k, minor, side, 1e-9)
                    risk = (minor - stop) * side
                    if np.isfinite(tgt) and risk > 0 and (tgt - minor) * side >= 1.0 * risk and k + 1 < N:
                        out.append(sig(b, k, side, stop, "VAS03_LIQUIDITY_GRAB_" + ("LONG" if side > 0 else "SHORT"),
                                       entry_limit=minor, expire_k=int(b.i1[min(k + VAS03_WAIT, N - 1)]), target_px=float(tgt)))
                    break
                if (b.l[k] < ext) if side > 0 else (b.h[k] > ext):
                    break                                   # a new extreme before the change of character: no grab
    return sorted(out, key=lambda s: (s.k, s.side))


def vas03_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ TWP-01  Trade with Pat: 1-minute ORB - the first 5-minute candle at 9:30 New York is the range; a 1-minute close
#     outside it on the EMA 100 side with a displacement of 70% of the range; a pullback into the move's fair value gap
#     or demand candle and an engulfing candle there; stop below the demand, 2R ══════════════════════════════════════

TWP01_DISP = 0.7            # the breakout must travel 70% of the range beyond it (his Fibonacci -0.7)
TWP01_LAST = T(11, 30)      # no new entry after 11:30 New York


def twp01(m, B, p, cache):
    b = B[1]
    ema = _cached(cache, ("gv_ema", 1, 100), lambda: I.ema(b.c, 100))
    out = []
    for d in range(m.n_days):
        js = list(_day_bars(b, d))
        rng_rows = [j for j in js if T(9, 30) <= _ny(b, j) < T(9, 35)]
        if len(rng_rows) < 4:
            continue
        RH, RL = float(np.max(b.h[rng_rows])), float(np.min(b.l[rng_rows]))
        H = RH - RL
        if not H > 0:
            continue
        after = [j for j in js if T(9, 35) <= _ny(b, j) < TWP01_LAST]
        side, brk, zone = 0, None, None
        for j in after:
            if side == 0:
                if b.c[j] > RH and b.c[j] > ema[j]:
                    side, brk = 1, j
                elif b.c[j] < RL and b.c[j] < ema[j]:
                    side, brk = -1, j
                continue
            if zone is None:
                ext = float(np.max(b.h[brk:j + 1])) if side > 0 else float(np.min(b.l[brk:j + 1]))
                if (ext - RH if side > 0 else RL - ext) < TWP01_DISP * H:
                    if (b.c[j] < RL) if side > 0 else (b.c[j] > RH):
                        side, brk = 0, None                    # back through the other side: no displacement
                    continue
                # the displacement leg (break to here): its last opposite candle is the demand (supply) candle, and its
                # last fair value gap the other level; the zone spans both
                legs = range(max(js[0], brk - 5), j + 1)
                opp = [k for k in legs if (b.c[k] < b.o[k] if side > 0 else b.c[k] > b.o[k]) and k <= brk]
                dem = opp[-1] if opp else brk - 1
                lo, hi = (float(b.l[dem]), float(max(b.o[dem], b.c[dem]))) if side > 0 else (float(min(b.o[dem], b.c[dem])), float(b.h[dem]))
                for k in range(brk + 1, j + 1):                 # fair value gaps inside the leg
                    if side > 0 and b.l[k] > b.h[k - 2]:
                        hi = max(hi, float(b.l[k]))
                    if side < 0 and b.h[k] < b.l[k - 2]:
                        lo = min(lo, float(b.h[k]))
                zone = (lo, hi)
                continue
            lo, hi = zone
            if (b.c[j] < lo) if side > 0 else (b.c[j] > hi):
                break                                       # closed through the levels: the setup failed
            touched = (min(b.l[j], b.l[j - 1]) <= hi) if side > 0 else (max(b.h[j], b.h[j - 1]) >= lo)
            engulf = (b.c[j] > b.o[j] and b.c[j - 1] < b.o[j - 1] and b.c[j] >= b.o[j - 1] and b.o[j] <= b.c[j - 1]) if side > 0 else \
                     (b.c[j] < b.o[j] and b.c[j - 1] > b.o[j - 1] and b.c[j] <= b.o[j - 1] and b.o[j] >= b.c[j - 1])
            if touched and engulf and ((b.c[j] > ema[j]) if side > 0 else (b.c[j] < ema[j])):
                stop = lo - TICK if side > 0 else hi + TICK
                if (float(b.c[j]) - stop) * side > 0:
                    out.append(sig(b, j, side, stop, "TWP01_ORB1M_" + ("LONG" if side > 0 else "SHORT")))
                break
    return out


def twp01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ TNK-01  TraderNick: a 4-hour close through a trend line (the line through the last two lower swing highs; mirror),
#     in on the next bar, a tight stop under the breakout bar, no target: the stop trails along the 20-period SMA ═══════

def _line_at(i1, v1, i2, v2, j):
    return v1 + (v2 - v1) * (j - i1) / (i2 - i1)


def tnk01(m, B, p, cache):
    b = B[240]
    hs, ls = _pivot_lists(b, cache, 240)
    out, used = [], set()
    N = len(b.c)
    for j in range(10, N):
        for side, pts in ((1, hs), (-1, ls)):
            known = [(k - 2, v) for k, v in pts if k <= j - 1]      # (pivot bar, value) confirmed before bar j
            if len(known) < 2:
                continue
            (i1, v1), (i2, v2) = known[-2], known[-1]
            if (side > 0 and not v2 < v1) or (side < 0 and not v2 > v1) or (side, i2) in used:
                continue                                         # a falling resistance line (rising support line)
            ln, ln0 = _line_at(i1, v1, i2, v2, j), _line_at(i1, v1, i2, v2, j - 1)
            if side > 0 and b.c[j] > ln and b.c[j - 1] <= ln0:
                used.add((side, i2))
                out.append(sig(b, j, 1, float(b.l[j]) - TICK, "TNK01_TRENDLINE_BREAK_LONG"))
            elif side < 0 and b.c[j] < ln and b.c[j - 1] >= ln0:
                used.add((side, i2))
                out.append(sig(b, j, -1, float(b.h[j]) + TICK, "TNK01_TRENDLINE_BREAK_SHORT"))
    return sorted(out, key=lambda s: (s.k, s.side))


def tnk01_x(m, B, p, cache):
    b = B[240]
    s20 = _cached(cache, ("gv_sma", 240, 20), lambda: I.sma(b.c, 20))
    return XExits(target_r=None, trail=("level", b, s20, s20))


# ═══ DOY-01  Doyle Exchange: supply and demand with three confirmations (5 minutes) - a break of structure, the demand
#     candle where that run started, the 200 EMA below it, a wick into the zone that does not close inside, in on the
#     break of that candle; stop below the zone, target above the highs the run made ═══════════════════════════════════

DOY01_WATCH = 48            # the zone is watched for 4 hours after the break
DOY01_WAIT = 2              # the stop order above the rejection candle waits 2 bars


def doy01(m, B, p, cache):
    b = B[5]
    hv, hi, lv, li, _, _ = _swings(b, cache, 5)
    ema = _cached(cache, ("gv_ema", 5, 200), lambda: I.ema(b.c, 200))
    out, used = [], set()
    N = len(b.c)
    for j in range(210, N - 1):
        if not _in(b, j, T(2, 0), T(15, 0)):
            continue
        for side in (1, -1):
            lvl, q = (hv[j - 1], int(hi[j - 1])) if side > 0 else (lv[j - 1], int(li[j - 1]))
            if q < 0 or not np.isfinite(lvl) or (side, q) in used or not _same(b, q, j):
                continue
            if not ((b.c[j] > lvl and b.c[j - 1] <= lvl) if side > 0 else (b.c[j] < lvl and b.c[j - 1] >= lvl)):
                continue
            used.add((side, q))                                 # one setup per broken swing
            seg = np.arange(q, j + 1)
            k0 = int(seg[np.argmin(b.l[seg])]) if side > 0 else int(seg[np.argmax(b.h[seg])])
            opp = [k for k in range(max(q, k0 - 3), k0 + 1) if (b.c[k] < b.o[k] if side > 0 else b.c[k] > b.o[k])]
            dc = opp[-1] if opp else k0                        # the last opposite candle at the run's start
            if side > 0:
                zlo, zhi = float(b.l[dc]), float(max(b.o[dc], b.c[dc]))
                if not ema[j] < zlo:
                    continue                                    # the 200 EMA must sit below the demand
            else:
                zlo, zhi = float(min(b.o[dc], b.c[dc])), float(b.h[dc])
                if not ema[j] > zhi:
                    continue
            for k in range(j + 1, min(j + DOY01_WATCH, N - 1)):
                if not (_same(b, j, k) and _in(b, k, T(2, 0), T(15, 0))):
                    break
                if (b.c[k] <= zhi) if side > 0 else (b.c[k] >= zlo):
                    break                                       # a close inside (or through) the zone: no trade
                if (b.l[k] <= zhi) if side > 0 else (b.h[k] >= zlo):
                    ext = float(np.max(b.h[j:k + 1])) if side > 0 else float(np.min(b.l[j:k + 1]))
                    trig = float(b.h[k]) + TICK if side > 0 else float(b.l[k]) - TICK
                    stop = zlo - TICK if side > 0 else zhi + TICK
                    tp = _tgt(side, trig, stop, ext + side * TICK, 1.0, 2.0)
                    last = min(k + DOY01_WAIT, int(b.b1[int(b.day[k])]) - 1)
                    if tp is not None and last > k:
                        out.append(sig(b, k, side, stop, "DOY01_ZONE_REJECTION_" + ("LONG" if side > 0 else "SHORT"),
                                       entry_stop=trig, expire_k=int(b.i1[last]), target_px=tp))
                    break
    return sorted(out, key=lambda s: (s.k, s.side))


def doy01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ TNU-03  Trading Nut (Aaron Luc): a 15-minute liquidity grab of the last swing high (low), then a 5-minute close
#     through the support (resistance) built since, a retest that respects it; stop above the grab, out at once on a
#     close back through the level, target the next 15-minute liquidity ════════════════════════════════════════════

TNU03_MIN = 4               # the local range needs 4 five-minute bars after the grab started
TNU03_RETEST = 12           # the retest must come within 12 bars (1 hour) of the break


def tnu03(m, B, p, cache):
    b, bq = B[5], B[15]
    hv, hi, lv, li, _, _ = _swings(bq, cache, 15)
    hq, lq = _pivot_lists(bq, cache, 15)
    out, used = [], set()
    Nq = len(bq.c)
    for g in range(4, Nq):
        if not _in(bq, g, T(2, 0), T(14, 0)):
            continue
        for side in (-1, 1):                                    # side = the trade: a grab of highs gives a short
            lvl, q = (hv[g - 1], int(hi[g - 1])) if side < 0 else (lv[g - 1], int(li[g - 1]))
            if q < 0 or not np.isfinite(lvl) or (side, q) in used:
                continue
            if not ((bq.h[g] > lvl) if side < 0 else (bq.l[g] < lvl)):
                continue
            used.add((side, q))
            grab = float(bq.h[g]) if side < 0 else float(bq.l[g])
            k_start = int(np.searchsorted(b.i1, int(bq.i0[g]), "left"))   # the 5-minute bars from the grab bar on
            d = int(bq.day[g])
            last = int(b.b1[d]) - 1
            lvl5, broke = None, None
            for k in range(k_start + TNU03_MIN, last + 1):
                if not _in(b, k, T(2, 0), T(15, 0)):
                    break
                seg = slice(k_start, k)
                if broke is None:
                    sup = float(np.min(b.l[seg])) if side < 0 else float(np.max(b.h[seg]))
                    grab = max(grab, float(np.max(b.h[k_start:k + 1]))) if side < 0 else min(grab, float(np.min(b.l[k_start:k + 1])))
                    if (b.c[k] < sup) if side < 0 else (b.c[k] > sup):
                        lvl5, broke = sup, k
                    continue
                if k - broke > TNU03_RETEST:
                    break
                if (b.c[k] > lvl5) if side < 0 else (b.c[k] < lvl5):
                    break                                       # closed back through the level: no trade
                if (b.h[k] >= lvl5) if side < 0 else (b.l[k] <= lvl5):
                    stop = grab + TICK if side < 0 else grab - TICK
                    risk = (float(b.c[k]) - stop) * side
                    if risk > 0:
                        kq = _last_done(bq, b, k)
                        lv2 = _nearest_beyond(lq if side < 0 else hq, kq, float(b.c[k]), side, 1.0 * risk, lookback=4 * 96)
                        tp = float(lv2) if np.isfinite(lv2) else float(b.c[k]) + side * 2.0 * risk
                        out.append(sig(b, k, side, stop, "TNU03_GRAB_BREAK_RETEST_" + ("SHORT" if side < 0 else "LONG"),
                                       target_px=tp, info={"close_stop": float(lvl5)}))
                    break
    return sorted(out, key=lambda s: (s.k, s.side))


def tnu03_x(m, B, p, cache):
    return XExits(target_r=2.0, close_stop=(B[5],))


# ═══ TNU-04  Trading Nut (Manuel): the London session sets the side; after 7:30 New York a 1-minute close out of the
#     7:00-7:30 accumulation that way, a limit back at its edge; a 30-pip stop, half at 30 pips with the stop to
#     break-even, the rest at 75 pips ══════════════════════════════════════════════════════════════════════════════

PIP = 0.10                  # a gold pip (US dollars)
TNU04_STOP = 30 * PIP       # his usual 30-pip stop; the first target 30 pips


def tnu04(m, B, p, cache):
    b = B[1]
    out = []
    for d in range(m.n_days):
        js = list(_day_bars(b, d))
        lon = [j for j in js if T(2, 0) <= _ny(b, j) < T(7, 30)]
        acc = [j for j in js if T(7, 0) <= _ny(b, j) < T(7, 30)]
        if len(lon) < 120 or len(acc) < 20:
            continue
        side = 1 if b.c[lon[-1]] > b.o[lon[0]] else -1 if b.c[lon[-1]] < b.o[lon[0]] else 0
        if side == 0:
            continue
        AH, AL = float(np.max(b.h[acc])), float(np.min(b.l[acc]))
        rows = [j for j in js if T(7, 30) <= _ny(b, j) < T(11, 0)]
        if not rows:
            continue
        for j in rows:
            if (b.c[j] > AH) if side > 0 else (b.c[j] < AL):
                entry = AH if side > 0 else AL
                stop = entry - side * TNU04_STOP
                if j < rows[-1]:
                    out.append(sig(b, j, side, stop, "TNU04_LONDON_BIAS_ACCUMULATION_" + ("LONG" if side > 0 else "SHORT"),
                                   entry_limit=float(entry), expire_k=int(b.i1[rows[-1]])))
                break
    return out


def tnu04_x(m, B, p, cache):
    return XExits(target_r=2.5, partial_at_r=1.0)


# ═══ FST-01  ForexSignals TV: 5-minute trend scalp - the 1-hour EMA 8 / 21 sets the side, the 5-minute EMAs 8, 13, 21
#     fanned out, a pullback bar touching the EMA 8 without closing past the EMA 21; a stop order 3 pips beyond the
#     last five candles, stop 3 pips beyond the trigger bar; half at 1R with break-even, the rest at 2R ═════════════════

FST01_WAIT = 3              # the stop order waits 3 bars


def fst01(m, B, p, cache):
    b, bh = B[5], B[60]
    e8, e13, e21 = (_cached(cache, ("gv_ema", 5, n), lambda n=n: I.ema(b.c, n)) for n in (8, 13, 21))
    h8, h21 = (_cached(cache, ("gv_ema", 60, n), lambda n=n: I.ema(bh.c, n)) for n in (8, 21))
    out = []
    N = len(b.c)
    for j in range(30, N - 1):
        if not (_in(b, j, T(2, 0), T(15, 0)) and _same(b, j, j - 5)):
            continue
        kh = _last_done(bh, b, j)
        if kh < 21 or not _fin(e8[j], e13[j], e21[j], h8[kh], h21[kh]):
            continue
        up = h8[kh] > h21[kh] and bh.c[kh] > max(h8[kh], h21[kh]) and e8[j] > e13[j] > e21[j]
        dn = h8[kh] < h21[kh] and bh.c[kh] < min(h8[kh], h21[kh]) and e8[j] < e13[j] < e21[j]
        last = min(j + FST01_WAIT, int(b.b1[int(b.day[j])]) - 1)
        if last <= j:
            continue
        if up and b.l[j] <= e8[j] and b.c[j] > e21[j]:
            trig = float(np.max(b.h[j - 5:j])) + 3 * PIP
            out.append(sig(b, j, 1, float(b.l[j]) - 3 * PIP, "FST01_EMA_PULLBACK_LONG", entry_stop=trig, expire_k=int(b.i1[last])))
        elif dn and b.h[j] >= e8[j] and b.c[j] < e21[j]:
            trig = float(np.min(b.l[j - 5:j])) - 3 * PIP
            out.append(sig(b, j, -1, float(b.h[j]) + 3 * PIP, "FST01_EMA_PULLBACK_SHORT", entry_stop=trig, expire_k=int(b.i1[last])))
    return out


def fst01_x(m, B, p, cache):
    return XExits(target_r=2.0, partial_at_r=1.0)


# ═══ PAV-01  Price Action Volume Trader: the number one volume profile rule - in a bullish structure buy the bottom
#     edge of the high volume node price pulls back into (yesterday's value area), stop past the low volume area under
#     it, half at the point of control, the rest at the node's top edge (mirror in a bearish structure) ═════════════

PAV01_BIN = 0.5             # profile bins of 50 cents
PAV01_PAD = 0.25            # the stop sits a quarter of the node's height beyond its edge (the low volume area)


def _day_profile(m, d, cache):
    def calc():
        a, z = int(m.d0[d]), int(m.d1[d])
        return _profile(m, a, z, PAV01_BIN)
    return _cached(cache, ("gv_dayprof", d), calc)


def pav01(m, B, p, cache):
    b, bh = B[15], B[60]
    hv, hi, lv, li, phv, plv = _swings(bh, cache, 60)
    out = []
    for d in range(1, m.n_days):
        poc, vah, val = _day_profile(m, d - 1, cache)
        if not (_fin(poc, vah, val) and vah > val):
            continue
        h = vah - val
        js = [j for j in _day_bars(b, d) if T(2, 0) <= _ny(b, j) < T(15, 0)]
        if len(js) < 2:
            continue
        day_open = float(b.o[int(b.b0[d])])
        for j in js[:-1]:
            kh = _last_done(bh, b, j)
            if kh < 1 or not _fin(hv[kh], lv[kh], phv[kh], plv[kh]):
                continue
            bull = hv[kh] > phv[kh] and lv[kh] > plv[kh]
            bear = hv[kh] < phv[kh] and lv[kh] < plv[kh]
            if bull and day_open > vah and b.l[j] <= vah and b.c[j] > val:
                out.append(sig(b, j, 1, val - PAV01_PAD * h, "PAV01_NODE_EDGE_LONG", entry_limit=float(val),
                               expire_k=int(b.i1[js[-1]]), target_px=float(vah), info={"partial_px": float(poc)}))
                break
            if bear and day_open < val and b.h[j] >= val and b.c[j] < vah:
                out.append(sig(b, j, -1, vah + PAV01_PAD * h, "PAV01_NODE_EDGE_SHORT", entry_limit=float(vah),
                               expire_k=int(b.i1[js[-1]]), target_px=float(val), info={"partial_px": float(poc)}))
                break
    return out


def pav01_x(m, B, p, cache):
    return XExits(target_r=None, partial_px=True)


# ═══ SBT-01  Stacey Burke: the New York open on gold - three pushes to a new high (low) of the day around the 9:30
#     open, a break in structure on the inside, sell (buy) for 50 pips with a stop no more than 20 pips; out when the
#     8:00-11:00 timing window ends ═══════════════════════════════════════════════════════════════════════════════

SBT01_TGT = 50 * PIP        # his 50 pips
SBT01_MAXSTOP = 20 * PIP    # his maximum 20-pip stop


def sbt01(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(m.n_days):
        js = [j for j in _day_bars(b, d) if T(8, 0) <= _ny(b, j) < T(11, 0)]
        if len(js) < 12:
            continue
        first = int(b.b0[d])
        k_last = int(b.i1[js[-1]])                               # the window's last row: the time exit
        cand = []
        for side in (-1, 1):                                     # -1: pushes up, then sell; +1: pushes down, then buy
            pushes, best = [], None
            for j in js:
                hi, lo = float(b.h[j]), float(b.l[j])
                if j == first:                                   # the day's first bar: no earlier extreme to break
                    day_ext = np.inf if side < 0 else -np.inf
                else:
                    day_ext = float(np.max(b.h[first:j])) if side < 0 else float(np.min(b.l[first:j]))
                new = (best is None or hi > best) if side < 0 else (best is None or lo < best)
                if new:
                    if (best is None or not pushes or j - pushes[-1] > 1) and ((hi > day_ext) if side < 0 else (lo < day_ext)):
                        pushes.append(j)                         # a push: a new extreme of the day after a pause
                    elif pushes and j - pushes[-1] == 1:
                        pushes[-1] = j                           # the same push carried on
                    best = hi if side < 0 else lo
                    continue
                if len(pushes) >= 3 and T(9, 15) <= _ny(b, j) < T(10, 30):
                    k2 = pushes[-2]
                    brk = (b.c[j] < b.l[k2]) if side < 0 else (b.c[j] > b.h[k2])   # a lower low (higher high) inside
                    if brk:
                        peak = best + TICK if side < 0 else best - TICK
                        c = float(b.c[j])
                        stop = min(peak, c + SBT01_MAXSTOP) if side < 0 else max(peak, c - SBT01_MAXSTOP)
                        if (c - stop) * side > 0 and j < js[-1]:
                            cand.append(sig(b, j, side, stop, "SBT01_NY_OPEN_THREE_PUSHES_" + ("SELL" if side < 0 else "BUY"),
                                            target_px=c + side * SBT01_TGT, info={"k_last": k_last}))
                        break
        if cand:
            out.append(min(cand, key=lambda x: x.k))           # one trade a day: the first setup
    return out


def sbt01_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ ARA-01  Ara Kerbabian: the 4-hour premium / discount bias, a 15-minute liquidity sweep of a major high (low), a
#     break of structure with an imbalance; a limit at the 71% retracement of that leg, stop at its high (low), target
#     its low (high): about 2.45R ════════════════════════════════════════════════════════════════════════════════

ARA01_FIB = 0.71            # his entry level
ARA01_RANGE = 30            # the 4-hour trading range: the last 30 completed 4-hour bars (5 days)
ARA01_WAIT = 16             # the limit waits 16 bars (4 hours)


def ara01(m, B, p, cache):
    b, b4 = B[15], B[240]
    hv, hi, lv, li, _, _ = _swings(b, cache, 15)
    out, used = [], set()
    N = len(b.c)
    for j in range(10, N - 1):
        if not _in(b, j, T(2, 0), T(15, 0)):
            continue
        k4 = _last_done(b4, b, j)
        if k4 < ARA01_RANGE:
            continue
        RH, RL = float(np.max(b4.h[k4 - ARA01_RANGE + 1:k4 + 1])), float(np.min(b4.l[k4 - ARA01_RANGE + 1:k4 + 1]))
        mid = 0.5 * (RH + RL)
        for side in (-1, 1):                                    # -1: a sweep of highs in premium, then sell
            if (side < 0 and not b.c[j] > mid) or (side > 0 and not b.c[j] < mid):
                continue
            # the leg: from the most recent sweep of a confirmed swing (within 24 bars), to the break of the last swing
            # on the other side; the leg's far end is confirmed by a 2-bar pivot after the break
            brk_lvl, brk_q = (lv[j - 1], int(li[j - 1])) if side < 0 else (hv[j - 1], int(hi[j - 1]))
            if brk_q < 0 or not np.isfinite(brk_lvl) or (side, brk_q) in used:
                continue
            if not ((b.c[j] < brk_lvl) if side < 0 else (b.c[j] > brk_lvl)):
                continue
            used.add((side, brk_q))
            seg = range(max(0, j - 24), j + 1)
            top = max(seg, key=lambda k: b.h[k]) if side < 0 else min(seg, key=lambda k: b.l[k])
            if top < 1:
                continue
            prior = hv[top - 1] if side < 0 else lv[top - 1]       # the last swing confirmed before the leg's extreme
            swept = bool(np.isfinite(prior) and ((b.h[top] > prior) if side < 0 else (b.l[top] < prior)))
            if not swept:
                continue
            gap = any((b.h[k] < b.l[k - 2]) if side < 0 else (b.l[k] > b.h[k - 2]) for k in range(top + 2, j + 1))
            if not gap:
                continue                                        # the break must leave an imbalance
            hi_px = float(b.h[top]) if side < 0 else float(b.l[top])
            # wait for the leg's end: the lowest low (highest high) after the break confirmed by two higher-low bars
            for e in range(j + 2, min(j + 12, N - 1)):
                seg2 = range(j, e - 1)
                ext = min(seg2, key=lambda k: b.l[k]) if side < 0 else max(seg2, key=lambda k: b.h[k])
                lo_px = float(b.l[ext]) if side < 0 else float(b.h[ext])
                if not (_same(b, j, e) and _in(b, e, T(2, 0), T(15, 0))):
                    break
                confirmed = (b.l[e - 1] > lo_px and b.l[e] > lo_px) if side < 0 else (b.h[e - 1] < lo_px and b.h[e] < lo_px)
                if not confirmed:
                    continue
                entry = lo_px + ARA01_FIB * (hi_px - lo_px)
                if (side < 0 and np.max(b.h[ext:e + 1]) >= entry) or (side > 0 and np.min(b.l[ext:e + 1]) <= entry):
                    break                                       # it already retraced past the entry
                stop = hi_px + TICK if side < 0 else hi_px - TICK
                last = min(e + ARA01_WAIT, int(b.b1[int(b.day[e])]) - 1)
                if last > e:
                    out.append(sig(b, e, side, stop, "ARA01_SWEEP_BOS_FIB71_" + ("SHORT" if side < 0 else "LONG"),
                                   entry_limit=float(entry), expire_k=int(b.i1[last]), target_px=float(lo_px)))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def ara01_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ TTC-01  The Trading Channel: the five-wick test - in a downtrend, a line at the highest body since the last swing
#     high; the fifth wick through it that does not close above it is sold; stop one ATR beyond the wicks, about 1:1
#     (mirror in an uptrend) ═══════════════════════════════════════════════════════════════════════════════════════

TTC01_WICKS = 5


def ttc01(m, B, p, cache):
    b = B[60]
    hv, hi, lv, li, phv, plv = _swings(b, cache, 60)
    atr = _atr(b, cache, 60)
    out, used = [], set()
    for j in range(20, len(b.c)):
        if not _in(b, j, T(2, 0), T(15, 0)) or not np.isfinite(atr[j]):
            continue
        for side in (-1, 1):
            if side < 0:
                if not (_fin(lv[j], plv[j]) and lv[j] < plv[j]):       # a downtrend: the last swing low below the one before
                    continue
                q, ext = int(hi[j]), hv[j]
            else:
                if not (_fin(hv[j], phv[j]) and hv[j] > phv[j]):
                    continue
                q, ext = int(li[j]), lv[j]
            if q < 0 or (side, q) in used or j - q > 48:
                continue
            seg = np.arange(q + 1, j + 1)
            if len(seg) < TTC01_WICKS:
                continue
            if side < 0:
                line = float(np.max(np.maximum(b.o[seg], b.c[seg])))
                if not line < ext:
                    continue                                    # still under the swing high
                tests = int(np.sum(b.h[seg] > line))
                fifth = tests == TTC01_WICKS and b.h[j] > line and max(b.o[j], b.c[j]) < line + 1e-9
            else:
                line = float(np.min(np.minimum(b.o[seg], b.c[seg])))
                if not line > ext:
                    continue
                tests = int(np.sum(b.l[seg] < line))
                fifth = tests == TTC01_WICKS and b.l[j] < line and min(b.o[j], b.c[j]) > line - 1e-9
            if fifth:
                used.add((side, q))
                wick = float(np.max(b.h[seg])) if side < 0 else float(np.min(b.l[seg]))
                stop = wick + atr[j] if side < 0 else wick - atr[j]          # one ATR beyond the wicks
                out.append(sig(b, j, side, float(stop), "TTC01_FIVE_WICKS_" + ("SHORT" if side < 0 else "LONG")))
    return sorted(out, key=lambda s: (s.k, s.side))


def ttc01_x(m, B, p, cache):
    return XExits(target_r=1.0)


# ═══ AKS-01  Akil Stokes: the Cypher pattern (4 hours) - X-A impulse, a B retracement of about half of it, a C leg
#     beyond A; a limit at the 0.786 retracement of X-C, stop beyond X; half at the 0.382 retracement of C-D, the rest
#     at the 0.618; swing ═════════════════════════════════════════════════════════════════════════════════════════

AKS01_WAIT = 30             # the limit waits 30 four-hour bars (five days)


def _zigzag(b, cache, known_by: int):
    """Alternating confirmed 4-hour pivots known by bar known_by: [(pivot bar, +1 high / -1 low, value)], a run of same
    kind pivots kept as its most extreme one."""
    hs, ls = _pivot_lists(b, cache, 240)
    pts = sorted([(k - 2, 1, v) for k, v in hs if k <= known_by] + [(k - 2, -1, v) for k, v in ls if k <= known_by])
    zz = []
    for i, kind, v in pts:
        if zz and zz[-1][1] == kind:
            if (kind > 0 and v > zz[-1][2]) or (kind < 0 and v < zz[-1][2]):
                zz[-1] = (i, kind, v)
            continue
        zz.append((i, kind, v))
    return zz


def aks01(m, B, p, cache):
    b = B[240]
    out, used = [], set()
    N = len(b.c)
    for j in range(12, N - 1):
        zz = _zigzag(b, cache, j)
        if len(zz) < 4:
            continue
        (ix, kx, X), (ia, ka, A), (ib, kb, Bv), (ic, kc, C) = zz[-4:]
        if (ic, kc) in used:
            continue
        side = -1 if kx > 0 else 1                               # X a high: a bearish cypher (sell at D)
        xa = abs(X - A)
        if xa <= 0:
            continue
        retr = abs(Bv - A) / xa
        beyond = (C < A) if side < 0 else (C > A)
        ext = abs(C - A) / xa
        if not (0.382 <= retr <= 0.618 and beyond and 0.13 <= ext <= 0.414):
            continue
        D = C + 0.786 * (X - C)
        since = slice(ic + 1, j + 1)
        if (side < 0 and np.max(b.h[since]) >= D) or (side > 0 and np.min(b.l[since]) <= D):
            used.add((ic, kc))
            continue                                            # price already reached D before the pattern was known
        used.add((ic, kc))
        stop = X + TICK if side < 0 else X - TICK
        t1 = D - 0.382 * (D - C)
        t2 = D - 0.618 * (D - C)
        out.append(sig(b, j, side, float(stop), "AKS01_CYPHER_" + ("SHORT" if side < 0 else "LONG"), entry_limit=float(D),
                       expire_k=int(b.i1[min(j + AKS01_WAIT, N - 1)]), target_px=float(t2), info={"partial_px": float(t1)}))
    return out


def aks01_x(m, B, p, cache):
    return XExits(target_r=None, partial_px=True)


# ═══ UKS-01  UKspreadbetting: 5-minute scalp - the 200 EMA sets the side, the Stochastic (14, 3, 3) leaves oversold
#     (overbought) and turns, in on the turn; a tight stop of 12.5% of the day's ATR, 2R, out early when the Stochastic
#     reaches the other extreme ═════════════════════════════════════════════════════════════════════════════════════

UKS01_STOP = 0.125          # his 10-15 pips on a ~100-pip forex day, as a share of the 14-day ATR


def uks01(m, B, p, cache):
    b = B[5]
    ema = _cached(cache, ("gv_ema", 5, 200), lambda: I.ema(b.c, 200))
    K, Dd = _cached(cache, ("gv_stoch", 5, 14, 3, 3), lambda: I.stochastic(b, 14, 3, 3))
    D = _daily(m, cache)
    datr = _cached(cache, ("gv_datr",), lambda: I.atr(D, 14))
    out = []
    for j in range(210, len(b.c)):
        if not _in(b, j, T(2, 0), T(15, 0)):
            continue
        d = int(b.day[j])
        if d < 15 or not _fin(ema[j], K[j], K[j - 1], datr[d - 1]):
            continue
        dist = UKS01_STOP * float(datr[d - 1])                  # yesterday's 14-day ATR (complete)
        c = float(b.c[j])
        if c > ema[j] and K[j - 1] < 20 and K[j] > K[j - 1]:
            out.append(sig(b, j, 1, c - dist, "UKS01_EMA200_STOCH_LONG"))
        elif c < ema[j] and K[j - 1] > 80 and K[j] < K[j - 1]:
            out.append(sig(b, j, -1, c + dist, "UKS01_EMA200_STOCH_SHORT"))
    return out


def uks01_x(m, B, p, cache):
    b = B[5]
    K, _ = _cached(cache, ("gv_stoch", 5, 14, 3, 3), lambda: I.stochastic(b, 14, 3, 3))
    return XExits(target_r=2.0, xbars=b, xlong=K > 80, xshort=K < 20)


# ═══ FXS-01  Forex Salary: the breakout of a range touched at least three times - a solid candle closes outside it, a
#     limit back at the broken edge (the retest), stop at the range's middle, first target the range's height beyond
#     the edge (1 hour) ═════════════════════════════════════════════════════════════════════════════════════════

FXS01_BARS = 12             # the range: the 12 completed 1-hour bars before the breakout
FXS01_TOUCH = 0.15          # a touch: a high (low) within 0.15 ATR of the edge
FXS01_WAIT = 6              # the retest limit waits 6 bars


def fxs01(m, B, p, cache):
    b = B[60]
    atr = _atr(b, cache, 60)
    out, last_d = [], -1
    for j in range(FXS01_BARS + 15, len(b.c) - 1):
        d = int(b.day[j])
        if d == last_d or not _in(b, j, T(2, 0), T(15, 0)):
            continue
        j0 = j - FXS01_BARS
        a = atr[j - 1]
        if not (_same(b, j0, j) and np.isfinite(a) and a > 0):
            continue
        RH, RL = float(np.max(b.h[j0:j])), float(np.min(b.l[j0:j]))
        H = RH - RL
        if not (0.5 * a <= H <= 3.0 * a):
            continue
        th = int(np.sum(b.h[j0:j] >= RH - FXS01_TOUCH * a))
        tl = int(np.sum(b.l[j0:j] <= RL + FXS01_TOUCH * a))
        if th < 1 or tl < 1 or th + tl < 3:
            continue
        rng = float(b.h[j] - b.l[j])
        solid = rng > 0 and abs(float(b.c[j] - b.o[j])) >= 0.6 * rng
        side = 1 if (b.c[j] > RH and b.c[j - 1] <= RH) else -1 if (b.c[j] < RL and b.c[j - 1] >= RL) else 0
        if side == 0 or not solid:
            continue
        entry = RH if side > 0 else RL
        mid = 0.5 * (RH + RL)
        last = min(j + FXS01_WAIT, int(b.b1[d]) - 1)
        if last <= j:
            continue
        out.append(sig(b, j, side, float(mid), "FXS01_RANGE_BREAK_RETEST_" + ("LONG" if side > 0 else "SHORT"),
                       entry_limit=float(entry), expire_k=int(b.i1[last]), target_px=float(entry + side * H)))
        last_d = d
    return out


def fxs01_x(m, B, p, cache):
    return XExits(target_r=None)
