"""Strategy Data Export (7 Dec 2026): every strategy leaderboard's full record, downloaded for Excel.

Read-only. A request names a SOURCE (the same board the leaderboard reads) and what to put in the file; a worker
PROCESS (never the web process: it holds the real-money desks' loops) reads the trades straight from the database,
computes every metric from them and writes an .xlsx, CSV (zipped when there is more than one table) or JSON file.

  spec.py     the request: report, format, strategies, date range, filters - validated; the file name
  sources.py  where trades come from, one adapter a family of leaderboards:
                rank     the 24 Rank-board tables (strategy_days / strategy_rank_desks: the same collections,
                         closed-trade filters, P&L field and day rule as the Rank and the Daily performance columns)
                premium  the Premium Strategies paper accounts (premium_accounts / premium_trades)
                delta    the Delta Exchange real-money desks (premium_live's trade records)
  metrics.py  every number in the report, from the trades alone (no number is invented: what the records do not hold is
              N/A, with the reason in the Data Definitions sheet)
  sheets.py   the worksheets of each report, as tables
  writers.py  xlsx (xlsxwriter, streamed), csv, json; formula-injection safe
  jobs.py     the export jobs: files on disk with their history, progress, cancel, retention clean-up
  worker.py   the process that builds one export

Nothing here writes to a trading collection, sends an order or changes a desk.
"""
