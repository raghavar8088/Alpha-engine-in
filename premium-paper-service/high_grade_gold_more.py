"""High Grade Gold, accounts 11 to 20: places 11 to 20 of round 1,480 of the gold swing search, paper traded forward on Delta's XAUTUSD (29 Dec 2026).

The owner's ask (29 Dec 2026), with the table of that round's twenty best accounts: "also add these 20 strategies for the paper trading in the Premium
Strategies module". Places 1 to 10 are HGG-01 .. HGG-10 and trade since 28 December (high_grade_gold.py); these are the other ten. They made +704% to +1,323%
on the two years they were chosen on (26 December 2024 - 24 December 2026). Nothing here is proven. Never re-tune them.

The engine is high_grade_gold.py itself, loaded a second time with the rows of high_grade_gold_more_rows.py and two more chart rules. Its state, its signals and
its files are its own, so the first ten never see it. Nothing here can reach an exchange."""

from __future__ import annotations

import hashlib
import importlib.util
import sys

import numpy as np
import pandas as pd

import high_grade_gold as _FIRST
import high_grade_gold_more_rows as _ROWS

STATE_ID = FOLDER = "high_grade_gold_more"


def _engine():
    spec = importlib.util.spec_from_file_location("high_grade_gold_second", _FIRST.__file__)
    X = importlib.util.module_from_spec(spec)
    sys.modules["high_grade_gold_second"] = X
    spec.loader.exec_module(X)
    X.SIGNALS, X.MEMBERS, X.ACCOUNTS = _ROWS.SIGNALS, _ROWS.MEMBERS, _ROWS.ACCOUNTS
    X.IDS, X.STATE_ID = tuple(a for a, _ in _ROWS.ACCOUNTS), STATE_ID
    X.ROWS = hashlib.md5(repr((_ROWS.MEMBERS, _ROWS.ACCOUNTS, _ROWS.SIGNALS)).encode()).hexdigest()
    X.HOME = {**X.HOME, 23: "Ichimoku cloud, daily", 29: "Hull average turn"}
    return X


E = _engine()
IDS = E.IDS


def _wma(x: pd.Series, n: int) -> pd.Series:
    w = np.arange(1, n + 1) / (n * (n + 1) / 2)
    v = x.to_numpy(float)
    out = np.full(len(v), np.nan)
    if len(v) >= n:
        out[n - 1:] = np.lib.stride_tricks.sliding_window_view(v, n) @ w
    return pd.Series(out, index=x.index)


class Market(E.Market):
    """The first ten's market with two more chart rules."""

    def _rule(self, f: int, tf: int, a: float, b: float, c: float, d: float) -> list:
        if f not in (23, 29):
            return super()._rule(f, tf, a, b, c, d)
        x, A = self.candles(tf), int(a)
        H, L, C = x.H, x.L, x.C
        if f == 23:                                                                          # Ichimoku A, 3A, 6A: the close leaves the cloud
            if int(d) != 0:
                raise ValueError((f, d))
            mid = lambda n: (H.rolling(n).max() + L.rolling(n).min()) / 2                    # noqa: E731
            u, v = ((mid(A) + mid(3 * A)) / 2).shift(3 * A), mid(6 * A).shift(3 * A)
            top, low = pd.concat([u, v], axis=1).max(axis=1, skipna=False), pd.concat([u, v], axis=1).min(axis=1, skipna=False)
            s = E.starts(E.state(C > top, C < low))
        else:                                                                                # the Hull average of A candles turns
            h = _wma(2 * _wma(C, max(A // 2, 1)) - _wma(C, A), max(int(np.sqrt(A)), 1))
            s = E.starts(E.state(h > h.shift(), h <= h.shift()))
        far, nx, sv = np.where(s > 0, (C - L) / C, (H - C) / C), x["next"].to_numpy(), s.to_numpy()
        return [(int(nx[i]), int(sv[i]), float(far[i])) for i in np.flatnonzero(sv) if nx[i] < self.n]


_tuned = E.tuned


def tuned():
    """The second engine's own copy of gold_tuned.py: E.tuned keeps its copy under one name, which stays the first ten's."""
    mine, name = "high_grade_gold_second_tuned", "high_grade_gold_tuned"
    if mine not in sys.modules:
        kept = sys.modules.pop(name, None)
        try:
            sys.modules[mine] = _tuned()
        finally:
            sys.modules.pop(name, None)
            if kept is not None:
                sys.modules[name] = kept
    return sys.modules[mine]


E.Market, E.tuned = Market, tuned
new_state, advance, documents, signal, Pass = E.new_state, E.advance, E.documents, E.signal, E.Pass
