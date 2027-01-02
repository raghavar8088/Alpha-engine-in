"use client";

// Telegram signals: the channels as a Premium Strategies leaderboard (28 Dec 2026, the owner's ask: "for the channels results show it like how we
// show the strategy table data in the premium strategy module, exactly like premium strategies"). The same parts as that page's boards: the
// risk-adjusted Rank, the Status pill, the day boxes, the month calendar, the equity curve, View all details (DayByDay), tick boxes and filters.
// Every figure comes from the signals the page has already read. A channel puts Rs 10 lakh in each signal, so its returns are on the most money
// its trades held at one time, not on Rs 10 lakh. Read only.
import { useCallback, useMemo, useState, type ReactNode } from "react";
import { createPortal } from "react-dom";
import DayByDay, { type DbdTarget } from "../premium-strategies/DayByDay";
import type { DbdTrade } from "../premium-strategies/dailyPnl";
import { DayStrip, WinLossBar, dayCounts, type StripDay } from "../premium-strategies/dailyStrip";
import { EQ_HEAD_TITLE, MONTH_HEAD_TITLE, MonthEquityTds } from "../premium-strategies/EquitySpark";
import { inr, pct, rupees, tone } from "../premium-strategies/format";
import PsBoardStyles from "../premium-strategies/PsBoardStyles";
import { RiskRankNote, RiskRankTd, RiskRankTh, sortByRisk } from "../premium-strategies/RiskRank";
import { QUAL, rankBoard, type RiskBoard, type RiskInput, type RiskRow } from "../premium-strategies/rankEngine";
import { dailyFigures, sessionDates } from "../premium-strategies/tradingDays";
import { AVG_RET_TITLE, AVG_RS_TITLE, TRADED_TITLE } from "../premium-strategies/tradedDays";
import { DownloadIcon } from "../../components/leaderboard/ExportPanel";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import { ScrollBox } from "../../components/TopScrollbar";
import { CAPITAL, at as when, statusOf, type Board, type Channel, type Signal } from "../../lib/telegramSignals";
import LongBody from "../../components/leaderboard/LongBody";
import { IndianDeskTag, useIndianDesk } from "./TgIndianDesk";
import { TgLivePick, liveMarket, onDesk, useTgDesks } from "./TgLivePick";

/** the market as the table names it; tradingDays.ts finds its calendar by the first word (NSE days, weekdays, every day) */
export const MARKET: Record<Board, string> = { in: "NSE shares", opt: "NSE and BSE options", gold: "Gold and silver", crypto: "Bitcoin and other coins" };
const BASIS = "the most money its trades held at one time, ₹10 lakh in each";
const secs = (t: string) => Date.parse(`${t.length > 10 ? t : `${t}T15:30`}:00+05:30`) / 1000;
const plural = (n: number, w: string) => `${n} ${w}${n === 1 ? "" : "s"}`;

type St = "trade" | "wait" | "live" | "bad";
const STATE: Record<St, { label: string; cls: string; rank: number }> = {
  trade: { label: "In a trade", cls: "trade", rank: 0 }, wait: { label: "Waiting for entry", cls: "live", rank: 1 },
  live: { label: "No open trade", cls: "idle", rank: 2 }, bad: { label: "Not read", cls: "bad", rank: 3 },
};
export interface Row {
  c: Channel; signals: number; trades: DbdTrade[]; days: StripDay[]; closed: number; wins: number; pf: number | null;
  realised: number; open: number; openPnl: number; capital: number; st: St; why: string;
}

export function rowOf(c: Channel, list: Signal[]): Row {
  const trades: DbdTrade[] = [], days = new Map<string, StripDay>(), moves: [number, number][] = [];
  let closed = 0, wins = 0, up = 0, down = 0, open = 0, openPnl = 0, wait = 0;
  for (const s of list) {
    const x = s.x;
    if (x?.s === "wait") wait++;
    if (x?.pl == null || x.ep == null || !x.et) continue;
    const isOpen = x.s === "open", pnl = (x.pl * CAPITAL) / 100, out = isOpen ? null : x.xt ?? x.et;
    trades.push({ id: s.k, date: out ? out.slice(0, 10) : "", open: isOpen, pnl, sym: s.kind === "stock" && s.s ? s.s : s.n, side: s.side === "buy" ? 1 : -1, qty: s.m === "in" ? Math.floor(CAPITAL / x.ep) : null,
      entry: x.ep, exit: isOpen ? null : x.xp ?? null, last: isOpen ? s.q ?? null : null, entry_t: secs(x.et), exit_t: out ? secs(out) : null, reason: statusOf(s).text });
    moves.push([secs(x.et), 1]);
    if (!out) { open++; openPnl += pnl; continue; }
    moves.push([Math.max(secs(out), secs(x.et) + 1), -1]);
    closed++;
    if (pnl > 0) { wins++; up += pnl; } else down -= pnl;
    const d = days.get(out.slice(0, 10)) ?? { date: out.slice(0, 10), pnl: 0, trades: 0, wins: 0 };
    d.pnl += pnl; d.trades!++; if (pnl > 0) d.wins!++;
    days.set(d.date, d);
  }
  let held = 0, most = 0;
  for (const [, n] of moves.sort((a, b) => a[0] - b[0] || a[1] - b[1])) { held += n; most = Math.max(most, held); }
  const last = c.last ? `Last post ${when(c.last)}.` : "No post in this period.";
  const st: St = open ? "trade" : c.err ? "bad" : wait ? "wait" : "live";
  const why = `${open ? `${plural(open, "open trade")}, ${inr(openPnl)} at the last price. ` : ""}${wait ? `${plural(wait, "signal")} waiting for the entry price. ` : ""}${c.err ? "The channel could not be read just now. " : ""}${last}`;
  return { c, signals: list.length, trades, days: [...days.values()].sort((a, b) => (a.date < b.date ? -1 : 1)), closed, wins, pf: down > 0 ? up / down : up > 0 ? Infinity : null,
    realised: up - down, open, openPnl, capital: most * CAPITAL, st, why };
}

/** the channel's trades as a file for Excel */
function download(r: Row) {
  const cell = (v: unknown) => { const s = String(v ?? ""); return `"${(/^[=+@]/.test(s) ? `'${s}` : s).replace(/"/g, '""')}"`; };
  const time = (t?: number | null) => (t ? new Date((t + 19_800) * 1000).toISOString().slice(0, 16).replace("T", " ") : "");
  const lines = [["Channel", "Name", "Buy or sell", "Entered (IST)", "Entry price", "Closed (IST)", "Exit or last price", "Result", "Net P&L (Rs)", "Net P&L (% of Rs 10 lakh)"],
    ...[...r.trades].sort((a, b) => (b.entry_t ?? 0) - (a.entry_t ?? 0)).map((t) => [r.c.n, t.sym, t.side === 1 ? "Buy" : "Sell", time(t.entry_t), t.entry, time(t.exit_t), t.exit ?? t.last, t.reason, Math.round(t.pnl ?? 0), (((t.pnl ?? 0) * 100) / CAPITAL).toFixed(3)])];
  const a = document.createElement("a");
  a.href = URL.createObjectURL(new Blob(["\ufeff" + lines.map((l) => l.map(cell).join(",")).join("\r\n")], { type: "text/csv;charset=utf-8" }));
  a.download = `telegram-${r.c.u}.csv`; a.click();
  window.setTimeout(() => URL.revokeObjectURL(a.href), 5000);
}

/** the risk-adjusted Rank among all the channels of a list */
export function channelRank(rows: Row[], start: string, label: string, now: number): RiskBoard | null {
  const sessions = sessionDates([{ start, market: label }], now);
  return rows.length ? rankBoard(rows.map((r): RiskInput => ({ id: r.c.u, capital: r.capital || CAPITAL, net: r.realised + r.openPnl, realised: r.realised, unrealised: r.openPnl, closed: r.closed, wins: r.wins, pf: r.pf,
    days: r.days.map((d) => ({ date: d.date, pnl: d.pnl })), sessions, overLimit: 0, reconciled: true, equityOk: null, feedStale: !!r.c.err })), now) : null;
}

/** what View all details opens for a channel */
export function channelDetails(r: Row, board: RiskBoard | null, days: number, market: Board): DbdTarget {
  const label = MARKET[market];
  const rk: RiskRow | undefined = board?.rows[r.c.u];
  return { id: r.c.n, name: `t.me/${r.c.u}`, capital: r.capital || CAPITAL, market: label, ...(rk ? { risk: { row: rk, n: board!.n } } : {}),
    acts: <button type="button" className="ps-chip dbd-export" title="Download this channel's paper trades for Excel" onClick={() => download(r)}><DownloadIcon size={12} /> Export</button>,
    own: { h12: true, load: async () => r.trades, basis: BASIS,
      source: `Paper trades of ₹10 lakh on the channel's signals of the last ${days} days, after costs. ${market === "in" || market === "opt" ? "Prices are in rupees." : "Prices are in dollars, so no quantity is shown."} Where parts were sold at several targets, the exit is the last price and the P&L counts every part.` } };
}

// The table's head and a channel's cells: also in Delta Live Telegram Trading, under the channel's real-money row (TelegramBoardRow.tsx)
export function ChannelHead() {
  return (
    <thead>
      <tr>
        <RiskRankTh /><th>Channel</th><th>Market</th><th>Status</th><th title="Paper trades, closed and open">Trades</th>
        <th title="One box for each day a trade closed: green in profit, red in loss, grey flat. The number is the day of the month">Daily performance</th>
        <th title={MONTH_HEAD_TITLE}>Monthly performance</th><th title={EQ_HEAD_TITLE}>Equity curve</th>
        <th title="Days in profit, of the days with a closed trade">Win days</th><th title="Days in loss, of the days with a closed trade">Loss days</th><th title="Days in profit as a share of the days with a closed trade">Win/Loss %</th>
        <th title="Closed trades in profit as a share of all closed trades">Win rate</th><th title="Net P&L after costs, closed and open trades">P&amp;L</th>
        <th title={`The capital of the returns: ${BASIS}`}>Capital</th><th title="Net P&L, closed and open, as a share of the capital">Total return</th>
        <th title={TRADED_TITLE}>Trading days</th><th title={AVG_RET_TITLE}>Avg daily return</th><th title={AVG_RS_TITLE}>Avg daily profit</th><th>Open</th>
      </tr>
    </thead>
  );
}
/** `pick`: its tick box; `live`: what stands under its name about real money */
export function ChannelCells({ r, board, market, onDetails, pick, live }: { r: Row; board: RiskBoard | null; market: Board; onDetails: () => void; pick?: ReactNode; live?: ReactNode }) {
  const label = MARKET[market];
  const { c } = r, net = r.realised + r.openPnl, any = r.closed + r.open > 0, n = dayCounts(r.days), f = dailyFigures(net, any ? r.capital : null, n.n), win = r.closed ? `${((100 * r.wins) / r.closed).toFixed(1)}%` : "—";
  return (<>
    <RiskRankTd board={board} id={c.u} />
    <td>
      {pick}
      <span className="pd-name sg-still"><a className="pd-id" href={`https://t.me/${c.u}`} target="_blank" rel="noopener noreferrer">{c.n}</a></span>
      <div className="pd-sub">{plural(r.signals, "signal")}, {r.closed + r.open} entered{c.o && <i className="tgb-own" title="You asked for this channel">Added by you</i>}</div>
      <span className="tgb-acts" data-lb-name={c.n}>
        <button type="button" className="ps-chip dbd-open" title="Day-by-day P&L, equity curve, win rates and every trade" onClick={onDetails}>View all details</button>
        {any && <button type="button" className="tgb-dl" aria-label={`Download the trades of ${c.n}`} title="Download this channel's paper trades for Excel" onClick={() => download(r)}><DownloadIcon size={13} /></button>}
      </span>
      {live}
    </td>
    <td className="pd-mkts">{label}</td>
    <td className="sg-status">
      <span className={`sg-pill ${STATE[r.st].cls}`}>{STATE[r.st].label}</span><div className="sg-why">{r.why}</div>
      <div className="sg-facts"><span title={TRADED_TITLE}>Trading days <b>{n.n}</b></span><span>Win rate <b>{win}</b></span></div>
    </td>
    <td>{r.closed + r.open}</td>
    <td className="dst-td" data-lb-days="ready">{r.days.length ? <DayStrip days={r.days} max={12} capital={r.capital || undefined} /> : <span className="dst-count">no closed trade yet</span>}</td>
    <MonthEquityTds id={c.u} label={c.n} days={r.days} capital={r.capital || undefined} money={inr} />
    <td className="dst-num ps-pos">{n.n ? n.up : "—"}</td><td className="dst-num ps-neg">{n.n ? n.down : "—"}</td>
    <td className="tgb-wl">{n.n ? <WinLossBar days={r.days} /> : "—"}</td>
    <td>{win}</td><td className={tone(net)}>{any ? inr(net) : "—"}</td>
    <td>{any ? rupees(r.capital) : "—"}</td><td className={tone(f.ret)}>{f.ret == null ? "—" : pct(f.ret, 3)}</td>
    <td>{n.n}</td><td className={tone(f.avgPct)}>{f.avgPct == null ? "—" : pct(f.avgPct, 3)}</td><td className={tone(any ? f.avgRs : null)}>{any && f.avgRs != null ? inr(f.avgRs) : "—"}</td>
    <td>{r.open || "—"}</td>
  </>);
}

/** "off" (2 Jan 2027, the owner's ask): the table without the channels already added to live trading, so the rest can be checked; its button
 *  names how many it removes, the same number as "Live trading" (not how many stay: that read as if so many were removed) */
type Filter = "all" | "trade" | "none" | "live" | "off";

export default function ChannelBoard({ board: market, rows: input, days, at }: { board: Board; rows: { c: Channel; list: Signal[] }[]; days: number; at: string }) {
  const [filter, setFilter] = useState<Filter>("all"), [open, setOpen] = useState<{ u: string } | null>(null);
  const label = MARKET[market];
  const live = liveMarket(market), desks = useTgDesks(live !== null);      // gold and crypto channels can be traded with real money
  const indian = useIndianDesk(market === "opt"), traded = (u: string) => (indian ? indian.has(u) : onDesk(desks, live, u));      // option channels: the desk on Angel One
  const rows = useMemo(() => input.map(({ c, list }) => rowOf(c, list)), [input]);
  const now = Date.parse(`${at}:00+05:30`), start = new Date(now - days * 86_400_000).toISOString();
  const board = useMemo(() => channelRank(rows, start, label, now), [rows, start, label, now]);
  const inTrade = rows.filter((r) => r.open).length, onLive = rows.filter((r) => traded(r.c.u)).length;
  const shown = sortByRisk(rows.filter((r) => filter === "all" || (filter === "live" ? traded(r.c.u) : filter === "off" ? !traded(r.c.u) : filter === "trade" ? r.open > 0 : !r.open)), board, (r) => r.c.u);
  const states = (Object.keys(STATE) as St[]).map((s) => [s, rows.filter((r) => r.st === s).length] as const).filter(([, n]) => n).map(([s, n]) => `${n} ${STATE[s].label.toLowerCase()}`).join(" · ");
  const close = useCallback(() => setOpen(null), []);
  const picked = open ? rows.find((r) => r.c.u === open.u) : undefined;
  const target = useMemo(() => (picked ? channelDetails(picked, board, days, market) : null), [picked, board, days, market]);

  return (
    <div className="tgb">
      <PsBoardStyles />
      <div className="ps-chips">
        {([["all", `All · ${rows.length}`], ["trade", `In a trade · ${inTrade}`], ["none", `No open trade · ${rows.length - inTrade}`],
          ...(onLive || filter === "live" || filter === "off" ? [["live", `Live trading · ${onLive}`], ["off", `Remove live trading channels · ${onLive}`]] : [])] as [Filter, string][]).map(([k, t]) => (
          <button key={k} type="button" className={`ps-chip${filter === k ? " on" : ""}`} aria-pressed={filter === k} onClick={() => setFilter(k)}>{t}</button>
        ))}
        <span className="sg-states">{filter === "off" ? `${plural(onLive, "live trading channel")} removed, ${rows.length - onLive} of ${rows.length} shown` : states}</span>
      </div>
      <RiskRankNote board={board} loaded={rows.length} total={rows.length} failed={0} scope="on their paper trades" ids={filter === "all" ? undefined : shown.map((r) => r.c.u)}
        foot={<p className="ps-foot">Only signals of the last {days} days are on this page, so no channel can reach the {QUAL.sessions} sessions the rules ask for: every channel stays U, D or F, and the score only orders them. Returns use the most money a channel&apos;s trades held at one time.</p>} />
      <ScrollBox className="ps-scroll">
        <table className="ps-table sg-table tgb-table">
          <ChannelHead />
          <LongBody rows={shown}>
            {(r) => {
              const { c } = r;
              return (
                <tr key={c.u} className="pd-row sg-still">
                  <ChannelCells r={r} board={board} market={market} onDetails={() => setOpen({ u: c.u })}
                    pick={<RowPickMark pick={{ board: `telegram|${market}`, id: c.u, code: c.n, name: `t.me/${c.u}`, market: label, capital: r.capital || null, days: r.days, net: r.realised, trades: r.closed, load: async () => r.trades, seen: () => r.trades }} />}
                    live={<>
                      {live && <TgLivePick ch={c.u} name={c.n} market={live} desks={desks} />}
                      {indian && <div><IndianDeskTag at={indian.get(c.u)} /></div>}
                    </>} />
                </tr>
              );
            }}
          </LongBody>
        </table>
      </ScrollBox>
      {target && typeof document !== "undefined" && createPortal(<DayByDay target={target} onClose={close} />, document.body)}
      <ChannelBoardStyles />
    </div>
  );
}

export function ChannelBoardStyles() {
  return (
    <style jsx global>{`
      .tgb { min-width: 0; padding: 16px 18px; border: 1px solid var(--panel-border); border-radius: 14px; background: var(--panel); box-shadow: var(--shadow-sm); }
      .tgb .sg-states { align-self: center; font-size: 12px; color: var(--text-muted); }
      .tgb-table td { vertical-align: top; }
      .tgb-table th:nth-child(2), .tgb-table th:nth-child(3), .tgb-table th:nth-child(4), .tgb-table th:nth-child(6), .tgb-table th:nth-child(7), .tgb-table th:nth-child(8) { text-align: left; }
      .tgb-table td:nth-child(2) { min-width: 250px; white-space: normal; text-align: left; }
      .tgb-table a.pd-id { color: var(--brand); overflow-wrap: anywhere; }
      .tgb-table .pd-sub { color: var(--text-muted); font-size: 11.5px; }
      .tgb-own { display: inline-block; margin-left: 8px; padding: 1px 8px; border-radius: 999px; border: 1px solid var(--brand-border); background: var(--brand-dim); color: var(--brand); font-style: normal; font-size: 11px; font-weight: 700; }
      .tgb .pd-row.sg-still, .tgb .pd-name.sg-still { cursor: auto; }
      .tgb .pd-name.sg-still { display: inline-block; }
      .tgb-acts { display: flex; align-items: center; gap: 6px; margin-top: 6px; }
      .tgb-acts .dbd-open { margin-top: 0; padding: 3px 10px; font-size: 11px; }
      .tgb-dl { display: inline-flex; align-items: center; justify-content: center; width: 26px; height: 24px; padding: 0; border: 1px solid var(--panel-border); border-radius: 8px; background: var(--canvas-soft); color: var(--text-muted); cursor: pointer; }
      .tgb-dl:hover, .tgb-acts .dbd-open:hover { border-color: var(--panel-border-hover); color: var(--text); }
      .tgb .sg-pill { display: inline-block; padding: 3px 9px; border-radius: 999px; font-size: 11px; font-weight: 800; white-space: nowrap; }
      .tgb .sg-pill.live { background: var(--gain-dim); color: var(--gain); }
      .tgb .sg-pill.trade { background: var(--purple-dim); color: var(--purple); }
      .tgb .sg-pill.idle { background: var(--panel); color: var(--text-muted); border: 1px solid var(--panel-border); }
      .tgb .sg-pill.bad { background: var(--loss-dim); color: var(--loss); }
      .tgb .sg-status { text-align: left; white-space: normal; min-width: 240px; max-width: 420px; }
      .tgb .sg-why { margin-top: 4px; font-size: 11.5px; line-height: 1.45; color: var(--text-muted); }
      .tgb .sg-facts { display: flex; flex-wrap: wrap; gap: 4px 16px; margin-top: 6px; font-size: 12px; color: var(--text-muted); }
      .tgb .sg-facts b { color: var(--text); font-weight: 800; }
      .tgb .dst-td, .tgb .tgb-wl { min-width: 150px; text-align: left; }
      @media (max-width: 760px) { .tgb { padding: 12px; } .tgb .sg-status { min-width: 200px; } }
    `}</style>
  );
}
