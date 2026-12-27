// The Backtested Results of Options & F&O (27 Dec 2026, the owner's ask): the files under /fno-bt/, made on the owner's PC from the saved studies and the
// runs that filled their gaps. index.bin: every row's figures; days.bin: every row's days; t<n>.bin: some rows' trades, read when one is opened or ticked.
// Each is gzipped JSON (a .bin, so no server or browser unpacks it on the way). Nothing here is live and nothing can place an order.
import { REASON_LABEL, type DbdTrade } from "./dailyPnl";
import type { StripDay } from "./dailyStrip";

export type BtRow = {
  key: string; id: string; mkt: string; market: string; source: string; name: string; channel: string; capital: number;
  trades: number; wins: number; pnl: number; won: number; lost: number;     // rupees won and lost, whole rupees as every figure here
  over: number;                   // trades taken past the sizing limits, as the paper desk takes them
  skipped: number; skipWhy: string;
  shard: number; at: number; first: string; last: string; days: StripDay[];
};
export type BtRecent = { id: string; mkt: string; sym: string; side: number; qty: number; entryT: number; exitT: number; entry: number; exit: number; pnl: number; why: string };
export type BtFile = { days: string[]; rows: BtRow[]; why: string[]; recent: BtRecent[] };

type RawRow = [string, string, string, string, string, string, number, number, number, number, number, number, number, number, string, number, number, string, string];
type RawTrades = [string[], number[], number[], number[], number | number[], number | number[], number[], number[], number[], number[]];

const VERSION = "3";             // changes with the files, so a browser never mixes two makes of them
export async function unzip<T>(r: Response): Promise<T> {
  if (!r.ok || !r.body) throw new Error(`Could not read the file (${r.status}).`);
  return new Response(r.body.pipeThrough(new DecompressionStream("gzip"))).json() as Promise<T>;
}
export async function read<T>(name: string): Promise<T> {
  return unzip<T>(await fetch(`/fno-bt/${name}.bin?v=${VERSION}`));
}
const kept = new Map<string, Promise<unknown>>();
export function once<T>(key: string, load: () => Promise<T>): Promise<T> {
  let p = kept.get(key) as Promise<T> | undefined;
  if (!p) { p = load(); kept.set(key, p); p.catch(() => kept.delete(key)); }
  return p;
}

/** Why a trade ended, in words. One that was sold in two parts says so: its exit is then the average price of the two sales. */
const PARTS = ", part sold at the first target";
export const reasonOf = (w: string) => (w.endsWith(PARTS) ? `${REASON_LABEL[w.slice(0, -PARTS.length)] ?? w.slice(0, -PARTS.length)}${PARTS} (average price)` : w);

type RawRecent = [string, string, string, number, number, number, number, number, number, number, string];
type RawIndex = { days: string[]; rows: RawRow[]; why: string[]; recent: RawRecent[] };
/** One of a file's newest trades, as the board shows it. */
export const ofBacktest = (t: RawRecent): BtRecent => ({ id: t[0], mkt: t[1], sym: t[2], side: t[3], qty: t[4], entryT: t[5], exitT: t[6], entry: t[7], exit: t[8], pnl: t[9], why: reasonOf(t[10]) });
const loadIndex = () => once("index", () => read<RawIndex>("index"));

/** Who the 1,746 strategies are, in the files' own order: the other boards count their accounts by it. */
export type BtWho = { id: string; mkt: string; market: string; source: string; name: string; channel: string; capital: number };
export const loadWho = () => once("who", async () => (await loadIndex()).rows.map((r): BtWho => ({ id: r[0], mkt: r[1], market: r[2], source: r[3], name: r[4], channel: r[5], capital: r[6] })));

export function loadBacktest(): Promise<BtFile> {
  return once("board", async () => {
    const [ix, dy] = await Promise.all([
      loadIndex(),
      read<[number[], number[], number[], number[]][]>("days")]);
    const rows = ix.rows.map((r, i): BtRow => {
      const [gaps, pnl, n, w] = dy[i];
      let d = 0;
      const days = gaps.map((g, k) => { d += g; return { date: ix.days[d], pnl: pnl[k], trades: n[k], wins: w[k] }; });
      return { key: `${r[0]}|${r[1]}`, id: r[0], mkt: r[1], market: r[2], source: r[3], name: r[4], channel: r[5], capital: r[6], trades: r[7], wins: r[8], pnl: r[9],
        won: r[10], lost: r[11], over: r[12], skipped: r[13], skipWhy: r[14], shard: r[15], at: r[16], first: r[17], last: r[18], days };
    });
    return { days: ix.days, rows, why: ix.why, recent: ix.recent.map(ofBacktest) };
  });
}

export const istDay = (t: number) => new Date((t + 19800) * 1000).toISOString().slice(0, 10);

/** One row's trades, oldest first, as View all details reads them. */
export async function loadBtTrades(row: BtRow): Promise<DbdTrade[]> {
  const [board, shard] = await Promise.all([loadBacktest(), once(`t${row.shard}`, () => read<RawTrades[]>(`t${row.shard}`))]);
  const [syms, gap, held, sym, side, qty, entry, exit, pnl, why] = shard[row.at];
  let t = 0;
  return gap.map((g, i) => {
    t += g;
    return { id: `${row.key}|${i}`, date: istDay(t), sym: syms[sym[i]], mkt: row.mkt, side: typeof side === "number" ? side : side[i], qty: typeof qty === "number" ? qty : qty[i],
      entry: entry[i] / 100, exit: exit[i] / 100, entry_t: t, exit_t: t + held[i], pnl: pnl[i], reason: reasonOf(board.why[why[i]]), open: false, sealed: true, heldSec: held[i] };
  });
}
