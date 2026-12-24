"""PR-12 with the daily trend: gold's 4-hour Supertrend ladder, only its trades on the side of the daily trend (24 Dec 2026).

The owner's ask (24 Dec 2026): "do it", to five gold strategies for both real-money gold desks, this one the only one of them
that needed a paper book of its own. It is version O002 of PR-12's hundred (backend/research/delta_bt/gold56.py, 21 Dec
2026): chosen on spot gold of June 2009 - 2020, up on 2021 - May 2026 and on Delta's own XAUTUSD of 1 Jun - 18 Dec 2026. It did
not pass the luck test: nothing here is proven.

PR-12 (youtube_channels11_2026_11/yc_engine.ladder_trades) holds half its money on the side of the 4-hour Supertrend (10, 3)
from each flip to the next, adds a tenth at every 0.5% against that entry (five at most), and scalps the other way with a tenth
at every further 1% in favour. No stops: everything closes at the next flip.

  the rule   a PR-12 trade is taken only when its side is the daily trend's at its entry: a buy when the last CLOSED UTC day's
             close is above the average of the last 50 closed UTC days' closes, a sell when it is below. The days are built from
             every Delta XAUTUSD minute, weekends included, as the backtest built them (versions2.features2). Fewer than 50
             closed days, or exactly on the average: not taken
  the trades PR-12's own paper trades, unchanged - the desk's code, the same replay, prices and costs. Nothing is priced again:
             a real-money desk that copies this book meets the one delay the backtest measured
  the money  Rs 10 lakh at 1x, every result reinvested, a sixth of it in each trade (catalog.ACCOUNT_MONEY): the most trades it
             held at once in 2009-2020, the backtest's own split

A trade this desk has recorded is kept to its close, whatever a corrected candle later says about the trend; one it has not
recorded is taken only on fresh minutes (cycle._fresh_only's rule). Flat until settings.PR12T_START_T.
"""

from __future__ import annotations

import numpy as np

ORIGINAL = "PR-12"
RULES_MARKET = "XAUUSD"                 # the market PR-12's rules were written for (runner.YC_RULES_MARKET)
SINCE_YM = "2026-10"                    # minutes from here on: 50 closed days long before this book's first trade
DAY = 86400
SMA_DAYS = 50


def trend(t, c) -> tuple[np.ndarray, np.ndarray]:
    """(the UTC days, each one's trend) from the minutes: +1 when the day's last close is above the mean of the last 50 days'
    closes, itself included, -1 below it, 0 before there are 50 days (or exactly on it)."""
    t, c = np.asarray(t, np.int64), np.asarray(c, float)
    if not len(t):
        return np.empty(0, np.int64), np.empty(0, np.int8)
    day = t // DAY * DAY
    last = np.flatnonzero(np.r_[day[1:] != day[:-1], True])
    close, side = c[last], np.zeros(len(last), np.int8)
    if len(last) >= SMA_DAYS:
        mean = np.lib.stride_tricks.sliding_window_view(close, SMA_DAYS).mean(axis=1)
        side[SMA_DAYS - 1:] = np.sign(close[SMA_DAYS - 1:] - mean)
    return day[last], side


def side_at(days: np.ndarray, sides: np.ndarray, t: int) -> int:
    """The trend known at minute `t`: that of the last UTC day that had closed by then (0: none yet)."""
    i = int(np.searchsorted(days, int(t) - DAY, side="right")) - 1
    return int(sides[i]) if i >= 0 else 0


def keep(trades: list, t: np.ndarray, days: np.ndarray, sides: np.ndarray, since_t: int, late_t: float, known: set) -> tuple[list, dict]:
    """(the PR-12 trades this book holds, the latest PR-12 trade's fate for the status page). `t`: the minutes PR-12's rows
    count, `known`: the (entry minute, side) of the trades this desk has recorded, `late_t`: the oldest entry it still takes."""
    out, fate = [], {"n_today": 0, "last_t": None, "today": False, "taken": None, "why": None}
    today = int(t[-1]) // DAY if len(t) else -1
    for x in trades:
        et, side = int(t[x.entry_k]), int(x.side)
        up = side_at(days, sides, et)
        if (et, side) in known:
            take, why = True, None
        elif et < since_t:
            take, why = False, "PR-12 took it before this book started"
        elif et < late_t:
            take, why = False, "its minute reached the desk too late"
        elif not up:
            take, why = False, "there are not 50 closed days of gold yet to read the daily trend from"
        elif side != up:
            take, why = False, f"a {'buy' if side > 0 else 'sell'} against the daily trend, which is {'up' if up > 0 else 'down'}"
        else:
            take, why = True, None
        if take:
            out.append(x)
        if fate["last_t"] is None or et >= fate["last_t"]:
            fate.update(last_t=et, today=et // DAY == today, taken=take, why=why)
        fate["n_today"] += et // DAY == today
    return out, fate
