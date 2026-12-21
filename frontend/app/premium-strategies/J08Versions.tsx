"use client";

// The J08 best 10 versions (22 Dec 2026, the owner: "add these 10 versions to paper trading"): the best five of 500 optimised
// versions of J08-04 and of J08-03 (Lemonn's volume burst on NSE stocks). Their paper accounts (source j08_versions,
// backend/research/j08_versions_2026_12/jv_strategies.py) show on the live board above this; here are their rules and their
// backtest: the last six months month by month, and the years they were chosen on.
// Data: ./j08VersionsData.ts. Paper only: nothing here can place an order.
import GlassPanel from "../../components/GlassPanel";
import { istTime, rupees } from "./format";
import { J8V_BASE, J8V_LIST, J8V_TRIED, type J8vRow, type J8vStep } from "./j08VersionsData";
import { J8V_START } from "./j08VersionsStart";

const tone = (x: number) => (Math.abs(x) < 0.005 ? "" : x > 0 ? "up" : "dn");
const pc = (x: number, d = 2) => `${x > 0 ? "+" : x < 0 ? "−" : ""}${Math.abs(x).toFixed(d)}%`;
const money = (x: number) => (Math.round(x) === 0 ? "₹0" : `${x > 0 ? "+" : "−"}${rupees(Math.abs(x))}`);
const START_IST = istTime(Date.parse(J8V_START) / 1000);
const MONTH: Record<string, string> = {
  "2026-06": "June (from the 19th)", "2026-07": "July", "2026-08": "August", "2026-09": "September", "2026-10": "October",
  "2026-11": "November", "2026-12": "December (to the 18th)",
};
const SIX_MONTHS = 6;

/** What sets each version apart, in plain words; what all ten share stands in the text above the table. */
const RULES: Record<string, { pick: string; stocks: string; side: string; entry: string; stop: string; exit: string }> = {
  V485: { pick: "Volume above 1.5× the biggest candle of 10 days; the candle at least 1.5% wide", stocks: "2, most volume", side: "Candle's direction", entry: "09:20 – 14:45", stop: "Candle's other end, at most 2% away", exit: "All out at 2× the risk; stop to cost at 1×" },
  V242: { pick: "Volume above the biggest candle of 10 days; gap of 2% or more", stocks: "2, most volume", side: "Candle's direction", entry: "09:20 – 14:45", stop: "2% away", exit: "All out at 2× the risk; stop to cost at 1×" },
  V070: { pick: "Volume above 1.5× the biggest candle of 10 days; gap of 2% or more", stocks: "2, most volume against their usual first candle", side: "Both", entry: "09:20 – 14:45", stop: "0.67 of the candle's height away", exit: "From 2× the risk the stop follows 0.5× behind the best price; else 15:10" },
  V066: { pick: "Volume above 1.5× the biggest candle of 3 days; gap of 2% or more", stocks: "2, most volume", side: "Candle's direction", entry: "09:20 – 14:45", stop: "Candle's other end, at most 2% away", exit: "All out at 2× the risk; stop to cost at 1×" },
  V402: { pick: "Volume above 1.5× the biggest candle of 10 days; gap of 2% or more", stocks: "2, most volume", side: "Candle's direction", entry: "09:20 – 10:00", stop: "Middle of the candle", exit: "Half out at 2× the risk, the rest at cost or 15:10" },
  V442: { pick: "As V485: volume above 1.5× the biggest candle of 10 days; the candle at least 1.5% wide", stocks: "2, most volume", side: "Candle's direction", entry: "09:20 – 09:45", stop: "Candle's other end, at most 2% away", exit: "All out at 2× the risk; stop to cost at 1×" },
  V233: { pick: "Volume above 1.5× the biggest candle of 10 days; gap of 2% or more", stocks: "Up to 4, largest gap", side: "Candle's direction", entry: "09:20 – 14:45", stop: "0.75 of the candle's height away", exit: "From 2× the risk the stop follows 0.5× behind the best price; else 15:10" },
  V259: { pick: "Volume above 1.5× the biggest candle of 10 days; gap of 2% or more", stocks: "Up to 4, most volume", side: "Candle's direction", entry: "09:20 – 14:45", stop: "0.67 of the candle's height away", exit: "From 1.5× the risk the stop follows 1× behind the best price; else 15:10" },
  V003: { pick: "Volume above 1.5× the biggest candle of 5 days; gap of 2% or more", stocks: "2, most volume", side: "Both", entry: "09:20 – 09:45", stop: "2% away", exit: "All out at 2× the risk; stop to cost at 1×" },
  V416: { pick: "Volume above the biggest candle of 3 days; gap of 2% or more; price above ₹100", stocks: "2, most volume", side: "Both", entry: "09:30 – 10:00", stop: "Candle's other end, at most 1.5% away", exit: "Half out at 2× the risk, the rest at 15:10" },
};

function Cell({ r, d = 2 }: { r: J8vStep; d?: number }) {
  return (
    <td className={tone(r[2])} title={`${r[1]} trade${r[1] === 1 ? "" : "s"}; balance ${rupees(r[4])}`}>
      {pc(r[2], d)}<span className="j8-dim j8-rs">{money(r[3])}</span>
    </td>
  );
}

function SumRow({ r }: { r: J8vRow }) {
  const up = r.old.steps.filter((y) => y[2] > 0).length;
  return (
    <tr className={r.id === J8V_BASE[0].id ? "j8-ref" : undefined}>
      <td>{r.rank || ""}</td>
      <td className="l"><b>{r.id}</b>{r.rank ? null : <span className="j8-dim">{" "}the original, unchanged</span>}</td>
      <td>{r.six.trades}</td>
      <td>{r.six.win.toFixed(1)}%</td>
      <td className={tone(r.six.pct)}><b>{pc(r.six.pct)}</b></td>
      <td className={tone(r.six.pnl)}>{money(r.six.pnl)}</td>
      <td className={tone(r.six.pct)}>{pc(r.six.pct / SIX_MONTHS)} <span className="j8-dim">· {money(r.six.pnl / SIX_MONTHS)}</span></td>
      <td className="dn">{pc(r.six.fall)}</td>
      <td className={tone(r.six5)}>{pc(r.six5)}</td>
      <td>{r.old.trades.toLocaleString("en-US")}</td>
      <td className={tone(r.old.pct)}>{pc(r.old.pct, 1)}</td>
      <td className="dn">{pc(r.old.fall)}</td>
      <td>{up} of {r.old.steps.length}</td>
    </tr>
  );
}

/** A row a month (or year), a column a version, then the totals. */
function StepGrid({ of, first, name, caption, d }: { of: "six" | "old"; first: string; name: (k: string) => string; caption: string; d: number }) {
  return (
    <>
      <p className="j8-cap">{caption}</p>
      <div className="j8-scroll">
        <table className="j8-tbl j8-grid">
          <thead>
            <tr>
              <th scope="col" className="l">{first}</th>
              {J8V_LIST.map((s) => <th key={s.id} scope="col" title={s.id}>{s.vid}<span className="j8-dim j8-rs">{s.of}</span></th>)}
            </tr>
          </thead>
          <tbody>
            {J8V_LIST[0][of].steps.map((m, i) => (
              <tr key={m[0]}>
                <th scope="row" className="l">{name(m[0])}</th>
                {J8V_LIST.map((s) => <Cell key={s.id} r={s[of].steps[i]} d={d} />)}
              </tr>
            ))}
          </tbody>
          <tfoot>
            <tr className="j8-ref">
              <th scope="row" className="l">Total</th>
              {J8V_LIST.map((s) => <td key={s.id} className={tone(s[of].pct)}><b>{pc(s[of].pct, d)}</b><span className="j8-dim j8-rs">{money(s[of].pnl)}</span></td>)}
            </tr>
            {of === "six" && (
              <tr>
                <th scope="row" className="l">Average a month</th>
                {J8V_LIST.map((s) => <td key={s.id} className={tone(s.six.pct)}>{pc(s.six.pct / SIX_MONTHS)}<span className="j8-dim j8-rs">{money(s.six.pnl / SIX_MONTHS)}</span></td>)}
              </tr>
            )}
            <tr>
              <th scope="row" className="l">Trades</th>
              {J8V_LIST.map((s) => <td key={s.id}>{s[of].trades.toLocaleString("en-US")}</td>)}
            </tr>
            <tr>
              <th scope="row" className="l">{of === "six" ? "Months up / down" : "Years up / down"}</th>
              {J8V_LIST.map((s) => <td key={s.id}>{s[of].steps.filter((m) => m[2] > 0).length} / {s[of].steps.filter((m) => m[2] < 0).length}</td>)}
            </tr>
          </tfoot>
        </table>
      </div>
    </>
  );
}

export default function J08Versions() {
  const best = (of: string) => Math.max(...J8V_LIST.filter((s) => s.of === of).map((s) => s.six.pct));
  const worse = J8V_LIST.map((s) => s.six5);
  return (
    <div className="j8">
      <GlassPanel title="J08 best 10 versions · backtest" note="NSE stocks · intraday · ₹10 lakh each">
        <p className="j8-intro">
          {`J08-04 and J08-03 look for a volume burst: a stock whose first five-minute candle (09:15 to 09:20) trades more shares than any candle of the days before. Each got ${J8V_TRIED.per} versions, chosen on 1 Jan 2020 – 18 Jun 2026; these are the best five of each by the six months after that. Each trades its own ₹10 lakh of paper money from ${START_IST} IST.`}
        </p>
        <ul className="j8-notes">
          <li>{`Not proven. They are the best 10 of 1,000 versions: with no edge at all, the best of ${J8V_TRIED.per} would still have shown about ${pc(J8V_TRIED.luck["J08-04"], 0)} in these six months. The best here made ${pc(best("J08-04"), 1)} and ${pc(best("J08-03"), 1)}, and the average version ${pc((J8V_TRIED.avg["J08-04"] + J8V_TRIED.avg["J08-03"]) / 2, 1)}.`}</li>
          <li>These six months ranked them, so only the paper trades from 22 Dec 2026 are a fair test.</li>
          <li>{`Priced on Angel One's five-minute candles of 287 NSE stocks, each day the 200 most traded, after Angel One's charges and 0.02% slippage a side. With 0.05% slippage the ten made ${pc(Math.min(...worse), 1)} to ${pc(Math.max(...worse), 1)}.`}</li>
          <li>Paper only: these accounts place no real orders.</li>
        </ul>
        <p className="j8-cap">₹10 lakh at the start of each period, at most 4 trades open at once. Last 6 months: 19 Jun – 18 Dec 2026. Earlier: 1 Jan 2020 – 18 Jun 2026, where the versions were chosen.</p>
        <div className="j8-scroll">
          <table className="j8-tbl j8-sum">
            <thead>
              <tr>
                <th scope="col">#</th>
                <th scope="col" className="l">Version</th>
                <th scope="col">Trades, 6 months</th>
                <th scope="col">Won</th>
                <th scope="col">Last 6 months</th>
                <th scope="col">Profit</th>
                <th scope="col">Average a month</th>
                <th scope="col">Worst fall</th>
                <th scope="col">With 0.05% slippage</th>
                <th scope="col">Earlier: trades</th>
                <th scope="col">Earlier: total</th>
                <th scope="col">Earlier: worst fall</th>
                <th scope="col">Years up</th>
              </tr>
            </thead>
            <tbody>
              {J8V_LIST.map((s) => <SumRow key={s.id} r={s} />)}
            </tbody>
            <tfoot>
              {J8V_BASE.map((s) => <SumRow key={s.id} r={s} />)}
            </tfoot>
          </table>
        </div>
      </GlassPanel>
      <GlassPanel title="Month by month · 19 Jun – 18 Dec 2026" note="% and ₹ profit or loss · ₹10 lakh from 19 Jun">
        <StepGrid of="six" first="Month" name={(k) => MONTH[k] ?? k} d={2} caption="Hover a cell for its trades and balance." />
      </GlassPanel>
      <GlassPanel title="Year by year · 1 Jan 2020 – 18 Jun 2026" note="% and ₹ profit or loss · ₹10 lakh from 1 Jan 2020">
        <StepGrid of="old" first="Year" name={(k) => (k === "2026" ? "2026 (to 18 Jun)" : k)} d={1} caption="The versions were chosen on these years, so they flatter them." />
      </GlassPanel>
      <GlassPanel title="What each version does" note="J08-04 takes a quick profit · J08-03 holds to 15:10">
        <p className="j8-intro">
          All ten: at 09:20 they pick the day&apos;s stocks, whose first candle must have a body of at least half its height. A buy order waits 0.05% above that candle&apos;s high and a sell order 0.05% below its low; a version that trades only in the candle&apos;s direction places one of them. Everything is closed by 15:10. The risk is the distance from the entry to the stop.
        </p>
        <div className="j8-scroll">
          <table className="j8-tbl j8-rules">
            <thead>
              <tr>
                <th scope="col" className="l">Version</th>
                <th scope="col" className="l">First candle must have</th>
                <th scope="col" className="l">Stocks a day</th>
                <th scope="col" className="l">Side</th>
                <th scope="col" className="l">Entry</th>
                <th scope="col" className="l">Stop</th>
                <th scope="col" className="l">Exit</th>
              </tr>
            </thead>
            <tbody>
              {J8V_LIST.map((s) => {
                const r = RULES[s.vid];
                return (
                  <tr key={s.id}>
                    <th scope="row" className="l">{s.id}</th>
                    <td className="l">{r.pick}</td>
                    <td className="l">{r.stocks}</td>
                    <td className="l">{r.side}</td>
                    <td className="l j8-still">{r.entry}</td>
                    <td className="l">{r.stop}</td>
                    <td className="l">{r.exit}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </GlassPanel>
      <style jsx global>{`
        .j8-intro { font-size: 13px; line-height: 1.6; color: var(--text-muted); margin: 0 0 8px; }
        .j8-notes { margin: 0 0 12px; padding: 0; list-style-position: inside; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .j8-dim { color: var(--text-muted); font-size: 11.5px; font-weight: 400; }
        .j8-scroll { overflow-x: auto; }
        .j8-tbl { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; margin: 4px 0 10px; }
        .j8-tbl th, .j8-tbl td { text-align: right; padding: 4px 6px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .j8-tbl .l { text-align: left; }
        .j8-tbl thead th { font-size: 11px; color: var(--text-muted); font-weight: 700; vertical-align: bottom; }
        .j8-tbl tbody th, .j8-tbl tfoot th { font-weight: 600; }
        .j8-tbl td.up { color: var(--gain); }
        .j8-tbl td.dn { color: var(--loss); }
        .j8-tbl tr.j8-ref td, .j8-tbl tr.j8-ref th { border-top: 2px solid var(--panel-border); }
        .j8-tbl.j8-sum thead th { white-space: normal; max-width: 92px; }
        .j8-grid td, .j8-grid th { vertical-align: top; line-height: 1.35; }
        .j8-rs { display: block; }
        .j8-tbl.j8-rules { min-width: 980px; }
        .j8-tbl.j8-rules td { white-space: normal; vertical-align: top; line-height: 1.45; }
        .j8-tbl.j8-rules td.j8-still, .j8-tbl.j8-rules th { white-space: nowrap; vertical-align: top; }
        .j8-cap { font-size: 11.5px; line-height: 1.5; color: var(--text-muted); margin: 0; }
        .j8 > * + * { margin-top: 12px; }
        @media (max-width: 640px) {
          .j8 .panel-head { flex-wrap: wrap; row-gap: 2px; }
          .j8 .panel-note { white-space: normal; }
        }
      `}</style>
    </div>
  );
}
