"use client";

// "Premium Strategies View" on the Delta Exchange Live Trading module's strategy tables (1 Jan 2027, the owner's ask): a
// button on every strategy, and one over the table for all of them, that shows the strategy's PAPER row exactly as the
// Premium Strategies page shows it, in a row of its own right under the real-money one, so the two can be compared.
// Read only: nothing here changes a switch, a lot or an order.
//
// This file is the light part every table carries: the buttons and the empty row. What fills the row (the board's own
// cells, its ready-made file, the rank) is PremiumBoardRow.tsx, loaded at the first click.
import { useLayoutEffect, useMemo, useRef, useState } from "react";
import dynamic from "next/dynamic";

const Row = dynamic(() => import("./PremiumBoardRow").then((m) => m.PremiumBoardRow), { ssr: false, loading: () => <span>Loading the Premium Strategies view…</span> });
// 2 Jan 2027 (the owner's ask): on the two desks of Delta Live Telegram Trading (`tg`) the row is the channel's own of Telegram signals
const TgRow = dynamic(() => import("../delta-telegram/TelegramBoardRow").then((m) => m.TelegramBoardRow), { ssr: false, loading: () => <span>Loading the Telegram signals view…</span> });
const TgFeed = dynamic(() => import("../delta-telegram/TelegramBoardRow").then((m) => m.TelegramBoardFeed), { ssr: false });
const Feed = dynamic(() => import("./PremiumBoardRow").then((m) => m.PremiumBoardFeed), { ssr: false });

export type PremiumView = { all: boolean; any: boolean; on: (id: string) => boolean; flip: (id: string) => void; flipAll: () => void };
/** Which strategies of one table show their Premium row: all or none, and the ones clicked the other way. */
export function usePremiumView(): PremiumView {
  const [s, set] = useState<{ all: boolean; not: ReadonlySet<string> }>({ all: false, not: new Set() });
  return useMemo(() => ({
    all: s.all, any: s.all || s.not.size > 0,
    on: (id) => s.all !== s.not.has(id),
    flip: (id) => set((x) => { const not = new Set(x.not); if (!not.delete(id)) not.add(id); return { ...x, not }; }),
    flipAll: () => set((x) => ({ all: !x.all, not: new Set() })),
  }), [s]);
}

export type FeedRow = { acct: string; mkt: string; id?: string };
/** Reads the Premium boards once for the whole table, and only while one of its strategies shows its Premium row. */
export function PremiumFeed({ view, rows, tg }: { view: PremiumView; rows: FeedRow[]; tg?: boolean }) {
  if (!view.any || !rows.some((r) => view.on(r.id ?? `${r.acct}|${r.mkt}`))) return null;
  if (tg) return <TgFeed board={rows[0].mkt === "GOLD" ? "gold" : "crypto"} />;
  return <Feed mkts={[...new Set(rows.map((r) => r.mkt))].sort().join(",")} />;
}

export function PremiumButton({ view, id, tg }: { view: PremiumView; id: string; tg?: boolean }) {
  const on = view.on(id);
  return (
    <button type="button" className={`pvw-btn${on ? " on" : ""}`} aria-expanded={on}
      title={`Its paper trading on the ${tg ? "Telegram signals" : "Premium Strategies"} page, in the row below, to compare with its real-money figures here`}
      onClick={(e) => { e.stopPropagation(); view.flip(id); }}>
      {tg ? (on ? "Hide Telegram View" : "Telegram Signals View") : on ? "Hide Premium View" : "Premium Strategies View"}
    </button>
  );
}

export function PremiumAllButton({ view, tg }: { view: PremiumView; tg?: boolean }) {
  const what = tg ? "Telegram Signals View" : "Premium Strategies View";
  return (
    <div className="pvw-all">
      <button type="button" className={`pvw-btn big${view.all ? " on" : ""}`} aria-pressed={view.all} onClick={view.flipAll}>
        {view.all ? `Hide ${what} for all` : `${what} for all`}
      </button>
      <span>{`Shows under every ${tg ? "channel" : "strategy"} its paper trading row, exactly as on the ${tg ? "Telegram signals" : "Premium Strategies"} page (paper money, in rupees).`}</span>
      <style jsx global>{`
        .pvw-btn { display: block; margin-top: 6px; padding: 3px 10px; border: 1px solid var(--purple); border-radius: 8px; background: var(--purple-dim);
          color: var(--purple); font: inherit; font-size: 11px; font-weight: 700; line-height: 1.5; white-space: nowrap; cursor: pointer; }
        .pvw-btn.big { margin: 0; padding: 6px 14px; font-size: 12.5px; }
        .pvw-btn.on { background: var(--purple); color: var(--panel); }
        .pvw-btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
        .dtk-tbl td .pvw-btn { margin-top: 0; }
        .pvw-all { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; margin: 0 0 10px; font-size: 12.5px; color: var(--text-muted); }
        /* the row under a strategy; repeated class: above the rules of the three tables it can stand in */
        tr.pvw-row.pvw-row.pvw-row.pvw-row > td { padding: 0 0 12px; text-align: left; white-space: normal; max-width: none; min-width: 0; overflow: visible;
          background: var(--purple-dim); border-bottom: 2px solid var(--panel-border); opacity: 1; }
        .pvw { margin: 0 10px; min-height: 60px; font-size: 12.5px; color: var(--text-muted); }
        .dtk-tbl .pvw { overflow-x: auto; }
      `}</style>
    </div>
  );
}

/** The row itself. `under`: the data-fold of the strategy's own row, which a sort keeps it under (SortableTables). */
export function PremiumUnder({ under, acct, mkt, src, tg }: { under: string; acct: string; mkt: string; src?: string; tg?: { on: boolean; lots: number } }) {
  const td = useRef<HTMLTableCellElement>(null);
  // as wide as the table: its columns differ by desk, and some come once their data is here
  useLayoutEffect(() => {
    const n = td.current?.closest("table")?.tHead?.rows[0]?.cells.length;
    if (td.current && n && td.current.colSpan !== n) td.current.colSpan = n;
  });
  return (
    <tr className="pvw-row" data-under={under}>
      <td ref={td} colSpan={3}><div className="pvw" data-lbf-off="">{tg ? <TgRow u={acct} live={tg} /> : <Row acct={acct} mkt={mkt} src={src} />}</div></td>
    </tr>
  );
}
