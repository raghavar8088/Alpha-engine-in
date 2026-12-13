# Indian option buying: the knowledge base

What YouTube creators teach about buying Indian index options (NIFTY first), stored so that new strategies can be built
from it, plus what our own paper books measured. Started 13 Dec 2026 with set 01 of the Index Option Buying Version 2
20-set plan (`../youtube_index_v2_2026_12/SETS.md`); every later set adds its points.

- `kb.json`: one entry per point: `id` (KB-0001 ...), `set`, `topic`, `kind` (rule / fact / number / warning / claim),
  `claim` (one sentence), `detail` (the context and the speaker's numbers), `use` (how a strategy builder can use it),
  `channel`, `video`, `time` (HH:MM:SS) and `quote` (the caption words, as saved).
- `KB.md`: the same points by topic, each linked to its moment in the video, then "Measured by our own books" (the
  study's backtest of every coded book: by timeframe, by origin, best and worst).
- `kb_build.py`: `python -X utf8 -I kb_build.py add <points.json>` merges a set's points (it refuses any point whose quote
  is not in the saved captions near its time), then rebuilds KB.md; with no argument it only re-checks and rebuilds.

The topics: basics, buying vs selling, strike selection, expiry and contract choice, time of day, premium and theta,
greeks, volatility, option chain and OI, entry timing, stop loss, targets and exits, trailing, position sizing and
capital, risk management, costs and brokers, mistakes to avoid, discipline and psychology, indicators and settings,
candles and price action, trend and market regime, recovery after losses, tools.

The points are what the speakers say, rules of thumb and claims as taught. They are NOT tested facts: only the
"measured" section reports results, and a short backtest is not proof of an edge. The quotes need the Trading Video
Lab's saved captions (`youtube-video-explainer-reviewed/evidence`, local only) to be re-checked.
