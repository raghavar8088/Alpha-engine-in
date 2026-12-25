"use client";

// Bitcoin from YouTube (25 Dec 2026, the owner, on two tables of the study "142 YouTube strategies on Bitcoin, 500 versions of each": "add this
// strategies for Premium Strategies module, module paper trading"): for each of fifty strategies the version that made the most in the month, and
// the ten that made the most exactly as taught. Their sixty accounts (source btc_youtube, premium-paper-service/btc_youtube.py) show on the live
// board above this; here are the two tables and the rules. Data: ./btcYoutubeData.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { BYT_BEST, BYT_RULES, BYT_TAUGHT } from "./btcYoutubeData";
import { BYT_START } from "./btcYoutubeStart";
import { istTime, rupees } from "./format";

const tone = (x: number) => (x === 0 ? "" : x > 0 ? "up" : "dn");
/** "+94.7%", "−33.7%" */
const pc = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(1)}%`;
const UP2 = BYT_BEST.filter((r) => r[7] > 0).length;
const TAUGHT_UP2 = BYT_TAUGHT.filter((r) => r[5] > 0).length;
const STRATEGIES = Object.keys(BYT_RULES);

function Pct({ x }: { x: number | null }) {
  return x === null ? <td data-sort="">no trade</td> : <td className={tone(x)} data-sort={x}>{pc(x)}</td>;
}

/** Rupees made on Rs 10,00,000 and the same as a percentage. */
function Made({ x }: { x: number }) {
  return <td className={tone(x)} data-sort={x}><b>{rupees(x)}</b>{` (${(x / 10_000).toFixed(1)}%)`}</td>;
}

function Who({ sid, v }: { sid: string; v: number }) {
  return <th scope="row" className="l">{BYT_RULES[sid][0]}<span className="byt-sub">{`BYT-${sid}-V${String(v).padStart(3, "0")}`}</span></th>;
}

export default function BtcYoutube() {
  return (
    <div className="byt" id="btc-youtube-tables">
      <GlassPanel title="Best version of each strategy · last month" note="BTCUSD on Delta Exchange · 25 Nov – 24 Dec 2026 · ₹10,00,000 each at 1x">
        <p className="byt-p">
          {`142 Bitcoin strategies from YouTube were tested, 500 versions of each. These are the 50 that made the most in this month, each with its best version, and below them the study's best ten exactly as taught. All ${BYT_BEST.length + BYT_TAUGHT.length} have a paper account that starts ${istTime(Date.parse(BYT_START) / 1000)} IST.`}
        </p>
        <ul className="byt-notes">
          <li><b>Not proven.</b> {`They were picked after the month was over. Over the last two years only ${UP2} of these ${BYT_BEST.length} versions made money, and ${TAUGHT_UP2} of the ten as taught.`}</li>
          <li><b>One crash made much of it.</b> Bitcoin fell 18.6% in this month. In 37 of the 50, more than half of the profit came from its fall from 3 to 5 December.</li>
          <li><b>Five times the account.</b> After five losing trades in a row, Big-candle follow (A007-2) puts five times the account into a trade until one wins. Most of its ₹9,47,118 came from one such trade.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <div className="byt-scroll">
          <table className="byt-tbl">
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col" className="l">Strategy and account</th>
                <th scope="col">Profit, last month</th>
                <th scope="col">Trades</th>
                <th scope="col">Won</th>
                <th scope="col">As taught, same month</th>
                <th scope="col">This version, last 6 months</th>
                <th scope="col">This version, last 2 years</th>
                <th scope="col" className="l">What the version changes</th>
              </tr>
            </thead>
            <tbody>
              {BYT_BEST.map(([sid, v, made, n, won, taught, six, two, words], i) => (
                <tr key={sid}>
                  <td>{i + 1}</td>
                  <Who sid={sid} v={v} />
                  <Made x={made} />
                  <td>{n}</td>
                  <td data-sort={won}>{won}%</td>
                  <Pct x={taught} />
                  <Pct x={six} />
                  <Pct x={two} />
                  <td className="l w">{words}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </GlassPanel>
      <GlassPanel title="The study's best ten exactly as taught · last month" note="25 Nov – 24 Dec 2026 · ₹10,00,000 each at 1x">
        <div className="byt-scroll">
          <table className="byt-tbl byt-ten">
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col" className="l">Strategy and account</th>
                <th scope="col">Profit, last month</th>
                <th scope="col">Trades</th>
                <th scope="col">Won</th>
                <th scope="col">Last 6 months</th>
                <th scope="col">Last 2 years</th>
              </tr>
            </thead>
            <tbody>
              {BYT_TAUGHT.map(([sid, made, n, won, six, two], i) => (
                <tr key={sid}>
                  <td>{i + 1}</td>
                  <Who sid={sid} v={0} />
                  <Made x={made} />
                  <td>{n}</td>
                  <td data-sort={won}>{won}%</td>
                  <Pct x={six} />
                  <Pct x={two} />
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="byt-cap">
          <b>Corrected: Rejection at a fair value gap (B005-1).</b> The study showed ₹1,12,821 (11.3%) for it, 10 trades, 70% won, and so ranked it 8th. A program error had let it trade price gaps from years ago. Its row here and its paper account use the rule as taught.
        </p>
        <p className="byt-cap">Both tables are after Delta&apos;s fees, slippage and funding, with the whole account in every trade and results reinvested. The six months and the two years also end on 24 Dec 2026.</p>
      </GlassPanel>
      <GlassPanel title="How the strategies trade, as taught" note={`${STRATEGIES.length} strategies · the buys; sells are the mirror image`}>
        <details className="byt-how">
          <summary>Show the rules and the videos</summary>
          <dl className="byt-rules">
            {STRATEGIES.map((sid) => {
              const [name, video, rule] = BYT_RULES[sid];
              return <div key={sid}><dt>{name}<span className="byt-sub">{sid} · <a href={`https://www.youtube.com/watch?v=${video}`} target="_blank" rel="noreferrer">video</a></span></dt><dd>{rule}</dd></div>;
            })}
          </dl>
        </details>
      </GlassPanel>
      <style jsx global>{`
        .byt { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
        .byt-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .byt-notes { margin: 0 0 12px; padding: 0 0 0 16px; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .byt-notes b, .byt-cap b { color: var(--text); }
        .byt-scroll { overflow-x: auto; }
        .byt-tbl { width: 100%; min-width: 1080px; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .byt-tbl.byt-ten { min-width: 720px; }
        .byt-tbl th, .byt-tbl td { text-align: right; padding: 5px 7px; border-bottom: 1px solid var(--panel-border); vertical-align: top; white-space: nowrap; }
        .byt-tbl .l { text-align: left; }
        .byt-tbl td.w { white-space: normal; min-width: 300px; color: var(--text-muted); font-size: 11.5px; line-height: 1.45; }
        .byt-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; white-space: normal; }
        .byt-tbl tbody th { font-weight: 600; white-space: normal; min-width: 200px; }
        .byt-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .byt-sub a { text-decoration: underline; }
        .byt-tbl td.up { color: var(--gain); }
        .byt-tbl td.dn { color: var(--loss); }
        .byt-how summary { cursor: pointer; font-size: 12.5px; font-weight: 600; }
        .byt-rules { margin: 10px 0 0; font-size: 12px; line-height: 1.55; }
        .byt-rules > div { display: grid; grid-template-columns: 220px minmax(0, 1fr); gap: 12px; padding: 7px 0; border-bottom: 1px solid var(--panel-border); }
        .byt-rules dt { font-weight: 600; }
        .byt-rules dd { margin: 0; color: var(--text-muted); }
        .byt-cap { font-size: 11.5px; line-height: 1.55; color: var(--text-muted); margin: 0 0 6px; }
        @media (max-width: 640px) {
          .byt .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .byt .panel-note { white-space: normal; }
          .byt-tbl, .byt-tbl.byt-ten { min-width: 0; }
          .byt-tbl tbody th { min-width: 132px; }
          .byt-rules > div { grid-template-columns: minmax(0, 1fr); gap: 2px; }
        }
      `}</style>
    </div>
  );
}
