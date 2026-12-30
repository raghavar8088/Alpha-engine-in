"""The accounts of the NIFTY Scalps rounds after 270 (nifty_scalps_rounds.py): (round, start, its accounts), an account as (its id, the strategy whose version it is, that strategy's
name, its YouTube channel, share of the money in a trade in %, largest loss of a day in rupees, an older account that plays exactly the same version or ""). Made by a program from the
fixed lists of versions (nifty_scalps_rounds_job/sets/<round>.json), in the order of the search's own score. A later round is added below; nothing that is here is ever renumbered or
changed."""
SETS = (
    (290, "2026-12-31T03:45:00+00:00", (          # fixed on 31 Dec 2026
        ('NS290-01', 'NSC-29', 'Guppy average bands fully apart and RSI through 70 or 30 on 2 minutes, bought as momentum', 'Dhan', 50, 5000, ''),
        ('NS290-02', 'NSC-59', '2-minute breaks of structure with DMI 50 and VWAP, equal target and stop of 23 points', 'Trade Hunter', 50, 5000, ''),
        ('NS290-03', 'NSC-57', '34 EMA crossed while the RSI crosses both 50 and its own average, bought beyond the candle', 'Rishi Money', 50, 5000, 'NS270-02'),
        ('NS290-04', 'NSC-02', 'Midday range breakout after a pause at the edge of the range, 25 points', 'Bazar with Bharat', 50, 5000, ''),
        ('NS290-05', 'NSC-44', 'Break of structure, then the 61.8% pullback holds: back to the swing high', 'Trading with Groww', 50, 5000, ''),
        ('NS290-06', 'NSC-51', 'An option that climbs from Rs 90 to Rs 100 is bought: stop 6, target 20 points, to 12:45', 'Pushkar Raj Thakur', 50, 5000, ''),
        ('NS290-07', 'NSC-46', 'Trend of the 1-hour chart, 5-minute order block after a break, 1-minute structure shift', 'GNF Learning', 50, 5000, ''),
        ('NS290-08', 'NSC-47', '1-minute pin bar at a swing level, entry above its high, 1:3, done after the first win', 'Traders Paradise Live', 50, 5000, ''),
        ('NS290-09', 'NSC-34', 'Fibonacci pivot line crossed on the 1-minute chart, on the right side of the 9 EMA, until 10:30', 'Infinity Trader Telugu', 50, 5000, ''),
        ('NS290-10', 'NSC-27', 'One-day EMA and Supertrend agree, entry when a later candle closes beyond that candle', 'Delta Exchange', 50, 4000, ''),
        ('NS290-11', 'NSC-31', "Yesterday's range broken, then a hammer or engulfing candle at the retest, before 11:45", 'Market Udaan', 50, 5000, ''),
        ('NS290-12', 'NSC-33', 'Flat Bollinger Bands and a strong 3-minute candle that touches none of three averages', 'ICT by Saurav', 50, 5000, ''),
        ('NS290-13', 'NSC-10', '10 and 20 EMA both sloping, candle closes beyond them, held to the 20 EMA', 'Fortune Comrade | Indian Stock Market Education', 75, 5000, ''),
        ('NS290-14', 'NSC-43', 'Heikin Ashi RSI oscillator turns colour after its outer zone, 1-minute entry, two targets', 'Clever Trader', 50, 5000, ''),
        ('NS290-15', 'NSC-14', 'Stop hunt into an order block with a rejection candle, next swing as target', 'Stock Menthol', 50, 3000, ''),
        ('NS290-16', 'NSC-08', 'Parabolic SAR, RSI 50 and Heikin Ashi on 3 minutes, out if the entry candle fails', 'Jenifer AmalRaj', 75, 5000, ''),
        ('NS290-17', 'NSC-39', 'First 50 minutes: a break that runs into an old zone is faded with a 2-minute reversal', 'Scientific Optimo Flow', 50, 5000, ''),
        ('NS290-18', 'NSC-01', '3-minute range of 3, 5 or 9 candles, entry when the breakout candle is taken out', 'Trading Edge by PhonePe Invest', 50, 5000, ''),
        ('NS290-19', 'NSC-41', 'Bollinger band touched at a level, then level and trend line broken back on 3 minutes', 'Trades Entry', 50, 5000, ''),
        ('NS290-20', 'NSC-04', 'One candle closes across VWAP and the 9 EMA, entry beyond its end', 'Kunal Sonkar', 50, 5000, ''),
    )),
)
