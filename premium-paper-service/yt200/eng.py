"""What the strategies of the NIFTY option videos read, and the indicators (a copy of yt592/eng.py, 27 Dec 2026).

The live twin of the study's engine (same names, same arithmetic), on the app's own data:
  NIFTY and Bank Nifty minutes, India VIX, the recorded option chain (one snapshot a minute: best bid and ask, last price, volume, open
  interest; this and next week's expiry, 10 strikes each side of the money), and 5-minute bars of NSE stocks.
A signal is worked out only from what was known at the end of its minute m (0 = 09:15). Everything after the last finished minute is NaN."""
from __future__ import annotations

import math
import warnings
from datetime import date, datetime, timedelta, timezone

import numpy as np

IST = timezone(timedelta(hours=5, minutes=30))
LOT, BANK_LOT = 65, 30
HSP = (0.16, 0.36)                                       # half the buy/sell gap of this week's and next week's options, as measured
NAN = float("nan")
AUCTION = ("2026-08-03", "2026-12-04")                   # NIFTY's own minutes from 15:15 were closing-auction prints on these days
FIXED = {(1, 26), (4, 14), (5, 1), (8, 15), (10, 2), (12, 25)}                 # holidays known for every year


def M(t):
    """'HH:MM' -> minute from 09:15 (an int passes through)"""
    if t is None or isinstance(t, (int, np.integer)): return t
    return int(t[:2]) * 60 + int(t[3:5]) - 555


def hm(m):
    return f"{(m + 555) // 60:02d}:{(m + 555) % 60:02d}"


def last_val(x, m):
    """the last non-NaN value of x at or before m"""
    v = np.asarray(x[: m + 1], float); ok = np.flatnonzero(np.isfinite(v)); return float(v[ok[-1]]) if len(ok) else NAN


def ffill(x):
    x = np.asarray(x, float); ok = np.isfinite(x)
    if ok.all() or not ok.any(): return x.copy()
    j = np.maximum.accumulate(np.where(ok, np.arange(len(x)), -1)); return np.where(j >= 0, x[np.maximum(j, 0)], np.nan)


# ----------------------------------------------------------------------------------------------- indicator library
# All functions are causal: the value at position i uses positions <= i only. NaNs are skipped (the series is
# compressed, computed, and spread back), so a NaN bar keeps the indicator unchanged.
def _valid(x):
    x = np.asarray(x, float); ok = np.isfinite(x); return x, ok


def _spread(ok, y, n):
    out = np.full(n, np.nan); out[ok] = y; return out


def ema(x, n):
    x, ok = _valid(x); v = x[ok]; y = np.full(len(v), np.nan)
    if len(v) >= n:
        a = 2.0 / (n + 1); y[n - 1] = v[:n].mean(); c = y[n - 1]
        for i in range(n, len(v)): c = a * v[i] + (1 - a) * c; y[i] = c
    return _spread(ok, y, len(x))


def rma(x, n):
    """Wilder's average (RSI, ATR, ADX)"""
    x, ok = _valid(x); v = x[ok]; y = np.full(len(v), np.nan)
    if len(v) >= n:
        y[n - 1] = v[:n].mean(); c = y[n - 1]; a = 1.0 / n
        for i in range(n, len(v)): c = a * v[i] + (1 - a) * c; y[i] = c
    return _spread(ok, y, len(x))


def sma(x, n):
    x, ok = _valid(x); v = x[ok]; y = np.full(len(v), np.nan)
    if len(v) >= n: c = np.cumsum(np.insert(v, 0, 0.0)); y[n - 1:] = (c[n:] - c[:-n]) / n
    return _spread(ok, y, len(x))


def wma(x, n):
    x, ok = _valid(x); v = x[ok]; y = np.full(len(v), np.nan)
    if len(v) >= n:
        w = np.arange(1, n + 1, dtype=float); y[n - 1:] = np.convolve(v, w[::-1], "valid") / w.sum()
    return _spread(ok, y, len(x))


def stdev(x, n):
    x, ok = _valid(x); v = x[ok]; y = np.full(len(v), np.nan)
    if len(v) >= n:
        w = np.lib.stride_tricks.sliding_window_view(v, n); y[n - 1:] = w.std(axis=1)
    return _spread(ok, y, len(x))


def rollmax(x, n):
    x, ok = _valid(x); v = x[ok]; y = np.full(len(v), np.nan)
    if len(v) >= n: y[n - 1:] = np.lib.stride_tricks.sliding_window_view(v, n).max(axis=1)
    return _spread(ok, y, len(x))


def rollmin(x, n):
    x, ok = _valid(x); v = x[ok]; y = np.full(len(v), np.nan)
    if len(v) >= n: y[n - 1:] = np.lib.stride_tricks.sliding_window_view(v, n).min(axis=1)
    return _spread(ok, y, len(x))


def rsi(x, n=14):
    x, ok = _valid(x); v = x[ok]
    if not len(v): return np.full(len(x), np.nan)
    d = np.diff(v, prepend=np.nan); d[0] = 0
    up, dn = rma(np.maximum(d, 0), n), rma(np.maximum(-d, 0), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        r = np.where(dn == 0, 100.0, 100 - 100 / (1 + up / dn))
    r[:n] = np.nan
    return _spread(ok, r, len(x))


def true_range(h, l, c):
    """against the close of the last candle that has data, so blank minutes (15:15-15:29, 3 Aug - 4 Dec 2026) do not hide the overnight gap"""
    h, l, c = (np.asarray(z, float) for z in (h, l, c)); ok = np.isfinite(h) & np.isfinite(l) & np.isfinite(c); H, L, C = h[ok], l[ok], c[ok]
    pc = np.concatenate([[np.nan], C[:-1]]) if len(C) else C
    return _spread(ok, np.fmax(H - L, np.fmax(np.abs(H - pc), np.abs(L - pc))), len(c))


def atr(h, l, c, n=14):
    return rma(true_range(h, l, c), n)


def supertrend(h, l, c, n=10, mult=3.0):
    """TradingView's Supertrend -> (line, direction +1 up / -1 down)"""
    ok = np.isfinite(c) & np.isfinite(h) & np.isfinite(l); H, L, C = h[ok], l[ok], c[ok]
    a = atr(H, L, C, n); hl2 = (H + L) / 2; up0, dn0 = hl2 - mult * a, hl2 + mult * a
    N = len(C); line = np.full(N, np.nan); dr = np.full(N, np.nan); up = dn = np.nan; d = 1
    for i in range(N):
        if not np.isfinite(a[i]): continue
        u, w = up0[i], dn0[i]
        if np.isfinite(up) and C[i - 1] > up: u = max(u, up)
        if np.isfinite(dn) and C[i - 1] < dn: w = min(w, dn)
        if np.isfinite(up) and np.isfinite(dn):
            if d == -1 and C[i] > dn: d = 1
            elif d == 1 and C[i] < up: d = -1
        up, dn = u, w; line[i] = up if d == 1 else dn; dr[i] = d
    return _spread(ok, line, len(c)), _spread(ok, dr, len(c))


def macd(x, f=12, s=26, sig=9):
    m = ema(x, f) - ema(x, s); g = ema(m, sig); return m, g, m - g


def bollinger(x, n=20, k=2.0):
    mid = sma(x, n); sd = stdev(x, n); return mid - k * sd, mid, mid + k * sd


def adx(h, l, c, n=14):
    """-> (adx, +DI, -DI)"""
    ok = np.isfinite(c) & np.isfinite(h) & np.isfinite(l); H, L, C = h[ok], l[ok], c[ok]
    up = np.diff(H, prepend=np.nan); dn = -np.diff(L, prepend=np.nan)
    pdm = np.where((up > dn) & (up > 0), up, 0.0); mdm = np.where((dn > up) & (dn > 0), dn, 0.0); pdm[0] = mdm[0] = 0
    tr = rma(true_range(H, L, C), n)
    with np.errstate(divide="ignore", invalid="ignore"):
        pdi = 100 * rma(pdm, n) / tr; mdi = 100 * rma(mdm, n) / tr; dx = 100 * np.abs(pdi - mdi) / (pdi + mdi)
    a = rma(np.nan_to_num(dx, nan=0.0), n); a[: 2 * n] = np.nan
    return _spread(ok, a, len(c)), _spread(ok, pdi, len(c)), _spread(ok, mdi, len(c))


def stoch(h, l, c, n=14, k=3, d=3):
    hh, ll = rollmax(h, n), rollmin(l, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        raw = 100 * (c - ll) / (hh - ll)
    K = sma(raw, k); return K, sma(K, d)


def willr(h, l, c, n=14):
    hh, ll = rollmax(h, n), rollmin(l, n)
    with np.errstate(divide="ignore", invalid="ignore"):
        return -100 * (hh - c) / (hh - ll)


def cci(h, l, c, n=20):
    tp = (h + l + c) / 3; ok = np.isfinite(tp); v = tp[ok]; y = np.full(len(v), np.nan)
    if len(v) >= n:
        w = np.lib.stride_tricks.sliding_window_view(v, n); mu = w.mean(axis=1); md = np.abs(w - mu[:, None]).mean(axis=1)
        with np.errstate(divide="ignore", invalid="ignore"):
            y[n - 1:] = (v[n - 1:] - mu) / (0.015 * md)
    return _spread(ok, y, len(tp))


def psar(h, l, start=0.02, inc=0.02, mx=0.2):
    ok = np.isfinite(h) & np.isfinite(l); H, L = h[ok], l[ok]; N = len(H); out = np.full(N, np.nan); dr = np.full(N, np.nan)
    if N < 3: return _spread(ok, out, len(h)), _spread(ok, dr, len(h))
    up = True; af = start; ep = H[0]; sar = L[0]
    for i in range(1, N):
        sar = sar + af * (ep - sar)
        if up:
            sar = min(sar, L[i - 1], L[i - 2] if i >= 2 else L[i - 1])
            if L[i] < sar: up, sar, ep, af = False, ep, L[i], start
            elif H[i] > ep: ep, af = H[i], min(af + inc, mx)
        else:
            sar = max(sar, H[i - 1], H[i - 2] if i >= 2 else H[i - 1])
            if H[i] > sar: up, sar, ep, af = True, ep, H[i], start
            elif L[i] < ep: ep, af = L[i], min(af + inc, mx)
        out[i] = sar; dr[i] = 1 if up else -1
    return _spread(ok, out, len(h)), _spread(ok, dr, len(h))


def aroon(h, l, n=14):
    """-> (up, down, oscillator = up - down), TradingView's definition (bars since the n+1-bar high / low)"""
    ok = np.isfinite(h) & np.isfinite(l); H, L = h[ok], l[ok]; N = len(H); up = np.full(N, np.nan); dn = np.full(N, np.nan)
    if N > n:
        wh = np.lib.stride_tricks.sliding_window_view(H, n + 1); wl = np.lib.stride_tricks.sliding_window_view(L, n + 1)
        ih = n - np.argmax(wh[:, ::-1], axis=1); il = n - np.argmin(wl[:, ::-1], axis=1)
        up[n:] = 100 * ih / n; dn[n:] = 100 * il / n
    return _spread(ok, up, len(h)), _spread(ok, dn, len(h)), _spread(ok, up - dn, len(h))


def fisher(h, l, n=9):
    """Ehlers Fisher Transform as TradingView draws it -> (fisher, trigger = fisher one bar before)"""
    ok = np.isfinite(h) & np.isfinite(l); hl2 = ((h + l) / 2)[ok]; N = len(hl2); f = np.full(N, np.nan); trg = np.full(N, np.nan)
    hh, ll = rollmax(hl2, n), rollmin(hl2, n); v = 0.0; fp = 0.0
    for i in range(N):
        if not np.isfinite(hh[i]): continue
        x = .66 * ((hl2[i] - ll[i]) / max(hh[i] - ll[i], .001) - .5) + .67 * v; x = min(max(x, -.999), .999); v = x
        fi = .5 * math.log((1 + x) / (1 - x)) + .5 * fp; trg[i] = fp; f[i] = fi; fp = fi
    return _spread(ok, f, len(h)), _spread(ok, trg, len(h))


def heikin(o, h, l, c):
    ok = np.isfinite(c) & np.isfinite(o); O, H, L, C = o[ok], h[ok], l[ok], c[ok]
    hc = (O + H + L + C) / 4; ho = np.empty_like(hc)
    if len(hc): ho[0] = (O[0] + C[0]) / 2
    for i in range(1, len(hc)): ho[i] = (ho[i - 1] + hc[i - 1]) / 2
    hh = np.fmax(H, np.fmax(ho, hc)); hl = np.fmin(L, np.fmin(ho, hc)); n = len(c)
    return _spread(ok, ho, n), _spread(ok, hh, n), _spread(ok, hl, n), _spread(ok, hc, n)


def cross_up(a, b):
    """bool array: a crosses above b at i (a[i] > b[i] and a[i-1] <= b[i-1])"""
    a = np.asarray(a, float); b = np.broadcast_to(np.asarray(b, float), a.shape)
    r = np.zeros(len(a), bool); r[1:] = (a[1:] > b[1:]) & (a[:-1] <= b[:-1]); return r


def cross_dn(a, b):
    a = np.asarray(a, float); b = np.broadcast_to(np.asarray(b, float), a.shape)
    r = np.zeros(len(a), bool); r[1:] = (a[1:] < b[1:]) & (a[:-1] >= b[:-1]); return r


# ----------------------------------------------------------------------------------------------- an index's minutes
class Index:
    """An index's sessions, X [days, 375, open high low close]; a running day is NaN after its last finished minute. live: indicators on small
    candles are worked out from the last weeks only (their warm-up is far shorter)."""
    CAP = {1: 45, 2: 60, 3: 80, 4: 90, 5: 110}

    def __init__(self, name, dates, X, live=False):
        self.name, self.dates, self.X, self.live = name, [str(d) for d in dates], np.asarray(X, float), live
        self.n = len(self.dates); self.pos = {d: i for i, d in enumerate(self.dates)}; self._c = {}

    def bars_all(self, tf):
        """tf-minute candles of every day from 09:15 (the last one of a day may be short) -> dict o h l c [days, nb], a (first minute), e (last
        minute) [nb]; a candle is known at the close of minute e."""
        k = ("bars", tf)
        if k in self._c: return self._c[k]
        nb = -(-375 // tf); pad = nb * tf - 375; X = np.concatenate([self.X, np.full((self.n, pad, 4), np.nan)], 1).reshape(self.n, nb, tf, 4)
        ok = np.isfinite(X[..., 3]); anyok = ok.any(2); first = np.argmax(ok, 2); last = tf - 1 - np.argmax(ok[..., ::-1], 2)
        ii, jj = np.indices((self.n, nb))
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            o = np.where(anyok, X[ii, jj, first, 0], np.nan); c = np.where(anyok, X[ii, jj, last, 3], np.nan)
            h = np.where(anyok, np.nanmax(X[..., 1], 2), np.nan); l = np.where(anyok, np.nanmin(X[..., 2], 2), np.nan)
        a = np.arange(nb) * tf; r = {"o": o, "h": h, "l": l, "c": c, "a": a, "e": np.minimum(a + tf - 1, 374), "nb": nb}
        self._c[k] = r; return r

    def daily_all(self):
        """(open, high, low, close) of every day (today's: so far)"""
        if "daily" in self._c: return self._c["daily"]
        X = self.X; ok = np.isfinite(X[:, :, 3]); first = np.argmax(ok, 1); last = 374 - np.argmax(ok[:, ::-1], 1); r = np.arange(self.n)
        with warnings.catch_warnings():
            warnings.simplefilter("ignore")
            dd = np.stack([X[r, first, 0], np.nanmax(X[:, :, 1], 1), np.nanmin(X[:, :, 2], 1), X[r, last, 3]], 1)
        self._c["daily"] = dd; return dd

    def series(self, name, tf, *args):
        """an indicator on the continuous tf-minute series, [days, nb]. names: ema sma wma rsi rma stdev rollmax rollmin dema tema (n, source
        c o h l hl2 hlc3 ohlc4), hma(n), atr(n), st(n, mult) -> (line, direction), macd(f, s, g) -> (line, signal, histogram), bb(n, k) -> (low,
        middle, high), adx(n) -> (adx, +di, -di), stoch(n, k, d), willr(n), cci(n), psar(), aroon(n), fisher(n), ha() -> (o, h, l, c), vwap(),
        donch(n) -> (high, low) of the n candles BEFORE this one."""
        k = ("ser", name, tf) + tuple(args)
        if k in self._c: return self._c[k]
        B = self.bars_all(tf); w = min(self.n, self.CAP.get(tf, 10 ** 6) if self.live else 10 ** 6); sh = (w, B["nb"])
        f = lambda z: z[-w:].reshape(-1); o, h, l, c = f(B["o"]), f(B["h"]), f(B["l"]), f(B["c"])
        src = {"c": c, "o": o, "h": h, "l": l, "hl2": (h + l) / 2, "hlc3": (h + l + c) / 3, "ohlc4": (o + h + l + c) / 4}
        one = {"ema": ema, "sma": sma, "wma": wma, "rsi": rsi, "rma": rma, "stdev": stdev, "rollmax": rollmax, "rollmin": rollmin}
        if name in one: r = one[name](src[args[1]] if len(args) > 1 else c, args[0])
        elif name in ("dema", "tema"):
            n = args[0]; s_ = src[args[1]] if len(args) > 1 else c; e1 = ema(s_, n); e2 = ema(e1, n)
            r = 2 * e1 - e2 if name == "dema" else 3 * e1 - 3 * e2 + ema(e2, n)
        elif name == "hma": n = args[0]; r = wma(2 * wma(c, max(1, n // 2)) - wma(c, n), max(1, int(round(n ** .5))))
        elif name == "atr": r = atr(h, l, c, args[0])
        elif name == "st": r = supertrend(h, l, c, args[0], args[1])
        elif name == "macd": r = macd(c, *args)
        elif name == "bb": r = bollinger(c, *args)
        elif name == "adx": r = adx(h, l, c, *args)
        elif name == "stoch": r = stoch(h, l, c, *args)
        elif name == "willr": r = willr(h, l, c, *args)
        elif name == "cci": r = cci(h, l, c, *args)
        elif name == "psar": r = psar(h, l, *args)
        elif name == "aroon": r = aroon(h, l, *args)
        elif name == "fisher": r = fisher(h, l, *args)
        elif name == "ha": r = heikin(o, h, l, c)
        elif name == "vwap":
            X = self.X[-w:]; tp = (X[:, :, 1] + X[:, :, 2] + X[:, :, 3]) / 3; okm = np.isfinite(tp)
            cs = np.cumsum(np.where(okm, tp, 0), 1) / np.maximum(np.cumsum(okm, 1), 1); cs[~np.isfinite(X[:, :, 3])] = np.nan
            r = np.where(np.cumsum(okm, 1) > 0, cs, np.nan)[:, B["e"]].reshape(-1)
        elif name == "donch":
            hh, ll = rollmax(h, args[0]), rollmin(l, args[0]); okb = np.isfinite(c)
            def shift(z): v = z[okb]; return _spread(okb, np.concatenate([[np.nan], v[:-1]]) if len(v) else v, len(z))
            r = (shift(hh), shift(ll))
        else: raise KeyError(name)
        def full(z):
            z = z.reshape(sh)
            return z if w == self.n else np.concatenate([np.full((self.n - w, sh[1]), np.nan), z])
        r = tuple(full(z) for z in r) if isinstance(r, tuple) else full(r)
        self._c[k] = r; return r


NIFTY = BANK = VIXI = None                               # set by setup()
TAPES = None                                             # date -> Tape of a recorded session, or None
STOCKS = None                                            # stocks.Stocks
HOLIDAYS: dict = {}
_ON_SETUP = []                                           # caches of the strategy files, emptied when the data changes


def setup(nifty, bank=None, vix=None, tapes=None, stocks=None, holidays=None):
    global NIFTY, BANK, VIXI, TAPES, STOCKS, HOLIDAYS
    NIFTY, BANK, VIXI, TAPES, STOCKS = nifty, bank, vix, tapes, stocks; HOLIDAYS = holidays or {}
    for f in _ON_SETUP: f()


def _bars_all(tf): return NIFTY.bars_all(tf)
def series(name, tf, *args): return NIFTY.series(name, tf, *args)
def daily_all(): return NIFTY.daily_all()


def trading_day(d: date) -> bool:
    return d.weekday() < 5 and (d.month, d.day) not in FIXED and d.isoformat() not in HOLIDAYS


def sessions_to(day: str, exp: str) -> int:
    """trading days from `day` to `exp` (0 on the day itself)"""
    d, e, n = date.fromisoformat(day), date.fromisoformat(exp), 0
    while d < e:
        d += timedelta(days=1); n += trading_day(d) or d == e
    return n


# ------------------------------------------------------------------------------------------------------ option arithmetic
STALE = 3


def _ncdf(x): return 0.5 * (1 + math.erf(x / math.sqrt(2)))


def bs_price(S, K, T, v, cp, r=0.065):
    if v <= 0 or T <= 0: return max(cp * (S - K), 0.0)
    d1 = (math.log(S / K) + (r + v * v / 2) * T) / (v * math.sqrt(T)); d2 = d1 - v * math.sqrt(T)
    if cp > 0: return S * _ncdf(d1) - K * math.exp(-r * T) * _ncdf(d2)
    return K * math.exp(-r * T) * _ncdf(-d2) - S * _ncdf(-d1)


def implied_vol(p, S, K, T, cp, r=0.065):
    lo, hi = 1e-4, 5.0
    if not (np.isfinite(p) and p > 0 and np.isfinite(S)) or bs_price(S, K, T, hi, cp, r) < p: return NAN
    for _ in range(40):
        mid = (lo + hi) / 2
        if bs_price(S, K, T, mid, cp, r) > p: hi = mid
        else: lo = mid
    return (lo + hi) / 2


def years_left(D, m, e=0):
    """time to the slot's expiry (15:30 that day) in years, calendar days, from the close of minute m"""
    return years(D.d, D.exp_slot_date[e], m)


def years(day, exp, m):
    mins = (date.fromisoformat(exp) - date.fromisoformat(day)).days * 1440 + (375 - (np.asarray(m) + 1)); r = np.maximum(mins, 1) / (365 * 1440)
    return float(r) if np.ndim(m) == 0 else r


def _first_trade(o, q0, q1):
    """first minute in [q0, q1) with a trade -> (minute, open)"""
    for q in range(q0, min(q1, 375)):
        if np.isfinite(o["o"][q]): return q, o["o"][q]
        if np.isfinite(o["c"][q]): return q, o["c"][q]
    return None


def fresh(o, m):
    """True if the contract traded within the last STALE minutes at minute m"""
    f = np.flatnonzero(np.isfinite(o["c"][max(m - STALE, 0): m + 1])); return len(f) > 0


# ------------------------------------------------------------------------------------------------------ a recorded session
class Tape:
    """One session of the recorded option chain, a row a minute: slot u holds the quotes taken just after minute u - 1 ended (slot 0: the open).
    q: {(expiry, strike, 'C' | 'P'): array [377, 5] = last price, best bid, best ask, open interest, volume of the day so far}."""

    def __init__(self, day, exps, q, spot, vix, t):
        self.date, self.exps, self.q = day, sorted(e for e in exps if e >= day), q
        self.spot, self.vix, self.t = spot, vix, t                             # [377]; t: epoch seconds of the snapshot, NaN without one
        self.on = np.isfinite(t); f = np.flatnonzero(self.on); self.last = int(f[-1]) if len(f) else -1; self._px = {}

    @staticmethod
    def slots(day):
        y = date.fromisoformat(day); return int(datetime(y.year, y.month, y.day, 9, 15, tzinfo=IST).timestamp())

    @classmethod
    def of_chain(cls, ch):
        """from the desk's own reader (ze_opt.ChainDay)"""
        t0 = cls.slots(ch.date); u = (np.asarray(ch.t) - t0) // 60; keep = {}
        for i, x in enumerate(u):
            if 0 <= x < 377 and int(x) not in keep: keep[int(x)] = i
        us, ix = np.array(sorted(keep), int), np.array([keep[x] for x in sorted(keep)], int)
        def spread(a, shape=()):
            out = np.full((377,) + shape, np.nan); out[us] = np.asarray(a, float)[ix]; return out
        return cls(ch.date, ch.exp, {k: spread(a, (5,)) for k, a in ch.q.items()}, spread(ch.spot), spread(ch.vix), spread(ch.t))

    def cut(self, u):
        """what was recorded by slot u (a contract first recorded later is not there)"""
        def c(a): b = a.copy(); b[u + 1:] = np.nan; return b
        return Tape(self.date, self.exps, {k: c(a) for k, a in self.q.items() if np.isfinite(a[:u + 1, :3]).any()}, c(self.spot), c(self.vix), c(self.t))

    def px(self, key):
        """the price at every slot: the last trade, moved inside the best bid and ask when it is older than they are; [377]"""
        if key not in self._px:
            a = self.q.get(key)
            if a is None: self._px[key] = None
            else:
                p, b, s = a[:, 0], a[:, 1], a[:, 2]; two = (b > 0) & (s >= b)
                with np.errstate(invalid="ignore"):
                    p = np.where(p > 0, p, np.nan); x = np.where(two, np.where(np.isfinite(p), np.clip(p, b, s), (b + s) / 2), p)
                self._px[key] = x
        return self._px[key]


class Bars:
    """one day's tf-minute candles: o h l c [n], a e (first / last minute); candles that are not finished are NaN"""
    def __init__(self, D, tf):
        B = D.IX.bars_all(tf); i = D.ix; self.tf = tf; self.a, self.e = B["a"], B["e"]
        self.o, self.h, self.l, self.c = (D._mask_b(B[x][i].copy(), B["e"]) for x in "ohlc"); self.n = B["nb"]

    def at(self, m):
        """index of the last candle complete at the close of minute m (-1 if none)"""
        return int(np.searchsorted(self.e, m, side="right")) - 1


class IxDay:
    """One session of an index. cut: the last finished minute (None: the whole day)."""

    def __init__(self, IX, i, cut=None):
        self.IX, self.ix, self.t, self.d, self.cut, self._oc = IX, i, i, IX.dates[i], cut, {}
        X = IX.X[i].copy()
        if cut is not None: X[cut + 1:] = np.nan
        self.O, self.H, self.L, self.C = X.T; self.Cf = ffill(self.C)
        self.PO, self.PH, self.PL, self.PC = (float(z) for z in IX.daily_all()[i - 1]) if i > 0 else (NAN,) * 4
        f = np.flatnonzero(np.isfinite(self.O)); self.open = float(self.O[f[0]]) if len(f) else NAN
        self.gap = 100 * (self.open - self.PC) / self.PC if len(f) else NAN

    def daily(self, k=1):
        """(open, high, low, close) of the trading day k days before (k >= 1)"""
        assert k >= 1, "today's daily candle is not known yet"
        return tuple(float(z) for z in self.IX.daily_all()[self.ix - k]) if self.ix >= k else (NAN,) * 4

    def daily_series(self, n):
        """the last n days' (open, high, low, close) before today, oldest first, array [n, 4]"""
        return self.IX.daily_all()[max(self.ix - n, 0): self.ix].copy()

    def prev_minutes(self, k=1):
        """the 1-minute candles of k days before [375, 4]"""
        return self.IX.X[self.ix - k].copy()

    def _mask_b(self, x, e):
        if self.cut is not None: x[e > self.cut] = np.nan
        return x

    def bars(self, tf):
        k = ("b", tf)
        if k not in self._oc: self._oc[k] = Bars(self, tf)
        return self._oc[k]

    def ind(self, name, tf, *args):
        """today's values of an indicator on the tf-minute candles (see Index.series)"""
        r = self.IX.series(name, tf, *args); e = self.IX.bars_all(tf)["e"]
        return tuple(self._mask_b(z[self.ix].copy(), e) for z in r) if isinstance(r, tuple) else self._mask_b(r[self.ix].copy(), e)

    def ind_prev(self, name, tf, *args, k=1):
        """an indicator's values on day -k (yesterday = 1)"""
        r = self.IX.series(name, tf, *args)
        return tuple(z[self.ix - k].copy() for z in r) if isinstance(r, tuple) else r[self.ix - k].copy()

    def vwap(self, m):
        """the day's average price up to minute m (equal weight: an index has no volume)"""
        tp = (self.H[: m + 1] + self.L[: m + 1] + self.C[: m + 1]) / 3; return float(np.nanmean(tp)) if np.isfinite(tp).any() else NAN


class Day(IxDay):
    """NIFTY's session with its options, India VIX, Bank Nifty (bn), India VIX's own candles (vx) and the stocks."""

    def __init__(self, tape, cut=None, closed=False):
        i = NIFTY.pos[tape.date]; super().__init__(NIFTY, i, cut); self.tape, self.closed = tape, closed
        self.upto = 374 if closed else min(tape.last - 1, cut if cut is not None else 374)
        self.near = tape.exps[0] if tape.exps else self.d; self.next = tape.exps[1] if len(tape.exps) > 1 else self.near
        self.exp_slot_date = (self.near, self.next); self.dte = sessions_to(self.d, self.near); self.is_exp = self.near == self.d
        self.before_exp = self.dte == 1; self.wd = date.fromisoformat(self.d).weekday()
        v = ffill(tape.vix)[1:376].copy()
        if cut is not None: v[cut + 1:] = np.nan
        self.vix = v
        self.bn = IxDay(BANK, BANK.pos[self.d], cut) if BANK is not None and self.d in BANK.pos else None
        self.vx = IxDay(VIXI, VIXI.pos[self.d], cut) if VIXI is not None and self.d in VIXI.pos else None

    def prev(self, k=1):
        """the session k days before with its options, or None if it was not recorded"""
        key = ("pd", k)
        if key not in self._oc:
            t = TAPES(NIFTY.dates[self.ix - k]) if TAPES is not None and self.ix >= k else None
            self._oc[key] = Day(t, closed=True) if t is not None and t.date in NIFTY.pos else None
        return self._oc[key]

    def atm(self, m, px=None):
        return int(math.floor((self.Cf[m] if px is None else px) / 50 + .5)) * 50

    # --- options -------------------------------------------------------------------------------------------------------
    def opt(self, s, K, e=0):
        """option candles of strike K (s 1 call / -1 put, e 0 this week's / 1 next week's expiry): dict o h l c (NaN in minutes without a trade)
        cf (close carried forward) v (volume) oi (open interest); None if not recorded today. One price a minute is recorded, so a candle's
        high and low are its two ends. Read-only arrays."""
        K = int(K); k = (s, K, e)
        if k in self._oc: return self._oc[k]
        key = (self.exp_slot_date[e], float(K), "C" if s > 0 else "P"); p = self.tape.px(key)
        if p is None or not np.isfinite(p[1:376] if self.cut is None else p[1: self.cut + 2]).any(): self._oc[k] = None; return None
        a = self.tape.q[key]; vol = ffill(a[:, 4]); vol = np.where(np.isfinite(vol), vol, 0.0); v = np.maximum(np.diff(vol[:376]), 0.0); v[0] = max(vol[1], 0.0)
        o, c, oi = p[:375].copy(), p[1:376].copy(), a[1:376, 3].copy(); o = np.where(np.isfinite(o), o, c); none = v <= 0
        o[none] = c[none] = np.nan; v = np.where(none, np.nan, v)
        if self.cut is not None:
            for z in (o, c, oi, v): z[self.cut + 1:] = np.nan
        r = {"o": o, "h": np.fmax(o, c), "l": np.fmin(o, c), "c": c, "cf": ffill(c), "v": v, "oi": oi, "K": K, "s": s, "e": e}
        self._oc[k] = r; return r

    def opt_prev(self, s, K, e=0, k=1):
        """the same contract (same expiry date) k trading days before, or None"""
        P = self.prev(k)
        if P is None: return None
        exp = self.exp_slot_date[e]; e2 = 0 if P.near == exp else (1 if P.next == exp else None)
        return None if e2 is None else P.opt(s, K, e2)

    def quoted(self, s, K, m, e=0):
        """True if the contract had a price at the end of minute m (or at most 3 minutes earlier)"""
        p = self.tape.px((self.exp_slot_date[e], float(K), "C" if s > 0 else "P")); return p is not None and bool(np.isfinite(p[max(m - 2, 0): m + 2]).any())

    def strikes(self, m=None, e=0):
        """the recorded strikes (this week's); m: only those whose call and put had a price at the end of minute m"""
        if m is not None: return [K for K in self.strikes() if self.quoted(1, K, m, e) and self.quoted(-1, K, m, e)]
        if "ks" not in self._oc: self._oc["ks"] = sorted({int(k[1]) for k in self.tape.q if k[0] == self.near})
        return self._oc["ks"]

    def chain(self, m, e=0):
        """at minute m: list of (K, call close, put close, call OI, put OI, call volume to m, put volume to m) for strikes with a price"""
        out = []
        for K in self.strikes():
            c, p = self.opt(1, K, e), self.opt(-1, K, e); cc = c["cf"][m] if c else NAN; pc = p["cf"][m] if p else NAN
            if np.isfinite(cc) or np.isfinite(pc):
                out.append((K, cc, pc, last_val(c["oi"], m) if c else NAN, last_val(p["oi"], m) if p else NAN,
                            float(np.nansum(c["v"][: m + 1])) if c else 0.0, float(np.nansum(p["v"][: m + 1])) if p else 0.0))
        return out

    def by_premium(self, s, m, target, e=0, lo=None, hi=None):
        """the strike whose option (side s) closed nearest `target` rupees at minute m (optionally within lo..hi)"""
        best = None
        for K in self.strikes():
            o = self.opt(s, K, e)
            if o is None: continue
            p = o["cf"][m]
            if not np.isfinite(p) or not fresh(o, m) or (lo is not None and p < lo) or (hi is not None and p > hi): continue
            if best is None or abs(p - target) < best[0]: best = (abs(p - target), K)
        return None if best is None else best[1]

    # --- stocks --------------------------------------------------------------------------------------------------------
    def stk(self, sym):
        """a stock's 5-minute candles today: dict o h l c v [75] (NaN until finished), pc = yesterday's close; None without data"""
        k = ("stk", sym)
        if k not in self._oc: self._oc[k] = STOCKS.day(self.d, sym, self.cut) if STOCKS is not None else None
        return self._oc[k]

    def moves(self, m):
        """{NIFTY 50 stock: % change from yesterday's close at the end of minute m} (its last finished 5-minute candle)"""
        j = (m + 1) // 5 - 1; k = ("mv", j)
        if k not in self._oc: self._oc[k] = STOCKS.moves(self.d, j) if STOCKS is not None and j >= 0 else {}
        return self._oc[k]

    def breadth(self, m):
        """(advancing, declining) NIFTY 50 stocks at the end of minute m; (0, 0) if unknown"""
        v = list(self.moves(m).values()); return sum(x > 0 for x in v), sum(x < 0 for x in v)

    def sectors(self, m):
        """{sector: average % change of its NIFTY 50 stocks} at the end of minute m, strongest first"""
        mv = self.moves(m); out = {}
        for sec, names in SECTORS.items():
            v = [mv[n] for n in names if n in mv]
            if v: out[sec] = float(np.mean(v))
        return dict(sorted(out.items(), key=lambda kv: -kv[1]))


SECTORS = {
    "bank": ("HDFCBANK", "ICICIBANK", "SBIN", "AXISBANK", "KOTAKBANK", "INDUSINDBK"),
    "finance": ("BAJFINANCE", "BAJAJFINSV", "SHRIRAMFIN", "JIOFIN", "HDFCLIFE", "SBILIFE"),
    "it": ("TCS", "INFY", "HCLTECH", "TECHM", "WIPRO"),
    "oil": ("RELIANCE", "ONGC", "COALINDIA", "NTPC", "POWERGRID"),
    "auto": ("M&M", "MARUTI", "BAJAJ-AUTO", "EICHERMOT", "HEROMOTOCO", "TMPV"),
    "fmcg": ("ITC", "HINDUNILVR", "NESTLEIND", "TATACONSUM", "BRITANNIA"),
    "metal": ("TATASTEEL", "JSWSTEEL", "HINDALCO", "ADANIENT"),
    "pharma": ("SUNPHARMA", "DRREDDY", "CIPLA", "APOLLOHOSP", "MAXHEALTH"),
    "other": ("LT", "BHARTIARTL", "TITAN", "ASIANPAINT", "ULTRACEMCO", "GRASIM", "ADANIPORTS", "BEL", "TRENT", "ETERNAL", "INDIGO"),
}
NIFTY50 = tuple(n for v in SECTORS.values() for n in v)
