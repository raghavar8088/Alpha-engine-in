# Reading brief, list 2 (the owner's 50 more channels, 10 Dec 2026): addendum to READ_BRIEF.md

Read READ_BRIEF.md first: everything in it applies (tools, JSON format, tags, quotes, verdicts, the quote check).
This addendum changes or adds only the following.

## The videos

Most of list 2 is NOT crypto: US option educators trading SPY, SPX, QQQ, GLD, single stocks and futures options with
30-60 day expiries, delta-based strikes (e.g. "16 delta"), profit targets as a share of the credit ("close at 50% of
max profit"), days-to-expiry exits ("close at 21 DTE"), and Indian channels trading NIFTY or MCX gold options. Read
them exactly as for list 1: record the rules **in the speaker's own units** (delta, DTE, % of credit, % of width,
points, rupees, his clock and time zone). Never convert them; the coder decides how they map to Delta's BTC or XAUT
options and writes each mapping down as an assumption. `underlying_taught` and `market_origin` must say what the
speaker trades (SPY, GLD, NIFTY, MCX gold, BTC on Deribit, ...).

A **general rule set** counts as a method: "sell the 30-delta put spread 45 days out, $5 wide, close at 50% profit or
21 DTE, stop at 2x the credit" is `complete` even if no particular underlying is named (underlying_taught: generic).

## Data the desk has (corrections to READ_BRIEF.md)

- Per contract, every minute: best bid, best ask, sizes, mark price, mark implied volatility, delta, open interest.
  Gamma, theta and vega are NOT recorded but follow from the mark IV (Black-Scholes), so a rule on them is fine.
- No implied-volatility history before recording starts: a rule on **IV rank / IV percentile** over months (Option
  Alpha's "IVR above 50", tastytrade-style filters), on VIX, on the VIX term structure or on skew history makes the
  method `blocked` (why: "needs IV rank" etc). For such a method, STILL fill its `strategies` entry completely (with
  the IV rule as a rule of kind `filter`), so the coder can see everything else it needs.
- No earnings dates, economic calendars or option-flow feeds (SpotGamma levels, unusual activity scanners):
  a rule on one of these is `blocked`.

## Picking what a video teaches

Several list 2 videos are long courses, webinars, Q&As or market commentary. Judge each video once it is clear (say in
`why` how far you read). Platform tutorials (how to place an order on Bybit / Binance / Delta), product explainers
(what a covered-call vault is), exchange marketing and market wraps are `concept` or `not_applicable`. A video that
walks through a backtest of a fully specified rule set (entry day/time, strikes, exits) is `complete` for that rule
set; quote the rules, and put the backtest's numbers under `claims`.

## Where to write

Same folder and format: `D:/INDIAN MARKET/backend/research/youtube_delta_options_2026_12/read/<videoId>.json`, with one
extra top-level field `"list": 2` and `"row": <the owner's row number>` (given with your assignments).
