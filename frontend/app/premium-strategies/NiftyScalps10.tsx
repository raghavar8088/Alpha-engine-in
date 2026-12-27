"use client";

// NIFTY 50 option-buying scalps from YouTube videos: ten, then 50 more (27 Dec 2026, the owner: "i want 10 nifty 50 option buying scalping strategies, extract
// from the YouTube videos, then add it to the Premium Strategies module"; no backtest wanted). Their paper accounts (source nifty_scalps10) show on the live
// board above this; here is each one's rule and what its video left open. Data: ./niftyScalps10Data.ts. Paper only: nothing here can place an order.
import { useMemo, useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { istTime } from "./format";
import { NSC_LIST, type NscRow } from "./niftyScalps10Data";
import { NSC_START } from "./niftyScalps10Start";

const words = (r: NscRow) => `${r.id} ${r.name} ${r.by} ${r.played} ${r.filled}`.toLowerCase();

export default function NiftyScalps10() {
  const [find, setFind] = useState("");
  const list = useMemo(() => {
    const q = find.trim().toLowerCase().split(/\s+/).filter(Boolean);
    return NSC_LIST.filter((r) => q.every((w) => words(r).includes(w)));
  }, [find]);
  return (
    <div className="nsc">
      <GlassPanel title={`${NSC_LIST.length} NIFTY option-buying scalps from YouTube · the rules`} note="NIFTY options · one lot (65) a trade, two where half is sold early · ₹10,00,000 each · paper">
        <p className="nsc-intro">
          {`Each strategy comes from a YouTube video and has its own paper account, trading forward from ${istTime(Date.parse(NSC_START) / 1000)} IST. None has been backtested and none is proven: the paper trades are the first test. They place no real orders.`}
        </p>
        <div className="nsc-tools">
          <label>Search<input type="search" value={find} onChange={(e) => setFind(e.target.value)} placeholder="Name, channel or word in the rule" /></label>
          <span role="status">{`${list.length} of ${NSC_LIST.length}`}</span>
        </div>
        <div className="nsc-scroll">
          <table className="nsc-tbl">
            <thead>
              <tr>
                <th scope="col">Strategy<span data-sort-mark="" hidden /></th>
                <th scope="col">How it trades here<span data-sort-mark="" hidden /></th>
                <th scope="col">What the video left open, and what was put in<span data-sort-mark="" hidden /></th>
              </tr>
            </thead>
            <tbody>
              {list.map((r) => (
                <tr key={r.id}>
                  <th scope="row" className="nsc-name">
                    {r.id}
                    <span className="nsc-title">{r.name}</span>
                    <a href={`https://www.youtube.com/watch?v=${r.video}`} target="_blank" rel="noreferrer">{r.by}</a>
                  </th>
                  <td>{r.played}</td>
                  <td>{r.filled}</td>
                </tr>
              ))}
              {!list.length && <tr><td colSpan={3}>No strategy matches this search.</td></tr>}
            </tbody>
          </table>
        </div>
      </GlassPanel>
      <style jsx global>{`
        .nsc { display: grid; grid-template-columns: minmax(0, 1fr); }
        .nsc-intro { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 10px; }
        .nsc-tools { display: flex; flex-wrap: wrap; gap: 10px; align-items: flex-end; margin: 0 0 10px; font-size: 12px; color: var(--text-muted); }
        .nsc-tools label { display: grid; gap: 3px; font-size: 11px; font-weight: 700; }
        .nsc-tools input { font: inherit; font-size: 12.5px; font-weight: 400; color: var(--text); background: var(--panel); border: 1px solid var(--panel-border); border-radius: 8px; padding: 6px 8px; width: 250px; max-width: 100%; }
        .nsc-tools span { padding-bottom: 7px; }
        .nsc-scroll { overflow-x: auto; }
        .nsc-tbl { width: 100%; min-width: 860px; border-collapse: collapse; font-size: 12px; line-height: 1.5; }
        .nsc-tbl th, .nsc-tbl td { text-align: left; padding: 8px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .nsc-tbl td { min-width: 280px; }
        .nsc-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; }
        .nsc-tbl [hidden] { display: none; }
        .nsc-tbl .nsc-name { width: 230px; font-weight: 600; }
        .nsc-title { display: block; font-weight: 400; line-height: 1.4; }
        .nsc-name a { display: block; font-size: 10.5px; font-weight: 400; color: var(--text-muted); text-decoration: underline; }
        @media (max-width: 640px) {
          .nsc .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .nsc .panel-note { white-space: normal; }
        }
      `}</style>
    </div>
  );
}
