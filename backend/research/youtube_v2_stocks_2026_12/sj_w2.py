"""List J block J2 (channels 26-50: Stock Burner, FYERS, Upstox, Angel One, LearnApp, 5paisa, Kotak, HDFC securities,
ICICI Direct, Pivot Call, Sunil Minglani, Kunal Saraogi, NK Stock Talk, Sagar Sinha, Day Trader Telugu 2.0, Trading
Panthulu, Trade Achievers, Fortune Talks, Chennai Trading Academy, The Simple Trade, Smart Trader, marketfeed Malayalam,
marketfeed Telugu, Sharique Samsudheen, Tamil Stock Market): the coded stock-intraday methods. The A-rules of each card
(cards/<video>.txt) are this code; the E-rules are quoted there. Signals use completed candles only; nothing reads a
candle after the one it signals on; the previous session comes from index d - 1.

Speed: the desk runs every book over about 275 stocks x 56 sessions in one pass, so conditions are computed as numpy
arrays once per stock and the per-day loops only visit candidate candles."""

from __future__ import annotations

import numpy as np
from numpy.lib.stride_tricks import sliding_window_view as _sw

import sj_lib as L
from sj_lib import T, Limits, XExits, ctx, ema, green, red, rsi, sig, sma, sorted_out, body, rng, I, YI, Z  # noqa: F401

LAST = T(14, 45)                     # no new entry after a candle ending 14:45 unless the video says otherwise


# ── shared pieces ───────────────────────────────────────────────────────────────────────────────────────────────

def _end(b, j) -> int:
    """IST minute at which candle j ends."""
    return int(b.ist0[j]) + int(b.tf)


def _tmask(b, start: int = T(9, 20), last: int = LAST):
    """Candles starting at or after `start` and ending by `last` (IST)."""
    ist0 = np.asarray(b.ist0, np.int64)
    return (ist0 >= start) & (ist0 + int(b.tf) <= last)


def _prior(x, n: int, how: str):
    """max / min / sum of x over the n candles BEFORE each candle (NaN for the first n)."""
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    if len(x) > n:
        out[n:] = getattr(_sw(x[:-1], n), how)(axis=1)
    return out


def _roll(x, n: int, how: str):
    """max / min of x over the n candles ending with each candle (itself included)."""
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = getattr(_sw(x, n), how)(axis=1)
    return out


def _lag(x, k: int):
    """x[j - k] at each j (NaN for the first k)."""
    x = np.asarray(x, float)
    out = np.full(len(x), np.nan)
    if len(x) > k:
        out[k:] = x[:-k]
    return out


def _gt(a, b):
    """a > b with NaN as False."""
    with np.errstate(invalid="ignore"):
        return np.nan_to_num(np.asarray(a, float) > np.asarray(b, float), nan=False).astype(bool)


def _lt(a, b):
    with np.errstate(invalid="ignore"):
        return np.nan_to_num(np.asarray(a, float) < np.asarray(b, float), nan=False).astype(bool)


def _first(mask, a: int, z: int):
    """The first index in a..z-1 where mask is True, or None."""
    idx = np.flatnonzero(mask[a:z])
    return a + int(idx[0]) if len(idx) else None


def _first_rel(mask_slice, a: int):
    """The first index where a day's mask slice (starting at index a) is True, or None."""
    idx = np.flatnonzero(mask_slice)
    return a + int(idx[0]) if len(idx) else None


def _power_mask(b, ravg, side: int, wick: float = 0.10):
    """Kirti Agrawal's power candle: a bull candle opening at (near) its low and closing at (near) its high (open and
    close within `wick` of the range from its ends), its range at least the mean range of the 20 candles before."""
    r = b.h - b.l
    ok = (r > 0) & _gt(r + 1e-12, ravg)
    if side > 0:
        return ok & (b.c > b.o) & (b.o - b.l <= wick * r) & (b.h - b.c <= wick * r)
    return ok & (b.c < b.o) & (b.h - b.o <= wick * r) & (b.c - b.l <= wick * r)


# ═══ J27-02 FYERS: 11:00-11:15 NIFTY range breakout confirmed by EMA 21 and Supertrend (one-minute), 92 points ═══════

def j27_02(m, B, p, cache):
    b = B[1]
    e21 = ema(b.c, 21)
    _, sdir = YI.supertrend(b, 10, 3.0)
    tm = _tmask(b, T(11, 15))
    ist0 = np.asarray(b.ist0, np.int64)
    out = []
    for d in range(m.n_days):
        a, z = int(b.b0[d]), int(b.b1[d])
        in_rng = (ist0[a:z] >= T(11, 0)) & (ist0[a:z] < T(11, 15))
        if int(in_rng.sum()) != 15:
            continue
        hi, lo = float(np.max(b.h[a:z][in_rng])), float(np.min(b.l[a:z][in_rng]))
        c = b.c[a:z]
        up = tm[a:z] & (c > hi) & _gt(c, e21[a:z]) & (sdir[a:z] == 1)
        dn = tm[a:z] & (c < lo) & _lt(c, e21[a:z]) & (sdir[a:z] == -1)
        j = _first_rel(up | dn, a)
        if j is None:
            continue
        px = float(b.c[j])
        if up[j - a]:
            out.append(sig(b, j, 1, px - 92.0, "J2702_RANGE_EMA_ST_LONG", info={"stop_dist": 92.0}))
        else:
            out.append(sig(b, j, -1, px + 92.0, "J2702_RANGE_EMA_ST_SHORT", info={"stop_dist": 92.0}))
    return sorted_out(out)


def j27_02_x(m, B, p, cache):
    return XExits(target_r=None, target_abs=92.0)


# ═══ J27-04 FYERS (Kirti Agrawal): power candle beyond the previous day's high / low, SMA 21/55/200 rising, 2R ══════

NEAR_MA = 0.003                      # "always buy at and near the moving averages": the candle within 0.3% of the MA (ours)


def j27_04(m, B, p, cache):
    if m.name not in L.NIFTY50:                          # her watchlist: the NIFTY's heaviest stocks
        return []
    b = B[5]
    cx = ctx(m, B, 5, cache)
    s21, s55, s200 = cx.sma(21), cx.sma(55), cx.sma(200)
    ravg = cx.range_avg(20)
    tm = _tmask(b)
    rise = _gt(s21, _lag(s21, 3)) & _gt(s55, _lag(s55, 3)) & _gt(s200, _lag(s200, 3))
    fall = _lt(s21, _lag(s21, 3)) & _lt(s55, _lag(s55, 3)) & _lt(s200, _lag(s200, 3))
    above = _gt(b.c, np.fmax(np.fmax(s21, s55), s200))
    below = _lt(b.c, np.fmin(np.fmin(s21, s55), s200))
    base_l = tm & _power_mask(b, ravg, 1) & rise & above
    base_s = tm & _power_mask(b, ravg, -1) & fall & below
    out = []
    for d in range(1, m.n_days):
        pd = L.prev_hlc(m, d)
        if pd is None:
            continue
        PH, PL = pd[0], pd[1]
        a, z = int(b.b0[d]), int(b.b1[d])
        c = b.c[a:z]
        stop_l = np.minimum(PH, s21[a:z]) * (1 - 0.001)
        stop_s = np.maximum(PL, s21[a:z]) * (1 + 0.001)
        near_l = ~_gt(b.l[a:z], s21[a:z] * (1 + NEAR_MA))      # the long candle starts at / near the 21 SMA
        near_s = ~_lt(b.h[a:z], s21[a:z] * (1 - NEAR_MA))
        lm = base_l[a:z] & (c > PH) & _lt(stop_l, c) & near_l
        sm = base_s[a:z] & (c < PL) & _gt(stop_s, c) & near_s
        j = _first_rel(lm | sm, a)
        if j is None:
            continue
        if lm[j - a]:
            out.append(sig(b, j, 1, float(stop_l[j - a]), "J2704_POWER_PDH_LONG"))
        else:
            out.append(sig(b, j, -1, float(stop_s[j - a]), "J2704_POWER_PDL_SHORT"))
    return sorted_out(out)


def j27_04_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J27-05 FYERS (Kirti Agrawal): bull power candle at the previous day's low, stop under the 200 SMA, 2R (long) ═════

def j27_05(m, B, p, cache):
    if m.name not in L.NIFTY50:                          # her watchlist: the NIFTY's heaviest stocks
        return []
    b = B[5]
    cx = ctx(m, B, 5, cache)
    s200 = cx.sma(200)
    ravg = cx.range_avg(20)
    base = _tmask(b) & _power_mask(b, ravg, 1) & _gt(b.c, s200) & ~_gt(b.l, s200 * (1 + NEAR_MA))
    stop = np.fmin(s200, b.l) * (1 - 0.001)
    out = []
    for d in range(1, m.n_days):
        pd = L.prev_hlc(m, d)
        if pd is None:
            continue
        PL = pd[1]
        a, z = int(b.b0[d]), int(b.b1[d])
        j = _first_rel(base[a:z] & (b.l[a:z] <= PL * 1.001) & (b.c[a:z] > PL) & _lt(stop[a:z], b.c[a:z]), a)
        if j is not None:
            out.append(sig(b, j, 1, float(stop[j]), "J2705_POWER_PDL_SUPPORT_LONG"))
    return sorted_out(out)


def j27_05_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J27-06 FYERS (Kirti Agrawal): Camarilla reversal at L3 / H3 inside the zone, stop past L4 / H4, target H3 / L3 ═══

def _cam(m, d):
    pd = L.prev_hlc(m, d)
    return None if pd is None else L.camarilla(pd[0], pd[1], pd[2])


def j27_06(m, B, p, cache):
    if m.name not in L.NIFTY50:                          # her Camarilla watchlist: the NIFTY's top 10
        return []
    b = B[5]
    tm = _tmask(b)
    up, dn = b.c > b.o, b.c < b.o
    out = []
    for d in range(1, m.n_days):
        cam = _cam(m, d)
        a, z = int(b.b0[d]), int(b.b1[d])
        if cam is None or z <= a or int(b.ist0[a]) != L.NSE_OPEN:
            continue
        H3, L3, H4, L4 = cam["H3"], cam["L3"], cam["H4"], cam["L4"]
        if not (L3 < float(b.o[a]) < H3):
            continue
        lm = tm[a:z] & (b.l[a:z] <= L3) & (b.c[a:z] > L3) & up[a:z]
        sm = tm[a:z] & (b.h[a:z] >= H3) & (b.c[a:z] < H3) & dn[a:z]
        for j in a + np.flatnonzero(lm | sm):            # in order: a side against NIFTY is skipped, not the day
            side = 1 if lm[j - a] else -1
            if _nifty_side(p, m, b, j) != side:          # only with the market's direction (NIFTY vs its previous close)
                continue
            if side > 0:
                out.append(sig(b, j, 1, L4 * (1 - 0.001), "J2706_CAM_L3_REVERSAL_LONG", target_px=H3 * (1 - 0.001)))
            else:
                out.append(sig(b, j, -1, H4 * (1 + 0.001), "J2706_CAM_H3_REVERSAL_SHORT", target_px=L3 * (1 + 0.001)))
            break
    return sorted_out(out)


def j27_06_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ J27-07 FYERS (Kirti Agrawal): Camarilla breakout, first close beyond H4 / L4, stop past H3 / L3, target H5 / L5 ═══

NEAR_LVL = 0.005                     # "moving averages near the level = a real breakout": the 20 SMA within 0.5% (ours)


def j27_07(m, B, p, cache):
    if m.name not in L.NIFTY50:                          # her Camarilla watchlist: the NIFTY's top 10
        return []
    b = B[5]
    tm = _tmask(b)
    pc = _lag(b.c, 1)
    s20 = ctx(m, B, 5, cache).sma(20)
    out = []
    for d in range(1, m.n_days):
        cam = _cam(m, d)
        if cam is None or "H5" not in cam:
            continue
        H3, L3, H4, L4, H5, L5 = cam["H3"], cam["L3"], cam["H4"], cam["L4"], cam["H5"], cam["L5"]
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 2:
            continue
        c, cp, s = b.c[a:z], pc[a:z], s20[a:z]
        lm = tm[a:z] & (c > H4) & ~_gt(cp, H4) & _lt(np.abs(s - H4), NEAR_LVL * H4)
        sm = tm[a:z] & (c < L4) & ~_lt(cp, L4) & _lt(np.abs(s - L4), NEAR_LVL * L4)
        lm[0] = sm[0] = False                                 # the first candle has no candle before it today
        for j in a + np.flatnonzero(lm | sm):            # in order: a side against NIFTY is skipped, not the day
            side = 1 if lm[j - a] else -1
            if _nifty_side(p, m, b, j) != side:          # only with the market's direction (NIFTY vs its previous close)
                continue
            if side > 0 and H5 * (1 - 0.001) > b.c[j]:
                out.append(sig(b, j, 1, H3 * (1 - 0.001), "J2707_CAM_H4_BREAK_LONG", target_px=H5 * (1 - 0.001)))
                break
            if side < 0 and L5 * (1 + 0.001) < b.c[j]:
                out.append(sig(b, j, -1, L3 * (1 + 0.001), "J2707_CAM_L4_BREAK_SHORT", target_px=L5 * (1 + 0.001)))
                break
    return sorted_out(out)


def j27_07_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ J28-01 Upstox: daily breakout of a swing high on rising volume, low-volume retest, buy above the retest day ═══════

def _swing_hi(h, n=2):
    """True at bar i when h[i] is above the n highs before it and not below the n after it (known at bar i + n)."""
    h = np.asarray(h, float)
    f = np.zeros(len(h), bool)
    if len(h) > 2 * n:
        left = _prior(h, n, "max")
        right = np.full(len(h), np.nan)
        right[:len(h) - n] = _sw(h[1:], n).max(axis=1)
        f = _gt(h, left) & ~_lt(h, right) & np.isfinite(right)
    return f


def _daily_shares(m, b):
    """Shares traded per daily bar: the NSE daily rows carry traded value (rupees), not volume."""
    val = getattr(m, "value", None)
    if val is None:
        return None
    with np.errstate(invalid="ignore", divide="ignore"):
        return np.where(b.c > 0, np.asarray(val, float) / b.c, np.nan)


def j28_01(m, B, p, cache):
    b = B[1]
    v = _daily_shares(m, b)
    if v is None:
        return []
    sh = _swing_hi(b.h, 2)
    n = len(b.c)
    out = []
    lvl = None                      # the latest confirmed swing high not yet closed above
    pend = None                     # (level, breakout bar, breakout volume) waiting for its retest
    for j in range(3, n):
        if sh[j - 2]:
            lvl = float(b.h[j - 2])             # confirmed by bars j-1 and j
        if pend is not None:
            lv, jb, vb = pend
            if j > jb + 10:
                pend = None
            elif b.l[j] <= lv * 1.002 and b.c[j] > lv * 0.995 and v[j] < vb:
                out.append(sig(b, j, 1, float(b.l[j]) * 0.999, "J2801_BREAKOUT_RETEST_LONG",
                               entry_stop=float(b.h[j]) * 1.001, expire_k=int(b.i1[min(j + 5, n - 1)])))
                pend = None
        if lvl is not None and b.c[j] > lvl and b.c[j - 1] <= lvl:
            if v[j] > v[j - 1]:
                pend = (lvl, j, float(v[j]))
            lvl = None
    return sorted_out(out)


def j28_01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J28-02 / J28-03 Upstox (Amit Goel): VWAP and its standard-deviation bands ══════════════════════════════════════

def _vwap_sd(m, b, cache):
    """Session VWAP and its volume-weighted standard deviation at each candle of b (typical price, real volume),
    from the session's first candle to the candle itself."""
    key = ("j2_vwsd", int(b.tf), id(b))
    if key not in cache:
        v = L.bar_vol(m, b, cache)
        tp = (b.h + b.l + b.c) / 3
        vw = np.full(len(tp), np.nan)
        sd = np.full(len(tp), np.nan)
        for d in range(m.n_days):
            a, z = int(b.b0[d]), int(b.b1[d])
            if z <= a:
                continue
            cv = np.cumsum(v[a:z])
            cpv = np.cumsum(v[a:z] * tp[a:z])
            cpv2 = np.cumsum(v[a:z] * tp[a:z] ** 2)
            ok = cv > 0
            safe = np.where(ok, cv, 1.0)
            mu = np.where(ok, cpv / safe, np.nan)
            var = np.where(ok, cpv2 / safe - mu ** 2, np.nan)
            vw[a:z] = mu
            sd[a:z] = np.sqrt(np.maximum(var, 0.0))
        cache[key] = (vw, sd)
    return cache[key]


def _pullback(trend, touch, broken, a: int, z: int):
    """The first touch after a trend candle of the day, with no close through the VWAP (broken) between them; after
    such a close a new trend candle is needed. The touch candle's index, or None."""
    t = _first(trend, a, z)
    while t is not None:
        nxt = None
        for k in range(t + 1, z):
            if touch[k]:
                return k
            if broken[k]:                                # the trend ended: wait for a new trend candle
                nxt = _first(trend, k + 1, z)
                break
        t = nxt
    return None


def j28_02(m, B, p, cache):
    b = B[5]
    vw, sd = _vwap_sd(m, b, cache)
    v = L.bar_vol(m, b, cache)
    va = I.mean_prev(v, 20)
    tm = _tmask(b, T(9, 30))
    spike = _gt(va, 0) & _gt(v + 1e-9, 1.5 * va)
    up_tr = tm & _gt(b.c, vw + sd) & spike
    dn_tr = tm & _lt(b.c, vw - sd) & spike
    up_touch = tm & _lt(b.l, vw * 1.001 + 1e-12) & _gt(b.c, vw)
    dn_touch = tm & _gt(b.h, vw * 0.999 - 1e-12) & _lt(b.c, vw)
    below, above = _lt(b.c, vw), _gt(b.c, vw)
    out = []
    for d in range(m.n_days):
        a, z = int(b.b0[d]), int(b.b1[d])
        jl = _pullback(up_tr, up_touch, below, a, z)
        js = _pullback(dn_tr, dn_touch, above, a, z)
        if jl is not None and (js is None or jl < js):
            j = jl                                       # protective stop for sizing only: the exit is a close below VWAP
            out.append(sig(b, j, 1, min(float(b.l[j]), float(vw[j] - sd[j])) * 0.999, "J2802_VWAP_PULLBACK_LONG",
                           target_px=float(vw[j] + 2 * sd[j]), info={"partial_px": float(vw[j] + sd[j])}))
        elif js is not None:
            j = js
            out.append(sig(b, j, -1, max(float(b.h[j]), float(vw[j] + sd[j])) * 1.001, "J2802_VWAP_PULLBACK_SHORT",
                           target_px=float(vw[j] - 2 * sd[j]), info={"partial_px": float(vw[j] - sd[j])}))
    return sorted_out(out)


def j28_02_x(m, B, p, cache):
    b = B[5]
    vw, _ = _vwap_sd(m, b, cache)
    return XExits(target_r=None, partial_px=True, partial_be=True, xbars=b, xlong=_lt(b.c, vw), xshort=_gt(b.c, vw))


def _j2803_sigs(m, B, cache):
    """J28-03's signals: (signal candle, side, stop), one a day at most."""
    b = B[5]
    key = ("j2803", int(b.tf), id(b))
    if key in cache:
        return cache[key]
    vw, sd = _vwap_sd(m, b, cache)
    v = L.bar_vol(m, b, cache)
    r = ctx(m, B, 5, cache).rsi(14)
    lo2, hi2 = vw - 2 * sd, vw + 2 * sd
    pos = np.arange(len(b.c)) - np.asarray(b.b0, np.int64)[np.asarray(b.day, np.int64)]   # candle number in its day
    tm = _tmask(b, T(9, 45)) & (pos >= 6)
    below, above = _lt(b.c, lo2), _gt(b.c, hi2)
    n_below, n_above = _prior(below, 5, "sum"), _prior(above, 5, "sum")
    vmax = _prior(v, 5, "max")
    ok = tm & np.isfinite(sd) & _gt(sd, 0) & _lt(v, vmax)
    lm = ok & (b.c > b.o) & _gt(b.c, lo2) & (_lag(below, 1) > 0) & _gt(n_below, 1.5) & ~_gt(_prior(r, 5, "min"), 30)
    sm = ok & (b.c < b.o) & _lt(b.c, hi2) & (_lag(above, 1) > 0) & _gt(n_above, 1.5) & ~_lt(_prior(r, 5, "max"), 70)
    lm &= np.isfinite(_prior(r, 5, "min"))
    sm &= np.isfinite(_prior(r, 5, "max"))
    lo6, hi6 = _roll(b.l, 6, "min"), _roll(b.h, 6, "max")
    either = lm | sm
    out = []
    for d in range(m.n_days):
        a, z = int(b.b0[d]), int(b.b1[d])
        j = _first(either, a, z)
        if j is None:
            continue
        if lm[j]:
            out.append((j, 1, float(lo6[j]) * 0.999))
        else:
            out.append((j, -1, float(hi6[j]) * 1.001))
    cache[key] = out
    return out


def j28_03(m, B, p, cache):
    b = B[5]
    return sorted_out([sig(b, j, s, st, "J2803_VWAP_MAGNET_" + ("LONG" if s > 0 else "SHORT"))
                       for j, s, st in _j2803_sigs(m, B, cache)])


def j28_03_x(m, B, p, cache):
    """Half at the next open after the first candle (after the signal) that reaches the session VWAP as it moves; the
    rest exits at the next open after a later close back through the VWAP (the VWAP trails it), stop at cost."""
    b = B[5]
    vw, _ = _vwap_sd(m, b, cache)
    N = len(b.c)
    pl, ps = np.zeros(N, bool), np.zeros(N, bool)
    xl, xs = np.zeros(N, bool), np.zeros(N, bool)
    for j, s, _ in _j2803_sigs(m, B, cache):
        z = int(b.b1[int(b.day[j])])
        hit = (b.h[j + 1:z] >= vw[j + 1:z]) if s > 0 else (b.l[j + 1:z] <= vw[j + 1:z])
        k = _first_rel(hit, j + 1)
        if k is None:
            continue
        (pl if s > 0 else ps)[k] = True
        back = _lt(b.c[k + 1:z], vw[k + 1:z]) if s > 0 else _gt(b.c[k + 1:z], vw[k + 1:z])
        (xl if s > 0 else xs)[k + 1:z] = back
    return XExits(target_r=None, partial_flag=(b, pl, ps), partial_be=True, xbars=b, xlong=xl, xshort=xs)


# ═══ J30-02 LearnApp (Prateek Singh): weekly fractal swing-high break above the EMA 55, swing-low stop trailed ═══════

def _weeks(b):
    """Weekly candles (Monday-Sunday weeks, IST dates) of daily bars b: (last daily index of each week, o, h, l, c)."""
    wk = (np.asarray(b.t0, np.int64) + 19800) // 86400
    wk = (wk + 3) // 7                                   # 1970-01-01 was a Thursday: weeks start on Monday
    starts = np.flatnonzero(np.r_[True, wk[1:] != wk[:-1]])
    ends = np.r_[starts[1:], len(wk)] - 1
    o, c = b.o[starts], b.c[ends]
    h = np.maximum.reduceat(b.h, starts) if len(starts) else np.zeros(0)
    l = np.minimum.reduceat(b.l, starts) if len(starts) else np.zeros(0)
    return ends, o, h, l, c


def _fractal_flags(h, l, n=2):
    """Williams fractals: (up, down) flags at the pivot bar, known n bars later."""
    N = len(h)
    up = np.zeros(N, bool)
    dn = np.zeros(N, bool)
    if N > 2 * n:
        hl, hr = _prior(h, n, "max"), np.full(N, np.nan)
        ll, lr = _prior(l, n, "min"), np.full(N, np.nan)
        hr[:N - n] = _sw(h[1:], n).max(axis=1)
        lr[:N - n] = _sw(l[1:], n).min(axis=1)
        up = _gt(h, hl) & ~_lt(h, hr) & np.isfinite(hr)
        dn = _lt(l, ll) & ~_gt(l, lr) & np.isfinite(lr)
    return up, dn


def _j3002_levels(b, cache):
    key = ("j3002",)
    if key in cache:
        return cache[key]
    ends, wo, wh, wl, wc = _weeks(b)
    nw = len(wc)
    e55 = ema(wc, 55)
    up, dn = _fractal_flags(wh, wl, 2)
    trail = np.full(len(b.c), np.nan)                    # per daily bar: the latest confirmed weekly swing low
    sigs = []                                            # (last daily bar of week w, buy-stop level, stop, expiry bar)
    highs, low = [], np.nan                              # highs: (pivot week, fractal high)
    for w in range(2, nw - 1):                           # the last week may be unfinished: only its daily bars fill
        q = w - 2
        if up[q]:
            highs.append((q, float(wh[q])))
        if dn[q]:
            low = float(wl[q])
            trail[ends[w]] = low
        if len(highs) >= 2 and np.isfinite(e55[w]):
            (q1, h1), (q2, h2) = highs[-2], highs[-1]
            qs, lvl = (q1, h1) if h1 >= h2 else (q2, h2)
            broken = bool(np.any(wh[qs + 1:w + 1] > lvl))   # price already traded above it: that break has passed
            if not broken and wc[w] > e55[w] and np.isfinite(low) and low < lvl:
                sigs.append((int(ends[w]), lvl, low, int(ends[w + 1])))
    # carry each confirmed low forward to the following daily bars
    last = np.nan
    for i in range(len(trail)):
        if np.isfinite(trail[i]):
            last = trail[i]
        trail[i] = last
    cache[key] = (sigs, trail)
    return cache[key]


def j30_02(m, B, p, cache):
    if m.name not in L.NIFTY50:                          # "stick to NIFTY 50 stocks ... not small caps"
        return []
    b = B[1]
    sigs, _ = _j3002_levels(b, cache)
    return sorted_out([sig(b, j, 1, stop, "J3002_WEEKLY_FRACTAL_BREAK_LONG", entry_stop=lvl, expire_k=int(b.i1[jx]))
                       for j, lvl, stop, jx in sigs])


def j30_02_x(m, B, p, cache):
    b = B[1]
    _, trail = _j3002_levels(b, cache)
    return XExits(target_r=None, trail=("level", b, trail, np.full(len(b.c), np.nan)))


# ═══ J31-02 5paisa (Ashwani Gujral): open = high / low first candle on 2x volume, close through its other end ═══════

def _j3102_sigs(m, b, cache):
    key = ("j3102",)
    if key in cache:
        return cache[key]
    rv = L.first_bar_rvol(m, b, cache, 10)
    tm = _tmask(b, T(9, 20), T(10, 15))                  # "open-highs that work, work immediately": entries to 10:15
    out = []                                             # (signal candle, side, stop)
    for d in range(m.n_days):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 2 or int(b.ist0[a]) != L.NSE_OPEN or not (np.isfinite(rv[d]) and rv[d] >= 2.0):
            continue
        r = float(b.h[a] - b.l[a])
        if not r > 0:
            continue
        if b.h[a] - b.o[a] <= 0.1 * r:
            side, mk = -1, tm[a + 1:z] & (b.c[a + 1:z] < b.l[a])
        elif b.o[a] - b.l[a] <= 0.1 * r:
            side, mk = 1, tm[a + 1:z] & (b.c[a + 1:z] > b.h[a])
        else:
            continue
        j = _first_rel(mk, a + 1)
        if j is not None:
            out.append((j, side, float(b.h[a]) if side < 0 else float(b.l[a])))
    cache[key] = out
    return out


def j31_02(m, B, p, cache):
    b = B[5]
    return sorted_out([sig(b, j, s, st, "J3102_OPEN_HIGH_SHORT" if s < 0 else "J3102_OPEN_LOW_LONG")
                       for j, s, st in _j3102_sigs(m, b, cache)])


def _sixth_candle_flags(b, sigs):
    """Ashwani Gujral's quick profit: per signal (candle, side, ...) a flag on the sixth candle counted with the entry
    candle when its close is in profit (half is booked at the next open)."""
    lf, sf = np.zeros(len(b.c), bool), np.zeros(len(b.c), bool)
    for j, s, *_ in sigs:
        e, f = j + 1, j + 6                              # the entry candle and the sixth candle counted with it
        if f >= len(b.c) or b.day[f] != b.day[j]:
            continue
        if s > 0 and b.c[f] > b.o[e]:
            lf[f] = True
        if s < 0 and b.c[f] < b.o[e]:
            sf[f] = True
    return lf, sf


def j31_02_x(m, B, p, cache):
    b = B[5]
    lf, sf = _sixth_candle_flags(b, _j3102_sigs(m, b, cache))
    return XExits(target_r=None, partial_flag=(b, lf, sf), partial_be=False)


# ═══ J31-03 5paisa (Ashwani Gujral): 15-minute opening range on the one-hour side, stop at mid-range (indices) ═══════

def _j3103_sigs(m, B, cache):
    """J31-03's signals: (signal candle, side, stop), one a day at most."""
    key = ("j3103",)
    if key in cache:
        return cache[key]
    b = B[5]
    h60 = L.sbars(m, 60, cache)
    e20 = ema(h60.c, 20)
    k = np.searchsorted(np.asarray(h60.i1, np.int64), np.asarray(b.i1, np.int64), "right") - 1
    ok = k >= 0
    kk = np.where(ok, k, 0)
    up_side = ok & _gt(h60.c[kk], e20[kk])
    dn_side = ok & _lt(h60.c[kk], e20[kk])
    tm = _tmask(b, T(9, 30))
    nd = m.n_days
    orh, orl = np.full(nd, np.nan), np.full(nd, np.nan)
    for d in range(nd):
        r = L.opening_range(b, d, 15)
        if r is not None:
            orh[d], orl[d] = r[0], r[1]
    width = orh - orl
    out = []
    for d in range(10, nd):
        prev = width[d - 10:d]
        if not (np.isfinite(width[d]) and np.all(np.isfinite(prev))) or width[d] > 1.5 * float(np.mean(prev)):
            continue
        a, z = int(b.b0[d]), int(b.b1[d])
        hi, lo = float(orh[d]), float(orl[d])
        c = b.c[a:z]
        lm = tm[a:z] & (c > hi) & up_side[a:z]
        sm = tm[a:z] & (c < lo) & dn_side[a:z]
        j = _first_rel(lm | sm, a)
        if j is None:
            continue
        side = 1 if lm[j - a] else -1
        out.append((j, side, (hi + lo) / 2))
    cache[key] = out
    return out


def j31_03(m, B, p, cache):
    b = B[5]
    return sorted_out([sig(b, j, s, st, "J3103_ORB_15M_" + ("LONG" if s > 0 else "SHORT"))
                       for j, s, st in _j3103_sigs(m, B, cache)])


def j31_03_x(m, B, p, cache):
    b = B[5]
    lf, sf = _sixth_candle_flags(b, _j3103_sigs(m, B, cache))          # the same speaker's quick-profit rule
    return XExits(target_r=None, partial_flag=(b, lf, sf), partial_be=False)


# ═══ J31-05 5paisa (Ashwani Gujral): a gap beyond S2 (R2) back across it, stop past the level, target the pivot ══════

def j31_05(m, B, p, cache):
    b = B[5]
    tm = _tmask(b)
    out = []
    for d in range(1, m.n_days):
        pd = L.prev_hlc(m, d)
        a, z = int(b.b0[d]), int(b.b1[d])
        if pd is None or z - a < 2 or int(b.ist0[a]) != L.NSE_OPEN:
            continue
        fp = L.floor_pivots(pd[0], pd[1], pd[2])
        P, S2, R2 = fp["P"], fp["S2"], fp["R2"]
        op, c = float(b.o[a]), b.c[a:z]
        if op < S2:
            j = _first_rel(tm[a:z] & (c > S2), a)
            if j is not None and P > b.c[j]:
                out.append(sig(b, j, 1, S2 * (1 - 0.001), "J3105_S2_GAP_REVERSAL_LONG", target_px=float(P)))
        elif op > R2:
            j = _first_rel(tm[a:z] & (c < R2), a)
            if j is not None and P < b.c[j]:
                out.append(sig(b, j, -1, R2 * (1 + 0.001), "J3105_R2_GAP_REVERSAL_SHORT", target_px=float(P)))
    return sorted_out(out)


def j31_05_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ J31-08 5paisa (Vishal Mehta): fade a gap of more than 2%, 2% stop from the fill, out at the close ══════════════════

def _gap_cand(r) -> bool:
    return r["agap"] > 0.02


def j31_08(m, B, p, cache):
    if m.name not in L.NIFTY50:                          # F&O stocks only (no circuit limits): NIFTY 50 here
        return []
    b = B[5]
    cx = (p.get("ctx") or {}).get("sj_morning") or {}
    out = []
    for d in range(1, m.n_days):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 2 or int(b.ist0[a]) != L.NSE_OPEN:
            continue
        g = L.gap(m, d)
        if not (np.isfinite(g) and abs(g) > 0.02):
            continue
        ranked = L.ranked(cx.get(str(m.date[d])), "agap", 1000, True, cond=_gap_cand)   # every gap beyond 2%, largest first
        if m.name not in [nm for nm in ranked if nm in L.NIFTY50][:5]:                  # the 5 largest absolute gaps
            continue
        side = 1 if g < 0 else -1
        px = float(b.c[a])
        out.append(sig(b, a, side, px * (1 - side * 0.02), "J3108_GAP_FADE_" + ("LONG" if side > 0 else "SHORT"),
                       info={"stop_frac": 0.02}))
    return sorted_out(out)


def j31_08_x(m, B, p, cache):
    return XExits(target_r=None)


# ═══ J35-01 Pivot Call: the day's swing low (high) broken, the retest closing back with the break, 2R (indices) ════════

def j35_01(m, B, p, cache):
    b = B[5]
    out = []
    for d in range(m.n_days):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 10 or int(b.ist0[a]) != L.NSE_OPEN:
            continue
        h, l, o, c = b.h[a:z], b.l[a:z], b.o[a:z], b.c[a:z]
        lo_sw = hi_sw = None                              # the day's support / resistance: its lowest confirmed swing
        state = None                                      # low / highest swing high; (side, level): a break waiting
        for i in range(z - a):
            q = i - 2                                     # a 2-candle pivot at q is known once candle i closes
            if q >= 2:
                if l[q] < min(l[q - 2], l[q - 1]) and l[q] <= min(l[q + 1], l[q + 2]) and (lo_sw is None or l[q] < lo_sw):
                    lo_sw = float(l[q])                   # replaced only by a lower swing low (after a break: the next)
                if h[q] > max(h[q - 2], h[q - 1]) and h[q] >= max(h[q + 1], h[q + 2]) and (hi_sw is None or h[q] > hi_sw):
                    hi_sw = float(h[q])
            j = a + i
            if _end(b, j) > LAST:
                break
            if state is not None:
                side, lv = state
                ok_time = int(b.ist0[j]) >= T(9, 25)
                if side < 0:
                    if c[i] > lv:
                        state = None                      # back above the broken support: no retest trade
                    elif ok_time and h[i] >= lv * (1 - 0.0005) and c[i] < lv and c[i] < o[i]:
                        out.append(sig(b, j, -1, max(float(h[i]), lv) * (1 + 0.0005), "J3501_RETEST_SHORT"))
                        state = None                      # keep scanning: a second set-up after a stop-out
                else:
                    if c[i] < lv:
                        state = None
                    elif ok_time and l[i] <= lv * (1 + 0.0005) and c[i] > lv and c[i] > o[i]:
                        out.append(sig(b, j, 1, min(float(l[i]), lv) * (1 - 0.0005), "J3501_RETEST_LONG"))
                        state = None
                if state is not None:
                    continue
            if lo_sw is not None and c[i] < lo_sw:
                state, lo_sw = (-1, lo_sw), None
            elif hi_sw is not None and c[i] > hi_sw:
                state, hi_sw = (1, hi_sw), None
    return sorted_out(out)


def j35_01_x(m, B, p, cache):
    return XExits(target_r=2.0)


# ═══ J43-01 / 02 / 03 Fortune Talks: VWAP first pullback, previous-day VWAP, 2 SD band mean reversion ═════════════════

def j43_01(m, B, p, cache):
    b = B[5]
    vw, _ = _vwap_sd(m, b, cache)
    above, below = _gt(b.c, vw), _lt(b.c, vw)
    tm = _tmask(b)
    out = []
    for d in range(m.n_days):
        a, z = int(b.b0[d]), int(b.b1[d])
        run_up = run_dn = trend = 0
        t0 = a                                            # the first candle of the 3-close run
        for j in range(a, z):
            if _end(b, j) > LAST:
                break
            if not np.isfinite(vw[j]):
                continue
            if trend == 0:
                run_up = run_up + 1 if above[j] else 0
                run_dn = run_dn + 1 if below[j] else 0
                trend = 1 if run_up >= 3 else (-1 if run_dn >= 3 else 0)
                t0 = j - 2
                continue
            if trend > 0 and b.l[j] <= vw[j] * 1.001:
                hi = float(np.max(b.h[t0:j]))             # the swing high since the trend run began
                if above[j] and tm[j] and hi > b.c[j]:
                    out.append(sig(b, j, 1, float(b.l[j]) * 0.9995, "J4301_VWAP_FIRST_PULLBACK_LONG",
                                   entry_stop=hi, expire_k=int(b.i1[min(j + 6, z - 1)])))
                break
            if trend < 0 and b.h[j] >= vw[j] * 0.999:
                lo = float(np.min(b.l[t0:j]))
                if below[j] and tm[j] and lo < b.c[j]:
                    out.append(sig(b, j, -1, float(b.h[j]) * 1.0005, "J4301_VWAP_FIRST_PULLBACK_SHORT",
                                   entry_stop=lo, expire_k=int(b.i1[min(j + 6, z - 1)])))
                break
    return sorted_out(out)


def j43_01_x(m, B, p, cache):
    b = B[5]
    vw, _ = _vwap_sd(m, b, cache)
    return XExits(target_r=None, xbars=b, xlong=_lt(b.c, vw), xshort=_gt(b.c, vw))


def _j4302_sigs(m, B, cache):
    """J43-02's dip candles, one a day at most."""
    b = B[5]
    key = ("j4302", id(b))
    if key in cache:
        return cache[key]
    vw, _ = _vwap_sd(m, b, cache)
    lo_sw, _ = _day_swing_levels(b, cache, 2)
    tm = _tmask(b)
    out = []
    for d in range(1, m.n_days):
        if L.prev_hlc(m, d) is None:
            continue
        a, z = int(b.b0[d]), int(b.b1[d])
        pa, pz = int(b.b0[d - 1]), int(b.b1[d - 1])
        if pz <= pa or z - a < 3:
            continue
        pv = float(vw[pz - 1])                            # the previous session's VWAP at its last candle
        pc, sw = float(b.c[pz - 1]), float(lo_sw[pz - 1])  # its last close and its latest confirmed swing low
        if not (np.isfinite(pv) and pc > b.o[pa] and pc > pv and np.isfinite(sw) and pc >= sw):
            continue
        for j in range(a, z):
            if _end(b, j) > LAST or b.c[j] < pv:
                break                                     # a close below the PVWAP voids the day
            if tm[j] and b.l[j] <= pv * 1.001:
                out.append((j, pv))
                break
    cache[key] = out
    return out


def j43_02(m, B, p, cache):
    b = B[5]
    out = []
    for j, pv in _j4302_sigs(m, B, cache):
        z = int(b.b1[int(b.day[j])])
        out.append(sig(b, j, 1, pv * 0.999, "J4302_PVWAP_DIP_LONG", entry_stop=float(b.h[j]) * 1.0005,
                       expire_k=int(b.i1[min(j + 3, z - 1)])))
    return sorted_out(out)


def j43_02_x(m, B, p, cache):
    """The VWAP exit counts only once price has moved in favour: after a close above today's VWAP that comes after the
    dip candle, a later close below it exits at the next open."""
    b = B[5]
    vw, sd = _vwap_sd(m, b, cache)
    xl = np.zeros(len(b.c), bool)
    for j, _ in _j4302_sigs(m, B, cache):
        z = int(b.b1[int(b.day[j])])
        k0 = _first_rel(_gt(b.c[j + 1:z], vw[j + 1:z]), j + 1)
        if k0 is not None:
            xl[k0 + 1:z] = _lt(b.c[k0 + 1:z], vw[k0 + 1:z])
    return XExits(target_r=None, xbars=b, xlong=xl, xshort=np.zeros(len(b.c), bool),
                  tgt_level=(b, vw + 2 * sd, vw - 2 * sd))


def j43_03(m, B, p, cache):
    b = B[5]
    vw, sd = _vwap_sd(m, b, cache)
    r = b.h - b.l
    bod = np.maximum(np.abs(b.c - b.o), 1e-12)
    lw = np.minimum(b.o, b.c) - b.l
    uw = b.h - np.maximum(b.o, b.c)
    hammer = (r > 0) & (lw >= 2 * bod) & (b.c >= b.h - r / 3)
    star = (r > 0) & (uw >= 2 * bod) & (b.c <= b.l + r / 3)
    ok = _tmask(b, T(9, 30)) & np.isfinite(sd) & _gt(sd, 0)
    lm = ok & hammer & ~_gt(b.l, vw - 2 * sd) & _gt(vw, b.h)
    sm = ok & star & ~_lt(b.h, vw + 2 * sd) & _lt(vw, b.l)
    out = []
    for j in np.flatnonzero(lm | sm):
        z = int(b.b1[int(b.day[j])])
        if lm[j]:
            out.append(sig(b, j, 1, float(b.l[j]) * 0.9995, "J4303_BAND_HAMMER_LONG", entry_stop=float(b.h[j]) * 1.0005,
                           expire_k=int(b.i1[min(j + 1, z - 1)]), target_px=float(vw[j])))
        else:
            out.append(sig(b, j, -1, float(b.h[j]) * 1.0005, "J4303_BAND_STAR_SHORT", entry_stop=float(b.l[j]) * 0.9995,
                           expire_k=int(b.i1[min(j + 1, z - 1)]), target_px=float(vw[j])))
    return sorted_out(out)


def j43_03_x(m, B, p, cache):
    b = B[5]
    vw, _ = _vwap_sd(m, b, cache)
    return XExits(target_r=None, tgt_level=(b, vw, vw))


def j43_04(m, B, p, cache):
    b = B[1]
    r = b.h - b.l
    prior3 = _prior(r, 3, "min")
    nr4 = (r > 0) & np.isfinite(prior3) & ~_gt(r, prior3)        # the smallest range of the last four sessions
    nr4 &= b.c > (b.h + b.l) / 2                                   # closed above the next session's CPR (= its midpoint)
    n = len(b.c)
    out = [sig(b, j, 1, float(b.l[j]) * 0.9995, "J4304_NR4_BREAKOUT_LONG", entry_stop=float(b.h[j]) * 1.0005,
               expire_k=int(b.i1[min(j + 1, n - 1)])) for j in np.flatnonzero(nr4)]
    return sorted_out(out)


def j43_04_x(m, B, p, cache):
    b = B[1]
    atr = ctx(m, B, 1, cache).atr(14)
    return XExits(target_r=None, trail=("chand", b, atr, 1.5, "high"))


def _candle_shapes(b):
    """(hammer, shooting star, bullish engulfing, bearish engulfing) flags per candle of b."""
    r = b.h - b.l
    bod = np.maximum(np.abs(b.c - b.o), 1e-12)
    lw = np.minimum(b.o, b.c) - b.l
    uw = b.h - np.maximum(b.o, b.c)
    hammer = (r > 0) & (lw >= 2 * bod) & (b.c >= b.h - r / 3)
    star = (r > 0) & (uw >= 2 * bod) & (b.c <= b.l + r / 3)
    pc, po = _lag(b.c, 1), _lag(b.o, 1)
    bull = (b.c > b.o) & _lt(pc, po) & ~_gt(b.o, pc) & ~_lt(b.c, po)
    bear = (b.c < b.o) & _gt(pc, po) & ~_lt(b.o, pc) & ~_gt(b.c, po)
    return hammer, star, bull, bear


def j40_01(m, B, p, cache):
    """Day Trader Telugu 2.0: one-hour reference candle (ADX 10 > 30, RSI 10 beyond 60 / 40), OCO break of its body."""
    h = L.sbars(m, 60, cache)
    adx, _, _ = I.adx(h, 10)
    r = rsi(h.c, 10)
    body = np.abs(h.c - h.o)
    buf = 20.0 if "BANK" in str(getattr(m, "name", "")).upper() else 10.0
    ok_time = np.isin(np.asarray(h.ist0, np.int64), [T(10, 15), T(11, 15), T(12, 15), T(13, 15)])
    big = _gt(body + 2 * buf, 0.005 * h.c)               # the stop (body + both buffers) more than 0.5% of the index
    ref = ok_time & _gt(adx, 30) & (_gt(r, 60) | _lt(r, 40)) & ~big & np.isfinite(h.c)
    n = len(h.c)
    out = []
    for j in np.flatnonzero(ref):
        if j + 1 >= n or h.day[j + 1] != h.day[j]:
            continue
        top, bot = float(max(h.o[j], h.c[j])), float(min(h.o[j], h.c[j]))
        last = Z.last_row_before(m, int(h.day[j]), LAST)  # no fill after the row ending 14:45
        if last is None or last <= int(h.i1[j]):
            continue
        exp = min(int(h.i1[j + 1]), int(last))
        sht = sig(h, j, -1, top + buf, "J4001_BODY_BREAK_SHORT", entry_stop=bot - buf, expire_k=exp)
        out.append(sig(h, j, 1, bot - buf, "J4001_BODY_BREAK_LONG", entry_stop=top + buf, expire_k=exp, alt=sht))
    return sorted_out(out)


def j40_01_x(m, B, p, cache):
    return XExits(target_r=None, be_at_r=1.5, trail=("dist_r", 2.5, 0.5))


def j41_01(m, B, p, cache):
    """Trading Panthulu: a day inside its first 15-minute candle; the next day's first candle breaking that low / high."""
    b = B[15]
    ist0 = np.asarray(b.ist0, np.int64)
    nd = m.n_days
    fh, fl = np.full(nd, np.nan), np.full(nd, np.nan)
    inside = np.zeros(nd, bool)
    for d in range(nd):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 2 or ist0[a] != L.NSE_OPEN:
            continue
        fh[d], fl[d] = b.h[a], b.l[a]
        cs = b.c[a + 1:z]
        inside[d] = bool(np.all((cs <= fh[d]) & (cs >= fl[d])))      # used only on the next session
    out = []
    for d in range(1, nd):
        if not inside[d - 1] or not np.isfinite(fh[d]) or L.prev_hlc(m, d) is None:
            continue
        g = L.gap(m, d)
        if np.isfinite(g) and g < -0.003:
            continue                                                   # a gap-down day: avoided
        a, z = int(b.b0[d]), int(b.b1[d])
        ok = np.flatnonzero(ist0[a:z] + 15 <= LAST)
        if not len(ok):
            continue
        exp = int(b.i1[a + int(ok[-1])])
        H, Lw = float(b.h[a]), float(b.l[a])
        lo_brk, hi_brk = Lw < fl[d - 1], H > fh[d - 1]
        if lo_brk and hi_brk:
            sht = sig(b, a, -1, H, "J4101_INSIDE_DAY_BREAK_SHORT", entry_stop=Lw, expire_k=exp)
            out.append(sig(b, a, 1, Lw, "J4101_INSIDE_DAY_BREAK_LONG", entry_stop=H, expire_k=exp, alt=sht))
        elif lo_brk:
            out.append(sig(b, a, -1, H, "J4101_INSIDE_DAY_BREAK_SHORT", entry_stop=Lw, expire_k=exp))
        elif hi_brk:
            out.append(sig(b, a, 1, Lw, "J4101_INSIDE_DAY_BREAK_LONG", entry_stop=H, expire_k=exp))
    return sorted_out(out)


def j41_01_x(m, B, p, cache):
    return XExits(target_r=1.0)


def j45_01(m, B, p, cache):
    """The Simple Trade: 15-minute opening range, a one-minute close beyond it, stop at its other end (indices)."""
    b = B[1]
    tm = _tmask(b, T(9, 30))
    ist0 = np.asarray(b.ist0, np.int64)
    out = []
    for d in range(m.n_days):
        a, z = int(b.b0[d]), int(b.b1[d])
        in_rng = (ist0[a:z] >= L.NSE_OPEN) & (ist0[a:z] < T(9, 30))
        if int(in_rng.sum()) != 15:
            continue
        hi, lo = float(np.max(b.h[a:z][in_rng])), float(np.min(b.l[a:z][in_rng]))
        c = b.c[a:z]
        cp = np.r_[np.nan, c[:-1]]
        fresh = tm[a:z] & (((c > hi) & ~_gt(cp, hi)) | ((c < lo) & ~_lt(cp, lo)))   # each fresh close beyond the range
        for j in a + np.flatnonzero(fresh):              # the engine takes the first, and a second after it has closed
            side = 1 if b.c[j] > hi else -1
            out.append(sig(b, j, side, lo if side > 0 else hi, "J4501_ORB15_ST_" + ("LONG" if side > 0 else "SHORT")))
    return sorted_out(out)


def j45_01_x(m, B, p, cache):
    b = B[1]
    _, sdir = ctx(m, B, 1, cache).supertrend(10, 3.0)
    prev = _lag(sdir, 1)
    return XExits(target_r=None, xbars=b, xlong=(sdir == -1) & (prev == 1), xshort=(sdir == 1) & (prev == -1))


def _day_swing_levels(b, cache, n=2):
    """Per candle of b: the latest confirmed n-candle swing low and swing high of the same session (a pivot q is known
    at q + n; pivots whose n candles either side are not all in its session are ignored); NaN before the first."""
    key = ("j2_dswing", int(b.tf), n, id(b))
    if key in cache:
        return cache[key]
    N = len(b.c)
    up, dn = _fractal_flags(b.h, b.l, n)
    day = np.asarray(b.day, np.int64)
    same = np.zeros(N, bool)
    if N > 2 * n:
        same[n:N - n] = (day[:N - 2 * n] == day[n:N - n]) & (day[2 * n:] == day[n:N - n])
    lo_known = _lag(np.where(dn & same, b.l, np.nan), n)
    hi_known = _lag(np.where(up & same, b.h, np.nan), n)
    lo, hi = np.full(N, np.nan), np.full(N, np.nan)
    for d in range(len(b.b0)):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z <= a:
            continue
        for src, dst in ((lo_known, lo), (hi_known, hi)):
            seg = src[a:z]
            idx = np.where(np.isfinite(seg), np.arange(z - a), -1)
            idx = np.maximum.accumulate(idx)
            dst[a:z] = np.where(idx >= 0, seg[np.maximum(idx, 0)], np.nan)
    cache[key] = (lo, hi)
    return lo, hi


def _nifty_trend(p, m, b, j) -> int:
    """+1 / -1 when NIFTY's last close at candle j's end is above / below both its open and its previous close; 0 (no
    clear trend) otherwise."""
    cx = (p.get("ctx") or {}).get("sj_nifty") or {}
    nf = L.nifty_at(cx, str(m.date[int(b.day[j])]), _end(b, j))
    if nf is None or not all(np.isfinite(x) for x in nf):
        return 0
    return 1 if (nf[0] > nf[1] and nf[0] > nf[2]) else (-1 if (nf[0] < nf[1] and nf[0] < nf[2]) else 0)


FAR_STOP = 0.5                       # "entry and stop far apart": more than half the 10-session mean daily range (ours)


def j47_01(m, B, p, cache):
    """marketfeed Malayalam: Nifty 50 stocks, open = low (high) exactly by 09:30 with NIFTY clearly up (down), the stop
    not far from the entry, entry at 09:30, stop at the open."""
    if m.name not in L.NIFTY50:                            # "this scan is done on Nifty 50 stocks"
        return []
    b = B[5]
    ist0 = np.asarray(b.ist0, np.int64)
    cxm = (p.get("ctx") or {}).get("sj_morning") or {}
    out = []
    for d in range(1, m.n_days):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 4 or ist0[a] != L.NSE_OPEN or ist0[a + 2] != T(9, 25) or L.prev_hlc(m, d) is None:
            continue
        j = a + 2                                          # the 09:25 candle, complete at 09:30
        op, lo3, hi3 = float(b.o[a]), float(np.min(b.l[a:a + 3])), float(np.max(b.h[a:a + 3]))
        row = (cxm.get(str(m.date[d])) or {}).get(m.name) or {}
        r10 = row.get("rng10", np.nan)                     # the mean daily range of the 10 sessions before (09:15)
        if not (np.isfinite(r10) and r10 > 0) or abs(float(b.c[j]) - op) / op > FAR_STOP * r10:
            continue                                       # the stop is far from the entry: no trade
        side = _nifty_trend(p, m, b, j)
        if side > 0 and op == lo3 and hi3 > op:
            out.append(sig(b, j, 1, op * (1 - 0.0005), "J4701_OPEN_LOW_LONG"))
        elif side < 0 and op == hi3 and lo3 < op:
            out.append(sig(b, j, -1, op * (1 + 0.0005), "J4701_OPEN_HIGH_SHORT"))
    return sorted_out(out)


def j47_01_x(m, B, p, cache):
    """The stop moves to the level price has just broken: after a close above the latest same-day 2-candle swing high,
    the stop rises to that high (shorts: a close below the latest swing low lowers it there), never against the trade."""
    b = B[5]
    lo, hi = _day_swing_levels(b, cache, 2)
    long_lvl = np.where(_gt(b.c, hi), hi, np.nan)
    short_lvl = np.where(_lt(b.c, lo), lo, np.nan)
    return XExits(target_r=None, trail=("level", b, long_lvl, short_lvl))


def j50_01(m, B, p, cache):
    """Tamil Stock Market: the 09:15-09:30 candle's colour, the next open beyond its close, stop at its far end."""
    b = B[5]
    ist0 = np.asarray(b.ist0, np.int64)
    out = []
    for d in range(m.n_days):
        a, z = int(b.b0[d]), int(b.b1[d])
        if z - a < 5 or ist0[a] != L.NSE_OPEN or ist0[a + 3] != T(9, 30):
            continue
        o, c = float(b.o[a]), float(b.c[a + 2])
        hi, lo = float(np.max(b.h[a:a + 3])), float(np.min(b.l[a:a + 3]))
        size = hi - lo
        nxt = float(b.o[a + 3])                             # the 09:30 candle's open, known once it opens
        if not size > 0 or c == o:
            continue
        # stamped on the 09:30 row: its open is known; the market order fills at the next row (09:35)
        if c > o and nxt > c:
            out.append(sig(b, a + 3, 1, lo, "J5001_FIRST15_GREEN_LONG", target_px=c + size))
        elif c < o and nxt < c:
            out.append(sig(b, a + 3, -1, hi, "J5001_FIRST15_RED_SHORT", target_px=c - size))
    return sorted_out(out)


def j50_01_x(m, B, p, cache):
    return XExits(target_r=None)


BIG_RANGE = 0.01                     # "the open range high is very large": more than 1% beyond the previous day's level (ours)


def j43_08(m, B, p, cache):
    b = B[5]
    v = L.bar_vol(m, b, cache)
    volok = _gt(v + 1e-9, I.mean_prev(v, 20))
    tm = _tmask(b, T(10, 15))
    out = []
    for d in range(1, m.n_days):
        pd = L.prev_hlc(m, d)
        a, z = int(b.b0[d]), int(b.b1[d])
        if pd is None or z - a < 13 or int(b.ist0[a]) != L.NSE_OPEN:
            continue
        PH, PL = pd[0], pd[1]
        op = float(b.o[a])
        side = 1 if op > PH else (-1 if op < PL else 0)
        orr = L.opening_range(b, d, 60) if side else None
        if orr is None:
            continue
        hi, lo = orr[0], orr[1]
        c = b.c[a:z]
        cp = np.r_[np.nan, c[:-1]]
        if side > 0:                                     # a fresh break: the close before at or inside the range
            mk = tm[a:z] & (c > hi) & ~_gt(cp, hi) & volok[a:z] & (np.minimum.accumulate(b.l[a:z]) <= PH * 1.002)
        else:
            mk = tm[a:z] & (c < lo) & ~_lt(cp, lo) & volok[a:z] & (np.maximum.accumulate(b.h[a:z]) >= PL * 0.998)
        j = _first_rel(mk, a)
        if j is None:
            continue
        big = (hi - PH) > BIG_RANGE * PH if side > 0 else (PL - lo) > BIG_RANGE * PL   # a very large first-hour range
        if big:                                          # the video's second stop: past the breakout candle, 1.5:1
            stop = float(b.l[j]) * 0.9995 if side > 0 else float(b.h[j]) * 1.0005
        else:
            stop = PH * 0.999 if side > 0 else PL * 1.001
        if (b.c[j] - stop) * side > 0:
            out.append(sig(b, j, side, stop, "J4308_FULL_GAP_" + ("UP_LONG" if side > 0 else "DOWN_SHORT")))
    return sorted_out(out)


def j43_08_x(m, B, p, cache):
    return XExits(target_r=1.5)


def j43_09(m, B, p, cache):
    b = B[5]
    v = L.bar_vol(m, b, cache)
    pull = _lt(I.mean_prev(v, 3), _lag(I.mean_prev(v, 20), 3))   # the pull-back (3 candles before) on lighter volume
    rise = _gt(v, _lag(v, 1))                                    # the reversal candle's volume rising
    high_enough = ~_lt(v, I.mean_prev(v, 20)) & np.isfinite(I.mean_prev(v, 20))   # short: "high enough volume"
    hammer, star, bull, bear = _candle_shapes(b)
    long_shape, short_shape = (hammer | bull) & pull & rise, (star | bear) & pull & rise & high_enough
    tm = _tmask(b, T(10, 15))
    out = []
    for d in range(1, m.n_days):
        pd = L.prev_hlc(m, d)
        a, z = int(b.b0[d]), int(b.b1[d])
        if pd is None or z - a < 13 or int(b.ist0[a]) != L.NSE_OPEN:
            continue
        PH, PL, PC = pd
        op = float(b.o[a])
        if PC * 1.002 <= op < PH:
            mk = tm[a:z] & (b.l[a:z] <= op) & (b.c[a:z] > PC) & long_shape[a:z]
            j = _first_rel(mk, a)
            if j is not None:
                out.append(sig(b, j, 1, PC * 0.999, "J4309_PARTIAL_GAP_UP_LONG",              # just below the gap zone
                               entry_stop=float(b.h[j]) * 1.0005, expire_k=int(b.i1[min(j + 3, z - 1)])))
        elif PL < op <= PC * 0.998:
            mk = tm[a:z] & (b.h[a:z] >= op) & (b.c[a:z] < PC) & short_shape[a:z]
            j = _first_rel(mk, a)
            if j is not None:
                out.append(sig(b, j, -1, PC * 1.001, "J4309_PARTIAL_GAP_DOWN_SHORT",          # just above the gap zone
                               entry_stop=float(b.l[j]) * 0.9995, expire_k=int(b.i1[min(j + 3, z - 1)])))
    return sorted_out(out)


def j43_09_x(m, B, p, cache):
    return XExits(target_r=1.5)


# ═══ J46-01 Smart Trader: 5-minute Supertrend flip with the 1-hour RSI past 50 on NIFTY's side, +1%, entries to 13:00 ══

def _hour_rsi_live(m, b, cache, n=14):
    """RSI (n) of the 60-minute chart (NSE grid) "at that particular time" at each candle of b: the hour the candle falls
    in counted with the candle's close as its last price (Wilder's smoothing as sj_lib.rsi; only completed hours and the
    candle itself are read). A candle that closes an hour gets that hour's RSI."""
    key = ("j2_hrsi_live", int(b.tf), id(b), n)
    if key in cache:
        return cache[key]
    h60 = L.sbars(m, 60, cache)
    c60 = np.asarray(h60.c, float)
    al = 1.0 / n
    dif = np.diff(c60, prepend=c60[0]) if len(c60) else np.zeros(0)
    ru, rd = np.zeros(len(c60)), np.zeros(len(c60))
    su = sd = 0.0
    for i in range(len(c60)):
        su = (1 - al) * su + al * max(dif[i], 0.0)
        sd = (1 - al) * sd + al * max(-dif[i], 0.0)
        ru[i], rd[i] = su, sd
    i1, bi1 = np.asarray(h60.i1, np.int64), np.asarray(b.i1, np.int64)
    k = np.searchsorted(i1, bi1, "right") - 1             # the last hour completed by the candle's end
    ok = k >= 0
    kk = np.maximum(k, 0)
    closes = ok & (i1[kk] == bi1) if len(i1) else np.zeros(len(bi1), bool)
    ch = np.asarray(b.c, float) - c60[kk] if len(c60) else np.zeros(len(bi1))
    u = np.where(closes, ru[kk], (1 - al) * ru[kk] + al * np.maximum(ch, 0.0)) if len(c60) else ch
    dd = np.where(closes, rd[kk], (1 - al) * rd[kk] + al * np.maximum(-ch, 0.0)) if len(c60) else ch
    with np.errstate(divide="ignore", invalid="ignore"):
        out = np.where(dd == 0, 100.0, 100 - 100 / (1 + u / dd))
    out = np.where(ok, out, np.nan)
    cache[key] = out
    return out


def _nifty_side(p, m, b, j) -> int:
    """+1 / -1 when NIFTY's last close at candle j's end is above / below its previous close (0 when unknown)."""
    cx = (p.get("ctx") or {}).get("sj_nifty") or {}
    nf = L.nifty_at(cx, str(m.date[int(b.day[j])]), _end(b, j))
    if nf is None or not (np.isfinite(nf[0]) and np.isfinite(nf[2])):
        return 0
    return 1 if nf[0] > nf[2] else (-1 if nf[0] < nf[2] else 0)


def j46_01(m, B, p, cache):
    b = B[5]
    line, dirn = ctx(m, B, 5, cache).supertrend(10, 3.0)          # cached: the exit function reuses it
    rr = _hour_rsi_live(m, b, cache)
    prev = _lag(dirn, 1)
    up, dn = (dirn == 1) & (prev == -1), (dirn == -1) & (prev == 1)
    out = []
    for j in np.flatnonzero(_tmask(b, T(9, 15), T(13, 0)) & (up | dn) & np.isfinite(rr) & np.isfinite(line)):
        side = 1 if up[j] else -1
        if (rr[j] - 50) * side <= 0 or _nifty_side(p, m, b, j) != side or (b.c[j] - line[j]) * side <= 0:
            continue
        out.append(sig(b, j, side, float(line[j]), "J4601_ST_RSI_" + ("LONG" if side > 0 else "SHORT"),
                       info={"target_frac": 0.01}))
    return sorted_out(out)


def j46_01_x(m, B, p, cache):
    b = B[5]
    _, dirn = ctx(m, B, 5, cache).supertrend(10, 3.0)
    return XExits(target_r=None, xbars=b, xlong=(dirn == -1), xshort=(dirn == 1))


RECORDS = [
    dict(sid="J27-02", name="FYERS: 11:00-11:15 NIFTY range, first one-minute close beyond it above (below) the EMA 21 and "
         "with the Supertrend (10, 3) agreeing; 92-point stop and target (the webinar's Rs 30,000 on 10 ATM lots)",
         fn=j27_02, ex=j27_02_x, markets=("NIFTY",), tfs=(1,), limits=Limits(1), chan="FYERS", video="DW9DzUz2RRI",
         module="index-intraday"),
    dict(sid="J27-04", name="FYERS (Kirti Agrawal): NIFTY 50 stocks, a power candle starting near the 21 SMA and closing "
         "beyond the previous day's high (low) with SMA 21/55/200 all rising (falling), stop past the previous day's level "
         "and the 21 SMA, 2R (5-minute)",
         fn=j27_04, ex=j27_04_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="FYERS", video="yzoPaZvhLCc",
         module="intraday-stocks"),
    dict(sid="J27-05", name="FYERS (Kirti Agrawal): NIFTY 50 stocks, a bull power candle at the previous day's low near the "
         "200 SMA, stop under the 200 SMA (or the candle's low), 2R (5-minute, long)",
         fn=j27_05, ex=j27_05_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="FYERS", video="yzoPaZvhLCc",
         module="intraday-stocks"),
    dict(sid="J27-06", name="FYERS (Kirti Agrawal): NIFTY 50 stocks, Camarilla reversal on days opening inside L3-H3: a "
         "5-minute rejection of L3 (H3) on NIFTY's side of its previous close, stop past L4 (H4), target just short of H3 (L3)",
         fn=j27_06, ex=j27_06_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="FYERS", video="l7wsnRKwrqE",
         module="intraday-stocks", needs=("sj_nifty",)),
    dict(sid="J27-07", name="FYERS (Kirti Agrawal): NIFTY 50 stocks, Camarilla breakout, a 5-minute close beyond H4 (L4) "
         "with the 20 SMA within 0.5% of the level, on NIFTY's side of its previous close, stop past H3 (L3), target just "
         "short of H5 (L5)",
         fn=j27_07, ex=j27_07_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="FYERS", video="l7wsnRKwrqE",
         module="intraday-stocks", needs=("sj_nifty",)),
    dict(sid="J28-01", name="Upstox: daily close through a swing-high resistance on rising volume, a low-volume retest "
         "within 10 sessions, buy-stop above the retest day's high, stop under its low, 2R (NSE daily, long)",
         fn=j28_01, ex=j28_01_x, markets=("NSED",), tfs=(1,), limits=Limits(1), chan="Upstox", video="C_1i8kZNRqM",
         module="premium-strategies"),
    dict(sid="J28-02", name="Upstox (Amit Goel): after a 5-minute close beyond VWAP + 1 SD (- 1 SD) on a volume spike, the "
         "first touch of the VWAP with no close through it in between, long (short); out on a close back through the VWAP "
         "(a protective stop past the candle and the 1 SD band sizes it); half at 1 SD, stop to cost, rest at 2 SD",
         fn=j28_02, ex=j28_02_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Upstox", video="b-sKRXtjTmk",
         module="intraday-stocks"),
    dict(sid="J28-03", name="Upstox (Amit Goel): VWAP magnet, price walking the 2 SD band with RSI (14) past 30 (70) and "
         "fading volume, a candle back inside the band; stop past the 6-candle extreme, half when price reaches the moving "
         "VWAP, stop to cost, the rest out on a close back through the VWAP",
         fn=j28_03, ex=j28_03_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Upstox", video="b-sKRXtjTmk",
         module="intraday-stocks"),
    dict(sid="J30-02", name="LearnApp (Prateek Singh): NIFTY 50 stocks above the weekly EMA 55, a stop-buy at the higher of "
         "the last two weekly fractal swing highs (renewed weekly until traded through); stop at the latest weekly swing low, "
         "raised to each new one (NSE, long)",
         fn=j30_02, ex=j30_02_x, markets=("NSED",), tfs=(1,), limits=Limits(1), chan="Prateek Singh - LearnApp",
         video="od_Eh1GkoSU", module="premium-strategies"),
    dict(sid="J31-02", name="5paisa (Ashwani Gujral): first 5-minute candle open = high (low) on 2x volume, the first close "
         "beyond its other end by 10:15; stop at its far end; half after six candles in profit, rest by 15:10 (stocks)",
         fn=j31_02, ex=j31_02_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="5paisa", video="CDHNe8iN44U",
         module="intraday-stocks"),
    dict(sid="J31-03", name="5paisa (Ashwani Gujral): 15-minute opening range (wide ranges skipped), a 5-minute close beyond "
         "it on the one-hour side (60-minute close vs EMA 20), stop at mid-range, half after six candles in profit, rest "
         "out at 15:10 (indices)",
         fn=j31_03, ex=j31_03_x, markets=("NIFTY", "BANKNIFTY"), tfs=(5,), limits=Limits(1), chan="5paisa",
         video="CDHNe8iN44U", module="index-intraday"),
    dict(sid="J31-05", name="5paisa (Ashwani Gujral): a gap open beyond S2 (R2), the first 5-minute close back across it, "
         "stop 0.1% past the level, target the floor pivot (indices)",
         fn=j31_05, ex=j31_05_x, markets=("NIFTY", "BANKNIFTY"), tfs=(5,), limits=Limits(1), chan="5paisa",
         video="CDHNe8iN44U", module="index-intraday"),
    dict(sid="J31-08", name="5paisa (Vishal Mehta): gap fade on NIFTY 50 stocks (for his F&O list), the 5 largest absolute "
         "gaps beyond 2%: opening below (above) the previous close is bought (shorted) at the 09:20 open, stop 2% from the "
         "fill, out at 15:10",
         fn=j31_08, ex=j31_08_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="5paisa", video="dAlFhO4Z-5w",
         module="intraday-stocks", needs=("sj_morning",)),
    dict(sid="J35-01", name="Pivot Call: the day's lowest 5-minute swing low (highest swing high) broken by a close, the "
         "first retest candle closing back below (above) it in the break's colour, stop past the candle and the line, 2R; a "
         "second set-up only after a stop (indices)",
         fn=j35_01, ex=j35_01_x, markets=("NIFTY", "BANKNIFTY"), tfs=(5,), limits=Limits(2, True, True), chan="Pivot Call",
         video="He1NBeJEmaI", module="index-intraday"),
    dict(sid="J40-01", name="Day Trader Telugu 2.0: one-hour reference candle (ADX 10 above 30, RSI 10 above 60 or below "
         "40, not the first or last hour, the stop no more than 0.5% of the index), OCO break of its body by 10 (Bank Nifty "
         "20) points until 14:45, stop past the body's other side, stop to cost at 1.5R, trail from 2.5R (indices)",
         fn=j40_01, ex=j40_01_x, markets=("NIFTY", "BANKNIFTY"), tfs=(60,), limits=Limits(1),
         chan="DAY TRADER Telugu 2.0", video="49VyiKUlKmg", module="index-intraday"),
    dict(sid="J41-01", name="Trading Panthulu: a session spent inside its first 15-minute candle; next day, when the first "
         "15-minute candle breaks that low (high), sell below (buy above) it, stop at its other end, 1R; gap-down days skipped",
         fn=j41_01, ex=j41_01_x, markets=("NSE15",), tfs=(15,), limits=Limits(1), chan="Trading Panthulu",
         video="jyjSH2M_76o", module="intraday-stocks"),
    dict(sid="J45-01", name="The Simple Trade: 09:15-09:30 range, a fresh one-minute close beyond it, stop at the range's "
         "other end, exit when the one-minute Supertrend (10, 3) turns against the trade; after an exit the next fresh close "
         "either side may trade (two a day at most) (indices)",
         fn=j45_01, ex=j45_01_x, markets=("NIFTY", "BANKNIFTY"), tfs=(1,), limits=Limits(2, True, False), chan="The Simple Trade",
         video="jvI_GAIEs2g", module="index-intraday"),
    dict(sid="J47-01", name="marketfeed Malayalam: Nifty 50 stocks, open = low (high) exactly through 09:30 with NIFTY above "
         "(below) its open and previous close, the 09:30 price within half the 10-day mean range of the open, entry at "
         "09:30, stop at the open, raised to each swing high price closes above (lowered to each broken swing low)",
         fn=j47_01, ex=j47_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="marketfeed Malayalam",
         video="odrdAyzZxAM", module="intraday-stocks", needs=("sj_nifty", "sj_morning")),
    dict(sid="J50-01", name="Tamil Stock Market: the 09:15-09:30 candle green (red) and the 09:30 candle opening above "
         "(below) its close, entry at 09:35, stop at the candle's far end, target its full length",
         fn=j50_01, ex=j50_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Tamil Stock Market",
         video="1ETU3KhFJ7E", module="intraday-stocks"),
    dict(sid="J43-01", name="Fortune Talks: VWAP first pullback, three closes beyond the VWAP, the first touch closing back, "
         "stop-entry at the swing high (low) since the run began, stop past the touch candle, out on a close back through "
         "the VWAP",
         fn=j43_01, ex=j43_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Fortune Talks", video="jXrYdfIYwkU",
         module="intraday-stocks"),
    dict(sid="J43-02", name="Fortune Talks: previous-day VWAP dip, after a bullish day closing above its VWAP and its last "
         "swing low, the first touch of that level without a close below, buy above the candle, stop under the level; once "
         "above today's VWAP, out on a close below it; or at + 2 SD (long)",
         fn=j43_02, ex=j43_02_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Fortune Talks", video="jXrYdfIYwkU",
         module="intraday-stocks"),
    dict(sid="J43-03", name="Fortune Talks: a hammer (shooting star) at the VWAP - 2 SD (+ 2 SD) band, entry beyond it on the "
         "next candle, stop past it, target the VWAP",
         fn=j43_03, ex=j43_03_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Fortune Talks", video="jXrYdfIYwkU",
         module="intraday-stocks"),
    dict(sid="J43-04", name="Fortune Talks: NR4 / NR7 day closing above its midpoint (above the next session's CPR), a "
         "buy-stop above its high for the next session, stop at its low, trailed 1.5 ATR (14) below the best high since entry "
         "(NSE daily, long)",
         fn=j43_04, ex=j43_04_x, markets=("NSED",), tfs=(1,), limits=Limits(1), chan="Fortune Talks", video="Ji1HM6SJJYY",
         module="premium-strategies"),
    dict(sid="J43-08", name="Fortune Talks: full gap beyond the previous day's high (low), after a pullback to it a fresh "
         "5-minute close beyond the first-hour range on volume, stop past the previous day's level (past the breakout candle "
         "when the range ends more than 1% beyond that level), 1.5R",
         fn=j43_08, ex=j43_08_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Fortune Talks", video="olPpKCP43WU",
         module="intraday-stocks"),
    dict(sid="J43-09", name="Fortune Talks: partial gap, after the first hour a pull-back into the gap zone on lighter volume "
         "and a hammer / engulfing candle on rising volume, stop-entry beyond it, stop just past the previous close, 1.5R",
         fn=j43_09, ex=j43_09_x, markets=("NSE5",), tfs=(5,), limits=Limits(1), chan="Fortune Talks", video="olPpKCP43WU",
         module="intraday-stocks"),
    dict(sid="J46-01", name="Smart Trader: 5-minute Supertrend (10, 3) flip with the 1-hour RSI (14) at that moment past 50 on "
         "NIFTY's side of its previous close, stop at the Supertrend line, out on the opposite flip or at +1%, entries "
         "09:15-13:00, two a day (none after the target)",
         fn=j46_01, ex=j46_01_x, markets=("NSE5",), tfs=(5,), limits=Limits(2, True, False), chan="SMART TRADER", video="woXX8_aok7A",
         module="intraday-stocks", needs=("sj_nifty",)),
]
