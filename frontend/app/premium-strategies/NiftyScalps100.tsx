"use client";

// NIFTY Scalps Round 100 (30 Dec 2026, the owner, with a picture of the table of the ten: "now put this strategies for paper trading in the premium strategy
// module"): the ten best versions, one a strategy, of the 60 NIFTY scalps after 100 rounds of the search for a profit on every trading day. Their paper accounts
// (source nifty_scalps100, premium-paper-service/nifty_scalps100.py) show on the live board above this; here are their backtest, with the years the search
// never saw beside the years it was made on, and their rules. Data: ./niftyScalps100Data.ts. The classes n5-… are those of the page of round 50, so the two
// tabs look alike; only one of them is on the screen at a time. Paper only: nothing here can place an order.
import { useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { inr, istTime } from "./format";
import { NSC_LIST } from "./niftyScalps10Data";
import { NS100_AVG, NS100_DAYS, NS100_LIST, NS100_VERSIONS, type Ns100Row } from "./niftyScalps100Data";
import { NS100_START } from "./niftyScalps100Start";

const N = NS100_LIST.length;
const IN = new Intl.NumberFormat("en-IN");
const TAUGHT = new Map(NSC_LIST.map((r) => [r.id, r.played]));
const tone = (x: number) => (x > 0 ? "up" : x < 0 ? "dn" : "");
const pc = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x / 1000).toFixed(1)}%`;                    // of Rs 1,00,000
const share = (won: number, days: number) => `${((100 * won) / days).toFixed(1)}%`;
const words = (r: Ns100Row) => `${r.id} ${r.of} ${r.same} ${r.name} ${r.by} ${r.entry} ${r.trade}`.toLowerCase();
const PERIODS = [
  { key: "s", name: "Jan 2023 – Dec 2025", note: "the years it was searched on", days: NS100_DAYS.s },
  { key: "a", name: "Aug 2020 – Dec 2022", note: "never seen by the search", days: NS100_DAYS.a },
  { key: "b", name: "1 Jan – 17 Dec 2026", note: "never seen by the search", days: NS100_DAYS.b },
] as const;

function Period({ v, days }: { v: number[]; days: number }) {
  return (
    <>
      <td className="n5-first" data-sort={v[0]}><b>{share(v[0], days)}</b><span className="n5-sub">{v[0]} of {days}</span></td>
      <td className={tone(v[1])} data-sort={v[1]}><b>{inr(v[1])}</b><span className="n5-sub">{pc(v[1])}</span></td>
    </>
  );
}

function Row({ r }: { r: Ns100Row }) {
  return (
    <tr>
      <th scope="row" className="l n5-name">
        {r.id}<span className="n5-title">{r.name}</span>
        <span className="n5-sub">best version of {r.of} · <a href={`https://www.youtube.com/watch?v=${r.video}`} target="_blank" rel="noreferrer">{r.by}</a></span>
        {r.same && <span className="n5-sub">the same version as {r.same}</span>}
      </th>
      <Period v={r.s} days={NS100_DAYS.s} />
      <td className="dn" data-sort={r.s[2]}>{inr(r.s[2])}<span className="n5-sub">{pc(r.s[2])}</span></td>
      <Period v={r.a} days={NS100_DAYS.a} />
      <Period v={r.b} days={NS100_DAYS.b} />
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

export default function NiftyScalps100() {
  const [find, setFind] = useState("");
  const list = useMemo(() => {
    const q = find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return NS100_LIST.filter((r) => q.every((w) => words(r).includes(w)));
  }, [find]);
  const best = NS100_LIST[0];
  return (
    <div className="n5" id="nifty-scalps-100">
      <GlassPanel title="NIFTY Scalps Round 100 · backtest and rules" note="real 1-minute NIFTY option prices · buying only · one or two lots (65 each) · after charges">
        <p className="n5-intro">
          {`The goal was a profit on every trading day. ${IN.format(NS100_VERSIONS)} versions of the 60 NIFTY scalps were tried in 100 rounds on 2023 to 2025, and none reached it: the best by the search's own score, ${best.id}, won ${best.s[0]} of ${NS100_DAYS.s} days, and the most any version won was 737. These are the ${N} best by that score, one a strategy.`}
        </p>
        <p className="n5-warn">
          <b>Not proven.</b> {`On the years the search had not seen they still won about ${Math.round(NS100_AVG.won[1])} of 100 days, but all ${N} lost money in 2020 to 2022 and ${N - NS100_AVG.up[2]} of ${N} in 2026. They sell at a small profit almost every day, and one bad day takes back weeks of it. The paper accounts show whether that goes on. They place no real orders.`}
        </p>
        <div className="n5-scroll">
          <table className="n5-tbl n5-sum">
            <thead>
              <tr>
                <th scope="col" className="l">Average of the {N}<span data-sort-mark="" hidden /></th>
                <th scope="col">Days in profit<span data-sort-mark="" hidden /></th>
                <th scope="col">Profit or loss<span data-sort-mark="" hidden /></th>
                <th scope="col">Ended in profit<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>
              {PERIODS.map((p, i) => (
                <tr key={p.key}>
                  <th scope="row" className="l">{p.name}<span className="n5-sub">{p.note}</span></th>
                  <td><b>{NS100_AVG.won[i].toFixed(1)}%</b><span className="n5-sub">of {p.days} days</span></td>
                  <td className={tone(NS100_AVG.net[i])}><b>{inr(NS100_AVG.net[i])}</b><span className="n5-sub">{pc(NS100_AVG.net[i])}</span></td>
                  <td>{NS100_AVG.up[i]} of {N}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="n5-tools">
          <label>Search<input type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder="Name, number, channel or rule" /></label>
          <span role="status">{`${list.length} of ${NS100_LIST.length}`}</span>
        </div>
        <div className="n5-scroll">
          <table className="n5-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Strategy</th>
                <th scope="col" className="n5-first">2023–25, searched: days in profit</th>
                <th scope="col">Profit</th>
                <th scope="col">Worst day</th>
                <th scope="col" className="n5-first">2020–22, not seen: days in profit</th>
                <th scope="col">Profit or loss</th>
                <th scope="col" className="n5-first">2026, not seen: days in profit</th>
                <th scope="col">Profit or loss</th>
                <th scope="col" className="l">How it trades<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>
              {list.map((r) => <Row key={r.id} r={r} />)}
              {!list.length && <tr><td colSpan={9} className="l">No strategy matches this search.</td></tr>}
            </tbody>
          </table>
        </div>
        <p className="n5-cap">
          {`Backtest per cent are of ₹1,00,000 a strategy, nothing reinvested. The paper accounts hold ₹1,00,000 each too and trade the same one or two lots from ${istTime(Date.parse(NS100_START) / 1000)} IST. In the backtest a buy pays half the usual bid/ask gap above the traded price; on paper it pays the recorded ask, and a sale gets the recorded bid. In order of the search's own score.`}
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
        .n5-tbl.n5-sum { min-width: 0; max-width: 720px; }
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
