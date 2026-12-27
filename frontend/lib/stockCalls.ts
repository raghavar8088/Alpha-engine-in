// Premium stock trade calls (27 Dec 2026): the data of the page /premium-stock-calls. PAPER ONLY, nothing here can place an order.
//
// Three sources:
//   1. /stock-calls/2026.sealed.json       every call of 1 January to 24 December 2026, worked out afterwards with the same rules (a fixed file)
//   2. /api/premium-paper/summary       status.stock_calls: what the server's evening job adds since then (new calls, and how the open ones went on)
//   3. /api/screener/momentum           prices of the Nifty 500 shares during the day; for every other share the last closing price is shown
// All of them are locked (AES-256-GCM): the browser opens them with the owner's password, which is nowhere in the app or on the server.
// Candles: /stock-calls/2026-candles.sealed.json for finished calls of 2026 (read only when a call is opened), status.stock_calls.k for the others.

import { apiFetch } from "./api";

export type Horizon = "long" | "short" | "swing";
/** wait: made, not bought yet. open: bought. part: at least one target reached, a part is sold. done: everything is sold. void: never bought. */
export type CallState = "wait" | "open" | "part" | "done" | "void";
/** [day, what, price, part of the shares]; "cash": rupees a share, "split": factor of all levels */
export type CallEvent = [string, string, number, number];

export interface Call {
  id: string; h: Horizon; sym: string; name: string; sec: string; made: string;
  /** 1: worked out afterwards, 0: made live by the server */
  back: 0 | 1;
  /** closing price of the evening of the call */
  c: number; lo: number; hi: number; sl0: number; sl: number; t: number[]; st: CallState; ev: CallEvent[];
  why: { place: number; score: number; above: number; traded: number; month: number; day: number; atr: number; from20: number };
  /** [day, price paid, the same price after splits and demergers] */
  buy?: [string, number, number]; left?: number; got?: number; hit?: number;
  end?: [string, number | null, string]; res?: number;
  /** [day, closing price, the one before]: open calls only */
  last?: [string, number, number]; until?: string;
}

export interface Series { from: number; days: string[]; o: number[]; h: number[]; l: number[]; c: number[]; closesOnly: boolean }
export interface Fixed { from: string; to: string; pot: number; money: number; calls: Call[]; value: [string, number][]; index: [string, number][] }
export interface Live {
  day: string; next: string; checked?: string; problem?: string | null; calls: Call[]; days: string[]; k: Record<string, number[]>;
  line: Record<string, (string | number)[]>; value: [string, number, number][]; index: [string, number][];
}
/** Prices of this moment, and whether a trading day has begun since the last closing prices: only then they are used. */
export interface Quotes { map: Map<string, number>; fresh: boolean }

export const LIVE_FROM = "2026-12-28";
export const COST = 0.0025;
export const STAKE = 100_000;

export const HORIZONS: Record<Horizon, { name: string; stop: number; goals: number[]; parts: number[]; days: number; time: string; open: number; week: number }> = {
  long: { name: "Long term", stop: 12, goals: [20, 35], parts: [0.5, 0.5], days: 250, time: "3 to 12 months", open: 10, week: 1 },
  short: { name: "Short term", stop: 7, goals: [8, 15, 22], parts: [0.5, 0.25, 0.25], days: 63, time: "1 to 3 months", open: 8, week: 2 },
  swing: { name: "Swing", stop: 5, goals: [6, 10], parts: [0.5, 0.5], days: 21, time: "up to 1 month", open: 5, week: 3 },
};
export const H_KEYS: Horizon[] = ["long", "short", "swing"];

// ---------------------------------------------------------------- reading
let fixedOnce: Promise<Fixed> | null = null;
let candlesOnce: Promise<{ days: string[]; k: Record<string, number[]> }> | null = null;

export interface Sealed { salt: string; rounds: number; iv: string; data: string }
/** No password yet on this browser, or not the right one. */
export class Locked extends Error {}
const KEEP = "premium-stock-calls-key";
let memory: string | null = null;                                          // for a browser that keeps nothing: until the page is closed
const bytes = (b64: string) => Uint8Array.from(atob(b64), (c) => c.charCodeAt(0));
function kept(): string | null { try { return localStorage.getItem(KEEP) ?? memory; } catch { return memory; } }

export async function openSealed<T>(s: Sealed, key: string | null = kept()): Promise<T> {
  if (!key) throw new Locked();
  let zipped: ArrayBuffer;
  try {
    const k = await crypto.subtle.importKey("raw", bytes(key), "AES-GCM", false, ["decrypt"]);
    zipped = await crypto.subtle.decrypt({ name: "AES-GCM", iv: bytes(s.iv) }, k, bytes(s.data));
  } catch { throw new Locked(); }
  return new Response(new Blob([zipped]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
}
/** This browser has a key. Whether it is the right one shows when something is opened with it. */
export const hasKey = () => kept() != null;
async function sealedFile(name: string): Promise<Sealed> {
  const r = await fetch(`/stock-calls/${name}`);
  if (!r.ok) throw new Error(`The calls of 2026 could not be read (${r.status}).`);
  return r.json();
}
async function file<T>(name: string): Promise<T> {
  return openSealed<T>(await sealedFile(name));
}

/** Opens the calls on this browser. False: not the right password. */
export async function unlock(password: string): Promise<boolean> {
  const s = await sealedFile("2026.sealed.json"), text = password.trim().toLowerCase().replace(/\s+/g, "-");
  if (!text) return false;
  const k = await crypto.subtle.importKey("raw", new TextEncoder().encode(text), "PBKDF2", false, ["deriveBits"]);
  const raw = new Uint8Array(await crypto.subtle.deriveBits({ name: "PBKDF2", hash: "SHA-256", salt: bytes(s.salt), iterations: s.rounds }, k, 256));
  const key = btoa(String.fromCharCode(...raw));
  try { await openSealed(s, key); } catch (e) { if (e instanceof Locked) return false; throw e; }
  memory = key;
  try { localStorage.setItem(KEEP, key); } catch { /* memory does it */ }
  return true;
}
export function lock() {
  memory = null; fixedOnce = null; candlesOnce = null;
  try { localStorage.removeItem(KEEP); } catch { /* nothing was kept */ }
}
export function loadFixed(): Promise<Fixed> {
  fixedOnce ??= file<Fixed>("2026.sealed.json").catch((e) => { fixedOnce = null; throw e; });
  return fixedOnce;
}
export async function loadLive(): Promise<Live | null> {
  const d = await apiFetch("/api/premium-paper/summary");
  const s = d?.status?.stock_calls;
  if (s?.sealed) return { ...(await openSealed<Live>(s.sealed)), checked: s.checked, problem: s.problem };
  return s && Array.isArray(s.calls) ? (s as Live) : null;
}
/** Prices during the day. Only the Nifty 500 is there; without an answer the page simply shows the last closing prices. */
export async function loadQuotes(): Promise<Map<string, number>> {
  const d = await apiFetch("/api/screener/momentum?limit=600&min_turnover=0");
  const out = new Map<string, number>();
  if (!d?.quotes_live) return out;
  for (const r of d.rows ?? []) if (r?.symbol && r.ltp > 0) out.set(r.symbol, r.ltp);
  return out;
}
export function unpack(x: number[], days: string[]): Series {
  const s: Series = { from: x[0], days: [], o: [], h: [], l: [], c: [], closesOnly: false };
  for (let i = 1, d = x[0]; i + 3 < x.length; i += 4, d++) {
    if (!x[i + 3]) continue;                                               // no trading on that session
    s.days.push(days[d]); s.o.push(x[i]); s.h.push(x[i + 1]); s.l.push(x[i + 2]); s.c.push(x[i + 3]);
  }
  return s;
}
export async function loadSeries(id: string, live: Live | null): Promise<Series | null> {
  if (live?.k?.[id]) return unpack(live.k[id], live.days);
  const l = live?.line?.[id];
  if (l) {
    const c = l.slice(2).filter((v): v is number => typeof v === "number" && v > 0);
    return { from: 0, days: c.map((_, i) => (i === 0 ? String(l[0]) : i === c.length - 1 ? String(l[1]) : "")), o: c, h: c, l: c, c, closesOnly: true };
  }
  candlesOnce ??= file<{ days: string[]; k: Record<string, number[]> }>("2026-candles.sealed.json").catch((e) => { candlesOnce = null; throw e; });
  const f = await candlesOnce;
  return f.k[id] ? unpack(f.k[id], f.days) : null;
}
/** The fixed calls of 2026, with everything the server knows by now laid over them. */
export function merge(fixed: Fixed, live: Live | null): Call[] {
  const all = new Map(fixed.calls.map((c) => [c.id, c]));
  for (const c of live?.calls ?? []) all.set(c.id, c);
  return [...all.values()];
}

// ---------------------------------------------------------------- one call
export const running = (c: Call) => c.st === "wait" || c.st === "open" || c.st === "part";
export const bought = (c: Call) => !!c.buy;

/** The price to show: the one of this moment if there is one, otherwise the last closing price. A jump of more than a fifth is a split of today,
    which the levels take over in the evening: until then the last closing price stays. */
export function priceOf(c: Call, q: Quotes): { price: number; pct: number | null; now: boolean; day: string } | null {
  if (!c.last) return null;
  const [day, close, before] = c.last, x = q.fresh ? q.map.get(c.sym) : undefined;
  if (x && Math.abs(x / close - 1) < 0.21) return { price: x, pct: (100 * x) / close - 100, now: true, day };
  return { price: close, pct: before ? (100 * close) / before - 100 : null, now: false, day };
}
/** Result of a call after costs, as a part of the money put in (0.05 = 5%); null while it is not bought. */
export function resultOf(c: Call, price?: number | null): number | null {
  if (!c.buy) return null;
  if (c.res != null) return c.res;
  const p = price ?? c.last?.[1];
  return p ? (c.got ?? 0) + ((c.left ?? 0) * p * (1 - COST)) / c.buy[1] - 1 - COST : null;
}
/** What the sold parts have brought so far, on their own money: +8% = sold 8% above the price paid, after costs. */
export function bookedOf(c: Call): number | null {
  const sold = 1 - (c.left ?? 1);
  return c.buy && sold > 0 ? (c.got ?? 0) / sold - 1 - COST : null;
}
export const daysBetween = (a: string, b: string) => Math.round((Date.parse(b) - Date.parse(a)) / 86_400_000);
export const heldDays = (c: Call) => (c.buy ? daysBetween(c.buy[0], c.end?.[0] ?? c.last?.[0] ?? c.buy[0]) : 0);

export type Tone = "buy" | "hold" | "part" | "win" | "loss" | "flat";
export function action(c: Call): { text: string; tone: Tone } {
  if (c.st === "wait") return { text: "Buy", tone: "buy" };
  if (c.st === "open") return { text: "Hold", tone: "hold" };
  if (c.st === "part") return { text: `Hold for target ${(c.hit ?? 0) + 1}`, tone: "part" };
  if (c.st === "void") return { text: "Not bought", tone: "flat" };
  const k = c.end?.[2] ?? "", r = c.res ?? 0;
  if (k.startsWith("T")) return { text: `Target ${k.slice(1)} reached`, tone: "win" };
  if (k === "time") return { text: "Time was over", tone: r > 0 ? "win" : "loss" };
  if (k === "no trading") return { text: "No longer traded", tone: r > 0 ? "win" : "loss" };
  return (c.hit ?? 0) > 0 ? { text: `Target ${c.hit}, then stop loss`, tone: r > 0 ? "win" : "loss" } : { text: "Stop loss", tone: "loss" };
}

// ---------------------------------------------------------------- all calls together
export type Kind = "all" | "live" | "back";
export const ofKind = (c: Call, k: Kind) => k === "all" || (k === "back") === (c.back === 1);

export interface Stats { bought: number; won: number; sum: number; avg: number; best: number; worst: number; held: number; done: number; open: number; openSum: number; soldOut: number }
export function stats(calls: Call[], q: Quotes): Stats {
  const rows = calls.filter(bought).map((c) => ({ c, r: resultOf(c, priceOf(c, q)?.price) ?? 0 }));
  const done = rows.filter((x) => x.c.st === "done"), open = rows.filter((x) => x.c.st !== "done"), rs = rows.map((x) => x.r), sum = rs.reduce((a, b) => a + b, 0);
  return {
    bought: rows.length, won: rs.filter((r) => r > 0).length, sum, avg: rows.length ? sum / rows.length : 0, best: Math.max(0, ...rs), worst: Math.min(0, ...rs),
    held: done.length ? done.reduce((a, x) => a + heldDays(x.c), 0) / done.length : 0, done: done.length, open: open.length, openSum: open.reduce((a, x) => a + x.r, 0),
    soldOut: done.reduce((a, x) => a + x.r, 0),
  };
}

/** One point a session: all calls together in rupees, and the NIFTY 500 with dividends (1 = the start). */
export function history(fixed: Fixed, live: Live | null, k: Kind): { day: string; rs: number; ix: number }[] {
  const ix = new Map(fixed.index), end = fixed.index[fixed.index.length - 1][1];
  for (const [d, v] of live?.index ?? []) if (!ix.has(d)) ix.set(d, end * v);
  const out: { day: string; rs: number; ix: number }[] = [];
  const later = (live?.value ?? []).filter((v) => v[0] > fixed.to);
  if (k !== "live") {
    out.push({ day: fixed.index[0][0], rs: 0, ix: fixed.index[0][1] });
    for (const [d, v] of fixed.value) out.push({ day: d, rs: v, ix: ix.get(d) ?? NaN });
    for (const [d, b, l] of later) out.push({ day: d, rs: k === "all" ? b + l : b, ix: ix.get(d) ?? NaN });
  } else {
    out.push({ day: fixed.to, rs: 0, ix: 1 });
    for (const [d, , l] of later) out.push({ day: d, rs: l, ix: (ix.get(d) ?? NaN) / end });
  }
  return out;
}

/** Sales at a target: each one is an entry of its own under Closed › Part sales. */
export interface PartSale { c: Call; day: string; n: number; price: number; part: number; gain: number }
export function partSales(calls: Call[]): PartSale[] {
  const out: PartSale[] = [];
  for (const c of calls) {
    let level = 0;                                                         // the price paid, in shares of the day of the sale
    for (const [day, what, price, part] of c.ev) {
      if (what === "buy") level = price;
      if (what === "split") level *= price;
      if (/^T\d$/.test(what)) out.push({ c, day, n: Number(what.slice(1)), price, part, gain: price / level - 1 });
    }
  }
  return out.sort((a, b) => b.day.localeCompare(a.day));
}

// ---------------------------------------------------------------- how it is written
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const WEEK = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
export const num = (v: number, dp = 0) => v.toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp });
/** ₹1,404 or ₹973.45: paise only where there are some */
export const rs = (v: number | null | undefined) => (v == null || !Number.isFinite(v) ? "—" : `₹${num(v, Math.abs(v - Math.round(v)) < 0.005 ? 0 : 2)}`);
export const sign = (v: number) => (v > 0 ? "+" : v < 0 ? "−" : "");
export const srs = (v: number | null | undefined) => (v == null || !Number.isFinite(v) ? "—" : `${sign(Math.round(v))}₹${num(Math.abs(Math.round(v)))}`);
/** a part as a percentage with its sign: 0.0512 = +5.1% */
export const sp = (v: number | null | undefined, dp = 1) => { if (v == null || !Number.isFinite(v)) return "—"; const x = Number((100 * v).toFixed(dp)); return `${sign(x)}${num(Math.abs(x), dp)}%`; };
export const pc = (v: number, dp = 0) => `${num(100 * v, dp)}%`;
export const day = (d: string) => (d ? `${Number(d.slice(8, 10))} ${MONTHS[Number(d.slice(5, 7)) - 1]} ${d.slice(0, 4)}` : "—");
export const weekday = (d: string) => `${WEEK[new Date(`${d}T00:00:00Z`).getUTCDay()]} ${day(d)}`;
export const month = (m: string) => `${MONTHS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
export const partWord = (w: number) => (w >= 0.999 ? "all shares" : Math.abs(w - 0.5) < 0.01 ? "half" : Math.abs(w - 0.25) < 0.01 ? "a quarter" : pc(w));
export const cls = (v: number | null | undefined) => (v == null ? "" : v > 0 ? "psc-up" : v < 0 ? "psc-down" : "");

/** The trading day `next` (the first one after the last closing prices) has begun. */
export const begun = (next: string, ms: number) => new Date(ms + (330 - 555) * 60_000).toISOString().slice(0, 10) >= next;
/** NSE is open: Monday to Friday, 9:15 to 15:30 in India. (On a holiday the prices just do not move.) */
export function marketOpen(ms: number): boolean {
  const d = new Date(ms + 330 * 60_000), m = d.getUTCHours() * 60 + d.getUTCMinutes();
  return d.getUTCDay() >= 1 && d.getUTCDay() <= 5 && m >= 555 && m <= 932;
}
