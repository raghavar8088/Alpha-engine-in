"use client";

// Strategy Data Export (7 Dec 2026, the owner's spec): the panel any leaderboard's Export button, a row's download button
// and View all details open (lib/strategyExport.ts openExport). One instance for the whole app, mounted in the root
// layout. The server builds the file in its own low-priority process; this panel only asks for it, shows its progress,
// downloads it when it is ready and lists the earlier exports. Nothing here changes a strategy, an account or a trade.
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import {
  EXPORT_EVENT, FORMAT_LABELS, RANGE_LABELS, REPORT_LABELS, cancelExport, deleteExport, downloadExport, exportCapabilities,
  exportHistory, exportJob, fileSize, retryExport, startExport,
  type Capabilities, type ExportContext, type ExportFormat, type ExportJob, type ExportRequest, type RangeKey,
  type ReportKey, type SelectMode,
} from "../../lib/strategyExport";

/** The ids the server accepts (spec.py _SAFE): a board's ids are; anything else is left out and said so. */
const SAFE_ID = /^[A-Za-z0-9_.\-@&|:+#/(),=' ]{1,96}$/;

type Mode = "all" | "filtered" | "ids" | "one" | "active" | "inactive" | "profitable" | "losing";

const MODE_LABELS: [Mode, string, string][] = [
  ["all", "All strategies", "Every strategy this table lists"],
  ["filtered", "Currently filtered", "Only the rows the table's filters let through now"],
  ["ids", "Choose strategies", "Tick the ones you want"],
  ["one", "One strategy", "A single strategy's complete record"],
  ["active", "Active strategies", "In a trade now, or closed one in the last 14 days"],
  ["inactive", "Inactive strategies", "No open trade and none closed in the last 14 days"],
  ["profitable", "Profitable strategies", "Net P&L above zero over the range"],
  ["losing", "Loss-making strategies", "Net P&L below zero over the range"],
];

const sourceWords = (ctx: ExportContext) => {
  const s = ctx.source;
  if (s.kind === "delta") return "Real money · Delta Exchange";
  if (s.kind === "premium") return "Paper trading · Premium Strategies accounts";
  if (s.board === "live-trading") return "Real money · Angel One";
  return `Paper trading · ${s.currency === "USD" ? "dollars" : "rupees"}`;
};

const when = (t: number | null | undefined) => {
  if (!t) return "—";
  return new Date(t * 1000).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short",
    hour: "2-digit", minute: "2-digit", hour12: false });
};

const STATUS_WORDS: Record<ExportJob["status"], string> = {
  queued: "Waiting", running: "Building", done: "Ready", failed: "Failed", cancelled: "Cancelled",
};

/** The panel's host: mounted once (root layout); opens on openExport(). */
export default function ExportHost() {
  const [ctx, setCtx] = useState<ExportContext | null>(null);
  useEffect(() => {
    const on = (e: Event) => setCtx((e as CustomEvent<ExportContext>).detail ?? null);
    window.addEventListener(EXPORT_EVENT, on);
    return () => window.removeEventListener(EXPORT_EVENT, on);
  }, []);
  const close = useCallback(() => setCtx(null), []);
  if (!ctx || typeof document === "undefined") return null;
  return createPortal(<ExportPanel key={`${ctx.module}|${ctx.only?.id ?? ""}`} ctx={ctx} onClose={close} />, document.body);
}

function ExportPanel({ ctx, onClose }: { ctx: ExportContext; onClose: () => void }) {
  const [tab, setTab] = useState<"new" | "history">("new");
  const [caps, setCaps] = useState<Capabilities | null | undefined>(undefined);
  const [report, setReport] = useState<ReportKey>("full");
  const [format, setFormat] = useState<ExportFormat>("xlsx");
  const filteredN = ctx.filtered?.length ?? 0;
  const [mode, setMode] = useState<Mode>(ctx.only ? "one" : ctx.filtered ? "filtered" : "all");
  const [picked, setPicked] = useState<Set<string>>(() => new Set(ctx.filtered ?? []));
  const [one, setOne] = useState<string>(ctx.only?.id ?? ctx.strategies[0]?.id ?? "");
  const [q, setQ] = useState("");
  const [range, setRange] = useState<RangeKey>(ctx.range?.preset ?? "all");
  const [from, setFrom] = useState(ctx.range?.from ?? "");
  const [to, setTo] = useState(ctx.range?.to ?? "");
  const [more, setMore] = useState(false);
  const [flt, setFlt] = useState({ market: "", symbol: "", timeframe: "", account: "", variant: "", side: "" });
  const [job, setJob] = useState<ExportJob | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const fetched = useRef<Set<string>>(new Set());
  const box = useRef<HTMLDivElement>(null);

  useEffect(() => {
    let live = true;
    exportCapabilities().then((c) => {
      if (!live) return;
      setCaps(c);
      if (c && !c.xlsx) setFormat("csv");
    });
    return () => { live = false; };
  }, []);

  // Escape closes this panel only (not the View all details under it); the panel takes the focus
  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") { e.stopImmediatePropagation(); onClose(); } };
    window.addEventListener("keydown", k, true);
    box.current?.focus();
    return () => window.removeEventListener("keydown", k, true);
  }, [onClose]);

  // every strategy the table lists (and the one asked for), the server's id rules applied
  const all = useMemo(() => {
    const seen = new Map<string, { id: string; name?: string; capital?: number | null; market?: string }>();
    for (const s of ctx.strategies) if (s.id && !seen.has(s.id)) seen.set(s.id, s);
    if (ctx.only && !seen.has(ctx.only.id)) seen.set(ctx.only.id, { id: ctx.only.id, name: ctx.only.name });
    return [...seen.values()];
  }, [ctx]);
  const unsafe = all.filter((s) => !SAFE_ID.test(s.id)).length;
  const usable = useMemo(() => all.filter((s) => SAFE_ID.test(s.id)), [all]);
  const nameOf = useCallback((id: string) => all.find((s) => s.id === id)?.name, [all]);
  const shown = useMemo(() => {
    const t = q.trim().toLowerCase();
    const xs = t ? usable.filter((s) => `${s.id} ${s.name ?? ""}`.toLowerCase().includes(t)) : usable;
    return xs.slice(0, 600);
  }, [usable, q]);

  // the "Selected Strategies" report is the full report on ticked strategies
  useEffect(() => {
    if (report === "selected" && !["ids", "filtered", "one"].includes(mode)) setMode("ids");
  }, [report, mode]);

  const ids = useMemo((): { mode: SelectMode; ids: string[] } => {
    const universe = usable.map((s) => s.id);
    switch (mode) {
      case "filtered": return { mode: "ids", ids: (ctx.filtered ?? []).filter((i) => SAFE_ID.test(i)) };
      case "ids": return { mode: "ids", ids: [...picked].filter((i) => SAFE_ID.test(i)) };
      case "one": return { mode: "ids", ids: one ? [one] : [] };
      case "all": return { mode: "all", ids: universe };
      default: return { mode, ids: universe };
    }
  }, [mode, picked, one, usable, ctx.filtered]);

  const problem = (() => {
    if (caps === null) return "The server cannot build exports yet (its export service is not running).";
    if (!ids.ids.length) return mode === "ids" ? "Tick at least one strategy." : "This table lists no strategy to export.";
    if (caps && ids.ids.length > caps.max_strategies) return `At most ${caps.max_strategies} strategies in one export.`;
    if (range === "custom" && (!from || !to)) return "Pick both days of the custom range.";
    if (range === "custom" && from > to) return "The range starts after it ends.";
    return null;
  })();

  // a running job: its progress every 1.2 s; ready: the download starts by itself, once
  useEffect(() => {
    if (!job || !(job.status === "queued" || job.status === "running")) return;
    let live = true;
    const t = setInterval(() => {
      exportJob(job.id).then((j) => { if (live) setJob(j); }).catch(() => { /* the next poll tries again */ });
    }, 1200);
    return () => { live = false; clearInterval(t); };
  }, [job]);
  useEffect(() => {
    if (job?.status === "done" && !fetched.current.has(job.id)) {
      fetched.current.add(job.id);
      downloadExport(job);
    }
  }, [job]);

  const start = async () => {
    if (problem || busy) return;
    setBusy(true);
    setErr(null);
    const labels: ExportRequest["labels"] = {};
    for (const id of ids.ids) {
      const s = all.find((x) => x.id === id);
      if (s && (s.name || s.capital || s.market)) labels[id] = { name: s.name, capital: s.capital ?? null, market: s.market };
    }
    const filters: ExportRequest["filters"] = {};
    for (const [k, v] of Object.entries(flt)) if (v.trim()) (filters as Record<string, string>)[k] = v.trim();
    const req: ExportRequest = {
      source: ctx.source, module: ctx.module, report, format, select: ids,
      range: range === "custom" ? { preset: range, from, to } : { preset: range }, filters, labels,
    };
    try {
      setJob(await startExport(req));
    } catch (e) {
      setErr(e instanceof Error ? e.message : "The export could not start.");
    } finally {
      setBusy(false);
    }
  };

  const running = job && (job.status === "queued" || job.status === "running");
  const pct = Math.max(0, Math.min(100, job?.progress?.pct ?? 0));

  return (
    <div className="sxp-back" onMouseDown={(e) => { if (e.target === e.currentTarget) onClose(); }}>
      <div className="sxp-box" ref={box} tabIndex={-1} role="dialog" aria-modal="true" aria-label="Export strategy data"
        onClick={(e) => e.stopPropagation()}>
        <div className="sxp-head">
          <div>
            <div className="sxp-title">
              <DownloadIcon /> {ctx.only ? `Export ${ctx.only.id}${ctx.only.name ? ` · ${ctx.only.name}` : ""}` : "Export strategy data"}
            </div>
            <div className="sxp-sub">{ctx.module} · {sourceWords(ctx)} · {all.length} {all.length === 1 ? "strategy" : "strategies"} on this table</div>
          </div>
          <button type="button" className="sxp-x" onClick={onClose} aria-label="Close">×</button>
        </div>
        <div className="sxp-tabs" role="tablist">
          <button type="button" role="tab" aria-selected={tab === "new"} className={tab === "new" ? "on" : ""} onClick={() => setTab("new")}>New export</button>
          <button type="button" role="tab" aria-selected={tab === "history"} className={tab === "history" ? "on" : ""} onClick={() => setTab("history")}>Export history</button>
        </div>

        {tab === "history" ? <History module={ctx.module} /> : (
          <div className="sxp-body">
            {caps === null && <div className="sxp-warn">The server does not answer for exports yet: its export service has not been deployed or is restarting.</div>}
            <section className="sxp-sec">
              <h4>What to export</h4>
              <div className="sxp-reports">
                {REPORT_LABELS.map(([k, label, hint]) => (
                  <label key={k} className={`sxp-card${report === k ? " on" : ""}`}>
                    <input type="radio" name="sxp-report" checked={report === k} onChange={() => setReport(k)} />
                    <span><b>{label}</b><small>{hint}</small></span>
                  </label>
                ))}
              </div>
            </section>

            <section className="sxp-sec sxp-row2">
              <div>
                <h4>Format</h4>
                <div className="sxp-seg" role="radiogroup" aria-label="Format">
                  {FORMAT_LABELS.map(([k, label]) => {
                    const off = k === "xlsx" && caps != null && !caps.xlsx;
                    return (
                      <button key={k} type="button" role="radio" aria-checked={format === k} disabled={off}
                        title={off ? "Excel files cannot be built on the server yet" : undefined}
                        className={format === k ? "on" : ""} onClick={() => setFormat(k)}>{label}</button>
                    );
                  })}
                </div>
                <p className="sxp-note">
                  {format === "xlsx" ? "One workbook, a sheet per table, with charts, filters and frozen headers."
                    : format === "csv" ? "One table: a .csv file; several tables: a .zip of .csv files (UTF-8, Excel-ready)."
                      : "One .json file with every table; percentages as percent numbers (12.5 = 12.5%)."}
                </p>
              </div>
              <div>
                <h4>Date range</h4>
                <select className="sxp-in" value={range} onChange={(e) => setRange(e.target.value as RangeKey)} aria-label="Date range">
                  {RANGE_LABELS.map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                </select>
                {range === "custom" && (
                  <div className="sxp-dates">
                    <input type="date" className="sxp-in" value={from} onChange={(e) => setFrom(e.target.value)} aria-label="From" />
                    <span>to</span>
                    <input type="date" className="sxp-in" value={to} onChange={(e) => setTo(e.target.value)} aria-label="To" />
                  </div>
                )}
                <p className="sxp-note">Days are Indian Standard Time; a trade counts on the day it closed.</p>
              </div>
            </section>

            <section className="sxp-sec">
              <h4>Strategies</h4>
              <div className="sxp-modes">
                {MODE_LABELS.filter(([k]) => k !== "filtered" || ctx.filtered).map(([k, label, hint]) => {
                  const off = report === "selected" && !["ids", "filtered", "one"].includes(k);
                  const n = k === "all" ? usable.length : k === "filtered" ? filteredN : k === "ids" ? picked.size : null;
                  return (
                    <label key={k} className={`sxp-mode${mode === k ? " on" : ""}${off ? " off" : ""}`} title={hint}>
                      <input type="radio" name="sxp-mode" disabled={off} checked={mode === k} onChange={() => setMode(k)} />
                      {label}{n != null ? <em>{n}</em> : null}
                    </label>
                  );
                })}
              </div>
              {mode === "one" && (
                <select className="sxp-in sxp-wide" value={one} onChange={(e) => setOne(e.target.value)} aria-label="Strategy">
                  {usable.map((s) => <option key={s.id} value={s.id}>{s.name ? `${s.id} · ${s.name}` : s.id}</option>)}
                </select>
              )}
              {mode === "ids" && (
                <div className="sxp-pick">
                  <div className="sxp-pick-bar">
                    <input className="sxp-in" placeholder="Search strategies" value={q} onChange={(e) => setQ(e.target.value)} aria-label="Search strategies" />
                    <button type="button" className="sxp-link" onClick={() => setPicked(new Set([...picked, ...shown.map((s) => s.id)]))}>Tick all shown</button>
                    <button type="button" className="sxp-link" onClick={() => setPicked(new Set())}>Clear</button>
                    <span className="sxp-note">{picked.size} ticked</span>
                  </div>
                  <div className="sxp-list">
                    {shown.map((s) => (
                      <label key={s.id}>
                        <input type="checkbox" checked={picked.has(s.id)} onChange={(e) => {
                          const n = new Set(picked);
                          if (e.target.checked) n.add(s.id); else n.delete(s.id);
                          setPicked(n);
                        }} />
                        <b>{s.id}</b>{s.name ? <span>{s.name}</span> : null}
                      </label>
                    ))}
                    {usable.length > shown.length && <div className="sxp-note">Showing {shown.length} of {usable.length}: search to narrow.</div>}
                  </div>
                </div>
              )}
              {unsafe > 0 && <p className="sxp-note">{unsafe} {unsafe === 1 ? "strategy has an id" : "strategies have ids"} with characters the export does not accept; left out.</p>}
            </section>

            <section className="sxp-sec">
              <button type="button" className="sxp-more" aria-expanded={more} onClick={() => setMore(!more)}>
                {more ? "▾" : "▸"} More filters <span className="sxp-note">market, instrument, timeframe, account, direction, original / mirror</span>
              </button>
              {more && (
                <div className="sxp-flt">
                  {([["market", "Market"], ["symbol", "Instrument"], ["timeframe", "Timeframe"], ["account", "Account / book"]] as const).map(([k, label]) => (
                    <label key={k}>{label}
                      <input className="sxp-in" value={flt[k]} placeholder="any" onChange={(e) => setFlt({ ...flt, [k]: e.target.value })} />
                    </label>
                  ))}
                  <label>Direction
                    <select className="sxp-in" value={flt.side} onChange={(e) => setFlt({ ...flt, side: e.target.value })}>
                      <option value="">Long and short</option><option value="long">Long only</option><option value="short">Short only</option>
                    </select>
                  </label>
                  <label>Original / mirror
                    <select className="sxp-in" value={flt.variant} onChange={(e) => setFlt({ ...flt, variant: e.target.value })}>
                      <option value="">Both</option><option value="original">Original trades</option><option value="mirror">Mirror / copy trades</option>
                    </select>
                  </label>
                  <p className="sxp-note sxp-span">
                    Text filters match a trade&apos;s value exactly (any case). Paper or real money is the table&apos;s own: {sourceWords(ctx)}.
                  </p>
                </div>
              )}
            </section>

            {job ? (
              <div className={`sxp-job ${job.status}`}>
                <div className="sxp-job-top">
                  <b>{STATUS_WORDS[job.status]}</b>
                  {running && <span>{job.progress?.phase ?? ""}</span>}
                  {running && job.progress?.total ? <span className="sxp-note">{(job.progress.done ?? 0).toLocaleString("en-IN")} of {job.progress.total.toLocaleString("en-IN")}{" · "}{Math.round(pct)}%</span> : null}
                </div>
                {running && (
                  <div className="sxp-bar" role="progressbar" aria-valuemin={0} aria-valuemax={100} aria-valuenow={Math.round(pct)}>
                    <i style={{ width: `${pct}%` }} />
                  </div>
                )}
                {job.status === "done" && (
                  <div className="sxp-job-done">
                    <span><b>{job.file}</b> · {fileSize(job.size)} · {(job.records ?? 0).toLocaleString("en-IN")} trades · {(job.rows ?? 0).toLocaleString("en-IN")} rows</span>
                    <button type="button" className="sxp-btn" onClick={() => downloadExport(job)}>Download again</button>
                  </div>
                )}
                {job.status === "failed" && <div className="sxp-err">{job.error ?? "The export failed."}</div>}
                <div className="sxp-job-act">
                  {running && <button type="button" className="sxp-btn ghost" onClick={() => cancelExport(job.id).then(setJob).catch(() => undefined)}>Cancel</button>}
                  {(job.status === "failed" || job.status === "cancelled") && (
                    <button type="button" className="sxp-btn" onClick={() => retryExport(job.id).then(setJob).catch((e) => setErr(e instanceof Error ? e.message : "Retry failed"))}>Retry</button>
                  )}
                  {!running && <button type="button" className="sxp-btn ghost" onClick={() => setJob(null)}>New export</button>}
                </div>
              </div>
            ) : null}

            {err && <div className="sxp-err">{err}</div>}
            {!job && (
              <div className="sxp-foot">
                <span className="sxp-note">
                  {problem ?? `${REPORT_LABELS.find((r) => r[0] === report)?.[1].replace("Export ", "")} · ${ids.ids.length} ${ids.ids.length === 1 ? `strategy${mode === "one" && nameOf(one) ? ` (${nameOf(one)})` : ""}` : "strategies"} · ${RANGE_LABELS.find((r) => r[0] === range)?.[1]} · read from the server's records, not the rows on screen`}
                </span>
                <button type="button" className="sxp-btn primary" disabled={!!problem || busy || caps === undefined} onClick={start}>
                  <DownloadIcon /> {busy ? "Starting…" : "Export"}
                </button>
              </div>
            )}
          </div>
        )}
        <style jsx global>{`
          .sxp-back { position: fixed; inset: 0; z-index: 1200; background: var(--scrim); display: flex; justify-content: center;
            align-items: flex-start; padding: 5vh 16px; overflow-y: auto; }
          .sxp-box { width: min(880px, 100%); background: var(--panel); color: var(--text); border: 1px solid var(--panel-border);
            border-radius: 14px; box-shadow: var(--shadow-lg); outline: none; font-size: 13px; }
          .sxp-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; padding: 18px 20px 8px; }
          .sxp-title { display: flex; align-items: center; gap: 8px; font-size: 17px; font-weight: 800; }
          .sxp-sub { margin-top: 3px; color: var(--text-muted); font-size: 12px; }
          .sxp-x { background: none; border: 0; color: var(--text-muted); font-size: 24px; line-height: 1; cursor: pointer; padding: 0 4px; }
          .sxp-x:hover { color: var(--text); }
          .sxp-tabs { display: flex; gap: 4px; padding: 0 20px; border-bottom: 1px solid var(--panel-border); }
          .sxp-tabs button { background: none; border: 0; border-bottom: 2px solid transparent; padding: 9px 12px; font-weight: 700;
            color: var(--text-muted); cursor: pointer; font-size: 13px; }
          .sxp-tabs button.on { color: var(--purple); border-bottom-color: var(--purple); }
          .sxp-body { padding: 14px 20px 18px; display: flex; flex-direction: column; gap: 14px; }
          .sxp-sec h4 { margin: 0 0 8px; font-size: 11px; font-weight: 800; letter-spacing: .05em; text-transform: uppercase; color: var(--text-faint); }
          .sxp-reports { display: grid; grid-template-columns: repeat(auto-fill, minmax(250px, 1fr)); gap: 8px; }
          .sxp-card { display: flex; gap: 8px; align-items: flex-start; padding: 9px 10px; border: 1px solid var(--panel-border);
            border-radius: 10px; cursor: pointer; background: var(--canvas-soft); }
          .sxp-card.on { border-color: var(--purple); background: var(--purple-dim); }
          .sxp-card input { margin-top: 3px; accent-color: var(--brand-solid); }
          .sxp-card b { display: block; font-size: 12.5px; }
          .sxp-card small { display: block; margin-top: 2px; color: var(--text-muted); font-size: 11px; line-height: 1.35; }
          .sxp-row2 { display: grid; grid-template-columns: 1fr 1fr; gap: 18px; }
          @media (max-width: 700px) { .sxp-row2 { grid-template-columns: 1fr; } }
          .sxp-seg { display: inline-flex; border: 1px solid var(--panel-border); border-radius: 9px; overflow: hidden; }
          .sxp-seg button { background: var(--canvas-soft); border: 0; border-right: 1px solid var(--panel-border); padding: 7px 12px;
            font-weight: 700; color: var(--text-muted); cursor: pointer; font-size: 12.5px; }
          .sxp-seg button:last-child { border-right: 0; }
          .sxp-seg button.on { background: var(--purple-dim); color: var(--purple); }
          .sxp-seg button:disabled { opacity: .45; cursor: not-allowed; }
          .sxp-in { background: var(--canvas-soft); color: var(--text); border: 1px solid var(--panel-border); border-radius: 8px;
            padding: 6px 9px; font-size: 12.5px; min-width: 0; }
          .sxp-in:focus { outline: 2px solid var(--purple); outline-offset: 0; }
          .sxp-wide { width: 100%; margin-top: 8px; }
          .sxp-dates { display: flex; align-items: center; gap: 6px; margin-top: 8px; color: var(--text-muted); }
          .sxp-note { margin: 6px 0 0; font-size: 11.5px; color: var(--text-faint); line-height: 1.4; }
          .sxp-modes { display: flex; flex-wrap: wrap; gap: 6px; }
          .sxp-mode { display: inline-flex; align-items: center; gap: 6px; padding: 6px 10px; border: 1px solid var(--panel-border);
            border-radius: 8px; background: var(--canvas-soft); color: var(--text-muted); font-weight: 700; font-size: 12px; cursor: pointer; }
          .sxp-mode input { accent-color: var(--brand-solid); margin: 0; }
          .sxp-mode.on { color: var(--purple); border-color: var(--purple); background: var(--purple-dim); }
          .sxp-mode.off { opacity: .45; cursor: not-allowed; }
          .sxp-mode em { font-style: normal; font-size: 11px; padding: 0 6px; border-radius: 99px; background: var(--panel); color: var(--text-muted); }
          .sxp-pick { margin-top: 8px; border: 1px solid var(--panel-border); border-radius: 10px; }
          .sxp-pick-bar { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; padding: 8px; border-bottom: 1px solid var(--panel-border); }
          .sxp-pick-bar .sxp-note { margin: 0; }
          .sxp-list { max-height: 230px; overflow-y: auto; padding: 6px 8px; display: flex; flex-direction: column; gap: 2px; }
          .sxp-list label { display: flex; align-items: center; gap: 8px; padding: 3px 4px; border-radius: 6px; cursor: pointer; font-size: 12.5px; }
          .sxp-list label:hover { background: var(--canvas-soft); }
          .sxp-list input { accent-color: var(--brand-solid); }
          .sxp-list span { color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
          .sxp-link { background: none; border: 0; color: var(--purple); font-weight: 700; cursor: pointer; font-size: 12px; padding: 2px 4px; }
          .sxp-more { background: none; border: 0; padding: 0; color: var(--text); font-weight: 800; cursor: pointer; font-size: 12.5px; }
          .sxp-more .sxp-note { display: inline; margin-left: 6px; font-weight: 400; }
          .sxp-flt { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 10px; margin-top: 10px; }
          .sxp-flt label { display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; font-weight: 700; color: var(--text-muted); }
          .sxp-span { grid-column: 1 / -1; }
          .sxp-foot { display: flex; align-items: center; justify-content: space-between; gap: 12px; padding-top: 12px; border-top: 1px solid var(--panel-border); }
          .sxp-foot .sxp-note { margin: 0; }
          .sxp-btn { display: inline-flex; align-items: center; gap: 6px; padding: 7px 14px; border-radius: 8px; border: 1px solid var(--panel-border);
            background: var(--canvas-soft); color: var(--text); font-weight: 800; font-size: 12.5px; cursor: pointer; white-space: nowrap; }
          .sxp-btn:hover:not(:disabled) { border-color: var(--panel-border-hover); }
          .sxp-btn.primary { background: var(--brand-solid); border-color: var(--brand-solid); color: var(--on-brand); }
          .sxp-btn.ghost { background: none; }
          .sxp-btn:disabled { opacity: .5; cursor: not-allowed; }
          .sxp-job { border: 1px solid var(--panel-border); border-radius: 10px; padding: 12px; background: var(--canvas-soft); display: flex; flex-direction: column; gap: 8px; }
          .sxp-job.done { border-color: var(--gain); }
          .sxp-job.failed { border-color: var(--loss); }
          .sxp-job-top { display: flex; flex-wrap: wrap; align-items: baseline; gap: 10px; }
          .sxp-job-top .sxp-note { margin: 0; }
          .sxp-bar { height: 8px; border-radius: 99px; background: var(--panel); overflow: hidden; }
          .sxp-bar i { display: block; height: 100%; background: var(--brand-solid); transition: width .4s ease; }
          .sxp-job-done { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; }
          .sxp-job-act { display: flex; gap: 8px; justify-content: flex-end; }
          .sxp-err { color: var(--loss); font-weight: 700; font-size: 12.5px; }
          .sxp-warn { padding: 8px 10px; border-radius: 8px; border: 1px solid var(--warn-border); background: var(--warn-dim); color: var(--text); font-size: 12.5px; }
          .sxp-hist { padding: 12px 20px 18px; }
          .sxp-hist-bar { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 8px; }
          .sxp-hist table { width: 100%; border-collapse: collapse; font-size: 12px; }
          .sxp-hist th { text-align: left; font-size: 10.5px; text-transform: uppercase; letter-spacing: .04em; color: var(--text-faint);
            padding: 6px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
          .sxp-hist td { padding: 7px 6px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
          .sxp-hist td.f { max-width: 230px; word-break: break-all; font-weight: 700; }
          .sxp-hist .st-done { color: var(--gain); font-weight: 800; }
          .sxp-hist .st-failed { color: var(--loss); font-weight: 800; }
          .sxp-hist .st-running, .sxp-hist .st-queued { color: var(--purple); font-weight: 800; }
          .sxp-hist .st-cancelled { color: var(--text-muted); font-weight: 800; }
          .sxp-hist .acts { display: flex; gap: 4px; flex-wrap: wrap; }
        `}</style>
      </div>
    </div>
  );
}

/** Earlier exports: this module's (or every module's), newest first, re-read every few seconds while one is building. */
function History({ module }: { module: string }) {
  const [mine, setMine] = useState(true);
  const [jobs, setJobs] = useState<ExportJob[] | null>(null);
  const [keep, setKeep] = useState<number | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [tick, setTick] = useState(0);
  useEffect(() => {
    let live = true;
    exportHistory(mine ? module : undefined)
      .then((r) => { if (live) { setJobs(r.jobs); setKeep(r.retention_hours); setErr(null); } })
      .catch((e) => { if (live) setErr(e instanceof Error ? e.message : "Could not read the export history."); });
    return () => { live = false; };
  }, [mine, module, tick]);
  const busy = !!jobs?.some((j) => j.status === "queued" || j.status === "running");
  useEffect(() => {
    if (!busy) return;
    const t = setTimeout(() => setTick((x) => x + 1), 2500);
    return () => clearTimeout(t);
  }, [busy, jobs]);
  const act = (p: Promise<unknown>) => p.then(() => setTick((x) => x + 1)).catch((e) => setErr(e instanceof Error ? e.message : "That did not work."));
  return (
    <div className="sxp-hist">
      <div className="sxp-hist-bar">
        <div className="sxp-seg" role="radiogroup" aria-label="Which exports">
          <button type="button" role="radio" aria-checked={mine} className={mine ? "on" : ""} onClick={() => setMine(true)}>This module</button>
          <button type="button" role="radio" aria-checked={!mine} className={!mine ? "on" : ""} onClick={() => setMine(false)}>Every module</button>
        </div>
        <span className="sxp-note">{keep != null ? `Files are kept for ${keep} hours, then removed (an export can always be run again).` : ""}</span>
      </div>
      {err && <div className="sxp-err">{err}</div>}
      {!jobs ? <div className="sxp-note">Reading…</div> : !jobs.length ? <div className="sxp-note">No export yet.</div> : (
        <div style={{ overflowX: "auto" }}>
          <table>
            <thead>
              <tr>
                <th>File</th><th>Module</th><th>Type</th><th>Strategies</th><th>Range</th><th>Format</th>
                <th>Records</th><th>Size</th><th>Time (IST)</th><th>Status</th><th />
              </tr>
            </thead>
            <tbody>
              {jobs.map((j) => (
                <tr key={j.id}>
                  <td className="f">{j.file ?? "—"}</td>
                  <td>{j.module ?? "—"}</td>
                  <td>{j.report_label ?? j.report}</td>
                  <td>{j.strategies ?? "—"}</td>
                  <td>{j.range_from ? `${j.range_from} – ${j.range_to}` : j.range ?? "All time"}</td>
                  <td>{(j.format ?? "").toUpperCase()}</td>
                  <td>{j.records != null ? j.records.toLocaleString("en-IN") : "—"}</td>
                  <td>{fileSize(j.size)}</td>
                  <td>{when(j.created_at)}</td>
                  <td className={`st-${j.status}`} title={j.error ?? undefined}>
                    {STATUS_WORDS[j.status]}{j.status === "running" && j.progress?.pct != null ? ` ${Math.round(j.progress.pct)}%` : ""}
                    {j.status === "failed" && j.error ? <div className="sxp-note">{j.error}</div> : null}
                  </td>
                  <td>
                    <span className="acts">
                      {j.status === "done" && <button type="button" className="sxp-btn" onClick={() => downloadExport(j)}>Download</button>}
                      {(j.status === "failed" || j.status === "cancelled" || j.status === "done") && (
                        <button type="button" className="sxp-btn ghost" onClick={() => act(retryExport(j.id))}>{j.status === "done" ? "Run again" : "Retry"}</button>
                      )}
                      {(j.status === "queued" || j.status === "running") && <button type="button" className="sxp-btn ghost" onClick={() => act(cancelExport(j.id))}>Cancel</button>}
                      <button type="button" className="sxp-btn ghost" onClick={() => act(deleteExport(j.id))}>Delete</button>
                    </span>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

/** true once the server answers for exports: an Export button stays hidden on a backend without the export service */
export function useExportReady(): boolean {
  const [ok, setOk] = useState(false);
  useEffect(() => {
    let live = true;
    exportCapabilities().then((c) => { if (live) setOk(!!c); });
    return () => { live = false; };
  }, []);
  return ok;
}

export function DownloadIcon({ size = 14 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="2.2" strokeLinecap="round"
      strokeLinejoin="round" aria-hidden="true">
      <path d="M12 3v12" /><path d="m7 10 5 5 5-5" /><path d="M5 21h14" />
    </svg>
  );
}
