// News-Based Intraday Trading (Dec 2026): the data layer of /news-intraday. PAPER ONLY.
// Every call goes to /api/news-intraday (backend app/api/routes/news_intraday.py, services/news_intraday). The module has
// no order client at all: its only POSTs write a new version of its own settings, switch one of its strategies, pause its
// new entries, or close its own PAPER positions against fresh quotes.
import { useCallback, useEffect, useRef, useState } from "react";
import { apiFetch } from "./api";

export const NI = "/api/news-intraday";

// eslint-disable-next-line @typescript-eslint/no-explicit-any
export type Any = any;

// ── shapes (fields the page does not read are left out) ──────────────────────────────────────────────────────────────

export interface StrategyRow {
  strategy_id: string;
  name: string;
  short: string;
  sides: string[];
  version: string;
  initial_capital: number;
  equity: number;
  available_cash: number;
  deployed: number;
  realized: number;
  unrealized: number;
  total_pnl: number;
  return_pct: number;
  today_realized: number;
  today_unrealized: number;
  today_pnl: number;
  open_positions: number;
  trades_today: number;
  trades: number;
  wins: number;
  losses: number;
  win_rate: number | null;
  gross_pnl: number;
  charges: number;
  net_pnl: number;
  expectancy: number | null;
  profit_factor: number | null;
  max_drawdown: number;
  max_drawdown_pct: number;
  current_drawdown: number;
  current_drawdown_pct: number;
  t_stat: number | null;
  long_pnl: number;
  short_pnl: number;
  avg_news_score: number | null;
  avg_tech_score: number | null;
  avg_r: number | null;
  avg_planned_rr: number | null;
  avg_holding_min: number | null;
  trading_days: number;
  daily: [string, number][];
  winning_days: number;
  losing_days: number;
  winning_days_pct: number | null;
  avg_profit_per_day: number | null;
  avg_daily_return_pct: number | null;
  return_on_deployed_pct: number | null;
  halted_today: boolean;
  loss_streak: number;
  failed_exits: number;
  warnings: string[];
  sample_ok: boolean;
  min_trades: number;
  enabled?: boolean;
  settings_version?: number;
  summary?: string;
  timeframe?: string;
}

export interface StrategyMeta {
  id: string;
  name: string;
  short: string;
  sides: string[];
  timeframe: string;
  version: string;
  summary: string;
}

export interface Overview {
  paper_only: boolean;
  module_state: string;
  entries_paused: boolean;
  strategies: StrategyRow[];
  totals: Record<string, number | null>;
  overlap_open: { symbol: string; strategies: string[]; notional: number; sides: string[] }[];
  overlap_today: { group_id: string; strategies: string[] }[];
  failed_exits: number;
  latest_news: Any[];
  funnel: Record<string, number | string>;
  news_today: Record<string, number>;
  schedule: Record<string, string | string[]>;
  today: string;
  market: Any;
  engine: Any;
  stream: Any;
  data: Any;
  collector: Any;
  ai: Any;
  alerts: Any[];
  min_trades: number;
  strategy_meta: StrategyMeta[];
}

// ── requests ─────────────────────────────────────────────────────────────────────────────────────────────────────────

export function qs(params: Record<string, string | number | boolean | null | undefined>): string {
  const p = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && v !== "") p.set(k, String(v));
  }
  const s = p.toString();
  return s ? `?${s}` : "";
}

type Q = Record<string, string | number | boolean | null | undefined>;
const get = (path: string, timeoutMs = 30000) => apiFetch(`${NI}${path}`, { timeoutMs });
const post = (path: string, body: unknown) => apiFetch(`${NI}${path}`, { method: "POST", body: JSON.stringify(body) });

export const getOverview = () => get("/overview") as Promise<Overview>;
export const getNews = (f: Q) => get(`/news${qs(f)}`);
export const getNewsItem = (id: string) => get(`/news/${encodeURIComponent(id)}`);
export const getScanner = (day?: string) => get(`/scanner${qs({ day })}`);
export const getScannerSymbol = (symbol: string, day?: string) => get(`/scanner/${encodeURIComponent(symbol)}${qs({ day })}`);
export const getLeaderboard = () => get("/leaderboard");
export const getPositions = (strategy?: string) => get(`/positions${qs({ strategy })}`);
export const getTrades = (f: Q) => get(`/trades${qs(f)}`, 60000);
export const getTrade = (id: string) => get(`/trades/${encodeURIComponent(id)}`);
export const getRejections = (f: Q) => get(`/rejections${qs(f)}`);
export const getAnalytics = (f: Q) => get(`/analytics${qs(f)}`, 60000);
export const getDaily = (f: Q) => get(`/daily${qs(f)}`);
export const getEquity = (strategy?: string) => get(`/equity${qs({ strategy })}`);
export const getSettings = () => get("/settings");
export const getSettingsHistory = (sid: string) => get(`/settings/${encodeURIComponent(sid)}/history`);
export const getHealth = () => get("/health");
export const saveSettings = (sid: string, changes: Record<string, unknown>, note: string) =>
  post(`/settings/${encodeURIComponent(sid)}`, { changes, note });
export const toggleStrategy = (sid: string, enabled: boolean) =>
  post(`/strategies/${encodeURIComponent(sid)}/toggle`, { enabled });
export const setPauseEntries = (pause_entries: boolean) => post("/control", { pause_entries });
/** Closes this module's PAPER positions against fresh quotes. The server refuses it without the typed confirmation. */
export const emergencySquareOff = (strategy_id?: string) =>
  post("/emergency/square-off", { confirm: "SQUARE OFF", ...(strategy_id ? { strategy_id } : {}) });

/** Re-read `load` every `ms` while the page is visible; keeps the last good answer when a read fails. */
export function usePoll<T>(load: () => Promise<T>, ms: number, deps: unknown[]) {
  const [data, setData] = useState<T | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [loading, setLoading] = useState(false);
  const seq = useRef(0);
  // eslint-disable-next-line react-hooks/exhaustive-deps
  const run = useCallback(load, deps);
  const reload = useCallback(async () => {
    const n = ++seq.current;
    setLoading(true);
    try {
      const r = await run();
      if (n === seq.current) { setData(r); setError(null); }
    } catch (e) {
      if (n === seq.current) setError(e instanceof Error ? e.message : "The server did not answer.");
    } finally {
      if (n === seq.current) setLoading(false);
    }
  }, [run]);
  useEffect(() => {
    void reload();
    if (!ms) return () => { seq.current += 1; };
    const t = setInterval(() => { if (!document.hidden) void reload(); }, ms);
    return () => { seq.current += 1; clearInterval(t); };
  }, [reload, ms]);
  return { data, error, loading, reload, setData };
}

// ── words and numbers ────────────────────────────────────────────────────────────────────────────────────────────────

export const TZ = "Asia/Kolkata";
const isNum = (v: unknown): v is number => typeof v === "number" && Number.isFinite(v);
export const MINUS = "−";

export const num = (v: unknown, d = 2) => (isNum(v) ? v.toLocaleString("en-IN", { maximumFractionDigits: d }) : "—");
export const fixed = (v: unknown, d = 2) =>
  (isNum(v) ? v.toLocaleString("en-IN", { minimumFractionDigits: d, maximumFractionDigits: d }) : "—");
export const inr = (v: unknown, d = 0) =>
  (isNum(v) ? `${v < 0 ? MINUS : ""}₹${Math.abs(v).toLocaleString("en-IN", { maximumFractionDigits: d, minimumFractionDigits: 0 })}` : "—");
export const inrSigned = (v: unknown, d = 0) =>
  (isNum(v) ? `${v > 0 ? "+" : v < 0 ? MINUS : ""}₹${Math.abs(v).toLocaleString("en-IN", { maximumFractionDigits: d })}` : "—");
export const price = (v: unknown) => (isNum(v) ? `₹${v.toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}` : "—");
export const pct = (v: unknown, d = 2) => (isNum(v) ? `${v > 0 ? "+" : v < 0 ? MINUS : ""}${Math.abs(v).toFixed(d)}%` : "—");
export const pctPlain = (v: unknown, d = 1) => (isNum(v) ? `${v.toFixed(d)}%` : "—");
export const rate = (v: unknown, d = 1) => (isNum(v) ? `${(v * 100).toFixed(d)}%` : "—");
export const tone = (v: unknown) => (isNum(v) ? (v > 0 ? "up" : v < 0 ? "down" : "") : "");
export const lakh = (v: unknown) => (isNum(v) ? `₹${(v / 100000).toLocaleString("en-IN", { maximumFractionDigits: 2 })} L` : "—");

function parse(v: unknown): Date | null {
  if (!v) return null;
  if (typeof v === "number") return new Date(v < 1e12 ? v * 1000 : v);
  const s = String(v);
  const d = new Date(/[zZ]|[+-]\d\d:?\d\d$/.test(s) || s.length === 10 ? s : `${s}Z`);
  return Number.isNaN(d.getTime()) ? null : d;
}
/** 07 Dec, 09:35:14 (IST) */
export const tIST = (v: unknown, withDay = true) => {
  const d = parse(v);
  if (!d) return "—";
  return d.toLocaleString("en-IN", { timeZone: TZ, ...(withDay ? { day: "2-digit", month: "short" } : {}),
    hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false });
};
export const hmIST = (v: unknown) => {
  const d = parse(v);
  return d ? d.toLocaleTimeString("en-IN", { timeZone: TZ, hour: "2-digit", minute: "2-digit", hour12: false }) : "—";
};
export const dayText = (v: unknown) => {
  if (!v || typeof v !== "string") return "—";
  const d = new Date(`${v.slice(0, 10)}T12:00:00+05:30`);
  return Number.isNaN(d.getTime()) ? v : d.toLocaleDateString("en-IN", { timeZone: TZ, day: "2-digit", month: "short", year: "numeric" });
};
export const minutes = (m: unknown) => {
  if (!isNum(m)) return "—";
  if (m < 1) return "under 1 min";
  if (m < 60) return `${Math.round(m)} min`;
  const h = Math.floor(m / 60);
  const r = Math.round(m % 60);
  return h < 48 ? `${h} h ${r} min` : `${Math.round(h / 24)} days`;
};
export const secondsAgo = (v: unknown) => {
  const d = parse(v);
  return d ? Math.max(0, (Date.now() - d.getTime()) / 1000) : null;
};
export const ago = (v: unknown) => {
  const s = secondsAgo(v);
  if (s === null) return "never";
  if (s < 60) return `${Math.round(s)} s ago`;
  return `${minutes(s / 60)} ago`;
};
export const todayIST = () => new Date(Date.now() + 19800000).toISOString().slice(0, 10);

/** News sentiment: green positive, red negative, yellow uncertain, grey neutral - always with its word. */
export function sentiment(direction: unknown): { word: string; cls: string } {
  if (direction === 1) return { word: "Positive", cls: "s-pos" };
  if (direction === -1) return { word: "Negative", cls: "s-neg" };
  if (direction === 0) return { word: "Neutral", cls: "s-neu" };
  return { word: "Uncertain", cls: "s-unc" };
}

export const STATUS_ORDER = ["BUY_CONFIRMED", "SHORT_CONFIRMED", "WAITING_BREAKOUT", "WAITING_CONFIRMATION", "RISK_LIMIT",
  "PRICE_OVEREXTENDED", "INSUFFICIENT_VOLUME", "DATA_UNAVAILABLE", "REJECTED", "NEWS_EXPIRED", "NOT_APPLICABLE", "OFF"];
export const STATUS_WORD: Record<string, string> = {
  BUY_CONFIRMED: "BUY CONFIRMED", SHORT_CONFIRMED: "SHORT CONFIRMED", WAITING_CONFIRMATION: "WAITING FOR CONFIRMATION",
  WAITING_BREAKOUT: "WAITING FOR BREAKOUT", INSUFFICIENT_VOLUME: "INSUFFICIENT VOLUME", NEWS_EXPIRED: "NEWS EXPIRED",
  PRICE_OVEREXTENDED: "PRICE OVEREXTENDED", RISK_LIMIT: "RISK LIMIT REACHED", DATA_UNAVAILABLE: "DATA UNAVAILABLE",
  REJECTED: "REJECTED", NOT_APPLICABLE: "NOT APPLICABLE", OFF: "STRATEGY OFF",
};
export const statusClass = (s: string | null | undefined) =>
  !s ? "st-mute" : s.endsWith("_CONFIRMED") ? "st-go" : s.startsWith("WAITING") ? "st-wait"
    : s === "NOT_APPLICABLE" || s === "OFF" ? "st-mute" : "st-stop";

export const EXIT_WORD: Record<string, string> = {
  STOP_LOSS: "Stop-loss", TARGET: "Target", TRAILING_STOP: "Trailing stop", BREAKEVEN_STOP: "Break-even stop",
  SQUARE_OFF: "15:05 square-off", DAILY_LOSS_LIMIT: "Daily loss limit", EMERGENCY_SQUARE_OFF: "Emergency square-off",
  NEWS_WITHDRAWN: "News withdrawn", SQUARE_OFF_FAILED_RECONCILED: "Failed square-off, reconciled",
};
export const exitWord = (r: unknown) => (typeof r === "string" ? EXIT_WORD[r] ?? r.replaceAll("_", " ").toLowerCase() : "—");
export const catWord = (c: unknown) => (typeof c === "string" && c ? c.replaceAll("_", " ") : "—");

export const MODULE_STATE_WORD: Record<string, string> = {
  active: "ON", stopping: "OFF - managing open positions", paused: "OFF", UNKNOWN: "unknown",
};
