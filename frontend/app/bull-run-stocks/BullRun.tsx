"use client";

// Fundamentally Strong Bull-Run Stocks (Dec 2026), a child of Fundamental Rating in the sidebar. Its route is
// /bull-run-stocks, not under /fundamentals, so the page header shows this module's own Main Control switch
// ("bull_run") rather than the parent's. Backend /api/fundamentals/bull-run (app/services/bull_run).
import { useCallback, useEffect, useMemo, useState } from "react";
import PageHeader from "../../components/PageHeader";
import {
  Any, ago, day, fetchBacktest, fetchConfig, fetchFacets, fetchSummary, fetchWatchlist, saveConfig, startRefresh,
} from "../../lib/bullRun";
import Backtest from "./Backtest";
import Dashboard from "./Dashboard";
import Leaderboard from "./Leaderboard";
import PaperTrading from "./PaperTrading";
import BrsStyles from "./styles";

type TabDef = { key: string; label: string; note?: string; universe?: boolean };
const TABS: TabDef[] = [
  { key: "dashboard", label: "Dashboard" },
  { key: "qualified", label: "All Qualified Stocks", universe: false,
    note: "Every gate passed: fundamental score, bull-run strength and combined score at their thresholds, a confirmed trend (stages 3-7), liquidity, current financial data and no critical red flag. Click any stock for the full analysis." },
  { key: "paper", label: "Paper Trading" },
  { key: "early", label: "Early Bull-Run Stocks",
    note: "Stage 2: a new uptrend (price above a rising-or-flat 200-day with the 50-day above it) that the 8-point trend template has not confirmed yet. Unconfirmed setups, kept apart from the confirmed runs. In 10 years of history stage 2 on its own did not beat the median stock; treat these as a watchlist." },
  { key: "confirmed", label: "Confirmed Bull-Run Stocks", note: "Stage 3: at least 7 of the 8 trend-template points hold." },
  { key: "strong", label: "Strong Bull-Run Stocks", note: "Stage 4 (all 8 template points, ADX 25+, within 10% of the 52-week high, RS 80+) and stage 5 (accelerating momentum, ADX 30+, near the high). Stage 4 was the best-performing stage in the backtest." },
  { key: "potential_breakout", label: "Potential Breakout Stocks", note: "Within 5% below the pivot of a tight base or a volatility contraction (VCP), not yet through it. A setup, not a breakout." },
  { key: "fresh_breakout", label: "Fresh Breakout Stocks", note: "Closed above the prior 52-week high in the last 10 sessions. Breakouts on 1.5x+ volume are marked in the stock page; 41% of historical breakouts failed within 20 sessions." },
  { key: "pullback", label: "Fundamentally Strong Pullback Stocks", note: "In a confirmed run (stages 3-6), 8-25% below the 52-week high, holding within 3% of the 50-day average on lighter volume." },
  { key: "undervalued", label: "Fundamentally Strong Undervalued Stocks", note: "PEG 1.5 or less with 15%+ profit growth, or a valuation score of 70+ (P/E against its industry and its own history, PEG, EV/EBITDA, free-cash-flow yield)." },
  { key: "high52", label: "52-Week High Stocks", note: "Within 2% of the 52-week high." },
  { key: "ath", label: "All-Time High Stocks", note: "Within 3% of the all-time high (full-history highs from the All Time High desk where known, else the 10-year store)." },
  { key: "inst_accum", label: "Institutional Accumulation", note: "FII + DII holding up 1pp+ over 4 quarters (or 0.5pp+ last quarter), with up-day volume above down-day volume or delivery above its own average." },
  { key: "earnings_accel", label: "Earnings Acceleration", note: "Year-on-year profit growth faster in each of the last three quarters, latest 20%+, with sales growing." },
  { key: "sector_leaders", label: "Sector Leaders", note: "The top three combined scores in each sector (70+).", universe: false },
  { key: "multibagger", label: "Potential Multibagger Candidates", universe: false,
    note: "A screen, not a prediction: strong fundamentals, market cap under Rs 20,000 Cr, 3-year sales growth 20%+ and profit growth 25%+, ROCE/ROE 18%+, debt/equity 0.5 or less, PEG 2 or less, in stages 2-5." },
  { key: "newly_qualified", label: "Newly Qualified Stocks", universe: false, note: "Qualified in the last 14 days of scans." },
  { key: "weakening", label: "Weakening Bull-Run Stocks", note: "Stage 7 (overextended) or 8 (weakening), or a confirmed run with high reversal risk." },
  { key: "exit_history", label: "Bull-Run Exit History", note: "Runs that ended (moved to stage 9) in the last year, with the price at the end and the return since. The live record of qualifications that ended is in Historical Performance." },
  { key: "watchlist", label: "Watchlist", universe: false, note: "Stocks you starred. Their prices refresh every 15 minutes in market hours like the qualified list." },
  { key: "backtest", label: "Historical Performance and Backtesting" },
];

function Settings({ onClose, onSaved }: { onClose: () => void; onSaved: () => void }) {
  const [cfg, setCfg] = useState<Any>(null);
  const [w, setW] = useState<Record<string, string>>({});
  const [t, setT] = useState<Any>({});
  const [msg, setMsg] = useState<{ ok?: string; err?: string }>({});
  useEffect(() => {
    fetchConfig().then((c) => {
      setCfg(c);
      setW(Object.fromEntries(Object.entries(c.weights).map(([k, v]) => [k, String(v)])));
      setT({ ...c.thresholds });
    }).catch((e) => setMsg({ err: String(e?.message ?? e) }));
  }, []);
  if (!cfg) return null;
  const sum = Object.values(w).reduce((a, v) => a + (Number(v) || 0), 0);
  const half = (keys: string[]) => keys.reduce((a, k) => a + (Number(w[k]) || 0), 0);
  const save = async () => {
    setMsg({});
    try {
      const body = { weights: Object.fromEntries(Object.entries(w).map(([k, v]) => [k, Number(v)])),
        thresholds: { ...t, fund_min: Number(t.fund_min), bull_min: Number(t.bull_min), overall_min: Number(t.overall_min), liq_min_cr: Number(t.liq_min_cr) } };
      const r = await saveConfig(body);
      setMsg({ ok: r.rescoring ? "Saved. Every stock is being re-scored now (a few minutes)." : "Saved. A scan is already running; the next one uses these settings." });
      onSaved();
    } catch (e) {
      setMsg({ err: e instanceof Error ? e.message : String(e) });
    }
  };
  const stages: number[] = t.stages ?? [];
  return (
    <>
      <div className="drawer-bg" onClick={onClose} />
      <aside className="drawer" aria-label="Weights and thresholds">
        <h2>Weights and qualification thresholds</h2>
        <p className="note">The combined score is the weighted mean of the eleven categories (a category without data passes its
          weight to the others). Weights must add up to 100. These are your defaults from the specification; the backtest could
          test only the price half, and no weight was fitted to returns.</p>
        <h3 style={{ fontSize: 14 }}>Fundamental ({half(cfg.fund_keys)}%)</h3>
        {cfg.fund_keys.map((k: string) => (
          <div className="wrow" key={k}><span>{cfg.labels[k]}</span>
            <input type="number" min={0} max={50} value={w[k] ?? ""} onChange={(e) => setW({ ...w, [k]: e.target.value })} /></div>
        ))}
        <h3 style={{ fontSize: 14 }}>Technical and momentum ({half(cfg.tech_keys)}%)</h3>
        {cfg.tech_keys.map((k: string) => (
          <div className="wrow" key={k}><span>{cfg.labels[k]}</span>
            <input type="number" min={0} max={50} value={w[k] ?? ""} onChange={(e) => setW({ ...w, [k]: e.target.value })} /></div>
        ))}
        <div className={Math.abs(sum - 100) < 0.01 ? "ok" : "err"}>Total {sum}%{Math.abs(sum - 100) < 0.01 ? "" : " - must be 100"}</div>
        <h3 style={{ fontSize: 14, marginTop: 16 }}>Main leaderboard qualification</h3>
        {[["fund_min", "Fundamental Strength Score at least"], ["bull_min", "Bull-Run Strength Score at least"],
          ["overall_min", "Overall Combined Score at least"], ["liq_min_cr", "Median daily traded value at least (Rs Cr)"]].map(([k, l]) => (
          <div className="wrow" key={k}><span>{l}</span>
            <input type="number" value={t[k] ?? ""} onChange={(e) => setT({ ...t, [k]: e.target.value })} /></div>
        ))}
        <div style={{ padding: "8px 0", fontSize: 13 }}>
          <div style={{ marginBottom: 4 }}>Stages that count as a confirmed bullish trend</div>
          <div className="split">{[2, 3, 4, 5, 6, 7, 8].map((s) => (
            <label key={s} className={`chip${stages.includes(s) ? " on" : ""}`} style={{ cursor: "pointer" }}>
              <input type="checkbox" style={{ display: "none" }} checked={stages.includes(s)}
                onChange={(e) => setT({ ...t, stages: e.target.checked ? [...stages, s].sort() : stages.filter((x) => x !== s) })} />
              Stage {s}
            </label>
          ))}</div>
        </div>
        <p className="note">Bull-run strength 75 was checked against 65, 70, 80 and 85 on 2016-2026: none beat it in all three periods,
          so 75 stays the default. The other thresholds are the specification&apos;s and are untested (fundamentals cannot be replayed point in time).</p>
        {msg.err && <div className="err">{msg.err}</div>}
        {msg.ok && <div className="ok">{msg.ok}</div>}
        <div className="split" style={{ marginTop: 10 }}>
          <button className="btn primary" onClick={save} disabled={Math.abs(sum - 100) > 0.01}>Save and re-score</button>
          <button className="btn" onClick={() => { setW(Object.fromEntries(Object.entries(cfg.defaults.weights).map(([k, v]) => [k, String(v)]))); setT({ ...cfg.defaults.thresholds }); }}>Reset to defaults</button>
          <button className="btn" onClick={onClose}>Close</button>
        </div>
      </aside>
    </>
  );
}

export default function BullRun() {
  const [tab, setTab] = useState("dashboard");
  const [s, setS] = useState<Any>(null);
  const [facets, setFacets] = useState<Any>(null);
  const [bt, setBt] = useState<Any>(null);
  const [err, setErr] = useState<string | null>(null);
  const [watch, setWatch] = useState<Set<string>>(new Set());
  const [nonce, setNonce] = useState(0);
  const [settings, setSettings] = useState(false);
  const [refreshing, setRefreshing] = useState(false);

  useEffect(() => {
    const h = window.location.hash.replace("#", "");
    if (h && TABS.some((t) => t.key === h)) setTab(h);
  }, []);
  const go = useCallback((k: string) => {
    setTab(k);
    try { window.history.replaceState(null, "", `#${k}`); } catch { /* ignore */ }
  }, []);
  const loadSummary = useCallback(async () => {
    try {
      setS(await fetchSummary());
      setErr(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  }, []);
  const loadWatch = useCallback(async () => {
    try {
      const r = await fetchWatchlist();
      setWatch(new Set((r.items ?? []).map((x: Any) => x._id)));
    } catch { /* the stars stay empty */ }
  }, []);
  useEffect(() => {
    loadSummary();
    loadWatch();
    fetchFacets().then(setFacets).catch(() => setFacets({}));
    fetchBacktest().then(setBt).catch(() => setBt({}));
  }, [loadSummary, loadWatch]);
  // while a scan runs, follow it
  useEffect(() => {
    if (!s?.running) return;
    const id = setInterval(loadSummary, 15000);
    return () => clearInterval(id);
  }, [s?.running, loadSummary]);

  const refresh = async () => {
    setRefreshing(true);
    try {
      await startRefresh();
      await loadSummary();
      setNonce((n) => n + 1);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setRefreshing(false);
    }
  };
  const cur = useMemo(() => TABS.find((t) => t.key === tab) ?? TABS[0], [tab]);
  const st = s?.status ?? {};
  const counts: Record<string, number | undefined> = { qualified: s?.qualified, early: s?.early_candidates };

  return (
    <div className="brs">
      <BrsStyles />
      <PageHeader crumb="Fundamental Rating › Fundamentally Strong Bull-Run Stocks" title="Fundamentally Strong Bull-Run Stocks"
        subtitle={<>Every NSE stock scored on its business and its price trend: companies with strong fundamentals, ranked by
          where they stand in a bull run - from accumulation through early, confirmed and strong runs to the end. Research only;
          nothing here places an order.</>}
        onRefresh={refresh} refreshing={refreshing || !!s?.running}
        actions={<button className="btn" onClick={() => setSettings(true)}>Weights and thresholds</button>} />
      <div className="banner"><b className="tag">Research</b><span>
        No score here is a buy signal or a forecast you can bank on. Over 2016-2026 the price rules picked stocks that beat the
        median NSE stock modestly (about +3% over 6 months) but not NIFTY 50, and the fundamental half could not be tested
        point in time. Every number on this page links back to filed results, NSE prices and stated rules.</span></div>
      <div className="statusline">
        <span>Data as of <b>{day(s?.as_of ?? st.as_of)}</b></span>
        <span>Last scan <b>{ago(st.at)}</b>{st.seconds ? ` in ${Math.round(st.seconds)}s` : ""}</span>
        {st.intraday_at && <span>Live prices <b>{ago(st.intraday_at)}</b> ({st.intraday_n ?? 0} stocks)</span>}
        <span>Price history <b>{st.store?.days ?? "—"}</b> sessions from {day(st.store?.first)}</span>
        {s?.running && <span><b>Scanning…</b> {s.phase ?? ""}</span>}
        {(st.last_error) && <span className="down">Last error: {st.last_error}</span>}
        <span>Sources: NSE bhavcopy and corporate actions, screener.in filings (via Fundamental Rating), NSE announcements and deals, Angel One live prices</span>
      </div>
      {err && <div className="err">{err}</div>}
      <nav className="tabs" aria-label="Bull-run sections">
        {TABS.map((t) => (
          <button key={t.key} className={tab === t.key ? "on" : ""} onClick={() => go(t.key)}>
            {t.label}{counts[t.key] != null && <span className="count">{counts[t.key]}</span>}
          </button>
        ))}
      </nav>
      {tab === "dashboard" && <Dashboard s={s} go={go} backtest={bt} />}
      {tab === "backtest" && <Backtest bt={bt} />}
      {tab === "paper" && <PaperTrading nonce={nonce} />}
      {tab !== "dashboard" && tab !== "backtest" && tab !== "paper" && (
        <Leaderboard key={tab} tab={tab} facets={facets} watch={watch} onWatch={loadWatch} extraNote={cur.note}
          universeToggle={cur.universe !== false} nonce={nonce} />
      )}
      {settings && <Settings onClose={() => setSettings(false)} onSaved={() => { loadSummary(); setNonce((n) => n + 1); }} />}
    </div>
  );
}
