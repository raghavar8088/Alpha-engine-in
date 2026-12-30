"""BTC Futures, 4,250 rounds: the twenty best accounts of the search after round 4,250 (30 Dec 2026)."""

SOURCE, MARKET, LABEL, VARIANT = "btc_futures_r4250", "BTCUSD", "Bitcoin", "1x"
_IN = {                                                   # what is inside each account: its versions by idea (rows.json)
    1: "36 versions (16 Power candle, 4 Gap with the trend, 4 Last quarter of the range, 12 others)",
    2: "36 versions (12 Power candle, 5 Gap with the trend, 4 Turn after a run, 15 others)",
    3: "33 versions (12 Power candle, 5 Gap with the trend, 3 Turn after a run, 13 others)",
    4: "30 versions (10 Power candle, 5 Gap with the trend, 4 Pullback to the zone, 11 others)",
    5: "36 versions (13 Power candle, 5 Turn after a run, 4 Gap with the trend, 14 others)",
    6: "31 versions (10 Power candle, 4 Last quarter of the range, 4 Gap with the trend, 13 others)",
    7: "36 versions (13 Power candle, 4 Gap with the trend, 4 Turn after a run, 15 others)",
    8: "30 versions (10 Power candle, 4 Gap with the trend, 3 Breakout retest, 13 others)",
    9: "36 versions (13 Power candle, 7 Pullback to the zone, 5 Last quarter of the range, 11 others)",
    10: "29 versions (11 Power candle, 4 Gap with the trend, 3 Last quarter of the range, 11 others)",
    11: "33 versions (12 Power candle, 5 Gap with the trend, 3 Fibonacci pullback, 13 others)",
    12: "26 versions (7 Power candle, 4 Pullback to the zone, 4 Gap with the trend, 11 others)",
    13: "36 versions (5 Sweep at support and gap, 5 Sweep and gap, 5 Busiest price of the first minutes, 21 others)",
    14: "36 versions (6 Averages fan out, 5 Power candle, 5 Busiest price of the first minutes, 20 others)",
    15: "36 versions (10 Busiest price of the first minutes, 5 Fibonacci pullback, 4 Averages fan out, 17 others)",
    16: "36 versions (5 Busiest price of the first minutes, 4 Short dip in a long trend, 4 Two candles, one direction, 23 others)",
    17: "36 versions (6 Power candle, 6 Fibonacci pullback, 4 Turn after a run, 20 others)",
    18: "36 versions (7 Averages fan out, 5 Power candle, 4 Big candle follow, 20 others)",
    19: "36 versions (11 Power candle, 6 Big candle follow, 5 Short dip in a long trend, 14 others)",
    20: "36 versions (7 Gap in the trend, 4 Power candle, 3 Short dip in a long trend, 22 others)",
}
IDS = tuple(f"BT425-{n:02d}" for n in _IN)
NAMES = {f"BT425-{n:02d}": f"BTC Futures 4,250 rounds, #{n}: {x}" for n, x in _IN.items()}
CHANNEL = {f"BT425-{n:02d}": f"BTC futures search, #{n} of round 4,250" for n in _IN}
