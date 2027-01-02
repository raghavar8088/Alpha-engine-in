"use client";

// "Crypto 1Lot 10X" and "Gold 1 Lot 10X" (1 Jan 2027, the owner: the Crypto tab stays as it is; beside it a tab with the same data "like it started with 1 lot per trade",
// 10x leverage). The same strategies, names, state and rank as the Crypto tab, and exactly its trades: none added, none left out. Only the size differs:
// one Delta lot a trade instead of the lots a ₹10,00,000 account's sizing rule gives. premium-paper-service/fast_board/one_lot.py works the figures out
// (the Indian Market's options in rupees: one_lot_india.py, the tab "Indian Market 1 Lot", without leverage)
// in dollars from the desk's own records, every two minutes; here they are shown in rupees at the desk's newest rate. Paper only.
import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { useDrawnRows } from "../../components/leaderboard/lbRows";
import { setRowDays, type RowPick } from "../../components/leaderboard/lbRegistry";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import { GOLD_WINNERS, onStudyBoard } from "./goldWinnersIds";
import { loadLots, loadLotTrades, type LotFile, type LotTab } from "./boardPack";
import type { DbdTrade } from "./dailyPnl";
import { DayBlock, DayCalendar, DayLegend, DayStrip, WinLossBar, dayCounts, type StripDay } from "./dailyStrip";
import DayByDay, { type DbdTarget } from "./DayByDay";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "./EquitySpark";
import { type FactorCol, type Facts } from "./factorMath";
import { FactorTds, FactorThs } from "./factors";
import { dollars, inr, istTime, pct, sign, tone } from "./format";
import type { Account, Summary } from "./PaperDesk";
import type { RiskBoard } from "./rankEngine";
import { RiskRankNote, RiskRankTd, RiskRankTh, sortByRisk, useRiskBoard } from "./RiskRank";
import { useRowSeen } from "./rowSeen";
import { ACTIVE, Pill, STUDY_ORDER, SegStyles, TradeTable, segRows, segSpecs, studyLabel, type BookRow, type SegId, type SegStatus, type SegTrade } from "./Segments";
import { TRADED_TITLE } from "./tradedDays";

/** Rupees: one lot makes a few at a time, so under ₹100 the paise show. */
const rs = (n: number, signed = true): string => {
  const a = Math.abs(n), s = signed ? sign(n) : n < 0 ? "−" : "";
  return a >= 99.995 || a === 0 ? `${s}${inr(a).replace("+", "")}` : `${s}₹${a.toFixed(2)}`;
};
const bare = (n: number) => rs(n, false);
const TAB: Record<LotTab, { of: string; title: string; lot: string; seg: SegId; pick: string }> = {
  crypto: { of: "Crypto", title: "Crypto 1Lot 10X", lot: "0.001 BTC or 0.01 ETH", seg: "crypto", pick: "premium|crypto-1-lot-10x" },
  gold: { of: "Gold", title: "Gold 1 Lot 10X", lot: "0.001 ounce of gold on Delta (XAUT)", seg: "gold", pick: "premium|gold-1-lot-10x" },
  india: { of: "Indian Market", title: "Indian Market 1 Lot", lot: "65 of NIFTY or 30 of Bank Nifty", seg: "in_options", pick: "premium|india-1-lot" },
};
const count = (n: number) => n.toLocaleString("en-IN");

/** One strategy at one lot, in rupees. */
type Lot = { closed: number; wins: number; net: number; gross: number; cost: number; open: number; openNet: number; held: number; used: number; fall: number;
  /** money won and lost, the squares and the five biggest winners added up; absent in a file from before 2 Jan 2027 */
  won?: number; lost?: number; sq?: number; top5?: number;
  all: number; days: StripDay[] };
type Row = { key: string; id: string; acct: Account | undefined; b: BookRow; lot: Lot };

function lotsOf(f: LotFile): Map<string, Lot> {
  const at = Object.fromEntries(f.keys.map((k, i) => [k, i + 1])), out = new Map<string, Lot>(), MONEY = ["net", "gross", "cost", "openNet", "held", "used", "fall", "won", "lost", "top5"];
  for (const r of f.rows) {
    const x: Record<string, number> = {};
    for (const k of f.keys) x[k] = (r[at[k]] as number) * (MONEY.includes(k) || k === "sq" ? f.fx : 1);
    if (x.sq !== undefined) x.sq *= f.fx;                                          // dollars squared: the rate twice
    const flat = r[f.keys.length + 1] as number[], days: StripDay[] = [];
    for (let i = 0; i < flat.length; i += 5) days.push({ date: f.dates[flat[i]], pnl: flat[i + 1] * f.fx, trades: flat[i + 2], wins: flat[i + 3] });
    out.set(r[0] as string, { ...x, all: x.net + x.openNet, days } as Lot);
  }
  return out;
}

const asTrade = (show: string[], r: unknown[]) => Object.fromEntries(show.map((k, i) => [k, r[i]])) as Record<string, never>;

/** A strategy's trades at one lot, for View all details and the combined view. */
async function tradesOf(tab: LotTab, key: string, fx: number): Promise<DbdTrade[]> {
  const f = await loadLotTrades(tab), [on, done] = f.books[key] ?? [[], []], mkt = key.slice(key.indexOf("|") + 1);
  const one = (open: boolean) => (r: unknown[], i: number): DbdTrade => {
    const t = asTrade(f.show, r) as unknown as DbdTrade & { net: number; lots?: number };
    return { ...t, id: `${key}-${open ? "o" : "c"}${i}`, mkt, qty: t.lots ?? 1, open, pnl: t.net * fx };
  };
  return [...on.map(one(true)), ...done.map(one(false))];
}

const ret = (v: number, on: number) => (on > 0 ? (100 * v) / on : null);

const HAS: FactorCol[] = ["dd"];      // Biggest fall is its own column
const LotRow = memo(function LotRow({ tab, r, fx, board, onOpen }: { tab: LotTab; r: Row; fx: number; board: RiskBoard | null; onOpen: (r: Row) => void }) {
  const { key, id, acct, b, lot } = r, { days } = lot, traded = lot.closed + lot.open > 0;
  const cell = useRef<HTMLTableCellElement>(null);
  const [ref, seen] = useRowSeen<HTMLSpanElement>();
  const cap = lot.held || undefined;
  useLayoutEffect(() => { setRowDays(cell.current, { days, capital: cap }); }, [days, cap]);
  const pick = useMemo<RowPick>(() => ({ board: TAB[tab].pick, id: key, code: id, name: acct?.name, market: b.market, capital: cap, days, net: lot.net, trades: lot.closed,
    stamp: `${lot.closed}|${lot.open}`, load: () => tradesOf(tab, key, fx) }), [tab, key, id, acct?.name, b.market, cap, days, lot, fx]);
  const f = useMemo((): Facts => ({ closed: lot.closed, realised: lot.net, net: lot.all, won: lot.won ?? null, lost: lot.lost ?? null, capital: lot.held || null, days, x: lot.sq === undefined ? null : { sq: lot.sq, top: [lot.top5 ?? 0] },
    ddMoney: lot.fall, money: rs }), [lot, days]);
  const c = dayCounts(days), onHeld = ret(lot.all, lot.held), onUsed = ret(lot.all, lot.used);
  const winPct = lot.closed ? `${((100 * lot.wins) / lot.closed).toFixed(1)}%` : "—";
  const avg = days.length ? lot.all / days.length : null, avgPct = avg == null ? null : ret(avg, lot.held);
  const td = (v: number | null, text: string, sub?: string | null, colour = true) => (
    <td className={colour ? tone(v) : ""} data-sort={v ?? ""}>{traded && v != null ? text : "—"}{traded && v != null && sub ? <div className="pd-sub">{sub}</div> : null}</td>
  );
  const inUsd = tab !== "india", usd = (v: number, signed = true) => (inUsd ? dollars(v / fx, signed) : null);
  return (
    <tr className="pd-row sg-still" data-lot-key={key}>
      <RiskRankTd board={board} id={key} />
      <td>
        <span className="pd-name sg-still"><span className="pd-id">{id}</span> {acct?.name ?? ""}</span>
        <div className="pd-sub">{[acct?.channel, acct ? studyLabel(acct.source) : null].filter((x, i, a) => x && a.indexOf(x) === i).join(" · ")}</div>
        <button type="button" className="ps-chip dbd-open" title="Its day-by-day P&L, curve, win rates, drawdown and every trade, at one lot" onClick={() => onOpen(r)}>View all details</button>
      </td>
      <td className="pd-mkts">{b.market}</td>
      <td className="sg-status"><Pill state={b.state} /><div className="sg-why">{b.reason}</div>
        <div className="sg-facts">
          <span title={`${TRADED_TITLE} (the Trading days column)`}>Trading days <b>{days.length}</b></span>
          <span title="Winning trades as a share of its closed trades (the Win rate column)">Win rate <b>{winPct}</b></span>
        </div>
      </td>
      <td>{lot.closed + lot.open}</td>
      {td(lot.all, rs(lot.all), [usd(lot.all), lot.open ? `open ${rs(lot.openNet)}` : null].filter(Boolean).join(" · "))}
      {td(onHeld, pct(onHeld, 1))}
      {td(onUsed, pct(onUsed))}
      <td ref={cell} className="dst-td" data-lb-days="ready" data-sort={days.length} data-lb-id={key} data-lb-name={`${id} ${acct?.name ?? ""}`} data-lb-mkt={b.market} data-lb-cap={cap ? cap.toFixed(2) : undefined}>
        <RowPickMark pick={pick} />
        <span ref={ref}>{!days.length ? <span className="dst-count">no closed trade yet</span> : !seen ? <span className="dst-count">…</span> : <DayStrip days={days} max={12} capital={cap} money={rs} near />}</span>
      </td>
      <MonthEquityTds id={key} label={`${id} ${acct?.name ?? ""}`} days={days} capital={cap} money={rs} near={seen} />
      <td className="dst-num ps-pos">{c.n ? c.up : "—"}</td>
      <td className="dst-num ps-neg">{c.n ? c.down : "—"}</td>
      <td>{c.n ? <WinLossBar days={days} /> : "—"}</td>
      <td>{winPct}</td>
      {td(lot.gross, rs(lot.gross), usd(lot.gross))}
      {td(lot.cost, bare(lot.cost), usd(lot.cost, false), false)}
      {td(lot.held, bare(lot.held), usd(lot.held, false), false)}
      {td(lot.used, bare(lot.used), usd(lot.used, false), false)}
      {td(-lot.fall, rs(-lot.fall), usd(-lot.fall))}
      <td>{days.length}</td>
      {td(avgPct, pct(avgPct, 2))}
      {td(avg, rs(avg ?? 0))}
      <FactorTds f={f} skip={HAS} />
      <td>{lot.open || "—"}</td>
    </tr>
  );
});

const Th = ({ t, children }: { t: string; children: string }) => <th><span title={t}>{children}</span></th>;
const Head = ({ india }: { india: boolean }) => (
  <thead><tr>
    <RiskRankTh /><th>Strategy</th><th>Market</th><th>Status</th><Th t="Closed and open trades: the same ones as on the tab beside this one">Trades</Th>
    <Th t={`What one lot made after all costs, closed and open, in rupees${india ? "" : "; under it in dollars"}`}>{"Net P&L"}</Th>
    <Th t={india ? "Net P&L ÷ the most money its open trades needed at one time, without leverage" : "Net P&L ÷ the most margin it held at one time, at 10x"}>Return %</Th>
    <Th t={india ? "Net P&L ÷ the money of all its trades added up" : "Net P&L ÷ the margins of all its trades added up (the Delta desk's Return % on capital)"}>Total return</Th>
    <Th t="One box per day it closed a trade: the number is the day of the month, boxes read oldest to latest under each month, the latest day is outlined; the latest 12 show, +N more days shows the rest; green in profit, red in loss">Daily performance</Th>
    <Th t={MONTH_HEAD_TITLE}>Monthly performance</Th><Th t={EQ_HEAD_TITLE}>Equity curve</Th>
    <Th t="Days in profit, of the days with a closed trade">Win days</Th><Th t="Days in loss, of the days with a closed trade">Loss days</Th>
    <Th t="Days in profit as a share of the days with a closed trade">{"Win/Loss %"}</Th>
    <Th t="Winning trades as a share of the closed trades">Win rate</Th>
    <Th t="What the prices gave, before the costs">Profit before fees</Th>
    <Th t={india ? "Brokerage of ₹20 an order, exchange charges, STT, stamp duty and GST for one lot, and the spread where the strategy's own record counts it" : "The exchange's fees with 18% GST, and funding or spread where the strategy's own record counts them"}>Fees</Th>
    <Th t={india ? "The most money its open positions needed together at one moment: the full price of a bought option, the margin of a sold one" : "The most margin its open positions needed together at one moment, at 10x"}>{india ? "Most money used" : "Most margin held"}</Th>
    <Th t="The money of each of its trades, added up (capital invested)">{india ? "All trades' money added up" : "All margins added up"}</Th>
    <Th t="The deepest fall of the running total from a high point, counted each time a trade closed">Biggest fall</Th>
    <Th t={TRADED_TITLE}>Trading days</Th><Th t="Return % divided by the trading days (arithmetic, not compounded)">Avg daily return</Th>
    <Th t="Net P&L divided by the trading days">Avg daily profit</Th><FactorThs skip={HAS} /><th>Open</th>
  </tr></thead>
);

const POLL_MS = 60_000;

export default function OneLot({ market, summary, error }: { market: LotTab; summary: Summary | null; error: string | null }) {
  const [file, setFile] = useState<LotFile | null>(null);
  const [bad, setBad] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    const read = () => { if (!document.hidden) loadLots(market).then((f) => { if (live) { setFile((o) => (o?.at === f.at ? o : f)); setBad(null); } }, (e) => { if (live) setBad(e instanceof Error ? e.message : "could not read the one-lot figures"); }); };
    read();
    const t = setInterval(read, POLL_MS);
    document.addEventListener("visibilitychange", read);
    return () => { live = false; clearInterval(t); document.removeEventListener("visibilitychange", read); };
  }, [market]);
  const problem = bad ?? (summary ? null : error);
  if (!file || !summary) return <GlassPanel title={TAB[market].title}><p className={`ps-foot${problem ? " ps-neg" : ""}`}>{problem ? `Nothing to show yet: ${problem}.` : "Loading the one-lot figures…"}</p></GlassPanel>;
  return <LotBoard tab={market} summary={summary} file={file} bad={bad} />;
}

function LotBoard({ tab, summary, file, bad }: { tab: LotTab; summary: Summary; file: LotFile; bad: string | null }) {
  const status = summary.status as SegStatus, { fx } = file, { of: main, lot: oneLot, seg } = TAB[tab], india = tab === "india";
  const [study, setStudy] = useState("all");
  const [filter, setFilter] = useState<"all" | "active" | "idle">("all");
  const [openKey, setOpenKey] = useState<Row | null>(null);
  const close = useCallback(() => setOpenKey(null), []);
  const lots = useMemo(() => lotsOf(file), [file]);
  const books = useMemo(() => segRows(status.books, seg, Object.fromEntries(summary.accounts.map((a) => [a.id, a]))), [seg, status.books, summary.accounts]);
  const specs = useMemo(() => segSpecs(books, status), [books, status]);
  const risk = useRiskBoard(specs, status), board = risk.board;
  const rows = useMemo(() => books.flatMap(({ acct, id, b }): Row[] => { const key = `${id}|${b.mkt}`, lot = lots.get(key); return lot ? [{ key, id, acct, b, lot }] : []; }), [books, lots]);
  const srcOf = useMemo(() => new Map(rows.map((r) => [r.key, r.acct?.source ?? "other"])), [rows]);
  // Gold Winners goes by its list of 30, as on the Gold tab: 8 of them are accounts of the gold futures study too
  const isOf = useCallback((key: string) => study === "all" || (study === GOLD_WINNERS ? onStudyBoard(study, key.split("|")[0], undefined) : srcOf.get(key) === study), [study, srcOf]);
  const studies = useMemo(() => {
    const n: Record<string, number> = {};
    srcOf.forEach((s) => { n[s] = (n[s] ?? 0) + 1; });
    if (n[GOLD_WINNERS]) n[GOLD_WINNERS] = rows.filter((r) => onStudyBoard(GOLD_WINNERS, r.id, undefined)).length;
    return n;
  }, [srcOf, rows]);
  const studyKeys = ["all", ...STUDY_ORDER.filter((s, i) => studies[s] && STUDY_ORDER.indexOf(s) === i), ...Object.keys(studies).filter((s) => !STUDY_ORDER.includes(s)).sort()];
  const here = useMemo(() => rows.filter((r) => isOf(r.key)), [rows, isOf]);
  const live = here.filter((r) => ACTIVE.includes(r.b.state)).length;
  const shown = useMemo(() => sortByRisk(here.filter((r) => filter === "all" || ACTIVE.includes(r.b.state) === (filter === "active")), board, (r) => r.key), [here, filter, board]);
  const draw = useDrawnRows(shown.length, `lot|${study}|${filter}`);
  const keys = useMemo(() => (study === "all" ? undefined : here.map((r) => r.key)), [study, here]);
  const tot = useMemo(() => {
    const t = { closed: 0, wins: 0, net: 0, openNet: 0, all: 0, cost: 0, held: 0, open: 0, up: 0, traded: 0 }, by = new Map<string, StripDay>();
    for (const { lot } of here) {
      t.closed += lot.closed; t.wins += lot.wins; t.net += lot.net; t.openNet += lot.openNet; t.all += lot.all; t.cost += lot.cost; t.held += lot.held; t.open += lot.open;
      if (lot.closed + lot.open) { t.traded += 1; if (lot.all > 0) t.up += 1; }
      for (const d of lot.days) {
        const x = by.get(d.date);
        if (x) { x.pnl += d.pnl; x.trades = (x.trades ?? 0) + (d.trades ?? 0); } else by.set(d.date, { date: d.date, pnl: d.pnl, trades: d.trades });
      }
    }
    return { ...t, days: [...by.values()].sort((a, b) => a.date.localeCompare(b.date)) };
  }, [here]);
  const lists = useMemo(() => {
    const names = new Map(rows.map((r) => [r.key, r.b.market]));
    const of = (list: unknown[][]) => list.map((x) => {
      const t = asTrade(file.show, x) as unknown as SegTrade & { key: string; net: number; lots?: number }, [acct, mkt] = t.key.split("|");
      return { ...t, acct, mkt, market: names.get(t.key) ?? mkt, qty: t.lots ?? 1, pnl: t.net * fx };
    }).filter((t) => isOf(t.key));
    return { open: of(file.open), closed: of(file.closed).slice(0, 40) };
  }, [file, fx, rows, isOf]);
  const missing = books.length - rows.length;
  const target = useMemo<DbdTarget | null>(() => openKey && {
    id: openKey.id, name: openKey.acct?.name ?? "", capital: openKey.lot.held, mkt: openKey.b.mkt, market: openKey.b.market, channel: openKey.acct?.channel,
    risk: board?.rows[openKey.key] ? { row: board.rows[openKey.key], n: board.n } : undefined,
    own: { load: () => tradesOf(tab, openKey.key, fx), money: rs, unit: "lot", basis: india ? "the most money it used at one time at 1 lot" : "the most margin it held at one time at 1 lot and 10x leverage",
      source: `The same paper trades as on the ${main} tab, each priced at one lot, in rupees${india ? "" : ` at ₹${fx} a dollar`}. Max Drawdown here is counted at the end of each day; Biggest fall in the table counts after every trade. The Strategy ranking section is the ${main} tab's: it is worked out on the strategy's full paper account.` },
  }, [tab, main, india, openKey, fx, board]);

  return (
    <div className="sg-seg" data-one-lot="">
      <p className="sg-note">
        <b>The {main} tab&apos;s {india ? "Options & F&O " : ""}paper trades, each at 1 lot{india ? ", without leverage" : " and 10x leverage"}.</b> The same strategies and the same trades; none is added or left out, and the {main} tab is unchanged.
        One lot is {oneLot}.{india ? " Shares are not in it." : ` All rupees are at ₹${fx} a dollar.`}
      </p>
      <details className="rrk-how">
        <summary>How the figures are worked out</summary>
        <ul className="rrk-stages">
          <li><b>Net P&amp;L</b>: each trade&apos;s own result after its own costs, for one lot. Closed and open trades both count, as on the {main} tab.</li>
          {india ? <li><b>Return %</b>: Net P&amp;L ÷ the most money the strategy&apos;s open trades needed at one time.</li>
            : <li><b>Return %</b>: Net P&amp;L ÷ the most margin the strategy held at one time. At 10x, a future&apos;s margin is a tenth of the position.</li>}
          <li><b>Total return</b>: Net P&amp;L ÷ the {india ? "money" : "margins"} of all its trades added up.</li>
          {india ? (<>
            <li><b>Fees</b>: a broker takes ₹20 an order for one lot or a hundred. So a strategy that trades many lots on the {main} tab pays relatively more here,
              and a very small win there can be a small loss at one lot.</li>
            <li><b>Money used</b>: a bought option needs its full price. For a sold option it is the margin the paper desk recorded, often 20 times the premium;
              for a sold option without a hedge a real broker asks for much more, near ₹1.9 lakh a lot, so its real Return % would be far lower.</li>
            <li><b>Combinations</b>: options opened together as one position keep their proportion, so one leg can have 2 lots where another has 1.</li>
            <li><b>Index strategies</b> are counted on the real option their signal bought, as on the {main} tab.</li>
          </>) : <li><b>Options</b>: an exchange gives no leverage on a bought option, so its margin is the full price paid. For a sold option it is the margin the paper desk recorded.
            A strategy with several options at once trades one lot of the whole combination.</li>}
          <li><b>Small accounts</b>: {india ? "a return of 50% on ₹8,000 is ₹4,000" : "a return of 300% on ₹700 of margin is about ₹2,100"}. Compare Biggest fall with {india ? "Most money used" : "Most margin held"}: where the fall is larger, that {india ? "money" : "margin"} alone would not have been enough to keep trading.</li>
          <li><b>-10X accounts</b> take the same trades as their normal versions{india ? ", ten lots at a time" : ""}, so at one lot both can show the same result.</li>
          <li><b>Rank</b> is the strategy&apos;s place on the {main} tab, so a strategy is easy to find on both. Click any column&apos;s heading to sort by it.</li>
          <li>A trade that the strategy closed in parts uses its average result, because one lot cannot be split.</li>
        </ul>
      </details>
      {bad && <p className="ps-foot ps-neg">The last refresh failed: {bad}. These figures are from {istTime(file.at)} IST.</p>}

      <div className="ps-chips sg-studies" role="group" aria-label="Study">
        <span className="sg-chiplabel">Study</span>
        {studyKeys.map((k) => (
          <button key={k} className={`ps-chip${study === k ? " on" : ""}`} aria-pressed={study === k} onClick={() => setStudy(k)}>
            {k === "all" ? `All studies · ${rows.length}` : `${studyLabel(k)} · ${studies[k]}`}
          </button>
        ))}
      </div>

      <div className="pd-tiles">
        <div className="pd-tile"><span className="ps-stat-label">Strategies</span><span className="pd-tile-val">{count(here.length)}</span><span className="pd-tile-sub">{`${count(tot.up)} of the ${count(tot.traded)} that traded are in profit`}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">Net P&amp;L, all at 1 lot</span><span className={`pd-tile-val ${tone(tot.all)}`}>{rs(tot.all)}</span><span className="pd-tile-sub">{`closed ${rs(tot.net)} · open ${rs(tot.openNet)}`}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">{india ? "Return on their money" : "Return on their margin"}</span><span className={`pd-tile-val ${tone(tot.all)}`}>{pct(ret(tot.all, tot.held))}</span><span className="pd-tile-sub">{`on ${bare(tot.held)}, each strategy's most ${india ? "money used" : "margin"} added up`}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">Trades closed</span><span className="pd-tile-val">{count(tot.closed)}</span><span className="pd-tile-sub">{tot.closed ? `${((100 * tot.wins) / tot.closed).toFixed(1)}% won · fees ${bare(tot.cost)}` : "no closed trade yet"}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">Open positions</span><span className="pd-tile-val">{tot.open}</span><span className="pd-tile-sub">1 lot each, at the last price</span></div>
      </div>

      <GlassPanel title="Daily performance" note={study === "all" ? "every strategy together, 1 lot each" : `the ${studyLabel(study).replace(/ strategies$/i, "")} strategies together, 1 lot each`}>
        {!tot.days.length ? <p className="ps-foot">No closed trade yet, so there is no day to show.</p> : (<>
          <DayBlock days={tot.days} capital={tot.held || undefined} money={rs} title={`${here.length === 1 ? "The one strategy" : `All ${count(here.length)} strategies`} together`} note={`${tot.days.length} days with a closed trade`} />
          <div className="lot-cal"><DayCalendar days={tot.days} capital={tot.held || undefined} money={rs} basis={`their ${india ? "money" : "margins"} added up (${bare(tot.held)})`} /></div>
        </>)}
      </GlassPanel>

      <GlassPanel title="Strategies" note={`1 lot · ${india ? "no" : "10x"} leverage · in the rank order of the tab beside this one`}>
        <div className="ps-chips">
          {(["all", "active", "idle"] as const).map((k) => (
            <button key={k} className={`ps-chip${filter === k ? " on" : ""}`} onClick={() => setFilter(k)}>
              {k === "all" ? `All · ${here.length}` : k === "active" ? `Live or in a trade · ${live}` : `Not trading now · ${here.length - live}`}
            </button>
          ))}
        </div>
        <RiskRankNote board={board} loaded={risk.loaded} total={risk.total} failed={risk.failed} scope={`on the ${main} tab's full paper accounts`} ids={keys} />
        {missing > 0 && <p className="ps-foot">{`${missing} new strateg${missing === 1 ? "y" : "ies"} will follow with the next figures, within a few minutes.`}</p>}
        <ScrollBox className="ps-scroll">
          <table className="ps-table sg-table" {...draw.table}>
            <Head india={india} />
            <tbody>{shown.slice(0, draw.n).map((r) => <LotRow key={r.key} tab={tab} r={r} fx={fx} board={board} onOpen={setOpenKey} />)}</tbody>
          </table>
        </ScrollBox>
        {draw.more && <p className="ps-foot" ref={draw.end}>{draw.all ? "More strategies follow as you scroll. " : `${draw.n} of ${shown.length} strategies drawn; the next ones follow as you scroll. `}<button className="ps-chip" onClick={draw.showAll}>Show all</button></p>}
        <p className="ps-foot"><DayLegend /></p>
        <p className="ps-foot">{`Figures of ${istTime(file.at)} IST, worked out again every 2 minutes. A day is the one the trade was opened on, as on the ${main} tab.`}</p>
      </GlassPanel>

      {target && <DayByDay target={target} onClose={close} />}

      <GlassPanel title={`Open positions (${lists.open.length})`} note="1 lot each">
        {lists.open.length ? <TradeTable rows={lists.open} open money={rs} /> : <p className="ps-foot">No open position.</p>}
      </GlassPanel>
      <GlassPanel title="Latest closed trades" note={study === "all" ? "the newest 40, 1 lot each" : `${studyLabel(study)}, among the newest 400 of all studies`}>
        {lists.closed.length ? <TradeTable rows={lists.closed} money={rs} /> : <p className="ps-foot">None of the newest closed trades is from this study.</p>}
      </GlassPanel>
      <SegStyles />
      <style jsx global>{`.lot-cal { margin-top: 16px; }`}</style>
    </div>
  );
}
