"use client";

// Every strategy leaderboard's Daily performance (6 Dec 2026, the owner's ask: "i want this view all details, this daily
// performance and the win days, loss days, win/loss % for all the strategies leaderboards and tables ... exactly how it
// is there in the premium strategy leaderboard, also add the table level filters", and the same day "also add the
// strategy level equity curve"). The Premium Strategies leaderboard's four columns (its day boxes, counts and win/loss
// bar), its View all details (DayByDay, which opens with the strategy's own equity curve) and its table filters, for any
// board the Rank column serves:
//
//   GET /api/strategy-rank/{board}/days         every strategy's net P&L, trades and winners per day - the day its Rank
//                                               counts - its open trades now and its largest position; read once a minute
//   GET /api/strategy-rank/{board}/trades?id=   one strategy's trades, newest first (View all details)
//
// A page adds `const sd = useStrategyDays(board, params)` (the board and params its Rank column reads), <DayHeads sd={sd} />
// in its header row, <DayTds sd={sd} id={id} /> in each row, <DayDetailsButton sd={sd} id={id} ... /> under the strategy's
// name, <DayFilterBar sd={sd} ids={ids} /> above the table, and keeps only the rows `sd.pass(id)` lets through. Until the
// route answers, nothing shows and every row passes: the table is as it was.
import { useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";
import { apiFetch } from "../lib/api";
import DayByDay from "../app/premium-strategies/DayByDay";
import type { DbdTrade } from "../app/premium-strategies/dailyPnl";
import { DayStrip, WinLossBar, dayCounts, useRowDays, type StripDay } from "../app/premium-strategies/dailyStrip";
import { dollars, inr } from "../app/premium-strategies/format";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "../app/premium-strategies/EquitySpark";
import type { RankParams } from "./StrategyRank";
import type { RiskRow } from "../app/premium-strategies/rankEngine";
import { lbAttrs, type RowPick } from "./leaderboard/lbRegistry";
import { useRowPick } from "./leaderboard/RowPick";
import type { ExportContext, ExportSource } from "../lib/strategyExport";

/** One strategy's record as the route sends it: [date, net P&L, trades, winning trades] oldest first. */
export type DayRow = { days: [string, number, number, number][]; capital: number | null; open: number; open_pnl: number };
type DaysReply = { board: string; has_open: boolean; strategies: Record<string, DayRow> };

/** The table filters: every row, in a trade now or not (a board that records open trades), in profit or in loss over
 *  its closed trades, or no closed trade yet. */
export type DayFilter = "all" | "open" | "idle" | "up" | "down" | "none";

export type StrategyDays = {
  /** the route answered: the columns, the button and the filters show */
  ready: boolean;
  board: string | null;
  /** the params as a query string, for the trades read */
  query: string;
  /** the same params as an object (the export's source) */
  params: Record<string, string>;
  /** the board records open trades (In a trade now / Not in a trade now) */
  hasOpen: boolean;
  /** its P&L is in dollars */
  usd: boolean;
  money: (n: number) => string;
  /** a strategy's days, oldest first; none when it has no closed trade */
  days: (id: string) => StripDay[];
  row: (id: string) => DayRow | undefined;
  filter: DayFilter;
  setFilter: (f: DayFilter) => void;
  /** whether a row is shown under the chosen filter (always, until the route answers) */
  pass: (id: string) => boolean;
};

const REFRESH_MS = 60000;
const SDY = { "data-sdy": "1" };
const NONE: StripDay[] = [];
const EPS = 1e-9;

/** A board's Daily performance, re-read every minute. `usd`: its P&L is in dollars (gold, crypto). */
export function useStrategyDays(board: string | null, params: RankParams = {}, opts: { usd?: boolean } = {}): StrategyDays {
  const query = Object.entries(params)
    .filter(([, v]) => !!v)
    .map(([k, v]) => `${k}=${encodeURIComponent(String(v))}`)
    .sort()
    .join("&");
  const [data, setData] = useState<DaysReply | null>(null);
  const [filter, setFilter] = useState<DayFilter>("all");
  useEffect(() => {
    setData(null);
    setFilter("all");
    if (!board) return;
    let alive = true;
    const load = () =>
      apiFetch(`/api/strategy-rank/${encodeURIComponent(board)}/days${query ? `?${query}` : ""}`)
        .then((d: DaysReply) => { if (alive && d && d.strategies && typeof d.strategies === "object") setData(d); })
        .catch(() => { /* keep the last good read; never read means no columns */ });
    load();
    const t = setInterval(load, REFRESH_MS);
    return () => { alive = false; clearInterval(t); };
  }, [board, query]);
  const byId = useMemo(() => {
    const m = new Map<string, StripDay[]>();
    for (const [id, r] of Object.entries(data?.strategies ?? {})) {
      m.set(id, (r.days ?? []).map(([date, pnl, trades, wins]) => ({ date, pnl: Number(pnl) || 0, trades, wins })));
    }
    return m;
  }, [data]);
  const usd = !!opts.usd;
  const qp = useMemo(() => Object.fromEntries(query.split("&").filter(Boolean).map((kv) => {
    const i = kv.indexOf("=");
    return [kv.slice(0, i), decodeURIComponent(kv.slice(i + 1))];
  })) as Record<string, string>, [query]);
  return useMemo(() => {
    const ready = !!data;
    const row = (id: string) => data?.strategies[id];
    const days = (id: string) => byId.get(id) ?? NONE;
    const net = (id: string) => days(id).reduce((s, d) => s + d.pnl, 0);
    const pass = (id: string) => {
      if (!ready) return true;
      switch (filter) {
        case "open": return (row(id)?.open ?? 0) > 0;
        case "idle": return !((row(id)?.open ?? 0) > 0);
        case "up": return net(id) > EPS;
        case "down": return net(id) < -EPS;
        case "none": return days(id).length === 0;
        default: return true;
      }
    };
    return { ready, board, query, params: qp, hasOpen: !!data?.has_open, usd, money: usd ? (n: number) => dollars(n) : inr, days, row,
      filter, setFilter, pass };
  }, [data, byId, filter, board, query, qp, usd]);
}

/** The board as the Strategy Data Export reads it. */
export function exportSource(sd: StrategyDays): ExportSource {
  return { kind: "rank", board: sd.board ?? "", params: sd.params, currency: sd.usd ? "USD" : "INR" };
}

/** The page's name for an export: its title. */
function pageTitle(): string {
  if (typeof document === "undefined") return "Strategies";
  return (document.querySelector("main h1")?.textContent?.trim() || document.title || "Strategies").slice(0, 80);
}

// the Premium leaderboard's own column titles
const STRIP_TITLE = "One box per day this strategy closed a trade: the number is the day of the month, boxes read oldest to latest "
  + "(left to right, then the next row) under each month, the latest day is outlined; the latest 12 show, +N more days shows the "
  + "rest; green in profit, red in loss, grey flat";

/** Many pages style their tables with styled-jsx's scoped CSS (`th { ... }` in the page's <style jsx>), which reaches only
 *  the elements the page renders itself - they carry its `jsx-<hash>` class. These cells are rendered here, so they
 *  take that class from another cell of their row: the page's own rules (padding, borders, header case, hover) then apply
 *  to them exactly as to its other cells. `ref` goes on the first of them; a page styled globally has no such class
 *  and nothing changes. Since 13 Dec 2026 there are six: Monthly performance and Equity curve follow Daily performance. */
function usePageCellScope<T extends HTMLTableCellElement>(given?: RefObject<T | null>) {
  const own = useRef<T>(null);
  const ref = given ?? own;
  useLayoutEffect(() => {
    const first = ref.current;
    const row = first?.parentElement;
    if (!first || !row) return;
    const donor = Array.from(row.children).find((c) => !(c as HTMLElement).dataset.sdy
      && Array.from(c.classList).some((k) => k.startsWith("jsx-")));
    if (!donor) return;
    const scoped = Array.from(donor.classList).filter((k) => k.startsWith("jsx-"));
    let c: Element | null = first;
    for (let i = 0; i < 6 && c && (c as HTMLElement).dataset.sdy; i += 1, c = c.nextElementSibling) {
      for (const k of scoped) c.classList.add(k);
    }
  });
  return ref;
}

/** The column heads: Daily performance, Monthly performance, Equity curve (13 Dec 2026), Win days, Loss days, Win/Loss %. */
export function DayHeads({ sd }: { sd: StrategyDays }) {
  const ref = usePageCellScope<HTMLTableCellElement>();
  if (!sd.ready) return null;
  return (<>
    <th ref={ref} data-sdy="1" title={STRIP_TITLE}>Daily performance</th>
    <th data-sdy="1" title={MONTH_HEAD_TITLE}>Monthly performance</th>
    <th data-sdy="1" title={EQ_HEAD_TITLE}>Equity curve</th>
    <th data-sdy="1" title="Days in profit, of the days with a closed trade">Win days</th>
    <th data-sdy="1" title="Days in loss, of the days with a closed trade">Loss days</th>
    <th data-sdy="1" title="Days in profit as a share of the days with a closed trade; the bar shows profit, flat and loss days">Win/Loss %</th>
  </>);
}

/** A row's cells. `capital`: the return basis of a box's daily return (the page's own; else its largest position); the
 *  Monthly performance calendar takes the same. */
export function DayTds(p: { sd: StrategyDays; id: string; capital?: number | null }) {
  return p.sd.ready ? <ReadyDayTds {...p} /> : null;
}

/** Its boxes, calendar and curve are drawn when the row comes near the screen (1 Jan 2027: of 832 rows, some 820 were
 *  drawn for nobody); a sort, the filters and the export have its days at once. */
function ReadyDayTds({ sd, id, capital }: { sd: StrategyDays; id: string; capital?: number | null }) {
  const days = sd.days(id);
  const c = dayCounts(days);
  const cap = capital || sd.row(id)?.capital || undefined;
  const [cell, near] = useRowDays(days, cap);
  usePageCellScope(cell);
  return (<>
    <td ref={cell} data-sdy="1" className="sdy-td" data-lb-days="ready" data-sort={days.length} {...lbAttrs(id, exportSource(sd), { capital: capital || undefined })}>
      {!days.length ? <span className="dst-count">no closed trade yet</span>
        : near ? <DayStrip days={days} max={12} capital={cap} money={sd.money} near /> : <span className="dst-count">…</span>}
    </td>
    <MonthEquityTds id={id} label={id} days={days} capital={cap} money={sd.money} near={near} cellProps={SDY} />
    <td data-sdy="1" className="dst-num sdy-up">{c.n ? c.up : "—"}</td>
    <td data-sdy="1" className="dst-num sdy-down">{c.n ? c.down : "—"}</td>
    <td data-sdy="1" className="sdy-wl">{c.n ? <WinLossBar days={days} /> : "—"}</td>
    <style jsx global>{`
      .sdy-td { min-width: 150px; text-align: left !important; }
      .sdy-up { color: var(--gain) !important; }
      .sdy-down { color: var(--loss) !important; }
      .sdy-wl { text-align: left !important; }
      .sdy-wl .dst-pct.ps-pos { color: var(--gain); }
      .sdy-wl .dst-pct.ps-neg { color: var(--loss); }
    `}</style>
  </>);
}

/** "View all details" under a strategy's name: its day-by-day record over the page - the equity curve, the day boxes,
 *  the calendar, the figures and every trade (DayByDay). `capital` is the page's own per-strategy capital when it has
 *  one, with `basis` saying what it is; else the strategy's largest position. */
export function DayDetailsButton({ sd, id, name, market, capital, basis, source, className, risk }: {
  sd: StrategyDays; id: string; name?: string; market?: string; capital?: number | null; basis?: string; source?: string;
  className?: string;
  /** its place on a risk-ranked board (Premium's rankEngine), shown as View all details' "Strategy ranking" section;
   *  only NIFTY 50 Option Scalping's tables pass it (14 Dec 2026) - without it the panel is as before */
  risk?: { row: RiskRow; n: number };
}) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const given = !!capital && capital > 0;
  const cap = given ? Number(capital) : sd.row(id)?.capital ?? 0;
  const why = given ? basis ?? "the capital this strategy trades with"
    : cap ? "the most capital one of its trades put to work (its largest position)"
      : "no position size is recorded for it, so no return is shown";
  const { board, query, usd } = sd;
  const src = useMemo(() => exportSource(sd), [sd]);
  // one object while it is open: the panel reads the trades again only when the strategy or its basis changes
  const target = useMemo(() => ({
    id, name: name ?? "", capital: cap, market, ...(risk ? { risk } : {}),
    exportCtx: board ? {
      source: src, module: pageTitle(), strategies: [{ id, name, capital: given ? cap : null, market }], only: { id, name },
    } as ExportContext : undefined,
    own: {
      load: async (): Promise<DbdTrade[]> => {
        const q = `id=${encodeURIComponent(id)}${query ? `&${query}` : ""}`;
        const r = await apiFetch(`/api/strategy-rank/${encodeURIComponent(board ?? "")}/trades?${q}`);
        return (r?.trades ?? []) as DbdTrade[];
      },
      usd, basis: why,
      source: source ?? "Calculated from this board's own records of the strategy's trades, the same ones its Rank and Daily "
        + "performance count.",
    },
  }), [id, name, cap, market, board, query, usd, why, source, src, given, risk]);
  // its tick box and the combined view (26 Dec 2026): the same trades, days and capital as this panel's
  const mark = useRef<HTMLSpanElement>(null);
  const load = target.own.load;
  const pick = useMemo<RowPick>(() => ({ board: `rank|${board}|${query}`, id, name, market, capital: cap || null,
    capKind: given ? "account" : "position", usd, days: sd.days(id), load }), [board, query, id, name, market, cap, given, usd, sd, load]);
  useRowPick(mark, sd.ready && board ? pick : null);
  if (!sd.ready) return null;
  return (<>
    {/* its own line under the strategy's name, wherever the page puts it */}
    <span className="sdy-open-row" ref={mark} data-lb-pick="" {...(name ? { "data-lb-name": name } : {})} {...(given ? { "data-lb-cap": String(cap) } : {})}
      {...(market ? { "data-lb-mkt": market } : {})}>
      <button type="button" className={`sdy-open${className ? ` ${className}` : ""}`}
        title="Day-by-day P&L, equity curve, win rates, drawdown and projection"
        onClick={(e) => { e.stopPropagation(); setOpen(true); }}>
        View all details
      </button>
    </span>
    {open && typeof document !== "undefined" && createPortal(
      // a portal still passes React events up the tree: keep a click in the panel from reaching the row under it
      <div onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()}>
        <DayByDay onClose={close} target={target} />
      </div>,
      document.body,
    )}
    <style jsx global>{`
      .sdy-open-row { display: block; }
      .sdy-open { display: inline-block; margin-top: 5px; padding: 3px 10px; border-radius: 8px; font-size: 11px; font-weight: 700;
        background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); cursor: pointer;
        white-space: nowrap; }
      .sdy-open:hover { border-color: var(--panel-border-hover); color: var(--text); }
    `}</style>
  </>);
}

/** The table filters above a table, with their counts over the table's own rows (`ids`). `extra`: more of the page's
 *  own beside them. */
export function DayFilterBar({ sd, ids, extra }: { sd: StrategyDays; ids: string[]; extra?: ReactNode }) {
  if (!sd.ready) return null;
  const n = { open: 0, up: 0, down: 0, none: 0 };
  for (const id of ids) {
    if ((sd.row(id)?.open ?? 0) > 0) n.open += 1;
    const ds = sd.days(id);
    if (!ds.length) { n.none += 1; continue; }
    const net = ds.reduce((s, d) => s + d.pnl, 0);
    if (net > EPS) n.up += 1; else if (net < -EPS) n.down += 1;
  }
  const chips: [DayFilter, string][] = [["all", `All · ${ids.length}`]];
  if (sd.hasOpen) chips.push(["open", `In a trade now · ${n.open}`], ["idle", `Not in a trade now · ${ids.length - n.open}`]);
  chips.push(["up", `In profit · ${n.up}`], ["down", `In loss · ${n.down}`]);
  if (n.none || sd.filter === "none") chips.push(["none", `No closed trade yet · ${n.none}`]);
  return (
    <div className="sdy-chips" role="group" aria-label="Filter the table">
      {chips.map(([k, label]) => (
        <button key={k} type="button" className={`sdy-chip${sd.filter === k ? " on" : ""}`} aria-pressed={sd.filter === k}
          title={k === "up" || k === "down" ? "By the net P&L of its closed trades" : undefined}
          onClick={() => sd.setFilter(k)}>
          {label}
        </button>
      ))}
      {extra}
      <style jsx global>{`
        .sdy-chips { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 0 0 12px; }
        .sdy-chip { background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); padding: 6px 12px;
          border-radius: 8px; font-size: 12px; font-weight: 700; cursor: pointer; }
        .sdy-chip.on { color: var(--purple); border-color: var(--purple); background: var(--purple-dim); }
      `}</style>
    </div>
  );
}
