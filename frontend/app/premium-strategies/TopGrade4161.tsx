"use client";

// Top Grade 20 Strategies of 4,161 Rounds: NIFTY 50 Option Buying (30 Dec 2026, the owner's ask): the 20 highest-return versions of round 4,161 of the NIFTY
// option search, ₹10,00,000 each. Their paper accounts (source top_grade_4161, premium-paper-service/top_grade_4161.py) show on the live board above this; here
// are their backtest, with the years the search never saw beside the two it was made on, and their rules. 19 of them are the same rules as in the set of round
// 4,000 (TopGrade4000.tsx). Data: ./topGrade4161Data.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { sign } from "./format";
import { R41_LIST, R41_VERSIONS, type R41Row } from "./topGrade4161Data";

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

const TRIED = R41_LIST.flatMap((r) => (r.unseen ? [{ id: r.id, ...r.unseen }] : []));      // the ones that were run on the unseen years
const LOST = TRIED.filter((r) => r.ret < 0);
const KEPT = TRIED.reduce((a, r) => (r.ret > a.ret ? r : a));      // the one that ended them in profit
const NEW = R41_LIST.filter((r) => !r.same).map((r) => r.id);
const SMALLER = R41_LIST.filter((r) => r.share < 100).map((r) => `${r.id} ${r.share}%`);

function Row({ r }: { r: R41Row }) {
  return (
    <tr>
      <th scope="row" className="l r41-name">{r.id}<span className="r41-title">{r.name}</span><span className="r41-same">{r.same ? `same rule as ${r.same}` : "new version"}</span></th>
      <td className={tone(r.two.ret)} data-sort={r.two.ret}><b>{money(r.two.ret)}</b><span>{pc(r.two.ret, 0)}</span><span className="r41-sub">average month {pc(r.two.avgMonth)}</span></td>
      <td className="dn" data-sort={r.two.fall}>{Math.round(r.two.fall)}%</td>
      <td data-sort={r.two.trades}>{r.two.trades}</td>
      <td data-sort={r.two.won / r.two.trades}>{share(r.two.won, r.two.trades)}%<span className="r41-sub">{r.two.won} of {r.two.trades}</span></td>
      {r.unseen
        ? <td className={tone(r.unseen.ret)} data-sort={r.unseen.ret}><b>{money(r.unseen.ret)}</b><span>{pc(r.unseen.ret)}</span><span className="r41-sub">{r.unseen.trades} trades, {share(r.unseen.won, r.unseen.trades)}% won</span></td>
        : <td data-sort={-1000}>Not tested<span className="r41-sub">on those years</span></td>}
      <td className="l r41-rule">
        <details>
          <summary aria-label={`Rules of ${r.id}`}>Rules<span className="r41-of">{` of ${r.id}`}</span></summary>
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

export default function TopGrade4161() {
  return (
    <div className="r41" id="top-grade-4161">
      <GlassPanel title="Top Grade 20 Strategies of 4,161 Rounds: NIFTY 50 Option Buying · backtest and rules" note="real 1-minute NIFTY option prices · buying only · whole lots of 65 · after charges">
        <p className="r41-intro">
          {`These are the ${R41_LIST.length} highest-return versions of round 4,161 of the NIFTY option search, which tried ${num(R41_VERSIONS / 1e7, 2)} crore (${num(R41_VERSIONS / 1e6, 1)} million) versions on 24 Dec 2024 to 24 Dec 2026. Each account starts with ₹10,00,000, puts the whole account into every trade and reinvests its profit. Two put in less: ${SMALLER.join(", ")}.`}
        </p>
        <p className="r41-intro">
          {`${R41_LIST.length - NEW.length} of them are the same rules as in Top Grade 20 Strategies of 4,000 Rounds, because rounds 4,001 to 4,161 found nothing better for them: they make the same trades there and here. New is ${NEW.join(" and ")}: it buys at the same signals as R4000-01, but its stop is 75% below the buying price and it has no profit target.`}
        </p>
        <p className="r41-warn">
          <b>Not proven.</b> {`On the years the search had not seen (Aug 2020 to Dec 2024) ${LOST.length} of the ${TRIED.length} tested ones lost almost everything, ${pc(Math.max(...LOST.map((r) => r.ret)))} to ${pc(Math.min(...LOST.map((r) => r.ret)))}. Only `}<span className="r41-nb">{KEPT.id}</span>{" ended in profit, "}<span className="r41-nb">{money(KEPT.ret)}</span>{` (${pc(KEPT.ret)}), and it lost in ${KEPT.years.filter((y) => y < 0).length} of those ${KEPT.years.length} years. The other ${R41_LIST.length - TRIED.length} were not tested on those years.`}
        </p>
        <p className="r41-intro">
          {"They trade live on paper from Thu 31 Dec 2026, 9:15 IST. Nothing before that is filled in, and no real orders are placed."}
        </p>
        <div className="r41-scroll">
          <table className="r41-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Strategy</th>
                <th scope="col">Return in 2 years (backtest)</th>
                <th scope="col">Worst fall</th>
                <th scope="col">Trades</th>
                <th scope="col">Trades won</th>
                <th scope="col">Unseen years: Aug 2020 to Dec 2024</th>
                <th scope="col" className="l r41-rule">How it trades<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>{R41_LIST.map((r) => <Row key={r.id} r={r} />)}</tbody>
          </table>
        </div>
        <p className="r41-cap">
          {"The backtest used 1-minute candles of NIFTY’s weekly options: bought and sold at the next minute’s opening price with half a usual bid/ask gap, Angel One’s charges included. A trade is at most a tenth of what the option traded in the 5 minutes before. The crores come from putting a growing account into every trade. The average month is the plain average of the 25 months. On paper a buy pays the recorded ask; a sale gets the recorded bid, or the target’s price once it is reached."}
        </p>
        <p className="r41-cap">
          {"Each name is that of the strategy the search started from. The search has changed the rules since, so go by the rules, not by the name. Points and option prices in the rules are for NIFTY at 25,000 and move with it; a stop in points is left out when the option costs less than that, and in R4161-06, R4161-10 and R4161-14 the target with it. R4161-03 to R4161-11 also trade in Top 10 NIFTY Strategies, with ₹50,000 each."}
        </p>
      </GlassPanel>
      <style jsx global>{`
        .r41 { display: grid; grid-template-columns: minmax(0, 1fr); }
        .r41-intro, .r41-warn { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 20px 10px; max-width: 980px; }
        .r41 .panel-head + .r41-intro { margin-top: 14px; }
        .r41-warn { padding: 10px 12px; border-left: 3px solid var(--loss); background: var(--loss-dim); border-radius: 8px; color: var(--text); }
        .r41-nb { white-space: nowrap; }
        .r41-scroll { overflow-x: auto; margin-top: 14px; }
        .r41-tbl { width: 100%; min-width: 960px; border-collapse: collapse; font-size: 12px; line-height: 1.45; font-variant-numeric: tabular-nums; }
        .r41-tbl th, .r41-tbl td { text-align: right; padding: 7px 10px; border-bottom: 1px solid var(--panel-border); vertical-align: top; white-space: nowrap; }
        .r41-tbl .l { text-align: left; }
        .r41-tbl th:first-child { padding-left: 20px; }
        .r41-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; white-space: normal; }
        .r41-tbl tbody th { font-weight: 600; }
        .r41-tbl .r41-name { white-space: normal; min-width: 200px; max-width: 280px; }
        .r41-title { display: block; font-weight: 400; }
        .r41-same { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .r41-tbl td > span { display: block; }
        .r41-tbl .r41-sub { font-size: 10.5px; color: var(--text-muted); }
        .r41-tbl td.up { color: var(--gain); }
        .r41-tbl td.dn { color: var(--loss); }
        .r41-tbl .r41-rule { width: 42%; white-space: normal; }
        .r41-rule summary { cursor: pointer; font-weight: 700; color: var(--purple); }
        .r41-rule .r41-of { display: none; }
        .r41-rule dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 5px 10px; margin: 8px 0 4px; line-height: 1.5; }
        .r41-rule dt { font-weight: 700; color: var(--text); }
        .r41-rule dd { margin: 0; color: var(--text-muted); }
        .r41-rule ul { margin: 0; padding-left: 15px; }
        .r41-tbl [hidden] { display: none; }
        .r41-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 10px 20px 0; max-width: 980px; }
        .r41-cap + .r41-cap { margin-bottom: 16px; }
        @media (max-width: 640px) {
          .r41 .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .r41 .panel-note { white-space: normal; }
          .r41-tbl { min-width: 0; }
          /* scrolled to the end, a strategy's rules fill the screen: its number beside the word, each label above its text */
          .r41-tbl .r41-rule { min-width: 292px; }
          .r41-rule .r41-of { display: inline; }
          .r41-rule dl { grid-template-columns: minmax(0, 1fr); gap: 0; }
          .r41-rule dd { margin-bottom: 7px; }
        }
      `}</style>
    </div>
  );
}
