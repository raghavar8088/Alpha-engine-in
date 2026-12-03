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


# ══════════════════════════════════════════════════════════════════════════════════════════════════════════════════
# Batch 2 (2 Dec 2026): strategies found with YouTube searches for gold intraday methods
# ══════════════════════════════════════════════════════════════════════════════════════════════════════════════════

def _rows_ny(m, d, lo_min: int, hi_min: int):
    """Minute rows of gold day d whose New York clock is in [lo_min, hi_min), with a window crossing midnight allowed
    (lo_min > hi_min); None when there are none."""
    a, z = int(m.d0[d]), int(m.d1[d])
    ny = np.asarray(m.ny[a:z], np.int64)
    sel = ((ny >= lo_min) | (ny < hi_min)) if lo_min > hi_min else ((ny >= lo_min) & (ny < hi_min))
    idx = np.flatnonzero(sel)
    return (a + idx) if len(idx) else None


# ═══ TSH-01  Tradesharpe: the London open scalp on gold - the Asian session's last half sets the side, the hour before
#     London pulls back, then at the London open a 30-minute candle and its last 15-minute candle close together that
#     way; a stop order at the candle's low (high), the stop past its other end, 1R ═════════════════════════════════

def tsh01(m, B, p, cache):
    b15, b30 = B[15], B[30]
    out = []
    for d in range(m.n_days):
        half = _rows_ny(m, d, T(22, 0), T(2, 0))              # the Asian session's last half (A: 22:00-02:00 New York)
        pre = _rows_ny(m, d, T(2, 0), T(3, 0))                # the hour before London opens
        if half is None or pre is None or len(half) < 120 or len(pre) < 40:
            continue
        side = -1 if m.c[half[-1]] < m.o[half[0]] else 1 if m.c[half[-1]] > m.o[half[0]] else 0
        if side == 0:
            continue
        pulled = (m.c[pre[-1]] > m.o[pre[0]]) if side < 0 else (m.c[pre[-1]] < m.o[pre[0]])
        if not pulled:
            continue
        for j in _day_bars(b30, d):
            if not (T(2, 30) <= _ny(b30, j) < T(4, 0)):
                continue
            k15 = _last_done(b15, b30, j)                      # the 15-minute candle ending with this 30-minute one
            both = (b30.c[j] < b30.o[j] and b15.c[k15] < b15.o[k15]) if side < 0 else (b30.c[j] > b30.o[j] and b15.c[k15] > b15.o[k15])
            if not both:
                continue
            trig = float(b30.l[j]) - TICK if side < 0 else float(b30.h[j]) + TICK
            stop = float(b30.h[j]) + TICK if side < 0 else float(b30.l[j]) - TICK
            nxt = [x for x in _day_bars(b30, d) if x > j]
            if nxt:
                out.append(sig(b30, j, side, stop, "TSH01_LONDON_OPEN_" + ("SELL" if side < 0 else "BUY"),
                               entry_stop=trig, expire_k=int(b30.i1[nxt[0]])))
            break
    return out


def tsh01_x(m, B, p, cache):
    return XExits(target_r=1.0)


# ═══ UMR-01  Umar Punjabi: gold in London only - the Asian session's high or low must be swept before London opens
#     ("no sweep, no setup"); in London's first hour a 5-minute break of structure the other way; stop past the last
#     swing, 1:2 ═══════════════════════════════════════════════════════════════════════════════════════════════════

def umr01(m, B, p, cache):
    b = B[5]
    hv, hi, lv, li, _, _ = _swings(b, cache, 5)
    out = []
    for d in range(m.n_days):
        asia = _rows_ny(m, d, T(19, 0), T(1, 0))               # A: Asia 19:00-01:00, pre-London 01:00-03:00 New York
        pre = _rows_ny(m, d, T(1, 0), T(3, 0))
        if asia is None or pre is None or len(asia) < 200 or len(pre) < 60:
            continue
        AH, AL = float(np.max(m.h[asia])), float(np.min(m.l[asia]))
        up_sw, dn_sw = bool(np.max(m.h[pre]) > AH), bool(np.min(m.l[pre]) < AL)
        if up_sw == dn_sw:
            continue                                           # no sweep, or both sides swept: no setup
        side = 1 if dn_sw else -1                              # the low swept -> buy the break up
        for j in _day_bars(b, d):
            if not (T(3, 0) <= _ny(b, j) < T(4, 0)):
                continue
            lvl, piv = (hv[j - 1], lv[j - 1]) if side > 0 else (lv[j - 1], hv[j - 1])
            if not _fin(lvl, piv):
                continue
            if (b.c[j] > lvl and b.c[j - 1] <= lvl) if side > 0 else (b.c[j] < lvl and b.c[j - 1] >= lvl):
                stop = float(piv) - TICK if side > 0 else float(piv) + TICK
                if (float(b.c[j]) - stop) * side > 0:
                    out.append(sig(b, j, side, stop, "UMR01_ASIA_SWEEP_BOS_" + ("LONG" if side > 0 else "SHORT")))
                break
    return out


def umr01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ SPK-01  Soheil PKO: price-action scalp on 1 minute - the five candles of each 5-minute block make a box; the next
#     candle that closes outside the latest box is traded at the next open, stop past the breaking candle, 1.5R; no new
#     box is counted while a position is open ═══════════════════════════════════════════════════════════════════════

def spk01(m, B, p, cache):
    b, b5 = B[1], B[5]
    out = []
    for d in range(m.n_days):
        js = [j for j in _day_bars(b5, d) if T(2, 0) <= _ny(b5, j) < T(15, 0)]
        for q in js[:-1]:                                     # the box: 5-minute bar q; its breakout is looked for in q+1
            H, L = float(b5.h[q]), float(b5.l[q])
            k0 = int(np.searchsorted(b.i1, int(b5.i1[q]), "right"))
            for j in range(k0, min(k0 + 5, len(b.c))):
                if int(b.day[j]) != d:
                    break
                if b.c[j] > H:
                    out.append(sig(b, j, 1, float(b.l[j]) - TICK, "SPK01_BOX_BREAK_LONG"))
                    break
                if b.c[j] < L:
                    out.append(sig(b, j, -1, float(b.h[j]) + TICK, "SPK01_BOX_BREAK_SHORT"))
                    break
    return out


def spk01_x(m, B, p, cache):
    return XExits(target_r=1.5)


# ═══ DTR-01  Data Trader: Bollinger Band squeeze breakout (15 minutes) - a flat middle line and narrow bands, then the
#     bands widening with the money flow index past 50 and a candle closing outside the band that way; out on a close
#     back through the middle line (no stop in the video: the studies' 2% guard stop) ════════════════════════════════

def _bb(b, cache, key, n=20, k=2.0):
    def calc():
        mid = I.sma(b.c, n)
        sd = np.full(len(b.c), np.nan)
        for i in range(n - 1, len(b.c)):
            sd[i] = float(np.std(b.c[i - n + 1:i + 1]))
        return mid, mid + k * sd, mid - k * sd
    return _cached(cache, ("gv_bb", key, n, k), calc)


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


def dtr01(m, B, p, cache):
    b = B[15]
    mid, up, lo = _bb(b, cache, 15)
    mfi = _cached(cache, ("gv_mfi", 15), lambda: _mfi(m, b))
    atr = _atr(b, cache, 15)
    width = (up - lo) / mid
    out = []
    for j in range(60, len(b.c)):
        if not (_in(b, j, T(2, 0), T(15, 0)) and _fin(mid[j], mid[j - 10], width[j], width[j - 1], width[j - 2], mfi[j], atr[j])):
            continue
        flat = abs(mid[j - 1] - mid[j - 10]) <= 0.5 * atr[j]               # A: the middle line moved under half an ATR in 10 bars
        narrow = width[j - 2] <= float(np.nanpercentile(width[j - 50:j - 1], 25))   # A: the bands in their narrowest quarter
        widening = width[j] > width[j - 1] > width[j - 2]
        if not (flat and narrow and widening):
            continue
        if b.c[j] > up[j] and mfi[j] > 50:
            out.append(sig(b, j, 1, float(b.c[j]) * (1 - CATASTROPHE), "DTR01_SQUEEZE_BREAK_LONG"))
        elif b.c[j] < lo[j] and mfi[j] < 50:
            out.append(sig(b, j, -1, float(b.c[j]) * (1 + CATASTROPHE), "DTR01_SQUEEZE_BREAK_SHORT"))
    return out


def dtr01_x(m, B, p, cache):
    b = B[15]
    mid, _, _ = _bb(b, cache, 15)
    return XExits(target_r=None, xbars=b, xlong=b.c < mid, xshort=b.c > mid)


# ═══ TLB-01  TradingLab: 1-minute scalp - the 20 / 50 / 100 moving averages stacked in order, a pullback under the 20,
#     a Williams fractal arrow; stop under the 50 (under the 100 when the pullback went past the 50), 1.5R; no trade once
#     price has closed past the 100 ═════════════════════════════════════════════════════════════════════════════════

def tlb01(m, B, p, cache):
    b = B[1]
    s20, s50, s100 = (_cached(cache, ("gv_sma", 1, n), lambda n=n: I.sma(b.c, n)) for n in (20, 50, 100))
    up, dn = _cached(cache, ("gv_fract", 1), lambda: YI.fractals(b, 2))
    out = []
    for j in range(110, len(b.c)):
        if not _in(b, j, T(2, 0), T(15, 0)):
            continue
        q = j - 2                                            # a fractal at q is known when bar j closes
        if not _same(b, q - 2, j):
            continue
        for side in (1, -1):
            stacked = (s20[j] > s50[j] > s100[j]) if side > 0 else (s20[j] < s50[j] < s100[j])
            arrow = dn[q] if side > 0 else up[q]
            if not (stacked and arrow):
                continue
            seg = slice(max(int(b.b0[int(b.day[j])]), q - 10), j + 1)
            ext = float(np.min(b.l[seg])) if side > 0 else float(np.max(b.h[seg]))
            if (ext >= s20[q]) if side > 0 else (ext <= s20[q]):
                continue                                     # no pullback past the 20
            if np.any(b.c[seg] < s100[seg]) if side > 0 else np.any(b.c[seg] > s100[seg]):
                continue                                     # closed past the 100: disregard the arrow
            deep = (ext < s50[q]) if side > 0 else (ext > s50[q])
            ma = s100[j] if deep else s50[j]
            stop = float(ma) - TICK if side > 0 else float(ma) + TICK
            if (float(b.c[j]) - stop) * side > 0:
                out.append(sig(b, j, side, stop, "TLB01_FRACTAL_PULLBACK_" + ("LONG" if side > 0 else "SHORT")))
    return out


def tlb01_x(m, B, p, cache):
    return XExits(target_r=1.5)


# ═══ TMA-01  The Moving Average: 1-minute Fibonacci scalp - a micro trend, a break of structure, a limit at the 0.618
#     retracement of the leg, stop at its 1.0, target the leg's end (the previous swing) ═══════════════════════════

TMA01_WAIT = 15


def tma01(m, B, p, cache):
    b = B[1]
    hv, hi, lv, li, phv, plv = _swings(b, cache, 1)
    out, used = [], set()
    N = len(b.c)
    for j in range(10, N - 3):
        if not _in(b, j, T(2, 0), T(15, 0)):
            continue
        for side in (-1, 1):                                 # -1: lower highs, a close under the last low -> sell
            if side < 0:
                if not (_fin(hv[j - 1], phv[j - 1], lv[j - 1]) and hv[j - 1] < phv[j - 1]):
                    continue
                lvl, q, top_i = lv[j - 1], int(li[j - 1]), int(hi[j - 1])
                brk = b.c[j] < lvl and b.c[j - 1] >= lvl
            else:
                if not (_fin(lv[j - 1], plv[j - 1], hv[j - 1]) and lv[j - 1] > plv[j - 1]):
                    continue
                lvl, q, top_i = hv[j - 1], int(hi[j - 1]), int(li[j - 1])
                brk = b.c[j] > lvl and b.c[j - 1] <= lvl
            if not brk or (side, q) in used or top_i < 0 or not _same(b, top_i, j):
                continue
            used.add((side, q))
            top = float(b.h[top_i]) if side < 0 else float(b.l[top_i])
            for e in range(j + 2, min(j + 12, N - 1)):       # the leg ends: its extreme followed by two bars that do not pass it
                if not _same(b, j, e):
                    break
                seg = range(j, e - 1)
                x = min(seg, key=lambda k: b.l[k]) if side < 0 else max(seg, key=lambda k: b.h[k])
                end = float(b.l[x]) if side < 0 else float(b.h[x])
                ok = (b.l[e - 1] > end and b.l[e] > end) if side < 0 else (b.h[e - 1] < end and b.h[e] < end)
                if not ok:
                    continue
                entry = end + 0.618 * (top - end)
                if (side < 0 and np.max(b.h[x:e + 1]) >= entry) or (side > 0 and np.min(b.l[x:e + 1]) <= entry):
                    break
                last = min(e + TMA01_WAIT, int(b.b1[int(b.day[e])]) - 1)
                if last > e:
                    stop = top + TICK if side < 0 else top - TICK
                    out.append(sig(b, e, side, stop, "TMA01_FIB618_" + ("SHORT" if side < 0 else "LONG"),
                                   entry_limit=float(entry), expire_k=int(b.i1[last]), target_px=float(end)))
                break
    return sorted(out, key=lambda s: (s.k, s.side))


def tma01_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ FXP-01  FX Playbook: London and New York ORB - the first 15-minute candle of each session, a buy stop above it and
#     a sell stop below it (one cancels the other), stop on the range's other side, 1:2; one trade a session ═════════

SESSIONS = ((T(3, 0), "LONDON"), (T(8, 0), "NEWYORK"))     # A: London opens 03:00, New York 08:00 New York time


def fxp01(m, B, p, cache):
    b = B[15]
    out = []
    for d in range(m.n_days):
        js = list(_day_bars(b, d))
        for t0, name in SESSIONS:
            first = [j for j in js if _ny(b, j) == t0]
            if not first:
                continue
            j = first[0]
            H, L = float(b.h[j]), float(b.l[j])
            if not H > L:
                continue
            later = [x for x in js if t0 + 15 <= _ny(b, x) < t0 + 120]
            if not later:
                continue
            exp = int(b.i1[later[-1]])
            short = sig(b, j, -1, H + TICK, f"FXP01_{name}_ORB_SHORT", entry_stop=L - TICK, expire_k=exp)
            out.append(sig(b, j, 1, L - TICK, f"FXP01_{name}_ORB_LONG", entry_stop=H + TICK, expire_k=exp, alt=short))
    return out


def fxp01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ DHN-01  Commodities by Dhan: gold mean reversion with an anchored VWAP (1 hour, held overnight) - the VWAP anchored
#     at a major swing high (low) with 1-3 standard-deviation bands; between the -2 and -3 bands (shorts: at +2 or beyond)
#     a close back across the Kaufman adaptive moving average; the stop on that average, trailed with it, out at the VWAP

DHN_PIVOT = 10              # A: a major swing: a 1-hour pivot with 10 candles on each side
DHN_REACH = 240             # A: anchors at most 240 one-hour candles old (about ten trading days)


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


def _wsums(m, cache):
    """Running sums over the minute rows of volume, volume x typical price and volume x typical price squared (Delta
    volume; 1 where missing), so a VWAP and its standard deviation from any anchor row cost two lookups."""
    def calc():
        tp = (np.asarray(m.h, float) + np.asarray(m.l, float) + np.asarray(m.c, float)) / 3
        v = np.asarray(m.vol, float)
        v = np.where(np.isfinite(v) & (v > 0), v, 1.0)
        return np.r_[0.0, np.cumsum(v)], np.r_[0.0, np.cumsum(v * tp)], np.r_[0.0, np.cumsum(v * tp * tp)]
    return _cached(cache, ("gv_wsums",), calc)


def dhn01(m, B, p, cache):
    b = B[60]
    kama = _cached(cache, ("gv_kama", 60), lambda: _kama(b.c))
    ph, pl = _cached(cache, ("gv_fract", 60, DHN_PIVOT), lambda: YI.fractals(b, DHN_PIVOT))
    W, S1, S2 = _wsums(m, cache)
    out, last_hi, last_lo, used = [], None, None, set()
    for j in range(2 * DHN_PIVOT + 2, len(b.c)):
        q = j - DHN_PIVOT                                    # a pivot at q is known when bar j closes
        if ph[q]:
            last_hi = q
        if pl[q]:
            last_lo = q
        if not _fin(kama[j], kama[j - 1]):
            continue
        for side, anchor in ((1, last_hi), (-1, last_lo)):  # longs: the VWAP of the fall from the last major high
            if anchor is None or (side, anchor) in used or j - anchor > DHN_REACH:
                continue
            a, z = int(b.i0[anchor]), int(b.i1[j]) + 1
            w = W[z] - W[a]
            if not w > 0:
                continue
            vw = (S1[z] - S1[a]) / w
            var = (S2[z] - S2[a]) / w - vw * vw
            if not var > 0:
                continue
            sd = float(np.sqrt(var))
            two, three = vw - side * 2 * sd, vw - side * 3 * sd
            # longs: between the -2 and -3 bands; shorts: at the +2 band or beyond it (as the video says each side)
            was_in = any(((b.l[k] <= two and b.l[k] >= three) or (b.c[k] <= two and b.c[k] >= three)) if side > 0 else
                         (b.h[k] >= two) for k in range(j - 3, j + 1))
            cross = (b.c[j] > kama[j] and b.c[j - 1] <= kama[j - 1]) if side > 0 else (b.c[j] < kama[j] and b.c[j - 1] >= kama[j - 1])
            if was_in and cross:
                stop = float(min(kama[j], b.l[j])) - TICK if side > 0 else float(max(kama[j], b.h[j])) + TICK
                if (float(b.c[j]) - stop) * side > 0 and (vw - float(b.c[j])) * side > 0:
                    out.append(sig(b, j, side, stop, "DHN01_AVWAP_REVERSION_" + ("LONG" if side > 0 else "SHORT"),
                                   target_px=float(vw)))
                    used.add((side, anchor))
    return sorted(out, key=lambda s: (s.k, s.side))


def dhn01_x(m, B, p, cache):
    b = B[60]
    kama = _cached(cache, ("gv_kama", 60), lambda: _kama(b.c))
    return XExits(target_r=None, trail=("level", b, kama, kama))


# ── batch 2 helpers ───────────────────────────────────────────────────────────────────────────────────────────────────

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
    return _cached(cache, ("gv_dvwap", tf), calc)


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


# ═══ SCF-01  Scarface Trades: the 9:30 candle - the first 5-minute candle's high and low; a 1-minute close beyond one
#     side sets the way; on the retest of that side a candle that trades back to it and closes away from it in the
#     trade's colour is the entry; stop past the candle that broke the level, 2R; the first 90 minutes only ═══════════

SCF_LAST = T(11, 0)


def scf01(m, B, p, cache):
    b, b5 = B[1], B[5]
    out = []
    for d in range(m.n_days):
        first = [q for q in _day_bars(b5, d) if _ny(b5, q) == T(9, 30)]
        if not first:
            continue
        H, L = float(b5.h[first[0]]), float(b5.l[first[0]])
        side, kb = 0, -1
        for j in _day_bars(b, d):
            if not (T(9, 35) <= _ny(b, j) < SCF_LAST):
                continue
            c = float(b.c[j])
            if c > H and side != 1:                            # a close above the 9:30 high: the long side (or a flip)
                side, kb = 1, j
                continue
            if c < L and side != -1:
                side, kb = -1, j
                continue
            if side == 0 or j <= kb:
                continue
            lvl = H if side > 0 else L
            touched = (b.l[j] <= lvl) if side > 0 else (b.h[j] >= lvl)
            held = (c > lvl and c > b.o[j]) if side > 0 else (c < lvl and c < b.o[j])
            if touched and held:
                stop = float(b.l[kb]) - TICK if side > 0 else float(b.h[kb]) + TICK
                if (c - stop) * side > 0:
                    out.append(sig(b, j, side, stop, "SCF01_930_RETEST_" + ("LONG" if side > 0 else "SHORT")))
                    break
    return out


def scf01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ JGM-01  Jooviers Gems: Heikin Ashi scalp on 1 minute, 10:00-12:00 New York - the EMA 100 side, a clean pullback
#     of two flat-sided Heikin Ashi candles against it, then a "high-volume" doji (bigger than one of the two candles
#     before it); in at its close, stop past its wick, 1:1 ═══════════════════════════════════════════════════════════

JGM_BODY = 0.30             # A: a doji's body is at most 30% of its range
JGM_WICK = 0.20             # A: and each wick at least 20% of it


def jgm01(m, B, p, cache):
    b = B[1]
    ho, hh, hl, hc = _cached(cache, ("gv_ha_ohlc", 1), lambda: I.ha_ohlc(b))
    ema = _cached(cache, ("gv_ha_ema", 1, 100), lambda: I.ema(hc, 100))
    rng, body = hh - hl, np.abs(hc - ho)
    top, bot = np.maximum(ho, hc), np.minimum(ho, hc)
    out = []
    for j in range(110, len(b.c)):
        if not (_in(b, j, T(10, 0), T(12, 0)) and _fin(ema[j])):
            continue
        r = float(rng[j])
        if not r > 0:
            continue
        doji = body[j] <= JGM_BODY * r and hh[j] - top[j] >= JGM_WICK * r and bot[j] - hl[j] >= JGM_WICK * r
        if not (doji and (r > rng[j - 1] or r > rng[j - 2])):
            continue
        side = 1 if hc[j] > ema[j] else -1 if hc[j] < ema[j] else 0
        if side == 0:
            continue
        if side > 0:
            flat = lambda k: hc[k] < ho[k] and hh[k] - top[k] <= TICK      # red with no upper wick  # noqa: E731
        else:
            flat = lambda k: hc[k] > ho[k] and bot[k] - hl[k] <= TICK      # green with no lower wick  # noqa: E731
        if not any(flat(q) and flat(q - 1) and _same(b, q - 1, j) for q in range(j - 1, j - 4, -1)):
            continue
        stop = float(hl[j]) - TICK if side > 0 else float(hh[j]) + TICK
        if (float(b.c[j]) - stop) * side > 0:
            out.append(sig(b, j, side, stop, "JGM01_HA_DOJI_" + ("LONG" if side > 0 else "SHORT")))
    return out


def jgm01_x(m, B, p, cache):
    return XExits(target_r=1.0)


# ═══ TST-01  Trading Strategy Testing: London breakout - the range of the four hours before London opens; the first
#     30-minute close outside it is traded at once; stop 2 range-widths from the entry, target 3 ═══════════════════

def tst01(m, B, p, cache):
    b = B[30]
    out = []
    for d in range(m.n_days):
        rows = _rows_ny(m, d, T(23, 0), T(3, 0))               # A: London opens 03:00 New York (08:00 London)
        if rows is None or len(rows) < 180:
            continue
        H, L = float(np.max(m.h[rows])), float(np.min(m.l[rows]))
        w = H - L
        if not w > 0:
            continue
        for j in _day_bars(b, d):
            if not (T(3, 0) <= _ny(b, j) < T(11, 0)):
                continue
            c = float(b.c[j])
            side = 1 if c > H else -1 if c < L else 0
            if side:
                out.append(sig(b, j, side, c - side * 2 * w, "TST01_LONDON_BREAKOUT_" + ("LONG" if side > 0 else "SHORT"),
                               info={"stop_dist": 2 * w}))
                break
    return out


def tst01_x(m, B, p, cache):
    return XExits(target_r=1.5)            # 3 range-widths over a 2-width stop


# ═══ RBF-01  RBI Forex: New York session gold - the 06:00-10:00 four-hour candle's high and low; after 10:00 one side
#     is taken; the last fair value gap of the 1-minute leg that took it, closed through by the first candle back into
#     it (an inverse FVG), is the entry; stop past the leg's extreme, 1:3, break-even at 1:1.5 ════════════════════

def rbf01(m, B, p, cache):
    b = B[1]
    ph, pl = _cached(cache, ("gv_fract", 1), lambda: YI.fractals(b, 2))
    out = []
    for d in range(m.n_days):
        rows = _rows_ny(m, d, T(6, 0), T(10, 0))
        if rows is None or len(rows) < 180:
            continue
        H, L = float(np.max(m.h[rows])), float(np.min(m.l[rows]))
        js = [j for j in _day_bars(b, d) if T(10, 0) <= _ny(b, j) < T(14, 0)]
        a0 = int(b.b0[d])
        for side in (1, -1):
            ext_i, state = -1, None
            for j in js:
                new = (b.l[j] < L and (ext_i < 0 or b.l[j] < b.l[ext_i])) if side > 0 else \
                      (b.h[j] > H and (ext_i < 0 or b.h[j] > b.h[ext_i]))
                if new:
                    ext_i, state = j, None                     # the sweep runs on: a new leg
                    continue
                if ext_i < 0 or state == "dead":
                    continue
                if state is None:
                    state = _leg_gap(b, ph if side > 0 else pl, ext_i, j, side, a0) or "dead"
                    if state == "dead":
                        continue
                g_lo, g_hi, kg = state
                if not ((b.h[j] >= g_lo) if side > 0 else (b.l[j] <= g_hi)):
                    continue
                if (b.c[j] > g_hi) if side > 0 else (b.c[j] < g_lo):
                    stop = float(b.l[ext_i]) - TICK if side > 0 else float(b.h[ext_i]) + TICK
                    if (float(b.c[j]) - stop) * side > 0:
                        out.append(sig(b, j, side, stop, "RBF01_SWEEP_IFVG_" + ("LONG" if side > 0 else "SHORT")))
                    break
                state = "dead"                                 # tapped and rejected: not a high-probability entry
    return sorted(out, key=lambda s: (s.k, s.side))


def rbf01_x(m, B, p, cache):
    return XExits(target_r=3.0, be_at_r=1.5)


# ═══ DTR-02  Data Trader: Supertrend (10, 3) with the 200 EMA - a long when the Supertrend is green with price above
#     the EMA (whichever comes second), out when the Supertrend turns red; mirror for shorts ═══════════════════════

def dtr02(m, B, p, cache):
    b = B[15]
    line, dirn = _cached(cache, ("gv_st", 15, 10, 3.0), lambda: YI.supertrend(b, 10, 3.0))
    ema = _cached(cache, ("gv_ema", 15, 200), lambda: I.ema(b.c, 200))
    out = []
    for j in range(210, len(b.c)):
        if not (_in(b, j, T(2, 0), T(15, 0)) and _fin(ema[j], ema[j - 1], line[j])):
            continue
        for side in (1, -1):
            now = dirn[j] == side and (b.c[j] - ema[j]) * side > 0
            before = dirn[j - 1] == side and (b.c[j - 1] - ema[j - 1]) * side > 0
            if now and not before:
                out.append(sig(b, j, side, float(b.c[j]) * (1 - side * CATASTROPHE),
                               "DTR02_SUPERTREND_EMA200_" + ("LONG" if side > 0 else "SHORT")))
    return out


def dtr02_x(m, B, p, cache):
    b = B[15]
    _, dirn = _cached(cache, ("gv_st", 15, 10, 3.0), lambda: YI.supertrend(b, 10, 3.0))
    return XExits(target_r=None, xbars=b, xlong=dirn == -1, xshort=dirn == 1)


# ═══ BBM-01  Bullish Bull Master: VWAP break and retest on gold (5 minutes) - a strong candle closes through the session
#     VWAP, price comes back to it and is rejected, a candle closes beyond the rejection candle: in; stop under the
#     retest's low, 1:2 ════════════════════════════════════════════════════════════════════════════════════════════

BBM_LOOK = 12               # A: the retest within 12 candles of the break
BBM_CHOP = 4                # A: more than 4 VWAP crossings in the last 12 candles = sideways around the VWAP: no trade


def bbm01(m, B, p, cache):
    b = B[5]
    vw = _day_vwap(m, b, cache, 5)
    atr = _atr(b, cache, 5)
    out, free_from = [], 0
    N = len(b.c)
    for j in range(20, N - 2):
        if j < free_from or not (_in(b, j, T(3, 0), T(15, 0)) and _fin(vw[j], atr[j])):
            continue
        d0 = int(b.b0[int(b.day[j])])
        for side in (1, -1):
            body = (b.c[j] - b.o[j]) * side
            if not ((b.o[j] - vw[j]) * side < 0 < (b.c[j] - vw[j]) * side and body >= 0.5 * atr[j]
                    and body >= 0.6 * (b.h[j] - b.l[j])):
                continue
            seg = range(max(d0 + 1, j - 11), j + 1)
            if sum(1 for k in seg if (b.c[k] - vw[k]) * (b.c[k - 1] - vw[k - 1]) < 0) > BBM_CHOP:
                continue
            r = None
            for k in range(j + 1, min(j + 1 + BBM_LOOK, N)):
                if not _same(b, k, j) or not _fin(vw[k]):
                    break
                if (b.c[k] - vw[k]) * side < 0:
                    break                                      # closed back through: the break failed
                touch = (b.l[k] <= vw[k]) if side > 0 else (b.h[k] >= vw[k])
                if touch and (b.c[k] - b.o[k]) * side > 0:
                    r = k
                    break
            if r is None:
                continue
            for y in range(r + 1, min(r + 4, N)):
                if not _same(b, y, r) or (b.c[y] - vw[y]) * side < 0:
                    break
                if (b.c[y] - (b.h[r] if side > 0 else b.l[r])) * side > 0:
                    lo = float(np.min(b.l[r:y + 1])) if side > 0 else float(np.max(b.h[r:y + 1]))
                    stop = lo - TICK if side > 0 else lo + TICK
                    if (float(b.c[y]) - stop) * side > 0 and _in(b, y, T(3, 0), T(15, 0)):
                        out.append(sig(b, y, side, stop, "BBM01_VWAP_RETEST_" + ("LONG" if side > 0 else "SHORT")))
                        free_from = y + 1
                    break
            if free_from > j:
                break
    return out


def bbm01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ HWP-01  HOLD with Priyank: candle range on 4 hours - a 4-hour candle sweeps the previous one's low (high) and closes
#     back inside it; on 15 minutes the break of the high made just before the lowest low is the entry (at once if it
#     already broke); stop past that low; 60% at the previous 4-hour candle's high, stop to entry, the rest at the last
#     4-hour swing high; at least 1:1 to the first target ════════════════════════════════════════════════════════════

def hwp01(m, B, p, cache):
    b4, b = B[240], B[15]
    hs4, ls4 = _pivot_lists(b4, cache, 240)
    ph, pl = _cached(cache, ("gv_fract", 15), lambda: YI.fractals(b, 2))
    out = []
    for q in range(1, len(b4.c)):
        if b4.day[q] != b4.day[q - 1]:
            continue
        for side in (1, -1):
            if side > 0:
                ok = b4.l[q] < b4.l[q - 1] and b4.l[q - 1] < b4.c[q] < b4.h[q - 1]
            else:
                ok = b4.h[q] > b4.h[q - 1] and b4.l[q - 1] < b4.c[q] < b4.h[q - 1]
            if not ok:
                continue
            t1 = float(b4.h[q - 1]) if side > 0 else float(b4.l[q - 1])
            ext = float(b4.l[q]) if side > 0 else float(b4.h[q])
            stop = ext - TICK if side > 0 else ext + TICK
            a15, z15 = _first_tf_bar(b, b4, q), _last_done(b, b4, q)
            if not (0 <= a15 <= z15 < len(b.c)):
                continue
            seg = range(a15, z15 + 1)
            xi = min(seg, key=lambda k: b.l[k]) if side > 0 else max(seg, key=lambda k: b.h[k])
            piv = ph if side > 0 else pl
            sw = next((k for k in range(xi - 1, max(a15 - 16, 0) - 1, -1) if piv[k] and k + 2 <= z15), None)
            if sw is None:
                continue
            lvl = float(b.h[sw]) if side > 0 else float(b.l[sw])
            ent = None
            for k in range(xi + 1, min(z15 + 17, len(b.c))):
                if not _same(b, k, z15):
                    break
                if (b.c[k] - lvl) * side > 0:
                    ent = max(k, z15)                          # broken before the 4-hour close: in at that close
                    break
            if ent is None or not _in(b, ent, T(2, 0), T(15, 0)):
                continue
            entry = float(b.c[ent])
            risk = (entry - stop) * side
            if not risk > 0 or (t1 - entry) * side < risk:
                continue                                       # less than 1:1 to the first target
            t2 = _nearest_beyond(hs4 if side > 0 else ls4, q, t1, side, TICK)
            setup = "HWP01_CANDLE_RANGE_" + ("LONG" if side > 0 else "SHORT")
            if _fin(t2):
                out.append(sig(b, ent, side, stop, setup, target_px=float(t2), info={"partial_px": t1}))
            else:
                out.append(sig(b, ent, side, stop, setup, target_px=t1))
    return sorted(out, key=lambda s: (s.k, s.side))


def hwp01_x(m, B, p, cache):
    return XExits(target_r=None, partial_px=True)


# ═══ TDN-01  Trader DNA: EMA 10 / 30 with Heikin Ashi (1 hour) - higher highs and lows with the EMA 10 over the 30 on
#     4 hours and on 1 hour; after a pullback that touched an EMA the first Heikin Ashi candle of the trend's colour at a
#     higher low: in at its close; stop under the swing low, out at the close of the first opposite candle ═══════════

def tdn01(m, B, p, cache):
    b, b4 = B[60], B[240]
    e10, e30 = (_cached(cache, ("gv_ema", 60, n), lambda n=n: I.ema(b.c, n)) for n in (10, 30))
    f10, f30 = (_cached(cache, ("gv_ema", 240, n), lambda n=n: I.ema(b4.c, n)) for n in (10, 30))
    hv, hi, lv, li, phv, plv = _swings(b, cache, 60)
    gv, _, kv, _, pgv, pkv = _swings(b4, cache, 240)
    ho, hc = _cached(cache, ("gv_ha2", 60), lambda: YI.heikin_ashi(b))
    out = []
    for j in range(40, len(b.c)):
        if not _in(b, j, T(2, 0), T(15, 0)):
            continue
        q = _last_done(b4, b, j)
        if q < 35:
            continue
        for side in (1, -1):
            if not ((hc[j] - ho[j]) * side > 0 and (hc[j - 1] - ho[j - 1]) * side < 0):
                continue
            if not (_fin(hv[j], phv[j], lv[j], plv[j], gv[q], pgv[q], kv[q], pkv[q], e30[j], f30[q])):
                continue
            trend = ((hv[j] - phv[j]) * side > 0 and (lv[j] - plv[j]) * side > 0 and (gv[q] - pgv[q]) * side > 0
                     and (kv[q] - pkv[q]) * side > 0 and (e10[j] - e30[j]) * side > 0 and (f10[q] - f30[q]) * side > 0)
            if not trend:
                continue
            pull = []
            k = j - 1
            while k > 0 and (hc[k] - ho[k]) * side < 0 and len(pull) < 8:
                pull.append(k)
                k -= 1
            bars = pull + [j]
            touched = any((b.l[x] <= max(e10[x], e30[x])) if side > 0 else (b.h[x] >= min(e10[x], e30[x])) for x in bars)
            ext = min(float(b.l[x]) for x in bars) if side > 0 else max(float(b.h[x]) for x in bars)
            start = pull[-1]
            ref = (lv[j] if li[j] < start else plv[j]) if side > 0 else (hv[j] if hi[j] < start else phv[j])
            if not (touched and _fin(ref) and (ext - ref) * side > 0):
                continue
            stop = ext - TICK if side > 0 else ext + TICK
            if (float(b.c[j]) - stop) * side > 0:
                out.append(sig(b, j, side, stop, "TDN01_EMA_HA_" + ("LONG" if side > 0 else "SHORT")))
    return out


def tdn01_x(m, B, p, cache):
    b = B[60]
    ho, hc = _cached(cache, ("gv_ha2", 60), lambda: YI.heikin_ashi(b))
    return XExits(target_r=None, xbars=b, xlong=hc < ho, xshort=hc > ho)


# ═══ TSM-01  The Secret Mindset: the MACD money map - the daily MACD's side of zero, a 4-hour MACD cross far from zero
#     (beyond 0.5) at least two candles old, then a 1-hour histogram flip the same way: in at its close; stop at the
#     recent swing; half at 2R with the stop to break-even, the rest out on the opposite MACD cross (swing) ════════════

TSM_FAR = 0.5               # E: crossovers above +0.5 / below -0.5 (on gold, in dollars)
TSM_AGE = 6                 # A: the 4-hour cross is at most 6 four-hour candles old


def tsm01(m, B, p, cache):
    bd, b4, b = _daily(m, cache), B[240], B[60]
    dl = _cached(cache, ("gv_macd_d",), lambda: I.macd(bd.c))[0]
    l4, s4, _ = _cached(cache, ("gv_macd", 240), lambda: I.macd(b4.c))
    h1 = _cached(cache, ("gv_macd", 60), lambda: I.macd(b.c))[2]
    hv, _, lv, _, _, _ = _swings(b, cache, 60)
    out = []
    for j in range(60, len(b.c)):
        if not _fin(h1[j], h1[j - 1]):
            continue
        for side in (1, -1):
            if not ((h1[j] > 0 >= h1[j - 1]) if side > 0 else (h1[j] < 0 <= h1[j - 1])):
                continue
            dq, q = _last_done(bd, b, j), _last_done(b4, b, j)
            if dq < 35 or q < 40 or not _fin(dl[dq], l4[q], s4[q]):
                continue
            if dl[dq] * side <= 0 or (l4[q] - s4[q]) * side <= 0:
                continue
            c = q
            while c > q - TSM_AGE - 1 and (l4[c - 1] - s4[c - 1]) * side > 0:
                c -= 1
            if not ((l4[c - 1] - s4[c - 1]) * side <= 0 and 2 <= q - c <= TSM_AGE and l4[c] * side >= TSM_FAR):
                continue
            stop = (lv[j] - TICK) if side > 0 else (hv[j] + TICK)
            if not (_fin(stop) and (b.c[j] - stop) * side > 0):
                seg = slice(max(0, j - 10), j + 1)
                stop = float(np.min(b.l[seg])) - TICK if side > 0 else float(np.max(b.h[seg])) + TICK
            if (float(b.c[j]) - stop) * side > 0:
                out.append(sig(b, j, side, float(stop), "TSM01_MACD_STACK_" + ("LONG" if side > 0 else "SHORT")))
    return out


def tsm01_x(m, B, p, cache):
    b = B[60]
    l1, s1, _ = _cached(cache, ("gv_macd", 60), lambda: I.macd(b.c))
    with np.errstate(invalid="ignore"):
        dn = np.r_[False, (l1[1:] < s1[1:]) & (l1[:-1] >= s1[:-1])]
        up = np.r_[False, (l1[1:] > s1[1:]) & (l1[:-1] <= s1[:-1])]
    return XExits(target_r=None, partial_at_r=2.0, xbars=b, xlong=dn, xshort=up, x_from_r=2.0)


# ═══ TST-02  Trading Strategy Testing: daily pivots with RSI 80 / 20 (15 minutes) - RSI at 80 sells (20 buys) with a
#     stop order at the next candle's low (high); stop at the nearest pivot level beyond (the next one when it is very
#     close), 1.2R ═══════════════════════════════════════════════════════════════════════════════════════════════════

TST2_NEAR = 0.5             # A: a pivot level within half an ATR of the entry is "very close"


def tst02(m, B, p, cache):
    b = B[15]
    bd = _daily(m, cache)
    rsi = _cached(cache, ("gv_rsi", 15, 14), lambda: I.rsi(b.c, 14))
    atr = _atr(b, cache, 15)
    out = []
    N = len(b.c)
    for j in range(20, N - 2):
        if not (_in(b, j, T(2, 0), T(15, 0)) and _fin(rsi[j], rsi[j - 1])):
            continue
        side = -1 if rsi[j] >= 80 > rsi[j - 1] else 1 if rsi[j] <= 20 < rsi[j - 1] else 0
        n = j + 1
        if not side or not _same(b, n, j) or not _fin(atr[n]):
            continue
        d = int(b.day[n])
        if d < 1:
            continue
        lv = _tv_pivots(float(bd.h[d - 1]), float(bd.l[d - 1]), float(bd.c[d - 1]))
        trig = float(b.l[n]) - TICK if side < 0 else float(b.h[n]) + TICK
        beyond = sorted((x for x in lv if (x - trig) * (-side) > 0), key=lambda x: abs(x - trig))
        if not beyond:
            continue
        stop = beyond[1] if abs(beyond[0] - trig) < TST2_NEAR * atr[n] and len(beyond) > 1 else beyond[0]
        stop = stop + TICK if side < 0 else stop - TICK
        nxt = [x for x in range(n + 1, min(n + 3, N)) if _same(b, x, n)]
        if nxt:
            out.append(sig(b, n, side, float(stop), "TST02_PIVOT_RSI_" + ("SHORT" if side < 0 else "LONG"),
                           entry_stop=trig, expire_k=int(b.i1[nxt[-1]])))
    return out


def tst02_x(m, B, p, cache):
    return XExits(target_r=1.2)


# ═══ TGG-01  Tanisha Garg: the 20 EMA scalp (5 minutes) - a green candle closes up through the EMA, one of the next two
#     candles is red without closing back under it, a stop order at that red candle's high; her stop is a close under
#     the EMA (no entry if that comes first), her target 1:3 of the entry's distance to the EMA ═══════════════════════

TGG_WAIT = 6                # A: the stop order waits at most 6 candles


def tgg01(m, B, p, cache):
    b = B[5]
    ema = _cached(cache, ("gv_ema", 5, 20), lambda: I.ema(b.c, 20))
    out = []
    N = len(b.c)
    j = 25
    while j < N - 2:
        if not (_in(b, j, T(2, 0), T(15, 0)) and _fin(ema[j], ema[j - 1])):
            j += 1
            continue
        nxt_j = j + 1
        for side in (1, -1):
            cross = ((b.c[j] - ema[j]) * side > 0 and (b.c[j] - b.o[j]) * side > 0
                     and ((b.o[j] - ema[j]) * side < 0 or (b.c[j - 1] - ema[j - 1]) * side <= 0))
            if not cross:
                continue
            r = None
            for k in (j + 1, j + 2):
                if k >= N or not _same(b, k, j) or not _fin(ema[k]) or (b.c[k] - ema[k]) * side <= 0:
                    break
                if (b.c[k] - b.o[k]) * side < 0:
                    r = k
                    break
            if r is None:
                continue
            trig = float(b.h[r]) + TICK if side > 0 else float(b.l[r]) - TICK
            last = r
            for k in range(r + 1, min(r + 1 + TGG_WAIT, N)):
                if not _same(b, k, r):
                    break
                last = k
                if (b.c[k] - ema[k]) * side <= 0:
                    break                                      # her stop came first: the order is cancelled at this close
            ref = float(ema[r])
            dist = (trig - ref) * side
            if last == r or not dist > 0:
                continue
            hard = (min(float(b.l[j]), float(b.l[r]), ref) - TICK) if side > 0 else (max(float(b.h[j]), float(b.h[r]), ref) + TICK)
            out.append(sig(b, r, side, hard, "TGG01_EMA20_" + ("LONG" if side > 0 else "SHORT"), entry_stop=trig,
                           expire_k=int(b.i1[last]), target_px=float(trig + side * 3 * dist)))
            nxt_j = r + 1
            break
        j = nxt_j
    return out


def tgg01_x(m, B, p, cache):
    b = B[5]
    ema = _cached(cache, ("gv_ema", 5, 20), lambda: I.ema(b.c, 20))
    with np.errstate(invalid="ignore"):
        return XExits(target_r=None, xbars=b, xlong=b.c < ema, xshort=b.c > ema)


# ═══ FSE-01  Forex Strategy Explorer: 1-minute Parabolic SAR with Williams %R (140) - %R leaves the -95 (-5) zone, then
#     the SAR flips under (over) price and the candle has the trade's colour: in at its close; stop at the SAR, 1:1.5 ══

FSE_WAIT = 30               # A: the SAR flip within 30 candles of %R leaving the zone


def fse01(m, B, p, cache):
    b = B[1]
    sar, tr = _cached(cache, ("gv_psar", 1), lambda: I.psar(b, 0.02, 0.2))
    wr = _cached(cache, ("gv_wr", 1, 140), lambda: _wr(b, 140))
    out = []
    armed = {1: -1, -1: -1}
    for j in range(150, len(b.c)):
        if not _fin(wr[j], wr[j - 1]):
            continue
        if wr[j] < -95:
            armed[1] = -1
        if wr[j] > -5:
            armed[-1] = -1
        if wr[j - 1] < -95 <= wr[j]:
            armed[1] = j
        if wr[j - 1] > -5 >= wr[j]:
            armed[-1] = j
        if not _in(b, j, T(2, 0), T(15, 0)):
            continue
        for side in (1, -1):
            u = armed[side]
            if u < 0 or j - u > FSE_WAIT or not _same(b, u, j) or tr[j] != side:
                continue
            f = j
            while f > u and tr[f - 1] == side and j - f < 3:
                f -= 1
            if not (f >= u and tr[f] == side and tr[f - 1] == -side):
                continue
            if any((b.c[x] - b.o[x]) * side > 0 for x in range(f, j)) or (b.c[j] - b.o[j]) * side <= 0:
                continue
            stop = float(sar[j]) - side * TICK
            if _fin(stop) and (float(b.c[j]) - stop) * side > 0:
                out.append(sig(b, j, side, stop, "FSE01_PSAR_WPR_" + ("LONG" if side > 0 else "SHORT")))
                armed[side] = -1
    return out


def fse01_x(m, B, p, cache):
    return XExits(target_r=1.5)


# ═══ TIQ-01  TradeIQ: Supertrend with CCI (5 minutes) - price on the Supertrend's side, a pullback that takes the CCI
#     beyond -100 (+100) and back, then a candle of the trend's colour closing past the body of the last opposite
#     candle: in; stop just beyond the Supertrend line, 1.5R ══════════════════════════════════════════════════════════

def tiq01(m, B, p, cache):
    b = B[5]
    line, dirn = _cached(cache, ("gv_st", 5, 10, 3.0), lambda: YI.supertrend(b, 10, 3.0))
    cci = _cached(cache, ("gv_cci", 5, 20), lambda: _cci(b, 20))
    atr = _atr(b, cache, 5)
    out, used = [], set()
    for j in range(30, len(b.c)):
        if not (_in(b, j, T(2, 0), T(15, 0)) and _fin(line[j], atr[j])):
            continue
        for side in (1, -1):
            if dirn[j] != side or (b.c[j] - b.o[j]) * side <= 0:
                continue
            x = next((k for k in range(j, j - 6, -1) if _fin(cci[k], cci[k - 1]) and
                      ((cci[k] > -100 >= cci[k - 1]) if side > 0 else (cci[k] < 100 <= cci[k - 1]))), None)
            if x is None or (side, x) in used or not _same(b, x - 1, j) or any(dirn[k] != side for k in range(x - 1, j + 1)):
                continue
            r = next((k for k in range(j - 1, j - 11, -1) if (b.c[k] - b.o[k]) * side < 0), None)
            if r is None:
                continue
            edge = max(b.o[r], b.c[r]) if side > 0 else min(b.o[r], b.c[r])
            if (b.c[j] - edge) * side <= 0:
                continue
            stop = float(line[j]) - side * 0.1 * float(atr[j])
            if (float(b.c[j]) - stop) * side > 0:
                out.append(sig(b, j, side, stop, "TIQ01_SUPERTREND_CCI_" + ("LONG" if side > 0 else "SHORT")))
                used.add((side, x))
    return out


def tiq01_x(m, B, p, cache):
    return XExits(target_r=1.5)


# ═══ TDN-02  Trader DNA: the MADX Cobra (1 hour) - SMA 200 bands of the highs and lows, EMA 10 bands of the highs and
#     lows, ADX (5); beyond the 200 zone a close out of the 10 zone with ADX over 40: in; stop on the 10 zone's far
#     side, out on a close on its far side ═══════════════════════════════════════════════════════════════════════════

def _madx(b):
    return I.sma(b.h, 200), I.sma(b.l, 200), I.ema(b.h, 10), I.ema(b.l, 10), I.adx(b, 5)[0]


def tdn02(m, B, p, cache):
    b = B[60]
    s_h, s_l, e_h, e_l, ax = _cached(cache, ("gv_madx", 60), lambda: _madx(b))
    out = []
    for j in range(210, len(b.c)):
        if not (_in(b, j, T(2, 0), T(15, 0)) and _fin(s_h[j], s_l[j], e_h[j], e_l[j], e_h[j - 1], e_l[j - 1], ax[j])):
            continue
        if ax[j] <= 40:
            continue
        for side in (1, -1):
            if side > 0:
                ok = b.c[j] > s_h[j] and b.c[j] > e_h[j] and b.c[j - 1] <= e_h[j - 1]
                stop = float(e_l[j]) - TICK
            else:
                ok = b.c[j] < s_l[j] and b.c[j] < e_l[j] and b.c[j - 1] >= e_l[j - 1]
                stop = float(e_h[j]) + TICK
            if ok and (float(b.c[j]) - stop) * side > 0:
                out.append(sig(b, j, side, stop, "TDN02_MADX_COBRA_" + ("LONG" if side > 0 else "SHORT")))
    return out


def tdn02_x(m, B, p, cache):
    b = B[60]
    s_h, s_l, e_h, e_l, ax = _cached(cache, ("gv_madx", 60), lambda: _madx(b))
    with np.errstate(invalid="ignore"):
        return XExits(target_r=None, xbars=b, xlong=b.c < e_l, xshort=b.c > e_h)


# ═══ TPR-01  Trade Pro: Ichimoku - a close beyond the cloud with the cloud 26 periods ahead of that colour, the conversion
#     line beyond the baseline and the lagging span beyond the cloud: in at the close where all four agree; stop just
#     past the cloud, 2R ══════════════════════════════════════════════════════════════════════════════════════════

def tpr01(m, B, p, cache):
    b = B[15]
    tk, kj, ca, cb = _cached(cache, ("gv_ichi", 15), lambda: I.ichimoku(b.h, b.l, b.c))
    a_now = (tk + kj) / 2                                      # the spans as computed now (plotted 26 bars ahead)
    b_now = _cached(cache, ("gv_ichi_b", 15), lambda: (I.highest(b.h, 52) + I.lowest(b.l, 52)) / 2)

    def ok(j, side):
        if j < 27 or not _fin(ca[j], cb[j], tk[j], kj[j], a_now[j], b_now[j], ca[j - 26], cb[j - 26]):
            return False
        if side > 0:
            return (b.c[j] > max(ca[j], cb[j]) and a_now[j] > b_now[j] and tk[j] > kj[j]
                    and b.c[j] > max(ca[j - 26], cb[j - 26]))
        return (b.c[j] < min(ca[j], cb[j]) and a_now[j] < b_now[j] and tk[j] < kj[j]
                and b.c[j] < min(ca[j - 26], cb[j - 26]))

    out = []
    for j in range(110, len(b.c)):
        if not _in(b, j, T(2, 0), T(15, 0)):
            continue
        for side in (1, -1):
            if ok(j, side) and not ok(j - 1, side):
                stop = (min(ca[j], cb[j]) - TICK) if side > 0 else (max(ca[j], cb[j]) + TICK)
                if (float(b.c[j]) - stop) * side > 0:
                    out.append(sig(b, j, side, float(stop), "TPR01_ICHIMOKU_" + ("LONG" if side > 0 else "SHORT")))
    return out


def tpr01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ TED-01  Trading Edge (PhonePe): the EMA 8 / 9 crossing the EMA 21 / 22 (15 minutes) with RSI beyond 60 (40) on
#     the 200 EMA's side: in; stop at the Bollinger (21, 1) band, 1:6, out early when the 8 crosses back over the 21 ═

def ted01(m, B, p, cache):
    b = B[15]
    e = {n: _cached(cache, ("gv_ema", 15, n), lambda n=n: I.ema(b.c, n)) for n in (8, 9, 21, 22, 200)}
    rsi = _cached(cache, ("gv_rsi", 15, 14), lambda: I.rsi(b.c, 14))
    _, up, lo = _cached(cache, ("gv_bb2", 15, 21, 1.0), lambda: YI.bollinger(b.c, 21, 1.0))

    def aligned(j, side):
        if side > 0:
            return min(e[8][j], e[9][j]) > max(e[21][j], e[22][j])
        return max(e[8][j], e[9][j]) < min(e[21][j], e[22][j])

    out = []
    for j in range(210, len(b.c)):
        if not (_in(b, j, T(2, 0), T(15, 0)) and _fin(e[200][j], rsi[j], up[j], lo[j], e[8][j - 1], e[22][j - 1])):
            continue
        for side in (1, -1):
            if not (aligned(j, side) and not aligned(j - 1, side)):
                continue
            if not ((rsi[j] > 60) if side > 0 else (rsi[j] < 40)) or (b.c[j] - e[200][j]) * side <= 0:
                continue
            stop = float(lo[j]) - TICK if side > 0 else float(up[j]) + TICK
            if (float(b.c[j]) - stop) * side > 0:
                out.append(sig(b, j, side, stop, "TED01_EMA_RSI_" + ("LONG" if side > 0 else "SHORT")))
    return out


def ted01_x(m, B, p, cache):
    b = B[15]
    e8 = _cached(cache, ("gv_ema", 15, 8), lambda: I.ema(b.c, 8))
    e21 = _cached(cache, ("gv_ema", 15, 21), lambda: I.ema(b.c, 21))
    with np.errstate(invalid="ignore"):
        return XExits(target_r=6.0, xbars=b, xlong=e8 < e21, xshort=e8 > e21)


# ═══ SKM-01  Straight Kim: the double Bollinger breakout on 1 minute - Bollinger (20, 2) on the close and (4, 4) on the
#     open; in the first two hours after the Asian, European or US open a candle closing beyond both bands at once: in
#     on the next candle; stop at the candle's far end, 1:2, break-even at 1:1 (again after a stop-out) ═══════════════

SKM_SESSIONS = ((T(19, 0), T(21, 0)), (T(3, 0), T(5, 0)), (T(9, 30), T(11, 30)))   # A: Tokyo, London, New York stocks


def skm01(m, B, p, cache):
    b = B[1]
    _, u1, l1 = _cached(cache, ("gv_bb2", 1, 20, 2.0), lambda: YI.bollinger(b.c, 20, 2.0))
    _, u2, l2 = _cached(cache, ("gv_bbo", 1, 4, 4.0), lambda: YI.bollinger(b.o, 4, 4.0))
    out = []
    for j in range(25, len(b.c)):
        t = _ny(b, j)
        if not any(a <= t < z for a, z in SKM_SESSIONS) or not _fin(u1[j], u2[j], l1[j], l2[j], u1[j - 1], u2[j - 1],
                                                                     l1[j - 1], l2[j - 1]):
            continue
        for side in (1, -1):
            if side > 0:
                now, before = b.c[j] > max(u1[j], u2[j]), b.c[j - 1] > max(u1[j - 1], u2[j - 1])
                stop = float(b.l[j]) - TICK
            else:
                now, before = b.c[j] < min(l1[j], l2[j]), b.c[j - 1] < min(l1[j - 1], l2[j - 1])
                stop = float(b.h[j]) + TICK
            if now and not before and (float(b.c[j]) - stop) * side > 0:
                out.append(sig(b, j, side, stop, "SKM01_DOUBLE_BB_" + ("LONG" if side > 0 else "SHORT")))
    return out


def skm01_x(m, B, p, cache):
    return XExits(target_r=2.0, be_at_r=1.0)
