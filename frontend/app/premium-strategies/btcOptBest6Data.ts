// The six Bitcoin option-buying versions' backtest (24 Dec 2026, the owner's ask): the six of the study's eight steadiest versions that
// also made money in its last six months. The study: 451 option-buying strategies found on the web, 500 versions of each, on
// Delta's 1-minute BTC option prices of 19 Dec 2024 - 21 Dec 2026, after fees and an estimated bid/ask gap.
//   half, month   Rs 50,000 at 10x: each trade controls Rs 5,00,000 of bitcoin, premium paid in full, nothing reinvested (Rs 92.92 a dollar)
//   two           the study's own two years: 1% of a fixed account in premium a trade, % of that account; y1 / y2: its two years
//   real          these rules run by the paper desk's own code on the real bid and ask it recorded, 10 - 23 Dec 2026, Rs 10,00,000
export type Period = { n: number; won: number; pnl: number; fall: number };
export type BovRow = {
  id: string; name: string; rule: string; half: Period; month: Period;
  two: { pct: number; y1: number; y2: number }; real: { n: number; won: number; pnl: number; open?: number };
  src?: { at: string; url: string };                          // where the rules were published (./btcOptMoreData.ts)
};
export const BOV_TRIED = "2,25,951";
export const BOV_LIST: BovRow[] = [
  { id: "S306-V058", name: "Dual Thrust",
    rule: "The day starts at 02:30 IST. The first 15-minute close above that opening price plus a quarter of the last 4 days' range buys the call; below it minus the same buys the put. At the money, at least 12 hours to expiry. Sold on the opposite signal or after 24 hours.",
    half: { n: 101, won: 30, pnl: 133063, fall: 46414 }, month: { n: 16, won: 4, pnl: 69977, fall: 26860 },
    two: { pct: 45.5, y1: 16.3, y2: 29.2 }, real: { n: 8, won: 1, pnl: -25477 } },
  { id: "S029-V185", name: "Keltner breakout",
    rule: "A 15-minute close outside the Keltner band (EMA 9, ATR 19, 1x), only from 12:30 to 21:30 IST. 1 strike out of the money. Sold after 8 hours, or if Bitcoin moves 20%.",
    half: { n: 187, won: 67, pnl: 119801, fall: 36928 }, month: { n: 30, won: 9, pnl: 33605, fall: 23115 },
    two: { pct: 58.8, y1: 18.4, y2: 40.4 }, real: { n: 12, won: 1, pnl: -46465 } },
  { id: "S303-V493", name: "CPR breakout",
    rule: "The day's first 30-minute close beyond yesterday's central pivot range (days start 05:30 IST), when the last 15 minutes' volume is at least average. At the money. Sold at a 50% loss or after 8 hours.",
    half: { n: 158, won: 41, pnl: 53466, fall: 29174 }, month: { n: 18, won: 8, pnl: 57258, fall: 8522 },
    two: { pct: 56.0, y1: 18.7, y2: 37.3 }, real: { n: 7, won: 2, pnl: -14987 } },
  { id: "S288-V478", name: "Bollinger breakout with the trend",
    rule: "A 15-minute close outside the Bollinger band (20, 2), only from 07:30 to 15:30 IST and only on the side of the 20-day average. At the money. Sold at a 50% loss, at double the price paid, or after 8 hours.",
    half: { n: 137, won: 53, pnl: 20672, fall: 30323 }, month: { n: 27, won: 12, pnl: 3192, fall: 30323 },
    two: { pct: 37.5, y1: 19.2, y2: 18.3 }, real: { n: 12, won: 3, pnl: -22381 } },
  { id: "S189-V285", name: "Wide Keltner breakout",
    rule: "A 5-minute close outside a wide Keltner band (EMA 11, ATR 11, 3.2x). 5 strikes out of the money. Sold at double the price paid, if Bitcoin moves 0.8% against it, or after 45 minutes.",
    half: { n: 147, won: 65, pnl: 18816, fall: 9412 }, month: { n: 19, won: 10, pnl: -779, fall: 9412 },
    two: { pct: 43.9, y1: 23.0, y2: 20.9 }, real: { n: 7, won: 3, pnl: 4646 } },
  { id: "S376-V448", name: "Pivot break",
    rule: "The day's first 30-minute close beyond yesterday's pivot point (days start 05:30 IST). 2 strikes out of the money. Sold at a 50% loss or after 8 hours.",
    half: { n: 181, won: 34, pnl: 10487, fall: 30488 }, month: { n: 23, won: 5, pnl: -11681, fall: 16966 },
    two: { pct: 43.1, y1: 15.4, y2: 27.7 }, real: { n: 11, won: 2, pnl: -29086 } },
];
