"""BTC Futures Top 20, 2,000 rounds: the accounts #11 to #20 (29 Dec 2026). The first ten of the table trade as BTG-01 to BTG-10 (btc_top_grades.py)."""

SOURCE, MARKET, LABEL, VARIANT = "btc_futures_top20", "BTCUSD", "Bitcoin", "1x"
_IN = {                                                   # what is inside each account: its versions by idea (rows.json)
    11: "34 versions (11 Power candle, 7 Turn after a run, 4 Gap with the trend, 12 others)",
    12: "24 versions (7 Power candle, 4 Gap with the trend, 4 Pullback to the zone, 9 others)",
    13: "36 versions (6 Averages fan out, 4 Gap with the trend, 4 Sweep and gap, 22 others)",
    14: "36 versions (8 Power candle, 6 Big candle follow (half early), 4 Fibonacci pullback, 18 others)",
    15: "36 versions (12 Sweep and gap, 4 Big candle follow, 4 Power candle, 16 others)",
    16: "36 versions (8 Power candle, 6 Gap after a turn, 5 Fibonacci pullback, 17 others)",
    17: "36 versions (9 Power candle, 7 Averages fan out, 4 Average cross at a level, 16 others)",
    18: "36 versions (6 Power candle, 4 Average cross at a level, 4 Breakout retest, 22 others)",
    19: "36 versions (8 Sweep and gap, 5 Power candle, 5 Big candle follow, 18 others)",
    20: "36 versions (9 Sweep at support and gap, 6 Big move carries on, 4 Order-flow divergence, 17 others)",
}
IDS = tuple(f"BTF-{n}" for n in _IN)
NAMES = {f"BTF-{n}": f"BTC Futures Top 20, #{n}: {x}" for n, x in _IN.items()}
CHANNEL = {f"BTF-{n}": f"BTC futures search, #{n} of round 2,200" for n in _IN}
