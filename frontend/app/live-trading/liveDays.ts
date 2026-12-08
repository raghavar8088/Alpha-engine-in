// The Live Trading desk's days (5 Dec 2026, the owner's ask: the Premium Strategies / Delta daily boxes, win and loss
// days, calendar and View all details on this desk, for the whole desk and for each strategy it copies).
//
// No new backend: the desk's own rows. A day is the IST day a real trade CLOSED (`closed_on`, the close time for older
// rows), as the "Daily P&L and ROI" table and the Trade history count it, and its P&L is the net after Angel's charges
// (`realized_pnl`). So the whole desk's boxes equal that table, and a strategy's boxes add up to its Net P&L.
import type { LiveTradingClosedPosition, LiveTradingDay, LiveTradingOpenPosition } from "../../lib/api";
import { analyse, type DbdTrade } from "../premium-strategies/dailyPnl";
import type { StripDay } from "../premium-strategies/dailyStrip";

const secs = (iso: string | null | undefined): number | null => {
  const t = iso ? Date.parse(iso) : NaN;
  return Number.isNaN(t) ? null : t / 1000;
};
/** The IST day a closed trade closed on: the engine's `closed_on`, or older rows' close time in IST. */
export const closedDay = (t: LiveTradingClosedPosition): string => {
  if (t.closed_on) return t.closed_on;
  const s = secs(t.closed_at);
  return s == null ? "" : new Date((s + 19800) * 1000).toISOString().slice(0, 10);
};

/** The strategy an open position belongs to: its id when the row carries one, else the code its name starts with. */
export const openStrategy = (p: LiveTradingOpenPosition): string =>
  (p as LiveTradingOpenPosition & { strategy_id?: string }).strategy_id ?? p.strategy_name.split(" · ")[0];

/** Real trades as View all details reads them: each closed one on the IST day it closed with its net P&L; an open one
 *  with its P&L now (it counts in no day). Newest first. */
export function toDbd(closed: LiveTradingClosedPosition[], open: LiveTradingOpenPosition[] = []): DbdTrade[] {
  const shut: DbdTrade[] = closed.map((t) => ({
    id: t.position_id, date: closedDay(t), pnl: t.realized_pnl ?? 0, sym: t.symbol, side: t.side === "SELL" ? -1 : 1,
    qty: t.qty, entry: t.entry_fill_price ?? t.entry_price, exit: t.exit_fill_price ?? t.exit_price,
    entry_t: secs(t.opened_at), exit_t: secs(t.closed_at), reason: t.exit_reason,
  }));
  const live: DbdTrade[] = open.map((p) => ({
    id: p.position_id, date: "", open: true, pnl: p.unrealized_pnl ?? 0, sym: p.symbol, side: p.side === "SELL" ? -1 : 1,
    qty: p.qty, entry: p.entry_price, last: p.ltp,
    entry_t: secs((p as LiveTradingOpenPosition & { opened_at?: string | null }).opened_at),
  }));
  return [...live, ...shut.sort((a, b) => (b.exit_t ?? 0) - (a.exit_t ?? 0))];
}

/** Days, oldest first, from real trades (open ones count in no day). */
export const stripOf = (trades: DbdTrade[]): StripDay[] =>
  analyse(trades, 1).days.map((d) => ({ date: d.date, pnl: d.pnl, trades: d.trades, wins: d.wins }));

/** Each strategy's days, by strategy id. */
export function daysByStrategy(closed: LiveTradingClosedPosition[]): Record<string, StripDay[]> {
  const by: Record<string, LiveTradingClosedPosition[]> = {};
  closed.forEach((t) => { (by[t.strategy_id] = by[t.strategy_id] ?? []).push(t); });
  const out: Record<string, StripDay[]> = {};
  Object.entries(by).forEach(([id, ts]) => { out[id] = stripOf(toDbd(ts)); });
  return out;
}

/** The whole desk's days from its "Daily P&L and ROI" rows (newest first from the API), oldest first. */
export const deskDays = (daily: LiveTradingDay[]): StripDay[] =>
  [...daily].sort((a, b) => a.date.localeCompare(b.date)).map((d) => ({ date: d.date, pnl: d.realized_pnl, trades: d.trades }));
