"use client";

// Top Performers BTC Options Backtesting (27 Dec 2026, the owner's ask and name): the ten best accounts of the last round (63) of the Bitcoin
// option-buying search. Their paper accounts (source btc_option_top_performers, premium-paper-service/btc_opt_teams.py) show on the live board
// above this; here is each one's backtest, month by month, and the rules inside it. Data: ./topPerformersData.ts. Paper only: nothing here can
// place an order.
import { useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { istTime, rupees } from "./format";
import type { Summary } from "./PaperDesk";
import { TPO_ACCOUNTS, TPO_RULES } from "./topPerformersData";
import { TPO, TPO_START } from "./topPerformersStart";

const MON = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
/** The month that ends on the 22nd of ... */
const MONTHS = TPO_ACCOUNTS[0].months.map((_, i) => `${MON[i % 12]} ${2025 + Math.floor(i / 12)}`);
const START_IST = `${istTime(Date.parse(TPO_START) / 1000)} IST`;
const idOf = (i: number) => `TPO-${String(i + 1).padStart(2, "0")}`;
const tone = (x: number) => (x === 0 ? "" : x > 0 ? "up" : "dn");
const pc = (x: number, d = 1) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d })}%`;
const avg = (a: number[]) => a.reduce((x, y) => x + y, 0) / a.length;

export default function TopPerformers({ summary }: { summary: Summary | null }) {
  const [n, setN] = useState(0);
  const live = useMemo(() => new Map((summary?.accounts ?? []).filter((a) => a.source === TPO).map((a) => [a.id, a])), [summary]);
  const one = TPO_ACCOUNTS[n];
  return (
    <div className="tpo">
      <GlassPanel title="Backtest of the ten accounts" note="Delta's BTC option prices · 20 Dec 2024 – 22 Jun 2026 · ₹10,00,000 each, results put back in">
        <p className="tpo-p">{`These are the ten best accounts of round 63, the last round of the Bitcoin option-buying search. Each is a team of 20 to 24 option-buying rules that share one ₹10,00,000. Paper trading from ${START_IST}.`}</p>
        <ul className="tpo-notes">
          <li><b>Not proven.</b> They were picked as the best of about 650,000 versions on these same 18 months, so the returns here are far too good to expect. They have not been tested on the months after 22 June 2026.</li>
          <li>The paper account is the real test: it buys at the real ask and sells at the real bid, after Delta&apos;s fees.</li>
          <li>#3 and #9 share 16 rules, so read them as nearly one account.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <ScrollBox className="ps-scroll">
          <table className="ps-table">
            <thead>
              <tr>
                <th scope="col">Account</th>
                <th scope="col">Paper profit now</th>
                <th scope="col">Paper trades closed</th>
                <th scope="col">Backtest return</th>
                <th scope="col">₹10,00,000 became</th>
                <th scope="col">Average month</th>
                <th scope="col">Worst month</th>
                <th scope="col">Worst fall</th>
                <th scope="col">Trades</th>
                <th scope="col">Won</th>
                <th scope="col">Rules</th>
              </tr>
            </thead>
            <tbody>
              {TPO_ACCOUNTS.map((a, i) => {
                const acct = live.get(idOf(i));
                const pnl = acct ? acct.equity - acct.capital : 0;
                const worst = Math.min(...a.months);
                return (
                  <tr key={i}>
                    <td data-sort={i + 1}><b>{idOf(i)}</b></td>
                    <td className={tone(Math.round(pnl))} data-sort={pnl}>{acct ? `${pnl < 0 ? "−" : pnl > 0 ? "+" : ""}${rupees(Math.abs(pnl))} (${pc((pnl / acct.capital) * 100, 2)})` : "not started"}</td>
                    <td data-sort={acct?.closed ?? 0}>{acct ? `${acct.closed}${acct.open ? `, ${acct.open} open` : ""}` : "—"}</td>
                    <td className="up" data-sort={a.pct}>{pc(a.pct, 0)}</td>
                    <td data-sort={a.pct}>{`₹${((1 + a.pct / 100) / 10).toFixed(2)} crore`}</td>
                    <td className={tone(avg(a.months))} data-sort={avg(a.months)}>{pc(avg(a.months))}</td>
                    <td className={tone(worst)} data-sort={worst}>{pc(worst)}</td>
                    <td className="dn" data-sort={-a.fall}>{pc(-a.fall)}</td>
                    <td data-sort={a.n}>{a.n.toLocaleString("en-IN")}</td>
                    <td data-sort={a.won / a.n}>{Math.round((100 * a.won) / a.n)}%</td>
                    <td>{a.rules.length}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollBox>
        <p className="ps-foot">Bought at the option&apos;s price plus an estimated bid/ask gap, after Delta&apos;s fees with GST. No borrowed money: the full premium is paid.</p>
      </GlassPanel>
      <GlassPanel title="Backtest, month by month" note="return on the account · each month ends on the 22nd">
        <ScrollBox className="ps-scroll">
          <table className="ps-table">
            <thead><tr><th scope="col">Month to the 22nd of</th>{TPO_ACCOUNTS.map((_, i) => <th key={i} scope="col">{idOf(i)}</th>)}</tr></thead>
            <tbody>
              {MONTHS.map((m, k) => (
                <tr key={m}>
                  <td data-sort={k}>{m}</td>
                  {TPO_ACCOUNTS.map((a, i) => <td key={i} className={tone(a.months[k])} data-sort={a.months[k]}>{pc(a.months[k])}</td>)}
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollBox>
      </GlassPanel>
      <div className="ps-chips" role="tablist" aria-label="Account">
        {TPO_ACCOUNTS.map((a, i) => (
          <button key={i} type="button" role="tab" aria-selected={n === i} className={`ps-chip${n === i ? " on" : ""}`} onClick={() => setN(i)}>{`${idOf(i)} · ${a.rules.length} rules`}</button>
        ))}
      </div>
      <GlassPanel title={`Rules inside ${idOf(n)}`} note="times are India time">
        <p className="tpo-p">Each rule works on its own signal and buys an option with its share of the account. A signal up buys a call, a signal down buys a put. An option is sold at the first of its exits.</p>
        <ScrollBox className="ps-scroll">
          <table className="ps-table tpo-rules">
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col">Rule</th>
                <th scope="col">Share of the account</th>
                <th scope="col">Chart</th>
                <th scope="col">Signal</th>
                <th scope="col">Buys</th>
                <th scope="col">Only when</th>
                <th scope="col">Option</th>
                <th scope="col">Sells</th>
              </tr>
            </thead>
            <tbody>
              {one.rules.map(([r, share], i) => {
                const [name, chart, signal, buys, when, option, sells] = TPO_RULES[r];
                return (
                  <tr key={`${n}-${i}`}>
                    <td>{i + 1}</td>
                    <td><b>{name}</b></td>
                    <td data-sort={share}>{share}%</td>
                    <td>{chart}</td>
                    <td className="tpo-w">{signal}</td>
                    <td>{buys}</td>
                    <td className="tpo-w">{when}</td>
                    <td className="tpo-w">{option}</td>
                    <td className="tpo-w">{sells}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollBox>
      </GlassPanel>
      <style jsx global>{`
        .tpo-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .tpo-notes { margin: 0 0 12px; padding: 0; list-style-position: inside; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .tpo-rules td { vertical-align: top; }
        .tpo-rules td.tpo-w { white-space: normal; min-width: 200px; line-height: 1.45; text-align: left; }
      `}</style>
    </div>
  );
}
