// A market tab's whole board in one ready-made file (30 Dec 2026, the owner: "load the data in less time, in a fraction of a second").
//
// The page read every account of the desk (5.4 MB) and then, for the Rank and the day boxes, the trades of every strategy one by one:
// 1,854 requests on Options & F&O. It only ever added those trades up by day. premium-paper-service/fast_board adds them up once for
// everybody, every two minutes, into one gzipped file a tab: its accounts, their books and each book's days. The trades themselves are
// still read when a strategy is opened. Nothing here is a second truth: the figures are the desk's own records.
//
//   * the last file is kept in this browser and shown at once on the next visit, with its time, while the new one loads; the sign-in
//     form deletes it, so nothing is left on a device that was logged out (forgetPacks);
//   * a file older than STALE_MIN means the job has stopped: the page then reads the desk directly, as before, never old figures as new;
//   * the days belong to the file on the screen (packShown): an older or later file never mixes into it.
import type { Account, Summary } from "./PaperDesk";

export type PackTab = "indian" | "crypto" | "gold" | "global";
/** the file's name in the folder the jobs' own files are served from (/api/premium-paper/live-versions) */
const FILE: Record<PackTab, string> = { indian: "o_t990", crypto: "o_t991", gold: "o_t992", global: "o_t993" };
export const PACK_TABS = Object.keys(FILE) as PackTab[];
const STALE_MIN = 15, LATE_MIN = 5;
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const urlOf = (tab: PackTab) => `${API_URL}/api/premium-paper/live-versions/${FILE[tab]}.bin`;

/** One day of one book: its closed trades added up on their session date, as dailyPnl.ts analyse does. */
export type PackDay = { date: string; pnl: number; trades: number; wins: number; losses: number; won: number; lost: number; provisional: boolean };
type Raw = { v: number; tab: PackTab; at: number; status: Summary["status"]; accK: string[]; acc: unknown[][]; bookK: string[]; books: unknown[][];
  dates: string[]; days: number[][] };
export type Pack = { summary: Summary; at: number; days: Map<string, PackDay[]> };
const minutes = (p: Pack) => (Date.now() / 1000 - p.at) / 60;
/** Too old to pass for the figures of now: the page says of when they are. */
export const packLate = (p: Pack) => minutes(p) > LATE_MIN;

let shown: Pack | null = null;
/** The page says which file its figures come from (null: from the desk itself), before the rows that read their days are drawn. */
export const packShown = (p: Pack | null) => { shown = p; };
/** A book's days when they are in the file on the screen; undefined: they come from its trades, as before. */
export const packedDays = (id: string, mkt: string | null | undefined): PackDay[] | undefined => (mkt ? shown?.days.get(`${id}|${mkt}`) : undefined);

const STEP = 8;      // numbers a day: date's place, P&L, trades, wins, losses, won, lost, provisional
async function open(buf: ArrayBuffer): Promise<Pack> {
  const raw = (await new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"))).json()) as Raw;
  if (raw.v !== 1) throw new Error("This file is of another version.");
  const accounts = raw.acc.map((r) => { const a: Record<string, unknown> = {}; raw.accK.forEach((k, i) => { a[k] = r[i]; }); return a as unknown as Account; });
  const books: Record<string, Record<string, unknown>[]> = {}, days: Pack["days"] = new Map();
  raw.books.forEach((r, n) => {
    const id = r[0] as string, b: Record<string, unknown> = {}, f = raw.days[n], ds: PackDay[] = [];
    raw.bookK.forEach((k, i) => { b[k] = r[i + 1]; });
    (books[id] ??= []).push(b);
    for (let i = 0; i < f.length; i += STEP) {
      ds.push({ date: raw.dates[f[i]], pnl: f[i + 1], trades: f[i + 2], wins: f[i + 3], losses: f[i + 4], won: f[i + 5], lost: f[i + 6], provisional: !!f[i + 7] });
    }
    days.set(`${id}|${b.mkt}`, ds);
  });
  return { summary: { accounts, status: { ...raw.status, books } as Summary["status"], configured: true }, at: raw.at, days };
}

// ── the last file, kept in this browser ──────────────────────────────────────────────────────────────────────────────────────
function store<T>(mode: IDBTransactionMode, ask: (s: IDBObjectStore) => IDBRequest<T>): Promise<T | undefined> {
  return new Promise((done) => {
    try {
      const o = indexedDB.open("premium-boards", 1);
      o.onupgradeneeded = () => { o.result.createObjectStore("files"); };
      o.onerror = () => done(undefined);
      o.onsuccess = () => {
        const q = ask(o.result.transaction("files", mode).objectStore("files"));
        q.onsuccess = () => { done(q.result); o.result.close(); };
        q.onerror = () => { done(undefined); o.result.close(); };
      };
    } catch { done(undefined); }
  });
}

/** Run while the page's HTML is still being read: the first tab's file is on its way before the page's code has arrived. */
export const EARLY = `window.__pb=fetch(${JSON.stringify(urlOf("indian"))},{cache:"no-store"}).then(function(r){return r.ok?r.arrayBuffer():null}).catch(function(){return null});`;
type Early = { __pb?: Promise<ArrayBuffer | null> };

/** Nothing of the boards stays in this browser: the sign-in form calls it, which every log-out and every ended sign-in lead to. */
export function forgetPacks() {
  try { indexedDB.deleteDatabase("premium-boards"); } catch { /* no storage: nothing was kept */ }
}

const now = new Map<PackTab, Pack>(), ahead = new Map<PackTab, ArrayBuffer>(), come = new Set<PackTab>();
/** What this page already holds of a tab: a tab opened before shows at once. */
export const packNow = (tab: PackTab) => now.get(tab);
/** The last good file still stands for the figures of now: one missed read changes nothing, the next one is a minute away. */
export const packGood = (tab: PackTab) => { const p = now.get(tab); return !!p && minutes(p) <= STALE_MIN; };

/** The file at hand: read ahead, or kept from the last visit; undefined: none, or the newest one is here already. */
export async function packKept(tab: PackTab): Promise<Pack | undefined> {
  const buf = ahead.get(tab) ?? await store<ArrayBuffer>("readonly", (s) => s.get(tab));
  if (!buf || come.has(tab)) return undefined;
  const p = await open(buf).catch(() => undefined);
  return now.has(tab) ? undefined : p;
}

async function newest(tab: PackTab): Promise<ArrayBuffer> {
  const w = window as unknown as Early, early = tab === "indian" ? w.__pb : undefined;
  if (early) { w.__pb = undefined; const buf = await early; if (buf) return buf; }
  const r = await fetch(urlOf(tab), { cache: "no-store" });
  if (!r.ok) throw new Error(`Could not read the board (${r.status}).`);
  return r.arrayBuffer();
}
const keep = (tab: PackTab, buf: ArrayBuffer) => { void store("readwrite", (s) => s.put(buf, tab)); };

/** The newest file of a tab. Throws when there is none or the job that writes it has stopped. */
export async function loadPack(tab: PackTab): Promise<Pack> {
  const buf = await newest(tab);
  come.add(tab);
  const p = await open(buf);
  if (minutes(p) > STALE_MIN) throw new Error("The board's file is old.");
  now.set(tab, p);
  keep(tab, buf);
  return p;
}

/** Reads another tab's file ahead, without opening it: the tab then shows at once when it is clicked. */
export async function packAhead(tab: PackTab): Promise<void> {
  if (now.has(tab) || ahead.has(tab)) return;
  const buf = await newest(tab);
  ahead.set(tab, buf);
  keep(tab, buf);
}
