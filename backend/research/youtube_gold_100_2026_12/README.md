# YouTube 100 gold strategies (December 2026)

After the YouTube 50, the owner asked for 100 more gold (XAU/USD) strategies from YouTube (6 Dec 2026). The mix is the
YouTube 50's, doubled: 40 scalping, 30 intraday, 10 price action, 10 breakout and momentum, and 10 smart money concepts
and ICT. Each strategy:

- is extracted exactly from its video;
- is paper traded on its own Rs 10 lakh account in Premium Strategies -> Gold Trading -> YouTube 100 Strategies, with
  its own switch and a master switch;
- is backtested over five years with the original rules;
- is ranked.

Paper only: nothing in this study can place a real order. The YouTube 50 (`../youtube_gold_50_2026_12`) is not
changed; this package only imports its shared helpers (`g50_common.py`) and its data loader (`g50_data.py`).

**Results:** `REPORT.md`, written by `g100_report.py` from the files below; nothing in it is typed by hand. Forward
(paper) results are on the app's tab.

## How a video becomes a strategy

| Step | Script | Output |
|---|---|---|
| 1. Search YouTube by category, worded apart from the YouTube 50's searches (titles only, yt-dlp), in three waves | `g100_search.mjs <cat\|all>` | `catalogue/search_<cat>-w1/-w2/-w3.json` |
| 2. Skip videos any earlier study already picked, cited or read | `g100_covered.py` | `registry/covered.json` |
| 3. Rank titles that name a method; at most 2 a channel; a later wave skips earlier picks | `g100_rank.py`, `g100_pick.py` | `catalogue/picks_<cat>_w<n>.tsv` |
| 3b. Carry over the YouTube 50's unread picks (177 with captions) and re-rank its never-picked search hits | (picks file; the 50's searches folded in as `search_<cat>-g50*.json`) | `catalogue/picks_a_carry.tsv` |
| 4. Save captions only (no media), one video at a time | `g100_fetch.mjs [--only ids]` | the Trading Video Lab's evidence folder |
| 5. Order reading by rule density (reading order only, never a verdict) | `g100_screen.mjs`, `g100_density.mjs` | `catalogue/screen.json`, `catalogue/density.json` |
| 6. Read each transcript in full and write its rules | reader agents (`READ_BRIEF.md`), in batches, densest first | `read/<video>.json` |
| 7. Prove every quote is in the captions | `g100_quotes.py read <id>` / `g100_quotes.py` (all coded) | `0 problems` |
| 8. Sort the complete readings for coding (timeframe, overlaps, same creator) | `g100_triage.py` | decisions in `registry/not_coded.json` |
| 9. Code the rules | coder agents (`CODE_BRIEF.md`): `g100_m01.py` ... `g100_m33.py` | `RECORDS` |
| 10. Register them with the channel engine | `g100_strategies.py` | `yc_strategies.STRATEGIES` |
| 11. Fire test (counts only, no P&L) | `g100_smoke.py SIDs 250` | trades a day, exit mix |
| 12. Look-ahead and fill checks | `g100_checks.py 12 120` | `results/checks.json` |
| 13. Five-year backtest, run once on the finished v1 rules | `g100_backtest.py` | `results/backtest.json`, `results/bt/<sid>.json` |
| 14. App data and report | `g100_export.py <paper start>`, `g100_report.py` | `frontend/app/premium-strategies/gold100Data.ts`, `REPORT.md` |

`g100_tally.py` counts the readings at any point. The two briefs the reader and coder agents worked from are kept
here as `READ_BRIEF.md` and `CODE_BRIEF.md` (their `D:/tmp/g100` paths were the working copy at the time;
`gold_books.txt` there is kept as `registry/gold_books.txt`).

### A reading (`read/<video>.json`)

- Holds the video's verdict: complete, incomplete, ambiguous, concept, blocked or not_applicable.
- Holds each strategy the video teaches, with its rules tagged **E** (stated) or **I** (inferred from the speaker's
  words). Every E/I rule carries a verbatim caption quote and its time in the video.
- Lists the gaps the video leaves open, the creator's claims (kept apart and never treated as results), and any
  similar existing book.
- Ten readings were done for the YouTube 50 and are coded here; each says so in its `origin` (most were held back
  there only because their category was full).
- Hindi captions are kept in their romanised form.

### A coded record (`g100_m*.py`)

- Codes the reading's E/I rules exactly, using the numbers the video states as its `params`.
- Every gap the code has to fill is an **A** rule (our assumption) in its `assume` list, with the reason: the most
  neutral, common reading of the video, never one chosen for its results. A rules were fixed before any backtest, and
  no coder saw P&L: the smoke test prints counts only.
- Every record is version **v1**. A changed rule or number would be a new version, never an edit.
- The app shows E, I and A rules separately.

## Selection policy

The YouTube 50's policy, unchanged, plus the conventions this study added (marked *new*).

- **Categories:**
  - scalping: 1-5 minute entries;
  - intraday: 15 minute to 1 hour entries, or session trades;
  - price action, breakout and SMC: by method, from any search pool. Price action means patterns, levels, supply and
    demand, structure and trend lines, with no indicator as the trigger (an indicator may filter the trend). A break
    of a range or a level with resting orders is a breakout (as the YouTube 50's XB-03 and this study's YB-09), not
    price action.
  - When the breakout and SMC quotas were full, a later breakout or smart-money method was counted by its entry
    timeframe (scalping or intraday). Its name ends "(breakout / smart-money method on N-minute entries)".
- **Only codeable videos:** a video is coded only when it states an entry, a stop and an exit. Otherwise:
  - concept videos are not coded;
  - methods built on closed-source or paid indicators, order flow, or hand-drawn zones with no rule are blocked;
  - swing methods (4-hour or daily entries) are left out, because the desk is intraday.
- **Duplicates are excluded:**
  - (a) a method with the same rules as a book already on the desk, in the YouTube 50 or earlier in this study, from
    any creator;
  - (b) the same creator using the same entry trigger.
  - The same creator with a different entry model is allowed, with a note; each record's `similarNote` says how it
    differs from the closest existing book.
- **Held back:** `registry/not_coded.json` says why each video read as complete was not coded: a duplicate, left out
  (swing, or not gold), or a reserve (no timeframe stated, an undefined indicator or number, hand-drawn lines, or read
  after its category's places were full). The tab and REPORT.md show that reason first.
- **Option rule:** when a video states several options with no default, the code takes the option its worked
  examples use, otherwise the first stated, and an A rule says so.
- **Timeframe:** a video that says "any timeframe" may be coded on 15 minutes; a video that never states one is not
  coded, it is held as a reserve.
- **Numbers** (*new*):
  - No number or filter is invented, and no bar-count window is made up: where a video gives no bound, the code uses
    a structural one (the setup's invalidation, the session's end or the gold day's end).
  - Pip and point sizes, and amounts quoted for another market, are never converted into gold prices. A stop given
    only in pips holds the video as a reserve; a "just beyond" buffer given in pips or in another market's amount is
    one price tick ($0.01).
  - Ratios of stated numbers are fine (a target at 2 times the stated stop). Dollar amounts stated for gold are used
    as stated.
  - An indicator named without settings takes TradingView's defaults, with an A rule: MACD 12/26/9, ATR 14 (Wilder),
    CCI 20, Supertrend (10, 3), Parabolic SAR 0.02/0.02/0.2, Stochastic RSI 14/14/3/3.
- **Sessions** (*new*): a session named without clock times uses the backtest's buckets, in New York time: Asia
  17:00-03:00, London 03:00-08:00, New York 08:00-17:00. Clock times a video states are kept on the clock it names
  (`_ny`, `_ist` or `_utc` in the params).
- **Markets:** a video demonstrated on another market counts when its rules are market-agnostic and the gold search
  found it; its reading says so in `why`.

## Engine and desk conventions

- The code runs in the 11-channel study's engine (`yc_run`, `yc_strategies`), the same one the paper desk runs.
- **Bars:** signals come from completed bars only; an order fills on the next minute; higher-timeframe bars are used
  only once they are complete; a swing pivot of n bars is used only n bars after it.
- **Positions:**
  - one position per book;
  - a partial exit is booked as half the position, whatever fraction the video says (A rule where it differs), and
    the rest's stop moves to the entry;
  - every book is flat by 16:55 New York (the gold day ends at 17:00), so a method that holds longer ends at that flat
    (an A rule says so where the video holds a trade longer).
- **Stops and sizing** (*new*): a stop placed from the fill uses `stop_dist`; a stop that only acts on a candle close
  (`close_stop`) is sized and measured in R on the distance to that level (`risk_unit`), with a far guard stop
  (2% of price) resting in case a minute gaps through.
- **Desk:** the paper desk books gold on Delta Exchange's XAUTUSD perpetual 1-minute candles, net of Delta's fee, the
  spread and slippage. Source `youtube_gold_100`, one Rs 10 lakh account per strategy, flat at the start, entering
  only on bars after the start.
- **Switches:** the master switch and each strategy's switch (premium_meta `yg100_controls`, route
  `/api/premium-paper/version2/controls/yg100`) stop new entries only. Open trades keep their stops, targets and the
  16:55 exit.

## Backtest

- **Data:** spot XAUUSD 1-minute mid prices, the YouTube 50's loader (`g50_data.py`, Dukascopy's feed via the local
  HistData cache).
  - Trades count from 18 October 2021; the year before only warms the indicators up.
  - February to July 2023 is excluded, because the cache kept only about half of those minutes.
- **Costs:** the paper desk's own Delta charges per fill: half-spread $0.02 plus $0.10 slippage, plus 0.0118% of
  price a side.
- **Sizing:** Rs 10 lakh, 1% of the account at risk a trade, a position never worth more than 20 times the account;
  profits and losses compound.
- **Nothing is fitted.** The videos' numbers are used as stated, so there is no optimised version. The out-of-sample
  evidence is instead:
  - the split at each video's upload date: trades after it are ones no creator could have seen;
  - the year-by-year results.
- **Regimes and sessions:** results are split by gold's 60-day trend, by volatility, by entry session and by side.
- **Ranking:** the t-statistic of the net result per trade in R, with at least 100 trades. A rank orders; it does not
  approve. Rank 1 can still lose money.

## Known limitations

- **Venue:** the backtest is spot XAUUSD, while the desk trades Delta's XAUTUSD perpetual. No funding is charged in
  either.
- **Captions:** auto-captions garble words. Where a number is read through such a garble, an A rule says so.
- **Sizing:** one risk rule (1% of the account a trade) replaces each creator's own sizing advice.
- **Discretion:** many videos teach a discretionary read, such as hand-drawn levels, "strong" candles or a
  higher-timeframe bias. The A rules make those mechanical, so a strategy here is the most neutral mechanical reading
  of the video, not the creator's own judgement.
- **Costs:** 1-minute scalps pay costs close to their risk, so costs dominate their results.
- **Thin data:** the February to July 2023 gap shortens 2023 in every year table.
- **Run time:** YP-07's supply and demand zones take about 16 minutes for the five-year backtest (every other
  strategy takes seconds); its results are complete.

## Deploy

- **Backend route:** `premium_paper.py`'s V2_CONTROLS kind `yg100` (commit 47653ffc), deployed with one checked
  backend restart.
- **Desk:** the paper desk lines (YG100 in catalog, cycle, settings, segments and research) are added by an anchored
  patch. The research package is copied into the Premium paper container; the box tree is not touched.
- **Frontend:** `Gold100.tsx` + `gold100Data.ts`, registered as the "YouTube 100 Strategies" tab of Gold Trading. The
  data uses the YouTube 50's types, so one view shows both.
