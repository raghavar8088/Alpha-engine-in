"""BTC Futures, 3,050 rounds: the twenty best accounts of the search after round 3,050 (30 Dec 2026)."""

SOURCE, MARKET, LABEL, VARIANT = "btc_futures_r3050", "BTCUSD", "Bitcoin", "1x"
_IN = {                                                   # what is inside each account: its versions by idea (rows.json)
    1: "36 versions (16 Power candle, 4 Last quarter of the range, 4 Gap with the trend, 12 others)",
    2: "36 versions (13 Power candle, 5 Gap with the trend, 4 Two candles, one direction, 14 others)",
    3: "30 versions (10 Power candle, 5 Gap with the trend, 4 Pullback to the zone, 11 others)",
    4: "33 versions (12 Power candle, 5 Gap with the trend, 3 Last quarter of the range, 13 others)",
    5: "32 versions (10 Power candle, 5 Turn after a run, 4 Last quarter of the range, 13 others)",
    6: "30 versions (10 Power candle, 4 Gap with the trend, 3 Breakout retest, 13 others)",
    7: "36 versions (13 Power candle, 5 Turn after a run, 4 Gap with the trend, 14 others)",
    8: "36 versions (12 Power candle, 5 Turn after a run, 4 Last quarter of the range, 15 others)",
    9: "36 versions (13 Power candle, 7 Pullback to the zone, 5 Last quarter of the range, 11 others)",
    10: "36 versions (13 Power candle, 4 Gap with the trend, 4 Breakout retest, 15 others)",
    11: "35 versions (7 Power candle, 6 Averages fan out, 4 Sweep and gap, 18 others)",
    12: "22 versions (7 Power candle, 4 Pullback to the zone, 3 Gap with the trend, 8 others)",
    13: "22 versions (3 Averages fan out, 3 0.618 pullback, 2 Start of the move, 14 others)",
    14: "24 versions (4 Power candle, 4 Two candles, one direction, 3 Averages fan out, 13 others)",
    15: "30 versions (3 Averages fan out, 3 Gap after a turn, 3 0.618 pullback, 21 others)",
    16: "19 versions (2 Turn after a run, 2 Averages fan out, 2 Short dip in a long trend, 13 others)",
    17: "23 versions (4 Turn after a run, 4 Power candle, 3 Gap after a turn, 12 others)",
    18: "26 versions (7 Power candle, 4 Order-flow divergence, 3 Averages fan out, 12 others)",
    19: "25 versions (6 Gap in the trend, 3 Two candles, one direction, 2 Averages fan out, 14 others)",
    20: "30 versions (6 Start of the move, 3 Power candle, 3 Average cross, 18 others)",
}
IDS = tuple(f"BT305-{n:02d}" for n in _IN)
NAMES = {f"BT305-{n:02d}": f"BTC Futures 3,050 rounds, #{n}: {x}" for n, x in _IN.items()}
CHANNEL = {f"BT305-{n:02d}": f"BTC futures search, #{n} of round 3,050" for n in _IN}
