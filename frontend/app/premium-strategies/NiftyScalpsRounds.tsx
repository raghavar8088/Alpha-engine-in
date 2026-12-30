"use client";

// The best versions of the 60 NIFTY scalps after a later round of the search with the goal of +10% on every trading day (rounds 246 on): one tab a round, all from this one part.
// Their paper accounts show on the live board above it; here are their backtest, with the days kept apart beside the days they were chosen on, and their rules. The rounds are listed in
// ./nsRounds.ts, a round's numbers are in ./niftyScalps<round>Data.ts and are loaded only when its tab is open. The classes n5-… are those of the pages of rounds 50 and 100, so
// the tabs look alike; only one of them is on the screen at a time. Paper only: nothing here can place an order.
import { useEffect, useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { inr, istTime } from "./format";
import { NSC_LIST } from "./niftyScalps10Data";
import { NS_ROUNDS, type NsData, type NsRow } from "./nsRounds";

const LOAD: Record<number, () => Promise<{ default: NsData }>> = {
  290: () => import("./niftyScalps290Data"),
  270: () => import("./niftyScalps270Data"),
};
const IN = new Intl.NumberFormat("en-IN");
const TAUGHT = new Map(NSC_LIST.map((r) => [r.id, r.played]));
const tone = (x: number) => (x > 0 ? "up" : x < 0 ? "dn" : "");
const pc = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x / 1000).toFixed(1)}%`;                    // of Rs 1,00,000
const per = (x: number) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(2)}%`;                         // per cent a day
const share = (n: number, days: number) => `${((100 * n) / days).toFixed(0)}%`;
const words = (r: NsRow) => `${r.id} ${r.of} ${r.name} ${r.by} ${r.entry} ${r.trade}`.toLowerCase();
const PERIODS = [
  { key: "s", name: "The days they were chosen on", note: "two of every three weeks, Dec 2024 – Dec 2026" },
  { key: "a", name: "The days kept apart", note: "every third week, never used to choose" },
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

function Row({ r, days }: { r: NsRow; days: NsData["days"] }) {
  return (
    <tr>
      <th scope="row" className="l n5-name">
        {r.id}<span className="n5-title">{r.name}</span>
        <span className="n5-sub">best version of {r.of} · <a href={`https://www.youtube.com/watch?v=${r.video}`} target="_blank" rel="noreferrer">{r.by}</a></span>
        {r.same && <span className="n5-sub">the same version as {r.same}</span>}
      </th>
      <Period v={r.s} days={days.s} />
      <Period v={r.a} days={days.a} />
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

function Backtest({ round, d }: { round: number; d: NsData }) {
  const [find, setFind] = useState("");
  const list = useMemo(() => {
    const q = find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return d.list.filter((r) => q.every((w) => words(r).includes(w)));
  }, [d, find]);
  const { s, a } = d.avg, N = d.list.length, start = NS_ROUNDS.find((r) => r.round === round)?.start ?? "";
  return (
    <div className="n5" id={`nifty-scalps-${round}`}>
      <GlassPanel title={`NIFTY Scalps Round ${round} · backtest and rules`} note={`real 1-minute NIFTY option prices · buying only · ${d.money} of the money in a trade · after charges`}>
        <p className="n5-intro">
          {`The goal was +10% on every trading day: ₹10,000 on ₹1,00,000, then no more trades that day. In rounds 246 to ${round}, ${IN.format(d.versions)} versions of the 60 NIFTY scalps were tried, and none reached it. These are the ${N} best, one a strategy. On the days they were chosen on they reached +10% on about ${Math.round(s.ten)} of 100 days and made ${per(s.day)} a day on average.`}
        </p>
        <p className="n5-warn">
          <b>Not proven.</b> {`Every third week was kept apart and never used to choose. On those ${d.days.a} days ${a.up ? `${N - a.up} of ${N}` : `all ${N}`} lost money: ${per(a.day)} a day, ${inr(a.net)} each on average.${!d.older ? "" : a.day < d.older.a ? ` The 20 of round ${d.older.round} did better there (${per(d.older.a)} a day): more rounds have not made them better on new days.` : ` The 20 of round ${d.older.round} made ${per(d.older.a)} a day there.`} The paper accounts show how they do from now on. They place no real orders.`}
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
                  <th scope="row" className="l">{p.name}<span className="n5-sub">{d.days[p.key]} days: {p.note}</span></th>
                  <td className={tone(d.avg[p.key].net)}><b>{inr(d.avg[p.key].net)}</b><span className="n5-sub">{pc(d.avg[p.key].net)}</span></td>
                  <td className={tone(d.avg[p.key].day)}>{per(d.avg[p.key].day)}</td>
                  <td><b>{d.avg[p.key].ten}%</b></td>
                  <td>{d.avg[p.key].won}%</td>
                  <td className="up">{inr(d.avg[p.key].win)}</td>
                  <td className="dn">{inr(d.avg[p.key].loss)}</td>
                  <td>{d.avg[p.key].up} of {N}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <div className="n5-tools">
          <label>Search<input type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder="Name, number, channel or rule" /></label>
          <span role="status">{`${list.length} of ${N}`}</span>
        </div>
        <div className="n5-scroll">
          <table className="n5-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Strategy</th>
                <th scope="col" className="n5-first">{d.days.s} days it was chosen on: profit</th>
                <th scope="col">A day</th>
                <th scope="col">Days at +10%</th>
                <th scope="col">Winning and losing day</th>
                <th scope="col" className="n5-first">{d.days.a} days kept apart: profit or loss</th>
                <th scope="col">A day</th>
                <th scope="col">Days at +10%</th>
                <th scope="col">Winning and losing day</th>
                <th scope="col" className="l">How it trades<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>
              {list.map((r) => <Row key={r.id} r={r} days={d.days} />)}
              {!list.length && <tr><td colSpan={10} className="l">No strategy matches this search.</td></tr>}
            </tbody>
          </table>
        </div>
        <p className="n5-cap">
          {`Backtest: 18 December 2024 to 17 December 2026, ₹1,00,000 at the start of every day, at most 27 lots (65 each) a trade. A winning or losing day is the average of all of them. The paper accounts start with ₹1,00,000 each on ${istTime(Date.parse(start) / 1000)} IST; profits do not make the trades bigger, and an account that has lost money trades with what is left. On paper a buy pays the recorded ask and a sale gets the recorded bid, a little worse for big orders. In order of the search's own score.`}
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

/** One round. The parent gives it key={round}, so another round starts from an empty search and its own numbers. */
export default function NiftyScalpsRounds({ round }: { round: number }) {
  const [d, setD] = useState<NsData | null | "failed">(null);
  useEffect(() => {
    let on = true;
    LOAD[round]?.().then((m) => { if (on) setD(m.default); }, () => { if (on) setD("failed"); });
    return () => { on = false; };
  }, [round]);
  if (d === null || d === "failed") return <p style={{ color: "var(--text-muted)", fontSize: 12 }} role="status">{d ? "The backtest and the rules could not be loaded. Open the page again to try once more." : "Loading the backtest and the rules of the twenty…"}</p>;
  return <Backtest round={round} d={d} />;
}
