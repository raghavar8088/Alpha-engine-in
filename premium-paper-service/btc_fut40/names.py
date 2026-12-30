"""BTC Futures, 4,000 rounds: the twenty best accounts of the search after round 4,000 (30 Dec 2026)."""

SOURCE, MARKET, LABEL, VARIANT = "btc_futures_r4000", "BTCUSD", "Bitcoin", "1x"
_IN = {                                                   # what is inside each account: its versions by idea (rows.json)
    1: "36 versions (16 Power candle, 4 Gap with the trend, 4 Last quarter of the range, 12 others)",
    2: "36 versions (13 Power candle, 5 Gap with the trend, 4 Pullback to the zone, 14 others)",
    3: "33 versions (12 Power candle, 5 Gap with the trend, 3 Turn after a run, 13 others)",
    4: "30 versions (10 Power candle, 5 Gap with the trend, 4 Pullback to the zone, 11 others)",
    5: "36 versions (13 Power candle, 4 Last quarter of the range, 4 Gap with the trend, 15 others)",
    6: "36 versions (13 Power candle, 5 Turn after a run, 4 Gap with the trend, 14 others)",
    7: "31 versions (10 Power candle, 4 Last quarter of the range, 4 Gap with the trend, 13 others)",
    8: "30 versions (10 Power candle, 4 Gap with the trend, 3 Breakout retest, 13 others)",
    9: "36 versions (13 Power candle, 7 Pullback to the zone, 5 Last quarter of the range, 11 others)",
    10: "36 versions (13 Power candle, 4 Gap with the trend, 4 Pullback to the zone, 15 others)",
    11: "31 versions (11 Power candle, 4 Pullback to the zone, 3 Gap with the trend, 13 others)",
    12: "33 versions (7 Pullback to the zone, 6 Power candle, 5 Two candles, one direction, 15 others)",
    13: "36 versions (5 Gap with the trend, 5 Average cross at a level, 4 Power candle, 22 others)",
    14: "36 versions (9 Power candle, 7 0.618 pullback, 5 Fibonacci pullback, 15 others)",
    15: "36 versions (6 Start of the move, 4 Sweep and gap, 3 Big candle follow (half early), 23 others)",
    16: "36 versions (10 Power candle, 5 Value area steps, 3 Fibonacci pullback, 18 others)",
    17: "36 versions (4 Start of the move, 3 Two candles, one direction, 3 Turn after a run, 26 others)",
    18: "36 versions (4 Start of the move, 3 Fibonacci pullback, 3 Broken gap, 26 others)",
    19: "36 versions (8 Fibonacci pullback, 7 Sweep and gap, 4 Averages fan out, 17 others)",
    20: "36 versions (7 Fibonacci pullback, 4 Big candle follow (half early), 4 Power candle, 21 others)",
}
IDS = tuple(f"BT40-{n:02d}" for n in _IN)
NAMES = {f"BT40-{n:02d}": f"BTC Futures 4,000 rounds, #{n}: {x}" for n, x in _IN.items()}
CHANNEL = {f"BT40-{n:02d}": f"BTC futures search, #{n} of round 4,000" for n in _IN}
