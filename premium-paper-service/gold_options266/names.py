"""The names of the twenty gold option buyers of round 266: (id, the study's name of the line, the entry rules inside). Read by the desk's catalog, so it
imports nothing. Made from rows.py by a script."""

ROWS = (
    ("GR266-01", "MX01-03", "4-day breakout + Wick zones 1h + Bollinger + RSI + 15-day breakout + Liquidity sweep"),
    ("GR266-02", "MX01-05", "Wick zones 1h + 4-day breakout + Bollinger + RSI + 15-day breakout + Liquidity sweep"),
    ("GR266-03", "MX20-05", "First-range break + Liquidity sweep + EMA 5/8/13 cross + 15-day breakout"),
    ("GR266-04", "MX20-06", "First-range break + Wick zones 1h + EMA 5/8/13 cross + 15-day breakout + Liquidity sweep"),
    ("GR266-05", "MX06-03", "Liquidity sweep + 15-day breakout + Wick zones 1h + First-range break + 4-day breakout"),
    ("GR266-06", "MX01-01", "Liquidity sweep + First-range break + 15-day breakout + Bollinger + RSI + 4-day breakout"),
    ("GR266-07", "MX07-03", "Liquidity sweep + Wick zones 1h + 15-day breakout + 4-day breakout"),
    ("GR266-08", "MX01-09", "4-day breakout + Liquidity sweep + Bollinger + RSI + Wick zones 1h + 15-day breakout"),
    ("GR266-09", "MX07-05", "Liquidity sweep + Wick zones 1h + EMA 5/8/13 cross + 4-day breakout"),
    ("GR266-10", "MX07-08", "Liquidity sweep + Wick zones 1h + 4-day breakout + 15-day breakout"),
    ("GR266-11", "MX01-02", "Bollinger + RSI + Liquidity sweep + 4-day breakout + Wick zones 1h + 15-day breakout"),
    ("GR266-12", "MX07-10", "4-day breakout + Liquidity sweep + Wick zones 1h + 15-day breakout"),
    ("GR266-13", "MX07-07", "Liquidity sweep + 4-day breakout + 15-day breakout + Wick zones 1h"),
    ("GR266-14", "MX01-10", "Liquidity sweep + Wick zones 1h + 15-day breakout + EMA 5/8/13 cross + 4-day breakout"),
    ("GR266-15", "MX01-06", "Liquidity sweep + Wick zones 1h + 15-day breakout + Bollinger + RSI + 4-day breakout"),
    ("GR266-16", "MX20-07", "EMA 5/8/13 cross + Liquidity sweep + First-range break + 15-day breakout"),
    ("GR266-17", "MX08-01", "4-day breakout + 15-day breakout + Liquidity sweep + Bollinger + RSI + EMA 5/8/13 cross"),
    ("GR266-18", "MX20-10", "Liquidity sweep + EMA 5/8/13 cross + 15-day breakout + First-range break"),
    ("GR266-19", "MX07-01", "EMA 5/8/13 cross + Liquidity sweep + 4-day breakout + Wick zones 1h"),
    ("GR266-20", "MX07-09", "4-day breakout + Wick zones 1h + 15-day breakout + Liquidity sweep"),
)
IDS = tuple(r[0] for r in ROWS)
