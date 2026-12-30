"use client";

// Top Grade 20 Strategies of 2,850 Rounds: NIFTY 50 Option Buying (30 Dec 2026, the owner's ask): the 20 highest-return versions of round 2,850 of the NIFTY
// option search, ₹10,00,000 each. Their paper accounts (source top_grade_2850, premium-paper-service/top_grade_2850.py) show on the live board above this; here
// are their backtest, with the years the search never saw beside the two it was made on, and their rules. 19 of them are the same rules as in the set of round
// 2,750 (TopGrade2750.tsx). Data: ./topGrade2850Data.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { sign } from "./format";
import { R28_LIST, R28_VERSIONS, type R28Row } from "./topGrade2850Data";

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

const TRIED = R28_LIST.flatMap((r) => (r.unseen ? [{ id: r.id, ...r.unseen }] : []));      // the ones that were run on the unseen years
const LOST = TRIED.filter((r) => r.ret < 0);
const KEPT = TRIED.reduce((a, r) => (r.ret > a.ret ? r : a));      // the one that ended them in profit
const NEW = R28_LIST.filter((r) => !r.same).map((r) => r.id);
const SMALLER = R28_LIST.filter((r) => r.share < 100).map((r) => `${r.id} ${r.share}%`);

function Row({ r }: { r: R28Row }) {
  return (
    <tr>
      <th scope="row" className="l r28-name">{r.id}<span className="r28-title">{r.name}</span><span className="r28-same">{r.same ? `same rule as ${r.same}` : "new version"}</span></th>
      <td className={tone(r.two.ret)} data-sort={r.two.ret}><b>{money(r.two.ret)}</b><span>{pc(r.two.ret, 0)}</span><span className="r28-sub">average month {pc(r.two.avgMonth)}</span></td>
      <td className="dn" data-sort={r.two.fall}>{Math.round(r.two.fall)}%</td>
      <td data-sort={r.two.trades}>{r.two.trades}</td>
      <td data-sort={r.two.won / r.two.trades}>{share(r.two.won, r.two.trades)}%<span className="r28-sub">{r.two.won} of {r.two.trades}</span></td>
      {r.unseen
        ? <td className={tone(r.unseen.ret)} data-sort={r.unseen.ret}><b>{money(r.unseen.ret)}</b><span>{pc(r.unseen.ret)}</span><span className="r28-sub">{r.unseen.trades} trades, {share(r.unseen.won, r.unseen.trades)}% won</span></td>
        : <td data-sort={-1000}>Not tested<span className="r28-sub">on those years</span></td>}
      <td className="l r28-rule">
        <details>
          <summary aria-label={`Rules of ${r.id}`}>Rules<span className="r28-of">{` of ${r.id}`}</span></summary>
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

export default function TopGrade2850() {
  return (
    <div className="r28" id="top-grade-2850">
      <GlassPanel title="Top Grade 20 Strategies of 2,850 Rounds: NIFTY 50 Option Buying · backtest and rules" note="real 1-minute NIFTY option prices · buying only · whole lots of 65 · after charges">
        <p className="r28-intro">
          {`These are the ${R28_LIST.length} highest-return versions of round 2,850 of the NIFTY option search, which tried ${num(R28_VERSIONS / 1e7, 2)} crore (${num(R28_VERSIONS / 1e6, 1)} million) versions on 24 Dec 2024 to 24 Dec 2026. Each account starts with ₹10,00,000, puts the whole account into every trade and reinvests its profit. Two put in less: ${SMALLER.join(", ")}.`}
        </p>
        <p className="r28-intro">
          {`${R28_LIST.length - NEW.length} of them are the same rules as in Top Grade 20 Strategies of 2,750 Rounds, because rounds 2,751 to 2,850 found nothing better for them: they make the same trades there and here. New is ${NEW.join(", ")}. R2850-01 has no stop.`}
        </p>
        <p className="r28-warn">
          <b>Not proven.</b> {`On the years the search had not seen (Aug 2020 to Dec 2024) ${LOST.length} of the ${TRIED.length} tested ones lost almost everything, ${pc(Math.max(...LOST.map((r) => r.ret)))} to ${pc(Math.min(...LOST.map((r) => r.ret)))}. Only `}<span className="r28-nb">{KEPT.id}</span>{" ended in profit, "}<span className="r28-nb">{money(KEPT.ret)}</span>{` (${pc(KEPT.ret)}), and it lost in ${KEPT.years.filter((y) => y < 0).length} of those ${KEPT.years.length} years. The other ${R28_LIST.length - TRIED.length} were not tested on those years.`}
        </p>
        <p className="r28-intro">
          {"They trade live on paper from Wed 30 Dec 2026, 9:15 IST. Nothing before that is filled in, and no real orders are placed."}
        </p>
        <div className="r28-scroll">
          <table className="r28-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Strategy</th>
                <th scope="col">Return in 2 years (backtest)</th>
                <th scope="col">Worst fall</th>
                <th scope="col">Trades</th>
                <th scope="col">Trades won</th>
                <th scope="col">Unseen years: Aug 2020 to Dec 2024</th>
                <th scope="col" className="l r28-rule">How it trades<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>{R28_LIST.map((r) => <Row key={r.id} r={r} />)}</tbody>
          </table>
        </div>
        <p className="r28-cap">
          {"The backtest used 1-minute candles of NIFTY’s weekly options: bought and sold at the next minute’s opening price with half a usual bid/ask gap, Angel One’s charges included. A trade is at most a tenth of what the option traded in the 5 minutes before. The crores come from putting a growing account into every trade. The average month is the plain average of the 25 months. On paper a buy pays the recorded ask; a sale gets the recorded bid, or the target’s price once it is reached."}
        </p>
        <p className="r28-cap">
          {"Each name is that of the strategy the search started from. The search has changed the rules since, so go by the rules, not by the name. Points and option prices in the rules are for NIFTY at 25,000 and move with it; a stop in points is left out when the option costs less than that, and in R2850-06, R2850-10 and R2850-14 the target with it. R2850-02 to R2850-04 and R2850-06 to R2850-12 also trade in Top 10 NIFTY Strategies, with ₹50,000 each."}
        </p>
      </GlassPanel>
      <style jsx global>{`
        .r28 { display: grid; grid-template-columns: minmax(0, 1fr); }
        .r28-intro, .r28-warn { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 20px 10px; max-width: 980px; }
        .r28 .panel-head + .r28-intro { margin-top: 14px; }
        .r28-warn { padding: 10px 12px; border-left: 3px solid var(--loss); background: var(--loss-dim); border-radius: 8px; color: var(--text); }
        .r28-nb { white-space: nowrap; }
        .r28-scroll { overflow-x: auto; margin-top: 14px; }
        .r28-tbl { width: 100%; min-width: 960px; border-collapse: collapse; font-size: 12px; line-height: 1.45; font-variant-numeric: tabular-nums; }
        .r28-tbl th, .r28-tbl td { text-align: right; padding: 7px 10px; border-bottom: 1px solid var(--panel-border); vertical-align: top; white-space: nowrap; }
        .r28-tbl .l { text-align: left; }
        .r28-tbl th:first-child { padding-left: 20px; }
        .r28-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; white-space: normal; }
        .r28-tbl tbody th { font-weight: 600; }
        .r28-tbl .r28-name { white-space: normal; min-width: 200px; max-width: 280px; }
        .r28-title { display: block; font-weight: 400; }
        .r28-same { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .r28-tbl td > span { display: block; }
        .r28-tbl .r28-sub { font-size: 10.5px; color: var(--text-muted); }
        .r28-tbl td.up { color: var(--gain); }
        .r28-tbl td.dn { color: var(--loss); }
        .r28-tbl .r28-rule { width: 42%; white-space: normal; }
        .r28-rule summary { cursor: pointer; font-weight: 700; color: var(--purple); }
        .r28-rule .r28-of { display: none; }
        .r28-rule dl { display: grid; grid-template-columns: max-content minmax(0, 1fr); gap: 5px 10px; margin: 8px 0 4px; line-height: 1.5; }
        .r28-rule dt { font-weight: 700; color: var(--text); }
        .r28-rule dd { margin: 0; color: var(--text-muted); }
        .r28-rule ul { margin: 0; padding-left: 15px; }
        .r28-tbl [hidden] { display: none; }
        .r28-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 10px 20px 0; max-width: 980px; }
        .r28-cap + .r28-cap { margin-bottom: 16px; }
        @media (max-width: 640px) {
          .r28 .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .r28 .panel-note { white-space: normal; }
          .r28-tbl { min-width: 0; }
          /* scrolled to the end, a strategy's rules fill the screen: its number beside the word, each label above its text */
          .r28-tbl .r28-rule { min-width: 292px; }
          .r28-rule .r28-of { display: inline; }
          .r28-rule dl { grid-template-columns: minmax(0, 1fr); gap: 0; }
          .r28-rule dd { margin-bottom: 7px; }
        }
      `}</style>
    </div>
  );
}
