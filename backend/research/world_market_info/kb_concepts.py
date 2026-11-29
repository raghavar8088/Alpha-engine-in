"""World Market Info (BTC) - knowledge articles of the curated knowledge base (28 Nov 2026).

An article explains one area of the taxonomy in plain words and names the sub-topics it covers (`topics`), the claims
it rests on and its sources. It never states more than those claims and sources support; where the base has no
source for part of a topic, `gaps` says so and the page shows it. The base is a curated starting point, not an
exhaustive account of bitcoin, and nothing in it predicts prices."""

R = {"status": "reviewed", "verified_at": "2026-11-28", "by": "researcher (World Market Info build)"}


def con(id, category, title, summary, body, topics, claims=(), sources=(), gaps=(), tags=()):
    return {"id": f"con.{id}", "asset": "BTC", "category": category, "title": title, "summary": summary,
            "body": "\n\n".join(body), "topics": list(topics), "claim_ids": [f"clm.{c}" for c in claims],
            "source_ids": list(sources), "gaps": list(gaps), "tags": list(tags), "review": R}


CONCEPTS = [
    # ===== A. foundations ========================================================================================
    con("how-bitcoin-works", "foundations", "How bitcoin works: signatures, blocks and proof of work",
        "Ownership is a chain of digital signatures; nodes accept the history with the most proof of work; a balance is a "
        "set of unspent outputs.",
        ["A bitcoin is not an entry in a bank's ledger. The whitepaper defines an electronic coin as a chain of digital "
         "signatures: an owner transfers it by signing a hash of the previous transaction and the next owner's public key. "
         "Whoever can produce a valid signature controls the coins.",
         "Which history counts is decided by proof of work. Miners bundle transactions into blocks and search for a hash "
         "below a target; nodes treat the chain with the most accumulated work as the valid record. To rewrite a past "
         "payment an attacker must redo that block and every later one and overtake the honest chain; the paper shows "
         "the chance of catching up falls exponentially with each block, which is why confirmations matter.",
         "The difficulty retargets so that blocks arrive about every ten minutes: Bitcoin Core's main-network parameters "
         "set a two-week target timespan and a ten-minute spacing. More hash rate speeds blocks up only until the next "
         "retarget.",
         "A wallet's balance is a set of unspent transaction outputs (UTXOs). An output is spent whole and any surplus "
         "comes back as change, so nine small deposits are nine coins, which cost more to spend later than one."],
        ["foundations.utxo_nodes_consensus", "foundations.pow_mining"],
        claims=["ownership-chain-of-signatures", "longest-chain-pow", "difficulty-retarget", "utxo-model"],
        sources=["src.bitcoin-whitepaper", "src.bitcoin-core-chainparams", "src.bitcoin-devguide-transactions",
                 "yt.bBC-nXj3Ng4", "yt.0_5wb5agLqE"],
        gaps=["node software versions, network propagation and soft-fork history are not covered",
              "hash-rate data is not collected by this module"],
        tags=["blockchain", "proof of work", "utxo", "consensus"]),
    con("supply-halvings-miners", "foundations", "Supply, halvings and what miners earn",
        "New coins enter only as the block subsidy, which halves every 210,000 blocks; total issuance converges to just "
        "under 21 million BTC.",
        ["Miners are paid by the first transaction in each block, which creates new coins (the subsidy), plus the fees "
         "of the transactions they include. The subsidy halves every 210,000 blocks, about every four years: 50 BTC at "
         "the start, 3.125 BTC since block 840,000 on 20 April 2024. Summed, issuance converges to 20,999,999.9769 BTC, "
         "with the last fractions projected around 2140.",
         "Because block times vary, a halving's date is known only to within weeks, but it is known years ahead. The "
         "familiar argument that a halving raises the price 'if demand holds' is a supply-and-demand interpretation, not "
         "an observed law: issuance after 2024 is under 1% a year, and only four halvings have happened, each in a "
         "different market.",
         "Numbers in older explainers go out of date at each halving. 'The block reward is 12.5 BTC' was true from July "
         "2016 to May 2020; the base marks such statements as outdated rather than deleting them."],
        ["foundations.supply_halvings", "onchain.miners"],
        claims=["halving-every-210000", "supply-cap", "halving-history", "reward-12-5-outdated", "halving-price-argument",
                "difficulty-retarget", "fees-by-size"],
        sources=["src.bitcoin-core-chainparams", "src.bitcoin-wiki-controlled-supply", "src.bitcoin-whitepaper",
                 "yt.Ye9ckbN_lqc"],
        gaps=["miner revenue, hash price and miner selling are not measured here (no data source configured); only the "
              "issuance mechanics are covered"],
        tags=["halving", "supply", "miners", "21 million"]),
    con("fees-and-settlement", "foundations", "On-chain fees and settlement",
        "On-chain fees are paid by a transaction's size in bytes, not by the amount sent; they matter for moving coins, "
        "not for trading a perpetual.",
        ["A transaction pays a fee for its size in bytes. When blocks are full, users bid fees up to be included sooner, "
         "and a transaction with many inputs (many small UTXOs) costs more than one with a single input.",
         "Settlement is probabilistic: each block added on top of a payment makes reversing it harder, which is why the "
         "whitepaper asks how long a recipient must wait before being sure the payment cannot be changed.",
         "None of this touches a perpetual-futures trade on Delta India, which settles in USD on the venue's books. It "
         "matters only when coins move to or from a venue or a wallet."],
        ["foundations.fees_mempool"],
        claims=["fees-by-size", "longest-chain-pow", "utxo-model", "holding-vs-derivatives"],
        sources=["src.bitcoin-devguide-transactions", "src.bitcoin-whitepaper", "yt.0_5wb5agLqE"],
        gaps=["mempool congestion and fee-rate history are not collected; how many confirmations a given venue requires "
              "is not covered"],
        tags=["fees", "mempool", "confirmations"]),
    con("custody-and-derivatives", "foundations", "Holding bitcoin versus trading bitcoin derivatives",
        "Self-custody removes venue risk and adds key-management risk; a perpetual gives price exposure without owning a "
        "coin and adds margin, funding and liquidation.",
        ["Whoever holds the keys controls the coins. Coins left on a trading venue are a claim on that venue: in FTX's "
         "case the SEC alleged customer funds were diverted to an affiliate. Self-custody removes that counterparty risk "
         "but makes the holder responsible for keys and wallet management.",
         "A perpetual or dated future gives price exposure with no coin moving on-chain. Delta India's BTCUSD perpetual "
         "is quoted, settled and margined in US dollars on the venue's books. The position carries leverage, a funding "
         "payment every eight hours and a liquidation price; holding spot carries none of these.",
         "So the two answer different questions: spot holding is about custody, a derivative position about margin and "
         "the venue's rules. This module covers the second for the configured venue."],
        ["foundations.custody", "foundations.holding_vs_derivatives"],
        claims=["exchange-custody-counterparty", "holding-vs-derivatives", "usd-settled-contract", "delta-funding-schedule",
                "liquidation-distance"],
        sources=["src.sec-ftx", "src.delta-products-api", "yt.0_5wb5agLqE", "yt.5vW7hX6k5ho"],
        gaps=["wallet types (hardware, multisig) and insurance of custodial balances are not covered"],
        tags=["custody", "counterparty", "derivatives"]),
    # ===== B. market structure =====================================================================================
    con("instruments-venues-participants", "market_structure", "Instruments, venues and who trades",
        "BTC trades as spot, dated futures, perpetual futures and options, on many centralised and decentralised venues; "
        "perpetuals carry most of the turnover.",
        ["Spot is the coin itself. A dated future agrees a price for a later date and converges to spot at expiry. A "
         "perpetual never expires: a funding payment between longs and shorts keeps it near the spot index. An option "
         "gives the right, not the obligation, to buy or sell, and its exposure changes with price (its delta).",
         "Perpetuals dominate derivatives turnover: CoinGecko's July 2022 video put 24-hour perpetual volume above $126 "
         "billion against about $5 billion for dated futures, and a16z says the top ten centralised exchanges processed "
         "over $86 trillion in 2025. Both are interested parties, and reported volumes on some venues include wash "
         "trading, so treat the numbers as orders of magnitude.",
         "The sources describe the roles involved without measuring them: market makers quote both sides, arbitrageurs "
         "close gaps between venues and between perpetual and spot, hedgers run cash-and-carry trades that are long spot "
         "and short futures, institutions reach BTC through spot ETFs since January 2024, and retail traders use the "
         "same venues. Decentralised venues run perpetuals on-chain against an index price."],
        ["market_structure.instruments", "market_structure.venues", "market_structure.participants"],
        claims=["perpetual-no-expiry-funding", "perps-dominate-volume", "basis-converges", "option-delta",
                "fragmented-price-discovery", "spot-etf-approval", "perp-deviations-larger"],
        sources=["src.he-manela-perps", "src.makarov-schoar", "src.sec-spot-etp-statement", "yt.NFMqEgKpigM",
                 "yt.5vW7hX6k5ho", "yt.Udi8iWZAVg0", "yt.Q57JUq0O1bk"],
        gaps=["no measured breakdown of who trades (participant shares) is available to this module",
              "decentralised venues are mentioned, not analysed"],
        tags=["spot", "perpetual", "futures", "options", "venues"]),
    con("fragmented-liquidity", "market_structure", "Fragmented liquidity and venue-specific prices",
        "Bitcoin trades on many venues at once; their prices differ, sometimes by a lot, and mixing venues' data silently "
        "changes results.",
        ["In 2017-18 there were large, recurring price gaps between exchanges, much larger across countries (capital "
         "controls) than within them, while a common component of signed order flow explained about 80% of bitcoin's "
         "returns. Price discovery happens across venues, not on one book.",
         "For this module that means one rule: Delta India's BTCUSD is the measured series, and other venues' data never "
         "stand in for it. The reference series (XAUTUSD) is on the same venue. Where an analysis would need several "
         "venues, it is listed as unavailable rather than built from mixed data."],
        ["market_structure.fragmentation"],
        claims=["fragmented-price-discovery", "order-flow-common-component", "three-prices"],
        sources=["src.makarov-schoar", "src.delta-market-data-api"],
        gaps=["no cross-venue price data is collected (by design); arbitrage conditions after 2018 are not measured"],
        tags=["fragmentation", "arbitrage", "venues"]),
    con("prices-on-a-venue", "market_structure", "Last, mark and index prices; quote and settlement currency",
        "A venue shows several prices: the last trade, a mark (fair) price used for liquidations and funding, and a spot "
        "index averaged from other exchanges.",
        ["On Delta India the last traded price is where BTCUSD last traded. The mark price is a fair price that drives "
         "liquidations and funding: a position is liquidated when the mark price reaches its liquidation price, not when "
         "the last price touches it. The spot index (.DEXBTUSD) is computed by averaging prices from several spot "
         "exchanges. Stop orders can trigger on any of the three.",
         "A wick in the last price that the mark price does not follow will not liquidate a position, but it can trigger "
         "a stop set to trigger on the last price. Which price a rule uses is part of the rule.",
         "Delta India's BTCUSD is quoted, settled and margined in US dollars by its live metadata. The venue's contract "
         "page showed INR as the 'Margin & Effective Settlement Currency' in a table that names no product, possibly a "
         "display currency; the base records the two as a dispute rather than choosing one. Sizes are in contracts of "
         "0.001 BTC, so code must convert units explicitly."],
        ["market_structure.price_types", "market_structure.quote_settlement"],
        claims=["three-prices", "usd-settled-contract", "delta-units-pitfalls", "delta-btcusd-spec"],
        sources=["src.delta-api-docs", "src.delta-products-api", "src.delta-userguide-liquidation", "src.delta-contracts-page",
                 "src.internal-delta-data-cutover"],
        gaps=["the index's constituent exchanges and weights were not in the documentation read"],
        tags=["mark price", "index price", "last price", "settlement"]),
    con("spread-depth-slippage", "market_structure", "Spread, depth, order types and slippage",
        "A market order pays the spread and takes the taker fee; a limit order may not fill; slippage and fees decide most "
        "short-horizon results.",
        ["A market order crosses the spread and fills against resting orders, paying the taker fee (0.05% plus 18% GST "
         "on Delta India). A limit order rests on the book, pays the maker fee (0.02% plus GST) if filled, and may not "
         "fill at all. A taker round trip costs about 0.118% of notional before slippage; on one 0.001 BTC contract at "
         "$60,000 that is about $0.07.",
         "Depth decides slippage: a large order walks the book. The module records best bid and ask with their sizes in "
         "each ticker snapshot (every five minutes), not the full book, so it reports the quoted spread at those moments "
         "and never a historical depth profile.",
         "In this project's own studies the losses of intraday rules were mostly costs: 20 intraday crypto rules lost "
         "$168,948 net but only $3,029 before costs. Before trusting an intraday rule, compare its average gross move per "
         "trade with the round-trip cost."],
        ["market_structure.microstructure"],
        claims=["delta-cost-of-a-round-trip", "delta-fee-rates", "delta-order-types", "fees-dominate-short-horizon"],
        sources=["src.delta-fees-blog", "src.delta-products-api", "src.delta-api-docs", "src.delta-market-data-api",
                 "src.internal-crypto-intraday20"],
        gaps=["no historical order-book or trade data is stored, so market impact and queue position are not measured"],
        tags=["spread", "slippage", "order types", "fees"]),
    # ===== C. price behaviour ======================================================================================
    con("volatility-regimes-tails", "price_behavior", "Volatility regimes, jumps and drawdowns",
        "Bitcoin's volatility comes in clusters; its moves include sudden jumps; its drawdowns have been deep. This page "
        "measures all three on Delta's own bars.",
        ["Calm and turbulent periods persist: GARCH-type models, which assume that today's volatility depends on "
         "yesterday's, fit bitcoin well, and one comparison found a model with both a short-run and a long-run variance "
         "component fitted best. Recent volatility says something about near-future volatility, not about direction.",
         "Trends, ranges and the transitions between them are easier to label afterwards than in real time. This module "
         "labels regimes only with stated, reproducible rules on its own data (for example realised volatility against "
         "its own history), and shows the rule next to the result.",
         "Tails are part of the distribution, not exceptions. On Delta India's BTCUSD the October 2025 high was 126,205.5 "
         "and the lowest low since was 55,129.0 on 21 November 2026, a 56.3% fall from high to low. In March 2020 a major "
         "venue reported denial-of-service attacks during the crash, a reminder that venues can fail when moves are "
         "largest."],
        ["price_behavior.regimes", "price_behavior.vol_tails"],
        claims=["volatility-clustering", "drawdown-2025-2026", "march-2020-outage", "liquidation-cascade-mechanism"],
        sources=["src.katsiampa-garch", "src.delta-market-data-api", "src.bitmex-ddos-2020"],
        gaps=["Delta's BTCUSD traded liquidly only from March 2024, so the measured regimes cover one market period only"],
        tags=["volatility", "regimes", "drawdown", "tails"]),
    con("momentum-reversion-breakouts", "price_behavior", "Momentum, mean reversion and breakouts",
        "Weekly time-series momentum was found in early crypto data; intraday breakout and reversion rules mostly lost "
        "after costs in this project's pre-registered tests.",
        ["Research to 2018 found strong time-series momentum in cryptocurrency returns at weekly horizons, along with "
         "returns predicted by investor-attention proxies. That is evidence about an early market at weekly horizons, "
         "not about intraday rules.",
         "Breakouts are taught with filters: count a break only when most of a candle's body closes beyond the level, or "
         "require rising open interest. These are testable, but the sources do not test them. Opening-range breakouts, "
         "a core stock-trading setup, depend on an opening auction that a 24/7 perpetual lacks: in a pre-registered test "
         "of session ranges on six crypto perpetuals, 481 of 648 variants were profitable before costs and 66 after.",
         "Mean-reversion setups such as Bollinger Bands with RSI are said to fail in some regimes, but the sources do not "
         "agree which ('sideways' versus trending), and none defines the regime objectively. The base therefore records "
         "the failure condition as disputed."],
        ["price_behavior.momentum_reversion", "price_behavior.breakouts"],
        claims=["time-series-momentum-weekly", "momentum-candle-filter", "oi-breakout-claim", "orb-crypto-disputed",
                "intraday-edges-decayed", "bb-rsi-sideways"],
        sources=["src.liu-tsyvinski", "src.internal-session-lab", "yt.ZudTPpJCbbA", "yt.aGTXZ3TJNjs", "yt.QmPUp9ISuDw",
                 "yt.pCmJ8wsAS_w", "yt.c9-SIpy3dEw"],
        gaps=["failed-breakout and pullback statistics on Delta's data are left to the behaviour analyses; no published "
              "study of them was read"],
        tags=["momentum", "mean reversion", "breakout"]),
    con("squeezes-and-cascades", "price_behavior", "Squeezes and liquidation cascades",
        "Leverage turns liquidation prices into stops that cannot be moved; when many sit near the same prices, forced "
        "exits feed further forced exits.",
        ["A leveraged position is closed by the venue when the mark price reaches its liquidation price. When many traders "
         "use similar leverage around obvious levels, one forced exit moves price into the next: a cascade. A crowded "
         "side paying high funding to stay leveraged is the setting in which squeezes happen, but crowding does not say "
         "when.",
         "The 10-11 October 2025 crash, which followed the announcement of a 100% tariff on Chinese imports, is the "
         "largest recorded example: forced closures exceeded $19 billion by CoinGlass's tally. That figure is a vendor's "
         "count of what venues choose to publish, not a measured event list. A former market maker's estimate of 'two to "
         "three cascades a year' is a rough base rate without a definition.",
         "Distance to liquidation is simple arithmetic: about 1/leverage minus the maintenance margin. At 10x on Delta "
         "India's BTCUSD that is about 9.75%; at 200x, 0.25%."],
        ["price_behavior.squeezes"],
        claims=["liquidation-cascade-mechanism", "cascades-per-year", "liquidation-totals-are-tallies",
                "funding-crowding-not-timing", "liquidation-distance", "carry-large-time-varying"],
        sources=["src.news-oct-2025-liquidations", "src.bis-crypto-carry", "yt.P3rDSh187TE", "yt._Y6f7m0cQvk"],
        gaps=["Delta publishes no liquidation feed, so cascades on this venue can be seen only in price, open interest and "
              "funding, never counted"],
        tags=["squeeze", "liquidations", "cascade", "leverage"]),
    con("calendar-and-sessions", "price_behavior", "Weekdays, hours and sessions",
        "Time-of-day and weekday effects in bitcoin returns have not persisted; differences in trading activity have. "
        "This page measures both on Delta's data, in-sample.",
        ["A study of more than fifteen million observations from seven exchanges found time-specific anomalies in "
         "returns but no persistent effects across time, while trading activity differed persistently (lower in local "
         "evenings and at weekends).",
         "Popular advice says the London and New York hours carry the movement and the first minutes after an open should "
         "be skipped. A large Hindi channel gives the hours in IST for winter; UK and US daylight saving moves them by an "
         "hour, and the 'manipulation' in the first fifteen minutes is asserted, not shown.",
         "This page's hour-of-day and weekday analyses report average absolute moves and volumes on Delta's BTCUSD, with "
         "the sample size, and state that an in-sample pattern is not a forecast."],
        ["price_behavior.calendar"],
        claims=["calendar-effects-not-persistent", "golden-hours", "wait-after-release"],
        sources=["src.baur-time-of-day", "yt.t_y7c4xsBlM", "yt.4EoGjX5FrNg"],
        gaps=["no out-of-sample test of session effects on Delta's data is included"],
        tags=["time of day", "weekday", "sessions"]),
    con("timeframes", "price_behavior", "Timeframes and multi-timeframe rules",
        "The same rule can turn from gain to loss when the timeframe changes, and higher-timeframe inputs are the most "
        "common source of look-ahead.",
        ["A Supertrend stop-and-reverse rule on Delta's own BTC data made about 5,000 points on 4-hour bars and lost about "
         "16,000 points over 469 trades on 30-minute bars, before fees. Faster timeframes add trades, and every trade "
         "adds cost.",
         "Rules that read a higher timeframe ('trade 15-minute setups in the 4-hour trend') must use only bars that had "
         "closed at decision time. A script that reads the still-forming higher-timeframe bar gets future data on "
         "historical bars: TradingView calls it 'dangerously misleading'. This project's own harness had exactly this "
         "bug, and one rule went from +343% to -97% once corrected."],
        ["price_behavior.multi_timeframe"],
        claims=["supertrend-timeframe", "repainting-lookahead", "harness-leak-internal"],
        sources=["src.tradingview-repainting", "src.internal-btc-deep-backtest", "yt.JJ4xlhsj2b4"],
        tags=["timeframe", "look-ahead", "multi-timeframe"]),
    con("when-relationships-break", "price_behavior", "When normal relationships break down",
        "Correlations, valuation thresholds and edges found in one period have changed in the next; anything learned from "
        "past data comes with its sample dates.",
        ["Bitcoin's daily correlation with the S&P 500 rose from about 0.01 (2017-19) to 0.36 (2020-21), so an earlier "
         "finding that crypto had no exposure to stock factors did not hold later. On-chain valuation thresholds learned "
         "from earlier cycles did not repeat in 2021. Intraday crypto edges found in 2021 decayed by 2023 in this "
         "project's tests.",
         "Stress changes relationships fastest: high futures carry has predicted crashes, and in a crash margin calls and "
         "liquidations move markets together. The page therefore shows every measured relationship with its window and "
         "the dates it covers."],
        ["price_behavior.breakdowns"],
        claims=["btc-equity-correlation-rose", "time-series-momentum-weekly", "mvrv-z-thresholds-shift",
                "intraday-edges-decayed", "carry-large-time-varying"],
        sources=["src.imf-crypto-stocks", "src.liu-tsyvinski", "src.bis-crypto-carry", "src.internal-session-lab",
                 "yt.3DijExIkark"],
        tags=["regime change", "correlation", "decay"]),
    # ===== D. technical analysis ===================================================================================
    con("structure-and-levels", "technical_analysis", "Candles, market structure and levels",
        "Support, resistance, prior highs and lows and candle patterns are useful only once defined objectively; most "
        "teaching leaves the definitions to the chart.",
        ["Creators describe levels as zones with several touches and breakouts as closes beyond them. One filter says "
         "most of a candle's body must close beyond the level. Another method trades a 'low-effort engulfing' candle at "
         "a volume-profile level. These are reasonable descriptions, but 'several touches', 'most of the body' and "
         "'low effort' are judgement calls until a number is attached.",
         "A level picked after the fact always looks respected. The strategy cards here therefore label each rule as "
         "stated, inferred or proposed, and any level the source drew on a chart, which a transcript cannot show, is "
         "marked as chart-dependent and incomplete."],
        ["technical_analysis.structure", "technical_analysis.levels"],
        claims=["momentum-candle-filter", "champion-replication-loss", "hindsight-example-picking", "absorption-meaning"],
        sources=["yt.ZudTPpJCbbA", "yt.alB20VpBk_A", "yt.gOOeIe2lV20"],
        gaps=["no study of support/resistance on bitcoin was read; candle-pattern statistics are not covered"],
        tags=["support", "resistance", "candles", "market structure"]),
    con("indicators", "technical_analysis", "Indicators: moving averages, RSI, ATR, ADX, Bollinger, Donchian",
        "Indicators summarise past prices; each lags, and their published results depend on settings, timeframe and how "
        "fees were modelled.",
        ["Moving averages and Supertrend follow trends with a lag; RSI and Bollinger Bands measure stretch from a recent "
         "mean; ATR measures recent range; ADX measures trend strength and is used as a filter ('avoid sideways or choppy "
         "markets'). Donchian channels mark the highest high and lowest low over a window: a 50-week-high entry with a "
         "40-week-low exit on US stocks won 49% of about 600 trades with large average winners, which is classic trend "
         "following on another asset.",
         "A 'squeeze' (bands narrowing, a narrow range) marks volatility compression. Creators trade the breakout from it "
         "(a Bookmap session's 'Bollinger band squeeze breakout'), but no source here gives statistics on what follows.",
         "Published indicator results must be read with their costs. An ATR-expansion rule on BTC 1-hour bars returned "
         "+2.9% over about 400 trades with fees unstated; at Delta's taker cost, 400 round trips at full notional would "
         "have cost far more than that return. A divergence between price and an oscillator is described in the base only "
         "for an on-chain momentum oscillator (the MVRV gradient)."],
        ["technical_analysis.indicators", "technical_analysis.donchian_compression", "technical_analysis.divergence_patterns"],
        claims=["supertrend-timeframe", "atr-expansion-fee-gap", "bb-rsi-sideways", "donchian-stocks-backtest",
                "delta-cost-of-a-round-trip"],
        sources=["yt.JJ4xlhsj2b4", "yt.r-0gpBTHAKo", "yt.c9-SIpy3dEw", "yt.pCmJ8wsAS_w", "yt.r7gzyEnPTwg",
                 "yt.nFv97OxfM1A", "yt.-ZwpExnh6oM", "yt.OMVV2tD_aLg"],
        gaps=["classical chart patterns (triangles, head and shoulders) are not covered by any source read",
              "MACD is not covered by a source in the base"],
        tags=["indicators", "rsi", "atr", "adx", "bollinger", "donchian"]),
    con("vwap-and-volume-profile", "technical_analysis", "VWAP and volume profile",
        "VWAP is the volume-weighted average price over an anchor period; a volume profile shows where volume traded by "
        "price. On a 24/7 perpetual the anchor is a choice.",
        ["VWAP sums typical price times volume and divides by total volume. Teachers use it as a trend filter and as a "
         "level where large traders execute, and stress that it should not be used alone. The 'institutional "
         "execution' story comes from equities, where sessions open and close; for a perpetual that trades around the "
         "clock, the session anchor (UTC midnight, a London open) is the rule-writer's choice and must be stated.",
         "A volume profile shows where volume traded by price over a window; its 'value area' and point of control are "
         "used as levels. A replication of a trading champion's volume-profile strategy on BTC 15-minute bars over three "
         "years ended with a net loss after fees, with the champion's quarter attributed to sizing by streaks."],
        ["technical_analysis.vwap_profile"],
        claims=["vwap-confluence", "champion-replication-loss"],
        sources=["yt.SeqVUNanFeY", "yt.alB20VpBk_A"],
        gaps=["anchored VWAP is described by creators but not tested in any source read"],
        tags=["vwap", "volume profile"]),
    con("backtest-pitfalls", "technical_analysis", "Lag, repainting, hindsight and overfitting",
        "Most strategies that look good were picked after the fact, tested on future data by mistake, or are the best of "
        "many tries. Each failure has a check.",
        ["Look-ahead: a higher-timeframe value read before its bar closed is future data on historical bars. This "
         "project's own harness leaked forming 4-hour bars on 12.5% of evaluations. The check: replay with confirmed bars "
         "only and compare.",
         "Multiple testing: after hundreds of tried factors a new one needs a t-statistic above 3.0, not 2.0. In this "
         "project's 334-strategy BTC test the best t-statistic (2.84) was below the about 3.41 expected from luck alone. "
         "The check: count every variant tried and raise the bar.",
         "Hindsight and survivorship: examples chosen on past charts show hits and hide misses; leaderboards show "
         "survivors. Strategies picked here for good recent paper records made +141.5R before their picks and lost after. "
         "The check: judge only what happened after the choice.",
         "Ambiguity: an unquantified rule ('a strong candle') can be fitted to any outcome. The check: write the number "
         "down before testing."],
        ["technical_analysis.pitfalls", "risk_process.biases"],
        claims=["repainting-lookahead", "harness-leak-internal", "multiple-testing-hurdle", "btc-intraday-no-edge-after-costs",
                "hindsight-example-picking", "selection-bias-desk", "profit-claims-not-evidence", "atr-expansion-fee-gap"],
        sources=["src.tradingview-repainting", "src.harvey-liu-zhu", "src.internal-btc-deep-backtest",
                 "src.internal-bitcoin-desk-review"],
        tags=["look-ahead", "overfitting", "survivorship", "selection bias"]),
    # ===== E. liquidity and order flow =============================================================================
    con("order-book-and-aggression", "order_flow", "Order books, aggressive orders, heatmaps and their limits",
        "Aggressive buyers lift the ask and aggressive sellers hit the bid; the visible book shows what was displayed, not "
        "what anyone intends to trade.",
        ["Order-flow traders classify trades as buyer- or seller-initiated: aggressive buyers buy the ask, aggressive "
         "sellers sell the bid. Footprint charts show that split per price level; heatmaps show resting liquidity over "
         "time. Across exchanges in 2017-18 the common part of signed order flow explained about 80% of bitcoin's returns.",
         "Visible orders are not proof of intent. Spoofing, bidding or offering with the intent to cancel before "
         "execution, is prohibited in US futures markets precisely because displayed size can be pulled. Crypto venues "
         "outside that jurisdiction police it under their own rules, or not at all.",
         "Delta publishes level-2 book and trade channels; this module stores only five-minute snapshots of best bid, best "
         "ask and their sizes. It therefore reports no historical depth imbalance, footprint or heatmap."],
        ["order_flow.book", "order_flow.aggression", "order_flow.footprint_heatmap", "order_flow.book_limits",
         "order_flow.intent"],
        claims=["visible-book-not-intent", "order-flow-common-component", "absorption-meaning"],
        sources=["src.cftc-spoofing-guidance", "src.makarov-schoar", "src.bookmap-content", "src.delta-api-docs",
                 "yt.gOOeIe2lV20", "yt.-ZwpExnh6oM"],
        gaps=["no historical order-book or trade tape is stored, so imbalance studies on Delta's book are unavailable"],
        tags=["order book", "order flow", "spoofing", "heatmap"]),
    con("cvd-and-absorption", "order_flow", "Volume delta, CVD, absorption and exhaustion",
        "Volume delta counts aggressive buys minus sells; absorption is the reading that heavy aggression met large passive "
        "orders without moving price. Both need trade-by-trade data.",
        ["Volume delta is aggressive buy volume minus aggressive sell volume in a bar; cumulative volume delta (CVD) adds "
         "it up. It needs every trade with its aggressor side, and OHLCV bars do not carry that, so a 'CVD' built from "
         "candles is an estimate.",
         "Absorption is an inference: aggression hits a level but price does not move, so large passive orders are assumed "
         "to be taking the other side. Teachers use it only at levels that already matter. Exhaustion is the opposite "
         "reading: aggression fades after a move.",
         "This module stores no historical trade tape, so it shows CVD and absorption as unavailable instead of "
         "estimating them."],
        ["order_flow.cvd", "order_flow.absorption"],
        claims=["cvd-needs-trades", "absorption-meaning", "visible-book-not-intent"],
        sources=["yt.gOOeIe2lV20", "src.bookmap-content"],
        gaps=["liquidity replenishment (iceberg refills) is not covered by any source read"],
        tags=["cvd", "volume delta", "absorption"]),
    con("liquidation-data", "order_flow", "Estimated liquidation levels versus reported liquidations",
        "A 'liquidation map' estimates where leverage might sit; a reported liquidation is an event a venue published. "
        "Delta publishes neither as data.",
        ["Liquidation heatmaps are models: they guess where positions were opened and at what leverage, and draw where "
         "those would be liquidated. Reported liquidation totals are vendors' tallies of what venues publish. Neither is "
         "a complete record.",
         "Delta's websocket refused a liquidations subscription when this project's engines moved onto its data, so "
         "liquidation-based strategies were switched off. On this venue, liquidations can only be inferred from price, "
         "open interest and funding together, and this module never presents such an inference as a count."],
        ["order_flow.liquidations"],
        claims=["no-liquidation-feed", "liquidation-totals-are-tallies", "liquidation-cascade-mechanism"],
        sources=["src.internal-delta-data-cutover", "src.news-oct-2025-liquidations", "yt.P3rDSh187TE"],
        tags=["liquidations", "data availability"]),
    # ===== F. derivatives ==========================================================================================
    con("funding", "derivatives", "Funding rates: who pays, when, and in what units",
        "Funding is a payment between longs and shorts that keeps a perpetual near spot. On Delta India it is quoted in "
        "percent per eight hours and settles at 00:00, 08:00 and 16:00 UTC.",
        ["When the perpetual trades above the index, funding is positive and longs pay shorts; below it, shorts pay longs. "
         "The venue keeps none of it: funding is exchanged between traders.",
         "Delta India settles funding three times a day, at 05:30, 13:30 and 21:30 IST (00:00, 08:00 and 16:00 UTC). A "
         "position open at a snapshot pays or receives the full eight hours, however briefly it was held; a trade opened "
         "and closed between snapshots pays none. Delta's help article calls funding 'continuous'. The India video, a "
         "second creator and the product's 28,800-second interval agree on the snapshots, and the base records the "
         "difference.",
         "Units matter. Delta quotes funding as a percent per interval (0.0038% when read on 28 November 2026), so an "
         "annual figure multiplies by 1,095; reading the number as a decimal is a 100-fold error. Other venues use "
         "other intervals (Kraken Futures every four hours, dYdX hourly but quoted per eight hours), so series from "
         "different venues are not comparable without conversion.",
         "Extreme funding shows a crowded side paying to stay leveraged. That raises squeeze risk but does not time it, "
         "and 'negative funding marked the lows' is a hindsight pattern shown on chosen charts. Capturing funding with "
         "long spot and short perpetual reduces risk but does not remove it."],
        ["derivatives.funding", "delta_venue.funding_fees"],
        claims=["funding-direction", "funding-no-venue-fee", "delta-funding-schedule", "funding-units",
                "funding-interval-varies", "funding-crowding-not-timing", "negative-funding-marked-lows",
                "funding-capture-not-riskless", "delta-fee-rates"],
        sources=["src.delta-funding-article", "src.delta-products-api", "src.delta-india-funding-schedule",
                 "src.delta-market-data-api", "src.he-manela-perps", "yt.niZe_NiMkBQ", "yt.kD9TaX_FKhE",
                 "yt.yvHa_VQkLvY", "yt.MMjR_LRhfK0", "yt.Ks4G77CJMlE", "yt.GiYEAfJd24E"],
        gaps=["Delta's funding formula (premium and interest components) was not in the sources read; the clamp value is "
              "taken from the metadata only"],
        tags=["funding", "perpetual", "delta"]),
    con("open-interest", "derivatives", "Open interest and what it can and cannot say",
        "Open interest counts open contracts. Every long has a short, so rising open interest is not bullish by itself.",
        ["Open interest rises when new positions open and falls when positions close or are liquidated. Price up with "
         "open interest up means new leverage on both sides; price up with open interest down means positions closing. "
         "Neither says who is right.",
         "'Real breakouts come with rising open interest' is a creator's rule that the source does not test. Delta's "
         "candle endpoint answers OI:BTCUSD (open interest in BTC), so this module collects the venue's own open-interest "
         "history and can test such rules on it."],
        ["derivatives.open_interest"],
        claims=["open-interest-definition", "oi-breakout-claim", "delta-oi-candles"],
        sources=["src.delta-market-data-api", "yt.aGTXZ3TJNjs", "yt.GiYEAfJd24E"],
        tags=["open interest"]),
    con("basis-and-carry", "derivatives", "Basis, carry and the term structure",
        "A dated future's premium over spot shrinks to zero at expiry; crypto carry has been large and time-varying, and "
        "high carry has preceded crashes.",
        ["The basis is the future's price minus spot. It converges to zero at expiry, so a cash-and-carry trade (long "
         "spot, short the future) earns it without price exposure, but it needs margin on the short leg, carries venue "
         "risk, and the basis can turn negative in fast crashes.",
         "Crypto carry has reached 60% a year, averaging above 10%, driven by demand for leverage from trend-chasing "
         "traders and scarce arbitrage capital, and a high carry predicted crashes. Perpetual prices deviate from "
         "no-arbitrage values more in crypto than in currency markets, and an implied arbitrage strategy earned high "
         "Sharpe ratios before costs at retail scale."],
        ["derivatives.basis"],
        claims=["basis-converges", "carry-large-time-varying", "perp-deviations-larger", "funding-capture-not-riskless"],
        sources=["src.bis-crypto-carry", "src.he-manela-perps", "yt.Udi8iWZAVg0"],
        gaps=["Delta's dated futures and their term structure are not collected; only the perpetual's mark basis appears "
              "in ticker snapshots"],
        tags=["basis", "carry", "term structure"]),
    con("margin-leverage-liquidation", "derivatives", "Margin, leverage, liquidation, insurance and auto-deleveraging",
        "Leverage sets the margin blocked, not the risk; the venue liquidates at the mark price; an insurance fund and "
        "auto-deleveraging share what liquidation cannot cover.",
        ["Initial margin is one over the leverage; maintenance margin is the floor below which the venue takes the "
         "position over. On Delta India's BTCUSD the maintenance margin is 0.25% of position value at the base tier and "
         "rises for larger positions, so the distance to liquidation is about 1/leverage minus 0.25%: about 9.75% at 10x "
         "and 0.25% at 200x. (Delta's general user guide uses a 0.5% example that differs from the India metadata.)",
         "Delta India offers cross, isolated and portfolio margin; the mode applies to the whole account and changes only "
         "with no open position or order. Under cross margin one losing position can draw on the whole balance.",
         "At liquidation the engine takes the position over at its bankruptcy price and works it out. Losses within a "
         "threshold are covered by the insurance fund (seen only in a search result for Delta India); beyond it, "
         "auto-deleveraging reduces profitable opposite positions. Even a winning trade can be cut in an extreme move.",
         "Risk is set by size and stop: size = amount at risk / stop distance. The stop must sit well inside the "
         "liquidation price."],
        ["derivatives.margin_liquidation", "delta_venue.margin_rules"],
        claims=["liquidation-distance", "delta-maintenance-margin", "delta-margin-modes", "delta-liquidation-process",
                "size-from-stop", "low-leverage-rules"],
        sources=["src.delta-products-api", "src.delta-userguide-liquidation", "src.delta-userguide-margin",
                 "src.delta-india-insurance-fund", "yt._Y6f7m0cQvk", "yt.P3rDSh187TE"],
        gaps=["Delta India's full risk-limit tiers were not read; the insurance-fund threshold needs the help article "
              "itself"],
        tags=["margin", "leverage", "liquidation", "adl"]),
    con("options-and-volatility", "derivatives", "Options: delta, implied volatility and conditional hedges",
        "An option's delta is its price change for a $1 move in BTC; DVOL is the 30-day implied volatility of BTC options; "
        "volatility trades depend on the path, not only the end price.",
        ["Calls have deltas from 0 to 1, puts from 0 to -1, at-the-money about plus or minus 0.5; a seller's delta is the "
         "opposite of the buyer's. Futures and spot are delta-one.",
         "DVOL, Deribit's index, is the 30-day annualised implied volatility of BTC options; divided by the square root of "
         "365 it gives an expected daily move. Implied volatility is what options price in; realised volatility is what "
         "happens. The profit of a volatility trade depends on the path of the price (gamma and theta), and the obvious "
         "trade in volatility futures often carries a high cost.",
         "Protecting a short straddle with stop-limit orders that buy far out-of-the-money options only on a big move is "
         "a conditional hedge: in a gap a stop-limit can trigger without filling. On this project's own desk a stop was "
         "refused because the fill had already passed it."],
        ["derivatives.options"],
        claims=["option-delta", "dvol-definition", "vol-trades-path-dependent", "stop-limit-protection-gap"],
        sources=["src.deribit-dvol", "yt.Q57JUq0O1bk", "yt.4LMvh-ZhrL8", "yt.WD_1jKtU5VU", "yt.OnsOQ5MtuSo",
                 "src.internal-bitcoin-desk-review"],
        gaps=["skew, term structure and expiry effects are not measured (no options data is collected)",
              "put/call ratios, max pain and other inferred positioning are not covered by any source read"],
        tags=["options", "greeks", "implied volatility", "dvol"]),
    # ===== G. on-chain =============================================================================================
    con("onchain-valuation", "onchain", "Realised cap, realised price, MVRV and holder cohorts",
        "Realised metrics value each coin at the price when it last moved. They describe the market's cost basis; they "
        "are context, not timing signals, and need a paid provider here.",
        ["Realised capitalisation values every coin at the price at which it last moved; long-dormant coins carry almost "
         "no realised value. Divided by supply, it gives the realised price, an approximate aggregate cost basis. MVRV "
         "compares market value with realised value. Cohort versions split holders, for example short-term holders, "
         "whose realised price is their average acquisition price.",
         "In hindsight the MVRV Z-score marked fairly clear cycle bottoms and somewhat clear tops, but the 'tops near 10' "
         "of earlier cycles did not repeat in 2021: thresholds learned from four cycles shift. Analysts also warn that "
         "on-chain data can be moved by wallet shuffling without economic meaning.",
         "No on-chain provider is configured for this module (Glassnode's API needs a Professional plan). These metrics "
         "appear as unavailable, with their definitions documented."],
        ["onchain.realized_metrics", "onchain.cohorts"],
        claims=["realized-cap-definition", "sth-realized-price", "mvrv-z-thresholds-shift", "onchain-manipulable",
                "onchain-access-gap"],
        sources=["src.glassnode-realized-cap", "src.glassnode-api", "yt.GgDLdZPAX8I", "yt.3DijExIkark", "yt.OMVV2tD_aLg"],
        gaps=["SOPR and coin-age (coin days destroyed) metrics are not covered by a source read"],
        tags=["realized cap", "mvrv", "cohorts", "on-chain"]),
    con("onchain-data-quality", "onchain", "Exchange flows, entity labels and revisions",
        "Exchange-flow metrics depend on address labels; labels and late data revise past values; a backtest must use "
        "the values that were published at the time.",
        ["Exchange inflows, outflows and balances are estimates: a provider labels addresses as belonging to an exchange "
         "and counts transfers between labelled and unlabelled ones. New labels change the past, so an 'exchange outflow' "
         "history can differ from what was shown at the time.",
         "Glassnode documents why the latest datapoints change: block confirmations, out-of-order block timestamps, late "
         "exchange data, retrospective corrections, refined methods and new address labels. Bitcoin data converges in "
         "about two hours but can change later. A backtest that uses today's revised series uses information nobody had.",
         "Providers differ in clustering and labels, so the same metric from two providers is not the same series."],
        ["onchain.exchange_flows", "onchain.entity_uncertainty", "onchain.revisions"],
        claims=["onchain-revisions", "entity-labels-revise", "onchain-access-gap", "onchain-manipulable"],
        sources=["src.glassnode-finalization", "src.glassnode-api"],
        gaps=["active addresses, transaction counts and transfer volume are not covered by a source read",
              "no exchange-flow data is collected"],
        tags=["exchange flows", "labels", "revisions", "point in time"]),
    # ===== H. macro ================================================================================================
    con("macro-calendar", "macro", "Rates, inflation and the release calendar",
        "Scheduled US releases (FOMC decisions, CPI at 08:30 ET) are known in advance; their content is learned only at "
        "release, and an event study must keep the two apart.",
        ["The Federal Reserve publishes its meeting calendar ahead: in 2026, 27-28 January, 17-18 March, 28-29 April, "
         "16-17 June, 28-29 July, 15-16 September, 27-28 October and 8-9 December. Each date stays tentative until "
         "confirmed at the previous meeting. US CPI comes out monthly at 08:30 ET (the November 2026 report on 10 December "
         "2026), which is 19:00 IST in US winter and 18:00 IST in US summer.",
         "A trading educator advises watching the first 15 to 30 minutes after an FOMC, CPI or PPI release before taking "
         "a setup; the rule is untested here. The page's event study measures BTC's moves on Delta around these "
         "scheduled times, labelled in-sample."],
        ["macro.policy"],
        claims=["fomc-2026-calendar", "cpi-release-time", "wait-after-release"],
        sources=["src.fed-fomc-calendar", "src.bls-cpi-schedule", "yt.4EoGjX5FrNg"],
        gaps=["employment reports and their schedule are not in the base; no rates data are collected"],
        tags=["fomc", "cpi", "event risk", "calendar"]),
    con("cross-asset-correlation", "macro", "Equities, gold, the dollar and changing correlations",
        "BTC's link to equities rose after 2020; deleveraging episodes that start elsewhere, such as the August 2024 carry "
        "unwind, reach crypto.",
        ["The IMF measured bitcoin's daily correlation with the S&P 500 at about 0.01 in 2017-19 and 0.36 in 2020-21. "
         "Earlier research had found no exposure to stock-market factors, but that sample ended in 2018.",
         "In early August 2024 leveraged positions in stocks and currencies were unwound, foreign-exchange carry trades "
         "among them, amplifying the reaction to weak US data; markets then stabilised quickly. Crypto's largest moves "
         "can start outside crypto.",
         "On the configured venue, the page computes BTC's rolling correlation with Delta's tokenised-gold perpetual "
         "(XAUTUSD), a reference series on the same venue that is labelled as such. It is not COMEX gold and not a "
         "dollar or yields series."],
        ["macro.cross_assets", "macro.correlations"],
        claims=["btc-equity-correlation-rose", "aug-2024-deleveraging", "time-series-momentum-weekly"],
        sources=["src.imf-crypto-stocks", "src.bis-aug-2024", "src.liu-tsyvinski", "src.delta-market-data-api"],
        gaps=["no US dollar index, Treasury yield or equity index data is collected (no configured provider)"],
        tags=["correlation", "equities", "gold", "carry trade"]),
    con("etf-and-institutions", "macro", "Spot ETFs and institutional participation",
        "US spot bitcoin ETPs were approved on 10 January 2024; flows are reported by issuers and news, and coincide with "
        "price moves without proving cause.",
        ["After the D.C. Circuit's ruling in Grayscale's case, the SEC approved the listing and trading of spot bitcoin "
         "ETP shares on 10 January 2024, stating that it did not approve or endorse bitcoin. Delta's BTCUSD book was "
         "still nearly empty then, so the case study measures the event on Delta's mark price, which follows the spot "
         "index.",
         "ETF flows are reported daily by issuers and aggregated by news outlets. One report put net outflows at around "
         "$1.9 billion during the November 2026 sell-off. A flow series moving with price is consistent with several "
         "explanations, and this module holds no issuer flow data to test them."],
        ["macro.etf"],
        claims=["spot-etf-approval", "etf-outflows-nov-2026"],
        sources=["src.sec-spot-etp-statement", "src.news-nov-2026-bear", "yt.u7OmaxXsaBc"],
        gaps=["ETF holdings and daily flows are not collected"],
        tags=["etf", "institutions", "flows"]),
    con("stablecoins-and-shocks", "macro", "Stablecoins, venue failures and other shocks",
        "Stablecoins carry bank and reserve risk; venues can fail or be found to have misused funds; such shocks spread "
        "across crypto.",
        ["In May 2022 the algorithmic stablecoin UST lost its dollar peg and its sister tokens fell close to zero; the SEC "
         "later charged its issuer with fraud. In March 2023 Circle could not withdraw $3.3 billion, about 8% of USDC's "
         "reserves, from the failed Silicon Valley Bank; USDC traded as low as 86 cents before recovering once "
         "redemptions resumed. Every price quoted in a stablecoin moves with its peg.",
         "Venue risk is separate: the SEC alleged that FTX customer funds were diverted to an affiliate (November 2022), "
         "and in March 2020 a major derivatives venue reported denial-of-service attacks during the crash.",
         "The case studies on this page separate what was knowable when each shock began from what was learned "
         "afterwards."],
        ["macro.stablecoins", "macro.shocks"],
        claims=["usdc-depeg-2023", "terra-collapse", "exchange-custody-counterparty", "march-2020-outage"],
        sources=["src.fed-svb-stablecoins", "src.news-usdc-svb", "src.sec-terraform", "src.sec-ftx", "src.bitmex-ddos-2020"],
        gaps=["stablecoin supply data and regulatory timelines beyond these cases are not collected; geopolitical "
              "events appear only where a case study needs them"],
        tags=["stablecoin", "de-peg", "venue risk", "regulation"]),
    # ===== I. process and risk =====================================================================================
    con("sizing-stops-expectancy", "risk_process", "Position size, stops, expectancy and losing streaks",
        "Size comes from the stop: size = risk / stop distance. Expectancy combines win rate and payoff; losing streaks "
        "are normal and per-trade risk decides survival.",
        ["Choose the amount at risk first, then the stop where the idea is wrong; the size follows. Leverage changes only "
         "the margin blocked, and the stop must sit well inside the liquidation price.",
         "Expectancy per trade is the win rate times the average win minus the loss rate times the average loss. A system "
         "can win less than half the time and still be positive: the stock Donchian test won 49% of trades, with average "
         "wins far larger than average losses. That only holds if the stated payoffs survive costs.",
         "Streak arithmetic: after ten straight full losses an account keeps about 90% at 1% risk a trade, 60% at 5% and "
         "35% at 10%. A former market maker's defence against cascades adds leverage of three times or less, a "
         "liquidation price far from obvious liquidity, and a check of funding and open interest before sizing."],
        ["risk_process.sizing", "risk_process.stops", "risk_process.expectancy"],
        claims=["size-from-stop", "losing-streak-arithmetic", "liquidation-distance", "low-leverage-rules",
                "donchian-stocks-backtest", "stop-limit-protection-gap"],
        sources=["yt._Y6f7m0cQvk", "yt.P3rDSh187TE", "yt.r7gzyEnPTwg"],
        gaps=["formal risk-of-ruin models are not covered beyond streak arithmetic"],
        tags=["position sizing", "stops", "expectancy", "drawdown"]),
    con("costs", "risk_process", "Fees, spreads, slippage and funding",
        "On Delta India a taker round trip costs about 0.118% of notional before slippage and funding; short-horizon rules "
        "rarely clear it.",
        ["Delta India charges 0.02% maker and 0.05% taker on notional (not on margin), plus 18% GST: about 0.047% for a "
         "maker round trip and 0.118% for a taker one. Funding is paid or received at each 8-hour snapshot the position "
         "is open, and slippage comes on top. Promotions, such as a time-limited waiver of closing fees, expire and are "
         "not used in cost models here.",
         "Fees decide short horizons. Twenty intraday crypto rules lost $168,948 net but only $3,029 before costs; the "
         "live bitcoin desk's 207 closed trades made $4.25 before fees and paid $14.01 in fees. A backtest that does not "
         "state its fee model cannot be compared with one that does."],
        ["risk_process.costs"],
        claims=["delta-cost-of-a-round-trip", "delta-fee-rates", "fees-dominate-short-horizon", "atr-expansion-fee-gap",
                "delta-funding-promotion", "delta-funding-schedule"],
        sources=["src.delta-fees-blog", "src.delta-products-api", "src.internal-crypto-intraday20",
                 "src.internal-bitcoin-desk-review", "yt._Y6f7m0cQvk"],
        tags=["fees", "gst", "slippage", "funding"]),
    con("operational-risk", "risk_process", "Outages, stale data and refused orders",
        "Venues, data pipelines and order paths fail under stress; a desk needs plans for each, not only for price risk.",
        ["Venues fail when moves are largest: BitMEX reported denial-of-service attacks during the March 2020 crash. "
         "Pipelines fail too: this project's data host filled its disk and its database stayed down for about 18.5 hours "
         "(23 November 2026). A ticker field on Delta lagged by a day while another was current, which is why every value "
         "here carries its own timestamp.",
         "Order paths fail: on 28 November 2026 the bitcoin desk switched itself off when the venue refused a stop that "
         "was already on the wrong side of the fill. Unit mistakes (contracts versus BTC, percent versus decimal) fail "
         "silently. Every widget on this page therefore shows its source, retrieval time and freshness, and missing data "
         "appear as missing."],
        ["risk_process.operational"],
        claims=["operational-risk-venues", "march-2020-outage", "delta-units-pitfalls", "stop-limit-protection-gap"],
        sources=["src.bitmex-ddos-2020", "src.internal-box-disk-full", "src.internal-bitcoin-desk-review",
                 "src.delta-market-data-api", "src.internal-delta-data-cutover"],
        tags=["operational risk", "outages", "stale data"]),
    # ===== J. Delta-specific ======================================================================================
    con("delta-venue-and-contract", "delta_venue", "Delta Exchange India: the BTCUSD contract, orders and API",
        "BTCUSD on Delta India is a USD-settled perpetual of 0.001 BTC per contract with a 0.5 USD tick; orders, triggers, "
        "rate limits and data history are documented here as read on 28 November 2026.",
        ["The configured venue is Delta Exchange India (api.india.delta.exchange; the global API URL does not work for "
         "India accounts). BTCUSD is product 27, launched 18 December 2023: one contract is 0.001 BTC, the tick is 0.5 "
         "USD, quoting, settlement and margin are in USD, default leverage is up to 200x at the base tier, the price band "
         "is 5% and the spot index is .DEXBTUSD. At $60,000 one contract is about $60 of notional.",
         "Orders are limit or market; stop orders are stop-loss or take-profit (liquidation orders are generated by the "
         "system); stops trigger on the mark price, the last traded price or the spot index. Delta's TradingView template "
         "trails a stop a set distance from the best price since entry; with activation on, trailing starts after a set "
         "move, and the trail distance must be smaller than that threshold.",
         "The REST quota is 20,000 units per fixed five-minute window, with a separate limit of 500 operations a second "
         "per product. BTCUSD candles begin on 29 December 2023, but the book was nearly empty until March 2024 (single-price "
         "bars, near-zero volume), so analyses start on 23 March 2024; the same endpoint answers MARK:, FUNDING: "
         "and OI: series. Sizes are in contracts and funding is in percent.",
         "Specifications change. The module re-reads the product metadata daily and keeps every distinct version with its "
         "date, never hard-coding fees, intervals or limits."],
        ["delta_venue.venue", "delta_venue.contracts", "delta_venue.ticks_units", "delta_venue.orders", "delta_venue.api"],
        claims=["delta-btcusd-spec", "delta-order-types", "delta-trailing-stop", "delta-rate-limits", "delta-history-depth",
                "delta-oi-candles", "delta-units-pitfalls", "three-prices", "delta-fee-rates"],
        sources=["src.delta-products-api", "src.delta-api-docs", "src.delta-market-data-api", "src.delta-contracts-page",
                 "yt._Y6f7m0cQvk", "yt.tmOFycLjrA0", "yt.zyAgy0jxN4c"],
        gaps=["minimum order size and quantity increments beyond one contract were not stated in the parts read"],
        tags=["delta", "btcusd", "contract", "api", "orders"]),
]
