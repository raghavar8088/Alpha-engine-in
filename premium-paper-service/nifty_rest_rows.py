"""The accounts of the last 14 NIFTY option strategies of the 75 from YouTube videos: (study's number, buys / sells, the video's channel, the rule in words).
The rules themselves are in nifty_rest_job/nifty_videos_rest.py. Never renumbered, never changed."""
ROWS = (
    ("007-1", "buys", "Neeraj joshi", "a 125-minute candle closes with a body of 0.33-0.99%: buy next week's ATM option its way; stop at the candle's other end, moved behind every "
     "further big candle; one addition; rolled when NIFTY is 125 points from the strike or on the option's last day"),
    ("007-2", "buys", "Neeraj joshi", "NV-007-1 with two lots an entry, one of them sold at 4 times its stop, and five times the lots after five losing positions in a row"),
    ("018-1", "buys", "Neeraj joshi", "a 1-hour candle sweeps the high or low of the hour before and closes back inside: buy the ATM option the other way when NIFTY comes back to a big 5-minute gap; "
     "stop 5 points beyond the sweep, target twice that"),
    ("019-1", "buys", "Binoy's Wall Street", "NIFTY comes back inside the VWAP band on 1-minute candles: buy the ATM option; stop at the far end of that move, target 1.5 times that; none after "
     "3 losses in a row that day"),
    ("023-1", "buys", "HOLD with Priyank Live", "a double bottom (top) at the Bollinger band with a false break on 5-minute candles: buy two lots of the ATM call (put); one sold at 1:1, one "
     "where the move began"),
    ("024-1", "sells", "DeepakWadhwa.Official", "sell a call and a put of equal price, about 8 strikes out, at 9:20 on the first day after an expiry; the cheaper one is moved nearer when the "
     "other costs 3 times as much; out at 75% won, 100% lost or 15:15 on the expiry day"),
    ("027-1", "buys", "Tanisha Garg", "a 5-minute close across the 20 EMA, a candle of the other colour, and NIFTY breaks that candle's end: buy the ATM option; target 3 times the way to the EMA; "
     "out on a 5-minute close back across it"),
    ("030-1", "buys", "Craig Percoco", "NIFTY changes direction on 1-minute candles: buy the ATM option when it comes back to the gap of that move in its 50-61.8% zone; target 4 times the stop; "
     "one a day"),
    ("040-1", "buys", "Data Trader", "after a green day above the daily Ichimoku cloud hold next week's ATM call, from 9:16 the next morning until a red day closes below the cloud's first line; "
     "rolled the day before its expiry"),
    ("055-2", "buys", "Stock Burner", "a 125-minute close away from the EMA 9 and 20 after a pullback to them: buy next week's ATM option and hold it to its expiry day; out when NIFTY passes "
     "the last swing"),
    ("061-1", "buys", "The Trade Room", "a 5-minute candle comes back to the sloping 9 EMA and closes as a pin bar, an engulfing or a full candle: buy the option one strike in the money; target "
     "twice the stop; out when a candle turns to the other colour"),
    ("063-1", "buys", "Neeraj joshi", "a 5-minute swing is broken: buy the ATM option when NIFTY comes back to the candle where that move began; stop beyond the move's end, target twice that"),
    ("371-1", "buys", "marketfeed telugu", "buy the ATM call at 9:31 every day; stop 30 points, target 60 points on its own price; out at 15:15"),
    ("371-2", "buys", "marketfeed telugu", "buy the ATM call when NIFTY passes its 9:15-9:30 high, once a day; stop 30 points, target 30 points on its own price; out at 15:15"),
)
