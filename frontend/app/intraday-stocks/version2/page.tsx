"use client";

// Intraday Stocks / Version 2: the owner's 100-channel Indian YouTube list (batch 1, channels 1-25) - this module's strategies
// on the live ranked board (each on its own Rs 10 lakh paper account) with their rules, sources, checks and switches
// folded below. Paper only: premium-strategies/IndiaV2.tsx; the desk runs them as source youtube_v2.
import Link from "next/link";
import PageHeader from "../../../components/PageHeader";
import { IndiaV2Tab } from "../../premium-strategies/IndiaV2";

export default function IntradayStocksVersion2Page() {
  return (
    <div className="page">
      <Link href="/intraday-stocks" style={{ fontSize: 13 }}>← Intraday Stocks</Link>
      <PageHeader
        crumb="Intraday Stocks / Version 2"
        title="Version 2 · the 100-channel Indian list"
        subtitle="Strategies read from the owner's 100 YouTube channels with the Video Lab, each paper trading its own ₹10 lakh on live data (not backtested). Kept apart from every older collection of this module."
      />
      <IndiaV2Tab modules={["intraday-stocks"]} />
    </div>
  );
}
