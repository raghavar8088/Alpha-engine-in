// Stocks Intraday Top 10: the backtest of the ten accounts of round 1,350 (27 Dec 2026). NSE shares, 5-minute candles, in and out within the session, no
// leverage, Rs 10,00,000 at the start with results put back in, after Angel One's charges and slippage. The accounts are the desk's (premium-paper-service/
// stocks_top.py), in the same order. Two periods: the two years the search picked them on, and 2024, which it had not seen (each with fresh money).

export type StRow = {
  id: string; lead: string; name: string;                                             // the strategy that leads the account
  two: { ret: number; fall: number; trades: number; won: number };                    // 19 December 2024 - 18 December 2026, %
  seen: { ret: number; fall: number; trades: number; won: number; double: number; late: number; months: number[] };   // 1 January - 18 December 2024, %
};
/** double: with twice the slippage; late: every entry one 5-minute candle later. */
export const ST_ROWS: StRow[] = [
  { id: "SIT-01", lead: "S05", name: "With the move after one hour", two: { ret: 34198, fall: -3.1, trades: 7034, won: 60.8 },
    seen: { ret: 98.9, fall: -22.6, trades: 408, won: 49.0, double: 47.3, late: 14.3, months: [29.6,12.2,16.6,2.4,15.0,-1.7,-1.3,3.4,8.9,-4.9,-3.0,-1.1] } },
  { id: "SIT-02", lead: "J10-04", name: "First 15-minute candle broken by the next", two: { ret: 33926, fall: -2.9, trades: 6743, won: 60.7 },
    seen: { ret: 69.4, fall: -25.9, trades: 395, won: 48.6, double: 26.1, late: 2.9, months: [26.4,2.4,12.5,9.2,3.5,-6.3,0.3,5.7,-0.2,-5.7,0.9,9.0] } },
  { id: "SIT-03", lead: "J07-02", name: "One-hour momentum", two: { ret: 33917, fall: -3.1, trades: 6486, won: 61.5 },
    seen: { ret: 167.2, fall: -22.5, trades: 398, won: 49.0, double: 97.6, late: 65.1, months: [30.6,9.9,19.2,16.2,5.7,-9.3,-2.0,-1.5,23.7,-0.4,12.4,4.7] } },
  { id: "SIT-04", lead: "EC-02", name: "First candle on double volume", two: { ret: 33846, fall: -3.1, trades: 7016, won: 59.9 },
    seen: { ret: 73.5, fall: -22.4, trades: 423, won: 48.2, double: 28.8, late: -8.2, months: [6.4,4.3,28.6,6.0,5.0,-0.7,13.0,-1.4,11.4,-13.2,7.2,-4.7] } },
  { id: "SIT-05", lead: "S09", name: "Break of yesterday's high or low", two: { ret: 33808, fall: -3.0, trades: 6511, won: 61.1 },
    seen: { ret: 71.9, fall: -16.8, trades: 373, won: 45.8, double: 28.2, late: 39.9, months: [11.0,9.3,7.0,11.4,4.5,-6.9,9.7,-3.8,11.7,-7.1,5.0,6.2] } },
  { id: "SIT-06", lead: "TW-01", name: "15-minute range breakout on volume", two: { ret: 33593, fall: -3.3, trades: 6608, won: 61.0 },
    seen: { ret: 86.8, fall: -22.4, trades: 406, won: 47.8, double: 38.8, late: 26.5, months: [19.2,-2.6,19.9,4.5,1.7,-15.6,12.5,0.4,16.5,1.3,6.6,5.4] } },
  { id: "SIT-07", lead: "S06", name: "Against the first hour's move", two: { ret: 33560, fall: -3.1, trades: 6625, won: 60.8 },
    seen: { ret: 75.7, fall: -16.8, trades: 425, won: 48.0, double: 32.8, late: 29.6, months: [24.3,2.4,5.9,8.3,-1.4,-6.3,6.4,-5.9,18.0,-2.1,11.6,0.9] } },
  { id: "SIT-08", lead: "J17-04", name: "Top mover back after a rest day", two: { ret: 33540, fall: -2.9, trades: 6567, won: 61.1 },
    seen: { ret: 94.8, fall: -22.3, trades: 406, won: 52.5, double: 45.2, late: 19.5, months: [26.1,-1.1,23.1,11.9,6.1,-14.3,12.7,-1.1,-4.8,11.1,11.4,-5.0] } },
  { id: "SIT-09", lead: "N14", name: "Stronger or weaker than NIFTY at 11:15", two: { ret: 33514, fall: -3.0, trades: 6593, won: 60.8 },
    seen: { ret: 69.1, fall: -32.4, trades: 366, won: 47.3, double: 25.7, late: -5.3, months: [38.0,1.0,11.8,14.6,5.3,-1.3,1.2,-3.6,2.7,-17.0,5.9,3.5] } },
  { id: "SIT-10", lead: "S03", name: "Against the opening gap", two: { ret: 33465, fall: -3.2, trades: 6446, won: 61.5 },
    seen: { ret: 57.0, fall: -21.0, trades: 390, won: 47.7, double: 17.8, late: 59.0, months: [15.9,10.3,4.4,8.7,-3.4,0.2,3.5,-2.3,5.0,-2.8,3.4,4.8] } },
];
