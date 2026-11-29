"""Data-quality rules applied to Delta's traded series before any analysis.

Delta India's BTCUSD perpetual launched on 18 Dec 2023, but its book stayed nearly empty for weeks: read on 28 Nov
2026, 28 daily bars between 29 Dec 2023 and 30 Jan 2024 had a single price (high == low) on 0-21 contracts, and the
median daily volume was 0 contracts in January 2024, about 3,000 in February and 10,700 in March - against about
20 million a day in November 2026. Bars from that period describe an empty order book, not bitcoin, so analyses start
only once the venue traded liquidly: the first UTC day of a run of complete days that each traded at least the
dataset's minimum volume with a price range. The rule and its threshold are recorded with every experiment."""

from __future__ import annotations

import numpy as np

from . import config as C


def liquid_start(t, h, l, v, seconds: int, min_day: float | None, run: int | None = None) -> int | None:
    """The start (unix seconds, 00:00 UTC) of the first day of `run` consecutive complete UTC days, each with volume
    >= `min_day` contracts and high > low. None when there is no such run yet (or no threshold is set)."""
    run = run or C.LIQUID_RUN_DAYS
    if min_day is None or t is None or len(t) == 0:
        return None
    t = np.asarray(t, dtype=np.int64)
    per_day = 86400 // int(seconds)
    day = t // 86400
    days, idx, counts = np.unique(day, return_index=True, return_counts=True)
    vol = np.add.reduceat(np.nan_to_num(np.asarray(v, dtype=float)), idx)
    hi = np.maximum.reduceat(np.asarray(h, dtype=float), idx)
    lo = np.minimum.reduceat(np.asarray(l, dtype=float), idx)
    ok = (counts == per_day) & (vol >= float(min_day)) & (hi > lo)
    streak = 0
    for i in range(len(days)):
        if not ok[i]:
            streak = 0
        elif streak and days[i] == days[i - 1] + 1:
            streak += 1
        else:
            streak = 1
        if streak >= run:
            return int(days[i - run + 1]) * 86400
    return None


def no_range(h, l, v) -> np.ndarray:
    """Bars with a single price or no volume: no market move can be read from them."""
    h, l, v = (np.asarray(x, dtype=float) for x in (h, l, v))
    return (h == l) | (np.nan_to_num(v) <= 0)


def rule_text(min_day: float | None, run: int | None = None) -> str:
    run = run or C.LIQUID_RUN_DAYS
    if min_day is None:
        return "no liquidity threshold for this series"
    return (f"analysis starts on the first UTC day of {run} consecutive complete days that each traded at least "
            f"{int(min_day):,} contracts with a price range; earlier bars (a thin or empty book after the listing) are "
            "excluded")
