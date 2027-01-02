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
import { memo, useCallback, useEffect, useLayoutEffect, useMemo, useRef, useState, useSyncExternalStore, type ReactNode, type RefObject } from "react";
import { createPortal } from "react-dom";
import { apiFetch } from "../../lib/api";
import { NEED_DAYS, lbAttrs, setRowDays, type RowPick } from "../../components/leaderboard/lbRegistry";
import { RowPickMark } from "../../components/leaderboard/RowPick";
import { asShown } from "./asOption";
import { analyse, type DbdTrade } from "./dailyPnl";
import { MONTHS, day, inr, pct } from "./format";
import { useRowSeen } from "./rowSeen";
import { packedDays } from "./boardPack";

/** `wins`: the day's winning trades, where the source has them (the leaderboard filters' trade win rate over a range). */
export type StripDay = { date: string; pnl: number; trades?: number; wins?: number };

const MAX_PARALLEL = 8;
let running = 0;
const waiting: (() => void)[] = [];      // what the reader looks at: rows on screen, ticked strategies, an opened one
const behind: { of: string; go: () => void }[] = [];       // the rank, which reads every strategy: only when nothing above waits (26 Dec 2026)
/** A read of the rank's that the reader now looks at too: it moves up. */
function sooner(of: string) {
  const at = behind.findIndex((x) => x.of === of);
  if (at >= 0) waiting.push(behind.splice(at, 1)[0].go);
}
/** `back`: whose read it is, when it can wait behind the others. */
async function slot<T>(fn: () => Promise<T>, back?: string): Promise<T> {
  while (running >= MAX_PARALLEL) await new Promise<void>((r) => (back ? behind.push({ of: back, go: r }) : waiting.push(r)));
  running += 1;
  try {
    return await fn();
  } finally {
    running -= 1;
    // newest first: the rows on screen now asked last, so they load before reads queued for rows scrolled past
    (waiting.pop() ?? behind.shift()?.go)?.();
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

/** The last trades read of an account, whoever asked (the rank reads every one): for a quick look, no request. */
const lastRead = new Map<string, DbdTrade[]>();
/** Who shows a number of an account's own, to be told when its trades have been read (again): all together, once a second on a board
 *  of up to 500 rows and less often on a bigger one (3,900 rows: every 8 seconds). Each change of a board has its filter bar look at
 *  every row again, 0.3 s for 3,900 rows, and the rank reads them one after another. A row on screen is told at once, with its boxes. */
const readers = new Map<string, Set<() => void>>();
const news = new Set<string>();
let telling = 0;
function tell(id: string) {
  if (!readers.has(id) || typeof window === "undefined") return;
  news.add(id);
  if (!telling) telling = window.setTimeout(() => { telling = 0; const ids = [...news]; news.clear(); ids.forEach((x) => readers.get(x)?.forEach((f) => f())); }, Math.max(1000, 2 * readers.size));
}
function told(id: string, f: () => void) {
  let on = readers.get(id);
  if (!on) readers.set(id, (on = new Set()));
  on.add(f);
  return () => { on.delete(f); if (!on.size && readers.get(id) === on) readers.delete(id); };
}
const counted = new WeakMap<DbdTrade[], Map<string, number>>();
/** On how many days the trades last read closed, by their session date as the boxes group them; null: none read yet. */
function daysRead(id: string, mkt: string | null): number | null {
  const ts = lastRead.get(id);
  if (!ts) return null;
  let by = counted.get(ts);
  if (!by) counted.set(ts, (by = new Map()));
  let n = by.get(mkt ?? "");
  if (n == null) {
    const days = new Set<string>();
    for (const t of ts) if (!t.skip && !t.open && t.date && (!mkt || t.mkt === mkt)) days.add(t.date);
    by.set(mkt ?? "", (n = days.size));
  }
  return n;
}
/** A strategy's trading days: the days on which it closed a trade, one for each of its day boxes (28 Dec 2026, the owner; the
 *  tables counted the market's days since its start). null while its trades are being read: the rank reads every strategy's, the
 *  rows on screen first, so nothing is read for this. `closed`: the closed trades the page knows it has - none is no day, one is one. */
export function useTradedDays(id: string, mkt: string | null, closed: number): number | null {
  const sub = useCallback((f: () => void) => told(id, f), [id]);
  const n = useSyncExternalStore(sub, () => daysRead(id, mkt), () => null);
  return packedDays(id, mkt)?.length ?? n ?? (closed <= 1 ? Math.max(closed, 0) : null);
}

/** The trades last read of an account, null while there are none: what the factor columns count from when the board has no ready-made file. */
export function useTradesRead(id: string): DbdTrade[] | null {
  const sub = useCallback((f: () => void) => told(id, f), [id]);
  return useSyncExternalStore(sub, () => lastRead.get(id) ?? null, () => null);
}

/** Every trade of an account, all pages, newest first (as the API sorts them). */
export function loadTrades(id: string, stamp: string, maxAgeMs = 0): Promise<DbdTrade[]> {
  if (!maxAgeMs) sooner(id);
  return cached(`trades:${id}`, stamp, async () => {
    const out: DbdTrade[] = [];
    for (let offset = 0; offset <= 50000; offset += 500) {
      const t = await slot(() => apiFetch(`/api/premium-paper/accounts/${encodeURIComponent(id)}/trades?limit=500&offset=${offset}`), maxAgeMs > 0 ? id : undefined);
      out.push(...(t.trades as DbdTrade[]));
      if (!t.trades.length || out.length >= t.total) break;
    }
    const seen = asShown(out);
    lastRead.set(id, seen);
    tell(id);
    return seen;
  }, maxAgeMs);
}

/** One row's days, by each trade's session date: the whole account (mkt null) or one market of it. */
export function loadDays(id: string, stamp: string, mkt: string | null): Promise<StripDay[]> {
  return loadTrades(id, stamp).then((ts) => analyse(ts, 1, mkt).days.map((d) => ({ date: d.date, pnl: d.pnl, trades: d.trades, wins: d.wins })));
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

/** The hover card's state for a set of day boxes (the strip's and the calendar's): which day, and where. A scrolled
 *  table or page moves the box away from the card, so any scroll drops it. */
function useDayTip() {
  const [tip, setTip] = useState<Tip | null>(null);
  useEffect(() => {
    if (!tip) return;
    const off = () => setTip(null);
    window.addEventListener("scroll", off, true);
    return () => window.removeEventListener("scroll", off, true);
  }, [tip]);
  const show = (i: number, el: HTMLElement) => {
    const r = el.getBoundingClientRect();
    const below = r.top < 150;
    setTip({ i, x: r.left + r.width / 2, y: below ? r.bottom + 8 : r.top - 8, below });
  };
  return { tip, show, hide: () => setTip(null) };
}

/** A day's hover card: full date, its place in the record, net P&L, its return on `capital`, trades. Portalled to the
 *  body, so no scrolling table or card clips it. Its styles are the strip's (.dst-tip*). */
function DayTipCard({ tip, days, capital, money }: { tip: Tip | null; days: StripDay[]; capital?: number;
  money: (n: number) => string }) {
  const t = tip ? days[tip.i] : null;
  if (!t || !tip || typeof document === "undefined") return null;
  const n = days.length;
  return createPortal(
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
  );
}

/** The boxes themselves (2 Dec 2026 rework, the owner's ask): each box carries its day of the month, the boxes read
 *  oldest to latest - left to right, then the next row - under a "Nov 2026" heading per month, the latest day is
 *  outlined, and hovering a box shows its full date, its trading-day number, net P&L, return on `capital` and trades.
 *  `max` keeps the latest that many (the leaderboard column) behind a "+N more days" control that shows the rest;
 *  the panel shows every day. Display only: the days, their order and their colours are the records as handed in.
 *  `money` formats the P&L (rupees unless given: the Delta desks pass dollars).
 *  In a leaderboard the boxes are drawn when their row comes near the screen (1 Jan 2027), in a place of their own height until
 *  then; `near`: the table knows that it is. The filter bar has the days either way. */
export function DayStrip({ days, max, capital, money = inr, near }: { days: StripDay[]; max?: number; capital?: number;
  money?: (n: number) => string; near?: boolean }) {
  const [all, setAll] = useState(false);
  const { tip, show, hide } = useDayTip();
  const [root, drawn] = useRowSeen<HTMLSpanElement>(!max || !!near);
  useLayoutEffect(() => { setRowDays(root.current, { days, capital }); });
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
  const word = (k: number) => `${k} more day${k === 1 ? "" : "s"}`;
  return (
    <span ref={root} className={`dst ${max ? "dst-row" : "dst-wrap"}`}>
      {!drawn ? (
        <span className="dst-count" style={{ minHeight: groups.reduce((h, g) => h + 22 + 24 * Math.ceil(g.items.length / 6), cut ? 15 : -6) }}>…</span>
      ) : <span className="dst-months">
        {groups.map((g) => (
          <span key={g.ym} className="dst-month">
            <span className="dst-mlabel">{monthLabel(g.ym)}</span>
            <span className="dst-boxes">
              {g.items.map(({ d, seq }) => (
                <span key={d.date} className={`dst-box ${kind(d.pnl)}${d.date === latest ? " latest" : ""}`}
                  aria-label={`Day ${seq} of ${n}, ${fullDate(d.date)}: ${money(d.pnl)}${d.trades != null ? `, ${d.trades} trade${d.trades === 1 ? "" : "s"}` : ""}`}
                  onMouseEnter={(e) => show(seq - 1, e.currentTarget)} onMouseLeave={hide}>
                  {+d.date.slice(8, 10)}
                </span>
              ))}
            </span>
          </span>
        ))}
      </span>}
      {drawn && max && n > max && (
        <button type="button" className="dst-more"
          title={all ? `Show only the latest ${max} days` : `${word(cut)} before ${day(days[cut].date)}: show every day`}
          onClick={(e) => { e.stopPropagation(); setAll(!all); hide(); }}>
          {all ? "Show fewer days" : `+${word(cut)}`}
        </button>
      )}
      <DayTipCard tip={tip} days={days} capital={capital} money={money} />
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

const WEEK = ["Mon", "Tue", "Wed", "Thu", "Fri", "Sat", "Sun"];
const SHADES = ["down3", "down2", "down1", "flat", "up1", "up2", "up3"];

/** The calendar's scale, shared by the full calendar and its one-month cell (13 Dec 2026): a day's value is its return
 *  on `capital` (its net P&L when there is none), its shade is green or red, deeper the bigger the day against the
 *  biggest of `days` (three shades each), and its text is that return - or that P&L. */
function calScale(days: StripDay[], capital: number | undefined, money: (n: number) => string) {
  const val = (d: StripDay) => (capital ? (100 * d.pnl) / capital : d.pnl);
  const top = Math.max(...days.map((d) => Math.abs(val(d))));
  const shade = (d: StripDay) => {
    const k = kind(d.pnl);
    if (k === "flat") return "flat";
    const t = top > 0 ? Math.abs(val(d)) / top : 0;
    return `${k}${t > 2 / 3 ? 3 : t > 1 / 3 ? 2 : 1}`;
  };
  const text = (d: StripDay) => {
    if (!capital) return money(d.pnl);
    const v = val(d);
    return pct(v, Math.abs(v) < 0.1 ? 3 : 2);
  };
  return { val, shade, text };
}

/** Every month ("2026-11") from the first day's to the last day's, oldest first. */
function calMonths(days: StripDay[]): string[] {
  const n = days.length;
  if (!n) return [];
  const first = days[0].date, last = days[n - 1].date;
  const list: string[] = [];
  let y = +first.slice(0, 4), m = +first.slice(5, 7);
  const ly = +last.slice(0, 4), lm = +last.slice(5, 7);
  while (y < ly || (y === ly && m <= lm)) {
    list.push(`${y}-${String(m).padStart(2, "0")}`);
    if (m === 12) { y += 1; m = 1; } else m += 1;
  }
  return list;
}

/** The trading calendar heatmap (3 Dec 2026, the owner's design): every month from the first day with a closed trade to
 *  the last, Monday first. A day with one shows its date and its return on `capital` (`basis` says what that is) - its
 *  net P&L when there is no capital to measure it against - shaded green or red, deeper the bigger the day against the
 *  biggest day shown (three shades each); a day without one is grey; the latest is outlined. `months` keeps the latest
 *  that many (the desk cards). Hover a day for its card. Spans only, so it can sit inside a card that is a button. */
export function DayCalendar({ days, capital, money = inr, months, basis, rest = "every month is on the desk's own tab" }: { days: StripDay[]; capital?: number;
  money?: (n: number) => string; months?: number; basis?: string; rest?: string }) {
  const { tip, show, hide } = useDayTip();
  const n = days.length;
  if (!n) return null;
  const { shade, text } = calScale(days, capital, money);
  const at = new Map(days.map((d, i) => [d.date, i]));
  const last = days[n - 1].date;
  const list = calMonths(days);
  const shown = months ? list.slice(-months) : list;
  return (
    <span className="dcal">
      {shown.map((ym) => {
        const yy = +ym.slice(0, 4), mm = +ym.slice(5, 7);
        const end = ym === last.slice(0, 7) ? +last.slice(8, 10) : new Date(Date.UTC(yy, mm, 0)).getUTCDate();
        const lead = (new Date(Date.UTC(yy, mm - 1, 1)).getUTCDay() + 6) % 7;     // Monday first
        return (
          <span key={ym} className="dcal-month">
            <span className="dcal-title">{`${FULL_MONTHS[mm - 1]} ${yy}`}</span>
            <span className="dcal-grid">
              {WEEK.map((w) => <span key={w} className="dcal-wd">{w}</span>)}
              {Array.from({ length: lead }, (_, k) => <span key={`b${k}`} aria-hidden="true" />)}
              {Array.from({ length: end }, (_, k) => {
                const iso = `${ym}-${String(k + 1).padStart(2, "0")}`;
                const i = at.get(iso);
                if (i === undefined) {
                  return <span key={iso} className="dcal-day" aria-label={`${fullDate(iso)}: no closed trade`}><span className="dcal-d">{k + 1}</span></span>;
                }
                const d = days[i];
                return (
                  <span key={iso} className={`dcal-day ${shade(d)}${iso === last ? " latest" : ""}`}
                    aria-label={`${fullDate(iso)}: ${money(d.pnl)}${capital ? `, ${text(d)}` : ""}${d.trades != null ? `, ${d.trades} trade${d.trades === 1 ? "" : "s"}` : ""}`}
                    onMouseEnter={(e) => show(i, e.currentTarget)} onMouseLeave={hide}>
                    <span className="dcal-d">{k + 1}</span>
                    <span className="dcal-v">{text(d)}</span>
                  </span>
                );
              })}
            </span>
          </span>
        );
      })}
      <span className="dcal-legend" aria-hidden="true">
        <span>High loss</span>
        {SHADES.map((c) => <i key={c} className={`dcal-sw ${c}`} />)}
        <span>High profit</span>
      </span>
      <span className="dcal-note">
        {capital ? `Each day: its date and its return on ${basis ?? "the capital"}. `
          : "Each day: its date and its net P&L. "}
        {"The shade is the day's size against the biggest day shown; grey is a day without a closed trade."}
        {months && list.length > months ? ` The latest ${months} months; ${rest}.` : ""}
      </span>
      <DayTipCard tip={tip} days={days} capital={capital} money={money} />
      <style jsx global>{`
        .dcal { display: flex; flex-direction: column; gap: 14px; width: 100%; max-width: 720px; text-align: left; }
        .dcal-month { display: flex; flex-direction: column; gap: 6px; }
        .dcal-title { font-size: 13px; font-weight: 800; color: var(--text); }
        .dcal-grid { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 5px; }
        .dcal-wd { font-size: 10.5px; font-weight: 700; color: var(--text-muted); text-align: center; }
        .dcal-day { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 2px; min-width: 0;
          min-height: 42px; padding: 4px 2px; border-radius: 7px; background: var(--canvas-soft); color: var(--text-faint);
          font-variant-numeric: tabular-nums; cursor: default; }
        .dcal-d { font-size: 12.5px; font-weight: 700; line-height: 1.1; }
        .dcal-v { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 10.5px; font-weight: 800; line-height: 1.1; }
        .dcal-day.up1, .dcal-sw.up1 { background: rgba(var(--gain-rgb), 0.22); color: var(--text); }
        .dcal-day.up2, .dcal-sw.up2 { background: rgba(var(--gain-rgb), 0.46); color: var(--text); }
        .dcal-day.up3, .dcal-sw.up3 { background: var(--gain-solid); color: var(--on-accent); }
        .dcal-day.down1, .dcal-sw.down1 { background: rgba(var(--loss-rgb), 0.22); color: var(--text); }
        .dcal-day.down2, .dcal-sw.down2 { background: rgba(var(--loss-rgb), 0.44); color: var(--text); }
        .dcal-day.down3, .dcal-sw.down3 { background: var(--loss-solid); color: var(--on-accent); }
        .dcal-day.flat, .dcal-sw.flat { background: var(--canvas-soft); color: var(--text-muted); box-shadow: inset 0 0 0 1px var(--panel-border); }
        .dcal-day.latest { outline: 2px solid var(--text); outline-offset: 1px; }
        .dcal-legend { display: flex; flex-wrap: wrap; align-items: center; justify-content: center; gap: 4px; font-size: 11px; color: var(--text-muted); }
        .dcal-legend span { margin: 0 4px; }
        .dcal-sw { display: inline-block; width: 14px; height: 14px; border-radius: 3px; }
        .dcal-note { font-size: 11px; line-height: 1.45; color: var(--text-faint); text-align: center; }
        /* the hover card's own rules (the strip's, here too in case no strip is on the page) */
        .dst-tip { position: fixed; z-index: 1100; transform: translate(-50%, -100%); pointer-events: none; display: flex; flex-direction: column;
          gap: 3px; min-width: 178px; padding: 9px 11px; border-radius: 8px; background: var(--tooltip); color: var(--tooltip-text);
          box-shadow: var(--shadow-lg); font-size: 11.5px; line-height: 1.35; }
        .dst-tip.below { transform: translate(-50%, 0); }
        .dst-tip-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; }
        .dst-tip-date { font-size: 12.5px; white-space: nowrap; }
        .dst-tip-kind { padding: 1px 6px; border-radius: 4px; font-size: 10px; font-weight: 800; color: var(--on-accent); background: var(--tooltip-muted); }
        .dst-tip-kind.up { background: var(--gain-solid); }
        .dst-tip-kind.down { background: var(--loss-solid); }
        .dst-tip-kind.flat { color: var(--tooltip); }
        .dst-tip-seq { color: var(--tooltip-muted); margin-bottom: 2px; }
        .dst-tip-row { display: flex; justify-content: space-between; gap: 14px; }
        .dst-tip-row > span { color: var(--tooltip-muted); }
        .dst-tip-row b { font-variant-numeric: tabular-nums; }
      `}</style>
    </span>
  );
}

/** A month's days added up: its return on `capital` (the sum of its days' returns, no compounding), else its net P&L. */
function monthSum(days: StripDay[], ym: string, capital?: number): number {
  let s = 0;
  for (const d of days) if (d.date.startsWith(ym)) s += d.pnl;
  return capital ? (100 * s) / capital : s;
}

/** What a Monthly performance cell sorts by: its first-shown month's total (the latest month with a closed trade). */
export function monthCellKey(days: StripDay[], capital?: number): number | null {
  const list = calMonths(days);
  return list.length ? monthSum(days, list[list.length - 1], capital) : null;
}

/** How tall that cell is: a row that is not drawn yet keeps its place. */
export function monthCellHeight(days: StripDay[]): number {
  const last = days[days.length - 1].date, y = +last.slice(0, 4), m = +last.slice(5, 7);
  const lead = (new Date(Date.UTC(y, m - 1, 1)).getUTCDay() + 6) % 7;
  return 33 + 32 * Math.ceil((lead + +last.slice(8, 10)) / 7);
}

/** A strategy's Monthly performance cell (13 Dec 2026, the owner's ask on the Delta Exchange Live Trading module's
 *  strategies tables): the trading calendar above, one month at a time and small enough for a table row - the latest
 *  month with a closed trade first, ‹ › for the others, the month's total beside its name. The same days, shades, text,
 *  latest-day outline and hover card as the full calendar given the same `capital` (View all details' "Trading
 *  calendar"): a day with a closed trade shows its date and, under it, that day's return on `capital`; a day without one
 *  only its date. The grid is drawn once its row nears the view (useRowSeen): until then an empty box of its size. */
export const DayMonthCell = memo(function DayMonthCell({ days, capital, money = inr }: { days: StripDay[]; capital?: number;
  money?: (n: number) => string }) {
  const [ref, seen] = useRowSeen<HTMLSpanElement>();
  const { tip, show, hide } = useDayTip();
  const list = useMemo(() => calMonths(days), [days]);
  const sc = useMemo(() => calScale(days, capital, money), [days, capital, money]);
  const at = useMemo(() => new Map(days.map((d, i) => [d.date, i])), [days]);
  const [pick, setPick] = useState<string | null>(null);      // null: the latest month
  const n = days.length;
  if (!n) return null;
  const ym = pick && list.includes(pick) ? pick : list[list.length - 1];
  const k = list.indexOf(ym);
  const yy = +ym.slice(0, 4), mm = +ym.slice(5, 7);
  const last = days[n - 1].date;
  const end = ym === last.slice(0, 7) ? +last.slice(8, 10) : new Date(Date.UTC(yy, mm, 0)).getUTCDate();
  const lead = (new Date(Date.UTC(yy, mm - 1, 1)).getUTCDay() + 6) % 7;     // Monday first
  const weeks = Math.ceil((lead + end) / 7);
  const tot = monthSum(days, ym, capital);
  const go = (to: string) => { setPick(to); hide(); };
  return (
    <span ref={ref} className="dmc">
      <span className="dmc-head">
        {/* first in the markup, as a column filter reads a cell's first number; shown at the right */}
        <span className={`dmc-tot ${kind(tot)}`} title={capital ? "The month's return: its days' returns added up" : "The month's net P&L"}>
          {capital ? pct(tot, 2) : money(tot)}</span>
        <button type="button" className="dmc-nav" disabled={k <= 0} aria-label="Previous month"
          title={k > 0 ? `${FULL_MONTHS[+list[k - 1].slice(5, 7) - 1]} ${list[k - 1].slice(0, 4)}` : "No earlier month with a closed trade"}
          onClick={(e) => { e.stopPropagation(); if (k > 0) go(list[k - 1]); }}>‹</button>
        <b className="dmc-title">{`${MONTHS[mm - 1]} ${yy}`}</b>
        <button type="button" className="dmc-nav" disabled={k >= list.length - 1} aria-label="Next month"
          title={k < list.length - 1 ? `${FULL_MONTHS[+list[k + 1].slice(5, 7) - 1]} ${list[k + 1].slice(0, 4)}` : "No later month with a closed trade"}
          onClick={(e) => { e.stopPropagation(); if (k < list.length - 1) go(list[k + 1]); }}>›</button>
      </span>
      {seen ? (
        <span className="dmc-grid">
          {WEEK.map((w) => <span key={w} className="dmc-wd" aria-hidden="true">{w[0]}</span>)}
          {Array.from({ length: lead }, (_, b) => <span key={`b${b}`} aria-hidden="true" />)}
          {Array.from({ length: end }, (_, j) => {
            const iso = `${ym}-${String(j + 1).padStart(2, "0")}`;
            const i = at.get(iso);
            if (i === undefined) {
              return <span key={iso} className="dmc-day" aria-label={`${fullDate(iso)}: no closed trade`}><span className="dmc-d">{j + 1}</span></span>;
            }
            const d = days[i];
            const v = sc.text(d);
            return (
              <span key={iso} className={`dmc-day ${sc.shade(d)}${iso === last ? " latest" : ""}`}
                aria-label={`${fullDate(iso)}: ${money(d.pnl)}${capital ? `, ${v}` : ""}${d.trades != null ? `, ${d.trades} trade${d.trades === 1 ? "" : "s"}` : ""}`}
                onMouseEnter={(e) => show(i, e.currentTarget)} onMouseLeave={hide}>
                <span className="dmc-d">{j + 1}</span>
                <span className={`dmc-v${v.length > 7 ? " long" : ""}`}>{v}</span>
              </span>
            );
          })}
        </span>
      ) : <span className="dmc-grid" style={{ height: 11 + weeks * 32 }} aria-hidden="true" />}
      <DayTipCard tip={tip} days={days} capital={capital} money={money} />
      <style jsx global>{`
        .dmc { display: inline-flex; flex-direction: column; gap: 4px; width: 306px; vertical-align: top; text-align: left; }
        .dmc-head { display: flex; align-items: center; gap: 5px; }
        .dmc-title { font-size: 11px; font-weight: 800; color: var(--text); white-space: nowrap; }
        .dmc-tot { order: 9; margin-left: auto; font-size: 10.5px; font-weight: 800; font-variant-numeric: tabular-nums; color: var(--text-muted); white-space: nowrap; }
        .dmc-tot.up { color: var(--gain); }
        .dmc-tot.down { color: var(--loss); }
        .dmc-nav { display: inline-flex; align-items: center; justify-content: center; width: 18px; height: 18px; padding: 0;
          border: 1px solid var(--panel-border); border-radius: 5px; background: var(--panel); color: var(--text-muted);
          font-size: 13px; font-weight: 700; line-height: 1; cursor: pointer; }
        .dmc-nav:hover:not(:disabled) { border-color: var(--panel-border-hover); color: var(--text); }
        .dmc-nav:disabled { opacity: .35; cursor: default; }
        /* 42px a day: every return up to "−99.99%" fits at 9px; a longer one ("+979.60%") is set at 8px */
        .dmc-grid { display: grid; grid-template-columns: repeat(7, 42px); gap: 2px; }
        .dmc-wd { height: 11px; font-size: 9px; font-weight: 700; line-height: 11px; color: var(--text-faint); text-align: center; }
        .dmc-day { display: flex; flex-direction: column; align-items: center; justify-content: center; gap: 1px; min-width: 0;
          height: 30px; padding: 0 1px; border-radius: 5px; background: var(--canvas-soft); color: var(--text-faint);
          font-variant-numeric: tabular-nums; cursor: default; }
        .dmc-d { font-size: 10.5px; font-weight: 700; line-height: 1.1; }
        .dmc-v { max-width: 100%; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 9px; font-weight: 800;
          line-height: 1.1; letter-spacing: -0.02em; }
        .dmc-v.long { font-size: 8px; }
        /* the full calendar's shades (.dcal-day), here too in case no full calendar is on the page */
        .dmc-day.up1 { background: rgba(var(--gain-rgb), 0.22); color: var(--text); }
        .dmc-day.up2 { background: rgba(var(--gain-rgb), 0.46); color: var(--text); }
        .dmc-day.up3 { background: var(--gain-solid); color: var(--on-accent); }
        .dmc-day.down1 { background: rgba(var(--loss-rgb), 0.22); color: var(--text); }
        .dmc-day.down2 { background: rgba(var(--loss-rgb), 0.44); color: var(--text); }
        .dmc-day.down3 { background: var(--loss-solid); color: var(--on-accent); }
        .dmc-day.flat { background: var(--canvas-soft); color: var(--text-muted); box-shadow: inset 0 0 0 1px var(--panel-border); }
        .dmc-day.latest { outline: 2px solid var(--text); outline-offset: -1px; }
      `}</style>
    </span>
  );
});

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

/** For a table row whose days are in hand (1 Jan 2027): [a ref for its Daily performance cell, whether the row has come near the
 *  screen]. The filter bar has the days at once, by the cell; the boxes, the calendar and the curve are worth drawing when it is near. */
export function useRowDays(days: StripDay[] | null, capital?: number): [RefObject<HTMLTableCellElement | null>, boolean] {
  const [cell, near] = useRowSeen<HTMLTableCellElement>();
  useLayoutEffect(() => { if (days) setRowDays(cell.current, { days, capital }); }, [cell, days, capital]);
  return [cell, near];
}

// One look-out for the rows of a long board whose days are known: their boxes and curves are drawn when they come near the screen
const farRows = new WeakMap<Element, Set<() => void>>();
let lookout: IntersectionObserver | null = null;
function whenNear(el: Element, then: () => void): () => void {
  lookout ??= new IntersectionObserver((es) => {
    for (const e of es) {
      if (!e.isIntersecting) continue;
      const fs = farRows.get(e.target);
      farRows.delete(e.target);
      lookout?.unobserve(e.target);
      fs?.forEach((f) => f());
    }
  }, { rootMargin: "600px" });
  const had = farRows.get(el), fs = had ?? new Set<() => void>();
  if (!had) { farRows.set(el, fs); lookout.observe(el); }
  fs.add(then);
  return () => {
    fs.delete(then);
    if (!fs.size && farRows.get(el) === fs) { farRows.delete(el); lookout?.unobserve(el); }
  };
}

/** A leaderboard row's four cells - Daily performance, Win days, Loss days, Win/Loss % - loaded once the row is on screen. */
export function DayCells({ id, stamp, mkt, capital, max = 12, extra, pick }: { id: string; stamp: string; mkt: string | null; capital?: number; max?: number;
  /** its tick box and the combined view (26 Dec 2026): the board it is added up in, its name and market */
  pick?: { board: string; name?: string; market?: string;
    /** the page's own closed net P&L and trades: which ones made the most is known before any trade is read */
    net?: number | null; trades?: number | null };
  /** cells right after Daily performance, given its days once read (13 Dec 2026: Monthly performance, Equity curve); near: the row
   *  is near the screen, so its pictures are worth drawing */
  extra?: (days: StripDay[] | null, state: "ready" | "loading" | "error", near: boolean) => ReactNode }) {
  const ref = useRef<HTMLSpanElement>(null);
  const [seen, setSeen] = useState(false);
  const [read, setDays] = useState<StripDay[] | null>(null);
  const [err, setErr] = useState(false);
  const ready = packedDays(id, mkt);          // they came with the tab's file: nothing to read
  const packed = !!ready, near = !packed || seen;
  const days = useMemo<StripDay[] | null>(() => ready?.map((d) => ({ date: d.date, pnl: d.pnl, trades: d.trades, wins: d.wins })) ?? read, [ready, read]);
  useEffect(() => {
    const el = ref.current;
    if (!el || seen) return;
    if (typeof IntersectionObserver === "undefined") { setSeen(true); return; }
    if (packed) return whenNear(el.closest("tr") ?? el, () => setSeen(true)); // the row, so its boxes are there when the table is moved sideways
    const io = new IntersectionObserver((es) => { if (es.some((e) => e.isIntersecting)) { setSeen(true); io.disconnect(); } }, { rootMargin: "200px" });
    io.observe(el);
    // the leaderboard filters (a date range, a day-based filter) need every row's days, on screen or not
    const now = () => { setSeen(true); io.disconnect(); };
    window.addEventListener(NEED_DAYS, now);
    return () => { io.disconnect(); window.removeEventListener(NEED_DAYS, now); };
  }, [seen, packed]);
  useEffect(() => {
    if (!seen || packed) return;
    let live = true;
    // its number of trading days (useTradedDays) comes with its boxes, not a second later
    loadDays(id, stamp, mkt).then((d) => { if (live) { setDays(d); setErr(false); readers.get(id)?.forEach((f) => f()); } }).catch(() => { if (live) setErr(true); });
    return () => { live = false; };
  }, [seen, packed, id, stamp, mkt]);
  // the filter bar's own record of them, whether the boxes are drawn yet or not
  const cell = useRef<HTMLTableCellElement>(null);
  useLayoutEffect(() => { if (days) setRowDays(cell.current, { days, capital }); }, [days, capital]);
  const c = days ? dayCounts(days) : null;
  const board = pick?.board, name = pick?.name, market = pick?.market, net = pick?.net, trades = pick?.trades;
  const row = useMemo<RowPick | null>(() => (board ? { board, id: mkt ? `${id}|${mkt}` : id, code: id, name, market, capital, net, trades, stamp, days: err ? undefined : days,
    load: () => loadTrades(id, stamp).then((ts) => (mkt ? ts.filter((t) => t.mkt === mkt) : ts)),
    seen: () => { const ts = lastRead.get(id); return ts ? (mkt ? ts.filter((t) => t.mkt === mkt) : ts) : null; } } : null),
  [board, name, market, net, trades, id, mkt, capital, stamp, days, err]);
  return (<>
    <td ref={cell} className="dst-td" data-lb-days={days ? "ready" : err ? "error" : "loading"} data-sort={days ? days.length : ""}
      {...lbAttrs(mkt ? `${id}|${mkt}` : id, { kind: "premium" }, { capital })}>
      {row ? <RowPickMark pick={row} /> : null}
      <span ref={ref}>
        {days && near ? (days.length ? <DayStrip days={days} max={max} capital={capital} near /> : <span className="dst-count">no closed trade yet</span>)
          : <span className="dst-count">{err ? "could not read" : "…"}</span>}
      </span>
    </td>
    {extra ? extra(days, days ? "ready" : err ? "error" : "loading", near) : null}
    <td className="dst-num ps-pos">{c && c.n ? c.up : "—"}</td>
    <td className="dst-num ps-neg">{c && c.n ? c.down : "—"}</td>
    <td>{days && days.length ? <WinLossBar days={days} /> : "—"}</td>
  </>);
}
