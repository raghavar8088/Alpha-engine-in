"use client";

// The 10 optimised versions of each NIFTY option-buying strategy from new YouTube videos (27 Dec 2026, the owner: "for 1 create 10 optimized version
// strategies ... then push all the strategies to the paper trading"): one board with the columns and tools of the other leaderboards - tiles, daily
// performance, risk-adjusted rank, day boxes, calendars, curves, tick boxes, filters, CSV, View all details - on the two years' test the versions were
// chosen with, or on their paper trading from 28 December 2026. The figures come from nnvVersionsData.ts. Paper only: nothing here can place an order.
import { memo, startTransition, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, type ReactNode } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { BACKTEST, PAPER, setRowDays, type RowPick } from "../../components/leaderboard/lbRegistry";
import LongBody from "../../components/leaderboard/LongBody";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import DayByDay, { type DbdTarget } from "./DayByDay";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "./EquitySpark";
import { RiskRankNote, RiskRankTd, RiskRankTh } from "./RiskRank";
import { DayBlock, DayCalendar, DayLegend, DayStrip, WinLossBar, dayCounts, type StripDay } from "./dailyStrip";
import type { DbdTrade } from "./dailyPnl";
import type { FactorCol, Facts } from "./factorMath";
import { FACTOR_NOTE, FactorTds, FactorThs, factorCsv, factorCsvHeads } from "./factors";
import { MONTHS, inr, istTime, pct, price, rupees, tone } from "./format";
import { CAPITAL, MARKET, PER, WITH, loadOriginals, loadPaper, loadPaperTrades, loadTest, loadTestTrades, type NvEffect, type NvOrig, type NvRow, type NvTrade } from "./nnvVersionsData";
import type { RiskBoard, RiskInput, RiskRow, Tier } from "./rankEngine";
import type { RankAnswer, RankAsk } from "./rankWorker";
import { useRowSeen } from "./rowSeen";
import { AVG_RET_TITLE, AVG_RS_TITLE, TRADED_TITLE } from "./tradedDays";

type Mode = "test" | "paper" | "orig";                  // the versions' test, their paper trading, the originals' test
const PAGE = 100;
const IN = new Intl.NumberFormat("en-IN");
const long = (iso: string) => (iso ? `${+iso.slice(8, 10)} ${MONTHS[+iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}` : "");
const share = (up: number, of: number) => (of ? `${Math.round((100 * up) / of)}%` : "none");
const mean = (sum: number, n: number) => inr(n ? sum / n : 0);
/** +₹6k, −₹1.5L: a day of all accounts together, short enough for the calendar's boxes on a phone (the strip above it has the full figures). */
const shortRs = (n: number) => { const a = Math.abs(n), s = n < 0 ? "−" : n > 0 ? "+" : ""; return a >= 99_500 ? `${s}₹${(a / 1e5).toFixed(a >= 9.95e5 ? 0 : 1)}L` : a >= 1000 ? `${s}₹${Math.round(a / 1000)}k` : `${s}₹${Math.round(a)}`; };

// -- the rank, worked out beside the page: three thousand accounts take a phone seconds -----------------------------------------------------------------
let worker: Worker | null = null;
const waiting: ((a: RankAnswer | null) => void)[] = [];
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
const input = (r: NvRow, sessions: string[]): RiskInput => {
  const closed = r.pnl - r.openPnl, byDay = r.days.reduce((s, d) => s + d.pnl, 0);
  return { id: r.key, capital: CAPITAL, net: r.pnl, realised: closed, unrealised: r.openPnl, closed: r.trades, wins: r.wins, pf: r.lost > 0 ? r.won / r.lost : r.won > 0 ? Infinity : null, days: r.days, sessions,
    overLimit: 0, reconciled: Math.abs(byDay - closed) <= 1, equityOk: Math.abs(r.won - r.lost - closed) <= 1, feedStale: false };
};
async function ranked(rows: NvRow[], sessions: string[]): Promise<RiskBoard> {
  const a = await ask({ inputs: rows.map((r) => input(r, sessions)) }), b: RiskBoard = { rows: {}, order: [], counts: { S: 0, A: 0, B: 0, C: 0, D: 0, F: 0, U: 0 }, n: rows.length, srBenchmark: null, trials: rows.length };
  if (!a || !("ids" in a)) return b;
  a.ids.forEach((id, i) => { b.rows[id] = { id, rank: a.rank[i], tier: a.tier[i] as Tier, why: "press View all details for the reasons", score: a.score[i], factorScore: a.score[i], evidence: { level: "Limited", weight: 1, byTrades: 1, bySessions: 1 },
    qualified: false, factors: [], checks: [], validation: [], sessions: sessions.length, activeDays: 0, psr: null, dsr: null, sharpe: null, maxDd: a.dd[i], worstDay: null, oos: null }; });
  return { ...b, counts: a.counts, srBenchmark: a.bench, trials: a.trials };
}
/** A paper desk's words where the figures are a test's. */
function testWords(r: RiskRow): RiskRow {
  return { ...r, why: r.why.replace("forward-testing duration", "length of the test").replace("out-of-sample validation", "last third of the test in profit"),
    checks: r.checks.map((c) => (c.key === "sessions" ? { ...c, label: "Length of the test" } : c.key === "oos" ? { ...c, label: "Last third of the test", need: "net positive" } : c)),
    validation: r.validation.map((v) => (v.label === "Fees and slippage" ? { ...v, note: "Angel One's charges, taxes and the bid-ask gap are in every trade" } : v.label === "Market data" ? { ...v, note: "real one-minute option prices of those days; nothing here is live" } : v)) };
}

type Model = { days: string[]; rows: NvRow[]; board: RiskBoard; recent: NvTrade[]; positions: NvTrade[]; split?: number; orig?: NvOrig[]; effects?: NvEffect[]; asof?: number; tag: string; load: (r: NvRow) => Promise<DbdTrade[]> };

/** One list: the test is read once; the paper trading is looked at every minute while the page is open. */
function useModel(mode: Mode) {
  const [m, setM] = useState<Model | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [soon, setSoon] = useState(false);
  useEffect(() => {
    let on = true, tag: string | undefined, busy = false;
    const say = (e: unknown) => { if (on) setErr(e instanceof Error ? e.message : "The figures could not be read."); };
    if (mode === "orig") {
      loadOriginals().then(async (f) => ({ ...f, board: await ranked(f.rows, f.days), recent: [], positions: [], tag: "orig", load: (r: NvRow) => loadTestTrades(r, true) })).then((x) => { if (on) setM(x); }).catch(say);
      return () => { on = false; };
    }
    if (mode === "test") {
      loadTest().then(async (f) => ({ ...f, board: await ranked(f.rows, f.days), recent: [], positions: [], tag: "test", load: loadTestTrades })).then((x) => { if (on) setM(x); }).catch(say);
      return () => { on = false; };
    }
    const look = async () => {
      if (document.hidden || busy) return;
      busy = true;
      try {
        const f = await loadPaper(tag);
        if (!on || f === "same") return;
        if (!f || !f.days.length) { setSoon(true); setErr(null); return; }
        const board = await ranked(f.rows, f.days);
        if (!on) return;
        tag = f.tag;
        startTransition(() => setM({ ...f, board, load: (r) => loadPaperTrades(r, f.seal) }));
        setSoon(false); setErr(null);
      } catch (e) { say(e); } finally { busy = false; }
    };
    look();
    const every = setInterval(look, 60000);
    document.addEventListener("visibilitychange", look);
    return () => { on = false; clearInterval(every); document.removeEventListener("visibilitychange", look); };
  }, [mode]);
  return { m, err, soon };
}

/** The latest traded days a row's strip shows: twelve, or fewer when they lie in more than four months (each month is a line of its own). */
const boxes = (days: StripDay[]) => { const m = new Set<string>(); let n = 0; for (const d of days.slice(-12).reverse()) { m.add(d.date.slice(0, 7)); if (m.size > 4) break; n += 1; } return Math.max(n, 1); };

const NO_OOS: FactorCol[] = ["oos"];      // the versions' test has its own: the months the choice had not seen
const factsOf = (r: NvRow, board: RiskBoard, test: boolean): Facts => ({ closed: r.trades, realised: r.pnl - r.openPnl, net: r.pnl, won: r.won, lost: r.lost, capital: CAPITAL, days: r.days, x: r.x ?? null, weeks: r.weeks,
  ddPct: board.rows[r.key]?.maxDd ?? null, test: test });
const CSV_HAS: FactorCol[] = ["pf", "dd"];      // the CSV file had these already
const Row = memo(function Row({ r, m, test, orig, onOpen }: { r: NvRow; m: Model; test: boolean; orig: boolean; onOpen: (key: string) => void }) {
  const cell = useRef<HTMLTableCellElement>(null), load = m.load;
  const [ref, seen] = useRowSeen<HTMLSpanElement>();
  useLayoutEffect(() => { setRowDays(cell.current, { days: r.days, capital: CAPITAL }); }, [r]);
  const pick = useMemo<RowPick>(() => ({ board: `premium-nnv-versions|${orig ? "originals" : test ? "backtest" : "paper28"}`, id: r.key, code: r.id, name: r.what, market: MARKET, capital: CAPITAL, words: test ? BACKTEST : PAPER,
    days: r.days, net: r.pnl - r.openPnl, trades: r.trades, load: () => load(r) }), [r, test, orig, load]);
  const c = dayCounts(r.days), k = c.n, ret = (100 * r.pnl) / CAPITAL, win = r.trades ? `${((100 * r.wins) / r.trades).toFixed(1)}%` : "—", any = r.trades > 0 || r.open > 0, of = WITH[r.of];
  const f = useMemo(() => factsOf(r, m.board, test), [r, m.board, test]);
  const strip = r.days.length ? <DayStrip days={r.days} max={boxes(r.days)} capital={CAPITAL} near /> : <span className="dst-count">no trade</span>;
  const days = (more: boolean) => (<>
    {more ? (
      <td ref={cell} className="dst-td" data-lb-days="ready" data-lb-id={r.key} data-lb-name={`${r.id} ${r.what}`} data-lb-cap={String(CAPITAL)} data-lb-mkt={MARKET}>
        <RowPickMark pick={pick} />
        <span ref={ref}>{seen ? strip : <span className="dst-count">…</span>}</span>
      </td>
    ) : <td className="dst-td">{seen ? strip : <span className="dst-count">…</span>}</td>}
    {more && <MonthEquityTds id={r.key} label={`${r.id} ${r.what}`} days={r.days} capital={CAPITAL} money={inr} near={seen} />}
    <td className="dst-num ps-pos">{c.n ? c.up : "—"}</td>
    <td className="dst-num ps-neg">{c.n ? c.down : "—"}</td>
    <td>{c.n ? <WinLossBar days={r.days} /> : "—"}</td>
  </>);
  return (
    <tr className="pd-row sg-still" data-nvv-key={r.key}>
      <RiskRankTd board={m.board} id={r.key} />
      <td>
        <span className="pd-name sg-still"><span className="pd-id">{r.id}</span> {r.what}</span>
        <div className="pd-sub">{orig ? r.by : `Version of ${of.id}: ${r.name} · ${r.by}`}</div>
        <button type="button" className="ps-chip dbd-open" title={`Its ${test ? "test" : "paper trading"} day by day: P&L, curve, win rates, drawdown and every trade`} onClick={(e) => { e.stopPropagation(); onOpen(r.key); }}>View all details</button>
      </td>
      <td className="pd-mkts">{MARKET}</td>
      <td className="sg-status">
        <span className={`sg-pill ${r.open ? "trade" : "idle"}`}>{test ? "Backtest" : r.open ? `${r.open} open` : r.trades ? "Paper trading" : "Waiting"}</span>
        <div className="sg-why">{orig ? "Real NIFTY option prices, minute by minute, one lot a trade, two or three where it is sold in parts." : test ? "Real NIFTY option prices, minute by minute, one lot a trade as its original." : any ? "Its original's signals, with this version's own rules." : "Waiting for a signal of its original that fits its rules."}{r.first ? ` First trade ${long(r.first)}, last ${long(r.last)}.` : ""}</div>
        <div className="sg-facts">
          <span title={TRADED_TITLE}>Trading days <b>{k}</b></span>
          <span title="Winning trades as a share of its trades">Win rate <b>{win}</b></span>
        </div>
      </td>
      <td>{IN.format(r.trades)}</td>
      {days(true)}
      <td>{win}</td>
      <td className={tone(r.pnl)}>{any ? inr(r.pnl) : "—"}{r.open ? <div className="pd-sub">{`${inr(r.openPnl)} still open`}</div> : null}</td>
      {r.seen && r.unseen && (<>
        <td className={tone(r.seen.pnl)}>{r.seen.trades ? inr(r.seen.pnl) : "—"}<div className="pd-sub">{`${IN.format(r.seen.trades)} trades`}</div></td>
        <td className={`nvv-new ${tone(r.unseen.pnl)}`}>{r.unseen.trades ? inr(r.unseen.pnl) : "—"}<div className="pd-sub">{r.unseen.trades ? `${pct((100 * r.unseen.pnl) / CAPITAL)} · ${IN.format(r.unseen.trades)} trades` : "no trade"}</div></td>
      </>)}
      <td>{rupees(CAPITAL)}</td>
      <td className={tone(ret)}>{any ? pct(ret, 3) : "—"}</td>
      <td>{k}</td>
      <td className={tone(k ? ret : null)}>{k ? pct(ret / k, 3) : "—"}</td>
      <td className={tone(k ? r.pnl : null)}>{k ? inr(r.pnl / k) : "—"}</td>
      <FactorTds f={f} skip={r.unseen ? NO_OOS : undefined} />
      {days(false)}
    </tr>
  );
}, (a, b) => a.r === b.r && a.test === b.test && a.onOpen === b.onOpen && a.m.board === b.m.board);

function saveCsv(name: string, rows: (string | number | null)[][]) {
  const q = (v: string | number | null) => { const s = v == null ? "" : String(v); return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([`\uFEFF${rows.map((r) => r.map(q).join(",")).join("\r\n")}\r\n`], { type: "text/csv;charset=utf-8" }));
  a.download = name;
  document.body.appendChild(a); a.click(); a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
const fix = (v: number, d = 2) => (Number.isFinite(v) ? Number(v.toFixed(d)) : null);

type Pick = "all" | "up" | "down" | "both" | "open" | "none";
type By = "rank" | "pnl" | "unseen" | "win" | "trades";
const PICKS: [Pick, string][] = [["all", "All"], ["up", "In profit"], ["down", "In loss"], ["both", "In profit in both periods"], ["open", "Open now"], ["none", "No trade"]];
const fits = (r: NvRow, p: Pick) => (p === "all" ? true : p === "up" ? r.pnl > 0 : p === "down" ? r.pnl < 0 : p === "none" ? !r.trades && !r.open : p === "open" ? r.open > 0 : (r.seen?.pnl ?? 0) > 0 && (r.unseen?.pnl ?? 0) > 0);

export default function NnvVersions() {
  const [mode, setMode] = useState<Mode>("test");
  const tab = (k: Mode, name: string, note: string) => (
    <button role="tab" aria-selected={mode === k} className={`sg-subtab${mode === k ? " on" : ""}`} onClick={() => setMode(k)}>{name}<span className="sg-count">{note}</span></button>
  );
  return (
    <div className="sg-seg nvv">
      <div className="sg-subtabs sg-studytabs" role="tablist" aria-label="Backtest or paper trading">
        {tab("test", "Backtest", "last 2 years")}
        {tab("paper", "Paper trading", "from 28 Dec 2026")}
        {tab("orig", `The ${WITH.length} originals' backtest`, "last 2 years")}
      </div>
      <Board key={mode} mode={mode} />
      <style jsx global>{`
        .nvv .sg-table td:nth-child(2), .nvv .sg-table th:nth-child(n+2):nth-child(-n+4), .nvv .sg-table .dst-td, .nvv .sg-table th:nth-child(n+6):nth-child(-n+8) { text-align: left; }
        .nvv-cal { margin-top: 16px; }
        .nvv-csv { margin-left: auto; }
        .nvv-in { padding: 7px 10px; border-radius: 10px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); font: inherit; font-size: 13px; max-width: 100%; }
        .nvv-find { min-width: 250px; }
        .nvv-pages { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 12px; font-size: 13px; color: var(--text-muted); }
        .nvv-pages button:disabled { opacity: .45; cursor: default; }
        td.nvv-new, th.nvv-new { background: var(--brand-dim); }
        .nvv-fx td, .nvv-fx th { white-space: normal; }
        @media (max-width: 640px) { .nvv-csv { margin-left: 0; } .nvv-find, .nvv-pages select { width: 100%; } }
      `}</style>
    </div>
  );
}

function Board({ mode }: { mode: Mode }) {
  const orig = mode === "orig", test = mode !== "paper";
  const { m, err, soon } = useModel(mode);
  const [pick, setPick] = useState<Pick>("all");
  const [find, setFind] = useState("");
  const [of, setOf] = useState("all");
  const [best, setBest] = useState(false);
  const [by, setBy] = useState<By>("rank");
  const [page, setPage] = useState(0);
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [risk, setRisk] = useState<{ key: string; row: RiskRow } | null>(null);
  const table = useRef<HTMLTableElement>(null);
  const recs = useMemo<NvRow[]>(() => m?.rows ?? [], [m]), board = m?.board ?? null;
  const mine = useMemo(() => (of === "all" ? recs : recs.filter((r) => r.of === Number(of))), [recs, of]);
  const found = useMemo(() => {
    const w = find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return w.length ? mine.filter((r) => { const t = `${r.id} ${r.name} ${r.what} ${r.by}`.toLowerCase(); return w.every((x) => t.includes(x)); }) : mine;
  }, [mine, find]);
  const n = useMemo(() => Object.fromEntries(PICKS.map(([k]) => [k, found.filter((r) => fits(r, k)).length])) as Record<Pick, number>, [found]);
  const list = useMemo(() => {
    const place = (r: NvRow) => board?.rows[r.key]?.rank ?? 1e9;
    let l = found.filter((r) => fits(r, pick)).sort((a, b) => place(a) - place(b));
    if (best) { const had = new Set<number>(); l = l.filter((r) => !had.has(r.of) && had.add(r.of)); }
    if (by !== "rank") {
      const v = (r: NvRow) => (by === "pnl" ? r.pnl : by === "unseen" ? r.unseen?.pnl ?? 0 : by === "trades" ? r.trades : r.trades ? r.wins / r.trades : -1);
      l = l.map((r) => [v(r), r] as const).sort((a, b) => b[0] - a[0]).map((x) => x[1]);
    }
    return l;
  }, [found, pick, best, by, board]);
  const pages = Math.max(1, Math.ceil(list.length / PAGE)), at = Math.min(page, pages - 1), cut = list.slice(at * PAGE, (at + 1) * PAGE);
  const ids = useMemo(() => (of === "all" && pick === "all" && !find && !best ? undefined : list.map((r) => r.key)), [of, pick, find, best, list]);
  const all = useMemo(() => {
    const day = new Map<string, StripDay>();
    let pnl = 0, trades = 0, wins = 0, open = 0, openPnl = 0, traded = 0, seen = 0, later = 0, laterUp = 0, laterN = 0;
    for (const r of mine) {
      pnl += r.pnl; trades += r.trades; wins += r.wins; open += r.open; openPnl += r.openPnl; traded += r.trades || r.open ? 1 : 0; seen += r.seen?.pnl ?? 0;
      if (r.unseen?.trades) { later += r.unseen.pnl; laterN += 1; laterUp += r.unseen.pnl > 0 ? 1 : 0; }
      for (const d of r.days) { const x = day.get(d.date); if (x) { x.pnl += d.pnl; x.trades = (x.trades ?? 0) + (d.trades ?? 0); x.wins = (x.wins ?? 0) + (d.wins ?? 0); } else day.set(d.date, { ...d }); }
    }
    const from = m?.orig ? [...new Set(mine.map((r) => r.of))].map((i) => m.orig![i]).filter((x) => x.unseenTrades > 0) : [];
    return { cap: mine.length * CAPITAL, pnl, trades, wins, open, openPnl, traded, seen, later, laterUp: share(laterUp, laterN), laterEach: mean(later, laterN),
      origUp: share(from.filter((x) => x.unseen > 0).length, from.length), origEach: mean(from.reduce((s, x) => s + x.unseen, 0), from.length), days: [...day.values()].sort((a, b) => a.date.localeCompare(b.date)) };
  }, [mine, m]);
  const byKey = useMemo(() => new Map(recs.map((r) => [r.key, r])), [recs]);
  const open = useCallback((key: string) => setOpenKey(key), []);
  const close = useCallback(() => setOpenKey(null), []);
  useEffect(() => {
    if (!openKey || !m) return;
    let on = true;
    ask({ row: openKey }).then((a) => { if (on && a && "row" in a && a.risk) setRisk({ key: openKey, row: test ? testWords(a.risk) : a.risk }); });
    return () => { on = false; };
  }, [openKey, m, test]);
  const target = useMemo<DbdTarget | null>(() => {
    const r = openKey ? byKey.get(openKey) : null;
    if (!r || !m || !board) return null;
    const o = WITH[r.of], last = m.days[m.days.length - 1];
    return { id: r.id, name: r.what, capital: CAPITAL, mkt: "NIFTY_OPT", market: MARKET, channel: r.by, stamp: m.tag, risk: risk?.key === r.key ? { row: risk.row, n: board.n } : undefined,
      own: test ? { load: () => m.load(r), trade: "backtest trade", until: last, basis: "the money the account starts with", source: "Backtest on saved one-minute NIFTY option prices; nothing here is live.",
        note: orig ? `Backtest, ${long(m.days[0])} to ${long(last)}, of the rule as the paper account ${r.id} plays it. Returns are the net P&L, after all charges, of all ${IN.format(r.trades)} trades, on ${rupees(CAPITAL)}. Good results in the past are no proof for the future.`
          : `Backtest, ${long(m.days[0])} to ${long(last)}. ${r.id} plays ${o.id} (${o.name}) with these changes: ${r.what}. The changes were chosen on the months until ${long(m.days[(m.split ?? 1) - 1])}. Returns are the net P&L, after all charges, of all ${IN.format(r.trades)} trades, on ${rupees(CAPITAL)}. Good results in the past are no proof for the future.` }
        : { load: () => m.load(r), basis: "the money the account started with", source: "Paper trading on the option quotes this app records every minute; no real order is placed." } };
  }, [openKey, byKey, board, m, risk, test, orig]);
  const recent = useMemo(() => (m?.recent ?? []).filter((t) => of === "all" || Math.floor(t.n / PER) === Number(of)), [m, of]);
  const positions = useMemo(() => (m?.positions ?? []).filter((t) => of === "all" || Math.floor(t.n / PER) === Number(of)), [m, of]);

  const total = WITH.length * PER, heading = orig ? `The ${WITH.length} originals` : `10 Optimized Versions${test ? "" : ", paper trading"}`;
  if (err && !m) return <GlassPanel title={heading}><p className="ps-foot ps-neg">{err}</p></GlassPanel>;
  if (soon && !m) return (
    <GlassPanel title={heading} note="starts Monday 28 Dec 2026, 9:15">
      <p className="ps-foot">{`All ${IN.format(total)} versions are set up, each with its own account of ${rupees(CAPITAL)}. They start paper trading on Monday 28 December 2026 at 9:15, and their trades show here every two minutes. No real money is used.`}</p>
    </GlassPanel>
  );
  if (!m || !board) return <GlassPanel title={heading}><p className="ps-foot">{test ? "Loading the test…" : "Loading the paper trades…"}</p></GlassPanel>;
  const from = long(m.days[0]), to = long(m.days[m.days.length - 1]), seenTo = m.split ? long(m.days[m.split - 1]) : "", newFrom = m.split ? long(m.days[m.split]) : "";
  const go = <T,>(f: (v: T) => void) => (v: T) => { f(v); setPage(0); };
  const asof = m.asof ? new Date((m.asof + 19800) * 1000).toISOString() : "";
  const up = mine.filter((r) => r.pnl > 0).length, down = mine.filter((r) => r.pnl < 0).length;

  const download = () => {
    const months = [...new Set(m.days.map((d) => d.slice(0, 7)))];
    saveCsv(`nifty_new_videos_${orig ? "originals" : test ? "versions" : "versions_paper"}_${list.length}.csv`, [["Rank", "Tier", "Score (of 100)", orig ? "Strategy" : "Version", orig ? "Name" : "What it changes", "Original", "Original's name", "Channel", "Market", "First trade", "Last trade", "Trades", "Win days", "Loss days", "Win days (% of days with a trade)",
      "Win rate (% of trades)", "P&L (Rs)", ...(test ? [] : ["Of that, still open (Rs)"]), ...(m.split ? [`P&L until ${seenTo}, the months it was chosen on (Rs)`, `P&L from ${newFrom}, months the choice had not seen (Rs)`] : []), "Capital (Rs)", "Total return (%)", "Trading days",
      "Avg daily return (%)", "Avg daily profit (Rs)", "Profit factor", "Deepest fall (%)", ...factorCsvHeads(CSV_HAS), ...months.map((x) => `${x} (Rs)`)],
      ...list.map((r) => {
        const q = board.rows[r.key], c = dayCounts(r.days), k = c.n, sum: Record<string, number> = {};
        r.days.forEach((d) => { sum[d.date.slice(0, 7)] = (sum[d.date.slice(0, 7)] ?? 0) + d.pnl; });
        return [q?.rank ?? null, q?.tier ?? "", q?.score == null ? null : fix(q.score, 1), r.id, r.what, WITH[r.of].id, r.name, r.by, MARKET, r.first, r.last, r.trades, c.up, c.down, c.winPct == null ? null : fix(c.winPct, 1),
          r.trades ? fix((100 * r.wins) / r.trades, 1) : null, Math.round(r.pnl), ...(test ? [] : [Math.round(r.openPnl)]), ...(m.split ? [r.seen?.pnl ?? null, r.unseen?.pnl ?? null] : []), CAPITAL, fix((100 * r.pnl) / CAPITAL, 3), k,
          k ? fix((100 * r.pnl) / CAPITAL / k, 4) : null, k ? fix(r.pnl / k) : null, r.lost ? fix(r.won / r.lost) : null, q?.maxDd == null ? null : fix(q.maxDd), ...factorCsv(factsOf(r, board, test), CSV_HAS), ...months.map((x) => Math.round(sum[x] ?? 0))];
      })]);
  };
  const heads = (more: boolean) => (<>
    <th title="One box per day it closed a trade: the number is the day of the month, boxes read oldest to latest under each month, the latest day is outlined; the latest 12 show, +N more days shows the rest; green in profit, red in loss, grey flat">Daily performance</th>
    {more && <><th title={MONTH_HEAD_TITLE}>Monthly performance</th><th title={EQ_HEAD_TITLE}>Equity curve</th></>}
    <th title="Days in profit, of the days with a trade">Win days</th><th title="Days in loss, of the days with a trade">Loss days</th><th title="Days in profit as a share of the days with a trade; the bar shows profit, flat and loss days">Win/Loss %</th>
  </>);
  const turn = (p: number) => { setPage(p); table.current?.closest(".panel")?.scrollIntoView({ block: "start" }); };
  const pager = pages > 1 && (
    <div className="nvv-pages">
      <button type="button" className="ps-chip" disabled={at === 0} onClick={() => turn(at - 1)}>Back</button>
      <span>{`${IN.format(at * PAGE + 1)} to ${IN.format(Math.min((at + 1) * PAGE, list.length))} of ${IN.format(list.length)}`}</span>
      <button type="button" className="ps-chip" disabled={at >= pages - 1} onClick={() => turn(at + 1)}>Next {PAGE}</button>
    </div>
  );
  const tile = (name: string, value: ReactNode, sub: string, cls = "") => (
    <div className="pd-tile"><span className="ps-stat-label">{name}</span><span className={`pd-tile-val ${cls}`}>{value}</span><span className="pd-tile-sub">{sub}</span></div>
  );

  return (
    <>
      <div className="ps-banner" role="note">
        <span className="ps-pill ps-pill-warn">{test ? "Backtest" : "Paper only"}</span>
        {orig ? <span><b>{`The ${WITH.length} strategies as their paper accounts play them, on two years of real one-minute option prices. Nothing in them was chosen or changed by these results.`}</b>{` ${IN.format(up)} of ${IN.format(mine.length)} ended in profit. None is proven.`}</span> : test ? <span>
          <b>{`Each version keeps its original's signals and changes one to four settings. They were chosen on the months from ${from} to ${seenTo}, so those months look good by design. The blue column, ${newFrom} to ${to}, was not used to choose them and is the honest one.`}</b>
          {` There they lost ${all.laterEach.replace("−", "")} an account, their originals ${all.origEach.replace("−", "")}. None is proven.`}
        </span> : <span><b>{`All ${IN.format(total)} versions trade on paper from 28 December 2026, each on its own account.`}</b>{" Their rules were fixed on 27 December 2026 and are not changed. No real money is used."}</span>}
      </div>
      {err && <p className="ps-foot ps-neg">{`The last refresh failed (${err}); showing the previous figures.`}</p>}

      <div className="pd-tiles">
        {tile(orig ? "Strategies" : "Versions", IN.format(mine.length), test ? `${IN.format(up)} in profit, ${IN.format(down)} in loss` : `${IN.format(all.traded)} have traded, ${IN.format(mine.length - all.traded)} waiting`)}
        {tile("P&L, after costs", inr(all.pnl), orig ? `${mean(all.pnl, mine.length)} an account` : test ? `${inr(all.seen)} of it in the months they were chosen on: that part proves nothing` : `${IN.format(up)} in profit, ${IN.format(down)} in loss`, tone(all.pnl))}
        {m.split && tile(`Unseen months, from ${newFrom}`, inr(all.later), `${all.laterUp} in profit, ${all.laterEach} an account. Their originals: ${all.origUp} in profit, ${all.origEach} an account`, tone(all.later))}
        {!test && tile("Open now", IN.format(all.open), all.open ? `${inr(all.openPnl)} so far` : "no open position")}
        {tile("Trades", IN.format(all.trades), all.trades ? `${((100 * all.wins) / all.trades).toFixed(1)}% won` : "none")}
        {tile(test ? "Market days tested" : "Market days", m.days.length, test ? `${from} to ${to}` : `since 28 Dec 2026; as of ${asof.slice(11, 16)}, ${long(asof.slice(0, 10))}`)}
      </div>

      {all.days.length > 0 && (
        <GlassPanel title="Daily performance" note={`${orig ? "every strategy together" : of === "all" ? "every version together" : `the versions of ${WITH[Number(of)].id} together`}, ${test ? "backtest" : "paper trading"}`}>
          <DayBlock days={all.days.slice(-60)} capital={all.cap} title={`All ${IN.format(mine.length)} together, ${all.days.length > 60 ? "the last 60 days" : "every day"}`} note={test ? "backtest" : "closed trades"} />
          <div className="nvv-cal"><DayCalendar days={all.days} months={3} money={shortRs} rest="each row's own calendar shows every month. k is thousand rupees, L is lakh" /></div>
          <p className="ps-foot">Each day adds up the net P&amp;L of every trade {orig ? "they" : "these versions"} took that day. Each row below has its own full calendar and curve.</p>
        </GlassPanel>
      )}

      <GlassPanel title={heading} note="ranked">
        <div className="ps-chips">
          {PICKS.filter(([k]) => (k === "both" ? !!m.split : k === "open" ? !test : k !== "none" || n.none > 0)).map(([k, t]) => (
            <button key={k} type="button" className={`ps-chip${pick === k ? " on" : ""}`} aria-pressed={pick === k} onClick={() => go(setPick)(k)}>{`${t} · ${IN.format(n[k])}`}</button>
          ))}
          {!orig && <button type="button" className={`ps-chip${best ? " on" : ""}`} aria-pressed={best} title="Of the ten versions of a strategy, only the one with the best rank" onClick={() => go(setBest)(!best)}>Best version of each</button>}
          <button type="button" className="ps-chip nvv-csv" title="Every row the filters leave, not only the rows on this page" onClick={download}>Download CSV</button>
        </div>
        <div className="ps-chips">
          <input className="nvv-in nvv-find" type="search" value={find} placeholder={`Find in all ${IN.format(mine.length)}, e.g. NB-014 or ${orig ? "Supertrend" : "trailing stop"}`} aria-label="Find by id or a word" onChange={(e) => go(setFind)(e.target.value)} />
          {!orig && <label className="nvv-pages">Versions of <select className="nvv-in" value={of} onChange={(e) => go(setOf)(e.target.value)}>
            <option value="all">{`all ${WITH.length} strategies`}</option>
            {WITH.map((o, i) => <option key={o.id} value={i}>{`${o.id} ${o.name}`}</option>)}
          </select></label>}
          <label className="nvv-pages">Order by <select className="nvv-in" value={by} onChange={(e) => go(setBy)(e.target.value as By)}>
            <option value="rank">Rank</option><option value="pnl">P&amp;L</option>{m.split && <option value="unseen">P&amp;L in the unseen months</option>}<option value="win">Win rate</option><option value="trades">Trades</option>
          </select></label>
          {pager}
        </div>
        <RiskRankNote board={board} loaded={recs.length} total={recs.length} failed={0} scope={`against the other ${test ? "backtests" : "accounts"} of this list`} ids={ids}
          foot={<p className="ps-foot">{test ? "The daily series has one value for each market day of the test, zero on a day without a trade. " + (orig ? "" : "The luck check counts only the versions on this board; about a thousand of each strategy were tried before these were chosen, so it is too kind.")
            : "Every account started on 28 December 2026, so for the first three months the rank rests on few days. A trade counts on the day it was opened; open positions count at the last price."}</p>} />
        {!list.length ? <p className="ps-foot">Nothing fits this filter.</p> : (<>
          <ScrollBox className="ps-scroll">
            <table className="ps-table sg-table" ref={table}>
              <thead><tr><RiskRankTh /><th>Strategy</th><th>Market</th><th>Status</th><th>Trades</th>{heads(true)}<th>Win rate</th><th>P&amp;L</th>
                {m.split && <><th title={`Net P&L from ${from} to ${seenTo}: the months the changes were chosen on, so it always looks good`}>Months it was chosen on</th><th className="nvv-new" title={`Net P&L from ${newFrom} to ${to}: months the choice had not seen`}>Unseen months</th></>}
                <th title="The money each account starts with">Capital</th><th title="Net P&L after all costs, as a share of the capital">Total return</th><th title={TRADED_TITLE}>Trading days</th>
                <th title={AVG_RET_TITLE}>Avg daily return</th><th title={AVG_RS_TITLE}>Avg daily profit</th><FactorThs skip={m.split ? NO_OOS : undefined} />{heads(false)}</tr></thead>
              <LongBody rows={cut}>{(r) => <Row key={r.key} r={r} m={m} test={test} orig={orig} onOpen={open} />}</LongBody>
            </table>
          </ScrollBox>
          {pager}
          <p className="ps-foot"><DayLegend /></p>
          <p className="ps-foot">{FACTOR_NOTE}</p>
          <p className="ps-foot">
            {`Each account holds ${rupees(CAPITAL)} and trades one lot (65), or two or three where ${orig ? "it is sold" : "the original sells"} in parts, so the returns in percent are small. The arrows and filters over the table work on the rows shown; the boxes above it work on all. `}
            {test ? "Prices are saved one-minute option prices with a measured bid-ask gap" : "Bought at the recorded ask and sold at the recorded bid"}{", after Angel One's charges."}
          </p>
        </>)}
      </GlassPanel>

      {test && m.effects && m.effects.length > 0 && <Effects list={m.effects} seenTo={seenTo} newFrom={newFrom} />}
      {target && <DayByDay target={target} onClose={close} />}

      {!test && (<>
        <GlassPanel title="Open positions" note={positions.length > 60 ? `the newest 60 of ${IN.format(positions.length)}` : `${IN.format(positions.length)} open`}>
          {positions.length ? <Trades list={positions.slice(0, 60)} open /> : <p className="ps-foot">No open position now.</p>}
        </GlassPanel>
        <GlassPanel title="Latest closed trades" note="today's newest 40">{recent.length ? <Trades list={recent} /> : <p className="ps-foot">No closed trade yet today.</p>}</GlassPanel>
      </>)}
    </>
  );
}

function Effects({ list, seenTo, newFrom }: { list: NvEffect[]; seenTo: string; newFrom: string }) {
  return (
    <GlassPanel title="What each change did to a trade" note={`the average over all ${WITH.length} strategies, against the original's trades`}>
      <div className="ps-scroll"><table className="ps-table nvv-fx">
        <thead><tr><th>Change</th><th>Strategies tried</th><th>{`Rupees a trade, until ${seenTo}`}</th><th className="nvv-new">{`Rupees a trade, from ${newFrom} (unseen)`}</th></tr></thead>
        <tbody>{list.map((e) => <tr key={e.what}><td>{e.what}</td><td>{e.strategies}</td><td className={tone(e.seen)}>{inr(e.seen)}</td><td className={`nvv-new ${tone(e.unseen)}`}>{inr(e.unseen)}</td></tr>)}</tbody>
      </table></div>
      <p className="ps-foot">A plus means: with this one change a trade lost less, or won more, than without it. No change alone was enough to turn the average trade into a profit.</p>
    </GlassPanel>
  );
}

function Trades({ list, open }: { list: NvTrade[]; open?: boolean }) {
  return (
    <div className="ps-scroll"><table className="ps-table">
      <thead><tr><th>Version</th><th>Instrument</th><th>Side</th><th>Qty</th><th>Entered (IST)</th><th>Entry</th><th>{open ? "Now" : "Exit"}</th>{!open && <><th>Left (IST)</th><th>Why</th></>}<th>Net P&amp;L</th></tr></thead>
      <tbody>{list.map((t, i) => (
        <tr key={i}><td className="ps-name">{t.id}</td><td>{t.sym}</td><td>{t.side > 0 ? "Long" : "Short"}</td><td>{t.qty}</td><td>{istTime(t.entryT)}</td><td>{price(t.entry)}</td><td>{price(t.exit)}</td>
          {!open && <><td>{istTime(t.exitT)}</td><td>{t.why}</td></>}<td className={tone(t.pnl)}>{inr(t.pnl)}</td></tr>
      ))}</tbody>
    </table></div>
  );
}
