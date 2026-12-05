// Delta Exchange Live Trading -> P&L & Activity Tracker (5 Dec 2026): the data layer of the tab. Every request here is a
// GET to /api/premium-paper/live/tracker/... (the server's routes are GET only and its Delta client has nothing but GET):
// opening, refreshing or closing the tab can never send an order. Types, the polling hook, money in USD or INR, IST
// dates and ranges, and CSV / Excel export.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState } from "react";
import { apiFetch } from "../../lib/api";

export const TRACKER = "/api/premium-paper/live/tracker";

// ── shapes (the server's JSON; fields the page does not use are left out) ─────────────────────────────────────────

export type Fresh = { ok_at: number | null; error: string | null; error_at: number | null; stale: boolean };
export type Account = {
  ok: boolean; asset?: string; balance: number | null; available: number | null; equity: number | null;
  unrealised: number | null; position_margin: number | null; order_margin: number | null; used_margin: number | null;
  blocked: number | null; fee_reserved: number | null; margin_util_pct: number | null; exposure: number | null;
  leverage: number | null; liq_min_distance_pct: number | null; inr_rate: number | null; inr_rate_src: string | null;
  balance_inr?: number | null; error?: string | null;
};
export type Protection = { state: string; stop: string | number | null; stop_on_delta: boolean; stop_watched: boolean;
  target: string | number | null; target_on_delta: boolean; target_watched: boolean };
export type PosTrade = { desk: string; desk_title: string; trade_id: string; strategy: string | null; strategy_name: string | null;
  side: number; contracts: number; status: string; fill: number | null; opened_at: number | null; unrealised_usd: number | null;
  protection: Protection; entry_order_id: string | null };
export type Position = {
  product: string; size: number; direction: string; entry: number | null; mark: number | null; last: number | null;
  value_usd: number | null; margin_usd: number | null; leverage: number | null; liq: number | null;
  liq_distance_pct: number | null; liq_risk: string | null; unrealised_usd: number | null; pnl_pct_margin: number | null;
  realised_usd: number | null; funding_usd: number | null; opened_at: number | null; updated_at: number | null;
  held_s: number | null; source: string; sync: string; app_net: number; protection: string; stop_cover: number;
  watched: number; safety: { size: number; trigger: string; id: string } | null; stops_resting: number;
  targets_resting: number; cv: number | null; desks: string[]; strategies: string[]; trades: PosTrade[];
};
export type OpenOrder = {
  id: string; cid: string | null; product: string; side: string; size: number; filled: number; unfilled: number;
  state: string; otype: string; stype: string | null; stop_px: string | null; limit_px: string | null; trig: string | null;
  tif: string | null; reduce_only: boolean; avg: string | null; fee: string | null; created: number; updated: number | null;
  cancel: string | null; source: string; kind: string; desk: string | null; trade_id: string | null; orphan: boolean;
  role: string | null; role_text: string | null; strategy: string | null; strategy_name: string | null;
  trade_status: string | null; ip?: string | null;
};
export type ReconRow = { product: string; app: number; delta: number; diff: number; status: string; settling: boolean;
  held: number; unheld: number; unmanaged: number; orphan_orders: number; unprotected_trades: number;
  desks: { desk: string; title: string; net: number; trades: number }[]; app_trades: number; in_flight: number;
  gap_seen_at?: number };
export type DeskState = { mode: string; since: number | null; errors_in_row: number; last_error: string | null;
  switched_off: string | null; last_cycle_at: number | null; title: string; products: string[]; picks_n: number };
export type Ticker = { mark: number | null; last: number | null; funding_rate: number | null; cv: number | null; at: number };
export type Runner = { enabled: boolean; started_at: number | null; passes: number; last_pass_at: number | null;
  last_pass_s: number | null; last_error: string | null; last_error_at: number | null; loop_s: number };
export type Live = { at: number; account: Account; positions: Position[]; orders: OpenOrder[]; recon: ReconRow[];
  desks: Record<string, DeskState>; tickers: Record<string, Ticker>; fresh: Record<string, Fresh>; configured: boolean;
  runner: Runner };

export type Period = { from: string; to: string; net: number | null; net_partial: boolean; days_unavailable: number;
  realised: number; fees: number; gst: number; funding: number; funding_paid: number; funding_received: number;
  other: number; unreal_change: number; realised_net: number; flows: number; ret_pct: number | null; ret_basis: string };
export type Answer = { q: string; a: string; status: "ok" | "warn" | "bad" | "unknown"; detail: string | null; tone: string | null };
export type Overall = { status: string; light: string; text: string; connection: string; execution: string;
  reasons: string[]; note: string };
export type Overview = {
  at: number; today: string; account: Account; periods: Record<"today" | "yesterday" | "week" | "month" | "lifetime", Period>;
  lifetime: { return_pct_twr: number | null; max_dd: number | null; max_dd_pct: number | null; fees: number | null;
    funding: number | null; gst: number | null; net_total: number | null; costs: number | null; unavailable_days: number };
  first_day: string | null; open_pnl: number | null;
  activity: { open_positions: number; open_orders: number; entered_today: number; closed_today: number; wins: number;
    losses: number; win_rate: number | null; active_strategies: number; rejected_today: number; failed_today: number;
    mismatches: number; unmanaged_products: number; unmanaged_contracts: number; outside_orders_24h: number };
  answers: Answer[]; health: Overall; alerts_active: Record<string, number> | null; fresh: Record<string, Fresh>;
  copied_to: number | null; data_at: number; currency: { inr_rate: number | null; source: string | null };
};

export type OrderFill = { id: string; at: number; size: number; price: string; fee: string | null; role: string | null;
  pos_after: number | null };
export type HistOrder = { id: string; cid: string | null; kind: string; role: string | null; role_text: string | null;
  desk: string | null; desk_title: string | null; trade_id: string | null; strategy: string | null; strategy_name: string | null;
  product: string; side: string; otype: string; stype: string | null; size: number; filled: number; unfilled: number;
  limit_px: string | null; stop_px: string | null; avg: string | null; trig: string | null; tif: string | null;
  reduce_only: boolean; state: string; cancel: string | null; created: number; updated: number | null; fee: string | null;
  source: string; delta_pnl: string | null; delta_net_pnl: string | null; slippage_bps: number | null;
  slippage_ref: string | null; latency_s: number | null; fills: OrderFill[] };
export type FailedOrder = { desk: string; trade_id: string; strategy: string | null; product: string | null; side: number;
  contracts: number; status: string; reason: string; at: number; entry_order: { id: string | null } | null;
  plan: { price?: number; contracts?: number; margin_usd?: number; risk_usd?: number } | null };
export type FillRow = { id: string; at: number; product: string; side: string; size: number; price: string; fee: string | null;
  fee_ex_gst: string | null; liquidity: string | null; order_id: string | null; cid: string | null; kind: string;
  kind_text: string; role: string | null; role_text: string | null; desk: string | null; trade_id: string | null;
  strategy: string | null; source: string; otype: string | null; pos_after: number | null; liq_after: string | null;
  partial: boolean | null };
export type TradeRow = {
  kind: string; key: string; id: string; desk: string; desk_title: string; strategy: string; strategy_name: string | null;
  mkt: string; product: string; side: number; direction: string; contracts: number; status: string;
  entry_px: number | null; exit_px: number | null; entry_at: number | null; exit_at: number | null; held_s: number | null;
  exit_reason: string | null; how: string; basis: string; source: string; gross: number | null; entry_fee: number | null;
  exit_fee: number | null; gst: number | null; fees: number | null; funding_est: number | null; costs: number | null;
  net: number | null; net_after_funding: number | null; app_net: number | null; diff_vs_app: number | null;
  unrealised: number | null; margin: number | null; ret_pct: number | null; r: number | null; rr_planned: number | null;
  stop: number | null; target: number | null; slippage_usd: number | null; slippage_bps: number | null;
  plan_px: number | null; signal_at: number | null; decided_at: number | null; entry_order: string | null;
  mfe: number | null; mae: number | null; own_fills: number; day_closed: string | null; day_opened: string | null;
};
export type OtherRow = { kind: string; kind_text: string; id: string; product: string; side: string; direction: string;
  contracts: number; fees: number; entry_at: number; exit_at: number; source: string; role: string | null; fills: number;
  pos_before: number | null; pos_after: number | null; price: number | null };
export type Trades = { from: string; to: string; trades: TradeRow[]; n: number; other: OtherRow[];
  totals: { closed: number; open: number; confirmed: number; estimated: number; net_confirmed: number; net_estimated: number;
    app_net: number; fees: number; funding_est: number; other_orders: number; other_fees: number };
  method: Record<string, string>; at: number; earliest_fill: number | null };

export type SeriesDay = { day: string; net: number | null; cum: number; dd: number; dd_pct: number | null; twr_pct?: number | null;
  ret_pct: number | null; realised_net: number | null; realised: number | null; unreal_change: number | null;
  gross: number | null; fees: number | null; funding: number | null; other: number | null; equity_end: number | null;
  balance_end: number | null; fills: number; available: boolean; why_missing: string | null };
export type Agg = { trades: number; net: number; wins: number; losses: number; win_pct: number | null; gross: number;
  fees: number; funding_est: number; app_net: number; estimated: number };
export type Analytics = {
  from: string; to: string; at: number; series: SeriesDay[]; metrics: Record<string, number | null | boolean>;
  help: Record<string, string>; method: Record<string, string>;
  weeks: { week: string; net: number; days: number }[]; months: { month: string; net: number; days: number }[];
  by_product: { product: string; realised: number; fees: number; funding: number; other: number; unreal_change: number;
    net: number; realised_net: number; volume: number; fills: number }[];
  by_strategy: (Agg & { desk: string; desk_title: string; strategy: string; product: string })[];
  by_desk: (Agg & { desk: string; desk_title: string })[]; by_side: (Agg & { side: string })[];
  by_hour: (Agg & { hour: number })[]; by_weekday_trades: (Agg & { weekday: number })[];
  by_weekday_days: { weekday: number; days: number; net: number; avg: number | null }[];
  realised_vs_unrealised: { realised_net: number; unreal_change: number; open_now: number };
  gross_vs_net: { gross: number; net: number; trades_gross: number; trades_net: number };
  costs: { fees: number; gst: number; fees_ex_gst: number; funding_paid: number; funding_received: number; other_trading: number };
  closed_trades: number; coverage: { first_day: string | null; days_unavailable: string[] };
};
export type StratRow = { key: string; desk: string; desk_title: string; strategy: string; strategy_name: string | null; mkt: string;
  product: string | null; picked: boolean; status: string; desk_mode: string; contracts_open: number; contracts_traded: number;
  margin_open: number; margin_peak: number; trades: number; open: number; closed: number; wins: number; losses: number;
  win_pct: number | null; gross: number; fees: number; funding_est: number; net: number; net_after_funding: number;
  unrealised: number; total: number; app_net: number; ret_pct: number | null; days: number; avg_day: number | null;
  avg_day_ret_pct: number | null; pf: number | null; max_dd: number; exec_rate: number | null; sent: number; filled: number;
  rejected: number; skipped: number; slippage_bps: number | null; estimated: number; recon: string | null; rank: number };
export type Strategies = { from: string | null; to: string | null; strategies: StratRow[]; at: number; method: Record<string, string>;
  account_vs_strategies: { account_realised_net: number; strategies_net: number; strategies_funding_est: number;
    difference: number; explained_by: string } };
export type StratDetail = { row: StratRow; trades: TradeRow[]; curve: { day: string; net: number; cum: number }[];
  switch_log: { key: string; at: number; from: { contracts?: number; on?: boolean }; to: { contracts?: number; on?: boolean } }[];
  at: number };
export type TEvent = { id: string; at: number; when: string; kind: string; group: string; severity: string; title: string;
  detail: string | null; product: string | null; desk: string | null; desk_title: string | null; strategy: string | null;
  trade_key: string | null; order_id: string | null; fill_id: string | null; source: string | null;
  data: Record<string, unknown> | null };
export type Timeline = { events: TEvent[]; matched: number; total: number; counts: Record<string, number>;
  groups: Record<string, string>; more: boolean; next_before: number | null; orders_read: number; orders_capped?: boolean;
  copied_to: number | null; from_day: string; to_day: string };
export type TraceStep = { at: number | null; when: string; what: string; detail: string | null;
  evidence: Record<string, unknown> | null; kind: string };
export type Trace = { desk: string; desk_title: string; trade_id: string; record: Record<string, unknown>; row: TradeRow;
  steps: TraceStep[]; orders: Record<string, unknown>[]; fills: Record<string, unknown>[];
  ledger: { id: string; at: number; type: string; kind_text: string; amount: string; balance: string | null; gst: string | null }[];
  latency: Record<string, number | null>; extremes: Record<string, unknown> | null; client_order_id_base: string;
  how_closed: string | null };
export type Step = { at: number; when: string; delta: number; cause: string; cause_text: string; fill_id: string | null;
  order_id: string | null; side: string | null; size: number | null; price: string | null; cid: string | null;
  source: string | null; role: string | null; desk?: string | null; trade_id?: string | null; strategy?: string | null };
export type Episode = { product: string; start: number; end: number | null; ongoing: boolean; duration_s: number;
  max_gap: number; gap: number; from_before_history: boolean; steps: Step[]; steps_n: number; verdict: string;
  confidence: string; by_cause: Record<string, number>;
  outside_orders: { order_id: string; side: string; at: number; when: string; size: number; fills: number; price: string | null;
    order_type: string | null; source: string }[];
  sources: string[]; exposure_usd?: number | null;
  affected?: { desk: string; trade_id: string; strategy: string | null; side: number; contracts: number; opened_at: number | null }[];
  affected_n?: number; unheld?: number; unmanaged?: number; consequence?: string | null; action?: string | null;
  live_diff?: number | null; catching_up?: boolean };
export type Detection = { kind: string; severity: string; at: number; product?: string | null; desk?: string | null;
  trade_id?: string | null; strategy?: string | null; title: string; detail?: string | null; impact_usd?: number | null };
export type OutsideOrder = { order_id: string; product: string; side: string; size: number; at: number; fills: number;
  fee: number | null; source: string; order_type: string | null; reduce_only: boolean; last_at: number; price: number | null };
export type Coverage = Record<string, { what: string; rows: number; earliest: number | null; newest: number | null;
  complete: boolean; last_ok: number | null; last_err: string | null; last_err_at: number | null; holes: number }>;
export type Recon = { current: Episode[]; history: Episode[]; history_n: number; gap_at_history_start: Record<string, number>;
  cut: number | null; detections: Detection[]; outside: OutsideOrder[]; fills_from: number | null; fills_n: number;
  now: ReconRow[]; coverage: Coverage; copied_to: number | null; at: number; configured: boolean };
export type LedgerRow = { id: string; at: number; type: string; kind: string; kind_text: string; amount: string;
  balance: string | null; asset: string; product: string | null; fill: string | null; gst: string | null; in_pnl: boolean };
export type Ledger = { from: string; to: string; n: number; more: boolean; next_before: number | null; rows: LedgerRow[];
  summary: { asset: string; opening: number | null; closing: number | null; credits: number; debits: number; net: number;
    n: number; trading_pnl: number; excluded_from_pnl: number; first_tx_at: number | null; last_tx_at: number | null;
    checks: { opening_plus_net: number | null; matches_closing: boolean; chain_breaks: { id: string; at: number }[];
      chain_breaks_n: number; equals_net: boolean };
    by_type: { type: string; kind: string; credits: number; debits: number; net: number; n: number }[];
    by_kind: { kind: string; label: string; amount: number; in_pnl: boolean }[] };
  reconciliation: { check: string; ok: boolean; detail: string }[]; kinds: Record<string, string>; earliest: number | null;
  at: number };
export type Check = { key: string; group: string; label: string; status: string; light: string; value: string | null;
  detail: string | null; at: number | null };
export type Health = { at: number; overall: Overall; checks: Check[]; alerts_active: Record<string, number> | null;
  api: { ok: number; failed: number; rate_limited: number; last_ok_at: number | null; last_fail_at: number | null;
    last_fail: string | null; since: number; last_429_at: number | null } | null;
  coverage: Coverage; runner: Runner };
export type Alert = { id: string; key: string; severity: string; kind: string; title: string; product: string | null;
  desk: string | null; strategy: string | null; description: string | null; evidence: Record<string, unknown> | null;
  impact: string | null; action: string | null; first_seen: number; last_seen: number | null; resolved_at: number | null;
  status: string; count: number; light: string; src?: string };
export type Alerts = { alerts: Alert[]; n: number; active: Record<string, number> };

// ── polling ──────────────────────────────────────────────────────────────────────────────────────────────────────

export type Poll<T> = { data: T | null; err: string | null; at: number | null; loading: boolean; changing: boolean;
  missing: boolean; reload: () => void };
/** The tab's refresh button (bump: every poll reads again now) and its pause (no poll repeats until resumed). */
export const PollCtx = createContext<{ paused: boolean; bump: number }>({ paused: false, bump: 0 });

/** GET `path` now and then every `ms` (0: once). null pauses. A refetch keeps the last answer on screen (and its time)
 *  until the new one arrives; an error keeps it too, marked. `missing`: the server answers 404 Not Found for the route
 *  (the tracker's server part is not deployed yet). */
export function usePoll<T>(path: string | null, ms: number): Poll<T> {
  const [data, setData] = useState<T | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [at, setAt] = useState<number | null>(null);
  const [loading, setLoading] = useState(false);
  const [changing, setChanging] = useState(false);
  const [missing, setMissing] = useState(false);
  const [tick, setTick] = useState(0);
  const shown = useRef<string | null>(null);
  const { paused, bump } = useContext(PollCtx);
  useEffect(() => {
    if (!path) return;
    let alive = true;
    let timer: ReturnType<typeof setTimeout> | null = null;
    const first = shown.current !== path;
    if (first) {
      setChanging(true);
      if (shown.current === null) setLoading(true);
    }
    const run = async () => {
      try {
        const d = (await apiFetch(path)) as T;
        if (!alive) return;
        shown.current = path;
        setData(d);
        setErr(null);
        setMissing(false);
        setAt(Date.now() / 1000);
      } catch (e) {
        if (!alive) return;
        const m = e instanceof Error ? e.message : "could not be read";
        setMissing(m === "Not Found");
        setErr(m === "Request failed: 503" ? "The server could not read Delta or its database just now (503)." : m);
      } finally {
        if (alive) {
          setLoading(false);
          setChanging(false);
          if (ms > 0 && !paused) timer = setTimeout(run, ms);
        }
      }
    };
    run();
    return () => {
      alive = false;
      if (timer) clearTimeout(timer);
    };
  }, [path, ms, tick, bump, paused]);
  const reload = useCallback(() => setTick((x) => x + 1), []);
  return { data, err, at, loading, changing, missing, reload };
}

/** "now" in seconds, ticking every `ms` (for "3 s ago" and running durations). */
export function useNow(ms = 1000): number {
  const [now, setNow] = useState(() => Date.now() / 1000);
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now() / 1000), ms);
    return () => clearInterval(t);
  }, [ms]);
  return now;
}

/** A query string from the set values only. */
export function qs(o: Record<string, string | number | boolean | null | undefined>): string {
  const p = Object.entries(o).filter(([, v]) => v !== null && v !== undefined && v !== "");
  return p.length ? `?${p.map(([k, v]) => `${encodeURIComponent(k)}=${encodeURIComponent(String(v))}`).join("&")}` : "";
}

// ── money: USD or INR at Delta's own rate ────────────────────────────────────────────────────────────────────────

export type Cur = "USD" | "INR";
export const CurCtx = createContext<{ cur: Cur; rate: number | null }>({ cur: "USD", rate: null });
export type Money = { inr: boolean; sym: string; conv: (v: number) => number;
  fmt: (v: number | null | undefined, o?: { signed?: boolean; dp?: number }) => string;
  axis: (v: number) => string };

const MINUS = "−";
export function makeMoney(cur: Cur, rate: number | null): Money {
  const inr = cur === "INR" && !!rate;
  const conv = (v: number) => (inr ? v * (rate as number) : v);
  const sym = inr ? "₹" : "$";
  const loc = inr ? "en-IN" : "en-US";
  const fmt = (v: number | null | undefined, o?: { signed?: boolean; dp?: number }) => {
    if (v === null || v === undefined || Number.isNaN(v)) return "—";
    const x = conv(v);
    const a = Math.abs(x);
    const dp = o?.dp ?? (a === 0 || a >= 1 ? 2 : a >= 0.01 ? 4 : 6);
    const body = a.toLocaleString(loc, { minimumFractionDigits: Math.min(dp, 2), maximumFractionDigits: dp });
    const sign = o?.signed ? (x > 0 ? "+" : x < 0 ? MINUS : "") : x < 0 ? MINUS : "";
    return `${sign}${sym}${body}`;
  };
  const axis = (v: number) => {
    const x = conv(v);
    const a = Math.abs(x);
    const s = a >= 1e5 && inr ? `${(a / 1e5).toFixed(a >= 1e6 ? 0 : 1)}L` : a >= 1000 ? `${(a / 1000).toFixed(a >= 1e4 ? 0 : 1)}K`
      : a >= 10 ? a.toFixed(0) : a >= 1 ? a.toFixed(1) : a === 0 ? "0" : a.toFixed(a >= 0.1 ? 2 : 3);
    return `${x < 0 ? MINUS : ""}${sym}${s}`;
  };
  return { inr, sym, conv, fmt, axis };
}
export function useMoney(): Money {
  const { cur, rate } = useContext(CurCtx);
  return useMemo(() => makeMoney(cur, rate), [cur, rate]);
}

// ── numbers and times (IST) ──────────────────────────────────────────────────────────────────────────────────────

export const n2 = (v: number | null | undefined, d = 2) => (v === null || v === undefined || Number.isNaN(v) ? "—" : v.toFixed(d));
export const signed = (v: number | null | undefined) => (v === null || v === undefined ? "—" : v > 0 ? `+${v}` : v < 0 ? `${MINUS}${-v}` : "0");
export const pct = (v: number | null | undefined, d = 2, sign = true) =>
  v === null || v === undefined || Number.isNaN(v) ? "—"
    : `${sign && v > 0 ? "+" : v < 0 ? MINUS : ""}${Math.abs(v).toFixed(d)}%`;
export const price = (v: number | string | null | undefined) => {
  if (v === null || v === undefined || v === "") return "—";
  const x = Number(v);
  return Number.isNaN(x) ? String(v) : x.toLocaleString("en-US", { maximumFractionDigits: x >= 1000 ? 2 : 4 });
};
export const tone = (v: number | null | undefined) => (!v ? "" : v > 0 ? "up" : "down");
const TZ = "Asia/Kolkata";
export const tIST = (t: number | null | undefined) => (!t ? "—" : new Date(t * 1000).toLocaleString("en-IN", { timeZone: TZ,
  day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }));
export const dIST = (t: number | null | undefined) => (!t ? "—" : new Date(t * 1000).toLocaleDateString("en-IN", { timeZone: TZ,
  day: "2-digit", month: "short", year: "numeric" }));
export const dayText = (d: string | null | undefined) => (!d ? "—" : new Date(`${d}T12:00:00+05:30`).toLocaleDateString("en-IN",
  { timeZone: TZ, day: "2-digit", month: "short", year: "numeric" }));
export const ago = (t: number | null | undefined, now: number) => {
  if (!t) return "never";
  const s = Math.max(0, Math.round(now - t));
  return s < 90 ? `${s} s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : s < 172800 ? `${(s / 3600).toFixed(1)} h ago`
    : `${Math.round(s / 86400)} days ago`;
};
export const dur = (s: number | null | undefined) => {
  if (s === null || s === undefined) return "—";
  const a = Math.max(0, Math.round(s));
  if (a < 90) return `${a} s`;
  if (a < 5400) return `${Math.round(a / 60)} min`;
  if (a < 172800) return `${Math.floor(a / 3600)} h ${Math.round((a % 3600) / 60)} min`;
  return `${(a / 86400).toFixed(1)} days`;
};
export const istDay = (t: number) => new Date((t + 19800) * 1000).toISOString().slice(0, 10);
export const addDays = (d: string, n: number) => {
  const x = new Date(`${d}T00:00:00Z`);
  x.setUTCDate(x.getUTCDate() + n);
  return x.toISOString().slice(0, 10);
};
const addMonths = (d: string, n: number) => {
  const x = new Date(`${d}T00:00:00Z`);
  const day = x.getUTCDate();
  x.setUTCDate(1);
  x.setUTCMonth(x.getUTCMonth() + n);
  const last = new Date(Date.UTC(x.getUTCFullYear(), x.getUTCMonth() + 1, 0)).getUTCDate();
  x.setUTCDate(Math.min(day, last));
  return x.toISOString().slice(0, 10);
};

// ── date ranges (IST) ────────────────────────────────────────────────────────────────────────────────────────────

export type Preset = "today" | "yesterday" | "d7" | "d15" | "d30" | "week" | "month" | "last_month" | "m3" | "m6" | "fy"
  | "all" | "custom";
export const PRESETS: { key: Preset; label: string }[] = [
  { key: "today", label: "Today" }, { key: "yesterday", label: "Yesterday" }, { key: "d7", label: "Last 7 days" },
  { key: "d15", label: "Last 15 days" }, { key: "d30", label: "Last 30 days" }, { key: "week", label: "This week" },
  { key: "month", label: "This month" }, { key: "last_month", label: "Last month" }, { key: "m3", label: "Last 3 months" },
  { key: "m6", label: "Last 6 months" }, { key: "fy", label: "This financial year" }, { key: "all", label: "All time" },
  { key: "custom", label: "Custom range" },
];
export const ALL_FROM = "2024-01-01";
export type Range = { preset: Preset; from: string; to: string };
/** The IST days of a preset, `today` being today's IST date. Weeks start on Monday; the financial year on 1 April. */
export function presetRange(p: Preset, today: string, custom?: { from: string; to: string }): Range {
  const wd = (new Date(`${today}T00:00:00Z`).getUTCDay() + 6) % 7;
  const m0 = `${today.slice(0, 8)}01`;
  const y = Number(today.slice(0, 4));
  const fy0 = Number(today.slice(5, 7)) >= 4 ? `${y}-04-01` : `${y - 1}-04-01`;
  const r = (from: string, to = today): Range => ({ preset: p, from, to });
  switch (p) {
    case "today": return r(today);
    case "yesterday": return r(addDays(today, -1), addDays(today, -1));
    case "d7": return r(addDays(today, -6));
    case "d15": return r(addDays(today, -14));
    case "d30": return r(addDays(today, -29));
    case "week": return r(addDays(today, -wd));
    case "month": return r(m0);
    case "last_month": { const lm = addMonths(m0, -1); return r(lm, addDays(m0, -1)); }
    case "m3": return r(addDays(addMonths(today, -3), 1));
    case "m6": return r(addDays(addMonths(today, -6), 1));
    case "fy": return r(fy0);
    case "all": return r(ALL_FROM);
    default: return { preset: "custom", from: custom?.from || addDays(today, -29), to: custom?.to || today };
  }
}
export const rangeText = (r: Range) => (r.from === r.to ? dayText(r.from)
  : r.preset === "all" ? `All time (to ${dayText(r.to)})` : `${dayText(r.from)} – ${dayText(r.to)}`);

// ── export: CSV and Excel (.xlsx, written here: no library) ──────────────────────────────────────────────────────

export type Cell = string | number | boolean | null | undefined;
function save(name: string, mime: string, data: BlobPart) {
  const url = URL.createObjectURL(new Blob([data], { type: mime }));
  const a = document.createElement("a");
  a.href = url;
  a.download = name;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 2000);
}
export function exportCsv(name: string, head: string[], rows: Cell[][]) {
  const esc = (v: Cell) => {
    if (v === null || v === undefined) return "";
    const s = String(v);
    return /[",\n\r]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
  };
  const text = [head, ...rows].map((r) => r.map(esc).join(",")).join("\r\n");
  save(`${name}.csv`, "text/csv;charset=utf-8", "﻿" + text);
}
const CRC = (() => {
  const t = new Uint32Array(256);
  for (let n = 0; n < 256; n++) {
    let c = n;
    for (let k = 0; k < 8; k++) c = c & 1 ? 0xedb88320 ^ (c >>> 1) : c >>> 1;
    t[n] = c >>> 0;
  }
  return t;
})();
function crc32(b: Uint8Array) {
  let c = 0xffffffff;
  for (let i = 0; i < b.length; i++) c = CRC[(c ^ b[i]) & 0xff] ^ (c >>> 8);
  return (c ^ 0xffffffff) >>> 0;
}
/** A zip of the files, stored (no compression): enough for an .xlsx. */
function zip(files: { name: string; data: Uint8Array }[]): Uint8Array {
  const enc = new TextEncoder();
  const parts: Uint8Array[] = [];
  const central: Uint8Array[] = [];
  let offset = 0;
  for (const f of files) {
    const name = enc.encode(f.name);
    const crc = crc32(f.data);
    const local = new Uint8Array(30 + name.length);
    const v = new DataView(local.buffer);
    v.setUint32(0, 0x04034b50, true); v.setUint16(4, 20, true); v.setUint16(6, 0x0800, true); v.setUint16(8, 0, true);
    v.setUint16(10, 0, true); v.setUint16(12, 0x21, true); v.setUint32(14, crc, true);
    v.setUint32(18, f.data.length, true); v.setUint32(22, f.data.length, true); v.setUint16(26, name.length, true);
    v.setUint16(28, 0, true);
    local.set(name, 30);
    const cen = new Uint8Array(46 + name.length);
    const w = new DataView(cen.buffer);
    w.setUint32(0, 0x02014b50, true); w.setUint16(4, 20, true); w.setUint16(6, 20, true); w.setUint16(8, 0x0800, true);
    w.setUint16(10, 0, true); w.setUint16(12, 0, true); w.setUint16(14, 0x21, true); w.setUint32(16, crc, true);
    w.setUint32(20, f.data.length, true); w.setUint32(24, f.data.length, true); w.setUint16(28, name.length, true);
    w.setUint16(30, 0, true); w.setUint16(32, 0, true); w.setUint16(34, 0, true); w.setUint16(36, 0, true);
    w.setUint32(38, 0, true); w.setUint32(42, offset, true);
    cen.set(name, 46);
    parts.push(local, f.data);
    central.push(cen);
    offset += local.length + f.data.length;
  }
  const cenSize = central.reduce((a, c) => a + c.length, 0);
  const end = new Uint8Array(22);
  const e = new DataView(end.buffer);
  e.setUint32(0, 0x06054b50, true); e.setUint16(8, files.length, true); e.setUint16(10, files.length, true);
  e.setUint32(12, cenSize, true); e.setUint32(16, offset, true);
  const all = [...parts, ...central, end];
  const out = new Uint8Array(all.reduce((a, c) => a + c.length, 0));
  let p = 0;
  for (const c of all) { out.set(c, p); p += c.length; }
  return out;
}
const xmlEsc = (s: string) => s.replace(/&/g, "&amp;").replace(/</g, "&lt;").replace(/>/g, "&gt;").replace(/"/g, "&quot;")
  // eslint-disable-next-line no-control-regex
  .replace(/[\u0000-\u0008\u000b\u000c\u000e-\u001f]/g, "");
const colName = (i: number) => { let s = ""; let n = i + 1; while (n) { const m = (n - 1) % 26; s = String.fromCharCode(65 + m) + s; n = Math.floor((n - 1) / 26); } return s; };
export function exportXlsx(name: string, sheet: string, head: string[], rows: Cell[][]) {
  const enc = new TextEncoder();
  const cell = (v: Cell, r: number, c: number) => {
    const ref = `${colName(c)}${r + 1}`;
    if (v === null || v === undefined || v === "") return "";
    if (typeof v === "number" && Number.isFinite(v)) return `<c r="${ref}"><v>${v}</v></c>`;
    if (typeof v === "boolean") return `<c r="${ref}" t="b"><v>${v ? 1 : 0}</v></c>`;
    return `<c r="${ref}" t="inlineStr"${r === 0 ? ' s="1"' : ""}><is><t xml:space="preserve">${xmlEsc(String(v))}</t></is></c>`;
  };
  const body = [head, ...rows].map((r, i) => `<row r="${i + 1}">${r.map((v, j) => cell(v, i, j)).join("")}</row>`).join("");
  const sheetXml = `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews><sheetData>${body}</sheetData></worksheet>`;
  const files = [
    { name: "[Content_Types].xml", data: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/><Override PartName="/xl/worksheets/sheet1.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/><Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/></Types>` },
    { name: "_rels/.rels", data: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="xl/workbook.xml"/></Relationships>` },
    { name: "xl/workbook.xml", data: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets><sheet name="${xmlEsc(sheet.slice(0, 31) || "Sheet1")}" sheetId="1" r:id="rId1"/></sheets></workbook>` },
    { name: "xl/_rels/workbook.xml.rels", data: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/worksheet" Target="worksheets/sheet1.xml"/><Relationship Id="rId2" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/styles" Target="styles.xml"/></Relationships>` },
    { name: "xl/styles.xml", data: `<?xml version="1.0" encoding="UTF-8" standalone="yes"?><styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts><fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills><borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders><cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs><cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs></styleSheet>` },
    { name: "xl/worksheets/sheet1.xml", data: sheetXml },
  ].map((f) => ({ name: f.name, data: enc.encode(f.data) }));
  save(`${name}.xlsx`, "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet", zip(files) as BlobPart);
}

// ── words ────────────────────────────────────────────────────────────────────────────────────────────────────────

/** The five status lights of the App vs Delta tab (and the same lights for a section's freshness). */
export const LIGHT: Record<string, { dot: string; word: string; cls: string }> = {
  matched: { dot: "🟢", word: "Matched", cls: "ok" },
  pending: { dot: "🟡", word: "Pending", cls: "warn" },
  partial: { dot: "🟠", word: "Partially matched", cls: "att" },
  mismatch: { dot: "🔴", word: "Mismatch", cls: "bad" },
  stale: { dot: "⚪", word: "Insufficient or stale data", cls: "unk" },
};
export const HEALTH_LIGHT: Record<string, { dot: string; word: string; cls: string }> = {
  healthy: { dot: "🟢", word: "Healthy", cls: "ok" }, degraded: { dot: "🟡", word: "Degraded", cls: "warn" },
  attention: { dot: "🟠", word: "Attention required", cls: "att" }, critical: { dot: "🔴", word: "Critical", cls: "bad" },
  unknown: { dot: "⚪", word: "Unknown", cls: "unk" },
};
export const SEVERITY: Record<string, { dot: string; word: string; cls: string }> = {
  critical: { dot: "🔴", word: "Critical", cls: "bad" }, warning: { dot: "🟡", word: "Warning", cls: "warn" },
  info: { dot: "🔵", word: "Info", cls: "info" },
};
export const CONFIDENCE: Record<string, { word: string; cls: string }> = {
  confirmed: { word: "Cause confirmed by Delta's records", cls: "ok" },
  partial: { word: "Cause partly established", cls: "att" },
  unresolved: { word: "Unresolved — insufficient evidence", cls: "unk" },
};
export const sideText = (s: number | string | null | undefined) =>
  typeof s === "string" ? (s === "buy" ? "Buy" : s === "sell" ? "Sell" : s) : s === null || s === undefined ? "—" : s > 0 ? "Long" : "Short";
export const desc = (o: { strategy?: string | null; strategy_name?: string | null }) =>
  o.strategy ? (o.strategy_name ? `${o.strategy} · ${o.strategy_name}` : o.strategy) : "—";
