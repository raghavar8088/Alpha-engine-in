// Strategy Data Export (7 Dec 2026): the page side of /api/strategy-rank/export/... (backend/app/api/routes/
// strategy_export.py). The server builds the file in its own low-priority process and keeps it for a few days; the page
// starts a job, polls its progress, then downloads it. Every GET here asks for a fresh answer: the server's short
// response cache must never answer a progress poll or the history from memory.
import { apiFetch } from "./api";

const BASE = "/api/strategy-rank/export";
// the same base apiFetch uses: "" in production (the same-origin proxy), the backend's address in local development
const API_URL = process.env.NEXT_PUBLIC_API_URL ?? "http://localhost:8000";

/** Where an export's records come from - the page's own source, so the server reads what the table reads. */
export type ExportSource =
  | { kind: "rank"; board: string; params?: Record<string, string>; currency?: "INR" | "USD" }
  | { kind: "premium" }
  | { kind: "delta"; desk: string };

export type ReportKey = "full" | "leaderboard" | "trades" | "daily" | "monthly" | "open" | "selected" | "config" | "execution";
export type ExportFormat = "xlsx" | "csv" | "json";
export type SelectMode = "all" | "ids" | "active" | "inactive" | "profitable" | "losing";
export type RangeKey = "all" | "today" | "yesterday" | "7d" | "15d" | "30d" | "3m" | "6m" | "1y" | "custom";

export const REPORT_LABELS: [ReportKey, string, string][] = [
  ["full", "Export Full Performance Report", "Every sheet: summary, leaderboard, trades, daily, weekly, monthly, equity, open positions, configuration, risk, time, execution, charges, comparison"],
  ["leaderboard", "Export Strategy Leaderboard", "One row per strategy with every metric"],
  ["trades", "Export Complete Trade History", "Every trade, no pagination, with its order fills where recorded"],
  ["daily", "Export Daily Performance", "One row per strategy per day, and the portfolio by day"],
  ["monthly", "Export Monthly Performance", "Monthly returns and the green / red heatmap"],
  ["open", "Export Open Positions", "Every trade open now, at its last mark"],
  ["selected", "Export Selected Strategies", "The full report for the strategies you tick"],
  ["config", "Export Strategy Configuration", "Each strategy's settings and its change log where recorded"],
  ["execution", "Export Execution Logs", "Orders, fills, slippage and latency where recorded"],
];

export const FORMAT_LABELS: [ExportFormat, string][] = [["xlsx", "Excel (.xlsx)"], ["csv", "CSV"], ["json", "JSON"]];

export const RANGE_LABELS: [RangeKey, string][] = [
  ["all", "All time"], ["today", "Today"], ["yesterday", "Yesterday"], ["7d", "Last 7 days"], ["15d", "Last 15 days"],
  ["30d", "Last 30 days"], ["3m", "Last 3 months"], ["6m", "Last 6 months"], ["1y", "Last 1 year"], ["custom", "Custom range"],
];

export type ExportRequest = {
  source: ExportSource;
  module: string;
  report: ReportKey;
  format: ExportFormat;
  select: { mode: SelectMode; ids?: string[] };
  range: { preset: RangeKey; from?: string; to?: string };
  filters?: { market?: string; symbol?: string; timeframe?: string; account?: string; variant?: string; side?: "long" | "short" | "" };
  labels?: Record<string, { name?: string; capital?: number | null; market?: string }>;
};

export type ExportJob = {
  id: string;
  status: "queued" | "running" | "done" | "failed" | "cancelled";
  file: string | null;
  module: string | null;
  report: ReportKey | null;
  report_label: string | null;
  format: ExportFormat | null;
  strategies: string | null;
  selection: SelectMode | null;
  range: string | null;
  range_from: string | null;
  range_to: string | null;
  records: number | null;
  rows: number | null;
  size: number | null;
  created_at: number | null;
  started_at: number | null;
  finished_at: number | null;
  progress: { phase?: string; pct?: number; done?: number | null; total?: number | null };
  error: string | null;
  source: ExportSource | null;
};

export type Capabilities = { ok: boolean; xlsx: boolean; formats: ExportFormat[]; retention_hours: number; max_strategies: number };

const fresh = (p: string) => `${p}${p.includes("?") ? "&" : "?"}fresh=true`;

let caps: Promise<Capabilities | null> | null = null;
/** What the server can export; null while the server has no export routes yet (the buttons then stay hidden). Read once
 *  per page load; a failure is tried again on the next call. */
export function exportCapabilities(): Promise<Capabilities | null> {
  if (!caps) {
    caps = apiFetch(fresh(`${BASE}/capabilities`), { timeoutMs: 20000 })
      .then((c: Capabilities) => (c && c.ok ? c : null))
      .catch(() => { caps = null; return null; });
  }
  return caps;
}

export const startExport = (req: ExportRequest): Promise<ExportJob> =>
  apiFetch(`${BASE}/jobs`, { method: "POST", body: JSON.stringify(req) });
export const exportJob = (id: string): Promise<ExportJob> =>
  apiFetch(fresh(`${BASE}/jobs/${encodeURIComponent(id)}`), { timeoutMs: 20000 });
export const exportHistory = (module?: string): Promise<{ jobs: ExportJob[]; retention_hours: number }> =>
  apiFetch(fresh(`${BASE}/jobs?limit=200${module ? `&module=${encodeURIComponent(module)}` : ""}`), { timeoutMs: 20000 });
export const cancelExport = (id: string): Promise<ExportJob> =>
  apiFetch(`${BASE}/jobs/${encodeURIComponent(id)}/cancel`, { method: "POST" });
export const retryExport = (id: string): Promise<ExportJob> =>
  apiFetch(`${BASE}/jobs/${encodeURIComponent(id)}/retry`, { method: "POST" });
export const deleteExport = (id: string): Promise<{ ok: boolean }> =>
  apiFetch(`${BASE}/jobs/${encodeURIComponent(id)}`, { method: "DELETE" });

/** The file's address: the browser downloads it itself (the server names it), nothing passes through the page. */
export const exportDownloadUrl = (id: string) => `${API_URL}${fresh(`${BASE}/jobs/${encodeURIComponent(id)}/download`)}`;

/** Start the browser's download of a finished export. */
export function downloadExport(job: Pick<ExportJob, "id" | "file">) {
  const a = document.createElement("a");
  a.href = exportDownloadUrl(job.id);
  a.download = job.file ?? "";
  a.rel = "noopener";
  a.style.display = "none";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

export function fileSize(n: number | null | undefined): string {
  if (n == null) return "—";
  if (n < 1024) return `${n} B`;
  if (n < 1024 * 1024) return `${(n / 1024).toFixed(1)} KB`;
  return `${(n / 1024 / 1024).toFixed(1)} MB`;
}

/** What opens the export panel: the table's source and module, its strategies as the page shows them (ids, names,
 *  capital), the ones the table's filters let through, and what to start with. Sent as a window event, so any part of
 *  any page can open it without wiring. */
export type ExportContext = {
  source: ExportSource;
  module: string;
  /** every strategy the table shows, in its order, with the page's own names */
  strategies: { id: string; name?: string; capital?: number | null; market?: string }[];
  /** the ones the table's filters let through, when any filter is on */
  filtered?: string[] | null;
  /** one strategy: the per-strategy download */
  only?: { id: string; name?: string } | null;
  range?: { preset: RangeKey; from?: string; to?: string };
};

export const EXPORT_EVENT = "strategy-export:open";

export function openExport(ctx: ExportContext) {
  if (typeof window === "undefined") return;
  window.dispatchEvent(new CustomEvent<ExportContext>(EXPORT_EVENT, { detail: ctx }));
}
