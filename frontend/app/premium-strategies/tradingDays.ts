// The market sessions a strategy has been live for, its starts, and the averages of the leaderboards (13 Nov 2026).
//
// MARKET SESSIONS (sessionDates, tradingDays) are the market's days since a strategy STARTED trading, whether or not it traded
// in them: a session counts once it has opened, if the strategy started before it closed. The rank works on them. The tables'
// "Trading days" are not these since 28 Dec 2026 (the owner: a strategy with one day box said 3): they count the days on which
// it closed a trade (tradedDays.tsx), and the daily averages divide by those. Each market keeps its own calendar:
//   NSE (Nifty, Bank Nifty, NSE stocks)  09:15-15:30 IST, weekdays minus NSE's holidays
//   US (Nasdaq 100, S&P 500, Apple)      09:30-16:00 New York time, weekdays minus the NYSE/Nasdaq full-day closures
//   gold (Delta XAUTUSD), forex          each Indian weekday: these strategies follow the gold and forex week, as tested
//   crypto (Bitcoin, Ether)              each Indian calendar day; so do the SF0451 gold versions (ALL_WEEK), which trade
//                                        Delta's XAUTUSD on weekends too
// The desk trades only bars from a book's start on, so a book that started after NSE's 15:30 close begins with the next
// session, and one that started during a US session has that session. An account on several markets counts a date once
// if any of its markets had a session on it (each from its own start); a US session counts on its New York date.
//
// STARTS mirror premium-paper-service (cycle.py _yc_start / _btc_start, segments.py _start_of, settings.py): the 11-,
// 20-channel and shortlist books from their study's start; bitcoin books of the Crypto playlist at btc_start and of
// Sniper headshot at sh_start; the first studies' other books (PAPER_STUDIES) at paper_start (an Indian date: its
// midnight). The desk publishes paper_start, btc_start, sh_start and yc2_start in its status; the 11-channel start is
// settings.PREMIUM_YC_START, and each shortlist strategy carries its own start in shortlistData. The index option
// buying Version 2 books start with their set (IV_SETS, the moment the set went on the desk) and the Indian Version 2
// books with their wave (indiaV2Starts). A study or strategy with no start here shows N/A, never the desk's first day
// (17 Dec 2026: 644 newer books were counted from 9 Nov).
//
// The figures are NET of brokerage, exchange fees, taxes and slippage, and INCLUDE open positions marked to the last bar.
// The daily averages are arithmetic (total / trading days), not compounded.
import { GSC_STARTS, GV_STARTS, IV_BATCH_OF, IV_SET_START, SL_START } from "./startsLite";
import { DX_STARTS } from "./deltaOptionsStarts";
import { HV_START } from "./histTop10Start";
import { BX5_START } from "./bx02Top5Start";
import { TH4_START } from "./th04LowStart";
import { T20_START } from "./th04Top20Start";
import { cciStart } from "./cciGoldStart";
import { g56AllWeek, g56Start } from "./gold56Start";
import { GOLD20_START, gold20AllWeek } from "./goldTop20Start";
import { TTT_START } from "./tripleTStart";
import { BYT_START } from "./btcYoutubeStart";
import { YV_START } from "./btcYoutube200Start";
import { BTG, BTG_START } from "./btcTopGradesStart";
import { BTF, BTF_START } from "./btcFutures20Start";
import { futSet } from "./btcFuturesSets";
import { HG, HG_START } from "./highGradeStart";
import { SIT, SIT_START } from "./stocksTopStart";
import { CUP, CUP_START } from "./cupidStart";
import { STRONG, STRONG_START } from "./strongest20Start";
import { MOM5, MOM5_START } from "./momentum5Start";
import { GT10_START, GT_START, gtAllWeek } from "./goldTunedStart";
import { GF10_START } from "./goldFuturesStart";
import { HGG, hggStart } from "./highGradeGoldData";
import { PR12T_START } from "./pr12TrendStart";
import { J8V_START } from "./j08VersionsStart";
import { ND186_START } from "./nd186Start";
import { DW_START } from "./dailyWinStart";
import { bovStart } from "./btcOptBest6Start";
import { BOW_START } from "./btcOptMoreStart";
import { TPO, TPO_START } from "./topPerformersStart";
import { TBO, TBO_START } from "./top50Start";
import { BO117, BO117_START } from "./round117Start";
import { BO123, BO123_START } from "./round123Start";
import { GR246, GR246_START } from "./goldOptionR246Start";
import { GR266, GR266_START } from "./goldOptionR266Start";
import { GR70, GR70_START } from "./goldOptionR70Start";
import { GOB, GOB_START } from "./goldOptionTop50Start";
import { NV_START } from "./niftyVideosStart";
import { Y592_START } from "./videos592Start";
import { TRL_START } from "./tradeRoomSellStart";
import { NSC_START } from "./niftyScalps10Start";
import { TGS, TGS_START } from "./topGradedScalpsStart";
import { nsRound } from "./nsRounds";
import { NS100, NS100_START } from "./niftyScalps100Start";
import { R25, R25_START } from "./topGrade2500Start";
import { R27, R27_START } from "./topGrade2750Start";
import { R28, R28_START } from "./topGrade2850Start";
import { R30, R30_START } from "./topGrade3000Start";
import { R40, R40_START } from "./topGrade4000Start";
import { R41, R41_START } from "./topGrade4161Start";
import { NS50, ns50Start } from "./niftyScalps50Start";
import { ROUNDS_START, roundOf } from "./niftyRoundsStart";
import { paperSet } from "./paperSets";
import { nnvStart } from "./niftyNewVideosStart";
import { IV2_STARTS } from "./indiaV2Starts";

// NSE closures on weekdays, 2026 and 2027 - a copy of shared/tradingai_shared/nse_calendar.py NSE_HOLIDAYS, the list every
// backend service reads. Add the next year's circular there and here.
const NSE_HOLIDAYS = new Set([
  "2026-01-15", "2026-01-26", "2026-03-03", "2026-03-26", "2026-03-31", "2026-04-03", "2026-04-14", "2026-05-01",
  "2026-05-28", "2026-06-26", "2026-09-14", "2026-10-02", "2026-10-20", "2026-11-10", "2026-11-24", "2026-12-25",
  "2027-01-26", "2027-03-10", "2027-03-22", "2027-03-26", "2027-04-14", "2027-04-15", "2027-04-19", "2027-05-17",
  "2027-06-16", "2027-10-29",
]);
// NYSE / Nasdaq full-day closures, 2026 and 2027 (an early close is still a trading day).
const US_HOLIDAYS = new Set([
  "2026-01-01", "2026-01-19", "2026-02-16", "2026-04-03", "2026-05-25", "2026-06-19", "2026-07-03", "2026-09-07",
  "2026-11-26", "2026-12-25",
  "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06",
  "2027-11-25", "2027-12-24",
]);
const YC_START = "2026-11-09T10:00:00Z";      // settings.PREMIUM_YC_START: the 11 YouTube channels
const GV_START = "2026-12-01T04:00:00Z";      // settings.PREMIUM_YCG2_START: Gold Version 2 (the 100-channel list)
// GV_STARTS: batch 2 (the searches): settings.YCG2B_START_T
const YG50_START = "2026-12-06T23:00:00Z";     // settings.PREMIUM_YG50_START: the YouTube 50 gold strategies
const YG100_START = "2026-12-09T23:00:00Z";    // settings.PREMIUM_YG100_START: the YouTube 100 gold strategies
// GSC_STARTS: settings.ygs_start(set): the gold scalping list, a start per set
// settings.PREMIUM_DXO_START: the YouTube option strategies on Delta (BTC and XAUT options; every day, weekends too). The
// owner's second list starts at its own time (settings.dxo_start(2)): DX_STARTS holds each strategy's, from dx_export.py.
export const DXO_START = "2026-12-10T18:00:00Z";
const GY_START = "2026-11-22T22:00:00Z";      // settings.PREMIUM_YC5_START: the gold channels 21-40
const TR_START = "2026-11-15T19:30:00Z";      // settings.PREMIUM_YC4_START: The Trade Room
// Index option buying Version 2: the list and the two searches' starts (`paperStart` in ./iv2/list, search and search3),
// then each set's own from IV_SETS.
const IV_BATCH = new Map<string, string>([
  ["list", "2026-12-02T03:45:00Z"], ["search", "2026-12-04T03:45:00Z"], ["search3", "2026-12-07T03:45:00Z"],
  ...IV_SET_START,
]);
const IV_STARTS = new Map([...IV_BATCH_OF].map(([id, batch]) => [id, IV_BATCH.get(batch)]));
// the desk's first studies, which all started with it
const PAPER_STUDIES = new Set(["vwap", "booming_bulls", "liquidity_sweep", "youtube_top20", "crypto_playlist", "sniper_headshot"]);

export type Cal = "nse" | "us" | "weekdays" | "crypto";
export type StartStatus = { paper_start?: string; btc_start?: string; sh_start?: string; yc2_start?: string };

/** The calendar a market label (as the desk shows it) trades on; null for a market this page does not know. */
export function calendarOf(market: string): Cal | null {
  const m = market.toLowerCase();
  if (/bitcoin|ether|btc|eth/.test(m)) return "crypto";
  if (/gold options/.test(m)) return "crypto";        // Delta's XAUT options trade (and expire) every day
  if (/^(nifty|bank nifty|nse)/.test(m)) return "nse";
  if (/nasdaq|s&p|apple|dow/.test(m)) return "us";
  if (/gold|silver|eur|gbp|jpy|usd/.test(m)) return "weekdays";
  return null;
}

/** Studies that trade every day of the week, whatever their market's own calendar. */
const ALL_WEEK = new Set(["sf0451_versions"]);
type DayBook = { start: string | null; market: string; source?: string; id?: string };
// the gold option buyers keep gold's own week (no weekend), although Delta's gold options trade every day
const calOf = (b: DayBook): Cal | null => b.source === GOB || b.source === GR70 || b.source === GR246 || b.source === GR266 ? "weekdays" : ((b.source && ALL_WEEK.has(b.source)) || (b.source === "gold56_versions" && g56AllWeek(b.id ?? ""))
  || (b.source === "gold_month_top20_10x" && gold20AllWeek(b.id ?? ""))
  || ((b.source === "gold_tuned_versions" || b.source === "gold_tuned_10x") && gtAllWeek(b.id ?? "")) ? "crypto" : calendarOf(b.market));

function trades(cal: Cal, iso: string): boolean {
  if (cal === "crypto") return true;
  const dow = new Date(`${iso}T00:00:00Z`).getUTCDay();
  if (dow === 0 || dow === 6) return false;
  if (cal === "nse") return !NSE_HOLIDAYS.has(iso);
  if (cal === "us") return !US_HOLIDAYS.has(iso);
  return true;
}

/** When one book (account x market) started trading, as the desk runs it; null when unknown. */
/** settings.PREMIUM_TGN_START: Top Grade NIFTY Options Strategies (/top-grade-nifty). */
export const TGN_START = "2026-12-28T03:45:00Z";
/** settings.PREMIUM_NST_START: Steady NIFTY Strategies (/steady-nifty). */
export const NST_START = "2026-12-30T03:45:00Z";

export function startOf(source: string, id: string, market: string, status: StartStatus | undefined): string | null {
  if (source === "youtube_channels11") return YC_START;
  if (source === "youtube_channels20") return status?.yc2_start ?? null;
  if (source === "youtube_shortlist") return SL_START.get(id) ?? null;
  if (source === "youtube_gold_v2") return GV_STARTS.get(id) ?? GV_START;
  if (source === "youtube_gold") return GY_START;
  if (source === "youtube_gold_50") return YG50_START;
  if (source === "youtube_gold_100") return YG100_START;
  if (source === "youtube_gold_scalp") return GSC_STARTS.get(id) || null;
  if (source === "youtube_delta_options") return DX_STARTS[id] ?? DXO_START;
  if (source === "hist_top10") return HV_START;
  if (source === "bx02_top5") return BX5_START;
  if (source === "th04_low") return TH4_START;
  if (source === "th04_top20") return T20_START;
  if (source === "sf0451_versions") return cciStart(id);
  if (source === "gold56_versions") return g56Start(id);
  if (source === "gold_month_top20_10x") return GOLD20_START;
  if (source === "triple_t") return TTT_START;
  if (source === "btc_youtube") return BYT_START;
  if (source === "btc_youtube_200") return YV_START;
  if (source === BTG) return BTG_START;
  if (source === BTF) return BTF_START;
  const fut = futSet(source);
  if (fut) return fut.start;
  if (source === HG) return HG_START;
  if (source === SIT) return SIT_START;
  if (source === CUP) return CUP_START;
  if (source === STRONG) return STRONG_START;
  if (source === MOM5) return MOM5_START;
  if (source === "gold_tuned_versions") return GT_START;
  if (source === "gold_tuned_10x") return GT10_START;
  if (source === HGG) return hggStart(id);
  if (source === "gold_futures_10x" || source === "gold_winners_10x") return GF10_START;
  if (source === "pr12_trend") return PR12T_START;
  if (source === "j08_versions") return J8V_START;
  if (source === "nd186_versions") return ND186_START;
  if (source === "dw_scalps") return DW_START;
  if (source === "btc_option_versions") return bovStart(id);
  if (source === "btc_option_web") return BOW_START;
  if (source === TPO) return TPO_START;
  if (source === TBO) return TBO_START;
  if (source === BO117) return BO117_START;
  if (source === BO123) return BO123_START;
  if (source === GOB) return GOB_START;
  if (source === GR70) return GR70_START;
  if (source === GR246) return GR246_START;
  if (source === GR266) return GR266_START;
  if (source === "nifty_videos") return NV_START;
  if (source === "yt592_videos") return Y592_START;
  if (source === "trade_room_hourly_sell") return TRL_START;
  if (source === "nifty_scalps10") return NSC_START;
  if (source === TGS) return TGS_START;
  if (nsRound(source)) return nsRound(source)!.start;
  if (source === NS100) return NS100_START;
  if (source === R25) return R25_START;
  if (source === R27) return R27_START;
  if (source === R28) return R28_START;
  if (source === R30) return R30_START;
  if (source === R40) return R40_START;
  if (source === R41) return R41_START;
  if (source === NS50) return ns50Start(id);
  if (roundOf(source)) return ROUNDS_START;
  const own = paperSet(source);
  if (own) return own.start;
  if (source === "yt200_videos") return nnvStart(id);
  if (source === "nifty_top_grade") return TGN_START;
  if (source === "nifty_steady") return NST_START;
  if (source === "nifty_top10") return "2026-12-28T03:45:00Z";      // settings.PREMIUM_R2K_START: the ten of the 2,000-round search
  if (source === "youtube_index_v2") return IV_STARTS.get(id) ?? null;
  if (source === "youtube_v2") return IV2_STARTS.get(id) ?? null;
  if (source === "youtube_traderoom") return TR_START;
  if (!PAPER_STUDIES.has(source)) return null;
  if (calendarOf(market) === "crypto") return (source === "sniper_headshot" ? status?.sh_start : status?.btc_start) ?? null;
  return status?.paper_start ?? null;
}

const HOUR = 3_600_000;
const DAY = 24 * HOUR;
const isoOf = (ms: number): string => new Date(ms).toISOString().slice(0, 10);       // an instant's UTC date
const nextDay = (iso: string): string => isoOf(Date.parse(`${iso}T00:00:00Z`) + DAY);

/** The n-th Sunday of a month (1-12) as a date. */
function nthSunday(year: number, month: number, n: number): string {
  const first = new Date(Date.UTC(year, month - 1, 1)).getUTCDay();
  return isoOf(Date.UTC(year, month - 1, 1 + ((7 - first) % 7) + 7 * (n - 1)));
}

/** Hours New York is behind UTC on a date: 4 in US daylight time (second Sunday of March to first Sunday of November), else 5. */
function nyBehind(iso: string): number {
  const y = Number(iso.slice(0, 4));
  return iso >= nthSunday(y, 3, 2) && iso < nthSunday(y, 11, 1) ? 4 : 5;
}

/** A market's session on a date as [open, close) in epoch ms; null when it does not trade that day. */
function session(cal: Cal, iso: string): [number, number] | null {
  if (!trades(cal, iso)) return null;
  const utc0 = Date.parse(`${iso}T00:00:00Z`);
  if (cal === "nse") return [utc0 + 3.75 * HOUR, utc0 + 10 * HOUR];                     // 09:15-15:30 IST
  if (cal === "us") {
    const behind = nyBehind(iso);
    return [utc0 + (9.5 + behind) * HOUR, utc0 + (16 + behind) * HOUR];                  // 09:30-16:00 New York
  }
  return [utc0 - 5.5 * HOUR, utc0 + 18.5 * HOUR];                                       // the Indian calendar day
}

/** A start as an instant; a bare date is that Indian date's midnight (the desk's paper_start). */
const startAt = (start: string): number =>
  Date.parse(/^\d{4}-\d{2}-\d{2}$/.test(start) ? `${start}T00:00:00+05:30` : start);

/** Market sessions a strategy has been live for, a date counted once across its markets. null when none of its books has
 *  started (or its market or start is unknown); 0 when it started but none of its markets has had a session since. */
export function tradingDays(books: DayBook[], now = Date.now()): number | null {
  const live = books
    .map((b) => ({ cal: calOf(b), at: b.start ? startAt(b.start) : NaN }))
    .filter((b): b is { cal: Cal; at: number } => b.cal !== null && Number.isFinite(b.at) && b.at <= now);
  if (!live.length) return null;
  // every date from the day before the first start (an Indian day begins on the previous UTC date) to the day after
  // now; the session test decides which count. The guard caps a broken start at about eleven years.
  const last = isoOf(now + DAY);
  let n = 0;
  for (let d = isoOf(Math.min(...live.map((b) => b.at)) - DAY), guard = 0; d <= last && guard < 4000; d = nextDay(d), guard++) {
    if (live.some((b) => {
      const s = session(b.cal, d);
      return s !== null && s[0] <= now && s[1] > b.at;
    })) n++;
  }
  return n;
}

/** The market sessions themselves (each date once, in order), by the same rule as tradingDays(): a session counts once it
 *  has opened, if the strategy started before it closed. [] when none of its books has started. For the risk-adjusted
 *  rank (rankEngine.ts), whose daily series has a zero for each of these days with no closed trade. */
// Strategies with the same calendar and start share one list (do not change it): 2,281 of them have a few dozen. Kept for ten seconds.
let lists = { at: 0, of: new Map<string, string[]>() };
export function sessionDates(books: DayBook[], now = Date.now()): string[] {
  const live = books
    .map((b) => ({ cal: calOf(b), at: b.start ? startAt(b.start) : NaN }))
    .filter((b): b is { cal: Cal; at: number } => b.cal !== null && Number.isFinite(b.at) && b.at <= now);
  if (!live.length) return [];
  if (Math.abs(now - lists.at) > 10_000) lists = { at: now, of: new Map() };
  const key = live.map((b) => `${b.cal}${b.at}`).join("|"), had = lists.of.get(key);
  if (had) return had;
  const last = isoOf(now + DAY);
  const out: string[] = [];
  lists.of.set(key, out);
  for (let d = isoOf(Math.min(...live.map((b) => b.at)) - DAY), guard = 0; d <= last && guard < 4000; d = nextDay(d), guard++) {
    if (live.some((b) => {
      const s = session(b.cal, d);
      return s !== null && s[0] <= now && s[1] > b.at;
    })) out.push(d);
  }
  return out;
}

/** Total return (% of capital), and the arithmetic daily averages over `days`. Null where not computable. */
export function dailyFigures(net: number | null | undefined, capital: number | null | undefined, days: number | null) {
  const ret = net != null && capital ? (net / capital) * 100 : null;
  return {
    ret,
    days,
    avgPct: ret != null && days ? ret / days : null,
    avgRs: net != null && days ? net / days : null,
  };
}

export const DAYS_NOTE =
  "Capital is the strategy's own paper account. Total return and the daily averages are after brokerage, exchange fees, " +
  "taxes and slippage, and include open positions marked to the last bar (unrealised P&L). Trading days are the days on " +
  "which the strategy closed a trade, one for each box of its Daily performance and the same number as in View all " +
  "details; market days on which it closed none are not counted. Average daily return is the total return divided by " +
  "those days, not compounded, and average daily profit the net P&L divided by them. N/A means it has not closed a " +
  "trade yet, or its capital is not known.";
