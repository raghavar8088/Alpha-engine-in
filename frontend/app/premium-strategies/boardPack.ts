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
//
// The modules that show a part of this desk read their market's file too, and what spans every market ("all": the All accounts tab, the
// 100-channel list) reads the four files together (1 Jan 2027, the owner: "do the same fix on those pages too"). Two pages that only want
// one evening job's part of the desk's status have that part in a file of its own (deskPart).
import { apiFetch } from "../../lib/api";
import type { Extra } from "./factorMath";
import type { Account, Summary } from "./PaperDesk";

export type PackTab = "indian" | "crypto" | "gold" | "global";
/** the file's name in the folder the jobs' own files are served from (/api/premium-paper/live-versions) */
const FILE: Record<PackTab, string> = { indian: "o_t990", crypto: "o_t991", gold: "o_t992", global: "o_t993" };
export const PACK_TABS = Object.keys(FILE) as PackTab[];
/** a market tab, or the whole desk: every account of the four files */
export type BoardTab = PackTab | "all";
/** the parts of the desk's status that a page of their own reads */
const PART = { stock_calls: "o_t994", ath_stocks: "o_t995" };
const STALE_MIN = 15, LATE_MIN = 5;
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
const fileUrl = (name: string) => `${API_URL}/api/premium-paper/live-versions/${name}.bin`;
const urlOf = (tab: PackTab) => fileUrl(FILE[tab]);

/** One day of one book: its closed trades added up on their session date, as dailyPnl.ts analyse does. */
export type PackDay = { date: string; pnl: number; trades: number; wins: number; losses: number; won: number; lost: number; provisional: boolean };
type Raw = { v: number; tab: PackTab; at: number; status: Summary["status"]; accK: string[]; acc: unknown[][]; bookK: string[]; books: unknown[][];
  dates: string[]; days: number[][]; x?: number[][] };
/** `extras`: what a book's days cannot say of its single trades (factors.tsx); empty in a file from before 2 Jan 2027. */
export type Pack = { summary: Summary; at: number; days: Map<string, PackDay[]>; extras: Map<string, Extra> };
const minutes = (p: { at: number }) => (Date.now() / 1000 - p.at) / 60;
/** Too old to pass for the figures of now: the page says of when they are. */
export const packLate = (p: Pack) => minutes(p) > LATE_MIN;

let shown: Pack | null = null;
/** The page says which file its figures come from (null: from the desk itself), before the rows that read their days are drawn. */
export const packShown = (p: Pack | null) => { shown = p; };
/** A book's days when they are in the file on the screen (no market: all of the account's books together); undefined: they come from its
 *  trades, as before. */
export const packedDays = (id: string, mkt: string | null | undefined): PackDay[] | undefined =>
  (!shown ? undefined : mkt ? shown.days.get(`${id}|${mkt}`) : accountDays(shown, id));

/** The same for its sum of squared results and its five biggest winners; undefined: not in the file. */
export const packedExtra = (id: string, mkt: string | null | undefined): Extra | undefined =>
  (!shown ? undefined : mkt ? shown.extras.get(`${id}|${mkt}`) : accountExtra(shown, id));

type Books = Record<string, { mkt: string }[]>;
const booksOf = (p: Pack) => (p.summary.status as { books?: Books }).books ?? {};
const wholes = new WeakMap<Pack, Map<string, PackDay[]>>();
/** An account's days over all its books: a day on which it closed trades on two markets is one day. A file has all books of its accounts. */
function accountDays(p: Pack, id: string): PackDay[] | undefined {
  let of = wholes.get(p);
  if (!of) wholes.set(p, (of = new Map()));
  const had = of.get(id);
  if (had) return had;
  const lists = (booksOf(p)[id] ?? []).map((b) => p.days.get(`${id}|${b.mkt}`) ?? []).filter((ds) => ds.length);
  if (!lists.length && !booksOf(p)[id]) return undefined;
  const by = new Map<string, PackDay>();
  if (lists.length > 1) {
    lists.forEach((ds) => ds.forEach((d) => {
      const x = by.get(d.date);
      if (!x) { by.set(d.date, { ...d }); return; }
      x.pnl += d.pnl; x.trades += d.trades; x.wins += d.wins; x.losses += d.losses; x.won += d.won; x.lost += d.lost;
      x.provisional = x.provisional || d.provisional;
    }));
  }
  const days = lists.length > 1 ? [...by.values()].sort((a, b) => a.date.localeCompare(b.date)) : lists[0] ?? [];
  of.set(id, days);
  return days;
}

const wholeExtras = new WeakMap<Pack, Map<string, Extra>>();
function accountExtra(p: Pack, id: string): Extra | undefined {
  let of = wholeExtras.get(p);
  if (!of) wholeExtras.set(p, (of = new Map()));
  const had = of.get(id);
  if (had) return had;
  const xs = (booksOf(p)[id] ?? []).map((b) => p.extras.get(`${id}|${b.mkt}`));
  if (!xs.length || xs.some((x) => !x)) return undefined;
  const x = { sq: xs.reduce((s, y) => s + y!.sq, 0), top: xs.flatMap((y) => y!.top).sort((a, b) => b - a).slice(0, 5) };
  of.set(id, x);
  return x;
}

let lastAll: { of: Pack[]; pack: Pack } | null = null;
/** The whole desk from its four files: an account that is in two of them (it trades on both markets) is taken from the first, with its books. */
function together(of: Pack[]): Pack {
  if (lastAll?.of.every((p, i) => p === of[i])) return lastAll.pack;
  const accounts: Account[] = [], books: Books = {}, days: Pack["days"] = new Map(), extras: Pack["extras"] = new Map(), segments: Record<string, unknown> = {};
  of.forEach((p) => {
    Object.assign(segments, (p.summary.status as { segments?: Record<string, unknown> }).segments);
    const mine = booksOf(p);
    p.summary.accounts.forEach((a) => {
      if (books[a.id]) return;
      accounts.push(a);
      books[a.id] = mine[a.id] ?? [];
      books[a.id].forEach((b) => { const k = `${a.id}|${b.mkt}`, ds = p.days.get(k), x = p.extras.get(k); if (ds) days.set(k, ds); if (x) extras.set(k, x); });
    });
  });
  const status = Object.assign({}, ...[...of].reverse().map((p) => p.summary.status), { books, segments }) as Summary["status"];
  const pack = { summary: { accounts, status, configured: true }, at: Math.min(...of.map((p) => p.at)), days, extras };
  lastAll = { of, pack };
  return pack;
}
const four = (ps: (Pack | undefined)[]) => (ps.every(Boolean) ? together(ps as Pack[]) : undefined);

const STEP = 8;      // numbers a day: date's place, P&L, trades, wins, losses, won, lost, provisional
const unzip = (buf: ArrayBuffer) => new Response(new Blob([buf]).stream().pipeThrough(new DecompressionStream("gzip"))).json();
async function open(buf: ArrayBuffer): Promise<Pack> {
  const raw = (await unzip(buf)) as Raw;
  if (raw.v !== 1) throw new Error("This file is of another version.");
  const accounts = raw.acc.map((r) => { const a: Record<string, unknown> = {}; raw.accK.forEach((k, i) => { a[k] = r[i]; }); return a as unknown as Account; });
  const books: Record<string, Record<string, unknown>[]> = {}, days: Pack["days"] = new Map(), extras: Pack["extras"] = new Map();
  raw.books.forEach((r, n) => {
    const id = r[0] as string, b: Record<string, unknown> = {}, f = raw.days[n], ds: PackDay[] = [];
    raw.bookK.forEach((k, i) => { b[k] = r[i + 1]; });
    (books[id] ??= []).push(b);
    for (let i = 0; i < f.length; i += STEP) {
      ds.push({ date: raw.dates[f[i]], pnl: f[i + 1], trades: f[i + 2], wins: f[i + 3], losses: f[i + 4], won: f[i + 5], lost: f[i + 6], provisional: !!f[i + 7] });
    }
    days.set(`${id}|${b.mkt}`, ds);
    const x = raw.x?.[n];
    if (x) extras.set(`${id}|${b.mkt}`, { sq: x[0], top: x.slice(1) });
  });
  return { summary: { accounts, status: { ...raw.status, books } as Summary["status"], configured: true }, at: raw.at, days, extras };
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
export const packNow = (tab: BoardTab): Pack | undefined => (tab === "all" ? four(PACK_TABS.map((t) => now.get(t))) : now.get(tab));
/** The last good file still stands for the figures of now: one missed read changes nothing, the next one is a minute away. */
export const packGood = (tab: BoardTab) => { const p = packNow(tab); return !!p && minutes(p) <= STALE_MIN; };

/** The file at hand: read ahead, or kept from the last visit; undefined: none, or the newest one is here already. */
export async function packKept(tab: BoardTab): Promise<Pack | undefined> {
  if (tab === "all") return four(await Promise.all(PACK_TABS.map(async (t) => now.get(t) ?? (await packKept(t)) ?? now.get(t))));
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
export async function loadPack(tab: BoardTab): Promise<Pack> {
  if (tab === "all") return together(await Promise.all(PACK_TABS.map((t) => loadPack(t))));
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

/** The Crypto or the Gold tab's trades at one lot and 10x, or the Indian Market's options at one lot without leverage (in rupees) (1 Jan 2027, premium-paper-service/fast_board/one_lot.py), in dollars: every strategy's figures,
 *  and its trades, read when one is opened. Old files are refused, as the boards' own. */
async function lotFile<T>(name: string): Promise<T & { at: number }> {
  const r = await fetch(fileUrl(name), { cache: "no-store" });
  if (!r.ok) throw new Error(r.status === 404 ? "the one-lot figures have not been written yet" : `could not read the one-lot figures (${r.status})`);
  const raw = await unzip(await r.arrayBuffer());
  if (raw.v !== 1 || minutes(raw) > STALE_MIN) throw new Error("the one-lot figures are more than 15 minutes old");
  return raw;
}
export type LotFile = { at: number; fx: number; lev: number; keys: string[]; dates: string[]; rows: unknown[][]; show: string[]; open: unknown[][]; closed: unknown[][] };
export type LotTab = "crypto" | "gold" | "india";
const LOT_FILES: Record<LotTab, [figures: string, trades: string]> = { crypto: ["o_t996", "o_t997"], gold: ["o_t998", "o_t999"], india: ["o_t988", "o_t989"] };
export const loadLots = (tab: LotTab) => lotFile<LotFile>(LOT_FILES[tab][0]);
type LotTrades = { at: number; show: string[]; books: Record<string, [unknown[][], unknown[][]]> };
const lotTrades = new Map<LotTab, { p: Promise<LotTrades>; at: number }>();
export function loadLotTrades(tab: LotTab): Promise<LotTrades> {
  const had = lotTrades.get(tab);
  if (had && Date.now() - had.at <= 120_000) return had.p;
  const p = lotFile<LotTrades>(LOT_FILES[tab][1]);
  lotTrades.set(tab, { p, at: Date.now() });
  p.catch(() => { if (lotTrades.get(tab)?.p === p) lotTrades.delete(tab); });
  return p;
}

/** One evening job's part of the desk's status (a few hundred KB at most), for the page that shows only that; the desk's whole answer (6 MB) when
 *  there is no such file or the job that writes it has stopped. */
export async function deskPart(name: keyof typeof PART) {
  try {
    const r = await fetch(fileUrl(PART[name]), { cache: "no-store" });
    const raw = r.ok ? await unzip(await r.arrayBuffer()) : null;
    if (raw?.v === 1 && minutes(raw) <= STALE_MIN) return raw.part;
  } catch { /* the desk itself has it too */ }
  return (await apiFetch("/api/premium-paper/summary"))?.status?.[name];
}
