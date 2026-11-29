"""Delta Exchange Live Trading -> World Market Info (2026-11-28): a research and knowledge platform about an asset
(Bitcoin first) - how it works, how its markets behave, how it is traded, and what the evidence says - with its
sources, claims, techniques, strategy research cards, market data and analyses kept durably and inspectably.

RESEARCH ONLY. Nothing in this package places, changes or cancels an order, reads a trading credential, or imports
a trading desk; the tests check the imports. The worker that fetches sources runs in its own container with no
secrets, and the API's writes only record jobs and settings behind the module's write key.

  config.py      every choice in one place: database, assets, enums, limits, schedules, retention, budgets
  store.py       the collections and their indexes (MongoDB on FACTORY_MONGO_URL, never the production Atlas)
  schema.py      validation of every stored item and the content hash that dedups them
  seed.py        the curated knowledge base (backend/research/world_market_info/kb) imported idempotently
  access.py      the write key: stored as a salted PBKDF2 hash, checked in constant time, rate-limited
  urlguard.py    the only way this module fetches a URL: https/http on 80/443, public addresses only, every
                 redirect re-checked, size and time capped (SSRF guard)
  jobs.py        the durable job queue: leases, restart recovery, retries, checkpoints, pause/resume/cancel
  collectors.py  Delta India market data: instrument metadata versions, candles, funding, mark, tickers
  ingest.py      sources: web pages, documents, YouTube metadata, user-supplied transcripts
  analyses.py    reproducible descriptive measurements of the stored market data
  search.py      lexical search (MongoDB text indexes) over everything stored
  ask.py         answers built only from stored evidence, with citations; optional AI wording, budgeted
  export.py      strategy research cards as JSON and Markdown with their provenance
  worker.py      the job runner (its own process / container)
  views.py       what the page reads
"""
