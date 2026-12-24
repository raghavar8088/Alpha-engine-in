"use client";

// The daily-win scalps (24 Dec 2026, the owner: "add these strategies to paper trading, but first get more like these"): 23 NIFTY weekly
// option-buying strategies whose aim is a day that ends in profit. Their paper accounts (source dw_scalps,
// premium-paper-service/dw_scalps.py) show on the live board above this; here are their rules and their backtest. Data:
// ./dailyWinData.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { istTime, rupees } from "./format";
import { DW_LIST, type DwRow } from "./dailyWinData";
import { DW_START } from "./dailyWinStart";

const tone = (x: number) => (Math.round(x) === 0 ? "" : x > 0 ? "up" : "dn");
const money = (x: number) => (Math.round(x) === 0 ? "₹0" : `${x > 0 ? "+" : "−"}${rupees(Math.abs(x))}`);
const pc = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x / 1000).toFixed(1)}%`;          // of Rs 1,00,000
const KIND = ["Original", "90% version", "New"];
const START_IST = istTime(Date.parse(DW_START) / 1000);

function Row({ r, n }: { r: DwRow; n: number }) {
  return (
    <tr>
      <td>{n}</td>
      <th scope="row" className="l">{r.id}<span className="dw-kind">{KIND[r.kind]}</span></th>
      <td className={tone(r.half)} data-sort={r.half}><b>{money(r.half)}</b><span className="dw-sub">{pc(r.half)}</span></td>
      <td data-sort={r.halfWon}>{r.halfWon} of 125</td>
      <td className={tone(r.month)} data-sort={r.month}><b>{money(r.month)}</b><span className="dw-sub">{r.monthWon} of 21 days won</span></td>
      <td className={tone(r.real)} data-sort={r.real}><b>{money(r.real)}</b><span className="dw-sub">{r.realWon} of 55 days won</span></td>
      <td>{rupees(r.mid)}</td>
      <td className="dn">{money(r.worst)}</td>
      <td>{rupees(r.low)}</td>
      <td className="l dw-rule">{r.rule}</td>
    </tr>
  );
}

export default function DailyWin() {
  return (
    <div className="dw">
      <GlassPanel title="Daily win · 23 NIFTY option buyers · backtest" note="NIFTY weekly options · buying only · ₹1,00,000 each">
        <p className="dw-intro">
          {`Every minute each strategy reads this week's option chain with NIFTY, Bank Nifty and India VIX, and forecasts the next minutes. A strong forecast up buys a call, a strong forecast down buys a put, between 9:20 and 14:55. The aim is a day that ends in profit: a day stops at its first profit, at its rupee goal or after its loss limit, and everything is sold by 15:13. Paper trading starts ${START_IST} IST with ₹1,00,000 in each account.`}
        </p>
        <ul className="dw-notes">
          <li>Not proven. These 23 were picked on the same six months this table shows, so expect less. When the new ones&apos; way of picking was repeated at six dates from January 2024 to June 2026, the next six months made about ₹25,800 on ₹1,00,000 on average, and 2 of the 6 lost money.</li>
          <li>No strategy wins every day. Many winning days are small, and one losing day can take back weeks of them: compare the middle winning day with the worst day.</li>
          <li>Most of them buy more lots after a losing trade. That wins back many days and makes the bad ones bigger.</li>
          <li>Paper trades buy at the recorded ask and sell at the recorded bid of the minute the signal shows. A stop or goal inside a minute is judged from NIFTY&apos;s own high and low, because the app records one option price a minute.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <div className="dw-scroll">
          <table className="dw-tbl">
            <thead>
              <tr>
                <th scope="col">Rank</th>
                <th scope="col" className="l">Strategy</th>
                <th scope="col">6 months, 24 Jun – 23 Dec 2026</th>
                <th scope="col">Days won</th>
                <th scope="col">Last month, 25 Nov – 23 Dec</th>
                <th scope="col">Our recorded quotes, 5 Oct – 23 Dec</th>
                <th scope="col">Middle winning day</th>
                <th scope="col">Worst day</th>
                <th scope="col">Lowest balance</th>
                <th scope="col" className="l">Rules</th>
              </tr>
            </thead>
            <tbody>{DW_LIST.map((r, i) => <Row key={r.id} r={r} n={i + 1} />)}</tbody>
          </table>
        </div>
        <p className="dw-cap">Ranked by the six months. Each period starts with a fresh ₹1,00,000. Middle winning day, worst day and lowest balance are for the six months. All after the bid/ask gap and Angel One&apos;s charges.</p>
      </GlassPanel>
      <style jsx global>{`
        .dw-intro { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .dw-notes { margin: 0 0 12px; padding: 0; list-style-position: inside; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .dw-scroll { overflow-x: auto; }
        .dw-tbl { width: 100%; min-width: 1120px; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .dw-tbl th, .dw-tbl td { text-align: right; padding: 5px 6px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; vertical-align: top; }
        .dw-tbl .l { text-align: left; }
        .dw-tbl td.dw-rule { white-space: normal; min-width: 300px; line-height: 1.45; }
        .dw-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; white-space: normal; max-width: 120px; }
        .dw-tbl tbody th { font-weight: 600; }
        .dw-tbl .dw-kind, .dw-tbl .dw-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .dw-tbl td.up { color: var(--gain); }
        .dw-tbl td.dn { color: var(--loss); }
        .dw-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 0; }
        @media (max-width: 640px) {
          .dw .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .dw .panel-note { white-space: normal; }
        }
      `}</style>
    </div>
  );
}
