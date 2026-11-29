"""World Market Info (BTC) - the source registry of the curated knowledge base (28 Nov 2026).

Every source here was opened during the build (or, where marked, only reached through a search engine's result
page because the site refused automated readers). Quotes are short excerpts; locators say where they are. Nothing is
filled in from memory: where a page did not show something (a date, a formula), the entry says so."""

R = {"status": "reviewed", "verified_at": "2026-11-28", "by": "researcher (World Market Info build, 28 Nov 2026)"}
SNIP = {"status": "needs_check", "verified_at": "2026-11-28",
        "by": "researcher: seen only in a search result; the page refused the automated reader"}


def src(id, kind, title, publisher, url, summary, intended_use, authority, cats, excerpts=(), published=None,
        updated=None, author=None, access="ok", storage="summary_and_excerpts", limitations=(), review=R, tags=(),
        authority_note=None, sections=(), retrieved="2026-11-28", extra=None):
    d = {"id": id, "asset": "BTC", "kind": kind, "title": title, "publisher": publisher, "url": url, "author": author,
         "published": published, "updated": updated, "retrieved_at": retrieved, "access_status": access,
         "storage": storage, "authority": authority, "authority_note": authority_note, "summary": summary,
         "intended_use": intended_use, "limitations": list(limitations), "excerpts": [{"loc": l, "text": t} for l, t in excerpts],
         "sections": list(sections), "categories": list(cats), "review": review, "tags": list(tags)}
    if extra:
        d.update(extra)
    return {k: v for k, v in d.items() if v is not None}


SOURCES = [
    # ---- protocol ---------------------------------------------------------------------------------------------
    src("src.bitcoin-whitepaper", "protocol_doc", "Bitcoin: A Peer-to-Peer Electronic Cash System",
        "bitcoin.org (hosted copy of the paper)", "https://bitcoin.org/bitcoin.pdf",
        "The original design: ownership as a chain of digital signatures, a distributed timestamp server secured by "
        "hash-based proof-of-work, the longest chain as the record, a block reward and transaction fees as the incentive, "
        "simplified payment verification, and the probability that a slower attacker catches up.",
        "protocol mechanics; not a source on prices or trading", "primary",
        ["foundations"], author="Satoshi Nakamoto",
        authority_note="the protocol's original design document",
        excerpts=[("§2 Transactions, p.2", "We define an electronic coin as a chain of digital signatures."),
                  ("§4 Proof-of-Work, p.3", "Proof-of-work is essentially one-CPU-one-vote."),
                  ("§4 Proof-of-Work, p.3", "The majority decision is represented by the longest chain, which has the "
                                            "greatest proof-of-work effort invested in it."),
                  ("§4 Proof-of-Work, p.3", "the proof-of-work difficulty is determined by a moving average targeting an "
                                            "average number of blocks per hour."),
                  ("§6 Incentive, p.4", "By convention, the first transaction in a block is a special transaction that "
                                        "starts a new coin owned by the creator of the block."),
                  ("§6 Incentive, p.4", "The incentive can also be funded with transaction fees."),
                  ("§8 Simplified Payment Verification, p.5", "It is possible to verify payments without running a full "
                                                              "network node."),
                  ("§11 Calculations, p.7", "Given our assumption that p > q, the probability drops exponentially as the "
                                            "number of blocks the attacker has to catch up with increases.")],
        sections=["1 Introduction", "2 Transactions", "3 Timestamp Server", "4 Proof-of-Work", "5 Network", "6 Incentive",
                  "7 Reclaiming Disk Space", "8 Simplified Payment Verification", "9 Combining and Splitting Value",
                  "10 Privacy", "11 Calculations", "12 Conclusion"],
        limitations=["the paper is undated; the hosted PDF's metadata gives a creation date of 2009-03-24 (a file "
                     "version, not the paper's date)",
                     "it does not state the 21 million cap or the halving interval: those are set in the software"],
        extra={"retrieved_hash": "sha256 b1674191a88ec5cdd733e4240a81803105dc412d6c6708d53ab94fc248f4f553 (184,292 bytes, 9 pages)"},
        tags=["whitepaper", "proof of work", "double spending", "longest chain", "incentive"]),
    src("src.bitcoin-org-paper-page", "protocol_doc", "Bitcoin paper (bitcoin.org page and translations)", "bitcoin.org",
        "https://bitcoin.org/en/bitcoin-paper",
        "The landing page for the whitepaper with links to the original PDF and its translations; it carries no text of "
        "the paper itself.", "pointer to the paper and its translations", "primary", ["foundations"],
        limitations=["no paper text on the page; quotes come from the PDF"], tags=["whitepaper"]),
    src("src.bitcoin-core-chainparams", "protocol_doc", "Bitcoin Core source: src/kernel/chainparams.cpp (mainnet)",
        "Bitcoin Core (GitHub, master branch)", "https://raw.githubusercontent.com/bitcoin/bitcoin/master/src/kernel/chainparams.cpp",
        "The reference implementation's mainnet consensus parameters: the subsidy halves every 210,000 blocks, the "
        "difficulty retarget timespan is two weeks and the target block spacing is ten minutes.",
        "the exact consensus constants behind the halving and difficulty schedule", "primary", ["foundations"],
        excerpts=[("CMainParams", "consensus.nSubsidyHalvingInterval = 210000;"),
                  ("CMainParams", "consensus.nPowTargetTimespan = 14 * 24 * 60 * 60; // two weeks"),
                  ("CMainParams", "consensus.nPowTargetSpacing = 10 * 60;")],
        limitations=["read from the master branch on 28 Nov 2026; constants are consensus-critical and have not "
                     "changed, but the file layout may"], tags=["halving", "difficulty", "consensus"]),
    src("src.bitcoin-wiki-controlled-supply", "education", "Controlled supply", "Bitcoin Wiki (en.bitcoin.it)",
        "https://en.bitcoin.it/wiki/Controlled_supply",
        "The issuance schedule: 50 BTC per block at the start, halving every 210,000 blocks (about four years), a cap of "
        "20,999,999.9769 BTC, the past halvings with their block heights and dates, and the projection that issuance "
        "ends around 2140.", "supply schedule figures and halving dates", "secondary", ["foundations"],
        updated="2026-04-15",
        excerpts=[("Currency with Finite Supply", "with a 50% reduction every 210,000 blocks"),
                  ("Projected Bitcoins Short Term", "Block 840,000 (2024-04-20): reward 3.125 BTC; next halving block "
                                                    "1,050,000"),
                  ("Projected Bitcoins Long Term", "total 20,999,999.9769 BTC")],
        limitations=["a community wiki: figures agree with the consensus code, the dates of future halvings are "
                     "projections"], tags=["halving", "supply", "21 million"]),
    src("src.bitcoin-devguide-transactions", "protocol_doc", "Transactions (Bitcoin developer guide)",
        "Bitcoin Project (developer.bitcoin.org)", "https://developer.bitcoin.org/devguide/transactions.html",
        "How transactions spend unspent transaction outputs (UTXOs), why the full value of a spent output is used "
        "(change outputs), and that fees are paid by size.", "UTXO model, change, fees", "primary", ["foundations"],
        excerpts=[("The Parts Of A Transaction", "Each output then waits as an Unspent Transaction Output (UTXO) until a "
                                                 "later input spends it."),
                  ("Transaction Fees And Change", "Change outputs are regular outputs which spend the surplus satoshis "
                                                  "from the UTXOs back to the spender."),
                  ("Transaction Fees And Change", "Transactions pay fees based on the total byte size of the signed "
                                                  "transaction.")],
        limitations=["undated (footer copyright 2009-2020); segwit-era fee units (vbytes) are described elsewhere"],
        tags=["utxo", "fees", "change"]),
    # ---- the configured venue -----------------------------------------------------------------------------------
    src("src.delta-api-docs", "exchange_doc", "Delta Exchange API documentation", "Delta Exchange",
        "https://docs.delta.exchange/",
        "Delta's REST and websocket reference: the India production URL, rate limits (20,000 units in a fixed 5-minute "
        "window, weights per call), order and stop-order types, trigger methods (mark, last traded, spot index), the "
        "public channels, symbology for mark prices (MARK:BTCUSD) and the spot index (.DEXBTUSD).",
        "venue mechanics, API limits, data channels", "primary", ["delta_venue", "market_structure"],
        excerpts=[("Rest Api", "Production (Delta India): https://api.india.delta.exchange"),
                  ("Rate Limits", "Default Quota is 20000 for a fixed 5 minute window."),
                  ("Rate Limits", "The current rate limit is set at 500 operations per second for each product."),
                  ("Orders > Place Order", "stop_trigger_method: mark_price, last_traded_price, spot_price"),
                  ("Symbology", "MARK: Contract_Symbol (MARK:BTCUSD)"),
                  ("Symbology", "The prices of the underlying assets for the contracts listed on Delta Exchange are "
                                "obtained from various spot exchanges,"),
                  ("Symbology", "and are computed by averaging prices from multiple exchanges."),
                  ("Orders > Place Order: enumerated values", "limit_order: Order placed at a specified limit price"),
                  ("Orders > Place Order: enumerated values", "market_order: Order executed at the best available market price"),
                  ("Orders > Place Order: enumerated values", "stop_loss_order: Order triggered when stop price is hit to limit losses"),
                  ("Orders > Place Order: enumerated values", "take_profit_order: Order triggered when take profit price is hit "
                                                              "to lock in gains"),
                  ("Orders > Place Order: enumerated values", "liquidation_order: Order automatically generated by the system "
                                                              "to close a position during liquidation"),
                  ("Authentication > Common Errors", "the api url https://api.delta.exchange belongs to Delta Global and "
                                                     "it can not used here.")],
        sections=["Rate Limits", "Symbology", "Rest Api", "Orders", "Historical OHLC Candles/Sparklines",
                  "Websocket Feed: public channels ticker, ob_l1, ob_l2, ob_updates, trades, mark_price, candlesticks, "
                  "spot_price, spot_30mtwap_price, funding_rate, product_updates, system_status"],
        limitations=["the documentation page is very long; the candles endpoint's resolutions and row limit were not "
                     "in the parts read (the module's own calls show about 4,000 rows a request)",
                     "the OI: and FUNDING: candle prefixes are not documented in the parts read; they answer on the "
                     "India API (checked 28 Nov 2026)"],
        tags=["delta", "api", "rate limits", "order types", "websocket"]),
    src("src.delta-contracts-page", "exchange_doc", "Contract Specifications (Delta Exchange India)", "Delta Exchange India",
        "https://www.delta.exchange/contracts",
        "The venue's contract specification page. Its values are drawn in the browser: an automated read on 28 Nov 2026 "
        "got placeholders (NaN, undefined) for the numbers, and its specification table names no product; one field "
        "that did render reads 'Margin & Effective Settlement Currency: INR'. This module takes the specification from "
        "the live product metadata instead.", "where the venue publishes contract specifications", "primary", ["delta_venue"],
        access="metadata_only",
        excerpts=[("page footer", "Delta Exchange India is operated by Excelium Technologies Private Limited"),
                  ("contract fields", "Mark Method: Fair Price; Auto-Deleveraging Enabled: Yes"),
                  ("contract fields (table not labelled with a product)", "Margin & Effective Settlement Currency: INR")],
        limitations=["numbers render client-side; read the live product metadata (src.delta-products-api) instead"],
        tags=["delta", "contract specs"]),
    src("src.delta-products-api", "dataset", "Delta India product metadata: GET /v2/products/BTCUSD",
        "Delta Exchange India (public REST API)", "https://api.india.delta.exchange/v2/products/BTCUSD",
        "The live specification of the BTCUSD perpetual, read 28 Nov 2026: product id 27, launched 2023-12-18, "
        "0.001 BTC per contract, tick 0.5 USD, USD quoted/settled/margined, maker 0.02% and taker 0.05% commission rates, "
        "funding by mark price exchanged every 28,800 s with a 0.05% clamp, a 5% price band, initial margin 0.5% and "
        "maintenance margin 0.25% at the base tier, spot index .DEXBTUSD. The module re-reads it daily and keeps every "
        "distinct version.", "the venue's current instrument facts (dated)", "primary", ["delta_venue", "derivatives"],
        excerpts=[("result.contract_value", "0.001"), ("result.tick_size", "0.5"), ("result.launch_time", "2023-12-18T13:10:39Z"),
                  ("result.maker_commission_rate / taker_commission_rate", "0.0002 / 0.0005"),
                  ("result.product_specs.rate_exchange_interval", "28800"),
                  ("result.product_specs.funding_clamp_value", "0.05"), ("result.price_band", "5"),
                  ("result.initial_margin / maintenance_margin", "0.5 / 0.25"), ("result.spot_index.symbol", ".DEXBTUSD"),
                  ("result.description", "Bitcoin Perpetual futures, quoted, settled & margined in US Dollar"),
                  ("result.contract_type", "perpetual_futures"), ("result.funding_method", "mark_price"),
                  ("result.annualized_funding", "10.95"), ("result.maintenance_margin", "0.25"),
                  ("result.default_leverage", "200.000000000000000000"),
                  ("result.maker_commission_rate", "0.0002"), ("result.taker_commission_rate", "0.0005"),
                  ("GET /v2/products?contract_types=futures&states=live (28 Nov 2026)", "0 products"),
                  ("GET /v2/products?contract_types=spot&states=live (28 Nov 2026)", "XRP_INR, SOL_INR, ETH_INR, BTC_INR"),
                  ("GET /v2/products?contract_types=call_options&states=live (28 Nov 2026)", "C-BTC-62000-011226, "
                   "C-BTC-58200-011226, C-BTC-58200-301126 (first page)")],
        limitations=["a snapshot: fees, margins and limits can change; the instrument versions table shows when",
                     "commission rates exclude India's 18% GST (src.delta-fees-blog)"],
        tags=["delta", "btcusd", "contract", "fees", "funding"]),
    src("src.delta-market-data-api", "dataset", "Delta India public market data: /v2/tickers and /v2/history/candles",
        "Delta Exchange India (public REST API)", "https://api.india.delta.exchange/v2/history/candles",
        "The data this module collects: hourly candles of BTCUSD (rows from 29 Dec 2023; liquid trading from 23 Mar "
        "2024), MARK:BTCUSD (from 18 Dec 2023), FUNDING:BTCUSD "
        "(percent per 8 hours), OI:BTCUSD (open interest in BTC), XAUTUSD, rolling 1-minute BTCUSD, and ticker snapshots "
        "(mark, spot index, last, best bid/ask and sizes, open interest, funding rate, mark basis, price band).",
        "the measured data behind every analysis on the page", "primary", ["delta_venue", "price_behavior", "derivatives"],
        excerpts=[("1d candles BTCUSD from 2023-12-15, read 28 Nov 2026", "first row 2023-12-29; 28 rows with high == "
                   "low, all between 2023-12-29 and 2024-01-30, on 0-21 contracts; first row with a range 2024-01-16"),
                  ("1d candles BTCUSD, median daily volume by month (contracts)", "Jan 2024: 0; Feb 2024: 3036; Mar 2024: "
                   "10720; Jun 2024: 1037456; Jan 2025: 9103821; Nov 2026: 19739901.5"),
                  ("1d candles BTCUSD, liquidity rule (quality.py)", "first of 30 consecutive days each with at least "
                   "100,000 contracts and a range: 2024-03-23"),
                  ("1d candles MARK:BTCUSD from 2023-12-15", "first row 2023-12-18; no rows with high == low"),
                  ("1d candles MARK:BTCUSD, Jan 2024", "11 Jan 2024 high 48963.8; lowest low from 11 to 31 Jan 38558.7 on "
                   "2024-01-23"),
                  ("1d candles BTCUSD, Mar-May 2024", "close 21 Mar 65517.5; 19 Apr 63826.0; 20 Apr 64941.5; 20 May 71495.5"),
                  ("1d and 1h candles BTCUSD, Aug 2024", "close 31 Jul 64634.0; 5 Aug open 58143.0, low 48980.0 (the 06:00 "
                   "UTC hour), close 53994.0; close 8 Aug 61695.5"),
                  ("1d and 1h candles BTCUSD, Oct 2025", "10 Oct open 121596.5, low 101684.5, close 112725.5; the 21:00 UTC "
                   "hour fell from 114221.5 to 101684.5 (-10.98%)"),
                  ("1h candles MARK:BTCUSD, 10 Oct 2025 21:00 UTC", "open 114215.76074717, low 101851.8662045, close "
                   "113305.31859095"),
                  ("probe 28 Nov 2026", "candles come back newest first; OI:BTCUSD values are in BTC"),
                  ("probe 28 Nov 2026", "the ticker's `time` field lagged by a day while `timestamp` (microseconds) was current"),
                  ("GET /v2/tickers/BTCUSD at 2026-11-28T15:10:58Z", "funding_rate 0.0038253562824399207; mark_price 59319.61808186"),
                  ("1d candles BTCUSD 2025-09-01..2026-11-28, read 28 Nov 2026", "high 126205.5 on 2025-10-06; lowest low "
                   "after it 55129.0 on 2026-11-21; close 124628.0 on 2025-10-06; lowest close after it 58611.5 on 2026-06-30"),
                  ("1d candles MARK:BTCUSD, same window", "high 126186.96581292 on 2025-10-06; lowest low after it "
                   "55131.89164439 on 2026-11-21")],
        limitations=["one venue: Delta India's BTCUSD is a USD-settled perpetual with its own liquidity and wicks",
                     "no liquidation feed and no historical trades/order book through these endpoints"],
        tags=["delta", "candles", "funding", "open interest", "ticker"]),
    src("src.delta-fees-blog", "exchange_doc", "How to Minimize Your Crypto Trading Fees and Keep More Profit",
        "Delta Exchange India (blog)", "https://www.delta.exchange/blog/how-to-minimize-your-crypto-trading-fees-and-keep-more-profit",
        "The venue's own statement of futures fees (0.02% maker, 0.05% taker on notional), that 18% GST applies on top "
        "(a 0.05% fee becomes about 0.059%), and that volume tiers lower fees.", "fees and GST", "primary",
        ["delta_venue", "risk_process"], published="2026-10-13",
        excerpts=[("fees", "The base fees on Delta Exchange for futures is 0.02% for makers and 0.05% for takers."),
                  ("GST", "18% GST is levied on trading fees on FIU-registered Indian platforms."),
                  ("GST", "a stated fee of 0.05% effectively becomes ~0.059% after tax")],
        limitations=["a marketing post: the tier thresholds are not given"], tags=["delta", "fees", "gst"]),
    src("src.delta-funding-article", "exchange_doc", "Funding Rate Explanation (Delta help centre)", "Delta Exchange",
        "https://www.delta.exchange/support/solutions/articles/80001177906-what-is-funding-in-perpetual-contracts-",
        "Delta's help article on funding: it ties the perpetual to spot; positive funding (perpetual above spot) means "
        "longs pay shorts, negative means shorts pay longs; it describes funding as continuous payments.",
        "the direction of funding payments", "primary", ["derivatives", "delta_venue"],
        excerpts=[("article", "Funding is the primary mechanism which tethers price of a perpetual contract to spot."),
                  ("article", "Funding is a series of continuous payments that are exchanged between longs and shorts in a "
                              "perpetual contract."),
                  ("article", "When a perpetual contract trades at a premium to spot, funding tends to be positive, i.e. longs "
                              "pay funding to shorts."),
                  ("article", "When a perpetual contract trades at a discount to spot, funding tends to be negative, i.e. "
                              "shorts pay funding to longs.")],
        limitations=["no formula, interest component or clamp in the article; it says 'continuous' while the India "
                     "product metadata gives a 28,800 s exchange interval - the India schedule notice (search result "
                     "only) says funding is exchanged at the 8-hourly times"],
        tags=["delta", "funding"]),
    src("src.delta-india-funding-schedule", "exchange_doc", "Update on Funding Exchange Schedule for Perpetual Contracts",
        "Delta Exchange India (help centre)",
        "https://deltaexchangeindia.freshdesk.com/support/solutions/articles/80001183756-update-on-funding-exchange-schedule-for-perpetual-contracts",
        "A notice that the 8-hourly timestamps used to compute the funding rate also became the times funding is "
        "exchanged. Seen only through a search engine's result: the page answered 404 to the automated reader.",
        "when funding is exchanged on Delta India", "primary", ["delta_venue", "derivatives"], access="blocked",
        review=SNIP,
        excerpts=[("search result snippet", "These times were already being used to compute the 8-hourly funding rate. "
                                            "Going forward, the funding exchange will also take place at these times.")],
        limitations=["the exact UTC times and the effective date were not readable: open the notice to confirm"],
        tags=["delta", "funding", "schedule"]),
    src("src.delta-india-insurance-fund", "exchange_doc", "What Is the Insurance Fund on Delta Exchange and When Does It Apply?",
        "Delta Exchange India (help centre)",
        "https://deltaexchangeindia.freshdesk.com/support/solutions/articles/80001177931-what-is-the-insurance-fund-on-delta-exchange-and-when-does-it-apply-",
        "When a liquidated position cannot be closed before its bankruptcy price, the insurance fund absorbs losses up "
        "to a threshold (5% on a contract per the search summary); beyond it auto-deleveraging (ADL) reduces profitable, "
        "highly leveraged opposite positions. Seen only through a search result.", "loss sharing after liquidation",
        "primary", ["derivatives", "delta_venue"], access="blocked", review=SNIP,
        excerpts=[("search result summary", "a loss within that 5% threshold is covered by the Insurance Fund")],
        limitations=["the 5% figure comes from an article last modified June 2025 per the search summary: confirm"],
        tags=["delta", "insurance fund", "adl", "liquidation"]),
    src("src.delta-userguide-liquidation", "exchange_doc", "Liquidation - Delta User Documentation", "Delta Exchange (user guide)",
        "https://delta-exchange.github.io/user-guide/docs/trading-guide/Liquidation",
        "How liquidation works: a position goes into liquidation when the mark price reaches its liquidation price; the "
        "liquidation engine takes it over at its bankruptcy price and works a limit order; failing that, it triggers "
        "auto-deleveraging.", "liquidation mechanics", "primary", ["derivatives", "delta_venue"],
        excerpts=[("Liquidation", "A position goes into liquidation when Mark Price reaches the Liquidation Price of the position."),
                  ("Liquidation", "the Liquidation Engine always takes over a position at its bankruptcy price."),
                  ("Liquidation", "When position size < 5 BTC, MM% = 0.5%"),
                  ("Liquidation", "When position size > 5 BTC, MM% = 0.5% + 0.075% * (position size - 5)"),
                  ("Liquidation", "then the Liquidation Engine cancels the limit order and triggers auto-deleveraging.")],
        limitations=["undated and not specific to Delta India; its maintenance-margin example (0.5%) differs from the "
                     "India BTCUSD metadata (0.25%)"], tags=["delta", "liquidation", "mark price"]),
    src("src.delta-userguide-margin", "exchange_doc", "Margin Explainer - Delta User Documentation", "Delta Exchange (user guide)",
        "https://delta-exchange.github.io/user-guide/docs/trading-guide/margin-explainer",
        "Initial and maintenance margin; requirements flat up to a position threshold, then rising linearly with size; "
        "isolated margin per position, with auto margin top-up for cross-like behaviour.", "margin rules", "primary",
        ["delta_venue", "derivatives"],
        excerpts=[("Margining Explainer", "Once position size crosses this threshold, margin requirement increases linearly "
                                          "with position size."),
                  ("Margining Explainer", "margin is explicitly assigned to each position and is not shared across positions.")],
        limitations=["undated, not India-specific"], tags=["delta", "margin", "isolated margin"]),
    # ---- vendors and data providers ----------------------------------------------------------------------------
    src("src.glassnode-api", "vendor_methodology", "API Setup (Glassnode docs)", "Glassnode", "https://docs.glassnode.com/basic-api/api",
        "Glassnode's API needs a key and a Professional plan; the Light API (Advanced plan) is capped at 50 calls a day, "
        "14 days of history and daily resolution.", "what on-chain data access would require", "primary", ["onchain"],
        excerpts=[("API Setup", "The Glassnode API is available to Professional subscribers"),
                  ("Light API", "is capped at 50 calls per day"), ("Light API", "is limited to 14 days of history")],
        limitations=["no key is configured for this module: on-chain metrics are shown as unavailable"],
        tags=["glassnode", "on-chain", "api"]),
    src("src.glassnode-finalization", "vendor_methodology", "Datapoint Finalization (Glassnode docs)", "Glassnode",
        "https://docs.glassnode.com/data/data-finalization",
        "Why the latest on-chain datapoints change after release: block confirmations, BTC block timestamps that are not "
        "monotonic, late exchange data, retrospective corrections, refined methodologies and new address labels. BTC "
        "data converges in about 2 hours; values may change even later.", "point-in-time caveats for on-chain data",
        "primary", ["onchain"],
        excerpts=[("Datapoint Finalization", "The latest released datapoint can be subject to change."),
                  ("BTC", "more than 50% of all datapoints settle within the first 20 minutes"),
                  ("caveat", "metric values may change even beyond the timescales discussed above"),
                  ("Other reasons for data mutability", "there can be additional causes for mutable data: retrospective "
                                                        "corrections, refined methodologies to compute a metric"),
                  ("Other reasons for data mutability", "or, in particular relevant for exchange-related metrics, additional "
                                                        "address labels.")],
        limitations=["undated; gives no explicit backtesting rule (it points to point-in-time metrics)"],
        tags=["glassnode", "revisions", "point in time"]),
    src("src.glassnode-realized-cap", "vendor_methodology", "The Foundational On-chain Metric: The Realized Cap",
        "Glassnode Insights", "https://research.glassnode.com/the-realized-cap-foundation/",
        "Realised cap values each coin at the price when it last transacted (its 'Pricestamp'); equivalently the "
        "cumulative realised profits minus losses. Old dormant coins (early miners, Satoshi) carry a realised value near "
        "zero.", "definition of realised cap", "primary", ["onchain"], published="2023-09-13", author="Checkmate and Glassnode",
        excerpts=[("article", "computed from the Pricestamps assigned to each coin at the time when it last transacted"),
                  ("article", "early miner and Satoshi coins have a realized value of $0")],
        limitations=["does not define MVRV here (a separate article); vendor education, not an independent test"],
        tags=["realized cap", "mvrv", "on-chain"]),
    src("src.bookmap-content", "education", "Explore Trading Techniques with Order Flow (Bookmap content hub)", "Bookmap",
        "https://bookmap.com/content",
        "A vendor's order-flow education hub (futures, stocks, supply/demand, absorption and exhaustion), with one crypto "
        "page (BTCUSDT perpetuals: liquidations, exhaustion, liquidity sweeps).", "order-flow vocabulary as taught by a "
        "tool vendor", "promotional", ["order_flow"],
        excerpts=[("BTCUSDT page summary", "liquidations, exhaustion, and liquidity sweeps shape BTCUSDT price action")],
        limitations=["sells the tool it teaches; says nothing about the limits of order-book data"],
        tags=["bookmap", "order flow", "heatmap"]),
    src("src.deribit-dvol", "vendor_methodology", "DVOL - Deribit Implied Volatility Index", "Deribit Insights",
        "https://insights.deribit.com/exchange-updates/dvol-deribit-implied-volatility-index/",
        "DVOL is the 30-day forward-looking annualised implied volatility from BTC options, built with a variance-swap "
        "method on the two expiries around 30 days; divide by sqrt(365) for an expected daily move.",
        "implied volatility measurement", "primary", ["derivatives"], published="2021-03-31", updated="2023-03-20",
        excerpts=[("What it measures", "It gives the 30 day (forward-looking) annualised expectation of volatility."),
                  ("Interpretation", "you should divide DVOL by the square root of 365 to get an estimate of the expected daily move")],
        limitations=["Deribit's own index of its own options; parameters may change"], tags=["dvol", "implied volatility", "options"]),
    # ---- regulators, central banks, statistics agencies -------------------------------------------------------
    src("src.sec-spot-etp-statement", "regulator", "Statement on the Approval of Spot Bitcoin Exchange-Traded Products",
        "U.S. Securities and Exchange Commission", "https://www.sec.gov/news/statement/gensler-statement-spot-bitcoin-011023",
        "On 10 Jan 2024 the SEC approved the listing and trading of spot bitcoin ETP shares, after the D.C. Circuit's "
        "Grayscale ruling; the Chair stressed this was not an approval or endorsement of bitcoin and listed its risks.",
        "the ETF event and its regulatory basis", "primary", ["macro"], published="2024-01-10", author="Chair Gary Gensler",
        excerpts=[("statement", "Today, the Commission approved the listing and trading of a number of spot bitcoin "
                                "exchange-traded product (ETP) shares."),
                  ("statement", "we did not approve or endorse bitcoin")],
        tags=["etf", "sec", "regulation"]),
    src("src.sec-terraform", "regulator", "SEC Charges Terraform and CEO Do Kwon with Defrauding Investors in Crypto Schemes",
        "U.S. Securities and Exchange Commission (press release 2023-32)", "https://www.sec.gov/news/press-release/2023-32",
        "The SEC alleges a multi-billion-dollar fraud around the 'algorithmic stablecoin' UST, which de-pegged in May "
        "2022 with its sister tokens falling close to zero.", "the Terra/UST collapse timeline", "primary", ["macro"],
        published="2023-02-16",
        excerpts=[("release", "UST depegged from the U.S. dollar"), ("release", "plummeted to close to zero")],
        limitations=["allegations in a complaint, not findings; no market-value-lost figure"], tags=["stablecoin", "terra", "ust"]),
    src("src.sec-ftx", "regulator", "SEC Charges Samuel Bankman-Fried with Defrauding Investors in Crypto Asset Trading Platform FTX",
        "U.S. Securities and Exchange Commission (press release 2022-219)", "https://www.sec.gov/news/press-release/2022-219",
        "The SEC alleges the undisclosed diversion of FTX customers' funds to Alameda Research and a virtually unlimited "
        "line of credit funded by customers.", "exchange failure and custody risk", "primary", ["macro", "foundations"],
        published="2022-12-13",
        excerpts=[("release", "the undisclosed diversion of FTX customers’ funds to Alameda Research LLC"),
                  ("release", "FTX’s collapse highlights the very real risks that unregistered crypto asset trading platforms can pose")],
        limitations=["allegations in a complaint at the time; the collapse date itself is not in the release"],
        tags=["ftx", "custody", "exchange failure"]),
    src("src.cftc-spoofing-guidance", "regulator", "Antidisruptive Practices Authority (interpretive guidance, 2013)",
        "U.S. Commodity Futures Trading Commission (Federal Register 2013-12365)",
        "https://www.cftc.gov/LawRegulation/FederalRegister/finalrules/2013-12365.html",
        "Spoofing - bidding or offering with the intent to cancel the bid or offer before execution - is prohibited; a "
        "violation needs some degree of intent beyond recklessness; a partial fill does not automatically exempt an order.",
        "why visible orders may not reflect intent to trade", "primary", ["order_flow"], published="2013-05-28",
        excerpts=[("interpretive guidance", "bidding or offering with the intent to cancel the bid or offer before execution"),
                  ("interpretive guidance", "requiring a market participant to act with some degree of intent, or scienter, "
                                            "beyond recklessness"),
                  ("interpretive guidance", "the Commission does not interpret a partial fill as automatically exempt from "
                                            "being classified as \"spoofing\"")],
        limitations=["US futures law; crypto venues outside CFTC jurisdiction police (or not) under their own rules"],
        tags=["spoofing", "order book", "manipulation"]),
    src("src.fed-fomc-calendar", "central_bank", "Meeting calendars, statements, and minutes (FOMC)", "Board of Governors of the Federal Reserve System",
        "https://www.federalreserve.gov/monetarypolicy/fomccalendars.htm",
        "The FOMC's scheduled meeting dates (2026: Jan 27-28, Mar 17-18*, Apr 28-29, Jun 16-17*, Jul 28-29, Sep 15-16*, "
        "Oct 27-28, Dec 8-9*; * = with a Summary of Economic Projections) and tentative 2027 dates.",
        "the scheduled macro event calendar", "primary", ["macro"], updated="2026-11-18",
        excerpts=[("2026 meetings", "December 8-9*"), ("note", "Each meeting date is tentative until confirmed at the meeting "
                                                              "immediately preceding it.")],
        limitations=["the calendar page gives no statement release time"], tags=["fomc", "fed", "calendar"]),
    src("src.bls-cpi-schedule", "statistics_agency", "Schedule of Releases for the Consumer Price Index", "U.S. Bureau of Labor Statistics",
        "https://www.bls.gov/schedule/news_release/cpi.htm",
        "CPI release dates at 08:30 (ET): October 2026 CPI on 10 Nov 2026, November 2026 CPI on 10 Dec 2026, then monthly "
        "through November 2027.", "the scheduled CPI calendar", "primary", ["macro"],
        excerpts=[("schedule", "November 2026 | Dec. 10, 2026 | 08:30 AM")],
        limitations=["lists only upcoming releases (Oct 2026 onward); past release dates need the BLS archive"],
        tags=["cpi", "inflation", "calendar"]),
    src("src.bis-crypto-carry", "academic", "Crypto carry (BIS Working Paper 1087)", "Bank for International Settlements",
        "https://www.bis.org/publ/work1087.htm",
        "The futures basis ('carry') in crypto is large (up to 60% a year, averaging above 10%) and time-varying, driven by "
        "trend-chasing demand for leverage from smaller investors and scarce arbitrage capital; high carry predicts crashes, "
        "and the arbitrage is risky because margins and liquidations spike in drawdowns.",
        "basis/carry evidence", "primary", ["derivatives", "price_behavior"], published="2023-04-04",
        author="Maik Schmeling, Andreas Schrimpf, Karamfil Todorov",
        excerpts=[("abstract", "can become very large (up to 60% p.a.)"), ("findings", "a high crypto carry predicts future price crashes"),
                  ("abstract", "risky due to spikes in margins and liquidations amid drawdowns")],
        limitations=["about dated futures (basis), not perpetual funding; sample ends 2022-23"], tags=["carry", "basis", "crash risk"]),
    src("src.bis-aug-2024", "central_bank", "The market turbulence and carry trade unwind of August 2024 (BIS Bulletin 90)",
        "Bank for International Settlements", "https://www.bis.org/publ/bisbull90.htm",
        "Volatility returned in early August 2024 as leveraged positions in stocks and currencies were unwound (FX carry "
        "trades of roughly ¥40 trillion), amplifying the reaction to weak US data; markets stabilised quickly.",
        "a cross-market deleveraging episode", "primary", ["macro"], published="2024-08-27",
        author="Matteo Aquilina, Marco Jacopo Lombardi, Andreas Schrimpf, Vladyslav Sushko",
        excerpts=[("key takeaways", "FX carry trades were hit hard by the deleveraging pressures."),
                  ("key takeaways", "Markets then stabilised quickly, and volatility receded.")],
        limitations=["the summary does not mention crypto; BTC's move that week is measured from Delta data, not from this"],
        tags=["carry trade", "deleveraging", "august 2024"]),
    src("src.imf-crypto-stocks", "central_bank", "Crypto Prices Move More in Sync With Stocks, Posing New Risks", "International Monetary Fund (blog)",
        "https://www.imf.org/en/Blogs/Articles/2022/01/11/crypto-prices-move-more-in-sync-with-stocks-posing-new-risks",
        "Bitcoin's daily correlation with the S&P 500 rose from 0.01 (2017-19) to 0.36 (2020-21); Bitcoin volatility "
        "explained about one-sixth of S&P 500 volatility during the pandemic.", "cross-market correlation regime change",
        "secondary", ["macro"], published="2022-01-11", author="Tobias Adrian, Tara Iyer, Mahvash S. Qureshi",
        excerpts=[("post", "a correlation coefficient of 0.01 in 2017–19"), ("post", "That correlation jumped to 0.36 for 2020–21")],
        limitations=["a blog summary of IMF research; one period; correlation is not causation"], tags=["correlation", "equities"]),
    # ---- academic -----------------------------------------------------------------------------------------------
    src("src.he-manela-perps", "academic", "Fundamentals of Perpetual Futures", "arXiv (2212.06888)",
        "https://arxiv.org/abs/2212.06888",
        "No-arbitrage prices for perpetual futures (frictionless) and bounds with trading costs; funding (longs pay shorts "
        "in proportion to the perpetual-spot gap) keeps the price anchored; crypto deviations are larger than in "
        "traditional currency markets; an implied arbitrage strategy has high Sharpe ratios.",
        "the theory and evidence of funding and perpetual pricing", "primary", ["derivatives"], published="2022-12-13",
        updated="2026-09-17", author="Songrun He, Asaf Manela, Omri Ross, Victor von Wachter",
        excerpts=[("abstract", "long investors periodically pay shorts a funding rate proportional to this difference"),
                  ("abstract", "deviations from these prices in crypto are larger than in traditional currency markets"),
                  ("abstract", "An implied arbitrage strategy yields high Sharpe ratios.")],
        limitations=["a working paper (v7); gross of the costs a retail account pays"], tags=["perpetual", "funding", "arbitrage"]),
    src("src.liu-tsyvinski", "academic", "Risks and Returns of Cryptocurrency", "NBER Working Paper 24877 (Review of Financial Studies 34(6), 2021)",
        "https://www.nber.org/papers/w24877",
        "Crypto returns have no exposure to most stock-market, macroeconomic, currency or commodity factors; there is a "
        "strong time-series momentum effect; investor-attention proxies forecast returns.",
        "momentum and attention evidence (sample to 2018)", "primary", ["price_behavior", "macro"], published="2018-08",
        author="Yukun Liu, Aleh Tsyvinski",
        excerpts=[("abstract", "there is a strong time-series momentum effect"),
                  ("abstract", "Cryptocurrencies have no exposure to most common stock market and macroeconomic factors."),
                  ("abstract", "proxies for investor attention strongly forecast cryptocurrency returns")],
        limitations=["sample ends around 2018, before institutional and ETF participation; later correlations rose (IMF)"],
        tags=["momentum", "factors"]),
    src("src.makarov-schoar", "academic", "Trading and arbitrage in cryptocurrency markets", "Journal of Financial Economics 135(2), 293-319 (LSE Research Online)",
        "https://researchonline.lse.ac.uk/id/eprint/100409/",
        "Large recurrent arbitrage gaps across exchanges, much larger across countries than within (capital controls); a "
        "common component of signed volume explains 80% of bitcoin returns.", "fragmented liquidity and price discovery",
        "primary", ["market_structure", "order_flow"], published="2020", author="Igor Makarov, Antoinette Schoar",
        excerpts=[("abstract", "Cryptocurrency markets exhibit periods of large, recurrent arbitrage opportunities across exchanges."),
                  ("abstract", "The common component explains 80% of bitcoin returns.")],
        limitations=["sample 2017-2018 (incl. the 'kimchi premium' period); venues and arbitrage have changed since"],
        tags=["arbitrage", "fragmentation", "price discovery"]),
    src("src.harvey-liu-zhu", "academic", "... and the Cross-Section of Expected Returns", "NBER Working Paper 20592 (Review of Financial Studies 2016)",
        "https://www.nber.org/papers/w20592",
        "After hundreds of tested factors, a new one needs a t-statistic above 3.0, not 2.0; most claimed findings in "
        "financial economics are likely false.", "multiple-testing standard for strategy evidence", "primary",
        ["risk_process"], published="2014-10", author="Campbell R. Harvey, Yan Liu, Heqing Zhu",
        excerpts=[("abstract", "needs to clear a much higher hurdle, with a t-ratio greater than 3.0"),
                  ("abstract", "most claimed research findings in financial economics are likely false")],
        limitations=["about equity factors; the logic applies to any search over many strategies"], tags=["multiple testing", "overfitting"]),
    src("src.baur-time-of-day", "academic", "Bitcoin time-of-day, day-of-week and month-of-year effects in returns and trading volume",
        "Finance Research Letters 31, 78-92 (RePEc listing)", "https://ideas.repec.org/a/eee/finlet/v31y2019icp78-92.html",
        "With over 15 million observations from seven exchanges, time-specific anomalies in returns appear but are not "
        "persistent across time; trading activity differs persistently (lower in local evenings and at weekends). Read "
        "through its abstract.", "calendar-effect evidence", "primary", ["price_behavior"], published="2019",
        author="Dirk G. Baur, Daniel Cahill, Keith Godfrey, Zhangxin (Frank) Liu",
        excerpts=[("abstract", "we find time-specific anomalies in returns but no persistent effects across time"),
                  ("abstract", "we find persistent differences in trading activity across all exchanges")],
        limitations=["abstract only; sample ends before 2019"], tags=["time of day", "weekday", "calendar effects"]),
    src("src.katsiampa-garch", "academic", "Volatility estimation for Bitcoin: A comparison of GARCH models",
        "Economics Letters 158, 3-6 (RePEc listing)", "https://ideas.repec.org/a/eee/ecolet/v158y2017icp3-6.html",
        "Among GARCH-family models compared on Bitcoin prices, the AR-CGARCH model fitted best, pointing to both a "
        "short-run and a long-run component of the conditional variance.",
        "volatility clustering evidence", "primary", ["price_behavior"], published="2017", author="Paraskevi Katsiampa",
        excerpts=[("abstract", "We explore the optimal conditional heteroskedasticity model with regards to goodness-of-fit "
                               "to Bitcoin price data."),
                  ("abstract", "It is found that the best model is the AR-CGARCH model,"),
                  ("abstract", "highlighting the significance of including both a short-run and a long-run component of the "
                               "conditional variance.")],
        limitations=["abstract only (the author's repository refused the automated reader); model choice differs across "
                     "later studies; Gaussian errors assumed"], tags=["volatility", "garch", "clustering"]),
    src("src.tradingview-repainting", "education", "Repainting (Pine Script v6 User Manual)", "TradingView",
        "https://www.tradingview.com/pine-script-docs/concepts/repainting/",
        "Repainting is script behaviour that makes historical and realtime calculations differ; a higher-timeframe "
        "request with lookahead and no offset returns future data on historical bars ('dangerously misleading'); confirmed "
        "bars and the [1] offset avoid it.", "indicator look-ahead and repainting pitfalls", "primary", ["technical_analysis"],
        excerpts=[("definition", "script behavior causing historical vs realtime calculations or plots to behave differently"),
                  ("Future leak with request.security()", "will return data from the future on historical bars, which is "
                                                          "dangerously misleading")],
        tags=["repainting", "look-ahead", "pine script"]),
    src("src.youtube-captions-api", "exchange_doc", "Captions: download (YouTube Data API v3 reference)", "Google for Developers",
        "https://developers.google.com/youtube/data/reference/rest/v3/captions/download",
        "Downloading a caption track through the official API requires the user to have permission to edit the video "
        "(scopes youtube.force-ssl or youtubepartner) and costs 200 quota units.", "why the server cannot download other "
        "people's captions", "primary", ["risk_process"],
        excerpts=[("Authorization", "This method requires the user to have permission to edit the video.")],
        tags=["youtube", "captions", "api"]),
    # ---- news and dated reports (secondary) -------------------------------------------------------------------
    src("src.news-oct-2025-liquidations", "news", "The October 10 crypto crash explained (CoinGecko, citing CoinGlass)",
        "CoinGecko (Learn)", "https://www.coingecko.com/learn/october-10-crypto-crash-explained",
        "After a 100% tariff on Chinese imports was announced on 10 Oct 2025, forced closures across crypto derivatives "
        "venues exceeded $19 billion by CoinGlass's tally; by 11 Oct bitcoin had fallen to $104,782 in the article's "
        "figures. (Decrypt's report of the same event refused the automated reader.)",
        "a dated liquidation-cascade case", "secondary", ["price_behavior", "derivatives"], published="2025-10",
        excerpts=[("article", "with total forced closures reaching over $19 billion according to data from Coinglass"),
                  ("article", "President Donald Trump posted on Truth Social announcing a 100% tariff on all Chinese imports"),
                  ("article", "By the time the dust settled on October 11, Bitcoin had fallen to $104,782 (down 14.5%)")],
        limitations=["a data aggregator's article; liquidation totals are a vendor's tally of what venues publish, not "
                     "measured events; the exact publication day was not shown"],
        tags=["liquidations", "october 2025"]),
    src("src.news-oct-2025-ath", "news", "Bitcoin hits new all-time high above $125,000 (The Block)", "The Block",
        "https://www.theblock.co/post/373369/bitcoin-hits-new-all-time-high-crosses-125000-for-the-first-time-as-uptober-momentum-builds",
        "BTC set a record above $125,000 early on Sunday 5 Oct 2025 (The Block's report); on Delta India's own BTCUSD the "
        "daily high peaked at 126,205.5 on 6 Oct (src.delta-market-data-api).", "the 2025 cycle high", "secondary",
        ["price_behavior"], published="2025-10-05",
        excerpts=[("article", "Bitcoin's price hit a new all-time high above $125,000 early Sunday morning")],
        limitations=["index and venue highs differ by a few hundred dollars"], tags=["all-time high", "october 2025"]),
    src("src.news-nov-2026-bear", "news", "Bitcoin's 2025-2026 decline (Crypto Briefing, November 2026)", "Crypto Briefing",
        "https://cryptobriefing.com/bitcoin-falls-23-november-2026-bear-market/",
        "A news report of the 2026 bear market: bitcoin 'fell to roughly $62,000 in mid-November 2026', close to 50% below "
        "its October 2025 peak near $126,000, with US spot bitcoin ETF net outflows of around $1.9 billion during the "
        "sell-off. (A search result had attributed other figures to this page - a $55,254 low and $4.14 billion of "
        "outflows - that the page itself does not contain; they are not used.)", "the current drawdown's context",
        "secondary", ["price_behavior", "macro"], published="2026-11",
        excerpts=[("article", "fell to roughly $62,000 in mid-November 2026"),
                  ("article", "US spot Bitcoin ETFs saw net outflows of around $1.9 billion during the sell-off"),
                  ("article", "Bitcoin peaked near $126,000 in October 2025, which puts the current price close to 50% "
                              "below that high.")],
        limitations=["approximate figures; Delta's own BTCUSD daily bars (src.delta-market-data-api) show a lower low "
                     "(55,129.0 on 21 Nov 2026), so the article is context only"],
        tags=["bear market", "2026", "etf outflows"]),
    src("src.bitmex-ddos-2020", "exchange_doc", "DDoS attack, 13 March 2020 (BitMEX announcement)", "BitMEX",
        "https://www.bitmex.com/blog/site-announcement/ddos-attack-13-march-2020",
        "BitMEX's account of two DDoS attacks at 02:16 and 12:56 UTC on 13 March 2020, during the 12-13 March crash.",
        "the March 2020 crash's venue outage", "primary", ["price_behavior", "risk_process"], published="2020-03-13",
        review=SNIP, access="unchecked",
        excerpts=[("search summary", "We have identified the root cause of two DDoS attacks at 02:16 UTC and 12:56 UTC, 13 March 2020.")],
        limitations=["the venue's own account; outlets differ on the outage's length and the attack timing"],
        tags=["march 2020", "outage", "bitmex"]),
    src("src.news-usdc-svb", "news", "$3.3 Billion of USDC Reserve Risk Removed, Dollar De-peg Closes (Circle press release)",
        "Circle (press room)",
        "https://www.circle.com/pressroom/3-3-billion-of-usdc-reserve-risk-removed-dollar-de-peg-closes",
        "The issuer's statement after the US authorities' backstop: the $3.3 billion USDC reserve deposit at Silicon "
        "Valley Bank (about 8% of reserves) would be fully available when US banks opened.", "a stablecoin de-peg case",
        "primary", ["macro"], published="2023-03-13", authority_note="the issuer's own statement about its reserves",
        excerpts=[("press release", "The $3.3B USDC reserve deposit held at Silicon Valley Bank, about 8% of the USDC total reserve"),
                  ("press release", "will be fully available when U.S. banks open tomorrow morning.")],
        limitations=["an interested party's statement; the trading low is taken from the Federal Reserve note "
                     "(src.fed-svb-stablecoins)"],
        tags=["stablecoin", "usdc", "svb", "de-peg"]),
    src("src.fed-svb-stablecoins", "central_bank", "In the Shadow of Bank Runs: Lessons from the Silicon Valley Bank "
        "Failure and Its Impact on Stablecoins (FEDS Notes)", "Board of Governors of the Federal Reserve System",
        "https://www.federalreserve.gov/econres/notes/feds-notes/in-the-shadow-of-bank-run-lessons-from-the-silicon-valley-bank-failure-and-its-impact-on-stablecoins-20251217.html",
        "A Federal Reserve staff note on the March 2023 run on USDC: Circle could not withdraw $3.3 billion of reserves "
        "from SVB (about 8%); at its trough USDC traded at 86 cents to the dollar; the price fully recovered once Circle "
        "began processing redemptions on Monday 13 March.", "the de-peg's size and timing", "primary", ["macro"],
        published="2025-12-17", author="Chuan Du, Ria Sonawane, Cy Watsky",
        excerpts=[("note", "At its trough, USDC traded at 86 cents to the dollar."),
                  ("note", "Circle announced that it was unable to withdraw $3.3 billion of USDC reserves from SVB"),
                  ("note", "fully recovered once Circle began processing redemptions on Monday, March 13.")],
        limitations=["staff analysis, not an official Board position"], tags=["stablecoin", "usdc", "svb", "bank run"]),
    # ---- the project's own studies (internal) ------------------------------------------------------------------
    src("src.internal-btc-deep-backtest", "internal_study", "BTC deep backtest of 334 strategies (1 Nov 2026)", "this project (antigravity research)",
        "internal:engine/research/btc_deep_2026_10",
        "334 OHLCV strategies on Binance BTCUSDT spot 1-minute data (2017-08 to 2026-10) with Delta India costs (taker "
        "0.05% + 18% GST + 2 bp slippage = 7.9 bp a leg) and funding: the best full-period t-stat 2.84 was below the "
        "~3.41 expected from luck alone; the train-picked top 10 went from +47% to -4.9% out of sample. It also found the "
        "engine's backtest harness used stale context and leaked forming 4-hour bars.", "evidence on intraday BTC rules "
        "after costs", "primary", ["price_behavior", "risk_process", "technical_analysis"], published="2026-11-01",
        authority_note="first-hand measurement in this project; other venue's data (Binance), Delta's costs",
        limitations=["Binance spot prices, not Delta's perpetual; the harness bugs it found mean earlier qualification "
                     "runs are unreliable"],
        excerpts=[("research note, result", "best full-period t 2.84 vs ~3.41 expected max under null (Bonferroni 3.62), "
                                            "so nothing beats luck."),
                  ("research note, result", "Same rule on 2018-22 only: top 10 +47.1% -> -4.9% in 2023-26 (3/10 stayed positive)."),
                  ("research note, summary", "the engine's backtest harness evaluates on 3h30m-stale context + leaks forming 4h bars"),
                  ("research note, engine finding 2", "BuildAt includes the 1h/4h candle still forming at its cut-off with "
                                                      "FINAL OHLC -> 4h closes after the entry on 12.5% of evaluations."),
                  ("research note, engine finding 2", "Close_High_Range_ADX_Long +343% harness vs -97% corrected.")],
        tags=["internal", "backtest", "no edge"]),
    src("src.internal-session-lab", "internal_study", "Session Strategy Lab: 880 intraday crypto variants (1 Nov 2026)", "this project (antigravity research)",
        "internal:engine/research/session_lab_2026_11",
        "A pre-registered search of 880 intraday variants on six perpetuals (Binance USDT-M 1m, 2021 to Oct 2026) with "
        "Delta costs including maker and stop entries: one variant was eligible in 2021-23 and it failed the unseen "
        "2024-Sep 2025 hold-out (-$12.5k, t -2.15); opening-range breakouts were mostly gross-positive (481 of 648) but "
        "only 66 net-positive; intraday edges decayed after 2021.", "evidence on session/ORB rules after costs",
        "primary", ["price_behavior", "risk_process"], published="2026-11-01",
        authority_note="first-hand, pre-registered; other venue's data",
        excerpts=[("research note, summary", "1 eligible in 2021-23, it FAILED the unseen 2024-Sep 2025 hold-out (-$12.5k); "
                                             "intraday edges decayed since 2021"),
                  ("research note, result", "ORB 481/648 gross-positive but 66 net-positive")],
        tags=["internal", "orb", "hold-out"]),
    src("src.internal-crypto-intraday20", "internal_study", "Crypto Intraday 20 study (Oct-Nov 2026)", "this project",
        "internal:crypto_intraday20",
        "Twenty intraday crypto strategies tested with Delta's taker fees: none passed; gross returns were smaller than "
        "the fees.", "evidence that fees dominate short-horizon rules", "primary", ["risk_process"], published="2026-11-01",
        authority_note="first-hand measurement",
        excerpts=[("research note, result", "all 20 = -$168,948 net on 8,942 trades but only -$3,029 BEFORE costs, so the "
                                            "losses are fees on rules with no edge."),
                  ("research note, result", "Nov 2025-Sep 2026: 0/20 profitable.")],
        tags=["internal", "fees"]),
    src("src.internal-bitcoin-desk-review", "internal_study", "Bitcoin desk: real money vs paper, trade by trade (28 Nov 2026)",
        "this project (World Market Info build session)", "internal:delta-live/crypto-desk-review-2026-11-28",
        "The 32 picked bitcoin/ether strategies made +141.5R (+Rs 13.7 lakh) on paper before they were picked and "
        "-59.4R (-Rs 6.2 lakh) after; the 207 real copies on Delta followed their paper twins closely (paper -39.4R vs "
        "real -34.1R on the same trades); real P&L -$9.76 = paper price moves +$10.30, late switch-on copies -$14.18, "
        "other entries -$0.32, exits +$8.46, Delta fees -$14.01.", "selection bias and costs measured on this venue",
        "primary", ["risk_process", "delta_venue"], published="2026-11-28",
        authority_note="first-hand, on the configured venue, with real fills",
        excerpts=[("analysis output (coverage)", "1 before its pick n 308 won 51% R +141.5 (+0.459/trade)"),
                  ("analysis output (coverage)", "2 after its pick, copied (real closed) n 198 won 27% R -54.5 (-0.275/trade)"),
                  ("analysis output (same trades)", "SAME TRADES, in paper R: paper net -39.4R real net -34.1R gap +5.3R"),
                  ("analysis output (dollars)", "DOLLARS at the real size: paper +21.13 real -9.76 (all 207: -9.76); real fees 14.01"),
                  ("analysis output (risk quartiles)", "risk quartile 1: 1-contract risk $0.05-$0.34 n 51 paper R -17.6 "
                                                       "real R -13.2 real $ -3.45 fees/risk 0.28R"),
                  ("desk event, 28 Nov 2026", "TH-06 BTCUSD: its stop or target was refused (legs: the stop 60163.25 is on "
                                              "the wrong side of the fill 60159.0)")],
        limitations=["the analysis inputs are a snapshot of the desk's records taken 28 Nov 2026"],
        tags=["internal", "selection bias", "fees"]),
    src("src.internal-box-disk-full", "internal_study", "The data host's disk filled and its database stopped (23 Nov 2026)",
        "this project (operations)", "internal:ops/box-disk-full-2026-11-23",
        "The app host's disk reached 0 bytes free; its local database exited with code 14 and stayed down for about "
        "18.5 hours while the container list still showed it as up, so the desks and their records were blind for that "
        "time.", "operational risk: stale or missing data", "primary", ["risk_process"], published="2026-11-23",
        authority_note="first-hand incident record",
        excerpts=[("incident note", "exited with code 14 and did not come back for about 18.5 h")],
        limitations=["an incident note, not a study"], tags=["internal", "operations", "outage"]),
    src("src.internal-delta-data-cutover", "internal_study", "Crypto desks moved onto Delta market data (31 Jul 2026)",
        "this project (antigravity engines)", "internal:antigravity/delta-data-cutover-2026-07-31",
        "When the crypto engines moved every input onto Delta's own feeds, Delta's websocket refused a liquidations "
        "subscription ('subscription forbidden on this invalid channel'), so liquidation-based strategies were switched off; "
        "Delta quotes sizes in contracts and funding as a percent, which silently breaks adapters that expect units or decimals.",
        "what the venue's data does not provide, and unit pitfalls", "primary", ["delta_venue", "order_flow"],
        published="2026-07-31", authority_note="first-hand engineering finding on the venue",
        limitations=["an engineering note, not a published study"],
        excerpts=[("engineering note", "Delta refuses the subscription (`subscription forbidden on this invalid channel`) "
                                       "and has no equivalent."),
                  ("engineering note", "size is in CONTRACTS on trades, candles and depth (÷1000 for BTC); funding is a "
                                       "PERCENT not a decimal (÷100")],
        tags=["internal", "liquidations", "units"]),
]
