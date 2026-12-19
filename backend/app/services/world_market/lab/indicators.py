"""Indicators on CLOSED bars (numpy arrays, oldest first). Every function returns an array the length of its input,
NaN where there is not enough history; nothing reads a bar that has not closed (clm.repainting-lookahead)."""

from __future__ import annotations

import numpy as np
import pandas as pd

NAN = float("nan")


def _s(x) -> pd.Series:
    return pd.Series(np.asarray(x, dtype=float))


def sma(x, n: int) -> np.ndarray:
    return _s(x).rolling(n, min_periods=n).mean().to_numpy(copy=True)


def ema(x, n: int) -> np.ndarray:
    s = _s(x)
    out = s.ewm(span=n, adjust=False, min_periods=n).mean().to_numpy(copy=True)
    return out


def rma(x, n: int) -> np.ndarray:
    """Wilder's moving average (RSI, ATR, ADX)."""
    return _s(x).ewm(alpha=1.0 / n, adjust=False, min_periods=n).mean().to_numpy(copy=True)


def stdev(x, n: int) -> np.ndarray:
    return _s(x).rolling(n, min_periods=n).std(ddof=0).to_numpy(copy=True)


def highest(x, n: int) -> np.ndarray:
    return _s(x).rolling(n, min_periods=n).max().to_numpy(copy=True)


def lowest(x, n: int) -> np.ndarray:
    return _s(x).rolling(n, min_periods=n).min().to_numpy(copy=True)


def prior_highest(x, n: int) -> np.ndarray:
    """The highest of the n bars BEFORE each bar (a channel the current bar can break)."""
    h = highest(x, n)
    return np.concatenate([[NAN], h[:-1]]) if len(h) else h


def prior_lowest(x, n: int) -> np.ndarray:
    lo = lowest(x, n)
    return np.concatenate([[NAN], lo[:-1]]) if len(lo) else lo


def true_range(h, l, c) -> np.ndarray:
    h, l, c = (np.asarray(a, dtype=float) for a in (h, l, c))
    pc = np.concatenate([[NAN], c[:-1]])
    tr = np.nanmax(np.vstack([h - l, np.abs(h - pc), np.abs(l - pc)]), axis=0)
    return tr


def atr(h, l, c, n: int = 14) -> np.ndarray:
    return rma(true_range(h, l, c), n)


def rsi(c, n: int = 14) -> np.ndarray:
    c = np.asarray(c, dtype=float)
    d = np.diff(c, prepend=NAN)
    up = rma(np.where(d > 0, d, 0.0), n)
    dn = rma(np.where(d < 0, -d, 0.0), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        rs = up / dn
        out = 100.0 - 100.0 / (1.0 + rs)
    out = np.where((dn == 0) & (up > 0), 100.0, out)
    out[: n] = NAN
    return out


def adx(h, l, c, n: int = 14) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """(ADX, +DI, -DI)."""
    h, l, c = (np.asarray(a, dtype=float) for a in (h, l, c))
    up = np.diff(h, prepend=NAN)
    dn = -np.diff(l, prepend=NAN)
    pdm = np.where((up > dn) & (up > 0), up, 0.0)
    ndm = np.where((dn > up) & (dn > 0), dn, 0.0)
    tr = rma(true_range(h, l, c), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = 100 * rma(pdm, n) / tr
        ndi = 100 * rma(ndm, n) / tr
        dx = 100 * np.abs(pdi - ndi) / (pdi + ndi)
    return rma(np.nan_to_num(dx, nan=0.0), n) * np.where(np.isnan(dx), NAN, 1.0), pdi, ndi


def bollinger(c, n: int = 20, k: float = 2.0):
    """(middle, upper, lower, width as a fraction of the middle)."""
    m = sma(c, n)
    s = stdev(c, n)
    up, lo = m + k * s, m - k * s
    with np.errstate(divide="ignore", invalid="ignore"):
        w = (up - lo) / m
    return m, up, lo, w


def keltner(h, l, c, n: int = 20, k: float = 1.5):
    m = ema(c, n)
    a = atr(h, l, c, n)
    return m, m + k * a, m - k * a


def macd(c, fast: int = 12, slow: int = 26, sig: int = 9):
    line = ema(c, fast) - ema(c, slow)
    signal = _s(line).ewm(span=sig, adjust=False, min_periods=sig).mean().to_numpy(copy=True)
    return line, signal, line - signal


def roc(c, n: int) -> np.ndarray:
    c = np.asarray(c, dtype=float)
    out = np.full(len(c), NAN)
    if len(c) > n:
        out[n:] = c[n:] / c[:-n] - 1.0
    return out


def supertrend(h, l, c, n: int = 10, k: float = 3.0) -> tuple[np.ndarray, np.ndarray]:
    """(line, direction +1/-1). Standard band-ratchet construction on closed bars."""
    h, l, c = (np.asarray(a, dtype=float) for a in (h, l, c))
    a = atr(h, l, c, n)
    hl2 = (h + l) / 2
    ub, lb = hl2 + k * a, hl2 - k * a
    fub, flb = ub.copy(), lb.copy()
    line = np.full(len(c), NAN)
    d = np.zeros(len(c))
    for i in range(len(c)):
        if np.isnan(a[i]):
            continue
        if i > 0 and not np.isnan(fub[i - 1]):
            fub[i] = ub[i] if (ub[i] < fub[i - 1] or c[i - 1] > fub[i - 1]) else fub[i - 1]
            flb[i] = lb[i] if (lb[i] > flb[i - 1] or c[i - 1] < flb[i - 1]) else flb[i - 1]
        prev = d[i - 1] if i > 0 else 0
        if prev == 0:
            d[i] = 1 if c[i] >= hl2[i] else -1
        elif prev == 1:
            d[i] = -1 if c[i] < flb[i] else 1
        else:
            d[i] = 1 if c[i] > fub[i] else -1
        line[i] = flb[i] if d[i] == 1 else fub[i]
    d[np.isnan(line)] = 0
    return line, d


def session_vwap(t, h, l, c, v, anchor_s: int = 86400, offset_s: int = 0):
    """VWAP anchored at each UTC day (or any fixed period) with its volume-weighted standard deviation.
    Returns (vwap, sd)."""
    t = np.asarray(t, dtype=np.int64)
    tp = (np.asarray(h, dtype=float) + np.asarray(l, dtype=float) + np.asarray(c, dtype=float)) / 3
    v = np.nan_to_num(np.asarray(v, dtype=float), nan=0.0)
    key = (t - offset_s) // anchor_s
    out = np.full(len(t), NAN)
    sd = np.full(len(t), NAN)
    pv = pv2 = vv = 0.0
    last = None
    for i in range(len(t)):
        if key[i] != last:
            pv = pv2 = vv = 0.0
            last = key[i]
        w = v[i] if v[i] > 0 else 1e-9
        pv += tp[i] * w
        pv2 += tp[i] * tp[i] * w
        vv += w
        out[i] = pv / vv
        sd[i] = max(pv2 / vv - out[i] ** 2, 0.0) ** 0.5
    return out, sd


def swings(h, l, left: int = 3, right: int = 3) -> tuple[np.ndarray, np.ndarray]:
    """Confirmed fractal swing highs/lows: arrays with the swing price at the bar where it is CONFIRMED (right bars
    later), NaN elsewhere. A swing is never visible before its confirmation bar has closed."""
    h, l = np.asarray(h, dtype=float), np.asarray(l, dtype=float)
    n = len(h)
    sh, sl = np.full(n, NAN), np.full(n, NAN)
    for i in range(left, n - right):
        win_h = h[i - left: i + right + 1]
        win_l = l[i - left: i + right + 1]
        if h[i] == np.max(win_h) and np.sum(win_h == h[i]) == 1:
            sh[i + right] = h[i]
        if l[i] == np.min(win_l) and np.sum(win_l == l[i]) == 1:
            sl[i + right] = l[i]
    return sh, sl


def last_valid(x, k: int = 1, upto: int | None = None) -> list[tuple[int, float]]:
    """The last k (index, value) pairs of non-NaN entries at or before `upto` (default: the end), newest first."""
    x = np.asarray(x, dtype=float)
    end = len(x) - 1 if upto is None else upto
    out = []
    i = end
    while i >= 0 and len(out) < k:
        if not np.isnan(x[i]):
            out.append((i, float(x[i])))
        i -= 1
    return out


def pct_rank(x, n: int) -> np.ndarray:
    """Where each value sits within its trailing n values (0-1, inclusive of itself; NaNs ignored). NaN when the value
    is NaN or fewer than max(10, n/4) values are known."""
    from numpy.lib.stride_tricks import sliding_window_view
    x = np.asarray(x, dtype=float)
    out = np.full(len(x), NAN)
    if len(x) == 0:
        return out
    minp = max(10, n // 4)
    pad = np.concatenate([np.full(n - 1, NAN), x])
    w = sliding_window_view(pad, n)                  # row i = the n values ending at i
    with np.errstate(invalid="ignore"):
        le = (w <= x[:, None]).sum(axis=1)
    cnt = (~np.isnan(w)).sum(axis=1)
    out = le / np.where(cnt > 0, cnt, 1)
    out[(cnt < minp) | np.isnan(x)] = NAN
    return out


def linreg_slope(x, n: int) -> np.ndarray:
    x = np.asarray(x, dtype=float)
    out = np.full(len(x), NAN)
    if len(x) < n:
        return out
    xs = np.arange(n, dtype=float)
    xm = xs.mean()
    den = ((xs - xm) ** 2).sum()
    for i in range(n - 1, len(x)):
        w = x[i - n + 1: i + 1]
        if np.isnan(w).any():
            continue
        out[i] = ((xs - xm) * (w - w.mean())).sum() / den
    return out


def fin(*vals) -> bool:
    """All values are finite numbers."""
    for v in vals:
        try:
            if v is None or not np.isfinite(float(v)):
                return False
        except (TypeError, ValueError):
            return False
    return True
