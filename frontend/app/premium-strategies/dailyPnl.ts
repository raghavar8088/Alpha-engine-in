// Day-by-day P&L of one Premium Strategies paper account (1 Dec 2026, the owner's layout): each trading day's closed
// trades and net P&L after costs, its return on the account's FIXED capital (₹10 lakh, no compounding), the running
// total, and the whole record's figures - win rates, best and worst day, peak, day-end drawdown, a straight-line
// projection and the current run of days. Pure: the page fetches the account's trades and hands them in.
//
// A day is the trade's own session date (`date`, as the desk's ledger and equity curve book it): the days here add up
// to the account's realised P&L exactly. Open positions are not in any day; they are reported beside it. A skipped
// signal is not a trade.

export type DbdTrade = {
  date: string; pnl?: number | null; open?: boolean; skip?: string | null; mkt?: string; sealed?: boolean;
  // shown in the trade history (View all details)
  id?: string; sym?: string; side?: number; qty?: number | null; entry?: number | null; exit?: number | null;
  last?: number | null; entry_t?: number | null; exit_t?: number | null; reason?: string | null;
  // a backtest's facts (25 Dec 2026, the Gold BACKTESTING module), each a column of the trade history only where a trade has
  // it. Their own names on purpose: the desk's trades carry `stop` and `target`, which those pages do not list.
  stopPx?: number | null; targetPx?: number | null;
  heldSec?: number | null;     // how long it was held
  netPct?: number | null;      // its net result, % of the position
  costPct?: number | null;     // of that, fees and funding (positive = paid)
  moneyAfter?: number | null;  // the money in the account after it
};

/** How a trade left, in words (the desk's reason codes; the same words as the paper desk's tables). */
export const REASON_LABEL: Record<string, string> = { stop: "Stop", stop_gap: "Stop (gap)", be_stop: "Breakeven stop",
  target: "Target", time: "Session end", exit_signal: "Exit signal", vwap_trail: "VWAP trail", open: "Open",
  trail_stop: "Trailing stop", flip: "Trend flip", tp_close: "Take-profit close", next_open: "Next open" };

export type DbdDay = {
  date: string; trades: number; wins: number; losses: number; pnl: number;
  ret: number;          // % of the fixed capital
  cum: number;          // net P&L from the start through this day
  provisional: boolean; // holds a trade whose session's bars are not final yet
};

export type DbdResult = {
  capital: number; days: DbdDay[]; first: string | null; last: string | null;
  trades: number; wins: number; losses: number; flat: number; winRate: number | null;
  total: number; totalRet: number; avgDay: number | null; avgDayRet: number | null;
  upDays: number; downDays: number; flatDays: number; dayWinRate: number | null;
  best: DbdDay | null; worst: DbdDay | null;
  peak: number; peakDate: string | null;      // highest running total (0 = never above the start)
  maxDd: number; maxDdPct: number;            // deepest fall from a day-end high (the start counts as one)
  streak: { kind: "up" | "down" | "flat"; days: number; pnl: number } | null;   // the current run, newest day back
  givenBack: number; givenBackPct: number | null;   // peak minus now, and as a share of the peak
  projection: { days: number; pnl: number; ret: number }[];
  open: number; openPnl: number;
};

export const HORIZONS = [1, 5, 20, 22, 250];

export function analyse(trades: DbdTrade[], capital: number, mkt?: string | null): DbdResult {
  const by = new Map<string, DbdDay>();
  let open = 0, openPnl = 0;
  for (const t of trades) {
    if (t.skip) continue;
    if (mkt && t.mkt !== mkt) continue;
    if (t.open) { open += 1; openPnl += t.pnl ?? 0; continue; }
    if (!t.date) continue;
    const d = by.get(t.date) ?? { date: t.date, trades: 0, wins: 0, losses: 0, pnl: 0, ret: 0, cum: 0, provisional: false };
    const p = t.pnl ?? 0;
    d.trades += 1;
    if (p > 0) d.wins += 1; else if (p < 0) d.losses += 1;
    d.pnl += p;
    if (t.sealed === false) d.provisional = true;
    by.set(t.date, d);
  }
  const days = [...by.values()].sort((a, b) => a.date.localeCompare(b.date));
  let cum = 0, peak = 0, peakDate: string | null = null, hi = 0, maxDd = 0;
  for (const d of days) {
    cum += d.pnl;
    d.cum = cum;
    d.ret = capital ? (100 * d.pnl) / capital : 0;
    if (cum > peak) { peak = cum; peakDate = d.date; }
    hi = Math.max(hi, cum);
    maxDd = Math.max(maxDd, hi - cum);
  }
  const n = days.length;
  const tradesN = days.reduce((s, d) => s + d.trades, 0);
  const wins = days.reduce((s, d) => s + d.wins, 0);
  const losses = days.reduce((s, d) => s + d.losses, 0);
  const upDays = days.filter((d) => d.pnl > 0).length;
  const downDays = days.filter((d) => d.pnl < 0).length;
  const best = n ? days.reduce((a, b) => (b.pnl > a.pnl ? b : a)) : null;
  const worst = n ? days.reduce((a, b) => (b.pnl < a.pnl ? b : a)) : null;
  const avgDay = n ? cum / n : null;
  const avgDayRet = n && capital ? (100 * cum) / capital / n : null;
  let streak: DbdResult["streak"] = null;
  if (n) {
    const kindOf = (p: number) => (p > 0 ? "up" : p < 0 ? "down" : "flat") as "up" | "down" | "flat";
    const kind = kindOf(days[n - 1].pnl);
    let k = 0, s = 0;
    for (let i = n - 1; i >= 0 && kindOf(days[i].pnl) === kind; i--) { k += 1; s += days[i].pnl; }
    streak = { kind, days: k, pnl: s };
  }
  return {
    capital, days, first: n ? days[0].date : null, last: n ? days[n - 1].date : null,
    trades: tradesN, wins, losses, flat: tradesN - wins - losses, winRate: tradesN ? (100 * wins) / tradesN : null,
    total: cum, totalRet: capital ? (100 * cum) / capital : 0, avgDay, avgDayRet,
    upDays, downDays, flatDays: n - upDays - downDays, dayWinRate: n ? (100 * upDays) / n : null,
    best, worst, peak, peakDate, maxDd, maxDdPct: capital ? (100 * maxDd) / capital : 0,
    streak, givenBack: peak - cum, givenBackPct: peak > 0 ? (100 * (peak - cum)) / peak : null,
    projection: avgDay == null ? [] : HORIZONS.map((h) => ({ days: h, pnl: avgDay * h, ret: capital ? (100 * avgDay * h) / capital : 0 })),
    open, openPnl,
  };
}
