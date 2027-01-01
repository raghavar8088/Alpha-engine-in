"use client";

// Gold Desk / Version 2: this module's Version 2 collections, each on the live ranked board (every strategy on its own
// Rs 10 lakh paper account) with its rules, sources, checks and switches below. Two chips:
//   - the gold scalping list (10 Dec 2026, the owner's 100-video list read in sets; source youtube_gold_scalp,
//     premium-strategies/GoldScalp.tsx) - the default;
//   - the owner's 100-channel Indian YouTube list's gold strategies (source youtube_v2, premium-strategies/IndiaV2.tsx).
// Only the chosen view is mounted, so the desk summary is polled once. Paper only.
import { useState } from "react";
import Link from "next/link";
import dynamic from "next/dynamic";
import PageHeader from "../../../components/PageHeader";
import { IndiaV2Tab } from "../../premium-strategies/IndiaV2";
import { usePaperSummary } from "../../premium-strategies/PaperDesk";
import Segments from "../../premium-strategies/Segments";
import PsBoardStyles from "../../premium-strategies/PsBoardStyles";   // the board and chip styles live on the Premium Strategies page

const GoldScalp = dynamic(() => import("../../premium-strategies/GoldScalp"), { ssr: false, loading: () => <p style={{ color: "var(--text-muted)", fontSize: 12 }}>Loading the gold scalping list…</p> });

function GoldScalpView() {
  const { summary, error } = usePaperSummary("gold");
  return (
    <>
      <Segments market="gold" summary={summary} error={error} lockStudy="youtube_gold_scalp" />
      <GoldScalp summary={summary} error={error} />
    </>
  );
}

export default function GoldDeskVersion2Page() {
  const [view, setView] = useState<"gsc" | "india">("gsc");
  return (
    <div className="page">
      <Link href="/gold-desk" style={{ fontSize: 13 }}>← Gold Desk</Link>
      <PageHeader
        crumb="Gold Desk / Version 2"
        title="Version 2"
        subtitle="Strategies read from the owner's YouTube lists with the Video Lab, each paper trading its own ₹10 lakh on live gold data (Delta Exchange XAUTUSD, simulated orders only). Kept apart from every older collection of this module."
      />
      <PsBoardStyles />
      <div className="ps-chips" role="tablist" style={{ margin: "4px 0 12px" }}>
        <button role="tab" aria-selected={view === "gsc"} className={`ps-chip${view === "gsc" ? " on" : ""}`} onClick={() => setView("gsc")}>
          Gold scalping list (new)
        </button>
        <button role="tab" aria-selected={view === "india"} className={`ps-chip${view === "india" ? " on" : ""}`} onClick={() => setView("india")}>
          The 100-channel Indian list
        </button>
        <Link href="/premium-strategies" style={{ fontSize: 12, alignSelf: "center" }}>Premium Strategies →</Link>
      </div>
      {view === "gsc" ? <GoldScalpView /> : <IndiaV2Tab modules={["gold-desk"]} />}
    </div>
  );
}
