"use client";

// Top 20 BTC Futures, 2,000 rounds (29 Dec 2026, the owner, on the search's table of its twenty best accounts: "add this strategies for paper trading in
// the premium strategies module, now only"). Places 1 to 10 are the BTC Top Grades accounts without leverage (BTG-01 to BTG-10), which stay on their own
// page too; places 11 to 20 are accounts of their own (BTF-11 to BTF-20, premium-paper-service/btc_fut20). Their paper trades are on the live board above
// this; here is what the search's test said about each one, with the paper result beside it. Data: ./btcFutures20Data.ts (generated).
// The same page for the twenty best after round 2,500 (the owner, the same evening, on that table: "add this top 20 strategies to the paper trading now
// only"): rounds={2500}, accounts BT25-01 to BT25-20 (premium-paper-service/btc_fut25), data ./btcFutures25Data.ts.
import { useMemo } from "react";
import Link from "next/link";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { BTG_START } from "./btcTopGradesStart";
import { FUT20, FUT20_BTC, FUT20_TRIED, FUT20_UNSEEN } from "./btcFutures20Data";
import { BTF_START } from "./btcFutures20Start";
import { FUT25, FUT25_AFTER, FUT25_BTC, FUT25_TRIED } from "./btcFutures25Data";
import { BT25_START } from "./btcFutures25Start";
import { inr, istTime, rupees, tone } from "./format";
import type { Account, Summary } from "./PaperDesk";

const LAKH10 = 1_000_000;
const at = (iso: string) => `${istTime(Date.parse(iso) / 1000)} IST`;
/** "+3,40,606%", "−7.7%": signed, with Indian grouping */
const pc = (x: number, d = 1) => {
  const r = Number(x.toFixed(d));                 // the sign of what is shown: never "−0.0%"
  return `${r > 0 ? "+" : r < 0 ? "−" : ""}${Math.abs(r).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d })}%`;
};
/** What ₹10,00,000 became, in % */
const grew = (became: number) => (became / LAKH10 - 1) * 100;
const words = (x: number) => (x >= 1e7 ? `₹${(x / 1e7).toFixed(1)} crore` : `₹${(x / 1e5).toFixed(1)} lakh`);
const Pct = ({ x, d }: { x: number; d?: number }) => <td className={tone(x)} data-sort={x}>{pc(x, d)}</td>;

export default function Top20BtcFutures({ summary, rounds = 2000 }: { summary: Summary | null; rounds?: 2000 | 2500 }) {
  const live = useMemo(() => new Map<string, Account>((summary?.accounts ?? []).map((a) => [a.id, a])), [summary]);
  const later = rounds === 2500, rows = later ? FUT25 : FUT20, tried = later ? FUT25_TRIED : FUT20_TRIED, coin = later ? FUT25_BTC : FUT20_BTC;
  const inside = rows.map((r) => r[9]), u = FUT20_UNSEEN;
  return (
    <div className="f20">
      <GlassPanel title="Test of the 20 accounts" note="Delta's BTCUSD perpetual · 25 Dec 2024 – 24 Dec 2026 · after costs">
        <ul className="f20-notes">
          <li><b>None is proven.</b>{` These 20 made the most on these same two years, out of ${(tried / 1e7).toFixed(1)} crore versions tried. Do not expect such results again. Bitcoin itself lost ${Math.abs(coin).toFixed(1)}% in these two years.`}</li>
          {later ? <li>{`In the first five days after those two years, 25 to 29 Dec 2026, ₹10,00,000 spread over all 20 lost ${Math.abs(FUT25_AFTER.all).toFixed(1)}%, and ${FUT25_AFTER.up} of the 20 made money. Bitcoin itself lost ${Math.abs(FUT25_AFTER.bitcoin).toFixed(1)}%.`}</li> : <>
          <li>{`On 2017 to 2024, which the search had not seen, ₹10,00,000 spread over all 20 (shared out again every two years) became ${words(u.all)} (${pc(grew(u.all), 0)}), and in #1 alone ${words(u.first)} (${pc(grew(u.first), 0)}). Bitcoin itself made it ${words(u.bitcoin)} (${pc(grew(u.bitcoin), 0)}).`}</li>
          <li>{`All 20 together in those years: ${u.years.map(([y, x]) => `${y} ${pc(x)}`).join(", ")}.`}</li></>}
          <li>{`Each account is a team of ${Math.min(...inside)} to ${Math.max(...inside)} strategy versions that share one ₹10,00,000. Many of these versions take the same trades, so expect the 20 accounts to win and lose together.`}</li>
          {!later && <li>The months and the rules of #1 to #10 are on <Link href="/btc-top-grades?tab=backtest">BTC Top Grades Strategies</Link>.</li>}
        </ul>
        <ScrollBox className="ps-scroll">
          <table className="ps-table">
            <thead>
              <tr>
                <th scope="col">Place</th>
                <th scope="col">Account</th>
                <th scope="col">₹10,00,000 became</th>
                <th scope="col" title="The average of the 24 months">Average month</th>
                <th scope="col" title="The deepest drop from an earlier high">Worst fall</th>
                <th scope="col" title="In the two years">Trades</th>
                <th scope="col">Trades won</th>
                <th scope="col" title="25 Jun – 24 Dec 2026">Last 6 months</th>
                <th scope="col" title="25 Nov – 24 Dec 2026">Last month</th>
                <th scope="col" title={later ? `Closed and open trades, after costs, from ${at(BT25_START)}` : `Closed and open trades, after costs. #1 to #10 from ${at(BTG_START)}, #11 to #20 from ${at(BTF_START)}`}>Paper profit now</th>
                <th scope="col">Paper trades closed</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(([place, id, became, month, fall, trades, won, half, last]) => {
                const a = live.get(id), pnl = a ? a.equity - a.capital : 0;
                return (
                  <tr key={id}>
                    <td data-sort={place}>{`#${place}`}</td>
                    <td data-sort={place}><b>{id}</b></td>
                    <td className={tone(became - LAKH10)} data-sort={became}>{`${rupees(became)} (${pc(grew(became), 0)})`}</td>
                    <Pct x={month} />
                    <Pct x={-fall} />
                    <td data-sort={trades}>{trades}</td>
                    <td data-sort={won}>{`${won.toFixed(1)}%`}</td>
                    <Pct x={half} />
                    <Pct x={last} />
                    <td className={tone(Math.round(pnl))} data-sort={pnl}>{a ? `${inr(Math.round(pnl))} (${pc((pnl / a.capital) * 100, 2)})` : summary ? "not started" : "…"}</td>
                    <td data-sort={a?.closed ?? -1}>{a ? `${a.closed}${a.open ? `, ${a.open} open` : ""}` : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollBox>
        <p className="ps-foot">
          Results are put back in: the last trades of the first accounts would be worth hundreds of crores, far more than this market could take at these prices.
          Costs are Delta&apos;s fees with GST, slippage and funding.{later ? "" : " Prices for 2017 to 2024: Coinbase to 2019, the Binance perpetual to January 2024, then Delta."}
        </p>
      </GlassPanel>
      <style jsx global>{`
        .f20-notes { margin: 0 0 12px; padding: 0; list-style-position: inside; font-size: 12.5px; line-height: 1.6; color: var(--text-muted); }
        .f20-notes b { color: var(--text); }
        .f20-notes a { color: var(--brand); font-weight: 700; }
        .f20 .ps-table th, .f20 .ps-table td { padding-left: 7px; padding-right: 7px; }
        .f20 .ps-table th { white-space: normal; line-height: 1.35; vertical-align: bottom; }
        .f20 .ps-table th:nth-child(2), .f20 .ps-table td:nth-child(2) { text-align: left; }
        @media (max-width: 640px) {
          .f20 .panel .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .f20 .panel .panel-note { white-space: normal; }
        }
      `}</style>
    </div>
  );
}
