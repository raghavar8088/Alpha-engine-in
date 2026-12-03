// Fundamentally Strong Bull-Run Stocks: a submodule of Fundamental Rating (page /bull-run-stocks).
// Backend: app/services/bull_run (tech, fund, score, store, engine, query) and routes under
// /api/fundamentals/bull-run. Research: backend/research/bull_run_2026_12 (PLAN.md, REPORT.md).
import { apiFetch } from "./api";

export const BR = "/api/fundamentals/bull-run";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Any = any;

export interface BrRow {
  symbol: string;
  rank: number;
  name: string | null;
  sector?: string | null;
  industry?: string | null;
  mcap?: number | null;
  cap_bucket?: string | null;
  close?: number | null;
  chg1d?: number | null;
  ltp?: number | null;
  ltp_chg?: number | null;
  ltp_at?: string | null;
  rating?: string | null;
  rating_key?: string | null;
  overall?: number | null;
  fund?: number | null;
  technical?: number | null;
  momentum?: number | null;
  bull?: number | null;
  stage?: number | null;
  stage_label?: string | null;
  qualified?: boolean;
  [k: string]: Any;
}

export interface TableResult {
  tab: string;
  label: string;
  total: number;
  page: number;
  size: number;
  sort: string;
  desc: boolean;
  rows: BrRow[];
  universe: "strong" | "all";
  fund_min: number;
}

export type Filters = Record<string, string>;

function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

export const fetchSummary = () => apiFetch(`${BR}/summary`, { timeoutMs: 30000 });
export const fetchFacets = () => apiFetch(`${BR}/facets`);
export const fetchTable = (tab: string, f: Filters, sort: string, desc: boolean, page: number, size: number) =>
  apiFetch(`${BR}/table${qs({ tab, ...f, sort, desc, page, size })}`, { timeoutMs: 30000 }) as Promise<TableResult>;
export const fetchStock = (sym: string) => apiFetch(`${BR}/stock/${encodeURIComponent(sym)}`, { timeoutMs: 30000 });
export const fetchEvents = (days = 30) => apiFetch(`${BR}/events${qs({ days })}`);
export const fetchRecord = () => apiFetch(`${BR}/record`);
export const fetchBacktest = () => apiFetch(`${BR}/backtest`, { timeoutMs: 30000 });
/** The paper book: Rs 10 lakh per qualified stock, stop -10%, half at +10%, the rest at +20%. */
export const apiFetchPaper = () => apiFetch(`${BR}/paper`, { timeoutMs: 30000 });
export const fetchConfig = () => apiFetch(`${BR}/config`);
export const fetchStatus = () => apiFetch(`${BR}/status`);
export const saveConfig = (body: Any) => apiFetch(`${BR}/config`, { method: "POST", body: JSON.stringify(body) });
export const startRefresh = () => apiFetch(`${BR}/refresh`, { method: "POST" });
export const fetchWatchlist = () => apiFetch(`${BR}/watchlist`);
export const addWatch = (symbol: string, note = "") =>
  apiFetch(`${BR}/watchlist`, { method: "POST", body: JSON.stringify({ symbol, note }) });
export const removeWatch = (symbol: string) =>
  apiFetch(`${BR}/watchlist/${encodeURIComponent(symbol)}`, { method: "DELETE" });

/** Download the current view as CSV or Excel. The server returns the file base64-encoded inside JSON (the site's API
 * proxy forwards responses as text, which would corrupt an .xlsx), and the browser rebuilds and saves it. */
export async function downloadExport(tab: string, f: Filters, sort: string, desc: boolean, cols: string[], fmt: "csv" | "xlsx") {
  const r = await apiFetch(`${BR}/export${qs({ tab, ...f, sort, desc, cols: cols.join(","), fmt, b64: true })}`, { timeoutMs: 90000 });
  const bin = atob(r.data);
  const bytes = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob([bytes], { type: r.type }));
  a.download = r.name || `bull-run-${tab}.${fmt}`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(a.href), 4000);
}

// ── formatting ────────────────────────────────────────────────────────────────

const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);

export const fmt = (v: unknown, d = 1) => (isNum(v) ? v.toLocaleString("en-IN", { maximumFractionDigits: d, minimumFractionDigits: 0 }) : "—");
export const fmtFixed = (v: unknown, d = 1) => (isNum(v) ? v.toLocaleString("en-IN", { maximumFractionDigits: d, minimumFractionDigits: d }) : "—");
export const pct = (v: unknown, d = 1) => (isNum(v) ? `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}%` : "—");
export const pctPlain = (v: unknown, d = 1) => (isNum(v) ? `${v.toFixed(d)}%` : "—");
export const inr = (v: unknown, d = 2) => (isNum(v) ? `₹${v.toLocaleString("en-IN", { maximumFractionDigits: d })}` : "—");
export const crore = (v: unknown) => {
  if (!isNum(v)) return "—";
  if (v >= 100000) return `₹${(v / 100000).toFixed(2)} L Cr`;
  return `₹${Math.round(v).toLocaleString("en-IN")} Cr`;
};
export const day = (v: unknown) => {
  if (!v || typeof v !== "string") return "—";
  const d = new Date(v.length === 10 ? `${v}T00:00:00` : v);
  return Number.isNaN(d.getTime()) ? String(v) : d.toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
};
export const ago = (v: unknown) => {
  if (!v) return "—";
  const s = String(v);
  const t = Date.parse(/[zZ]|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`);
  if (Number.isNaN(t)) return "—";
  const m = Math.round((Date.now() - t) / 60000);
  if (m < 1) return "just now";
  if (m < 60) return `${m} min ago`;
  const h = Math.round(m / 60);
  if (h < 48) return `${h} h ago`;
  return `${Math.round(h / 24)} days ago`;
};
export const signClass = (v: unknown) => (isNum(v) ? (v > 0 ? "up" : v < 0 ? "down" : "") : "");

export const RATING_CLASS: Record<string, string> = {
  exceptional: "r-top", excellent: "r-top", very_strong: "r-good", strong: "r-good", good: "r-ok",
  moderate: "r-mid", average: "r-mid", weak: "r-low",
};

export const STAGE_SHORT: Record<number, string> = {
  0: "No stage", 1: "1 Accumulation", 2: "2 Early", 3: "3 Confirmed", 4: "4 Strong", 5: "5 Accelerating",
  6: "6 Mature", 7: "7 Overextended", 8: "8 Weakening", 9: "9 Ended",
};
export const stageClass = (s: unknown) =>
  !isNum(s) ? "" : s === 2 ? "st-early" : s >= 3 && s <= 6 ? "st-run" : s === 7 ? "st-hot" : s === 8 ? "st-weak" : s === 9 ? "st-end" : "st-base";
