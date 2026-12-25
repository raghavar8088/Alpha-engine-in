"use client";

// The twenty gold strategies that did best at 10x in the month to 25 Dec 2026 (the owner, on their table: "add these strategies for paper
// trading"). Their accounts (source gold_month_top20_10x, premium-paper-service/gold_top20.py) show on the live board above this; here is the
// table they were picked from. Data: ./goldTop20Data.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { istTime } from "./format";
import { G20_LIST, type G20Row } from "./goldTop20Data";
import { GOLD20_START } from "./goldTop20Start";

const tone = (x: number) => (x === 0 ? "" : x > 0 ? "up" : "dn");
const pc = (x: number, d = 0) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(d)}%`;
const LOST = G20_LIST.filter((r) => r.long === "lost").length;
const TESTED = G20_LIST.filter((r) => r.long !== null).length;
const EMPTY = G20_LIST.filter((r) => r.half === "wiped").length;

function Row({ r, n }: { r: G20Row; n: number }) {
  return (
    <tr>
      <td>{n}</td>
      <th scope="row" className="l">{r.id}<span className="g2-sub">{r.name}</span></th>
      <td className={tone(r.month)} data-sort={r.month}>
        <b>{pc(r.month)}</b>
        {r.own && <span className="g2-sub">{r.own.pct === null ? "all of it backtest" : `our own paper trades: ${pc(r.own.pct, 1)}`}</span>}
      </td>
      <td data-sort={r.trades}>{r.trades}{r.own && <span className="g2-sub">{`${r.own.trades} of our own`}</span>}</td>
      <td className="dn" data-sort={-r.fall}>{pc(-r.fall)}</td>
      <td className={r.half === "wiped" ? "dn" : r.half === null ? "" : tone(r.half)} data-sort={r.half === "wiped" ? -100 : r.half ?? ""}>
        {r.half === "wiped" ? "wiped out" : r.half === null ? "not tested" : pc(r.half)}
      </td>
      <td className={r.long === "lost" ? "dn" : r.long === "made" ? "up" : ""}>{r.long === "lost" ? "lost" : r.long === "made" ? "made money" : "not tested"}</td>
    </tr>
  );
}

export default function GoldTop20() {
  return (
    <div className="g2" id="gold-top20-table">
      <GlassPanel title="Top 20 gold strategies of the last month at 10x" note="25 Nov – 25 Dec 2026, 10:35 IST">
        <p className="g2-p">
          {`Each account has ₹10,00,000 and puts ₹1,00,00,000 of gold in every trade, whatever it has made or lost before. Paper trading starts ${istTime(Date.parse(GOLD20_START) / 1000)} IST. The Factory (SF) strategies and GLD-CCI-R428-10X trade every day; the others follow gold's own week.`}
        </p>
        <ul className="g2-notes">
          <li><b>Not proven.</b> {`They were picked because this month went well. ${TESTED} of them have a test on the years before June 2026, and ${LOST} of those lost money. ${EMPTY} of the 20 were wiped out at 10x within the last six months.`}</li>
          <li><b>10x can empty an account.</b> If gold moves about 9.5% against its first trade, all the money is gone and the account stops.</li>
          <li>For five of them the month is partly a backtest, because their paper trading began in December or has no trade yet. Our own paper trades alone made less, and GLD-XI-03-10X lost.</li>
          <li>GLD-SF0117-10X: about half of its month came from trades that the Gold Desk took before a candle had finished. This account waits for the finished candle, so expect less.</li>
          <li>Several of them take similar trades, so they often win and lose together.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <div className="g2-scroll">
          <table className="g2-tbl">
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col" className="l">Account</th>
                <th scope="col">Last month at 10x</th>
                <th scope="col">Trades</th>
                <th scope="col">Worst fall in the month</th>
                <th scope="col">Last 6 months at 10x</th>
                <th scope="col">Years before June 2026</th>
              </tr>
            </thead>
            <tbody>{G20_LIST.map((r, i) => <Row key={r.id} r={r} n={i + 1} />)}</tbody>
          </table>
        </div>
        <p className="g2-cap">In percent of the account, after Delta&apos;s fees, slippage and funding, nothing reinvested. Gold on Delta Exchange (XAUTUSD).</p>
      </GlassPanel>
      <style jsx global>{`
        .g2-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .g2-notes { margin: 0 0 12px; padding: 0 0 0 16px; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .g2-notes b { color: var(--text); }
        .g2-scroll { overflow-x: auto; }
        .g2-tbl { width: 100%; min-width: 760px; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .g2-tbl th, .g2-tbl td { text-align: right; padding: 5px 7px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .g2-tbl .l { text-align: left; }
        .g2-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; }
        .g2-tbl tbody th { font-weight: 600; }
        .g2-tbl .g2-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .g2-tbl td.up { color: var(--gain); }
        .g2-tbl td.dn { color: var(--loss); }
        .g2-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 0; }
        @media (max-width: 640px) {
          .g2 .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .g2 .panel-note { white-space: normal; }
        }
      `}</style>
    </div>
  );
}
