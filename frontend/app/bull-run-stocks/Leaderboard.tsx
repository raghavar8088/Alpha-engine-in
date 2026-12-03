"use client";

// The leaderboard behind every list tab: server-side filters, sort and paging over the whole table (not just the page
// on screen), a column chooser kept in this browser, CSV / Excel export of the current view, and watchlist stars.
// Header cells carry their own data-sort-mark, so the app-wide SortableTables leaves them alone (it would only
// re-order the 50 rows on screen).
import Link from "next/link";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import {
  Any, BrRow, Filters, RATING_CLASS, STAGE_SHORT, TableResult, addWatch, crore, day, downloadExport, fetchTable,
  fmt, inr, pct, removeWatch, signClass, stageClass,
} from "../../lib/bullRun";

type Kind = "text" | "num0" | "num1" | "num2" | "pct" | "inr" | "crore" | "date" | "score" | "rating" | "stage" | "risk";

export const COLS: { key: string; label: string; kind: Kind; title?: string }[] = [
  { key: "sector", label: "Sector", kind: "text" },
  { key: "industry", label: "Industry", kind: "text" },
  { key: "mcap", label: "Market cap", kind: "crore" },
  { key: "cap_bucket", label: "Cap", kind: "text" },
  { key: "close", label: "Price", kind: "inr", title: "Latest close; a live price replaces it in market hours" },
  { key: "chg1d", label: "Day %", kind: "pct" },
  { key: "rating", label: "Rating", kind: "rating" },
  { key: "overall", label: "Overall", kind: "score" },
  { key: "fund", label: "Fundamental", kind: "score" },
  { key: "technical", label: "Technical", kind: "score" },
  { key: "momentum", label: "Momentum", kind: "score" },
  { key: "bull", label: "Bull-run", kind: "score" },
  { key: "growth_score", label: "Growth", kind: "score" },
  { key: "business_score", label: "Business", kind: "score" },
  { key: "valuation_score", label: "Valuation", kind: "score" },
  { key: "inst_score", label: "Institutional", kind: "score" },
  { key: "sector_score", label: "Sector", kind: "score" },
  { key: "risk_score", label: "Risk", kind: "num0", title: "Risk score: higher is riskier" },
  { key: "stage", label: "Stage", kind: "stage" },
  { key: "run_start", label: "Run started", kind: "date" },
  { key: "run_start_px", label: "Start price", kind: "inr" },
  { key: "run_cal_days", label: "Run days", kind: "num0" },
  { key: "run_ret", label: "Run %", kind: "pct" },
  { key: "r1d", label: "1D", kind: "pct" }, { key: "r1w", label: "1W", kind: "pct" }, { key: "r2w", label: "2W", kind: "pct" },
  { key: "r1m", label: "1M", kind: "pct" }, { key: "r2m", label: "2M", kind: "pct" }, { key: "r3m", label: "3M", kind: "pct" },
  { key: "r6m", label: "6M", kind: "pct" }, { key: "r1y", label: "1Y", kind: "pct" }, { key: "r2y", label: "2Y", kind: "pct" },
  { key: "r3y", label: "3Y", kind: "pct" }, { key: "r5y", label: "5Y", kind: "pct" }, { key: "r10y", label: "10Y", kind: "pct" },
  { key: "rev_growth", label: "Revenue gr.", kind: "pct", title: "Latest quarter, year on year" },
  { key: "profit_growth", label: "Profit gr.", kind: "pct", title: "Latest quarter, year on year" },
  { key: "eps_growth", label: "EPS gr.", kind: "pct", title: "Latest quarter, year on year" },
  { key: "roe", label: "ROE", kind: "num1" }, { key: "roce", label: "ROCE", kind: "num1" },
  { key: "de", label: "D/E", kind: "num2" }, { key: "pe", label: "P/E", kind: "num1" },
  { key: "promoter", label: "Promoter %", kind: "num1" }, { key: "pledge", label: "Pledge %", kind: "num1" },
  { key: "fii", label: "FII %", kind: "num1" }, { key: "dii", label: "DII %", kind: "num1" },
  { key: "rsi", label: "RSI", kind: "num0" }, { key: "adx", label: "ADX", kind: "num0" }, { key: "rv", label: "Rel. vol", kind: "num2" },
  { key: "hi52", label: "52W high", kind: "inr" }, { key: "from_hi52", label: "From 52W high", kind: "pct" },
  { key: "ath", label: "All-time high", kind: "inr" }, { key: "from_ath", label: "From ATH", kind: "pct" },
  { key: "support", label: "Support", kind: "inr" }, { key: "resistance", label: "Resistance", kind: "inr" },
  { key: "reversal_risk", label: "Reversal risk", kind: "risk" }, { key: "risk_label", label: "Risk level", kind: "risk" },
  { key: "q_since", label: "Qualified on", kind: "date" }, { key: "q_ret", label: "Since qualified", kind: "pct" },
  { key: "last_run_end", label: "Run ended", kind: "date" }, { key: "since_end_ret", label: "Since run ended", kind: "pct" },
  { key: "v_at", label: "Data as of", kind: "date" },
];
const DEFAULT_COLS = ["sector", "cap_bucket", "close", "chg1d", "rating", "overall", "fund", "bull", "stage", "run_ret", "r1m",
  "r3m", "r1y", "roce", "de", "pe", "rsi", "from_hi52", "reversal_risk", "q_since", "q_ret"];
const STORE = "brs.cols.v1";

function cell(r: BrRow, c: (typeof COLS)[number]) {
  const v = r[c.key];
  switch (c.kind) {
    case "pct": return <span className={signClass(v)}>{pct(v)}</span>;
    case "inr":
      if (c.key === "close" && r.ltp != null) {
        return <span title={`Live ${inr(r.ltp)} (${pct(r.ltp_chg)}) - last close ${inr(r.close)}`}>{inr(r.ltp)} <span className="faint">•</span></span>;
      }
      return inr(v);
    case "crore": return crore(v);
    case "date": return day(v);
    case "num0": return fmt(v, 0);
    case "num1": return fmt(v, 1);
    case "num2": return fmt(v, 2);
    case "score": return fmt(v, 0);
    case "rating": return v ? <span className={`badge ${RATING_CLASS[r.rating_key ?? ""] ?? ""}`}>{v}</span> : <span className="faint">Insufficient data</span>;
    case "stage": return r.stage != null ? <span className={`badge ${stageClass(r.stage)}`}>{STAGE_SHORT[r.stage] ?? r.stage}</span> : "—";
    case "risk": return v ? <span className={`risk-${String(v).replace(" ", "")}`}>{v}</span> : "—";
    default: return v ?? "—";
  }
}

export default function Leaderboard({ tab, facets, watch, onWatch, extraNote, universeToggle = true, nonce }: {
  tab: string;
  facets: Any;
  watch: Set<string>;
  onWatch: () => void;
  extraNote?: React.ReactNode;
  universeToggle?: boolean;
  nonce: number;
}) {
  const [f, setF] = useState<Filters>({ universe: "strong" });
  const [q, setQ] = useState("");
  const [sort, setSort] = useState<string>("");
  const [desc, setDesc] = useState(true);
  const [page, setPage] = useState(0);
  const [data, setData] = useState<TableResult | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [cols, setCols] = useState<string[]>(DEFAULT_COLS);
  const [chooser, setChooser] = useState(false);
  const [exporting, setExporting] = useState<string | null>(null);
  const size = 50;
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    try {
      const s = window.localStorage.getItem(STORE);
      if (s) {
        const arr = JSON.parse(s);
        if (Array.isArray(arr) && arr.length) setCols(arr.filter((k: string) => COLS.some((c) => c.key === k)));
      }
    } catch { /* storage blocked: defaults */ }
  }, []);
  const saveCols = (next: string[]) => {
    setCols(next);
    try { window.localStorage.setItem(STORE, JSON.stringify(next)); } catch { /* ignore */ }
  };

  const filters = useMemo(() => ({ ...f, ...(q.trim() ? { q: q.trim() } : {}) }), [f, q]);
  const load = useCallback(async () => {
    setBusy(true);
    try {
      const res = await fetchTable(tab, filters, sort, desc, page, size);
      setData(res);
      setErr(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(false);
    }
  }, [tab, filters, sort, desc, page]);

  useEffect(() => {
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(load, 220);
    return () => { if (timer.current) clearTimeout(timer.current); };
  }, [load, nonce]);
  useEffect(() => { setPage(0); }, [tab, filters, sort, desc]);

  const setFilter = (k: string, v: string) => setF((cur) => {
    const n = { ...cur };
    if (v === "" || v === undefined) delete n[k]; else n[k] = v;
    return n;
  });
  const clickSort = (k: string) => {
    if (sort === k) setDesc((d) => !d);
    else { setSort(k); setDesc(!(k === "name" || k === "symbol" || k === "sector" || k === "industry")); }
  };
  const visible = COLS.filter((c) => cols.includes(c.key));
  const total = data?.total ?? 0;
  const pages = Math.max(1, Math.ceil(total / size));
  const doExport = async (fmtX: "csv" | "xlsx") => {
    setExporting(fmtX);
    try {
      await downloadExport(tab, filters, data?.sort ?? sort, desc, ["rank", "name", "symbol", ...cols], fmtX);
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    } finally {
      setExporting(null);
    }
  };
  const toggleWatch = async (sym: string) => {
    try {
      if (watch.has(sym)) await removeWatch(sym); else await addWatch(sym);
      onWatch();
    } catch (e) {
      setErr(e instanceof Error ? e.message : String(e));
    }
  };

  const sel = (k: string, label: string, opts: (string | { key: string; label: string })[]) => (
    <select value={f[k] ?? ""} onChange={(e) => setFilter(k, e.target.value)} aria-label={label}>
      <option value="">{label}</option>
      {opts.map((o) => typeof o === "string"
        ? <option key={o} value={o}>{o}</option>
        : <option key={o.key} value={o.key}>{o.label}</option>)}
    </select>
  );

  return (
    <div>
      {extraNote && <p className="note" style={{ marginTop: 0 }}>{extraNote}</p>}
      <div className="toolbar">
        <input type="search" placeholder="Search symbol or company" value={q} onChange={(e) => setQ(e.target.value)} />
        {sel("cap", "Market cap", ["Large cap", "Mid cap", "Small cap", "Micro cap"])}
        {sel("index", "Index", facets?.indices ?? [])}
        {sel("sector", "Sector", facets?.sector ?? [])}
        {sel("industry", "Industry", facets?.industry ?? [])}
        {sel("stages", "Stage", (facets?.stages ?? []).map((s: Any) => ({ key: String(s.n), label: s.label })))}
        {sel("rating", "Rating", ["Exceptional", "Excellent", "Very Strong", "Strong", "Good", "Moderate", "Average", "Weak"])}
        {sel("max_risk", "Risk up to", [{ key: "low", label: "Low only" }, { key: "moderate", label: "Up to Moderate" }, { key: "high", label: "Up to High" }])}
        <input className="num" type="number" placeholder="Min overall" value={f.min_overall ?? ""} onChange={(e) => setFilter("min_overall", e.target.value)} />
        <input className="num" type="number" placeholder="Min fund." value={f.min_fund ?? ""} onChange={(e) => setFilter("min_fund", e.target.value)} />
        <input className="num" type="number" placeholder="Min bull" value={f.min_bull ?? ""} onChange={(e) => setFilter("min_bull", e.target.value)} />
        <input className="num" type="number" placeholder="Min Rs Cr/day" value={f.min_liq ?? ""} onChange={(e) => setFilter("min_liq", e.target.value)} />
        {universeToggle && (
          <select value={f.universe ?? "strong"} onChange={(e) => setFilter("universe", e.target.value)} aria-label="Universe">
            <option value="strong">Fundamentally strong only (fundamental {data?.fund_min ?? 80}+)</option>
            <option value="all">All fundamentals</option>
          </select>
        )}
        <span style={{ position: "relative" }}>
          <button className="btn" onClick={() => setChooser((c) => !c)}>Columns ({cols.length})</button>
          {chooser && (
            <div className="pop" onMouseLeave={() => setChooser(false)}>
              <div className="split" style={{ marginBottom: 8 }}>
                <button className="btn" onClick={() => saveCols(COLS.map((c) => c.key))}>All</button>
                <button className="btn" onClick={() => saveCols(DEFAULT_COLS)}>Default</button>
                <button className="btn" onClick={() => saveCols([])}>None</button>
              </div>
              <div className="cols">
                {COLS.map((c) => (
                  <label key={c.key}>
                    <input type="checkbox" checked={cols.includes(c.key)}
                      onChange={(e) => saveCols(e.target.checked ? [...cols, c.key] : cols.filter((k) => k !== c.key))} />
                    {c.label}
                  </label>
                ))}
              </div>
            </div>
          )}
        </span>
        <button className="btn" onClick={() => doExport("csv")} disabled={!!exporting}>{exporting === "csv" ? "Exporting…" : "CSV"}</button>
        <button className="btn" onClick={() => doExport("xlsx")} disabled={!!exporting}>{exporting === "xlsx" ? "Exporting…" : "Excel"}</button>
      </div>
      {err && <div className="err">{err}</div>}
      <div className="tablewrap" style={{ opacity: busy && data ? 0.6 : 1 }}>
        <table className="lb">
          <thead>
            <tr>
              <th className="sticky l" onClick={() => clickSort("rank")}>#<span data-sort-mark="" /></th>
              <th className="sticky l" style={{ left: 44 }} onClick={() => clickSort("name")}>Stock<span data-sort-mark="" /></th>
              {visible.map((c) => (
                <th key={c.key} className={`${data?.sort === c.key ? "on" : ""} ${c.kind === "text" ? "l" : ""}`} title={c.title}
                  onClick={() => clickSort(c.key)}>
                  {c.label}<span data-sort-mark="">{data?.sort === c.key ? (desc ? " ▼" : " ▲") : ""}</span>
                </th>
              ))}
            </tr>
          </thead>
          <tbody>
            {(data?.rows ?? []).map((r) => (
              <tr key={r.symbol}>
                <td className="sticky l" style={{ minWidth: 44 }}>
                  <button className="linkish" title={watch.has(r.symbol) ? "Remove from watchlist" : "Add to watchlist"}
                    onClick={() => toggleWatch(r.symbol)}>{watch.has(r.symbol) ? "★" : "☆"}</button> {r.rank}
                </td>
                <td className="sticky l" style={{ left: 44 }}>
                  <Link href={`/bull-run-stocks/${encodeURIComponent(r.symbol)}`}>{r.symbol}</Link>
                  <span className="nm" title={r.name ?? ""}>{r.name}</span>
                </td>
                {visible.map((c) => <td key={c.key} className={c.kind === "text" ? "l" : ""}>{cell(r, c)}</td>)}
              </tr>
            ))}
            {data && data.rows.length === 0 && (
              <tr><td colSpan={visible.length + 2} className="l" style={{ padding: 18 }}>
                No stock meets this tab&apos;s conditions right now
                {data.universe === "strong" && universeToggle ? " among the fundamentally strong. Switch the last filter to \"All fundamentals\" to see the rest." : "."}
              </td></tr>
            )}
            {!data && !err && <tr><td colSpan={visible.length + 2} className="l" style={{ padding: 18 }}>Loading…</td></tr>}
          </tbody>
        </table>
      </div>
      <div className="pager">
        <span>{total.toLocaleString("en-IN")} stocks</span>
        <button className="btn" disabled={page === 0} onClick={() => setPage((p) => Math.max(0, p - 1))}>Previous</button>
        <span>Page {page + 1} of {pages}</span>
        <button className="btn" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>Next</button>
      </div>
    </div>
  );
}
