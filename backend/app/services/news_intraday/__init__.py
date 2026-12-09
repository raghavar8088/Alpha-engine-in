"""News-Based Intraday Trading - a PAPER-ONLY module (Main Control key "news_intraday").

Exchange announcements (NSE) are collected, de-duplicated, classified by deterministic rules and
scored; a stock with qualifying news is then watched on its 5-minute chart, and one of eight
strategies (NEWS-01 .. NEWS-08) may open a paper position only when the news AND the chart's
confirmation agree and every risk check passes. Each strategy trades its own Rs 10 lakh paper
account in this module's own database.

Nothing in this package places, modifies or cancels a broker order: market data and the margin
calculator are read; every fill is simulated (execution.py). See engine.py for the schedule.
"""
