// The five strategies on the Cupid share (27 Dec 2026): their rules in plain words and their backtest. The backtest is the paper accounts' own code
// (premium-paper-service/cupid_share.py) on NSE's official daily prices, adjusted for the splits and bonuses of 2024 and 2026, and for Cupid 5 on the
// exchange's 5-minute candles: fresh money of Rs 10,00,000 in each of the two periods, the whole account in one position, after costs. A position still
// held on the last day is valued at its close.

export type CupRow = { id: string; name: string; buys: string; sells: string; stop: string; rise: CupRun; before: CupRun };
/** end: the account at the end, in rupees; fall: its deepest fall from an earlier high, %; avg: the average trade, %. */
export type CupRun = { end: number; fall: number; trades: number; won: number; avg: number };

export const CUP_ROWS: CupRow[] = [
  { id: "CUP-01", name: "Above the 50-day average",
    buys: "At the next open after a close above the average of the last 50 closes.", sells: "At the next open after a close under that average.", stop: "None.",
    rise: { end: 67494498, fall: -44.2, trades: 14, won: 42.9, avg: 70.3 }, before: { end: 769329, fall: -56.5, trades: 41, won: 31.7, avg: -0.3 } },
  { id: "CUP-02", name: "Dip to the 21-day average",
    buys: "At the next open after a day that falls to the 21-day average and closes back above it, while the 50-day average is rising.",
    sells: "After 20 trading days, or the morning after a close under the 50-day average.", stop: "The low of the day that gave the signal.",
    rise: { end: 10274490, fall: -28.4, trades: 22, won: 45.5, avg: 14.1 }, before: { end: 969547, fall: -28.4, trades: 25, won: 16.0, avg: 0.3 } },
  { id: "CUP-03", name: "New 1-year high",
    buys: "At the next open after a close that is higher than every close of the last 250 sessions.", sells: "At the next open after a close under the 50-day average.", stop: "None.",
    rise: { end: 43861851, fall: -41.2, trades: 4, won: 100, avg: 181.9 }, before: { end: 1169347, fall: -37.5, trades: 2, won: 50, avg: 10.4 } },
  { id: "CUP-04", name: "Two-day panic",
    buys: "At the next open after about two days of heavy selling (RSI(2), a two-day strength number, under 10) while the share is above its 200-day average.",
    sells: "At the next open after a close above the average of the last 5 closes.", stop: "None.",
    rise: { end: 2625056, fall: -17.3, trades: 26, won: 73.1, avg: 4.1 }, before: { end: 1198648, fall: -25.9, trades: 22, won: 54.5, avg: 0.9 } },
  { id: "CUP-05", name: "First-hour breakout",
    buys: "When the price goes above the high of 09:15–10:15, before 14:00, on a day after a close above the 50-day average.", sells: "At 15:15 the same day.", stop: "The low of that first hour.",
    rise: { end: 1941780, fall: -13.7, trades: 196, won: 53.1, avg: 0.4 }, before: { end: 1175216, fall: -12.1, trades: 64, won: 53.1, avg: 0.3 } },
];
/** The two periods, and what simply holding the share made in them (bought at the first open, sold at the last close, no costs). */
export const CUP_RISE = { title: "The big rise: 1 October 2023 – 24 December 2026", share: "The share went from ₹4.14 to ₹405.35.", hold: { end: 97910628, fall: -57.9 } };
export const CUP_BEFORE = { title: "The three years before: 20 October 2020 – 29 September 2023", share: "The share went from ₹2.06 to ₹4.09. Cupid 5 could be tested only from 31 March 2022.",
  hold: { end: 1987612, fall: -42.2 } };
