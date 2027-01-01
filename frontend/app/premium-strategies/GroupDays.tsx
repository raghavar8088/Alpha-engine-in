"use client";

// A whole board's daily performance (5 Dec 2026, the owner's ask: the Delta desk cards' daily boxes, win and loss days and
// calendar heatmap at the Premium Strategies account level - the All accounts tab and every market / study board).
//
// No new read: the trades the board's risk-adjusted rank already read (useRiskBoard), one account at a time. A strategy's
// days are its row's days (dailyStrip's DayCells: each closed trade on its own session date, net of all costs, on the
// board's market); a board's day adds them up over every strategy shown. Returns are on the strategies' combined capital
// (₹10,00,000 an account), so a day's % is the average strategy's that day.
import { useMemo } from "react";
import GlassPanel from "../../components/GlassPanel";
import { analyse, type DbdTrade } from "./dailyPnl";
import { DayBlock, DayCalendar, type StripDay } from "./dailyStrip";
import { rupees } from "./format";
import type { PackDay } from "./boardPack";

/** `days`: the member's days when the tab's file has them (boardPack.ts); else they come from its trades. */
export type GroupMember = { trades: DbdTrade[] | undefined; days?: PackDay[]; mkt: string | null; capital: number };

/** Every member's days added up by date, oldest first, with the capital and count of the members that were read. */
export function sumDays(members: GroupMember[]): { days: StripDay[]; capital: number; n: number } {
  const by = new Map<string, StripDay>();
  let capital = 0, n = 0;
  members.forEach((m) => {
    if (!m.trades && !m.days) return;
    n += 1;
    capital += m.capital;
    (m.days ?? analyse(m.trades ?? [], 1, m.mkt).days).forEach((d) => {
      const x = by.get(d.date) ?? { date: d.date, pnl: 0, trades: 0 };
      x.pnl += d.pnl;
      x.trades = (x.trades ?? 0) + d.trades;
      by.set(d.date, x);
    });
  });
  return { days: [...by.values()].sort((a, b) => a.date.localeCompare(b.date)), capital, n };
}

export default function GroupDays({ members, ready, loaded, total, what, where }: {
  members: GroupMember[];
  ready: boolean;        // the rank's first read is done
  loaded: number; total: number;
  what: string;          // the panel's note: which strategies these are
  where: string;         // "on this market" / "on every market" - for the sentence below the calendar
}) {
  const g = useMemo(() => sumDays(members), [members]);
  const missing = members.length - g.n;
  const each = g.n && g.capital === g.n * 1000000 ? `${g.n} account${g.n === 1 ? "" : "s"} of ₹10,00,000` : `${g.n} account${g.n === 1 ? "" : "s"}`;
  return (
    <GlassPanel title="Daily performance" note={what}>
      {!ready ? (
        <p className="ps-foot">{`Reading every strategy's trades… ${loaded} of ${total}`}</p>
      ) : !g.days.length ? (
        <p className="ps-foot">No closed trade yet, so there is no day to show.</p>
      ) : (
        <div className="gd">
          <DayBlock days={g.days} capital={g.capital || undefined}
            title={`${g.n === 1 ? "The one strategy" : `All ${g.n} strategies`} together`}
            note={`${g.days.length} day${g.days.length === 1 ? "" : "s"} with a closed trade`} />
          <div className="gd-cal">
            <DayCalendar days={g.days} capital={g.capital || undefined} basis={`their combined capital (${rupees(g.capital)}, ${each})`} />
          </div>
          <p className="ps-foot">
            {`Each day adds up the net P&L, after all costs, of every closed trade these strategies took that session ${where} - the `
              + "days in each row's Daily performance boxes, added together. A day's return is on their combined capital, so it is "
              + "the average strategy's return that day."
              + (loaded < total ? ` Reading the strategies again: ${loaded} of ${total} so far.`
                : missing > 0 ? ` ${missing} strateg${missing === 1 ? "y's" : "ies'"} trades could not be read and ${missing === 1 ? "is" : "are"} left out.` : "")}
          </p>
        </div>
      )}
      <style jsx>{`
        .gd { display: flex; flex-direction: column; }
        .gd-cal { margin-top: 16px; }
      `}</style>
    </GlassPanel>
  );
}
