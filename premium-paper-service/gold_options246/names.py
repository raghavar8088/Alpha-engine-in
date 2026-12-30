"""The names of the twenty gold option buyers of round 246: (id, the study's name of the line, the entry rules inside). Read by the desk's catalog, so it
imports nothing. Made from rows.py by a script."""

ROWS = (
    ("GR246-01", "MX01-05", "Bollinger + RSI + Liquidity sweep + 4-day breakout + 15-day breakout + Wick zones 1h"),
    ("GR246-02", "MX07-10", "Wick zones 1h + 15-day breakout + Liquidity sweep + 4-day breakout"),
    ("GR246-03", "MX01-01", "Liquidity sweep + First-range break + 4-day breakout + 15-day breakout + Bollinger + RSI"),
    ("GR246-04", "MX07-08", "Liquidity sweep + Wick zones 1h + 4-day breakout + 15-day breakout"),
    ("GR246-05", "MX07-05", "Liquidity sweep + EMA 5/8/13 cross + 4-day breakout + Wick zones 1h"),
    ("GR246-06", "MX01-10", "EMA 5/8/13 cross + 15-day breakout + Wick zones 1h + 4-day breakout + Liquidity sweep"),
    ("GR246-07", "MX07-04", "Liquidity sweep + 4-day breakout + Wick zones 1h + 15-day breakout"),
    ("GR246-08", "MX20-10", "Liquidity sweep + EMA 5/8/13 cross + 15-day breakout + First-range break"),
    ("GR246-09", "MX07-03", "15-day breakout + Liquidity sweep + Wick zones 1h + 4-day breakout"),
    ("GR246-10", "MX07-07", "Wick zones 1h + EMA 5/8/13 cross + 4-day breakout + 15-day breakout + Liquidity sweep"),
    ("GR246-11", "MX01-08", "Liquidity sweep + 15-day breakout + Wick zones 1h + 4-day breakout + Bollinger + RSI"),
    ("GR246-12", "MX01-07", "Liquidity sweep + 4-day breakout + 15-day breakout + Wick zones 1h"),
    ("GR246-13", "MX06-03", "Wick zones 1h + First-range break + Liquidity sweep + 4-day breakout"),
    ("GR246-14", "MX08-05", "Wick zones 1h + 4-day breakout + Bollinger + RSI + 15-day breakout"),
    ("GR246-15", "MX20-06", "First-range break + 15-day breakout + Liquidity sweep + EMA 5/8/13 cross"),
    ("GR246-16", "MX08-06", "15-day breakout + Wick zones 1h + 4-day breakout + Bollinger + RSI"),
    ("GR246-17", "MX08-02", "Bollinger + RSI + Liquidity sweep + 4-day breakout + 15-day breakout"),
    ("GR246-18", "MX06-08", "First-range break + EMA 5/8/13 cross + Liquidity sweep + 4-day breakout + 15-day breakout"),
    ("GR246-19", "MX08-07", "Liquidity sweep + 15-day breakout + Bollinger + RSI + EMA 5/8/13 cross + 4-day breakout"),
    ("GR246-20", "MX07-06", "Liquidity sweep + Wick zones 1h + 4-day breakout + EMA 5/8/13 cross"),
)
IDS = tuple(r[0] for r in ROWS)
