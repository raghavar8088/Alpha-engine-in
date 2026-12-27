"""Stocks Intraday Top 10 (paper): the eleven strategies whose signals come from the paper desk's own code.

./app holds a frozen copy of that code (backend/research of 21 Dec 2026, the version the backtest ran), so a later change to the app never alters these
accounts. The code runs on each share's candles of the last sessions plus today's finished ones, exactly as the desk runs it, and this module hands back
today's trades. engine.desk() turns them into signals.
"""
from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np

NB = 75
IDS = ("TW-01", "EC-02", "J17-04", "J07-02", "QC-03", "J10-04", "J02-10", "J07-01", "G99-03", "J31-02", "J08-04")
FOLDERS = ("youtube_top20_2026_11", "booming_bulls_2026_11", "crypto_playlist_2026_11", "youtube_channels11_2026_11", "youtube_channels20_2026_11",
           "youtube_intraday4_2026_11", "youtube_shortlist_2026_11", "youtube_traderoom_2026_11", "youtube_gold_2026_11", "youtube_index_v2_2026_12",
           "youtube_gold_v2_2026_11", "youtube_gold_50_2026_12", "youtube_gold_100_2026_12", "youtube_gold_scalp_2026_12", "youtube_v2_2026_11",
           "youtube_v2_stocks_2026_12", "youtube_v2_g_2026_12")
_mods: dict = {}


def load(app: Path) -> None:
    """The strategies' code, imported in the desk's own order (premium-paper-service/research.py)."""
    if _mods:
        return
    os.environ.setdefault("PREMIUM_REPO_ROOT", str(app))
    research = app / "backend" / "research"
    path = list(sys.path)
    import importlib
    for f in FOLDERS[:5]:
        sys.path.insert(0, str(research / f))
    for f in ("bb_engine", "bb_markets", "bb_strategies", "yt_engine", "yt_markets", "yt_strategies", "cp_markets", "cp_strategies", "yc_run", "yc_strategies", "zc_strategies"):
        _mods[f] = importlib.import_module(f)
    for f, m in (("youtube_intraday4_2026_11", None), ("youtube_shortlist_2026_11", "ze_strategies"), ("youtube_traderoom_2026_11", "zt_strategies"),
                 ("youtube_gold_2026_11", "zg_strategies"), ("youtube_index_v2_2026_12", "iv_strategies"), ("youtube_gold_v2_2026_11", "gv_strategies"),
                 ("youtube_gold_50_2026_12", "g50_strategies"), ("youtube_gold_100_2026_12", "g100_strategies"), ("youtube_gold_scalp_2026_12", "gsc_strategies"),
                 ("youtube_v2_2026_11", "v2_strategies"), ("youtube_v2_stocks_2026_12", "sj_strategies"), ("youtube_v2_g_2026_12", "sg_strategies")):
        sys.path.insert(0, str(research / f))
        if m:
            _mods[m] = importlib.import_module(m)
    _mods["sj_lib"] = importlib.import_module("sj_lib")
    _mods["path"] = path


def market(name: str, keys: np.ndarray, bars: np.ndarray):
    """One share as the desk builds it. keys: the sessions' day numbers; bars: sessions x 75 x (open, high, low, close, volume), empty where none."""
    base = keys[:, None] * 86400 - 19800 + 33300 + 300 * np.arange(NB)[None, :]
    ok = np.isfinite(bars[:, :, :4]).all(2)
    if ok.sum() < 400:
        return None
    key = np.repeat(keys, NB).reshape(ok.shape)[ok]
    x = bars[ok]
    return _mods["yt_markets"]._finish_stock(name, base[ok].astype(np.int64), x[:, 0].copy(), x[:, 1].copy(), x[:, 2].copy(), x[:, 3].copy(), np.nan_to_num(x[:, 4]), key)


def nifty_context(days: list, bars: np.ndarray) -> dict:
    """{date: (minute of each row, open, high, low, close, the close before)} of NIFTY. Each five-minute candle stands as the minute it ends in: the desk's
    code reads the last row that ended by a given time, and the day's opening."""
    out, before = {}, float("nan")
    for d, x in zip(days, bars):
        k = np.flatnonzero(np.isfinite(x[:, 3]))
        if len(k):
            if before == before:
                out[d] = ((555 + 5 * k + 4).astype(np.int32), x[k, 0], x[k, 1], x[k, 2], x[k, 3], before)
            before = float(x[k[-1], 3])
    return out


class Lists(dict):
    """The morning table as the desk's code reads it: looping over a session shows only that session's list, a share's own earlier rows stay readable."""

    def __init__(self, rows: dict, listed):
        super().__init__({n: r for n, r in rows.items() if n in listed})
        self.all = rows

    def __contains__(self, n):
        return n in self.all

    def __getitem__(self, n):
        return self.all[n]

    def get(self, n, default=None):
        return self.all.get(n, default)


def morning(markets, lists: dict) -> dict:
    """{date: {share: row}}: what is known each morning, for the strategies that rank the day's shares."""
    cx = _mods["sj_lib"].morning([m for m in markets if m is not None])
    return {d: Lists(rows, lists.get(d, ())) for d, rows in cx.items()}


def today(m, ctx: dict, day: str, ids=IDS) -> tuple[dict, dict]:
    """({strategy: [trade]} of the trades entered today, {strategy: error}). Prices as the desk books them."""
    out, bad, cache = {}, {}, {}
    k0 = int(m.d0[m.n_days - 1])
    if str(m.date[m.n_days - 1]) != day:
        return out, bad
    last = len(m.t) - 1
    minute = lambda k: ((int(m.t[k]) + 19800) % 86400 - 33300) // 300                             # noqa: E731
    YCR = _mods["yc_run"]
    for sid in ids:
        try:
            tr = YCR.run(sid, "NSE15" if sid not in FIVE else "NSE5", m, cache, {"ctx": ctx}, None, None)[0]
        except Exception as e:  # noqa: BLE001 - as on the desk: this strategy goes without this share, and it is written down
            bad[sid] = f"{type(e).__name__}: {e}"[:160]
            continue
        rows = []
        for t in tr:
            if t.entry_k < k0:
                continue
            still = t.reason == "time" and t.exit_k == last
            rows.append(dict(eb=minute(t.entry_k), side=int(t.side), entry=float(t.entry), stop=float(t.stop), exit=float(t.exit), xb=minute(t.exit_k),
                             reason=str(t.reason), open=still, open_price=float(m.o[t.entry_k])))
        if rows:
            out[sid] = rows
    return out, bad


FIVE = {"J17-04", "QC-03", "J31-02", "J08-04"}
