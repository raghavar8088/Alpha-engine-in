// What differs between the tabs that have a Backtested Results board (BacktestBoard.tsx): Options & F&O (27 Dec 2026) and, the owner's next ask the same
// evening, Crypto, Gold and Equity intraday: where a tab's files are, how the paper trading's files are named, its dates and its words. The files of the three
// newer tabs: /bt-<tab>/, made on the owner's PC with the desk's own programs and, for the versions, with the engine the paper trading uses
// (premium-paper-service/cg_versions). Nothing here is live and nothing can place an order.
import { FUT_SETS } from "./btcFuturesSets";
import { PAPER_SETS } from "./paperSets";
import { NS_ROUNDS } from "./nsRounds";

export type BoardTab = "in_options" | "crypto" | "gold" | "in_equity";
export type Kit = {
  tab: BoardTab; dir: string; v: string;          // the files' folder, and their make (so a browser never mixes two)
  n: number;                                      // strategies in the tab
  file: (name: string) => string;                 // a paper file's name on the server
  now: number; asof: string;                      // the morning after the test's last day
  place: string;                                  // "Options & F&O"
  prices: string;                                 // what the test ran on, for the banner
  data: string; fees: string;                     // two lines of the checks in View all details
  size: string;                                   // the paragraph under the table
  start: string;                                  // when the paper trading begins
  chosen: Set<string>;                            // studies picked because they did best on these same two years
};

/** The three newer tabs share the server's folder of paper files with Options & F&O: each has its own hundred of shard numbers. */
const hundred = (b: number) => (name: string) => {
  const m = /^([ov])_(now|hist|t(\d+))$/.exec(name);
  if (!m) return `o_t${b + 99}`;                  // status
  return `${m[1]}_t${m[2] === "now" ? b + 98 : m[2] === "hist" ? b + 97 : b + Number(m[3])}`;
};

const DELTA = "Trades are priced on Delta Exchange India's own one-minute candles, after its fees, slippage and funding. ";
const OWN_SIZE = "Each account starts with the same money as its main paper account and sizes trades by the paper desk's own rules, with results put back in. A position is never above ₹10 crore: more than that would not fill at these prices. ";
const VERS = "In a version's rules R is the distance from its original's entry to its stop, so a target of 3R is three times what the trade risks. A version enters at the original's price or waits for a better one, and leaves by its own levels; when one candle touches both the stop and the target, the stop counts. ";

export const KITS: Record<BoardTab, Kit> = {
  in_options: { tab: "in_options", dir: "/fno-bt", v: "3", n: 1746, file: (x) => x, now: Date.parse("2026-12-18T06:00:00Z"), asof: "2026-12-18", place: "Options & F&O", prices: "on real option prices",
    data: "real one-minute option prices of those days; nothing here is live", fees: "Angel One's charges, taxes and the bid-ask gap are in every trade", size: "", start: "Monday 28 December 2026 at 9:15", chosen: new Set(["nifty_top_grade", "nifty_top10"]) },
  crypto: { tab: "crypto", dir: "/bt-crypto", v: "1", n: 449, file: hundred(200), now: Date.parse("2026-12-27T06:00:00Z"), asof: "2026-12-27", place: "Crypto", prices: "on Delta Exchange's own prices",
    data: "Delta Exchange's one-minute candles of those days; nothing here is live", fees: "Delta's fees, slippage and funding are in every trade",
    size: `${OWN_SIZE}${VERS}${DELTA}Options are priced on Delta's own mark prices with the bid-ask gap this desk recorded in December 2026. An option position is shown at its net price: one that was sold gains when this price falls. `, start: "28 December 2026", chosen: new Set(["hist_top10", "bx02_top5", "th04_low", "th04_top20", "btc_option_versions", "btc_option_web", "btc_youtube", "btc_top_grades", "btc_option_top_performers", "triple_t", "trade_room_hourly_sell"]) },
  gold: { tab: "gold", dir: "/bt-gold", v: "1", n: 1002, file: hundred(300), now: Date.parse("2026-12-27T06:00:00Z"), asof: "2026-12-27", place: "Gold", prices: "on spot gold's prices and, from 17 April 2026, Delta Exchange's",
    data: "one-minute gold prices of those days; nothing here is live", fees: "Delta's fees, slippage and funding are in every trade",
    size: `${OWN_SIZE}${VERS}Delta's gold contract is on record from 17 April 2026; before that the prices are spot gold's (Dukascopy), with Delta's costs. Gold options began in July 2026, so their test is that short. An option position is shown at its net price: one that was sold gains when this price falls. `, start: "28 December 2026",
    chosen: new Set(["sf0451_versions", "pr12_trend", "gold56_versions", "gold_tuned_versions", "gold_tuned_10x", "gold_month_top20_10x", "gold_futures_10x", "gold_winners_10x", "high_grade_gold"]) },
  in_equity: { tab: "in_equity", dir: "/bt-equity", v: "2", n: 192, file: hundred(100), now: Date.parse("2026-12-19T06:00:00Z"), asof: "2026-12-19", place: "Equity intraday", prices: "on NSE's five-minute prices",
    data: "real five-minute share prices of those days; nothing here is live", fees: "Angel One's charges, taxes and slippage are in every trade",
    size: `${OWN_SIZE}${VERS}Prices are NSE five-minute candles of the 200 most traded shares of each day, with Angel One's intraday charges and slippage. Positions are closed by 15:10; the few strategies that hold for days do so here too. `, start: "Monday 28 December 2026 at 9:15", chosen: new Set(["j08_versions", "stocks_intraday_top10"]) },
};

/** Studies added after the backtest was made: their tab shows the paper trades only. */
export const UNTESTED = new Set(["nifty_round1000", "nifty_round1900", "btc_youtube_200", "nifty_scalps50", "nifty_steady", "btc_futures_top20", ...FUT_SETS.map((s) => s.source)]);
UNTESTED.add("top_grade_4161");      // R41: topGrade4161Start.ts
UNTESTED.add("top_grade_4000");      // R40: topGrade4000Start.ts
UNTESTED.add("top_grade_3000");      // R30: topGrade3000Start.ts
UNTESTED.add("top_grade_2850");      // R28: topGrade2850Start.ts
UNTESTED.add("top_grade_2750");      // R27: topGrade2750Start.ts
UNTESTED.add("top_grade_2500");      // R25: topGrade2500Start.ts
for (const r of NS_ROUNDS) UNTESTED.add(r.source);      // nsRounds.ts
for (const s of PAPER_SETS) UNTESTED.add(s.source);      // paperSets.ts
UNTESTED.add("nifty_scalps100");      // NS100: niftyScalps100Start.ts
UNTESTED.add("top_graded_scalps");      // TGS: topGradedScalpsStart.ts
