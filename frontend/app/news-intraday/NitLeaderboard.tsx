"use client";
// News-Based Intraday Trading -> Strategy Leaderboard: the app's common leaderboard - the Rank column (StrategyRank) and
// Daily performance, Win/Loss days, the table filters and View all details with each strategy's equity curve
// (StrategyDays) - over the eight NEWS strategies, each on its own Rs 10,00,000 paper account.
import { useMemo, useState } from "react";
import { DayDetailsButton, DayFilterBar, DayHeads, DayTds, useStrategyDays } from "../../components/StrategyDays";
import { RankNote, RankTd, RankTh, sortByRank, useStrategyRanks } from "../../components/StrategyRank";
import {
  type Any, type StrategyRow, getLeaderboard, getTrades, inr, inrSigned, minutes, num, pct, rate, tIST, toggleStrategy, tone, usePoll,
} from "../../lib/newsIntraday";
import { Empty, ErrorLine, ExportButtons, Pill, Th, cells, useSort } from "./NitBits";
import { exportTable } from "./nitExport";

export const LEADER_HEAD = ["Strategy ID", "Strategy", "ON", "Initial capital", "Capital deployed", "Available capital", "Trading days",
  "Gross P&L (closed, before charges)", "Net P&L (closed)", "Open P&L", "Return %", "Average daily return %", "Return on deployed capital %",
  "Total trades", "Winning trades", "Losing trades", "Win %", "Profit factor", "t-stat", "Open positions", "Winning days", "Losing days",
  "Winning days %", "Expectancy per trade", "Average profit per day", "Maximum drawdown", "Maximum drawdown %", "Current drawdown",
  "Current drawdown %", "Average planned reward-to-risk", "Average realized R", "Average news score", "Average technical score",
  "Long-side P&L", "Short-side P&L", "Trading charges", "Average holding (min)", "Proven (30+ trades)", "Warnings"];
export const leaderRow = (r: StrategyRow) => cells([r.strategy_id, r.name, r.enabled !== false, r.initial_capital, r.deployed,
  r.available_cash, r.trading_days, r.gross_pnl, r.net_pnl, r.unrealized, r.return_pct, r.avg_daily_return_pct, r.return_on_deployed_pct,
  r.trades, r.wins, r.losses, r.win_rate === null ? null : r.win_rate * 100, r.profit_factor, r.t_stat, r.open_positions, r.winning_days,
  r.losing_days, r.winning_days_pct, r.expectancy, r.avg_profit_per_day, r.max_drawdown, r.max_drawdown_pct, r.current_drawdown,
  r.current_drawdown_pct, r.avg_planned_rr, r.avg_r, r.avg_news_score, r.avg_tech_score, r.long_pnl, r.short_pnl, r.charges,
  r.avg_holding_min, r.sample_ok ? "yes" : "no", (r.warnings ?? []).join("; ")]);

export const TRADE_HEAD = ["Trade ID", "Strategy", "Strategy version", "Settings version", "News ID", "Headline", "Source URL", "Symbol",
  "Direction", "Quantity", "Entry time (IST)", "Entry price", "Exit time (IST)", "Exit price", "Stop-loss (initial)", "Stop-loss (final)",
  "Target", "Gross P&L", "Charges", "Net P&L", "Return %", "R multiple", "Exit reason", "News score", "Technical score", "Category",
  "News timing", "News age at entry (min)", "Market regime", "Holding (min)", "Max favourable (Rs/share)", "Max adverse (Rs/share)",
  "Capital deployed", "Leverage"];
export const tradeRow = (p: Any) => cells([p._id, p.strategy_id, p.strategy_version, p.settings_version, p.event_id, p.headline, p.news_url,
  p.symbol, p.direction, p.qty, tIST(p.opened_at), p.entry_price, tIST(p.closed_at), p.exit_price, p.initial_stoploss ?? p.stoploss,
  p.stoploss, p.target, p.gross_pnl, p.charges, p.realized_pnl, p.return_pct, p.r_multiple, p.exit_reason, p.news_score, p.tech_score,
  p.category, p.timing, p.news_age_min, p.regime, p.holding_min, p.mfe_ps, p.mae_ps, p.capital_deployed, p.leverage]);

export default function NitLeaderboard({ onChanged }: { onChanged: () => void }) {
  const lb = usePoll(() => getLeaderboard(), 30000, []);
  const ranks = useStrategyRanks("news-intraday");
  const sd = useStrategyDays("news-intraday");
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const rows = useMemo(() => (lb.data?.strategies ?? []) as StrategyRow[], [lb.data]);
  const ranked = useMemo(() => sortByRank(rows, ranks, (r) => r.strategy_id), [rows, ranks]);
  // the page's own day filter decides which rows exist; the app-wide leaderboard bar (Search, Win rate, Winning days %,
  // Return %, Trading days, date range, Export) mounts over this table by itself, from its Daily performance column
  const filtered = ranked.filter((r) => sd.pass(r.strategy_id));
  const get = (r: StrategyRow, k: string) => (r as unknown as Record<string, unknown>)[k];
  const { sorted, sort, click } = useSort(filtered, get, null);

  const toggle = async (r: StrategyRow) => {
    const on = r.enabled !== false;
    if (on && !window.confirm(`Switch ${r.strategy_id} OFF? It stops taking NEW paper entries; its open positions keep their stops, targets and the 15:05 square-off. Its record and capital are kept.`)) return;
    setBusy(r.strategy_id);
    setMsg(null);
    try {
      const res = await toggleStrategy(r.strategy_id, !on);
      setMsg(`${r.strategy_id} switched ${res.enabled ? "ON" : "OFF"} (settings version ${res.version}).`);
      await lb.reload();
      onChanged();
    } catch (e) {
      setMsg(`Could not switch ${r.strategy_id}: ${e instanceof Error ? e.message : "error"}`);
    } finally {
      setBusy(null);
    }
  };
  const exportBoard = (fmt: "csv" | "xlsx") => exportTable(fmt, "news-intraday-leaderboard", "Leaderboard", LEADER_HEAD, sorted.map(leaderRow));
  const exportOne = async (r: StrategyRow, fmt: "csv" | "xlsx") => {
    const t = await getTrades({ strategy: r.strategy_id, limit: 5000, full: true });
    exportTable(fmt, `news-intraday-${r.strategy_id}`, r.strategy_id, TRADE_HEAD, ((t.items ?? []) as Any[]).map(tradeRow));
  };

  return (
    <section className="panel">
      <div className="head">
        <div><h2>Strategy Leaderboard</h2>
          <p>{`${lb.data?.note ?? "Each strategy trades its own ₹10,00,000 paper account."} Ranked by the app’s common Rank (the same seven factors as every board). Returns are after every charge; open P&L is net of the cost to close.`}</p></div>
        <ExportButtons label="leaderboard" make={exportBoard} />
      </div>
      {ranks && <RankNote board={ranks} />}
      <div style={{ padding: "0 16px" }}>
        <DayFilterBar sd={sd} ids={rows.map((r) => r.strategy_id)} />
      </div>
      {msg && <p className="note">{msg}</p>}
      <ErrorLine error={lb.error} onRetry={lb.reload} />
      {!lb.data && !lb.error && <Empty>Loading the eight accounts…</Empty>}
      {lb.data && <div className="scroll"><table>
        <thead><tr>
          {ranks && <RankTh />}
          <Th k="strategy_id" sort={sort} onSort={click} className="l">Strategy</Th><Th className="l">ON / OFF</Th>
          <Th k="initial_capital" sort={sort} onSort={click}>Initial capital</Th><Th k="deployed" sort={sort} onSort={click}>Deployed</Th>
          <Th k="available_cash" sort={sort} onSort={click}>Available</Th><Th k="trading_days" sort={sort} onSort={click}>Trading days</Th>
          <Th k="gross_pnl" sort={sort} onSort={click} title="Closed trades, before charges">Gross P&amp;L</Th>
          <Th k="net_pnl" sort={sort} onSort={click} title="Closed trades, after every charge">Net P&amp;L</Th>
          <Th k="return_pct" sort={sort} onSort={click} title="Closed plus open P&L, on Rs 10 lakh">Return</Th>
          <Th k="avg_daily_return_pct" sort={sort} onSort={click}>Avg / trading day</Th>
          <Th k="return_on_deployed_pct" sort={sort} onSort={click} title="Net P&L of closed trades / the capital those trades deployed">On deployed</Th>
          <Th k="trades" sort={sort} onSort={click}>Trades</Th><Th k="wins" sort={sort} onSort={click}>Won</Th><Th k="losses" sort={sort} onSort={click}>Lost</Th>
          <Th k="win_rate" sort={sort} onSort={click}>Win %</Th><Th k="profit_factor" sort={sort} onSort={click}>Profit factor</Th>
          <Th k="t_stat" sort={sort} onSort={click} title="t-statistic of the mean trade (needs 2+ trades)">t-stat</Th>
          <Th k="open_positions" sort={sort} onSort={click}>Open</Th>
          <DayHeads sd={sd} />
          <Th k="expectancy" sort={sort} onSort={click}>Expectancy / trade</Th><Th k="avg_profit_per_day" sort={sort} onSort={click}>Avg profit / day</Th>
          <Th k="max_drawdown" sort={sort} onSort={click}>Max drawdown</Th><Th k="current_drawdown" sort={sort} onSort={click}>Current drawdown</Th>
          <Th k="avg_planned_rr" sort={sort} onSort={click} title="Planned reward-to-risk after costs, at entry">Avg R:R</Th>
          <Th k="avg_news_score" sort={sort} onSort={click}>Avg news score</Th><Th k="avg_tech_score" sort={sort} onSort={click}>Avg tech score</Th>
          <Th k="long_pnl" sort={sort} onSort={click}>Long P&amp;L</Th><Th k="short_pnl" sort={sort} onSort={click}>Short P&amp;L</Th>
          <Th k="charges" sort={sort} onSort={click}>Charges</Th><Th className="l">Warnings</Th><Th className="l">Export</Th>
        </tr></thead>
        <tbody>{sorted.map((r) => {
          const on = r.enabled !== false;
          return (
            <tr key={r.strategy_id}>
              {ranks && <RankTd board={ranks} id={r.strategy_id} />}
              <td className="l"><strong>{r.strategy_id}</strong> {r.name}
                <small>{r.sides.join(" / ")} · {r.timeframe ?? "5m"} · v{r.version}{r.settings_version ? ` · settings v${r.settings_version}` : ""}</small>
                {!r.sample_ok && <Pill cls="st-mute" title={`Fewer than ${r.min_trades} closed trades: not proven`}>unproven</Pill>}
                <DayDetailsButton sd={sd} id={r.strategy_id} name={`${r.strategy_id} ${r.name}`} market="News-Based Intraday Trading"
                  capital={r.initial_capital} basis="its own ₹10,00,000 paper account" /></td>
              <td className="l">
                <button type="button" className={`switch${on ? " on" : ""}`} disabled={busy === r.strategy_id} onClick={() => void toggle(r)}
                  aria-pressed={on} title={on ? "ON: takes new paper entries" : "OFF: no new entries; open positions are still managed"}>
                  <span className="track" />{on ? "ON" : "OFF"}</button>
                {r.halted_today && <small className="down">daily loss limit hit</small>}
              </td>
              <td className="mono">{inr(r.initial_capital)}</td><td className="mono">{inr(r.deployed)}</td>
              <td className="mono">{inr(r.available_cash)}</td><td className="mono">{r.trading_days}</td>
              <td className={`mono ${tone(r.gross_pnl)}`}>{inrSigned(r.gross_pnl)}</td>
              <td className={`mono ${tone(r.net_pnl)}`}><strong>{inrSigned(r.net_pnl)}</strong>{r.unrealized ? <small>open {inrSigned(r.unrealized)}</small> : null}</td>
              <td className={`mono ${tone(r.return_pct)}`}>{pct(r.return_pct, 3)}</td>
              <td className={`mono ${tone(r.avg_daily_return_pct)}`}>{pct(r.avg_daily_return_pct, 3)}</td>
              <td className={`mono ${tone(r.return_on_deployed_pct)}`}>{pct(r.return_on_deployed_pct, 3)}</td>
              <td className="mono">{r.trades}</td><td className="mono up">{r.wins}</td><td className="mono down">{r.losses}</td>
              <td className="mono">{rate(r.win_rate)}</td><td className="mono">{num(r.profit_factor, 2)}</td><td className="mono">{num(r.t_stat, 2)}</td>
              <td className="mono">{r.open_positions}</td>
              <DayTds sd={sd} id={r.strategy_id} capital={r.initial_capital} />
              <td className={`mono ${tone(r.expectancy)}`}>{inrSigned(r.expectancy)}</td>
              <td className={`mono ${tone(r.avg_profit_per_day)}`}>{inrSigned(r.avg_profit_per_day)}</td>
              <td className="mono down">{inr(r.max_drawdown)}<small>{pct(-r.max_drawdown_pct, 2)}</small></td>
              <td className="mono">{inr(r.current_drawdown)}<small>{pct(-r.current_drawdown_pct, 2)}</small></td>
              <td className="mono">{r.avg_planned_rr !== null ? `${num(r.avg_planned_rr, 2)} : 1` : "—"}<small>{r.avg_r !== null ? `realized ${num(r.avg_r, 2)}R` : ""}</small></td>
              <td className="mono">{num(r.avg_news_score, 1)}</td><td className="mono">{num(r.avg_tech_score, 1)}</td>
              <td className={`mono ${tone(r.long_pnl)}`}>{inrSigned(r.long_pnl)}</td><td className={`mono ${tone(r.short_pnl)}`}>{inrSigned(r.short_pnl)}</td>
              <td className="mono">{inr(r.charges)}<small>{r.avg_holding_min !== null ? `held ${minutes(r.avg_holding_min)} avg` : ""}</small></td>
              <td className="warnings">{(r.warnings ?? []).length ? r.warnings.join("; ") : "—"}</td>
              <td className="l"><span className="exports"><button type="button" onClick={() => void exportOne(r, "csv")}>CSV</button>
                <button type="button" onClick={() => void exportOne(r, "xlsx")}>Excel</button></span></td>
            </tr>
          );
        })}</tbody>
      </table></div>}
      {lb.data && !sorted.length && <Empty>No strategy matches these filters.</Empty>}
      <p className="note">Daily performance boxes, win and loss days and View all details (equity curve, calendar, every trade) come from the app’s common Strategy Days board for this module. A strategy is never called proven on fewer than {rows[0]?.min_trades ?? 30} closed trades.</p>
    </section>
  );
}
