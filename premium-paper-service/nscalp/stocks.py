"""5-minute candles of NSE stocks for the strategies that read breadth, sectors or heavyweights. Read-only."""
from __future__ import annotations

import numpy as np

from nscalp import eng as E


class Stocks:
    """a: {o h l c v: [stocks, sessions, 75]} (NaN where a candle is missing or not finished)"""

    def __init__(self, names, dates, a):
        self.names, self.dates, self.a, self._yc = list(names), [str(d) for d in dates], a, {}
        self.ni = {n: i for i, n in enumerate(self.names)}; self.di = {d: i for i, d in enumerate(self.dates)}
        c = np.asarray(a["c"], float); ok = np.isfinite(c); last = 74 - np.argmax(ok[:, :, ::-1], 2); i, j = np.indices(last.shape)
        self.close = np.where(ok.any(2), c[i, j, last], np.nan)              # each session's last price

    def _pc(self, i, t):
        if t not in self._yc:                                                 # yesterday's close of every stock, worked out once a day
            v = self.close[:, max(t - 5, 0): t]; f = np.isfinite(v); k = v.shape[1] - 1 - np.argmax(f[:, ::-1], 1) if v.shape[1] else None
            self._yc[t] = np.where(f.any(1), v[np.arange(len(v)), k], np.nan) if v.shape[1] else np.full(len(v), np.nan)
        return float(self._yc[t][i])

    def day(self, d, sym, cut=None):
        """today's 5-minute candles of a stock: dict o h l c v [75] (candle j covers minutes 5j .. 5j+4), pc = yesterday's close"""
        i, t = self.ni.get(sym), self.di.get(d)
        if i is None or t is None: return None
        r = {k: np.array(self.a[k][i, t], float) for k in "ohlcv"}
        if cut is not None:
            for k in "ohlcv": r[k][(cut + 1) // 5:] = np.nan
        r["pc"] = self._pc(i, t); return r

    def moves(self, d, j):
        """{NIFTY 50 stock: % change from yesterday's close at the end of 5-minute candle j}"""
        t = self.di.get(d); out = {}
        if t is None: return out
        for n in E.NIFTY50:
            i = self.ni.get(n)
            if i is None: continue
            c = np.asarray(self.a["c"][i, t, max(j - 2, 0): j + 1], float); c = c[np.isfinite(c)]; pc = self._pc(i, t)
            if len(c) and pc == pc and abs(c[-1] / pc - 1) < .2: out[n] = 100 * (float(c[-1]) / pc - 1)     # (a split day is left out)
        return out
