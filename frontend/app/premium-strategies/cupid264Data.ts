// The backtest behind the Cupid tab's Backtested Results (27 Dec 2026, the owner: "show these in the cupid tab"): the 192 Equity intraday and 72 Equity daily paper strategies on the
// Cupid share alone, 26 December 2024 to 24 December 2026, run on the owner's PC with the paper desk's own rules. One file, /cupid264/all.bin: gzipped JSON (a .bin, so no server or
// browser unpacks it on the way), read when the view is opened. Nothing here is live and nothing can place an order.
import type { DbdTrade } from "./dailyPnl";
import type { StripDay } from "./dailyStrip";

export const START = 1_000_000;
/** D: Equity daily. N: in the Equity intraday list, but it keeps shares overnight. S: Equity intraday, closes the same day. */
export type Kind = "D" | "N" | "S";
export type CxTrade = { inM: number; outM: number; side: 1 | -1; entry: number; exit: number; net: number; pnl: number; why: string; half: boolean };   // half: half of it was closed earlier, `exit` is the last half's price, `net` and `pnl` count both
export type CxRow = {
  id: string; kind: Kind; name: string; channel: string; notes: string[];
  rank: number | null;                                           // by the money at the end; null: it never traded
  end: number; pnl: number; ret: number; y1: number; y2: number; fall: number;   // rupees, and % of the money at the start of that time
  trades: number; wins: number; shorts: number; nights: number; twice: number | null;   // twice: the money at the end with double costs
  seen: boolean; clock: boolean;                                 // chosen earlier on these same years; its trades have a time of day
  account: number[]; days: StripDay[]; list: CxTrade[];          // the whole account after each day; the days on which it changed; its trades, oldest first
};
export type CxFile = { dates: string[]; rows: CxRow[]; hold: number[]; night: number[]; day: number[]; holdY1: number; holdY2: number; holdFall: number;
  cost: { free: number; normal: number; double: number; of: number }; letIn: number };

type Raw = { i: string; g: Kind; nm: string; ch: string; e: number | null; a: number | null; b: number | null; f: number | null; n: number; w?: number; c2: number | null; sh: number; nt: number;
  s: number; ck: number; k: string[]; q?: string; t?: string };
type RawFile = { d: number[]; why: string[]; hold: string; night: string; day: string; h: { e: number; a: number; b: number; f: number }; cost: CxFile["cost"]; letIn: number; rows: Raw[] };

const VERSION = "1";                                             // changes with the file, so a browser never keeps an old one
const BASE = Date.UTC(2024, 11, 26);                             // 26 December 2024, 00:00: times are minutes from it, on India's clock
/** India's clock at that minute, as "2025-05-06T09:45:00.000Z" (read the digits, not the zone). */
export const clockAt = (m: number) => new Date(BASE + m * 60000).toISOString();
const n36 = (s: string) => parseInt(s, 36);
/** "a,,-b": the change on each day in rupees, blank for none -> the money after each day. */
const money = (s: string) => { let v = START; return s.split(",").map((x) => (x ? (v += n36(x)) : v)); };
const pct = (x: number | null) => 100 * (x ?? 0);

function rowOf(r: Raw, why: string[], dates: string[], at: Map<number, number>): CxRow {
  const account = r.q == null ? [] : money(r.q);
  const list = (r.t ? r.t.split(";") : []).map((x): CxTrade => {
    const p = x.split(","), inM = n36(p[0]);
    return { inM, outM: inM + n36(p[1]), side: p[2] ? -1 : 1, entry: n36(p[3]) / 100, exit: n36(p[4]) / 100, net: n36(p[5]) / 100, pnl: n36(p[6]), why: why[n36(p[7])], half: p[8] === "1" };
  });
  const shut = account.map(() => 0), won = account.map(() => 0);
  for (const t of list) { const i = at.get(Math.floor(t.outM / 1440)); if (i != null) { shut[i] += 1; if (t.pnl > 0) won[i] += 1; } }
  const days = account.flatMap((v, i) => { const pnl = v - (i ? account[i - 1] : START); return pnl || shut[i] ? [{ date: dates[i], pnl, trades: shut[i], wins: won[i] }] : []; });
  const end = r.e ?? START;
  return { id: r.i, kind: r.g, name: r.nm, channel: r.ch, notes: r.k, rank: null, end, pnl: end - START, ret: (100 * (end - START)) / START, y1: pct(r.a), y2: pct(r.b), fall: pct(r.f),
    trades: r.n, wins: r.w ?? 0, shorts: r.sh, nights: r.nt, twice: r.c2, seen: !!r.s, clock: !!r.ck, account, days, list };
}

async function read(): Promise<CxFile> {
  const res = await fetch(`/cupid264/all.bin?v=${VERSION}`);
  if (!res.ok || !res.body) throw new Error(`Could not read the backtest file (${res.status}).`);
  const f = await new Response(res.body.pipeThrough(new DecompressionStream("gzip"))).json() as RawFile;
  const dates = f.d.map((d) => clockAt(d * 1440).slice(0, 10)), at = new Map(f.d.map((d, i) => [d, i]));
  const rows = f.rows.map((r) => rowOf(r, f.why, dates, at)).sort((a, b) => (b.trades ? 1 : 0) - (a.trades ? 1 : 0) || b.end - a.end || a.id.localeCompare(b.id, "en", { numeric: true }));
  rows.forEach((r, i) => { if (r.trades) r.rank = i + 1; });
  return { dates, rows, hold: money(f.hold), night: money(f.night), day: money(f.day), holdY1: pct(f.h.a), holdY2: pct(f.h.b), holdFall: pct(f.h.f), cost: f.cost, letIn: f.letIn };
}

let kept: Promise<CxFile> | null = null;
export function loadCx(): Promise<CxFile> {
  if (!kept) { kept = read(); kept.catch(() => { kept = null; }); }
  return kept;
}

/** "target, half closed earlier". */
export const endedBy = (t: CxTrade) => `${t.why}${t.half ? ", half closed earlier" : ""}`;

/** Its trades as "See strategies together" reads them. */
export const tickTrades = (r: CxRow): DbdTrade[] => r.list.map((t, i) => {
  const sec = (m: number) => BASE / 1000 + m * 60 - 19800;
  return { id: `${r.id}|${i}`, date: clockAt(t.outM).slice(0, 10), sym: "CUPID", side: t.side, entry: t.entry, exit: t.exit, entry_t: sec(t.inM), exit_t: sec(t.outM), pnl: t.pnl, reason: endedBy(t),
    open: false, sealed: true, heldSec: 60 * (t.outM - t.inM) };
});
