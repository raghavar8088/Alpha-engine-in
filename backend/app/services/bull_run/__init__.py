"""Fundamentally Strong Bull-Run Stocks: a submodule of Fundamental Rating (December 2026).

  tech.py     the price side: indicators, the trend template, bull-run stages (pure numpy)
  fund.py     the business side: features read from the cached screener.in page (pure)
  score.py    category scores, the combined score, rating, qualification, risks, forecasts (pure)
  store.py    10 years of daily NSE prices on the data volume, corporate actions, the matrix
  engine.py   the daily run, intraday prices, history, events, the background loop (database)
  query.py    the tabs, filters, sorting, the stock page and the exports (database)
  xlsx.py     a dependency-free Excel writer

tech, fund and score import nothing from the app, so backend/research/bull_run_2026_12 runs the
same rules on 15 years of NSE files that the module runs on today's.
"""
