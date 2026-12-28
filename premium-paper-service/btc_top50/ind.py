"""Indicators on numpy arrays (pandas for the recursive and rolling parts). Every output has the input's length; values
that are not yet defined are NaN. Index i uses bars 0..i only (no look-ahead)."""
from __future__ import annotations

import math

import numpy as np


def _s(x):
    import pandas as pd                             # only the reference versions need it
    return pd.Series(np.asarray(x, np.float64))


def ema(x, n):
    return _s(x).ewm(span=max(int(n), 1), adjust=False, min_periods=max(int(n), 1)).mean().to_numpy()


def rma(x, n):
    n = max(int(n), 1)
    return _s(x).ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean().to_numpy()


def sma(x, n):
    n = max(int(n), 1)
    return _s(x).rolling(n, min_periods=n).mean().to_numpy()


def wma(x, n):
    n = max(int(n), 1)
    x = np.asarray(x, np.float64)
    w = np.arange(1, n + 1, dtype=np.float64)
    out = np.full(len(x), np.nan)
    if len(x) >= n:
        out[n - 1:] = np.convolve(x, w[::-1], mode="valid") / w.sum()
    return out


def hma(x, n):
    n = max(int(n), 2)
    a = wma(x, n // 2)
    b = wma(x, n)
    d = 2 * a - b
    out = np.full(len(d), np.nan)
    ok = ~np.isnan(d)
    if ok.any():
        k = np.argmax(ok)
        out[k:] = wma(d[k:], max(int(math.sqrt(n)), 1))
    return out


def dema(x, n):
    e1 = ema(x, n)
    return 2 * e1 - _ema_nan(e1, n)


def tema(x, n):
    e1 = ema(x, n)
    e2 = _ema_nan(e1, n)
    return 3 * e1 - 3 * e2 + _ema_nan(e2, n)


def _ema_nan(x, n):
    """ema of a series that starts with NaNs."""
    out = np.full(len(x), np.nan)
    ok = ~np.isnan(x)
    if ok.any():
        k = int(np.argmax(ok))
        out[k:] = ema(x[k:], n)
    return out


def ma(x, n, kind="ema"):
    return {"ema": ema, "sma": sma, "wma": wma, "hma": hma, "dema": dema, "tema": tema}.get(kind, ema)(x, n)


def rstd(x, n):
    n = max(int(n), 2)
    return _s(x).rolling(n, min_periods=n).std(ddof=0).to_numpy()


def rmax(x, n):
    n = max(int(n), 1)
    return _s(x).rolling(n, min_periods=n).max().to_numpy()


def rmin(x, n):
    n = max(int(n), 1)
    return _s(x).rolling(n, min_periods=n).min().to_numpy()


def shift(x, k=1):
    x = np.asarray(x, np.float64)
    out = np.full(len(x), np.nan)
    if k < len(x):
        out[k:] = x[:len(x) - k]
    return out


def rsi(c, n=14):
    d = np.diff(np.asarray(c, np.float64), prepend=np.nan)
    up = np.where(d > 0, d, 0.0)
    dn = np.where(d < 0, -d, 0.0)
    up[0] = dn[0] = np.nan
    au, ad = rma(up[1:], n), rma(dn[1:], n)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = 100 - 100 / (1 + au / ad)
    r = np.where(ad == 0, 100.0, r)
    return np.r_[np.nan, r]


def macd(c, f=12, s=26, g=9):
    m = ema(c, f) - ema(c, s)
    sig = np.full(len(m), np.nan)
    ok = ~np.isnan(m)
    if ok.any():
        k = np.argmax(ok)
        sig[k:] = ema(m[k:], g)
    return m, sig, m - sig


def true_range(h, l, c):
    pc = shift(c, 1)
    tr = np.maximum(h - l, np.maximum(np.abs(h - pc), np.abs(l - pc)))
    tr[0] = h[0] - l[0]
    return tr


def atr(h, l, c, n=14):
    return rma(true_range(h, l, c), n)


def supertrend(h, l, c, n=10, mult=3.0):
    """direction +1 / -1 per bar (NaN before ATR exists)."""
    a = atr(h, l, c, n)
    hl2 = (h + l) / 2
    ub, lb = hl2 + mult * a, hl2 - mult * a
    nbar = len(c)
    d = np.full(nbar, np.nan)
    fu, fl = np.nan, np.nan
    cur = 1
    cl = c.tolist(); ubl = ub.tolist(); lbl = lb.tolist()
    for i in range(nbar):
        u, b = ubl[i], lbl[i]
        if u != u:          # NaN
            continue
        if fu != fu:
            fu, fl = u, b
            d[i] = cur
            continue
        pc = cl[i - 1]
        fu = u if (u < fu or pc > fu) else fu
        fl = b if (b > fl or pc < fl) else fl
        if cur == 1 and cl[i] < fl:
            cur = -1
        elif cur == -1 and cl[i] > fu:
            cur = 1
        d[i] = cur
    return d


def adx(h, l, c, n=14):
    up = h - shift(h, 1)
    dn = shift(l, 1) - l
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    mdm = np.where((dn > up) & (dn > 0), dn, 0.0)
    pdm[0] = mdm[0] = 0.0
    tr = true_range(h, l, c)
    atr_ = rma(tr, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = 100 * rma(pdm, n) / atr_
        mdi = 100 * rma(mdm, n) / atr_
        dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    dx = np.where(np.isfinite(dx), dx, 0.0)
    a = np.full(len(c), np.nan)
    ok = ~np.isnan(pdi)
    if ok.any():
        k = np.argmax(ok)
        a[k:] = rma(dx[k:], n)
    return a, pdi, mdi


def psar(h, l, step=0.02, mx=0.2):
    """+1 when SAR is below price (up), -1 above."""
    n = len(h)
    d = np.full(n, np.nan)
    if n < 2:
        return d
    hl, ll = h.tolist(), l.tolist()
    up = hl[1] >= hl[0]
    sar = ll[0] if up else hl[0]
    ep = hl[1] if up else ll[1]
    af = step
    d[0] = 1 if up else -1
    for i in range(1, n):
        sar = sar + af * (ep - sar)
        if up:
            sar = min(sar, ll[i - 1], ll[i - 2] if i >= 2 else ll[i - 1])
            if ll[i] < sar:
                up, sar, ep, af = False, ep, ll[i], step
            elif hl[i] > ep:
                ep, af = hl[i], min(af + step, mx)
        else:
            sar = max(sar, hl[i - 1], hl[i - 2] if i >= 2 else hl[i - 1])
            if hl[i] > sar:
                up, sar, ep, af = True, ep, hl[i], step
            elif ll[i] < ep:
                ep, af = ll[i], min(af + step, mx)
        d[i] = 1 if up else -1
    return d


def stochastic(h, l, c, k=14, d=3, smooth=3):
    hh, ll = rmax(h, k), rmin(l, k)
    with np.errstate(divide="ignore", invalid="ignore"):
        raw = 100 * (c - ll) / (hh - ll)
    raw = np.where(np.isfinite(raw), raw, 50.0)
    raw[np.isnan(hh)] = np.nan
    kk = sma(raw, smooth) if smooth > 1 else raw
    return kk, sma(kk, d)


def cci(h, l, c, n=20):
    tp = (h + l + c) / 3
    m = sma(tp, n)
    out = np.full(len(tp), np.nan)
    n = int(n)
    if len(tp) < n:
        return out
    from numpy.lib.stride_tricks import sliding_window_view
    md = np.full(len(tp), np.nan)
    step = 200_000
    for a in range(0, len(tp) - n + 1, step):
        w = sliding_window_view(tp[a: a + step + n - 1], n)
        md[a + n - 1: a + n - 1 + len(w)] = np.abs(w - w.mean(1, keepdims=True)).mean(1)
    with np.errstate(divide="ignore", invalid="ignore"):
        out = (tp - m) / (0.015 * md)
    return np.where(np.isfinite(out), out, 0.0) * np.where(np.isnan(m), np.nan, 1.0)


def williams_r(h, l, c, n=14):
    hh, ll = rmax(h, n), rmin(l, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = -100 * (hh - c) / (hh - ll)
    return np.where(np.isfinite(r), r, -50.0) * np.where(np.isnan(hh), np.nan, 1.0)


def mfi(h, l, c, v, n=14):
    tp = (h + l + c) / 3
    mf = tp * v
    dtp = np.diff(tp, prepend=np.nan)
    pos = np.where(dtp > 0, mf, 0.0)
    neg = np.where(dtp < 0, mf, 0.0)
    ps, ns = _s(pos).rolling(n, min_periods=n).sum().to_numpy(), _s(neg).rolling(n, min_periods=n).sum().to_numpy()
    with np.errstate(divide="ignore", invalid="ignore"):
        r = 100 - 100 / (1 + ps / ns)
    r = np.where(ns == 0, 100.0, r)
    return np.where(np.isfinite(r), r, 50.0) * np.where(np.isnan(ps), np.nan, 1.0)


def heikin_ashi(o, h, l, c):
    hc = (o + h + l + c) / 4
    # recursion: ho[i] = (ho[i-1] + hc[i-1]) / 2 with ho[0] = (o0 + c0) / 2
    acc = (o[0] + c[0]) / 2
    hcl = hc.tolist()
    out = [acc]
    for i in range(1, len(c)):
        acc = (acc + hcl[i - 1]) / 2
        out.append(acc)
    return np.array(out), hc


def session_id(t_close, day_start_min):
    """session number of each bar (bar belongs to the session of its OPEN time, i.e. close - 1 s)."""
    return (np.asarray(t_close, np.int64) - 1 - day_start_min * 60) // 86400


def vwap_session(h, l, c, v, sid):
    tp = (h + l + c) / 3
    w = np.where(v > 0, v, 1e-9)
    starts = np.r_[True, sid[1:] != sid[:-1]]
    grp = np.cumsum(starts) - 1
    cw = np.cumsum(w)
    cpw = np.cumsum(tp * w)
    cp2w = np.cumsum(tp * tp * w)
    first = np.where(starts)[0]
    base_w = np.r_[0.0, cw][first][grp]
    base_pw = np.r_[0.0, cpw][first][grp]
    base_p2w = np.r_[0.0, cp2w][first][grp]
    W = cw - base_w
    vw = (cpw - base_pw) / W
    var = np.maximum((cp2w - base_p2w) / W - vw * vw, 0.0)
    return vw, np.sqrt(var)


def cross_up(a, b):
    a, b = np.asarray(a, np.float64), np.broadcast_to(np.asarray(b, np.float64), np.shape(a))
    pa, pb = shift(a, 1), shift(np.array(b), 1)
    with np.errstate(invalid="ignore"):
        return (a > b) & (pa <= pb)


def cross_dn(a, b):
    a, b = np.asarray(a, np.float64), np.broadcast_to(np.asarray(b, np.float64), np.shape(a))
    pa, pb = shift(a, 1), shift(np.array(b), 1)
    with np.errstate(invalid="ignore"):
        return (a < b) & (pa >= pb)


def pct_rank(x, lookback):
    """share (0..100) of the last `lookback` values (this one included) that are <= this value."""
    lookback = max(int(lookback), 2)
    s = _s(x)
    r = s.rolling(lookback, min_periods=max(lookback // 2, 2)).rank(pct=True)
    return r.to_numpy() * 100
