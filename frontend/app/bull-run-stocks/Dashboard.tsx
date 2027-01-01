"use client";

import Link from "next/link";
import { useEffect, useState } from "react";
import { Any, RATING_CLASS, STAGE_SHORT, day, fetchEvents, fmt, inr, pct, signClass, stageClass } from "../../lib/bullRun";
import { Bars } from "./charts";
import LongBody from "../../components/leaderboard/LongBody";

const RATING_ORDER = ["Exceptional", "Excellent", "Very Strong", "Strong", "Good", "Moderate", "Average", "Weak"];

function Tile({ label, value, note, onClick }: { label: string; value: React.ReactNode; note?: React.ReactNode; onClick?: () => void }) {
  const body = (<><div className="l">{label}</div><div className="v">{value}</div>{note && <div className="d">{note}</div>}</>);
  return onClick ? <button className="tile" onClick={onClick}>{body}</button> : <div className="tile">{body}</div>;
}

function TopList({ title, rows, valueLabel, go }: { title: string; rows: Any[]; valueLabel: string; go: (t: string) => void }) {
  return (
    <div className="card">
      <h3>{title}</h3>
      {rows?.length ? (
        <table className="brs-mini">
          <thead><tr><th>Stock</th><th>Stage</th><th>{valueLabel}</th><th>Overall</th><th>Price</th></tr></thead>
          <LongBody rows={rows}>
            {(r: Any) => (
              <tr key={r.symbol}>
                <td><Link href={`/bull-run-stocks/${encodeURIComponent(r.symbol)}`}><b>{r.symbol}</b></Link> <span className="faint">{(r.name ?? "").slice(0, 24)}</span></td>
                <td><span className={`badge ${stageClass(r.stage)}`}>{STAGE_SHORT[r.stage] ?? "—"}</span></td>
                <td>{fmt(r.value, 0)}</td><td>{fmt(r.overall, 0)}</td><td>{inr(r.close)}</td>
              </tr>
            )}
          </LongBody>
        </table>
      ) : <p className="note">None right now.</p>}
      <button className="linkish" onClick={() => go("qualified")}>Open the full leaderboard →</button>
    </div>
  );
}

export default function Dashboard({ s, go, backtest }: { s: Any; go: (tab: string) => void; backtest: Any }) {
  const [events, setEvents] = useState<Any[] | null>(null);
  useEffect(() => {
    fetchEvents(14).then((r) => setEvents(r.events ?? [])).catch(() => setEvents([]));
  }, [s?.as_of]);
  if (!s || !s.as_of) {
    return (
      <div className="card">
        <h3>No scan yet</h3>
        <p className="note">The first scan has not finished. It runs after NSE&apos;s evening file (about 19:40 IST) and on the
          Refresh button; a full scan of every NSE stock takes a few minutes.</p>
      </div>
    );
  }
  const rec = s.record ?? {};
  const q6 = backtest?.events?.Q?.all?.["6m"];
  const sv = backtest?.stage_validity ?? {};
  const stageItems = Object.entries(s.by_stage ?? {}).filter(([k]) => k !== "0")
    .map(([k, v]) => ({ label: STAGE_SHORT[Number(k)] ?? k, value: Number(v) }));
  const ratingItems = RATING_ORDER.filter((k) => s.by_rating?.[k]).map((k) => ({ label: k, value: s.by_rating[k] }));
  const capItems = ["Large cap", "Mid cap", "Small cap", "Micro cap", "Unknown"].filter((k) => s.by_cap_qualified?.[k])
    .map((k) => ({ label: k, value: s.by_cap_qualified[k] }));
  const sectors: Any[] = s.sectors ?? [];
  const maxAbs = Math.max(1, ...sectors.map((x) => Math.abs(x.r3m ?? 0)));
  return (
    <div>
      <div className="tiles">
        <Tile label="NSE stocks scanned" value={fmt(s.scanned, 0)} note={`as of ${day(s.as_of)}`} />
        <Tile label="Fundamentally strong" value={fmt(s.fund_strong, 0)} note={`fundamental score ${s.thresholds?.fund_min ?? 80}+`} />
        <Tile label="Qualified bull-run stocks" value={fmt(s.qualified, 0)} onClick={() => go("qualified")} note="all seven gates passed" />
        <Tile label="Early bull-run (stage 2)" value={fmt(s.early, 0)} note={`${fmt(s.early_candidates, 0)} fundamentally strong`} onClick={() => go("early")} />
        <Tile label="Confirmed bull runs (stages 3-7)" value={fmt(s.confirmed, 0)} onClick={() => go("confirmed")} />
        <Tile label="Strong / accelerating (4-5)" value={fmt(s.strong, 0)} onClick={() => go("strong")} />
        <Tile label="Newly qualified today" value={fmt(s.new_today, 0)} onClick={() => go("newly_qualified")} />
        <Tile label="Removed today" value={fmt(s.removed_today, 0)} />
        <Tile label="Approaching breakout" value={fmt(s.approaching_bo, 0)} note="strong fundamentals, at a base pivot" onClick={() => go("potential_breakout")} />
        <Tile label="Improving fundamentals" value={fmt(s.improving_fund, 0)} note="rating upgrades in this scan" />
        <Tile label="Weakening momentum" value={fmt(s.weakening, 0)} note="strong fundamentals, stage 7-8 or high reversal risk" onClick={() => go("weakening")} />
        <Tile label="Average fundamental score" value={fmt(s.avg_fund, 1)} note={`qualified: ${fmt(s.avg_fund_q, 1)}`} />
        <Tile label="Average bull-run score" value={fmt(s.avg_bull, 1)} note={`qualified: ${fmt(s.avg_bull_q, 1)}`} />
        <Tile label="Average return since qualifying" value={<span className={signClass(rec.open_stats?.avg)}>{pct(rec.open_stats?.avg)}</span>}
          note={rec.since ? `${rec.open ?? 0} open, tracked since ${day(rec.since)}` : "the live record starts with the first scan"} />
      </div>

      <div className="grid2">
        <div className="card">
          <h3>Market (CAN SLIM &quot;M&quot;)<span className="sub">NIFTY 500 against its 50- and 200-day averages</span></h3>
          {s.market ? (
            <table className="kv"><tbody>
              <tr><td>Trend</td><td><b>{s.market.label}</b></td></tr>
              <tr><td>NIFTY 500</td><td>{fmt(s.market.close, 1)}</td></tr>
              <tr><td>50-day / 200-day</td><td>{fmt(s.market.sma50, 1)} / {fmt(s.market.sma200, 1)}</td></tr>
            </tbody></table>
          ) : <p className="note">Index history not available.</p>}
        </div>
        <div className="card">
          <h3>What 10 years of history say<span className="sub">price rules only, 2016-2026</span></h3>
          {q6 ? (
            <ul className="facts">
              <li>Stocks that met the technical qualification went on to a median <b>{pct(q6.median)}</b> over 6 months:
                {" "}<b>{pct(q6.x_median_stock)}</b> against the median NSE stock (beaten {q6.beat_median_stock}% of the time),
                {" "}<b>{pct(q6.x_nifty50)}</b> against NIFTY 50.</li>
              <li>Stage 4 (strong) did best: {pct(sv["4"]?.["6m"]?.median_x)} a half-year over the median stock; stage 2 (early)
                {" "}{pct(sv["2"]?.["6m"]?.median_x)} and stage 7 (overextended) {pct(sv["7"]?.["6m"]?.median_x)} had no edge on their own.</li>
              <li>The fundamental half could not be tested point in time; its record starts with this module&apos;s first scan.</li>
            </ul>
          ) : <p className="note">Backtest summary not loaded.</p>}
          <button className="linkish" onClick={() => go("backtest")}>Historical performance and backtesting →</button>
        </div>
      </div>

      <div className="grid3">
        <TopList title="Top 10 fundamentally strongest" rows={s.top_fund} valueLabel="Fundamental" go={go} />
        <TopList title="Top 10 early bull-run opportunities" rows={s.top_early} valueLabel="Fundamental" go={go} />
        <TopList title="Top 10 strongest momentum (strong fundamentals)" rows={s.top_momentum} valueLabel="Momentum" go={go} />
      </div>

      <div className="card">
        <h3>Sectors<span className="sub">sorted by 3-month median return; the shading follows that column (green up, red down)</span></h3>
        <div className="brs-scroll" style={{ maxHeight: 460 }}>
          <table className="brs-mini heat">
            <thead><tr><th>Sector</th><th>Stocks</th><th>Qualified</th><th>1M median</th><th>3M median</th><th>6M median</th>
              <th>Above 50-day</th><th>Avg fundamental</th><th>Avg bull-run</th></tr></thead>
            <tbody>
              {sectors.map((x) => {
                const v = x.r3m ?? 0;
                const a = Math.min(0.32, (Math.abs(v) / maxAbs) * 0.32);
                const bg = v >= 0 ? `rgba(var(--gain-rgb), ${a})` : `rgba(var(--loss-rgb), ${a})`;
                return (
                  <tr key={x.sector}>
                    <td>{x.sector}</td><td>{x.stocks}</td><td>{x.qualified}</td>
                    <td className={signClass(x.r1m)}>{pct(x.r1m)}</td>
                    <td className="h" style={{ background: bg }}>{pct(x.r3m)}</td>
                    <td className={signClass(x.r6m)}>{pct(x.r6m)}</td>
                    <td>{x.breadth50 == null ? "—" : `${fmt(x.breadth50, 0)}%`}</td>
                    <td>{fmt(x.avg_fund, 0)}</td><td>{fmt(x.avg_bull, 0)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </div>

      <div className="grid3">
        <div className="card"><Bars title="Bull-run stage distribution (every stock)" items={stageItems} /></div>
        <div className="card"><Bars title="Rating distribution (stocks with a rating)" items={ratingItems} /></div>
        <div className="card"><Bars title="Qualified stocks by market cap" items={capItems.length ? capItems : [{ label: "None qualified", value: 0 }]} /></div>
      </div>

      <div className="card">
        <h3>What changed<span className="sub">last 14 days</span></h3>
        {events === null ? <p className="note">Loading…</p> : events.length === 0 ? (
          <p className="note">No changes recorded yet. Changes are recorded from the second scan on (the first scan sets the baseline).</p>
        ) : (
          <div className="brs-scroll">
            <table className="brs-mini">
              <thead><tr><th>Day</th><th>Stock</th><th>Change</th><th>Detail</th><th>Overall</th><th>Price</th></tr></thead>
              <LongBody rows={events.slice(0, 200)}>{(e, i) => (
                <tr key={`${e.sym}-${e.kind}-${i}`}>
                  <td>{day(e.day)}</td>
                  <td><Link href={`/bull-run-stocks/${encodeURIComponent(e.sym)}`}><b>{e.sym}</b></Link></td>
                  <td>{e.label}</td><td className="faint">{e.detail ?? ""}</td><td>{fmt(e.overall, 0)}</td><td>{inr(e.close)}</td>
                </tr>
              )}</LongBody>
            </table>
          </div>
        )}
      </div>
      {Array.isArray(s.score_corr) && s.score_corr.length > 0 && (
        <div className="card">
          <h3>Do the categories double count?<span className="sub">correlation of category scores across every stock; the strongest pairs</span></h3>
          <table className="brs-mini" style={{ maxWidth: 720 }}>
            <thead><tr><th>Category</th><th>Category</th><th>Correlation</th><th>Stocks</th></tr></thead>
            <tbody>{s.score_corr.map((c: Any) => (
              <tr key={`${c.a}-${c.b}`}><td>{s.labels?.[c.a] ?? c.a}</td><td>{s.labels?.[c.b] ?? c.b}</td>
                <td>{c.r.toFixed(2)}</td><td>{fmt(c.n, 0)}</td></tr>
            ))}</tbody>
          </table>
          <p className="note">Each raw measure feeds exactly one category. Momentum and technical indicators read the same price
            trend, so they move together by construction; a pair above about 0.8 would mean one category adds little the other
            does not already say.</p>
        </div>
      )}
      <p className="note">Rating bands: <span className={`badge ${RATING_CLASS.exceptional}`}>Exceptional 95+</span>{" "}
        <span className={`badge ${RATING_CLASS.excellent}`}>Excellent 90-94</span>{" "}
        <span className={`badge ${RATING_CLASS.very_strong}`}>Very Strong 85-89</span>{" "}
        <span className={`badge ${RATING_CLASS.strong}`}>Strong 80-84</span>{" "}
        <span className={`badge ${RATING_CLASS.good}`}>Good 75-79</span>{" "}
        <span className={`badge ${RATING_CLASS.moderate}`}>Moderate 70-74</span>{" "}
        <span className={`badge ${RATING_CLASS.average}`}>Average 60-69</span>{" "}
        <span className={`badge ${RATING_CLASS.weak}`}>Weak under 60</span></p>
    </div>
  );
}
