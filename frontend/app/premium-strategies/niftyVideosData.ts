// The backtest of the twelve NIFTY option strategies from YouTube videos (24 Dec 2026, the owner's ask on their table; the study in
// D:/intraday_ai_data/btc484bt, 75 strategies as the videos teach them), one lot of 65, after Angel One's charges and half a spread:
//   half   18 Jun - 17 Dec 2026, `won` of `days` days with a trade closed won;   month   18 Nov - 17 Dec 2026
//   two    23 Dec 2024 - 17 Dec 2026, `fall` its worst fall from a high;          a trade counts on the day it closed
//   real   these rules run by the paper desk's own code on the bid and ask the app recorded, 5 Oct - 23 Dec 2026
// `sells`: 0 buys only, 1 sells with stops, 2 sells without a stop, 3 sells with a bought hedge. `video`: its YouTube id.
export type NvRow = {
  id: string; sells: 0 | 1 | 2 | 3; by: string; video: string; rule: string;
  half: number; won: number; days: number; month: number; two: number; fall: number; real: number; realWon: number; realDays: number;
};
export const NV_LIST: NvRow[] = [
  { id: "NV-293-1", sells: 0, by: "Proof Not Tips", video: "c9pOra5kV6k",
    rule: "On 5-minute NIFTY candles the Supertrend (10, 3), RSI over 70 (under 30), pivot R1 (S1) and the Bollinger band all agree: up buys a call, down a put, the strike priced nearest 1% of NIFTY. Out when the Supertrend turns, or at 15:15.",
    half: 89676, won: 46, days: 88, month: 32303, two: 113375, fall: 41595, real: 79670, realWon: 21, realDays: 36 },
  { id: "NV-196-1", sells: 2, by: "Trading with Groww", video: "KMY6Lia03Lk",
    rule: "At 9:20 on the first day after an expiry it sells the at-the-money call and put, and holds both to 15:15 on the next expiry day.",
    half: 79093, won: 19, days: 26, month: 62779, two: 201353, fall: 105501, real: 13571, realWon: 9, realDays: 11 },
  { id: "NV-452-1", sells: 1, by: "StockShodh", video: "8lTkXiLUI3E",
    rule: "At 9:30 it sells the at-the-money option of the side, calls or puts, whose open interest grew more since yesterday. Stop 50%. Out at 15:00.",
    half: 50000, won: 66, days: 119, month: 22435, two: 36265, fall: 75973, real: 27014, realWon: 29, realDays: 52 },
  { id: "NV-385-1", sells: 1, by: "Kotak Neo", video: "jn3WAWcQbvg",
    rule: "At 9:20 it sells the at-the-money call and put, with a 30% stop on each. Out at 15:20.",
    half: 45635, won: 74, days: 125, month: -3717, two: 23519, fall: 91678, real: 48368, realWon: 39, realDays: 54 },
  { id: "NV-196-2", sells: 2, by: "Trading with Groww", video: "KMY6Lia03Lk",
    rule: "At 9:20 on the first day after an expiry it sells a call and a put of 0.30 delta, and holds both to 15:15 on the next expiry day.",
    half: 42722, won: 20, days: 26, month: 50632, two: 134856, fall: 91502, real: -2770, realWon: 9, realDays: 11 },
  { id: "NV-265-1", sells: 0, by: "Trading with Groww", video: "A0PszCOfm5s",
    rule: "Buys at the money on the first 1-minute close beyond the first hour's range, before 12:00, when that range is over 0.5% of NIFTY. Out on a close beyond the range's other side, or at 15:29.",
    half: 40877, won: 16, days: 37, month: 11242, two: 3767, fall: 66382, real: 13384, realWon: 10, realDays: 32 },
  { id: "NV-306-1", sells: 3, by: "StockShodh", video: "q7-px8-1lk4",
    rule: "On the expiry day and the day before, at 9:40, open interest and VWAP decide whether it sells the call, the put or both, each with an option bought 400 points further out. Stop 70%, or 50% when both are sold. Out at 15:20.",
    half: 39815, won: 34, days: 48, month: 15167, two: 2533, fall: 66699, real: 26703, realWon: 15, realDays: 19 },
  { id: "NV-196-3", sells: 3, by: "Trading with Groww", video: "KMY6Lia03Lk",
    rule: "The same as NV-196-2, with a call and a put of 0.10 delta bought as its hedge.",
    half: 35373, won: 17, days: 25, month: 16234, two: -444, fall: 60048, real: 11022, realWon: 6, realDays: 10 },
  { id: "NV-107-3", sells: 0, by: "Upsurge Club", video: "3yQu1sGcH2E",
    rule: "Buys the put nearest ₹250 when a 3-minute candle closes under the lower Bollinger band (20, 3), S1 and the Supertrend (10, 4), with RSI under 25 and ADX under 30. Stop 20%. Out when the Supertrend turns, or at 15:28.",
    half: 25836, won: 4, days: 7, month: -3161, two: 38602, fall: 11898, real: -6361, realWon: 0, realDays: 2 },
  { id: "NV-034-1", sells: 0, by: "Theta Gainers", video: "w6es4wcSZ0c",
    rule: "Buys at the money on the first 5-minute close beyond the 9:30–9:45 range. Stop at the middle of that range, target twice as far, both on NIFTY. Out at 15:15. The video teaches it on Bitcoin.",
    half: 24388, won: 48, days: 125, month: 12109, two: -61494, fall: 110111, real: 47858, realWon: 27, realDays: 54 },
  { id: "NV-237-1", sells: 0, by: "Dhan Kannada", video: "bRC_IPcuhwI",
    rule: "Buys at the money when NIFTY passes the high or low of its 10:00–10:15 candle. Stop just beyond the candle's other side, target as far. After a stop it takes the other side once, target 1.5 times as far. Out after 2 hours.",
    half: 22955, won: 83, days: 125, month: 8548, two: -125987, fall: 159971, real: 23212, realWon: 38, realDays: 54 },
  { id: "NV-287-1", sells: 0, by: "Trading Edge by PhonePe Invest", video: "9IADhg-bMSg",
    rule: "At 9:20 it picks the call and the put nearest ₹62.5 and buys each one that rises 50%. Stop 50%, target 75 points. Sold at 9:25 the next day.",
    half: 20650, won: 29, days: 62, month: -2586, two: 31488, fall: 58652, real: 13692, realWon: 17, realDays: 33 },
];
