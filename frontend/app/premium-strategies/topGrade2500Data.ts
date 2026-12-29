// Top Grade 20 Strategies of 2,500 Rounds: NIFTY 50 Option Buying (29 Dec 2026, the owner's ask): the 20 highest-return versions of round 2,500 of the
// NIFTY option search. Made by a program from the search's saved results; the paper accounts play exactly these rules
// (premium-paper-service/top_grade_2500_job/rules20.py). Priced on real 1-minute candles of NIFTY's weekly options, Angel One's charges and half a usual bid/ask
// gap included; ₹10,00,000 at the start, the whole account in every trade (share: less), the profit reinvested.
//   same    the account of the top 20 of round 2,000 (Top Graded Strategies) that plays the very same rule; null: a new version, found in rounds 2,001 to 2,500
//   two     the two years they were chosen on, 24 Dec 2024 - 24 Dec 2026: return %, worst fall %, trades, trades won, average month %
//   unseen  3 Aug 2020 - 23 Dec 2024, which the search had never seen: return %, trades, trades won, return % of 2020 (from August), 2021, 2022, 2023, 2024;
//           null: this version was never tried there
//   signal, buys, share (% of the account in a trade), sells, time, needs (all three must hold): the rules in words
export interface R25Row {
  id: string; name: string; same: string | null;
  two: { ret: number; fall: number; trades: number; won: number; avgMonth: number };
  unseen: { ret: number; trades: number; won: number; years: number[] } | null;
  signal: string; buys: string; share: number; sells: string; time: string; needs: string[];
}

/** How many versions the search tried. */
export const R25_VERSIONS = 75000060;

export const R25_LIST: R25Row[] = [
  {
    id: "R2500-01", name: "Supertrend + RSI 50 + ADX 20, 1:2", same: "TGR-01",
    two: { ret: 328061.019, fall: 37.918, trades: 204, won: 115, avgMonth: 64.3 }, unseen: { ret: -99.886, trades: 53, won: 22, years: [-99.7, -56.1, 0.0, 0.0, 0.0] },
    signal: "Supertrend (10, 2.5) on 5-minute NIFTY candles points up with RSI (14) above 50 and ADX (14) at 15 or more: a call. The mirror image: a put.",
    buys: "1 strike in the money", share: 100,
    sells: "NIFTY moves 0.7% against the trade, or the option gains 100 points, or after 150 minutes; 15:10 at the latest",
    time: "9:20 to 13:30, one trade a day; on expiry day and the two days before it",
    needs: ["India VIX not more than 2.4% below yesterday’s close", "NIFTY’s futures premium has not just jumped in the trade’s direction", "Open interest of the last 30 minutes not already strongly on the trade’s side"],
  },
  {
    id: "R2500-02", name: "Opening scalp, out by 9:30", same: "TGR-02",
    two: { ret: 309192.7, fall: 48.958, trades: 120, won: 66, avgMonth: 84.8 }, unseen: { ret: -99.797, trades: 18, won: 9, years: [-99.8, 0.0, 0.0, 0.0, 0.0] },
    signal: "The first 1-minute close below the low of 9:15–9:20 (by 0.02%): a put. Puts only.",
    buys: "The put with a price nearest to ₹100", share: 100,
    sells: "NIFTY moves 0.5% against the trade or 1.5% with it; once the put is up 75%, a stop 25% below its best price; or a close above the opening range; 15:25 at the latest",
    time: "9:21 to 9:46, one trade a day; not on the day before expiry",
    needs: ["Open interest of the day not strongly on one side", "NIFTY not too close to its 50-candle average", "NIFTY moved less than 3% in the last 5 days"],
  },
  {
    id: "R2500-03", name: "Break of the 10:00–10:15 candle", same: "TGR-03",
    two: { ret: 276167.727, fall: 40.136, trades: 176, won: 78, avgMonth: 67.3 }, unseen: { ret: -99.9, trades: 29, won: 8, years: [-99.9, -5.3, 1181.0, -92.2, 0.0] },
    signal: "A 5-minute close above the high of 10:30–10:50: a call. Below its low: a put.",
    buys: "At the money", share: 100,
    sells: "NIFTY moves 0.4% against the trade, or the option gains 100 points; once it is up 50%, the stop goes to the buying price; 15:25 at the latest",
    time: "10:55 to 12:00, up to two trades a day; on expiry day and the two days before it",
    needs: ["The day not much wilder than the option prices expected", "Put/call open interest steady for 30 minutes", "Bank Nifty not pulling the other way"],
  },
  {
    id: "R2500-04", name: "EMA 9/20 pull-back after the 9:15–9:45 range breaks", same: "TGR-04",
    two: { ret: 270887.296, fall: 44.7, trades: 308, won: 126, avgMonth: 54.5 }, unseen: { ret: -99.9, trades: 98, won: 31, years: [-88.8, -99.1, 0.0, 0.0, 0.0] },
    signal: "On 15-minute candles the EMA 9 is below the EMA 20, the price comes back up to them and a red candle closes below both again: a put. Puts only.",
    buys: "1 strike in the money", share: 100,
    sells: "A stop of 50 points that follows the best price, a target of 100 points; once the put is up 20%, the stop is at least the buying price; 15:15 at the latest",
    time: "9:30 to 15:00, up to three trades a day; every day",
    needs: ["NIFTY’s futures premium has not just jumped against the trade", "The day opened with at least a small gap", "NIFTY is in the lower half of the day’s range"],
  },
  {
    id: "R2500-05", name: "MACD with RSI, 5-min", same: "TGR-05",
    two: { ret: 256797.483, fall: 46.451, trades: 177, won: 100, avgMonth: 88.4 }, unseen: { ret: -99.707, trades: 52, won: 20, years: [345.0, -99.9, 0.0, 58.2, -35.3] },
    signal: "MACD (5, 35, 5) on 5-minute candles crosses above its signal line while above zero: a call. The mirror image: a put.",
    buys: "1 strike in the money", share: 100,
    sells: "NIFTY moves 0.7% against the trade or 1.4% with it; once the option is up 50%, the stop goes to the buying price; after 4 hours; 15:15 at the latest",
    time: "10:20 to 14:30, one trade a day; every day",
    needs: ["Money going into calls and puts about even for 15 minutes", "Open interest of the last 30 minutes leaning to one side", "RSI (15-minute) not against the trade"],
  },
  {
    id: "R2500-06", name: "Expiry day after 12:00, price gap touch", same: "TGR-06",
    two: { ret: 255554.394, fall: 45.691, trades: 171, won: 69, avgMonth: 66.3 }, unseen: { ret: -99.9, trades: 29, won: 4, years: [-99.9, 0.0, 0.0, 0.0, 0.0] },
    signal: "Three 3-minute candles leave a price gap and the price comes back to touch it: a call above a gap that was left on the way up, a put below one left on the way down.",
    buys: "The option with a price nearest to ₹62", share: 100,
    sells: "A stop 35% below the buying price, a target of 100 points; once it is up 50% the stop goes to the buying price, once it has doubled 20% below its best price; after 2 hours; 15:25 at the latest",
    time: "11:18 to 15:00, up to two trades a day; only on expiry day",
    needs: ["NIFTY not far on the wrong side of its 200-candle average", "The last hour not against the trade", "NIFTY moved in the last 30 minutes"],
  },
  {
    id: "R2500-07", name: "Return to the candle where the move began", same: "TGR-07",
    two: { ret: 252543.976, fall: 43.697, trades: 292, won: 93, avgMonth: 79.6 }, unseen: { ret: -99.9, trades: 47, won: 7, years: [-99.7, -30.8, -4.0, -40.9, 0.0] },
    signal: "NIFTY closes above its last swing high on 5-minute candles, then comes back to the candle where that move began: a call. The mirror image: a put.",
    buys: "At the money", share: 100,
    sells: "A stop 75% below the buying price, a target 112% above it; once it is up 20% the stop goes to the buying price, once up 75% it follows 25% below the best price; 15:25 at the latest",
    time: "9:20 to 11:30, one trade a day; every day",
    needs: ["At least about as many options traded as usual at that time", "NIFTY’s last 5 days went the other way", "NIFTY not far on the wrong side of the day’s average"],
  },
  {
    id: "R2500-08", name: "Break of the 9:35–9:45 range", same: "TGR-08",
    two: { ret: 243739.454, fall: 45.994, trades: 181, won: 85, avgMonth: 77.8 }, unseen: { ret: -99.9, trades: 120, won: 41, years: [-40.5, -99.6, -51.1, 7.5, -22.4] },
    signal: "A 1-minute close above the high of 9:35–9:45: a call. Calls only.",
    buys: "At the money", share: 75,
    sells: "A stop of 50 points and from the start never more than half below the best price, a target of 125 points; once it is up 75%, the stop is at least the buying price; or a close below the range; 15:25 at the latest",
    time: "9:46 to 15:01, one trade a day; every day",
    needs: ["The last 15 minutes moved at least two thirds as far as the last hour", "Bank Nifty not pulling the other way", "RSI (15-minute) not exactly in the middle"],
  },
  {
    id: "R2500-09", name: "Break of the option's first-candle low, protected selling", same: "TGR-09",
    two: { ret: 238337.698, fall: 49.791, trades: 506, won: 206, avgMonth: 52.1 }, unseen: { ret: -99.586, trades: 940, won: 290, years: [-16.8, -77.9, 1022.1, -98.7, -84.2] },
    signal: "The call that was at the money at the open closes below the low of its own first 5 minutes: a put is bought. The same with the put: a call is bought.",
    buys: "1 strike in the money", share: 100,
    sells: "NIFTY moves 0.05% against the trade, or the option doubles; from the start a stop 40% below its best price; after 30 minutes; 11:00 at the latest",
    time: "9:25 to 10:45, up to ten trades a day; not on the day before expiry",
    needs: ["The day moves at least about as much as the option prices expected", "India VIX not more than 5.6% above yesterday’s close", "NIFTY moved less than 3% in the last 5 days"],
  },
  {
    id: "R2500-10", name: "Stop hunt of the last 60 minutes", same: "TGR-10",
    two: { ret: 227512.365, fall: 48.339, trades: 357, won: 173, avgMonth: 75.4 }, unseen: { ret: -99.702, trades: 66, won: 22, years: [-99.4, -66.2, 0.0, 0.0, 45.0] },
    signal: "A 5-minute candle runs above the high of the last full hour (counted from 9:15) and closes back below it: a put. The mirror image at the hour’s low: a call.",
    buys: "1 strike in the money", share: 100,
    sells: "A stop 60% below the buying price, a target 180% above it; from the start a stop 40% below the best price; once it has doubled, the stop is at least the buying price; after 2 hours; 15:15 at the latest",
    time: "10:20 to 14:45, up to three trades a day; every day",
    needs: ["Yesterday’s range about as wide as usual or wider", "A trend of some strength (15-minute ADX above 18)", "The last 30 minutes about as wide as expected or wider"],
  },
  {
    id: "R2500-11", name: "Expiry day Rs 50 options at 9:20, buy after +20%", same: "TGR-11",
    two: { ret: 227144.334, fall: 48.789, trades: 154, won: 88, avgMonth: 70.6 }, unseen: { ret: -99.569, trades: 331, won: 133, years: [-47.9, -88.3, -16.5, -53.4, -81.8] },
    signal: "At 9:21 it notes the call and the put with a price nearest to ₹40. When that call closes a minute 30% higher: a call. When that put does: a put.",
    buys: "1 strike in the money", share: 100,
    sells: "NIFTY moves 0.15% against the trade, counted from its best point since the entry, or the option gains 75%; once it is up 50%, the stop goes to the buying price; or the other option is up 30% too; after 45 minutes; 10:30 at the latest",
    time: "9:22 to 10:16, one trade a day; on expiry day and the two days before it",
    needs: ["Bank Nifty not pulling strongly the other way today", "NIFTY moved less than 3% in the last 5 days", "NIFTY not yet far from the day’s opening price"],
  },
  {
    id: "R2500-12", name: "NIFTY crosses its day average (5-min)", same: null,
    two: { ret: 224819.052, fall: 40.602, trades: 163, won: 79, avgMonth: 65.8 }, unseen: null,
    signal: "A 1-minute close above the average price of the day so far, after being below it: a put, so against the signal. The other way round: a call.",
    buys: "At the money", share: 100,
    sells: "A stop of 50 points, a target of 75 points; once the option is up 50%, the stop goes to the buying price; after 4 hours; 14:00 at the latest",
    time: "9:21 to 13:59, one trade a day; every day",
    needs: ["India VIX not more than 9% below its 20-day average", "Open interest of the last 15 minutes leaning to one side", "Before a put NIFTY is already well above yesterday’s close, before a call well below it (two thirds of the move the option prices expect for a day)"],
  },
  {
    id: "R2500-13", name: "Supertrend 20,2 + MACD near VWAP", same: "TGR-12",
    two: { ret: 223975.513, fall: 33.414, trades: 120, won: 48, avgMonth: 54.5 }, unseen: { ret: -99.703, trades: 73, won: 14, years: [-98.8, -72.9, 0.0, -8.8, -2.4] },
    signal: "On 5-minute candles Supertrend (20, 1.5) has just turned up and MACD (12, 26, 9) has just crossed above its signal line, both within the last three candles, with NIFTY within 30 points of the day’s average price: a call. The mirror image: a put.",
    buys: "1 strike in the money", share: 100,
    sells: "NIFTY moves 0.7% against the trade or 0.875% with it; from the start a stop 50% below the option’s best price; once it is up 20%, the stop is at least the buying price; 15:15 at the latest",
    time: "9:20 to 15:00, one trade a day; on expiry day and the two days before it",
    needs: ["Open interest of the day not clearly against the trade", "NIFTY’s last 5 days went the other way", "NIFTY has moved at least a little from the day’s opening price"],
  },
  {
    id: "R2500-14", name: "Supertrend 10,3 flips (5-min)", same: "TGR-13",
    two: { ret: 208847.995, fall: 44.885, trades: 203, won: 118, avgMonth: 58.0 }, unseen: { ret: -99.788, trades: 231, won: 106, years: [-78.0, -78.9, -95.4, 0.0, 0.0] },
    signal: "Supertrend (14, 3) on 5-minute NIFTY candles turns up: a call. It turns down: a put.",
    buys: "At the money", share: 50,
    sells: "A stop of 80 points that follows the best price, a target of 50 points; or Supertrend turns back; after 4 hours; 15:15 at the latest",
    time: "9:30 to 13:30, one trade a day; every day",
    needs: ["Put/call open interest not clearly against the trade", "Yesterday’s close not more than 1.25% past the 20-day average in the trade’s direction", "Yesterday’s close at least 0.27% away from the 20-day average"],
  },
  {
    id: "R2500-15", name: "14:55 candle broken, out 15:15", same: "TGR-14",
    two: { ret: 204690.088, fall: 48.06, trades: 384, won: 158, avgMonth: 63.6 }, unseen: { ret: -99.872, trades: 63, won: 13, years: [-99.9, 0.0, 0.0, 0.0, 0.0] },
    signal: "A 5-minute close above the high of 10:30–10:40 (by 0.02%): a call. Below its low (by 0.02%): a put.",
    buys: "The option with a price nearest to ₹80", share: 100,
    sells: "NIFTY moves 0.7% against the trade or 0.875% with it; once the option is up 60 points, a stop 30 points below its best price; once it has doubled, the stop is at least the buying price; or a close beyond the other side of that range; 15:25 at the latest",
    time: "10:50 to 13:30, up to ten trades a day; every day",
    needs: ["The volatility in the option prices not more than 3% lower than an hour ago", "No sudden jump in option trading (the last 5 minutes at most 1.3 times the pace of the half hour before)", "NIFTY not far from the day’s average price"],
  },
  {
    id: "R2500-16", name: "New high or low of the last 60 minutes", same: "TGR-15",
    two: { ret: 200376.678, fall: 38.601, trades: 149, won: 96, avgMonth: 96.5 }, unseen: { ret: -99.892, trades: 69, won: 34, years: [127.1, -100.0, 73.4, -44.6, 0.0] },
    signal: "A 5-minute close above the highest price of the 30 minutes before that candle: a call. Below their lowest price: a put. The same side counts again only after the other side came.",
    buys: "At the money", share: 100,
    sells: "A stop of 80 points, or NIFTY moves 0.5% with the trade; once the option is up 50%, a stop 25% below its best price; 14:30 at the latest",
    time: "9:50 to 12:00, up to two trades a day; every day",
    needs: ["NIFTY not too close to its 200-candle average", "Yesterday’s close within 0.87% of the 20-day average", "NIFTY has moved away from the day’s opening price"],
  },
  {
    id: "R2500-17", name: "DD Nifty 3-min: Supertrend + RSI 70 + pivot + Bollinger", same: "TGR-16",
    two: { ret: 199871.862, fall: 49.45, trades: 267, won: 142, avgMonth: 47.3 }, unseen: { ret: 141.781, trades: 599, won: 263, years: [27.3, -57.4, -79.8, 3236.7, -34.0] },
    signal: "On 3-minute candles Supertrend (10, 2) points up, RSI (14) is above 60 and NIFTY closes above the first pivot resistance (R1) of yesterday’s prices: a call. The mirror image (RSI below 40, a close below the support S1): a put.",
    buys: "1 strike in the money", share: 100,
    sells: "A stop 15% below the buying price, or NIFTY moves 0.3% with the trade; once the option is up 20%, the stop is at least the buying price and follows 20% below the best price; after 3 hours; 14:15 at the latest",
    time: "9:18 to 12:30, one trade a day; every day",
    needs: ["India VIX not more than 4.2% below yesterday’s close", "Put/call open interest not already clearly on the trade’s side", "RSI (5-minute) not far on the wrong side"],
  },
  {
    id: "R2500-18", name: "MACD cross (15-min)", same: null,
    two: { ret: 190536.485, fall: 39.56, trades: 186, won: 101, avgMonth: 88.7 }, unseen: null,
    signal: "MACD (12, 26, 9) on 15-minute NIFTY candles crosses above its signal line: a put, so against the signal. It crosses below: a call.",
    buys: "At the money", share: 100,
    sells: "NIFTY moves 0.4% against the trade, counted from its best point since the entry, or the option gains 80 points; once it has doubled, the stop is at least the buying price; after 3 hours; 15:25 at the latest",
    time: "9:45 to 14:00, up to two trades a day; every day",
    needs: ["RSI (5-minute) not at an extreme (between 28 and 72)", "NIFTY moved at least 0.2% in the last 5 days", "Yesterday’s close at least 1.25% away from the 20-day average"],
  },
  {
    id: "R2500-19", name: "First 5-min candle with a body over 0.08%", same: "TGR-17",
    two: { ret: 188209.639, fall: 41.302, trades: 136, won: 76, avgMonth: 40.0 }, unseen: { ret: -97.542, trades: 205, won: 94, years: [10.8, 21.8, -13.0, -87.4, -83.4] },
    signal: "The first 5-minute candle (9:15 to 9:20) closes at least 0.08% above its opening price: a call. At least 0.08% below it: a put.",
    buys: "At the money", share: 75,
    sells: "A stop 50% below the buying price, a target 150% above it; once the option is up 20%, the stop goes to the buying price; once it is up 40 points, it follows 20 points below the best price; 15:10 at the latest",
    time: "Only at 9:20, so one trade a day at most; every day",
    needs: ["No strong trend yet (15-minute ADX below 27)", "The day so far moves a little more than the option prices expected (1.07 times or more)", "NIFTY moved less than 2.2% in the last 5 days"],
  },
  {
    id: "R2500-20", name: "10-min close beyond the pivot, 1:2", same: null,
    two: { ret: 186867.947, fall: 49.748, trades: 152, won: 45, avgMonth: 69.6 }, unseen: null,
    signal: "NIFTY comes down to the day’s pivot (the average of yesterday’s high, low and close) and a 10-minute candle closes above it again: a call. It comes up to the pivot and a 10-minute candle closes below it again: a put.",
    buys: "At the money", share: 100,
    sells: "NIFTY moves 0.05% against the trade, or the option gains 300%; from the start a stop 40% below the option’s best price; once it is up 75%, the stop is at least the buying price; 15:10 at the latest",
    time: "9:25 to 11:25, up to three trades a day; not on expiry day",
    needs: ["At least 69% as many options traded as usual at that time", "India VIX not more than 2.4% below yesterday’s close", "Open interest of the day not strongly against the trade"],
  },
];
