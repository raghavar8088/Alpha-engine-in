"use client";

// Top Grade 20 Strategies of 2,500 Rounds: NIFTY 50 Option Buying (29 Dec 2026, the owner's ask): the 20 highest-return versions of round 2,500 of the NIFTY
// option search, ₹10,00,000 each. Their paper accounts (source top_grade_2500, premium-paper-service/top_grade_2500.py) show on the live board above this; here
// are their backtest, with the years the search never saw beside the two it was made on, and their rules. 17 of them are the same rules as TGR-01 to TGR-17
// (TopGradedScalps.tsx). Data: ./topGrade2500Data.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { sign } from "./format";
import { R25_LIST, R25_VERSIONS, type R25Row } from "./topGrade2500Data";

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

const TRIED = R25_LIST.flatMap((r) => (r.unseen ? [{ id: r.id, ...r.unseen }] : []));      // the ones that were run on the unseen years
const LOST = TRIED.filter((r) => r.ret < 0);
const KEPT = TRIED.reduce((a, r) => (r.ret > a.ret ? r : a));      // the one that ended them in profit
const NEW = R25_LIST.filter((r) => !r.same).map((r) => r.id);
const SMALLER = R25_LIST.filter((r) => r.share < 100).map((r) => `${r.id} ${r.share}%`);

function Row({ r }: { r: R25Row }) {
  return (
    <tr>
      <th scope="row" className="l r25-name">{r.id}<span className="r25-title">{r.name}</span><span className="r25-same">{r.same ? `same rule as ${r.same}` : "new version"}</span></th>
      <td className={tone(r.two.ret)} data-sort={r.two.ret}><b>{money(r.two.ret)}</b><span>{pc(r.two.ret, 0)}</span><span className="r25-sub">average month {pc(r.two.avgMonth)}</span></td>
      <td className="dn" data-sort={r.two.fall}>{Math.round(r.two.fall)}%</td>
      <td data-sort={r.two.trades}>{r.two.trades}</td>
      <td data-sort={r.two.won / r.two.trades}>{share(r.two.won, r.two.trades)}%<span className="r25-sub">{r.two.won} of {r.two.trades}</span></td>
      {r.unseen
        ? <td className={tone(r.unseen.ret)} data-sort={r.unseen.ret}><b>{money(r.unseen.ret)}</b><span>{pc(r.unseen.ret)}</span><span className="r25-sub">{r.unseen.trades} trades, {share(r.unseen.won, r.unseen.trades)}% won</span></td>
        : <td data-sort={-1000}>Not tested<span className="r25-sub">new version</span></td>}
      <td className="l r25-rule">
        <details>
          <summary aria-label={`Rules of ${r.id}`}>Rules<span className="r25-of">{` of ${r.id}`}</span></summary>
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

export default function TopGrade2500() {
  return (
    <div className="r25" id="top-grade-2500">
      <GlassPanel title="Top Grade 20 Strategies of 2,500 Rounds: NIFTY 50 Option Buying · backtest and rules" note="real 1-minute NIFTY option prices · buying only · whole lots of 65 · after charges">
        <p className="r25-intro">
          {`These are the ${R25_LIST.length} highest-return versions of round 2,500 of the NIFTY option search, which tried ${num(R25_VERSIONS / 1e7, 1)} crore (${num(R25_VERSIONS / 1e6)} million) versions on 24 Dec 2024 to 24 Dec 2026. Each account starts with ₹10,00,000, puts the whole account into every trade and reinvests its profit. Three put in less: ${SMALLER.join(", ")}.`}
        </p>
        <p className="r25-intro">
          {`${R25_LIST.length - NEW.length} of them are the same rules as in Top Graded Strategies (TGR-01 to TGR-17), because rounds 2,001 to 2,500 found nothing better for them: they make the same trades there and here. New are ${NEW.slice(0, -1).join(", ")} and ${NEW[NEW.length - 1]}.`}
        </p>
        <p className="r25-warn">
          <b>Not proven.</b> {`On the years the search had not seen (Aug 2020 to Dec 2024) ${LOST.length} of the ${TRIED.length} tested ones lost almost everything, ${pc(Math.max(...LOST.map((r) => r.ret)))} to ${pc(Math.min(...LOST.map((r) => r.ret)))}. Only `}<span className="r25-nb">{KEPT.id}</span>{" ended in profit, "}<span className="r25-nb">{money(KEPT.ret)}</span>{` (${pc(KEPT.ret)}), and it lost in ${KEPT.years.filter((y) => y < 0).length} of those ${KEPT.years.length} years. The ${NEW.length} new versions were not tested on those years.`}
        </p>
        <p className="r25-intro">
          {"They trade live on paper from Wed 30 Dec 2026, 9:15 IST. Nothing before that is filled in, and no real orders are placed."}
        </p>
        <div className="r25-scroll">
          <table className="r25-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Strategy</th>
                <th scope="col">Return in 2 years (backtest)</th>
                <th scope="col">Worst fall</th>
                <th scope="col">Trades</th>
                <th scope="col">Trades won</th>
                <th scope="col">Unseen years: Aug 2020 to Dec 2024</th>
                <th scope="col" className="l r25-rule">How it trades<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>{R25_LIST.map((r) => <Row key={r.id} r={r} />)}</tbody>
          </table>
        </div>
        <p className="r25-cap">
          {"The backtest used 1-minute candles of NIFTY’s weekly options: bought and sold at the next minute’s opening price with half a usual bid/ask gap, Angel One’s charges included. A trade is at most a tenth of what the option traded in the 5 minutes before. The crores come from putting a growing account into every trade. The average month is the plain average of the 25 months. On paper a buy pays the recorded ask; a sale gets the recorded bid, or the target’s price once it is reached."}
        </p>
        <p className="r25-cap">
          {"Each name is that of the strategy the search started from. The search has changed the rules since, so go by the rules, not by the name. Points and option prices in the rules are for NIFTY at 25,000 and move with it; a stop in points is left out when the option costs less than that, and in R2500-04, R2500-08 and R2500-12 the target with it. The first ten also trade in Top 10 NIFTY Strategies, with ₹50,000 each."}
        </p>
      </GlassPanel>
      <style jsx global>{`
        .r25 { display: grid; grid-template-columns: minmax(0, 1fr); }
        .r25-intro, .r25-warn { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 20px 10px; max-width: 980px; }
        .r25 .panel-head + .r25-intro { margin-top: 14px; }
        .r25-warn { padding: 10px 12px; border-left: 3px solid var(--loss); background: var(--loss-dim); border-radius: 8px; color: var(--text); }
        .r25-nb { white-space: nowrap; }
        .r25-scroll { overflow-x: auto; margin-top: 14px; }
        .r25-tbl { width: 100%; min-width: 960px; border-collapse: collapse; font-size: 12px; line-height: 1.45; font-variant-numeric: tabular-nums; }
        .r25-tbl th, .r25-tbl td { text-align: right; padding: 7px 10px; border-bottom: 1px solid var(--panel-border); vertical-align: top; white-space: nowrap; }
        .r25-tbl .l { text-align: left; }
        .r25-tbl th:first-child { padding-left: 20px; }
        .r25-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; white-space: normal; }
        .r25-tbl tbody th { font-weight: 600; }
        .r25-tbl .r25-name { white-space: normal; min-width: 200px; max-width: 280px; }
        .r25-title { display: block; font-weight: 400; }
        .r25-same { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .r25-tbl td > span { display: block; }
        .r25-tbl .r25-sub { font-size: 10.5px; color: var(--text-muted); }
        .r25-tbl td.up { color: var(--gain); }
        .r25-tbl td.dn { color: var(--loss); }
        .r25-tbl .r25-rule { width: 42%; white-space: normal; }
        .r25-rule summary { cursor: pointer; font-weight: 700; color: var(--purple); }
        .r25-rule .r25-of { display: none; }
        .r25-rule dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 5px 10px; margin: 8px 0 4px; line-height: 1.5; }
        .r25-rule dt { font-weight: 700; color: var(--text); }
        .r25-rule dd { margin: 0; color: var(--text-muted); }
        .r25-rule ul { margin: 0; padding-left: 15px; }
        .r25-tbl [hidden] { display: none; }
        .r25-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 10px 20px 0; max-width: 980px; }
        .r25-cap + .r25-cap { margin-bottom: 16px; }
        @media (max-width: 640px) {
          .r25 .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .r25 .panel-note { white-space: normal; }
          .r25-tbl { min-width: 0; }
          /* scrolled to the end, a strategy's rules fill the screen: its number beside the word, each label above its text */
          .r25-tbl .r25-rule { min-width: 292px; }
          .r25-rule .r25-of { display: inline; }
          .r25-rule dl { grid-template-columns: minmax(0, 1fr); gap: 0; }
          .r25-rule dd { margin-bottom: 7px; }
        }
      `}</style>
    </div>
  );
}
