"use client";

// NIFTY Round 1000 Top 20 and NIFTY Round 1900 Top 20 (29 Dec 2026, the owner: "at 1000 rounds top 20 strategies and 1900 rounds top 20 strategies into paper
// trading in the premium strategies module"): the highest-return strategies after two rounds of the 2,000-round same-day NIFTY option search. Their paper
// accounts (sources nifty_round1000 and nifty_round1900, premium-paper-service/nifty_rounds.py) show on the live board above this; here are their
// backtest, with the years the search never saw beside the years it was made on, and their rules. Data: ./niftyRoundsData.ts. Paper only: nothing
// here can place an order.
import { useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { inr, istTime } from "./format";
import { ROUND_LIST, ROUND_VERSIONS, type RoundNo, type RoundRow } from "./niftyRoundsData";
import { ROUNDS_START } from "./niftyRoundsStart";

const IN = new Intl.NumberFormat("en-IN");
const tone = (x: number) => (x > 0 ? "up" : x < 0 ? "dn" : "");
const sign = (x: number) => (x > 0 ? "+" : x < 0 ? "−" : "");
const fixed = (x: number, d: number) => Math.abs(x).toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d });
/** Per cent: whole numbers once they are long. */
const pc = (x: number) => `${sign(x)}${fixed(x, Math.abs(x) >= 1000 ? 0 : 1)}%`;
/** Rupees in words once they are long: ₹328.2 crore, ₹53.8 lakh. */
const big = (x: number) => (x >= 1e7 ? `₹${fixed(x / 1e7, 1)} crore` : x >= 1e5 ? `₹${fixed(x / 1e5, 1)} lakh` : `₹${IN.format(Math.round(x))}`);
const words = (r: RoundRow) => [r.id, r.name, r.start, r.waits, r.buys, r.out, r.when, ...r.needs, r.twin ?? "", r.old ?? ""].join(" ").toLowerCase();

function Row({ r }: { r: RoundRow }) {
  const also = [r.twin, r.old].filter(Boolean);
  return (
    <tr>
      <th scope="row" className="l nr-name">
        {r.id}<span className="nr-title">{r.name}</span>
        {also.length > 0 && <span className="nr-sub">same strategy as {also.join(" and ")}</span>}
      </th>
      <td className={`nr-first ${tone(r.two.ret)}`} data-sort={r.two.ret}><b>{pc(r.two.ret)}</b><span className="nr-sub">₹10 lakh became {big(r.two.end)}</span></td>
      <td className={tone(r.two.y1)} data-sort={r.two.y1}>{pc(r.two.y1)}</td>
      <td className={tone(r.two.y2)} data-sort={r.two.y2}>{pc(r.two.y2)}</td>
      <td className={tone(r.two.avgMonth)} data-sort={r.two.avgMonth}>{pc(r.two.avgMonth)}</td>
      <td className="dn" data-sort={-r.two.fall}>−{r.two.fall.toFixed(1)}%</td>
      <td data-sort={r.two.trades}>{r.two.trades}</td>
      <td data-sort={r.two.won}>{r.two.won.toFixed(1)}%</td>
      {r.unseen
        ? <td className={`nr-first ${tone(r.unseen.ret)}`} data-sort={r.unseen.ret}><b>{pc(r.unseen.ret)}</b><span className="nr-sub">₹10 lakh became {big(r.unseen.end)}</span></td>
        : <td className="nr-first" data-sort={-1000}>Not tested</td>}
      <td className="l nr-rule">
        <details>
          <summary>Rules</summary>
          <p><b>Waits for:</b> {r.waits}</p>
          <p><b>Only if:</b> {r.needs.join("; ")}.</p>
          <p><b>Buys:</b> {r.buys}.</p>
          <p><b>Gets out:</b> {r.out}.</p>
          <p><b>When:</b> {r.when}.</p>
          <p><b>Grew from:</b> {r.start}.</p>
        </details>
      </td>
    </tr>
  );
}

export default function NiftyRounds({ round }: { round: RoundNo }) {
  const [find, setFind] = useState("");
  const all = ROUND_LIST[round];
  const list = useMemo(() => {
    const q = find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return all.filter((r) => q.every((w) => words(r).includes(w)));
  }, [all, find]);
  const tried = all.filter((r) => r.unseen);
  const lost = tried.filter((r) => (r.unseen?.ret ?? 0) < 0);
  const gained = tried.filter((r) => (r.unseen?.ret ?? 0) > 0);
  const least = Math.floor(Math.min(...lost.map((r) => Math.abs(r.unseen?.ret ?? 0))));
  const other = round === 1000 ? 1900 : 1000;
  const twins = all.filter((r) => r.twin).length;
  const olds = all.filter((r) => r.old).length;
  return (
    <div className="nr" id="nifty-rounds">
      <GlassPanel title={`NIFTY Round ${round} Top 20 · backtest and rules`} note="real 1-minute NIFTY option prices · buying only, sold the same day · after charges">
        <p className="nr-intro">
          {`The twenty highest-return strategies after round ${IN.format(round)} of the 2,000-round NIFTY option search, counting only the best version of each starting strategy: ${IN.format(ROUND_VERSIONS[round])} versions had been tried on 24 Dec 2024 – 24 Dec 2026. Each starts with ₹10,00,000 and buys an option of this week's expiry with all, three quarters or half of the account. The crores come from putting a growing account into every trade.`}
        </p>
        <p className="nr-warn">
          <b>Not proven.</b> {`They were picked on these same two years. On August 2020 – December 2024, which the search had not seen, ${tried.length === all.length ? `all ${all.length}` : `${tried.length} of the ${all.length}`} were tried once: ${lost.length} lost more than ${least}% of the account${gained.length ? ` and ${gained.map((r) => `${r.id} gained ${pc(r.unseen?.ret ?? 0).replace("+", "")}`).join(", ")}` : ""}.${tried.length < all.length ? ` The other ${all.length - tried.length} were never tried there.` : ""} Only the paper trades from now on test them.`}
        </p>
        <p className="nr-intro">
          {`${twins} of these 20 are also in Round ${other} Top 20, so the two lists hold ${2 * all.length - twins} different strategies. ${olds} are also in Top 10 NIFTY Strategies (R2K, ₹50,000 each), which stay as they are.`}
        </p>
        <div className="nr-tools">
          <label>Search<input type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder="Name, number or rule" /></label>
          <span role="status">{`${list.length} of ${all.length}`}</span>
        </div>
        <div className="nr-scroll">
          <table className="nr-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Strategy</th>
                <th scope="col" className="nr-first">Return in 2 years, searched</th>
                <th scope="col">Year 1</th>
                <th scope="col">Year 2</th>
                <th scope="col">Average month</th>
                <th scope="col">Worst fall</th>
                <th scope="col">Trades</th>
                <th scope="col">Won</th>
                <th scope="col" className="nr-first">Aug 2020 – Dec 2024, not seen</th>
                <th scope="col" className="l">How it trades<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>
              {list.map((r) => <Row key={r.id} r={r} />)}
              {!list.length && <tr><td colSpan={10} className="l">No strategy matches this search.</td></tr>}
            </tbody>
          </table>
        </div>
        <p className="nr-cap">
          {`Year 1 is 24 Dec 2024 – 23 Dec 2025, year 2 is 24 Dec 2025 – 24 Dec 2026. Average month is the plain average of the 25 calendar months. Brokerage, taxes and half a usual bid-ask gap are in every trade; a trade is at most a tenth of what the option traded in the last 5 minutes. The paper accounts trade from ${istTime(Date.parse(ROUNDS_START) / 1000)} IST with the same rules and sizes, bought at the recorded ask and sold at the bid. The paper program was checked on 55 recorded days, 5 Oct – 23 Dec 2026, one lot a trade, both lists together: ${inr(561808).replace("+", "")} against ${inr(736415).replace("+", "")} in the backtest for the same days, 24% less.`}
        </p>
      </GlassPanel>
      <style jsx global>{`
        .nr { display: grid; grid-template-columns: minmax(0, 1fr); }
        .nr-intro, .nr-warn { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 10px; max-width: 980px; }
        .nr-warn { padding: 10px 12px; border-left: 3px solid var(--loss); background: var(--loss-dim); border-radius: 8px; color: var(--text); }
        .nr-tools { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin: 14px 0 10px; font-size: 12px; color: var(--text-muted); }
        .nr-tools label { display: grid; gap: 3px; font-size: 11px; font-weight: 700; }
        .nr-tools input { font: inherit; font-size: 12.5px; font-weight: 400; color: var(--text); background: var(--panel); border: 1px solid var(--panel-border); border-radius: 8px; padding: 6px 8px; width: 250px; max-width: 100%; }
        .nr-tools span { padding-bottom: 7px; }
        .nr-scroll { overflow-x: auto; }
        .nr-tbl { width: 100%; min-width: 1080px; border-collapse: collapse; font-size: 12px; line-height: 1.45; font-variant-numeric: tabular-nums; }
        .nr-tbl th, .nr-tbl td { text-align: right; padding: 7px 8px; border-bottom: 1px solid var(--panel-border); vertical-align: top; white-space: nowrap; }
        .nr-tbl .l { text-align: left; }
        .nr-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; white-space: normal; }
        .nr-tbl tbody th { font-weight: 600; }
        .nr-tbl .nr-first { border-left: 1px solid var(--panel-border); }
        .nr-tbl .nr-name { white-space: normal; min-width: 200px; max-width: 280px; }
        .nr-title { display: block; font-weight: 400; }
        .nr-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .nr-tbl td.up { color: var(--gain); }
        .nr-tbl td.dn { color: var(--loss); }
        .nr-tbl td.nr-rule { white-space: normal; min-width: 90px; max-width: 440px; }
        .nr-rule summary { cursor: pointer; font-weight: 700; color: var(--purple); }
        .nr-rule details[open] { min-width: 360px; }
        .nr-rule p { margin: 6px 0; line-height: 1.5; color: var(--text-muted); }
        .nr-rule p b { color: var(--text); }
        .nr-tbl [hidden] { display: none; }
        .nr-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 10px 0 0; max-width: 980px; }
        @media (max-width: 640px) {
          .nr .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .nr .panel-note { white-space: normal; }
        }
      `}</style>
    </div>
  );
}
