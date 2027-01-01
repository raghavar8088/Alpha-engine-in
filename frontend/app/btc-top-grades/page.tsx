"use client";

// /btc-top-grades: the module's own page. What it shows is in ./BtcTopGrades.tsx, which Premium Strategies > Crypto shows as well (30 Dec 2026).
import { usePaperSummary } from "../premium-strategies/PaperDesk";
import BtcTopGrades from "./BtcTopGrades";

export default function BtcTopGradesPage() {
  const { summary, error } = usePaperSummary("crypto");
  return <BtcTopGrades summary={summary} error={error} />;
}
