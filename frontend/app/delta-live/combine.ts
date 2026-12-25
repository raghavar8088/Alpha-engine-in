// 25 Dec 2026, night (the owner: "I want to select the strategies in the table ... see the trades data, combined view, and
// the equity curve only for the selected strategies, so I can check which strategies are making most of the money in
// combined"): the figures of the strategies ticked in one of the Delta Exchange Live Trading module's strategies tables,
// taken together. Pure: Combined.tsx hands in what the page already reads (each strategy's real-money results and days)
// and each one's real trades. Every figure is counted as the server counts a desk's (premium_live._record,
// _peak_margin): net P&L after Delta's fees of closed real trades, a day = the IST day a trade closed, the drawdown trade
// by trade, Return % on the most margin held at one time. So every strategy of a desk ticked gives the desk's own figures.
import type { LiveTrade, Results } from "../premium-strategies/LiveDelta";
import type { RealTrade } from "../premium-strategies/deltaDays";

export type ComboDay = { date: string; pnl: number; trades: number; wins: number };
/** What a contract of each product is, from a desk's status (`products`): the margin a trade holds is worked out with it. */
export type Prods = Record<string, { contract_value?: number; leverage?: number } | undefined>;

/** One strategy a table's row can tick. `id` names one set of real trades: a strategy on two books of the main Delta
 *  account is ONE strategy with one set of trades (each book's row shows them all), so both rows carry the same id and
 *  its trades count once; the same strategy on a sub-account desk trades there apart and has an id of its own. */
export type ComboItem = {
  id: string;
  /** "acct|mkt", as the server names it */
  key: string;
  /** a desk that lists it: which Delta account its trades are read from */
  desk: string;
  acct: string;
  name: string;
  product: string;
  /** its desk or desks, where the table lists several */
  where?: string;
  /** its own switch */
  on: boolean;
  res: Results | null;
  days: ComboDay[];
  /** its open real trades now, from the status the page reads every 15 seconds */
  open: LiveTrade[];
};

/** One real trade of the combined list. */
export type ComboTrade = {
  uid: string;
  item: string;
  acct: string;
  product: string;
  book: string | null;
  open: boolean;
  side: number;
  contracts: number | null;
  entry: number | null;
  /** the exit, or an open trade's last mark */
  exit: number | null;
  /** closed: after Delta's fees; open: its P&L now */
  pnl: number;
  fees: number | null;
  opened: number | null;
  closed: number | null;
  /** the IST day it closed; "" while open */
  day: string;
  reason: string | null;
  margin: number;
  /** the selection's running total after it closed (null while open) */
  run: number | null;
};

const LEVERAGE = 10;                 // the desks' own, where a product's is not known (premium_live.LEVERAGE)
const n0 = (v: number | null | undefined) => (typeof v === "number" && Number.isFinite(v) ? v : 0);
const orNull = (v: number | null | undefined) => (typeof v === "number" && Number.isFinite(v) ? v : null);
/** "2026-12-25" of an epoch second, in India time. */
const istDay = (t: number) => new Date((t + 19800) * 1000).toISOString().slice(0, 10);

type AnyTrade = Pick<RealTrade, "product" | "mkt" | "contracts" | "fill"> & { plan?: { margin_usd?: number } | null };
/** The margin a real trade holds: contracts x contract value x fill / leverage, else what its plan said (premium_live._margin). */
export function marginOf(t: AnyTrade, prods: Prods): number {
  const p = prods[t.product ?? t.mkt];
  const cv = n0(p?.contract_value), lev = n0(p?.leverage) || LEVERAGE, n = n0(t.contracts), fill = n0(t.fill);
  return cv > 0 && n > 0 && fill > 0 ? (n * cv * fill) / lev : n0(t.plan?.margin_usd);
}

/** The most margin these trades held at one time; an open one holds it until now (premium_live._peak_margin). */
export function peakMargin(trades: Pick<ComboTrade, "margin" | "opened" | "closed" | "open">[], now: number): number {
  const ev: [number, 0 | 1, number][] = [];
  for (const t of trades) {
    if (!(t.margin > 0)) continue;
    const o = t.opened ?? now;
    const c = t.open ? now : t.closed ?? o;
    ev.push([o, 1, t.margin], [Math.max(c, o), 0, -t.margin]);      // at the same second a close frees its margin first
  }
  ev.sort((a, b) => a[0] - b[0] || a[1] - b[1]);
  let cur = 0, peak = 0;
  for (const [, , m] of ev) { cur += m; peak = Math.max(peak, cur); }
  return peak;
}

/** The strategies' real trades as one list, oldest first, each closed one with the running total after it: the closed ones
 *  from the server's record, the open ones from the live status (so their P&L is now's). */
export function tradesOf(items: ComboItem[], rows: ReadonlyMap<string, RealTrade[]>, prods: Prods): ComboTrade[] {
  const closed: ComboTrade[] = [], open: ComboTrade[] = [];
  for (const it of items) {
    const done = new Set<string>();
    for (const t of rows.get(it.id) ?? []) {
      if (t.status !== "closed") continue;
      const book = t.book ?? null, at = orNull(t.closed_at);
      done.add(`${book ?? it.desk}|${t.id}`);
      closed.push({ uid: `${it.id}|${book ?? ""}|${t.id}`, item: it.id, acct: it.acct, product: t.product ?? it.product, book,
        open: false, side: n0(t.side), contracts: orNull(t.contracts), entry: orNull(t.fill), exit: orNull(t.exit_price),
        pnl: n0(t.pnl_usd), fees: orNull(t.fees), opened: orNull(t.opened_at) ?? orNull(t.created_at), closed: at,
        day: t.day_closed || (at ? istDay(at) : ""), reason: t.close_reason ?? null, margin: marginOf(t, prods), run: null });
    }
    for (const t of it.open) {
      const book = t.book ?? it.desk;
      if (done.has(`${book}|${t.id}`)) continue;       // closed since the status was read
      open.push({ uid: `${it.id}|${book}|${t.id}`, item: it.id, acct: it.acct, product: t.product ?? it.product, book,
        open: true, side: n0(t.side), contracts: orNull(t.contracts), entry: orNull(t.fill), exit: orNull(t.mark),
        pnl: n0(t.unrealised_usd), fees: orNull(t.entry_fee), opened: orNull(t.opened_at) ?? orNull(t.created_at), closed: null,
        day: "", reason: null, margin: marginOf(t, prods), run: null });
    }
  }
  closed.sort((a, b) => n0(a.closed) - n0(b.closed));
  let run = 0;
  for (const t of closed) { run += t.pnl; t.run = run; }
  open.sort((a, b) => n0(a.opened) - n0(b.opened));
  return [...closed, ...open];
}

/** What the strategies' own server figures and days add up to: exact without their trades. */
export type ComboSum = { n: number; traded: number; inProfit: number; net: number; fees: number; trades: number; wins: number;
  won: number; lost: number; openN: number; openUsd: number; startedAt: number | null; days: ComboDay[]; up: number;
  down: number; flat: number; best: ComboDay | null; worst: ComboDay | null;
  /** the deepest fall of the running total from its peak, at day ends */
  fall: number };
export function sumOf(items: ComboItem[]): ComboSum {
  const s: ComboSum = { n: items.length, traded: 0, inProfit: 0, net: 0, fees: 0, trades: 0, wins: 0, won: 0, lost: 0, openN: 0,
    openUsd: 0, startedAt: null, days: [], up: 0, down: 0, flat: 0, best: null, worst: null, fall: 0 };
  const by = new Map<string, ComboDay>();
  for (const it of items) {
    for (const d of it.days) {
      const x = by.get(d.date) ?? { date: d.date, pnl: 0, trades: 0, wins: 0 };
      x.pnl += n0(d.pnl); x.trades += n0(d.trades); x.wins += n0(d.wins);
      by.set(d.date, x);
    }
    s.openN += it.open.length;
    s.openUsd += it.open.reduce((a, t) => a + n0(t.unrealised_usd), 0);
    const r = it.res;
    if (!r) continue;
    if (r.first_at && (s.startedAt === null || r.first_at < s.startedAt)) s.startedAt = r.first_at;
    if (!r.trades) continue;
    s.traded += 1;
    if (r.net_usd > 0) s.inProfit += 1;
    s.net += r.net_usd; s.fees += r.fees_usd; s.trades += r.trades; s.wins += r.wins; s.won += r.won_usd; s.lost += r.lost_usd;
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

/** What needs every trade's timing: the most margin they held at one time, the return on it, and the deepest fall of the
 *  running total from its peak, trade by trade. */
export function timedOf(trades: ComboTrade[], net: number, now: number): { peak: number; returnPct: number | null; maxDd: number } {
  const peak = peakMargin(trades, now);
  let top = 0, dd = 0, n = 0;
  for (const t of trades) {
    if (t.run === null) continue;
    n += 1;
    top = Math.max(top, t.run);
    dd = Math.min(dd, t.run - top);
  }
  return { peak, returnPct: n && peak > 0 ? (100 * net) / peak : null, maxDd: dd };
}

/** Each day of the selection with the strategy that made the most that day and the one that lost the most. */
export type ComboDayRow = ComboDay & { run: number; up: { acct: string; pnl: number } | null; down: { acct: string; pnl: number } | null;
  n: number };
export function dayRows(items: ComboItem[], days: ComboDay[]): ComboDayRow[] {
  const by = new Map<string, { acct: string; pnl: number }[]>();
  for (const it of items) for (const d of it.days) {
    const xs = by.get(d.date);
    if (xs) xs.push({ acct: it.acct, pnl: d.pnl }); else by.set(d.date, [{ acct: it.acct, pnl: d.pnl }]);
  }
  let run = 0;
  return days.map((d) => {
    run += d.pnl;
    const xs = by.get(d.date) ?? [];
    let up: { acct: string; pnl: number } | null = null, down: { acct: string; pnl: number } | null = null;
    for (const x of xs) {
      if (x.pnl > 0 && (!up || x.pnl > up.pnl)) up = x;
      if (x.pnl < 0 && (!down || x.pnl < down.pnl)) down = x;
    }
    return { ...d, run, up, down, n: xs.length };
  });
}

/** The most net P&L first; those without a closed real trade last; equal ones by code. */
export const byNet = (a: ComboItem, b: ComboItem) =>
  (b.res?.trades ? b.res.net_usd : -Infinity) - (a.res?.trades ? a.res.net_usd : -Infinity)
  || a.acct.localeCompare(b.acct, "en", { numeric: true }) || a.id.localeCompare(b.id);
