// The app's paper desks answer with position records of nearly the same shape; here they become the trades that "See
// strategies together" reads (26 Dec 2026), for the strategy tables that have no daily boxes of their own. A trade's day is
// the IST day it closed, its P&L the desk's own figure after costs.
import type { DbdTrade } from "../../app/premium-strategies/dailyPnl";

/* eslint-disable @typescript-eslint/no-explicit-any */
const num = (...xs: any[]): number | null => { for (const x of xs) if (typeof x === "number" && Number.isFinite(x)) return x; return null; };
/** Epoch seconds of an ISO time; one without a zone is UTC, as the backend writes them. */
export function secsOf(iso: string | null | undefined): number | null {
  if (!iso) return null;
  const t = Date.parse(/Z$|[+-]\d\d:?\d\d$/.test(iso) ? iso : `${iso}Z`);
  return Number.isFinite(t) ? t / 1000 : null;
}
export const istDayOf = (sec: number | null) => (sec === null ? "" : new Date((sec + 19800) * 1000).toISOString().slice(0, 10));

export function toTrade(p: any): DbdTrade {
  const open = p.status === "OPEN", out = secsOf(p.closed_at ?? p.exit_at);
  const side = String(p.side ?? "").toUpperCase();
  return { id: p.position_id ?? p.trade_id ?? p.id, open, date: open ? "" : p.closed_on || istDayOf(out),
    pnl: num(open ? p.unrealized_pnl : p.realized_pnl) ?? 0, sym: p.label || p.structure || p.instrument || p.symbol || undefined,
    side: side === "BUY" || side === "LONG" ? 1 : side === "SELL" || side === "SHORT" ? -1 : undefined,
    qty: num(p.units, p.qty), entry: num(p.entry_px, p.credit, p.entry_price), exit: open ? null : num(p.exit_px, p.exit_cost, p.exit_price),
    last: open ? num(p.ltp, p.mark) : null, entry_t: secsOf(p.opened_at ?? p.entry_at), exit_t: open ? null : out, reason: p.exit_reason ?? null };
}
/* eslint-enable @typescript-eslint/no-explicit-any */

const held = new Map<string, { at: number; p: Promise<unknown> }>();
/** One read for all the strategies of an account ticked together: the answer is shared for 20 seconds. */
export function once<T>(key: string, load: () => Promise<T>): Promise<T> {
  const h = held.get(key);
  if (h && Date.now() - h.at < 20000) return h.p as Promise<T>;
  const p = load();
  held.set(key, { at: Date.now(), p });
  p.catch(() => { if (held.get(key)?.p === p) held.delete(key); });
  return p;
}

/** A desk's closed and open positions, one read shared by its strategies. Asked for one status at a time: with "ALL" the
 *  signals it skipped can fill the answer's 500 places before a single trade. */
export function closedAndOpen<P extends { positions: unknown[] }>(path: string, read: (path: string) => Promise<P>): Promise<P["positions"]> {
  return once(path, async () => {
    const [c, o] = await Promise.all((["CLOSED", "OPEN"] as const).map((st) => read(`${path}${path.includes("?") ? "&" : "?"}status=${st}&limit=500`)));
    return [...o.positions, ...c.positions];
  });
}
