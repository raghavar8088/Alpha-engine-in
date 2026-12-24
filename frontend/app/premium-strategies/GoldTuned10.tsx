"use client";

// The 50 best of the 400 tuned gold versions again at 10x (24 Dec 2026, the owner, on the table of those 50 at 10x: "add these strategies also
// to the paper trading"): each takes the trades of its 1x account, every position ten times as large. None passed a luck test. The accounts
// (source gold_tuned_10x, premium-paper-service/gold_tuned.py) show on the live board above this; here is their backtest at 10x by month.
// Data: ./goldTuned10Data.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { G10_BEFORE, G10_FIXED, G10_NAME, G10_ROWS } from "./goldTuned10Data";
import { GT10_START } from "./goldTunedStart";
import { istTime } from "./format";

const MONTHS = ["Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec (1–18)"];
const tone = (x: number) => (Math.abs(x) < 0.005 ? "" : x > 0 ? "up" : "dn");
/** "+642%", "−4.8%"; a figure that would read 0.0% keeps two decimals. */
function pc(x: number, d = 1): string {
  const digits = Math.abs(x) < 0.05 ? 2 : d;
  return `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(digits)}%`;
}
const FIXED = G10_ROWS.filter((r) => G10_FIXED[`${r[0]}-${r[1]}`]);

export default function GoldTuned10() {
  return (
    <div className="g10" id="gold-10x-table">
      <GlassPanel title="The 50 at 10x, month by month" note="1 Jun – 18 Dec 2026">
        <p className="g10-p">
          {`${G10_ROWS.length} paper accounts at 10x: the best of the 400 versions by their 1x result in these months. Each takes the same trades as its 1x account, with every position ten times as large. They trade forward from ${istTime(Date.parse(GT10_START) / 1000)} IST. An account's name ends in -10X, such as GLD-SF0466-V285-10X. The table is the backtest: Delta gold, Rs 10 lakh each, reinvested, after all costs.`}
        </p>
        <ul className="g10-notes">
          <li><b>Not proven.</b> They were picked because these months went well. Only the paper trades from now on are fair evidence.</li>
          <li><b>10x multiplies losses too.</b> {`At 10x, all ${G10_BEFORE.half} fell by half or more at some point between June 2009 and May 2026, and ${G10_BEFORE.ninety} of them by 90% or more.`}</li>
          <li>Many of them take the same trades, so they win and lose together.</li>
          <li>A <b>bold</b> version was up in every month.</li>
          <li>{`* ${FIXED.map((r) => `${r[0]} ${r[1]}`).join(" and ")} hold several trades at once. Here each position is sized on the money in the account when it opens, as the paper account does. An earlier copy of this table counted those trades one after another and showed ${FIXED.map((r) => `+${G10_FIXED[`${r[0]}-${r[1]}`]}%`).join(" and ")}.`}</li>
        </ul>
        <div className="g10-scroll">
          <table className="g10-tbl">
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col" className="l">Strategy</th>
                <th scope="col" className="l">Version</th>
                <th scope="col">Total at 10x</th>
                {MONTHS.map((m) => <th key={m} scope="col">{m}</th>)}
                <th scope="col">Months up (of 7)</th>
                <th scope="col">Deepest fall at 10x</th>
                <th scope="col">Total (1x)</th>
              </tr>
            </thead>
            <tbody>
              {G10_ROWS.map(([sid, vid, total, months, up, fall, one], i) => (
                <tr key={`${sid}-${vid}`}>
                  <td>{i + 1}</td>
                  <td className="l">{sid} <span className="g10-dim">{G10_NAME[sid]}</span></td>
                  <td className="l">{up === 7 ? <b>{vid}</b> : vid}{G10_FIXED[`${sid}-${vid}`] ? " *" : ""}</td>
                  <td className={tone(total)} data-sort={total}><b>{pc(total, 0)}</b></td>
                  {months.map((m, k) => (
                    <td key={MONTHS[k]} className={m == null ? "" : tone(m)} data-sort={m ?? ""}>
                      {m == null ? <span className="g10-dim">no trades</span> : pc(m)}
                    </td>
                  ))}
                  <td>{up}</td>
                  <td className="dn" data-sort={fall}>{pc(fall, 0)}</td>
                  <td className={tone(one)} data-sort={one}>{pc(one)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </GlassPanel>
      <style jsx global>{`
        .g10-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .g10-notes { margin: 0 0 12px; padding: 0 0 0 16px; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .g10-notes b { color: var(--text); }
        .g10-dim { color: var(--text-muted); font-size: 11.5px; }
        .g10-scroll { overflow-x: auto; }
        .g10-tbl { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 6px; }
        .g10-tbl th, .g10-tbl td { text-align: right; padding: 4px 7px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .g10-tbl .l { text-align: left; }
        .g10-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; }
        .g10-tbl td.up { color: var(--gain); }
        .g10-tbl td.dn { color: var(--loss); }
      `}</style>
    </div>
  );
}
