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
