// What a strategy leaderboard's rows tell the shared filter bar and the export (7 Dec 2026), without either reaching
// into a page's own state:
//
//   data-lb-id="<id>"          on any element of a row: the strategy's id as its export source names it
//   data-lb-src='<json>'       on the same element: that source (lib/strategyExport.ts ExportSource)
//   data-lb-name / -cap / -mkt the page's own name, capital and market for it (optional labels for the file)
//   data-lb-days="loading" | "ready" | "error"
//                              on the row's Daily performance cell: whether its day-by-day record has been read
//
// and the day boxes themselves (DayStrip) register the days they draw, by their element, here. A cell that reads its days
// only once it is on screen (Premium's DayCells) reads them at once when NEED_DAYS is sent: a date range needs every row.
import type { StripDay } from "../../app/premium-strategies/dailyStrip";
import type { DbdTrade } from "../../app/premium-strategies/dailyPnl";

export type RowDays = { days: StripDay[]; capital?: number };

const reg = new WeakMap<Element, RowDays>();

export function setRowDays(el: Element | null, v: RowDays) {
  if (el) reg.set(el, v);
}

export function rowDaysOf(el: Element | null | undefined): RowDays | undefined {
  return el ? reg.get(el) : undefined;
}

/** Sent by the filter bar when it needs every row's days (a date range, or a day-based filter on a lazy table). */
export const NEED_DAYS = "lb:need-days";

export function needDays() {
  if (typeof window !== "undefined") window.dispatchEvent(new Event(NEED_DAYS));
}

/** The attributes a row's identity carries, as props. */
export function lbAttrs(id: string, src: unknown, label?: { name?: string; capital?: number | null; market?: string }) {
  return {
    "data-lb-id": id,
    "data-lb-src": JSON.stringify(src),
    ...(label?.name ? { "data-lb-name": label.name } : {}),
    ...(label?.capital ? { "data-lb-cap": String(label.capital) } : {}),
    ...(label?.market ? { "data-lb-mkt": label.market } : {}),
  } as Record<string, string>;
}

// ── a row that can be ticked and seen together with others (26 Dec 2026) ─────────────────────────────────────────────
// The owner: "add this feature in all the modules in this application which have the strategy leaderboard tables", of the
// Delta Exchange Live Trading page's tick boxes and combined view. A row says here what it is, where its days are and how
// its trades are read; Together.tsx draws the tick box, the bar and the combined view from that. A page hands it over with
// useRowPick (on an element it already draws) or <RowPickMark> (RowPick.tsx).

/** The words for one kind of record: a paper book, real money, a backtest. */
export type PickWords = { trade: string; after: string; day: string; lead: string; where: string };
export const PAPER: PickWords = { trade: "paper trade", after: "after all costs", day: "trading day", lead: "Paper", where: "paper trading, after all costs" };
export const BACKTEST: PickWords = { trade: "backtest trade", after: "after all costs", day: "trading day", lead: "Backtest", where: "backtest, after all costs" };
export const REAL_ANGEL: PickWords = { trade: "real trade", after: "after Angel One's charges", day: "IST day", lead: "Real money",
  where: "real money on Angel One, after its charges" };
export const REAL_DELTA: PickWords = { trade: "real trade", after: "after Delta's fees", day: "IST day", lead: "Real money",
  where: "real money on Delta Exchange, after its fees" };

export type RowPick = {
  /** which strategies add up together: the page's path is added to it. Two tables with the same board share their ticks */
  board: string;
  /** one set of trades: two rows with the same id are one strategy */
  id: string;
  /** the short name shown in lists; absent, the id */
  code?: string;
  name?: string;
  market?: string;
  /** what its return is measured on; null when unknown */
  capital?: number | null;
  /** "account": its own; "position": its largest position (no capital of its own); "pool": one sum all of them share */
  capKind?: "account" | "position" | "pool";
  words?: PickWords;
  usd?: boolean;
  /** its days, oldest first; undefined: the table has none (they come from its trades); null: still being read */
  days?: StripDay[] | null;
  /** the page's own closed net P&L and trades, used until its days are known */
  net?: number | null;
  trades?: number | null;
  /** changes when it has closed another trade; absent, worked out from its days */
  stamp?: string;
  load: () => Promise<DbdTrade[]>;
  /** its trades if the page has read them already, for a quick look (which ones made the most) without asking the server */
  seen?: () => DbdTrade[] | null;
};

const picks = new WeakMap<Element, RowPick>();
const pickSubs = new Set<(el: Element) => void>();
const SAME: (keyof RowPick)[] = ["board", "id", "code", "name", "market", "capital", "capKind", "words", "usd", "days", "net", "trades", "stamp"];

export function setRowPick(el: Element | null, p: RowPick | null) {
  if (!el) return;
  const had = picks.get(el);
  if (!p) {
    if (had) { picks.delete(el); pickSubs.forEach((f) => f(el)); }
    return;
  }
  if (had && SAME.every((k) => had[k] === p[k])) { had.load = p.load; had.seen = p.seen; return; }
  picks.set(el, p);
  pickSubs.forEach((f) => f(el));
}
export const rowPickOf = (el: Element | null | undefined) => (el ? picks.get(el) : undefined);
/** Told of every row that gets, changes or loses its record. */
export function onRowPicks(f: (el: Element) => void) {
  pickSubs.add(f);
  return () => { pickSubs.delete(f); };
}
