"use client";

// Indian Market Option Live Trading > Best Backtested Strategies (20 Dec 2026, the owner's ask: "now create a module, under
// Indian Market Option Live Trading module name it as the best backtested strategies, there add this strategies and their
// backtested data, and they have to do paper trading from money by 50 k for each strategies what i mentioned in this
// images" - the 23 result tables of the 19 Dec studies). PAPER MONEY: the 63 option-BUYING strategies of those tables, each
// on its own Rs 50,000 paper account, 1 lot a trade, always on; the 3 sellers are left out. Each trades the way its backtest
// priced it, on Angel's live quotes. Its own page address, so the live module's switch never shows here.
// 22 Dec 2026, the owner's "yes, add the top 15 as paper trades only": table I, the 15 best of 500 versions of AX-03 on the last
// month, on their own signals (backend best_bt_ax03.py), on the same terms.
// 24 Dec 2026, the owner's "yes add these 10 as paper trading books": table K, the ten picks of the study of 1,953 morning ranges,
// by the same rules file, on the same terms.
// 1 Jan 2027, the owner's "even if any are like added for the paper trading but not deployed, deploy those also": table J, the 12 option-buying
// strategies of ten of the owner's YouTube videos (backend best_bt_videos.py, built 22 Dec), and table M, the 9:15-9:30 range with the stop and
// the target in each other's place (built 24 Dec), on the same terms.
// 30 Dec 2026, the owner: every paper strategy in the Premium Strategies module too, and none taken away from here: the same content is that module's
// tab Indian Market > Best Backtested Strategies (`inside`: the page's title stays off, what it says and the Refresh button stay).
// Backend: app/services/best_bt_engine.py, /api/best-bt (read only). Backtest results: lib/bestBtData.ts (generated).

import { memo, useCallback, useEffect, useMemo, useRef, useState } from "react";
import { useLastFirst } from "../../lib/lastAnswer";
import AsOfNote from "../../components/AsOfNote";
import { createPortal } from "react-dom";
import PageHeader from "../../components/PageHeader";
import GlassPanel from "../../components/GlassPanel";
import ErrorBanner from "../../components/ErrorBanner";
import { refreshing } from "../../lib/api";
import DayByDay, { type DbdTarget } from "../premium-strategies/DayByDay";
import type { DbdTrade } from "../premium-strategies/dailyPnl";
import { DayStrip, WinLossBar, dayCounts } from "../premium-strategies/dailyStrip";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "../premium-strategies/EquitySpark";
import { fetchBbClosed, fetchBbSummary, type BbBook, type BbPosition, type BbSummary } from "../../lib/bestBt";
import { BEST_BT, type BtBook } from "../../lib/bestBtData";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import type { RowPick } from "../../components/leaderboard/lbRegistry";
import LongBody from "../../components/leaderboard/LongBody";

const POLL_MS = 15_000;
const SLOW_POLL_MS = 60_000;
const GROUPS = ["M", "L", "K", "J", "I", "A", "B", "C", "D", "F", "G", "H"];
const CAP = BEST_BT.capital;
/** The days the market was open in the backtest's window: 424 (every weekday session, and the Budget-day Sunday session of
 *  1 Feb 2026; the Diwali Muhurat hour is not a session). */
const TD = BEST_BT.window.trading_days ?? 0;
const AX_N = BEST_BT.books.filter((b) => b.g === "I").length;
const RB_N = BEST_BT.books.filter((b) => b.g === "K").length;
const TP_N = BEST_BT.books.filter((b) => b.g === "L").length;
const SW_N = BEST_BT.books.filter((b) => b.g === "M").length;
const YT_N = BEST_BT.books.filter((b) => b.g === "J").length;
/** Lots a trade of a table's books. */
const lotsOf = (g: string) => (g === "L" ? "2 lots" : "1 lot");

const num = (v: number, dp = 0) => v.toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp });
const inr = (v: number | null | undefined, dp = 0) => (v == null || !Number.isFinite(v) ? "—" : `₹${num(v, dp)}`);
const sinr = (v: number | null | undefined, dp = 2) =>
  v == null || !Number.isFinite(v) ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}₹${num(Math.abs(v), dp)}`;
const sinr0 = (v: number | null | undefined) => sinr(v, 0);
/** The shared day boxes / month / equity cells call `money(n, signed)`: rupees with paise, the second argument ignored. */
const money = (v: number) => sinr(v);
const pct = (v: number | null | undefined, dp = 1) => (v == null || !Number.isFinite(v) ? "—" : `${v.toFixed(dp)}%`);
const spct = (v: number | null | undefined, dp = 2) =>
  v == null || !Number.isFinite(v) ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(dp)}%`;
const tone = (v: number | null | undefined) => (v == null ? "" : v > 0 ? "g" : v < 0 ? "l" : "");
const px = (v: number | null | undefined) => (v == null ? "—" : num(v, 2));
const IST = "Asia/Kolkata";
const hm = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleTimeString("en-IN", { timeZone: IST, hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }) : "—";
const dayTime = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString("en-IN", { timeZone: IST, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }) : "—";
const secs = (iso: string | null | undefined): number | null => {
  const t = iso ? Date.parse(iso) : NaN;
  return Number.isNaN(t) ? null : t / 1000;
};
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const monLabel = (m: string) => `${MONTHS[Number(m.slice(5, 7)) - 1]} ${m.slice(2, 4)}`;
const dayLabel = (d: string) => `${Number(d.slice(8, 10))} ${MONTHS[Number(d.slice(5, 7)) - 1]} ${d.slice(0, 4)}`;
/** A header cell SortableTables leaves alone: these tables are re-drawn by React every pass (see SortableTables.tsx). */
const NoSort = () => <span data-sort-mark="" hidden />;
/** Unseen words that tell the two halves' same-named heads apart for the page's filter bar, which names a column by its
 *  head's text (components/leaderboard/LeaderboardTools.tsx): a column filter then acts on the column it was set on. */
const Half = ({ h }: { h: "backtest" | "paper" }) => <span hidden>{` (${h})`}</span>;

/** "Trading days" on this page, 28 Dec 2026 (the owner: the days in the table must be the days it traded): the days on which
 *  the strategy closed a trade, one for each box of its Daily performance, as in Premium Strategies. The averages a day
 *  divide by these same days. */
const TRADED = "Days on which it closed a trade";

const MKT: Record<string, string> = {
  NIFTY_OPT: "NIFTY options", NIFTY: "NIFTY index signals", NIFTY_D: "NIFTY daily signals", BANKNIFTY: "Bank Nifty index signals",
};
const FAMILY: Record<string, string> = { copy: "Copy", vrun: "Version", scalp: "Scalping version", native: "Own signals" };

function marketOf(b: BtBook): string {
  if (b.source === "premium") return MKT[b.src_key.split("|")[1]] ?? b.src_key;
  if (b.source === "scalp") return "NIFTY 50 Option Scalping";
  if (b.source === "factory") return "Index Option Buying · Strategy Factory";
  return "NIFTY options";
}

/** A minute of the day as the clock shows it: 645 is 10:45. */
const clock = (m: number) => `${Math.floor(m / 60)}:${String(m % 60).padStart(2, "0")}`;

/** How the book trades on this desk, in a sentence. */
function howHere(b: BtBook): string {
  const mkt = b.source === "premium" ? b.src_key.split("|")[1] : "";
  const index = mkt === "NIFTY" || mkt === "NIFTY_D" || mkt === "BANKNIFTY";
  const who = b.source === "premium" ? `${b.src_key.split("|")[0]} (Premium paper desk)`
    : b.source === "scalp" ? `${b.src_key} (NIFTY 50 Option Scalping desk)`
      : b.source === "factory" ? `${b.src_key.replace("@", " ")} (Index Option Buying, Strategy Factory tab)` : "";
  const what = index ? "each signal buys the at-the-money call (long) or put (short), nearest expiry, the next one on an expiry day"
    : "buys the option the strategy buys";
  if (b.src_key === "SW") {
    const [from, to] = b.spec.win as [number, number];
    return `Watches NIFTY's ${clock(from)}-${clock(to)} range here, on closed 1-minute candles. When a 5-minute candle closes above it `
      + "and NIFTY opened above yesterday's close, it buys the call; below it after an opening below, the put: two strikes in the money, "
      + "nearest expiry, the next one on an expiry day. It sells when NIFTY has gone half the range's height against the entry; once "
      + "NIFTY has gone that far in its favour, when it is back at the entry; else at 15:12. One trade a day, none from 14:30.";
  }
  if (b.src_key === "YT") {
    const v = String(b.spec.video);
    const market = ["04", "19", "46", "106", "151"].includes(v);
    const watch = v === "151" ? "NIFTY's closed 1-minute candles and the option chain's open interest, read once a minute,"
      : market ? "NIFTY's closed 1-minute candles" : "the closed 1-minute candles of NIFTY and of its options";
    const fill = market ? "bought at the live offer and sold at the live bid, seconds after the minute that decides it has closed"
      : v === "127" ? "bought at the live offer; its stop and target fill at their own price, as orders resting at the exchange would"
        : "its buy level, stop and target fill at their own price, as orders resting at the exchange would; a time exit sells at the live bid";
    return `Runs the video's rules here on ${watch} from Angel: ${fill}.`
      + (v === "04" ? " One lot cannot be split: its exit price is the average of the two halves." : "")
      + (b.spec.overnight ? " The only book of this table that holds overnight." : "");
  }
  if (b.src_key === "AX-03") {
    const itm = b.spec.strike === 1 ? "one strike in the money" : "at the money";
    const confirm = Array.isArray(b.spec.kind) && b.spec.kind[0] === "confirm";
    return "Runs AX-03's rules with this version's changes here, on NIFTY's closed 1-minute candles from Angel: once the minute "
      + (confirm ? "that closed the candle outside the range is over" : "that broke the range is over")
      + `, it buys the call (up) or put (down) ${itm}, nearest expiry, the next one on an expiry day. One trade a day, sold by `
      + `${b.spec.off === 780 ? "13:00" : b.spec.off === 870 ? "14:30" : "15:12"}.`;
  }
  if (b.src_key === "RB") {
    const [from, to] = b.spec.win as [number, number];
    const until = typeof b.spec.until === "number" ? b.spec.until : 870;
    const confirm = Array.isArray(b.spec.kind) && b.spec.kind[0] === "confirm";
    const half = Array.isArray(b.spec.stop) && b.spec.stop[0] === "frac";
    return `Watches NIFTY's ${clock(from)}-${clock(to)} range here, on closed 1-minute candles from Angel. The first `
      + (confirm ? "5-minute candle that closes outside it" : "minute that touches its high or low")
      + " buys the call (up) or put (down) two strikes in the money, nearest expiry, the next one on an expiry day. The stop starts "
      + `${half ? "half-way back into the range" : "at the range's other side"}; the risk is NIFTY's distance to it. One trade a day, `
      + `none from ${clock(until)}, sold by 15:12.`;
  }
  if (b.src_key === "TP") {
    const sp = b.spec as { stop: number; trail?: number; second?: number; hold?: number; rule: string };
    return (sp.rule === "supertrend" ? "Reads NIFTY's closed 15-minute candles here" : "Reads NIFTY's closed 5-minute candles here")
      + " and buys 2 lots of the at-the-money call (up) or put (down), nearest expiry, seconds after the candle that gives the signal closes. "
      + `Both lots share a stop ${sp.stop} points under the buy. One lot is sold 10 points up; the other then cannot be sold below the buy + 1.5 and `
      + (sp.second ? `is sold at +${sp.second}. ` : `its stop follows ${sp.trail} points under the best price. `)
      + (sp.hold ? `Without the 10 points in ${sp.hold} minutes both are sold. ` : "")
      + "One trade at a time, several a day allowed, buys 9:20-14:55, all out by 15:13. Looked at every 5 seconds.";
  }
  if (b.family === "native") {
    return "Runs PNT-01's own rules here on NIFTY's 5-minute candles from Angel: Supertrend 10/3, RSI 14 over 65 / under 35, "
      + "Bollinger 20/2 and yesterday's pivots; the option priced nearest 1% of NIFTY; out when the Supertrend flips, at a 50% "
      + "premium fall or at 15:14.";
  }
  if (b.family === "copy") {
    return `Copies ${who}${b.source === "premium" ? ", at the desk's own price and time" : ""}: ${what}, and sells when the strategy closes${index ? "; held into its expiry day, it rolls to the next expiry at 15:10" : ""}.`;
  }
  if (b.family === "vrun") {
    return `Takes the trades of ${who} that pass this version's rules${index ? `; ${what}` : ""}; the version's own option and exits where it changes them.`;
  }
  return `Takes the fires of ${who} that pass this version's rules; the desk's premium target and stop on the version's own option, checked on the desk's 10-minute cycle.`;
}

function flags(b: BtBook): string[] {
  const out: string[] = [];
  if (b.bt.wiped) {
    out.push(`In the backtest this ₹50,000 account fell below zero (lowest ${sinr0(b.bt.low)}${b.bt.low_day ? ` on ${dayLabel(b.bt.low_day)}` : ""}): `
      + "here it can run out of money.");
  }
  if (b.bt.est) out.push(`${b.bt.est} of its ${b.bt.trades} backtest trades were priced partly from estimated option prices.`);
  if (b.unseen?.wiped) out.push("In the unseen months this account fell below zero.");
  return out;
}

function whyClosed(r: string | null): string {
  if (!r) return "—";
  if (r.startsWith("source_")) {
    const x = r.slice(7);
    return x === "gone" ? "Its source trade disappeared" : `Its source closed (${x.replace(/_/g, " ")})`;
  }
  return ({
    premium_stop: "Premium stop",
    hold_end: "Held to 15:14 (its rule)",
    max_hold: "Its time limit",
    time_exit: "Its time exit",
    trailing_stop: "Trailing stop on the premium",
    index_trail: "Trailing stop on NIFTY",
    index_entry: "NIFTY back at the entry (the stop had moved there)",
    ten_floor: "1st lot at +10; the 2nd at its raised stop",
    ten_second: "1st lot at +10, the 2nd at its target",
    index_stop: "NIFTY at its stop",
    index_target: "NIFTY at its target",
    premium_target: "The option at its target",
    option_stop: "The option at its stop",
    option_target: "The option at its target",
    oi_target: "Near a strike whose open interest leans against it",
    next_morning: "Sold the next morning, 9:25 (its rule)",
    target: "The desk's premium target",
    stoploss: "The desk's premium stop",
    eod: "End of day (15:20 cycle)",
    expiry: "Its option's expiry day",
    roll: "Rolled to the next expiry",
    supertrend_flip: "Supertrend flipped",
    session_end: "Session end (15:14)",
    expired: "Expired while open: last price",
    missed_exit: "Left open from an earlier day: last price",
  } as Record<string, string>)[r] ?? r.replace(/_/g, " ");
}

/** The price a closed trade was sold at: the average when a lot was sold before the rest. */
const sold = (p: BbPosition) => (p.part_price != null && p.part_qty != null && p.exit_price != null
  ? (p.part_price * p.part_qty + p.exit_price * (p.qty - p.part_qty)) / p.qty : p.exit_price);

/** One account's trades as View all details reads them, newest first: a closed one on its IST day, an open one now. */
function toDbd(closed: BbPosition[], open: BbPosition[]): DbdTrade[] {
  const live = open.map((p): DbdTrade => ({ id: p.id, date: "", open: true, pnl: p.unrealized_pnl ?? 0, sym: p.tradingsymbol,
    side: 1, qty: p.qty, entry: p.entry_price, last: p.ltp, entry_t: secs(p.opened_at) }));
  const shut = closed.map((p): DbdTrade => ({ id: p.id, date: p.closed_on ?? "", pnl: p.realized_pnl ?? 0, sym: p.tradingsymbol,
    side: 1, qty: p.qty, entry: p.entry_price, exit: sold(p), entry_t: secs(p.opened_at), exit_t: secs(p.closed_at),
    reason: whyClosed(p.exit_reason) }));
  return [...live, ...shut.sort((a, b) => (b.exit_t ?? 0) - (a.exit_t ?? 0))];
}

/** A table's backtest, month by month: % of the ₹50,000 account per month at 1 lot (₹ on hover). Static data: drawn once. */
const MonthTable = memo(function MonthTable({ g }: { g: string }) {
  const books = BEST_BT.books.filter((b) => b.g === g);
  const w = BEST_BT.window;
  const u = BEST_BT.unseen_window;
  const anyUnseen = books.some((b) => b.unseen);
  return (
    <div className="bb-mon">
      <div className="bb-scroll">
        <table className="bb-t">
          <thead>
            <tr>
              <th>Backtest month by month</th>
              {w.months.map((m) => <th key={m} className="r">{monLabel(m)}</th>)}
              <th className="r">Total</th><th className="r">Per month</th>
            </tr>
          </thead>
          <LongBody rows={books}>
            {(b) => (
              <tr key={b.id}>
                <td className="bb-nm"><b>{b.name}</b></td>
                {b.bt.mon.map((v, i) => (
                  <td key={w.months[i]} className={`r ${tone(v)}`} title={`${monLabel(w.months[i])}: ${sinr0(v)} at ${lotsOf(b.g)}`}>
                    {v ? spct((100 * v) / CAP, 1) : "—"}
                  </td>
                ))}
                <td className={`r ${tone(b.bt.net)}`} title={`${sinr0(b.bt.net)} at ${lotsOf(b.g)}`}><b>{spct(b.bt.pct, 1)}</b></td>
                <td className={`r ${tone(b.bt.pm)}`}>{spct(b.bt.pm, 2)}</td>
              </tr>
            )}
          </LongBody>
        </table>
      </div>
      {anyUnseen && (
        <div className="bb-scroll">
          <table className="bb-t">
            <thead>
              <tr>
                <th>{`Unseen months, ${dayLabel(u.from)} - ${dayLabel(u.to)}`}</th>
                {u.months.map((m) => <th key={m} className="r">{monLabel(m)}</th>)}
                <th className="r">Total</th><th className="r">Trades</th>
              </tr>
            </thead>
            <LongBody rows={books}>
              {(b) => (
                <tr key={b.id}>
                  <td className="bb-nm"><b>{b.name}</b></td>
                  {b.unseen ? (
                    <>
                      {b.unseen.mon.map((v, i) => (
                        <td key={u.months[i]} className={`r ${tone(v)}`} title={`${monLabel(u.months[i])}: ${sinr0(v)} at ${lotsOf(b.g)}`}>
                          {v ? spct((100 * v) / CAP, 1) : "—"}
                        </td>
                      ))}
                      <td className={`r ${tone(b.unseen.net)}`} title={`${sinr0(b.unseen.net)} at ${lotsOf(b.g)}`}><b>{spct(b.unseen.pct, 1)}</b></td>
                      <td className="r">{b.unseen.trades}</td>
                    </>
                  ) : <td colSpan={u.months.length + 2} className="bb-dim">no option prices for these months in the test</td>}
                </tr>
              )}
            </LongBody>
          </table>
        </div>
      )}
      <p className="bb-foot">
        {`% of a ₹50,000 account in each month a trade closed, ${lotsOf(g)} a trade, net of Angel's option charges, no reinvesting. `
          + `${monLabel(w.months[0])} starts ${dayLabel(w.from)} and ${monLabel(w.months[w.months.length - 1])} ends ${dayLabel(w.to)}. `
          + "Hover a month for its rupees."}
      </p>
    </div>
  );
});

function GroupPanel({ g, live, onDetails, pickOf, showMonths, onToggle, ready }: {
  g: string; live: Map<string, BbBook>; onDetails: (b: BtBook, x: BbBook) => void; pickOf: (b: BtBook, x: BbBook) => RowPick; showMonths: boolean;
  onToggle: () => void; ready: boolean }) {
  const t = BEST_BT.tables[g];
  const books = BEST_BT.books.filter((b) => b.g === g);
  const rows = books.map((b) => ({ b, x: live.get(b.id) }));
  const paperNet = rows.reduce((a, r) => a + (r.x ? r.x.equity - r.x.start_cash : 0), 0);
  const btNet = books.reduce((a, b) => a + b.bt.net, 0);
  const w = BEST_BT.window;
  return (
    <GlassPanel title={`${g} · ${t.title}`}
      note={`${books.length} book${books.length > 1 ? "s" : ""} · backtest ${sinr0(btNet)} at ${lotsOf(g)} each`
        + (ready ? ` · paper now ${sinr(paperNet)}` : "")}>
      <p className="bb-p bb-dim">{t.note}</p>
      <div className="bb-scroll">
        <table className="bb-t bb-books">
          <thead>
            <tr className="bb-band">
              <th><NoSort /></th>
              <th colSpan={12} className="bb-bt"><NoSort />{`Backtest, ${dayLabel(w.from)} - ${dayLabel(w.to)}, ${lotsOf(g)} a trade`}</th>
              <th colSpan={16} className="bb-pp"><NoSort />{`Paper trading here, ₹50,000 each, ${lotsOf(g)} a trade`}</th>
            </tr>
            <tr>
              <th><NoSort />Strategy</th>
              <th className="r bb-bt"><NoSort />Trades</th>
              <th className="r"><NoSort />Won</th>
              <th className="r" title="The backtest's net P&L at the table's lots, after Angel's option charges"><NoSort />Total return ₹<Half h="backtest" /></th>
              <th className="r" title="The backtest's net P&L as % of the ₹50,000 account, no reinvesting"><NoSort />Total return %<Half h="backtest" /></th>
              <th className="r" title={`${TRADED}, of the ${TD} days the market was open ${dayLabel(w.from)} - ${dayLabel(w.to)}`}>
                <NoSort />Trading days<Half h="backtest" /></th>
              <th className="r" title="Total return ₹ ÷ its trading days (the days on which it closed a trade)">
                <NoSort />Avg per day ₹<Half h="backtest" /></th>
              <th className="r" title="Total return % ÷ its trading days (the days on which it closed a trade): % of ₹50,000 a day, no reinvesting">
                <NoSort />Avg per day %<Half h="backtest" /></th>
              <th className="r" title="Average return a month on ₹50,000, no reinvesting"><NoSort />Per month</th>
              <th className="r" title="Months in profit, of the months in the window"><NoSort />Months up</th>
              <th className="r" title="The worst month, % of ₹50,000"><NoSort />Worst month</th>
              <th className="r" title="The biggest fall from a high, in rupees and % of ₹50,000"><NoSort />Biggest fall</th>
              <th className="r" title={`The months before the test window (${dayLabel(BEST_BT.unseen_window.from)} - ${dayLabel(BEST_BT.unseen_window.to)}), which no choice saw`}>
                <NoSort />Unseen months</th>
              <th className="r bb-pp"><NoSort />Account now</th>
              <th className="r" title="The account now less its ₹50,000: closed trades after Angel's charges, and open ones at their last price">
                <NoSort />Total return ₹<Half h="paper" /></th>
              <th className="r" title="Total return ₹ as % of the ₹50,000 account"><NoSort />Total return %<Half h="paper" /></th>
              <th className="r" title={`${TRADED} here: one for each box of its Daily performance`}>
                <NoSort />Trading days<Half h="paper" /></th>
              <th className="r" title="Total return ₹ ÷ its trading days (one for each box of its Daily performance)">
                <NoSort />Avg per day ₹<Half h="paper" /></th>
              <th className="r" title="Total return % ÷ its trading days (one for each box of its Daily performance): % of ₹50,000 a day, no reinvesting">
                <NoSort />Avg per day %<Half h="paper" /></th>
              <th className="r"><NoSort />Trades</th>
              <th className="r"><NoSort />Win %</th>
              <th className="r"><NoSort />Today</th>
              <th className="r"><NoSort />Open</th>
              <th title={"One box per IST day this account closed a trade: the number is the day of the month, latest outlined; "
                + "green in profit, red in loss, grey flat. Hover a box for its net P&L after Angel's charges and return on ₹50,000"}>
                <NoSort />Daily performance</th>
              <th title={MONTH_HEAD_TITLE}><NoSort />Monthly performance</th>
              <th title={EQ_HEAD_TITLE}><NoSort />Equity curve</th>
              <th className="r" title="Days in profit, of the days with a closed trade"><NoSort />Win days</th>
              <th className="r" title="Days in loss, of the days with a closed trade"><NoSort />Loss days</th>
              <th title="Days in profit as a share of the days with a closed trade"><NoSort />Win/Loss %</th>
            </tr>
          </thead>
          <LongBody rows={rows}>
            {({ b, x }) => {
              const ds = x?.by_day ?? [];
              const dc = dayCounts(ds);
              const fl = flags(b);
              const u = b.unseen;
              const active = !!x && (x.trades > 0 || x.open > 0);
              const ret = x ? x.equity - x.start_cash : null;
              return (
                <tr key={b.id}>
                  <td className="bb-name">
                    {x ? <RowPickMark pick={pickOf(b, x)} /> : null}
                    <div><b>{b.name}</b> <span className="bb-chip">{marketOf(b)}</span> <span className="bb-chip bb-fam">{FAMILY[b.family]}</span></div>
                    <div className="bb-desc">{b.sub}</div>
                    <div className="bb-dim">{howHere(b)}</div>
                    <div className="bb-dim">{`Backtest: ${b.how}.`}</div>
                    {fl.map((f) => <div key={f} className="bb-flag">{f}</div>)}
                    {x && (x.trades || x.open) ? (
                      <button type="button" className="bb-dbd" onClick={() => onDetails(b, x)}
                        title="Its day-by-day paper P&L: the daily boxes, win and loss days, the calendar, the daily table, cumulative curve and every trade">
                        View all details
                      </button>
                    ) : null}
                  </td>
                  <td className="r bb-bt">{b.bt.trades}</td>
                  <td className="r">{pct(b.bt.won)}</td>
                  <td className={`r ${tone(b.bt.net)}`}>{sinr0(b.bt.net)}</td>
                  <td className={`r ${tone(b.bt.pct)}`}><b>{spct(b.bt.pct, 1)}</b></td>
                  <td className="r">{b.bt.tdays ?? "—"}</td>
                  <td className={`r ${tone(b.bt.net)}`}>{b.bt.tdays ? sinr0(b.bt.net / b.bt.tdays) : "—"}</td>
                  <td className={`r ${tone(b.bt.pct)}`}>{b.bt.tdays ? spct(b.bt.pct / b.bt.tdays) : "—"}</td>
                  <td className={`r ${tone(b.bt.pm)}`}><b>{spct(b.bt.pm)}</b></td>
                  <td className="r">{`${b.bt.green}/${b.bt.months}`}</td>
                  <td className={`r ${tone(b.bt.worst_m)}`}>{spct(b.bt.worst_m, 1)}</td>
                  <td className="r">{inr(b.bt.fall)}{b.bt.fall_pct != null ? <div className="bb-dim">{pct(b.bt.fall_pct)}</div> : null}</td>
                  <td className={`r ${u ? tone(u.net) : ""}`}>
                    {u ? <>{sinr0(u.net)}<div className="bb-dim">{`${u.trades} trades · ${u.green}/${u.months} months up`}</div></> : <span className="bb-dim">no data</span>}
                  </td>
                  <td className={`r bb-pp ${x ? tone(x.equity - x.start_cash) : ""}`}>{x ? inr(x.equity) : "—"}</td>
                  <td className={`r ${tone(active ? ret : null)}`}>{active ? sinr(ret) : "—"}</td>
                  <td className={`r ${tone(active ? x.return_pct : null)}`}>{active ? spct(x.return_pct) : "—"}</td>
                  <td className="r">{x ? dc.n : "—"}</td>
                  <td className={`r ${tone(dc.n && ret != null ? ret : null)}`}>{dc.n && ret != null ? sinr(ret / dc.n) : "—"}</td>
                  <td className={`r ${tone(dc.n && x ? x.return_pct : null)}`}>{dc.n && x ? spct(x.return_pct / dc.n) : "—"}</td>
                  <td className="r">{x ? x.trades : "—"}</td>
                  <td className="r">{pct(x?.win_rate)}</td>
                  <td className={`r ${tone(x?.today_trades ? x.today_net : null)}`}>{x?.today_trades ? sinr(x.today_net) : "—"}</td>
                  <td className="r">{x?.open ? `${x.open} · ${sinr(x.unrealized)}` : "—"}</td>
                  <td className="bb-dayc" data-lb-days="ready">
                    {ds.length ? <DayStrip days={ds} max={12} capital={CAP} money={money} />
                      : <span className="bb-dim">{x ? "no closed paper trade yet" : "starts with the server"}</span>}
                  </td>
                  <MonthEquityTds id={`bb-${b.id}`} label={b.name} days={ds} state="ready" capital={CAP} money={money} />
                  <td className="r g">{dc.n ? dc.up : "—"}</td>
                  <td className="r l">{dc.n ? dc.down : "—"}</td>
                  <td className="bb-dayc">{ds.length ? <WinLossBar days={ds} /> : "—"}</td>
                </tr>
              );
            }}
          </LongBody>
        </table>
      </div>
      <button type="button" className="bb-toggle" onClick={onToggle}>
        {showMonths ? "Hide the backtest month by month" : "Show the backtest month by month"}
      </button>
      {showMonths && <MonthTable g={g} />}
    </GlassPanel>
  );
}

export default function BestBacktested({ inside = false }: { inside?: boolean }) {
  const [s, setS] = useState<BbSummary | null>(null);
  const [closed, setClosed] = useState<BbPosition[] | null>(null);      // null: not read yet
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [dbd, setDbd] = useState<DbdTarget | null>(null);
  const [months, setMonths] = useState<Record<string, boolean>>({});
  const closeDbd = useCallback(() => setDbd(null), []);
  const alive = useRef(true);
  const [get, asOf] = useLastFirst();

  const loadSummary = useCallback(async () => {
    try {
      await get("summary", "best-bt|summary", fetchBbSummary, (r) => { if (alive.current) setS(r); });
      if (!alive.current) return;
      setError(null);
      setMissing(false);
    } catch (e) {
      if (!alive.current) return;
      const msg = e instanceof Error ? e.message : String(e);
      if (msg === "Not Found") setMissing(true);
      else setError(msg);
    }
  }, [get]);

  const loadClosed = useCallback(async () => {
    try {
      await get("closed", "best-bt|closed", () => fetchBbClosed(300), (r) => { if (alive.current) setClosed(r.positions ?? []); });
    } catch {
      /* the summary reports a server problem; the list keeps what it last read */
    }
  }, [get]);

  useEffect(() => {
    alive.current = true;
    loadSummary();
    loadClosed();
    const a = setInterval(loadSummary, POLL_MS);
    const b = setInterval(loadClosed, SLOW_POLL_MS);
    return () => { alive.current = false; clearInterval(a); clearInterval(b); };
  }, [loadSummary, loadClosed]);

  const handleRefresh = useCallback(async () => {
    setIsRefreshing(true);
    try { await refreshing(async () => { await Promise.all([loadSummary(), loadClosed()]); }); } finally { setIsRefreshing(false); }
  }, [loadSummary, loadClosed]);

  const live = useMemo(() => new Map((s?.books ?? []).map((x) => [x.book, x])), [s]);
  const names = useMemo(() => new Map(BEST_BT.books.map((b) => [b.id, b.name])), []);

  const openDetails = useCallback((b: BtBook, x: BbBook) => {
    const open = (s?.open_positions ?? []).filter((p) => p.book === x.book);
    setDbd({ id: b.id, name: b.name, capital: x.start_cash, market: `${marketOf(b)} · paper, ${lotsOf(b.g)} a trade`,
      own: {
        load: async () => toDbd((await fetchBbClosed(2000, x.book)).positions, open),
        basis: `its ${inr(x.start_cash)} paper account`,
        source: "Calculated from this desk's own paper trades of this account, after Angel's option charges.",
      } });
  }, [s]);

  // a row's tick box and the combined view (26 Dec 2026); its ten tables share one selection
  const pickOf = useCallback((b: BtBook, x: BbBook): RowPick => ({ board: "best-backtested", id: b.id, code: b.name, market: marketOf(b), capital: x.start_cash,
    days: x.by_day, stamp: `${x.trades}|${x.open}`,
    load: async () => toDbd((await fetchBbClosed(2000, x.book)).positions, (s?.open_positions ?? []).filter((p) => p.book === x.book)) }), [s]);

  const toggle = useCallback((g: string) => setMonths((m) => ({ ...m, [g]: !m[g] })), []);
  const t = s?.totals;
  const d = s?.desk;
  const decisions = useMemo(() => [...(s?.decisions ?? [])].reverse(), [s]);
  const btTotal = BEST_BT.books.reduce((a, b) => a + b.bt.net, 0);
  /** When the tables added after the desk's first day started. */
  const ownStart: Record<string, string | null> = {
    M: s?.books.find((b) => b.group === "M")?.started_at ?? null,
    L: s?.books.find((b) => b.group === "L")?.started_at ?? null,
    J: s?.books.find((b) => b.group === "J")?.started_at ?? null,
    K: s?.books.find((b) => b.group === "K")?.started_at ?? null,
    I: s?.books.find((b) => b.group === "I")?.started_at ?? null,
  };

  const about = `PAPER MONEY. ${BEST_BT.books.length} option-buying strategies: the ${BEST_BT.books.length - AX_N - RB_N - TP_N - SW_N - YT_N} of the 19 Dec backtest tables, the `
    + `${AX_N} best of 500 versions of AX-03 (22 Dec), ${RB_N} optimised range breakouts (24 Dec), ${TP_N} that buy for the first 10 points (24 Dec, 2 lots), ${YT_N} of ten YouTube videos and the 9:15-9:30 breakout with SL and TP swapped (both from 1 Jan 2027), each on its own ₹50,000 paper `
    + "account, 1 lot a trade unless said otherwise, always on. Each trades the way its backtest priced it, with Angel's charges: the strategies copied from "
    + "Premium Strategies at that desk's own prices and times, the others at Angel's live prices; "
    + "no order is ever sent, and no other desk is changed. None of these results is proven: each was picked from many tries.";

  return (
    <div className="bb">
      {inside ? (
        <div className="bb-inside">
          <p className="bb-p">{about}</p>
          <button type="button" className="bb-toggle" onClick={handleRefresh} disabled={isRefreshing}>{isRefreshing ? "Refreshing…" : "Refresh"}</button>
        </div>
      ) : (
        <PageHeader
          onRefresh={handleRefresh}
          refreshing={isRefreshing}
          crumb="Indian Market Option Live Trading › Best Backtested Strategies"
          title="Best Backtested Strategies"
          subtitle={about}
        />
      )}

      {error && <ErrorBanner message={error} onRetry={() => { setError(null); handleRefresh(); }} />}
      <AsOfNote at={asOf} failed={!!error} />

      {missing && (
        <GlassPanel title="Paper trading starts with the server">
          <p className="bb-p">{"The backtest tables below are complete. The paper accounts go live with the next backend restart; every book then trades by itself."}</p>
        </GlassPanel>
      )}

      {s && d && t && (
        <>
          <div className="bb-note" role="note">
            <b>PAPER MONEY</b>
            <span>Accounts: <b>{`${s.books.length} × ${inr(d.start_cash)}`}</b>{`, ${d.lots} lot a trade (table L: 2), always on`}</span>
            <span>{"Started "}<b>{dayTime(d.started_at)}</b>{" (trades opened before that are not copied)"}
              {["I", "K", "L", "J", "M"].map((g) => (ownStart[g] ? <span key={g}>{`; table ${g} `}<b>{dayTime(ownStart[g])}</b></span> : null))}</span>
            <span>Market: <b>{d.in_session ? "open" : "closed"}</b>{` (${d.session[0]}-${d.session[1]} IST)`}</span>
            <span>{`Last pass ${hm(d.last_tick)}`}</span>
          </div>

          <div className="bb-tiles">
            <div className="bb-tile"><span>All accounts now</span><b>{inr(t.equity)}</b>
              <small>{`started at ${inr(t.start)} · ${spct(t.return_pct)}`}</small></div>
            <div className="bb-tile"><span>{"Today's net P&L"}</span><b className={tone(t.today_net)}>{sinr(t.today_net)}</b></div>
            <div className="bb-tile"><span>{"Net P&L, all paper trades"}</span><b className={tone(t.net_pnl)}>{sinr(t.net_pnl)}</b>
              <small>{`${t.trades} trades · ${t.trades ? pct(t.win_rate) : "—"} won`}</small></div>
            <div className="bb-tile"><span>Open positions</span><b>{t.open}</b><small className={tone(t.unrealized)}>{`${sinr(t.unrealized)} now`}</small></div>
            <div className="bb-tile"><span>The backtests, 1 lot each (table L: 2)</span><b className={tone(btTotal)}>{sinr0(btTotal)}</b>
              <small>{`${dayLabel(BEST_BT.window.from)} - ${dayLabel(BEST_BT.window.to)}`}</small></div>
          </div>
        </>
      )}

      <GlassPanel title="How the books trade" note="read once">
        <ul className="bb-list">
          <li><b>Copy</b>{" - the strategy's own trades, unchanged. An option strategy buys the very option; an index signal buys the at-the-money call (long) or put (short) of the nearest expiry, the next one on an expiry day (Bank Nifty: the monthly), and a position held into its expiry day rolls to the next expiry at 15:10. In when the source opens, out when it closes. A copy from Premium Strategies is the very same trade as there: the same option, price and time, so both pages show the same winning and losing days. Only the % differ: there an account has ₹10,00,000 and buys several lots, here it has ₹50,000 and buys 1 lot."}</li>
          <li><b>Version</b>{" - a version of a Premium (727) strategy: its trades, filtered by the version's rules (time, direction, expiry days, India VIX, the day's trend, the opening gap, yesterday's range, trades a day), on the version's option (strike steps, next expiry), with its exits (hold to 15:14 with a premium stop instead of the strategy's exit, a trailing stop, a time limit). A version holding past its strategy's exit takes no new trade until it is out, as in its backtest."}</li>
          <li><b>Scalping version</b>{" - a version of a NIFTY 50 Option Scalping strategy: the desk's fire with the version's filters and option; the desk's premium target and stop on that option, checked on the desk's 10-minute cycle; out at the 15:20 cycle (1-hour books) or after 5 days and on the expiry day (4-hour and daily books). A version that keeps the desk's option and exits sells when the desk sells."}</li>
          <li><b>Own signals</b>{" - PNT-01 V14 runs PNT-01's rules itself, with RSI 65 / 35 instead of 70 / 30. The 15 versions of AX-03 (table I) watch the break of NIFTY's morning range themselves, on closed 1-minute candles, and buy or sell seconds after the minute that decides it - as their backtest did. The 10 range breakouts (table K) do the same with ten other morning ranges, and table M with the 9:15-9:30 one, when a 5-minute candle closes outside it. The 12 YouTube strategies (table J) run each video's rules the same way, on the 1-minute candles of NIFTY and of its options and on the option chain; a level they wait for fills at its own price. The 5 books of table L read NIFTY's closed 5- and 15-minute candles, buy 2 lots seconds after the candle that gives the signal, and sell one lot 10 points up and the other later."}</li>
        </ul>
        <p className="bb-foot">
          {`Fills: a trade copied from Premium Strategies carries that desk's price - the recorded offer (to buy) or bid (to sell) in the minute of the signal, 5 paise worse. Every other trade is bought at the best offer and sold at the best bid when this module acts. Angel's option charges on every trade. A buy needs its premium in the account (₹50,000 + closed P&L - open premium); when the account cannot pay, the trade is skipped and the reason shown. `
            + "The filters' day facts are measured as the backtests did: yesterday's close and its 09:15-15:14 range from Angel's 1-minute candles, today's open, India VIX at the moment of the trade."}
        </p>
        <p className="bb-foot">
          {"Total return: the net P&L after charges, in rupees and as % of ₹50,000; for a paper account, the account now less ₹50,000, open positions at their last price. Trading days: the days on which the strategy closed a trade, one for each box of its daily performance. Average per day: the total return divided by those same days. No reinvesting."}
        </p>
        <p className="bb-foot">
          {"With real money these copies would not get the same prices: the Premium desk works in rounds and writes a trade down 3 to 7 minutes after its signal, at times 12. An order sent then gets the price of that later moment, better or worse. Until 28 Dec 2026 this page showed those later prices, so a day could win here and lose in Premium Strategies (SPI-01 on 23 Dec); all trades since 21 Dec now carry the desk's prices. A trade the desk takes back when it works the day out again in the evening is taken back here too."}
        </p>
        <p className="bb-foot">
          {"What can differ from the backtests: a trade of the scalping desk or the Strategy Factory is copied seconds after it opens, and one opened and closed within 15 seconds is missed; a version that buys another strike or expiry than its strategy, and the Bank Nifty trades before 28 Dec 2026, have no price at the Premium desk and carry the live price of the minute this module saw them; a signal a source skipped because it was busy is missed here too; a copied strategy's part-bookings are not copied (the whole lot leaves at the final exit); PNT-01 V8's risk comes from this desk's own 5-minute Supertrend; PNT-01 V14 runs on Angel's 5-minute candles; a signal that a book of table I, J, K or M sees five minutes late or more (a server restart), and a candle that a book of table L sees more than two minutes late, are not taken; the YouTube strategies read the whole live option chain, their backtest only the strikes it had data for."}
        </p>
      </GlassPanel>

      <GlassPanel title="Left out: the 3 sellers" note="this module only buys options">
        <p className="bb-p">
          {BEST_BT.left_out.map((x) => `${x.name} (table ${x.g})`).join(", ")}
          {" open by selling options. This module only buys options, as its live desk does (your rule of 16 Dec), and a ₹50,000 account cannot carry the margin of a sold NIFTY lot."}
        </p>
      </GlassPanel>

      {s && s.facts.length > 0 && (
        <GlassPanel title="Today's filter inputs" note="what the versions' filters read today">
          <div className="bb-scroll">
            <table className="bb-t">
              <thead>
                <tr><th><NoSort />Index</th><th className="r"><NoSort />{"Yesterday's close"}</th><th className="r"><NoSort />{"Yesterday's range"}</th>
                  <th className="r"><NoSort />{"Today's open"}</th><th className="r"><NoSort />Opening gap</th><th><NoSort />Expiry</th></tr>
              </thead>
              <tbody>
                {s.facts.map((f) => (
                  <tr key={f.under}>
                    <td><b>{f.under === "BANKNIFTY" ? "Bank Nifty" : "NIFTY"}</b></td>
                    <td className="r">{px(f.pc)}<div className="bb-dim">{dayLabel(f.prev_day)}</div></td>
                    <td className="r">{pct(100 * f.rng, 2)}</td>
                    <td className="r">{px(f.open)}</td>
                    <td className="r">{f.gap == null ? "—" : pct(100 * f.gap, 2)}</td>
                    <td>{f.exp0 ? "today is an expiry day" : f.exp1 ? "the next trading day is an expiry" : "no expiry today or next"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </GlassPanel>
      )}

      {GROUPS.map((g) => (
        <GroupPanel key={g} g={g} live={live} onDetails={openDetails} pickOf={pickOf} showMonths={!!months[g]} onToggle={() => toggle(g)}
          ready={!!s} />
      ))}

      {s && d && (
        <>
          <GlassPanel title="Open paper positions" note={`${s.open_positions.length} open`}>
            {s.open_positions.length === 0 ? <p className="bb-p bb-dim">No paper position is open.</p> : (
              <div className="bb-scroll">
                <table className="bb-t">
                  <thead>
                    <tr>
                      <th><NoSort />Book</th><th><NoSort />Option bought</th><th className="r"><NoSort />Qty</th><th className="r"><NoSort />Entry</th>
                      <th className="r"><NoSort />Now</th><th className="r"><NoSort />{"P&L now"}</th><th><NoSort />Source</th><th><NoSort />Since</th>
                    </tr>
                  </thead>
                  <LongBody rows={s.open_positions}>
                    {(p) => (
                      <tr key={p.id}>
                        <td><b>{names.get(p.book) ?? p.book}</b></td>
                        <td className="mono">{p.tradingsymbol}{p.contract_changed ? <div className="bb-dim">{"the version's own option"}</div> : null}</td>
                        <td className="r">{p.qty}</td>
                        <td className="r">{px(p.entry_price)}</td>
                        <td className="r">{px(p.ltp)}{p.part_price != null && p.part_qty == null ? <div className="bb-dim">{`half booked at ${px(p.part_price)}`}</div> : null}</td>
                        <td className={`r ${tone(p.unrealized_pnl)}`}>{sinr(p.unrealized_pnl)}</td>
                        <td className="bb-dim">{`${p.src_sym ?? p.src_key ?? "—"}${p.src_closed ? " (closed; this book holds on by its own rule)" : ""}`}</td>
                        <td>{dayTime(p.opened_at)}</td>
                      </tr>
                    )}
                  </LongBody>
                </table>
              </div>
            )}
          </GlassPanel>

          <GlassPanel title="Today's signals" note="what each book did with each">
            {decisions.length === 0 ? <p className="bb-p bb-dim">No signal for any book yet today.</p> : (
              <div className="bb-scroll">
                <table className="bb-t">
                  <thead><tr><th><NoSort />Time</th><th><NoSort />Book</th><th><NoSort />Source trade</th><th><NoSort />Contract</th>
                    <th className="r"><NoSort />Price</th><th><NoSort />What happened</th></tr></thead>
                  <LongBody rows={decisions}>
                    {(x, i) => (
                      <tr key={`${x.at}-${x.book}-${i}`}>
                        <td>{hm(x.at)}</td>
                        <td><b>{x.name ?? names.get(x.book) ?? x.book}</b></td>
                        <td>{x.src_sym ?? x.src_key ?? "—"}</td>
                        <td className="mono">{x.tradingsymbol ?? "—"}</td>
                        <td className="r">{px(x.price)}</td>
                        <td className={x.decision === "taken" ? "g" : ""}>{x.decision === "taken" ? "Paper trade taken" : x.decision}</td>
                      </tr>
                    )}
                  </LongBody>
                </table>
              </div>
            )}
            {d.last_notes.length > 0 && <p className="bb-foot">{d.last_notes.join(" ")}</p>}
          </GlassPanel>

          <GlassPanel title="Closed paper trades" note={closed ? `${closed.length} shown, newest first` : undefined}>
            {!closed ? <p className="bb-p bb-dim">Loading…</p> : closed.length === 0 ? <p className="bb-p bb-dim">No paper trade has closed yet.</p> : (
              <div className="bb-scroll">
                <table className="bb-t">
                  <thead>
                    <tr>
                      <th><NoSort />Closed</th><th><NoSort />Book</th><th><NoSort />Option bought</th><th className="r"><NoSort />Qty</th>
                      <th className="r"><NoSort />Entry</th><th className="r"><NoSort />Exit</th><th className="r"><NoSort />{"Net P&L"}</th>
                      <th className="r"><NoSort />Charges</th><th className="r"><NoSort />Gross</th><th><NoSort />Why it closed</th>
                    </tr>
                  </thead>
                  <LongBody rows={closed}>
                    {(p) => (
                      <tr key={p.id}>
                        <td>{dayTime(p.closed_at)}</td>
                        <td><b>{names.get(p.book) ?? p.book}</b></td>
                        <td className="mono">{p.tradingsymbol}</td>
                        <td className="r">{p.qty}</td>
                        <td className="r">{px(p.entry_price)}</td>
                        <td className="r">{p.part_price != null ? (p.part_qty != null ? `${px(p.part_price)} / ` : `half ${px(p.part_price)}, average `) : ""}{px(p.exit_price)}{p.exit_estimated ? " (estimated)" : ""}</td>
                        <td className={`r ${tone(p.realized_pnl)}`}>{sinr(p.realized_pnl)}</td>
                        <td className="r">{inr(p.fees, 2)}</td>
                        <td className={`r ${tone(p.gross_pnl)}`}>{sinr(p.gross_pnl)}</td>
                        <td>{whyClosed(p.exit_reason)}</td>
                      </tr>
                    )}
                  </LongBody>
                </table>
              </div>
            )}
          </GlassPanel>
        </>
      )}

      {dbd && typeof document !== "undefined" && createPortal(<DayByDay target={dbd} onClose={closeDbd} />, document.body)}

      <style jsx>{`
        .bb { display: flex; flex-direction: column; gap: 16px; }
        .bb :global(.g) { color: var(--gain); }
        .bb :global(.l) { color: var(--loss); }
        .bb :global(.bb-p) { margin: 4px 0; padding: 0 10px; font-size: 13px; line-height: 1.5; }
        .bb :global(.bb-dim) { color: var(--text-muted); font-size: 12px; }
        .bb-inside { display: flex; align-items: flex-start; gap: 12px; }
        .bb-inside > :global(.bb-p) { flex: 1; padding: 0; color: var(--text-muted); }
        .bb-inside > :global(.bb-toggle) { margin: 0; }
        .bb-note { display: flex; flex-wrap: wrap; gap: 6px 18px; align-items: center; padding: 10px 14px; border-radius: 10px;
                   border: 1px solid var(--panel-border); background: var(--canvas-soft); font-size: 12.5px; color: var(--text); }
        .bb-note > b:first-child { color: var(--text-secondary); letter-spacing: 0.06em; }
        .bb-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; }
        .bb-tile { display: flex; flex-direction: column; gap: 3px; padding: 12px 14px; border-radius: 10px; background: var(--panel);
                   border: 1px solid var(--panel-border); }
        .bb-tile span { font-size: 11.5px; color: var(--text-muted); font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; }
        .bb-tile b { font-family: var(--font-data); font-size: 20px; }
        .bb-tile small { font-size: 11.5px; color: var(--text-muted); }
        .bb-list { margin: 4px 0; padding: 0 10px 0 28px; font-size: 13px; line-height: 1.55; }
        .bb-list li { margin: 3px 0; }
        .bb :global(.bb-scroll) { overflow-x: auto; }
        .bb :global(.bb-t) { width: 100%; border-collapse: collapse; font-size: 12.5px; }
        .bb :global(.bb-t th) { text-align: left; font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted);
                   padding: 8px 10px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .bb :global(.bb-t td) { padding: 9px 10px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .bb :global(.bb-t td.mec-mon), .bb :global(.bb-t td.mec-eq) { padding: 9px 10px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .bb :global(.bb-t .r) { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
        .bb :global(.bb-t .mono) { font-family: var(--font-data); white-space: nowrap; }
        .bb :global(.bb-t th.bb-bt), .bb :global(.bb-t td.bb-bt), .bb :global(.bb-t th.bb-pp), .bb :global(.bb-t td.bb-pp) {
          border-left: 2px solid var(--panel-border); }
        .bb :global(.bb-band th) { text-align: left; color: var(--text-secondary); border-bottom: none; padding-bottom: 2px; }
        .bb :global(.bb-t td.bb-dayc) { min-width: 150px; white-space: normal; }
        .bb :global(.bb-dayc .ps-pos) { color: var(--gain); }
        .bb :global(.bb-dayc .ps-neg) { color: var(--loss); }
        .bb :global(.bb-name) { min-width: 300px; max-width: 420px; }
        .bb :global(.bb-name > div) { margin: 2px 0; line-height: 1.4; }
        .bb :global(.bb-desc) { font-weight: 600; }
        .bb :global(.bb-flag) { color: var(--warn); font-size: 12px; font-weight: 600; }
        .bb :global(.bb-nm) { white-space: nowrap; }
        .bb :global(.bb-chip) { display: inline-block; padding: 1px 7px; border-radius: 999px; background: var(--canvas-soft);
                   border: 1px solid var(--panel-border); font-size: 10.5px; font-weight: 800; color: var(--text-secondary); }
        .bb :global(.bb-fam) { color: var(--text-muted); font-weight: 700; }
        .bb :global(.bb-dbd), .bb :global(.bb-toggle) { display: inline-block; margin-top: 6px; padding: 3px 10px; border: 1px solid var(--panel-border);
          border-radius: 8px; background: var(--canvas-soft); color: var(--text-muted); font-size: 11px; font-weight: 700; cursor: pointer;
          white-space: nowrap; }
        .bb :global(.bb-toggle) { margin: 10px 10px 0; }
        .bb :global(.bb-dbd:hover), .bb :global(.bb-toggle:hover) { border-color: var(--panel-border-hover); color: var(--text); }
        .bb :global(.bb-mon) { margin-top: 8px; display: flex; flex-direction: column; gap: 10px; }
        .bb :global(.bb-foot) { margin: 10px 0 0; padding: 0 10px; font-size: 11.5px; line-height: 1.5; color: var(--text-muted); }
      `}</style>
    </div>
  );
}
