"use client";

// The 20 best gold strategies with their own numbers changed (24 Dec 2026, the owner, on the study's 20 tables: "add these strategies for
// paper trading"): each table's best twenty of 500 versions, 400 paper accounts. None passed a luck test. The accounts (source
// gold_tuned_versions, premium-paper-service/gold_tuned.py) show on the live board above this; here are the 20 tables they come from.
// Data: ./goldTunedData.ts. Paper only: nothing here can place an order.
import { useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { GT_TABLES, type GtRow } from "./goldTunedData";
import { GT_START } from "./goldTunedStart";
import { istTime } from "./format";

const tone = (x: number) => (Math.abs(x) < 0.05 ? "" : x > 0 ? "up" : "dn");
/** "+15.3%", "−28%"; a whole-number column keeps one decimal under 1%, so -0.3% never reads as -0%. */
function pc(x: number, d = 1): string {
  const digits = d === 0 && Math.abs(x) < 1 ? 1 : d;
  const s = Math.abs(x).toLocaleString("en-US", { minimumFractionDigits: digits, maximumFractionDigits: digits });
  return Number(s.replace(/,/g, "")) === 0 ? "0.0%" : `${x > 0 ? "+" : "−"}${s}%`;
}
const VERSIONS = GT_TABLES.reduce((n, t) => n + t.rows.length - 1, 0);

export default function GoldTuned() {
  const [sid, setSid] = useState<string>("all");
  const shown = sid === "all" ? GT_TABLES : GT_TABLES.filter((t) => t.sid === sid);
  return (
    <div className="gt" id="gold-tuned-tables">
      <GlassPanel title="The 20 backtest tables" note="1 Jun – 18 Dec 2026">
        <p className="gt-p">
          {`${VERSIONS} paper accounts: the best 20 of 500 changed versions of each strategy. They trade forward from ${istTime(Date.parse(GT_START) / 1000)} IST. An account's name is the strategy and the version, such as GLD-SF0466-V285. The 20 originals already had their own accounts. The tables below are the backtest: Delta gold, 1 June to 18 December 2026, Rs 10 lakh each, reinvested, after all costs.`}
        </p>
        <ul className="gt-notes">
          <li><b>Not proven.</b> These are the best of 10,000 tries on the same months, so good numbers were bound to turn up. Only the paper trades from now on are fair evidence.</li>
          <li>Many versions of one strategy take the same trades, so they win and lose together.</li>
          <li>Months up is out of 7 (December runs to the 18th).</li>
          <li>On spot gold is the same version over the same months on a second gold price. If it is far below the 1x column, trust that version less.</li>
          <li>A <b>bold</b> version was up in at least 6 of the 7 months, up in both 2009–2020 and 2021–May 2026, and made at least three-quarters as much on spot gold.</li>
          <li>These accounts trade at 1x. The 50 best of them also have accounts at 10x, in the view &quot;Top 50 gold versions at 10x&quot;.</li>
          <li>The 10x columns are counted as an account would trade them. PR-12 and SF0228 are lower here than in earlier copies of these tables, which counted trades open at the same time one after another.</li>
        </ul>
        <details className="gt-key">
          <summary>What the short words mean</summary>
          <ul className="gt-notes">
            <li>ATR 1.1x: trades only when gold&apos;s 1-hour ATR is over 1.1 times its 30-day median.</li>
            <li>RSI 25-75: trades only when the 1-hour RSI is between those levels. RSI agrees: buys above 50, sells below 50.</li>
            <li>Stop 2x: twice as far as the original&apos;s stop. Target 3R: three times the original&apos;s stop distance. Out by 8h: closed within 8 hours.</li>
            <li>With an EMA, an SMA or the 24h move: trades in that direction only. Against: the opposite.</li>
            <li>At 24h edge: buys in the top third of the last 24 hours&apos; range, sells in the bottom third.</li>
            <li>Last 30 trades up: trades only while its last 30 trades made money.</li>
            <li>Hours are IST unless marked UTC. &quot;No Monday&quot; means the UTC day, which starts at 5:30 AM IST.</li>
          </ul>
        </details>
        <div className="ps-chips gt-pick" role="group" aria-label="Strategy">
          <button className={`ps-chip${sid === "all" ? " on" : ""}`} aria-pressed={sid === "all"} onClick={() => setSid("all")}>All 20 tables</button>
          {GT_TABLES.map((t) => (
            <button key={t.sid} className={`ps-chip${sid === t.sid ? " on" : ""}`} aria-pressed={sid === t.sid} onClick={() => setSid(t.sid)}>{t.sid}</button>
          ))}
        </div>
        {shown.map((t) => (
          <section key={t.sid}>
            <h3 className="gt-h">{`${GT_TABLES.indexOf(t) + 1}. ${t.sid} ${t.name}`}</h3>
            <div className="gt-scroll">
              <table className="gt-tbl">
                <caption className="gt-cap">{`${t.up} of 500 versions made money, ${t.beat} beat the original.${t.all ? ` ${t.all}` : ""}`}</caption>
                <thead>
                  <tr>
                    <th scope="col">#</th>
                    <th scope="col" className="l">Version</th>
                    <th scope="col">1x</th>
                    <th scope="col">10x</th>
                    <th scope="col">Months up</th>
                    <th scope="col">Trades</th>
                    <th scope="col">Deepest fall at 10x</th>
                    <th scope="col">On spot gold (1x)</th>
                    <th scope="col" className="w">What changes</th>
                  </tr>
                </thead>
                <tbody>
                  {t.rows.map((r: GtRow, i) => {
                    const [vid, one, ten, months, trades, fall, spot, good, words] = r;
                    return (
                      <tr key={vid} className={i === 0 ? "gt-orig" : ""}>
                        <td data-sort={i}>{i || ""}</td>
                        <td className="l">{i === 0 ? <b>Original</b> : good ? <b>{vid}</b> : vid}</td>
                        <td className={tone(one)} data-sort={one}>{pc(one)}</td>
                        <td className={tone(ten)} data-sort={ten}>{pc(ten, 0)}</td>
                        <td>{months}</td>
                        <td>{trades}</td>
                        <td className="dn" data-sort={fall}>{pc(fall, 0)}</td>
                        <td className={tone(spot)} data-sort={spot}>{pc(spot)}</td>
                        <td className="w">{i === 0 ? "" : words}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          </section>
        ))}
      </GlassPanel>
      <style jsx global>{`
        .gt-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .gt-notes { margin: 0 0 12px; padding: 0 0 0 16px; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .gt-notes b { color: var(--text); }
        .gt-key { margin: 0 0 12px; font-size: 12px; color: var(--text-muted); }
        .gt-key summary { cursor: pointer; font-weight: 700; margin-bottom: 6px; }
        .gt-pick { margin-bottom: 8px; }
        .gt-h { font-size: 13px; margin: 16px 0 2px; }
        .gt-scroll { overflow-x: auto; }
        .gt-tbl { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .gt-tbl th, .gt-tbl td { text-align: right; padding: 4px 8px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .gt-tbl .l { text-align: left; }
        .gt-tbl .w { text-align: left; white-space: normal; min-width: 240px; width: 42%; }
        .gt-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; }
        .gt-tbl td.up { color: var(--gain); }
        .gt-tbl td.dn { color: var(--loss); }
        .gt-tbl tr.gt-orig td { background: var(--canvas-soft); }
        .gt-cap { caption-side: top; text-align: left; font-size: 11.5px; color: var(--text-muted); padding: 0 0 4px; }
      `}</style>
    </div>
  );
}
