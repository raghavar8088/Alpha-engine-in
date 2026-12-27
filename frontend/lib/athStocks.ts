// All time high stocks trading (27 Dec 2026, the owner's ask): the data of the second tab of /premium-stock-calls. PAPER ONLY, nothing here can place an order.
//
// One source: /api/premium-paper/summary, status.ath_stocks, locked with the same password as the trade calls (lib/stockCalls.ts):
//   list   every share of NSE's main board within 5% of its all-time high, with the app's three ratings; closing prices in the evening, NSE's prices every 10 minutes during the day
//   sig    paper swing signals of five all-time-high strategies, made by the server every evening by fixed rules
// The all-time highs are worked out by the server from the traded highs since the share was listed, corrected for splits and bonus issues.
// /api/fundamentals/nse-ratings/stock/{symbol} is asked only when one share is opened.

import { apiFetch, type GradeKey } from "./api";
import { COST, Locked, day, hasKey, month, openSealed, unpack, type Call, type CallEvent, type CallState, type Quotes, type Sealed, type Series } from "./stockCalls";

export type Part = "quality" | "growth" | "quarter" | "valuation" | "strength" | "momentum";
export interface Share {
  sym: string; name: string; sec: string; price: number; prev: number; high: number; highday: string; new: boolean;
  /** when an old record (20 sessions or more) was beaten the last time: [day, price of that record, its day] */
  beat: [string, number, string] | null;
  stock: number | null; fund: number | null; mom: number | null; parts: (number | null)[] | null;
  /** 1 week, 1 month, 3 months, 6 months, 1 year, in % */
  ret: (number | null)[];
  /** today's trading against a usual day, and in Rs crore; market value in Rs crore */
  vol: number | null; value: number; cap: number | null;
  /** "m" + day: a board meeting with results is fixed; "d" + day: results are due by then */
  next: string | null;
  /** NSE's surveillance list, "" = none */
  flag: string;
  /** under a year on NSE: [first day, 0 = new company, 1 = it was on BSE or the SME market before, 2 = not known yet] */
  since: [string, 0 | 1 | 2] | null;
  line: [number, number, string];
  /** id of its open signal, "" = none */
  sig: string;
}
export interface AthList {
  day: string; at: string; live: boolean; rates: string; days: string[]; shares: Share[]; n: { all: number; new: number; near: number; five: number };
  hist: [string, number][]; px: Record<string, [number, number]>;
  /** shares above their 200-day average, of how many */
  wide: [number, number] | null;
}

export type Plan = "year" | "new" | "lead" | "back" | "above";
export interface Signal {
  id: string; k: Plan; sym: string; name: string; sec: string; made: string; c: number; lo: number; hi: number; sl0: number; sl: number; t: number[]; st: CallState; ev: CallEvent[];
  /** stock, fundamental and momentum rating on the evening of the signal */
  rate: [number | null, number | null, number | null] | null;
  why: { top: number; topday: string; rec: number; recday: string; place: number; of: number; score: number; m1: number; atr: number; vol: number | null; traded: number; day: number; age: number; m50: number; m200: number };
  buy?: [string, number, number]; left?: number; got?: number; hit?: number; end?: [string, number | null, string]; res?: number; last?: [string, number, number]; until?: string;
}
export interface Ath {
  /** the evening of the newest signals, and the next trading day */
  day: string; next: string; checked: string; problem: string | null; list: AthList;
  signals: Signal[]; calls: Call[]; byId: Map<string, Signal>; series: (id: string) => Series | null; value: [string, number][];
}

// ---------------------------------------------------------------- reading
interface RawList extends Omit<AthList, "live" | "shares"> { live: 0 | 1; sectors: string[]; cols: string[]; rows: unknown[][] }
interface RawSignals { day: string; next: string; sig: Signal[]; days: string[]; k: Record<string, number[]>; value: [string, number][] }
const opened = new Map<string, unknown>();                                  // the last list and the last signals, so that nothing is opened twice
async function open<T>(what: string, s: Sealed): Promise<T> {
  const kept = opened.get(what) as { iv: string; data: T } | undefined;
  if (kept?.iv === s.iv && hasKey()) return kept.data;
  const data = await openSealed<T>(s);
  opened.set(what, { iv: s.iv, data });
  return data;
}
export const forget = () => opened.clear();

const sector = (s: string | undefined) => (s && s !== "Unclassified" ? s : "");  // the ratings know no sector for the newest listings
/** null: the server has not sent this part yet. */
export async function loadAth(): Promise<Ath | null> {
  if (!hasKey()) throw new Locked();
  const a = (await apiFetch("/api/premium-paper/summary"))?.status?.ath_stocks;
  if (!a?.list || !a?.sig) return null;
  const [L, S] = await Promise.all([open<RawList>("list", a.list), open<RawSignals>("sig", a.sig)]);
  const shares = L.rows.map((r) => {
    const x = Object.fromEntries(L.cols.map((c, i) => [c, r[i]])) as unknown as Share & { sec: unknown; new: unknown };
    return { ...x, sec: sector(L.sectors[Number(x.sec)]), new: Number(x.new) === 1, sig: x.sig || "" } as Share;
  });
  for (const s of S.sig) s.sec = sector(s.sec);
  return {
    day: S.day, next: S.next, checked: a.checked ?? "", problem: a.problem || a.live_problem || null, list: { ...L, live: L.live === 1, shares, wide: L.wide ?? null },
    signals: S.sig, calls: S.sig.map(asCall), byId: new Map(S.sig.map((s) => [s.id, s])), series: (id) => (S.k[id] ? unpack(S.k[id], S.days) : null), value: S.value,
  };
}
/** Prices of this moment for the shares with an open signal: only while the list is newer than the signals' closing prices. */
export const quotesOf = (a: Ath): Quotes => ({ map: new Map(Object.entries(a.list.px).map(([s, p]) => [s, p[0]])), fresh: a.list.live && a.list.day > a.day });

/** A signal in the shape of a trade call: so the price bar, the chart and the counting of the calls do for it as well. */
function asCall(s: Signal): Call {
  const { place, score, traded, m1, atr, m200 } = s.why;
  return { id: s.id, h: "swing", sym: s.sym, name: s.name, sec: s.sec, made: s.made, back: 0, c: s.c, lo: s.lo, hi: s.hi, sl0: s.sl0, sl: s.sl, t: s.t, st: s.st, ev: s.ev, why: { place, score, above: s.c / m200 - 1, traded, month: m1, day: s.why.day, atr, from20: 0 },
    buy: s.buy, left: s.left, got: s.got, hit: s.hit, end: s.end, res: s.res, last: s.last, until: s.until };
}

/** The closing prices of the last year, every third trading day. */
export function yearLine(s: Share, L: AthList): { day: string; v: number }[] {
  const [lo, hi, text] = s.line, from = L.days.length - text.length;
  const out = [...text].map((ch, i) => { const c = ch.charCodeAt(0); return { day: L.days[from + i], v: lo + ((hi - lo) * (c - (c > 92 ? 36 : 35))) / 89 }; });
  if (L.live && out.length) out.push({ day: L.day, v: s.price });
  return out;
}

export interface Facts {
  row: { fund_verdict?: string; q_headline?: string; explain?: { strengths?: string[]; weaknesses?: string[]; risks?: string[] }; pe?: number | null; roce?: number | null; de?: number | null; promoter?: number | null; opm?: number | null; rev_yoy?: number | null; np_yoy?: number | null; qlabel?: string; qyoy_label?: string; industry?: string; source_url?: string; ret_asof?: string; fetched_at?: string };
  statements?: { quarters?: Record<string, (number | null)[]>; quarters_periods?: string[] };
}
export const loadFacts = (sym: string): Promise<Facts> => apiFetch(`/api/fundamentals/nse-ratings/stock/${encodeURIComponent(sym)}`);

// ---------------------------------------------------------------- ratings
const TIERS: [number, GradeKey, string][] = [
  [9, "explosive", "Explosive"], [8.4, "extraordinary", "Extraordinary"], [7.8, "excellent", "Excellent"], [7, "very-good", "Very good"], [6.2, "good", "Good"],
  [5.4, "above-average", "Above average"], [4.6, "average", "Average"], [3.4, "below-average", "Below average"], [-1, "worst", "Worst"],
];
/** The names and steps of the Fundamental Rating module. */
export function grade(v: number | null | undefined): { key: GradeKey; name: string } {
  if (v == null) return { key: "unrated", name: "No rating" };
  const t = TIERS.find(([from]) => v >= from)!;
  return { key: t[1], name: t[2] };
}
export const PARTS: [Part, string][] = [["quality", "Quality of the business"], ["growth", "Growth"], ["quarter", "Last quarter"], ["valuation", "Price against earnings"], ["strength", "Financial strength"], ["momentum", "Price momentum"]];
export const GOOD = 7;
export const strong = (fund: number | null | undefined, mom: number | null | undefined) => (fund ?? 0) >= GOOD && (mom ?? 0) >= GOOD;

// ---------------------------------------------------------------- one share
/** 0.013: the price is 1.3% below the all-time high */
export const below = (s: Share) => Math.max(0, 1 - s.price / s.high);
/** at the all-time high: a new one that day, or at most 2% below it */
export const atHigh = (s: Share) => s.new || below(s) <= 0.02;
export const inFive = (s: Share) => s.new || below(s) <= 0.05;
/** "2025-01-16" or, where only the month is known, "2025-01" */
export const when = (d: string) => (d.length > 7 ? day(d) : d ? month(d) : "—");
export const nextResults = (n: string | null) => (n ? { fixed: n[0] === "m", day: n.slice(1) } : null);

// ---------------------------------------------------------------- the five strategies
export const PLANS: Record<Plan, { name: string; what: string; days: number }> = {
  year: { name: "Long base breakout", what: "The first close above a record that has stood for a year or longer.", days: 3 },
  new: { name: "Breakout", what: "The first close above a record that has stood for 20 trading days or longer.", days: 3 },
  lead: { name: "Leader at the high", what: "One of the strongest fifth of all shares makes a new all-time high and closes at its highest closing price ever.", days: 3 },
  back: { name: "Pullback", what: "After a new all-time high the price came back 4% to 15%, and now it turns up again.", days: 3 },
  above: { name: "Buy above the high", what: "The price stands just under an old all-time high. It is bought only if it goes above that high.", days: 5 },
};
export const PLAN_KEYS = Object.keys(PLANS) as Plan[];
export const MOST_DAYS = 63;
/** what the levels count from: the top of the buy range, for "Buy above the high" its lower end */
export const entry = (s: Signal) => (s.k === "above" ? s.lo : s.hi);
/** the four ways a bought signal can go by the rules, as parts of the money after costs, bought at `price` */
export function ways(s: Signal, price: number): { name: string; v: number }[] {
  const g = (p: number) => p / price - 1, [a, b, c] = s.t, cost = 2 * COST;
  return [
    { name: "The stop loss is reached first", v: g(s.sl0) - cost },
    { name: "Target 1, then back to the buying price", v: g(a) / 3 - cost },
    { name: "Targets 1 and 2, then back to target 1", v: (2 * g(a) + g(b)) / 3 - cost },
    { name: "All three targets", v: (g(a) + g(b) + g(c)) / 3 - cost },
  ];
}
