"use client";

// Backtested Results (27 Dec 2026, the owner: "at the top next to the strategies add one button, name it backtested results; when I click on that the
// same leaderboard should be shown with all the features"): the Options & F&O board of Segments.tsx on the last two years' backtest instead of the
// paper trades - the study filter, tiles, daily performance, risk-adjusted rank, the table with every column, day boxes, calendars, curves, tick boxes,
// filters and View all details. A row that has only a few paper trades can be looked up here. The files are static (btData.ts); nothing is live.
import { memo, startTransition, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { BACKTEST, setRowDays, type RowPick } from "../../components/leaderboard/lbRegistry";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import DayByDay, { type DbdTarget } from "./DayByDay";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "./EquitySpark";
import { RiskRankNote, RiskRankTd, RiskRankTh, sortByRisk } from "./RiskRank";
import { loadBacktest, loadBtTrades, type BtFile, type BtRow } from "./btData";
import { REASON_LABEL } from "./dailyPnl";
import { DayBlock, DayCalendar, DayLegend, DayStrip, WinLossBar, dayCounts, type StripDay } from "./dailyStrip";
import { MONTHS, inr, istTime, pct, price, rupees, tone } from "./format";
import { rankBoard, type RiskBoard } from "./rankEngine";
import { useRowSeen } from "./rowSeen";

const NOW = Date.parse("2026-12-18T06:00:00Z");        // the morning after the test's last day
const FIRST = 40;                                       // rows drawn at once; the rest follow without holding the page up
const IN = new Intl.NumberFormat("en-IN");
const long = (iso: string) => (iso ? `${+iso.slice(8, 10)} ${MONTHS[+iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}` : "");
const INDEX = new Set(["NIFTY", "BANKNIFTY", "NIFTY_D"]);
/** The ten strategies that read open interest, which is on record only since 5 October 2026. */
const OI_FROM = "2026-10-05";
/** Picked because they did best on these same two years: their results here say nothing about the next ones. */
const CHOSEN = new Set(["nifty_top_grade", "nifty_top10"]);
/** Two studies the live board has no name for yet. */
const NAMES: Record<string, string> = { yt592_videos: "592 NIFTY videos", yt200_videos: "NIFTY option buying, new videos" };
const OI = new Set(["NJO-01", "DHT-02", "KSA-01", "E2C-03", "NMN-03", "SKA-01", "ARV-01", "E2C-07", "NMN-04", "NM2-01"]);

/** How a row was priced, and what to know before trusting it. */
function about(r: BtRow): string {
  if (!r.trades) return "Its rules found no trade in these two years.";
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
    default: return "Real Nifty option prices, 1% of the account at risk in a trade.";
  }
}

type Rec = BtRow & { sessions: string[] };

/** The engine's words are a paper desk's; a backtest's say the same of its record (the figures are untouched). */
function inWords(b: RiskBoard): RiskBoard {
  for (const r of Object.values(b.rows)) {
    r.why = r.why.replace("forward-testing duration", "length of the test").replace("out-of-sample validation", "last third of the test in profit");
    r.checks = r.checks.map((c) => (c.key === "sessions" ? { ...c, label: "Length of the test" }
      : c.key === "oos" ? { ...c, label: "Last third of the test", need: "net positive" } : c));
    r.validation = r.validation.map((v) => (v.label === "Fees and slippage" ? { ...v, note: "Angel One's charges, taxes and the bid-ask gap are in every trade" }
      : v.label === "Market data" ? { ...v, note: "real one-minute option prices of those days; nothing here is live" } : v));
  }
  return b;
}

function rank(recs: Rec[]): RiskBoard {
  return inWords(rankBoard(recs.map((r) => {
    const byDay = r.days.reduce((s, d) => s + d.pnl, 0);
    return { id: r.key, capital: r.capital, net: r.pnl, realised: r.pnl, unrealised: 0, closed: r.trades, wins: r.wins, pf: r.lost > 0 ? r.won / r.lost : r.won > 0 ? Infinity : null,
      days: r.days, sessions: r.sessions, overLimit: r.over, reconciled: Math.abs(byDay - r.pnl) <= 1, equityOk: Math.abs(r.won - r.lost - r.pnl) <= 1, feedStale: false };
  }), NOW));
}

const Row = memo(function Row({ r, board, study, onOpen }: { r: Rec; board: RiskBoard; study: string; onOpen: (key: string) => void }) {
  const cell = useRef<HTMLTableCellElement>(null);
  const [ref, seen] = useRowSeen<HTMLSpanElement>();
  useLayoutEffect(() => { setRowDays(cell.current, { days: r.days, capital: r.capital }); }, [r]);
  const pick = useMemo<RowPick>(() => ({ board: "premium-backtest|in_options", id: r.key, code: r.id, name: r.name, market: r.market, capital: r.capital, words: BACKTEST,
    days: r.days, net: r.pnl, trades: r.trades, load: () => loadBtTrades(r) }), [r]);
  const c = dayCounts(r.days), k = r.sessions.length, ret = (100 * r.pnl) / r.capital, win = r.trades ? `${((100 * r.wins) / r.trades).toFixed(1)}%` : "—";
  const days = (more: boolean) => (<>
    {more ? (
      <td ref={cell} className="dst-td" data-lb-days="ready" data-lb-id={r.key} data-lb-name={`${r.id} ${r.name}`} data-lb-cap={String(r.capital)} data-lb-mkt={r.market}>
        <RowPickMark pick={pick} />
        <span ref={ref}>{!seen ? <span className="dst-count">…</span> : r.days.length ? <DayStrip days={r.days} max={12} capital={r.capital} /> : <span className="dst-count">no trade</span>}</span>
      </td>
    ) : <td className="dst-td">{seen && r.days.length ? <DayStrip days={r.days} max={12} capital={r.capital} /> : <span className="dst-count">{r.days.length ? "…" : "no trade"}</span>}</td>}
    {more && <MonthEquityTds id={r.key} label={`${r.id} ${r.name}`} days={r.days} capital={r.capital} money={inr} />}
    <td className="dst-num ps-pos">{c.n ? c.up : "—"}</td>
    <td className="dst-num ps-neg">{c.n ? c.down : "—"}</td>
    <td>{c.n ? <WinLossBar days={r.days} /> : "—"}</td>
  </>);
  return (
    <tr className="pd-row sg-still" data-bt-key={r.key}>
      <RiskRankTd board={board} id={r.key} />
      <td>
        <span className="pd-name sg-still"><span className="pd-id">{r.id}</span> {r.name}</span>
        <div className="pd-sub">{[r.channel, study].filter(Boolean).join(" · ")}</div>
        <button type="button" className="ps-chip dbd-open" title="Its backtest day by day: P&L, curve, win rates, drawdown and every trade"
          onClick={(e) => { e.stopPropagation(); onOpen(r.key); }}>
          View all details
        </button>
      </td>
      <td className="pd-mkts">{r.market}</td>
      <td className="sg-status">
        <span className="sg-pill idle">Backtest</span>
        <div className="sg-why">{about(r)}{r.first ? ` First trade ${long(r.first)}, last ${long(r.last)}.` : ""}{r.skipWhy === "account empty" ? <b className="ps-neg">{` Its money ran out: ${IN.format(r.skipped)} later signals not taken.`}</b> : null}</div>
        <div className="sg-facts">
          <span title="Market days in its test, whether or not it traded (the Trading days column)">Trading days <b>{k}</b></span>
          <span title="Winning trades as a share of its trades (the Win rate column)">Win rate <b>{win}</b></span>
        </div>
      </td>
      <td>{IN.format(r.trades)}{r.skipped ? <div className="pd-sub">{`${IN.format(r.skipped)} not taken`}</div> : null}</td>
      {days(true)}
      <td>{win}</td>
      <td className={tone(r.pnl)}>{r.trades ? inr(r.pnl) : "—"}</td>
      <td>{rupees(r.capital)}</td>
      <td className={tone(ret)}>{r.trades ? pct(ret, 3) : "—"}</td>
      <td>{k}</td>
      <td className={tone(ret)}>{r.trades ? pct(ret / k, 3) : "—"}</td>
      <td className={tone(r.pnl)}>{r.trades ? inr(r.pnl / k) : "—"}</td>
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

type Pick = "all" | "up" | "down" | "none";

export default function BacktestBoard({ study, setStudy, locked, order, label: given }: {
  study: string; setStudy: (s: string) => void; locked?: boolean;
  order: string[];                       // the study chips' order, as on the live board
  label: (s: string) => string;          // a study's name, as on the live board
}) {
  const label = (s: string) => NAMES[s] ?? given(s);
  const [file, setFile] = useState<BtFile | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [pick, setPick] = useState<Pick>("all");
  const [openKey, setOpenKey] = useState<string | null>(null);
  const [full, setFull] = useState(false);
  const table = useRef<HTMLTableElement>(null);
  useEffect(() => {
    let live = true;
    loadBacktest().then((f) => { if (live) setFile(f); }).catch((e) => { if (live) setErr(e instanceof Error ? e.message : "Could not read the backtest files."); });
    return () => { live = false; };
  }, []);
  useEffect(() => { if (file && !full) startTransition(() => setFull(true)); }, [file, full]);
  const recs = useMemo<Rec[]>(() => {
    if (!file) return [];
    const late = file.days.filter((d) => d >= OI_FROM);
    return file.rows.map((r) => ({ ...r, sessions: OI.has(r.id) ? late : file.days }));
  }, [file]);
  const board = useMemo(() => rank(recs), [recs]);
  const studies = useMemo(() => { const n: Record<string, number> = {}; recs.forEach((r) => { n[r.source] = (n[r.source] ?? 0) + 1; }); return n; }, [recs]);
  const mine = useMemo(() => (study === "all" ? recs : recs.filter((r) => r.source === study)), [recs, study]);
  const n = useMemo<Record<Pick, number>>(() => ({ all: mine.length, up: mine.filter((r) => r.pnl > 0).length, down: mine.filter((r) => r.pnl < 0).length,
    none: mine.filter((r) => !r.trades).length }), [mine]);
  const shown = useMemo(() => sortByRisk(mine.filter((r) => pick === "all" || (pick === "up" ? r.pnl > 0 : pick === "down" ? r.pnl < 0 : !r.trades)), board, (r) => r.key), [mine, pick, board]);
  const ids = useMemo(() => (study === "all" && pick === "all" ? undefined : shown.map((r) => r.key)), [study, pick, shown]);
  const all = useMemo(() => {
    const by = new Map<string, StripDay>();
    let cap = 0, pnl = 0, trades = 0, wins = 0;
    for (const r of mine) {
      cap += r.capital; pnl += r.pnl; trades += r.trades; wins += r.wins;
      for (const d of r.days) {
        const x = by.get(d.date);
        if (x) { x.pnl += d.pnl; x.trades = (x.trades ?? 0) + (d.trades ?? 0); x.wins = (x.wins ?? 0) + (d.wins ?? 0); } else by.set(d.date, { ...d });
      }
    }
    const chosen = mine.filter((r) => CHOSEN.has(r.source));
    return { cap, pnl, trades, wins, days: [...by.values()].sort((a, b) => a.date.localeCompare(b.date)), chosen: chosen.length,
      rest: pnl - chosen.reduce((s, r) => s + r.pnl, 0) };
  }, [mine]);
  const byKey = useMemo(() => new Map(recs.map((r) => [r.key, r])), [recs]);
  const open = useCallback((key: string) => setOpenKey(key), []);
  const close = useCallback(() => setOpenKey(null), []);
  const target = useMemo<DbdTarget | null>(() => {
    const r = openKey ? byKey.get(openKey) : null;
    if (!r) return null;
    const q = board.rows[r.key];
    return { id: r.id, name: r.name, capital: r.capital, mkt: r.mkt, market: r.market, channel: r.channel, stamp: "backtest", risk: q ? { row: q, n: board.n } : undefined,
      own: { load: () => loadBtTrades(r), trade: "backtest trade", until: r.sessions[r.sessions.length - 1], basis: "the money the account starts with", source: "Backtest from saved one-minute option prices; nothing here is live.",
        note: `Backtest, ${long(r.sessions[0])} to ${long(r.sessions[r.sessions.length - 1])}. ${about(r)} Returns are the net P&L, after all charges, of all ${IN.format(r.trades)} trades, on ${rupees(r.capital)}. Good results in the past are no proof for the future.` } };
  }, [openKey, byKey, board]);
  const recent = useMemo(() => (file?.recent ?? []).filter((t) => study === "all" || byKey.get(`${t.id}|${t.mkt}`)?.source === study), [file, study, byKey]);

  if (err) return <GlassPanel title="Backtested Results"><p className="ps-foot ps-neg">{err}</p></GlassPanel>;
  if (!file) return <GlassPanel title="Backtested Results"><p className="ps-foot">Loading the backtested results…</p></GlassPanel>;
  const from = long(file.days[0]), to = long(file.days[file.days.length - 1]);
  const keys = ["all", ...order.filter((s) => studies[s]), ...Object.keys(studies).filter((s) => !order.includes(s)).sort()];

  /** The rows as the table shows them now: its filters and its order. */
  const download = () => {
    const trs = Array.from(table.current?.tBodies[0]?.rows ?? []).filter((tr) => !tr.hasAttribute("data-lbf-hide"));
    const list = full ? trs.map((tr) => byKey.get(tr.dataset.btKey ?? "")).filter((r): r is Rec => !!r) : shown;
    const months = [...new Set(file.days.map((d) => d.slice(0, 7)))];
    saveCsv(`backtested_results_${list.length}_strategies.csv`, [["Rank", "Tier", "Score (of 100)", "Strategy", "Name", "Channel", "Study", "Market", "First trade", "Last trade", "Trades", "Win days",
      "Loss days", "Win days (% of days with a trade)", "Win rate (% of trades)", "P&L (Rs)", "Capital (Rs)", "Total return (%)", "Trading days", "Avg daily return (%)", "Avg daily profit (Rs)",
      "Profit factor", "Deepest fall (%)", ...months.map((m) => `${m} (Rs)`), "How it was priced"],
      ...list.map((r) => {
        const q = board.rows[r.key], c = dayCounts(r.days), k = r.sessions.length, by: Record<string, number> = {};
        r.days.forEach((d) => { by[d.date.slice(0, 7)] = (by[d.date.slice(0, 7)] ?? 0) + d.pnl; });
        return [q?.rank ?? null, q?.tier ?? "", q?.score == null ? null : fix(q.score, 1), r.id, r.name, r.channel, label(r.source), r.market, r.first, r.last, r.trades, c.up, c.down,
          c.winPct == null ? null : fix(c.winPct, 1), r.trades ? fix((100 * r.wins) / r.trades, 1) : null, r.pnl, r.capital, fix((100 * r.pnl) / r.capital, 3), k, fix((100 * r.pnl) / r.capital / k, 4), fix(r.pnl / k),
          r.lost ? fix(r.won / r.lost) : null, q?.maxDd == null ? null : fix(q.maxDd), ...months.map((m) => by[m] ?? 0), about(r)];
      })]);
  };
  const heads = (more: boolean) => (<>
    <th title="One box per day this strategy closed a trade: the number is the day of the month, boxes read oldest to latest under each month, the latest day is outlined; the latest 12 show, +N more days shows the rest; green in profit, red in loss, grey flat">Daily performance</th>
    {more && <><th title={MONTH_HEAD_TITLE}>Monthly performance</th><th title={EQ_HEAD_TITLE}>Equity curve</th></>}
    <th title="Days in profit, of the days with a trade">Win days</th><th title="Days in loss, of the days with a trade">Loss days</th><th title="Days in profit as a share of the days with a trade; the bar shows profit, flat and loss days">Win/Loss %</th>
  </>);

  return (
    <div className="sg-seg">
      <div className="ps-banner" role="note">
        <span className="ps-pill ps-pill-warn">Backtest</span>
        <span>
          <b>{`Past results, ${from} to ${to}, on real option prices, after all charges.`}</b>{" These are not the paper trades. None of these strategies is proven, and a high rank here can be luck: the best of "}
          {`${IN.format(recs.length)} will always look good. The Status column says how each one was priced.`}
        </span>
      </div>

      {!locked && (
        <div className="ps-chips sg-studies" role="group" aria-label="Study">
          <span className="sg-chiplabel">Study</span>
          {keys.map((k) => (
            <button key={k} className={`ps-chip${study === k ? " on" : ""}`} aria-pressed={study === k} onClick={() => setStudy(k)}>
              {k === "all" ? `All studies · ${recs.length}` : `${label(k)} · ${studies[k] ?? 0}`}
            </button>
          ))}
        </div>
      )}

      <div className="pd-tiles">
        <div className="pd-tile"><span className="ps-stat-label">Strategies</span><span className="pd-tile-val">{IN.format(mine.length)}</span><span className="pd-tile-sub">{`${IN.format(n.up)} in profit, ${IN.format(n.down)} in loss`}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">P&amp;L, after costs</span><span className={`pd-tile-val ${tone(all.pnl)}`}>{inr(all.pnl)}</span><span className="pd-tile-sub">{all.chosen && all.chosen < mine.length ? `without the ${all.chosen} picked on these same days: ${inr(all.rest)}` : all.cap ? `${pct((100 * all.pnl) / all.cap)} of all their money` : ""}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">Trades</span><span className="pd-tile-val">{IN.format(all.trades)}</span><span className="pd-tile-sub">{all.trades ? `${((100 * all.wins) / all.trades).toFixed(1)}% won` : "none"}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">Market days tested</span><span className="pd-tile-val">{file.days.length}</span><span className="pd-tile-sub">{`${from} to ${to}`}</span></div>
      </div>

      {all.days.length > 0 && (
        <GlassPanel title="Daily performance" note={study === "all" ? "every strategy of Options & F&O together, backtest" : `${label(study)} together, backtest`}>
          <DayBlock days={all.days.slice(-60)} capital={all.cap} title={`All ${IN.format(mine.length)} together, the last ${Math.min(60, all.days.length)} days`} note="backtest" />
          <div className="bt-cal"><DayCalendar days={all.days} months={3} capital={all.cap} basis={`their combined money (${rupees(all.cap)})`} rest="each row's own calendar shows every month" /></div>
          <p className="ps-foot">Each day adds up the net P&amp;L of every trade these strategies took that day. Each row below has its own full calendar and curve.</p>
        </GlassPanel>
      )}

      <GlassPanel title={locked ? `Backtested Results · ${label(study)}` : "Backtested Results"} note="ranked">
        <div className="ps-chips">
          {([["all", "All"], ["up", "In profit"], ["down", "In loss"], ["none", "No trade"]] as const).filter(([k]) => k !== "none" || n.none > 0).map(([k, t]) => (
            <button key={k} className={`ps-chip${pick === k ? " on" : ""}`} aria-pressed={pick === k} onClick={() => setPick(k)}>{`${t} · ${IN.format(n[k])}`}</button>
          ))}
          <button type="button" className="ps-chip bt-csv" title="Every column of the rows shown below, in their order, with each month" onClick={download}>Download CSV</button>
        </div>
        <RiskRankNote board={board} loaded={recs.length} total={recs.length} failed={0} scope="against the other backtests of Options & F&O" ids={ids}
          foot={<p className="ps-foot">The daily series has one value for each market day of the test, zero on a day without a trade. A trade counts on the day it was opened. The luck check counts only the strategies on this board; many more were tried before these were chosen, so it is too kind.</p>} />
        {!shown.length ? <p className="ps-foot">No strategy fits this filter.</p> : (<>
          <ScrollBox className="ps-scroll">
            <table className="ps-table sg-table" ref={table}>
              <thead><tr><RiskRankTh /><th>Strategy</th><th>Market</th><th>Status</th><th>Trades</th>{heads(true)}<th>Win rate</th><th>P&amp;L</th><th title="The money each account starts with">Capital</th>
                <th title="Net P&L after all costs, as a share of the capital">Total return</th><th title="Market days in the test, whether or not it traded">Trading days</th>
                <th title="Total return divided by the trading days (arithmetic, not compounded)">Avg daily return</th><th title="Net P&L divided by the trading days">Avg daily profit</th>{heads(false)}</tr></thead>
              <tbody>{(full ? shown : shown.slice(0, FIRST)).map((r) => <Row key={r.key} r={r} board={board} study={label(r.source)} onOpen={open} />)}</tbody>
            </table>
          </ScrollBox>
          <p className="ps-foot"><DayLegend /></p>
          <p className="ps-foot">
            {"Each account starts with the same money as its paper account and sizes trades by the paper desk's own rules; a strategy that names its own lots keeps them. The Top 10 strategies are shown at 1 lot a trade here. "
              + "Prices are saved one-minute option prices with a measured bid-ask gap; today's charges are used for all the option strategies. If an account's money runs out, it stops."}
          </p>
        </>)}
      </GlassPanel>

      {target && <DayByDay target={target} onClose={close} />}

      <GlassPanel title="Latest closed trades" note="the test's newest 40">
        {recent.length ? (
          <div className="ps-scroll"><table className="ps-table">
            <thead><tr><th>Strategy</th><th>Instrument</th><th>Side</th><th>Qty</th><th>Entered (IST)</th><th>Entry</th><th>Exit</th><th>Left (IST)</th><th>Why</th><th>Net P&amp;L</th></tr></thead>
            <tbody>{recent.map((t, i) => (
              <tr key={i}><td className="ps-name">{t.id}</td><td>{t.sym}</td><td>{t.side > 0 ? "Long" : "Short"}</td><td>{t.qty}</td><td>{istTime(t.entryT)}</td><td>{price(t.entry)}</td><td>{price(t.exit)}</td>
                <td>{istTime(t.exitT)}</td><td>{REASON_LABEL[t.why] ?? t.why}</td><td className={tone(t.pnl)}>{inr(t.pnl)}</td></tr>
            ))}</tbody>
          </table></div>
        ) : <p className="ps-foot">None of the test&apos;s newest 40 trades is from this study.</p>}
      </GlassPanel>
      <style jsx global>{`
        .bt-cal { margin-top: 16px; }
        .bt-csv { margin-left: auto; }
        @media (max-width: 640px) { .bt-csv { margin-left: 0; } }
      `}</style>
    </div>
  );
}
