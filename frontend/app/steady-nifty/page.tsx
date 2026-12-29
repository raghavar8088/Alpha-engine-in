"use client";

// Steady NIFTY Strategies (29 Dec 2026, the owner: "yes, put the other five on paper trading"): five same-day NIFTY option strategies, always one lot,
// Rs 3,00,000 of PAPER money each. The board is the Premium Strategies page's own (../premium-strategies/Segments.tsx, its layout switched on), locked
// to this study. The accounts trade on the Premium paper desk (premium-paper-service/nifty_steady.py). Nothing on this page can send an order; it is
// not the real-money desk above it in the menu.
import dynamic from "next/dynamic";
import Link from "next/link";
import PageHeader from "../../components/PageHeader";
import { usePaperSummary } from "../premium-strategies/PaperDesk";
import PsBoardStyles from "../premium-strategies/PsBoardStyles";
import Segments, { PremiumBoardLayout } from "../premium-strategies/Segments";

const Backtest = dynamic(() => import("./Backtest"), { ssr: false, loading: () => <p style={{ color: "var(--text-muted)", fontSize: 12 }}>Loading the backtest…</p> });

export default function SteadyNiftyPage() {
  const { summary, error } = usePaperSummary();
  return (
    <PremiumBoardLayout.Provider value={true}>
      <div className="ps-page">
        <PageHeader
          crumb="Indian Market Option Live Trading / Steady NIFTY Strategies"
          title="Steady NIFTY Strategies"
          subtitle="Five NIFTY option strategies, 1 lot a trade, each paper trading its own ₹3,00,000 account. In and out on the same day."
        />
        <PsBoardStyles />
        <div className="ps-banner" role="note">
          <span className="ps-pill ps-pill-warn">Paper only</span>
          <span>
            <b>Not proven: do not use real money on these yet.</b>{" "}
            With 1 lot each, all five made money in the backtest from August 2020 to December 2026. But they were chosen when those years were already known, so
            only the paper trades from now on are a real test. NST-01, NST-02 and NST-05 trade only on NIFTY&apos;s weekly expiry day; NST-03 and NST-04 can trade every day.
            The sixth of the set, “Lean: open interest”, is TGN-21 on <Link href="/top-grade-nifty">Top Grade NIFTY Options Strategies</Link>.
          </span>
        </div>
        <Segments market="indian" summary={summary} error={error} lockStudy="nifty_steady" focus={{ seg: "in_options", study: "nifty_steady", at: 0 }} />
        <Backtest />
      </div>
    </PremiumBoardLayout.Provider>
  );
}
