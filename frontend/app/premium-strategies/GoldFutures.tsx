"use client";

// The ten gold futures strategies from YouTube at 10x (25 Dec 2026, the owner, on the tables of their 500 versions each: "add these strategies
// for the paper trading"): the 50 best of the last six months, the ten best of the last month and the best version of each of the ten. The
// accounts (source gold_futures_10x, premium-paper-service/gold_futures.py) show on the live board above this; here are the three tables, each
// with the same months on Delta's own prices. None passed a luck test. Data: ./goldFuturesData.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { GF_BEST, GF_BEST_DAYS, GF_MONTH, GF_MONTH_DAYS, GF_NAME, GF_SIX, type GfDay, type GfRow } from "./goldFuturesData";
import { GF10_START } from "./goldFuturesStart";
import { istTime } from "./format";

const tone = (x: number) => (Math.abs(x) < 0.005 ? "" : x > 0 ? "up" : "dn");
/** "+1,881%", "−4.8%" */
const pc = (x: number, d = 0) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toLocaleString("en-US", { minimumFractionDigits: d, maximumFractionDigits: d })}%`;
/** Whole per cents, but never a rounded "−100%" for an account that is not empty. */
const whole = (x: number) => pc(x, Number.isInteger(x) ? 0 : 1);
/** A 0 in these tables is a strategy that made no trades in that time (each one checked on 25 Dec 2026), never a break-even. */
const orNone = (x: number, txt: string) => (x === 0 ? "no trades" : txt);
const version = (id: string) => (id.endsWith("V000") ? "original" : id.slice(5));
const COUNT = new Set([...GF_SIX, ...GF_MONTH, ...GF_BEST].map((r) => r[0])).size;
const LOST = GF_SIX.filter((r) => r[8] === null || r[8] < 0).length;
const EMPTY = GF_SIX.filter((r) => r[8] === null).length;
const WORD = ["none", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten"];

function Results({ rows, other, days }: { rows: GfRow[]; other?: string; days?: boolean }) {
  return (
    <div className="gf-scroll">
      <table className="gf-tbl">
        <thead>
          <tr>
            <th scope="col">#</th>
            <th scope="col" className="l">Strategy</th>
            <th scope="col">Return at 10x</th>
            <th scope="col" title="The same months on Delta Exchange's own gold prices (XAUTUSD) with its fees and funding, starting flat, as the paper account trades">10x on Delta&apos;s prices</th>
            <th scope="col" title="The deepest fall from a peak on the way, open trades included">Worst fall</th>
            <th scope="col">Return at 1x</th>
            <th scope="col">Trades won</th>
            {days && <th scope="col">Days up / down</th>}
            <th scope="col">Longest hold</th>
            {other && <th scope="col">{other}</th>}
            <th scope="col" className="l">What changes</th>
          </tr>
        </thead>
        <tbody>
          {rows.map(([id, ten, delta, fall, one, won, n, hold, last, words, ud], i) => (
            <tr key={id}>
              <td>{i + 1}</td>
              <td className="l" title={`Paper account ${id}-10X`}>{GF_NAME[id.slice(0, 4)]} <b>{version(id)}</b></td>
              <td className={tone(ten)} data-sort={ten}><b>{pc(ten)}</b></td>
              <td className={tone(delta)} data-sort={delta}>{orNone(delta, pc(delta))}</td>
              <td className="dn" data-sort={fall}>{pc(fall)}</td>
              <td className={tone(one)} data-sort={one}>{pc(one, 1)}</td>
              <td data-sort={won / n}>{won} of {n}</td>
              {days && <td data-sort={parseInt(ud, 10)}>{ud}</td>}
              <td data-sort={parseInt(hold, 10) || 0}>{hold}</td>
              {other && <td className={last === null ? "dn" : tone(last)} data-sort={last ?? -100}>{last === null ? "wiped out" : orNone(last, whole(last))}</td>}
              <td className="l w">{words}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

/** One day a row, in order: not sortable (a [data-sort-mark] in each header cell), the month under them. */
function Days({ rows, days, names }: { rows: GfRow[]; days: GfDay[]; names?: boolean }) {
  return (
    <div className="gf-scroll">
      <table className="gf-tbl">
        <thead>
          <tr>
            <th scope="col" className="l">Day<span data-sort-mark="" hidden /></th>
            {rows.map((r) => <th key={r[0]} scope="col">{names ? <>{GF_NAME[r[0].slice(0, 4)]}<br /></> : null}{version(r[0])}<span data-sort-mark="" hidden /></th>)}
          </tr>
        </thead>
        <tbody>
          {days.map(([d, x]) => (
            <tr key={d}>
              <td className="l">{d}</td>
              {x.map((v, k) => <td key={rows[k][0]} className={v === null ? "gf-dim" : tone(v)}>{v === null ? "–" : pc(v, 1)}</td>)}
            </tr>
          ))}
          <tr className="gf-sum">
            <td className="l">Month</td>
            {rows.map((r) => <td key={r[0]} className={tone(r[1])}>{pc(r[1])}</td>)}
          </tr>
        </tbody>
      </table>
    </div>
  );
}

export default function GoldFutures() {
  return (
    <div className="gf" id="gold-futures-tables">
      <GlassPanel title="The 50 best at 10x" note="24 Jun – 23 Dec 2026">
        <p className="gf-p">
          {`These three tables give ${COUNT} strategies, each with its own paper account at 10x (Rs 10 lakh). A strategy in two tables has one account. An account's name starts with GF and ends in -10X, such as ${GF_SIX[0][0]}-10X. Gold's market is shut for Christmas, so the first session is ${istTime(Date.parse(GF10_START) / 1000)} IST.`}
        </p>
        <ul className="gf-notes">
          <li><b>Not proven.</b> {`They were picked because these months went well. At 10x from January 2021 to 23 June 2026, ${LOST} of these 50 lost money, ${WORD[EMPTY] ?? EMPTY} of them everything.`}</li>
          <li><b>10x can empty an account.</b> If gold moves about 9.5% against an open trade, all its money is gone and it stops trading.</li>
          <li>The tables use spot gold prices with gold futures&apos; costs. The paper accounts trade gold on Delta Exchange, so <b>10x on Delta&apos;s prices</b> shows the same months there, after its fees.</li>
          <li>Many of them take the same trades, so they win and lose together.</li>
          <li>In the rules, 0.75x means 0.75 times gold&apos;s average day range of the last 14 days. Clock times are New York&apos;s: 18:00 there is 04:30 IST in winter and 03:30 IST in summer.</li>
        </ul>
        <Results rows={GF_SIX} other="10x before that (from 2021)" />
      </GlassPanel>
      <GlassPanel title="The ten best of the last month at 10x" note="24 Nov – 23 Dec 2026">
        <p className="gf-p">All ten are versions of the False breakout. The second table gives each day&apos;s change; a dash is a day without a trade.</p>
        <Results rows={GF_MONTH} days />
        <Days rows={GF_MONTH} days={GF_MONTH_DAYS} />
      </GlassPanel>
      <GlassPanel title="The best version of each of the ten strategies at 10x" note="24 Nov – 23 Dec 2026">
        <Results rows={GF_BEST} other="The original at 10x" days />
        <Days rows={GF_BEST} days={GF_BEST_DAYS} names />
      </GlassPanel>
      <style jsx global>{`
        .gf { display: grid; gap: 14px; grid-template-columns: minmax(0, 1fr); }
        .gf-p { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .gf-notes { margin: 0 0 12px; padding: 0 0 0 16px; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .gf-notes b { color: var(--text); }
        .gf-scroll { overflow-x: auto; }
        .gf-tbl { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .gf-tbl th, .gf-tbl td { text-align: right; padding: 4px 7px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .gf-tbl .l { text-align: left; }
        .gf-tbl td.w { white-space: normal; min-width: 340px; color: var(--text-muted); font-size: 11.5px; }
        .gf-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; }
        .gf-tbl td.up { color: var(--gain); }
        .gf-tbl td.dn { color: var(--loss); }
        .gf-tbl td.gf-dim { color: var(--text-muted); }
        .gf-tbl .gf-sum td { font-weight: 700; border-top: 1px solid var(--panel-border); }
      `}</style>
    </div>
  );
}
