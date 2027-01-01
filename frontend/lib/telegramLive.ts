// Telegram Live Trading Indian Option (1 Jan 2027, the owner's ask): the data layer of /telegram-live-trading. REAL MONEY.
// Every call goes to /api/telegram-live (backend app/api/routes/telegram_live.py, services/telegram_live_engine.py): the
// option-buying calls of public Telegram channels, sent as real option orders to Angel One. Its POSTs switch a channel on
// or off, set its lots and whether its own "sell now" messages are followed, close one position, or close them all.
import { apiFetch } from "./api";

export const TL = "/api/telegram-live";
export const CONFIRM = "REAL MONEY";

/** The four channels the owner named: shown while the server's part is not installed yet. */
export const CHANNELS: { channel: string; title: string }[] = [
  { channel: "MARKET_STOCK_OPTION", title: "Stock Market Learning" },
  { channel: "SMOC_Trading", title: "SHARE MARKET OPTION CALLS" },
  { channel: "Buls7", title: "STOCK EXPERT" },
  { channel: "OfficialHDFCSKY", title: "HDFC SKY" },
];

/** A channel's public page, and one post of it. Built here, never taken from a post. */
export const channelUrl = (channel: string) => `https://t.me/s/${encodeURIComponent(channel)}`;
export const postUrl = (channel: string, id: number) => `https://t.me/${encodeURIComponent(channel)}/${id}`;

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

/** The same channel's paper record in the Telegram signals module. */
export interface PaperRecord {
  trades: number;
  wins: number;
  win_rate: number | null;
  avg_pct: number | null;
  net_pnl: number | null;
  days: number;
  from: string | null;
  to: string | null;
  source: string | null;
}

export interface Channel {
  channel: string;
  title: string;
  url: string;
  about: string | null;
  stop_note: string | null;
  on: boolean;
  lots: number;
  max_lots: number;
  follow_exits: boolean;
  on_since: string | null;
  setting_updated_at: string | null;
  read: { ok: boolean | null; at: string | null; error: string | null; last_post_at: string | null; posts_today: number;
    calls_today: number };
  real: RealRecord;
  paper: PaperRecord | null;
}

/** One share of a position: so many lots, sold at this target. */
export interface Part {
  target: number | null;
  lots: number;
  qty: number;
  sold: boolean;
  price: number | null;
}

export interface Position {
  id: string;
  channel: string;
  channel_title: string;
  post_id: number;
  post_url: string;
  status: "PENDING" | "OPEN" | "CLOSED" | "VOID";
  leg: "BUY";
  tradingsymbol: string;
  exchange: string;
  underlying: string;
  expiry: string;
  strike: number;
  option_type: "CE" | "PE";
  lots: number;
  lot_size: number;
  qty: number;
  qty_open: number;
  call: { ek: "above" | "at"; entry: number[]; targets: number[]; stop: number | null; text: string | null };
  stop: number | null;
  stop_source: "call" | "channel" | "desk" | null;   // desk: the call gave none
  stop_note?: string | null;   // a new stop loss of the channel that was not taken, and why
  parts: Part[];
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
  exits: { at: string | null; qty: number; price: number | null; reason: string | null }[];
  ltp: number | null;
  ltp_at: string | null;
  unrealized_pnl: number | null;
  booked_pnl: number | null;
  gross_pnl: number | null;
  fees: number | null;
  realized_pnl: number | null;
  premium: number | null;
  void_reason: string | null;
  reconcile_status: string | null;
  reconcile_note: string | null;
  close_requested: boolean;
  posted_at: string | null;
  seen_at: string | null;
  opened_at: string | null;
  filled_at: string | null;
  closed_at: string | null;
  opened_on: string | null;
  closed_on: string | null;
}

export type CallStatus = "off" | "refused" | "waiting" | "ordered" | "missed" | "old";

export interface Call {
  id: string;
  channel: string;
  channel_title: string;
  post_id: number;
  post_url: string;
  posted_at: string | null;
  seen_at: string | null;
  text: string | null;
  status: CallStatus;
  reason: string | null;
  underlying: string | null;
  strike: number | null;
  option_type: "CE" | "PE" | null;
  expiry: string | null;       // the day; "2027-01" when the post names only the month and no contract is chosen yet
  tradingsymbol: string | null;
  ek: "above" | "at" | null;
  entry: number[] | null;
  targets: number[] | null;
  stop: number | null;
  notes: string[] | null;
  last_price: number | null;
  position_id: string | null;
}

export interface Summary {
  desk: {
    main_control_on: boolean | null;
    now_ist: string;
    session: [string, string];
    in_session: boolean;
    trading_day: boolean;
    entry_cutoff: string;
    square_off: string;
    exit_last: string;
    order_type: string;
    product: string;
    max_lots: number;
    max_above_pct: number;
    desk_stop_pct?: number;      // a call without a stop loss is sold this much below the buying price
    tick_s: number;
    read_on_s: number;
    read_off_s: number;
    angel_configured: boolean;
    last_tick: string | null;
    last_notes: string[];
    held: string[];
  };
  account: { ok: boolean; available: number; net: number; utilised?: number; m2m_realized?: number; m2m_unrealized?: number;
    error?: string; at: string };
  segments: { nse_fo: boolean | null; bse_fo: boolean | null; checked_at: string | null; error: string | null };
  contracts: { ok: boolean; day: string | null; loaded_at: string | null; count: number; error: string | null; note?: string | null };
  channels: Channel[];
  open_positions: Position[];
  calls: Call[];
  totals: { net_pnl: number; today_net: number; trades: number; wins: number; open: number; unrealized: number; on: number };
  warnings: string[];
}

export interface Day {
  date: string;
  trades: number;
  wins: number;
  net_pnl: number;
  fees: number;
  by_channel: Record<string, number>;
}

export interface OrderEvent {
  at: string;
  kind: string;
  channel?: string;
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
  on?: boolean | null;
  lots?: number | null;
  follow_exits?: boolean | null;
  reason?: string;
  price?: number | null;
  stop?: number | null;
  net?: number;
  note?: string;
  words?: string;              // the channel's own "book profit" or "exit"
  ok?: boolean;
}

export const fetchSummary = (): Promise<Summary> => apiFetch(`${TL}/summary`);
export const fetchClosed = (limit = 200): Promise<{ positions: Position[] }> => apiFetch(`${TL}/positions?status=closed&limit=${limit}`);
// limit: the most days, newest first (at most 400)
export const fetchDaily = (limit?: number): Promise<{ days: Day[] }> => apiFetch(`${TL}/daily${limit ? `?limit=${limit}` : ""}`);
export const fetchOrders = (limit = 100): Promise<{ orders: OrderEvent[] }> => apiFetch(`${TL}/orders?limit=${limit}`);

const post = (path: string, body: unknown) =>
  apiFetch(`${TL}${path}`, { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) });

/** Only switching ON carries the phrase the server asks for before it places real orders. */
export const setChannel = (channel: string, change: { on?: boolean; lots?: number; follow_exits?: boolean }) =>
  post("/channel", { channel, ...change, ...(change.on ? { confirm: CONFIRM } : {}) });
export const closePosition = (id: string) => post(`/positions/${encodeURIComponent(id)}/close`, {});
export const closeAll = () => post("/close-all", { confirm: CONFIRM, switch_off: true });
