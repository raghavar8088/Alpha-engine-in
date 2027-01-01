"use client";

// Indian Market Option Live Trading > Paper Trades (16 Dec 2026, the owner's ask: "create sub module paper trades ... 1 lot
// paper money for each account, let say 50k for each account ... all the strategies ... should not impact the main live
// trading"), option BUYING only (the same evening). PAPER MONEY: every strategy of that desk on its own Rs 50,000 paper
// account, 1 lot a trade, always on, by
// the live desk's own rules on Angel's live quotes. Its own page address, so the live module's switch never shows here.
// Backend: app/services/option_paper_engine.py, /api/option-paper (read only).

import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { createPortal } from "react-dom";
import PageHeader from "../../components/PageHeader";
import GlassPanel from "../../components/GlassPanel";
import ErrorBanner from "../../components/ErrorBanner";
import { refreshing } from "../../lib/api";
import DayByDay, { type DbdTarget } from "../premium-strategies/DayByDay";
import type { DbdTrade } from "../premium-strategies/dailyPnl";
import { DayStrip, WinLossBar, dayCounts } from "../premium-strategies/dailyStrip";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "../premium-strategies/EquitySpark";
import {
  fetchPaperClosed,
  fetchPaperSummary,
  type PaperAccount,
  type PaperPosition,
  type PaperSummary,
} from "../../lib/optionPaper";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import LongBody from "../../components/leaderboard/LongBody";

const POLL_MS = 15_000;
const SLOW_POLL_MS = 60_000;

const num = (v: number, dp = 0) => v.toLocaleString("en-IN", { minimumFractionDigits: dp, maximumFractionDigits: dp });
const inr = (v: number | null | undefined, dp = 0) => (v == null || !Number.isFinite(v) ? "—" : `₹${num(v, dp)}`);
const sinr = (v: number | null | undefined) =>
  v == null || !Number.isFinite(v) ? "—" : `${v > 0 ? "+" : v < 0 ? "−" : ""}₹${num(Math.abs(v), 2)}`;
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
const dayName = (d: string) =>
  new Date(`${d}T12:00:00+05:30`).toLocaleDateString("en-IN", { timeZone: IST, day: "numeric", month: "short", year: "numeric" });
const secs = (iso: string | null | undefined): number | null => {
  const t = iso ? Date.parse(iso) : NaN;
  return Number.isNaN(t) ? null : t / 1000;
};

const MKT: Record<string, string> = {
  NIFTY: "NIFTY", BANKNIFTY: "BANKNIFTY", NIFTY_OPT: "NIFTY options",
  NIFTY_SCALP: "NIFTY 50 Option Scalping",
};

function whyClosed(r: string | null): string {
  if (!r) return "—";
  if (r.startsWith("paper_")) return r === "paper_gone" ? "Its signal disappeared" : `Its signal closed (${r.slice(6).replace(/_/g, " ")})`;
  return ({
    stop: "Live price at the stop",
    target: "Live price at the target",
    square_off: "The 15:12 square-off",
    missed_square_off: "Left open overnight: closed at the last price",
  } as Record<string, string>)[r] ?? r.replace(/_/g, " ");
}

/** One account's trades as View all details reads them, newest first: a closed one on its IST day, an open one now. */
function toDbd(closed: PaperPosition[], open: PaperPosition[]): DbdTrade[] {
  const live = open.map((p): DbdTrade => ({ id: p.id, date: "", open: true, pnl: p.unrealized_pnl ?? 0, sym: p.tradingsymbol,
    side: 1, qty: p.qty, entry: p.entry_price, last: p.ltp, entry_t: secs(p.opened_at) }));
  const shut = closed.map((p): DbdTrade => ({ id: p.id, date: p.closed_on ?? "", pnl: p.realized_pnl ?? 0, sym: p.tradingsymbol,
    side: 1, qty: p.qty, entry: p.entry_price, exit: p.exit_price, entry_t: secs(p.opened_at), exit_t: secs(p.closed_at),
    reason: whyClosed(p.exit_reason) }));
  return [...live, ...shut.sort((a, b) => (b.exit_t ?? 0) - (a.exit_t ?? 0))];
}

export default function OptionPaperTradesPage() {
  const [s, setS] = useState<PaperSummary | null>(null);
  const [closed, setClosed] = useState<PaperPosition[]>([]);
  const [error, setError] = useState<string | null>(null);
  const [missing, setMissing] = useState(false);
  const [isRefreshing, setIsRefreshing] = useState(false);
  const [dbd, setDbd] = useState<DbdTarget | null>(null);
  const closeDbd = useCallback(() => setDbd(null), []);
  const alive = useRef(true);

  const loadSummary = useCallback(async () => {
    try {
      const r = await fetchPaperSummary();
      if (!alive.current) return;
      setS(r);
      setError(null);
      setMissing(false);
    } catch (e) {
      if (!alive.current) return;
      const msg = e instanceof Error ? e.message : String(e);
      if (msg === "Not Found") setMissing(true);
      else setError(msg);
    }
  }, []);

  const loadClosed = useCallback(async () => {
    try {
      const r = await fetchPaperClosed(300);
      if (alive.current) setClosed(r.positions ?? []);
    } catch {
      /* the summary reports a server problem; the list keeps what it last read */
    }
  }, []);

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

  const openDetails = useCallback((x: PaperAccount) => {
    const open = (s?.open_positions ?? []).filter((p) => p.book === x.book);
    setDbd({ id: x.acct, name: x.name, capital: x.start_cash, market: `${x.market_label} · paper, 1 lot a trade`,
      own: {
        load: async () => toDbd((await fetchPaperClosed(2000, x.book)).positions, open),
        basis: `its ${inr(x.start_cash)} paper account`,
        source: "Calculated from this desk's own paper trades of this account, after Angel's option charges.",
      } });
  }, [s]);

  const t = s?.totals;
  const d = s?.desk;
  const decisions = useMemo(() => [...(s?.decisions ?? [])].reverse(), [s]);

  return (
    <div className="op">
      <PageHeader
        onRefresh={handleRefresh}
        refreshing={isRefreshing}
        crumb="Indian Market Option Live Trading › Paper Trades"
        title="Paper Trades"
        subtitle={"PAPER MONEY. Every option-buying strategy of Indian Market Option Live Trading, on its own ₹50,000 paper account, 1 lot a trade, always on: "
          + "each takes the same trades as the live desk's signals, with Angel's charges, but no order is ever sent. "
          + "It has its own records and never changes the live desk."}
      />

      {error && <ErrorBanner message={error} onRetry={() => { setError(null); handleRefresh(); }} />}

      {missing && (
        <GlassPanel title="Waiting for the server">
          <p className="op-p">This page&apos;s server part goes live with the next backend restart. Every strategy&apos;s paper trading starts by
            itself then.</p>
        </GlassPanel>
      )}

      {s && d && t && (
        <>
          <div className="op-note" role="note">
            <b>PAPER MONEY</b>
            <span>Accounts: <b>{s.strategies.length} × {inr(d.start_cash)}</b>, {d.lots} lot a trade, always on</span>
            <span>Market: <b>{d.in_session ? "open" : "closed"}</b> ({d.session[0]}-{d.session[1]} IST)</span>
            <span>New trades {d.session[0]}-{d.entry_cutoff} · square-off {d.square_off}</span>
            <span>Last pass {hm(d.last_tick)}</span>
          </div>

          <div className="op-tiles">
            <div className="op-tile"><span>All accounts now</span><b>{inr(t.equity)}</b>
              <small>started at {inr(t.start)} · {spct(t.return_pct)}</small></div>
            <div className="op-tile"><span>Today&apos;s net P&amp;L</span><b className={tone(t.today_net)}>{sinr(t.today_net)}</b></div>
            <div className="op-tile"><span>Net P&amp;L, all paper trades</span><b className={tone(t.net_pnl)}>{sinr(t.net_pnl)}</b>
              <small>{t.trades} trades · {t.trades ? pct(t.win_rate) : "—"} won</small></div>
            <div className="op-tile"><span>Open positions</span><b>{t.open}</b><small className={tone(t.unrealized)}>{sinr(t.unrealized)} now</small></div>
          </div>

          <GlassPanel title="Strategies" note="paper trades, after Angel's charges">
            <div className="op-scroll">
              <table className="op-t op-strats">
                <thead>
                  <tr>
                    <th>Strategy</th>
                    <th className="r">Account now</th>
                    <th className="r">Cash free</th>
                    <th className="r">Trading days</th>
                    <th className="r">Net P&amp;L</th>
                    <th className="r">Return %</th>
                    <th className="r">Trades</th>
                    <th className="r">Win %</th>
                    <th className="r">Today</th>
                    <th className="r">Open</th>
                    <th title={"One box per IST day this account closed a trade: the number is the day of the month, boxes read oldest to latest "
                      + "under each month, the latest day is outlined; the latest 12 show, +N more days shows the rest; green in profit, red in "
                      + "loss, grey flat. Hover a box for its date, net P&L after Angel's charges and return on its ₹50,000"}>Daily performance</th>
                    <th title={MONTH_HEAD_TITLE}>Monthly performance</th>
                    <th title={EQ_HEAD_TITLE}>Equity curve</th>
                    <th className="r" title="Days in profit, of the days with a closed trade">Win days</th>
                    <th className="r" title="Days in loss, of the days with a closed trade">Loss days</th>
                    <th title="Days in profit as a share of the days with a closed trade; the bar shows profit, flat and loss days">Win/Loss %</th>
                  </tr>
                </thead>
                <LongBody rows={s.strategies}>
                  {(x) => {
                    const ds = x.by_day;
                    const dc = dayCounts(ds);
                    return (
                      <tr key={x.book}>
                        <td className="op-name">
                          <RowPickMark pick={{ board: "option-paper", id: x.book, code: x.acct, name: x.name, market: x.market_label, capital: x.start_cash, days: ds, stamp: `${x.trades}|${x.open}`,
                            load: async () => toDbd((await fetchPaperClosed(2000, x.book)).positions, (s.open_positions ?? []).filter((p) => p.book === x.book)) }} />
                          <div><b>{x.acct}</b> <span className="op-chip">{MKT[x.mkt] ?? x.mkt}</span></div>
                          <div className="op-desc">{x.name}</div>
                          <div className="op-dim">{x.channel}{x.channel ? " · " : ""}{x.market_label}</div>
                          {x.trades || x.open ? (
                            <button type="button" className="op-dbd" onClick={() => openDetails(x)}
                              title="Its day-by-day paper P&L: the daily boxes, win and loss days, the calendar, the daily table, cumulative curve, overall figures, a projection and every trade">
                              View all details
                            </button>
                          ) : null}
                        </td>
                        <td className={`r ${tone(x.equity - x.start_cash)}`}>{inr(x.equity)}</td>
                        <td className="r">{inr(x.cash)}</td>
                        <td className="r">{x.days}</td>
                        <td className={`r ${tone(x.trades ? x.net_pnl : null)}`}>{x.trades ? sinr(x.net_pnl) : "—"}</td>
                        <td className={`r ${tone(x.trades || x.open ? x.return_pct : null)}`}>{x.trades || x.open ? spct(x.return_pct) : "—"}</td>
                        <td className="r">{x.trades}</td>
                        <td className="r">{pct(x.win_rate)}</td>
                        <td className={`r ${tone(x.today_trades ? x.today_net : null)}`}>{x.today_trades ? sinr(x.today_net) : "—"}</td>
                        <td className="r">{x.open ? `${x.open} · ${sinr(x.unrealized)}` : "—"}</td>
                        <td className="op-dayc" data-lb-days="ready">
                          {ds.length ? <DayStrip days={ds} max={12} capital={x.start_cash} money={sinr} />
                            : <span className="op-dim">no closed paper trade yet</span>}
                        </td>
                        <MonthEquityTds id={x.book} label={`${x.acct} ${x.name}`} days={ds} state="ready" capital={x.start_cash} money={sinr} />
                        <td className="r g">{dc.n ? dc.up : "—"}</td>
                        <td className="r l">{dc.n ? dc.down : "—"}</td>
                        <td className="op-dayc">{ds.length ? <WinLossBar days={ds} /> : "—"}</td>
                      </tr>
                    );
                  }}
                </LongBody>
              </table>
            </div>
            <p className="op-foot">
              {`Each account starts at ${inr(d.start_cash)} and trades ${d.lots} lot every time, from the same signals as the live desk: an index `
                + `strategy's long buys the at-the-money call and its short the put${d.skip_expiry_day ? ", next week's on an expiry day" : ""}; `
                + "the two scalping strategies buy the option that desk buys and sell it when that desk sells. Every strategy here only buys options. "
                + (d.signal_price_from
                  ? `From ${dayName(d.signal_price_from)}, an index strategy's trade carries the option price recorded in the minute of its signal, when it `
                    + "buys and when it sells, so the minutes until the signal reaches this page cost it nothing. It is the same trade as in Premium "
                    + "Strategies, at 1 lot; a close shown from the live price is set to that trade's own exit within minutes. Earlier trades stay as they were. "
                    + "The two scalping strategies buy at the live offer and sell at the live bid, seconds after their signal. Angel's charges included. "
                  : `A signal is taken within ${d.copy_window_min} minutes unless the price has run more than half its stop distance (it waits) or is `
                    + "already at its stop or target (it is skipped). Bought at the best offer, sold at the best bid, Angel's charges included. ")
                + `A trade closes at the signal's stop or target, when the signal closes, or at ${d.square_off}. `
                + "Account now = ₹50,000 + closed P&L + P&L of open trades; Return % is on the ₹50,000."}
            </p>
          </GlassPanel>

          <GlassPanel title="Open paper positions" note={`${s.open_positions.length} open`}>
            {s.open_positions.length === 0 ? <p className="op-p op-dim">No paper position is open.</p> : (
              <div className="op-scroll">
                <table className="op-t">
                  <thead>
                    <tr>
                      <th>Strategy</th><th>Option bought</th><th className="r">Qty</th><th className="r">Entry</th><th className="r">Now</th>
                      <th className="r">P&amp;L now</th><th>Signal levels</th><th>Since</th>
                    </tr>
                  </thead>
                  <LongBody rows={s.open_positions}>
                    {(p) => {
                      const idx = p.mkt === "NIFTY" || p.mkt === "BANKNIFTY";
                      return (
                        <tr key={p.id}>
                          <td><b>{p.acct}</b></td>
                          <td className="mono">{p.tradingsymbol}</td>
                          <td className="r">{p.qty}</td>
                          <td className="r">{px(p.entry_price)}</td>
                          <td className="r">{px(p.ltp)}</td>
                          <td className={`r ${tone(p.unrealized_pnl)}`}>{sinr(p.unrealized_pnl)}</td>
                          <td className="op-dim">
                            {`${p.paper.side > 0 ? "Long" : "Short"} ${idx ? "index" : "premium"}: stop ${px(p.paper.stop)}${p.paper.target ? ` · target ${px(p.paper.target)}` : ""}`}
                            {idx && p.index_ltp ? ` · index now ${px(p.index_ltp)}` : ""}
                          </td>
                          <td>{dayTime(p.opened_at)}</td>
                        </tr>
                      );
                    }}
                  </LongBody>
                </table>
              </div>
            )}
          </GlassPanel>

          <GlassPanel title="Today's signals" note="what the paper desk did with each">
            {decisions.length === 0 ? <p className="op-p op-dim">No signal from any strategy yet today.</p> : (
              <div className="op-scroll">
                <table className="op-t">
                  <thead><tr><th>Time</th><th>Strategy</th><th>Signal</th><th>Contract</th><th className="r">Price</th><th>What happened</th></tr></thead>
                  <LongBody rows={decisions}>
                    {(x, i) => (
                      <tr key={`${x.at}-${i}`}>
                        <td>{hm(x.at)}</td>
                        <td><b>{x.acct}</b></td>
                        <td>{`${x.side > 0 ? "Long" : "Short"} ${x.paper_sym}`}</td>
                        <td className="mono">{x.tradingsymbol ?? "—"}</td>
                        <td className="r">{px(x.price)}</td>
                        <td className={x.decision === "taken" ? "g" : ""}>{x.decision === "taken" ? "Paper trade taken" : x.decision}</td>
                      </tr>
                    )}
                  </LongBody>
                </table>
              </div>
            )}
            {d.last_notes.length > 0 && <p className="op-foot">{d.last_notes.join(" ")}</p>}
          </GlassPanel>

          <GlassPanel title="Closed paper trades" note={`${closed.length} shown, newest first`}>
            {closed.length === 0 ? <p className="op-p op-dim">No paper trade has closed yet.</p> : (
              <div className="op-scroll">
                <table className="op-t">
                  <thead>
                    <tr>
                      <th>Closed</th><th>Strategy</th><th>Option bought</th><th className="r">Qty</th><th className="r">Entry</th>
                      <th className="r">Exit</th><th className="r">Net P&amp;L</th><th className="r">Charges</th><th className="r">Gross</th><th>Why it closed</th>
                    </tr>
                  </thead>
                  <LongBody rows={closed}>
                    {(p) => (
                      <tr key={p.id}>
                        <td>{dayTime(p.closed_at)}</td>
                        <td><b>{p.acct}</b></td>
                        <td className="mono">{p.tradingsymbol}</td>
                        <td className="r">{p.qty}</td>
                        <td className="r">{px(p.entry_price)}</td>
                        <td className="r">{px(p.exit_price)}{p.exit_estimated ? " (estimated)" : ""}</td>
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
        .op { display: flex; flex-direction: column; gap: 16px; }
        .op :global(.g) { color: var(--gain); }
        .op :global(.l) { color: var(--loss); }
        .op :global(.w) { color: var(--warn); }
        .op-p { margin: 4px 0; padding: 0 10px; font-size: 13px; line-height: 1.5; }
        .op-dim { color: var(--text-muted); font-size: 12px; }
        .op-note { display: flex; flex-wrap: wrap; gap: 6px 18px; align-items: center; padding: 10px 14px; border-radius: 10px;
                   border: 1px solid var(--panel-border); background: var(--canvas-soft); font-size: 12.5px; color: var(--text); }
        .op-note > b:first-child { color: var(--text-secondary); letter-spacing: 0.06em; }
        .op-tiles { display: grid; grid-template-columns: repeat(auto-fit, minmax(190px, 1fr)); gap: 10px; }
        .op-tile { display: flex; flex-direction: column; gap: 3px; padding: 12px 14px; border-radius: 10px; background: var(--panel);
                   border: 1px solid var(--panel-border); }
        .op-tile span { font-size: 11.5px; color: var(--text-muted); font-weight: 700; text-transform: uppercase; letter-spacing: 0.04em; }
        .op-tile b { font-family: var(--font-data); font-size: 20px; }
        .op-tile small { font-size: 11.5px; color: var(--text-muted); }
        .op-scroll { overflow-x: auto; }
        .op-t { width: 100%; border-collapse: collapse; font-size: 12.5px; }
        .op-t th { text-align: left; font-size: 11px; text-transform: uppercase; letter-spacing: 0.04em; color: var(--text-muted);
                   padding: 8px 10px; border-bottom: 1px solid var(--panel-border); white-space: nowrap; }
        .op-t td { padding: 9px 10px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .op-t :global(td.mec-mon), .op-t :global(td.mec-eq) { padding: 9px 10px; border-bottom: 1px solid var(--panel-border); vertical-align: top; }
        .op-t .r { text-align: right; font-variant-numeric: tabular-nums; white-space: nowrap; }
        .op-t .mono { font-family: var(--font-data); white-space: nowrap; }
        .op-t td.op-dayc { min-width: 150px; white-space: normal; }
        .op-dayc :global(.ps-pos) { color: var(--gain); }
        .op-dayc :global(.ps-neg) { color: var(--loss); }
        .op-name { min-width: 260px; max-width: 380px; }
        .op-desc { font-weight: 600; margin: 2px 0; line-height: 1.35; }
        .op-chip { display: inline-block; padding: 1px 7px; border-radius: 999px; background: var(--canvas-soft);
                   border: 1px solid var(--panel-border); font-size: 10.5px; font-weight: 800; color: var(--text-secondary); }
        .op-dbd { display: block; margin-top: 6px; padding: 3px 10px; border: 1px solid var(--panel-border); border-radius: 8px;
          background: var(--canvas-soft); color: var(--text-muted); font-size: 11px; font-weight: 700; cursor: pointer; white-space: nowrap; }
        .op-dbd:hover { border-color: var(--panel-border-hover); color: var(--text); }
        .op-foot { margin: 10px 0 0; padding: 0 10px; font-size: 11.5px; line-height: 1.5; color: var(--text-muted); }
      `}</style>
    </div>
  );
}
