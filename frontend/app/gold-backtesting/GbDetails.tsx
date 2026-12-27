"use client";

// "View all details" of one row of the Gold BACKTESTING module (25 Dec 2026): the Premium Strategies details view (DayByDay.tsx) on the row's own
// backtest trades, with its own 1x / 10x switch, plus what only a backtest can say: what the version changes and the original's exact rules, both
// accounts side by side, month by month, the checks on other prices and other years, every fact of every trade, and the trades as CSV files.
// Everything is worked out from the module's own files (gbData.ts): nothing is read from the desk and nothing here can place an order.
import { useMemo, useState } from "react";
import DayByDay, { heldText, type DbdTarget } from "../premium-strategies/DayByDay";
import type { DbdTrade } from "../premium-strategies/dailyPnl";
import { MONTHS, inr, pct, price, rupees, tone } from "../premium-strategies/format";
import type { RiskRow } from "../premium-strategies/rankEngine";
import { CAPITAL, FIRST_DAY, INR_PER_USD, LAST_DAY, istDay, loadGb, rowTrades, run, type BtRow, type BtRun, type BtTrade, type GbFile, type GbIndex } from "./gbData";

export type GbDetailsProps = { row: BtRow; lev: 1 | 10; rules?: GbIndex["rules"]; risk?: { row: RiskRow; n: number };
  // its rank on either account of the board it was opened from; without it, `risk` shows on the account it was opened at
  riskAt?: (lev: 1 | 10) => { row: RiskRow; n: number } | undefined; onClose: () => void };

// ── helpers the board uses too ──────────────────────────────────────────────────────────────────────────────────────────────────────────────

type Cell = string | number | null | undefined;
/** Saves rows as a CSV file that Excel opens as it is (UTF-8, one header row). */
export function saveCsv(name: string, head: string[], rows: Cell[][]): void {
  const q = (v: Cell) => { const s = v == null ? "" : String(v); return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s; };
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([`\uFEFF${[head, ...rows].map((r) => r.map(q).join(",")).join("\r\n")}\r\n`], { type: "text/csv;charset=utf-8" }));
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 10000);
}
/** A number for a file: rounded, blank when there is none. */
export const fix = (v: number | null | undefined, d = 2): Cell => (v == null || !Number.isFinite(v) ? null : Number(v.toFixed(d)));
/** "2026-06-01" as "1 Jun 2026". */
export const dayYear = (iso: string) => `${+iso.slice(8, 10)} ${MONTHS[+iso.slice(5, 7) - 1]} ${iso.slice(0, 4)}`;
/** A position in ounces of gold. */
export const ounces = (notional: number, entry: number) => notional / INR_PER_USD / entry;
/** The seven months of the test, "2026-06" to "2026-12". */
export const TEST_MONTHS = Array.from({ length: 7 }, (_, i) => `2026-${String(6 + i).padStart(2, "0")}`);

// a moment in India: "2026-06-01 14:30" in the files, "1 Jun 2026, 14:30" on the page
const istText = (t: number) => new Date((t + 19800) * 1000).toISOString().slice(0, 16).replace("T", " ");
const istLong = (t: number) => { const s = istText(t); return `${dayYear(s)}, ${s.slice(11)}`; };

/** The money in the account after each trade, in the order they closed (as run() books them). */
function moneyAfter(ts: BtTrade[], x: BtRun): number[] {
  const out = new Array<number>(ts.length).fill(CAPITAL);
  let cash = CAPITAL;
  ts.map((_, i) => i).sort((a, b) => ts[a].exitT - ts[b].exitT || a - b).forEach((i) => { cash = Math.max(0, cash + x.pnl[i]); out[i] = cash; });
  return out;
}

/** The trades as the details view reads them. */
export function dbdTrades(row: BtRow, lev: 1 | 10): DbdTrade[] {
  const ts = row.trades, x = row.at(lev), after = moneyAfter(ts, x);
  return ts.map((t, i) => ({ id: String(i), date: istDay(t.exitT), sym: "XAUTUSD", mkt: "XAUTUSD", side: t.side,
    qty: Number(ounces(x.notional[i], t.entry).toFixed(2)), entry: t.entry, exit: t.exit, entry_t: t.entryT, exit_t: t.exitT, pnl: x.pnl[i], reason: t.reason,
    stopPx: t.stop, targetPx: t.target, heldSec: t.exitT - t.entryT, netPct: t.net, costPct: t.cost, moneyAfter: after[i] }));
}

/** The trades as a file, oldest first. */
function tradesCsv(name: string, ts: BtTrade[], x: BtRun): void {
  const after = moneyAfter(ts, x);
  saveCsv(name, ["Entered (IST)", "Left (IST)", "Side", "Qty (oz)", "Position (Rs)", "Entry ($)", "Stop ($)", "Target ($)", "Exit ($)", "Held (minutes)",
    "Net (% of position)", "Costs (% of position)", "Net P&L (Rs)", "Money after (Rs)", "Why"],
    ts.map((t, i) => [istText(t.entryT), istText(t.exitT), t.side > 0 ? "Long" : "Short", fix(ounces(x.notional[i], t.entry), 4), fix(x.notional[i], 0), t.entry, t.stop,
      t.target, t.exit, fix((t.exitT - t.entryT) / 60, 0), fix(t.net, 4), fix(t.cost, 4), fix(x.pnl[i]), fix(after[i]), t.reason]));
}

const FULL = ["June", "July", "August", "September", "October", "November", "December (to the 18th)"];
/** "+₹2,50,176 (+25.02%)" */
const both = (rs: number, p: number) => `${inr(rs)} (${pct(p)})`;
const cls = (v: number | null | undefined) => tone(v) || undefined;
const cost = (v: number) => `${v < 0 ? "−" : ""}${Math.abs(v).toFixed(3)}%`;
/** Keeps a small table in its own order: SortableTables leaves a head alone that carries a hidden sort mark. */
const Fixed = () => <span data-sort-mark="" hidden />;

// ── the sections after the tiles ────────────────────────────────────────────────────────────────────────────────────────────────────────────

function About({ row, rules }: { row: BtRow; rules?: GbIndex["rules"] }) {
  const orig = row.v === "original", r = rules?.[row.s];
  const list = r?.rules?.length ? r.rules : null;
  if (!orig && !row.w && !list) return null;       // its words are not in the file: say nothing rather than guess
  return (<>
    <h4 className="dbd-h">{orig ? "The strategy" : row.w ? `What ${row.v} changes` : "The strategy it comes from"}</h4>
    {orig ? <p className="ps-foot dbd-tight">{`This is the original ${row.s}, with nothing changed.`}</p>
      : row.w ? <p className="gbd-what"><b>{row.w}</b><span>{` · the rest is as in the original ${row.s}.`}</span></p> : null}
    {list && (<>
      <h5 className="gbd-h5">{`${orig ? "Its exact rules" : `The exact rules of the original ${row.s}`}${r?.tf ? ` · ${r.tf}` : ""}`}</h5>
      <ul className="dbd-obs">{list.map((x, i) => <li key={i}>{x}</li>)}</ul>
    </>)}
  </>);
}

function Accounts({ row }: { row: BtRow }) {
  const a = row.at(1), b = row.at(10), n = row.trades.length;
  const up = (x: BtRun) => `${x.months.filter((m) => m.pnl > 0).length} of 7`;
  const won = (x: BtRun) => (n ? `${x.wins} of ${n} (${((100 * x.wins) / n).toFixed(1)}%)` : "—");
  const gone = (x: BtRun) => (x.goneOn ? dayYear(x.goneOn) : "never");
  return (
    <div>
      <h4 className="dbd-h">1x and 10x side by side</h4>
      <div className="ps-scroll">
        <table className="ps-table dbd-table">
          <thead><tr><th><Fixed />{`The same ${n} trade${n === 1 ? "" : "s"}`}</th><th><Fixed />1x account</th><th><Fixed />10x account</th></tr></thead>
          <tbody>
            <tr><td>₹10,00,000 became</td><td><b>{rupees(a.end)}</b></td><td><b>{rupees(b.end)}</b></td></tr>
            <tr><td>Net P&amp;L</td><td className={cls(a.pct)}>{both(a.end - CAPITAL, a.pct)}</td><td className={cls(b.pct)}>{both(b.end - CAPITAL, b.pct)}</td></tr>
            <tr><td>Deepest fall from a high</td><td className={cls(a.fall)}>{pct(a.fall)}</td><td className={cls(b.fall)}>{pct(b.fall)}</td></tr>
            <tr><td>Wiped out on</td><td>{gone(a)}</td><td className={b.goneOn ? "ps-neg" : undefined}>{gone(b)}</td></tr>
            <tr><td>Trades won</td><td>{won(a)}</td><td>{won(b)}</td></tr>
            <tr><td>Months in profit</td><td>{up(a)}</td><td>{up(b)}</td></tr>
          </tbody>
        </table>
      </div>
      <p className="ps-foot">
        {`The 10x account takes the same trades with positions ten times as large, sized on the money in it at that moment. Its losses and costs are ten times as large too.${row.k > 1 ? ` The money is split into ${row.k} equal parts, as up to ${row.k} trades were open at once.` : ""}${b.goneOn ? " Wiped out means 99% of the money was lost." : ""}`}
      </p>
    </div>
  );
}

function Months({ row }: { row: BtRow }) {
  const a = row.at(1), b = row.at(10);
  const of = (x: BtRun, ym: string) => x.months.find((m) => m.ym === ym);
  const cell = (m: BtRun["months"][number] | undefined) => (m ? <td className={cls(m.pnl)}>{both(m.pnl, m.pct)}</td> : <td>no trade closed</td>);
  return (
    <div>
      <h4 className="dbd-h">Month by month, 2026</h4>
      <div className="ps-scroll">
        <table className="ps-table dbd-table">
          <thead><tr><th><Fixed />Month</th><th><Fixed />Trades</th><th><Fixed />1x account</th><th><Fixed />10x account</th></tr></thead>
          <tbody>
            {TEST_MONTHS.map((ym, i) => (
              <tr key={ym}><td>{FULL[i]}</td><td>{of(a, ym)?.trades ?? 0}</td>{cell(of(a, ym))}{cell(of(b, ym))}</tr>
            ))}
          </tbody>
          <tfoot><tr><td>All</td><td>{row.trades.length}</td><td className={cls(a.pct)}>{both(a.end - CAPITAL, a.pct)}</td><td className={cls(b.pct)}>{both(b.end - CAPITAL, b.pct)}</td></tr></tfoot>
        </table>
      </div>
      <p className="ps-foot">A month&apos;s % is on the money in the account when that month began. A trade counts in the month it closed.</p>
    </div>
  );
}

function Checks({ row }: { row: BtRow }) {
  const rows: [string, number | null, number | null][] = [
    ["This test: Delta XAUTUSD, June to December 2026", row.trades.length ? row.at(1).pct : null, row.trades.length],
    ["The same months on spot gold", row.q, row.qn],
    ["This test with slow fills and 1.5 times the costs", row.z, null],
    ["2009 to 2020 on spot gold", row.a, row.an],
    ["2021 to May 2026 on spot gold", row.b, row.bn],
  ];
  return (
    <div>
      <h4 className="dbd-h">The checks, all at 1x</h4>
      <div className="ps-scroll">
        <table className="ps-table dbd-table">
          <thead><tr><th><Fixed />Tested on</th><th><Fixed />Return</th><th><Fixed />Trades</th></tr></thead>
          <tbody>{rows.map(([t, v, n]) => <tr key={t}><td className="gbd-wrap">{t}</td><td className={cls(v)}>{pct(v)}</td><td>{n == null ? "—" : n.toLocaleString("en-IN")}</td></tr>)}</tbody>
        </table>
      </div>
      <p className="ps-foot">Each line starts again with ₹10,00,000. Good figures here are not a proof: with this many versions tried, some do well by luck.</p>
    </div>
  );
}

function Years({ row }: { row: BtRow }) {
  const y = row.y;
  if (!y || !y.some((v) => v != null)) return null;
  const had = y.filter((v): v is number => v != null), up = had.filter((v) => v > 0).length;
  return (<>
    <h4 className="dbd-h">Year by year on spot gold, at 1x</h4>
    <div className="gbd-years">
      {y.map((v, i) => <span key={i} className="gbd-year"><span>{2009 + i}</span><b className={cls(v)}>{v == null ? "no trade" : pct(v)}</b></span>)}
    </div>
    <p className="ps-foot">{`${up} of its ${had.length} years with a trade were in profit. 2009 starts in June and 2026 ends on 18 December.`}</p>
  </>);
}

// ── the older trades (hist/<strategy>.json, read only when asked for) ───────────────────────────────────────────────────────────────────────

// These files keep spot gold at the level of Delta's 2026 price: the study multiplied each year by one factor (gold56_run.factors), so that a dollar of
// spread or stop means the same in every year. Divided by the factor of its year, a price is the one gold had that day; the results in % do not change.
const LEVEL = [4.404929, 3.441879, 2.704892, 2.509547, 3.041136, 3.275564, 3.574716, 3.321184, 3.310307, 3.304, 2.968676, 2.352651, 2.327273, 2.313289, 2.146109,
  1.75331, 1.248032, 0.951326];                                                                                                          // 2009 ... 2026
function asThen(t: BtTrade): BtTrade {
  const f = LEVEL[new Date(t.entryT * 1000).getUTCFullYear() - 2009] ?? 1, px = (v: number) => Math.round((100 * v) / f) / 100;
  return { ...t, entry: px(t.entry), exit: px(t.exit), stop: t.stop == null ? null : px(t.stop), target: t.target == null ? null : px(t.target) };
}

const PAGE = 200;
type Old = { ts: BtTrade[]; x: BtRun; after: number[] };

function OldTrades({ row }: { row: BtRow }) {
  const [st, setSt] = useState<"idle" | "busy" | "none" | "failed" | Old>("idle");
  const [page, setPage] = useState(0);
  const load = () => {
    setSt("busy");
    loadGb<GbFile>(`hist/${row.s}`).then((f) => {
      const r = f.rows.find((h) => h.st === row.st && h.v === row.v);
      const ts = r ? rowTrades(f, r).map(asThen) : [];
      if (!r || !ts.length) { setSt("none"); return; }
      const x = run(ts, r.k, 1);
      setSt({ ts, x, after: moneyAfter(ts, x) });
    }).catch((e) => setSt(/\(404\)|JSON/.test(String(e)) ? "none" : "failed"));     // no such file: its yearly results are all there is
  };
  const head = <h4 className="dbd-h">Trades of 2009 to May 2026 (spot gold)</h4>;
  if (st === "none") return (<>{head}<p className="ps-foot dbd-tight">Only the yearly results are kept for this version, not its older trades.</p></>);
  if (typeof st === "string") {
    return (<>
      {head}
      <p className="ps-foot dbd-tight">The same rules on spot gold, before this test began.</p>
      <button type="button" className="ps-chip gbd-load" disabled={st === "busy"} onClick={load}>
        {st === "busy" ? "Reading the older trades…" : st === "failed" ? "Could not read them. Try again" : "Show the older trades"}
      </button>
    </>);
  }
  const { ts, x, after } = st, n = ts.length, pages = Math.ceil(n / PAGE);
  const idx = Array.from({ length: Math.min(PAGE, n - page * PAGE) }, (_, k) => n - 1 - page * PAGE - k);     // newest first, PAGE at a time
  const count = (v: number) => v.toLocaleString("en-IN");
  return (<>
    {head}
    <p className="ps-foot dbd-tight">
      {`${count(n)} trades, ${dayYear(istDay(ts[0].entryT))} to ${dayYear(istDay(ts[n - 1].exitT))}. ₹10,00,000 at the start, every result reinvested at 1x, became ${rupees(x.end)} (${pct(x.pct)}), after all costs.`}
      {" Prices are spot gold's of that day. The test first scaled each year to 2026's price level, so its costs are today's, not those of that year."}
      {row.k > 1 ? " Some of its trades were open at the same time and shared the money, so this total differs a little from the two spot gold figures above, which count the trades one after another." : ""}
    </p>
    <div className="gbd-bar">
      <button type="button" className="ps-chip" disabled={page === 0} onClick={() => setPage(page - 1)}>Newer</button>
      <span>{`${count(page * PAGE + 1)} to ${count(Math.min(n, (page + 1) * PAGE))} of ${count(n)}, newest first`}</span>
      <button type="button" className="ps-chip" disabled={page >= pages - 1} onClick={() => setPage(page + 1)}>Older</button>
      <button type="button" className="ps-chip" onClick={() => tradesCsv(`${row.id}_older_trades_spot_gold_1x.csv`, ts, x)}>Download the older trades (CSV)</button>
    </div>
    <div className="ps-scroll dbd-scroll">
      <table className="ps-table dbd-table">
        <thead>
          <tr>
            <th>Entered (IST)</th><th>Side</th><th>Qty (oz)</th><th>Entry</th><th>Stop</th><th>Target</th><th>Exit</th><th>Left (IST)</th><th>Held</th><th>Net %</th><th>Costs %</th>
            <th>Net P&amp;L (1x)</th><th>Money after</th><th>Why</th>
          </tr>
        </thead>
        <tbody>
          {idx.map((i) => {
            const t = ts[i];
            return (
              <tr key={i}>
                <td data-sort={t.entryT}>{istLong(t.entryT)}</td><td>{t.side > 0 ? "Long" : "Short"}</td><td>{ounces(x.notional[i], t.entry).toFixed(2)}</td>
                <td>{price(t.entry)}</td><td>{price(t.stop)}</td><td>{price(t.target)}</td><td>{price(t.exit)}</td><td data-sort={t.exitT}>{istLong(t.exitT)}</td>
                <td data-sort={t.exitT - t.entryT}>{heldText(t.exitT - t.entryT)}</td><td className={cls(t.net)}>{pct(t.net, 3)}</td><td>{cost(t.cost)}</td>
                <td className={cls(x.pnl[i])}>{inr(x.pnl[i])}</td><td>{rupees(after[i])}</td><td>{t.reason}</td>
              </tr>
            );
          })}
        </tbody>
      </table>
    </div>
  </>);
}

// ── the view ────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────────

export default function GbDetails({ row, lev, rules, risk, riskAt, onClose }: GbDetailsProps) {
  const [lv, setLv] = useState<1 | 10>(lev);
  // a new object only when the row or the account changes: DayByDay reads the trades again for each one
  const own = useMemo<NonNullable<DbdTarget["own"]>>(() => ({
    load: () => Promise.resolve(dbdTrades(row, lv)),
    trade: "backtest trade", unit: "oz", basis: "the money it started with",
    note: `A backtest, not live or paper trading. Every result is reinvested: each position is ${lv === 10 ? "ten times " : ""}the money in the account at that moment${row.k > 1 ? `, split into ${row.k} parts` : ""}. `
      + "The returns below are each day's net P&L, after all costs, as a share of the ₹10,00,000 it started with. A day is the Indian day a trade closed; days with none are left out.",
    tip: "Net P&L ÷ the ₹10,00,000 it started with. Every result was reinvested.",
    source: "Worked out in your browser from the backtest's own trades: Delta Exchange's XAUTUSD price, 1 June to 18 December 2026, after Delta's fees with GST, the spread, "
      + "slippage and funding. A backtest shows the past. It is not a proof that the strategy will make money.",
  }), [row, lv]);
  const target: DbdTarget = {
    id: row.id, name: row.name, capital: CAPITAL, market: "Delta XAUTUSD", channel: `${lv}x account`, own, wide: true,
    risk: riskAt ? riskAt(lv) : lv === lev ? risk : undefined,
    acts: (<>
      <span className="gbd-sw" role="group" aria-label="Account">
        {([1, 10] as const).map((x) => (
          <button key={x} type="button" className={`ps-chip${lv === x ? " on" : ""}`} aria-pressed={lv === x} onClick={() => setLv(x)}>{`${x}x account`}</button>
        ))}
      </span>
      <button type="button" className="ps-chip" disabled={!row.trades.length}
        onClick={() => tradesCsv(`${row.id}_${lv}x_trades_${FIRST_DAY}_to_${LAST_DAY}.csv`, row.trades, row.at(lv))}>Download trades (CSV)</button>
    </>),
    extra: (<>
      <About row={row} rules={rules} />
      <div className="gbd-grid">
        <Accounts row={row} />
        <Months row={row} />
        <Checks row={row} />
      </div>
      <Years row={row} />
    </>),
    more: (<>
      <p className="ps-foot">
        {`Qty is the position in ounces of gold, at ₹${INR_PER_USD} a dollar. Net % and Costs % are shares of the position. Costs % is Delta's fees with GST plus funding (a minus: funding was received); the spread and slippage are already in the prices. "End of the data" means the trade was still open on 18 December and was closed at the last price.${row.o ? ` ${row.o} more ${row.o === 1 ? "trade was" : "trades were"} still open then and ${row.o === 1 ? "is" : "are"} left out.` : ""}`}
      </p>
      <OldTrades key={`${row.st}|${row.id}`} row={row} />
    </>),
  };
  return (<>
    <DayByDay target={target} onClose={onClose} />
    <style jsx global>{`
      .gbd-sw { display: inline-flex; gap: 6px; }
      .gbd-sw .ps-chip.on { color: var(--purple); border-color: var(--purple); background: var(--purple-dim); }
      .dbd-own .ps-chip:disabled { opacity: .5; cursor: default; }
      .gbd-grid { display: grid; grid-template-columns: repeat(auto-fit, minmax(min(100%, 430px), 1fr)); gap: 0 32px; }
      .gbd-grid > * { min-width: 0; }
      .gbd-what { margin: 0; font-size: 13px; line-height: 1.55; color: var(--text-muted); }
      .gbd-what b { color: var(--text); }
      .gbd-h5 { margin: 12px 0 4px; font-size: 13px; font-weight: 800; }
      .dbd-own .gbd-wrap { white-space: normal; min-width: 190px; }
      .gbd-years { display: grid; grid-template-columns: repeat(auto-fill, minmax(92px, 1fr)); gap: 8px; }
      .gbd-year { display: flex; flex-direction: column; gap: 2px; padding: 8px 10px; border-radius: 9px; background: var(--canvas-soft);
        font-size: 11.5px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
      .gbd-year b { font-size: 13px; color: var(--text); }
      .gbd-load { margin-top: 10px; }
      /* the curve's hidden table for screen readers: a table ignores its width of 1px and would make the view scroll sideways on a phone */
      .dbd-own .eqc-sr { display: block; }
      .gbd-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; margin: 10px 0; font-size: 12px; color: var(--text-muted); }
      /* the tier badge of "Strategy ranking", for a page without a ranked board on it (RiskRank.tsx draws it there) */
      :where(.dbd-own) .rrk-badge { display: inline-block; min-width: 20px; padding: 1px 5px; border-radius: 5px; font-weight: 800; text-align: center; line-height: 1.5;
        background: var(--canvas-soft); color: var(--text-muted); }
      :where(.dbd-own) .rrk-badge[data-tier="S"] { background: var(--gain); color: var(--panel); }
      :where(.dbd-own) .rrk-badge[data-tier="A"] { background: var(--gain-dim); color: var(--gain); }
      :where(.dbd-own) .rrk-badge[data-tier="B"] { background: var(--brand-dim); color: var(--brand); }
      :where(.dbd-own) .rrk-badge[data-tier="D"] { background: var(--loss-dim); color: var(--loss); }
      :where(.dbd-own) .rrk-badge[data-tier="F"] { background: var(--loss); color: var(--panel); }
    `}</style>
  </>);
}
