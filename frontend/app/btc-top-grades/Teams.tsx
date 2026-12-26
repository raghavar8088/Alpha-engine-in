"use client";

// BTC Top Grades -> What is inside (26 Dec 2026): the versions that share each account's money, with the settings the paper desk trades. Data:
// ./btgTeams.ts, generated from the desk's own rows (premium-paper-service/btc_top_grades_rows.py).
import { useState } from "react";
import GlassPanel from "../../components/GlassPanel";
import { ScrollBox } from "../../components/TopScrollbar";
import { BTG_ACCOUNTS, BTG_IDEAS, BTG_VERSIONS } from "./btgTeams";

const HEADS = ["Chart", "Trades", "Only when (India time)", "How it gets in", "Stop", "Target", "How the stop moves", "Longest hold", "The most a stop may cost"];
const WIDE = [1, 1, 2, 3, 2, 2, 2, 1, 1];      // 1 as it comes, 2 middle, 3 wide

export default function Teams() {
  const [n, setN] = useState(0);
  const rows = BTG_ACCOUNTS[n];
  const count = BTG_IDEAS.map((_, k) => rows.filter(([v]) => BTG_VERSIONS[v][0] === k).length);
  return (
    <>
      <GlassPanel title="How an account works" note="the same for both sets">
        <ul className="btg-ul">
          <li>Each account is a team: up to 36 versions of nine chart rules share its money. Most of them put the whole account behind a trade, so usually one trade is open at a time.</li>
          <li>A version can only use money that is free. If less than a fifth of what it wants is free, the account leaves that trade out. When two want the money in the same minute, the lower number goes first.</li>
          <li>When a stop would cost more than the version allows, the position is made smaller.</li>
          <li><b>10x:</b> the same trades with ten times the money. If bitcoin moves about 9.5% against a full position, the money is gone, the exchange closes everything and that account stops.</li>
          <li>Signals come from finished candles. Costs: Delta&apos;s fees (0.059% a market order, 0.0236% a limit order), slippage and funding every 8 hours.</li>
        </ul>
      </GlassPanel>
      <GlassPanel title="The nine rules" note="each for buys; sells are the mirror image">
        <dl className="btg-ideas">
          {BTG_IDEAS.map(([name, what, all]) => <div key={name}><dt>{name}</dt><dd>{`${what[0].toUpperCase()}${what.slice(1)}. ${all} versions in the ten accounts.`}</dd></div>)}
        </dl>
      </GlassPanel>
      <div className="ps-chips" role="tablist" aria-label="Account">
        {BTG_ACCOUNTS.map((a, i) => (
          <button key={i} type="button" role="tab" aria-selected={n === i} className={`ps-chip${n === i ? " on" : ""}`} onClick={() => setN(i)}>{`#${i + 1} · ${a.length} versions`}</button>
        ))}
      </div>
      <GlassPanel title={`Inside account #${n + 1}`} note={`BTG-${String(n + 1).padStart(2, "0")} and BTG-${String(n + 1).padStart(2, "0")}-10X`}>
        <p className="btg-p">{`${rows.length} versions: ${BTG_IDEAS.map(([name], k) => [name, count[k]] as const).filter(([, c]) => c).sort((a, b) => b[1] - a[1]).map(([name, c]) => `${c} of ${name}`).join(", ")}.`}</p>
        <ScrollBox className="ps-scroll">
          <table className="ps-table btg-rules">
            <thead><tr><th scope="col">#</th><th scope="col">Rule</th><th scope="col" title="How much of the account it puts behind a trade">Share</th>{HEADS.map((h) => <th key={h} scope="col">{h}</th>)}</tr></thead>
            <tbody>
              {rows.map(([v, share], i) => {
                const [idea, ...cells] = BTG_VERSIONS[v];
                return (
                  <tr key={i}>
                    <td>{i + 1}</td>
                    <td><b>{BTG_IDEAS[idea][0]}</b></td>
                    <td data-sort={share}>{share}%</td>
                    {cells.map((c, k) => <td key={k} className={WIDE[k] === 3 ? "btg-how" : WIDE[k] === 2 ? "btg-mid" : undefined}>{c}</td>)}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </ScrollBox>
        <p className="ps-foot">
          &quot;Usual candle&quot;: the average size of the last 14 candles (ATR). &quot;The stop&quot; in the target and stop columns is the distance from the entry to the first stop. Calm or active market: the last 24 hours moved less or more than
          usual for the last 30 days. The times are for the entry only.
        </p>
      </GlassPanel>
    </>
  );
}
