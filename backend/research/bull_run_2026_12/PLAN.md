# Bull-Run Stocks: backtest plan (written 3 Dec 2026, before any result)

The Fundamentally Strong Bull-Run Stocks module (a submodule of Fundamental Rating) classifies every NSE stock
into a bull-run stage and scores it. This study measures how the module's **price-side rules** would have
performed on 10 years of history. The rules are those in `app/services/bull_run/tech.py`; the study imports that
file unchanged. Nothing below is tuned on the result.

## What can and cannot be tested

- **Tested:** the stage rules, the trend template, the bull-run strength score and the technical qualification
  (stage 3-7, bull-run strength 75+, liquidity).
- **Not tested point in time:** the fundamental half. Quarterly results before Sep 2023 are not cached, and the
  15 Nov 2026 study (`fundamental_rank_2026_11`) already used the 2021-2025 annual snapshots and found that no
  fundamental component predicted 12-month returns. Those five years are spent; they are not re-used here.
  The full screen (fundamentals + price) is judged only by its forward record, which the module keeps from its
  first run (qualification date, price, scores, exit, later returns).

## Data

- NSE bhavcopy, every EQ/BE/BZ stock, 22 Jun 2011 to 5 Nov 2026 (`D:\NSE-Intraday-Research\data\clean\bhav_panel.parquet`,
  read only). Stocks that were later delisted are in it, so there is no survivorship bias in the price data.
- Splits, bonuses and consolidations from NSE's corporate-actions files (`data/raw/nse_ca`), parsed by the
  module's own `nse_ratings_logic.parse_action`. Demergers, capital reductions, deep rights issues and moves
  beyond |ln| 0.40 that no action explains are spliced at the ex-date gap (the module does the same).
- A symbol whose ISIN continues under a new symbol is joined to it.
- NIFTY 50: Yahoo `^NSEI` daily closes. NIFTY 500 history is not available offline, so the second benchmark is the
  **equal-weighted median NSE stock** (the cross-sectional median forward return of every stock that day).
- No delivery data in these files: the volume score uses its other four parts (the module drops a missing part's
  weight the same way live).
- Sectors: today's NIFTY 500 industry snapshot (a known small look-ahead, used only to group results). Market
  capitalisation history is not available, so size is grouped by median traded value (terciles each year).

## Events

- **Q (technical qualification):** the first session a stock has stage 3, 4, 5, 6 or 7, bull-run strength 75+,
  and a 63-session median traded value of at least Rs 1 crore, after 20+ sessions without all three.
- **E (early):** a stock's first session in stage 2 in a new run.
- **C (confirmed):** the first session of a run in stage 3-7.
- Indicators need 252 sessions, so events count from 1 Jan 2016 (10.8 years).

## Measures

For each event, from the event session's close (adjusted): returns after 5, 21, 63, 126, 252, 504 and 756
sessions (the last price if the stock stopped trading first); excess over NIFTY 50 and over the median stock for
the same window; the deepest close below entry within 252 sessions; whether +10/20/30/50/100% was reached (session
high) within 756 sessions and how long it took; false breakout (a 52-week-high breakout at qualification followed
by a close 5%+ below the breakout level within 20 sessions); **detection accuracy** = share of events that rose
20% before falling 15% from entry.

Grouped by period, by stage at qualification, by bull-run strength band (75-80, 80-85, 85-90, 90+), by size tercile
and by sector.

**Executable version:** buy at the next session's open, sell at the next session's open after the stage turns 8
or 9; 0.25% costs a side plus 0.10% slippage (0.30% for stocks under Rs 5 crore a day). Reported per trade and as
an equal-weighted book (every open position the same weight, rebalanced daily), against NIFTY 50.

## Out of sample

No parameter is fitted. Results are reported separately for development 2016-2020, validation 2021-2023 and hold-out
2024-2026, and the same thresholds are used in all three.

**Threshold check (decision rule fixed now):** bull-run strength 65/70/75/80/85 are reported side by side. A value
other than the default 75 is recommended only if it beats 75 on median 126-session excess return over the median
stock **in all three periods**. Otherwise 75 stays.

## Forecast ranges (6 months, 1 year, 3 years)

Empirical quantiles (5th, 10th, 50th, 90th) of forward log returns, grouped by stage and the stock's volatility
tercile, sampled every 5th session. Fitted on sessions in 2016-2021; tested on 2022 onward (3-year horizon:
2022-2023 starts only). Pass mark: 72-88% of test outcomes inside the 10th-90th range and at most 9% below the
5th percentile. A horizon that fails is shipped at "low" confidence; the shipped quantiles are refitted on all
sessions. A group with fewer than 300 samples says "insufficient data".
