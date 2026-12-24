"use client";

// ND-186 and 27 of its 500 versions (24 Dec 2026, the owner: "add this to paper trading"): NIFTY weekly option buying from the option
// chain's own signals. Their paper accounts (source nd186_versions, premium-paper-service/nd186_versions.py) show on the live board
// above this; here are their rules and their backtest. Data: ./nd186Data.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { istTime, rupees } from "./format";
import { ND_LIST, type NdRow } from "./nd186Data";
import { ND186_START } from "./nd186Start";

const tone = (x: number) => (Math.abs(x) < 0.005 ? "" : x > 0 ? "up" : "dn");
const money = (x: number) => (Math.round(x) === 0 ? "₹0" : `${x > 0 ? "+" : "−"}${rupees(Math.abs(x))}`);
const pc = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(1)}%`;
const START_IST = istTime(Date.parse(ND186_START) / 1000);

function Row({ r }: { r: NdRow }) {
  return (
    <tr className={r.rank === 0 ? "nd-ref" : ""}>
      <td>{r.rank > 0 ? r.rank : "–"}</td>
      <th scope="row" className="l">{r.id}</th>
      <td className="l nd-rule">{r.rule}</td>
      <td className={tone(r.month)}><b>{money(r.month)}</b></td>
      <td className={tone(r.pct)}>{pc(r.pct)}</td>
      <td>{r.trades}</td>
      <td>{r.wins}</td>
      <td className="dn">{money(-r.fall)}</td>
      <td className={tone(r.late)}>{money(r.late)}</td>
      <td className={tone(r.early)}>{money(r.early)}</td>
    </tr>
  );
}

export default function Nd186() {
  return (
    <div className="nd">
      <GlassPanel title="ND-186 and 27 versions · backtest" note="NIFTY weekly options · buying only · one lot (65) a trade">
        <p className="nd-intro">
          {`Every minute the strategy reads this week's option chain (put and call prices, open interest, traded premium, implied volatility) with NIFTY, Bank Nifty and India VIX, and forecasts NIFTY's next move. A strong forecast up buys a call, down buys a put. All trades close by 15:10. Paper trading since ${START_IST} IST.`}
        </p>
        <ul className="nd-notes">
          <li>Not proven. The list is the original, the 20 best of 500 versions on 2024 – 2026, and the 7 best of the last month that were not among them. They were picked for these results, so the results flatter them.</li>
          <li>Expect less than the table shows. On 49 days of our own recorded prices (5 Oct – 17 Dec 2026), these 28 made about half of what the backtest gave them. Versions that were not picked made about the same in both.</li>
          <li>Backtest: real one-minute option prices, after the bid/ask gap and Angel One&apos;s charges. Paper trades buy at the recorded ask and sell at the recorded bid, one minute after the signal.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <div className="nd-scroll">
          <table className="nd-tbl">
            <thead>
              <tr>
                <th scope="col">Rank</th>
                <th scope="col" className="l">Strategy</th>
                <th scope="col" className="l">What is different</th>
                <th scope="col">18 Nov – 17 Dec 2026</th>
                <th scope="col">Return on premium</th>
                <th scope="col">Trades</th>
                <th scope="col">Won</th>
                <th scope="col">Worst fall</th>
                <th scope="col">2024 – 17 Dec 2026</th>
                <th scope="col">2021 – 2023</th>
              </tr>
            </thead>
            <tbody>{ND_LIST.map((r) => <Row key={r.id} r={r} />)}</tbody>
          </table>
        </div>
        <p className="nd-cap">Rank: place among the 500 versions by 2024 – 2026 profit; a dash marks the original and the last month&apos;s best. Trades, won and worst fall are for 18 Nov – 17 Dec 2026.</p>
      </GlassPanel>
      <style jsx global>{`
        .nd-intro { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .nd-notes { margin: 0 0 12px; padding: 0; list-style-position: inside; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .nd-scroll { overflow-x: auto; }
        .nd-tbl { width: 100%; min-width: 980px; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .nd-tbl th, .nd-tbl td { text-align: right; padding: 5px 6px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; vertical-align: top; }
        .nd-tbl .l { text-align: left; }
        .nd-tbl td.nd-rule { white-space: normal; min-width: 260px; line-height: 1.45; }
        .nd-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; white-space: normal; max-width: 110px; }
        .nd-tbl tbody th { font-weight: 600; }
        .nd-tbl td.up { color: var(--gain); }
        .nd-tbl td.dn { color: var(--loss); }
        .nd-tbl tr.nd-ref td, .nd-tbl tr.nd-ref th { border-bottom: 2px solid var(--panel-border); }
        .nd-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 0; }
        @media (max-width: 640px) {
          .nd .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .nd .panel-note { white-space: normal; }
        }
      `}</style>
    </div>
  );
}
