"use client";

// Gold BACKTESTING -> Top 20 strategies: the tables the owner was given in the chat on 24 Dec 2026, now worked out on the page from each
// version's own trades (gbData.ts run): the 50 best of the 400 versions month by month, and the 20 best of those 50 in December and in
// November day by day. A trade counts on the Indian day it closed.
import { useCallback, useMemo, useRef, useState } from "react";
import GlassPanel from "../../../components/GlassPanel";
import { TopScrollbar } from "../../../components/TopScrollbar";
import { day, inr, tone } from "../../premium-strategies/format";
import GbDetails from "../GbDetails";
import { LevSwitch, MoneyTd, nameOf, NameTds, NameThs, pc } from "../GbShell";
import { CAPITAL, type BtDay, type BtRow, type BtRun, type GbIndex } from "../gbData";

const MONTHS: [string, string][] = [["2026-06", "Jun"], ["2026-07", "Jul"], ["2026-08", "Aug"], ["2026-09", "Sep"], ["2026-10", "Oct"], ["2026-11", "Nov"], ["2026-12", "Dec (1–18)"]];
const monthOf = (run: BtRun, ym: string) => run.months.find((m) => m.ym === ym);
/** The 50 best of the 400 versions by their result at 1x (the originals are not versions). */
export const best50 = (rows: BtRow[]): BtRow[] => rows.filter((r) => r.v !== "original").sort((a, b) => b.at(1).pct - a.at(1).pct).slice(0, 50);
/** The 20 best of those 50 in one month at 10x; versions that took the same trades that month keep the 50's order. */
const best20 = (rows: BtRow[], ym: string): BtRow[] => {
  const at = (r: BtRow) => Math.round((monthOf(r.at(10), ym)?.pct ?? 0) * 1e6);
  return [...rows].sort((a, b) => at(b) - at(a)).slice(0, 20);
};

type Props = { rows: BtRow[]; index: GbIndex; lev: 1 | 10; setLev: (x: 1 | 10) => void };

/** "View all details" of a row, over the page. */
function useDetails(index: GbIndex, lev: 1 | 10) {
  const [row, setRow] = useState<BtRow | null>(null);
  const close = useCallback(() => setRow(null), []);
  return { open: setRow, view: row && <GbDetails row={row} lev={lev} rules={index.rules} onClose={close} /> };
}
const Details = ({ row, open }: { row: BtRow; open: (r: BtRow) => void }) => (
  <button type="button" className="gb-btn" onClick={() => open(row)} aria-label={`View all details of ${row.s} ${row.v}`}>View all details</button>
);

export function TopMonths({ rows, index, lev, setLev }: Props) {
  const top = useMemo(() => best50(rows), [rows]);
  const details = useDetails(index, lev);
  const boxRef = useRef<HTMLDivElement>(null);
  const other = lev === 1 ? 10 : 1;
  const all7 = top.filter((r) => r.at(lev).months.filter((m) => m.pct > 0).length === 7).length;
  return (
    <>
      <LevSwitch lev={lev} setLev={setLev} />
      <GlassPanel title={`The ${top.length} best versions, month by month, at ${lev}x`} note="1 Jun – 18 Dec 2026 · Rs 10 lakh each · after all costs">
        <p className="gb-p">
          {`The ${top.length} of the ${rows.filter((r) => r.v !== "original").length} versions that made the most at 1x, in that order. `}
          <b>{all7 ? `${all7} of them ${all7 === 1 ? "was" : "were"} up in all 7 months at ${lev}x.` : `None of them was up in all 7 months at ${lev}x.`}</b>
          {lev === 10 ? " At 10x every position and its costs are ten times as large, and so is every loss." : ""}
        </p>
        <TopScrollbar target={boxRef} />
        <div className="gb-box" ref={boxRef}>
          <table className="gb-tbl">
            <thead>
              <tr>
                <th scope="col">#</th>
                <NameThs />
                <th scope="col">{`Total at ${lev}x`}</th>
                {MONTHS.map(([ym, m]) => <th key={ym} scope="col">{m}</th>)}
                <th scope="col">Months up (of 7)</th>
                <th scope="col">{`Deepest fall at ${lev}x`}</th>
                <th scope="col">Trades</th>
                <th scope="col">{`Total at ${other}x`}</th>
                <th scope="col" className="w">What changes</th>
                <th scope="col">Details</th>
              </tr>
            </thead>
            <tbody>
              {top.map((r, i) => {
                const run = r.at(lev), up = run.months.filter((m) => m.pct > 0).length;
                return (
                  <tr key={r.id}>
                    <td>{i + 1}</td>
                    <NameTds sid={r.s} name={nameOf(index, r.s)} version={r.v} />
                    <MoneyTd x={run.pct} rs={run.end - CAPITAL} strong />
                    {MONTHS.map(([ym]) => {
                      const m = monthOf(run, ym);
                      return (
                        <td key={ym} className={m ? tone(m.pct) : ""} data-sort={m ? m.pct : ""} title={m ? `${inr(m.pnl)}, ${m.trades} trade${m.trades === 1 ? "" : "s"} closed` : undefined}>
                          {m ? pc(m.pct) : <span className="gb-dim">no trades</span>}
                        </td>
                      );
                    })}
                    <td>{up === 7 ? <b>{up}</b> : up}</td>
                    <td className={tone(run.fall)} data-sort={run.fall}>{pc(run.fall)}</td>
                    <td>{r.trades.length}</td>
                    <MoneyTd x={r.at(other).pct} rs={r.at(other).end - CAPITAL} />
                    <td className="w">{r.w}</td>
                    <td><Details row={r} open={details.open} /></td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </GlassPanel>
      {details.view}
    </>
  );
}

const pad = (n: number) => String(n).padStart(2, "0");
const words = (days: string[]) => (days.length < 2 ? days.join("") : `${days.slice(0, -1).join(", ")} and ${days[days.length - 1]}`);

/** One table of days, with what stands before and after them. */
function DayTable({ rows, index, days, lev, ym, head, tail, details }: {
  rows: BtRow[]; index: GbIndex; days: string[]; lev: 1 | 10; ym: string; head: boolean; tail: "month" | "other" | null; details: (r: BtRow) => void;
}) {
  const boxRef = useRef<HTMLDivElement>(null);
  const name = ym === "2026-12" ? "December" : "November";
  const by = useMemo(() => rows.map((r) => new Map(r.at(lev).days.map((d): [string, BtDay] => [d.date, d]))), [rows, lev]);
  return (
    <>
      <TopScrollbar target={boxRef} />
      <div className="gb-box" ref={boxRef}>
        <table className="gb-tbl">
          <thead>
            <tr>
              <th scope="col">#</th>
              <NameThs />
              {head && <th scope="col">{`${name} at ${lev}x`}</th>}
              {days.map((d) => <th key={d} scope="col" className="gb-day" title={d === "2026-12-19" ? "Trades that closed before the data end at 5:30 AM IST" : undefined}>{day(d)}</th>)}
              {tail && <th scope="col">Trades</th>}
              {tail && <th scope="col">{`${name} at ${lev === 10 ? 1 : 10}x`}</th>}
              {tail === "other" && <th scope="col">{`December at ${lev}x`}</th>}
              {tail && <th scope="col">Details</th>}
            </tr>
          </thead>
          <tbody>
            {rows.map((r, i) => {
              const m = monthOf(r.at(lev), ym), o = monthOf(r.at(lev === 10 ? 1 : 10), ym), dec = monthOf(r.at(lev), "2026-12");
              return (
                <tr key={r.id}>
                  <td>{i + 1}</td>
                  <NameTds sid={r.s} name={nameOf(index, r.s)} version={r.v} />
                  {head && <MoneyTd x={m?.pct ?? 0} rs={m?.pnl ?? 0} strong />}
                  {days.map((d) => {
                    const x = by[i].get(d);
                    const p = x ? (x.from > 0 ? (100 * x.pnl) / x.from : 0) : null;
                    return (
                      <td key={d} data-sort={p ?? ""} className={`gb-day${p ? (p > 0 ? " up" : " dn") : ""}`}
                        title={x ? `${day(d)}: ${inr(x.pnl)} on ${inr(x.from).replace("+", "")}, ${x.trades} trade${x.trades === 1 ? "" : "s"} closed` : undefined}>
                        {p == null ? "" : pc(p)}
                      </td>
                    );
                  })}
                  {tail && <td>{m?.trades ?? 0}</td>}
                  {tail && <td className={tone(o?.pct ?? 0)} data-sort={o?.pct ?? ""}>{o ? pc(o.pct) : <span className="gb-dim">no trades</span>}</td>}
                  {tail === "other" && <td className={tone(dec?.pct ?? 0)} data-sort={dec?.pct ?? ""}>{dec ? pc(dec.pct) : <span className="gb-dim">no trades</span>}</td>}
                  {tail && <td><Details row={r} open={details} /></td>}
                </tr>
              );
            })}
          </tbody>
        </table>
      </div>
    </>
  );
}

/** A month day by day: the 20 best of the 50 in that month at 10x. December is one table, November two halves. */
export function TopDays({ rows, index, lev, setLev, ym }: Props & { ym: "2026-12" | "2026-11" }) {
  const top = useMemo(() => best20(best50(rows), ym), [rows, ym]);
  const details = useDetails(index, lev);
  const { used, idle } = useMemo(() => {
    const has = new Set(top.flatMap((r) => r.at(1).days.map((d) => d.date)).filter((d) => d.startsWith(ym)));
    const last = ym === "2026-12" ? 18 : 30;
    const every = Array.from({ length: last }, (_, i) => `${ym}-${pad(i + 1)}`);
    return { used: [...has].sort(), idle: every.filter((d) => !has.has(d)) };          // 19 Dec shows only when a trade closed on it
  }, [top, ym]);
  const dec = ym === "2026-12";
  const name = dec ? "December" : "November";
  const halves = dec ? [used] : [used.filter((d) => d <= `${ym}-15`), used.filter((d) => d > `${ym}-15`)];
  const up = top.filter((r) => (monthOf(r.at(lev), ym)?.pct ?? 0) > 0).length;
  return (
    <>
      <LevSwitch lev={lev} setLev={setLev} />
      <GlassPanel title={`${name}, day by day, at ${lev}x`} note={`${dec ? "1 – 18 December" : "1 – 30 November"} 2026 · Rs 10 lakh each · after all costs`}>
        <p className="gb-p">
          {`The ${top.length} of the 50 best versions that made the most in ${name} at 10x. `}
          <b>{`${up} of the ${top.length} ended the month in profit at ${lev}x.`}</b>
          {" A cell is the day's result as a share of the money in the account at the start of that day. The rupees are what the month added to the money each account had grown to by then. An empty cell means no trade closed that day."}
        </p>
        {halves.map((days, i) => (
          <div key={days[0] ?? i}>
            {!dec && <h3 className="gb-h">{i === 0 ? "1 to 15 November" : "16 to 30 November"}</h3>}
            <DayTable rows={top} index={index} days={days} lev={lev} ym={ym} head={dec || i === 0} tail={dec ? "month" : i === 1 ? "other" : null} details={details.open} />
          </div>
        ))}
        <p className="ps-foot">
          {idle.length ? `No trade of these ${top.length} closed on ${words(idle.map((d) => String(Number(d.slice(8)))))} ${name}, so ${idle.length === 1 ? "that day has" : "those days have"} no column. ` : ""}
          {dec && used.includes("2026-12-19") ? "19 Dec holds the trades that closed between midnight and 5:30 AM IST, when the test's data end." : ""}
        </p>
      </GlassPanel>
      {details.view}
    </>
  );
}
