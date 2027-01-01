"use client";

// Strategy leaderboard filters and Export (7 Dec 2026, the owner's two specs: "Upgrade the existing common Strategy
// Leaderboard table across all modules by adding a simple, compact and reusable filtering system ... Implement this once
// in the common reusable leaderboard component so that all applicable modules automatically receive these filtering
// features" and the Strategy Data Export's "Export" button at the top-right of every leaderboard).
//
// There is no single leaderboard component here: some thirty pages each render their own table, and what they share is
// the Daily performance column (StrategyDays.tsx's DayTds, Premium's DayCells, the Delta and Live Trading desks' own).
// So, like SortableTables, this mounts once in the root layout and upgrades every table that has that column, in place:
//
//   * a bar above the table: Search, Performance, Date range, Win rate, Winning days %, Return %, Top rank, More filters
//     (Avg daily return %, Trading days, Total trades, Profit factor, saved filter sets), Reset and Export;
//   * Winning streak (10 Dec 2026, the owner's ask: first on the Premium Strategies page, then the same evening on every
//     module's leaderboard): 1 to 10 days, the strategies whose latest N day boxes in Daily performance are all green;
//   * a filter button on every column head (Excel-style: >, <, >=, <=, =, between, has a value, no value; text: contains);
//   * the active filters as removable chips with Clear all, and "Showing X of Y";
//   * the last filters remembered per page and table, named filter sets saved per page.
//
// Display only. A filtered-out row is hidden (an attribute and one CSS rule); nothing in the page's own state, its
// order, its ranking, its own filters (In profit, Proven / Promising ...) or any trade changes. The page's own filters
// decide which rows exist, these decide which of those show: both apply.
//
// The figures: with All time, a filter reads the table's own column when the table has one (what you see is what is
// filtered) and the row's day-by-day record otherwise; with a date range, every figure is recalculated from the row's
// day-by-day record over those days (net P&L of closed trades, trades, winning trades, days). Win rate is the trade win
// rate (winning trades / trades); Winning days % is days in profit / days with a closed trade - never mixed. Paper and
// real money stay apart: each table is one or the other, and the export reads the table's own source.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import type { StripDay } from "../../app/premium-strategies/dailyStrip";
import { exportCapabilities, openExport, type ExportContext, type ExportSource, type RangeKey } from "../../lib/strategyExport";
import { needDays, rowDaysOf } from "./lbRegistry";
import { needRows, rowsMissing, rowsTotal, whenDrawn } from "./lbRows";
import { DownloadIcon } from "./ExportPanel";
import { TickTogether, TogetherBar, canTick } from "./Together";

const EPS = 1e-9;

// ── the table ───────────────────────────────────────────────────────────────────────────────────────────────────────

/** A head's text without the sort mark and this file's own filter button. */
function headLabel(th: HTMLTableCellElement): string {
  let s = "";
  th.childNodes.forEach((n) => {
    if (n.nodeType === Node.TEXT_NODE) s += n.textContent ?? "";
    else if (n instanceof HTMLElement && !n.hasAttribute("data-sort-mark") && !n.hasAttribute("data-lbf-btn")) s += n.textContent ?? "";
  });
  return s.replace(/[\s ]+/g, " ").trim();
}
const norm = (s: string) => s.toLowerCase().replace(/[‐‑]/g, "-").replace(/\s+/g, " ").trim();

type ColInfo = { pos: number; label: string; key: string; th: HTMLTableCellElement };

/** The columns as the bottom head row names them, by grid position (spans counted). */
function headerColumns(t: HTMLTableElement): ColInfo[] {
  const rows = t.tHead ? Array.from(t.tHead.rows) : [];
  const grid: (HTMLTableCellElement | undefined)[][] = [];
  rows.forEach((r, ri) => {
    grid[ri] = grid[ri] ?? [];
    let c = 0;
    for (const th of Array.from(r.cells)) {
      while (grid[ri][c]) c += 1;
      const rs = Math.max(1, th.rowSpan || 1), cs = Math.max(1, th.colSpan || 1);
      for (let dr = 0; dr < rs && ri + dr < rows.length; dr += 1) {
        grid[ri + dr] = grid[ri + dr] ?? [];
        for (let dc = 0; dc < cs; dc += 1) grid[ri + dr][c + dc] = th;
      }
      c += cs;
    }
  });
  const last = grid[grid.length - 1] ?? [];
  const out: ColInfo[] = [];
  last.forEach((th, pos) => {
    if (!th || (th.colSpan || 1) > 1) return;
    const label = headLabel(th);
    out.push({ pos, label, key: norm(label), th });
  });
  return out;
}

function cellAt(tr: HTMLTableRowElement, pos: number): HTMLTableCellElement | null {
  let c = 0;
  for (const td of Array.from(tr.cells)) {
    const span = Math.max(1, td.colSpan || 1);
    if (pos >= c && pos < c + span) return span === 1 ? td : null;
    c += span;
  }
  return null;
}

/** A cell's text without its buttons (View all details, the download button) and hidden parts. */
function cellText(td: Element | null): string {
  if (!td) return "";
  let s = "";
  const walk = (n: Node) => {
    if (n.nodeType === Node.TEXT_NODE) { s += n.textContent ?? ""; return; }
    if (!(n instanceof HTMLElement)) return;
    // data-delta-add: a row's "+ Add to Delta Live" control (DeltaAddPick.tsx), not part of the strategy's name
    if (n.hidden || n.hasAttribute("data-lbf-dl") || n.hasAttribute("data-lbf-btn") || n.hasAttribute("data-delta-add")
      || n.tagName === "STYLE" || n.tagName === "svg") return;
    if (n.tagName === "BUTTON" && /^view all details$/i.test(n.textContent?.trim() ?? "")) return;
    n.childNodes.forEach(walk);
    if (n.tagName === "DIV" || n.tagName === "BR") s += " ";
  };
  td.childNodes.forEach(walk);
  return s.replace(/[\s ]+/g, " ").trim();
}

const DAILY_HEAD = /^daily performance/;
// 13 Dec 2026: Monthly performance and Equity curve (the Delta Exchange Live Trading tables) come with Daily performance
const DYNAMIC = /^(rank|#|daily performance|monthly performance|equity curve|win days|loss days|win\/loss %)$/;

function isLeaderboard(t: HTMLTableElement): boolean {
  if (t.closest(".dbd-back, .sxp-back, [data-lbf-off]")) return false;
  if (t.hasAttribute("data-lb")) return true;
  const keys = headerColumns(t).map((c) => c.key);
  if (!keys.some((k) => DAILY_HEAD.test(k))) return false;
  // a trade list that shows days is not a leaderboard
  return !(keys.some((k) => /^entry\b/.test(k)) && keys.some((k) => /^exit\b/.test(k)));
}

// ── numbers ─────────────────────────────────────────────────────────────────────────────────────────────────────────

const NUM = /([+-])?\s*([₹$])?\s*([+-])?\s*(\d[\d,]*(?:\.\d+)?|\.\d+)(?:(cr|crore|lakh|lac|l|k)(?![a-z]))?/i;

/** The first number a cell shows: "₹1,04,305", "−₹738", "+2.4%", "₹1.2L", "$3.5k", "#3"; null for "—", "N/A", blank. */
export function parseNum(raw: string): number | null {
  const t = raw.replace(/[−‒–—]/g, (c) => (c === "—" ? "—" : "-")).replace(/ /g, " ").trim();
  if (!t || /^[—-]+$/.test(t) || /^(n\/a|na|none|…|\.\.\.)$/i.test(t)) return null;
  const m = t.match(NUM);
  if (!m) return null;
  let v = Number(m[4].replace(/,/g, ""));
  if (!Number.isFinite(v)) return null;
  const u = (m[5] || "").toLowerCase();
  if (u === "cr" || u === "crore") v *= 1e7;
  else if (u === "l" || u === "lakh" || u === "lac") v *= 1e5;
  else if (u === "k") v *= 1e3;
  if (m[1] === "-" || m[3] === "-" || /^\(.*\)$/.test(t)) v = -v;
  return v;
}

// ── filters ─────────────────────────────────────────────────────────────────────────────────────────────────────────

type Op = "gt" | "gte" | "lt" | "lte" | "eq" | "between" | "pos" | "neg" | "has" | "missing" | "contains" | "ncontains";
type Thr = { op: Op; a?: number; b?: number; s?: string };
type Perf = "all" | "profit" | "loss" | "flat" | "none";
type MetricKey = "win" | "wdays" | "ret" | "avgd" | "tdays" | "trades" | "pf";
type F = {
  q: string; perf: Perf; range: RangeKey; from: string; to: string; top: number | null;
  m: Partial<Record<MetricKey, Thr>>; cols: Record<string, Thr>;
  /** Winning streak: the latest this many days with a closed trade all in profit */
  streak: number | null;
};
const EMPTY: F = { q: "", perf: "all", range: "all", from: "", to: "", top: null, m: {}, cols: {}, streak: null };

const PERF: [Perf, string][] = [["all", "All"], ["profit", "Profitable"], ["loss", "Loss making"], ["flat", "Breakeven"], ["none", "No trades"]];
const RANGES: [RangeKey, string][] = [["all", "All time"], ["today", "Today"], ["yesterday", "Yesterday"], ["7d", "Last 7 days"],
  ["15d", "Last 15 days"], ["30d", "Last 30 days"], ["3m", "Last 3 months"], ["6m", "Last 6 months"], ["custom", "Custom range"]];
const TOPS = [5, 10, 25, 50, 100];
const STREAKS = [1, 2, 3, 4, 5, 7, 10];
const streakText = (n: number) => `Winning streak ≥ ${n} day${n === 1 ? "" : "s"}`;

const ge = (a: number): Thr => ({ op: "gte", a });
// `short`: the dropdown's own name (shown while it is off) and the start of each choice
const METRICS: Record<MetricKey, { label: string; short: string; unit: string; opts: [string, Thr][]; tip: string }> = {
  win: { label: "Win rate", short: "Win rate", unit: "%", opts: [["≥ 40%", ge(40)], ["≥ 50%", ge(50)], ["≥ 60%", ge(60)], ["≥ 70%", ge(70)], ["≥ 80%", ge(80)]],
    tip: "The trade win rate: winning trades ÷ trades. All time: the table's Win % column; a date range: its closed trades in those days." },
  wdays: { label: "Winning days %", short: "Win days %", unit: "%", opts: [["≥ 50%", ge(50)], ["≥ 60%", ge(60)], ["≥ 70%", ge(70)], ["≥ 80%", ge(80)], ["≥ 90%", ge(90)], ["100%", ge(100)]],
    tip: "Days in profit ÷ days with a closed trade (the Win/Loss % column), over the date range." },
  ret: { label: "Return %", short: "Return %", unit: "%", opts: [["> 0", { op: "pos" }], ["< 0", { op: "neg" }], ["≥ 1%", ge(1)], ["≥ 2%", ge(2)], ["≥ 5%", ge(5)], ["≥ 10%", ge(10)]],
    tip: "All time: the table's Return % column; a date range: net P&L of the closed trades in it ÷ the strategy's capital basis (the one its day boxes use)." },
  avgd: { label: "Avg daily return %", short: "Avg daily %", unit: "%", opts: [["> 0", { op: "pos" }], ["≥ 0.1%", ge(0.1)], ["≥ 0.25%", ge(0.25)], ["≥ 0.5%", ge(0.5)], ["≥ 1%", ge(1)]],
    tip: "Return % ÷ trading days. All time: the table's Avg % per trading day column when it has one." },
  tdays: { label: "Trading days", short: "Trading days", unit: "", opts: [["≥ 5", ge(5)], ["≥ 10", ge(10)], ["≥ 15", ge(15)], ["≥ 30", ge(30)], ["≥ 60", ge(60)]],
    tip: "Days with at least one closed trade, over the date range." },
  trades: { label: "Total trades", short: "Trades", unit: "", opts: [["≥ 10", ge(10)], ["≥ 25", ge(25)], ["≥ 50", ge(50)], ["≥ 100", ge(100)], ["≥ 200", ge(200)]],
    tip: "All time: the table's Trades column; a date range: the trades closed in it." },
  pf: { label: "Profit factor", short: "Profit factor", unit: "", opts: [["< 1", { op: "lt", a: 1 }], ["≥ 1", ge(1)], ["≥ 1.25", ge(1.25)], ["≥ 1.5", ge(1.5)], ["≥ 2", ge(2)], ["≥ 3", ge(3)]],
    tip: "All time: the table's PF column (gross profit ÷ gross loss, trade by trade). A date range: winning days' P&L ÷ losing days' P&L in it (the page holds no trade-level split for part of the record)." },
};
const MAIN_METRICS: MetricKey[] = ["win", "wdays", "ret"];
const MORE_METRICS: MetricKey[] = ["avgd", "tdays", "trades", "pf"];

/** A threshold that can filter: its value(s) given (a custom one being typed does not filter yet). */
function live(t?: Thr | null): t is Thr {
  if (!t) return false;
  if (t.op === "pos" || t.op === "neg" || t.op === "has" || t.op === "missing") return true;
  if (t.op === "contains" || t.op === "ncontains") return !!t.s;
  if (t.a == null || !Number.isFinite(t.a)) return false;
  return t.op !== "between" || (t.b != null && Number.isFinite(t.b));
}

const thrKey = (t?: Thr | null) => (!t ? "all" : t.op === "pos" || t.op === "neg" ? t.op : `${t.op}:${t.a}`);

function thrText(t: Thr, unit = ""): string {
  const v = (x?: number) => `${x ?? "?"}${unit}`;
  switch (t.op) {
    case "gt": return `> ${v(t.a)}`;
    case "gte": return `≥ ${v(t.a)}`;
    case "lt": return `< ${v(t.a)}`;
    case "lte": return `≤ ${v(t.a)}`;
    case "eq": return `= ${v(t.a)}`;
    case "between": return `${v(t.a)} to ${v(t.b)}`;
    case "pos": return "positive";
    case "neg": return "negative";
    case "has": return "has a value";
    case "missing": return "no value";
    case "contains": return `contains "${t.s ?? ""}"`;
    case "ncontains": return `does not contain "${t.s ?? ""}"`;
  }
}

/** true / false, or undefined while the value is not known yet (a row still reading its days). */
function passThr(v: number | null | undefined, t: Thr): boolean | undefined {
  if (t.op === "has") return v === undefined ? undefined : v !== null;
  if (t.op === "missing") return v === undefined ? undefined : v === null;
  if (v === undefined) return undefined;
  if (v === null) return false;
  const a = t.a ?? 0;
  switch (t.op) {
    case "gt": return v > a + EPS;
    case "gte": return v >= a - EPS;
    case "lt": return v < a - EPS;
    case "lte": return v <= a + EPS;
    case "eq": return Math.abs(v - a) <= Math.max(EPS, Math.abs(a) * 1e-9);
    case "between": { const lo = Math.min(a, t.b ?? a), hi = Math.max(a, t.b ?? a); return v >= lo - EPS && v <= hi + EPS; }
    case "pos": return v > EPS;
    case "neg": return v < -EPS;
    default: return true;
  }
}

function passText(s: string, t: Thr): boolean {
  const has = s.trim() !== "" && !/^[—–…-]$/.test(s.trim()) && !/^n\/a$/i.test(s.trim());
  if (t.op === "has") return has;
  if (t.op === "missing") return !has;
  const needle = (t.s ?? "").toLowerCase();
  if (t.op === "contains") return s.toLowerCase().includes(needle);
  if (t.op === "ncontains") return !s.toLowerCase().includes(needle);
  return true;
}

// ── dates (IST) ─────────────────────────────────────────────────────────────────────────────────────────────────────

const istToday = () => new Date(Date.now() + 330 * 60000).toISOString().slice(0, 10);
function addDays(iso: string, n: number): string {
  const d = new Date(`${iso}T00:00:00Z`);
  d.setUTCDate(d.getUTCDate() + n);
  return d.toISOString().slice(0, 10);
}
function monthsBack(iso: string, m: number): string {
  let y = +iso.slice(0, 4), mo = +iso.slice(5, 7) - m;
  const d = +iso.slice(8, 10);
  while (mo <= 0) { mo += 12; y -= 1; }
  const last = new Date(Date.UTC(y, mo, 0)).getUTCDate();
  return `${y}-${String(mo).padStart(2, "0")}-${String(Math.min(d, last)).padStart(2, "0")}`;
}
/** The first and last IST day of the range (inclusive), as the export's server counts them; null: all time. */
function rangeOf(f: Pick<F, "range" | "from" | "to">): [string, string] | null {
  const t = istToday();
  switch (f.range) {
    case "today": return [t, t];
    case "yesterday": { const y = addDays(t, -1); return [y, y]; }
    case "7d": return [addDays(t, -6), t];
    case "15d": return [addDays(t, -14), t];
    case "30d": return [addDays(t, -29), t];
    case "3m": return [addDays(monthsBack(t, 3), 1), t];
    case "6m": return [addDays(monthsBack(t, 6), 1), t];
    case "1y": return [addDays(monthsBack(t, 12), 1), t];
    case "custom": return f.from && f.to ? (f.from <= f.to ? [f.from, f.to] : [f.to, f.from]) : null;
    default: return null;
  }
}
const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const dayWords = (iso: string) => `${+iso.slice(8, 10)} ${MON[+iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}`;

// ── rows ────────────────────────────────────────────────────────────────────────────────────────────────────────────

type Row = {
  tr: HTMLTableRowElement;
  details: HTMLTableRowElement[];
  index: number;
  id: string | null;
  src: string | null;
  name: string | null;
  market: string | null;
  /** the return basis the filters use: the page's own capital, else the one its day boxes use */
  capital: number | null;
  /** the page's own capital only (data-lb-cap): what an export may label it with */
  pageCap: number | null;
  dayState: "ready" | "loading" | "error" | "none";
  days: StripDay[] | null;
  text: string;
};

type Cols = Partial<Record<"net" | "win" | "ret" | "avgd" | "tdays" | "trades" | "pf" | "rank" | "cap" | "wl" | "name", ColInfo>>;

// the table's own columns for each figure, the first match in this order
const SYN: [keyof Cols, RegExp][] = [
  ["net", /^(net p&l|net pnl|p&l|pnl|net|net ₹|net p&l ₹|total p&l|net profit|realised p&l|realized p&l|realised|realized|paper net)$/],
  ["win", /^(win %|win rate|win rate %|win%|hit rate|won %)$/],
  ["ret", /^(return %|return|total return|roi|net return|return % on capital|return on capital|returns %)$/],
  ["avgd", /^(avg % \/ trading day|avg % per trading day|avg %\/trading day|avg daily return|avg daily return %|avg % \/ day|avg %\/day|avg day %)$/],
  ["tdays", /^(trading days|days traded|total days)$/],
  ["trades", /^(trades|total trades|# trades|trades taken)$/],
  ["pf", /^(pf|profit factor)$/],
  ["rank", /^(rank|#|risk rank)$/],
  ["cap", /^(capital|capital invested|allocated|allocated capital|capital deployed|deployed)$/],
  ["wl", /^win\/loss %$/],
  ["name", /^(strategy|strategies|stock \/ strategy|account|name|book)$/],
];

function findCols(cols: ColInfo[]): Cols {
  const out: Cols = {};
  for (const [k, re] of SYN) {
    const c = cols.find((x) => re.test(x.key));
    if (c) out[k] = c;
  }
  return out;
}

/** The table's rows: a strategy row and the detail rows under it (a single wide cell), which follow it. */
function readRows(t: HTMLTableElement, cols: ColInfo[]): Row[] {
  const body = t.tBodies[0];
  if (!body) return [];
  const out: Row[] = [];
  const ncols = cols.length || 1;
  const textCols = cols.filter((c) => !DYNAMIC.test(c.key));
  Array.from(body.rows).forEach((tr) => {
    const n = tr.cells.length;
    const wide = n <= 2 && Array.from(tr.cells).some((c) => (c.colSpan || 1) >= 3);
    if (out.length && (n < Math.min(3, ncols) || wide)) { out[out.length - 1].details.push(tr); return; }
    const idEl = tr.querySelector<HTMLElement>("[data-lb-id]");
    const nameEl = tr.querySelector<HTMLElement>("[data-lb-name]");
    const capEl = tr.querySelector<HTMLElement>("[data-lb-cap]");
    const mktEl = tr.querySelector<HTMLElement>("[data-lb-mkt]");
    const dayCell = tr.querySelector<HTMLElement>("[data-lb-days]");
    let dayState: Row["dayState"] = "none";
    let days: StripDay[] | null = null;
    const pageCap: number | null = capEl ? Number(capEl.dataset.lbCap) || null : null;
    let capital = pageCap;
    if (dayCell) {
      const st = dayCell.dataset.lbDays;
      dayState = st === "loading" || st === "error" ? st : "ready";
      if (dayState === "ready") {
        const r = rowDaysOf(dayCell) ?? rowDaysOf(dayCell.querySelector(".dst"));
        days = r?.days ?? [];
        if (!capital && r?.capital) capital = r.capital;
      }
    } else {
      const r = rowDaysOf(tr.querySelector(".dst"));
      if (r) { dayState = "ready"; days = r.days; if (!capital && r.capital) capital = r.capital; }
    }
    let text: string | null = null; // read when a search asks for it: thousands of rows are read again on every change of the table
    out.push({ tr, details: [], index: out.length, id: idEl?.dataset.lbId ?? null, src: idEl?.dataset.lbSrc ?? null,
      name: nameEl?.dataset.lbName ?? null, market: mktEl?.dataset.lbMkt ?? null, capital, pageCap, dayState, days,
      get text() {
        return (text ??= [idEl?.dataset.lbId, nameEl?.dataset.lbName, ...textCols.slice(0, 4).map((c) => cellText(cellAt(tr, c.pos)))]
          .filter(Boolean).join(" ").toLowerCase());
      } });
  });
  return out;
}

const sum = (xs: number[]) => xs.reduce((s, x) => s + x, 0);

/** One row's figure: the table's own column (All time) or its days over the range; undefined while its days load. */
function figure(r: Row, k: MetricKey | "net" | "rank", rg: [string, string] | null, cols: Cols): number | null | undefined {
  const col = (c?: ColInfo) => (c ? parseNum(cellText(cellAt(r.tr, c.pos))) : null);
  if (k === "rank") return cols.rank ? col(cols.rank) : r.index + 1;
  if (!rg) {
    const own = k === "net" ? cols.net : k === "wdays" ? cols.wl : k === "pf" ? cols.pf : k === "tdays" ? cols.tdays
      : k === "trades" ? cols.trades : k === "win" ? cols.win : k === "ret" ? cols.ret : k === "avgd" ? cols.avgd : undefined;
    if (own) {
      const v = col(own);
      // the Win/Loss % cell of a row still reading its days says "—": not known yet rather than no value
      if (v === null && r.dayState === "loading") return undefined;
      if (v !== null || r.dayState !== "ready") return v;
    }
  }
  if (r.dayState === "loading") return undefined;
  if (r.dayState !== "ready" || !r.days) return null;
  const ds = rg ? r.days.filter((d) => d.date >= rg[0] && d.date <= rg[1]) : r.days;
  const net = sum(ds.map((d) => d.pnl));
  const cap = r.capital ?? (cols.cap ? col(cols.cap) : null);
  switch (k) {
    case "net": return net;
    case "trades": return ds.every((d) => d.trades != null) ? sum(ds.map((d) => d.trades ?? 0)) : null;
    case "tdays": return ds.length;
    case "wdays": return ds.length ? (100 * ds.filter((d) => d.pnl > EPS).length) / ds.length : null;
    case "win": {
      if (!ds.length) return null;
      if (!ds.every((d) => d.trades != null && d.wins != null)) return null;
      const n = sum(ds.map((d) => d.trades ?? 0));
      return n ? (100 * sum(ds.map((d) => d.wins ?? 0))) / n : null;
    }
    case "ret": return cap ? (100 * net) / cap : null;
    case "avgd": return cap && ds.length ? (100 * net) / cap / ds.length : null;
    case "pf": {
      const gp = sum(ds.filter((d) => d.pnl > 0).map((d) => d.pnl));
      const gl = -sum(ds.filter((d) => d.pnl < 0).map((d) => d.pnl));
      return gl > EPS ? gp / gl : gp > EPS ? Number.POSITIVE_INFINITY : null;
    }
  }
  return null;
}

/** Whether a row had any closed trade (in the range): the table's Trades column (All time), else its days; undefined
 *  while its days load, null when nothing on the page can say. */
function traded(r: Row, rg: [string, string] | null, cols: Cols): boolean | null | undefined {
  if (!rg && cols.trades) {
    const v = parseNum(cellText(cellAt(r.tr, cols.trades.pos)));
    if (v !== null) return v > 0;
  }
  if (r.dayState === "loading") return undefined;
  if (r.dayState !== "ready" || !r.days) return null;
  return rg ? r.days.some((d) => d.date >= rg[0] && d.date <= rg[1]) : r.days.length > 0;
}

/** A row's current winning streak: how many of its latest days with a closed trade (the last boxes of its Daily
 *  performance, whatever the date range) were in profit, one after another; undefined while its days load, null when
 *  the page holds no days for it. */
function winStreak(r: Row): number | null | undefined {
  if (r.dayState === "loading") return undefined;
  if (r.dayState !== "ready" || !r.days) return null;
  const ds = [...r.days].sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0));
  let n = 0;
  for (let i = ds.length - 1; i >= 0 && ds[i].pnl > EPS; i -= 1) n += 1;
  return n;
}

type Stats = {
  total: number; shown: number; loading: number; cur: "INR" | "USD";
  period: { from: string; to: string; traded: number; net: number; up: number; days: number } | null;
};

function sameStats(a: Stats, b: Stats) {
  return a.total === b.total && a.shown === b.shown && a.loading === b.loading && a.cur === b.cur
    && JSON.stringify(a.period) === JSON.stringify(b.period);
}

function isNumericCol(rows: Row[], c: ColInfo): boolean {
  let n = 0, num = 0;
  for (const r of rows.slice(0, 40)) {
    const s = cellText(cellAt(r.tr, c.pos));
    if (!s || /^[—–…-]$/.test(s) || /^n\/a$/i.test(s)) continue;
    n += 1;
    if (/^\d{4}-\d{2}-\d{2}/.test(s)) continue;
    if (parseNum(s) !== null) num += 1;
  }
  return n > 0 ? num / n >= 0.6 : !/^(strategy|name|account|market|category|status|verdict|warnings?)/.test(c.key);
}

function activeCount(f: F): number {
  return (f.q.trim() ? 1 : 0) + (f.perf !== "all" ? 1 : 0) + (rangeOf(f) ? 1 : 0) + (f.top ? 1 : 0) + (f.streak ? 1 : 0)
    + Object.values(f.m).filter(live).length + Object.values(f.cols).filter(live).length;
}

// ── storage: the last filters per page and table, and named sets per page ──────────────────────────────────────────

const LAST = "lbf:v1:";
const SETS = "lbf-sets:v1:";
function readJson<T>(key: string): T | null {
  try {
    const s = window.localStorage.getItem(key);
    return s ? (JSON.parse(s) as T) : null;
  } catch {
    return null;
  }
}
function writeJson(key: string, v: unknown) {
  try {
    if (v === null) window.localStorage.removeItem(key);
    else window.localStorage.setItem(key, JSON.stringify(v));
  } catch { /* storage full or off: filters still work, they are just not remembered */ }
}
const validF = (x: unknown): F | null => {
  if (!x || typeof x !== "object") return null;
  const f = { ...EMPTY, ...(x as Partial<F>) };
  if (typeof f.q !== "string" || !PERF.some(([k]) => k === f.perf) || !RANGES.some(([k]) => k === f.range)) return null;
  return { ...f, m: { ...(f.m || {}) }, cols: { ...(f.cols || {}) },
    streak: typeof f.streak === "number" && STREAKS.includes(f.streak) ? f.streak : null };
};

/** The table's name for its saved filters: its columns, without the ones that appear once data loads. */
function tableSig(t: HTMLTableElement): string {
  const s = headerColumns(t).map((c) => c.key).filter((k) => k && !DYNAMIC.test(k)).join("|");
  let h = 0;
  for (let i = 0; i < s.length; i += 1) h = (h * 31 + s.charCodeAt(i)) | 0;
  return `${(h >>> 0).toString(36)}`;
}

/** The page's name for the export: its title, and the heading just above the table when there is one. */
function moduleName(t: HTMLTableElement): string {
  const h1 = document.querySelector("main h1")?.textContent?.trim() || document.title || "Strategies";
  let sub = "";
  let el: Element | null = t;
  for (let up = 0; up < 6 && el && !sub; up += 1, el = el.parentElement) {
    let p = el.previousElementSibling;
    for (let k = 0; k < 4 && p && !sub; k += 1, p = p.previousElementSibling) {
      if (/^H[2-4]$/.test(p.tagName)) sub = p.textContent?.trim() ?? "";
      else {
        const h = p.querySelector("h2, h3, h4");
        if (h && p.childElementCount <= 3) sub = h.textContent?.trim() ?? "";
      }
    }
  }
  const name = sub && sub !== h1 && sub.length <= 50 ? `${h1} · ${sub}` : h1;
  return name.replace(/\s+/g, " ").slice(0, 80);
}

// ── the bar ─────────────────────────────────────────────────────────────────────────────────────────────────────────

const FUNNEL = '<svg width="10" height="10" viewBox="0 0 24 24" fill="currentColor" aria-hidden="true"><path d="M3 4h18l-7 8.5V19l-4 2v-8.5z"/></svg>';
const DL = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.4" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3v12"/><path d="m7 10 5 5 5-5"/><path d="M5 21h14"/></svg>';

type ColPop = { key: string; label: string; numeric: boolean; x: number; y: number };

function Toolbar({ table }: { table: HTMLTableElement }) {
  const store = useMemo(() => `${LAST}${window.location.pathname}:${tableSig(table)}`, [table]);
  const setsKey = `${SETS}${typeof window !== "undefined" ? window.location.pathname : ""}`;
  const [f, setF] = useState<F>(() => validF(readJson(store)) ?? EMPTY);
  const [stats, setStats] = useState<Stats>({ total: 0, shown: 0, loading: 0, cur: "INR", period: null });
  const [more, setMore] = useState<false | "l" | "r">(false);
  const [pop, setPop] = useState<ColPop | null>(null);
  const [canExport, setCanExport] = useState(false);
  const [hasSource, setHasSource] = useState(false);
  const [sets, setSets] = useState<{ name: string; f: F }[]>(() => readJson<{ name: string; f: F }[]>(setsKey) ?? []);
  const [custom, setCustom] = useState<Partial<Record<MetricKey, boolean>>>({});
  const fRef = useRef(f);
  fRef.current = f;
  const handlers = useRef<{ col: (th: HTMLTableCellElement, btn: HTMLElement) => void; row: (tr: HTMLTableRowElement) => void }>({
    col: () => undefined, row: () => undefined,
  });
  const lastNeed = useRef(0);

  useEffect(() => { writeJson(store, activeCount(f) ? f : null); }, [f, store]);
  useEffect(() => {
    let live = true;
    exportCapabilities().then((c) => { if (live) setCanExport(!!c); });
    return () => { live = false; };
  }, []);

  // the export context: the table's source, its strategies and, with a filter on, the ones shown
  const exportContext = useCallback((only?: HTMLTableRowElement): ExportContext | null => {
    const cols = headerColumns(table);
    const rows = readRows(table, cols);
    const first = (only ? rows.find((r) => r.tr === only) : null) ?? rows.find((r) => r.src && r.id);
    if (!first?.src) return null;
    let source: ExportSource;
    try {
      source = JSON.parse(first.src) as ExportSource;
    } catch {
      return null;
    }
    const nameCol = findCols(cols).name;
    const mine = rows.filter((r) => r.id && r.src === first.src);
    const strategies = mine.map((r) => ({
      id: r.id as string,
      name: r.name ?? (nameCol ? cellText(cellAt(r.tr, nameCol.pos)).slice(0, 200) || undefined : undefined),
      capital: r.pageCap, market: r.market ?? undefined,
    }));
    const cur = fRef.current;
    const filtered = activeCount(cur) ? mine.filter((r) => !r.tr.hasAttribute("data-lbf-hide")).map((r) => r.id as string) : null;
    const rg = rangeOf(cur);
    const onlyRow = only ? mine.find((r) => r.tr === only) : null;
    return {
      source, module: moduleName(table), strategies, filtered,
      only: onlyRow ? { id: onlyRow.id as string, name: strategies.find((s) => s.id === onlyRow.id)?.name } : null,
      range: rg ? (cur.range === "custom" ? { preset: "custom", from: rg[0], to: rg[1] } : { preset: cur.range }) : { preset: "all" },
    };
  }, [table]);

  handlers.current.row = (tr) => {
    if (rowsMissing(table)) { whenDrawn(table, () => handlers.current.row(tr)); return; }
    const ctx = exportContext(tr);
    if (ctx) openExport(ctx);
  };
  handlers.current.col = (th, btn) => {
    const cols = headerColumns(table);
    const c = cols.find((x) => x.th === th);
    if (!c) return;
    needRows(table);
    const r = btn.getBoundingClientRect();
    const rows = readRows(table, cols);
    setPop((p) => (p && p.key === c.key ? null : {
      key: c.key, label: c.label, numeric: isNumericCol(rows, c),
      x: Math.min(r.left, window.innerWidth - 290), y: r.bottom + 6,
    }));
  };

  // filter the rows now, and again whenever the table changes (a refresh, a sort, a row's days arriving)
  useEffect(() => {
    let raf = 0;
    const run = () => {
      raf = 0;
      const cur = fRef.current;
      const cols = headerColumns(table);
      const C = findCols(cols);
      const rows = readRows(table, cols);
      const rg = rangeOf(cur);
      const q = cur.q.trim().toLowerCase();
      let shown = 0, loading = 0, sourced = false;
      let cur$: "INR" | "USD" = "INR";
      const period = rg ? { from: rg[0], to: rg[1], traded: 0, net: 0, up: 0, days: 0 } : null;
      const colF = Object.entries(cur.cols).filter(([, t]) => live(t)).map(([key, t]) => ({ c: cols.find((x) => x.key === key), t, numeric: true }))
        .filter((x): x is { c: ColInfo; t: Thr; numeric: boolean } => !!x.c);
      for (const x of colF) x.numeric = !(x.t.op === "contains" || x.t.op === "ncontains") && isNumericCol(rows, x.c);
      for (const r of rows) {
        if (r.src) {
          sourced = true;
          if (/"currency":"USD"|"kind":"delta"/.test(r.src)) cur$ = "USD";
        }
        const res: (boolean | undefined)[] = [];
        if (q) res.push(r.text.includes(q) || (r.id ?? "").toLowerCase().includes(q));
        if (cur.perf !== "all") {
          const t = traded(r, rg, C);
          if (cur.perf === "none") res.push(t === undefined ? undefined : t === false);
          else {
            const net = figure(r, "net", rg, C);
            if (net === undefined || t === undefined) res.push(undefined);
            else if (net === null || t === null) res.push(false);
            else res.push(cur.perf === "profit" ? net > EPS : cur.perf === "loss" ? net < -EPS : t && Math.abs(net) <= EPS);
          }
        }
        for (const [k, t] of Object.entries(cur.m) as [MetricKey, Thr][]) if (live(t)) res.push(passThr(figure(r, k, rg, C), t));
        if (cur.streak) {
          const s = winStreak(r);
          res.push(s === undefined ? undefined : s !== null && s >= cur.streak);
        }
        if (cur.top) {
          const rk = figure(r, "rank", rg, C);
          res.push(rk === undefined ? undefined : rk !== null && rk <= cur.top);
        }
        for (const x of colF) {
          const s = cellText(cellAt(r.tr, x.c.pos));
          res.push(x.numeric ? passThr(parseNum(s), x.t) : passText(s, x.t));
        }
        const ok = res.includes(false) ? false : res.includes(undefined) ? undefined : true;
        if (ok === undefined) loading += 1;
        const show = ok === true;
        if (show) shown += 1;
        for (const tr of [r.tr, ...r.details]) {
          if (show) { if (tr.hasAttribute("data-lbf-hide")) tr.removeAttribute("data-lbf-hide"); }
          else if (!tr.hasAttribute("data-lbf-hide")) tr.setAttribute("data-lbf-hide", "");
        }
        if (show && period && r.dayState === "ready" && r.days) {
          const ds = r.days.filter((d) => d.date >= period.from && d.date <= period.to);
          if (ds.length) period.traded += 1;
          period.net += sum(ds.map((d) => d.pnl));
          period.up += ds.filter((d) => d.pnl > EPS).length;
          period.days += ds.length;
        }
        // the row's download button, after its View all details - once the server answers for exports
        if (canExport && r.id && r.src) {
          const vd = Array.from(r.tr.querySelectorAll("button")).find((b) => /^view all details$/i.test(b.textContent?.trim() ?? ""));
          if (vd && !(vd.nextElementSibling instanceof HTMLElement && vd.nextElementSibling.hasAttribute("data-lbf-dl"))) {
            const b = document.createElement("button");
            b.type = "button";
            b.setAttribute("data-lbf-dl", "");
            b.className = "lbf-dl";
            b.title = "Download this strategy's complete performance (Excel, CSV or JSON)";
            b.setAttribute("aria-label", `Download ${r.id}`);
            b.innerHTML = DL;
            const tr = r.tr;
            b.addEventListener("click", (e) => { e.stopPropagation(); e.preventDefault(); handlers.current.row(tr); });
            vd.insertAdjacentElement("afterend", b);
          }
        }
      }
      // a download button whose View all details is gone goes too
      table.querySelectorAll<HTMLElement>("[data-lbf-dl]").forEach((b) => {
        const prev = b.previousElementSibling;
        if (!canExport || !prev || prev.tagName !== "BUTTON" || !/^view all details$/i.test(prev.textContent?.trim() ?? "")) b.remove();
      });
      // a filter button on every column head but the day boxes'
      for (const c of cols) {
        if (DAILY_HEAD.test(c.key) || !c.label) continue;
        let btn = c.th.querySelector<HTMLElement>("[data-lbf-btn]");
        if (!btn) {
          btn = document.createElement("button");
          btn.setAttribute("data-lbf-btn", "");
          btn.className = "lbf-colbtn";
          btn.setAttribute("type", "button");
          btn.innerHTML = FUNNEL;
          const th = c.th, me = btn;
          btn.addEventListener("click", (e) => { e.stopPropagation(); e.preventDefault(); handlers.current.col(th, me); });
          c.th.appendChild(btn);
        }
        const on = live(cur.cols[c.key]);
        btn.classList.toggle("on", on);
        btn.title = on ? `Filtered: ${c.label} ${thrText(cur.cols[c.key])} - click to change` : `Filter by ${c.label}`;
        btn.setAttribute("aria-label", btn.title);
      }
      if (loading && Date.now() - lastNeed.current > 2000) {
        lastNeed.current = Date.now();
        needDays();
      }
      // a filter is about every strategy of the board: the rows not drawn yet are asked for, and counted as not known until then
      const total = Math.max(rows.length, rowsTotal(table));
      if (total > rows.length && activeCount(cur)) { needRows(table); loading += total - rows.length; }
      setHasSource(sourced);
      const next: Stats = { total, shown, loading, cur: cur$, period };
      setStats((p) => (sameStats(p, next) ? p : next));
    };
    const sched = () => { if (!raf) raf = window.requestAnimationFrame(run); };
    run();
    const mo = new MutationObserver(sched);
    mo.observe(table, { childList: true, subtree: true, characterData: true });
    return () => { mo.disconnect(); if (raf) window.cancelAnimationFrame(raf); };
  }, [table, f, canExport]);

  // gone: every row shows again, the buttons go
  useEffect(() => () => {
    table.querySelectorAll("[data-lbf-hide]").forEach((el) => el.removeAttribute("data-lbf-hide"));
    table.querySelectorAll("[data-lbf-btn], [data-lbf-dl]").forEach((el) => el.remove());
  }, [table]);

  // a column's filter box closes on a scroll, a click elsewhere or Escape
  useEffect(() => {
    if (!pop) return;
    const off = (e: Event) => {
      const t = e.target as Node | null;
      if (t && (document.querySelector(".lbf-pop")?.contains(t) || (t instanceof Element && t.closest("[data-lbf-btn]")))) return;
      setPop(null);
    };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") setPop(null); };
    window.addEventListener("mousedown", off, true);
    window.addEventListener("scroll", off, true);
    window.addEventListener("keydown", key);
    window.addEventListener("resize", off);
    return () => {
      window.removeEventListener("mousedown", off, true);
      window.removeEventListener("scroll", off, true);
      window.removeEventListener("keydown", key);
      window.removeEventListener("resize", off);
    };
  }, [pop]);

  // More filters closes on a click outside it or Escape
  const moreRef = useRef<HTMLSpanElement>(null);
  useEffect(() => {
    if (!more) return;
    const off = (e: Event) => { if (!moreRef.current?.contains(e.target as Node)) setMore(false); };
    const key = (e: KeyboardEvent) => { if (e.key === "Escape") setMore(false); };
    window.addEventListener("mousedown", off, true);
    window.addEventListener("keydown", key);
    return () => { window.removeEventListener("mousedown", off, true); window.removeEventListener("keydown", key); };
  }, [more]);

  const set = (p: Partial<F>) => setF((x) => ({ ...x, ...p }));
  const setM = (k: MetricKey, t: Thr | null) => setF((x) => {
    const m = { ...x.m };
    if (t) m[k] = t; else delete m[k];
    return { ...x, m };
  });
  const setCol = (key: string, t: Thr | null) => setF((x) => {
    const cols = { ...x.cols };
    if (t) cols[key] = t; else delete cols[key];
    return { ...x, cols };
  });
  const reset = () => { setF(EMPTY); setCustom({}); setPop(null); };
  const n = activeCount(f);
  const money = (v: number) => `${v < 0 ? "−" : ""}${stats.cur === "USD" ? "$" : "₹"}${Math.abs(v).toLocaleString(stats.cur === "USD" ? "en-US" : "en-IN", { maximumFractionDigits: 2 })}`;

  const metricSelect = (k: MetricKey) => {
    const M = METRICS[k];
    const t = f.m[k];
    const key = thrKey(t);
    const isCustom = !!custom[k] || (!!t && !M.opts.some(([, o]) => thrKey(o) === key));
    return (
      <span className="lbf-field" key={k}>
        <select className={`lbf-sel${t ? " on" : ""}`} aria-label={M.label} title={M.tip} value={isCustom ? "custom" : key}
          onChange={(e) => {
            const v = e.target.value;
            if (v === "custom") { setCustom((c) => ({ ...c, [k]: true })); if (!t) setM(k, { op: "gte" }); return; }
            setCustom((c) => ({ ...c, [k]: false }));
            setM(k, v === "all" ? null : M.opts.find(([, o]) => thrKey(o) === v)?.[1] ?? null);
          }}>
          <option value="all">{M.short}</option>
          {M.opts.map(([label, o]) => <option key={thrKey(o)} value={thrKey(o)}>{`${M.short.replace(/ %$/, "")} ${label}`}</option>)}
          <option value="custom">{`${M.short.replace(/ %$/, "")} custom…`}</option>
        </select>
        {isCustom && (
          <span className="lbf-custom">
            <select className="lbf-sel lbf-op" aria-label={`${M.label} condition`} value={t?.op ?? "gte"}
              onChange={(e) => setM(k, { ...(t ?? {}), op: e.target.value as Op })}>
              <option value="gte">≥</option><option value="gt">&gt;</option><option value="lte">≤</option><option value="lt">&lt;</option>
              <option value="eq">=</option><option value="between">between</option>
            </select>
            <input className="lbf-num" type="number" step="any" aria-label={`${M.label} value`} value={t?.a ?? ""} placeholder={M.unit || "value"}
              onChange={(e) => setM(k, { op: t?.op ?? "gte", a: e.target.value === "" ? undefined : Number(e.target.value), b: t?.b })} />
            {t?.op === "between" && (
              <input className="lbf-num" type="number" step="any" aria-label={`${M.label} upper value`} value={t?.b ?? ""} placeholder="and"
                onChange={(e) => setM(k, { op: "between", a: t?.a, b: e.target.value === "" ? undefined : Number(e.target.value) })} />
            )}
          </span>
        )}
      </span>
    );
  };

  // the chips: every active filter, each removable
  const chips: { key: string; text: string; clear: () => void }[] = [];
  if (f.q.trim()) chips.push({ key: "q", text: `Search: ${f.q.trim()}`, clear: () => set({ q: "" }) });
  if (f.perf !== "all") chips.push({ key: "perf", text: PERF.find(([k]) => k === f.perf)?.[1] ?? f.perf, clear: () => set({ perf: "all" }) });
  const rg = rangeOf(f);
  if (rg) chips.push({ key: "range", text: rg[0] === rg[1] ? dayWords(rg[0]) : `${dayWords(rg[0])} – ${dayWords(rg[1])}`, clear: () => set({ range: "all", from: "", to: "" }) });
  for (const k of [...MAIN_METRICS, ...MORE_METRICS]) {
    const t = f.m[k];
    if (live(t)) chips.push({ key: k, text: `${METRICS[k].label} ${thrText(t, METRICS[k].unit)}`, clear: () => { setM(k, null); setCustom((c) => ({ ...c, [k]: false })); } });
  }
  if (f.streak) chips.push({ key: "streak", text: streakText(f.streak), clear: () => set({ streak: null }) });
  if (f.top) chips.push({ key: "top", text: `Top ${f.top} by rank`, clear: () => set({ top: null }) });
  for (const [key, t] of Object.entries(f.cols)) {
    if (!live(t)) continue;
    const label = headerColumns(table).find((c) => c.key === key)?.label ?? key;
    chips.push({ key: `col:${key}`, text: `${label} ${thrText(t)}`, clear: () => setCol(key, null) });
  }

  return (
    // a hand on the bar: a long board's other rows are made meanwhile, so they are there when the first letter is typed
    <div className="lbf" role="search" aria-label="Filter this leaderboard" onFocusCapture={() => needRows(table)}>
      <div className="lbf-bar">
        <span className="lbf-search">
          <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.4" aria-hidden="true"><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5" /></svg>
          <input type="search" placeholder="Search strategy" aria-label="Search strategy" value={f.q} onChange={(e) => set({ q: e.target.value })} />
        </span>
        <select className={`lbf-sel${f.perf !== "all" ? " on" : ""}`} aria-label="Performance" value={f.perf}
          title="By net P&L over the date range (All time: the table's Net P&L column); No trades: no closed trade in the range"
          onChange={(e) => set({ perf: e.target.value as Perf })}>
          {PERF.map(([k, label]) => <option key={k} value={k}>{k === "all" ? "Performance" : label}</option>)}
        </select>
        <span className="lbf-field">
          <select className={`lbf-sel${rg ? " on" : ""}`} aria-label="Date range" value={f.range}
            title="The figures every filter reads, recalculated over these days (IST) from each strategy's day-by-day record"
            onChange={(e) => set({ range: e.target.value as RangeKey, ...(e.target.value === "custom" && !f.from ? { from: addDays(istToday(), -6), to: istToday() } : {}) })}>
            {RANGES.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
          </select>
          {f.range === "custom" && (
            <span className="lbf-custom">
              <input type="date" className="lbf-num lbf-date" aria-label="From" value={f.from} onChange={(e) => set({ from: e.target.value })} />
              <input type="date" className="lbf-num lbf-date" aria-label="To" value={f.to} onChange={(e) => set({ to: e.target.value })} />
            </span>
          )}
        </span>
        {MAIN_METRICS.map(metricSelect)}
        <select className={`lbf-sel lbf-streak${f.streak ? " on" : ""}`} aria-label="Winning streak" value={f.streak ?? ""}
          title="The strategies whose latest N days in Daily performance (the days with a closed trade) were all in profit: green for the last N day boxes, the latest included. It reads the whole day-by-day record, whatever the date range."
          onChange={(e) => set({ streak: e.target.value ? Number(e.target.value) : null })}>
          <option value="">Winning streak: any</option>
          {STREAKS.map((s) => <option key={s} value={s}>{streakText(s)}</option>)}
        </select>
        <select className={`lbf-sel${f.top ? " on" : ""}`} aria-label="Top rank" value={f.top ?? ""}
          title="The strategies ranked 1 to N by the table's Rank column (its order on the page when it has none)"
          onChange={(e) => set({ top: e.target.value ? Number(e.target.value) : null })}>
          <option value="">Top rank</option>
          {TOPS.map((t) => <option key={t} value={t}>{`Top ${t}`}</option>)}
        </select>
        <span className="lbf-more-wrap" ref={moreRef}>
          <button type="button" className={`lbf-btn${more ? " open" : ""}${MORE_METRICS.some((k) => f.m[k]) || Object.keys(f.cols).length ? " on" : ""}`}
            aria-expanded={!!more} onClick={(e) => {
              const r = e.currentTarget.getBoundingClientRect();
              setMore(more ? false : r.left + 570 > window.innerWidth ? "r" : "l");
            }}>
            <svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" aria-hidden="true"><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></svg>
            More filters
          </button>
          {more && (
            <div className={`lbf-more${more === "r" ? " lbf-right" : ""}`} role="dialog" aria-label="More filters">
              <div className="lbf-more-grid">{MORE_METRICS.map(metricSelect)}</div>
              <p className="lbf-hint">Every column head has its own filter too (the small funnel): greater / less than, between, has a value or not.</p>
              <div className="lbf-sets">
                <b>Saved filter sets</b>
                <SaveSet disabled={!n} onSave={(name) => {
                  const next = [...sets.filter((s) => s.name !== name), { name, f }].slice(-30);
                  setSets(next);
                  writeJson(setsKey, next);
                }} />
                {sets.length ? sets.map((s) => (
                  <span key={s.name} className="lbf-set">
                    <button type="button" className="lbf-link" onClick={() => { setF(validF(s.f) ?? EMPTY); setMore(false); }}>{s.name}</button>
                    <button type="button" className="lbf-x" aria-label={`Delete ${s.name}`} onClick={() => {
                      const next = sets.filter((x) => x.name !== s.name);
                      setSets(next);
                      writeJson(setsKey, next.length ? next : null);
                    }}>×</button>
                  </span>
                )) : <span className="lbf-hint">None yet: set some filters, name them, Save. They are kept in this browser, for this page.</span>}
              </div>
              <p className="lbf-hint">
                All time: each filter reads the table&apos;s own column where it has one. A date range: every figure is recalculated from the
                strategy&apos;s day-by-day record over those days. Win rate counts trades; Winning days % counts days.
              </p>
            </div>
          )}
        </span>
        <button type="button" className="lbf-btn" onClick={reset} disabled={!n}>Reset</button>
        {canExport && hasSource && (
          <button type="button" className="lbf-btn lbf-export" title="Export this leaderboard's data: Excel, CSV or JSON"
            onClick={() => whenDrawn(table, () => { const ctx = exportContext(); if (ctx) openExport(ctx); })}>
            <DownloadIcon size={13} /> Export
          </button>
        )}
      </div>
      <div className="lbf-status">
        <span className="lbf-count">
          {n ? <>Showing <b>{stats.shown}</b> of {stats.total} {stats.total === 1 ? "strategy" : "strategies"}</> : <>{stats.total} {stats.total === 1 ? "strategy" : "strategies"}</>}
          {stats.loading ? <> · {stats.loading} still reading their daily record</> : null}
        </span>
        {chips.map((c) => (
          <span key={c.key} className="lbf-chip">
            {c.text}
            <button type="button" aria-label={`Remove ${c.text}`} onClick={c.clear}>×</button>
          </span>
        ))}
        {chips.length > 1 && <button type="button" className="lbf-link" onClick={reset}>Clear all</button>}
        {f.range === "custom" && !rg && <span className="lbf-hint">Pick both days of the custom range.</span>}
      </div>
      {stats.period && (
        <div className="lbf-period">
          {stats.period.from === stats.period.to ? dayWords(stats.period.from) : `${dayWords(stats.period.from)} – ${dayWords(stats.period.to)}`}
          {": "}{stats.period.traded} of the {stats.shown} shown traded · net P&amp;L of their closed trades {money(stats.period.net)}
          {stats.period.days ? ` · ${Math.round((100 * stats.period.up) / stats.period.days)}% of their ${stats.period.days} trading days in profit` : ""}
        </div>
      )}
      {pop && createPortal(
        <ColFilter pop={pop} value={f.cols[pop.key] ?? null} onApply={(t) => { setCol(pop.key, t); setPop(null); }} onClose={() => setPop(null)} />,
        document.body,
      )}
    </div>
  );
}

function SaveSet({ disabled, onSave }: { disabled: boolean; onSave: (name: string) => void }) {
  const [name, setName] = useState("");
  return (
    <span className="lbf-save">
      <input className="lbf-num lbf-name" placeholder="Name these filters" value={name} maxLength={40} aria-label="Filter set name"
        onChange={(e) => setName(e.target.value)} onKeyDown={(e) => { if (e.key === "Enter" && name.trim() && !disabled) { onSave(name.trim()); setName(""); } }} />
      <button type="button" className="lbf-btn" disabled={disabled || !name.trim()} title={disabled ? "Set a filter first" : undefined}
        onClick={() => { onSave(name.trim()); setName(""); }}>Save</button>
    </span>
  );
}

/** A column's Excel-style filter. */
function ColFilter({ pop, value, onApply, onClose }: { pop: ColPop; value: Thr | null; onApply: (t: Thr | null) => void; onClose: () => void }) {
  const [op, setOp] = useState<Op>(value?.op ?? (pop.numeric ? "gt" : "contains"));
  const [a, setA] = useState(value?.a != null ? String(value.a) : "");
  const [b, setB] = useState(value?.b != null ? String(value.b) : "");
  const [s, setS] = useState(value?.s ?? "");
  const needsA = pop.numeric && !["has", "missing"].includes(op);
  const needsS = !pop.numeric && (op === "contains" || op === "ncontains");
  const ok = (!needsA || a.trim() !== "") && (op !== "between" || b.trim() !== "") && (!needsS || s.trim() !== "");
  const apply = () => {
    if (!ok) return;
    onApply(pop.numeric ? { op, a: needsA ? Number(a) : undefined, b: op === "between" ? Number(b) : undefined } : { op, s: needsS ? s.trim() : undefined });
  };
  return (
    <div className="lbf-pop" style={{ left: Math.max(8, pop.x), top: pop.y }} role="dialog" aria-label={`Filter ${pop.label}`}
      onKeyDown={(e) => { if (e.key === "Enter") apply(); }}>
      <b className="lbf-pop-h">{pop.label}</b>
      <select className="lbf-sel" value={op} onChange={(e) => setOp(e.target.value as Op)} aria-label="Condition" autoFocus>
        {pop.numeric ? (<>
          <option value="gt">greater than (&gt;)</option><option value="gte">at least (≥)</option><option value="lt">less than (&lt;)</option>
          <option value="lte">at most (≤)</option><option value="eq">equal to (=)</option><option value="between">between</option>
          <option value="has">has a value</option><option value="missing">no value (— or N/A)</option>
        </>) : (<>
          <option value="contains">contains</option><option value="ncontains">does not contain</option>
          <option value="has">has a value</option><option value="missing">no value (— or N/A)</option>
        </>)}
      </select>
      {needsA && (
        <span className="lbf-pop-row">
          <input className="lbf-num" type="number" step="any" value={a} onChange={(e) => setA(e.target.value)} aria-label="Value" placeholder="value" />
          {op === "between" && <><span>and</span><input className="lbf-num" type="number" step="any" value={b} onChange={(e) => setB(e.target.value)} aria-label="Upper value" placeholder="value" /></>}
        </span>
      )}
      {needsS && <input className="lbf-num" value={s} onChange={(e) => setS(e.target.value)} aria-label="Text" placeholder="text" />}
      {pop.numeric && <span className="lbf-hint">As the column shows it: ₹, $, % and L / Cr are read as numbers (₹1.2L = 120000; 12.5% = 12.5).</span>}
      <span className="lbf-pop-row lbf-pop-act">
        <button type="button" className="lbf-link" onClick={() => onApply(null)} disabled={!value}>Clear</button>
        <button type="button" className="lbf-btn" onClick={onClose}>Cancel</button>
        <button type="button" className="lbf-btn lbf-apply" onClick={apply} disabled={!ok}>Apply</button>
      </span>
    </div>
  );
}

// ── the manager: finds the leaderboards and gives each its bar ──────────────────────────────────────────────────────

/** Where the bar goes: before the table's scroll box (and the top scroll strip above it, when there is one). */
function anchorOf(t: HTMLTableElement): HTMLElement {
  let el: HTMLElement = t;
  for (let i = 0; i < 4; i += 1) {
    const p = el.parentElement;
    if (!p || p.tagName === "MAIN" || p.tagName === "BODY" || p.childElementCount !== 1) break;
    el = p;
  }
  const prev = el.previousElementSibling as HTMLElement | null;
  if (prev && prev.getAttribute("aria-hidden") === "true" && prev.childElementCount === 1
    && (prev.firstElementChild as HTMLElement | null)?.style.height === "1px") return prev;
  return el;
}

/** `full`: a leaderboard, with the filter bar; `tick`: its rows can be ticked and seen together (Together.tsx, 26 Dec 2026).
 *  A strategy table without daily boxes can have the second alone. */
type Entry = { t: HTMLTableElement; host: HTMLElement; key: number; full: boolean; tick: boolean };

export default function LeaderboardTools() {
  const [list, setList] = useState<Entry[]>([]);
  useEffect(() => {
    const known = new Map<HTMLTableElement, Entry>();
    const notLb = new WeakMap<HTMLTableElement, string>();
    let seq = 0;
    let raf = 0;
    const scan = () => {
      raf = 0;
      let changed = false;
      for (const [t, e] of known) {
        const full = t.isConnected && isLeaderboard(t), tick = t.isConnected && canTick(t);
        if (!full && !tick) {
          e.host.remove();
          known.delete(t);
          changed = true;
        } else if (full !== e.full || tick !== e.tick) {
          known.set(t, { ...e, full, tick });
          changed = true;
        }
      }
      document.querySelectorAll<HTMLTableElement>("table").forEach((t) => {
        if (known.has(t)) return;
        const sig = `${t.tHead?.rows[0]?.cells.length ?? 0}:${t.tHead?.textContent?.length ?? 0}`;
        const tick = canTick(t);
        if (!tick && notLb.get(t) === sig) return;
        const full = isLeaderboard(t);
        if (!full) notLb.set(t, sig);
        if (!full && !tick) return;
        const host = document.createElement("div");
        host.className = "lbf-host";
        host.setAttribute("data-lbf-host", "");
        seq += 1;
        known.set(t, { t, host, key: seq, full, tick });
        changed = true;
      });
      // keep each bar right above its table (a re-render can move what is around it)
      for (const [t, e] of known) {
        const a = anchorOf(t);
        if (a.parentElement && (e.host.parentElement !== a.parentElement || e.host.nextElementSibling !== a)) {
          a.parentElement.insertBefore(e.host, a);
        }
      }
      if (changed) setList([...known.values()]);
    };
    const mo = new MutationObserver((ms) => {
      // the bars' own changes are not a reason to look again
      if (ms.every((m) => (m.target instanceof Element && m.target.closest("[data-lbf-host], .lbf-pop")))) return;
      if (!raf) raf = window.requestAnimationFrame(scan);
    });
    mo.observe(document.body, { childList: true, subtree: true });
    scan();
    return () => {
      mo.disconnect();
      if (raf) window.cancelAnimationFrame(raf);
      for (const e of known.values()) e.host.remove();
    };
  }, []);
  return (<>
    {list.map((e) => createPortal(<>
      {e.full ? <Toolbar table={e.t} /> : null}
      {e.tick ? <TickTogether table={e.t} nameOf={moduleName} /> : null}
    </>, e.host, String(e.key)))}
    <TogetherBar />
    <style jsx global>{`
      tr[data-lbf-hide] { display: none !important; }
      table[data-lb-window] > tbody > tr:not([data-lb-on]) { display: none; }
      .lbf-host { margin: 0 0 10px; }
      .lbf { display: flex; flex-direction: column; gap: 6px; font-size: 12px; }
      .lbf-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; }
      .lbf-search { display: inline-flex; align-items: center; gap: 6px; padding: 0 9px; height: 30px; border: 1px solid var(--panel-border);
        border-radius: 8px; background: var(--canvas-soft); color: var(--text-muted); }
      .lbf-search input { border: 0; outline: none; background: transparent; color: var(--text); font-size: 12px; width: 122px; }
      .lbf-search:focus-within { border-color: var(--purple); }
      .lbf-field { display: inline-flex; align-items: center; gap: 4px; }
      .lbf-sel { height: 30px; padding: 0 4px; border: 1px solid var(--panel-border); border-radius: 8px; background: var(--canvas-soft);
        color: var(--text-muted); font-size: 11.5px; font-weight: 700; cursor: pointer; max-width: 170px; }
      .lbf-sel.on { color: var(--purple); border-color: var(--purple); background: var(--purple-dim); }
      .lbf-sel.lbf-streak { max-width: 200px; }
      .lbf-sel:focus-visible, .lbf-btn:focus-visible, .lbf-num:focus-visible { outline: 2px solid var(--purple); outline-offset: 1px; }
      .lbf-op { max-width: 86px; }
      .lbf-custom { display: inline-flex; align-items: center; gap: 4px; }
      .lbf-num { height: 30px; width: 78px; padding: 0 7px; border: 1px solid var(--panel-border); border-radius: 8px; background: var(--panel);
        color: var(--text); font-size: 12px; }
      .lbf-date { width: 136px; }
      .lbf-name { width: 170px; }
      .lbf-btn { display: inline-flex; align-items: center; gap: 5px; height: 30px; padding: 0 10px; border: 1px solid var(--panel-border); border-radius: 8px;
        background: var(--canvas-soft); color: var(--text-muted); font-size: 12px; font-weight: 700; cursor: pointer; white-space: nowrap; }
      .lbf-btn:hover:not(:disabled) { border-color: var(--panel-border-hover); color: var(--text); }
      .lbf-btn:disabled { opacity: .5; cursor: default; }
      .lbf-btn.on, .lbf-btn.open { color: var(--purple); border-color: var(--purple); }
      .lbf-export { margin-left: auto; background: var(--brand-solid); border-color: var(--brand-solid); color: var(--on-brand); }
      .lbf-export:hover:not(:disabled) { color: var(--on-brand); filter: brightness(1.1); }
      .lbf-apply { background: var(--brand-solid); border-color: var(--brand-solid); color: var(--on-brand); }
      .lbf-apply:hover:not(:disabled) { color: var(--on-brand); }
      .lbf-more-wrap { position: relative; }
      .lbf-more { position: absolute; z-index: 60; top: 36px; left: 0; width: min(560px, 86vw); padding: 12px; border: 1px solid var(--panel-border);
        border-radius: 12px; background: var(--panel); box-shadow: var(--shadow-lg); display: flex; flex-direction: column; gap: 10px; }
      .lbf-more.lbf-right { left: auto; right: 0; }
      .lbf-more-grid { display: flex; flex-wrap: wrap; gap: 6px; }
      .lbf-sets { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; padding-top: 8px; border-top: 1px solid var(--panel-border); }
      .lbf-sets > b { width: 100%; font-size: 11px; text-transform: uppercase; letter-spacing: .05em; color: var(--text-faint); }
      .lbf-save { display: inline-flex; gap: 6px; }
      .lbf-set { display: inline-flex; align-items: center; gap: 2px; padding: 2px 4px 2px 8px; border: 1px solid var(--panel-border); border-radius: 99px; background: var(--canvas-soft); }
      .lbf-x { border: 0; background: none; color: var(--text-muted); font-size: 15px; line-height: 1; cursor: pointer; padding: 0 4px; }
      .lbf-hint { margin: 0; font-size: 11px; color: var(--text-faint); line-height: 1.4; }
      .lbf-link { border: 0; background: none; padding: 0 2px; color: var(--purple); font-weight: 700; font-size: 12px; cursor: pointer; }
      .lbf-link:disabled { color: var(--text-faint); cursor: default; }
      .lbf-status { display: flex; flex-wrap: wrap; align-items: center; gap: 6px; min-height: 18px; }
      .lbf-count { color: var(--text-muted); }
      .lbf-count b { color: var(--text); }
      .lbf-chip { display: inline-flex; align-items: center; gap: 2px; padding: 1px 2px 1px 9px; border-radius: 99px; border: 1px solid var(--purple);
        background: var(--purple-dim); color: var(--purple); font-weight: 700; font-size: 11.5px; }
      .lbf-chip button { border: 0; background: none; color: inherit; font-size: 14px; line-height: 1; cursor: pointer; padding: 0 5px; }
      .lbf-period { font-size: 11.5px; color: var(--text-muted); }
      .lbf-colbtn { display: inline-flex; align-items: center; justify-content: center; width: 16px; height: 16px; margin-left: 3px; padding: 0;
        border: 0; border-radius: 4px; background: transparent; color: var(--text-faint); opacity: .55; cursor: pointer; vertical-align: middle; }
      .lbf-colbtn:hover { opacity: 1; background: var(--canvas-soft); color: var(--text); }
      .lbf-colbtn.on { opacity: 1; color: var(--on-brand); background: var(--brand-solid); }
      .lbf-dl { display: inline-flex; align-items: center; justify-content: center; vertical-align: middle; width: 24px; height: 22px; margin: 5px 0 0 5px;
        padding: 0; border-radius: 7px; border: 1px solid var(--panel-border); background: var(--canvas-soft); color: var(--text-muted); cursor: pointer; }
      .lbf-dl:hover { border-color: var(--panel-border-hover); color: var(--text); }
      .lbf-pop { position: fixed; z-index: 1150; width: 270px; padding: 12px; border: 1px solid var(--panel-border); border-radius: 12px;
        background: var(--panel); color: var(--text); box-shadow: var(--shadow-lg); display: flex; flex-direction: column; gap: 8px; font-size: 12px; }
      .lbf-pop-h { font-size: 12.5px; }
      .lbf-pop .lbf-sel { max-width: none; width: 100%; }
      .lbf-pop-row { display: flex; align-items: center; gap: 6px; }
      .lbf-pop .lbf-num { flex: 1; width: auto; }
      .lbf-pop-act { justify-content: flex-end; }
      .lbf-pop-act .lbf-link { margin-right: auto; }
    `}</style>
  </>);
}
