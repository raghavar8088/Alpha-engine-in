"""World Market Info (BTC) - historical case studies (28 Nov 2026).

Each case keeps three things apart: the dated timeline (every entry with its sources), what could be known at the time,
and what was learned only afterwards. Numbers measured on Delta India come from the venue's own candles (stored as
dated reads on src.delta-market-data-api); events before Delta's listing (Dec 2023) carry no Delta measurement, and
Delta's thin early book (until March 2024) is measured on the mark price, which follows the spot index. A case is one
observation: none of them is evidence that the next event will look the same."""

R = {"status": "reviewed", "verified_at": "2026-11-28", "by": "researcher (World Market Info build)"}
NC = {"status": "needs_check", "verified_at": "2026-11-28", "by": "researcher: part of the timeline rests on a search result"}
DMD = "src.delta-market-data-api"


def T(at, what, *sources):
    return {"at": at, "what": what, "source_ids": list(sources)}


def case(id, title, start, end, category, summary, timeline, knowable_then, learned_after, lessons, limits, sources,
         claims=(), delta=None, tags=(), review=R):
    return {"id": f"case.{id}", "asset": "BTC", "category": category, "title": title, "start": start, "end": end,
            "summary": summary, "timeline": timeline, "knowable_then": list(knowable_then),
            "learned_after": list(learned_after), "lessons": list(lessons), "limits": list(limits),
            "source_ids": list(sources), "claim_ids": [f"clm.{c}" for c in claims],
            "delta_window": delta or {"available": False, "note": "before Delta India listed BTCUSD (18 Dec 2023)"},
            "tags": list(tags), "review": review}


CASES = [
    case("march-2020-crash", "March 2020: the crash and a venue outage", "2020-03-12", "2020-03-13", "price_behavior",
         "During the March 2020 crash a major derivatives venue reported denial-of-service attacks at two moments of the "
         "sell-off. Delta India's BTCUSD did not exist yet, so nothing is measured here.",
         [T("2020-03-13", "BitMEX reports two DDoS attacks, at 02:16 and 12:56 UTC (its own account, read through a search "
                          "result)", "src.bitmex-ddos-2020")],
         ["that the venue was slow or unreachable, as traders experienced it"],
         ["the venue's root-cause account, published afterwards"],
         ["venues can fail when moves are largest: a stop or hedge that lives on one venue may not work then",
          "operational failure belongs in any test of a strategy that relies on stops or liquidation distance"],
         ["no Delta data (the venue listed BTCUSD in December 2023)",
          "the venue's account was seen only through a search result; the crash's price path is not stated here from a "
          "verified source"],
         ["src.bitmex-ddos-2020"], claims=["march-2020-outage", "operational-risk-venues"],
         tags=["march 2020", "outage"], review=NC),
    case("terra-may-2022", "May 2022: the UST de-peg", "2022-05", "2023-02-16", "macro",
         "The algorithmic stablecoin UST lost its dollar peg in May 2022 and its sister token fell close to zero; nine "
         "months later the SEC charged its issuer and CEO with fraud.",
         [T("2022-05", "UST loses its dollar peg; its sister token falls close to zero (as the SEC's release describes)",
            "src.sec-terraform"),
          T("2023-02-16", "the SEC charges Terraform Labs and its CEO with defrauding investors", "src.sec-terraform")],
         ["UST trading below one dollar on public venues", "that UST was an algorithmic design, not backed by reserves"],
         ["the alleged fraud, set out by the SEC in February 2023"],
         ["a stablecoin's peg is only as good as what backs it, and an algorithmic design can fail within days",
          "allegations and facts arrive months later: an event study may use only what was public at the time"],
         ["no Delta data (before the venue's listing)", "the release states allegations"],
         ["src.sec-terraform"], claims=["terra-collapse"], tags=["stablecoin", "terra"]),
    case("ftx-nov-2022", "November 2022: the FTX collapse", "2022-11", "2022-12-13", "risk_process",
         "A large venue failed; the SEC later alleged that customer funds had been diverted to an affiliated trading "
         "firm.",
         [T("2022-11", "FTX collapses (the SEC's release refers to the collapse)", "src.sec-ftx"),
          T("2022-12-13", "the SEC charges FTX's founder, alleging customer funds were diverted to Alameda Research",
            "src.sec-ftx")],
         ["that withdrawals were failing (the collapse itself)"],
         ["the alleged diversion of customer funds, set out by the SEC in December 2022"],
         ["a balance on a venue is a claim on that venue, separate from the trade's own risk",
          "venue failure hits every position and balance on the venue at once"],
         ["no Delta data (before the venue's listing)", "the release states allegations"],
         ["src.sec-ftx"], claims=["exchange-custody-counterparty"], tags=["ftx", "venue risk", "custody"]),
    case("usdc-svb-mar-2023", "March 2023: USDC and Silicon Valley Bank", "2023-03-10", "2023-03-13", "macro",
         "Circle could not withdraw $3.3 billion of USDC's reserves from the failed Silicon Valley Bank; USDC traded as "
         "low as 86 cents before recovering once redemptions resumed.",
         [T("2023-03-10", "Circle cannot withdraw $3.3 billion of USDC reserves (about 8%) from the failed SVB",
            "src.fed-svb-stablecoins", "src.news-usdc-svb"),
          T("2023-03", "at its trough USDC trades at 86 cents to the dollar", "src.fed-svb-stablecoins"),
          T("2023-03-13", "USDC's price fully recovers once Circle begins processing redemptions on Monday 13 March",
            "src.fed-svb-stablecoins")],
         ["Circle's disclosure of its SVB exposure", "USDC's trading price"],
         ["that depositors would be backstopped and the peg would recover"],
         ["a price quoted in a de-pegged stablecoin is not a dollar price: with USDC at 86 cents, a BTC/USDC quote would "
          "sit about 16% above BTC's dollar price (1 / 0.86 = 1.16)",
          "stablecoins carry bank and reserve risk like any deposit"],
         ["no Delta data (before the venue's listing)", "the exact hour of the trough is not in a stored source"],
         ["src.fed-svb-stablecoins", "src.news-usdc-svb"], claims=["usdc-depeg-2023"], tags=["usdc", "stablecoin"]),
    case("spot-etf-jan-2024", "January 2024: spot bitcoin ETFs approved", "2024-01-10", "2024-01-31", "macro",
         "The SEC approved spot bitcoin ETPs on 10 January 2024. On Delta's mark price BTC made its 8-12 January high on "
         "11 January and then fell about a fifth by 23 January. Delta's own BTCUSD book was still nearly empty, so its trade prices are not "
         "used.",
         [T("2024-01-10", "the SEC approves the listing and trading of spot bitcoin ETP shares", "src.sec-spot-etp-statement"),
          T("2024-01-11", "Delta's mark price reaches 48,963.8, the high of 8-12 January", DMD),
          T("2024-01-23", "the mark price's lowest low from 11 to 31 January: 38,558.7, about 21% below the 11 January high",
            DMD)],
         ["the approval, announced on 10 January", "BTC's price into the decision"],
         ["the fall of about a fifth over the following two weeks, on this measure"],
         ["a scheduled, widely followed event can be followed by a fall; one case says nothing about the next",
          "a newly listed contract's trade prices are not market prices: Delta's BTCUSD traded a median 0 contracts a "
          "day that month"],
         ["measured on the mark price, which follows Delta's spot index, not on trades on Delta",
          "a single event, with no counterfactual"],
         ["src.sec-spot-etp-statement", DMD], claims=["spot-etf-approval", "delta-history-depth"],
         delta={"available": True, "series": "MARK:BTCUSD (1d)", "note": "trade candles exist but the book was nearly "
                                                                          "empty: single-price bars on 0-21 contracts"},
         tags=["etf", "sec", "sell the news"]),
    case("halving-apr-2024", "April 2024: the fourth halving", "2024-04-20", "2024-05-20", "foundations",
         "Block 840,000 cut the subsidy to 3.125 BTC on 20 April 2024, a date known years ahead. On Delta's BTCUSD the "
         "30 days before fell slightly and the 30 days after rose about 10%.",
         [T("2024-04-20", "block 840,000: the block subsidy halves to 3.125 BTC", "src.bitcoin-wiki-controlled-supply"),
          T("2024-03-21", "Delta BTCUSD daily close 65,517.5 (thirty days before)", DMD),
          T("2024-04-20", "daily close 64,941.5 (19 April: 63,826.0)", DMD),
          T("2024-05-20", "daily close 71,495.5, thirty days after: +10.1% from the halving-day close", DMD)],
         ["the halving date, within weeks, years in advance", "the issuance cut it implied"],
         ["the price path after it, on this venue"],
         ["a halving is a scheduled event: whatever it does to price must work through expectations of a known date",
          "one halving falls inside Delta's data; the 30-day window is a choice that changes the answer"],
         ["one observation; earlier halvings predate the venue",
          "Delta's book had only just become liquid (23 March 2024)"],
         ["src.bitcoin-wiki-controlled-supply", DMD], claims=["halving-history", "halving-price-argument"],
         delta={"available": True, "series": "BTCUSD (1d)", "note": "within the liquid period (from 23 Mar 2024)"},
         tags=["halving", "supply"]),
    case("aug-2024-carry-unwind", "August 2024: a cross-market deleveraging", "2024-08-01", "2024-08-08", "macro",
         "In early August 2024 leveraged positions in stocks and currencies were unwound, amplifying the reaction to "
         "weak US data. On Delta's BTCUSD the low came in one hour on 5 August, 24% below the 31 July close; within "
         "three days most of the fall was recovered.",
         [T("2024-08", "leveraged positions in stocks and currencies, FX carry trades among them, are unwound, amplifying "
                       "the reaction to weak US data; markets stabilise quickly (BIS)", "src.bis-aug-2024"),
          T("2024-07-31", "Delta BTCUSD daily close 64,634.0", DMD),
          T("2024-08-05", "the 06:00 UTC hour reaches 48,980.0, 24.2% below the 31 July close; the day closes at 53,994.0",
            DMD),
          T("2024-08-08", "daily close 61,695.5", DMD)],
         ["the deleveraging as it happened across markets"],
         ["that markets stabilised within days", "the BIS's account of the unwind (published 27 August)"],
         ["a shock that starts outside crypto can reach BTC through the same deleveraging",
          "the worst of the fall came within hours: daily closes understate intraday risk"],
         ["the BIS bulletin does not mention bitcoin: the link here is timing, not a measured cause",
          "one venue's prices"],
         ["src.bis-aug-2024", DMD], claims=["aug-2024-deleveraging", "btc-equity-correlation-rose"],
         delta={"available": True, "series": "BTCUSD (1d, 1h)", "note": "within the liquid period"},
         tags=["carry trade", "deleveraging", "august 2024"]),
    case("oct-2025-record-and-crash", "October 2025: a record high, then the largest liquidation wave", "2025-10-05",
         "2025-10-11", "price_behavior",
         "BTC set a record above $125,000 on 5 October 2025 (126,205.5 on Delta on 6 October). On 10 October, after a "
         "100% tariff on Chinese imports was announced, forced closures across venues exceeded $19 billion by "
         "CoinGlass's tally; on Delta one hour fell 11%.",
         [T("2025-10-05", "BTC sets a record above $125,000 early on Sunday (The Block)", "src.news-oct-2025-ath"),
          T("2025-10-06", "Delta BTCUSD daily high 126,205.5", DMD),
          T("2025-10-10", "a 100% tariff on all Chinese imports is announced (CoinGecko's account)",
            "src.news-oct-2025-liquidations"),
          T("2025-10-10", "on Delta the 21:00 UTC hour falls from 114,221.5 to 101,684.5 (-11.0%) on the last price; the "
                          "mark price touches 101,851.9", DMD),
          T("2025-10-11", "CoinGecko, citing CoinGlass, reports forced closures above $19 billion and BTC at $104,782 by "
                          "its figures", "src.news-oct-2025-liquidations")],
         ["the record high", "the tariff announcement", "the price fall as it happened"],
         ["the size of the liquidation wave (vendor tallies published afterwards)"],
         ["a record high and a record liquidation wave came within days: crowded leverage is the setting, not a timer",
          "venue and aggregator lows differ: 101,684.5 on Delta against $104,782 in CoinGecko's account",
          "Delta's mark price fell almost as far as its last price, so the low was not only a thin-book wick"],
         ["Delta publishes no liquidation feed: forced closures on this venue cannot be counted",
          "the announcement's exact time is not in a stored source"],
         ["src.news-oct-2025-ath", "src.news-oct-2025-liquidations", DMD],
         claims=["liquidation-cascade-mechanism", "liquidation-totals-are-tallies", "no-liquidation-feed", "three-prices"],
         delta={"available": True, "series": "BTCUSD and MARK:BTCUSD (1d, 1h)", "note": "within the liquid period"},
         tags=["record high", "liquidations", "october 2025"]),
    case("decline-2025-2026", "October 2025 to November 2026: a fall of more than half", "2025-10-06", "2026-11-28",
         "price_behavior",
         "From its 6 October 2025 high, Delta's BTCUSD fell 53% on daily closes by 30 June 2026 and 56% on daily lows by "
         "21 November 2026. The drawdown is still open.",
         [T("2025-10-06", "Delta BTCUSD daily high 126,205.5 (close 124,628.0)", DMD),
          T("2026-06-30", "lowest daily close since the high: 58,611.5 (-53.0%)", DMD),
          T("2026-11", "one report puts US spot ETF net outflows at around $1.9 billion during the November sell-off",
            "src.news-nov-2026-bear"),
          T("2026-11-21", "lowest daily low since the high: 55,129.0 (-56.3%)", DMD)],
         ["each day's price and drawdown", "ETF flow reports as they were published"],
         ["where (or whether) the drawdown ends"],
         ["drawdowns of more than half have happened before and happened again: position size has to survive them",
          "close-based and wick-based measures give different depths and dates"],
         ["open: a later low would deepen it", "news figures differ from the venue's (src.news-nov-2026-bear)"],
         ["src.news-nov-2026-bear", DMD], claims=["drawdown-2025-2026", "etf-outflows-nov-2026"],
         delta={"available": True, "series": "BTCUSD (1d)", "note": "within the liquid period"},
         tags=["drawdown", "bear market"]),
]
