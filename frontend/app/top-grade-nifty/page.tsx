"use client";

// Top Grade NIFTY Options Strategies (26 Dec 2026, the owner: "add this 10 strategies for paper trading, create sub module under the Indian
// Market Option Live Trading ... allocate 10 lakh for each", "the module should look exactly like Premium Strategies, add all the table
// features", then "add this strategies also" for ten more, then the open-interest rule, "put all 21 live"): 21 NIFTY option buyers, Rs 10,00,000 of PAPER money each. The board is the
// Premium Strategies page's own (../premium-strategies/Segments.tsx, its layout switched on), locked to this study, so every table feature
// there is here too and stays so. The accounts trade on the Premium paper desk (premium-paper-service/nifty_top_grade.py). Nothing on this
// page can send an order; it is not the real-money desk above it in the menu.
import dynamic from "next/dynamic";
import PageHeader from "../../components/PageHeader";
import { usePaperSummary } from "../premium-strategies/PaperDesk";
import PsBoardStyles from "../premium-strategies/PsBoardStyles";
import Segments, { PremiumBoardLayout } from "../premium-strategies/Segments";

const Backtest = dynamic(() => import("./Backtest"), { ssr: false, loading: () => <p style={{ color: "var(--text-muted)", fontSize: 12 }}>Loading the backtest…</p> });

export default function TopGradeNiftyPage() {
  const { summary, error } = usePaperSummary();
  return (
    <PremiumBoardLayout.Provider value={true}>
      <div className="ps-page">
        <PageHeader
          crumb="Indian Market Option Live Trading / Top Grade NIFTY Options Strategies"
          title="Top Grade NIFTY Options Strategies"
          subtitle="21 NIFTY option-buying strategies, each paper trading its own ₹10,00,000 account. Buy and sell on the same day."
        />
        <PsBoardStyles />
        <div className="ps-banner" role="note">
          <span className="ps-pill ps-pill-warn">Paper only</span>
          <span>
            <b>Not proven: do not use real money on these.</b>{" "}
            TGN-01 to TGN-20 made 43% to 56% a month in the backtest of the last 2 years, the same years they were chosen on. On older years they had never
            seen (August 2020 to December 2024), the first ten (TGN-01 to TGN-10) all lost money. The second ten (TGN-11 to TGN-20)
            are not tested on those years. The open-interest rule (TGN-21) made money in every year from 2020 to 2026 in the backtest, but its
            profit has become smaller.
          </span>
        </div>
        <Segments market="indian" summary={summary} error={error} lockStudy="nifty_top_grade" focus={{ seg: "in_options", study: "nifty_top_grade", at: 0 }} />
        <Backtest />
      </div>
    </PremiumBoardLayout.Provider>
  );
}
