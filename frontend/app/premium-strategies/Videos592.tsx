"use client";

// All 665 strategies taken from 592 YouTube videos about NIFTY options (26 Dec 2026, the owner: "you only analyse and complete the rules, after that
// add all the 665 strategies to the Premium Strategies module, paper trading"). Their paper accounts (source yt592_videos, premium-paper-service/yt592)
// show on the live board above this; here is each one's rule, what its video left open and how that was filled, and the backtest of the 52 that have
// one. Data: ./videos592Data.ts. Paper only: nothing here can place an order.
import { useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { istTime, rupees } from "./format";
import { Y592_FAMILIES, Y592_LIST, type Y592Row } from "./videos592Data";
import { Y592_START } from "./videos592Start";

const MONEY = 1_000_000;
const PAGE = 50;
const KIND = ["Buys options", "Sells options", "Several options together"];
const RULE = ["Complete in the video", "One or two choices were open", "Leaned on the trader's judgement", "Only an idea in the video"];
const START_IST = istTime(Date.parse(Y592_START) / 1000);
const TESTED = Y592_LIST.filter((r) => r.test);
const WON = TESTED.filter((r) => (r.test?.[0] ?? 0) > 0).length;
const tone = (x: number) => (Math.round(x) === 0 ? "" : x > 0 ? "up" : "dn");
const money = (x: number) => (Math.round(x) === 0 ? "₹0" : `${x > 0 ? "+" : "−"}${rupees(Math.abs(x))}`);
const share = (x: number) => { const p = (100 * x) / MONEY; return `${p >= 0.05 ? "+" : p <= -0.05 ? "−" : ""}${Math.abs(p).toFixed(1)}%`; };
const words = (r: Y592Row) => `${r.id} ${r.name} ${r.by} ${r.taught} ${r.played}`.toLowerCase();

function Row({ r }: { r: Y592Row }) {
  const t = r.test;
  return (
    <tr>
      <th scope="row" className="l y5-name">
        {r.id}
        <span className="y5-title">{r.name}</span>
        <a className="y5-sub" href={`https://www.youtube.com/watch?v=${r.video}`} target="_blank" rel="noreferrer">{r.by}</a>
        {r.also && <span className="y5-sub">{`Also on paper as ${r.also.join(", ")}`}</span>}
      </th>
      <td className="l">{KIND[r.kind]}<span className="y5-sub">{Y592_FAMILIES[r.family]}</span></td>
      <td className={t ? tone(t[0]) : ""}>
        {t ? <><b>{money(t[0])}</b><span className="y5-sub">{`${share(t[0])} of ₹10,00,000`}</span><span className="y5-sub">{`${t[1]} trades, ${t[2]}% won`}</span>{r.changed && <span className="y5-sub">Rule corrected since</span>}</> : <span className="y5-none">Not backtested</span>}
      </td>
      <td className="l y5-rule">{r.played}</td>
      <td className="l y5-rule">
        <span className="y5-state">{RULE[r.rule]}</span>
        {r.filled || (r.rule === 0 ? "Nothing had to be added." : "The choices made are part of the rule on the left.")}
        <details><summary>The video&apos;s rule in short</summary>{r.taught}</details>
      </td>
    </tr>
  );
}

export default function Videos592() {
  const [find, setFind] = useState("");
  const [kind, setKind] = useState("all");
  const [family, setFamily] = useState("all");
  const [rule, setRule] = useState("all");
  const [order, setOrder] = useState("video");
  const [shown, setShown] = useState(PAGE);
  const list = useMemo(() => {
    const q = find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const some = Y592_LIST.filter((r) => (kind === "all" || r.kind === Number(kind)) && (family === "all" || r.family === Number(family))
      && (rule === "all" || (rule === "test" ? !!r.test : r.rule === Number(rule))) && (!q.length || q.every((w) => words(r).includes(w))));
    return order === "test" ? [...some].sort((a, b) => (b.test?.[0] ?? -Infinity) - (a.test?.[0] ?? -Infinity) || 0) : some;
  }, [find, kind, family, rule, order]);
  const pick = (set: (v: string) => void) => (e: { target: { value: string } }) => { set(e.target.value); setShown(PAGE); };
  return (
    <div className="y5">
      <GlassPanel title={`${Y592_LIST.length} strategies from 592 NIFTY videos · the rules`} note="NIFTY options · one lot (65) a leg · ₹10,00,000 each · paper">
        <p className="y5-intro">
          {`Each strategy has its own paper account and trades forward from ${START_IST} IST. Where a video left something out, the gap was filled with one fixed set of house rules, the same for every strategy, and the last column says what was added.`}
        </p>
        <ul className="y5-notes">
          <li>None of them is proven. No rule was chosen or changed for its profit.</li>
          <li>{`${TESTED.length} were backtested as taught, over 23 Dec 2024 – 17 Dec 2026 with one lot: ${WON} made money and ${TESTED.length - WON} lost.`}</li>
          <li>Many videos teach nearly the same rule, so some of these accounts will trade alike.</li>
          <li>On the board above every leg is a trade of its own: a sold call and put count as 2, with their hedge as 4.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <div className="y5-tools">
          <label>Search<input type="search" value={find} onChange={pick(setFind)} placeholder="Name, channel or word in the rule" /></label>
          <label>Buys or sells
            <select value={kind} onChange={pick(setKind)}>
              <option value="all">All</option>
              {KIND.map((k, i) => <option key={k} value={i}>{k}</option>)}
            </select>
          </label>
          <label>Type
            <select value={family} onChange={pick(setFamily)}>
              <option value="all">All types</option>
              {Y592_FAMILIES.map((k, i) => <option key={k} value={i}>{k}</option>)}
            </select>
          </label>
          <label>Rule in the video
            <select value={rule} onChange={pick(setRule)}>
              <option value="all">All</option>
              {RULE.map((k, i) => <option key={k} value={i}>{k}</option>)}
              <option value="test">Backtested only</option>
            </select>
          </label>
          <label>Order
            <select value={order} onChange={pick(setOrder)}>
              <option value="video">Order of the videos</option>
              <option value="test">Best backtest first</option>
            </select>
          </label>
          <span className="y5-count" role="status">{`${list.length} of ${Y592_LIST.length}`}</span>
        </div>
        <div className="y5-scroll">
          <table className="y5-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Strategy<span data-sort-mark="" hidden /></th>
                <th scope="col" className="l">Buys or sells<span data-sort-mark="" hidden /></th>
                <th scope="col">Backtest 2 years, one lot, 23 Dec 2024 – 17 Dec 2026<span data-sort-mark="" hidden /></th>
                <th scope="col" className="l">How it trades here<span data-sort-mark="" hidden /></th>
                <th scope="col" className="l">What was missing, and what was put in<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>
              {list.slice(0, shown).map((r) => <Row key={r.id} r={r} />)}
              {!list.length && <tr><td className="l" colSpan={5}>No strategy matches. Clear the search or choose All.</td></tr>}
            </tbody>
          </table>
        </div>
        {shown < list.length && (
          <button type="button" className="ps-chip" onClick={() => setShown(shown + PAGE)}>{`Show ${Math.min(PAGE, list.length - shown)} more`}</button>
        )}
        <p className="y5-cap">The backtest uses real one-minute NIFTY option prices, an estimated bid/ask gap and Angel One&apos;s charges.</p>
      </GlassPanel>
      <style jsx global>{`
        .y5 { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
        .y5-intro { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .y5-notes { margin: 0 0 12px; padding: 0; list-style-position: inside; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .y5-tools { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin: 0 0 10px; }
        .y5-tools label { display: grid; gap: 3px; font-size: 11px; font-weight: 700; color: var(--text-muted); }
        .y5-tools input, .y5-tools select { font: inherit; font-size: 12.5px; font-weight: 400; color: var(--text); background: var(--panel); border: 1px solid var(--panel-border); border-radius: 8px; padding: 6px 8px; max-width: 100%; }
        .y5-tools input { width: 250px; }
        .y5-count { font-size: 12px; color: var(--text-muted); font-variant-numeric: tabular-nums; padding-bottom: 7px; }
        .y5-scroll { overflow-x: auto; }
        .y5-tbl { width: 100%; min-width: 1080px; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .y5-tbl th, .y5-tbl td { text-align: right; padding: 8px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .y5-tbl .l { text-align: left; }
        .y5-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; }
        .y5-tbl thead th:nth-child(3) { min-width: 130px; }
        .y5-tbl td b { white-space: nowrap; }
        .y5-tbl tbody th { font-weight: 600; }
        .y5-tbl [hidden] { display: none; }
        .y5-name { width: 220px; }
        .y5-title { display: block; font-weight: 400; line-height: 1.4; }
        .y5-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .y5-tbl a.y5-sub { text-decoration: underline; }
        .y5-none { color: var(--text-muted); }
        .y5-rule { min-width: 280px; line-height: 1.5; }
        .y5-state { display: block; font-size: 11px; font-weight: 700; color: var(--text-muted); }
        .y5-rule summary { cursor: pointer; font-size: 11px; color: var(--text-muted); margin-top: 4px; }
        .y5-tbl td.up b { color: var(--gain); }
        .y5-tbl td.dn b { color: var(--loss); }
        .y5-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 8px 0 0; }
        @media (max-width: 640px) {
          .y5 .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .y5 .panel-note { white-space: normal; }
          .y5-tools label, .y5-tools input { width: 100%; }
        }
      `}</style>
    </div>
  );
}
