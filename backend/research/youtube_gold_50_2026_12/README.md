# YouTube 50 gold strategies (December 2026)

The owner's brief (4 Dec 2026) asked for 50 gold (XAU/USD) strategies found on YouTube: 20 scalping, 15 intraday,
5 price action, 5 breakout and momentum, and 5 smart money concepts and ICT. Each strategy:

- is extracted exactly from its video;
- is paper traded on its own Rs 10 lakh account in Premium Strategies -> Gold Trading -> YouTube 50 Strategies, with
  its own switch and a master switch;
- is backtested over five years with the original rules;
- is ranked.

Paper only: nothing in this study can place a real order.

**Results:** `REPORT.md`, written by `g50_report.py` from the files below; nothing in it is typed by hand. Forward
(paper) results are on the app's tab.

## How a video becomes a strategy

| Step | Script | Output |
|---|---|---|
| 1. Search YouTube by category (titles only, yt-dlp) | `g50_search.mjs <cat\|all>` | `catalogue/search_<cat>.json` |
| 2. Skip videos earlier studies already read | `g50_covered.py` | `registry/covered.json` |
| 3. Rank titles that name a method; at most 2 a channel | `g50_rank.py`, `g50_pick.py` | `catalogue/picks_*.tsv` |
| 4. Save captions only (no media), one video at a time | `g50_fetch.mjs [--only ids]` | the Trading Video Lab's evidence folder |
| 5. Order reading by rule density (reading order only, never a verdict) | `g50_screen.mjs`, `g50_density.mjs`, `g50_triage.mjs` | `catalogue/screen.json`, `catalogue/density.json` |
| 6. Read each transcript in full and write its rules | reader agents (brief in this README) + `g50_read.mjs` | `read/<video>.json` |
| 7. Prove every quote is in the captions | `g50_quotes.py read <id>` / `g50_quotes.py` (all coded) | `0 problems` |
| 8. Code the rules | `g50_smc.py`, `g50_m01.py` ... (one module per coding batch) | `RECORDS` |
| 9. Register them with the channel engine | `g50_strategies.py` | `yc_strategies.STRATEGIES` |
| 10. Fire test (counts only, no P&L) | `g50_smoke.py SIDs 250` | trades a day, exit mix |
| 11. Look-ahead and fill checks | `g50_checks.py 12 120` | `results/checks.json` |
| 12. Five-year backtest, run once on the finished v1 rules | `g50_backtest.py` | `results/backtest.json`, `results/bt/<sid>.json` |
| 13. App data and report | `g50_export.py <paper start>`, `g50_report.py` | `frontend/app/premium-strategies/gold50Data.ts`, `REPORT.md` |

`g50_tally.py` counts the readings at any point.

### A reading (`read/<video>.json`)

- Holds the video's verdict: complete, incomplete, ambiguous, concept, blocked or not_applicable.
- Holds each strategy the video teaches, with its rules tagged **E** (stated) or **I** (inferred from the speaker's
  words). Every E/I rule carries a verbatim caption quote and its time in the video.
- Lists the gaps the video leaves open, the creator's claims (kept apart and never treated as results), and any
  similar existing book.
- Hindi captions are kept in their romanised form.

### A coded record (`g50_m*.py`)

- Codes the reading's E/I rules exactly, using the numbers the video states as its `params`.
- Every gap the code has to fill is an **A** rule (our assumption) in its `assume` list, with the reason. A rules were
  fixed before any backtest, and no coder saw P&L: the smoke test prints counts only.
- Every record is version **v1**. A changed rule or number would be a new version, never an edit.
- The app shows E, I and A rules separately.

## Selection policy

- **Categories:**
  - scalping: 1-5 minute entries;
  - intraday: 15 minute to 1 hour entries, or session trades;
  - price action, breakout and SMC: by method.
  - When the breakout and SMC quotas were full, a later smart-money or breakout method was counted by its entry
    timeframe (scalping or intraday). Its name says "smart-money method on N-minute entries".
  - A method whose trigger uses an indicator (e.g. a Bollinger W/M pattern) is not counted as price action, which
    means patterns, levels and trend lines without an indicator as the trigger.
- **Only codeable videos:** a video is coded only when it states an entry, a stop and an exit. What happens otherwise:
  - concept videos are not coded;
  - methods built on closed-source or paid indicators, order flow, or hand-drawn zones with no rule are blocked;
  - swing methods (4-hour or daily entries) are left out, because the desk is intraday.
- **Duplicates are excluded:**
  - (a) a method with the same rules as a book already on the desk, from any creator;
  - (b) the same creator using the same entry trigger on the same indicators.
  - The same creator with a different entry model is allowed, with a note.
  - Each record's `similarNote` says how it differs from the closest existing book.
- **Held back:** `registry/not_coded.json` says why each video read as complete was not coded: a duplicate, left
  out (swing, or not gold), or a reserve (no timeframe stated, an undefined indicator, hand-drawn lines, or read after
  its category's places were full). The tab and REPORT.md show that reason first.
- **Option rule:**
  - When a video states several options with no default, the code takes the option its worked examples use, otherwise
    the first stated, and an A rule says so.
  - The earlier Gold Version 2 study instead left such videos inactive. Here they are coded, and the choice is visible
    on each strategy.
- **Timeframe:**
  - A video that says "any timeframe" may be coded on 15 minutes.
  - A video that never states one is not coded; it is held as a reserve.
- **Markets:** a video demonstrated on another market (stocks, NIFTY, Sensex, NQ) counts when its rules are
  market-agnostic and the gold search found it. Its reading says so in `why`. Time windows a video states for another
  market are kept as the same clock window on gold, with an A rule.

## Engine and desk conventions

- The code runs in the 11-channel study's engine (`yc_run`, `yc_strategies`), the same one the paper desk runs.
- **Bars:** signals come from completed bars only; an order fills on the next minute; higher-timeframe bars are used
  only once they are complete; a swing pivot of n bars is used only n bars after it.
- **Positions:**
  - one position per book;
  - a partial exit is booked as half the position, whatever fraction the video says (A rule where it differs);
  - every book is flat by 16:55 New York, so a 1-hour method that holds longer (XP-05's 50 candles) ends at that
    flat.
- **Desk:** the paper desk books gold on Delta Exchange's XAUTUSD perpetual 1-minute candles, net of Delta's fee, the
  spread and slippage. Source `youtube_gold_50`, one Rs 10 lakh account per strategy, flat at the start, entering only on
  bars after the start.
- **Switches:** the master switch and each strategy's switch (premium_meta `yg50_controls`, route
  `/api/premium-paper/version2/controls/yg50`) stop new entries only. Open trades keep their stops, targets and the
  16:55 exit.

## Backtest

- **Data:** spot XAUUSD 1-minute mid prices (`g50_data.py`, Dukascopy's feed via the local HistData cache).
  - Trades count from 18 October 2021; the year before only warms the indicators up.
  - February to July 2023 is excluded, because the cache kept only about half of those minutes. Dukascopy's own
    candles for that span were too throttled to fetch.
- **Costs:** the paper desk's own Delta charges per fill: half-spread $0.02 plus $0.10 slippage, plus 0.0118% of
  price a side.
- **Sizing:** Rs 10 lakh, 1% of the account at risk a trade, a position never worth more than 20 times the account.
- **Nothing is fitted.** The videos' numbers are used as stated. A walk-forward optimisation has nothing to optimise,
  so the out-of-sample evidence is instead:
  - the split at each video's upload date: trades after it are ones no creator could have seen;
  - the year-by-year results.
- **Regimes and sessions:** results are split by gold's 60-day trend, by volatility, by entry session and by side.
- **Ranking:** the t-statistic of the net result per trade in R, with at least 100 trades. A rank orders; it does not
  approve. Rank 1 can still lose money.

## Known limitations

- **Venue:** the backtest is spot XAUUSD, while the desk trades Delta's XAUTUSD perpetual. No funding is charged in
  either.
- **Captions:** auto-captions garble words (e.g. "280R" for "2 ATR"). Where a number is read through such a garble, an
  A rule says so.
- **Sizing:** one risk rule (1% of the account a trade) replaces each creator's own sizing advice.
- **Discretion:** many videos teach a discretionary read, such as hand-drawn levels, "strong" candles or a
  higher-timeframe bias. The A rules make those mechanical, so a strategy here is the most neutral mechanical reading
  of the video, not the creator's own judgement.
- **Costs:** 1-minute scalps pay costs close to their risk, so costs dominate their results.
- **Thin data:** the February to July 2023 gap shortens 2023 in every year table.

## Deploy

- **Backend route:** `premium_paper.py`'s V2_CONTROLS kind `yg50` (commit fdd5ee51), deployed 5 Dec 2026 04:24 IST
  with one checked backend restart.
- **Desk:** the paper desk lines (YG50 in catalog, cycle, settings, segments and research) are added by an anchored
  patch. The research package is copied into the Premium paper container; the box tree is not touched.
- **Frontend:** `Gold50.tsx` + `gold50Data.ts`, registered as the "YouTube 50 Strategies" tab of Gold Trading.
