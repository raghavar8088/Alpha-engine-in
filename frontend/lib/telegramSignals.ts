// Telegram signals (27 Dec 2026): the data of the page /telegram-signals, written every 5 minutes by a job of its own on the server.
// It reads the public web pages of the channels and turns the posts, and the words in their pictures, into calls by fixed rules (no AI).
// A level that a post does not give stays empty. Read only: nothing here can place an order.
// Since 29 Dec 2026 four lists of 100 channels each: shares, option buying, gold, crypto. One packed file for each list.

export type Market = "in" | "gold" | "crypto";
/** a list of channels: the Indian market has two, shares and option buying */
export type Board = "in" | "opt" | "gold" | "crypto";
export interface Signal {
  k: string;
  /** channel, post number, time of the post (IST) */
  c: string; p: number; t: string;
  m: Market; kind: "stock" | "option" | "index" | "gold" | "coin";
  /** symbol, when the name is on NSE's lists; the name to show */
  s?: string; n: string; side: "buy" | "sell";
  e?: number[]; ek?: "above" | "below" | "at" | "cmp" | "range";
  /** targets as prices, or in percent of the entry */
  tp?: number[]; tpp?: number[];
  sl?: number; slp?: number; nosl?: 1;
  hz?: string;
  /** a share to watch: the post gives no price at all */
  watch?: 1;
  /** price seen in the post's picture */
  px?: number;
  /** 1: the share's name was read from the picture, 2: the whole call was */
  pic?: 1 | 2;
  /** last traded price and its time (IST); without a time the market is closed */
  q?: number; qt?: string | null;
  /** an option's last day */
  xd?: string;
  x?: Paper;
}
/** The paper trade of one signal, Rs 10 lakh: waiting, open, all targets hit, stop loss hit, closed at the time limit, not entered, no prices */
export interface Paper {
  s: "wait" | "open" | "tp" | "sl" | "end" | "none" | "na"; w?: "ran" | "stop" | "time" | "old" | "src" | "split" | "liq";
  ep?: number; et?: string; xp?: number; xt?: string | null;
  /** targets hit, of how many; profit or loss in percent, costs taken off */
  h?: number; n?: number; pl?: number;
}
/** o: added by the owner of this page; err: the page of the channel did not open at the last try */
export interface Channel { u: string; n: string; last?: string | null; calls: number; err?: 1; o?: 1 }
/** one list: its channels and their calls of the last days, the newest first */
export interface Signals { at: string; days: number; channels: Channel[]; calls: Signal[] }
/** when the lists were written, with the number of calls and channels in each */
export interface Head { at: string; n: Record<Board, number>; ch: Record<Board, number> }

export const MARKETS: [Market, string][] = [["in", "Indian market"], ["gold", "Gold"], ["crypto", "Crypto"]];
const FILE: Record<Board, number> = { in: 1, gold: 2, crypto: 3, opt: 4 };
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** The job writes JSON, packed (gzip) and spelled in letters, because the way to the browser passes only text. */
async function file<T>(n: number): Promise<T> {
  const r = await fetch(`${API_URL}/api/telegram-signals/image/${n}?at=${Math.floor(Date.now() / 60_000)}`, { cache: "no-store" });
  if (!r.ok) throw new Error(`The signals could not be read (${r.status}).`);
  const bytes = Uint8Array.from(atob((await r.text()).trim()), (c) => c.charCodeAt(0));
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream("gzip"))).json() as Promise<T>;
}
export const loadHead = () => file<Head>(0);
export const loadSignals = (b: Board) => file<Signals>(FILE[b]);

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
export const day = (t: string) => `${Number(t.slice(8, 10))} ${MONTHS[Number(t.slice(5, 7)) - 1] ?? ""}`;
export const weekday = (t: string) => `${["Sunday", "Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday"][new Date(`${t.slice(0, 10)}T00:00:00Z`).getUTCDay()]}, ${day(t)}`;
/** today's date in India, some days back */
export const dateBack = (days: number) => new Date(Date.now() + 19_800_000 - days * 86_400_000).toISOString().slice(0, 10);
export const minutesSince = (t: string) => (Date.now() - new Date(`${t}:00+05:30`).getTime()) / 60_000;

export function price(v: number, m: Market): string {
  const inr = m === "in" || (m === "gold" && v > 15_000);                       // gold and silver of the MCX are in rupees
  const digits = m !== "crypto" || v >= 100 || v <= 0 ? 2 : v >= 1 ? 4 : Math.min(10, Math.ceil(-Math.log10(v)) + 4);
  return (inr ? "₹" : "$") + v.toLocaleString(inr ? "en-IN" : "en-US", { maximumFractionDigits: digits });
}
export const CAPITAL = 1_000_000;
/** the money of so many trades: "₹40 lakh", "₹10.6 crore" */
export const invested = (trades: number) => (trades < 10 ? `₹${trades * 10} lakh` : `₹${plain(trades / 10)} crore`);
/** percent of Rs 10 lakh as "+₹12,345 (+1.23%)" */
export const money = (pct: number, of = CAPITAL) => { const v = Math.round((pct * of) / 100), g = v < 0 ? "−" : v > 0 ? "+" : ""; return { rs: `${g}₹${Math.abs(v).toLocaleString("en-IN")}`, pct: `${g}${Math.abs(pct).toFixed(2)}%` }; };
/** the time of "2026-12-28T19:54" in 12 hours: "7:54 PM" (28 Dec 2026, the owner's ask) */
export const clock = (t: string) => { const h = Number(t.slice(11, 13)); return `${h % 12 || 12}:${t.slice(14, 16)} ${h < 12 ? "AM" : "PM"}`; };
export const at = (t: string) => `${day(t)}${t.length > 10 ? `, ${clock(t)}` : ""}`;

export type Tone = "good" | "bad" | "live" | "none";
export function statusOf(s: Signal): { text: string; tone: Tone; lines: string[] } {
  const x = s.x, p = (v?: number) => (v == null ? "" : price(v, s.m));
  if (!x) return { text: s.watch ? "Watch only" : "Not tracked yet", tone: "none", lines: [] };
  const lines = x.ep != null && x.et ? [`Entered ${p(x.ep)} on ${at(x.et)}`] : [];
  if (x.xt && x.xp != null && x.s !== "open") lines.push(`Closed ${p(x.xp)} on ${at(x.xt)}`);
  const h = x.h ?? 0, n = x.n ?? 0;
  switch (x.s) {
    case "wait": return { text: "Waiting for entry", tone: "none", lines };
    case "open": return h ? { text: `Target ${h} of ${n} hit, rest open`, tone: "good", lines } : { text: "Entered, open", tone: "live", lines };
    case "tp": return { text: n > 1 ? `All ${n} targets hit` : "Target hit", tone: "good", lines };
    case "sl": return { text: h ? `Target ${h} hit, then stop loss` : "Stop loss hit", tone: "bad", lines };
    case "end": return x.w === "liq" ? { text: "All the money lost", tone: "bad", lines } : { text: "Closed, time over", tone: "none", lines };
    case "none": return { text: "Not entered", tone: "none", lines: [x.w === "ran" ? "The target came before the entry price" : x.w === "stop" ? "The price was already past the stop loss" : "The entry price did not come in time"] };
    default: return { text: "Not tracked", tone: "none", lines: [x.w === "old" ? "The prices of that expiry are gone" : x.w === "split" ? "Share split, not followed further" : "No price found for this name"] };
  }
}
export const STATES: [string, string][] = [["", "Every status"], ["wait", "Waiting for entry"], ["open", "Open"], ["tp", "Targets hit"], ["sl", "Stop loss hit"], ["end", "Closed, time over"], ["none", "Not entered"]];

/** the paper account of a set of signals */
export function account(list: Signal[]) {
  let open = 0, closed = 0, won = 0, sum = 0;
  for (const { x } of list) if (x?.pl != null) { sum += x.pl; if (x.s === "open") open++; else { closed++; if (x.pl > 0) won++; } }
  const entered = open + closed;
  return { signals: list.length, entered, open, closed, won, sum, rate: closed ? (won / closed) * 100 : null, avg: entered ? sum / entered : 0 };
}
export function ltpOf(s: Signal): { text: string; small?: string } | null {
  if (s.xd && s.xd < dateBack(0)) return { text: "Expired", small: `on ${day(s.xd)}` };
  if (!s.q) return null;
  return { text: price(s.q, s.m), small: s.qt ? (s.qt.slice(0, 10) === dateBack(0) ? clock(s.qt) : at(s.qt)) : "market closed" };
}
const plain = (v: number) => String(Number(v.toFixed(2)));
const span = (a: number[], f: (v: number) => string) => (a.length > 1 && a[1] !== a[0] ? `${f(a[0])} to ${f(a[1])}` : f(a[0]));

export function entryOf(s: Signal): { text: string; small?: string } {
  if (!s.e?.length) return { text: "Not given", small: s.px ? `${price(s.px, s.m)} on the chart` : undefined };
  const t = span(s.e, (v) => price(v, s.m));
  return s.ek === "above" ? { text: `Above ${t}` } : s.ek === "below" ? { text: `Below ${t}` } : { text: t, small: s.ek === "cmp" ? "price at that time" : undefined };
}
export function targetsOf(s: Signal): string[] {
  if (s.tp?.length) return s.tp.map((v) => price(v, s.m));
  // one percent, from and to, or three and more targets: on 2 Jan 2027 a post with a single one stopped the whole page
  if (s.tpp?.length) { const pc = (v: number) => `${s.side === "buy" ? "+" : "−"}${plain(v)}%`; return s.tpp.length > 2 ? s.tpp.map(pc) : [span(s.tpp, pc)]; }
  return [];
}
export function stopOf(s: Signal): string | null {
  if (s.sl != null) return price(s.sl, s.m);
  if (s.slp != null) return `${plain(s.slp)}% from entry`;
  return s.nosl ? "No stop loss" : null;
}
export const kindWord = (s: Signal) => (s.kind === "option" ? "Option" : s.kind === "index" ? "Index" : s.kind === "stock" ? "Share" : "");
export const postLink = (s: Signal) => `https://t.me/${s.c}/${s.p}`;
/** what an option is on */
export type Under = "NIFTY" | "BANKNIFTY" | "SENSEX" | "index" | "stock";
const OTHER = new Set(["MIDCAPNIFTY", "FINNIFTY", "NIFTYNXT50", "BANKEX"]);
export const underOf = (s: Signal): Under => (s.s === "NIFTY" || s.s === "BANKNIFTY" || s.s === "SENSEX" ? s.s : OTHER.has(s.s ?? "") ? "index" : "stock");
/** the expiry the trade follows, when the post does not name one */
export const expiryOf = (s: Signal) => (s.xd && !/ [A-Z][a-z]{2}$/.test(s.n) ? `Expiry ${day(s.xd)}` : null);
