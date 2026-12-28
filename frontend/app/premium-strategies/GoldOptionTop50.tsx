"use client";

// Top 50 gold option buyers (29 Dec 2026, the owner's ask): the first fifty accounts of the study "every day in profit" with gold options on Delta.
// Their paper accounts (source gold_option_top50, premium-paper-service/gold_options50) show on the live board above this; here are each one's results
// in the study, on the years it was searched on and on prices it had not seen, and the rules inside it. Data: ./goldOptionTop50Data.ts. Paper only:
// nothing here can place an order.
import { useMemo, useRef, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { inr, istTime, tone } from "./format";
import type { Summary } from "./PaperDesk";
import { GOB_ACCOUNTS, GOB_PARTS, type GobResult } from "./goldOptionTop50Data";
import { GOB, GOB_START } from "./goldOptionTop50Start";

const CAPITAL = 1_000_000;
const COLUMNS = ["Rule", "Signal", "Buys", "Only when", "Option", "Sells at the first of these"];
const START_IST = `${istTime(Date.parse(GOB_START) / 1000)} IST`;
const pc = (x: number, d = 1) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d })}%`;
const money = (x: number, capital: number, d = 1) => `${inr(x)} (${pc((x / capital) * 100, d)})`;
type Period = 3 | 4 | 5;
const sum = (k: Period, f: (r: GobResult) => number) => GOB_ACCOUNTS.reduce((n, a) => n + f(a[k]), 0);
const PERIODS: [Period, string, string][] = [
  [3, "2023 and 2024", "picked on these years"], [4, "2025", "not seen by the search"], [5, "Delta's own prices", "24 Jul – 18 Dec 2026, not seen"],
];
const lost = (k: Period) => GOB_ACCOUNTS.filter((a) => a[k][0] < 0).length;
const both = GOB_ACCOUNTS.filter((a) => a[4][0] > 0 && a[5][0] > 0).map((a) => a[0]);

function Result({ r }: { r: GobResult }) {
  const [net, won, gone] = r;
  return (
    <td className={tone(net)} data-sort={net}>
      <b>{money(net, CAPITAL)}</b>
      <span className="gob-sub">{`${won.toLocaleString("en-IN")} of ${(won + gone).toLocaleString("en-IN")} days won (${Math.round((100 * won) / (won + gone))}%)`}</span>
    </td>
  );
}

export default function GoldOptionTop50({ summary }: { summary: Summary | null }) {
  const [n, setN] = useState(0);
  const rules = useRef<HTMLDivElement>(null);
  const live = useMemo(() => new Map((summary?.accounts ?? []).filter((a) => a.source === GOB).map((a) => [a.id, a])), [summary]);
  const one = GOB_ACCOUNTS[n];
  const open = (i: number) => {
    setN(i);
    rules.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  };
  return (
    <div className="gob">
      <GlassPanel title="Backtest of the fifty accounts" note="gold options on Delta · ₹10,00,000 each">
        <p className="gob-p">{`These are the first fifty accounts of the search for gold option buying with a profit on every trading day (28 Dec 2026). Each runs up to five rules, pays at most ₹50,000 for a trade and sells before gold's day ends. Paper trading from ${START_IST}.`}</p>
        <ul className="gob-notes">
          <li><b>Not proven.</b> {`They were picked as the best of 25 lakh versions on 2023 and 2024, so those returns are fitted to the past. ${lost(4)} of the fifty lost money in 2025 and ${lost(5)} at Delta's own prices of 2026. Only ${both.join(", ")} made money in both.`}</li>
          <li><b>They win most days and still lose money.</b> They take small profits: in 2025 one lost day cost as much as nine won days. At the prices the desk recorded from 14 to 28 December they won 83% of their days, yet lost ₹11.8 lakh together, almost all of it on 23 December.</li>
          <li>{"Delta has had gold options only since 24 July 2026. The option prices of 2023 to 2025 are worked out from gold's real prices."}</li>
          <li>{"The paper accounts buy at Delta's ask, sell at the bid and pay its fees with tax. The desk works them out every five minutes, so a trade shows here 3 to 8 minutes late."}</li>
          <li>The fifty share many rules, so they often win and lose on the same days.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <ScrollBox className="ps-scroll">
          <table className="ps-table gob-tbl">
            <thead>
              <tr>
                <th scope="col">Account</th>
                <th scope="col">Paper profit now</th>
                {PERIODS.map(([k, a, b]) => <th key={k} scope="col">{a}<span className="gob-sub">{b}</span></th>)}
                <th scope="col">Worst fall in 2025</th>
                <th scope="col">Trades in 2025</th>
              </tr>
            </thead>
            <tbody>
              {GOB_ACCOUNTS.map((a, i) => {
                const acct = live.get(a[0]);
                const pnl = acct ? acct.equity - acct.capital : 0;
                return (
                  <tr key={a[0]}>
                    <td className="gob-w" data-sort={i + 1}>
                      <button type="button" className="gob-id" title={`Show the rules inside ${a[0]}`} onClick={() => open(i)}>{a[0]}</button>
                      <span className="gob-sub">{a[1]}</span>
                    </td>
                    <td className={tone(Math.round(pnl))} data-sort={pnl}>
                      {acct ? <b>{money(pnl, acct.capital, 2)}</b> : "not started"}
                      {acct && <span className="gob-sub">{`${acct.closed} trade${acct.closed === 1 ? "" : "s"} closed${acct.open ? `, ${acct.open} open` : ""}`}</span>}
                    </td>
                    <Result r={a[3]} />
                    <Result r={a[4]} />
                    <Result r={a[5]} />
                    <td className="ps-neg" data-sort={a[4][5]}>{pc(a[4][5])}</td>
                    <td data-sort={a[4][4]}>{a[4][4].toLocaleString("en-IN")}</td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr>
                <th scope="row">Average account</th>
                <td />
                {PERIODS.map(([k]) => (
                  <Result key={k} r={[sum(k, (r) => r[0]) / GOB_ACCOUNTS.length, sum(k, (r) => r[1]), sum(k, (r) => r[2]), 0, 0, 0]} />
                ))}
                <td />
                <td />
              </tr>
            </tfoot>
          </table>
        </ScrollBox>
        <p className="ps-foot">After Delta&apos;s fees with GST and an estimated bid/ask gap. No borrowed money: the full price of an option is paid.</p>
      </GlassPanel>
      <div ref={rules} className="gob-rules">
        <GlassPanel title={`Rules inside ${one[0]}`} note="times are India time">
          <label className="gob-pick">
            {"Account "}
            <select value={n} onChange={(e) => setN(Number(e.target.value))}>
              {GOB_ACCOUNTS.map((a, i) => <option key={a[0]} value={i}>{a[0]}</option>)}
            </select>
          </label>
          <p className="gob-p"><b>{"The account's own limits: "}</b>{`${one[2]}. If several rules want to buy, the earlier signal goes first.`}</p>
          <ScrollBox className="ps-scroll">
            <table className="ps-table gob-tbl gob-parts">
              <thead>
                <tr>
                  <th scope="col">#</th>
                  {COLUMNS.map((c) => <th key={c} scope="col" className="gob-l">{c}</th>)}
                </tr>
              </thead>
              <tbody>
                {one[6].map((p, i) => (
                  <tr key={`${n}-${i}`}>
                    <td>{i + 1}</td>
                    <td className="gob-w"><b>{GOB_PARTS[p][0]}</b></td>
                    {GOB_PARTS[p].slice(1).map((x, j) => <td key={j} className="gob-w">{x}</td>)}
                  </tr>
                ))}
              </tbody>
            </table>
          </ScrollBox>
          <p className="ps-foot">{"A day range is how far gold moves on an average day, taken over the last 14 days. A usual move is how far gold typically goes until the option expires, read from the option prices. Gold's day runs from 04:30 to 03:30 IST in winter; an option that expires that day is sold by 21:00. One Delta contract is 0.001 ounce of gold; the board shows sizes in ounces."}</p>
        </GlassPanel>
      </div>
      <style jsx global>{`
        .gob-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .gob-p b, .gob-notes b { color: var(--text); }
        .gob-notes { margin: 0 0 12px; padding: 0 0 0 18px; list-style: disc; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .gob-tbl td, .gob-tbl tfoot th { vertical-align: top; }
        .gob-tbl thead th { white-space: normal; vertical-align: bottom; }
        .gob-tbl th.gob-l { text-align: left; }
        .gob-tbl td.gob-w { white-space: normal; min-width: 210px; line-height: 1.45; text-align: left; }
        .gob-parts td.gob-w { min-width: 110px; }
        .gob-parts td.gob-w:nth-child(5) { min-width: 190px; }
        .gob-parts td.gob-w:nth-child(7) { min-width: 250px; }
        .gob-tbl .gob-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .gob-id { padding: 0; border: 0; background: none; color: inherit; font: inherit; font-weight: 700; text-decoration: underline; text-underline-offset: 3px; cursor: pointer; }
        .gob-rules { scroll-margin-top: 80px; }
        .gob-pick { display: block; margin: 0 0 8px; font-size: 12px; color: var(--text-muted); }
        .gob-pick select { margin-left: 4px; padding: 4px 8px; border: 1px solid var(--panel-border); border-radius: 6px; background: var(--panel); color: var(--text); font: inherit; }
      `}</style>
    </div>
  );
}
