"use client";

// Telegram signals: the rules of the paper trades in plain words, for the open list. The rules themselves: trades.py of the server's job.
import type { Board } from "../../lib/telegramSignals";

const WAIT: Record<Board, string> = {
  in: "An entry is waited for 8 days, for intraday and BTST calls only on the same day. Intraday closes at 3:20 PM, BTST on the next day, all others after 30 days at the latest.",
  opt: "An option is bought when its price is not more than 5% above the asked price, only on the same day. It is sold at 3:20 PM of that day, a BTST call the next day, a call for a swing or to hold on the option’s last day.",
  gold: "An entry is waited for 2 days. A trade closes after 7 days at the latest.",
  crypto: "An entry is waited for 2 days. A trade closes after 7 days at the latest.",
};
const COST: Record<Board, string> = { in: "0.25% for shares, 0.10% intraday, 0.05% for an index", opt: "1% of the money", gold: "0.06%", crypto: "0.12%" };
const ALSO: Record<Board, string> = {
  in: "Calls on futures follow the future’s own price. After a share split the trade is no longer followed.",
  opt: "Where the post names no expiry, the next one is taken. An option that had expired before its channel was added has no prices any more: that call shows no result.",
  gold: "The gold price can differ from your broker’s by a dollar or two. MCX calls are shown but not followed.",
  crypto: "Prices are those of Binance futures. The brokers’ funding fee is not counted.",
};
/** what the best third of the first half of the test made on each signal in its second half, after costs (measured 29 Dec 2026; the 300 crypto, 100 gold and 100 option channels added later: 1 and 2 Jan 2027; the crypto channels after those were never in this test) */
const LATER: Record<Board, string> = { in: "−1.06%", opt: "−1.40% (−0.84% for the 100 channels added on 1 January 2027)", gold: "−0.01% (−0.04% for the 100 channels added on 1 January 2027)", crypto: "+0.05% (−0.23% and −0.19% for the first and the second 100 channels added on 1 January 2027, −0.85% for the next 100)" };

export default function Foot({ board }: { board: Board }) {
  return (
    <div className="tgs-foot">
      <h3>How the paper trades work</h3>
      <ul>
        <li>Every signal gets its own ₹10 lakh, without leverage. The first price counted is the one after the post.</li>
        {board !== "opt" && <li>The trade enters when the price reaches the given entry. “Buy now” or no entry price: it enters at the price of that moment.</li>}
        <li>{WAIT[board]}</li>
        <li>Equal parts are sold at each target. If target and stop loss fall in the same {board === "in" ? "5 minutes" : "minute"}, the stop loss counts.</li>
        <li>Costs are taken off: {COST[board]}.</li>
        <li>{ALSO[board]}</li>
        <li>The posts are read by fixed rules. Results, adverts and news are left out, and so are calls whose prices do not fit the market. Several channels copy each other.</li>
        <li>Apart from those you added, the channels with the best past results were chosen. That is no promise: in the test, the best third of the first half made {LATER[board]} on each signal in the second half, after costs.</li>
        {board === "crypto" && <li>Most of the crypto channels added on 2 January 2027 were not chosen for their results. They were taken because they post signals with a target or a stop loss regularly and passed the checks for fraud and copies. Most of them lose money so far: look at the table before you follow one.</li>}
      </ul>
    </div>
  );
}
