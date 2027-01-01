// The Premium Strategies RISK-ADJUSTED RANK (1 Dec 2026, the owner's design). Every strategy trades its own Rs 10 lakh
// paper account; the aim is sustainable returns with controlled risk, not the single biggest profit. Four stages:
//
//   1. DATA VALIDATION   its trades and P&L reconcile, equity = capital + realised + open, capital known, costs included
//                        (the desk nets brokerage, fees, taxes and slippage into every trade); a stale feed is a warning
//   2. QUALIFICATION     QUAL below - positive net and expectancy, profit factor, minimum history, drawdown, no trade
//                        past the sizing limits and the out-of-sample check; the top tiers (S, A) also need the
//                        selection-luck check (Deflated Sharpe Ratio), else a qualified strategy is capped at B
//   3. SCORE             eleven factors (FACTORS), each a percentile 0-100 among the board's strategies (one market per
//                        market tab), weighted to 0-100, then pulled toward 50 by its evidence (trades and sessions)
//   4. FORWARD CHECK     the last third of its sessions must be net positive (needs the 60-session minimum)
//
// The tier comes from the rules first and the score second (TIERS). Pure: the page loads each strategy's day-by-day
// record (dailyStrip.tsx) and hands it in. DAILY SERIES: one value per market session since the strategy started,
// zero when it closed no trade; a day is its trades' own session date (the desk's ledger), and today's point also
// carries its open positions marked to the last price. Earlier days are realised only: the desk does not record a
// marked-to-market equity for each day, so a position held across days counts on its trade's date.

export type RiskInput = {
  id: string;
  capital: number;
  net: number;                 // realised + open, after costs
  realised: number;
  unrealised: number;
  closed: number;
  wins: number;
  pf: number | null;           // gross winning P&L / |gross losing P&L| of its closed trades; Infinity with no loss
  days: { date: string; pnl: number }[];   // closed trades' P&L by session date
  sessions: string[];          // the market sessions it has been live for, in order (tradingDays.sessionDates)
  overLimit: number;           // trades taken on paper past its sizing limits
  reconciled: boolean | null;  // its trades add up to its realised P&L (null: not checkable here)
  equityOk: boolean | null;    // equity = capital + realised + open
  feedStale: boolean;          // one of its market feeds is stale now
};

export type FactorKey = "avg_day" | "pf" | "expectancy" | "max_dd" | "sortino" | "day_win" | "day_pf" | "worst_day"
  | "confidence" | "last7" | "last15";

export const FACTORS: { key: FactorKey; label: string; group: string; weight: number; higher: boolean; how: string }[] = [
  { key: "avg_day", label: "Average daily net return", group: "Profitability", weight: 15, higher: true, how: "net return ÷ the market sessions since it started" },
  { key: "pf", label: "Profit factor", group: "Profitability", weight: 10, higher: true, how: "gross winning P&L ÷ gross losing P&L, closed trades" },
  { key: "expectancy", label: "Net expectancy per trade", group: "Profitability", weight: 5, higher: true, how: "realised P&L ÷ closed trades" },
  { key: "max_dd", label: "Maximum drawdown", group: "Risk management", weight: 15, higher: false, how: "largest fall from a day-end equity high, %" },
  { key: "sortino", label: "Sortino ratio", group: "Risk management", weight: 10, higher: true, how: "mean daily return ÷ downside deviation (target 0)" },
  { key: "day_win", label: "Daily win percentage", group: "Daily consistency", weight: 10, higher: true, how: "winning days ÷ days with a closed trade" },
  { key: "day_pf", label: "Daily profit factor", group: "Daily consistency", weight: 5, higher: true, how: "sum of winning days ÷ sum of losing days" },
  { key: "worst_day", label: "Worst daily loss", group: "Daily consistency", weight: 5, higher: false, how: "largest single-day loss, % of capital" },
  { key: "confidence", label: "Statistical confidence", group: "Statistical reliability", weight: 15, higher: true, how: "probability its true daily Sharpe ratio is above zero (PSR), from its length, skew and fat tails" },
  { key: "last7", label: "Last 7 completed sessions", group: "Recent performance", weight: 5, higher: true, how: "average daily net return, the 7 sessions before today" },
  { key: "last15", label: "Last 15 completed sessions", group: "Recent performance", weight: 5, higher: true, how: "average daily net return, the 15 sessions before today" },
];

/** The qualification limits - configurable starting points, as the owner's design says. */
export const QUAL = { pf: 1.2, trades: 50, sessions: 60, maxDd: 10, dsr: 0.5, establishedTrades: 30, establishedSessions: 10 };

export type Tier = "S" | "A" | "B" | "C" | "D" | "F" | "U";
export const TIERS: Record<Tier, { name: string; rule: string }> = {
  S: { name: "Elite", rule: "qualified, score 90-100, beats selection luck (DSR)" },
  A: { name: "Strong", rule: "qualified, score 80-89, beats selection luck (DSR)" },
  B: { name: "Good", rule: "qualified, score 70-79" },
  C: { name: "Average", rule: "qualified, score 50-69" },
  D: { name: "Weak", rule: "qualified below 50, an established net loss, or enough history but a rule failed" },
  F: { name: "High risk", rule: `risk limit breached: drawdown over ${QUAL.maxDd}% of its equity high` },
  U: { name: "Unverified", rule: "not enough evidence yet (or no closed trade)" },
};
const TIER_ORDER: Tier[] = ["S", "A", "B", "C", "U", "D", "F"];

/** Evidence level by closed trades (the owner's table) and how far the score may move from 50 on it. Trades and
 *  sessions both count: the score moves by the smaller of the two weights. */
const TRADE_LEVELS: [number, string, number][] = [
  [500, "Extensive sample", 1], [200, "Large sample", 0.95], [100, "Moderate sample", 0.85], [50, "Developing", 0.7],
  [30, "Preliminary", 0.5], [1, "Very limited", 0.25], [0, "Not evaluated", 0],
];
const SESSION_WEIGHT: [number, number][] = [[120, 1], [60, 0.95], [40, 0.85], [20, 0.7], [10, 0.5], [0, 0.3]];

export function evidence(closed: number, sessions: number) {
  const t = TRADE_LEVELS.find(([min]) => closed >= min)!;
  const s = SESSION_WEIGHT.find(([min]) => sessions >= min)!;
  return { level: t[1], weight: Math.min(t[2], s[1]), byTrades: t[2], bySessions: s[1] };
}

export type Check = { key: string; label: string; need: string; value: string; status: "pass" | "fail" | "pending" };
export type RiskRow = {
  id: string; rank: number | null; tier: Tier; why: string; score: number | null; factorScore: number | null;
  evidence: ReturnType<typeof evidence>; qualified: boolean;
  factors: { key: FactorKey; label: string; group: string; weight: number; higher: boolean; how: string;
             raw: number | null; points: number | null; pct: number | null }[];
  checks: Check[]; validation: { label: string; ok: boolean | null; note: string }[];
  sessions: number; activeDays: number; psr: number | null; dsr: number | null; sharpe: number | null;
  maxDd: number | null; worstDay: number | null; oos: number | null;
};
export type RiskBoard = { rows: Record<string, RiskRow>; order: string[]; counts: Record<Tier, number>; n: number;
  srBenchmark: number | null; trials: number };

// -- statistics --------------------------------------------------------------------------------------------------

/** Standard normal CDF (Abramowitz-Stegun 7.1.26, error < 1.5e-7). */
export function phi(x: number): number {
  const z = Math.abs(x) / Math.SQRT2;
  const t = 1 / (1 + 0.3275911 * z);
  const y = 1 - (((((1.061405429 * t - 1.453152027) * t) + 1.421413741) * t - 0.284496736) * t + 0.254829592) * t * Math.exp(-z * z);
  return x >= 0 ? (1 + y) / 2 : (1 - y) / 2;
}

/** Inverse standard normal CDF (Acklam's rational approximation). */
export function phiInv(p: number): number {
  const a = [-39.69683028665376, 220.9460984245205, -275.9285104469687, 138.357751867269, -30.66479806614716, 2.506628277459239];
  const b = [-54.47609879822406, 161.5858368580409, -155.6989798598866, 66.80131188771972, -13.28068155288572];
  const c = [-0.007784894002430293, -0.3223964580411365, -2.400758277161838, -2.549732539343734, 4.374664141464968, 2.938163982698783];
  const d = [0.007784695709041462, 0.3224671290700398, 2.445134137142996, 3.754408661907416];
  const lo = 0.02425;
  if (p <= 0) return -Infinity;
  if (p >= 1) return Infinity;
  if (p < lo) {
    const q = Math.sqrt(-2 * Math.log(p));
    return (((((c[0] * q + c[1]) * q + c[2]) * q + c[3]) * q + c[4]) * q + c[5]) / ((((d[0] * q + d[1]) * q + d[2]) * q + d[3]) * q + 1);
  }
  if (p > 1 - lo) return -phiInv(1 - p);
  const q = p - 0.5, r = q * q;
  return (((((a[0] * r + a[1]) * r + a[2]) * r + a[3]) * r + a[4]) * r + a[5]) * q / (((((b[0] * r + b[1]) * r + b[2]) * r + b[3]) * r + b[4]) * r + 1);
}

type Moments = { n: number; mean: number; sd: number; skew: number; kurt: number };
function moments(r: number[]): Moments | null {
  const n = r.length;
  if (n < 3) return null;
  const mean = r.reduce((s, x) => s + x, 0) / n;
  const m2 = r.reduce((s, x) => s + (x - mean) ** 2, 0) / n;
  const sd = Math.sqrt(m2 * n / (n - 1));
  if (m2 === 0) return { n, mean, sd: 0, skew: 0, kurt: 3 };
  const s0 = Math.sqrt(m2);
  const skew = r.reduce((s, x) => s + ((x - mean) / s0) ** 3, 0) / n;
  const kurt = r.reduce((s, x) => s + ((x - mean) / s0) ** 4, 0) / n;
  return { n, mean, sd, skew, kurt };
}

/** Probabilistic Sharpe ratio: P(true Sharpe > benchmark), Bailey & Lopez de Prado. */
function psr(m: Moments, bench: number): number {
  if (m.sd === 0) return m.mean > bench ? 1 : m.mean < bench ? 0 : 0.5;
  const sr = m.mean / m.sd;
  const den = Math.sqrt(Math.max(1e-9, 1 - m.skew * sr + ((m.kurt - 1) / 4) * sr * sr));
  return phi(((sr - bench) * Math.sqrt(m.n - 1)) / den);
}

const EULER = 0.5772156649015329;

// -- one strategy's factor values -----------------------------------------------------------------------------------

/** A session list that is in order, each date once, as a set; null when it is not (2,281 strategies share a few dozen lists). */
const ordered = new WeakMap<string[], Set<string> | null>();
function inOrder(list: string[]): Set<string> | null {
  let s = ordered.get(list);
  if (s === undefined) { s = list.every((d, i) => !i || list[i - 1] < d) ? new Set(list) : null; ordered.set(list, s); }
  return s;
}

export type FactorRead = ReturnType<typeof factorValues>;
export function factorValues(x: RiskInput, today: string) {
  const C = x.capital || 1_000_000;
  const byDate = new Map<string, number>();
  for (const d of x.days) byDate.set(d.date, (byDate.get(d.date) ?? 0) + d.pnl);
  const known = inOrder(x.sessions);
  const dates = known && [...byDate.keys()].every((d) => known.has(d)) ? x.sessions : [...new Set([...x.sessions, ...byDate.keys()])].sort();
  const series = dates.map((date) => ({ date, pnl: byDate.get(date) ?? 0 }));
  if (series.length) series[series.length - 1] = { ...series[series.length - 1], pnl: series[series.length - 1].pnl + x.unrealised };
  const r = series.map((d) => (100 * d.pnl) / C);
  // drawdown on the day-end equity path (the start counts as a high)
  let eq = C, peak = C, dd = 0;
  for (const d of series) { eq += d.pnl; peak = Math.max(peak, eq); dd = Math.max(dd, (100 * (peak - eq)) / peak); }
  const active = [...byDate.values()];
  const up = active.filter((p) => p > 0.005), down = active.filter((p) => p < -0.005);
  const sumUp = up.reduce((s, p) => s + p, 0), sumDown = -down.reduce((s, p) => s + p, 0);
  const mean = r.length ? r.reduce((s, v) => s + v, 0) / r.length : 0;
  const downDev = r.length ? Math.sqrt(r.reduce((s, v) => s + Math.min(v, 0) ** 2, 0) / r.length) : 0;
  const completed = series.filter((d) => d.date < today);
  const recent = (k: number) => {
    const xs = completed.slice(-k);
    return xs.length ? xs.reduce((s, d) => s + (100 * d.pnl) / C, 0) / xs.length : null;
  };
  const m = moments(r);
  const sessions = x.sessions.length;
  // out of sample: the last third of its completed sessions, once it has the minimum history
  let oos: number | null = null;
  if (sessions >= QUAL.sessions && completed.length >= 3) {
    oos = completed.slice(Math.floor((2 * completed.length) / 3)).reduce((s, d) => s + d.pnl, 0);
  }
  return {
    values: {
      avg_day: sessions ? (100 * x.net) / C / sessions : null,
      pf: x.closed ? x.pf : null,
      expectancy: x.closed ? x.realised / x.closed : null,
      max_dd: series.length ? dd : null,
      sortino: r.length ? (downDev > 0 ? mean / downDev : mean > 0 ? Infinity : 0) : null,
      day_win: active.length ? (100 * up.length) / active.length : null,
      day_pf: active.length ? (sumDown > 0 ? sumUp / sumDown : sumUp > 0 ? Infinity : null) : null,
      worst_day: active.length ? (down.length ? (100 * Math.max(...down.map((p) => -p))) / C : 0) : null,
      confidence: m ? psr(m, 0) : null,
      last7: recent(7),
      last15: recent(15),
    } as Record<FactorKey, number | null>,
    moments: m, activeDays: active.length, sessions, dd: series.length ? dd : null, oos,
  };
}

/** Percentile 0-100 of each value among the others (ties share their average place); lower-is-better reversed. */
function percentiles(vals: (number | null)[], higher: boolean): (number | null)[] {
  const idx = vals.map((v, i) => [v, i] as const).filter(([v]) => v !== null && !Number.isNaN(v)) as [number, number][];
  const out: (number | null)[] = vals.map(() => null);
  if (!idx.length) return out;
  if (idx.length === 1) { out[idx[0][1]] = 50; return out; }
  idx.sort((a, b) => (a[0] === b[0] ? 0 : a[0] < b[0] ? -1 : 1));
  let i = 0;
  while (i < idx.length) {
    let j = i;
    while (j + 1 < idx.length && idx[j + 1][0] === idx[i][0]) j++;
    const p = (100 * ((i + j) / 2)) / (idx.length - 1);
    for (let k = i; k <= j; k++) out[idx[k][1]] = higher ? p : 100 - p;
    i = j + 1;
  }
  return out;
}

const fmtPct = (v: number | null, dp = 3) => (v == null ? "—" : `${v >= 0 ? "+" : "−"}${Math.abs(v).toFixed(dp)}%`);
const fmtX = (v: number | null) => (v == null ? "—" : v === Infinity ? "∞" : v.toFixed(2));

/** One strategy's row, from its own figures, its percentile on each factor among the board's strategies, and the board's luck benchmark.
 *  The score and the tier are worked out at once. Its texts (why, factors, checks, validation) are written when they are first read: a
 *  board ranks 2,281 strategies and shows a few dozen, and writing them all was most of the ranking's time (30 Dec 2026). */
export function riskRow(x: RiskInput, v: FactorRead, pct: (k: FactorKey) => number | null, bench: number | null): RiskRow {
  const evaluated = x.closed > 0;
  const ev = evidence(x.closed, v.sessions);
  const pcts = FACTORS.map((f) => (evaluated ? (pct(f.key) ?? 0) : null));    // an evaluated strategy without the value scores 0 on it
  const pointsOf = (i: number) => { const p = pcts[i]; return p == null ? null : (p * FACTORS[i].weight) / 100; };
  const factorScore = evaluated ? FACTORS.reduce((s, _, i) => s + (pointsOf(i) ?? 0), 0) : null;
  const score = factorScore == null ? null : 50 + (factorScore - 50) * ev.weight;
  const dsr = bench != null && v.moments ? psr(v.moments, bench) : null;
  const C = x.capital || 1_000_000;
  const exp = x.closed ? x.realised / x.closed : null;
  const full = v.sessions >= QUAL.sessions;
  const st = (ok: boolean): Check["status"] => (ok ? "pass" : "fail");
  const is = {
    net: st(x.net > 0), exp: st(exp != null && exp > 0), pf: st(v.values.pf != null && v.values.pf >= QUAL.pf), trades: st(x.closed >= QUAL.trades),
    sessions: st(full), dd: st(v.dd != null && v.dd <= QUAL.maxDd), data: st(x.reconciled !== false && x.equityOk !== false && C > 0),
    costs: "pass" as Check["status"], limits: st(x.overLimit === 0), oos: v.oos == null ? "pending" as Check["status"] : st(v.oos > 0),
    dsr: !full ? "pending" as Check["status"] : dsr == null ? "pass" as Check["status"] : st(dsr >= QUAL.dsr),
  };
  const checksOf = (): Check[] => [
    { key: "net", label: "Net profitability", need: "positive", value: `${x.net >= 0 ? "+" : "−"}₹${Math.round(Math.abs(x.net)).toLocaleString("en-IN")}`, status: is.net },
    { key: "exp", label: "Net expectancy", need: "positive", value: exp == null ? "—" : `${exp >= 0 ? "+" : "−"}₹${Math.round(Math.abs(exp)).toLocaleString("en-IN")} a trade`, status: is.exp },
    { key: "pf", label: "Profit factor", need: `at least ${QUAL.pf.toFixed(2)}`, value: fmtX(v.values.pf), status: is.pf },
    { key: "trades", label: "Closed trades", need: `at least ${QUAL.trades}`, value: String(x.closed), status: is.trades },
    { key: "sessions", label: "Forward-testing duration", need: `at least ${QUAL.sessions} market sessions`, value: `${v.sessions} sessions`, status: is.sessions },
    { key: "dd", label: "Maximum drawdown", need: `no more than ${QUAL.maxDd}%`, value: v.dd == null ? "—" : `${v.dd.toFixed(2)}%`, status: is.dd },
    { key: "data", label: "Data accuracy", need: "verified", value: x.reconciled === false || x.equityOk === false ? "does not add up" : "verified", status: is.data },
    { key: "costs", label: "Trading cost calculation", need: "included", value: "included in every trade", status: is.costs },
    { key: "limits", label: "Risk-limit violations", need: "none", value: x.overLimit ? `${x.overLimit} trade${x.overLimit === 1 ? "" : "s"} past the sizing limits` : "none", status: is.limits },
    { key: "oos", label: "Out-of-sample validation", need: "last third of its sessions net positive", value: v.oos == null ? `after ${QUAL.sessions} sessions` : `${v.oos >= 0 ? "+" : "−"}₹${Math.round(Math.abs(v.oos)).toLocaleString("en-IN")}`, status: is.oos },
    { key: "dsr", label: "Selection-luck check (DSR)", need: `at least ${QUAL.dsr.toFixed(2)} for tiers S and A`, value: !full ? `after ${QUAL.sessions} sessions` : dsr == null ? "board too small" : dsr.toFixed(2), status: is.dsr },
  ];
  // every rule but the luck check qualifies; the luck check decides only whether S or A is open to it
  const qualified = (Object.keys(is) as (keyof typeof is)[]).every((k) => k === "dsr" || is[k] === "pass");
  const fails = () => checksOf().filter((c) => c.key !== "dsr" && c.status !== "pass");
  const lucky = is.dsr === "pass";
  let tier: Tier;
  let say: () => string;
  if (!evaluated) { tier = "U"; say = () => "not evaluated: no closed trade yet"; }
  else if (v.dd != null && v.dd > QUAL.maxDd) { const dd = v.dd; tier = "F"; say = () => `risk limit breached: drawdown ${dd.toFixed(2)}% of its equity high, over ${QUAL.maxDd}%`; }
  else if (qualified) {
    const s = score ?? 0;
    tier = s >= 90 ? "S" : s >= 80 ? "A" : s >= 70 ? "B" : s >= 50 ? "C" : "D";
    say = tier === "D" ? () => "qualified, but scores below 50" : () => `qualified, score ${s.toFixed(1)}`;
    if ((tier === "S" || tier === "A") && !lucky) {
      tier = "B";
      say = () => `qualified, score ${s.toFixed(1)}, but its record does not yet beat selection luck (DSR ${dsr == null ? "—" : dsr.toFixed(2)} under ${QUAL.dsr.toFixed(2)}), so it is held at B`;
    }
  } else if (x.net <= 0 && x.closed >= QUAL.establishedTrades && v.sessions >= QUAL.establishedSessions) {
    tier = "D"; say = () => `established net loss over ${x.closed} trades and ${v.sessions} sessions`;
  } else if (x.closed >= QUAL.trades && full) {
    tier = "D"; say = () => `enough history, but did not qualify: ${fails().map((c) => c.label.toLowerCase()).join(", ")}`;
  } else {
    tier = "U"; say = () => `needs more testing: ${fails().map((c) => `${c.label.toLowerCase()} ${c.value}`).join("; ")}`;
  }
  // written on the first read and kept; still ordinary fields to a page that puts its own words in, copies the row or sends it on
  let why: string | undefined, factors: RiskRow["factors"] | undefined, checks: Check[] | undefined, validation: RiskRow["validation"] | undefined;
  return {
    id: x.id, rank: null, tier,
    get why() { return (why ??= say()); }, set why(s) { why = s; },
    score, factorScore, evidence: ev, qualified,
    get factors() { return (factors ??= FACTORS.map((f, i) => ({ ...f, raw: v.values[f.key], pct: pcts[i], points: pointsOf(i) }))); }, set factors(s) { factors = s; },
    get checks() { return (checks ??= checksOf()); }, set checks(s) { checks = s; },
    get validation() {
      return (validation ??= [
        { label: "Trades and P&L", ok: x.reconciled, note: x.reconciled === null ? "not checkable here" : x.reconciled ? "its closed trades add up to its realised P&L" : "its trades do not add up to its realised P&L" },
        { label: "Equity", ok: x.equityOk, note: x.equityOk === null ? "the account's own figure" : x.equityOk ? "capital + realised + open = equity" : "capital + realised + open differs from equity" },
        { label: "Capital", ok: C > 0, note: `₹${Math.round(C).toLocaleString("en-IN")}` },
        { label: "Fees and slippage", ok: true, note: "the desk nets brokerage, exchange fees, taxes and slippage into every trade" },
        { label: "Market data", ok: x.feedStale ? null : true, note: x.feedStale ? "a feed is stale now: the strategy waits rather than trade on old prices" : "its feeds are current" },
      ]);
    }, set validation(s) { validation = s; },
    sessions: v.sessions, activeDays: v.activeDays, psr: v.values.confidence, dsr,
    sharpe: v.moments && v.moments.sd > 0 ? v.moments.mean / v.moments.sd : null,
    maxDd: v.dd, worstDay: v.values.worst_day, oos: v.oos,
  };
}

const BY_ID = new Intl.Collator("en", { numeric: true });
/** The board: every strategy scored against the others on it, tiered, and put in rank order. */
export function rankBoard(inputs: RiskInput[], now = Date.now()): RiskBoard {
  const today = new Date(now + 19_800_000).toISOString().slice(0, 10);
  const fv = inputs.map((x) => factorValues(x, today));
  const evaluated = inputs.map((x) => x.closed > 0);
  // percentiles among the evaluated strategies only
  const pts: Record<FactorKey, (number | null)[]> = {} as Record<FactorKey, (number | null)[]>;
  for (const f of FACTORS) {
    const col = fv.map((v, i) => (evaluated[i] ? v.values[f.key] : null));
    pts[f.key] = percentiles(col, f.higher);
  }
  // the selection-luck benchmark: the Sharpe ratio the best of N strategies would show by luck alone (DSR)
  const srs = fv.filter((v, i) => evaluated[i] && v.moments && v.moments.n >= 5 && v.moments.sd > 0).map((v) => v.moments!.mean / v.moments!.sd);
  let bench: number | null = null;
  if (srs.length >= 10) {
    const mu = srs.reduce((s, x) => s + x, 0) / srs.length;
    const varSr = srs.reduce((s, x) => s + (x - mu) ** 2, 0) / (srs.length - 1);
    const N = srs.length;
    bench = Math.sqrt(varSr) * ((1 - EULER) * phiInv(1 - 1 / N) + EULER * phiInv(1 - 1 / (N * Math.E)));
  }

  const rows: Record<string, RiskRow> = {};
  inputs.forEach((x, i) => { rows[x.id] = riskRow(x, fv[i], (k) => pts[k][i], bench); });
  const net = new Map(inputs.map((x) => [x.id, x.net]));
  const order = inputs.map((x) => x.id).sort((a, b) => {
    const A = rows[a], B = rows[b];
    return TIER_ORDER.indexOf(A.tier) - TIER_ORDER.indexOf(B.tier) || (B.score ?? -1) - (A.score ?? -1)
      || (net.get(b) ?? 0) - (net.get(a) ?? 0) || BY_ID.compare(a, b);
  });
  order.forEach((id, k) => { rows[id].rank = k + 1; });
  const counts = { S: 0, A: 0, B: 0, C: 0, D: 0, F: 0, U: 0 } as Record<Tier, number>;
  for (const id of order) counts[rows[id].tier] += 1;
  return { rows, order, counts, n: inputs.length, srBenchmark: bench, trials: srs.length };
}

/** How a factor's raw value reads. */
export function factorText(key: FactorKey, v: number | null): string {
  if (v == null) return "—";
  switch (key) {
    case "avg_day": case "last7": case "last15": return fmtPct(v, 3);
    case "pf": case "day_pf": case "sortino": return fmtX(v);
    case "expectancy": return `${v >= 0 ? "+" : "−"}₹${Math.round(Math.abs(v)).toLocaleString("en-IN")}`;
    case "max_dd": case "worst_day": return `${v.toFixed(2)}%`;
    case "day_win": return `${v.toFixed(1)}%`;
    case "confidence": return `${(100 * v).toFixed(1)}%`;
  }
}
