"use client";

// Real money on Delta Exchange India for Premium strategies (13 Nov 2026; two desks from 14 Nov). The backend is
// app/services/premium_live.py: each desk copies the paper desk's trades of its picks into real Delta orders at the
// owner's size (from 15 Nov one contract a trade, the smallest order, or $1 to $5 of risk picked here with the PIN;
// a $20 daily loss stop), with each trade's stop and target held on Delta. Both desks show on the Delta Exchange Live
// Trading module (16 Nov; the gold desk also on Premium Strategies, its original /api/premium-paper/live routes; the
// crypto desk at /api/premium-paper/live/desk/crypto). This page shows what a desk did and holds its switches.
// Live trading has one ON/OFF switch (14 Nov): OFF is instant, ON asks for one confirmation. A PIN is asked (for ON, the
// trade size and flatten) only when the server says one is required (pin_required); the owner chose none on 15 Nov.
// The view was redesigned on 16 Nov 2026 (status and controls first, then the numbers, open positions, the strategies,
// the trade log with filters, and the desk's notes folded away). LiveDelta - every request this page sends - is unchanged.
// 19 Nov 2026: each strategy's own paper side beside the real one (the server's paper view): "Paper now" (in a paper
// trade, its R now, or waiting) and "Paper so far" in the strategies table, with filters; a table of the strategies'
// latest paper trades with what the desk did with each (copied, skipped and why, not copied); no t under five trades.
// 24 Nov 2026 (evening): under each lots stepper, what those lots are worth now (the position's value and the margin it
// holds, in dollars and rupees), live as it changes; and the Premium Gold book's "Trade size and money" panel (lots or
// dollars of gold a trade per strategy, a lots-to-money ladder, the book's total).
// 21 Nov 2026: the strategies table shows each one's REAL-money results from the server (trades, win %, PF, t, net P&L,
// return % on the most margin it held at once, trading days, avg % a trading day, open now) in place of the record at
// the pick and the 2-year backtest; one value a cell, so the app-wide sorter sorts them as numbers. Above it, the desk's
// results (12 figures); below it, the desk day by day.
// 23 Nov 2026: the strategies table gains the server's Rank (expected net R a trade from the backtest, the paper record
// and the real copies; rows in rank order), the expected R and its chance of being positive, and each strategy's own
// controls: Trading ON/OFF (default ON) and Lots, the contracts a new trade takes (default 1, − and + then Save). OFF and
// lowering are instant; switching ON and raising ask once (the server needs the words REAL MONEY, which the page sends).
// An older server without them shows the values read-only.
// 23 Nov 2026 (later): a second sideways scrollbar ABOVE the strategies table (ScrollX), moving with the one under it; it stays at
// the top of the screen while the table is in view, so the 99-row gold table scrolls sideways from any row.
// 24 Nov 2026: the decisions table tells its skips apart by timing (skipKind). Most were never missed trades: when
// strategies join a desk that copies every paper trade, their paper trades already closed since the desk went live are
// recorded as skipped. Those now read "Not copyable" under their own filter, "Before it joined"; "Skipped" keeps the
// real ones, each saying why (closed on paper too fast to copy, or seen late after an outage or a restart).
// 24 Nov 2026 (later): every list that names strategies - the strategies table, the paper trades, the open positions and
// the decisions - has its own strategy filter (StratFilter), the owner's ask: "a filter option by strategy name, like in
// trades history" (Live Trading's trade history: All strategies, or one, with its count). The chips then count within it.
// Then "give the option to search it": the filter is a search box; typing narrows its list by code or by any word of what
// a strategy does, and Enter on "All N matching" shows every match.
// 24 Nov 2026 (notes): each strategy's own note in the strategies table (NoteCtl), the owner's ask: "+ Note" under its
// description opens a box; once saved, a note icon beside its name and the note under the description (Edit changes or
// deletes it). Stored by the server's /api/premium-paper/live/notes/{desk}, apart from the desks' state; a server
// without those routes shows no note control.
// 29 Nov 2026 (the owner's "apply this ranking", from the research): the server ranks by TIER first - Proven, Promising,
// Unproven, Likely losing, from a luck check of each record since its pick - then by expected R. The table shows the tier
// under the rank, the chance after luck, trades since the pick against the trades needed, warnings (double costs, one
// lucky trade, uneven weeks, fading, overlap with an ON strategy), dollars a day at its lots and its paper drawdown; a
// line above it counts the tiers. A server without tiers shows the 23 Nov columns exactly as before.
// 29 Nov 2026 (evening, the owner's ask): the gold desk's strategies in four more views, each a tab of its own beside
// "Gold desk strategies" and "Premium Gold Strategies" (both unchanged): its Premium Strategies books, its Gold Desk
// module strategies (the Strategy Factory picks and the H1 templates), and the best performers of each on real money so
// far (SCOPES, scopePicks). A view is the same gold desk - its routes, each strategy's own switch, lots and note - shown
// for those strategies only: the strategies table, their open positions, paper trades and decisions, and their results
// added up from each one's own (only the figures that add up exactly). The desk's own switch, trade size and Flatten act
// on every strategy of the desk, so a view shows the desk's state without them.
// 29 Nov 2026 (night, the owner's order for the Delta Exchange Live Trading module, cols="delta"): its strategies tables
// run Rank, Strategy, Trading, Lots, Capital invested, Returns, Return % on capital, the real results (Trades, Win %,
// PF, t-stat, Net P&L, Return %, Trading days, Avg % / trading day, Open now), the rank's figures (Exp. R / trade,
// Chance after luck, Trades since pick, Warnings, $ a day, Paper drawdown) and the paper side (Paper now, Paper so
// far); a second book's history on the desk it came from comes last. The Premium Strategies page keeps the old order
// (cols="classic", the default). The cells are the same either way: COL_ORDER only lays their groups out.
// 29 Nov 2026 (night, the owner: "the same kind of structuring in the btc desk"): the bitcoin desk's four views, after
// its two tabs (both unchanged). Its strategies all come from Premium Strategies, so its views split them by coin:
// Bitcoin strategies (BTCUSD), Ether strategies (ETHUSD) and the best performers of each (DESK_SCOPES.crypto).
// 2 Dec 2026 (the owner: "all the features we added for the Premium Strategies leaderboard ... for both btc and the gold
// desk"), the Delta Exchange Live Trading module only (cols="delta"): the strategies tables gain Daily performance (one
// box per IST day a real trade closed, numbered, oldest to latest, the latest outlined, hover for the day), Win days, Loss
// days and Win/Loss % after the real results, and "View all details" under each strategy opens its day-by-day record
// (DayByDay in its real-money mode). Read from GET /live/desk/{desk}/days (deltaDays.ts); a server without that route
// shows the tables as before. The Premium Strategies page's copy (cols="classic") is unchanged.
// 13 Dec 2026 (the owner's "Final strategy table layout": Daily performance, Monthly performance, Equity curve), the same
// tables only: right after Daily performance, Monthly performance (the strategy's own trading calendar, a month at a time,
// each closed day's return % in its tile: DayMonthCell) and Equity curve (its running closed net P&L, the full panel's
// curve in small: EquitySpark; a click opens View all details). Both read the row's days above; nothing else changes.
// 25 Dec 2026 (the owner: "a delete button for the turned off strategies ... once I delete, all the data should be removed
// from this module"), the same tables only: a switched-off strategy with no open trade has Delete under its switch, and
// (that evening: "delete multiple at a single time, like a multi-select button, then delete ... only for the turned off
// strategies") Select several to delete puts a tick box there instead, on the switched-off ones only; a bar that stays on
// screen names what is ticked, ticks every one shown, and deletes them in one request. The server removes them from this
// desk with their trades, results, notes and settings here (POST /live/desk/{desk}/delete-picks); it sends no order.
// Shown once the server offers it (delete_pick).
// 25 Dec 2026, night (the owner: "when I select a few strategies I want to see the trades data, combined view, and the
// equity curve only for the selected strategies"), the same tables only: a tick box as the first column, and with it a
// line above the table, a bar on screen while something is ticked, and the combined view it opens (delta-live/Combined.tsx).
// 1 Jan 2027, Delta Live Telegram Trading (app/delta-telegram; the owner: "UI should be exactly the Delta Exchange Live
// Trading module"): its two desks (tg_crypto, tg_gold) are shown by this same view. There a pick is a Telegram channel and a
// "paper trade" is one of its signals, so the words differ (`tg` below), the signals have a table of their own
// (delta-telegram/TgSignals.tsx) and a trade links its post. Every other desk reads exactly as before.
import { Fragment, useCallback, useEffect, useId, useMemo, useRef, useState, type KeyboardEvent, type ReactNode } from "react";
import { createPortal } from "react-dom";
import { apiFetch } from "../../lib/api";
import { lbAttrs } from "../../components/leaderboard/lbRegistry";
import DayByDay, { type DbdTarget } from "./DayByDay";
import { DayBlock, DayCalendar, DayLegend, DayMonthCell, DayStrip, WinLossBar, dayCounts, monthCellKey, type StripDay } from "./dailyStrip";
import { EquitySpark } from "./EquitySpark";
import { loadRealTrades, useDeskDays, useRealExtras } from "./deltaDays";
import type { Extra, FactorCol, Facts } from "./factorMath";
import { FactorTds, FactorThs } from "./factors";
import { dollars } from "./format";
// 10 Dec 2026 (the owner): the Delta page's Main Desk sets the desks a strategy trades on from its row (addTo)
import { DeltaAddPick, usePagePicks, type PageDeskKey } from "../../components/DeltaAddPick";
import { ComboBar, ComboTools, SelBox, SelHead, selStore } from "../delta-live/Combined";
import type { ComboItem, Prods } from "../delta-live/combine";
import { PremiumAllButton, PremiumButton, PremiumFeed, PremiumUnder, usePremiumView } from "../delta-live/PremiumUnder";
import { PostLink, TgSignals, type TgPost, type TgState } from "../delta-telegram/TgSignals";

type Rec = { trades: number; wins: number; pnl_usd: number; open: number };
/** A pick's own paper trades now (18 Nov): its closed record since the paper desk started it, and its open trades. */
type PaperOpen = { id: string; side: number; entry: number | null; stop: number | null; target: number | null; entry_t: number;
  r_now: number | null };
type PaperRec = { trades: number; wins: number; sum_r: number; open: PaperOpen[]; last_t: number | null;
  partial?: boolean };    // counted on the page from the paper trades listed, which no longer reach back far enough (freshStatus)
/** Real-money results (21 Nov), counted by the server from every trade of a strategy or a desk. Return % = net P&L / the
 *  most margin held at one time; a trading day = an IST day on which one of its real trades closed. */
export type Results = { trades: number; wins: number; open: number; win_pct: number | null; net_usd: number; fees_usd: number;
  won_usd: number; lost_usd: number; pf: number | null; t: number | null; peak_margin_usd: number; return_pct: number | null;
  days: number; avg_day_pct: number | null; avg_day_usd: number | null; avg_trade_usd: number | null;
  avg_trade_pct: number | null; best_usd: number | null; worst_usd: number | null; max_dd_usd: number;
  avg_hold_s: number | null; open_usd: number; first_at: number | null; last_at: number | null;
  // 27 Nov 2026: every real trade's margin added up (closed and open), the closed net plus the open P&L now, and that
  // as a % of the margin; absent on an older server
  invested_usd?: number; returns_usd?: number; invested_return_pct?: number | null };
export type DeskResults = Results & { green_days: number;
  by_day: { day: string; trades: number; wins: number; pnl_usd: number; return_pct: number | null }[] };
type Pick = { acct: string; mkt: string; product: string; name: string; trades: number; sum_r: number; t: number; win: number;
  backtest: string; live: Rec | null; shadow: Rec | null; picked_at?: string | null;
  src?: string; template?: string | null;   // src "gold_h1": a Gold Desk H1 template (18 Nov); "gold_sf": a Gold Desk
  //                                           Strategy Factory strategy (19 Nov); else a Premium book
  paper?: PaperRec | null;                  // undefined on an older server, null when the paper side cannot be read
  results?: Results | null;                 // null until it has a real trade (21 Nov)
  cfg?: PickCfg | null;                     // its own lots and switch (23 Nov); undefined on an older server
  rank?: Rank | null;                       // the server's rank (23 Nov); null when the paper side cannot be read
  history?: Results | null };              // its real-money record on the desk this book was drawn from (28 Nov)
/** A strategy's own size and switch (23 Nov): the contracts a new real trade takes, 1..max, and whether it trades. */
export type PickCfg = { contracts: number; on: boolean; max: number; at?: number | null };
/** The server's rank (23 Nov): pos 1 = best by edge_r, the expected net R a trade, and its parts. */
export type Rank = { pos: number; of: number; edge_r: number; sd_r: number; p_pos: number; prior_r: number; prior_sd: number;
  prior: "backtest" | "untested" | "pooled"; pre_n: number; post_n: number; post_r: number | null; paper_r: number;
  gap_r: number; gap_n: number } & Partial<Rank2>;
/** The research's criteria (29 Nov), absent on an older server: the tier (from the luck check of the record since the
 *  pick: p_luck, worked out from 30 trades), the trades it needs at its expected edge, warnings, paper risk, money. */
type Rank2 = { tier: Tier; p_luck: number | null; t_post: number | null; luck_n: number; luck_bar: number;
  need_n: number | null; s_r: number; bt_r: number | null;
  flags: Record<WarnKey, boolean | null>;
  checks: { wo_best_r?: number | null; weeks?: number; weeks_up?: number; recent_n?: number; recent_r?: number;
    older_r?: number; cost_r?: number; edge_2x_r?: number; like?: { acct: string; mkt: string; corr: number } | null };
  risk: { max_dd_r: number; worst_run: number; worst_r: number | null; max_dd_usd: number | null };
  usd_risk: number | null; per_day: number | null; usd_day: number | null };
type Tier = "proven" | "promising" | "unproven" | "losing";
type WarnKey = "costs_2x" | "best_trade" | "uneven" | "fading" | "overlap";
/** One of the strategies' latest paper trades, with what this desk did with it (18 Nov). */
export type Signal = { id: string; acct: string; mkt: string; src?: string; side: number; entry_t: number; entry: number | null;
  stop: number | null; target: number | null; open: boolean; exit: number | null; exit_t: number | null; reason: string | null;
  r: number | null; r_now: number | null;
  desk: { status: string; why?: string | null; pnl_usd?: number | null; unrealised_usd?: number | null; mode?: string;
    contracts?: number | null; parts?: number; parts_open?: number };
  tg?: TgPost };                            // a Telegram desk's signal: its post (1 Jan 2027)
type Plan = { price: number; contracts: number; risk_usd: number; notional_usd: number; margin_usd: number; capped: boolean };
export type LiveTrade = { id: string; acct: string; mkt: string; product: string; name: string; mode: "live" | "shadow"; status: string;
  reason?: string; side: number; contracts?: number; fill?: number; stop: number; target: number | null; mark?: number;
  unrealised_usd?: number; pnl_usd?: number; fees?: number; exit_price?: number; close_reason?: string; created_at: number;
  opened_at?: number; closed_at?: number; plan?: Plan;
  // stop_id: the stop rests on Delta; stop_app: this server watches it (28 Nov 2026, gold); target_app: likewise (25 Nov)
  legs?: { stop?: string; stop_limit?: string; target?: string; stop_id?: string | null; stop_app?: string | null;
    target_app?: string | null };
  paper_entry_t?: number | null; entry_fee?: number; book?: string;
  // a Telegram desk's trade is one part of a signal, each part with a target of its own (1 Jan 2027)
  setup?: string | null; signal?: { id: string; part: number; of: number; coin?: string | null; url?: string | null; posted?: number | null } | null };
type Totals = { trades: number; wins: number; pnl_usd: number; fees_usd: number; skipped: number; errors: number };
export type LiveStatus = { configured_db: boolean; keys: boolean; pin_set: boolean; pin_required?: boolean; mode: "off" | "shadow" | "live"; since?: number;
  armed_at?: number; switched_off?: string | null; last_error?: string | null; last_error_at?: number; errors_in_row?: number;
  last_cycle_at?: number; wallet?: { asset: string | null; balance: number; available: number; blocked: number } | null;
  wallet_at?: number;
  limits: { risk_usd: number; daily_stop_usd: number; max_notional_usd: number; leverage: number; max_lag_s: number;
    drift_frac: number; tick_s: number; risk_cap_usd?: number; risk_min_usd?: number; risk_set_at?: number | null;
    sizing?: "min" | "risk"; follow_all?: boolean; waiting?: number;
    // false on a desk that copies every signal (19 Nov): no daily loss stop, no cap on what one contract may lose
    daily_stop_on?: boolean; contract_cap_on?: boolean;
    // true on a server that takes each strategy's own lots and switch (23 Nov)
    pick_cfg?: boolean; lots_default?: number; lots_max?: Record<string, number>;
    // true on a server that closes one trade on the owner's ask (2 Dec 2026)
    close_trade?: boolean;
    // true on a server that matches the account from the page (3 Dec 2026): a trade Delta no longer holds booked closed
    // here with no order, and contracts no trade owns closed on Delta
    book_closed?: boolean; close_unmanaged?: boolean;
    // true on a server that matches the account to the trades with one order for the difference (4 Dec 2026)
    match_account?: boolean;
    // true on a server that deletes a switched-off strategy with its data on the desk (25 Dec 2026)
    delete_pick?: boolean;
    // ... and a deleted one leaves the P&L & Activity Tracker and the desk's notes too
    delete_hides?: boolean };
  rank_method?: string;
  pick_log?: { key: string; at: number; from: { contracts: number; on: boolean }; to: { contracts: number; on: boolean } }[];
  today: { live: number; shadow: number }; totals: { live: Totals; shadow: Totals }; picked_at: string; picks: Pick[];
  open: LiveTrade[]; recent: LiveTrade[]; notes: string[]; desk?: string; title?: string; products?: Record<string, unknown>;
  signals?: Signal[] | null; paper_view?: { at?: number; paper_age_s?: number | null; gold_desk_age_s?: number | null;
    factory_age_s?: number | null } | null; results?: DeskResults | null;
  // 6 Dec 2026 (the owner: "all set addition should happen at the strategy level"): the book's figures over its
  // strategies' real trades on EVERY book that lists them, for its own boxes and results; `open` = the other books' open
  // trades of its strategies (read only here). today, totals, results and open above stay its own record. Absent on an
  // older server.
  strategy_level?: { today: number; totals: { trades: number; wins: number; pnl_usd: number; fees_usd: number };
    results: DeskResults | null; open: LiveTrade[]; books: string[] } | null;
  // the page's money figures (24 Nov 2026): each product's latest price and USD/INR; absent on an older server
  desk_products?: string[]; quotes?: Record<string, { price: number; at: number }>;
  usd_inr?: { rate: number; asof?: string | null; source?: string } | null;
  // how a gold desk's stops and targets are watched (28 Nov 2026); absent on an older server, null on the bitcoin desk
  protection?: Protection | null;
  // a second book's strategies' real trades on the desk they came from (28 Nov 2026: the Premium 7 tab), read only
  history?: { desk: string; title: string; desks?: string[]; results: DeskResults | null; trades: LiveTrade[] } | null;
  // the Delta account against every desk's open trades (1 Dec 2026; the lists and controls from 3 Dec)
  books?: AccountBooks | null;
  // 8 Dec 2026: a desk on a Delta sub-account of its own (the Premium Crypto and Premium Gold Desks) - its account;
  // absent on every other desk
  subaccount?: SubAccount | null;
  // 1 Jan 2027: every open real trade on that sub-account, each with its desk (a Premium desk shares it with a Telegram
  // desk); absent on an older server. And a Telegram desk's reader of the channels
  account_open?: (LiveTrade & { desk: string })[] | null; telegram?: TgState | null };
/** A desk's own Delta sub-account (8 Dec 2026, premium_live._sub_view): whether its key is set (never the key), and,
 *  read at most every minute, the Delta user id its key reads (the last four digits only), its wallet and what it holds. */
export type SubAccount = { account: string; title: string; keys: boolean; uid?: string[] | null;
  wallet?: { asset: string | null; balance: number; available: number; blocked: number } | null;
  positions?: { symbol: string | null; size: number; entry: number | null }[] | null; error?: string | null; at?: number };
/** One open trade on a product whose account and trades differ (3 Dec 2026): `bookable` = the server may book it closed
 *  with no order (Delta does not hold it); `side_unheld` = Delta holds none of its side, so Close now would open a position. */
export type BookTrade = { desk: string; id: string; acct: string; mkt: string; side: number; contracts: number;
  fill: number | null; opened_at: number | null; status: string; mark: number | null; unrealised_usd: number | null;
  stop: string | number | null; target: string | number | null; orders_on_delta: number; bookable: boolean;
  side_unheld: boolean };
/** A filled order on Delta that this app did not send (no "p5" client order id): by hand on Delta's site, or Delta's own. */
export type OutsideOrder = { id: string; side: string; size: number; filled: number; avg_price: number; commission: number;
  at: number | null; created_at?: string | null; reduce_only?: boolean; order_type?: string | null };
/** One product where the Delta account and the sum of every desk's open trades differ (premium_live.books_report). */
export type BooksRow = { product: string; account: number; trades: number; diff: number; left: number; since: number;
  settling: boolean; show: boolean; fix: string; desks: { desk: string; title: string; net: number; trades: number }[];
  // 3 Dec 2026: the gap split - `unheld` contracts of the trades Delta does not hold (closed there outside this app) and
  // `unmanaged` contracts Delta holds that no trade owns - with the trades to book and the order that closes the rest
  held?: number; unheld?: number; unheld_side?: number; unmanaged?: number; unmanaged_side?: number;
  book?: BookTrade[]; outside?: OutsideOrder | null; close?: { side: "buy" | "sell"; size: number; reduce_only?: boolean };
  // the account holds MORE than the trades, yet an order this app did not send closed a side after these trades opened:
  // they are listed as maybe closed on Delta (only those with that evidence may be booked)
  maybe?: boolean;
  // 4 Dec 2026: the ONE order on Delta that makes the account hold what the trades hold (reduce-only when it only
  // reduces), and with `unheld` whether Delta's order history was read (true with no `outside`: no order closed them)
  match?: { side: "buy" | "sell"; size: number; reduce_only: boolean } | null; history_read?: boolean };
/** Something the owner matched from the page (3 Dec 2026): a trade booked closed here, contracts closed on Delta, or
 *  (4 Dec) the account matched to the trades with one order for the difference. */
export type BookFix = { at: number; kind: "booked" | "closed_on_delta" | "close_failed" | "matched_on_delta" | "match_failed";
  product: string; desk?: string;
  title?: string; id?: string; acct?: string; mkt?: string; side?: number | string; contracts?: number; size?: number;
  filled?: number; fill?: number | null; exit_price?: number | null; avg_price?: number | null; fee?: number | null;
  fees?: number | null; pnl_usd?: number | null; basis?: string | null; error?: string; all?: boolean;
  account?: number; trades?: number; reduce_only?: boolean };
export type AccountBooks = { at: number; ok: boolean | null; rows: BooksRow[]; why?: string | null; actions?: boolean;
  match?: boolean; fixes?: BookFix[];
  // Delta's own net position per product, {size, entry} (5 Dec 2026): the page's split of Open now (deltaSplit.ts)
  account?: Record<string, { size: number; entry: number | null }> | null };
/** A hybrid desk's protection (28 Nov 2026): per product, the stops resting on Delta (the nearest, up to `slots`) and
 *  the ones this server watches, the one safety stop for the whole net position, and the watcher's last look. */
export type Protection = { slots: number;
  products: Record<string, { resting: number; watched: number; quote_age_s: number | null; quote_src?: string | null;
    safety: { side: string; size: number; level: number; at?: number } | null;
    safety_fired?: { at: number; price: number; trades: number } | null }>;
  watcher?: { checked_s_ago: number | null; closed: number; errors: number; last_error: string | null } };

// the desks by name (5 Dec 2026): a book's history rows say which book a trade was on, a lot change where else it applied
const BOOK_LABEL: Record<string, string> = { gold: "Gold desk", crypto: "Bitcoin desk", premium_gold: "Premium Gold Strategies",
  premium_btc: "Premium 7 Strategies", premium_set01: "Premium Strategies Set 01 (bitcoin)",
  premium_gold_set01: "Premium Strategies Set 01 (gold)",
  // 8 Dec 2026: the two desks on Delta sub-accounts of their own
  premium_crypto_desk: "Premium Crypto Desk", premium_gold_desk: "Premium Gold Desk",
  // 1 Jan 2027: the two desks of Delta Live Telegram Trading, on the same two sub-accounts
  tg_crypto: "Telegram Crypto Desk", tg_gold: "Telegram Gold Desk" };
export const bookLabel = (k?: string | null) => (k ? BOOK_LABEL[k] ?? k : "—");
/** A desk of Delta Live Telegram Trading (1 Jan 2027): its picks are Telegram channels. */
export const isTg = (k?: string | null) => !!k && k.startsWith("tg_");
/** "strategy" or "strategies", on a Telegram desk "channel" or "channels". */
const noun = (tg: boolean, n = 1) => (tg ? (n === 1 ? "channel" : "channels") : n === 1 ? "strategy" : "strategies");

export const usd = (v: number | null | undefined, signed = false) => {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const sign = signed ? (v > 0 ? "+" : v < 0 ? "−" : "") : v < 0 ? "−" : "";
  // a one-contract gold trade moves fractions of a cent: show them rather than "$0.00"
  const a = Math.abs(v);
  return `${sign}$${a > 0 && a < 0.01 ? a.toFixed(4) : a.toFixed(2)}`;
};
/** One lot (contract) of each product Delta India trades, for the page's money figures (24 Nov 2026). The server's own
 *  product spec (status.products) wins; these are its values on 24 Nov, for a server that has not read one yet. */
const LOT_UNIT: Record<string, { cv: number; unit: string; what: string }> = {
  BTCUSD: { cv: 0.001, unit: "BTC", what: "bitcoin" }, ETHUSD: { cv: 0.01, unit: "ETH", what: "ether" },
  XAUTUSD: { cv: 0.001, unit: "XAUT", what: "gold" },
};
export type LotMoney = { price: number; cv: number; unit: string; what: string; lev: number; value: number; margin: number;
  fx: number | null };
/** The latest price this page knows for a product: the server's quote, else an open trade's mark, else a recent fill. */
function priceOf(s: LiveStatus, product: string): number | null {
  const q = s.quotes?.[product]?.price;
  if (q && q > 0) return q;
  const t = s.open.find((x) => x.product === product && (x.mark || x.fill));
  if (t) return Number(t.mark || t.fill) || null;
  const r = s.recent.find((x) => x.product === product && (x.exit_price || x.fill));
  return r ? Number(r.exit_price || r.fill) || null : null;
}
/** What `lots` contracts of a product are worth now: the position's value (its notional) and the margin it holds at the
 *  desk's leverage, in dollars, with the page's USD/INR for rupees. Null while no price is known. */
export function lotMoney(s: LiveStatus, product: string, lots: number): LotMoney | null {
  const spec = (s.products?.[product] ?? {}) as { contract_value?: number };
  const u = LOT_UNIT[product];
  const cv = Number(spec.contract_value) || u?.cv || 0;
  const price = priceOf(s, product);
  if (!cv || !price) return null;
  const lev = s.limits.leverage || 10;
  const value = lots * cv * price;
  return { price, cv, unit: u?.unit ?? product, what: u?.what ?? product, lev, value, margin: value / lev,
    fx: s.usd_inr?.rate ?? null };
}
/** Dollars in rupees at the page's rate ("—" without one). */
export const inr = (dollars: number | null | undefined, fx: number | null | undefined) =>
  dollars === null || dollars === undefined || !fx ? "—"
    : `₹${(dollars * fx).toLocaleString("en-IN", { maximumFractionDigits: dollars * fx < 1000 ? 2 : 0 })}`;
/** Signed rupees ("+₹12.34", "−₹1,234") for a profit or loss; "" while no USD/INR rate is known. */
const inrSigned = (dollars: number, fx: number | null | undefined) =>
  !fx ? "" : `${dollars > 0 ? "+" : dollars < 0 ? "−" : ""}${inr(Math.abs(dollars), fx)}`;
/** " (₹…)" after a dollar figure in a sentence; nothing while no USD/INR rate is known. */
const inrIn = (dollars: number, fx: number | null | undefined) => (fx ? ` (${inr(dollars, fx)})` : "");
/** Dollars of a position or its margin: always cents (a gold lot is about $3.6, its margin about 36 cents). */
const dol = (v: number) => `$${v.toLocaleString("en-US", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;
/** The money line under a lots stepper: the lots' value and the margin they hold, in dollars and rupees (dollars only
 *  while no USD/INR rate is known). LotCtl draws it from data attributes (CSS ::before/::after), so the cell's text stays
 *  the lots number the app-wide sorter reads. */
const lotLine = (m: LotMoney | null, tg = false) => (m ? {
  value: `${m.fx ? `${dol(m.value)} · ${inr(m.value, m.fx)}` : dol(m.value)} ${tg ? "a signal" : `of ${m.what}`}`,
  margin: m.fx ? `margin ${dol(m.margin)} · ${inr(m.margin, m.fx)}` : `margin ${dol(m.margin)}`,
} : null);
/** One line over the open positions of a desk on a Delta sub-account of its own (9 Dec 2026). The owner saw Delta
 *  holding nothing while the page listed open positions. The desk is the only one on that account, and Delta keeps
 *  ONE position a coin there, the sum of its trades, so a long and a short of the same coin cancel. Each coin's open
 *  trades are added up here, beside what Delta holds (read every minute). */
function NetLine({ s }: { s: LiveStatus }) {
  const pos = s.subaccount?.positions;
  if (!pos) return null;
  // 1 Jan 2027: a sub-account two desks trade (a Premium desk and a Telegram desk): both desks' trades make the position
  const all = s.account_open ?? null;
  const shared = !!all && all.some((t) => t.desk !== s.desk);
  if (shared) return <SharedNetLine s={s} all={all!} pos={pos} />;
  const per = new Map<string, { long: number; short: number }>();
  for (const t of s.open) {
    if (t.mode !== "live" || t.status === "entering") continue;      // not on Delta (shadow), or not yet
    const x = per.get(t.product) ?? { long: 0, short: 0 };
    if (t.side > 0) x.long += t.contracts ?? 0;
    else x.short += t.contracts ?? 0;
    per.set(t.product, x);
  }
  if (!per.size) return null;
  const held = (sym: string) => pos.filter((p) => (p.symbol ?? "") === sym).reduce((a, p) => a + p.size, 0);
  return (
    <div className="ld-note" role="note">
      {Array.from(per.entries()).map(([sym, x]) => {
        const net = x.long - x.short;
        const h = held(sym);
        const what = [x.long ? `${x.long} long` : "", x.short ? `${x.short} short` : ""].filter(Boolean).join(" and ");
        return (
          <span key={sym}>
            <b>{sym}</b>
            {`: on Delta the trades below are one position, their sum: ${what} = ${net ? signedN(net) : "0"}`
              + (h !== net ? `; Delta was read at ${signedN(h)} (read every minute; a real difference shows at the top of this tab). `
                : net ? ", what Delta holds. " : ", so Delta shows nothing held. ")}
          </span>
        );
      })}
      {`Delta keeps one position a coin on an account. Each trade here still closes on its own, at its stop, its target or ${isTg(s.desk) ? "when the channel says close" : "its strategy's exit"}.`}
    </div>
  );
}
/** The same line for a sub-account that two desks trade (1 Jan 2027): each coin's trades, desk by desk, and their sum. */
function SharedNetLine({ s, all, pos }: { s: LiveStatus; all: (LiveTrade & { desk: string })[];
  pos: NonNullable<SubAccount["positions"]> }) {
  const per = new Map<string, Map<string, { long: number; short: number }>>();
  for (const t of all) {
    if (t.mode !== "live" || t.status === "entering") continue;      // not on Delta (shadow), or not yet
    const coin = per.get(t.product) ?? new Map<string, { long: number; short: number }>();
    const x = coin.get(t.desk) ?? { long: 0, short: 0 };
    if (t.side > 0) x.long += t.contracts ?? 0;
    else x.short += t.contracts ?? 0;
    coin.set(t.desk, x);
    per.set(t.product, coin);
  }
  if (!per.size) return null;
  const held = (sym: string) => pos.filter((p) => (p.symbol ?? "") === sym).reduce((a, p) => a + p.size, 0);
  const said = (x: { long: number; short: number }) => [x.long ? `${x.long} long` : "", x.short ? `${x.short} short` : ""].filter(Boolean).join(" and ");
  return (
    <div className="ld-note" role="note">
      {Array.from(per.entries()).map(([sym, coin]) => {
        const net = Array.from(coin.values()).reduce((a, x) => a + x.long - x.short, 0);
        const h = held(sym);
        const desks = Array.from(coin.entries()).sort(([a], [b]) => Number(b === s.desk) - Number(a === s.desk));
        return (
          <span key={sym}>
            <b>{sym}</b>
            {`: ${desks.map(([d, x]) => `${d === s.desk ? "this desk" : `the ${bookLabel(d)}`} ${said(x)}`).join(", ")}; on Delta one position, ${net ? signedN(net) : "0"}`
              + (h !== net ? `. Delta was read at ${signedN(h)} (read every minute; a real difference shows at the top of this tab). ` : ". ")}
          </span>
        );
      })}
      {"Two desks trade this sub-account, and Delta keeps one position a coin on it. Each trade still closes on its own, at its own stop, target or exit."}
    </div>
  );
}
/** One line over the open positions of a gold desk (28 Nov 2026): which stops rest on Delta and which this server
 *  watches, the safety stop, and how fresh the watcher's price is. */
function ProtectionLine({ p }: { p: Protection }) {
  const w = p.watcher;
  return (
    <div className="ld-note ld-prot" role="note">
      {Object.entries(p.products).map(([sym, x]) => (
        <span key={sym}>
          <b>{sym}</b>
          {`: ${x.resting} stop${x.resting === 1 ? "" : "s"} resting on Delta (the nearest the price, up to ${p.slots}), ${x.watched} watched by the app`}
          {x.safety ? ` · safety stop on Delta: ${x.safety.side} ${x.safety.size} at ${px(x.safety.level)} (mark price)`
            : " · no safety stop (no net position)"}
          {x.quote_age_s !== null ? ` · live price ${x.quote_src === "stream" ? "stream" : "REST"}, ${x.quote_age_s}s old` : ""}
          {x.safety_fired ? ` · the safety stop fired ${ago(x.safety_fired.at, Date.now() / 1000)} at ${px(x.safety_fired.price)}: ${x.safety_fired.trades} trades booked there` : ""}
        </span>
      ))}
      {w ? <span>{w.checked_s_ago !== null ? ` · watcher looked ${w.checked_s_ago}s ago` : " · watcher starting"}
        {w.closed ? `, ${w.closed} closed since the last restart` : ""}</span> : null}
    </div>
  );
}
const sizeLabel = (r: number | "min" | null, tg = false) => (tg ? (r === "min" ? "each channel's own lots" : `${usd(r)} a signal`)
  : r === "min" ? "1 contract a trade" : `${usd(r)} a trade`);
export const px = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : v.toLocaleString("en-US", v && Math.abs(v) < 20 ? { maximumSignificantDigits: 5 }   // a small coin
    : { maximumFractionDigits: v > 1000 ? 1 : 2 });
export const tone = (v: number | null | undefined) => (!v ? "" : v > 0 ? "gain" : "loss");
/** A signed percent with the U+2212 minus (the app's table sorter reads both). */
export const spct = (v: number | null | undefined, d = 2) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}%`;
/** No t-stat under this many trades: two near-equal trades give a t in the hundreds. */
export const MIN_T = 5;
const num = (v: number | null | undefined, d = 2) => (v === null || v === undefined ? "—" : v.toFixed(d));
const holdText = (s: number | null | undefined) =>
  s === null || s === undefined ? "—" : s < 5400 ? `${Math.round(s / 60)} min` : s < 172800 ? `${(s / 3600).toFixed(1)} h` : `${(s / 86400).toFixed(1)} days`;
/** IST calendar days from the first real trade to today, both counted. */
export const spanDays = (first: number | null | undefined, now: number) => {
  if (!first) return 0;
  const d = (t: number) => Math.floor((t + 19800) / 86400);
  return d(now) - d(first) + 1;
};
const dayText = (iso: string) => new Date(`${iso}T12:00:00+05:30`).toLocaleDateString("en-IN", { timeZone: "Asia/Kolkata",
  weekday: "short", day: "2-digit", month: "short" });
export const dateText = (t: number | null | undefined) => (!t ? "—" : new Date(t * 1000).toLocaleDateString("en-IN",
  { timeZone: "Asia/Kolkata", day: "2-digit", month: "short" }));
export const ist = (t: number | null | undefined) =>
  !t ? "—" : new Date(t * 1000).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short",
    hour: "2-digit", minute: "2-digit", hour12: false });
export const ago = (t: number | null | undefined, now: number) => {
  if (!t) return "never";
  const s = Math.max(0, Math.round(now - t));
  return s < 90 ? `${s}s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : `${Math.round(s / 3600)} h ago`;
};
export const MODE: Record<string, { label: string; cls: string; what: string }> = {
  live: { label: "LIVE — real money", cls: "live", what: "Real orders go to Delta for every new signal of these strategies." },
  shadow: { label: "SHADOW — no orders", cls: "shadow", what: "Every decision is made and logged with simulated fills; nothing is sent." },
  off: { label: "OFF", cls: "off", what: "No new trade. Anything still open is managed to its close." },
};
// matching the account from the page (3 Dec 2026): the words the Delta module's page and its position cards share
export const signedN = (n: number | null | undefined) => (n === null || n === undefined ? "—" : n > 0 ? `+${n}` : `${n}`);
export const sideWord = (side: number | null | undefined) => (side && side > 0 ? "long" : "short");
/** The confirmation before booking a trade closed with no order: what happens on Delta and the price it is booked at. */
export function bookConfirmText(x: BookTrade, r: BooksRow, deskLabel: string): string {
  const o = r.outside;
  const legs = x.orders_on_delta;
  const sure = (r.unheld ?? 0) > 0;
  return `Book ${x.acct}'s ${sideWord(x.side)} ${r.product} trade (${deskLabel}, ${x.contracts} contract${x.contracts === 1 ? "" : "s"}) `
    + `closed here, with NO order sent? ${sure ? "Delta no longer holds it" : "Do this only if it was closed on Delta outside this app"}: `
    + `the account holds ${signedN(r.account)} ${r.product} and this module's open trades come to ${signedN(r.trades)}. `
    + (legs ? `Its own ${legs === 1 ? "stop" : "stop and target"} on Delta ${legs === 1 ? "is" : "are"} cancelled first `
      + `(left resting, ${legs === 1 ? "it" : "one"} could open a new position). ` : "")
    + (o ? `Its result is booked at ${px(o.avg_price)}, the price of the ${o.side} of ${o.filled} on Delta at ${ist(o.at)} `
      + "that this app did not send."
      : o === null ? "No order on Delta that closed it was found, so its result is booked at the market price now."
      : "Its result is booked at the price of the latest order on Delta not sent by this app that closed its side after it "
        + "opened (the server looks it up in Delta's order history), else at the market price then.")
    + " The server reads the account again first and refuses if booking it would no longer match the account.";
}
/** The line shown once a trade is booked closed with no order. */
export const bookedText = (r: { acct?: string; product?: string; exit_price?: number | null; pnl_usd?: number | null }) =>
  `${r.acct} ${r.product} booked closed at ${px(r.exit_price ?? null)}: ${usd(r.pnl_usd ?? null, true)} after Delta's fees. No order was sent.`;
export type Ask = null | "live" | "flatten" | "risk" | "pick";
/** A change to one strategy's own lots or switch (23 Nov), waiting for the PIN when the server asks for one. */
export type PickChange = { key: string; acct: string; contracts?: number; on?: boolean; raises?: boolean };
/** A strategy's own note (24 Nov 2026), from GET /api/premium-paper/live/notes/{desk}. */
export type Note = { text: string; at: number | null };
const PIN_KEY = "deltaLivePin";
const readPin = () => { try { return window.localStorage.getItem(PIN_KEY) || ""; } catch { return ""; } };
const keepPin = (p: string | null) => {
  try { if (p) window.localStorage.setItem(PIN_KEY, p); else window.localStorage.removeItem(PIN_KEY); } catch { /* storage blocked */ }
};
const happened = (t: LiveTrade) => {
  if (t.status === "skipped") return `skipped: ${t.reason ?? ""}`;
  if (t.status === "error") return `error: ${t.reason ?? ""}`;
  if (t.status === "closed") return `closed: ${t.close_reason ?? ""}`;
  if (t.status === "entering") return `entering${t.reason ? `: ${t.reason}` : ""}`;
  if (t.status === "closing") return `closing: ${t.close_reason ?? ""}`;
  return "open";
};
/** The one-word state of a decision, for its badge; the reason is shown under it. */
const STATE: Record<string, { label: string; cls: string }> = {
  open: { label: "Open", cls: "open" }, entering: { label: "Entering", cls: "open" }, closing: { label: "Closing", cls: "open" },
  closed: { label: "Closed", cls: "closed" }, skipped: { label: "Skipped", cls: "skipped" }, error: { label: "Error", cls: "error" },
};
const why = (t: LiveTrade) => (t.status === "closed" || t.status === "closing" ? t.close_reason : t.reason) ?? "";
type Filter = "all" | "real" | "skipped" | "before" | "error";
/** A skipped decision, told apart by its timing (24 Nov 2026). On a desk that copies every paper trade most skips are not
 *  missed trades: when a strategy joins the desk, the desk goes through its paper trades since the desk went live, copies
 *  the ones still open and records the ones already closed as "closed on paper before it could be copied".
 *  before = such a paper trade from BEFORE its strategy joined (never copyable); fast = it opened and closed on paper
 *  within minutes, faster than a copy can go in; late = the desk saw it long after it opened (an outage or a restart);
 *  other = any other reason, shown as the server wrote it. */
type SkipKind = "before" | "fast" | "late" | "other";
const FAST_S = 10 * 60;
const skipKind = (t: LiveTrade, joined: Record<string, number>): SkipKind => {
  if (t.status !== "skipped" || !(t.reason ?? "").startsWith("closed on paper before it could be copied")) return "other";
  const pe = Number(t.paper_entry_t || 0);
  if (!pe) return "other";
  const j = joined[`${t.acct}|${t.mkt}`];
  if (j && pe < j) return "before";
  return t.created_at - pe <= FAST_S ? "fast" : "late";
};
const lagText = (s: number) => (s < 5400 ? `${Math.max(1, Math.round(s / 60))} min` : s < 172800 ? `${Math.round(s / 3600)} h`
  : `${Math.round(s / 86400)} days`);
const skipWhy = (t: LiveTrade, k: SkipKind) => {
  const lag = t.created_at - Number(t.paper_entry_t || 0);
  return k === "before" ? `its paper trade (${ist(Number(t.paper_entry_t))}) came before this strategy joined the real-money desk: never copyable, listed when it joined`
    : k === "fast" ? `opened and closed on paper within ${lagText(lag)}, faster than a copy can go in`
    : k === "late" ? `seen ${lagText(lag)} after it opened, already closed on paper: the desk could not read it in time (an outage or a restart)`
    : why(t);
};

/** What the picks' own backtests said, counted from the data (so it stays true when a desk's picks change). */
const verdict = (picks: Pick[], tg = false) => {
  const n = picks.length;
  if (tg) return !n ? "No channel is added yet." : n === 1 ? "This channel was never tested on past years." : `None of these ${n} channels was ever tested on past years.`;
  const count = (w: string) => picks.filter((p) => p.backtest.startsWith(w)).length;
  const lose = count("loses"), earn = count("earns"), never = count("never"), pooled = count("pooled");
  const factory = count("factory");
  const parts: string[] = [];
  if (lose) parts.push(`${lose === n ? "All" : lose} of these ${n} ${lose === 1 ? "loses" : "lose"} in ${lose === 1 ? "its" : "their"} own 2-year backtest${lose === 1 ? "" : "s"}`);
  if (earn) parts.push(`${earn} ${earn === 1 ? "earns" : "earn"} too little in ${earn === 1 ? "its" : "their"} own to mean anything`);
  if (never) parts.push(`${never} ${never === 1 ? "was" : "were"} never backtested`);
  if (pooled) parts.push(`${pooled} ${pooled === 1 ? "was" : "were"} tested only as a family`);
  if (factory) parts.push(`${factory} ${factory === 1 ? "was" : "were"} graded only by the Strategy Factory's own backtest`);
  const said = parts.length > 1 ? `${parts.slice(0, -1).join(", ")} and ${parts[parts.length - 1]}` : parts.join("");
  return `${said}${parts.length ? ":" : ""} a few good paper trades picked them.`;
};

const rr = (v: number | null | undefined) => (v === null || v === undefined ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(2)}R`);
const pct = (n: number, d: number) => (d ? `${Math.round((100 * n) / d)}%` : "—");
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;
type PFilter = "all" | "inTrade" | "real" | "waiting" | "off";
const inTrade = (p: Pick) => !!p.paper && p.paper.open.length > 0;
const isOff = (p: Pick) => p.cfg?.on === false;
const pkey = (p: Pick) => `${p.acct}|${p.mkt}`;
const DELETING = "deleting several";      // pickBusy while several strategies are deleted at once (never a strategy's key)

/** A Delta desk strategy's View all details: its real trades and its return basis. Shared by the desk's own tab and the
 *  Delta page's Total strategies tabs (13 Dec 2026), so both open the same details. */
export function deltaDbdTarget(s: LiveStatus, p: Pick): DbdTarget {
  const key = pkey(p);
  const tg = isTg(s.desk);
  const market = tg && p.mkt === "CRYPTO" ? "every coin it trades" : p.product;    // its product there is only the unit of a lot
  return { id: p.acct, name: p.name,
    // 5 Dec 2026: its trades on every book that lists it, so its return basis is the most margin it held on any
    capital: Math.max(p.results?.peak_margin_usd ?? 0, p.history?.peak_margin_usd ?? 0),
    market: `${market}${s.title ? ` · ${s.title}` : ""}${p.history ? " · with its trades on the other books" : ""}`,
    exportCtx: s.desk ? { source: { kind: "delta", desk: s.desk },
      module: `${tg ? "Delta Live Telegram Trading" : "Delta Exchange Live Trading"}${s.title ? ` · ${s.title}` : ""}`,
      strategies: [{ id: key, name: p.name, market: tg ? p.mkt : p.product }], only: { id: key, name: p.name } } : undefined,
    real: { load: () => loadRealTrades(s.desk!, key, bookLabel) } };
}

/** The basis of a Delta strategy's Monthly performance and Equity curve cells, as its View all details takes it: the
 *  most margin it held on any book that lists it, and the IST day of its first real trade on any of them. */
export function deltaDayBasis(p: Pick): { capital: number | undefined; start: string | null } {
  const r = p.results;
  const t0 = Math.min(...[r?.first_at, p.history?.first_at].filter((x): x is number => !!x));
  return { capital: Math.max(r?.peak_margin_usd ?? 0, p.history?.peak_margin_usd ?? 0) || undefined,
    start: Number.isFinite(t0) ? new Date((t0 + 19800) * 1000).toISOString().slice(0, 10) : null };
}

// ── a desk's views (29 Nov 2026: the gold desk's in the evening, the bitcoin desk's at night) ──────────────────────────
/** A view of a desk's strategies. The gold desk: its Premium Strategies books, its Gold Desk module strategies, or the
 *  best performers of either. The bitcoin desk, whose strategies are all Premium Strategies books: its bitcoin (BTCUSD)
 *  or ether (ETHUSD) strategies, or the best performers of either. */
export type ScopeKey = "books" | "module" | "best-module" | "best-books" | "btc" | "eth" | "best-btc" | "best-eth";
export type ScopeDesk = "gold" | "crypto";
/** Each desk's views, in the order of their tabs. */
export const DESK_SCOPES: Record<ScopeDesk, ScopeKey[]> = {
  gold: ["books", "module", "best-module", "best-books"],
  crypto: ["btc", "eth", "best-btc", "best-eth"],
};
export const SCOPE_KEYS: ScopeKey[] = [...DESK_SCOPES.gold, ...DESK_SCOPES.crypto];
type Group = "books" | "module" | "btc" | "eth";
export const BEST_MIN_TRADES = 3;      // a best performer has this many closed real trades or more ...
export const BEST_TOP = 10;            // ... and is one of the BEST_TOP with the most real profit after fees
export const SCOPES: Record<ScopeKey, { label: string; desk: ScopeDesk; group: Group; best: boolean; title: string }> = {
  books: { label: "Premium Strategies books", desk: "gold", group: "books", best: false, title: "Premium Strategies books" },
  module: { label: "Gold Desk module (Factory + H1)", desk: "gold", group: "module", best: false,
    title: "Gold Desk module strategies (Strategy Factory and H1)" },
  "best-module": { label: "Best performers: Gold Desk module", desk: "gold", group: "module", best: true,
    title: "best performers of the Gold Desk module" },
  "best-books": { label: "Best performers: Premium Strategies books", desk: "gold", group: "books", best: true,
    title: "best performers of the Premium Strategies books" },
  btc: { label: "Bitcoin strategies (BTCUSD)", desk: "crypto", group: "btc", best: false, title: "bitcoin strategies (BTCUSD)" },
  eth: { label: "Ether strategies (ETHUSD)", desk: "crypto", group: "eth", best: false, title: "ether strategies (ETHUSD)" },
  "best-btc": { label: "Best performers: Bitcoin", desk: "crypto", group: "btc", best: true,
    title: "best performers on bitcoin (BTCUSD)" },
  "best-eth": { label: "Best performers: Ether", desk: "crypto", group: "eth", best: true,
    title: "best performers on ether (ETHUSD)" },
};
const GROUP_NAME: Record<Group, string> = { books: "Premium Strategies books", module: "Gold Desk module strategies",
  btc: "bitcoin strategies", eth: "ether strategies" };
/** Each desk's name and its own strategies tab, for a view's lines. */
const DESK_NAME: Record<ScopeDesk, { name: string; tab: string }> = {
  gold: { name: "gold desk", tab: "Gold desk strategies" },
  crypto: { name: "bitcoin desk", tab: "Bitcoin desk strategies" },
};
/** A Gold Desk module strategy is a Strategy Factory pick or an H1 template; every other pick is a Premium Strategies book
 *  (the Premium paper desk's, src "premium"). On the bitcoin desk a view's group is the coin a strategy trades. */
const fromModule = (p: Pick) => p.src === "gold_sf" || p.src === "gold_h1";
const inGroup = (p: Pick, g: Group) => (g === "module" ? fromModule(p) : g === "books" ? !fromModule(p)
  : g === "btc" ? p.product === "BTCUSD" : p.product === "ETHUSD");
/** A best performer: in profit on real money after Delta's fees, with BEST_MIN_TRADES or more closed trades. */
const qualifies = (p: Pick) => (p.results?.trades ?? 0) >= BEST_MIN_TRADES && (p.results?.net_usd ?? 0) > 0;
/** The most real profit first; equal ones by code. */
const byNet = (a: Pick, b: Pick) => (b.results?.net_usd ?? 0) - (a.results?.net_usd ?? 0)
  || a.acct.localeCompare(b.acct, "en", { numeric: true });
/** The picks a view shows: its group's, or the group's best performers, the most profit first (BEST_TOP at most). */
export function scopePicks(picks: Pick[], k: ScopeKey): Pick[] {
  const sc = SCOPES[k];
  const g = picks.filter((p) => inGroup(p, sc.group));
  return sc.best ? g.filter(qualifies).sort(byNet).slice(0, BEST_TOP) : g;
}
/** What a view tells the page: which view, the desk's strategies and its group's, how many of the group qualify as best
 *  performers now, and the way to the desk's own tab. */
export type ScopeInfo = { key: ScopeKey; of: number; group: number; qualify: number; onMain?: () => void;
  // the desk sends only its latest decisions and paper trades: how many, for a view's lists to say so
  recentOf: number; signalsOf: number;
  // the desk's name and its own strategies tab, for the view's lines (29 Nov, night: the bitcoin desk has views too)
  deskName: string; mainTab: string };
/** A view's results, added up from each strategy's own - only what adds up exactly (trading days, the peak margin, the
 *  t-stat and the drawdown need every trade's timing, which the server counts for the whole desk). */
type ScopeSum = { strategies: number; traded: number; inProfit: number; trades: number; wins: number; net: number;
  fees: number; won: number; lost: number; best: number | null; worst: number | null; hold: number | null;
  invested: number | null; returns: number | null; first: number | null };
export function scopeSum(picks: Pick[]): ScopeSum {
  let trades = 0, wins = 0, net = 0, fees = 0, won = 0, lost = 0, holdS = 0, holdN = 0, inv = 0, ret = 0;
  let traded = 0, inProfit = 0, hasInv = false;
  let best: number | null = null, worst: number | null = null, first: number | null = null;
  for (const p of picks) {
    const r = p.results;
    if (!r) continue;
    if (r.first_at && (first === null || r.first_at < first)) first = r.first_at;
    if (r.invested_usd !== undefined) { hasInv = true; inv += r.invested_usd; ret += r.returns_usd ?? 0; }
    if (!r.trades) continue;
    traded += 1;
    if (r.net_usd > 0) inProfit += 1;
    trades += r.trades; wins += r.wins; net += r.net_usd; fees += r.fees_usd; won += r.won_usd; lost += r.lost_usd;
    if (r.best_usd !== null && (best === null || r.best_usd > best)) best = r.best_usd;
    if (r.worst_usd !== null && (worst === null || r.worst_usd < worst)) worst = r.worst_usd;
    if (r.avg_hold_s !== null) { holdS += r.avg_hold_s * r.trades; holdN += r.trades; }
  }
  return { strategies: picks.length, traded, inProfit, trades, wins, net, fees, won, lost, best, worst,
    hold: holdN ? holdS / holdN : null, invested: hasInv ? inv : null, returns: hasInv ? ret : null, first };
}
/** The desk's status as one view sees it: only its strategies, and their open positions, latest decisions and paper
 *  trades. The desk's own results and stop protection count every strategy, so they are left out; its state, wallet
 *  and limits stay. */
function scopeStatus(s: LiveStatus, k: ScopeKey): { s: LiveStatus; info: Omit<ScopeInfo, "onMain"> } {
  const picks = scopePicks(s.picks, k);
  const keys = new Set(picks.map(pkey));
  const mine = (t: { acct: string; mkt: string }) => keys.has(`${t.acct}|${t.mkt}`);
  const g = SCOPES[k].group;
  return {
    s: { ...s, picks, open: s.open.filter(mine), recent: s.recent.filter(mine),
      signals: s.signals ? s.signals.filter(mine) : s.signals, results: null, protection: null,
      // 6 Dec 2026: the other books' open trades of these strategies only; the book's results are on its own tab
      strategy_level: s.strategy_level ? { ...s.strategy_level, open: s.strategy_level.open.filter(mine), results: null }
        : s.strategy_level },
    info: { key: k, of: s.picks.length, group: s.picks.filter((p) => inGroup(p, g)).length,
      qualify: s.picks.filter((p) => inGroup(p, g) && qualifies(p)).length,
      recentOf: s.recent.length, signalsOf: s.signals?.length ?? 0,
      deskName: DESK_NAME[SCOPES[k].desk].name, mainTab: DESK_NAME[SCOPES[k].desk].tab },
  };
}
// what this desk did with a paper trade: copied it, is copying it, or decided on it (a skip, an error)
const ACTED = new Set(["open", "entering", "closing", "closed", "waiting", "pending", "skipped", "error"]);
/** A desk's own data only, from its start (s.picked_at). On 9 Dec 2026 the owner asked that the Premium Crypto and
 *  Premium Gold Desk tabs start at zero and add data only as their own strategies place and close trades. Left out:
 *   - the paper record at the pick and the rank, which come from the strategies' records on other desks and from backtests;
 *   - paper trades from before the start, unless one is still open or this desk acted on it.
 *  Each strategy's paper record is counted from the paper trades kept. The server lists only its latest, so once the
 *  oldest listed is after the start the record covers those only (partial). Real trades, results, switches and lots
 *  are this desk's own from the start, and stay as they are. Also the Delta page's Total strategies tab's (10 Dec 2026). */
export function freshStatus(s: LiveStatus): LiveStatus {
  const from = (Date.parse(s.picked_at) || 0) / 1000;
  const all = s.signals ?? [];
  const signals = s.signals ? s.signals.filter((x) => x.open || x.entry_t >= from || ACTED.has(x.desk.status)) : s.signals;
  const partial = all.length > 0 && Math.min(...all.map((x) => x.entry_t)) >= from;
  const per = new Map<string, { trades: number; wins: number; sum_r: number; last_t: number | null }>();
  for (const x of signals ?? []) {
    const k = `${x.acct}|${x.mkt}`;
    const v = per.get(k) ?? { trades: 0, wins: 0, sum_r: 0, last_t: null };
    v.last_t = Math.max(v.last_t ?? 0, x.entry_t) || null;
    if (!x.open && x.r !== null) {
      v.trades += 1;
      v.wins += x.r > 0 ? 1 : 0;
      v.sum_r += x.r;
    }
    per.set(k, v);
  }
  return {
    ...s, signals, rank_method: undefined, history: null,
    picks: s.picks.map((p) => {
      const v = per.get(pkey(p));
      return { ...p, trades: 0, sum_r: 0, t: 0, win: 0, picked_at: s.picked_at, rank: null, history: null,
        paper: p.paper ? { ...p.paper, trades: v?.trades ?? 0, wins: v?.wins ?? 0,
          sum_r: Math.round((v?.sum_r ?? 0) * 100) / 100, last_t: v?.last_t ?? null, partial } : p.paper };
    }),
  };
}
/** R with its sign, the page's minus: "+0.12R". */
const sr = (v: number | null | undefined, d = 2) =>
  (v === null || v === undefined ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}R`);
/** One number a cell, so the app-wide sorter sorts it: "+0.12" (the unit is in the heading). */
const sn = (v: number | null | undefined, d = 2) =>
  (v === null || v === undefined ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}`);
const rankCls = (k: Rank) => (k.p_pos >= 0.7 ? "hi" : k.p_pos >= 0.5 ? "mid" : "lo");
const rankTip = (k: Rank) => [
  `Rank ${k.pos} of ${k.of}: expected ${sr(k.edge_r)} a trade (± ${k.sd_r.toFixed(2)}R), ${Math.round(100 * k.p_pos)}% likely above zero.`,
  `Starting point: ${k.prior === "backtest" ? `its own backtest, ${sr(k.prior_r)} a trade` : k.prior === "pooled"
    ? "the H1 templates' pooled test, 0R" : `untested, so its desk's average backtest, ${sr(k.prior_r)}`} (± ${k.prior_sd.toFixed(2)}R).`,
  `Paper record: ${k.post_n} trade${k.post_n === 1 ? "" : "s"} since it was picked${k.post_r !== null ? ` (${sr(k.post_r)} each)` : ""}`
    + ` and ${k.pre_n} before (counted a quarter): ${sr(k.paper_r)} a trade.`,
  `Real copies against their paper twins: ${sr(k.gap_r)} a trade${k.gap_n ? ` (${k.gap_n} of its own, pulled toward the desk's)` : " (the desk's average)"}.`,
].join("\n");
/** The four tiers (29 Nov): name, colour and what each means. */
const TIERS: Record<Tier, { label: string; cls: string; what: string }> = {
  proven: { label: "Proven", cls: "t-proven", what: "95% or more likely real after the luck check, with 30 or more trades since its pick" },
  promising: { label: "Promising", cls: "t-promising", what: "80% to 95% likely real after the luck check, with 30 or more trades since its pick" },
  unproven: { label: "Unproven", cls: "t-unproven", what: "expected R above zero but not proven: under 30 trades since its pick, or under 80% after the luck check" },
  losing: { label: "Likely losing", cls: "t-losing", what: "expected R below zero" },
};
const TIER_KEYS: Tier[] = ["proven", "promising", "unproven", "losing"];
/** The warnings (29 Nov): a chip each, and what it found. They never move the order. */
const WARNS: { key: WarnKey; label: string; what: string; say: (k: Rank) => string }[] = [
  { key: "costs_2x", label: "2× costs", what: "its expected R is not above zero with the paper desk's costs paid twice",
    say: (k) => `2× costs: with the paper desk's costs (${sr(k.checks?.cost_r)} a trade) paid twice, its expected R would be ${sr(k.checks?.edge_2x_r)}.` },
  { key: "best_trade", label: "One trade", what: "its paper record is not positive without its best trade",
    say: (k) => `One trade: without its best trade its paper record is ${sr(k.checks?.wo_best_r)}.` },
  { key: "uneven", label: "Uneven", what: "up in under half of its weeks (from 4 weeks with a trade)",
    say: (k) => `Uneven: up in ${k.checks?.weeks_up} of its ${k.checks?.weeks} weeks with a trade.` },
  { key: "fading", label: "Fading", what: "its last trades lose while the ones before made money (from 20 trades)",
    say: (k) => `Fading: its last ${k.checks?.recent_n} trades ${sr(k.checks?.recent_r)} each, against ${sr(k.checks?.older_r)} each before.` },
  { key: "overlap", label: "Overlap", what: "its daily results move with an ON strategy's on this desk (correlation 0.7 or more)",
    say: (k) => `Overlap: its daily results move with ${k.checks?.like?.acct} ${k.checks?.like?.mkt}'s (correlation ${num(k.checks?.like?.corr)}), an ON strategy here: it adds risk more than edge.` },
];
/** A chance as a percent: one decimal near 0 and 100, where a whole percent would read 0% or 100%. */
const lpct = (p: number) => ((p > 0 && p < 0.01) || (p > 0.99 && p < 1) ? `${(100 * p).toFixed(1)}%` : `${Math.round(100 * p)}%`);
const needText = (n: number) => (n >= 10000 ? "10,000+" : n.toLocaleString("en-US"));
const warnsOf = (k: Rank) => WARNS.filter((w) => k.flags?.[w.key]);
const rankTip2 = (k: Rank) => {
  const t = TIERS[k.tier ?? "unproven"];
  const r = k.risk;
  const like = k.checks?.like;
  const ws = warnsOf(k);
  const judged = k.flags ? Object.values(k.flags).some((v) => v !== null) : false;
  return [
    `Rank ${k.pos} of ${k.of} · ${t.label}: ${t.what}.`,
    `Expected ${sr(k.edge_r)} a trade (± ${k.sd_r.toFixed(2)}R), ${Math.round(100 * k.p_pos)}% likely above zero before the luck check.`,
    !k.post_n ? "Luck check: no paper trade since its pick yet."
      : k.p_luck === null || k.p_luck === undefined
        ? `Luck check: ${plural(k.post_n, "trade")} since its pick${k.t_post !== null && k.t_post !== undefined ? ` (t ${k.t_post.toFixed(2)})` : ""}; it is worked out from 30.`
        : `Luck check: ${k.post_n} trades since its pick, t ${num(k.t_post)}; the luckiest of ${k.luck_n} strategies with no edge would show t ${num(k.luck_bar)}: ${lpct(k.p_luck)} likely real.`,
    k.need_n ? `To prove it at its expected R: about ${needText(k.need_n)} trades since its pick (it has ${k.post_n}).` : "",
    `Starting point: ${k.prior === "backtest" ? `its own backtest, ${sr(k.bt_r)} a trade, discounted to ${sr(k.prior_r)} (half its difference from the desk's average backtest)`
      : k.prior === "pooled" ? "the H1 templates' pooled test, 0R" : `untested, so its desk's average backtest, ${sr(k.prior_r)}`} (± ${k.prior_sd.toFixed(2)}R).`,
    `Paper record: ${k.post_n} trade${k.post_n === 1 ? "" : "s"} since it was picked${k.post_r !== null ? ` (${sr(k.post_r)} each)` : ""}`
      + ` and ${k.pre_n} before (counted a quarter): ${sr(k.paper_r)} a trade.`,
    `Real copies against their paper twins: ${sr(k.gap_r)} a trade${k.gap_n ? ` (${k.gap_n} of its own, pulled toward the desk's)` : " (the desk's average)"}.`,
    ws.length ? ws.map((w) => w.say(k)).join("\n") : judged ? "No warning." : "Warnings: too few trades to judge yet.",
    r ? `Paper risk: worst drawdown ${r.max_dd_r.toFixed(1)}R${r.max_dd_usd !== null ? ` (${usd(-r.max_dd_usd)} at its lots now)` : ""}, ${r.worst_run} loss${r.worst_run === 1 ? "" : "es"} in a row at worst, worst trade ${sr(r.worst_r)}.` : "",
    k.usd_day !== null && k.usd_day !== undefined && k.per_day !== null && k.per_day !== undefined
      ? `Money: ${sr(k.edge_r)} × ${k.per_day.toFixed(2)} trades a day × ${usd(k.usd_risk)} at risk a trade at its lots = ${usd(k.usd_day, true)} a day (an estimate).` : "",
    like && !k.flags?.overlap ? `Moves most with ${like.acct} ${like.mkt} (correlation ${num(like.corr)}).` : "",
  ].filter(Boolean).join("\n");
};

/** A strategy's lots: − and + (or type a number), then Save; Undo puts it back. The visually hidden number keeps the
 *  cell sortable by the app-wide sorter (an input's value is not text). */
function LotCtl({ value, max, disabled, title, onSave, money }: { value: number; max: number; disabled: boolean;
  title: string; onSave: (n: number) => void; money?: (n: number) => { value: string; margin: string } | null }) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  const clamp = (n: number) => Math.min(max, Math.max(1, Math.round(n)));
  const dirty = draft !== value;
  const mm = money ? money(draft) : null;     // what the lots being set are worth now (24 Nov): see .ld-lot-m
  return (
    <span className="ld-lot-cell">
    <span className={`ld-lot${dirty ? " dirty" : ""}`} title={title}>
      <span className="ld-sr" aria-hidden="true">{draft}</span>
      <button type="button" className="ld-lot-b ld-dec" aria-label="One contract fewer" disabled={disabled || draft <= 1}
        onClick={() => setDraft(clamp(draft - 1))} />
      <input type="number" className="ld-lot-v" aria-label="Contracts a trade" min={1} max={max} step={1} value={draft} disabled={disabled}
        onChange={(e) => { const n = Number(e.target.value); if (Number.isFinite(n) && e.target.value !== "") setDraft(clamp(n)); }}
        onKeyDown={(e) => { if (e.key === "Enter" && dirty && !disabled) onSave(draft); if (e.key === "Escape") setDraft(value); }} />
      <button type="button" className="ld-lot-b ld-inc" aria-label="One contract more" disabled={disabled || draft >= max}
        onClick={() => setDraft(clamp(draft + 1))} />
      {dirty && (
        <>
          <button type="button" className="ld-lot-save" disabled={disabled} onClick={() => onSave(draft)}>Save</button>
          <button type="button" className="ld-lot-b ld-undo" aria-label="Undo" disabled={disabled} onClick={() => setDraft(value)} />
        </>
      )}
    </span>
    {mm ? <span className="ld-lot-m" data-v={mm.value} data-g={mm.margin} /> : null}
    </span>
  );
}
/** The Premium Gold book's sizes (24 Nov 2026, the owner's ask): what any number of lots is worth in dollars and rupees,
 *  each strategy's lots set by lots or by dollars of gold a trade (the position's value, turned into whole lots), and the
 *  book's total if every strategy is in a trade at once. Saving goes through the page's own per-strategy request (the
 *  same one as the strategies table's stepper: raising asks once). */
function SizePanel({ s, onPick, busy }: { s: LiveStatus; onPick?: (p: Pick, change: { contracts?: number }) => void;
  busy: boolean }) {
  const [want, setWant] = useState<Record<string, string>>({});
  const product = s.desk_products?.[0] ?? s.picks[0]?.product ?? "XAUTUSD";
  const asset = product === "BTCUSD" ? "bitcoin" : "gold";
  const priceUnit = product === "BTCUSD" ? "BTC" : "ounce";
  const one = lotMoney(s, product, 1);
  const max = s.limits.lots_max?.[product] ?? 1;
  const cap = s.limits.max_notional_usd;
  const fx = s.usd_inr?.rate ?? null;
  // dollars of ${asset} a trade -> whole lots: the nearest, at least 1, at most the product's lots and the notional cap
  const lotsFor = (d: number) => {
    if (!one || !(d > 0)) return null;
    const byCap = cap ? Math.max(1, Math.floor(cap / one.value)) : max;
    return Math.max(1, Math.min(max, byCap, Math.round(d / one.value)));
  };
  const rows = s.picks.map((p) => {
    const n = p.cfg?.contracts ?? 1;
    return { p, n, m: lotMoney(s, p.product, n) };
  });
  const tot = rows.reduce((a, r) => ({ lots: a.lots + r.n, value: a.value + (r.m?.value ?? 0), margin: a.margin + (r.m?.margin ?? 0) }),
    { lots: 0, value: 0, margin: 0 });
  const free = (isTg(s.desk) ? s.subaccount?.wallet ?? s.wallet : s.wallet)?.available ?? null;
  const ladder = [1, 2, 5, 10, 25, 50, 100, 250].filter((n) => n <= max);
  if (!ladder.includes(max)) ladder.push(max);
  const cell = (v: number) => <>{dol(v)}<div className="ld-sub">{inr(v, fx)}</div></>;      // dollars, rupees under them
  const pair = (v: number) => (fx ? `${dol(v)} · ${inr(v, fx)}` : dol(v));
  const now = (l: { value: string; margin: string } | null) => (l ? <>{l.value}<div className="ld-sub">{l.margin}</div></> : "—");
  return (
    <section className="ld-card ld-sz" aria-label="Trade size and money">
      <div className="ld-sz-head">
        <b>Trade size, and what it is in money</b>
        <span>
          {one
            ? `One lot is ${one.cv} ${one.unit} of ${one.what}. At ${dol(one.price)} a ${priceUnit}, one lot is ${dol(one.value)} of ${asset}${inrIn(one.value, fx)}; at ${one.lev}x leverage it holds ${dol(one.margin)}${inrIn(one.margin, fx)} of margin in the wallet.`
            : `The ${asset} price is not read yet: the money figures show once it is.`}
          {fx ? ` Rupees at ₹${fx.toFixed(2)} a dollar, from ${s.usd_inr?.source ?? "USD/INR"}.` : " No USD/INR rate yet: rupees show once it is read."}
        </span>
      </div>
      <div className="ld-sz-grid">
        <div className="ld-sz-block">
          <h5>Lots in money</h5>
          <div className="ld-sz-x">
            <table className="ld-sz-table">
              <thead><tr><th>Lots</th><th>{product === "BTCUSD" ? "Bitcoin" : "Gold"}</th><th>Value</th><th>{`Margin at ${one?.lev ?? s.limits.leverage}x`}</th></tr></thead>
              <tbody>
                {ladder.map((n) => {
                  const m = lotMoney(s, product, n);
                  return (
                    <tr key={n}>
                      <td>{n}</td><td>{m ? `${+(n * m.cv).toFixed(4)} ${m.unit}` : "—"}</td>
                      <td>{m ? cell(m.value) : "—"}</td><td>{m ? cell(m.margin) : "—"}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <p className="ld-sz-note">{`A trade takes 1 to ${max} lots and at most ${dol(cap)} of ${asset}. Value is the ${asset} the trade holds; margin is what the wallet sets aside for it. A trade that hits its stop loses its lots × ${one ? one.cv : 0.001} × the stop's distance in dollars, plus fees (a stop $30 away: about 3 cents a lot).`}</p>
        </div>
        <div className="ld-sz-block">
          <h5>Each strategy&apos;s size</h5>
          <div className="ld-sz-x">
            <table className="ld-sz-table">
              <thead><tr><th className="l">Strategy</th><th>Lots</th><th className="l">Set in dollars a trade</th><th>Now</th></tr></thead>
              <tbody>
                {rows.map(({ p, n, m }) => {
                  const key = pkey(p);
                  const k = lotsFor(Number(want[key]));
                  const km = k ? lotMoney(s, p.product, k) : null;
                  return (
                    <tr key={key}>
                      <td className="l"><b>{p.acct}</b><div className="ld-sub">{p.name.replace(/^Gold Desk H1: /, "")}</div></td>
                      <td>{n}</td>
                      <td className="l">
                        <span className="ld-sz-in">
                          <span aria-hidden="true">$</span>
                          <input type="number" min={0} step="any" inputMode="decimal" aria-label={`${p.acct}: dollars of ${asset} a trade`}
                            placeholder={one ? (n * one.value).toFixed(2) : ""} value={want[key] ?? ""} disabled={!onPick || busy}
                            onChange={(e) => setWant((w) => ({ ...w, [key]: e.target.value }))} />
                          <button type="button" className="ld-lot-save" disabled={!onPick || busy || !k || k === n}
                            onClick={() => { if (k) onPick?.(p, { contracts: k }); }}>{k ? `Use ${k} lot${k === 1 ? "" : "s"}` : "Use"}</button>
                        </span>
                        {km ? <div className="ld-sub">{`= ${k} lot${k === 1 ? "" : "s"}: ${dol(km.value)} of ${asset}${inrIn(km.value, fx)}, ${dol(km.margin)} of margin${inrIn(km.margin, fx)}`}</div> : null}
                      </td>
                      <td>{now(lotLine(m))}</td>
                    </tr>
                  );
                })}
              </tbody>
              <tfoot>
                <tr>
                  <td className="l"><b>{`All ${rows.length}, if all are in a trade at once`}</b></td><td>{tot.lots}</td><td />
                  <td>{one ? now({ value: `${pair(tot.value)} of ${asset}`, margin: `margin ${pair(tot.margin)}` }) : "—"}</td>
                </tr>
              </tfoot>
            </table>
          </div>
          <p className="ld-sz-note">
            {free !== null
              ? `The wallet has ${usd(free)} free now${inrIn(free, fx)}, shared with the bitcoin and gold desks${one && tot.margin > free ? ": not enough for all of these at once (a copy then waits for margin)" : ""}. `
              : "The wallet is read once the book is live. "}
            {"A new size applies from that strategy's next signal; a trade already open keeps its size. The same lots can be set with − / + in the strategies table below."}
          </p>
        </div>
      </div>
    </section>
  );
}
/** A rank's parts in a Telegram desk's words: there the "paper record" is the channel's signals, each followed by itself. */
const tgWords = (t: string) => t.replace(/paper trade since its pick yet/g, "signal has ended since you added it").replace(/since its pick/g, "since you added it")
  .replace(/^Starting point: .*$/m, "Starting point: −0.10R a signal, as no channel was tested on past years.")
  .replace(/^Paper record: (\d+) trades?( since) it was picked(.*?) and \d+ before \(counted a quarter\): .*$/m, "Its signals: $1 ended$2 you added it$3.")
  .replace(/^Real copies against their paper twins:.*$/m, "").replace(/^Paper risk:/m, "Risk of its signals:")
  .replace(/the paper desk's costs/g, "the costs").replace(/paper record/g, "record").replace(/strategies/g, "channels").replace(/strategy/g, "channel")
  .replace(/\n{2,}/g, "\n");
/** What this desk did with a paper trade, as a badge (the reason goes under it). */
const DESK_STATE: Record<string, { label: string; cls: string }> = {
  open: { label: "Copied · open", cls: "open" }, entering: { label: "Copied · entering", cls: "open" },
  closing: { label: "Copied · closing", cls: "open" }, closed: { label: "Copied · closed", cls: "closed" },
  skipped: { label: "Skipped", cls: "skipped" }, error: { label: "Error", cls: "error" },
  before: { label: "Not copied", cls: "skipped" }, off: { label: "Not copied", cls: "skipped" },
  pending: { label: "Deciding", cls: "open" },
  // a desk that copies every paper trade (gold, 19 Nov): a copy that cannot go in yet waits; one whose paper trade
  // closed first, unseen by this desk, was missed
  waiting: { label: "Waiting to copy", cls: "open" }, missed: { label: "Not copied", cls: "skipped" },
  // one real trade a signal across the books (5 Dec 2026, night): another book listing the strategy holds it
  elsewhere: { label: "On another book", cls: "skipped" },
};
const NOTE_SVG = (
  <svg width="13" height="13" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
    <path d="M3 1.5h7l3.5 3.5v9.5H3z" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinejoin="round" />
    <path d="M10 1.5V5h3.5M5.5 8.5h5M5.5 11h4" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
  </svg>
);
/** A strategy's own note (24 Nov 2026, the owner's ask): "+ Note" opens a box under the strategy's description; a saved
 *  note shows there (with an icon by the name), Edit changes it, and Delete or an empty note removes it. Ctrl/Cmd+Enter
 *  saves, Escape cancels. */
function NoteCtl({ note, max, busy, onSave, what = "strategy" }: { note?: Note | null; max: number; busy: boolean; what?: string;
  onSave: (text: string) => Promise<boolean> }) {
  const [open, setOpen] = useState(false);
  const [draft, setDraft] = useState("");
  const text = note?.text ?? "";
  const save = async (v: string) => { if (await onSave(v.trim())) setOpen(false); };
  if (open) {
    return (
      <div className="ld-note-ed">
        <textarea value={draft} maxLength={max} rows={3} autoFocus aria-label={`Your note for this ${what}`}
          placeholder={`Your note for this ${what}`} onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => { if (e.key === "Escape") setOpen(false); else if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) save(draft); }} />
        <div className="ld-note-row">
          <button type="button" className="ld-lot-save" disabled={busy || draft.trim() === text} onClick={() => save(draft)}>Save</button>
          {text ? <button type="button" className="ld-note-del" disabled={busy} onClick={() => save("")}>Delete</button> : null}
          <button type="button" className="ld-note-x" disabled={busy} onClick={() => setOpen(false)}>Cancel</button>
          <span className="ld-dim">{draft.length}/{max}</span>
        </div>
      </div>
    );
  }
  const edit = () => { setDraft(text); setOpen(true); };
  return text ? (
    <div className="ld-note-v">{text}<button type="button" className="ld-note-e" onClick={edit}>Edit</button></div>
  ) : (
    <button type="button" className="ld-note-add" onClick={edit}>{NOTE_SVG} Note</button>
  );
}

/** A card that scrolls sideways, with a second scrollbar above it as well as the one under it (23 Nov 2026, the owner's
 *  ask for the strategies table). The two move together; the top one takes the content's width, hides when nothing
 *  overflows, and sticks to the top of the screen while the card is in view. It is a mirror, so it is kept out of the
 *  tab order and from screen readers: the card itself still scrolls as before. */
function ScrollX({ className, children }: { className: string; children: ReactNode }) {
  const top = useRef<HTMLDivElement>(null);
  const box = useRef<HTMLDivElement>(null);
  const [w, setW] = useState(0);                       // the content's width when it overflows; 0 = no top bar
  useEffect(() => {
    const b = box.current;
    if (!b) return;
    const measure = () => setW(b.scrollWidth > b.clientWidth + 1 ? b.scrollWidth : 0);
    measure();
    if (typeof ResizeObserver === "undefined") {
      window.addEventListener("resize", measure);
      return () => window.removeEventListener("resize", measure);
    }
    const ro = new ResizeObserver(measure);
    ro.observe(b);                                     // the card (the window's width) ...
    for (const el of Array.from(b.children)) ro.observe(el);   // ... and the table (its columns and rows)
    return () => ro.disconnect();
  }, []);
  useEffect(() => {                                    // a bar that just appeared starts where the card is
    if (top.current && box.current) top.current.scrollLeft = box.current.scrollLeft;
  }, [w]);
  const follow = (from: HTMLDivElement | null, to: HTMLDivElement | null) => {
    if (from && to && Math.abs(to.scrollLeft - from.scrollLeft) > 0.5) to.scrollLeft = from.scrollLeft;
  };
  return (
    <div className="ld-xwrap">
      <div ref={top} className="ld-xtop" hidden={!w} aria-hidden="true" tabIndex={-1}
        onScroll={() => follow(top.current, box.current)}>
        <div style={{ width: w }} />
      </div>
      <div ref={box} className={className} onScroll={() => follow(box.current, top.current)}>{children}</div>
    </div>
  );
}

/** A strategy's description for the strategy filters, without the source the tables show as a chip ("Gold Desk H1: ",
 *  "Gold Desk Strategy Factory: "), cut at a word to fit a dropdown. */
const shortName = (n: string | null | undefined, max = 56) => {
  const t = (n ?? "").replace(/^Gold Desk (H1|Strategy Factory):\s*/, "").trim();
  if (t.length <= max) return t;
  const cut = t.slice(0, max - 1);
  const sp = cut.lastIndexOf(" ");
  return `${(sp > max / 2 ? cut.slice(0, sp) : cut).replace(/[\s,;:·—+/-]+$/, "")}…`;
};
type NameOpt = { acct: string; n: number };
/** Strategy codes A to Z, numbers in order: SF0020 before SF0181, NJ-27 before NJ-43. */
const byCode = (a: string, b: string) => a.localeCompare(b, "en", { numeric: true });
/** The strategies among a list's rows, each with its count of rows. */
const optsOf = (rows: { acct: string }[]): NameOpt[] => {
  const m = new Map<string, number>();
  for (const r of rows) m.set(r.acct, (m.get(r.acct) ?? 0) + 1);
  return [...m.entries()].map(([acct, n]) => ({ acct, n })).sort((a, b) => byCode(a.acct, b.acct));
};
/** What a strategy filter holds: "" = every strategy; a code = that strategy; "?words" = every strategy whose code, what it
 *  does, product or source holds all the words typed (24 Nov 2026, the search). */
const SEARCH = "?";
const isSearch = (v: string) => v.startsWith(SEARCH);
const termsOf = (q: string) => q.toLowerCase().split(/\s+/).filter(Boolean);
/** The test a filter value puts on a row's strategy, given each strategy's searchable text; null = every row. */
const matcher = (v: string, hayOf: (acct: string) => string): ((acct: string) => boolean) | null => {
  if (!v) return null;
  if (!isSearch(v)) return (acct) => acct === v;
  const terms = termsOf(v.slice(1));
  return terms.length ? (acct) => { const h = hayOf(acct); return terms.every((t) => h.includes(t)); } : null;
};
/** A filter value in a sentence: "DD-01", or "strategies matching “rsi”". */
const who = (v: string, tg = false) => (isSearch(v) ? `${noun(tg, 2)} matching “${v.slice(1)}”` : v);
const SEARCH_SVG = (
  <svg className="ld-fsel-i" viewBox="0 0 16 16" aria-hidden="true" focusable="false">
    <circle cx="7" cy="7" r="4.6" fill="none" stroke="currentColor" strokeWidth="1.8" />
    <path d="M10.6 10.6 14 14" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" />
  </svg>
);
/** A list's strategy filter (24 Nov 2026, the owner's ask: "a filter option by strategy name, like in trades history", then
 *  "give the option to search it"). A search box: click it and the strategies in the list's rows drop down, A to Z, each
 *  with what it does and its count of rows; typing narrows them by code or by any word of what they do ("rsi", "dd01",
 *  "heikin", "factory"). Click one (or arrow to it and Enter) to show only it; Enter on "All N matching" shows every match.
 *  Each list keeps its own. A strategy picked earlier whose rows have since gone (its position closed, or its decisions
 *  are no longer among the latest) stays listed at 0, so the box never reads "All strategies" over a filtered list. */
function StratFilter({ label, value, onChange, opts, descOf, hayOf, counts = true, tg = false }: { label: string; value: string; tg?: boolean;
  onChange: (v: string) => void; opts: NameOpt[]; descOf: (acct: string) => string; hayOf: (acct: string) => string;
  counts?: boolean }) {
  const [open, setOpen] = useState(false);
  const [q, setQ] = useState("");                     // what is typed while the list is open
  const [hi, setHi] = useState(-1);                   // the highlighted row
  const [right, setRight] = useState(false);          // the list opens leftward when there is no room to the right
  const inp = useRef<HTMLInputElement>(null);
  const ul = useRef<HTMLSpanElement>(null);          // the list: spans, as it sits inside a heading
  const uid = `ldf${useId().replace(/[^A-Za-z0-9]/g, "")}`;
  const search = isSearch(value);
  const list = value && !search && !opts.some((o) => o.acct === value)
    ? [...opts, { acct: value, n: 0 }].sort((a, b) => byCode(a.acct, b.acct)) : opts;
  const terms = termsOf(q);
  const hits = terms.length ? list.filter((o) => { const h = hayOf(o.acct); return terms.every((t) => h.includes(t)); }) : list;
  const rows: { v: string; text: string; sub?: string; n?: number }[] = [{ v: "", text: `All ${noun(tg, 2)}` },
    ...(terms.length && hits.length > 1 ? [{ v: `${SEARCH}${q.trim()}`, text: `All ${hits.length} matching “${q.trim()}”` }] : []),
    ...hits.map((o) => ({ v: o.acct, text: o.acct, sub: descOf(o.acct), n: counts ? o.n : undefined }))];
  const m = search ? matcher(value, hayOf) : null;
  const matchN = m ? list.filter((o) => m(o.acct)).length : 0;
  const label0 = !value ? "" : search ? `“${value.slice(1)}” · ${matchN} ${noun(tg, matchN)}`
    : `${value}${descOf(value) ? ` — ${descOf(value)}` : ""}`;
  // typing highlights the best row: every match when there are several, else the one; with nothing typed, the current choice
  useEffect(() => {
    if (!open) return;
    if (terms.length) setHi(hits.length ? 1 : -1);
    else setHi(Math.max(0, rows.findIndex((r) => r.v === value)));
  }, [open, q]);
  useEffect(() => {
    if (open && hi >= 0) ul.current?.querySelector<HTMLElement>(`[data-i="${hi}"]`)?.scrollIntoView({ block: "nearest" });
  }, [open, hi]);
  const openList = () => {
    if (open) return;
    const r = inp.current?.getBoundingClientRect();
    setRight(!!r && r.left + Math.min(480, window.innerWidth - 32) > window.innerWidth - 8);
    setQ("");
    setOpen(true);
  };
  const close = () => { setOpen(false); setQ(""); setHi(-1); };
  const choose = (v: string) => { onChange(v); close(); inp.current?.blur(); };
  const onKey = (e: KeyboardEvent<HTMLInputElement>) => {
    if (e.key === "ArrowDown" || e.key === "ArrowUp") {
      e.preventDefault();
      if (!open) { openList(); return; }
      const d = e.key === "ArrowDown" ? 1 : -1;
      setHi((h) => Math.min(rows.length - 1, Math.max(0, (h < 0 ? (d > 0 ? -1 : rows.length) : h) + d)));
    } else if (e.key === "Enter") {
      e.preventDefault();
      if (open && hi >= 0 && rows[hi]) choose(rows[hi].v);
    } else if (e.key === "Escape") {
      e.preventDefault();
      close();
      inp.current?.blur();
    }
  };
  return (
    <span className={`ld-fsel${value ? " on" : ""}${open ? " open" : ""}`}>
      {SEARCH_SVG}
      <input ref={inp} type="text" role="combobox" aria-label={label} title={open ? undefined : label0 || label}
        aria-expanded={open} aria-controls={`${uid}-list`} aria-autocomplete="list"
        aria-activedescendant={open && hi >= 0 ? `${uid}-o${hi}` : undefined} autoComplete="off" spellCheck={false}
        placeholder={open ? (tg ? "Search a channel" : "Search a code or a word") : `All ${noun(tg, 2)}`} value={open ? q : label0}
        onFocus={openList} onMouseDown={() => { if (document.activeElement === inp.current) openList(); }}
        onBlur={close} onChange={(e) => setQ(e.target.value)} onKeyDown={onKey} />
      {value ? (
        <button type="button" className="ld-fsel-x" aria-label={`Show all ${noun(tg, 2)}`} title={`Show all ${noun(tg, 2)}`}
          onMouseDown={(e) => e.preventDefault()} onClick={() => choose("")} />
      ) : <span className="ld-fsel-c" aria-hidden="true" />}
      {open && (
        <span ref={ul} id={`${uid}-list`} role="listbox" aria-label={label} className={`ld-fsel-list${right ? " r" : ""}`}
          onMouseDown={(e) => e.preventDefault()}>
          {rows.map((r, i) => (
            <span key={r.v || "*"} id={`${uid}-o${i}`} data-i={i} data-v={r.v} role="option" aria-selected={r.v === value}
              className={`ld-fsel-o${i === hi ? " hi" : ""}${r.v === value ? " cur" : ""}${i === 0 || isSearch(r.v) ? " all" : ""}`}
              onMouseMove={() => { if (hi !== i) setHi(i); }} onClick={() => choose(r.v)}>
              <b>{r.text}</b>
              {r.sub ? <span className="ld-fsel-d">{r.sub}</span> : null}
              {r.n !== undefined ? <span className="ld-fsel-n">{r.n}</span> : null}
            </span>
          ))}
          {terms.length && !hits.length ? (
            <span className="ld-fsel-o ld-fsel-none" role="option" aria-disabled="true" aria-selected={false}>
              {`No ${noun(tg)} matches “${q.trim()}”`}</span>
          ) : null}
        </span>
      )}
    </span>
  );
}

/** A Main Desk strategy that is also on a desk with a Delta sub-account of its own, the Premium Crypto or Premium Gold
 *  Desk (9 Dec 2026, the owner: label it under its name). Carries that desk's name, tab and state, and the strategy's
 *  own switch and lots there. Keyed by `acct|mkt`. */
export type AlsoOn = { label: string; view: string; mode: LiveStatus["mode"]; on: boolean; lots: number | null };
function AlsoOnTags({ list }: { list?: AlsoOn[] }) {
  if (!list?.length) return null;
  return (
    <div className="ld-also-row">
      {list.map((a) => (
        <a key={a.view} className="ld-also" href={`/delta-live?view=${a.view}`}
          title={`Also on the ${a.label}: it trades real money there too, on that desk's own Delta sub-account, at that desk's own switch and lots. Open its tab.`}>
          <span className="ld-also-d" aria-hidden="true">●</span>{`Also on ${a.label}`}
          <span className="ld-also-s">{a.mode === "shadow" ? "shadow" : a.mode !== "live" ? "desk off" : !a.on ? "switched off there"
            : `live · ${a.lots ?? 1} lot${(a.lots ?? 1) === 1 ? "" : "s"}`}</span>
        </a>
      ))}
    </div>
  );
}

type SFilter = "all" | "copied" | "skipped" | "not";
const copied = (x: Signal) => ["open", "entering", "closing", "closed"].includes(x.desk.status);
const notCopied = (x: Signal) => ["before", "off", "missed"].includes(x.desk.status);

/** The strategies table's columns after Rank, Strategy, Trading and Lots, in groups (29 Nov 2026, night). */
type ColGroup = "exp" | "chance" | "rank2" | "paperNow" | "hist" | "tdays" | "inv" | "money" | "invRet" | "results"
  | "days" | "paperSoFar" | "factors";
/** "classic": the order of 21-29 Nov (the Premium Strategies page's copy of the gold desk keeps it). "delta": the owner's
 *  order on the Delta Exchange Live Trading module - Capital invested, Returns, Return % on capital and the real results
 *  first, then the rank's figures and the paper side; a second book's history on its other desk last.
 *  7 Dec 2026, the owner: "put Net P&L, Return % and Avg % / trading day after the Returns column, the rest as they are,
 *  in the complete Delta Exchange Live Trading module". On "delta" those three ("money") follow Capital invested and
 *  Returns, then Return % on capital ("invRet") and the other results; "classic" keeps them inside its groups.
 *  The same evening: "also Trading days after Lots, before Capital invested, as a duplicate; keep the one after t-stat"
 *  ("tdays", on "delta" only). */
export type ColOrder = "classic" | "delta";
const COL_ORDER: Record<ColOrder, ColGroup[]> = {
  classic: ["exp", "chance", "rank2", "paperNow", "hist", "inv", "results", "factors", "paperSoFar"],
  delta: ["tdays", "inv", "money", "invRet", "results", "days", "exp", "chance", "rank2", "paperNow", "paperSoFar", "hist"],
};

const NO_PICKS: [string, number][] = [];
/** The table has these two from before. */
const FACTORS_HAD: FactorCol[] = ["pf", "t"];
/** A strategy's real trades for the factor columns, in dollars after Delta's fees. */
const realFacts = (r: Results | null | undefined, n: number, days: StripDay[] | null, more: { n: number; x: Extra } | undefined): Facts => ({
  closed: r ? n : 0, realised: r?.net_usd ?? 0, net: r?.net_usd ?? 0, won: r?.won_usd ?? null, lost: r?.lost_usd ?? null, capital: null, days, x: more?.n === n ? more.x : null,
  ddMoney: Math.abs(r?.max_dd_usd ?? 0), where: "real trades", money: (x) => usd(x, true) });

/** What the page shows, given the desk's status: no state of its own beyond its props (and the trade-log filter). */
export function LiveDeltaView({ s, now, pin, setPin, remember, setRemember, saved, ask, pendingRisk, busy, msg, onToggle,
  onShadow, onFlatten, onRisk, onSubmitPin, onCancel, onForgetPin, intro, onPick, pickBusy = null, pendingPick = null, pickMsg = null, notes = null, onNote, noteBusy = null,
  noteMax = 1000, scope = null, cols = "classic", onCloseTrade, closeBusy = null, closeMsg = null, onBookClosed,
  bookBusy = null, alsoOn = null, addTo = null, onDelete }: {
  s: LiveStatus; now: number; pin: string; setPin: (v: string) => void; remember: boolean; setRemember: (v: boolean) => void;
  saved: boolean; ask: Ask; pendingRisk: number | "min" | null; busy: string | null; msg: string | null; onToggle: () => void;
  onShadow: () => void; onFlatten: () => void; onRisk: (r: number | "min") => void; onSubmitPin: () => void; onCancel: () => void;
  onForgetPin: () => void; intro?: ReactNode;
  // each strategy's own lots and switch (23 Nov): absent, the table shows them read-only
  onPick?: (p: Pick, change: { contracts?: number; on?: boolean }) => void; pickBusy?: string | null; pendingPick?: PickChange | null;
  pickMsg?: string | null;
  // each strategy's own note (24 Nov): null on a server without the notes routes, and then no note control is shown
  notes?: Record<string, Note> | null; onNote?: (p: Pick, text: string) => Promise<boolean>; noteBusy?: string | null;
  noteMax?: number;
  // a view of the gold desk (29 Nov, evening): s then holds only its strategies and their trades; null = the whole desk
  scope?: ScopeInfo | null;
  // the strategies table's column order (29 Nov, night): "delta" on the Delta Exchange Live Trading module
  cols?: ColOrder;
  // one open real trade closed now (2 Dec 2026, the owner's ask): the Delta Exchange Live Trading module passes it;
  // absent, the open positions show no Close now button
  onCloseTrade?: (t: LiveTrade) => void; closeBusy?: string | null; closeMsg?: string | null;
  // an open trade Delta no longer holds booked closed with no order (3 Dec 2026): the Delta Exchange Live Trading module
  // passes it; absent, the open positions are shown as before
  onBookClosed?: (t: LiveTrade, x: BookTrade, r: BooksRow) => void; bookBusy?: string | null;
  // the Main Desk's strategies also on the Premium Crypto or Premium Gold Desk, by acct|mkt (9 Dec 2026): each is
  // labelled under its name in the strategies table; absent, no label
  alsoOn?: Record<string, AlsoOn[]> | null;
  // the desks a strategy can be added to from its row (10 Dec 2026, the owner: the Delta page's Main Desk offers the
  // Premium Gold Desk for gold, the Premium Crypto Desk for crypto); absent, no control
  addTo?: PageDeskKey[] | null;
  // switched-off strategies deleted from this desk with their data (25 Dec 2026): the Delta Exchange Live Trading module
  // passes it; absent, no Delete button
  onDelete?: (ps: Pick[]) => Promise<boolean>;
}) {
  const [filter, setFilter] = useState<Filter>("all");
  const [picking, setPicking] = useState(false);                              // ticking strategies to delete together
  const [ticked, setTicked] = useState<ReadonlySet<string>>(new Set());       // the ones ticked, acct|mkt
  const stratTable = useRef<HTMLTableElement>(null);
  const pagePicks = usePagePicks(!!addTo?.length);      // what those desks list, read once for every row (DeltaAddPick)
  const isLive = s.mode === "live";
  const tg = isTg(s.desk);                        // Delta Live Telegram Trading: channels and their signals (1 Jan 2027)
  const pinNeeded = s.pin_required !== false;     // an older server, or one with PREMIUM_LIVE_REQUIRE_PIN=1
  const m = MODE[s.mode] ?? MODE.off;
  const L = s.limits;
  // the risk a trade the owner picks, whole dollars from the server's minimum to its cap; shown once the server offers it
  const risks = L.risk_cap_usd ? [1, 2, 3, 4, 5].filter((r) => r >= (L.risk_min_usd ?? 1) && r <= (L.risk_cap_usd ?? 5)) : [];
  const oneContract = L.sizing === "min";       // one contract a trade, the smallest order (the default from 15 Nov)
  const lotsSet = s.picks.filter((p) => (p.cfg?.contracts ?? 1) > 1).length;     // strategies set above one contract (23 Nov)
  const sizeText = tg && oneContract
    ? `each channel's own lots, 1 lot a signal unless set higher${lotsSet ? ` (${lotsSet} ${noun(tg, lotsSet)} set higher)` : ""}`
    : oneContract
    ? (lotsSet ? `each strategy's own lots, 1 contract unless set higher in the strategies table (${lotsSet} ${lotsSet === 1 ? "strategy" : "strategies"} set higher)`
      : "1 contract a trade (the smallest order Delta allows)")
    : `${usd(L.risk_usd)} risked a ${tg ? "signal" : "trade"}`;
  const canClose = !!L.close_trade && !!onCloseTrade;   // a server that closes one trade, on the Delta module (2 Dec)
  // 3 Dec 2026: this desk's open trades that Delta no longer holds (closed there outside this app), from the account
  // check every desk's status carries; only on the Delta module and a server that books them
  const canBook = !!L.book_closed && !!onBookClosed;
  const notOnDelta = useMemo(() => {
    const m = new Map<string, { x: BookTrade; r: BooksRow }>();
    if (!canBook) return m;
    for (const r of s.books?.rows ?? []) {
      if (!r.show) continue;
      for (const x of r.book ?? []) if (x.desk === s.desk && x.bookable) m.set(x.id, { x, r });
    }
    return m;
  }, [canBook, s.books, s.desk]);
  const canPick = !!L.pick_cfg && !!onPick;     // a server that takes each strategy's own lots and switch
  const canDelete = !!L.delete_pick && !!onDelete;      // ... and deletes a switched-off one (25 Dec 2026)
  const heldHere = new Set(s.open.map((t) => `${t.acct}|${t.mkt}`));    // a trade still open on this desk: not yet
  const noDayStop = L.daily_stop_on === false;   // a desk that copies every signal (19 Nov)
  const noCap = L.contract_cap_on === false;
  const live = s.totals.live;
  // 6 Dec 2026 (the owner: "all set addition should happen at the strategy level"): this book's boxes and results count
  // its strategies' real trades on every book that lists them (the server's strategy_level); its own record (live,
  // s.today, s.open) still drives its controls and Close now, and the page's all-desks boxes add up every book's own,
  // so each real trade counts once there. An older server: its own record, as before.
  const SL = s.strategy_level ?? null;
  const lvTotals = SL?.totals ?? live;
  const lvToday = SL ? SL.today : s.today.live;
  const R = SL ? SL.results : s.results;        // the desk's real-money results (21 Nov); undefined on an older server
  const oneMargin = s.recent.find((t) => t.contracts === 1 && t.plan?.margin_usd)?.plan?.margin_usd;
  const span = spanDays(R?.first_at, now);
  const days = R?.by_day ?? [];
  const best = days.reduce<(typeof days)[number] | null>((a, d) => (!a || d.pnl_usd > a.pnl_usd ? d : a), null);
  const worst = days.reduce<(typeof days)[number] | null>((a, d) => (!a || d.pnl_usd < a.pnl_usd ? d : a), null);
  const dayLeft = L.daily_stop_usd + s.today.live;
  const dayUsed = Math.min(100, Math.max(0, (-s.today.live / (L.daily_stop_usd || 1)) * 100));
  // 6 Dec 2026: with the other books' open trades of its strategies (read only here: each is closed from its own book)
  const openAll = SL?.open.length ? [...s.open, ...SL.open] : s.open;
  const openPnl = openAll.reduce((a, t) => a + (t.unrealised_usd ?? 0), 0);
  const showShadow = s.mode === "shadow" || s.totals.shadow.trades > 0 || s.totals.shadow.skipped > 0;
  // when each strategy joined this desk (its record's time), to tell a paper trade from before it apart from a missed one
  const joined = useMemo(() => Object.fromEntries(s.picks.map((p) => [`${p.acct}|${p.mkt}`,
    (Date.parse(p.picked_at ?? s.picked_at) || 0) / 1000])), [s.picks, s.picked_at]);
  const kinds = useMemo(() => new Map(s.recent.map((t) => [t.id, skipKind(t, joined)])), [s.recent, joined]);
  const decCounts = (rows: LiveTrade[]) => ({
    all: rows.length,
    real: rows.filter((t) => t.status !== "skipped" && t.status !== "error").length,
    skipped: rows.filter((t) => t.status === "skipped" && kinds.get(t.id) !== "before").length,
    before: rows.filter((t) => kinds.get(t.id) === "before").length,
    error: rows.filter((t) => t.status === "error").length,
  });
  // the wallet tile: a Telegram desk shows its sub-account's money before it ever went live too (read every minute)
  const own = tg ? s.subaccount?.wallet : null, purse = own ?? s.wallet, purseAt = own ? s.subaccount?.at ?? null : s.wallet_at;
  const counts = decCounts(s.recent);                  // every latest decision: the "Signals not taken" tile
  // each list's own strategy filter (24 Nov, StratFilter): "" = all strategies; the chips then count within it
  const [dName, setDName] = useState("");
  const [pName, setPName] = useState("");
  const [sName, setSName] = useState("");
  const [oName, setOName] = useState("");
  const [hName, setHName] = useState("");
  // each strategy's description for the filters' lists: its pick's, else a trade's own (a strategy no longer picked)
  const descs = useMemo(() => {
    const m = new Map<string, string>();
    for (const p of s.picks) if (!m.has(p.acct)) m.set(p.acct, shortName(p.name));
    for (const t of [...s.open, ...s.recent]) if (!m.has(t.acct) && t.name) m.set(t.acct, shortName(t.name));
    return m;
  }, [s.picks, s.open, s.recent]);
  const descOf = (acct: string) => descs.get(acct) ?? "";
  // what a search looks through for each strategy: its code (also without the dash), what it does, its product and source
  const hays = useMemo(() => {
    const m = new Map<string, string>();
    const add = (acct: string, ...parts: (string | null | undefined)[]) =>
      m.set(acct, `${m.get(acct) ?? `${acct} ${acct.replace(/[^A-Za-z0-9]/g, "")}`} ${parts.filter(Boolean).join(" ")}`.toLowerCase());
    for (const p of s.picks) add(p.acct, p.name, p.product, p.src === "gold_h1" ? "Gold Desk H1" : p.src === "gold_sf" ? "Strategy Factory" : "");
    for (const t of [...s.open, ...s.recent]) if (!m.has(t.acct)) add(t.acct, t.name, t.product);
    for (const x of s.signals ?? []) if (!m.has(x.acct)) add(x.acct, x.mkt);
    return m;
  }, [s.picks, s.open, s.recent, s.signals]);
  const hayOf = (acct: string) => hays.get(acct) ?? acct.toLowerCase();
  const dm = matcher(dName, hayOf), pm = matcher(pName, hayOf), sm = matcher(sName, hayOf), om = matcher(oName, hayOf);
  const recentN = dm ? s.recent.filter((t) => dm(t.acct)) : s.recent;
  const dCounts = dm ? decCounts(recentN) : counts;
  const shown = recentN.filter((t) => filter === "all" ? true : filter === "real" ? t.status !== "skipped" && t.status !== "error"
    : filter === "skipped" ? t.status === "skipped" && kinds.get(t.id) !== "before"
    : filter === "before" ? kinds.get(t.id) === "before" : t.status === filter);
  // the strategies' own paper side (18 Nov): undefined on an older server, null when it could not be read
  const [pf, setPf] = useState<PFilter>("all");
  const [sf, setSf] = useState<SFilter>("all");
  const hasPaper = s.picks.some((p) => p.paper !== undefined);
  const pickCounts = (ps: Pick[]) => ({
    all: ps.length, inTrade: ps.filter(inTrade).length,
    real: ps.filter((p) => (p.live?.trades ?? 0) + (p.live?.open ?? 0) > 0).length,
    waiting: ps.filter((p) => !inTrade(p)).length, off: ps.filter(isOff).length,
  });
  const pCounts = pickCounts(s.picks);                 // the whole desk: the "On paper now" tile
  const picksN = pm ? s.picks.filter((p) => pm(p.acct)) : s.picks;
  const pfCounts = pm ? pickCounts(picksN) : pCounts;
  const hasRank = s.picks.some((p) => !!p.rank);
  // 29 Nov 2026: a server that ranks by tier (the research's criteria); an older one keeps the 23 Nov columns
  const rank2 = s.picks.some((p) => !!p.rank?.tier);
  const tierCount = TIER_KEYS.reduce((m, t) => ({ ...m, [t]: s.picks.filter((p) => p.rank?.tier === t).length }),
    {} as Record<Tier, number>);
  const luck = s.picks.find((p) => p.rank?.luck_bar !== undefined)?.rank;
  const hasCfg = s.picks.some((p) => p.cfg !== undefined);
  // 27 Nov 2026: capital invested, returns and the % on it, once the server sends them (an older one: no such columns)
  const hasInv = s.results?.invested_usd !== undefined || s.picks.some((p) => p.results?.invested_usd !== undefined);
  const fxNow = s.usd_inr?.rate ?? null;
  // a view of the gold desk (29 Nov, evening): its results added up, and a best-performers view keeps its own order
  const sc = scope ? SCOPES[scope.key] : null;
  const sum = scope ? scopeSum(s.picks) : null;
  const provenN = s.picks.filter((p) => p.rank?.tier === "proven").length;
  // in rank order when the server ranks them (23 Nov), a best-performers view by real profit (29 Nov); the app-wide
  // sorter can re-sort by any column
  const picksShown = picksN.filter((p) => pf === "all" ? true : pf === "inTrade" ? inTrade(p)
    : pf === "real" ? (p.live?.trades ?? 0) + (p.live?.open ?? 0) > 0 : pf === "off" ? isOff(p) : !inTrade(p))
    .slice().sort(sc?.best ? byNet : (a, b) => (a.rank?.pos ?? 1e9) - (b.rank?.pos ?? 1e9));
  // Only a switched-off strategy with no trade open here can be ticked or deleted, whatever was ticked before: one switched
  // ON since, or in a trade, or gone, drops out of what is selected by itself (and the server refuses it too).
  const free = canDelete ? s.picks.filter((p) => isOff(p) && !heldHere.has(pkey(p))) : [];
  const selected = picking ? free.filter((p) => ticked.has(pkey(p))) : [];
  const deleting = pickBusy === DELETING || (selected.length === 1 && pickBusy === pkey(selected[0]));
  const tick = (keys: string[], on: boolean) => setTicked((m) => {
    const n = new Set(m);
    for (const k of keys) if (on) n.add(k); else n.delete(k);
    return n;
  });
  const tickShown = () => {
    // what the reader sees: the filters over the table and on its columns hide rows in the page only (LeaderboardTools),
    // so the rows themselves are asked, not this list
    const seen = new Set(Array.from(stratTable.current?.querySelectorAll<HTMLElement>("tr[data-pk]") ?? [])
      .filter((tr) => tr.getClientRects().length > 0).map((tr) => tr.dataset.pk));
    tick(free.map(pkey).filter((k) => seen.has(k)), true);
  };
  const stopPicking = () => { setPicking(false); setTicked(new Set()); };
  const sig = s.signals ?? [];
  const sOpts = optsOf(sig);
  const sigN = sm ? sig.filter((x) => sm(x.acct)) : sig;
  const sCounts = { all: sigN.length, copied: sigN.filter(copied).length, skipped: sigN.filter((x) => x.desk.status === "skipped"
    || x.desk.status === "error").length, not: sigN.filter(notCopied).length };
  const sigShown = sigN.filter((x) => sf === "all" ? true : sf === "copied" ? copied(x)
    : sf === "skipped" ? x.desk.status === "skipped" || x.desk.status === "error" : notCopied(x));
  const oOpts = optsOf(openAll);
  const openShown = om ? openAll.filter((t) => om(t.acct)) : openAll;
  const openShownPnl = openShown.reduce((a, t) => a + (t.unrealised_usd ?? 0), 0);
  const dOpts = optsOf(s.recent);
  // 28 Nov 2026: a second book (the Premium 7 tab) shows its strategies' real trades on the desk they came from
  const hist = s.history ?? null;
  const histLabel = hist ? (hist.desk === "crypto" ? "bitcoin desk" : hist.desk === "gold" ? "gold desk" : hist.title) : "";
  const multiBook = (hist?.desks?.length ?? 0) > 1;     // 5 Dec 2026: from more than one other book - each row names its book
  const hOpts = hist ? optsOf(hist.trades) : [];
  const hm = matcher(hName, hayOf);
  const histShown = hist ? (hm ? hist.trades.filter((t) => hm(t.acct)) : hist.trades) : [];
  const HR = hist?.results ?? null;
  const pv = s.paper_view;
  // 2 Dec 2026: each strategy's real-money days (deltaDays.ts), on this module only; read again when a shown strategy
  // closes a real trade. A server without the route ("missing"): no such columns, as before.
  const isDelta = cols === "delta";
  const closedN = s.picks.reduce((a, p) => a + (p.results?.trades ?? 0), 0);
  const dd = useDeskDays(isDelta ? s.desk : undefined, String(closedN));
  // the factor columns of the Premium Strategies page's copy (2 Jan 2027, factors.tsx); the Delta module's tables have none
  const fDays = useDeskDays(isDelta ? undefined : s.desk, String(closedN));
  const fMore = useRealExtras(isDelta ? undefined : s.desk, isDelta ? NO_PICKS : s.picks.map((p) => [pkey(p), p.results?.trades ?? 0]));
  const showDays = isDelta && !!s.desk && dd.state !== "missing";
  // 25 Dec 2026, night: the strategies as the combined view takes them - each one's real results and days (the ones its row
  // shows) and its open real trades. What is ticked is kept apart (selStore), so a tick does not redraw this table.
  const together = showDays && s.picks.length > 1;
  const combo = useMemo<ComboItem[]>(() => {
    if (!together) return [];
    const open = new Map<string, LiveTrade[]>();
    for (const t of [...s.open, ...(s.strategy_level?.open ?? [])]) {
      if (t.mode !== "live") continue;                  // a desk's test trades (shadow) are not real money
      const k = `${t.acct}|${t.mkt}`;
      open.set(k, [...(open.get(k) ?? []), t]);
    }
    return s.picks.map((p) => {
      const k = pkey(p);
      return { id: k, key: k, desk: s.desk!, acct: p.acct, name: p.name, product: tg && p.mkt === "CRYPTO" ? "Crypto" : p.product, on: !isOff(p), res: p.results ?? null,
        days: (dd.days?.[k] ?? []).map((d) => ({ date: d.date, pnl: d.pnl, trades: d.trades ?? 0, wins: d.wins ?? 0 })), open: open.get(k) ?? [] };
    });
  }, [together, s, dd.days, tg]);
  // 1 Jan 2027 (the owner's ask): a strategy's paper row of the Premium Strategies page right under its real-money row
  const prem = usePremiumView();
  const premiumOn = isDelta;      // on a Telegram desk: the channel's row of Telegram signals (2 Jan 2027)
  const ticks = selStore(`${s.desk ?? ""}${scope ? `:${scope.key}` : ""}`);
  // 3 Dec 2026 (the owner): the whole group's daily performance at the top of each tab - a desk's own tab from the
  // desk's record (the server's by_day, every trade of the desk), a view from its strategies' own days added up
  const groupDays = useMemo<StripDay[] | null>(() => {
    if (!isDelta) return null;
    if (!scope) return R?.by_day?.length ? R.by_day.map((d) => ({ date: d.day, pnl: d.pnl_usd, trades: d.trades })) : null;
    if (!dd.days) return null;
    const m = new Map<string, StripDay>();
    for (const p of s.picks) {
      for (const d of dd.days[pkey(p)] ?? []) {
        const x = m.get(d.date) ?? { date: d.date, pnl: 0, trades: 0 };
        x.pnl += d.pnl;
        x.trades = (x.trades ?? 0) + (d.trades ?? 0);
        m.set(d.date, x);
      }
    }
    return m.size ? [...m.values()].sort((a, b) => a.date.localeCompare(b.date)) : null;
  }, [isDelta, scope, R, dd.days, s.picks]);
  const [dbd, setDbd] = useState<DbdTarget | null>(null);
  const closeDbd = useCallback(() => setDbd(null), []);
  // a strategy's View all details, the same from its button and from its Equity curve cell (13 Dec 2026)
  const dbdOf = (p: Pick): DbdTarget => deltaDbdTarget(s, p);
  // the Equity curve cells are memoised, so they get one lasting handler that opens the row's latest details
  const openRef = useRef<(key: string) => void>(() => {});
  useEffect(() => {
    openRef.current = (key: string) => {
      const p = s.picks.find((x) => pkey(x) === key);
      if (p) setDbd(dbdOf(p));
    };
  });
  const openDetails = useCallback((key: string) => openRef.current(key), []);
  // the strategies table's columns after Rank, Strategy, Trading and Lots, in groups (29 Nov 2026, night): COL_ORDER[cols]
  // lays them out - the owner's order on the Delta Exchange Live Trading module, the order of 21-29 Nov elsewhere
  const heads: Record<ColGroup, ReactNode> = {
    exp: hasRank ? <th title="Expected net R a trade (R = what a trade risks at its stop)">Exp. R / trade</th> : null,
    chance: hasRank && !rank2 ? <th title="How likely the expected R is above zero">Chance &gt; 0</th> : null,
    rank2: rank2 ? (
                <>
                  <th title="How likely its record since the pick is real, not luck: compared with the best that luck alone gives among this desk's strategies (the Deflated Sharpe Ratio). Worked out from 30 trades since the pick.">Chance after luck</th>
                  <th title="Paper trades since it was picked, and about how many its expected R needs to pass the luck check at 95%">Trades since pick</th>
                  <th className="l" title="2× costs, One trade, Uneven, Fading, Overlap (see the note under the table). They never move the order.">Warnings</th>
                  <th title="Expected R × its paper trades a day × what one of its trades risks at its stop at its lots now, in dollars and rupees. An estimate.">$ a day</th>
                  <th title="Its paper record's worst fall from a peak, in R, and in dollars at its lots now: for sizing its lots, not for ranking">Paper drawdown (R)</th>
                </>
    ) : null,
    paperNow: hasPaper ? <th className="l">Paper now</th> : null,
    hist: hist ? (
                <>
                  <th title={`Every real trade of the strategy on the ${histLabel}, closed (its open ones in the tooltip): its history there, not this book's own`}>{`Trades on the ${histLabel}`}</th>
                  <th title={`Share of its closed real trades on the ${histLabel} that made money`}>Won there</th>
                  <th title={`Net P&L of its closed real trades on the ${histLabel}, after Delta's fees, in dollars and rupees`}>Net P&amp;L there</th>
                </>
    ) : null,
    inv: hasInv ? (
                <>
                  <th title="Every real trade's margin added up so far, closed and open (each trade's contracts × its fill price ÷ the leverage), in dollars and rupees">Capital invested</th>
                  <th title="What that capital returned so far: the closed trades' net P&L after Delta's fees, plus the open trades' P&L now, in dollars and rupees">Returns</th>
                  {!isDelta ? <th title="Returns ÷ Capital invested">Return % on capital</th> : null}
                </>
    ) : null,
    // the Delta module: Trading days again right after Lots (7 Dec 2026; the one after t-stat stays)
    tdays: isDelta ? <th title="IST days on which one of its real trades closed (also after t-stat)">Trading days</th> : null,
    // the Delta module: Net P&L, Return % and Avg % / trading day right after Returns (7 Dec 2026)
    money: isDelta ? <><th>Net P&amp;L</th><th>Return %</th><th>Avg % / trading day</th></> : null,
    invRet: isDelta && hasInv ? <th title="Returns ÷ Capital invested">Return % on capital</th> : null,
    results: isDelta ? (
      <>
        <th>Trades</th><th>Win %</th><th>PF</th><th>t‑stat</th><th>Trading days</th><th>Open now</th>
      </>
    ) : (
      <>
        <th>Trades</th><th>Win %</th><th>PF</th><th>t‑stat</th><th>Net P&amp;L</th><th>Return %</th><th>Trading days</th>
        <th>Avg % / trading day</th><th>Open now</th>
      </>
    ),
    days: showDays ? (
                <>
                  <th className="l" title="One box per IST day on which one of its real trades closed, numbered with the day of the month and read oldest to latest: green in profit after Delta's fees, red in loss, grey flat; the latest day is outlined. The latest 12 show; +N more days shows the rest.">Daily performance</th>
                  <th className="l" title="Its own trading calendar, one month at a time: the latest month with a closed real trade first, ‹ › for the others, the month's return beside its name. A day on which one of its real trades closed shows its date and, under it, that day's net return after Delta's fees on the most margin it held at one time (the basis View all details uses), shaded green or red by its size against its biggest day; a day without one shows only its date; the latest day is outlined. Hover a day for its card. Sorts by the return of the month it shows first.">Monthly performance</th>
                  <th className="l" title="The running total of its closed real trades' net P&L after Delta's fees, by IST close day, from 0 at its first real trade: the same curve as its full Equity curve in View all details, which the last value always equals. Open trades are not in it. Green above zero, red below. Hover the line for a day's total; click it for the full curve and its day-by-day record. Sorts by the total.">Equity curve</th>
                  <th title="Days in profit, of the days with a closed real trade">Win days</th>
                  <th title="Days in loss, of the days with a closed real trade">Loss days</th>
                  <th title="Days in profit as a share of the days with a closed real trade; the bar shows profit, flat and loss days">Win/Loss %</th>
                </>
    ) : null,
    factors: isDelta ? null : <FactorThs skip={FACTORS_HAD} />,
    paperSoFar: hasPaper ? <th className="l">Paper so far</th> : null,
  };
  return (
    <div className="ld">
      <div className="ld-warn" role="note">
        <b>{`Real money, on ${noun(tg, 2)} that are not proven.`}</b>{" "}
        {intro ?? <>Since 8 Nov the paper desk&apos;s bitcoin strategies lost a combined −397R and its gold strategies −166R.</>}{" "}
        {s.picks.length || !s.subaccount ? verdict(s.picks, tg) : null}{" "}
        {tg ? `The size is ${sizeText}. Every signal that reaches its entry price becomes a real position: no daily loss stop.`
          : noDayStop ? `The size is the one chosen for this: ${sizeText}, and every signal becomes a real position: no daily loss stop.`
          : `The size is the one chosen for this: ${sizeText} and a ${usd(L.daily_stop_usd)} daily loss stop.`}
      </div>

      <section className={`ld-card ld-status ${m.cls}`} aria-label={scope ? `The ${scope.deskName}'s state` : "Desk status and controls"}>
        <div className="ld-status-top">
          <div className="ld-head">
            <span className={`ld-mode ${m.cls}`}>{m.label}</span>
            <span className="ld-what">{tg && isLive ? "Real orders go to Delta when a new signal of these channels reaches its entry price." : m.what}</span>
          </div>
          <div className="ld-facts">
            <span>Delta keys <b className={s.keys ? "gain" : "loss"}>{s.keys ? "yes" : "no"}</b></span>
            {pinNeeded ? <span>Owner PIN set: <b className={s.pin_set ? "gain" : "loss"}>{s.pin_set ? "yes" : "no"}</b></span>
              : <span>PIN: <b>not needed</b></span>}
            <span>Checked <b>{ago(s.last_cycle_at, now)}</b> (every {L.tick_s}s)</span>
            {isLive && s.armed_at ? <span>Live since <b>{ist(s.armed_at)} IST</b></span> : null}
            {s.errors_in_row ? <span>Venue errors in a row <b className="loss">{s.errors_in_row}</b> (3 switch it off)</span> : null}
          </div>
        </div>
        {s.switched_off ? <div className="ld-alert" role="alert">Switched off: {s.switched_off}</div> : null}
        {s.last_error && s.last_error !== s.switched_off ? (
          <div className="ld-note">Last venue message ({ago(s.last_error_at, now)}): {s.last_error}</div>
        ) : null}

        <div className="ld-ctl">
          {scope && (
            // a view (29 Nov, evening): the desk's own switch, trade size and Flatten act on every strategy of the desk,
            // so they stay on its own tab; each strategy's own switch, lots and note work here as there
            <div className="ld-scope" role="note">
              <span>{`This tab shows ${s.picks.length} of the ${scope.deskName}'s ${scope.of} strategies. They trade on the ${scope.deskName} itself, so its Live trading switch, trade size and Flatten act on all ${scope.of} at once: those stay on the ${scope.mainTab} tab. Each strategy's own Trading switch, Lots and Note below work here exactly as there.`}</span>
              {scope.onMain ? <button type="button" className="ld-btn" onClick={scope.onMain}>{`Open the ${scope.mainTab} tab`}</button> : null}
            </div>
          )}
          {!scope && (
          <div className="ld-switch-row">
            <button type="button" role="switch" aria-checked={isLive} aria-label="Live trading"
              className={`ld-switch${isLive ? " on" : ""}`} disabled={!!busy || (!isLive && (!s.keys || (pinNeeded && !s.pin_set)))} onClick={onToggle}>
              <span className="ld-knob" />
            </button>
            <div className="ld-switch-text">
              <b>{isLive ? "Live trading: ON" : "Live trading: OFF"}</b>
              <span>
                {busy === "live" ? "Checking Delta and switching on…" : busy === "off" ? "Switching off…" : tg ? (isLive
                  ? "A signal posted from now on becomes a real order when its entry price is reached. Switch OFF to stop new trades; a position already open still closes at its stop, its target or when the channel says close."
                  : `Switch ON to start: real orders for the signals posted from then on, ${sizeText}.${s.picks.length ? "" : " No channel is added yet: add one in Telegram signals first."}${s.mode === "shadow" ? " A shadow test is running now: decisions are logged, nothing is sent." : ""}`)
                  : isLive
                  ? "Real orders go to Delta for every new signal. Switch OFF to stop new trades; a position already open still closes at its stop, its target or its strategy's exit."
                  : `Switch ON to start: a real order for every new signal, ${sizeText}${noDayStop ? "" : `, stopping for the day after a ${usd(L.daily_stop_usd)} loss`}.${s.mode === "shadow" ? " A shadow test is running now: decisions are logged, nothing is sent." : ""}`}
              </span>
            </div>
          </div>
          )}
          {risks.length > 0 && !scope && (
            <div className="ld-risk-row">
              <span className="ld-risk-k" id={`ld-risk-k-${s.desk ?? "desk"}`}>Trade size</span>
              <div className="ld-seg" role="radiogroup" aria-labelledby={`ld-risk-k-${s.desk ?? "desk"}`}>
                {L.sizing !== undefined && (
                  <button type="button" role="radio" aria-checked={oneContract} className={`ld-seg-b${oneContract ? " on" : ""}`}
                    disabled={!!busy} onClick={() => onRisk("min")}>{tg ? "Own lots" : "1 contract"}</button>
                )}
                {risks.map((r) => {
                  const on = !oneContract && Math.abs(L.risk_usd - r) < 0.005;
                  return (
                    <button key={r} type="button" role="radio" aria-checked={on} className={`ld-seg-b${on ? " on" : ""}`}
                      disabled={!!busy} onClick={() => onRisk(r)}>${r}</button>
                  );
                })}
              </div>
              <span className="ld-risk-s">
                {busy === "risk" ? "Saving…" : tg ? (oneContract
                  ? `Each signal takes its channel's own lots, shared out over its targets; 1 lot goes to the first target. ${s.desk === "tg_gold"
                    ? "1 lot is one XAUTUSD contract (0.001 ounce of gold)."
                    : "1 lot is about the money of one bitcoin contract (0.001 BTC), and at least one contract of the coin."} What a signal loses at its stop depends on how far away the stop is, plus fees.`
                  : "A dollar amount is the most one signal loses if its stop is hit, plus fees. A signal whose smallest order (one contract) would lose more is skipped.")
                  : oneContract
                  ? `Every trade is 1 contract, the smallest order Delta allows${canPick ? ", unless you set a strategy's own lots higher in the strategies table" : ""}. What one contract loses at its stop depends on how far away the stop is: on bitcoin usually $0.20-0.60, on gold under 5 cents, plus fees. ${noCap ? "Every signal is taken at one contract, however far its stop (a stop more than 7% away is pulled in to 7%, inside the point where Delta would liquidate at 10x)." : "A trade whose one contract would lose more than $5 is skipped."}`
                  : "A dollar amount is the most one trade loses if its stop is hit, plus about $0.10-0.30 of fees. A trade whose smallest order (one contract) would lose more is skipped."}
              </span>
            </div>
          )}
          {ask && (
            <div className="ld-ctl-row">
              <label>{ask === "live" ? "Your PIN, to switch ON" : ask === "risk" ? `Your PIN, to set ${sizeLabel(pendingRisk, tg)}`
                : ask === "pick" ? `Your PIN, to change ${pendingPick?.acct ?? `this ${noun(tg)}`}` : "Your PIN, to close every position"}
                <input type="password" autoComplete="off" inputMode="numeric" autoFocus value={pin} onChange={(e) => setPin(e.target.value)}
                  onKeyDown={(e) => { if (e.key === "Enter") onSubmitPin(); }} />
              </label>
              <label className="ld-check">
                <input type="checkbox" checked={remember} onChange={(e) => setRemember(e.target.checked)} /> Remember the PIN on this device
              </label>
              <button className={`ld-btn${ask === "live" ? " danger" : ""}`} disabled={!!busy || !pin} onClick={onSubmitPin}>
                {ask === "live" ? "Switch ON — real money" : ask === "risk" ? `Set ${sizeLabel(pendingRisk, tg)}`
                  : ask === "pick" ? `Save ${pendingPick?.acct ?? "the change"}` : "Close every position now"}
              </button>
              <button className="ld-btn" disabled={!!busy} onClick={onCancel}>Cancel</button>
            </div>
          )}
          {!scope && (
          <div className="ld-ctl-row ld-more">
            <button className="ld-btn" disabled={!!busy || isLive} onClick={onShadow} title={isLive ? "Switch live trading OFF first" : undefined}>
              {s.mode === "shadow" ? "Stop the shadow test" : "Test without orders (shadow)"}
            </button>
            <button className="ld-btn ld-btn-warn" disabled={!!busy || (pinNeeded && !s.pin_set)} onClick={onFlatten}>
              {busy === "flatten" ? "Closing…" : "Flatten every position now"}
            </button>
            {saved && pinNeeded && <button className="ld-btn" disabled={!!busy} onClick={onForgetPin}>Forget the PIN saved on this device</button>}
          </div>
          )}
          {!scope && (!s.keys || (pinNeeded && !s.pin_set)) && <p className="ld-dim">{s.subaccount && !s.keys
            ? `The API key of ${s.subaccount.title} is not on the server yet, so the switch cannot turn ON. It goes in this desk's own key file on the server, never in the repository.`
            : "Delta API keys or the owner PIN are not on the server yet, so the switch cannot turn ON. The setup script sets both and keeps them off the repository."}</p>}
          {msg && <p className="ld-msg" role="status">{msg}</p>}
        </div>
      </section>

      <div className="ld-tiles">
        {!scope && (
        <div className="ld-tile">
          <span className="ld-k">Today, real money (IST)</span>
          <span className={`ld-v ${tone(lvToday)}`}>{usd(lvToday, true)}</span>
          <span className="ld-bar" aria-hidden="true"><span style={{ width: `${dayUsed}%` }} className={dayUsed >= 75 ? "hot" : ""} /></span>
          <span className="ld-s">{noDayStop ? (tg ? "no daily loss stop: every signal is taken" : "no daily loss stop: every signal is copied") : dayLeft > 0 ? `${usd(dayLeft)} left before the ${usd(L.daily_stop_usd)} daily stop` : "daily stop reached: no new trade today"}</span>
        </div>
        )}
        {sum ? (
          <div className="ld-tile">
            <span className="ld-k">Their real trades</span>
            <span className={`ld-v ${sum.trades ? tone(sum.net) : ""}`}>{sum.trades ? usd(sum.net, true) : "—"}</span>
            <span className="ld-s">{`${sum.trades} closed · ${sum.trades ? Math.round((100 * sum.wins) / sum.trades) : 0}% won · fees ${usd(sum.fees)}`}</span>
          </div>
        ) : (
        <div className="ld-tile">
          <span className="ld-k">All real trades</span>
          <span className={`ld-v ${tone(lvTotals.pnl_usd)}`}>{usd(lvTotals.pnl_usd, true)}</span>
          <span className="ld-s">{`${lvTotals.trades} closed · ${lvTotals.trades ? Math.round((100 * lvTotals.wins) / lvTotals.trades) : 0}% won · fees ${usd(lvTotals.fees_usd)}`}</span>
        </div>
        )}
        <div className="ld-tile">
          <span className="ld-k">Open now</span>
          <span className={`ld-v ${openAll.length ? tone(openPnl) : ""}`}>{openAll.length ? usd(openPnl, true) : "0"}</span>
          <span className="ld-s">{openAll.length ? `${openAll.length} position${openAll.length === 1 ? "" : "s"} open, marked at Delta's price${openAll.length > s.open.length ? ` · ${openAll.length - s.open.length} on ${openAll.length - s.open.length === 1 ? "another book" : "other books"}` : ""}` : "no position open"}</span>
        </div>
        {hasPaper && (
          <div className="ld-tile">
            <span className="ld-k">{tg ? "Signals running now" : "On paper now"}</span>
            <span className="ld-v">{tg ? s.picks.reduce((a, p) => a + (p.paper?.open.length ?? 0), 0) : `${pCounts.inTrade} / ${pCounts.all}`}</span>
            <span className="ld-s">{tg ? `${s.telegram?.waiting ? `${s.telegram.waiting} more ${s.telegram.waiting === 1 ? "waits" : "wait"} for the entry price · ` : ""}${s.telegram?.reader.ok
              ? `channels read ${ago(pv?.at ? pv.at - (s.telegram.reader.age_s ?? 0) : null, now)}` : "the channels are not being read now: no new trade"}` : pv ? `strategies in a paper trade · paper desk ${ago(pv.at ? pv.at - (pv.paper_age_s ?? 0) : null, now)}`
              : "the paper desk could not be read just now"}</span>
          </div>
        )}
        {sum ? (
          <div className="ld-tile">
            <span className="ld-k">In profit</span>
            <span className="ld-v">{`${sum.inProfit} / ${sum.traded}`}</span>
            <span className="ld-s">{`of these ${sum.strategies === 1 ? "strategy" : "strategies"} with a closed real trade, after Delta's fees`}</span>
          </div>
        ) : (
        <div className="ld-tile">
          <span className="ld-k">{tg ? "Parts not taken" : "Signals not taken"}</span>
          <span className="ld-v">{live.skipped}</span>
          <span className="ld-s">{tg ? `parts of signals, each a trade of its own: not in within 10 minutes of the entry price, or no free money${live.errors ? ` · ${live.errors} error${live.errors === 1 ? "" : "s"}` : ""}` : `${L.follow_all ? (counts.before ? `all time · of the last ${counts.all} decisions, ${counts.before} were paper trades from before their strategy joined (never copyable) and ${counts.skipped} real skips` : "skipped: closed on paper first, too big or no balance") : "skipped as late, drifted or too big"}${live.errors ? ` · ${live.errors} error${live.errors === 1 ? "" : "s"}` : ""}`}</span>
        </div>
        )}
        <div className="ld-tile">
          <span className="ld-k">Delta wallet</span>
          <span className="ld-v">{purse ? usd(purse.balance) : "—"}</span>
          <span className="ld-s">{purse ? `${usd(purse.available)} free · read ${ago(purseAt, now)}${tg ? ` · shared with the ${s.desk === "tg_gold" ? "Premium Gold Desk" : "Premium Crypto Desk"}` : ""}` : "read when the desk goes live"}</span>
        </div>
        {showShadow && !scope && (
          <div className="ld-tile">
            <span className="ld-k">Shadow (no orders)</span>
            <span className={`ld-v ${tone(s.totals.shadow.pnl_usd)}`}>{usd(s.totals.shadow.pnl_usd, true)}</span>
            <span className="ld-s">{`${s.totals.shadow.trades} closed · ${s.totals.shadow.skipped} skipped`}</span>
          </div>
        )}
      </div>
      {SL && SL.books.length > 0 && !scope ? (
        <p className="ld-foot">{`These boxes and the results below are at the strategy level: they count this book's strategies' real trades on every book that lists them (the ${SL.books.map(bookLabel).join(", the ")} too), so a strategy in two sets adds the same figures to both. The all-desks boxes at the top of the Delta Exchange Live Trading page count each real trade once.`}</p>
      ) : null}

      {R && R.trades > 0 && (
        <section className="ld-card ld-res" aria-label="Desk results, real money">
          <div className="ld-res-head">
            <b>Desk results, real money</b>
            <span>{`${R.trades} closed trades since ${dateText(R.first_at)}${SL?.books.length ? ", its strategies' on every book that lists them" : ""} · return % is net P&L ÷ the most margin ${SL?.books.length ? "they" : "the desk"} held at one time, ${usd(R.peak_margin_usd)} at ${L.leverage}x`}</span>
          </div>
          <dl className="ld-res-grid">
            <div><dt>Trading days</dt><dd>{R.days}</dd><dd className="ld-res-s">{`of ${plural(span, "day")} since ${dateText(R.first_at)}`}</dd></div>
            <div><dt>Net P&amp;L</dt><dd className={tone(R.net_usd)}>{usd(R.net_usd, true)}</dd><dd className="ld-res-s">{`closed trades · fees ${usd(R.fees_usd)}`}</dd></div>
            <div><dt>Total return</dt><dd className={tone(R.return_pct)}>{spct(R.return_pct)}</dd><dd className="ld-res-s">{`on ${usd(R.peak_margin_usd)} of peak margin`}</dd></div>
            <div><dt>Avg % / trading day</dt><dd className={tone(R.avg_day_pct)}>{spct(R.avg_day_pct)}</dd><dd className="ld-res-s">{`${usd(R.avg_day_usd, true)} a trading day`}</dd></div>
            <div><dt>Avg % a trade</dt><dd className={tone(R.avg_trade_pct)}>{spct(R.avg_trade_pct, 3)}</dd><dd className="ld-res-s">{`${usd(R.avg_trade_usd, true)} a trade`}</dd></div>
            <div><dt>Win rate</dt><dd>{R.win_pct === null ? "—" : `${R.win_pct.toFixed(1)}%`}</dd><dd className="ld-res-s">{`${R.wins} of ${R.trades} won`}</dd></div>
            <div><dt>Profit factor</dt><dd>{R.pf === null ? "—" : num(R.pf)}</dd><dd className="ld-res-s">{R.pf === null ? "no losing trade yet" : `won ${usd(R.won_usd)} · lost ${usd(R.lost_usd)}`}</dd></div>
            <div><dt>t-stat</dt><dd>{R.trades >= MIN_T && R.t !== null ? num(R.t) : "—"}</dd><dd className="ld-res-s">{R.trades >= MIN_T ? "2 or more would hint at a real edge" : `none under ${MIN_T} trades`}</dd></div>
            <div><dt>Green days</dt><dd>{`${R.green_days} / ${R.days}`}</dd><dd className="ld-res-s">{best && worst ? `best ${usd(best.pnl_usd, true)} · worst ${usd(worst.pnl_usd, true)}` : "—"}</dd></div>
            <div><dt>Max drawdown</dt><dd className={tone(R.max_dd_usd)}>{usd(R.max_dd_usd, true)}</dd><dd className="ld-res-s">worst fall from a high, closed trades</dd></div>
            <div><dt>Best / worst trade</dt><dd>{`${usd(R.best_usd, true)} / ${usd(R.worst_usd, true)}`}</dd><dd className="ld-res-s">{`average hold ${holdText(R.avg_hold_s)}`}</dd></div>
            <div><dt>Open now</dt><dd className={R.open ? tone(R.open_usd) : ""}>{R.open ? usd(R.open_usd, true) : "0"}</dd><dd className="ld-res-s">{R.open ? `${plural(R.open, "trade")}, not in the results yet` : "no trade open"}</dd></div>
          </dl>
          {groupDays && (
            <div className="ld-res-days">
              <DayBlock days={groupDays} capital={R.peak_margin_usd || undefined} money={dollars}
                note={SL?.books.length ? "every strategy of this book together, with their real trades on the other books that list them: one box per IST day a real trade closed, net of Delta's fees; hover a box for its day"
                  : `every ${noun(tg)} of this desk together: one box per IST day a real trade closed, net of Delta's fees; hover a box for its day`} />
              <div className="ld-res-cal">
                <DayCalendar days={groupDays} capital={R.peak_margin_usd || undefined} money={dollars}
                  basis={`the desk's peak margin (${usd(R.peak_margin_usd)}, its Total return basis)`} />
              </div>
            </div>
          )}
        </section>
      )}

      {sum && sum.trades > 0 && (
        // a view's results (29 Nov, evening): each of its strategies' own results added up, only the figures that add up
        <section className="ld-card ld-res" aria-label="These strategies' results, real money">
          <div className="ld-res-head">
            <b>{`Results of these ${sum.strategies} ${sum.strategies === 1 ? "strategy" : "strategies"}, real money`}</b>
            <span>{`${sum.trades} closed trades since ${dateText(sum.first)} · each strategy's own results added up`}</span>
          </div>
          <dl className="ld-res-grid">
            <div><dt>Strategies</dt><dd>{sum.strategies}</dd><dd className="ld-res-s">{`${sum.traded} with a closed real trade · ${sum.inProfit} in profit`}</dd></div>
            <div><dt>Net P&amp;L</dt><dd className={tone(sum.net)}>{usd(sum.net, true)}</dd><dd className="ld-res-s">{`closed trades · fees ${usd(sum.fees)}`}</dd></div>
            {sum.invested !== null && sum.invested > 0 && (
              <div><dt>Return % on capital</dt><dd className={tone(sum.returns)}>{spct((100 * (sum.returns ?? 0)) / sum.invested)}</dd>
                <dd className="ld-res-s">{`${usd(sum.returns, true)} on ${usd(sum.invested)} of margin, closed and open trades`}</dd></div>
            )}
            <div><dt>Avg a trade</dt><dd className={tone(sum.net)}>{usd(sum.net / sum.trades, true)}</dd><dd className="ld-res-s">after Delta&apos;s fees</dd></div>
            <div><dt>Win rate</dt><dd>{`${((100 * sum.wins) / sum.trades).toFixed(1)}%`}</dd><dd className="ld-res-s">{`${sum.wins} of ${sum.trades} won`}</dd></div>
            <div><dt>Profit factor</dt><dd>{sum.lost > 0 ? num(sum.won / sum.lost) : "—"}</dd><dd className="ld-res-s">{sum.lost > 0 ? `won ${usd(sum.won)} · lost ${usd(sum.lost)}` : "no losing trade yet"}</dd></div>
            <div><dt>Best / worst trade</dt><dd>{`${usd(sum.best, true)} / ${usd(sum.worst, true)}`}</dd><dd className="ld-res-s">{`average hold ${holdText(sum.hold)}`}</dd></div>
            <div><dt>Open now</dt><dd className={openAll.length ? tone(openPnl) : ""}>{openAll.length ? usd(openPnl, true) : "0"}</dd><dd className="ld-res-s">{openAll.length ? `${plural(openAll.length, "trade")}, not in the results yet` : "no trade open"}</dd></div>
          </dl>
          {groupDays && (
            <div className="ld-res-days">
              <DayBlock days={groupDays} money={dollars} capital={sum.invested && sum.invested > 0 ? sum.invested : undefined}
                note={`these ${sum.strategies} ${sum.strategies === 1 ? "strategy" : "strategies"} together: each day is their own days added up, one box per IST day a real trade closed, net of Delta's fees`} />
              <div className="ld-res-cal">
                <DayCalendar days={groupDays} money={dollars} capital={sum.invested && sum.invested > 0 ? sum.invested : undefined}
                  basis={`their capital invested (${usd(sum.invested)}, the Return % on capital basis above)`} />
              </div>
            </div>
          )}
          <p className="ld-res-note">{groupDays
            ? `The return on peak margin, the t-stat and the drawdown need the timing of every trade, which the server counts for the whole desk only: they are on the ${scope?.mainTab ?? "desk's own"} tab. Each strategy's own are in the table below.`
            : `Trading days, the return on peak margin, the t-stat, green days and the drawdown need the timing of every trade, which the server counts for the whole desk only: they are on the ${scope?.mainTab ?? "desk's own"} tab. Each strategy's own are in the table below.`}</p>
        </section>
      )}

      {(s.desk === "premium_gold" || s.desk === "premium_btc" || s.desk === "premium_gold_set01") && <SizePanel s={s} onPick={canPick ? onPick : undefined} busy={!!busy || !!pickBusy} />}

      <h4 className="ld-h ld-h-row">
        <span>{tg ? (s.picks.length === 1 ? "The channel, real-money results" : `The ${s.picks.length} channels, real-money results`)
          : `The ${s.picks.length} ${sc ? sc.title : "strategies"}, real-money results`}</span>
        {(hasPaper || s.picks.length > 1 || pName) && (
          <span className="ld-filters" role="group" aria-label={`Show ${noun(tg, 2)}`}>
            {(s.picks.length > 1 || pName) && <StratFilter tg={tg} label={`Filter the ${noun(tg, 2)} by name`} value={pName} onChange={setPName}
              opts={optsOf(s.picks)} descOf={descOf} hayOf={hayOf} counts={false} />}
            {hasPaper && ([["all", "All"], ["inTrade", tg ? "Signal running" : "In a paper trade"], ["real", "With real trades"], ["waiting", tg ? "No signal running" : "Waiting"],
              ...(hasCfg ? [["off", "Switched off"] as [PFilter, string]] : [])] as [PFilter, string][]).map(([k, label]) => (
              <button key={k} type="button" className={`ld-fchip${pf === k ? " on" : ""}`} aria-pressed={pf === k}
                onClick={() => setPf(k)}>{label} <span>{pfCounts[k]}</span></button>
            ))}
          </span>
        )}
      </h4>
      {scope && sc?.best && (
        <p className="ld-best-rule" role="note">
          {`Best performers = in profit on real money after Delta's fees, with ${BEST_MIN_TRADES} or more closed trades: the ${BEST_TOP} with the most profit, best first. ${scope.qualify} of the ${scope.group} ${GROUP_NAME[sc.group]} qualify now${scope.qualify > BEST_TOP ? `; the other ${scope.qualify - BEST_TOP} are on the ${SCOPES[sc.group].label} tab` : ""}. The list changes as their trades close. `}
          {rank2 ? (provenN ? `${provenN} of them ${provenN === 1 ? "is" : "are"} Proven after the luck check.`
            : "None of them is proven after the luck check: a short record can put a strategy here by luck.")
            : "A short record can put a strategy here by luck."}
        </p>
      )}
      {pickMsg && <div className="ld-note ld-pickmsg" role="status">{pickMsg}</div>}
      {(picking || free.length > 0) && (
        <div className="ld-delall">
          <button type="button" className={`ld-fchip${picking ? " on" : ""}`} aria-pressed={picking} disabled={deleting}
            onClick={() => (picking ? stopPicking() : setPicking(true))}>{picking ? "Stop selecting" : "Select several to delete"}</button>
          <span className="ld-dim">{picking ? `Tick ${noun(tg, 2)} in the Trading column. Only switched-off ones have a box; the bar below deletes what is ticked.`
            : `${free.length} switched-off ${noun(tg, free.length)} can be deleted.`}</span>
        </div>
      )}
      {together && !picking && <ComboTools store={ticks} table={stratTable} items={combo} tg={tg} />}
      {premiumOn && s.picks.length > 0 && <PremiumAllButton view={prem} tg={tg} />}
      {premiumOn && <PremiumFeed view={prem} rows={picksShown} tg={tg} />}
      {rank2 && (
        <div className="ld-tiers" role="note" aria-label={tg ? "Channels by tier" : "Strategies by tier"}>
          {TIER_KEYS.map((t) => (
            <span key={t} className={`ld-tier ${TIERS[t].cls}`} title={tg ? tgWords(TIERS[t].what) : TIERS[t].what}>{TIERS[t].label} <b>{tierCount[t]}</b></span>
          ))}
          {luck && luck.luck_bar !== undefined && (
            <span className="ld-dim">{`Luck bar: with ${luck.luck_n} ${noun(tg, tg ? luck.luck_n : 2)} on this desk, the luckiest with no edge would show t ${luck.luck_bar.toFixed(2)}.`}</span>
          )}
        </div>
      )}
      <ScrollX className="ld-card ld-scroll">
        <table className={`ld-table ld-strats${picking ? " cmb-off" : ""}`} ref={stratTable}>
          <thead>
            <tr>{together && <th className="cmb-c"><SelHead store={ticks} table={stratTable} tg={tg} /></th>}
              {hasRank && <th title={rank2 ? "Tier first (Proven, Promising, Unproven, Likely losing), then expected R. Hover a rank for its parts; the note under the table says how."
              : "1 = most likely to make money from here (see the note under the table)"}>Rank</th>}
              <th className="l">{tg ? "Channel" : "Strategy"}</th>
              {hasCfg && <th title={`ON: every new signal of this ${noun(tg)} becomes a real trade. OFF: none; one already open still closes at its stop, target or exit.`}>Trading</th>}
              {hasCfg && <th title={tg ? "Lots a new signal of this channel takes, shared out over its targets" : "Contracts a new real trade of this strategy takes"}>Lots</th>}
              {COL_ORDER[cols].map((g) => <Fragment key={g}>{heads[g]}</Fragment>)}</tr>
          </thead>
          <tbody>
            {picksShown.map((p) => {
              const o = p.paper?.open?.[0];
              const lv = p.live;
              // the server's results (21 Nov); an older server gives only the live record
              const r = p.results;
              const n = r ? r.trades : lv?.trades ?? 0;
              const wins = r ? r.wins : lv?.wins ?? 0;
              const net = r ? r.net_usd : lv?.pnl_usd ?? 0;
              const openN = r ? r.open : lv?.open ?? 0;
              const k = p.rank;
              const k2 = rank2 && k?.tier ? k : null;     // the research's rank (29 Nov)
              const tip = k ? (tg ? tgWords(rankTip2(k)) : k2 ? rankTip2(k) : rankTip(k)) : undefined;
              const ws = k2 ? warnsOf(k2) : [];
              const c = p.cfg;
              const key = pkey(p);
              const lock = !canPick || !c || !!busy || pickBusy === key;
              const lotsNote = !canPick ? "Shown read-only: the server does not take changes yet"
                : !oneContract ? `Not used while the desk sizes every trade by ${usd(L.risk_usd)} of risk`
                : `${tg ? `${plural(c?.contracts ?? 1, "lot")} a signal` : `${c?.contracts ?? 1} contract${(c?.contracts ?? 1) === 1 ? "" : "s"} a trade`}; 1 to ${c?.max ?? 1}. A trade already open keeps its size.`;
              // its cells after Lots, in the same groups as the header (29 Nov 2026, night)
              const cells: Record<ColGroup, ReactNode> = {
                exp: hasRank ? (
                    <td className={`ld-num ${k ? tone(k.edge_r) : ""}`} title={tip}>{k ? sn(k.edge_r) : "—"}</td>
                ) : null,
                chance: hasRank && !rank2 ? <td title={tip}>{k ? `${Math.round(100 * k.p_pos)}%` : "—"}</td> : null,
                rank2: rank2 ? (
                    <>
                      <td className={`ld-pl ${k2?.p_luck === null || k2?.p_luck === undefined ? "ld-dim"
                        : k2.p_luck >= 0.95 ? "hi" : k2.p_luck >= 0.8 ? "mid" : "lo"}`} title={tip}>
                        {k2 && k2.p_luck !== null && k2.p_luck !== undefined ? lpct(k2.p_luck) : "—"}</td>
                      <td className="ld-need" data-need={k2?.need_n ? `of ~${needText(k2.need_n)}` : undefined}
                        title={tg ? (k2 ? tgWords(k2.need_n ? `${plural(k2.post_n, "signal")} ended since its pick; at its expected ${sr(k2.edge_r)} it needs about ${needText(k2.need_n)} to pass the luck check at 95%`
                          : `${plural(k2.post_n, "signal")} ended since its pick; its expected R is not above zero, so no number of signals would prove it`) : undefined)
                          : k2 ? (k2.need_n ? `${plural(k2.post_n, "paper trade")} since its pick; at its expected ${sr(k2.edge_r)} it needs about ${needText(k2.need_n)} to pass the luck check at 95%`
                          : `${plural(k2.post_n, "paper trade")} since its pick; its expected R is not above zero, so no number of trades would prove it`) : undefined}>
                        {k2 ? k2.post_n : "—"}</td>
                      <td className="l ld-warns" title={k2 ? (ws.length ? (tg ? tgWords(ws.map((w) => w.say(k2)).join("\n")) : ws.map((w) => w.say(k2)).join("\n")) : "No warning, or too few trades to judge one") : undefined}>
                        {ws.length ? ws.map((w) => <span key={w.key} className="ld-wchip">{w.label}</span>) : <span className="ld-dim">—</span>}</td>
                      <td className={`ld-num ${tone(k2?.usd_day)}`} title={tip}>
                        {k2 && k2.usd_day !== null && k2.usd_day !== undefined
                          ? <>{usd(k2.usd_day, true)}{fxNow ? <span className="ld-rs" data-r={inrSigned(k2.usd_day, fxNow)} /> : null}</> : "—"}</td>
                      <td className="ld-num" title={k2?.risk ? `Worst ${k2.risk.worst_run} loss${k2.risk.worst_run === 1 ? "" : "es"} in a row; worst trade ${sr(k2.risk.worst_r)}` : undefined}>
                        {k2?.risk ? <>{sn(-k2.risk.max_dd_r, 1)}{k2.risk.max_dd_usd !== null
                          ? <span className="ld-rs" data-r={`${usd(-k2.risk.max_dd_usd)} at its lots`} /> : null}</> : "—"}</td>
                    </>
                ) : null,
                paperNow: hasPaper ? (
                    <>
                      <td className="l">
                        {p.paper === null || p.paper === undefined ? <span className="ld-dim">—</span> : o ? (
                          <>
                            <span className="ld-badge open">{tg ? "Running" : "In a trade"}</span>{" "}
                            <span className={`ld-side ${o.side > 0 ? "long" : "short"}`}>{o.side > 0 ? "Long" : "Short"}</span>
                            <div className="ld-sub">{`since ${ist(o.entry_t)} · ${o.r_now !== null ? `${rr(o.r_now)} now` : "marked at the next bar"}${p.paper.open.length > 1 ? ` · ${p.paper.open.length} open` : ""}`}</div>
                          </>
                        ) : (
                          <>
                            <span className="ld-badge skipped">{tg ? "None" : "Waiting"}</span>
                            <div className="ld-sub">{p.paper.last_t ? `last signal ${ist(p.paper.last_t)}` : tg ? "no signal since you added it" : "no paper trade yet"}</div>
                          </>
                        )}
                      </td>
                    </>
                ) : null,
                hist:
                  hist ? (() => {
                    const h = p.history ?? null;
                    const hn = h?.trades ?? 0;
                    return (
                      <>
                        <td title={h?.open ? `${plural(h.open, "real trade")} open there now` : undefined}>{hn || (h?.open ? 0 : "—")}</td>
                        <td>{hn && h ? `${(h.win_pct ?? 0).toFixed(1)}%` : "—"}</td>
                        <td className={`ld-num ${hn && h ? tone(h.net_usd) : ""}`}>
                          {hn && h ? <>{usd(h.net_usd, true)}{fxNow ? <span className="ld-rs" data-r={inrSigned(h.net_usd, fxNow)} /> : null}</> : "—"}</td>
                      </>
                    );
                  })() : null,
                inv:
                  hasInv ? (() => {
                    const inv = r?.invested_usd ?? 0;
                    const ret = r?.returns_usd ?? 0;
                    const has = !!r && inv > 0;
                    const how = has ? `${plural(n + openN, "real trade")} (${n} closed, ${openN} open) at ${L.leverage}x` : undefined;
                    return (
                      <>
                        <td className="ld-num" title={how}>
                          {has ? <>{usd(inv)}{fxNow ? <span className="ld-rs" data-r={inr(inv, fxNow)} /> : null}</> : "—"}</td>
                        <td className={`ld-num ${has ? tone(ret) : ""}`}
                          title={has ? `closed ${usd(net, true)} + open ${usd(r?.open_usd ?? 0, true)}` : undefined}>
                          {has ? <>{usd(ret, true)}{fxNow ? <span className="ld-rs" data-r={inrSigned(ret, fxNow)} /> : null}</> : "—"}</td>
                        {!isDelta ? (
                          <td className={`ld-num ${has ? tone(r?.invested_return_pct) : ""}`}
                            title={has ? `${usd(ret, true)} on ${usd(inv)}` : undefined}>
                            {has ? spct(r?.invested_return_pct) : "—"}</td>
                        ) : null}
                      </>
                    );
                  })() : null,
                // the Delta module: Trading days right after Lots too (7 Dec 2026)
                tdays: isDelta ? <td>{r && n ? r.days : "—"}</td> : null,
                factors: isDelta ? null : <FactorTds f={realFacts(r, n, fDays.days ? fDays.days[key] ?? [] : null, fMore[key])} skip={FACTORS_HAD} />,
                // the Delta module's order (7 Dec 2026): Net P&L, Return %, Avg % / trading day, then Return % on capital
                money: isDelta ? (
                  <>
                  <td className={`ld-num ${n ? tone(net) : ""}`}>{n ? usd(net, true) : "—"}</td>
                  <td className={`ld-num ${tone(r?.return_pct)}`} title={r && n ? `on ${usd(r.peak_margin_usd)} of peak margin` : undefined}>
                    {r && n ? spct(r.return_pct) : "—"}</td>
                  <td className={`ld-num ${tone(r?.avg_day_pct)}`}>{r && n ? spct(r.avg_day_pct, 3) : "—"}</td>
                  </>
                ) : null,
                invRet: isDelta && hasInv ? (() => {
                    const inv = r?.invested_usd ?? 0;
                    const ret = r?.returns_usd ?? 0;
                    const has = !!r && inv > 0;
                    return (
                      <td className={`ld-num ${has ? tone(r?.invested_return_pct) : ""}`}
                        title={has ? `${usd(ret, true)} on ${usd(inv)}` : undefined}>
                        {has ? spct(r?.invested_return_pct) : "—"}</td>
                    );
                  })() : null,
                results: (
                  <>
                  <td>{n || openN ? n : "—"}</td>
                  <td>{n ? `${(r?.win_pct ?? (100 * wins) / n).toFixed(1)}%` : "—"}</td>
                  <td title={r && n && r.pf === null ? "no losing trade yet" : undefined}>{r && n && r.pf !== null ? num(r.pf) : "—"}</td>
                  <td title={n && n < MIN_T ? `no t under ${MIN_T} trades` : undefined}>{r && n >= MIN_T && r.t !== null ? num(r.t) : "—"}</td>
                  {!isDelta ? (
                    <>
                    <td className={`ld-num ${n ? tone(net) : ""}`}>{n ? usd(net, true) : "—"}</td>
                    <td className={`ld-num ${tone(r?.return_pct)}`} title={r && n ? `on ${usd(r.peak_margin_usd)} of peak margin` : undefined}>
                      {r && n ? spct(r.return_pct) : "—"}</td>
                    </>
                  ) : null}
                  <td>{r && n ? r.days : "—"}</td>
                  {!isDelta ? <td className={`ld-num ${tone(r?.avg_day_pct)}`}>{r && n ? spct(r.avg_day_pct, 3) : "—"}</td> : null}
                  <td className={`ld-num ${r && openN ? tone(r.open_usd) : ""}`} title={openN ? `${plural(openN, "real trade")} open` : undefined}>
                    {openN ? (r ? usd(r.open_usd, true) : `${openN} open`) : "—"}</td>
                  </>
                ),
                days: showDays ? (() => {
                    const ds = dd.days?.[key] ?? null;
                    const dc = ds ? dayCounts(ds) : null;
                    // View all details' return basis (the most margin it held on any book that lists it) and its curve's
                    // start (the IST day of its first real trade on any of them)
                    const { capital: dCap, start: dStart } = deltaDayBasis(p);
                    return (
                      <>
                        <td className="l ld-dayc" data-lb-days={dd.days ? "ready" : dd.state === "loading" ? "loading" : "error"}>
                          {ds && ds.length ? <DayStrip days={ds} max={12} capital={r?.peak_margin_usd || undefined} money={dollars} />
                            : <span className="ld-dim">{dd.days ? "no closed real trade yet" : dd.state === "error" ? "could not read" : "…"}</span>}
                        </td>
                        {/* 13 Dec 2026: Monthly performance and Equity curve, on View all details' basis and start */}
                        <td className="l ld-monc" data-sort={ds && ds.length ? (monthCellKey(ds, dCap)?.toFixed(4) ?? "") : ""}>
                          {ds && ds.length ? <DayMonthCell days={ds} capital={dCap} money={dollars} />
                            : <span className="ld-dim">{dd.days || dd.state === "error" ? "—" : "…"}</span>}
                        </td>
                        <td className="l ld-eqc" data-sort={ds && ds.length ? ds.reduce((a, d) => a + d.pnl, 0).toFixed(4) : ""}>
                          {ds && ds.length ? <EquitySpark id={key} label={`${p.acct} ${p.name}`} days={ds} start={dStart} capital={dCap}
                            money={dollars} onOpen={openDetails} />
                            : <span className="ld-dim">{dd.days || dd.state === "error" ? "—" : "…"}</span>}
                        </td>
                        <td className="ld-num gain">{dc && dc.n ? dc.up : "—"}</td>
                        <td className="ld-num loss">{dc && dc.n ? dc.down : "—"}</td>
                        <td className="ld-dayc">{ds && ds.length ? <WinLossBar days={ds} /> : "—"}</td>
                      </>
                    );
                  })() : null,
                paperSoFar: hasPaper ? (
                    <td className="l">
                      {p.paper ? (
                        <>
                          <span className={`ld-num ${tone(p.paper.sum_r)}`}>{p.paper.trades ? rr(p.paper.sum_r) : "—"}</span>
                          <div className="ld-sub">{p.paper.partial
                            ? (p.paper.trades ? `${plural(p.paper.trades, "trade")} · ${pct(p.paper.wins, p.paper.trades)} won, of the paper trades listed below`
                              : "no closed trade among the paper trades listed below")
                            : p.paper.trades ? `${plural(p.paper.trades, tg ? "signal" : "trade")} · ${pct(p.paper.wins, p.paper.trades)} won` : tg ? "no signal has ended yet" : "no closed trade yet"}</div>
                        </>
                      ) : <span className="ld-dim">—</span>}
                    </td>
                ) : null,
              };
              return (
                <Fragment key={key}>
                <tr data-pk={key} data-fold={key} data-sel={together ? key : undefined} className={`${inTrade(p) ? "ld-row-on" : ""}${isOff(p) ? " ld-row-off" : ""}${
                  picking && isOff(p) && ticked.has(key) && !heldHere.has(key) ? " ld-row-sel" : ""}`}>
                  {together && <td className="cmb-c"><SelBox store={ticks} id={key} label={`${p.acct} ${p.product}`} /></td>}
                  {hasRank && (
                    <td className={k2 ? `ld-rk ${TIERS[k2.tier ?? "unproven"].cls}` : k ? `ld-rk ${rankCls(k)}` : "ld-dim"}
                      data-tier={k2 ? TIERS[k2.tier ?? "unproven"].label : undefined}
                      title={tip ?? (tg ? "not ranked yet" : "not ranked: the paper side could not be read")}>
                      {k ? k.pos : "—"}</td>
                  )}
                  <td className="l ld-strat"
                    {...(isDelta && s.desk ? lbAttrs(key, { kind: "delta", desk: s.desk }, { name: p.name, market: p.product }) : {})}>
                    {tg ? <a className="ld-ch" href={`https://t.me/${p.acct}`} target="_blank" rel="noopener noreferrer" title="Open the channel in Telegram"><b>{p.acct}</b></a> : <b>{p.acct}</b>}{notes?.[key]?.text ? <span className="ld-note-i" role="img" aria-label="has a note" title={notes[key].text}>{NOTE_SVG}</span> : null}{" "}
                    <span className="ld-chip">{tg && p.mkt === "CRYPTO" ? "Crypto" : p.product}</span>
                    {p.src === "gold_h1" ? <span className="ld-chip ld-chip-src">Gold Desk H1</span> : null}
                    {p.src === "gold_sf" ? <span className="ld-chip ld-chip-src">Strategy Factory</span> : null}
                    <div className="ld-sub">{p.name}</div>
                    {alsoOn ? <AlsoOnTags list={alsoOn[key]} /> : null}
                    {addTo?.length ? <DeltaAddPick strategyKey={key} mkt={p.mkt} name={p.name} targets={addTo} pagePicks={pagePicks} /> : null}
                    {notes && onNote ? <NoteCtl note={notes[key]} max={noteMax} busy={noteBusy === key} what={noun(tg)} onSave={(v) => onNote(p, v)} /> : null}
                    {showDays ? (
                      <button type="button" className="ld-dbd"
                        title="Its day-by-day real-money P&L: the daily boxes, win and loss days, the daily table, cumulative curve, overall figures, a projection and every real trade"
                        onClick={() => setDbd(dbdOf(p))}>
                        View all details
                      </button>
                    ) : null}
                    {premiumOn ? <PremiumButton view={prem} id={key} tg={tg} /> : null}
                  </td>
                  {hasCfg && (
                    <td className="ld-onoff">
                      <button type="button" role="switch" aria-checked={c?.on !== false} aria-label={`${p.acct} ${p.product} trading`}
                        className={`ld-mini${c?.on !== false ? " on" : ""}`} disabled={lock}
                        title={c?.on !== false ? "ON: its next signal places a real order. Click to switch it OFF." : tg ? "OFF: no new real trade. Click to switch it ON: it then takes the signals posted from now on." : "OFF: no new real trade. Click to switch it ON."}
                        onClick={() => onPick?.(p, { on: c?.on === false })}>
                        <span className="ld-mini-k" aria-hidden="true" />
                        <span className="ld-mini-t">{c?.on !== false ? "On" : "Off"}</span>
                      </button>
                      {canDelete && isOff(p) && picking ? (
                        <label className={`ld-tick${heldHere.has(key) ? " no" : ticked.has(key) ? " on" : ""}`}
                          title={heldHere.has(key) ? "It still has a trade open on this desk: delete it once that trade has closed." : undefined}>
                          <input type="checkbox" checked={ticked.has(key) && !heldHere.has(key)} disabled={heldHere.has(key) || deleting}
                            aria-label={`Select ${p.acct} ${p.product} to delete`} onChange={(e) => tick([key], e.target.checked)} />
                          {heldHere.has(key) ? "Trade open" : "Select"}
                        </label>
                      ) : canDelete && isOff(p) ? (
                        <button type="button" className="ld-del ld-del-row" aria-label={`Delete ${p.acct} ${p.product} and its data`}
                          disabled={!!busy || !!pickBusy || heldHere.has(key)}
                          title={heldHere.has(key) ? "It still has a trade open on this desk: delete it once that trade has closed."
                            : `Delete this ${noun(tg)} and all its data from this desk. It asks first.`}
                          onClick={() => onDelete?.([p])}>{pickBusy === key ? "Deleting…" : "Delete"}</button>
                      ) : null}
                    </td>
                  )}
                  {hasCfg && (
                    <td className="ld-lots-c">
                      <LotCtl value={c?.contracts ?? 1} max={c?.max ?? 1} disabled={lock || !oneContract} title={lotsNote}
                        onSave={(n) => onPick?.(p, { contracts: n })}
                        money={oneContract ? (n) => lotLine(lotMoney(s, p.product, n), tg) : undefined} />
                    </td>
                  )}
                  {COL_ORDER[cols].map((g) => <Fragment key={g}>{cells[g]}</Fragment>)}
                </tr>
                {premiumOn && prem.on(key) ? <PremiumUnder under={key} acct={p.acct} mkt={p.mkt} src={p.src} tg={tg ? { on: c?.on !== false, lots: c?.contracts ?? 1 } : undefined} /> : null}
                </Fragment>
              );
            })}
          </tbody>
        </table>
        {!picksShown.length && <p className="ld-dim ld-pad">{!pName ? (sc?.best && !s.picks.length
          ? `None of the ${GROUP_NAME[sc.group]} has ${BEST_MIN_TRADES} or more closed real trades and a profit yet.`
          : tg && !s.picks.length ? "No channel yet. Open Telegram signals, find the channel in the Gold or Crypto tab and press “Add to live trading” under its name."
          : `None of these ${noun(tg, 2)} is in this state right now.`)
          : picksN.length ? (isSearch(pName) ? `None of the ${who(pName, tg)} is in this state right now.` : `${pName} is not in this state right now.`)
          : scope ? (isSearch(pName) ? `No strategy on this tab matches “${pName.slice(1)}”.` : `${pName} is not one of this tab's strategies.`)
          : isSearch(pName) ? `No ${noun(tg)} on this desk matches “${pName.slice(1)}”.` : `${pName} is no longer one of this desk's ${noun(tg, 2)}.`}</p>}
        <p className="ld-foot">
          {SL && !tg ? "A strategy's figures here count its real trades on every book that lists it (6 Dec 2026), so they are "
            + "the same in every set, and this book's boxes at the top count them the same way. " : ""}Real money only, closed trades, after Delta&apos;s fees. Return % = net P&amp;L ÷ the most margin the {noun(tg)} held at
          one time{oneMargin && !tg ? ` (one contract at ${L.leverage}x holds about ${usd(oneMargin)} now)` : ""}; avg % /
          trading day = return % ÷ trading days, the IST days on which one of its real trades closed. No t-stat under {MIN_T} trades,
          and no profit factor before a losing trade.
          {hasInv ? ` Capital invested = every real trade's margin added up so far, closed and open (each trade's contracts × its fill ÷ ${L.leverage}x); Returns = the closed trades' net P&L plus the open trades' P&L now; Return % on capital = Returns ÷ Capital invested.${fxNow ? ` Rupees at ₹${fxNow.toFixed(2)} a dollar, today's rate.` : ""}` : null}
        </p>
        {showDays && (
          <p className="ld-foot">
            {"Daily performance, Win days, Loss days and Win/Loss %: one box per IST day on which one of its real trades closed, that "
              + "day's net P&L after Delta's fees (the same days as Trading days); hovering a box also shows the day's return on the "
              + `most margin the ${noun(tg)} held at one time (its Return % basis). Monthly performance is its own calendar, a month at a `
              + `time: each day with a closed real trade shows its date and that day's return on the most margin it held${tg ? "" : " on any book "
              + "that lists it"}; a day without one shows only its date. Equity curve is the running total of its closed real trades' `
              + "net P&L after fees, by IST close day, from 0 at its first real trade, the same curve as in View all details (open "
              + "trades are not in it); click it for the full curve. View all details opens its day-by-day record and "
              + `every real trade.${dd.state === "error" ? " The days could not be read just now; they are read again with the next closed trade." : ""}`}
            {tg && !s.picks.length ? null : <><br /><DayLegend /></>}
          </p>
        )}
        {hasRank && s.rank_method && !rank2 && (
          <p className="ld-foot">{`${s.rank_method} Hover a rank for its parts. Green = 70% or more likely positive, amber 50-70%, grey under 50%. It is an estimate from short records, not a promise.`}</p>
        )}
        {tg && rank2 && (
          <p className="ld-foot">{"Rank = tier first (Proven, Promising, Unproven, Likely losing), then the expected net R a signal (R = what a signal risks at its stop), best first. No channel was "
            + "tested on past years, so each one starts at −0.10R, and its own signals since you added it move it from there; a short record stays near the start. Below zero = Likely losing. Above zero, the luck check: how likely "
            + "the record is better than the best that luck alone gives among these channels. Proven = 95% or more with 30 or more signals, Promising = 80% or more. Hover a rank for its parts. Many channels delete calls that lost, so the page "
            + `counts a signal from the moment it is posted, whatever happens to the post later. Warnings never move the order: ${WARNS.map((w) => `${w.label} = ${tgWords(w.what)}`).join("; ")}. An estimate from short records, not a promise.`}</p>
        )}
        {!tg && rank2 && s.rank_method && (
          <p className="ld-foot">{`${s.rank_method} Hover a rank for its parts. Warnings never move the order: ${WARNS.map((w) => `${w.label} = ${w.what}`).join("; ")}. $ a day = expected R × its paper trades a day × what a trade risks at its stop at its lots now; the paper drawdown is its record's worst fall from a peak. Both are for sizing lots, not for ranking. Estimates from short records, not promises.`}</p>
        )}
        {tg && hasCfg && (
          <p className="ld-foot">
            {`Trading ON/OFF and Lots are each channel's own. OFF takes no new signal of that channel; a trade already open still closes at its stop, its target or when the channel says close. ON again takes only the signals posted from then on. Lots = what each new signal takes, 1 up to ${s.picks[0]?.cfg?.max ?? (s.desk === "tg_gold" ? L.lots_max?.XAUTUSD : L.lots_max?.BTCUSD) ?? 1}, shared out over its targets; a trade already open keeps its size. Switching ON and raising the lots ask you once; OFF and lowering are instant.${!oneContract ? ` Lots are not used while the desk sizes every signal by ${usd(L.risk_usd)} of risk (Trade size above).` : ""}`}
          </p>
        )}
        {!tg && hasCfg && (
          <p className="ld-foot">
            {`Trading ON/OFF and Lots are each strategy's own. OFF takes no new real trade for that strategy (its open paper trades wait, so ON again copies one still open); a real trade already open still closes at its stop, its target or its strategy's exit. Lots = the contracts each new real trade takes, 1 up to ${Object.entries(L.lots_max ?? {}).map(([sym, n]) => `${n} on ${sym}`).join(", ")}; a trade already open keeps its size. Switching ON and raising the lots ask you once; OFF and lowering are instant.${!oneContract ? ` Lots are not used while the desk sizes every trade by ${usd(L.risk_usd)} of risk (Trade size above).` : ""}${!canPick ? " The server running now does not take these changes yet, so they are shown read-only." : ""}`}
          </p>
        )}
        {showShadow && (
          <p className="ld-foot">{`Shadow: ${s.picks.filter((p) => p.shadow).map((p) => `${p.acct} ${usd(p.shadow!.pnl_usd, true)} (${p.shadow!.trades})`).join(" · ") || "no shadow trade yet"}`}</p>
        )}
      </ScrollX>
      {together && (
        <ComboBar store={ticks} table={stratTable} items={combo} prods={(s.products ?? {}) as Prods} hidden={picking} wait={!dd.days && dd.state === "loading"}
          tg={tg} tab={`${bookLabel(s.desk)}${scope ? ` · ${SCOPES[scope.key].label}` : ""}`} />
      )}
      {picking && (
        <div className="ld-pickbar" role="region" aria-label={`Delete the selected ${noun(tg, 2)}`}>
          <div className="ld-pickbar-t">
            <b>{`${selected.length} of ${free.length} switched-off ${noun(tg, free.length)} selected`}</b>
            <span role="status">{selected.length ? selected.map((p) => p.acct).join(", ")
              : pickMsg ?? "Tick them in the Trading column, or select every one shown."}</span>
          </div>
          <div className="ld-pickbar-b">
            <button type="button" className="ld-fchip" disabled={deleting || !free.length} onClick={tickShown}
              title={`Every switched-off ${noun(tg)} the table shows now, with its filters`}>Select all shown</button>
            <button type="button" className="ld-fchip" disabled={deleting || !selected.length} onClick={() => setTicked(new Set())}>Clear</button>
            <button type="button" className="ld-fchip" disabled={deleting} onClick={stopPicking}>Close</button>
            <button type="button" className="ld-del solid" disabled={!!busy || !!pickBusy || !selected.length}
              onClick={async () => { if (await onDelete?.(selected)) setTicked(new Set()); }}>
              {deleting ? `Deleting ${selected.length}…` : `Delete ${selected.length || ""} ${noun(tg, selected.length)}`.replace("  ", " ")}</button>
          </div>
        </div>
      )}

      {days.length > 0 && (
        <>
          <h4 className="ld-h">Day by day, real money (IST)</h4>
          <div className="ld-card ld-scroll">
            <table className="ld-table ld-days">
              <thead>
                <tr><th className="l">Day</th><th>Trades</th><th>Won</th><th>Win %</th><th>Net P&amp;L</th><th>Return %</th></tr>
              </thead>
              <tbody>
                {[...days].reverse().map((d) => (
                  <tr key={d.day}>
                    <td className="l">{dayText(d.day)}</td>
                    <td>{d.trades}</td>
                    <td>{d.wins}</td>
                    <td>{d.trades ? `${((100 * d.wins) / d.trades).toFixed(1)}%` : "—"}</td>
                    <td className={`ld-num ${tone(d.pnl_usd)}`}>{usd(d.pnl_usd, true)}</td>
                    <td className={`ld-num ${tone(d.return_pct)}`}>{spct(d.return_pct)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
            <p className="ld-foot">{`A day's return % is its net P&L ÷ the desk's ${usd(R?.peak_margin_usd)} of peak margin.`}</p>
          </div>
        </>
      )}

      {s.signals !== undefined && (
        <>
          <h4 className="ld-h ld-h-row">
            <span>{tg ? "The channels' signals, newest first, and what this desk did" : `The strategies' paper trades, newest first, and what this desk did${scope ? ` (theirs among the desk's latest ${scope.signalsOf})` : ""}`}</span>
            {s.signals ? (
              <span className="ld-filters" role="group" aria-label={tg ? "Show signals" : "Show paper trades"}>
                {(sOpts.length > 1 || sName) && <StratFilter tg={tg} label={tg ? "Filter the signals by channel" : "Filter the paper trades by strategy"} value={sName}
                  onChange={setSName} opts={sOpts} descOf={descOf} hayOf={hayOf} />}
                {((tg ? [["all", "All"], ["copied", "Taken"], ["skipped", "Too late or no money"], ["not", "Not taken"]]
                  : [["all", "All"], ["copied", "Copied"], ["skipped", "Skipped"], ["not", "Not copied"]]) as [SFilter, string][]).map(([k, label]) => (
                  <button key={k} type="button" className={`ld-fchip${sf === k ? " on" : ""}`} aria-pressed={sf === k}
                    onClick={() => setSf(k)}>{label} <span>{sCounts[k]}</span></button>
                ))}
              </span>
            ) : null}
          </h4>
          {s.signals === null ? (
            <p className="ld-dim ld-empty">{tg ? "The signals could not be read just now; they show again on the next refresh."
              : "The paper desk could not be read just now; its trades show again on the next refresh."}</p>
          ) : tg && sigShown.length ? <TgSignals rows={sigShown} /> : sigShown.length ? (
            <div className="ld-card ld-scroll ld-log">
              <table className="ld-table ld-signals">
                <thead>
                  <tr><th className="l">Entered (IST)</th><th className="l">Strategy</th><th>Side</th><th>Paper entry → exit</th>
                    <th>Paper result</th><th className="l">This desk</th><th>Real P&amp;L</th></tr>
                </thead>
                <tbody>
                  {sigShown.map((x) => {
                    const ds = DESK_STATE[x.desk.status] ?? { label: x.desk.status, cls: "skipped" };
                    const real = x.desk.status === "closed" ? x.desk.pnl_usd : x.desk.status === "open" ? x.desk.unrealised_usd : null;
                    return (
                      <tr key={x.id} className={notCopied(x) ? "ld-row-dim" : ""}>
                        <td className="l">{ist(x.entry_t)}</td>
                        <td className="l"><b>{x.acct}</b>{x.src === "gold_h1" ? <span className="ld-chip ld-chip-src">H1</span>
                          : x.src === "gold_sf" ? <span className="ld-chip ld-chip-src">SF</span> : null}</td>
                        <td><span className={`ld-side ${x.side > 0 ? "long" : "short"}`}>{x.side > 0 ? "Long" : "Short"}</span></td>
                        <td>{`${px(x.entry)} → ${x.open ? "open" : px(x.exit)}`}</td>
                        <td className={`ld-num ${tone(x.open ? x.r_now : x.r)}`}>
                          {x.open ? <span className="ld-sub">{x.r_now !== null ? `${rr(x.r_now)} now` : "open"}</span> : rr(x.r)}
                          {!x.open && x.reason ? <div className="ld-sub">{x.reason}</div> : null}
                        </td>
                        <td className="l ld-why"><span className={`ld-badge ${ds.cls}`}>{x.desk.mode === "shadow" ? `${ds.label} (shadow)` : ds.label}</span>
                          {x.desk.why ? <div className="ld-sub">{x.desk.why}</div> : null}</td>
                        <td className={`ld-num ${tone(real)}`}>{real !== null && real !== undefined ? (x.desk.status === "open"
                          ? <span className="ld-sub">{usd(real, true)} open</span> : usd(real, true)) : "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : tg ? <p className="ld-dim ld-empty">{sName || sig.length ? "No signal of this kind in the list."
            : s.picks.length ? "No signal since you added these channels. Each new one shows here within seconds of its post, taken or not, with the reason." : "No channel is added yet."}</p>
          : <p className="ld-dim ld-empty">{sName ? (sigN.length ? `None of the latest paper trades of ${who(sName)} is of this kind.`
            : `No paper trade of ${who(sName)} among the latest ${sig.length}.`)
            : sig.length ? "Nothing of this kind in the latest paper trades."
            : scope ? `None of the ${scope.deskName}'s latest ${scope.signalsOf} paper trades is from these strategies: the desk lists only its latest ${scope.signalsOf}.`
            : "No paper trade from these strategies yet."}</p>}
        </>
      )}

      <h4 className="ld-h ld-h-row">
        <span>Real positions open ({openAll.length})</span>
        {openAll.length || oName ? (
          <span className="ld-filters">
            {(oOpts.length > 1 || oName) && <StratFilter tg={tg} label={`Filter the open positions by ${noun(tg)}`} value={oName}
              onChange={setOName} opts={oOpts} descOf={descOf} hayOf={hayOf} />}
            {openAll.length ? (
              <span className={`ld-h-aside ${tone(oName ? openShownPnl : openPnl)}`}>
                {`${oName ? `${openShown.length} of ${openAll.length} · ` : ""}${usd(oName ? openShownPnl : openPnl, true)} open P&L`}
              </span>
            ) : null}
          </span>
        ) : null}
      </h4>
      {s.protection ? <ProtectionLine p={s.protection} /> : null}
      {s.subaccount ? <NetLine s={s} /> : null}
      {closeMsg && <div className="ld-note ld-pickmsg" role="status">{closeMsg}</div>}
      {openAll.length && !openShown.length ? (
        <p className="ld-dim ld-empty">{isSearch(oName) ? `No real position is open now for ${who(oName, tg)}.` : `${oName} has no real position open now.`}</p>
      ) : openAll.length ? (
        <div className="ld-pos-grid">
          {openShown.map((t) => (
            <div key={`${t.book ?? ""}|${t.id}`} className={`ld-card ld-pos ${t.side > 0 ? "long" : "short"}`}>
              <div className="ld-pos-top">
                <span><b>{t.acct}</b> <span className="ld-chip">{t.product}</span>{t.book && t.book !== s.desk
                  ? <> <span className="ld-chip">{`on the ${bookLabel(t.book)}`}</span></> : null}</span>
                <span className={`ld-side ${t.side > 0 ? "long" : "short"}`}>{t.side > 0 ? "Long" : "Short"}</span>
              </div>
              <div className={`ld-pos-pnl ${tone(t.unrealised_usd)}`}>{usd(t.unrealised_usd, true)}</div>
              <dl className="ld-pos-dl">
                <div><dt>Contracts</dt><dd>{t.contracts ?? "—"}</dd></div>
                <div><dt>Filled</dt><dd>{px(t.fill)}</dd></div>
                <div><dt>Mark</dt><dd>{px(t.mark)}</dd></div>
                <div><dt>{t.legs && !t.legs.stop_id && t.legs.stop_app ? "Stop, app watches" : "Stop on Delta"}</dt><dd>{t.legs?.stop ?? px(t.stop)}</dd></div>
                <div><dt>Target</dt><dd>{t.legs?.target ?? (t.target ? px(t.target) : tg ? "none given" : "paper exit")}</dd></div>
                <div><dt>Since</dt><dd>{ist(t.opened_at ?? t.created_at)}</dd></div>
              </dl>
              {t.signal ? <div className="ld-sub">{t.signal.of > 1 ? `part ${t.signal.part} of ${t.signal.of} of its signal · ` : ""}{`posted ${ist(t.signal.posted)} · `}<PostLink url={t.signal.url} who={t.acct} /></div> : null}
              <div className="ld-sub">{t.mode === "shadow" ? "shadow · " : ""}{happened(t)}{t.book && t.book !== s.desk
                ? ` · this strategy's trade on the ${bookLabel(t.book)}, shown here at the strategy level: close it there` : ""}</div>
              {(() => {
                // 3 Dec 2026: closed on Delta outside this app - booked closed here with no order
                const g = t.book && t.book !== s.desk ? undefined : notOnDelta.get(t.id);
                if (!g) return null;
                const o = g.r.outside;
                const sure = g.x.side_unheld;     // Delta holds none of this side: certainly closed there
                return (
                  <>
                    <div className="ld-pos-gone" role="note">
                      <span className="ld-chip ld-chip-warn">{sure ? "Not on Delta" : "Maybe not on Delta"}</span>
                      {sure ? (o ? ` Closed on Delta at ${px(o.avg_price)} (${ist(o.at)}) by an order this app did not send.`
                        : " Delta no longer holds it: it was closed there outside this app.")
                        : ` Delta holds ${signedN(g.r.account)} ${g.r.product} against this module's ${signedN(g.r.trades)}${o ? `, and after this trade opened an order this app did not send closed its side (a ${o.side} of ${o.filled} at ${px(o.avg_price)}, ${ist(o.at)})` : ""}. If that closed this trade, book it closed here; if not, Close now closes it with an order.`}
                    </div>
                    <button type="button" className="ld-btn ld-pos-close"
                      disabled={!!busy || !!pickBusy || !!closeBusy || !!bookBusy}
                      title="Book this trade closed here, with no order sent, because it was closed on Delta outside this app. Its stop and target on Delta are cancelled first, and its result is booked at the price of the order that closed it."
                      onClick={() => onBookClosed?.(t, g.x, g.r)}>
                      {bookBusy === t.id ? "Booking…" : "Book closed here"}
                    </button>
                  </>
                );
              })()}
              {canClose && t.mode === "live" && (t.status === "open" || t.status === "closing")
                && !notOnDelta.get(t.id)?.x.side_unheld && !(t.book && t.book !== s.desk) ? (
                <button type="button" className="ld-btn ld-btn-warn ld-pos-close"
                  disabled={!!busy || !!pickBusy || !!closeBusy || !!bookBusy || t.status === "closing"}
                  title="Close this trade only, now: its stop and target on Delta Exchange are cancelled and its contracts closed at the market price, with real money. The desk and every strategy's switch stay as they are."
                  onClick={() => onCloseTrade?.(t)}>
                  {closeBusy === t.id ? "Closing…" : t.status === "closing" ? "Closing on Delta…" : "Close now"}
                </button>
              ) : null}
            </div>
          ))}
        </div>
      ) : <p className="ld-dim ld-empty">{tg ? "Nothing open. A position opens when a signal of one of these channels reaches its entry price." : "Nothing open. A position opens when one of these strategies enters on the paper desk."}</p>}

      {hist && (
        <>
          <h4 className="ld-h ld-h-row">
            <span>{`Trade history of these strategies on the ${histLabel} (${hist.trades.length})`}</span>
            {(hOpts.length > 1 || hName) && (
              <span className="ld-filters" role="group" aria-label="Filter the history">
                <StratFilter label="Filter the history by strategy" value={hName} onChange={setHName} opts={hOpts} descOf={descOf} hayOf={hayOf} />
              </span>
            )}
          </h4>
          <p className="ld-foot">
            {SL ? `Their real trades on the ${histLabel}, before and beside this book: read only here (each is closed from its own book). Since 6 Dec this book's boxes and results above count them too, at the strategy level. `
              : `Their real trades on the ${histLabel}, before and beside this book: read only, and not this book's own (its own trades, results and P&L are above). `}
            {HR && HR.trades ? `${plural(HR.trades, "closed trade")}, ${(HR.win_pct ?? 0).toFixed(1)}% won, net ${usd(HR.net_usd, true)}${fxNow ? ` (${inrSigned(HR.net_usd, fxNow)})` : ""}${HR.open ? `, ${HR.open} open now` : ""}.` : "None of them has a closed real trade there yet."}
          </p>
          {histShown.length ? (
            <div className="ld-card ld-scroll ld-log">
              <table className="ld-table ld-hist">
                <thead>
                  <tr><th className="l">Opened (IST)</th><th className="l">Strategy</th>{multiBook && <th className="l">Book</th>}<th>Side</th>
                    <th>Contracts</th><th>In → out</th><th>Fees</th><th>P&amp;L</th><th className="l">How it ended</th><th className="l">Closed (IST)</th></tr>
                </thead>
                <tbody>
                  {histShown.map((t) => {
                    const st = STATE[t.status] ?? { label: t.status, cls: "skipped" };
                    return (
                      <tr key={t.id}>
                        <td className="l">{ist(t.opened_at ?? t.created_at)}</td>
                        <td className="l"><b>{t.acct}</b> <span className="ld-chip">{t.product}</span></td>
                        {multiBook && <td className="l">{bookLabel(t.book)}</td>}
                        <td><span className={`ld-side ${t.side > 0 ? "long" : "short"}`}>{t.side > 0 ? "Long" : "Short"}</span></td>
                        <td>{t.contracts ?? "—"}</td>
                        <td>{t.fill ? `${px(t.fill)} → ${t.exit_price ? px(t.exit_price) : "…"}` : "—"}</td>
                        <td>{t.fees != null ? usd(t.fees) : "—"}</td>
                        <td className={`ld-num ${tone(t.status === "closed" ? t.pnl_usd : t.unrealised_usd)}`}>{t.status === "closed" ? usd(t.pnl_usd, true) : t.unrealised_usd != null ? <span className="ld-sub">{usd(t.unrealised_usd, true)} open</span> : "—"}</td>
                        <td className="l ld-why"><span className={`ld-badge ${st.cls}`}>{st.label}</span>{t.status === "closed" && t.close_reason ? <div className="ld-sub">{t.close_reason}</div> : null}</td>
                        <td className="l">{t.closed_at ? ist(t.closed_at) : "—"}</td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
          ) : <p className="ld-dim ld-empty">{hName ? `${who(hName)} has no real trade on the ${histLabel}.` : `None of these strategies has a real trade on the ${histLabel} yet.`}</p>}
        </>
      )}

      <h4 className="ld-h ld-h-row">
        <span>{`Real-money decisions, newest first${scope ? ` (theirs among the desk's latest ${scope.recentOf})` : ""}`}</span>
        <span className="ld-filters" role="group" aria-label="Show">
          {(dOpts.length > 1 || dName) && <StratFilter tg={tg} label={`Filter the decisions by ${noun(tg)}`} value={dName}
            onChange={setDName} opts={dOpts} descOf={descOf} hayOf={hayOf} />}
          {([["all", "All", ""], ["real", "Trades", ""],
            ["skipped", "Skipped", tg ? "Signals that could not go in within 10 minutes of their entry price, or for want of free money"
              : "Real signals that could not be copied: they closed on paper too fast, or the desk could not read them in time"],
            ["before", "Before it joined", "Paper trades from before their strategy was added to this desk, listed when it joined: never copyable, not missed"],
            ["error", "Errors", ""]] as [Filter, string, string][]).filter(([k]) => !(tg && k === "before")).map(([k, label, tip]) => (
            <button key={k} type="button" className={`ld-fchip${filter === k ? " on" : ""}`} aria-pressed={filter === k}
              title={tip || undefined} onClick={() => setFilter(k)}>{label} <span>{dCounts[k]}</span></button>
          ))}
        </span>
      </h4>
      {shown.length ? (
        <div className="ld-card ld-scroll ld-log">
          <table className="ld-table">
            <thead>
              <tr><th className="l">When (IST)</th><th className="l">{tg ? "Channel" : "Strategy"}</th><th>Side</th><th className="l">What happened</th>
                <th>Contracts</th><th>In → out</th><th>Fees</th><th>P&amp;L</th></tr>
            </thead>
            <tbody>
              {shown.map((t) => {
                const k = kinds.get(t.id) ?? "other";
                const st = k === "before" ? { label: "Not copyable", cls: "skipped" } : STATE[t.status] ?? { label: t.status, cls: "skipped" };
                const w = t.status === "skipped" ? skipWhy(t, k) : why(t);
                return (
                  <tr key={t.id} className={t.status === "skipped" ? "ld-row-dim" : ""}>
                    <td className="l">{ist(t.created_at)}</td>
                    <td className="l"><b>{t.acct}</b> <span className="ld-chip">{t.product}</span>{t.mode === "shadow" ? <span className="ld-chip">shadow</span> : null}{t.signal
                      ? <div className="ld-sub">{t.signal.of > 1 ? `part ${t.signal.part} of ${t.signal.of} · ` : ""}<PostLink url={t.signal.url} who={t.acct} /></div> : null}</td>
                    <td><span className={`ld-side ${t.side > 0 ? "long" : "short"}`}>{t.side > 0 ? "Long" : "Short"}</span></td>
                    <td className="l ld-why"><span className={`ld-badge ${st.cls}`}>{st.label}</span>{w ? <div className="ld-sub">{w}</div> : null}</td>
                    <td>{t.contracts ?? t.plan?.contracts ?? "—"}</td>
                    <td>{t.fill ? `${px(t.fill)} → ${t.exit_price ? px(t.exit_price) : "…"}` : "—"}</td>
                    <td>{t.fees != null ? usd(t.fees) : "—"}</td>
                    <td className={`ld-num ${tone(t.pnl_usd)}`}>{t.status === "closed" ? usd(t.pnl_usd, true) : t.status === "open" && t.unrealised_usd != null ? <span className="ld-sub">{usd(t.unrealised_usd, true)} open</span> : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : <p className="ld-dim ld-empty">{dName ? (recentN.length ? `None of the latest decisions of ${who(dName, tg)} is of this kind.`
        : `No decision of ${who(dName, tg)} among the latest ${s.recent.length}.`)
        : s.recent.length ? "Nothing of this kind in the latest decisions."
        : scope ? `None of the ${scope.deskName}'s latest ${scope.recentOf} decisions is from these strategies: the desk lists only its latest ${scope.recentOf}. Each strategy's own results are in the table above.`
        : tg ? "No signal has been decided on yet." : "No signal from these strategies yet."}</p>}

      <details className="ld-card ld-more-info">
        <summary>How this desk works, and its limits</summary>
        <ul className="ld-notes">
          {s.notes.map((n, i) => <li key={i}>{n}</li>)}
          {tg ? null : <li>{`Limits: ${oneContract ? (noCap ? "1 contract a trade, its stop at most 7% from the price" : `1 contract a trade (skipped if it would lose more than ${usd(L.risk_cap_usd)})`) : `${usd(L.risk_usd)} risk a trade`}, ${noDayStop ? "no daily stop" : `${usd(L.daily_stop_usd)} daily stop`}, at most ${usd(L.max_notional_usd)} of notional a position, ${L.leverage}x leverage, ${L.follow_all ? "every open paper trade copied however late or far (it waits while the price is not inside its stop and target, or for free margin)" : `a signal older than ${Math.round(L.max_lag_s / 60)} minutes or already ${Math.round(L.drift_frac * 100)}% of its risk away is skipped`}.`}</li>}
        </ul>
      </details>

      {/* View all details (2 Dec 2026): over the page, outside the desk's styles */}
      {dbd && typeof document !== "undefined" && createPortal(<DayByDay target={dbd} onClose={closeDbd} />, document.body)}

      {/* global: every selector is under .ld, so nothing outside the desk is touched */}
      <style jsx global>{`
        .ld { display: flex; flex-direction: column; gap: 14px; }
        .ld .ld-strats td.ld-dayc { min-width: 150px; }
        .ld .ld-strats td.ld-monc { min-width: 324px; }
        .ld .ld-strats td.ld-eqc { min-width: 150px; }
        .ld .ld-res-days { margin-top: 14px; padding-top: 12px; border-top: 1px solid var(--panel-border); }
        .ld .ld-res-cal { margin-top: 16px; }
        .ld .ld-dayc .ps-pos { color: var(--gain); }
        .ld .ld-dayc .ps-neg { color: var(--loss); }
        .ld .ld-dbd { display: block; margin-top: 6px; padding: 3px 10px; border: 1px solid var(--panel-border); border-radius: 8px;
          background: var(--canvas-soft); color: var(--text-muted); font-size: 11px; font-weight: 700; cursor: pointer; }
        .ld .ld-dbd:hover { border-color: var(--panel-border-hover); color: var(--text); }
        .ld a.ld-ch { color: inherit; text-decoration: none; overflow-wrap: anywhere; }
        .ld a.ld-ch:hover, .ld a.ld-post:hover { text-decoration: underline; }
        .ld a.ld-post { color: var(--brand); white-space: nowrap; }
        .ld .gain { color: var(--gain); }
        .ld .loss { color: var(--loss); }
        .ld .ld-card { background: var(--panel); border: 1px solid var(--panel-border); border-radius: 14px; }
        .ld .ld-warn { font-size: 12.5px; line-height: 1.55; padding: 10px 14px; border-radius: 12px; color: var(--text-secondary);
                       background: var(--loss-dim); border: 1px solid rgba(var(--loss-rgb), 0.3); }
        .ld .ld-warn b { color: var(--loss); }
        .ld .ld-status { padding: 16px 18px; display: flex; flex-direction: column; gap: 12px; border-left: 4px solid var(--panel-border); }
        .ld .ld-status.live { border-left-color: var(--loss); }
        .ld .ld-status.shadow { border-left-color: var(--brand); }
        .ld .ld-status-top { display: flex; flex-wrap: wrap; justify-content: space-between; align-items: center; gap: 8px 18px; }
        .ld .ld-head { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
        .ld .ld-mode { font-size: 12.5px; font-weight: 800; padding: 6px 12px; border-radius: 999px; letter-spacing: 0.02em; white-space: nowrap; }
        .ld .ld-mode.live { background: var(--loss); color: #fff; }
        .ld .ld-mode.shadow { background: var(--brand-dim); color: var(--brand); border: 1px solid var(--brand-border); }
        .ld .ld-mode.off { background: var(--canvas-soft); color: var(--text-muted); border: 1px solid var(--panel-border); }
        .ld .ld-what { font-size: 13px; color: var(--text-muted); }
        .ld .ld-facts { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12px; color: var(--text-muted); }
        .ld .ld-facts b { color: var(--text); }
        .ld .ld-alert { font-size: 12.5px; font-weight: 700; color: var(--loss); padding: 8px 12px; border-radius: 10px; background: var(--loss-dim); }
        .ld .ld-note { font-size: 12px; color: var(--text-muted); padding: 8px 12px; border-radius: 10px; background: var(--warn-dim);
                       border: 1px solid var(--warn-border); overflow-wrap: anywhere; }
        .ld .ld-ctl { display: flex; flex-direction: column; gap: 12px; padding: 14px 16px; border-radius: 12px; background: var(--canvas-soft);
                      border: 1px solid var(--panel-border); }
        .ld .ld-ctl-row { display: flex; flex-wrap: wrap; gap: 10px; align-items: center; }
        .ld .ld-ctl label { display: flex; flex-direction: column; gap: 4px; font-size: 11.5px; font-weight: 700; color: var(--text-muted); }
        .ld .ld-ctl input { padding: 7px 10px; border-radius: 8px; border: 1px solid var(--panel-border); background: var(--panel);
                            color: var(--text); font-size: 13px; min-width: 180px; }
        .ld .ld-btn { padding: 8px 14px; border-radius: 9px; font-size: 12.5px; font-weight: 700; cursor: pointer; background: var(--panel);
                      border: 1px solid var(--panel-border); color: var(--text); }
        .ld .ld-btn:hover:not(:disabled) { border-color: var(--panel-border-hover); }
        .ld .ld-btn.danger { background: var(--loss); color: #fff; border-color: var(--loss); }
        .ld .ld-btn.ld-btn-warn { color: var(--loss); border-color: rgba(var(--loss-rgb), 0.4); }
        .ld .ld-btn:disabled { opacity: 0.5; cursor: default; }
        .ld .ld-btn:focus-visible, .ld .ld-fchip:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
        .ld .ld-msg { margin: 0; font-size: 12.5px; font-weight: 700; color: var(--brand); }
        .ld .ld-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(165px, 1fr)); gap: 12px; }
        .ld .ld-tile { display: flex; flex-direction: column; gap: 5px; background: var(--panel); border: 1px solid var(--panel-border);
                       border-radius: 14px; padding: 14px 16px; min-width: 0; }
        .ld .ld-k { font-size: 10.5px; font-weight: 800; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-faint); }
        .ld .ld-v { font-family: var(--font-data); font-size: 22px; font-weight: 700; color: var(--text); font-variant-numeric: tabular-nums; }
        .ld .ld-v.gain { color: var(--gain); }
        .ld .ld-v.loss { color: var(--loss); }
        .ld .ld-s { font-size: 12px; color: var(--text-muted); }
        .ld .ld-bar { display: block; height: 5px; border-radius: 999px; background: var(--canvas-soft); overflow: hidden; }
        .ld .ld-bar span { display: block; height: 100%; background: var(--warn); border-radius: 999px; }
        .ld .ld-bar span.hot { background: var(--loss); }
        .ld .ld-h { margin: 6px 0 0; font-size: 14px; font-weight: 800; color: var(--text); }
        .ld .ld-h-row { display: flex; align-items: center; justify-content: space-between; gap: 8px 14px; flex-wrap: wrap; }
        .ld .ld-h-aside { font-family: var(--font-data); font-size: 13px; font-weight: 700; }
        .ld .ld-scroll { overflow-x: auto; }
        .ld .ld-log { max-height: 560px; overflow-y: auto; }
        .ld .ld-table { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
        .ld .ld-table th { font-size: 10.5px; font-weight: 800; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-faint);
                           text-align: right; padding: 10px 12px; border-bottom: 1px solid var(--panel-border); white-space: nowrap;
                           position: sticky; top: 0; background: var(--panel); z-index: 1; }
        .ld .ld-table td { text-align: right; padding: 9px 12px; border-bottom: 1px solid var(--border-soft, var(--panel-border));
                           vertical-align: top; white-space: nowrap; }
        .ld .ld-table tbody tr:last-child td { border-bottom: 0; }
        .ld .ld-table tbody tr:hover td { background: var(--panel-tint, var(--canvas-soft)); }
        .ld .ld-table .l { text-align: left; }
        .ld .ld-table td.l { white-space: normal; min-width: 150px; }
        .ld .ld-num { font-family: var(--font-data); font-weight: 700; }
        .ld .ld-row-dim td { color: var(--text-muted); }
        .ld .ld-why { max-width: 420px; }
        .ld .ld-sub { font-size: 11.5px; color: var(--text-muted); line-height: 1.45; margin-top: 2px; white-space: normal; }
        .ld .ld-chip { display: inline-block; font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 999px; margin-left: 4px;
                       background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); }
        .ld .ld-badge { display: inline-block; font-size: 11px; font-weight: 800; padding: 2px 8px; border-radius: 999px; white-space: nowrap; }
        .ld .ld-badge.open { background: var(--brand-dim); color: var(--brand); }
        .ld .ld-badge.closed { background: var(--gain-dim); color: var(--gain); }
        .ld .ld-badge.skipped { background: var(--canvas-soft); color: var(--text-muted); border: 1px solid var(--panel-border); }
        .ld .ld-badge.error { background: var(--loss-dim); color: var(--loss); }
        .ld .ld-side { display: inline-block; font-size: 11px; font-weight: 800; padding: 2px 8px; border-radius: 6px; }
        .ld .ld-side.long { background: var(--gain-dim); color: var(--gain); }
        .ld .ld-side.short { background: var(--loss-dim); color: var(--loss); }
        .ld .ld-foot { margin: 0; padding: 8px 12px; font-size: 11.5px; color: var(--text-muted); border-top: 1px solid var(--panel-border); }
        .ld .ld-pos-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(260px, 1fr)); gap: 12px; }
        .ld .ld-pos { padding: 14px 16px; display: flex; flex-direction: column; gap: 8px; border-top: 3px solid var(--panel-border); }
        .ld .ld-pos.long { border-top-color: var(--gain); }
        .ld .ld-pos.short { border-top-color: var(--loss); }
        .ld .ld-pos-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 13px; }
        .ld .ld-pos-pnl { font-family: var(--font-data); font-size: 20px; font-weight: 700; }
        .ld .ld-pos-dl { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 6px 10px; margin: 0; }
        .ld .ld-pos-dl dt { font-size: 10px; font-weight: 800; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-faint); }
        .ld .ld-pos-close { align-self: flex-start; padding: 6px 12px; }
        .ld .ld-pos-gone { font-size: 12px; line-height: 1.45; color: var(--text-secondary); padding: 6px 8px; border-radius: 8px;
                           background: var(--warn-dim); border: 1px solid var(--warn-border); }
        .ld .ld-chip.ld-chip-warn { margin-left: 0; color: var(--warn); border-color: var(--warn-border); background: var(--panel); }
        .ld .ld-pos-dl dd { margin: 0; font-family: var(--font-data); font-size: 12.5px; color: var(--text); overflow-wrap: anywhere; }
        .ld .ld-filters { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 6px; }
        .ld .ld-fchip { font-size: 12px; font-weight: 700; padding: 5px 11px; border-radius: 999px; cursor: pointer; background: var(--panel);
                        border: 1px solid var(--panel-border); color: var(--text-muted); }
        .ld .ld-fchip span { font-family: var(--font-data); margin-left: 3px; color: var(--text-faint); }
        .ld .ld-fchip.on { background: var(--text); color: var(--panel); border-color: var(--text); }
        .ld .ld-fchip.on span { color: var(--panel); }
        .ld .ld-dim { margin: 0; font-size: 12px; color: var(--text-muted); }
        .ld .ld-empty { padding: 14px 16px; border-radius: 14px; border: 1px dashed var(--panel-border); }
        .ld .ld-more-info { padding: 12px 16px; }
        .ld .ld-more-info summary { cursor: pointer; font-size: 13px; font-weight: 800; color: var(--text); }
        .ld .ld-notes { margin: 10px 0 0; padding-left: 18px; font-size: 12px; line-height: 1.6; color: var(--text-muted); }
        .ld .ld-switch-row { display: flex; align-items: center; gap: 14px; }
        .ld .ld-switch { position: relative; flex: 0 0 auto; width: 62px; height: 34px; border-radius: 999px; padding: 0; border: 0;
                         background: var(--text-faint); cursor: pointer; transition: background 0.15s; }
        .ld .ld-switch.on { background: var(--gain-solid); }
        .ld .ld-switch:disabled { opacity: 0.5; cursor: not-allowed; }
        .ld .ld-switch:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
        .ld .ld-knob { position: absolute; top: 4px; left: 4px; width: 26px; height: 26px; border-radius: 50%; background: var(--on-accent);
                       box-shadow: var(--shadow-sm); transition: left 0.15s; }
        .ld .ld-switch.on .ld-knob { left: 32px; }
        .ld .ld-switch-text { display: flex; flex-direction: column; gap: 2px; font-size: 13px; line-height: 1.45; color: var(--text-muted); }
        .ld .ld-switch-text b { font-size: 15px; color: var(--text); }
        .ld .ld-ctl label.ld-check { flex-direction: row; align-items: center; gap: 6px; font-weight: 600; font-size: 12.5px; }
        .ld .ld-ctl label.ld-check input { min-width: 0; width: auto; padding: 0; }
        .ld .ld-risk-row { display: flex; align-items: center; gap: 8px 12px; flex-wrap: wrap; }
        .ld .ld-risk-k { font-size: 12.5px; font-weight: 800; color: var(--text); }
        .ld .ld-seg { display: inline-flex; border: 1px solid var(--panel-border); border-radius: 10px; overflow: hidden;
                      background: var(--panel); }
        .ld .ld-seg-b { padding: 7px 14px; font-size: 13px; font-weight: 700; border: 0; border-left: 1px solid var(--panel-border);
                        background: transparent; color: var(--text); cursor: pointer; font-variant-numeric: tabular-nums; white-space: nowrap; }
        .ld .ld-seg-b:first-child { border-left: 0; }
        .ld .ld-seg-b.on { background: var(--text); color: var(--panel); }
        .ld .ld-seg-b:disabled { cursor: default; opacity: 0.6; }
        .ld .ld-seg-b:focus-visible { outline: 2px solid var(--accent); outline-offset: -2px; }
        .ld .ld-risk-s { flex: 1 1 260px; font-size: 12px; line-height: 1.45; color: var(--text-muted); }
        .ld .ld-strats td.ld-strat { min-width: 200px; max-width: 280px; }
        .ld .ld-strats td { vertical-align: top; }
        .ld .ld-strats td .ld-badge + .ld-side { margin-left: 4px; }
        .ld .ld-row-on td { background: var(--brand-dim); }
        .ld .ld-row-on td:first-child { box-shadow: inset 3px 0 0 var(--brand); }
        .ld .ld-table tbody tr.ld-row-on:hover td { background: var(--brand-dim); }
        .ld .ld-chip-src { background: var(--warn-dim); border-color: var(--warn-border); color: var(--text-secondary); }
        /* 9 Dec 2026: a Main Desk strategy also on the Premium Crypto or Premium Gold Desk, labelled under its name */
        .ld .ld-also-row { display: flex; flex-wrap: wrap; gap: 4px; margin-top: 4px; }
        .ld .ld-also { display: inline-flex; align-items: center; gap: 5px; padding: 1px 8px; border-radius: 999px;
                       font-size: 11.5px; font-weight: 700; color: var(--gain); background: var(--gain-dim);
                       text-decoration: none; white-space: nowrap; }
        .ld .ld-also:hover { text-decoration: underline; }
        .ld .ld-also-d { font-size: 8px; }
        .ld .ld-also-s { font-weight: 600; opacity: 0.85; }
        .ld .ld-pad { padding: 12px 14px; }
        /* 29 Nov 2026 (evening): a view of the gold desk - its note in place of the desk's switch, its results' note
           and the best performers' rule */
        .ld .ld-scope { display: flex; flex-wrap: wrap; align-items: center; gap: 8px 14px; font-size: 12.5px; line-height: 1.5;
                        color: var(--text-secondary); }
        .ld .ld-scope > span { flex: 1 1 320px; min-width: 0; }
        .ld .ld-res-note { margin: 0; font-size: 11.5px; line-height: 1.5; color: var(--text-muted); }
        .ld .ld-best-rule { margin: 0 0 8px; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .ld .ld-res { padding: 14px 16px; display: flex; flex-direction: column; gap: 12px; }
        .ld .ld-res-head { display: flex; flex-wrap: wrap; align-items: baseline; gap: 4px 12px; }
        .ld .ld-res-head b { font-size: 14px; font-weight: 800; color: var(--text); }
        .ld .ld-res-head span { font-size: 12px; color: var(--text-muted); }
        .ld .ld-res-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(150px, 1fr)); gap: 14px 16px; margin: 0; }
        .ld .ld-res-grid > div { display: flex; flex-direction: column; gap: 2px; min-width: 0; padding-left: 10px;
                                 border-left: 2px solid var(--panel-border); }
        .ld .ld-res-grid dt { font-size: 10px; font-weight: 800; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-faint); }
        .ld .ld-res-grid dd { margin: 0; font-family: var(--font-data); font-size: 17px; font-weight: 700; color: var(--text);
                              font-variant-numeric: tabular-nums; overflow-wrap: anywhere; }
        .ld .ld-res-grid dd.gain { color: var(--gain); }
        .ld .ld-res-grid dd.loss { color: var(--loss); }
        .ld .ld-res-grid dd.ld-res-s { font-family: inherit; font-size: 11.5px; font-weight: 400; color: var(--text-muted); line-height: 1.4; }
        .ld .ld-strats th { white-space: normal; line-height: 1.3; vertical-align: bottom; padding: 10px 9px; }
        .ld .ld-strats th:not(.l) { max-width: 86px; }
        .ld .ld-strats td { padding: 9px 9px; }
        .ld .ld-strats td.ld-num { white-space: nowrap; }
        .ld .ld-strats td.l { min-width: 118px; }
        .ld .ld-signals td:nth-child(4) { font-family: var(--font-data); }
        .ld .ld-table td.ld-num.gain { color: var(--gain); }      /* a result keeps its colour in a dimmed row */
        .ld .ld-table td.ld-num.loss { color: var(--loss); }
        /* 23 Nov: rank, each strategy's own switch and lots */
        .ld .ld-strats td.ld-rk { font-family: var(--font-data); font-weight: 800; font-size: 13.5px; text-align: center; cursor: help; }
        .ld .ld-strats td.ld-rk.hi { color: var(--gain); }
        .ld .ld-strats td.ld-rk.mid { color: var(--warn); }
        .ld .ld-strats td.ld-rk.lo { color: var(--text-faint); }
        /* 29 Nov: the tiers - a label under the rank, drawn from data-tier so the cell's text stays the rank number the
           app-wide sorter reads - the chance after luck, the trades needed, the warning chips and the tier counts */
        .ld .ld-strats td.ld-rk.t-proven { color: var(--gain); }
        .ld .ld-strats td.ld-rk.t-promising { color: var(--warn); }
        .ld .ld-strats td.ld-rk.t-unproven { color: var(--text-secondary); }
        .ld .ld-strats td.ld-rk.t-losing { color: var(--loss); }
        .ld .ld-strats td.ld-rk[data-tier]::after { content: attr(data-tier); display: block; font-family: var(--font-ui);
                        font-size: 10px; font-weight: 700; line-height: 1.3; white-space: nowrap; }
        .ld .ld-strats td.ld-pl { font-family: var(--font-data); font-weight: 700; }
        .ld .ld-strats td.ld-pl.hi { color: var(--gain); }
        .ld .ld-strats td.ld-pl.mid { color: var(--warn); }
        .ld .ld-strats td.ld-pl.lo { color: var(--text-muted); }
        .ld .ld-strats td.ld-need[data-need]::after { content: attr(data-need); display: block; font-size: 10.5px; line-height: 1.35;
                        color: var(--text-muted); white-space: nowrap; }
        .ld .ld-strats td.ld-warns { white-space: normal; min-width: 96px; }
        .ld .ld-wchip { display: inline-block; font-size: 10.5px; font-weight: 700; padding: 1px 7px; margin: 1px 4px 1px 0;
                        border-radius: 999px; background: var(--warn-dim); border: 1px solid var(--warn-border);
                        color: var(--text-secondary); white-space: nowrap; }
        .ld .ld-tiers { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 10px; margin: 0 0 8px; font-size: 12px; }
        .ld .ld-tier { display: inline-flex; align-items: center; gap: 5px; padding: 2px 9px; border-radius: 999px; font-weight: 700;
                       border: 1px solid var(--panel-border); background: var(--panel); cursor: help; }
        .ld .ld-tier b { font-family: var(--font-data); }
        .ld .ld-tier.t-proven { color: var(--gain); border-color: var(--gain); }
        .ld .ld-tier.t-promising { color: var(--warn); border-color: var(--warn-border); }
        .ld .ld-tier.t-unproven { color: var(--text-secondary); }
        .ld .ld-tier.t-losing { color: var(--loss); border-color: rgba(var(--loss-rgb), 0.35); }
        .ld .ld-strats td.ld-onoff, .ld .ld-strats td.ld-lots-c { text-align: left; white-space: nowrap; }
        .ld .ld-mini { display: inline-flex; align-items: center; gap: 6px; padding: 2px 8px 2px 2px; border-radius: 999px; cursor: pointer;
                       border: 1px solid var(--panel-border); background: var(--canvas-soft); color: var(--text-muted);
                       font-size: 11.5px; font-weight: 800; transition: background 0.15s; }
        .ld .ld-del { padding: 4px 12px; border: 1px solid var(--loss); border-radius: 8px; background: transparent; color: var(--loss);
                      font: inherit; font-size: 12px; font-weight: 700; cursor: pointer; white-space: nowrap; }
        .ld .ld-del:hover:not(:disabled) { background: var(--loss-dim); }
        .ld .ld-del:disabled { cursor: not-allowed; opacity: 0.5; }
        .ld .ld-del:focus-visible { outline: 2px solid var(--loss); outline-offset: 2px; }
        .ld .ld-del-row { display: block; margin: 8px auto 0; padding: 3px 10px; }
        .ld .ld-delall { display: flex; flex-wrap: wrap; align-items: center; gap: 10px; margin: 0 0 10px; font-size: 12.5px; }
        /* several at once: a tick box under each switched-off switch, and a bar that stays on screen while the table is */
        .ld .ld-tick { display: flex; width: fit-content; align-items: center; gap: 7px; margin: 8px auto 0; padding: 4px 10px 4px 8px;
                       border: 1px solid var(--panel-border); border-radius: 8px; background: var(--panel); color: var(--text);
                       font-size: 12px; font-weight: 700; cursor: pointer; }
        .ld .ld-tick input { width: 16px; height: 16px; margin: 0; accent-color: var(--loss-solid); cursor: inherit; }
        .ld .ld-tick:hover:not(.no), .ld .ld-tick.on { border-color: var(--loss); }
        .ld .ld-tick.on { background: var(--loss-dim); color: var(--loss); }
        .ld .ld-tick.no { cursor: not-allowed; opacity: 0.55; }
        .ld .ld-tick:focus-within { outline: 2px solid var(--loss); outline-offset: 2px; }
        .ld .ld-strats tr.ld-row-sel td { background: var(--loss-dim); }
        .ld .ld-pickbar { position: sticky; bottom: 12px; z-index: 30; display: flex; flex-wrap: wrap; align-items: center;
                          gap: 10px 18px; padding: 12px 16px; border: 1px solid var(--loss); border-radius: 14px;
                          background: var(--panel); box-shadow: var(--shadow-md); font-size: 12.5px; }
        .ld .ld-pickbar-t { flex: 1 1 300px; min-width: 0; display: flex; flex-direction: column; gap: 3px; }
        .ld .ld-pickbar-t b { font-size: 14px; font-weight: 800; color: var(--text); }
        .ld .ld-pickbar-t span { max-height: 4.2em; overflow-y: auto; line-height: 1.4; color: var(--text-muted); overflow-wrap: anywhere; }
        .ld .ld-pickbar-b { display: flex; flex-wrap: wrap; align-items: center; gap: 8px; }
        .ld .ld-pickbar .ld-fchip:disabled { cursor: not-allowed; opacity: 0.5; }
        .ld .ld-del.solid { padding: 7px 16px; background: var(--loss-solid); border-color: var(--loss-solid); color: #fff; font-size: 12.5px; }
        .ld .ld-del.solid:hover:not(:disabled) { background: var(--loss-solid); filter: brightness(0.92); }
        .ld .ld-mini-k { width: 16px; height: 16px; border-radius: 50%; background: var(--text-faint); transition: background 0.15s; }
        .ld .ld-mini.on { background: var(--gain-dim); border-color: var(--gain); color: var(--gain); }
        .ld .ld-mini.on .ld-mini-k { background: var(--gain-solid); }
        .ld .ld-mini:disabled { cursor: not-allowed; opacity: 0.6; }
        .ld .ld-mini:focus-visible, .ld .ld-lot-b:focus-visible, .ld .ld-lot-v:focus-visible, .ld .ld-lot-save:focus-visible {
          outline: 2px solid var(--accent); outline-offset: 2px; }
        .ld .ld-lot { position: relative; display: inline-flex; align-items: center; gap: 3px; }
        /* 24 Nov 2026: under each lots stepper, what the lots being set are worth now; drawn from data attributes so the
           cell's text stays the lots number the app-wide sorter reads */
        .ld .ld-lot-cell { display: inline-flex; flex-direction: column; align-items: flex-end; gap: 3px; }
        .ld .ld-lot-m { display: flex; flex-direction: column; align-items: flex-end; font-size: 10.5px; line-height: 1.35;
                        color: var(--text-muted); font-variant-numeric: tabular-nums; white-space: nowrap; }
        .ld .ld-lot-m::before { content: attr(data-v); color: var(--text-secondary); font-weight: 700; }
        .ld .ld-lot-m::after { content: attr(data-g); }
        .ld .ld-lot.dirty + .ld-lot-m::before { color: var(--warn); }
        /* 27 Nov 2026: rupees under a dollar figure (capital invested, returns), drawn from a data attribute so the
           cell's text stays the dollar figure the app-wide sorter reads */
        .ld .ld-rs { display: block; font-size: 10.5px; line-height: 1.35; font-weight: 400; color: var(--text-muted);
                     white-space: nowrap; }
        .ld .ld-rs::after { content: attr(data-r); }
        .ld .ld-prot { margin: 6px 0 10px; font-size: 12.5px; line-height: 1.5; }
        .ld .gain .ld-rs, .ld .loss .ld-rs { color: inherit; opacity: 0.85; }
        /* the Premium Gold book's "Trade size and money" panel (24 Nov 2026) */
        .ld .ld-sz { padding: 14px 16px; display: flex; flex-direction: column; gap: 12px; }
        .ld .ld-sz-head { display: flex; flex-direction: column; gap: 4px; }
        .ld .ld-sz-head b { font-size: 14px; font-weight: 800; color: var(--text); }
        .ld .ld-sz-head span { font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        .ld .ld-sz-grid { display: grid; grid-template-columns: minmax(0, 4fr) minmax(0, 8fr); gap: 16px 20px; align-items: start; }
        .ld .ld-sz-block { min-width: 0; display: flex; flex-direction: column; gap: 6px; }
        .ld .ld-sz-block h5 { margin: 0; font-size: 10.5px; font-weight: 800; letter-spacing: 0.05em; text-transform: uppercase;
                              color: var(--text-faint); }
        .ld .ld-sz-x { overflow-x: auto; border: 1px solid var(--panel-border); border-radius: 10px; }
        .ld .ld-sz-table { width: 100%; border-collapse: collapse; font-size: 12px; font-variant-numeric: tabular-nums; }
        .ld .ld-sz-table th { font-size: 10px; font-weight: 800; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-faint);
                              text-align: right; padding: 7px 10px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .ld .ld-sz-table td { text-align: right; padding: 7px 10px; border-bottom: 1px solid var(--border-soft, var(--panel-border));
                              white-space: nowrap; vertical-align: top; color: var(--text); }
        .ld .ld-sz-table tbody tr:last-child td { border-bottom: 0; }
        .ld .ld-sz-table .l { text-align: left; }
        .ld .ld-sz-table td.l { white-space: normal; min-width: 130px; }
        .ld .ld-sz-table tfoot td { border-bottom: 0; border-top: 1px solid var(--panel-border); font-weight: 700;
                                    background: var(--canvas-soft); }
        .ld .ld-sz-in { display: inline-flex; align-items: center; gap: 4px; color: var(--text-muted); }
        .ld .ld-sz-in input { width: 84px; height: 24px; padding: 0 6px; border-radius: 6px; border: 1px solid var(--panel-border);
                              background: var(--panel); color: var(--text); font-family: var(--font-data); font-size: 12px; }
        .ld .ld-sz-in input:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
        .ld .ld-sz-in input:disabled { opacity: 0.6; }
        .ld .ld-sz-note { margin: 0; font-size: 11.5px; line-height: 1.5; color: var(--text-muted); }
        @media (max-width: 1300px) { .ld .ld-sz-grid { grid-template-columns: minmax(0, 1fr); } }
        @media (max-width: 640px) {
          .ld .ld-sz { padding: 12px; }
          .ld .ld-sz-table th, .ld .ld-sz-table td { padding: 6px 8px; }
          .ld .ld-sz-table td.l { min-width: 110px; }
          .ld .ld-sz-in input { width: 70px; }
        }
        .ld .ld-sr { position: absolute; width: 1px; height: 1px; padding: 0; margin: -1px; overflow: hidden; clip: rect(0 0 0 0);
                     white-space: nowrap; border: 0; }
        .ld .ld-lot-b { width: 22px; height: 22px; border-radius: 6px; border: 1px solid var(--panel-border); background: var(--panel);
                        color: var(--text); cursor: pointer; font-size: 14px; font-weight: 800; line-height: 1; padding: 0; }
        .ld .ld-lot-b:disabled { cursor: not-allowed; opacity: 0.4; }
        .ld .ld-dec::before { content: "−"; }
        .ld .ld-inc::before { content: "+"; }
        .ld .ld-undo::before { content: "✕"; font-size: 11px; }
        .ld .ld-lot-v { width: 44px; height: 22px; padding: 0 4px; border-radius: 6px; border: 1px solid var(--panel-border);
                        background: var(--panel); color: var(--text); font-family: var(--font-data); font-size: 12.5px;
                        font-weight: 700; text-align: center; -moz-appearance: textfield; }
        .ld .ld-lot-v::-webkit-outer-spin-button, .ld .ld-lot-v::-webkit-inner-spin-button { -webkit-appearance: none; margin: 0; }
        .ld .ld-lot-v:disabled { opacity: 0.7; }
        .ld .ld-lot.dirty .ld-lot-v { border-color: var(--warn-border); background: var(--warn-dim); }
        .ld .ld-lot-save { height: 22px; padding: 0 9px; border-radius: 6px; border: 0; background: var(--text); color: var(--panel);
                           font-size: 11.5px; font-weight: 800; cursor: pointer; }
        .ld .ld-lot-save:disabled { opacity: 0.5; cursor: not-allowed; }
        .ld .ld-row-off td:not(.ld-onoff):not(.ld-lots-c):not(.ld-rk):not(.cmb-c) { opacity: 0.55; }
        /* the first column's tick boxes (delta-live/Combined.tsx, with a ticked row's tint) */
        .ld .ld-strats .cmb-c { width: 38px; min-width: 38px; padding: 4px 2px; text-align: center; }
        .ld .ld-pickmsg { margin: 0 0 8px; }
        .ld .ld-note-i { display: inline-flex; vertical-align: -2px; margin-left: 5px; color: var(--warn); cursor: help; }
        .ld .ld-note-v { margin-top: 6px; padding: 6px 8px; border-left: 3px solid var(--warn-border); background: var(--warn-dim);
                         border-radius: 0 6px 6px 0; font-size: 12px; line-height: 1.4; color: var(--text); white-space: pre-wrap;
                         overflow-wrap: anywhere; }
        .ld .ld-note-add, .ld .ld-note-e { margin-top: 5px; padding: 1px 0; border: 0; background: none; color: var(--text-muted);
                         font-size: 11.5px; font-weight: 700; cursor: pointer; display: inline-flex; gap: 4px; align-items: center; }
        .ld .ld-note-e { margin: 0 0 0 8px; }
        .ld .ld-note-add:hover, .ld .ld-note-e:hover { color: var(--text); text-decoration: underline; }
        .ld .ld-note-ed { margin-top: 6px; display: flex; flex-direction: column; gap: 5px; }
        .ld .ld-note-ed textarea { width: 100%; min-width: 190px; padding: 6px 8px; border-radius: 6px; border: 1px solid var(--panel-border);
                         background: var(--panel); color: var(--text); font: inherit; font-size: 12.5px; resize: vertical; }
        .ld .ld-note-row { display: flex; align-items: center; gap: 6px; flex-wrap: wrap; font-size: 11px; }
        .ld .ld-note-del, .ld .ld-note-x { height: 22px; padding: 0 8px; border-radius: 6px; border: 1px solid var(--panel-border);
                         background: var(--panel); color: var(--text); font-size: 11.5px; font-weight: 700; cursor: pointer; }
        .ld .ld-note-del { color: var(--loss); }
        .ld .ld-xtop { position: sticky; top: 0; z-index: 3; overflow-x: auto; overflow-y: hidden; margin: 0 1px;
                       padding-top: 3px; background: var(--canvas); }
        .ld .ld-xtop[hidden] { display: none; }
        .ld .ld-xtop > div { height: 1px; }
        /* 24 Nov: each list's strategy filter, a search box with its list of strategies */
        .ld .ld-fsel { position: relative; display: inline-flex; align-items: center; max-width: 100%; font-size: 12px;
                       font-weight: 700; letter-spacing: 0; text-transform: none; }
        .ld .ld-fsel-i { position: absolute; left: 10px; top: 50%; width: 13px; height: 13px; transform: translateY(-50%);
                         color: var(--text-faint); pointer-events: none; }
        .ld .ld-fsel input { width: 150px; max-width: 100%; min-width: 0; font-family: inherit; font-size: 12px; font-weight: 700;
                             padding: 5px 28px 5px 29px; border-radius: 999px; border: 1px solid var(--panel-border);
                             background: var(--panel); color: var(--text); cursor: pointer; text-overflow: ellipsis;
                             transition: width 0.12s; }
        .ld .ld-fsel input::placeholder { color: var(--text-muted); opacity: 1; }
        .ld .ld-fsel input:hover { border-color: var(--panel-border-hover); }
        .ld .ld-fsel input:focus { outline: none; cursor: text; border-color: var(--brand); box-shadow: 0 0 0 2px var(--brand-dim); }
        .ld .ld-fsel.open input, .ld .ld-fsel.on input { width: 250px; }
        .ld .ld-fsel.on input { border-color: var(--brand); background: var(--brand-dim); color: var(--brand); }
        .ld .ld-fsel.on .ld-fsel-i { color: var(--brand); }
        .ld .ld-fsel-c { position: absolute; right: 11px; top: 50%; transform: translateY(-50%); pointer-events: none;
                         font-size: 10px; color: var(--text-faint); }
        .ld .ld-fsel-c::before { content: "▾"; }
        .ld .ld-fsel-x { position: absolute; right: 5px; top: 50%; transform: translateY(-50%); width: 20px; height: 20px;
                         padding: 0; border: 0; border-radius: 50%; background: transparent; color: var(--brand); cursor: pointer;
                         font-size: 10px; line-height: 20px; text-align: center; }
        .ld .ld-fsel-x::before { content: "✕"; }
        .ld .ld-fsel-x:hover { background: var(--panel); }
        .ld .ld-fsel-x:focus-visible { outline: 2px solid var(--accent); outline-offset: 1px; }
        .ld .ld-fsel-list { position: absolute; top: calc(100% + 5px); left: 0; z-index: 40; display: flex; flex-direction: column;
                            width: max-content; min-width: 100%; max-width: min(480px, calc(100vw - 32px)); max-height: 340px;
                            overflow-y: auto; overscroll-behavior: contain; padding: 4px; border-radius: 12px;
                            background: var(--panel); border: 1px solid var(--panel-border); box-shadow: var(--shadow-md);
                            font-size: 12.5px; font-weight: 400; text-align: left; }
        .ld .ld-fsel-list.r { left: auto; right: 0; }
        .ld .ld-fsel-o { display: flex; align-items: baseline; gap: 8px; padding: 6px 10px; border-radius: 8px; cursor: pointer;
                         color: var(--text); white-space: nowrap; min-width: 0; }
        .ld .ld-fsel-o b { font-weight: 800; flex: 0 0 auto; }
        .ld .ld-fsel-d { color: var(--text-muted); overflow: hidden; text-overflow: ellipsis; min-width: 0; }
        .ld .ld-fsel-n { margin-left: auto; padding-left: 14px; font-family: var(--font-data); color: var(--text-faint); flex: 0 0 auto; }
        .ld .ld-fsel-o.hi { background: var(--canvas-soft); }
        .ld .ld-fsel-o.cur b { color: var(--brand); }
        .ld .ld-fsel-o.all b { font-weight: 700; color: var(--text-secondary); }
        .ld .ld-fsel-o.all.cur b { color: var(--brand); }
        .ld .ld-fsel-none { cursor: default; color: var(--text-muted); white-space: normal; }
        @media (max-width: 640px) {
          .ld .ld-v { font-size: 19px; } .ld .ld-ctl input { min-width: 140px; } .ld .ld-seg-b { padding: 7px 10px; }
          .ld .ld-status { padding: 14px; } .ld .ld-pos-dl { grid-template-columns: repeat(2, minmax(0, 1fr)); }
          .ld .ld-tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 10px; } .ld .ld-tile { padding: 12px; }
          .ld .ld-res { padding: 12px; } .ld .ld-res-grid { grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
          .ld .ld-res-grid dd { font-size: 15px; }
        }
      `}</style>
    </div>
  );
}

export default function LiveDelta({ desk = "gold", intro, scope = null, onMain, cols = "classic", fresh = false,
  alsoOn = null, addTo = null }: {
  desk?: "gold" | "crypto" | "premium_gold" | "premium_btc" | "premium_set01" | "premium_gold_set01"
    | "premium_crypto_desk" | "premium_gold_desk" | "tg_crypto" | "tg_gold"; intro?: ReactNode;
  // a view of the gold desk's strategies (29 Nov 2026, evening): the same desk, its routes and requests, shown for those
  // strategies only; onMain opens the desk's own tab
  scope?: ScopeKey | null; onMain?: () => void;
  // the strategies table's column order (29 Nov, night): the Delta Exchange Live Trading module passes "delta"
  cols?: ColOrder;
  // the desk's own data only, from its start (9 Dec 2026, freshStatus): the Premium Crypto and Premium Gold Desk tabs
  fresh?: boolean;
  // the Main Desk's strategies also on the Premium Crypto or Premium Gold Desk, labelled under their names (9 Dec 2026)
  alsoOn?: Record<string, AlsoOn[]> | null;
  // the desks each strategy can be added to from its row (10 Dec 2026): the Delta page's Main Desk only
  addTo?: PageDeskKey[] | null }) {
  // the gold desk keeps the original routes (they work on every server build); other desks use /live/desk/{desk}
  const base = desk === "gold" ? "/api/premium-paper/live" : `/api/premium-paper/live/desk/${desk}`;
  const [s, setS] = useState<LiveStatus | null>(null);
  const [err, setErr] = useState<string | null>(null);
  const [pin, setPin] = useState("");
  const [remember, setRemember] = useState(false);
  const [saved, setSaved] = useState(false);
  const [ask, setAsk] = useState<Ask>(null);
  const [pendingRisk, setPendingRisk] = useState<number | "min" | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<string | null>(null);
  const [now, setNow] = useState(() => Date.now() / 1000);
  const [pickBusy, setPickBusy] = useState<string | null>(null);      // the strategy whose change is being saved
  const [pendingPick, setPendingPick] = useState<PickChange | null>(null);
  const [pickMsg, setPickMsg] = useState<string | null>(null);   // the last strategy change, shown above its table
  // each strategy's own note (24 Nov): null until read, and it stays null on a server without the notes routes
  const [notes, setNotes] = useState<Record<string, Note> | null>(null);
  const [noteMax, setNoteMax] = useState(1000);
  const [noteBusy, setNoteBusy] = useState<string | null>(null);
  const [closeBusy, setCloseBusy] = useState<string | null>(null);    // the trade being closed now (2 Dec 2026)
  const [closeMsg, setCloseMsg] = useState<string | null>(null);      // the last close, shown over the open positions
  const [bookBusy, setBookBusy] = useState<string | null>(null);      // the trade being booked closed (3 Dec 2026)
  const notesUrl = `/api/premium-paper/live/notes/${desk}`;
  const tg = isTg(desk);                                              // its picks are Telegram channels (1 Jan 2027)

  const load = useCallback(async () => {
    try {
      setS(await apiFetch(base));
      setErr(null);
    } catch (e) {
      setErr(e instanceof Error ? e.message : "Could not read the desk.");
    }
    setNow(Date.now() / 1000);
  }, [base]);
  useEffect(() => {
    load();
    const t = setInterval(load, 15000);
    return () => clearInterval(t);
  }, [load]);
  // 10 Dec 2026: a strategy's desks changed from a row's Delta Live control (DeltaAddPick): this desk read again now,
  // past the caches, so a strategy added, taken off or switched shows at once
  useEffect(() => {
    const f = async () => {
      try {
        setS(await apiFetch(`${base}?fresh=true`));
        setErr(null);
      } catch { /* the next read (15 s) shows it */ }
      setNow(Date.now() / 1000);
    };
    window.addEventListener("delta-picks-changed", f);
    return () => window.removeEventListener("delta-picks-changed", f);
  }, [base]);
  const loadNotes = useCallback(async () => {
    try {
      const r = await apiFetch(notesUrl);
      if (r && r.notes && typeof r.notes === "object") { setNotes(r.notes); if (r.max) setNoteMax(r.max); }
    } catch { /* an older server (no notes routes) or a blip: keep what is shown */ }
  }, [notesUrl]);
  useEffect(() => {
    loadNotes();
    const t = setInterval(loadNotes, 60000);
    return () => clearInterval(t);
  }, [loadNotes]);
  const onNote = async (p: Pick, text: string) => {
    const key = pkey(p);
    setNoteBusy(key);
    try {
      const r = await apiFetch(notesUrl, { method: "POST", body: JSON.stringify({ key, text }) });
      if (r?.ok) {
        setNotes((m) => { const n = { ...(m ?? {}) }; if (r.text) n[key] = { text: r.text, at: r.at ?? null }; else delete n[key]; return n; });
        setPickMsg(r.text ? `${p.acct}: note saved.` : `${p.acct}: note deleted.`);
        return true;
      }
      setPickMsg(`${p.acct}: ${r?.why ?? "the note was not saved"}`);
    } catch (e) {
      setPickMsg(`${p.acct}: ${e instanceof Error ? e.message : "the note was not saved"}`);
    } finally {
      setNoteBusy(null);
    }
    return false;
  };

  // a PIN saved on this device (only when the owner ticks "Remember"): the switch then turns ON with one confirmation
  useEffect(() => {
    const p = readPin();
    if (p) { setPin(p); setRemember(true); setSaved(true); }
  }, []);
  const forget = () => { keepPin(null); setSaved(false); setPin(""); setRemember(false); };

  const act = async (key: "shadow" | "live" | "off" | "flatten" | "risk", usePin = "", riskUsd: number | "min" = 0) => {
    setBusy(key);
    setMsg(null);
    try {
      const r = key === "flatten"
        ? await apiFetch(`${base}/flatten`, { method: "POST", body: JSON.stringify({ pin: usePin }) })
        : key === "risk"
          ? await apiFetch(`${base}/risk`, { method: "POST", body: JSON.stringify({ risk_usd: riskUsd, pin: usePin }) })
          : await apiFetch(`${base}/mode`, { method: "POST",
              body: JSON.stringify(key === "live" ? { mode: "live", pin: usePin, confirm: "REAL MONEY" } : { mode: key }) });
      if (r?.status) setS(r.status);
      const pinned = key === "live" || key === "flatten" || key === "risk";
      if (r?.ok) {
        setMsg(key === "live" ? "Live trading is ON: a real order goes to Delta for the next signal."
          : key === "flatten" ? "Every position is closed, and live trading is OFF."
          : key === "risk" && tg ? (riskUsd === "min" ? "From the next signal, each signal takes its channel's own lots."
            : `From the next signal, a signal loses at most ${usd(riskUsd)} at its stop, plus fees.`)
          : key === "risk" ? (riskUsd === "min" ? "From the next signal, every trade is 1 contract, the smallest order."
            : `From the next signal, a trade loses at most ${usd(riskUsd)} at its stop, plus fees.`)
          : key === "off" ? "Live trading is OFF: no new trades." : "Shadow test running: decisions are logged, nothing is sent.");
        setAsk(null);
        setPendingRisk(null);
        if (pinned && usePin) {
          if (remember) { keepPin(usePin); setSaved(true); } else forget();
        }
      } else {
        const why = r?.why ?? "Refused.";
        setMsg(why);
        if (/wrong PIN|locked/i.test(why)) {   // a saved PIN that no longer works is forgotten, and the PIN is asked again
          forget();
          if (pinned) setAsk(key as Ask);
        }
      }
    } catch (e) {
      setMsg(e instanceof Error ? e.message : "The request failed.");
    } finally {
      setBusy(null);
      setNow(Date.now() / 1000);
    }
  };
  const goLive = (p: string) => {
    if (!window.confirm(tg ? (s?.picks.length ? `Turn live trading ON? Every signal that ${s.picks.length === 1 ? "this channel posts" : `these ${s.picks.length} channels post`} from now on becomes a real order on Delta Exchange when its entry price is reached.`
      : "Turn live trading ON? No channel is added yet; a channel you add and switch ON in Telegram signals then trades real money on Delta Exchange.")
      : `Turn live trading ON? A real order goes to Delta Exchange for every new signal of these ${s?.picks.length ?? ""} strategies.`)) return;
    act("live", p);
  };
  const doFlatten = (p: string) => {
    if (!window.confirm("Close every open position this desk holds on Delta now, at the market, and switch live trading OFF?")) return;
    act("flatten", p);
  };
  const onToggle = () => {
    if (s?.mode === "live") { act("off"); return; }   // OFF never needs the PIN: it can only stop new trades
    if (s?.pin_required === false) goLive(""); else if (saved && pin) goLive(pin); else setAsk("live");
  };
  const onFlatten = () => { if (s?.pin_required === false) doFlatten(""); else if (saved && pin) doFlatten(pin); else setAsk("flatten"); };
  const onShadow = () => act(s?.mode === "shadow" ? "off" : "shadow");
  const isCurrent = (r: number | "min") => !!s && (r === "min" ? s.limits.sizing === "min"
    : s.limits.sizing !== "min" && Math.abs(r - s.limits.risk_usd) < 0.005);
  const setRisk = (r: number | "min", p: string) => {
    // one contract, or a lower amount, is always safe; a dollar amount above the current size asks once, since a trade
    // that hits its stop then loses more
    if (typeof r === "number" && (s?.limits.sizing === "min" || r > (s?.limits.risk_usd ?? 0))
      && !window.confirm(tg ? `Set the size to ${usd(r)} of risk a signal? A signal that hits its stop then loses up to ${usd(r)}, whatever its channel's lots.`
        : `Raise the size to ${usd(r)} of risk a trade? A trade that hits its stop then loses up to ${usd(r)}.`)) return;
    act("risk", p, r);
  };
  const onRisk = (r: number | "min") => {
    if (!s || isCurrent(r)) return;
    if (s?.pin_required === false) { setRisk(r, ""); return; }
    if (saved && pin) { setRisk(r, pin); return; }
    setPendingRisk(r);
    setAsk("risk");
  };
  const onSubmitPin = () => {
    if (!pin || busy) return;
    if (ask === "live") goLive(pin);
    else if (ask === "flatten") doFlatten(pin);
    else if (ask === "risk" && pendingRisk !== null) setRisk(pendingRisk, pin);
    else if (ask === "pick" && pendingPick) sendPick(pendingPick, pin, !!pendingPick.raises);
  };
  // one strategy's own lots or switch (23 Nov): OFF and lowering are instant; ON and raising ask once, and send the
  // words the server needs for them (and the PIN, when the server requires one)
  const sendPick = async (ch: PickChange, usePin: string, raises: boolean) => {
    setPickBusy(ch.key);
    setPickMsg(null);
    try {
      const r = await apiFetch(`${base}/pick`, { method: "POST", body: JSON.stringify({ key: ch.key, contracts: ch.contracts, on: ch.on,
        pin: usePin, ...(raises ? { confirm: "REAL MONEY" } : {}) }) });
      if (r?.status) setS(r.status);
      if (r?.ok) {
        setPickMsg(ch.on === false ? `${ch.acct} is OFF: no new real trade (one already open still closes as usual).`
          : ch.on === true && tg ? `${ch.acct} is ON: its signals posted from now on become real orders on Delta${r.status?.mode === "live" ? "" : ", once this desk is LIVE"}.`
          : tg ? `${ch.acct}: ${plural(ch.contracts ?? 1, "lot")} a signal from its next signal.`
          : ch.on === true ? `${ch.acct} is ON: real orders on Delta again (a paper trade of it still open is copied at the next check).`
          : `${ch.acct}: ${ch.contracts} contract${ch.contracts === 1 ? "" : "s"} a trade from its next signal.`
            + (r.also?.length ? ` The same now on ${r.also.map((a: { desk: string }) => bookLabel(a.desk)).join(", ")}, which list it too.` : ""));
        setAsk(null);
        setPendingPick(null);
        if (usePin) { if (remember) { keepPin(usePin); setSaved(true); } else forget(); }
      } else {
        const why = r?.why ?? "Refused.";
        setPickMsg(`${ch.acct}: ${why}`);
        if (/wrong PIN|locked/i.test(why)) { forget(); setPendingPick(ch); setAsk("pick"); }
      }
    } catch (e) {
      setPickMsg(e instanceof Error ? e.message : "The request failed.");
    } finally {
      setPickBusy(null);
      setNow(Date.now() / 1000);
    }
  };
  const onPick = (p: Pick, change: { contracts?: number; on?: boolean }) => {
    if (!s || busy || pickBusy) return;
    const cur = p.cfg ?? { contracts: 1, on: true, max: 1 };
    const ch: PickChange = { key: pkey(p), acct: p.acct, ...change };
    const raises = (change.contracts !== undefined && change.contracts > cur.contracts) || (change.on === true && !cur.on);
    if (raises) {
      const recentPlan = s.recent.find((t) => t.product === p.product && t.plan?.margin_usd && t.plan?.contracts)?.plan;
      const perMargin = recentPlan ? recentPlan.margin_usd / recentPlan.contracts : null;
      const n = change.contracts ?? cur.contracts;
      const mm = lotMoney(s, p.product, n);             // what n contracts are now, in dollars and rupees (24 Nov)
      const text = tg ? (change.on === true
        ? `Switch ${p.acct} ON? Its signals posted from now on place real orders on Delta Exchange, ${plural(n, "lot")} a signal${mm ? ` (about ${dol(mm.value)}${inrIn(mm.value, mm.fx)})` : ""}. Nobody tested this channel on past years.`
        : `Trade ${plural(n, "lot")} a signal on ${p.acct} with real money? `
          + (mm ? `That is about ${dol(mm.value)}${inrIn(mm.value, mm.fx)} a signal, holding about ${dol(mm.margin)}${inrIn(mm.margin, mm.fx)} of margin. ` : "")
          + `Each new signal then risks about ${n} times what one lot loses at its stop. A trade already open keeps its size.`)
        : change.on === true
        ? `Switch ${p.acct} (${p.product}) ON? ${inTrade(p) ? "Its paper trade open now is copied to Delta Exchange at once, at the price then, and each"
          : "Its"} next signal places a real order on Delta Exchange, ${n} contract${n === 1 ? "" : "s"} a trade.`
        : `Trade ${n} contracts a trade on ${p.acct} (${p.product}) with real money? `
          + (mm ? `That is about ${dol(mm.value)} of ${mm.what} a trade${inrIn(mm.value, mm.fx)}, holding about `
            + `${dol(mm.margin)}${inrIn(mm.margin, mm.fx)} of margin. ` : "")
          + `Each new signal then risks ${n} times what one contract `
          + `loses at its stop${!mm && perMargin ? `, and holds about ${usd(perMargin * n)} of margin` : ""}. A trade already open keeps its size. "
          + "It is the strategy's lot size on every book that lists it: it changes there too.`;
      if (!window.confirm(text)) return;
    }
    // lowering or OFF only takes risk away: never a PIN (as switching the desk off); none at all when the owner chose so (15 Nov)
    if (!raises || s.pin_required === false) { sendPick(ch, "", raises); return; }
    if (saved && pin) { sendPick(ch, pin, raises); return; }
    setPendingPick({ ...ch, raises });
    setAsk("pick");
  };
  // switched-off strategies deleted from this desk with all their data there (25 Dec 2026, the owner's ask). It asks once
  // and sends the word the server needs; no order goes to Delta, and nothing on another desk changes.
  const onDelete = async (ps: Pick[]): Promise<boolean> => {
    if (!s || busy || pickBusy || !ps.length) return false;
    const one = ps.length === 1 ? ps[0] : null;
    const names = ps.map((p) => p.acct);
    const trades = ps.reduce((a, p) => a + (p.results?.trades ?? 0), 0);
    const net = ps.reduce((a, p) => a + (p.results?.net_usd ?? 0), 0);
    const desk_ = bookLabel(desk);
    // a sub-account's desk is the only one on its account, so these are its own trades; another desk's row also counts
    // the strategy's trades on the other books that list it, which stay there
    const what = !trades ? "no closed real trade" : s.subaccount
      ? `${plural(trades, "closed real trade")}, ${usd(net, true)} net` : "the closed real trades made on this desk";
    if (!window.confirm(`Delete ${one ? `${one.acct}${tg ? "" : ` (${one.product})`}` : `${ps.length} switched-off ${noun(tg, 2)}`} from ${desk_}?\n\n`
      + (one ? "" : `${names.slice(0, 12).join(", ")}${names.length > 12 ? ` and ${names.length - 12} more` : ""}\n\n`)
      + `All data here goes too: ${what}, plus lots, notes and history. ${desk_}'s P&L, win rate and equity curve will no longer `
      + "count them, so they will differ from the money Delta shows.\n\n"
      + (tg ? "No order is sent to Delta. Telegram signals and the other desks are not changed. "
        : s.subaccount ? "No order is sent to Delta. Paper trades and other desks are not changed. "
        : "No order is sent to Delta and paper trades are not changed. Another desk that lists "
          + `${one ? "it" : "one of them"} keeps it with its own trades, but its totals stop counting the trades made here. `
          + (s.limits.delete_hides ? "They leave the P&L & Activity Tracker too; the account's own totals there stay, as they are "
            + "Delta's figures. " : "The P&L & Activity Tracker still shows them: it reads Delta's own records. "))
      + "This page cannot undo it.")) return false;
    setPickBusy(one ? pkey(one) : DELETING);
    setPickMsg(null);
    try {
      const r = await apiFetch(`/api/premium-paper/live/desk/${desk}/delete-picks`, { method: "POST",
        body: JSON.stringify({ keys: ps.map(pkey), confirm: "DELETE" }) });
      if (r?.status) setS(r.status);
      const gone: string[] = r?.deleted ?? [];
      const refused: { key: string; why: string }[] = r?.refused ?? [];
      if (gone.length) {
        setPickMsg(`Deleted ${gone.length === 1 ? gone[0].split("|")[0] : `${gone.length} ${noun(tg, 2)}`} from ${desk_}, with `
          + `${plural(r.trades ?? 0, "closed real trade")}${r.trades ? ` (${usd(r.net_usd, true)} net)` : ""}.`
          + (refused.length ? ` Not deleted: ${refused.slice(0, 3).map((x) => x.why.replace("|", " ")).join("; ")}${refused.length > 3 ? ` and ${refused.length - 3} more` : ""}.` : ""));
        // the page's boxes, curve and labels read the desks again now
        window.dispatchEvent(new Event("delta-picks-changed"));
        return true;
      }
      setPickMsg(`Not deleted: ${String(r?.why ?? "refused").split("|").join(" ")}.`);
    } catch (e) {
      // the server may have finished though its answer was lost on the way: the desk is read again, and shows which
      setPickMsg(`No confirmation: ${e instanceof Error ? e.message : "the request failed"} The desk is being read again: a `
        + `${noun(tg)} still listed was not deleted.`);
      window.dispatchEvent(new Event("delta-picks-changed"));
    } finally {
      setPickBusy(null);
      setNow(Date.now() / 1000);
    }
    return false;
  };
  const onCancel = () => { setAsk(null); setPendingRisk(null); setPendingPick(null); if (!saved) setPin(""); };
  const onForgetPin = () => { forget(); setMsg("The PIN saved on this device is forgotten."); };
  // one open real trade closed now (2 Dec 2026, the owner's ask): its stop and target on Delta cancelled, its own
  // contracts closed at the market; the desk and every strategy's switch stay as they are. It asks once, and sends the
  // words the server needs (and the PIN, when the server requires one).
  const onCloseTrade = async (t: LiveTrade) => {
    if (!s || busy || pickBusy || closeBusy) return;
    const n = t.contracts ?? 0;
    const p = s.picks.find((x) => x.acct === t.acct && x.mkt === t.mkt);
    const on = p?.cfg ? p.cfg.on !== false : true;
    const desk_ = s.mode === "live" ? "ON" : s.mode === "shadow" ? "in its shadow test" : "OFF";
    if (!window.confirm(`Close ${t.acct}'s ${t.side > 0 ? "long" : "short"} ${t.product} trade now, with real money? `
      + `Its stop and target on Delta Exchange are cancelled and its ${n} contract${n === 1 ? " is" : "s are"} closed at the `
      + `market price (open P&L now ${usd(t.unrealised_usd, true)}). Only this trade: the desk stays ${desk_} and ${t.acct} `
      + `stays ${on ? "ON, so its next signal still trades" : "OFF"}.`)) return;
    let usePin = "";
    if (s.pin_required !== false) {          // a server that requires the PIN (none since the owner's choice of 15 Nov)
      usePin = saved && pin ? pin : (window.prompt(`Your PIN, to close ${t.acct}`) ?? "").trim();
      if (!usePin) return;
    }
    setCloseBusy(t.id);
    setCloseMsg(null);
    try {
      const r = await apiFetch(`/api/premium-paper/live/desk/${desk}/close`, { method: "POST",
        body: JSON.stringify({ id: t.id, confirm: "REAL MONEY", pin: usePin }) });
      if (r?.status) setS(r.status);
      if (r?.ok) {
        setCloseMsg(r.closed
          ? `${t.acct} ${t.product} closed at ${px(r.exit_price)}: ${usd(r.pnl_usd, true)} after Delta's fees.`
          : `${t.acct} ${t.product} is closing: ${r.note ?? "Delta did not confirm it yet; the desk tries again every pass."}`);
      } else {
        const why = r?.why ?? "Refused.";
        setCloseMsg(`${t.acct}: ${why}`);
        if (/wrong PIN|locked/i.test(why)) forget();
      }
    } catch (e) {
      setCloseMsg(`${t.acct}: ${e instanceof Error ? e.message : "The request failed."}`);
    } finally {
      setCloseBusy(null);
      setNow(Date.now() / 1000);
    }
  };
  // an open trade Delta no longer holds (closed there outside this app) booked closed here with NO order (3 Dec 2026, the
  // owner's ask): its stop and target on Delta are cancelled and its result booked at the order that closed it. It asks
  // once, and sends the words the server needs (and the PIN, when the server requires one).
  const onBookClosed = async (t: LiveTrade, x: BookTrade, r: BooksRow) => {
    if (!s || busy || pickBusy || closeBusy || bookBusy) return;
    if (!window.confirm(bookConfirmText(x, r, s.title ?? desk))) return;
    let usePin = "";
    if (s.pin_required !== false) {          // a server that requires the PIN (none since the owner's choice of 15 Nov)
      usePin = saved && pin ? pin : (window.prompt(`Your PIN, to book ${t.acct} closed`) ?? "").trim();
      if (!usePin) return;
    }
    setBookBusy(t.id);
    setCloseMsg(null);
    try {
      const res = await apiFetch(`/api/premium-paper/live/desk/${desk}/book-closed`, { method: "POST",
        body: JSON.stringify({ id: t.id, confirm: "REAL MONEY", pin: usePin }) });
      if (res?.status) setS(res.status);
      if (res?.ok) setCloseMsg(bookedText(res));
      else {
        const why = res?.why ?? "Refused.";
        setCloseMsg(`${t.acct}: ${why}`);
        if (/wrong PIN|locked/i.test(why)) forget();
      }
    } catch (e) {
      setCloseMsg(`${t.acct}: ${e instanceof Error ? e.message : "The request failed."}`);
    } finally {
      setBookBusy(null);
      setNow(Date.now() / 1000);
    }
  };
  // a view (29 Nov, evening): only its strategies and their trades are shown; every request above still uses the whole
  // desk's status (s). A desk shown fresh (9 Dec 2026): only its own data, from its start.
  const shown = useMemo(() => (s && fresh ? freshStatus(s) : s), [s, fresh]);
  const scoped = useMemo(() => (shown && scope ? scopeStatus(shown, scope) : null), [shown, scope]);

  if (err && !s) {
    return (
      <div style={{ fontSize: 13, color: "var(--loss)", padding: "6px 2px" }}>
        {`The Delta desk could not be read: ${err}.`}
        {err === "Not Found" ? " The backend that runs it has not been deployed to the server yet." : ""}
      </div>
    );
  }
  if (!s) return <div style={{ fontSize: 13, color: "var(--text-muted)" }}>Loading the Delta desk…</div>;
  if (!s.configured_db) return <div style={{ fontSize: 13, color: "var(--loss)" }}>The paper desk&apos;s database is not configured on this server.</div>;
  return <LiveDeltaView s={scoped ? scoped.s : shown ?? s} now={now} pin={pin} setPin={setPin} remember={remember} setRemember={setRemember} saved={saved} ask={ask}
    pendingRisk={pendingRisk} busy={busy} msg={msg} onToggle={onToggle} onShadow={onShadow} onFlatten={onFlatten} onRisk={onRisk}
    onSubmitPin={onSubmitPin} onCancel={onCancel} onForgetPin={onForgetPin} intro={intro}
    onPick={onPick} pickBusy={pickBusy} pendingPick={pendingPick} pickMsg={pickMsg}
    notes={notes} onNote={onNote} noteBusy={noteBusy} noteMax={noteMax}
    scope={scoped ? { ...scoped.info, onMain } : null} cols={cols}
    onCloseTrade={cols === "delta" ? onCloseTrade : undefined} closeBusy={closeBusy} closeMsg={closeMsg}
    onBookClosed={cols === "delta" ? onBookClosed : undefined} bookBusy={bookBusy} alsoOn={alsoOn} addTo={addTo}
    onDelete={cols === "delta" ? onDelete : undefined} />;
}
