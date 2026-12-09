"use client";
// News-Based Intraday Trading (Dec 2026) - PAPER ONLY. Exchange announcements (NSE) are classified and scored; a trade
// needs qualifying news AND a technical confirmation on the chart, decided by deterministic strategy rules. Eight
// strategies, NEWS-01 to NEWS-08, each on its own Rs 10,00,000 paper account. The module has no order client: nothing
// here can reach a broker. Backend: app/api/routes/news_intraday.py and app/services/news_intraday/.
import { useCallback, useEffect, useMemo, useState } from "react";
import PageHeader from "../../components/PageHeader";
import {
  type Any, MODULE_STATE_WORD, emergencySquareOff, getAnalytics, getDaily, getLeaderboard, getOverview, getRejections, getTrades,
  setPauseEntries, todayIST, usePoll,
} from "../../lib/newsIntraday";
import NitAnalytics from "./NitAnalytics";
import { Drawer, Pill, cells } from "./NitBits";
import NitHealth from "./NitHealth";
import NitLeaderboard, { LEADER_HEAD, TRADE_HEAD, leaderRow, tradeRow } from "./NitLeaderboard";
import NitNews from "./NitNews";
import NitOverview from "./NitOverview";
import NitPositions from "./NitPositions";
import NitRejections, { REJECTION_HEAD, rejectionRow } from "./NitRejections";
import NitScanner from "./NitScanner";
import NitSettings from "./NitSettings";
import NitStyles from "./NitStyles";
import NitTrades from "./NitTrades";
import { type Sheet, exportTable, exportWorkbook } from "./nitExport";
import { type Health, engineHealth, feedHealth, streamHealth } from "./nitHealthWords";

const TABS = [
  { id: "overview", label: "Overview" },
  { id: "news", label: "Live News Feed" },
  { id: "scanner", label: "Confirmation Scanner" },
  { id: "leaderboard", label: "Strategy Leaderboard" },
  { id: "positions", label: "Open Positions" },
  { id: "trades", label: "Trade History" },
  { id: "rejections", label: "Rejected Signals" },
  { id: "analytics", label: "News Performance Analytics" },
  { id: "settings", label: "Strategy Settings" },
  { id: "health", label: "System Health" },
] as const;
type TabId = (typeof TABS)[number]["id"];
const isTab = (x: string | null): x is TabId => !!x && TABS.some((t) => t.id === x);
const FALLBACK_IDS = ["NEWS-01", "NEWS-02", "NEWS-03", "NEWS-04", "NEWS-05", "NEWS-06", "NEWS-07", "NEWS-08"];

const DAILY_HEAD = ["Day", "Strategy", "Trades", "Wins", "Losses", "Gross P&L", "Charges", "Net P&L", "Long-side net", "Short-side net",
  "Opening equity", "Closing equity", "Return %", "Open at the report", "Failed exits", "Halted"];
const dailyRow = (d: Any) => cells([d.day, d.strategy_id, d.trades, d.wins, d.losses, d.gross, d.charges, d.net, d.long_net, d.short_net,
  d.opening_equity, d.closing_equity, d.return_pct, d.open_at_report, d.failed_exits, d.halted]);

function HealthChip({ title, h }: { title: string; h: Health }) {
  const cls = h.cls === "ok" ? "on" : h.cls === "bad" ? "bad" : h.cls === "warn" ? "warn" : "st-mute";
  return <span title={h.detail}>{title}{" "}<Pill cls={cls}>{h.word}</Pill></span>;
}

export default function NewsIntradayPage() {
  const [tab, setTab] = useState<TabId>("overview");
  const ov = usePoll(() => getOverview(), 30000, []);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [sqOpen, setSqOpen] = useState(false);

  useEffect(() => {
    const t = new URLSearchParams(window.location.search).get("tab");
    if (isTab(t)) setTab(t);
  }, []);
  const go = useCallback((id: TabId) => {
    setTab(id);
    const u = new URL(window.location.href);
    if (id === "overview") u.searchParams.delete("tab"); else u.searchParams.set("tab", id);
    window.history.replaceState(window.history.state, "", u.toString());
  }, []);

  const o = ov.data;
  const meta = useMemo(() => o?.strategy_meta ?? [], [o]);
  const ids = useMemo(() => (meta.length ? meta.map((s) => s.id) : FALLBACK_IDS), [meta]);
  const names = useMemo(() => Object.fromEntries(meta.map((s) => [s.id, s.name])) as Record<string, string>, [meta]);
  const eng = engineHealth(o ?? null);
  const feed = feedHealth(o ?? null);
  const stream = streamHealth(o ?? null);
  const paused = !!o?.entries_paused;
  const state = o?.module_state ?? "UNKNOWN";
  const openCount = (o?.strategies ?? []).reduce((n, s) => n + (s.open_positions ?? 0), 0);
  const warn = eng.cls === "bad" || feed.cls === "bad" || (o?.failed_exits ?? 0) > 0;

  const pause = async () => {
    if (!paused && !window.confirm("Pause NEW paper entries for all eight strategies? Open positions keep their stops, targets and the 15:05 square-off.")) return;
    setBusy("pause");
    setMsg(null);
    try {
      const r = await setPauseEntries(!paused);
      setMsg(r.pause_entries ? "New entries are paused. Open positions are still managed." : "New entries are allowed again.");
      await ov.reload();
    } catch (e) {
      setMsg(`Could not change it: ${e instanceof Error ? e.message : "error"}`);
    } finally {
      setBusy(null);
    }
  };

  const fullReport = async () => {
    setBusy("report");
    setMsg(null);
    try {
      const [lb, daily, trades, rej, an] = await Promise.all([
        getLeaderboard(), getDaily({}), getTrades({ limit: 5000, full: true }), getRejections({ limit: 5000 }), getAnalytics({}),
      ]);
      const by = (an?.executed?.by ?? {}) as Record<string, { label: string; rows: Any[] }>;
      const statHead = ["Dimension", "Group", "Trades", "Win %", "Net P&L", "Average return %", "Profit factor", "Expectancy", "Max drawdown",
        "Average holding (min)", "Fewer than 30 trades"];
      const sheets: Sheet[] = [
        { name: "Strategy leaderboard", head: LEADER_HEAD, rows: ((lb?.strategies ?? []) as Any[]).map(leaderRow) },
        { name: "Daily performance", head: DAILY_HEAD, rows: ((daily?.items ?? []) as Any[]).map(dailyRow) },
        { name: "Trade history", head: TRADE_HEAD, rows: ((trades?.items ?? []) as Any[]).map(tradeRow) },
        { name: "News analytics", head: statHead, rows: Object.values(by).flatMap((d) => d.rows.map((r) => cells([d.label, r.group, r.trades,
          r.win_rate === null || r.win_rate === undefined ? null : r.win_rate * 100, r.net_pnl, r.avg_return_pct, r.profit_factor, r.expectancy,
          r.max_drawdown, r.avg_holding_min, r.small_sample ? "yes" : "no"]))) },
        { name: "Rejected signals", head: REJECTION_HEAD, rows: ((rej?.items ?? []) as Any[]).map(rejectionRow) },
        { name: "About this report", head: ["Note"], rows: [
          ["News-Based Intraday Trading - PAPER TRADING ONLY. No broker order was ever placed."],
          ["Each strategy has its own Rs 10,00,000 paper account. Net P&L is after modelled Angel One intraday charges; slippage is inside the fill prices."],
          ["Columns marked HYPOTHETICAL are what a refused setup's stock did afterwards: research only, never part of any account."],
          ["Fewer than 30 trades is not enough to call a strategy proven."],
          [`Written ${new Date().toISOString()} from the live module data.`],
        ] },
      ];
      exportWorkbook(`news-intraday-full-performance-report-${todayIST()}`, sheets);
    } catch (e) {
      setMsg(`The report could not be built: ${e instanceof Error ? e.message : "error"}`);
    } finally {
      setBusy(null);
    }
  };

  const dailyExport = async (fmt: "csv" | "xlsx") => {
    setBusy("daily");
    try {
      const d = await getDaily({});
      exportTable(fmt, "news-intraday-daily-performance", "Daily performance", DAILY_HEAD, ((d?.items ?? []) as Any[]).map(dailyRow));
    } catch (e) {
      setMsg(`Could not export: ${e instanceof Error ? e.message : "error"}`);
    } finally {
      setBusy(null);
    }
  };

  return (
    <div className="nit">
      <NitStyles />
      <PageHeader
        crumb="Trading / News-Based Intraday Trading"
        title="News-Based Intraday Trading"
        subtitle="NSE announcements, classified and scored, traded only when the chart confirms them. Eight strategies, each with its own Rs 10,00,000 paper account."
        onRefresh={() => ov.reload()}
        refreshing={ov.loading}
        actions={<span className="paper-badge">PAPER TRADING ONLY · NO BROKER ORDERS</span>}
      />

      <div className={`banner${warn ? " warn" : ""}`} role="status">
        <span className="grow">
          <strong>{`Module ${MODULE_STATE_WORD[state] ?? state}`}</strong>
          {paused ? " · new entries PAUSED" : ""}
          {` · ${openCount} open paper position${openCount === 1 ? "" : "s"}`}
          {(o?.failed_exits ?? 0) > 0 ? ` · ${o?.failed_exits} square-off${o?.failed_exits === 1 ? "" : "s"} failed (settled after the close, never at an invented price)` : ""}
          <br />
          News alone never opens a trade, and neither does a chart alone: both must agree, inside 09:15-14:30, within every risk limit.
        </span>
        <HealthChip title="Engine" h={eng} />
        <HealthChip title="News feed" h={feed} />
        <HealthChip title="Market data" h={stream} />
        <span className="ctrl">
          <button type="button" className="btn" disabled={busy !== null || !o} onClick={() => { void pause(); }}>{paused ? "Allow new entries" : "Pause new entries"}</button>
          <button type="button" className="btn danger" disabled={!o || openCount === 0} onClick={() => setSqOpen(true)}
            title={openCount ? "Close this module’s PAPER positions now" : "No open paper position"}>Emergency paper square-off</button>
          <button type="button" className="btn" disabled={busy !== null} onClick={() => { void fullReport(); }}>{busy === "report" ? "Building the report…" : "Full Performance Report (Excel)"}</button>
          <span className="exports"><span className="exports-label">Daily performance</span>
            <button type="button" disabled={busy !== null} onClick={() => { void dailyExport("csv"); }}>CSV</button>
            <button type="button" disabled={busy !== null} onClick={() => { void dailyExport("xlsx"); }}>Excel</button>
          </span>
        </span>
      </div>
      {msg && <div className="banner" role="status">{msg}</div>}

      <nav className="tabs" role="tablist" aria-label="News-Based Intraday Trading">
        {TABS.map((t) => (
          <button key={t.id} type="button" role="tab" aria-selected={tab === t.id} className={tab === t.id ? "on" : ""} onClick={() => go(t.id)}>
            {t.label}
            {t.id === "positions" && openCount > 0 && <span className="count">{openCount}</span>}
            {t.id === "news" && (o?.news_today?.total ?? 0) > 0 && <span className="count">{o?.news_today?.total}</span>}
          </button>
        ))}
      </nav>

      {tab === "overview" && <NitOverview ov={o ?? null} error={ov.error} reload={() => { void ov.reload(); }} />}
      {tab === "news" && <NitNews />}
      {tab === "scanner" && <NitScanner />}
      {tab === "leaderboard" && <NitLeaderboard onChanged={() => { void ov.reload(); }} />}
      {tab === "positions" && <NitPositions strategyNames={names} />}
      {tab === "trades" && <NitTrades strategyIds={ids} />}
      {tab === "rejections" && <NitRejections strategyIds={ids} />}
      {tab === "analytics" && <NitAnalytics strategyIds={ids} />}
      {tab === "settings" && <NitSettings onChanged={() => { void ov.reload(); }} />}
      {tab === "health" && <NitHealth ov={o ?? null} />}

      {sqOpen && <SquareOff ids={ids} onClose={() => setSqOpen(false)} onDone={(text) => { setMsg(text); setSqOpen(false); void ov.reload(); }} />}
    </div>
  );
}

/** Close this module's PAPER positions now, against fresh quotes. Needs the words typed; touches nothing outside the module. */
function SquareOff({ ids, onClose, onDone }: { ids: string[]; onClose: () => void; onDone: (text: string) => void }) {
  const [typed, setTyped] = useState("");
  const [sid, setSid] = useState("");
  const [busy, setBusy] = useState(false);
  const [err, setErr] = useState<string | null>(null);
  const run = async () => {
    setBusy(true);
    setErr(null);
    try {
      const r = await emergencySquareOff(sid || undefined);
      const c = (r.closed ?? []).length;
      const w = (r.waiting_for_quote ?? []).length;
      onDone(`Emergency paper square-off: ${c} position${c === 1 ? "" : "s"} closed at fresh quotes${w ? `; ${w} waiting for a fresh quote (the engine retries every 5 s and never uses an invented price)` : ""}.`);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "error");
    } finally {
      setBusy(false);
    }
  };
  return (
    <Drawer title="Emergency paper square-off" sub="Closes this module’s PAPER positions at fresh quotes. No broker is involved." onClose={onClose}>
      <p style={{ fontSize: 13, lineHeight: 1.6 }}>
        Every open paper position of the chosen strategy (or of all eight) is closed now at the current quote, with the usual
        charges and slippage. A position without a fresh quote is retried by the engine; it is never closed at a made-up price.
        Nothing outside this module is touched.
      </p>
      <div className="filters" style={{ padding: 0 }}>
        <label>Strategy<select value={sid} onChange={(e) => setSid(e.target.value)}><option value="">All eight</option>{ids.map((s) => <option key={s} value={s}>{s}</option>)}</select></label>
        <label>Type SQUARE OFF to confirm<input value={typed} onChange={(e) => setTyped(e.target.value)} autoComplete="off" style={{ width: 160 }} /></label>
        <button type="button" className="btn danger" disabled={busy || typed.trim() !== "SQUARE OFF"} onClick={() => { void run(); }}>{busy ? "Closing…" : "Close the paper positions"}</button>
        <button type="button" className="btn" onClick={onClose}>Cancel</button>
      </div>
      {err && <div className="err" style={{ marginTop: 12 }}>{`Not done: ${err}`}</div>}
    </Drawer>
  );
}
