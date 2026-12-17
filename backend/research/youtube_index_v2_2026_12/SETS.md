# Index option buying, Version 2: the 20-set plan (13 Dec 2026)

The owner's ask of 13 Dec 2026: read Neeraj Joshi's two playlists and extract the strategies; finish the 117 methods
batches 1-3 read but left incomplete; read the searched videos no study has read yet; where a video's information is
less, "think and complete the strategy, then add the rules"; and store everything learnt about Indian option buying
so the next strategies can be built from it. Done set by set, in 20 sets. The machine-readable plan (every video id
and method id per set) is `registry/sets_plan.json`.

| Set | What | Size | Status |
|---|---|---|---|
| 01 | Neeraj Joshi's playlists "Options Trading for Beginners (FREE COURSE)" (19 videos) and "Trading Strategies" (23); 3 are in both | 39 videos | done 13 Dec: 33 books, paper from 18:24 IST |
| 02 | Incomplete methods missing one stated piece (the stop, the exit, a time, the strike or a setting) | 51 methods | done 16 Dec: 40 books, paper from 20:53 IST |
| 03 | Incomplete methods whose levels, trendlines or zones are judged by eye, part 1 | 30 methods | done 16 Dec: 29 books, paper from 21:42 IST |
| 04 | The same, part 2, plus the 7 Bank Nifty methods (moved to NIFTY) and 9 once-blocked methods the 16 Dec defaults settle | 45 methods | done 16 Dec: 40 books, paper from 22:08 IST |
| 05 | The searched videos no study has read, best title score first (`iv_pick.score`): the first 108 | 108 videos | done 16 Dec: 68 books, paper from 22:26 IST |
| 06 | The next 108 in that order, and Set 05's 12 videos that had only been screened | 120 videos | done 17 Dec: 81 books, paper from 01:31 IST |
| 07 | The next 108 in that order | 108 videos | done 17 Dec: 63 books, paper from 09:36 IST; 23 more came with Set 08's first release |
| 08 | Set 07's 23 held strategies, then the next 108 in that order | 108 videos | first release 17 Dec: 23 books, paper from 10:02 IST; its own videos are partly read, work paused on 17 Dec |
| 09-19 | The next ones in that order | 108 videos each | waiting |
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
   - `not_codable`: concept only, option selling, futures or positional trading, or data the desk lacks (index volume,
     Greeks, IV, VIX, stock options). The reason is recorded. 1-minute candles and index VWAP no longer block a method:
     see the two defaults of 16 Dec below.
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
   - Added in set 02, for gaps set 01 did not meet:
     - Several variants or settings offered: the one presented first, unless the creator says which one he uses.
     - A range of values ("stop 30-40 points", "1:1.5 to 1:2"): the first value stated.
     - Contradictory statements: the one his worked examples follow, else the first stated.
     - An optional step ("you may book half"): not taken.
     - A daily-chart filter needing more history than the desk keeps (about nine sessions): the 60-minute chart, same
       settings. An entry decided on the daily chart is swing trading and is not coded.
     - "Avoid a sideways market" with no measure: no trade while ADX (14) is under 20.
     - "Big / strong candle" with no measure: a body at least twice the average of the previous 10 and at least 60% of
       its range. "Small candles": a body under that average.
     - A volume or VWAP confirmation on the index (NIFTY has neither) is dropped when it is a secondary filter, and the
       card says so. A method built on index volume is not coded. One built on VWAP
       is, since 16 Dec (see below).
     - Points stated for Bank Nifty or Sensex: rescaled by the price ratio in his own example, else by 0.45 (Bank Nifty)
       or 0.31 (Sensex), to the nearest 5 points.
   - Added in sets 03-04 (16 Dec 2026), for what creators judge by eye; fixed before any result was seen. T is the trading
     timeframe, ATR is ATR (14) on T, and "at a level" means within 0.05% of NIFTY (about 12 points):
     - Levels or zones on a level chart the creator names (15 minutes, 1 hour): that chart's two newest confirmed 5-bar
       fractal highs and lows. With no level chart: the previous day's high and low plus the 09:15-09:30 range, as before.
     - Breakout: a close beyond the level. Retest: the first later candle that comes back to the level and closes beyond it
       again; a close back through it first cancels it. Bounce: a candle touching the level that closes back on its side.
     - Fake-out, trap or stop hunt: a wick beyond the level with a close back inside, or a close back inside within three
       candles of a close beyond.
     - Trendline: through the last two confirmed fractal highs when the newer is lower (its upward break buys a call), or
       the last two fractal lows when the newer is higher (its downward break buys a put); a break is a close beyond it.
     - Structure break: a close beyond the last confirmed opposite fractal. Fair value gap: the standard three candles.
     - Consolidation: today's last 6 closed candles within 2 x ATR, growing while candles close inside; a close beyond
       breaks it.
     - "Swing" stop: today's newest confirmed fractal beyond the entry, else the last five closed candles' extreme.
     - "Trend or sharp move before": the close is at least 2 x ATR beyond the close 10 candles earlier. "Stop too big":
       over 2 x ATR. A flat average moved less than 0.25 x ATR over 5 candles; a rising one at least that much.
     - "Narrow" CPR or opening range: narrower than the average of the previous 5 sessions' (wide: wider).
     - On the option's own chart: high volume is at least twice the previous 10 candles' average; a momentum minute rises at
       least twice the average absolute change of the previous 10 minutes. Open-interest build-up: the named strikes' OI
       (else the ATM pair's) rising over the named window (else the last 15 minutes).
     - India VIX or another missing feed: that filter is dropped.
     These are code in each set file's shared helpers (tested for look-ahead), so every book means the same thing by them.
   - Added on 16 Dec 2026, for two things batches 1-3 filed as "blocked":
     - **A 1-minute candle** is read as its body. The recorder keeps one NIFTY print a minute, so the candle opens at the
       previous minute's print and closes at its own. Engulfing and star patterns are defined on those prints. Patterns
       that need wicks (hammer, pin bar, shooting star, doji) are read on 3-minute candles.
     - **VWAP as the core of a method** (a cross, a bounce, a retest of it on the NIFTY spot or futures chart) is read on
       the ATM option's own chart, whose volume the desk records: the call's for a call, the put's for a put.
   - Added on 16 Dec 2026, for the moment of entry:
     - When the creator enters **"as soon as it breaks"**, **at the touch**, or calls **the retest itself** the entry, it is
       read on NIFTY's own one-minute prints: the first print beyond the level, or back at it (at most 0.05% through it).
     - A plain "breaks" with nothing more stays a candle's close beyond the level. So does a break that the same video
       defines by a closing, even if it later says "as soon as it breaks".
   - The line between completing and inventing: a gap in the stop, target, exit, time, strike, a setting or a vague
     threshold is filled; the entry trigger itself is never invented. If it cannot be read, the method is not coded.
   Each default a book uses is listed on its card as an A rule ("our assumption"), next to the creator's E (stated) and
   I (inferred) rules.
4. **Duplicates.** Only a NIFTY option-buying book with the same method counts as a duplicate. A method the desk trades
   only on stocks, the NIFTY index, Bank Nifty or bitcoin (e.g. the NJ-xx books of the 11-channel study) gets its NIFTY
   option-buying version, labelled "moved". This differs from batches 1-3, where a method on the desk in any market was
   skipped.
5. **Code and check.** One function per method in `iv_sNN.py` (set NN), loaded by `iv_opt.set_modules()` and
   registered by `iv_strategies.py` with its origin. Each passes the look-ahead check (the chain cut at random, seed 23,
   and at fixed morning minutes: every decision before a cut unchanged) and the fill check. Since set 02 a cut rebuilds
   only its own day, and every day's decisions are also rebuilt with all later days removed, so the check stays fast with
   hundreds of books; two strategies written to cheat on purpose are still caught. The backtest on the recorded chain is
   reported, never used to choose or tune a book.
6. **Paper.** Each coded method paper trades its own Rs 10 lakh account on the desk (source `youtube_index_v2`, the
   same collection as batches 1-3), from the moment its set is deployed (`registry/sets.json` holds each set's start).
   Paper only: no order ever reaches a broker. The deploy (`deploy_set.sh NN`, kept with the study's scratch tools) proves
   every existing book gives the same fills before and after.
7. **Knowledge.** Every knowledge point (strike choice, expiry, time of day, theta, option chain and OI, stops, targets,
   sizing, mistakes, indicators, candles and so on) goes into `backend/research/option_buying_kb/kb.json` with its quote
   and video time; `kb_build.py` checks the quotes and writes `KB.md`, which ends with what our own books measured.
8. **Page.** Premium Strategies > Indian Market > Version 2 and Index Option Buying > Version 2: a chip per set, the
   tags "Rules completed by us" and "Moved to NIFTY options", the set's video table and the 20-set summary. Since set 02
   each batch's cards are a file of their own (`frontend/app/premium-strategies/iv2/`), loaded when its chip is opened,
   and the page carries the knowledge base of step 7, by topic, with each point's video and time.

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

### Set 02: the methods that missed one piece (done Wed 16 Dec 2026; paper from 20:53 IST)

- **Read:** 48 videos re-read in full. 523 knowledge points went into `option_buying_kb` (1,008 in all). One method's video
  (NBT-1) has no captions and was not re-read.
- **Coded: 40 books** (`iv_s02.py`; records in `iv_spec_s02.json`), from 40 of the 51 methods. 34 are `completed`. 6 are
  `moved+completed` (OP2-03, STB-01, SWS-02, TNT-01, TST-03, TTS-01). None states every rule itself.
- **Refused: 12 methods**, 10 from the plan and 2 more met on the way (ANG-6, KSG-2).
  - 4 are blocked: KBT-1 (a paid "smart data" line), ZBT-2 (India VIX and advance-decline), NKS-1 (one of its two
    trigger lines is never named) and KSG-1 (two anchored VWAP lines; the 16 Dec VWAP default may settle it, so set 04
    looks again).
  - 5 are incomplete, because the entry itself is not stated or cannot be read: ASK-1, VPF-1, SIN-1, KSG-2, ADB-1.
  - 2 are concepts (OPT-1, ANG-6) and 1 is not option buying (TOS-1).
- **Checks:** all 40 books passed:
  - the look-ahead check (60 random cuts with seed 23, plus 09:31, 10:01, 11:16, 13:31 and 14:46 on every day) and the
    same decisions with later days removed,
  - the fill check, and signals = trades in every book,
  - all 1,582 quotes of the study re-found in the captions.

  On the box, the deploy proved the 98 earlier books give the same fills before and after, and 38 of the 40 new books
  traded on the desk's own latest sessions.
- **Backtest** (38 sessions, 5 Oct - 30 Nov 2026; reported, never used to choose or tune):
  - 21 of 40 positive, 17 negative, 2 with no trade; median +0.46%; 1,399 trades (with PRB-09 as corrected, see below).
  - Best: ROS-04 +24.3%, SAM-01 +23.8%, TST-03 +21.0%, STC-01 +18.3%, TGS-01 +14.7%.
  - Worst: STB-01 -8.7%, TSC-01 -8.1%, TCM-02 -8.1%, CSP-04 -7.8%, BBT-01 -6.2%.
  - 38 sessions is a short sample, and the best of 40 books looks good partly by luck.
  - MWM-05 and P2D-02 never traded. Seven more traded 7 times or fewer: PVC-02 (1), TNT-01 (2), PHN-07 (3), SAH-02 (4),
    SBO-01 (5), OMJ-01 (6), TTS-01 (6). Nothing was loosened.
- **Where a book differs from its video** (each is on its card):
  - TCH-05 and DHN-04 are coded same-day although the video's example ran longer; their hourly averages warm up on six
    sessions. MYT-01's hourly EMA 50 is used from its 40th candle.
  - BBT-01's daily DMI is read on the 60-minute chart. PHN-09's own trend script is replaced by the EMA 50. ZEB-01's VWAP
    check is dropped.
  - OMJ-01 leaves at 15:14, not 15:25. PRB-09's 80-point gap rule skips 19 of the 38 sessions.
  - DTS-01 and TCM-02 state no minimum stop, so some stops are very near (TCM-02's median is 7 NIFTY points).
  - PVC-02, CSP-04 and TGS-01 rest on partly garbled captions.
  - KRA-01: the results the creator claims belong to a later set of settings the video never reads out.
- **The desk's loop was made faster the same evening** (`premium-paper-service/cycle.py`, 20:55 IST). It now builds only
  the sessions a contract needs and skips contracts a book has no order on. The fills are identical (9,835 documents
  compared locally, 1,139 on the box), and the index books' part of a cycle fell from 3.8 s to 0.5 s.
- **Rollback, in this order:** the loop first (`deploy_cycle.sh rollback 20261216T152439Z`), because it calls an argument
  the older `iv_opt.py` lacks; then the set (`bash deploy_set.sh 02 rollback 20261216T152151Z`, backup
  `~/backups/premium-paper-20261216T152151Z-s02` on the box).

### Set 03: levels judged by eye, part 1 (done Wed 16 Dec 2026; paper from 21:42 IST)

- **Read:** 30 videos re-read in full. 296 knowledge points went into `option_buying_kb` (1,304 in all).
- **Coded: 29 books** (`iv_s03.py`; records in `iv_spec_s03.json`): 27 of the 30 planned methods and 2 more found in the
  same videos. 28 are `completed`; CSP-05 states every rule itself (`creator`).
- **Two refusals overturned** by the 16 Dec defaults: LMN-03 (a 1-minute engulfing) and PRJ-01 (a VWAP breakout, read on
  the ATM call's own chart).
- **Refused: 5 methods.** TCI-2 (a hidden zone indicator) and TWJ-2 (weekly levels, positional) are blocked. MGK-1 and
  INH-1 never state an entry. POS-4 is option selling.
- **Checks:** all 29 books passed the look-ahead check (60 random cuts with seed 23, the five fixed morning and afternoon
  minutes on every day, and later days removed) and the fill check. Signals = trades in every book. All 1,897 quotes of
  the study were re-found. On the box, the deploy proved the 138 earlier books give the same fills before and after.
- **Backtest** (38 sessions, 5 Oct - 30 Nov 2026; reported, never used to choose or tune):
  - 18 of 29 positive, 9 negative, 2 with no trade; median +1.28%; 1,102 trades (with LWM-02 and LWM-03 as corrected, see
    below).
  - Best: TME-01 +23.6%, DEV-02 +20.1%, BOB-01 +17.1%, MMR-02 +15.1%, PRJ-01 +10.7%.
  - Worst: DHV-01 -22.7%, LWM-02 -15.2%, LWM-03 -13.8%, KML-01 -10.5%, TCI-03 -4.9%.
  - 38 sessions is a short sample, and the best of 29 books looks good partly by luck.
  - ANG-03 and E2C-01 never traded, because several rare conditions must meet. POS-03 traded 2 times, ANG-02 4, TWJ-01 4
    and P2D-01 9. Nothing was loosened.
- **Lowest-confidence readings** (each is on its card): TCI-03 and MTJ-01 (the opening range's trap side), TWJ-01 (the
  signal candle at a Camarilla level), TTA-01 (only the put side is shown; the call is its mirror), TPL-01 (a 5-point
  stop on one print a minute), TDR-01 (its CPR and order-block checks are dropped), DEV-01 (a paid Renko tool is replaced
  by fractals), ANG-03, E2C-01 (put side only), MMR-02 and P2D-01.
- **Shared helpers made faster** before the deploy: fractals are worked out once per chart instead of at every minute.
  74,248 answers and the orders of all 29 books were identical; the set's context time fell from 21.9 s to 4.7 s.
- **Rollback:** `bash deploy_set.sh 03 rollback 20261216T161033Z` (backup
  `~/backups/premium-paper-20261216T161033Z-s03` on the box).

### Set 04: levels judged by eye, part 2 (done Wed 16 Dec 2026; paper from 22:08 IST)

- **Read:** 41 videos re-read in full. 339 new knowledge points went into `option_buying_kb` (1,643 in all).
- **Coded: 40 books** (`iv_s04.py`; records in `iv_spec_s04.json`) from 40 of the 45 methods. 35 are `completed` and 5 are
  `moved+completed` (AOL-01, CAK-01, HTI-02, SIN-02, SMV-01).
- **Refused: 5 methods.** CSP-2 (two Supertrends whose settings the captions garble), UPT-1 (a paid indicator's signal) and
  OTA-1 (levels without a trade rule) are incomplete. FNT-1 (a 10-15 second trade at the open) and VVS-1 (yesterday's
  open interest) need data the desk does not record.
- **Checks:** all 40 books passed the look-ahead check (60 random cuts with seed 23, the five fixed minutes on every day,
  and later days removed) and the fill check. Signals = trades in every book. All 2,311 quotes of the study were
  re-found. On the box, the deploy proved the 167 earlier books give the same fills before and after.
- **Every book's code was also read against its record.** This found what the automatic checks cannot:
  - TCH-03 bought when NIFTY had **not** broken the reversal candle (a reversed comparison). Fixed and tested again; the
    entry lines of every set were then searched for the same mistake, and none was left.
  - CAK-01 had a condition of ours that contradicted the creator's own pullback candle. Removed.
  - ECU-01 lacked the creator's second window (13:30-15:00). Added.
- **Backtest** (38 sessions, 5 Oct - 30 Nov 2026; reported, never used to choose or tune):
  - 29 of 40 positive, 11 negative; median +4.53%; 1,479 trades (with HPL-03 as corrected, see below).
  - Best: TCH-04 +46.8%, VGD-01 +32.4%, TCM-01 +26.5%, TCH-03 +16.5%, LTE-01 +15.7%.
  - Worst: BTS-01 -16.7%, STM-02 -13.7%, EQD-01 -11.8%, IOA-02 -11.4%, FTS-01 -10.4%.
  - 38 sessions is a short sample, and the best of 40 books looks good partly by luck.
  - AOL-01, CAK-01 and MWM-04 traded once; JBD-02 and TNT-02 3 times; HPL-04 5 times. Nothing was loosened.
- **Where a book differs from its video, or rests on our reading** (each is on its card):
  - Filters dropped because the desk has no such data: QSP-01 (open interest), VGD-01 (volume), SIN-02 (its gates; it also
    never holds overnight).
  - Our numbers for things judged by eye: AOL-01's zone (45 points), APT-02's crosses within 3 candles, CAU-01's EMA gap
    (0.25 ATR), PRB-07's zone (1 ATR), CAK-01's RSI bands (60-63 and 37-40), STM-02 and TNT-02's 5-session average range.
  - IOA-01 and IOA-02 use stop buffers of 2 and 5 points. BTS-01's day limits are +30.8 and -24.6 points.
  - HTI-02 buys calls only. MWM-04 books half where the video books 30%. LTE-01 books half only at a level 0.5-2R away.
  - JBD-02's stop limit (2 ATR) skips most of its signals (57 of 66). KSG-01 skips when a call and a put signal together.
  - ROS-02's trigger can carry over to the next session. SMV-01 rests on garbled captions: only the pattern is the
    creator's.
- **Rollback:** `bash deploy_set.sh 04 rollback 20261216T163528Z` (backup
  `~/backups/premium-paper-20261216T163528Z-s04` on the box).

### Set 05: the first 108 of the new videos (done Wed 16 Dec 2026; paper from 22:26 IST)

- **Read:** 108 videos from 64 channels that no earlier study had opened, the best-titled of the 1,714. 84 were read (79 in
  full, 5 in the parts that hold a method) and 24 screened from their captions because they hardly speak of an entry or a
  stop. 242 new knowledge points went into `option_buying_kb` (1,885 in all).
- **Coded: 68 books** (`iv_s05.py`; records in `iv_spec_s05.json`) from 58 of the videos and 44 channels: 3 `creator`
  (ALG-04, DDN-07, P2D-04), 42 `completed` and 23 `moved+completed`.
- **Refused: 31 methods,** each with its reason: 12 incomplete (the trigger cannot be read), 9 not option buying (selling,
  spreads or swing trades), 6 the same as a book we have, 3 need data the desk lacks, 1 only a concept. Another 12 videos
  hold no method, only knowledge points.
- **Checks:** all 68 books passed the look-ahead check (60 random cuts with seed 23, the five fixed minutes on every day,
  and later days removed) and the fill check. Signals = trades in every book. All 2,880 quotes of the study were
  re-found. On the box, the deploy proved the 207 earlier books give the same fills before and after.
- **Every book's code was also read against its video.** Seven were corrected before the deploy:
  - SRI-04 looked for the price gap on the wrong side of the swing low, so it could never trade.
  - PRB-12, ALA-01 and TCI-04 waited for a candle to close, where the creator enters as soon as price touches or breaks
    the level (TCI-04: above the pin bar or morning star).
  - ROS-05 had a stop of ours. The creator says he uses no target and no stop, so it leaves on the RSI cross or at 15:14.
  - GRW-04 missed a price that jumps from one side of the range to the other. DHN-06 had a wrong sentence on its card.
  - This led to the moment-of-entry rule (step 3 above) and to the corrections below.
- **Backtest** (38 sessions, 5 Oct - 30 Nov 2026; reported, never used to choose or tune):
  - 33 of 68 positive, 30 negative, 5 without a trade; median of the 63 that traded +1.3%; 2,938 trades (with
    GRW-03 as corrected, see below).
  - Best: TCH-07 +46.6%, WLE-01 +45.5%, BUL-02 +35.4%, STM-03 +33.0%, RBM-01 +20.2%.
  - Worst: EQS-04 -24.9%, NTP-01 -16.6%, GRW-04 -12.0%, HTR-01 -11.1%, PLE-02 -10.3%.
  - 38 sessions is a short sample, and the best of 68 books looks good partly by luck.
  - No trade at all: AOF-01, DHN-07, DHT-03, P2D-03 and P2D-04. Their conditions are rare: on P2D-04's six expiry days the
    call and the put were never both at Rs 10 or less in its window. STP-02 and GRW-02 traded once, TGU-01 3 times. Nothing
    was loosened.
- **Where a book differs from its video, or rests on our reading** (each is on its card):
  - Our levels (previous day's high and low, opening range, fractals) where the creator judges by eye: BUL-01, BUL-02,
    STM-03, KSA-01, DHT-04, TCI-04, SRI-01 and others.
  - SRI-01 to SRI-06 come from one video on ICT methods and are moved to NIFTY. Limit orders are read as touches, with a stop
    of at least 0.05%. SRI-03 follows every gap of the day; SRI-05's sweep must be the next hourly candle.
  - DDN-06 uses EMA 10 over SMA 30 in place of a paid indicator. NMN-01 leaves out the futures-VWAP set-up, and NTP-02 the
    volume check. SAH-03 buys only the bought leg of the creator's spread.
  - TSC-02 buys next week's option one strike in the money, as the creator says.
  - PLE-01 books half and then moves the stop to cost. KML-04 holds 8 minutes. PRB-12's touch zone is 0.05%.
  - GTR-01 rests on garbled captions: trust it least.
- **Rollback:** `bash deploy_set.sh 05 rollback 20261216T165350Z` (backup `~/backups/premium-paper-20261216T165350Z-s05` on the box).

### Corrections to sets 02-05 (Wed 16 Dec 2026, 22:55 IST, before any of these books had traded)

Set 05's reading showed a kind of mistake no automatic check can find: waiting for a candle to close where the creator
enters at once. So the entry words of every book of the sets that only enters at a candle's close were read again, and Set
02's 40 books were compared with their videos once more. Five books were corrected:

| Book | The creator's words | Now | 38-session test, before and after |
|---|---|---|---|
| PRB-09 (set 02) | "as soon as it breaks we enter right here" (16:09) | a later candle is entered on the first print beyond yesterday's last 15 minutes | +4.1% (19 trades), +14.0% (22) |
| LWM-02 (set 03) | "as soon as the next candle takes the retest, my entry is made" (10:56) | the retest is the first print back at the level | -6.0% (78), -15.2% (82) |
| LWM-03 (set 03) | "make your entry at the third touch" (03:26) | the first print back at the rising line; the stop is his 15 points | +1.6% (54), -13.8% (68) |
| HPL-03 (set 04) | "as soon as it breaks this low we enter at once" (24:14) | the breakout half enters on the first print past the swing; the fake-out half still waits for the close, as in his example | +9.0% (40), +10.0% (40) |
| GRW-03 (set 05) | "it comes back and tests the range, and that is your entry" (01:20) | the first print back at the range within an hour of the first print beyond it | -1.3% (4), -1.2% (3) |

- **Two of the five test worse this way and stay corrected:** the rule is the creator's, and no result chooses a rule here.
- **Looked at and left alone:**
  - HPL-04 and PRB-06, because their videos define the break by a closing (17:15 and 14:05), and LTE-01, whose video only
    says "breaks".
  - DTS-01: the "minimum 24 points" of its stop is not a rule, because his own examples use 17 to 30 points.
  - KKH-01's exit on either line and CSP-03's stop: the captions allow two readings, and the cards say which one is used.
  - NJO-26 (set 01), which already trades; its card states the reading.
- **Checks:** 3,000 random cuts and six fixed minutes a day found no look-ahead in the five. All 2,884 quotes of the study
  were re-found. The other 270 books' backtest is unchanged, and on the box they give the same fills before and after.
- **Rollback:** `bash deploy_fix.sh rollback 20261216T172308Z` (backup `~/backups/premium-paper-20261216T172308Z-fix` on the
  box).

### Set 06: the next 108 new videos (done Thu 17 Dec 2026; paper from 01:31 IST)

- **Read:** 100 of the 108 planned videos read from their captions, 8 screened out (no intraday method in the captions), plus
  12 videos of Set 05 that had only been screened: 112 reading records from 88 channels.
- **81 strategies** from 64 videos and 53 channels: 3 `creator` (ATN-02, CSP-08, TAD-01), 62 `completed`, 16 `moved+completed`.
  Four come from Set 05's 12 videos (BTS-02, NMN-03, PLE-05, PLE-06).
- **Refused: 52 methods,** each with its reason: 19 incomplete, 15 not option buying (selling, spreads, swing or overnight
  trades), 8 only a concept, 6 need data the desk lacks, 4 the same as a book we have.
- **232 knowledge points** added to `option_buying_kb` (2,117 now).
- **Every book's code was read against its video, rule by rule.** 33 of the 81 were corrected before the deploy, and five
  strategies the first reading had missed were added (TLE-04, TLE-05, GYA-02, DAT-02, DAT-03). What was wrong, by kind:
  - the moment of entry or exit: a close where the creator acts at the touch, or the reverse (BHE-01, SKA-01, STB-02, GYO-01,
    PGU-01's stop and others);
  - a stop or target of ours beside the creator's own, or his own number replaced (TIN-01, TRI-03, STB-04, YTT-02 and others);
  - his own levels, candles or chart left out: PRT-04 and PRT-05 (yesterday's close, today's high), TRS-01 (out at the previous
    high or the next gap), DHS-02 (his own reversal candles), ECU-03 (the 2 o'clock candle), NTP-04 (the run is read on Heikin
    Ashi candles and an opposite set-up turns the position);
  - a step or a second way in that was dropped: AWC-02, PRT-02, SAH-04, the TLE, GYA and DAT families.
- **Checks:** all 81 passed the look-ahead check (60 random cuts with seed 23, nine fixed minutes on every day from 09:21 on,
  and later days removed) and the fill check. The random cuts found one fault that a backtest hides: PRT-02 stayed silent until
  the 09:15-09:30 range was known, so live it would have missed its earliest trades. It was fixed, and then all 356 books were
  tested at 09:21, 09:25, 09:28 and 09:30: none differs. Signals = trades in every book. All 3,565 quotes of the study were re-found. On the box,
  the deploy proved the 275 earlier books give the same fills before and after.
- **Backtest** (38 sessions, 5 Oct - 30 Nov 2026; reported, never used to choose or tune):
  - 36 of 81 positive, 45 negative, 0 without a trade; median of the 81 that traded -0.5%; 3,241 trades.
  - Best: AWC-01 +50.9%, ITR-01 +41.0%, GYA-02 +39.9%, STS-02 +26.9%, YTT-03 +23.6%.
  - Worst: ATN-02 -28.1%, GYA-01 -20.0%, RMA-01 -19.5%, GGY-01 -17.4%, CSP-08 -15.2%.
  - 38 sessions is a short sample, and the best of 81 books looks good partly by luck.
  - Few trades: ADC-01 2, BHE-01 2, BTI-01 2, CTR-01 2, E2C-03 1, ECU-03 4, NTI-02 1, PGU-01 2. Their stated conditions are rare; nothing was loosened.
- **Where a book differs from its video, or rests on our reading** (each is on its card):
  - Our levels (previous day's high and low, opening range, fractals) where the creator judges by eye: DAT-01 to DAT-03, MPR-01,
    BTI-01, STB-02, STB-03, PRT-01 to PRT-03 and others.
  - The option's own VWAP stands in for the index VWAP, which needs a volume NIFTY lacks: CSO-01, NTS-01, SKA-01, AWC-01.
  - PRT-01 does not halve its size against the previous trend, as the creator does. NTP-04 and PRT-04's optional half bookings
    are not taken.
  - TAD-01 buys the call and the put together at 15:00 on expiry day and is sold by 15:14.
- **Rollback:** `bash deploy_set.sh 06 rollback 20261216T195725Z` (backup `~/backups/premium-paper-20261216T195725Z-s06` on the box).

### Set 07: the next 108 new videos (first release Thu 17 Dec 2026; paper from 09:36 IST)

- **Read:** 96 of the 108 planned videos read from their captions (71 channels), 12 screened out (no intraday method in the captions).
- **63 strategies released** from 42 videos and 33 channels: 30 `completed`, 33 `moved+completed`.
- **Held for a later release: 22** (released the same day with Set 08, and RUM-02 with them). 11 had an open point against their video (ANG-08, BKM-03, TRP-01, AAT-02, HPL-07, TCH-12,
  SIA-01, SIA-02, THU-05, RUM-01, E2C-06), 9 were still being compared with it (ARV-01, E2C-07, NGU-01, NMN-04, PCA-01,
  TBI-01, UKR-01, UKR-02, VJI-02), and 2 the first reading had missed were not coded yet (BJJ-15, BJJ-16).
- **Refused: 37 methods,** each with its reason: 12 incomplete, 10 only a concept, 8 not option buying (selling, spreads, swing
  or overnight trades), 5 the same as a book we have, 2 need data the desk lacks.
- **248 knowledge points** added to `option_buying_kb` (2,365 now).
- **Every released book's code was read against its video, rule by rule.** The last round corrected nine: AFM-01, BJJ-07 (the break
  test was turned round), BJJ-11 (enters on the print through the rising line), BTI-06, DDN-09 (also the breaks of R2 / R3 and
  S2 / S3), SIM-03, SMH-01 (his stop is a line turning, so ours was removed), TCI-07 and VPD-04. DDN-17, which the first
  reading had missed, was added.
- **Checks:** all 63 passed the look-ahead check (60 random cuts with seed 23, nine fixed minutes from 09:21 on every day, and
  later days removed) and the fill check. All 4,003 quotes of the study were re-found. On the box, the deploy proved the
  356 earlier books give the same fills before and after.
- **Backtest** (38 sessions, 5 Oct - 30 Nov 2026; reported, never used to choose or tune):
  - 38 of 63 positive, 25 negative, 0 without a trade; median +2.0%; 2,410 trades.
  - Best: MRK-02 +40.0%, AFM-02 +27.9%, E2C-04 +25.7%, SMH-02 +23.0%, MRK-03 +19.2%.
  - Worst: GRW-07 -21.6%, DDN-12 -16.2%, SBH-03 -14.3%, BJJ-14 -13.5%, BTI-05 -13.2%.
  - 38 sessions is a short sample, and the best of 63 books looks good partly by luck.
  - Few trades: BTI-06 3. Their stated conditions are rare; nothing was loosened.
- **Where a book differs from its video, or rests on our reading** (each is on its card):
  - The weekly CPR of DDN-08, DDN-09 and DDN-17 comes from the previous calendar week's recorded sessions.
  - BJJ-05 and BJJ-06 come from one video and share about two thirds of their trades.
  - VPD-04's levels are ours (yesterday's high and low, the 09:15-09:30 range): the creator draws them by eye.
- **Rollback:** `bash deploy_set.sh 07 rollback 20261217T040111Z` (backup `~/backups/premium-paper-20261217T040111Z-s07` on the box).

### Set 08, first release: Set 07's held strategies (Thu 17 Dec 2026; paper from 10:02 IST)

- **23 strategies** from 20 videos and 18 channels of Set 07: 11 `completed`, 12 `moved+completed`. They were held back on
  17 Dec until their code had been compared with the video.
- **Right as they were: 8** (ARV-01, E2C-07, NGU-01, NMN-04, TBI-01, TCH-12, THU-05, UKR-01).
- **Corrected from the video: 12.**
  - ANG-08 enters on the print above the confirming candle, one trade per cross.
  - BKM-03 leaves only when the averages have turned and price closes beyond them.
  - PCA-01's target is twice the premium.
  - UKR-02 takes one strike out of the money on each side, from 14:30.
  - VJI-02's VWAP stop acts on a print.
  - SIA-01 and SIA-02 count three red or green Heikin Ashi candles for the bottom or top.
  - HPL-07's pattern is void once the opposite band is tested.
  - E2C-06 takes no trade when the stop is over 2 x ATR away.
  - AAT-02 reads the lower high on the 1-hour chart.
  - TRP-01 runs on 15 minutes.
  - RUM-01 counts a gap against its bias as part of the move, and the move's start is the target.
- **New from the same videos: 3** the first reading had missed: RUM-02 (the 25%-of-ATR sweep later in the day), BJJ-15 (cloud
  retest with a DMI cross) and BJJ-16 (RSI reversal at the cloud).
- **Checks:** all 23 passed the look-ahead check (60 random cuts with seed 23, nine fixed minutes from 09:21 on every day, and
  later days removed) and the fill check. A new check (`find_errors.py`, not in the repo) ran each one on every recorded day
  and at 16 times of day: no crash. All 4,227 quotes of the study were re-found. On the box, the deploy proved the 419
  earlier books give the same fills before and after.
- **Backtest** (38 sessions, 5 Oct - 30 Nov 2026; reported, never used to choose or tune):
  - 14 of 23 positive, 9 negative; median +0.6%; 899 trades.
  - Best: ANG-08 +39.0%, BKM-03 +33.3%, TBI-01 +27.8%, E2C-06 +13.8%, ARV-01 +10.6%.
  - Worst: E2C-07 -16.8%, TCH-12 -10.6%, RUM-02 -6.5%, BJJ-16 -5.8%, UKR-02 -2.1%.
  - 38 sessions is a short sample, and the best of 23 books looks good partly by luck.
  - Few trades: AAT-02 6, PCA-01 5, RUM-02 7, SIA-01 2, SIA-02 7, UKR-01 2, UKR-02 6. Their stated conditions are rare; nothing was loosened.
- **Still to come in Set 08:** its own 108 videos. Work paused on 17 Dec at the owner's word. 13 strategies from the first
  three groups are coded and tested but not yet compared with their videos, so they are not released.
- **Rollback:** `bash deploy_set.sh 08 rollback 20261217T042712Z` (backup `~/backups/premium-paper-20261217T042712Z-s08` on the box).
