"use client";

// Daily performance boxes (1 Dec 2026, the owner's sketch): one box per day a strategy closed a trade, oldest on the
// left - green for a day in profit, red for a day in loss, grey for a flat day. Shown in the leaderboards' "Daily
// performance" column and in "View all details".
//
// Where a row's days come from, with no new backend: the account's trades (/api/premium-paper/accounts/{id}/trades,
// 500 a page), grouped by each trade's own session date - the day it was entered, its P&L counted in full on that day -
// as View all details groups them, so the boxes, the panel and the rank always agree. (The account's own equity curve
// books a trade on the day it CLOSED; for a position held overnight that can be a later day, and the page cannot
// rebuild that day for every market, so it is not used here.) One market of an account: its trades on that market.
// A row loads only once it is on screen, at most MAX_PARALLEL reads at a time, and once per account update (`stamp` =
// the account's updated_at), shared with the details panel and the rank through one cache.
import { useEffect, useRef, useState } from "react";
import { createPortal } from "react-dom";
import { apiFetch } from "../../lib/api";
import { analyse, type DbdTrade } from "./dailyPnl";
import { MONTHS, day, inr, pct } from "./format";

export type StripDay = { date: string; pnl: number; trades?: number };

const MAX_PARALLEL = 8;
let running = 0;
const waiting: (() => void)[] = [];
async function slot<T>(fn: () => Promise<T>): Promise<T> {
  while (running >= MAX_PARALLEL) await new Promise<void>((r) => waiting.push(r));
  running += 1;
  try {
    return await fn();
  } finally {
    running -= 1;
    // newest first: the rows on screen now asked last, so they load before reads queued for rows scrolled past
    waiting.pop()?.();
  }
}

const cache = new Map<string, { stamp: string; p: Promise<unknown>; at: number }>();
// maxAgeMs > 0 (the risk-adjusted rank, which reads every strategy): a read younger than that is reused even after the
// account's stamp moved on, so the whole board is re-read at most that often; the cells pass 0 and follow every update.
function cached<T>(key: string, stamp: string, load: () => Promise<T>, maxAgeMs = 0): Promise<T> {
  const hit = cache.get(key);
  if (hit && (hit.stamp === stamp || (maxAgeMs > 0 && Date.now() - hit.at < maxAgeMs))) return hit.p as Promise<T>;
  const p = load();
  cache.set(key, { stamp, p, at: Date.now() });
  p.catch(() => { if (cache.get(key)?.p === p) cache.delete(key); });
  return p;
}

/** Every trade of an account, all pages, newest first (as the API sorts them). */
export function loadTrades(id: string, stamp: string, maxAgeMs = 0): Promise<DbdTrade[]> {
  return cached(`trades:${id}`, stamp, async () => {
    const out: DbdTrade[] = [];
    for (let offset = 0; offset <= 50000; offset += 500) {
      const t = await slot(() => apiFetch(`/api/premium-paper/accounts/${encodeURIComponent(id)}/trades?limit=500&offset=${offset}`));
      out.push(...(t.trades as DbdTrade[]));
      if (!t.trades.length || out.length >= t.total) break;
    }
    return out;
  }, maxAgeMs);
}

/** One row's days, by each trade's session date: the whole account (mkt null) or one market of it. */
export function loadDays(id: string, stamp: string, mkt: string | null): Promise<StripDay[]> {
  return loadTrades(id, stamp).then((ts) => analyse(ts, 1, mkt).days.map((d) => ({ date: d.date, pnl: d.pnl, trades: d.trades })));
}

// a flat day is one that made exactly nothing (3 Dec 2026: it was "under half a unit", which turned a gold day of a
// fraction of a cent grey while the Delta desk counted it green); 1e-9 only absorbs floating-point dust
const kind = (p: number) => (Math.abs(p) < 1e-9 ? "flat" : p > 0 ? "up" : "down");

/** Win days, loss days, flat days and the daily win rate (win days / all days with a closed trade). */
export function dayCounts(days: StripDay[]) {
  const up = days.filter((d) => kind(d.pnl) === "up").length;
  const down = days.filter((d) => kind(d.pnl) === "down").length;
  const n = days.length;
  return { n, up, down, flat: n - up - down, winPct: n ? (100 * up) / n : null, lossPct: n ? (100 * down) / n : null };
}

const FULL_MONTHS = ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"];
const WEEKDAYS = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
/** "2026-11-10" as "Tue, 10 November 2026" (the date string's own calendar day, whatever the viewer's clock). */
function fullDate(iso: string): string {
  const y = +iso.slice(0, 4), m = +iso.slice(5, 7), d = +iso.slice(8, 10);
  return `${WEEKDAYS[new Date(Date.UTC(y, m - 1, d)).getUTCDay()]}, ${d} ${FULL_MONTHS[m - 1]} ${y}`;
}
const monthLabel = (ym: string) => `${MONTHS[+ym.slice(5, 7) - 1]} ${ym.slice(0, 4)}`;

type Tip = { i: number; x: number; y: number; below: boolean };

/** The boxes themselves (2 Dec 2026 rework, the owner's ask): each box carries its day of the month, the boxes read
 *  oldest to latest - left to right, then the next row - under a "Nov 2026" heading per month, the latest day is
 *  outlined, and hovering a box shows its full date, its trading-day number, net P&L, return on `capital` and trades.
 *  `max` keeps the latest that many (the leaderboard column) behind a "+N more days" control that shows the rest;
 *  the panel shows every day. Display only: the days, their order and their colours are the records as handed in.
 *  `money` formats the P&L (rupees unless given: the Delta desks pass dollars). */
export function DayStrip({ days, max, capital, money = inr }: { days: StripDay[]; max?: number; capital?: number;
  money?: (n: number) => string }) {
  const [all, setAll] = useState(false);
  const [tip, setTip] = useState<Tip | null>(null);
  const cut = max && !all && days.length > max ? days.length - max : 0;
  const n = days.length;
  const latest = n ? days[n - 1].date : null;
  // the shown days, each with its place in the whole record (1 = the first day with a closed trade), grouped by month
  const groups: { ym: string; items: { d: StripDay; seq: number }[] }[] = [];
  days.slice(cut).forEach((d, k) => {
    const ym = d.date.slice(0, 7);
    if (groups[groups.length - 1]?.ym !== ym) groups.push({ ym, items: [] });
    groups[groups.length - 1].items.push({ d, seq: cut + k + 1 });
  });
  // a scrolled table moves the box away from the card: drop the card on any scroll
  useEffect(() => {
    if (!tip) return;
    const off = () => setTip(null);
    window.addEventListener("scroll", off, true);
    return () => window.removeEventListener("scroll", off, true);
  }, [tip]);
  const show = (seq: number, el: HTMLElement) => {
    const r = el.getBoundingClientRect();
    const below = r.top < 150;
    setTip({ i: seq - 1, x: r.left + r.width / 2, y: below ? r.bottom + 8 : r.top - 8, below });
  };
  const word = (k: number) => `${k} more day${k === 1 ? "" : "s"}`;
  const t = tip ? days[tip.i] : null;
  return (
    <span className={`dst ${max ? "dst-row" : "dst-wrap"}`}>
      <span className="dst-months">
        {groups.map((g) => (
          <span key={g.ym} className="dst-month">
            <span className="dst-mlabel">{monthLabel(g.ym)}</span>
            <span className="dst-boxes">
              {g.items.map(({ d, seq }) => (
                <span key={d.date} className={`dst-box ${kind(d.pnl)}${d.date === latest ? " latest" : ""}`}
                  aria-label={`Day ${seq} of ${n}, ${fullDate(d.date)}: ${money(d.pnl)}${d.trades != null ? `, ${d.trades} trade${d.trades === 1 ? "" : "s"}` : ""}`}
                  onMouseEnter={(e) => show(seq, e.currentTarget)} onMouseLeave={() => setTip(null)}>
                  {+d.date.slice(8, 10)}
                </span>
              ))}
            </span>
          </span>
        ))}
      </span>
      {max && n > max && (
        <button type="button" className="dst-more"
          title={all ? `Show only the latest ${max} days` : `${word(cut)} before ${day(days[cut].date)}: show every day`}
          onClick={(e) => { e.stopPropagation(); setAll(!all); setTip(null); }}>
          {all ? "Show fewer days" : `+${word(cut)}`}
        </button>
      )}
      {t && tip && typeof document !== "undefined" && createPortal(
        <span className={`dst-tip${tip.below ? " below" : ""}`} style={{ left: tip.x, top: tip.y }} role="tooltip">
          <span className="dst-tip-head">
            <b className="dst-tip-date">{fullDate(t.date)}</b>
            <span className={`dst-tip-kind ${kind(t.pnl)}`}>{kind(t.pnl) === "up" ? "Profit" : kind(t.pnl) === "down" ? "Loss" : "Flat"}</span>
          </span>
          <span className="dst-tip-seq">Trading day {tip.i + 1} of {n}{tip.i + 1 === n ? " · latest" : tip.i === 0 ? " · oldest" : ""}</span>
          <span className="dst-tip-row"><span>Net P&amp;L</span><b>{money(t.pnl)}</b></span>
          {capital ? <span className="dst-tip-row"><span>Daily return</span><b>{pct((100 * t.pnl) / capital, 4)}</b></span> : null}
          {t.trades != null && <span className="dst-tip-row"><span>Trades</span><b>{t.trades}</b></span>}
        </span>,
        document.body,
      )}
      <style jsx global>{`
        .dst { display: inline-flex; flex-direction: column; align-items: flex-start; gap: 5px; vertical-align: middle; text-align: left; }
        .dst-months { display: flex; flex-direction: column; gap: 6px; }
        .dst-wrap .dst-months { flex-direction: row; flex-wrap: wrap; gap: 8px 18px; }
        .dst-month { display: flex; flex-direction: column; gap: 3px; }
        .dst-mlabel { font-size: 10px; font-weight: 700; letter-spacing: .02em; color: var(--text-muted); white-space: nowrap; }
        .dst-boxes { display: flex; flex-wrap: wrap; gap: 4px; padding: 1px; }
        /* a leaderboard cell: always six boxes a row (6 x 20 + 5 x 4 = 140 inside the 1px padding), whatever the table squeezes */
        .dst-row .dst-boxes { width: 144px; }
        .dst-box { display: inline-flex; align-items: center; justify-content: center; width: 20px; height: 20px; border-radius: 4px; font-style: normal;
          font-size: 10px; font-weight: 800; line-height: 1; font-variant-numeric: tabular-nums; cursor: default;
          background: var(--canvas-soft); color: var(--text-muted); box-shadow: inset 0 0 0 1px var(--panel-border); }
        .dst-wrap .dst-box { width: 24px; height: 24px; border-radius: 5px; font-size: 11px; }
        .dst-box.up { background: var(--gain-solid); color: var(--on-accent); box-shadow: none; }
        .dst-box.down { background: var(--loss-solid); color: var(--on-accent); box-shadow: none; }
        .dst-box.latest { outline: 2px solid var(--text); outline-offset: 1px; }
        .dst-more { padding: 1px 7px; border: 1px solid var(--panel-border); border-radius: 99px; background: var(--panel);
          font-size: 10.5px; font-weight: 700; color: var(--text-muted); cursor: pointer; white-space: nowrap; }
        .dst-more:hover { border-color: var(--panel-border-hover); color: var(--text); }
        .dst-tip { position: fixed; z-index: 1100; transform: translate(-50%, -100%); pointer-events: none; display: flex; flex-direction: column;
          gap: 3px; min-width: 178px; padding: 9px 11px; border-radius: 8px; background: var(--tooltip); color: var(--tooltip-text);
          box-shadow: var(--shadow-lg); font-size: 11.5px; line-height: 1.35; }
        .dst-tip.below { transform: translate(-50%, 0); }
        .dst-tip-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
        .dst-tip-date { font-size: 12.5px; white-space: nowrap; }
        .dst-tip-kind { padding: 1px 6px; border-radius: 4px; font-size: 10px; font-weight: 800; color: var(--on-accent);
          background: var(--tooltip-muted); }
        .dst-tip-kind.up { background: var(--gain-solid); }
        .dst-tip-kind.down { background: var(--loss-solid); }
        .dst-tip-kind.flat { color: var(--tooltip); }
        .dst-tip-seq { color: var(--tooltip-muted); margin-bottom: 2px; }
        .dst-tip-row { display: flex; justify-content: space-between; gap: 14px; }
        .dst-tip-row > span { color: var(--tooltip-muted); }
        .dst-tip-row b { font-variant-numeric: tabular-nums; }
        .dst-count { font-size: 10.5px; color: var(--text-faint); font-variant-numeric: tabular-nums; }
        .dst-num { font-weight: 700; font-variant-numeric: tabular-nums; }
        .dst-bar { display: flex; width: 110px; height: 8px; border-radius: 99px; overflow: hidden; background: var(--canvas-soft); }
        .dst-bar i { display: block; height: 100%; }
        .dst-bar .up { background: var(--gain); }
        .dst-bar .down { background: var(--loss); }
        .dst-bar .flat { background: var(--text-faint); opacity: .55; }
        .dst-pct { display: block; margin-top: 3px; font-size: 11px; font-weight: 700; text-align: left; }
        .dst-legend { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; font-size: 11.5px; color: var(--text-muted); }
        .dst-legend span { display: inline-flex; align-items: center; gap: 5px; }
        .dst-legend .dst-box { width: 18px; height: 18px; font-size: 9.5px; }
      `}</style>
    </span>
  );
}

/** The win/loss bar: green the share of days in profit, red in loss, grey flat; the label is the daily win rate. */
export function WinLossBar({ days }: { days: StripDay[] }) {
  const c = dayCounts(days);
  if (!c.n || c.winPct == null) return <span className="dst-count">—</span>;
  return (
    <span title={`${c.up} of ${c.n} days in profit, ${c.down} in loss${c.flat ? `, ${c.flat} flat` : ""}`}>
      <span className="dst-bar">
        <i className="up" style={{ width: `${(100 * c.up) / c.n}%` }} />
        <i className="flat" style={{ width: `${(100 * c.flat) / c.n}%` }} />
        <i className="down" style={{ width: `${(100 * c.down) / c.n}%` }} />
      </span>
      <span className={`dst-pct ${c.winPct >= 50 ? "ps-pos" : "ps-neg"}`}>{c.winPct.toFixed(0)}%</span>
    </span>
  );
}

/** A whole group's daily performance (3 Dec 2026, the owner: the Delta desks' cards and every tab of theirs): a title,
 *  every day's box, and its win and loss days with the win/loss bar, as View all details shows one strategy's. Spans only,
 *  so it can sit inside a card that is itself a button. */
export function DayBlock({ days, capital, money, title = "Daily performance", note }: { days: StripDay[]; capital?: number;
  money?: (n: number) => string; title?: string; note?: string }) {
  const c = dayCounts(days);
  return (
    <span className="dbk">
      <span className="dbk-h"><b>{title}</b>{note ? <span className="dbk-note">{note}</span> : null}</span>
      <DayStrip days={days} capital={capital} money={money} />
      <span className="dbk-wl">
        <b className="dbk-up">{`${c.up} win day${c.up === 1 ? "" : "s"}`}</b>
        <span>{" · "}</span>
        <b className="dbk-down">{`${c.down} loss day${c.down === 1 ? "" : "s"}`}</b>
        {c.flat ? <span>{` · ${c.flat} flat`}</span> : null}
        <WinLossBar days={days} />
      </span>
      <style jsx global>{`
        .dbk { display: flex; flex-direction: column; align-items: flex-start; gap: 7px; text-align: left; }
        .dbk-h { display: flex; flex-wrap: wrap; align-items: baseline; gap: 2px 10px; }
        .dbk-h b { font-size: 10px; font-weight: 800; letter-spacing: 0.05em; text-transform: uppercase; color: var(--text-faint); }
        .dbk-note { font-size: 11px; color: var(--text-faint); }
        .dbk-wl { display: inline-flex; flex-wrap: wrap; align-items: flex-start; gap: 4px 6px; font-size: 12.5px; color: var(--text-muted); }
        .dbk-wl > span[title] { margin-left: 8px; }
        .dbk-up { color: var(--gain); }
        .dbk-down { color: var(--loss); }
        .dbk .dst-pct.ps-pos { color: var(--gain); }
        .dbk .dst-pct.ps-neg { color: var(--loss); }
      `}</style>
    </span>
  );
}

/** What the colours mean, under a table that shows the boxes. */
export function DayLegend() {
  return (
    <span className="dst-legend">
      <span><i className="dst-box up">10</i> Profitable day</span>
      <span><i className="dst-box down">11</i> Loss-making day</span>
      <span><i className="dst-box flat">12</i> Flat day</span>
      <span><i className="dst-box up latest">13</i> Latest day (outlined)</span>
      <span>
        The number is the day of the month; boxes read oldest → latest, left to right and then the next row, under each
        month. A row shows its latest 12 days: &quot;+N more days&quot; shows the earlier ones. Hover a box for its date,
        trading-day number, net P&amp;L, daily return and trades. Win/Loss % = days in profit ÷ days with a closed trade.
      </span>
    </span>
  );
}

/** "Daily consistency" (View all details): a donut of the daily win rate beside the day counts. */
export function Consistency({ days, title }: { days: StripDay[]; title?: string }) {
  const c = dayCounts(days);
  const R = 52, C = 2 * Math.PI * R;
  const seg = (x: number) => (c.n ? (x / c.n) * C : 0);
  const arcs = [{ k: "up", len: seg(c.up) }, { k: "flat", len: seg(c.flat) }, { k: "down", len: seg(c.down) }];
  let at = 0;
  return (
    <div className="dcs">
      {title && <div className="dcs-title">{title}</div>}
      <div className="dcs-body">
        <svg viewBox="0 0 140 140" className="dcs-svg" role="img"
          aria-label={`Daily win rate ${c.winPct == null ? "unknown" : `${c.winPct.toFixed(0)}%`}: ${c.up} winning and ${c.down} losing of ${c.n} days`}>
          <circle cx="70" cy="70" r={R} className="dcs-track" />
          {arcs.map((a) => {
            const el = a.len > 0 ? (
              <circle key={a.k} cx="70" cy="70" r={R} className={`dcs-arc ${a.k}`}
                strokeDasharray={`${a.len} ${C - a.len}`} strokeDashoffset={-at} transform="rotate(-90 70 70)" />
            ) : null;
            at += a.len;
            return el;
          })}
          <text x="70" y="72" textAnchor="middle" className="dcs-big">{c.winPct == null ? "—" : `${c.winPct.toFixed(0)}%`}</text>
          <text x="70" y="90" textAnchor="middle" className="dcs-small">Daily win rate</text>
        </svg>
        <dl className="dcs-stats">
          <dt>Total trading days</dt><dd>{c.n}</dd>
          <dt>Winning days</dt><dd className="ps-pos">{c.up}</dd>
          <dt>Losing days</dt><dd className="ps-neg">{c.down}</dd>
          {c.flat > 0 && (<><dt>Flat days</dt><dd>{c.flat}</dd></>)}
          <dt>Loss percentage</dt><dd className="ps-neg">{c.lossPct == null ? "—" : `${c.lossPct.toFixed(0)}%`}</dd>
        </dl>
      </div>
      <style jsx global>{`
        .dcs { padding: 14px 18px; border: 1px solid var(--panel-border); border-radius: 12px; background: var(--panel); }
        .dcs-title { font-size: 15px; font-weight: 800; margin-bottom: 8px; }
        .dcs-body { display: flex; flex-wrap: wrap; align-items: center; gap: 18px 34px; }
        .dcs-svg { width: 168px; height: 168px; flex: none; }
        .dcs-track { fill: none; stroke: var(--canvas-soft); stroke-width: 16; }
        .dcs-arc { fill: none; stroke-width: 16; }
        .dcs-arc.up { stroke: var(--gain); }
        .dcs-arc.down { stroke: var(--loss); }
        .dcs-arc.flat { stroke: var(--text-faint); opacity: .55; }
        .dcs-big { font-size: 26px; font-weight: 800; fill: var(--text); }
        .dcs-small { font-size: 9.5px; fill: var(--text-muted); }
        .dcs-stats { display: grid; grid-template-columns: auto auto; gap: 10px 28px; margin: 0; font-size: 14px; align-items: baseline; }
        .dcs-stats dt { color: var(--text-muted); }
        .dcs-stats dd { margin: 0; font-weight: 800; font-size: 17px; text-align: right; font-variant-numeric: tabular-nums; }
      `}</style>
    </div>
  );
}

/** A leaderboard row's four cells - Daily performance, Win days, Loss days, Win/Loss % - loaded once the row is on screen. */
export function DayCells({ id, stamp, mkt, capital, max = 12 }: { id: string; stamp: string; mkt: string | null; capital?: number; max?: number }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [seen, setSeen] = useState(false);
  const [days, setDays] = useState<StripDay[] | null>(null);
  const [err, setErr] = useState(false);
  useEffect(() => {
    const el = ref.current;
    if (!el || seen) return;
    if (typeof IntersectionObserver === "undefined") { setSeen(true); return; }
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { setSeen(true); io.disconnect(); } }, { rootMargin: "200px" });
    io.observe(el);
    return () => io.disconnect();
  }, [seen]);
  useEffect(() => {
    if (!seen) return;
    let live = true;
    loadDays(id, stamp, mkt).then((d) => { if (live) { setDays(d); setErr(false); } }).catch(() => { if (live) setErr(true); });
    return () => { live = false; };
  }, [seen, id, stamp, mkt]);
  const c = days ? dayCounts(days) : null;
  return (<>
    <td className="dst-td">
      <span ref={ref}>
        {days ? (days.length ? <DayStrip days={days} max={max} capital={capital} /> : <span className="dst-count">no closed trade yet</span>)
          : <span className="dst-count">{err ? "could not read" : "…"}</span>}
      </span>
    </td>
    <td className="dst-num ps-pos">{c && c.n ? c.up : "—"}</td>
    <td className="dst-num ps-neg">{c && c.n ? c.down : "—"}</td>
    <td>{days && days.length ? <WinLossBar days={days} /> : "—"}</td>
  </>);
}
