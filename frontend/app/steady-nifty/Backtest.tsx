"use client";

// The backtest of the five and their rules, below the live board. Data: ./data.ts, the study's stored results: 1 lot (65) a trade, after charges.
// The % is of Rs 3,00,000, the money the set needs together and what each paper account starts with.
import { useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { inr, rupees, tone } from "../premium-strategies/format";
import { ST_FIVE, ST_LEAN, ST_LIST, ST_MONTHS, ST_SIX, ST_YEARS } from "./data";

const CAPITAL = 300_000;
const pc = (rs: number, d = 1) => `${rs > 0 ? "+" : rs < 0 ? "−" : ""}${Math.abs((100 * rs) / CAPITAL).toFixed(d)}%`;
const monthName = (m: string) => new Date(`${m}-15T00:00:00Z`).toLocaleDateString("en-GB", { month: "short", year: "2-digit", timeZone: "UTC" });
const PART: Record<string, string> = { "2020": " (Aug–Dec)", "2026": " (to 24 Dec)" };

const RULES: Record<string, string[]> = {
  "NST-01": [
    "Only on NIFTY's weekly expiry day, at most 1 trade. At 9:21 it sells a call 100 points below NIFTY and a put 100 points above NIFTY. As protection it buys a call and a put 400 points further out.",
    "Only if the trend is not extreme (15-minute ADX up to 43.5) and NIFTY has not already used up its expected move of the day.",
    "The call side and the put side are closed separately: when the sold option costs 20% more than it was sold for, or when the side has earned 80% of the price the call was sold for. At 15:10 everything is closed.",
  ],
  "NST-02": [
    "Only on NIFTY's weekly expiry day, at most 2 trades. It watches the call and the put that are at the money at the open. When one of them closes a 5-minute candle below the low of its own first 5 minutes (9:25 to 12:00), it sells that side.",
    "It sells the option with a price near ₹150 and, as protection, buys one 500 points further out. Not when Bank Nifty has moved clearly more against the trade than NIFTY since the open.",
    "It closes when the sold option costs 10% more than it was sold for, when NIFTY has moved 0.4% its way, when a gain of 10% is lost again, on the opposite signal, or at 15:10.",
  ],
  "NST-03": [
    "Every day from 9:18 to 15:00, at most 2 trades. A 3-minute NIFTY candle must close beyond Supertrend (10, 2), past yesterday's pivot R1 or S1 and outside the Bollinger band (20, 2), with RSI above 70 for a call or below 30 for a put.",
    "Only if NIFTY's last 30 minutes were not too quiet, the put/call open interest is close to its normal of 20 days, and NIFTY has moved at most 2.2% in 5 days.",
    "It buys this week's option with a price near ₹250. Stop 12.5%, target 25%; the stop follows the best price at the same distance. Out after 3 hours or at 15:10.",
  ],
  "NST-04": [
    "Every day, at most 1 trade. At 9:20 it looks at NIFTY's first 5-minute candle: 0.08% or more up buys a call, 0.08% or more down buys a put, at the money, this week's expiry.",
    "Only if NIFTY is on the same side of the middle of yesterday's range and of its 50-candle average (5 minutes), and has moved at most 2.2% in 5 days.",
    "Stop 10%. After a rise of 10% the stop goes to the buying price, and it also follows 20% behind the best price. No target. Out at 12:00 at the latest.",
  ],
  "NST-05": [
    "Only on NIFTY's weekly expiry day, at most 1 trade. At 9:21 it picks a call and a put with a price near ₹62, and buys the first of the two that rises 25% from there, until 15:00.",
    "Only if NIFTY's last 30 minutes were not too quiet.",
    "Stop 20 points, target 40 points; after +20 points the stop follows 20 points behind. Out at 15:25.",
  ],
};

export default function Backtest() {
  const [open, setOpen] = useState<string | null>(null);
  const all = ST_MONTHS.map((_, i) => ST_LIST.reduce((a, r) => a + r.months[i][2], 0));
  const money = (rs: number, strong?: boolean) => <td className={tone(rs)} data-sort={rs}>{strong ? <b>{inr(rs)}</b> : inr(rs)}<div className="pd-sub">{pc(rs)}</div></td>;
  return (
    <>
      <GlassPanel title="Backtest of the five" note="Aug 2020 – Dec 2026 · 1 lot (65) a trade · real NIFTY option prices · after charges">
        <ul className="st-notes">
          <li>These are backtest numbers, not money made. The rules were searched on the last 2 years and picked when 2020 to 2024 was already known. Plan with half of this or less.</li>
          <li>All five stay in profit with double costs, with every order one minute later, and without their five best trades.</li>
          <li>On the 54 days this app has recorded itself (5 Oct – 23 Dec 2026), the paper engine made ₹78,824 with these rules and the backtest ₹79,798.</li>
          <li>The % is of ₹3,00,000. That is what each paper account starts with, and about what 1 lot of all of them needs together.</li>
        </ul>
        <ScrollBox className="ps-scroll">
          <table className="ps-table st-table">
            <thead>
              <tr>
                <th>Strategy</th><Head top="Average" below="month" /><Head top="Total" below="77 months" /><th>Trades</th><th>Won</th><Head top="Average" below="win and loss" /><Head top="Worst" below="trade" /><Head top="Worst" below="fall" />
                <Head top="Quarters" below="in profit" /><Head top="1 lot needs" below="last 2 years" />
              </tr>
            </thead>
            <tbody>
              {ST_LIST.map((r) => (
                <tr key={r.id}>
                  <td className="ps-name st-long"><span className="pd-id">{r.id}</span> {r.name}</td>
                  {money(r.month, true)}{money(r.total)}
                  <td>{r.trades}</td><td>{r.win.toFixed(1)}%</td><td className={tone(r.avgWin)} data-sort={r.avgWin}>{inr(r.avgWin)}<div className={`pd-sub ${tone(r.avgLoss)}`}>{inr(r.avgLoss)}</div></td>
                  <td className={tone(r.worst)}>{inr(r.worst)}</td><td data-sort={-r.fall}>{inr(-r.fall)}<div className="pd-sub">{pc(-r.fall)}</div></td>
                  <td>{`${r.quarters} of 26`}</td><td data-sort={r.need[1]}>{rupees(r.need[1])}<div className="pd-sub">{`at most ${rupees(r.needMost)}`}</div></td>
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <td className="ps-name"><b>All five together</b></td>{money(ST_FIVE.month, true)}{money(ST_FIVE.total)}
                <td>{ST_LIST.reduce((a, r) => a + r.trades, 0).toLocaleString("en-IN")}</td><td colSpan={3} />
                <td>{inr(-ST_FIVE.fall)}<div className="pd-sub">{pc(-ST_FIVE.fall)}</div></td><td>{`${ST_FIVE.quarters} of 26`}</td><td />
              </tr>
            </tfoot>
          </table>
        </ScrollBox>
      </GlassPanel>

      <GlassPanel title="Year by year" note="1 lot a trade · ₹ and % of ₹3,00,000">
        <ScrollBox className="ps-scroll">
          <table className="ps-table st-table">
            <thead><tr><th>Year</th>{ST_LIST.map((r) => <Head key={r.id} top={r.id} below={r.name.split(",")[0]} />)}<th>All five</th><Head top="TGN-21" below="the sixth" /><th>All six</th></tr></thead>
            <tbody>
              {ST_YEARS.map((y, i) => (
                <tr key={y}><td className="ps-name">{y}{PART[y] ?? ""}</td>{ST_LIST.map((r) => <Money key={r.id} rs={r.years[i]} />)}{money(ST_FIVE.years[i], true)}{money(ST_LEAN[i])}{money(ST_SIX.years[i], true)}</tr>
              ))}
            </tbody>
            <tfoot>
              <tr><td className="ps-name"><b>Total</b></td>{ST_LIST.map((r) => <Money key={r.id} rs={r.total} />)}{money(ST_FIVE.total, true)}{money(ST_LEAN.reduce((a, b) => a + b, 0))}{money(ST_SIX.total, true)}</tr>
            </tfoot>
          </table>
        </ScrollBox>
      </GlassPanel>

      <GlassPanel title="Month by month" note="1 lot a trade · ₹ and trades won in each month">
        <ScrollBox className="ps-scroll ps-tall">
          <table className="ps-table st-table">
            <thead><tr><th>Month</th>{ST_LIST.map((r) => <Head key={r.id} top={r.id} below={r.name.split(",")[0]} />)}<th>All five</th></tr></thead>
            <tbody>
              {ST_MONTHS.map((m, i) => (
                <tr key={m}>
                  <td className="ps-name" data-sort={i}>{monthName(m)}</td>
                  {ST_LIST.map((r) => {
                    const [n, w, rs] = r.months[i];
                    return <td key={r.id} className={tone(rs)} data-sort={rs}>{n ? inr(rs) : "—"}<div className="pd-sub">{n ? `${w}/${n} won` : "no trade"}</div></td>;
                  })}
                  {money(all[i], true)}
                </tr>
              )).reverse()}
            </tbody>
          </table>
        </ScrollBox>
        <p className="ps-foot">{`${ST_FIVE.monthsUp} of the 77 months ended in profit for the five together. The worst was ${monthName(String(ST_FIVE.worstMonth[0]))} with ${inr(Number(ST_FIVE.worstMonth[1]))}. December 2026 is not a whole month.`}</p>
      </GlassPanel>

      <GlassPanel title="Rules" note="the main points · click a strategy">
        <p className="ps-foot">Always 1 lot (65), always this week&apos;s NIFTY options. The wanted option prices (₹62, ₹150, ₹250) and the points of NST-05 are written for NIFTY at 25,000 and move with its level.</p>
        <div className="st-rules">
          {ST_LIST.map((r) => (
            <div key={r.id} className="st-rule">
              <button type="button" aria-expanded={open === r.id} onClick={() => setOpen(open === r.id ? null : r.id)}><span className="pd-id">{r.id}</span> {r.name}</button>
              {open === r.id && <ol>{RULES[r.id].map((x) => <li key={x}>{x}</li>)}</ol>}
            </div>
          ))}
        </div>
      </GlassPanel>
      <style jsx global>{`
        .st-notes { margin-top: 0; margin-bottom: 12px; padding-left: 16px; font-size: 12.5px; line-height: 1.6; color: var(--text-muted); }
        .st-table td { vertical-align: top; }
        .st-h { display: inline-block; vertical-align: middle; }
        .st-h small { display: block; font-size: 10.5px; font-weight: 600; letter-spacing: 0; text-transform: none; color: var(--text-muted); }
        .st-table td.ps-name { white-space: normal; min-width: 88px; }
        .st-table td.st-long { min-width: 190px; }
        .st-table tfoot td { border-top: 2px solid var(--panel-border); }
        .st-table .pd-sub { white-space: nowrap; }
        .st-rules { display: flex; flex-direction: column; }
        .st-rule { border-top: 1px solid var(--panel-border); }
        .st-rule button { width: 100%; text-align: left; background: none; border: none; padding: 10px 0; font: inherit; font-size: 13px; font-weight: 700; color: var(--text); cursor: pointer; }
        .st-rule button:hover { color: var(--purple); }
        .st-rule ol { margin: 0 0 12px; padding-left: 20px; display: flex; flex-direction: column; gap: 8px; font-size: 12.5px; line-height: 1.6; color: var(--text-muted); max-width: 1000px; }
      `}</style>
    </>
  );
}

/** A heading of two lines; the app's sorting mark goes behind it. */
function Head({ top, below }: { top: string; below: string }) {
  return <th><span className="st-h">{top}<small>{below}</small></span></th>;
}

function Money({ rs }: { rs: number }) {
  return <td className={tone(rs)} data-sort={rs}>{inr(rs)}<div className="pd-sub">{pc(rs)}</div></td>;
}
