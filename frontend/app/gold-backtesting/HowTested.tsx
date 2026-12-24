"use client";

// Gold BACKTESTING -> How it was tested (25 Dec 2026): what every number in this module rests on - the prices, the costs, the money rule, 10x,
// what is kept - and each study's own way of choosing its versions (index.json, written by the exporter from the studies' records).
import GlassPanel from "../../components/GlassPanel";
import { inr, tone } from "../premium-strategies/format";
import { count, nameOf, pc, shortName } from "./GbShell";
import { CAPITAL, type GbIndex } from "./gbData";

export default function HowTested({ index }: { index: GbIndex }) {
  const S = index.studies;
  const total = (f: (s: GbIndex["studies"][number]) => number) => S.reduce((n, s) => n + f(s), 0);
  const names = Object.keys(index.rules);
  return (
    <>
      <GlassPanel title="In short">
        <ul className="gb-ul">
          <li><b>The test.</b> 1 June to 18 December 2026, on Delta Exchange India&apos;s own gold price (XAUTUSD), minute by minute.</li>
          <li><b>The years before.</b> June 2009 to May 2026 on spot gold (XAUUSD, from Dukascopy), because Delta&apos;s gold contract is too new.</li>
          <li>
            <b>The money.</b>{" "}
            {`Each version starts with ${inr(CAPITAL).replace("+", "")} and puts every result back in. A trade's size is the money in the account when it opens. If a version can hold several trades at once, the money is split equally between them.`}
          </li>
          <li><b>10x.</b> The same trades with every position, and its costs, ten times as large. An account that falls to 1% of its start is marked &quot;wiped out&quot;.</li>
          <li><b>Costs.</b> Delta&apos;s fee as charged on real trades (0.009% plus 18% GST, each side), the spread, slippage and funding. Every result is after them.</li>
          <li><b>Delays.</b> A trade is filled as late as the real-money desks fill theirs: about two and a half minutes after the signal, and about 20 seconds for the Factory (SF) strategies.</li>
          <li><b>&quot;Slow fills, 1.5x costs&quot;.</b> The same months again, filled as late as the slowest tenth of real fills, with every cost one and a half times as high. A version that loses here has no room for bad luck.</li>
          <li><b>&quot;On spot gold&quot;.</b> The same months on the other gold price. A result that shows on one price only is probably luck.</li>
          <li><b>Days and months</b> are Indian ones, and a trade counts on the day it closed. The data end on 19 December at 5:30 AM IST, so a few trades close on the 19th. Of the trades still open then, some were closed at the last price (their reason reads &quot;End of the data&quot;); the others are left out, and the row says how many.</li>
        </ul>
      </GlassPanel>

      <GlassPanel title="What is kept here" note={`${count(names.length)} strategies`}>
        <ul className="gb-ul">
          <li>Every trade of 1 June to 18 December 2026, for every version: times, prices, stop, target, why it closed, costs and result.</li>
          <li>Every version&apos;s result in each year since 2009, on spot gold.</li>
          <li>Every trade since 2009, on spot gold, for the originals and for the versions in the top 20 tables.</li>
          <li>Not kept: the trades of 2009 to May 2026 for the other versions (their yearly results are), and the versions that were tried and not chosen.</li>
        </ul>
        <div className="gb-box">
          <table className="gb-tbl">
            <thead>
              <tr>
                <th scope="col" className="l">Study</th><th scope="col" className="l">Date</th><th scope="col">Strategies</th><th scope="col">Versions</th><th scope="col">Made money</th>
                <th scope="col">Beat their original</th><th scope="col">Best at 1x</th><th scope="col" className="l">Best version</th><th scope="col">Trades kept</th>
              </tr>
            </thead>
            <tbody>
              {S.map((s) => {
                const best = s.strategies.reduce((a, x) => (x.best[1] > a.best[1] ? x : a), s.strategies[0]);
                const beat = s.strategies.reduce((n, x) => n + x.beat, 0);
                return (
                  <tr key={s.id}>
                    <td className="l"><b>{s.tab}</b></td>
                    <td className="l" data-sort={Date.parse(s.date)}>{s.date}</td>
                    <td>{count(s.strategies.length)}</td>
                    <td>{count(s.versions)}</td>
                    <td data-sort={s.up / s.versions}>{count(s.up)}<span className="gb-rs">{`${((100 * s.up) / s.versions).toFixed(0)}%`}</span></td>
                    <td data-sort={beat / s.versions}>{count(beat)}<span className="gb-rs">{`${((100 * beat) / s.versions).toFixed(0)}%`}</span></td>
                    <td className={tone(best.best[1])} data-sort={best.best[1]}><b>{pc(best.best[1])}</b></td>
                    <td className="l">{`${best.sid} ${best.best[0]}`}<span className="gb-nm">{shortName(nameOf(index, best.sid))}</span></td>
                    <td>{count(s.trades)}</td>
                  </tr>
                );
              })}
            </tbody>
            <tfoot>
              <tr className="gb-orig">
                <td className="l"><b>All</b></td><td /><td>{count(names.length)}</td><td>{count(total((s) => s.versions))}</td><td>{count(total((s) => s.up))}</td>
                <td>{count(total((s) => s.strategies.reduce((n, x) => n + x.beat, 0)))}</td><td /><td /><td>{count(total((s) => s.trades))}</td>
              </tr>
            </tfoot>
          </table>
        </div>
      </GlassPanel>

      {S.map((s) => (
        <GlassPanel key={s.id} title={s.title} note={s.date}>
          <p className="gb-p">{s.what}</p>
          <ul className="gb-ul">
            {(s.how.includes(s.luck) ? s.how : [...s.how, s.luck]).map((h) => <li key={h}>{h}</li>)}
          </ul>
        </GlassPanel>
      ))}
    </>
  );
}
