"use client";

// Premium Strategies > Gold > Gold BACKTESTING (30 Dec 2026, the owner: "add all the paper trading strategies here to the Premium Strategies module also, do not remove from
// here"): the paper boards of this module, on the accounts that page has already read. The backtests of every version stay in the module.
import Link from "next/link";
import type { Summary } from "../premium-strategies/PaperDesk";
import { GbStyles, useGbFile } from "./GbShell";
import { Boards } from "./PaperBoards";
import type { GbIndex } from "./gbData";

export default function InPremium({ summary, error }: { summary: Summary | null; error: string | null }) {
  const index = useGbFile<GbIndex>("index");
  return (
    <div className="gb ps-gap">
      <Boards index={index.data} summary={summary} error={error}
        home={<>the same accounts as in the module Gold BACKTESTING; every version&apos;s backtest is there, and the best 20 of each strategy in <Link href="/gold-backtesting/top20" prefetch={false}>Top 20 Strategies</Link></>} />
      <GbStyles />
    </div>
  );
}
