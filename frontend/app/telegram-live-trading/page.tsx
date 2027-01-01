"use client";

// Telegram Live Trading Indian Option (1 Jan 2027, the owner's ask: "take same ui copy of the Indian Market Option Live
// Trading module"): REAL MONEY on Angel One. The option-buying calls of four public Telegram channels become real orders;
// entry, targets and stop loss come from the channel's own post (no stop loss in it: 30% below the buying price, the
// owner's word of 1 Jan 2027). Each channel has its own switch and lots and starts
// OFF. Backend: app/services/telegram_live_engine.py, /api/telegram-live.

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
  CHANNELS,
  channelUrl,
  closeAll,
  closePosition,
  fetchClosed,
  fetchDaily,
  fetchOrders,
  fetchSummary,
  postUrl,
  setChannel,
  type Call,
  type Channel,
  type Day,
  type OrderEvent,
  type Position,
  type Summary,
} from "../../lib/telegramLive";

const POLL_MS = 10_000;
const SLOW_POLL_MS = 60_000;
const DAYS_READ = 400;
const DAILY_ROWS = 120;
const LOG_ROWS = 100;

const num = (v: number, dp = 0) => v.toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp });
const inr = (v: number | null | undefined, dp = 0) => (v == null || !Number.isFinite(v) ? "—" : `₹${num(v, dp)}`);
const sign = (v: number) => (v > 0 ? "+" : v < 0 ? "−" : "");
const sinr = (v: number | null | undefined) => (v == null || !Number.isFinite(v) ? "—" : `${sign(v)}₹${num(Math.abs(v), 2)}`);
const pct = (v: number | null | undefined, dp = 1) => (v == null || !Number.isFinite(v) ? "—" : `${v.toFixed(dp)}%`);
/** "+₹1,250.00 (+4.2%)": a result with its share of the money it used */
const moneyPct = (v: number | null | undefined, base: number | null | undefined) =>
  v == null || !Number.isFinite(v) ? "—" : base ? `${sinr(v)} (${sign(v)}${num(Math.abs((v / base) * 100), 1)}%)` : sinr(v);
const tone = (v: number | null | undefined) => (v == null ? "" : v > 0 ? "g" : v < 0 ? "l" : "");
/** a premium: "₹470", "₹87.80" */
const px = (v: number | null | undefined) => (v == null ? "—" : `₹${num(v, Number.isInteger(v) ? 0 : 2)}`);
const lotsOf = (n: number) => `${n} lot${n === 1 ? "" : "s"}`;

// every time on this page is Indian time in 12 hours
const IST = "Asia/Kolkata";
const clean = (s: string) => s.replace(/[\u202f\u00a0]/g, " ").replace(/\b(am|pm)\b/i, (x) => x.toUpperCase());
const hm = (iso: string | null | undefined, seconds = false) =>
  iso ? clean(new Date(iso).toLocaleTimeString("en-IN", { timeZone: IST, hour: "numeric", minute: "2-digit", ...(seconds ? { second: "2-digit" } : {}), hour12: true })) : "—";
const dayTime = (iso: string | null | undefined) =>
  iso ? `${new Date(iso).toLocaleDateString("en-IN", { timeZone: IST, day: "numeric", month: "short" })}, ${hm(iso)}` : "—";
const dayOf = (iso: string) => new Date(iso).toLocaleDateString("en-CA", { timeZone: IST });
/** "9:41 AM" today, "1 Jan, 9:41 AM" on another day */
const when = (iso: string | null | undefined, now: string, seconds = false) => (iso && dayOf(iso) !== dayOf(now) ? dayTime(iso) : hm(iso, seconds));
/** "15:12" -> "3:12 PM" */
const clock = (t: string) => { const [h, m] = t.split(":").map(Number); return `${h % 12 || 12}:${String(m).padStart(2, "0")} ${h < 12 ? "AM" : "PM"}`; };
/** "2027-01-07" -> "7 Jan 2027"; "2027-01" (the post names only the month) -> "Jan 2027" */
const dayName = (d: string | null | undefined) =>
  d ? new Date(`${d.length === 7 ? `${d}-15` : d.slice(0, 10)}T12:00:00+05:30`).toLocaleDateString("en-IN",
    { timeZone: IST, ...(d.length === 7 ? {} : { day: "numeric" as const }), month: "short", year: "numeric" }) : "";
/** The server's sentences as this page writes: "15:20" -> "3:20 PM", "Rs 470" -> "₹470" */
const words = (text: string | null | undefined) =>
  (text ?? "").replace(/(^|[^\d:])([01]\d|2[0-3]):([0-5]\d)(?![\d:]|\s*[ap]m)/gi, (_, a: string, h: string, m: string) => a + clock(`${h}:${m}`))
    .replace(/\bRs\.? ?(?=\d)/g, "₹");

const WHY: Record<string, string> = {
  target: "Target reached",
  stop: "Stop loss",
  channel_exit: "The channel said sell",
  manual: "Closed by you",
  square_off: "Day's end: everything is sold",
  broker_squared_off: "Closed at Angel (by its own square-off, or by hand)",
  entry_not_filled: "Buy order not filled",
};
const whyClosed = (r: string | null) => (r ? WHY[r] ?? r.replace(/_/g, " ") : "—");

/** Each channel's days, oldest first, from the Daily P&L rows (newest first from the API). */
function daysByChannel(days: Day[]): Record<string, StripDay[]> {
  const by: Record<string, StripDay[]> = {};
  [...days].sort((a, b) => a.date.localeCompare(b.date)).forEach((d) => {
    Object.entries(d.by_channel ?? {}).forEach(([c, pnl]) => { (by[c] = by[c] ?? []).push({ date: d.date, pnl }); });
  });
  return by;
}

const secs = (iso: string | null | undefined): number | null => {
  const t = iso ? Date.parse(iso) : NaN;
  return Number.isNaN(t) ? null : t / 1000;
};

/** A channel's real trades as View all details reads them, newest first. */
function toDbd(closed: Position[], open: Position[]): DbdTrade[] {
  const live = open.map((p): DbdTrade => ({ id: p.id, date: "", open: true, pnl: (p.booked_pnl ?? 0) + (p.unrealized_pnl ?? 0), sym: p.tradingsymbol,
    side: 1, qty: p.qty_open || p.qty, entry: p.entry_price, last: p.ltp, entry_t: secs(p.filled_at ?? p.opened_at) }));
  const shut = closed.map((p): DbdTrade => ({ id: p.id, date: p.closed_on ?? "", pnl: p.realized_pnl ?? 0, sym: p.tradingsymbol,
    side: 1, qty: p.qty, entry: p.entry_price, exit: p.exit_price, entry_t: secs(p.filled_at ?? p.opened_at),
    exit_t: secs(p.closed_at), reason: whyClosed(p.exit_reason) }));
  return [...live, ...shut.sort((a, b) => (b.exit_t ?? 0) - (a.exit_t ?? 0))];
}

function stateText(p: Position): { text: string; cls: string } {
  if (p.reconcile_status === "mismatch") return { text: `Disagrees with Angel: ${words(p.reconcile_note)}. No automatic sale: check the Angel app.`, cls: "l" };
  if (p.status === "PENDING") return { text: `Buy order sent, limit ${px(p.entry_limit)}`, cls: "w" };
  if (p.exit_working) return { text: `Sell order sent: ${whyClosed(p.exit_reason).toLowerCase()}`, cls: "w" };
  // "target" stays on a position whose first lots are sold: only the other reasons mean that all of it goes
  const why = p.close_requested ? "manual" : p.exit_reason;
  if (why && (why !== "target" || p.qty_open === p.qty))
    return { text: `To be sold: ${whyClosed(why).toLowerCase()}${p.last_exit_error ? ` (Angel: ${p.last_exit_error})` : ""}`, cls: "w" };
  return { text: p.qty_open < p.qty ? "Open, a part is sold" : "Open", cls: "" };
}

/** How many lots go to which target. */
function lotPlan(n: number): string {
  if (n === 1) return "sold at target 1";
  if (n === 2) return "1 at target 1, 1 at target 2";
  return "shared over its targets";
}
/** The same for a question: some calls (HDFC SKY's) have one target only. */
const fullPlan = (n: number) => `${lotPlan(n)}${n > 1 ? "; a call with only one target: all of them there" : ""}`;

const entryWords = (ek: string | null, e: number[] | null) =>
  !e || !e.length ? "—" : `${ek === "above" ? "above" : "at"} ${px(e[0])}${e.length > 1 && e[e.length - 1] !== e[0] ? `–${num(e[e.length - 1])}` : ""}`;
const targetWords = (t: number[] | null) => (t && t.length ? t.map((v) => px(v)).join(" / ") : "—");
/** The words of the contract: "SENSEX 81300 CE, 7 Jan 2027" */
const contractWords = (c: { underlying: string | null; strike: number | null; option_type: string | null }) =>
  c.underlying && c.strike && c.option_type ? `${c.underlying} ${c.strike} ${c.option_type}` : null;

/** What became of a call, in plain words. */
function callState(c: Call, p: Position | undefined): { text: string; cls: string; why: string | null } {
  if (c.status === "ordered") {
    if (!p) return { text: "Ordered", cls: "g", why: c.reason };
    if (p.status === "PENDING") return { text: "Buy order sent", cls: "w", why: `limit ${px(p.entry_limit)}` };
    if (p.status === "OPEN") return { text: `Bought at ${px(p.entry_price)}`, cls: "g", why: "open now" };
    if (p.status === "VOID") return { text: "Not bought", cls: "l", why: words(p.void_reason) || "the order was not filled" };
    return { text: `Bought and sold: ${moneyPct(p.realized_pnl, p.premium)}`, cls: tone(p.realized_pnl), why: whyClosed(p.exit_reason) };
  }
  const why = words(c.reason);
  return ({
    waiting: { text: "Waiting for the price", cls: "w", why },
    missed: { text: "Not bought", cls: "", why },
    refused: { text: "Refused", cls: "l", why },
    off: { text: "Not traded", cls: "", why: why || "the channel was OFF" },
    old: { text: "Not traded", cls: "", why: why || "the post was too old" },
  } as Record<string, { text: string; cls: string; why: string | null }>)[c.status] ?? { text: c.status, cls: "", why };
}

/** The events of the order log in plain words. New calls are not in it: they stand in "Calls of today". */
const EVENT: Record<string, string> = {
  cancel: "Cancel sent to Angel", filled: "Bought", sold: "Sold", void: "Nothing bought", closed: "Trade closed",
  exit_decided: "Everything left is to be sold", target_touched: "Target reached", mismatch: "Disagrees with Angel",
  desk_stop: "No stop loss in the call: this one is used", channel_stop: "The channel moved its stop loss", channel_stop_ignored: "The channel's new stop loss is not taken",
  channel_exit: "The channel said sell", channel_exit_ignored: "The channel said sell: not followed",
  call_edited: "The channel changed its targets or stop loss", call_changed_after_order: "The channel changed its post after the order",
  sold_elsewhere: "Sold outside this module (by hand, or by Angel)", close_requested: "Close: pressed by you", close_all: "Stop all: pressed by you",
};
const CALL_EVENTS = ["call", "call_changed", "call_done"];

function eventWhat(o: OrderEvent, who: string): string {
  if (o.kind === "setting")
    return `${who}: ${[o.on != null ? (o.on ? "ON" : "OFF") : null, o.lots != null ? lotsOf(o.lots) : null,
      o.follow_exits != null ? `sells when the channel says so: ${o.follow_exits ? "ON" : "OFF"}` : null].filter(Boolean).join(", ")}`;
  if (o.kind !== "order") return EVENT[o.kind] ?? o.kind.replace(/_/g, " ");
  const why = /\((\w+)\)/.exec(o.purpose ?? "")?.[1];
  return o.side === "SELL" ? `Sell order${why ? `: ${whyClosed(why).toLowerCase()}` : ""}` : "Buy order";
}

/** What came of it, with its colour. */
function eventResult(o: OrderEvent): { text: string; cls: string } {
  const id = o.order_id ? ` · ${o.order_id}` : "";
  if (o.kind === "order") return o.state === "placed" ? { text: `sent to Angel${id}`, cls: "g" }
    : o.state === "rejected" ? { text: "refused by Angel", cls: "l" } : { text: "no answer yet: looked for at Angel", cls: "w" };
  if (o.kind === "cancel") return { text: `${o.ok ? "sent" : "failed"}${id}`, cls: o.ok ? "" : "l" };
  if (o.net != null) return { text: `net ${sinr(o.net)}`, cls: tone(o.net) };
  return { text: o.reason ? words(whyClosed(o.reason)) : "", cls: "" };
}
const eventPrice = (o: OrderEvent) => (o.limit != null ? `limit ${px(o.limit)}` : o.stop != null ? `stop loss ${px(o.stop)}` : o.price != null ? px(o.price) : "");

/** What the owner must know now. The server's own warnings come first; one of these is left out when they say it already. */
function deskWarnings(s: Summary): string[] {
  const out: { key: string; text: string }[] = [];
  const d = s.desk;
  const why = (e: string | null | undefined) => (e ? ` (${e})` : "");
  const on = s.channels.filter((c) => c.on);
  const time = d.now_ist.slice(11, 16);
  if (d.main_control_on === false && on.length)
    out.push({ key: "Main Control", text: `Main Control has this module switched OFF: nothing is bought, although ${on.length === 1 ? "1 channel is" : `${on.length} channels are`} ON here.` });
  if (!d.angel_configured) out.push({ key: "not connected", text: "Angel One is not connected on the server: nothing can be bought." });
  if (!s.account.ok) out.push({ key: "funds", text: `Angel's funds could not be read${why(s.account.error)}: no call is bought until they can.` });
  if (s.segments.bse_fo === false)
    out.push({ key: "BSE F&O", text: "BSE F&O is OFF in your Angel One account: every SENSEX and BANKEX call will be refused. Switch that segment on at Angel One." });
  if (s.segments.nse_fo === false)
    out.push({ key: "NSE F&O", text: "NSE F&O is OFF in your Angel One account: every NIFTY, BANKNIFTY and share option call will be refused. Switch that segment on at Angel One." });
  // the list is renewed every trading morning: before 8:30 AM and after the last buy its age says nothing
  if (!s.contracts.ok && d.trading_day && time >= "08:30" && time < d.entry_cutoff)
    out.push({ key: "contract list", text: `Angel's contract list of today is not loaded${why(s.contracts.error)}: no call can be bought until it is.` });
  if (d.in_session && d.main_control_on !== false) {
    const now = Date.parse(d.now_ist);
    on.forEach((c) => {
      // one failed look is nothing: the next comes a few seconds later
      if (c.read.at ? now - Date.parse(c.read.at) < 60_000 : c.read.ok === null) return;
      out.push({ key: c.title, text: `${c.title} is ON, but its page could not be read${c.read.at ? ` since ${hm(c.read.at)}` : ""}${why(c.read.error)}: new calls of it are not seen.` });
    });
  }
  return [...s.warnings, ...out.filter((o) => !s.warnings.some((w) => w.includes(o.key))).map((o) => o.text)].map(words);
}

/** "Most of its calls have no stop loss: ..." and what the desk does then. */
const stopNote = (c: Channel) => c.stop_note || null;

const Out = () => (
  <svg viewBox="0 0 24 24" width="11" height="11" fill="none" stroke="currentColor" strokeWidth="2.4" strokeLinecap="round" strokeLinejoin="round" aria-hidden="true">
    <path d="M7 17L17 7M9 7h8v8" />
  </svg>
);

function Toggle({ on, disabled, label, title, onClick }: { on: boolean; disabled: boolean; label: string; title: string; onClick: () => void }) {
  return (
    <button type="button" role="switch" aria-checked={on} aria-label={label} className={`tl-mini${on ? " on" : ""}`} disabled={disabled} title={title} onClick={onClick}>
      <span className="tl-mini-k" aria-hidden="true" />
      <span className="tl-mini-t">{on ? "On" : "Off"}</span>
    </button>
  );
}

function LotStepper({ value, max, disabled, onSave }: { value: number; max: number; disabled: boolean; onSave: (n: number) => void }) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  const clamp = (n: number) => Math.min(max, Math.max(1, Math.round(n)));
  const dirty = draft !== value;
  return (
    <span className="tl-lot-cell">
      <span className={`tl-lot${dirty ? " dirty" : ""}`}>
        <button type="button" className="tl-lot-b tl-dec" aria-label="One lot fewer" disabled={disabled || draft <= 1}
          onClick={() => setDraft(clamp(draft - 1))} />
        <input type="number" className="tl-lot-v" aria-label="Lots a trade" min={1} max={max} step={1} value={draft} disabled={disabled}
          onChange={(e) => { const n = Number(e.target.value); if (Number.isFinite(n) && e.target.value !== "") setDraft(clamp(n)); }}
          onKeyDown={(e) => { if (e.key === "Enter" && dirty && !disabled) onSave(draft); if (e.key === "Escape") setDraft(value); }} />
        <button type="button" className="tl-lot-b tl-inc" aria-label="One lot more" disabled={disabled || draft >= max}
          onClick={() => setDraft(clamp(draft + 1))} />
        {dirty && (
          <>
            <button type="button" className="tl-lot-save" disabled={disabled} onClick={() => onSave(draft)}>Save</button>
            <button type="button" className="tl-lot-b tl-undo" aria-label="Undo" disabled={disabled} onClick={() => setDraft(value)} />
          </>
        )}
      </span>
      <span className="tl-lot-m">{`${lotsOf(draft)}: ${lotPlan(draft)}`}</span>
    </span>
  );
}

/** Each part of a position: its target, its lots, and whether it is sold. */
function Parts({ p }: { p: Position }) {
  if (!p.parts?.length) return <span className="tl-dim">no target in the call</span>;
  return (
    <span className="tl-parts">
      {p.parts.map((t, i) => (
        <span key={i} className={`tl-part${t.sold ? " sold" : ""}`}>
          <b>{t.target != null ? px(t.target) : "no target"}</b>{` · ${lotsOf(t.lots)}`}{t.sold ? ` · sold${t.price != null ? ` at ${px(t.price)}` : ""}` : " · waits"}
        </span>
      ))}
    </span>
  );
}

export default function TelegramLiveTradingPage() {
  const [summary, setSummary] = useState<Summary | null>(null);
  const [closed, setClosed] = useState<Position[]>([]);
  const [days, setDays] = useState<Day[]>([]);
  const [orders, setOrders] = useState<OrderEvent[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [flash, setFlash] = useState<string | null>(null);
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
    const [c, d, o] = await Promise.allSettled([fetchClosed(200), fetchDaily(DAYS_READ), fetchOrders(300)]);
    if (!alive.current) return;
    if (c.status === "fulfilled") setClosed(c.value.positions ?? []);
    if (d.status === "fulfilled") { setDays(d.value.days ?? []); setDaysSt("ready"); }
    else setDaysSt((x) => (x === "ready" ? x : "error"));
    if (o.status === "fulfilled") setOrders((o.value.orders ?? []).filter((e) => !CALL_EVENTS.includes(e.kind)).slice(0, LOG_ROWS));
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

  const s = summary;
  const desk = s?.desk;
  const t = s?.totals;
  const out = desk ? clock(desk.square_off) : "3:12 PM";
  const above = desk?.max_above_pct ?? 5;
  const ownStop = desk?.desk_stop_pct ?? 30;

  const toggle = (c: Channel) => {
    if (!c.on) {
      const note = stopNote(c);
      const ok = window.confirm(
        `Switch ${c.title} ON for REAL MONEY?\n\nFrom now on every option-buying call it posts becomes a real order on Angel One: ${lotsOf(c.lots)} (${fullPlan(c.lots)}), `
        + `a LIMIT order, never more than ${above}% above the channel's price. What is not sold by ${out} is sold then.\n\n${note ? `${note}\n\n` : ""}Calls posted before now are not traded.`);
      if (!ok) return;
    }
    act(`on:${c.channel}`, () => setChannel(c.channel, { on: !c.on }), `${c.title} switched ${c.on ? "OFF: no new trade. Open positions are still managed." : "ON."}`);
  };

  const saveLots = (c: Channel, n: number) => {
    if (n > c.lots && !window.confirm(`Raise ${c.title} to ${lotsOf(n)}?\n\nEach of its next calls buys ${lotsOf(n)} with real money: ${fullPlan(n)}.`)) return;
    act(`lots:${c.channel}`, () => setChannel(c.channel, { lots: n }), `${c.title}: ${lotsOf(n)} a call.`);
  };

  const toggleFollow = (c: Channel) =>
    act(`follow:${c.channel}`, () => setChannel(c.channel, { follow_exits: !c.follow_exits }),
      c.follow_exits ? `${c.title}: its "book profit" and "exit" messages are not followed.` : `${c.title}: sold at once when it posts "book profit" or "exit".`);

  const closeOne = (p: Position) => {
    if (!window.confirm(`Close ${p.tradingsymbol} now?\n\nA SELL limit order for ${p.qty_open || p.qty} goes to Angel One at once.`)) return;
    act(`close:${p.id}`, () => closePosition(p.id), `Close sent for ${p.tradingsymbol}.`);
  };

  const stopAll = () => {
    if (!window.confirm("Stop all?\n\nEvery channel is switched OFF and every open real position of this module is sent its sell order now.")) return;
    act("stop", () => closeAll(), "Every channel is OFF; sell orders sent for every open position.");
  };

  const byChannel = useMemo(() => (daysSt === "ready" ? daysByChannel(days) : null), [days, daysSt]);
  const byId = useMemo(() => new Map([...closed, ...(s?.open_positions ?? [])].map((p) => [p.id, p])), [closed, s]);
  const warnings = useMemo(() => (s ? deskWarnings(s) : []), [s]);
  const tradesOf = (c: Channel) => async () =>
    toDbd((await fetchClosed(1000)).positions.filter((p) => p.channel === c.channel), (s?.open_positions ?? []).filter((p) => p.channel === c.channel));
  const openDetails = (c: Channel) => {
    const load = tradesOf(c);
    setDbd({ id: c.title, name: `t.me/${c.channel}`, capital: c.real.capital, market: "Option buying · Angel One",
      real: {
        load,
        angel: {
          lead: "its capital invested: the premium its real trades paid (the table's Return % basis)",
          basis: `its ${inr(c.real.capital)} capital invested (the table's Return % basis)`,
          label: "Capital basis (capital invested)",
          source: "Calculated from this desk's own records of its real trades on Angel One - the rows its Closed real trades table lists.",
        },
      },
      own: { load, h12: true } });      // `real` decides everything here; `own` only asks for times in 12 hours
  };

  return (
    <div className="tl">
      <PageHeader
        onRefresh={handleRefresh}
        refreshing={isRefreshing}
        crumb="Telegram Live Trading Indian Option"
        title="Telegram Live Trading Indian Option"
        subtitle={"REAL MONEY on Angel One. Every option-buying call of a Telegram channel that is switched ON below becomes a real order. "
          + `The entry, the targets and the stop loss come from the channel's own post; a call without a stop loss gets one ${ownStop}% below the buying price. Every channel starts OFF.`}
        actions={
          <button type="button" className="tl-stop" disabled={!s || busy !== null} onClick={stopAll}
            title="Switch every channel OFF and close every open real position of this module">
            Stop all
          </button>
        }
      />

      <ul className="tl-how">
        <li><b>Buying</b>{`Only LIMIT orders, never more than ${above}% above the channel's price. If the price is higher, it waits.`}</li>
        <li><b>Targets</b>1 lot is sold at target 1. 2 lots: one at target 1, one at target 2. More are shared over the targets. Only one target: all lots there.</li>
        <li><b>Stop loss</b>{`The channel's own, for all lots. If it gives none: ${ownStop}% below the price the trade was bought at. Watched by this app every ${desk?.tick_s ?? 3} seconds.`}</li>
        <li><b>{out}</b>Everything still open is sold. Nothing stays overnight.</li>
      </ul>

      {error && <ErrorBanner message={error} onRetry={() => { setError(null); handleRefresh(); }} />}
      {flash && <div className="tl-flash" role="status">{flash}</div>}

      {missing && (
        <GlassPanel title="Waiting for the server">
          <p className="tl-p">
            This module&apos;s server part is not installed yet. It goes live with the next backend restart, after market hours; the four
            channels, their switches and lots appear here then. Nothing trades until you switch a channel on.
          </p>
          <ul className="tl-wait">
            {CHANNELS.map((c) => (
              <li key={c.channel}>
                <a className="tl-a" href={channelUrl(c.channel)} target="_blank" rel="noopener noreferrer">{c.title}<Out /></a>
                <span className="tl-dim">1 lot, OFF</span>
              </li>
            ))}
          </ul>
        </GlassPanel>
      )}

      {s && desk && t && (
        <>
          <div className="tl-real" role="note">
            <b>REAL MONEY</b>
            <span>
              Main Control: <b className={desk.main_control_on === false ? "l" : desk.main_control_on ? "g" : "w"}>
                {desk.main_control_on === false ? "OFF (no new buys)" : desk.main_control_on ? "ON" : "could not be read"}</b>
            </span>
            <span>Market: <b>{desk.in_session ? "open" : "closed"}</b> ({clock(desk.session[0])} to {clock(desk.session[1])})</span>
            <span>New buys {clock(desk.session[0])} to {clock(desk.entry_cutoff)}</span>
            <span>{desk.order_type} orders, {desk.product.toLowerCase()}</span>
            <span>
              Angel F&amp;O: NSE <b className={s.segments.nse_fo === false ? "l" : s.segments.nse_fo ? "g" : ""}>{s.segments.nse_fo == null ? "not checked" : s.segments.nse_fo ? "on" : "off"}</b>,
              {" "}BSE <b className={s.segments.bse_fo === false ? "l" : s.segments.bse_fo ? "g" : ""}>{s.segments.bse_fo == null ? "not checked" : s.segments.bse_fo ? "on" : "off"}</b>
            </span>
            <span title={words(s.contracts.note) || undefined}>
              Contract list: <b className={s.contracts.ok ? "g" : ""}>{s.contracts.ok ? "today's" : s.contracts.day ? `of ${dayName(s.contracts.day)}` : "not loaded yet"}</b>
            </span>
            {desk.last_tick ? <span>Last check {when(desk.last_tick, desk.now_ist, true)}</span> : null}
          </div>

          <div className="tl-tiles">
            <div className="tl-tile"><span>Today&apos;s net P&amp;L</span><b className={tone(t.today_net)}>{sinr(t.today_net)}</b></div>
            <div className="tl-tile"><span>Net P&amp;L, all real trades</span><b className={tone(t.net_pnl)}>{sinr(t.net_pnl)}</b>
              <small>{t.trades ? `${t.trades} trades · ${pct((t.wins / t.trades) * 100)} won` : "no trade yet"}</small></div>
            <div className="tl-tile"><span>Open positions</span><b>{t.open}</b>{t.open ? <small className={tone(t.unrealized)}>{sinr(t.unrealized)} now</small> : null}</div>
            <div className="tl-tile"><span>Channels ON</span><b>{t.on} of {s.channels.length}</b></div>
            <div className="tl-tile"><span>Angel available cash</span>
              <b>{s.account.ok ? inr(s.account.available) : "—"}</b>
              <small>{s.account.ok ? "shared by all your Angel desks" : `could not be read${s.account.error ? `: ${s.account.error}` : ""}`}</small></div>
          </div>

          {warnings.length > 0 && (
            <div className="tl-warn" role="alert">
              {warnings.map((w, i) => <p key={i}>{w}</p>)}
            </div>
          )}

          <GlassPanel title="Channels" note="real trades only, after Angel's charges">
            {/* four rows need no filter bar, and its words are for strategies */}
            <div className="tl-scroll" data-lbf-off="">
              <table className="tl-t tl-chans">
                <thead>
                  <tr>
                    <th>Channel</th>
                    <th>Trading</th>
                    <th>Lots</th>
                    <th className="tl-two" title={"ON: when the channel posts \"book profit\" or \"exit\" for a call, its position is sold at once. OFF: only the targets, the stop loss "
                      + `and ${out} sell it`}>Sell when the channel says so</th>
                    <th title={`Its public page is read every ${desk.read_on_s} seconds while it is ON, every ${desk.read_off_s} seconds while it is OFF`}>Last read</th>
                    <th className="r">Calls today</th>
                    <th className="r">Trading days</th>
                    <th className="r">Capital invested</th>
                    <th className="r">Net P&amp;L</th>
                    <th className="r">Return %</th>
                    <th className="r">Trades</th>
                    <th className="r">Win %</th>
                    <th className="r">Today</th>
                    <th className="r">Open</th>
                    <th title={"One box per IST day this channel's real trades closed: the number is the day of the month, boxes read oldest to "
                      + "latest (left to right, then the next row) under each month, the latest day is outlined; the latest 12 show, +N more "
                      + "days shows the rest; green in profit, red in loss, grey flat. Hover a box for its date, net P&L after Angel's charges "
                      + "and return on its capital invested"}>Daily performance</th>
                    <th title={MONTH_HEAD_TITLE}>Monthly performance</th>
                    <th title={EQ_HEAD_TITLE}>Equity curve</th>
                    <th className="r" title="Days in profit, of the days with a closed real trade">Win days</th>
                    <th className="r" title="Days in loss, of the days with a closed real trade">Loss days</th>
                    <th title="Days in profit as a share of the days with a closed real trade; the bar shows profit, flat and loss days">Win/Loss %</th>
                    <th title="The same channel's paper trades in the Telegram signals module">Paper record</th>
                  </tr>
                </thead>
                <tbody>
                  {s.channels.map((x) => {
                    const note = stopNote(x);
                    const ds = byChannel ? byChannel[x.channel] ?? [] : null;
                    const dc = ds ? dayCounts(ds) : null;
                    const cap = x.real.capital || undefined;
                    const st = ds ? "ready" : daysSt === "error" ? "error" : "loading";
                    return (
                      <tr key={x.channel} className={x.on ? "" : "off"}>
                        <td className="tl-name">
                          <a className="tl-a" href={channelUrl(x.channel)} target="_blank" rel="noopener noreferrer" title="Open the channel's public page">{x.title}<Out /></a>
                          {x.about ? <div className="tl-dim">{x.about}</div> : null}
                          {note ? <div className="tl-note">{note}</div> : null}
                          {x.real.trades || x.real.open ? (
                            <button type="button" className="tl-dbd" onClick={() => openDetails(x)}
                              title="Its day-by-day real-money P&L: the daily boxes, win and loss days, the calendar, the daily table, cumulative curve, overall figures, a projection and every real trade">
                              View all details
                            </button>
                          ) : null}
                        </td>
                        <td>
                          <Toggle on={x.on} disabled={busy !== null} label={`${x.title} trading`} onClick={() => toggle(x)}
                            title={x.on ? "ON: its next call places a REAL order. Click to switch it OFF." : "OFF: no new real trade. Click to switch it ON."} />
                          {x.on && x.on_since ? <div className="tl-sub">since {dayTime(x.on_since)}</div> : null}
                        </td>
                        <td data-sort={x.lots}><LotStepper value={x.lots} max={x.max_lots} disabled={busy !== null} onSave={(n) => saveLots(x, n)} /></td>
                        <td>
                          <Toggle on={x.follow_exits} disabled={busy !== null} label={`${x.title}: sell when the channel says so`} onClick={() => toggleFollow(x)}
                            title={x.follow_exits ? `ON: sold at once when the channel posts "book profit" or "exit". Click to switch it OFF.`
                              : `OFF: only the targets, the stop loss and ${out} sell it. Click to switch it ON.`} />
                        </td>
                        <td data-sort={x.read.at ?? ""}>
                          {x.read.ok === false ? <span className="l tl-now" title={x.read.error ?? undefined}>could not be read</span>
                            : <span className="tl-now">{x.read.at ? when(x.read.at, desk.now_ist, true) : "not yet"}</span>}
                          <div className="tl-sub">{x.read.ok === false ? (x.read.at ? `last read ${when(x.read.at, desk.now_ist, true)}` : "")
                            : x.read.last_post_at ? `last post ${when(x.read.last_post_at, desk.now_ist)}` : ""}</div>
                        </td>
                        <td className="r">{x.read.calls_today}</td>
                        <td className="r">{x.real.days}</td>
                        <td className="r">{x.real.capital ? inr(x.real.capital) : "—"}</td>
                        <td className={`r ${tone(x.real.net_pnl)}`}>{x.real.trades ? sinr(x.real.net_pnl) : "—"}</td>
                        <td className={`r ${tone(x.real.return_pct)}`}>{pct(x.real.return_pct, 2)}</td>
                        <td className="r">{x.real.trades}</td>
                        <td className="r">{pct(x.real.win_rate)}</td>
                        <td className={`r ${tone(x.real.today_net)}`}>{x.real.today_trades ? sinr(x.real.today_net) : "—"}</td>
                        <td className="r">{x.real.open || "—"}</td>
                        <td className="tl-dayc" data-lb-days={st}>
                          {ds && ds.length ? <DayStrip days={ds} max={12} capital={cap} money={sinr} />
                            : <span className="tl-dim">{ds ? "no closed real trade yet" : st === "error" ? "could not read" : "…"}</span>}
                        </td>
                        <MonthEquityTds id={x.channel} label={x.title} days={ds} state={st} capital={cap} money={sinr} />
                        <td className="r g">{dc && dc.n ? dc.up : "—"}</td>
                        <td className="r l">{dc && dc.n ? dc.down : "—"}</td>
                        <td className="tl-dayc">{ds && ds.length ? <WinLossBar days={ds} /> : "—"}</td>
                        <td className="tl-dim tl-paper" data-sort={x.paper?.avg_pct ?? ""}>
                          {x.paper ? (
                            <>
                              <b className={tone(x.paper.avg_pct)}>{x.paper.avg_pct != null ? `${sign(x.paper.avg_pct)}${num(Math.abs(x.paper.avg_pct), 2)}% a trade` : "—"}</b>
                              {` · ${x.paper.trades} trades · ${pct(x.paper.win_rate)} won · ${x.paper.days} days`}
                              {x.paper.net_pnl != null ? <div>{`Net P&L ${sinr(x.paper.net_pnl)}`}</div> : null}
                              {x.paper.source ? <div>{words(x.paper.source)}</div> : null}
                            </>
                          ) : "—"}
                        </td>
                      </tr>
                    );
                  })}
                </tbody>
              </table>
            </div>
            <p className="tl-foot">
              {`Trading: ON turns the channel's next calls into real orders (switching on asks once); calls it posted before that are never traded. Lots: 1 to ${desk.max_lots} a call. `
                + `"Above ₹470": bought when the price reaches ₹470. "At ₹215": bought at that price. In both cases never more than ${above}% above it and never more than half of the way to target 1; `
                + "until then the call waits. It is not bought when target 1 was reached first, or when the price is already below the stop loss. A call the desk cannot read without doubt is refused, and the "
                + `reason stands in "Calls of today". Stop loss: the channel's own; without one, ${ownStop}% below the buying price. A new stop loss posted by the channel replaces the old one. Orders are limits close to the market price: a buy not filled in 30 seconds is cancelled (at most 3 tries a call), a sale not filled in 8 seconds is sent again a little lower. `
                + "Capital invested = the premium paid; Return % = net P&L ÷ capital invested. Daily performance, Monthly performance and Equity curve: the channel's net P&L after Angel's charges on each "
                + "day it closed a real trade, so they add up to its Net P&L; open positions count in none. Paper record: the same channel in the Telegram signals module, at its own sizes."}
            </p>
          </GlassPanel>

          <GlassPanel title="Open positions" note={`${s.open_positions.length} open`}>
            {s.open_positions.length === 0 ? <p className="tl-p tl-dim">No real position is open.</p> : (
              <div className="tl-scroll">
                <table className="tl-t">
                  <thead>
                    <tr>
                      <th>Channel</th><th>Contract</th><th className="r">Quantity</th><th className="r">Bought at</th><th className="r">Now</th>
                      <th className="r" title="Before charges; the percentage is of the premium paid">P&amp;L now</th><th>Stop loss</th><th>Targets</th><th>State</th><th className="tl-end">Sell now</th>
                    </tr>
                  </thead>
                  <tbody>
                    {s.open_positions.map((p) => {
                      const st = stateText(p);
                      const pnl = p.unrealized_pnl == null && p.booked_pnl == null ? null : (p.unrealized_pnl ?? 0) + (p.booked_pnl ?? 0);
                      return (
                        <tr key={p.id}>
                          <td className="tl-who"><b>{p.channel_title}</b>
                            <div className="tl-sub">
                              <a className="tl-a" href={postUrl(p.channel, p.post_id)} target="_blank" rel="noopener noreferrer">{`posted ${hm(p.posted_at)}`}<Out /></a>
                            </div>
                          </td>
                          <td><span className="mono">{p.tradingsymbol}</span><div className="tl-sub">{`${contractWords(p)}, ${dayName(p.expiry)}`}</div></td>
                          <td className="r" data-sort={p.qty_open || p.qty}>{p.qty_open || p.qty}<div className="tl-sub">{lotsOf(Math.round((p.qty_open || p.qty) / (p.lot_size || 1)))}</div></td>
                          <td className="r" data-sort={p.entry_price ?? p.entry_limit ?? ""}>{p.entry_price != null ? px(p.entry_price) : <span className="w">not yet</span>}
                            <div className="tl-sub">{`call: ${entryWords(p.call.ek, p.call.entry)}`}</div></td>
                          <td className="r" data-sort={p.ltp ?? ""}>{px(p.ltp)}<div className="tl-sub">{p.ltp_at ? hm(p.ltp_at, true) : ""}</div></td>
                          <td className={`r ${tone(pnl)}`} data-sort={pnl ?? ""}>{moneyPct(pnl, p.premium)}
                            {p.booked_pnl ? <div className="tl-sub">{`of it sold: ${sinr(p.booked_pnl)}`}</div> : null}</td>
                          <td data-sort={p.stop ?? ""}>{p.stop != null ? px(p.stop) : p.status === "PENDING" ? <span className="tl-dim">{`${ownStop}% below the buying price`}</span> : <span className="w">none given</span>}
                            {p.stop_source === "channel" ? <div className="tl-sub">moved by the channel</div>
                              : p.stop_source === "desk" ? <div className="tl-sub tl-small">{`${ownStop}% below the buying price: the call gave none`}</div> : null}
                            {p.stop_note ? <div className="tl-sub tl-small">{words(p.stop_note)}</div> : null}</td>
                          <td><Parts p={p} /></td>
                          <td className={`tl-state ${st.cls}`}>{st.text}</td>
                          <td className="tl-end">
                            <button type="button" className="tl-close" disabled={busy !== null || p.close_requested}
                              onClick={() => closeOne(p)}>{p.close_requested ? "Closing" : "Close"}</button>
                            {pnl != null ? <div className={`tl-beside ${tone(pnl)}`}>{moneyPct(pnl, p.premium)}</div> : null}
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            {desk.held.length > 0 && <p className="tl-foot w">{words(desk.held.join(" · "))}</p>}
            {s.open_positions.length > 0 && (
              <p className="tl-foot">
                {"To sell early, press Close here and not in the Angel app: when both sell in the same few seconds, more can be sold than you hold."}
              </p>
            )}
          </GlassPanel>

          <GlassPanel title="Calls of today" note="what the channels posted and what the desk did">
            {s.calls.length === 0 ? <p className="tl-p tl-dim">No option call of these channels yet today.</p> : (
              <div className="tl-scroll">
                <table className="tl-t">
                  <thead><tr><th>Posted</th><th>Channel</th><th>Contract</th><th>Buy</th><th>Targets</th><th>Stop loss</th><th className="r">Price now</th><th>What the desk did</th><th>Post</th></tr></thead>
                  <tbody>
                    {s.calls.map((c) => {
                      const st = callState(c, c.position_id ? byId.get(c.position_id) : undefined);
                      const name = contractWords(c);
                      return (
                        <tr key={c.id}>
                          <td className="tl-now" data-sort={c.posted_at ?? ""}>{hm(c.posted_at)}</td>
                          <td className="tl-who"><b>{c.channel_title}</b></td>
                          <td>
                            {name ? <><b className="tl-now">{name}</b><div className="tl-sub">{c.expiry ? dayName(c.expiry) : ""}</div></>
                              : <span className="tl-dim tl-text">{c.text ? `“${c.text.replace(/\s+/g, " ").slice(0, 110)}${c.text.length > 110 ? "…" : ""}”` : "—"}</span>}
                          </td>
                          <td className="tl-now" data-sort={c.entry?.[0] ?? ""}>{entryWords(c.ek, c.entry)}</td>
                          <td className="tl-now">{targetWords(c.targets)}</td>
                          <td className="tl-now">{c.stop != null ? px(c.stop) : name ? <span className="tl-dim" title={`The call gives no stop loss: once bought, it is sold ${ownStop}% below the buying price`}>{`none: ${ownStop}% below buying`}</span> : "—"}</td>
                          <td className="r">{px(c.last_price)}</td>
                          <td className="tl-wrap"><b className={st.cls}>{st.text}</b>{st.why ? <div className="tl-dim">{st.why}</div> : null}
                            {c.notes?.length ? <div className="tl-sub tl-wrap">{words(c.notes.map((n) => n.replace(/\.$/, "")).join("; "))}</div> : null}</td>
                          <td><a className="tl-a" href={postUrl(c.channel, c.post_id)} target="_blank" rel="noopener noreferrer" title={c.text ?? undefined}>Open<Out /></a></td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
            {desk.last_notes.length > 0 && <p className="tl-foot">{words(desk.last_notes.join(" "))}</p>}
          </GlassPanel>

          <GlassPanel title="Closed real trades" note={`${closed.length} shown`}>
            {closed.length === 0 ? <p className="tl-p tl-dim">No real trade has closed yet.</p> : (
              <div className="tl-scroll">
                <table className="tl-t">
                  <thead>
                    <tr>
                      <th>Closed</th><th>Channel</th><th>Contract</th><th className="r">Quantity</th><th className="r">Bought at</th>
                      <th className="r">Sold at</th><th className="r" title="After Angel's charges; the percentage is of the premium paid">Net P&amp;L</th>
                      <th className="r">Charges</th><th className="r">Gross</th><th>Why it closed</th>
                    </tr>
                  </thead>
                  <tbody>
                    {closed.map((p) => (
                      <tr key={p.id}>
                        <td className="tl-now" data-sort={p.closed_at ?? ""}>{dayTime(p.closed_at)}</td>
                        <td className="tl-who"><b>{p.channel_title}</b>
                          <div className="tl-sub"><a className="tl-a" href={postUrl(p.channel, p.post_id)} target="_blank" rel="noopener noreferrer">{`posted ${hm(p.posted_at)}`}<Out /></a></div></td>
                        <td className="mono">{p.tradingsymbol}</td>
                        <td className="r" data-sort={p.qty}>{p.qty}<div className="tl-sub">{lotsOf(p.lots)}</div></td>
                        <td className="r">{px(p.entry_price)}</td>
                        <td className="r">{px(p.exit_price)}</td>
                        <td className={`r ${tone(p.realized_pnl)}`} data-sort={p.realized_pnl ?? ""}>{moneyPct(p.realized_pnl, p.premium)}</td>
                        <td className="r">{inr(p.fees, 2)}</td>
                        <td className={`r ${tone(p.gross_pnl)}`}>{sinr(p.gross_pnl)}</td>
                        <td className="tl-wrap">{p.exits?.length > 1
                          ? p.exits.map((e) => `${e.qty} at ${px(e.price)} (${whyClosed(e.reason).toLowerCase()})`).join(", ") : whyClosed(p.exit_reason)}
                          {p.reconcile_status === "needs_contract_note" ? <div className="w">{words(p.reconcile_note)}</div> : null}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassPanel>

          <GlassPanel title="Daily P&L" note="by the day a trade closed">
            {days.length === 0 ? <p className="tl-p tl-dim">No closed real trade yet.</p> : (
              <div className="tl-scroll">
                <table className="tl-t">
                  <thead><tr><th>Day</th><th className="r">Trades</th><th className="r">Won</th><th className="r">Net P&amp;L</th><th className="r">Charges</th><th>By channel</th></tr></thead>
                  <tbody>
                    {days.slice(0, DAILY_ROWS).map((d) => (
                      <tr key={d.date}>
                        <td className="tl-now" data-sort={d.date}>{dayName(d.date)}</td>
                        <td className="r">{d.trades}</td>
                        <td className="r">{d.wins}</td>
                        <td className={`r ${tone(d.net_pnl)}`}>{sinr(d.net_pnl)}</td>
                        <td className="r">{inr(d.fees, 2)}</td>
                        <td className="tl-dim">{Object.entries(d.by_channel).map(([c, v]) => `${s.channels.find((x) => x.channel === c)?.title ?? c} ${sinr(v)}`).join(" · ")}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </GlassPanel>

          <GlassPanel title="Order log" note="every order, cancel and switch, newest first">
            {orders.length === 0 ? <p className="tl-p tl-dim">Nothing yet.</p> : (
              <div className="tl-scroll">
                <table className="tl-t">
                  <thead><tr><th>Time</th><th>What</th><th>Contract</th><th className="r">Quantity</th><th className="r">Price</th><th>Result</th><th>Note</th></tr></thead>
                  <tbody>
                    {orders.map((o, i) => {
                      const res = eventResult(o);
                      const who = s.channels.find((x) => x.channel === o.channel)?.title ?? o.channel ?? "";
                      return (
                        <tr key={`${o.at}-${i}`}>
                          <td className="tl-now" data-sort={o.at}>{dayTime(o.at)}</td>
                          <td className="tl-what">{eventWhat(o, who)}</td>
                          <td className="mono">{o.tradingsymbol ?? (o.position_id ? byId.get(o.position_id)?.tradingsymbol : null) ?? ""}</td>
                          <td className="r">{o.qty ?? ""}</td>
                          <td className="r" data-sort={o.limit ?? o.stop ?? o.price ?? ""}>{eventPrice(o)}</td>
                          <td className={res.cls}>{res.text}</td>
                          <td className="tl-dim tl-wrap">{words(o.error ?? o.note) || (o.words ? `“${o.words}”` : "")}</td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </GlassPanel>
        </>
      )}

      {dbd && typeof document !== "undefined" && createPortal(<DayByDay target={dbd} onClose={closeDbd} />, document.body)}

      <style jsx>{`
        .tl { display: flex; flex-direction: column; gap: 16px; }
        .tl :global(.g) { color: var(--gain); }
        .tl :global(.l) { color: var(--loss); }
        .tl :global(.w) { color: var(--warn); }
        .tl-p { margin: 0; padding: 14px 20px; font-size: 13px; line-height: 1.5; }
        .tl-dim { color: var(--text-muted); font-size: 12px; }
        .tl-sub { color: var(--text-muted); font-size: 11.5px; font-weight: 400; margin-top: 2px; white-space: nowrap; }
        .tl-now { white-space: nowrap; }
        .tl :global(.tl-a) { color: var(--brand); font-weight: 700; text-decoration: none; }
        .tl :global(.tl-a svg) { margin-left: 3px; vertical-align: -1px; }
        .tl :global(.tl-a:hover) { text-decoration: underline; }
        .tl-sub :global(.tl-a) { font-weight: 600; }
        .tl-how { list-style: none; margin: -8px 0 0; padding: 0; display: grid; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); gap: 10px; }
        .tl-how li { padding: 11px 14px; border-radius: 10px; border: 1px solid var(--panel-border); background: var(--panel); font-size: 12.5px; line-height: 1.5; color: var(--text); }
        .tl-how b { display: block; margin-bottom: 2px; font-size: 11.5px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--accent); }
        .tl-wait { list-style: none; margin: 0; padding: 0 20px 18px; display: flex; flex-wrap: wrap; gap: 8px; }
        .tl-wait li { display: inline-flex; align-items: center; gap: 8px; padding: 6px 12px; border-radius: 999px; border: 1px solid var(--panel-border); background: var(--canvas-soft); font-size: 12.5px; }
        .tl-flash { padding: 8px 12px; border-radius: 8px; background: var(--gain-dim); color: var(--gain); font-size: 13px; font-weight: 700; }
        .tl-real { display: flex; flex-wrap: wrap; gap: 6px 18px; align-items: center; padding: 10px 14px; border-radius: 10px;
                   border: 1px solid var(--loss); background: var(--loss-dim); font-size: 12.5px; color: var(--text); }
        .tl-real > b:first-child { color: var(--loss); letter-spacing: 0.06em; }
        .tl-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(170px, 1fr)); gap: 10px; }
        .tl-tile { display: flex; flex-direction: column; gap: 3px; padding: 12px 14px; border-radius: 10px; background: var(--panel);
                   border: 1px solid var(--panel-border); }
        .tl-tile span { font-size: 11.5px; color: var(--text-muted); font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; }
        .tl-tile b { font-family: var(--font-data); font-size: 20px; }
        .tl-tile small { font-size: 11.5px; color: var(--text-muted); }
        .tl-warn { padding: 10px 14px; border-radius: 10px; border: 1px solid var(--warn-border); background: var(--warn-dim); font-size: 13px; line-height: 1.5; }
        .tl-warn p { margin: 2px 0; }
        .tl-scroll { overflow-x: auto; }
        .tl-t { width: 100%; border-collapse: collapse; font-size: 12.5px; }
        .tl-t th:first-child, .tl-t td:first-child { padding-left: 20px; }
        .tl-t th { text-align: left; font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted);
                   padding: 8px 10px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .tl-t td { padding: 9px 10px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .tl-t .r { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
        .tl-t .mono { font-family: var(--font-data); white-space: nowrap; }
        .tl-t th.tl-two { white-space: normal; min-width: 118px; line-height: 1.35; }
        .tl-t td.tl-wrap { min-width: 220px; max-width: 420px; line-height: 1.45; }
        .tl-t td.tl-state { min-width: 130px; max-width: 250px; line-height: 1.45; }
        .tl-t td.tl-what { min-width: 170px; line-height: 1.45; }
        /* the Close button is always in sight, however narrow the window */
        .tl-t .tl-end { position: sticky; right: 0; z-index: 1; background: var(--panel); box-shadow: -10px 0 10px -10px var(--panel-border-hover); }
        .tl-t .tl-sub.tl-wrap { white-space: normal; }
        .tl-t .tl-sub.tl-small { white-space: normal; min-width: 130px; max-width: 200px; line-height: 1.4; }
        .tl-t td.tl-who { min-width: 130px; }
        .tl-text { display: block; min-width: 220px; max-width: 320px; line-height: 1.4; overflow-wrap: anywhere; }
        .tl-t td.tl-dayc { min-width: 150px; white-space: normal; }
        .tl-t td.tl-paper { min-width: 210px; line-height: 1.45; }
        .tl-t :global(td.mec-mon), .tl-t :global(td.mec-eq) { padding: 9px 10px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .tl-chans tr.off :global(td.mec-mon), .tl-chans tr.off :global(td.mec-eq) { opacity: 0.6; }
        .tl-dayc :global(.ps-pos) { color: var(--gain); }
        .tl-dayc :global(.ps-neg) { color: var(--loss); }
        .tl-chans tr.off td:nth-child(n + 7):not(.tl-paper) { opacity: 0.6; }
        .tl-name { min-width: 250px; max-width: 340px; line-height: 1.45; }
        .tl-name :global(.tl-a) { font-size: 13.5px; }
        .tl-note { margin-top: 3px; font-size: 12px; font-weight: 600; color: var(--warn); }
        .tl-dbd { display: block; margin-top: 6px; padding: 3px 10px; border: 1px solid var(--panel-border); border-radius: 8px;
          background: var(--canvas-soft); color: var(--text-muted); font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap; }
        .tl-dbd:hover { border-color: var(--panel-border-hover); color: var(--text); }
        .tl-foot { margin: 0; padding: 12px 20px 16px; font-size: 11.5px; line-height: 1.5; color: var(--text-muted); }
        .tl-stop { height: 32px; padding: 0 14px; border-radius: 8px; border: 1px solid var(--loss); background: var(--loss-dim);
                   color: var(--loss); font-weight: 800; cursor: pointer; }
        .tl-stop:disabled { opacity: 0.5; cursor: not-allowed; }
        .tl-close { height: 26px; padding: 0 10px; border-radius: 6px; border: 1px solid var(--loss); background: var(--panel);
                    color: var(--loss); font-weight: 800; font-size: 12px; cursor: pointer; }
        .tl-close:disabled { opacity: 0.5; cursor: not-allowed; }
        .tl-beside { display: none; margin-top: 3px; font-size: 11px; font-weight: 700; white-space: nowrap; }
        .tl :global(.tl-parts) { display: flex; flex-direction: column; align-items: flex-start; gap: 4px; }
        .tl :global(.tl-part) { padding: 1px 8px; border-radius: 999px; border: 1px solid var(--panel-border); background: var(--canvas-soft); font-size: 11.5px; white-space: nowrap; }
        .tl :global(.tl-part.sold) { border-color: var(--gain); background: var(--gain-dim); color: var(--gain); }
        .tl :global(.tl-mini) { display: inline-flex; align-items: center; gap: 6px; padding: 2px 8px 2px 2px; border-radius: 999px; cursor: pointer;
                     border: 1px solid var(--panel-border); background: var(--canvas-soft); color: var(--text-muted);
                     font-size: 11.5px; font-weight: 800; transition: background 0.15s; }
        .tl :global(.tl-mini-k) { width: 16px; height: 16px; border-radius: 50%; background: var(--text-faint); transition: background 0.15s; }
        .tl :global(.tl-mini.on) { background: var(--gain-dim); border-color: var(--gain); color: var(--gain); }
        .tl :global(.tl-mini.on .tl-mini-k) { background: var(--gain-solid); }
        .tl :global(.tl-mini:disabled) { cursor: not-allowed; opacity: 0.6; }
        .tl :global(.tl-lot-cell) { display: inline-flex; flex-direction: column; align-items: flex-start; gap: 3px; }
        .tl :global(.tl-lot) { display: inline-flex; align-items: center; gap: 3px; }
        .tl :global(.tl-lot-m) { font-size: 11px; line-height: 1.35; color: var(--text-muted); white-space: nowrap; }
        .tl :global(.tl-lot.dirty + .tl-lot-m) { color: var(--warn); font-weight: 700; }
        .tl :global(.tl-lot-b) { width: 22px; height: 22px; border-radius: 6px; border: 1px solid var(--panel-border); background: var(--panel);
                     color: var(--text); cursor: pointer; font-size: 14px; font-weight: 800; line-height: 1; padding: 0; }
        .tl :global(.tl-lot-b:disabled) { cursor: not-allowed; opacity: 0.4; }
        .tl :global(.tl-dec::before) { content: "−"; }
        .tl :global(.tl-inc::before) { content: "+"; }
        .tl :global(.tl-undo::before) { content: "✕"; font-size: 11px; }
        .tl :global(.tl-lot-v) { width: 44px; height: 22px; padding: 0 4px; border-radius: 6px; border: 1px solid var(--panel-border);
                     background: var(--panel); color: var(--text); font-family: var(--font-data); font-size: 12.5px;
                     font-weight: 700; text-align: center; -moz-appearance: textfield; }
        .tl :global(.tl-lot-v::-webkit-outer-spin-button), .tl :global(.tl-lot-v::-webkit-inner-spin-button) { -webkit-appearance: none; margin: 0; }
        .tl :global(.tl-lot.dirty .tl-lot-v) { border-color: var(--warn-border); background: var(--warn-dim); }
        .tl :global(.tl-lot-save) { height: 22px; padding: 0 9px; border-radius: 6px; border: 0; background: var(--text); color: var(--panel);
                     font-size: 11.5px; font-weight: 800; cursor: pointer; }
        .tl :global(.tl-lot-save:disabled) { opacity: 0.5; cursor: not-allowed; }
        @media (max-width: 640px) {
          .tl-how { grid-template-columns: 1fr; }
          .tl-tiles { grid-template-columns: repeat(2, minmax(0, 1fr)); }
          .tl-tile b { font-size: 17px; overflow-wrap: anywhere; }
          .tl-name { min-width: 170px; max-width: 180px; }
          .tl-beside { display: block; }   /* its own column is out of sight on a phone */
        }
      `}</style>
    </div>
  );
}
