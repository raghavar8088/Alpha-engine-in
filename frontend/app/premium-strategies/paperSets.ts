// Sets of strategies that were built or asked for on paper and had never got there (1 Jan 2027, the owner: "if any strategies are not added, add those also to the Premium
// Strategies module for the paper trading"). One entry a set here and one list of its rules and backtests (paperSet*.ts, loaded when its tab is opened). The
// board, the study names, the start days and the tabs all read this list: Segments.tsx, PaperDesk.tsx, tradingDays.ts, btKits.ts, ModuleTabs.tsx, PaperSet.tsx.
export type SetRow = {
  id: string; name: string;
  rule: string | [head: string, line: string][];      // in plain words; in parts when it is long
  from?: string; link?: string;                // the video or study it comes from
  net?: number; pct?: number;                  // the backtest: what ₹10,00,000 made, in ₹ and in % of it
  trades?: number; won?: number;               // and its trades, and how many of 100 made money
  fall?: number;                               // and the worst fall of the account from a high, in %
  more?: (number | null)[];                    // what it made in other spans, in % (PaperSet.more names them)
  note?: string;
};
export type PaperSet = {
  id: string; source: string;                  // the tab, and the accounts' study on the paper desk
  market: "indian" | "crypto" | "gold"; seg: "in_options" | "crypto" | "gold";
  label: string; n: number;
  start: string;                               // settings.py: nothing before it is back-filled
  how: string;                                 // one sentence on the board: what they trade and at which prices
  about: string; proof: string;                // the two lines over the rules
  priced: string; period: string; cap: string; // what the backtest priced, and when
  more?: string[];                             // heads of extra columns: what it made in other spans, in %
  rows: () => Promise<SetRow[]>;
};
export const PAPER_SETS: PaperSet[] = [
  { id: "byt75", source: "btc_youtube_more", market: "crypto", seg: "crypto", label: "Bitcoin from YouTube: the other 75", n: 75, start: "2027-01-01T11:00:00Z", how: "They trade Delta Exchange's BTCUSD perpetual with the whole account and no leverage, after Delta's fees, slippage and funding.", about: "The 75 strategies of the study of 142 Bitcoin videos that had no paper account, exactly as the videos teach them. The other 60 are in the tab “Bitcoin from YouTube”.", proof: "Nothing was tuned. Over these two years the middle one of the 75 lost 40.0% of its account.", priced: "Delta Exchange's BTCUSD perpetual, one-minute prices, after costs", period: "25 Dec 2024 – 24 Dec 2026", cap: "Costs are Delta's fees with GST, slippage and funding; the whole account is in every trade and results are put back in. The rules describe the buys; the sells are the mirror image unless a rule says “buys only” or “sells only”.", more: ["The last 6 months of it"],
    rows: () => import("./paperSetByt75").then((m) => m.ROWS) },
  { id: "b45", source: "btc_scalps_45", market: "crypto", seg: "crypto", label: "Bitcoin scalps, 45 winning days", n: 84, start: "2027-01-01T11:00:00Z", how: "They trade Delta Exchange's BTCUSD perpetual within the day, with the whole account and no leverage, after Delta's fees, slippage and funding.", about: "83 scalping strategies that won every one of the 45 days from 10 November to 24 December 2026, and one averaging bot with the same record.", proof: "The 83 were picked afterwards out of 1.54 crore tried versions because of those 45 days; random entries searched the same way got there too. On the days before those 45, all 83 lost money.", priced: "Delta Exchange's BTCUSD perpetual, one-minute prices, after costs", period: "25 Dec 2024 – 24 Dec 2026", cap: "Costs are Delta's fees with GST, slippage and funding; the whole account is in every trade and results are put back in. Earlier years: 2020, 2021, 2022, 2025 and 2026 up to 9 November one after the other (the bot: 2020 to 9 November 2026), before February 2024 on Binance's prices.", more: ["On the 45 chosen days", "On the days before", "Earlier years"],
    rows: () => import("./paperSetB45").then((m) => m.ROWS) },
  { id: "byo", source: "btc_youtube_options", market: "crypto", seg: "crypto", label: "Bitcoin options from YouTube, as taught", n: 13, start: "2027-01-01T11:00:00Z", how: "They trade Delta Exchange's Bitcoin options on its recorded quotes, as much Bitcoin as the account would buy and no leverage, after Delta's fees.", about: "The option strategies of the study of 142 Bitcoin videos, exactly as the videos teach them. Its 14th option strategy already trades as DXB-05.", proof: "Nothing was tuned. Over these two years the middle one of the 13 lost 9.1% of its account.", priced: "Delta Exchange's Bitcoin options, real one-minute prices with measured spreads, after all fees", period: "25 Dec 2024 – 24 Dec 2026", cap: "The two covered calls also hold the BTCUSD perpetual, with slippage and funding; for them a trade is one day of the whole account. What a video leaves open is said in the rule. Results are put back in.", more: ["The last 6 months alone"],
    rows: () => import("./paperSetByo").then((m) => m.ROWS) },
  { id: "nvr", source: "nifty_videos_rest", market: "indian", seg: "in_options", label: "NIFTY option videos: the last 14", n: 14, start: "2027-01-04T03:45:00Z", how: "They trade one lot (65) an order, NV-007-2 and NV-023-1 two lots, on the recorded NIFTY option quotes: bought at the ask, sold at the bid, after Angel One's charges.", about: "The strategies from YouTube videos about NIFTY options that still had no paper account. Fourteen others of that list are already in the tab “592 NIFTY videos, every strategy”, and two make the same trades as NV-088-1 and NV-090-1.", proof: "They trade as the videos teach them; nothing was tuned.", priced: "real one-minute prices of NIFTY weekly options, after half the spread and charges", period: "23 Dec 2024 – 17 Dec 2026", cap: "The lots are as in the backtest, so most trades use only a small part of the account; only NV-007-2 buys five times the size after five losses in a row, as taught (up to 35 lots). 240 of the 11,336 trades ended in a minute without a quote and were closed at a calculated price. Result and worst fall are in % of ₹10,00,000.",
    rows: () => import("./paperSetNvr").then((m) => m.ROWS) },
];
export const paperSet = (source: string | null | undefined) => PAPER_SETS.find((s) => s.source === source);
