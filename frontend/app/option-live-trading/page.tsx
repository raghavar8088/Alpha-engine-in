"use client";

// Indian Market Option Live Trading (12 Dec 2026, the owner's ask): REAL MONEY on Angel One. Premium Strategies books
// copied into real NFO option orders: an index book's long buys the at-the-money call and its short the put. Option
// buying only since 16 Dec 2026 (AT2-03, a straddle seller, was taken off). Each strategy has its own switch and lots, like the Delta Exchange desk, and
// starts OFF. Backend: app/services/option_live_engine.py, /api/option-live.
// 1 Jan 2027 (the owner's ask): strategies are added from the Premium Strategies page, "+ Add to Option Live" under any
// Options & F&O strategy there (components/DeltaAddPick.tsx). They follow the desk's own ones here, each with its date and,
// once OFF, a Take off button.

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import PageHeader from "../../components/PageHeader";
import GlassPanel from "../../components/GlassPanel";
import ErrorBanner from "../../components/ErrorBanner";
import { refreshing } from "../../lib/api";
import DayByDay, { type DbdTarget } from "../premium-strategies/DayByDay";
import type { DbdTrade } from "../premium-strategies/dailyPnl";
import { DayStrip, WinLossBar, dayCounts, type StripDay } from "../premium-strategies/dailyStrip";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "../premium-strategies/EquitySpark";
import {
  closeAll,
  closePosition,
  fetchClosed,
  fetchDaily,
  fetchOrders,
  fetchSummary,
  removeStrategy,
  setStrategy,
  type Day,
  type OrderEvent,
  type Position,
  type Strategy,
  type Summary,
} from "../../lib/optionLive";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import { REAL_ANGEL } from "../../components/leaderboard/lbRegistry";

const POLL_MS = 10_000;
const SLOW_POLL_MS = 60_000;

const num = (v: number, dp = 0) => v.toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp });
const inr = (v: number | null | undefined, dp = 0) => (v == null || !Number.isFinite(v) ? "—" : `₹${num(v, dp)}`);
const sinr = (v: number | null | undefined) =>
  v == null || !Number.isFinite(v) ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}₹${num(Math.abs(v), 2)}`;
const pct = (v: number | null | undefined, dp = 1) => (v == null || !Number.isFinite(v) ? "—" : `${v.toFixed(dp)}%`);
const tone = (v: number | null | undefined) => (v == null ? "" : v > 0 ? "g" : v < 0 ? "l" : "");
const px = (v: number | null | undefined) => (v == null ? "—" : num(v, 2));
const IST = "Asia/Kolkata";
const hm = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleTimeString("en-IN", { timeZone: IST, hour: "2-digit", minute: "2-digit", second: "2-digit", hour12: false }) : "—";
/** An IST day (YYYY-MM-DD) as "1 Jan". */
const dayOf = (d: string) => (/^\d{4}-\d\d-\d\d$/.test(d) ? new Date(`${d}T12:00:00Z`).toLocaleDateString("en-IN", { day: "numeric", month: "short" }) : d);
const dayTime = (iso: string | null | undefined) =>
  iso ? new Date(iso).toLocaleString("en-IN", { timeZone: IST, day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", hour12: false }) : "—";

const MKT: Record<string, string> = {
  NIFTY: "NIFTY", BANKNIFTY: "BANKNIFTY", NIFTY_OPT: "NIFTY options",
  NIFTY_SCALP: "NIFTY 50 Option Scalping",   // 14 Dec 2026: two strategies of that desk, copied contract for contract
};
// some sets of Nifty option buyers have a paper market of their own (NIFTY_S50, NIFTY_R41, ...)
const mktName = (mkt: string) => MKT[mkt] ?? (mkt.startsWith("NIFTY_") ? MKT.NIFTY_OPT : mkt);
const ADD_FROM = "/premium-strategies";

function whyClosed(r: string | null): string {
  if (!r) return "—";
  if (r.startsWith("paper_")) return r === "paper_gone" ? "The paper trade disappeared" : `The paper trade closed (${r.slice(6).replace(/_/g, " ")})`;
  return ({
    manual: "Closed by you",
    square_off: "The desk's square-off",
    stop: "Live price at the paper stop",
    target: "Live price at the paper target",
    broker_squared_off: "Closed at Angel (its square-off, or by hand)",
    entry_not_filled: "Entry not filled",
  } as Record<string, string>)[r] ?? r;
}

// 13 Dec 2026 (the owner: the Delta tables' Daily performance, Monthly performance and Equity curve, with the Winning
// streak filter, on every strategies table). No new backend: a strategy's days are the Daily P&L table's own "By
// strategy" figures - its net P&L after Angel's charges on each IST day a real trade closed - so its boxes add up to its
// Net P&L. The route's most days are read; the Daily P&L table still lists its latest 120, as before.
const DAYS_READ = 400;
const DAILY_ROWS = 120;

/** Each strategy's days, oldest first, keyed by its book, from the Daily P&L rows (newest first from the API). */
function daysByBook(days: Day[]): Record<string, StripDay[]> {
  const by: Record<string, StripDay[]> = {};
  [...days].sort((a, b) => a.date.localeCompare(b.date)).forEach((d) => {
    Object.entries(d.by_book ?? {}).forEach(([book, pnl]) => { (by[book] = by[book] ?? []).push({ date: d.date, pnl }); });
  });
  return by;
}

const secs = (iso: string | null | undefined): number | null => {
  const t = iso ? Date.parse(iso) : NaN;
  return Number.isNaN(t) ? null : t / 1000;
};

/** A strategy's real trades as View all details reads them, newest first: a closed one on the IST day it closed with its
 *  net P&L after Angel's charges, an open one with its P&L now (it counts in no day). */
const NO_DAYS: StripDay[] = [];
function toDbd(closed: Position[], open: Position[]): DbdTrade[] {
  const side = (p: Position) => (p.leg === "SELL" ? -1 : 1);
  const live = open.map((p): DbdTrade => ({ id: p.id, date: "", open: true, pnl: p.unrealized_pnl ?? 0, sym: p.tradingsymbol,
    side: side(p), qty: p.qty_open || p.qty, entry: p.entry_price, last: p.ltp, entry_t: secs(p.filled_at ?? p.opened_at) }));
  const shut = closed.map((p): DbdTrade => ({ id: p.id, date: p.closed_on ?? "", pnl: p.realized_pnl ?? 0, sym: p.tradingsymbol,
    side: side(p), qty: p.qty, entry: p.entry_price, exit: p.exit_price, entry_t: secs(p.filled_at ?? p.opened_at),
    exit_t: secs(p.closed_at), reason: whyClosed(p.exit_reason) }));
  return [...live, ...shut.sort((a, b) => (b.exit_t ?? 0) - (a.exit_t ?? 0))];
}

function stateText(p: Position): { text: string; cls: string } {
  if (p.reconcile_status === "mismatch") return { text: `Disagrees with Angel: ${p.reconcile_note ?? ""}. No automatic exit.`, cls: "l" };
  if (p.status === "PENDING") return { text: `Entry order working (limit ${px(p.entry_limit)})`, cls: "w" };
  if (p.exit_working) return { text: `Exit order working: ${whyClosed(p.exit_reason)}`, cls: "w" };
  if (p.exit_reason) return { text: `Exit due: ${whyClosed(p.exit_reason)}${p.last_exit_error ? ` (Angel: ${p.last_exit_error})` : ""}`, cls: "w" };
  return { text: "Open", cls: "" };
}

/** An added option buyer picks its own contract: the middle price its paper trades paid. */
const typicalOf = (s: Strategy) => (s.page && s.kind === "contract" ? s.paper?.typical_entry : undefined);

function lotLine(s: Strategy, lots: number): { v: string; g: string } | null {
  const c = s.cost;
  if (!c) return null;
  const qty = lots * c.lot_size;
  const own = typicalOf(s);
  return {
    v: `${num(qty)} qty · ≈ ${c.premium_per_lot ? inr(c.premium_per_lot * lots) : "—"} premium`,
    g: own ? `its own option, about ₹${num(own)} in its paper trades` : `ATM ${num(c.strike)} call or put, ${c.expiry}`,
  };
}

function Toggle({ on, disabled, label, onClick }: { on: boolean; disabled: boolean; label: string; onClick: () => void }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} className={`ol-mini${on ? " on" : ""}`} disabled={disabled}
      title={on ? "ON: its next paper trade places a REAL order. Click to switch it OFF." : "OFF: no new real trade. Click to switch it ON."}
      onClick={onClick}>
      <span className="ol-mini-k" aria-hidden="true" />
      <span className="ol-mini-t">{on ? "On" : "Off"}</span>
    </button>
  );
}

function LotStepper({ value, max, disabled, onSave, money }: { value: number; max: number; disabled: boolean;
  onSave: (n: number) => void; money: (n: number) => { v: string; g: string } | null }) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  const clamp = (n: number) => Math.min(max, Math.max(1, Math.round(n)));
  const dirty = draft !== value;
  const mm = money(draft);
  return (
    <span className="ol-lot-cell">
      <span className={`ol-lot${dirty ? " dirty" : ""}`}>
        <button type="button" className="ol-lot-b ol-dec" aria-label="One lot fewer" disabled={disabled || draft <= 1}
          onClick={() => setDraft(clamp(draft - 1))} />
        <input type="number" className="ol-lot-v" aria-label="Lots a trade" min={1} max={max} step={1} value={draft} disabled={disabled}
          onChange={(e) => { const n = Number(e.target.value); if (Number.isFinite(n) && e.target.value !== "") setDraft(clamp(n)); }}
          onKeyDown={(e) => { if (e.key === "Enter" && dirty && !disabled) onSave(draft); if (e.key === "Escape") setDraft(value); }} />
        <button type="button" className="ol-lot-b ol-inc" aria-label="One lot more" disabled={disabled || draft >= max}
          onClick={() => setDraft(clamp(draft + 1))} />
        {dirty && (
          <>
            <button type="button" className="ol-lot-save" disabled={disabled} onClick={() => onSave(draft)}>Save</button>
            <button type="button" className="ol-lot-b ol-undo" aria-label="Undo" disabled={disabled} onClick={() => setDraft(value)} />
          </>
        )}
      </span>
      {mm ? <span className="ol-lot-m" data-v={mm.v} data-g={mm.g} /> : null}
    </span>
  );
}

export default function OptionLiveTradingPage() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [closed, setClosed] = useState<Position[]>([]);
  const [days, setDays] = useState<Day[]>([]);
  const [orders, setOrders] = useState<OrderEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [flash, setFlash] = useState<string | null>(null);
  // 13 Dec 2026: the strategies' days (from the Daily P&L rows) and a strategy's View all details
  const [daysSt, setDaysSt] = useState<"loading" | "ready" | "error">("loading");
  const [dbd, setDbd] = useState<DbdTarget | null>(null);
  const closeDbd = useCallback(() => setDbd(null), []);
  const alive = useRef(true);

  const loadSummary = useCallback(async () => {
    try {
      const s = await fetchSummary();
      if (!alive.current) return;
      setSummary(s);
      setError(null);
      setMissing(false);
    } catch (e) {
      if (!alive.current) return;
      const msg = e instanceof Error ? e.message : String(e);
      if (msg === "Not Found") setMissing(true);
      else setError(msg);
    }
  }, []);

  const loadSlow = useCallback(async () => {
    const [c, d, o] = await Promise.allSettled([fetchClosed(200), fetchDaily(DAYS_READ), fetchOrders(100)]);
    if (!alive.current) return;
    if (c.status === "fulfilled") setClosed(c.value.positions ?? []);
    if (d.status === "fulfilled") { setDays(d.value.days ?? []); setDaysSt("ready"); }
    else setDaysSt((x) => (x === "ready" ? x : "error"));
    if (o.status === "fulfilled") setOrders(o.value.orders ?? []);
  }, []);

  useEffect(() => {
    alive.current = true;
    loadSummary();
    loadSlow();
    const a = setInterval(loadSummary, POLL_MS);
    const b = setInterval(loadSlow, SLOW_POLL_MS);
    return () => { alive.current = false; clearInterval(a); clearInterval(b); };
  }, [loadSummary, loadSlow]);

  const handleRefresh = useCallback(async () => {
    setIsRefreshing(true);
    try { await refreshing(async () => { await Promise.all([loadSummary(), loadSlow()]); }); } finally { setIsRefreshing(false); }
  }, [loadSummary, loadSlow]);

  const act = useCallback(async (key: string, fn: () => Promise<unknown>, done: string) => {
    setBusy(key);
    try {
      await fn();
      setFlash(done);
      await refreshing(async () => { await Promise.all([loadSummary(), loadSlow()]); });
    } catch (e) {
      setError(e instanceof Error ? e.message : String(e));
    } finally {
      setBusy(null);
    }
  }, [loadSummary, loadSlow]);

  useEffect(() => { if (!flash) return; const t = setTimeout(() => setFlash(null), 6000); return () => clearTimeout(t); }, [flash]);

  const toggle = (s: Strategy) => {
    if (!s.on) {
      const line = lotLine(s, s.lots);
      const ok = window.confirm(
        `Switch ${s.acct} ON for REAL MONEY?\n\n${s.market_label}.\nIts next paper trade places a real order on Angel One: `
        + `${s.lots} lot${s.lots > 1 ? "s" : ""}${line ? ` (${line.v})` : ""}.\n\nNone of these strategies is proven: the paper records are days to weeks long.`);
      if (!ok) return;
    }
    act(`on:${s.book}`, () => setStrategy(s.book, { on: !s.on }), `${s.acct} switched ${s.on ? "OFF" : "ON"}.`);
  };

  const saveLots = (s: Strategy, n: number) => {
    if (n > s.lots) {
      const line = lotLine(s, n);
      if (!window.confirm(`Raise ${s.acct} to ${n} lots?${line ? `\n\nEach real trade: ${line.v}.` : ""}`)) return;
    }
    act(`lots:${s.book}`, () => setStrategy(s.book, { lots: n }), `${s.acct}: ${n} lot${n > 1 ? "s" : ""} a trade.`);
  };

  const takeOff = (x: Strategy) => {
    if (!window.confirm(`Take ${x.acct} off this desk?\n\nIt is OFF now. Its real trades stay in the desk's results, and it can be added again from Premium Strategies.`)) return;
    act(`off:${x.book}`, () => removeStrategy(x.book), `${x.acct} taken off.`);
  };

  const closeOne = (p: Position) => {
    const side = p.leg === "BUY" ? "SELL" : "BUY";
    if (!window.confirm(`Close ${p.tradingsymbol} now?\n\nA ${side} limit order for ${p.qty_open || p.qty} goes to Angel One at once.`)) return;
    act(`close:${p.id}`, () => closePosition(p.id), `Close sent for ${p.tradingsymbol}.`);
  };

  const stopAll = () => {
    if (!window.confirm("Stop all?\n\nEvery strategy is switched OFF and every open real position is sent its exit order now.")) return;
    act("stop", () => closeAll(), "Every strategy is OFF; exits sent for every open position.");
  };

  const s = summary;
  const desk = s?.desk;
  const t = s?.totals;
  const canAdd = !!s?.removed;      // the server has the Premium Strategies page's part (an older one sends no `removed`)

  // 13 Dec 2026: each strategy's days, and its View all details - every real trade of its book (the route's most closed
  // ones) and its open positions, on its capital invested (the table's Return % basis)
  const bookDays = useMemo(() => (daysSt === "ready" ? daysByBook(days) : null), [days, daysSt]);
  const openDetails = (x: Strategy) => {
    const open = (s?.open_positions ?? []).filter((p) => p.book === x.book);
    setDbd({ id: x.acct, name: x.name, capital: x.real.capital, market: `${x.market_label} · Angel One`,
      real: {
        load: async () => toDbd((await fetchClosed(1000)).positions.filter((p) => p.book === x.book), open),
        angel: {
          lead: "its capital invested: the premium its real trades paid, or the margin of a sold leg (the table's Return % basis)",
          basis: `its ${inr(x.real.capital)} capital invested (the table's Return % basis)`,
          label: "Capital basis (capital invested)",
          source: "Calculated from this desk's own records of its real trades on Angel One - the rows its Closed real trades table lists.",
        },
      } });
  };

  return (
    <div className="ol">
      <PageHeader
        onRefresh={handleRefresh}
        refreshing={isRefreshing}
        crumb="Indian Market Option Live Trading"
        title="Indian Market Option Live Trading"
        subtitle={"REAL MONEY on Angel One. Copies Premium Strategies paper trades of the strategies switched on below into real NFO option "
          + "orders, a few minutes after each paper entry: a Nifty or Bank Nifty book's long buys the at-the-money call and its short the "
          + "put, and an option buyer's own contract is bought as it is: option buying only. Each position closes when its paper trade closes, at the paper stop or target "
          + "on Angel's live prices, or at the desk's square-off. "
          + (canAdd ? "Add more with \"+ Add to Option Live\" under any Options & F&O strategy of the Premium Strategies page. " : "") + "The two NIFTY 50 Option Scalping strategies buy the very option that "
          + "desk buys, seconds after it, and sell it when that desk sells (or at the square-off). The desk's own strategies start OFF"
          + (canAdd ? "; one added from Premium Strategies is ON from then." : ".")}
        actions={
          <button type="button" className="ol-stop" disabled={!s || busy !== null} onClick={stopAll}
            title="Switch every strategy OFF and close every open real position">
            Stop all
          </button>
        }
      />

      {error && <ErrorBanner message={error} onRetry={() => { setError(null); handleRefresh(); }} />}
      {flash && <div className="ol-flash" role="status">{flash}</div>}

      {missing && (
        <GlassPanel title="Waiting for the server">
          <p className="ol-p">
            This module&apos;s server part is not installed yet. It goes live with the next backend restart; the strategies,
            their switches and lots appear here then. Nothing trades until you switch a strategy on.
          </p>
        </GlassPanel>
      )}

      {s && desk && t && (
        <>
          <div className="ol-real" role="note">
            <b>REAL MONEY</b>
            <span>
              Main Control: <b className={desk.main_control_on === false ? "l" : "g"}>{desk.main_control_on === false ? "OFF (no new entries)" : "ON"}</b>
            </span>
            <span>Market: <b>{desk.in_session ? "open" : "closed"}</b> ({desk.session[0]}-{desk.session[1]} IST)</span>
            <span>New entries {desk.session[0]}-{desk.entry_cutoff} · square-off {desk.square_off}</span>
            <span>{desk.order_type} orders · {desk.product}</span>
            <span>Last check {hm(desk.last_tick)}</span>
          </div>

          <div className="ol-tiles">
            <div className="ol-tile"><span>Today&apos;s net P&amp;L</span><b className={tone(t.today_net)}>{sinr(t.today_net)}</b></div>
            <div className="ol-tile"><span>Net P&amp;L, all real trades</span><b className={tone(t.net_pnl)}>{sinr(t.net_pnl)}</b>
              <small>{t.trades} trades · {t.trades ? pct((t.wins / t.trades) * 100) : "—"} won</small></div>
            <div className="ol-tile"><span>Open positions</span><b>{t.open}</b><small className={tone(t.unrealized)}>{sinr(t.unrealized)} now</small></div>
            <div className="ol-tile"><span>Strategies ON</span><b>{t.on} of {s.strategies.length}</b></div>
            <div className="ol-tile"><span>Angel available cash</span>
              <b>{s.account.ok ? inr(s.account.available) : "—"}</b>
              <small>{s.account.ok ? `account value ${inr(s.account.net)}` : `could not be read${s.account.error ? `: ${s.account.error}` : ""}`}</small></div>
          </div>

          {s.warnings.length > 0 && (
            <div className="ol-warn" role="alert">
              {s.warnings.map((w, i) => <p key={i}>{w}</p>)}
            </div>
          )}

          <GlassPanel title="Strategies" note="real trades only, after Angel's charges">
            {canAdd && (
              <p className="ol-p ol-add">
                <a href={ADD_FROM}>+ Add a strategy from Premium Strategies</a>
                <span className="ol-dim">Indian Market, Options &amp; F&amp;O: &quot;+ Add to Option Live&quot; under the strategy.</span>
              </p>
            )}
            <div className="ol-scroll">
              <table className="ol-t ol-strats">
                <thead>
                  <tr>
                    <th>Strategy</th>
                    <th>Trading</th>
                    <th>Lots</th>
                    <th className="r">Trading days</th>
                    <th className="r">Capital invested</th>
                    <th className="r">Net P&amp;L</th>
                    <th className="r">Return %</th>
                    <th className="r">Trades</th>
                    <th className="r">Win %</th>
                    <th className="r">Today</th>
                    <th className="r">Open</th>
                    <th title={"One box per IST day this strategy closed a real trade: the number is the day of the month, boxes read oldest to "
                      + "latest (left to right, then the next row) under each month, the latest day is outlined; the latest 12 show, +N more "
                      + "days shows the rest; green in profit, red in loss, grey flat. Hover a box for its date, net P&L after Angel's charges "
                      + "and return on its capital invested"}>Daily performance</th>
                    <th title={MONTH_HEAD_TITLE}>Monthly performance</th>
                    <th title={EQ_HEAD_TITLE}>Equity curve</th>
                    <th className="r" title="Days in profit, of the days with a closed real trade">Win days</th>
                    <th className="r" title="Days in loss, of the days with a closed real trade">Loss days</th>
                    <th title="Days in profit as a share of the days with a closed real trade; the bar shows profit, flat and loss days">Win/Loss %</th>
                    <th>Paper record</th>
                  </tr>
                </thead>
                <tbody>
                  {s.strategies.map((x) => (
                    <tr key={x.book} className={x.on ? "" : "off"}>
                      <td className="ol-name">
                        <RowPickMark pick={{ board: "option-live", id: x.book, code: x.acct, name: x.name, market: x.market_label, capital: x.real.capital || null, words: REAL_ANGEL,
                          days: bookDays ? bookDays[x.book] ?? NO_DAYS : daysSt === "error" ? undefined : null, stamp: `${x.real.trades}|${x.real.open}`,
                          load: async () => toDbd((await fetchClosed(1000)).positions.filter((p) => p.book === x.book), (s.open_positions ?? []).filter((p) => p.book === x.book)) }} />
                        <div><b>{x.acct}</b> <span className="ol-chip">{mktName(x.mkt)}</span>{x.page ? <> <span className="ol-chip ol-added">{`Added ${dayOf(x.added)}`}</span></> : null}</div>
                        <div className="ol-desc">{x.name}</div>
                        <div className="ol-dim">{x.channel}{x.channel ? " · " : ""}{x.market_label}</div>
                        {x.real.trades || x.real.open ? (
                          <button type="button" className="ol-dbd" onClick={() => openDetails(x)}
                            title="Its day-by-day real-money P&L: the daily boxes, win and loss days, the calendar, the daily table, cumulative curve, overall figures, a projection and every real trade">
                            View all details
                          </button>
                        ) : null}
                        {x.page && !x.on && !x.real.open ? (
                          <button type="button" className="ol-dbd" disabled={busy !== null} onClick={() => takeOff(x)}
                            title="Added from Premium Strategies and OFF now: take it off this desk. Its real trades stay in the results.">
                            Take off
                          </button>
                        ) : null}
                      </td>
                      <td><Toggle on={x.on} disabled={busy !== null} label={`${x.acct} trading`} onClick={() => toggle(x)} /></td>
                      <td>
                        <LotStepper value={x.lots} max={x.max_lots} disabled={busy !== null} onSave={(n) => saveLots(x, n)}
                          money={(n) => lotLine(x, n)} />
                      </td>
                      <td className="r">{x.real.days}</td>
                      <td className="r">{x.real.capital ? inr(x.real.capital) : "—"}</td>
                      <td className={`r ${tone(x.real.net_pnl)}`}>{x.real.trades ? sinr(x.real.net_pnl) : "—"}</td>
                      <td className={`r ${tone(x.real.return_pct)}`}>{pct(x.real.return_pct, 2)}</td>
                      <td className="r">{x.real.trades}</td>
                      <td className="r">{pct(x.real.win_rate)}</td>
                      <td className={`r ${tone(x.real.today_net)}`}>{x.real.today_trades ? sinr(x.real.today_net) : "—"}</td>
                      <td className="r">{x.real.open || "—"}</td>
                      {(() => {
                        // 13 Dec 2026: its days, on its capital invested (the Return % basis)
                        const ds = bookDays ? bookDays[x.book] ?? [] : null;
                        const dc = ds ? dayCounts(ds) : null;
                        const cap = x.real.capital || undefined;
                        const st = ds ? "ready" : daysSt === "error" ? "error" : "loading";
                        return (<>
                          <td className="ol-dayc" data-lb-days={st}>
                            {ds && ds.length ? <DayStrip days={ds} max={12} capital={cap} money={sinr} />
                              : <span className="ol-dim">{ds ? "no closed real trade yet" : st === "error" ? "could not read" : "…"}</span>}
                          </td>
                          <MonthEquityTds id={x.book} label={`${x.acct} ${x.name}`} days={ds} state={st} capital={cap} money={sinr} />
                          <td className="r g">{dc && dc.n ? dc.up : "—"}</td>
                          <td className="r l">{dc && dc.n ? dc.down : "—"}</td>
                          <td className="ol-dayc">{ds && ds.length ? <WinLossBar days={ds} /> : "—"}</td>
                        </>);
                      })()}
                      <td className="ol-dim">
                        {x.paper ? `${x.paper.trades} trades · ${pct(x.paper.win_rate)} won · ${sinr(x.paper.net_pnl)} · ${x.paper.days} days` : "—"}
                        {x.paper && x.paper_source ? <div>{x.paper_source}</div> : null}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {(s.removed ?? []).length > 0 && (
              <p className="ol-foot">
                {"Taken off, their real trades still in the totals above: "}
                {(s.removed ?? []).map((g, i) => (
                  <span key={g.book}>{i ? " · " : ""}<b>{g.acct}</b>{` ${g.real.trades} ${g.real.trades === 1 ? "trade" : "trades"} `}<span className={tone(g.real.net_pnl)}>{sinr(g.real.net_pnl)}</span></span>
                ))}
              </p>
            )}
            <p className="ol-foot">
              {`Trading: ON copies the strategy's next paper trade into a real order (switching on asks once). Lots: a trade's size, 1 to ${desk.max_lots}; `
                + "under the lots, what that many lots costs now (the at-the-money option's premium"
                + `${s.costs_at ? `, read ${hm(s.costs_at)}` : ""}). Every strategy here only buys options. An index book buys the nearest expiry's at-the-money `
                + `option${desk.skip_expiry_day ? ", the next expiry's on an expiry day" : ""}. A paper trade is copied within ${desk.copy_window_min} `
                + "minutes of its entry, unless the price has run more than half its stop distance (it waits) or is already beyond its stop or at its "
                + "target (it is skipped). An option buyer added from Premium Strategies buys the very option its paper trade bought, when its price is "
                + "within 10% of the paper's (and no more than half the way to its stop); a trade it takes in several parts is bought in as many, each "
                + "at the lots set; it follows the stop and target its paper trade has at the time, and without them sells when the paper trade "
                + "closes. Orders are marketable limits a little beyond the best price; one not filled in 30 seconds is cancelled. "
                + "Capital invested = the premium paid; Return % = net P&L ÷ capital invested. Paper record = the paper "
                + "account's own closed trades, at its own sizes."}
              {" Daily performance, Monthly performance and Equity curve: a strategy's net P&L after Angel's charges on each IST day it closed "
                + "a real trade, as the Daily P&L table's \"By strategy\" shows it, so they add up to its Net P&L; a day's return is on its capital "
                + "invested, the Return % basis, and open positions count in none. View all details lists its every real trade."}
              {s.costs_error ? ` Costs could not be read: ${s.costs_error}.` : ""}
            </p>
          </GlassPanel>

          <GlassPanel title="Open positions" note={`${s.open_positions.length} open`}>
            {s.open_positions.length === 0 ? <p className="ol-p ol-dim">No real position is open.</p> : (
              <div className="ol-scroll">
                <table className="ol-t">
                  <thead>
                    <tr>
                      <th>Strategy</th><th>Contract</th><th>Side</th><th className="r">Qty</th><th className="r">Entry</th>
                      <th className="r">Now</th><th className="r">P&amp;L now</th><th>Paper levels</th><th>State</th><th />
                    </tr>
                  </thead>
                  <tbody>
                    {s.open_positions.map((p) => {
                      const st = stateText(p);
                      const idx = p.mkt === "NIFTY" || p.mkt === "BANKNIFTY";
                      const levels = [p.paper.stop ? `stop ${px(p.paper.stop)}` : "no stop on the option", p.paper.target ? `target ${px(p.paper.target)}` : ""];
                      return (
                        <tr key={p.id}>
                          <td><b>{p.acct}</b><div className="ol-dim">{dayTime(p.opened_at)}</div></td>
                          <td className="mono">{p.tradingsymbol}</td>
                          <td>{p.leg === "BUY" ? "Bought" : "Sold"}</td>
                          <td className="r">{p.qty_open || p.qty}</td>
                          <td className="r">{px(p.entry_price ?? p.entry_limit)}</td>
                          <td className="r">{px(p.ltp)}</td>
                          <td className={`r ${tone(p.unrealized_pnl)}`}>{sinr(p.unrealized_pnl)}</td>
                          <td className="ol-dim">
                            {`${p.paper.side > 0 ? "Long" : "Short"} ${idx ? "index" : "premium"}: ${levels.filter(Boolean).join(" · ")}`}
                            {idx && p.index_ltp ? ` · index now ${px(p.index_ltp)}` : ""}
                          </td>
                          <td className={st.cls}>{st.text}</td>
                          <td>
                            <button type="button" className="ol-close" disabled={busy !== null || p.close_requested}
                              onClick={() => closeOne(p)}>{p.close_requested ? "Closing" : "Close"}</button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            {desk.held.length > 0 && <p className="ol-foot w">{desk.held.join(" · ")}</p>}
          </GlassPanel>

          <GlassPanel title="Today's paper signals" note="what the desk did with each">
            {s.decisions.length === 0 ? <p className="ol-p ol-dim">No paper trade of a switched-on strategy yet today.</p> : (
              <div className="ol-scroll">
                <table className="ol-t">
                  <thead><tr><th>Time</th><th>Strategy</th><th>Paper trade</th><th>Real contract</th><th>Decision</th></tr></thead>
                  <tbody>
                    {[...s.decisions].reverse().map((d, i) => (
                      <tr key={`${d.at}-${i}`}>
                        <td>{hm(d.at)}</td>
                        <td><b>{d.acct}</b></td>
                        <td>{`${d.side > 0 ? "Long" : "Short"} ${d.paper_sym}`}</td>
                        <td className="mono">{d.tradingsymbol ?? "—"}</td>
                        <td className={d.decision === "ordered" ? "g" : ""}>{d.decision}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            {desk.last_notes.length > 0 && <p className="ol-foot">{desk.last_notes.join(" ")}</p>}
          </GlassPanel>

          <GlassPanel title="Closed real trades" note={`${closed.length} shown`}>
            {closed.length === 0 ? <p className="ol-p ol-dim">No real trade has closed yet.</p> : (
              <div className="ol-scroll">
                <table className="ol-t">
                  <thead>
                    <tr>
                      <th>Closed</th><th>Strategy</th><th>Contract</th><th>Side</th><th className="r">Qty</th><th className="r">Entry</th>
                      <th className="r">Exit</th><th className="r">Net P&amp;L</th><th className="r">Charges</th><th className="r">Gross</th><th>Why it closed</th>
                    </tr>
                  </thead>
                  <tbody>
                    {closed.map((p) => (
                      <tr key={p.id}>
                        <td>{dayTime(p.closed_at)}</td>
                        <td><b>{p.acct}</b></td>
                        <td className="mono">{p.tradingsymbol}</td>
                        <td>{p.leg === "BUY" ? "Bought" : "Sold"}</td>
                        <td className="r">{p.qty}</td>
                        <td className="r">{px(p.entry_price)}</td>
                        <td className="r">{px(p.exit_price)}</td>
                        <td className={`r ${tone(p.realized_pnl)}`}>{sinr(p.realized_pnl)}</td>
                        <td className="r">{inr(p.fees, 2)}</td>
                        <td className={`r ${tone(p.gross_pnl)}`}>{sinr(p.gross_pnl)}</td>
                        <td>{whyClosed(p.exit_reason)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassPanel>

          <GlassPanel title="Daily P&L" note="by the IST day a trade closed">
            {days.length === 0 ? <p className="ol-p ol-dim">No closed real trade yet.</p> : (
              <div className="ol-scroll">
                <table className="ol-t">
                  <thead><tr><th>Day</th><th className="r">Trades</th><th className="r">Won</th><th className="r">Net P&amp;L</th><th className="r">Charges</th><th>By strategy</th></tr></thead>
                  <tbody>
                    {days.slice(0, DAILY_ROWS).map((d) => (
                      <tr key={d.date}>
                        <td>{d.date}</td>
                        <td className="r">{d.trades}</td>
                        <td className="r">{d.wins}</td>
                        <td className={`r ${tone(d.net_pnl)}`}>{sinr(d.net_pnl)}</td>
                        <td className="r">{inr(d.fees, 2)}</td>
                        <td className="ol-dim">{Object.entries(d.by_book).map(([b, v]) => `${b.split("|")[0]} ${sinr(v)}`).join(" · ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassPanel>

          <GlassPanel title="Order log" note="every order, cancel and switch, newest first">
            {orders.length === 0 ? <p className="ol-p ol-dim">Nothing yet.</p> : (
              <div className="ol-scroll">
                <table className="ol-t">
                  <thead><tr><th>Time</th><th>What</th><th>Contract</th><th>Side</th><th className="r">Qty</th><th className="r">Limit</th><th>Result</th><th>Note</th></tr></thead>
                  <tbody>
                    {orders.map((o, i) => (
                      <tr key={`${o.at}-${i}`}>
                        <td>{dayTime(o.at)}</td>
                        <td>{o.kind === "order" ? o.purpose : o.kind === "setting" ? `${o.book?.split("|")[0]}: ${o.on != null ? (o.on ? "ON" : "OFF") : ""}${o.lots != null ? ` ${o.lots} lots` : ""}`
                          : o.kind === "added" || o.kind === "removed" ? `${o.book?.split("|")[0]}: ${o.kind === "added" ? `added, ON at ${o.lots} ${o.lots === 1 ? "lot" : "lots"}` : "taken off"}`
                          : o.kind.replace(/_/g, " ")}</td>
                        <td className="mono">{o.tradingsymbol ?? ""}</td>
                        <td>{o.side ?? ""}</td>
                        <td className="r">{o.qty ?? ""}</td>
                        <td className="r">{o.limit != null ? px(o.limit) : ""}</td>
                        <td className={o.state === "placed" || o.ok ? "g" : o.state ? "l" : ""}>{o.state ?? (o.ok != null ? (o.ok ? "sent" : "failed") : o.reason ?? "")}{o.order_id ? ` · ${o.order_id}` : ""}</td>
                        <td className="ol-dim">{o.error ?? o.note ?? (o.net != null ? `net ${sinr(o.net)}` : "")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassPanel>
        </>
      )}

      {dbd && typeof document !== "undefined" && createPortal(<DayByDay target={dbd} onClose={closeDbd} />, document.body)}

      <style jsx>{`
        .ol { display: flex; flex-direction: column; gap: 16px; }
        .ol-t td.ol-dayc { min-width: 150px; white-space: normal; }
        .ol-t :global(td.mec-mon), .ol-t :global(td.mec-eq) { padding: 9px 10px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .ol-strats tr.off :global(td.mec-mon), .ol-strats tr.off :global(td.mec-eq) { opacity: 0.6; }
        .ol-dayc :global(.ps-pos) { color: var(--gain); }
        .ol-dayc :global(.ps-neg) { color: var(--loss); }
        .ol-dbd { display: block; margin-top: 6px; padding: 3px 10px; border: 1px solid var(--panel-border); border-radius: 8px;
          background: var(--canvas-soft); color: var(--text-muted); font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap; }
        .ol-dbd:disabled { opacity: 0.5; cursor: not-allowed; }
        .ol-add { display: flex; flex-wrap: wrap; gap: 4px 12px; align-items: center; margin-bottom: 10px; }
        .ol-add a { padding: 3px 12px; border: 1px solid var(--accent-border); border-radius: 999px; color: var(--accent); font-size: 12px;
          font-weight: 700; text-decoration: none; white-space: nowrap; }
        .ol-add a:hover { background: var(--accent-dim); }
        .ol-added { color: var(--accent); border-color: var(--accent-border); white-space: nowrap; }
        .ol-dbd:hover { border-color: var(--panel-border-hover); color: var(--text); }
        .ol :global(.g) { color: var(--gain); }
        .ol :global(.l) { color: var(--loss); }
        .ol :global(.w) { color: var(--warn); }
        .ol-p { margin: 4px 0; padding: 0 10px; font-size: 13px; line-height: 1.5; }
        .ol-dim { color: var(--text-muted); font-size: 12px; }
        .ol-flash { padding: 8px 12px; border-radius: 8px; background: var(--gain-dim); color: var(--gain); font-size: 13px; font-weight: 700; }
        .ol-real { display: flex; flex-wrap: wrap; gap: 6px 18px; align-items: center; padding: 10px 14px; border-radius: 10px;
                   border: 1px solid var(--loss); background: var(--loss-dim); font-size: 12.5px; color: var(--text); }
        .ol-real > b:first-child { color: var(--loss); letter-spacing: 0.06em; }
        .ol-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; }
        .ol-tile { display: flex; flex-direction: column; gap: 3px; padding: 12px 14px; border-radius: 10px; background: var(--panel);
                   border: 1px solid var(--panel-border); }
        .ol-tile span { font-size: 11.5px; color: var(--text-muted); font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; }
        .ol-tile b { font-family: var(--font-data); font-size: 20px; }
        .ol-tile small { font-size: 11.5px; color: var(--text-muted); }
        .ol-warn { padding: 10px 14px; border-radius: 10px; border: 1px solid var(--warn-border); background: var(--warn-dim); font-size: 13px; }
        .ol-warn p { margin: 2px 0; }
        .ol-scroll { overflow-x: auto; }
        .ol-t { width: 100%; border-collapse: collapse; font-size: 12.5px; }
        .ol-t th { text-align: left; font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted);
                   padding: 8px 10px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .ol-t td { padding: 9px 10px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .ol-t .r { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
        .ol-t .mono { font-family: var(--font-data); white-space: nowrap; }
        .ol-strats tr.off td:not(:nth-child(2)):not(:nth-child(3)) { opacity: 0.6; }
        .ol-name { min-width: 260px; max-width: 380px; }
        .ol-desc { font-weight: 600; margin: 2px 0; line-height: 1.35; }
        .ol-chip { display: inline-block; padding: 1px 7px; border-radius: 999px; background: var(--canvas-soft);
                   border: 1px solid var(--panel-border); font-size: 10.5px; font-weight: 800; color: var(--text-secondary); }
        .ol-foot { margin: 10px 0 0; padding: 0 10px; font-size: 11.5px; line-height: 1.5; color: var(--text-muted); }
        .ol-stop { height: 32px; padding: 0 14px; border-radius: 8px; border: 1px solid var(--loss); background: var(--loss-dim);
                   color: var(--loss); font-weight: 800; cursor: pointer; }
        .ol-stop:disabled { opacity: 0.5; cursor: not-allowed; }
        .ol-close { height: 26px; padding: 0 10px; border-radius: 6px; border: 1px solid var(--loss); background: var(--panel);
                    color: var(--loss); font-weight: 800; font-size: 12px; cursor: pointer; }
        .ol-close:disabled { opacity: 0.5; cursor: not-allowed; }
        .ol :global(.ol-mini) { display: inline-flex; align-items: center; gap: 6px; padding: 2px 8px 2px 2px; border-radius: 999px; cursor: pointer;
                     border: 1px solid var(--panel-border); background: var(--canvas-soft); color: var(--text-muted);
                     font-size: 11.5px; font-weight: 800; transition: background 0.15s; }
        .ol :global(.ol-mini-k) { width: 16px; height: 16px; border-radius: 50%; background: var(--text-faint); transition: background 0.15s; }
        .ol :global(.ol-mini.on) { background: var(--gain-dim); border-color: var(--gain); color: var(--gain); }
        .ol :global(.ol-mini.on .ol-mini-k) { background: var(--gain-solid); }
        .ol :global(.ol-mini:disabled) { cursor: not-allowed; opacity: 0.6; }
        .ol :global(.ol-lot-cell) { display: inline-flex; flex-direction: column; align-items: flex-start; gap: 3px; }
        .ol :global(.ol-lot) { display: inline-flex; align-items: center; gap: 3px; }
        .ol :global(.ol-lot-m) { display: flex; flex-direction: column; font-size: 10.5px; line-height: 1.35; color: var(--text-muted);
                     font-variant-numeric: tabular-nums; white-space: nowrap; }
        .ol :global(.ol-lot-m::before) { content: attr(data-v); color: var(--text-secondary); font-weight: 700; }
        .ol :global(.ol-lot-m::after) { content: attr(data-g); }
        .ol :global(.ol-lot.dirty + .ol-lot-m::before) { color: var(--warn); }
        .ol :global(.ol-lot-b) { width: 22px; height: 22px; border-radius: 6px; border: 1px solid var(--panel-border); background: var(--panel);
                     color: var(--text); cursor: pointer; font-size: 14px; font-weight: 800; line-height: 1; padding: 0; }
        .ol :global(.ol-lot-b:disabled) { cursor: not-allowed; opacity: 0.4; }
        .ol :global(.ol-dec::before) { content: "−"; }
        .ol :global(.ol-inc::before) { content: "+"; }
        .ol :global(.ol-undo::before) { content: "✕"; font-size: 11px; }
        .ol :global(.ol-lot-v) { width: 44px; height: 22px; padding: 0 4px; border-radius: 6px; border: 1px solid var(--panel-border);
                     background: var(--panel); color: var(--text); font-family: var(--font-data); font-size: 12.5px;
                     font-weight: 700; text-align: center; -moz-appearance: textfield; }
        .ol :global(.ol-lot-v::-webkit-outer-spin-button), .ol :global(.ol-lot-v::-webkit-inner-spin-button) { -webkit-appearance: none; margin: 0; }
        .ol :global(.ol-lot.dirty .ol-lot-v) { border-color: var(--warn-border); background: var(--warn-dim); }
        .ol :global(.ol-lot-save) { height: 22px; padding: 0 9px; border-radius: 6px; border: 0; background: var(--text); color: var(--panel);
                     font-size: 11.5px; font-weight: 800; cursor: pointer; }
        .ol :global(.ol-lot-save:disabled) { opacity: 0.5; cursor: not-allowed; }
      `}</style>
    </div>
  );
}
