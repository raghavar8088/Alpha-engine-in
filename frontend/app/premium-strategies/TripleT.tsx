"use client";

// The Triple T held longer (25 Dec 2026, the owner, on its table for Bitcoin and Ether: "add for paper trading"): five slower versions of a
// scalping video, each on both coins, at the account's own size and at 10x. Their twenty accounts (source triple_t,
// premium-paper-service/triple_t.py) show on the live board above this; here are their rules and that table. Data: ./tripleTData.ts. Paper only:
// nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { istTime, rupees } from "./format";
import { TTT_LIST, type TttCoin } from "./tripleTData";
import { TTT_START } from "./tripleTStart";

const tone = (x: number) => (Math.round(x) === 0 ? "" : x > 0 ? "up" : "dn");
const money = (x: number) => (Math.round(x) === 0 ? "₹0" : `${x > 0 ? "+" : "−"}${rupees(Math.abs(x))}`);
/** Rupees on an account of Rs 10 lakh as a percentage of it. */
const share = (x: number) => { const p = x / 10_000; return `${p > 0.004 ? "+" : p < -0.004 ? "−" : ""}${Math.abs(p).toFixed(1)}%`; };
const COINS: { key: "BTC" | "ETH"; name: string }[] = [{ key: "BTC", name: "Bitcoin" }, { key: "ETH", name: "Ether" }];

function Cell({ x }: { x: number | null }) {
  if (x === null) return <td data-sort="">no trades</td>;
  return <td className={tone(x)} data-sort={x}><b>{share(x)}</b><span className="tt-sub">{money(x)}</span></td>;
}

export default function TripleT() {
  const rows = TTT_LIST.flatMap((r) => COINS.map((c) => ({ r, c, v: r[c.key] as TttCoin })));
  return (
    <div className="tt">
      <GlassPanel title="Triple T, held longer · backtest" note="BTC and ETH on Delta Exchange · ₹10,00,000 each · reinvested">
        <p className="tt-p">
          {"The strategy comes from a scalping video: trend, touch, turn ("}<a href="https://www.youtube.com/watch?v=xyOQNX6oXt0" target="_blank" rel="noreferrer">AbhishekXTrades</a>{`). As taught, on 5-minute candles, it lost after charges. These five slower versions hold for hours or days. Each trades Bitcoin and Ether, once with the whole account in a trade and once with ten times it (-10X). Paper trading starts ${istTime(Date.parse(TTT_START) / 1000)} IST.`}
        </p>
        <ul className="tt-notes">
          <li><b>Not proven.</b> The five were picked after these six months. Without its best trade, 7 of these 10 results at normal size become losses.</li>
          <li><b>10x can empty an account.</b> On Ether, all five lost 89% to 100% at 10x from June 2017 to June 2026. In the six months shown the 10x accounts fell 51% to 86% from their peak on the way.</li>
          <li>They trade only a few times a month, so a week without a trade is normal.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <div className="tt-scroll">
          <table className="tt-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Accounts</th>
                <th scope="col">6 months, 24 Jun – 24 Dec 2026</th>
                <th scope="col">6 months at 10x</th>
                <th scope="col">Trades in the 6 months</th>
                <th scope="col">Last month, 24 Nov – 24 Dec 2026</th>
                <th scope="col">Last month at 10x</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(({ r, c, v }) => (
                <tr key={`${r.no}-${c.key}`}>
                  <th scope="row" className="l">{`No. ${r.no} on ${c.name}`}<span className="tt-sub">{`TTT-${r.no}-${c.key} and TTT-${r.no}-${c.key}-10X`}</span></th>
                  <Cell x={v.half} />
                  <Cell x={v.half10} />
                  <td>{v.trades}</td>
                  <Cell x={v.month} />
                  <Cell x={v.month10} />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <h3 className="tt-h">Their rules</h3>
        <dl className="tt-rules">
          {TTT_LIST.map((r) => <div key={r.no}><dt>{`No. ${r.no}`}</dt><dd>{r.rule}</dd></div>)}
        </dl>
        <p className="tt-cap">After Delta&apos;s fees, slippage and funding. &quot;Calm market&quot;: the last 14 hours moved no more than usual for the last 30 days.</p>
      </GlassPanel>
      <style jsx global>{`
        .tt-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .tt-p a { text-decoration: underline; }
        .tt-notes { margin: 0 0 12px; padding: 0 0 0 16px; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .tt-notes b { color: var(--text); }
        .tt-scroll { overflow-x: auto; }
        .tt-tbl { width: 100%; min-width: 720px; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .tt-tbl th, .tt-tbl td { text-align: right; padding: 5px 7px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .tt-tbl .l { text-align: left; }
        .tt-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; }
        .tt-tbl tbody th { font-weight: 600; }
        .tt-tbl .tt-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .tt-tbl td.up { color: var(--gain); }
        .tt-tbl td.dn { color: var(--loss); }
        .tt-h { font-size: 13px; margin: 10px 0 4px; }
        .tt-rules { margin: 0 0 10px; font-size: 12px; line-height: 1.55; }
        .tt-rules > div { display: grid; grid-template-columns: 52px minmax(0, 1fr); gap: 8px; padding: 3px 0; }
        .tt-rules dt { font-weight: 700; }
        .tt-rules dd { margin: 0; color: var(--text-muted); }
        .tt-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 0; }
        @media (max-width: 640px) {
          .tt .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .tt .panel-note { white-space: normal; }
        }
      `}</style>
    </div>
  );
}
