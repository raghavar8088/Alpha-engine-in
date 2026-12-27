// The figures of the strategies ticked in a leaderboard, taken together (26 Dec 2026). Pure: Together.tsx hands in each
// row's record (lbRegistry's RowPick) and the trades it has read. A day is the row's own day box; where a table has no
// boxes, the days are worked out from the trades exactly as View all details does (dailyPnl.analyse).
import { analyse, type DbdResult, type DbdTrade } from "../../app/premium-strategies/dailyPnl";
import type { RowPick } from "./lbRegistry";

export type TogDay = { date: string; pnl: number; trades: number; wins: number };
export type Fig = {
  pick: RowPick;
  /** its closed record is known (its days, or its trades) */
  known: boolean;
  days: TogDay[];
  net: number;
  /** null: not known until its trades are read */
  trades: number | null;
  wins: number | null;
  openN: number;
  openPnl: number;
  startedAt: number | null;
  /** its trades add up to something else than its day boxes, or the table */
  differs: boolean;
};

export const codeOf = (p: RowPick) => p.code ?? (p.id.length <= 14 && !/[|_:]/.test(p.id) ? p.id : p.name || p.id);

/** Its name without the short name it is shown beside. */
export function nameOf(p: RowPick): string {
  const code = codeOf(p), n = p.name ?? "";
  return n === code ? "" : n.startsWith(`${code} `) ? n.slice(code.length).replace(/^[\s·:-]+/, "") : n;
}

const done = new WeakMap<DbdTrade[], { a: DbdResult; first: number | null }>();
function readOf(ts: DbdTrade[]) {
  let r = done.get(ts);
  if (!r) {
    let first: number | null = null;
    for (const t of ts) if (!t.skip && t.entry_t && (first === null || t.entry_t < first)) first = t.entry_t;
    r = { a: analyse(ts, 1), first };
    done.set(ts, r);
  }
  return r;
}

export function figOf(pick: RowPick, trades: DbdTrade[] | null | undefined): Fig {
  const r = trades ? readOf(trades) : null;
  const a = r?.a ?? null;
  const own = pick.days ?? null;
  const src = own ?? a?.days ?? [];
  const counted = own ? own.every((d) => d.trades != null && d.wins != null) : !!a;
  // boxes without trade counts take them from the trades of the same day, once read
  const by = !counted && a ? new Map(a.days.map((d) => [d.date, d])) : null;
  const days = src.map((d) => ({ date: d.date, pnl: d.pnl, trades: d.trades ?? by?.get(d.date)?.trades ?? 0,
    wins: d.wins ?? by?.get(d.date)?.wins ?? 0 }));
  const net = days.reduce((s, d) => s + d.pnl, 0);
  const ok = counted || !!by;
  return {
    pick, known: !!own || !!a, days, net,
    trades: ok ? days.reduce((s, d) => s + d.trades, 0) : null, wins: ok ? days.reduce((s, d) => s + d.wins, 0) : null,
    openN: a?.open ?? 0, openPnl: a?.openPnl ?? 0, startedAt: r?.first ?? null,
    differs: !!a && (own || pick.net != null) && Math.abs((own ? net : pick.net!) - a.total) > Math.max(1, 0.002 * Math.abs(a.total)),
  };
}

/** Its closed net P&L as far as the page knows it: its days, else its trades, else the page's own figure. */
export function netOf(pick: RowPick, trades?: DbdTrade[] | null): { net: number; traded: boolean } | null {
  if (pick.days || trades) { const f = figOf(pick, trades); return { net: f.net, traded: f.days.length > 0 }; }
  if (pick.net == null) return null;
  return { net: pick.net, traded: pick.trades != null ? pick.trades > 0 : pick.net !== 0 };
}

export type TogSum = { n: number; known: number; traded: number; net: number; trades: number | null; wins: number | null; openN: number;
  openPnl: number; startedAt: number | null; days: TogDay[]; up: number; down: number; flat: number; best: TogDay | null; worst: TogDay | null;
  /** the deepest fall of the running total from its peak, at day ends */
  fall: number };
export function sumOf(figs: Fig[]): TogSum {
  const s: TogSum = { n: figs.length, known: 0, traded: 0, net: 0, trades: 0, wins: 0, openN: 0, openPnl: 0, startedAt: null, days: [],
    up: 0, down: 0, flat: 0, best: null, worst: null, fall: 0 };
  const by = new Map<string, TogDay>();
  for (const f of figs) {
    if (f.known) s.known += 1;
    if (f.days.length) s.traded += 1;
    s.net += f.net;
    s.trades = s.trades === null || f.trades === null ? null : s.trades + f.trades;
    s.wins = s.wins === null || f.wins === null ? null : s.wins + f.wins;
    s.openN += f.openN; s.openPnl += f.openPnl;
    if (f.startedAt && (s.startedAt === null || f.startedAt < s.startedAt)) s.startedAt = f.startedAt;
    for (const d of f.days) {
      const x = by.get(d.date) ?? { date: d.date, pnl: 0, trades: 0, wins: 0 };
      x.pnl += d.pnl; x.trades += d.trades; x.wins += d.wins;
      by.set(d.date, x);
    }
  }
  s.days = [...by.values()].sort((a, b) => a.date.localeCompare(b.date));
  let run = 0, top = 0;
  for (const d of s.days) {
    if (Math.abs(d.pnl) < 1e-9) s.flat += 1; else if (d.pnl > 0) s.up += 1; else s.down += 1;
    if (!s.best || d.pnl > s.best.pnl) s.best = d;
    if (!s.worst || d.pnl < s.worst.pnl) s.worst = d;
    run += d.pnl;
    top = Math.max(top, run);
    s.fall = Math.min(s.fall, run - top);
  }
  return s;
}

/** What their return is taken on: each one's capital added up, a sum they share counted once. No figure when one that has
 *  traded has none. */
export function capitalOf(figs: Fig[]): { cap: number | null; what: string } {
  let sum = 0, pool = 0, positions = 0, own = 0;
  for (const { pick, days } of figs) {
    const c = pick.capital ?? 0;
    if (!(c > 0)) { if (days.length) return { cap: null, what: "" }; continue; }
    if (pick.capKind === "pool") { pool = Math.max(pool, c); continue; }
    if (pick.capKind === "position") positions += 1; else own += 1;
    sum += c;
  }
  const one = figs.length === 1;
  const what = pool && !sum ? "the one capital they all share"
    : positions && !own ? (one ? "its largest position" : "the largest position of each of them, added up")
      : positions ? "the capital of each of them added up (its largest position where it has no capital of its own)"
        : one ? "its capital" : "the capital of each of them, added up";
  const cap = sum + pool;
  return { cap: cap > 0 ? cap : null, what };
}

/** One trade of the combined list. */
export type TogTrade = { uid: string; pick: RowPick; t: DbdTrade; open: boolean; pnl: number;
  /** the running total after it closed (null while open) */
  run: number | null };

/** Their trades as one list, oldest first by day and then by the time each closed, open ones last. */
export function tradesOf(xs: { pick: RowPick; trades: DbdTrade[] }[]): TogTrade[] {
  const closed: TogTrade[] = [], open: TogTrade[] = [];
  for (const { pick, trades } of xs) trades.forEach((t, i) => {
    if (t.skip || (!t.open && !t.date)) return;
    (t.open ? open : closed).push({ uid: `${pick.id}|${t.id ?? ""}|${i}`, pick, t, open: !!t.open, pnl: t.pnl ?? 0, run: null });
  });
  const at = (x: TogTrade) => x.t.exit_t ?? x.t.entry_t ?? 0;
  closed.sort((a, b) => a.t.date.localeCompare(b.t.date) || at(a) - at(b));
  let run = 0;
  for (const x of closed) { run += x.pnl; x.run = run; }
  open.sort((a, b) => (a.t.entry_t ?? 0) - (b.t.entry_t ?? 0));
  return [...closed, ...open];
}

/** The deepest fall of the running total from its peak, trade by trade; null when a trade's closing time is not recorded. */
export function deepestFall(list: TogTrade[]): number | null {
  let top = 0, dd = 0;
  for (const x of list) {
    if (x.run === null) continue;
    if (!x.t.exit_t) return null;
    top = Math.max(top, x.run);
    dd = Math.min(dd, x.run - top);
  }
  return dd;
}

export type TogDayRow = TogDay & { run: number; up: { code: string; pnl: number } | null; down: { code: string; pnl: number } | null };
/** Each day with the strategy that made the most and the one that lost the most. */
export function dayRows(figs: Fig[], days: TogDay[]): TogDayRow[] {
  const by = new Map<string, { up: TogDayRow["up"]; down: TogDayRow["down"] }>();
  for (const f of figs) for (const d of f.days) {
    const x = by.get(d.date) ?? { up: null, down: null };
    if (d.pnl > 0 && (!x.up || d.pnl > x.up.pnl)) x.up = { code: codeOf(f.pick), pnl: d.pnl };
    if (d.pnl < 0 && (!x.down || d.pnl < x.down.pnl)) x.down = { code: codeOf(f.pick), pnl: d.pnl };
    by.set(d.date, x);
  }
  let run = 0;
  return days.map((d) => { run += d.pnl; return { ...d, run, ...(by.get(d.date) ?? { up: null, down: null }) }; });
}

/** The most net P&L first; those without a closed trade last. */
export const byNet = (a: Fig, b: Fig) => (b.days.length ? b.net : -Infinity) - (a.days.length ? a.net : -Infinity)
  || codeOf(a.pick).localeCompare(codeOf(b.pick), "en", { numeric: true }) || 0;
