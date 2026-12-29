"""BTC Futures, 3,000 rounds: the twenty best accounts of the search after round 3,000 (30 Dec 2026)."""

SOURCE, MARKET, LABEL, VARIANT = "btc_futures_r3000", "BTCUSD", "Bitcoin", "1x"
_IN = {                                                   # what is inside each account: its versions by idea (rows.json)
    1: "36 versions (16 Power candle, 4 Last quarter of the range, 4 Gap with the trend, 12 others)",
    2: "36 versions (13 Power candle, 5 Gap with the trend, 4 Two candles, one direction, 14 others)",
    3: "30 versions (10 Power candle, 5 Gap with the trend, 4 Pullback to the zone, 11 others)",
    4: "33 versions (12 Power candle, 5 Gap with the trend, 3 Last quarter of the range, 13 others)",
    5: "32 versions (10 Power candle, 5 Turn after a run, 4 Last quarter of the range, 13 others)",
    6: "36 versions (13 Power candle, 5 Turn after a run, 4 Gap with the trend, 14 others)",
    7: "30 versions (10 Power candle, 4 Gap with the trend, 3 Breakout retest, 13 others)",
    8: "36 versions (12 Power candle, 5 Turn after a run, 4 Last quarter of the range, 15 others)",
    9: "36 versions (13 Power candle, 7 Pullback to the zone, 5 Last quarter of the range, 11 others)",
    10: "36 versions (14 Power candle, 6 Gap with the trend, 4 Pullback to the zone, 12 others)",
    11: "36 versions (7 Power candle, 6 Averages fan out, 5 Fibonacci pullback, 18 others)",
    12: "36 versions (10 Busiest price of the first minutes, 6 Averages fan out, 4 Sweep and gap, 16 others)",
    13: "36 versions (6 Averages fan out, 6 Power candle, 5 Turn after a run, 19 others)",
    14: "36 versions (10 Averages fan out, 7 Two candles, one direction, 6 Busiest price of the first minutes, 13 others)",
    15: "36 versions (11 Power candle, 9 Fibonacci pullback, 7 Turn after a run, 9 others)",
    16: "36 versions (15 Power candle, 4 Turn after a run, 3 Breakout retest, 14 others)",
    17: "36 versions (8 Turn after a run, 5 Power candle, 4 Pullback to the zone, 19 others)",
    18: "36 versions (6 Turn after a run, 5 Averages fan out, 4 Two candles, one direction, 21 others)",
    19: "36 versions (6 Averages fan out, 6 Busiest price of the first minutes, 3 Short dip in a long trend, 21 others)",
    20: "30 versions (8 Power candle, 4 Gap with the trend, 3 Breakout retest, 15 others)",
}
IDS = tuple(f"BT30-{n:02d}" for n in _IN)
NAMES = {f"BT30-{n:02d}": f"BTC Futures 3,000 rounds, #{n}: {x}" for n, x in _IN.items()}
CHANNEL = {f"BT30-{n:02d}": f"BTC futures search, #{n} of round 3,000" for n in _IN}
