"use client";

// NIFTY Scalps Round 270 (30 Dec 2026, the owner: "add these top 20 strategies of round 270 to paper trading in the premium strategies module and push the page
// live"): the best versions, one a strategy, of twenty of the 60 NIFTY scalps after round 270 of the search with the goal of +10% on every trading day. Their paper
// accounts (source nifty_scalps270, premium-paper-service/nifty_scalps270.py) show on the live board above this; here are their backtest, with the days kept
// apart beside the days they were chosen on, and their rules. Data: ./niftyScalps270Data.ts. The classes n5-… are those of the pages of rounds 50 and 100, so
// the tabs look alike; only one of them is on the screen at a time. Paper only: nothing here can place an order.
import { useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { inr, istTime } from "./format";
import { NSC_LIST } from "./niftyScalps10Data";
import { NS270_AVG, NS270_DAYS, NS270_LIST, NS270_VERSIONS, type Ns270Row } from "./niftyScalps270Data";
import { NS270_START } from "./niftyScalps270Start";

const N = NS270_LIST.length;
const IN = new Intl.NumberFormat("en-IN");
const TAUGHT = new Map(NSC_LIST.map((r) => [r.id, r.played]));
const tone = (x: number) => (x > 0 ? "up" : x < 0 ? "dn" : "");
const pc = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x / 1000).toFixed(1)}%`;                    // of Rs 1,00,000
const per = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(2)}%`;                         // per cent a day
const share = (n: number, days: number) => `${((100 * n) / days).toFixed(0)}%`;
const words = (r: Ns270Row) => `${r.id} ${r.of} ${r.name} ${r.by} ${r.entry} ${r.trade}`.toLowerCase();
const PERIODS = [
  { key: "s", name: "The days they were chosen on", note: "two of every three weeks, Dec 2024 – Dec 2026", days: NS270_DAYS.s, q: NS270_AVG.s },
  { key: "a", name: "The days kept apart", note: "every third week, never used to choose", days: NS270_DAYS.a, q: NS270_AVG.a },
] as const;

/** v: rupees, per cent a day, days at +10%, days in profit, average winning day, average losing day */
function Period({ v, days }: { v: number[]; days: number }) {
  return (
    <>
      <td className={`n5-first ${tone(v[0])}`} data-sort={v[0]}><b>{inr(v[0])}</b><span className="n5-sub">{pc(v[0])}</span></td>
      <td className={tone(v[1])} data-sort={v[1]}>{per(v[1])}</td>
      <td data-sort={v[2]}><b>{share(v[2], days)}</b><span className="n5-sub">{v[2]} of {days}</span></td>
      <td data-sort={v[4]}><span className="n5-win">{inr(v[4])}</span><span className="n5-loss">{inr(v[5])}</span></td>
    </>
  );
}

function Row({ r }: { r: Ns270Row }) {
  return (
    <tr>
      <th scope="row" className="l n5-name">
        {r.id}<span className="n5-title">{r.name}</span>
        <span className="n5-sub">best version of {r.of} · <a href={`https://www.youtube.com/watch?v=${r.video}`} target="_blank" rel="noreferrer">{r.by}</a></span>
      </th>
      <Period v={r.s} days={NS270_DAYS.s} />
      <Period v={r.a} days={NS270_DAYS.a} />
      <td className="l n5-rule">
        <details>
          <summary>Rules</summary>
          <p><b>As taught ({r.of}):</b> {TAUGHT.get(r.of)}</p>
          <p><b>Changed in the entry:</b> {r.entry}.</p>
          <p><b>How the trade is run now:</b> {r.trade}.</p>
        </details>
      </td>
    </tr>
  );
}

export default function NiftyScalps270() {
  const [find, setFind] = useState("");
  const list = useMemo(() => {
    const q = find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return NS270_LIST.filter((r) => q.every((w) => words(r).includes(w)));
  }, [find]);
  const { s, a } = NS270_AVG;
  return (
    <div className="n5" id="nifty-scalps-270">
      <GlassPanel title="NIFTY Scalps Round 270 · backtest and rules" note="real 1-minute NIFTY option prices · buying only · 50 or 75% of the money in a trade · after charges">
        <p className="n5-intro">
          {`The goal was +10% on every trading day: ₹10,000 on ₹1,00,000, then no more trades that day. In rounds 246 to 270, ${IN.format(NS270_VERSIONS)} versions of the 60 NIFTY scalps were tried, and none reached it. These are the ${N} best, one a strategy. On the days they were chosen on they reached +10% on about ${Math.round(s.ten)} of 100 days and made ${per(s.day)} a day on average.`}
        </p>
        <p className="n5-warn">
          <b>Not proven.</b> {`Every third week was kept apart and never used to choose. On those ${NS270_DAYS.a} days ${a.up ? `${N - a.up} of ${N}` : `all ${N}`} lost money: ${per(a.day)} a day, ${inr(a.net)} each on average. The paper accounts show how they do from now on. They place no real orders.`}
        </p>
        <div className="n5-scroll">
          <table className="n5-tbl n5-sum">
            <thead>
              <tr>
                <th scope="col" className="l">Average of the {N}<span data-sort-mark="" hidden /></th>
                <th scope="col">Profit or loss<span data-sort-mark="" hidden /></th>
                <th scope="col">A day<span data-sort-mark="" hidden /></th>
                <th scope="col">Days at +10%<span data-sort-mark="" hidden /></th>
                <th scope="col">Days in profit<span data-sort-mark="" hidden /></th>
                <th scope="col">Winning day<span data-sort-mark="" hidden /></th>
                <th scope="col">Losing day<span data-sort-mark="" hidden /></th>
                <th scope="col">Ended in profit<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>
              {PERIODS.map((p) => (
                <tr key={p.key}>
                  <th scope="row" className="l">{p.name}<span className="n5-sub">{p.days} days: {p.note}</span></th>
                  <td className={tone(p.q.net)}><b>{inr(p.q.net)}</b><span className="n5-sub">{pc(p.q.net)}</span></td>
                  <td className={tone(p.q.day)}>{per(p.q.day)}</td>
                  <td><b>{p.q.ten}%</b></td>
                  <td>{p.q.won}%</td>
                  <td className="up">{inr(p.q.win)}</td>
                  <td className="dn">{inr(p.q.loss)}</td>
                  <td>{p.q.up} of {N}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="n5-tools">
          <label>Search<input type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder="Name, number, channel or rule" /></label>
          <span role="status">{`${list.length} of ${NS270_LIST.length}`}</span>
        </div>
        <div className="n5-scroll">
          <table className="n5-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Strategy</th>
                <th scope="col" className="n5-first">{NS270_DAYS.s} days it was chosen on: profit</th>
                <th scope="col">A day</th>
                <th scope="col">Days at +10%</th>
                <th scope="col">Winning and losing day</th>
                <th scope="col" className="n5-first">{NS270_DAYS.a} days kept apart: profit or loss</th>
                <th scope="col">A day</th>
                <th scope="col">Days at +10%</th>
                <th scope="col">Winning and losing day</th>
                <th scope="col" className="l">How it trades<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>
              {list.map((r) => <Row key={r.id} r={r} />)}
              {!list.length && <tr><td colSpan={10} className="l">No strategy matches this search.</td></tr>}
            </tbody>
          </table>
        </div>
        <p className="n5-cap">
          {`Backtest: 18 December 2024 to 17 December 2026, ₹1,00,000 at the start of every day, at most 27 lots (65 each) a trade. A winning or losing day is the average of all of them. The paper accounts start with ₹1,00,000 each on ${istTime(Date.parse(NS270_START) / 1000)} IST; profits do not make the trades bigger, and an account that has lost money trades with what is left. On paper a buy pays the recorded ask and a sale gets the recorded bid, a little worse for big orders. In order of the search's own score.`}
        </p>
      </GlassPanel>
      <style jsx global>{`
        .n5 { display: grid; grid-template-columns: minmax(0, 1fr); }
        .n5-intro, .n5-warn { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 10px; max-width: 980px; }
        .n5-warn { padding: 10px 12px; border-left: 3px solid var(--loss); background: var(--loss-dim); border-radius: 8px; color: var(--text); }
        .n5-tools { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin: 14px 0 10px; font-size: 12px; color: var(--text-muted); }
        .n5-tools label { display: grid; gap: 3px; font-size: 11px; font-weight: 700; }
        .n5-tools input { font: inherit; font-size: 12.5px; font-weight: 400; color: var(--text); background: var(--panel); border: 1px solid var(--panel-border); border-radius: 8px; padding: 6px 8px; width: 250px; max-width: 100%; }
        .n5-tools span { padding-bottom: 7px; }
        .n5-scroll { overflow-x: auto; }
        .n5-tbl { width: 100%; min-width: 1080px; border-collapse: collapse; font-size: 12px; line-height: 1.45; font-variant-numeric: tabular-nums; }
        .n5-tbl.n5-sum { min-width: 720px; max-width: 980px; }
        .n5-win, .n5-loss { display: block; }
        .n5-win { color: var(--gain); }
        .n5-loss { color: var(--loss); }
        .n5-tbl th, .n5-tbl td { text-align: right; padding: 7px 8px; border-bottom: 1px solid var(--panel-border); vertical-align: top; white-space: nowrap; }
        .n5-tbl .l { text-align: left; }
        .n5-tbl.n5-sum th.l { white-space: normal; }
        .n5-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; white-space: normal; }
        .n5-tbl tbody th { font-weight: 600; }
        .n5-tbl .n5-first { border-left: 1px solid var(--panel-border); }
        .n5-tbl .n5-name { white-space: normal; min-width: 220px; max-width: 300px; }
        .n5-title { display: block; font-weight: 400; }
        .n5-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .n5-sub a { color: inherit; text-decoration: underline; }
        .n5-tbl td.up { color: var(--gain); }
        .n5-tbl td.dn { color: var(--loss); }
        .n5-tbl td.n5-rule { white-space: normal; min-width: 90px; max-width: 420px; }
        .n5-rule summary { cursor: pointer; font-weight: 700; color: var(--purple); }
        .n5-rule details[open] { min-width: 360px; }
        .n5-rule p { margin: 6px 0; line-height: 1.5; color: var(--text-muted); }
        .n5-rule p b { color: var(--text); }
        .n5-tbl [hidden] { display: none; }
        .n5-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 10px 0 0; max-width: 980px; }
        @media (max-width: 640px) {
          .n5 .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .n5 .panel-note { white-space: normal; }
          .n5-tbl.n5-sum th, .n5-tbl.n5-sum td { padding: 7px 5px; }
        }
      `}</style>
    </div>
  );
}
