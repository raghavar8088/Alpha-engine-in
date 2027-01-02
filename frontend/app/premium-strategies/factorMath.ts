// The sums behind the eight factor columns of the Premium Strategies leaderboards (factors.tsx, 2 Jan 2027), without the page around them: the boards'
// readers use them too, and the script that made the backtests' files (x.bin, v_x.bin).
import type { DbdTrade } from "./dailyPnl";

export type FactorCol = "exp" | "pf" | "t" | "oos" | "dd" | "rdd" | "cons" | "top5";
/** What single trades say beyond their days: the sum of their squared results, and the five biggest winners. */
export type Extra = { sq: number; top: number[] };
export const extraOf = (v: number[]): Extra => ({ sq: v[0], top: v.slice(1) });
export const biggest = (wins: number[]) => wins.sort((a, b) => b - a).slice(0, 5);
export const plusTrade = (x: Extra, pnl: number): Extra => ({ sq: x.sq + pnl * pnl, top: pnl > 0 ? biggest([...x.top, pnl]) : x.top });

export type Day = { date: string; pnl: number };
export type Facts = {
  closed: number;
  /** net P&L of the closed trades; with the open ones */
  realised: number; net: number;
  won: number | null; lost: number | null;
  capital: number | null;
  /** its days with a closed trade, oldest first; null: not read yet */
  days: Day[] | null;
  /** null: not read yet */
  x: Extra | null;
  /** the deepest fall where the table knows it better than the days do: % of the high, or in money */
  ddPct?: number | null; ddMoney?: number | null;
  /** weeks in profit and weeks, where the days are not at hand */
  weeks?: [number, number] | null;
  test?: boolean;
  /** what its out-of-sample days are, where it is neither a paper account nor a backtest */
  where?: string;
  money?: (n: number) => string;
};

/** No t-stat under this many trades, as on the real-money desks (LiveDelta.tsx MIN_T). */
export const MIN_T = 5;
/** Out of sample is the last third of the trading days, as in the rank's own check; it needs three. */
export const PARTS = 3;

const monday = (iso: string) => { const d = Date.parse(`${iso}T00:00:00Z`); return d - ((new Date(d).getUTCDay() + 6) % 7) * 86_400_000; };
export function weeksOf(days: Day[]): [number, number] {
  const by = new Map<number, number>();
  for (const d of days) { const w = monday(d.date); by.set(w, (by.get(w) ?? 0) + d.pnl); }
  return [[...by.values()].filter((p) => p > 0).length, by.size];
}
/** The deepest fall from a day-end high, % of that high (the start counts as one), open trades on the last day: as the rank counts it. */
function fallOf(days: Day[], capital: number, open: number): number {
  let eq = capital, top = capital, dd = 0;
  days.forEach((d, i) => { eq += d.pnl + (i === days.length - 1 ? open : 0); top = Math.max(top, eq); dd = Math.max(dd, (100 * (top - eq)) / top); });
  return dd;
}
export function tStat(n: number, sum: number, sq: number): number | null {
  if (n < MIN_T) return null;
  const mean = sum / n, v = (sq - n * mean * mean) / (n - 1);
  // trades that are all alike leave only rounding dust here
  return v > 1e-9 * (sq / n) ? mean / Math.sqrt(v / n) : null;
}

/** Each figure; undefined: not read yet, null: there is none. */
export function figuresOf(f: Facts) {
  const { closed: n, realised, days } = f, any = n > 0;
  const weeks = !any ? null : f.weeks ?? (days ? weeksOf(days) : undefined);
  const dd = !any ? null : f.ddPct !== undefined ? f.ddPct : f.ddMoney != null ? null : !f.capital ? null : days ? fallOf(days, f.capital, f.net - realised) : undefined;
  const ret = f.capital ? (100 * f.net) / f.capital : null;
  const over = (a: number, b: number) => (b > 1e-9 ? a / b : a > 0 ? Infinity : null);
  const last = days ? Math.ceil(days.length / PARTS) : 0;
  return {
    exp: any ? realised / n : null,
    pf: !any ? null : f.won == null || f.lost == null ? undefined : over(f.won, f.lost),
    t: n < MIN_T ? null : f.x ? tStat(n, realised, f.x.sq) : undefined,
    oos: !any ? null : !days ? undefined : days.length < PARTS ? null : { pnl: days.slice(-last).reduce((s, d) => s + d.pnl, 0), last, of: days.length },
    dd,
    rdd: !any ? null : f.ddMoney != null ? over(f.net, f.ddMoney) : dd === undefined ? undefined : dd == null || ret == null ? null : over(ret, dd),
    cons: weeks,
    top5: n <= 5 ? null : f.x ? realised - f.x.top.reduce((s, p) => s + p, 0) : undefined,
  };
}

export const countTrades = (ts: DbdTrade[], mkt: string | null) => {
  const by = new Map<string, number>();
  let won = 0, lost = 0, realised = 0, n = 0, x: Extra = { sq: 0, top: [] };
  for (const t of ts) {
    if (t.skip || t.open || !t.date || (mkt && t.mkt !== mkt)) continue;
    const p = t.pnl ?? 0;
    by.set(t.date, (by.get(t.date) ?? 0) + p);
    n += 1; realised += p; won += Math.max(p, 0); lost += Math.max(-p, 0); x = plusTrade(x, p);
  }
  return { n, won, lost, realised, x, days: [...by].map(([date, pnl]) => ({ date, pnl })).sort((a, b) => a.date.localeCompare(b.date)) };
};
/** The facts of a finished list of trades (a backtest's rows that hold their own). */
export const factsOfTrades = (ts: DbdTrade[], capital: number, test: boolean): Facts => {
  const { n, ...c } = countTrades(ts, null);
  return { ...c, closed: n, net: c.realised, capital, test };
};

/** A row of a backtest's ready-made file (x.bin, v_x.bin): weeks in profit, weeks, the squares, the biggest winners; empty without a trade. */
export type RawFacts = number[];
export const ofRaw = (r: RawFacts | undefined): { x?: Extra; weeks?: [number, number] } =>
  (r === undefined ? {} : r.length ? { x: extraOf(r.slice(2)), weeks: [r[0], r[1]] } : { x: { sq: 0, top: [] }, weeks: [0, 0] });
