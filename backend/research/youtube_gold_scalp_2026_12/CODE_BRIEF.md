# Coding brief - gold scalping list strategies (research package `youtube_gold_scalp_2026_12`)

Package dir: `D:/INDIAN MARKET/backend/research/youtube_gold_scalp_2026_12` (call it PKG). The first collection's package,
`D:/INDIAN MARKET/backend/research/youtube_gold_50_2026_12` (call it G50), holds the shared helpers (`g50_common.py`) and
50 finished modules (`g50_smc.py`, `g50_m01.py` ... `g50_m15.py`) to learn from; never edit anything in G50. You turn readings
(`PKG/read/<video>.json`, strategy index N in its `strategies` list) into code for the existing channel engine. The
reading holds the video's rules with tags E (stated) / I (inferred) and verbatim quotes; its `gaps` list what the video
never says. Your code must do exactly what the E/I rules say. Every gap the code has to fill becomes an **A rule**
(assumption) in the record's `assume` list: one sentence each, what was assumed and why (the most neutral, common
reading of the video; never chosen for results). Never change a stated number. Never run a backtest or look at P&L to
pick anything - the smoke test prints counts only, on purpose.

## Module template (`PKG/<module>.py`, the module name you are given)

```python
"""Gold scalping list (the owner's 100-video list, 10 Dec 2026), set <N> - strategies <first id>..<last id>. Each block codes one video's rules
(read/<video>.json); the numbers the video states are the record's params (the defaults the app shows), the A rules
are in its `assume` list. Version v1: a changed rule or number is a new version, never an edit."""
from __future__ import annotations

import numpy as np

from g50_common import (I, YI, TICK, PIP, T, CATASTROPHE, XExits, sig, body, rng, green, red, uw, lw, bull_engulf,
                        bear_engulf, _cached, _last_done, _daily, _ny, _in, _ny_end, _atr, _swings, _same, _tgt,
                        _day_vwap, _bb, _rows_ny, _first_tf_bar)   # import only what you use
from yt_engine import Limits

RECORDS = []

# === GS04-1  <channel>: <one line> (list row 4, video <id>, strategy 0) ===

def gs04_1(m, B, p, cache):
    b = B[5]
    ...
    return sorted(out, key=lambda s: (s.k, s.side))

def gs04_1_x(m, B, p, cache):
    return XExits(target_r=p["rr"])

RECORDS.append(dict(
    sid="GS04-1", name="Gold 5-minute ... (one line: setup, stop, target)", fn=gs04_1, ex=gs04_1_x, tfs=(5,),
    limits=Limits(2, False, False), chan="<channel as in the reading>", video="<video id>", strategy=0,
    category="scalping", params={"ema_fast": 9, "ema_slow": 21, "rr": 2.0},
    assume=["Swing points are 2-bar fractals (the video marks them by eye).", ...]))
```

- `name`: one plain line starting "Gold", e.g. "Gold 5-minute 9/21 EMA cross above VWAP; stop at the last swing, 1:2".
- `params`: every number the video states (EMA lengths, RR, ATR multiple, session times...). Read them from `p` in
  fn/exits (`p["rr"]`), never hard-code a stated number elsewhere. Numbers that are your assumptions may be module
  constants or params too, but must also appear in `assume`.
- Clock times in `params` are always minutes of the day written with `T(h, m)` (never an `(h, m)` tuple), under a key
  that ends in `_ny`, `_ist` or `_utc` for the clock it uses (e.g. `"from_ny": T(8, 0), "to_ny": T(11, 0)`): the app shows
  them as 08:00 and 11:00. Durations end in `_min` or `_bars`.
- `tfs`: the bar sizes (minutes) the function uses, e.g. `(1, 15)`. Daily data comes from `_daily(m, cache)`, not 1440.
- `limits`: `Limits(max_per_day, stop_after_target, second_only_after_stop, max_stops_per_day)`; defaults
  `Limits(1)` = one trade a day. Use the video's "max trades / stop after N losses" rules; if it gives none, use
  `Limits(99, False, False)` (one position at a time, no daily cap) and say so in `assume`.
- The book is always flat by 16:55 New York (gold's day end) - nothing to code. A video that holds overnight is not
  scalping/intraday; ask before coding it (`overnight=True` in the record).

## Ids, category and sources (this study)

- `sid` is "GS" + the owner's list row (two digits) + "-" + the setup number in that video: GS04-1, GS10-2. You are
  given the ids. `category` is required (scalping, intraday, price_action, breakout or smc).
- A method taught across two videos (a buy-side Part 1 and a sell-side Part 2) is ONE record: `video` = the first part,
  `videos=("<part 1 id>", "<part 2 id>")`, and the A rules say which side comes from which reading.

## Data

`m` = gold minutes (XAUUSD): numpy arrays `m.t` (UTC seconds), `m.o/h/l/c`, `m.vol` (volume; in backtests a proxy,
on the desk Delta's traded volume - use only when the video uses volume), `m.ist` / `m.ny` (minute of the day,
IST / New York, per row), `m.day` (gold-day index per row), per day `m.d0[d]` (first row), `m.d1[d]` (one past last).
Gold's day runs 17:00 -> 17:00 New York.

`B[tf]` = bars of tf minutes (lazy, cached), never crossing the gold day: `b.o/h/l/c`, `b.day`, `b.i0`/`b.i1` (first
/ last minute row; the bar is known after row i1), `b.t0` (UTC s of its start), `b.ny0` / `b.ist0` (start minute of
day, New York / IST), per day `b.b0[d]`, `b.b1[d]` (first / one past last bar index). Bars sit on a UTC grid, so a
240-minute bar around 17:00 New York is cut in two by the day roll (known, accepted).

Clock: use New York minutes for session rules (`_in(b, j, T(3, 0), T(8, 0))` = bar starts 03:00-08:00 NY). London
opens 03:00 NY, New York 08:00 NY (09:30 NY = US stock open). A video giving IST times: use `b.ist0` (IST has no
DST, New York has; say in `assume` which clock you used and why). Asian session = 19:00-03:00 NY unless the video
says otherwise.

## No look-ahead (tested mechanically by gsc_checks.py)

- Decide on bar j using only bars 0..j of every timeframe. A higher timeframe bar is used only once complete:
  `q = _last_done(big, small, j)` -> index of the last `big` bar completed by the close of `small` bar j.
- Swings: `_swings(b, cache, key, n)` -> per bar the last pivot high/low confirmed by that bar (a pivot is known n
  bars after it). Never use a pivot before it is confirmed.
- Daily levels: `D = _daily(m, cache)` (o, h, l, c per gold day); on day d use day d-1's values. A range of today
  (Asian range, first 15 minutes, opening range) only after its last bar closed.
- Indicators on closes at bar j (EMA, RSI, MACD, ATR, Bollinger, VWAP) are fine at bar j: the signal's order starts
  on the next row.

## Signals and entries

`sig(b, j, side, stop, setup, **kw)` -> a Signal at bar j's last row; side +1 long / -1 short; `stop` = the
initial stop price; `setup` = a short code like "YS01_LONG".
- Market entry (default): fills at the next minute's open (+ spread/slippage, the engine's job).
- Stop entry: `entry_stop=price, expire_k=row` (fills when price trades through; `expire_k` = last row it may fill;
  use `int(b.i1[j + n])` for "n bars", and stay inside the day).
- Limit entry: `entry_limit=price, expire_k=row`.
- OCO pair: `alt=sig(...)` (the other side's stop entry; whichever triggers first).
- Fixed target price: `target_px=price` (overrides the exits' target_r).
- `info={...}`: `"stop_dist"` (stop this far from the actual fill), `"partial_px"` (a price where half is booked),
  `"k_last"` (close at this row if still open), `"group"` (one trade per group id), `"close_stop"`/`"be_close"`
  levels (see exits).

## Exits - `XExits(...)` (returned by the exits function; it may use bars and cache too)

`target_r` (R multiple; None = no fixed target), `be_at_r` (stop to entry at this R), `partial_at_r` (book half at
this R, stop to entry), `partial_px=True` (book half at `info["partial_px"]`), `lock_at_r`/`lock_to_r`,
`trail=("dist_r", start_r, dist_r)` / `("dist_frac", start, dist)` / `("chand", bars, atr_array, mult[, "high"])` /
`("level", bars, long_level_array, short_level_array)` (stop follows a per-bar level, e.g. an EMA or the last swing),
`xbars=bars, xlong=flags, xshort=flags` (exit at the next open after a flagged close; e.g. "close back below the
EMA"), `x_from_r`, `tgt_level=(bars, long_level, short_level)` (a moving target), `close_stop=(bars,)` (exit after a
close beyond `info["close_stop"]`), `be_close=(bars,)`, `max_hold=rows`.
The engine books partials as **half** only: a video's 50% fits; 60/40, 70/30, 80/20 etc. are coded as half and that
goes into `assume`. Stops and targets rest row by row; when one minute touches both, the stop counts first.

## Indicators

`I` (yc_ind): `ema(x, n)`, `sma`, `rsi(c, n)`, `rma`, `atr(b, n)`, `macd(c, 12, 26, 9)`, `adx(b, n)`,
`stochastic(b, k, smooth_k, d)`, `psar(b, step, cap)`, `ichimoku`, `highest/lowest(x, n)`,
`prior_highest/prior_lowest`, `smma`, `alligator`, `pivot_points`, `rsi_divergences`, `anchored_vwap`, `renko`,
`ha_ohlc`. `YI` (yt_ind): `supertrend(b, n, mult) -> (line, dir)`, `bollinger(c, n, k)`, `fractals(b, n)`,
`heikin_ashi`, `stoch_rsi`, `vortex`, `session_vwap`. Helpers in g50_common (G50): `_atr`, `_swings`, `_bb`, `_day_vwap`
(session VWAP from 17:00 NY), `_daily`, `_tgt(side, entry_ref, stop, level, min_r, default_r)`, candle helpers
`body/rng/green/red/uw/lw/bull_engulf/bear_engulf (b, j)`. Read a helper's code before using it
(`G50/g50_common.py`, `../youtube_channels11_2026_11/yc_ind.py`, `../youtube_top20_2026_11/yt_ind.py`). Cache
anything costly with `_cached(cache, ("gsc_<sid>_<what>", tf), fn)` (the key must not clash with other studies' keys); a 1-minute strategy must run five years in
well under a minute (vectorise with numpy where you can).

## Test (all three must pass before you return)

Run from PKG with Git Bash; `GSC_ONLY=<module>` imports only your module while others are being written.
1. `GSC_ONLY=<module> python -I -c "import sys; sys.path.insert(0,'.'); import gsc_strategies as G; print(G.NEW)"`
2. `GSC_ONLY=<module> python -I gsc_smoke.py <SID,SID> 250` -> signals, trades per day, exits, median hold/stop.
   Check it trades about as often as the video implies (zero trades = a bug). Counts only; do not compute P&L.
3. `GSC_ONLY=<module> python -I gsc_checks.py 12 120 <SID,SID>` -> the truncation (look-ahead) and fill test must
   pass for every SID.

## Worked example

`G50/g50_smc.py` holds XM-01 (Bankswithsam, read/LldTbDYg9JI.json): a 1-minute loop per gold day, levels from
`_daily` (day d-1), a state machine per side, `sig(...)` with a stop one tick past the extreme, `XExits(target_r=
p["rr"])`, `Limits(1)`, and six A rules. Smoke: 0.79 trades a day; checks pass; it runs five years in about a second.
Copy its structure; the other G50 modules show many more patterns (sessions, ORB boxes, partials, trails). Do not edit
them (or any module you were not given).

## Return

One line per strategy: `SID | video | name | tfs | trades/day (smoke) | checks pass/fail | A rules count`, then any
rule you could not code exactly (that strategy is then left out - say why).
Modify only your module file. No git, no installs, no network.
