"use client";

// The strategies board of the Gold BACKTESTING module (25 Dec 2026): the Premium Strategies board (premium-strategies/Segments.tsx) on backtest rows -
// the same tiles, daily performance, filters, risk-adjusted rank, table, day boxes, calendars, curves and View all details - fed from the static files
// under /gbt/ instead of the paper desk. Every row is its own account of Rs 10 lakh, worked out at 1x and as a real 10x account (gbData.ts run());
// `lev` picks which of the two the day columns, the curve, the P&L and the rank read. Nothing here is live and nothing can place an order.
//
// A row's days are in hand, so its Daily performance cell registers them itself (setRowDays) and always says "ready": the shared filter bar
// (LeaderboardTools: search, date range, winning streak, column filters) works at once on all 501 rows, while the boxes, the calendar and the
// curve are drawn only as a row nears the view. The first rows are drawn at once and the rest right after, so a long board opens quickly. The cell
// names no export source, because the export server cannot read these rows: the bar shows no Export button here and the board has its own "Download CSV".
import { memo, startTransition, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { BACKTEST, setRowDays, type RowPick } from "../../components/leaderboard/lbRegistry";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "../premium-strategies/EquitySpark";
import { RiskRankNote, RiskRankTd, RiskRankTh, sortByRisk } from "../premium-strategies/RiskRank";
import { DayBlock, DayCalendar, DayLegend, DayStrip, WinLossBar, dayCounts, type StripDay } from "../premium-strategies/dailyStrip";
import { inr, istTime, pct, price, rupees, tone } from "../premium-strategies/format";
import { rankBoard, type RiskBoard, type RiskInput } from "../premium-strategies/rankEngine";
import { useRowSeen } from "../premium-strategies/rowSeen";
import GbDetails, { TEST_MONTHS, dbdTrades, dayYear, fix, ounces, saveCsv } from "./GbDetails";
import { TRADED_TITLE } from "../premium-strategies/tradedDays";
import { CAPITAL, istDay, sessionsOf, type BtRow, type BtRun, type GbIndex } from "./gbData";

export type GbBoardProps = {
  rows: BtRow[];                    // every row of this board (an original and its versions, or the 56 originals)
  lev: 1 | 10;                      // which account the day columns, the curve and the details show
  setLev: (x: 1 | 10) => void;
  what: string;                     // the panels' note: which strategies these are
  title?: string;                   // the strategies panel's title
  rules?: GbIndex["rules"];         // the originals' exact rules, for View all details
  order?: "rank" | "given";         // the first order of the rows: the risk-adjusted rank, or as handed in
};

/** A row with both its accounts worked out. */
type Rec = { key: string; row: BtRow; r1: BtRun; r10: BtRun; sessions: string[]; first: string | null; last: string | null };
const runOf = (x: Rec, lev: 1 | 10) => (lev === 10 ? x.r10 : x.r1);
/** An account's days with a closed trade: its trading days, one for each of its boxes (28 Dec 2026; the days gold could trade before). */
const daysOf = (r: BtRun) => r.days.length;
/** A total spread over them; null with none. */
const aDay = (v: number, r: BtRun) => (r.days.length ? v / r.days.length : null);
const monthsUp = (r: BtRun) => r.months.filter((m) => m.pnl > 0).length;
const winPct = (r: BtRun) => (r.pnl.length ? (100 * r.wins) / r.pnl.length : null);
const IN = new Intl.NumberFormat("en-IN");
const lakhs = (n: number) => IN.format(n);

function recsOf(rows: BtRow[]): Rec[] {
  const seen = new Map<string, number>(), cal = new Map<boolean, string[]>();
  return rows.map((row) => {
    const id = `${row.st}|${row.id}`, n = seen.get(id) ?? 0, sf = row.s.startsWith("SF");
    seen.set(id, n + 1);
    if (!cal.has(sf)) cal.set(sf, sessionsOf(row.s));
    const ts = row.trades;
    return { key: n ? `${id}#${n}` : id, row, r1: row.at(1), r10: row.at(10), sessions: cal.get(sf)!, first: ts.length ? istDay(ts[0].entryT) : null,
      last: ts.length ? istDay(ts.reduce((m, t) => Math.max(m, t.exitT), 0)) : null };
  });
}

// ── the rank ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

// the morning after the last booked day: a trade still open when the data ends (18 Dec, midnight UTC) closes at 05:30 on the 19th in India
const NOW = Date.parse("2026-12-20T06:00:00Z");

function riskInput(x: Rec, lev: 1 | 10): RiskInput {
  const r = runOf(x, lev), net = r.end - CAPITAL;
  const realised = r.pnl.reduce((s, p) => s + p, 0), byDay = r.days.reduce((s, d) => s + d.pnl, 0);
  return { id: x.key, capital: CAPITAL, net, realised, unrealised: 0, closed: r.pnl.length, wins: r.wins,
    pf: r.grossLoss > 0 ? r.grossWin / r.grossLoss : r.grossWin > 0 ? Infinity : null, days: r.days, sessions: x.sessions, overLimit: 0,
    // checked, not assumed: the trades add up to the account's gain, and the capital plus every day's result is the money at the end
    reconciled: Math.abs(realised - net) <= 1, equityOk: Math.abs(CAPITAL + byDay - r.end) <= 1, feedStale: false };
}

/** The engine's words are a paper desk's; a backtest's own say the same of its record (the figures are untouched). */
function inWords(b: RiskBoard): RiskBoard {
  const why = (s: string) => s.replace("forward-testing duration", "length of the test").replace("out-of-sample validation", "last third of the test in profit");
  for (const r of Object.values(b.rows)) {
    r.why = why(r.why);
    r.checks = r.checks.map((c) => (c.key === "sessions" ? { ...c, label: "Length of the test" }
      : c.key === "oos" ? { ...c, label: "Last third of the test", need: "net positive" }
        : c.key === "limits" ? { ...c, label: "Trades past the account's money", need: "none" } : c));
    r.validation = r.validation.map((v) => (v.label === "Fees and slippage" ? { ...v, note: "Delta's fees with GST, the spread, slippage and funding are in every trade" }
      : v.label === "Market data" ? { ...v, note: "Delta Exchange's own XAUTUSD prices of those months; nothing here is live" } : v));
  }
  return b;
}

// ── a row ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

/** A percentage cell, with its trades under it where they are its own (a plain element: a board has thousands). */
const pc = (v: number | null, d = 2, n?: number | null) => (
  <td className={tone(v)}>{pct(v, d)}{n != null && v != null ? <div className="pd-sub">{`${lakhs(n)} trades`}</div> : null}</td>
);

const BoardRow = memo(function BoardRow({ x, lev, board, onOpen }: { x: Rec; lev: 1 | 10; board: RiskBoard; onOpen: (key: string) => void }) {
  const { row, r1, r10 } = x, r = runOf(x, lev), n = r.pnl.length, days: StripDay[] = r.days;
  const cell = useRef<HTMLTableCellElement>(null);
  const [ref, seen] = useRowSeen<HTMLSpanElement>();
  useLayoutEffect(() => { setRowDays(cell.current, { days, capital: CAPITAL }); }, [days]);
  // its tick box and the combined view (26 Dec 2026)
  const pick = useMemo<RowPick>(() => ({ board: `gold-backtest|${lev}x`, id: x.key, code: row.id, name: row.name, market: "Delta XAUTUSD", capital: CAPITAL, words: BACKTEST, days,
    load: () => Promise.resolve(dbdTrades(row, lev)) }), [x.key, row, lev, days]);
  const c = dayCounts(days), win = winPct(r), rs1 = aDay(r1.end - CAPITAL, r1), rs10 = aDay(r10.end - CAPITAL, r10);
  const winText = win == null ? "—" : `${win.toFixed(1)}%`;
  return (
    <tr className="pd-row sg-still" data-gb-key={x.key}>
      <RiskRankTd board={board} id={x.key} />
      <td>
        <span className="pd-name sg-still"><span className="pd-id">{row.id}</span> {row.name}</span>
        <div className="pd-sub">{row.v === "original" ? "the original, nothing changed" : row.w}</div>
        <button type="button" className="ps-chip dbd-open" title="Its day-by-day P&L, curve, months, checks and every trade, at 1x and 10x"
          onClick={(e) => { e.stopPropagation(); onOpen(x.key); }}>
          View all details
        </button>
      </td>
      <td className="pd-mkts">Delta XAUTUSD</td>
      <td className="sg-status">
        <span className="sg-pill idle">Backtest</span>
        <div className="sg-why">
          {x.first && x.last ? `First trade ${dayYear(x.first)}, last closed ${dayYear(x.last)}.` : "No trade in these months."}
          {r10.goneOn ? <b className="ps-neg">{` Wiped out on ${dayYear(r10.goneOn)} at 10x.`}</b> : null}
          {row.o ? ` +${row.o} still open on 18 Dec, left out.` : ""}
        </div>
        <div className="sg-facts">
          <span title={`${TRADED_TITLE} (the Trading days column)`}>Trading days <b>{c.n}</b></span>
          <span title="Winning trades as a share of its closed trades (the Win rate column)">Win rate <b>{winText}</b></span>
        </div>
      </td>
      <td>{lakhs(n)}</td>
      <td ref={cell} className="dst-td" data-lb-days="ready" data-lb-id={row.id} data-lb-name={`${row.id} ${row.name}`} data-lb-cap={String(CAPITAL)} data-lb-mkt="Delta XAUTUSD">
        <RowPickMark pick={pick} />
        <span ref={ref}>
          {!seen ? <span className="dst-count">…</span> : days.length ? <DayStrip days={days} max={12} capital={CAPITAL} /> : <span className="dst-count">no closed trade</span>}
        </span>
      </td>
      <MonthEquityTds id={x.key} label={`${row.id} ${row.name}`} days={days} capital={CAPITAL} money={inr} />
      <td className="dst-num ps-pos">{c.n ? c.up : "—"}</td>
      <td className="dst-num ps-neg">{c.n ? c.down : "—"}</td>
      <td>{c.n ? <WinLossBar days={days} /> : "—"}</td>
      <td>{winText}</td>
      <td className={tone(r.end - CAPITAL)}>{n ? inr(r.end - CAPITAL) : "—"}</td>
      <td>{rupees(CAPITAL)}</td>
      {pc(n ? r1.pct : null)}
      {pc(n ? r10.pct : null)}
      <td>{c.n}</td>
      {pc(aDay(r1.pct, r1), 3)}
      {pc(aDay(r10.pct, r10), 3)}
      <td className={tone(rs1)}>{rs1 == null ? "—" : inr(rs1)}</td>
      <td className={tone(rs10)}>{rs10 == null ? "—" : inr(rs10)}</td>
      <td>{n ? monthsUp(r) : "—"}</td>
      {pc(n ? r1.fall : null)}
      {pc(n ? r10.fall : null)}
      {pc(row.q, 2, row.qn)}
      {pc(row.a, 2, row.an)}
      {pc(row.b, 2, row.bn)}
      {pc(row.z)}
    </tr>
  );
});

/** A head whose explanation shows when its words are hovered (the sorter writes its own title on the cell). */
const Th = ({ t, children }: { t: string; children: string }) => <th><span title={t}>{children}</span></th>;

function Head({ lev }: { lev: 1 | 10 }) {
  const at = `the ${lev}x account's`;
  return (
    <thead><tr>
      <RiskRankTh /><th>Strategy</th><th>Market</th><th>Status</th><Th t="Trades closed in the test">Trades</Th>
      <Th t={`One box per day it closed a trade, ${at}: the number is the day of the month, boxes read oldest to latest under each month, the latest day is outlined; the latest 12 show, +N more days shows the rest; green in profit, red in loss, grey flat`}>Daily performance</Th>
      <Th t={MONTH_HEAD_TITLE}>Monthly performance</Th><Th t={EQ_HEAD_TITLE}>Equity curve</Th>
      <Th t={`Days in profit, of the days with a closed trade (${at})`}>Win days</Th><Th t={`Days in loss, of the days with a closed trade (${at})`}>Loss days</Th>
      <Th t="Days in profit as a share of the days with a closed trade; the bar shows profit, flat and loss days">{"Win/Loss %"}</Th>
      <Th t="Winning trades as a share of the closed trades">Win rate</Th><Th t={`Net P&L after all costs, ${at}`}>{"P&L"}</Th>
      <Th t="The money each row starts with. Every result is reinvested">Capital</Th>
      <Th t="Always the 1x account: net P&L after all costs as a share of the capital">Total return</Th>
      <Th t="Always the 10x account, worked out trade by trade: positions ten times the money in the account at that moment. It is not ten times the Total return">Leverage 10x return</Th>
      <Th t={`${TRADED_TITLE} (${at})`}>Trading days</Th>
      <Th t="The 1x account's total return divided by its trading days (arithmetic, not compounded)">Avg daily return</Th>
      <Th t="The 10x account's return divided by its trading days: its own figure, not ten times the one beside it">Avg daily return on leverage 10x</Th>
      <Th t="The 1x account's net P&L divided by its trading days">Avg daily profit</Th>
      <Th t="The 10x account's net P&L divided by its trading days: its own figure, not ten times the one beside it">Avg daily profit on leverage 10x</Th>
      <Th t={`Months of June to December in profit (${at})`}>Months up (of 7)</Th>
      <Th t="The deepest fall of the 1x account from its highest point, counted each time a trade closed">Deepest fall (1x)</Th>
      <Th t="The deepest fall of the 10x account from its highest point, counted each time a trade closed">Deepest fall (10x)</Th>
      <Th t="The same rules over the same months on spot gold's price, at 1x: a second look at the same time">On spot gold</Th>
      <Th t="June 2009 to December 2020 on spot gold, at 1x">2009-2020</Th><Th t="January 2021 to May 2026 on spot gold, at 1x">2021-May 2026</Th>
      <Th t="This same test at 1x with slower fills and costs one and a half times as large">Slow fills + 1.5x costs</Th>
    </tr></thead>
  );
}

// ── the panels ──────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

/** Every row's days added up (the Premium board's group panel, GroupDays.tsx). */
function Together({ recs, lev, what }: { recs: Rec[]; lev: 1 | 10; what: string }) {
  const days = useMemo(() => {
    const by = new Map<string, StripDay>();
    for (const x of recs) {
      for (const d of runOf(x, lev).days) {
        const y = by.get(d.date);
        if (y) { y.pnl += d.pnl; y.trades = (y.trades ?? 0) + d.trades; y.wins = (y.wins ?? 0) + d.wins; } else by.set(d.date, { date: d.date, pnl: d.pnl, trades: d.trades, wins: d.wins });
      }
    }
    return [...by.values()].sort((a, b) => a.date.localeCompare(b.date));
  }, [recs, lev]);
  const n = recs.length, cap = n * CAPITAL;
  return (
    <GlassPanel title="Daily performance" note={what}>
      {!days.length ? <p className="ps-foot">No trade closed, so there is no day to show.</p> : (
        <div>
          <DayBlock days={days} capital={cap} title={`${n === 1 ? "The one on this board" : `All ${lakhs(n)} together`}, at ${lev}x`}
            note={`${days.length} day${days.length === 1 ? "" : "s"} with a closed trade`} />
          <div className="gbb-cal">
            <DayCalendar days={days} capital={cap} basis={`their combined capital (${rupees(cap)}, ${lakhs(n)} account${n === 1 ? "" : "s"} of ₹10,00,000)`} />
          </div>
          <p className="ps-foot">
            {`Each day adds up the net P&L, after all costs, of every trade these ${lakhs(n)} account${n === 1 ? "" : "s"} closed that day at ${lev}x: the days in each row's Daily performance boxes, added together. A day's return is on their combined capital, so it is the average account's return that day.`}
          </p>
        </div>
      )}
    </GlassPanel>
  );
}

/** The newest 40 closed trades of the whole board. */
function Latest({ recs, lev }: { recs: Rec[]; lev: 1 | 10 }) {
  const list = useMemo(() => {
    const all: { x: Rec; i: number; t: number; at: number }[] = [];
    for (const x of recs) x.row.trades.forEach((t, i) => all.push({ x, i, t: t.exitT, at: all.length }));
    return all.sort((a, b) => b.t - a.t || a.at - b.at).slice(0, 40);       // the same moment: in the board's own order
  }, [recs]);
  return (
    <GlassPanel title="Latest closed trades" note={`the newest 40, at ${lev}x`}>
      {!list.length ? <p className="ps-foot">No closed trade.</p> : (
        <div className="ps-scroll">
          <table className="ps-table">
            <thead><tr><th>Strategy</th><th>Side</th><th>Qty (oz)</th><th>Entered (IST)</th><th>Entry</th><th>Exit</th><th>Left (IST)</th><th>Net P&amp;L</th><th>Why</th></tr></thead>
            <tbody>
              {list.map(({ x, i }) => {
                const t = x.row.trades[i], r = runOf(x, lev);
                return (
                  <tr key={`${x.key}-${i}`}>
                    <td className="ps-name">{x.row.id}</td><td>{t.side > 0 ? "Long" : "Short"}</td><td>{ounces(r.notional[i], t.entry).toFixed(2)}</td>
                    <td data-sort={t.entryT}>{istTime(t.entryT)}</td><td>{price(t.entry)}</td><td>{price(t.exit)}</td><td data-sort={t.exitT}>{istTime(t.exitT)}</td>
                    <td className={tone(r.pnl[i])}>{inr(r.pnl[i])}</td><td>{t.reason}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
      <p className="ps-foot">All 2026. &quot;End of the data&quot; means the trade was still open on 18 December and was closed at the last price. View all details lists every trade of a row.</p>
    </GlassPanel>
  );
}

// ── the board ───────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

type Pick = "all" | "up" | "down" | "beat" | "steady";
const FIRST = 40;                       // rows drawn at once; the rest follow without holding the page up
const PICKS: [Pick, string][] = [["all", "All"], ["up", "In profit"], ["down", "In loss"], ["beat", "Beat the original"], ["steady", "Up in 6 or 7 months"]];

export default function GbBoard({ rows, lev, setLev, what, title, rules, order = "rank" }: GbBoardProps) {
  const [pick, setPick] = useState<Pick>("all");
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [full, setFull] = useState(rows.length <= FIRST);
  useEffect(() => { if (!full) startTransition(() => setFull(true)); }, [full]);
  const table = useRef<HTMLTableElement>(null);
  const recs = useMemo(() => recsOf(rows), [rows]);
  // each account's rank among the rows of this board, worked out once
  const boardAt = useMemo(() => {
    const got = new Map<number, RiskBoard>();
    return (l: 1 | 10) => { let b = got.get(l); if (!b) { b = inWords(rankBoard(recs.map((x) => riskInput(x, l)), NOW)); got.set(l, b); } return b; };
  }, [recs]);
  const board = boardAt(lev);
  // each version's own original on this board
  const origOf = useMemo(() => {
    const m = new Map<string, Rec>();
    for (const x of recs) if (x.row.v === "original") { m.set(`${x.row.st}|${x.row.s}`, x); if (!m.has(x.row.s)) m.set(x.row.s, x); }
    return (x: Rec) => (x.row.v === "original" ? undefined : m.get(`${x.row.st}|${x.row.s}`) ?? m.get(x.row.s));
  }, [recs]);
  const versions = recs.filter((x) => x.row.v !== "original").length, word = versions ? "version" : "strategy";
  const words = (n: number) => (word === "version" ? `version${n === 1 ? "" : "s"}` : n === 1 ? "strategy" : "strategies");

  const fits = useMemo<Record<Pick, (x: Rec) => boolean>>(() => ({
    all: () => true,
    up: (x) => runOf(x, lev).end > CAPITAL,
    down: (x) => runOf(x, lev).end < CAPITAL,
    beat: (x) => { const o = origOf(x); return !!o && runOf(x, lev).pct > runOf(o, lev).pct; },
    steady: (x) => monthsUp(runOf(x, lev)) >= 6,
  }), [lev, origOf]);
  const counts = useMemo(() => Object.fromEntries(PICKS.map(([k]) => [k, recs.filter(fits[k]).length])) as Record<Pick, number>, [recs, fits]);
  const canBeat = useMemo(() => recs.some((x) => origOf(x)), [recs, origOf]);
  const on: Pick = pick === "beat" && !canBeat ? "all" : pick;
  const shown = useMemo(() => {
    const some = on === "all" ? recs : recs.filter(fits[on]);
    return order === "rank" ? sortByRisk(some, board, (x) => x.key) : some;
  }, [recs, fits, on, order, board]);
  const ids = useMemo(() => (on === "all" ? undefined : shown.map((x) => x.key)), [on, shown]);

  const tot = useMemo(() => {
    let pnl = 0, closed = 0, wins = 0;
    let best: Rec | null = null;
    for (const x of recs) {
      const r = runOf(x, lev);
      pnl += r.end - CAPITAL; closed += r.pnl.length; wins += r.wins;
      if (r.pnl.length && (!best || r.pct > runOf(best, lev).pct)) best = x;
    }
    return { pnl, closed, wins, best: best as Rec | null };
  }, [recs, lev]);

  const byKey = useMemo(() => new Map(recs.map((x) => [x.key, x])), [recs]);
  const opened = openKey ? byKey.get(openKey) ?? null : null;
  const open = useCallback((key: string) => setOpenKey(key), []);
  const close = useCallback(() => setOpenKey(null), []);
  const riskAt = (l: 1 | 10) => { const b = boardAt(l), r = opened ? b.rows[opened.key] : undefined; return r ? { row: r, n: b.n } : undefined; };

  /** The rows as the table shows them now: its filters, its order, every column. */
  const download = () => {
    const trs = Array.from(table.current?.tBodies[0]?.rows ?? []).filter((tr) => !tr.hasAttribute("data-lbf-hide"));
    const list = full ? trs.map((tr) => byKey.get(tr.dataset.gbKey ?? "")).filter((x): x is Rec => !!x) : shown;
    const at = `at ${lev}x`;
    saveCsv(`gold_backtest_${lev}x_${list.length}_rows.csv`, ["Rank", "Tier", "Score (of 100)", "Strategy", "Name", "What it changes", "Market", "First trade", "Last trade closed",
      "Still open on 18 Dec, left out", "Trades", `Win days ${at}`, `Loss days ${at}`, `Win days (% of days with a trade) ${at}`, `Win rate (% of trades) ${at}`, `P&L (Rs) ${at}`, "Capital (Rs)",
      "Total return 1x (%)", "Leverage 10x return (%)", "Trading days 1x", "Trading days 10x", "Avg daily return 1x (%)", "Avg daily return 10x (%)", "Avg daily profit 1x (Rs)", "Avg daily profit 10x (Rs)",
      `Months up of 7 ${at}`, ...TEST_MONTHS.map((m) => `${m} (% of that month's opening money) ${at}`), "Deepest fall 1x (%)", "Deepest fall 10x (%)", "Wiped out at 10x on",
      "Same months on spot gold 1x (%)", "Trades there", "2009-2020 spot gold 1x (%)", "Trades 2009-2020", "2021-May 2026 spot gold 1x (%)", "Trades 2021-May 2026",
      "Slow fills + 1.5x costs 1x (%)", `Daily P&L (Rs) ${at}`],
      list.map((x) => {
        const { row, r1, r10 } = x, r = runOf(x, lev), n = r.pnl.length, c = dayCounts(r.days), q = board.rows[x.key];
        const some = <T,>(v: T) => (n ? v : null);
        return [q?.rank, q?.tier, fix(q?.score, 1), row.id, row.name, row.v === "original" ? "the original" : row.w, "Delta XAUTUSD", x.first, x.last,
          row.o ?? 0, n, c.up, c.down, fix(c.winPct, 1), fix(winPct(r), 1), some(fix(r.end - CAPITAL)), CAPITAL,
          some(fix(r1.pct, 3)), some(fix(r10.pct, 3)), daysOf(r1), daysOf(r10), fix(aDay(r1.pct, r1), 4), fix(aDay(r10.pct, r10), 4), fix(aDay(r1.end - CAPITAL, r1)), fix(aDay(r10.end - CAPITAL, r10)),
          some(monthsUp(r)), ...TEST_MONTHS.map((ym) => fix(r.months.find((m) => m.ym === ym)?.pct, 3)), some(fix(r1.fall, 3)), some(fix(r10.fall, 3)), r10.goneOn,
          fix(row.q, 3), row.qn, fix(row.a, 3), row.an, fix(row.b, 3), row.bn, fix(row.z, 3),
          r.days.map((d) => `${d.date}: ${Math.round(d.pnl)}`).join("; ")];
      }));
  };

  if (!rows.length) return <p className="ps-foot">There is nothing to show here.</p>;
  const n = recs.length, bestRun = tot.best ? runOf(tot.best, lev) : null;
  return (
    <div className="sg-seg gbb">
      <div>
        <div className="ps-chips gbb-lev" role="group" aria-label="Account">
          <span className="sg-chiplabel">Account</span>
          {([1, 10] as const).map((x) => (
            <button key={x} type="button" className={`ps-chip${lev === x ? " on" : ""}`} aria-pressed={lev === x} onClick={() => setLev(x)}>{`${x}x account`}</button>
          ))}
        </div>
        <p className="sg-note">The 10x account takes the same trades with positions ten times as large, sized on the money in the account at that moment. Its losses and costs are ten times as large too.</p>
      </div>

      <div className="pd-tiles">
        <div className="pd-tile"><span className="ps-stat-label">{versions ? "Versions" : "Strategies"}</span><span className="pd-tile-val">{lakhs(n)}</span>
          <span className="pd-tile-sub">{versions ? (n - versions ? `${n - versions} original${n - versions === 1 ? "" : "s"} and ${lakhs(versions)} version${versions === 1 ? "" : "s"}` : "no original among them") : "the originals"}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">{`P&L after costs, ${lev}x`}</span><span className={`pd-tile-val ${tone(tot.pnl)}`}>{inr(tot.pnl)}</span>
          <span className="pd-tile-sub">{`all ${lakhs(n)} added up · ${pct((100 * tot.pnl) / (n * CAPITAL))} each on average`}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">Trades closed</span><span className="pd-tile-val">{lakhs(tot.closed)}</span>
          <span className="pd-tile-sub">{tot.closed ? `${((100 * tot.wins) / tot.closed).toFixed(1)}% won` : "no closed trade"}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">{`In profit, ${lev}x`}</span><span className="pd-tile-val">{lakhs(counts.up)}</span>
          <span className="pd-tile-sub">{`of ${lakhs(n)} (${((100 * counts.up) / n).toFixed(0)}%)`}</span></div>
        {tot.best && bestRun && (
          <div className="pd-tile"><span className="ps-stat-label">{`Best one, ${lev}x`}</span><span className={`pd-tile-val ${tone(bestRun.pct)}`}>{pct(bestRun.pct)}</span>
            <span className="pd-tile-sub">{`${tot.best.row.id} · ${inr(bestRun.end - CAPITAL)}`}</span></div>
        )}
      </div>

      <Together recs={recs} lev={lev} what={what} />

      <GlassPanel title={title ?? "Strategies"} note={order === "rank" ? "ranked" : undefined}>
        <div className="ps-chips">
          {PICKS.filter(([k]) => k !== "beat" || canBeat).map(([k, label]) => (
            <button key={k} type="button" className={`ps-chip${on === k ? " on" : ""}`} aria-pressed={on === k} onClick={() => setPick(k)}>{`${label} · ${lakhs(counts[k])}`}</button>
          ))}
          <button type="button" className="ps-chip gbb-csv" title="Every column of the rows shown below, in their order" onClick={download}>Download CSV</button>
        </div>
        <RiskRankNote board={board} loaded={n} total={n} failed={0} scope={n === 1 ? "on its own" : `against the other ${words(2)} on this board, at ${lev}x`} ids={ids}
          foot={(
            <p className="ps-foot">
              {"These are backtests of 1 June to 18 December 2026, not live records. The daily series has one value for each day gold could trade in those months: 145 weekdays, or all 201 days for the SF strategies, which trade weekends too. "
                + "It is zero on a day without a closed trade, and a trade counts on the Indian day it closed. The rank reads the account chosen above, 1x or 10x. "
                + "The rows were picked and ranked by looking back at the past, so a high rank is no proof. The luck check counts only the rows on this board, while many more versions were tried, so it is too kind."}
            </p>
          )} />
        {!shown.length ? <p className="ps-foot">No row fits this filter.</p> : (<>
          <ScrollBox className="ps-scroll">
            <table className="ps-table sg-table" ref={table}>
              <Head lev={lev} />
              <tbody>{(full ? shown : shown.slice(0, FIRST)).map((x) => <BoardRow key={x.key} x={x} lev={lev} board={board} onOpen={open} />)}</tbody>
            </table>
          </ScrollBox>
          <p className="ps-foot"><DayLegend /></p>
          <p className="ps-foot">
            {`Backtests on Delta Exchange's own gold price (XAUTUSD), 1 June to 18 December 2026. Each row is its own account of ₹10,00,000 with every result reinvested, after all costs: Delta's fees with GST, the spread, slippage and funding. A trade counts on the Indian day it closed. The day columns, the curve, the win columns, P&L and Months up show the ${lev}x account; each day's return is a share of the ₹10,00,000 it started with.`}
          </p>
          <p className="ps-foot">
            {"Total return is always the 1x account and Leverage 10x return always the 10x account, whichever is chosen above. The 10x columns are a real 10x account worked out trade by trade, not ten times the 1x figure. "
              + "On spot gold, 2009-2020, 2021-May 2026 and Slow fills are at 1x. None of this is proven: good results here can be luck."}
          </p>
        </>)}
      </GlassPanel>

      <Latest recs={recs} lev={lev} />

      {opened && <GbDetails key={opened.key} row={opened.row} lev={lev} rules={rules} riskAt={riskAt} onClose={close} />}

      {/* the sg-* rules this board uses, copied from premium-strategies/Segments.tsx, which is not on this page; and .dbd-open from DayByDay.tsx */}
      <style jsx global>{`
        .sg-seg { display: flex; flex-direction: column; gap: 16px; }
        .sg-seg > * { min-width: 0; }
        .sg-note { margin: 0; font-size: 13px; line-height: 1.6; color: var(--text-muted); }
        .sg-pill { display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 800; white-space: nowrap; }
        .sg-pill.idle { background: var(--panel); color: var(--text-muted); border: 1px solid var(--panel-border); }
        .sg-chiplabel { font-size: 11px; font-weight: 800; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-faint); margin-right: 2px; }
        .sg-table td { vertical-align: top; }
        .sg-table th:nth-child(2), .sg-table th:nth-child(3), .sg-table th:nth-child(4) { text-align: left; }
        .sg-status { text-align: left !important; white-space: normal !important; min-width: 240px; max-width: 420px; }
        .sg-why { margin-top: 4px; font-size: 11.5px; line-height: 1.45; color: var(--text-muted); }
        .sg-facts { display: flex; flex-wrap: wrap; gap: 4px 16px; margin-top: 6px; font-size: 12px; line-height: 1.45; color: var(--text-muted);
                    font-variant-numeric: tabular-nums; }
        .sg-facts b { color: var(--text); font-weight: 800; }
        .pd-row.sg-still, .pd-name.sg-still { cursor: auto; }
        .pd-name.sg-still { display: inline-block; }
        .pd-name.sg-still:hover { color: var(--text); }
        .dbd-open { margin-top: 5px; padding: 3px 10px !important; font-size: 11px !important; }
        .gbb .sg-table td:nth-child(2) { text-align: left; white-space: normal; min-width: 260px; }
        .gbb-lev { align-items: center; margin-bottom: 8px; }
        .gbb-cal { margin-top: 16px; }
        .gbb-csv { margin-left: auto; }
        @media (max-width: 640px) {
          .sg-status { min-width: 200px; }
          .gbb-csv { margin-left: 0; }
        }
      `}</style>
    </div>
  );
}
