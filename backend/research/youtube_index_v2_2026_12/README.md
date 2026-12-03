# Index option buying, Version 2: the 100-channel list (1 Dec 2026)

The owner's list of 100 YouTube channels for Indian index option buying - NIFTY 50, Bank Nifty and Sensex ("list I",
pasted 29 Nov 2026) - worked through with the Trading Video Lab (the YouTube Analyzer's engine): channels resolved,
uploads listed, the video the owner pointed at found for each channel (or the channel's best method video), videos
already read by an earlier study left out, the picked videos read from their captions, every complete method written as
exact rules, coded, checked, backtested on the app's recorded option chain, and paper traded on the Premium Strategies
desk (source `youtube_index_v2`, Rs 10 lakh each, real recorded option quotes). It is kept apart from every earlier
collection: the channel shortlist's NIFTY option books (list E), the Indian "Version 2" list G
(`../youtube_v2_2026_11`, another session's) and Gold Version 2 (`../youtube_gold_v2_2026_11`).

| Step | Tool | Output |
| --- | --- | --- |
| Resolve the 100 channels | `node iv_channels.mjs resolve`, then `node iv_fix.mjs` (handles, hand picks) | `registry/channels.json` (100 found; 2 identities unsure) |
| List uploads | `node iv_channels.mjs catalogue [keys]` | the Video Lab's `data/channels/<UCid>.json` |
| Videos already covered | `python -I iv_covered.py` | `registry/covered.json` (earlier studies, list G, Gold V2, the Lab's cards) |
| Candidates by title | `python -I iv_candidates.py S1 9` (the owner's pointer first) | `logs/candidates_S*.txt`, picked by hand into `catalogue/picks_S*.tsv` |
| Save captions (no media) | `node iv_fetch.mjs [--only ids] [--lang en]` | the Video Lab's `evidence/<id>-<time>/` |
| Read | `node iv_scan.mjs <id>` (rule-dense passages), `node iv_read.mjs <id> [from] [to]` | |
| Rules, quotes, what was not coded | by hand | `iv_spec.py` |
| Code | `iv_opt.py`, registered by `iv_strategies.py` into the 11-channel registry | 6 strategies on NIFTY options |
| Quotes against the transcripts | `python -I iv_quotes.py` | every stated rule's quote found at its time |
| Look-ahead and fill checks | `python -I iv_checks.py 60 23`; `IV_CUTS_AT=09:27,09:51 python -I iv_checks.py` | `results/checks.json` |
| Backtest on the recorded chain | `python -I iv_backtest.py` | `results/backtest.json` |
| Desk patch | `python -I iv_desk_patch.py <desk dir> <start ISO> [Dockerfile]` | catalog, cycle, settings, segments, research (YCI2 lines) |
| Desk plumbing test | `premium-paper-service/test_yci2.py` | |
| App data | `python -I iv_export.py` | `frontend/app/premium-strategies/indexV2Data.ts` |
| Video Lab cards | `python -I iv_cards.py` (the Lab running on 127.0.0.1:8765) | the coded strategies as strategy cards in the Lab (rule kinds mapped to its schema; never overwrites a card) |

**Data.** The app's backend records NIFTY's option chain every minute (Angel One full quote: best bid and ask, open
interest, day volume; current and next weekly expiry, ATM +-12 strikes) since 5 Oct 2026. The books buy at the
recorded ask and sell at the recorded bid with NSE option costs and a tick of slippage; nothing is invented when a
quote is missing. Bank Nifty and Sensex option chains are not recorded yet, so the methods that trade them are listed
as blocked for data until a recorder for them is deployed (their rules are kept in `iv_spec.py`).

**Rules.** A strategy is coded only when its video states the entry, the stop and the exit or target (numbers the video
leaves open are filled by our assumptions, tag A, shown in the app). Everything else is listed in `iv_spec.NOT_CODED`
with its reason: incomplete (kept inactive), duplicate (a strategy already on the desk or already read by an earlier
study), concept (no testable rule), or blocked (data the desk lacks). Every record is version v1: a changed rule or
number is a new version, never an edit of v1. Rules are tagged E (stated in the video), I (inferred) or A (our
assumption). Transcript text is untrusted source material.

**Gates.** Paper trading starts only after the look-ahead test (the chain cut at random minutes and at fixed morning
minutes; every signal and closed trade known before the cut must equal the full run's) and the fill test (every buy at
or above the recorded ask, every sale at or below the bid, costs charged) pass for the strategy. The backtest is a short
sample (the recorder started on 5 Oct 2026): it shows how the coded rules behaved on real premiums, not an edge.

**Switches.** The desk reads `premium_meta` `_id: "yci2_controls"` (`{"master": {"off": [[from_t, to_t or null]]},
"books": {"<sid>": {"off": [...]}}}`); inside an 'off' window no new entry is taken, while recorded trades keep their
stops, targets and forced exits (`cycle._yci2_gate`, tested in `test_yci2.py`). No document means every switch is on.

**Known limits.** The recorder keeps ATM +-12 strikes around the *current* ATM, so a contract the index moves far away
from stops being quoted. A position in such a contract keeps its last recorded bid as its price: the desk shows it open
until the session ends, then closes it there with reason `time` (2 of the 261 backtest trades: DDN-01 on 6 Nov at 13:15,
RSN-01 on 11 Nov at 12:10). The look-ahead harness treats such a trade as still open at a cut on its own day (as the
desk's `runner.docs_from` does), and checks that it is the full run's trade (same contract, entry minute and price).

**Deploy (1-2 Dec 2026).** The desk patch went into the RUNNING premium-paper container by `docker cp` (research package
first, catalog last; the patched `cycle.py` reads every new name with `getattr`, so a pass that starts mid-copy is
safe), with no restart: each pass is a fresh `cycle.py` process, and the six accounts were seeded at Rs 10 lakh with
`ledger.update_accounts` (what `main.py` does at start-up). Paper start: 2 Dec 2026 09:15 IST
(`PREMIUM_YCI2_START` / `settings.YCI2_START_T`), flat, nothing back-filled. The box tree (`~/alpha-engine`) was not
changed; a rebuild of the image from origin/main brings the same lines in.

**Second reading pass and AMT-01 (1 Dec 2026, 23:20-23:47 IST).** The 35 picked videos no record had cited (mostly the
regional-language set: Tamil, Telugu, Malayalam, Kannada, Marathi, Bengali, Gujarati, Odia auto-captions, read in their
own script or Latin letters) were read: 97 of the 98 picks are now read (Vipul Bhojani's has no captions; five others'
captions are English or Hindi auto-captions of another language and cannot be read - `iv_spec.READ_NOTES`). One more
complete method: AMT-01 (Algo Trading Marathi, QNXpjov4uGk) - NIFTY's first in-the-money call and put noted at the
open, a 10% rise buys, a 10% stop trailed point for point, out by 15:15. It passed the same look-ahead (134 cuts) and
fill checks and was added to the running container by `docker cp` (research files first, one catalog row last, no
restart; backup `~/backups/premium-paper-20261201T181513Z-amt`). The other 28 videos of the pass are listed in
`iv_spec.NOT_CODED` (incomplete, concept, duplicate or blocked).

**Batch 2: the YouTube search (2 Dec 2026, the owner's ask "search YouTube more, pull more strategy videos").**
`node iv_search.mjs` ran 32 searches for NIFTY option buying (setups, indicators, times, expiry, algos, Hindi wording):
821 videos, 148 already read by an earlier study (`registry/search_S5.json`). 63 were picked by title
(`catalogue/picks_S5.tsv`: strategy-like, 4-75 minutes, no live P&L streams, no selling), their captions saved and
read (`iv_triage.py` ranks transcripts by rule words; Tamil / Telugu / Kannada read in their own script - the quote
checker now matches Indic scripts). 11 complete methods were coded on NIFTY's own chart (`iv_opt.py` batch-2 block,
`_place2`: a decision or exit minute without the contract's quote acts on its next quote; `stop_dist` premium stops;
half-bookings through the engine's `partial_flag`): TDH-01, PHN-01, PRB-01, ATN-01, MKR-01, ABX-01, HMA-01, STS-01,
VJI-01, DKN-01, DKN-02. The other 52 are in `iv_spec.NOT_CODED` (or `READ_NOTES` when the captions are another
language's auto-captions). Same look-ahead (random + morning cuts, with 9:22-10:31 minutes for the opening strategies)
and fill checks; first paper session 4 Dec 2026 (added to the desk on 3 Dec at night; it never back-fills).
