// The twenty gold strategies that made the most at 10x in the month to 25 Dec 2026 (the owner's table of that day: "add these strategies for
// paper trading"): each trade ten times the account's first money, after Delta's fees, slippage and funding, nothing reinvested. In percent of
// the account.
//   month   25 Nov - 25 Dec 2026, 10:35 IST; `fall` its worst fall        half   the last six months ("wiped": the account was emptied)
//   long    the tests on the years before June 2026: "lost", "made", or null where there was none
//   own     where a part of `month` is a backtest (the paper book started only in December): what the desk's own paper trades of the month made
export type G20Row = {
  id: string; name: string; month: number; trades: number; fall: number; half: number | "wiped" | null; long: "lost" | "made" | null;
  own?: { pct: number | null; trades: number };
};
export const G20_LIST: G20Row[] = [
  { id: "GLD-SF0426-10X", name: "Parabolic SAR Flip, 30 minutes", month: 131, trades: 34, fall: 53, half: 147, long: "lost" },
  { id: "GLD-SF0385-10X", name: "RSI Divergence, 15 minutes", month: 102, trades: 51, fall: 31, half: null, long: null },
  { id: "GLD-XI-10-10X", name: "Smart-money liquidity sweep, 1 hour", month: 89, trades: 25, fall: 23, half: 14, long: "lost", own: { pct: 30.0, trades: 15 } },
  { id: "GLD-XP-01-10X", name: "Structure scalp, 5 minutes", month: 76, trades: 29, fall: 18, half: -4, long: "lost", own: { pct: 18.6, trades: 15 } },
  { id: "GLD-RU-07-10X", name: "RSI under 30, then a close over the Bollinger middle", month: 75, trades: 17, fall: 21, half: 72, long: "lost" },
  { id: "GLD-RU-02-10X", name: "Stochastic and MACD, 30 minutes", month: 69, trades: 35, fall: 33, half: "wiped", long: "lost" },
  { id: "GLD-SF0352-10X", name: "EMA Crossover, 5 minutes", month: 64, trades: 86, fall: 64, half: "wiped", long: "lost" },
  { id: "GLD-CP-27-10X", name: "Unicorn model", month: 62, trades: 19, fall: 8, half: 37, long: "lost" },
  { id: "GLD-CCI-R428-10X", name: "CCI breakout, 45 minutes", month: 62, trades: 3, fall: 19, half: 230, long: "made", own: { pct: null, trades: 0 } },
  { id: "GLD-SF0355-10X", name: "EMA Crossover, 45 minutes", month: 58, trades: 10, fall: 58, half: 186, long: "made" },
  { id: "GLD-CP-22-10X", name: "CISD after a liquidity sweep", month: 57, trades: 32, fall: 24, half: 16, long: "lost" },
  { id: "GLD-SF0265-10X", name: "TTM Squeeze, 5 minutes", month: 56, trades: 86, fall: 29, half: null, long: null },
  { id: "GLD-SF0117-10X", name: "Hammer / Shooting Star, 45 minutes", month: 52, trades: 48, fall: 27, half: 6, long: null },
  { id: "GLD-SF0206-10X", name: "Heikin Ashi Flip, 1 hour", month: 52, trades: 42, fall: 50, half: 34, long: "lost" },
  { id: "GLD-SF0408-10X", name: "ADX / DI Cross, 5 minutes", month: 52, trades: 99, fall: 55, half: null, long: null },
  { id: "GLD-YS-15-10X", name: "EMA 200 and RSI 50, 5 minutes", month: 50, trades: 74, fall: 39, half: "wiped", long: "lost", own: { pct: 36.0, trades: 33 } },
  { id: "GLD-SF0384-10X", name: "RSI Divergence, 5 minutes", month: 48, trades: 124, fall: 52, half: null, long: null },
  { id: "GLD-XI-03-10X", name: "EMA 10/20 cross and CCI, 15 minutes", month: 46, trades: 39, fall: 45, half: 55, long: "lost", own: { pct: -17.7, trades: 27 } },
  { id: "GLD-SF0309-10X", name: "Change of Character, 1 hour", month: 44, trades: 10, fall: 40, half: 109, long: "made" },
  { id: "GLD-CP-08-10X", name: "Flag and pole", month: 43, trades: 20, fall: 13, half: -11, long: "lost" },
];
