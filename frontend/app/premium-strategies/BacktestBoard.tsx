"use client";

// Backtested Results (27 Dec 2026, the owner: "at the top next to the strategies add one button, name it backtested results; when I click on that the
// same leaderboard should be shown with all the features"): the Options & F&O board of Segments.tsx on the last two years' backtest instead of the
// paper trades - the study filter, tiles, daily performance, risk-adjusted rank, the table with every column, day boxes, calendars, curves, tick boxes,
// filters and View all details. A row that has only a few paper trades can be looked up here. The files are static (btData.ts); nothing is live.
//
// The same day, his next two asks: "inside this tab create one more sub tab ... 10 optimized strategy versions ... with the same structure and the
// features", and all of them on paper from Monday. So this is one board for four lists: the strategies of the backtest or the 10 versions of each
// (verData.ts), each with its two years or with its paper trading since 28 Dec 2026, from fresh accounts. The versions come 200 rows at a time.
//
// And in the evening: the Top Grade strategies (TGN, picked on these same two years) out of both lists and in a tab of their own, "Top Grade Strategies",
// with the same two lists inside it. Every other tab counts, ranks and adds up without them.
import { memo, startTransition, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { BACKTEST, PAPER, setRowDays, type RowPick } from "../../components/leaderboard/lbRegistry";
import LongBody from "../../components/leaderboard/LongBody";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import { whenDrawn } from "../../components/leaderboard/lbRows";
import DayByDay, { type DbdTarget } from "./DayByDay";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "./EquitySpark";
import { RiskRankNote, RiskRankTd, RiskRankTh } from "./RiskRank";
import { KITS, type BoardTab, type Kit } from "./btKits";
import { loadBacktest, loadBtTrades, type BtFile, type BtRecent } from "./btData";
import { REASON_LABEL, type DbdTrade } from "./dailyPnl";
import type { FactorCol, Facts } from "./factorMath";
import { FACTOR_NOTE, FactorTds, FactorThs, factorCsv, factorCsvHeads } from "./factors";
import { DayBlock, DayCalendar, DayLegend, DayStrip, WinLossBar, dayCounts, type StripDay } from "./dailyStrip";
import { MONTHS, inr, istTime, pct, price, rupees, tone } from "./format";
import { FACTORS, factorValues, rankBoard, riskRow, type RiskBoard, type RiskInput, type RiskRow, type Tier } from "./rankEngine";
import type { RankAnswer, RankAsk } from "./rankWorker";
import { useRowSeen } from "./rowSeen";
import { AVG_RET_TITLE, AVG_RS_TITLE, TRADED_TITLE } from "./tradedDays";
import { OI, OI_FROM, PAPER_FROM, daysTraded, loadPaper, loadPaperRecent, loadPaperTrades, loadTopRecent, loadVerDays, loadVerTrades, loadVersions, paperStatus, verDaysOf, type PaperStatus, type VerRow } from "./verData";

const IN = new Intl.NumberFormat("en-IN");
const CSV_HAS: FactorCol[] = ["pf", "dd"];      // the CSV file had these already
const long = (iso: string) => (iso ? `${+iso.slice(8, 10)} ${MONTHS[+iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}` : "");
const INDEX = new Set(["NIFTY", "BANKNIFTY", "NIFTY_D"]);
/** Picked because they did best on these same two years: their results here say nothing about the next ones. */
const CHOSEN = new Set(["nifty_top_grade", "nifty_top10"]);
/** The study with a tab of its own, and how many of the 1,746 are its. */
const TOP = "nifty_top_grade", TOP_N = 21;
const inTop = (study: string) => study === TOP;
const hasTop = (kit: Kit) => kit.tab === "in_options";
/** How many rows a list has: `v` the versions, `top` the Top Grade tab. */
const size = (v: View, top: boolean, kit: Kit) => IN.format((top ? TOP_N : kit.n - (hasTop(kit) ? TOP_N : 0)) * (v === "v" ? 10 : 1));
/** Two studies the live board has no name for yet. */
const NAMES: Record<string, string> = { yt592_videos: "592 NIFTY videos", yt200_videos: "NIFTY option buying, new videos" };
/** How a row was priced, and what to know before trusting it. */
function about(r: Rec): string {
  if (r.kit.tab !== "in_options") return aboutSpot(r);
  if (r.live) {
    const how = INDEX.has(r.mkt) ? `${r.mkt === "BANKNIFTY" ? "Bank Nifty" : "Nifty"} signals on the real option` : "Real option prices";
    if (r.what) return r.trades || r.open ? `${how}. Its original's signals, this version's own rules.` : "Waiting for a signal of its original that fits its rules.";
    return r.trades || r.open ? `${how}. The same trades as its main account, on a fresh account from 28 Dec 2026.` : "Waiting for its next signal.";
  }
  if (!r.trades) return "Its rules found no trade in these two years.";
  if (r.what) return `${r.mkt === "NIFTY_OPTS" ? "Sold Nifty options, real prices" : r.mkt === "BANKNIFTY" ? "Real Bank Nifty option prices" : "Real Nifty option prices"}. Chosen on Dec 2024 to Apr 2026${CHOSEN.has(r.source) ? "; its original was picked on all these months, so this looks better than it is" : ""}.`;
  if (r.mkt === "BANKNIFTY") return "Bank Nifty signals, priced on the real Bank Nifty option: a buy signal buys the at-the-money call, a sell signal the put.";
  if (INDEX.has(r.mkt)) return "Nifty signals, priced on the real Nifty option: a buy signal buys the at-the-money call, a sell signal the put.";
  if (OI.has(r.id)) return "Needs open interest, which is on record only since 5 October 2026: a short test.";
  switch (r.source) {
    case "nifty_top_grade": return r.id === "TGN-21" ? "Real Nifty option prices, 5% of the account in a trade."
      : `Real Nifty option prices, up to 20 lots. Chosen on these same two years, so this looks better than it is.${+r.id.slice(4) <= 10 ? " It lost money in 2020-2024." : ""}`;
    case "nifty_top10": return "Real Nifty option prices, always 1 lot. Chosen on these same two years, so this looks better than it is.";
    case "dw_scalps": return "Real Nifty option prices, its own number of lots. Its settings were chosen partly on these same years.";
    case "nd186_versions": return "Real Nifty option prices, 1% of the account at risk in a trade.";
    case "nifty_videos": return `Real Nifty option prices, ${r.id.endsWith("-10X") ? "10 lots" : "1 lot"} an order. Picked after seeing these results.`;
    case "yt592_videos": case "yt200_videos": return "Real Nifty option prices, 1 lot an order (more where the video says so).";
    // the studies whose live paper trades run on the app's own recording: the same recording here from its first day, so both take the same trades
    default: return "Real Nifty option prices, 1% of the account at risk in a trade. From 5 October 2026 on the prices this app recorded itself, as its live paper trades; before that another source, which can differ by a few points.";
  }
}

/** The same for the three newer tabs (27 Dec 2026). */
const FLOW = new Set(["CP-14", "CP-15", "SH-02"]);         // read who bought and who sold each second: not on record for past years
function aboutSpot(r: Rec): string {
  const opt = r.mkt.endsWith("_OPT"), share = r.kit.tab === "in_equity", gold = r.kit.tab === "gold", picked = r.kit.chosen.has(r.source);
  const how = opt ? `${gold ? "Gold" : "Bitcoin"} options` : share ? "NSE shares, 5-minute prices" : gold ? "Gold prices, minute by minute" : `Delta's ${r.mkt === "ETHUSD" ? "Ether" : "Bitcoin"} prices, minute by minute`;
  if (r.live) return r.what ? (r.trades || r.open ? `${how}. Its original's signals, this version's own rules.` : "Waiting for a signal of its original that fits its rules.")
    : r.trades || r.open ? `${how}. The same trades as its main account, on a fresh account.` : "Waiting for its next signal.";
  if (!r.trades) return FLOW.has(r.id) ? "Needs live order flow, which is not on record for past years: no test possible." : r.id === "CP-24" ? "Compares gold with silver, whose minute prices are not on record here: no test possible." : "Its rules found no trade in these two years.";
  const est = opt ? ", at Delta's mark prices with a measured bid-ask gap" : "";
  if (r.what && gold && opt) return `${how}${est}. Gold options began in July 2026, so its rules come from what worked for other gold strategies.`;
  if (r.what) return `${how}${est}. Chosen on Dec 2024 to Apr 2026${picked ? "; its original was picked on these same years, so this looks better than it is" : ""}.`;
  return `${how}${est}.${picked ? " Picked because it did well on these same years, so this looks better than it is." : ""}${r.id.endsWith("-10X") ? " It trades at 10 times its money." : ""}`;
}

type Rec = VerRow & { sessions: string[]; live: boolean; kit: Kit };
type View = "o" | "v";                                  // the strategies of the backtest, or their versions
type Mode = "test" | "paper";
const PAGE = 200;                                       // versions shown at once

/** The engine's words are a paper desk's; a backtest's say the same of its record (the figures are untouched). */
function inWords(b: RiskBoard, kit: Kit): RiskBoard {
  Object.values(b.rows).forEach((r) => testWords(r, kit));
  return b;
}
function testWords(r: RiskRow, kit: Kit): RiskRow {
  {
    r.why = r.why.replace("forward-testing duration", "length of the test").replace("out-of-sample validation", "last third of the test in profit");
    r.checks = r.checks.map((c) => (c.key === "sessions" ? { ...c, label: "Length of the test" }
      : c.key === "oos" ? { ...c, label: "Last third of the test", need: "net positive" } : c));
    r.validation = r.validation.map((v) => (v.label === "Fees and slippage" ? { ...v, note: kit.fees }
      : v.label === "Market data" ? { ...v, note: kit.data } : v));
  }
  return r;
}

const input = (r: Rec): RiskInput => {
  const byDay = r.days.reduce((s, d) => s + d.pnl, 0), closed = r.pnl - r.openPnl;
  return { id: r.key, capital: r.capital, net: r.pnl, realised: closed, unrealised: r.openPnl, closed: r.trades, wins: r.wins, pf: r.lost > 0 ? r.won / r.lost : r.won > 0 ? Infinity : null,
    days: r.days, sessions: r.sessions, overLimit: r.over, reconciled: Math.abs(byDay - closed) <= 1, equityOk: Math.abs(r.won - r.lost - closed) <= 1, feedStale: false };
};

/** A board of figures only, for lists too long to keep every row's factors on the page. */
function thin(a: Extract<RankAnswer, { ids: string[] }>, recs: Rec[]): RiskBoard {
  const b: RiskBoard = { rows: {}, order: [], counts: a.counts, n: a.ids.length, srBenchmark: a.bench, trials: a.trials };
  a.ids.forEach((id, i) => { b.rows[id] = { id, rank: a.rank[i], tier: a.tier[i] as Tier, why: "press View all details for the reasons", score: a.score[i], factorScore: a.score[i], evidence: { level: "Limited", weight: 1, byTrades: 1, bySessions: 1 },
    qualified: false, factors: [], checks: [], validation: [], sessions: recs[i].sessions.length, activeDays: 0, psr: null, dsr: null, sharpe: null, maxDd: a.dd[i], worstDay: null, oos: null }; });
  return b;
}
let worker: Worker | null = null;
const waiting: ((a: RankAnswer | null) => void)[] = [];
/** The ranking of the versions' paper accounts, worked out beside the page (rankWorker.ts); null: no worker here. */
function ask(q: RankAsk): Promise<RankAnswer | null> {
  try {
    if (!worker) {
      worker = new Worker(new URL("./rankWorker.ts", import.meta.url));
      worker.onmessage = (e: MessageEvent<RankAnswer>) => waiting.shift()?.(e.data);
      worker.onerror = () => { worker = null; waiting.splice(0).forEach((f) => f(null)); };
    }
    const w = worker;
    return new Promise((ok) => { waiting.push(ok); w.postMessage(q); });
  } catch { return Promise.resolve(null); }
}

/** What a board shows, whichever list it is. */
type Model = { days: string[]; rows: Rec[]; board: RiskBoard; recent: BtRecent[]; positions: BtRecent[]; status?: PaperStatus; split?: number; orig?: [number, number][];
  ofDays?: (has: (study: string) => boolean) => StripDay[]; load: (r: Rec) => Promise<DbdTrade[]>; risk: (r: Rec) => Promise<RiskRow | undefined>;
  topRecent: () => Promise<BtRecent[]> };                          // the newest closed trades of the Top Grade rows: `recent` holds the newest of all

/** One tab's share of a list: the Top Grade rows, or all the others, in the list's own order and numbered from 1. The scores stay those against the whole list. */
function part(m: Model, top: boolean): { rows: Rec[]; board: RiskBoard } {
  const rows = m.rows.filter((r) => inTop(r.source) === top), counts: RiskBoard["counts"] = { S: 0, A: 0, B: 0, C: 0, D: 0, F: 0, U: 0 }, by: RiskBoard["rows"] = {};
  const line = rows.map((r) => m.board.rows[r.key]).sort((a, b) => (a.rank ?? 1e9) - (b.rank ?? 1e9));
  line.forEach((q, i) => { by[q.id] = { ...q, rank: i + 1 }; counts[q.tier] += 1; });
  return { rows, board: { ...m.board, rows: by, order: line.map((q) => q.id), counts, n: rows.length } };
}

const own = (r: BtFile["rows"][number], n: number): VerRow => ({ ...r, n, of: n, what: "", ready: true, open: 0, openPnl: 0, seen: null, unseen: null });
function fromBacktest(f: BtFile, kit: Kit): Model {
  const late = f.days.filter((d) => d >= OI_FROM);
  const rows = f.rows.map((r, n): Rec => ({ ...own(r, n), sessions: OI.has(r.id) ? late : f.days, live: false, kit }));
  const board = inWords(rankBoard(rows.map(input), kit.now), kit);
  return { days: f.days, rows, board, recent: f.recent, positions: [], load: (r) => loadBtTrades(r, kit), risk: async (r) => board.rows[r.key], topRecent: () => loadTopRecent("o") };
}
async function fromVersions(kit: Kit): Promise<Model> {
  const f = await loadVersions(kit);
  const late = f.days.filter((d) => d >= OI_FROM);
  const rows = f.rows.map((r): Rec => ({ ...r, sessions: OI.has(r.id.split("-OPT")[0]) ? late : f.days, live: false, kit }));
  return { days: f.days, rows, board: f.board, recent: f.recent, positions: [], split: f.split, orig: f.orig, ofDays: f.ofDays, load: (r) => loadVerTrades(r, kit), topRecent: () => loadTopRecent("v"), risk: async (r) => {
    await loadVerDays([r], kit);
    const d = verDaysOf(r.n, kit), q = f.board.rows[r.key];
    if (!d) return undefined;
    const x = input({ ...r, days: d.days }), full = testWords(riskRow(x, factorValues(x, kit.asof), (k) => d.pct[FACTORS.findIndex((y) => y.key === k)], f.board.srBenchmark), kit);
    return { ...full, rank: q.rank };
  } };
}
let before: { set: string; rows: Map<string, Rec> } | null = null;
async function fromPaper(view: View, status: PaperStatus, kit: Kit): Promise<Model> {
  const f = await loadPaper(view, status, kit), set = `${kit.tab}${view}`;
  const old = before?.set === set ? before.rows : null;
  const rows = f.rows.map((r): Rec => {                             // a row in which nothing happened stays the same one, and is not drawn again
    const o = old?.get(r.key);
    return o && o.trades === r.trades && o.pnl === r.pnl && o.open === r.open && o.skipped === r.skipped && o.sessions.length === f.days.length && !o.x === !r.x ? o : { ...r, sessions: f.days, live: true, kit };
  });
  before = { set, rows: new Map(rows.map((r) => [r.key, r])) };
  const load = (r: Rec) => loadPaperTrades(view, r, status, kit), topRecent = () => loadPaperRecent(view, rows.filter((r) => inTop(r.source)), status);
  const inputs = rows.map(input);
  const a = view === "v" ? await ask({ inputs }) : null;
  if (a && "ids" in a) return { days: f.days, rows, board: thin(a, rows), recent: f.recent, positions: f.positions, status, load, topRecent, risk: async (r) => { const b = await ask({ row: r.key }); return b && "row" in b ? b.risk ?? undefined : undefined; } };
  const board = rankBoard(inputs);
  return { days: f.days, rows, board, recent: f.recent, positions: f.positions, status, load, topRecent, risk: async (r) => board.rows[r.key] };
}
/** Each list as it was last worked out, so the way from one tab to another does not work it out again. */
const last = new Map<string, { m: Model; tag: string }>();

/** One list. The two years are read once; the paper trading is looked at every minute while the page is open. */
function useModel(view: View, mode: Mode, kit: Kit) {
  const list = `${kit.tab}${view}${mode}`;
  const [m, setM] = useState<Model | null>(() => last.get(list)?.m ?? null);
  const [err, setErr] = useState<string | null>(null);
  const [soon, setSoon] = useState(false);
  useEffect(() => {
    let on = true, tag = last.get(list)?.tag ?? "";
    const say = (e: unknown) => { if (on) setErr(e instanceof Error ? e.message : "The files could not be read."); };
    if (mode === "test") {
      if (last.has(list)) return;
      (view === "o" ? loadBacktest(kit).then((f) => fromBacktest(f, kit)) : fromVersions(kit)).then((x) => { last.set(list, { m: x, tag }); if (on) setM(x); }).catch(say);
      return () => { on = false; };
    }
    const look = async () => {
      if (document.hidden) return;
      try {
        const st = await paperStatus(kit);
        if (!on) return;
        if (!st || !st.days.length) { setSoon(true); setErr(null); return; }
        const t = `${st.asof}|${st.seal[view]}`;
        if (t !== tag) {
          const x = await fromPaper(view, st, kit);
          if (!on) return;
          tag = t;
          last.set(list, { m: x, tag });
          startTransition(() => setM(x));
        }
        setSoon(false); setErr(null);
      } catch (e) { say(e); }
    };
    look();
    const every = setInterval(look, 60000);
    document.addEventListener("visibilitychange", look);
    return () => { on = false; clearInterval(every); document.removeEventListener("visibilitychange", look); };
  }, [view, mode, list, kit]);
  return { m, err, soon };
}

const NO_OOS: FactorCol[] = ["oos"];      // the versions' test has its own: the months the choice had not seen
const factsOf = (r: Rec, board: RiskBoard): Facts => ({ closed: r.trades, realised: r.pnl - r.openPnl, net: r.pnl, won: r.won, lost: r.lost, capital: r.capital, days: r.ready ? r.days : null, x: r.x ?? null, weeks: r.weeks,
  ddPct: board.rows[r.key]?.maxDd ?? null, test: !r.live });
const Row = memo(function Row({ r, board, study, from, load, onOpen }: { r: Rec; board: RiskBoard; study: string; from: string; load: Model["load"]; onOpen: (key: string) => void }) {
  const cell = useRef<HTMLTableCellElement>(null);
  const [ref, seen] = useRowSeen<HTMLSpanElement>();
  useLayoutEffect(() => { setRowDays(cell.current, { days: r.days, capital: r.capital }); }, [r]);
  const pick = useMemo<RowPick>(() => ({ board: `premium-${r.live ? "paper28" : "backtest"}|${r.kit.tab}${r.what ? "|versions" : ""}`, id: r.key, code: r.id, name: r.what || r.name, market: r.market, capital: r.capital, words: r.live ? PAPER : BACKTEST,
    days: r.ready ? r.days : null, net: r.pnl - r.openPnl, trades: r.trades, load: () => load(r) }), [r, load]);
  const c = dayCounts(r.days), k = daysTraded(r), ret = (100 * r.pnl) / r.capital, win = r.trades ? `${((100 * r.wins) / r.trades).toFixed(1)}%` : "—", any = r.trades > 0 || r.open > 0;
  const f = useMemo(() => factsOf(r, board), [r, board]);
  const days = (more: boolean) => (<>
    {more ? (
      <td ref={cell} className="dst-td" data-lb-days="ready" data-lb-id={r.key} data-lb-name={`${r.id} ${r.name}`} data-lb-cap={String(r.capital)} data-lb-mkt={r.market}>
        <RowPickMark pick={pick} />
        <span ref={ref}>{!seen || !r.ready ? <span className="dst-count">…</span> : r.days.length ? <DayStrip days={r.days} max={12} capital={r.capital} near /> : <span className="dst-count">no trade</span>}</span>
      </td>
    ) : <td className="dst-td">{seen && r.days.length ? <DayStrip days={r.days} max={12} capital={r.capital} near /> : <span className="dst-count">{r.days.length || !r.ready ? "…" : "no trade"}</span>}</td>}
    {more && <MonthEquityTds id={r.key} label={`${r.id} ${r.name}`} days={r.days} capital={r.capital} money={inr} near={seen} />}
    <td className="dst-num ps-pos">{c.n ? c.up : "—"}</td>
    <td className="dst-num ps-neg">{c.n ? c.down : "—"}</td>
    <td>{c.n ? <WinLossBar days={r.days} /> : "—"}</td>
  </>);
  return (
    <tr className="pd-row sg-still" data-bt-key={r.key}>
      <RiskRankTd board={board} id={r.key} />
      <td>
        <span className="pd-name sg-still"><span className="pd-id">{r.id}</span> {r.what || r.name}</span>
        <div className="pd-sub">{r.what ? `Version of ${from}: ${r.name} · ${study}` : [r.channel, study].filter(Boolean).join(" · ")}</div>
        <button type="button" className="ps-chip dbd-open" title={`Its ${r.live ? "paper trading" : "backtest"} day by day: P&L, curve, win rates, drawdown and every trade`}
          onClick={(e) => { e.stopPropagation(); onOpen(r.key); }}>
          View all details
        </button>
      </td>
      <td className="pd-mkts">{r.market}</td>
      <td className="sg-status">
        <span className={`sg-pill ${r.open ? "trade" : "idle"}`}>{!r.live ? "Backtest" : r.open ? `${r.open} open` : r.trades ? "Paper trading" : "Waiting"}</span>
        <div className="sg-why">{about(r)}{r.first ? ` First trade ${long(r.first)}, last ${long(r.last)}.` : ""}{r.skipWhy === "account empty" ? <b className="ps-neg">{` Its money ran out: ${IN.format(r.skipped)} later signals not taken.`}</b> : null}</div>
        <div className="sg-facts">
          <span title={`${TRADED_TITLE} (the Trading days column)`}>Trading days <b>{k ?? "…"}</b></span>
          <span title="Winning trades as a share of its trades (the Win rate column)">Win rate <b>{win}</b></span>
        </div>
      </td>
      <td>{IN.format(r.trades)}{r.skipped ? <div className="pd-sub">{`${IN.format(r.skipped)} not taken`}</div> : null}</td>
      {days(true)}
      <td>{win}</td>
      <td className={tone(r.pnl)}>{any ? inr(r.pnl) : "—"}{r.open ? <div className="pd-sub">{`${inr(r.openPnl)} still open`}</div> : null}</td>
      {r.unseen && r.seen && (<>
        <td className={tone(r.seen.pnl)}>{r.seen.trades ? inr(r.seen.pnl) : "—"}<div className="pd-sub">{`${IN.format(r.seen.trades)} trades`}</div></td>
        <td className={`bt-new ${tone(r.unseen.pnl)}`}>{r.unseen.trades ? inr(r.unseen.pnl) : "—"}<div className="pd-sub">{r.unseen.trades ? `${pct((100 * r.unseen.pnl) / r.capital)} · ${IN.format(r.unseen.trades)} trades` : "no trade"}</div></td>
      </>)}
      <td>{rupees(r.capital)}</td>
      <td className={tone(ret)}>{any ? pct(ret, 3) : "—"}</td>
      <td>{k ?? "…"}</td>
      <td className={tone(k ? ret : null)}>{k ? pct(ret / k, 3) : k == null ? "…" : "—"}</td>
      <td className={tone(k ? r.pnl : null)}>{k ? inr(r.pnl / k) : k == null ? "…" : "—"}</td>
      <FactorTds f={f} skip={r.unseen ? NO_OOS : undefined} />
      {days(false)}
    </tr>
  );
});

function saveCsv(name: string, rows: (string | number | null)[][]) {
  const q = (v: string | number | null) => { const s = v == null ? "" : String(v); return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([`\uFEFF${rows.map((r) => r.map(q).join(",")).join("\r\n")}\r\n`], { type: "text/csv;charset=utf-8" }));
  a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
const fix = (v: number, d = 2) => (Number.isFinite(v) ? Number(v.toFixed(d)) : null);

type Pick = "all" | "up" | "down" | "none" | "both" | "open";
type By = "rank" | "pnl" | "unseen" | "win" | "trades";
const PICKS: [Pick, string][] = [["all", "All"], ["up", "In profit"], ["down", "In loss"], ["both", "In profit in both periods"], ["open", "Open now"], ["none", "No trade"]];
const fits = (r: Rec, p: Pick) => (p === "all" ? true : p === "up" ? r.pnl > 0 : p === "down" ? r.pnl < 0 : p === "none" ? !r.trades && !r.open : p === "open" ? r.open > 0 : (r.seen?.pnl ?? 0) > 0 && (r.unseen?.pnl ?? 0) > 0);

type Props = { tab?: BoardTab; study: string; setStudy: (s: string) => void; locked?: boolean;
  order: string[];                       // the study chips' order, as on the live board
  label: (s: string) => string };        // a study's name, as on the live board

export default function BacktestBoard(props: Props) {
  const [view, setView] = useState<View>("o");
  const [mode, setMode] = useState<Mode>("test");
  const [picked, setPicked] = useState(inTop(props.study));           // the Top Grade tab; a board locked to that study is that tab
  const top = props.locked ? inTop(props.study) : picked, apart = top && !props.locked;
  const kit = KITS[props.tab ?? "in_options"];
  const list = (v: View) => { setView(v); setPicked(false); if (inTop(props.study) && !props.locked) props.setStudy("all"); };
  const tab = (on: boolean, go: () => void, name: string, note: string) => (
    <button role="tab" aria-selected={on} className={`sg-subtab${on ? " on" : ""}`} onClick={go}>{name}{note && <span className="sg-count">{note}</span>}</button>
  );
  return (
    <div className="sg-seg">
      <div className="bt-tabs">
        <div className="sg-subtabs sg-studytabs" role="tablist" aria-label="Which strategies">
          {tab(view === "o" && !apart, () => list("o"), "Original strategies", props.locked ? "" : size("o", false, kit))}
          {tab(view === "v" && !apart, () => list("v"), "10 Optimized Versions of each", props.locked ? "" : size("v", false, kit))}
          {!props.locked && hasTop(kit) && tab(top, () => { if (!picked) { setPicked(true); setView("o"); } }, "Top Grade Strategies", IN.format(TOP_N * 11))}
        </div>
        <div className="sg-subtabs sg-studytabs" role="tablist" aria-label="Backtest or paper trading">
          {tab(mode === "test", () => setMode("test"), "Backtest", "last 2 years")}
          {tab(mode === "paper", () => setMode("paper"), "Paper trading", "from 28 Dec 2026")}
        </div>
      </div>
      {apart && (
        <div className="sg-subtabs sg-studytabs sg-grouptabs" role="tablist" aria-label="Top Grade Strategies">
          {tab(view === "o", () => setView("o"), "Top Grade: original strategies", size("o", true, kit))}
          {tab(view === "v", () => setView("v"), "Top Grade: 10 Optimized Versions of each", size("v", true, kit))}
        </div>
      )}
      <Board key={`${kit.tab}${view}${mode}${top}`} kit={kit} view={view} mode={mode} top={top} {...props} />
      <style jsx global>{`
        .bt-tabs { display: flex; flex-wrap: wrap; gap: 10px 26px; }
        .bt-cal { margin-top: 16px; }
        .bt-csv { margin-left: auto; }
        .bt-find { min-width: 250px; padding: 7px 12px; border-radius: 10px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); font: inherit; font-size: 13px; }
        .bt-by { padding: 7px 10px; border-radius: 10px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); font: inherit; font-size: 13px; }
        .bt-pages { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; font-size: 13px; color: var(--text-muted); }
        .bt-pages button:disabled { opacity: .45; cursor: default; }
        td.bt-new, th.bt-new { background: var(--brand-dim); }
        @media (max-width: 640px) { .bt-csv { margin-left: 0; } .bt-find { width: 100%; } }
      `}</style>
    </div>
  );
}

/** How the Options & F&O accounts are priced, under their table. */
function FootOptions({ vers, test, top }: { vers: boolean; test: boolean; top: boolean }) {
  return (
    <>
      {"Each account starts with the same money as its main paper account and sizes trades by the paper desk's own rules; a strategy that names its own lots keeps them. "}
      {vers ? "A version looks at the price once a minute and leaves at that minute's own quote. One that sells options keeps about 9% of the contract's value blocked, as a broker does. The arrows and filters over the table work on the rows shown; the boxes above it work on all. "
        : test && !top ? "The Top 10 strategies are shown at 1 lot a trade here. " : ""}
      {test ? "Prices are saved one-minute option prices with a measured bid-ask gap. "
        : "Bought at the recorded ask and sold at the recorded bid, 5 paise worse each time, after Angel One's charges. "}
      {"Brokerage is counted as Angel One takes it, ₹20 an order whatever its size. The Strategies tab counts it for every lot, so the same trade shows a little less there. The number of units follows the account's money, so it can differ between two accounts. If an account's money runs out, it stops."}
    </>
  );
}

function Board({ kit, view, mode, top, study: chosenStudy, setStudy, locked, order, label: given }: Props & { kit: Kit; view: View; mode: Mode; top: boolean }) {
  const vers = view === "v", test = mode === "test";
  const study = top ? TOP : inTop(chosenStudy) ? "all" : chosenStudy, whole = top || study === "all";      // whole: every row of this tab
  const label = (s: string) => NAMES[s] ?? given(s);
  const { m, err, soon } = useModel(view, mode, kit);
  const [pick, setPick] = useState<Pick>("all");
  const [find, setFind] = useState("");
  const [best, setBest] = useState(false);
  const [by, setBy] = useState<By>("rank");
  const [page, setPage] = useState(0);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [risk, setRisk] = useState<{ key: string; row: RiskRow } | null>(null);
  const [, setGot] = useState(0);
  const table = useRef<HTMLTableElement>(null);
  const done = useRef(new Map<number, Rec>());                       // versions whose days have come
  const share = useMemo(() => (m ? part(m, top) : null), [m, top]);
  const recs = useMemo<Rec[]>(() => share?.rows ?? [], [share]);
  const board = share?.board ?? null;
  const studies = useMemo(() => { const n: Record<string, number> = {}; recs.forEach((r) => { n[r.source] = (n[r.source] ?? 0) + 1; }); return n; }, [recs]);
  const mine = useMemo(() => (whole ? recs : recs.filter((r) => r.source === study)), [recs, study, whole]);
  const found = useMemo(() => {
    const w = find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return w.length ? mine.filter((r) => { const t = `${r.id} ${r.name} ${r.what}`.toLowerCase(); return w.every((x) => t.includes(x)); }) : mine;
  }, [mine, find]);
  const n = useMemo(() => Object.fromEntries(PICKS.map(([k]) => [k, found.filter((r) => fits(r, k)).length])) as Record<Pick, number>, [found]);
  const list = useMemo(() => {
    const place = (r: Rec) => board?.rows[r.key]?.rank ?? 1e9;
    let l = found.filter((r) => fits(r, pick)).sort((a, b) => place(a) - place(b));
    if (best) { const had = new Set<number>(); l = l.filter((r) => !had.has(r.of) && had.add(r.of)); }
    if (by !== "rank") {
      const v = (r: Rec) => (by === "pnl" ? r.pnl : by === "unseen" ? r.unseen?.pnl ?? 0 : by === "trades" ? r.trades : r.trades ? r.wins / r.trades : -1);
      l = l.map((r) => [v(r), r] as const).sort((a, b) => b[0] - a[0]).map((x) => x[1]);
    }
    return l;
  }, [found, pick, best, by, board]);
  const pages = vers ? Math.max(1, Math.ceil(list.length / PAGE)) : 1, at = Math.min(page, pages - 1);
  const cut = useMemo(() => (vers ? list.slice(at * PAGE, (at + 1) * PAGE) : list), [vers, list, at]);
  useEffect(() => {                                                  // the versions' days: only of the rows on screen
    if (!vers || !test || !cut.some((r) => !verDaysOf(r.n, kit))) return;
    let on = true;
    loadVerDays(cut, kit).then(() => { if (on) startTransition(() => setGot((x) => x + 1)); }).catch(() => {});
    return () => { on = false; };
  }, [vers, test, cut, kit]);
  const shown = cut.map((r) => {
    if (r.ready) return r;
    const had = done.current.get(r.n), d = had ? null : verDaysOf(r.n, kit);
    if (d) done.current.set(r.n, { ...r, days: d.days, ready: true });
    return done.current.get(r.n) ?? r;
  });
  const ids = useMemo(() => (whole && pick === "all" && !find && !best ? undefined : list.map((r) => r.key)), [whole, pick, find, best, list]);
  const all = useMemo(() => {
    const day = new Map<string, StripDay>();
    let cap = 0, pnl = 0, trades = 0, wins = 0, open = 0, openPnl = 0, traded = 0;
    for (const r of mine) {
      cap += r.capital; pnl += r.pnl; trades += r.trades; wins += r.wins; open += r.open; openPnl += r.openPnl; traded += r.trades || r.open ? 1 : 0;
      for (const d of r.days) {
        const x = day.get(d.date);
        if (x) { x.pnl += d.pnl; x.trades = (x.trades ?? 0) + (d.trades ?? 0); x.wins = (x.wins ?? 0) + (d.wins ?? 0); } else day.set(d.date, { ...d });
      }
    }
    const chosen = mine.filter((r) => kit.chosen.has(r.source)), rest = chosen.reduce((s, r) => s + r.pnl, 0);
    // the versions in the months their choice had not seen, beside their originals; the originals picked on those same months are left out
    const mixed = chosen.length > 0 && chosen.length < mine.length, fair = m?.orig ? (mixed ? mine.filter((r) => !kit.chosen.has(r.source)) : mine).filter((r) => r.unseen?.trades) : [];
    const from = [...new Set(fair.map((r) => r.of))].map((i) => m!.orig![i]).filter((x) => x[1] > 0);
    const share = (up: number, of: number) => (of ? `${Math.round((100 * up) / of)}%` : "none"), each = (x: number, of: number) => inr(of ? x / of : 0);
    const later = fair.reduce((s, r) => s + r.unseen!.pnl, 0), theirs = from.reduce((s, x) => s + x[0], 0);
    return { cap, pnl, trades, wins, open, openPnl, traded, chosen: chosen.length, rest: pnl - rest, mixed,
      seen: mine.reduce((s, r) => s + (r.seen?.pnl ?? 0), 0), unseen: later, unseenUp: share(fair.filter((r) => r.unseen!.pnl > 0).length, fair.length), unseenEach: each(later, fair.length),
      origUp: share(from.filter((x) => x[0] > 0).length, from.length), origEach: each(theirs, from.length),
      days: m?.ofDays ? m.ofDays((s) => inTop(s) === top && (whole || s === study)) : [...day.values()].sort((a, b) => a.date.localeCompare(b.date)) };
  }, [mine, m, study, top, whole, kit]);
  const byKey = useMemo(() => new Map(recs.map((r) => [r.key, r])), [recs]);
  const open = useCallback((key: string) => setOpenKey(key), []);
  const close = useCallback(() => setOpenKey(null), []);
  useEffect(() => {
    const r = openKey && m ? m.rows.find((x) => x.key === openKey) : null;
    if (!r || !m) return;
    let on = true;
    m.risk(r).then((row) => { if (on && row) setRisk({ key: r.key, row: { ...row, rank: board?.rows[r.key]?.rank ?? row.rank } }); }).catch(() => {});
    return () => { on = false; };
  }, [openKey, m, board]);
  const target = useMemo<DbdTarget | null>(() => {
    const r = openKey ? byKey.get(openKey) : null;
    if (!r || !m || !board) return null;
    const q = risk?.key === r.key ? risk.row : null, last = r.sessions[r.sessions.length - 1];
    const rules = r.what ? ` This version of ${r.id.split("-OPT")[0]}: ${r.what}.` : "";
    return { id: r.id, name: r.what || r.name, capital: r.capital, mkt: r.mkt, market: r.market, channel: r.channel, stamp: m.status ? `${m.status.asof}` : "backtest", risk: q ? { row: q, n: board.n } : undefined,
      own: test ? { load: () => m.load(r), trade: "backtest trade", until: last, basis: "the money the account starts with", source: kit.tab === "in_options" ? "Backtest from saved one-minute option prices; nothing here is live." : `Backtest ${kit.prices}; nothing here is live.`,
        note: `Backtest, ${long(r.sessions[0])} to ${long(last)}.${rules} ${about(r)} Returns are the net P&L, after all charges, of all ${IN.format(r.trades)} trades, on ${rupees(r.capital)}. Good results in the past are no proof for the future.` }
        : { load: () => m.load(r), basis: "the money the account started with", source: kit.tab === "in_options" ? "Paper trading on the option quotes this app records every minute; no real order is placed." : "Paper trading on the live prices this app records; no real order is placed." } };
  }, [openKey, byKey, board, m, risk, test]);
  const [topNew, setTopNew] = useState<BtRecent[] | null>(null);      // the Top Grade tab's newest trades: a small file, or its accounts' own
  useEffect(() => {
    if (!top || !m) return;
    let on = true;
    m.topRecent().then((x) => { if (on) setTopNew(x); }).catch(() => {});
    return () => { on = false; };
  }, [top, m]);
  const isMine = useCallback((t: BtRecent) => { const r = byKey.get(`${t.id}|${t.mkt}`); return !!r && (whole || r.source === study); }, [byKey, study, whole]);
  const recent = useMemo(() => (top && topNew ? topNew : (m?.recent ?? []).filter(isMine)).slice(0, 40), [m, top, topNew, isMine]);
  const positions = useMemo(() => (m?.positions ?? []).filter(isMine), [m, isMine]);

  const title = vers ? "10 Optimized Versions" : "Backtested Results", heading = `${top && !locked ? "Top Grade Strategies · " : ""}${title}${test ? "" : ", paper trading"}`;
  if (err && !m) return <GlassPanel title={heading}><p className="ps-foot ps-neg">{err}</p></GlassPanel>;
  if (soon && !m) return (
    <GlassPanel title={heading} note={`starts ${kit.start}`}>
      <p className="ps-foot">{`${top ? `The ${size(view, true, kit)} Top Grade` : `All ${size(view, false, kit)}`} ${vers ? "versions" : "strategies"} are set up, each with its own fresh account. `}
        They start paper trading on {kit.start}, and their trades show here every {kit.tab === "in_options" ? "two" : "five"} minutes. No real money is used.</p>
    </GlassPanel>
  );
  if (!m || !board) return <GlassPanel title={heading}><p className="ps-foot">{test ? "Loading the backtested results…" : "Loading the paper trades…"}</p></GlassPanel>;
  const from = long(m.days[0]), to = long(m.days[m.days.length - 1]);
  const keys = ["all", ...order.filter((s) => studies[s]), ...Object.keys(studies).filter((s) => !order.includes(s)).sort()];
  const seenTo = m.split ? long(m.days[m.split - 1]) : "", newFrom = m.split ? long(m.days[m.split]) : "";
  const go = <T,>(f: (v: T) => void) => (v: T) => { f(v); setPage(0); };
  const asof = m.status ? new Date((m.status.asof + 19800) * 1000).toISOString() : "";

  /** The rows as the table shows them now (its filters, its order); of the versions, every one the filters above leave. */
  const download = () => {
    const trs = Array.from(table.current?.tBodies[0]?.rows ?? []).filter((tr) => !tr.hasAttribute("data-lbf-hide"));
    const rows = vers ? list : trs.map((tr) => byKey.get(tr.dataset.btKey ?? "")).filter((r): r is Rec => !!r);
    const months = vers && test ? [] : [...new Set(m.days.map((d) => d.slice(0, 7)))];
    saveCsv(`${top ? "top_grade_" : hasTop(kit) ? "" : `${kit.tab.replace("in_", "")}_`}${vers ? "optimized_versions" : "backtested_results"}${test ? "" : "_paper"}_${rows.length}.csv`, [["Rank", "Tier", "Score (of 100)", "Strategy", "Name", ...(vers ? ["What this version changes"] : []), "Channel", "Study", "Market", "First trade", "Last trade", "Trades",
      ...(vers && test ? [] : ["Win days", "Loss days", "Win days (% of days with a trade)"]), "Win rate (% of trades)", "P&L (Rs)", ...(test ? [] : ["Of that, still open (Rs)"]),
      ...(m.split ? [`P&L until ${seenTo}, the months it was chosen on (Rs)`, `P&L from ${newFrom}, months the choice had not seen (Rs)`] : []), "Capital (Rs)", "Total return (%)", "Trading days", "Avg daily return (%)", "Avg daily profit (Rs)",
      "Profit factor", "Deepest fall (%)", ...factorCsvHeads(CSV_HAS), ...months.map((x) => `${x} (Rs)`), "How it was priced"],
      ...rows.map((r) => {
        const q = board.rows[r.key], c = dayCounts(r.days), k = daysTraded(r), sum: Record<string, number> = {};
        r.days.forEach((d) => { sum[d.date.slice(0, 7)] = (sum[d.date.slice(0, 7)] ?? 0) + d.pnl; });
        return [q?.rank ?? null, q?.tier ?? "", q?.score == null ? null : fix(q.score, 1), r.id, r.name, ...(vers ? [r.what] : []), r.channel, label(r.source), r.market, r.first, r.last, r.trades,
          ...(vers && test ? [] : [c.up, c.down, c.winPct == null ? null : fix(c.winPct, 1)]), r.trades ? fix((100 * r.wins) / r.trades, 1) : null, r.pnl, ...(test ? [] : [r.openPnl]),
          ...(m.split ? [r.seen?.pnl ?? null, r.unseen?.pnl ?? null] : []), r.capital, fix((100 * r.pnl) / r.capital, 3), k, k ? fix((100 * r.pnl) / r.capital / k, 4) : null, k ? fix(r.pnl / k) : null,
          r.lost ? fix(r.won / r.lost) : null, q?.maxDd == null ? null : fix(q.maxDd), ...factorCsv(factsOf(r, board), CSV_HAS), ...months.map((x) => sum[x] ?? 0), about(r)];
      })]);
  };
  const heads = (more: boolean) => (<>
    <th title="One box per day this strategy closed a trade: the number is the day of the month, boxes read oldest to latest under each month, the latest day is outlined; the latest 12 show, +N more days shows the rest; green in profit, red in loss, grey flat">Daily performance</th>
    {more && <><th title={MONTH_HEAD_TITLE}>Monthly performance</th><th title={EQ_HEAD_TITLE}>Equity curve</th></>}
    <th title="Days in profit, of the days with a trade">Win days</th><th title="Days in loss, of the days with a trade">Loss days</th><th title="Days in profit as a share of the days with a trade; the bar shows profit, flat and loss days">Win/Loss %</th>
  </>);
  const turn = (p: number) => { setPage(p); table.current?.closest(".panel")?.scrollIntoView({ block: "start" }); };
  const pager = vers && pages > 1 && (
    <div className="bt-pages">
      <button type="button" className="ps-chip" disabled={at === 0} onClick={() => turn(at - 1)}>Back</button>
      <span>{`${IN.format(at * PAGE + 1)} to ${IN.format(Math.min((at + 1) * PAGE, list.length))} of ${IN.format(list.length)}`}</span>
      <button type="button" className="ps-chip" disabled={at >= pages - 1} onClick={() => turn(at + 1)}>Next {PAGE}</button>
    </div>
  );
  const tile = (name: string, value: ReactNode, sub: string, cls = "") => (
    <div className="pd-tile"><span className="ps-stat-label">{name}</span><span className={`pd-tile-val ${cls}`}>{value}</span><span className="pd-tile-sub">{sub}</span></div>
  );
  const upNow = mine.filter((r) => r.pnl > 0).length, downNow = mine.filter((r) => r.pnl < 0).length;

  return (
    <>
      <div className="ps-banner" role="note">
        <span className="ps-pill ps-pill-warn">{test ? "Backtest" : "Paper only"}</span>
        {test && top && <span>
          <b>{`These ${TOP_N} strategies were picked on these same two years, ${from} to ${to}. So their results look better than they are.`}</b>
          {vers ? ` Their versions were chosen on ${from} to ${seenTo}. The blue column has the months after that, but the originals were picked on those months too.` : " On the years before, 2020 to 2024, the first ten lost money."}
          {" None is proven; the paper trading shows what they do from here."}
        </span>}
        {test && !vers && !top && <span>
          <b>{`Past results, ${from} to ${to}, ${kit.prices}, after all charges.`}</b>{" These are not the paper trades. None of these strategies is proven, and a high rank here can be luck: the best of "}
          {`${IN.format(recs.length)} will always look good. The Status column says how each one was priced.`}
        </span>}
        {test && vers && !top && <span>
          <b>{`The same signals as the original, with other rules. The rules were chosen on ${from} to ${seenTo}. The months from ${newFrom} to ${to} were kept apart, so the blue column is the honest one.`}</b>
          {" On those months most versions still lose money after charges. None is proven; the paper trading shows what they do from here."}
        </span>}
        {!test && <span>
          <b>{vers ? "Every version trades on paper from 28 December 2026, on its own fresh account." : "Every strategy of the backtest trades on paper from 28 December 2026, on its own fresh account."}</b>
          {vers ? " The rules were fixed on 27 December 2026 and are not changed." : " It takes the same trades as its main account in the Strategies tab; only the start is the same day for all."}{" No real money is used."}
        </span>}
      </div>
      {err && <p className="ps-foot ps-neg">{`The last refresh failed (${err}); showing the previous figures.`}</p>}

      {!locked && !top && (
        <div className="ps-chips sg-studies" role="group" aria-label="Study">
          <span className="sg-chiplabel">Study</span>
          {keys.map((k) => (
            <button key={k} className={`ps-chip${study === k ? " on" : ""}`} aria-pressed={study === k} onClick={() => go(setStudy)(k)}>
              {k === "all" ? `All studies · ${IN.format(recs.length)}` : `${label(k)} · ${IN.format(studies[k] ?? 0)}`}
            </button>
          ))}
        </div>
      )}

      <div className="pd-tiles">
        {tile(vers ? "Versions" : "Strategies", IN.format(mine.length), test ? `${IN.format(upNow)} in profit, ${IN.format(downNow)} in loss` : `${IN.format(all.traded)} have traded, ${IN.format(mine.length - all.traded)} waiting`)}
        {tile("P&L, after costs", inr(all.pnl), !test ? `${IN.format(upNow)} in profit, ${IN.format(downNow)} in loss` : vers ? `${inr(all.seen)} of it in the months they were chosen on: that part proves nothing` : all.mixed ? `without the ${IN.format(all.chosen)} picked on these same days: ${inr(all.rest)}` : all.cap ? `${pct((100 * all.pnl) / all.cap)} of all their money${top ? "; picked on these same days" : ""}` : "", tone(all.pnl))}
        {test && vers && tile(`Unseen months, from ${newFrom}`, inr(all.unseen), `${all.unseenUp} in profit, ${all.unseenEach} an account. Their originals: ${all.origUp} in profit, ${all.origEach} an account${all.mixed ? (hasTop(kit) ? " (Top 10 left out)" : " (those picked on these same years left out)") : ""}${top ? ", but picked on these months too" : ""}`, tone(all.unseen))}
        {!test && tile("Open now", IN.format(all.open), all.open ? `${inr(all.openPnl)} so far` : "no open position")}
        {tile("Trades", IN.format(all.trades), all.trades ? `${((100 * all.wins) / all.trades).toFixed(1)}% won` : "none")}
        {tile(test ? "Market days tested" : "Market days", m.days.length, test ? `${from} to ${to}` : `since ${long(PAPER_FROM)}; as of ${asof.slice(11, 16)}, ${long(asof.slice(0, 10))}`)}
      </div>

      {all.days.length > 0 && (
        <GlassPanel title="Daily performance" note={`${study === "all" ? `every ${vers ? "version" : "strategy"} of ${kit.place} together${hasTop(kit) ? ", without Top Grade" : ""}` : `${label(study)} together`}, ${test ? "backtest" : "paper trading"}`}>
          <DayBlock days={all.days.slice(-60)} capital={all.cap} title={`All ${IN.format(mine.length)} together, ${all.days.length > 60 ? "the last 60 days" : "every day"}`} note={test ? "backtest" : "closed trades"} />
          <div className="bt-cal"><DayCalendar days={all.days} months={3} capital={all.cap} basis={`their combined money (${rupees(all.cap)})`} rest="each row's own calendar shows every month" /></div>
          <p className="ps-foot">Each day adds up the net P&amp;L of every trade these {vers ? "versions" : "strategies"} took that day. Each row below has its own full calendar and curve.</p>
        </GlassPanel>
      )}

      <GlassPanel title={locked ? `${heading} · ${label(study)}` : heading} note="ranked">
        <div className="ps-chips">
          {PICKS.filter(([k]) => (k === "both" ? !!m.split : k === "open" ? !test : k !== "none" || n.none > 0)).map(([k, t]) => (
            <button key={k} className={`ps-chip${pick === k ? " on" : ""}`} aria-pressed={pick === k} onClick={() => go(setPick)(k)}>{`${t} · ${IN.format(n[k])}`}</button>
          ))}
          {vers && <button type="button" className={`ps-chip${best ? " on" : ""}`} aria-pressed={best} title="Of the ten versions of a strategy, only the one with the best rank" onClick={() => go(setBest)(!best)}>Best version of each</button>}
          <button type="button" className="ps-chip bt-csv" title={vers ? "Every version the filters leave, not only the rows on this page" : "Every column of the rows shown below, in their order, with each month"} onClick={() => { if (vers || !table.current) download(); else whenDrawn(table.current, download); }}>Download CSV</button>
        </div>
        {vers && (
          <div className="ps-chips">
            <input className="bt-find" type="search" value={find} placeholder={`Find in all ${IN.format(mine.length)}, e.g. AX-03`} aria-label="Find a strategy by its id or a word" onChange={(e) => go(setFind)(e.target.value)} />
            <label className="bt-pages">Order by <select className="bt-by" value={by} onChange={(e) => go(setBy)(e.target.value as By)}>
              <option value="rank">Rank</option><option value="pnl">P&amp;L</option>{m.split && <option value="unseen">P&amp;L in the unseen months</option>}<option value="win">Win rate</option><option value="trades">Trades</option>
            </select></label>
            {pager}
          </div>
        )}
        <RiskRankNote board={board} loaded={recs.length} total={recs.length} failed={0} scope={`against all ${IN.format(m.rows.length)} ${vers ? "versions" : "strategies"}${hasTop(kit) ? ", Top Grade included" : ""}`} ids={ids}
          foot={test ? <p className="ps-foot">The daily series has one value for each market day of the test, zero on a day without a trade. A trade counts on the day it was opened. The luck check counts only the {IN.format(m.rows.length)} {vers ? "versions" : "strategies"} of this module; many more were tried before these were chosen, so it is too kind.</p>
            : <p className="ps-foot">Every account started on 28 December 2026, so for the first three months the rank rests on few days. A trade counts on the day it was opened; open positions count at the last price.</p>} />
        {!list.length ? <p className="ps-foot">No {vers ? "version" : "strategy"} fits this filter.</p> : (<>
          <ScrollBox className="ps-scroll">
            <table className="ps-table sg-table" ref={table}>
              <thead><tr><RiskRankTh /><th>Strategy</th><th>Market</th><th>Status</th><th>Trades</th>{heads(true)}<th>Win rate</th><th>P&amp;L</th>
                {m.split && <><th title={`Net P&L from ${from} to ${seenTo}: the months the rules were chosen on, so it always looks good`}>Months it was chosen on</th><th className="bt-new" title={`Net P&L from ${newFrom} to ${to}: months the choice had not seen`}>Unseen months</th></>}
                <th title="The money each account starts with">Capital</th>
                <th title="Net P&L after all costs, as a share of the capital">Total return</th><th title={TRADED_TITLE}>Trading days</th>
                <th title={AVG_RET_TITLE}>Avg daily return</th><th title={AVG_RS_TITLE}>Avg daily profit</th><FactorThs skip={m.split ? NO_OOS : undefined} />{heads(false)}</tr></thead>
              <LongBody rows={shown} of={`${study}|${pick}|${by}|${best}|${at}`}>{(r) => <Row key={r.key} r={r} board={board} study={label(r.source)} from={r.what ? r.id.split("-OPT")[0] : ""} load={m.load} onOpen={open} />}</LongBody>
            </table>
          </ScrollBox>
          {pager}
          <p className="ps-foot"><DayLegend /></p>
          <p className="ps-foot">{FACTOR_NOTE}</p>
          <p className="ps-foot">
            {hasTop(kit) ? <FootOptions vers={vers} test={test} top={top} />
              : `${kit.size}${vers ? "The arrows and filters over the table work on the rows shown; the boxes above it work on all. " : ""}If an account's money runs out, it stops.`}
          </p>
        </>)}
      </GlassPanel>

      {target && <DayByDay target={target} onClose={close} />}

      {!test && (
        <GlassPanel title="Open positions" note={positions.length > 60 ? `the newest 60 of ${IN.format(positions.length)}` : `${IN.format(positions.length)} open`}>
          {positions.length ? <Trades list={positions.slice(0, 60)} open /> : <p className="ps-foot">No open position now.</p>}
        </GlassPanel>
      )}
      <GlassPanel title="Latest closed trades" note={test ? `the test's newest ${top ? recent.length : 40}` : "the newest 40"}>
        {recent.length ? <Trades list={recent} /> : <p className="ps-foot">{test ? "None of the test's newest 40 trades is from this study." : "No closed trade yet."}</p>}
      </GlassPanel>
    </>
  );
}

function Trades({ list, open }: { list: BtRecent[]; open?: boolean }) {
  return (
    <div className="ps-scroll"><table className="ps-table">
      <thead><tr><th>Strategy</th><th>Instrument</th><th>Side</th><th>Qty</th><th>Entered (IST)</th><th>Entry</th><th>{open ? "Now" : "Exit"}</th>{!open && <><th>Left (IST)</th><th>Why</th></>}<th>Net P&amp;L</th></tr></thead>
      <tbody>{list.map((t, i) => (
        <tr key={i}><td className="ps-name">{t.id}</td><td>{t.sym}</td><td>{t.side > 0 ? "Long" : "Short"}</td><td>{t.qty}</td><td>{istTime(t.entryT)}</td><td>{price(t.entry)}</td><td>{price(t.exit)}</td>
          {!open && <><td>{istTime(t.exitT)}</td><td>{REASON_LABEL[t.why] ?? t.why}</td></>}<td className={tone(t.pnl)}>{inr(t.pnl)}</td></tr>
      ))}</tbody>
    </table></div>
  );
}
