# Crypto, Gold and Equity intraday: Backtested Results, their 10 optimized versions, and the paper trading of both

The owner's order of 27 Dec 2026: what Options & F&O has (`fno_versions/`), for three more tabs of Premium Strategies.

- `cgv_core.py` - a version's rules (which signals, at what price it enters, how it leaves) and the accounts' money rules. The two-year test and the paper
  trading run these same lines (with numba on the PC, without it on the server; `test_cgv.py` holds both forms to the same results).
- `book.json` - the 1,643 strategies with their money rules, and ten versions of each. Fixed on 27 Dec 2026, chosen on prices of 26 Dec 2024 - 30 Apr 2026
  only. Never changed, never re-tuned.
- `cgv_live.py` - the paper job: reads the desk's records (read only) and the recorded prices, writes small files the page reads. It cannot place an order.
- `cgv.sh`, `cgv.cron` - how the server starts it: every five minutes, in a small container of its own.

The page: `frontend/app/premium-strategies/BacktestBoard.tsx` with `btKits.ts`; the test's files are in `frontend/public/bt-crypto`, `bt-gold` and `bt-equity`.
None of these strategies or versions is proven.
