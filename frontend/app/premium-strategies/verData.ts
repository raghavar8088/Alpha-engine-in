// The boards beside the backtest of the originals (27 Dec 2026, the owner's ask): the 10 optimized versions of each strategy over the same two years, and
// the paper trading of both sets, from fresh accounts, since Monday 28 Dec 2026.
//   the versions' two years   /fno-bt/v_*.bin, made on the owner's PC with the engine the paper trading uses (premium-paper-service/fno_versions)
//   the paper trading         /api/premium-paper/live-versions/*.bin, which that job writes every two minutes of a session (the three newer tabs: every five minutes)
// Every file is gzipped JSON. Nothing here can place an order.
import { istDay, loadWho, ofBacktest, once, read, reasonOf, unzip, type BtRecent, type BtRow, type BtWho } from "./btData";
import { KITS, type Kit } from "./btKits";
import type { DbdTrade } from "./dailyPnl";
import type { StripDay } from "./dailyStrip";
import { extraOf, ofRaw, plusTrade, type RawFacts } from "./factorMath";
import { evidence, type RiskBoard, type RiskRow, type Tier } from "./rankEngine";

const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";
export const PAPER_FROM = "2026-12-28";

/** A row of any of these boards. `n`: its account number (a version: ten times its original's, plus 0-9). `ready`: its days are here; `dn`: how many they are,
 *  known before (the versions' two years: their days are read only for the rows on screen). */
export type VerRow = BtRow & { n: number; of: number; what: string; ready: boolean; dn?: number; open: number; openPnl: number;
  seen: { trades: number; pnl: number } | null; unseen: { trades: number; wins: number; pnl: number } | null };

type VerIndex = { days: string[]; split: number; per: number; shards: number; fw: string[]; sw: string[]; ew: string[]; why: string[]; f: number[]; j: number[]; e: number[];
  trades: number[]; wins: number[]; pnl: number[]; won: number[]; lost: number[]; over: number[]; skipped: number[]; ut: number[]; uw: number[]; up: number[]; first: number[]; last: number[];
  rank: number[]; tier: string; score: (number | null)[]; dd: (number | null)[]; bench: number | null; trials: number; counts: Record<Tier, number>; orig: [number, number][];
  studies: Record<string, [number[], number[], number[], number[]]>; recent: [number, string, number, number, number, number, number, number, number, number][] };

const loadVerIndex = (k: Kit) => once(`${k.tab}|v_index`, () => read<VerIndex>("v_index", k));
const verId = (w: BtWho, n: number) => `${w.id}-OPT${(n % 10) + 1}`;
const what = (x: VerIndex, n: number) => `${x.fw[x.f[n]]} · ${x.sw[x.j[n]]} · ${x.ew[x.e[n]]}`;

function light(id: string, rank: number, tier: Tier, score: number | null, trades: number, sessions: number, maxDd: number | null): RiskRow {
  const ev = evidence(trades, sessions);
  return { id, rank, tier, why: "press View all details for the reasons", score, factorScore: score == null ? null : ev.weight ? 50 + (score - 50) / ev.weight : 50, evidence: ev, qualified: "SABC".includes(tier),
    factors: [], checks: [], validation: [], sessions, activeDays: 0, psr: null, dsr: null, sharpe: null, maxDd, worstDay: null, oos: null };
}

export type VerFile = { days: string[]; split: number; rows: VerRow[]; board: RiskBoard; recent: BtRecent[]; ofDays: (has: (study: string) => boolean) => StripDay[]; orig: [number, number][] };
/** The ten strategies that read open interest, on record only since 5 October 2026: their versions' test is as short. */
export const OI_FROM = "2026-10-05";
/** A row's trading days: the days on which it closed a trade, one for each of its boxes. null: not known yet. */
export const daysTraded = (r: VerRow): number | null => (r.ready ? r.days.length : r.dn ?? null);
export const OI = new Set(["NJO-01", "DHT-02", "KSA-01", "E2C-03", "NMN-03", "SKA-01", "ARV-01", "E2C-07", "NMN-04", "NM2-01"]);

/** The versions' two years: every figure at once, the days of the rows on screen when they are asked for (loadVerDays). */
export function loadVersions(k: Kit = KITS.in_options): Promise<VerFile> {
  return once(`${k.tab}|versions`, async () => {
    const [who, x, dn, xs] = await Promise.all([loadWho(k), loadVerIndex(k), read<number[]>("v_dn", k).catch(() => null), read<RawFacts[]>("v_x", k).catch(() => null)]);
    const late = x.days.filter((d) => d >= OI_FROM).length;
    const day = (i: number) => (i < 0 ? "" : x.days[i]);
    const rows = x.f.map((_, n): VerRow => {
      const of = Math.floor(n / 10), w = who[of];
      return { ...w, id: verId(w, n), key: `${verId(w, n)}|${w.mkt}`, n, of, what: what(x, n), trades: x.trades[n], wins: x.wins[n], pnl: x.pnl[n], won: x.won[n], lost: x.lost[n], over: x.over[n],
        skipped: x.skipped[n], skipWhy: x.skipped[n] ? "account empty" : "", shard: of % x.shards, at: Math.floor(of / x.shards), first: day(x.first[n]), last: day(x.last[n]), days: [], ready: false, dn: dn?.[n],
        open: 0, openPnl: 0, seen: { trades: x.trades[n] - x.ut[n], pnl: x.pnl[n] - x.up[n] }, unseen: { trades: x.ut[n], wins: x.uw[n], pnl: x.up[n] }, ...ofRaw(xs?.[n]) };
    });
    const board: RiskBoard = { rows: {}, order: [], counts: x.counts, n: rows.length, srBenchmark: x.bench, trials: x.trials };
    for (const r of rows) board.rows[r.key] = light(r.key, x.rank[r.n], x.tier[r.n] as Tier, x.score[r.n], r.trades, OI.has(who[r.of].id) ? late : x.days.length, x.dd[r.n]);
    const ofDays = (has: (study: string) => boolean) => {
      const p = x.days.map((date): StripDay => ({ date, pnl: 0, trades: 0, wins: 0 }));
      for (const [s, [d, pnl, n, w]] of Object.entries(x.studies)) if (has(s)) d.forEach((i, k) => { p[i].pnl += pnl[k]; p[i].trades! += n[k]; p[i].wins! += w[k]; });
      return p.filter((d) => d.trades);
    };
    return { days: x.days, split: x.split, rows, board, ofDays, orig: x.orig, recent: x.recent.map((t) => ofVersion(who, x, t)) };
  });
}
type RawRecent = VerIndex["recent"][number];
const ofVersion = (who: BtWho[], x: VerIndex, t: RawRecent): BtRecent => {
  const w = who[Math.floor(t[0] / 10)];
  return { id: verId(w, t[0]), mkt: w.mkt, sym: t[1], side: t[2], qty: t[3], entryT: t[4], exitT: t[5], entry: t[6], exit: t[7], pnl: t[8], why: WHY[x.why[t[9]]] ?? x.why[t[9]] };
};
/** The test's newest 40 trades of the Top Grade strategies ("o") or of their versions ("v"): among everybody's newest there is none of theirs. */
export async function loadTopRecent(set: "o" | "v"): Promise<BtRecent[]> {
  const k = KITS.in_options, f = await once("top", () => read<{ o: Parameters<typeof ofBacktest>[0][]; v: RawRecent[] }>("top", k));
  if (set === "o") return f.o.map(ofBacktest);
  const [who, x] = await Promise.all([loadWho(k), loadVerIndex(k)]);
  return f.v.map((t) => ofVersion(who, x, t));
}
const WHY: Record<string, string> = { "as the original": "Its original's exit", "trailing stop": "trail_stop", "back at the entry price": "be_stop", "day end": "time", "time limit": "Time limit", "longest hold": "Longest hold" };

/** Each version's days, and its place (0-100) on each factor among all the versions. */
export type VerDays = { days: StripDay[]; pct: (number | null)[] };
const allDays: Partial<Record<Kit["tab"], Map<number, VerDays>>> = {};
const daysOf = (k: Kit) => (allDays[k.tab] ??= new Map<number, VerDays>());
export const verDaysOf = (n: number, k: Kit = KITS.in_options) => daysOf(k).get(n);
export async function loadVerDays(rows: VerRow[], kit: Kit = KITS.in_options): Promise<void> {
  const x = await loadVerIndex(kit), verDays = daysOf(kit);
  const need = [...new Set(rows.filter((r) => !verDays.has(r.n)).map((r) => Math.floor((x.rank[r.n] - 1) / x.per)))];
  if (!need.length) return;
  const at = await once(`${kit.tab}|v_order`, async () => { const o: number[] = new Array(x.rank.length); x.rank.forEach((k, n) => { o[k - 1] = n; }); return o; });
  await Promise.all(need.map((k) => once(`${kit.tab}|v_r${k}`, async () => {
    const f = await read<[number[], number[], number[], number[], (number | null)[]][]>(`v_r${k}`, kit);
    f.forEach(([gap, pnl, n, w, pct], i) => { let d = 0; verDays.set(at[k * x.per + i], { pct, days: gap.map((g, j) => { d += g; return { date: x.days[d], pnl: pnl[j], trades: n[j], wins: w[j] }; }) }); });
    return true;
  })));
}

const LOT = [65, 30], STEP = [50, 100];
/** Angel One's charges on one option bought and sold: the same sum as the engine's (fnv_core.fees). */
function fees(buy: number, sell: number, q: number): number {
  const bt = buy * q, sv = sell * q, brk = 40, ex = (bt + sv) * 0.0003503, sebi = (bt + sv) * 1e-6;
  return brk + sv * 0.0015 + ex + sebi + bt * 0.00003 + 0.18 * (brk + ex + sebi);
}
type VerTrades = [number, string[], number[], number[], number[], number[], number | number[], number[], [number[], number[], number[], number[], number, number[], number | number[]][]];

// Crypto, Gold and Equity intraday: an original's signals (minutes since the one before, side, instrument, entry in cents or paise, size of one step), then each of
// its ten versions: which signals (gaps), minutes held, exit, steps, why, 0 or [minutes waited, own entry], net rupees
type SpotTrades = [number[], number | number[], string[], number[], number[], number, [number[], number[], number[], number[], number[], 0 | [number[], number[]], number[]][]];
async function loadSpotTrades(r: VerRow, kit: Kit): Promise<DbdTrade[]> {
  const [x, f] = await Promise.all([loadVerIndex(kit), once(`${kit.tab}|v_t${r.shard}`, () => read<SpotTrades[]>(`v_t${r.shard}`, kit))]);
  const [gap, side, syms, sym, ent, step, vs] = f[r.at], [atGap, hold, exit, size, why, own, pnl] = vs[r.n % 10], t: number[] = [];
  gap.reduce((s, g, i) => (t[i] = s + g), 0);
  let i = 0;
  return atGap.map((g, k): DbdTrade => {
    i += g;
    const at = (t[i] + (own ? own[0][k] : 0)) * 60, code = x.why[why[k]], open = hold[k] < 0;
    return { id: `${r.key}|${k}`, date: istDay(at), sym: syms[sym[i]], mkt: r.mkt, side: typeof side === "number" ? side : side[i], qty: Number((size[k] * step).toFixed(6)), entry: (own ? own[1][k] : ent[i]) / 100, exit: exit[k] / 100,
      entry_t: at, exit_t: open ? null : at + hold[k] * 60, pnl: pnl[k], reason: open ? "open" : WHY[code] ?? code, open, sealed: true, heldSec: open ? null : hold[k] * 60 };
  });
}

/** One version's trades of the two years, oldest first. */
export async function loadVerTrades(r: VerRow, kit: Kit = KITS.in_options): Promise<DbdTrade[]> {
  if (kit.tab !== "in_options") return loadSpotTrades(r, kit);
  const [x, f] = await Promise.all([loadVerIndex(kit), once(`v_t${r.shard}`, () => read<VerTrades[]>(`v_t${r.shard}`, kit))]);
  const [u, exps, gap, ei, k50, call, side, ent, vs] = f[r.at];
  const [atGap, hold, exit, lots, whole, why, own] = vs[r.n % 10];
  const t: number[] = [];
  gap.reduce((s, g, i) => (t[i] = s + g), 0);
  let i = 0;
  const out: DbdTrade[] = [];
  atGap.forEach((g, k) => {
    i += g;
    const q = whole ? lots[k] * LOT[u] : lots[k];
    if (!q) return;                                                              // a signal its empty account could not take
    const sd = typeof side === "number" ? side : side[i], cp = call[i] ? 1 : -1;
    const en = (typeof own === "number" ? ent[i] : own[k]) / 100, ex = exit[k] / 100, code = x.why[why[k]];
    out.push({ id: `${r.key}|${k}`, date: istDay(t[i] * 60), sym: `${u ? "BANKNIFTY" : "NIFTY"} ${exps[ei[i]]} ${k50[i] * 50 + cp * (x.j[r.n] - 2) * STEP[u]} ${cp > 0 ? "CE" : "PE"}`, mkt: r.mkt, side: sd, qty: q, entry: en, exit: ex,
      entry_t: t[i] * 60, exit_t: (t[i] + hold[k]) * 60, pnl: Math.round(sd * (ex - en) * q - (sd > 0 ? fees(en, ex, q) : fees(ex, en, q))), reason: WHY[code] ?? code, open: false, sealed: true, heldSec: hold[k] * 60 });
  });
  return out;
}

// -- the paper trading since 28 Dec 2026 ------------------------------------------------------------------------------------------------------------------
type Cols = { sym: string[]; why: string[]; t0: number; a: number[]; s: number[]; sd: number[]; q: number[]; en: number[]; ex: number[]; t: number[]; h: number[]; p: number[]; w: number[]; over: number[]; skip: number[] };
type Hist = { seal: string; days: string[]; trades: number[]; wins: number[]; pnl: number[]; won: number[]; lost: number[]; over: number[]; skipped: number[]; dy: { a: number[]; d: number[]; p: number[]; n: number[]; w: number[] }; recent: Cols };
export type PaperStatus = { asof: number; start: string; days: string[]; seal: Record<string, string>; shards: Record<string, number>; seconds: number };
export type PaperFile = { status: PaperStatus; days: string[]; rows: VerRow[]; recent: BtRecent[]; positions: BtRecent[]; tag: string };

async function live<T>(name: string): Promise<T | null> {
  const r = await fetch(`${API_URL}/api/premium-paper/live-versions/${name}.bin`, { cache: "no-store" });
  if (r.status === 404) return null;                                             // not written yet
  if (!r.ok) throw new Error(`The paper trading could not be read (${r.status}).`);
  return unzip<T>(r);
}
const held = new Map<string, { tag: string; data: unknown }>();
/** The newest copy of a file: read again only when `tag` has moved on. */
async function fresh<T>(name: string, tag: string): Promise<T | null> {
  const k = held.get(name);
  if (k?.tag === tag) return k.data as T;
  const data = await live<T>(name);
  if (data) held.set(name, { tag, data });
  return data;
}
/** What the finished trades say beyond their days, {account: [squares, biggest winners]}, one file a list (premium-paper-service/fast_board/factors.py). null: not there,
 *  or not yet made from the same finished days as the list. */
export async function tradeFacts(name: string, seal: string): Promise<Record<string, number[]> | null> {
  const f = await fresh<{ seal: string; x: Record<string, number[]> }>(name, seal).catch(() => null);
  if (f?.seal === seal) return f.x;
  held.delete(name);
  return null;
}
/** The YV versions' trades added up, as the server has them now (the job writes it anew with every run). */
export const versionSums = () => live<{ x: Record<string, number[]> }>("o_t979").then((f) => f?.x ?? null, () => null);
const FACTS: Record<Kit["tab"], [string, string]> = { in_options: ["o_t970", "o_t971"], crypto: ["o_t972", "o_t973"], gold: ["o_t974", "o_t975"], in_equity: ["o_t976", "o_t977"] };
export const paperStatus = (k: Kit = KITS.in_options) => live<PaperStatus>(k.file("status"));

const trade = (c: Cols, i: number) => ({ sym: c.sym[c.s[i]], side: c.sd[i], qty: c.q[i], entryT: c.t0 + c.t[i], exitT: c.h[i] < 0 ? 0 : c.t0 + c.t[i] + c.h[i], entry: c.en[i] / 100, exit: c.ex[i] / 100, pnl: c.p[i],
  why: WHY[c.why[c.w[i]]] ?? reasonOf(c.why[c.w[i]]) });

/** One set's accounts as the job's files have them now. set "o": the strategies of the backtest; "v": their versions. */
export async function loadPaper(set: "o" | "v", status: PaperStatus, k: Kit = KITS.in_options): Promise<PaperFile> {
  const [who, x, h, now, xs] = await Promise.all([loadWho(k), set === "v" ? loadVerIndex(k) : null, fresh<Hist>(k.file(`${set}_hist`), status.seal[set] ?? ""), fresh<{ asof: number; trades: Cols }>(k.file(`${set}_now`), String(status.asof)),
    tradeFacts(FACTS[k.tab][set === "v" ? 1 : 0], status.seal[set] ?? "")]);
  const N = who.length * (set === "v" ? 10 : 1), days = status.days, shards = status.shards[set];
  const rows = Array.from({ length: N }, (_, n): VerRow => {
    const of = set === "v" ? Math.floor(n / 10) : n, w = who[of], id = x ? verId(w, n) : w.id, g = (k: "trades" | "wins" | "pnl" | "won" | "lost" | "over" | "skipped") => h?.[k][n] ?? 0;
    return { ...w, id, key: `${id}|${w.mkt}`, n, of, what: x ? what(x, n) : "", trades: g("trades"), wins: g("wins"), pnl: g("pnl"), won: g("won"), lost: g("lost"), over: g("over"), skipped: g("skipped"), skipWhy: "",
      shard: Math.floor((n * shards) / N), at: 0, first: "", last: "", days: [], ready: true, open: 0, openPnl: 0, seen: null, unseen: null, x: !xs ? undefined : xs[n] ? extraOf(xs[n]) : { sq: 0, top: [] } };
  });
  h?.dy.a.forEach((a, i) => { rows[a].days.push({ date: h.days[h.dy.d[i]], pnl: h.dy.p[i], trades: h.dy.n[i], wins: h.dy.w[i] }); });
  const recent: (BtRecent & { n: number })[] = [], positions: BtRecent[] = [];
  const c = now?.trades;
  c?.a.forEach((a, i) => {
    const r = rows[a], t = trade(c, i);
    if (c.skip[i]) { r.skipped += 1; if (c.skip[i] === 1) r.skipWhy = "account empty"; return; }
    r.pnl += t.pnl; r.over += c.over[i];
    const row = { id: r.id, mkt: r.mkt, ...t };
    if (!t.exitT) { r.open += 1; r.openPnl += t.pnl; positions.push(row); return; }
    r.trades += 1; r.wins += t.pnl > 0 ? 1 : 0; r.won += Math.max(t.pnl, 0); r.lost += Math.max(-t.pnl, 0);
    if (r.x) r.x = plusTrade(r.x, t.pnl);
    const date = istDay(t.entryT), d = r.days.find((y) => y.date === date);
    if (d) { d.pnl += t.pnl; d.trades! += 1; d.wins! += t.pnl > 0 ? 1 : 0; } else { r.days.push({ date, pnl: t.pnl, trades: 1, wins: t.pnl > 0 ? 1 : 0 }); }
    recent.push({ ...row, n: a });
  });
  for (const r of rows) if (r.days.length) { r.days.sort((a, b) => a.date.localeCompare(b.date)); r.first = r.days[0].date; r.last = r.days[r.days.length - 1].date; }
  h?.recent.a.forEach((a, i) => { if (!h.recent.skip[i]) recent.push({ id: rows[a].id, mkt: rows[a].mkt, n: a, ...trade(h.recent, i) }); });
  recent.sort((a, b) => b.exitT - a.exitT);
  positions.sort((a, b) => b.entryT - a.entryT);
  return { status, days, rows, recent, positions, tag: `${status.asof}|${status.seal[set]}` };
}

/** The newest 40 closed trades of a few accounts, from their own files (each read once) and today's. */
export async function loadPaperRecent(set: "o" | "v", rows: VerRow[], status: PaperStatus, k: Kit = KITS.in_options): Promise<BtRecent[]> {
  const of = new Map(rows.map((r) => [r.n, r]));
  const [now, ...files] = await Promise.all([fresh<{ trades: Cols }>(k.file(`${set}_now`), String(status.asof)), ...[...new Set(rows.map((r) => r.shard))].map((n) => fresh<Cols>(k.file(`${set}_t${n}`), status.seal[set] ?? ""))]);
  const out: BtRecent[] = [];
  for (const c of [now?.trades, ...files]) c?.a.forEach((a, i) => { const r = of.get(a); if (r && !c.skip[i] && c.h[i] >= 0) out.push({ id: r.id, mkt: r.mkt, ...trade(c, i) }); });
  return out.sort((a, b) => b.exitT - a.exitT).slice(0, 40);
}

/** One account's paper trades: the finished ones from its file, today's from the newest. */
export async function loadPaperTrades(set: "o" | "v", r: VerRow, status: PaperStatus, k: Kit = KITS.in_options): Promise<DbdTrade[]> {
  const [f, now] = await Promise.all([fresh<Cols>(k.file(`${set}_t${r.shard}`), status.seal[set] ?? ""), fresh<{ trades: Cols }>(k.file(`${set}_now`), String(status.asof))]);
  const out: DbdTrade[] = [];
  for (const [c, sealed] of [[f, true], [now?.trades, false]] as const) {
    c?.a.forEach((a, i) => {
      if (a !== r.n || c.skip[i]) return;
      const t = trade(c, i);
      out.push({ id: `${r.key}|${out.length}`, date: istDay(t.entryT), sym: t.sym, mkt: r.mkt, side: t.side, qty: t.qty, entry: t.entry, exit: t.exitT ? t.exit : null, last: t.exit, entry_t: t.entryT, exit_t: t.exitT || null, pnl: t.pnl,
        reason: t.exitT ? t.why : "open", open: !t.exitT, sealed, heldSec: t.exitT ? t.exitT - t.entryT : null });
    });
  }
  return out;
}
