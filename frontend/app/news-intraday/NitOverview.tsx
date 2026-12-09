"use client";
// News-Based Intraday Trading -> Overview: the day's news, what the strategies did with it, and every paper account
// together. Charts reuse the app's own (components/charts), on the theme's chart tokens.
import { useMemo } from "react";
import LineChart from "../../components/charts/LineChart";
import RankedBars, { type RankedBarRow } from "../../components/charts/RankedBars";
import Histogram, { type HistogramBucket } from "../../components/charts/Histogram";
import {
  type Any, type Overview, catWord, getAnalytics, getEquity, getTrades, hmIST, inr, inrSigned, lakh, num, pct, rate, sentiment,
  tone, usePoll,
} from "../../lib/newsIntraday";
import { Empty, ErrorLine, Pill, Stat, Th } from "./NitBits";
import { feedHealth, streamHealth } from "./nitHealthWords";

/** The combined paper equity per day: each account's closing equity, an account with no row that day carrying its last. */
export function combinedEquity(series: Record<string, { day: string; equity: number }[]>, initialEach: number, accounts: number) {
  const days = Array.from(new Set(Object.values(series).flatMap((s) => s.map((p) => p.day)))).sort();
  const last: Record<string, number> = {};
  const out: { day: string; equity: number }[] = [];
  for (const d of days) {
    for (const [sid, pts] of Object.entries(series)) {
      const hit = pts.find((p) => p.day === d);
      if (hit) last[sid] = hit.equity;
    }
    const known = Object.keys(last).length;
    const total = Object.values(last).reduce((s, v) => s + v, 0) + (accounts - known) * initialEach;
    out.push({ day: d, equity: total });
  }
  return out;
}

function niceStep(x: number) {
  const p = Math.pow(10, Math.floor(Math.log10(Math.max(x, 1e-9))));
  const m = x / p;
  return (m <= 1 ? 1 : m <= 2 ? 2 : m <= 5 ? 5 : 10) * p;
}
export function pnlBuckets(nets: number[]): HistogramBucket[] {
  if (!nets.length) return [];
  const lo = Math.min(...nets, 0);
  const hi = Math.max(...nets, 0);
  const step = niceStep((hi - lo) / 12 || 100);
  const start = Math.floor(lo / step) * step;
  const out: HistogramBucket[] = [];
  for (let a = start; a < hi || out.length === 0; a += step) {
    const b = a + step;
    out.push({ from: a, to: b, count: nets.filter((x) => x >= a && (x < b || (b >= hi && x <= b))).length });
    if (out.length > 60) break;
  }
  return out;
}

export default function NitOverview({ ov, error, reload }: { ov: Overview | null; error: string | null; reload: () => void }) {
  const eq = usePoll(() => getEquity(), 120000, []);
  const an = usePoll(() => getAnalytics({}), 120000, []);
  const tr = usePoll(() => getTrades({ limit: 2000 }), 120000, []);

  const rows = useMemo(() => ov?.strategies ?? [], [ov]);
  const t = ov?.totals ?? {};
  const each = rows[0]?.initial_capital ?? 1000000;
  const combined = useMemo(() => combinedEquity((eq.data?.series ?? {}) as Record<string, { day: string; equity: number }[]>, each, rows.length || 8),
    [eq.data, each, rows.length]);
  const dailyRet = useMemo(() => {
    let prev = (rows.length || 8) * each;
    return combined.map((p) => { const r = prev ? (p.equity / prev - 1) * 100 : 0; prev = p.equity; return { day: p.day, r }; });
  }, [combined, rows.length, each]);
  const by = (an.data?.executed?.by ?? {}) as Record<string, { rows: Any[] }>;
  const bars = (key: string, sortByGroup = false): RankedBarRow[] => {
    const rs = [...(by[key]?.rows ?? [])];
    if (sortByGroup) rs.sort((a, b) => String(a.group).localeCompare(String(b.group)));
    else rs.sort((a, b) => (b.net_pnl ?? 0) - (a.net_pnl ?? 0));
    return rs.map((r) => ({
      key: String(r.group), label: catWord(r.group), value: r.net_pnl,
      sublabel: `${r.trades} trade${r.trades === 1 ? "" : "s"} · win ${rate(r.win_rate, 0)}`,
      badge: r.small_sample ? { text: "small sample", tone: "muted" as const } : undefined,
    }));
  };
  const nets = useMemo(() => ((tr.data?.items ?? []) as Any[]).map((p) => Number(p.realized_pnl ?? 0)), [tr.data]);
  const winners = rows.filter((r) => r.total_pnl > 0).length;
  const losers = rows.filter((r) => r.total_pnl < 0).length;
  const enabled = rows.filter((r) => r.enabled !== false).length;
  const fh = feedHealth(ov);
  const sh = streamHealth(ov);
  const nt = ov?.news_today ?? {};
  const fu = ov?.funnel ?? {};

  if (!ov) {
    return <section className="panel"><ErrorLine error={error} onRetry={reload} />
      <Empty>{error ? "The overview could not be loaded." : "Loading the overview…"} No sample figures are ever shown in their place.</Empty></section>;
  }
  return (<>
    <ErrorLine error={error} onRetry={reload} />
    <section className="stats" aria-label="Today and the eight paper accounts">
      <Stat label="News received today" value={num(nt.total, 0)} sub={`${num(fu.duplicates, 0)} repeats left out · NSE filings`} />
      <Stat label="Positive news" value={num(nt.positive, 0)} cls={nt.positive ? "up" : ""} sub="by the classifier's direction" />
      <Stat label="Negative news" value={num(nt.negative, 0)} cls={nt.negative ? "down" : ""} sub={`${num(nt.uncertain, 0)} uncertain · ${num(nt.neutral, 0)} neutral`} />
      <Stat label="High-impact news" value={num(nt.high_impact, 0)} sub="news score 80 or more" />
      <Stat label="Qualified stocks" value={num(fu.candidates, 0)} sub="news candidates being watched" />
      <Stat label="Confirmed signals" value={num(fu.confirmed_setups, 0)} sub={`${num(fu.filled, 0)} filled · ${num(fu.refused_after_confirmation, 0)} refused at the fill`} />
      <Stat label="Active strategies" value={`${enabled} / ${rows.length}`} sub={ov.entries_paused ? "new entries paused" : "switched on in settings"} />
      <Stat label="Total paper capital" value={lakh(t.initial_capital)} sub={`${rows.length} × ${lakh(each)}, never reset`} />
      <Stat label="Capital deployed" value={inr(t.deployed)} sub={`available ${inr(t.available_cash)}`} />
      <Stat label="Today's realized P&L" value={inrSigned(t.today_realized)} cls={tone(t.today_realized)} sub="closed today, after charges" />
      <Stat label="Today's unrealized P&L" value={inrSigned(t.today_unrealized)} cls={tone(t.today_unrealized)} sub="open, net of the cost to close" />
      <Stat label="Total net P&L" value={inrSigned((t.realized ?? 0) + (t.unrealized ?? 0))} cls={tone((t.realized ?? 0) + (t.unrealized ?? 0))} sub={`charges paid ${inr(t.charges)}`} />
      <Stat label="Total return" value={pct(t.return_pct, 3)} cls={tone(t.return_pct)} sub="on the combined paper capital" />
      <Stat label="Open positions" value={num(t.open_positions, 0)} sub={ov.failed_exits ? `${ov.failed_exits} failed exit(s) to reconcile` : `${num(t.trades_today, 0)} trades today`} cls={ov.failed_exits ? "down" : ""} />
      <Stat label="Winning strategies" value={winners} cls={winners ? "up" : ""} sub="total P&L above zero" />
      <Stat label="Losing strategies" value={losers} cls={losers ? "down" : ""} sub="total P&L below zero" />
      <Stat label="Market direction" value={ov.market?.regime ?? "—"} sub={ov.market?.nifty?.ret_pct !== undefined ? `NIFTY ${pct(ov.market?.nifty?.ret_pct)} since the open` : "from the shared stream's closed bars"} />
      <Stat label="News feed" value={fh.word} cls={fh.cls === "bad" ? "down" : ""} sub={fh.detail} />
      <Stat label="Market data" value={sh.word} cls={sh.cls === "bad" ? "down" : ""} sub={sh.detail} />
    </section>

    <section className="panel" aria-label="From news to trades today">
      <div className="head"><div><h2>From news to trades today</h2><p>Each step only ever narrows: a trade needs qualifying news AND a chart that confirms it, then the risk checks and a fresh quote.</p></div></div>
      <div className="funnel">
        <span><b>{num(fu.announcements, 0)}</b>announcements</span><span className="arrow">→</span>
        <span><b>{num(fu.directional, 0)}</b>with a clear direction</span><span className="arrow">→</span>
        <span><b>{num(fu.candidates, 0)}</b>stocks watched</span><span className="arrow">→</span>
        <span><b>{num(fu.confirmed_setups, 0)}</b>confirmed setups</span><span className="arrow">→</span>
        <span><b>{num(fu.filled, 0)}</b>paper entries</span><span className="arrow">→</span>
        <span><b>{num(fu.closed, 0)}</b>closed today</span>
      </div>
    </section>

    <div className="grid2">
      <section className="panel">
        <div className="chart-title">Combined paper equity</div>
        <div className="chart-sub">{`All ${rows.length} accounts together, at each session’s close (₹)`}</div>
        <div className="chart-box">
          {combined.length >= 2
            ? <LineChart points={combined.map((p) => ({ ts: p.day, value: Math.round(p.equity) }))} color="var(--chart-s1)" height={200}
              formatValue={(v) => `₹${Math.round(v).toLocaleString("en-IN")}`} />
            : <Empty>The curve starts after two daily reports (15:45 IST each trading day). {combined.length === 1 ? "One so far." : "None yet."}</Empty>}
        </div>
      </section>
      <section className="panel">
        <div className="chart-title">{"P&L by strategy"}</div>
        <div className="chart-sub">Realized plus open, after charges (₹). Each account is its own ₹10 lakh.</div>
        <div className="chart-box">
          <RankedBars unit="" labelWidth={170} emptyNote="No P&L yet"
            rows={[...rows].sort((a, b) => b.total_pnl - a.total_pnl).map((r) => ({
              key: r.strategy_id, label: `${r.strategy_id} ${r.short}`, value: r.trades || r.open_positions ? r.total_pnl : null,
              sublabel: `${r.trades} closed · ${r.open_positions} open`,
              badge: !r.sample_ok ? { text: "unproven", tone: "muted" as const } : undefined,
            }))} />
        </div>
      </section>
      <section className="panel">
        <div className="chart-title">Daily return</div>
        <div className="chart-sub">{"Combined, % of the previous close’s equity (last 20 sessions)"}</div>
        <div className="chart-box">
          <RankedBars unit="%" labelWidth={110} emptyNote="No daily report yet"
            rows={dailyRet.slice(-20).map((d) => ({ key: d.day, label: d.day, value: Number(d.r.toFixed(3)) }))} />
        </div>
      </section>
      <section className="panel">
        <div className="chart-title">Distribution of trade results</div>
        <div className="chart-sub">{`Net P&L of each closed paper trade (₹), ${nets.length} trades`}</div>
        <div className="chart-box"><Histogram buckets={pnlBuckets(nets)} /></div>
      </section>
      <section className="panel">
        <div className="chart-title">{"P&L by news category"}</div>
        <div className="chart-sub">Closed paper trades, net (₹)</div>
        <div className="chart-box"><RankedBars unit="" labelWidth={170} emptyNote="No closed trade yet" rows={bars("category")} /></div>
      </section>
      <section className="panel">
        <div className="chart-title">{"P&L by sector"}</div>
        <div className="chart-sub">Closed paper trades, net (₹)</div>
        <div className="chart-box"><RankedBars unit="" labelWidth={170} emptyNote="No closed trade yet" rows={bars("sector")} /></div>
      </section>
      <section className="panel">
        <div className="chart-title">{"P&L by hour of entry"}</div>
        <div className="chart-sub">Closed paper trades by the IST hour they were entered, net (₹)</div>
        <div className="chart-box"><RankedBars unit="" labelWidth={110} emptyNote="No closed trade yet" rows={bars("hour", true)} /></div>
      </section>
      <section className="panel">
        <div className="chart-title">Latest announcements</div>
        <div className="chart-sub">Newest first; the Live News Feed tab has all of them</div>
        <div className="scroll"><table>
          <thead><tr><Th className="l">Time</Th><Th className="l">Stock</Th><Th className="l">Headline</Th><Th className="l">Sentiment</Th><Th>Score</Th></tr></thead>
          <tbody>{(ov.latest_news ?? []).map((e: Any) => {
            const s = sentiment(e.classification?.direction);
            return (<tr key={e._id}>
              <td className="l mono">{hmIST(e.disseminated_at)}</td><td className="l"><strong>{e.symbol}</strong></td>
              <td className="l wrap">{e.headline}</td>
              <td className="l"><Pill cls={s.cls}>{s.word}</Pill></td>
              <td className="mono">{num(e.score_at_receipt?.total, 1)}</td>
            </tr>);
          })}</tbody>
        </table></div>
        {!(ov.latest_news ?? []).length && <Empty>{fh.cls === "ok" ? "No announcement yet. The feed is working; there is simply no news." : "No announcement - and the feed is not healthy: see News feed above."}</Empty>}
      </section>
    </div>

    <div className="grid2">
      <section className="panel">
        <div className="head"><div><h2>Overlapping exposure</h2><p>The same stock held by more than one strategy (each in its own account). Counted once per account in every total; shown here so the combined risk is visible.</p></div></div>
        {ov.overlap_open.length ? <div className="scroll"><table>
          <thead><tr><Th className="l">Stock</Th><Th className="l">Strategies</Th><Th className="l">Sides</Th><Th>Combined value</Th></tr></thead>
          <tbody>{ov.overlap_open.map((o) => <tr key={o.symbol}><td className="l"><strong>{o.symbol}</strong></td><td className="l">{o.strategies.join(", ")}</td><td className="l">{o.sides.join(", ")}</td><td className="mono">{inr(o.notional)}</td></tr>)}</tbody>
        </table></div> : <Empty>No stock is held by two strategies right now.</Empty>}
        {ov.overlap_today.length > 0 && <p className="note">Today {ov.overlap_today.length} news item{ov.overlap_today.length === 1 ? " was" : "s were"} traded by more than one strategy: {ov.overlap_today.map((g) => g.strategies.join(" + ")).join("; ")}.</p>}
      </section>
      <section className="panel">
        <div className="head"><div><h2>Alerts</h2><p>Failed exits, daily loss limits and anything else the engine flagged. Newest last.</p></div></div>
        {(ov.alerts ?? []).length ? <div className="scroll"><table>
          <thead><tr><Th className="l">When</Th><Th className="l">Alert</Th></tr></thead>
          <tbody>{[...ov.alerts].reverse().map((a: Any, i: number) => <tr key={i}><td className="l mono">{hmIST(a.at)}</td><td className="l wrap">{a.text ?? a.message ?? String(a)}</td></tr>)}</tbody>
        </table></div> : <Empty>No alerts.</Empty>}
      </section>
    </div>
  </>);
}
