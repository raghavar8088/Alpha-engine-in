"""BTC Strategy Lab & Paper Trading (World Market Info, Dec 2026).

Rule-based BTC strategies built from the module's research, forward-tested on Delta Exchange India's live public
market data with a Rs 10 lakh PAPER account. Nothing in this package can place a real order: it imports no broker,
order or credential code, and its engine runs in its own container with only the database URL in its environment.

    engine.py      the 24x7 loop (its own process/container): feeds, strategies, paper broker, risk, persistence
    feed.py        Delta India public websocket + REST, Yahoo (Nasdaq futures, USD/INR), CoinMetrics, mempool.space
    market.py      bars per timeframe, order book, trade flow, open interest, funding; market intelligence (regimes)
    strategies.py  the strategy catalogue (rules, research evidence, parameters, versions)
    broker.py      paper fills from the live book, fees + GST, funding, stops/targets/trailing/breakeven
    risk.py        the shared desk's risk rules
    stats.py       performance metrics from forward paper trades only
    research.py    research analysis, new-research watcher, candidate strategies, version proposals
    selftest.py    functional verification of every strategy before it trades
    views.py       read models for the API (/api/wmi/lab/...)
"""
