"use client";

// The paper desk by market: Indian Market (Options & F&O, Equity intraday, Equity daily), Crypto, Gold, and Forex & US.
// premium-paper-service/segments.py writes, after every desk cycle, each feed's source, last real bar and state, each
// book's state with the reason, and each segment's totals, latest trades and open positions; this view only reads them
// from /api/premium-paper/summary. Paper only: live prices feed simulated trades and nothing here can place an order.
import { createContext, useCallback, useContext, useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import dynamic from "next/dynamic";
import GlassPanel from "../../components/GlassPanel";
import { asShown } from "./asOption";
import DayByDay, { type DbdTarget } from "./DayByDay";
import { DayCells, DayLegend } from "./dailyStrip";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "./EquitySpark";
import GroupDays, { type GroupMember } from "./GroupDays";
import type { RiskBoard } from "./rankEngine";
import { KITS, UNTESTED, type BoardTab } from "./btKits";
import { ScrollBox } from "../../components/TopScrollbar";
import { apiFetch } from "../../lib/api";
import { ago, day, inr, istTime, pct, price, rupees, tone } from "./format";
import { SOURCE_LABEL, type Account, type Summary } from "./PaperDesk";
import { FACTOR_NOTE, FactorThs, PaperFactorTds, usePremiumFactors } from "./factors";
import { RiskRankNote, RiskRankTd, RiskRankTh, sortByRisk, useRiskBoard, type RiskSpec } from "./RiskRank";
import { DAYS_NOTE, NST_START, startOf, TGN_START, type StartStatus } from "./tradingDays";
import { AVG_RET_TITLE, AVG_RS_TITLE, TRADED_TITLE, TradedDays, TradedDayTds, timesShown } from "./tradedDays";
import { DX_STARTS } from "./deltaOptionsStarts";
import { HV_START } from "./histTop10Start";
import { BX5_START } from "./bx02Top5Start";
import { TH4_START } from "./th04LowStart";
import { T20_START } from "./th04Top20Start";
import { CCI2_START, CCI_START } from "./cciGoldStart";
import { G56B_START, G56C_START, G56_START } from "./gold56Start";
import { GOLD20_START } from "./goldTop20Start";
import { TTT_START } from "./tripleTStart";
import { BYT_START } from "./btcYoutubeStart";
import { YV_START } from "./btcYoutube200Start";
import { BTG, BTG_NORMAL, BTG_START, BTG_TEN } from "./btcTopGradesStart";
import { BTF, BTF20, BTF_START, btfPlace } from "./btcFutures20Start";
import { FUT_SETS, futSet, wentBy } from "./btcFuturesSets";
import { PAPER_SETS, paperSet } from "./paperSets";
import { HG, HG_START } from "./highGradeStart";
import { SIT, SIT_START } from "./stocksTopStart";
import { CUP, CUP_START } from "./cupidStart";
import { STRONG, STRONG_START } from "./strongest20Start";
import { MOM5, MOM5_START } from "./momentum5Start";
import { GT10_START, GT_START } from "./goldTunedStart";
import { GF10_START } from "./goldFuturesStart";
import { HGG, HGG_ROUNDS, HGG_START } from "./highGradeGoldData";
import { GOLD_WINNERS, GOLD_WINNERS_SHARED, GOLD_WINNER_IDS, onStudyBoard } from "./goldWinnersIds";
import { PR12T_START } from "./pr12TrendStart";
import { J8V_START } from "./j08VersionsStart";
import { ND186_START } from "./nd186Start";
import { DW_START } from "./dailyWinStart";
import { BOV10_START, BOV_START } from "./btcOptBest6Start";
import { BOW_START } from "./btcOptMoreStart";
import { TPO, TPO_START } from "./topPerformersStart";
import { TBO, TBO_START } from "./top50Start";
import { BO117, BO117_START } from "./round117Start";
import { BO123, BO123_START } from "./round123Start";
import { GR246, GR246_NAME, GR246_START } from "./goldOptionR246Start";
import { GR266, GR266_NAME, GR266_START } from "./goldOptionR266Start";
import { GR70, GR70_NAME, GR70_START } from "./goldOptionR70Start";
import { GOB, GOB20, GOB20_IDS, GOB20_NAME, GOB_START } from "./goldOptionTop50Start";
import { NV_START } from "./niftyVideosStart";
import { Y592_START } from "./videos592Start";
import { TRL_START } from "./tradeRoomSellStart";
import { NSC_START } from "./niftyScalps10Start";
import { TGS, TGS_START } from "./topGradedScalpsStart";
import { NS_ROUNDS, nsRound, type NsRound } from "./nsRounds";
import { NS100, NS100_START } from "./niftyScalps100Start";
import { R25, R25_START } from "./topGrade2500Start";
import { R27, R27_START } from "./topGrade2750Start";
import { R28, R28_START } from "./topGrade2850Start";
import { R30, R30_START } from "./topGrade3000Start";
import { R40, R40_START } from "./topGrade4000Start";
import { R41, R41_START } from "./topGrade4161Start";
import { NS50, NS50B_START, NS50_START } from "./niftyScalps50Start";
import { R1000, R1900, ROUNDS_START, roundOf } from "./niftyRoundsStart";
import { NNV5_START, NNV_START } from "./niftyNewVideosStart";
import { packedDays } from "./boardPack";
import { useDrawnRows } from "../../components/leaderboard/lbRows";
import { DeltaLiveTag, useDeltaPicks, type DeltaPicks } from "./deltaLiveMark";
import { DeltaSubDeskTags, useSubDeskTags, type SubDeskTags } from "../../components/DeltaSubDeskTag";
import { DeltaAddPick, liveDesks, usePagePicks, type PageDeskKey, type PagePicks } from "../../components/DeltaAddPick";

type Feed = {
  source?: string; instrument?: string; last_t?: number | null; last_price?: number | null; last_session?: string;
  state: string; reason: string; checked_at?: string; fetch_error?: string | null;
};
export type BookRow = {
  mkt: string; market: string; segment: string; feed: string; state: string; reason: string; trades: number; closed: number;
  wins: number; pnl: number; open: number; unrealised: number; skipped: number; open_since: number | null;
};
export type SegTrade = {
  acct: string; mkt: string; market: string; sym: string; side: number; setup: string; entry_t: number; exit_t: number | null;
  entry: number | null; exit: number | null; last: number | null; stop: number | null; target: number | null; qty: number;
  pnl: number; reason: string; sealed?: boolean;
};
type SegTotals = {
  books: number; trades: number; closed: number; wins: number; pnl: number; open: number; unrealised: number;
  states: Record<string, number>; recent: SegTrade[]; positions: SegTrade[];
};
type Recorder = { connected: boolean; since?: number | null; last_msg_t?: number | null; written_to?: number | null; error?: string | null; at?: number };
export type SegStatus = Summary["status"] & {
  feeds?: Record<string, Feed>; recorder?: Recorder; books?: Record<string, BookRow[]>; segments?: Record<string, SegTotals>;
  segments_at?: string; sh_start?: string;
};
type AcctTrade = {
  id: string; sym: string; mkt: string; side: number; setup: string; entry_t: number; exit_t: number | null; entry: number;
  exit: number | null; reason: string; open: boolean; last: number | null; qty?: number; pnl?: number; skip?: string | null; sealed: boolean;
};

export type MarketTab = "indian" | "crypto" | "gold" | "global";
export type SegId = "in_options" | "in_equity" | "in_equity_daily" | "crypto" | "gold" | "global";
/** Where each segment sits on the page (Indian Market has three sub-tabs), for the links from the 20-channel tab. */
export const SEG_PLACE: Record<SegId, { tab: MarketTab; label: string }> = {
  in_options: { tab: "indian", label: "Indian Market › Options & F&O" },
  in_equity: { tab: "indian", label: "Indian Market › Equity intraday" },
  in_equity_daily: { tab: "indian", label: "Indian Market › Equity daily" },
  crypto: { tab: "crypto", label: "Crypto" },
  gold: { tab: "gold", label: "Gold" },
  global: { tab: "global", label: "Forex & US" },
};
/** Opens a market tab on one sub-tab with one study's strategies shown, and optionally one book's trades
 *  (`acct|mkt`). `at` makes every click a fresh open. */
export type SegFocus = { seg: SegId; study: string; book?: string; at: number };
/** A study's own sub-tab inside some of a market's sub-tabs (6 Dec 2026, the owner's ask: All Indian paper accounts'
 *  Options & F&O, Equity intraday and Equity daily carry "Version 2 · the 100-channel Indian list"). Beside "All
 *  strategies" (the board as before, the study's strategies included) it shows the same board locked to that study, as
 *  the study's own tab does; `note` shows under the row while it is on, `below` under the board. Tabs with a `group` sit in
 *  a second row, behind a tab with the group's name (27 Dec 2026, the owner's ask: Equity daily > Stocks level day trading >
 *  Cupid stocks day trading). `backtest`: a second button at the top of the tab, "Backtested Results", which shows `view` in
 *  place of the paper trades. */
export type StudyTab = { study: string; label: string; segs: SegId[]; group?: string; note?: ReactNode; below?: ReactNode; backtest?: { count: string; view: ReactNode } };
/** The Premium Strategies page's own boards (9 Dec 2026, the owner's ask): Daily performance, Win days, Loss days and
 *  Win/Loss % also right after Trades (they stay at the end too), and the Status cell also gives the strategy's trading
 *  days and win rate. premium-strategies/page.tsx turns it on for every board it shows, its study tabs' included; the
 *  same board in another module (a Version 2 tab there) is as before. */
export const PremiumBoardLayout = createContext(false);
/** "+ Add to Option Live" under every Options & F&O strategy (1 Jan 2027, the owner's ask: the Crypto and Gold boards'
 *  control, for the real-money desk on Angel One): premium-strategies/page.tsx turns it on for its Indian Market boards,
 *  its study tabs' included; the same boards in another module are as before. */
export const OptionLiveAdd = createContext(false);
/** The study chips' order: the 20-channel study (its own tab) first; a study not listed here follows, by name. */
export const STUDY_ORDER = ["high_grade", SIT, CUP, STRONG, MOM5, ...FUT_SETS.map((s) => s.source), BTF, BO123, BO117, TBO, TPO, GR266, GR246, GR70, GOB, "high_grade_gold", "btc_top_grades", "btc_youtube_200", "btc_youtube", "triple_t", "gold_month_top20_10x", "btc_option_web", "nifty_steady", "nifty_top_grade", "nifty_top10", R1000, R1900, NS50, "nifty_scalps10", "nifty_videos", "yt200_videos", "btc_option_versions", "dw_scalps", "nd186_versions", "j08_versions", "pr12_trend", "gold_winners_10x", "gold_futures_10x", "gold_tuned_10x", "gold_tuned_versions", "gold56_versions", "sf0451_versions", "th04_top20", "th04_low", "bx02_top5", "hist_top10", "youtube_gold_scalp", "youtube_delta_options", "youtube_gold_100", "youtube_gold_50", "youtube_gold_v2", "youtube_gold", "youtube_index_v2", "youtube_v2", "youtube_traderoom", "youtube_shortlist", "youtube_channels20", "youtube_channels11", "youtube_top20", "booming_bulls", "crypto_playlist", "sniper_headshot",
  "vwap", "liquidity_sweep"];
STUDY_ORDER.splice(STUDY_ORDER.indexOf("btc_youtube_200"), 0, "trade_room_hourly_sell");      // TRL-10 before the Bitcoin strategies from YouTube
STUDY_ORDER.splice(STUDY_ORDER.indexOf("btc_youtube_200"), 0, ...PAPER_SETS.filter((s) => s.market === "crypto").map((s) => s.source));      // paperSets.ts
STUDY_ORDER.splice(STUDY_ORDER.indexOf("yt200_videos"), 0, "yt592_videos");      // the 592 NIFTY videos before the 200
STUDY_ORDER.splice(STUDY_ORDER.indexOf("yt200_videos"), 0, ...PAPER_SETS.filter((s) => s.market === "indian").map((s) => s.source));
STUDY_ORDER.splice(STUDY_ORDER.indexOf(NS50), 0, R41);      // the Top Grade 20 Strategies of 4,161 Rounds just before the NIFTY Scalps of round 50, as their tabs
STUDY_ORDER.splice(STUDY_ORDER.indexOf(NS50), 0, R40);      // the Top Grade 20 Strategies of 4,000 Rounds just before the NIFTY Scalps of round 50, as their tabs
STUDY_ORDER.splice(STUDY_ORDER.indexOf(NS50), 0, R30);      // the Top Grade 20 Strategies of 3,000 Rounds just before the NIFTY Scalps of round 50, as their tabs
STUDY_ORDER.splice(STUDY_ORDER.indexOf(NS50), 0, R28);      // the Top Grade 20 Strategies of 2,850 Rounds just before the NIFTY Scalps of round 50, as their tabs
STUDY_ORDER.splice(STUDY_ORDER.indexOf(NS50), 0, R27);      // the Top Grade 20 Strategies of 2,750 Rounds just before the NIFTY Scalps of round 50, as their tabs
STUDY_ORDER.splice(STUDY_ORDER.indexOf(NS50), 0, R25);      // the Top Grade 20 Strategies of 2,500 Rounds just before the NIFTY Scalps of round 50, as their tabs
STUDY_ORDER.splice(STUDY_ORDER.indexOf(NS50), 0, NS100);      // the NIFTY Scalps of round 100 just before those of round 50, as their tabs
STUDY_ORDER.splice(STUDY_ORDER.indexOf(NS100), 0, ...NS_ROUNDS.map((r) => r.source));      // and those of the later rounds before them, newest first
STUDY_ORDER.splice(STUDY_ORDER.indexOf(NS50), 0, TGS);      // the Top Graded Strategies just before the NIFTY Scalps of round 50, as their tabs
// The gold studies carry their own tabs' names (1 Dec 2026), so the All gold paper accounts board reads like those tabs. A
// study this page has no name for yet reads in words ("youtube_v2" -> "YouTube v2"), never as a raw key.
export const studyLabel = (s: string) => (s === "youtube_gold_scalp" ? "Gold scalping list · Version 2" : s === "youtube_delta_options" ? "Options on Delta (YouTube)" : s === "youtube_gold_100" ? "YouTube 100 Strategies" : s === "youtube_gold_50" ? "YouTube 50 Strategies" : s === "youtube_v2" ? "Version 2 · 100-channel Indian list" : s === "youtube_gold_v2" ? "Version 2 · 100-channel gold list" : s === "youtube_index_v2" ? "Version 2 · 100-channel index option-buying list" : s === "youtube_gold" ? "Gold strategies v2 · 20 channels (21-40)" : s === "youtube_traderoom" ? "The Trade Room (new)" : s === "youtube_shortlist" ? "Channel shortlist (new)" : s === "youtube_channels20" ? "20 channels" : SOURCE_LABEL[s] ?? s.replace(/^youtube_/, "YouTube ").replace(/_/g, " "));

/** The BTC Top Grades module's own boards (../btc-top-grades/page.tsx) and the Top 20 BTC Futures ones: bitcoin is all they trade, with their own costs. */
const BTG_NOTE = "Bitcoin from Delta Exchange India: the BTCUSD perpetual's 1-minute candles. Costs as on Delta: 0.05% a market order and 0.02% a limit order, plus 18% GST; slippage 0.01%, at a stop 0.035%; funding every 8 hours.";
/** The Stocks Intraday Top 10's own board: the same NSE candles, without the leverage the other intraday share accounts use. */
const SIT_NOTE = "The 200 NSE shares with the highest turnover, as far as the app has live candles for them, on 5-minute candles, with Angel One's intraday charges and slippage. Every position closes by 15:10. No leverage: everything an account holds together is never worth more than its money.";
/** The five Cupid strategies' own board: one share, paid in full; Cupid 5 trades inside the day. */
const CUP_NOTE = "One share: Cupid Ltd on NSE, on the exchange's official daily prices and the app's live 5-minute candles. Costs are 0.35% for a buy and a sale when a position is held for days, and 0.15% inside the day. Every position is paid in full: no leverage.";
/** The index markets still priced as index futures: the desk says which ones it shows as options (asOption.ts). */
const indexNote = (on: string[]) => (on.includes("BANKNIFTY") ? "" : on.includes("NIFTY")
  ? " Rows marked Bank Nifty are priced as one index-futures lot of 30 until its option prices are recorded."
  : " Rows marked Nifty or Bank Nifty are priced as one index-futures lot.");
const SEG: Record<SegId, { label: string; feeds: string[]; note: string }> = {
  in_options: {
    label: "Options & F&O",
    feeds: ["NIFTY", "BANKNIFTY", "NIFTY_D"],
    note: "Nifty and Bank Nifty strategies. The Nifty ones trade real Nifty option contracts on the recorded option chain: every buy at the ask, every sale at the bid, with Angel One's charges. A strategy whose rule reads the index itself buys the call on its buy signal and the put on its sell signal, at the strike nearest the index, and sells it when the rule says out.",
  },
  in_equity: {
    label: "Equity intraday",
    feeds: ["NSE"],
    note: "NSE stocks on 5- and 15-minute bars with NSE intraday charges and slippage. Every position closes by the end of the session. 5× intraday leverage since 16 Nov 2026, as an Indian broker gives on intraday (MIS) equity: an account's money is unchanged, a position may be worth up to 125% of it (5 × its 25% slot) and blocks 20% of its value as margin, and the margin of everything open never passes the money. Each trade is still sized by its strategy's 0.25%-of-equity risk rule; leverage only lifts the cap that used to hold 77% of these trades back. The records were re-stated at 5× from each account's first trade; P&L is the per-share result on the shares held.",
  },
  in_equity_daily: {
    label: "Equity daily",
    feeds: ["NSED"],
    note: "NSE stocks on daily bars from NSE's bhavcopy, held for days, with delivery charges. Delivery is paid in full: no intraday leverage here.",
  },
  crypto: {
    label: "Crypto",
    feeds: ["BTCUSD", "ETHUSD", "BTC_OPT"],
    note: "Bitcoin from Delta Exchange India: the BTCUSD perpetual's 1-minute candles, read every 2 minutes, with Delta's taker fee (0.05% plus 18% GST a side), half a $1 spread and 2 bp of slippage. The order-flow strategies (CP-14, CP-15) also need Delta's live trade feed, recorded minute by minute. Ether (Delta ETHUSD, 0.01 contracts) is NJ-33's comparison market and DR-04's own market.",
  },
  gold: {
    label: "Gold",
    feeds: ["XAUUSD", "XAGUSD", "XAUT_OPT"],
    note: "Gold from Delta Exchange India: the XAUTUSD perpetual (Tether Gold, one token per troy ounce), read every 2 minutes, with Delta's fee (0.01% plus 18% GST a side), a $0.02 half spread and $0.10 of slippage. XAUTUSD trades every day, but these strategies follow the gold market's week, as they were tested: nothing trades from Friday 17:00 to Sunday 17:00 New York. Silver (Yahoo) is only CP-24's comparison market.",
  },
  global: {
    label: "Forex & US",
    feeds: ["EURUSD", "GBPUSD", "NAS100", "AAPL", "SPX500_D", "NAS100_D"],
    note: "EUR/USD, GBP/USD, the Nasdaq 100 and Apple on 1-minute bars from Yahoo Finance (read every 9 minutes), and the S&P 500 and Nasdaq 100 on daily bars.",
  },
};
// The last two years' backtest of the same Options & F&O strategies, behind its own button (27 Dec 2026, the owner's ask; BacktestBoard.tsx)
const BacktestBoard = dynamic(() => import("./BacktestBoard"), { ssr: false, loading: () => <p className="ps-foot">Loading the backtested results…</p> });
const MARKET_SEGS: Record<MarketTab, SegId[]> = { indian: ["in_options", "in_equity", "in_equity_daily"], crypto: ["crypto"], gold: ["gold"], global: ["global"] };
/** Leverage columns (the owner's asks, 25 Nov 2026), each right after the column it multiplies: Total return, Avg daily
 *  return and Avg daily profit, times 5 on Indian equity intraday and times 10 on crypto, gold and Forex & US. Options &
 *  F&O and Equity daily have none. Each multiplies the figure as the table prints it, so it is always the figure beside
 *  it times the multiple. */
export type Lev = { x: number; total: string; dayPct: string; dayRs: string; note: string };
const TEN: Lev = {
  x: 10, total: "Leverage 10x return", dayPct: "Avg daily return on leverage 10x", dayRs: "Avg daily profit on leverage 10x",
  note: "The 10x columns are the Total return, Avg daily return and Avg daily profit shown, times 10: as if every position, and its costs, were ten times as large. They are a straight multiple, not a replay, and a loss grows ten times too.",
};
export const LEV: Partial<Record<SegId, Lev>> = {
  in_equity: {
    x: 5, total: "Intraday 5x return", dayPct: "Avg daily return on leverage 5x", dayRs: "Avg daily profit on leverage 5x",
    note: "The 5x columns are the Total return, Avg daily return and Avg daily profit shown, times 5: as if every position, and its costs, were five times as large. They are a straight multiple, not a replay: these accounts already trade with 5× intraday buying power, and the margin would not always allow five times their positions.",
  },
  crypto: TEN, gold: TEN, global: TEN,
};
/** The accounts that already trade at 10x (24 Dec 2026; their names end in -10X): in the 10x columns they show their own figures, not ten times them. */
const at10x = (id: string | undefined) => !!id?.endsWith("-10X");
const FEED_NAME: Record<string, string> = {
  NIFTY: "Nifty 50", BANKNIFTY: "Nifty Bank", NIFTY_D: "Nifty 50 daily", NSE: "NSE stocks", NSED: "NSE stocks daily", BTCUSD: "Bitcoin", ETHUSD: "Ether",
  XAUUSD: "Gold", XAGUSD: "Silver", EURUSD: "EUR/USD", GBPUSD: "GBP/USD", NAS100: "Nasdaq 100", AAPL: "Apple",
  SPX500_D: "S&P 500 daily", NAS100_D: "Nasdaq 100 daily",
  BTC_OPT: "Bitcoin options (Delta)", XAUT_OPT: "Gold options (Delta XAUT)",
};
const STATE: Record<string, { label: string; cls: string; rank: number }> = {
  "in trade": { label: "In a trade", cls: "trade", rank: 0 },
  live: { label: "Live", cls: "live", rank: 1 },
  running: { label: "Running", cls: "live", rank: 1 },
  armed: { label: "Armed", cls: "idle", rank: 2 },
  waiting: { label: "Waiting", cls: "idle", rank: 2 },
  closed: { label: "Market closed", cls: "idle", rank: 3 },
  stale: { label: "Stale data", cls: "bad", rank: 4 },
  "no data": { label: "No data", cls: "bad", rank: 5 },
  error: { label: "Error", cls: "bad", rank: 6 },
};
const REASON: Record<string, string> = { stop: "Stop", stop_gap: "Stop (gap)", be_stop: "Breakeven stop", target: "Target", time: "Session end",
  exit_signal: "Exit signal", vwap_trail: "VWAP trail", open: "Open",
  // the Delta-options books (dx_engine): a position's last leg's reason
  "time exit": "Time exit", expiry: "Expiry", "trailing stop": "Trailing stop", "3x roll": "Roll",
  "moving-average order changed": "MA order changed", "sold calls expired": "Short calls expired" };
const STALE_DESK_MIN = 15;
export const ACTIVE = ["live", "running", "in trade"];

export function Pill({ state }: { state: string }) {
  const s = STATE[state] ?? { label: state, cls: "idle" };
  return <span className={`sg-pill ${s.cls}`}>{s.label}</span>;
}

function age(t: number | null | undefined, now: number): string {
  if (!t) return "";
  const m = Math.max(0, Math.round((now / 1000 - t) / 60));
  if (m < 1) return "under a minute ago";
  if (m < 90) return `${m} min ago`;
  const h = Math.round(m / 60);
  return h < 48 ? `${h} h ago` : `${Math.round(h / 24)} days ago`;
}

function FeedCard({ id, f, now }: { id: string; f: Feed | undefined; now: number }) {
  if (!f) {
    return (
      <div className="sg-feed">
        <div className="sg-feed-top"><span className="sg-feed-name">{FEED_NAME[id] ?? id}</span><Pill state="no data" /></div>
        <p className="sg-feed-why">The desk has not reported this feed yet; it does after the feed&apos;s next cycle.</p>
      </div>
    );
  }
  const daily = !!f.last_session || id.endsWith("_D") || id === "NSED";
  return (
    <div className="sg-feed">
      <div className="sg-feed-top"><span className="sg-feed-name">{FEED_NAME[id] ?? id}</span><Pill state={f.state} /></div>
      <div className="sg-feed-src">{f.source}{f.instrument ? ` · ${f.instrument}` : ""}</div>
      <div className="sg-feed-nums">
        {f.last_price != null && <span><b>{price(f.last_price)}</b></span>}
        {daily ? (
          <span>{f.last_session ? `last daily bar ${day(f.last_session)}` : "no daily bar yet"}</span>
        ) : (
          <span>{f.last_t ? <>last bar {istTime(f.last_t)} IST · <b>{age(f.last_t, now)}</b></> : "no bar received"}</span>
        )}
      </div>
      {!(f.state === "live" && f.reason.startsWith("Last bar")) && <p className="sg-feed-why">{f.reason}</p>}
      {f.checked_at && <div className="sg-feed-chk">checked {ago(f.checked_at, now)}</div>}
    </div>
  );
}

function RecorderCard({ r, now }: { r: Recorder | undefined; now: number }) {
  const up = !!r?.connected && !!r.at && now / 1000 - r.at < 480;      // the state comes with the desk's figures, which are up to some minutes old
  return (
    <div className="sg-feed">
      <div className="sg-feed-top"><span className="sg-feed-name">Delta trade feed</span><span className={`sg-pill ${up ? "live" : "bad"}`}>{up ? "Connected" : "Not connected"}</span></div>
      <div className="sg-feed-src">wss://socket.india.delta.exchange · all_trades BTCUSD (who was the taker in each trade)</div>
      <div className="sg-feed-nums">
        <span>{r?.since ? `recording whole minutes since ${istTime(r.since)} IST` : "not recording"}</span>
        {r?.last_msg_t ? <span>last message {age(r.last_msg_t, now)}</span> : null}
      </div>
      <p className="sg-feed-why">
        {up ? "CP-14 and CP-15 read each minute's taker buying and selling from here. Minutes it did not see whole are left unknown, never guessed."
          : `CP-14 and CP-15 cannot trade minutes this feed did not record.${r?.error ? ` Last error: ${r.error}` : ""}`}
      </p>
    </div>
  );
}

function BookTrades({ acct, mkt, positions }: { acct: string; mkt: string; positions: SegTrade[] }) {
  const [rows, setRows] = useState<AcctTrade[] | null>(null);
  const [err, setErr] = useState<string | null>(null);
  useEffect(() => {
    let live = true;
    apiFetch(`/api/premium-paper/accounts/${encodeURIComponent(acct)}/trades?limit=500`)
      .then((t) => { if (live) { setRows(asShown(t.trades as AcctTrade[]).filter((x) => x.mkt === mkt)); setErr(null); } })
      .catch((e) => { if (live) setErr(e instanceof Error ? e.message : "Could not read the trades."); });
    return () => { live = false; };
  }, [acct, mkt]);
  const open = positions.filter((p) => p.acct === acct && p.mkt === mkt);
  if (err) return <p className="ps-foot ps-neg">{err}</p>;
  if (!rows) return <p className="ps-foot">Loading this book&apos;s trades…</p>;
  return (
    <div className="sg-book-detail">
      {open.length > 0 && <TradeTable rows={open} open />}
      {rows.length === 0 ? <p className="ps-foot">No trades on this market yet.</p> : (
        <div className="ps-scroll ps-tall">
          <table className="ps-table">
            <thead><tr><th>Entered (IST)</th><th>Instrument</th><th>Side</th><th>Qty</th><th>Entry</th><th>Exit</th><th>Left (IST)</th><th>Net P&amp;L</th><th>Why</th></tr></thead>
            <tbody>
              {rows.map((t) => (
                <tr key={t.id} className={t.skip ? "pd-skip" : ""}>
                  <td>{istTime(t.entry_t)}</td><td className="ps-name">{t.sym}</td><td>{t.side > 0 ? "Long" : "Short"}</td>
                  <td>{t.skip ? "—" : t.qty}</td><td>{price(t.entry)}</td><td>{t.open ? price(t.last) : price(t.exit)}</td>
                  <td>{t.open ? "—" : istTime(t.exit_t)}</td>
                  <td className={t.skip ? "" : tone(t.pnl)}>{t.skip ? "—" : inr(t.pnl ?? 0)}</td>
                  <td>{t.skip ? `Skipped: ${t.skip}` : `${REASON[t.reason] ?? t.reason}${t.sealed || t.open ? "" : " (provisional)"}`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}

const BY_ID = new Intl.Collator("en", { numeric: true });

export function TradeTable({ rows, open, money = inr }: { rows: SegTrade[]; open?: boolean; money?: (n: number) => string }) {
  const draw = useDrawnRows(rows.length, open ? "open" : "closed");      // the first ones, the rest as you scroll (lbRows.ts)
  return (<>
    <div className="ps-scroll">
      <table className="ps-table" {...draw.table}>
        <thead>
          <tr>
            <th>Strategy</th><th>Instrument</th><th>Side</th><th>Qty</th><th>Entered (IST)</th><th>Entry</th>
            {open ? <><th>Stop</th><th>Target</th><th>Last</th></> : <><th>Exit</th><th>Left (IST)</th><th>Why</th></>}
            <th>{open ? "Open P&L" : "Net P&L"}</th>
          </tr>
        </thead>
        <tbody>
          {rows.slice(0, draw.n).map((t, i) => (
            <tr key={`${t.acct}-${t.mkt}-${t.sym}-${t.entry_t}-${t.side}-${i}`}>
              <td className="ps-name">{t.acct}</td><td>{t.sym === t.mkt ? t.market : t.sym}</td><td>{t.side > 0 ? "Long" : "Short"}</td><td>{t.qty}</td>
              <td>{istTime(t.entry_t)}</td><td>{price(t.entry)}</td>
              {open ? <><td>{price(t.stop)}</td><td>{price(t.target)}</td><td>{price(t.last)}</td></>
                : <><td>{price(t.exit)}</td><td>{istTime(t.exit_t)}</td><td>{`${REASON[t.reason] ?? t.reason}${t.sealed ? "" : " (provisional)"}`}</td></>}
              <td className={tone(t.pnl)}>{money(t.pnl ?? 0)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
    {draw.more && <p className="ps-foot" ref={draw.end}>The next trades follow as you scroll.</p>}
  </>);
}

/** One study's share of a segment, in the shape the desk writes for the whole segment. */
function totalsOf(rows: { b: BookRow }[], positions: SegTrade[], recent: SegTrade[]): SegTotals {
  const t: SegTotals = { books: rows.length, trades: 0, closed: 0, wins: 0, pnl: 0, open: 0, unrealised: 0, states: {}, recent, positions };
  rows.forEach(({ b }) => {
    t.trades += b.trades;
    t.closed += b.closed;
    t.wins += b.wins;
    t.pnl += b.pnl;
    t.open += b.open;
    t.unrealised += b.unrealised;
    t.states[b.state] = (t.states[b.state] ?? 0) + 1;
  });
  return t;
}

// "+ Add to Delta Live" under a strategy (10 Dec 2026, the owner's asks; DeltaAddPick.tsx): on the Premium Strategies
// page's Crypto and Gold boards, a checkbox a desk - a gold strategy on the Main Gold Desk, the Premium Gold Desk or
// both, a crypto one on the Main BTC Desk, the Premium Crypto Desk or both - changed at any time. Real money once ticked
// (the control asks first); a row of any other market shows nothing.
// 13 Dec 2026: the Delta-options books (bitcoin options on the Crypto board, gold options on the Gold board) go to the
// two desks of Delta Options Trading instead (the same control, their own desks).
const ADD_TO: Record<string, PageDeskKey[]> = {
  XAUUSD: ["gold", "premium_gold_desk"], XAUTUSD: ["gold", "premium_gold_desk"],
  BTCUSD: ["crypto", "premium_crypto_desk"], ETHUSD: ["crypto", "premium_crypto_desk"],
  BTC_OPT: ["opt_crypto"], XAUT_OPT: ["opt_gold"],
};
// 1 Jan 2027: every row of Options & F&O (OptionLiveAdd) has the desk on Angel One instead; what that desk cannot trade
// says why in place of the button.
const ADD_TO_OPTION_LIVE: PageDeskKey[] = ["option_live"];
/** studies whose accounts cannot be added to a real-money desk */
const NOT_ADDED = new Set<string | undefined>([TPO, TBO, BO117, BO123, GOB, GR70, GR246, GR266, BTF]);
/** the desks a row can be added to, or undefined: then it has no control */
const addToOf = (seg: SegId, mkt: string, source?: string): PageDeskKey[] | undefined =>
  (NOT_ADDED.has(source) || (source && futSet(source)) ? undefined : seg === "in_options" ? ADD_TO_OPTION_LIVE : ADD_TO[mkt]);

/** The strategies of one of the market's boards, in the order the board gives them before they are ranked. */
export function segRows(books: SegStatus["books"], seg: SegId, byId: Record<string, Account>) {
  const out: { acct: Account | undefined; id: string; b: BookRow }[] = [];
  Object.entries(books ?? {}).forEach(([id, bs]) => bs.forEach((b) => { if (b.segment === seg) out.push({ acct: byId[id], id, b }); }));
  return out.sort((x, y) => (STATE[x.b.state]?.rank ?? 9) - (STATE[y.b.state]?.rank ?? 9) || y.b.pnl - x.b.pnl
    || BY_ID.compare(x.id, y.id));
}

/** What the Rank needs of each of them (RiskRank.tsx). */
export const segSpecs = (rows: ReturnType<typeof segRows>, status: SegStatus): RiskSpec[] => rows.map(({ acct, id, b }) => ({
  key: `${id}|${b.mkt}`, acct, id, mkt: b.mkt,
  book: { pnl: b.pnl, unrealised: b.unrealised },
  markets: [{ start: acct ? startOf(acct.source, id, b.market, status as StartStatus) : null, market: b.market }],
  feeds: b.feed ? [b.feed] : [],
}));

// The board's head and one strategy's cells are also what the Delta Exchange Live Trading module shows under a strategy
// ("Premium Strategies View", 1 Jan 2027, the owner's ask; ../delta-live/PremiumBoardRow.tsx): one place for both, so the
// two pages always show the same columns and figures.
export function BoardHead({ lev, daysFirst }: { lev?: Lev; daysFirst: boolean }) {
  const factors = usePremiumFactors();
  // 13 Dec 2026 (the owner: Monthly performance and Equity curve on every strategies table): right after the row's first
  // Daily performance only - on the Premium Strategies page's boards the four day columns show twice (after Trades and
  // near the end), and one calendar and one curve a row is enough
  const dayHeads = (more: boolean) => (<>
    <th title="One box per day this strategy closed a trade on this market: the number is the day of the month, boxes read oldest to latest (left to right, then the next row) under each month, the latest day is outlined; the latest 12 show, +N more days shows the rest; green in profit, red in loss, grey flat">Daily performance</th>{more && <><th title={MONTH_HEAD_TITLE}>Monthly performance</th><th title={EQ_HEAD_TITLE}>Equity curve</th></>}<th title="Days in profit, of the days with a closed trade">Win days</th><th title="Days in loss, of the days with a closed trade">Loss days</th><th title="Days in profit as a share of the days with a closed trade; the bar shows profit, flat and loss days">Win/Loss %</th>
  </>);
  return (
    <thead><tr><RiskRankTh /><th>Strategy</th><th>Market</th><th>Status</th><th>Trades</th>{daysFirst && dayHeads(true)}<th>Win rate</th><th>P&amp;L</th><th title="The strategy's own paper account">Capital</th><th title="Net P&L after all costs, closed and open, as a share of the capital">Total return</th>{lev && <th title={`The Total return shown, times ${lev.x}: a straight multiple`}>{lev.total}</th>}<th title={TRADED_TITLE}>Trading days</th><th title={AVG_RET_TITLE}>Avg daily return</th>{lev && <th title={`The Avg daily return shown, times ${lev.x}: a straight multiple`}>{lev.dayPct}</th>}<th title={AVG_RS_TITLE}>Avg daily profit</th>{lev && <th title={`The Avg daily profit shown, times ${lev.x}: a straight multiple`}>{lev.dayRs}</th>}{factors && <FactorThs />}{dayHeads(!daysFirst)}<th>Open</th></tr></thead>
  );
}

export function BoardCells({ seg, acct, id, b, board, lev, daysFirst, isOpen = false, onToggle, onDetails, tickOn, tags }: {
  seg: SegId; acct: Account | undefined; id: string; b: BookRow; board: RiskBoard | null; lev?: Lev; daysFirst: boolean;
  isOpen?: boolean; onToggle?: () => void; onDetails: (t: DbdTarget) => void;
  /** the board its tick box belongs to (Together.tsx); absent, no tick box */
  tickOn?: string;
  /** under its name: where it trades with real money, and the control that adds it there */
  tags?: ReactNode }) {
  const key = `${id}|${b.mkt}`;
  // this book alone; capital is the account's
  const cap = acct?.capital || null, ret = cap ? (b.pnl / cap) * 100 : null;
  const lx = !lev || at10x(acct?.id) ? 1 : lev.x, factors = usePremiumFactors();
  const winPct = b.closed ? `${((100 * b.wins) / b.closed).toFixed(1)}%` : "—";
  // this market's trades of the strategy, by their session date (one read, shared by both places)
  const dayCells = (more: boolean) => (
    <DayCells id={id} stamp={acct?.updated_at ?? ""} mkt={b.mkt} capital={acct?.capital || 1000000}
      pick={tickOn ? { board: tickOn, name: acct?.name, market: b.market, net: b.pnl, trades: b.closed } : undefined}
      extra={more ? (ds, st, near) => <MonthEquityTds id={key} label={`${id} ${acct?.name ?? ""}`} days={ds} state={st} near={near}
        capital={acct?.capital || 1000000} money={inr} /> : undefined} />
  );
  return (<>
    <RiskRankTd board={board} id={key} />
    <td>
      {daysFirst ? (
        <span className="pd-name sg-still"><span className="pd-id">{id}</span> {acct?.name ?? ""}</span>
      ) : (
        <button className="pd-name" aria-expanded={isOpen} onClick={(e) => { e.stopPropagation(); onToggle?.(); }}>
          <span className="pd-id">{id}</span> {acct?.name ?? ""}
        </button>
      )}
      <div className="pd-sub">{[acct?.channel, acct ? studyLabel(acct.source) : null].filter((x, i, a) => x && a.indexOf(x) === i).join(" · ")}</div>
      {tags}
      <button className="ps-chip dbd-open" title="This market's day-by-day P&L, cumulative curve, win rates, drawdown and projection"
        onClick={(e) => {
          e.stopPropagation();
          onDetails({ id, name: acct?.name ?? "", capital: acct?.capital ?? 1000000, mkt: b.mkt, market: b.market, channel: acct?.channel,
            stamp: acct?.updated_at, risk: board?.rows[key] ? { row: board.rows[key], n: board.n } : undefined });
        }}>
        View all details
      </button>
    </td>
    <td className="pd-mkts">{b.market}</td>
    <td className="sg-status"><Pill state={b.state} /><div className="sg-why">{b.reason}</div>
      {daysFirst && (
        <div className="sg-facts">
          <span title={`${TRADED_TITLE} (the Trading days column)`}>Trading days <b><TradedDays id={id} mkt={b.mkt} closed={b.closed} /></b></span>
          <span title="Winning trades as a share of its closed trades on this market (the Win rate column)">Win rate <b>{winPct}</b></span>
        </div>
      )}
    </td>
    <td>{b.closed + b.open}{b.skipped ? <div className="pd-sub">{b.skipped} not sized</div> : null}</td>
    {daysFirst && dayCells(true)}
    <td>{winPct}</td>
    <td className={tone(b.pnl)}>{b.trades ? inr(b.pnl) : "—"}</td>
    <td>{cap ? rupees(cap) : "N/A"}</td>
    <td className={tone(ret)}>{ret == null ? "N/A" : pct(ret, 3)}</td>
    {lev && <td className={tone(ret)}>{ret == null ? "N/A" : pct(timesShown(ret, lx), 3)}</td>}
    <TradedDayTds id={id} mkt={b.mkt} closed={b.closed} net={b.pnl} capital={cap} lev={lev ? lx : undefined} />
    {factors && <PaperFactorTds id={id} mkt={b.mkt} closed={b.closed} net={b.pnl} capital={cap} ddPct={board?.rows[key]?.maxDd ?? undefined} />}
    {dayCells(!daysFirst)}
    <td>{b.open || "—"}</td>
  </>);
}

function SegmentView({ seg, summary, now, study, setStudy, initialOpen, locked, deltaPicks, subTags, pagePicks }: {
  seg: SegId; summary: Summary; now: number; study: string; setStudy: (s: string) => void; initialOpen?: string | null;
  locked?: boolean;    // a study's own tab: this study only, no study filter (the gold study tabs, 1 Dec 2026)
  deltaPicks?: DeltaPicks | null;   // the Delta desks' picks by `${id}|${mkt}` (Crypto and Gold on Premium Strategies)
  subTags?: SubDeskTags | null;     // the same boards: the Premium Crypto / Premium Gold Desk's, by `${id}|${mkt}`
  pagePicks?: PagePicks | null;     // the same boards: what the desks a row can be added to list (ADD_TO)
}) {
  const status = summary.status as SegStatus;
  const def = SEG[seg];
  const futs = futSet(study);
  const own = paperSet(study);
  const btg = !!locked && (study === BTG_NORMAL || study === BTG_TEN || study === BTF20 || !!futs);
  const segTot = status.segments?.[seg];
  const [filter, setFilter] = useState<"all" | "active" | "idle" | "live" | "off">("all");
  const [openKey, setOpenKey] = useState<string | null>(initialOpen ?? null);
  // "View all details": this market's day-by-day P&L of one strategy, over the page (DayByDay.tsx)
  const [pnlOf, setPnlOf] = useState<DbdTarget | null>(null);
  const closePnl = useCallback(() => setPnlOf(null), []);
  // The book's trades open in a panel above the table, never as an extra table row: the app's SortableTables
  // reorders every row of a tbody, which would carry a detail row away from its strategy.
  const detailRef = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (openKey) detailRef.current?.scrollIntoView({ behavior: "smooth", block: "start" });
  }, [openKey]);
  const byId = useMemo(() => {
    const m: Record<string, Account> = {};
    summary.accounts.forEach((a) => { m[a.id] = a; });
    return m;
  }, [summary]);
  const rows = useMemo(() => segRows(status.books, seg, byId), [status.books, seg, byId]);
  // The tab's own board: every strategy's book in this segment, ranked on its trades here (rank.ts).
  // The tab's risk-adjusted rank (RiskRank.tsx, rankEngine.ts): every strategy's book in this market, scored against the
  // others here on its own trades in this market.
  const specs = useMemo<RiskSpec[]>(() => segSpecs(rows, status), [rows, status]);
  const risk = useRiskBoard(specs, status);
  const board = risk.board;
  // The study filter: which study (its own tab, or a section of the Strategies tab) each strategy comes from. The board
  // above stays the whole market's, so a filtered row keeps its Rank among every strategy here.
  const studies = useMemo(() => {
    const n: Record<string, number> = {};
    rows.forEach((r) => { const s = r.acct?.source ?? "other"; n[s] = (n[s] ?? 0) + 1; });
    if (n[GOLD_WINNERS]) n[GOLD_WINNERS] = rows.filter((r) => GOLD_WINNER_IDS.has(r.id)).length;
    return n;
  }, [rows]);
  const studyKeys = ["all", ...STUDY_ORDER.filter((s) => studies[s] || s === study),
    ...Object.keys(studies).filter((s) => !STUDY_ORDER.includes(s)).sort(),
    ...(study !== "all" && !STUDY_ORDER.includes(study) && !studies[study] ? [study] : [])];
  const inStudy = useMemo(() => (study === "all" ? rows : rows.filter((r) => onStudyBoard(study, r.id, r.acct?.source))), [rows, study]);
  const shownKeys = useMemo(() => (study === "all" ? undefined : inStudy.map((r) => `${r.id}|${r.b.mkt}`)), [study, inStudy]);
  const tot = useMemo(() => {
    if (study === "all" || !segTot) return segTot;
    const mine = (t: SegTrade) => onStudyBoard(study, t.acct, byId[t.acct]?.source);
    return totalsOf(inStudy, (segTot.positions ?? []).filter(mine), (segTot.recent ?? []).filter(mine));
  }, [study, segTot, inStudy, byId]);
  // The board's daily performance (5 Dec 2026): every strategy shown here (this study's), its days on this market added up
  const members = useMemo<GroupMember[]>(() => inStudy.map((r) => ({
    trades: risk.data?.get(`${r.id}|${r.b.mkt}`), days: packedDays(r.id, r.b.mkt), mkt: r.b.mkt, capital: r.acct?.capital || 1000000,
  })), [inStudy, risk.data]);
  // Live trading, and the table without it (2 Jan 2027, the owner's ask, as in Telegram signals): the strategies ON a real-money desk now, as
  // their own control says. Only where a row can be added to such a desk
  const canLive = useMemo(() => !!pagePicks && inStudy.some((r) => addToOf(seg, r.b.mkt, r.acct?.source)), [pagePicks, inStudy, seg]);
  const liveNow = useMemo(() => new Set(!canLive ? [] : inStudy
    .filter((r) => liveDesks(pagePicks, `${r.id}|${r.b.mkt}`, r.b.mkt, addToOf(seg, r.b.mkt, r.acct?.source)).length).map((r) => `${r.id}|${r.b.mkt}`)),
  [canLive, pagePicks, inStudy, seg]);
  const picked = inStudy.filter((r) => filter === "all" || (filter === "live" || filter === "off" ? liveNow.has(`${r.id}|${r.b.mkt}`) === (filter === "live")
    : filter === "active" ? ACTIVE.includes(r.b.state) : !ACTIVE.includes(r.b.state)));
  // the Top 20 BTC Futures keep the order of the search's table, #1 to #20; every other board goes by rank
  const shown = study === BTF20 || futs ? [...picked].sort((a, b) => btfPlace(a.id) - btfPlace(b.id)) : sortByRisk(picked, board, (r) => `${r.id}|${r.b.mkt}`);
  // only the rows near the screen are drawn; the filters, a sort, the tick boxes and the export ask for all of them (lbRows.ts)
  const draw = useDrawnRows(shown.length, `${seg}|${study}|${filter}`);
  const active = inStudy.filter((r) => ACTIVE.includes(r.b.state)).length;
  const btcStart = status.btc_start ? Date.parse(status.btc_start) / 1000 : null;
  const shStart = status.sh_start ? Date.parse(status.sh_start) / 1000 : null;
  const paperStart = status.paper_start;
  const today = new Date(now + 19800000).toISOString().slice(0, 10);
  const pnl = (tot?.pnl ?? 0);
  const winRate = tot && tot.closed ? (100 * tot.wins) / tot.closed : null;
  const states = Object.entries(tot?.states ?? {}).sort((a, b) => (STATE[a[0]]?.rank ?? 9) - (STATE[b[0]]?.rank ?? 9));
  const opened = rows.find((r) => `${r.id}|${r.b.mkt}` === openKey) ?? null;
  const lev = study === SIT ? undefined : LEV[seg];      // these ten use no leverage
  const daysFirst = useContext(PremiumBoardLayout), usesFactors = usePremiumFactors();

  return (
    <div className="sg-seg">
      <p className="sg-note">{btg ? BTG_NOTE : study === SIT ? SIT_NOTE : study === CUP ? CUP_NOTE : def.note}{seg === "in_options" ? indexNote((summary.status as { as_option?: string[] }).as_option ?? []) : ""}</p>
      {study === "youtube_delta_options" ? ((() => {
        // A start per list of the owner's (deltaOptionsStarts.ts, the desk's settings.dxo_start): DXG- gold, DXB- bitcoin.
        const own = Object.entries(DX_STARTS).filter(([id]) => id.startsWith(seg === "gold" ? "DXG-" : "DXB-"));
        const starts = [...new Set(own.map(([, t]) => t))].sort();
        const at = (t: string) => `${istTime(Date.parse(t) / 1000)} IST`;
        const from = starts.length > 1
          ? `from their list's start (${starts.map((t) => `${own.filter(([, x]) => x === t).length} from ${at(t)}`).join(", ")})`
          : `from ${starts.length ? at(starts[0]) : "their start"}`;
        return (
          <div className="ps-banner pd-wait" role="status">
            <span className="ps-pill ps-pill-neutral">Since {starts.length ? at(starts[0]) : "start"}</span>
            <span>{`These option strategies trade forward ${from} on Delta Exchange India's real ${seg === "gold" ? "XAUT" : "BTC"} option quotes, recorded every minute by the desk (best bid and ask of every strike); nothing before that is back-filled, and none of them was backtested.`}</span>
          </div>
        );
      })()
      ) : study === "hist_top10" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">Since {istTime(Date.parse(HV_START) / 1000)} IST</span>
          <span>{`These ten versions of PR-13, PL-06 and NJ-27 trade forward from ${istTime(Date.parse(HV_START) / 1000)} IST on Delta Exchange's live BTCUSD candles, each trade priced as the real-money engine's copy of the original's paper trade (its delays, a 3% guard stop when there is none, stops pulled in to 7%, Delta's fees and funding); nothing before that is back-filled. Their backtest is below.`}</span>
        </div>
      ) : study === "th04_top20" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">Since {istTime(Date.parse(T20_START) / 1000)} IST</span>
          <span>{`These 20 versions of TH-04 trade forward from ${istTime(Date.parse(T20_START) / 1000)} IST on Delta Exchange's live BTCUSD candles, only when volatility is low. Each trade is priced as the real-money engine's copy of the version's own TH-04 paper trade (its delays, Delta's fees and funding); nothing before that is back-filled. Their backtest is below.`}</span>
        </div>
      ) : study === "th04_low" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">Since {istTime(Date.parse(TH4_START) / 1000)} IST</span>
          <span>{`This version of TH-04 trades forward from ${istTime(Date.parse(TH4_START) / 1000)} IST on Delta Exchange's live BTCUSD candles, only when volatility is low. Each trade is priced as the real-money engine's copy of the TH-04 paper trade (its delays, Delta's fees and funding); nothing before that is back-filled. Its backtest is below.`}</span>
        </div>
      ) : study === "pr12_trend" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(PR12T_START) ? "Starts" : "Since"} {istTime(Date.parse(PR12T_START) / 1000)} IST</span>
          <span>{`This version of PR-12 trades forward from ${istTime(Date.parse(PR12T_START) / 1000)} IST on Delta Exchange's live XAUTUSD candles: PR-12's own paper trades, only those that agree with gold's daily trend (its last daily close against its 50-day average). Nothing before that is back-filled. Its backtest is below.`}</span>
        </div>
      ) : study === "gold_month_top20_10x" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(GOLD20_START) ? "Starts" : "Since"} {istTime(Date.parse(GOLD20_START) / 1000)} IST</span>
          <span>{`These 20 accounts trade forward at 10x from ${istTime(Date.parse(GOLD20_START) / 1000)} IST on Delta Exchange's live XAUTUSD candles: ₹1,00,00,000 of gold in every trade, after Delta's fees and funding, nothing reinvested. Nothing before that is back-filled. The 10x columns show their own figures. The table they were picked from is `}<a href="#gold-top20-table">below the board</a>.</span>
        </div>
      ) : study === BTG || study === BTG_NORMAL || study === BTG_TEN ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(BTG_START) ? "Starts" : "Since"} {istTime(Date.parse(BTG_START) / 1000)} IST</span>
          <span>{`These ${study === BTG ? "twenty" : "ten"} accounts trade forward from ${istTime(Date.parse(BTG_START) / 1000)} IST on Delta Exchange's live BTCUSD candles, ₹10,00,000 each, results put back in; nothing before that is back-filled. ${study === BTG_NORMAL ? "They use only their own money, no leverage. " : `${study === BTG ? "Ten use only their own money; the same ten with -10X" : "They"} trade with up to ten times their money, and when an account's money is almost gone, everything is closed and it stops. `}A new trade shows here within about 10 minutes; the day columns count a trade on the day it was opened, as on every Premium table.`}</span>
        </div>
      ) : futs ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-warn">Not proven</span>
          <span>{`These twenty accounts (${futs.ids}) trade on paper from ${istTime(Date.parse(futs.start) / 1000)} IST: ₹10,00,000 each, no leverage, results put back in, nothing back-filled. They were picked because they made the most on Delta's BTCUSD perpetual from 25 Dec 2024 to 24 Dec 2026, after costs, in a search of ${futs.rounds} rounds. In the first five days after that, ₹10,00,000 spread over all 20 ${wentBy(futs.after.all)}. The test is below the board.`}</span>
        </div>
      ) : study === BTF || study === BTF20 ? (
        <div className="ps-banner pd-wait" role="status">
          {study === BTF20 ? <span className="ps-pill ps-pill-warn">Not proven</span>
            : <span className="ps-pill ps-pill-neutral">{now < Date.parse(BTF_START) ? "Starts" : "Since"} {istTime(Date.parse(BTF_START) / 1000)} IST</span>}
          <span>{study === BTF ? `These ten accounts, places 11 to 20 of the bitcoin futures search, trade forward from ${istTime(Date.parse(BTF_START) / 1000)} IST on Delta Exchange's live BTCUSD candles, ₹10,00,000 each, no leverage, results put back in; nothing before that is back-filled. They are not proven.`
            : `#1 to #10 (BTG-01 to BTG-10) trade on paper since ${istTime(Date.parse(BTG_START) / 1000)} IST, #11 to #20 (BTF-11 to BTF-20) from ${istTime(Date.parse(BTF_START) / 1000)} IST: ₹10,00,000 each, no leverage, results put back in, nothing back-filled.${inStudy.some((r) => r.acct?.source === BTF) ? "" : " #11 to #20 have not started yet."} They were picked because they made the most on Delta's BTCUSD perpetual from 25 Dec 2024 to 24 Dec 2026, after costs. On 2017 to 2024, which the search had not seen, ₹10,00,000 spread over all 20 (shared out again every two years) became ₹14.1 lakh (+41%); bitcoin itself made it ₹9.7 crore. The test is below the board.`}</span>
        </div>
      ) : study === HG ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(HG_START) ? "Starts" : "Since"} {istTime(Date.parse(HG_START) / 1000)} IST</span>
          <span>{`These ten accounts trade NSE shares forward from ${istTime(Date.parse(HG_START) / 1000)} IST, ₹10,00,000 each, on NSE's official daily prices, after 0.25% costs a side; nothing before that is back-filled. They decide after each close and trade at the next session; a day's trades show here the same evening, once NSE has published its prices. The orders for the next session and the backtest are `}<a href="#high-grade-orders">below the board</a>.</span>
        </div>
      ) : study === CUP ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(CUP_START) ? "Starts" : "Since"} {istTime(Date.parse(CUP_START) / 1000)} IST</span>
          <span>{`These five accounts trade only the Cupid share, forward from ${istTime(Date.parse(CUP_START) / 1000)} IST, ₹10,00,000 each; nothing before that is back-filled. Four hold for days and trade at the market's opening price; one buys and sells within the day. A trade shows here within about 10 minutes. They are not proven: `}{locked ? <>the chart, the rules and the backtest are <a href="#cupid-share">below the board</a></> : "what each does next, the rules and the backtest are in Stocks level day trading › Cupid stocks day trading"}.</span>
        </div>
      ) : study === STRONG ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(STRONG_START) ? "Starts" : "Since"} {istTime(Date.parse(STRONG_START) / 1000)} IST</span>
          <span>{`This account buys the 20 strongest of NSE's 200 most traded shares, ₹10,00,000 without leverage, forward from ${istTime(Date.parse(STRONG_START) / 1000)} IST; nothing before that is back-filled. A new list is made after the last session of each month and booked at the next session's average prices. It is not proven. Its value against NIFTY 500, its shares and its next list are in the tab “20 strongest shares”.`}</span>
        </div>
      ) : study === MOM5 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(MOM5_START) ? "Starts" : "Since"} {istTime(Date.parse(MOM5_START) / 1000)} IST</span>
          <span>{`These five accounts buy shares of the NIFTY 500, ₹10,00,000 each without leverage, forward from ${istTime(Date.parse(MOM5_START) / 1000)} IST; nothing before that is back-filled. New lists are made after the last session of each month and booked at the next session's average prices. None is proven. The five side by side, their shares and their next lists are in the tab “Momentum: 5 strategies”.`}</span>
        </div>
      ) : study === SIT ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(SIT_START) ? "Starts" : "Since"} {istTime(Date.parse(SIT_START) / 1000)} IST</span>
          <span>{`These ten accounts buy and sell short NSE shares within the session from ${istTime(Date.parse(SIT_START) / 1000)} IST, ₹10,00,000 each, on the app's live 5-minute candles; nothing before that is back-filled. Each candle is worked out right after it ends, and a trade shows here within about 10 minutes. Expect one or two trades a day in an account. They are not proven: the backtest and the rules are `}<a href="#stocks-top">below the board</a>.</span>
        </div>
      ) : study === "btc_youtube_200" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(YV_START) ? "Starts" : "Since"} {istTime(Date.parse(YV_START) / 1000)} IST</span>
          <span>{`These 200 accounts trade forward on Delta Exchange's live BTCUSD candles, day and night, from ${istTime(Date.parse(YV_START) / 1000)} IST: ₹10,00,000 each, no leverage, after Delta's fees, slippage and funding. Nothing before that is back-filled. A new trade shows here within about 10 minutes. `}{locked ? <>Their rules and videos are <a href="#btc-youtube-200-rules">below the board</a>; the ten versions of each are in the tab beside this one.</> : "Their rules, their videos and the ten versions of each are in the tab “Bitcoin from YouTube: 200 + 2,000 versions”."}</span>
        </div>
      ) : study === "btc_youtube" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(BYT_START) ? "Starts" : "Since"} {istTime(Date.parse(BYT_START) / 1000)} IST</span>
          <span>{`These 60 accounts trade forward from ${istTime(Date.parse(BYT_START) / 1000)} IST on Delta Exchange's live BTCUSD candles, day and night: the whole account in every trade, after Delta's fees, slippage and funding. Nothing before that is back-filled. A new trade shows here within about 10 minutes. Their backtest tables and rules are `}<a href="#btc-youtube-tables">below the board</a>.</span>
        </div>
      ) : study === "triple_t" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(TTT_START) ? "Starts" : "Since"} {istTime(Date.parse(TTT_START) / 1000)} IST</span>
          <span>{`These 20 accounts trade forward from ${istTime(Date.parse(TTT_START) / 1000)} IST on Delta Exchange's live BTCUSD and ETHUSD candles, after Delta's fees and funding: five strategies on two coins, each with the whole account in a trade and, where the name ends in -10X, with ten times it. Nothing before that is back-filled. The 10x columns show the -10X accounts' own figures. Their rules and backtest are below.`}</span>
        </div>
      ) : study === HGG ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(HGG_START) ? "Starts" : "Since"} {istTime(Date.parse(HGG_START) / 1000)} IST</span>
          <span>{`These ${HGG_ROUNDS.reduce((n, r) => n + r.rows.length, 0)} accounts trade forward on Delta Exchange's live XAUTUSD candles. They are the twenty best strategies of a gold search after ${HGG_ROUNDS.map((r) => `round ${r.round} (${r.rows[0][0]} to ${r.rows[r.rows.length - 1][0]})`).join(", ")}. Each round's accounts start at their own time, written in the tables below the board. No leverage: one trade at a time with all the account's money, after Delta's fees and funding. Nothing before an account's start is back-filled. Their backtest is `}<a href="#high-grade-gold-table">below the board</a>.</span>
        </div>
      ) : study === GOLD_WINNERS ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(GF10_START) ? "Starts" : "Since"} {istTime(Date.parse(GF10_START) / 1000)} IST</span>
          <span>{`These ${GOLD_WINNER_IDS.size} accounts trade forward at 10x on Delta Exchange's live XAUTUSD candles, from their first gold session: ${istTime(Date.parse(GF10_START) / 1000)} IST (gold's market is shut for Christmas until then). ${GOLD_WINNERS_SHARED.size} of them also stay in the Gold futures strategies tab. All the money is behind every trade, after Delta's fees and funding; nothing before that is back-filled. The 10x columns show their own figures. Their backtest tables are `}<a href="#gold-winners-tables">below the board</a>.</span>
        </div>
      ) : study === "gold_futures_10x" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(GF10_START) ? "Starts" : "Since"} {istTime(Date.parse(GF10_START) / 1000)} IST</span>
          <span>{`These 68 accounts trade forward at 10x on Delta Exchange's live XAUTUSD candles, from their first gold session: ${istTime(Date.parse(GF10_START) / 1000)} IST (gold's market is shut for Christmas until then). All the money is behind every trade, after Delta's fees and funding; nothing before that is back-filled. The 10x columns show their own figures. Their backtest tables are `}<a href="#gold-futures-tables">below the board</a>.</span>
        </div>
      ) : study === "gold_tuned_10x" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(GT10_START) ? "Starts" : "Since"} {istTime(Date.parse(GT10_START) / 1000)} IST</span>
          <span>{`These 50 accounts trade forward at 10x from ${istTime(Date.parse(GT10_START) / 1000)} IST on Delta Exchange's live XAUTUSD candles. Each takes the same trades as its 1x account among the 400 versions, with every position and its costs ten times as large; nothing before that is back-filled. The 10x columns show their own figures. Their backtest by month is `}<a href="#gold-10x-table">below the board</a>.</span>
        </div>
      ) : study === "gold_tuned_versions" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(GT_START) ? "Starts" : "Since"} {istTime(Date.parse(GT_START) / 1000)} IST</span>
          <span>{`These 400 versions of 20 gold strategies trade forward from ${istTime(Date.parse(GT_START) / 1000)} IST on Delta Exchange's live XAUTUSD candles. Each trade is priced as the real-money engine's copy of the version's own signal (its delays, Delta's fees and funding); nothing before that is back-filled. The 20 backtest tables are `}<a href="#gold-tuned-tables">below the board</a>.</span>
        </div>
      ) : study === "gold56_versions" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">Since {istTime(Date.parse(G56_START) / 1000)} IST</span>
          <span>{`These accounts trade forward from ${istTime(Date.parse(G56_START) / 1000)} IST (the four added later, GLD-SF0484, GLD-SF0469, GLD-SF0023 and GLD-SF0310, from ${istTime(Date.parse(G56B_START) / 1000)} IST, and the two originals of 1 January, GLD-SF0205 and GLD-SF0324, from ${istTime(Date.parse(G56C_START) / 1000)} IST) on Delta Exchange's live XAUTUSD candles. Each trade is priced as the real-money engine's copy of the strategy's paper trade (its delays, Delta's fees and funding); nothing before that is back-filled. Their backtest is below.`}</span>
        </div>
      ) : study === "sf0451_versions" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">Since {istTime(Date.parse(CCI_START) / 1000)} IST</span>
          <span>{`These 21 versions of SF0451 trade forward on Delta Exchange's live XAUTUSD candles, weekends included: the first thirteen from ${istTime(Date.parse(CCI_START) / 1000)} IST, the eight added later (R208, R263, R056, R286, R383, R356, R093, R307) from ${istTime(Date.parse(CCI2_START) / 1000)} IST. Each trade is priced as the real-money engine's copy of the version's own signal (its delays, Delta's fees and funding); nothing before that is back-filled. Their backtest is below.`}</span>
        </div>
      ) : study === "bx02_top5" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">Since {istTime(Date.parse(BX5_START) / 1000)} IST</span>
          <span>{`These five versions of BX-02 trade forward from ${istTime(Date.parse(BX5_START) / 1000)} IST on Delta Exchange's live BTCUSD candles, each trade priced as the real-money engine's copy of BX-02's paper trade (its delays, a 3% guard stop when there is none, stops pulled in to 7%, Delta's fees and funding); nothing before that is back-filled. Their backtest is below.`}</span>
        </div>
      ) : study === "btc_option_versions" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(BOV_START) ? "Starts" : "Since"} {istTime(Date.parse(BOV_START) / 1000)} IST</span>
          <span>{`These six Bitcoin option buyers trade forward from ${istTime(Date.parse(BOV_START) / 1000)} IST with ₹10,00,000 each, and from ${istTime(Date.parse(BOV10_START) / 1000)} IST with ₹50,000 each at 10x (names ending in -10X). They trade on Delta Exchange India's real BTC option quotes, recorded every minute by the desk: they buy at the ask and sell at the bid of the minute after the signal. Nothing before those times is back-filled. A new trade shows here within about 5 minutes. Their backtest is below.`}</span>
        </div>
      ) : study === "btc_option_web" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(BOW_START) ? "Starts" : "Since"} {istTime(Date.parse(BOW_START) / 1000)} IST</span>
          <span>{`These 12 Bitcoin option buyers trade forward from ${istTime(Date.parse(BOW_START) / 1000)} IST on Delta Exchange India's real BTC option quotes, recorded every minute by the desk: they buy at the ask and sell at the bid of the minute after the signal. Nothing before that is back-filled. A new trade shows here within about 5 minutes. Their backtest is below.`}</span>
        </div>
      ) : study === GOB ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(GOB_START) ? "Starts" : "Since"} {istTime(Date.parse(GOB_START) / 1000)} IST</span>
          <span>{`These fifty accounts trade forward from ${istTime(Date.parse(GOB_START) / 1000)} IST on Delta Exchange India's real gold option quotes (XAUT), recorded every minute by the desk, ₹10,00,000 each, at most ₹50,000 a trade: they buy at the ask, sell at the bid and are out before gold's day ends. A trade shows here 3 to 8 minutes late. Nothing before the start is back-filled, and they are not proven. Their backtest and rules are below.`}</span>
        </div>
      ) : study === GR266 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(GR266_START) ? "Starts" : "Since"} {istTime(Date.parse(GR266_START) / 1000)} IST</span>
          <span><b>{GR266_NAME}.</b>{` The 20 highest scores after round 266 of the gold option search, at most one from each of its 100 lines: accounts GR266-01 to GR266-20, ₹10,00,000 each, at most ₹50,000 a trade, on Delta Exchange India's real gold option quotes (XAUT). They buy at the ask, sell at the bid and are out before gold's day ends. A trade shows here 3 to 8 minutes late; nothing before the start is back-filled. Not proven, paper only. Their backtest and rules are below.`}</span>
        </div>
      ) : study === GR246 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(GR246_START) ? "Starts" : "Since"} {istTime(Date.parse(GR246_START) / 1000)} IST</span>
          <span><b>{GR246_NAME}.</b>{` The 20 highest scores after round 246 of the gold option search, at most one from each of its 100 lines: accounts GR246-01 to GR246-20, ₹10,00,000 each, at most ₹50,000 a trade, on Delta Exchange India's real gold option quotes (XAUT). They buy at the ask, sell at the bid and are out before gold's day ends. A trade shows here 3 to 8 minutes late; nothing before the start is back-filled. Not proven, paper only. Their backtest and rules are below.`}</span>
        </div>
      ) : study === GR70 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(GR70_START) ? "Starts" : "Since"} {istTime(Date.parse(GR70_START) / 1000)} IST</span>
          <span><b>{GR70_NAME}.</b>{` The ten highest scores after round 70 of the gold option search, at most one from each of its 100 lines: accounts GR70-01 to GR70-10, ₹10,00,000 each, at most ₹50,000 a trade, on Delta Exchange India's real gold option quotes (XAUT). They buy at the ask, sell at the bid and are out before gold's day ends. A trade shows here 3 to 8 minutes late; nothing before the start is back-filled. Not proven, paper only. Their backtest and rules are below.`}</span>
        </div>
      ) : study === GOB20 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(GOB_START) ? "Starts" : "Since"} {istTime(Date.parse(GOB_START) / 1000)} IST</span>
          <span><b>{GOB20_NAME}.</b>{` The ${GOB20_IDS.size} highest scores after round 50 of the gold option search, at most one from each of its 100 lines. They are the accounts GOB-01 to GOB-${GOB20_IDS.size} of the tab Top 50 gold option buyers, shown here as well and counted once. ₹10,00,000 each, at most ₹50,000 a trade, on Delta Exchange India's real gold option quotes (XAUT): they buy at the ask, sell at the bid and are out before gold's day ends. A trade shows here 3 to 8 minutes late. Not proven, paper only. Their backtest and rules are below.`}</span>
        </div>
      ) : study === BO123 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(BO123_START) ? "Starts" : "Since"} {istTime(Date.parse(BO123_START) / 1000)} IST</span>
          <span>{`These 20 accounts trade forward from ${istTime(Date.parse(BO123_START) / 1000)} IST on Delta Exchange India's real BTC option quotes, recorded every minute by the desk, ₹10,00,000 each, results put back in. Each is a team of 24 option-buying rules; most stop for the day at +7.5% or +10%. A trade shows here within about 5 minutes. Nothing before the start is back-filled, and they are not proven. Their backtest and rules are below.`}</span>
        </div>
      ) : study === BO117 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(BO117_START) ? "Starts" : "Since"} {istTime(Date.parse(BO117_START) / 1000)} IST</span>
          <span>{`These 20 accounts trade forward from ${istTime(Date.parse(BO117_START) / 1000)} IST on Delta Exchange India's real BTC option quotes, recorded every minute by the desk, ₹10,00,000 each, results put back in. Each is a team of 23 or 24 option-buying rules; most stop for the day at +7.5% or +10%. A trade shows here within about 5 minutes. Nothing before the start is back-filled, and they are not proven. Their backtest and rules are below.`}</span>
        </div>
      ) : study === TBO ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(TBO_START) ? "Starts" : "Since"} {istTime(Date.parse(TBO_START) / 1000)} IST</span>
          <span>{`These 50 accounts trade forward from ${istTime(Date.parse(TBO_START) / 1000)} IST on Delta Exchange India's real BTC option quotes, recorded every minute by the desk, ₹10,00,000 each, results put back in. Each is a team of 24 option-buying rules that stops for the day once it is 0.1% up. Nothing before the start is back-filled. All 50 lost money on 2023, the year their search had not seen.`}</span>
        </div>
      ) : study === TPO ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(TPO_START) ? "Starts" : "Since"} {istTime(Date.parse(TPO_START) / 1000)} IST</span>
          <span>{`These ten accounts trade forward from ${istTime(Date.parse(TPO_START) / 1000)} IST on Delta Exchange India's real BTC option quotes, recorded every minute by the desk, ₹10,00,000 each, results put back in. Each is a team of 20 to 24 option-buying rules. Nothing before that is back-filled, and they are not proven.`}</span>
        </div>
      ) : study === "yt200_videos" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(NNV_START) ? "Starts" : "Since"} {istTime(Date.parse(NNV_START) / 1000)} IST</span>
          <span>{`These accounts trade forward from ${istTime(Date.parse(NNV_START) / 1000)} IST (NB-401 to NB-500 from ${istTime(Date.parse(NNV5_START) / 1000)} IST) on the recorded NIFTY option chain, one lot (65) a trade, or more where the video buys or sells in parts: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within 5 to 15 minutes. Their rules are below.`}</span>
        </div>
      ) : study === TGS ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(TGS_START) ? "Starts" : "Since"} {istTime(Date.parse(TGS_START) / 1000)} IST</span>
          <span>{`These 20 accounts trade forward from ${istTime(Date.parse(TGS_START) / 1000)} IST on the recorded NIFTY option chain, ₹10,00,000 each, the whole account in a trade (three put in less) and the profit reinvested: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within about 10 minutes. They are not proven: `}{locked ? <>their results on years the search never saw, and their rules, are <a href="#top-graded-scalps">below the board</a></> : "their results on years the search never saw, and their rules, are in the tab “Top Graded Strategies: NIFTY Scalping Round 50”"}.</span>
        </div>
      ) : nsRound(study) ? (
        <NsBanner {...nsRound(study)!} locked={!!locked} now={now} />
      ) : study === NS100 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(NS100_START) ? "Starts" : "Since"} {istTime(Date.parse(NS100_START) / 1000)} IST</span>
          <span>{`These 10 accounts trade forward from ${istTime(Date.parse(NS100_START) / 1000)} IST on the recorded NIFTY option chain, ₹1,00,000 each, one or two lots (65 each) a trade: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within about 10 minutes. They are not proven: `}{locked ? <>their results on years the search never saw, and their rules, are <a href="#nifty-scalps-100">below the board</a></> : "their results on years the search never saw, and their rules, are in the tab “NIFTY Scalps Round 100”"}.</span>
        </div>
      ) : study === R25 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(R25_START) ? "Starts" : "Since"} {istTime(Date.parse(R25_START) / 1000)} IST</span>
          <span>{`These 20 accounts trade forward from ${istTime(Date.parse(R25_START) / 1000)} IST on the recorded NIFTY option chain, ₹10,00,000 each, the whole account in a trade (three put in less) and the profit reinvested: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within about 10 minutes. 17 of them play the same rules as TGR-01 to TGR-17 of the Top Graded Strategies, so they make the same trades. They are not proven: `}{locked ? <>their backtest and their rules are <a href="#top-grade-2500">below the board</a></> : "their backtest and their rules are in the tab “Top Grade 20 Strategies of 2,500 Rounds: NIFTY 50 Option Buying”"}.</span>
        </div>
      ) : study === R27 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(R27_START) ? "Starts" : "Since"} {istTime(Date.parse(R27_START) / 1000)} IST</span>
          <span>{`These 20 accounts trade forward from ${istTime(Date.parse(R27_START) / 1000)} IST on the recorded NIFTY option chain, ₹10,00,000 each, the whole account in a trade (two put in less) and the profit reinvested: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within about 10 minutes. 19 of them play the same rules as in the Top Grade 20 of 2,500 rounds, so they make the same trades. They are not proven: `}{locked ? <>their backtest and their rules are <a href="#top-grade-2750">below the board</a></> : "their backtest and their rules are in the tab “Top Grade 20 Strategies of 2,750 Rounds: NIFTY 50 Option Buying”"}.</span>
        </div>
      ) : study === R28 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(R28_START) ? "Starts" : "Since"} {istTime(Date.parse(R28_START) / 1000)} IST</span>
          <span>{`These 20 accounts trade forward from ${istTime(Date.parse(R28_START) / 1000)} IST on the recorded NIFTY option chain, ₹10,00,000 each, the whole account in a trade (two put in less) and the profit reinvested: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within about 10 minutes. 19 of them play the same rules as in the Top Grade 20 of 2,750 rounds, so they make the same trades. They are not proven: `}{locked ? <>their backtest and their rules are <a href="#top-grade-2850">below the board</a></> : "their backtest and their rules are in the tab “Top Grade 20 Strategies of 2,850 Rounds: NIFTY 50 Option Buying”"}.</span>
        </div>
      ) : study === R30 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(R30_START) ? "Starts" : "Since"} {istTime(Date.parse(R30_START) / 1000)} IST</span>
          <span>{`These 20 accounts trade forward from ${istTime(Date.parse(R30_START) / 1000)} IST on the recorded NIFTY option chain, ₹10,00,000 each, the whole account in a trade (two put in less) and the profit reinvested: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within about 10 minutes. 18 of them play the same rules as in the Top Grade 20 of 2,850 rounds, so they make the same trades. They are not proven: `}{locked ? <>their backtest and their rules are <a href="#top-grade-3000">below the board</a></> : "their backtest and their rules are in the tab “Top Grade 20 Strategies of 3,000 Rounds: NIFTY 50 Option Buying”"}.</span>
        </div>
      ) : study === R40 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(R40_START) ? "Starts" : "Since"} {istTime(Date.parse(R40_START) / 1000)} IST</span>
          <span>{`These 20 accounts trade forward from ${istTime(Date.parse(R40_START) / 1000)} IST on the recorded NIFTY option chain, ₹10,00,000 each, the whole account in a trade (two put in less) and the profit reinvested: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within about 10 minutes. 18 of them play the same rules as in the Top Grade 20 of 3,000 rounds, so they make the same trades. They are not proven: `}{locked ? <>their backtest and their rules are <a href="#top-grade-4000">below the board</a></> : "their backtest and their rules are in the tab “Top Grade 20 Strategies of 4,000 Rounds: NIFTY 50 Option Buying”"}.</span>
        </div>
      ) : study === R41 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(R41_START) ? "Starts" : "Since"} {istTime(Date.parse(R41_START) / 1000)} IST</span>
          <span>{`These 20 accounts trade forward from ${istTime(Date.parse(R41_START) / 1000)} IST on the recorded NIFTY option chain, ₹10,00,000 each, the whole account in a trade (two put in less) and the profit reinvested: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within about 10 minutes. 19 of them play the same rules as in the Top Grade 20 of 4,000 rounds, so they make the same trades. They are not proven: `}{locked ? <>their backtest and their rules are <a href="#top-grade-4161">below the board</a></> : "their backtest and their rules are in the tab “Top Grade 20 Strategies of 4,161 Rounds: NIFTY 50 Option Buying”"}.</span>
        </div>
      ) : own ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(own.start) ? "Starts" : "Since"} {istTime(Date.parse(own.start) / 1000)} IST</span>
          <span>{`These ${own.n} accounts trade on paper from ${istTime(Date.parse(own.start) / 1000)} IST, ₹10,00,000 each; nothing before that is back-filled. ${own.how} They are not proven: `}{locked ? <>their rules and their backtest are <a href="#paper-set">below the board</a></> : `their rules and their backtest are in the tab “${own.label}”`}.</span>
        </div>
      ) : roundOf(study) ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(ROUNDS_START) ? "Starts" : "Since"} {istTime(Date.parse(ROUNDS_START) / 1000)} IST</span>
          <span>{`These 20 accounts trade forward from ${istTime(Date.parse(ROUNDS_START) / 1000)} IST on the recorded NIFTY option chain, ₹10,00,000 each, with all, three quarters or half of the account in a trade as in their backtest: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within about 10 minutes. They are not proven: `}{locked ? <>their results on years the search never saw, and their rules, are <a href="#nifty-rounds">below the board</a></> : `their results on years the search never saw, and their rules, are in the tab “NIFTY Round ${roundOf(study)} Top 20”`}.</span>
        </div>
      ) : study === NS50 ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(NS50_START) ? "Starts" : "Since"} {istTime(Date.parse(NS50_START) / 1000)} IST</span>
          <span>{`These 60 accounts trade forward from ${istTime(Date.parse(NS50_START) / 1000)} IST (NS50-51 to NS50-60 from ${istTime(Date.parse(NS50B_START) / 1000)} IST) on the recorded NIFTY option chain, ₹10,00,000 each, one or two lots (65 each) a trade: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within about 10 minutes. They are not proven: `}{locked ? <>their results on years the search never saw, and their rules, are <a href="#nifty-scalps-50">below the board</a></> : "their results on years the search never saw, and their rules, are in the tab “NIFTY Scalps Round 50”"}.</span>
        </div>
      ) : study === "nifty_scalps10" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(NSC_START) ? "Starts" : "Since"} {istTime(Date.parse(NSC_START) / 1000)} IST</span>
          <span>{`These accounts trade forward from ${istTime(Date.parse(NSC_START) / 1000)} IST on the recorded NIFTY option chain, one lot (65) a trade, or two where half is sold early: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within 5 to 15 minutes. Their rules are below.`}</span>
        </div>
      ) : study === "yt592_videos" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(Y592_START) ? "Starts" : "Since"} {istTime(Date.parse(Y592_START) / 1000)} IST</span>
          <span>{`These accounts trade forward from ${istTime(Date.parse(Y592_START) / 1000)} IST on the recorded NIFTY option chain, one lot (65) a leg: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within 5 to 15 minutes. Their rules are below.`}</span>
        </div>
      ) : study === "trade_room_hourly_sell" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(TRL_START) ? "Starts" : "Since"} {istTime(Date.parse(TRL_START) / 1000)} IST</span>
          <span>{`TRL-10 trades forward from ${istTime(Date.parse(TRL_START) / 1000)} IST on Delta Exchange's live BTCUSD candles, after Delta's charges and funding; nothing before that is back-filled. It only sells, about three times a month: when the hourly candle that closes at 7:30, 8:30 or 9:30 pm IST (an hour earlier in US summer time) turns down in a falling market. Its stop costs 1% of the account, its target is three times that, and it closes by 3:21 am IST. Backtest from January 2023 to 24 December 2026: 137 trades, 39% won, +18.0%, at worst 19.7% down. Not proven: luck does as well 15 times in 100.`}</span>
        </div>
      ) : study === "nifty_videos" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(NV_START) ? "Starts" : "Since"} {istTime(Date.parse(NV_START) / 1000)} IST</span>
          <span>{`These accounts trade forward from ${istTime(Date.parse(NV_START) / 1000)} IST on the recorded NIFTY option chain, one lot (65) an order, or ten lots where the name ends in -10X: they buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within 5 to 15 minutes. Their backtest is below.`}</span>
        </div>
      ) : study === "nifty_top_grade" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(TGN_START) ? "Starts" : "Since"} {istTime(Date.parse(TGN_START) / 1000)} IST</span>
          <span>{`These 21 strategies trade forward from ${istTime(Date.parse(TGN_START) / 1000)} IST on the recorded NIFTY option chain, with ₹10,00,000 each. TGN-01 to TGN-20 trade up to 20 lots; TGN-21 puts 5% of its account into a trade. They buy at the ask and sell at the bid recorded right after the signal. Nothing before that is back-filled. A new trade shows here within a few minutes.`}</span>
        </div>
      ) : study === "nifty_steady" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(NST_START) ? "Starts" : "Since"} {istTime(Date.parse(NST_START) / 1000)} IST</span>
          <span>{`These five strategies trade forward from ${istTime(Date.parse(NST_START) / 1000)} IST on the recorded NIFTY option chain, with ₹3,00,000 each and always one lot (65). They buy at the ask and sell at the bid recorded right after the signal. NST-01 and NST-02 sell options and buy others as protection: one line is the whole position, its entry price is what all its options brought in, its exit price what closing them cost. Nothing before that is back-filled. A new trade shows here within a few minutes.`}</span>
        </div>
      ) : study === "dw_scalps" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">{now < Date.parse(DW_START) ? "Starts" : "Since"} {istTime(Date.parse(DW_START) / 1000)} IST</span>
          <span>{`These 23 strategies trade forward from ${istTime(Date.parse(DW_START) / 1000)} IST on the recorded NIFTY option chain, with ₹1,00,000 each: they buy at the ask and sell at the bid of the minute the signal shows, and choose their own number of lots. Nothing before that is back-filled. A new trade shows here within 5 to 15 minutes. Their backtest is below.`}</span>
        </div>
      ) : study === "nd186_versions" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">Since {istTime(Date.parse(ND186_START) / 1000)} IST</span>
          <span>{`ND-186 and 27 of its versions trade forward from ${istTime(Date.parse(ND186_START) / 1000)} IST on the recorded NIFTY option chain, one lot (65) a trade: they buy at the ask and sell at the bid of the minute after the signal. Nothing before that is back-filled. A new trade shows here within 5 to 15 minutes. Their backtest is below.`}</span>
        </div>
      ) : study === "j08_versions" ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">Since {istTime(Date.parse(J8V_START) / 1000)} IST</span>
          <span>{`These ten versions of J08-04 and J08-03 trade forward from ${istTime(Date.parse(J8V_START) / 1000)} IST on the desk's live NSE candles; nothing before that is back-filled. Each morning's stocks are picked once, at 09:20, and kept for the day. The first trades of a day show here from about 09:40.`}</span>
        </div>
      ) : seg === "crypto" && btcStart ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">Since {istTime(btcStart)} IST</span>
          <span>{`The bitcoin strategies trade forward from ${istTime(btcStart)} IST on Delta Exchange's live candles; nothing before that is back-filled. The daily Fear & Greed book (CP-29) starts with the others${paperStart ? ` on ${day(paperStart)}` : ""}.${shStart ? ` The Sniper-headshot books (SH-00 to SH-04) start at ${istTime(shStart)} IST, also flat and with nothing back-filled.` : ""}`}</span>
        </div>
      ) : paperStart && today < paperStart ? (
        <div className="ps-banner pd-wait" role="status">
          <span className="ps-pill ps-pill-neutral">Starts {day(paperStart)}</span>
          <span>These strategies start paper trading on {day(paperStart)}; until then each holds its ₹10,00,000 and nothing is back-filled.</span>
        </div>
      ) : null}

      {/* the Cupid accounts do not use this market's feed: the table above their board gives the last price and its time */}
      {!(locked && study === CUP) && <GlassPanel title="Market data" note="where each price comes from, and how fresh it is">
        <div className="sg-feeds">
          {(btg ? ["BTCUSD"] : def.feeds).map((f) => <FeedCard key={f} id={f} f={status.feeds?.[f]} now={now} />)}
          {seg === "crypto" && !btg && <RecorderCard r={status.recorder} now={now} />}
        </div>
        <p className="ps-foot">
          A feed is <b>stale</b> when no new bar has arrived for a while; its strategies then stop instead of trading on old prices, and nothing is ever substituted for a missing price.
          Paper only: these prices drive simulated trades, and no order is ever sent to a broker or an exchange.
        </p>
      </GlassPanel>}

      {!locked && (
        <div className="ps-chips sg-studies" role="group" aria-label="Study">
          <span className="sg-chiplabel">Study</span>
          {studyKeys.map((k) => (
            <button key={k} className={`ps-chip${study === k ? " on" : ""}`} aria-pressed={study === k} onClick={() => setStudy(k)}>
              {k === "all" ? `All studies · ${rows.length}` : `${studyLabel(k)} · ${studies[k] ?? 0}`}
            </button>
          ))}
        </div>
      )}

      <div className="pd-tiles">
        <div className="pd-tile"><span className="ps-stat-label">Strategies</span><span className="pd-tile-val">{tot?.books ?? inStudy.length}</span><span className="pd-tile-sub">{active} live or in a trade now</span></div>
        <div className="pd-tile"><span className="ps-stat-label">P&amp;L, after costs</span><span className={`pd-tile-val ${tone(pnl)}`}>{inr(pnl)}</span><span className="pd-tile-sub">closed {inr((tot?.pnl ?? 0) - (tot?.unrealised ?? 0))} · open {inr(tot?.unrealised ?? 0)}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">Trades closed</span><span className="pd-tile-val">{(tot?.closed ?? 0).toLocaleString("en-US")}</span><span className="pd-tile-sub">{winRate == null ? "no closed trade yet" : `${winRate.toFixed(1)}% won`}</span></div>
        <div className="pd-tile"><span className="ps-stat-label">Open positions</span><span className="pd-tile-val">{tot?.open ?? 0}</span><span className="pd-tile-sub">marked to the last bar</span></div>
      </div>

      {inStudy.length > 0 && (
        <GroupDays members={members} ready={!!risk.data} loaded={risk.loaded} total={risk.total} where={`on ${def.label}`}
          what={study === "all" ? `every strategy of ${def.label} together` : `the ${studyLabel(study).replace(/ strategies$/i, "")} strategies on ${def.label} together`} />
      )}

      {opened && (
        <div ref={detailRef} className="pd-selected">
          <GlassPanel title={`${opened.id} ${opened.acct?.name ?? ""} · ${opened.b.market}`} note={opened.acct?.channel ?? ""}>
            <button className="ps-chip pd-close" onClick={() => setOpenKey(null)}>Close</button>
            <div className="sg-open-state"><Pill state={opened.b.state} /><span>{opened.b.reason}</span></div>
            <BookTrades acct={opened.id} mkt={opened.b.mkt} positions={segTot?.positions ?? []} />
          </GlassPanel>
        </div>
      )}

      <GlassPanel title={locked ? `Strategies · ${studyLabel(study)}` : "Strategies"} note={study === BTF20 || futs ? "in the order of the search's table" : daysFirst ? "ranked" : "ranked · click a row for its trades"}>
        <div className="ps-chips">
          {(["all", "active", "idle", ...(canLive || filter === "live" || filter === "off" ? ["live", "off"] : [])] as (typeof filter)[]).map((k) => (
            <button key={k} className={`ps-chip${filter === k ? " on" : ""}`} onClick={() => setFilter(k)}>
              {k === "all" ? `All · ${inStudy.length}` : k === "active" ? `Live or in a trade · ${active}` : k === "idle" ? `Not trading now · ${inStudy.length - active}`
                : k === "live" ? `Live trading · ${liveNow.size}` : `Remove live trading strategies · ${liveNow.size}`}
            </button>
          ))}
          <span className="sg-states">{filter === "off" ? `${liveNow.size} live trading ${liveNow.size === 1 ? "strategy" : "strategies"} removed, ${inStudy.length - liveNow.size} of ${inStudy.length} shown` : states.map(([s, n]) => `${n} ${(STATE[s]?.label ?? s).toLowerCase()}`).join(" · ")}</span>
        </div>
        {inStudy.length === 0 ? (
          <p className="ps-foot">{study === "all" ? "No strategy trades this market." : `No strategy from ${studyLabel(study)} trades this market.`}</p>
        ) : (<>
          <RiskRankNote board={board} loaded={risk.loaded} total={risk.total} failed={risk.failed}
            scope={`against the other strategies of ${def.label}`} ids={shownKeys} />
          {study !== "all" && (
            <p className="ps-foot">{`Showing ${inStudy.length === 1 ? "the one strategy" : `the ${inStudy.length} strategies`} from ${studyLabel(study)}; each Rank is its place among all ${rows.length} strategies of this market.`}</p>
          )}
          <ScrollBox className="ps-scroll">
            <table className="ps-table sg-table" {...draw.table}>
              <BoardHead lev={lev} daysFirst={daysFirst} />
              <tbody>
                {shown.slice(0, draw.n).map(({ acct, id, b }) => {
                  const key = `${id}|${b.mkt}`;
                  const isOpen = openKey === key;
                  const addTo = addToOf(seg, b.mkt, acct?.source);
                  return (
                    // Premium Strategies (10 Dec 2026, the owner: "disable this feature, not required"): a click on a row or
                    // its name opens nothing there; a book opened from a link (initialOpen) still shows above the table.
                    // Other boards keep the click.
                    <tr key={key} className={`pd-row${isOpen ? " on" : ""}${daysFirst ? " sg-still" : ""}`}
                      onClick={daysFirst ? undefined : () => setOpenKey(isOpen ? null : key)}>
                      <BoardCells seg={seg} acct={acct} id={id} b={b} board={board} lev={lev} daysFirst={daysFirst} isOpen={isOpen}
                        onToggle={() => setOpenKey(isOpen ? null : key)} onDetails={setPnlOf} tickOn={`premium|${seg}|${locked ? study : "all"}`}
                        tags={<>
                          <DeltaLiveTag listings={deltaPicks?.get(key)} />
                          <DeltaSubDeskTags list={subTags?.book.get(key)} />
                          {pagePicks && addTo && (
                            <DeltaAddPick strategyKey={key} mkt={b.mkt} name={acct?.name} targets={addTo} pagePicks={pagePicks} />
                          )}
                        </>} />
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </ScrollBox>
          {draw.more && <p className="ps-foot" ref={draw.end}>{draw.all ? "More strategies follow as you scroll. " : `${draw.n} of ${shown.length} strategies drawn; the next ones follow as you scroll. `}<button className="ps-chip" onClick={draw.showAll}>Show all</button></p>}
          <p className="ps-foot"><DayLegend /></p>
          <p className="ps-foot">{usesFactors ? `${FACTOR_NOTE} ` : ""}{DAYS_NOTE} A strategy that trades several markets shows each market's share of its account here; its whole account is on the All accounts tab.{lev ? ` ${lev.note}` : ""}{inStudy.some((r) => at10x(r.acct?.id)) ? " The accounts that already trade at 10x show their own figures in those columns." : ""}</p>
        </>)}
      </GlassPanel>

      {pnlOf && <DayByDay target={pnlOf} onClose={closePnl} />}

      <GlassPanel title={`Open positions (${tot?.positions.length ?? 0})`}>
        {tot && tot.positions.length ? <TradeTable rows={tot.positions} open /> : <p className="ps-foot">No open position.</p>}
      </GlassPanel>

      <GlassPanel title="Latest closed trades" note={study === "all" ? "the newest 40" : `${studyLabel(study)}, among the market's newest 40`}>
        {tot && tot.recent.length ? <TradeTable rows={tot.recent} /> : (
          <p className="ps-foot">{study === "all" ? "No closed trade yet." : "None of the market's newest 40 closed trades is from this study."}</p>
        )}
        <p className="ps-foot">Today&apos;s trades are provisional until the session&apos;s bars are final; they are then sealed and never rewritten. Dollar markets are converted to rupees at the entry date&apos;s rate.</p>
      </GlassPanel>
    </div>
  );
}

/** Strategies (the paper trades) or Backtested Results; `more`: a study's own third view (its optimised versions). */
function PaperOrBacktest({ backtest, set, count, more }: { backtest: boolean; set: (on: boolean) => void; count: string;
  more?: { label: string; count: string; on: boolean; set: (on: boolean) => void } }) {
  const at = more?.on ? 2 : backtest ? 1 : 0;
  const go = (k: number) => { more?.set(k === 2); if (k < 2) set(k === 1); };
  const tab = (k: number, name: string, note: string) => (
    <button role="tab" aria-selected={at === k} className={`sg-subtab${at === k ? " on" : ""}`} onClick={() => go(k)}>
      {name}<span className="sg-count">{note}</span>
    </button>
  );
  return (
    <div className="sg-subtabs" role="tablist" aria-label="Paper trades or backtest">
      {tab(0, "Strategies", "paper trading now")}
      {tab(1, "Backtested Results", count)}
      {more && tab(2, more.label, more.count)}
    </div>
  );
}

/** NIFTY Scalps, the rounds after 100: when a round's accounts start and how they trade. */
function NsBanner({ round, start, locked, now }: NsRound & { locked: boolean; now: number }) {
  const from = istTime(Date.parse(start) / 1000);
  return (
    <div className="ps-banner pd-wait" role="status">
      <span className="ps-pill ps-pill-neutral">{now < Date.parse(start) ? "Starts" : "Since"} {from} IST</span>
      <span>{`These 20 accounts trade forward from ${from} IST on the recorded NIFTY option chain, ₹1,00,000 each, at least half of it in a trade: they buy at the ask and sell at the bid recorded right after the signal, and stop for the day at +10% or at their loss limit. Nothing before that is back-filled. A new trade shows here within about 10 minutes. They are not proven: `}{locked ? <>their results on days the search never used to choose, and their rules, are <a href={`#nifty-scalps-${round}`}>below the board</a></> : `their results on days the search never used to choose, and their rules, are in the tab “NIFTY Scalps Round ${round}”`}.</span>
    </div>
  );
}

export default function Segments({ market, summary, error, focus, lockStudy, studyTabs, deltaLive, versions }: {
  market: MarketTab; summary: Summary | null; error: string | null; focus?: SegFocus | null;
  // one study's own tab (1 Dec 2026, the gold studies): the same board, that study's strategies only, no study filter;
  // each rank stays its place among every strategy of the market
  lockStudy?: string;
  // studies' own sub-tabs inside the sub-tabs they name (6 Dec 2026, StudyTab); a board without them is as before
  studyTabs?: StudyTab[];
  // a study's own board of optimised versions, a third button beside Strategies and Backtested Results (27 Dec 2026, NnvVersions)
  versions?: { label: string; count: string; view: ReactNode; first?: string };   // first: what the Backtested Results button says here
  // "Part of Delta Live" under a strategy the Delta Exchange Live Trading module lists (7 Dec 2026): the Premium
  // Strategies page's Crypto and Gold boards set it; a board without it is as before (deltaLiveMark.tsx)
  deltaLive?: boolean;
}) {
  const deltaPicks = useDeltaPicks(market, !!deltaLive);
  // "Also on Premium Crypto / Premium Gold Desk" (9 Dec 2026): the same boards, the two sub-account desks (DeltaSubDeskTag.tsx)
  const subTags = useSubDeskTags(!!deltaLive);
  // "+ Add to Delta Live" (10 Dec 2026): the same boards, one read of the desks for every row (DeltaAddPick.tsx)
  // or, on the Premium Strategies page's Indian Market boards, "+ Add to Option Live" (1 Jan 2027)
  const optionLive = useContext(OptionLiveAdd) && market === "indian";
  const pagePicks = usePagePicks(!!deltaLive || optionLive, optionLive ? "angel" : "delta");
  const segs = MARKET_SEGS[market];
  const [sub, setSub] = useState<SegId>(focus && segs.includes(focus.seg) ? focus.seg : segs[0]);
  // The study filter holds across Indian Market's sub-tabs, so a study opened from its own tab stays shown.
  const [studyPicked, setStudy] = useState<string>(lockStudy ?? focus?.study ?? "all");
  const study = lockStudy ?? studyPicked;
  // A book opened from a link shows its trades once, on its own sub-tab; switching sub-tabs drops it.
  const [pendingBook, setPendingBook] = useState<string | null>(focus?.book ?? null);
  // The study whose own sub-tab is picked: it holds across the sub-tabs that carry it (StudyTab).
  const [inTab, setInTab] = useState<string | null>(null);
  // Options & F&O: the paper trades, or the same strategies' backtest (BacktestBoard)
  const [backtest, setBacktest] = useState(false);
  const [versOn, setVersOn] = useState(false);
  // a study tab that has a backtest of its own (StudyTab.backtest): the paper trades, or that
  const [tabBacktest, setTabBacktest] = useState(false);
  const [now, setNow] = useState(() => Date.now());
  useEffect(() => {
    const t = setInterval(() => setNow(Date.now()), 30000);
    return () => clearInterval(t);
  }, []);
  const seg = segs.includes(sub) ? sub : segs[0];
  const tabsHere = lockStudy ? [] : (studyTabs ?? []).filter((t) => t.segs.includes(seg));
  const tabOn = tabsHere.find((t) => t.study === inTab);
  const tabView = tabBacktest ? tabOn?.backtest?.view : null;
  // the sub-tabs whose strategies have a two-year backtest and ten versions each (27 Dec 2026). Crypto, Gold and Equity intraday show it on their
  // main board, not on a study's own tab; a study that came after the test has none
  const testable = seg === "in_options" || (seg in KITS && !lockStudy && !tabOn?.group && !UNTESTED.has(tabOn?.study ?? study)) ? (seg as BoardTab) : null;

  if (error && !summary) return <GlassPanel title="Paper trading"><p className="ps-foot ps-neg">Could not read the paper desk: {error}</p></GlassPanel>;
  if (!summary) return <GlassPanel title="Paper trading"><p className="ps-foot">Loading the desk…</p></GlassPanel>;
  const status = summary.status as SegStatus;
  const at = status.segments_at;
  const srcOf: Record<string, string> = {};
  summary.accounts.forEach((a) => { srcOf[a.id] = a.source; });
  // A sub-tab's count follows the study filter, so it says how many rows that sub-tab will show.
  const countIn = (s: SegId) => (study === "all" ? status.segments?.[s]?.books ?? 0
    : Object.entries(status.books ?? {}).reduce((n, [id, bs]) => n + (onStudyBoard(study, id, srcOf[id]) ? bs.filter((b) => b.segment === s).length : 0), 0));
  const deskMin = at ? Math.round((now - Date.parse(at)) / 60000) : null;
  // A study's own tab shows only the sub-tabs where that study has strategies (2 Dec 2026).
  const segsShown = lockStudy ? segs.filter((s) => s === seg || countIn(s) > 0) : segs;
  // a study tab: its count is the strategies in this sub-tab, of its study or (a group's tab) of every study in the group
  const tabButton = (label: string, on: boolean, tabs: StudyTab[]) => (
    <button key={label} role="tab" aria-selected={on} className={`sg-subtab${on ? " on" : ""}`}
      onClick={() => { setInTab(tabs[0].study); setPendingBook(null); }}>
      {label}<span className="sg-count">{Object.entries(status.books ?? {}).reduce((n, [id, bs]) => n
        + (tabs.some((t) => t.study === srcOf[id]) ? bs.filter((b) => b.segment === seg).length : 0), 0)}</span>
    </button>
  );
  return (
    <>
      {segsShown.length > 1 && (
        <div className="sg-subtabs" role="tablist">
          {segsShown.map((s) => (
            <button key={s} role="tab" aria-selected={seg === s} className={`sg-subtab${seg === s ? " on" : ""}`}
              onClick={() => { setSub(s); setPendingBook(null); }}>
              {SEG[s].label}<span className="sg-count">{countIn(s)}</span>
            </button>
          ))}
        </div>
      )}
      {at && tabsHere.length > 0 && (
        <>
          <div className="sg-subtabs sg-studytabs" role="tablist" aria-label={`${SEG[seg].label}: which strategies`}>
            <button role="tab" aria-selected={!tabOn} className={`sg-subtab${tabOn ? "" : " on"}`}
              onClick={() => { setInTab(null); setPendingBook(null); }}>
              All strategies<span className="sg-count">{status.segments?.[seg]?.books ?? 0}</span>
            </button>
            {tabsHere.filter((t) => !t.group).map((t) => tabButton(t.label, t === tabOn, [t]))}
            {[...new Set(tabsHere.flatMap((t) => t.group ?? []))].map((g) => tabButton(g, tabOn?.group === g, tabsHere.filter((t) => t.group === g)))}
          </div>
          {tabOn?.group && (
            <div className="sg-subtabs sg-studytabs sg-grouptabs" role="tablist" aria-label={tabOn.group}>
              {tabsHere.filter((t) => t.group === tabOn.group).map((t) => tabButton(t.label, t === tabOn, [t]))}
            </div>
          )}
          {tabOn?.backtest && <PaperOrBacktest backtest={tabBacktest} set={setTabBacktest} count={tabOn.backtest.count} />}
          {!tabView && tabOn?.note}
        </>
      )}
      {!at ? (
        <GlassPanel title={SEG[seg].label}>
          <p className="ps-foot">The desk has not written its market status yet. It does at the end of its next cycle (every 2 minutes for crypto and gold).</p>
        </GlassPanel>
      ) : (
        <>
          {deskMin != null && deskMin > STALE_DESK_MIN && (
            <div className="ps-banner" role="alert">
              <span className="ps-pill ps-pill-warn">Desk not updating</span>
              <span>The desk last wrote its status {ago(at, now)}. The figures below are from then; trading resumes when the desk runs again.</span>
            </div>
          )}
          {error && <p className="ps-foot ps-neg">The last refresh failed ({error}); showing the previous figures.</p>}
          {!tabView && testable && seg !== "in_options" && <PaperOrBacktest backtest={backtest} set={setBacktest} count="last 2 years" />}
          {seg === "in_options" && !(lockStudy && UNTESTED.has(lockStudy)) && <PaperOrBacktest backtest={backtest} set={setBacktest} count={versions?.first ?? "last 2 years"}
            more={versions && { label: versions.label, count: versions.count, on: versOn, set: setVersOn }} />}
          {tabView ?? (seg === "in_options" && versions && versOn ? versions.view : testable && backtest ? (
            <BacktestBoard key={seg} tab={testable} study={UNTESTED.has(tabOn?.study ?? study) ? "all" : tabOn?.study ?? study} setStudy={setStudy} locked={!!lockStudy || !!tabOn} order={STUDY_ORDER} label={studyLabel} />
          ) : (
            <SegmentView key={tabOn ? `${seg}|${tabOn.study}` : seg} seg={seg} summary={summary} now={now} study={tabOn?.study ?? study}
              setStudy={setStudy} initialOpen={pendingBook} locked={!!lockStudy || !!tabOn} deltaPicks={deltaPicks}
              subTags={subTags} pagePicks={pagePicks} />
          ))}
          {!tabView && tabOn?.below}
        </>
      )}
      <SegStyles />
    </>
  );
}

export function SegStyles() {
  return (
    <style jsx global>{`
      .sg-seg { display: flex; flex-direction: column; gap: 16px; }
      .sg-note { margin: 0; font-size: 13px; line-height: 1.6; color: var(--text-muted); max-width: 980px; }
      .sg-subtabs { display: flex; flex-wrap: wrap; gap: 8px; }
      .sg-subtab { display: inline-flex; align-items: center; gap: 8px; background: var(--canvas-soft); border: 1px solid var(--panel-border);
                   color: var(--text-muted); padding: 7px 14px; border-radius: 999px; font-size: 12.5px; font-weight: 700; cursor: pointer; }
      .sg-subtab:hover { color: var(--text); }
      .sg-subtab.on { color: var(--purple); border-color: var(--purple); background: var(--purple-dim); }
      .sg-count { font-size: 11px; font-weight: 800; padding: 1px 7px; border-radius: 999px; background: var(--panel); color: var(--text-muted);
                  border: 1px solid var(--panel-border); font-variant-numeric: tabular-nums; }
      .sg-feeds { display: grid; grid-template-columns: repeat(auto-fit, minmax(240px, 1fr)); gap: 12px; }
      .sg-feed { display: flex; flex-direction: column; gap: 5px; padding: 12px 14px; border-radius: 12px; background: var(--canvas-soft);
                 border: 1px solid var(--panel-border); min-width: 0; }
      .sg-feed-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
      .sg-feed-name { font-size: 14px; font-weight: 800; color: var(--text); }
      .sg-feed-src { font-size: 11.5px; color: var(--text-faint); line-height: 1.45; overflow-wrap: anywhere; }
      .sg-feed-nums { display: flex; flex-wrap: wrap; gap: 4px 12px; font-size: 12.5px; color: var(--text-muted); font-variant-numeric: tabular-nums; }
      .sg-feed-nums b { color: var(--text); }
      .sg-feed-why { margin: 0; font-size: 12px; line-height: 1.5; color: var(--text-muted); }
      .sg-feed-chk { font-size: 11px; color: var(--text-faint); }
      .sg-pill { display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 800; white-space: nowrap; }
      .sg-pill.live { background: var(--gain-dim); color: var(--gain); }
      .sg-pill.trade { background: var(--purple-dim); color: var(--purple); }
      .sg-pill.idle { background: var(--panel); color: var(--text-muted); border: 1px solid var(--panel-border); }
      .sg-pill.bad { background: var(--loss-dim); color: var(--loss); }
      .sg-states { align-self: center; font-size: 12px; color: var(--text-faint); }
      .sg-studies { align-items: center; }
      .sg-studytabs { padding-left: 12px; border-left: 2px solid var(--panel-border); }
      .sg-grouptabs { margin-left: 14px; }
      .sg-chiplabel { font-size: 11px; font-weight: 800; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-faint); margin-right: 2px; }
      .sg-table td { vertical-align: top; }
      .sg-table th:nth-child(2), .sg-table th:nth-child(3) { text-align: left; }
      .sg-status { text-align: left !important; white-space: normal !important; min-width: 240px; max-width: 420px; }
      .sg-why { margin-top: 4px; font-size: 11.5px; line-height: 1.45; color: var(--text-muted); }
      .sg-facts { display: flex; flex-wrap: wrap; gap: 4px 16px; margin-top: 6px; font-size: 12px; line-height: 1.45; color: var(--text-muted);
                  font-variant-numeric: tabular-nums; }
      .sg-facts b { color: var(--text); font-weight: 800; }
      .sg-open-state { display: flex; align-items: flex-start; gap: 10px; font-size: 12.5px; line-height: 1.5; color: var(--text-muted); margin-bottom: 10px; }
      .sg-book-detail { display: flex; flex-direction: column; gap: 10px; padding: 4px 0; }
      /* Premium Strategies: the row and its name open nothing, so they look like text, not a button */
      .pd-row.sg-still, .pd-name.sg-still { cursor: auto; }
      .pd-name.sg-still { display: inline-block; }
      .pd-name.sg-still:hover { color: var(--text); }
      @media (max-width: 640px) {
        .sg-status { min-width: 200px; }
      }
    `}</style>
  );
}
