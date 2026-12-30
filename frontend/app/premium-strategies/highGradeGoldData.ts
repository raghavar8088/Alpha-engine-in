// High Grade Gold Strategies (26 Dec 2026, the owner: "add these 10 strategies for the paper trading in the Premium Strategies module, name this set of
// strategies as the High Grade Gold Strategies"): the ten best accounts of round 1,480 of a gold swing search. Desk source high_grade_gold
// (premium-paper-service/high_grade_gold.py). HGG-11 to HGG-20 are places 11 to 20 of the same round (29 Dec 2026, the owner: "also add these 20 strategies
// for the paper trading in the Premium Strategies module"; high_grade_gold_more.py). HGG-21 to HGG-40 are the twenty best of round 2,405 of the same search
// (30 Dec 2026, the owner: "now put the 2405 rounds top 20 strategies for paper trading in the premium strategy module"; high_grade_gold_r2405.py).
// HGG-41 to HGG-60 are the twenty best of round 2,550 (30 Dec 2026, the owner: "put this round top 20 strategies to paper trading in the premium strategies
// module"; high_grade_gold_r2550.py); three of them are the same accounts as earlier ones.
export const HGG = "high_grade_gold";
/** When they start on the desk (premium-paper-service settings.HGG_START_T): the opening of gold's next session, Mon 28 Dec 04:30 IST. Keep the two in
 *  step; nothing before it is back-filled. */
export const HGG_START = "2026-12-27T23:00:00Z";
/** The same for HGG-11 to HGG-20 (settings.HGG_MORE_START_T). */
export const HGG_MORE_START = "2026-12-29T16:30:00Z";
/** The same for HGG-21 to HGG-40 (settings.HGG_R2405_START_T). */
export const HGG_R2405_START = "2026-12-29T20:30:00Z";
/** The same for HGG-41 to HGG-60 (settings.HGG_R2550_START_T). */
export const HGG_R2550_START = "2026-12-30T04:00:00Z";
/** [the account number it holds after, the start]: the last ones first. */
const HGG_STARTS: [number, string][] = [[40, HGG_R2550_START], [20, HGG_R2405_START], [10, HGG_MORE_START]];
export const hggStart = (id: string) => HGG_STARTS.find(([after]) => Number(id.slice(4)) > after)?.[1] ?? HGG_START;
/** Holding gold with the same money, %: the two years they were picked on, then 2024. */
export const HGG_GOLD = [39.0, 27.2] as const;
/** [account, the strategy that leads it, what is inside, % made 26 Dec 2024 - 24 Dec 2026 (the search's own years), % made in 2024 (not seen by the
 *  search), worst fall % in 2024, trades won in 2024, trades in 2024]. Spot gold prices, costs of 0.02% a side and 0.03% at stops, no leverage. */
export type HggRow = [string, string, string, number, number, number, number, number];
export const HGG_ROWS: HggRow[] = [
  ["HGG-01", "Breakout", "15 versions of 12 strategies (2 Breakout of the last candles, 2 Weekday and hour, 2 London breakout, 9 others)", 1838.2, -10.2, -17.0, 45, 144],
  ["HGG-02", "Ichimoku cloud", "15 versions of 11 strategies (2 Previous-day wick zones, 2 London breakout, 2 MACD, 9 others)", 1770.8, -1.6, -15.2, 58, 165],
  ["HGG-03", "DI cross with ADX", "15 versions of 11 strategies (2 Structure scalp, 2 Weekday and hour, 2 Breakout of the last candles, 9 others)", 1582.0, -3.7, -12.4, 68, 179],
  ["HGG-04", "Liquidity sweep", "12 versions of 9 strategies (2 Liquidity sweep, 2 MACD, 2 London breakout, 6 others)", 1455.9, -11.8, -16.6, 54, 178],
  ["HGG-05", "London breakout", "13 versions of 11 strategies (2 London breakout, 2 MACD, 9 others)", 1402.8, -12.8, -19.5, 50, 159],
  ["HGG-06", "Ichimoku 15-minute", "12 versions of 10 strategies (2 Inside bar breakout, 2 MACD, 8 others)", 1552.9, -14.6, -16.5, 40, 150],
  ["HGG-07", "MACD", "13 versions of 9 strategies (2 MACD, 2 Ichimoku five-check, 2 Inside bar breakout, 7 others)", 1346.4, -5.2, -10.1, 46, 157],
  ["HGG-08", "Structure scalp", "13 versions of 11 strategies (2 Structure scalp, 2 London breakout, 9 others)", 1244.7, -7.1, -18.8, 58, 149],
  ["HGG-09", "New York 5-minute range", "12 versions of 9 strategies (2 New York 5-minute range, 2 Bollinger squeeze break, 2 New York 15-minute range, 6 others)", 1324.9, -0.8, -10.3, 31, 86],
  ["HGG-10", "New York 15-minute range", "12 versions of 10 strategies (2 Weekday and hour, 2 New York 5-minute range, 8 others)", 1255.8, -13.0, -20.2, 55, 149],
  ["HGG-11", "Momentum", "13 versions of 10 strategies (2 Inside bar breakout, 2 MACD, 2 Previous-day wick zones, 7 others)", 1274.7, -7.7, -15.1, 44, 152],
  ["HGG-12", "EMA 5/8/13 cross", "11 versions of 8 strategies (2 EMA 5/8/13 cross, 2 Bollinger squeeze break, 2 1-hour MACD cross, 5 others)", 1248.5, 4.1, -8.7, 40, 141],
  ["HGG-13", "RSI dip", "11 versions of 8 strategies (2 New York 15-minute range, 2 New York 5-minute range, 2 Weekday and hour, 5 others)", 1323.1, 0.4, -8.1, 48, 128],
  ["HGG-14", "Bollinger squeeze", "16 versions of 12 strategies (2 New York 5-minute range, 2 1-hour MACD cross, 2 Previous-day wick zones, 10 others)", 1140.2, -1.1, -10.8, 30, 125],
  ["HGG-15", "London range", "12 versions of 10 strategies (2 Previous-day wick zones, 2 1-hour MACD cross, 8 others)", 1149.5, -11.5, -14.8, 24, 94],
  ["HGG-16", "15-minute range", "13 versions of 11 strategies (2 Previous-day wick zones, 2 New York 5-minute range, 9 others)", 1074.5, 10.4, -5.8, 33, 101],
  ["HGG-17", "Previous-day wick zones", "11 versions of 9 strategies (2 RSI dip, 2 New York 15-minute range, 7 others)", 1040.9, -10.4, -17.9, 27, 105],
  ["HGG-18", "1-hour MACD cross", "10 versions of 9 strategies (2 Previous-day wick zones, 8 others)", 945.7, 4.8, -10.0, 42, 124],
  ["HGG-19", "5-minute CCI", "11 versions of 10 strategies (2 Bollinger squeeze break, 9 others)", 925.0, 5.6, -6.2, 33, 134],
  ["HGG-20", "Fractal breakout", "10 versions of 8 strategies (2 DI cross with ADX, 2 Previous-day wick zones, 6 others)", 704.3, -18.8, -19.4, 31, 114],
];
/** The same columns for the twenty best of round 2,405, HGG-21 to HGG-40. */
export const HGG_ROWS_2405: HggRow[] = [
  ["HGG-21", "Breakout", "16 versions of 13 strategies (2 Breakout of the last candles, 2 London breakout, 2 Weekday and hour, 10 others)", 1921.5, -15.7, -17.7, 42, 147],
  ["HGG-22", "Ichimoku cloud", "15 versions of 11 strategies (2 Previous-day wick zones, 2 London breakout, 2 MACD, 9 others)", 1768.0, 1.4, -12.6, 59, 164],
  ["HGG-23", "DI cross with ADX", "15 versions of 11 strategies (2 Structure scalp, 2 London breakout, 2 Weekday and hour, 9 others)", 1632.4, -5.2, -12.7, 69, 185],
  ["HGG-24", "RSI dip", "13 versions of 11 strategies (2 Weekday and hour, 2 New York 15-minute range, 9 others)", 1731.1, -2.0, -10.9, 59, 155],
  ["HGG-25", "Liquidity sweep", "12 versions of 9 strategies (2 Liquidity sweep, 2 London breakout, 2 MACD, 6 others)", 1535.1, -10.6, -16.2, 55, 178],
  ["HGG-26", "London breakout", "13 versions of 11 strategies (2 London breakout, 2 MACD, 9 others)", 1583.5, -10.0, -19.7, 51, 160],
  ["HGG-27", "New York 15-minute range", "14 versions of 11 strategies (2 New York 5-minute range, 2 Weekday and hour, 2 Bollinger squeeze break, 8 others)", 1439.9, -3.9, -13.1, 60, 145],
  ["HGG-28", "Ichimoku 15-minute", "13 versions of 10 strategies (2 MACD, 2 Inside bar breakout, 2 Previous-day wick zones, 7 others)", 1652.9, -16.4, -18.3, 40, 152],
  ["HGG-29", "Structure scalp", "14 versions of 11 strategies (2 Structure scalp, 2 London breakout, 2 New York 15-minute range, 8 others)", 1341.4, -6.6, -20.2, 59, 147],
  ["HGG-30", "MACD", "14 versions of 10 strategies (2 MACD, 2 Inside bar breakout, 2 Ichimoku five-check, 8 others)", 1449.9, -7.4, -11.4, 48, 165],
  ["HGG-31", "Momentum", "13 versions of 10 strategies (2 Previous-day wick zones, 2 MACD, 2 Inside bar breakout, 7 others)", 1378.8, -6.3, -15.0, 45, 152],
  ["HGG-32", "New York 5-minute range", "12 versions of 9 strategies (2 New York 5-minute range, 2 Bollinger squeeze break, 2 New York 15-minute range, 6 others)", 1438.1, 3.0, -10.2, 34, 85],
  ["HGG-33", "Bollinger squeeze", "16 versions of 12 strategies (2 New York 5-minute range, 2 Previous-day wick zones, 2 1-hour MACD cross, 10 others)", 1281.2, -1.0, -10.9, 30, 123],
  ["HGG-34", "EMA 5/8/13 cross", "11 versions of 8 strategies (2 EMA 5/8/13 cross, 2 Bollinger squeeze break, 2 1-hour MACD cross, 5 others)", 1229.3, 1.1, -10.0, 39, 146],
  ["HGG-35", "London range", "12 versions of 10 strategies (2 Previous-day wick zones, 2 1-hour MACD cross, 8 others)", 1188.0, -10.7, -14.0, 24, 94],
  ["HGG-36", "1-hour MACD cross", "11 versions of 9 strategies (2 Previous-day wick zones, 2 RSI dip, 7 others)", 1141.2, 2.1, -10.7, 43, 124],
  ["HGG-37", "Previous-day wick zones", "11 versions of 10 strategies (2 RSI dip, 9 others)", 1143.6, -12.7, -19.0, 27, 100],
  ["HGG-38", "5-minute CCI", "15 versions of 12 strategies (2 EMA 5/8/13 cross, 2 Bollinger squeeze break, 2 Previous-day wick zones, 9 others)", 1056.0, 8.8, -5.4, 39, 143],
  ["HGG-39", "15-minute range", "13 versions of 11 strategies (2 New York 5-minute range, 2 Previous-day wick zones, 9 others)", 1078.7, 5.0, -7.3, 32, 102],
  ["HGG-40", "Fractal breakout", "10 versions of 8 strategies (2 Previous-day wick zones, 2 DI cross with ADX, 6 others)", 843.5, -16.0, -17.0, 30, 111],
];
/** The same columns for the twenty best of round 2,550, HGG-41 to HGG-60. */
export const HGG_ROWS_2550: HggRow[] = [
  ["HGG-41", "Breakout", "The same account as HGG-21: 16 versions of 13 strategies (2 Breakout of the last candles, 2 London breakout, 2 Weekday and hour, 10 others)", 1921.5, -15.7, -17.7, 42, 147],
  ["HGG-42", "Ichimoku cloud", "The same account as HGG-22: 15 versions of 11 strategies (2 Previous-day wick zones, 2 London breakout, 2 MACD, 9 others)", 1768.0, 1.4, -12.6, 59, 164],
  ["HGG-43", "DI cross with ADX", "15 versions of 11 strategies (2 Structure scalp, 2 Breakout of the last candles, 2 Weekday and hour, 9 others)", 1644.6, -4.0, -12.0, 68, 183],
  ["HGG-44", "London breakout", "14 versions of 12 strategies (2 London breakout, 2 MACD, 10 others)", 1757.0, -11.1, -15.9, 54, 176],
  ["HGG-45", "RSI dip", "13 versions of 11 strategies (2 Weekday and hour, 2 New York 15-minute range, 9 others)", 1742.0, -1.9, -10.9, 59, 155],
  ["HGG-46", "Liquidity sweep", "12 versions of 9 strategies (2 Liquidity sweep, 2 MACD, 2 London breakout, 6 others)", 1535.4, -10.6, -16.2, 55, 178],
  ["HGG-47", "Ichimoku 15-minute", "13 versions of 10 strategies (2 MACD, 2 Previous-day wick zones, 2 Inside bar breakout, 7 others)", 1694.3, -16.2, -18.2, 40, 152],
  ["HGG-48", "New York 15-minute range", "14 versions of 11 strategies (2 New York 5-minute range, 2 Weekday and hour, 2 Bollinger squeeze break, 8 others)", 1453.4, -4.1, -12.5, 63, 149],
  ["HGG-49", "Structure scalp", "13 versions of 11 strategies (2 Structure scalp, 2 London breakout, 9 others)", 1364.0, -2.7, -17.7, 60, 149],
  ["HGG-50", "MACD", "14 versions of 10 strategies (2 MACD, 2 Inside bar breakout, 2 Ichimoku five-check, 8 others)", 1450.5, -7.4, -11.4, 48, 165],
  ["HGG-51", "Momentum", "15 versions of 12 strategies (2 MACD, 2 Inside bar breakout, 2 Previous-day wick zones, 9 others)", 1380.6, -1.0, -11.7, 50, 156],
  ["HGG-52", "New York 5-minute range", "12 versions of 9 strategies (2 New York 5-minute range, 2 New York 15-minute range, 2 Bollinger squeeze break, 6 others)", 1438.4, 3.0, -10.2, 34, 85],
  ["HGG-53", "Bollinger squeeze", "17 versions of 12 strategies (2 Bollinger squeeze break, 2 Previous-day wick zones, 2 New York 5-minute range, 11 others)", 1309.2, -1.1, -11.1, 29, 123],
  ["HGG-54", "EMA 5/8/13 cross", "11 versions of 8 strategies (2 EMA 5/8/13 cross, 2 Bollinger squeeze break, 2 1-hour MACD cross, 5 others)", 1239.6, 1.1, -10.0, 39, 146],
  ["HGG-55", "London range", "The same account as HGG-35: 12 versions of 10 strategies (2 Previous-day wick zones, 2 1-hour MACD cross, 8 others)", 1188.0, -10.7, -14.0, 24, 94],
  ["HGG-56", "1-hour MACD cross", "11 versions of 9 strategies (2 Previous-day wick zones, 2 RSI dip, 7 others)", 1141.1, 2.1, -10.7, 43, 124],
  ["HGG-57", "Previous-day wick zones", "12 versions of 11 strategies (2 RSI dip, 10 others)", 1160.3, -12.6, -19.4, 29, 104],
  ["HGG-58", "5-minute CCI", "15 versions of 12 strategies (2 EMA 5/8/13 cross, 2 Bollinger squeeze break, 2 Previous-day wick zones, 9 others)", 1056.6, 8.9, -5.4, 39, 143],
  ["HGG-59", "15-minute range", "13 versions of 11 strategies (2 New York 5-minute range, 2 Previous-day wick zones, 9 others)", 1078.7, 5.0, -7.3, 32, 102],
  ["HGG-60", "Fractal breakout", "10 versions of 8 strategies (2 Previous-day wick zones, 2 DI cross with ADX, 6 others)", 843.5, -16.0, -17.0, 30, 111],
];
/** The rounds whose twenty best trade here, with the versions tried up to then (crore). */
export const HGG_ROUNDS: { round: string; crore: number; rows: HggRow[] }[] = [
  { round: "1,480", crore: 1.5, rows: HGG_ROWS },
  { round: "2,405", crore: 2.4, rows: HGG_ROWS_2405 },
  { round: "2,550", crore: 2.6, rows: HGG_ROWS_2550 },
];
