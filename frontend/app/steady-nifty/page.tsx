"use client";

// Steady NIFTY Strategies (29 Dec 2026, the owner: "yes, put the other five on paper trading"): five same-day NIFTY option strategies, always one lot,
// Rs 3,00,000 of PAPER money each. The board is the Premium Strategies page's own (../premium-strategies/Segments.tsx, its layout switched on), locked
// to this study. The accounts trade on the Premium paper desk (premium-paper-service/nifty_steady.py). Nothing on this page can send an order; it is
// not the real-money desk above it in the menu.
import dynamic from "next/dynamic";
import PageHeader from "../../components/PageHeader";
import { usePaperSummary } from "../premium-strategies/PaperDesk";
import PsBoardStyles from "../premium-strategies/PsBoardStyles";
import Segments, { PremiumBoardLayout } from "../premium-strategies/Segments";
import Note from "./Note";

const Backtest = dynamic(() => import("./Backtest"), { ssr: false, loading: () => <p style={{ color: "var(--text-muted)", fontSize: 12 }}>Loading the backtest…</p> });

export default function SteadyNiftyPage() {
  const { summary, error } = usePaperSummary("indian");
  return (
    <PremiumBoardLayout.Provider value={true}>
      <div className="ps-page">
        <PageHeader
          crumb="Indian Market Option Live Trading / Steady NIFTY Strategies"
          title="Steady NIFTY Strategies"
          subtitle="Five NIFTY option strategies, 1 lot a trade, each paper trading its own ₹3,00,000 account. In and out on the same day."
        />
        <PsBoardStyles />
        <Note />
        <Segments market="indian" summary={summary} error={error} lockStudy="nifty_steady" focus={{ seg: "in_options", study: "nifty_steady", at: 0 }} />
        <Backtest />
      </div>
    </PremiumBoardLayout.Provider>
  );
}
