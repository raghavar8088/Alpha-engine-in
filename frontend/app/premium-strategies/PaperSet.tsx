"use client";

// The tab of one of PAPER_SETS (paperSets.ts, 1 Jan 2027, the owner: "if any strategies are not added, add those also to the Premium Strategies module for the paper
// trading"). Its accounts' live board stands above this (ModuleTabs.tsx); here are the rules, where each strategy comes from and what its backtest gave. Paper only:
// nothing here can place an order.
import { useEffect, useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { inr, istTime } from "./format";
import type { PaperSet as Info, SetRow } from "./paperSets";

const PAGE = 40;
const IN = new Intl.NumberFormat("en-IN");
const tone = (x: number | undefined) => (x === undefined || Math.abs(x) < 0.05 ? "" : x > 0 ? "up" : "dn");
const pc = (x: number) => `${x >= 0.05 ? "+" : x <= -0.05 ? "−" : ""}${Math.abs(x) >= 1000 ? IN.format(Math.round(Math.abs(x))) : Math.abs(x).toFixed(1)}%`;
const text = (r: SetRow) => (typeof r.rule === "string" ? r.rule : r.rule.map((x) => x.join(" ")).join(" "));
const words = (r: SetRow) => [r.id, r.name, text(r), r.from ?? "", r.note ?? ""].join(" ").toLowerCase();

function Row({ r, more }: { r: SetRow; more: number }) {
  return (
    <tr>
      <th scope="row" className="l pst-name">
        {r.id}<span className="pst-title">{r.name}</span>
        {r.from && (r.link ? <a className="pst-sub" href={r.link} target="_blank" rel="noreferrer">{r.from}</a> : <span className="pst-sub">{r.from}</span>)}
      </th>
      {r.net === undefined || r.pct === undefined ? <td data-sort={-1e12}>Not tested</td>
        : <td className={tone(r.pct)} data-sort={r.net}><b>{inr(r.net)}</b><span className="pst-sub">{`${pc(r.pct)} of ₹10,00,000`}</span></td>}
      <td data-sort={r.trades ?? -1}>{r.trades === undefined ? "–" : IN.format(r.trades)}</td>
      <td data-sort={r.won ?? -1}>{r.won === undefined ? "–" : `${r.won.toFixed(1)}%`}</td>
      <td className={r.fall ? "dn" : ""} data-sort={-(r.fall ?? 0)}>{r.fall === undefined ? "–" : `−${r.fall.toFixed(1)}%`}</td>
      {Array.from({ length: more }, (_, i) => r.more?.[i]).map((x, i) => (
        x === undefined || x === null ? <td key={i} data-sort={-1e9}>–</td> : <td key={i} className={tone(x)} data-sort={x}>{pc(x)}</td>
      ))}
      <td className="l pst-rule">
        {typeof r.rule === "string" ? r.rule : r.rule.map(([head, line]) => <p key={head}><b>{head}:</b> {line}</p>)}
        {r.note && <span className="pst-sub">{r.note}</span>}
      </td>
    </tr>
  );
}

export default function PaperSet({ set }: { set: Info }) {
  const [rows, setRows] = useState<SetRow[] | null>(null);
  const [failed, setFailed] = useState(false);
  const [find, setFind] = useState("");
  const [order, setOrder] = useState<"list" | "best">("list");
  const [shown, setShown] = useState(PAGE);
  useEffect(() => {
    let on = true;
    set.rows().then((r) => { if (on) setRows(r); }, () => { if (on) setFailed(true); });
    return () => { on = false; };
  }, [set]);
  const list = useMemo(() => {
    const q = find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    const some = (rows ?? []).filter((r) => q.every((w) => words(r).includes(w)));
    return order === "best" ? [...some].sort((a, b) => (b.net ?? -Infinity) - (a.net ?? -Infinity) || 0) : some;
  }, [rows, find, order]);
  const tested = (rows ?? []).filter((r) => r.net !== undefined);
  const up = tested.filter((r) => (r.net ?? 0) > 0).length;
  return (
    <div className="pst" id="paper-set">
      <GlassPanel title={`${set.label} · backtest and rules`} note={`${set.priced} · ₹10,00,000 each · paper`}>
        <p className="pst-intro">{`${set.about} Each strategy has its own paper account of ₹10,00,000 and trades forward from ${istTime(Date.parse(set.start) / 1000)} IST; nothing before that is back-filled.`}</p>
        <p className="pst-warn"><b>Not proven.</b> {`${set.proof}${tested.length ? ` In the backtest ${up} of ${tested.length} ended above zero.` : ""}`}</p>
        <div className="pst-tools">
          <label>Search<input type="search" value={find} onChange={(e) => { setFind(e.target.value); setShown(PAGE); }} placeholder="Name, number or word in the rule" /></label>
          <label>Order
            <select value={order} onChange={(e) => { setOrder(e.target.value === "best" ? "best" : "list"); setShown(PAGE); }}>
              <option value="list">By number</option>
              <option value="best">Best backtest first</option>
            </select>
          </label>
          <span role="status">{rows ? `${list.length} of ${rows.length}` : failed ? "The list could not be loaded. Please open the page again." : "Loading the list…"}</span>
        </div>
        <div className="pst-scroll">
          <table className="pst-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Strategy<span data-sort-mark="" hidden /></th>
                <th scope="col">{`Backtest result, ${set.period}`}<span data-sort-mark="" hidden /></th>
                <th scope="col">Trades<span data-sort-mark="" hidden /></th>
                <th scope="col">Won<span data-sort-mark="" hidden /></th>
                <th scope="col">Worst fall<span data-sort-mark="" hidden /></th>
                {(set.more ?? []).map((h) => <th key={h} scope="col">{h}<span data-sort-mark="" hidden /></th>)}
                <th scope="col" className="l">How it trades<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>
              {list.slice(0, shown).map((r) => <Row key={r.id} r={r} more={set.more?.length ?? 0} />)}
              {rows && !list.length && <tr><td colSpan={6 + (set.more?.length ?? 0)} className="l">No strategy matches this search.</td></tr>}
            </tbody>
          </table>
        </div>
        {shown < list.length && <button type="button" className="ps-chip" onClick={() => setShown(shown + PAGE)}>{`Show ${Math.min(PAGE, list.length - shown)} more`}</button>}
        <p className="pst-cap">{set.cap}</p>
      </GlassPanel>
      <style jsx global>{`
        .pst { display: grid; grid-template-columns: minmax(0, 1fr); }
        .pst-intro, .pst-warn { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 10px; max-width: 980px; }
        .pst-warn { padding: 10px 12px; border-left: 3px solid var(--loss); background: var(--loss-dim); border-radius: 8px; color: var(--text); }
        .pst-tools { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin: 14px 0 10px; font-size: 12px; color: var(--text-muted); }
        .pst-tools label { display: grid; gap: 3px; font-size: 11px; font-weight: 700; }
        .pst-tools input, .pst-tools select { font: inherit; font-size: 12.5px; font-weight: 400; color: var(--text); background: var(--panel); border: 1px solid var(--panel-border); border-radius: 8px; padding: 6px 8px; max-width: 100%; }
        .pst-tools input { width: 250px; }
        .pst-tools span { padding-bottom: 7px; }
        .pst-scroll { overflow-x: auto; margin-bottom: 10px; }
        .pst-tbl { width: 100%; min-width: 860px; border-collapse: collapse; font-size: 12px; line-height: 1.45; font-variant-numeric: tabular-nums; }
        .pst-tbl th, .pst-tbl td { text-align: right; padding: 7px 8px; border-bottom: 1px solid var(--panel-border); vertical-align: top; white-space: nowrap; }
        .pst-tbl .l { text-align: left; }
        .pst-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; white-space: normal; }
        .pst-tbl tbody th { font-weight: 600; }
        .pst-tbl .pst-name { white-space: normal; min-width: 190px; max-width: 280px; }
        .pst-title { display: block; font-weight: 400; }
        .pst-sub { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); }
        a.pst-sub { text-decoration: underline; text-underline-offset: 2px; }
        .pst-tbl td.up { color: var(--gain); }
        .pst-tbl td.dn { color: var(--loss); }
        .pst-tbl td.pst-rule { white-space: normal; min-width: 320px; max-width: 620px; line-height: 1.55; }
        .pst-rule p { margin: 0 0 3px; }
        .pst-tbl [hidden] { display: none; }
        .pst-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 10px 0 0; max-width: 980px; }
        @media (max-width: 640px) {
          .pst .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .pst .panel-note { white-space: normal; }
        }
      `}</style>
    </div>
  );
}
