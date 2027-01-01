"use client";

// World Market Info (28 Nov 2026): a BTC research and knowledge platform under Delta Exchange Live Trading. It holds a
// curated, cited knowledge base (claims typed by evidence class, articles, techniques, strategy research cards, case
// studies, events), videos and web sources with exact locations, Delta India market data with its quality, and
// reproducible descriptive analyses. Backend: /api/wmi (app/services/world_market). RESEARCH ONLY: nothing on this
// page places, changes or cancels an order, and live activation is outside this module's authority. Writes (imports,
// jobs, the collection switch, AI-worded answers) need the module's write key, kept only in this tab's memory (or this
// browser session if asked). Styles are global but scoped under .wmi; colours come from the globals.css tokens.
import { useCallback, useEffect, useMemo, useState } from "react";
import PageHeader from "../../components/PageHeader";
import { type Any, assetPath, wmiGet, ist, ago, num, CATEGORY_LABEL, CLASS_LABEL, CARD_STATE_LABEL,
  TRANSCRIPT_LABEL } from "./wmi";
import { useLoad, Status, Badge, ClassBadge, Card, Tile, Drawer, Evidence, SourceRef, List, Chips, KV } from "./WmiParts";
import { YoutubeTab, WebTab, DataTab, EventsTab, CasesTab, CardsTab } from "./WmiResearch";
import { AskTab, CoverageTab, JobsTab } from "./WmiTools";
import { LabTab } from "./WmiLab";

type Tab = "overview" | "kb" | "behavior" | "techniques" | "youtube" | "web" | "data" | "events" | "cases" | "cards"
  | "ask" | "coverage" | "jobs" | "lab";
const TABS: [Tab, string][] = [
  ["overview", "Overview"], ["kb", "BTC Knowledge Base"], ["behavior", "Market Behaviour"], ["techniques", "Trading Techniques"],
  ["youtube", "YouTube Research"], ["web", "Web Research"], ["data", "Derivatives & On-chain Data"],
  ["events", "Global Markets & Events"], ["cases", "Historical Case Studies"], ["cards", "Strategy Research Cards"],
  ["ask", "Ask BTC Research"], ["coverage", "Sources, Coverage & Data Quality"], ["jobs", "Jobs & Settings"],
  ["lab", "BTC Strategy Lab & Paper Trading"],
];

const KEY_STORE = "wmi.writeKey";

function readKey(): string {
  try {
    return window.sessionStorage.getItem(KEY_STORE) || "";
  } catch {
    return "";
  }
}

/** The module's write key: in this tab's memory, or for this browser session if asked. */
export function useWriteKey(): [string, (k: string, remember: boolean) => void] {
  const [key, setKeyState] = useState<string>("");
  useEffect(() => setKeyState(readKey()), []);         // after mount: the server render never sees the key
  const setKey = useCallback((k: string, remember: boolean) => {
    setKeyState(k);
    try {
      if (remember && k) window.sessionStorage.setItem(KEY_STORE, k);
      else window.sessionStorage.removeItem(KEY_STORE);
    } catch {
      /* storage blocked: the key stays in this tab's memory only */
    }
  }, []);
  return [key, setKey];
}

export default function WorldMarketInfo() {
  const [tab, setTab] = useState<Tab>("overview");
  const [key, setKey] = useWriteKey();
  const [nonce, setNonce] = useState(0);
  return (
    <div className="wmi">
      <PageHeader crumb="Delta Exchange Live Trading › World Market Info" title="World Market Info"
        subtitle={<>BTC research and knowledge: cited claims, videos, web sources, Delta India market data and
          descriptive analyses, and a BTC strategy lab that paper trades forward on live data. Nothing here places, changes
          or cancels a real order.</>}
        onRefresh={() => setNonce((n) => n + 1)} />
      <nav className="wmi-tabs" aria-label="World Market Info sections">
        {TABS.map(([k, label]) => (
          <button key={k} className={`wmi-tab${tab === k ? " on" : ""}`} onClick={() => setTab(k)}>{label}</button>
        ))}
      </nav>
      <div key={`${tab}-${nonce}`} className="wmi-stack">
        {tab === "overview" && <Overview go={setTab} />}
        {tab === "kb" && <KnowledgeBase />}
        {tab === "behavior" && <Behavior />}
        {tab === "techniques" && <Techniques />}
        {tab === "youtube" && <YoutubeTab />}
        {tab === "web" && <WebTab />}
        {tab === "data" && <DataTab />}
        {tab === "events" && <EventsTab />}
        {tab === "cases" && <CasesTab />}
        {tab === "cards" && <CardsTab />}
        {tab === "ask" && <AskTab writeKey={key} />}
        {tab === "coverage" && <CoverageTab />}
        {tab === "jobs" && <JobsTab writeKey={key} setKey={setKey} />}
        {tab === "lab" && <LabTab writeKey={key} setKey={setKey} />}
      </div>
      <p className="wmi-foot wmi-disclaimer">
        The knowledge base is a curated starting point, not an exhaustive account of bitcoin; claims are typed by their
        evidence and none of it predicts prices. Search is lexical (MongoDB text indexes), not semantic. Strategy cards
        are research records, not executable strategies.
      </p>
      <Styles />
    </div>
  );
}

// ================================================================================================== A. Overview
function Overview({ go }: { go: (t: Tab) => void }) {
  const { data, error, loading } = useLoad(() => wmiGet(assetPath("/overview")));
  const d = data || {};
  const c = d.counts || {};
  const m = d.market;
  const w = d.worker || {};
  return (
    <Status loading={loading} error={error}>
      <div className="wmi-tiles">
        <Tile k="Claims" v={num(c.claims, 0)} s={`${num((d.claims_by_class || {}).documented_fact, 0)} documented facts`} />
        <Tile k="Knowledge articles" v={num(c.concepts, 0)} s="cited, by taxonomy topic" />
        <Tile k="Web sources" v={num(c.sources, 0)} s="with exact locations" />
        <Tile k="Videos" v={num(c.videos, 0)} s={`${num(c.segments, 0)} cited moments`} />
        <Tile k="Strategy cards" v={num(c.cards, 0)} s="rule-labelled; none evaluated" />
        <Tile k="Case studies" v={num(c.cases, 0)} s={`${num(c.events, 0)} dated events`} />
        <Tile k="Analyses" v={num(c.experiments, 0)} s="descriptive, in-sample" />
        <Tile k="Worker" v={w.alive ? "Running" : "Not seen"} s={w.alive ? `heartbeat ${ago(w.age_s)}` : "no recent heartbeat"} />
      </div>
      <div className="wmi-grid2">
        <Card title="Delta India BTCUSD (latest snapshot)" right={m ? <Badge tone={m.stale ? "warn" : "on"}>{m.stale ? "stale" : "fresh"} · {ago(m.age_s)}</Badge> : null}
          foot={m ? `Source: Delta Exchange India public ticker, observed ${ist(m.observed_at)}. Mark, index and last prices differ by design.` : undefined}>
          {m ? (
            <div className="wmi-tiles wmi-pad">
              <Tile k="Mark" v={num(m.mark, 1)} />
              <Tile k="Index (.DEXBTUSD)" v={num(m.index, 1)} />
              <Tile k="Last" v={num(m.last, 1)} />
              <Tile k="Spread" v={`${num(m.spread_bp, 2)} bp`} s={`bid ${num(m.bid, 1)} · ask ${num(m.ask, 1)}`} />
              <Tile k="Open interest" v={`${num(m.oi_btc, 1)} BTC`} />
              <Tile k="Funding" v={m.funding_rate_pct != null ? `${num(m.funding_rate_pct, 5)}%` : "—"} s="per 8-hour interval" />
            </div>
          ) : <p className="wmi-muted wmi-pad">No snapshot yet: the worker collects one every five minutes once it runs.</p>}
        </Card>
        <Card title="Collection and knowledge base">
          <div className="wmi-pad wmi-stack">
            <div>Collection: <Badge tone={d.collection_on ? "on" : "muted"}>{d.collection_on ? "ON" : "OFF"}</Badge>
              <span className="wmi-muted"> (switch in Jobs &amp; Settings)</span></div>
            <div>Knowledge base imported: {d.seed ? <>{ist(d.seed.imported_at)} <span className="wmi-code">{String(d.seed.digest || "").slice(0, 12)}</span></> : "not yet"}</div>
            <div>Jobs in the last 24 h: <KV data={d.jobs_24h || {}} /></div>
            <div className="wmi-row">
              <button className="wmi-btn" onClick={() => go("ask")}>Ask BTC Research</button>
              <button className="wmi-btn" onClick={() => go("kb")}>Open the knowledge base</button>
              <button className="wmi-btn" onClick={() => go("cards")}>Strategy cards</button>
            </div>
          </div>
        </Card>
      </div>
      <div className="wmi-grid2">
        <Card title="Claims by evidence class">
          <div className="wmi-pad"><Bars rows={Object.entries(d.claims_by_class || {}).map(([k, v]) => [CLASS_LABEL[k] ?? k, Number(v)])} /></div>
        </Card>
        <Card title="Strategy cards by lifecycle" foot="No card has been evaluated: no experiment has been run for any of them.">
          <div className="wmi-pad"><Bars rows={Object.entries(d.cards_by_lifecycle || {}).map(([k, v]) => [CARD_STATE_LABEL[k] ?? k, Number(v)])} /></div>
        </Card>
      </div>
      <Card title="Videos by transcript access" foot="Frames were not inspected for any video: chart-only methods are marked incomplete.">
        <div className="wmi-pad"><Bars rows={Object.entries(d.videos_by_transcript || {}).map(([k, v]) => [TRANSCRIPT_LABEL[k] ?? k, Number(v)])} /></div>
      </Card>
      <List items={d.notes} />
    </Status>
  );
}

function Bars({ rows }: { rows: [string, number][] }) {
  const max = Math.max(1, ...rows.map((r) => r[1]));
  if (!rows.length) return <p className="wmi-muted">none</p>;
  return (
    <div className="wmi-bars">
      {rows.sort((a, b) => b[1] - a[1]).map(([k, v]) => (
        <div key={k} className="wmi-bar-row">
          <span className="wmi-bar-k">{k}</span>
          <span className="wmi-bar-track"><i style={{ width: `${(v / max) * 100}%` }} /></span>
          <span className="wmi-bar-v">{v}</span>
        </div>
      ))}
    </div>
  );
}

// ============================================================================================ B. Knowledge base
function KnowledgeBase() {
  const tax = useLoad(() => wmiGet(assetPath("/taxonomy")));
  const arts = useLoad(() => wmiGet(assetPath("/concepts?limit=500")));
  const [cat, setCat] = useState<string>("all");
  const [open, setOpen] = useState<string | null>(null);
  const items: Any[] = useMemo(() => ((arts.data?.items || []) as Any[]).filter((a) => cat === "all" || a.category === cat), [arts.data, cat]);
  return (
    <>
      <Search />
      <Card title="Coverage of the taxonomy" right={tax.data ? `${tax.data.topics_covered} of ${tax.data.topics_total} topics covered` : null}
        foot={tax.data?.note}>
        <Status loading={tax.loading} error={tax.error}>
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">Category</th><th>Articles</th><th>Claims</th><th>Sources</th><th className="l">Topics (covered / gap)</th></tr></thead>
              <tbody>
                {(tax.data?.categories || []).map((c: Any) => (
                  <tr key={c.category}>
                    <td className="l"><button className="wmi-link" onClick={() => setCat(c.category)}>{c.label}</button></td>
                    <td>{c.articles}</td><td>{c.claims}</td><td>{c.sources}</td>
                    <td className="l wmi-wrap">
                      {(c.topics || []).map((t: Any) => (
                        <Badge key={t.key} tone={t.covered ? "soft" : "loss"} title={t.covered ? `covered by ${t.articles.map((a: Any) => a.title).join("; ")}` : "a gap: no article covers it yet"}>
                          {t.label}{t.covered ? "" : " (gap)"}
                        </Badge>
                      ))}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Status>
      </Card>
      {open && <Article id={open} onClose={() => setOpen(null)} />}
      <Card title="Knowledge articles" right={
        <select className="wmi-select" value={cat} onChange={(e) => setCat(e.target.value)} aria-label="category">
          <option value="all">All categories</option>
          {Object.entries(CATEGORY_LABEL).map(([k, v]) => <option key={k} value={k}>{v}</option>)}
        </select>}>
        <Status loading={arts.loading} error={arts.error} empty={!items.length && "No article in this category."}>
          <div className="wmi-cards">
            {items.map((a) => (
              <button key={a._id} className="wmi-item" onClick={() => setOpen(a._id)}>
                <span className="wmi-item-k">{CATEGORY_LABEL[a.category] ?? a.category}</span>
                <b>{a.title}</b>
                <span className="wmi-s">{a.summary}</span>
                {a.gaps?.length ? <span className="wmi-s wmi-warn-t">{a.gaps.length} gap{a.gaps.length > 1 ? "s" : ""} noted</span> : null}
              </button>
            ))}
          </div>
        </Status>
      </Card>
    </>
  );
}

function Article({ id, onClose }: { id: string; onClose: () => void }) {
  const { data, error, loading } = useLoad(() => wmiGet(assetPath(`/concepts/${encodeURIComponent(id)}`)), [id]);
  const a = data || {};
  return (
    <Drawer title={a.title || id} onClose={onClose}>
      <Status loading={loading} error={error}>
        <p className="wmi-lead">{a.summary}</p>
        {String(a.body || "").split(/\n\n+/).map((p, i) => <p key={i} className="wmi-p">{p}</p>)}
        {a.gaps?.length ? <><h4>Gaps (what the base does not cover)</h4><List items={a.gaps} /></> : null}
        <h4>Claims it rests on</h4>
        {(a.claims || []).map((c: Any) => (
          <div key={c._id} className="wmi-claim">
            <div><ClassBadge cls={c.class} /> <Badge tone="muted">{c.strength} evidence</Badge> <span className="wmi-code">{c._id}</span></div>
            <p className="wmi-p">{c.text}</p>
            <Evidence ev={c.evidence || []} sources={a.sources || []} />
          </div>
        ))}
        <h4>Sources</h4>
        <ul className="wmi-list">{(a.sources || []).map((s: Any) => <li key={s._id}><SourceRef s={s} /></li>)}</ul>
        <p className="wmi-muted">Reviewed {a.review?.verified_at || "—"} · version {a.version ?? 1}</p>
      </Status>
    </Drawer>
  );
}

function Search() {
  const [q, setQ] = useState("");
  const [res, setRes] = useState<Any | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const run = async () => {
    if (!q.trim()) return;
    setBusy(true);
    setErr(null);
    try {
      setRes(await wmiGet(assetPath(`/search?q=${encodeURIComponent(q.trim())}`)));
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  };
  return (
    <Card title="Search everything stored" right={<span className="wmi-muted">lexical search (words and their stems), not semantic</span>}>
      <div className="wmi-pad wmi-stack">
        <form className="wmi-row" onSubmit={(e) => { e.preventDefault(); run(); }}>
          <input className="wmi-input" value={q} onChange={(e) => setQ(e.target.value)} placeholder="e.g. funding snapshot, liquidation, VWAP, halving" maxLength={300} />
          <button className="wmi-btn on" type="submit" disabled={busy}>{busy ? "Searching…" : "Search"}</button>
        </form>
        {err && <div className="wmi-err">{err}</div>}
        {res && (
          <>
            <div className="wmi-muted">{res.results.length} results · {res.mode} · <KV data={res.counts} /></div>
            <ul className="wmi-results">
              {res.results.map((r: Any) => (
                <li key={`${r.type}:${r.id}`}>
                  <Badge>{r.type}</Badge> {r.class && <ClassBadge cls={r.class} />} <b>{r.title}</b>
                  {r.type === "segments" && r.start_s != null && <span className="wmi-loc"> @ {Math.floor(r.start_s / 60)}:{String(r.start_s % 60).padStart(2, "0")}</span>}
                  <div className="wmi-s">{r.snippet}</div>
                  {r.sources?.length ? <div className="wmi-s">sources: {r.sources.join(", ")}</div> : null}
                </li>
              ))}
            </ul>
          </>
        )}
      </div>
    </Card>
  );
}

// ============================================================================================ C. Market behaviour
function Behavior() {
  const { data, error, loading } = useLoad(() => wmiGet(assetPath("/experiments?limit=50")));
  const [open, setOpen] = useState<string | null>(null);
  const items: Any[] = data?.items || [];
  return (
    <>
      <Card title="Descriptive analyses of Delta India's own data"
        foot="Every analysis is reproducible from the stored bars (its dataset version is recorded), in-sample and descriptive: none is an out-of-sample test or a trading signal. Analyses start when the venue's book became liquid (23 Mar 2024).">
        <Status loading={loading} error={error} empty={!items.length && "No analysis has been computed yet: the worker runs them daily once Delta's hourly bars are collected."}>
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">Analysis</th><th className="l">Result</th><th>Sample</th><th className="l">Period</th><th className="l">Computed</th></tr></thead>
              <tbody>
                {items.map((e) => (
                  <tr key={e._id}>
                    <td className="l"><button className="wmi-link" onClick={() => setOpen(e._id)}>{e.title}</button></td>
                    <td className="l wmi-note">{e.summary}</td>
                    <td>{num(e.n, 0)}</td>
                    <td className="l">{ist(e.start, false)} – {ist(e.end, false)}</td>
                    <td className="l">{ist(e.computed_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Status>
      </Card>
      {open && <Experiment id={open} onClose={() => setOpen(null)} />}
    </>
  );
}

function Experiment({ id, onClose }: { id: string; onClose: () => void }) {
  const { data, error, loading } = useLoad(() => wmiGet(assetPath(`/experiments/${encodeURIComponent(id)}`)), [id]);
  const e = data || {};
  return (
    <Drawer title={e.title || id} onClose={onClose}>
      <Status loading={loading} error={error}>
        <p><b>Question.</b> {e.hypothesis}</p>
        <p><Badge tone="warn">{e.oos_status}</Badge></p>
        <h4>Definitions</h4><KV data={e.definitions} />
        <h4>Results</h4><KV data={e.results} />
        <h4>Uncertainty</h4><p className="wmi-p">{e.uncertainty}</p>
        <h4>Data</h4><KV data={e.dataset} />
        <p className="wmi-p"><b>Missing data:</b> {e.missing_data}</p>
        <p className="wmi-p"><b>Method:</b> {e.method} <KV data={e.params} /></p>
        <h4>Limitations</h4><List items={e.limitations} />
        <p className="wmi-muted">Code {e.code_version} · computed {ist(e.computed_at)} · sample {num(e.n, 0)}</p>
      </Status>
    </Drawer>
  );
}

// ============================================================================================ D. Techniques
function Techniques() {
  const { data, error, loading } = useLoad(() => wmiGet(assetPath("/techniques?limit=200")));
  const [open, setOpen] = useState<string | null>(null);
  const items: Any[] = data?.items || [];
  return (
    <>
      {open && <Technique id={open} onClose={() => setOpen(null)} />}
      <Card title="Techniques library" foot="Evidence level is the best evidence the base holds for the family ('backtested' includes negative results), not a verdict on a strategy.">
        <Status loading={loading} error={error} empty={!items.length && "No technique stored."}>
          <div className="wmi-scroll">
            <table className="wmi-table">
              <thead><tr><th className="l">Technique</th><th className="l">Family</th><th className="l">Evidence</th><th className="l">Data here</th><th className="l">Summary</th></tr></thead>
              <tbody>
                {items.map((t) => (
                  <tr key={t._id}>
                    <td className="l"><button className="wmi-link" onClick={() => setOpen(t._id)}>{t.name}</button></td>
                    <td className="l">{t.family}</td>
                    <td className="l"><Badge tone={t.evidence_level === "educational" || t.evidence_level === "anecdotal" ? "muted" : "soft"}>{t.evidence_level}</Badge></td>
                    <td className="l"><Badge tone={t.data_status === "available" ? "on" : t.data_status === "partial" ? "soft" : "loss"}>{t.data_status}</Badge></td>
                    <td className="l wmi-note">{t.summary}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Status>
      </Card>
    </>
  );
}

function Technique({ id, onClose }: { id: string; onClose: () => void }) {
  const { data, error, loading } = useLoad(() => wmiGet(assetPath(`/techniques/${encodeURIComponent(id)}`)), [id]);
  const t = data || {};
  return (
    <Drawer title={t.name || id} onClose={onClose}>
      <Status loading={loading} error={error}>
        <p className="wmi-lead">{t.summary}</p>
        <p className="wmi-p"><b>Mechanism (why it might work).</b> {t.mechanism}</p>
        <div className="wmi-grid2">
          <div><h4>What is observed</h4><List items={t.observations} /></div>
          <div><h4>When it is said to work</h4><List items={t.conditions} /></div>
          <div><h4>Risk controls</h4><List items={t.risk_controls} /></div>
          <div><h4>How it fails</h4><List items={t.failure_conditions} /></div>
          <div><h4>Execution on Delta India</h4><List items={t.execution_requirements} /></div>
          <div><h4>Data it needs (and what this module has)</h4><List items={t.data_needed} /></div>
        </div>
        <p className="wmi-p"><Badge>{t.evidence_level}</Badge> {t.evidence_note}</p>
        <p className="wmi-p"><b>Testability:</b> {t.testability}</p>
        <h4>Claims</h4>
        <ul className="wmi-list">{(t.claims || []).map((c: Any) => <li key={c._id}><ClassBadge cls={c.class} /> {c.text}</li>)}</ul>
        <h4>Strategy cards in this family</h4>
        <Chips items={(t.cards || []).map((c: Any) => `${c.name} (${CARD_STATE_LABEL[c.lifecycle] ?? c.lifecycle})`)} />
        <h4>Sources</h4>
        <ul className="wmi-list">{(t.sources || []).map((s: Any) => <li key={s._id}><SourceRef s={s} /></li>)}</ul>
      </Status>
    </Drawer>
  );
}

// ================================================================================================== styles
export function Styles() {
  return (
    <style jsx global>{`
      .wmi { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
      .wmi .page-header { margin-bottom: 4px; }
      .wmi a { color: var(--brand); }
      .wmi h4 { margin: 10px 0 4px; font-size: 11px; font-weight: 800; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-faint); }
      .wmi-tabs { display: flex; flex-wrap: wrap; gap: 6px; }
      .wmi-tab { font: inherit; font-size: 12.5px; font-weight: 700; padding: 7px 12px; border-radius: 999px; cursor: pointer;
        border: 1px solid var(--panel-border); background: var(--panel); color: var(--text-muted); }
      .wmi-tab:hover { border-color: var(--brand); color: var(--brand); }
      .wmi-tab.on { background: var(--brand-solid); border-color: var(--brand-solid); color: var(--on-brand); }
      .wmi-stack { display: flex; flex-direction: column; gap: 14px; min-width: 0; }
      .wmi-grid2 { display: grid; grid-template-columns: repeat(auto-fit, minmax(320px, 1fr)); gap: 14px; }
      .wmi-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(160px, 1fr)); gap: 12px; }
      .wmi-tile { display: flex; flex-direction: column; gap: 4px; padding: 12px 14px; border-radius: 14px; background: var(--panel);
        border: 1px solid var(--panel-border); min-width: 0; }
      .wmi-k { font-size: 10.5px; font-weight: 800; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-faint); }
      .wmi-v { font-family: var(--font-data); font-size: 20px; font-weight: 700; color: var(--text); font-variant-numeric: tabular-nums;
        overflow-wrap: anywhere; }
      .wmi-s { font-size: 12px; color: var(--text-muted); line-height: 1.45; }
      .wmi-card { background: var(--panel); border: 1px solid var(--panel-border); border-radius: 14px; box-shadow: var(--shadow-sm); min-width: 0; }
      .wmi-card-head { display: flex; justify-content: space-between; align-items: center; gap: 8px 14px; padding: 12px 16px;
        border-bottom: 1px solid var(--panel-border); flex-wrap: wrap; }
      .wmi-card-head b { font-size: 14px; font-weight: 800; color: var(--text); }
      .wmi-card-head > span { font-size: 12.5px; color: var(--text-muted); display: inline-flex; gap: 8px; align-items: center; flex-wrap: wrap; }
      .wmi-pad { padding: 12px 16px; }
      .wmi-foot { margin: 0; padding: 10px 16px 14px; font-size: 12px; line-height: 1.55; color: var(--text-muted); border-top: 1px solid var(--panel-border); }
      .wmi-disclaimer { border-top: 0; padding: 4px 2px; }
      .wmi-muted { font-size: 12.5px; color: var(--text-muted); line-height: 1.5; }
      .wmi-err { padding: 10px 14px; border-radius: 10px; background: var(--loss-dim); color: var(--loss); font-size: 13px; }
      .wmi-lead { font-size: 14px; line-height: 1.6; color: var(--text); margin: 0; font-weight: 600; }
      .wmi-p { font-size: 13px; line-height: 1.65; color: var(--text-secondary); margin: 0; }
      .wmi-list { margin: 0; padding-left: 18px; display: flex; flex-direction: column; gap: 5px; font-size: 13px; line-height: 1.55; color: var(--text-secondary); }
      .wmi-row { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
      .wmi-btn { font: inherit; font-size: 12.5px; font-weight: 700; padding: 6px 12px; border-radius: 8px; cursor: pointer;
        border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); }
      .wmi-btn:hover { border-color: var(--brand); color: var(--brand); }
      .wmi-btn.on { background: var(--brand-solid); border-color: var(--brand-solid); color: var(--on-brand); }
      .wmi-btn.danger { border-color: var(--loss); color: var(--loss); }
      .wmi-btn:disabled { opacity: 0.55; cursor: default; }
      .wmi-link { font: inherit; font-weight: 700; color: var(--brand); background: none; border: 0; padding: 0; cursor: pointer; text-align: left; }
      .wmi-link:hover { text-decoration: underline; }
      .wmi-input, .wmi-select, .wmi-textarea { font: inherit; font-size: 13px; padding: 7px 10px; border-radius: 8px; border: 1px solid var(--panel-border);
        background: var(--panel); color: var(--text); min-width: 0; }
      .wmi-input { flex: 1 1 260px; }
      .wmi-textarea { width: 100%; min-height: 120px; font-family: var(--font-data); font-size: 12px; }
      .wmi-badge { display: inline-block; font-size: 11px; font-weight: 800; padding: 1px 8px; border-radius: 999px; white-space: nowrap;
        background: var(--canvas-soft); color: var(--text-muted); border: 1px solid var(--panel-border); margin: 1px 3px 1px 0; }
      .wmi-badge.on { background: var(--brand-solid); color: var(--on-brand); border-color: var(--brand-solid); }
      .wmi-badge.soft { background: var(--brand-dim); color: var(--brand); border-color: var(--brand-border); }
      .wmi-badge.warn { background: var(--warn-dim); color: var(--warn); border-color: var(--warn-border); }
      .wmi-badge.loss { background: var(--loss-dim); color: var(--loss); border-color: var(--loss); }
      .wmi-badge.muted { background: transparent; color: var(--text-faint); }
      .wmi-warn-t { color: var(--warn); }
      .wmi-code { font-family: var(--font-data); font-size: 11.5px; color: var(--text-muted); overflow-wrap: anywhere; }
      .wmi-loc { font-family: var(--font-data); font-size: 11.5px; color: var(--text-muted); }
      .wmi-src { font-size: 12.5px; }
      .wmi-quote { margin: 4px 0 2px; padding: 6px 10px; border-left: 3px solid var(--brand-border); background: var(--canvas-soft);
        border-radius: 0 8px 8px 0; font-size: 12.5px; line-height: 1.55; color: var(--text); overflow-wrap: anywhere; }
      .wmi-trans { margin-top: 4px; font-size: 12px; color: var(--text-muted); font-style: italic; }
      .wmi-ev { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 8px; }
      .wmi-ev-head { display: flex; flex-wrap: wrap; gap: 2px 4px; align-items: center; }
      .wmi-claim { padding: 10px 12px; border: 1px solid var(--panel-border); border-radius: 10px; display: flex; flex-direction: column; gap: 6px; }
      .wmi-chips { display: inline-flex; flex-wrap: wrap; gap: 2px; }
      .wmi-scroll { overflow-x: auto; }
      .wmi-table { width: 100%; border-collapse: separate; border-spacing: 0; font-size: 12.5px; font-variant-numeric: tabular-nums; }
      .wmi-table th { font-size: 10.5px; font-weight: 800; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-faint);
        text-align: right; padding: 9px 12px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; background: var(--panel); }
      .wmi-table td { text-align: right; padding: 8px 12px; border-bottom: 1px solid var(--border-soft, var(--panel-border));
        vertical-align: top; color: var(--text); background: var(--panel); }
      .wmi-table tbody tr:last-child td { border-bottom: 0; }
      .wmi-table tbody tr:hover td { background: var(--panel-tint, var(--canvas-soft)); }
      .wmi-table .l { text-align: left; }
      .wmi-wrap { white-space: normal; min-width: 260px; }
      .wmi-note { white-space: normal; min-width: 240px; max-width: 520px; color: var(--text-secondary); line-height: 1.45; }
      .wmi-kv { margin: 0; display: grid; grid-template-columns: minmax(120px, max-content) 1fr; gap: 3px 14px; font-size: 12.5px; }
      .wmi-kv > div { display: contents; }
      .wmi-kv dt { color: var(--text-faint); font-weight: 700; }
      .wmi-kv dd { margin: 0; color: var(--text); min-width: 0; overflow-wrap: anywhere; }
      .wmi-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 10px; padding: 12px 16px; }
      .wmi-item { font: inherit; text-align: left; display: flex; flex-direction: column; gap: 4px; padding: 12px; border-radius: 12px; cursor: pointer;
        border: 1px solid var(--panel-border); background: var(--panel); color: var(--text); min-width: 0; }
      .wmi-item:hover { border-color: var(--brand); }
      .wmi-item b { font-size: 13.5px; }
      .wmi-item-k { font-size: 10.5px; font-weight: 800; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-faint); }
      .wmi-results { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 10px; font-size: 13px; }
      .wmi-drawer { border-color: var(--brand-border); box-shadow: var(--shadow-md); scroll-margin-top: 72px; }
      .wmi-seg { display: inline-flex; gap: 4px; flex-wrap: wrap; }
      .wmi-seg-b { font: inherit; font-size: 12px; font-weight: 700; padding: 4px 10px; border-radius: 8px; cursor: pointer;
        border: 1px solid var(--panel-border); background: var(--panel); color: var(--text-muted); }
      .wmi-seg-b.on { background: var(--brand-solid); border-color: var(--brand-solid); color: var(--on-brand); }
      .wmi-bars { display: flex; flex-direction: column; gap: 6px; }
      .wmi-bar-row { display: grid; grid-template-columns: minmax(110px, 180px) 1fr 44px; gap: 10px; align-items: center; font-size: 12.5px; }
      .wmi-bar-k { color: var(--text-secondary); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
      .wmi-bar-track { height: 10px; border-radius: 5px; background: var(--canvas-soft); overflow: hidden; }
      .wmi-bar-track i { display: block; height: 100%; background: var(--brand); border-radius: 5px; }
      .wmi-bar-v { font-family: var(--font-data); text-align: right; color: var(--text); }
      .wmi-rule { display: grid; grid-template-columns: minmax(120px, 170px) 1fr; gap: 4px 12px; padding: 8px 0; border-bottom: 1px solid var(--panel-border); font-size: 13px; }
      .wmi-rule:last-child { border-bottom: 0; }
      .wmi-rule-k { font-weight: 800; color: var(--text); }
      .wmi-chart { width: 100%; height: 180px; display: block; }
      .wmi-chart .ln { fill: none; stroke: var(--brand); stroke-width: 1.5; }
      .wmi-chart .ln2 { fill: none; stroke: var(--accent); stroke-width: 1.2; opacity: 0.8; }
      .wmi-chart .ax { stroke: var(--panel-border); stroke-width: 1; }
      .wmi-chart text { font-size: 10px; fill: var(--text-faint); font-family: var(--font-data); }
      @media (max-width: 640px) {
        .wmi-rule { grid-template-columns: 1fr; }
        .wmi-bar-row { grid-template-columns: 100px 1fr 36px; }
        .wmi-kv { grid-template-columns: 1fr; }
      }
    `}</style>
  );
}

