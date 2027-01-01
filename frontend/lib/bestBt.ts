// Indian Market Option Live Trading > Best Backtested Strategies (20 Dec 2026): the data layer of /best-backtested. PAPER
// MONEY. Read only: /api/best-bt (backend app/api/routes/best_bt.py, services/best_bt_engine.py) trades the 63 option-buying
// strategies of the owner's 19 Dec backtest tables, the 15 versions of AX-03 added on 22 Dec, the ten range breakouts and the five
// first-10-points books of 24 Dec, the swapped 9:15-9:30 range and the 12 YouTube strategies (both live from 1 Jan 2027), by itself,
// 1 lot a trade (those five: 2), each on its own Rs 50,000 paper account. There is no POST: nothing here can switch, size or
// close a book, or send an order. Their backtest results: ./bestBtData.ts.
import { apiFetch } from "./api";

export const BB = "/api/best-bt";

export interface BbDay { date: string; pnl: number }

export interface BbBook {
  book: string;
  name: string;
  group: string;
  source: "premium" | "scalp" | "factory" | "native";
  family: "copy" | "vrun" | "scalp" | "native";
  src_key: string;
  spec: Record<string, unknown>;
  start_cash: number;
  lots: number;
  /** When this book first ran: the first 63 with the desk, tables I, J, K, L and M each on their own first day. */
  started_at?: string | null;
  equity: number;
  cash: number;
  net_pnl: number;
  unrealized: number;
  return_pct: number;
  trades: number;
  wins: number;
  win_rate: number | null;
  fees: number;
  days: number;
  today_net: number;
  today_trades: number;
  open: number;
  by_day: BbDay[];
}

export interface BbPosition {
  id: string;
  book: string;
  name: string;
  status: "OPEN" | "CLOSED";
  tradingsymbol: string;
  underlying: string;
  expiry: string;
  strike: number;
  option_type: string;
  lots: number;
  qty: number;
  entry_price: number;
  exit_price: number | null;
  /** The lot sold first (table L sells one lot at +10 and the other later), or the price of the half video 04 books at 1:1 (its exit is the average of the two; no quantity). */
  part_price?: number | null;
  part_qty?: number | null;
  ltp: number | null;
  index_ltp: number | null;
  premium: number;
  unrealized_pnl: number | null;
  gross_pnl: number | null;
  fees: number | null;
  realized_pnl: number | null;
  exit_reason: string | null;
  exit_estimated: boolean | null;
  exit_mode: string | null;
  src: string | null;
  src_key: string | null;
  src_sym: string | null;
  src_closed: boolean | null;
  contract_changed: boolean | null;
  rolls: number | null;
  opened_at: string | null;
  closed_at: string | null;
  opened_on: string;
  closed_on: string | null;
}

export interface BbDecision {
  at: string;
  book: string;
  name: string;
  decision: string;
  src_key: string | null;
  src_sym: string | null;
  tradingsymbol?: string | null;
  price?: number | null;
}

export interface BbFacts {
  under: string;
  prev_day: string;
  pc: number;
  rng: number;
  open: number | null;
  gap: number | null;
  exp0: boolean;
  exp1: boolean;
}

export interface BbSummary {
  desk: {
    paper_only: true;
    enabled: boolean;
    start_cash: number;
    lots: number;
    tick_s: number;
    books: number;
    session: [string, string];
    copy_window_min: number;
    in_session: boolean;
    last_tick: string | null;
    last_notes: string[];
    started_at: string | null;
  };
  groups: Record<string, string>;
  totals: {
    start: number; equity: number; net_pnl: number; unrealized: number; today_net: number; trades: number; wins: number;
    open: number; fees: number; return_pct: number | null; win_rate: number | null;
  };
  books: BbBook[];
  decisions: BbDecision[];
  facts: BbFacts[];
  open_positions: BbPosition[];
}

export const fetchBbSummary = (): Promise<BbSummary> => apiFetch(`${BB}/summary`);
export const fetchBbClosed = (limit = 200, book?: string): Promise<{ positions: BbPosition[] }> =>
  apiFetch(`${BB}/positions?status=closed&limit=${limit}${book ? `&book=${encodeURIComponent(book)}` : ""}`);
