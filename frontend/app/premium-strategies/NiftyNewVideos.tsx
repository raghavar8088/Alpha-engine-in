"use client";

// NIFTY option-buying strategies taken from new YouTube videos (27 Dec 2026, the owner: "200 more NIFTY 50 option buying strategies, extract from
// YouTube, then add it to the Premium Strategies module for the paper trading"; without a backtest; the same evening "100 more", and that night twice
// another 100, straight to paper without a test or versions). Their paper accounts
// (source yt200_videos, premium-paper-service/yt200) show on the live board above this; here is each one's rule, what its video left open, how that was
// filled, and what the rule did over two years (the test made for its versions, NnvVersions). Data: ./niftyNewVideosData.ts. Nothing here can place an order.
import { useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { inr, istTime, tone } from "./format";
import { NNV_FAMILIES, NNV_LIST, type NnvRow } from "./niftyNewVideosData";
import { NNV5_START, NNV_START } from "./niftyNewVideosStart";

const PAGE = 50;
const RULE = ["Complete in the video", "One or two choices were open", "Only part of the rule is given", "Leans on the trader's judgement"];
const [START_IST, START5_IST] = [NNV_START, NNV5_START].map((t) => istTime(Date.parse(t) / 1000));
const BUYERS = NNV_LIST.filter((r) => r.option).length;
const VIDEOS = new Set(NNV_LIST.map((r) => r.video)).size;
const TESTED = NNV_LIST.filter((r) => r.test), UP = TESTED.filter((r) => r.test![1] > 0).length;
const PLAIN = NNV_LIST.filter((r) => !r.test);          // the ones added after them: on paper without a test
const span = (a: NnvRow[]) => `${a[0].id} to ${a[a.length - 1].id}`;
const HUNDREDS = Array.from({ length: Math.ceil(PLAIN.length / 100) }, (_, k) => PLAIN.slice(100 * k, 100 * (k + 1))).reverse();   // the newest first
const IN = new Intl.NumberFormat("en-IN");
const words = (r: NnvRow) => `${r.id} ${r.name} ${r.by} ${r.played} ${r.filled}`.toLowerCase();

function Row({ r }: { r: NnvRow }) {
  return (
    <tr>
      <th scope="row" className="l nnv-name">
        {r.id}
        <span className="nnv-title">{r.name}</span>
        <a className="nnv-sub" href={`https://www.youtube.com/watch?v=${r.video}`} target="_blank" rel="noreferrer">{r.by}</a>
      </th>
      <td className="l">{NNV_FAMILIES[r.family]}<span className="nnv-sub">{r.option ? "The video buys options" : "The video gives NIFTY's direction"}</span></td>
      <td className="l nnv-rule">{r.played}</td>
      <td className="l nnv-rule"><span className="nnv-state">{RULE[r.rule]}</span>{r.filled || "Nothing had to be added."}</td>
      <td className="nnv-test" data-v={r.test ? r.test[1] : ""}>{r.test ? <><span className={tone(r.test[1])}>{inr(r.test[1])}</span><span className="nnv-sub">{`${IN.format(r.test[0])} trades`}</span></> : <span className="nnv-sub">not tested</span>}</td>
    </tr>
  );
}

export default function NiftyNewVideos() {
  const [find, setFind] = useState("");
  const [family, setFamily] = useState("all");
  const [rule, setRule] = useState("all");
  const [kind, setKind] = useState("all");
  const [age, setAge] = useState("all");
  const [shown, setShown] = useState(PAGE);
  const list = useMemo(() => {
    const q = find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return NNV_LIST.filter((r) => (family === "all" || r.family === Number(family)) && (rule === "all" || r.rule === Number(rule))
      && (kind === "all" || r.option === (kind === "option")) && (age === "all" || (age === "first" ? !!r.test : HUNDREDS[Number(age)].includes(r))) && (!q.length || q.every((w) => words(r).includes(w))));
  }, [find, family, rule, kind, age]);
  const pick = (set: (v: string) => void) => (e: { target: { value: string } }) => { set(e.target.value); setShown(PAGE); };
  return (
    <div className="nnv">
      <GlassPanel title={`${NNV_LIST.length} NIFTY option-buying strategies from ${VIDEOS} new YouTube videos · the rules`} note="NIFTY options · one lot (65) a trade, more where the video buys or sells in parts · ₹10,00,000 each · paper">
        <p className="nnv-intro">
          {`Each strategy has its own paper account and trades forward from ${START_IST} IST, NB-401 to NB-500 from ${START5_IST} IST. Where a video left something out, the gap was filled beforehand, without looking at any result; the column “What was missing” says what was put in.`}
        </p>
        <ul className="nnv-notes">
          <li>{`They went on paper without a test first. The first ${TESTED.length} were tested afterwards on two years of real option prices, one lot a trade and after all charges: ${UP} of them ended in profit, and the last column shows each one. None is proven.`}</li>
          {PLAIN.length > 0 && <li>{`The other ${PLAIN.length}, ${span(PLAIN)}, have not been tested and have no optimised versions.`}</li>}
          <li>{`Ten optimised versions of each of the first ${TESTED.length} trade on paper too: press “10 Optimized Versions, first ${TESTED.length}” above.`}</li>
          <li>{`${BUYERS} come from videos that buy options. The other ${NNV_LIST.length - BUYERS} come from videos that teach only when NIFTY goes up or down: here the call or the put is bought on that signal.`}</li>
          <li>Most trades are one lot (65). Where a trade is sold in parts, or a call and a put are bought together, it is two to four. Three strategies buy in steps, as their videos do: NB-385 up to 6 lots, NB-452 and NB-453 up to 14.</li>
          <li>Many videos teach nearly the same rule, so some of these accounts will trade alike.</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <div className="nnv-tools">
          <label>Search<input type="search" value={find} onChange={pick(setFind)} placeholder="Name, channel or word in the rule" /></label>
          <label>Type
            <select value={family} onChange={pick(setFamily)}>
              <option value="all">All types</option>
              {NNV_FAMILIES.map((k, i) => <option key={k} value={i}>{k}</option>)}
            </select>
          </label>
          <label>The video
            <select value={kind} onChange={pick(setKind)}>
              <option value="all">All</option>
              <option value="option">Buys options</option>
              <option value="index">Gives NIFTY&apos;s direction</option>
            </select>
          </label>
          <label>Rule in the video
            <select value={rule} onChange={pick(setRule)}>
              <option value="all">All</option>
              {RULE.map((k, i) => <option key={k} value={i}>{k}</option>)}
            </select>
          </label>
          {PLAIN.length > 0 && (
            <label>Added
              <select value={age} onChange={pick(setAge)}>
                <option value="all">All</option>
                {HUNDREDS.map((h, k) => <option key={h[0].id} value={k}>{`${k ? "" : "The newest: "}${span(h)}`}</option>)}
                <option value="first">{`The first ${TESTED.length}`}</option>
              </select>
            </label>
          )}
          <span className="nnv-count" role="status">{`${list.length} of ${NNV_LIST.length}`}</span>
        </div>
        <div className="nnv-scroll">
          <table className="nnv-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Strategy<span data-sort-mark="" hidden /></th>
                <th scope="col" className="l">Type<span data-sort-mark="" hidden /></th>
                <th scope="col" className="l">How it trades here<span data-sort-mark="" hidden /></th>
                <th scope="col" className="l">What was missing, and what was put in<span data-sort-mark="" hidden /></th>
                <th scope="col" className="nnv-test">Two years&apos; test, one lot<span data-sort-mark="" hidden /></th>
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
      </GlassPanel>
      <style jsx global>{`
        .nnv { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
        .nnv-intro { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .nnv-notes { margin: 0 0 12px; padding: 0; list-style-position: inside; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .nnv-tools { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin: 0 0 10px; }
        .nnv-tools label { display: grid; gap: 3px; font-size: 11px; font-weight: 700; color: var(--text-muted); }
        .nnv-tools input, .nnv-tools select { font: inherit; font-size: 12.5px; font-weight: 400; color: var(--text); background: var(--panel); border: 1px solid var(--panel-border); border-radius: 8px; padding: 6px 8px; max-width: 100%; }
        .nnv-tools input { width: 250px; }
        .nnv-count { font-size: 12px; color: var(--text-muted); font-variant-numeric: tabular-nums; padding-bottom: 7px; }
        .nnv-scroll { overflow-x: auto; }
        .nnv-tbl { width: 100%; min-width: 960px; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .nnv-tbl th, .nnv-tbl td { text-align: left; padding: 8px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .nnv-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; }
        .nnv-tbl tbody th { font-weight: 600; }
        .nnv-tbl [hidden] { display: none; }
        .nnv-name { width: 230px; }
        .nnv-title { display: block; font-weight: 400; line-height: 1.4; }
        .nnv-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        .nnv-tbl a.nnv-sub { text-decoration: underline; }
        .nnv-rule { min-width: 280px; line-height: 1.5; }
        .nnv-tbl .nnv-test { text-align: right; white-space: nowrap; }
        .nnv-tbl thead .nnv-test { white-space: normal; min-width: 92px; }
        .nnv-state { display: block; font-size: 11px; font-weight: 700; color: var(--text-muted); }
        @media (max-width: 640px) {
          .nnv .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .nnv .panel-note { white-space: normal; }
          .nnv-tools label, .nnv-tools input { width: 100%; }
        }
      `}</style>
    </div>
  );
}
