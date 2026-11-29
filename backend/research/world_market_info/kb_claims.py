"""World Market Info (BTC) - claims of the curated knowledge base (28 Nov 2026).

Each claim has ONE evidence class, its scope, its assumptions and limits, and the exact places it comes from. Three
judgements are kept apart: the source's authority (per evidence item), how faithfully the claim was extracted
(per evidence item) and how strong the evidence is overall (per claim). Several sources repeating one claim do not
make it stronger unless they are independent: `independence` says when they are not."""

R = {"status": "reviewed", "verified_at": "2026-11-28", "by": "researcher (World Market Info build)"}
NC = {"status": "needs_check", "verified_at": "2026-11-28", "by": "researcher: part of the evidence was seen only in search results"}


def ts(s):
    p = [int(x) for x in s.split(":")]
    return p[0] * 60 + p[1] if len(p) == 2 else p[0] * 3600 + p[1] * 60 + p[2]


def E(source_id, locator, excerpt=None, stance="supports", authority="primary", extraction="verbatim"):
    d = {"source_id": source_id, "locator": locator, "stance": stance, "authority": authority, "extraction": extraction}
    if excerpt:
        d["excerpt"] = excerpt
    return d


def Y(video_id, at, excerpt=None, stance="supports", authority="secondary", extraction="verbatim"):
    """Evidence from a stored video at a timestamp."""
    d = E(f"yt.{video_id}", at, excerpt, stance, authority, extraction)
    d["at_s"] = ts(at)
    return d


def clm(id, category, cls, text, explanation, evidence, strength, scope=None, assumptions=(), limitations=(), tags=(),
        independence=None, review=R):
    sc = {"asset": "BTC"}
    sc.update(scope or {})
    d = {"id": id, "asset": "BTC", "category": category, "class": cls, "text": text, "explanation": explanation,
         "evidence": evidence, "strength": strength, "scope": sc, "assumptions": list(assumptions),
         "limitations": list(limitations), "tags": list(tags), "review": review}
    if independence:
        d["independence"] = independence
    return d


F, O, CC, H, I, D, OUT, IE = ("documented_fact", "empirical_observation", "creator_claim", "research_hypothesis",
                              "interpretation", "disputed", "outdated", "insufficient_evidence")
WP, DLT, DPR, DMD = "src.bitcoin-whitepaper", "src.delta-api-docs", "src.delta-products-api", "src.delta-market-data-api"

CLAIMS = [
    # ===== A. foundations ========================================================================================
    clm("clm.ownership-chain-of-signatures", "foundations", F,
        "A bitcoin is defined by a chain of digital signatures: each owner transfers it by signing a hash of the previous "
        "transaction and the next owner's public key.",
        "Ownership is not an account balance kept by a bank: whoever can produce a valid signature controls the coins.",
        [E(WP, "§2 Transactions, p.2", "We define an electronic coin as a chain of digital signatures."),
         Y("bBC-nXj3Ng4", "09:53", "The history of transactions is the currency.", authority="tertiary", extraction="close_paraphrase")],
        "strong", tags=["signatures", "ownership"], independence="the video explains the paper's design; not independent"),
    clm("clm.longest-chain-pow", "foundations", F,
        "Nodes accept the chain with the most proof-of-work as the valid history; changing a past block means redoing its "
        "work and all later blocks and outpacing the honest majority, and a slower attacker's chance falls exponentially "
        "with each new block.",
        "Why confirmations matter: each block added on top makes reversing a payment much harder.",
        [E(WP, "§4 Proof-of-Work, p.3", "The majority decision is represented by the longest chain, which has the greatest "
                                       "proof-of-work effort invested in it."),
         E(WP, "§11 Calculations, p.7", "Given our assumption that p > q, the probability drops exponentially as the number "
                                        "of blocks the attacker has to catch up with increases."),
         Y("bBC-nXj3Ng4", "20:58", "unless she has close to 50% of the computing resources among all of the miners", authority="tertiary")],
        "strong", tags=["proof of work", "longest chain", "confirmations"]),
    clm("clm.difficulty-retarget", "foundations", F,
        "Mining difficulty adjusts so blocks arrive about every 10 minutes, retargeting over a two-week timespan (2,016 "
        "blocks).",
        "A rise in hash rate speeds blocks up only until the next retarget; issuance stays near schedule.",
        [E("src.bitcoin-core-chainparams", "CMainParams", "consensus.nPowTargetTimespan = 14 * 24 * 60 * 60; // two weeks"),
         E("src.bitcoin-core-chainparams", "CMainParams", "consensus.nPowTargetSpacing = 10 * 60;"),
         E(WP, "§4 Proof-of-Work, p.3", "the proof-of-work difficulty is determined by a moving average targeting an average "
                                       "number of blocks per hour.")],
        "strong", assumptions=["2,016 blocks = two weeks / ten minutes (the code states the timespan and spacing)"],
        tags=["difficulty", "hash rate"]),
    clm("clm.halving-every-210000", "foundations", F,
        "The block subsidy halves every 210,000 blocks, about every four years.",
        "Issuance falls in steps; the step dates are known years ahead (within weeks), so a halving is a scheduled event.",
        [E("src.bitcoin-core-chainparams", "CMainParams", "consensus.nSubsidyHalvingInterval = 210000;"),
         E("src.bitcoin-wiki-controlled-supply", "Currency with Finite Supply", "with a 50% reduction every 210,000 blocks",
           authority="secondary"),
         Y("Ye9ckbN_lqc", "01:26", "miners' rewards are cut in half for every 210,000 blocks", authority="tertiary")],
        "strong", tags=["halving", "supply"]),
    clm("clm.supply-cap", "foundations", F,
        "Total issuance converges to 20,999,999.9769 BTC - just under 21 million - with the last fractions issued around "
        "2140.", "The cap follows from the halving schedule and integer satoshi rounding, not from a separate rule.",
        [E("src.bitcoin-wiki-controlled-supply", "Projected Bitcoins Long Term", "total 20,999,999.9769 BTC", authority="secondary"),
         Y("Ye9ckbN_lqc", "00:50", "the total supply of Bitcoin is capped at 21 million coins", authority="tertiary",
           extraction="verbatim")],
        "strong", limitations=["the 2140 date is a projection that depends on block times"], tags=["21 million", "supply"]),
    clm("clm.halving-history", "foundations", F,
        "Halvings so far: block 210,000 (28 Nov 2012, to 25 BTC), 420,000 (9 Jul 2016, to 12.5), 630,000 (11 May 2020, to "
        "6.25) and 840,000 (20 Apr 2024, to 3.125 BTC); the next is at block 1,050,000.",
        "Only the 2024 halving falls inside Delta India's BTCUSD history (liquid from March 2024).",
        [E("src.bitcoin-wiki-controlled-supply", "Projected Bitcoins Short Term", "Block 840,000 (2024-04-20): reward 3.125 BTC",
           authority="secondary", extraction="close_paraphrase")],
        "moderate", limitations=["one secondary source; dates are UTC block dates"], tags=["halving", "history"]),
    clm("clm.reward-12-5-outdated", "foundations", OUT,
        "'The block reward is 12.5 BTC' - true from July 2016 to May 2020 - is out of date: it is 3.125 BTC since April 2024.",
        "Older explainers keep circulating; their numbers need dating before use.",
        [Y("bBC-nXj3Ng4", "22:56", "right now, the reward is 12.5 Bitcoin per block", stance="context", authority="tertiary"),
         E("src.bitcoin-wiki-controlled-supply", "Projected Bitcoins Short Term", "Block 840,000 (2024-04-20): reward 3.125 BTC",
           stance="contradicts", authority="secondary", extraction="close_paraphrase")],
        "strong", tags=["outdated", "halving"]),
    clm("clm.halving-price-argument", "foundations", I,
        "'A halving raises the price if demand holds' is a supply-and-demand argument, not an observed law: issuance "
        "after 2024 is under 1% a year, and the halving date is public years in advance.",
        "Whatever a halving does to price has to happen through expectations of a known event; the 2024 halving is a case "
        "study on this page.",
        [Y("Ye9ckbN_lqc", "02:07", "the Bitcoin halving tends to result in increased bitcoin prices if demand increases or remains constant",
           stance="context", authority="tertiary"),
         E("src.bitcoin-core-chainparams", "CMainParams", "consensus.nSubsidyHalvingInterval = 210000;", stance="context")],
        "weak", limitations=["three earlier halvings are too few to estimate an effect; each fell in a different market"],
        tags=["halving", "price"]),
    clm("clm.utxo-model", "foundations", F,
        "A balance is a set of unspent transaction outputs (UTXOs); an output is spent in full, with any surplus returned "
        "as change.", "Nine 0.1 BTC deposits are nine coins, not one: spending them costs more in fees and links them.",
        [E("src.bitcoin-devguide-transactions", "The Parts Of A Transaction", "Each output then waits as an Unspent Transaction "
                                                                            "Output (UTXO) until a later input spends it."),
         E("src.bitcoin-devguide-transactions", "Transaction Fees And Change", "Change outputs are regular outputs which spend "
                                                                              "the surplus satoshis from the UTXOs back to the spender."),
         Y("0_5wb5agLqE", "02:26", "there's a fundamental difference between depositing 0.9 Bitcoin into your wallet in one "
                                   "transaction and depositing 0.1 Bitcoin into your wallet nine times", authority="secondary")],
        "strong", tags=["utxo", "change"]),
    clm("clm.fees-by-size", "foundations", F,
        "Transaction fees are paid by the transaction's size in bytes, not by the amount sent; when blocks are full, users "
        "bid fees up to get in sooner.",
        "On-chain costs matter for moving coins to and from a venue, not for trading a perpetual.",
        [E("src.bitcoin-devguide-transactions", "Transaction Fees And Change", "Transactions pay fees based on the total byte "
                                                                              "size of the signed transaction."),
         E(WP, "§6 Incentive, p.4", "The incentive can also be funded with transaction fees.")],
        "strong", limitations=["fee-market dynamics (mempool congestion) are not measured in this module"], tags=["fees", "mempool"]),
    clm("clm.exchange-custody-counterparty", "foundations", F,
        "Coins left on a trading venue are a claim on that venue: in FTX's case the SEC alleged customer funds were diverted "
        "to its affiliate Alameda Research.",
        "Holding BTC in self-custody removes venue risk but adds key-management risk; trading on a venue (including "
        "Delta's margin) keeps counterparty risk.",
        [E("src.sec-ftx", "press release 2022-219", "the undisclosed diversion of FTX customers’ funds to Alameda Research LLC"),
         Y("0_5wb5agLqE", "00:07", "when you hold your Bitcoin in self-custody no one is responsible for maintaining your wallet but you",
           stance="context", authority="secondary", extraction="verbatim")],
        "strong", limitations=["allegations at the time of the release; the case's outcome is not covered here"],
        tags=["custody", "counterparty", "ftx"]),
    clm("clm.holding-vs-derivatives", "foundations", F,
        "A perpetual or futures contract gives price exposure without owning any bitcoin: no coin moves on-chain, but the "
        "position carries margin, leverage, funding and liquidation.",
        "A BTCUSD perpetual on Delta India is a USD-settled contract on Delta's books.",
        [Y("5vW7hX6k5ho", "00:40", "Crypto derivatives therefore derive their value from cryptocurrencies.", authority="tertiary"),
         E(DPR, "result.description", "Bitcoin Perpetual futures, quoted, settled & margined in US Dollar",
           extraction="verbatim")],
        "strong", tags=["derivatives", "custody"]),
    # ===== B. market structure ===================================================================================
    clm("clm.perpetual-no-expiry-funding", "market_structure", F,
        "Perpetual futures never expire; a periodic funding payment between longs and shorts keeps their price near the "
        "spot index instead of an expiry.",
        "This is why a perpetual can be held indefinitely and why holding one costs (or earns) funding.",
        [E("src.he-manela-perps", "abstract", "long investors periodically pay shorts a funding rate proportional to this difference"),
         E("src.delta-funding-article", "article", "Funding is the primary mechanism which tethers price of a perpetual contract to spot."),
         Y("NFMqEgKpigM", "02:17", "The funding rate is a periodic payment between long positions and short positions."),
         Y("yvHa_VQkLvY", "02:13", "encourage the price of the perpetual futures contract to stay near the underlying spot price",
           authority="primary")],
        "strong", tags=["perpetual", "funding"]),
    clm("clm.perps-dominate-volume", "market_structure", O,
        "Perpetuals carry most crypto derivatives turnover: CoinGecko showed about $126B of daily perpetual volume against "
        "$5B for dated futures (mid-2022); a16z says the top 10 centralised exchanges processed over $86 trillion of volume in 2025.",
        "Most price discovery in BTC derivatives happens on perpetuals, whose funding and liquidations shape short-term moves.",
        [Y("5vW7hX6k5ho", "06:31", "the 24 hour volume of perpetuals was over $126 billion compared to Futures’ $5billion"),
         Y("NFMqEgKpigM", "00:06", "The top ... 10 centralized exchanges alone processed over $86 trillion in trading volume")],
        "weak", limitations=["single-date or annual figures from parties with an interest (a data aggregator, an investor); "
                             "reported volumes include wash trading on some venues"],
        tags=["perpetual", "volume"], independence="two interested sources, different dates"),
    clm("clm.fragmented-price-discovery", "market_structure", O,
        "Bitcoin trades on many venues at once: there have been large, recurring cross-venue price gaps, much larger "
        "across countries than within them, while a common component of order flow explained about 80% of price changes.",
        "A venue's own price (Delta's last, mark, index) can differ from others'; mixing venues' data silently changes results.",
        [E("src.makarov-schoar", "abstract", "Cryptocurrency markets exhibit periods of large, recurrent arbitrage opportunities across exchanges."),
         E("src.makarov-schoar", "abstract", "The common component explains 80% of bitcoin returns.")],
        "moderate", scope={"period": "2017-2018"}, limitations=["sample 2017-18; arbitrage capital and venues have changed"],
        tags=["fragmentation", "arbitrage", "venues"]),
    clm("clm.three-prices", "market_structure", F,
        "Delta uses three prices: the last traded price, the mark (fair) price used for liquidations and funding, and the "
        "spot index (.DEXBTUSD), an average of prices on several exchanges; stop orders can trigger on mark, last traded "
        "or spot index.",
        "A wick on Delta's last price may not touch the mark price: which one a stop or liquidation uses changes outcomes.",
        [E(DLT, "Symbology", "MARK: Contract_Symbol (MARK:BTCUSD)"),
         E(DLT, "Symbology", "and are computed by averaging prices from multiple exchanges."),
         E(DLT, "Orders > Place Order", "stop_trigger_method: mark_price, last_traded_price, spot_price"),
         E("src.delta-userguide-liquidation", "Liquidation", "A position goes into liquidation when Mark Price reaches the "
                                                              "Liquidation Price of the position."),
         E(DPR, "result.funding_method", "mark_price"), E(DPR, "result.spot_index.symbol", ".DEXBTUSD")],
        "strong", scope={"venue": "Delta India"}, limitations=["the index's constituent exchanges were not listed in the metadata read"],
        tags=["mark price", "index price", "triggers"]),
    clm("clm.usd-settled-contract", "market_structure", D,
        "Delta India's BTCUSD perpetual is quoted, settled and margined in US dollars by its live metadata; the venue's "
        "contract page - whose numbers did not render for the reader and whose table names no product - shows INR as the "
        "'Margin & Effective Settlement Currency'.",
        "The live metadata (USD) is what the API and the desks use; the INR label may be a display currency on the page.",
        [E(DPR, "result.description", "Bitcoin Perpetual futures, quoted, settled & margined in US Dollar"),
         E("src.delta-contracts-page", "contract fields (table not labelled with a product)",
           "Margin & Effective Settlement Currency: INR", stance="contradicts")],
        "moderate", scope={"venue": "Delta India"}, limitations=["the contracts page did not load its values for an automated reader"],
        tags=["settlement", "usd", "inr"]),
    clm("clm.delta-cost-of-a-round-trip", "market_structure", F,
        "A taker round trip on Delta India costs about 0.118% of notional (0.05% a side plus 18% GST), a maker round trip "
        "about 0.047%, before any slippage or funding.",
        "On a 1-contract BTC trade (0.001 BTC, about $60 at $60,000) a taker round trip is about $0.07: a tight stop can "
        "risk less than the fees.",
        [E("src.delta-fees-blog", "fees", "The base fees on Delta Exchange for futures is 0.02% for makers and 0.05% for takers."),
         E("src.delta-fees-blog", "GST", "a stated fee of 0.05% effectively becomes ~0.059% after tax"),
         E(DPR, "result.maker_commission_rate / taker_commission_rate", "0.0002 / 0.0005")],
        "strong", scope={"venue": "Delta India"},
        assumptions=["the round trip is two fills of the same size; volume tiers lower fees",
                     "the $0.07 example: 0.001 BTC x $60,000 x 0.118% = $0.071"],
        tags=["fees", "gst", "costs"]),
    # ===== C. price behaviour =====================================================================================
    clm("clm.volatility-clustering", "price_behavior", O,
        "Bitcoin's volatility clusters: calm and turbulent periods persist, and GARCH-type models with both a short-run "
        "and a long-run variance component fit its returns better than simple ones.",
        "Recent volatility is informative about near-future volatility (not about direction); this page measures it on "
        "Delta's data.",
        [E("src.katsiampa-garch", "abstract", "It is found that the best model is the AR-CGARCH model,"),
         E("src.katsiampa-garch", "abstract", "highlighting the significance of including both a short-run and a long-run "
                                              "component of the conditional variance.")],
        "moderate", scope={"period": "to 2016 (paper)"},
        limitations=["read through the abstract; one model comparison on an early sample, with Gaussian errors"],
        tags=["volatility", "clustering"]),
    clm("clm.time-series-momentum-weekly", "price_behavior", O,
        "In the 2011-2018 sample, cryptocurrency returns showed strong time-series momentum and were predicted by "
        "investor-attention proxies, with no exposure to most stock, currency or commodity factors.",
        "Momentum was found at weekly horizons in an early market; it is not evidence for intraday rules.",
        [E("src.liu-tsyvinski", "abstract", "there is a strong time-series momentum effect"),
         E("src.liu-tsyvinski", "abstract", "proxies for investor attention strongly forecast cryptocurrency returns")],
        "moderate", scope={"period": "2011-2018", "timeframe": "weekly"},
        limitations=["pre-ETF, pre-institutional sample; later correlation with equities rose (clm.btc-equity-correlation-rose)"],
        tags=["momentum", "factors"]),
    clm("clm.intraday-edges-decayed", "price_behavior", O,
        "In a pre-registered search of 880 intraday rules on six crypto perpetuals (2021 to Oct 2026, Delta's costs), "
        "one passed the 2021-23 discovery stage and it failed the unseen 2024-25 hold-out; opening-range breakouts were "
        "mostly profitable before costs (481 of 648) but rarely after (66).",
        "Intraday BTC patterns that look good gross mostly disappear after taker fees; edges were larger in 2021 and decayed.",
        [E("src.internal-session-lab", "research note, summary", "1 eligible in 2021-23, it FAILED the unseen 2024-Sep 2025 hold-out (-$12.5k)"),
         E("src.internal-session-lab", "research note, result", "ORB 481/648 gross-positive but 66 net-positive")],
        "moderate", scope={"timeframe": "intraday (1-minute data)", "period": "2021-2026", "venue": "Binance data, Delta costs"},
        limitations=["another venue's prices (Binance USDT-M)", "one project's study"], tags=["intraday", "orb", "hold-out"]),
    clm("clm.btc-intraday-no-edge-after-costs", "price_behavior", O,
        "334 OHLCV strategies on Binance BTC 1-minute data (2017-2026) with Delta's costs: the best t-statistic (2.84) was "
        "below the ~3.41 expected from luck alone, and the train-picked top 10 went from +47% to -4.9% out of sample.",
        "A strategy's best backtest out of hundreds is expected to look good by chance; out of sample is the test.",
        [E("src.internal-btc-deep-backtest", "research note, result", "best full-period t 2.84 vs ~3.41 expected max under null"),
         E("src.internal-btc-deep-backtest", "research note, result", "Same rule on 2018-22 only: top 10 +47.1% -> -4.9% in 2023-26")],
        "moderate", scope={"venue": "Binance spot data, Delta India costs", "period": "2017-08 to 2026-10"},
        limitations=["other venue's prices; funding from monthly files only"], tags=["backtest", "multiple testing", "no edge"]),
    clm("clm.calendar-effects-not-persistent", "price_behavior", O,
        "Bitcoin shows time-of-day and day-of-week patterns in returns in some samples, but they have not persisted over "
        "time; volume patterns are clearer.",
        "Calendar anomalies in returns are weak evidence for trading; this page measures hour and weekday effects on "
        "Delta's own data, in-sample.",
        [E("src.baur-time-of-day", "abstract", "we find time-specific anomalies in returns but no persistent effects across time"),
         E("src.baur-time-of-day", "abstract", "we find persistent differences in trading activity across all exchanges")],
        "moderate", scope={"period": "to 2018 (paper)"}, limitations=["read through the abstract"], tags=["calendar", "time of day"]),
    clm("clm.golden-hours", "price_behavior", CC,
        "A large Hindi channel says the London and New York hours (in IST, about 1:45-2:45 PM, 6:45-7:45 PM and from 8:45 "
        "PM in winter) carry the volume and movement, the Asia session is thin, and the first 15 minutes after an open "
        "should be skipped.", "Testable: this page's hour-of-day analysis measures movement by hour on Delta's BTCUSD.",
        [Y("t_y7c4xsBlM", "05:36", "hamane shuroo ke 15 minat chhor denaa hai", authority="secondary"),
         Y("t_y7c4xsBlM", "07:13", "6:45 ke baad aap raat ke 10:30 tak tred kar sakate ho", authority="secondary")],
        "weak", scope={"timeframe": "intraday", "venue": "Delta India"},
        limitations=["winter IST times: UK/US daylight saving moves them an hour", "'manipulation' in the first 15 minutes is asserted, not shown"],
        tags=["time of day", "sessions", "hindi"]),
    clm("clm.liquidation-cascade-mechanism", "price_behavior", O,
        "Leverage turns liquidation prices into stops that cannot be moved; when many such levels sit near the same "
        "obvious prices, forced exits push price into further forced exits - a liquidation cascade.",
        "Cascades explain sudden large moves; forced closures in the 10-11 Oct 2025 crash exceeded $19 billion by "
        "CoinGlass's tally.",
        [Y("P3rDSh187TE", "05:28", "your liquidation price is a stop-loss that is not adjustable unless if you add more equity to your account"),
         E("src.news-oct-2025-liquidations", "article", "with total forced closures reaching over $19 billion according to data "
                                                       "from Coinglass", authority="secondary"),
         E("src.bis-crypto-carry", "abstract", "risky due to spikes in margins and liquidations amid drawdowns")],
        "moderate", limitations=["aggregated liquidation totals are vendor reconstructions and undercount"],
        tags=["liquidations", "cascade", "leverage"]),
    clm("clm.cascades-per-year", "price_behavior", CC,
        "'Bitcoin sees two to three liquidation cascades a year' (a former market maker's estimate).",
        "A rough base rate, not a measured one.", [Y("P3rDSh187TE", "02:43", "you see two to three of these events per year, typically")],
        "weak", limitations=["no definition of a cascade and no count given"], tags=["liquidations", "base rate"]),
    clm("clm.liquidation-totals-are-tallies", "price_behavior", I,
        "Market-wide liquidation totals are a data vendor's tally of what venues choose to publish, not measured events: "
        "for 10-11 Oct 2025 the most cited figure is CoinGlass's 'over $19 billion', and Delta India publishes no "
        "liquidation feed at all.",
        "Treat aggregated liquidation numbers as estimates with unknown coverage, never as a venue's record.",
        [E("src.news-oct-2025-liquidations", "article", "with total forced closures reaching over $19 billion according to data "
                                                       "from Coinglass", authority="secondary"),
         E("src.internal-delta-data-cutover", "engineering note", "Delta refuses the subscription (`subscription forbidden on "
                                                                  "this invalid channel`) and has no equivalent.")],
        "moderate", tags=["liquidations", "data quality"]),
    clm("clm.march-2020-outage", "price_behavior", O,
        "During the March 2020 crash BitMEX reported two DDoS attacks (02:16 and 12:56 UTC on 13 March) - venues can fail "
        "exactly when prices move most.", "Operational risk is highest in tail events; a desk must survive venue outages.",
        [E("src.bitmex-ddos-2020", "announcement (search summary)", "two DDoS attacks at 02:16 UTC and 12:56 UTC, 13 March 2020",
           extraction="summary")],
        "moderate", scope={"period": "March 2020", "venue": "BitMEX"}, tags=["outage", "march 2020"], review=NC),
    clm("clm.drawdown-2025-2026", "price_behavior", O,
        "On Delta India's BTCUSD daily bars the October 2025 high was 126,205.5 (6 Oct 2025) and the lowest low since is "
        "55,129.0 (21 Nov 2026): a 56.3% fall from high to low. On daily closes the deepest fall was 53.0% (124,628.0 on "
        "6 Oct 2025 to 58,611.5 on 30 Jun 2026).",
        "Deep drawdowns recur. The lowest close came in June 2026 and the lowest wick in November: which one a statistic "
        "uses changes the answer.",
        [E(DMD, "1d candles BTCUSD 2025-09-01..2026-11-28, read 28 Nov 2026", "high 126205.5 on 2025-10-06; lowest low after it "
            "55129.0 on 2026-11-21; close 124628.0 on 2025-10-06; lowest close after it 58611.5 on 2026-06-30"),
         E(DMD, "1d candles MARK:BTCUSD, same window", "high 126186.96581292 on 2025-10-06; lowest low after it 55131.89164439 on 2026-11-21"),
         E("src.news-oct-2025-ath", "article", "Bitcoin's price hit a new all-time high above $125,000 early Sunday morning",
           stance="context", authority="secondary"),
         E("src.news-nov-2026-bear", "article", "Bitcoin peaked near $126,000 in October 2025, which puts the current price close "
                                               "to 50% below that high.", stance="context", authority="secondary")],
        "strong", scope={"venue": "Delta India", "instrument": "BTCUSD", "period": "Oct 2025 - Nov 2026", "timeframe": "1d (UTC days)"},
        limitations=["one venue's prices: other venues' highs and lows differ by a few hundred dollars",
                     "the drawdown is still open: a later low would deepen it"],
        tags=["drawdown", "bear market", "measured"]),
    # ===== D. technical analysis ===================================================================================
    clm("clm.repainting-lookahead", "technical_analysis", F,
        "A script that reads a higher timeframe with look-ahead on and no offset gets future data on historical bars "
        "('dangerously misleading'); only confirmed bars avoid it.",
        "Backtests that use the still-forming higher-timeframe bar look better than anything tradable.",
        [E("src.tradingview-repainting", "Future leak with request.security()", "will return data from the future on historical bars, "
                                                                                "which is dangerously misleading")],
        "strong", tags=["repainting", "look-ahead"]),
    clm("clm.harness-leak-internal", "technical_analysis", O,
        "This project's own crypto backtest harness evaluated rules on context 3.5 hours stale and included still-forming "
        "4-hour bars with their final values on 12.5% of evaluations; one rule went from +343% (harness) to -97% (corrected).",
        "Look-ahead is a common, silent bug; corrected replays and truncation tests are required before trusting results.",
        [E("src.internal-btc-deep-backtest", "research note, summary", "the engine's backtest harness evaluates on 3h30m-stale context"),
         E("src.internal-btc-deep-backtest", "research note, engine finding 2", "4h closes after the entry on 12.5% of evaluations."),
         E("src.internal-btc-deep-backtest", "research note, engine finding 2", "Close_High_Range_ADX_Long +343% harness vs -97% corrected.")],
        "strong", tags=["look-ahead", "backtest bugs", "internal"]),
    clm("clm.supertrend-timeframe", "technical_analysis", O,
        "A Supertrend stop-and-reverse on Delta's own BTC data made about +5,000 points on 4-hour bars (few trades) and "
        "lost about 16,000 points over 469 trades on 30-minute bars - before fees.",
        "The same rule can flip from gain to loss with the timeframe; faster timeframes add trades and therefore costs.",
        [Y("JJ4xlhsj2b4", "13:22", "after taking nearly 469 trades you have entered with a negative of 16,000 points"),
         Y("JJ4xlhsj2b4", "10:59", "the data in delta is from December of 2023")],
        "weak", scope={"venue": "Delta India data", "period": "2024-2025", "timeframe": "4h vs 30m"},
        limitations=["one creator's test, P&L in points without fees or slippage", "parameters in the linked code, not read"],
        tags=["supertrend", "timeframe", "backtest"]),
    clm("clm.atr-expansion-fee-gap", "technical_analysis", I,
        "A creator's ATR-expansion rule on BTC 1-hour bars returned +2.9% over about 400 trades (Jan-Sep 2026) with fees "
        "unstated; at Delta's taker cost (0.118% a round trip) 400 round trips at full account notional would cost about "
        "47% of the account, so the result depends entirely on how fees and size were modelled.",
        "Always read a backtest's fee model before its return.",
        [Y("r-0gpBTHAKo", "05:06", "we came from $10,000 to 10,292", authority="secondary"),
         E("src.delta-fees-blog", "GST", "a stated fee of 0.05% effectively becomes ~0.059% after tax", stance="context")],
        "moderate", assumptions=["full-notional sizing (the video does not say); risk-based sizing would cost less"],
        tags=["fees", "backtest reading", "atr"]),
    clm("clm.champion-replication-loss", "technical_analysis", O,
        "A replication of a trading champion's volume-profile + 'low-effort engulfing' strategy on BTC (15-minute bars, "
        "three years, 142 trades) ended with a net loss after fees; the replicator attributes the champion's 104% quarter "
        "to position sizing by streaks.",
        "A champion's result is one draw: the same entries can lose; sizing and luck matter.",
        [Y("alB20VpBk_A", "00:16", "142 treds aae aur ant men net rijalt los aaphtar phees", authority="secondary")],
        "weak", scope={"timeframe": "15m", "period": "about 2023-2026"},
        limitations=["the full trade table is behind a paid club; one replication"], tags=["replication", "fees", "volume profile"]),
    clm("clm.momentum-candle-filter", "technical_analysis", CC,
        "'Count a breakout only if most of the candle's body closes beyond the level (or three candles do)' is said to "
        "avoid false breakouts.", "A plausible filter that is not tested in the source; it moves the entry later.",
        [Y("ZudTPpJCbbA", "03:41", "the majority of the body would have had to be crossing the resistance level")],
        "weak", limitations=["'majority' is not quantified; no results"], tags=["breakout", "false breakout"]),
    clm("clm.bb-rsi-sideways", "technical_analysis", D,
        "A popular Bollinger + RSI mean-reversion video says the setup fails in sideways markets; reversion setups are "
        "usually expected to fail in strong trends instead.",
        "Shows how a strategy's stated failure condition needs an objective definition before testing.",
        [Y("pCmJ8wsAS_w", "04:17", "Where this strategy has its faults is when the market is moving sideways."),
         Y("c9-SIpy3dEw", "02:57", "This helps us avoid trading in sideways or choppy markets.", stance="context")],
        "weak", limitations=["neither source defines 'sideways' objectively"], tags=["mean reversion", "regime"]),
    clm("clm.donchian-stocks-backtest", "technical_analysis", CC,
        "A Donchian 50-week-high / 40-week-low system on Russell 1000 stocks: about 600 trades, 49% winners, average win "
        "62%, average loss 12% (the creator's backtest, a paid broker influencer).",
        "Classic trend following: few large winners pay for many small losers; stocks, weekly, not BTC.",
        [Y("r7gzyEnPTwg", "00:46", "out of the 600 trades placed the average profit was over 62% and the average loss was under 12%")],
        "weak", scope={"asset": "US stocks", "timeframe": "weekly"}, limitations=["period, costs and survivorship not stated"],
        tags=["donchian", "trend following"]),
    clm("clm.vwap-confluence", "technical_analysis", CC,
        "VWAP is said to work as a trend filter and a level where large traders execute, used only with other levels.",
        "The institutional-execution story is plausible for equities; for a 24/7 perpetual the session anchor is a choice.",
        [Y("SeqVUNanFeY", "00:42", "typical price by volume and then dividing it by the total volume"),
         Y("SeqVUNanFeY", "02:54", "it should not be used just by itself")],
        "weak", tags=["vwap"]),
    clm("clm.orb-crypto-disputed", "technical_analysis", D,
        "Opening-range breakouts are taught as a core edge for in-play stocks; on crypto (no opening bell) session-anchored "
        "ranges were mostly gross-positive but rarely net-positive in this project's pre-registered test.",
        "The stock ORB story depends on an opening auction and news catalysts that BTC lacks.",
        [Y("QmPUp9ISuDw", "02:09", "this strategy absolutely must be applied to in-play stocks only", stance="context"),
         Y("t_y7c4xsBlM", "15:26", "jo hamaaraa nekst kaindal koee bhee kaindal usake oopar klojing degee to ham baay karane kee pojeeshan lenge"),
         E("src.internal-session-lab", "research note, result", "ORB 481/648 gross-positive but 66 net-positive", stance="contradicts")],
        "moderate", scope={"timeframe": "intraday"}, tags=["orb", "sessions", "disputed"]),
    # ===== E. liquidity and order flow ============================================================================
    clm("clm.absorption-meaning", "order_flow", I,
        "'Absorption' is the order-flow reading that aggressive buying or selling hits a level without moving price, "
        "inferred to mean large passive orders are taking the other side.",
        "An inference about who is trading, from what the tape shows; useful only at levels that already matter (per its "
        "teachers).",
        [Y("gOOeIe2lV20", "07:49", "aggression doesn't always equal movement, and that's where we get into absorption"),
         Y("gOOeIe2lV20", "09:42", "If I see absorption somewhere in the middle of nowhere and not at my key level, I'm not taking the trade.")],
        "weak", tags=["absorption", "order flow"]),
    clm("clm.visible-book-not-intent", "order_flow", F,
        "Visible orders do not prove an intent to trade: spoofing - bidding or offering with the intent to cancel before "
        "execution - is a recognised and prohibited practice in US futures markets.",
        "A large resting order on a heatmap can be pulled; order-book observations are evidence of what was shown, not of "
        "intent.",
        [E("src.cftc-spoofing-guidance", "interpretive guidance", "bidding or offering with the intent to cancel the bid or "
                                                                  "offer before execution"),
         E("src.cftc-spoofing-guidance", "interpretive guidance", "requiring a market participant to act with some degree of "
                                                                  "intent, or scienter, beyond recklessness")],
        "strong", limitations=["crypto venues outside CFTC jurisdiction police it by their own rules, or not"],
        tags=["spoofing", "order book"]),
    clm("clm.order-flow-common-component", "order_flow", O,
        "Across exchanges, the common component of signed order flow explained about 80% of bitcoin returns (2017-18).",
        "Price moves where aggressive net flow goes - across venues, not on one book alone.",
        [E("src.makarov-schoar", "abstract", "The common component explains 80% of bitcoin returns.")],
        "moderate", scope={"period": "2017-2018"}, tags=["order flow", "price discovery"]),
    clm("clm.no-liquidation-feed", "order_flow", O,
        "Delta's public data has no liquidation feed: its websocket refused a liquidations subscription, so 'liquidation "
        "maps' shown elsewhere are vendor estimates of where leverage might sit, not reported events.",
        "This page never shows estimated liquidation levels as events.",
        [E("src.internal-delta-data-cutover", "finding", "subscription forbidden on this invalid channel"),
         Y("P3rDSh187TE", "29:00", "you even get a liquidation heat map as well", stance="context")],
        "strong", scope={"venue": "Delta India"}, tags=["liquidations", "data availability"]),
    clm("clm.cvd-needs-trades", "order_flow", I,
        "Volume delta and CVD count aggressive buys minus sells trade by trade; they cannot be reconstructed from OHLCV bars, "
        "so a CVD 'measured' from candles is an estimate.",
        "This module stores no historical trade tape, so it reports CVD as unavailable.",
        [Y("gOOeIe2lV20", "07:31", "aggressive buyers come in is they're buying the ask. And when the aggressive sellers come in, they're selling the bid",
           stance="context")],
        "moderate", tags=["cvd", "data availability"]),
    # ===== F. derivatives =============================================================================================
    clm("clm.funding-direction", "derivatives", F,
        "Positive funding (perpetual above the index) means longs pay shorts; negative funding means shorts pay longs.",
        "Funding is a cost or income on every open position at each settlement.",
        [E("src.delta-funding-article", "article", "funding tends to be positive, i.e. longs pay funding to shorts"),
         Y("MMjR_LRhfK0", "03:21", "the funding rate is said to be positive and long traders pay short traders", authority="primary"),
         Y("yvHa_VQkLvY", "02:55", "the funding rate will be negative ... shorts will pay longs", authority="primary", extraction="verbatim")],
        "strong", tags=["funding"]),
    clm("clm.funding-no-venue-fee", "derivatives", F,
        "Funding is exchanged between traders; the venue keeps none of it.",
        "Unlike trading fees, funding is zero-sum between longs and shorts.",
        [Y("niZe_NiMkBQ", "06:19", "deltaa eksachenj yaa koee bhee brokar isamen kuchh bhee phee chaarj naheen karataa hai", authority="primary"),
         Y("yvHa_VQkLvY", "05:03", "funding rate is not a fee charged by the exchange", authority="primary"),
         Y("MMjR_LRhfK0", "03:58", "exchanged solely between traders", authority="primary", extraction="verbatim")],
        "strong", tags=["funding"]),
    clm("clm.delta-funding-schedule", "derivatives", F,
        "On Delta India funding is settled at three snapshots a day - 5:30 AM, 1:30 PM and 9:30 PM IST (00:00, 08:00, 16:00 "
        "UTC): a position open at a snapshot pays or receives the full 8 hours however briefly it was held, and a trade "
        "opened and closed between snapshots pays none.",
        "Funding timing changes the cost of holding through a snapshot; a strategy test must charge it at these times.",
        [Y("niZe_NiMkBQ", "05:23", "phanding snaipashots din men teen baar lie jaate hain. 5:30 am ... 1:30 PM end 9:30 PM", authority="primary"),
         Y("kD9TaX_FKhE", "02:46", "shaam ke 9:30 ... 1:30 ... 5:30", authority="secondary"),
         E(DPR, "result.product_specs.rate_exchange_interval", "28800"),
         E("src.delta-india-funding-schedule", "search result snippet", "Going forward, the funding exchange will also take place "
                                                                        "at these times.", extraction="summary"),
         E("src.delta-funding-article", "article", "a series of continuous payments that are exchanged between longs and shorts",
           stance="contradicts", extraction="verbatim")],
        "strong", scope={"venue": "Delta India"},
        limitations=["the help-centre article (global site) calls funding 'continuous'; the India video, the second creator "
                     "and the 28,800 s interval agree on 8-hour snapshots"],
        tags=["funding", "schedule", "delta"], independence="the second creator is a Delta affiliate repeating the venue's schedule"),
    clm("clm.funding-interval-varies", "derivatives", F,
        "Funding schedules differ by venue: Kraken Futures resets every four hours, dYdX pays hourly but quotes an 8-hour "
        "rate, Delta India settles every 8 hours.",
        "Funding series of different venues are not comparable without converting to one interval.",
        [Y("yvHa_VQkLvY", "03:43", "the funding rate itself changes every four hours", authority="primary"),
         Y("MMjR_LRhfK0", "03:58", "represented as an eight-hour rate", authority="primary"),
         E(DPR, "result.product_specs.rate_exchange_interval", "28800")],
        "strong", limitations=["Kraken's statement dates from 2020; venues change schedules"], tags=["funding", "venues"]),
    clm("clm.funding-units", "derivatives", F,
        "Delta quotes funding as a percent per 8-hour interval (0.0038% when read at 15:10 UTC on 28 Nov 2026); an "
        "annualised figure multiplies by 1,095 "
        "(3 settlements x 365 days) - the product's 'annualized_funding' of 10.95 corresponds to 0.01% an interval.",
        "Reading 0.01 as a decimal instead of a percent is a 100x error.",
        [E(DPR, "result.annualized_funding", "10.95"), E(DMD, "GET /v2/tickers/BTCUSD at 2026-11-28T15:10:58Z", "funding_rate 0.0038253562824399207")],
        "strong", scope={"venue": "Delta India"}, assumptions=["annualisation assumes three settlements a day"],
        tags=["funding", "units"]),
    clm("clm.funding-crowding-not-timing", "derivatives", I,
        "Extreme positive or negative funding shows a crowded side paying to stay leveraged, which raises the risk of a "
        "squeeze or a reversal - but it does not say when.",
        "Funding is a positioning and cost measure; the dated-futures analogue (carry) predicted crashes in research.",
        [Y("Ks4G77CJMlE", "07:01", "when funding becomes a very high, okay, it can signal ... overcrowded long positions"),
         Y("P3rDSh187TE", "29:11", "It's not going to predict the exact day."),
         E("src.bis-crypto-carry", "findings", "a high crypto carry predicts future price crashes")],
        "moderate", limitations=["the BIS result is for dated-futures basis, not perpetual funding"], tags=["funding", "crowding"]),
    clm("clm.negative-funding-marked-lows", "derivatives", CC,
        "'In an uptrend, negative funding has marked the lows' - shown on past charts.",
        "Picked on past charts: the lows it missed and the negative-funding periods that preceded further falls are not shown.",
        [Y("GiYEAfJd24E", "05:44", "when we see funding go into the negative that is a very good sign")],
        "weak", limitations=["hindsight example selection; no count of hits and misses"], tags=["funding", "hindsight"]),
    clm("clm.open-interest-definition", "derivatives", F,
        "Open interest counts open contracts: it rises when new positions open and falls when they close or are liquidated; "
        "rising open interest is not bullish by itself (every long has a short).",
        "Price up with OI down means positions closing; price up with OI up means new leverage on both sides.",
        [Y("aGTXZ3TJNjs", "01:27", "It increases when new money enters, new long and short positions opening up. It decreases when positions close."),
         Y("aGTXZ3TJNjs", "03:27", "they assume rising open interest always means bullish momentum, and it doesn't")],
        "strong", tags=["open interest"]),
    clm("clm.oi-breakout-claim", "derivatives", CC,
        "'Real breakouts come with rising open interest; fake-outs don't.'",
        "Testable on Delta's OI:BTCUSD history; not tested in the source.",
        [Y("aGTXZ3TJNjs", "04:13", "Real breakouts come with rising open interest. Fake outs don't.")],
        "weak", tags=["open interest", "breakout"]),
    clm("clm.basis-converges", "derivatives", F,
        "A dated future's premium over spot tends to zero at expiry; a cash-and-carry (long spot, short the future) earns "
        "it with no price exposure, but needs margin on the short, carries venue risk, and the premium can turn negative "
        "in fast crashes before expiry.", "A market-neutral yield, not a free one.",
        [Y("Udi8iWZAVg0", "01:29", "the difference between the spot price and the futures price will tend towards zero as the time to expiry approaches zero",
           authority="primary"),
         Y("Udi8iWZAVg0", "09:33", "when the futures premium becomes negative this means the futures contract is trading at a discount",
           authority="primary"),
         E("src.bis-crypto-carry", "abstract", "risky due to spikes in margins and liquidations amid drawdowns")],
        "strong", tags=["basis", "carry"]),
    clm("clm.carry-large-time-varying", "derivatives", O,
        "Crypto carry (the futures basis) has been very large - up to 60% a year, averaging above 10% - and time-varying, "
        "driven by trend-chasing demand for leverage and scarce arbitrage capital; high carry predicted crashes.",
        "When carry is high the market is paying for leverage; that is when crash risk is highest.",
        [E("src.bis-crypto-carry", "abstract", "can become very large (up to 60% p.a.)"),
         E("src.bis-crypto-carry", "findings", "a high crypto carry predicts future price crashes")],
        "strong", scope={"period": "to 2022-23"}, tags=["carry", "basis", "crash risk"]),
    clm("clm.perp-deviations-larger", "derivatives", O,
        "Perpetual prices in crypto deviate from their no-arbitrage values more than in traditional currency markets, and "
        "an implied arbitrage strategy earned high Sharpe ratios (before retail-scale costs).",
        "Funding arbitrage exists in research; costs, margin and venue risk decide whether a small account keeps any of it.",
        [E("src.he-manela-perps", "abstract", "deviations from these prices in crypto are larger than in traditional currency markets"),
         E("src.he-manela-perps", "abstract", "An implied arbitrage strategy yields high Sharpe ratios.")],
        "moderate", tags=["perpetual", "arbitrage"]),
    clm("clm.funding-capture-not-riskless", "derivatives", I,
        "Long spot with short perpetual collects funding while price risk cancels, but it 'reduces risk, does not remove "
        "it': funding can flip, the legs need margin, and a hedge on two venues adds transfer and counterparty risk.",
        "Check costs at both venues and the funding history before calling it yield.",
        [Y("Ks4G77CJMlE", "06:30", "this does reduce risk. It doesn't remove it."),
         Y("Udi8iWZAVg0", "07:58", "that does not mean it's a good idea to open the short position using the maximum leverage available",
           authority="primary")],
        "moderate", tags=["funding", "hedged", "basis"]),
    clm("clm.liquidation-distance", "derivatives", F,
        "At leverage L the adverse move that liquidates is about 1/L minus the maintenance margin: on Delta India's BTCUSD "
        "(0.25% maintenance at the base tier) about 9.75% at 10x and 0.25% at 200x.",
        "High leverage leaves no room for normal noise; the stop must sit well inside the liquidation price.",
        [Y("_Y6f7m0cQvk", "06:22", "sirph 0.25% ke moov se hee hamaaree pojeeshan jo hai likvidet ho sakatee hai", authority="primary"),
         Y("_Y6f7m0cQvk", "10:35", "10x par likvideshan raphalee 9.75% door hai", authority="primary"),
         Y("P3rDSh187TE", "04:43", "if you're using 10x leverage then guess what a 10% move against you will liquidate"),
         E(DPR, "result.maintenance_margin", "0.25")],
        "strong", scope={"venue": "Delta India", "instrument": "BTCUSD"},
        limitations=["maintenance margin rises for large positions (risk limits)"], tags=["leverage", "liquidation"]),
    clm("clm.delta-liquidation-process", "derivatives", F,
        "On Delta, a position is liquidated when the mark price reaches its liquidation price; the liquidation engine "
        "takes it over at its bankruptcy price and works it out, the insurance fund covers shortfalls within a threshold "
        "and auto-deleveraging (ADL) reduces profitable opposite positions beyond it.",
        "Even a winning position can be reduced by ADL in an extreme move.",
        [E("src.delta-userguide-liquidation", "Liquidation", "the Liquidation Engine always takes over a position at its bankruptcy price."),
         E("src.delta-userguide-liquidation", "Liquidation", "then the Liquidation Engine cancels the limit order and triggers "
                                                             "auto-deleveraging."),
         E("src.delta-india-insurance-fund", "search result summary", "a loss within that 5% threshold is covered by the Insurance Fund",
           extraction="summary")],
        "moderate", scope={"venue": "Delta"}, limitations=["the user guide is not India-specific; the insurance-fund article was "
                                                          "seen only in a search result"], tags=["liquidation", "adl", "insurance fund"],
        review=NC),
    clm("clm.option-delta", "derivatives", F,
        "An option's delta is its expected price change for a $1 rise in the underlying: calls 0 to 1, puts 0 to -1, "
        "at-the-money about +/-0.5, and a seller's delta is the opposite of the buyer's.",
        "Futures and spot are delta-one; options let exposure change with price.",
        [Y("Q57JUq0O1bk", "03:41", "at the money puts having delta of roughly minus 0.5", authority="primary"),
         Y("Q57JUq0O1bk", "06:43", "an options delta tells you how much the option price is expected to change if the underlying asset price increases by one dollar",
           authority="primary")],
        "strong", tags=["options", "greeks"]),
    clm("clm.dvol-definition", "derivatives", F,
        "DVOL is Deribit's 30-day forward-looking annualised implied volatility of BTC options; an expected daily move is "
        "about DVOL / sqrt(365).",
        "Implied volatility is what options price in; realised volatility is what happens.",
        [E("src.deribit-dvol", "What it measures", "It gives the 30 day (forward-looking) annualised expectation of volatility."),
         E("src.deribit-dvol", "Interpretation", "you should divide DVOL by the square root of 365 to get an estimate of the expected daily move"),
         Y("4LMvh-ZhrL8", "04:51", "we have a standardized 30-day volatility metric", authority="secondary")],
        "strong", tags=["implied volatility", "dvol"]),
    clm("clm.vol-trades-path-dependent", "derivatives", F,
        "The profit of an options volatility trade depends on the path of the underlying, not only on where it ends "
        "(gamma and theta effects), and volatility-index futures often carry a high cost for the 'obvious' trade.",
        "Selling or buying volatility is not a bet on one number.",
        [Y("4LMvh-ZhrL8", "01:53", "the profitability of a volatility trade will be dependent on the path of the underlying price"),
         Y("4LMvh-ZhrL8", "09:53", "the obvious trade has a high carry-cost associated with it")],
        "moderate", tags=["options", "volatility"]),
    clm("clm.stop-limit-protection-gap", "derivatives", I,
        "Protecting a short option position with stop-limit orders that buy far out-of-the-money options only on a big move "
        "is a conditional hedge: in a gap the stop-limit can trigger without filling, leaving the position unprotected.",
        "On this project's desk a late market order filled beyond its own stop (the TH-06 trade, 28 Nov 2026).",
        [Y("OnsOQ5MtuSo", "17:22", "trigar ho jaaegaa, baay ho jaaegaa. to stradal kaa los protekt ho jaaegaa", stance="context"),
         E("src.internal-bitcoin-desk-review", "desk event, 28 Nov 2026", "the stop 60163.25 is on the wrong side of the fill 60159.0")],
        "moderate", tags=["options", "stop-limit", "gap risk"]),
    # ===== G. on-chain ============================================================================================
    clm("clm.realized-cap-definition", "onchain", F,
        "Realised capitalisation values each coin at the price when it last moved (equivalently, cumulative realised "
        "profits minus losses); long-dormant coins carry a realised value near zero.",
        "It approximates the market's aggregate cost basis - with caveats about lost coins and exchange-internal moves.",
        [E("src.glassnode-realized-cap", "article", "computed from the Pricestamps assigned to each coin at the time when it last transacted"),
         E("src.glassnode-realized-cap", "article", "early miner and Satoshi coins have a realized value of $0")],
        "strong", tags=["realized cap", "on-chain"]),
    clm("clm.sth-realized-price", "onchain", F,
        "The short-term-holder realised price is the average acquisition price of that cohort; the cohort's MVRV shows its "
        "unrealised profit or loss.", "A vendor-defined cohort metric; the cohort cut-off is the vendor's choice.",
        [Y("GgDLdZPAX8I", "00:45", "this pink line here represents their realized price so their average acquisition price", authority="primary")],
        "moderate", limitations=["Glassnode's definition and entity clustering; not available here without a paid key"],
        tags=["realized price", "cohorts"]),
    clm("clm.mvrv-z-thresholds-shift", "onchain", I,
        "The MVRV Z-score marked fairly clear cycle bottoms and somewhat clear tops in hindsight, but the 'tops near 10' "
        "pattern of earlier cycles did not repeat in 2021: thresholds learned from past cycles shift.",
        "A valuation context, not a timing rule; few cycles exist to learn from.",
        [Y("3DijExIkark", "02:22", "we see fairly clear bottoms and we see somewhat clear tops"),
         Y("3DijExIkark", "02:48", "basically every other cycle has seen it go up to around 10 at some point but this one has not yet")],
        "weak", limitations=["four cycles; read off charts"], tags=["mvrv", "cycles"]),
    clm("clm.onchain-revisions", "onchain", F,
        "On-chain datapoints are revised after release (block confirmations, non-monotonic block timestamps, late data, "
        "new address labels, refined methods); BTC data converges in about 2 hours but can change later.",
        "Backtests must use point-in-time (as-first-published) values, or they use information nobody had.",
        [E("src.glassnode-finalization", "Datapoint Finalization", "The latest released datapoint can be subject to change."),
         E("src.glassnode-finalization", "caveat", "metric values may change even beyond the timescales discussed above")],
        "strong", tags=["revisions", "point in time"]),
    clm("clm.onchain-access-gap", "onchain", F,
        "Glassnode's API needs a Professional plan; its Light API allows 50 calls a day, 14 days of history and daily data "
        "only. No on-chain provider is configured for this module.", "On-chain metrics are shown as unavailable, with their methods documented.",
        [E("src.glassnode-api", "API Setup", "The Glassnode API is available to Professional subscribers"),
         E("src.glassnode-api", "Light API", "is capped at 50 calls per day")],
        "strong", tags=["data availability", "glassnode"]),
    clm("clm.onchain-manipulable", "onchain", CC,
        "'On-chain data can be somewhat manipulated' (an analyst's caveat on his own on-chain charts).",
        "Wallet shuffling and exchange-internal transfers can move cohort metrics without economic meaning.",
        [Y("3DijExIkark", "00:48", "on-chain stuff can be can be somewhat manipulated")], "weak", tags=["on-chain", "caveat"]),
    clm("clm.entity-labels-revise", "onchain", F,
        "Exchange flow and balance metrics depend on address labels, and new labels revise past values.",
        "An 'exchange outflow' history can change after the fact.",
        [E("src.glassnode-finalization", "Other reasons for data mutability", "or, in particular relevant for exchange-related "
                                                                              "metrics, additional address labels.")],
        "moderate", tags=["exchange flows", "labels"]),
    # ===== H. macro ===============================================================================================
    clm("clm.fomc-2026-calendar", "macro", F,
        "FOMC meetings in 2026: Jan 27-28, Mar 17-18*, Apr 28-29, Jun 16-17*, Jul 28-29, Sep 15-16*, Oct 27-28 and Dec 8-9* "
        "(* with a Summary of Economic Projections); dates are tentative until confirmed at the prior meeting.",
        "Known in advance: an event study must separate the scheduled date (known) from the decision (learned at release).",
        [E("src.fed-fomc-calendar", "2026 meetings", "December 8-9*"),
         E("src.fed-fomc-calendar", "note", "Each meeting date is tentative until confirmed at the meeting immediately preceding it.")],
        "strong", tags=["fomc", "calendar"]),
    clm("clm.cpi-release-time", "macro", F,
        "US CPI is released monthly at 08:30 ET (the November 2026 CPI on 10 Dec 2026).",
        "08:30 ET is 19:00 IST in US winter (EST) and 18:00 IST in US summer (EDT).",
        [E("src.bls-cpi-schedule", "schedule", "November 2026 | Dec. 10, 2026 | 08:30 AM"),
         Y("4EoGjX5FrNg", "05:41", "once a month, usually around the middle of the month at 8:30 a.m. Eastern time", authority="tertiary")],
        "strong", tags=["cpi", "calendar"]),
    clm("clm.wait-after-release", "macro", CC,
        "'Do not trade the release itself; wait 15-30 minutes after FOMC/CPI/PPI before taking a setup' (a trading educator).",
        "A plausible execution rule (spreads widen at releases); not tested here.",
        [Y("4EoGjX5FrNg", "04:14", "I watch for the first 15 to 30 minutes")], "weak", tags=["event risk", "execution"]),
    clm("clm.spot-etf-approval", "macro", F,
        "The SEC approved the listing and trading of spot bitcoin ETP shares on 10 Jan 2024, after the D.C. Circuit's "
        "Grayscale ruling, stating it did not approve or endorse bitcoin.",
        "A dated event inside Delta's data period (a case study).",
        [E("src.sec-spot-etp-statement", "statement", "Today, the Commission approved the listing and trading of a number of spot "
                                                       "bitcoin exchange-traded product (ETP) shares."),
         Y("u7OmaxXsaBc", "01:30", "The first breakthrough came in 2021 with futures-based crypto ETFs.", stance="context", authority="tertiary")],
        "strong", tags=["etf", "sec"]),
    clm("clm.btc-equity-correlation-rose", "macro", O,
        "Bitcoin's daily correlation with the S&P 500 rose from about 0.01 (2017-19) to 0.36 (2020-21).",
        "Cross-market correlations change across regimes; earlier 'no exposure to stock factors' findings (to 2018) did not "
        "hold later.",
        [E("src.imf-crypto-stocks", "post", "That correlation jumped to 0.36 for 2020–21", authority="secondary"),
         E("src.liu-tsyvinski", "abstract", "Cryptocurrencies have no exposure to most common stock market and macroeconomic factors.",
           stance="context")],
        "moderate", scope={"period": "2017-2021"}, tags=["correlation", "equities", "regimes"]),
    clm("clm.usdc-depeg-2023", "macro", O,
        "In March 2023 Circle could not withdraw $3.3 billion (about 8%) of USDC's reserves from the failed Silicon Valley "
        "Bank; at its trough USDC traded at 86 cents to the dollar, and its price fully recovered once Circle began "
        "processing redemptions on Monday 13 March.",
        "Stablecoins carry bank and reserve risk; a de-peg moves every price quoted in that stablecoin.",
        [E("src.fed-svb-stablecoins", "note", "At its trough, USDC traded at 86 cents to the dollar."),
         E("src.fed-svb-stablecoins", "note", "Circle announced that it was unable to withdraw $3.3 billion of USDC reserves from SVB"),
         E("src.fed-svb-stablecoins", "note", "fully recovered once Circle began processing redemptions on Monday, March 13."),
         E("src.news-usdc-svb", "press release", "The $3.3B USDC reserve deposit held at Silicon Valley Bank, about 8% of the "
                                                 "USDC total reserve")],
        "strong", scope={"period": "10-13 Mar 2023"}, tags=["stablecoin", "usdc", "de-peg"]),
    clm("clm.terra-collapse", "macro", F,
        "The algorithmic stablecoin UST de-pegged from the dollar in May 2022 and its sister tokens fell close to zero; the "
        "SEC later charged Terraform and Do Kwon with fraud (Feb 2023).",
        "A contagion case: crypto-wide deleveraging followed.",
        [E("src.sec-terraform", "release", "UST depegged from the U.S. dollar"), E("src.sec-terraform", "release", "plummeted to close to zero")],
        "strong", limitations=["the release states allegations"], tags=["stablecoin", "terra", "contagion"]),
    clm("clm.aug-2024-deleveraging", "macro", O,
        "Early August 2024 saw a cross-market deleveraging: FX carry trades (roughly ¥40 trillion) were unwound as weak US "
        "data hit leveraged positions; markets stabilised quickly.",
        "Crypto is part of global leverage: its large moves can start outside crypto.",
        [E("src.bis-aug-2024", "key takeaways", "FX carry trades were hit hard by the deleveraging pressures."),
         E("src.bis-aug-2024", "key takeaways", "Markets then stabilised quickly, and volatility receded.")],
        "moderate", limitations=["the summary does not mention bitcoin; its move is measured from Delta data"], tags=["carry trade", "deleveraging"]),
    clm("clm.etf-outflows-nov-2026", "macro", O,
        "One news report puts US spot bitcoin ETF net outflows at around $1.9 billion during the November 2026 sell-off.",
        "Flows coincided with the decline; coincidence is not causation, and this module holds no issuer flow data.",
        [E("src.news-nov-2026-bear", "article", "US spot Bitcoin ETFs saw net outflows of around $1.9 billion during the sell-off",
           authority="secondary")],
        "weak", scope={"period": "Nov 2026"},
        limitations=["one secondary report with an approximate figure and no stated window"], tags=["etf", "flows"]),
    # ===== I. trading process and risk ===========================================================================
    clm("clm.size-from-stop", "risk_process", F,
        "Position size = the amount at risk / the stop distance; leverage changes only the margin blocked, not the risk.",
        "Risk is set by size and stop, never by the leverage slider.",
        [Y("_Y6f7m0cQvk", "09:47", "pojeeshan saaij iज़ ikval too risk divaaided baay stop los distens", authority="primary"),
         Y("_Y6f7m0cQvk", "10:24", "levarej sirph yah disaaid karataa hai ki kitanaa maarjin blok hogaa", authority="primary",
           extraction="verbatim")],
        "strong", tags=["sizing", "leverage"]),
    clm("clm.losing-streak-arithmetic", "risk_process", F,
        "After 10 straight losses an account keeps about 90% at 1% risk a trade, 60% at 5% and 35% at 10% (multiplicative).",
        "Losing streaks are normal; per-trade risk decides whether an account survives them.",
        [Y("_Y6f7m0cQvk", "08:20", "1% liyaa hai aur meree 10 ksakyootiv treds los men chalee jaatee hain. to meraa kaipital raphlee $45,200",
           authority="primary")],
        "strong", assumptions=["each loss is the full per-trade risk; 0.99^10 = 0.904, 0.95^10 = 0.599, 0.9^10 = 0.349"],
        tags=["risk", "streaks"]),
    clm("clm.multiple-testing-hurdle", "risk_process", O,
        "After hundreds of tested factors, a new one needs a t-statistic above 3.0 rather than 2.0, and most claimed "
        "findings in financial economics are likely false.",
        "The same arithmetic applies to anyone who tries many strategies and keeps the best.",
        [E("src.harvey-liu-zhu", "abstract", "needs to clear a much higher hurdle, with a t-ratio greater than 3.0"),
         E("src.harvey-liu-zhu", "abstract", "most claimed research findings in financial economics are likely false")],
        "strong", tags=["multiple testing", "overfitting"]),
    clm("clm.selection-bias-desk", "risk_process", O,
        "Strategies picked for good recent paper records regressed: the 32 picked BTC/ETH strategies made +141.5R on paper "
        "before their picks and -59.4R after, and their real copies followed the paper (paper -39.4R vs real -34.1R on the "
        "same 207 trades).",
        "Picking on a short good run selects luck; the after-pick record is the honest one.",
        [E("src.internal-bitcoin-desk-review", "analysis output (coverage)", "1 before its pick n 308 won 51% R +141.5 (+0.459/trade)"),
         E("src.internal-bitcoin-desk-review", "analysis output (coverage)", "2 after its pick, copied (real closed) n 198 won 27% R -54.5 (-0.275/trade)"),
         E("src.internal-bitcoin-desk-review", "analysis output (same trades)", "SAME TRADES, in paper R: paper net -39.4R real net -34.1R gap +5.3R")],
        "strong", scope={"venue": "Delta India", "period": "Nov 2026"},
        assumptions=["'after' adds the four after-pick rows of the coverage output: copied -54.5R, no real row +2.3R, "
                     "closed on paper before it could be copied +4.7R, skipped under the old rules -11.9R"],
        tags=["selection bias", "regression to the mean"]),
    clm("clm.fees-dominate-short-horizon", "risk_process", O,
        "On short horizons fees decide: 0 of 20 intraday crypto strategies passed with Delta's taker fees (gross below "
        "fees), and the live bitcoin desk paid $14.01 of fees against $4.25 of gross profit.",
        "Before trusting an intraday rule, compare its average gross move per trade with the 0.118% round-trip cost.",
        [E("src.internal-crypto-intraday20", "research note, result", "all 20 = -$168,948 net on 8,942 trades but only -$3,029 "
                                                                     "BEFORE costs, so the losses are fees on rules with no edge."),
         E("src.internal-bitcoin-desk-review", "analysis output (dollars)", "DOLLARS at the real size: paper +21.13 real -9.76 "
                                                                          "(all 207: -9.76); real fees 14.01")],
        "strong", assumptions=["the desk's gross = its real P&L -$9.76 plus its fees $14.01 = +$4.25 (207 closed trades)"],
        tags=["fees", "intraday"]),
    clm("clm.hindsight-example-picking", "risk_process", I,
        "Examples picked on past charts ('negative funding marked the bottom', 'this setup caught the move') show hits and "
        "hide misses; only a count over all cases measures a rule.",
        "Ask for every occurrence, not the best ones.",
        [Y("GiYEAfJd24E", "05:44", "when we see funding go into the negative that is a very good sign", stance="context"),
         E("src.harvey-liu-zhu", "abstract", "most claimed research findings in financial economics are likely false", stance="context")],
        "moderate", tags=["hindsight", "survivorship"]),
    clm("clm.low-leverage-rules", "risk_process", CC,
        "A former market maker's defence against cascades: leverage 3x or less, a liquidation price far from obvious "
        "liquidity pools, and checking funding and open interest before sizing.",
        "Consistent with the venue's own guidance (stop inside the liquidation price, 1% risk).",
        [Y("P3rDSh187TE", "26:22", "low leverage I would define as three X or under"),
         Y("P3rDSh187TE", "27:22", "make sure your liquidation price is nowhere near an obvious liquidity pool"),
         Y("_Y6f7m0cQvk", "10:24", "stop los hameshaa likvideshan praais se pahale honaa chaahie", authority="primary")],
        "moderate", tags=["leverage", "risk"]),
    clm("clm.profit-claims-not-evidence", "risk_process", I,
        "Leaderboards, copy-trading rankings, 'verified profits' and promised certainty are not evidence that a method works: "
        "they show survivors, not the method's distribution of outcomes.",
        "The page records such claims as creator claims and their sponsorships, never as results.",
        [Y("LH_0SxIoz8Y", "09:47", "aapakaa shot maar maar ke skailping se paisaa banegaa hee banegaa", stance="context"),
         Y("QmPUp9ISuDw", "00:05", "over a hundred million dollars in trading profits", stance="context", extraction="verbatim")],
        "moderate", tags=["survivorship", "marketing"]),
    clm("clm.operational-risk-venues", "risk_process", O,
        "Venues and pipelines fail under stress: BitMEX reported DDoS attacks during the March 2020 crash, and this "
        "project's desk lost 18.5 hours of data when its database host's disk filled (23 Nov 2026) and switched itself off "
        "after a fill landed past its own stop (28 Nov 2026).",
        "Plan for outages, stale data and refused orders, not only for price risk.",
        [E("src.bitmex-ddos-2020", "announcement (search summary)", "two DDoS attacks at 02:16 UTC and 12:56 UTC, 13 March 2020",
           extraction="summary"),
         E("src.internal-bitcoin-desk-review", "desk event, 28 Nov 2026", "TH-06 BTCUSD: its stop or target was refused"),
         E("src.internal-box-disk-full", "incident note", "exited with code 14 and did not come back for about 18.5 h")],
        "moderate", tags=["operational risk", "outages"], review=NC),
    # ===== J. Delta-specific =========================================================================================
    clm("clm.delta-btcusd-spec", "delta_venue", F,
        "Delta India's BTCUSD perpetual (product 27, launched 18 Dec 2023): one contract is 0.001 BTC, tick 0.5 USD, quoted, "
        "settled and margined in USD, default leverage up to 200x at the base tier, price band 5%, spot index .DEXBTUSD.",
        "One contract at $60,000 is about $60 of notional; a 1-point move is $0.001 per contract.",
        [E(DPR, "result.contract_value", "0.001"), E(DPR, "result.tick_size", "0.5"), E(DPR, "result.launch_time", "2023-12-18T13:10:39Z"),
         Y("_Y6f7m0cQvk", "09:19", "hamaaraa jo van lot oph beeteesee hai vo hai01 BTC dait meens ek lot $80 se banataa hai", authority="primary", extraction="verbatim")],
        "strong", scope={"venue": "Delta India", "instrument": "BTCUSD"},
        limitations=["read 28 Nov 2026; the instrument page keeps dated versions"], tags=["contract", "specs"]),
    clm("clm.delta-fee-rates", "delta_venue", F,
        "Delta India futures fees: maker 0.02% and taker 0.05% of notional (not of margin), plus 18% GST.",
        "At high leverage the notional is large, so fees can consume a large share of the margin quickly.",
        [E("src.delta-fees-blog", "fees", "The base fees on Delta Exchange for futures is 0.02% for makers and 0.05% for takers."),
         Y("_Y6f7m0cQvk", "13:34", "phyoochars pe phees aapake maarjin par naheen pooree pojeeshan vailyoo pe lagatee hai", authority="primary"),
         E(DPR, "result.maker/taker_commission_rate", "0.0002 / 0.0005")],
        "strong", scope={"venue": "Delta India"}, tags=["fees"]),
    clm("clm.delta-maintenance-margin", "delta_venue", F,
        "BTCUSD maintenance margin is 0.25% of position value at the base tier and rises for larger positions; initial "
        "margin is 1/leverage.",
        "The user guide's example (0.5% below 5 BTC) is a generic illustration that differs from the India metadata.",
        [E(DPR, "result.maintenance_margin", "0.25"),
         Y("_Y6f7m0cQvk", "05:38", "bitakoin yooesadee pe ye pojeeshan vailyoo kaa 0.25% hai", authority="primary"),
         E("src.delta-userguide-liquidation", "Liquidation", "When position size < 5 BTC, MM% = 0.5%", stance="contradicts",
           extraction="verbatim")],
        "strong", scope={"venue": "Delta India", "instrument": "BTCUSD"}, tags=["margin"]),
    clm("clm.delta-margin-modes", "delta_venue", F,
        "Delta India offers cross, isolated and portfolio margin; the mode applies to the whole account and can be changed "
        "only with no open position or order; isolated gives each position its own liquidation price.",
        "Cross margin lets one losing position draw on the whole balance.",
        [Y("_Y6f7m0cQvk", "00:55", "maarjin mod poore akaaunt kaa hotaa hai. har tred kaa alag-alag naheen", authority="primary"),
         E("src.delta-userguide-margin", "Margining Explainer", "margin is explicitly assigned to each position and is not shared across positions.")],
        "strong", scope={"venue": "Delta India"}, tags=["margin modes"]),
    clm("clm.delta-rate-limits", "delta_venue", F,
        "Delta's REST quota is 20,000 units per fixed 5-minute window (reads like products, tickers and candles cost 3; order "
        "placement 5; history 10; batch orders 25), and 500 operations a second per product.",
        "A data collector stays far below this; an order bot must budget it.",
        [E(DLT, "Rate Limits", "Default Quota is 20000 for a fixed 5 minute window."),
         E(DLT, "Rate Limits", "The current rate limit is set at 500 operations per second for each product.")],
        "strong", scope={"venue": "Delta India"}, tags=["api", "rate limits"]),
    clm("clm.delta-order-types", "delta_venue", F,
        "Delta's orders: limit and market; stop orders as stop-loss or take-profit (and liquidation orders, which the "
        "system generates); stops trigger on the mark price, the last traded price or the spot index.",
        "Which trigger a stop uses decides whether a wick on one price stops the trade.",
        [E(DLT, "Orders > Place Order", "stop_trigger_method: mark_price, last_traded_price, spot_price"),
         E(DLT, "Orders > Place Order: enumerated values", "limit_order: Order placed at a specified limit price"),
         E(DLT, "Orders > Place Order: enumerated values", "market_order: Order executed at the best available market price"),
         E(DLT, "Orders > Place Order: enumerated values", "stop_loss_order: Order triggered when stop price is hit to limit losses"),
         E(DLT, "Orders > Place Order: enumerated values", "liquidation_order: Order automatically generated by the system to "
                                                           "close a position during liquidation")],
        "strong", scope={"venue": "Delta India"}, tags=["orders", "triggers"]),
    clm("clm.delta-trailing-stop", "delta_venue", F,
        "Delta's TradingView template trails a stop a set distance from the best price since entry, moving only on a new "
        "favourable extreme; with activation on, trailing starts after a set move, and the trail distance must be smaller "
        "than that activation threshold.", "Order mechanics a strategy card can specify exactly.",
        [Y("tmOFycLjrA0", "09:46", "jab tak hamaaraa ek nayaa maiksimam reech naheen aayaa. hamaaraa treling stop los usee partikular leval par hai",
           authority="primary"),
         Y("tmOFycLjrA0", "13:54", "trel stop distens ko usase kam karanaa hogaa", authority="primary", extraction="verbatim")],
        "strong", scope={"venue": "Delta India"}, tags=["trailing stop", "automation"]),
    clm("clm.delta-history-depth", "delta_venue", O,
        "Delta India's BTCUSD trade candles begin on 29 Dec 2023, but the book was nearly empty for weeks: 28 daily "
        "bars up to 30 Jan 2024 had a single price on 0-21 contracts, and the median daily volume was 0 contracts in "
        "January 2024, about 3,000 in February and 10,700 in March, against about 20 million in November 2026. The "
        "mark-price series starts on 18 Dec 2023 without single-price bars.",
        "Analyses here start on 23 Mar 2024, the first of 30 straight days that each traded at least 100,000 contracts "
        "(100 BTC): earlier bars describe an empty book, not bitcoin. Older BTC history exists only on other venues and "
        "is not substituted. For early-2024 events the mark price (which follows the spot index) is used, labelled as such.",
        [E(DMD, "1d candles BTCUSD from 2023-12-15, read 28 Nov 2026", "first row 2023-12-29; 28 rows with high == low, all "
            "between 2023-12-29 and 2024-01-30, on 0-21 contracts; first row with a range 2024-01-16"),
         E(DMD, "1d candles BTCUSD, median daily volume by month (contracts)", "Jan 2024: 0; Feb 2024: 3036; Mar 2024: "
            "10720; Jun 2024: 1037456; Jan 2025: 9103821; Nov 2026: 19739901.5"),
         E(DMD, "1d candles BTCUSD, liquidity rule (quality.py)", "first of 30 consecutive days each with at least 100,000 "
            "contracts and a range: 2024-03-23"),
         E(DMD, "1d candles MARK:BTCUSD from 2023-12-15", "first row 2023-12-18; no rows with high == low"),
         Y("JJ4xlhsj2b4", "10:59", "the data in delta is from December of 2023", authority="secondary")],
        "strong", scope={"venue": "Delta India", "instrument": "BTCUSD"}, tags=["history", "data availability"]),
    clm("clm.delta-oi-candles", "delta_venue", O,
        "Delta's candle endpoint also answers OI:BTCUSD (open interest in BTC) and FUNDING:BTCUSD (percent per 8 hours) "
        "besides MARK:BTCUSD, though only MARK: is in the documentation parts read.",
        "Open-interest and funding histories can be collected from the venue itself.",
        [E(DMD, "probe 28 Nov 2026", "candles come back newest first; OI:BTCUSD values are in BTC"),
         E(DLT, "Symbology", "MARK: Contract_Symbol (MARK:BTCUSD)", stance="context")],
        "strong", scope={"venue": "Delta India"}, tags=["open interest", "funding", "api"]),
    clm("clm.delta-units-pitfalls", "delta_venue", F,
        "Delta reports trade, candle and depth sizes in CONTRACTS (0.001 BTC each) and funding as a PERCENT; code that "
        "expects BTC units or decimals is silently wrong by 1,000x or 100x.",
        "Every Delta adapter must convert units explicitly.",
        [E("src.internal-delta-data-cutover", "engineering note", "size is in CONTRACTS on trades, candles and depth (÷1000 for "
                                                                  "BTC); funding is a PERCENT not a decimal (÷100"),
         E(DPR, "result.contract_value", "0.001")],
        "strong", scope={"venue": "Delta India"}, tags=["units", "data quality"]),
    clm("clm.delta-funding-promotion", "delta_venue", OUT,
        "A Delta tutorial mentions a time-limited fee offer (closing fees waived for futures closed within 30 minutes; a "
        "'Diwali offer') - promotions expire and must not be built into cost assumptions.",
        "Cost models here use the standard fee card.",
        [Y("_Y6f7m0cQvk", "14:17", "phyoochars tred 30 minat ke andar band kar dete ho to klojing phees jeero hai", authority="primary")],
        "moderate", scope={"venue": "Delta India", "period": "Oct-Nov 2026"}, tags=["fees", "promotion"]),
]
