"""World Market Info (BTC) - dated events of the curated knowledge base (28 Nov 2026).

Scheduled events (FOMC meetings, CPI releases) carry their scheduled date only: the content of a release is learned
when it is published, so an event study may condition on the date, never on the outcome. Past events are dated from
their sources. Dates are UTC calendar dates unless a time zone is given."""

R = {"status": "reviewed", "verified_at": "2026-11-28", "by": "researcher (World Market Info build)"}
FED, BLS, WIKI = "src.fed-fomc-calendar", "src.bls-cpi-schedule", "src.bitcoin-wiki-controlled-supply"


def evt(id, title, kind, at, sources, status="past", time_local=None, notes=None, importance="high", tags=()):
    d = {"id": f"evt.{id}", "asset": "BTC", "title": title, "kind": kind, "at": at, "status": status,
         "importance": importance, "source_ids": list(sources), "tags": list(tags), "review": R}
    if time_local:
        d["time_local"] = time_local
    if notes:
        d["notes"] = notes
    return d


def fomc(day, sep=False):
    status = "scheduled" if day >= "2026-11-28" else "past"
    return evt(f"fomc-{day}", "FOMC meeting ends" + (" (with a Summary of Economic Projections)" if sep else ""),
               "fomc", day, [FED], status=status,
               notes="the decision's content is learned at its release; dates stay tentative until confirmed at the "
                     "preceding meeting", tags=["fomc", "rates"])


EVENTS = [
    # FOMC 2026 (the second day of each two-day meeting)
    fomc("2026-01-28"), fomc("2026-03-18", True), fomc("2026-04-29"), fomc("2026-06-17", True), fomc("2026-07-29"),
    fomc("2026-09-16", True), fomc("2026-10-28"), fomc("2026-12-09", True),
    # US CPI releases
    evt("cpi-2026-11-10", "US CPI for October 2026", "cpi", "2026-11-10", [BLS], time_local="08:30 America/New_York",
        notes="19:00 IST (US winter time)", tags=["cpi", "inflation"]),
    evt("cpi-2026-12-10", "US CPI for November 2026", "cpi", "2026-12-10", [BLS], status="scheduled",
        time_local="08:30 America/New_York", notes="19:00 IST (US winter time)", tags=["cpi", "inflation"]),
    # protocol
    evt("halving-2012", "Halving at block 210,000 (subsidy 50 -> 25 BTC)", "halving", "2012-11-28", [WIKI], tags=["halving"]),
    evt("halving-2016", "Halving at block 420,000 (25 -> 12.5 BTC)", "halving", "2016-07-09", [WIKI], tags=["halving"]),
    evt("halving-2020", "Halving at block 630,000 (12.5 -> 6.25 BTC)", "halving", "2020-05-11", [WIKI], tags=["halving"]),
    evt("halving-2024", "Halving at block 840,000 (6.25 -> 3.125 BTC)", "halving", "2024-04-20", [WIKI], tags=["halving"]),
    # regulation, venues and shocks
    evt("terra-depeg", "UST loses its dollar peg", "shock", "2022-05", ["src.sec-terraform"], tags=["stablecoin"]),
    evt("ftx-collapse", "FTX collapses", "venue_failure", "2022-11", ["src.sec-ftx"], tags=["venue risk"]),
    evt("sec-ftx-charges", "SEC charges FTX's founder", "regulatory", "2022-12-13", ["src.sec-ftx"], importance="medium",
        tags=["sec"]),
    evt("sec-terraform-charges", "SEC charges Terraform Labs and its CEO", "regulatory", "2023-02-16", ["src.sec-terraform"],
        importance="medium", tags=["sec"]),
    evt("usdc-svb", "USDC reserves stuck at Silicon Valley Bank; USDC trades down to 86 cents", "shock", "2023-03-10",
        ["src.fed-svb-stablecoins", "src.news-usdc-svb"], tags=["stablecoin"]),
    evt("delta-btcusd-listing", "Delta India lists the BTCUSD perpetual", "venue", "2023-12-18", ["src.delta-products-api"],
        importance="medium", notes="launch_time 2023-12-18T13:10:39Z; the book stayed nearly empty until March 2024",
        tags=["delta"]),
    evt("spot-etf-approval", "SEC approves spot bitcoin ETPs", "regulatory", "2024-01-10", ["src.sec-spot-etp-statement"],
        tags=["etf", "sec"]),
    evt("delta-liquidity-start", "Delta BTCUSD's first of 30 straight days with 100,000+ contracts", "data", "2024-03-23",
        ["src.delta-market-data-api"], importance="low", notes="the start of this module's analyses (quality.py)",
        tags=["delta", "data quality"]),
    evt("carry-unwind-2024", "Cross-market deleveraging; BTC's hourly low on Delta", "shock", "2024-08-05",
        ["src.bis-aug-2024", "src.delta-market-data-api"], tags=["deleveraging"]),
    evt("record-high-2025", "BTC record above $125,000", "market", "2025-10-05", ["src.news-oct-2025-ath"],
        notes="Delta BTCUSD daily high 126,205.5 on 6 Oct", tags=["record high"]),
    evt("liquidations-2025-10", "Tariff announcement and the largest liquidation wave", "shock", "2025-10-10",
        ["src.news-oct-2025-liquidations", "src.delta-market-data-api"], tags=["liquidations"]),
    evt("low-2026-11", "Lowest low since the 2025 record on Delta (55,129.0)", "market", "2026-11-21",
        ["src.delta-market-data-api"], importance="medium", tags=["drawdown"]),
]
