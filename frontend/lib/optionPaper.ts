// Indian Market Option Live Trading > Paper Trades (16 Dec 2026): the data layer of /option-paper-trading. PAPER MONEY.
// Read only: /api/option-paper (backend app/api/routes/option_paper.py, services/option_paper_engine.py) trades every
// strategy of the live desk that BUYS options by itself, 1 lot a trade, each on its own Rs 50,000 paper account. There is no POST: nothing
// here can switch a strategy, size it or send an order.
import { apiFetch } from "./api";

export const OP = "/api/option-paper";

export interface PaperDay { date: string; pnl: number }

export interface PaperAccount {
  book: string;
  acct: string;
  mkt: string;
  name: string;
  channel: string;
  kind: "index" | "contract";
  underlying: string;
  market_label: string;
  start_cash: number;
  lots: number;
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
  by_day: PaperDay[];
}

export interface PaperPosition {
  id: string;
  book: string;
  acct: string;
  mkt: string;
  strategy_name: string;
  status: "OPEN" | "CLOSED";
  leg: "BUY";
  tradingsymbol: string;
  underlying: string;
  expiry: string;
  strike: number;
  option_type: string;
  lots: number;
  qty: number;
  entry_price: number;
  exit_price: number | null;
  ltp: number | null;
  index_ltp: number | null;
  premium: number;
  unrealized_pnl: number | null;
  gross_pnl: number | null;
  fees: number | null;
  realized_pnl: number | null;
  exit_reason: string | null;
  exit_estimated: boolean | null;
  paper: { sym: string; side: number; entry: number; stop: number; target: number | null; setup?: string };
  opened_at: string | null;
  closed_at: string | null;
  opened_on: string;
  closed_on: string | null;
}

export interface PaperDecision {
  at: string;
  acct: string;
  book: string;
  decision: string;
  side: number;
  paper_sym: string;
  tradingsymbol?: string | null;
  price?: number | null;
}

export interface PaperSummary {
  desk: {
    paper_only: true;
    enabled: boolean;
    start_cash: number;
    lots: number;
    tick_s: number;
    session: [string, string];
    entry_cutoff: string;
    square_off: string;
    copy_window_min: number;
    skip_expiry_day: boolean;
    in_session: boolean;
    last_tick: string | null;
    last_notes: string[];
    /** the first day whose index trades carry the option price of their signal's own minute; null or missing: none do */
    signal_price_from?: string | null;
  };
  totals: {
    start: number; equity: number; net_pnl: number; unrealized: number; today_net: number; trades: number; wins: number;
    open: number; fees: number; return_pct: number | null; win_rate: number | null;
  };
  strategies: PaperAccount[];
  decisions: PaperDecision[];
  open_positions: PaperPosition[];
}

export const fetchPaperSummary = (): Promise<PaperSummary> => apiFetch(`${OP}/summary`);
export const fetchPaperClosed = (limit = 200, book?: string): Promise<{ positions: PaperPosition[] }> =>
  apiFetch(`${OP}/positions?status=closed&limit=${limit}${book ? `&book=${encodeURIComponent(book)}` : ""}`);
