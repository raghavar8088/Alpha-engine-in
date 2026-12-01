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
import { apiFetch } from "../../lib/api";
import { analyse, type DbdTrade } from "./dailyPnl";
import { day, inr } from "./format";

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

const kind = (p: number) => (Math.abs(p) < 0.005 ? "flat" : p > 0 ? "up" : "down");

/** Win days, loss days, flat days and the daily win rate (win days / all days with a closed trade). */
export function dayCounts(days: StripDay[]) {
  const up = days.filter((d) => kind(d.pnl) === "up").length;
  const down = days.filter((d) => kind(d.pnl) === "down").length;
  const n = days.length;
  return { n, up, down, flat: n - up - down, winPct: n ? (100 * up) / n : null, lossPct: n ? (100 * down) / n : null };
}

/** The boxes themselves. `max` keeps the newest that many and wraps them into short rows (the leaderboard column);
 *  the panel shows every day. */
export function DayStrip({ days, max }: { days: StripDay[]; max?: number }) {
  const shown = max && days.length > max ? days.slice(-max) : days;
  const hidden = days.length - shown.length;
  return (
    <span className={`dst ${max ? "dst-row" : "dst-wrap"}`}>
      {hidden > 0 && <span className="dst-more" title={`${hidden} earlier day${hidden === 1 ? "" : "s"} not shown; View all details has every day`}>+{hidden}</span>}
      <span className="dst-boxes">
        {shown.map((d) => (
          <i key={d.date} className={`dst-box ${kind(d.pnl)}`}
            title={`${day(d.date)}: ${inr(d.pnl)}${d.trades != null ? ` (${d.trades} trade${d.trades === 1 ? "" : "s"})` : ""}`} />
        ))}
      </span>
      <style jsx global>{`
        .dst { display: inline-flex; align-items: center; gap: 6px; vertical-align: middle; }
        .dst-wrap { flex-wrap: wrap; }
        .dst-boxes { display: inline-flex; flex-wrap: wrap; gap: 3px; }
        .dst-row .dst-boxes { max-width: 104px; }
        .dst-box { display: inline-block; width: 14px; height: 14px; border-radius: 3px; background: var(--text-faint); opacity: .55; }
        .dst-wrap .dst-box { width: 16px; height: 16px; border-radius: 4px; }
        .dst-box.up { background: var(--gain); opacity: 1; }
        .dst-box.down { background: var(--loss); opacity: 1; }
        /* the leaderboards keep the Strategy column readable; the table scrolls sideways instead of squeezing it */
        .pd-table td:nth-child(2), .sg-table td:nth-child(2) { min-width: 250px; }
        .dst-more, .dst-count { font-size: 10.5px; color: var(--text-faint); font-variant-numeric: tabular-nums; }
        .dst-num { font-weight: 700; font-variant-numeric: tabular-nums; }
        .dst-bar { display: flex; width: 110px; height: 8px; border-radius: 99px; overflow: hidden; background: var(--canvas-soft); }
        .dst-bar i { display: block; height: 100%; }
        .dst-bar .up { background: var(--gain); }
        .dst-bar .down { background: var(--loss); }
        .dst-bar .flat { background: var(--text-faint); opacity: .55; }
        .dst-pct { display: block; margin-top: 3px; font-size: 11px; font-weight: 700; text-align: left; }
        .dst-legend { display: inline-flex; flex-wrap: wrap; align-items: center; gap: 6px 14px; font-size: 11.5px; color: var(--text-muted); }
        .dst-legend span { display: inline-flex; align-items: center; gap: 5px; }
        .dst-legend .dst-box { opacity: 1; }
        .dst-legend .dst-box.flat { opacity: .55; }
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

/** What the colours mean, under a table that shows the boxes. */
export function DayLegend() {
  return (
    <span className="dst-legend">
      <span><i className="dst-box up" /> Profitable day</span>
      <span><i className="dst-box down" /> Loss-making day</span>
      <span><i className="dst-box flat" /> Flat day</span>
      <span>Win/Loss % = days in profit ÷ days with a closed trade; the boxes show the newest 12 days</span>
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
export function DayCells({ id, stamp, mkt, max = 12 }: { id: string; stamp: string; mkt: string | null; max?: number }) {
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
        {days ? (days.length ? <DayStrip days={days} max={max} /> : <span className="dst-count">no closed trade yet</span>)
          : <span className="dst-count">{err ? "could not read" : "…"}</span>}
      </span>
    </td>
    <td className="dst-num ps-pos">{c && c.n ? c.up : "—"}</td>
    <td className="dst-num ps-neg">{c && c.n ? c.down : "—"}</td>
    <td>{days && days.length ? <WinLossBar days={days} /> : "—"}</td>
  </>);
}
