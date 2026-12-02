"use client";

// A study's tab as a trading board (2 Dec 2026, the owner's ask: "wherever only strategy info is there, the strategy
// leaderboard view"): the same live board as the market tabs (./Segments, locked to the study's source) - every column,
// ranked among all strategies of that market, View all details, open positions, latest trades - with one chip per
// market the study trades in, and the study's own write-up (its channels, rules and videos) folded below. A study with
// no book on the paper desk shows its write-up as before.
import { useMemo, useState, type ReactNode } from "react";
import type { Summary } from "./PaperDesk";
import Segments, { SEG_PLACE, type MarketTab, type SegId } from "./Segments";

const MARKETS: { id: MarketTab; label: string }[] = [
  { id: "indian", label: "Indian Market" }, { id: "crypto", label: "Crypto" }, { id: "gold", label: "Gold" }, { id: "global", label: "Forex & US" },
];

export default function StudyBoards({ source, summary, error, about, children }: {
  source: string; summary: Summary | null; error: string | null; about: string; children: ReactNode;
}) {
  // the study's books per market and, within each market, per sub-tab (segment)
  const counts = useMemo(() => {
    const src: Record<string, string> = {};
    (summary?.accounts ?? []).forEach((a) => { src[a.id] = a.source; });
    const byMarket: Partial<Record<MarketTab, number>> = {};
    const bySeg: Partial<Record<SegId, number>> = {};
    const books = (summary?.status as { books?: Record<string, { segment?: string }[]> } | undefined)?.books ?? {};
    Object.entries(books).forEach(([id, bs]) => {
      if (src[id] !== source) return;
      bs.forEach((b) => {
        const seg = b.segment as SegId;
        const place = SEG_PLACE[seg];
        if (!place) return;
        byMarket[place.tab] = (byMarket[place.tab] ?? 0) + 1;
        bySeg[seg] = (bySeg[seg] ?? 0) + 1;
      });
    });
    return { byMarket, bySeg };
  }, [summary, source]);
  const markets = MARKETS.filter((m) => (counts.byMarket[m.id] ?? 0) > 0);
  const [picked, setPicked] = useState<MarketTab | null>(null);
  const market = markets.find((m) => m.id === picked)?.id ?? markets[0]?.id;
  // open each market on its first sub-tab that holds this study's strategies
  const firstSeg = market ? (Object.keys(SEG_PLACE) as SegId[]).find((s) => SEG_PLACE[s].tab === market && (counts.bySeg[s] ?? 0) > 0) : undefined;

  if (summary && !markets.length) return <>{children}</>;
  return (
    <>
      {markets.length > 1 && (
        <div className="ps-chips" role="tablist" aria-label="Market">
          {markets.map((m) => (
            <button key={m.id} role="tab" aria-selected={m.id === market} className={`ps-chip${m.id === market ? " on" : ""}`}
              onClick={() => setPicked(m.id)}>
              {`${m.label} · ${counts.byMarket[m.id]}`}
            </button>
          ))}
        </div>
      )}
      <Segments key={`${source}-${market ?? "loading"}`} market={market ?? "indian"} summary={summary} error={error} lockStudy={source}
        focus={firstSeg ? { seg: firstSeg, study: source, at: 0 } : null} />
      <details className="sb-about">
        <summary>{about}</summary>
        {children}
      </details>
      <style jsx>{`
        .sb-about { margin-top: 4px; }
        .sb-about > summary { cursor: pointer; font-weight: 700; color: var(--brand); padding: 8px 0; }
      `}</style>
    </>
  );
}
