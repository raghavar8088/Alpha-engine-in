# World Market Info: implementation plan (Phase 1, 28 Nov 2026)

Location in the app: **Delta Exchange Live Trading → World Market Info**. The initial asset is Bitcoin (BTC).
This module does research only. It cannot place, change or cancel orders, and it reads no trading credentials.

## What the inspection found

These were checked on 28 Nov 2026 against the running box and origin/main; the docs were not taken on trust.

| Area | Finding | Use here |
|---|---|---|
| Delta module | `frontend/app/delta-live/page.tsx` holds the desks. The sidebar has a `child: true` pattern (used by Premium Intraday Strategies). | A child route `/delta-live/world-market-info` and a sidebar child entry under Delta Exchange Live Trading. |
| Delta market data | `backend/app/services/crypto_trading/delta.py` is a paced, retrying public REST client: products, tickers, candles, `FUNDING:`/`MARK:` series. | Reused as is. |
| Delta BTCUSD facts (read 28 Nov 2026 from `/v2/products/BTCUSD`) | Product id 27, launched 2023-12-18. 0.001 BTC per contract, tick 0.5. Maker 0.02%, taker 0.05% (GST on top in India). Funding by mark price, every 28,800 s (8 h), clamp 0.05%, price band 5%. | Stored as dated instrument versions and refreshed by a job. Never hard-coded. |
| Delta history depth | Public BTCUSD candles start about 2024-01-10 (probe of `1d` windows from 2019). | The datasets show their actual start. No older history is claimed for Delta. |
| Other BTC data | Binance BTCUSDT 1m 2017-2026 and USDT-M 1m 2021-2026 exist only on the owner's PC (antigravity research caches). | Not ingested. Listed as separate, other-venue datasets so venues are never mixed. |
| Database | The box's second MongoDB (`FACTORY_MONGO_URL`, the compose `mongodb` service) holds the module databases. `MONGO_URL` is the production Atlas. | New database `alpha_engine_world_market` on `FACTORY_MONGO_URL`. Atlas is never used. |
| AI provider | `ai-service` AnthropicProvider is configured on the box (`/api/ai/status` live). The AI Final Gate shows the pattern of per-module daily caps and a price table. | Optional answer writing in Ask, behind the write key and a daily USD cap. Default answers are extractive (no AI). |
| Search | The Research Library (`RESEARCH_LIBRARY_AI.md`, local and uncommitted) is lexical. The vector service uses a placeholder hash embedder (README), so it is not semantic. | MongoDB text indexes, labelled lexical everywhere. No claim of semantic search. |
| YouTube | The Trading Video Lab runs only on the owner's PC (127.0.0.1:8765, yt-dlp captions). Its in-progress jobs are in memory; saved evidence persists. The box has no yt-dlp and no YouTube API key. The official captions API serves only the owner's own videos. | The box fetches metadata (oEmbed). Transcripts come from user-supplied text or a PC-side bundle exported from the Lab's saved evidence. Metadata-only access is labelled as such. |
| Box resources | 1.9 GB RAM (~530 MB available), disk 90% (6.1 GB free). The backend container is capped at 800 MiB and runs the live desks. | Jobs run in a separate worker container with its own memory and CPU caps, bounded queues and retention tiers. Media is never stored on the box. |
| Access | The app has no login, and the API is reachable through the Vercel proxy (memory note: public API exposure). | Every write (imports, job control, the collection toggle, AI answers) needs a write key. The key is stored hashed in the module's settings. Reads stay open, like the rest of the app. |

## Architecture

- `backend/app/services/world_market/`: config, store (Motor/PyMongo), schema validation, the seed importer, URL guard
  (SSRF), job queue, collectors (Delta), analyses, search, ask, export, and the worker entry point.
- `backend/app/api/routes/world_market.py`: read endpoints plus guarded write endpoints. Write endpoints only record
  intents (jobs) and settings; the worker does all fetching.
- Worker container `alpha-engine-wmi-worker`: the backend image with this package mounted read-only and no trading
  secrets. It runs `python -m app.services.world_market.worker` with memory and CPU caps.
- `backend/research/world_market_info/`: the seed knowledge base (versioned JSON) and the researcher tools (Video Lab
  bundle export). The seed is in git, so it is also the durable backup of the curated research.
- `frontend/app/world-market-info/`: the page and its tabs (Overview through Jobs and Settings). It is a child of
  Delta Exchange Live Trading in the sidebar, but its route is NOT under `/delta-live`: the page header shows the
  ON/OFF switch of whichever module owns the path's prefix, and `/delta-live` is the real-money desk.
- `deploy/deploy_wmi.sh`: the box-side deploy (worker container; the API by docker cp + one guarded backend restart in
  the weekday 00:10-08:30 IST window, with an import check, health checks, rollback and a read of the desks).

## Build sequence and status (29 Nov 2026)

| Phase | Content | Status |
|---|---|---|
| 1 | Inspection and this plan | done |
| 2 | Schemas, source registry, knowledge library seeded with verified research, navigation | done: 49 sources, 40 videos, 99 claims, 36 articles (66 of 69 taxonomy topics; 3 gaps listed), 16 techniques, 20 cards, 9 cases, 26 events |
| 3 | Durable jobs, web and YouTube ingestion, evidence extraction, dedup, review | done (server: metadata, pages, PDFs if pypdf exists, user transcripts; caption download stays on the PC) |
| 4 | Delta market data, quality monitoring, behaviour analyses, case studies | done: 6 series, quality incl. the liquidity start (23 Mar 2024), 11 analyses, 9 cases |
| 5 | Strategy cards, search and Ask, exports, backtest interface (read-only hand-off) | done: cards with labelled rules, lexical search, extractive Ask (+ optional AI wording), JSON/Markdown exports; no card is evaluated |
| 6 | Tests, regression checks, documentation, coverage report | done: `backend/tests/world_market/verify_world_market.py` (109 checks); `kb_build.py` prints coverage and checks every quote |

## Verification of the curated research (28 Nov 2026)

- Every quote from a video (206) was checked word for word against the saved transcript at its timestamp, and every
  timestamp moved to the caption line where the quote starts; every cited moment is a stored segment.
- Web quotes were re-read on the pages. Pages that refused the automated reader keep only search-result wording and
  are marked needs-check. Corrections found: a news page did not contain the figures a search result attributed to it
  (replaced by the page's own figures and by Delta's measured bars); a USDC low came from the Federal Reserve's note,
  not the issuer's page; an all-time-high quote was replaced by the published sentence.
- Delta's own data showed its BTCUSD book was nearly empty until March 2024 (single-price bars, near-zero volume), so
  analyses start at a documented liquidity start, and early-2024 cases use the mark price.
