"use client";

// The backtest of the twenty, that of the open-interest rule (TGN-21) and their rules, below the live board, as each study on Premium Strategies has it. Data: ./data.ts, the study's
// stored results. Rupees are for the paper account's size: Rs 10,00,000, 20 lots a trade, nothing reinvested.
import { useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { inr, rupees, tone } from "../premium-strategies/format";
import { TG_LIST, TG_MONTHS, type TgRow } from "./data";

const CAPITAL = 1_000_000;
const pc = (x: number, d = 1) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(d)}%`;
const monthName = (m: string) => new Date(`${m}-15T00:00:00Z`).toLocaleDateString("en-GB", { month: "short", year: "2-digit", timeZone: "UTC" });
const avg = (f: (r: TgRow) => number) => TG_LIST.reduce((a, r) => a + f(r), 0) / TG_LIST.length;

const LEAN = {
  id: "TGN-21", name: "Lean: open interest",
  rules: ["Every minute from 9:26 to 14:46 it reads this week's options on the 11 strikes around NIFTY: the put open interest against the call open interest, and what was added to each in the last 15 and 30 minutes, all against the last 20 days. When that leans clearly to puts (1.5 or more) it buys a call; when it leans clearly to calls (−1.5 or less) it buys a put. It buys 2 strikes in the money, with 5% of the account, at most 3 trades a day. It sells when the lean is back at zero or at 15:15. No stop and no target."],
};
// 1 lot (65), after charges, D:/intraday_ai_data/nifty_opt500/final/extra_0.json: year, rupees, trades, won %, months in profit, months, worst fall
const LEAN_YEARS: [string, number, number, number, number, number, number][] = [
  ["2020 (Aug–Dec)", 3821, 132, 43.9, 2, 5, 28482], ["2021", 99384, 308, 50.0, 9, 12, 37593], ["2022", 135644, 320, 51.9, 10, 12, 24583], ["2023", 96889, 382, 46.6, 9, 12, 29481],
  ["2024", 38765, 345, 49.0, 9, 12, 48581], ["2025", 21971, 415, 45.5, 6, 12, 56286], ["2026 (to 24 Dec)", 34476, 437, 42.8, 5, 12, 45065],
];

function Lean() {
  const row = ([y, rs, n, won, up, of, fall]: (typeof LEAN_YEARS)[number], strong?: boolean) => (
    <tr key={y}>
      <td className="ps-name">{y}</td><td className={tone(rs)} data-sort={rs}>{strong ? <b>{inr(rs)}</b> : inr(rs)}</td><td className={tone(rs)}>{pc(rs / 2000)}</td><td>{n.toLocaleString("en-IN")}</td><td>{won.toFixed(1)}%</td>
      <td>{`${up} of ${of}`}</td><td data-sort={fall}>{rupees(fall)}</td>
    </tr>
  );
  return (
    <GlassPanel title="Backtest of TGN-21, the open-interest rule" note="Aug 2020 – Dec 2026 · 1 lot (65) a trade · real NIFTY option prices · after charges">
      <ul className="tg-notes">
        <li>One plain rule. The long search did not choose it, and it made money in every year. The profit is smaller now: 2024 to 2026 made much less than 2021 to 2023.</li>
        <li>27 of its 77 months lost money, and fewer than half of its trades win.</li>
        <li>The % is of ₹2,00,000 kept for 1 lot, each year on its own. The paper account trades 5% of its money instead, about 4 lots at the start.</li>
      </ul>
      <ScrollBox className="ps-scroll">
        <table className="ps-table tg-table">
          <thead><tr><th>Year</th><th>Profit, 1 lot</th><th>% of ₹2,00,000</th><th>Trades</th><th>Trades won</th><th>Months in profit</th><th>Worst fall</th></tr></thead>
          <tbody>{LEAN_YEARS.map((r) => row(r))}</tbody>
          <tfoot>{row(["Total", 430952, 2339, 47.1, 50, 77, 90912], true)}</tfoot>
        </table>
      </ScrollBox>
    </GlassPanel>
  );
}

export default function Backtest() {
  const [open, setOpen] = useState<string | null>(null);
  const all = TG_MONTHS.map((_, i) => TG_LIST.reduce((a, r) => a + r.months[i][2], 0));
  return (
    <>
      <Lean />

      <GlassPanel title="Backtest of TGN-01 to TGN-20" note="24 Dec 2024 – 24 Dec 2026 · real NIFTY option prices · after charges">
        <ul className="tg-notes">
          <li>These are the years the strategies were chosen on, out of about 22 crore versions tried. Expect much less from now on.</li>
          <li>Losses are rare but big: the average loss is 2 to 4 times the average win. That is how the first ten lost money on the older years, although 78% to 86% of their trades won.</li>
          <li>Each trade is 20 lots (1,300 units), and profit is not added to the trade size. An account with too little money left buys fewer lots.</li>
          <li>On the 55 days this app has recorded itself (5 Oct – 23 Dec 2026), the paper engine made about 30% less than the backtest on the same days.</li>
          <li>Many of the 20 are close relatives and often trade together, so they can lose on the same day.</li>
        </ul>
        <ScrollBox className="ps-scroll">
          <table className="ps-table tg-table">
            <thead>
              <tr>
                <th>Strategy</th><th>Average month</th><th>Trades won</th><th>Lowest month&apos;s wins</th><th>Average win</th><th>Average loss</th><th>Worst fall</th><th>Trades</th>
                <th title="The same trades with every order one minute later">Every order 1 minute later</th>
                <th title="3 Aug 2020 - 23 Dec 2024, the years the search never saw">Older unseen years: a month</th><th>Trades won there</th><th>Money left of ₹10,00,000 there</th>
              </tr>
            </thead>
            <tbody>
              {TG_LIST.map((r) => (
                <tr key={r.id}>
                  <td className="ps-name"><span className="pd-id">{r.id}</span> {r.name}<div className="pd-sub">{`round ${r.round} of the search`}</div></td>
                  <td className={tone(r.month)} data-sort={r.month}><b>{inr(r.month)}</b><div className="pd-sub">{pc(r.pct)}</div></td>
                  <td>{r.win.toFixed(1)}%</td><td>{r.low.toFixed(1)}%</td>
                  <td className={tone(r.avgWin)}>{inr(r.avgWin)}</td><td className={tone(r.avgLoss)}>{inr(r.avgLoss)}</td>
                  <td data-sort={r.fall}>{rupees(r.fall)}<div className="pd-sub">{pc((-100 * r.fall) / CAPITAL)}</div></td>
                  <td>{r.trades}</td><td>{pc(r.late)}</td>
                  {r.unseen == null ? <><td className="tg-dim">not tested</td><td className="tg-dim">not tested</td><td className="tg-dim">not tested</td></> : (
                    <><td className={tone(r.unseen)}>{pc(r.unseen)}</td><td>{(r.unseenWin ?? 0).toFixed(1)}%</td><td className={tone((r.unseenLeft ?? 0) - CAPITAL)}>{rupees(r.unseenLeft ?? 0)}</td></>
                  )}
                </tr>
              ))}
            </tbody>
            <tfoot>
              <tr>
                <td className="ps-name"><b>Average of the 20</b></td><td className={tone(avg((r) => r.month))}><b>{inr(Math.round(avg((r) => r.month)))}</b><div className="pd-sub">{pc(avg((r) => r.pct))}</div></td>
                <td>{avg((r) => r.win).toFixed(1)}%</td><td colSpan={9} />
              </tr>
            </tfoot>
          </table>
        </ScrollBox>
      </GlassPanel>

      <GlassPanel title="Backtest of TGN-01 to TGN-20, month by month" note="₹ and % of ₹10,00,000 · trades won in each month">
        <ScrollBox className="ps-scroll ps-tall">
          <table className="ps-table tg-table">
            <thead><tr><th>Month</th>{TG_LIST.map((r) => <th key={r.id} title={r.name}>{r.id}</th>)}<th>Average of the 20</th></tr></thead>
            <tbody>
              {TG_MONTHS.map((m, i) => (
                <tr key={m}>
                  <td className="ps-name" data-sort={i}>{monthName(m)}</td>
                  {TG_LIST.map((r) => {
                    const [n, w, rs] = r.months[i];
                    return <td key={r.id} className={tone(rs)} data-sort={rs}>{inr(rs)}<div className="pd-sub">{`${pc((100 * rs) / CAPITAL)} · ${w}/${n} won`}</div></td>;
                  })}
                  <td className={tone(all[i])} data-sort={all[i]}><b>{inr(Math.round(all[i] / TG_LIST.length))}</b><div className="pd-sub">{pc((100 * all[i]) / TG_LIST.length / CAPITAL)}</div></td>
                </tr>
              ))}
            </tbody>
          </table>
        </ScrollBox>
        <p className="ps-foot">December 2024 and December 2026 are not whole months.</p>
      </GlassPanel>

      <GlassPanel title="Rules" note="click a strategy">
        <p className="ps-foot">
          TGN-01 to TGN-20: each strategy has 5 to 8 entry rules and one position at a time: the first signal is taken. A call is bought on a signal up, a put on a signal down, always this week&apos;s expiry.
          One lot must cost ₹50,000 or less, and the option must have traded 13,000 units in the last five minutes. Premiums and points move with NIFTY&apos;s level (written for 25,000).
        </p>
        <div className="tg-rules">
          {[...TG_LIST, LEAN].map((r) => (
            <div key={r.id} className="tg-rule">
              <button type="button" aria-expanded={open === r.id} onClick={() => setOpen(open === r.id ? null : r.id)}>
                <span className="pd-id">{r.id}</span> {r.name}<span className="tg-dim">{` · ${r.rules.length} ${r.rules.length === 1 ? "rule" : "rules"}`}</span>
              </button>
              {open === r.id && <ol>{r.rules.map((x) => <li key={x}>{x}</li>)}</ol>}
            </div>
          ))}
        </div>
      </GlassPanel>
      <style jsx global>{`
        .tg-notes { margin-top: 0; margin-bottom: 12px; padding-left: 16px; font-size: 12.5px; line-height: 1.6; color: var(--text-muted); }
        .tg-table td { vertical-align: top; }
        .tg-table td.ps-name { min-width: 210px; white-space: normal; }
        .tg-table tfoot td { border-top: 2px solid var(--panel-border); }
        .tg-table .pd-sub { white-space: nowrap; }
        .tg-table td.ps-name .pd-sub { font-weight: 400; }
        .tg-dim { color: var(--text-faint); font-weight: 400; }
        .tg-rules { display: flex; flex-direction: column; }
        .tg-rule { border-top: 1px solid var(--panel-border); }
        .tg-rule button { width: 100%; text-align: left; background: none; border: none; padding: 10px 0; font: inherit; font-size: 13px; font-weight: 700; color: var(--text); cursor: pointer; }
        .tg-rule button:hover { color: var(--purple); }
        .tg-rule ol { margin: 0 0 12px; padding-left: 20px; display: flex; flex-direction: column; gap: 8px; font-size: 12.5px; line-height: 1.6; color: var(--text-muted); max-width: 1000px; }
      `}</style>
    </>
  );
}
