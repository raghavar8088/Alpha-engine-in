// Indian Market Option Live Trading > Top 10 NIFTY Strategies (26 Dec 2026): the data layer of /nifty-top10. PAPER MONEY, read only.
// The ten accounts live on the Premium paper desk (premium-paper-service/nifty_top10.py), so they are read from its own routes; there is
// nothing here that can switch a strategy, size it or send an order.
import { apiFetch } from "./api";
import { T10 } from "./niftyTop10Data";

export const T10_CAPITAL = 50_000;
/** settings.R2K_START_T of the paper desk: Monday 28 Dec 2026, 09:15 IST. Nothing before it is filled in. */
export const T10_START = "2026-12-28T03:45:00Z";

export interface T10Position {
  sym: string; qty: number; entry: number; stop: number | null; target: number | null; last: number; pnl: number; entry_t: number;
  setup: string; value: number;
}

export interface T10Account {
  id: string; capital: number; equity: number; realised: number; unrealised: number; return_pct: number; closed: number; open: number;
  wins: number; win_rate: number | null; max_dd_pct: number; today_pnl: number; updated_at: string; positions: T10Position[];
}

/** The desk writes its times in UTC and the server sends them without saying so ("2026-12-28T04:20:11"): in ms, 0 for none. */
export const utcMs = (s: string | null | undefined) => (s ? Date.parse(/(?:Z|[+-]\d\d:?\d\d)$/i.test(s) ? s : `${s}Z`) || 0 : 0);

/** The ten accounts in their order; null for one the desk has not written yet. A few at a time: the server is small. */
export async function fetchTop10(): Promise<(T10Account | null)[]> {
  const one = async (id: string): Promise<T10Account | null> => {
    try {
      return await apiFetch(`/api/premium-paper/accounts/${id}`);
    } catch (e) {
      if (e instanceof Error && e.message === "No such paper account") return null;
      throw e;
    }
  };
  const out: (T10Account | null)[] = [];
  for (let i = 0; i < T10.length; i += 5) out.push(...(await Promise.all(T10.slice(i, i + 5).map((s) => one(s.id)))));
  return out;
}

export type Cell = { pnl: number; ret: number } | null;
export interface DayRow { day: string; cells: Cell[]; total: { pnl: number; ret: number } }
export interface DayTable { rows: DayRow[]; sum: DayRow; avg: DayRow; up: number; down: number }

/** One row a day: each strategy's profit in rupees and in % of its account that morning, and all ten together. `sum`: % of the money at the
 *  start. `avg`: the plain average of the days' rupees and percentages, days without a trade counted as nothing. */
export function dayTable(days: string[], books: { day: string; pnl: number }[][], capital: number): DayTable {
  const value = books.map(() => capital);
  const rows = days.map((day): DayRow => {
    const before = value.reduce((a, v) => a + v, 0);
    const cells = books.map((b, i): Cell => {
      const t = b.filter((x) => x.day === day);
      if (!t.length) return null;
      const pnl = t.reduce((a, x) => a + x.pnl, 0);
      const ret = value[i] > 0 ? (100 * pnl) / value[i] : 0;
      value[i] += pnl;
      return { pnl, ret };
    });
    const pnl = cells.reduce((a, c) => a + (c?.pnl ?? 0), 0);
    return { day, cells, total: { pnl, ret: before > 0 ? (100 * pnl) / before : 0 } };
  });
  const n = Math.max(rows.length, 1);
  const add = (f: (r: DayRow) => { pnl: number; ret: number } | null, k: "pnl" | "ret") => rows.reduce((a, r) => a + (f(r)?.[k] ?? 0), 0);
  const sum: DayRow = { day: "sum", cells: books.map((_, i) => { const p = add((r) => r.cells[i], "pnl"); return { pnl: p, ret: (100 * p) / capital }; }),
    total: { pnl: add((r) => r.total, "pnl"), ret: (100 * add((r) => r.total, "pnl")) / (capital * Math.max(books.length, 1)) } };
  const avg: DayRow = { day: "avg", cells: books.map((_, i) => ({ pnl: add((r) => r.cells[i], "pnl") / n, ret: add((r) => r.cells[i], "ret") / n })),
    total: { pnl: sum.total.pnl / n, ret: add((r) => r.total, "ret") / n } };
  return { rows, sum, avg, up: rows.filter((r) => r.total.pnl > 0).length, down: rows.filter((r) => r.total.pnl < 0).length };
}
