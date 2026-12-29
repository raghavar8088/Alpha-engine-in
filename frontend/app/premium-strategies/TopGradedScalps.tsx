"use client";

// Top Graded Strategies: NIFTY Scalping Round 50 (29 Dec 2026, the owner's ask with a picture of this table): the 20 highest-return versions of round 2,000 of the
// NIFTY option search, ₹10,00,000 each. Their paper accounts (source top_graded_scalps, premium-paper-service/top_graded_scalps.py) show on the live board above
// this; here are their backtest, with the years the search never saw beside the two it was made on, and their rules. Data: ./topGradedScalpsData.ts.
// Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { sign } from "./format";
import { TGS_LIST, TGS_VERSIONS, type TgsRow } from "./topGradedScalpsData";

const CAPITAL = 1_000_000;
const num = (v: number, dp = 0) => v.toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp });
/** Per cent grouped as on the board above and in the owner's table: +328,061%. */
const pc = (v: number, dp = 1) => `${sign(v)}${Math.abs(v).toLocaleString("en-US", { minimumFractionDigits: dp, maximumFractionDigits: dp })}%`;
/** A return on ₹10,00,000 in rupees, in words: +₹328 crore, −₹9.99 lakh. */
const money = (ret: number) => {
  const r = Math.abs(ret / 100) * CAPITAL;
  return `${sign(ret)}₹${r >= 1e7 ? `${num(r / 1e7)} crore` : `${num(r / 1e5, 2)} lakh`}`;
};
const share = (won: number, of: number) => Math.round((100 * won) / of);
const tone = (x: number) => (x > 0 ? "up" : x < 0 ? "dn" : "");

const LOST = TGS_LIST.filter((r) => r.unseen.ret < 0);
const KEPT = TGS_LIST.reduce((a, r) => (r.unseen.ret > a.unseen.ret ? r : a));      // the one that ended them in profit
const SMALLER = TGS_LIST.filter((r) => r.share < 100).map((r) => `${r.id} ${r.share}%`);

function Row({ r }: { r: TgsRow }) {
  return (
    <tr>
      <th scope="row" className="l tgr-name">{r.id}<span className="tgr-title">{r.name}</span></th>
      <td className={tone(r.two.ret)} data-sort={r.two.ret}><b>{money(r.two.ret)}</b><span>{pc(r.two.ret, 0)}</span><span className="tgr-sub">average month {pc(r.two.avgMonth)}</span></td>
      <td className="dn" data-sort={r.two.fall}>{Math.round(r.two.fall)}%</td>
      <td data-sort={r.two.trades}>{r.two.trades}</td>
      <td data-sort={r.two.won / r.two.trades}>{share(r.two.won, r.two.trades)}%<span className="tgr-sub">{r.two.won} of {r.two.trades}</span></td>
      <td className={tone(r.unseen.ret)} data-sort={r.unseen.ret}><b>{money(r.unseen.ret)}</b><span>{pc(r.unseen.ret)}</span><span className="tgr-sub">{r.unseen.trades} trades, {share(r.unseen.won, r.unseen.trades)}% won</span></td>
      <td className="l tgr-rule">
        <details>
          <summary aria-label={`Rules of ${r.id}`}>Rules<span className="tgr-of">{` of ${r.id}`}</span></summary>
          <dl>
            <dt>Signal</dt><dd>{r.signal}</dd>
            <dt>Buys</dt><dd>{r.buys}, this week’s expiry, {r.share === 100 ? "with the whole account" : `with ${r.share}% of the account`}</dd>
            <dt>Sells</dt><dd>{r.sells}</dd>
            <dt>Time</dt><dd>{r.time}</dd>
            <dt>Only if</dt><dd><ul>{r.needs.map((x) => <li key={x}>{x}</li>)}</ul></dd>
          </dl>
        </details>
      </td>
    </tr>
  );
}

export default function TopGradedScalps() {
  return (
    <div className="tgr" id="top-graded-scalps">
      <GlassPanel title="Top Graded Strategies: NIFTY Scalping Round 50 · backtest and rules" note="real 1-minute NIFTY option prices · buying only · whole lots of 65 · after charges">
        <p className="tgr-intro">
          {`These are the ${TGS_LIST.length} highest-return versions of round 2,000 of the NIFTY option search, which tried ${num(TGS_VERSIONS / 1e7)} crore (${num(TGS_VERSIONS / 1e6)} million) versions on 24 Dec 2024 to 24 Dec 2026. Each account starts with ₹10,00,000, puts the whole account into every trade and reinvests its profit. Three put in less: ${SMALLER.join(", ")}.`}
        </p>
        <p className="tgr-warn">
          <b>Not proven.</b> {`On the years the search had not seen (Aug 2020 to Dec 2024) ${LOST.length} of the ${TGS_LIST.length} lost almost everything, ${pc(Math.max(...LOST.map((r) => r.unseen.ret)))} to ${pc(Math.min(...LOST.map((r) => r.unseen.ret)))}. Only `}<span className="tgr-nb">{KEPT.id}</span>{" ended in profit, "}<span className="tgr-nb">{money(KEPT.unseen.ret)}</span>{` (${pc(KEPT.unseen.ret)}), and it lost in ${KEPT.unseen.years.filter((y) => y < 0).length} of those ${KEPT.unseen.years.length} years.`}
        </p>
        <p className="tgr-intro">
          {"They trade live on paper from Wed 30 Dec 2026, 9:15 IST. Nothing before that is filled in, and no real orders are placed."}
        </p>
        <div className="tgr-scroll">
          <table className="tgr-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Strategy</th>
                <th scope="col">Return in 2 years (backtest)</th>
                <th scope="col">Worst fall</th>
                <th scope="col">Trades</th>
                <th scope="col">Trades won</th>
                <th scope="col">Unseen years: Aug 2020 to Dec 2024</th>
                <th scope="col" className="l tgr-rule">How it trades<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>{TGS_LIST.map((r) => <Row key={r.id} r={r} />)}</tbody>
          </table>
        </div>
        <p className="tgr-cap">
          {"The backtest used 1-minute candles of NIFTY’s weekly options: bought and sold at the next minute’s opening price with half a usual bid/ask gap, Angel One’s charges included. A trade is at most a tenth of what the option traded in the 5 minutes before. The crores come from putting a growing account into every trade. The average month is the plain average of the 25 months. On paper a buy pays the recorded ask; a sale gets the recorded bid, or the target’s price once it is reached."}
        </p>
        <p className="tgr-cap">
          {"Each name is that of the strategy the search started from. The search has changed the rules since, so go by the rules, not by the name. Points and option prices in the rules are for NIFTY at 25,000 and move with it; a stop in points is left out when the option costs less than that, and in TGR-04, TGR-08 and TGR-19 the target with it. The first ten also trade in Top 10 NIFTY Strategies, with ₹50,000 each."}
        </p>
      </GlassPanel>
      <style jsx global>{`
        .tgr { display: grid; grid-template-columns: minmax(0, 1fr); }
        .tgr-intro, .tgr-warn { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 10px; max-width: 980px; }
        .tgr-warn { padding: 10px 12px; border-left: 3px solid var(--loss); background: var(--loss-dim); border-radius: 8px; color: var(--text); }
        .tgr-nb { white-space: nowrap; }
        .tgr-scroll { overflow-x: auto; margin-top: 14px; }
        .tgr-tbl { width: 100%; min-width: 960px; border-collapse: collapse; font-size: 12px; line-height: 1.45; font-variant-numeric: tabular-nums; }
        .tgr-tbl th, .tgr-tbl td { text-align: right; padding: 7px 10px; border-bottom: 1px solid var(--panel-border); vertical-align: top; white-space: nowrap; }
        .tgr-tbl .l { text-align: left; }
        .tgr-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; white-space: normal; }
        .tgr-tbl tbody th { font-weight: 600; }
        .tgr-tbl .tgr-name { white-space: normal; min-width: 200px; max-width: 280px; }
        .tgr-title { display: block; font-weight: 400; }
        .tgr-tbl td > span { display: block; }
        .tgr-tbl .tgr-sub { font-size: 10.5px; color: var(--text-muted); }
        .tgr-tbl td.up { color: var(--gain); }
        .tgr-tbl td.dn { color: var(--loss); }
        .tgr-tbl .tgr-rule { width: 42%; white-space: normal; }
        .tgr-rule summary { cursor: pointer; font-weight: 700; color: var(--purple); }
        .tgr-rule .tgr-of { display: none; }
        .tgr-rule dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 5px 10px; margin: 8px 0 4px; line-height: 1.5; }
        .tgr-rule dt { font-weight: 700; color: var(--text); }
        .tgr-rule dd { margin: 0; color: var(--text-muted); }
        .tgr-rule ul { margin: 0; padding-left: 15px; }
        .tgr-tbl [hidden] { display: none; }
        .tgr-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 10px 0 0; max-width: 980px; }
        @media (max-width: 640px) {
          .tgr .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .tgr .panel-note { white-space: normal; }
          .tgr-tbl { min-width: 0; }
          /* scrolled to the end, a strategy's rules fill the screen: its number beside the word, each label above its text */
          .tgr-tbl .tgr-rule { min-width: 292px; }
          .tgr-rule .tgr-of { display: inline; }
          .tgr-rule dl { grid-template-columns: minmax(0, 1fr); gap: 0; }
          .tgr-rule dd { margin-bottom: 7px; }
        }
      `}</style>
    </div>
  );
}
