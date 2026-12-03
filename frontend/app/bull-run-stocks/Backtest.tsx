"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Any, day, fetchRecord, fmt, inr, pct, signClass } from "../../lib/bullRun";
import { LineChart } from "./charts";

const PER: [string, string][] = [["all", "All 2016-2026"], ["dev", "2016-2020 (development)"], ["val", "2021-2023 (validation)"], ["hold", "2024-2026 (hold-out)"]];
const STAGE = { "1": "Accumulation", "2": "Early", "3": "Confirmed", "4": "Strong", "5": "Accelerating", "6": "Mature", "7": "Overextended", "8": "Weakening", "9": "Ended / downtrend" } as Record<string, string>;
const HZ: [string, string][] = [["1w", "1W"], ["1m", "1M"], ["3m", "3M"], ["6m", "6M"], ["1y", "1Y"], ["2y", "2Y"], ["3y", "3Y"]];

function EventTable({ b }: { b: Any }) {
  return (
    <div className="brs-scroll">
      <table className="brs-mini">
        <thead><tr><th>Period</th><th>Events</th>{HZ.map(([k, l]) => <th key={k}>{l} median</th>)}<th>6M vs median stock</th>
          <th>6M beat median stock</th><th>6M vs NIFTY 50</th><th>1Y vs median stock</th><th>20% before −15%</th><th>Worst-year dip (median)</th></tr></thead>
        <tbody>{PER.map(([k, l]) => {
          const x = b?.[k];
          if (!x) return null;
          return (
            <tr key={k}>
              <td>{l}</td><td>{fmt(x.n, 0)}</td>
              {HZ.map(([h]) => <td key={h} className={signClass(x[h]?.median)}>{pct(x[h]?.median)}</td>)}
              <td className={signClass(x["6m"]?.x_median_stock)}>{pct(x["6m"]?.x_median_stock)}</td>
              <td>{x["6m"]?.beat_median_stock != null ? `${x["6m"].beat_median_stock}%` : "—"}</td>
              <td className={signClass(x["6m"]?.x_nifty50)}>{pct(x["6m"]?.x_nifty50)}</td>
              <td className={signClass(x["1y"]?.x_median_stock)}>{pct(x["1y"]?.x_median_stock)}</td>
              <td>{x.accuracy_20_before_15 != null ? `${x.accuracy_20_before_15}%` : "—"}</td>
              <td>{pct(x.mdd1y_median)}</td>
            </tr>
          );
        })}</tbody>
      </table>
    </div>
  );
}

function GroupTable({ title, groups, label }: { title: string; groups: Record<string, Any>; label?: (k: string) => string }) {
  return (
    <div className="card">
      <h3>{title}</h3>
      <div className="brs-scroll">
        <table className="brs-mini">
          <thead><tr><th>Group</th><th>Events</th><th>6M median</th><th>6M vs median stock</th><th>1Y vs median stock</th><th>3Y median</th><th>20% before −15%</th></tr></thead>
          <tbody>{Object.entries(groups ?? {}).map(([k, x]) => (
            <tr key={k}>
              <td>{label ? label(k) : k}</td><td>{fmt(x.n, 0)}</td>
              <td className={signClass(x["6m"]?.median)}>{pct(x["6m"]?.median)}</td>
              <td className={signClass(x["6m"]?.x_median_stock)}>{pct(x["6m"]?.x_median_stock)}</td>
              <td className={signClass(x["1y"]?.x_median_stock)}>{pct(x["1y"]?.x_median_stock)}</td>
              <td className={signClass(x["3y"]?.median)}>{pct(x["3y"]?.median)}</td>
              <td>{x.accuracy_20_before_15 != null ? `${x.accuracy_20_before_15}%` : "—"}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
    </div>
  );
}

export default function Backtest({ bt }: { bt: Any }) {
  const [rec, setRec] = useState<Any>(null);
  useEffect(() => { fetchRecord().then(setRec).catch(() => setRec({})); }, []);
  if (!bt || !bt.events) return <div className="card"><p className="note">Loading the backtest…</p></div>;
  const Q = bt.events.Q, C = bt.events.C, E = bt.events.E;
  const ex = bt.executable;
  const curve: Any[] = ex?.book?.curve ?? [];
  const sv = bt.stage_validity ?? {};
  const hits = [10, 20, 30, 50, 100].map((x) => ({ x, ...(Q.all[`hit${x}`] ?? {}) }));
  return (
    <div>
      <div className="banner"><b className="tag">Read this first</b><span>
        These are the module&apos;s <b>price rules</b> (stages, trend template, bull-run strength, liquidity) replayed on every NSE
        stock from 2016, including stocks later delisted, with the rules fixed before the run (research/bull_run_2026_12/PLAN.md).
        The fundamental half could not be tested point in time: quarterly results before Sep 2023 are not stored, and the 15 Nov 2026
        study found no fundamental measure that predicted 12-month returns. The full screen is judged by its own live record below,
        which starts with the module&apos;s first scan. Past results do not guarantee future returns.</span></div>

      <div className="card">
        <h3>Live record<span className="sub">every qualification since the first scan; returns to the latest close</span></h3>
        {!rec ? <p className="note">Loading…</p> : !rec.since ? <p className="note">No qualification recorded yet.</p> : (
          <>
            <table className="kv" style={{ maxWidth: 680 }}><tbody>
              <tr><td>Tracking since</td><td>{day(rec.since)}</td></tr>
              <tr><td>Open qualifications</td><td>{rec.open} {rec.open_stats ? `(average ${pct(rec.open_stats.avg)}, median ${pct(rec.open_stats.median)}, ${rec.open_stats.pos}% positive)` : ""}</td></tr>
              <tr><td>Closed (no longer qualifying)</td><td>{rec.closed} {rec.closed_stats ? `(average ${pct(rec.closed_stats.avg)} at exit)` : ""}</td></tr>
              <tr><td>After exit</td><td>{rec.after_exit ? `average ${pct(rec.after_exit.avg)} since the exit price` : "—"}</td></tr>
            </tbody></table>
            <div className="brs-scroll" style={{ marginTop: 10 }}>
              <table className="brs-mini">
                <thead><tr><th>Stock</th><th>Qualified</th><th>Price then</th><th>Overall then</th><th>Stage then</th><th>Exit</th><th>Exit price</th><th>Return</th><th>Exit reason</th><th>Since exit</th></tr></thead>
                <tbody>{(rec.episodes ?? []).map((e: Any, i: number) => (
                  <tr key={`${e.sym}-${e.start}-${i}`}>
                    <td><Link href={`/bull-run-stocks/${encodeURIComponent(e.sym)}`}><b>{e.sym}</b></Link></td>
                    <td>{day(e.start)}</td><td>{inr(e.start_px)}</td><td>{fmt(e.start_overall, 0)}</td><td>{e.start_stage ?? "—"}</td>
                    <td>{e.end ? day(e.end) : "open"}</td><td>{inr(e.end_px)}</td>
                    <td className={signClass(e.ret)}>{pct(e.ret)}</td><td className="faint">{e.end_reason ?? ""}</td>
                    <td className={signClass(e.after_exit_ret)}>{pct(e.after_exit_ret)}</td>
                  </tr>
                ))}</tbody>
              </table>
            </div>
          </>
        )}
      </div>

      <div className="card">
        <h3>Technical qualification (stage 3-7, bull-run strength 75+, Rs 1 Cr+ a day)<span className="sub">{fmt(Q.all.n, 0)} events, returns from the qualifying close</span></h3>
        <EventTable b={Q} />
        <p className="note">&quot;Median stock&quot; is the median return of every NSE stock over the same window (an equal-weight
          benchmark; NIFTY 500 history was not available offline). &quot;20% before −15%&quot; is the detection accuracy: the share of
          events that rose 20% before falling 15% from the entry close. False breakouts: {Q.all.false_breakout_pct}% of the
          {" "}{fmt(Q.all.breakouts, 0)} qualifications that came with a 52-week-high breakout closed 5%+ back below it within 20 sessions.</p>
        <table className="brs-mini" style={{ maxWidth: 520 }}>
          <thead><tr><th>Target reached (session high, within 3 years)</th><th>Share</th><th>Median sessions</th></tr></thead>
          <tbody>{hits.map((h) => <tr key={h.x}><td>+{h.x}%</td><td>{h.pct != null ? `${h.pct}%` : "—"}</td><td>{h.median_sessions ?? "—"}</td></tr>)}</tbody>
        </table>
      </div>

      <div className="grid2">
        <GroupTable title="By stage at qualification" groups={Q.by_stage} label={(k) => `${k} ${STAGE[k] ?? ""}`} />
        <GroupTable title="By bull-run strength (stands in for the rating)" groups={Q.by_bull} />
        <GroupTable title="By size (traded-value third within the year; market-cap history not available)" groups={Q.by_size} />
        <GroupTable title="By year of qualification" groups={Q.by_year} />
      </div>
      <GroupTable title="By sector (today's NIFTY 500 industry; 30+ events)" groups={Q.by_sector} />

      <div className="card">
        <h3>Do the stages sort stocks?<span className="sub">every stock-session 2016-2026 (sampled every 5th), Rs 1 Cr+ a day</span></h3>
        <table className="brs-mini">
          <thead><tr><th>Stage</th><th>Samples</th><th>3M vs median stock</th><th>6M</th><th>1Y</th><th>Beat median stock (6M)</th></tr></thead>
          <tbody>{Object.entries(sv).map(([k, v]: [string, Any]) => (
            <tr key={k}><td>{k} {STAGE[k]}</td><td>{fmt(v["6m"]?.n, 0)}</td>
              <td className={signClass(v["3m"]?.median_x)}>{pct(v["3m"]?.median_x)}</td>
              <td className={signClass(v["6m"]?.median_x)}>{pct(v["6m"]?.median_x)}</td>
              <td className={signClass(v["1y"]?.median_x)}>{pct(v["1y"]?.median_x)}</td>
              <td>{v["6m"]?.beat_pct}%</td></tr>
          ))}</tbody>
        </table>
      </div>

      <div className="card">
        <h3>As a trading rule<span className="sub">buy the next open after qualifying, sell the open after the stage turns 8 or 9; {ex?.costs}</span></h3>
        <table className="brs-mini">
          <thead><tr><th>Period</th><th>Trades</th><th>Winners</th><th>Median</th><th>Average</th><th>Avg win</th><th>Avg loss</th><th>Profit factor</th><th>Median days</th><th>Beat NIFTY 50</th></tr></thead>
          <tbody>{[["all", ex?.trades], ...Object.entries(ex?.by_period ?? {})].map(([k, x]: Any) => x && (
            <tr key={k}><td>{(PER.find((p) => p[0] === k) ?? [k, "All"])[1]}</td><td>{fmt(x.n, 0)}</td><td>{x.win_pct}%</td>
              <td className={signClass(x.median)}>{pct(x.median)}</td><td className={signClass(x.avg)}>{pct(x.avg)}</td>
              <td>{pct(x.avg_win)}</td><td>{pct(x.avg_loss)}</td><td>{x.profit_factor ?? "—"}</td><td>{x.median_days}</td><td>{x.beat_nifty50_pct}%</td></tr>
          ))}</tbody>
        </table>
        {curve.length > 2 && (
          <LineChart title="Equal-weighted book of every open position vs NIFTY 50 (growth of 1)" x={curve.map((c) => c[0])}
            series={[{ key: "book", label: "Book", color: "var(--brs-s1)", values: curve.map((c) => c[1]) },
              { key: "n50", label: "NIFTY 50", color: "var(--brs-s2)", values: curve.map((c) => c[2]) }]}
            yFmt={(v) => v.toFixed(2)} xFmt={(d) => d.slice(0, 7)} />
        )}
        <p className="note">Book CAGR {ex?.book?.cagr}% (max drawdown {ex?.book?.max_dd}%, Sharpe {ex?.book?.sharpe}, {ex?.book?.avg_positions} positions
          on average) against NIFTY 50&apos;s {ex?.book?.nifty50_cagr}% ({ex?.book?.nifty50_max_dd}%). The rule broke even in the 2024-2026
          hold-out (profit factor {ex?.by_period?.hold?.profit_factor}).</p>
      </div>

      <div className="grid2">
        <div className="card">
          <h3>Threshold check (bull-run strength)</h3>
          <table className="brs-mini">
            <thead><tr><th>Threshold</th><th>2016-2020</th><th>2021-2023</th><th>2024-2026</th></tr></thead>
            <tbody>{Object.entries(bt.thresholds?.table ?? {}).map(([th, per]: [string, Any]) => (
              <tr key={th}><td>{th}</td>{["dev", "val", "hold"].map((k) => (
                <td key={k}>{pct(per[k]?.median_x6m)} <span className="faint">({fmt(per[k]?.n, 0)})</span></td>))}</tr>
            ))}</tbody>
          </table>
          <p className="note">Median 6-month return over the median stock. Rule fixed in advance: another value replaces 75 only if it beats
            75 in all three periods. Result: {bt.thresholds?.decision}.</p>
        </div>
        <div className="card">
          <h3>Forecast ranges, out of sample</h3>
          <table className="brs-mini">
            <thead><tr><th>Horizon</th><th>Test outcomes (2022+)</th><th>Inside bear-bull range</th><th>Below the downside</th><th>Pass</th></tr></thead>
            <tbody>{Object.entries(bt.forecast?.coverage ?? {}).map(([h, c]: [string, Any]) => (
              <tr key={h}><td>{h}</td><td>{fmt(c.test_n, 0)}</td><td>{c.inside_10_90}%</td><td>{c.below_5}%</td><td>{c.pass ? "yes" : "no"}</td></tr>
            ))}</tbody>
          </table>
          <p className="note">The range should hold about 80% of outcomes (pass mark 72-88%) with at most 9% below the 5th-percentile
            downside. The ranges describe what stocks in a stage did, not what one company will do.</p>
        </div>
      </div>

      <div className="grid2">
        <div className="card"><h3>First confirmation in a run</h3><EventTable b={C} /></div>
        <div className="card"><h3>Early entries (first session of a new run)</h3><EventTable b={E} /></div>
      </div>
      <p className="note">Data: {fmt(bt.meta?.sessions, 0)} NSE sessions ({day(bt.meta?.first)} to {day(bt.meta?.last)}), {fmt(bt.meta?.stocks, 0)} stocks,
        {" "}{fmt(bt.meta?.splices, 0)} corporate-action splices. Every event is counted, so events overlap in time; the equal-weighted book is the portfolio view.</p>
    </div>
  );
}
