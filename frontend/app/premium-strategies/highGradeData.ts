// High Grade Strategies: the backtest of the ten accounts (the last finished round, 735, of a search for NSE share strategies), 1 Jan 2021 - 24 Dec 2026,
// each month with Rs 10 lakh, after 0.25% costs a side. The accounts are the desk's (premium-paper-service/high_grade.py VERSIONS), in the same order.

export type HgRow = {
  id: string; version: string;
  month: number;      // average month, %
  dec: number;        // 1-24 December 2026, %
  won: number;        // trades won, %
  trades: number;     // in the six years
  trade: number;      // average trade, %
  fall: number;       // worst fall of the account, %
  up: number;         // months in profit, of 72
  random: number;     // average month when the shares are taken in a random order instead of the account's own ranking, %
};
export const HG_MONTHS = 72;
export const HG_ROWS: HgRow[] = [
  { id: "HG-01", version: "MX30B-R735-116", month: 72.9, dec: 105.2, won: 94.2, trades: 325, trade: 12.9, fall: -13.3, up: 71, random: 70.2 },
  { id: "HG-02", version: "MX54B-R735-102", month: 72.8, dec: 105.2, won: 94.4, trades: 321, trade: 13.0, fall: -13.3, up: 71, random: 70.1 },
  { id: "HG-03", version: "MX24B-R733-001", month: 72.8, dec: 105.2, won: 94.1, trades: 322, trade: 13.0, fall: -13.3, up: 71, random: 70.1 },
  { id: "HG-04", version: "MX35B-R735-084", month: 72.4, dec: 103.6, won: 93.5, trades: 324, trade: 12.9, fall: -13.3, up: 71, random: 70.2 },
  { id: "HG-05", version: "MX47B-R735-117", month: 72.2, dec: 105.2, won: 93.3, trades: 328, trade: 12.7, fall: -13.3, up: 71, random: 69.6 },
  { id: "HG-06", version: "MX61B-R735-012", month: 71.8, dec: 55.3, won: 93.8, trades: 321, trade: 12.9, fall: -13.3, up: 71, random: 68.6 },
  { id: "HG-07", version: "MX42B-R735-082", month: 71.6, dec: 99.9, won: 93.9, trades: 314, trade: 13.3, fall: -13.3, up: 72, random: 68.8 },
  { id: "HG-08", version: "MX61-R735-076", month: 71.5, dec: 55.3, won: 92.4, trades: 343, trade: 12.2, fall: -13.3, up: 72, random: 68.1 },
  { id: "HG-09", version: "MX17B-R732-326", month: 71.4, dec: 105.2, won: 94.0, trades: 316, trade: 13.1, fall: -13.3, up: 71, random: 68.7 },
  { id: "HG-10", version: "MX29B-R735-488", month: 71.4, dec: 49.6, won: 94.3, trades: 318, trade: 12.9, fall: -13.3, up: 71, random: 68.3 },
];

/** The same way of choosing, tried on years it had not seen: 2018 with ten accounts of round 725, the others with twenty accounts chosen only on the
 *  years before. Average of the accounts, and NIFTY 50 in the same year. */
export const HG_UNSEEN: { year: string; accounts: number; made: number; up: number; nifty: number }[] = [
  { year: "2018", accounts: 10, made: 0.4, up: 5, nifty: 3.2 },
  { year: "2023", accounts: 20, made: 10.7, up: 9, nifty: 20.0 },
  { year: "2024", accounts: 20, made: -24.7, up: 4, nifty: 8.8 },
  { year: "2025", accounts: 20, made: -30.0, up: 3, nifty: 10.5 },
  { year: "2026 (to 24 Dec)", accounts: 20, made: -32.0, up: 2, nifty: -3.2 },
];
