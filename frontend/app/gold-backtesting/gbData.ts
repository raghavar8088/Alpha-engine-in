// Gold BACKTESTING (25 Dec 2026): the data of this module's pages and the arithmetic that turns a version's trades into its account.
//
// The files under /gbt/ are static and written by backend/research/delta_bt/gbt_export.py from the saved studies; nothing here is live
// and nothing can place an order. A file holds PAIRS - the trades of one signal under one exit rule - and ROWS: every version is one
// pair, a mask saying which of that pair's trades its filters let through, and the parts its money is split in.
//
// THE MONEY (run): Rs 10 lakh at the start, every result reinvested. A trade's position is the money in the account when it opens x
// leverage / parts, as the Premium paper desk sizes these versions (premium-paper-service/ledger.py walk), and its result is that position
// x the trade's net % (after Delta's fees with GST, the spread, slippage and funding). A trade is booked on the Indian day it closed.

export type StudyId = "own" | "exits" | "first" | "n281";
/** The test window every study shares: 1 Jun - 18 Dec 2026, Delta Exchange's own XAUTUSD. T0 = 1 Jun 2026 00:00 UTC. */
export const T0 = Date.UTC(2026, 5, 1) / 1000;
export const FIRST_DAY = "2026-06-01";
export const LAST_DAY = "2026-12-18";
export const CAPITAL = 1_000_000;
/** Rupees a dollar for the position sizes shown (the desk's own fallback rate); results are in % and do not depend on it. */
export const INR_PER_USD = 94;
const IST = 19800;

export type GbPair = {
  t: number[];   // entry (fill) time: seconds after T0, each as the difference from the trade before it
  d: number[];   // seconds held
  s: string;     // "+" bought / "-" sold, one a trade
  e: number[];   // entry price, cents
  x: number[];   // exit price - entry, cents
  l: number[];   // stop - entry, cents (0: none)
  g: number[];   // target - entry, cents (0: none)
  r: string;     // why it closed, one letter a trade (REASONS)
  n: number[];   // net result, 1/10,000 of a % of the position, after every cost
  c: number[];   // of that, Delta's fees and funding, same unit (positive = paid)
};
export type GbRow = {
  st: StudyId;
  s: string;            // strategy, "SF0466"
  v: string;            // "original" or the version, "V285"
  p: number;            // its pair in the file
  m: string;            // which of the pair's trades it takes: "" = all, else base64 bits, lowest bit first
  k: number;            // parts its money is split in (the most trades it held at once)
  w: string;            // what the version changes, in words ("" for the original)
  a: number | null;     // % at 1x, 2009-2020, spot gold
  b: number | null;     // % at 1x, 2021 - May 2026, spot gold
  an: number | null;    // and its trades there
  bn: number | null;
  q: number | null;     // % at 1x over the test window on spot gold (a second price of the same months)
  qn: number | null;
  z: number | null;     // % at 1x over the test window with slow fills and 1.5x costs
  o?: number;           // trades still open when the data ends (left out)
  y?: (number | null)[];  // % at 1x by year on spot gold, 2009 ... 2026 (to 18 Dec); null = no trade
};
/** `t0`: where the pairs' clock starts, when it is not T0 (the hist/ files: 1 Jun 2009, spot gold). */
export type GbFile = { t0?: number; pairs: GbPair[]; rows: GbRow[] };
/** Every original and version in one list (all.json), no trades: [study's place in STUDY_IDS, strategy, version, trades, % won, % at 1x,
 *  % at 10x, deepest fall % at 1x, at 10x, the day a 10x account was wiped out ("" = never), months up of 7, the months June ... December at
 *  1x (null: no trade closed), spot gold %, 2009-2020 %, 2021 - May 2026 %, slow fills and 1.5x costs %, what changes]. */
export type GbAllRow = [number, string, string, number, number | null, number, number, number, number, string, number, (number | null)[],
  number | null, number | null, number | null, number | null, string];
export type GbAll = { rows: GbAllRow[] };
export const STUDY_IDS: StudyId[] = ["own", "exits", "first", "n281"];

export type GbStrategy = { sid: string; name: string; short: string; rows: number; up: number; beat: number;
  orig: [number, number]; best: [string, number, number] };      // [% at 1x, at 10x]; [version, % at 1x, at 10x]
export type GbStudy = { id: StudyId; tab: string; date: string; title: string; what: string; how: string[]; versions: number; trades: number;
  up: number; luck: string; strategies: GbStrategy[] };
export type GbIndex = { made: string; studies: GbStudy[]; rules: Record<string, { name: string; tf: string; rules: string[] }> };

export const REASONS: Record<string, string> = { s: "Stop", t: "Target", x: "Exit signal", h: "Time limit", g: "Stop (gap)", o: "End of the data" };

export type BtTrade = { entryT: number; exitT: number; side: 1 | -1; entry: number; exit: number; stop: number | null; target: number | null;
  reason: string; net: number; cost: number };
export type BtDay = { date: string; pnl: number; trades: number; wins: number; from: number };   // from: the money before that day's first close
export type BtRun = { lev: number; end: number; pct: number; fall: number; goneOn: string | null; wins: number; losses: number; grossWin: number; grossLoss: number;
  pnl: number[]; notional: number[]; days: BtDay[]; months: { ym: string; pct: number; pnl: number; trades: number }[] };

/** The Indian calendar day of a moment, "2026-06-01". */
export const istDay = (t: number) => new Date((t + IST) * 1000).toISOString().slice(0, 10);

const bitsOf = (m: string): Uint8Array | null => {
  if (!m) return null;
  const bin = atob(m);
  return Uint8Array.from(bin, (ch) => ch.charCodeAt(0));
};

/** A version's own trades, by entry time. */
export function rowTrades(f: GbFile, r: GbRow): BtTrade[] {
  const p = f.pairs[r.p], bits = bitsOf(r.m), out: BtTrade[] = [];
  let t = f.t0 ?? T0;
  for (let i = 0; i < p.t.length; i += 1) {
    t += p.t[i];
    if (bits && !((bits[i >> 3] >> (i & 7)) & 1)) continue;
    const e = p.e[i];
    out.push({ entryT: t, exitT: t + p.d[i], side: p.s[i] === "+" ? 1 : -1, entry: e / 100, exit: (e + p.x[i]) / 100,
      stop: p.l[i] ? (e + p.l[i]) / 100 : null, target: p.g[i] ? (e + p.g[i]) / 100 : null, reason: REASONS[p.r[i]] ?? "Closed", net: p.n[i] / 10000, cost: p.c[i] / 10000 });
  }
  return out;
}

/** The account of these trades: Rs 10 lakh, reinvested, `parts` = how many trades share the money, at `lev` times. */
export function run(trades: BtTrade[], parts: number, lev: number): BtRun {
  const n = trades.length, pnl = new Array<number>(n).fill(0), notional = new Array<number>(n).fill(0);
  let cash = CAPITAL, peak = CAPITAL, fall = 0, gone: string | null = null, wins = 0, losses = 0, grossWin = 0, grossLoss = 0;
  const days = new Map<string, BtDay>();
  let open: number[] = [];
  const close = (i: number) => {
    const day = istDay(trades[i].exitT);
    const d = days.get(day) ?? { date: day, pnl: 0, trades: 0, wins: 0, from: cash };
    d.pnl += pnl[i]; d.trades += 1;
    if (pnl[i] > 0) { d.wins += 1; wins += 1; grossWin += pnl[i]; } else if (pnl[i] < 0) { losses += 1; grossLoss -= pnl[i]; }
    days.set(day, d);
    cash = Math.max(0, cash + pnl[i]);
    peak = Math.max(peak, cash);
    fall = Math.min(fall, cash / peak - 1);
    if (gone === null && cash <= CAPITAL * 0.01) gone = day;
  };
  const byExit = (a: number, b: number) => trades[a].exitT - trades[b].exitT || a - b;
  for (let i = 0; i < n; i += 1) {
    const done = open.filter((j) => trades[j].exitT <= trades[i].entryT).sort(byExit);
    if (done.length) { done.forEach(close); open = open.filter((j) => trades[j].exitT > trades[i].entryT); }
    notional[i] = (cash * lev) / parts;
    pnl[i] = (notional[i] * trades[i].net) / 100;
    open.push(i);
  }
  open.sort(byExit).forEach(close);
  const list = [...days.values()].sort((a, b) => a.date.localeCompare(b.date));
  const months: BtRun["months"] = [];
  let money = CAPITAL;
  for (const d of list) {
    const ym = d.date.slice(0, 7);
    let m = months[months.length - 1];
    if (m?.ym !== ym) { m = { ym, pct: 0, pnl: 0, trades: 0 }; months.push(m); (m as { from?: number }).from = money; }
    m.pnl += d.pnl; m.trades += d.trades;
    money = Math.max(0, money + d.pnl);
    const from = (m as { from?: number }).from ?? CAPITAL;
    m.pct = from > 0 ? (100 * m.pnl) / from : 0;
  }
  return { lev, end: cash, pct: (cash / CAPITAL - 1) * 100, fall: fall * 100, goneOn: gone, wins, losses, grossWin, grossLoss, pnl, notional, days: list, months };
}

/** A row ready for a board: its trades and its account at 1x and at 10x (worked out once, on first use). */
export type BtRow = GbRow & { id: string; name: string; trades: BtTrade[]; at: (lev: 1 | 10) => BtRun };
export function openRow(f: GbFile, r: GbRow, name: string): BtRow {
  let ts: BtTrade[] | null = null;
  const runs = new Map<number, BtRun>();
  const trades = () => (ts ??= rowTrades(f, r));
  return { ...r, id: `${r.s}-${r.v}`, name, get trades() { return trades(); },
    at: (lev) => { let x = runs.get(lev); if (!x) { x = run(trades(), r.k, lev); runs.set(lev, x); } return x; } };
}

/** Every calendar day gold could trade in the window: the Factory (SF) strategies trade weekends too, the others Monday to Friday. */
export function sessionsOf(sid: string): string[] {
  const out: string[] = [];
  for (let d = Date.parse(`${FIRST_DAY}T00:00:00Z`); d <= Date.parse(`${LAST_DAY}T00:00:00Z`); d += 86400000) {
    const wd = new Date(d).getUTCDay();
    if (sid.startsWith("SF") || (wd !== 0 && wd !== 6)) out.push(new Date(d).toISOString().slice(0, 10));
  }
  return out;
}

const cache = new Map<string, Promise<unknown>>();
/** One static file of the module, read once a visit. */
export function loadGb<T>(path: string): Promise<T> {
  let p = cache.get(path) as Promise<T> | undefined;
  if (!p) {
    p = fetch(`/gbt/${path}.json`).then((r) => { if (!r.ok) throw new Error(`Could not read the backtest file (${r.status}).`); return r.json() as Promise<T>; });
    cache.set(path, p);
    p.catch(() => cache.delete(path));
  }
  return p;
}
export const loadIndex = () => loadGb<GbIndex>("index");
export const loadStudyFile = (study: StudyId, sid: string) => loadGb<GbFile>(`${study}/${sid}`);
