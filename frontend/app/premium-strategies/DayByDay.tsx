"use client";

// "View all details" on a Premium Strategies paper account (1 Dec 2026): the day-by-day P&L analysis the owner asked
// for, laid out as their example - daily profit and return on the fixed ₹10 lakh, a bar per day, the cumulative curve,
// the overall figures, a straight-line projection and the current run of days. It reads every trade of the account
// from /api/premium-paper/accounts/{id}/trades (500 a page) and computes in the browser (dailyPnl.ts); on a market tab
// it is that market's share of the account. Opens over the page, never as a table row: SortableTables reorders rows.
//
// 6 Dec 2026 (the owner's ask: "add this curve per strategy level also in the view all the details, even in the premium
// strategies, all the leaderboards in this application"): the Delta Exchange Live Trading page's equity panel opens it -
// this strategy's (or account's) curve with its Period picker, figures and what it counts - on every board that opens it.
import { openExport, type ExportContext } from "../../lib/strategyExport";
import { DownloadIcon, useExportReady } from "../../components/leaderboard/ExportPanel";
import { useEffect, useMemo, useRef, useState, type ReactNode } from "react";
import EquityCurve, { type EqKind, type EqSeries } from "../delta-live/EquityCurve";
import { REASON_LABEL, analyse, type DbdResult, type DbdTrade } from "./dailyPnl";
import { Consistency, DayCalendar, DayStrip, WinLossBar, dayCounts, loadTrades } from "./dailyStrip";
import { day, dollars, inr, istTime, istTime12, pct, price, rupees, tone } from "./format";
import { RiskBreakdown } from "./RiskRank";
import type { RiskRow } from "./rankEngine";

// stamp: the account's updated_at, so the panel shares the leaderboard column's read of the same account version
export type DbdTarget = { id: string; name: string; capital: number; mkt?: string | null; market?: string | null; channel?: string;
  stamp?: string;
  // its place on the board it was opened from (the risk-adjusted rank), shown as the "Strategy ranking" section
  risk?: { row: RiskRow; n: number };
  // a REAL-MONEY strategy of a Delta desk (2 Dec 2026, the Delta Exchange Live Trading module): its trades come from
  // `load` (deltaDays.ts), money is in dollars, a day is the IST day a real trade closed, and returns are on `capital` =
  // the most margin it held at one time (the desk's Return % basis). Absent: a Premium paper account, as before.
  // `angel` (5 Dec 2026, the Live Trading module): real RUPEE trades on Angel One instead - rupees, Angel's charges, and
  // `capital` = the desk's ceiling, the pool its strategies share; `lead` (after the amount), `basis` (the calendar's, with
  // the amount) and `label` (the figures table's) say so. Absent: Delta, as above. `source` (13 Dec 2026, the Indian
  // Market Option Live Trading module): its closing line about where the figures come from; absent, the Live Trading desk's.
  real?: { load: () => Promise<DbdTrade[]>; angel?: { lead: string; basis: string; label: string; source?: string } };
  // an account outside the Premium desk with its own trades in rupees (4 Dec 2026, the Fundamentally Strong Bull-Run
  // Stocks paper desk): its trades come from `load`, the paper wording and the rupee figures stay, and the modal brings
  // the same copied styles as the Delta one (it opens off the Premium page). `source` replaces the closing line about
  // where the figures come from. Absent: as before.
  // `usd` (6 Dec 2026, every leaderboard's View all details): its P&L is in dollars (a gold or crypto paper book).
  // `basis`: what `capital` is, after "Capital basis: ₹X, " (e.g. "the largest single position it took"), instead of
  // the Premium desk's fixed daily capital; absent: that, with ₹10 lakh when no capital is given.
  // `trade` (25 Dec 2026, the Gold BACKTESTING module): a BACKTEST's record - what its trades are called ("backtest trade")
  // wherever the text says paper trade. With it, `note` is the sentence about its returns, `tip` the Return card's, and
  // `unit` what Qty counts ("oz"). Absent: as before.
  own?: { load: () => Promise<DbdTrade[]>; source?: string; usd?: boolean; basis?: string;
    trade?: string; note?: string; tip?: string; unit?: string;
    money?: (n: number, signed?: boolean) => string;      // its rupees with paise where they are small (1 Jan 2027, the one-lot tab)
    h12?: boolean;                       // its trade times in 12 hours (28 Dec 2026, the Telegram signals page)
    until?: string };                    // the record's last day, when it ended before today (a backtest)
  // the same module: its buttons beside Close, its own sections after the tiles (`extra`) and after the trade history
  // (`more`), and a wider box for the longer trade history. Absent: as before.
  acts?: ReactNode; extra?: ReactNode; more?: ReactNode; wide?: boolean;
  // 7 Dec 2026 (the Strategy Data Export): this strategy's Export button - its source as the export server reads it.
  // Absent on a Premium paper account: derived (the account, or its one market); absent elsewhere: no button.
  exportCtx?: ExportContext };

/** The days of an analysis as the equity panel reads them. */
const eqDays = (r: DbdResult) => r.days.map((d) => ({ date: d.date, pnl: d.pnl, trades: d.trades, wins: d.wins }));

/** How long a trade was held: "45 min", "3 h 20 min", "2 d 4 h". */
export function heldText(sec: number | null | undefined): string {
  if (sec == null) return "—";
  const m = Math.round(sec / 60);
  if (m < 60) return `${m} min`;
  const h = Math.floor(m / 60);
  if (h < 24) return m % 60 ? `${h} h ${m % 60} min` : `${h} h`;
  return h % 24 ? `${Math.floor(h / 24)} d ${h % 24} h` : `${h / 24} d`;
}

/** The Export button's context: the caller's, or a Premium paper account's own. */
function exportOf(target: DbdTarget): ExportContext | null {
  if (target.exportCtx) return target.exportCtx;
  if (target.real || target.own) return null;
  const id = target.mkt ? `${target.id}|${target.mkt}` : target.id;
  return { source: { kind: "premium" }, module: "Premium Strategies", strategies: [{ id, name: target.name, market: target.market ?? undefined }],
    only: { id, name: target.name } };
}

export default function DayByDay({ target, onClose }: { target: DbdTarget; onClose: () => void }) {
  const [trades, setTrades] = useState<DbdTrade[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [hover, setHover] = useState<number | null>(null);
  const box = useRef<HTMLDivElement>(null);
  const exportReady = useExportReady();

  const real = target.real ?? null;
  const own = target.own ?? null;
  useEffect(() => {
    let live = true;
    (real ? real.load() : own ? own.load() : loadTrades(target.id, target.stamp ?? ""))
      .then((out) => { if (live) { setTrades(out); setError(null); } })
      .catch((e) => { if (live) setError(e instanceof Error ? e.message : `Could not read this ${real ? "strategy" : "account"}'s trades.`); });
    return () => { live = false; };
  }, [target.id, target.stamp, real, own]);
  // money: rupees on a paper account and on Angel One (Live Trading); dollars on a real-money Delta strategy and on a
  // dollar paper book (own.usd)
  const angel = real?.angel ?? null;
  const usd = (!!real && !angel) || !!own?.usd;
  const ownBasis = !real && own?.basis ? own.basis : null;
  const bt = !real && own?.trade ? own.trade : null;      // a backtest: "backtest trade"
  const ownMoney = own?.money;
  const money = ownMoney ? (n: number) => ownMoney(n, true) : usd ? (n: number) => dollars(n) : inr;
  const bal = ownMoney ? (n: number) => ownMoney(n, false) : usd ? (n: number) => dollars(n, false) : rupees;
  const zero = usd ? "$0" : "₹0";
  const clock = own?.h12 ? istTime12 : istTime;

  useEffect(() => {
    const k = (e: KeyboardEvent) => { if (e.key === "Escape") onClose(); };
    window.addEventListener("keydown", k);
    box.current?.focus();
    return () => window.removeEventListener("keydown", k);
  }, [onClose]);

  const cap = real || ownBasis ? target.capital : target.capital || 1000000;
  const r = useMemo(() => (trades ? analyse(trades, cap, target.mkt) : null), [trades, cap, target.mkt]);
  const lakh = cap % 100000 === 0 ? ` (${cap / 100000} lakh)` : "";
  // a return, or "—" when there is no capital to take one on (a strategy with no position size recorded)
  const rp = (x: number | null | undefined, d = 4) => (cap ? pct(x, d) : "—");
  const year = r?.last ? r.last.slice(0, 4) : "";
  const maxAbs = r ? Math.max(1, ...r.days.map((d) => Math.abs(d.pnl))) : 1;
  // the trade history: every trade taken (this market's on a market tab), newest first; skipped signals only counted
  const history = useMemo(() => (trades ?? []).filter((t) => !t.skip && (!target.mkt || t.mkt === target.mkt))
    .sort((a, b) => (b.entry_t ?? 0) - (a.entry_t ?? 0)), [trades, target.mkt]);
  const skippedN = useMemo(() => (trades ?? []).filter((t) => t.skip && (!target.mkt || t.mkt === target.mkt)).length, [trades, target.mkt]);
  const manyMarkets = useMemo(() => new Set(history.map((t) => t.mkt)).size > 1, [history]);
  // a backtest's trades say more: a column for each fact they carry
  const has = useMemo(() => {
    const any = (f: (t: DbdTrade) => number | null | undefined) => history.some((t) => f(t) != null);
    return { stop: any((t) => t.stopPx), target: any((t) => t.targetPx), held: any((t) => t.heldSec), net: any((t) => t.netPct),
      cost: any((t) => t.costPct), after: any((t) => t.moneyAfter) };
  }, [history]);
  const strip = useMemo(() => (r ? r.days.map((d) => ({ date: d.date, pnl: d.pnl, trades: d.trades })) : []), [r]);
  const counts = dayCounts(strip);

  // the equity panel: this strategy's curve (on a market tab, that market's); an account trading several markets also
  // offers each market's own in its picker. "From the start" begins on the day its first trade opened; the Return card
  // takes the same capital basis as the figures here.
  const markets = useMemo(() => [...new Set(history.map((t) => t.mkt).filter((m): m is string => !!m))].sort(), [history]);
  const eqSeries = useMemo<EqSeries[]>(() => {
    if (!trades || !r) return [];
    const startOf = (mk: string | null | undefined) => {
      let t0: number | null = null;
      for (const t of trades) {
        if (t.skip || (mk && t.mkt !== mk) || !t.entry_t) continue;
        t0 = t0 === null ? t.entry_t : Math.min(t0, t.entry_t);
      }
      return t0;
    };
    const one = (key: string, label: string, x: DbdResult, mk: string | null | undefined): EqSeries => ({
      key, label, days: eqDays(x), openUsd: x.openPnl, openN: x.open, startedAt: startOf(mk),
      stats: { net: x.total, trades: x.trades, wins: x.wins, maxDd: null, basisUsd: cap || null },
    });
    const several = !target.mkt && markets.length > 1;
    const out = [one("all", several ? `${target.id} · all markets` : target.id, r, target.mkt)];
    if (several) for (const m of markets) out.push(one(`m:${m}`, m, analyse(trades, cap, m), m));
    return out;
  }, [trades, r, cap, target.id, target.mkt, markets]);
  const kind = useMemo<EqKind | undefined>(() => {
    if (real && !angel) return undefined;    // a Delta strategy: the panel's own real-money dollars and words
    const m = (v: number, signed?: boolean) => (ownMoney ? ownMoney(v, !!signed) : usd ? dollars(v, !!signed) : signed ? inr(v) : rupees(v));
    const b$ = (b: number) => (ownMoney ? ownMoney(b, false) : usd ? dollars(b, false) : rupees(b));
    if (angel) {
      return { money: m, unit: "INR", trade: "real trade", after: "after Angel One's charges", day: "IST day", lead: "Real money",
        returnTip: (b) => (b ? `Net P&L ÷ ${b$(b)}, ${angel.lead}.` : "No capital basis to take a return on.") };
    }
    return { money: m, unit: usd ? "USD" : "INR", trade: bt ?? "paper trade", after: "after all costs", day: "trading day", lead: bt ? "Backtest" : "Paper",
      returnTip: (b) => (!b ? "No capital basis to take a return on here."
        : own?.tip ? own.tip
        : ownBasis ? `Net P&L ÷ the capital basis (${b$(b)}), ${ownBasis}, with no compounding.`
          : `Net P&L ÷ the daily capital (${b$(b)}), with no compounding.`) };
  }, [real, angel, usd, ownBasis, bt, own?.tip, ownMoney]);
  // "on Nifty" only where the panel is one market of the account (a Premium market tab), not where `market` is context
  const oneMarket = target.mkt ? ` on ${target.market ?? target.mkt}` : "";
  const eqWhose = real ? "this strategy's closed real trades"
    : `this ${own ? "strategy" : "account"}'s closed ${bt ?? "paper trade"}s${oneMarket}`;

  // the cumulative curve: equity from the capital at the start through each day's end
  const W = 680, H = 200, L = 78, R = 14, T = 14, B = 26;
  const pts = r ? [{ date: "start", v: cap }, ...r.days.map((d) => ({ date: d.date, v: cap + d.cum }))] : [];
  const vals = pts.map((p) => p.v);
  const lo = Math.min(cap, ...vals), hi = Math.max(cap, ...vals), span = hi - lo || 1;
  const X = (i: number) => L + (pts.length > 1 ? (i / (pts.length - 1)) * (W - L - R) : 0);
  const Y = (v: number) => T + (1 - (v - lo) / span) * (H - T - B);
  const path = pts.map((p, i) => `${i ? "L" : "M"}${X(i).toFixed(1)},${Y(p.v).toFixed(1)}`).join("");
  const tickIdx = pts.length > 2 ? [...new Set([1, Math.round(pts.length / 3), Math.round((2 * pts.length) / 3), pts.length - 1])] : [];

  return (
    <div className="dbd-back" onClick={onClose} role="presentation">
      <div className={`dbd-box${real ? " dbd-real" : own ? " dbd-own" : ""}${target.wide ? " dbd-wide" : ""}`} ref={box} tabIndex={-1} role="dialog" aria-modal="true"
        aria-label={`Day-by-day P&L of ${target.id}`} onClick={(e) => e.stopPropagation()}>
        <div className="dbd-head">
          <div>
            <div className="dbd-title">Day-by-day P&amp;L analysis</div>
            <div className="dbd-who"><b>{target.id}</b> {target.name}{target.market ? ` · ${target.market}` : ""}{target.channel ? ` · ${target.channel}` : ""}</div>
          </div>
          <span className="dbd-acts">
            {target.acts}
            {exportReady && exportOf(target) && (
              <button type="button" className="ps-chip dbd-export" title="Download this strategy's complete performance: Excel, CSV or JSON"
                onClick={() => { const c = exportOf(target); if (c) openExport(c); }}>
                <DownloadIcon size={12} /> Export
              </button>
            )}
            <button className="ps-chip" onClick={onClose}>Close</button>
          </span>
        </div>

        {error ? <p className="ps-foot ps-neg">{error}</p> : !r ? <p className="ps-foot">{`Reading every trade of this ${real || bt ? "strategy" : "account"}…`}</p> : r.days.length === 0 && bt ? (<>
          <p className="ps-foot">{`No ${bt} closed in this period, so there is no day to show.`}</p>
          {target.extra}
          {target.more}
        </>) : r.days.length === 0 ? (
          <p className="ps-foot">No closed trade yet{target.market ? ` on ${target.market}` : ""}, so there is no day to show.{r.open ? ` ${r.open} position${r.open === 1 ? " is" : "s are"} open (${money(r.openPnl)}).` : ""}</p>
        ) : (<>
          <p className="dbd-lead">
            {real ? <>Capital basis: <b>{bal(cap)}</b>, {angel ? angel.lead : "the most margin this strategy held on Delta at one time"}</>
              : ownBasis ? <>Capital basis: <b>{bal(cap)}</b>, {ownBasis}</>
              : <>Daily deployed capital: <b>{bal(cap)}{lakh}</b></>}
            <br />Period: <b>{day(r.first!)}{r.first!.slice(0, 4) === year ? "" : ` ${r.first!.slice(0, 4)}`} – {day(r.last!)} {year}</b>
          </p>
          {angel ? (
            <p className="ps-foot">
              {`Real money on Angel One. Returns use the net P&L, after Angel's charges, of all ${r.trades} closed real trades, on `
                + "that capital basis with no compounding. A day is the IST day a real trade closed, as the desk's Daily P&L table "
                + "counts it; days with none are left out."}
            </p>
          ) : real ? (
            <p className="ps-foot">
              {`Real money on Delta Exchange. Returns use the net P&L, after Delta's fees, of all ${r.trades} closed real trades, on `
                + "that capital basis (the desk's Return % basis) with no compounding. A day is an IST day on which one of its real trades "
                + "closed, as the desk counts its Trading days; days with none are left out."}
            </p>
          ) : ownBasis && own?.note ? (
            <p className="ps-foot">{own.note}</p>
          ) : ownBasis ? (
            <p className="ps-foot">
              {`Returns use the net P&L, after all costs, of all ${r.trades} closed trades${target.market ? ` on ${target.market}` : ""}, on `
                + `that capital basis (${bal(cap)}) with no compounding. A day is a day this strategy closed a trade; days with no trade are left out.`}
            </p>
          ) : (
            <p className="ps-foot">
              Returns use the net P&amp;L, after all costs, of all {r.trades} closed trades{target.market ? ` on ${target.market}` : ""}, with the daily
              capital fixed at {bal(cap)} and no compounding. A day is a day this strategy closed a trade; days with no trade are left out.
            </p>
          )}

          <div className="pd-tiles dbd-tiles">
            <div className="pd-tile"><span className="ps-stat-label">Total net profit</span><span className={`pd-tile-val ${tone(r.total)}`}>{money(r.total)}</span></div>
            <div className="pd-tile"><span className="ps-stat-label">Total return</span><span className={`pd-tile-val ${tone(r.totalRet)}`}>{rp(r.totalRet, 4)}</span></div>
            <div className="pd-tile"><span className="ps-stat-label">Average daily return</span><span className={`pd-tile-val ${tone(r.avgDayRet)}`}>{rp(r.avgDayRet, 4)}</span></div>
            <div className="pd-tile"><span className="ps-stat-label">Trading days</span><span className="pd-tile-val">{r.days.length}</span></div>
            <div className="pd-tile"><span className="ps-stat-label">Average daily profit</span><span className={`pd-tile-val ${tone(r.avgDay)}`}>{money(r.avgDay ?? 0)}</span></div>
          </div>
          {target.extra}

          <div className="dbd-eq">
            <EquityCurve title={`Equity · ${target.id}`} pickLabel={eqSeries.length > 1 ? "Market" : "Strategy"} series={eqSeries}
              basis={eqWhose} kind={kind} until={own?.until}
              plotNote={`Cumulative net P&L of its closed ${real ? "real trade" : bt ?? "paper trade"}s${oneMarket} (${usd ? "USD" : "INR"})`} />
          </div>

          <h4 className="dbd-h">Daily performance</h4>
          <div className="dbd-strip-row">
            <DayStrip days={strip} capital={cap} money={money} />
            <span className="dbd-wl"><b className="ps-pos">{counts.up} win days</b> · <b className="ps-neg">{counts.down} loss days</b> <WinLossBar days={strip} /></span>
          </div>
          <p className="ps-foot dbd-tight">
            One box per {real ? "IST day on which one of its real trades closed" : "trading day with a closed trade"}, numbered with its day of the month and read oldest to latest - left
            to right, then the next row, under each month; the latest day is outlined. Green a day in profit, red a day in
            loss, grey a flat day. Hover a box for its date, trading-day number, net P&amp;L, daily return and trades.
          </p>

          <h4 className="dbd-h">Trading calendar</h4>
          <DayCalendar days={strip} capital={cap || undefined} money={money}
            basis={angel ? angel.basis : real ? `its most margin held at one time (${bal(cap)}, its Return % basis)`
              : ownBasis ? `the capital basis (${bal(cap)}, ${ownBasis})` : `the daily capital (${bal(cap)})`} />

          <h4 className="dbd-h">Daily consistency</h4>
          <Consistency days={strip} title={`${target.id} — Daily consistency`} />

          {target.risk && (<>
            <h4 className="dbd-h">Strategy ranking</h4>
            <RiskBreakdown row={target.risk.row} n={target.risk.n} />
          </>)}

          <h4 className="dbd-h">1. Daily profit and return percentage</h4>
          <div className="ps-scroll dbd-scroll">
            <table className="ps-table dbd-table">
              <thead><tr><th>Date</th><th>Trades</th><th>Won</th><th>Net P&amp;L</th><th>Daily return</th><th>Cumulative</th></tr></thead>
              <tbody>
                {r.days.map((d) => (
                  <tr key={d.date}>
                    <td>{day(d.date)}{d.provisional ? <span className="dbd-prov" title="Today's bars are not final yet"> provisional</span> : null}</td>
                    <td>{d.trades}</td><td>{d.wins}</td>
                    <td className={tone(d.pnl)}>{money(d.pnl)}</td>
                    <td className={tone(d.ret)}>{rp(d.ret, 4)}</td>
                    <td className={tone(d.cum)}>{money(d.cum)}</td>
                  </tr>
                ))}
              </tbody>
              <tfoot><tr><td>Total</td><td>{r.trades}</td><td>{r.wins}</td><td className={tone(r.total)}>{money(r.total)}</td><td className={tone(r.totalRet)}>{rp(r.totalRet, 4)}</td><td /></tr></tfoot>
            </table>
          </div>

          <h4 className="dbd-h">2. Daily P&amp;L</h4>
          <div className="dbd-bars" role="img" aria-label="Net P&L of each day: profit to the right, loss to the left">
            {r.days.map((d) => (
              <div key={d.date} className="dbd-bar-row">
                <span className="dbd-bar-day">{day(d.date)}</span>
                <span className="dbd-bar-track">
                  <span className="dbd-bar-half dbd-left">{d.pnl < 0 && <i className="dbd-bar neg" style={{ width: `${(100 * -d.pnl) / maxAbs}%` }} />}</span>
                  <span className="dbd-bar-half">{d.pnl > 0 && <i className="dbd-bar pos" style={{ width: `${(100 * d.pnl) / maxAbs}%` }} />}</span>
                </span>
                <span className={`dbd-bar-val ${tone(d.pnl)}`}>{money(d.pnl)}</span>
              </div>
            ))}
          </div>

          <h4 className="dbd-h">3. Cumulative profit growth</h4>
          <p className="ps-foot dbd-tight">{real || ownBasis ? "Capital basis" : "Starting capital"} {bal(cap)} → {bal(cap + r.total)}</p>
          <svg viewBox={`0 0 ${W} ${H}`} className="ps-curve-svg" role="img"
            aria-label={`Equity from ${bal(cap)} to ${bal(cap + r.total)}`}
            onMouseMove={(e) => {
              const b = e.currentTarget.getBoundingClientRect();
              const px = ((e.clientX - b.left) / b.width) * W;
              setHover(Math.max(0, Math.min(pts.length - 1, Math.round(((px - L) / (W - L - R)) * (pts.length - 1)))));
            }} onMouseLeave={() => setHover(null)}>
            <line x1={L} x2={W - R} y1={Y(cap)} y2={Y(cap)} className="ps-zero" />
            <text x={L - 6} y={Y(hi) + 3} textAnchor="end" className="ps-tick">{money(hi - cap)}</text>
            <text x={L - 6} y={Y(cap) + 3} textAnchor="end" className="ps-tick">{zero}</text>
            {lo < cap && <text x={L - 6} y={Y(lo) + 3} textAnchor="end" className="ps-tick">{money(lo - cap)}</text>}
            <path d={path} className="ps-line" />
            <text x={X(0)} y={H - 7} className="ps-tick">Start</text>
            {tickIdx.map((i) => <text key={i} x={X(i)} y={H - 7} textAnchor={i === pts.length - 1 ? "end" : "middle"} className="ps-tick">{day(pts[i].date)}</text>)}
            {hover != null && (<>
              <line x1={X(hover)} x2={X(hover)} y1={T} y2={H - B} className="ps-cross" />
              <circle cx={X(hover)} cy={Y(pts[hover].v)} r={4} className="ps-dot" />
            </>)}
          </svg>
          <div className="ps-curve-tip">
            {hover != null ? (<><b>{hover === 0 ? "Start" : day(pts[hover].date)}</b>: {bal(pts[hover].v)}, {money(pts[hover].v - cap)} since the start</>)
              : <span className="ps-faint">Hover the line for any day</span>}
          </div>

          <h4 className="dbd-h">4. Overall strategy performance</h4>
          <div className="ps-scroll dbd-scroll">
            <table className="ps-table dbd-table dbd-metrics">
              <thead><tr><th>Metric</th><th>Result</th></tr></thead>
              <tbody>
                <tr><td>{angel ? angel.label : real ? "Capital basis (most margin held at once)" : ownBasis ? "Capital basis" : "Daily capital"}</td><td>{bal(cap)}</td></tr>
                <tr><td>Total trading days</td><td>{r.days.length}</td></tr>
                <tr><td>Total trades</td><td>{r.trades}</td></tr>
                <tr><td>Winning trades</td><td>{r.wins}</td></tr>
                <tr><td>Losing trades</td><td>{r.losses}{r.flat ? ` (and ${r.flat} at exactly ${zero})` : ""}</td></tr>
                <tr><td>Trade win rate</td><td>{r.winRate == null ? "—" : `${r.winRate.toFixed(2)}%`}</td></tr>
                <tr><td>Profitable days</td><td>{r.upDays}</td></tr>
                <tr><td>Loss-making days</td><td>{r.downDays}{r.flatDays ? ` (and ${r.flatDays} flat)` : ""}</td></tr>
                <tr><td>Daily win rate</td><td>{r.dayWinRate == null ? "—" : `${r.dayWinRate.toFixed(2)}%`}</td></tr>
                <tr><td>Best day{r.best ? ` – ${day(r.best.date)}` : ""}</td><td className={tone(r.best?.pnl)}>{r.best ? money(r.best.pnl) : "—"}</td></tr>
                <tr><td>Worst day{r.worst ? ` – ${day(r.worst.date)}` : ""}</td><td className={tone(r.worst?.pnl)}>{r.worst ? money(r.worst.pnl) : "—"}</td></tr>
                <tr><td>Peak cumulative profit</td><td className={tone(r.peak)}>{r.peak > 0 ? `${money(r.peak)} (${day(r.peakDate!)})` : "never above the start"}</td></tr>
                <tr><td>Current cumulative profit</td><td className={tone(r.total)}>{money(r.total)}</td></tr>
                <tr><td>Maximum day-end drawdown</td><td className={r.maxDd > 0 ? "ps-neg" : ""}>{bal(r.maxDd)}</td></tr>
                <tr><td>{real || ownBasis ? "Drawdown relative to the capital basis" : "Drawdown relative to initial capital"}</td><td>{r.maxDdPct.toFixed(4)}%</td></tr>
                <tr><td>Total return</td><td className={tone(r.totalRet)}>{rp(r.totalRet, 4)}</td></tr>
                <tr><td>Average daily return</td><td className={tone(r.avgDayRet)}>{rp(r.avgDayRet, 4)}</td></tr>
              </tbody>
            </table>
          </div>

          <h4 className="dbd-h">5. Projection</h4>
          <p className="ps-foot dbd-tight">If the same average day continued, without compounding:</p>
          <div className="ps-scroll dbd-scroll">
            <table className="ps-table dbd-table">
              <thead><tr><th>Trading period</th><th>Estimated profit</th><th>Return</th></tr></thead>
              <tbody>
                {r.projection.map((p) => (
                  <tr key={p.days}><td>{p.days} day{p.days === 1 ? "" : "s"}</td><td className={tone(p.pnl)}>{money(p.pnl)}</td><td className={tone(p.ret)}>{rp(p.ret, 4)}</td></tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="ps-foot">These are arithmetic projections of the average day so far, not expected or guaranteed returns.</p>

          <h4 className="dbd-h">6. Key observation</h4>
          <ul className="dbd-obs">
            <li>
              {r.total > 0 ? "The strategy is in profit over these days" : r.total < 0 ? "The strategy is in loss over these days" : "The strategy is flat over these days"}
              {r.streak && r.streak.days > 1 && r.streak.kind !== "flat"
                ? `, and its last ${r.streak.days} trading days were all ${r.streak.kind === "up" ? "profitable" : "loss-making"} (${money(r.streak.pnl)}).`
                : r.streak ? `; its latest day (${day(r.last!)}) was ${r.streak.kind === "up" ? "profitable" : r.streak.kind === "down" ? "loss-making" : "flat"} (${money(r.days[r.days.length - 1].pnl)}).` : "."}
            </li>
            {r.peak > 0 && <li>Peak profit on {day(r.peakDate!)}: {money(r.peak)}.</li>}
            {r.peak > 0 && r.givenBack > 0 && (
              <li>Given back since that peak: {bal(r.givenBack)}, {r.givenBackPct!.toFixed(2)}% of it; {r.total >= 0 ? `profit left: ${money(r.total)}` : `now ${money(r.total)} below the start`}.</li>
            )}
            <li>
              Trade win rate {r.winRate == null ? "—" : `${r.winRate.toFixed(2)}%`} and daily win rate {r.dayWinRate == null ? "—" : `${r.dayWinRate.toFixed(2)}%`}.
              {r.days.length < 60 ? ` ${r.days.length} trading day${r.days.length === 1 ? " is" : "s is"} a small sample for judging whether this lasts.` : ""}
            </li>
            {r.open > 0 && <li>{r.open} position{r.open === 1 ? " is" : "s are"} still open ({money(r.openPnl)} at the last price); they count in no day until they close.</li>}
          </ul>

          <h4 className="dbd-h">7. Trade history ({history.length})</h4>
          <div className="ps-scroll dbd-scroll">
            <table className="ps-table dbd-table">
              <thead>
                <tr>
                  <th>Entered (IST)</th><th>Instrument</th>{manyMarkets && <th>Market</th>}<th>Side</th><th>{own?.unit ? `Qty (${own.unit})` : "Qty"}</th><th>Entry</th>
                  {has.stop && <th>Stop</th>}{has.target && <th>Target</th>}
                  <th>{bt ? "Exit" : "Exit / last"}</th><th>Left (IST)</th>{has.held && <th>Held</th>}{has.net && <th>Net %</th>}{has.cost && <th>Costs %</th>}
                  <th>Net P&amp;L</th>{has.after && <th>Money after</th>}<th>Why</th>
                </tr>
              </thead>
              <tbody>
                {history.map((t) => (
                  <tr key={t.id ?? `${t.mkt}-${t.sym}-${t.entry_t}-${t.side}`}>
                    <td data-sort={bt ? t.entry_t ?? "" : undefined}>{clock(t.entry_t)}</td>
                    <td>{t.sym ?? "—"}</td>
                    {manyMarkets && <td>{t.mkt ?? "—"}</td>}
                    <td>{(t.side ?? 0) > 0 ? "Long" : "Short"}</td>
                    <td>{t.qty ?? "—"}</td>
                    <td>{price(t.entry)}</td>
                    {has.stop && <td>{price(t.stopPx)}</td>}{has.target && <td>{price(t.targetPx)}</td>}
                    <td>{price(t.open ? t.last : t.exit)}</td>
                    <td data-sort={bt ? t.exit_t ?? "" : undefined}>{t.open ? "—" : clock(t.exit_t)}</td>
                    {has.held && <td data-sort={t.heldSec ?? ""}>{heldText(t.heldSec)}</td>}
                    {has.net && <td className={tone(t.netPct)}>{pct(t.netPct, 3)}</td>}{has.cost && <td>{t.costPct == null ? "—" : `${t.costPct < 0 ? "−" : ""}${Math.abs(t.costPct).toFixed(3)}%`}</td>}
                    <td className={tone(t.pnl)}>{money(t.pnl ?? 0)}</td>
                    {has.after && <td>{t.moneyAfter == null ? "—" : bal(t.moneyAfter)}</td>}
                    <td>{t.open ? "Open" : `${REASON_LABEL[t.reason ?? ""] ?? t.reason ?? "—"}${t.sealed === false ? " (provisional)" : ""}`}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          <p className="ps-foot">
            {angel ? "Every real trade here, newest first, net of Angel's charges; an open one shows its P&L now at the last price."
              : real ? "Every real trade of this strategy on this desk, newest first, after Delta's fees; an open one shows its P&L now at the last mark."
              : bt ? `Every ${bt} of this strategy${target.market ? ` on ${target.market}` : ""}, newest first, net of all costs.`
              : `Every trade this strategy took${target.market ? ` on ${target.market}` : ""}, newest first, net of all costs; an open one shows its last price.`}
            {skippedN ? ` ${skippedN} signal${skippedN === 1 ? " was" : "s were"} not taken (the account could not size ${skippedN === 1 ? "it" : "them"}) and ${skippedN === 1 ? "is" : "are"} not listed.` : ""}
          </p>
          {angel ? (
            <p className="ps-foot">{angel.source ?? "Calculated from the Live Trading desk's own records of its real trades on Angel One - the rows its Trade history lists."}</p>
          ) : real ? (
            <p className="ps-foot">{"Calculated from the desk's own records of this strategy's real trades on Delta Exchange."}</p>
          ) : own?.source ? (
            <p className="ps-foot">{own.source}</p>
          ) : (
            <p className="ps-foot">
              Calculated from this account&apos;s own paper trades as the desk recorded them. Days marked provisional hold trades of a session whose bars are
              not final yet; they are sealed after the close and never rewritten.
            </p>
          )}
          {target.more}
        </>)}
      </div>

      <style jsx global>{`
        /* the real-money (Delta) modal and an own-account one (.dbd-own) open on pages without the Premium page's styles:
           the ones they use, copied here. :where() adds no weight, so the .dbd-* rules below still win, and on the Premium
           page nothing here matches. */
        :where(.dbd-real, .dbd-own) .ps-foot { margin: 12px 0 0; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
        :where(.dbd-real, .dbd-own) .ps-faint { color: var(--text-faint); }
        :where(.dbd-real, .dbd-own) .ps-pos { color: var(--gain) !important; }
        :where(.dbd-real, .dbd-own) .ps-neg { color: var(--loss) !important; }
        :where(.dbd-real, .dbd-own) .ps-chip { background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted);
          padding: 6px 12px; border-radius: 8px; font-size: 12px; font-weight: 700; cursor: pointer; }
        :where(.dbd-real, .dbd-own) .ps-stat-label { font-size: 10.5px; color: var(--text-faint); font-weight: 700; }
        :where(.dbd-real, .dbd-own) .pd-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }
        :where(.dbd-real, .dbd-own) .pd-tile { display: flex; flex-direction: column; gap: 4px; padding: 14px 16px; border-radius: 12px;
          background: var(--panel); border: 1px solid var(--panel-border); }
        :where(.dbd-real, .dbd-own) .pd-tile-val { font-size: 22px; font-weight: 800; color: var(--text); font-variant-numeric: tabular-nums; }
        :where(.dbd-real, .dbd-own) .ps-scroll { overflow-x: auto; }
        :where(.dbd-real, .dbd-own) .ps-table { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
        :where(.dbd-real, .dbd-own) .ps-table th { text-align: right; font-size: 10.5px; font-weight: 800; color: var(--text-muted);
          text-transform: uppercase; letter-spacing: 0.04em; padding: 8px 10px; border-bottom: 1px solid var(--panel-border);
          white-space: nowrap; position: sticky; top: 0; background: var(--panel); }
        :where(.dbd-real, .dbd-own) .ps-table td { text-align: right; padding: 8px 10px; border-bottom: 1px solid var(--panel-border);
          white-space: nowrap; color: var(--text); }
        :where(.dbd-real, .dbd-own) .ps-table th:first-child, :where(.dbd-real, .dbd-own) .ps-table td:first-child { text-align: left; }
        :where(.dbd-real, .dbd-own) .ps-table tbody tr:hover td { background: var(--canvas-soft); }
        :where(.dbd-real, .dbd-own) .ps-curve-svg { width: 100%; height: auto; display: block; margin-top: 6px; cursor: crosshair; }
        :where(.dbd-real, .dbd-own) .ps-zero { stroke: var(--panel-border-hover); stroke-width: 1; }
        :where(.dbd-real, .dbd-own) .ps-line { fill: none; stroke: var(--purple); stroke-width: 2; stroke-linejoin: round; stroke-linecap: round; }
        :where(.dbd-real, .dbd-own) .ps-cross { stroke: var(--text-faint); stroke-width: 1; }
        :where(.dbd-real, .dbd-own) .ps-dot { fill: var(--purple); stroke: var(--panel); stroke-width: 2; }
        :where(.dbd-real, .dbd-own) .ps-tick { font-size: 9.5px; fill: var(--text-faint); font-variant-numeric: tabular-nums; }
        :where(.dbd-real, .dbd-own) .ps-curve-tip { min-height: 18px; margin-top: 4px; font-size: 11.5px; color: var(--text-muted); }
        .dbd-back { position: fixed; inset: 0; z-index: 1000; background: rgba(8, 14, 30, 0.55); display: flex; justify-content: center;
                    align-items: flex-start; overflow-y: auto; padding: 32px 16px; }
        .dbd-box { width: 100%; max-width: 900px; background: var(--panel); border: 1px solid var(--panel-border); border-radius: 14px;
                   padding: 18px 22px 22px; color: var(--text); outline: none; box-shadow: 0 18px 50px rgba(0, 0, 0, 0.25); }
        .dbd-box.dbd-wide { max-width: 1240px; }
        .dbd-wide .dbd-head { flex-wrap: wrap; }
        .dbd-wide .dbd-acts { flex: 0 1 auto; flex-wrap: wrap; }
        .dbd-wide .ps-curve-svg { max-width: 860px; }
        .dbd-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; }
        .dbd-acts { display: inline-flex; gap: 6px; flex: none; }
        .dbd-export { display: inline-flex; align-items: center; gap: 5px; }
        .dbd-title { font-size: 17px; font-weight: 800; }
        .dbd-who { margin-top: 3px; font-size: 12.5px; color: var(--text-muted); }
        .dbd-lead { margin: 14px 0 0; font-size: 13px; line-height: 1.6; }
        .dbd-tiles { margin-top: 14px; }
        .dbd-eq { margin-top: 18px; }
        .dbd-h { margin: 22px 0 8px; font-size: 14px; font-weight: 800; }
        .dbd-tight { margin-top: 0; }
        .dbd-scroll { max-height: 460px; overflow-y: auto; }
        .dbd-table th, .dbd-table td { padding: 6px 10px; border-bottom: 1px solid var(--canvas-soft); text-align: right; white-space: nowrap; }
        .dbd-table th:first-child, .dbd-table td:first-child { text-align: left; }
        .dbd-table thead th { font-size: 10.5px; text-transform: uppercase; letter-spacing: .04em; color: var(--text-muted); }
        .dbd-table tfoot td { font-weight: 800; border-top: 2px solid var(--panel-border); }
        .dbd-metrics { max-width: 560px; }
        .dbd-prov { font-size: 10px; color: var(--text-faint); }
        .dbd-bars { display: flex; flex-direction: column; gap: 4px; }
        .dbd-bar-row { display: grid; grid-template-columns: 56px 1fr 92px; align-items: center; gap: 8px; font-size: 12px; }
        .dbd-bar-day { color: var(--text-muted); }
        .dbd-bar-track { display: grid; grid-template-columns: 1fr 1fr; height: 14px; border-left: 0; }
        .dbd-bar-half { display: flex; align-items: center; height: 100%; }
        .dbd-left { justify-content: flex-end; border-right: 1px solid var(--panel-border); }
        .dbd-bar { display: block; height: 10px; border-radius: 2px; min-width: 2px; }
        .dbd-bar.pos { background: var(--gain); }
        .dbd-bar.neg { background: var(--loss); }
        .dbd-bar-val { text-align: right; font-variant-numeric: tabular-nums; }
        .dbd-strip-row { display: flex; flex-direction: column; align-items: flex-start; gap: 10px; }
        .dbd-wl { display: inline-flex; align-items: center; gap: 10px; font-size: 12.5px; }
        .dbd-obs { margin: 0; padding-left: 20px; font-size: 13px; line-height: 1.65; }
        .dbd-open { margin-top: 5px; padding: 3px 10px !important; font-size: 11px !important; }
        @media (max-width: 600px) {
          .dbd-back { padding: 12px 8px; }
          .dbd-box { padding: 14px 14px 18px; }
          .dbd-bar-row { grid-template-columns: 48px 1fr 80px; }
        }
      `}</style>
    </div>
  );
}
