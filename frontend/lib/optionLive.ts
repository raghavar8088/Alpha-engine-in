// Indian Market Option Live Trading (12 Dec 2026): the data layer of /option-live-trading. REAL MONEY.
// Every call goes to /api/option-live (backend app/api/routes/option_live.py, services/option_live_engine.py): paper
// strategies copied into real NFO option orders on Angel One, the desk's own ones and, since 1 Jan 2027, those added from
// the Premium Strategies page (components/DeltaAddPick.tsx). Its POSTs switch a strategy on or off, set its lots, take an
// added one off, close one position, or close them all.
import { apiFetch } from "./api";

export const OL = "/api/option-live";
export const CONFIRM = "REAL MONEY";

export interface LotCost {
  lot_size: number;
  underlying: string;
  spot: number;
  expiry: string;
  strike: number;
  ce: string;
  pe: string;
  ce_price: number | null;
  pe_price: number | null;
  premium_per_lot: number | null;
  what: string;
}

export interface RealRecord {
  trades: number;
  wins: number;
  win_rate: number | null;
  net_pnl: number;
  fees: number;
  capital: number;
  return_pct: number | null;
  days: number;
  today_net: number;
  today_trades: number;
  open: number;
  unrealized: number;
}

export interface PaperRecord {
  trades: number;
  wins: number;
  win_rate: number | null;
  net_pnl: number;
  days: number;
  typical_entry?: number;     // an added option buyer: the middle price its paper trades paid for an option
}

export interface Strategy {
  book: string;
  acct: string;
  mkt: string;
  name: string;
  channel: string;
  added: string;
  page?: boolean;             // added from the Premium Strategies page (it can be taken off again)
  kind: "index" | "contract";
  underlying: string;
  market_label: string;
  on: boolean;
  lots: number;
  max_lots: number;
  setting_updated_at: string | null;
  real: RealRecord;
  paper: PaperRecord | null;
  paper_source?: string;      // 14 Dec 2026: whose paper record (Premium Strategies, or the NIFTY 50 Option Scalping desk)
  cost: LotCost | null;
}

export interface Position {
  id: string;
  book: string;
  acct: string;
  mkt: string;
  strategy_name: string;
  status: "PENDING" | "OPEN" | "CLOSED" | "VOID";
  leg: "BUY" | "SELL";
  tradingsymbol: string;
  underlying: string;
  expiry: string;
  strike: number;
  option_type: "CE" | "PE";
  lots: number;
  lot_size: number;
  qty: number;
  qty_open: number;
  entry_price: number | null;
  entry_limit: number | null;
  entry_order_id: string | null;
  entry_state: string | null;
  entry_status: string | null;
  exit_price: number | null;
  exit_reason: string | null;
  exit_working: boolean;
  exit_attempts: number;
  last_exit_error: string | null;
  ltp: number | null;
  index_ltp: number | null;
  unrealized_pnl: number | null;
  gross_pnl: number | null;
  fees: number | null;
  realized_pnl: number | null;
  premium: number | null;
  paper: { sym: string; side: number; entry: number; stop: number | null; target: number | null; setup: string };
  paper_id: string;
  void_reason: string | null;
  reconcile_status: string | null;
  reconcile_note: string | null;
  close_requested: boolean;
  opened_at: string | null;
  filled_at: string | null;
  closed_at: string | null;
  opened_on: string | null;
  closed_on: string | null;
}

export interface Decision {
  at: string;
  book: string;
  acct: string;
  paper_sym: string;
  side: number;
  tradingsymbol: string | null;
  decision: string;
}

export interface Summary {
  desk: {
    main_control_on: boolean | null;
    now_ist: string;
    session: [string, string];
    in_session: boolean;
    entry_cutoff: string;
    square_off: string;
    exit_last: string;
    order_type: string;
    product: string;
    skip_expiry_day: boolean;
    copy_window_min: number;
    max_lots: number;
    angel_configured: boolean;
    last_tick: string | null;
    last_notes: string[];
    held: string[];
  };
  account: { ok: boolean; available: number; net: number; utilised?: number; m2m_realized?: number;
    m2m_unrealized?: number; error?: string; at: string };
  strategies: Strategy[];
  removed?: { book: string; acct: string; mkt: string; name: string | null; real: RealRecord }[];   // taken off, with real trades
  open_positions: Position[];
  decisions: Decision[];
  totals: { net_pnl: number; today_net: number; trades: number; wins: number; open: number; unrealized: number;
    on: number };
  warnings: string[];
  costs_at: string | null;
  costs_error: string | null;
}

export interface Day {
  date: string;
  trades: number;
  wins: number;
  net_pnl: number;
  fees: number;
  by_book: Record<string, number>;
}

export interface OrderEvent {
  at: string;
  kind: string;
  purpose?: string;
  position_id?: string;
  tradingsymbol?: string;
  side?: string;
  qty?: number;
  limit?: number | null;
  order_type?: string;
  state?: string;
  order_id?: string | null;
  tag?: string;
  error?: string | null;
  book?: string;
  on?: boolean | null;
  lots?: number | null;
  reason?: string;
  price?: number;
  net?: number;
  note?: string;
  ok?: boolean;
}

export const fetchSummary = (): Promise<Summary> => apiFetch(`${OL}/summary`);
export const fetchClosed = (limit = 200): Promise<{ positions: Position[] }> =>
  apiFetch(`${OL}/positions?status=closed&limit=${limit}`);
export const fetchVoid = (limit = 50): Promise<{ positions: Position[] }> =>
  apiFetch(`${OL}/positions?status=void&limit=${limit}`);
// limit: the most days, newest first (the route's default 120 when absent, at most 400)
export const fetchDaily = (limit?: number): Promise<{ days: Day[] }> => apiFetch(`${OL}/daily${limit ? `?limit=${limit}` : ""}`);
export const fetchOrders = (limit = 100): Promise<{ orders: OrderEvent[] }> => apiFetch(`${OL}/orders?limit=${limit}`);

const post = (path: string, body: unknown) =>
  apiFetch(`${OL}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

export const setStrategy = (book: string, change: { on?: boolean; lots?: number }) =>
  post("/strategy", { book, ...change, ...(change.on ? { confirm: CONFIRM } : {}) });
/** Take a strategy that was added from the Premium Strategies page off the desk: `ok` false comes with `why`. */
export const removeStrategy = async (book: string) => {
  const r = await post("/page-picks/remove", { key: book });
  if (!r?.ok) throw new Error(`${book.split("|")[0]} was not taken off: ${r?.why ?? "the server refused it"}.`);
};
export const closePosition = (id: string) => post(`/positions/${encodeURIComponent(id)}/close`, {});
export const closeAll = () => post("/close-all", { confirm: CONFIRM, switch_off: true });
