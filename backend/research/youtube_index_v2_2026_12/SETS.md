# Index option buying, Version 2: the 20-set plan (13 Dec 2026)

The owner's ask of 13 Dec 2026: read Neeraj Joshi's two playlists and extract the strategies; finish the 117 methods
batches 1-3 read but left incomplete; read the searched videos no study has read yet; where a video's information is
less, "think and complete the strategy, then add the rules"; and store everything learnt about Indian option buying
so the next strategies can be built from it. Done set by set, in 20 sets. The machine-readable plan (every video id
and method id per set) is `registry/sets_plan.json`.

| Set | What | Size | Status |
|---|---|---|---|
| 01 | Neeraj Joshi's playlists "Options Trading for Beginners (FREE COURSE)" (19 videos) and "Trading Strategies" (23); 3 are in both | 39 videos | done 13 Dec: 33 books, paper from 18:24 IST |
| 02 | Incomplete methods missing one stated piece (the stop, the exit, a time, the strike or a setting) | 51 methods | waiting |
| 03 | Incomplete methods whose levels, trendlines or zones are judged by eye, part 1 | 30 methods | waiting |
| 04 | The same, part 2, plus the 7 Bank Nifty methods (moved to NIFTY) | 36 methods | waiting |
| 05-19 | The searched videos no study has read, best title score first (`iv_pick.score`) | 108 videos each | waiting |
| 20 | The rest of them | 94 videos | waiting |

The 1,723 unread searched videos less the ones in set 01's playlists leave 1,714 for sets 05-20. Titles scored -99
(sets 16-20 mostly) did not look like intraday option-buying methods; they are screened from their captions first and
read in full only when a method shows.

## How every set is done

1. **Read.** Each video's saved captions are read in full (Trading Video Lab, captions only; nothing is downloaded but
   captions). One record per video: its methods and its knowledge points. Every stated rule carries a quote copied from
   the captions and the moment it is spoken, checked word for word by `iv_quotes.py`.
2. **Origin** of each method:
   - `creator`: the video states the entry, the stop and the exit mechanically.
   - `completed`: a real method with a gap we fill. The book is labelled **"Rules completed by us"**.
   - `moved`: a method shown on stocks or Bank Nifty whose logic does not depend on the instrument, moved to NIFTY
     options (levels from NIFTY's own candles, never rescaled points). It can also be `moved+completed`.
   - `not_codable`: concept only, option selling, futures or positional trading, or data the desk lacks (index VWAP or
     volume, true 1-minute candle shapes, Greeks, IV, VIX, stock options). The reason is recorded.
3. **The completion defaults** are fixed for every set and are never tuned on results:
   - Strike: the current weekly expiry's ATM call (the put for a short signal).
   - Entry window: the first closed candle to 15:00; at most 3 trades a day; one position at a time.
   - A missing stop: the signal candle's other end; for an indicator cross with no signal candle, the lowest low (highest
     high) of the last 5 closed candles of the day (fewer early in the morning: yesterday's candles across a gap would
     make a meaningless stop).
   - A missing target: twice the risk (1:2). A missing exit time: 15:15 (the desk is flat by 15:14).
   - "Trail it": break-even at +1R, then 1R behind the best close (the first stop does not move before a close at +1R).
   - Levels drawn by eye: the previous day's high and low plus the 09:15-09:30 range. A swing high or low is the last
     5-bar fractal on the trading timeframe.
   - Trend by eye: NIFTY above its 50 EMA = up (calls only), below = down (puts only).
   - Candle patterns use the standard definitions. A missing timeframe is 5 minutes. Missing indicator settings are the
     platform defaults (EMA 9/21, RSI 14, MACD 12/26/9, Supertrend 10/3, Bollinger 20/2, ADX 14, Stochastic 14/3/3).
   Each default a book uses is listed on its card as an A rule ("our assumption"), next to the creator's E (stated) and
   I (inferred) rules.
4. **Duplicates.** Only a NIFTY option-buying book with the same method counts as a duplicate. A method the desk trades
   only on stocks, the NIFTY index, Bank Nifty or bitcoin (e.g. the NJ-xx books of the 11-channel study) gets its NIFTY
   option-buying version, labelled "moved". This differs from batches 1-3, where a method on the desk in any market was
   skipped.
5. **Code and check.** One function per method in `iv_sNN.py` (set NN), loaded by `iv_opt.set_modules()` and
   registered by `iv_strategies.py` with its origin. Each passes the look-ahead check (the chain cut at random, seed 23,
   and at fixed morning minutes: every decision before a cut unchanged) and the fill check. The backtest on the recorded
   chain is reported, never used to choose or tune a book.
6. **Paper.** Each coded method paper trades its own Rs 10 lakh account on the desk (source `youtube_index_v2`, the
   same collection as batches 1-3), from the moment its set is deployed (`registry/sets.json` holds each set's start).
   Paper only: no order ever reaches a broker. The deploy (`deploy_set.sh NN`, kept with the study's scratch tools) proves
   every existing book gives the same fills before and after.
7. **Knowledge.** Every knowledge point (strike choice, expiry, time of day, theta, option chain and OI, stops, targets,
   sizing, mistakes, indicators, candles and so on) goes into `backend/research/option_buying_kb/kb.json` with its quote
   and video time; `kb_build.py` checks the quotes and writes `KB.md`, which ends with what our own books measured.
8. **Page.** Premium Strategies > Indian Market > Version 2 and Index Option Buying > Version 2: a chip per set, the
   tags "Rules completed by us" and "Moved to NIFTY options", the set's video table and the 20-set summary.

## Results by set

### Set 01: Neeraj Joshi's two playlists (done Sun 13 Dec 2026; paper from 18:24 IST)

- **Read:** all 39 videos in full. 485 knowledge points went into `option_buying_kb` (0 refused), and 14 videos gave
  knowledge only.
- **Coded: 33 books, NJO-01..33** (`iv_s01.py`; records in `iv_spec_s01.json`). 9 are `completed`: his NIFTY or index
  methods with a gap we filled. 24 are `moved+completed`: shown on shares or Bank Nifty, moved to NIFTY options and
  completed. 0 state every rule themselves. His videos teach indicators, patterns and levels; few give a full exit plan.
- **Batch 1's NJS-1 is now coded.** Batch 1 filed his entry/stop/target masterclass (pG_kH1TbT6w) as a concept. Its two
  worked examples are now NJO-05 (level breakout) and NJO-06 (SMA 50 cross). He presents both only as examples of
  entries and stops and says not to follow them as strategies (00:10:51); both cards say so.
- **Not coded: 15 methods, NJO-34..48** (`iv_spec_s01.json`).
  - 5 are not option buying: a strangle carried forward, the EMA 50/200 cross (daily swing, as he says), spreads,
    selling, and a hedged sale.
  - 9 are concepts: the MTF filter, the broker app, long call/put basics, the long straddle, reading price with volume,
    Elliott waves, RSI 30/70 alone (he says never alone), the ADX trend filter (no entry), and patterns alone. The last is his own failing
    baseline; NJO-09 codes his fix.
  - 1 is blocked: MFI needs volume the index lacks.
- **Checks:** every book passed:
  - the look-ahead check (60 random cuts with seed 23, plus 09:31, 10:01, 11:16, 13:31 and 14:46 on every day),
  - the fill check,
  - signals = trades in every book,
  - all 1,050 quotes of the study re-found in the captions.

  The deploy proved the 65 earlier books give the same fills before and after, on the desk's own 12 latest sessions.
- **Backtest** (38 sessions, 5 Oct - 30 Nov 2026; reported, never used to choose or tune):
  - 17 of 33 positive, median +0.0%, 1,799 trades.
  - Best: NJO-17 (Heikin Ashi + EMA 20 + two Stochastics) +25.9%, NJO-25 (double bottom/top) +20.2%, NJO-05 (level
    breakout) +18.9%.
  - Worst: NJO-26 (support bounce) -25.2%, NJO-19 (hammer/shooting star) -23.1%, NJO-15 (Bollinger turn) -22.9%.
  - NJO-24 (morning/evening star with his conditions) traded once in 38 sessions. Nothing was loosened.
- **Data findings:**
  - **The 15:15 freeze.** The recorder's NIFTY print stands still from 15:15 to about 15:29 in 37 of 38 sessions, and
    the 15:30 print is the close (up to 179 points away). The gap books (NJO-28..30) therefore close the previous
    session's last 15-minute candle with that 15:30 print, as a chart does. Without it, 3 days per book counted as gaps
    against a stale price.
  - **The same-minute re-entry drop.** The engine drops a signal decided in the minute the same contract's previous sale
    fills. The set's books guard against it ("Re-entries" A rules). Among the 65 earlier books it cost one signal in
    38 sessions (BTM-01, 5 Nov 13:49). Their other untaken signals are by design: the 3-a-day limit counted per
    contract, stop entries never reached, and repeats while a trade is open.
  - **Thin 09:15 snapshots.** The 09:15 option snapshot comes seconds after the open (tiny day volume), and volume runs
    about a minute behind the quotes. This touches the premium VWAP books (NJO-32/33) and the option-volume filter
    (NJO-31).
- **Rollback:** `bash deploy_set.sh 01 rollback 20261213T125222Z` (backup `~/backups/premium-paper-20261213T125222Z-s01`
  on the box).
