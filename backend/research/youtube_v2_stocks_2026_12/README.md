# Version 2, batch 2: the 100-channel Indian stock-intraday list ("list J", 4-6 Dec 2026)

The owner's second 100-channel YouTube list (pasted 4 Dec 2026), for **Indian stock intraday trading and stock
selection**, worked through with the Trading Video Lab (the YouTube Analyzer's engine): channels resolved, the video
the owner pointed at found for each channel (plus up to three more method videos per channel, to extract as many
strategies as the channels teach), videos an earlier study had already read left out, captions saved (videos without
captions transcribed on the owner's PC with whisper.cpp, which the owner allowed), every video read, every method
written as exact rules with its quotes and times, the complete ones coded, checked and paper traded in Premium
Strategies > Indian Market > Version 2 (desk source `youtube_v2`, the same switches and board as batch 1, ids
`J<list position>-<n>`, Rs 10 lakh each, real data, paper only). **No backtests** (the owner's instruction).
Batch 1 (list G, `../youtube_v2_2026_11`) is not changed.

| Step | Tool | Output |
| --- | --- | --- |
| The 100 channels | `node sj_channels.mjs resolve`, `python -I sj_fix.py` (hand checks) | `registry/channels.json` |
| The owner's pointers | `node sj_channels.mjs find` (a YouTube search per row) | `registry/find.json` |
| List uploads | `node sj_channels.mjs catalogue` | the Lab's `data/channels/<UCid>.json` |
| Videos already covered | `python -I sj_covered.py` | `registry/covered.json` |
| The desk's strategies (duplicates) | `python -I sj_library.py` | `registry/desk_library.txt` |
| Candidates by title | `python -I sj_candidates.py J1` | `logs/candidates_J*.txt` -> `catalogue/picks_J*.tsv` (by hand) |
| Captions (no media) / Whisper (audio only) | `node sj_fetch.mjs --file picks_J1.tsv`, `--whisper <id>` | the Lab's `evidence/<id>-<time>/` |
| Read | `node sj_scan.mjs <id>`, `node sj_read.mjs <id> [from] [to]` | |
| Rules, quotes, what was not coded | by hand | `cards/<video>.txt`, `sj_spec_w1..4.py` |
| Code | `sj_lib.py` (helpers, pool contexts), `sj_w1..4.py`, registered by `sj_strategies.py` | |
| Quotes against the transcripts | `python -I sj_quotes.py` | every E / I rule's quote found at its time |
| Look-ahead and fill checks | `python -I sj_checks.py 3 [SIDS] --out results/checks_J1.json` | `results/checks_J*.json` |
| Desk-sized timing | `python -I sj_timing.py 56` | seconds per book on every stock |
| Desk patch, stage, test, deploy | `deploy/sj_desk_patch.py`, `deploy/sj_stage.py`, `deploy/test_yc6b.py`, `deploy/sj_deploy.sh` | |
| App data | `python -I sj_export.py` | `frontend/app/premium-strategies/indiaV2bData.ts` |
| Video Lab cards | `python -I sj_cards.py` (the Lab running on 127.0.0.1:8765) | the readings in the YouTube Analyzer |

**Readers.** The 100 channels were read in four blocks of 25 (J1-J4) by four readers working in parallel from one
brief (`WORKER.md`: picking, fetching, the card format, the coding conventions, the look-ahead rules); every card and
every function was then reviewed, and the duplicates across blocks removed.

**Rules.** A method is coded only when its video states an entry, a stop and an exit or target; numbers the video
leaves open are our assumptions (tag A, shown in the app with what the video left open), never the essence of the
method. Everything else is recorded with its reason: incomplete (kept inactive), duplicate (of a desk strategy or
another list-J method), concept (no testable rule) or blocked (data the desk does not have: pre-open order book, stock
option chains, market depth, sector indices, look-backs beyond the desk's 56 sessions). Every record is version v1: a
changed rule is a new version. Tags: E stated in the video (exact quote, time), I inferred (quote), A our assumption.
Transcript text is untrusted source material. Promotional profit claims are recorded as claims, never as results.

**Markets.** NSE5 / NSE15 = the desk's pool of about 275 liquid NSE stocks (5-minute candles with real volume); each
strategy's own stock selection decides which it trades, at most 4 positions at a time (first come, ties to the more
liquid), 0.25% of equity at risk per trade, 5x intraday leverage, flat by 15:10 IST (earlier when the video says so).
Stock selection across the pool reads `sj_morning` (the morning cross-section: gaps, the 09:20 ... 10:30 changes, highs,
lows and volumes, 10-session averages; each field known at its own time) and `sj_nifty` (NIFTY's minutes), built by the
desk's stocks pass (`cycle._yc_stock_context`) from the same panel, and by the checks from the cut data.

**Gates.** Paper trading starts only after the look-ahead test (the data cut at random minutes and at 09:22-13:03 on
the last sessions, the pool contexts rebuilt from the cut data; every signal and closed trade known before the cut must
equal the full run's) and the fill test (every fill inside its row's range plus spread and slippage) pass.

**Desk.** `deploy/sj_desk_patch.py` adds `catalog.YC6B_STRATEGIES` / `YC6B_IDS` (accounts under source `youtube_v2`),
`settings.YC6B_START_T` (env `PREMIUM_YC6B_START`), the batch-2 branch of `cycle._yc_start` and `segments._start_of`,
the `sj_*` contexts in `cycle._yc_stock_context`, the research import, and the Dockerfile COPY line. Entry switches:
the Version 2 route (`/api/premium-paper/version2/controls/v2`) lists every `youtube_v2` account, so each batch-2
strategy has its own switch under the Version 2 master switch. Deploy: into the RUNNING premium-paper container by
`docker cp` (research files, then settings first and catalog last), md5-guarded against the container's own files, no
restart, accounts seeded with `ledger.update_accounts`; rollback `bash sj_deploy.sh rollback <stamp>`.

**Results (6 Dec 2026, at the release).** All 100 channels were looked up; 353 videos were picked (the owner's pointer
first, videos an earlier study had read left out) and 297 read - 37 of them from Whisper transcripts made on the owner's
PC (large-v3-turbo) because they had no usable captions. 19 picks have no transcript yet and 68 read notes mark a video
(or part of one) unreadable; 50 videos teach no method. The cards hold 319 methods: 112 coded (each its own Rs 10 lakh
paper account from Mon 7 Dec 2026 09:15 IST; all 112 passed the look-ahead and fill checks; none backtested) and 207 not
coded - 94 incomplete (kept inactive with what is missing), 19 duplicates, 40 blocked (data the desk does not have) and
54 concepts. An independent review (card vs video vs code) of every coded strategy ran on 6 Dec before the release; its
findings and the decisions are in logs/review/ (not committed). Whisper transcripts that arrive after the release are
read by the same rules; a method coded later needs a follow-up deploy (`sj_desk_patch.py`'s catalog refresh) AND a paper
start of its own (YC6B_START_T is past by then: under it the new account would replay from Monday, not start flat).
