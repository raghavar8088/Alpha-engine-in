"use client";

// Delta Exchange Live Trading > Delta Options Trading (13 Dec 2026, the owner's ask): REAL money on Delta Exchange
// India's bitcoin and gold OPTIONS, in the futures desks' layout - two desks, crypto and gold, on the Delta account the
// Main Desk trades (TradingAI7). Each copies its Premium Strategies Delta-options paper books (bitcoin: DXB-04, DXB-16,
// DXB-17, DXB-07, DXB-06, DXB-73; gold: DXG-01, DXG-04; more added from the Premium Strategies rows) leg by leg into real
// option orders: 1 lot = the paper's own contracts a leg (one contract is 0.001 BTC or XAUT), each strategy's lots set
// here, leverage 10x on every contract. Each desk starts OFF; its switch (and each strategy's) is the owner's.
// Backend: app/services/delta_options_live.py, /api/premium-paper/live/options.
import { Fragment, useCallback, useEffect, useMemo, useState } from "react";
import { createPortal } from "react-dom";
import Link from "next/link";
import PageHeader from "../../components/PageHeader";
import { apiFetch } from "../../lib/api";
import { DayBlock, DayStrip, type StripDay } from "../premium-strategies/dailyStrip";
import { dollars } from "../premium-strategies/format";
import DayByDay, { type DbdTarget } from "../premium-strategies/DayByDay";
import type { DbdTrade } from "../premium-strategies/dailyPnl";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "../premium-strategies/EquitySpark";
import { PremiumAllButton, PremiumButton, PremiumFeed, PremiumUnder, usePremiumView } from "../delta-live/PremiumUnder";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import { REAL_DELTA } from "../../components/leaderboard/lbRegistry";

type DeskId = "crypto" | "gold";
const DESK_KEY: Record<DeskId, string> = { crypto: "opt_crypto", gold: "opt_gold" };
const DESK_INFO: Record<DeskId, { label: string; product: string; intro: string }> = {
  crypto: {
    label: "Crypto Desk", product: "BTC options",
    intro: "Bitcoin options on Delta Exchange India, copied from the Premium Strategies Crypto board's bitcoin option books: DXB-04, DXB-16, DXB-17, DXB-07, DXB-06 and DXB-73 (picked 13 Dec 2026), and any you add from that board's rows. Every one of them is a YouTube strategy paper trading on Delta's real option quotes since 10-12 Dec; none was backtested.",
  },
  gold: {
    label: "Gold Desk", product: "XAUT options",
    intro: "Gold (XAUT) options on Delta Exchange India, copied from the Premium Strategies Gold board's gold option books: DXG-01 and DXG-04 (picked 13 Dec 2026), and any you add from that board's rows. Both are YouTube strategies paper trading on Delta's real option quotes since 10-11 Dec; neither was backtested.",
  },
};

type Leg = { i: number; sym: string; side: number; ratio: number; want: number; held: number; avg_buy: number | null;
  avg_sell: number | null; orders: number; mark: number | null; settled: boolean | null; settle_px: number | null;
  settle_src: string | null; fees: number; note: string | null; settle_t: number | null; pnl_usd: number | null };
type Copy = { id: string; paper_id: string; key: string; acct: string; name: string; lots: number; status: string;
  created_at: number; opened_at: number | null; closed_at: number | null; close_reason: string | null; pnl_usd: number | null;
  unrealised_usd: number | null; fees_usd: number | null; capital_usd: number | null; filled: boolean;
  paper: { entry_t: number | null; setup: string | null; credit: number | null; sym: string | null; open: boolean;
    reason: string | null } | null;
  entry_late_s: number | null; last_error: string | null; legs: Leg[] };
type Results = { trades: number; wins: number; open: number; win_pct: number | null; net_usd: number; fees_usd: number;
  pf: number | null; open_usd: number; returns_usd: number; capital_usd: number; return_pct: number | null; days: number;
  green_days: number; by_day: StripDay[]; first_at: number | null };
type PaperLeg = { sym: string; side: number; ratio: number; entry: number | null; exit?: number | null };
type PaperRec = { trades: number; wins: number; net_usd: number; days: StripDay[];
  open: { id: string; entry_t: number; sym: string | null; credit: number | null; net_usd_unit: number | null; legs: PaperLeg[] }[];
  last_t: number | null };
type Pick = { key: string; acct: string; mkt: string; name: string; picked_at: string; added_at: string | null;
  cfg: { lots: number; on: boolean }; paper: PaperRec; lot_capital_usd: number | null; results: Results; open_copies: number };
type Wallet = { asset?: string | null; balance?: number; available?: number; blocked?: number; error?: string } | null;
type Status = { ok: boolean; why?: string; desk: string; title: string; und: string; mkt: string; mode: string;
  since: number | null; main_control_on: boolean; keys: boolean; last_cycle_at: number | null; paper_age_s: number | null;
  last_error: string | null; last_error_at: number | null; errors_in_row: number;
  limits: { leverage: number; lots_default: number; lots_max: number; tick_s: number; slip_frac: number; no_open_s: number;
    paper_stale_s: number; paper_dead_s: number; cv: number };
  confirm: string; pin_required: boolean; spot: number | null; wallet: Wallet;
  account: { symbol: string; size: number; entry: number; mark: number; unrealised: number; margin: number }[] | null;
  mismatch: { symbol: string; account: number; copies: number }[]; picks: Pick[]; open: Copy[]; recent: Copy[];
  waiting: Record<string, string>; results: Results; now: number };

const POLL_MS = 15_000;
const BASE = "/api/premium-paper/live/options";

const usd = (v: number | null | undefined, signed = false) => {
  if (v === null || v === undefined || Number.isNaN(v)) return "—";
  const sign = signed ? (v > 0 ? "+" : v < 0 ? "−" : "") : v < 0 ? "−" : "";
  const a = Math.abs(v);
  return `${sign}$${a > 0 && a < 0.01 ? a.toFixed(4) : a.toFixed(2)}`;
};
const tone = (v: number | null | undefined) => (!v ? "" : v > 0 ? "gain" : "loss");
const spct = (v: number | null | undefined, d = 2) =>
  v === null || v === undefined || Number.isNaN(v) ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}${Math.abs(v).toFixed(d)}%`;
const px = (v: number | null | undefined) =>
  v === null || v === undefined ? "—" : v.toLocaleString("en-US", { maximumFractionDigits: v > 1000 ? 1 : 2 });
const ist = (t: number | null | undefined) =>
  !t ? "—" : new Date(t * 1000).toLocaleString("en-IN", { timeZone: "Asia/Kolkata", day: "2-digit", month: "short",
    hour: "2-digit", minute: "2-digit", hour12: false });
const ago = (t: number | null | undefined, now: number) => {
  if (!t) return "never";
  const s = Math.max(0, Math.round(now - t));
  return s < 90 ? `${s}s ago` : s < 5400 ? `${Math.round(s / 60)} min ago` : `${Math.round(s / 3600)} h ago`;
};
const signedN = (n: number) => (n > 0 ? `+${n}` : `${n}`);
/** "C-BTC-95000-151226" -> "BTC 95000 call · 15 Dec" */
const legName = (sym: string) => {
  const [t, u, k, d] = sym.split("-");
  if (!d || d.length !== 6) return sym;
  const m = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][Number(d.slice(2, 4)) - 1] ?? "";
  return `${u} ${k} ${t === "C" ? "call" : "put"} · ${d.slice(0, 2)} ${m}`;
};
const lotsText = (n: number) => `${n} lot${n === 1 ? "" : "s"}`;
/** The IST day of an epoch second, "2026-12-14": the day a real trade closed (the server's own day key). */
const istDay = (t: number) => new Date((t + 19800) * 1000).toISOString().slice(0, 10);
/** A copied position as View all details reads it: a closed one on the IST day it closed with its net P&L after Delta's
 *  fees, an open one with its P&L now (in no day). */
const toDbd = (c: Copy): DbdTrade => ({
  id: c.id, date: c.status === "closed" && c.closed_at ? istDay(c.closed_at) : "", open: c.status !== "closed",
  pnl: c.status === "closed" ? c.pnl_usd ?? 0 : c.unrealised_usd ?? 0,
  sym: c.paper?.sym || c.legs.map((x) => `${x.side > 0 ? "bought" : "sold"} ${legName(x.sym)}`).join(" + "),
  side: c.legs.some((x) => x.side < 0) ? -1 : 1, qty: c.lots, entry_t: c.opened_at, exit_t: c.closed_at, reason: c.close_reason,
});

async function post(desk: DeskId, what: string, body: Record<string, unknown>) {
  return apiFetch(`${BASE}/desk/${DESK_KEY[desk]}/${what}`, { method: "POST", body: JSON.stringify(body) });
}

/** A strategy's lots: − and + (or type a number), then Save; Undo puts it back (the futures desks' stepper). */
function LotCtl({ value, max, disabled, onSave }: { value: number; max: number; disabled: boolean; onSave: (n: number) => void }) {
  const [draft, setDraft] = useState(value);
  useEffect(() => setDraft(value), [value]);
  const clamp = (n: number) => Math.min(max, Math.max(1, Math.round(n)));
  const dirty = draft !== value;
  return (
    <span className={`dox-lot${dirty ? " dirty" : ""}`}>
      <span className="dox-sr" aria-hidden="true">{draft}</span>
      <button type="button" className="dox-lot-b" aria-label="One lot fewer" disabled={disabled || draft <= 1}
        onClick={() => setDraft(clamp(draft - 1))}>−</button>
      <input type="number" className="dox-lot-v" aria-label="Lots" min={1} max={max} step={1} value={draft} disabled={disabled}
        onChange={(e) => { const n = Number(e.target.value); if (Number.isFinite(n) && e.target.value !== "") setDraft(clamp(n)); }}
        onKeyDown={(e) => { if (e.key === "Enter" && dirty && !disabled) onSave(draft); if (e.key === "Escape") setDraft(value); }} />
      <button type="button" className="dox-lot-b" aria-label="One lot more" disabled={disabled || draft >= max}
        onClick={() => setDraft(clamp(draft + 1))}>+</button>
      {dirty && (
        <>
          <button type="button" className="dox-lot-save" disabled={disabled} onClick={() => onSave(draft)}>Save</button>
          <button type="button" className="dox-lot-b" aria-label="Undo" disabled={disabled} onClick={() => setDraft(value)}>↺</button>
        </>
      )}
    </span>
  );
}

function LegsTable({ legs }: { legs: Leg[] }) {
  return (
    <table className="dox-table dox-legs">
      <thead>
        <tr>
          <th className="l" data-sort-mark="">Leg</th><th data-sort-mark="">Side</th><th data-sort-mark="">Wanted</th>
          <th data-sort-mark="">Held</th><th data-sort-mark="">Sold at</th><th data-sort-mark="">Bought at</th>
          <th data-sort-mark="">Mark</th><th data-sort-mark="">P&amp;L</th>
        </tr>
      </thead>
      <tbody>
        {legs.map((x) => (
          <tr key={x.i}>
            <td className="l">
              <b>{legName(x.sym)}</b>
              <span className="dox-sub">{x.sym}{x.ratio !== 1 ? ` · ratio ${x.ratio}` : ""}</span>
              {x.settled ? <span className="dox-sub">settled at {px(x.settle_px)} ({x.settle_src ?? "settlement"})</span> : null}
              {x.note ? <span className="dox-sub dox-warn-t">{x.note}</span> : null}
            </td>
            <td><span className={`dox-side ${x.side > 0 ? "long" : "short"}`}>{x.side > 0 ? "bought" : "sold"}</span></td>
            <td className="dox-num">{signedN(x.want)}</td>
            <td className="dox-num">{signedN(x.held)}</td>
            <td className="dox-num">{px(x.avg_sell)}</td>
            <td className="dox-num">{px(x.avg_buy)}</td>
            <td className="dox-num">{px(x.settled ? x.settle_px : x.mark)}</td>
            <td className={`dox-num ${tone(x.pnl_usd)}`}>{usd(x.pnl_usd, true)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  );
}

export default function DeltaOptionsTradingPage() {
  const [desk, setDesk] = useState<DeskId>("crypto");
  const [st, setSt] = useState<Partial<Record<DeskId, Status>>>({});
  const [err, setErr] = useState<Partial<Record<DeskId, string>>>({});
  const [missing, setMissing] = useState(false);
  const [busy, setBusy] = useState<string | null>(null);
  const [msg, setMsg] = useState<{ ok: boolean; text: string } | null>(null);
  const [now, setNow] = useState(() => Date.now() / 1000);
  // a strategy's View all details (its every real trade on this desk, read when opened)
  const [dbd, setDbd] = useState<DbdTarget | null>(null);
  const closeDbd = useCallback(() => setDbd(null), []);
  // each strategy's paper row of the Premium Strategies page under its real-money row (1 Jan 2027, the owner's ask)
  const prem = usePremiumView();

  useEffect(() => {
    const sp = new URLSearchParams(window.location.search);
    const d = sp.get("desk");
    if (d === "gold" || d === "crypto") setDesk(d);
  }, []);
  const choose = (d: DeskId) => {
    setDesk(d);
    setMsg(null);
    const u = new URL(window.location.href);
    u.searchParams.set("desk", d);
    window.history.replaceState(null, "", u.toString());
  };

  const load = useCallback(async (fresh = false) => {
    await Promise.all((["crypto", "gold"] as DeskId[]).map(async (d) => {
      try {
        const r = (await apiFetch(`${BASE}/desk/${DESK_KEY[d]}${fresh ? "?fresh=true" : ""}`)) as Status;
        if (r?.ok) {
          setSt((m) => ({ ...m, [d]: r }));
          setErr((m) => ({ ...m, [d]: undefined }));
        } else setErr((m) => ({ ...m, [d]: r?.why ?? "the server could not read this desk" }));
      } catch (e) {
        const text = e instanceof Error ? e.message : "the request failed";
        if (/not found|404/i.test(text)) setMissing(true);
        setErr((m) => ({ ...m, [d]: text }));
      }
    }));
    setNow(Date.now() / 1000);
  }, []);
  useEffect(() => {
    void load();
    const t = setInterval(() => void load(), POLL_MS);
    const c = setInterval(() => setNow(Date.now() / 1000), 1000);
    return () => { clearInterval(t); clearInterval(c); };
  }, [load]);

  const s = st[desk] ?? null;
  const info = DESK_INFO[desk];

  const run = async (label: string, fn: () => Promise<{ ok?: boolean; why?: string; status?: Status }>, done: string) => {
    setBusy(label);
    setMsg(null);
    try {
      const r = await fn();
      if (r?.status?.ok) setSt((m) => ({ ...m, [desk]: r.status! }));
      setMsg(r?.ok ? { ok: true, text: done } : { ok: false, text: r?.why ?? "the server refused it" });
      if (!r?.status) await load(true);
    } catch (e) {
      setMsg({ ok: false, text: e instanceof Error ? e.message : "the request failed" });
    } finally {
      setBusy(null);
    }
  };
  const askPin = (): string | null | undefined => {
    if (!s?.pin_required) return undefined;
    const p = window.prompt("This server asks for the live-trading PIN:");
    return p === null ? null : p;
  };

  const toggleDesk = () => {
    if (!s) return;
    if (s.mode === "live") {
      if (!window.confirm(`Switch the Delta Options ${info.label} OFF?\n\nNo new position opens; every position already open `
        + "keeps being managed to its close (each leg follows its paper trade).")) return;
      void run("mode", () => post(desk, "mode", { mode: "off" }), `The ${info.label} is OFF.`);
      return;
    }
    const on = s.picks.filter((p) => p.cfg.on);
    if (!window.confirm(`REAL MONEY: switch the Delta Options ${info.label} ON?\n\n`
      + `Every open and new option position of its ${on.length} strategies ON (${on.map((p) => `${p.acct} ${lotsText(p.cfg.lots)}`).join(", ")}) `
      + `is copied leg by leg as real Delta option orders on the Main Desk's account, at ${s.limits.leverage}x leverage, from the next `
      + "pass (about 20 seconds). A paper position open now is copied at once, at today's prices. Sold options can lose much more "
      + "than their premium.")) return;
    const pin = askPin();
    if (pin === null) return;
    void run("mode", () => post(desk, "mode", { mode: "live", confirm: s.confirm, ...(pin ? { pin } : {}) }),
      `The ${info.label} is LIVE: real money from its next pass.`);
  };

  const setPick = (p: Pick, change: { on?: boolean; lots?: number }) => {
    if (!s) return;
    const raises = (change.lots !== undefined && change.lots > p.cfg.lots) || (change.on === true && !p.cfg.on);
    let pin: string | null | undefined;
    if (raises) {
      const what = change.on ? `switch ${p.acct} ON at ${lotsText(p.cfg.lots)}` : `raise ${p.acct} to ${lotsText(change.lots!)}`;
      if (!window.confirm(`REAL MONEY: ${what} on the Delta Options ${info.label}?\n\nFrom the desk's next pass its option `
        + `positions are copied at this size${s.mode === "live" ? "" : " (once the desk is switched on)"}; a position already `
        + "open keeps the lots it opened with.")) return;
      pin = askPin();
      if (pin === null) return;
    }
    void run(`pick:${p.key}`, () => post(desk, "pick", { key: p.key, ...change, ...(raises ? { confirm: s.confirm } : {}),
      ...(pin ? { pin } : {}) }),
      change.lots !== undefined ? `${p.acct}: ${lotsText(change.lots)}.` : `${p.acct}: ${change.on ? "ON" : "OFF"}.`);
  };

  const closeCopy = (c: Copy) => {
    if (!s) return;
    if (!window.confirm(`REAL MONEY: close ${c.acct}'s position now?\n\nEvery leg it holds goes back to zero with an immediate `
      + "order at the best price on Delta (what does not fill is tried again every pass). Its paper trade carries on; this "
      + "position is never copied again. The desk's and the strategy's switches stay as they are.")) return;
    void run(`close:${c.id}`, () => post(desk, "close", { id: c.id, confirm: s.confirm }), `${c.acct}: closing.`);
  };

  const openDetails = (p: Pick) => {
    const d = desk;
    setDbd({ id: p.acct, name: p.name, capital: p.results.capital_usd, market: `${DESK_INFO[d].product} · Delta`,
      real: { load: async () => {
        const r = await apiFetch(`${BASE}/desk/${DESK_KEY[d]}/trades?key=${encodeURIComponent(p.key)}`);
        return ((r?.trades ?? []) as Copy[]).map(toDbd);
      } } });
  };

  const waiting = useMemo(() => Object.entries(s?.waiting ?? {}), [s]);
  const totals = useMemo(() => {
    const out: Record<DeskId, { net: number; open: number; trades: number; openN: number } | null> = { crypto: null, gold: null };
    for (const d of ["crypto", "gold"] as DeskId[]) {
      const x = st[d];
      if (x) out[d] = { net: x.results.net_usd, open: x.results.open_usd, trades: x.results.trades, openN: x.open.length };
    }
    return out;
  }, [st]);

  return (
    <div className="dox">
      <PageHeader
        crumb="Delta Exchange Live Trading › Delta Options Trading"
        title="Delta Options Trading"
        subtitle="Real money on Delta Exchange India's bitcoin and gold options: the Premium Strategies option books you picked, copied leg by leg on the Main Desk's Delta account."
        actions={
          <Link href="/delta-live" prefetch={false} className="dox-back">Futures desks: Delta Exchange Live Trading ›</Link>
        }
      />

      {missing && !st.crypto && !st.gold ? (
        <div className="dox-note" role="status">
          This server does not run the options desks yet: they start with the next backend deploy. Nothing trades until then,
          and each desk starts OFF.
        </div>
      ) : null}

      <div className="dox-desks" role="tablist" aria-label="Desks">
        {(["crypto", "gold"] as DeskId[]).map((d) => {
          const x = st[d];
          const on = desk === d;
          const t = totals[d];
          return (
            <button key={d} type="button" role="tab" aria-selected={on} className={`dox-desk${on ? " on" : ""}`} onClick={() => choose(d)}>
              <span className="dox-desk-top">
                <span className="dox-desk-name">{DESK_INFO[d].label} <span className="dox-prod">{DESK_INFO[d].product}</span></span>
                {x ? <span className={`dox-pill ${x.mode === "live" ? "live" : "off"}`}>{x.mode === "live" ? "LIVE" : "OFF"}</span>
                  : <span className="dox-pill off">{err[d] ? "unreadable" : "…"}</span>}
              </span>
              {x && t ? (
                <>
                  <span className="dox-picks">
                    {`${x.picks.length} strategies · ${x.picks.filter((p) => p.cfg.on).length} ON`}
                    {x.picks.some((p) => p.paper.open.length) ? (
                      <span className="dox-on">{` · ${x.picks.filter((p) => p.paper.open.length).length} in a paper position`}</span>
                    ) : null}
                  </span>
                  <span className="dox-desk-nums">
                    <span>Net <b className={tone(t.net)}>{usd(t.net, true)}</b></span>
                    <span>Open now <b className={t.openN ? tone(t.open) : ""}>{t.openN ? usd(t.open, true) : "0"}</b></span>
                    <span>{t.trades} closed</span>
                    <span>{t.openN} open</span>
                  </span>
                </>
              ) : <span className="dox-dim">{err[d] ?? "Reading…"}</span>}
            </button>
          );
        })}
      </div>

      {s ? (
        <section className="dox-panel" aria-label={`Delta Options ${info.label}`}>
          <div className="dox-warn">
            <b>Real money.</b>{" "}{info.intro}{" "}Every position is copied leg by leg with immediate-or-cancel orders a little past the
            best price, 20 to 60 seconds after the paper desk takes it; there is no stop resting on Delta: each leg follows its
            paper trade&apos;s exits. A sold option can lose many times its premium. Margin comes from the same wallet as the
            Main Desk&apos;s futures.
          </div>

          <div className={`dox-card dox-status ${s.mode === "live" ? "live" : ""}`}>
            <div className="dox-switch-row">
              <button type="button" role="switch" aria-checked={s.mode === "live"} aria-label={`Live trading on the ${info.label}`}
                className={`dox-switch${s.mode === "live" ? " on" : ""}`} disabled={busy !== null || (!s.keys && s.mode !== "live")}
                onClick={toggleDesk}>
                <span className="dox-knob" />
              </button>
              <div className="dox-switch-text">
                <b>Live trading {s.mode === "live" ? "ON" : "OFF"}</b>
                <span>
                  {s.mode === "live"
                    ? "Real option orders go to Delta for every position of the strategies ON."
                    : "No new position. Anything still open is managed to its close."}
                  {s.since ? ` Since ${ist(s.since)}.` : ""}
                </span>
              </div>
            </div>
            <div className="dox-facts">
              <span>Account <b>the Main Desk&apos;s (TradingAI7)</b></span>
              <span>Leverage <b>{s.limits.leverage}x</b></span>
              <span>1 lot <b>the paper&apos;s contracts a leg ({s.limits.cv} {s.und} each)</b></span>
              <span>Main Control <b className={s.main_control_on ? "gain" : "loss"}>{s.main_control_on ? "ON" : "OFF"}</b></span>
              <span>Keys <b className={s.keys ? "" : "loss"}>{s.keys ? "set" : "not set"}</b></span>
              <span>Last pass <b>{ago(s.last_cycle_at, now)}</b></span>
              <span>Paper desk <b className={(s.paper_age_s ?? 0) >= s.limits.paper_stale_s ? "loss" : ""}>
                {s.paper_age_s === null ? "not seen" : `seen ${ago(now - s.paper_age_s, now)}`}</b></span>
              {s.spot ? <span>{s.und} <b>{px(s.spot)}</b></span> : null}
            </div>
            {!s.main_control_on ? (
              <div className="dox-alert">Main Control has Delta Exchange Live Trading OFF: no new position opens on either options desk;
                open ones are still managed to their close.</div>
            ) : null}
            {s.paper_age_s !== null && s.paper_age_s >= s.limits.paper_stale_s ? (
              <div className="dox-alert">The paper desk&apos;s option books have been silent {Math.round(s.paper_age_s / 60)} minutes: no new
                position{s.paper_age_s >= s.limits.paper_dead_s ? "; open ones are being closed (nothing manages their exits)" : ""}.</div>
            ) : null}
            {s.errors_in_row > 0 && s.last_error ? (
              <div className="dox-alert">Last error ({ago(s.last_error_at, now)}): {s.last_error}. The desk stays as you set it.</div>
            ) : null}
            {msg ? <p className={`dox-msg ${msg.ok ? "" : "loss"}`} role="status">{msg.text}</p> : null}
          </div>

          {s.mismatch.length ? (
            <div className="dox-alert" role="alert">
              <b>The account does not match this desk&apos;s positions</b> - nothing is sent on these contracts until they match (a hand
              trade, or an order whose answer was lost):
              <ul>
                {s.mismatch.map((m) => (
                  <li key={m.symbol}>{legName(m.symbol)} ({m.symbol}): Delta holds {signedN(m.account)}, the copies {signedN(m.copies)}</li>
                ))}
              </ul>
            </div>
          ) : null}
          {waiting.length ? (
            <div className="dox-note">
              <b>Waiting</b>
              <ul>
                {waiting.map(([k, v]) => <li key={k}>{k.includes("|") ? `${k.split("|")[1]}: ` : ""}{v}</li>)}
              </ul>
            </div>
          ) : null}

          <div className="dox-tiles">
            <div className="dox-tile">
              <span className="dox-k">Wallet (shared)</span>
              <span className="dox-v">{s.wallet && !s.wallet.error ? usd(s.wallet.balance ?? null) : "—"}</span>
              <span className="dox-s">{s.wallet?.error ? s.wallet.error : s.wallet ? `available ${usd(s.wallet.available ?? null)} · margin ${usd(s.wallet.blocked ?? null)}` : "keys not set"}</span>
            </div>
            <div className="dox-tile">
              <span className="dox-k">Net P&amp;L (closed)</span>
              <span className={`dox-v ${tone(s.results.net_usd)}`}>{usd(s.results.net_usd, true)}</span>
              <span className="dox-s">after Delta&apos;s fees ({usd(s.results.fees_usd)})</span>
            </div>
            <div className="dox-tile">
              <span className="dox-k">Open now</span>
              <span className={`dox-v ${tone(s.results.open_usd)}`}>{s.open.length ? usd(s.results.open_usd, true) : "0"}</span>
              <span className="dox-s">{s.open.length} open position{s.open.length === 1 ? "" : "s"}</span>
            </div>
            <div className="dox-tile">
              <span className="dox-k">Trades · win rate</span>
              <span className="dox-v">{s.results.trades}</span>
              <span className="dox-s">{s.results.win_pct === null ? "no closed trade yet" : `${s.results.win_pct.toFixed(1)}% won · PF ${s.results.pf === null ? "—" : s.results.pf.toFixed(2)}`}</span>
            </div>
            <div className="dox-tile">
              <span className="dox-k">Return on capital</span>
              <span className={`dox-v ${tone(s.results.return_pct)}`}>{spct(s.results.return_pct)}</span>
              <span className="dox-s">on the most margin one position held ({usd(s.results.capital_usd)})</span>
            </div>
          </div>
          {s.results.by_day.length ? (
            <div className="dox-card dox-pad"><DayBlock days={s.results.by_day} capital={s.results.capital_usd || undefined} money={dollars} /></div>
          ) : null}

          <h3 className="dox-h">Strategies</h3>
          {s.picks.length ? <PremiumAllButton view={prem} /> : null}
          <PremiumFeed view={prem} rows={s.picks.map((p) => ({ acct: p.acct, mkt: p.mkt, id: p.key }))} />
          <div className="dox-card dox-scroll">
            <table className="dox-table dox-strats">
              <thead>
                <tr>
                  <th className="l">Strategy</th>
                  <th className="l">Trading</th>
                  <th className="l">Lots</th>
                  <th>Capital (1 lot)</th>
                  <th>Returns</th>
                  <th>Return %</th>
                  <th>Net P&amp;L</th>
                  <th>Trades</th>
                  <th>Win %</th>
                  <th className="l">Daily performance</th>
                  <th className="l" title={MONTH_HEAD_TITLE}>Monthly performance</th>
                  <th className="l" title={EQ_HEAD_TITLE}>Equity curve</th>
                  <th>Paper: trades</th>
                  <th>Paper: net a lot</th>
                  <th className="l">Paper position now</th>
                </tr>
              </thead>
              <tbody>
                {s.picks.map((p) => {
                  const r = p.results;
                  const pb = busy === `pick:${p.key}`;
                  return (
                    <Fragment key={p.key}>
                    <tr data-fold={p.key} className={p.cfg.on ? "" : "dox-row-dim"}>
                      <td className="l dox-strat">
                        <RowPickMark pick={{ board: `delta-options|${desk}`, id: p.key, code: p.acct, name: p.name, market: DESK_INFO[desk].product, capital: r.capital_usd || null, usd: true, words: REAL_DELTA,
                          days: r.by_day, stamp: `${r.trades}|${r.open}`,
                          load: async () => (((await apiFetch(`${BASE}/desk/${DESK_KEY[desk]}/trades?key=${encodeURIComponent(p.key)}`))?.trades ?? []) as Copy[]).map(toDbd) }} />
                        <b>{p.acct}</b>
                        {p.added_at ? <span className="dox-chip">added from Premium Strategies</span> : null}
                        <div className="dox-sub">{p.name}</div>
                        {r.trades || r.open ? (
                          <button type="button" className="dox-dbd" onClick={() => openDetails(p)}
                            title="Its day-by-day real-money P&L: the daily boxes, win and loss days, the calendar, the daily table, cumulative curve, overall figures and every real trade">
                            View all details
                          </button>
                        ) : null}
                        <PremiumButton view={prem} id={p.key} />
                      </td>
                      <td className="l">
                        <button type="button" className={`dox-mini${p.cfg.on ? " on" : ""}`} disabled={busy !== null}
                          aria-pressed={p.cfg.on} onClick={() => setPick(p, { on: !p.cfg.on })}
                          title={p.cfg.on ? "Switch OFF: no new position (an open one is managed to its close)" : "Switch ON (real money)"}>
                          <span className="dox-mini-k" />{pb ? "…" : p.cfg.on ? "ON" : "OFF"}
                        </button>
                      </td>
                      <td className="l">
                        <LotCtl value={p.cfg.lots} max={s.limits.lots_max} disabled={busy !== null}
                          onSave={(n) => setPick(p, { lots: n })} />
                      </td>
                      <td className="dox-num" title="One lot's margin, estimated from the paper's latest position at 10x">{usd(p.lot_capital_usd)}</td>
                      <td className={`dox-num ${tone(r.returns_usd)}`}>{r.trades || r.open ? usd(r.returns_usd, true) : "—"}</td>
                      <td className={`dox-num ${tone(r.return_pct)}`}>{spct(r.return_pct)}</td>
                      <td className={`dox-num ${tone(r.net_usd)}`}>{r.trades ? usd(r.net_usd, true) : "—"}</td>
                      <td className="dox-num">{r.trades}{r.open ? <span className="dox-sub">{` +${r.open} open`}</span> : null}</td>
                      <td className="dox-num">{r.win_pct === null ? "—" : `${r.win_pct.toFixed(1)}%`}</td>
                      <td className="l dox-dayc" data-lb-days="ready">
                        {r.by_day.length ? <DayStrip days={r.by_day} max={12} capital={r.capital_usd || undefined} money={dollars} />
                          : <span className="dox-dim">no closed real trade yet</span>}
                      </td>
                      <MonthEquityTds id={p.key} label={`${p.acct} ${p.name}`} days={r.by_day}
                        capital={r.capital_usd || undefined} money={dollars} />
                      <td className="dox-num">{p.paper.trades}{p.paper.trades ? <span className="dox-sub">{` ${p.paper.wins} won`}</span> : null}</td>
                      <td className={`dox-num ${tone(p.paper.net_usd)}`}>{p.paper.trades ? usd(p.paper.net_usd, true) : "—"}</td>
                      <td className="l">
                        {p.paper.open.length ? p.paper.open.map((o) => (
                          <div key={o.id} className="dox-sub">
                            {o.legs.filter((x) => x.exit === null || x.exit === undefined).map((x) => `${x.side > 0 ? "bought" : "sold"} ${x.ratio}× ${legName(x.sym)}`).join(" + ") || "no leg open"}
                            {` · since ${ist(o.entry_t)}`}
                          </div>
                        )) : <span className="dox-dim">none</span>}
                      </td>
                    </tr>
                    {prem.on(p.key) ? <PremiumUnder under={p.key} acct={p.acct} mkt={p.mkt} /> : null}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
            <p className="dox-foot">
              Lots: 1 lot copies the paper&apos;s own contracts a leg; raising the lots or switching a strategy ON asks for REAL MONEY,
              lowering or OFF never does. A position keeps the lots it opened with. Add more option books from the Premium
              Strategies {desk === "gold" ? "Gold" : "Crypto"} board (+ Add to Delta Live under a {desk === "gold" ? "gold" : "bitcoin"} option row).
            </p>
          </div>

          <h3 className="dox-h">Open positions</h3>
          {s.open.length ? (
            <div className="dox-pos-grid">
              {s.open.map((c) => (
                <div key={c.id} className="dox-card dox-pos">
                  <div className="dox-pos-top">
                    <span><b>{c.acct}</b> <span className="dox-chip">{lotsText(c.lots)}</span></span>
                    <span className={`dox-pos-pnl ${tone(c.unrealised_usd)}`}>{usd(c.unrealised_usd, true)}</span>
                  </div>
                  <div className="dox-sub">
                    {c.paper?.sym ?? ""}{c.opened_at ? ` · opened ${ist(c.opened_at)}` : " · not filled yet"}
                    {c.paper?.entry_t ? ` · paper ${ist(c.paper.entry_t)}` : ""}
                    {` · margin about ${usd(c.capital_usd)}`}
                  </div>
                  <div className="dox-scroll"><LegsTable legs={c.legs} /></div>
                  {c.last_error ? <div className="dox-sub dox-warn-t">{c.last_error}</div> : null}
                  <button type="button" className="dox-btn danger" disabled={busy !== null} onClick={() => closeCopy(c)}>
                    {busy === `close:${c.id}` ? "Closing…" : "Close now"}
                  </button>
                </div>
              ))}
            </div>
          ) : <p className="dox-dim dox-empty">No open option position on this desk.</p>}

          <h3 className="dox-h">Closed trades</h3>
          {s.recent.length ? (
            <div className="dox-card dox-scroll">
              <table className="dox-table">
                <thead>
                  <tr>
                    <th className="l">Closed</th><th className="l">Strategy</th><th>Net P&amp;L</th><th>Lots</th><th>Fees</th>
                    <th className="l">Legs</th><th className="l">Why</th>
                  </tr>
                </thead>
                <tbody>
                  {s.recent.map((c) => (
                    <tr key={c.id}>
                      <td className="l">{ist(c.closed_at)}</td>
                      <td className="l"><b>{c.acct}</b><div className="dox-sub">opened {ist(c.opened_at)}</div></td>
                      <td className={`dox-num ${tone(c.pnl_usd)}`}>{usd(c.pnl_usd, true)}</td>
                      <td className="dox-num">{c.lots}</td>
                      <td className="dox-num">{usd(c.fees_usd)}</td>
                      <td className="l">
                        {c.legs.map((x) => (
                          <div key={x.i} className="dox-sub">
                            {`${x.side > 0 ? "bought" : "sold"} ${legName(x.sym)}: `}
                            {x.side > 0 ? `${px(x.avg_buy)} → ${x.settled ? `settled ${px(x.settle_px)}` : px(x.avg_sell)}`
                              : `${px(x.avg_sell)} → ${x.settled ? `settled ${px(x.settle_px)}` : px(x.avg_buy)}`}
                          </div>
                        ))}
                      </td>
                      <td className="l dox-why">{c.close_reason ?? "—"}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          ) : <p className="dox-dim dox-empty">No closed real trade on this desk yet.</p>}

          {s.account && s.account.length ? (
            <>
              <h3 className="dox-h">{s.und} options the account holds</h3>
              <div className="dox-card dox-scroll">
                <table className="dox-table">
                  <thead><tr><th className="l">Contract</th><th>Size</th><th>Entry</th><th>Mark</th><th>Unrealised</th><th>Margin</th></tr></thead>
                  <tbody>
                    {s.account.map((a) => (
                      <tr key={a.symbol}>
                        <td className="l"><b>{legName(a.symbol)}</b><div className="dox-sub">{a.symbol}</div></td>
                        <td className="dox-num">{signedN(a.size)}</td>
                        <td className="dox-num">{px(a.entry)}</td>
                        <td className="dox-num">{px(a.mark)}</td>
                        <td className={`dox-num ${tone(a.unrealised)}`}>{usd(a.unrealised, true)}</td>
                        <td className="dox-num">{usd(a.margin)}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
                <p className="dox-foot">Every {s.und}{" "}option position on the Main Desk&apos;s account, whoever opened it (read from Delta).</p>
              </div>
            </>
          ) : null}

          <details className="dox-card dox-how">
            <summary>How this desk works</summary>
            <ul>
              <li>Every pass (about 20 seconds) each copied position&apos;s legs are brought to what its paper position holds now:
                a paper leg open = its side × ratio × lots contracts; a paper leg closed (stop, target, time exit, adjustment) or
                the paper trade closed = 0. The difference goes to Delta as one immediate-or-cancel limit order a little past the
                best price; what does not fill is tried again next pass. Legs that buy go first.</li>
              <li>Leverage {s.limits.leverage}x is set on each option contract and read back before its first opening order (Delta&apos;s
                default on options is 100x); a contract whose leverage cannot be confirmed takes no new contracts.</li>
              <li>No leg is opened within {Math.round(s.limits.no_open_s / 60)}{" "}minutes of its contract&apos;s settlement (bitcoin 17:30 IST,
                gold 21:30 IST); a leg held then is settled by Delta and booked here at its settlement value.</li>
              <li>Before any order on a contract, the account&apos;s position on it must equal the copies&apos;; when it does not, nothing more
                is sent on it and this page says so. The desk stays ON: it is never switched off by the code.</li>
              <li>The paper desk silent {Math.round(s.limits.paper_stale_s / 60)} minutes: no new copy; silent {Math.round(s.limits.paper_dead_s / 60)}{" "}minutes:
                every copy is closed. Main Control OFF, the desk OFF or a strategy OFF: no new copy and no order that adds contracts
                (not even a paper re-entry leg); open ones still follow their paper&apos;s exits to the close.</li>
              <li>Results are real money only (Delta&apos;s own fills and fees); a copy that never filled is not counted.</li>
            </ul>
          </details>
        </section>
      ) : (
        <p className="dox-dim dox-empty">{err[desk] ? `This desk could not be read: ${err[desk]}` : "Reading the desk…"}</p>
      )}

      {dbd && typeof document !== "undefined" && createPortal(<DayByDay target={dbd} onClose={closeDbd} />, document.body)}

      <style jsx global>{`
        .dox { display: flex; flex-direction: column; gap: 14px; }
        .dox .dox-dbd { display: block; margin-top: 6px; padding: 3px 10px; border: 1px solid var(--panel-border); border-radius: 8px;
          background: var(--canvas-soft); color: var(--text-muted); font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap; }
        .dox .dox-dbd:hover { border-color: var(--panel-border-hover); color: var(--text); }
        .dox .dox-dayc .ps-pos { color: var(--gain); }
        .dox .dox-dayc .ps-neg { color: var(--loss); }
        .dox .gain { color: var(--gain); }
        .dox .loss { color: var(--loss); }
        .dox-back { font-size: 12.5px; font-weight: 700; color: var(--brand); text-decoration: none; padding: 6px 10px;
          border: 1px solid var(--panel-border); border-radius: 8px; background: var(--panel); white-space: nowrap; }
        .dox .dox-desks { display: grid; grid-template-columns: repeat(auto-fit, minmax(280px, 1fr)); gap: 12px; }
        .dox .dox-desk { display: flex; flex-direction: column; gap: 8px; text-align: left; padding: 14px 16px; border-radius: 14px;
          background: var(--panel); border: 1px solid var(--panel-border); cursor: pointer; font: inherit; color: var(--text); }
        .dox .dox-desk.on { border-color: var(--brand); box-shadow: 0 0 0 1px var(--brand) inset; background: var(--panel-tint, var(--panel)); }
        .dox .dox-desk:focus-visible { outline: 2px solid var(--brand); outline-offset: 2px; }
        .dox .dox-desk-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; }
        .dox .dox-desk-name { font-size: 15px; font-weight: 800; }
        .dox .dox-prod { font-size: 11px; font-weight: 700; padding: 1px 7px; border-radius: 999px; margin-left: 4px;
          background: var(--canvas-soft); border: 1px solid var(--panel-border); color: var(--text-muted); }
        .dox .dox-pill { font-size: 11.5px; font-weight: 800; padding: 3px 10px; border-radius: 999px; letter-spacing: 0.03em; }
        .dox .dox-pill.live { background: var(--loss); color: var(--on-accent); }
        .dox .dox-pill.off { background: var(--canvas-soft); color: var(--text-muted); border: 1px solid var(--panel-border); }
        .dox .dox-picks { font-size: 12.5px; color: var(--text-muted); }
        .dox .dox-on { color: var(--brand); }
        .dox .dox-desk-nums { display: flex; flex-wrap: wrap; gap: 4px 14px; font-size: 12.5px; color: var(--text-muted); }
        .dox .dox-desk-nums b { font-family: var(--font-data); color: var(--text); }
        .dox .dox-desk-nums b.gain { color: var(--gain); }
        .dox .dox-desk-nums b.loss { color: var(--loss); }
        .dox .dox-panel { display: flex; flex-direction: column; gap: 14px; }
        .dox .dox-card { background: var(--panel); border: 1px solid var(--panel-border); border-radius: 14px; }
        .dox .dox-pad { padding: 12px 14px; }
        .dox .dox-warn { font-size: 12.5px; line-height: 1.55; padding: 10px 14px; border-radius: 12px; color: var(--text-secondary);
          background: var(--loss-dim); border: 1px solid var(--loss); }
        .dox .dox-warn b { color: var(--loss); }
        .dox .dox-status { padding: 16px 18px; display: flex; flex-direction: column; gap: 12px; border-left: 4px solid var(--panel-border); }
        .dox .dox-status.live { border-left-color: var(--loss); }
        .dox .dox-switch-row { display: flex; align-items: center; gap: 14px; }
        .dox .dox-switch { position: relative; flex: 0 0 auto; width: 62px; height: 34px; border-radius: 999px; padding: 0; border: 0;
          background: var(--text-faint); cursor: pointer; transition: background 0.15s; }
        .dox .dox-switch.on { background: var(--gain-solid); }
        .dox .dox-switch:disabled { opacity: 0.5; cursor: not-allowed; }
        .dox .dox-switch:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
        .dox .dox-knob { position: absolute; top: 4px; left: 4px; width: 26px; height: 26px; border-radius: 50%; background: var(--on-accent);
          box-shadow: var(--shadow-sm); transition: left 0.15s; }
        .dox .dox-switch.on .dox-knob { left: 32px; }
        .dox .dox-switch-text { display: flex; flex-direction: column; gap: 2px; font-size: 13px; line-height: 1.45; color: var(--text-muted); }
        .dox .dox-switch-text b { font-size: 15px; color: var(--text); }
        .dox .dox-facts { display: flex; flex-wrap: wrap; gap: 4px 16px; font-size: 12px; color: var(--text-muted); }
        .dox .dox-facts b { color: var(--text); }
        .dox .dox-facts b.gain { color: var(--gain); }
        .dox .dox-facts b.loss { color: var(--loss); }
        .dox .dox-alert { font-size: 12.5px; font-weight: 700; color: var(--loss); padding: 8px 12px; border-radius: 10px; background: var(--loss-dim); }
        .dox .dox-alert ul, .dox .dox-note ul { margin: 6px 0 0; padding-left: 18px; font-weight: 500; }
        .dox .dox-note { font-size: 12px; color: var(--text-muted); padding: 8px 12px; border-radius: 10px; background: var(--warn-dim);
          border: 1px solid var(--warn-border); overflow-wrap: anywhere; }
        .dox .dox-note b { color: var(--text); }
        .dox .dox-msg { margin: 0; font-size: 12.5px; font-weight: 700; color: var(--brand); }
        .dox .dox-msg.loss { color: var(--loss); }
        .dox .dox-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(165px, 1fr)); gap: 12px; }
        .dox .dox-tile { display: flex; flex-direction: column; gap: 5px; background: var(--panel); border: 1px solid var(--panel-border);
          border-radius: 14px; padding: 14px 16px; min-width: 0; }
        .dox .dox-k { font-size: 10.5px; font-weight: 800; letter-spacing: 0.06em; text-transform: uppercase; color: var(--text-faint); }
        .dox .dox-v { font-family: var(--font-data); font-size: 22px; font-weight: 700; color: var(--text); font-variant-numeric: tabular-nums; }
        .dox .dox-v.gain { color: var(--gain); }
        .dox .dox-v.loss { color: var(--loss); }
        .dox .dox-s { font-size: 12px; color: var(--text-muted); }
        .dox .dox-h { margin: 6px 0 0; font-size: 14px; font-weight: 800; color: var(--text); }
        .dox .dox-scroll { overflow-x: auto; }
        .dox .dox-table { width: 100%; border-collapse: collapse; font-size: 12.5px; font-variant-numeric: tabular-nums; }
        .dox .dox-table th { font-size: 10.5px; font-weight: 800; letter-spacing: 0.04em; text-transform: uppercase; color: var(--text-faint);
          text-align: right; padding: 10px 9px; border-bottom: 1px solid var(--panel-border); white-space: normal; line-height: 1.3;
          vertical-align: bottom; background: var(--panel); }
        .dox .dox-table td { text-align: right; padding: 9px 9px; border-bottom: 1px solid var(--border-soft, var(--panel-border));
          vertical-align: top; white-space: nowrap; }
        .dox .dox-table tbody tr:last-child td { border-bottom: 0; }
        .dox .dox-table tbody tr:hover td { background: var(--panel-tint, var(--canvas-soft)); }
        .dox .dox-table .l { text-align: left; }
        .dox .dox-table td.l { white-space: normal; }
        .dox .dox-strats td.dox-strat { min-width: 200px; max-width: 300px; }
        .dox .dox-strats td.dox-dayc { min-width: 150px; }
        .dox .dox-num { font-family: var(--font-data); font-weight: 700; }
        .dox .dox-table td.dox-num.gain { color: var(--gain); }
        .dox .dox-table td.dox-num.loss { color: var(--loss); }
        .dox .dox-row-dim td { color: var(--text-muted); }
        .dox .dox-sub { display: block; font-size: 11.5px; font-weight: 400; color: var(--text-muted); line-height: 1.45; margin-top: 2px;
          white-space: normal; font-family: var(--font-ui); }
        .dox .dox-warn-t { color: var(--warn); }
        .dox .dox-why { max-width: 360px; }
        .dox .dox-chip { display: inline-block; font-size: 10.5px; font-weight: 700; padding: 1px 7px; border-radius: 999px; margin-left: 4px;
          background: var(--warn-dim); border: 1px solid var(--warn-border); color: var(--text-secondary); }
        .dox .dox-side { display: inline-block; font-size: 11px; font-weight: 800; padding: 2px 8px; border-radius: 6px; }
        .dox .dox-side.long { background: var(--gain-dim); color: var(--gain); }
        .dox .dox-side.short { background: var(--loss-dim); color: var(--loss); }
        .dox .dox-dim { margin: 0; font-size: 12px; color: var(--text-muted); }
        .dox .dox-empty { padding: 14px 16px; border-radius: 14px; border: 1px dashed var(--panel-border); }
        .dox .dox-foot { margin: 0; padding: 8px 12px; font-size: 11.5px; color: var(--text-muted); border-top: 1px solid var(--panel-border); }
        .dox .dox-mini { display: inline-flex; align-items: center; gap: 6px; padding: 2px 8px 2px 2px; border-radius: 999px; cursor: pointer;
          border: 1px solid var(--panel-border); background: var(--canvas-soft); color: var(--text-muted); font-size: 11.5px; font-weight: 800; }
        .dox .dox-mini-k { width: 16px; height: 16px; border-radius: 50%; background: var(--text-faint); }
        .dox .dox-mini.on { background: var(--gain-dim); border-color: var(--gain); color: var(--gain); }
        .dox .dox-mini.on .dox-mini-k { background: var(--gain-solid); }
        .dox .dox-mini:disabled { cursor: not-allowed; opacity: 0.6; }
        .dox .dox-lot { display: inline-flex; align-items: center; gap: 3px; }
        .dox .dox-lot-b { width: 24px; height: 24px; border-radius: 6px; border: 1px solid var(--panel-border); background: var(--panel);
          color: var(--text); font-weight: 800; cursor: pointer; padding: 0; }
        .dox .dox-lot-b:disabled { opacity: 0.45; cursor: default; }
        .dox .dox-lot-v { width: 52px; padding: 3px 6px; border-radius: 6px; border: 1px solid var(--panel-border); background: var(--panel);
          color: var(--text); font-family: var(--font-data); font-weight: 700; text-align: center; }
        .dox .dox-lot.dirty .dox-lot-v { border-color: var(--warn); }
        .dox .dox-lot-save { padding: 3px 9px; border-radius: 6px; border: 1px solid var(--accent-border); background: var(--accent);
          color: var(--on-accent); font-size: 11.5px; font-weight: 800; cursor: pointer; }
        .dox .dox-mini:focus-visible, .dox .dox-lot-b:focus-visible, .dox .dox-lot-v:focus-visible, .dox .dox-lot-save:focus-visible,
        .dox .dox-btn:focus-visible { outline: 2px solid var(--accent); outline-offset: 2px; }
        .dox .dox-sr { position: absolute; width: 1px; height: 1px; overflow: hidden; clip: rect(0 0 0 0); white-space: nowrap; }
        .dox .dox-pos-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(420px, 1fr)); gap: 12px; }
        .dox .dox-pos { padding: 14px 16px; display: flex; flex-direction: column; gap: 8px; border-top: 3px solid var(--loss); }
        .dox .dox-pos-top { display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 13px; }
        .dox .dox-pos-pnl { font-family: var(--font-data); font-size: 20px; font-weight: 700; }
        .dox .dox-legs th, .dox .dox-legs td { padding: 6px 7px; }
        .dox .dox-btn { align-self: flex-start; padding: 7px 14px; border-radius: 9px; font-size: 12.5px; font-weight: 700; cursor: pointer;
          background: var(--panel); border: 1px solid var(--panel-border); color: var(--text); }
        .dox .dox-btn.danger { background: var(--loss); color: var(--on-accent); border-color: var(--loss); }
        .dox .dox-btn:disabled { opacity: 0.5; cursor: default; }
        .dox .dox-how { padding: 12px 16px; }
        .dox .dox-how summary { cursor: pointer; font-size: 13px; font-weight: 800; color: var(--text); }
        .dox .dox-how ul { margin: 10px 0 0; padding-left: 18px; font-size: 12.5px; line-height: 1.6; color: var(--text-secondary); }
        @media (max-width: 640px) {
          .dox .dox-pos-grid { grid-template-columns: 1fr; }
          .dox .dox-v { font-size: 19px; }
        }
      `}</style>
    </div>
  );
}
