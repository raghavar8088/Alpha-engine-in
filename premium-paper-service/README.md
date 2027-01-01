# Premium Strategies paper desk

52 research strategies, each paper trading its own Rs 10 lakh account from 9 Nov 2026. Paper only: this service holds no
broker client and no broker credentials. None of these strategies passed its test.

- **Strategies:** 6 from the VWAP study, 18 from Booming Bulls (`backend/research/booming_bulls_2026_11`), 28 from the YouTube top 20
  (`backend/research/youtube_top20_2026_11`). The variant per market is the one each study chose before opening its hold-out, frozen in
  `catalog.py`. Never re-tune it on paper results.
- **Runs in its own container** (`premium-paper` in `docker-compose.yml`), because the backend sits at its memory cap. `main.py` starts
  each cycle (`cycle.py <group>`) as a short process, one at a time, so its memory returns to the box when it ends.
- **The rules are not copied:** the image carries the studies' own `bb_*.py` and `yt_*.py` at the same relative paths. The VWAP rules live
  outside this repo, so `vwap_rules.py` is generated from them by `extract_vwap.py`. `bb15.py` is written from BB-15's pre-registered rule; it
  has no backtest, because the study could not download Apple's data.

## Data

| Markets | Source | Refresh |
|---|---|---|
| Nifty, Bank Nifty | `/data/intraday/idx1m` (read-only) through the app's cleaner, plus today's minutes from `/api/premium-paper/today-bars` | 5 min |
| NSE stocks, intraday | `/data/intraday/5m` (read-only), plus today's bars from the same route | 15 min |
| Bitcoin | Delta Exchange India: BTCUSD perpetual 1-minute candles (`/v2/history/candles`), plus the taker side of every trade from its websocket (`delta_flow.py`) | 2 min |
| Gold | Delta Exchange India: XAUTUSD perpetual (Tether Gold) 1-minute candles, the gold week only (Sunday 17:00 to Friday 17:00 New York) | 2 min |
| EUR/USD, GBP/USD, Nasdaq 100, Apple, silver | Yahoo 1-minute bars of 6E=F, 6B=F, NQ=F (cash-market hours), AAPL, SI=F, in our own append-only store | 9 min |
| S&P 500, Nasdaq 100, Nifty daily | Yahoo ^GSPC and ^NDX daily; Nifty daily from the 1-minute store | hourly check |
| NSE stocks, daily | seed panel from the study, extended from NSE's `sec_bhavdata_full` | hourly check, new after 19:00 IST |

Why futures: Yahoo's spot forex 1-minute bars have no real high or low (100% zero-range minutes), and Dukascopy throttles this box (503s). Compared
with the study's data on 10-16 Oct 2026, correlation of 5-minute changes: 6E 0.991, 6B 0.962, GC 0.995, NQ 1.000. Yahoo keeps about 30 days of
1-minute bars, so a feed stopped for longer than that leaves a gap.

Gold moved from Yahoo's GC=F to Delta's XAUTUSD on 8 Nov 2026, before its first paper day, so every gold trade is on Delta's prices
and fees: 0.01% plus 18% GST a side, a $0.02 half spread and $0.10 of slippage a fill (the gold study's slippage).

## Market segments and status

After every cycle `segments.py` adds to the status document (`premium_meta` "status") what the page's market tabs show: Indian Market
(Options & F&O, Equity intraday, Equity daily), Crypto, Gold, and Forex & US.

- `feeds`: each feed's source, instrument, last real bar and price, and its state (live / closed / stale / no data) with the reason. The
  state is worked out again at every refresh from the time of the last bar, so a feed that stops shows as stale within minutes; a book on
  a stale or closed feed does not trade, and nothing is substituted for the missing price. The index's live day now ends at the last
  minute that really arrived (it used to be filled flat up to the clock).
- `recorder`: Delta's trade-feed recorder (connected, recording since, last message), written by `delta_flow.py` every 20 seconds.
- `books`: every book's state and its reason: waiting for its start, market closed, stale data, in a trade, or live; for a live book
  whose latest setup was not taken, the engine's own reason (the book is replayed without that setup, and the reject count that changes
  names it).
- `segments`: each segment's totals, its latest 40 closed trades and its open positions.

The live day: a market's forced-exit row for today (bitcoin 23:55 UTC, gold 16:55 New York) does not exist until that time arrives,
and the engines rejected every setup of the day as "after_forced_exit" until then. `runner.live_k_end` uses the last bar so far
instead, so a setup is taken when it happens and its trade stays open until its exit. Checks: `python -I test_segments.py`
(it needs `mongomock` importable; a temporary data folder and an in-memory database, so the real desk is never touched).

## Ledger

- `premium_trades`: what each strategy did, per unit, as the study's engine says. A trade is `sealed` once its bars are final (NSE 17:30 IST; New
  York markets about 30 minutes after their close) and is never rewritten.
- `premium_accounts`: the Rs 10 lakh account, a pure function of those trades, recomputed from the first trade every cycle.
- Records are in the box's second MongoDB (`FACTORY_MONGO_URL`, db `alpha_engine_premium`), never on Atlas. Data files are on the `premium_data` volume.

## Checks, before launch

| Test | Command | Result |
|---|---|---|
| Recent trades, desk vs saved backtest, on a short window | `python -I test_fidelity.py 10` | 728 of 728 (3 differ only in the 3rd decimal of R) |
| Cut mid-session: finished trades unchanged, nothing invented | same | 10,326 trades checked, 0 bad |
| Forex, gold, Nasdaq with launch's 21-session warm-up, 30 sessions | `python -I test_daily.py 30` | 1,635 of 1,635 |
| Daily indices from about 480 sessions | same | 10 of 10 |
| NSE daily stocks from the seed panel, 30 sessions | same | 555 of 562 (the other 7: too little recent history for `nse_daily`'s 260-row rule) |
| Stock pools | `python -I test_stocks.py 2026-10-30 5` | 4,263 of 4,263 (the study also traded index "stocks", left out here) |
| VWAP glue, on the study's own data and environment | `test_vwap_port.py` | 2,366 of 2,366 |
| Money layer | `python -I test_ledger.py` | all pass |
| A past session replayed as live, cut at 3 moments (run on the box) | `python test_live.py 2026-11-06 2026-11-05` | 1,195 finished trades unchanged, 758 running flagged open, none missed; 4 provisional trades differ (see below) |

**Provisional trades can be replaced.** The study's engine takes signals in order, so a resting stop order that fills later still has priority over a newer signal that
filled first. A mid-session replay does not yet know about the later fill, so it can show the newer trade until the older order fills (YT-08 stocks, 4 of 158 at one
cut). Sealed trades follow the study's engine exactly.

## Operating

- Seed once: `python -I make_seed.py nse_daily.npz`, then copy to `/data/premium/nse/data/nse_daily.npz` on the volume.
- Main Control's `premium_strategies` switch stops all cycles. A session missed while OFF is replayed when switched back on.
- Dry run on other dates or another database: `PREMIUM_PAPER_START`, `PREMIUM_MONGO_DB`, `PREMIUM_DATA_DIR`.

## Booming Bulls liquidity sweep: LS-00 to LS-22, LS-R1 to LS-R3

26 accounts from `backend/research/liquidity_sweep_2026_11`:

- **LS-00:** the app's strategy `bb_liquidity_sweep` (D9).
- **LS-01 to LS-22:** its 22 one-change versions.
- **LS-R1 to LS-R3:** three of the study's research-only runs (15-minute candles, 3-minute candles, Bank Nifty).

All were pre-registered and backtested on 2016-2026 Nifty data. None has an edge: about 0R a trade before costs and
-0.3R to -0.7R after. Paper trading from 9 Nov 2026 is their forward test.

- **The rules are imported:** `liquidity_sweep.py` runs the app's own strategy classes from strategy-service. The image
  carries `tradingai_shared` and the three strategy files those classes import, not the library's package `__init__`s.
  pydantic is the one new dependency.
- **Fills as in the study's harness:** entry at the confirming candle's close, stop or target on 1-minute rows (stop
  first), v13's breakeven, no target for v15, out at 15:15.
- **Costs:** Angel One's futures charges on one lot (`bb_engine.futures_fees`) plus 1 index point of slippage a fill.
- **Schedule:** the books run in the index cycle with the other Nifty and Bank Nifty books. The ledger's money rules and
  Main Control's switch apply unchanged.
- **Check:** `python -I test_liquidity.py 25` reproduced 681 of 681 study trades over the last 25 sessions, with the
  desk's 20-session warm-up. The same run cut 5 times into the last session checked 337 trades: finished ones
  unchanged, running ones flagged open, none invented.

## Sniper Headshot Entry: SH-00 to SH-04 (bitcoin)

Booming Bulls' "Sniper Headshot Entry" video (jvzd7UPlb5Y) as exact rules on bitcoin from Delta Exchange (`sniper.py`;
readable form with E/A tags in `backend/research/sniper_headshot_2026_11/RULES.md`), asked for on 8 Nov 2026 with
upgraded versions "for the live trading". Five Rs 10 lakh accounts in the Crypto tab, paper only, trading forward from
`settings.SH_START_T` (flat at the start, nothing back-filled). Not backtested.

- **SH-00, the video:** in a 1-hour uptrend, a 5-minute double bottom is swept into a demand zone below it; a strong
  green candle there is the first entry, stop under half its body, target 93% of the way to the range high; a second
  entry (its own position, same target) on the retest of the swept level while the first is open. Sells mirror it.
- **SH-01** enters on the close back above the swept level, stop under the sweep. **SH-02** needs Delta's takers to
  have sold the sweep and bought the reversal candle (`delta_flow.py`'s recorded minutes; unrecorded = no trade).
  **SH-03** adds a 1-hour 50-EMA filter. **SH-04** runs the pattern on 1-hour bars (4-hour trend), stop under the
  reversal candle, and skips any trade whose round-trip cost is over 40% of its risk.
- **Costs decide it:** Delta's round trip at market is about 0.16% of price. On 5-minute bars the video's stop is a
  median 0.044% of price (about 3.6R of costs a trade), SH-01's 0.12% (1.3R); SH-04's 1-hour stop about 0.7% (0.2R).
- `runner.run_sh` runs the first entries through the YouTube engine's book rules (one at a time, at most 3 a day, out
  by 23:55 UTC) and simulates each second entry with the same engine while its first entry is open.
- Checks: `python -I test_sniper.py` (no look-ahead at 29 cut points for every version, the rules re-checked on every
  entry, SH-02's flow filter on a known setup, the accounts through the ledger).

## Eleven YouTube channels: 103 books (source `youtube_channels11`)

103 strategies from Neeraj Joshi, Brad Goh (The Trading Geek), Pushkar Raj Thakur, Theta Gainers, Stock Burner,
Tanisha Garg, Sagar Sinha, IITian Trader, The Trade Room and saya crypto, written as exact rules from the videos
(`backend/research/youtube_channels11_2026_11`: `analyses/<channel>.md`, `specs/RULES.md`) and checked for look-ahead
there (`python -I yc_checks.py 6`: signals and closed trades unchanged at every cut, every fill inside its bar). Not
backtested: they trade from `settings.YC_START_T` (env `PREMIUM_YC_START`), flat at the start, and paper trading is
their first test. `runner.run_yc` calls the study's own `yc_run.run`, so a paper trade comes from the checked code.

- Markets: Nifty / Bank Nifty minutes (index group; TG-06 and SS-05 hold overnight), the NSE 5-minute pool (NJ-01 reads
  Nifty's opening gap, NJ-20 the NSE daily candidates, SS-03 the pool's 09:25 breadth), the NSE daily pool and Nifty
  daily (daily group; NJ-25's basket runs over the whole pool), gold, forex and the Nasdaq (global group), and bitcoin
  from `YC_BTC_WARM_DAYS` (150) before the start, for the 4-hour EMA 200s; a one-time backfill of older Delta BTCUSD
  minutes provides them. NJ-33 also reads Delta ETHUSD (a new store, `DELTA_ETHUSD`), never traded.
- PR-12's gold ladder books Delta XAUTUSD at its own 0.001 contract size (book market `XAUTUSD`, the gold data): its 10%
  legs are a fraction of an ounce, below the gold books' one-ounce step.
- Multi-leg books (PR-12 / PR-13's ladder, IT-02's two lots) can open two legs of one side in a minute: `runner.yc_docs`
  numbers the later ones (`#2`), so trade ids stay unique and stable.
- Checks: `python -I test_yc.py` (every book through `run_yc`, documents and the ledger on research data; starts flat;
  the ETHUSD reader).

## High Grade Strategies: HG-01 to HG-10 (source `high_grade`)

Ten accounts of NSE shares held for days, Rs 10 lakh each, from `settings.HG_START_T` (Mon 28 Dec 2026, 09:15 IST). Each account is one sum of money
that 40 rule settings share in order of priority: a rule met at the close buys at the next session, delivery only, 0.25% costs a side, at most 63
trading days, up to the whole account in one share. They are the best ten accounts of a search on 2021-2026; on years the search had not seen the
same way of choosing lost money. Not proven, and never re-tuned on paper results.

- **Two parts.** The work is done by an evening job of its own (`high_grade_job/`), in a small container beside this one, because working out 194 rule
  settings over 2,600 shares takes about a minute and 450 MB. This desk only takes the job's `result.json` over (`high_grade.py`,
  `cycle._run_high_grade`, in the hourly daily pass) into the ledger, the status rows and the page's orders.
- **Where it lives.** `/data/premium/high_grade` on this service's volume: `svc/` (the job's programs, as in `high_grade_job/`), `ref/` (NSE's lists,
  `holidays.json`: renew it every December), `store_<day>.pkl` (adjusted prices from July 2023 on), `state.json` (the accounts), `kept/` (each evening's state
  and result), `job.log`. `hg.sh` starts it and `hg.cron` holds its times (UTC); it ends at once when the day is already done.
- **Rules it keeps.** A day is traded once and never worked out again. A missing session, a lost state or a result that does not know a recorded trade
  stops it with a message on the page; nothing is traded on old prices.
- Checks: `HG_TEST_RESULTS=<folder of result_<day>.json> python test_high_grade.py` (several evenings through the ledger: money to the rupee, no
  recorded trade changes, late or broken evenings).

## Stocks Intraday Top 10: SIT-01 to SIT-10 (source `stocks_intraday_top10`)

Ten accounts of NSE shares inside the session, Rs 10 lakh each, from `settings.SIT_START_T` (Mon 28 Dec 2026, 09:15 IST). Each account is one sum of money
that 40 versions of 22 or 23 strategies share in order of priority, on the 200 shares with the highest turnover (those the app has live 5-minute candles
for). No leverage: open positions and waiting orders together are never more than the account; every position is closed by 15:10. They are the best ten
accounts of round 1,350 of a search on 19 December 2024 - 18 December 2026; on 2024, which the search had not seen, all ten made money (+57% to +167%). Not
proven, and never re-tuned on paper results.

- **Two parts.** The work is done by a job of its own (`stocks_top_job/`), in a small container beside this one, after every 5-minute candle of a session:
  394 versions over 200 shares take about 15 seconds and 270 MB. This desk only takes the job's `result.json` over (`stocks_top.py`, `cycle._run_stocks_top`, in front of
  every index pass) into the ledger, the status rows and the page's waiting orders. The accounts have a market key of their own (`NSE5S`), so no pass of the
  share pools runs them and the pools' 5x intraday money does not reach them.
- **Where it lives.** `/data/premium/stocks_top` on this service's volume: `svc/` (the job's programs, as in `stocks_top_job/`, and `svc/app`, a frozen copy of
  `backend/research`, so that a later change to a study cannot change these accounts), `history.npz` (the last 64 sessions' candles, completed every morning
  from the backend's store), `days/<day>/` (what was known before the opening, and the live candles as they were first seen), `trades/<day>.json` (a finished
  day, written once), `state.json` (the money), `kept/`, `job.log`. It reads `/data/premium/high_grade` for the official daily prices and the holidays.
  `sit.sh` starts it and `sit.cron` holds its times (UTC); it ends at once when there is nothing to do.
- **Rules it keeps.** A decision uses only candles that were finished before it, and a candle counts as it was first seen, so a trade never changes
  afterwards (the job compares every run with the one before and says so in its log if one did). A candle that is missing when the others have moved on stays
  missing. A day the live candles did not cover to its end is finished in the evening from the exchange's candles. A lost state, or a result that does not
  know a recorded trade, stops it with a message on the page.
- Checks: `SIT_TEST_RESULTS=<folder of result_<day>_<hhmm>.json> python test_stocks_top.py` (three simulated sessions with late and missing candles through
  the ledger: money to the rupee, no recorded trade changes, a job that stays away, broken results). Against the search's own backtest program the whole job
  gave the same money in all ten accounts on 14-18 December 2026 (largest gap 0.06%). On the server it made the same trades for 24 December as on the PC.

## The Cupid share: CUP-01 to CUP-05 (source `cupid_share`)

Five strategies on one share, Cupid Ltd (NSE: CUPID), Rs 10 lakh each, from `settings.CUP_START_T` (Mon 28 Dec 2026, 09:15 IST). They are the trading plan of the
Cupid share report of 27 December 2026: above the 50-day average, a dip to the 21-day average, a new 1-year high, RSI(2) under 10, and the first-hour breakout
(the only one inside the day). Each account puts its whole money in one position, long only, nothing borrowed; costs are 0.35% a round trip, 0.15% inside the
day. Not proven: one share, looked at after it had risen almost 100 times, and simply holding it made more than any of the five. Never re-tuned on paper results.

On the page: Premium Strategies > Indian Market > All Indian paper accounts > Equity daily > Stocks level day trading > Cupid stocks day trading (the owner's ask,
27 December 2026).

- **No job of its own.** `cupid_share.py` works all five out again from their start at every index pass (`cycle._run_cupid`, about 30 ms), from kept prices alone, so
  there is no state that could be lost or drift. The accounts have a market key of their own (`CUPID`) and a cycle group no pass runs, so the share pools never
  touch them.
- **Prices.** `cupid_share_seed.npz` holds NSE's official daily prices from 2020 to 24 December 2026, adjusted for the splits and bonuses of 2024 and 2026. After it, each
  day's official row comes from the files the High Grade Strategies' job keeps, else from NSE itself (from 19:30, at most every 25 minutes), and counts only if
  its "previous close" is the close before. NSE's list of corporate actions names splits and bonuses ahead. The live 5-minute candles count as they were first
  seen. All of it is in `/data/premium/cupid_share` (`days.json`, `candles/<day>.json`).
- **In the evening** the day's candles are checked against NSE's row and the exchange's own candles. A day with holes, false prices or no feed is worked out again from
  the exchange's candles in the backend's store, else from Yahoo's, so CUP-05's trade of such a day can still change until then; trades are sealed once the
  day is settled. The four others take NSE's official opening price as soon as it is in; until then the first candle's open stands for it.
- **What stops them.** A missing first candle, an opening far from the last close that nobody announced, or a missing official row of the day before: the trades
  wait for NSE's file and the row says so. A result that does not know a sealed trade is refused.
- Checks: `CUP_TEST_DATA=<sample.json> python test_cupid_share.py` (28 real sessions pass by pass through the ledger). On 430 real sessions of April 2025 - December 2026,
  with the bonus of March 2026 among them, pass by pass gave the same trades as the whole period in one go, also with missing candles, days without a feed and late
  files; and the four day rules and CUP-05 make exactly the trades of the study.

## The 20 strongest shares: TOP20-01 (source `strongest_shares`)

One account of Rs 10 lakh that holds the 20 strongest of NSE's 200 most traded companies and is changed once a month, from `settings.STRONG_START_T`: the first list is
made after the close of Thu 31 Dec 2026, the first purchases are booked on Fri 1 Jan 2027. The list: only companies above the average of their last 200 closes, sorted by
the gain from 189 to 21 sessions ago, the best 20, 1/20 of the account each. Everything is booked at NSE's average price of the session after the list. Delivery only,
nothing borrowed, no stop-loss and no target; 0.25% costs a side and Rs 16 a company sold. In the test on 2014 to 2024 the rule made +26.5% a year after costs, NIFTY 500
with dividends +16.0%; 3 of 11 years lost money and the deepest fall was 45.6%. It was chosen after looking at old years, so it is not proven. The rules were sealed
before the start (`strongest_shares_job/RULES.md`, its md5 is checked on every run) and are not changed on paper results; the first judgement is on 31 December 2027.

On the page: Premium Strategies > 20 strongest shares, a tab of its own (the owner's ask, 27 December 2026), and as one row on Indian Market > Equity daily.

- **Two parts.** The work is done by an evening job of its own (`strongest_shares_job/`), in a small container beside this one (about 2 seconds, 310 MB). This desk only takes
  the job's `result.json` over (`strongest_shares.py`, `cycle._run_strongest`, in front of every index pass) into the ledger, the status row and `status.strongest_shares`, the
  page's part. One ledger trade is one holding period, from the first purchase of a share until none is left; its P&L is the account's own rupees, with part sales,
  dividends and costs. The account has a market key of its own (`NSE20`) and a cycle group no pass runs, so the share pools never touch it.
- **Where it lives.** `/data/premium/top20` on this service's volume: `core.py` and `top20.py` (the programs), `RULES.md`, `by_hand.csv` (corrections where NSE's list of
  corporate actions is wrong), `ref/` (`base.npz`: NSE's official daily rows up to the start, the base for every average; `holidays.json`: renew it every December;
  `normal_range.json`, `rules_seal.json`), `days/` (each session's files from NSE), `lists/` (a list is made once and stays), `kept/`, `job.log`. `top20.sh` starts it and
  `top20.cron` holds its times (UTC); it ends at once when the day is already done.
- **Rules it keeps.** The account is worked out again from its first day on every run, so a missed evening is made good; what was booked is compared with it and never changed. A
  session missing between two files, a refusal by NSE or a result that does not know a recorded trade stops it with a message on the page; nothing is booked on old prices.
- Checks: `STRONG_TEST_RESULTS=<folder of result_<day>.json> python test_strongest_shares.py` (the evenings of an old year, one after the other, through the ledger: money to the
  rupee, no recorded trade changes, a job that stays away, broken results).

## Momentum in the NIFTY 500: M500-01 to M500-05 (source `momentum_nifty500`)

Five accounts of Rs 10 lakh, one for each strategy of the video "How to Find Your Trading Edge in 2027" (Saketh Ramakrishna), from `settings.MOM5_START_T`: the first lists
are those of Thu 31 Dec 2026, the first purchases are booked on Mon 4 Jan 2027. After that a new list after the close of every month's last session, out of NSE's official
NIFTY 500 of that day, booked at NSE's average price of the next session. Delivery only, nothing borrowed, no stop-loss; 0.25% costs a side and Rs 16 a company sold.

| Account | Rule | Test 2017 to 2026, a year | Deepest fall |
|---|---|---|---|
| M500-01 RSI only | every share with a monthly RSI (14) above 70, until it is under 60 | +20.5% | -33.8% |
| M500-02 strongest 10 | the 10 with the highest average gain over 2 weeks, 1, 3 and 6 months | +17.7% | -64.2% |
| M500-03 strongest 10 + RSI | the 10 strongest of those that pass the RSI rule | +19.7% | -52.7% |
| M500-04 full system | and the price at most 10% under the 52-week high | +21.3% | -53.1% |
| M500-05 full system, held longer | bought like M500-04, kept until the monthly RSI is under 60 | +20.0% | -38.5% |

NIFTY 500 with dividends made +14.2% a year in the same test, deepest fall 38.1%. None of the five is proven: the rules were made with these years in view. They were sealed
before the start (`momentum5_job/RULES.md`, its md5 is checked on every run) and are not changed on paper results; the first judgement is on 31 December 2027.

On the page: Premium Strategies > Momentum: 5 strategies, a tab of its own, and as five rows on Indian Market > Equity daily.

- **Two parts**, as for the 20 strongest shares: an evening job (`momentum5_job/`) in a small container of its own (about 3 seconds) works the accounts out and writes
  `result.json`; this desk only takes it over (`momentum_nifty500.py`, `cycle._run_momentum5`, behind every index pass) into the ledger, the status rows and
  `status.momentum_nifty500`. One ledger trade is one holding period of a share. A market key of its own (`N500M`) and a cycle group no pass runs.
- **Where it lives.** `/data/premium/momentum5` on this service's volume: `momentum5.py`, `core.py` (the same file as `strongest_shares_job/core.py`, a copy so that a change
  there cannot change these accounts), `RULES.md`, `by_hand.csv`, `ref/` (`months.npz`: the month-end closes up to the start for the RSI; `rules_seal.json`), `members/` (NSE's
  list of the NIFTY 500 of each month's end), `lists/` and `kept/` (made once, they stay), `job.log`. It reads the sessions' files that the job of the 20 strongest shares
  keeps in `/data/premium/top20`, so `momentum5.cron` starts it three minutes behind that job, and it needs `holidays.json` there.
- **Rules it keeps.** The accounts are worked out again from the first day on every run, so a missed evening is made good; what was booked is compared with it and never changed.
  When NSE's member list cannot be read, an ordinary evening goes on with the last one and says so, and a month's last evening waits until the next morning.
- Checks: `MOM5_TEST_RESULTS=<folder of result_<day>.json> python test_momentum_nifty500.py` (the evenings of an old half year through the ledger: money to the rupee, no recorded
  trade changes, a job that stays away, broken results).

## The index strategies on the real option (`ix_options.py`, 27 December 2026)

The strategies that read the NIFTY or Bank Nifty index itself were priced as one index-futures lot. Since the owner's order of 27 December 2026 the page shows and
counts the option trade the same signal gives: a buy signal buys the call, a sell signal the put, at the strike nearest the index (a strategy's own strike rule kept),
nearest expiry, the next one on expiry day; bought at the recorded ask + Rs 0.05, sold at the bid - Rs 0.05, Angel One's charges.

- **The index records stay as they are**, with their size: other parts of the app copy them. The option trade is a second record under the market name plus `_IXO`,
  with `qty` 0 and its size in `paper_qty`, so nothing that copies trades with `qty` above 0 can ever take one.
- A market is switched over once its option chain is recorded (`/data/intraday/optchain` for NIFTY, `optchain_bn` for Bank Nifty, written by the backend's
  `option_chain_recorder`). `IX_OPTIONS_ENABLED=0` shows the index records again.
- `python ix_options.py backfill` prices every index record since the desk's start once. Checks: `PREMIUM_REPO_ROOT=<repo> python test_ix_options.py`.

## Backtested Results on paper: the 1,746 strategies again, and 10 optimized versions of each (`fno_versions/`, from 28 December 2026)

Premium Strategies > Options & F&O > Backtested Results has four lists: the 1,746 strategies or the 17,460 versions (ten of each), over the last two years or on
paper since Monday 28 December 2026. This folder is the paper trading of both sets. It places no order and writes nothing to the desk's records.

- **The two sets.** `o`: every strategy of the backtest on a fresh account, taking the same trades as its main account on this desk. `v`: ten versions of each, which
  take the original's signals (same minute, same call or put) with their own filter, strike and way out (`fnv_core.py`, the engine of the two-year test too).
- **How the versions were chosen.** On the sessions from 23 December 2024 to 30 April 2026 only, half by the version's own result and half by how its rules did on all
  strategies of its kind. May to December 2026 was kept apart: there 38% of the versions made money (originals: 26%), so most still lose. The choice was fixed on
  27 December 2026 (`book.json`) and is not changed on later results.
- **How it runs.** `fnv.sh` from the server's crontab (`fnv.cron`): every two minutes of a session, then in the evening to close the day. One short run in a small
  container of its own (read-only on the desk's database and the recorded quotes, 1 CPU at low priority), a plain recalculation: run late or twice, it gives the
  same trades. The index's own minutes come from the backend's feed and are written down once (`index_<day>.json`).
- **Prices.** The option quotes the app records every minute: bought at the ask and sold at the bid, 5 paise worse each time, after Angel One's charges. Sizes follow
  this desk's rules. Bank Nifty joins once its option chain is recorded.
- **Files.** `/data/intraday/fno_versions/*.bin`, served by the backend at `GET /api/premium-paper/live-versions/{name}` (read only).
- Checks: `python fno_versions/test_fnv_live.py`.

## 200 bitcoin strategies from YouTube and 10 optimized versions of each (`btc200/`, from 27 December 2026)

2,200 paper accounts of Rs 10,00,000 each at 1x on Delta's BTCUSD, all from one minute (`btc200/start.py`); nothing before it is back-filled.

- `s01.py` to `s09.py` the rules, `rows.py` the 200 accounts, `versions.py` the ten versions of each (chosen on 2017 to 24 Dec 2024 only; never re-tuned).
- `desk.py` is one pass over all of them. It has a job of its own: `yv.sh`, started by `yv.cron` every five minutes in a small container with limits. The desk's own pass leaves these accounts out.
- A version's trades are in `premium_trades` with `hide` and with their size as `paper_qty` (`qty` 0), so no real-money desk can copy one. Its results stand in its strategy's account, field `versions`.
- Health: `premium_meta.status.groups.btc200`.

## Top 20 of the BTC futures search, places 11 to 20 (`btc_fut20/`, from 29 December 2026)

Ten paper accounts of Rs 10,00,000 each at 1x on Delta's BTCUSD (BTF-11 to BTF-20), all from one minute (`btc_fut20/start.py`); nothing before it is back-filled.
Places 1 to 10 of the same table are BTG-01 to BTG-10 (`btc_top_grades.py`).

- `study/` is the search's own rule code, unchanged; `rows.json` the versions inside each account; `book.py` how an account takes and sizes its trades; `seed.npz` the
  minutes the rules need from before the start. Chosen on 25 Dec 2024 to 24 Dec 2026, not proven, never re-tuned.
- `desk.py` is one pass over all ten: it plays them again from their start on the minutes the desk stored. Minutes older than 20 are written down once and never change
  again, so a decision cannot change later. It has a job of its own: `btf.sh`, started by `btf.cron` every five minutes in a small container with limits. The desk's own pass
  leaves these accounts out.
- A trade that began while the job stood still for more than 20 minutes is not taken. The job refuses to write when its own record is gone or a finished trade would vanish.
- Health: `premium_meta.status.groups.btc_fut20`. Checks: `python test_btc_fut20.py` (needs numba and mongomock, and the stored minutes in `BTF_TEST_DATA`).

## Top 20 of the BTC futures search after round 2,500 (`btc_fut25/`, from 29 December 2026)

Twenty paper accounts of Rs 10,00,000 each at 1x on Delta's BTCUSD (BT25-01 to BT25-20), all from one minute (`btc_fut25/start.py`); nothing before it is back-filled.

- The code is that of `btc_fut20/`, unchanged: rules, prices, account, pass and the minutes from before the start. `btc_fut25/desk.py` puts its own accounts (`rows.json`),
  names and start in their place. Chosen on 25 Dec 2024 to 24 Dec 2026, not proven, never re-tuned.
- A job of its own: `b25.sh`, started by `b25.cron` every five minutes, four minutes after the full five so that it does not meet the job of `btc_fut20/`.
- Health: `premium_meta.status.groups.btc_fut25`. Checks: `BTF_TEST_SET=25 python test_btc_fut20.py`.

## Top 20 of the BTC futures search after round 2,750 (`btc_fut27/`, from 30 December 2026)

Twenty more paper accounts, BT27-01 to BT27-20, made in the same way as those of `btc_fut25/`: the code of `btc_fut20/` with their own accounts, start, job (`b27.sh`, `b27.cron`) and
status (`premium_meta.status.groups.btc_fut27`). The search keeps its full list of twenty every ten rounds; this is the last one before round 2,757, which the owner named, and its
first account has the same trades and result as the first of that round. Not proven, never re-tuned. Checks: `BTF_TEST_SET=27 python test_btc_fut20.py`.

## Top 20 of the BTC futures search after round 3,000 (`btc_fut30/`, from 30 December 2026)

Twenty more paper accounts, BT30-01 to BT30-20, made in the same way: the code of `btc_fut20/` with their own accounts, start, job (`b30.sh`, `b30.cron`) and status
(`premium_meta.status.groups.btc_fut30`). Not proven, never re-tuned. Checks: `BTF_TEST_SET=30 python test_btc_fut20.py`.

## Top 20 of the BTC futures search after round 3,050 (`btc_fut305/`, from 30 December 2026)

Twenty more paper accounts, BT305-01 to BT305-20, made in the same way: the code of `btc_fut20/` with their own accounts, start, job (`b305.sh`, `b305.cron`) and status
(`premium_meta.status.groups.btc_fut305`). The owner named round 3,052; the search keeps its full list of twenty every ten rounds, and this is the last one before it (its first
account has the same number of trades and the same result as the first of round 3,052). Not proven, never re-tuned. Checks: `BTF_TEST_SET=305 python test_btc_fut20.py`.

## Top 20 of the BTC futures search after round 4,000 (`btc_fut40/`, from 30 December 2026)

Twenty more paper accounts, BT40-01 to BT40-20, made in the same way: the code of `btc_fut20/` with their own accounts, start, job (`b40.sh`, `b40.cron`) and status
(`premium_meta.status.groups.btc_fut40`). Not proven, never re-tuned. Checks: `BTF_TEST_SET=40 python test_btc_fut20.py`.

## Top 20 of the BTC futures search after round 4,250 (`btc_fut425/`, from 31 December 2026)

Twenty more paper accounts, BT425-01 to BT425-20, made in the same way: the code of `btc_fut20/` with their own accounts, start, job (`b425.sh`, `b425.cron`) and status
(`premium_meta.status.groups.btc_fut425`). The search keeps its full list of 20 every 10 rounds. This is the last list before round 4,254, where #1 had the same number of trades and the same result. Not proven, never re-tuned. Checks: `BTF_TEST_SET=425 python test_btc_fut20.py`.

## The page's ready-made files (`fast_board/`, from 1 January 2027)

The Premium Strategies page used to read every account of the desk and then, for the Rank and the day boxes, the trades of every strategy one by one: 1,854 requests on one tab.
`board.py` adds those trades up by day once for everybody and writes one gzipped file per market tab (Indian, Crypto, Gold, Forex & US), `o_t990.bin` to `o_t993.bin`, into the
folder `/api/premium-paper/live-versions` serves. It only reads the desk's records. The modules that show a part of this desk (BTC Top Grades, Top Grade NIFTY, Steady NIFTY,
Gold Backtesting, the Version 2 pages) read their market's file, the All accounts tab all four. Two pages that show one evening job's part of the desk's status have it in a file
of its own: `o_t994.bin` the stock trade calls, `o_t995.bin` the all-time-high shares.

- **How it runs.** `board.sh` from the server's crontab (`board.cron`): every two minutes, and once a night from all the trades again. One run takes one to six seconds in a small
  container with limits. Between two runs it reads only the trades of the accounts that changed. When an account's days do not add up to its result, the desk is in the middle of a
  pass: it writes the trades first and the results at the end, up to four minutes later. Until then the account keeps the days that belong to the result it still shows; without
  such days the run waits for the desk, 45 seconds at most.
- **When it stops.** The page reads the desk itself, as before, once a file is older than 15 minutes (`frontend/app/premium-strategies/boardPack.ts`). To stop it on purpose, take the
  two lines out of the crontab.
- `pack.py` says what a file holds. An account's `variants`, `by_market`, `curve` and `positions` are left out: a new board that needs one of them has to take it back in.
- `one_lot.py` writes `o_t996.bin` (figures) and `o_t997.bin` (trades) for the tab Crypto 1Lot 10X, `o_t998.bin` and `o_t999.bin` for Gold 1 Lot 10X: the Crypto and Gold tabs' own trades at one Delta lot and 10x, in dollars. `one_lot_india.py` does the same for the Indian Market's Options & F&O (`o_t988.bin`, `o_t989.bin`, tab Indian Market 1 Lot): rupees, no leverage, one lot's own brokerage.
- Tests: `test_fast_board.py`, `test_one_lot.py`.
