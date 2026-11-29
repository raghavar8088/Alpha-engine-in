"""World Market Info (BTC) - videos analysed for the curated knowledge base (28 Nov 2026).

Each video's transcript (YouTube captions or auto-captions, fetched on the owner's PC through the Trading Video Lab;
no media downloaded, no frames inspected) was read by the researcher. The server keeps only the cited moments
(short excerpts with their start times) and the researcher's summary; the full transcripts stay in the Lab's evidence
folder on the PC. Rules are labelled stated / inferred / proposed / unspecified, and a rule's timestamp is where the
creator says it. Chart-dependent methods are marked incomplete: their visuals were not inspected."""

import json
from pathlib import Path

STATUS = {r["id"]: r for r in json.loads((Path(__file__).parent / "yt" / "catalogue" / "status.json").read_text(encoding="utf-8"))}
CANDIDATES = {r["id"]: r for r in json.loads((Path(__file__).parent / "yt" / "catalogue" / "candidates.json").read_text(
    encoding="utf-8"))["candidates"]}
EXTRACTION = {"status": "extracted", "version": "wmi-yt-1", "by": "researcher (World Market Info build)",
              "at": "2026-11-28", "method": "transcript read in full or in timed paragraphs; no frames inspected"}
REVIEW = {"status": "reviewed", "verified_at": "2026-11-28", "by": "researcher"}


def ts(s: str) -> int:
    p = [int(x) for x in s.split(":")]
    return p[0] * 60 + p[1] if len(p) == 2 else p[0] * 3600 + p[1] * 60 + p[2]


def vid(video_id, summary, relevance, concepts=(), techniques=(), indicators=(), instruments=("BTC",), rules=(),
        missing=(), contradictions=(), sponsorship="none disclosed in the description", segments=(), chart_dependent=False,
        channel_kind="creator", tags=(), lang=None, translation_note=None):
    st, ca = STATUS[video_id], CANDIDATES.get(video_id, {})
    src = st.get("source") or ""
    access_t = "full_captions" if src.startswith("YouTube captions") else "auto_captions" if "auto-captions" in src \
        else "partial" if src else "none"
    language = lang or ("hi" if "(hi" in src else "en")
    d = {
        "id": f"yt.{video_id}", "asset": "BTC", "video_id": video_id,
        "url": f"https://www.youtube.com/watch?v={video_id}", "title": st.get("title") or ca.get("title"),
        "channel": st.get("channel") or ca.get("channel"), "channel_kind": channel_kind,
        "published": (f"{st['upload_date'][:4]}-{st['upload_date'][4:6]}-{st['upload_date'][6:]}"
                      if st.get("upload_date") and len(st["upload_date"]) == 8 else st.get("upload_date")),
        "duration_s": ca.get("duration_s"), "language": language,
        "discovery": {"query": ca.get("query"), "via": ca.get("via"), "relevance": relevance, "found_at": "2026-11-28"},
        "access": {"metadata": "yt-dlp listing + Video Lab details", "transcript": access_t, "media": "none",
                   "frames": "not_inspected"},
        "transcript": {"source": src, "words": st.get("words"), "lang": language, "translated": False,
                       "quality": "creator captions" if access_t == "full_captions" else
                       "auto-generated captions (errors likely, esp. numbers and names)",
                       "storage": "cited excerpts only on the server; the full transcript is in the owner's Video Lab",
                       "translation_note": translation_note},
        "summary": summary, "concepts": list(concepts), "techniques": list(techniques), "indicators": list(indicators),
        "instruments": list(instruments), "rules": [{"text": t, "label": l, **({"at_s": ts(a)} if a else {})} for t, l, a in rules],
        "missing": list(missing), "contradictions": list(contradictions), "sponsorship": sponsorship,
        "chart_dependent": chart_dependent,
        "completeness": ("incomplete: the method relies on chart visuals that were not inspected" if chart_dependent
                         else "transcript-complete for its spoken content"),
        "extraction": EXTRACTION, "review": REVIEW, "tags": list(tags),
        "segments": [{"start_s": ts(x[0]), "text": x[1], "lang": language,
                      **(({"translation": x[2], "translated_by": "researcher"} if language != "en" else
                         {"note": x[2], "note_by": "researcher"}) if len(x) > 2 else {})} for x in segments],
    }
    return d


VIDEOS = [
    vid("Ye9ckbN_lqc", "A data provider's explainer: the block reward halves every 210,000 blocks (about four years) until "
        "the 21 million cap; it argues supply/demand makes prices rise if demand holds - an argument, not evidence.",
        "high: halving mechanics", concepts=["halving", "block reward", "supply cap"], channel_kind="data provider",
        segments=[("01:26", "miners' rewards are cut in half for every 210,000 blocks added to the blockchain"),
                  ("02:07", "the Bitcoin halving tends to result in increased bitcoin prices if demand increases or remains constant"),
                  ("00:50", "So, as mentioned, the total supply of Bitcoin is capped at 21 million coins.")],
        tags=["halving", "supply"]),
    vid("0_5wb5agLqE", "A custody firm explains UTXOs: each deposit stays a separate coin (nine 0.1 BTC deposits are nine "
        "UTXOs, not one), wallets select UTXOs when spending, and coin control matters for fees and privacy in "
        "self-custody.", "high: UTXO model and custody", concepts=["UTXO", "coin control", "self-custody"],
        channel_kind="custody firm",
        segments=[("02:26", "there's a fundamental difference between depositing 0.9 Bitcoin into your wallet in one transaction "
                            "and depositing 0.1 Bitcoin into your wallet nine times"),
                  ("03:09", "many wallet providers will have an advanced feature for utxo selection often called coin control"),
                  ("00:07", "when you hold your Bitcoin in self-custody no one is responsible for maintaining your wallet but you")],
        tags=["utxo", "custody", "fees", "privacy"]),
    vid("NFMqEgKpigM", "A venture firm's overview of perpetual futures: their history (BitMEX first popularised the bitcoin "
        "perp), leverage and liquidation, funding as a periodic payment between longs and shorts, and the move of perps "
        "on-chain. Its description cites 2025 perp volumes ($86.2T on the top 10 centralised venues, $6.7T on "
        "decentralised ones).", "medium: perpetual mechanics and market size", concepts=["perpetual futures", "funding",
        "leverage", "liquidation"], channel_kind="venture firm",
        sponsorship="none disclosed; the firm invests in crypto companies (a stated interest)",
        segments=[("01:26", "The first perp on BitMEX allowed traders to speculate on the price of Bitcoin."),
                  ("02:17", "traders' entire positions can be more easily wiped out or liquidated. Funding. The funding rate is a periodic payment between long positions and short positions."),
                  ("00:06", "The top ... 10 centralized exchanges alone processed over $86 trillion in trading volume.")],
        tags=["perpetual", "funding", "market size"]),
    vid("yvHa_VQkLvY", "An exchange's explainer (Kraken Futures): funding is a payment between the sides, not an exchange "
        "fee; positive when the perp trades above the spot index (longs pay), negative below; on Kraken it resets every "
        "four hours and can flip sign several times a day.", "high: funding mechanics; a venue whose schedule differs from "
        "Delta India's", concepts=["funding", "perpetual", "index price"], channel_kind="exchange",
        segments=[("02:13", "the purpose of the funding rate is to encourage the price of the perpetual futures contract to stay "
                            "near the underlying spot price"),
                  ("03:43", "the funding rate itself changes every four hours and it can swing back and forth between positive "
                            "and negative multiple times a day"),
                  ("05:03", "funding rate is not a fee charged by the exchange"),
                  ("02:55", "the funding rate will be negative this tends to happen when the market is bearish and it means that shorts will pay longs a small fee")],
        tags=["funding", "kraken", "venue differences"]),
    vid("MMjR_LRhfK0", "A decentralised venue's explainer (dYdX): perpetuals vs spot, long or short, no expiry; positive "
        "funding means longs pay shorts; on dYdX funding is paid hourly but quoted as an 8-hour rate, exchanged only "
        "between traders.", "high: funding mechanics on another venue", concepts=["perpetual", "funding"],
        channel_kind="exchange (decentralised)",
        segments=[("03:21", "when a perpetual is trading above the price of the underlying asset depicted in green the funding "
                            "rate is said to be positive and long traders pay short traders"),
                  ("03:58", "represented as an eight-hour rate indicating the amount of funding accounts may expect to pay or "
                            "receive over an eight-hour period these payments are exchanged solely between traders and "
                            "are neither paid nor received by the exchange")],
        tags=["funding", "dydx", "venue differences"]),
    vid("5vW7hX6k5ho", "A data provider's explainer of crypto derivatives: dated futures (agreed price, expiry, settlement) "
        "versus perpetuals (no expiry, a funding payment pegs them to spot), initial and maintenance margin, leverage, "
        "and hedging a spot holding with a short derivative. It notes perps' 24h volume then far exceeded dated futures'.",
        "high: market structure", concepts=["futures", "perpetual", "margin", "hedging"], channel_kind="data provider",
        segments=[("02:08", "the price at which they will exchange the asset in future and two is the expiration date of the contract"),
                  ("04:22", "This price peg is maintained through a premium called a funding payment"),
                  ("06:31", "the 24 hour volume of perpetuals was over $126 billion compared to Futures’ $5billion"),
                  ("00:40", "Crypto derivatives therefore derive their value from cryptocurrencies.")],
        tags=["derivatives", "futures", "perpetual", "margin"]),
    vid("GgDLdZPAX8I", "Glassnode's chart of the week: the short-term holder (STH) realised price is that cohort's average "
        "acquisition price and STH-MVRV its unrealised profit or loss; price had just crossed back above it, which the "
        "presenter says could warrant a reaction and needs confirmation.", "medium: on-chain cohort metrics (vendor)",
        concepts=["realized price", "MVRV", "short-term holders"], channel_kind="data provider",
        sponsorship="the vendor's own product (Glassnode charts)",
        segments=[("00:45", "this pink line here represents their realized price so their average acquisition price"),
                  ("02:14", "for confirmation of this positive momentum is very much recommended")],
        chart_dependent=True, tags=["on-chain", "realized price", "mvrv"]),
    vid("3DijExIkark", "An analyst explains the MVRV Z-score ((market cap - realised cap) / standard deviation of market cap): "
        "it marked fairly clear cycle bottoms and somewhat clear tops; earlier cycles peaked near 10 but the 2021 top did "
        "not - and he warns on-chain data can be manipulated.", "medium: an on-chain valuation metric and its limits",
        concepts=["MVRV Z-score", "realized cap"], indicators=["MVRV Z-score"], channel_kind="analyst",
        sponsorship="promotes his own paid chart site (intothecryptoverse.com)",
        segments=[("02:22", "we see fairly clear bottoms and we see somewhat clear tops"),
                  ("02:48", "basically every other cycle has seen it go up to around 10 at some point but this one has not yet"),
                  ("00:48", "on-chain stuff can be can be somewhat manipulated but i still do think it does provide some value")],
        chart_dependent=True, contradictions=["the 'tops near 10' pattern did not hold in the 2021 cycle (stated in the video)"],
        tags=["on-chain", "mvrv z", "cycles"]),
    vid("Udi8iWZAVg0", "An options exchange's lesson on the cash-and-carry (basis) trade: buy spot and short a dated future "
        "trading at a premium, so price moves cancel and the premium is earned as it converges to zero at expiry; worked "
        "example (about a 4.4% premium); close early if the premium hits zero, roll to the next contract instead of closing, "
        "and keep leverage low (a liquidation price about 50% above market) because the premium can turn negative in fast "
        "crashes and the short leg needs margin.", "high: basis trade with explicit steps and risks",
        concepts=["basis", "cash and carry", "contango", "futures expiry", "counterparty risk"], techniques=["basis/carry"],
        instruments=["BTC spot", "BTC dated futures"], channel_kind="exchange (options and futures)",
        rules=[("Buy spot BTC and short the same amount of a dated future trading at a premium", "stated", "00:48"),
               ("Open when the futures premium is high (the chart's peaks)", "stated", "02:15"),
               ("Close when the spot-futures difference has fallen (at expiry it tends to zero)", "stated", "03:47"),
               ("Close early if the premium reaches zero well before expiry", "stated", "09:26"),
               ("Do not use the maximum leverage on the short leg; keep the liquidation price far (about 50% above)", "stated", "07:58"),
               ("Roll the short to the next contract rather than closing, when the next premium is attractive", "stated", "10:49")],
        missing=["no minimum premium threshold is given (only 'a nice premium')", "exchange fees and funding of the "
                 "collateral are not costed", "Delta India listed no live dated futures on 28 Nov 2026 (perpetuals, options "
                 "and INR spot pairs such as BTC_INR only): the trade is not available there as described; the "
                 "perpetual analogue earns funding instead"],
        segments=[("00:48", "they will then short the same asset using a dated futures contract that is currently trading at a premium"),
                  ("01:29", "the difference between the spot price and the futures price will tend towards zero as the time to expiry approaches zero"),
                  ("09:33", "when the futures premium becomes negative this means the futures contract is trading at a discount"),
                  ("07:58", "that does not mean it's a good idea to open the short position using the maximum leverage available")],
        tags=["basis", "cash and carry", "hedged"]),
    vid("Q57JUq0O1bk", "An options exchange's course: delta is the expected change in an option's price for a $1 rise in "
        "the underlying; calls 0 to 1, puts 0 to -1 (at the money about +/-0.5); a seller's delta is the opposite of the "
        "buyer's; futures and spot are delta-one products.", "high: option Greeks basics",
        concepts=["option delta", "delta-one", "Greeks"], instruments=["BTC options"], channel_kind="exchange (options)",
        segments=[("03:41", "at the money puts having delta of roughly minus 0.5 and far out of the money puts having delta approaching zero"),
                  ("06:43", "an options delta tells you how much the option price is expected to change if the underlying asset price increases by one dollar")],
        tags=["options", "delta", "greeks"]),
    vid("4LMvh-ZhrL8", "A volatility-analytics firm explains volatility indexes (Deribit's DVOL, compared with the VIX): "
        "a standardised 30-day constant-maturity implied volatility from out-of-the-money options; volatility trades are "
        "path-dependent (gamma and theta); index futures trade at a premium or discount to the index and the 'obvious' "
        "mean-reversion trade carries a high cost.", "high: implied volatility and its trading pitfalls",
        concepts=["implied volatility", "DVOL", "path dependency", "term structure", "carry cost"],
        instruments=["BTC options", "volatility index futures"], channel_kind="analytics firm",
        segments=[("01:53", "the profitability of a volatility trade will be dependent on the path of the underlying price"),
                  ("04:51", "we have a standardized 30-day volatility metric"),
                  ("09:53", "the obvious trade has a high carry-cost associated with it")],
        tags=["dvol", "implied volatility", "options"]),
    vid("u7OmaxXsaBc", "An exchange's explainer of crypto ETFs: exchange-listed products holding (spot) or tracking (futures) "
        "crypto; futures-based ETFs from 2021, spot bitcoin ETFs from January 2024; trade-offs against holding coins "
        "directly (regulated wrapper and no key management vs direct control, staking, possibly lower fees).",
        "medium: ETF mechanics", concepts=["ETF", "spot ETF", "custody"], instruments=["BTC spot ETFs"],
        channel_kind="exchange", sponsorship="the exchange's own studio (it sells direct crypto ownership)",
        segments=[("01:30", "The first breakthrough came in 2021 with futures-based crypto ETFs."),
                  ("04:17", "if you value direct control, potentially lower fees, and participation in the ecosystem itself, then buying crypto directly")],
        tags=["etf", "institutional"]),
    vid("OMVV2tD_aLg", "The inventor (Checkmate) explains his MVRV gradient oscillators: how steep price is relative to the "
        "realised price over 30/90/180-day windows; rising peaks mean momentum, lower highs while price rises warned in "
        "2021, a negative crossover means price falls against the realised-price gradient. Interpretive and chart-based.",
        "medium: an on-chain momentum indicator from its author", concepts=["realized price", "MVRV", "momentum"],
        indicators=["MVRV gradient oscillator (30/90/180-day)"], channel_kind="on-chain analyst (indicator author)",
        sponsorship="promotes the author's own charting site",
        rules=[("A crossover of the oscillator to the negative side signals negative momentum", "stated", "06:41"),
               ("Lower highs of the oscillator while price makes higher highs warn of weakening momentum", "stated", "05:55")],
        missing=["no entry/exit, sizing or test of the signals", "window choice (30/90/180) left to the viewer"],
        segments=[("06:03", "when we started getting lower highs here much the same way as mvrv back in 2021 this was signal even though price was heading higher"),
                  ("06:46", "a negative crossover is no bueno a crossover to the POS positive side is again it's telling you the market is starting to recover")],
        chart_dependent=True, tags=["on-chain", "mvrv", "momentum"]),
    vid("gOOeIe2lV20", "A day trader's Bookmap guide (equity index futures and stocks, not bitcoin): the heatmap shows resting "
        "liquidity, volume dots show aggressive buying/selling, and absorption is aggression that fails to move price; he "
        "only acts on absorption at a level that already matters (location first). Affiliate prop-firm code in the description.",
        "medium: order-flow vocabulary; examples are NQ/ES/AMD", concepts=["heatmap", "resting liquidity", "aggressive orders", "absorption"],
        techniques=["order-flow absorption at levels"], instruments=["NQ", "ES", "AMD"], channel_kind="trader-educator",
        sponsorship="affiliate: prop-firm code ('GET FUNDED, Use Code: BRANDON') and a Bookmap link",
        rules=[("Absorption counts only at a key level (demand/supply zone, pre-market high/low), not in the middle of nowhere", "stated", "09:27"),
               ("Watch three things: resting liquidity, executed aggressive volume, absorption", "stated", "10:11")],
        missing=["no stop, target or sizing rule; no test", "the heatmap reading needs the platform's visuals (not inspected)"],
        segments=[("07:49", "aggression doesn't always equal movement, and that's where we get into absorption"),
                  ("09:42", "If I see absorption somewhere in the middle of nowhere and not at my key level, I'm not taking the trade."),
                  ("07:31", "aggressive buyers come in is they're buying the ask. And when the aggressive sellers come in, they're selling the bid.")],
        chart_dependent=True, tags=["order flow", "bookmap", "absorption"]),
    vid("P3rDSh187TE", "A former market maker on liquidation cascades: leverage turns the liquidation price into a stop you "
        "cannot move (10x liquidates on about a 10% adverse move, 20x on 5%, 3x on about 33%); traders cluster leverage and "
        "stops at the same obvious levels, so forced exits trigger more forced exits; funding (crowding cost) and open "
        "interest (total leverage) are gauges, not timers; two to three cascades a year in bitcoin; three defence rules.",
        "high: the mechanism, with explicit risk rules", concepts=["liquidation", "leverage", "funding", "open interest", "cascade"],
        techniques=["risk control: leverage and liquidation distance"], channel_kind="educator (former market maker)",
        sponsorship="affiliate: BloFin exchange link (discount); promotes his own free course",
        rules=[("Use low leverage: 3x or under (a 33% move needed to liquidate)", "stated", "26:13"),
               ("If using leverage, keep the liquidation price far from obvious liquidity pools (major highs/lows, range edges)", "stated", "26:54"),
               ("Check funding and open interest before sizing: hot funding plus stacked open interest is a warning, not a timing signal", "stated", "28:15")],
        missing=["no numeric threshold for 'hot' funding or 'stacked' open interest", "the 'two to three per year' count is not sourced"],
        segments=[("04:43", "if you're using 10x leverage then guess what a 10% move against you will liquidate"),
                  ("05:28", "your liquidation price is a stop-loss that is not adjustable unless if you add more equity to your account"),
                  ("02:43", "you see two to three of these events per year, typically"),
                  ("29:07", "hot funding plus stacked OI is a weather warning. It's not going to predict the exact day."),
                  ("26:22", "low leverage I would define as three X or under"),
                  ("27:22", "make sure your liquidation price is nowhere near an obvious liquidity pool"),
                  ("29:00", "And you even get a liquidation heat map as well.")],
        tags=["liquidation cascade", "leverage", "funding", "open interest"]),
    vid("-ZwpExnh6oM", "A live market stream on the vendor's channel (mostly US index futures and stocks) with bitcoin "
        "segments: Bookmap's buyer/seller exhaustion and absorption add-ons on BTC, a BTC weekly pivot (106,185 in June 2025), "
        "and the presenter's liking for Bollinger-band squeeze breakouts on bitcoin. Live, provisional commentary.",
        "medium: order-flow add-ons on BTC as used live; provisional", concepts=["exhaustion", "absorption", "Bollinger squeeze"],
        techniques=["volatility compression breakout", "order-flow absorption at levels"], indicators=["Bollinger Bands", "Bookmap exhaustion/absorption add-ons"],
        channel_kind="tool vendor (live stream)", sponsorship="partner of Bookmap (40% discount link); the vendor's own channel",
        missing=["no rules, stops, targets or results; levels are of the day"],
        segments=[("24:06", "another one of these buyer exhaustion fired off here"),
                  ("25:54", "I really like the Ballinger band squeeze breakout on things like Bitcoin")],
        chart_dependent=True, tags=["live stream", "provisional", "order flow", "bitcoin"]),
    vid("GiYEAfJd24E", "A strategy educator's lesson on funding, open interest and spot premium as 'confluence': funding "
        "(paid every 8 hours on his venue) as sentiment; in an uptrend, negative funding has marked lows on his charts; "
        "a futures premium over spot means leverage is holding price up (less healthy), spot above futures healthier. "
        "Exchange affiliate links in the description.", "medium: funding/OI interpretation (chart reading by hindsight)",
        concepts=["funding", "open interest", "spot premium"], techniques=["funding/open-interest positioning"],
        channel_kind="strategy educator", sponsorship="affiliate exchange links (Bitunix, BingX) and a paid indicator package",
        rules=[("In an uptrend, treat negative funding as a sign of a nearby low (added confidence for a long setup)", "stated", "05:42"),
               ("Treat very high positive funding as overly bullish sentiment: expect a pullback or shake-out", "stated", "09:51"),
               ("Prefer spot trading above futures (negative spot premium) as healthier for continuation", "stated", "03:35")],
        missing=["no thresholds for 'very high' funding", "the examples were picked on past charts (hindsight); no test"],
        contradictions=["hindsight selection: lows that negative funding did NOT mark are not shown"],
        segments=[("05:44", "when we see funding go into the negative that is a very good sign"),
                  ("03:38", "when this is in the red it's healthy means that the spot Market is trading higher than the Futures market")],
        chart_dependent=True, tags=["funding", "open interest", "spot premium", "hindsight"]),
    vid("Ks4G77CJMlE", "A charting platform shows its funding-rate indicator: funding keeps the perp aligned with spot; "
        "extreme positive or negative funding can mean crowded positioning and reversal or squeeze risk; combine with open "
        "interest; a long-spot/short-perp position can collect funding but 'reduces risk, does not remove it'; the default "
        "source is one exchange (Binance) - funding differs by venue.", "medium: funding as a positioning measure",
        concepts=["funding", "open interest", "crowding", "delta-neutral funding capture"], channel_kind="charting platform",
        sponsorship="the platform's own indicator",
        segments=[("07:01", "when funding becomes a very high, okay, it can signal ... overcrowded long positions"),
                  ("06:21", "go long in the spot market, go short in the perpetual futures"),
                  ("06:30", "this does reduce risk. It doesn't remove it.")],
        tags=["funding", "crowding", "tradingview"]),
    vid("aGTXZ3TJNjs", "An explainer of open interest: it rises when new positions open and falls when they close (profit "
        "taking or liquidation); rising price with falling OI means closing, not new conviction; rising OI is not always "
        "bullish; high OI with extreme funding warns of liquidations. It asserts 'real breakouts come with rising open "
        "interest, fake-outs don't' without a test.", "medium: OI definitions and common misreadings",
        concepts=["open interest", "liquidation", "short squeeze"], channel_kind="creator",
        sponsorship="sells a membership and a VPN affiliate",
        segments=[("01:27", "It increases when new money enters, new long and short positions opening up. It decreases when positions close."),
                  ("03:27", "they assume rising open interest always means bullish momentum, and it doesn't"),
                  ("04:13", "Real breakouts come with rising open interest. Fake outs don't.")],
        tags=["open interest", "liquidations"]),
    vid("4EoGjX5FrNg", "A trading educator explains FOMC (rate decision, then the chair's press conference 30 minutes later), "
        "CPI (monthly, around mid-month, 8:30 a.m. ET) and PPI (usually the day after CPI, 8:30 a.m. ET), and her rule: do "
        "not trade the release itself; wait 15-30 minutes after it before looking for a setup, since the first move can "
        "reverse.", "medium: macro event timing and an execution rule", concepts=["FOMC", "CPI", "PPI", "event risk"],
        techniques=["event-driven: wait after scheduled releases"], instruments=["equities (examples)"], channel_kind="educator",
        sponsorship="sells a paid community/course",
        rules=[("Do not enter at the FOMC/CPI/PPI release; wait 15-30 minutes after it", "stated", "04:11"),
               ("After the wait, look for the usual setup; a big first move may fully reverse", "stated", "06:13")],
        missing=["no setup definition, stops or targets; not BTC-specific"],
        segments=[("03:29", "30 minutes later, the Fed chair holds a press conference"),
                  ("05:41", "once a month, usually around the middle of the month at 8:30 a.m. Eastern time"),
                  ("04:14", "I watch for the first 15 to 30 minutes")],
        tags=["macro", "fomc", "cpi", "event risk"]),
    vid("niZe_NiMkBQ", "Delta Exchange's own explainer (Hindi): perpetuals avoid rollover and reduce basis risk; funding "
        "keeps them near spot (positive = longs pay shorts); on Delta funding snapshots are taken three times a day, 5:30 "
        "AM, 1:30 PM and 9:30 PM IST: a position open at the snapshot pays or receives the full 8 hours however briefly it "
        "was held, and a trade opened and closed between snapshots pays none; Delta charges no fee on funding. It then "
        "claims 'whales' fade crowded funding to liquidate retail - an assertion without evidence.",
        "high: the venue's own statement of its funding schedule", concepts=["funding", "funding snapshot", "basis risk", "crowding"],
        channel_kind="the venue (Delta Exchange)", lang="hi",
        translation_note="romanised Hindi auto-captions; quotes translated into English by the researcher",
        rules=[("Funding snapshots at 5:30 AM, 1:30 PM and 9:30 PM IST; a position open at a snapshot pays/receives 8 hours of funding", "stated", "05:23"),
               ("A trade opened and closed between two snapshots pays and receives no funding", "stated", "05:23")],
        contradictions=["the 'whales manipulate funding' narrative is asserted, not shown"],
        segments=[("05:23", "deltaa eksachenj par phanding snaipashots din men teen baar lie jaate hain. 5:30 am ... 1:30 PM end 9:30 PM",
                   "On Delta Exchange funding snapshots are taken three times a day: 5:30 am, 1:30 pm and 9:30 pm."),
                  ("05:41", "agar aap 9:30 PM se jast 5 minats pahale hee pojeeshan hold karate ho ... aapako phul 8 aavars kee phanding ... pe karanee paregee",
                   "If you open a long just 5 minutes before 9:30 pm and funding is positive, you pay the full 8 hours of funding."),
                  ("06:19", "deltaa eksachenj yaa koee bhee brokar isamen kuchh bhee phee chaarj naheen karataa hai",
                   "Delta Exchange or any broker charges no fee on it.")],
        tags=["delta", "funding", "schedule", "hindi"]),
    vid("kD9TaX_FKhE", "A Hindi educator (a Delta India affiliate) explains funding with the same three daily times on Delta "
        "(9:30 PM, 1:30 PM, 5:30 AM IST, eight hours apart) and how positions earn or pay it - an independent confirmation "
        "of the schedule, though not of its source.", "medium: confirms the funding schedule; affiliate",
        concepts=["funding", "funding snapshot"], channel_kind="educator (affiliate)", lang="hi",
        translation_note="romanised Hindi auto-captions; translated by the researcher",
        sponsorship="affiliate: Delta Exchange India and CoinDCX sign-up links; sells a webinar/algo software",
        segments=[("02:53", "shaam ke 9:30 aapako phanding milegee yaa jaaegee? theek usase 8 ghante pahale ... 1:30 ... 5:30",
                   "At 9:30 in the evening you receive or pay funding; 8 hours before that, 1:30; and 8 hours before that, 5:30.")],
        tags=["funding", "delta", "hindi"]),
    vid("_Y6f7m0cQvk", "Delta Exchange's platform walkthrough (Hindi, 27 Oct 2026): margin modes (cross, isolated, portfolio) "
        "are account-wide and change only with nothing open; isolated gives each position its own liquidation price, cross "
        "puts the whole balance at risk (correlated BTC and ETH positions together); initial margin at 10x is 10% of "
        "position value, BTCUSD maintenance margin 0.25% (higher for big positions), so 200x liquidates on about a 0.25% "
        "move and 10x about 9.75% away; size = risk / stop distance with at most 1% of capital at risk; fees on the full "
        "position value (taker 0.05%, maker 0.02%, plus 18% GST), which at high leverage can eat capital quickly; funding "
        "only for positions open at the snapshot.", "high: the venue's own rules and its risk guidance",
        concepts=["margin modes", "liquidation", "position sizing", "fees", "funding"], techniques=["risk control: sizing by stop distance"],
        channel_kind="the venue (Delta Exchange)", lang="hi",
        translation_note="romanised Hindi auto-captions; translated by the researcher",
        sponsorship="the venue's own channel; mentions a time-limited fee promotion (closing fee waived within 30 minutes, 'Diwali offer')",
        rules=[("Margin mode is account-wide; change it only with no open position or order", "stated", "00:44"),
               ("Beginners: isolated margin, auto margin top-up off, rely on the stop-loss", "stated", "04:16"),
               ("Risk at most 1% of capital a trade; position size = risk / stop distance", "stated", "07:39"),
               ("The stop must sit well before the liquidation price, with a gap", "stated", "10:24"),
               ("Fees are charged on the full position value: taker 0.05%, maker 0.02%, plus 18% GST", "stated", "13:24")],
        segments=[("00:55", "maarjin mod poore akaaunt kaa hotaa hai. har tred kaa alag-alag naheen",
                   "The margin mode is for the whole account, not for each trade."),
                  ("05:38", "bitakoin yooesadee pe ye pojeeshan vailyoo kaa 0.25% hai. baड़ee pojeeshans pe ye baढ़taa hai",
                   "On BTCUSD [maintenance margin] is 0.25% of position value; it rises for big positions."),
                  ("06:14", "200x kaa hai to ... sirph 0.25% ke moov se hee hamaaree pojeeshan jo hai likvidet ho sakatee hai",
                   "At 200x a 0.25% move can liquidate the position."),
                  ("09:47", "pojeeshan saaij iज़ ikval too risk divaaided baay stop los distens",
                   "Position size equals risk divided by stop-loss distance."),
                  ("13:34", "phyoochars pe phees aapake maarjin par naheen pooree pojeeshan vailyoo pe lagatee hai",
                   "On futures the fee is on the whole position value, not on your margin."),
                  ("08:20", "1% liyaa hai aur meree 10 ksakyootiv treds los men chalee jaatee hain. to meraa kaipital raphlee $45,200", "if I took 1% and my 10 consecutive trades go into loss, my capital is roughly $45,200"),
                  ("09:19", "hamaaraa jo van lot oph beeteesee hai vo hai01 BTC dait meens ek lot $80 se banataa hai", "our one lot of BTC is [0.0]01 BTC (the captions garble the number) - that means one lot comes to $80"),
                  ("10:24", "levarej sirph yah disaaid karataa hai ki kitanaa maarjin blok hogaa. stop los hameshaa likvideshan praais se pahale honaa chaahie.", "leverage only decides how much margin gets blocked. The stop loss must always come before the liquidation price."),
                  ("10:35", "10x par likvideshan raphalee 9.75% door hai", "at 10x the liquidation is roughly 9.75% away"),
                  ("14:17", "phyoochars tred 30 minat ke andar band kar dete ho to klojing phees jeero hai", "if you close a futures trade within 30 minutes, the closing fee is zero")],
        tags=["delta", "margin", "liquidation", "fees", "sizing", "hindi"]),
    vid("tmOFycLjrA0", "Delta Exchange's template for automating take-profit, stop-loss and trailing stops from a TradingView "
        "strategy via webhooks: a trailing stop set at a distance (e.g. 200 points) moves only when price makes a new "
        "favourable extreme; an activation mode starts trailing only after a set move (e.g. 300 points), and the trail "
        "distance must be smaller than the activation threshold.", "medium: order mechanics and automation on the venue",
        concepts=["trailing stop", "take profit", "webhook automation"], channel_kind="the venue (Delta Exchange)", lang="hi",
        translation_note="romanised Hindi auto-captions; translated by the researcher",
        rules=[("A trailing stop placed N points from entry moves only on a new high (long) / new low (short)", "stated", "09:38"),
               ("With trail activation on, trailing starts only after the set move (e.g. 300 points)", "stated", "13:09"),
               ("The trail distance must be smaller than the activation threshold", "stated", "13:54")],
        segments=[("10:20", "jab tak maarket men nyoo haaeeज़ ... par jaataa jaaegaa praais vaise-vaise hamaare jo hai stop los trel hote jaaenge",
                   "As the market keeps making new highs, the stop keeps trailing."),
                  ("09:46", "jab tak hamaaraa ek nayaa maiksimam reech naheen aayaa. hamaaraa treling stop los usee partikular leval par hai", "until we reach a new maximum, our trailing stop loss stays at that particular level"),
                  ("13:54", "to agar mujhe trel ektiveshan threshahold ko 100 rakhanaa hai to mujhe trel stop distens ko usase kam karanaa hogaa", "so if I want the trail activation threshold at 100, I have to make the trail stop distance smaller than that")],
        chart_dependent=True, tags=["delta", "trailing stop", "automation", "hindi"]),
    vid("WD_1jKtU5VU", "Delta Exchange builds a 'balanced' calendar spread on BTC options (22 Nov 2026): sell the near expiry "
        "(27 Nov) and buy a farther one (4 Dec) around a support/resistance range it expects to hold for a week (about "
        "58,000-66,000), aiming for delta-neutral with balanced theta and vega; book the trade when 40-60% of the expected "
        "profit shows a day or two before expiry. Example: about $127 margin, about $73 expected profit.",
        "medium: a defined-structure options strategy on the venue", concepts=["calendar spread", "theta", "vega", "delta-neutral"],
        techniques=["options: defined-risk structures"], instruments=["BTC options (Delta India)"],
        channel_kind="the venue (Delta Exchange)", lang="hi",
        translation_note="romanised Hindi auto-captions; translated by the researcher",
        rules=[("Sell the near expiry and buy the far expiry (calendar spread) when the market is expected to stay in a range", "stated", "01:52"),
               ("Choose the range from support and resistance before deploying", "stated", "01:09"),
               ("Book profit if 40-60% of the expected profit appears a day or two before expiry", "stated", "04:39")],
        missing=["no rule for a breakout of the range (exit or adjustment)", "strike selection partly by eye on the chart"],
        segments=[("02:02", "jo niyar eksapaayaree hotee hai usako ham sel karate hain veyar ej phaar eksapaayaree jo hotee hai usako ham baay karate hain",
                   "We sell the near expiry and buy the far expiry."),
                  ("04:42", "agar aapako eksapaayaree de ke pahale ... 40 ah 50-60% mil rahaa hai to aap buk kar sakate ho",
                   "If you are getting 40-50-60% [of the expected profit] before expiry day, you can book it.")],
        chart_dependent=True, tags=["delta", "options", "calendar spread", "hindi"]),
    vid("r7gzyEnPTwg", "A creator's version of Richard Donchian's channel breakout on US stocks (weekly): Russell 1000 stocks "
        "only when the index is above its 100-week moving average; buy on a weekly close above the 50-week high, exit on a "
        "close below the 40-week low; 5% a position, at most 20. His backtest: about 600 trades, 49% winners, average win "
        "over 62%, average loss under 12%; monthly drawdowns were considerable even in good years. A paid Interactive "
        "Brokers influencer post with a backtest-software discount code.", "medium: a complete trend-following rule set "
        "(stocks, not BTC)", concepts=["Donchian channel", "trend following", "breakout"], techniques=["moving-average/Donchian systems"],
        indicators=["Donchian channel (50-week high / 40-week low)", "100-week moving average (index filter)"],
        instruments=["US stocks (Russell 1000)"], channel_kind="creator (paid influencer)",
        sponsorship="paid influencer of Interactive Brokers (cost-per-click); backtest-software discount code",
        rules=[("Trade only when the index is above its 100-week moving average", "stated", "02:12"),
               ("Enter on a weekly close above the 50-week high", "stated", "02:58"),
               ("Exit on a weekly close below the 40-week low", "stated", "02:58"),
               ("Size each position at 5% of the portfolio (at most 20 positions)", "stated", "02:58")],
        missing=["no ranking rule detail beyond 'sort' when more stocks qualify (cut off)", "costs and slippage not stated"],
        contradictions=["says the Russell 1000 holds the '10,000 largest' stocks (it is about 1,000)"],
        segments=[("00:46", "out of the 600 trades placed the average profit was over 62% and the average loss was under 12% whilst the win rate came to just under 49%"),
                  ("02:58", "the exit of the trade would be when price closes below the 40 4 we low", "auto-captions garble it: the 40-week low"),
                  ("05:52", "a breakdown of the data to a monthly level shows that there are considerable draw Downs")],
        tags=["donchian", "trend following", "breakout", "stocks"]),
    vid("ZudTPpJCbbA", "A strategy channel's breakout filter: draw a range with several touches; count a breakout only on a "
        "'momentum candle' (most of the body beyond the level, or three candles in a row); enter at that candle's close "
        "with the stop just below the broken level; take half at 1.5R, move the stop to that target, and exit the rest when "
        "the Chandelier Exit (ATR multiplier 2) flips. Affiliate links disclosed.", "high: a complete breakout rule set",
        concepts=["breakout", "false breakout", "momentum candle"], techniques=["range breakouts and retests"],
        indicators=["Chandelier Exit (ATR multiplier 2)"], instruments=["any (forex, stocks, crypto examples)"],
        channel_kind="strategy educator", sponsorship="affiliate commissions disclosed (broker, Bybit, paid indicator)",
        rules=[("Mark support/resistance with several touches (the more the better)", "stated", "02:06"),
               ("Count a breakout only if most of the candle's body closes beyond the level, or three candles in a row", "stated", "03:27"),
               ("Enter at the close of the momentum candle; stop just below the broken level", "stated", "04:48"),
               ("Take half the position at 1.5R", "stated", "06:00"),
               ("Then move the stop to the first target and exit the rest when the Chandelier Exit (ATR x2) changes colour", "stated", "06:00")],
        missing=["timeframe not fixed", "'majority of the body' is not quantified", "Chandelier ATR length not given (default)"],
        segments=[("03:41", "the majority of the body would have had to be crossing the resistance level"),
                  ("05:04", "I will set my stop loss right below the resistance level"),
                  ("06:30", "change the ATR multiplier to 2")],
        chart_dependent=True, tags=["breakout", "false breakout", "chandelier exit"]),
    vid("SeqVUNanFeY", "A crypto educator's VWAP guide: VWAP (volume-weighted average of typical price) as trend confirmation "
        "(above = bullish bias, below = bearish), used only as confluence with support/resistance; enter at a candle close "
        "after price sweeps a level, stop beyond the swing, target the next levels; anchored VWAPs of higher periods are "
        "more significant. Exchange affiliate links.", "medium: VWAP usage (discretionary levels)",
        concepts=["VWAP", "anchored VWAP", "confluence"], techniques=["VWAP and anchored-VWAP setups"], indicators=["VWAP", "anchored VWAP"],
        channel_kind="crypto educator", sponsorship="affiliate exchange links (WEEX, BYDFi) and prop firms",
        rules=[("Use VWAP only as confluence with a support/resistance level, not alone", "stated", "02:54"),
               ("Bias: price below VWAP bearish, above bullish", "stated", "03:34"),
               ("Enter at the close of the candle that swept the level; stop just beyond the high/low; target the next levels", "stated", "04:20")],
        missing=["level selection is discretionary", "no session/anchor rule beyond 'higher anchors matter more'", "no test"],
        segments=[("00:42", "typical price by volume and then dividing it by the total volume"),
                  ("02:54", "it should not be used just by itself")],
        chart_dependent=True, tags=["vwap", "confluence"]),
    vid("nFv97OxfM1A", "A backtest channel's Keltner Channel + RSI mean reversion on five years of BTC: enter when price "
        "touches the Keltner band with RSI in an extreme zone; 0.4% stop, 3.5R target, 2% risk a trade; claims 177+ trades. "
        "The transcript is sparse (results and parameters are on screen only) and the video promotes an analysis app.",
        "low: incomplete rules, results only visual", concepts=["mean reversion", "Keltner channel", "RSI"],
        techniques=["range mean reversion"], indicators=["Keltner Channel (ATR)", "RSI"], channel_kind="backtest channel",
        sponsorship="sponsored segments for an AI crypto-analysis app (Wasa / Waska)",
        rules=[("Enter when price touches the Keltner band and RSI is in an extreme zone (fade back to the mean)", "stated", "00:45"),
               ("Stop 0.4%, take profit 3.5R, risk 2% a trade", "stated", "00:45")],
        missing=["Keltner length/multiplier, RSI length and thresholds, timeframe and data venue are not spoken",
                 "the results table is visual only (not inspected)"],
        segments=[("00:47", "Take profit is set at 3.5R. Stop loss is tight at 0.4%. 2% risk per trade.")],
        chart_dependent=True, tags=["mean reversion", "keltner", "rsi", "incomplete"]),
    vid("JJ4xlhsj2b4", "An Indian educator backtests a Supertrend stop-and-reverse on BTC in Python, on Delta data from its "
        "Jan 2024 start: always in the market, flip long/short at the close of the candle where Supertrend changes colour; "
        "on 4-hour bars about +5,000 points from few flips, on 30-minute bars a loss of about 16,000 points over 469 trades - "
        "before any fees. A Delta affiliate link in the description.", "high: an independent backtest on the configured venue's data",
        concepts=["Supertrend", "stop and reverse", "timeframe dependence"], techniques=["trend-following and pullback continuation"],
        indicators=["Supertrend (TradingView's ATR variant)"], instruments=["BTCUSD (Delta India data)"], channel_kind="educator (affiliate)",
        sponsorship="affiliate: Delta Exchange sign-up link; sells a course",
        rules=[("Go long at the close of the candle where Supertrend turns green; reverse short where it turns red", "stated", "02:14")],
        missing=["Supertrend period/multiplier not spoken in the parts read (code linked)", "no fees, funding or slippage in the P&L (points)"],
        segments=[("02:24", "we are going to buy whenever the super trend signal turns into green. So that means upon this candle closing"),
                  ("10:59", "the data in delta is from December of 2023"),
                  ("13:22", "after taking nearly 469 trades you have entered with a negative of 16,000 points")],
        tags=["supertrend", "backtest", "delta data", "timeframe"]),
    vid("pCmJ8wsAS_w", "A strategy channel's Bollinger Band (30, 2) + RSI (13, bands 70/30) mean reversion: go long when price "
        "is below the lower band and RSI under 25, short above the upper band with RSI over 75, aiming back at the middle "
        "band; it warns the setup fails in sideways stretches where RSI stays tame, and adds RSI divergence as confirmation. "
        "It also advertises an '86% win rate' MACD video (an unsupported claim). Transcript: a local Whisper transcription.",
        "high: a complete mean-reversion rule set (as stated)", concepts=["mean reversion", "Bollinger Bands", "RSI", "divergence"],
        techniques=["range mean reversion"], indicators=["Bollinger Bands (30, 2)", "RSI (13)"],
        instruments=["any (Apple example)"], channel_kind="strategy educator",
        sponsorship="links to the creator's paid indicator and Discord",
        rules=[("Bollinger Bands length 30, standard deviation 2; RSI length 13 (bands 70/30)", "stated", "01:02"),
               ("Long only if price is below the lower band AND RSI is below 25", "stated", "03:30"),
               ("Short only if price is above the upper band AND RSI is above 75", "stated", "03:30"),
               ("Target: price returning to the middle band (the average)", "inferred", "02:45")],
        missing=["no stop-loss rule", "no timeframe", "'sideways' is not defined objectively"],
        segments=[("02:49", "if the price goes above the upper ballinger band, we want to enter a short trade"),
                  ("03:30", "For shorting, we will only enter a trade if the price goes above the upper ballinger band and the RSI goes over the value of 75"),
                  ("04:17", "Where this strategy has its faults is when the market is moving sideways.")],
        tags=["mean reversion", "bollinger", "rsi"]),
    vid("QmPUp9ISuDw", "A stock day-trader's opening-range breakout: the range is the first 30 minutes or so (wick high to wick "
        "low), traded on a confirmed break; only for 'in-play' stocks with fresh catalysts; three uses (exhaustion gaps that "
        "fail the range, continuation after news, market-wide fear/euphoria days); range quality and volume matter; sizing "
        "discipline. A paid broker partnership; his '$100 million in verified profits' is not verifiable here.",
        "medium: ORB logic for stocks (crypto has no opening bell)", concepts=["opening range", "breakout", "in-play", "volume confirmation"],
        techniques=["session-range breakouts"], instruments=["US stocks"], channel_kind="trader-educator",
        sponsorship="PAID PARTNERSHIP: Clear Street LLC compensates him (disclosed)",
        rules=[("Range = the high and low (wicks) of roughly the first 30 minutes of the session", "stated", "00:46"),
               ("Trade the break of the range once price confirms momentum through it", "stated", "00:46"),
               ("Apply only to in-play names (fresh news/catalysts)", "stated", "02:09")],
        missing=["no stop, target or exact confirmation rule", "a 24/7 market like BTC needs a chosen session anchor"],
        segments=[("01:04", "You define a range during the opening period of the trading day, generally the first 30 minutes or so of trading"),
                  ("08:44", "No setup works 100% of the time."),
                  ("00:05", "It took me 15 years and over a hundred million dollars in trading profits to realize something most beginner traders completely misunderstand."),
                  ("02:09", "this strategy absolutely must be applied to in-play stocks only")],
        tags=["orb", "opening range", "session"]),
    vid("r-0gpBTHAKo", "A backtest channel tests an ATR expansion rule on BTCUSD 1-hour bars (1 Jan - 1 Sep 2026): when a "
        "candle's range is at least 1.5x ATR(14), trade in its direction at the close (green = long, red = short), stop 1 "
        "ATR, target 2 ATR. Reported: about 400 trades, 37% winners, $10,000 to $10,292, max drawdown $119 - with fees and "
        "data venue not stated. Links to its scripting tool.", "high: a complete, simple, tested rule on BTC",
        concepts=["ATR", "volatility expansion", "momentum continuation"], techniques=["momentum and divergence setups",
        "volatility compression and expansion"], indicators=["ATR (14)"], instruments=["BTCUSD (venue not stated)"],
        channel_kind="backtest channel", sponsorship="promotes its backtesting tool (QuantScript) and ready-made scripts",
        rules=[("ATR length 14; a trigger candle has a range of at least 1.5 x ATR", "stated", "01:26"),
               ("Large green candle: buy at the close; large red candle: sell at the close", "stated", "02:10"),
               ("Stop 1 x ATR from entry, target 2 x ATR", "stated", "02:50")],
        missing=["fees, funding and slippage not stated", "data source/venue not named", "position sizing implied by the $10k account only"],
        segments=[("03:41", "The test runs from the 1st of January to the 1st of September 2026. The main settings are ATR length 14, the candle trigger will be 1.5 ATR, a stop loss at 1 ATR"),
                  ("05:02", "The max draw down is 119, win rate 37%. So, we came from $10,000 to 10,292.")],
        tags=["atr", "backtest", "momentum", "btc"]),
    vid("c9-SIpy3dEw", "A quant channel builds a Bollinger (20, 2) + RSI + ADX 'mean reversion' bot in Freqtrade: trade only with "
        "the 4-hour RSI (>55 longs, <45 shorts) and ADX above 20/25 (1h/4h); long on a 1-hour close below the lower band, "
        "stop at the signal low minus 4.5 ATR, exit on a close above the upper band (shorts mirrored); parameters optimised "
        "on 8 months and tested on 4 unseen months - on NEAR perpetuals, not BTC; the '179%' result is shown on screen only.",
        "medium: a complete, optimised rule set with an out-of-sample split (another coin)", concepts=["mean reversion",
        "trend filter", "optimisation", "out-of-sample"], techniques=["range mean reversion"],
        indicators=["Bollinger Bands (20, 2)", "RSI (4h filter)", "ADX (1h and 4h)", "ATR"], instruments=["NEAR perpetual"],
        channel_kind="quant channel", sponsorship="sells a course on automated trading systems",
        rules=[("Longs only if the 4-hour RSI is above 55; shorts only if below 45", "stated", "02:05"),
               ("ADX above 20 on 1 hour and above 25 on 4 hours", "stated", "03:26"),
               ("Long on a 1-hour close below the lower Bollinger band (entry next candle)", "stated", "03:26"),
               ("Stop: signal-candle low minus 4.5 x ATR; exit on a close above the upper band", "stated", "04:06")],
        missing=["the optimised parameter values and results are on screen only", "fees not stated", "not tested on BTC"],
        segments=[("05:27", "of sample 4 months for testing on unseen data"),
                  ("06:15", "We ran the back test on near perpetual futures using the 1-hour time frame over the past year with the optimized settings."),
                  ("02:57", "This helps us avoid trading in sideways or choppy markets.")],
        chart_dependent=True, tags=["mean reversion", "freqtrade", "optimisation", "out-of-sample"]),
    vid("t_y7c4xsBlM", "A large Hindi channel (a Delta affiliate) on 'three golden hours' for crypto (IST, January 2026): the "
        "Asia session (about 1:30-10:30 AM IST) is thin and stops get hit; skip the first 15 minutes after a session opens "
        "('manipulation'); trade 1:45-2:45 PM, 6:45-7:45 PM and from 8:45 PM. Strategy: mark the high and low of the "
        "session's first 15-minute candle (1:30-1:45 PM), then on 5-minute bars buy a close above it or short a close below "
        "it, stop just beyond the other side, target 1:2 (sometimes 1:3); shown on a dozen days of January 2026.",
        "high: a testable time-of-day claim and a session-range rule", concepts=["sessions", "time of day", "opening range"],
        techniques=["session-range breakouts"], instruments=["BTC (Delta India)"], channel_kind="educator (affiliate)", lang="hi",
        translation_note="romanised Hindi auto-captions; translated by the researcher",
        sponsorship="affiliate: Delta Exchange sign-up (with an AI tool subscription), insurance affiliate links",
        rules=[("Skip the first 15 minutes after a session opens", "stated", "05:36"),
               ("Golden hours (IST): 1:45-2:45 PM, 6:45-7:45 PM, and from 8:45 PM", "stated", "07:07"),
               ("Mark the high and low of the first 15-minute candle of the 1:30 PM IST session", "stated", "14:24"),
               ("On 5-minute bars: buy a close above that high, short a close below that low", "stated", "15:06"),
               ("Stop just beyond the other side of the range; target 1:2 (sometimes 1:3)", "stated", "15:51")],
        missing=["the IST times are winter times: London and New York daylight saving shift them by an hour from late March",
                 "'just beyond' is not quantified; no rule for both sides breaking", "the 'backtest' covers about 12 days"],
        segments=[("05:36", "hamane shuroo ke 15 minat chhor denaa hai. aur usake baad jo hamaaraa pahalaa ghantaa hotaa hai vo hotaa hai 145 se leke 245 tak",
                   "We skip the first 15 minutes; then our first hour is 1:45 to 2:45."),
                  ("15:26", "jo hamaaraa nekst kaindal koee bhee kaindal usake oopar klojing degee to ham baay karane kee pojeeshan lenge. agar usake neeche klojing degee to ham short",
                   "When any next candle closes above it we buy; if it closes below, we short."),
                  ("15:56", "1:2 kaa aap taaraget lekar chal sakate hain", "You can take a 1:2 target."),
                  ("07:13", "6:45 ke baad aap raat ke 10:30 tak tred kar sakate ho", "after 6:45 you can trade until 10:30 at night")],
        tags=["time of day", "sessions", "orb", "hindi", "delta"]),
    vid("LH_0SxIoz8Y", "A Hindi educator's 'scalping' structure on Binance: on a 4-hour trend signal go long BTCUSDT ($1,000, "
        "10% target) and short BTCUSDC in $100 steps every 1% up (each with a 1% target), adding to the long every 0.5% "
        "down up to 2.5%; exit everything after a 10% move. He says it 'will definitely make money', shows a backtest "
        "figure on screen and copy-trading leaderboards - none of which is evidence; it is a layered averaging scheme "
        "whose loss when the trend fails is not discussed.", "medium: a risk example (averaging, unstated loss case)",
        concepts=["averaging/grid", "correlated pairs", "copy trading"], techniques=["trend-following and pullback continuation"],
        instruments=["BTCUSDT", "BTCUSDC (Binance)"], channel_kind="educator (affiliate)", lang="hi",
        translation_note="romanised Hindi auto-captions; translated by the researcher",
        sponsorship="affiliate: Binance sign-up; sells a paid bootcamp and an algo",
        rules=[("On a 4-hour trend-indicator long signal, go long BTCUSDT with a 10% target", "stated", "04:56"),
               ("Short BTCUSDC in small steps every 1% up, each with a 1% target", "stated", "07:01"),
               ("Add to the long every 0.5% down, up to about 2.5% (averaging)", "stated", "10:28")],
        missing=["no stop-loss for the whole structure", "what happens when the 4-hour trend fails is not covered",
                 "Binance pairs, not Delta; fees of many small trades not counted"],
        contradictions=["'paisaa banegaa hee banegaa' (you will certainly make money) - no strategy is certain"],
        segments=[("09:47", "aapakaa shot maar maar ke skailping se paisaa banegaa hee banegaa",
                   "Taking shot after shot, scalping, you will certainly make money."),
                  ("10:28", "$500 har aadhe-aadhe pe daal denaa ... lagabhag 2.5% neeche jaane par aapake paas pooree $1000 se tred aa jaaegee",
                   "Put in $500 at every half percent; about 2.5% lower your full $1,000 is in the trade.")],
        tags=["averaging", "grid", "risk", "hindi", "binance"]),
    vid("alB20VpBk_A", "A Hindi creator replicates a trading-championship winner's strategy on BTC (15-minute bars, three "
        "years): trend markets only; the session volume profile's value area (Asia session 5:30 AM-2:30 PM IST, London 1:30 "
        "PM-10:30 PM IST); after a break of the value area, a 'low-effort' engulfing candle (volume below its 20-period "
        "average) in the break's direction; entry at the close, stop at the candle's extreme, target 2R. Result: 142 trades, "
        "a net loss after fees. He concludes the champion's 104% quarter came from position sizing (raising size in winning "
        "streaks, cutting it in losing ones), not the setup. Affiliate links marked.",
        "high: an honest replication with a negative after-fee result", concepts=["volume profile", "value area", "engulfing",
        "replication", "fees", "position sizing"], techniques=["volume-profile and order-flow approaches", "session-range breakouts"],
        indicators=["session volume profile (value area)", "volume 20-period average"], instruments=["BTC (Mudrex shown)"],
        channel_kind="educator", lang="hi", translation_note="romanised Hindi auto-captions; translated by the researcher",
        sponsorship="affiliate links marked (*), e.g. Mudrex fee tier; a paid club holds the full backtest",
        rules=[("Trade only in trending markets, not flat ones", "stated", "06:11"),
               ("Use the session volume profile's value area (Asia 5:30 AM-2:30 PM IST; London 1:30 PM-10:30 PM IST)", "stated", "07:32"),
               ("After the value area breaks, take a 'low-effort' engulfing candle (volume below its 20-period average)", "stated", "11:48"),
               ("Enter at the candle's close; stop at its low (long) / high (short); target 2R", "stated", "13:27")],
        missing=["the engulfing size threshold ('a difference of 6' on NASDAQ) was translated to about $20 on BTC by the creator",
                 "the full 142-trade table is behind a paid club (not seen)"],
        segments=[("00:16", "teen saal kaa baik test detaa ran kiyaa. 142 treds aae aur ant men net rijalt los aaphtar phees",
                   "We ran three years of backtest data: 142 trades, and the net result was a loss after fees."),
                  ("13:27", "entree jo hogee kloj pe hogee. usakaa jo stop rahegaa vo lo par rahegaa aur taaraget isakaa 2",
                   "Entry at the close; stop at the low; target 2 [R].")],
        chart_dependent=True, tags=["replication", "volume profile", "engulfing", "fees", "hindi"]),
    vid("OnsOQ5MtuSo", "A Hindi educator (Delta affiliate) sells a BTC straddle (86,000 strike in his example, a premium of "
        "about $10,580 on 0.1 BTC a side) and protects it with stop-limit orders that buy far out-of-the-money options "
        "(97,000 call, 75,000 put) only if price runs that far, so a large move is capped; he warns slippage in crypto "
        "options is a real problem and says he aims for about 2% a month. Copy-trading and affiliate promotion throughout.",
        "medium: an options-selling structure with conditional hedges on the venue", concepts=["straddle", "option selling",
        "stop-limit order", "slippage", "tail risk"], techniques=["options volatility and defined-risk structures"],
        instruments=["BTC options (Delta India)"], channel_kind="educator (affiliate)", lang="hi",
        translation_note="romanised Hindi auto-captions; translated by the researcher",
        sponsorship="affiliate: Delta Exchange India, Binance, CoinSwitch; copy-trading account promoted",
        rules=[("Sell an at-the-money straddle on a near BTC expiry", "stated", "16:42"),
               ("Place stop-limit BUY orders on far out-of-the-money options so the hedge only triggers on a big move", "stated", "17:22"),
               ("Size small: about 1 lot per Rs 1 lakh (his example of 300 USD per 10,000 INR is unclear)", "inferred", "04:54")],
        missing=["a stop-limit can fail to fill in a gap (the protection is not guaranteed)", "no exit/adjustment rule written out",
                 "the 2%/month expectation is a hope, not a measured result"],
        segments=[("09:46", "slipej dephinetalee kripto ke andar ek baree problam hai", "Slippage is definitely a big problem in crypto."),
                  ("17:22", "trigar ho jaaegaa, baay ho jaaegaa. to stradal kaa los protekt ho jaaegaa",
                   "It will trigger and buy, so the straddle's loss is protected."),
                  ("06:19", "main sirph eksapekt karataa hoon maheene kee 2% kee ritarn", "I only expect a 2% return a month.")],
        chart_dependent=True, tags=["options", "straddle", "option selling", "delta", "hindi"]),
    vid("zyAgy0jxN4c", "India's most-viewed Delta tutorial (Hindi, 1.8M views; a Delta affiliate): account setup, the futures "
        "and options screens, how leverage multiplies exposure (Rs 1,000 at 100x controls about Rs 1 lakh, so a 1% adverse "
        "move wipes out the capital), advice not to use 100x, to start with futures rather than options and with the top "
        "coins, and how stop-loss/target and the liquidation price appear on the order form (at 10x the liquidation price "
        "is far away).", "medium: the venue's order flow as most Indian beginners learn it",
        concepts=["leverage", "liquidation price", "stop-loss", "lots"], channel_kind="educator (affiliate)", lang="hi",
        translation_note="romanised Hindi auto-captions; translated by the researcher",
        sponsorship="affiliate: Delta Exchange sign-up link; insurance affiliate links",
        rules=[("Do not use 100x leverage even though the venue offers it", "stated", "08:37"),
               ("Beginners: start with futures, not options", "stated", "09:21")],
        segments=[("07:48", "agar aapane 100 taaims tak kaa lavarej le rakhaa hai aur praais 1% bhee gir",
                   "If you have taken up to 100x leverage and the price falls even 1%... [your capital is gone]"),
                  ("08:37", "bhale hee kanpanee levarej de rahee hai lekin aapane 100 taaims tak kaa lavarej naheen lenaa hai",
                   "Even though the company gives leverage, you must not take up to 100x.")],
        tags=["delta", "leverage", "beginner", "hindi"]),
    vid("bBC-nXj3Ng4", "A mathematics channel's explainer of how Bitcoin works: a public ledger of signed transactions "
        "(public/private keys, a unique id per transaction), 'the history of transactions is the currency', SHA-256 hashing, "
        "proof of work that makes each block costly to produce and cheap to check, blocks chained by the previous block's "
        "hash, the longest (most-work) chain as the agreed history, double-spend attacks needing close to 50% of the "
        "compute, ~10-minute blocks, a geometrically falling block reward (21 million cap) and fees. Made in 2017: its "
        "'12.5 BTC per block' is out of date.", "high: foundations, clearly explained (2017)",
        concepts=["ledger", "digital signatures", "hash function", "proof of work", "longest chain", "double spending",
                  "block reward", "fees"], channel_kind="education (mathematics)",
        sponsorship="funded in part by Protocol Labs (disclosed in the description)",
        segments=[("09:49", "What it is, is a ledger. The history of transactions is the currency."),
                  ("15:23", "once you know that number, it's really quick to verify"),
                  ("19:33", "if everyone agrees to give preference to whichever blockchain has the most work put into it"),
                  ("20:58", "unless she has close to 50% of the computing resources among all of the miners"),
                  ("22:56", "right now, the reward is 12.5 Bitcoin per block")],
        contradictions=["'12.5 BTC per block' was true in 2017; the subsidy has been 3.125 BTC since block 840,000 (April 2024)"],
        tags=["foundations", "proof of work", "blockchain"]),
]
