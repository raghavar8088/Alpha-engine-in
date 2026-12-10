# Gold scalping list (December 2026)

On 10 Dec 2026 the owner gave a list of 100 gold scalping videos (65 channels; titles, channels and lengths, no
links) and asked for them to be read in sets of ten channels: extract each complete method exactly, code it, test it,
and paper trade it on its own Rs 10 lakh account in the gold module's Version 2 tab, with its own switch and a master
switch. Set 1 is deployed before set 2 is read.

For set 2 on, the owner asked to skip the backtest ("do not do the backtest, skip the backtesting", 10 Dec 2026):
the strategies are read, coded, checked for look-ahead and fills, and paper traded; the app shows them not ranked.

Paper only: nothing in this study can place a real order. Every earlier collection (the YouTube 50 and 100, Gold
Version 2, the channel studies) is left unchanged. This package only imports their shared helpers (`g50_common.py`,
the 11-channel engine) and the YouTube 100's export helpers.

**Results:** `REPORT.md` is written by `gsc_report.py` from the files below; nothing in it is typed by hand. Forward
(paper) results are on the app's tab: Gold Desk -> Version 2 -> Gold scalping list, also under Premium Strategies ->
Gold Trading.

## Sets

- A set is about ten channels, taken in the list's order. It includes every row of the list from those channels,
  wherever the row sits (set 1: rows 1-15 plus rows 46, 47, 48 and 58, so 19 videos from 10 channels; set 2:
  rows 16-35 plus rows 49-52 and 69, so 25 videos from the next 10 channels).
- A row the list gave without a link and with two matching videos (set 2: rows 24 and 69) has both read; the row
  names the one decided on and its note names the other.
- `catalogue/list.tsv` holds the owner's rows; `catalogue/set<N>.json` holds each row's outcome:
  - `coded`: this collection's book, `GS<row>-<n>`;
  - `on_desk`: an earlier collection already trades the same video, so the row is linked to that book, never booked
    twice;
  - `not_coded`: its verdict (incomplete, ambiguous, blocked or a reserve) and the reason.
- Each set trades from its own start (`catalogue/starts.json`, the desk's `settings.YGS_STARTS`), flat at the start.

## How a list row becomes a strategy

| Step | Script | Output |
|---|---|---|
| 1. Find each listed video on YouTube: title and channel search, confirmed by length and chapter times | `gsc_find.mjs`, `gsc_meta.mjs` | `catalogue/find_set<N>.json`, `catalogue/list.tsv` |
| 2. Mark videos an earlier study already read or booked | `gsc_covered.py` | `registry/covered.json`, `registry/gold_books.txt` |
| 3. Save captions (no media); a video with no captions is transcribed from its audio (Whisper) | `gsc_fetch.mjs` | the Trading Video Lab's evidence folder |
| 4. Video details from the Lab's saved manifests | `gsc_videos.py` | `catalogue/videos.json` |
| 5. Read each transcript in full and write its rules (an earlier study's reading of the same video is reused, with its `origin`) | reader agents (`READ_BRIEF.md`) | `read/<video>.json` |
| 6. Prove every quote is in the captions | `gsc_quotes.py read <id>` / `gsc_quotes.py` (all coded) | `0 problems` |
| 7. Decide each row: coded, already on the desk, or not coded | (by hand, from the readings) | `catalogue/set<N>.json`, `registry/not_coded.json` |
| 8. Code the rules | coder agents (`CODE_BRIEF.md`): `gsc_m01.py` ... | `RECORDS` |
| 9. Register them with the channel engine | `gsc_strategies.py` | `yc_strategies.STRATEGIES` |
| 10. Fire test (counts only, no P&L) | `gsc_smoke.py SIDs 250` | trades a day, exit mix |
| 11. Look-ahead and fill checks | `gsc_checks.py 12 120` | `results/checks.json` |
| 12. Five-year backtest, run once on the finished v1 rules (set 1 only: skipped from set 2 on, the owner's ask) | `gsc_backtest.py` | `results/backtest.json`, `results/bt/<sid>.json` |
| 13. App data and report | `gsc_export.py --start <set>=<ISO>`, `gsc_report.py` | `frontend/app/premium-strategies/goldScalpData.ts`, `REPORT.md` |
| 14. Desk lines for a set | `gsc_desk_patch.py <desk dir> <set> <start>` | catalog, cycle, settings, segments, research (+ the Dockerfile line, set 1) |

## Rules of the study

The YouTube 100's selection policy and engine conventions apply unchanged
(`../youtube_gold_100_2026_12/README.md`): E rules are stated, I rules inferred from the speaker's words, A rules
are our assumptions with their reasons, fixed before any backtest; no number, filter or bar-count window is
invented; pips are never converted into gold prices; an unnamed indicator setting takes TradingView's default; a
video that states no timeframe is held as a reserve; every book is flat by 16:55 New York; every rule set is v1 and
is never re-tuned. In addition:

- **Ids:** `GS<row>-<n>`, the owner's list row and the method's number in that video.
- **Two-part methods:** a method taught across two listed videos is one record. Its `video` is part 1, its `videos`
  both parts, and the app shows each rule with the part it comes from (set 1: GS01-1, rows 1 and 2).
- **Never booked twice:** a listed video that an earlier collection already trades keeps its own book; the row links
  to it.

## Desk

- Source `youtube_gold_scalp` on the Premium paper desk (`catalog.YGS`); one Rs 10 lakh account per strategy, flat at
  its set's start, entering only on bars after it, on Delta Exchange's XAUTUSD 1-minute candles with simulated orders
  and the desk's costs; entries are refused on stale bars (`cycle._fresh_only`).
- **Switches:** the master switch and each strategy's switch (premium_meta `ygs_controls`, route
  `/api/premium-paper/version2/controls/ygs`) stop new entries only. Open trades keep their stops, targets and the
  16:55 exit.
- **Deploy:** the desk lines are added by an anchored, all-or-nothing patch (`gsc_desk_patch.py`); the package is
  copied into the Premium paper container after a shadow test with every other study loaded. A later set only adds
  its rows and its start.

## Known limitations

The YouTube 100's apply (spot XAUUSD backtest against the XAUTUSD perpetual on the desk; garbled auto-captions; one
1% risk rule in place of each creator's sizing; discretionary reads made mechanical; costs close to a 1-minute
scalp's risk). Set 1 adds:

- **Volume:** GS01-1 (VSA) uses the candles' traded volume where the creator reads the broker's tick volume.
- **QQE MOD:** GS46-1 computes it as Mihkel00's TradingView script (Glaz's double-smoothed QQE); one published port
  smooths once, which changes the colours slightly.
- **Trade count:** GS07-1 trades far more often than its video's "a trade or so every hour", because the swept high
  is the previous candle's (the video's examples); no filter was added to slow it.

Set 2 adds:

- **Not backtested:** the owner's ask; the look-ahead and fill checks still pass for every strategy.
- **Public TradingView scripts:** GS33-1 (Hull Suite by InSilico, Step-MA Filtered Stochastic by loxx), GS34-1
  (MA Ribbon by JustUncleL, RSI Swing Indicator by MrDinasty) and GS35-1 (Follow Line by Dreadblitz) port the
  scripts' published open-source code; the videos name the scripts and their settings, not the formulas. The RSI
  Swing labels repaint on TradingView: the code uses only what the chart shows at each bar.
- **Trade count:** GS16-1 enters on every 1-minute touch of the EMA 14 while its trend conditions hold (about 38 a
  day on the check window): the video gives no session or cap, and none was added.
