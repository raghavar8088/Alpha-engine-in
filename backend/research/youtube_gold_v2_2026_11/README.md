# Gold Version 2: the 100-channel gold list (29 Nov - 1 Dec 2026)

The owner's list of 100 YouTube channels for gold research ("list H"), worked through with the Trading Video Lab (the
YouTube Analyzer's engine): channels resolved, uploads listed, videos already read by an earlier study left out, the
picked videos read from their captions, every complete method written as exact rules, and each coded strategy paper
trading its own Rs 10 lakh account on the Premium Strategies desk (source `youtube_gold_v2`, Delta Exchange XAUTUSD
candles, from 1 Dec 2026 04:00 UTC = 09:30 IST, flat at the start). None is backtested: the owner asked for no
backtests. It is kept apart from every earlier collection (the 21-40 gold study `youtube_gold` is untouched) and from
the Indian-market "Version 2" list built in `../youtube_v2_2026_11` by another session.

| Step | Tool | Output |
| --- | --- | --- |
| Resolve the 100 channels | `node gv_channels.mjs resolve`, then `node gv_fix.mjs` (regional picks, handles) | `registry/channels.json` (98 found) |
| List uploads | `node gv_channels.mjs catalogue [keys]` | the Video Lab's `data/channels/<UCid>.json` |
| Videos already covered | `python -I gv_covered.py` | `registry/covered.json` (earlier studies + the other Version 2 list) |
| Candidates by title | `python -I gv_candidates.py S1 12` | `catalogue/picks_*.tsv` (picked by hand, 65) |
| Save captions (no media) | `node gv_fetch.mjs` (`--status`) | the Video Lab's `evidence/<id>-<time>/` |
| Read | `node gv_read.mjs <id> [--rules]` | |
| Rules, quotes, what was not coded | by hand | `gv_spec.py` |
| Code | `gv_gold.py`, registered by `gv_strategies.py` into the 11-channel registry | 18 + 25 (batch 2) strategies |
| Quotes against the transcripts | `python -I gv_quotes.py` | 318 quotes (both batches), 0 problems |
| Look-ahead and fill checks | `python -I gv_checks.py 12 120` | `results/checks.json` (43 of 43 pass) |
| App data | `python -I gv_export.py <start>` | `frontend/app/premium-strategies/goldV2Data.ts`, `analyses/gold_version2.md` |
| Desk plumbing test | `premium-paper-service/test_ycg2.py` | |

A strategy is coded only when its video states the entry, the stop and the exit or target; numbers the video leaves
open are filled by our assumptions (tag A, shown in the app). Everything else is listed in `gv_spec.NOT_CODED` with its
reason: incomplete (kept inactive), duplicate (a strategy already on the desk), concept, or blocked (data the desk lacks).
Every record is version v1: a changed rule or number is a new version, never an edit of v1. Rules are tagged E (stated
in the video), I (inferred) or A (our assumption). Transcript text is untrusted source material.

## Batch 2: YouTube searches (2-3 Dec 2026)

The owner asked for more strategies from YouTube searches. `node gv_search.mjs 30 [2]` ran 53 searches for gold intraday
methods (`catalogue/search_b2.json`, `search_b2w2.json`: 1,009 results); `python -I gv_rank_b2.py` ranked the titles
(videos any study had read left out, at most two per channel) and 69 were picked by hand (`catalogue/picks_B2a.tsv`,
`picks_B2b.tsv`), saved with `node gv_fetch.mjs --only <ids>` and screened with `node gv_triage.mjs <ids>` (does the
transcript state a stop and a target anywhere?) before being read in full. Spec block 4 of `gv_spec.py` holds the 25 coded
strategies (TSH-01 ... SKM-01, `gv_strategies.B2`) and the 45 methods not coded. A video that offers several exits with no
default (for example "the next resistance or 1:1.5 or 1:2") is ambiguous and kept inactive; "at least 2R" codes as 2R.
Batch 2 trades in the same source with its own start (`settings.YCG2B_START_T`, the ids in `catalog.YCG2B_IDS`, patched by
the deploy) and the same switches. The export takes both starts: `python -I gv_export.py <batch-1 start> <batch-2 start>`.

Switches: the desk reads `premium_meta` `_id: "ycg2_controls"` (`{"master": {"off": [[from_t, to_t or null]]},
"books": {"<sid>": {"off": [...]}}}`); inside an 'off' window no new entry is taken, while recorded trades keep their
stops, targets and forced exits (`cycle._ycg2_gate`, tested in `test_ycg2.py`). No document means every switch is on.
