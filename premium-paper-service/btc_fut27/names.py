"""BTC Futures, 2,750 rounds: the twenty best accounts of the search after round 2,750 (30 Dec 2026)."""

SOURCE, MARKET, LABEL, VARIANT = "btc_futures_r2750", "BTCUSD", "Bitcoin", "1x"
_IN = {                                                   # what is inside each account: its versions by idea (rows.json)
    1: "36 versions (16 Power candle, 4 Last quarter of the range, 4 Gap with the trend, 12 others)",
    2: "36 versions (13 Power candle, 5 Gap with the trend, 4 Two candles, one direction, 14 others)",
    3: "30 versions (10 Power candle, 5 Gap with the trend, 4 Pullback to the zone, 11 others)",
    4: "32 versions (10 Power candle, 5 Turn after a run, 4 Last quarter of the range, 13 others)",
    5: "30 versions (10 Power candle, 4 Gap with the trend, 3 Last quarter of the range, 13 others)",
    6: "36 versions (13 Power candle, 5 Turn after a run, 4 Gap with the trend, 14 others)",
    7: "36 versions (13 Power candle, 7 Pullback to the zone, 5 Last quarter of the range, 11 others)",
    8: "33 versions (13 Power candle, 4 Gap with the trend, 3 Breakout retest, 13 others)",
    9: "36 versions (14 Power candle, 6 Gap with the trend, 4 Pullback to the zone, 12 others)",
    10: "36 versions (14 Power candle, 5 Gap with the trend, 4 Two candles, one direction, 13 others)",
    11: "28 versions (8 Power candle, 7 Pullback to the zone, 3 Two candles, one direction, 10 others)",
    12: "27 versions (10 Power candle, 4 Gap with the trend, 3 Last quarter of the range, 10 others)",
    13: "36 versions (6 Averages fan out, 6 Power candle, 6 Turn after a run, 18 others)",
    14: "36 versions (6 Power candle, 4 Gap after a turn, 4 Gap in the trend, 22 others)",
    15: "36 versions (7 Power candle, 6 Breakout retest, 5 Last quarter of the range, 18 others)",
    16: "36 versions (11 Averages fan out, 7 Pullback to the zone, 4 Turn after a run, 14 others)",
    17: "36 versions (10 Power candle, 3 Order-flow divergence, 3 Sweep at support and gap, 20 others)",
    18: "36 versions (5 Sweep at support and gap, 5 Two candles, one direction, 4 Power candle, 22 others)",
    19: "36 versions (6 Averages fan out, 6 Breakout retest, 5 Pullback to the zone, 19 others)",
    20: "36 versions (8 Sweep at support and gap, 7 Pullback to the zone, 4 Power candle, 17 others)",
}
IDS = tuple(f"BT27-{n:02d}" for n in _IN)
NAMES = {f"BT27-{n:02d}": f"BTC Futures 2,750 rounds, #{n}: {x}" for n, x in _IN.items()}
CHANNEL = {f"BT27-{n:02d}": f"BTC futures search, #{n} of round 2,750" for n in _IN}
