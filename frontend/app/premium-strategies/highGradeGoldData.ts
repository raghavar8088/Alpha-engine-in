// High Grade Gold Strategies (26 Dec 2026, the owner: "add these 10 strategies for the paper trading in the Premium Strategies module, name this set of
// strategies as the High Grade Gold Strategies"): the ten best accounts of round 1,480 of a gold swing search. Desk source high_grade_gold
// (premium-paper-service/high_grade_gold.py).
export const HGG = "high_grade_gold";
/** When they start on the desk (premium-paper-service settings.HGG_START_T): the opening of gold's next session, Mon 28 Dec 04:30 IST. Keep the two in
 *  step; nothing before it is back-filled. */
export const HGG_START = "2026-12-27T23:00:00Z";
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
];
