"""The names of the ten gold option buyers of round 70: (id, the study's name of the line, the entry rules inside). Read by the desk's catalog, so it imports
nothing. Made from rows.py by a script."""

ROWS = (
    ("GR70-01", "MX01-06", "EMA 5/8/13 cross + 4-day breakout + Liquidity sweep + Structure scalp + Wick zones 1h"),
    ("GR70-02", "MX20-08", "Wick zones 1h + EMA 5/8/13 cross + Liquidity sweep + Structure scalp + 4-day breakout"),
    ("GR70-03", "MX18-03", "Liquidity sweep + 4-day breakout + Wick zones 1h + EMA 5/8/13 cross + Structure scalp"),
    ("GR70-04", "MX10-05", "EMA 5/8/13 cross + Liquidity sweep + Structure scalp + Wick zones 1h"),
    ("GR70-05", "MX14-02", "Structure scalp + EMA 5/8/13 cross + 4-day breakout + Wick zones 1h + Liquidity sweep"),
    ("GR70-06", "MX08-05", "4-day breakout + Liquidity sweep + EMA 5/8/13 cross + Wick zones 1h"),
    ("GR70-07", "MX10-09", "First-range break + 15-day breakout + Liquidity sweep + Wick zones 1h"),
    ("GR70-08", "MX07-07", "EMA 5/8/13 cross + Wick zones 1h + 4-day breakout + Liquidity sweep"),
    ("GR70-09", "MX06-07", "EMA 5/8/13 cross + 4-day breakout + Liquidity sweep + Wick zones 1h"),
    ("GR70-10", "MX07-02", "Liquidity sweep + Wick zones 1h + EMA 5/8/13 cross + 15-day breakout"),
)
IDS = tuple(r[0] for r in ROWS)
