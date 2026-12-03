// The Bull-Run paper desk's records in the shapes the Delta Exchange Live Trading page uses (4 Dec 2026, the owner:
// "these features, for this paper trading desk"): every exit as a closed trade (target 1 sells half, target 2 or the
// stop the rest), each open position beside them, the days by the IST day a trade closed, and the desk's results.
// Pure: the tab fetches the book (GET /api/fundamentals/bull-run/paper) and hands it in.
import type { DbdTrade } from "../premium-strategies/dailyPnl";
import type { StripDay } from "../premium-strategies/dailyStrip";
import { tradingDays } from "../premium-strategies/tradingDays";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
type Any = any;

export const rupee = (v: unknown, signed = false) => (typeof v === "number" && Number.isFinite(v)
  ? `${v < 0 ? "−" : signed && v > 0 ? "+" : ""}₹${Math.abs(v).toLocaleString("en-IN", { maximumFractionDigits: 0 })}` : "—");
const epoch = (iso?: string | null) => (iso ? Math.floor(Date.parse(iso) / 1000) : null);
export const istToday = () => new Date(Date.now() + 19800000).toISOString().slice(0, 10);
const daysBetween = (a?: string | null, b?: string | null) =>
  a && b ? Math.round((Date.parse(`${b}T00:00:00Z`) - Date.parse(`${a}T00:00:00Z`)) / 86400000) : null;

/** Every closed trade (each exit) and every open position, newest first, as View all details reads trades. */
export function paperTrades(book: Any): DbdTrade[] {
  const out: DbdTrade[] = [];
  for (const p of [...(book?.open ?? []), ...(book?.closed ?? [])]) {
    (p.exits ?? []).forEach((e: Any, i: number) => {
      out.push({ id: `${p._id}-${i}`, date: e.day, pnl: e.pnl ?? 0, mkt: "NSE", sym: p.sym, side: 1, qty: e.qty,
        entry: p.entry_px, exit: e.px, entry_t: epoch(p.entry_at), exit_t: epoch(e.at), reason: e.reason });
    });
    if (p.status === "OPEN" && (p.qty_open ?? 0) > 0) {
      out.push({ id: `${p._id}-open`, date: p.entry_day, open: true, pnl: p.unrealized ?? 0, mkt: "NSE", sym: p.sym, side: 1,
        qty: p.qty_open, entry: p.entry_px, last: p.last_px, entry_t: epoch(p.entry_at), reason: null });
    }
  }
  return out.sort((a, b) => (b.exit_t ?? b.entry_t ?? 0) - (a.exit_t ?? a.entry_t ?? 0));
}

/** One day per IST day a trade closed: its net P&L after charges and how many trades closed. */
export function paperDays(trades: DbdTrade[]): StripDay[] {
  const by = new Map<string, StripDay>();
  for (const t of trades) {
    if (t.open || !t.date) continue;
    const d = by.get(t.date) ?? { date: t.date, pnl: 0, trades: 0 };
    d.pnl += t.pnl ?? 0;
    d.trades = (d.trades ?? 0) + 1;
    by.set(t.date, d);
  }
  return [...by.values()].sort((a, b) => a.date.localeCompare(b.date));
}

/** The most capital the desk held at one time (Rs 10 lakh a position, less what its exits sold): the Return % basis,
 *  as the Delta desks use the most margin they held at one time. */
export function peakCapital(book: Any): number {
  const ev: { d: string; k: number; v: number }[] = [];
  for (const p of [...(book?.open ?? []), ...(book?.closed ?? [])]) {
    if (!p.entry_day) continue;
    ev.push({ d: p.entry_day, k: 0, v: p.entry_px * p.qty });
    for (const e of p.exits ?? []) ev.push({ d: e.day, k: 1, v: -p.entry_px * e.qty });
  }
  ev.sort((a, b) => a.d.localeCompare(b.d) || a.k - b.k);
  let run = 0, peak = 0;
  for (const e of ev) { run += e.v; peak = Math.max(peak, run); }
  return peak;
}

export type DeskStats = {
  today: number; all: number; closed: number; open: number; openPnl: number; positionsOpen: number; pending: number;
  fees: number; capital: number; first: string | null; tradingDays: number; sessions: number | null;
  totalRet: number | null; avgDayPct: number | null; avgDayRs: number | null; avgTradePct: number | null; avgTradeRs: number | null;
  wins: number; winRate: number | null; pf: number | null; won: number; lost: number; tstat: number | null;
  greenDays: number; bestDay: StripDay | null; worstDay: StripDay | null; maxDd: number;
  bestTrade: number | null; worstTrade: number | null; avgHoldDays: number | null;
};

export function deskStats(book: Any, trades: DbdTrade[], days: StripDay[]): DeskStats {
  const closed = trades.filter((t) => !t.open);
  const open = trades.filter((t) => t.open);
  const pnl = closed.map((t) => t.pnl ?? 0);
  const all = pnl.reduce((a, b) => a + b, 0);
  const n = pnl.length;
  const wins = pnl.filter((x) => x > 0).length;
  const won = pnl.filter((x) => x > 0).reduce((a, b) => a + b, 0);
  const lost = -pnl.filter((x) => x < 0).reduce((a, b) => a + b, 0);
  const mean = n ? all / n : 0;
  const sd = n > 1 ? Math.sqrt(pnl.reduce((a, x) => a + (x - mean) ** 2, 0) / (n - 1)) : 0;
  // worst fall from a high of the closed trades' running total, in the order they closed
  let cum = 0, hi = 0, dd = 0;
  for (const t of [...closed].sort((a, b) => (a.exit_t ?? 0) - (b.exit_t ?? 0))) {
    cum += t.pnl ?? 0;
    hi = Math.max(hi, cum);
    dd = Math.max(dd, hi - cum);
  }
  const capital = peakCapital(book);
  const firstEntry = [...(book?.open ?? []), ...(book?.closed ?? [])].map((p: Any) => p.entry_at).filter(Boolean).sort()[0] ?? null;
  const sessions = firstEntry ? tradingDays([{ start: firstEntry, market: "NSE stocks" }]) : null;
  const legRet = closed.map((t) => (t.entry && t.qty ? (100 * (t.pnl ?? 0)) / (t.entry * t.qty) : 0));
  const holds = closed.map((t) => daysBetween(t.entry_t ? new Date((t.entry_t + 19800) * 1000).toISOString().slice(0, 10) : null, t.date))
    .filter((x): x is number => x != null);
  const totalRet = capital > 0 ? (100 * all) / capital : null;
  const today = istToday();
  return {
    today: closed.filter((t) => t.date === today).reduce((a, t) => a + (t.pnl ?? 0), 0),
    all, closed: n, open: open.length, openPnl: open.reduce((a, t) => a + (t.pnl ?? 0), 0),
    positionsOpen: (book?.open ?? []).length, pending: (book?.pending ?? []).length,
    fees: [...(book?.open ?? []), ...(book?.closed ?? [])].reduce((a: number, p: Any) => a + (p.fees ?? 0), 0),
    capital, first: firstEntry ? String(firstEntry).slice(0, 10) : null, tradingDays: days.length, sessions,
    totalRet, avgDayPct: totalRet != null && days.length ? totalRet / days.length : null,
    avgDayRs: days.length ? all / days.length : null,
    avgTradePct: n ? legRet.reduce((a, b) => a + b, 0) / n : null, avgTradeRs: n ? all / n : null,
    wins, winRate: n ? (100 * wins) / n : null, pf: lost > 0 ? won / lost : null, won, lost,
    tstat: n > 1 && sd > 0 ? mean / (sd / Math.sqrt(n)) : null,
    greenDays: days.filter((d) => d.pnl > 1e-9).length,
    bestDay: days.length ? days.reduce((a, b) => (b.pnl > a.pnl ? b : a)) : null,
    worstDay: days.length ? days.reduce((a, b) => (b.pnl < a.pnl ? b : a)) : null,
    maxDd: dd, bestTrade: n ? Math.max(...pnl) : null, worstTrade: n ? Math.min(...pnl) : null,
    avgHoldDays: holds.length ? holds.reduce((a, b) => a + b, 0) / holds.length : null,
  };
}
