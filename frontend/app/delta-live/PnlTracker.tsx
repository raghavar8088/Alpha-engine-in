"use client";

// Delta Exchange Live Trading -> "P&L & Activity Tracker" (5 Dec 2026, the owner's ask): a STRICTLY READ-ONLY monitor
// of the whole Delta account and every desk on it (Bitcoin, Gold, Premium 7, Premium Gold, Premium Strategies Set 01
// and any desk added later). Ten answers at the top; eleven tabs. Every request it makes is a GET to the tracker's
// routes, whose Delta client has nothing but GET: opening, refreshing or closing this tab can never place, close,
// cancel or change an order, a switch, a lot or a record. The page's caution and its fixes stay where they were.
import { useCallback, useEffect, useMemo, useState } from "react";
import { NavCtx, type Drill, type Filters, type Nav, type TabKey } from "./trackerBits";
import { CurCtx, PRESETS, PollCtx, TRACKER, ago, istDay, makeMoney, presetRange, rangeText, tIST, useNow, usePoll,
  type Cur, type Live, type Overview, type Poll, type Preset } from "./trackerData";
import { OrdersTab, OverviewTab, PositionsTab } from "./trackerLive";
import { AnalyticsTab, TradesTab } from "./trackerHistory";
import { ReconTab, TimelineTab, TraceDrawer } from "./trackerRecon";
import { AlertsTab, HealthTab, LedgerTab, StrategiesTab, StrategyDrawer } from "./trackerMore";

const TABS: { key: TabKey; label: string }[] = [
  { key: "overview", label: "Overview" }, { key: "positions", label: "Live Positions" }, { key: "orders", label: "Live Orders" },
  { key: "trades", label: "Trade History" }, { key: "analytics", label: "P&L Analytics" }, { key: "timeline", label: "Activity Timeline" },
  { key: "recon", label: "App vs Delta" }, { key: "strategies", label: "Strategy Performance" }, { key: "ledger", label: "Wallet Ledger" },
  { key: "health", label: "Connection Health" }, { key: "alerts", label: "Errors & Alerts" },
];
const TAB_KEYS = TABS.map((t) => t.key) as string[];
const LIVE_TABS = new Set<TabKey>(["overview", "positions", "orders", "recon"]);
const DATED_TABS = new Set<TabKey>(["orders", "trades", "analytics", "timeline", "strategies", "ledger", "alerts"]);
const ANS_DOT: Record<string, string> = { ok: "🟢", warn: "🟡", bad: "🔴", unknown: "⚪" };
const ANS_WORD: Record<string, string> = { ok: "fine", warn: "check", bad: "needs attention", unknown: "not known" };
// where each of the ten answers leads
const ANS_TAB: Record<string, Drill> = {
  "Money on Delta": { tab: "overview" }, "Today's P&L": { tab: "trades" }, "Open positions": { tab: "positions" },
  "Active orders": { tab: "orders" }, "All protected?": { tab: "positions" }, "App = Delta?": { tab: "recon" },
  "Strategies executing correctly?": { tab: "health" }, "Unknown or manual trades?": { tab: "recon" },
  "Integration OK?": { tab: "health" }, "Needs attention now?": { tab: "alerts" },
};
const NO_FILTERS: Filters = { product: "", desk: "", strategy: "", kind: "", q: "" };

function setUrl(tab: TabKey) {
  try {
    const u = new URL(window.location.href);
    u.searchParams.set("view", "tracker");
    if (tab === "overview") u.searchParams.delete("tt"); else u.searchParams.set("tt", tab);
    window.history.replaceState(null, "", u.toString());
  } catch { /* no URL */ }
}

export default function PnlTracker() {
  const [tab, setTab] = useState<TabKey>("overview");
  const [cur, setCur] = useState<Cur>("USD");
  const [preset, setPreset] = useState<Preset>("d30");
  const [custom, setCustom] = useState<{ from: string; to: string }>({ from: "", to: "" });
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [gen, setGen] = useState(0);                      // a drill-down remounts the tab with its filters
  const [trace, setTrace] = useState<{ desk: string; id: string } | null>(null);
  const [strat, setStrat] = useState<{ desk: string; acct: string; mkt: string } | null>(null);
  const [paused, setPaused] = useState(false);
  const [bump, setBump] = useState(0);
  const now = useNow(60000);                              // the IST day (a minute's tick: the tab never re-renders each second)
  const today = istDay(now);
  useEffect(() => {
    try {
      const t = new URLSearchParams(window.location.search).get("tt");
      if (t && TAB_KEYS.includes(t)) setTab(t as TabKey);
      const c = window.localStorage.getItem("dtk-cur");
      if (c === "INR" || c === "USD") setCur(c);
    } catch { /* no URL or storage */ }
  }, []);
  const poll = useMemo(() => ({ paused, bump }), [paused, bump]);
  return (
    <PollCtx.Provider value={poll}>
      <Tracker tab={tab} setTab={setTab} cur={cur} setCur={setCur} preset={preset} setPreset={setPreset} custom={custom}
        setCustom={setCustom} filters={filters} setFilters={setFilters} gen={gen} setGen={setGen} trace={trace} setTrace={setTrace}
        strat={strat} setStrat={setStrat} paused={paused} setPaused={setPaused} refresh={() => setBump((b) => b + 1)} today={today} />
    </PollCtx.Provider>
  );
}

type P = {
  tab: TabKey; setTab: (t: TabKey) => void; cur: Cur; setCur: (c: Cur) => void; preset: Preset; setPreset: (p: Preset) => void;
  custom: { from: string; to: string }; setCustom: (c: { from: string; to: string }) => void; filters: Filters;
  setFilters: (f: Filters) => void; gen: number; setGen: (f: (g: number) => number) => void;
  trace: { desk: string; id: string } | null; setTrace: (t: { desk: string; id: string } | null) => void;
  strat: { desk: string; acct: string; mkt: string } | null; setStrat: (s: { desk: string; acct: string; mkt: string } | null) => void;
  paused: boolean; setPaused: (p: boolean) => void; refresh: () => void; today: string;
};

/** When the account was last read, and any stale feed (its own one-second tick). */
function FreshLine({ live, ov }: { live: Poll<Live>; ov: Poll<Overview> }) {
  const now = useNow(1000);
  const o = ov.data;
  return (
    <div className="dtk-fresh">
      {`Account read ${live.at ? ago(live.at, now) : ov.at ? ago(ov.at, now) : "—"}`}
      {o?.copied_to ? ` · Delta's fills copied to ${tIST(o.copied_to)}` : ""}
      {live.data?.fresh ? Object.entries(live.data.fresh).filter(([, f]) => f.stale).map(([k, f]) => ` · ${k} STALE${f.error ? ` (${f.error})` : ""}`).join("") : ""}
      {live.data && !live.data.configured ? " · Delta's keys are not set on the server: nothing can be read." : ""}
    </div>
  );
}

function Tracker({ tab, setTab, cur, setCur, preset, setPreset, custom, setCustom, filters, setFilters, gen, setGen, trace,
  setTrace, strat, setStrat, paused, setPaused, refresh, today }: P) {
  const ov = usePoll<Overview>(`${TRACKER}/overview`, 10000);
  const live = usePoll<Live>(`${TRACKER}/live`, LIVE_TABS.has(tab) ? 2000 : 30000);
  const range = useMemo(() => presetRange(preset, today, custom), [preset, today, custom]);
  const rate = live.data?.account.inr_rate ?? ov.data?.currency.inr_rate ?? null;
  const money = useMemo(() => makeMoney(cur, rate), [cur, rate]);
  const desksMap = live.data?.desks;
  const go = useCallback((t: TabKey) => { setTab(t); setUrl(t); }, [setTab]);
  const nav: Nav = useMemo(() => ({
    drill: (d: Drill) => {
      setFilters({ product: d.product ?? "", desk: d.desk ?? "", strategy: d.strategy ?? "", kind: d.kind ?? "", q: d.q ?? "" });
      if (d.from) { setPreset("custom"); setCustom({ from: d.from, to: d.to ?? d.from }); }
      setGen((g) => g + 1);
      go(d.tab);
      setStrat(null);
      setTrace(null);
      try { window.scrollTo({ top: (document.getElementById("dtk-root")?.offsetTop ?? 0) - 12, behavior: "smooth" }); } catch { /* */ }
    },
    trace: (desk: string, id: string) => setTrace({ desk, id }),
    strategy: (desk: string, acct: string, mkt: string) => setStrat({ desk, acct, mkt }),
    deskTitle: (k) => (k ? desksMap?.[k]?.title ?? k : "—"),
    desks: Object.entries(desksMap ?? {}).map(([k, v]) => [k, v.title] as [string, string]),
  }), [desksMap, go, setFilters, setPreset, setCustom, setGen, setStrat, setTrace]);
  const pick = (t: TabKey) => { setFilters(NO_FILTERS); setGen((g) => g + 1); go(t); };
  const setCurrency = (c: Cur) => {
    setCur(c);
    try { window.localStorage.setItem("dtk-cur", c); } catch { /* */ }
  };
  const notDeployed = ov.missing && live.missing;
  const o = ov.data;
  const answer = (q: string, a: string) => {
    if (q === "Money on Delta" && o?.account.equity !== null && o?.account.equity !== undefined) return money.fmt(live.data?.account.equity ?? o.account.equity, { signed: false });
    if (q === "Today's P&L" && o?.periods.today.net !== null && o?.periods.today.net !== undefined) return money.fmt(o.periods.today.net, { signed: true });
    return a;
  };
  const key = `${tab}:${gen}`;
  return (
    <CurCtx.Provider value={{ cur, rate }}>
      <NavCtx.Provider value={nav}>
        <div className="dtk" id="dtk-root">
          <div className="dtk-readonly" role="note">
            <span aria-hidden="true">🔒</span>{" "}<b>Read only.</b>{" "}This tracker reads Delta and the desks&apos; records; it never places, closes,
            cancels or changes an order, a switch or a record. Each desk&apos;s controls and the caution above are unchanged.
          </div>

          {notDeployed ? (
            <div className="dtk-banner" role="status">
              The tracker&apos;s server part is not on the server yet: this tab fills in once it is deployed. The desks and their
              controls work as before (switch to <i>Main Desk</i>).
            </div>
          ) : null}

          <section className="dtk-top" aria-label="The account at a glance">
            {(o?.answers ?? Object.keys(ANS_TAB).map((q) => ({ q, a: "…", status: "unknown" as const, detail: null, tone: null }))).map((x) => {
              const d = ANS_TAB[x.q];
              const a = answer(x.q, x.a);
              const tone = x.q === "Today's P&L" ? (x.tone === "pos" ? " up" : x.tone === "neg" ? " down" : "") : "";
              return (
                <button key={x.q} type="button" className={`dtk-ans ${x.status}`} onClick={d ? () => nav.drill(x.q === "Today's P&L" ? { tab: "trades", from: today, to: today } : d) : undefined}
                  title={x.detail ?? undefined} aria-label={`${x.q} ${a}: ${ANS_WORD[x.status] ?? x.status}${x.detail ? `. ${x.detail}` : ""}`}>
                  <span className="dtk-ans-q">{x.q}</span>
                  <span className={`dtk-ans-a${tone}`}><span aria-hidden="true">{ANS_DOT[x.status] ?? "⚪"}</span>{" "}{a}</span>
                  {x.detail ? <span className="dtk-ans-d">{x.detail}</span> : null}
                </button>
              );
            })}
          </section>

          <div className="dtk-ctl">
            <span className="dtk-seg" role="radiogroup" aria-label="Currency">
              {(["USD", "INR"] as const).map((c) => (
                <button key={c} type="button" role="radio" aria-checked={cur === c} className={cur === c ? "on" : ""} disabled={c === "INR" && !rate}
                  title={c === "INR" && !rate ? "Delta's USD/INR rate is not known yet" : undefined} onClick={() => setCurrency(c)}>{c}</button>
              ))}
            </span>
            <span className="dtk-rate">{rate ? `1 USD = ₹${rate.toFixed(2)}` : "USD/INR rate not read yet"}
              {rate ? <small>{` (${live.data?.account.inr_rate_src ?? ov.data?.currency.source ?? "Delta's own rate"})`}</small> : null}</span>
            <label className="dtk-sel">
              <span>Dates (IST)</span>
              <select value={preset} onChange={(e) => setPreset(e.target.value as Preset)}>
                {PRESETS.map((p) => <option key={p.key} value={p.key}>{p.label}</option>)}
              </select>
            </label>
            {preset === "custom" ? (
              <span className="dtk-custom">
                <input type="date" aria-label="From (IST)" value={range.from} max={range.to} onChange={(e) => e.target.value && setCustom({ from: e.target.value, to: range.to })} />
                <span aria-hidden="true">–</span>
                <input type="date" aria-label="To (IST)" value={range.to} min={range.from} max={today} onChange={(e) => e.target.value && setCustom({ from: range.from, to: e.target.value })} />
              </span>
            ) : null}
            <span className={`dtk-range${DATED_TABS.has(tab) ? "" : " off"}`} title={DATED_TABS.has(tab) ? undefined : "The dates apply to the history tabs; this tab shows now."}>
              {rangeText(range)}
            </span>
            <span className="dtk-ctl-r">
              <span className={`dtk-auto${paused ? " paused" : ""}`} role="status">
                <i aria-hidden="true" />
                {paused ? "Auto-refresh paused" : `Auto-refresh on · ${LIVE_TABS.has(tab) ? "positions and orders every 2 s" : "every 10–60 s"}`}
              </span>
              <button type="button" className="dtk-btn" onClick={() => setPaused(!paused)} aria-pressed={paused}>{paused ? "Resume" : "Pause"}</button>
              <button type="button" className="dtk-btn" onClick={refresh} title="Read every part of this tab again now (reads only)">Refresh now</button>
            </span>
          </div>
          <FreshLine live={live} ov={ov} />

          <nav className="dtk-tabs" role="tablist" aria-label="Tracker tabs">
            {TABS.map((t) => {
              const n = t.key === "recon" ? o?.activity.mismatches : t.key === "alerts" ? o?.alerts_active?.critical : undefined;
              return (
                <button key={t.key} type="button" role="tab" aria-selected={tab === t.key} className={`dtk-tab${tab === t.key ? " on" : ""}`}
                  onClick={() => pick(t.key)} id={`dtk-tab-${t.key}`} aria-controls="dtk-panel">
                  {t.label}{n ? <span className="dtk-tab-n" aria-label={`${n} needing attention`}>{n}</span> : null}
                </button>
              );
            })}
          </nav>

          <div id="dtk-panel" role="tabpanel" aria-labelledby={`dtk-tab-${tab}`} className="dtk-panel">
            {tab === "overview" ? <OverviewTab key={key} ov={ov} live={live} today={today} />
              : tab === "positions" ? <PositionsTab key={key} live={live} today={today} />
                : tab === "orders" ? <OrdersTab key={key} live={live} range={range} filters={filters} />
                  : tab === "trades" ? <TradesTab key={key} range={range} filters={filters} />
                    : tab === "analytics" ? <AnalyticsTab key={key} range={range} />
                      : tab === "timeline" ? <TimelineTab key={key} range={range} filters={filters} />
                        : tab === "recon" ? <ReconTab key={key} live={live} />
                          : tab === "strategies" ? <StrategiesTab key={key} range={range} filters={filters} />
                            : tab === "ledger" ? <LedgerTab key={key} range={range} filters={filters} />
                              : tab === "health" ? <HealthTab key={key} />
                                : <AlertsTab key={key} range={range} filters={filters} />}
          </div>

          {trace ? <TraceDrawer desk={trace.desk} id={trace.id} onClose={() => setTrace(null)} /> : null}
          {strat ? <StrategyDrawer desk={strat.desk} acct={strat.acct} mkt={strat.mkt} range={range} onClose={() => setStrat(null)} /> : null}
        </div>
        <style jsx global>{STYLES}</style>
      </NavCtx.Provider>
    </CurCtx.Provider>
  );
}

// Every colour is a theme token (light and dark): profit/loss and the compared series from the --chart-* tokens.
const STYLES = `
.dtk { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
.dtk .up { color: var(--gain); } .dtk .down { color: var(--loss); }
.dtk code { font-family: var(--font-mono); font-size: 11.5px; }
.dtk-readonly { font-size: 12.5px; color: var(--text-secondary); padding: 8px 12px; border-radius: 10px; background: var(--panel-tint);
  border: 1px dashed var(--panel-border); }
.dtk-banner { padding: 12px 16px; border-radius: 12px; background: var(--warn-dim); border: 1px solid var(--warn-border); color: var(--text); font-size: 13px; }
.dtk-callout { padding: 10px 14px; border-radius: 12px; background: var(--panel-tint); border: 1px solid var(--panel-border); font-size: 13px;
  color: var(--text-secondary); line-height: 1.55; }

/* the ten answers */
.dtk-top { display: grid; grid-template-columns: repeat(auto-fill, minmax(178px, 1fr)); gap: 8px; }
.dtk-ans { display: flex; flex-direction: column; gap: 3px; text-align: left; padding: 10px 12px; border-radius: 12px; cursor: pointer;
  background: var(--panel); border: 1px solid var(--panel-border); color: var(--text); font: inherit; min-width: 0; border-left-width: 4px; }
.dtk-ans:hover { border-color: var(--panel-border-hover); }
.dtk-ans:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }
.dtk-ans.ok { border-left-color: var(--chart-up); } .dtk-ans.warn { border-left-color: var(--warn); }
.dtk-ans.bad { border-left-color: var(--chart-down); background: var(--loss-dim); } .dtk-ans.unknown { border-left-color: var(--chart-neutral); }
.dtk-ans-q { font-size: 10.5px; font-weight: 800; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-faint); }
.dtk-ans-a { font-family: var(--font-data); font-size: 17px; font-weight: 700; font-variant-numeric: tabular-nums; white-space: nowrap;
  overflow: hidden; text-overflow: ellipsis; }
.dtk-ans-d { font-size: 11.5px; color: var(--text-muted); line-height: 1.35; overflow: hidden; display: -webkit-box; -webkit-line-clamp: 2;
  -webkit-box-orient: vertical; }

/* controls */
.dtk-ctl { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; padding: 8px 12px; border-radius: 12px; background: var(--panel);
  border: 1px solid var(--panel-border); }
.dtk-ctl-r { margin-left: auto; display: inline-flex; align-items: center; gap: 8px; flex-wrap: wrap; }
.dtk-rate { font-size: 12.5px; color: var(--text-secondary); font-family: var(--font-data); }
.dtk-rate small { font-family: var(--font-ui); color: var(--text-muted); }
.dtk-custom { display: inline-flex; align-items: center; gap: 6px; }
.dtk-custom input, .dtk-sel select, .dtk-search { font: inherit; font-size: 12.5px; color: var(--text); background: var(--panel);
  border: 1px solid var(--panel-border); border-radius: 8px; padding: 5px 8px; }
.dtk-range { font-size: 12.5px; font-weight: 700; color: var(--text); } .dtk-range.off { color: var(--text-faint); font-weight: 600; }
.dtk-auto { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: var(--text-muted); }
.dtk-auto i { width: 8px; height: 8px; border-radius: 50%; background: var(--chart-up); animation: dtk-pulse 1.6s ease-in-out infinite; }
.dtk-auto.paused i { background: var(--chart-neutral); animation: none; }
@keyframes dtk-pulse { 0%, 100% { opacity: 1; } 50% { opacity: 0.35; } }
@media (prefers-reduced-motion: reduce) { .dtk-auto i { animation: none; } }
.dtk-fresh { font-size: 11.5px; color: var(--text-muted); margin-top: -6px; padding: 0 4px; }

/* buttons, segments, selects */
.dtk-btn { font: inherit; font-size: 12px; font-weight: 700; color: var(--text); background: var(--panel); border: 1px solid var(--panel-border);
  border-radius: 8px; padding: 5px 10px; cursor: pointer; white-space: nowrap; }
.dtk-btn:hover:not(:disabled) { border-color: var(--brand-border); color: var(--brand); }
.dtk-btn:disabled { opacity: 0.5; cursor: default; }
.dtk-btn:focus-visible, .dtk-link:focus-visible, .dtk-tab:focus-visible, .dtk-seg button:focus-visible, .dtk-chip:focus-visible,
.dtk-th:focus-visible, .dtk-exp-btn:focus-visible, .dtk-hbar.pick:focus-visible, .dtk-tl-row:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }
.dtk-link { font: inherit; font-size: 12px; font-weight: 700; color: var(--brand); background: none; border: 0; padding: 0; cursor: pointer; text-align: left; }
.dtk-link:hover { text-decoration: underline; }
.dtk-seg { display: inline-flex; border: 1px solid var(--panel-border); border-radius: 9px; overflow: hidden; flex-wrap: wrap; }
.dtk-seg button { font: inherit; font-size: 12px; font-weight: 700; padding: 5px 10px; border: 0; background: var(--panel); color: var(--text-muted); cursor: pointer; }
.dtk-seg button + button { border-left: 1px solid var(--panel-border); }
.dtk-seg button.on { background: var(--brand-dim); color: var(--brand); }
.dtk-seg button:disabled { opacity: 0.45; cursor: default; }
.dtk-seg.sm button { font-size: 11px; padding: 3px 8px; }
.dtk-sel { display: inline-flex; align-items: center; gap: 6px; font-size: 11.5px; font-weight: 700; color: var(--text-muted); }
.dtk-check { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; color: var(--text-secondary); }

/* tabs */
.dtk-tabs { display: flex; gap: 2px; overflow-x: auto; border-bottom: 1px solid var(--panel-border); scrollbar-width: thin; }
.dtk-tab { font: inherit; font-size: 13px; font-weight: 700; color: var(--text-muted); background: none; border: 0; border-bottom: 2px solid transparent;
  padding: 8px 12px; cursor: pointer; white-space: nowrap; display: inline-flex; align-items: center; gap: 6px; }
.dtk-tab:hover { color: var(--text); }
.dtk-tab.on { color: var(--brand); border-bottom-color: var(--brand); }
.dtk-tab-n { font-size: 10.5px; font-weight: 800; color: var(--on-brand); background: var(--chart-down); border-radius: 9px; padding: 1px 6px; }
.dtk-panel { display: flex; flex-direction: column; gap: 14px; min-width: 0; }

/* sections */
.dtk-sec { background: var(--panel); border: 1px solid var(--panel-border); border-radius: 14px; padding: 12px 14px; min-width: 0;
  display: flex; flex-direction: column; gap: 8px; }
.dtk-sec-h { display: flex; align-items: baseline; justify-content: space-between; gap: 10px; flex-wrap: wrap; }
.dtk-sec-h h3 { margin: 0; font-size: 14px; font-weight: 800; color: var(--text); }
.dtk-sec-meta { display: inline-flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.dtk-upd { font-size: 11px; color: var(--text-faint); } .dtk-upd.stale { color: var(--warn); font-weight: 700; }
.dtk-sec-sub { font-size: 12px; color: var(--text-muted); line-height: 1.5; }
.dtk-err { font-size: 12.5px; color: var(--loss); background: var(--loss-dim); border-radius: 8px; padding: 6px 10px; }
.dtk-dim { opacity: 0.6; transition: opacity 0.2s; }
.dtk-skel { display: flex; flex-direction: column; gap: 8px; padding: 6px 0; }
.dtk-skel i { display: block; height: 14px; border-radius: 6px; background: var(--skeleton); }
.dtk-skel i:nth-child(2) { width: 80%; } .dtk-skel i:nth-child(3) { width: 60%; }
.dtk-empty, .dtk-chart-empty { font-size: 12.5px; color: var(--text-muted); padding: 14px; text-align: center; }
.dtk-note { margin: 0; font-size: 12px; color: var(--text-muted); line-height: 1.5; }
.dtk-muted { color: var(--text-muted); }
.dtk-grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(440px, 1fr)); gap: 14px; }
.dtk-grid2 > #dtk-ov-30 { grid-column: 1 / -1; }
.dtk-two { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 12px; }
.dtk-mini-t { font-size: 11.5px; font-weight: 800; color: var(--text-secondary); margin: 6px 0 2px; }
.dtk-mini-t span { font-weight: 600; color: var(--text-faint); }
.dtk-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); }

/* stats */
.dtk-stats { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 8px; }
.dtk-stats.tight { grid-template-columns: repeat(auto-fill, minmax(132px, 1fr)); }
.dtk-metrics { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 6px; }
.dtk-stat { display: flex; flex-direction: column; gap: 2px; padding: 8px 10px; border-radius: 10px; background: var(--panel-tint);
  border: 1px solid var(--border-soft); min-width: 0; }
.dtk-stat-k { font-size: 10.5px; font-weight: 800; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-faint);
  display: inline-flex; align-items: center; gap: 4px; }
.dtk-stat-v { font-family: var(--font-data); font-size: 16px; font-weight: 700; color: var(--text); font-variant-numeric: tabular-nums;
  display: inline-flex; align-items: center; gap: 6px; flex-wrap: wrap; }
.dtk-stat.big .dtk-stat-v { font-size: 21px; }
.dtk-stat-s { font-size: 11.5px; color: var(--text-muted); }
.dtk-m { font-family: var(--font-data); font-variant-numeric: tabular-nums; white-space: nowrap; }
.dtk-na-t { color: var(--text-faint); font-size: 13px; }

/* info, lights, badges, pills */
.dtk-info { position: relative; display: inline-flex; }
.dtk-info button { width: 15px; height: 15px; border-radius: 50%; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text-muted);
  font: 700 9.5px/1 var(--font-ui); font-style: italic; cursor: help; padding: 0; text-transform: none; }
.dtk-info button:focus-visible { outline: 2px solid var(--brand); outline-offset: 1px; }
.dtk-info-pop { position: absolute; z-index: 40; top: 20px; left: -8px; width: 260px; padding: 8px 10px; border-radius: 8px;
  background: var(--tooltip); color: var(--tooltip-text); font-size: 12px; font-weight: 500; letter-spacing: 0; text-transform: none;
  line-height: 1.45; box-shadow: var(--shadow-md); }
.dtk-light { display: inline-flex; align-items: center; gap: 4px; font-size: 12px; font-weight: 700; white-space: nowrap; }
.dtk-light.ok { color: var(--gain); } .dtk-light.warn, .dtk-light.att { color: var(--warn); } .dtk-light.bad { color: var(--loss); }
.dtk-light.unk { color: var(--text-muted); } .dtk-light.info { color: var(--chart-s1); }
.dtk-badge { display: inline-block; font-size: 11px; font-weight: 700; padding: 1px 7px; border-radius: 8px; border: 1px solid var(--panel-border);
  white-space: nowrap; color: var(--text-secondary); }
.dtk-badge.ok { color: var(--gain); border-color: var(--gain); } .dtk-badge.att, .dtk-badge.warn { color: var(--warn); border-color: var(--warn-border); }
.dtk-badge.info { color: var(--chart-s1); border-color: var(--chart-s1); } .dtk-badge.unk { color: var(--text-muted); }
.dtk-pill { display: inline-block; font-size: 10.5px; font-weight: 800; padding: 1px 7px; border-radius: 9px; background: var(--panel-tint);
  color: var(--text-muted); border: 1px solid var(--panel-border); margin-left: 4px; }
.dtk-pill.live { color: var(--gain); border-color: var(--gain); } .dtk-pill.warn { color: var(--warn); border-color: var(--warn-border); }
.dtk-pill.bad { color: var(--loss); border-color: var(--loss); } .dtk-pill.info { color: var(--chart-s1); border-color: var(--chart-s1); }
.dtk-meter { display: inline-block; width: 70px; height: 6px; border-radius: 3px; background: var(--chart-grid); overflow: hidden; }
.dtk-meter i { display: block; height: 100%; background: var(--chart-up); }
.dtk-meter.warn i { background: var(--warn); } .dtk-meter.bad i { background: var(--chart-down); }

/* overview */
.dtk-health-sum { display: flex; flex-direction: column; gap: 6px; }
.dtk-health-big .dtk-light { font-size: 16px; }
.dtk-health-cols { display: flex; gap: 16px; flex-wrap: wrap; font-size: 12.5px; color: var(--text-secondary); }
.dtk-reasons { margin: 0; padding-left: 18px; font-size: 12.5px; color: var(--text-secondary); line-height: 1.5; }
.dtk-desks { display: flex; flex-direction: column; gap: 4px; margin-top: 6px; }
.dtk-desk { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 12.5px; }
.dtk-desk small { color: var(--text-muted); }

/* tables */
.dtk-tbl { display: flex; flex-direction: column; gap: 6px; min-width: 0; }
.dtk-tbl-full { position: fixed; inset: 0; z-index: 60; background: var(--canvas); padding: 14px; }
.dtk-tbl-full .dtk-tbl-scroll { flex: 1; max-height: none; }
.dtk-tbl-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
.dtk-search { min-width: 180px; } .dtk-search.sm { min-width: 0; width: 100px; }
.dtk-tbl-n { font-size: 11.5px; color: var(--text-muted); }
.dtk-tbl-acts { margin-left: auto; display: inline-flex; gap: 6px; }
.dtk-tbl-note { font-size: 11.5px; color: var(--text-muted); }
.dtk-tbl-scroll { overflow: auto; border: 1px solid var(--border-soft); border-radius: 10px; }
.dtk-tbl table { border-collapse: separate; border-spacing: 0; table-layout: fixed; font-size: 12.5px; }
.dtk-tbl th { position: sticky; top: 0; z-index: 2; background: var(--panel-tint); border-bottom: 1px solid var(--panel-border);
  padding: 0; font-size: 11px; font-weight: 800; color: var(--text-secondary); text-align: right; }
.dtk-tbl th.l { text-align: left; } .dtk-tbl th.c { text-align: center; }
.dtk-th { display: block; width: 100%; font: inherit; color: inherit; text-align: inherit; background: none; border: 0; padding: 7px 12px 7px 8px;
  cursor: pointer; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
span.dtk-th { cursor: default; }
.dtk-rsz { position: absolute; top: 0; right: 0; width: 6px; height: 100%; cursor: col-resize; }
.dtk-rsz:hover { background: var(--brand-dim); }
.dtk-tbl td { padding: 6px 8px; border-bottom: 1px solid var(--border-soft); text-align: right; white-space: nowrap; overflow: hidden;
  text-overflow: ellipsis; font-variant-numeric: tabular-nums; color: var(--text); }
.dtk-tbl td.l { text-align: left; } .dtk-tbl td.c { text-align: center; }
.dtk-tbl tbody tr:hover td { background: var(--panel-tint); }
.dtk-tbl tr.dtk-click td { cursor: pointer; }
.dtk-tbl tr.warn td:first-child, .dtk-mini tr.warn td:first-child { box-shadow: inset 3px 0 0 var(--warn); }
.dtk-tbl tr.bad td:first-child, .dtk-mini tr.bad td:first-child { box-shadow: inset 3px 0 0 var(--chart-down); }
.dtk-tbl tr.ext td:first-child, .dtk-mini tr.ext td:first-child { box-shadow: inset 3px 0 0 var(--chart-s2); }
.dtk-exp-btn { font: inherit; font-size: 12px; background: none; border: 0; color: var(--text-muted); cursor: pointer; padding: 0 4px; }
.dtk-exp-row td { white-space: normal; text-align: left; background: var(--panel-tint); }
.dtk-exp { padding: 4px 2px 8px; display: flex; flex-direction: column; gap: 6px; }
.dtk-more { display: flex; align-items: center; gap: 8px; font-size: 12px; color: var(--text-muted); }
.dtk-kv { display: grid; grid-template-columns: max-content 1fr; gap: 3px 12px; margin: 0; font-size: 12.5px; }
.dtk-kv dt { color: var(--text-muted); font-weight: 700; } .dtk-kv dd { margin: 0; color: var(--text); white-space: normal; word-break: break-word; }
.dtk-mini { border-collapse: collapse; font-size: 12px; width: 100%; }
.dtk-mini th { text-align: right; font-size: 10.5px; font-weight: 800; color: var(--text-faint); padding: 4px 6px; border-bottom: 1px solid var(--panel-border);
  position: static; background: none; }
.dtk-mini td { text-align: right; padding: 4px 6px; border-bottom: 1px solid var(--border-soft); white-space: nowrap; font-variant-numeric: tabular-nums; }
.dtk-mini .l { text-align: left; }
.dtk-pd { display: flex; flex-direction: column; gap: 6px; } .dtk-pd-h { font-size: 12px; font-weight: 700; color: var(--text-secondary); }
.dtk-acts { display: flex; gap: 8px; flex-wrap: wrap; }
.dtk-scroll-x { overflow-x: auto; }
.dtk-filters { display: flex; flex-direction: column; gap: 8px; }
.dtk-chips { display: flex; flex-wrap: wrap; gap: 6px; align-items: center; }
.dtk-chip { font: inherit; font-size: 11.5px; font-weight: 700; padding: 3px 9px; border-radius: 12px; border: 1px solid var(--panel-border);
  background: var(--panel); color: var(--text-secondary); cursor: pointer; }
.dtk-chip.on { background: var(--brand-dim); color: var(--brand); border-color: var(--brand-border); }
.dtk-chip small { color: var(--text-faint); font-weight: 600; }

/* charts */
.dtk-charts { display: grid; grid-template-columns: repeat(auto-fit, minmax(420px, 1fr)); gap: 14px; }
.dtk-chart { margin: 0; background: var(--panel); border: 1px solid var(--panel-border); border-radius: 14px; padding: 12px 14px; min-width: 0;
  display: flex; flex-direction: column; gap: 6px; }
.dtk-chart.wide { grid-column: 1 / -1; }
.dtk-chart-h { display: flex; justify-content: space-between; align-items: baseline; gap: 8px; }
.dtk-chart-t { font-size: 13px; font-weight: 800; color: var(--text); }
.dtk-chart-sub, .dtk-chart-foot { font-size: 11.5px; color: var(--text-muted); line-height: 1.45; }
.dtk-legend { display: flex; gap: 14px; flex-wrap: wrap; }
.dtk-key { display: inline-flex; align-items: center; gap: 6px; font-size: 11.5px; color: var(--text-secondary); }
.dtk-key i { width: 10px; height: 10px; border-radius: 3px; display: inline-block; } .dtk-key i.ln { height: 2px; width: 14px; border-radius: 1px; }
.dtk-chart-table { max-height: 260px; overflow: auto; }
.dtk-chart-table table { border-collapse: collapse; width: 100%; font-size: 12px; }
.dtk-chart-table th, .dtk-chart-table td { padding: 3px 6px; border-bottom: 1px solid var(--border-soft); text-align: right; font-variant-numeric: tabular-nums; }
.dtk-chart-table th:first-child, .dtk-chart-table td:first-child { text-align: left; }
.dtk-plot { position: relative; width: 100%; min-width: 0; }
.dtk-plot svg { display: block; overflow: visible; }
.dtk-plot svg:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }
.dtk-grid { stroke: var(--chart-grid); stroke-width: 1; shape-rendering: crispEdges; }
.dtk-ax0 { stroke: var(--chart-axis); stroke-width: 1; shape-rendering: crispEdges; }
.dtk-cross { stroke: var(--chart-axis); stroke-width: 1; stroke-dasharray: 3 3; }
.dtk-tick { fill: var(--text-faint); font-size: 10.5px; font-family: var(--font-data); }
.dtk-na { fill: var(--text-faint); font-size: 9px; }
.dtk-hit { outline: none; } .dtk-hit:focus-visible { stroke: var(--brand); stroke-width: 1.5; }
.dtk-pick { cursor: pointer; }
.dtk-tip { position: absolute; z-index: 30; pointer-events: none; min-width: 140px; max-width: 220px; padding: 7px 9px; border-radius: 8px;
  background: var(--tooltip); color: var(--tooltip-text); font-size: 11.5px; box-shadow: var(--shadow-md); transform: translateY(-100%); }
.dtk-tip-t { color: var(--tooltip-muted); font-size: 10.5px; margin-bottom: 3px; }
.dtk-tip-l { display: flex; align-items: center; gap: 6px; }
.dtk-tip-l i { width: 8px; height: 8px; border-radius: 2px; display: inline-block; }
.dtk-tip-l b { font-family: var(--font-data); font-variant-numeric: tabular-nums; }
.dtk-tip-l span { color: var(--tooltip-muted); }
.dtk-hbars { display: flex; flex-direction: column; gap: 3px; max-height: 420px; overflow: auto; }
.dtk-hbar { display: grid; grid-template-columns: minmax(90px, 34%) 1fr 86px; align-items: center; gap: 8px; font: inherit; text-align: left;
  background: none; border: 0; padding: 3px 2px; border-radius: 6px; color: var(--text); }
.dtk-hbar.pick { cursor: pointer; } .dtk-hbar.pick:hover { background: var(--panel-tint); }
.dtk-hbar-l { display: flex; flex-direction: column; min-width: 0; font-size: 12px; }
.dtk-hbar-l b { white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.dtk-hbar-l small { font-size: 10.5px; color: var(--text-faint); white-space: nowrap; overflow: hidden; text-overflow: ellipsis; }
.dtk-hbar-track { position: relative; height: 12px; }
.dtk-hbar-zero { position: absolute; left: 50%; top: -2px; bottom: -2px; width: 1px; background: var(--chart-axis); }
.dtk-hbar-fill { position: absolute; top: 0; height: 100%; }
.dtk-hbar-v { font-family: var(--font-data); font-size: 12px; text-align: right; font-variant-numeric: tabular-nums; }
.dtk-cal { overflow-x: auto; }

/* app vs delta, timeline, trace */
.dtk-ep { border: 1px solid var(--panel-border); border-radius: 12px; padding: 10px 12px; display: flex; flex-direction: column; gap: 6px; }
.dtk-ep.on { border-left: 4px solid var(--chart-down); }
.dtk-ep-h { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 12px; font-size: 12.5px; color: var(--text-secondary); }
.dtk-ep-h b { font-size: 14px; color: var(--text); }
.dtk-ep-v { margin: 0; font-size: 13px; color: var(--text); line-height: 1.5; }
.dtk-checks, .dtk-checklist { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 5px; font-size: 12.5px; }
.dtk-checklist li { display: grid; grid-template-columns: 190px 170px 1fr; gap: 4px 10px; align-items: baseline; padding: 4px 0;
  border-bottom: 1px solid var(--border-soft); }
.dtk-checklist li small { grid-column: 2 / -1; color: var(--text-muted); }
.dtk-check-v { font-family: var(--font-data); color: var(--text-secondary); }
.dtk-tl { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; }
.dtk-tl-day { font-size: 11px; font-weight: 800; color: var(--text-faint); text-transform: uppercase; letter-spacing: 0.05em; padding: 10px 0 4px; }
.dtk-tl-ev { border-left: 2px solid var(--panel-border); margin-left: 6px; }
.dtk-tl-ev.bad { border-left-color: var(--chart-down); } .dtk-tl-ev.warn { border-left-color: var(--warn); }
.dtk-tl-row { display: grid; grid-template-columns: 64px 20px 150px 1fr 220px; gap: 8px; align-items: baseline; width: 100%; font: inherit;
  text-align: left; background: none; border: 0; padding: 5px 8px; cursor: pointer; color: var(--text); font-size: 12.5px; }
.dtk-tl-row:hover { background: var(--panel-tint); }
.dtk-tl-t { font-family: var(--font-data); color: var(--text-muted); font-size: 12px; }
.dtk-tl-g { font-size: 11px; color: var(--text-faint); font-weight: 700; }
.dtk-tl-title { display: flex; flex-direction: column; min-width: 0; }
.dtk-tl-title small { color: var(--text-muted); font-size: 11.5px; overflow: hidden; text-overflow: ellipsis; }
.dtk-tl-tags { font-size: 11px; color: var(--text-faint); text-align: right; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.dtk-tl-x { padding: 6px 12px 10px 92px; display: flex; flex-direction: column; gap: 6px; align-items: flex-start; }
.dtk-trace { display: flex; flex-direction: column; gap: 10px; }
.dtk-steps { list-style: none; margin: 0; padding: 0 0 0 4px; display: flex; flex-direction: column; }
.dtk-steps li { position: relative; padding: 4px 0 8px 16px; border-left: 2px solid var(--panel-border); font-size: 12.5px;
  display: flex; flex-direction: column; gap: 1px; }
.dtk-steps li::before { content: ""; position: absolute; left: -6px; top: 7px; width: 10px; height: 10px; border-radius: 50%; background: var(--chart-s1);
  border: 2px solid var(--panel); }
.dtk-steps li.warn::before { background: var(--warn); } .dtk-steps li.bad::before { background: var(--chart-down); }
.dtk-steps li.ok::before { background: var(--chart-up); }
.dtk-steps-t { font-family: var(--font-data); font-size: 11px; color: var(--text-faint); }
.dtk-steps li > span { color: var(--text-secondary); }
.dtk-steps details summary, .dtk-raw summary { cursor: pointer; font-size: 11.5px; color: var(--brand); font-weight: 700; }
.dtk-steps pre, .dtk-raw pre { margin: 4px 0 0; padding: 8px; border-radius: 8px; background: var(--panel-tint); font-size: 11px;
  font-family: var(--font-mono); overflow: auto; max-height: 260px; color: var(--text-secondary); }

/* drawers */
.dtk-drawer-bg { position: fixed; inset: 0; z-index: 70; background: var(--scrim); display: flex; justify-content: flex-end; }
.dtk-drawer { width: min(720px, 100vw); height: 100%; background: var(--canvas); border-left: 1px solid var(--panel-border);
  box-shadow: var(--shadow-lg); display: flex; flex-direction: column; }
.dtk-drawer.wide { width: min(1080px, 100vw); }
.dtk-drawer-h { display: flex; align-items: center; justify-content: space-between; gap: 10px; padding: 12px 16px; border-bottom: 1px solid var(--panel-border); }
.dtk-drawer-h h3 { margin: 0; font-size: 15px; font-weight: 800; color: var(--text); }
.dtk-drawer-b { flex: 1; overflow: auto; padding: 14px 16px; display: flex; flex-direction: column; gap: 10px; }

@media (max-width: 720px) {
  .dtk-grid2, .dtk-charts { grid-template-columns: 1fr; }
  .dtk-tl-row { grid-template-columns: 56px 18px 1fr; } .dtk-tl-g, .dtk-tl-tags { display: none; }
  .dtk-tl-x { padding-left: 12px; }
  .dtk-checklist li { grid-template-columns: 1fr; } .dtk-checklist li small { grid-column: 1; }
  .dtk-ctl-r { margin-left: 0; }
}
`;
