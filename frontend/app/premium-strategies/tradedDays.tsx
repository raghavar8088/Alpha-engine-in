"use client";

// TRADING DAYS as the strategy tables show them (28 Dec 2026, the owner: "Trading days 3 is wrong"): the days on which a strategy
// closed a trade, one for each box of its Daily performance - as View all details, the filter bar, the Excel export and the Delta
// desks count them. The tables counted every market day since the strategy's start instead, so a strategy with one box said 3.
// Avg daily return and Avg daily profit are its total divided by those same days. The rank keeps its own series, one value for
// each market session (rankEngine.ts).
import { memo } from "react";
import { useTradedDays } from "./dailyStrip";
import { inr, pct, tone } from "./format";
import { dailyFigures } from "./tradingDays";

/** A percentage as the table prints it (3 decimals), times x. */
export const timesShown = (v: number, x: number) => Math.sign(v) * Number(Math.abs(v).toFixed(3)) * x;
/** Rupees as the table prints them (whole rupees), times x. */
const rupeesTimesShown = (v: number, x: number) => Math.sign(v) * Math.round(Math.abs(v)) * x;

export const TRADED_TITLE = "Days on which it closed a trade: one for each box of its Daily performance";
export const AVG_RET_TITLE = "Total return divided by the trading days (arithmetic, not compounded)";
export const AVG_RS_TITLE = "Net P&L divided by the trading days";

/** `closed`: the closed trades the page knows it has, which already settles none and one. */
type Of = { id: string; mkt: string | null; closed: number };

/** The number alone, as the Status cell shows it; "…" while the strategy's trades are being read. */
export const TradedDays = memo(function TradedDays({ id, mkt, closed }: Of) {
  return <>{useTradedDays(id, mkt, closed) ?? "…"}</>;
});

/** A row's cells from Trading days on: the days, then its total return and its net P&L (closed and open) divided by them, each
 *  also times `lev` where the board has leverage columns (1 for an account that already trades at that leverage). */
export const TradedDayTds = memo(function TradedDayTds({ id, mkt, closed, net, capital, lev }: Of & {
  net: number | null | undefined; capital: number | null | undefined; lev?: number }) {
  const n = useTradedDays(id, mkt, closed), f = dailyFigures(net, capital, n);
  // an unread row has no value to sort by yet; one without a closed trade has none at all
  const wait = n == null ? "" : undefined;
  const td = (v: number | null, text: (v: number) => string) => <td className={tone(v)} data-sort={wait}>{n == null ? "…" : v == null ? "N/A" : text(v)}</td>;
  return (<>
    <td data-sort={wait}>{n ?? "…"}</td>
    {td(f.avgPct, (v) => pct(v, 3))}
    {lev != null && td(f.avgPct, (v) => pct(timesShown(v, lev), 3))}
    {td(f.avgRs, inr)}
    {lev != null && td(f.avgRs, (v) => inr(rupeesTimesShown(v, lev)))}
  </>);
});
