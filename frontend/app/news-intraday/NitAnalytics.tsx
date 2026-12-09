"use client";
// News-Based Intraday Trading -> News Performance Analytics: the closed paper trades cut by every news and market
// dimension (category, source, scores, sentiment, market value, sector, news age, reporting delay, time of day, gap,
// relative volume, RSI, regime, strategy, side, exit), then two research-only sections kept apart from them: the
// market's own price reaction after news, and what refused setups did afterwards. Neither is a trade.
import { useMemo, useState } from "react";
import {
  type Any, STATUS_WORD, catWord, exitWord, fixed, getAnalytics, inr, inrSigned, minutes, num, pct, rate, tone, usePoll,
} from "../../lib/newsIntraday";
import { Empty, ErrorLine, ExportButtons, Pill, Stat, Th, cells, useSort } from "./NitBits";
import { type Sheet, exportTable, exportWorkbook } from "./nitExport";

const ORDER = ["category", "source", "news_score", "tech_score", "sentiment", "market_cap", "sector", "news_age", "delay", "half_day",
  "hour", "gap", "rvol", "rsi", "regime", "strategy", "side", "timing", "exit_reason"];
const STAT_HEAD = ["Trades (sample)", "Wins", "Losses", "Win %", "Net P&L", "Gross P&L", "Charges", "Average return %", "Average R",
  "Profit factor", "Expectancy per trade", "Max drawdown", "Average holding (min)", "Fewer than 30 trades"];
const statCells = (s: Any) => [s.trades, s.wins, s.losses, s.win_rate === null || s.win_rate === undefined ? null : s.win_rate * 100,
  s.net_pnl, s.gross_pnl, s.charges, s.avg_return_pct, s.avg_r, s.profit_factor, s.expectancy, s.max_drawdown, s.avg_holding_min,
  s.small_sample ? "yes" : "no"];
const groupWord = (dim: string, g: string) => (dim === "category" || dim === "timing" ? catWord(g) : dim === "exit_reason" ? exitWord(g) : g);
const REACT_BY: Record<string, string> = { by_category: "News category", by_score: "News impact score", by_timing: "When the news came" };

export default function NitAnalytics({ strategyIds }: { strategyIds: string[] }) {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [strategy, setStrategy] = useState("");
  const [dim, setDim] = useState("category");
  const [reactBy, setReactBy] = useState("by_category");
  const an = usePoll(() => getAnalytics({ from, to, strategy }), 0, [from, to, strategy]);
  const ex = an.data?.executed;
  const overall = ex?.overall ?? {};
  const by = (ex?.by ?? {}) as Record<string, { label: string; rows: Any[] }>;
  const dims = ORDER.filter((k) => by[k]);
  const cur = by[dim];
  const rows = useMemo(() => (cur?.rows ?? []) as Any[], [cur]);
  const get = (r: Any, k: string) => r[k];
  const { sorted, sort, click } = useSort(rows, get, { key: "trades", desc: true });
  const reactions = an.data?.reactions;
  const missed = an.data?.missed;
  const minSample = Number(an.data?.min_sample ?? 30);

  const exportAll = (fmt: "csv" | "xlsx") => {
    const name = `news-intraday-news-analytics${from || to ? `-${from || "start"}-to-${to || "today"}` : ""}${strategy ? `-${strategy}` : ""}`;
    const reactHead = ["Group", "News items", "5 min %", "15 min %", "30 min %", "60 min %", "To the close %", "Share positive at the close", "Fewer than 30"];
    const reactRows = (k: string) => ((reactions?.[k] ?? []) as Any[]).map((r) => cells([r.group, r.items, r.m5, r.m15, r.m30, r.m60, r.eod,
      r.positive_eod_share, r.small_sample ? "yes" : "no"]));
    const missHead = ["Refusal reason", "Setups", "After 30 min %", "To the close %", "Average best move %", "Average worst move %", "Fewer than 30"];
    const missRows = ((missed?.by_reason ?? []) as Any[]).map((r) => cells([STATUS_WORD[r.code] ?? r.code, r.items, r.avg_m30, r.avg_eod,
      r.avg_max_favourable, r.avg_max_adverse, r.small_sample ? "yes" : "no"]));
    if (fmt === "csv") {
      // one long table: every dimension's groups, then the two hypothetical sections, each row labelled
      const head = ["Section", "Dimension", "Group", ...STAT_HEAD];
      const out = [
        cells(["Executed paper trades", "All", "All", ...statCells(overall)]),
        ...dims.flatMap((k) => by[k].rows.map((r) => cells(["Executed paper trades", by[k].label, groupWord(k, r.group), ...statCells(r)]))),
      ];
      exportTable("csv", name, "News analytics", head, out);
      return;
    }
    const sheets: Sheet[] = [
      { name: "All trades", head: STAT_HEAD, rows: [cells(statCells(overall))] },
      ...dims.map((k) => ({ name: by[k].label.slice(0, 31), head: ["Group", ...STAT_HEAD], rows: by[k].rows.map((r) => cells([groupWord(k, r.group), ...statCells(r)])) })),
      ...Object.keys(REACT_BY).map((k) => ({ name: `HYPOTHETICAL reaction ${k.slice(3)}`.slice(0, 31), head: reactHead, rows: reactRows(k) })),
      { name: "HYPOTHETICAL refused setups", head: missHead, rows: missRows },
    ];
    exportWorkbook(name, sheets);
  };

  return (
    <>
      <section className="panel">
        <div className="head">
          <div>
            <h2>News performance analytics <span className="tag">closed paper trades</span></h2>
            <p>
              The executed paper trades cut by the news and the market around them. A group with fewer than {minSample} trades is flagged:
              its numbers describe what happened, they do not prove an edge.
            </p>
          </div>
          <ExportButtons label="news analytics" make={exportAll} />
        </div>
        <div className="filters">
          <label>From (exit day)<input type="date" value={from} onChange={(e) => setFrom(e.target.value)} /></label>
          <label>To<input type="date" value={to} onChange={(e) => setTo(e.target.value)} /></label>
          <label>Strategy<select value={strategy} onChange={(e) => setStrategy(e.target.value)}><option value="">All eight</option>{strategyIds.map((s) => <option key={s} value={s}>{s}</option>)}</select></label>
          <button type="button" className="btn" onClick={() => { void an.reload(); }}>Refresh</button>
        </div>
        <ErrorLine error={an.error} onRetry={an.reload} />
        {!an.data && !an.error ? <Empty>Loading…</Empty> : !overall.trades ? <Empty>No closed paper trade in this range yet. The breakdowns fill in as trades close.</Empty> : (
          <div className="body">
            <div className="stats">
              <Stat label="Trades" value={num(overall.trades, 0)} sub={overall.small_sample ? `fewer than ${minSample}: not proven` : "sample of 30+"} />
              <Stat label="Win %" value={rate(overall.win_rate)} sub={`${num(overall.wins, 0)} won · ${num(overall.losses, 0)} lost`} />
              <Stat label="Net P&L" value={inrSigned(overall.net_pnl)} cls={tone(overall.net_pnl)} sub={`gross ${inrSigned(overall.gross_pnl)} · charges ${inr(overall.charges)}`} />
              <Stat label="Profit factor" value={fixed(overall.profit_factor, 2)} />
              <Stat label="Expectancy per trade" value={inrSigned(overall.expectancy)} cls={tone(overall.expectancy)} />
              <Stat label="Average return" value={pct(overall.avg_return_pct)} sub="on capital used, per trade" />
              <Stat label="Max drawdown" value={inr(overall.max_drawdown)} sub="of the running net P&L, in time order" />
              <Stat label="Average holding" value={minutes(overall.avg_holding_min)} />
            </div>
            {ex?.truncated && <p className="muted" style={{ fontSize: 12 }}>{`Read the latest ${num(ex.rows_read, 0)} trades only; narrow the dates to see the rest.`}</p>}
          </div>
        )}
        {dims.length > 0 && <>
          <div className="filters" role="tablist" aria-label="Break down by">
            {dims.map((k) => (
              <button key={k} type="button" role="tab" aria-selected={dim === k} className={`btn${dim === k ? " primary" : ""}`} onClick={() => setDim(k)}>{by[k].label}</button>
            ))}
          </div>
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  <Th k="group" sort={sort} onSort={click} className="l">{cur?.label ?? "Group"}</Th>
                  <Th k="trades" sort={sort} onSort={click}>Trades (sample)</Th>
                  <Th k="win_rate" sort={sort} onSort={click}>Win %</Th>
                  <Th k="net_pnl" sort={sort} onSort={click}>Net P&amp;L</Th>
                  <Th k="avg_return_pct" sort={sort} onSort={click}>Average return</Th>
                  <Th k="avg_r" sort={sort} onSort={click}>Average R</Th>
                  <Th k="profit_factor" sort={sort} onSort={click}>Profit factor</Th>
                  <Th k="max_drawdown" sort={sort} onSort={click}>Max drawdown</Th>
                  <Th k="expectancy" sort={sort} onSort={click}>Expectancy</Th>
                  <Th k="avg_holding_min" sort={sort} onSort={click}>Average holding</Th>
                  <Th k="charges" sort={sort} onSort={click}>Charges</Th>
                  <Th className="l">Sample</Th>
                </tr>
              </thead>
              <tbody>
                {sorted.map((r) => (
                  <tr key={r.group}>
                    <td className="l"><strong>{groupWord(dim, r.group)}</strong></td>
                    <td className="mono">{num(r.trades, 0)}<small>{`${num(r.wins, 0)} won · ${num(r.losses, 0)} lost`}</small></td>
                    <td className="mono">{rate(r.win_rate)}</td>
                    <td className={`mono ${tone(r.net_pnl)}`}><strong>{inrSigned(r.net_pnl)}</strong></td>
                    <td className={`mono ${tone(r.avg_return_pct)}`}>{pct(r.avg_return_pct)}</td>
                    <td className={`mono ${tone(r.avg_r)}`}>{fixed(r.avg_r, 2)}</td>
                    <td className="mono">{fixed(r.profit_factor, 2)}</td>
                    <td className="mono">{inr(r.max_drawdown)}</td>
                    <td className={`mono ${tone(r.expectancy)}`}>{inrSigned(r.expectancy)}</td>
                    <td className="mono">{minutes(r.avg_holding_min)}</td>
                    <td className="mono">{inr(r.charges)}</td>
                    <td className="l">{r.small_sample ? <Pill cls="warn">{`under ${minSample}`}</Pill> : <Pill cls="st-mute">30+</Pill>}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>}
      </section>

      <section className="panel">
        <div className="head">
          <div>
            <h2>Price reaction after news <span className="tag">hypothetical · research only</span></h2>
            <p>{reactions?.note ?? "The stock’s own move after directional news, measured after each session."} These are not trades: no entry, no stop, no costs, and never read by a live decision.</p>
          </div>
          <div className="ctrl">
            {Object.entries(REACT_BY).map(([k, w]) => (
              <button key={k} type="button" className={`btn${reactBy === k ? " primary" : ""}`} aria-pressed={reactBy === k} onClick={() => setReactBy(k)}>{w}</button>
            ))}
          </div>
        </div>
        {!reactions?.items ? <Empty>No reaction measured yet: it is written after each session (15:45 IST) for every directional news item.</Empty> : (
          <div className="scroll">
            <table>
              <thead><tr><Th className="l">{REACT_BY[reactBy]}</Th><Th>News items</Th><Th>5 min</Th><Th>15 min</Th><Th>30 min</Th><Th>60 min</Th><Th>To the close</Th><Th>Positive at the close</Th><Th className="l">Sample</Th></tr></thead>
              <tbody>{((reactions[reactBy] ?? []) as Any[]).map((r) => (
                <tr key={r.group}>
                  <td className="l"><strong>{reactBy === "by_score" ? r.group : catWord(r.group)}</strong></td>
                  <td className="mono">{num(r.items, 0)}</td>
                  {(["m5", "m15", "m30", "m60", "eod"] as const).map((k) => <td key={k} className={`mono hyp ${tone(r[k])}`}>{pct(r[k], 2)}</td>)}
                  <td className="mono hyp">{rate(r.positive_eod_share)}</td>
                  <td className="l">{r.small_sample ? <Pill cls="warn">{`under ${minSample}`}</Pill> : <Pill cls="st-mute">30+</Pill>}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>

      <section className="panel">
        <div className="head">
          <div>
            <h2>What refused setups did afterwards <span className="tag">hypothetical · research only</span></h2>
            <p>{missed?.note ?? "What a refused setup’s stock did after the refusal."} Kept apart from the paper record on purpose.</p>
          </div>
        </div>
        {!missed?.items ? <Empty>Nothing measured yet in this range.</Empty> : (
          <div className="scroll">
            <table>
              <thead><tr><Th className="l">Refusal reason</Th><Th>Setups</Th><Th>After 30 min</Th><Th>To the close</Th><Th>Average best move</Th><Th>Average worst move</Th><Th className="l">Sample</Th></tr></thead>
              <tbody>{((missed.by_reason ?? []) as Any[]).map((r) => (
                <tr key={r.code}>
                  <td className="l"><strong>{STATUS_WORD[r.code] ?? r.code}</strong></td>
                  <td className="mono">{num(r.items, 0)}</td>
                  <td className={`mono hyp ${tone(r.avg_m30)}`}>{pct(r.avg_m30)}</td>
                  <td className={`mono hyp ${tone(r.avg_eod)}`}>{pct(r.avg_eod)}</td>
                  <td className="mono hyp">{pct(r.avg_max_favourable)}</td>
                  <td className="mono hyp">{pct(r.avg_max_adverse)}</td>
                  <td className="l">{r.small_sample ? <Pill cls="warn">{`under ${minSample}`}</Pill> : <Pill cls="st-mute">30+</Pill>}</td>
                </tr>
              ))}</tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
