"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import PageHeader from "../../components/PageHeader";
import GlassPanel from "../../components/GlassPanel";
import DeskHistory from "../../components/DeskHistory";
import LineChart from "../../components/charts/LineChart";
import ErrorBanner from "../../components/ErrorBanner";
import TradeHistory from "./TradeHistory";
import { lbAttrs } from "../../components/leaderboard/lbRegistry";
import type { ExportSource } from "../../lib/strategyExport";
import DayByDay, { type DbdTarget } from "../premium-strategies/DayByDay";
import { DayBlock, DayCalendar, DayStrip, WinLossBar, dayCounts } from "../premium-strategies/dailyStrip";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "../premium-strategies/EquitySpark";
import { daysByStrategy, deskDays, openStrategy, toDbd } from "./liveDays";
import { RankNote, RankTd, RankTh, sortByRank, useStrategyRanks } from "../../components/StrategyRank";
import {
  refreshing,
  type AngelAccount,
  LiveTradingArming,
  LiveTradingOpenPosition,
  LiveTradingScore,
  LiveTradingSummary,
  fetchLiveTradingArming,
  fetchLiveTradingLeaderboard,
  fetchLiveTradingPositions,
  fetchLiveTradingSummary,
  fetchLiveTradingEquity,
  fetchLiveTradingDaily,
  fetchLiveTradingClosed,
  type LiveTradingClosedPosition,
  type LiveTradingEquityPoint,
  type LiveTradingDay,
  panicCloseAllLiveTrading,
  setLiveTradingArmed,
  setLiveTradingKillSwitch,
  setLiveTradingStrategyEnabled,
} from "../../lib/api";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import { REAL_ANGEL } from "../../components/leaderboard/lbRegistry";
import type { StripDay } from "../premium-strategies/dailyStrip";

const REFRESH_MS = 15000;

// Angel turns down account reads that arrive too close together (an HTTP 403, "exceeding access
// rate"), and every desk in the app calls Angel with the same API key, so one refused read is
// routine (1 Dec 2026). For this long after a good reading the page keeps that reading on screen,
// marked with its time; past it, the red "could not be read" banner shows, as before.
const ANGEL_HOLD_MS = 3 * 60 * 1000;
const RATE_LIMITED = /403|access rate|exceeding/i;    // the backend's angel_client.is_rate_limited
const clock =(ms: number) => new Date(ms).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour12: false });

const inr = (v: number | null | undefined) =>
  v === null || v === undefined ? "-" : `₹${v.toLocaleString("en-IN", { maximumFractionDigits: 2 })}`;
const signed = (v: number | null | undefined) =>
  v === null || v === undefined ? "-" : `${v >= 0 ? "+" : ""}₹${v.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`;
const pct = (v: number | null | undefined) =>
  v === null || v === undefined ? "-" : `${v >= 0 ? "+" : ""}${v.toFixed(2)}%`;
// a day's P&L in the daily boxes and calendar: paise, as the Trade history shows a trade's
const rs = (v: number) =>
  `${v > 0 ? "+" : v < 0 ? "−" : ""}₹${Math.abs(v).toLocaleString("en-IN", { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`;

// Since 25 Nov 2026 the desk copies Premium Strategies equity-intraday books (the Intraday Stocks tournament's
// strategies from 10 to 25 Nov): six until 5 Dec 2026, then TW-01, VB-01 and NJ-18; these fields come with it.
type CopyDesk = {
  copy_notional?: number; mis_leverage?: number; max_open_positions?: number;
  copy_from?: string; copy_window_s?: number;
  // Every strategy the desk can copy, with its switch and its paper book (three since 5 Dec 2026, sharing one pool).
  copy_strategies?: { strategy_id: string; name: string; enabled: boolean; override?: string | null; category?: string; book?: string }[];
  // Today's paper signals and what the desk did with each (since 12 Nov 2026).
  copy_today?: {
    at: string | null; symbol: string; side: string; decision: string; parent_id: string;
    strategy_id?: string; strategy_name?: string;
  }[];
};
type Overridable = { override?: string | null };

// The switched-on strategies by code ("YT-23"), for the page's sentences; the table has their full names.
const codeOf = (name: string) => name.split(" · ")[0];
const onNames = (desk: (LiveTradingSummary & CopyDesk) | null): string => {
  const on = (desk?.copy_strategies ?? []).filter((s) => s.enabled).map((s) => codeOf(s.name));
  if (!desk?.copy_strategies) return "the strategies switched on below";
  return on.length ? on.join(", ") : "none switched on";
};

// the Strategy Data Export reads this desk's real Angel One trades through its rank board (7 Dec 2026)
const LT_SOURCE: ExportSource = { kind: "rank", board: "live-trading", currency: "INR" };

const NO_DAYS: StripDay[] = [];

export default function LiveTradingPage() {
  const [summary, setSummary] = useState<LiveTradingSummary | null>(null);
  const [board, setBoard] = useState<LiveTradingScore[]>([]);
  const ranks = useStrategyRanks("live-trading");
  const [positions, setPositions] = useState<LiveTradingOpenPosition[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  const [equity, setEquity] = useState<LiveTradingEquityPoint[]>([]);
  const [daily, setDaily] = useState<LiveTradingDay[]>([]);
  const [arming, setArming] = useState<LiveTradingArming | null>(null);
  // The Angel reading on screen (see ANGEL_HOLD_MS): the latest one, or, while Angel is turning
  // reads down, the last good one with the time it was read and the refusal.
  const lastGoodAngel = useRef<{ data: AngelAccount; at: number } | null>(null);
  // Every closed real trade (5 Dec 2026), for each strategy's daily boxes and View all details: read again whenever a
  // trade closes or is re-priced (the summary's closed count or realised total moves), as the Trade history is.
  const [closed, setClosed] = useState<LiveTradingClosedPosition[] | null>(null);
  const [closedErr, setClosedErr] = useState(false);
  const [dbd, setDbd] = useState<DbdTarget | null>(null);
  const closeDbd = useCallback(() => setDbd(null), []);
  const [angelView, setAngelView] = useState<{ data: AngelAccount; heldAt: number | null; refusal: string | null } | null>(null);

  const load = useCallback(async () => {
    try {
      const [s, lb, pos, eq, dy, arm] = await Promise.all([
        fetchLiveTradingSummary(),
        fetchLiveTradingLeaderboard(),
        fetchLiveTradingPositions(),
        fetchLiveTradingEquity(),
        fetchLiveTradingDaily(),
        // Its own catch: an unreadable gate must not blank the rest of a real-money page.
        fetchLiveTradingArming().catch(() => null),
      ]);
      setArming(arm);
      setSummary(s);
      const now = Date.now();
      const good = lastGoodAngel.current;
      if (s.angel?.available) lastGoodAngel.current = { data: s.angel, at: now };
      setAngelView(
        !s.angel?.available && good && now - good.at < ANGEL_HOLD_MS
          ? { data: good.data, heldAt: good.at, refusal: s.angel?.reason ?? null }
          : { data: s.angel, heldAt: null, refusal: null },
      );
      setBoard(lb);
      setPositions(pos.open ?? []);
      setEquity(eq);
      setDaily(dy);
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to load the live trading desk");
    }
  }, []);

  const [isRefreshing, setIsRefreshing] = useState(false);
  const handleRefresh = useCallback(async () => {
    setIsRefreshing(true);
    try {
      await refreshing(() => load());
    } finally {
      setIsRefreshing(false);
    }
  }, [load]);

  useEffect(() => {
    load();
    const id = setInterval(load, REFRESH_MS);
    return () => clearInterval(id);
  }, [load]);

  const closedN = summary?.closed_positions;
  const realizedNow = summary?.realized_pnl;
  useEffect(() => {
    if (closedN === undefined) return;
    let live = true;
    fetchLiveTradingClosed(1000)
      .then((r) => { if (live) { setClosed(r); setClosedErr(false); } })
      .catch(() => { if (live) setClosedErr(true); });
    return () => { live = false; };
  }, [closedN, realizedNow]);
  const stratDays = useMemo(() => (closed ? daysByStrategy(closed) : null), [closed]);
  // Strategies no longer on the desk (5 Dec 2026: YT-23, SS-03, VWAP-U4, DH-05 and UP-03): their closed real trades,
  // which stay in the desk's totals, so the table's rows and the desk's realised P&L can be told apart.
  const removed = useMemo(() => {
    if (!closed || !board.length) return null;
    const onDesk = new Set(board.map((s) => s.strategy_id));
    const by = new Map<string, { n: number; pnl: number }>();
    for (const t of closed) {
      if (onDesk.has(t.strategy_id)) continue;
      const r = by.get(t.strategy_id) ?? { n: 0, pnl: 0 };
      r.n += 1;
      r.pnl += t.realized_pnl ?? 0;
      by.set(t.strategy_id, r);
    }
    return by.size ? [...by.entries()].sort((a, b) => b[1].n - a[1].n) : null;
  }, [closed, board]);
  const deskStrip = useMemo(() => deskDays(daily), [daily]);

  const armed = !!summary?.armed;
  const deskCount = (summary as (LiveTradingSummary & CopyDesk) | null)?.copy_strategies?.length ?? 0;
  const killed = !!summary?.kill_switch;
  const angel = angelView?.data ?? summary?.angel;
  const angelHeldAt = angelView?.heldAt ?? null;
  // Armed with no money in the account: every order will be rejected for insufficient
  // funds, so say so plainly rather than letting the user discover it via reject counts.
  const noFunds = !!angel?.available && (angel.available_cash ?? 0) <= 0;

  // The server refuses to arm unless every ENABLED strategy holds a CONFIRMED forward
  // verdict; the switch reflects that instead of letting the click fail.
  const armBlocked = !armed && !!arming && !arming.allowed;
  const ledger = summary?.ledger;
  // The daily boxes' and calendar's return basis: the desk's ceiling, the pool every strategy it copies shares - the
  // "ROI · desk allocation" tile's and the daily table's "ROI (desk)" basis, so the calendar's % equal that column.
  const deskCap = summary?.initial_capital ?? 0;
  const angelBasis = {
    lead: "the desk's ceiling: the pool every strategy it copies shares, and the ROI · desk allocation basis",
    basis: `the desk's ${inr(deskCap)} ceiling (the ROI · desk allocation basis, the table's ROI (desk))`,
    label: "Capital basis (the desk's ceiling)",
  };

  const toggleArm = async () => {
    if (busy || !summary) return;
    if (armBlocked) {
      setError(`Live Trading cannot be armed. ${arming!.blockers.join(" ")}`);
      return;
    }
    if (!armed) {
      const desk = summary as LiveTradingSummary & CopyDesk;
      const ok = window.confirm(
        "ARM LIVE TRADING?\n\nThis places REAL orders with real money on your Angel One account: every " +
          `new trade the Premium Strategies paper desk takes in the strategies switched on (${onNames(desk)}) is copied as soon as it ` +
          "reaches this desk, a few minutes after its paper fill, " +
          `up to ${desk.max_open_positions ?? 5} positions at a time across them (one per stock), about ${inr(desk.copy_notional ?? summary.position_notional)} each on ` +
          `Angel's ${desk.mis_leverage ?? 5}x intraday (MIS) leverage, and closed at the same stop or target, when the paper trade closes, or ` +
          "at the session square-off. None of these strategies passed its test. You can disarm or hit the kill switch at any time.\n\nArm the desk now?",
      );
      if (!ok) return;
    }
    setBusy(true);
    try {
      const r = await setLiveTradingArmed(!armed);
      setSummary(r.summary);
      setNotice(!armed ? "Live trading ARMED — real orders will be placed as signals fire." : "Live trading DISARMED — no new orders; open positions still managed.");
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to change armed state");
    } finally {
      setBusy(false);
    }
  };

  const toggleKill = async () => {
    if (busy || !summary) return;
    setBusy(true);
    try {
      const r = await setLiveTradingKillSwitch(!killed);
      setSummary(r.summary);
      setNotice(!killed ? "KILL SWITCH ON — all new orders halted." : "Kill switch off — new orders allowed again (if armed).");
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to toggle kill switch");
    } finally {
      setBusy(false);
    }
  };

  const panic = async () => {
    if (busy) return;
    const ok = window.confirm(
      "PANIC — CLOSE ALL?\n\nThis immediately squares off every open position with market orders, " +
        "disarms the desk, and trips the kill switch. Proceed?",
    );
    if (!ok) return;
    setBusy(true);
    try {
      const r = await panicCloseAllLiveTrading();
      setSummary(r.summary);
      setNotice(`Panic close-all: ${r.result.closed} squared off${r.result.failed ? `, ${r.result.failed} failed (will retry)` : ""}. Desk disarmed.`);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Panic close-all failed");
    } finally {
      setBusy(false);
    }
  };

  const toggleStrategy = async (s: LiveTradingScore) => {
    if (busy) return;
    if (!s.enabled) {
      // Switching a strategy ON sends real orders from the next signal while the desk is armed.
      const desk = summary as (LiveTradingSummary & CopyDesk) | null;
      const ok = window.confirm(
        `TURN ON REAL-MONEY TRADING FOR ${s.name}?\n\nWhile the desk is armed, every new ${s.name} paper trade ` +
          "becomes a REAL Angel One order as soon as it reaches this desk, sharing the desk's " +
          `${desk?.max_open_positions ?? 5} positions (about ${inr(desk?.copy_notional ?? desk?.position_notional)} each, one per stock). ` +
          "No test has confirmed it.\n\nTurn it on?",
      );
      if (!ok) return;
    }
    setBusy(true);
    try {
      const r = await setLiveTradingStrategyEnabled(s.strategy_id, !s.enabled);
      setBoard(r.leaderboard);
      load();
    } catch (e) {
      setError(e instanceof Error ? e.message : "Failed to toggle strategy");
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="page">
      <PageHeader
        onRefresh={handleRefresh}
        refreshing={isRefreshing}
        crumb="Live Trading"
        title="Live Trading"
        subtitle={`REAL-MONEY desk: when ARMED, copies the Premium Strategies paper desk's Equity intraday trades in the strategies switched on below (now: ${onNames(summary as (LiveTradingSummary & CopyDesk) | null)}) into real Angel One orders, a few minutes after each paper fill (the paper desk sees a 5-minute bar only once it has finished) — up to ${(summary as (LiveTradingSummary & CopyDesk) | null)?.max_open_positions ?? 5} positions at a time across them, one per stock, about ${inr((summary as (LiveTradingSummary & CopyDesk) | null)?.copy_notional ?? summary?.position_notional)} each on ${(summary as (LiveTradingSummary & CopyDesk) | null)?.mis_leverage ?? 5}x intraday (MIS) leverage, closed at the same stop or target, when the paper trade closes, or at the session square-off. Every order is INTRADAY (MIS). The forward-test gate is overridden for ${deskCount ? `all ${deskCount} of them` : "them"} by your decision of 5 Dec 2026 (TW-01 since 25 Nov 2026); none of them passed its test.`}
      />

      {error && <ErrorBanner message={error} />}
      {notice && <div className="notice" onClick={() => setNotice(null)}>{notice}</div>}

      {noFunds && (
        <div className="warn">
          <b>Angel One account has ₹0 available cash.</b> Orders need funds — while the balance is
          zero every entry will be rejected by the broker for insufficient margin, and the desk
          auto-disarms after {summary?.max_consecutive_rejects ?? 3} consecutive rejects. Add funds
          to the Angel account before arming for a real session.
        </div>
      )}
      {angel && !angel.available && (
        <div className="warn">
          <b>Angel One account could not be read.</b> {angel.reason}
        </div>
      )}
      {angelHeldAt !== null && (
        <div className="angel-held">
          {RATE_LIMITED.test(angelView?.refusal ?? "")
            ? `Angel turned down the latest account read (${angelView?.refusal}): it limits how often an account can be read.`
            : `Angel did not answer the latest account read (${angelView?.refusal || "no reason given"}).`}{" "}
          Showing the reading from {clock(angelHeldAt)} IST. This page asks again every 15 seconds, and shows the red
          notice if Angel stays unreadable for 3 minutes.
        </div>
      )}

      {/* The big green/red LIVE TRADING switch */}
      <div className={`arm-banner ${!summary ? "unknown" : armed ? "on" : "off"}`}>
        <div className="arm-left">
          <div className="arm-title">
            LIVE TRADING {!summary ? "STATUS UNKNOWN" : armed ? "ENABLED" : "OFF"}
            <span className="mode-tag">REAL MONEY · {inr(summary?.desk_ceiling)} ceiling</span>
          </div>
          <div className="arm-sub">
            {!summary
              ? error
                ? "The desk could not be loaded, so its state is unknown — it may be ARMED and trading. Do not assume it is off: refresh, or check the Angel One app."
                : "Loading the desk… until it answers its state is unknown — it may be armed."
              : armed
              ? "Real orders are placed on your Angel One account as strategies fire during market hours."
              : armBlocked
                ? "Disarmed, and cannot be armed yet — see why below."
                : "Disarmed — no orders are placed. Turn on to trade with real money."}
            {summary?.disarmed_reason && !armed ? ` · last: ${summary.disarmed_reason}` : ""}
          </div>
        </div>
        <button className={`switch ${!summary ? "unknown" : armed ? "on" : "off"}`} onClick={toggleArm}
                disabled={busy || armBlocked || !summary}
                title={armBlocked ? "Arming is refused until every enabled strategy passes its forward test" : undefined}
                aria-label="Toggle live trading">
          <span className="knob" />
          <span className="switch-label">{!summary ? "…" : armed ? "ON" : "OFF"}</span>
        </button>
      </div>

      {arming && !armed && (arming.blockers.length > 0 || arming.warnings.length > 0) && (
        <div className={`gate ${arming.allowed ? "ok" : "blocked"}`}>
          <div className="gate-title">
            {arming.allowed ? "Arming allowed" : "Why this desk cannot be armed"}
            <span className="gate-count">
              {(() => {
                const ov = (arming as LiveTradingArming & { overridden_enabled?: number }).overridden_enabled ?? 0;
                return ov > 0
                  ? `${arming.validated_enabled} of ${arming.enabled} enabled may trade, ${ov} by your override of the forward-test gate`
                  : `${arming.validated_enabled} of ${arming.enabled} enabled strategies have passed their forward test`;
              })()}
            </span>
          </div>
          {arming.blockers.length > 0 && (
            <ul className="gate-list">
              {arming.blockers.map((b) => <li key={b}>{b}</li>)}
            </ul>
          )}
          {arming.warnings.length > 0 && (
            <ul className="gate-list warn-list">
              {arming.warnings.map((w) => <li key={w}>{w}</li>)}
            </ul>
          )}
          <p className="gate-note">
            A strategy reaches real money by running as a paper strategy, passing a walk-forward
            test, and then confirming its pre-registered expectation over at least 40 forward paper
            trades. Disable a strategy below to arm without it. The strategies here trade without
            that confirmation: on 5 Dec 2026 you chose three Premium Strategies Equity intraday books,
            TW-01 (on the desk since 25 Nov 2026), VB-01 and NJ-18, and overrode the gate for them (each
            only while its switch is on). None of them passed its own test.
          </p>
        </div>
      )}

      {ledger && (ledger.needs_contract_note + ledger.mismatch + ledger.unreconciled + ledger.charges_missing) > 0 && (
        <div className="ledger">
          <b>Real-money record:</b>{" "}
          {ledger.reconciled} trade{ledger.reconciled === 1 ? "" : "s"} priced at Angel&apos;s own fills
          {ledger.needs_contract_note > 0 && <> · <span className="est">{ledger.needs_contract_note} estimated until Angel&apos;s contract notes are imported</span></>}
          {ledger.mismatch > 0 && <> · <span className="bad">{ledger.mismatch} disagree with Angel&apos;s position book</span></>}
          {ledger.unreconciled > 0 && <> · {ledger.unreconciled} not yet checked</>}
          {ledger.charges_missing > 0 && <> · <span className="bad">{ledger.charges_missing} without charges</span></>}
          {ledger.void > 0 && <> · {ledger.void} void (entry rejected by Angel)</>}
        </div>
      )}

      {/* Kill switch + panic + broker status */}
      <div className="controls">
        <button className={`ctl ${killed ? "kill-on" : ""}`} onClick={toggleKill} disabled={busy || !summary}>
          {!summary ? "Kill switch: unknown" : killed ? "● KILL SWITCH ON — new orders halted" : "Kill switch off — trading allowed"}
        </button>
        <button className="ctl panic" onClick={panic} disabled={busy}>Panic — CLOSE ALL</button>
        <span className={`broker ${!summary ? "unknown" : summary.broker_connected ? "ok" : "bad"}`}>
          {!summary ? "Angel One: unknown" : summary.broker_connected ? "Angel One connected" : "Angel One not configured"}
        </span>
        {summary?.breaker_tripped && <span className="breaker">Daily loss breaker tripped</span>}
        <span className="rejects">{summary ? `rejects ${summary.consecutive_rejects}/${summary.max_consecutive_rejects} → auto-disarm` : ""}</span>
      </div>

      {/* Summary tiles */}
      <div className="tiles">
        <Tile label="Mode" value="REAL" tone={!summary ? undefined : armed ? "gain" : "loss"} sub={!summary ? "status unknown" : armed ? "armed · live Angel" : "disarmed"} />
        <Tile
          label="Angel balance"
          value={angel?.available ? inr(angel.available_cash) : "—"}
          tone={angel?.available && (angel.available_cash ?? 0) <= 0 ? "loss" : undefined}
          sub={!angel?.available ? "account unavailable"
            : angelHeldAt !== null ? `available cash · read at ${clock(angelHeldAt)}` : "available cash · live account"}
        />
        <Tile label="Today P&L" value={signed(summary?.today_pnl)} tone={(summary?.today_pnl ?? 0) >= 0 ? "gain" : "loss"} sub={`breaker at −${inr(summary?.daily_loss_limit)}`} />
        <Tile label="Realised P&L" value={signed(summary?.realized_pnl)} tone={(summary?.realized_pnl ?? 0) >= 0 ? "gain" : "loss"} sub={`${summary?.closed_positions ?? 0} closed`} />
        <Tile label="Open positions" value={String(summary?.open_positions ?? 0)} sub={`${inr(summary?.unrealized_pnl)} unrealised`} />
        <Tile label="Deployed" value={inr(summary?.deployed_capital)} sub={`cap ${inr(summary?.desk_ceiling)} across the desk`} />
        <Tile label="Strategies" value={String(board.filter((s) => s.enabled).length)} sub={`of ${summary?.strategy_count ?? 0} enabled`} />
      </div>

      <div className="roi-row">
        <div className="roi">
          <div className="roi-label">ROI · desk allocation</div>
          <div className={`roi-value ${(summary?.roi_pct ?? 0) >= 0 ? "gain" : "loss"}`}>
            {pct(summary?.roi_pct)}
          </div>
          <div className="roi-sub">of the {inr(summary?.initial_capital)} ceiling</div>
        </div>
        <div className="roi">
          <div className="roi-label">ROI · real account</div>
          <div className={`roi-value ${(summary?.account_roi_pct ?? 0) >= 0 ? "gain" : "loss"}`}>
            {pct(summary?.account_roi_pct)}
          </div>
          <div className="roi-sub">of {inr(summary?.account_basis)} actually held</div>
        </div>
        <div className="roi">
          <div className="roi-label">ROI · deployed</div>
          <div className={`roi-value ${(summary?.deployed_roi_pct ?? 0) >= 0 ? "gain" : "loss"}`}>
            {pct(summary?.deployed_roi_pct)}
          </div>
          <div className="roi-sub">of capital actually at risk</div>
        </div>
        <p className="roi-note">
          The {inr(summary?.initial_capital)} is a <strong>ceiling</strong>, not money held —
          the account carries {inr(summary?.account_basis)}. Both returns are real; showing
          only the first would flatter the desk.
        </p>
      </div>

      <GlassPanel title="Equity">
        {equity.length < 2 ? (
          <div className="empty">The curve appears once the desk has recorded a few marks.</div>
        ) : (
          <LineChart
            points={equity.map((p) => ({ ts: p.ts, value: p.equity }))}
            height={210}
            formatValue={(v) => `₹${v.toLocaleString("en-IN", { maximumFractionDigits: 0 })}`}
          />
        )}
      </GlassPanel>

      <GlassPanel title="Daily P&L and ROI">
        {!daily.length ? (
          <div className="empty">No closed trades yet.</div>
        ) : (<>
          {/* The whole desk's days (5 Dec 2026, the owner's ask): the same rows as the table below, oldest first */}
          <div className="lt-days">
            <DayBlock days={deskStrip} capital={deskCap || undefined} money={rs} title="Daily performance · whole desk"
              note={`${deskStrip.length} IST day${deskStrip.length === 1 ? "" : "s"} with a closed real trade`} />
            {closed && closed.length ? (
              <button type="button" className="lt-dbd"
                title="The whole desk's day-by-day real-money P&L: the daily table, bars, cumulative curve, overall figures, a projection and every real trade"
                onClick={() => setDbd({ id: "Live Trading desk", name: "every real trade of the strategies it copies", capital: deskCap,
                  market: "Angel One · Equity intraday (MIS)",
                  // Export here = the whole desk: every strategy of the table below
                  exportCtx: board.length ? { source: LT_SOURCE, module: "Live Trading",
                    strategies: board.map((s) => ({ id: s.strategy_id, name: s.name, capital: s.allocated_capital || null })) } : undefined,
                  real: { load: () => Promise.resolve(toDbd(closed, positions)), angel: angelBasis } })}>
                View all details
              </button>
            ) : null}
          </div>
          <div className="lt-cal">
            <DayCalendar days={deskStrip} capital={deskCap || undefined} money={rs} basis={angelBasis.basis} />
          </div>
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ textAlign: "left" }}>Date</th><th>Trades</th><th>Win %</th>
                  <th>Deployed</th><th>Net P&amp;L</th><th>ROI (desk)</th><th>ROI (deployed)</th>
                </tr>
              </thead>
              <tbody>
                {daily.map((d) => (
                  <tr key={d.date}>
                    <td style={{ textAlign: "left" }}>{d.date}</td>
                    <td>{d.trades}</td>
                    <td>{(d.win_rate * 100).toFixed(0)}%</td>
                    <td>{inr(d.deployed)}</td>
                    <td className={d.realized_pnl >= 0 ? "gain" : "loss"}>{signed(d.realized_pnl)}</td>
                    <td className={d.roi_pct >= 0 ? "gain" : "loss"}>{pct(d.roi_pct)}</td>
                    <td className={d.deployed_roi_pct >= 0 ? "gain" : "loss"}>{pct(d.deployed_roi_pct)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>)}
      </GlassPanel>

      <GlassPanel title="Angel One account · live">
        {!angel?.available ? (
          <div className="empty">{angel?.reason || "Loading account…"}</div>
        ) : (
          <>
            {angelHeldAt !== null && (
              <div className="who">
                The reading from {clock(angelHeldAt)} IST: Angel turned down the latest read.
              </div>
            )}
            {angel.client_code && (
              <div className="who">
                Connected account: <b>{angel.client_code}</b>
                {angel.account_name ? ` · ${angel.account_name}` : ""}
              </div>
            )}
            <div className="acct">
              <Field label="Available cash" value={inr(angel.available_cash)} tone={(angel.available_cash ?? 0) > 0 ? "gain" : "loss"} />
              <Field label="Net" value={inr(angel.net)} />
              <Field label="Margin used" value={inr(angel.utilised_margin)} />
              <Field label="Collateral" value={inr(angel.collateral)} />
              <Field label="M2M realised" value={signed(angel.m2m_realized)} tone={(angel.m2m_realized ?? 0) >= 0 ? "gain" : "loss"} />
              <Field label="M2M unrealised" value={signed(angel.m2m_unrealized)} tone={(angel.m2m_unrealized ?? 0) >= 0 ? "gain" : "loss"} />
            </div>
            <div className="bpos">
              <div className="bpos-head">
                Broker positions (Angel&apos;s own view): <b>{angel.broker_position_count ?? 0}</b>
              </div>
              {(angel.broker_positions?.length ?? 0) > 0 && (
                <div className="table-scroll">
                  <table className="data-table">
                    <thead>
                      <tr>
                        <th style={{ textAlign: "left" }}>Symbol</th>
                        <th>Product</th>
                        <th>Net qty</th>
                        <th>Buy avg</th>
                        <th>Sell avg</th>
                        <th>LTP</th>
                        <th>P&amp;L</th>
                      </tr>
                    </thead>
                    <tbody>
                      {angel.broker_positions!.map((p, i) => (
                        <tr key={`${p.symbol}-${i}`}>
                          <td style={{ textAlign: "left" }} className="sym">{p.symbol}</td>
                          <td><span className="cat">{p.product}</span></td>
                          <td>{p.net_qty}</td>
                          <td>{inr(p.buy_avg)}</td>
                          <td>{inr(p.sell_avg)}</td>
                          <td>{inr(p.ltp)}</td>
                          <td className={p.pnl >= 0 ? "gain" : "loss"}>{signed(p.pnl)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          </>
        )}
      </GlassPanel>

      <GlassPanel title="Selected strategies">
        {ranks && <RankNote board={ranks} />}
        <p className="muted pool-note">
          {(() => {
            const desk = summary as (LiveTradingSummary & CopyDesk) | null;
            const win = Math.round((desk?.copy_window_s ?? 1200) / 60);
            return `All strategies share one pool: at most ${desk?.max_open_positions ?? 5} real positions at a time, ` +
              `about ${inr(desk?.copy_notional ?? desk?.position_notional)} each, taken in the order their paper trades entered, ` +
              "and never two in one stock. \"Account\" is that pool plus the strategy's own P&L. Each strategy is a Premium " +
              "Strategies paper book (Equity intraday); its real copy keeps the paper trade's side, stop and target and closes " +
              "when the paper trade closes. A paper trade reaches this desk a few minutes after its fill and is copied while " +
              `it is under ${win} minutes old and the price is within half the stop distance of the paper fill. ` +
              "Paper results come from Rs 10 lakh accounts with positions of up to Rs 12.5 lakh: at this desk's size " +
              "Angel's charges are a much larger share of each trade.";
          })()}
        </p>
        <div className="table-scroll">
          <table className="data-table">
            <thead>
              <tr>
                {ranks && <RankTh />}
                <th style={{ textAlign: "left" }}>Strategy</th>
                <th>Category</th>
                <th>Trades</th>
                <th>Win %</th>
                <th>Net P&L</th>
                <th>Account</th>
                <th title="One box per IST day this strategy closed a real trade: the number is the day of the month, boxes read oldest to latest (left to right, then the next row) under each month, the latest day is outlined; the latest 12 show, +N more days shows the rest; green in profit, red in loss, grey flat. Hover a box for its date, net P&L, return on the desk's ceiling and trades">Daily performance</th>
                <th title={MONTH_HEAD_TITLE}>Monthly performance</th>
                <th title={EQ_HEAD_TITLE}>Equity curve</th>
                <th title="Days in profit, of the days with a closed real trade">Win days</th>
                <th title="Days in loss, of the days with a closed real trade">Loss days</th>
                <th title="Days in profit as a share of the days with a closed real trade; the bar shows profit, flat and loss days">Win/Loss %</th>
                <th>Forward test</th>
                <th>Live trade</th>
              </tr>
            </thead>
            <tbody>
              {sortByRank(board, ranks, (s) => s.strategy_id).map((s) => (
                <tr key={s.strategy_id} className={s.enabled ? "" : "disabled-row"}>
                  {ranks && <RankTd board={ranks} id={s.strategy_id} />}
                  <td className="stratcell" style={{ textAlign: "left" }}
                    {...lbAttrs(s.strategy_id, LT_SOURCE, { name: s.name, capital: s.allocated_capital || undefined })}>
                    {closed ? (
                      <RowPickMark pick={{ board: "live-trading", id: s.strategy_id, name: s.name, market: s.category, capital: deskCap || null, capKind: "pool", words: REAL_ANGEL,
                        days: stratDays?.[s.strategy_id] ?? NO_DAYS,
                        load: () => Promise.resolve(toDbd(closed.filter((t) => t.strategy_id === s.strategy_id), positions.filter((p) => openStrategy(p) === s.strategy_id))) }} />
                    ) : null}
                    <span className="sname">
                      {s.is_anti && <span className="anti">ANTI</span>}
                      {s.name}
                    </span>
                    {closed ? (
                      <button type="button" className="lt-dbd"
                        title="Its day-by-day real-money P&L: the daily boxes, win and loss days, the calendar, the daily table, cumulative curve, overall figures, a projection and every real trade"
                        onClick={() => {
                          const mine = closed.filter((t) => t.strategy_id === s.strategy_id);
                          const open = positions.filter((p) => openStrategy(p) === s.strategy_id);
                          setDbd({ id: s.strategy_id, name: s.name.includes(" · ") ? s.name.slice(s.name.indexOf(" · ") + 3) : s.name,
                            capital: deskCap, market: `${s.category} · Angel One`,
                            exportCtx: { source: LT_SOURCE, module: "Live Trading", strategies: [{ id: s.strategy_id, name: s.name }],
                              only: { id: s.strategy_id, name: s.name } },
                            real: { load: () => Promise.resolve(toDbd(mine, open)), angel: angelBasis } });
                        }}>
                        View all details
                      </button>
                    ) : null}
                  </td>
                  <td><span className="cat">{s.category}</span></td>
                  <td>{s.trades}</td>
                  <td>{s.trades ? `${(s.win_rate * 100).toFixed(1)}%` : "-"}</td>
                  <td className={s.net_pnl >= 0 ? "gain" : "loss"}>{signed(s.net_pnl)}</td>
                  <td>{inr(s.allocated_capital)}</td>
                  {(() => {
                    const ds = stratDays ? stratDays[s.strategy_id] ?? [] : null;
                    const dc = ds ? dayCounts(ds) : null;
                    return (<>
                      <td className="lt-dayc" data-lb-days={ds ? "ready" : closedErr ? "error" : "loading"}>
                        {ds && ds.length ? <DayStrip days={ds} max={12} capital={deskCap || undefined} money={rs} />
                          : <span className="muted">{ds ? "no closed real trade yet" : closedErr ? "could not read" : "…"}</span>}
                      </td>
                      {/* 13 Dec 2026: Monthly performance and Equity curve, on the boxes' basis (the desk's ceiling) */}
                      <MonthEquityTds id={s.strategy_id} label={s.name} days={ds} state={ds ? "ready" : closedErr ? "error" : "loading"}
                        capital={deskCap || undefined} money={rs} />
                      <td className="gain">{dc && dc.n ? dc.up : "—"}</td>
                      <td className="loss">{dc && dc.n ? dc.down : "—"}</td>
                      <td className="lt-dayc">{ds && ds.length ? <WinLossBar days={ds} /> : "—"}</td>
                    </>);
                  })()}
                  <td>
                    <span className={`verdict v-${(s.verdict || "NOT_REGISTERED").toLowerCase()}`}
                          title={(s as LiveTradingScore & Overridable).override && s.verdict !== "CONFIRMED"
                            ? `Not confirmed by a forward test — trades real money by ${(s as LiveTradingScore & Overridable).override}`
                            : s.validated ? "Confirmed by its pre-registered forward test — may trade real money"
                                          : "Not confirmed by a forward test — cannot trade real money"}>
                      {(s.verdict || "NOT_REGISTERED").replace("_", " ").toLowerCase()}
                      {(s as LiveTradingScore & Overridable).override && s.verdict !== "CONFIRMED" ? " · overridden" : ""}
                    </span>
                  </td>
                  <td>
                    <button
                      className={`mini-switch ${s.enabled ? "on" : "off"}`}
                      onClick={() => toggleStrategy(s)}
                      disabled={busy}
                      title={s.enabled ? "Enabled — takes new live entries" : "Disabled — no new live entries"}
                    >
                      <span className="mini-knob" />
                      <span className="mini-label">{s.enabled ? "ON" : "OFF"}</span>
                    </button>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {removed && (
          <p className="muted pool-note removed-note">
            {`No longer on this desk, so they place no new trades: ${removed
              .map(([id, r]) => `${id} ${r.n} closed trade${r.n === 1 ? "" : "s"} ${signed(r.pnl)}`)
              .join(" · ")}. Their real trades stay in the desk's totals, the daily P&L and the Trade history.`}
          </p>
        )}
      </GlassPanel>

      {(() => {
        const today = (summary as (LiveTradingSummary & CopyDesk) | null)?.copy_today;
        if (!today) return null;
        return (
          <GlassPanel title={`Today's paper signals (${today.length})`}>
            {today.length === 0 ? (
              <p className="muted">
                No paper trade from the switched-on strategies yet today. While the desk is armed, each one is
                copied as soon as it reaches this desk.
              </p>
            ) : (
              <div className="table-scroll">
                <table className="data-table">
                  <thead>
                    <tr>
                      <th style={{ textAlign: "left" }}>Time (IST)</th>
                      <th style={{ textAlign: "left" }}>Strategy</th>
                      <th style={{ textAlign: "left" }}>Symbol</th>
                      <th>Side</th>
                      <th style={{ textAlign: "left" }}>What the desk did</th>
                    </tr>
                  </thead>
                  <tbody>
                    {today.map((c) => (
                      <tr key={c.parent_id}>
                        <td style={{ textAlign: "left" }}>
                          {c.at ? new Date(c.at).toLocaleTimeString("en-IN", { timeZone: "Asia/Kolkata", hour12: false }) : "-"}
                        </td>
                        <td style={{ textAlign: "left" }}>{c.strategy_name ?? c.strategy_id ?? "-"}</td>
                        <td style={{ textAlign: "left" }} className="sym">{c.symbol}</td>
                        <td><span className={c.side === "BUY" ? "side buy" : "side sell"}>{c.side}</span></td>
                        <td style={{ textAlign: "left" }} className={c.decision === "opened" ? "gain" : "muted"}>
                          {c.decision === "opened" ? "Copied: real order placed" : c.decision}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassPanel>
        );
      })()}

      <GlassPanel title={`Open positions (${positions.length})`}>
        {!positions.length ? (
          <div className="empty">No open positions.</div>
        ) : (
          <div className="table-scroll">
            <table className="data-table">
              <thead>
                <tr>
                  <th style={{ textAlign: "left" }}>Symbol</th>
                  <th style={{ textAlign: "left" }}>Strategy</th>
                  <th>Side</th>
                  <th>Qty</th>
                  <th>Entry</th>
                  <th>LTP</th>
                  <th>Target</th>
                  <th>Stop</th>
                  <th>Unrealised</th>
                  <th>Order id</th>
                </tr>
              </thead>
              <tbody>
                {positions.map((p) => (
                  <tr key={p.position_id}>
                    <td style={{ textAlign: "left" }} className="sym">{p.symbol}</td>
                    <td style={{ textAlign: "left" }} className="pstrat">
                      {p.is_anti && <span className="anti">ANTI</span>}{p.strategy_name}
                    </td>
                    <td><span className={p.side === "BUY" ? "side buy" : "side sell"}>{p.side}</span></td>
                    <td>{p.qty}</td>
                    <td>{inr(p.entry_price)}</td>
                    <td>{inr(p.ltp)}</td>
                    <td className="gain">
                      {p.target === null || p.target === undefined
                        ? <span className="muted" title="No fixed target: the real position closes when its paper trade closes, at the stop, or at the session square-off">paper</span>
                        : inr(p.target)}
                    </td>
                    <td className="loss">{inr(p.stoploss)}</td>
                    <td className={p.unrealized_pnl >= 0 ? "gain" : "loss"}>{signed(p.unrealized_pnl)} <span className="muted">({pct(p.pnl_pct)})</span></td>
                    <td className="muted oid">{p.entry_order_id || "-"}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </GlassPanel>

      <TradeHistory closedCount={summary?.closed_positions} realized={summary?.realized_pnl} />

      <DeskHistory deskKey={"live-trading"} />

      {/* View all details (5 Dec 2026): over the page, as on the Premium Strategies and Delta tables */}
      {dbd && typeof document !== "undefined" && createPortal(<DayByDay target={dbd} onClose={closeDbd} />, document.body)}

      <style jsx>{`
        .roi-row { display: grid; gap: 12px; grid-template-columns: repeat(auto-fit, minmax(180px, 1fr)); }
        .roi { padding: 12px 14px; border-radius: 10px; background: var(--panel); border: 1px solid var(--panel-border); }
        .roi-label { font-size: 10px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-muted); }
        .roi-value { margin-top: 5px; font-family: var(--font-data); font-variant-numeric: tabular-nums; font-size: 20px; font-weight: 700; }
        .roi-sub { margin-top: 3px; font-size: 10.5px; color: var(--text-faint); }
        .roi-note { grid-column: 1 / -1; margin: 0; font-size: 11px; line-height: 1.6; color: var(--text-faint); }
        .page { display: flex; flex-direction: column; gap: 16px; }
        .gate { padding: 14px 18px; border-radius: 12px; border: 1px solid; font-size: 12.5px; line-height: 1.55; }
        .gate.blocked { background: rgba(224, 49, 49, 0.06); border-color: rgba(224, 49, 49, 0.35); }
        .gate.ok { background: var(--canvas-soft); border-color: var(--panel-border); }
        .gate-title { font-weight: 800; font-size: 13.5px; display: flex; flex-wrap: wrap; align-items: baseline; gap: 10px; }
        .gate.blocked .gate-title { color: var(--loss); }
        .gate-count { font-weight: 600; font-size: 11.5px; color: var(--text-muted); }
        .gate-list { margin: 8px 0 0; padding-left: 18px; }
        .gate-list li { margin: 3px 0; }
        .warn-list { color: var(--text-muted); }
        .gate-note { margin: 10px 0 0; font-size: 11.5px; color: var(--text-faint); }
        .ledger { padding: 10px 14px; border-radius: 9px; background: var(--canvas-soft); border: 1px solid var(--panel-border); font-size: 12px; color: var(--text-muted); }
        .ledger .est { color: var(--warn, #b7791f); }
        .ledger .bad { color: var(--loss); font-weight: 700; }
        .verdict { font-size: 10.5px; font-weight: 800; letter-spacing: 0.03em; text-transform: uppercase; padding: 3px 7px; border-radius: 6px; white-space: nowrap; background: var(--canvas-soft); color: var(--text-faint); border: 1px solid var(--panel-border); }
        .verdict.v-confirmed { color: var(--gain); background: var(--gain-dim); border-color: transparent; }
        .verdict.v-failed { color: var(--loss); background: var(--loss-dim); border-color: transparent; }
        .verdict.v-incubating { color: var(--text-muted); }
        .notice { padding: 10px 14px; border-radius: 9px; background: var(--canvas-soft); border: 1px solid var(--panel-border); font-size: 12.5px; cursor: pointer; }
        .warn { padding: 12px 16px; border-radius: 10px; background: var(--loss-dim); border: 1px solid rgba(224,49,49,0.35); color: var(--loss); font-size: 12.5px; line-height: 1.55; }
        .angel-held { padding: 10px 14px; border-radius: 9px; background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); font-size: 12px; line-height: 1.55; }
        .who { font-size: 12px; color: var(--text-muted); padding: 2px 2px 12px; }
        .acct { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 14px; padding: 4px 2px 14px; }
        .bpos { border-top: 1px solid var(--panel-border); padding-top: 12px; }
        .bpos-head { font-size: 12px; color: var(--text-muted); margin-bottom: 8px; }
        .arm-banner { display: flex; align-items: center; justify-content: space-between; gap: 16px; padding: 18px 22px; border-radius: 14px; border: 1px solid; }
        .arm-banner.on { background: rgba(var(--gain-rgb), 0.10); border-color: rgba(var(--gain-rgb), 0.4); }
        .arm-banner.off { background: rgba(224, 49, 49, 0.08); border-color: rgba(224, 49, 49, 0.35); }
        .arm-title { font-family: var(--font-display); font-weight: 800; font-size: 18px; display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
        .arm-banner.on .arm-title { color: var(--gain); }
        .arm-banner.off .arm-title { color: var(--loss); }
        .mode-tag { font-size: 10px; font-weight: 800; letter-spacing: 0.05em; padding: 3px 8px; border-radius: 6px; background: var(--canvas-soft); color: var(--text-muted); border: 1px solid var(--panel-border); }
        .arm-sub { font-size: 12.5px; color: var(--text-muted); margin-top: 4px; }
        .switch { position: relative; width: 128px; height: 46px; border-radius: 24px; border: none; cursor: pointer; display: flex; align-items: center; transition: background 0.15s; flex-shrink: 0; }
        .switch.on { background: var(--gain); justify-content: flex-end; }
        .switch.off { background: var(--loss); justify-content: flex-start; }
        .switch:disabled { opacity: 0.6; cursor: default; }
        .knob { width: 38px; height: 38px; border-radius: 50%; background: #fff; margin: 0 4px; box-shadow: 0 1px 4px rgba(0,0,0,0.3); }
        .switch-label { position: absolute; top: 50%; transform: translateY(-50%); color: #fff; font-weight: 800; font-size: 13px; letter-spacing: 0.05em; }
        .switch.on .switch-label { left: 18px; }
        .switch.off .switch-label { right: 16px; }
        .controls { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
        .ctl { background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); padding: 9px 14px; border-radius: 9px; font-size: 12px; font-weight: 700; cursor: pointer; }
        .ctl.kill-on { background: var(--loss-dim); border-color: rgba(224,49,49,0.4); color: var(--loss); }
        .ctl.panic { color: var(--loss); border-color: rgba(224,49,49,0.4); }
        .ctl:disabled { opacity: 0.6; cursor: default; }
        .broker { font-size: 12px; font-weight: 700; padding: 6px 10px; border-radius: 7px; }
        .broker.ok { color: var(--gain); background: var(--gain-dim); }
        .broker.bad { color: var(--loss); background: var(--loss-dim); }
        .breaker { font-size: 12px; font-weight: 700; color: var(--loss); }
        .rejects { font-size: 11.5px; color: var(--text-faint); margin-left: auto; }
        .tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(150px, 1fr)); gap: 12px; }
        .empty { padding: 22px 20px; font-size: 13px; color: var(--text-faint); }
        .table-scroll { overflow-x: auto; }
        .data-table { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; white-space: nowrap; }
        .data-table th { text-align: center; padding: 9px 12px; font-size: 10px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-muted); border-bottom: 1px solid var(--panel-border); }
        .data-table td { padding: 9px 12px; text-align: center; border-bottom: 1px solid var(--canvas-soft); }
        tr.disabled-row { opacity: 0.5; }
        .sname { font-weight: 600; display: inline-flex; align-items: center; gap: 7px; }
        .data-table td.stratcell { white-space: normal; min-width: 150px; max-width: 300px; }
        .anti { font-size: 9px; font-weight: 800; padding: 1px 5px; border-radius: 4px; background: var(--brand-dim); color: var(--brand); }
        .cat { font-size: 10px; font-weight: 700; padding: 2px 8px; border-radius: 6px; background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); }
        .sym { font-weight: 700; }
        .pstrat { color: var(--text-muted); display: inline-flex; align-items: center; gap: 6px; }
        .side { font-weight: 800; font-size: 11px; padding: 2px 8px; border-radius: 6px; }
        .side.buy { color: var(--gain); background: var(--gain-dim); }
        .side.sell { color: var(--loss); background: var(--loss-dim); }
        .oid { font-size: 10.5px; }
        .mini-switch { position: relative; width: 62px; height: 26px; border-radius: 14px; border: none; cursor: pointer; display: flex; align-items: center; }
        .mini-switch.on { background: var(--gain); justify-content: flex-end; }
        .mini-switch.off { background: var(--text-faint); justify-content: flex-start; }
        .mini-switch:disabled { opacity: 0.6; cursor: default; }
        .mini-knob { width: 20px; height: 20px; border-radius: 50%; background: #fff; margin: 0 3px; }
        .mini-label { position: absolute; top: 50%; transform: translateY(-50%); color: #fff; font-weight: 800; font-size: 9px; }
        .mini-switch.on .mini-label { left: 9px; }
        .mini-switch.off .mini-label { right: 8px; }
        .muted { color: var(--text-faint); }
        .pool-note { margin: 0 0 10px; font-size: 12px; line-height: 1.5; }
        .removed-note { margin: 10px 0 0; }
        .arm-banner.unknown { background: var(--canvas-soft); border-color: var(--panel-border); }
        .arm-banner.unknown .arm-title { color: var(--text-muted); }
        .switch.unknown { background: var(--text-faint); justify-content: center; }
        .switch.unknown .switch-label { left: 50%; right: auto; transform: translate(-50%, -50%); }
        .switch.unknown .knob { display: none; }
        .broker.unknown { color: var(--text-muted); background: var(--canvas-soft); }
        .gain { color: var(--gain); }
        .loss { color: var(--loss); }
        .lt-days { display: flex; flex-wrap: wrap; align-items: flex-start; justify-content: space-between; gap: 10px 16px; padding: 4px 2px 0; }
        .lt-cal { margin: 16px 0 14px; padding-bottom: 12px; border-bottom: 1px solid var(--panel-border); }
        .data-table td.lt-dayc { min-width: 150px; white-space: normal; }
        .lt-dayc :global(.ps-pos) { color: var(--gain); }
        .lt-dayc :global(.ps-neg) { color: var(--loss); }
        .lt-dbd { display: block; margin-top: 6px; padding: 3px 10px; border: 1px solid var(--panel-border); border-radius: 8px;
          background: var(--canvas-soft); color: var(--text-muted); font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap; }
        .lt-dbd:hover { border-color: var(--panel-border-hover); color: var(--text); }
        .lt-days .lt-dbd { margin-top: 0; }
      `}</style>
    </div>
  );
}

function Field({ label, value, tone }: { label: string; value: string; tone?: "gain" | "loss" }) {
  return (
    <div className="f">
      <div className="f-label">{label}</div>
      <div className={`f-value ${tone ?? ""}`}>{value}</div>
      <style jsx>{`
        .f-label { font-size: 10px; font-weight: 700; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-muted); }
        .f-value { font-weight: 700; font-size: 16px; margin-top: 4px; font-variant-numeric: tabular-nums; }
        .f-value.gain { color: var(--gain); }
        .f-value.loss { color: var(--loss); }
      `}</style>
    </div>
  );
}

function Tile({ label, value, sub, tone }: { label: string; value: string; sub?: string; tone?: "gain" | "loss" }) {
  return (
    <div className="tile">
      <div className="t-label">{label}</div>
      <div className={`t-value ${tone ?? ""}`}>{value}</div>
      {sub && <div className="t-sub">{sub}</div>}
      <style jsx>{`
        .tile { background: var(--panel); border: 1px solid var(--panel-border); border-radius: 12px; padding: 14px 16px; }
        .t-label { font-size: 10px; font-weight: 700; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-muted); }
        .t-value { font-family: var(--font-display); font-weight: 800; font-size: 22px; margin-top: 6px; }
        .t-value.gain { color: var(--gain); }
        .t-value.loss { color: var(--loss); }
        .t-sub { font-size: 11px; color: var(--text-faint); margin-top: 4px; }
      `}</style>
    </div>
  );
}
