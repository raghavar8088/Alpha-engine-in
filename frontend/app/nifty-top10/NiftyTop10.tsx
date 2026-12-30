"use client";

// Indian Market Option Live Trading > Top 10 NIFTY Strategies (26 Dec 2026, the owner's ask: "add these 10 strategies to paper trading with
// 50k each, below the Indian Market Option Live Trading module create sub module, also add the backtest results of this"). PAPER MONEY: the
// ten highest-return strategies of round 2,000 of the NIFTY option search, each on its own Rs 50,000 paper account, buying options only and
// selling the same day. They trade on the Premium paper desk (premium-paper-service/nifty_top10.py) on real recorded quotes; this page reads
// their accounts from /api/premium-paper/accounts and never sends anything. Its own address, so the live module's switch never shows here.
// Backtest results: lib/niftyTop10Data.ts (generated from the study's saved results).
// 30 Dec 2026, the owner: every paper strategy in the Premium Strategies module too, and none taken away from here: that module's tab Indian Market >
// Top 10 NIFTY Strategies shows the same accounts on its own board, and T10Backtest below it.

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import PageHeader from "../../components/PageHeader";
import GlassPanel from "../../components/GlassPanel";
import ErrorBanner from "../../components/ErrorBanner";
import { refreshing } from "../../lib/api";
import DayByDay, { type DbdTarget } from "../premium-strategies/DayByDay";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import { analyse, type DbdTrade } from "../premium-strategies/dailyPnl";
import { DayStrip, WinLossBar, dayCounts, loadTrades } from "../premium-strategies/dailyStrip";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "../premium-strategies/EquitySpark";
import { T10, T10_DAYS } from "../../lib/niftyTop10Data";
import { T10_CAPITAL, T10_START, dayTable, fetchTop10, utcMs, type Cell, type DayTable, type T10Account } from "../../lib/niftyTop10";

const POLL_MS = 60_000;
const IST = "Asia/Kolkata";
const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
const WEEK = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
const ALL = T10.length * T10_CAPITAL;

const num = (v: number, dp = 0) => v.toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp });
const inr = (v: number | null | undefined, dp = 0) => (v == null || !Number.isFinite(v) ? "—" : `₹${num(v, dp)}`);
const sign = (v: number) => (v > 0 ? "+" : v < 0 ? "−" : "");
const sinr = (v: number | null | undefined, dp = 0) => (v == null || !Number.isFinite(v) ? "—" : `${sign(v)}₹${num(Math.abs(v), dp)}`);
/** The shared day boxes, month and equity cells call `money(n, signed)`: the second argument is not used. */
const money = (v: number) => sinr(v);
const spct = (v: number | null | undefined, dp = 1) => (v == null || !Number.isFinite(v) ? "—" : `${sign(v)}${num(Math.abs(v), dp)}%`);
const pct = (v: number | null | undefined, dp = 0) => (v == null || !Number.isFinite(v) ? "—" : `${num(v, dp)}%`);
/** Rupees in words once they are long: ₹328.2 crore, ₹53.8 lakh. */
const big = (v: number) => (Math.abs(v) >= 1e7 ? `₹${num(Math.abs(v) / 1e7, 1)} crore` : Math.abs(v) >= 1e5 ? `₹${num(Math.abs(v) / 1e5, 1)} lakh` : `₹${num(Math.abs(v))}`);
const sbig = (v: number) => `${sign(v)}${big(v)}`;
const tone = (v: number | null | undefined) => (v == null ? "" : v > 0 ? "g" : v < 0 ? "l" : "");
const dayLabel = (d: string) => `${WEEK[new Date(`${d}T00:00:00Z`).getUTCDay()]} ${Number(d.slice(8, 10))} ${MONTHS[Number(d.slice(5, 7)) - 1]}`;
const monthLabel = (m: string) => `${MONTHS[Number(m.slice(5, 7)) - 1]} ${m.slice(0, 4)}`;
const at = (sec: number | null | undefined) =>
  sec ? new Date(sec * 1000).toLocaleTimeString("en-IN", { timeZone: IST, hour: "2-digit", minute: "2-digit", hour12: false }) : "—";
/** Why a trade closed, in words. */
const WHY: Record<string, string> = { time: "Its time was up", stop: "Stop", "moved stop": "Stop, moved up", target: "Target", "opposite signal": "Opposite signal" };
const why = (r: string | null | undefined) => { const k = (r ?? "").replace(" (price estimated)", ""); return `${WHY[k] ?? k}${r?.endsWith("(price estimated)") ? " (price estimated)" : ""}`; };
const istDay = (ms: number) => new Date(ms + 330 * 60_000).toISOString().slice(0, 10);

/** A head cell with this mark gets no sort arrows (SortableTables): put it in every cell of a table that keeps its own order. */
const NoSort = () => <span data-sort-mark="" hidden />;

/** Rupees over percent: one strategy on one day, or all ten. */
function MoneyCell({ c, words = false }: { c: Cell; words?: boolean }) {
  if (!c) return <span className="t10-dim">—</span>;
  return <><b className={tone(c.pnl)}>{words ? sbig(c.pnl) : sinr(c.pnl)}</b><small className={tone(c.pnl)}>{spct(c.ret)}</small></>;
}

/** Day by day: the ten side by side, all ten together in the last column, then the total and the average of a day. */
function DayMatrix({ t, avgLabel }: { t: DayTable; avgLabel: string }) {
  const row = (r: DayTable["sum"], label: string, cls = "") => (
    <tr key={r.day} className={cls}>
      <th scope="row">{label}</th>
      {r.cells.map((c, i) => <td key={T10[i].id}><MoneyCell c={c} /></td>)}
      <td className="t10-all"><MoneyCell c={r.total} /></td>
    </tr>
  );
  return (
    <div className="t10-scroll">
      <table className="t10-m">
        <thead><tr><th>Day<NoSort /></th>{T10.map((s) => <th key={s.id}>{s.no}. {s.name}<NoSort /></th>)}<th>All ten<NoSort /></th></tr></thead>
        <tbody>{t.rows.map((r) => row(r, dayLabel(r.day)))}</tbody>
        <tfoot>{row(t.sum, "Total", "t10-sum")}{row(t.avg, avgLabel, "t10-sum")}</tfoot>
      </table>
    </div>
  );
}

const NO_ACC: (T10Account | null)[] = T10.map(() => null);
const NO_TRADES: DbdTrade[][] = T10.map(() => []);

/** `got`, `gotTrades`: null until they have been read once; until then the page says so and shows no number it does not know. */
function Paper({ got, gotTrades, now, onDetails }: { got: (T10Account | null)[] | null; gotTrades: DbdTrade[][] | null; now: number; onDetails: (i: number) => void }) {
  const acc = got ?? NO_ACC, trades = gotTrades ?? NO_TRADES;
  const waiting = now < Date.parse(T10_START);
  const today = istDay(now);
  const books = useMemo(() => trades.map((ts) => ts.filter((t) => !t.open && !t.skip && t.date).map((t) => ({ day: t.date, pnl: t.pnl ?? 0 }))), [trades]);
  const days = useMemo(() => [...new Set(books.flat().map((x) => x.day))].sort(), [books]);
  const table = useMemo(() => dayTable(days, books, T10_CAPITAL), [days, books]);
  const strips = useMemo(() => trades.map((ts) => analyse(ts, T10_CAPITAL).days.map((d) => ({ date: d.date, pnl: d.pnl, trades: d.trades, wins: d.wins }))), [trades]);
  const closed = useMemo(() => trades.flatMap((ts, i) => ts.filter((t) => !t.open && !t.skip).map((t) => ({ ...t, i })))
    .sort((a, b) => (b.exit_t ?? 0) - (a.exit_t ?? 0)), [trades]);
  const open = acc.flatMap((a, i) => (a?.positions ?? []).map((p) => ({ ...p, i })));
  const todayOf = (a: T10Account | null) => (a && istDay(utcMs(a.updated_at)) === today ? a.today_pnl : null);
  const equity = acc.reduce((s, a) => s + (a?.equity ?? T10_CAPITAL), 0);
  const day = acc.some((a) => todayOf(a) != null) ? acc.reduce((s, a) => s + (todayOf(a) ?? 0), 0) : null;
  const real = acc.reduce((s, a) => s + (a?.realised ?? 0), 0);
  const n = acc.reduce((s, a) => s + (a?.closed ?? 0), 0);
  const won = acc.reduce((s, a) => s + (a?.wins ?? 0), 0);
  const last = Math.max(0, ...acc.map((a) => utcMs(a?.updated_at)));

  return (
    <>
      <div className="t10-note" role="note">
        <b>PAPER MONEY</b>
        {now > 0 && (waiting ? <span><b>Starts on Monday 28 Dec 2026 at 9:15.</b> Earlier days are not filled in.</span>
          : <span>Trading since Monday 28 Dec 2026, 9:15</span>)}
        <span>{T10.length} accounts of {inr(T10_CAPITAL)}</span>
        <span>New numbers every 5 to 12 minutes while the market is open</span>
        {last > 0 && now > 0 && !waiting && <span>Last: {dayLabel(istDay(last))}, {at(last / 1000)}</span>}
      </div>

      <div className="t10-tiles">
        <div className="t10-tile"><span>All ten accounts now</span><b>{got ? inr(equity) : "…"}</b><small>{got ? <>started at {inr(ALL)}, <em className={tone(equity - ALL)}>{spct((100 * (equity - ALL)) / ALL, 2)}</em></> : "loading"}</small></div>
        <div className="t10-tile"><span>Today&apos;s profit or loss</span><b className={tone(day)}>{got ? sinr(day) : "…"}</b><small>{!got ? "loading" : day == null ? "no trading yet today" : `${spct((100 * day) / Math.max(equity - day, 1), 2)} of the ten accounts`}</small></div>
        <div className="t10-tile"><span>Closed trades, profit or loss</span><b className={tone(n ? real : null)}>{!got ? "…" : n ? sinr(real) : "—"}</b><small>{!got ? "loading" : n ? `${spct((100 * real) / ALL, 2)} · ${n} trades, ${pct((100 * won) / n)} won` : "no closed trade yet"}</small></div>
        <div className="t10-tile"><span>Open trades</span><b>{got ? open.length : "…"}</b><small className={tone(open.reduce((s, p) => s + p.pnl, 0))}>{!got ? "loading" : open.length ? `${sinr(open.reduce((s, p) => s + p.pnl, 0))} now` : "none"}</small></div>
      </div>

      <GlassPanel title="The ten accounts" note="after Angel One's charges">
        <div className="t10-scroll">
          <table className="t10-t">
            <thead>
              <tr>
                <th>Strategy</th><th className="r">Account now</th><th className="r">Profit or loss</th><th className="r">Return %</th><th className="r">Today</th>
                <th className="r">Trades</th><th className="r">Won %</th><th className="r">Worst fall %</th><th className="r">Open now</th>
                <th title="One box a day with a closed trade, oldest first: green in profit, red in loss. Hover a box for its date, rupees and return on ₹50,000">Daily performance</th>
                <th title={MONTH_HEAD_TITLE}>Monthly performance</th><th title={EQ_HEAD_TITLE}>Equity curve</th>
                <th className="r">Win days</th><th className="r">Loss days</th><th>Win/Loss %</th>
              </tr>
            </thead>
            <tbody>
              {T10.map((s, i) => {
                const a = acc[i];
                const ds = strips[i] ?? [];
                const dc = dayCounts(ds);
                const any = !!a && a.closed + a.open > 0;
                const net = a ? a.equity - T10_CAPITAL : null;
                return (
                  <tr key={s.id}>
                    <td className="t10-name">
                      <RowPickMark pick={{ board: "top10", id: s.id, code: s.name, capital: T10_CAPITAL, days: gotTrades ? ds : null, net: a?.realised, trades: a?.closed,
                        stamp: a?.updated_at, load: () => (any ? loadTrades(a.id, a.updated_at) : Promise.resolve([])) }} />
                      <b>{s.no}. {s.name}</b>
                      <div className="t10-dim">Buys {s.buys}. {s.when.charAt(0).toUpperCase() + s.when.slice(1)}.</div>
                      {any && <button type="button" className="t10-btn" onClick={() => onDetails(i)}>View all details</button>}
                    </td>
                    <td className={`r ${tone(any ? net : null)}`}>{got ? inr(a?.equity ?? T10_CAPITAL) : "…"}</td>
                    <td className={`r ${tone(any ? net : null)}`}>{any ? sinr(net) : "—"}</td>
                    <td className={`r ${tone(any ? net : null)}`}>{any ? spct(a.return_pct, 2) : "—"}</td>
                    <td className={`r ${tone(any ? todayOf(a) : null)}`}>{any ? sinr(todayOf(a)) : "—"}</td>
                    <td className="r">{got ? a?.closed ?? 0 : "…"}</td>
                    <td className="r">{pct(a?.win_rate)}</td>
                    <td className="r">{any ? pct(a.max_dd_pct, 1) : "—"}</td>
                    <td className={`r ${tone(a?.open ? a.unrealised : null)}`}>{a?.open ? sinr(a.unrealised) : "—"}</td>
                    <td className="t10-dayc" data-lb-days="ready">{ds.length ? <DayStrip days={ds} max={12} capital={T10_CAPITAL} money={money} /> : <span className="t10-dim">{gotTrades ? "no closed trade yet" : "…"}</span>}</td>
                    <MonthEquityTds id={s.id} label={`${s.no}. ${s.name}`} days={ds} state="ready" capital={T10_CAPITAL} money={money} />
                    <td className="r g">{dc.n ? dc.up : "—"}</td>
                    <td className="r l">{dc.n ? dc.down : "—"}</td>
                    <td className="t10-dayc">{ds.length ? <WinLossBar days={ds} /> : "—"}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="t10-foot">
          Each strategy puts its whole account into every trade (the 9:35 high: 75%), in whole lots of 65, and keeps its profit in the account. It buys at the best
          offer and sells at the best bid that this app records every minute; a target fills at its price, a stop a little below its own. When the money no longer
          pays for one lot, the strategy stops by itself.
        </p>
      </GlassPanel>

      {open.length > 0 && (
        <GlassPanel title="Open trades" note={`${open.length} open`}>
          <div className="t10-scroll">
            <table className="t10-t">
              <thead><tr><th>Strategy</th><th>Option</th><th className="r">Lots</th><th className="r">Money in</th><th className="r">Bought at</th><th className="r">Now</th><th className="r">Profit or loss</th><th className="r">%</th><th className="r">Stop</th><th className="r">Target</th><th className="r">Since</th></tr></thead>
              <tbody>
                {open.map((p) => (
                  <tr key={`${p.i}-${p.entry_t}`}>
                    <td><b>{T10[p.i].no}. {T10[p.i].name}</b></td><td className="t10-mono">{p.sym}</td><td className="r">{num(p.qty / 65)}</td><td className="r">{inr(p.value)}</td>
                    <td className="r">{inr(p.entry, 2)}</td><td className="r">{inr(p.last, 2)}</td><td className={`r ${tone(p.pnl)}`}>{sinr(p.pnl)}</td>
                    <td className={`r ${tone(p.pnl)}`}>{spct((100 * p.pnl) / Math.max(p.value, 1))}</td><td className="r">{inr(p.stop, 2)}</td><td className="r">{inr(p.target, 2)}</td><td className="r">{at(p.entry_t)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </GlassPanel>
      )}

      <GlassPanel title="Day by day" note={table.rows.length ? `${table.up} days in profit, ${table.down} in loss` : undefined}>
        {table.rows.length === 0 ? <p className="t10-p t10-dim">{gotTrades ? "The first day appears here after the first closed trade." : "Loading…"}</p>
          : <>
            <DayMatrix t={{ ...table, rows: [...table.rows].reverse() }} avgLabel="Average a day" />
            <p className="t10-foot">Closed trades only. A day&apos;s % is of the account that morning; the total&apos;s % is of the money at the start.</p>
          </>}
      </GlassPanel>

      <GlassPanel title="Closed trades" note={closed.length ? `${closed.length}, newest first` : undefined}>
        {closed.length === 0 ? <p className="t10-p t10-dim">{gotTrades ? "No paper trade has closed yet." : "Loading…"}</p> : (
          <div className="t10-scroll">
            <table className="t10-t">
              <thead><tr><th>Day</th><th>Strategy</th><th>Option</th><th className="r">Lots</th><th className="r">Bought</th><th className="r">at</th><th className="r">Sold</th><th className="r">at</th><th className="r">Profit or loss</th><th className="r">% of the premium</th><th>Why it closed</th></tr></thead>
              <tbody>
                {closed.slice(0, 300).map((t) => {
                  const paid = (t.entry ?? 0) * (t.qty ?? 0);
                  return (
                    <tr key={t.id}>
                      <td data-sort={t.exit_t ?? 0}>{dayLabel(t.date)}</td><td><b>{T10[t.i].no}. {T10[t.i].name}</b></td><td className="t10-mono">{t.sym}</td><td className="r">{num((t.qty ?? 0) / 65)}</td>
                      <td className="r">{at(t.entry_t)}</td><td className="r">{inr(t.entry, 2)}</td><td className="r">{at(t.exit_t)}</td><td className="r">{inr(t.exit, 2)}</td>
                      <td className={`r ${tone(t.pnl)}`}>{sinr(t.pnl)}</td><td className={`r ${tone(t.pnl)}`}>{paid ? spct((100 * (t.pnl ?? 0)) / paid) : "—"}</td><td>{why(t.reason)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </GlassPanel>
    </>
  );
}

const BT_DAYS = dayTable(T10_DAYS, T10.map((s) => s.trades.map((t) => ({ day: t[0], pnl: t[7] }))), T10_CAPITAL);
const BT_MONTHS = T10[0].months.map((m) => m[0]);

function Backtest() {
  const [only, setOnly] = useState(0);              // 0: all ten
  const list = useMemo(() => T10.flatMap((s) => {
    let cash = T10_CAPITAL;
    return s.trades.map((t, k) => { const before = cash; cash += t[7]; return { s, t, k, before, after: cash }; });
  }).filter((x) => !only || x.s.no === only).sort((a, b) => (b.t[0] + b.t[2].padStart(5, "0")).localeCompare(a.t[0] + a.t[2].padStart(5, "0"))), [only]);
  const won = list.filter((x) => x.t[7] > 0).length;

  return (
    <>
      <GlassPanel title="The ten strategies" note="₹10,00,000 at the start, the whole account in every trade, profit kept in">
        <div className="t10-scroll">
          <table className="t10-t t10-res">
            <thead>
              <tr><th rowSpan={2}>Strategy<NoSort /></th><th colSpan={7} className="c">Last 2 years: 24 Dec 2024 to 24 Dec 2026 (chosen on these)<NoSort /></th><th colSpan={3} className="c t10-un">Years before: 3 Aug 2020 to 23 Dec 2024 (never seen)<NoSort /></th></tr>
              <tr>
                <th className="r">₹10 lakh became</th><th className="r">Return %</th><th className="r">Average month</th><th className="r">Worst fall</th><th className="r">Trades</th><th className="r">Won</th><th className="r">With 1 lot only</th>
                <th className="r t10-un">₹10 lakh became</th><th className="r t10-un">Return %</th><th className="r t10-un">With 1 lot only</th>
              </tr>
            </thead>
            <tbody>
              {T10.map((s) => (
                <tr key={s.id}>
                  <td><b>{s.no}. {s.name}</b></td>
                  <td className="r g">{big(s.two.end)}</td><td className="r g">{spct(s.two.ret, 0)}</td><td className="r g">{spct(s.two.avgMonth)}</td><td className="r l">−{pct(s.two.fall, 1)}</td>
                  <td className="r">{num(s.two.trades)}</td><td className="r">{pct(s.two.won)}</td><td className={`r ${tone(s.two.lot)}`}>{sinr(s.two.lot)}</td>
                  <td className="r l t10-un">{inr(s.unseen.end)}</td><td className="r l t10-un">{spct(s.unseen.ret)}</td><td className={`r t10-un ${tone(s.unseen.lot)}`}>{sinr(s.unseen.lot)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="t10-foot">
          Prices: 1-minute candles of NIFTY&apos;s weekly options (Dhan), bought and sold at the next minute&apos;s opening price with half a usual bid/ask gap, Angel One&apos;s charges
          included. A trade is at most a tenth of the last 5 minutes&apos; volume in that option. The crores come from putting a growing account into every trade; with one lot every
          time, the same trades made ₹1.4 to ₹2.6 lakh in the 2 years.
        </p>
      </GlassPanel>

      <GlassPanel title="Last 30 days, ₹50,000 each" note={`25 Nov to 24 Dec 2026: ${BT_DAYS.up} days in profit, ${BT_DAYS.down} in loss`}>
        <DayMatrix t={BT_DAYS} avgLabel="Average a day" />
        <p className="t10-foot">{inr(ALL)} became {inr(ALL + BT_DAYS.sum.total.pnl)}. More than half of the profit came on one day, 22 December ({sinr(BT_DAYS.rows.find((r) => r.day === "2026-12-22")?.total.pnl)}).
          These days are part of the 2 years the strategies were chosen on. A day&apos;s % is of the account that morning; the total&apos;s % is of the money at the start.</p>
      </GlassPanel>

      <GlassPanel title="Every trade of these 30 days" note={`${list.length} trades, ${won} won`}>
        <div className="t10-chips" role="group" aria-label="Show one strategy">
          <button type="button" className={only === 0 ? "on" : ""} aria-pressed={only === 0} onClick={() => setOnly(0)}>All ten</button>
          {T10.map((s) => <button type="button" key={s.id} className={only === s.no ? "on" : ""} aria-pressed={only === s.no} onClick={() => setOnly(s.no)}>{s.no}. {s.name}</button>)}
        </div>
        <div className="t10-scroll t10-tall">
          <table className="t10-t">
            <thead><tr><th>Day</th><th>Strategy</th><th>Option</th><th className="r">Lots</th><th className="r">Bought</th><th className="r">at</th><th className="r">Sold</th><th className="r">at</th><th className="r">Profit or loss</th><th className="r">% of the account</th><th className="r">Account after</th></tr></thead>
            <tbody>
              {list.map(({ s, t, k, before, after }) => (
                <tr key={`${s.id}-${k}`}>
                  <td data-sort={`${t[0]} ${t[2].padStart(5, "0")}`}>{dayLabel(t[0])}</td><td><b>{s.no}. {s.name}</b></td><td>{t[1]}</td><td className="r">{num(t[6])}</td><td className="r" data-sort={t[2].padStart(5, "0")}>{t[2]}</td><td className="r">{inr(t[4], 2)}</td><td className="r" data-sort={t[3].padStart(5, "0")}>{t[3]}</td><td className="r">{inr(t[5], 2)}</td>
                  <td className={`r ${tone(t[7])}`}>{sinr(t[7])}</td><td className={`r ${tone(t[7])}`}>{spct((100 * t[7]) / before)}</td><td className="r">{inr(after)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </GlassPanel>

      <GlassPanel title="Month by month" note="₹10,00,000 at the start, the whole account in every trade">
        <div className="t10-scroll">
          <table className="t10-m">
            <thead><tr><th>Month<NoSort /></th>{T10.map((s) => <th key={s.id}>{s.no}. {s.name}<NoSort /></th>)}</tr></thead>
            <tbody>
              {BT_MONTHS.map((m, k) => (
                <tr key={m}><th scope="row">{monthLabel(m)}</th>
                  {T10.map((s) => { const x = s.months[k]; return <td key={s.id}>{x[3] ? <><b className={tone(x[1])}>{spct(x[1])}</b><small className={tone(x[2])}>{sbig(x[2])}</small></> : <span className="t10-dim">—</span>}</td>; })}
                </tr>
              ))}
            </tbody>
            <tfoot><tr className="t10-sum"><th scope="row">Average month</th>{T10.map((s) => <td key={s.id}><b className={tone(s.two.avgMonth)}>{spct(s.two.avgMonth)}</b></td>)}</tr></tfoot>
          </table>
        </div>
        <p className="t10-foot">December 2024 has 5 trading days (from the 24th), December 2026 has 18 (to the 24th).</p>
      </GlassPanel>

      <GlassPanel title="How each strategy trades">
        <div className="t10-cards">
          {T10.map((s) => (
            <section key={s.id} className="t10-card">
              <h3>{s.no}. {s.name}</h3>
              <dl>
                <dt>Signal</dt><dd>{s.waits.charAt(0).toUpperCase() + s.waits.slice(1)}</dd>
                <dt>Buys</dt><dd>{s.buys.charAt(0).toUpperCase() + s.buys.slice(1)}, this week&apos;s expiry</dd>
                <dt>Sells</dt><dd>{s.out.charAt(0).toUpperCase() + s.out.slice(1)}</dd>
                <dt>Time</dt><dd>{s.when}</dd>
                <dt>Only if</dt><dd><ul>{s.needs.map((x) => <li key={x}>{x}</li>)}</ul></dd>
              </dl>
            </section>
          ))}
        </div>
        <p className="t10-foot">Points and option prices are for NIFTY at 25,000 and move with it.</p>
      </GlassPanel>
    </>
  );
}

/** The warning every view of these ten carries. */
const Warning = () => (
  <div className="t10-warn" role="note">
    <b>Not proven.</b> These ten were picked because they made the most on the last 2 years. On the 4 years and 5 months before, which the search had not seen, every one of them
    lost more than 99% of its account. The paper trades from 28 December are the real test.
  </div>
);

/** The backtest on its own, for the Premium Strategies module. */
export function T10Backtest() {
  return (
    <div className="t10">
      <Warning />
      <Backtest />
      <Styles />
    </div>
  );
}

export default function NiftyTop10() {
  const [tab, setTab] = useState<"paper" | "backtest">("paper");
  const [acc, setAcc] = useState<(T10Account | null)[] | null>(null);
  const [trades, setTrades] = useState<DbdTrade[][] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [dbd, setDbd] = useState<DbdTarget | null>(null);
  const closeDbd = useCallback(() => setDbd(null), []);
  const alive = useRef(true);
  const [now, setNow] = useState(0);                // set in the browser: the page is made ahead of time, before the start
  useEffect(() => {
    const tick = () => setNow(Date.now());
    tick();
    const t = setInterval(tick, 30_000);
    return () => clearInterval(t);
  }, []);

  const load = useCallback(async () => {
    try {
      const rows = await fetchTop10();
      if (!alive.current) return;
      setAcc(rows);
      const got = await Promise.all(rows.map((a) => (a && a.closed + a.open > 0 ? loadTrades(a.id, a.updated_at) : Promise.resolve([]))));
      if (!alive.current) return;
      setTrades(got);
      setError(null);
    } catch (e) {
      if (alive.current) setError(e instanceof Error ? e.message : String(e));
    }
  }, []);

  useEffect(() => {
    alive.current = true;
    load();
    const t = setInterval(load, POLL_MS);
    return () => { alive.current = false; clearInterval(t); };
  }, [load]);

  const handleRefresh = useCallback(async () => {
    setIsRefreshing(true);
    try { await refreshing(load); } finally { setIsRefreshing(false); }
  }, [load]);

  const openDetails = useCallback((i: number) => {
    const s = T10[i], name = `${s.no}. ${s.name}`, stamp = acc?.[i]?.updated_at ?? "";
    setDbd({ id: s.id, name, capital: T10_CAPITAL, market: "NIFTY options, paper", stamp,
      own: { load: () => loadTrades(s.id, stamp), basis: "its paper account's money at the start",
        source: "Calculated from this account's own paper trades, after Angel One's charges." },
      exportCtx: { source: { kind: "premium" }, module: "Top 10 NIFTY Strategies", strategies: [{ id: s.id, name, market: "NIFTY options" }], only: { id: s.id, name } } });
  }, [acc]);

  return (
    <div className="t10">
      <PageHeader
        onRefresh={handleRefresh}
        refreshing={isRefreshing}
        crumb="Indian Market Option Live Trading › Top 10 NIFTY Strategies"
        title="Top 10 NIFTY Strategies"
        subtitle={"PAPER MONEY. The ten strategies with the highest return of the 2,000-round NIFTY option search, each on its own ₹50,000 paper account. "
          + "They only buy options and sell them the same day. No real order is ever sent."}
      />

      {error && <ErrorBanner message={error} onRetry={() => { setError(null); handleRefresh(); }} />}

      <Warning />

      <div className="t10-tabs" role="tablist" aria-label="Top 10 NIFTY Strategies">
        <button type="button" role="tab" id="t10-tab-paper" aria-selected={tab === "paper"} aria-controls="t10-panel" onClick={() => setTab("paper")}>Paper trading</button>
        <button type="button" role="tab" id="t10-tab-backtest" aria-selected={tab === "backtest"} aria-controls="t10-panel" onClick={() => setTab("backtest")}>Backtest results</button>
      </div>

      <div className="t10-body" role="tabpanel" id="t10-panel" aria-labelledby={`t10-tab-${tab}`}>
        {tab === "paper" ? <Paper got={acc} gotTrades={trades} now={now} onDetails={openDetails} /> : <Backtest />}
      </div>

      {dbd && typeof document !== "undefined" && createPortal(<DayByDay target={dbd} onClose={closeDbd} />, document.body)}

      <Styles />
    </div>
  );
}

function Styles() {
  return (
    <style jsx global>{`
      .t10, .t10-body { display: flex; flex-direction: column; gap: 16px; min-width: 0; }
      .t10 .g { color: var(--gain); }
      .t10 .l { color: var(--loss); }
      .t10-dim { color: var(--text-muted); font-size: 12px; }
      .t10-p { margin: 14px 0; padding: 0 20px; font-size: 13px; line-height: 1.5; }
      .t10-warn { padding: 12px 16px; border-radius: 12px; border: 1px solid var(--warn-border); background: var(--warn-dim); color: var(--text); font-size: 13.5px; line-height: 1.55; }
      .t10-warn b { color: var(--warn); }
      .t10-tabs { display: flex; gap: 4px; padding: 4px; border-radius: 12px; border: 1px solid var(--panel-border); background: var(--canvas-soft); width: fit-content; max-width: 100%; }
      .t10-tabs button { padding: 9px 20px; border: 0; border-radius: 9px; background: transparent; color: var(--text-muted); font: inherit; font-size: 14px; font-weight: 700; cursor: pointer; }
      .t10-tabs button:hover { color: var(--text); }
      .t10-tabs button[aria-selected="true"] { background: var(--panel); color: var(--text); box-shadow: var(--shadow-sm); }
      .t10-tabs button:focus-visible, .t10-chips button:focus-visible, .t10-btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
      .t10-note { display: flex; flex-wrap: wrap; gap: 6px 18px; align-items: center; padding: 10px 14px; border-radius: 10px; border: 1px solid var(--panel-border);
                  background: var(--canvas-soft); font-size: 12.5px; color: var(--text); }
      .t10-note > b:first-child { color: var(--text-secondary); letter-spacing: 0.06em; }
      .t10-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; }
      .t10-tile { display: flex; flex-direction: column; gap: 3px; padding: 12px 14px; border-radius: 10px; background: var(--panel); border: 1px solid var(--panel-border); }
      .t10-tile span { font-size: 11.5px; color: var(--text-muted); font-weight: 700; }
      .t10-tile b { font-family: var(--font-data); font-size: 20px; }
      .t10-tile small { font-size: 11.5px; color: var(--text-muted); }
      .t10-tile small.g, .t10-tile em.g { color: var(--gain); }
      .t10-tile small.l, .t10-tile em.l { color: var(--loss); }
      .t10-tile em { font-style: normal; }
      .t10-scroll { overflow-x: auto; }
      .t10-tall { max-height: 560px; overflow-y: auto; }
      .t10-tall thead th { position: sticky; top: 0; background: var(--panel); z-index: 1; }
      .t10-t { width: 100%; border-collapse: collapse; font-size: 12.5px; }
      .t10-t th { text-align: left; font-size: 11.5px; color: var(--text-muted); padding: 9px 12px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
      .t10-t td { padding: 9px 12px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
      .t10-t tbody tr:last-child td { border-bottom: 0; }
      .t10-t .r { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
      .t10-t .c { text-align: center; }
      .t10-t td.mec-mon, .t10-t td.mec-eq { padding: 9px 12px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
      .t10-t .t10-mono { font-family: var(--font-data); white-space: nowrap; }
      .t10-t td.t10-dayc { min-width: 150px; white-space: normal; }
      .t10-dayc .ps-pos { color: var(--gain); }
      .t10-dayc .ps-neg { color: var(--loss); }
      .t10-res td, .t10-res th { font-size: 13px; }
      .t10-res .t10-un { background: var(--loss-dim); }
      .t10-name { min-width: 240px; max-width: 340px; }
      .t10-name .t10-dim { margin-top: 2px; line-height: 1.4; }
      @media (min-width: 900px) { .t10-t td.t10-name { position: sticky; left: 0; z-index: 1; background: var(--panel); } }
      .t10-btn { margin-top: 6px; padding: 3px 10px; border: 1px solid var(--panel-border); border-radius: 8px; background: var(--canvas-soft); color: var(--text-muted);
                 font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap; }
      .t10-btn:hover { border-color: var(--panel-border-hover); color: var(--text); }
      .t10-m { border-collapse: separate; border-spacing: 0; width: 100%; font-size: 12.5px; }
      .t10-m th, .t10-m td { padding: 7px 8px; border-bottom: 1px solid var(--panel-border); text-align: right; white-space: nowrap; font-variant-numeric: tabular-nums; }
      .t10-m thead th { font-size: 11.5px; line-height: 1.3; color: var(--text-muted); vertical-align: bottom; white-space: normal; }
      .t10-m th:first-child { position: sticky; left: 0; z-index: 1; background: var(--panel); text-align: left; font-weight: 700; color: var(--text); }
      .t10-m td b, .t10-m td small { display: block; }
      .t10-m td b { font-weight: 700; }
      .t10-m td small { font-size: 11px; color: var(--text-muted); }
      .t10-m td small.g { color: var(--gain); }
      .t10-m td small.l { color: var(--loss); }
      .t10-m .t10-all { background: var(--canvas-soft); }
      .t10-m .t10-sum td, .t10-m .t10-sum th { background: var(--canvas-soft); border-top: 1px solid var(--panel-border-hover); }
      .t10-chips { display: flex; flex-wrap: wrap; gap: 6px; padding: 12px 14px 4px; }
      .t10-chips button { padding: 5px 11px; border-radius: 999px; border: 1px solid var(--panel-border); background: var(--panel); color: var(--text-muted); font: inherit; font-size: 12px; font-weight: 700; cursor: pointer; }
      .t10-chips button:hover { border-color: var(--panel-border-hover); color: var(--text); }
      .t10-chips button.on { background: var(--brand-solid); border-color: var(--brand-solid); color: var(--on-brand); }
      .t10-cards { display: grid; grid-template-columns: repeat(auto-fill, minmax(320px, 1fr)); gap: 12px; padding: 14px; }
      .t10-card { padding: 14px 16px; border: 1px solid var(--panel-border); border-radius: 12px; background: var(--panel-tint); }
      .t10-card h3 { margin: 0 0 8px; font-size: 15px; }
      .t10-card dl { display: grid; grid-template-columns: 58px 1fr; gap: 6px 10px; margin: 0; font-size: 12.5px; line-height: 1.5; }
      .t10-card dt { color: var(--text-muted); font-weight: 700; }
      .t10-card dd { margin: 0; }
      .t10-card ul { margin: 0; padding-left: 16px; }
      .t10-foot { margin: 0; padding: 10px 20px 16px; font-size: 12px; line-height: 1.55; color: var(--text-muted); }
      @media (max-width: 640px) {
        .t10-tabs { width: 100%; }
        .t10-tabs button { flex: 1; padding: 10px 8px; }
        .t10-name { min-width: 170px; }
      }
    `}</style>
  );
}
