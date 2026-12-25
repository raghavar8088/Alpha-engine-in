// Five slower versions of the "Triple T" scalping video on Bitcoin and Ether (the owner's table of 25 Dec 2026; backend/research/delta_bt/ttt_both.py),
// in rupees on Rs 10,00,000, after Delta's fees, slippage and funding, every result reinvested:
//   half, half10     24 Jun - 24 Dec 2026, the whole account in every trade, and ten times it; `trades` of the six months
//   month, month10   24 Nov - 24 Dec 2026; null: no new trade in it
export type TttCoin = { half: number; half10: number; month: number | null; month10: number | null; trades: number };
export type TttRow = { no: number; rule: string; BTC: TttCoin; ETH: TttCoin };
export const TTT_LIST: TttRow[] = [
  { no: 4,
    rule: "2-hour chart, buys only. Above the 20-day EMA and the month's VWAP, the price comes back to the EMA 21 and turns up in a calm market. Stop under the pullback. Out on a close below the 20-day EMA, or after 2 days.",
    BTC: { half: 152967, half10: 759516, month: null, month10: null, trades: 14 }, ETH: { half: 240143, half10: 1813181, month: 33010, month10: 330103, trades: 20 } },
  { no: 1,
    rule: "1-hour chart, buys only, not at weekends. Above the 4-hour EMA 100 and the month's VWAP, back to the EMA 9 and a turn up in a calm market, bought with a limit order at the candle's close. Stop under that candle, moved to the entry once the trade is two stops ahead. Out on a close below the 4-hour EMA 100.",
    BTC: { half: 48956, half10: -198486, month: null, month10: null, trades: 25 }, ETH: { half: 280556, half10: 2376783, month: 28473, month10: 284727, trades: 20 } },
  { no: 10,
    rule: "2-hour chart, buys only. Above the 12-hour EMA 20 and the month's VWAP, back to the EMA 21 and a turn up in a calm market, bought with a limit order at the candle's close. Stop under the pullback, at least 2 usual candles away, moved to the entry once the trade is two stops ahead. Out on a close below the 12-hour EMA 20.",
    BTC: { half: 69667, half10: -85663, month: null, month10: null, trades: 13 }, ETH: { half: 242223, half10: 1565173, month: 33706, month10: 337057, trades: 12 } },
  { no: 5,
    rule: "1-hour chart, buys and sells. Beyond the 4-hour EMA 100 and the week's VWAP, back to the EMA 21 and a turn in a calm market. Stop beyond the pullback, at least 4 usual candles away, moved to the entry once the trade is two stops ahead. Out on a close beyond the 4-hour EMA 100.",
    BTC: { half: 335151, half10: 457889, month: null, month10: null, trades: 21 }, ETH: { half: 406720, half10: 806768, month: -62705, month10: -617807, trades: 20 } },
  { no: 6,
    rule: "1-hour chart, buys only. Above the 20-day EMA and the month's VWAP, back to the EMA 21 and a turn up in a calm market. Stop under the candle. Out on a close below the 20-day EMA, or after 3 days.",
    BTC: { half: 117140, half10: 335404, month: null, month10: null, trades: 27 }, ETH: { half: 125948, half10: -9309, month: 622, month10: -41704, trades: 31 } },
];
