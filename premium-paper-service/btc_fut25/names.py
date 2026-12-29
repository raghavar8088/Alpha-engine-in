"""BTC Futures, 2,500 rounds: the twenty best accounts of the search after round 2,500 (29 Dec 2026)."""

SOURCE, MARKET, LABEL, VARIANT = "btc_futures_r2500", "BTCUSD", "Bitcoin", "1x"
_IN = {                                                   # what is inside each account: its versions by idea (rows.json)
    1: "36 versions (15 Power candle, 4 Last quarter of the range, 4 Gap with the trend, 13 others)",
    2: "36 versions (13 Power candle, 5 Gap with the trend, 4 Two candles, one direction, 14 others)",
    3: "30 versions (10 Power candle, 5 Gap with the trend, 4 Pullback to the zone, 11 others)",
    4: "30 versions (10 Power candle, 4 Gap with the trend, 3 Pullback to the zone, 13 others)",
    5: "36 versions (13 Power candle, 5 Turn after a run, 4 Gap with the trend, 14 others)",
    6: "32 versions (10 Power candle, 5 Turn after a run, 4 Last quarter of the range, 13 others)",
    7: "36 versions (13 Power candle, 7 Pullback to the zone, 5 Last quarter of the range, 11 others)",
    8: "33 versions (13 Power candle, 4 Gap with the trend, 3 Breakout retest, 13 others)",
    9: "36 versions (14 Power candle, 6 Gap with the trend, 4 Pullback to the zone, 12 others)",
    10: "29 versions (12 Power candle, 3 Gap with the trend, 3 Pullback to the zone, 11 others)",
    11: "33 versions (10 Power candle, 7 Two candles, one direction, 3 Pullback to the zone, 13 others)",
    12: "27 versions (8 Power candle, 3 Two candles, one direction, 3 Breakout retest, 13 others)",
    13: "36 versions (6 Breakout retest, 6 Two candles, one direction, 5 Fibonacci pullback, 19 others)",
    14: "36 versions (5 Breakout retest, 4 Sweep at support and gap, 3 Start of the move, 24 others)",
    15: "36 versions (7 Pullback to the zone, 7 Fibonacci pullback, 4 Power candle, 18 others)",
    16: "36 versions (5 Fibonacci pullback, 4 Power candle, 4 Last quarter of the range, 23 others)",
    17: "36 versions (7 Two candles, one direction, 5 Gap after a turn, 4 Turn after a run, 20 others)",
    18: "36 versions (5 Power candle, 4 Broken gap, 4 Big candle follow (half early), 23 others)",
    19: "36 versions (11 Two candles, one direction, 10 Power candle, 4 Short dip in a long trend, 11 others)",
    20: "36 versions (8 Order-flow turn, 6 Weekday range, 3 Power candle, 19 others)",
}
IDS = tuple(f"BT25-{n:02d}" for n in _IN)
NAMES = {f"BT25-{n:02d}": f"BTC Futures 2,500 rounds, #{n}: {x}" for n, x in _IN.items()}
CHANNEL = {f"BT25-{n:02d}": f"BTC futures search, #{n} of round 2,500" for n in _IN}
