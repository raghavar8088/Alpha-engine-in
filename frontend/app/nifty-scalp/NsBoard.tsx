"use client";

// NIFTY 50 Option Scalping's strategy tables in the Premium Strategies leaderboard's layout (14 Dec 2026, the owner's ask:
// "add the premium strategy module strategies leaderboard features in this module, strategy tables"): the "Live or in a
// trade" / "Not trading now" chips with the states line, the risk-adjusted Rank (Premium's rankEngine) with its note and
// How the rank works, the Market and Status columns (pill, reason, trading days, win rate), the day columns right after
// Trades (Daily performance, Monthly performance, Equity curve, Win days, Loss days, Win/Loss %) and again at the end,
// Capital, Total return, Trading days, Avg daily return and Avg daily profit, and View all details with the Strategy
// ranking. Frontend only: every figure comes from what this module already reads - a board's days (StrategyDays), the
// Rank route's profit factor, an account's own positions. A table keeps its own columns beside these (`cols`).
import { Fragment, useCallback, useEffect, useMemo, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import DayByDay, { type DbdTarget } from "../premium-strategies/DayByDay";
import type { DbdTrade } from "../premium-strategies/dailyPnl";
import { DayStrip, WinLossBar, dayCounts, useRowDays, type StripDay } from "../premium-strategies/dailyStrip";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "../premium-strategies/EquitySpark";
import { inr, pct, rupees, tone } from "../premium-strategies/format";
import PsBoardStyles from "../premium-strategies/PsBoardStyles";
import { RiskRankNote, RiskRankTd, RiskRankTh, sortByRisk } from "../premium-strategies/RiskRank";
import { QUAL, rankBoard, type RiskBoard, type RiskInput, type RiskRow } from "../premium-strategies/rankEngine";
import { dailyFigures, sessionDates } from "../premium-strategies/tradingDays";
import { AVG_RET_TITLE, AVG_RS_TITLE, TRADED_TITLE } from "../premium-strategies/tradedDays";
import { DayDetailsButton, exportSource, type StrategyDays } from "../../components/StrategyDays";
import { lbAttrs } from "../../components/leaderboard/lbRegistry";
import LongBody from "../../components/leaderboard/LongBody";
import { ScrollBox } from "../../components/TopScrollbar";
import { apiFetch, type StrategyRankBoard } from "../../lib/api";
import type { Top10Position, Top10Summary } from "../../lib/top10Books";
import { RowPickMark } from "../../components/leaderboard/RowPick";

/** The market every strategy here trades, as the Market column and the NSE calendar (tradingDays.calendarOf) read it. */
export const NS_MARKET = "NIFTY 50 options";

/** One row of a table: a strategy on a board, or a paper account. */
export type NsRow = {
  id: string;                    // its key on the table (a strategy id, or an account's book)
  tag: string;                   // the bold label before the name (the id, or the account's place)
  name: string;
  sub?: string;                  // the line under the name
  tf?: string;                   // its candle, for the status line
  capital: number;               // the money its returns are on
  start: string | null;          // when it started trading here: the rank's sessions count from it
  closed: number;
  wins: number;
  pf: number | null;             // profit factor of its closed trades (Infinity: no losing trade; null: not known)
  realised: number;              // the realised P&L the desk reports for it, after costs
  unrealised: number;
  open: number;                  // open positions now
  days: StripDay[] | null;       // its closed trades by day, oldest first; null while they are read
  enabled: boolean;              // the desk / account takes new trades
  equity?: number | null;        // an account's own equity (the rank's equity check)
  sd?: StrategyDays;             // its board's days: View all details reads its trades there, the export its row
  load?: () => Promise<DbdTrade[]>;   // else its own trades, for View all details
  basis?: string;                // what `capital` is, in View all details
  onPick?: () => void;           // a click on the name opens it in full below the table
  picked?: boolean;
};

/** A table's own column, kept beside the Premium ones: `front` after Status, `mid` after P&L, `end` before Open. */
export type NsCol = { key: string; at: "front" | "mid" | "end"; th: ReactNode; td: (r: NsRow) => ReactNode };

/** Who takes the trades, for the status line: the desk (its last cycle, for a stale feed) or an account. */
export type NsDesk = { enabled: boolean; lastRun?: string | null; what: string };

type St = "in trade" | "live" | "cutoff" | "closed" | "off" | "stale";
const STATE: Record<St, { label: string; cls: string; rank: number }> = {
  "in trade": { label: "In a trade", cls: "trade", rank: 0 },
  live: { label: "Live", cls: "live", rank: 1 },
  cutoff: { label: "Entries closed", cls: "idle", rank: 2 },
  closed: { label: "Market closed", cls: "idle", rank: 3 },
  off: { label: "Off", cls: "idle", rank: 4 },
  stale: { label: "Stale data", cls: "bad", rank: 5 },
};
const ACTIVE: St[] = ["in trade", "live"];
const MIN = 60_000;
const DAY = 86_400_000;
const IST = 330 * MIN;
const STALE_MIN = 15;
const SDY = { "data-sdy": "1" };

type Phase = { phase: "pre" | "open" | "cutoff" | "closed"; next: string | null };

/** Where the NSE session stands now: before 09:15, open (entries until 15:05), past the entry cutoff, or closed. */
function nsePhase(now: number): Phase {
  const today = new Date(now + IST).toISOString().slice(0, 10);
  const mins = Math.floor(((now + IST) % DAY) / MIN);
  // the first session whose close is still ahead (today's, if it has not closed), on the NSE calendar
  const next = sessionDates([{ start: new Date(now).toISOString(), market: NS_MARKET }], now + 12 * DAY)[0] ?? null;
  if (next === today) return { phase: mins < 555 ? "pre" : mins < 905 ? "open" : "cutoff", next };
  return { phase: "closed", next };
}

const dateWords = (iso: string) =>
  new Date(`${iso}T00:00:00Z`).toLocaleDateString("en-IN", { weekday: "short", day: "numeric", month: "short", timeZone: "UTC" });
const upper = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function stateOf(r: NsRow, desk: NsDesk, ph: Phase, stale: number | null): { st: St; why: string } {
  if (r.open > 0) {
    return { st: "in trade", why: `${r.open} open position${r.open === 1 ? "" : "s"}, ${inr(r.unrealised)} at the last price`
      + (r.enabled ? "." : `; ${desk.what} is switched off, so it takes no new trade.`) };
  }
  if (!r.enabled) return { st: "off", why: `${upper(desk.what)} is switched off: no new trade until it is switched on.` };
  const bar = r.tf ? `each closed ${r.tf} bar` : "each closed bar";
  switch (ph.phase) {
    case "open":
      if (stale != null) return { st: "stale", why: `The desk last ran ${stale} min ago: no new bar has been read since.` };
      return { st: "live", why: `Market open: reading ${bar} for its signal; new entries until 15:05 IST.` };
    case "cutoff":
      return { st: "cutoff", why: "No new entries after 15:05 IST; the NSE session ends at 15:30 IST." };
    case "pre":
      return { st: "closed", why: "NSE opens today at 09:15 IST." };
    default:
      return { st: "closed", why: ph.next ? `NSE is closed; the next session is ${dateWords(ph.next)} from 09:15 IST.` : "NSE is closed." };
  }
}

function useNow(ms = 30_000) {
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), ms);
    return () => clearInterval(t);
  }, [ms]);
  return now;
}

/** The profit factor of a strategy from a board's Rank route (null where it has none; Infinity with no losing trade). */
export function pfOf(ranks: StrategyRankBoard | null, id: string): number | null {
  const i = ranks?.factors.findIndex((f) => f.key === "profit_factor") ?? -1;
  const e = ranks?.ranks[id];
  if (!e || i < 0) return null;
  const v = e.values[i];
  if (v == null) return e.pct[i] === 100 ? Infinity : null;
  return v;
}

/** A strategy key's candle: ns_10m_40 -> 10m. */
export const tfOfKey = (key: string): string | null => key.match(/^ns_(\d+[mhd])_/)?.[1] ?? null;

/** An account's short label from its book: rank1_5_2L -> "1-5 · 2L", pb3_10L -> "PB3 · 10L", each7_2L -> "#7". */
export function tagOf(book: string): string {
  let m = book.match(/^rank(\d+)_(\d+)_(\w+)$/);
  if (m) return `${m[1]}-${m[2]} · ${m[3]}`;
  m = book.match(/^pb(\d+)_(\w+)$/);
  if (m) return `PB${m[1]} · ${m[2]}`;
  m = book.match(/^(?:each|ready)(\d+)_/);
  if (m) return `#${m[1]}`;
  return book;
}

/** The trade counts of a set of accounts as one number: it moves when any of them opens or closes a trade. */
export const versionOf = (xs: Top10Summary[]) => xs.reduce((a, s) => a + s.closed_positions * 1000 + s.open_positions, 0);

/** The first day any of these strategies closed a trade: when a board that started them together began. */
export function firstDay(sd: StrategyDays, ids: string[]): string | null {
  let first: string | null = null;
  for (const id of ids) {
    const d = sd.days(id)[0]?.date;
    if (d && (!first || d < first)) first = d;
  }
  return first;
}

// -- the paper accounts' own trades -----------------------------------------------------------------------------------

type Pos = Top10Position & { closed_on?: string | null };
const istDate = (iso: string | null | undefined) => (iso ? new Date(Date.parse(iso) + IST).toISOString().slice(0, 10) : "");
const secs = (iso: string | null | undefined) => (iso ? Date.parse(iso) / 1000 : null);

async function readBook(desk: string, book: string): Promise<Pos[]> {
  const r = await apiFetch(`/api/top10-books/${encodeURIComponent(desk)}/positions?book=${encodeURIComponent(book)}&status=ALL&limit=1000`);
  return (r?.positions ?? []) as Pos[];
}

/** A position as View all details lists it: a closed one on the IST day it closed, an open one at its last price. */
function toDbd(p: Pos): DbdTrade {
  const open = p.status === "OPEN";
  return {
    id: p.position_id, open, date: open ? "" : p.closed_on || istDate(p.closed_at),
    pnl: open ? p.unrealized_pnl ?? 0 : p.realized_pnl ?? 0, sym: p.label || p.symbol, side: p.side === "SELL" ? -1 : 1,
    qty: p.units, entry: p.entry_px, exit: open ? null : p.exit_px, last: p.ltp, entry_t: secs(p.opened_at),
    exit_t: open ? null : secs(p.closed_at), reason: p.exit_reason,
  };
}

/** Every account's positions, read four at a time (the API is one small box): again when `version` moves (the accounts'
 *  trade counts, so a new trade shows with its summary) and every five minutes. */
export function useBookTrades(desk: string, books: string[], version = 0) {
  const [data, setData] = useState<Map<string, Pos[]> | null>(null);
  const [loaded, setLoaded] = useState(0);
  const [failed, setFailed] = useState(0);
  const [tick, setTick] = useState(0);
  const key = books.join("|");
  useEffect(() => {
    const t = setInterval(() => setTick((x) => x + 1), 5 * 60_000);
    return () => clearInterval(t);
  }, []);
  useEffect(() => {
    const list = key ? key.split("|") : [];
    if (!list.length) return;
    let live = true;
    setLoaded(0);
    const out = new Map<string, Pos[]>();
    let bad = 0;
    const queue = [...list];
    const worker = async () => {
      while (queue.length) {
        const b = queue.shift()!;
        try { out.set(b, await readBook(desk, b)); } catch { bad += 1; }
        if (live) setLoaded((x) => x + 1);
      }
    };
    Promise.all([worker(), worker(), worker(), worker()]).then(() => {
      if (live) { setData(out); setFailed(bad); }
    });
    return () => { live = false; };
  }, [desk, key, tick, version]);
  return { data, loaded, failed, total: books.length };
}

/** An account as a row: its days, wins and profit factor from its own closed positions; its money from its summary. */
export function accountRow(desk: string, s: Top10Summary, ps: Pos[] | undefined,
  o: { tag: string; name: string; sub?: string; tf?: string; onPick?: () => void; picked?: boolean }): NsRow {
  let days: StripDay[] | null = null;
  let closed = s.closed_positions, wins = s.wins, pf: number | null = null;
  if (ps) {
    const by = new Map<string, StripDay>();
    let gw = 0, gl = 0;
    closed = 0; wins = 0;
    for (const p of ps) {
      if (p.status !== "CLOSED") continue;
      const v = p.realized_pnl ?? 0;
      closed += 1;
      if (v > 0) { wins += 1; gw += v; } else if (v < 0) gl -= v;
      const date = p.closed_on || istDate(p.closed_at);
      const d = by.get(date) ?? { date, pnl: 0, trades: 0, wins: 0 };
      d.pnl += v; d.trades = (d.trades ?? 0) + 1; d.wins = (d.wins ?? 0) + (v > 0 ? 1 : 0);
      by.set(date, d);
    }
    days = [...by.values()].sort((a, b) => (a.date < b.date ? -1 : 1));
    pf = gl > 0 ? gw / gl : gw > 0 ? Infinity : null;
  }
  return {
    id: s.book, tag: o.tag, name: o.name, sub: o.sub, tf: o.tf, capital: s.desk_capital,
    start: s.copying_since ?? s.picked_at ?? null, closed, wins, pf, realised: s.realized_pnl, unrealised: s.unrealized_pnl,
    open: s.open_positions, days, enabled: s.enabled, equity: s.equity,
    load: async () => (await readBook(desk, s.book)).map(toDbd)
      .sort((a, b) => Number(!!b.open) - Number(!!a.open) || (b.exit_t ?? b.entry_t ?? 0) - (a.exit_t ?? a.entry_t ?? 0)),
    basis: "this account's own paper capital", onPick: o.onPick, picked: o.picked,
  };
}

// -- the table --------------------------------------------------------------------------------------------------------

const DEFAULT_FOOT = (
  <p className="ps-foot">
    The daily series has one value per NSE session since the strategy started on this table (zero on a session with no
    closed trade), and today&apos;s carries its open position at the last price. A day is the day a trade closed. A
    strategy&apos;s profit factor comes from its own closed trades; where a table has only the Rank route&apos;s figure, a
    strategy the route does not rank yet is scored in the middle for it. The {QUAL.sessions}-session rule counts NSE
    sessions from that start, so a strategy or account that started recently stays U, D or F until it has them. Paper:
    the desk&apos;s fills on live Angel One prices, after Angel One&apos;s F&amp;O charges.
  </p>
);

function DayTdsOf({ r, more, first }: { r: NsRow; more: boolean; first: boolean }) {
  const days = r.days;
  const c = dayCounts(days ?? []);
  const lb = first && r.sd ? lbAttrs(r.id, exportSource(r.sd), { capital: r.capital }) : {};
  const [cell, near] = useRowDays(days, r.capital || undefined);
  return (<>
    <td ref={cell} data-sdy="1" className="sdy-td" data-sort={days ? days.length : ""} {...(first ? { "data-lb-days": days ? "ready" : "loading" } : {})} {...lb}>
      {days?.length === 0 ? <span className="dst-count">no closed trade yet</span>
        : days && near ? <DayStrip days={days} max={12} capital={r.capital || undefined} money={inr} near />
          : <span className="dst-count">…</span>}
    </td>
    {more && <MonthEquityTds id={r.id} label={`${r.tag} ${r.name}`} days={days} capital={r.capital || undefined} money={inr}
      state={days ? "ready" : "loading"} near={near} cellProps={SDY} />}
    <td data-sdy="1" className="dst-num sdy-up">{c.n ? c.up : "—"}</td>
    <td data-sdy="1" className="dst-num sdy-down">{c.n ? c.down : "—"}</td>
    <td data-sdy="1" className="sdy-wl">{c.n ? <WinLossBar days={days ?? []} /> : "—"}</td>
  </>);
}

/** View all details for an account (its own trades); a strategy on a board uses the board's DayDetailsButton. */
function OwnDetails({ r, risk }: { r: NsRow; risk?: { row: RiskRow; n: number } }) {
  const [open, setOpen] = useState(false);
  const close = useCallback(() => setOpen(false), []);
  const { tag, name, capital, load, basis } = r;
  const target = useMemo<DbdTarget>(() => ({
    id: tag, name, capital, market: NS_MARKET, ...(risk ? { risk } : {}),
    own: {
      load: load ?? (async () => []), basis,
      source: "Calculated from this account's own paper trades as the book recorded them, after Angel One's F&O charges.",
    },
  }), [tag, name, capital, load, basis, risk]);
  return (<>
    <RowPickMark pick={{ board: "nifty-scalp|accounts", id: r.id, code: tag, name, market: NS_MARKET, capital, days: r.days, load: load ?? (async () => []) }} />
    <span className="sdy-open-row" data-lb-name={name} data-lb-cap={String(capital)} data-lb-mkt={NS_MARKET}>
      <button type="button" className="sdy-open" title="Day-by-day P&L, equity curve, win rates, drawdown, projection and its ranking"
        onClick={(e) => { e.stopPropagation(); setOpen(true); }}>
        View all details
      </button>
    </span>
    {open && typeof document !== "undefined" && createPortal(
      <div onClick={(e) => e.stopPropagation()} onKeyDown={(e) => e.stopPropagation()}>
        <DayByDay onClose={close} target={target} />
      </div>,
      document.body,
    )}
  </>);
}

const dayHeads = (more: boolean) => (<>
  <th data-sdy="1" title="One box per day this strategy closed a trade: the number is the day of the month, boxes read oldest to latest (left to right, then the next row) under each month, the latest day is outlined; the latest 12 show, +N more days shows the rest; green in profit, red in loss, grey flat">Daily performance</th>
  {more && <><th data-sdy="1" title={MONTH_HEAD_TITLE}>Monthly performance</th><th data-sdy="1" title={EQ_HEAD_TITLE}>Equity curve</th></>}
  <th data-sdy="1" title="Days in profit, of the days with a closed trade">Win days</th>
  <th data-sdy="1" title="Days in loss, of the days with a closed trade">Loss days</th>
  <th data-sdy="1" title="Days in profit as a share of the days with a closed trade; the bar shows profit, flat and loss days">Win/Loss %</th>
</>);

/** A strategy table in the Premium Strategies leaderboard's layout. `ready`: every row's days are in, so it can rank;
 *  `loaded` / `total` / `failed`: its reading progress until then. */
export default function NsBoard({ rows, ready, loaded, total, failed = 0, desk, scope, cols = [], foot, empty }: {
  rows: NsRow[]; ready: boolean; loaded: number; total: number; failed?: number; desk: NsDesk; scope: string;
  cols?: NsCol[]; foot?: ReactNode; empty?: ReactNode;
}) {
  const now = useNow();
  const ph = useMemo(() => nsePhase(now), [now]);
  const lastRun = desk.lastRun ? Date.parse(desk.lastRun) : NaN;
  const staleMin = ph.phase === "open" && Number.isFinite(lastRun) && now - lastRun > STALE_MIN * MIN
    ? Math.round((now - lastRun) / MIN) : null;
  const [filter, setFilter] = useState<"all" | "active" | "idle">("all");

  const board: RiskBoard | null = useMemo(() => {
    if (!ready || !rows.length) return null;
    const inputs = rows.map((r): RiskInput => {
      const days = r.days ?? [];
      const booked = days.reduce((s, d) => s + d.pnl, 0);
      return {
        id: r.id, capital: r.capital > 0 ? r.capital : 1, net: r.realised + r.unrealised, realised: r.realised,
        unrealised: r.unrealised, closed: r.closed, wins: r.wins, pf: r.pf,
        days: days.map((d) => ({ date: d.date, pnl: d.pnl })), sessions: sessionDates([{ start: r.start, market: NS_MARKET }]),
        overLimit: 0,
        // its closed trades, day by day, add up to the realised P&L the desk reports for it
        reconciled: r.days ? Math.abs(booked - r.realised) <= 1 : null,
        equityOk: r.equity == null ? null : Math.abs(r.equity - (r.capital + r.realised + r.unrealised)) <= 1,
        feedStale: staleMin != null,
      };
    });
    return rankBoard(inputs);
  }, [rows, ready, staleMin]);

  const states = useMemo(() => new Map(rows.map((r) => [r.id, stateOf(r, desk, ph, staleMin)])),
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [rows, desk.enabled, desk.what, ph, staleMin]);
  const isActive = (r: NsRow) => ACTIVE.includes(states.get(r.id)?.st ?? "closed");
  const active = rows.filter(isActive).length;
  const stateLine = useMemo(() => {
    const n = new Map<St, number>();
    for (const v of states.values()) n.set(v.st, (n.get(v.st) ?? 0) + 1);
    return [...n].sort((a, b) => STATE[a[0]].rank - STATE[b[0]].rank).map(([s, k]) => `${k} ${STATE[s].label.toLowerCase()}`).join(" · ");
  }, [states]);
  const shown = sortByRisk(rows.filter((r) => filter === "all" || (filter === "active" ? isActive(r) : !isActive(r))), board, (r) => r.id);
  const heads = (at: NsCol["at"]) => cols.filter((c) => c.at === at).map((c) => <Fragment key={c.key}>{c.th}</Fragment>);
  const cells = (at: NsCol["at"], r: NsRow) => cols.filter((c) => c.at === at).map((c) => <Fragment key={c.key}>{c.td(r)}</Fragment>);

  return (
    <div className="ns-board">
      <PsBoardStyles />
      <div className="ps-chips">
        {(["all", "active", "idle"] as const).map((k) => (
          <button key={k} type="button" className={`ps-chip${filter === k ? " on" : ""}`} onClick={() => setFilter(k)}>
            {k === "all" ? `All · ${rows.length}` : k === "active" ? `Live or in a trade · ${active}` : `Not trading now · ${rows.length - active}`}
          </button>
        ))}
        <span className="sg-states">{stateLine}</span>
      </div>
      {!rows.length ? (empty ?? <p className="ps-foot">Nothing to show yet.</p>) : (<>
        <RiskRankNote board={board} loaded={loaded} total={total} failed={failed} scope={scope}
          ids={filter === "all" ? undefined : shown.map((r) => r.id)} foot={foot ?? DEFAULT_FOOT} />
        <ScrollBox className="ps-scroll">
          <table className="ps-table sg-table ns-table">
            <thead>
              <tr>
                <RiskRankTh /><th>Strategy</th><th>Market</th><th>Status</th>{heads("front")}<th title="Closed and open trades">Trades</th>
                {dayHeads(true)}
                <th>Win rate</th><th title="Net P&L after all costs, closed and open">P&amp;L</th>{heads("mid")}
                <th title="The money its returns are on">Capital</th>
                <th title="Net P&L after all costs, closed and open, as a share of the capital">Total return</th>
                <th title={TRADED_TITLE}>Trading days</th>
                <th title={AVG_RET_TITLE}>Avg daily return</th>
                <th title={AVG_RS_TITLE}>Avg daily profit</th>
                {dayHeads(false)}{heads("end")}<th>Open</th>
              </tr>
            </thead>
            <LongBody rows={shown} of={filter}>
              {(r) => {
                const s = states.get(r.id) ?? { st: "closed" as St, why: "" };
                const net = r.realised + r.unrealised;
                // the days on which it closed a trade, one for each of its boxes (28 Dec 2026); null while they are read
                const tdays = r.days ? r.days.length : r.closed <= 1 ? r.closed : null;
                const f = dailyFigures(net, r.capital || null, tdays);
                const winPct = r.closed ? `${((100 * r.wins) / r.closed).toFixed(1)}%` : "—";
                const rk = board?.rows[r.id];
                const risk = rk ? { row: rk, n: board!.n } : undefined;
                return (
                  <tr key={r.id} className={`pd-row sg-still${r.picked ? " on" : ""}`}>
                    <RiskRankTd board={board} id={r.id} />
                    <td>
                      {r.onPick ? (
                        <button type="button" className="pd-name" aria-expanded={!!r.picked} onClick={r.onPick}
                          title="Open this account in full below">
                          <span className="pd-id">{r.tag}</span> {r.name}
                        </button>
                      ) : (
                        <span className="pd-name sg-still"><span className="pd-id">{r.tag}</span> {r.name}</span>
                      )}
                      {r.sub && <div className="pd-sub">{r.sub}</div>}
                      {r.sd ? (
                        <DayDetailsButton sd={r.sd} id={r.id} name={r.name} market={NS_MARKET} capital={r.capital}
                          basis={r.basis} risk={risk} />
                      ) : r.load ? <OwnDetails r={r} risk={risk} /> : null}
                    </td>
                    <td className="pd-mkts">{NS_MARKET}{r.tf ? <div className="pd-sub">{r.tf} candles · bought</div> : <div className="pd-sub">bought</div>}</td>
                    <td className="sg-status">
                      <span className={`sg-pill ${STATE[s.st].cls}`}>{STATE[s.st].label}</span>
                      <div className="sg-why">{s.why}</div>
                      <div className="sg-facts">
                        <span title={`${TRADED_TITLE} (the Trading days column)`}>Trading days <b>{tdays ?? "…"}</b></span>
                        <span title="Winning trades as a share of its closed trades (the Win rate column)">Win rate <b>{winPct}</b></span>
                      </div>
                    </td>
                    {cells("front", r)}
                    <td>{r.closed + r.open}</td>
                    <DayTdsOf r={r} more first />
                    <td>{winPct}</td>
                    <td className={tone(net)}>{r.closed || r.open ? inr(net) : "—"}</td>
                    {cells("mid", r)}
                    <td>{r.capital ? rupees(r.capital) : "N/A"}</td>
                    <td className={tone(f.ret)}>{f.ret == null ? "N/A" : pct(f.ret, 3)}</td>
                    <td>{tdays ?? "…"}</td>
                    <td className={tone(f.avgPct)}>{tdays == null ? "…" : f.avgPct == null ? "N/A" : pct(f.avgPct, 3)}</td>
                    <td className={tone(f.avgRs)}>{tdays == null ? "…" : f.avgRs == null ? "N/A" : inr(f.avgRs)}</td>
                    <DayTdsOf r={r} more={false} first={false} />
                    {cells("end", r)}
                    <td>{r.open || "—"}</td>
                  </tr>
                );
              }}
            </LongBody>
          </table>
        </ScrollBox>
      </>)}
      <style jsx global>{`
        .ns-board .ps-chips { align-items: center; }
        .ns-board .sg-states { align-self: center; font-size: 12px; color: var(--text-faint); }
        .ns-table td { vertical-align: top; }
        .ns-table th:nth-child(2), .ns-table th:nth-child(3), .ns-table th:nth-child(4) { text-align: left; }
        .ns-table td:nth-child(2) { min-width: 250px; white-space: normal; text-align: left; }
        .ns-board .sg-pill { display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 800; white-space: nowrap; }
        .ns-board .sg-pill.live { background: var(--gain-dim); color: var(--gain); }
        .ns-board .sg-pill.trade { background: var(--purple-dim); color: var(--purple); }
        .ns-board .sg-pill.idle { background: var(--panel); color: var(--text-muted); border: 1px solid var(--panel-border); }
        .ns-board .sg-pill.bad { background: var(--loss-dim); color: var(--loss); }
        .ns-board .sg-status { text-align: left !important; white-space: normal !important; min-width: 240px; max-width: 420px; }
        .ns-board .sg-why { margin-top: 4px; font-size: 11.5px; line-height: 1.45; color: var(--text-muted); }
        .ns-board .sg-facts { display: flex; flex-wrap: wrap; gap: 4px 16px; margin-top: 6px; font-size: 12px; line-height: 1.45;
          color: var(--text-muted); font-variant-numeric: tabular-nums; }
        .ns-board .sg-facts b { color: var(--text); font-weight: 800; }
        .ns-board .pd-row.sg-still, .ns-board .pd-name.sg-still { cursor: auto; }
        .ns-board .pd-name.sg-still { display: inline-block; }
        .ns-board .pd-name.sg-still:hover { color: var(--text); }
        .ns-board .pd-row.on td { background: var(--brand-dim); }
        .ns-board .sdy-td { min-width: 150px; text-align: left !important; }
        .ns-board .sdy-up { color: var(--gain) !important; }
        .ns-board .sdy-down { color: var(--loss) !important; }
        .ns-board .sdy-wl { text-align: left !important; }
        .ns-board .sdy-wl .dst-pct.ps-pos { color: var(--gain); }
        .ns-board .sdy-wl .dst-pct.ps-neg { color: var(--loss); }
        .ns-board .sdy-open-row { display: block; }
        .ns-board .sdy-open { display: inline-block; margin-top: 5px; padding: 3px 10px; border-radius: 8px; font-size: 11px; font-weight: 700;
          background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); cursor: pointer; white-space: nowrap; }
        .ns-board .sdy-open:hover { border-color: var(--panel-border-hover); color: var(--text); }
        @media (max-width: 640px) { .ns-board .sg-status { min-width: 200px; } }
      `}</style>
    </div>
  );
}
