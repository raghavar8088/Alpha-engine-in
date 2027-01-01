"use client";

// The modules whose paper accounts are on this page too (30 Dec 2026, the owner: "add all the paper trading strategies here to the Premium Strategies module also, do not
// remove from here, add there"): one chip a module on its market's tab. Nothing is moved and nothing is copied: the modules stay in the menu, and a tab here shows the same
// accounts and the same backtests, loaded when its chip is opened. Paper money only.
import dynamic from "next/dynamic";
import Link from "next/link";
import type { ReactNode } from "react";
import NoteSteady from "../steady-nifty/Note";
import NoteTopGrade from "../top-grade-nifty/Note";
import { PAPER_SETS } from "./paperSets";
import type { Summary } from "./PaperDesk";
import Segments, { type MarketTab } from "./Segments";

const Loading = ({ what }: { what: string }) => <p className="ps-foot">{`Loading ${what}…`}</p>;
const BtcTopGrades = dynamic(() => import("../btc-top-grades/BtcTopGrades"), { ssr: false, loading: () => <Loading what="the BTC Top Grades accounts" /> });
const GoldBacktesting = dynamic(() => import("../gold-backtesting/InPremium"), { ssr: false, loading: () => <Loading what="the Gold BACKTESTING accounts" /> });
const BestBacktested = dynamic(() => import("../best-backtested/BestBacktested"), { ssr: false, loading: () => <Loading what="the Best Backtested accounts" /> });
const TopGradeBacktest = dynamic(() => import("../top-grade-nifty/Backtest"), { ssr: false, loading: () => <Loading what="the backtest" /> });
const SteadyBacktest = dynamic(() => import("../steady-nifty/Backtest"), { ssr: false, loading: () => <Loading what="the backtest" /> });
const T10Backtest = dynamic(() => import("../nifty-top10/NiftyTop10").then((m) => m.T10Backtest), { ssr: false, loading: () => <Loading what="the backtest" /> });
const BtcLab = dynamic(() => import("../world-market-info/InPremium"), { ssr: false, loading: () => <Loading what="the BTC Strategy Lab" /> });
const Videos592 = dynamic(() => import("./Videos592"), { ssr: false, loading: () => <Loading what="the rules of the 592 videos" /> });
const PaperSet = dynamic(() => import("./PaperSet"), { ssr: false, loading: () => <Loading what="the rules and the backtest" /> });

type Data = { summary: Summary | null; error: string | null };
type Module = { id: string; market: MarketTab; label: string; sources: string[]; n?: number; home?: { href: string; name: string }; view: (d: Data) => ReactNode };

/** A study's live board, on the market's sub-tab its accounts trade in. */
const board = (study: string, { summary, error }: Data) => (
  <Segments key={study} market="indian" summary={summary} error={error} lockStudy={study} focus={{ seg: "in_options", study, at: 0 }} />
);

export const MODULES: Module[] = [
  // on the server's option desk, not on the paper desk: its number is written here
  { id: "bb", market: "indian", label: "Best Backtested Strategies", sources: [], n: 106, home: { href: "/best-backtested", name: "Best Backtested Strategies" },
    view: () => <div className="ps-own"><BestBacktested inside /></div> },
  { id: "tgn", market: "indian", label: "Top Grade NIFTY Options Strategies", sources: ["nifty_top_grade"], home: { href: "/top-grade-nifty", name: "Top Grade NIFTY Options Strategies" },
    view: (d) => <><NoteTopGrade />{board("nifty_top_grade", d)}<TopGradeBacktest /></> },
  { id: "nst", market: "indian", label: "Steady NIFTY Strategies", sources: ["nifty_steady"], home: { href: "/steady-nifty", name: "Steady NIFTY Strategies" },
    view: (d) => <><NoteSteady />{board("nifty_steady", d)}<SteadyBacktest /></> },
  { id: "t10", market: "indian", label: "Top 10 NIFTY Strategies", sources: ["nifty_top10"], home: { href: "/nifty-top10", name: "Top 10 NIFTY Strategies" },
    view: (d) => <>{board("nifty_top10", d)}<div className="ps-own"><T10Backtest /></div></> },
  // all 665 strategies of the 592 NIFTY option videos (26 Dec 2026, the owner: "complete the rules, after that add all the 665 strategies"): their board, then every rule,
  // what its video left open and what was put there
  { id: "yn", market: "indian", label: "592 NIFTY videos, every strategy", sources: ["yt592_videos"],
    view: (d) => <>{board("yt592_videos", d)}<Videos592 /></> },
  { id: "btg", market: "crypto", label: "BTC Top Grades Strategies", sources: ["btc_top_grades"], home: { href: "/btc-top-grades", name: "BTC Top Grades Strategies" },
    view: (d) => <BtcTopGrades {...d} inside /> },
  { id: "trl", market: "crypto", label: "TRL-10, hourly Bitcoin sell from The Trade Room", sources: ["trade_room_hourly_sell"],
    view: (d) => <Segments key="trl" market="crypto" summary={d.summary} error={d.error} lockStudy="trade_room_hourly_sell" /> },
  // in the lab's own records on the server, not on the paper desk: its number is written here
  { id: "lab", market: "crypto", label: "BTC Strategy Lab", sources: [], n: 49, home: { href: "/world-market-info", name: "World Market Info, tab BTC Strategy Lab & Paper Trading" },
    view: () => <BtcLab /> },
  { id: "gbt", market: "gold", label: "Gold BACKTESTING · Top 20 Strategies", sources: ["gold_tuned_versions", "gold_tuned_10x", "gold56_versions", "sf0451_versions"],
    home: { href: "/gold-backtesting", name: "Gold BACKTESTING" }, view: (d) => <GoldBacktesting {...d} /> },
];

// strategies that were built or asked for on paper and had never got there (paperSets.ts): their live board, then their rules and backtests
MODULES.push(...PAPER_SETS.map((s): Module => ({
  id: s.id, market: s.market, label: s.label, sources: [s.source],
  view: (d) => (
    <>
      <Segments key={s.id} market={s.market} summary={d.summary} error={d.error} lockStudy={s.source} focus={{ seg: s.seg, study: s.source, at: 0 }} />
      <PaperSet key={`rules-${s.id}`} set={s} />
    </>
  ),
})));

/** The chips of one market; `view` is the one that is open. */
export function ModuleChips({ market, view, open, summary }: { market: MarketTab; view: string; open: (v: `mod:${string}`) => void; summary: Summary | null }) {
  return (
    <>
      {MODULES.filter((m) => m.market === market).map((m) => {
        const v = `mod:${m.id}` as const, n = m.n ?? (summary?.accounts ?? []).filter((a) => m.sources.includes(a.source)).length;
        return (
          <button key={m.id} type="button" role="tab" aria-selected={view === v} className={`ps-chip${view === v ? " on" : ""}`} onClick={() => open(v)}>
            {`${m.label} (new)${n ? ` · ${n}` : ""}`}
          </button>
        );
      })}
    </>
  );
}

/** What the open chip shows; nothing when the open one is not a module's. */
export default function ModuleTab({ market, view, summary, error }: Data & { market: MarketTab; view: string }) {
  const m = MODULES.find((x) => x.market === market && `mod:${x.id}` === view);
  if (!m) return null;
  return (
    <>
      {m.home && <p className="ps-foot" style={{ margin: 0 }}>{"These accounts are also in the menu, in their own module: "}<Link href={m.home.href} prefetch={false}>{`${m.home.name} →`}</Link></p>}
      {m.view({ summary, error })}
      <style jsx global>{`
        .ps-page .ps-gap { display: flex; flex-direction: column; gap: 16px; }
        /* a module with panels of its own keeps their spacing here */
        .ps-page .ps-own .panel { padding-bottom: 0; }
        .ps-page .ps-own .panel > :not(.panel-head) { margin-left: 0; margin-right: 0; }
        .ps-page .ps-own .panel > .panel-head + * { margin-top: 0; }
      `}</style>
    </>
  );
}
