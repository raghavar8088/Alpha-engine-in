# Gold scalping list (December 2026)

On 10 Dec 2026 the owner gave a list of 100 gold scalping videos (65 channels; titles, channels and lengths, no
links) and asked for them to be read in sets of ten channels: extract each complete method exactly, code it, test it,
and paper trade it on its own Rs 10 lakh account in the gold module's Version 2 tab, with its own switch and a master
switch. Set 1 is deployed before set 2 is read. On 13 Dec 2026 the owner asked for more ("I want more gold scalping
strategies, search in the youtube, get videos, analyse videos, extract"): set 8 comes from the study's own YouTube
search, not from the list, and follows the same rules.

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
  rows 16-35 plus rows 49-52 and 69, so 25 videos from the next 10 channels). Sets 3-7 hold the other 56 rows from
  45 channels and were done together on the owner's "now complete all the sets now only" (11 Dec 2026): set 3 rows
  36-45, 53-57 and 59-63; set 4 rows 64-68 and 70-74; set 5 rows 75-84; set 6 rows 85-95; set 7 rows 96-100.
- From set 3 on, an agent matched each row to its video from the search hits and the channel's uploads
  (`catalogue/match_set<N>.json`: the video, its confidence and why). A row with no matching video (set 3: row 55,
  Forex Worker's Money Flow Index lesson) is listed with no video and the reason.
- A multi-hour live stream (set 7: rows 98 and 100, matched with low confidence) is judged from its first 30 minutes
  and every passage a search for rules finds; captions that cannot be quoted (Telugu script, or English
  auto-captions that catch a few words of Telugu speech) make a video `blocked`.
- A row the list gave without a link and with two matching videos (set 2: rows 24 and 69) has both read; the row
  names the one decided on and its note names the other.
- `catalogue/list.tsv` holds the owner's rows; `catalogue/set<N>.json` holds each row's outcome:
  - `coded`: this collection's book, `GS<row>-<n>`;
  - `on_desk`: an earlier collection already trades the same video, so the row is linked to that book, never booked
    twice;
  - `not_coded`: its verdict (incomplete, ambiguous, blocked or a reserve) and the reason.
- Each set trades from its own start (`catalogue/starts.json`, the desk's `settings.YGS_STARTS`), flat at the start.
- **Set 8 (13 Dec 2026) is a YouTube search, not the owner's list.** `gsc_search.mjs` ran 55 YouTube searches in two
  waves (`catalogue/search_w1.json`, `search_w2.json`: worded apart from the YouTube 50 / 100 studies' searches, plus
  newest-first ones) and kept 377 videos of 4-60 minutes that no study had picked or read (`registry/covered.json`,
  4,619 videos, rebuilt first). 30 of them, from 26 channels, were picked by hand and became rows 101-130 of
  `catalogue/list.tsv` (`catalogue/picks_set8.tsv`). `catalogue/set8.json` carries `"source": "search"`, so the
  app counts the owner's 100 rows apart from the search's.

## How a list row becomes a strategy

| Step | Script | Output |
|---|---|---|
| 1. Find each listed video on YouTube: title and channel search, confirmed by length and chapter times (set 8: search YouTube for new videos instead) | `gsc_find.mjs`, `gsc_meta.mjs` (set 8: `gsc_search.mjs`) | `catalogue/find_set<N>.json`, `catalogue/list.tsv` (set 8: `catalogue/search_w<N>.json`, `catalogue/picks_set8.tsv`) |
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

Sets 3-7 add:

- **Not backtested:** the owner's ask, as for set 2; the look-ahead and fill checks pass for GS93-1, GS95-1 and GS96-1.
- **TradingView community scripts:** nine complete methods (rows 36, 37, 39 and 40-45) run on community TradingView
  scripts (Twin Range Filter, UT Bot Alerts, HalfTrend and others; each row names them). Their published code could not
  be read in this session (TradingView refused an anonymous request for it, and fetching it another way was not
  permitted), so they are held, never approximated (`registry/not_coded.json`: "script source needed"); they can be
  coded once the source can be ported, as set 2 did for GS33-1, GS34-1 and GS35-1.
- **Pips and points:** row 73's stop is given only in pips, so it is a reserve. GS96-1's 100-point target is an MCX
  amount (rupees per 10 grams) and is never converted; the book uses the video's own alternative, a target equal to the
  stop (1:1). Row 54's ATR trailing stop has no length or multiplier, so it is a reserve too.
- **Filters judged by eye are left out:** GS93-1's profile-shape filter (even / P / b) and its "not too far past the
  other value-area edge" check, and GS96-1's big-candle and doji filters; each is an A rule. GS96-1 trades about 5
  times a day on the check window against the video's 3-4 signals for that reason.
- **Volume:** GS95-1's low-volume rule reads Delta's traded volume on the desk; the check data's hourly volume can
  only change at the hour, so the check-window count understates it.

Set 8 adds:

- **Not backtested:** the owner's standing ask; the look-ahead and fill checks pass for all twelve (GS101-1, GS103-1,
  GS104-1, GS105-1, GS108-1, GS112-1, GS117-1, GS119-1, GS120-1, GS121-1, GS125-1, GS127-1).
- **Pips:** rows 102 (a minimum stop of 15 pips) and 129 (a five-pip buffer under the swing low) are complete but give
  part of the stop only in forex pips, so they are reserves.
- **TradingView community scripts:** rows 106 (RSI Primed by ChartPrime) and 115 (Trend Alert) are complete but signal
  from community scripts whose code is not given: held as "script source needed", like rows 36-45.
- **Trade count:** the 1-minute methods, read literally, trade often on the check window: GS104-1 about 25 a day (its
  video's 'sideways around VWAP' and 'tangled EMAs' filters are judged by eye and are not coded) and GS108-1 about 19
  a day, each with at most one trade per EMA cross (an A rule); GS127-1 about 10 and GS103-1 about 9. No filter was
  added to slow them.
- **Generic videos:** rows 128 and 129 are general forex / stocks / crypto lessons the search found for gold; they are
  read like the others.
