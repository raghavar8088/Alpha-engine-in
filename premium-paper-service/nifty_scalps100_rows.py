"""The accounts of NIFTY Scalps, round 100: (account, the strategy whose version it is, that strategy's name, its YouTube channel, the account of round 50 that plays exactly the
same version, if there is one). Made by a program from the fixed list of versions (nifty_scalps100_job/versions.json), in the order of the owner's table. Never renumbered,
never changed."""
ROWS = (
    ('NS100-01', 'NSC-32', '15-minute candle across the 9 EMA: 70% beyond, buy at once; 30%, wait for a second candle', 'Kamlainstitute', None),
    ('NS100-02', 'NSC-38', 'Central pivot range left behind, then each pivot line in turn, no trade on wide-range days', 'The Trading Mantra', 'NS50-01'),
    ('NS100-03', 'NSC-18', '9 and 21 EMA, a candle of the other colour, then the break; CPR sets the exit', 'The Trading Mantra', None),
    ('NS100-04', 'NSC-55', 'First-hour range break with 9 and 21 EMA: puts at once, calls only after a pullback', 'Thee Tradee Talk', None),
    ('NS100-05', 'NSC-03', '9 and 15 EMA with a strong candle, direction from VWAP on the 3-minute chart', 'Trading icon Official', None),
    ('NS100-06', 'NSC-29', 'Guppy average bands fully apart and RSI through 70 or 30 on 2 minutes, bought as momentum', 'Dhan', 'NS50-05'),
    ('NS100-07', 'NSC-48', '9, 15 and 200 EMA agree on the 1-hour and 5-minute charts, strong candle after a pullback', 'The Trading Lab', None),
    ('NS100-08', 'NSC-49', 'Bollinger bands wholly on one side of VWAP: 1-minute reversal back into the band', 'adib noorani', 'NS50-06'),
    ('NS100-09', 'NSC-52', '13 and 34 EMA: the opposite-coloured candle that tests the 13 but never touches the 34', 'CoinSwitch', None),
    ('NS100-10', 'NSC-20', 'Wide Bollinger Band dip with the 100 EMA trend, timed by a fast Stochastic, 1 minute', 'Mister Crypto Guides', None),
)
