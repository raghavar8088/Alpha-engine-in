// The 10 optimised versions of each NIFTY option-buying strategy from new YouTube videos (27 Dec 2026, the owner's ask), NB-001-O01 to NB-300-O10:
//   their two years' test   /nb-ver/*.bin, made on the owner's PC with the engine that trades them on paper: static, nothing live
//   their paper trading     three kinds of packed text the job on the server keeps (premium-paper-service/nb_versions/nbv_live.py): today ("now"), the
//                           finished days ("hist") and each strategy's finished trades ("NB-001")
// Every one is gzipped JSON. Nothing here can place an order.
import { apiFetch } from "../../lib/api";
import { REASON_LABEL, type DbdTrade } from "./dailyPnl";
import type { StripDay } from "./dailyStrip";
import { extraOf, ofRaw, plusTrade, type Extra, type RawFacts } from "./factorMath";
import { tradeFacts } from "./verData";
import { NNV_LIST } from "./niftyNewVideosData";

export const PER = 10;                                  // versions of a strategy
export const CAPITAL = 1_000_000;                       // rupees each
export const MARKET = "NIFTY options";
/** The strategies that have versions: the first 300, NB-001 to NB-300. The 100 added in the night of 27 December have none. */
export const WITH: typeof NNV_LIST = NNV_LIST.filter((r) => r.test);
export const VERSIONS = WITH.length * PER;
const FILES = "1";                                      // changes with the files, so a browser never mixes two makes of them

/** A version. `n`: its place, ten times its original's plus 0 to 9. */
export type NvRow = {
  key: string; id: string; n: number; of: number; what: string; name: string; by: string;
  trades: number; wins: number; pnl: number; won: number; lost: number; first: string; last: string; days: StripDay[];
  open: number; openPnl: number;
  seen: { trades: number; pnl: number } | null;         // the months it was chosen on
  unseen: { trades: number; pnl: number } | null;       // the months the choice had not seen
  x?: Extra; weeks?: [number, number];                  // for the factor columns (factors.tsx): its single trades, its weeks in profit and its weeks; absent: not read
};
export type NvTrade = { n: number; id: string; sym: string; side: number; qty: number; entryT: number; exitT: number | null; entry: number; exit: number; pnl: number; why: string };
/** An original over the two years: trades and rupees, all of it, the months of the choice, the later ones. */
export type NvOrig = { trades: number; pnl: number; seen: number; unseen: number; unseenTrades: number };
/** What one change did to a trade on average, over all strategies: rupees, in the months of the choice and in the later ones. */
export type NvEffect = { what: string; strategies: number; seen: number; unseen: number };

type Cols = { t0: number; sym: string[]; why: string[]; a: number[]; s: number[]; q: number[]; en: number[]; ex: number[]; t: number[]; h: number[]; p: number[]; w: number[]; sd?: number[]; x?: number[] };
type Index = { days: string[]; split: number; say: string[]; w: number[][]; trades: number[]; wins: number[]; pnl: number[]; won: number[]; lost: number[]; ut: number[]; up: number[]; first: number[]; last: number[];
  of: [number, number, number, number, number][]; effects: [string, number, number, number][];
  o: { wins: number[]; won: number[]; lost: number[]; first: number[]; last: number[] } };
type Now = { asof: number; ran: number; seconds: number; seal: string; start: string; fixed: string; versions: number; trades: number; open: number; pnl: number; day: string; t: Cols };
type Hist = { seal: string; days: string[]; trades: number[]; wins: number[]; pnl: number[]; won: number[]; lost: number[]; dy: { a: number[]; d: number[]; p: number[]; n: number[]; w: number[] } };

const istDay = (t: number) => new Date((t + 19800) * 1000).toISOString().slice(0, 10);
const two = (n: number) => String(n).padStart(2, "0");
export const verId = (n: number) => `${WITH[Math.floor(n / PER)].id}-O${two((n % PER) + 1)}`;

/** Why a trade ended, in words: the engine's own reasons read as they are, the desk's codes by the page's labels. */
const WHY: Record<string, string> = { stop: "Stop on the option's price", target: "Target on the option's price", signal: "Exit signal", time: "Time", "trailing stop": "Trailing stop" };
export function whyText(w: string): string {
  const est = w.endsWith(" (price estimated)"), k = est ? w.slice(0, -18) : w, s = WHY[k] ?? REASON_LABEL[k] ?? k.charAt(0).toUpperCase() + k.slice(1);
  return est ? `${s} (price estimated)` : s;
}

async function gunzip<T>(body: ReadableStream<Uint8Array>): Promise<T> {
  return new Response(body.pipeThrough(new DecompressionStream("gzip") as unknown as ReadableWritablePair<Uint8Array, Uint8Array>)).json() as Promise<T>;
}
const kept = new Map<string, Promise<unknown>>();
function once<T>(key: string, load: () => Promise<T>): Promise<T> {
  let p = kept.get(key) as Promise<T> | undefined;
  if (!p) { p = load(); kept.set(key, p); p.catch(() => kept.delete(key)); }
  return p;
}
const file = <T,>(name: string) => once(name, async () => {
  const r = await fetch(`/nb-ver/${name}.bin?v=${FILES}`);
  if (!r.ok || !r.body) throw new Error(`The backtest file could not be read (${r.status}).`);
  return gunzip<T>(r.body);
});

/** Which of a file's trades a version made, as the page's tables read them. */
function tradeOf(c: Cols, i: number, n: number): NvTrade {
  const entryT = c.t0 + c.t[i] * 60;
  return { n, id: verId(n), sym: c.sym[c.s[i]], side: c.sd ? c.sd[i] : 1, qty: c.q[i], entryT, exitT: c.h[i] < 0 ? null : entryT + c.h[i] * 60, entry: c.en[i] / 100, exit: c.ex[i] / 100, pnl: c.p[i], why: whyText(c.why[c.w[i]]) };
}
const asDbd = (t: NvTrade, i: number, sealed: boolean): DbdTrade => ({ id: `${t.id}|${sealed ? "f" : "t"}${i}`, date: istDay(t.entryT), sym: t.sym, mkt: "NIFTY_OPT", side: t.side, qty: t.qty, entry: t.entry, exit: t.exitT ? t.exit : null, last: t.exit,
  entry_t: t.entryT, exit_t: t.exitT, pnl: t.pnl, reason: t.exitT ? t.why : "open", open: !t.exitT, sealed, heldSec: t.exitT ? t.exitT - t.entryT : null });

function blank(x: Index): NvRow[] {
  return x.w.map((w, n) => {
    const of = Math.floor(n / PER), o = WITH[of], id = verId(n);
    return { key: `${id}|NIFTY_OPT`, id, n, of, what: w.map((k) => x.say[k]).join(" · "), name: o.name, by: o.by, trades: 0, wins: 0, pnl: 0, won: 0, lost: 0, first: "", last: "", days: [], open: 0, openPnl: 0, seen: null, unseen: null };
  });
}

// -- the two years' test ------------------------------------------------------------------------------------------------------------------------------
type Days = [number[], number[], number[], number[]];   // a row's traded days: steps from one to the next, rupees, trades, wins
const stripOf = (x: Index, [gap, pnl, m, w]: Days): StripDay[] => { let d = 0; return gap.map((g, i) => { d += g; return { date: x.days[d], pnl: pnl[i], trades: m[i], wins: w[i] }; }); };
export type NvTest = { days: string[]; split: number; rows: NvRow[]; orig: NvOrig[]; effects: NvEffect[] };
/** Each row's single trades in short, the versions' and then the originals'. */
const facts = () => file<RawFacts[]>("x").catch(() => null);
export const loadTest = () => once("test", async (): Promise<NvTest> => {
  const [x, dy, xs] = await Promise.all([file<Index>("index"), file<Days[]>("days"), facts()]);
  const rows = blank(x).map((r): NvRow => {
    const n = r.n;
    return { ...r, trades: x.trades[n], wins: x.wins[n], pnl: x.pnl[n], won: x.won[n], lost: x.lost[n], first: x.first[n] < 0 ? "" : x.days[x.first[n]], last: x.last[n] < 0 ? "" : x.days[x.last[n]],
      seen: { trades: x.trades[n] - x.ut[n], pnl: x.pnl[n] - x.up[n] }, unseen: { trades: x.ut[n], pnl: x.up[n] }, days: stripOf(x, dy[n]), ...ofRaw(xs?.[n]) };
  });
  return { days: x.days, split: x.split, rows, orig: x.of.map(([trades, pnl, seen, unseenTrades, unseen]) => ({ trades, pnl, seen, unseen, unseenTrades })), effects: x.effects.map(([what, strategies, seen, unseen]) => ({ what, strategies, seen, unseen })) };
});
/** The originals over the same two years: a row each, nothing chosen or changed. Their days stand behind the versions' in the file, their trades have the number PER. */
export const loadOriginals = () => once("originals", async (): Promise<{ days: string[]; rows: NvRow[] }> => {
  const [x, dy, xs] = await Promise.all([file<Index>("index"), file<Days[]>("days"), facts()]), iso = (d: number) => (d < 0 ? "" : x.days[d]);
  return { days: x.days, rows: x.of.map(([trades, pnl], i): NvRow => ({ key: `${WITH[i].id}|NIFTY_OPT`, id: WITH[i].id, n: i * PER, of: i, what: WITH[i].name, name: WITH[i].name, by: WITH[i].by, trades, wins: x.o.wins[i], pnl,
    won: x.o.won[i], lost: x.o.lost[i], first: iso(x.o.first[i]), last: iso(x.o.last[i]), days: stripOf(x, dy[x.w.length + i]), open: 0, openPnl: 0, seen: null, unseen: null, ...ofRaw(xs?.[x.w.length + i]) })) };
});
export async function loadTestTrades(r: NvRow, original = false): Promise<DbdTrade[]> {
  const c = await file<Cols>(`t${String(r.of + 1).padStart(3, "0")}`), v = original ? PER : r.n % PER, out: DbdTrade[] = [];
  c.a.forEach((a, i) => { if (a === v) out.push(asDbd(tradeOf(c, i, r.n), i, true)); });
  return out;
}

// -- the paper trading --------------------------------------------------------------------------------------------------------------------------------
/** A packed text of the job; null: not written yet. */
async function packed<T>(name: string): Promise<T | null> {
  const r = (await apiFetch(`/api/premium-paper/accounts/${encodeURIComponent(`NBV|${name}`)}/trades?limit=1`)) as { trades?: { setup?: string }[] };
  const text = r.trades?.[0]?.setup;
  if (!text) return null;
  return gunzip<T>(new Response(Uint8Array.from(atob(text), (c) => c.charCodeAt(0))).body!);
}
const held = new Map<string, { tag: string; data: unknown }>();
/** The newest copy of a text: read again only when `tag` has moved on. */
async function fresh<T>(name: string, tag: string): Promise<T | null> {
  const k = held.get(name);
  if (k?.tag === tag) return k.data as T;
  const data = await packed<T>(name);
  if (data) held.set(name, { tag, data });
  return data;
}

export type NvPaper = { asof: number; day: string; days: string[]; rows: NvRow[]; recent: NvTrade[]; positions: NvTrade[]; tag: string; seal: string; start: string };
let today: Cols | null = null;
/** Every version's paper account as the job has it now; null: it has not run yet. `had`: what the page shows already (nothing is worked out twice). */
export async function loadPaper(had?: string): Promise<NvPaper | "same" | null> {
  const now = await packed<Now>("now");
  if (!now) return null;
  const tag = `${now.asof}|${now.seal}|${now.trades}|${now.pnl}`;
  if (tag === had) return "same";
  const [x, h, xs] = await Promise.all([file<Index>("index"), now.seal ? fresh<Hist>("hist", now.seal) : Promise.resolve(null), now.seal ? tradeFacts("o_t978", now.seal) : Promise.resolve({} as Record<string, number[]>)]);
  const rows = blank(x).map((r): NvRow => { const f = xs?.[`${WITH[r.of].id}|${r.n % PER}`]; return { ...r, x: !xs ? undefined : f ? extraOf(f) : { sq: 0, top: [] } }; }), days = [...(h?.days ?? [])], recent: NvTrade[] = [], positions: NvTrade[] = [];
  if (h) {
    rows.forEach((r) => { r.trades = h.trades[r.n]; r.wins = h.wins[r.n]; r.pnl = h.pnl[r.n]; r.won = h.won[r.n]; r.lost = h.lost[r.n]; });
    h.dy.a.forEach((a, i) => { rows[a].days.push({ date: h.days[h.dy.d[i]], pnl: h.dy.p[i], trades: h.dy.n[i], wins: h.dy.w[i] }); });
  }
  const c = now.t;
  today = c;
  c.a.forEach((a, i) => {
    const r = rows[a], t = tradeOf(c, i, a);
    r.pnl += t.pnl;
    if (!t.exitT) { r.open += 1; r.openPnl += t.pnl; positions.push(t); return; }
    r.trades += 1; r.wins += t.pnl > 0 ? 1 : 0; r.won += Math.max(t.pnl, 0); r.lost += Math.max(-t.pnl, 0);
    if (r.x) r.x = plusTrade(r.x, t.pnl);
    const date = istDay(t.entryT), d = r.days[r.days.length - 1];
    if (d?.date === date) { d.pnl += t.pnl; d.trades = (d.trades ?? 0) + 1; d.wins = (d.wins ?? 0) + (t.pnl > 0 ? 1 : 0); } else r.days.push({ date, pnl: t.pnl, trades: 1, wins: t.pnl > 0 ? 1 : 0 });
    recent.push(t);
  });
  if (c.a.length && !days.includes(now.day)) days.push(now.day);
  for (const r of rows) if (r.days.length) { r.first = r.days[0].date; r.last = r.days[r.days.length - 1].date; }
  recent.sort((a, b) => (b.exitT ?? 0) - (a.exitT ?? 0));
  positions.sort((a, b) => b.entryT - a.entryT);
  return { asof: now.asof, day: now.day, days, rows, recent: recent.slice(0, 40), positions, tag, seal: now.seal, start: now.start };
}
/** One version's paper trades: the finished days' from its strategy's text, today's from the newest. */
export async function loadPaperTrades(r: NvRow, seal: string): Promise<DbdTrade[]> {
  const f = seal ? await fresh<Cols>(WITH[r.of].id, seal) : null, out: DbdTrade[] = [];
  f?.a.forEach((a, i) => { if (a === r.n % PER) out.push(asDbd(tradeOf(f, i, r.n), i, true)); });
  today?.a.forEach((a, i) => { if (a === r.n) out.push(asDbd(tradeOf(today!, i, r.n), i, false)); });
  return out;
}
