"""The thirteen accounts of btc_yt_opts.py: the option strategies of a study of 142 YouTube videos on Bitcoin trading, exactly as the videos teach them.

`tested`: (trades, % won, net %, worst fall %) on Delta's one-minute option prices with measured spreads and all fees, first for 25 December 2024 -
24 December 2026, then for its last half year begun afresh. For the two futures rules a trade is a day. Nothing is proven. Never re-tune them."""

DAY, WEEK = 86400, 604800
ROWS = {
    "BYO-A001-1": dict(
        kind="trade", rule="weekly", p=dict(at=153000, every=WEEK, half=.5),
        name="Weekly straddle bought on Friday at midnight, each option closed at half its price",
        setup="Weekly straddle bought",
        words="Every Friday at midnight India time a call and a put at the money of next Friday's expiry are bought. An option that has lost half of its price is closed; what is left is held to expiry.",
        video=("How to build Profitable Bitcoin Options Strategy with Just ₹10,000 (Live Backtest + PDF)", "https://www.youtube.com/watch?v=s0vesnpp5Sw"), tested=((104, 29.8, -8.89, 26.94), (26, 26.9, -8.24, 17.42))),
    "BYO-A005-1": dict(
        kind="trade", rule="monday", p=dict(at=334800, every=WEEK, rng=1200., one=1.5),
        name="Strangle bought on Monday at 2:30 am after a quiet weekend",
        setup="Quiet weekend, strangle bought",
        words="On Monday at 2:30 am, if Bitcoin moved no more than 1,200 dollars between its lowest and highest close since Saturday 5:30 am, the first call and put out of the money that expire the same day are bought. Both are closed when one of them is worth 1.5 times both prices, else at 8:30 am. Not on Mondays when the American or Japanese share market is closed.",
        video=("Bitcoin Trading Strategy | 80% Monthly profit? | 90% Accuracy Strategy | BTC Options Buying", "https://www.youtube.com/watch?v=awDkziqYPZk"), tested=((12, 66.7, 3.99, 0.32), (8, 62.5, 2.55, 0.32))),
    "BYO-A013-1": dict(
        kind="cover", rule="cover", p=dict(at=36000, lots=10, dip=.005, up=.05, mh=12, keep=0, all=0),
        name="Covered call every day, more futures bought after each fall of 0.5%",
        setup="Covered call",
        words="The money is split into ten parts. Every day at 3:30 pm India time one more part of Bitcoin futures is bought if the price is 0.5% under the last purchase, and a call at the money of the next day is sold on the newest part (on all parts when the price is above their average). The futures are sold only 5% above their average price, never at a loss. One line of the trade list is one day of the whole account.",
        open="The video gives no limit for the number of purchases; ten parts is the study's choice.",
        video=("Bitcoin Brahmastra Strategy | Trading Setup that Hardly Fails!", "https://www.youtube.com/watch?v=qXQbWGzKovQ"), tested=((730, 54.1, -46.57, 62.9), (183, 52.5, -33.4, 46.06))),
    "BYO-A024-1": dict(
        kind="month", rule="month", p=dict(day=1, cap=9., ratio=3., tgt=.775, stop=1.),
        name="Monthly strangle sold at the far strikes, cheap side moved nearer at 3 to 1",
        setup="Monthly strangle sold",
        words="On the 1st of the month at 5:30 pm India time a call and a put of that month's last Friday are sold: the farthest listed strikes, the dearer side first and the other side at the same premium. Looked at once an hour: when one side is worth three times the other, the cheap one is bought back and sold again nearer to the price. Everything is closed at 77.5% of the first premium as profit, or at a loss as big as the first premium.",
        video=("Can You Actually Trade Crypto Options with ₹1 Lakh? | ft. Riyansh Upadhyay | Deep Talks", "https://www.youtube.com/watch?v=61KdX_djniY"), tested=((24, 58.3, -5.14, 7.73), (6, 66.7, -0.34, 2.94))),
    "BYO-A024-2": dict(
        kind="month", rule="month", p=dict(day=1, cap=.16, ratio=3., tgt=.8, stop=1., wing=.25),
        name="The same monthly strangle with two bought options as protection",
        setup="Monthly iron condor sold",
        words="On the 1st of the month at 5:30 pm India time a call and a put of that month's last Friday are sold for about the same premium, at most 16% away from the price, and a call and a put further out are bought for a quarter of what each sold one brings. Looked at once an hour: when one sold side is worth three times the other, the cheap one is bought back and sold again nearer to the price. Everything is closed at 80% of the net premium as profit, or at a loss as big as the net premium.",
        video=("Can You Actually Trade Crypto Options with ₹1 Lakh? | ft. Riyansh Upadhyay | Deep Talks", "https://www.youtube.com/watch?v=61KdX_djniY"), tested=((24, 45.8, -8.29, 8.29), (6, 33.3, -2.39, 3.86))),
    "BYO-A037-1": dict(
        kind="month", rule="month", p=dict(before=20, dc=.25, dp=.2),
        name="Monthly strangle sold 25% above and 20% below the price, held to expiry",
        setup="Far monthly strangle sold",
        words="Twenty days before the month's last Friday, at 5:30 pm India time, a call 25% above and a put 20% below the price are sold and held to expiry. There is no stop.",
        video=("The ONLY Crypto Trading course You’ll Ever Need", "https://www.youtube.com/watch?v=zSMDeXlJCvk"), tested=((24, 95.8, 16.01, 11.94), (6, 83.3, 3.34, 11.94))),
    "BYO-A052-4": dict(
        kind="trade", rule="balance", p=dict(at=0, every=DAY, mh=6),
        name="Straddle sold after a balanced day, out when Bitcoin leaves yesterday's value area",
        setup="Balanced day, straddle sold",
        words="At 5:30 am India time, if yesterday's busiest price lay in the middle third of its range and today opens inside the area that held 70% of yesterday's volume, the call and the put at the money that expire at 5:30 pm are sold. Both are closed when Bitcoin leaves that area, else they run to expiry.",
        open="Strikes, expiry and time are not given in the video.",
        video=("Intraday Trading Strategy for Bitcoin and ETH| Theta Gainers", "https://www.youtube.com/watch?v=AXQOIfp7sXI"), tested=((190, 27.9, -7.49, 7.73), (56, 28.6, -3.42, 3.83))),
    "BYO-A058-1": dict(
        kind="month", rule="month", p=dict(day=1, cap=9., ratio=3., tgt=.775, stop=1., mv=.06),
        name="Monthly strangle sold, the losing side moved 6% away once it has become a straddle",
        setup="Monthly strangle sold",
        words="Sold and moved like BYO-A024-1: on the 1st of the month at 5:30 pm India time the farthest call and put of that month's last Friday, the cheap side moved nearer when the other is worth three times as much. Once both share one strike and one side is worth three times the other again, the losing one is moved once to about 6% beyond the price, or everything is closed if half of the first premium is already lost. Closed at 77.5% of the first premium as profit, or at a loss as big as the first premium.",
        video=("Option Selling Strategy: Bitcoin Strangle Adjustment in a Trending Market | Theta Gainers", "https://www.youtube.com/watch?v=eUaV8O1kC8s"), tested=((24, 50.0, -9.11, 9.11), (6, 33.3, -4.4, 4.4))),
    "BYO-A250-1": dict(
        kind="month", rule="month", p=dict(before=30, off=.04),
        name="Monthly straddle sold 4% ahead in the direction of the trend, held to expiry",
        setup="Monthly straddle sold",
        words="Thirty days before the month's last Friday, at 5:30 pm India time, a call and a put are sold at one strike, 4% above the price when Bitcoin is over its 20-day average and 4% below it otherwise. Held to expiry, no stop.",
        open="The video shows it on Ether; the study ran it on Bitcoin.",
        video=("Stop Guessing in Trading! Use This Powerful Trading Strategy", "https://www.youtube.com/watch?v=P58WDtNkkX8"), tested=((24, 33.3, -40.13, 51.51), (6, 16.7, -28.79, 39.56))),
    "BYO-A250-2": dict(
        kind="month", rule="month", p=dict(before=30, off=.04, wing=1.),
        name="The same monthly straddle with options bought at its break-even prices",
        setup="Monthly iron fly sold",
        words="Thirty days before the month's last Friday, at 5:30 pm India time, a call and a put are sold at one strike, 4% above the price when Bitcoin is over its 20-day average and 4% below it otherwise, and a call and a put are bought where the straddle stops paying, so the loss is limited. Held to expiry.",
        open="The video shows it on Ether; the study ran it on Bitcoin.",
        video=("Stop Guessing in Trading! Use This Powerful Trading Strategy", "https://www.youtube.com/watch?v=P58WDtNkkX8"), tested=((24, 29.2, -24.86, 24.86), (6, 16.7, -10.71, 10.71))),
    "BYO-A291-1": dict(
        kind="trade", rule="support", p=dict(at=0, every=300, tol=.0015, look=180, near=.1, grn=.03, slp=.05, rr=2., hold=6),
        name="Option bought at its own 3-hour low when Bitcoin is back at a 5-minute swing",
        setup="Option at its own support bought",
        words="When Bitcoin comes back to within 0.15% of its last 5-minute swing low a call at the money is bought, at the last swing high a put, if the option's price is within 10% of its own 3-hour low and has just risen 3% in five minutes. Stop 5% under that low, target twice the risk, out after six hours at most.",
        open="Target, longest hold and the exact distances are the study's.",
        video=("This Option Buying Strategy will Blow Your Mind", "https://www.youtube.com/watch?v=XulbE9O1OY8"), tested=((3847, 25.1, -78.33, 78.74), (959, 25.5, -30.32, 31.22))),
    "BYO-A422-1": dict(
        kind="cover", rule="cover", p=dict(at=45000, lots=1, dip=.005, up=None, mh=12, keep=1, all=1),
        name="Covered call every day on Bitcoin futures that are never sold",
        setup="Covered call",
        words="The whole account is put into Bitcoin futures on the first day and kept there. Every day at 6 pm India time a call of the next day is sold on it, at the money, or after a fall at the first buying price but at most 2% above the market. One line of the trade list is one day of the whole account.",
        video=("Generate Monthly Income from Trading | Simple Covered Call Strategy", "https://www.youtube.com/watch?v=x-pCv1nIMj4"), tested=((730, 58.8, -60.95, 71.85), (183, 62.3, -19.8, 43.29))),
    "BYO-A422-2": dict(
        kind="trade", rule="daily", p=dict(at=45000, every=DAY, mh=12),
        name="Straddle sold every day at 6 pm, held to expiry",
        setup="Daily straddle sold",
        words="Every day at 6 pm India time the call and the put at the money that expire the next day are sold and held to expiry. There is no stop.",
        open="The video shows it on gold with a bought and a sold future that cancel each other out; only the options are traded here, on Bitcoin.",
        video=("Generate Monthly Income from Trading | Simple Covered Call Strategy", "https://www.youtube.com/watch?v=x-pCv1nIMj4"), tested=((730, 59.5, -33.13, 43.1), (183, 59.0, -16.26, 31.72))),
}
